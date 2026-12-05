"""Synthetic cross-console dispatch fencing; no native processes or real keys."""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import threading

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_parallel_runtime import system
from test_web_console import console, login, request
from web.team_recovery_store import TeamRecoveryStore
from web import api
import console_setup

pytestmark = pytest.mark.skipif(os.name != 'nt', reason='Windows console lease')


def make_store(path):
    path.mkdir()
    return TeamRecoveryStore(path, lambda *args, **kwargs: None)


def add_attempt(store, state):
    with sqlite3.connect(store.path) as db:
        db.execute('CREATE TABLE IF NOT EXISTS team_resume_native_attempts (owner TEXT, project TEXT, team TEXT, worker INTEGER, state TEXT, result BLOB)')
        db.execute('INSERT INTO team_resume_native_attempts VALUES (?,?,?,?,?,NULL)', ('different-owner', 'different-project', 'different-team', 0, state))


def test_restarted_console_fences_all_accounts_and_projects(console, tmp_path):
    app = console['app']; store = make_store(tmp_path / 'private')
    add_attempt(store, 'intent')
    app.recovery_store = None
    app.recovery_factory = lambda create: TeamRecoveryStore(store.root, lambda *args, **kwargs: None)
    admin = login(console, 'administrator')
    # Failure happens before validation or scheduling, even for a different user/project.
    for route, body in [('/api/team/start', {}), ('/api/team/resume', {}), ('/api/team/update', {}), ('/api/agent/start', {'agent':'opencode'})]:
        status, data, _ = request(console, route, body, admin)
        assert status == 503 and '未確認' in data['error']
    assert request(console, '/api/agents', session=admin)[0] == 200
    with sqlite3.connect(store.path) as db:
        db.execute("UPDATE team_resume_native_attempts SET state='cleaned_unknown'")
    assert request(console, '/api/team/start', {}, admin)[0] == 400


