"""Encrypted, owner/project-bound team snapshots; reading never dispatches work.

The caller supplies an already-private directory and authenticated identity,
not client-supplied identity. DPAPI protects data at rest under the current
Windows account; it is not isolation from other processes of that account.
"""
import ctypes
from ctypes import wintypes
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import secrets
from datetime import datetime, timezone
from .direct_model_bridge import provider_endpoint


class RecoveryError(Exception):
    """Safe fixed error, never including task content or OS error details."""


class _Blob(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD), ('data', ctypes.POINTER(ctypes.c_ubyte))]


def _blob(raw):
    buf = (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw)
    return _Blob(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte))), buf


def _crypt(data, entropy, decrypt=False):
    if os.name != 'nt': raise RecoveryError('encryption unavailable')
    try:
        crypt = ctypes.WinDLL('crypt32', use_last_error=True)
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.LocalFree.argtypes = [ctypes.c_void_p]; kernel.LocalFree.restype = ctypes.c_void_p
        source, source_buf = _blob(data)
        extra, extra_buf = _blob(entropy)
        output = _Blob()
        if decrypt:
            fn = crypt.CryptUnprotectData
            fn.argtypes = [ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_Blob)]
        else:
            fn = crypt.CryptProtectData
            fn.argtypes = [ctypes.POINTER(_Blob), wintypes.LPCWSTR, ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_Blob)]
        fn.restype = wintypes.BOOL
        if not fn(ctypes.byref(source), None, ctypes.byref(extra), None, None, 1, ctypes.byref(output)):
            raise RecoveryError('encryption unavailable')
        try: return ctypes.string_at(output.data, output.size)
        finally:
            ctypes.memset(output.data, 0, output.size)
            kernel.LocalFree(output.data)
    except (OSError, ValueError, TypeError):
        raise RecoveryError('encryption unavailable') from None
    finally:
        if 'source_buf' in locals(): ctypes.memset(source_buf, 0, len(source_buf))
        if 'extra_buf' in locals(): ctypes.memset(extra_buf, 0, len(extra_buf))


_IDENT = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z')
_RUN = re.compile(r'[A-Za-z0-9_-]{1,80}\Z')
_WORKSPACE = re.compile(r'team-[0-9a-f]{24}-[0-5]\Z')
_SHA = re.compile(r'(?:[0-9a-f]{40}|[0-9a-f]{64})\Z')
_TEAM_STATES = {'starting', 'planning', 'running', 'summarizing', 'cleaning', 'stopping', 'cleanup_failed', 'done', 'failed', 'stopped', 'interrupted'}
_WORK_STATES = {'starting', 'pending', 'ready', 'running', 'done', 'failed', 'stopped', 'unknown', 'paused'}
_UPDATE_STATES = {'queued', 'planning', 'running', 'cancelling', 'responded', 'failed', 'unknown', 'paused'}


def _text(value, limit):
    return isinstance(value, str) and len(value) <= limit


