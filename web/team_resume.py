"""Recovery with an OS lease and durable, non-replayable intents.

This core does not create agents or retrieve credentials itself. The caller must
pass the authenticated user and the project digest derived from the trusted
repository root, never client-provided identity. Unknown operations remain
blocked; only provably unsent text updates are eligible for recovery.
"""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import threading

from .direct_model_bridge import valid_key
from .team_recovery_store import RecoveryError, _crypt, _entropy, _identity


_ID = re.compile(r'[A-Za-z0-9_-]{1,80}\Z')
_WORKSPACE = re.compile(r'team-[0-9a-f]{24}-[0-5]\Z')


class ResumeError(Exception):
    """A fixed, non-sensitive recovery error."""


class ResumeSession:
    """One claimed recovery of one previously leased run.

    A claim is permanent for the source run and only the same request ID and
    selection can reattach after a crash. An intent without receipt is unknown
    and is never resent. Holding the OS lease fences the original ModelTeam.
    """

    @staticmethod
    def lookup(store, user, project, team):
        """Find the durable claim after a client loses its request ID."""
        if not isinstance(team, str) or not _ID.fullmatch(team): raise ResumeError('Invalid recovery request.')
        try:
            owner, project_key = _identity(user, project)
            if store.load(user, project, team) is None: return None
            with closing(store._connect()) as db:
                present = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='team_resume_claims'").fetchone()
                if not present: return None
                columns = {row[1] for row in db.execute('PRAGMA table_info(team_resume_claims)')}
                native_column = 'native_handoff' if 'native_handoff' in columns else '0'
                plan_column = 'replan' if 'replan' in columns else '0'
                row = db.execute('SELECT request,revision,selection,' + native_column + ',' + plan_column + ' FROM team_resume_claims WHERE owner=? AND project=? AND team=?', (owner,project_key,team)).fetchone()
            if row is None: return None
            indices = json.loads(row[2])
            if (not isinstance(row[0], str) or not _ID.fullmatch(row[0]) or type(row[1]) is not int
                    or row[3] not in (0, 1) or row[4] not in (0, 1) or not isinstance(indices, list) or len(indices) > 6
                    or any(type(i) is not int or i < 0 or i > 5 for i in indices) or len(set(indices)) != len(indices)):
                raise ResumeError('Invalid recovery claim.')
            return dict(request_id=row[0], source_revision=row[1], worker_indices=indices, allow_native_handoff=bool(row[3]), allow_replan=bool(row[4]))
        except ResumeError: raise
        except Exception: raise ResumeError('Recovery is unavailable.') from None

    def __init__(self, store, user, project, team, request_id, indices, allow_unknown_direct=False, allow_native_handoff=False, allow_replan=False):
        if (not isinstance(team, str) or not _ID.fullmatch(team)
                or not isinstance(request_id, str) or not _ID.fullmatch(request_id)
                or not isinstance(indices, list) or len(indices) > 6
                or any(type(i) is not int or i < 0 for i in indices)
                or len(set(indices)) != len(indices) or type(allow_unknown_direct) is not bool or type(allow_native_handoff) is not bool or type(allow_replan) is not bool):
            raise ResumeError('Invalid recovery request.')
        self.lock = threading.RLock(); self.closed = False; self.inflight = 0; self.cleanup_uncertain = False; self.active_updates = set()
        self.store = store; self.user = user; self.project = project; self.team = team; self.request_id = request_id
        self.allow_native_handoff = allow_native_handoff
        self.allow_replan = allow_replan
        self.owner, self.project_key = _identity(user, project)
        self.lease = None
        try:
            self.lease = store.acquire_lease(user, project, team)
            source = store.load(user, project, team)
            if not source or source.get('lease_version') != 1:
                raise ResumeError('Source has no verifiable run lease.')
            if source['phase'] in ('done', 'cleanup_failed'):
                raise ResumeError('Source cannot be resumed safely.')
            workers = source['workers']
            if allow_replan:
                if (not allow_native_handoff or not indices or workers[0]['kind'] != 'direct'
                        or not any(w['kind'] != 'direct' for w in workers)
                        or any(w['task'].strip() or w['phase'] == 'done' for w in workers)
                        or workers[0]['attempt'] > 1 or any(w['attempt'] != 0 for w in workers[1:])
                        or sum(op['kind'] == 'prompt' and op['worker'] == 0 for op in source.get('operations', [])) > 1
                        or any(op['kind'] == 'prompt' and op['worker'] != 0 for op in source.get('operations', []))
                        or any(op['status'] != 'receipt' and not (op['worker'] == 0 and op['kind'] == 'prompt') for op in source.get('operations', []))
                        or any(w.get('workspace_scope') == 'deviation_detected' for w in workers)):
                    raise ResumeError('Source cannot be replanned safely.')
            eligible_native = any(worker['kind'] != 'direct' and worker['phase'] in ('failed', 'stopped') and worker['workspace_id'] for worker in workers)
            unresolved = next((item for item in source['updates'] if item['status'] != 'responded'), None)
            preplan_update = (allow_native_handoff and workers[0]['kind'] == 'direct'
                              and any(worker['kind'] != 'direct' for worker in workers)
                              and all(not worker['task'].strip() and worker['phase'] != 'done' for worker in workers)
                              and unresolved is not None and unresolved['status'] == 'paused'
                              and bool(unresolved['text'].strip())
                              and not any(key in unresolved for key in ('target', 'worker', 'task', 'cancel_turn')))
            if not indices and not (allow_native_handoff and eligible_native) and not preplan_update and (workers[0]['kind'] != 'direct' or any(worker['kind'] == 'direct' and worker['phase'] != 'done' for worker in workers)):
                raise ResumeError('Summary-only recovery requires completed direct work.')
            for index in indices:
                if index >= len(workers) or workers[index]['kind'] != 'direct' or workers[index]['phase'] == 'done' or (not allow_replan and not workers[index]['task'].strip()):
                    raise ResumeError('Selected worker is not a resumable direct task.')
                if workers[index]['phase'] == 'unknown' and not (allow_unknown_direct or allow_replan):
                    raise ResumeError('Unknown direct work requires explicit retry acknowledgement.')
            self.indices = sorted(indices); self.source_revision = source['revision']
            selection = json.dumps(self.indices, separators=(',', ':'))
            with closing(store._connect()) as db, db:
                db.execute('BEGIN IMMEDIATE')
                db.execute('CREATE TABLE IF NOT EXISTS team_resume_claims (owner TEXT NOT NULL, project TEXT NOT NULL, team TEXT NOT NULL, request TEXT NOT NULL, revision INTEGER NOT NULL, selection TEXT NOT NULL, PRIMARY KEY(owner,project,team))')
                if 'native_handoff' not in {row[1] for row in db.execute('PRAGMA table_info(team_resume_claims)')}:
                    db.execute('ALTER TABLE team_resume_claims ADD COLUMN native_handoff INTEGER NOT NULL DEFAULT 0')
                if 'replan' not in {row[1] for row in db.execute('PRAGMA table_info(team_resume_claims)')}:
                    db.execute('ALTER TABLE team_resume_claims ADD COLUMN replan INTEGER NOT NULL DEFAULT 0')
                db.execute('CREATE TABLE IF NOT EXISTS team_resume_attempts (owner TEXT NOT NULL, project TEXT NOT NULL, team TEXT NOT NULL, worker INTEGER NOT NULL, state TEXT NOT NULL, result BLOB, PRIMARY KEY(owner,project,team,worker))')
                db.execute('CREATE TABLE IF NOT EXISTS team_resume_summaries (owner TEXT NOT NULL, project TEXT NOT NULL, team TEXT NOT NULL, state TEXT NOT NULL, result BLOB, PRIMARY KEY(owner,project,team))')
                db.execute('CREATE TABLE IF NOT EXISTS team_resume_handoffs (owner TEXT NOT NULL, project TEXT NOT NULL, team TEXT NOT NULL, worker INTEGER NOT NULL, state TEXT NOT NULL, target BLOB, PRIMARY KEY(owner,project,team,worker))')
                db.execute('CREATE TABLE IF NOT EXISTS team_resume_native_attempts (owner TEXT NOT NULL, project TEXT NOT NULL, team TEXT NOT NULL, worker INTEGER NOT NULL, state TEXT NOT NULL, result BLOB, PRIMARY KEY(owner,project,team,worker))')
                db.execute('CREATE TABLE IF NOT EXISTS team_resume_updates (owner TEXT NOT NULL, project TEXT NOT NULL, team TEXT NOT NULL, update_id TEXT NOT NULL, state TEXT NOT NULL, result BLOB, PRIMARY KEY(owner,project,team,update_id))')
                db.execute('CREATE TABLE IF NOT EXISTS team_resume_plans (owner TEXT NOT NULL, project TEXT NOT NULL, team TEXT NOT NULL, state TEXT NOT NULL, result BLOB, PRIMARY KEY(owner,project,team))')
                if db.execute("SELECT 1 FROM team_resume_native_attempts WHERE owner=? AND project=? AND team=? AND state='intent'", (self.owner,self.project_key,team)).fetchone():
                    raise ResumeError('Native process cleanup is unconfirmed.')
                latest = db.execute('SELECT revision FROM teams WHERE owner=? AND project=? AND team=?', (self.owner, self.project_key, team)).fetchone()
                if latest is None or latest[0] != self.source_revision: raise ResumeError('Source revision changed.')
                prior = db.execute('SELECT request,revision,selection,native_handoff,replan FROM team_resume_claims WHERE owner=? AND project=? AND team=?', (self.owner, self.project_key, team)).fetchone()
                if prior is None:
                    db.execute('INSERT INTO team_resume_claims (owner,project,team,request,revision,selection,native_handoff,replan) VALUES(?,?,?,?,?,?,?,?)', (self.owner, self.project_key, team, request_id, self.source_revision, selection, int(allow_native_handoff), int(allow_replan)))
                    db.executemany('INSERT INTO team_resume_attempts VALUES(?,?,?,?,?,NULL)', [(self.owner,self.project_key,team,i,'pending') for i in self.indices])
                    if allow_replan: db.execute("INSERT INTO team_resume_plans VALUES(?,?,?,'pending',NULL)", (self.owner,self.project_key,team))
                elif prior != (request_id, self.source_revision, selection, int(allow_native_handoff), int(allow_replan)):
                    raise ResumeError('Source was already claimed.')
                db.execute("INSERT OR IGNORE INTO team_resume_summaries VALUES(?,?,?,'pending',NULL)", (self.owner,self.project_key,team))
                summary_state = db.execute('SELECT state FROM team_resume_summaries WHERE owner=? AND project=? AND team=?', (self.owner,self.project_key,team)).fetchone()
                if workers[0]['kind'] == 'direct' and summary_state == ('pending',):
                    pending_updates = [item['id'] for item in source['updates'] if item['status'] == 'paused' and not any(key in item for key in ('target', 'worker', 'task', 'cancel_turn')) and item['text'].strip()]
                    db.executemany('INSERT OR IGNORE INTO team_resume_updates VALUES(?,?,?,?,?,NULL)', [(self.owner,self.project_key,team,item,'pending') for item in pending_updates])
        except Exception as exc:
            if self.lease: self.lease.close()
            if isinstance(exc, ResumeError): raise
            raise ResumeError('Recovery is unavailable.') from None

    def snapshot(self):
        with self.lock:
            if self.closed: raise ResumeError('Recovery session is closed.')
            source = self.store.load(self.user, self.project, self.team)
            if source is None or source['revision'] != self.source_revision: raise ResumeError('Source revision changed.')
            with closing(self.store._connect()) as db:
                rows = db.execute('SELECT worker,state,result FROM team_resume_attempts WHERE owner=? AND project=? AND team=? ORDER BY worker', (self.owner,self.project_key,self.team)).fetchall()
                summary_row = db.execute('SELECT state,result FROM team_resume_summaries WHERE owner=? AND project=? AND team=?', (self.owner,self.project_key,self.team)).fetchone()
                handoff_rows = db.execute('SELECT worker,state,target FROM team_resume_handoffs WHERE owner=? AND project=? AND team=? ORDER BY worker', (self.owner,self.project_key,self.team)).fetchall()
                native_rows = db.execute('SELECT worker,state,result FROM team_resume_native_attempts WHERE owner=? AND project=? AND team=? ORDER BY worker', (self.owner,self.project_key,self.team)).fetchall()
                update_rows = db.execute('SELECT update_id,state,result FROM team_resume_updates WHERE owner=? AND project=? AND team=?', (self.owner,self.project_key,self.team)).fetchall()
                plan_row = db.execute('SELECT state,result FROM team_resume_plans WHERE owner=? AND project=? AND team=?', (self.owner,self.project_key,self.team)).fetchone() if self.allow_replan else None
            plan = None
            if self.allow_replan:
                if not plan_row or plan_row[0] not in ('pending', 'intent', 'receipt'): raise ResumeError('Invalid recovery plan.')
                parts = []
                if plan_row[0] == 'receipt':
                    try: parts = json.loads(_crypt(plan_row[1], self._plan_entropy(), decrypt=True).decode('utf-8'))
                    except Exception: raise ResumeError('Invalid recovery plan receipt.') from None
                    if not self._valid_plan(parts, source['workers']): raise ResumeError('Invalid recovery plan receipt.')
                    for worker, part in zip(source['workers'], parts): worker['task'] = part
                plan = dict(status='unknown' if plan_row[0] == 'intent' else 'responded' if plan_row[0] == 'receipt' else 'pending', tasks=parts)
            attempts = []
            for index, state, payload in rows:
                if state not in ('pending', 'intent', 'receipt'): raise ResumeError('Invalid attempt state.')
                result = ''
                if state == 'receipt':
                    if not isinstance(payload, bytes): raise ResumeError('Invalid attempt receipt.')
                    try: result = _crypt(payload, self._receipt_entropy(index), decrypt=True).decode('utf-8')
                    except Exception: raise ResumeError('Invalid attempt receipt.') from None
                attempts.append(dict(worker=index, status='unknown' if state == 'intent' else 'responded' if state == 'receipt' else 'pending', result=result))
            blocked = [i for i, worker in enumerate(source['workers']) if worker['phase'] != 'done' and i not in self.indices]
            handoffs = []
            for index, state, payload in handoff_rows:
                if type(index) is not int or not 0 <= index < len(source['workers']) or source['workers'][index]['kind'] == 'direct' or state not in ('intent', 'receipt'):
                    raise ResumeError('Invalid handoff state.')
                target = None
                if payload is not None:
                    try: target = _crypt(payload, self._handoff_entropy(index), decrypt=True).decode('ascii')
                    except Exception: raise ResumeError('Invalid handoff receipt.') from None
                    if not _WORKSPACE.fullmatch(target): raise ResumeError('Invalid handoff receipt.')
                if state == 'receipt' and target is None: raise ResumeError('Invalid handoff receipt.')
                handoffs.append(dict(worker=index, status='unknown' if state == 'intent' else 'prepared', target=target))
            native_attempts = []
            for index, state, payload in native_rows:
                if (type(index) is not int or not 0 <= index < len(source['workers'])
                        or source['workers'][index]['kind'] == 'direct' or state not in ('intent', 'cleaned_unknown', 'receipt')):
                    raise ResumeError('Invalid native attempt state.')
                result = ''
                if state == 'receipt':
                    try: result = _crypt(payload, self._native_entropy(index), decrypt=True).decode('utf-8')
                    except Exception: raise ResumeError('Invalid native attempt receipt.') from None
                    if not result.strip(): raise ResumeError('Invalid native attempt receipt.')
                    if index in blocked: blocked.remove(index)
                native_attempts.append(dict(worker=index, status='responded' if state == 'receipt' else 'unknown', result=result))
            updates_by_id = {row[0]:row[1:] for row in update_rows}
            update_attempts = []
            for item in source['updates']:
                if item['id'] not in updates_by_id: continue
                state, payload = updates_by_id.pop(item['id'])
                if state not in ('pending', 'intent', 'receipt'): raise ResumeError('Invalid update attempt state.')
                result = ''
                if state == 'receipt':
                    try: result = _crypt(payload, self._update_entropy(item['id']), decrypt=True).decode('utf-8')
                    except Exception: raise ResumeError('Invalid update attempt receipt.') from None
                    if not result.strip(): raise ResumeError('Invalid update attempt receipt.')
                update_attempts.append(dict(id=item['id'], status='unknown' if state == 'intent' else 'responded' if state == 'receipt' else 'pending', result=result))
            if updates_by_id: raise ResumeError('Invalid update attempt state.')
            if not summary_row or summary_row[0] not in ('pending', 'intent', 'receipt'): raise ResumeError('Invalid summary state.')
            summary = ''
            if summary_row[0] == 'receipt':
                try: summary = _crypt(summary_row[1], self._summary_entropy(), decrypt=True).decode('utf-8')
                except Exception: raise ResumeError('Invalid summary receipt.') from None
            completed_updates = {item['id'] for item in update_attempts if item['status'] == 'responded'}
            return dict(source=source, attempts=attempts, blocked=blocked, unfinished_updates=[item['id'] for item in source['updates'] if item['status'] != 'responded' and item['id'] not in completed_updates],
                        summary=dict(status='unknown' if summary_row[0] == 'intent' else 'responded' if summary_row[0] == 'receipt' else 'pending', result=summary), native_handoffs=handoffs, native_attempts=native_attempts, update_attempts=update_attempts, plan=plan, status='requires_review')

    def _receipt_entropy(self, index):
        return _entropy(self.owner, self.project_key, self.team + '\0resume\0' + self.request_id + '\0' + str(index))

    def _summary_entropy(self):
        return _entropy(self.owner, self.project_key, self.team + '\0resume\0' + self.request_id + '\0summary')

    def _handoff_entropy(self, index):
        return _entropy(self.owner, self.project_key, self.team + '\0resume\0' + self.request_id + '\0handoff\0' + str(index))

    def _native_entropy(self, index):
        return _entropy(self.owner, self.project_key, self.team + '\0resume\0' + self.request_id + '\0native\0' + str(index))

    def _update_entropy(self, update_id):
        return _entropy(self.owner, self.project_key, self.team + '\0resume\0' + self.request_id + '\0update\0' + update_id)

    def _plan_entropy(self):
        return _entropy(self.owner, self.project_key, self.team + '\0resume\0' + self.request_id + '\0plan')

    @staticmethod
    def _valid_plan(parts, workers):
        return (isinstance(parts, list) and len(parts) == len(workers)
                and all(isinstance(part, str) and 1 <= len(part.strip()) <= (3500 if worker['kind'] != 'direct' else 8000)
                        for part, worker in zip(parts, workers)))

    def replan(self, key_resolver, execute):
        """Reissue text-only planning once after explicit cost acknowledgment."""
        if not callable(key_resolver) or not callable(execute): raise ResumeError('Invalid recovery request.')
        with self.lock:
            state = self.snapshot()
            if not self.allow_replan or state['plan']['status'] != 'pending':
                raise ResumeError('Plan already sent or unconfirmed.')
            source = state['source']; planner = dict(source['workers'][0])
            abilities = ', '.join('模型 ' + str(i + 1) + (' 可在獨立工作目錄使用工具' if row['kind'] != 'direct' else ' 僅能文字回覆') for i, row in enumerate(source['workers']))
            prompt = ('將總任務拆成 ' + str(len(source['workers'])) + ' 個可獨立並行子任務，依各模型能力分配。'
                      '只輸出 JSON 字串陣列，順序與模型相同、數量完全相同。能力：' + abilities)
        try: key = key_resolver(planner)
        except Exception: raise ResumeError('Credential unavailable.') from None
        if not valid_key(key): raise ResumeError('Credential unavailable.')
        started = False
        try:
            with self.lock:
                if self.closed: raise ResumeError('Recovery session is closed.')
                with closing(self.store._connect()) as db, db:
                    db.execute('BEGIN IMMEDIATE')
                    latest = db.execute('SELECT revision FROM teams WHERE owner=? AND project=? AND team=?', (self.owner,self.project_key,self.team)).fetchone()
                    if latest is None or latest[0] != self.source_revision: raise ResumeError('Source revision changed.')
                    changed = db.execute("UPDATE team_resume_plans SET state='intent' WHERE owner=? AND project=? AND team=? AND state='pending'", (self.owner,self.project_key,self.team)).rowcount
                    if changed != 1: raise ResumeError('Plan already sent or unconfirmed.')
                self.inflight += 1; started = True
            try:
                raw = execute(planner, source['task'], prompt, key)
                if not isinstance(raw, str) or key in raw or len(raw) > 50000: raise ValueError()
                fenced = re.fullmatch(r'\s*```(?:json)?\s*(.*?)\s*```\s*', raw, re.DOTALL | re.IGNORECASE)
                parts = json.loads(fenced.group(1) if fenced else raw)
                if not self._valid_plan(parts, source['workers']): raise ValueError()
                payload = _crypt(json.dumps(parts, ensure_ascii=True).encode('utf-8'), self._plan_entropy())
            except Exception: raise ResumeError('Plan outcome is unconfirmed.') from None
            with closing(self.store._connect()) as db, db:
                changed = db.execute("UPDATE team_resume_plans SET state='receipt',result=? WHERE owner=? AND project=? AND team=? AND state='intent'", (payload,self.owner,self.project_key,self.team)).rowcount
                if changed != 1: raise ResumeError('Plan outcome is unconfirmed.')
            return parts
        except (sqlite3.Error, OSError, RecoveryError):
            raise ResumeError('Plan outcome is unconfirmed.') from None
        finally:
            del key
            if started:
                with self.lock:
                    self.inflight -= 1
                    if self.closed and not self.inflight: self.lease.close()

    def dispatch_update(self, update_id, key_resolver, execute):
        """Resume one provably unsent text update; never replay an intent."""
        if not isinstance(update_id, str) or not _ID.fullmatch(update_id) or not callable(key_resolver) or not callable(execute):
            raise ResumeError('Invalid update request.')
        with self.lock:
            state = self.snapshot()
            if (state['summary']['status'] != 'pending'
                    or any(item['status'] != 'responded' for item in state['attempts'])):
                raise ResumeError('Recovery attempts are not ready.')
            eligible = next((item for item in state['update_attempts'] if item['status'] == 'pending'), None)
            if not eligible or eligible['id'] != update_id:
                raise ResumeError('Update is not pending or earlier work is unresolved.')
            earlier = state['update_attempts'][:state['update_attempts'].index(eligible)]
            if any(item['status'] != 'responded' for item in earlier): raise ResumeError('Earlier update is unresolved.')
            source = state['source']; planner = dict(source['workers'][0])
            update = next(item for item in source['updates'] if item['id'] == update_id)
            resolved = {item['id'] for item in earlier if item['status'] == 'responded'}
            original_earlier = source['updates'][:source['updates'].index(update)]
            if any(item['status'] != 'responded' and item['id'] not in resolved for item in original_earlier):
                raise ResumeError('Earlier update is unresolved.')
            results = {item['worker']:item['result'] for item in state['attempts'] + state['native_attempts'] if item['status'] == 'responded'}
            prior = '\n'.join('工作者 ' + str(i + 1) + '：' + results.get(i, worker['result'] if worker['phase'] == 'done' else '尚未完成')[:1000] for i, worker in enumerate(source['workers']))
            restored = {item['id']:item['result'] for item in earlier if item['status'] == 'responded'}
            prior_updates = '\n'.join('先前更新：' + item['text'][:500] + '；回覆：' + restored.get(item['id'], item['result'])[:1000] for item in original_earlier if item['status'] == 'responded' or item['id'] in restored)
            prompt = ('處理尚未送出的任務更新。你只能提供文字；若更新需要修改檔案、執行工具或實際操作，'
                      '明確說明無法執行，不得聲稱已完成操作。尚未完成的工作不能當成已完成，'
                      '如其結果影響答覆請指出缺漏。\n原分工結果：\n' + prior + '\n' + prior_updates + '\n更新：' + update['text'])
        try: key = key_resolver(planner)
        except Exception: raise ResumeError('Credential unavailable.') from None
        if not valid_key(key): raise ResumeError('Credential unavailable.')
        started = False
        try:
            with self.lock:
                if self.closed: raise ResumeError('Recovery session is closed.')
                with closing(self.store._connect()) as db, db:
                    db.execute('BEGIN IMMEDIATE')
                    latest = db.execute('SELECT revision FROM teams WHERE owner=? AND project=? AND team=?', (self.owner,self.project_key,self.team)).fetchone()
                    if latest is None or latest[0] != self.source_revision: raise ResumeError('Source revision changed.')
                    changed = db.execute("UPDATE team_resume_updates SET state='intent' WHERE owner=? AND project=? AND team=? AND update_id=? AND state='pending'", (self.owner,self.project_key,self.team,update_id)).rowcount
                    if changed != 1: raise ResumeError('Update already sent or unconfirmed.')
                self.inflight += 1; self.active_updates.add(update_id); started = True
            try: result = execute(planner, source['task'], prompt, key)
            except Exception: raise ResumeError('Update outcome is unconfirmed.') from None
            if not isinstance(result, str) or not result.strip() or len(result) > 30000: raise ResumeError('Update outcome is unconfirmed.')
            result = result.replace(key, '[已隱藏憑證]')
            payload = _crypt(result.encode('utf-8'), self._update_entropy(update_id))
            with closing(self.store._connect()) as db, db:
                changed = db.execute("UPDATE team_resume_updates SET state='receipt',result=? WHERE owner=? AND project=? AND team=? AND update_id=? AND state='intent'", (payload,self.owner,self.project_key,self.team,update_id)).rowcount
                if changed != 1: raise ResumeError('Update outcome is unconfirmed.')
            return result
        except (sqlite3.Error, OSError, RecoveryError):
            raise ResumeError('Update outcome is unconfirmed.') from None
        finally:
            del key
            if started:
                with self.lock:
                    self.active_updates.discard(update_id)
                    self.inflight -= 1
                    if self.closed and not self.inflight: self.lease.close()

    def dispatch_native(self, index, execute):
        """Run a trusted executor once against the recorded prepared workspace.

        The executor must only return after its owned agent is stopped and
        cleanup confirmed. A missing receipt is unknown and is never replayed.
        Runtime identity isolation is the caller's responsibility.
        """
        if type(index) is not int or not callable(execute): raise ResumeError('Invalid native request.')
        with self.lock:
            state = self.snapshot()
            if not self.allow_native_handoff or not 0 <= index < len(state['source']['workers']):
                raise ResumeError('Invalid native request.')
            worker = state['source']['workers'][index]
            handoff = next((row for row in state['native_handoffs'] if row['worker'] == index and row['status'] == 'prepared'), None)
            if worker['kind'] == 'direct' or not worker['task'].strip() or handoff is None:
                raise ResumeError('Native handoff is not ready.')
            with closing(self.store._connect()) as db, db:
                db.execute('BEGIN IMMEDIATE')
                latest = db.execute('SELECT revision FROM teams WHERE owner=? AND project=? AND team=?', (self.owner,self.project_key,self.team)).fetchone()
                if latest is None or latest[0] != self.source_revision: raise ResumeError('Source revision changed.')
                try: db.execute("INSERT INTO team_resume_native_attempts VALUES(?,?,?,?,'intent',NULL)", (self.owner,self.project_key,self.team,index))
                except sqlite3.IntegrityError: raise ResumeError('Native attempt already sent or unconfirmed.') from None
            self.inflight += 1
        cleanup_confirmed = False; receipt_written = False
        try:
            try: result = execute(dict(worker), state['source']['task'], worker['task'], handoff['target'])
            except Exception: raise ResumeError('Native attempt outcome is unconfirmed.') from None
            done = getattr(execute, 'cleanup_done', None)
            cleanup_confirmed = getattr(execute, 'cleanup_failed', None) is False and done is not None and done.is_set()
            if (not isinstance(result, str) or not result.strip() or len(result) > 30000
                    or not cleanup_confirmed):
                raise ResumeError('Native attempt outcome is unconfirmed.')
            payload = _crypt(result.encode('utf-8'), self._native_entropy(index))
            with closing(self.store._connect()) as db, db:
                changed = db.execute("UPDATE team_resume_native_attempts SET state='receipt',result=? WHERE owner=? AND project=? AND team=? AND worker=? AND state='intent'", (payload,self.owner,self.project_key,self.team,index)).rowcount
                if changed != 1: raise ResumeError('Native attempt outcome is unconfirmed.')
            receipt_written = True
            return result
        except (sqlite3.Error, OSError, RecoveryError):
            raise ResumeError('Native attempt outcome is unconfirmed.') from None
        finally:
            try:
                done = getattr(execute, 'cleanup_done', None)
                cleanup_confirmed = getattr(execute, 'cleanup_failed', None) is False and done is not None and done.is_set()
            except Exception:
                cleanup_confirmed = False
            if cleanup_confirmed and not receipt_written:
                try:
                    with closing(self.store._connect()) as db, db:
                        db.execute("UPDATE team_resume_native_attempts SET state='cleaned_unknown' WHERE owner=? AND project=? AND team=? AND worker=? AND state='intent'", (self.owner,self.project_key,self.team,index))
                except sqlite3.Error:
                    pass  # The retained intent blocks reattachment if this write fails.
            with self.lock:
                if cleanup_confirmed: self.inflight -= 1
                else: self.cleanup_uncertain = True
                if self.closed and not self.inflight: self.lease.close()

    def handoff_native(self, index, manager, agent, ref='HEAD'):
        """Prepare one fresh worktree; caller must supply the original owned agent.

        This transfers files only. It does not authorize or start a replacement
        agent. A lost intent, or any uncertain native operation, requires review.
        """
        from .team_native_handoff import provision_and_apply, HandoffIncomplete, _stopped
        with self.lock:
            if self.closed or not self.allow_native_handoff or type(index) is not int:
                raise ResumeError('Invalid handoff request.')
            current = self.snapshot()
            if self.allow_replan and current['plan']['status'] != 'responded': raise ResumeError('Recovery plan is not ready.')
            source = current['source']
            if not 0 <= index < len(source['workers']): raise ResumeError('Invalid handoff request.')
            worker = source['workers'][index]
            allowed_phases = ('failed', 'stopped', 'paused') if self.allow_replan else ('failed', 'stopped')
            if (worker['kind'] == 'direct' or worker['phase'] not in allowed_phases
                    or not worker['workspace_id'] or not source['base_sha']
                    or worker.get('workspace_scope') == 'deviation_detected'
                    or any(op['worker'] == index and op['status'] != 'receipt' for op in source.get('operations', []))):
                raise ResumeError('Native work requires review before handoff.')
            try:
                path = manager.path(worker['workspace_id'])
                _stopped(agent, path)
            except Exception: raise ResumeError('Original agent stop is unconfirmed.') from None
            with closing(self.store._connect()) as db, db:
                db.execute('BEGIN IMMEDIATE')
                latest = db.execute('SELECT revision FROM teams WHERE owner=? AND project=? AND team=?', (self.owner,self.project_key,self.team)).fetchone()
                if latest is None or latest[0] != self.source_revision: raise ResumeError('Source revision changed.')
                try:
                    db.execute("INSERT INTO team_resume_handoffs VALUES(?,?,?,?,'intent',NULL)", (self.owner,self.project_key,self.team,index))
                except sqlite3.IntegrityError: raise ResumeError('Handoff already attempted or unconfirmed.') from None
            self.inflight += 1
        try:
            try:
                target, _ = provision_and_apply(manager, path, source['base_sha'], agent, index, ref)
            except HandoffIncomplete as exc:
                target = Path(exc.target)
                if _WORKSPACE.fullmatch(target.name) and target == manager.path(target.name):
                    payload = _crypt(target.name.encode('ascii'), self._handoff_entropy(index))
                    with closing(self.store._connect()) as db, db:
                        db.execute("UPDATE team_resume_handoffs SET target=? WHERE owner=? AND project=? AND team=? AND worker=? AND state='intent'", (payload,self.owner,self.project_key,self.team,index))
                raise ResumeError('Handoff unconfirmed; retain worktrees for review.') from None
            except Exception: raise ResumeError('Handoff unconfirmed; retain worktrees for review.') from None
            target = Path(target)
            if not _WORKSPACE.fullmatch(target.name) or target != manager.path(target.name) or target == path:
                raise ResumeError('Handoff unconfirmed; retain worktrees for review.')
            payload = _crypt(target.name.encode('ascii'), self._handoff_entropy(index))
            with closing(self.store._connect()) as db, db:
                changed = db.execute("UPDATE team_resume_handoffs SET state='receipt',target=? WHERE owner=? AND project=? AND team=? AND worker=? AND state='intent'", (payload,self.owner,self.project_key,self.team,index)).rowcount
                if changed != 1: raise ResumeError('Handoff outcome is unconfirmed.')
            return target.name
        except (sqlite3.Error, OSError, RecoveryError):
            raise ResumeError('Handoff outcome is unconfirmed.') from None
        finally:
            with self.lock:
                self.inflight -= 1
                if self.closed and not self.inflight: self.lease.close()

    def summarize(self, key_resolver, execute):
        """Record a single summary attempt; never present incomplete work as done."""
        if not callable(key_resolver) or not callable(execute): raise ResumeError('Invalid recovery request.')
        with self.lock:
            state = self.snapshot()
            source = state['source']
            if ((self.allow_replan and state['plan']['status'] != 'responded')
                    or self.active_updates or any(item['status'] != 'responded' for item in state['attempts'])
                    or any(item['status'] == 'pending' for item in state['update_attempts'])
                    or (self.allow_native_handoff and state['blocked'])
                    or source['workers'][0]['kind'] != 'direct'):
                raise ResumeError('Recovery attempts are not ready for summary.')
            planner = dict(source['workers'][0])
            results = {item['worker']: item['result'] for item in state['attempts'] + state['native_attempts'] if item['status'] == 'responded'}
            entries = []
            for index, worker in enumerate(source['workers']):
                result = results.get(index, worker['result'] if worker['phase'] == 'done' else '')
                if result:
                    entries.append(('工作者 ' + str(index + 1) + ' 已回報：', result))
                else:
                    entries.append(('工作者 ' + str(index + 1) + ' 尚未完成或狀態未知；不可聲稱已完成。', ''))
            for update in state['update_attempts']:
                if update['status'] == 'responded':
                    entries.append(('任務更新 ' + update['id'] + ' 的文字回覆（若要求檔案或工具操作，須確認是否實際完成）：', update['result']))
            for update in source['updates']:
                if update['status'] == 'responded' and update['result']:
                    entries.append(('先前任務更新 ' + update['id'] + ' 的回覆：', update['result']))
            if state['unfinished_updates']:
                entries.append(('有 ' + str(len(state['unfinished_updates'])) + ' 筆任務更新尚未完成；不可聲稱已完成。', ''))
            header = '根據以下工作者回報彙整。明確列出缺漏與不確定性，不得聲稱已驗證或已完成尚未完成的工作。\n'
            marker = ' [截短]'
            # Budget includes each label, newline and potential truncation marker.
            limit = max(0, 18000 - len(header) - sum(len(label) + len(marker) + 1 for label, _ in entries)) // max(1, len(entries))
            material = [label + value[:limit] + (marker if len(value) > limit else '') for label, value in entries]
            prompt = header + '\n'.join(material)
        try: key = key_resolver(planner)
        except Exception: raise ResumeError('Credential unavailable.') from None
        if not valid_key(key): raise ResumeError('Credential unavailable.')
        started = False
        try:
            with self.lock:
                if self.closed: raise ResumeError('Recovery session is closed.')
                with closing(self.store._connect()) as db, db:
                    db.execute('BEGIN IMMEDIATE')
                    latest = db.execute('SELECT revision FROM teams WHERE owner=? AND project=? AND team=?', (self.owner,self.project_key,self.team)).fetchone()
                    if latest is None or latest[0] != self.source_revision: raise ResumeError('Source revision changed.')
                    changed = db.execute("UPDATE team_resume_summaries SET state='intent' WHERE owner=? AND project=? AND team=? AND state='pending'", (self.owner,self.project_key,self.team)).rowcount
                    if changed != 1: raise ResumeError('Summary already sent or unconfirmed.')
                self.inflight += 1; started = True
            try: result = execute(planner, source['task'], prompt, key)
            except Exception: raise ResumeError('Summary outcome is unconfirmed.') from None
            if not isinstance(result, str) or not result.strip() or len(result) > 30000: raise ResumeError('Summary outcome is unconfirmed.')
            result = result.replace(key, '[已隱藏憑證]')
            payload = _crypt(result.encode('utf-8'), self._summary_entropy())
            with closing(self.store._connect()) as db, db:
                db.execute('BEGIN IMMEDIATE')
                changed = db.execute("UPDATE team_resume_summaries SET state='receipt',result=? WHERE owner=? AND project=? AND team=? AND state='intent'", (payload,self.owner,self.project_key,self.team)).rowcount
                if changed != 1: raise ResumeError('Summary outcome is unconfirmed.')
            return result
        except (sqlite3.Error, OSError, RecoveryError):
            raise ResumeError('Summary outcome is unconfirmed.') from None
        finally:
            del key
            if started:
                with self.lock:
                    self.inflight -= 1
                    if self.closed and not self.inflight: self.lease.close()

    def dispatch(self, index, key_resolver, execute):
        """Persist intent before calling execute; a missing receipt is unknown."""
        with self.lock:
            if self.closed or type(index) is not int or index not in self.indices or not callable(key_resolver) or not callable(execute):
                raise ResumeError('Invalid recovery request.')
            state = self.snapshot()
            if self.allow_replan and state['plan']['status'] != 'responded': raise ResumeError('Recovery plan is not ready.')
            source = state['source']
            worker = source['workers'][index]
        try: key = key_resolver(dict(worker))
        except Exception: raise ResumeError('Credential unavailable.') from None
        if not valid_key(key): raise ResumeError('Credential unavailable.')
        started = False
        try:
            with self.lock:
                if self.closed: raise ResumeError('Recovery session is closed.')
                with closing(self.store._connect()) as db, db:
                    db.execute('BEGIN IMMEDIATE')
                    latest = db.execute('SELECT revision FROM teams WHERE owner=? AND project=? AND team=?', (self.owner,self.project_key,self.team)).fetchone()
                    if latest is None or latest[0] != self.source_revision: raise ResumeError('Source revision changed.')
                    changed = db.execute("UPDATE team_resume_attempts SET state='intent' WHERE owner=? AND project=? AND team=? AND worker=? AND state='pending'", (self.owner,self.project_key,self.team,index)).rowcount
                    if changed != 1: raise ResumeError('Attempt already sent or unconfirmed.')
                self.inflight += 1; started = True
            try: result = execute(dict(worker), source['task'], worker['task'], key)
            except Exception: raise ResumeError('Attempt outcome is unconfirmed.') from None
            if not isinstance(result, str) or not result.strip() or len(result) > 30000: raise ResumeError('Attempt outcome is unconfirmed.')
            result = result.replace(key, '[已隱藏憑證]')
            payload = _crypt(result.encode('utf-8'), self._receipt_entropy(index))
            with closing(self.store._connect()) as db, db:
                db.execute('BEGIN IMMEDIATE')
                changed = db.execute("UPDATE team_resume_attempts SET state='receipt',result=? WHERE owner=? AND project=? AND team=? AND worker=? AND state='intent'", (payload,self.owner,self.project_key,self.team,index)).rowcount
                if changed != 1: raise ResumeError('Attempt outcome is unconfirmed.')
            return result
        except (sqlite3.Error, OSError, RecoveryError):
            raise ResumeError('Attempt outcome is unconfirmed.') from None
        finally:
            del key
            if started:
                with self.lock:
                    self.inflight -= 1
                    if self.closed and not self.inflight: self.lease.close()

    def close(self):
        with self.lock:
            if not self.closed:
                self.closed = True
                if not self.inflight: self.lease.close()
