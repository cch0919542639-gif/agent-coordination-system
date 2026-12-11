"""Parallel model teams using owned sessions and separate native worktrees."""
import json
from pathlib import Path
import secrets
import re
import threading
import time

from .agent_control import AgentSession, DIRECT_404_REASONS
from .team_workspace import base_revision, changes, provision, run_id, validate_base


def summary_failure(agent):
    """Publish only fixed categories; provider text and exception details stay private."""
    try:
        error = agent.snapshot().get('error')
    except Exception:
        return '彙整失敗，無法確認原因。'
    return safe_failure(error)


def safe_failure(error):
    """Convert untrusted errors to fixed, non-secret diagnostic categories."""
    if error == '直接模型請求逾時；工作階段已停止，請重新連線。':
        return '彙整模型請求逾時；工作者結果已保留。'
    if error == '模型供應商連線逾時。':
        return '彙整模型供應商連線逾時；工作者結果已保留。'
    if error == '模型供應商連線失敗。':
        return '彙整模型供應商連線失敗；工作者結果已保留。'
    if error == 'Agent 達到回覆長度上限，回覆可能不完整。':
        return '彙整模型回覆達到長度上限；工作者結果已保留。'
    if error == 'Agent 拒絕了這次請求。':
        return '彙整模型拒絕了請求；工作者結果已保留。'
    if isinstance(error, str):
        match = re.match(r'^Agent 請求失敗（HTTP (400|401|403|404|408|413|429|500|502|503|504)）。', error)
        if match:
            status = int(match.group(1))
            if status == 404:
                prefix = 'Agent 請求失敗（HTTP 404）。'
                for known in DIRECT_404_REASONS.values():
                    if error == prefix + known:
                        return '彙整模型請求失敗（HTTP 404）。' + known
            hint = ('請檢查額度或稍後再試。' if status == 429 else
                    '請檢查授權與金鑰。' if status in (401, 403) else
                    '請檢查模型、隱私設定與端點。' if status == 404 else
                    '請檢查請求或供應商服務狀態。')
            return '彙整模型請求失敗（HTTP ' + str(status) + '）；' + hint
    return '彙整失敗，無法確認原因；工作者結果已保留。'


