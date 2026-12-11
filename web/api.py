"""Explicit, authenticated foreground loopback server; no initialization."""
import argparse
from collections import deque
import hashlib
import hmac
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import threading
import time
import uuid
from urllib.parse import parse_qs, urlsplit

from coordination_runtime.parallel_runtime import ParallelController
from coordination_runtime.parallel_policy import path_key
from coordination_runtime.recovery_manager import RecoveryManager
from coordination_runtime.resource_guard import ResourceController
from coordination_runtime.state_controller import StateController, StateError, _id, _integer
from .read_model import ReadModel
from .agent_control import AgentSession, AGENTS, inventory, executable
from .direct_model_bridge import catalog, model_ids, provider_endpoint, valid_key, valid_model
from . import codex_report
from .model_team import ModelTeam
from .team_workspace import base_revision, repository_root
from . import credential_store

VIEWS = {'overview', 'board', 'monitor', 'workspaces', 'reviews', 'events', 'settings', 'handoff'}
ROLES = {'viewer': 0, 'operator': 1, 'administrator': 2}
TOKEN = re.compile(r'[A-Za-z0-9_-]{43}')
STATIC = {'/': ('index.html', 'text/html'), '/app.css': ('app.css', 'text/css'),
          '/app.js': ('app.js', 'text/javascript')}


class Refused(Exception):
    def __init__(self, status=400):
        self.status = status


class SavedKeyMissing(Exception):
    pass


def shape(value, keys):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise Refused()


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Refused()
        result[key] = value
    return result


def credential_name(app, session, provider, base_url):
    try:
        endpoint = provider_endpoint(provider, base_url, 'zdr' if provider == 'openrouter' else 'standard')
    except ValueError:
        raise Refused() from None
    return credential_store.target(app.p.root, session['username'], provider, endpoint)


def saved_key(app, session, provider, base_url):
    try:
        key = credential_store.load(credential_name(app, session, provider, base_url))
    except credential_store.CredentialError:
        raise Refused(503) from None
    if not valid_key(key): raise SavedKeyMissing()
    return key


