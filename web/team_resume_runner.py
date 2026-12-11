"""Owned direct-model execution for one explicitly selected recovery attempt."""
import threading
import time
import re

from .agent_control import AgentSession


class ResumeExecutionError(Exception):
    pass


class DirectResumeExecutor:
    def __init__(self, root, planning=False):
        self.root = root
        self.planning = planning
        self.lock = threading.Lock()
        self.cancelled = threading.Event()
        self.agent = None
        self.cleanup_failed = False
        self.failure_detail = None

    def close(self):
        self.cancelled.set()
        with self.lock:
            agent = self.agent
        if agent is not None:
            agent.close()

    def _ready(self, agent):
        deadline = time.monotonic() + 125
        while not self.cancelled.wait(.1) and time.monotonic() < deadline:
            state = agent.snapshot()
            if state['phase'] == 'ready':
                if state.get('error'):
                    error = state['error']
                    match = re.match(r'^Agent 請求失敗（HTTP (401|403|404|408|429|500|502|503|504)）。', error) if isinstance(error, str) else None
                    if match:
                        status = int(match.group(1))
                        hint = '請檢查速率限制或額度。' if status == 429 else '請檢查供應商、模型及設定。'
                        self.failure_detail = '模型請求失敗（HTTP ' + str(status) + '）；' + hint
                    raise ResumeExecutionError('Model request failed.')
                return state
            if state['phase'] in ('failed', 'stopped'):
                raise ResumeExecutionError('Model session stopped.')
        raise ResumeExecutionError('Model request stopped or timed out.')

    def __call__(self, worker, task, subtask, key):
        agent = None
        try:
            with self.lock:
                if self.cancelled.is_set() or self.agent is not None:
                    raise ResumeExecutionError('Recovery is stopped or busy.')
                agent = AgentSession('direct', self.root, direct_config=dict(
                    key=key, models=[worker['model']], provider=worker['provider'],
                    base_url=worker['base_url'], privacy=worker['privacy']))
                self.agent = agent
            self._ready(agent)
            if self.cancelled.is_set(): raise ResumeExecutionError('Recovery stopped.')
            agent.prompt(subtask + '\n總任務：\n' + task if self.planning else '這是恢復的獨立文字任務。請說明限制，不要聲稱執行工具或操作。\n總任務：' + task + '\n子任務：' + subtask)
            state = self._ready(agent)
            if not state.get('response'): raise ResumeExecutionError('Model returned no response.')
            return state['response']
        finally:
            if agent is not None:
                try:
                    agent.close()
                    done = getattr(agent, 'cleanup_done', None)
                    if done is None or not done.wait(10) or getattr(agent, 'cleanup_failed', None) is not False:
                        raise ResumeExecutionError('Model cleanup was not confirmed.')
                except Exception:
                    self.cleanup_failed = True
                    raise ResumeExecutionError('Model cleanup was not confirmed.') from None
                with self.lock:
                    if self.agent is agent: self.agent = None


