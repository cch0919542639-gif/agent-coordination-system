"""Durable model-team intent and history integration with synthetic agents."""
import json
import os
from pathlib import Path
import sys
import time
import threading
import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_parallel_runtime import system
from test_web_console import console, login, request
from web import model_team
from web.team_recovery_store import TeamRecoveryStore


@pytest.mark.skipif(os.name != 'nt', reason='Windows DPAPI')
def test_intent_is_durable_before_spawn_and_prompt_and_history_is_scoped(console, tmp_path, monkeypatch):
    recovery = tmp_path / 'recovery'; recovery.mkdir()
    store = TeamRecoveryStore(recovery, lambda *args, **kwargs: None)
    console['app'].recovery_store = store
    project = console['app'].recovery_project
    checks = []
    class FakeAgent:
        def __init__(self, agent, root, direct_config):
            run = store.list_ids('administrator', project)[0]
            record = store.load('administrator', project, run)
            checks.append(('spawn', record['operations'][-1]['kind'], record['operations'][-1]['status']))
            self.phase = 'ready'; self.error = None; self.response = ''
        def snapshot(self): return dict(phase=self.phase, error=self.error, response=self.response)
        def prompt(self, text):
            run = store.list_ids('administrator', project)[0]
            record = store.load('administrator', project, run)
            checks.append(('prompt', record['operations'][-1]['kind'], record['operations'][-1]['status']))
            self.response = '["one", "two"]' if text.startswith('將以下總任務') else 'synthetic result'
        def close(self): self.phase = 'stopped'
    monkeypatch.setattr(model_team, 'AgentSession', FakeAgent)
    admin, viewer = login(console, 'administrator'), login(console, 'viewer')
    worker = dict(provider='deepseek',base_url='',privacy='standard',model='one',api_key='synthetic-key')
    status, initial, _ = request(console, '/api/team/start', {'task':'synthetic task', 'workers':[worker,worker]}, admin)
    assert status == 200
    end = time.monotonic() + 10
    while time.monotonic() < end:
        team = request(console, '/api/agents', session=admin)[1]['team']
        if team['phase'] in ('done','failed','cleanup_failed'): break
        time.sleep(.05)
    assert team['phase'] == 'done', team
    assert checks and all(expected == actual and state == 'unknown' for expected, actual, state in checks)
    assert request(console, '/api/team/history', session=viewer)[0] == 403
    status, listing, _ = request(console, '/api/team/history', session=admin)
    assert status == 200 and listing['teams'] == [initial['instance_id']]
    status, record, _ = request(console, '/api/team/history?team_id=' + initial['instance_id'], session=admin)
    assert status == 200 and record['workers'][0]['result'] == 'synthetic result'
    assert 'synthetic-key' not in json.dumps(record)
    assert b'synthetic-key' not in store.path.read_bytes()


def test_store_failure_before_spawn_prevents_external_work(tmp_path, monkeypatch):
    calls = []
    class Store:
        def __init__(self): self.count = 0
        def acquire_lease(self, *args):
            class Lease:
                def close(self): pass
            return Lease()
        def save(self, *args, **kwargs):
            self.count += 1
            if self.count > 1: raise OSError('synthetic failure')
    class FakeAgent:
        def __init__(self, *args, **kwargs): calls.append('spawn')
    monkeypatch.setattr(model_team, 'AgentSession', FakeAgent)
    config = dict(provider='deepseek',base_url='',privacy='standard',models=['one'],key='synthetic-key')
    team = model_team.ModelTeam(tmp_path, 'fixture', [config,config], recovery_store=Store(), recovery_user='alice', recovery_project='project')
    end = time.monotonic() + 5
    while time.monotonic() < end and not team.cleanup_finished: time.sleep(.05)
    assert not calls and team.cancelled.is_set()