class Console:
    def __init__(self, parallel, auth_file, handoff=None, read_only=False, recovery_store=None):
        self.p = parallel
        self.read_only = read_only
        self.handoff = handoff
        self.recovery_store = recovery_store
        self.recovery_factory = None
        self.recovery_console_lease = None
        self.global_fence_factory = None
        self.global_fence_store = None
        self.global_fence_lease = None
        self.dispatch_fence_error = ''
        self.native_fences = {}
        self.recovery_project = hashlib.sha256((parallel.project_id + '\0' + str(parallel.root)).encode()).hexdigest()
        path = Path(auth_file).absolute()
        if (path.resolve() != path or path.is_relative_to(parallel.root)
                or path.is_relative_to(parallel.workspace.root)):
            raise StateError('External authentication file required.')
        with path.open('rb') as stream:
            raw = stream.read(16385)
        if len(raw) > 16384:
            raise StateError('Authentication configuration exceeds bound.')
        try:
            data = json.loads(raw, object_pairs_hook=unique)
            shape(data, {'schema_version', 'users'})
            if type(data['schema_version']) is not int or data['schema_version'] != 1:
                raise Refused()
            users = data['users']
            if not isinstance(users, list) or not 1 <= len(users) <= 8:
                raise Refused()
            self.users = {}
            for user in users:
                shape(user, {'username', 'role', 'token_sha256'})
                _id(user['username'])
                if (user['username'] in self.users or user['role'] not in ROLES
                        or not isinstance(user['token_sha256'], str)
                        or not re.fullmatch('[a-f0-9]{64}', user['token_sha256'])):
                    raise Refused()
                self.users[user['username']] = user
        except (Refused, ValueError, TypeError, KeyError):
            raise StateError('Authentication configuration invalid.') from None
        self.model = ReadModel(parallel)
        self.sessions = {}
        self.agent_sessions = {}
        self.model_teams = {}
        self.resume_runs = {}
        self.team_cleanup_failed = False
        self.closed = False
        self.failures = deque(maxlen=5)
        # ponytail: four HTTP handlers share one bounded local-controller lock;
        # per-session locks only if measured operator throughput requires them.
        self.lock = threading.RLock()

    def ensure_dispatch_safe(self):
        """Fence this store across consoles, then refuse uncertain native cleanup."""
        from .team_recovery_store import RecoveryError
        self.dispatch_fence_error = '恢復紀錄不可用；請使用主控台設定精靈啟動，或檢查私人儲存狀態。'
        try:
            if self.global_fence_store is None:
                if self.global_fence_factory is None: raise RuntimeError('global fence unavailable')
                self.global_fence_store = self.global_fence_factory()
                if self.global_fence_store is None: raise RuntimeError('global fence unavailable')
            if self.global_fence_lease is None:
                self.global_fence_lease = self.global_fence_store.acquire_console_lease()
            if self.recovery_store is None:
                if self.recovery_factory is None: raise RuntimeError('recovery unavailable')
                self.recovery_store = self.recovery_factory(True)
                if self.recovery_store is None: raise RuntimeError('recovery unavailable')
            if self.recovery_console_lease is None:
                self.recovery_console_lease = self.recovery_store.acquire_console_lease()
            active = self.reconcile_native_fences()
            self.global_fence_store.assert_no_uncertain_native(active)
            self.recovery_store.assert_no_uncertain_native(active)
        except RecoveryError as error:
            if str(error) == 'native cleanup unconfirmed':
                self.dispatch_fence_error = '先前原生工作是否已停止未確認；請保留紀錄並檢查程序，不會自動重派。'
            elif str(error) == 'lease unavailable':
                self.dispatch_fence_error = '另一主控台正在使用恢復紀錄；請先關閉該主控台。'
            return False
        except Exception:
            return False
        return True

    def reconcile_native_fences(self):
        """Retire only confirmed cleanup; exempt currently owned live workers."""
        active = []
        for marker, (kind, owned) in list(self.native_fences.items()):
            with owned.lock:
                if kind == 'team':
                    done = owned.cleanup_finished and owned.phase != 'cleanup_failed'
                    live = not owned.cleanup_finished and owned.phase in ('starting', 'planning', 'running', 'summarizing')
                else:
                    event = getattr(owned, 'cleanup_done', None)
                    done = (owned.closed and event is not None and event.is_set()
                            and owned.job is None and owned.cleanup_failed is False)
                    live = not owned.closed and owned.phase in ('starting', 'ready', 'running') and not owned.cleanup_failed
            if done:
                self.recovery_store.finish_native_fence(marker)
                self.global_fence_store.finish_native_fence(marker)
                del self.native_fences[marker]
            elif live:
                active.append(marker)
        return active

    def begin_native_fence(self):
        marker = secrets.token_hex(16)
        try:
            self.global_fence_store.begin_native_fence(marker)
            self.recovery_store.begin_native_fence(marker)
        except Exception:
            # The caller has not invoked any native constructor yet. Clear an
            # allocated marker only when its store can confirm the update.
            try: self.recovery_store.finish_native_fence(marker)
            except Exception: pass
            try: self.global_fence_store.finish_native_fence(marker)
            except Exception: pass
            raise
        return marker

    def begin_successor_fence(self, sid, controller, index):
        """Fence an owned successor after its exact durable intent is written."""
        with self.lock:
            if self.closed or self.resume_runs.get(sid) is not controller or controller.closed:
                raise StateError('Recovery is unavailable.')
            resume = controller.resume
            active = self.reconcile_native_fences()
            self.global_fence_store.assert_no_uncertain_native(active)
            self.recovery_store.assert_no_uncertain_native(
                active, (resume.owner, resume.project_key, resume.team, index))
            return self.begin_native_fence()

    def finish_successor_fence(self, marker):
        """A caller may retire the marker only after confirmed process cleanup."""
        with self.lock:
            self.recovery_store.finish_native_fence(marker)
            self.global_fence_store.finish_native_fence(marker)

    def login(self, body):
        if isinstance(body, dict) and set(body) == {'username', 'token', 'close_other_sessions'}:
            if type(body['close_other_sessions']) is not bool: raise Refused()
        else:
            shape(body, {'username', 'token'})
        now = time.monotonic()
        while self.failures and now - self.failures[0] >= 60:
            self.failures.popleft()
        if len(self.failures) >= 5:
            raise Refused(429)
        user = self.users.get(body['username']) if isinstance(body['username'], str) else None
        token = body['token']
        digest = hashlib.sha256(token.encode()).hexdigest() if isinstance(token, str) and TOKEN.fullmatch(token) else ''
        if not hmac.compare_digest(digest, user['token_sha256'] if user else '0' * 64):
            self.failures.append(now)
            raise Refused(401)
        if self.closed:
            raise Refused(503)
        if body.get('close_other_sessions', False):
            for sid, session in list(self.sessions.items()):
                if session['username'] == user['username']:
                    self.close_session(sid)
        if len(self.sessions) >= 8:
            raise Refused(429)
        sid = secrets.token_urlsafe(32)
        session = dict(username=user['username'], role='viewer' if self.read_only else user['role'], csrf=secrets.token_urlsafe(32),
                       plans={}, reports={})
        self.sessions[sid] = session
        return sid, session

    def close_session(self, sid):
        with self.lock:
            self.sessions.pop(sid, None)
            team = self.model_teams.pop(sid, None)
            if team:
                team.close()
                if team.snapshot()['phase'] == 'cleanup_failed': self.team_cleanup_failed = True
            resumed = self.resume_runs.get(sid)
            if resumed:
                resumed.close()
                state = resumed.snapshot()
                if state['cleanup_failed']: self.team_cleanup_failed = True
                if not state['active'] and not state['cleanup_failed']: self.resume_runs.pop(sid, None)
            for agent in self.agent_sessions.pop(sid, {}).values():
                agent.close()
            try: self.reconcile_native_fences()
            except Exception: self.team_cleanup_failed = True

    def handoff_summary(self):
        if self.handoff is None:
            return dict(configured=False, initialized=False, last_sync_ms=None,
                        last_error=None, code_revision=None, queue_head=None,
                        ready_tasks=[], peers=[], dispatches=[], acceptance=[])
        try:
            data = self.handoff.summary()
            # Keep HTTP projections limited to the frozen safe summary fields.
            lists = {'ready_tasks': ('task_id', 'owner', 'card_sha256'),
                     'peers': ('machine_id', 'owner'),
                     'dispatches': ('dispatch_id', 'task_id', 'machine_id', 'owner', 'status', 'exit_code'),
                     'acceptance': ('ref', 'evidence_commit', 'tested_commit', 'status', 'test_count', 'verified_ms')}
            result = {k: data.get(k) for k in ('configured', 'initialized', 'last_sync_ms',
                                             'last_error', 'code_revision', 'queue_head')}
            for key, fields in lists.items():
                rows = data.get(key, [])
                if not isinstance(rows, list) or len(rows) > 256:
                    raise ValueError()
                result[key] = [{k: row.get(k) for k in fields} for row in rows]
            if result['last_error'] is not None:
                category = result['last_error']
                result['last_error'] = category if isinstance(category, str) and re.fullmatch('[a-zA-Z_]{1,64}', category) else 'handoff_error'
            for row in [result, *[item for rows in lists for item in result[rows]]]:
                for key, value in row.items():
                    if key in lists:
                        continue
                    if isinstance(value, str):
                        pattern = r'refs/[a-zA-Z0-9_./-]{1,200}' if key == 'ref' else r'[a-zA-Z0-9_. -]{1,128}'
                        if not re.fullmatch(pattern, value):
                            raise ValueError()
                    elif value is not None and type(value) not in (int, bool):
                        raise ValueError()
            return result
        except (ValueError, TypeError, KeyError, AttributeError):
            raise StateError('Handoff snapshot unavailable.') from None

    def handoff_action(self, action, args, execute):
        if self.handoff is None:
            raise StateError('Handoff is not configured.')
        try:
            if action == 'handoff.sync':
                shape(args, set())
                if execute:
                    self.handoff.sync_once()
                return self.handoff_summary()
            shape(args, {'task_id', 'machine_id', 'expected_card_sha256',
                         'expected_revision', 'expected_queue_head'})
            _id(args['task_id']); _id(args['machine_id'])
            for name, size in [('expected_card_sha256', 64), ('expected_revision', 40),
                               ('expected_queue_head', 40)]:
                if not isinstance(args[name], str) or not re.fullmatch('[a-f0-9]{' + str(size) + '}', args[name]):
                    raise Refused()
            result = self.handoff.dispatch(**args, execute=execute)
            projected = {k: result.get(k) for k in ('dispatch_id', 'task_id', 'machine_id', 'owner', 'status')}
            for key, minimum in [('allowed_scope', 1), ('forbidden_scope', 0)]:
                values = result.get(key)
                if not isinstance(values, list) or not minimum <= len(values) <= 64:
                    raise ValueError()
                for value in values:
                    if not isinstance(value, str):
                        raise ValueError()
                    base = value.removesuffix('/**')
                    path_key(base)
                    if any(c in base for c in '*?[]{}'):
                        raise ValueError()
                projected[key] = list(values)
            return projected
        except (ValueError, TypeError, KeyError):
            raise StateError('Handoff refused; refresh and preview again.') from None

    def action(self, action, args, execute=False):
        if self.read_only:
            raise Refused(403)
        if action in ('handoff.sync', 'handoff.dispatch'):
            return self.handoff_action(action, args, execute)
        fields = {'recovery.reconcile': {'run_id', 'request_id', 'expected_version', 'expected_fence', 'reason'},
                  'resource.probe': set(), 'resource.reset': {'expected_sequence'},
                  'board.reconcile': {'request_id'}, 'board.cancel': {'request_id'},
                  'parallel.disable': set()}
        if not isinstance(action, str) or action not in fields:
            raise Refused()
        shape(args, fields[action])
        for key, value in args.items():
            if key.startswith('expected_'):
                _integer(value, 1 if key == 'expected_fence' else 0)
            else:
                _id(value)
        if action == 'recovery.reconcile':
            return RecoveryManager(self.p).reconcile(**args, execute=execute)
        if action == 'resource.probe':
            return ResourceController(self.p).probe(execute=execute)
        if action == 'resource.reset':
            return ResourceController(self.p).reset(**args, execute=execute)
        if action == 'board.reconcile':
            return self.p.board.reconcile(args['request_id'], execute=execute)
        if action == 'board.cancel':
            return self.p.board.cancel(args['request_id'], execute=execute)
        return self.p.disable(execute=execute)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, console, port=0):
        self.app = console
        self.slots = threading.BoundedSemaphore(4)
        super().__init__(('127.0.0.1', port), Handler)
        self.origin = 'http://127.0.0.1:' + str(self.server_port)
        self.cookie = 'coordination_' + str(self.server_port)

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(2)
        return connection, address

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def handle_error(self, request, client_address):
        pass  # Never emit paths, request bodies, cookies or tracebacks.

    def server_close(self):
        with self.app.lock:
            self.app.closed = True
            for sid in set(self.app.sessions) | set(self.app.agent_sessions):
                self.app.close_session(sid)
            try:
                if self.app.recovery_console_lease is not None: self.app.reconcile_native_fences()
            except Exception: pass  # Unconfirmed entries remain durable and block restart.
            lease, self.app.recovery_console_lease = self.app.recovery_console_lease, None
            if lease: lease.close()
            lease, self.app.global_fence_lease = self.app.global_fence_lease, None
            if lease: lease.close()
        super().server_close()