class ModelTeam:
    def __init__(self, root, task, configs, workspace_manager=None, workspace_base=None, workspace_ref='HEAD', recovery_store=None, recovery_user=None, recovery_project=None, native_fence_marker=None):
        self.lock = threading.RLock()
        self.cancelled = threading.Event()
        self.cleanup_lock = threading.Lock()
        self.cleaned_agents = set()
        self.cleanup_finished = False
        self.provisioning = False
        self.outcome = None
        self.instance_id = secrets.token_urlsafe(24)
        self.phase = 'starting'
        self.error = None
        self.summary = ''
        self.updates = []
        self.native_updates = {}
        self.reserved_workers = set()
        self.assignments = [dict(kind=c.get('kind', 'direct'), provider=c['provider'], base_url=c['base_url'], privacy=c['privacy'], model=c['models'][0], workspace='', changes=[], activity=[], permission=None, task='', phase='starting', result='', error=None) for c in configs]
        self.workspace_snapshot_epochs = [0] * len(self.assignments)
        for row in self.assignments:
            if row['kind'] != 'direct': row['workspace_snapshot'] = 'not_collected'
            if row['kind'] == 'opencode': row['workspace_scope'] = 'unverified'
        self.agents = []
        self.root = root
        self.workspace_manager = workspace_manager
        self.workspace_base = workspace_base
        self.workspace_ref = workspace_ref
        self.base_sha = None
        self.task = task
        self.configs = configs
        self.recovery_store = recovery_store; self.recovery_user = recovery_user; self.recovery_project = recovery_project
        if native_fence_marker is not None and (not recovery_store or not re.fullmatch(r'[0-9a-f]{32}', native_fence_marker)):
            raise ValueError('Invalid native recovery evidence.')
        self.native_fence_marker = native_fence_marker
        self.recovery_revision = 0; self.operations = []; self.open_operations = {}
        self.recovery_lease = None
        try:
            if recovery_store: self.recovery_lease = recovery_store.acquire_lease(recovery_user, recovery_project, self.instance_id)
            self.persist()
        except Exception:
            if self.recovery_lease: self.recovery_lease.close()
            raise
        threading.Thread(target=self.run, daemon=True).start()

    def persist(self):
        if not getattr(self, 'recovery_store', None): return
        with self.lock:
            def clean(value):
                return value if isinstance(value, str) else ''
            workers = []
            for row in self.assignments:
                workspace = Path(row['workspace']).name if row['workspace'] else None
                workers.append(dict(kind=row['kind'], provider=row['provider'], base_url=row['base_url'], privacy=row['privacy'], model=row['model'] or '',
                                    phase=row['phase'], task=clean(row['task']), result=clean(row['result']), workspace_id=workspace,
                                    attempt=row.get('attempt', 0), error_code='unknown' if row['error'] else None))
                if row.get('workspace_scope'): workers[-1]['workspace_scope'] = row['workspace_scope']
                if row.get('recovery'):
                    recovery = row['recovery']
                    workers[-1]['recovery'] = dict(worker=recovery['worker'], status=recovery['status'], reason=clean(recovery.get('reason')),
                                                   original_result=clean(recovery.get('original_result')))
            updates = []
            for item in self.updates:
                update = dict(id=item['id'], status=item['status'], text=clean(item['text']), result=clean(item.get('result', '')))
                for name in ('target', 'cancel_turn', 'original_result', 'task', 'worker'):
                    if name in item: update[name] = clean(item[name]) if name in ('original_result', 'task') else item[name]
                updates.append(update)
            operations = [dict(op, result=clean(op['result'])) for op in self.operations]
            record = dict(team_id=self.instance_id, revision=self.recovery_revision + 1, phase=self.phase, task=clean(self.task),
                          summary=clean(self.summary), base_sha=self.base_sha, workers=workers, updates=updates, operations=operations)
            if getattr(self, 'recovery_lease', None) is not None: record['lease_version'] = 1
            if getattr(self, 'native_fence_marker', None): record['native_fence'] = dict(version=1, marker=self.native_fence_marker)
            try:
                self.recovery_store.save(self.recovery_user, self.recovery_project, record, expected_revision=self.recovery_revision or None)
                self.recovery_revision += 1
            except Exception:
                self.cancelled.set(); self.outcome = 'failed'; self.error = '無法保存恢復紀錄；未繼續派工。'
                raise

    def begin_operation(self, index, kind):
        if not getattr(self, 'recovery_store', None): return None
        with self.lock:
            if self.cancelled.is_set() and kind != 'cleanup': raise ValueError('stopped')
            # Reserve 24 entries for up to six workers' stop/retry/final cleanup.
            if len(self.operations) >= (128 if kind == 'cleanup' else 104):
                self.cancelled.set(); self.outcome = 'failed'; self.phase = 'cleaning'
                self.error = '恢復紀錄已達上限，停止接收新工作並保留清理空間。'
                self.persist()
                raise ValueError('Recovery operation limit reached.')
            op = dict(worker=index, kind=kind, status='intent', result='')
            self.operations.append(op)
            self.persist()
            return op

    def complete_operation(self, op, result=''):
        if op is None: return
        with self.lock:
            op.update(status='receipt', result=result or '')
            self.persist()

    def snapshot(self):
        with self.lock:
            return dict(instance_id=self.instance_id, phase=self.phase, error=self.error, summary=self.summary, base_sha=self.base_sha,
                        assignments=[dict(x) for x in self.assignments], updates=[dict(x) for x in self.updates])

    def collect_workspace(self, index, *, after_cancel=False):
        """Collect one bounded observation; a newer attempt always wins."""
        with self.lock:
            if self.cancelled.is_set() and not after_cancel: return
            row = self.assignments[index]
            self.workspace_snapshot_epochs[index] += 1
            epoch = self.workspace_snapshot_epochs[index]
            row.update(workspace_snapshot='stale_or_unknown', workspace_snapshot_ms=None)
            path, base = row['workspace'], self.base_sha
        try:
            paths = changes(self.workspace_manager, path, base)
        except Exception:
            with self.lock:
                if self.workspace_snapshot_epochs[index] == epoch and (after_cancel or not self.cancelled.is_set()):
                    row.update(changes=[], workspace_snapshot='failed', workspace_snapshot_ms=None)
            raise
        with self.lock:
            if self.workspace_snapshot_epochs[index] == epoch and (after_cancel or not self.cancelled.is_set()):
                row.update(changes=paths, workspace_snapshot='collected', workspace_snapshot_ms=time.time_ns() // 1_000_000)

    def invalidate_workspace(self, index, *, after_cancel=False):
        with self.lock:
            if self.cancelled.is_set() and not after_cancel: return
            self.workspace_snapshot_epochs[index] += 1
            self.assignments[index].update(changes=[], workspace_snapshot='failed', workspace_snapshot_ms=None)

    def update(self, update_id, text, worker=None):
        with self.lock:
            for item in self.updates:
                if item['id'] == update_id:
                    if item['text'] != text or item.get('target') != worker: raise ValueError('Conflicting update.')
                    return
            if self.cancelled.is_set() or self.phase not in ('starting', 'planning', 'running') or len(self.updates) >= 10:
                raise ValueError('Updates unavailable.')
            if worker is None:
                self.updates.append(dict(id=update_id, text=text, status='queued', error=None, result=''))
                self.persist()
                return
            if (type(worker) is not int or worker < 0 or worker >= len(self.agents)
                    or self.assignments[worker]['kind'] == 'direct' or self.assignments[worker]['phase'] != 'running'
                    or worker in self.native_updates):
                raise ValueError('Native worker unavailable.')
            item = dict(id=update_id, text=text, target=worker, status='cancelling', error=None, result='')
            self.updates.append(item)
            self.native_updates[worker] = item
            try:
                op = self.begin_operation(worker, 'cancel')
                item['cancel_turn'] = self.agents[worker].request_cancel()
                item['cancel_operation'] = op
                self.persist()
            except Exception:
                self.native_updates.pop(worker, None)
                item.update(status='failed', error='無法確認原生工作已中止；請檢查保留的成果。')

    def run_updates(self, planner, final=True):
        while True:
            with self.lock:
                if self.cancelled.is_set(): return
                item = next((x for x in self.updates if x['status'] == 'queued'), None)
                if item is None:
                    if final:
                        self.phase = 'summarizing'
                        self.persist()
                    return
                rows = [dict(x) for x in self.assignments]
                if not final and (rows[0]['phase'] != 'done' or planner.snapshot()['phase'] != 'ready' or planner.snapshot().get('error')):
                    return
                item['status'] = 'planning'
            try:
                ready = [i for i, (row, agent) in enumerate(zip(rows, self.agents))
                         if row['kind'] == 'direct' and row['phase'] == 'done' and (i == 0 or i not in self.reserved_workers) and agent.snapshot()['phase'] == 'ready' and not agent.snapshot().get('error')]
                if not ready or planner.snapshot()['phase'] != 'ready' or planner.snapshot().get('error'):
                    raise ValueError('規劃模型或文字工作者無法使用；更新未執行。')
                material = '\n'.join(f"工作者 {i+1}：{row['task'][:1000]}；結果：{row['result'][:1000]}" for i, row in enumerate(rows))
                self.send(planner, '根據任務更新，從可用的純文字工作者選一位處理。無法僅以文字完成時，worker 填 null。只輸出 JSON 物件，格式 {"worker": 工作者編號或 null, "task": "具體子任務"}。不要指派檔案修改或工具操作。可用編號：' + ','.join(str(i+1) for i in ready) + '\n原任務：' + self.task + '\n既有分工：\n' + material + '\n更新：' + item['text'])
                raw = self.wait_ready(planner)['response']
                fenced = re.fullmatch(r'\s*```(?:json)?\s*(.*?)\s*```\s*', raw, re.DOTALL | re.IGNORECASE)
                plan = json.loads(fenced.group(1) if fenced else raw)
                if not isinstance(plan, dict) or set(plan) != {'worker', 'task'} or type(plan['worker']) is not int or plan['worker'] - 1 not in ready or not isinstance(plan['task'], str) or not 1 <= len(plan['task'].strip()) <= 6000:
                    raise ValueError('更新無法安全分派給可用的文字工作者，請人工處理。')
                target = plan['worker'] - 1
                while True:
                    with self.lock:
                        if self.cancelled.is_set(): return
                        if target == 0 or target not in self.reserved_workers:
                            state = self.agents[target].snapshot()
                            if state['phase'] != 'ready' or state.get('error'):
                                raise ValueError('工作者忙碌，更新未分派。')
                            if target != 0: self.reserved_workers.add(target)
                            item.update(status='running', worker=target + 1, task=plan['task'])
                            break
                    self.cancelled.wait(.1)
                try:
                    self.send(self.agents[target], '這是新增的獨立文字任務。不要聲稱執行了工具或操作。\n原任務：' + self.task + '\n使用者更新：' + item['text'] + '\n子任務：' + plan['task'])
                    result = self.wait_ready(self.agents[target])['response']
                finally:
                    if target != 0:
                        with self.lock: self.reserved_workers.discard(target)
                if not result: raise ValueError('工作者沒有回覆；更新未完成。')
                with self.lock:
                    if self.cancelled.is_set(): return
                    item.update(status='responded', result=result)
                    self.persist()
            except Exception as exc:
                with self.lock:
                    if self.cancelled.is_set(): return
                    item.update(status='failed', error=str(exc) if str(exc) in ('規劃模型或文字工作者無法使用；更新未執行。', '更新無法安全分派給可用的文字工作者，請人工處理。', '工作者沒有回覆；更新未完成。') else '更新處理失敗；請檢查模型狀態並人工處理。')
                    self.persist()

    def close(self):
        with self.lock:
            self.cancelled.set()
            if not self.cleanup_finished:
                self.outcome = 'stopped'; self.phase = 'stopping'
        self.finish_cleanup()

    def finish_cleanup(self):
        with self.cleanup_lock:
            if self.cleanup_finished: return
            failed = False; workspace_error = False
            for i, agent in enumerate(self.agents):
                try:
                    if id(agent) not in getattr(self, 'cleaned_agents', set()):
                        cleanup_op = None; journal_failed = False
                        try: cleanup_op = self.begin_operation(i, 'cleanup')
                        except Exception: failed = True; journal_failed = True
                        agent.close()
                        done = getattr(agent, 'cleanup_done', None)
                        if (done is not None and not done.wait(10)) or getattr(agent, 'cleanup_failed', False) or getattr(agent, 'workspace_alert_error', False):
                            failed = True
                            if i < len(getattr(self, 'assignments', [])) and self.assignments[i]['kind'] != 'direct': self.invalidate_workspace(i, after_cancel=True)
                            continue
                        self.complete_operation(cleanup_op)
                        if not journal_failed:
                            if not hasattr(self, 'cleaned_agents'): self.cleaned_agents = set()
                            self.cleaned_agents.add(id(agent))
                    row = self.assignments[i]
                    if row['kind'] != 'direct' and row['workspace']:
                        try:
                            self.collect_workspace(i, after_cancel=True)
                        except Exception:
                            workspace_error = True
                            with self.lock: row['error'] = '無法確認工作目錄的版本或變更，請人工檢查。'
                except Exception:
                    failed = True
                    if i < len(getattr(self, 'assignments', [])) and self.assignments[i]['kind'] != 'direct': self.invalidate_workspace(i, after_cancel=True)
            with self.lock:
                if getattr(self, 'provisioning', False) and not failed:
                    self.phase = 'stopping'
                    return
                for item in getattr(self, 'updates', []):
                    if item['status'] == 'queued':
                        item.update(status='paused', error='團隊已停止；此更新尚未送出，可在續跑時接續。')
                    elif item['status'] in ('planning', 'running', 'cancelling'):
                        item.update(status='failed', error='團隊已停止或無法繼續；此更新未確認完成。')
                for row in getattr(self, 'assignments', []):
                    recovery = row.get('recovery')
                    if recovery and recovery['status'] == 'running':
                        recovery.update(status='failed', error='團隊已停止或無法繼續；接手結果未確認。')
                self.cleanup_finished = True
                if failed:
                    self.phase = 'cleanup_failed'; self.error = '無法確認模型程序已停止，請檢查主控台程序。'
                elif workspace_error:
                    self.phase = 'failed'; self.error = '工作目錄驗證失敗，請人工檢查保留的成果。'
                else:
                    self.phase = self.outcome or 'failed'
                try: self.persist()
                except Exception:
                    self.phase = 'cleanup_failed'
                    self.error = '無法保存程序停止狀態；請檢查保留的成果。'
                if self.phase != 'cleanup_failed' and getattr(self, 'recovery_lease', None):
                    self.recovery_lease.close(); self.recovery_lease = None

    def send(self, agent, text):
        with self.lock:
            if self.cancelled.is_set(): raise ValueError('stopped')
            if getattr(self, 'recovery_store', None):
                index = self.agents.index(agent)
                self.assignments[index]['attempt'] = self.assignments[index].get('attempt', 0) + 1
                op = self.begin_operation(index, 'prompt')
                self.open_operations[id(agent)] = op
            agent.prompt(text)

    def record_reply(self, agent, state):
        if not getattr(self, 'recovery_store', None): return
        with self.lock:
            op = self.open_operations.pop(id(agent), None)
            self.complete_operation(op, state.get('response') or '')

    def answer(self, index, token, choice):
        with self.lock:
            if (self.cancelled.is_set() or type(index) is not int or index < 0
                    or index >= len(self.agents) or not isinstance(token, str)):
                raise ValueError('Expired permission.')
            agent = self.agents[index]
            with agent.lock:
                if not agent.permission or agent.permission.get('token') != token:
                    raise ValueError('Expired permission.')
                op = self.begin_operation(index, 'permission')
                agent.answer(choice)
                self.complete_operation(op)

    def stop_worker(self, agent):
        with self.cleanup_lock:
            if id(agent) in self.cleaned_agents: return
            failed = False; op = None
            try: op = self.begin_operation(self.agents.index(agent), 'cleanup')
            except Exception: failed = True
            agent.close()
            done = getattr(agent, 'cleanup_done', None)
            if (done is not None and not done.wait(10)) or getattr(agent, 'cleanup_failed', False) or getattr(agent, 'workspace_alert_error', False):
                raise ValueError('無法確認 Agent 程序已停止。')
            if failed: raise ValueError('無法保存程序停止狀態。')
            self.complete_operation(op)
            self.cleaned_agents.add(id(agent))

    def wait_ready(self, agent):
        deadline = time.monotonic() + 125
        while not self.cancelled.wait(.1) and time.monotonic() < deadline:
            state = agent.snapshot()
            if state['phase'] == 'ready':
                self.record_reply(agent, state)
                if state['error']: raise ValueError(state['error'])
                return state
            if state['phase'] in ('failed', 'stopped'): raise ValueError(state['error'] or '模型工作階段已停止。')
        raise ValueError('模型工作階段已停止或逾時。')

    def wait_worker(self, index, agent):
        checkpoint_at = 0
        checkpointed = ''
        while not self.cancelled.wait(.1):
            state = agent.snapshot()
            if state.get('permission'):
                with agent.lock:
                    state = agent.snapshot()
                    if state.get('permission') and agent.permission:
                        state['permission']['token'] = agent.permission['token']
            with self.lock:
                self.assignments[index]['activity'] = state.get('activity') or []
                self.assignments[index]['permission'] = state.get('permission')
                response = state.get('response') or ''
                if response != checkpointed and time.monotonic() >= checkpoint_at:
                    self.assignments[index]['result'] = response
                    self.persist()
                    checkpointed = response
                    checkpoint_at = time.monotonic() + 2
            if state['phase'] == 'ready':
                self.record_reply(agent, state)
                with self.lock: updating = index in self.native_updates
                if state['error'] and not (updating and state.get('cancel_status') == 'confirmed'): raise ValueError(state['error'])
                return state
            if state['phase'] in ('failed', 'stopped'):
                raise ValueError(state['error'] or '模型工作階段已停止。')
        raise ValueError('任務已停止。')

    def recover_transient_failures(self, threads, planner=None):
        attempted = set()
        drained = False
        update_thread = None
        while not self.cancelled.is_set():
            if planner is not None and (update_thread is None or not update_thread.is_alive()):
                with self.lock:
                    can_update = (any(x['status'] == 'queued' for x in self.updates) and self.assignments[0]['phase'] == 'done'
                                  and 0 not in self.reserved_workers and planner.snapshot()['phase'] == 'ready' and not planner.snapshot().get('error'))
                    if can_update: self.reserved_workers.add(0)
                if can_update:
                    def process_updates():
                        try: self.run_updates(planner, final=False)
                        finally:
                            with self.lock: self.reserved_workers.discard(0)
                    update_thread = threading.Thread(target=process_updates, daemon=True)
                    update_thread.start()
            with self.lock:
                rows = [dict(row) for row in self.assignments]
            choice = None
            for i, row in enumerate(rows):
                if i in attempted or row['kind'] != 'direct' or row['phase'] != 'failed' or not re.match(r'^Agent 請求失敗（HTTP (408|429|500|502|503|504)）。', row.get('error') or ''):
                    continue
                for j, other in enumerate(rows):
                    state = self.agents[j].snapshot()
                    if j != i and other['kind'] == 'direct' and other['phase'] == 'done' and other['provider'] != row['provider'] and j not in self.reserved_workers and state['phase'] == 'ready' and not state.get('error'):
                        choice = (i, j); break
                if choice: break
            if choice:
                i, j = choice
                reason = safe_failure(rows[i]['error']).replace('彙整模型', '工作者')
                with self.lock:
                    if self.cancelled.is_set(): return
                    if j in self.reserved_workers: continue
                    self.reserved_workers.add(j)
                    attempted.add(i)
                    self.assignments[i]['recovery'] = dict(status='running', worker=j+1, reason=reason, error=None, original_result=rows[i]['result'])
                try:
                    self.send(self.agents[j], '先前文字工作者遇到供應商錯誤，請接手以下獨立文字任務。不要聲稱執行了工具或操作。\n總任務：' + self.task + '\n子任務：' + rows[i]['task'])
                    result = self.wait_ready(self.agents[j])['response']
                    if not result: raise ValueError('empty')
                    with self.lock:
                        if self.cancelled.is_set(): return
                        self.assignments[i].update(phase='done', result=result, error=None)
                        self.assignments[i]['recovery']['status'] = 'done'
                except Exception:
                    with self.lock:
                        if self.cancelled.is_set(): return
                        self.assignments[i]['recovery'].update(status='failed', error='接手失敗；請檢查模型狀態並人工處理。')
                finally:
                    with self.lock: self.reserved_workers.discard(j)
                continue
            if not any(thread.is_alive() for thread in threads):
                if update_thread is not None and update_thread.is_alive():
                    self.cancelled.wait(.1)
                    continue
                if drained: return
                for thread in threads: thread.join()
                drained = True
                continue
            self.cancelled.wait(.1)

    def run(self):
        try:
            if any(c.get('kind', 'direct') != 'direct' for c in self.configs):
                if self.workspace_manager is None: raise ValueError('工作區未設定。')
                self.base_sha = self.workspace_base or base_revision(self.workspace_manager, self.workspace_ref)
                validate_base(self.workspace_manager, self.base_sha, self.workspace_ref)
            requested_models = [c['models'][0] for c in self.configs]
            for i, config in enumerate(self.configs):
                kind = config.get('kind', 'direct')
                if kind != 'direct':
                    identifier = run_id(i)
                    with self.lock:
                        if self.cancelled.is_set(): return
                        self.assignments[i]['workspace'] = str(self.workspace_manager.path(identifier))
                        self.provisioning = True
                        op = self.begin_operation(i, 'provision')
                    try: path = provision(self.workspace_manager, self.base_sha, identifier, self.workspace_ref)
                    except Exception:
                        with self.lock:
                            self.assignments[i].update(phase='failed', error='無法建立或確認工作目錄；已建立的資料會保留。')
                        raise
                    else:
                        self.complete_operation(op)
                    finally:
                        with self.lock: self.provisioning = False
                with self.lock:
                    if self.cancelled.is_set(): return
                    spawn_op = self.begin_operation(i, 'spawn')
                    if kind == 'direct':
                        agent = AgentSession('direct', self.root, direct_config=config)
                    elif kind == 'opencode':
                        alert_handler = (lambda status, index=i, incident=secrets.token_hex(16): self.recovery_store.workspace_alert(self.recovery_user, self.recovery_project, self.instance_id, index, incident, status)) if self.recovery_store else None
                        agent = AgentSession(kind, path, workspace_guard=True, workspace_alert_handler=alert_handler)
                    else:
                        agent = AgentSession(kind, path)
                    self.agents.append(agent)
                    if spawn_op is not None: self.open_operations[id(agent)] = spawn_op
            self.configs = []
            del config
            for i, agent in enumerate(self.agents):
                try:
                    state = self.wait_ready(agent)
                    requested = requested_models[i]
                    if self.assignments[i]['kind'] != 'direct' and requested and requested != state.get('model'):
                        select_op = self.begin_operation(i, 'select')
                        if select_op is not None: self.open_operations[id(agent)] = select_op
                        agent.select(requested)
                        state = self.wait_ready(agent)
                        if state['model'] != requested: raise ValueError('Agent 未確認指定模型。')
                    with self.lock: self.assignments[i].update(model=state.get('model') or requested, phase='ready')
                    self.persist()
                except Exception:
                    with self.lock:
                        self.assignments[i].update(phase='failed', error=agent.snapshot().get('error') or '工作者未能啟動或確認指定模型。')
                    raise
            with self.lock:
                if self.cancelled.is_set(): return
                self.phase = 'planning'
                self.persist()
            planner = self.agents[0]
            abilities = ', '.join('模型 ' + str(i + 1) + (' 可在獨立工作目錄使用工具' if row['kind'] != 'direct' else ' 僅能文字回覆') for i, row in enumerate(self.assignments))
            self.send(planner, '將以下總任務拆成 ' + str(len(self.agents)) + ' 個可獨立並行的子任務，依各模型能力分配，並避免它們修改同一項成果。只輸出 JSON 字串陣列，順序與模型相同、數量必須完全相同。能力：' + abilities + '\n總任務：\n' + self.task)
            raw = self.wait_ready(planner)['response']
            fenced = re.fullmatch(r'\s*```(?:json)?\s*(.*?)\s*```\s*', raw, re.DOTALL | re.IGNORECASE)
            parts = json.loads(fenced.group(1) if fenced else raw)
            if (not isinstance(parts, list) or len(parts) != len(self.agents)
                    or any(not isinstance(x, str) or not 1 <= len(x.strip()) <= (3500 if row['kind'] != 'direct' else 8000)
                           for x, row in zip(parts, self.assignments))):
                raise ValueError('規劃模型未回傳有效的子任務清單。')
            with self.lock:
                if self.cancelled.is_set(): return
                self.phase = 'running'
                for row, part in zip(self.assignments, parts): row.update(task=part, phase='pending')
                self.persist()
            submitted = []
            for i, (agent, part) in enumerate(zip(self.agents, parts)):
                try:
                    instruction = ('這是分工中的獨立任務。僅在目前工作目錄操作，不要執行 git commit、merge 或 push。回報實際變更及測試；不要聲稱執行了未執行的操作。' if self.assignments[i]['kind'] != 'direct' else '這是分工中的獨立文字任務。請明確說明限制，不要聲稱執行了未執行的工具或操作。')
                    self.send(agent, instruction + '\n總任務：' + self.task + '\n你的子任務：' + part)
                except Exception:
                    if self.cancelled.is_set(): return
                    state = agent.snapshot()
                    stop_unconfirmed = False
                    if self.assignments[i]['kind'] != 'direct':
                        try:
                            self.stop_worker(agent)
                        except Exception:
                            stop_unconfirmed = True
                            self.invalidate_workspace(i)
                        else:
                            try: self.collect_workspace(i)
                            except Exception: pass  # The collector records failure for its own generation.
                        state = agent.snapshot()
                    with self.lock:
                        row = self.assignments[i]
                        if self.cancelled.is_set(): return
                        row.update(phase='failed', error='無法送出子任務。')
                        if state.get('workspace_deviation'):
                            warning = ('偵測到疑似工作範圍偏移，告警保存及程序停止均未確認；請立即人工檢查。' if state.get('workspace_alert_error') and getattr(agent, 'cleanup_failed', False) else
                                       '偵測到疑似工作範圍偏移，但無法保存告警；請立即人工檢查程序與成果。' if state.get('workspace_alert_error') else
                                       '偵測到疑似工作範圍偏移，且程序停止或停止紀錄未確認；請立即人工檢查。'
                                       if stop_unconfirmed else '偵測到疑似工作範圍偏移；請人工核對工作範圍及成果。')
                            row.update(workspace_scope='deviation_detected', result=state.get('response') or '', error=warning)
                else:
                    with self.lock: self.assignments[i]['phase'] = 'running'
                    submitted.append((i, agent))
            def collect(i, agent):
                native_update = None
                try:
                    state = self.wait_worker(i, agent)
                    with self.lock:
                        native_update = self.native_updates.get(i)
                        if native_update:
                            if state.get('cancel_turn') != native_update.get('cancel_turn') or state.get('cancel_status') not in ('confirmed', 'completed'):
                                raise ValueError('原生工作中止結果未確認。')
                            self.complete_operation(native_update.get('cancel_operation'))
                            native_update.update(status='running', original_result=state.get('response') or '')
                    if native_update:
                        self.send(agent, '使用者更新了目前工作。請以現有工作成果為基礎繼續，遵守原工作目錄與禁止提交、合併及推送的限制。更新：\n' + native_update['text'])
                        state = self.wait_worker(i, agent)
                    if not state['response']: raise ValueError('模型沒有回覆。')
                    if self.assignments[i]['kind'] != 'direct':
                        self.stop_worker(agent)
                        if agent.snapshot().get('workspace_deviation'):
                            raise ValueError('偵測到疑似工作範圍偏移；請人工核對工作範圍及成果。')
                    if self.assignments[i]['kind'] != 'direct': self.collect_workspace(i)
                    with self.lock:
                        if self.cancelled.is_set(): return
                        self.assignments[i].update(phase='done', result=state['response'])
                        if native_update:
                            native_update.update(status='responded', result=state['response'])
                            self.native_updates.pop(i, None)
                        self.persist()
                except Exception as exc:
                    with self.lock:
                        if self.cancelled.is_set(): return
                    state = agent.snapshot()
                    stop_unconfirmed = False
                    if self.assignments[i]['kind'] != 'direct':
                        try:
                            self.stop_worker(agent)
                        except Exception:
                            stop_unconfirmed = True
                            self.invalidate_workspace(i)
                        else:
                            try: self.collect_workspace(i)
                            except Exception: pass  # The collector records failure for its own generation.
                        final_state = agent.snapshot()
                        if final_state.get('workspace_deviation'):
                            state = final_state
                            exc = ValueError('偵測到疑似工作範圍偏移，告警保存及程序停止均未確認；請立即人工檢查。' if state.get('workspace_alert_error') and getattr(agent, 'cleanup_failed', False) else '偵測到疑似工作範圍偏移，但無法保存告警；請立即人工檢查程序與成果。' if state.get('workspace_alert_error') else '偵測到疑似工作範圍偏移，且程序停止或停止紀錄未確認；請立即人工檢查。' if stop_unconfirmed else '偵測到疑似工作範圍偏移；請人工核對工作範圍及成果。')
                    with self.lock:
                        row = self.assignments[i]
                        if self.cancelled.is_set(): return
                        row.update(phase='failed', error=str(exc)[:300])
                        pending_update = self.native_updates.pop(i, None)
                        if pending_update:
                            pending_update.setdefault('original_result', state.get('response') or '')
                            pending_update.update(status='failed', error='原生工作更新未確認完成；請檢查保留的成果。', result=state.get('response') or '')
                        if row['kind'] == 'direct': row['result'] = state.get('response') or ''
                        if state.get('workspace_deviation'):
                            row['workspace_scope'] = 'deviation_detected'
                            row['result'] = state.get('response') or ''
                        self.persist()
            threads = [threading.Thread(target=collect, args=(i, agent), daemon=True) for i, agent in submitted]
            for thread in threads: thread.start()
            self.recover_transient_failures(threads, planner)
            for thread in threads: thread.join()
            if self.cancelled.is_set(): return
            self.run_updates(planner)
            with self.lock:
                if self.cancelled.is_set(): return
                rows = [dict(x) for x in self.assignments]
            summary_ok = False
            if planner.snapshot()['phase'] == 'ready':
                try:
                    instruction = ('請區分工作者回報與你無法自行查證的事項，不要虛構已執行的工具或操作。' if any(row['kind'] != 'direct' for row in rows) else '不要宣稱工具或動作已執行。')
                    for attempt, limit in enumerate((4000, 1000)):
                        per_result = min(limit, 18000 // max(1, len(rows) + len(self.updates)))
                        material = '\n'.join('模型 ' + str(i + 1) + '：' + ((row['result'][:per_result] + (' [結果已截短，請查看完整結果]' if len(row['result']) > per_result else '') + (f" [{row['recovery']['reason']} 工作者 {row['recovery']['worker']} 已接手]" if row.get('recovery', {}).get('status') == 'done' else '')) if row['phase'] == 'done' else '此子任務失敗；' + safe_failure(row.get('error')).replace('彙整模型', '工作者').replace('彙整失敗', '工作者失敗')) for i, row in enumerate(rows))
                        material += '\n' + '\n'.join('任務更新：' + item['text'][:500] + (' [更新已截短]' if len(item['text']) > 500 else '') + '；' + (item['result'][:per_result] + (' [結果已截短]' if len(item['result']) > per_result else '') if item['status'] == 'responded' else '處理失敗') for item in self.updates)
                        self.send(planner, '請根據以下子任務結果彙整總任務，明確指出缺漏及不確定性。請精簡回覆，最多 800 字；不要重複完整結果。' + instruction + '\n總任務：' + self.task + '\n結果：\n' + material)
                        try:
                            summary = self.wait_ready(planner)['response']
                            break
                        except ValueError:
                            if attempt or self.cancelled.is_set() or planner.snapshot().get('error') != 'Agent 達到回覆長度上限，回覆可能不完整。':
                                raise
                    if not summary or summary == '彙整失敗，請查看各模型的個別結果。': raise ValueError('invalid summary')
                    if any(row['phase'] == 'done' and len(row['result']) > per_result for row in rows) or any(len(item['text']) > 500 or len(item['result']) > per_result for item in self.updates):
                        summary += '\n\n（部分工作者結果已截短後送交彙整；請查看完整結果。）'
                    with self.lock:
                        if self.cancelled.is_set(): return
                        self.summary = summary
                        self.persist()
                    summary_ok = True
                except Exception:
                    reason = summary_failure(planner)
                    with self.lock:
                        if self.cancelled.is_set(): return
                        self.summary = '彙整失敗，請查看各模型的個別結果。'
                        self.error = reason
            with self.lock:
                if self.cancelled.is_set(): return
                if not self.summary:
                    self.summary = '彙整失敗，請查看各模型的個別結果。'
                    self.error = '彙整模型已停止或尚未就緒，未執行彙整；工作者結果已保留。'
                self.outcome = 'done' if all(x['phase'] == 'done' for x in self.assignments) and all(x['status'] == 'responded' for x in self.updates) and summary_ok else 'failed'
                self.phase = 'cleaning'
        except Exception as exc:
            with self.lock:
                if not self.cancelled.is_set():
                    if self.phase == 'planning':
                        reason = summary_failure(self.agents[0]) if self.agents[0].snapshot().get('error') else '規劃模型未回傳有效的子任務清單。'
                        self.error = reason.replace('彙整模型', '規劃模型').replace('彙整失敗', '規劃失敗').replace('工作者結果已保留。', '尚未分派子任務。')
                    else:
                        self.error = '模型連線或任務準備失敗；請查看各工作者狀態。'
                    self.outcome = 'failed'; self.phase = 'cleaning'
        finally:
            self.configs = []
            self.finish_cleanup()