def _validate(record):
    required = {'team_id', 'revision', 'phase', 'task', 'summary', 'base_sha', 'workers', 'updates'}
    if not isinstance(record, dict) or not required <= set(record) or set(record) - required - {'operations', 'lease_version', 'native_fence'}:
        raise RecoveryError('invalid record')
    if 'native_fence' in record:
        fence = record['native_fence']
        if (not isinstance(fence, dict) or set(fence) != {'version', 'marker'} or type(fence['version']) is not int
                or fence['version'] != 1 or not isinstance(fence['marker'], str) or not re.fullmatch(r'[0-9a-f]{32}', fence['marker'])):
            raise RecoveryError('invalid record')
    if 'lease_version' in record and (type(record['lease_version']) is not int or record['lease_version'] != 1):
        raise RecoveryError('invalid record')
    if (not isinstance(record['team_id'], str) or not _RUN.fullmatch(record['team_id']) or type(record['revision']) is not int
            or not 1 <= record['revision'] < 2**63 or record['phase'] not in _TEAM_STATES
            or not _text(record['task'], 8000) or not _text(record['summary'], 30000)
            or (record['base_sha'] is not None and (not isinstance(record['base_sha'], str) or not _SHA.fullmatch(record['base_sha'])))
            or not isinstance(record['workers'], list) or not 1 <= len(record['workers']) <= 6
            or not isinstance(record['updates'], list) or len(record['updates']) > 10):
        raise RecoveryError('invalid record')
    for worker in record['workers']:
        required_worker = {'kind', 'provider', 'base_url', 'privacy', 'model', 'phase', 'task', 'result', 'workspace_id', 'attempt', 'error_code'}
        if not isinstance(worker, dict) or not required_worker <= set(worker) or set(worker) - required_worker - {'workspace_scope', 'recovery'}:
            raise RecoveryError('invalid record')
        if (worker['kind'] not in ('direct', 'opencode', 'hermes') or not _text(worker['provider'], 32)
                or not _text(worker['model'], 200) or worker['phase'] not in _WORK_STATES
                or not _text(worker['task'], 8000) or not _text(worker['result'], 30000)
                or type(worker['attempt']) is not int or not 0 <= worker['attempt'] <= 100
                or worker['error_code'] not in (None, 'rate_limited', 'transient', 'authentication', 'unknown', 'cleanup_unconfirmed')
                or (worker['workspace_id'] is not None and (not isinstance(worker['workspace_id'], str) or not _WORKSPACE.fullmatch(worker['workspace_id'])))
                or (worker['kind'] == 'direct' and worker['workspace_id'] is not None)):
            raise RecoveryError('invalid record')
        if worker['kind'] == 'direct':
            try: provider_endpoint(worker['provider'], worker['base_url'], worker['privacy'])
            except (ValueError, TypeError): raise RecoveryError('invalid record') from None
        elif worker['provider'] != worker['kind'] or worker['base_url'] != '' or worker['privacy'] != '':
            raise RecoveryError('invalid record')
        if 'workspace_scope' in worker and worker['workspace_scope'] not in ('unverified', 'deviation_detected'):
            raise RecoveryError('invalid record')
        if 'recovery' in worker:
            recovery = worker['recovery']
            if (not isinstance(recovery, dict) or set(recovery) != {'worker', 'status', 'reason', 'original_result'}
                    or type(recovery['worker']) is not int or not 1 <= recovery['worker'] <= len(record['workers'])
                    or recovery['status'] not in ('running', 'done', 'failed', 'unknown')
                    or not _text(recovery['reason'], 500) or not _text(recovery['original_result'], 30000)):
                raise RecoveryError('invalid record')
    ids = set()
    for update in record['updates']:
        if (not isinstance(update, dict) or not {'id', 'status', 'text', 'result'} <= set(update)
                or set(update) - {'id', 'status', 'text', 'result', 'target', 'cancel_turn', 'original_result', 'task', 'worker'}):
            raise RecoveryError('invalid record')
        if (not isinstance(update['id'], str) or not _RUN.fullmatch(update['id']) or update['id'] in ids
                or update['status'] not in _UPDATE_STATES or not _text(update['text'], 2000) or not _text(update['result'], 30000)):
            raise RecoveryError('invalid record')
        if ('target' in update and (type(update['target']) is not int or not 0 <= update['target'] < len(record['workers']))
                or 'cancel_turn' in update and (type(update['cancel_turn']) is not int or update['cancel_turn'] < 0)
                or 'original_result' in update and not _text(update['original_result'], 30000)
                or 'task' in update and not _text(update['task'], 6000)
                or 'worker' in update and (type(update['worker']) is not int or not 1 <= update['worker'] <= len(record['workers']))):
            raise RecoveryError('invalid record')
        ids.add(update['id'])
    operations = record.get('operations', [])
    if not isinstance(operations, list) or len(operations) > 128: raise RecoveryError('invalid record')
    for op in operations:
        if (not isinstance(op, dict) or set(op) != {'worker', 'kind', 'status', 'result'}
                or type(op['worker']) is not int or not 0 <= op['worker'] < len(record['workers'])
                or op['kind'] not in ('provision', 'spawn', 'select', 'prompt', 'cancel', 'permission', 'cleanup')
                or op['status'] not in ('intent', 'receipt', 'unknown') or not _text(op['result'], 30000)):
            raise RecoveryError('invalid record')