@pytest.mark.parametrize('kind', ['prompt', 'permission', 'cancel', 'cleanup'])
def test_failed_intent_never_performs_side_effect_except_required_cleanup(tmp_path, kind):
    calls = []
    class Store:
        def save(self, user, project, record, expected_revision=None):
            if record['operations'] and record['operations'][-1]['kind'] == kind:
                raise OSError('synthetic failure')
    class Agent:
        def __init__(self): self.lock = threading.RLock(); self.permission = {'token':'synthetic-token'}
        def prompt(self, text): calls.append('prompt')
        def answer(self, choice): calls.append('permission')
        def request_cancel(self): calls.append('cancel'); return 1
        def close(self): calls.append('cleanup')
    config = dict(kind='opencode', provider='opencode', base_url='', privacy='', model='', workspace='', changes=[],
                  activity=[], permission=None, task='task', phase='running', result='', error=None)
    team = model_team.ModelTeam.__new__(model_team.ModelTeam)
    team.lock = threading.RLock(); team.cancelled = threading.Event(); team.phase = 'running'; team.outcome = None
    team.cleanup_lock = threading.Lock(); team.cleaned_agents = set()
    team.instance_id = 'fixture'; team.task = 'task'; team.summary = ''; team.base_sha = None
    team.updates = []; team.native_updates = {}; team.assignments = [config]; team.agents = [Agent()]
    team.recovery_store = Store(); team.recovery_user = 'alice'; team.recovery_project = 'project'; team.recovery_revision = 0
    team.operations = []; team.open_operations = {}
    if kind == 'prompt':
        with pytest.raises(OSError): team.send(team.agents[0], 'task')
    elif kind == 'permission':
        with pytest.raises(OSError): team.answer(0, 'synthetic-token', 'allow')
    elif kind == 'cancel':
        team.update('update-1', 'new task', 0)
    else:
        with pytest.raises(ValueError): team.stop_worker(team.agents[0])
    assert calls == (['cleanup'] if kind == 'cleanup' else [])
    assert team.cancelled.is_set()


def test_recovery_operation_limit_reserves_cleanup_space(tmp_path):
    class Store:
        def save(self, *args, **kwargs): pass
    class Agent:
        def __init__(self): self.calls = []
        def prompt(self, text): self.calls.append('prompt')
        def close(self): self.calls.append('close')
    team = model_team.ModelTeam.__new__(model_team.ModelTeam)
    team.lock = threading.RLock(); team.cancelled = threading.Event(); team.phase = 'running'; team.outcome = None
    team.cleanup_lock = threading.Lock(); team.cleaned_agents = set()
    team.instance_id = 'fixture'; team.task = 'task'; team.summary = ''; team.base_sha = None; team.updates = []
    team.assignments = [dict(kind='direct',provider='deepseek',base_url='',privacy='standard',model='one',workspace='',task='task',phase='done',result='',error=None)]
    team.agents = [Agent()]; team.recovery_store = Store(); team.recovery_user = 'alice'; team.recovery_project = 'project'; team.recovery_revision = 0
    team.operations = [dict(worker=0,kind='prompt',status='receipt',result='') for _ in range(104)]; team.open_operations = {}
    with pytest.raises(ValueError): team.send(team.agents[0], 'task')
    team.stop_worker(team.agents[0])
    assert team.agents[0].calls == ['close'] and len(team.operations) == 105
    assert team.operations[-1]['kind'] == 'cleanup' and team.operations[-1]['status'] == 'receipt'


def test_update_and_permission_store_errors_return_safe_503(console):
    class Team:
        instance_id = 'test-team'
        def snapshot(self): return {'phase':'running', 'error':None}
        def update(self, *args): raise OSError('private-secret')
        def answer(self, *args): raise OSError('private-secret')
        def close(self): pass
    admin = login(console, 'administrator'); console['app'].model_teams[admin['sid']] = Team()
    for path, body in [('/api/team/update', {'instance_id':'test-team','update_id':'u1','text':'task'}),
                       ('/api/team/permission', {'instance_id':'test-team','index':0,'token':'fixture','choice':'deny'})]:
        status, result, _ = request(console, path, body, admin)
        assert status == 503 and 'private-secret' not in json.dumps(result)


def test_history_missing_store_is_empty_but_factory_error_is_unavailable(console):
    admin = login(console, 'administrator')
    calls = []
    console['app'].recovery_factory = lambda create: calls.append(create)
    status, result, _ = request(console, '/api/team/history', session=admin)
    assert status == 200 and result == {'teams': [], 'truncated': False} and calls == [False]
    assert request(console, '/api/team/history?team_id=missing', session=admin)[0] == 404
    def fail(create): raise OSError('private-secret')
    console['app'].recovery_factory = fail
    status, result, _ = request(console, '/api/team/history', session=admin)
    assert status == 503 and 'private-secret' not in json.dumps(result)