class NativeResumeExecutor:
    """Owned native successor; callbacks provide the caller's durable fences."""
    def __init__(self, manager, base_sha, begin_fence, finish_fence, alert_handler=None):
        self.manager = manager
        self.base_sha = base_sha
        self.begin_fence = begin_fence
        self.finish_fence = finish_fence
        self.alert_handler = alert_handler
        self.lock = threading.Lock()
        self.cancelled = threading.Event()
        self.cleanup_done = threading.Event()
        self.cleanup_failed = False
        self.agent = None
        self.used = False

    def close(self):
        self.cancelled.set()
        with self.lock:
            agent = self.agent
            if not self.used: self.cleanup_done.set()
        if agent is not None:
            agent.close()

    def _ready(self, agent, timeout=None):
        deadline = None if timeout is None else time.monotonic() + timeout
        while not self.cancelled.wait(.1) and (deadline is None or time.monotonic() < deadline):
            state = agent.snapshot()
            if state.get('workspace_deviation') or state.get('permission'):
                raise ResumeExecutionError('Native work requires review.')
            if state['phase'] == 'ready':
                if state.get('error'): raise ResumeExecutionError('Native request failed.')
                return state
            if state['phase'] in ('failed', 'stopped'):
                raise ResumeExecutionError('Native session stopped.')
        raise ResumeExecutionError('Native session stopped or timed out.')

    def __call__(self, worker, task, subtask, workspace_id):
        from .team_workspace import changes
        with self.lock:
            if self.cancelled.is_set() or self.used:
                raise ResumeExecutionError('Recovery is stopped or busy.')
            self.used = True
        agent = marker = path = None
        constructor_entered = fence_started = False
        try:
            if (not isinstance(worker, dict) or worker.get('kind') not in ('opencode', 'hermes')
                    or not isinstance(workspace_id, str) or not re.fullmatch(r'team-[0-9a-f]{24}-[0-5]', workspace_id)
                    or not isinstance(task, str) or not isinstance(subtask, str) or not subtask.strip()):
                raise ResumeExecutionError('Invalid native recovery request.')
            path = self.manager.path(workspace_id)
            changes(self.manager, path, self.base_sha)
            if self.cancelled.is_set(): raise ResumeExecutionError('Recovery stopped.')
            # Do not hold the executor lock while a fence callback takes the
            # console lock: stop acquires those locks in the opposite order.
            fence_started = True
            marker = self.begin_fence()
            if not isinstance(marker, str) or not re.fullmatch(r'[0-9a-f]{32}', marker):
                raise ResumeExecutionError('Native cleanup fence was not confirmed.')
            fence_started = False
            with self.lock:
                if self.cancelled.is_set(): raise ResumeExecutionError('Recovery stopped.')
                constructor_entered = True
                agent = AgentSession(worker['kind'], path, workspace_guard=worker['kind'] == 'opencode', workspace_alert_handler=self.alert_handler if worker['kind'] == 'opencode' else None)
                self.agent = agent
            state = self._ready(agent, 125)
            requested = worker.get('model')
            if requested and requested != state.get('model'):
                agent.select(requested)
                state = self._ready(agent, 125)
                if state.get('model') != requested: raise ResumeExecutionError('Native model not confirmed.')
            if self.cancelled.is_set(): raise ResumeExecutionError('Recovery stopped.')
            agent.prompt('這是交接後的獨立任務。僅在目前工作目錄操作，不要執行 git commit、merge 或 push。回報實際變更及測試；不要聲稱執行了未執行的操作。\n總任務：' + task + '\n你的子任務：' + subtask)
            state = self._ready(agent)
            if not state.get('response'): raise ResumeExecutionError('Native response unavailable.')
            return state['response']
        finally:
            confirmed = not constructor_entered and not fence_started
            invalid_workspace = False
            if agent is not None:
                try:
                    agent.close()
                    done = getattr(agent, 'cleanup_done', None)
                    confirmed = (done is not None and done.wait(10)
                                 and getattr(agent, 'cleanup_failed', None) is False
                                 and not getattr(agent, 'workspace_alert_error', False)
                                 and getattr(agent, 'closed', False) and getattr(agent, 'job', object()) is None)
                    if confirmed:
                        state = agent.snapshot()
                        if state.get('workspace_deviation'):
                            invalid_workspace = True
                        else:
                            try: changes(self.manager, path, self.base_sha)
                            except Exception: invalid_workspace = True
                except Exception:
                    confirmed = False
                finally:
                    with self.lock:
                        if self.agent is agent: self.agent = None
            if not confirmed:
                self.cleanup_failed = True
                raise ResumeExecutionError('Native cleanup was not confirmed.')
            try:
                if marker is not None: self.finish_fence(marker)
            except Exception:
                self.cleanup_failed = True
                raise ResumeExecutionError('Native cleanup receipt was not confirmed.') from None
            self.cleanup_done.set()
            if invalid_workspace: raise ResumeExecutionError('Native work requires review.')