def _identity(user, project):
    if not isinstance(user, str) or not _IDENT.fullmatch(user) or not isinstance(project, str) or not _IDENT.fullmatch(project):
        raise RecoveryError('invalid identity')
    return hashlib.sha256(user.encode()).hexdigest(), hashlib.sha256(project.encode()).hexdigest()


def _entropy(owner, project, team):
    return hashlib.sha256(('team-recovery-v1\0' + owner + '\0' + project + '\0' + team).encode()).digest()


class _Lease:
    def __init__(self, fd): self.fd = fd
    def close(self):
        import msvcrt
        if self.fd is None: return
        fd, self.fd = self.fd, None
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        finally:
            os.close(fd)


class TeamRecoveryStore:
    """SQLite commit/revision CAS; caller must prove directory privacy first."""
    def __init__(self, private_directory, private_check):
        root = Path(private_directory).absolute()
        if not root.is_dir() or root.resolve() != root: raise RecoveryError('invalid directory')
        if not callable(private_check): raise RecoveryError('private storage unavailable')
        self.private_check = private_check
        self.root = root
        self.path = root / 'team-recovery.sqlite3'
        try:
            with closing(self._connect()) as db, db:
                version = db.execute('PRAGMA user_version').fetchone()[0]
                if version not in (0, 1): raise RecoveryError('invalid store')
                db.execute('CREATE TABLE IF NOT EXISTS teams (owner TEXT NOT NULL, project TEXT NOT NULL, team TEXT NOT NULL, revision INTEGER NOT NULL, payload BLOB NOT NULL, PRIMARY KEY(owner,project,team))')
                db.execute('CREATE TABLE IF NOT EXISTS console_native_fences (marker TEXT PRIMARY KEY, state TEXT NOT NULL)')
                db.execute('CREATE TABLE IF NOT EXISTS workspace_alerts (id TEXT PRIMARY KEY, owner TEXT NOT NULL, project TEXT NOT NULL, team TEXT NOT NULL, worker INTEGER NOT NULL, incident TEXT NOT NULL, created TEXT NOT NULL, stop TEXT NOT NULL, acknowledged_by TEXT, acknowledged_at TEXT, acknowledged_stop TEXT, UNIQUE(owner,project,team,worker,incident))')
                db.execute('CREATE TABLE IF NOT EXISTS workspace_alert_acknowledgements (alert_id TEXT NOT NULL, actor TEXT NOT NULL, at TEXT NOT NULL, stop TEXT NOT NULL)')
                if version == 0: db.execute('PRAGMA user_version=1')
        except (sqlite3.Error, OSError): raise RecoveryError('store unavailable') from None

    def _connect(self, timeout=5):
        try:
            self.private_check(self.root)
            if self.path.exists():
                self.private_check(self.path, inherited=True)
                if self.path.stat().st_nlink != 1: raise RecoveryError('invalid store')
        except RecoveryError: raise
        except Exception: raise RecoveryError('private storage unavailable') from None
        if self.path.is_symlink() or (self.path.exists() and self.path.resolve() != self.path): raise RecoveryError('invalid store')
        db = sqlite3.connect(self.path, timeout=timeout)
        try:
            db.execute('PRAGMA synchronous=FULL')
            db.execute('PRAGMA secure_delete=ON')
        except Exception:
            db.close(); raise
        return db

    def workspace_alert(self, user, project, team, worker, incident, stop='pending'):
        """Idempotently record a fixed, path-free alert and its cleanup outcome."""
        owner, project_key = _identity(user, project)
        if (not isinstance(team, str) or not _RUN.fullmatch(team) or type(worker) is not int
                or not 0 <= worker < 6 or not isinstance(incident, str) or not re.fullmatch(r'[0-9a-f]{32}', incident)
                or stop not in ('pending', 'confirmed', 'unconfirmed')):
            raise RecoveryError('invalid alert')
        now = datetime.now(timezone.utc).isoformat()
        try:
            with closing(self._connect(timeout=.2)) as db, db:
                db.execute('INSERT OR IGNORE INTO workspace_alerts VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                           (secrets.token_hex(16), owner, project_key, team, worker, incident, now, 'pending', None, None, None))
                if not db.execute('SELECT 1 FROM workspace_alerts WHERE owner=? AND project=? AND team=? AND worker=? AND incident=?', (owner, project_key, team, worker, incident)).fetchone():
                    raise RecoveryError('alert unavailable')
                if stop != 'pending':
                    db.execute("UPDATE workspace_alerts SET stop=? WHERE owner=? AND project=? AND team=? AND worker=? AND incident=? AND stop='pending'",
                               (stop, owner, project_key, team, worker, incident))
        except (sqlite3.Error, OSError): raise RecoveryError('alert unavailable') from None

    def workspace_alerts(self, user, project):
        owner, project_key = _identity(user, project)
        try:
            with closing(self._connect()) as db:
                rows = db.execute('SELECT id,team,worker,created,stop,acknowledged_by,acknowledged_at,acknowledged_stop FROM workspace_alerts WHERE owner=? AND project=? ORDER BY (acknowledged_stop IS stop),created DESC,id DESC LIMIT 101', (owner, project_key)).fetchall()
                outstanding = db.execute('SELECT count(*) FROM workspace_alerts WHERE owner=? AND project=? AND acknowledged_stop IS NOT stop', (owner, project_key)).fetchone()[0]
            keys = ('id', 'team', 'worker', 'created', 'stop', 'acknowledged_by', 'acknowledged_at', 'acknowledged_stop')
            return [dict(zip(keys, row)) for row in rows[:100]], outstanding > 100
        except (sqlite3.Error, OSError): raise RecoveryError('alert unavailable') from None

    def acknowledge_workspace_alert(self, user, project, alert_id, expected_stop):
        owner, project_key = _identity(user, project)
        if not isinstance(alert_id, str) or not re.fullmatch(r'[0-9a-f]{32}', alert_id) or expected_stop not in ('pending', 'confirmed', 'unconfirmed'): raise RecoveryError('invalid alert')
        try:
            with closing(self._connect()) as db, db:
                now = datetime.now(timezone.utc).isoformat()
                changed = db.execute("UPDATE workspace_alerts SET acknowledged_by=?, acknowledged_at=?, acknowledged_stop=stop WHERE id=? AND owner=? AND project=? AND stop=? AND acknowledged_stop IS NOT stop",
                    (user, now, alert_id, owner, project_key, expected_stop)).rowcount
                if changed:
                    db.execute('INSERT INTO workspace_alert_acknowledgements SELECT id,?, ?,stop FROM workspace_alerts WHERE id=? AND owner=? AND project=?', (user, now, alert_id, owner, project_key))
                return changed == 1
        except (sqlite3.Error, OSError): raise RecoveryError('alert unavailable') from None

    def acquire_lease(self, user, project, team_id):
        """Acquire a non-inheritable OS lock shared by the original run and resume."""
        import msvcrt
        owner, project_key = _identity(user, project)
        if not isinstance(team_id, str) or not _RUN.fullmatch(team_id): raise RecoveryError('invalid team')
        self.private_check(self.root)
        name = hashlib.sha256((owner + '\0' + project_key + '\0' + team_id).encode()).hexdigest()
        path = self.root / ('lease-' + name + '.lock')
        fd = None
        try:
            if path.is_symlink() or (path.exists() and (path.resolve() != path or path.stat().st_nlink != 1)):
                raise RecoveryError('invalid lease')
            fd = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, 'O_BINARY', 0), 0o600)
            os.set_inheritable(fd, False)
            stat_path, stat_fd = path.stat(), os.fstat(fd)
            if path.is_symlink() or path.resolve() != path or stat_fd.st_nlink != 1 or (stat_fd.st_dev, stat_fd.st_ino) != (stat_path.st_dev, stat_path.st_ino):
                raise RecoveryError('invalid lease')
            self.private_check(path, inherited=True)
            if stat_fd.st_size == 0: os.write(fd, b'\0')
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return _Lease(fd)
        except (OSError, ValueError):
            if fd is not None: os.close(fd)
            raise RecoveryError('lease unavailable') from None
        except Exception:
            if fd is not None: os.close(fd)
            raise

    def acquire_console_lease(self):
        """Serialize dispatching consoles using this store, including after restart."""
        return self.acquire_lease('console-runtime', 'all-projects', 'dispatch-fence')

    def begin_native_fence(self, marker):
        if not isinstance(marker, str) or not re.fullmatch(r'[0-9a-f]{32}', marker): raise RecoveryError('invalid fence')
        try:
            with closing(self._connect()) as db, db:
                db.execute("INSERT INTO console_native_fences VALUES (?,'intent')", (marker,))
        except (sqlite3.Error, OSError): raise RecoveryError('store unavailable') from None

    def finish_native_fence(self, marker):
        try:
            with closing(self._connect()) as db, db:
                changed = db.execute("UPDATE console_native_fences SET state='receipt' WHERE marker=? AND state='intent'", (marker,)).rowcount
                if changed != 1:
                    existing = db.execute('SELECT state FROM console_native_fences WHERE marker=?', (marker,)).fetchone()
                    if existing != ('receipt',): raise RecoveryError('invalid fence')
        except (sqlite3.Error, OSError): raise RecoveryError('store unavailable') from None

    def require_native_fence_receipt(self, marker):
        if not isinstance(marker, str) or not re.fullmatch(r'[0-9a-f]{32}', marker): raise RecoveryError('invalid fence')
        try:
            with closing(self._connect()) as db:
                if db.execute('SELECT state FROM console_native_fences WHERE marker=?', (marker,)).fetchone() != ('receipt',):
                    raise RecoveryError('native cleanup unconfirmed')
        except (sqlite3.Error, OSError): raise RecoveryError('store unavailable') from None

    def assert_no_uncertain_native(self, active_markers=(), active_native=None):
        """Refuse dispatch if any native successor lacks confirmed cleanup.

        The query is intentionally cross-user and cross-project and reads no
        prompts, results or credentials. Older stores may not have the table.
        """
        try:
            with closing(self._connect()) as db:
                exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='team_resume_native_attempts'").fetchone()
                if active_native is not None:
                    if (not isinstance(active_native, tuple) or len(active_native) != 4
                            or any(not isinstance(x, str) or not x for x in active_native[:3])
                            or type(active_native[3]) is not int or not 0 <= active_native[3] <= 5):
                        raise RecoveryError('invalid fence')
                if exists:
                    if active_native is not None and db.execute(
                            "SELECT COUNT(*) FROM team_resume_native_attempts WHERE owner=? AND project=? AND team=? AND worker=? AND state='intent'", active_native).fetchone() != (1,):
                        raise RecoveryError('invalid fence')
                    sql = "SELECT 1 FROM team_resume_native_attempts WHERE (state IS NULL OR state NOT IN ('receipt','cleaned_unknown'))"
                    params = ()
                    if active_native is not None:
                        sql += " AND (state IS NULL OR state != 'intent' OR owner IS NOT ? OR project IS NOT ? OR team IS NOT ? OR worker IS NOT ?)"
                        params = active_native
                    if db.execute(sql + ' LIMIT 1', params).fetchone():
                        raise RecoveryError('native cleanup unconfirmed')
                elif active_native is not None:
                    raise RecoveryError('invalid fence')
                # Only processes still owned and tracked by this live console
                # may be excluded; after restart that in-memory list is empty.
                if len(active_markers) > 64 or any(not isinstance(x, str) or not re.fullmatch(r'[0-9a-f]{32}', x) for x in active_markers):
                    raise RecoveryError('invalid fence')
                if db.execute("SELECT 1 FROM console_native_fences WHERE state IS NULL OR state NOT IN ('intent','receipt') LIMIT 1").fetchone():
                    raise RecoveryError('invalid fence')
                sql = "SELECT 1 FROM console_native_fences WHERE state = 'intent'"
                if active_markers: sql += ' AND marker NOT IN (' + ','.join('?' for _ in active_markers) + ')'
                if db.execute(sql + ' LIMIT 1', tuple(active_markers)).fetchone():
                    raise RecoveryError('native cleanup unconfirmed')
        except (sqlite3.Error, OSError):
            raise RecoveryError('store unavailable') from None

    def save(self, user, project, record, expected_revision=None):
        owner, project_key = _identity(user, project)
        try: _validate(record)
        except (TypeError, KeyError): raise RecoveryError('invalid record') from None
        if expected_revision is not None and (type(expected_revision) is not int or expected_revision < 1): raise RecoveryError('invalid revision')
        raw = json.dumps(record, ensure_ascii=True, separators=(',', ':'), sort_keys=True).encode()
        if len(raw) > 800000: raise RecoveryError('invalid record')
        try:
            record = json.loads(raw)
            _validate(record)
        except (ValueError, TypeError, KeyError): raise RecoveryError('invalid record') from None
        payload = _crypt(raw, _entropy(owner, project_key, record['team_id']))
        try:
            with closing(self._connect()) as db, db:
                db.execute('BEGIN IMMEDIATE')
                found = db.execute('SELECT revision FROM teams WHERE owner=? AND project=? AND team=?', (owner, project_key, record['team_id'])).fetchone()
                if (found is None and (expected_revision is not None or record['revision'] != 1)) or (found is not None and (found[0] != expected_revision or record['revision'] != found[0] + 1)):
                    raise RecoveryError('revision conflict')
                db.execute('INSERT OR REPLACE INTO teams VALUES (?,?,?,?,?)', (owner, project_key, record['team_id'], record['revision'], payload))
        except (sqlite3.Error, OSError): raise RecoveryError('store unavailable') from None

    def load(self, user, project, team_id):
        owner, project_key = _identity(user, project)
        if not isinstance(team_id, str) or not _RUN.fullmatch(team_id): raise RecoveryError('invalid team')
        try:
            with closing(self._connect()) as db:
                row = db.execute('SELECT revision,payload FROM teams WHERE owner=? AND project=? AND team=?', (owner, project_key, team_id)).fetchone()
            if row is None: return None
            if not isinstance(row[1], bytes) or len(row[1]) > 900000: raise RecoveryError('invalid record')
            record = json.loads(_crypt(row[1], _entropy(owner, project_key, team_id), decrypt=True))
            _validate(record)
            if record['team_id'] != team_id or record['revision'] != row[0]: raise RecoveryError('invalid record')
            if (record['phase'] != 'cleanup_failed' and
                    (record['phase'] in ('starting', 'planning', 'running', 'summarizing', 'cleaning', 'stopping')
                     or any(worker['phase'] in ('starting', 'running') for worker in record['workers'])
                     or any(worker.get('recovery', {}).get('status') == 'running' for worker in record['workers'])
                     or any(update['status'] in ('planning', 'running', 'cancelling') for update in record['updates'])
                     or any(op['status'] == 'intent' for op in record.get('operations', [])))):
                record['phase'] = 'interrupted'
            for worker in record['workers']:
                if worker['phase'] in ('starting', 'running'): worker['phase'] = 'unknown'
                elif worker['phase'] in ('pending', 'ready'): worker['phase'] = 'paused'
                if worker.get('recovery', {}).get('status') == 'running':
                    worker['recovery']['status'] = 'unknown'
                    worker['phase'] = 'unknown'
            for update in record['updates']:
                if update['status'] in ('planning', 'running', 'cancelling'): update['status'] = 'unknown'
                elif update['status'] == 'queued': update['status'] = 'paused'
            for op in record.get('operations', []):
                if op['status'] == 'intent':
                    op['status'] = 'unknown'
                    record['workers'][op['worker']]['phase'] = 'unknown'
            return record
        except (sqlite3.Error, OSError, ValueError, TypeError, KeyError): raise RecoveryError('store unavailable') from None

    def list_ids(self, user, project):
        return self.list_page(user, project)[0]

    def list_page(self, user, project):
        owner, project_key = _identity(user, project)
        try:
            with closing(self._connect()) as db:
                ids = [row[0] for row in db.execute('SELECT team FROM teams WHERE owner=? AND project=? ORDER BY rowid DESC LIMIT 101', (owner, project_key))]
                if any(not isinstance(team, str) or not _RUN.fullmatch(team) for team in ids): raise RecoveryError('invalid store')
                return ids[:100], len(ids) > 100
        except (sqlite3.Error, OSError): raise RecoveryError('store unavailable') from None