@pytest.mark.parametrize('blocked', ['provision', 'select'])
def test_native_provision_and_model_selection_require_durable_intent(tmp_path, monkeypatch, blocked):
    calls = []
    class Store:
        def acquire_lease(self, *args):
            class Lease:
                def close(self): pass
            return Lease()
        def save(self, user, project, record, expected_revision=None):
            if record['operations'] and record['operations'][-1]['kind'] == blocked: raise OSError('failure')
    class Manager:
        def path(self, identifier): return tmp_path / identifier
    class Agent:
        def __init__(self, *args, **kwargs): self.phase = 'ready'; self.error = None; self.response = ''
        def snapshot(self): return dict(phase=self.phase, error=self.error, response=self.response, model='old')
        def select(self, value): calls.append('select')
        def close(self): self.phase = 'stopped'
    monkeypatch.setattr(model_team, 'AgentSession', Agent)
    monkeypatch.setattr(model_team, 'validate_base', lambda *args: None)
    monkeypatch.setattr(model_team, 'provision', lambda *args: calls.append('provision') or tmp_path)
    config = dict(kind='opencode', provider='opencode', base_url='', privacy='', models=['new'])
    team = model_team.ModelTeam(tmp_path, 'fixture', [config], workspace_manager=Manager(), workspace_base='a'*40,
                               recovery_store=Store(), recovery_user='alice', recovery_project='project')
    end = time.monotonic() + 5
    while time.monotonic() < end and not team.cleanup_finished: time.sleep(.05)
    assert blocked not in calls and team.cancelled.is_set()


@pytest.mark.skipif(os.name != 'nt', reason='Windows DPAPI')
def test_partial_worker_response_is_checkpointed_before_finish(console, tmp_path, monkeypatch):
    recovery = tmp_path / 'recovery'; recovery.mkdir()
    store = TeamRecoveryStore(recovery, lambda *args, **kwargs: None); console['app'].recovery_store = store
    started, release = threading.Event(), threading.Event()
    class Agent:
        def __init__(self, *args, **kwargs): self.phase='ready'; self.error=None; self.response=''
        def snapshot(self): return dict(phase=self.phase, error=self.error, response=self.response)
        def prompt(self, text):
            if text.startswith('將以下總任務'): self.response='["one", "two"]'
            else: self.phase='running'; self.response='partial fixture'; started.set()
        def close(self): self.phase='stopped'; release.set()
    monkeypatch.setattr(model_team, 'AgentSession', Agent)
    admin = login(console, 'administrator')
    worker = dict(provider='deepseek',base_url='',privacy='standard',model='one',api_key='synthetic-key')
    _, initial, _ = request(console, '/api/team/start', {'task':'fixture', 'workers':[worker,worker]}, admin)
    assert started.wait(5)
    end = time.monotonic() + 5
    while time.monotonic() < end:
        saved = store.load('administrator', console['app'].recovery_project, initial['instance_id'])
        if any(row['result'] == 'partial fixture' for row in saved['workers']): break
        time.sleep(.05)
    assert any(row['result'] == 'partial fixture' and row['phase'] == 'unknown' for row in saved['workers'])
    request(console, '/api/team/stop', {'instance_id':initial['instance_id']}, admin)


def test_repeated_concurrent_stop_during_provision_records_cleanup_once(system, monkeypatch):
    import copy
    p, _, _ = system
    entered, release = threading.Event(), threading.Event()
    closed = []; saved = []
    class Store:
        def acquire_lease(self, *args):
            class Lease:
                def close(self): pass
            return Lease()
        def save(self, user, project, record, expected_revision=None):
            assert expected_revision == (len(saved) or None)
            saved.append(copy.deepcopy(record))
    class Agent:
        def __init__(self, kind, cwd, direct_config=None, workspace_guard=False, workspace_alert_handler=None): self.kind = kind
        def close(self): closed.append(self.kind)
    def slow_provision(manager, base, identifier, ref='HEAD'):
        entered.set(); assert release.wait(10)
        return manager.path(identifier)
    monkeypatch.setattr(model_team, 'AgentSession', Agent)
    monkeypatch.setattr(model_team, 'provision', slow_provision)
    configs = [dict(provider='deepseek',base_url='',privacy='standard',models=['plan'],key='synthetic-key'),
               dict(kind='opencode',provider='opencode',base_url='',privacy='',models=[''])]
    team = model_team.ModelTeam(p.root, 'fixture', configs, workspace_manager=p.workspace,
                               recovery_store=Store(), recovery_user='alice', recovery_project='project')
    try:
        assert entered.wait(5)
        threads = [threading.Thread(target=team.close) for _ in range(20)]
        for thread in threads: thread.start()
        for thread in threads: thread.join(5); assert not thread.is_alive()
        assert team.snapshot()['phase'] == 'stopping' and closed == ['direct']
        assert sum(op['kind'] == 'cleanup' for op in team.operations) == 1
        release.set()
        end = time.monotonic() + 5
        while time.monotonic() < end and team.snapshot()['phase'] == 'stopping': time.sleep(.05)
        assert team.snapshot()['phase'] == 'stopped'
        assert closed == ['direct'] and sum(op['kind'] == 'cleanup' for op in team.operations) == 1
        assert saved[-1]['phase'] == 'stopped'
        assert any(op['kind'] == 'provision' and op['status'] == 'receipt' for op in saved[-1]['operations'])
    finally:
        release.set()