class ResumeController:
    """Run selected text attempts and unsent updates under a durable claim."""
    def __init__(self, resume, root, key_resolver, native_executor_factory=None):
        self.resume = resume
        self.root = root
        self.key_resolver = key_resolver
        self.lock = threading.Lock()
        self.closed = False
        self.errors = {}
        self.executors = {index: DirectResumeExecutor(root) for index in resume.indices}
        self.plan_executor = DirectResumeExecutor(root, planning=True)
        self.summary_executor = DirectResumeExecutor(root)
        self.update_executor = DirectResumeExecutor(root)
        self.threads = []
        self.remaining = set()
        self.native_executor_factory = native_executor_factory
        self.auto_handoff_factory = None
        self.auto_workers = set()
        self.native_executors = {}
        self.native_dispatch_lock = threading.Lock()
        self.summary_started = False
        self.updates_running = False
        self.cleanup_failed = False
        self.plan_started = False
        self.work_started = False

    def prepare_native(self, index, manager, agent, ref):
        """Prepare files; a successor runs only if an executor is configured."""
        with self.lock:
            if self.closed or index in self.auto_workers or any(t.is_alive() and getattr(t, 'handoff_worker', None) == index for t in self.threads):
                raise ResumeExecutionError('Handoff unavailable.')
            thread = threading.Thread(target=self._prepare_native, args=(index, manager, agent, ref), daemon=True)
            thread.handoff_worker = index
            self.threads.append(thread)
            thread.start()

    def _prepare_native(self, index, manager, agent, ref):
        try:
            self.resume.handoff_native(index, manager, agent, ref)
        except Exception:
            with self.lock:
                self.errors['native-' + str(index)] = '交接未確認；請檢查原紀錄及保留的工作樹，勿自動重試。'
            self._summarize()
            return
        self._resume_native(index)

    def _run_native(self, index):
        # One native intent at a time: an unconfirmed outcome must fence later
        # successors before they can create another durable intent.
        with self.native_dispatch_lock:
            with self.lock:
                if self.closed or self.native_executor_factory is None: return
                if any(row['status'] == 'unknown' for row in self.resume.snapshot().get('native_attempts', [])):
                    raise ResumeExecutionError('Earlier native work requires review.')
                executor = self.native_executor_factory(index)
                self.native_executors[index] = executor
            self.resume.dispatch_native(index, executor)

    def start_prepared_native(self, index):
        with self.lock:
            if (self.closed or self.native_executor_factory is None or index in self.auto_workers
                    or any(t.is_alive() and getattr(t, 'handoff_worker', None) == index for t in self.threads)):
                raise ResumeExecutionError('Native successor unavailable.')
            state = self.resume.snapshot()
            if (not any(row['worker'] == index and row['status'] == 'prepared' for row in state['native_handoffs'])
                    or any(row['worker'] == index for row in state['native_attempts'])):
                raise ResumeExecutionError('Native successor unavailable.')
            thread = threading.Thread(target=self._resume_native, args=(index,), daemon=True)
            thread.handoff_worker = index
            self.threads.append(thread); thread.start()

    def _resume_native(self, index):
        try: self._run_native(index)
        except Exception:
            with self.lock:
                self.errors['native-' + str(index)] = '接手結果未確認；請檢查保留的工作樹，勿自動重試。'
        finally: self._summarize()

    def start(self):
        state = self.resume.snapshot()
        if getattr(self.resume, 'allow_replan', False):
            plan = state.get('plan') or {}
            if plan.get('status') == 'pending':
                with self.lock:
                    if self.closed or self.plan_started: return
                    self.plan_started = True
                    thread = threading.Thread(target=self._run_plan, daemon=True)
                    self.threads.append(thread); thread.start()
                return
            if plan.get('status') != 'responded':
                with self.lock: self.errors['plan'] = '規劃結果未確認；請檢查紀錄，勿自動重送。'
                return
        self._start_work(state)

    def _run_plan(self):
        try:
            with self.lock:
                if self.closed: return
                resolver = self.key_resolver
            self.resume.replan(resolver, self.plan_executor)
            state = self.resume.snapshot()
            if (state.get('plan') or {}).get('status') != 'responded':
                raise ResumeExecutionError('Recovery plan was not confirmed.')
            self._start_work(state)
        except Exception:
            with self.lock:
                if not self.closed:
                    self.errors['plan'] = self.plan_executor.failure_detail or '規劃結果未確認；請檢查紀錄，勿自動重送。'

    def _start_work(self, state):
        with self.lock:
            if self.closed or self.work_started: return
            self.work_started = True
        attempts = state.get('attempts', [])
        pending = {row['worker'] for row in attempts if row.get('status') == 'pending'}
        self.remaining = set(pending)
        if self.native_executor_factory is not None:
            attempted = {row['worker'] for row in state.get('native_attempts', [])}
            if self.auto_handoff_factory and getattr(self.resume, 'allow_replan', False):
                occupied = attempted | {row['worker'] for row in state.get('native_handoffs', [])}
                workers = state.get('source', {}).get('workers', [])
                ops = state.get('source', {}).get('operations', [])
                eligible = [i for i, row in enumerate(workers)
                            if row.get('kind') in ('opencode', 'hermes') and row.get('phase') == 'paused'
                            and row.get('attempt') == 0 and row.get('task') and i not in occupied
                            and not any(op.get('worker') == i and op.get('kind') in ('prompt', 'cancel', 'permission') for op in ops)]
                prepared = [row['worker'] for row in state.get('native_handoffs', [])
                            if row['status'] == 'prepared' and row['worker'] not in attempted]
                queue = prepared + eligible
                if queue:
                    thread = threading.Thread(target=self._auto_handoff, args=(queue,), daemon=True)
                    with self.lock:
                        if not self.closed and not any(t.is_alive() and getattr(t, 'handoff_worker', None) is not None for t in self.threads):
                            self.auto_workers.update(queue)
                            self.threads.append(thread); thread.start()
            else:
                for row in state.get('native_handoffs', []):
                    if row['status'] == 'prepared' and row['worker'] not in attempted:
                        self.start_prepared_native(row['worker'])
        for index in sorted(pending):
            executor = self.executors[index]
            thread = threading.Thread(target=self._run, args=(index, executor), daemon=True)
            self.threads.append(thread)
            thread.start()
        if not pending:
            thread = threading.Thread(target=self._summarize, daemon=True)
            self.threads.append(thread); thread.start()

    def _auto_handoff(self, indices):
        try:
            self._auto_handoff_queue(indices)
        finally:
            with self.lock: self.auto_workers.difference_update(indices)

    def _auto_handoff_queue(self, indices):
        for index in indices:
            try:
                with self.lock:
                    if self.closed: return
                state = self.resume.snapshot()
                if any(row['status'] == 'unknown' for row in state.get('native_handoffs', []) + state.get('native_attempts', [])):
                    return
                if not any(row['worker'] == index and row['status'] == 'prepared' for row in state.get('native_handoffs', [])):
                    manager, agent, ref = self.auto_handoff_factory(index)
                    self.resume.handoff_native(index, manager, agent, ref)
                self._run_native(index)
                state = self.resume.snapshot()
                if not any(row['worker'] == index and row['status'] == 'responded' for row in state.get('native_attempts', [])):
                    return
            except Exception:
                with self.lock:
                    self.errors['native-' + str(index)] = '自動交接或接手未確認；請檢查原紀錄與保留工作樹，勿重試未知工作。'
                return
            finally:
                self._summarize()

    def _run(self, index, executor):
        try:
            self.resume.dispatch(index, self.key_resolver, executor)
        except Exception as exc:
            message = executor.failure_detail or ('無法取得已保存金鑰；請確認保存狀態與本機憑證服務。' if str(exc) == 'Credential unavailable.' else '續跑未確認完成；請檢查紀錄、金鑰與供應商狀態。')
            with self.lock: self.errors[index] = message
        finally:
            with self.lock:
                self.remaining.discard(index)
                last = not self.remaining and not self.closed
            if last: self._summarize()

    def _summarize(self):
        if not hasattr(self.resume, 'summarize'): return
        try:
            state = self.resume.snapshot()
            if (state.get('summary', {}).get('status') != 'pending'
                    or (getattr(self.resume, 'allow_replan', False) and (state.get('plan') or {}).get('status') != 'responded')
                    or any(item['status'] != 'responded' for item in state['attempts'])):
                return
            if any(item['status'] == 'pending' for item in state.get('update_attempts', [])):
                with self.lock:
                    if self.closed or self.updates_running: return
                    self.updates_running = True
                    resolver = self.key_resolver
                try:
                    for item in state['update_attempts']:
                        if item['status'] == 'pending':
                            self.resume.dispatch_update(item['id'], resolver, self.update_executor)
                        elif item['status'] != 'responded':
                            break
                except Exception as exc:
                    message = getattr(self.update_executor, 'failure_detail', None) or ('無法取得已保存金鑰；請確認保存狀態與本機憑證服務。' if str(exc) == 'Credential unavailable.' else '更新續跑未確認；請查看狀態，勿重送未知工作。')
                    with self.lock: self.errors['update-' + item['id']] = message
                    return
                finally:
                    with self.lock: self.updates_running = False
                state = self.resume.snapshot()
            if (state.get('summary', {}).get('status') != 'pending'
                    or (getattr(self.resume, 'allow_native_handoff', False) and state.get('blocked'))
                    or any(item['status'] == 'pending' for item in state.get('update_attempts', []))
                    or any(item['status'] != 'responded' for item in state['attempts'])):
                return
            with self.lock:
                if self.closed or self.summary_started or self.updates_running: return
                self.summary_started = True
                resolver = self.key_resolver
            self.resume.summarize(resolver, self.summary_executor)
        except Exception:
            with self.lock: self.errors['summary'] = self.summary_executor.failure_detail or '彙整未確認完成；請檢查紀錄與供應商狀態。'

    def snapshot(self):
        with self.lock:
            closed = self.closed; errors = dict(self.errors)
            active = any(thread.is_alive() for thread in self.threads)
            native_executors = list(self.native_executors.values())
        state = {'status':'stopping' if active else 'stopped'} if closed else self.resume.snapshot()
        state['errors'] = errors
        state['active'] = active
        state['cleanup_failed'] = self.cleanup_failed or getattr(self.resume, 'cleanup_uncertain', False) or self.plan_executor.cleanup_failed or self.summary_executor.cleanup_failed or self.update_executor.cleanup_failed or any(executor.cleanup_failed for executor in self.executors.values()) or any(getattr(executor, 'cleanup_failed', False) for executor in native_executors)
        state['team_id'] = self.resume.team
        state['request_id'] = self.resume.request_id
        return state

    def close(self):
        with self.lock:
            if self.closed: return
            self.closed = True
            self.key_resolver = None
            native_executors = list(self.native_executors.values())
        for executor in [*self.executors.values(), *native_executors, self.plan_executor, self.summary_executor, self.update_executor]:
            try: executor.close()
            except Exception:
                with self.lock: self.cleanup_failed = True
        self.resume.close()