class Handler(BaseHTTPRequestHandler):
    server_version = 'CoordinationConsole'
    sys_version = ''

    def log_message(self, *args):
        pass

    def send_error(self, code, message=None, explain=None):
        self.reply(code, dict(error='Request refused.'))

    def reply(self, code, payload, content_type='application/json', cookie=None):
        raw = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode()
        if len(raw) > 262144:
            code, raw, content_type = 409, b'{"error":"Response exceeds bound."}', 'application/json'
        self.send_response(code)
        for key, value in {'Content-Type': content_type + '; charset=utf-8', 'Content-Length': str(len(raw)),
                'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'X-Frame-Options': 'DENY',
                'Referrer-Policy': 'no-referrer', 'Content-Security-Policy': "default-src 'self'; script-src 'self'; "
                "style-src 'self'; connect-src 'self'; img-src 'self'; object-src 'none'; base-uri 'none'; "
                "frame-ancestors 'none'; form-action 'self'", 'Connection': 'close'}.items():
            self.send_header(key, value)
        if cookie is not None:
            self.send_header('Set-Cookie', self.server.cookie + '=' + cookie + '; Path=/; HttpOnly; SameSite=Strict' + ('' if cookie else '; Max-Age=0'))
        self.end_headers()
        self.wfile.write(raw)
        self.close_connection = True

    def session(self):
        raw = self.headers.get('Cookie', '')
        if len(raw) > 4096:
            raise Refused(401)
        if sum(part.strip().startswith(self.server.cookie + '=') for part in raw.split(';')) != 1:
            raise Refused(401)
        jar = SimpleCookie(); jar.load(raw)
        morsel = jar.get(self.server.cookie)
        sid = morsel.value if morsel else ''
        session = self.server.app.sessions.get(sid)
        if not session:
            self.server.app.close_session(sid)
            raise Refused(401)
        if self.command == 'POST' and not hmac.compare_digest(self.headers.get('X-CSRF-Token', ''), session['csrf']):
            raise Refused(403)
        return sid, session

    def dispatch(self):
        if self.client_address[0] != '127.0.0.1':
            raise Refused(403)
        if sum(len(k) + len(v) for k, v in self.headers.items()) > 16384:
            raise Refused(431)
        for key in self.headers:
            if len(self.headers.get_all(key)) != 1:
                raise Refused()
        if self.headers.get('Host') != self.server.origin.removeprefix('http://'):
            raise Refused(403)
        origin = self.headers.get('Origin')
        if origin is not None and origin != self.server.origin:
            raise Refused(403)
        if self.headers.get('Transfer-Encoding') is not None:
            raise Refused()
        parsed = urlsplit(self.path)
        if parsed.scheme or parsed.netloc or parsed.fragment or len(self.path) > 2048:
            raise Refused()
        route = parsed.path
        if self.command == 'GET' and route in STATIC and not parsed.query:
            if self.headers.get('Content-Length') not in (None, '0'):
                raise Refused()
            name, mime = STATIC[route]
            return self.reply(200, (Path(__file__).parent / 'static' / name).read_bytes(), mime)
        body = None
        if self.command == 'POST':
            if origin != self.server.origin or parsed.query:
                raise Refused(403)
            if self.headers.get('Content-Type') != 'application/json':
                raise Refused(415)
            length = self.headers.get('Content-Length', '')
            limit = 262144 if route in ('/api/agent/prompt', '/api/team/start') else 16384
            if not re.fullmatch(r'[0-9]{1,6}', length) or not 0 < int(length) <= limit:
                raise Refused(413)
            raw = self.rfile.read(int(length))
            if len(raw) != int(length):
                raise Refused()
            body = json.loads(raw, object_pairs_hook=unique,
                              parse_constant=lambda _: (_ for _ in ()).throw(Refused()))
        elif self.headers.get('Content-Length') not in (None, '0'):
            raise Refused()
        app = self.server.app
        if route == '/api/direct/models' and self.command == 'GET':
            with app.lock:
                if app.closed: raise Refused(503)
                _, user = self.session()
                if ROLES[user['role']] < 2: raise Refused(403)
            query = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=1, strict_parsing=True)
            if not set(query) <= {'privacy'} or any(len(v) != 1 for v in query.values()): raise Refused()
            privacy = query.get('privacy', ['zdr'])[0]
            if privacy not in ('zdr', 'standard'): raise Refused()
            try:
                return self.reply(200, {'models': catalog() if privacy == 'zdr' else catalog(privacy=privacy)})
            except Exception:
                raise Refused(503) from None
        if route == '/api/monitor-health' and self.command == 'GET':
            secret = getattr(app, 'monitor_health_secret', None)
            query = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=1, strict_parsing=True)
            nonce = query.get('nonce', [])
            if not app.read_only or not secret or set(query) != {'nonce'} or len(nonce) != 1 or not re.fullmatch(r'[a-f0-9]{32}', nonce[0]):
                raise Refused(404)
            pid = os.getpid()
            proof = hmac.new(bytes.fromhex(secret), (nonce[0] + ':' + str(pid)).encode('ascii'), hashlib.sha256).hexdigest()
            return self.reply(200, {'pid': pid, 'read_only': True, 'proof': proof})
        workspace_current = None
        native_start = (route == '/api/team/start' and self.command == 'POST' and isinstance(body, dict)
                        and isinstance(body.get('workers'), list)
                        and any(isinstance(w, dict) and w.get('kind') in ('opencode', 'hermes') for w in body['workers']))
        workspace_query = route == '/api/team/workspace' and self.command == 'GET'
        if native_start or workspace_query:
            with app.lock:
                if app.closed: raise Refused(503)
                _, user = self.session()
                if ROLES[user['role']] < 2: raise Refused(403)
            if workspace_query:
                query = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=1, strict_parsing=True) if parsed.query else {}
                if query not in ({}, {'ref': ['origin/main']}): raise Refused()
                workspace_ref = query.get('ref', ['HEAD'])[0]
            else:
                workspace_ref = body.get('workspace_ref', 'HEAD')
                if workspace_ref not in ('HEAD', 'origin/main'): raise Refused()
            workspace_current = base_revision(app.p.workspace) if workspace_ref == 'HEAD' else base_revision(app.p.workspace, workspace_ref)
            if workspace_query:
                root = str(repository_root(app.p.workspace))
                with app.lock:
                    if app.closed: raise Refused(503)
                    _, user = self.session()
                    if ROLES[user['role']] < 2: raise Refused(403)
                    return self.reply(200, {'repository': root, 'base_sha': workspace_current})
        with app.lock:
            if app.closed:
                raise Refused(503)
            if route == '/api/login' and self.command == 'POST':
                sid, session = app.login(body)
                return self.reply(200, {k: session[k] for k in ('username', 'role', 'csrf')}, cookie=sid)
            sid, session = self.session()
            if route == '/api/session' and self.command == 'GET' and not parsed.query:
                return self.reply(200, {k: session[k] for k in ('username', 'role', 'csrf')})
            if route == '/api/logout' and self.command == 'POST':
                shape(body, set()); app.close_session(sid)
                return self.reply(200, dict(logged_out=True), cookie='')
            if route == '/api/agents' and self.command == 'GET' and not parsed.query:
                sessions = app.agent_sessions.get(sid, {})
                thread = os.environ.get('CODEX_THREAD_ID', '') if session['role'] == 'administrator' else ''
                try:
                    if str(uuid.UUID(thread)) != thread: thread = ''
                except ValueError:
                    thread = ''
                return self.reply(200, dict(agents=inventory(), sessions={k: v.snapshot() for k, v in sessions.items()}, codex_thread=thread,
                                            team=app.model_teams[sid].snapshot() if sid in app.model_teams else None))
            if route in ('/api/workspace-alerts', '/api/workspace-alerts/ack'):
                if ROLES[session['role']] < 2: raise Refused(403)
                if parsed.query or (route.endswith('/ack') and self.command != 'POST') or (not route.endswith('/ack') and self.command != 'GET'): raise Refused()
                if app.recovery_store is None and app.recovery_factory:
                    try: app.recovery_store = app.recovery_factory(False)
                    except Exception: raise Refused(503) from None
                if app.recovery_store is None:
                    if self.command == 'POST': raise Refused(503)
                    return self.reply(200, {'alerts': [], 'truncated': False})
                try:
                    if self.command == 'GET':
                        alerts, truncated = app.recovery_store.workspace_alerts(session['username'], app.recovery_project)
                        return self.reply(200, {'alerts': alerts, 'truncated': truncated})
                    shape(body, {'id', 'stop'})
                    if not app.recovery_store.acknowledge_workspace_alert(session['username'], app.recovery_project, body['id'], body['stop']): raise Refused(409)
                    return self.reply(200, {'acknowledged': True})
                except Refused: raise
                except Exception: raise Refused(503) from None
            if route == '/api/team/history' and self.command == 'GET':
                if ROLES[session['role']] < 2: raise Refused(403)
                query = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=1, strict_parsing=True) if parsed.query else {}
                if query and (set(query) != {'team_id'} or len(query['team_id']) != 1 or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', query['team_id'][0])): raise Refused()
                if app.recovery_store is None and app.recovery_factory:
                    try: app.recovery_store = app.recovery_factory(False)
                    except Exception: raise Refused(503) from None
                    if app.recovery_store is None:
                        if query: raise Refused(404)
                        return self.reply(200, {'teams': [], 'truncated': False})
                if app.recovery_store is None: raise Refused(503)
                try:
                    if not query:
                        teams, truncated = app.recovery_store.list_page(session['username'], app.recovery_project)
                        return self.reply(200, {'teams': teams, 'truncated': truncated})
                    team_id = query['team_id'][0]
                    if any(t.instance_id == team_id and t.snapshot()['phase'] not in ('done', 'failed', 'stopped', 'cleanup_failed') for t in app.model_teams.values()):
                        raise Refused(409)
                    record = app.recovery_store.load(session['username'], app.recovery_project, team_id)
                    if record is None: raise Refused(404)
                    return self.reply(200, record)
                except Refused: raise
                except Exception: raise Refused(503) from None
            if route in ('/api/keys/status', '/api/keys/save', '/api/keys/delete') and self.command == 'POST':
                if ROLES[session['role']] < 2: raise Refused(403)
                shape(body, {'provider', 'base_url', 'api_key'} if route.endswith('/save') else {'provider', 'base_url'})
                name = credential_name(app, session, body['provider'], body['base_url'])
                try:
                    if route.endswith('/save'):
                        if not valid_key(body['api_key']): raise Refused()
                        credential_store.save(name, body['api_key'])
                        return self.reply(200, {'saved': True})
                    if route.endswith('/delete'):
                        credential_store.delete(name)
                        return self.reply(200, {'saved': False})
                    return self.reply(200, {'saved': credential_store.load(name) is not None})
                except credential_store.CredentialError:
                    raise Refused(503) from None
            if route == '/api/team/start' and self.command == 'POST':
                if ROLES[session['role']] < 2: raise Refused(403)
                if not app.ensure_dispatch_safe():
                    return self.reply(503, {'error': app.dispatch_fence_error})
                if any(run.snapshot()['cleanup_failed'] for run in app.resume_runs.values()): raise Refused(503)
                if any(run.snapshot()['active'] for run in app.resume_runs.values()): raise Refused(409)
                # An earlier check can race the last resume thread completing:
                # re-read the durable fence after observing no active threads.
                if not app.ensure_dispatch_safe(): return self.reply(503, {'error': app.dispatch_fence_error})
                resumed = app.resume_runs.get(sid)
                if resumed:
                    state = resumed.snapshot()
                    if state['active'] or state['cleanup_failed'] or not resumed.closed: raise Refused(409)
                    app.resume_runs.pop(sid, None)
                if app.team_cleanup_failed or any(team.snapshot()['phase'] == 'cleanup_failed' for team in app.model_teams.values()):
                    return self.reply(503, {'error': '無法確認先前的模型程序已停止；請檢查並重新啟動主控台。'})
                if isinstance(body, dict) and ('workspace_ack' in body or 'workspace_base' in body):
                    keys = {'task', 'workers', 'workspace_ack', 'workspace_base'}
                    if 'workspace_ref' in body: keys.add('workspace_ref')
                    shape(body, keys)
                    if type(body['workspace_ack']) is not bool: raise Refused()
                else: shape(body, {'task', 'workers'})
                task, workers = body['task'], body['workers']
                if not isinstance(task, str) or not 1 <= len(task.strip()) <= 8000 or not isinstance(workers, list) or not 2 <= len(workers) <= 6: raise Refused()
                existing = app.model_teams.get(sid)
                if existing and existing.snapshot()['phase'] not in ('done', 'failed', 'stopped'): raise Refused(409)
                configs = []
                for index, worker in enumerate(workers):
                    if isinstance(worker, dict) and worker.get('kind') in ('opencode', 'hermes'):
                        shape(worker, {'kind', 'model'})
                        if index == 0 or body.get('workspace_ack') is not True: raise Refused()
                        if not isinstance(worker['model'], str) or len(worker['model']) > 200: raise Refused()
                        binary = executable(worker['kind'])
                        if not binary: raise Refused(409)
                        if worker['kind'] == 'hermes':
                            from .agent_bridge import agent_command
                            try: agent_command(binary)
                            except RuntimeError: return self.reply(409, {'error': '此 Hermes 版本的共享後端尚未通過主控台防護驗證。'})
                        configs.append(dict(kind=worker['kind'], provider=worker['kind'], base_url='', privacy='', models=[worker['model']]))
                        continue
                    if isinstance(worker, dict) and 'use_saved' in worker:
                        shape(worker, {'provider', 'base_url', 'privacy', 'model', 'api_key', 'use_saved'})
                        if type(worker['use_saved']) is not bool or (worker['use_saved'] and worker['api_key']): raise Refused()
                    else: shape(worker, {'provider', 'base_url', 'privacy', 'model', 'api_key'})
                    if not valid_model(worker['model']): raise Refused()
                    try: provider_endpoint(worker['provider'], worker['base_url'], worker['privacy'])
                    except ValueError: raise Refused()
                    key = saved_key(app, session, worker['provider'], worker['base_url']) if worker.get('use_saved') else worker['api_key']
                    if not valid_key(key): raise Refused()
                    configs.append(dict(key=key, models=[worker['model']], provider=worker['provider'], base_url=worker['base_url'], privacy=worker['privacy']))
                if existing: existing.close()
                native = any(c.get('kind') in ('opencode', 'hermes') for c in configs)
                if native and len(task.strip()) > 3000: raise Refused()
                if native and (not isinstance(body.get('workspace_base'), str) or body['workspace_base'] != workspace_current):
                    return self.reply(409, {'error': '專案版本已改變；請重新確認來源專案及版本。'})
                if app.recovery_store is None and app.recovery_factory:
                    try: app.recovery_store = app.recovery_factory(True)
                    except Exception: raise Refused(503) from None
                recovery = dict(recovery_store=app.recovery_store, recovery_user=session['username'], recovery_project=app.recovery_project) if app.recovery_store else {}
                try:
                    marker = app.begin_native_fence() if native else None
                    team = ModelTeam(app.p.root, task.strip(), configs, workspace_manager=app.p.workspace, workspace_base=body['workspace_base'], workspace_ref=workspace_ref, native_fence_marker=marker, **recovery) if native else ModelTeam(app.p.root, task.strip(), configs, **recovery)
                    if marker: app.native_fences[marker] = ('team', team)
                except Exception:
                    return self.reply(503, {'error': '團隊啟動未確認；請保留恢復紀錄並檢查程序。'})
                app.model_teams[sid] = team
                return self.reply(200, team.snapshot())
            if route == '/api/team/resume/claim' and self.command == 'GET':
                if ROLES[session['role']] < 2: raise Refused(403)
                query = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=1, strict_parsing=True)
                if set(query) != {'team_id'} or len(query['team_id']) != 1: raise Refused()
                if app.recovery_store is None: raise Refused(503)
                from .team_resume import ResumeSession, ResumeError
                try: claim = ResumeSession.lookup(app.recovery_store, session['username'], app.recovery_project, query['team_id'][0])
                except ResumeError: raise Refused(503) from None
                return self.reply(200, {'claim':claim})
            if route == '/api/team/resume' and self.command == 'GET':
                if ROLES[session['role']] < 2: raise Refused(403)
                resumed = app.resume_runs.get(sid)
                if not resumed: raise Refused(404)
                return self.reply(200, resumed.snapshot())
            if route == '/api/team/resume' and self.command == 'POST':
                if ROLES[session['role']] < 2: raise Refused(403)
                if not app.ensure_dispatch_safe():
                    return self.reply(503, {'error': app.dispatch_fence_error})
                keys = {'team_id', 'request_id', 'workers', 'allow_unknown_direct'}
                if isinstance(body, dict) and 'allow_native_handoff' in body:
                    keys.add('allow_native_handoff')
                    if type(body['allow_native_handoff']) is not bool: raise Refused()
                if isinstance(body, dict) and 'allow_replan' in body:
                    keys.add('allow_replan')
                    if type(body['allow_replan']) is not bool: raise Refused()
                shape(body, keys)
                if app.team_cleanup_failed or any(team.snapshot()['phase'] == 'cleanup_failed' for team in app.model_teams.values()): raise Refused(503)
                if any(run.snapshot()['cleanup_failed'] for run in app.resume_runs.values()): raise Refused(503)
                if any(run.snapshot()['active'] for run in app.resume_runs.values()): raise Refused(409)
                if not app.ensure_dispatch_safe(): return self.reply(503, {'error': app.dispatch_fence_error})
                if app.recovery_store is None: raise Refused(503)
                existing = app.model_teams.get(sid)
                if existing and existing.snapshot()['phase'] not in ('done', 'failed', 'stopped'): raise Refused(409)
                prior = app.resume_runs.get(sid)
                if prior:
                    state = prior.snapshot()
                    if state['active'] or state['cleanup_failed'] or not prior.closed: raise Refused(409)
                from .team_resume import ResumeSession, ResumeError
                from .team_resume_runner import ResumeController, NativeResumeExecutor
                try:
                    args = (app.recovery_store, session['username'], app.recovery_project,
                            body['team_id'], body['request_id'], body['workers'], body['allow_unknown_direct'])
                    options = {}
                    if body.get('allow_native_handoff'): options['allow_native_handoff'] = True
                    if body.get('allow_replan'): options['allow_replan'] = True
                    run = ResumeSession(*args, **options)
                except ResumeError:
                    return self.reply(409, {'error':'無法安全接續；請核對原任務、工作者、憑證及執行狀態。'})
                controller = ResumeController(run, app.p.root, lambda row: saved_key(app, session, row['provider'], row['base_url']))
                app.resume_runs[sid] = controller
                if body.get('allow_native_handoff'):
                    base_sha = run.snapshot()['source']['base_sha']
                    controller.native_executor_factory = lambda index: NativeResumeExecutor(
                        app.p.workspace, base_sha,
                        lambda: app.begin_successor_fence(sid, controller, index),
                        app.finish_successor_fence,
                        lambda status, incident=secrets.token_hex(16): app.recovery_store.workspace_alert(session['username'], app.recovery_project, run.team, index, incident, status))
                    def auto_handoff(index):
                        from .team_native_handoff import DurableStoppedReceipt
                        from .team_workspace import base_revision as handoff_base_revision
                        source = run.snapshot()['source']
                        worker = source['workers'][index]
                        ref = next((name for name in ('HEAD', 'origin/main')
                                    if handoff_base_revision(app.p.workspace, name) == source['base_sha']), None)
                        if ref is None or not worker.get('workspace_id'): raise ValueError()
                        agent = DurableStoppedReceipt(run, app.p.workspace, index, app.global_fence_store,
                            lambda: not app.closed and app.resume_runs.get(sid) is controller
                            and app.global_fence_lease is not None and app.recovery_console_lease is not None)
                        agent.verify(app.p.workspace.path(worker['workspace_id']))
                        return app.p.workspace, agent, ref
                    controller.auto_handoff_factory = auto_handoff
                try: controller.start()
                except Exception:
                    controller.close()
                    return self.reply(503, {'error':'續跑啟動未確認；請檢查原紀錄及續跑狀態。'})
                return self.reply(200, controller.snapshot())
            if route == '/api/team/resume/handoff' and self.command == 'POST':
                if ROLES[session['role']] < 2: raise Refused(403)
                shape(body, {'team_id', 'request_id', 'worker'})
                index = body['worker']
                resumed = app.resume_runs.get(sid)
                team = app.model_teams.get(sid)
                if (type(index) is not int or index < 0 or not resumed
                        or resumed.closed or body['team_id'] != resumed.resume.team
                        or body['request_id'] != resumed.resume.request_id): raise Refused(409)
                try:
                    source = resumed.resume.snapshot()['source']
                    if index >= len(source['workers']): raise ValueError()
                    if team and team.instance_id == resumed.resume.team:
                        with team.lock:
                            if (not team.cleanup_finished or team.phase not in ('failed', 'stopped')
                                    or team.recovery_user != session['username'] or team.recovery_project != app.recovery_project
                                    or team.recovery_store is not app.recovery_store or team.workspace_manager is not app.p.workspace
                                    or index >= len(team.agents) or index >= len(team.assignments)):
                                raise ValueError()
                            row, worker, agent = team.assignments[index], source['workers'][index], team.agents[index]
                            if (row['kind'] not in ('opencode', 'hermes') or row['kind'] != worker['kind']
                                    or not isinstance(agent, AgentSession) or agent.agent != row['kind'] or not worker['workspace_id']
                                    or Path(row['workspace']) != team.workspace_manager.path(worker['workspace_id'])
                                    or team.base_sha != source['base_sha']): raise ValueError()
                            ref = team.workspace_ref
                    else:
                        from .team_native_handoff import DurableStoppedReceipt
                        from .team_workspace import base_revision as handoff_base_revision
                        worker = source['workers'][index]
                        if not worker.get('workspace_id'): raise ValueError()
                        ref = next((name for name in ('HEAD', 'origin/main')
                                    if handoff_base_revision(app.p.workspace, name) == source['base_sha']), None)
                        if ref is None: raise ValueError()
                        agent = DurableStoppedReceipt(resumed.resume, app.p.workspace, index, app.global_fence_store,
                            lambda: not app.closed and app.resume_runs.get(sid) is resumed
                            and app.global_fence_lease is not None and app.recovery_console_lease is not None)
                        agent.verify(app.p.workspace.path(worker['workspace_id']))
                    resumed.prepare_native(index, app.p.workspace, agent, ref)
                except Exception:
                    return self.reply(409, {'error':'無法確認原工作者身分或停止狀態；交接未開始。'})
                return self.reply(200, resumed.snapshot())
            if route == '/api/team/resume/stop' and self.command == 'POST':
                if ROLES[session['role']] < 2: raise Refused(403)
                shape(body, {'team_id', 'request_id'})
                resumed = app.resume_runs.get(sid)
                if not resumed or body['team_id'] != resumed.resume.team or body['request_id'] != resumed.resume.request_id: raise Refused(409)
                resumed.close()
                if resumed.snapshot()['cleanup_failed']: app.team_cleanup_failed = True
                return self.reply(200, resumed.snapshot())
            if route == '/api/team/stop' and self.command == 'POST':
                if ROLES[session['role']] < 2: raise Refused(403)
                shape(body, {'instance_id'})
                team = app.model_teams.get(sid)
                if not team or body['instance_id'] != team.instance_id: raise Refused(409)
                team.close()
                try: app.reconcile_native_fences()
                except Exception: return self.reply(503, {'error': '已要求停止，但程序清理紀錄未確認；請保留紀錄檢查。'})
                return self.reply(200, team.snapshot())
            if route == '/api/team/update' and self.command == 'POST':
                if ROLES[session['role']] < 2: raise Refused(403)
                if not app.ensure_dispatch_safe():
                    return self.reply(503, {'error': app.dispatch_fence_error})
                shape(body, {'instance_id', 'update_id', 'text', 'worker'} if isinstance(body, dict) and 'worker' in body else {'instance_id', 'update_id', 'text'})
                team = app.model_teams.get(sid)
                if not team or body['instance_id'] != team.instance_id: raise Refused(409)
                if not isinstance(body['update_id'], str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}|[0-9a-fA-F-]{36}', body['update_id']): raise Refused()
                if not isinstance(body['text'], str) or not 1 <= len(body['text'].strip()) <= 2000: raise Refused()
                try: team.update(body['update_id'], body['text'].strip(), body.get('worker'))
                except ValueError: raise Refused(409)
                except Exception: return self.reply(503, {'error': '無法保存恢復紀錄，更新未確認送出。'})
                if team.snapshot().get('error') == '無法保存恢復紀錄；未繼續派工。':
                    return self.reply(503, {'error': '無法保存恢復紀錄，更新未確認送出。'})
                return self.reply(200, team.snapshot())
            if route == '/api/team/permission' and self.command == 'POST':
                if ROLES[session['role']] < 2: raise Refused(403)
                shape(body, {'instance_id', 'index', 'token', 'choice'})
                team = app.model_teams.get(sid)
                if not team or body['instance_id'] != team.instance_id: raise Refused(409)
                try: team.answer(body['index'], body['token'], body['choice'])
                except (ValueError, StateError): raise Refused(409)
                except Exception: return self.reply(503, {'error': '無法保存恢復紀錄，未確認權限操作。'})
                return self.reply(200, team.snapshot())
            if route == '/api/agent/report' and self.command == 'POST':
                if ROLES[session['role']] < 2: raise Refused(403)
                shape(body, {'agent', 'thread', 'response_sha256'})
                name, thread, digest = body['agent'], body['thread'], body['response_sha256']
                if not isinstance(name, str) or name not in AGENTS or not isinstance(thread, str) or not isinstance(digest, str): raise Refused()
                try:
                    if str(uuid.UUID(thread)) != thread: raise ValueError()
                except ValueError:
                    raise Refused() from None
                agent = app.agent_sessions.get(sid, {}).get(name)
                if not agent: raise Refused(409)
                with agent.lock:
                    response = agent.response
                    if (agent.phase != 'ready' or agent.error or not response or not agent.turn
                            or not hmac.compare_digest(hashlib.sha256(response.encode('utf-8')).hexdigest(), digest)):
                        raise Refused(409)
                    key = (thread, name, id(agent), agent.turn)
                reports = session['reports']
                if key in reports or len(reports) >= 64: raise Refused(409)
                # Reserve before dispatch: an uncertain result must not be retried.
                reports[key] = 'unknown'
                try:
                    codex_report.enqueue(thread, name, response, app.p.root)
                except Exception:
                    return self.reply(503, {'error': '回報結果未確認；請先在 Codex 檢查佇列，避免重送。'})
                reports[key] = 'queued'
                return self.reply(200, {'status': 'queued'})
            if self.command == 'POST' and route in {'/api/agent/start', '/api/agent/model', '/api/agent/prompt', '/api/agent/permission', '/api/agent/stop'}:
                if ROLES[session['role']] < 2: raise Refused(403)
                if route in ('/api/agent/start', '/api/agent/prompt'):
                    if any(run.snapshot()['active'] for run in app.resume_runs.values()): raise Refused(409)
                    if not app.ensure_dispatch_safe():
                        return self.reply(503, {'error': app.dispatch_fence_error})
                keys = {'/api/agent/start': {'agent'}, '/api/agent/model': {'agent', 'model'},
                        '/api/agent/prompt': {'agent', 'text'}, '/api/agent/permission': {'agent', 'choice'},
                        '/api/agent/stop': {'agent'}}[route]
                if (route == '/api/agent/start' and isinstance(body, dict) and body.get('agent') == 'direct'
                        and set(body) in ({'agent', 'api_key', 'model'}, {'agent', 'api_key', 'model', 'privacy'},
                                          {'agent', 'api_key', 'model', 'privacy', 'provider'},
                                          {'agent', 'api_key', 'model', 'privacy', 'provider', 'base_url'},
                                          {'agent', 'api_key', 'model', 'privacy', 'provider', 'base_url', 'use_saved'})):
                    if not valid_model(body['model']): raise Refused()
                    privacy, provider = body.get('privacy', 'zdr'), body.get('provider', 'openrouter')
                    base_url = body.get('base_url', '')
                    try: provider_endpoint(provider, base_url, privacy)
                    except ValueError: raise Refused()
                    if 'use_saved' in body and (type(body['use_saved']) is not bool or (body['use_saved'] and body['api_key'])): raise Refused()
                    key = saved_key(app, session, provider, base_url) if body.get('use_saved') else body['api_key']
                    if not valid_key(key): raise Refused()
                    direct_config = {'key': key, 'models': [body['model']], 'privacy': privacy,
                                     'provider': provider, 'base_url': base_url}
                elif (route == '/api/agent/model' and isinstance(body, dict) and body.get('agent') == 'direct'):
                    if set(body) == {'agent', 'model'}: raise Refused(409)
                    shape(body, {'agent', 'model', 'instance_id', 'privacy', 'provider', 'base_url', 'current_model'})
                    direct_config = None
                elif (route == '/api/agent/prompt' and isinstance(body, dict) and body.get('agent') == 'direct'):
                    if set(body) in ({'agent', 'text'}, {'agent', 'text', 'instance_id', 'privacy', 'model'}): raise Refused(409)
                    shape(body, {'agent', 'text', 'instance_id', 'privacy', 'model', 'provider', 'base_url'})
                    direct_config = None
                elif route == '/api/agent/stop' and isinstance(body, dict) and body.get('agent') == 'direct':
                    if set(body) == {'agent'}: raise Refused(409)
                    shape(body, {'agent', 'instance_id', 'provider', 'base_url'})
                    direct_config = None
                else:
                    shape(body, keys)
                    direct_config = None
                name = body['agent']
                if not isinstance(name, str) or name not in AGENTS: raise Refused()
                sessions = app.agent_sessions.get(sid, {})
                agent = sessions.get(name)
                if route == '/api/agent/start':
                    if agent and agent.snapshot()['phase'] not in ('stopped', 'failed'): raise Refused(409)
                    if name == 'direct' and direct_config is None and not (valid_key(os.environ.get('COORDINATION_OPENROUTER_API_KEY')) and model_ids()): raise Refused(409)
                    if agent: agent.close()
                    sessions = app.agent_sessions.setdefault(sid, {})
                    try:
                        marker = app.begin_native_fence() if name != 'direct' else None
                        if name == 'direct' and direct_config is not None:
                            agent = AgentSession(name, app.p.root, direct_config=direct_config)
                        else:
                            agent = AgentSession(name, app.p.root)
                        if marker: app.native_fences[marker] = ('agent', agent)
                    except Exception:
                        return self.reply(503, {'error': 'Agent 啟動未確認；請保留恢復紀錄並檢查程序。'})
                    sessions[name] = agent
                elif not agent: raise Refused(409)
                elif route == '/api/agent/stop':
                    if name == 'direct':
                        with agent.lock:
                            if (body['instance_id'] != agent.instance_id or body['provider'] != agent.provider
                                    or body['base_url'] != agent.base_url): raise Refused(409)
                            agent.close()
                    else: agent.close()
                    try: app.reconcile_native_fences()
                    except Exception: return self.reply(503, {'error': '已要求停止，但程序清理紀錄未確認；請保留紀錄檢查。'})
                elif route == '/api/agent/model':
                    if name == 'direct':
                        with agent.lock:
                            if (not isinstance(body['instance_id'], str) or body['instance_id'] != agent.instance_id
                                    or body['privacy'] != agent.privacy or body['provider'] != agent.provider
                                    or body['base_url'] != agent.base_url or body['current_model'] != agent.model):
                                raise Refused(409)
                            agent.select(body['model'])
                    else:
                        agent.select(body['model'])
                elif route == '/api/agent/prompt':
                    if name == 'direct':
                        with agent.lock:
                            if (not isinstance(body['instance_id'], str) or body['instance_id'] != agent.instance_id
                                    or body['privacy'] != agent.privacy or body['model'] != agent.model
                                    or body['provider'] != agent.provider or body['base_url'] != agent.base_url):
                                raise Refused(409)
                            agent.prompt(body['text'])
                    else:
                        agent.prompt(body['text'])
                else: agent.answer(body['choice'])
                return self.reply(200, agent.snapshot())
            if route == '/api/view' and self.command == 'GET':
                query = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=4, strict_parsing=True)
                if not set(query) <= {'name', 'offset', 'after', 'limit'} or any(len(v) != 1 for v in query.values()):
                    raise Refused()
                name = query.get('name', ['overview'])[0]
                if name not in VIEWS:
                    raise Refused()
                numbers = {}
                for key, default, low, high in [('offset', 0, 0, 1000000), ('after', 0, 0, 2**63-1), ('limit', 50, 1, 100)]:
                    value = query.get(key, [str(default)])[0]
                    if not re.fullmatch(r'[0-9]{1,19}', value):
                        raise Refused()
                    numbers[key] = int(value); _integer(numbers[key], low, high)
                if name == 'handoff':
                    return self.reply(200, dict(view=name, project_id=app.p.project_id,
                        sampled_ms=time.time_ns() // 1_000_000, handoff=app.handoff_summary()))
                return self.reply(200, app.model.view(name, **numbers))
            if self.command == 'POST' and route in {'/api/inspect', '/api/preview', '/api/execute'}:
                if ROLES[session['role']] < (2 if route == '/api/execute' else 1):
                    raise Refused(403)
                # Verify bound database even before planning a controller action.
                is_handoff = (route == '/api/preview' and isinstance(body, dict)
                              and body.get('action') in ('handoff.sync', 'handoff.dispatch'))
                if route == '/api/execute' and isinstance(body, dict) and isinstance(body.get('plan'), str):
                    saved = session['plans'].get(body['plan'], {})
                    is_handoff = saved.get('action') in ('handoff.sync', 'handoff.dispatch')
                if not is_handoff:
                    with app.p.controller._db() as db:
                        app.model.binding(db)
                if route == '/api/inspect':
                    shape(body, {'run_id'}); _id(body['run_id'])
                    return self.reply(200, RecoveryManager(app.p).inspect(body['run_id']))
                if route == '/api/preview':
                    shape(body, {'action', 'args'})
                    result = app.action(body['action'], body['args'])
                    now = time.monotonic()
                    session['plans'] = {k: v for k, v in session['plans'].items() if now < v['expires']}
                    if len(session['plans']) >= 8:
                        raise Refused(429)
                    plan = secrets.token_urlsafe(32)
                    session['plans'][plan] = dict(action=body['action'], args=body['args'], expires=now + 60)
                    return self.reply(200, dict(plan=plan, action=body['action'], args=body['args'], preview=result, expires_in=60))
                shape(body, {'plan'})
                if not isinstance(body['plan'], str):
                    raise Refused()
                plan = session['plans'].pop(body['plan'], None)
                if not plan or time.monotonic() >= plan['expires']:
                    raise Refused(409)
                result = app.action(plan['action'], plan['args'], execute=True)
                app.model.cached_at = 0
                return self.reply(200, dict(action=plan['action'], result=result))
            raise Refused(404)

    def handle_request(self):
        try:
            self.dispatch()
        except SavedKeyMissing:
            self.reply(409, {'error': '找不到此供應商及網址的已保存金鑰。'})
        except Refused as error:
            self.reply(error.status, dict(error='Request refused.'))
        except StateError:
            self.reply(409, dict(error='Controller refused; refresh state and preview again.'))
        except (ValueError, TypeError, KeyError, UnicodeError, RecursionError):
            self.reply(400, dict(error='Invalid request or metadata.'))
        except OSError:
            self.reply(503, dict(error='Local service unavailable.'))

    do_GET = handle_request
    do_POST = handle_request


def handoff_service(config, parallel):
    if config is None:
        return None
    try:
        from coordination_runtime.github_handoff import HandoffService
        return HandoffService(config, parallel.root, parallel.project_id)
    except (ImportError, ValueError, OSError):
        raise StateError('Handoff configuration unavailable.') from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('repo', 'db', 'workspaces', 'project-id', 'auth-file'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--handoff-config')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--duration', type=int, default=0)
    args = parser.parse_args(argv)
    if not 1024 <= args.port <= 65535 or not (args.duration == 0 or 10 <= args.duration <= 1800):
        parser.error('Port or lifetime outside allowed range.')
    server = timer = None
    try:
        p = ParallelController(StateController(args.db), args.repo, args.workspaces, args.project_id)
        server = Server(Console(p, args.auth_file, handoff=handoff_service(args.handoff_config, p)), args.port)
        if args.duration:
            timer = threading.Timer(args.duration, server.shutdown); timer.daemon = True; timer.start()
        print(json.dumps(dict(origin=server.origin, duration=args.duration)), flush=True)
        server.serve_forever(poll_interval=0.25)
        return 0
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError, StateError):
        print('Local console configuration unavailable.', flush=True)
        return 2
    finally:
        if timer is not None:
            timer.cancel()
        if server is not None:
            server.server_close()


if __name__ == '__main__':
    raise SystemExit(main())