def test_other_console_process_cannot_check_then_dispatch_same_store(console, tmp_path):
    store = make_store(tmp_path / 'private')
    app = console['app']; app.recovery_store = store
    assert app.ensure_dispatch_safe()
    script = """from pathlib import Path
import sys
from web.team_recovery_store import TeamRecoveryStore, RecoveryError
s=TeamRecoveryStore(Path(sys.argv[1]), lambda *a, **kw: None)
try: s.acquire_console_lease()
except RecoveryError: print('fenced')
else: print('unexpectedly acquired')
"""
    result = subprocess.run([sys.executable, '-c', script, str(store.root)], cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0 and result.stdout.strip() == 'fenced'


def test_unknown_state_and_store_failures_block_but_legacy_empty_passes(console, tmp_path):
    store = make_store(tmp_path / 'private')
    app = console['app']; app.recovery_store = store
    admin = login(console, 'administrator')
    assert request(console, '/api/team/start', {}, admin)[0] == 400  # old store without attempts table
    add_attempt(store, 'invalid-state')
    assert request(console, '/api/team/start', {}, admin)[0] == 503
    store.assert_no_uncertain_native = lambda: (_ for _ in ()).throw(OSError('fixture'))
    assert request(console, '/api/team/start', {}, admin)[0] == 503
    assert request(console, '/api/agents', session=admin)[0] == 200


def test_only_exact_owned_native_intent_can_be_exempted(tmp_path):
    store = make_store(tmp_path / 'private')
    add_attempt(store, 'intent')
    owned = ('different-owner', 'different-project', 'different-team', 0)
    store.assert_no_uncertain_native(active_native=owned)
    with pytest.raises(Exception): store.assert_no_uncertain_native(active_native=(*owned[:3], 1))
    add_attempt(store, 'intent')
    with sqlite3.connect(store.path) as db:
        db.execute("UPDATE team_resume_native_attempts SET worker=1 WHERE rowid=(SELECT MAX(rowid) FROM team_resume_native_attempts)")
    with pytest.raises(Exception): store.assert_no_uncertain_native(active_native=owned)
    with sqlite3.connect(store.path) as db:
        db.execute('DELETE FROM team_resume_native_attempts WHERE worker=1')
        db.execute('UPDATE team_resume_native_attempts SET state=NULL')
    with pytest.raises(Exception): store.assert_no_uncertain_native(active_native=owned)


def test_successor_fence_accepts_only_current_owned_attempt(console, tmp_path):
    app = console['app']; app.recovery_store = make_store(tmp_path / 'private')
    assert app.ensure_dispatch_safe()
    add_attempt(app.recovery_store, 'intent')
    class Resume:
        owner = 'different-owner'; project_key = 'different-project'; team = 'different-team'
    class Controller:
        closed = False; resume = Resume()
    controller = Controller(); app.resume_runs['fixture'] = controller
    marker = app.begin_successor_fence('fixture', controller, 0)
    with pytest.raises(Exception): app.global_fence_store.assert_no_uncertain_native()
    app.finish_successor_fence(marker)
    app.global_fence_store.assert_no_uncertain_native()
    with pytest.raises(Exception): app.begin_successor_fence('fixture', controller, 1)
    app.resume_runs.pop('fixture')


def test_inflight_resume_blocks_manual_and_team_start_before_intent(console, tmp_path):
    app = console['app']; app.recovery_store = make_store(tmp_path / 'private')
    class Pending:
        closed = False
        def snapshot(self): return {'active':True, 'cleanup_failed':False}
        def close(self): pass
    app.resume_runs['synthetic-pending'] = Pending()
    admin = login(console, 'administrator')
    try:
        assert request(console, '/api/team/start', {}, admin)[0] == 409
        assert request(console, '/api/agent/start', {'agent':'opencode'}, admin)[0] == 409
    finally: app.resume_runs.pop('synthetic-pending', None)


@pytest.mark.parametrize('route', ['/api/team/start', '/api/team/resume'])
def test_resume_finishes_with_unknown_between_first_check_and_idle_snapshot(console, tmp_path, route):
    app = console['app']; store = make_store(tmp_path / 'private'); app.recovery_store = store
    class JustFinished:
        closed = True
        calls = 0
        def snapshot(self):
            self.calls += 1
            if self.calls == 1: add_attempt(store, 'intent')
            return {'active':False, 'cleanup_failed':False}
        def close(self): pass
    app.resume_runs['finishing'] = JustFinished()
    admin = login(console, 'administrator')
    try:
        body = {} if route == '/api/team/start' else {'team_id':'fixture','request_id':'claim','workers':[],'allow_unknown_direct':False}
        status, data, _ = request(console, route, body, admin)
        assert status == 503 and '未確認' in data['error']
    finally: app.resume_runs.pop('finishing', None)


def test_missing_recovery_configuration_has_actionable_error(console):
    app = console['app']; app.recovery_store = None; app.recovery_factory = None
    admin = login(console, 'administrator')
    status, data, _ = request(console, '/api/team/start', {}, admin)
    assert status == 503 and '設定精靈' in data['error']


def test_manual_native_start_persists_marker_until_confirmed_stop(console, tmp_path, monkeypatch):
    app = console['app']; store = make_store(tmp_path / 'private'); app.recovery_store = store
    class Agent:
        def __init__(self, name, root):
            self.lock = threading.RLock(); self.closed = False; self.phase = 'ready'; self.job = object()
            self.cleanup_failed = False; self.cleanup_done = threading.Event()
        def snapshot(self): return {'phase':self.phase}
        def prompt(self, text): pass
        def close(self): self.closed = True; self.phase = 'stopped'; self.job = None; self.cleanup_done.set()
    monkeypatch.setattr(api, 'AgentSession', Agent)
    admin = login(console, 'administrator')
    assert request(console, '/api/agent/start', {'agent':'opencode'}, admin)[0] == 200
    with sqlite3.connect(store.path) as db: assert db.execute('SELECT state FROM console_native_fences').fetchone()[0] == 'intent'
    assert request(console, '/api/agent/prompt', {'agent':'opencode','text':'fixture'}, admin)[0] == 200
    assert request(console, '/api/agent/stop', {'agent':'opencode'}, admin)[0] == 200
    with sqlite3.connect(store.path) as db: assert db.execute('SELECT state FROM console_native_fences').fetchone()[0] == 'receipt'
    assert request(console, '/api/team/start', {}, admin)[0] == 400
    with sqlite3.connect(store.path) as db: assert db.execute('SELECT state FROM console_native_fences').fetchone()[0] == 'receipt'


def test_manual_cleanup_failure_and_restart_keep_marker_blocked(console, tmp_path, monkeypatch):
    app = console['app']; store = make_store(tmp_path / 'private'); app.recovery_store = store
    class Agent:
        def __init__(self, name, root):
            self.lock = threading.RLock(); self.closed = False; self.phase = 'ready'; self.job = object()
            self.cleanup_failed = False; self.cleanup_done = threading.Event()
        def snapshot(self): return {'phase':self.phase}
        def close(self): self.closed = True; self.cleanup_failed = True; self.phase = 'failed'; self.cleanup_done.set()
    monkeypatch.setattr(api, 'AgentSession', Agent)
    admin = login(console, 'administrator')
    assert request(console, '/api/agent/start', {'agent':'opencode'}, admin)[0] == 200
    assert request(console, '/api/agent/stop', {'agent':'opencode'}, admin)[0] == 200
    assert request(console, '/api/team/start', {}, admin)[0] == 503
    # Simulate lost owner memory after restart. Intent must remain even when the
    # process lease can be reacquired and another project/user is selected.
    app.recovery_console_lease.close(); app.recovery_console_lease = None; app.native_fences.clear()
    app.recovery_store = TeamRecoveryStore(store.root, lambda *args, **kwargs: None)
    assert request(console, '/api/team/start', {}, admin)[0] == 503


def test_native_team_marker_is_committed_before_constructor_and_retired_after_cleanup(console, tmp_path, monkeypatch):
    app = console['app']; store = make_store(tmp_path / 'private'); app.recovery_store = store
    class Team:
        def __init__(self, *args, **kwargs):
            with sqlite3.connect(store.path) as db: assert db.execute('SELECT state FROM console_native_fences').fetchone()[0] == 'intent'
            self.lock = threading.RLock(); self.cleanup_finished = False; self.phase = 'running'; self.instance_id = 'fixture'
        def snapshot(self): return {'phase':self.phase, 'instance_id':self.instance_id}
        def close(self): self.cleanup_finished = True; self.phase = 'stopped'
    monkeypatch.setattr(api, 'ModelTeam', Team)
    monkeypatch.setattr(api, 'executable', lambda name: 'synthetic')
    monkeypatch.setattr(api, 'base_revision', lambda *args: 'a' * 40)
    admin = login(console, 'administrator')
    direct = {'provider':'deepseek','base_url':'','privacy':'standard','model':'fixture','api_key':'fixture-key'}
    body = {'task':'fixture','workers':[direct,{'kind':'opencode','model':'fixture'}], 'workspace_ack':True, 'workspace_base':'a' * 40}
    assert request(console, '/api/team/start', body, admin)[0] == 200
    team = app.model_teams[admin['sid']]
    assert not team.cleanup_finished and app.ensure_dispatch_safe()
    team.phase = 'stopping'
    assert not app.ensure_dispatch_safe()
    team.phase = 'cleaning'
    assert not app.ensure_dispatch_safe()
    team.close()
    assert app.ensure_dispatch_safe()
    with sqlite3.connect(store.path) as db: assert db.execute('SELECT state FROM console_native_fences').fetchone()[0] == 'receipt'


def test_native_constructor_failure_keeps_intent_and_refuses_new_work(console, tmp_path, monkeypatch):
    app = console['app']; store = make_store(tmp_path / 'private'); app.recovery_store = store
    def fail(*args, **kwargs): raise RuntimeError('synthetic')
    monkeypatch.setattr(api, 'AgentSession', fail)
    admin = login(console, 'administrator')
    assert request(console, '/api/agent/start', {'agent':'opencode'}, admin)[0] == 503
    assert request(console, '/api/team/start', {}, admin)[0] == 503
    with sqlite3.connect(store.path) as db: assert db.execute('SELECT state FROM console_native_fences').fetchone()[0] == 'intent'


def test_global_marker_survives_subprocess_exit_and_blocks_other_state_dir(tmp_path):
    global_store = make_store(tmp_path / 'global')
    marker = 'a' * 32
    script = """from pathlib import Path
import os, sys
from web.team_recovery_store import TeamRecoveryStore
s=TeamRecoveryStore(Path(sys.argv[1]), lambda *a, **kw: None)
lease=s.acquire_console_lease()
s.begin_native_fence(sys.argv[2])
os._exit(0)
"""
    result = subprocess.run([sys.executable, '-c', script, str(global_store.root), marker], cwd=Path(__file__).resolve().parents[2], timeout=10)
    assert result.returncode == 0
    # A different console's local store cannot hide an unconfirmed global marker.
    other_local = make_store(tmp_path / 'other-state')
    lease = global_store.acquire_console_lease()
    try:
        other_local.assert_no_uncertain_native()
        with pytest.raises(Exception): global_store.assert_no_uncertain_native()
        global_store.finish_native_fence(marker)  # synthetic confirmation only
        global_store.assert_no_uncertain_native()
    finally: lease.close()


def test_distinct_state_dirs_share_dispatch_fence(console, tmp_path):
    first = console['app']; first.recovery_store = make_store(tmp_path / 'first')
    shared = make_store(tmp_path / 'shared')
    first.global_fence_store = shared
    second = api.Console(console['p'], console['auth'])
    second.recovery_store = make_store(tmp_path / 'second')
    second.global_fence_store = TeamRecoveryStore(shared.root, lambda *args, **kwargs: None)
    assert first.ensure_dispatch_safe()
    assert not second.ensure_dispatch_safe() and '另一主控台' in second.dispatch_fence_error
    marker = first.begin_native_fence()
    # Simulate first console's crash: both OS leases disappear, marker does not.
    first.recovery_console_lease.close(); first.recovery_console_lease = None
    first.global_fence_lease.close(); first.global_fence_lease = None
    try:
        assert not second.ensure_dispatch_safe() and '未確認' in second.dispatch_fence_error
        first.recovery_store.finish_native_fence(marker)
        first.global_fence_store.finish_native_fence(marker)
        assert second.ensure_dispatch_safe()
    finally:
        if second.recovery_console_lease: second.recovery_console_lease.close()
        if second.global_fence_lease: second.global_fence_lease.close()


def test_fence_setup_failure_before_native_constructor_retires_both_markers(console, tmp_path, monkeypatch):
    app = console['app']; app.recovery_store = make_store(tmp_path / 'local')
    assert app.ensure_dispatch_safe()
    original = app.recovery_store.begin_native_fence
    def fail_after_commit(marker):
        original(marker)
        raise OSError('synthetic setup failure')
    monkeypatch.setattr(app.recovery_store, 'begin_native_fence', fail_after_commit)
    with pytest.raises(OSError): app.begin_native_fence()
    app.global_fence_store.assert_no_uncertain_native()
    app.recovery_store.assert_no_uncertain_native()


@pytest.mark.parametrize('partial', ['global-failed', 'global-already-receipt'])
def test_confirmed_cleanup_retries_partial_marker_completion(console, tmp_path, monkeypatch, partial):
    app = console['app']; app.recovery_store = make_store(tmp_path / 'local')
    assert app.ensure_dispatch_safe()
    marker = app.begin_native_fence()
    class CleanAgent:
        lock = threading.RLock(); closed = True; job = None; cleanup_failed = False; phase = 'stopped'
        cleanup_done = threading.Event(); cleanup_done.set()
    app.native_fences[marker] = ('agent', CleanAgent())
    if partial == 'global-failed':
        original = app.global_fence_store.finish_native_fence
        monkeypatch.setattr(app.global_fence_store, 'finish_native_fence', lambda _: (_ for _ in ()).throw(OSError('fixture')))
        assert not app.ensure_dispatch_safe()
        monkeypatch.setattr(app.global_fence_store, 'finish_native_fence', original)
    else:
        app.global_fence_store.finish_native_fence(marker)
    assert app.ensure_dispatch_safe() and marker not in app.native_fences
    with pytest.raises(Exception): app.recovery_store.finish_native_fence('b' * 32)
    with sqlite3.connect(app.recovery_store.path) as db:
        db.execute("INSERT INTO console_native_fences VALUES (?, 'invalid')", ('c' * 32,))
    with pytest.raises(Exception): app.recovery_store.finish_native_fence('c' * 32)


def test_global_fence_directory_never_rewrites_existing_acl(tmp_path, monkeypatch):
    monkeypatch.setattr(console_setup, 'local_app_data', lambda: tmp_path)
    changes = []
    monkeypatch.setattr(console_setup, 'private_directory', lambda path: changes.append(path))
    monkeypatch.setattr(console_setup, 'require_private', lambda *args, **kwargs: None)
    store = console_setup.global_fence_store()
    assert store.root == tmp_path / console_setup.GLOBAL_FENCE_DIR and changes == [store.root]
    changes.clear()
    assert console_setup.global_fence_store().root == store.root
    assert changes == []
    with sqlite3.connect(store.path) as db: db.execute('DROP TABLE console_native_fences')
    with pytest.raises(Exception): console_setup.global_fence_store()
    with sqlite3.connect(store.path) as db:
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='console_native_fences'").fetchone()
    db.close()
    monkeypatch.setattr(console_setup, 'GLOBAL_FENCE_DIR', 'preexisting-empty')
    (tmp_path / 'preexisting-empty').mkdir()
    with pytest.raises(Exception): console_setup.global_fence_store()
    assert changes == []
