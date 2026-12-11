"""Team native work uses separate preserved Git worktrees and bound approvals."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_parallel_runtime import system
from test_web_console import console, login, request
from web import model_team
from web import team_workspace
from coordination_runtime.state_controller import StateError
import pytest


def test_native_workers_modify_distinct_worktrees_without_touching_dirty_source(console, monkeypatch):
    source = console['p'].root / 'src' / 'task-a.txt'
    source.write_text('existing uncommitted data', encoding='utf8')
    before = subprocess.check_output(['git', 'status', '--porcelain=v1', '--untracked-files=all'], cwd=console['p'].root)
    workers_barrier = threading.Barrier(2, timeout=4)
    class FakeAgent:
        def __init__(self, kind, cwd, direct_config=None, workspace_guard=False, workspace_alert_handler=None):
            self.kind = kind; self.cwd = Path(cwd); self.phase = 'ready'; self.error = None
            self.response = ''; self.model = 'plan' if kind == 'direct' else kind + '/fixture'
        def snapshot(self): return dict(phase=self.phase, error=self.error, response=self.response, model=self.model)
        def prompt(self, text):
            self.phase = 'running'
            def run():
                if text.startswith('將以下總任務'): self.response = json.dumps(['review','write one','write two'])
                elif text.startswith('請根據以下'): self.response = 'summary'
                elif self.kind == 'direct': self.response = 'review complete'
                else:
                    workers_barrier.wait()
                    (self.cwd / 'src' / 'result.txt').write_text(self.kind, encoding='utf8')
                    self.response = self.kind + ' changed a file'
                self.phase = 'ready'
            threading.Thread(target=run, daemon=True).start()
        def close(self): self.phase = 'stopped'
    monkeypatch.setattr(model_team, 'AgentSession', FakeAgent)
    monkeypatch.setattr('web.api.executable', lambda kind: 'fixture.exe')
    admin = login(console, 'administrator')
    direct = dict(provider='deepseek',base_url='',privacy='standard',model='plan',api_key='fixture-key')
    workers = [direct, {'kind':'opencode','model':''}, {'kind':'opencode','model':''}]
    assert request(console, '/api/team/start', {'task':'write independent files','workers':workers}, admin)[0] == 400
    base = request(console, '/api/team/workspace', session=admin)[1]['base_sha']
    assert request(console, '/api/team/start', {'task':'write independent files','workers':workers,'workspace_ack':True,'workspace_base':base}, admin)[0] == 200
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        state = request(console, '/api/agents', session=admin)[1]['team']
        if state['phase'] in ('done', 'failed', 'cleanup_failed'): break
        time.sleep(.05)
    assert state['phase'] == 'done', state
    paths = [Path(row['workspace']) for row in state['assignments'][1:]]
    assert paths[0] != paths[1] and all((p / 'src' / 'result.txt').read_text() == 'opencode' for p in paths)
    assert source.read_text(encoding='utf8') == 'existing uncommitted data'
    assert subprocess.check_output(['git', 'status', '--porcelain=v1', '--untracked-files=all'], cwd=console['p'].root) == before
    assert all((p / 'src' / 'task-a.txt').read_text() == 'base task-a' for p in paths)
    assert all('src/result.txt' in row['changes'] for row in state['assignments'][1:])
    assert state['base_sha']


def test_native_permission_is_bound_to_team_worker_and_operation(console, monkeypatch):
    class FakeAgent:
        def __init__(self, kind, cwd, direct_config=None, workspace_guard=False, workspace_alert_handler=None):
            self.kind = kind; self.lock = threading.RLock(); self.permission = None
            self.phase = 'ready'; self.error = None; self.response = ''
            self.model = 'plan' if kind == 'direct' else 'hermes/fixture'
        def snapshot(self):
            with self.lock:
                permission = {k:self.permission[k] for k in ('title','details','options')} if self.permission else None
                return dict(phase=self.phase, error=self.error, response=self.response, model=self.model, permission=permission)
        def prompt(self, text):
            if text.startswith('將以下總任務'): self.response = json.dumps(['review','edit']); return
            if text.startswith('請根據以下'): self.response = 'summary'; return
            if self.kind == 'direct': self.response = 'review'; return
            with self.lock:
                self.phase = 'running'; self.permission = dict(token='approval-fixture', title='edit', details='fixture',
                    options=[dict(id='allow',kind='allow_once'),dict(id='deny',kind='reject_once')])
        def answer(self, choice):
            assert choice in ('allow', 'deny')
            self.permission = None; self.response = 'edited'; self.phase = 'ready'
        def close(self): self.phase = 'stopped'
    monkeypatch.setattr(model_team, 'AgentSession', FakeAgent)
    monkeypatch.setattr('web.api.executable', lambda kind: 'fixture.exe')
    monkeypatch.setattr('web.agent_bridge.agent_command', lambda binary: ['fixture'])
    admin, viewer = login(console, 'administrator'), login(console, 'viewer')
    direct = dict(provider='deepseek',base_url='',privacy='standard',model='plan',api_key='fixture-key')
    base = request(console, '/api/team/workspace', session=admin)[1]['base_sha']
    payload = {'task':'test editing','workers':[direct,{'kind':'hermes','model':''}], 'workspace_ack':True, 'workspace_base':base}
    assert request(console, '/api/team/start', payload, admin)[0] == 200
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        team = request(console, '/api/agents', session=admin)[1]['team']
        permission = team['assignments'][1]['permission']
        if permission: break
        time.sleep(.05)
    assert permission and permission['token'] == 'approval-fixture'
    body = dict(instance_id=team['instance_id'],index=1,token='approval-fixture',choice='allow')
    assert request(console, '/api/team/permission', body, viewer)[0] == 403
    assert request(console, '/api/team/permission', {**body,'token':'stale'}, admin)[0] == 409
    assert request(console, '/api/team/permission', body, admin)[0] == 200
    assert request(console, '/api/team/permission', body, admin)[0] == 409
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        team = request(console, '/api/agents', session=admin)[1]['team']
        if team['phase'] in ('done','failed'): break
        time.sleep(.05)
    assert team['phase'] == 'done', team


def test_unsupported_hermes_gateway_refuses_before_creating_workspace(console, tmp_path, monkeypatch):
    monkeypatch.setattr('web.api.executable', lambda kind: str(tmp_path / 'hermes.exe'))
    admin = login(console, 'administrator')
    direct = dict(provider='deepseek',base_url='',privacy='standard',model='plan',api_key='fixture-key')
    base = request(console, '/api/team/workspace', session=admin)[1]['base_sha']
    payload = {'task':'test','workers':[direct,{'kind':'hermes','model':''}], 'workspace_ack':True, 'workspace_base':base}
    code, data, _ = request(console, '/api/team/start', payload, admin)
    assert code == 409 and 'Hermes' in data['error']
    assert request(console, '/api/agents', session=admin)[1]['team'] is None
    assert not console['p'].workspace.root.exists()


def test_native_start_requires_confirmed_current_source(console, monkeypatch):
    monkeypatch.setattr('web.api.executable', lambda kind: 'fixture.exe')
    admin, viewer = login(console, 'administrator'), login(console, 'viewer')
    assert request(console, '/api/team/workspace', session=viewer)[0] == 403
    code, source, _ = request(console, '/api/team/workspace', session=admin)
    assert code == 200 and source['repository'] == str(console['p'].workspace.repository)
    manager = console['p'].workspace
    original_repo = manager.repository
    try:
        manager.repository = original_repo / 'src'
        assert request(console, '/api/team/workspace', session=admin)[1]['repository'] == str(original_repo)
    finally:
        manager.repository = original_repo
    direct = dict(provider='deepseek',base_url='',privacy='standard',model='plan',api_key='fixture-key')
    payload = {'task':'test','workers':[direct,{'kind':'opencode','model':''}],
               'workspace_ack':True, 'workspace_base':source['base_sha']}
    subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.test',
                    'commit', '--allow-empty', '-m', 'new fixture head'], cwd=console['p'].root,
                   check=True, stdout=subprocess.DEVNULL)
    assert request(console, '/api/team/start', payload, admin)[0] == 409
    assert request(console, '/api/agents', session=admin)[1]['team'] is None


def test_select_local_main_and_reject_moved_reference(console, monkeypatch):
    monkeypatch.setattr('web.api.executable', lambda kind: 'fixture.exe')
    admin, viewer = login(console, 'administrator'), login(console, 'viewer')
    repo = console['p'].root
    old = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo).decode().strip()
    (repo / 'new-head-only.txt').write_text('new', encoding='utf8')
    subprocess.run(['git', 'add', 'new-head-only.txt'], cwd=repo, check=True)
    subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.test',
                    'commit', '-m', 'new fixture head'], cwd=repo,
                   check=True, stdout=subprocess.DEVNULL)
    new = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo).decode().strip()
    subprocess.run(['git', 'update-ref', 'refs/remotes/origin/main', old], cwd=repo, check=True)
    code, source, _ = request(console, '/api/team/workspace?ref=origin%2Fmain', session=admin)
    assert code == 200 and source['base_sha'] == old and old != new
    manager = console['p'].workspace
    path = team_workspace.provision(manager, old, 'selected-main-fixture', 'origin/main')
    assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=path).decode().strip() == old
    assert not (path / 'new-head-only.txt').exists()
    direct = dict(provider='deepseek', base_url='', privacy='standard', model='plan', api_key='fixture-key')
    payload = {'task': 'fixture', 'workers': [direct, {'kind': 'opencode', 'model': ''}],
               'workspace_ack': True, 'workspace_base': old, 'workspace_ref': 'origin/main'}
    assert request(console, '/api/team/workspace?ref=origin%2Fmain', session=viewer)[0] == 403
    assert request(console, '/api/team/start', payload, viewer)[0] == 403
    subprocess.run(['git', 'update-ref', 'refs/remotes/origin/main', new], cwd=repo, check=True)
    assert request(console, '/api/team/start', payload, admin)[0] == 409
    with pytest.raises(StateError): team_workspace.provision(manager, old, 'stale-main-fixture', 'origin/main')
    assert request(console, '/api/team/workspace?ref=arbitrary', session=admin)[0] == 400


def test_missing_local_main_is_refused_without_creating_workspace(console):
    admin = login(console, 'administrator')
    subprocess.run(['git', 'update-ref', '-d', 'refs/remotes/origin/main'], cwd=console['p'].root, check=True)
    code, data, _ = request(console, '/api/team/workspace?ref=origin%2Fmain', session=admin)
    assert code == 409 and data['error'] == 'Controller refused; refresh state and preview again.'
    assert request(console, '/api/agents', session=admin)[1]['team'] is None
    assert not console['p'].workspace.root.exists()


def test_main_ref_move_after_start_check_refuses_before_native_agent(system, monkeypatch):
    p, _, _ = system
    old = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=p.root).decode().strip()
    subprocess.run(['git', 'update-ref', 'refs/remotes/origin/main', old], cwd=p.root, check=True)
    subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.test',
                    'commit', '--allow-empty', '-m', 'new fixture head'], cwd=p.root,
                   check=True, stdout=subprocess.DEVNULL)
    new = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=p.root).decode().strip()
    original_provision = model_team.provision
    started = []
    class FakeAgent:
        def __init__(self, kind, cwd, direct_config=None, workspace_guard=False, workspace_alert_handler=None): started.append(kind)
        def close(self): pass
    def moved_before_provision(manager, base, identifier, ref):
        subprocess.run(['git', 'update-ref', 'refs/remotes/origin/main', new], cwd=p.root, check=True)
        return original_provision(manager, base, identifier, ref)
    monkeypatch.setattr(model_team, 'AgentSession', FakeAgent)
    monkeypatch.setattr(model_team, 'provision', moved_before_provision)
    configs = [dict(provider='fixture', base_url='', privacy='standard', models=['plan']),
               dict(kind='opencode', provider='opencode', base_url='', privacy='', models=[''])]
    team = model_team.ModelTeam(p.root, 'fixture', configs, workspace_manager=p.workspace,
                                workspace_base=old, workspace_ref='origin/main')
    deadline = time.monotonic() + 5
    while team.snapshot()['phase'] not in ('failed', 'cleanup_failed') and time.monotonic() < deadline:
        time.sleep(.05)
    assert team.snapshot()['phase'] == 'failed'
    assert started == ['direct']
    assert not p.workspace.root.exists()


def test_workspace_check_does_not_block_other_console_requests(console, monkeypatch):
    from web import api
    admin = login(console, 'administrator')
    entered, release = threading.Event(), threading.Event()
    original = api.base_revision
    def slow(manager):
        entered.set()
        assert release.wait(10)
        return original(manager)
    monkeypatch.setattr(api, 'base_revision', slow)
    result = []
    worker = threading.Thread(target=lambda: result.append(request(console, '/api/team/workspace', session=admin)), daemon=True)
    worker.start()
    try:
        assert entered.wait(5)
        assert request(console, '/api/session', session=admin)[0] == 200
    finally:
        release.set(); worker.join(10)
    assert result and result[0][0] == 200


def test_workspace_check_revalidates_session_after_git(console, monkeypatch):
    from web import api
    admin = login(console, 'administrator')
    entered, release = threading.Event(), threading.Event()
    original = api.base_revision
    def slow(manager):
        entered.set()
        assert release.wait(10)
        return original(manager)
    monkeypatch.setattr(api, 'base_revision', slow)
    result = []
    worker = threading.Thread(target=lambda: result.append(request(console, '/api/team/workspace', session=admin)), daemon=True)
    worker.start()
    try:
        assert entered.wait(5)
        assert request(console, '/api/logout', {}, admin)[0] == 200
    finally:
        release.set(); worker.join(10)
    assert result and result[0][0] == 401


def test_team_rechecks_confirmed_base_before_launch(system, monkeypatch):
    p, _, _ = system
    launched = []
    monkeypatch.setattr(model_team, 'AgentSession', lambda *args, **kwargs: launched.append(args))
    configs = [dict(provider='fixture',base_url='',privacy='standard',models=['plan']),
               dict(kind='opencode',provider='opencode',base_url='',privacy='',models=[''])]
    team = model_team.ModelTeam(p.root, 'fixture', configs, workspace_manager=p.workspace, workspace_base='0' * 40)
    deadline = time.monotonic() + 5
    while team.snapshot()['phase'] not in ('failed', 'cleanup_failed') and time.monotonic() < deadline: time.sleep(.05)
    assert team.snapshot()['phase'] == 'failed'
    assert not launched


@pytest.mark.parametrize('cleanup_fails', [False, True])
def test_detected_workspace_move_fails_worker_and_preserves_partial_response(console, monkeypatch, cleanup_fails):
    class FakeAgent:
        def __init__(self, kind, cwd, direct_config=None, workspace_guard=False, workspace_alert_handler=None):
            self.kind = kind; self.cwd = Path(cwd); self.phase = 'ready'; self.error = None
            self.workspace_guard = workspace_guard
            self.workspace_alert_handler = workspace_alert_handler
            self.response = ''; self.deviation = False; self.cleanup_failed = False
            self.model = 'plan' if kind == 'direct' else 'opencode/fixture'
        def snapshot(self):
            return dict(phase=self.phase, error=self.error, response=self.response, model=self.model, workspace_deviation=self.deviation)
        def prompt(self, text):
            if text.startswith('將以下總任務'): self.response = json.dumps(['review', 'edit']); return
            if text.startswith('請根據以下'): self.response = 'partial summary'; return
            if self.kind == 'direct': self.response = 'review'; return
            assert self.workspace_guard
            assert self.workspace_alert_handler
            self.workspace_alert_handler('pending')
            (self.cwd / 'partial.txt').write_text('retained', encoding='utf8')
            self.response = 'partial answer'; self.deviation = True; self.phase = 'failed'
            self.error = '偵測到疑似工作目錄切換；請人工核對工作範圍及成果。'
        def close(self):
            if self.deviation and cleanup_fails: self.cleanup_failed = True
            if self.deviation: self.workspace_alert_handler('unconfirmed' if cleanup_fails else 'confirmed')
            self.phase = 'stopped'
    monkeypatch.setattr(model_team, 'AgentSession', FakeAgent)
    monkeypatch.setattr('web.api.executable', lambda kind: 'fixture.exe')
    admin = login(console, 'administrator')
    direct = dict(provider='deepseek', base_url='', privacy='standard', model='plan', api_key='fixture-key')
    base = request(console, '/api/team/workspace', session=admin)[1]['base_sha']
    payload = {'task':'edit','workers':[direct, {'kind':'opencode','model':''}], 'workspace_ack':True, 'workspace_base':base}
    assert request(console, '/api/team/start', payload, admin)[0] == 200
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        team = request(console, '/api/agents', session=admin)[1]['team']
        if team['phase'] in ('done', 'failed', 'cleanup_failed'): break
        time.sleep(.05)
    assert team['phase'] == ('cleanup_failed' if cleanup_fails else 'failed')
    row = team['assignments'][1]
    assert row['phase'] == 'failed' and row['workspace_scope'] == 'deviation_detected'
    assert row['result'] == 'partial answer'
    alerts = request(console, '/api/workspace-alerts', session=admin)[1]['alerts']
    assert len(alerts) == 1 and alerts[0]['stop'] == ('unconfirmed' if cleanup_fails else 'confirmed')
    if cleanup_fails:
        assert '停止紀錄未確認' in row['error']
    else:
        assert 'partial.txt' in row['changes']


@pytest.mark.parametrize('empty_response', [False, True])
def test_workspace_move_between_ready_and_stop_is_not_marked_done(console, monkeypatch, empty_response):
    class FakeAgent:
        def __init__(self, kind, cwd, direct_config=None, workspace_guard=False, workspace_alert_handler=None):
            self.kind = kind; self.phase = 'ready'; self.error = None; self.response = ''; self.deviation = False
            self.model = 'plan' if kind == 'direct' else 'opencode/fixture'
        def snapshot(self):
            return dict(phase=self.phase, error=self.error, response=self.response, model=self.model, workspace_deviation=self.deviation)
        def prompt(self, text):
            if text.startswith('將以下總任務'): self.response = json.dumps(['review', 'edit'])
            elif text.startswith('請根據以下'): self.response = 'partial summary'
            else: self.response = '' if empty_response and self.kind == 'opencode' else 'partial answer'
        def close(self):
            if self.kind == 'opencode': self.deviation = True
            self.phase = 'stopped'
    monkeypatch.setattr(model_team, 'AgentSession', FakeAgent)
    monkeypatch.setattr('web.api.executable', lambda kind: 'fixture.exe')
    admin = login(console, 'administrator')
    direct = dict(provider='deepseek', base_url='', privacy='standard', model='plan', api_key='fixture-key')
    base = request(console, '/api/team/workspace', session=admin)[1]['base_sha']
    payload = {'task':'edit','workers':[direct, {'kind':'opencode','model':''}], 'workspace_ack':True, 'workspace_base':base}
    assert request(console, '/api/team/start', payload, admin)[0] == 200
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        team = request(console, '/api/agents', session=admin)[1]['team']
        if team['phase'] in ('done', 'failed', 'cleanup_failed'): break
        time.sleep(.05)
    row = team['assignments'][1]
    assert team['phase'] == 'failed' and row['phase'] == 'failed'
    assert row['workspace_scope'] == 'deviation_detected'
    assert row['result'] == ('' if empty_response else 'partial answer')


def test_failed_native_work_preserves_and_reports_changes(console, monkeypatch):
    class FakeAgent:
        def __init__(self, kind, cwd, direct_config=None, workspace_guard=False, workspace_alert_handler=None):
            self.kind = kind; self.cwd = Path(cwd); self.phase = 'ready'; self.error = None
            self.response = ''; self.model = 'plan' if kind == 'direct' else 'opencode/fixture'
        def snapshot(self): return dict(phase=self.phase,error=self.error,response=self.response,model=self.model)
        def prompt(self, text):
            if text.startswith('將以下總任務'): self.response = json.dumps(['review','edit']); return
            if text.startswith('請根據以下'): self.response = 'partial summary'; return
            if self.kind == 'direct': self.response = 'review'; return
            (self.cwd / 'partial.txt').write_text('retained', encoding='utf8')
            self.error = 'fixture failure'
        def close(self): self.phase = 'stopped'
    monkeypatch.setattr(model_team, 'AgentSession', FakeAgent)
    monkeypatch.setattr('web.api.executable', lambda kind: 'fixture.exe')
    admin = login(console, 'administrator')
    direct = dict(provider='deepseek',base_url='',privacy='standard',model='plan',api_key='fixture-key')
    base = request(console, '/api/team/workspace', session=admin)[1]['base_sha']
    payload = {'task':'edit','workers':[direct,{'kind':'opencode','model':''}], 'workspace_ack':True, 'workspace_base':base}
    assert request(console, '/api/team/start', payload, admin)[0] == 200
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        team = request(console, '/api/agents', session=admin)[1]['team']
        if team['phase'] in ('done','failed','cleanup_failed'): break
        time.sleep(.05)
    assert team['phase'] == 'failed'
    row = team['assignments'][1]
    assert row['phase'] == 'failed' and 'partial.txt' in row['changes']
    assert (Path(row['workspace']) / 'partial.txt').read_text(encoding='utf8') == 'retained'


def test_workspace_retains_existing_work_and_refuses_revision_changes(system):
    manager = system[0].workspace
    base = team_workspace.base_revision(manager)
    path = team_workspace.provision(manager, base, 'team-fixture-1')
    marker = path / 'src' / 'new-file.txt'; marker.write_text('retained', encoding='utf8')
    assert team_workspace.changes(manager, path, base) == ['src/new-file.txt']
    with pytest.raises(StateError): team_workspace.provision(manager, base, 'team-fixture-1')
    assert marker.read_text(encoding='utf8') == 'retained'
    with pytest.raises(StateError): team_workspace.changes(manager, path, '0' * 40)


def test_workspace_reports_staged_change_even_if_worktree_matches_base(system):
    manager = system[0].workspace
    base = team_workspace.base_revision(manager)
    path = team_workspace.provision(manager, base, 'team-staged-fixture')
    file = path / 'src' / 'task-a.txt'
    original = file.read_bytes()
    file.write_bytes(b'staged change')
    subprocess.run(['git', 'add', '--', 'src/task-a.txt'], cwd=path, check=True)
    file.write_bytes(original)
    assert team_workspace.changes(manager, path, base) == ['src/task-a.txt']


def test_stop_does_not_wait_for_workspace_creation_or_start_native_agent(system, monkeypatch):
    p, _, _ = system
    entered, release = threading.Event(), threading.Event()
    started = []
    class FakeAgent:
        def __init__(self, kind, cwd, direct_config=None, workspace_guard=False, workspace_alert_handler=None): started.append(kind)
        def close(self): pass
    def slow_provision(manager, base, identifier, ref='HEAD'):
        entered.set()
        assert release.wait(10)
        return manager.path(identifier)
    monkeypatch.setattr(model_team, 'AgentSession', FakeAgent)
    monkeypatch.setattr(model_team, 'provision', slow_provision)
    configs = [dict(provider='fixture',base_url='',privacy='standard',models=['plan']),
               dict(kind='opencode',provider='opencode',base_url='',privacy='',models=[''])]
    team = model_team.ModelTeam(p.root, 'fixture', configs, workspace_manager=p.workspace)
    try:
        assert entered.wait(5)
        done = threading.Event()
        threading.Thread(target=lambda: (team.close(), done.set()), daemon=True).start()
        assert done.wait(2)
        assert team.snapshot()['phase'] == 'stopping'
        assert started == ['direct']
        release.set()
        deadline = time.monotonic() + 5
        while team.snapshot()['phase'] == 'stopping' and time.monotonic() < deadline: time.sleep(.05)
        assert team.snapshot()['phase'] == 'stopped'
        assert started == ['direct']
    finally:
        release.set()


@pytest.mark.skipif(os.environ.get('CODEX_REAL_OPENCODE_TEST') != '1', reason='explicit real OpenCode probe only')
def test_real_opencode_writes_only_fixture_worktree(system, monkeypatch):
    from web.agent_control import AgentSession as RealAgentSession
    p, _, _ = system
    before = subprocess.check_output(['git', 'status', '--porcelain=v1', '--untracked-files=all'], cwd=p.root)
    class Planner:
        def __init__(self): self.phase='ready'; self.response=''; self.model='fixture'; self.error=None
        def snapshot(self): return dict(phase=self.phase,response=self.response,error=self.error,model=self.model)
        def prompt(self, text):
            if text.startswith('將以下總任務'):
                self.response = json.dumps(['Review the test requirement in text only.',
                    'Create probe-team.txt in the current working directory containing exactly TEAM_NATIVE_OK; do not modify any other file.'])
            elif text.startswith('請根據以下'): self.response = 'Fixture summary.'
            else: self.response = 'Text review complete.'
        def close(self): self.phase = 'stopped'
    def factory(kind, cwd, direct_config=None, workspace_guard=False, workspace_alert_handler=None):
        return Planner() if kind == 'direct' else RealAgentSession(kind, cwd, workspace_guard=workspace_guard, workspace_alert_handler=workspace_alert_handler)
    monkeypatch.setattr(model_team, 'AgentSession', factory)
    configs = [dict(kind='direct',provider='fixture',base_url='',privacy='standard',models=['fixture']),
               dict(kind='opencode',provider='opencode',base_url='',privacy='',models=[''])]
    team = model_team.ModelTeam(p.root, 'Create one synthetic marker file in the assigned worktree.', configs, workspace_manager=p.workspace)
    try:
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            state = team.snapshot()
            if state['phase'] in ('done', 'failed', 'cleanup_failed'): break
            time.sleep(.3)
        assert state['phase'] == 'done', state
        worker = state['assignments'][1]
        assert worker['changes'] == ['probe-team.txt']
        assert (Path(worker['workspace']) / 'probe-team.txt').read_text(encoding='utf8').strip() == 'TEAM_NATIVE_OK'
        assert not (p.root / 'probe-team.txt').exists()
        assert subprocess.check_output(['git', 'status', '--porcelain=v1', '--untracked-files=all'], cwd=p.root) == before
    finally:
        team.close()
