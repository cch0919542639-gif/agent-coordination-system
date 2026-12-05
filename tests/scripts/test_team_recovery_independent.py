"""Independent synthetic write-ahead ordering checks for team recovery."""
import copy
import os
from pathlib import Path
import sys
import time
import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_parallel_runtime import system
from test_web_console import console, login, request
from test_team_recovery_store import sample
from web.team_recovery_store import TeamRecoveryStore, RecoveryError
from web import model_team


class MemoryStore:
    def __init__(self, fail_prompt=False): self.records = []; self.fail_prompt = fail_prompt
    def acquire_lease(self, *args):
        class Lease:
            def close(self): pass
        return Lease()
    def save(self, user, project, record, expected_revision=None):
        assert (expected_revision or 0) == len(self.records)
        if self.fail_prompt and any(op['kind'] == 'prompt' and op['status'] == 'intent' for op in record['operations']):
            self.fail_prompt = False
            raise ValueError('synthetic failure')
        self.records.append(copy.deepcopy(record))


def wait_terminal(team):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        state = team.snapshot()
        if state['phase'] in ('done','failed','stopped','cleanup_failed'): return state
        time.sleep(.02)
    raise AssertionError(state)


def test_prompt_is_not_dispatched_if_intent_cannot_be_saved(monkeypatch, tmp_path):
    prompts = []
    class Agent:
        def __init__(self, kind, root, direct_config): self.phase = 'ready'; self.error = None
        def snapshot(self): return dict(phase=self.phase, error=self.error, response='', model='one')
        def prompt(self, text): prompts.append(text)
        def close(self): self.phase = 'stopped'
    monkeypatch.setattr(model_team, 'AgentSession', Agent)
    store = MemoryStore(fail_prompt=True)
    config = dict(provider='deepseek',base_url='',privacy='standard',models=['one'],key='synthetic-key')
    team = model_team.ModelTeam(tmp_path, 'task', [config,config], recovery_store=store, recovery_user='fixture', recovery_project='project')
    state = wait_terminal(team)
    assert prompts == [] and state['phase'] in ('failed', 'cleanup_failed')
    assert 'synthetic-key' not in repr(store.records)


def test_prompt_is_never_sent_before_matching_intent(monkeypatch, tmp_path):
    seen = []
    store = MemoryStore()
    class Agent:
        def __init__(self, kind, root, direct_config): self.phase = 'ready'; self.error = None; self.response = ''
        def snapshot(self): return dict(phase=self.phase, error=self.error, response=self.response, model='one')
        def prompt(self, text):
            assert store.records[-1]['operations'][-1]['kind'] == 'prompt'
            assert store.records[-1]['operations'][-1]['status'] == 'intent'
            seen.append(text)
            if text.startswith('將以下總任務'): self.response = '["first", "second"]'
            elif text.startswith('請根據以下'): self.response = 'summary'
            else: self.response = 'result'
        def close(self): self.phase = 'stopped'
    monkeypatch.setattr(model_team, 'AgentSession', Agent)
    config = dict(provider='deepseek',base_url='',privacy='standard',models=['one'],key='synthetic-key')
    team = model_team.ModelTeam(tmp_path, 'task', [config,config], recovery_store=store, recovery_user='fixture', recovery_project='project')
    state = wait_terminal(team)
    assert state['phase'] == 'done' and len(seen) == 4
    assert 'synthetic-key' not in repr(store.records)


@pytest.mark.skipif(os.name != 'nt', reason='Windows user DPAPI')
def test_history_is_limited_to_admin_and_authenticated_owner(console, tmp_path):
    app = console['app']; app.recovery_store = TeamRecoveryStore(tmp_path, lambda *args, **kwargs: None)
    record = sample()
    app.recovery_store.save('administrator', app.recovery_project, record)
    app.recovery_store.save('other-admin', app.recovery_project, {**record, 'team_id':'other-team'})
    admin, viewer = login(console, 'administrator'), login(console, 'viewer')
    assert request(console, '/api/team/history', session=viewer)[0] == 403
    code, result, _ = request(console, '/api/team/history', session=admin)
    assert code == 200 and result['teams'] == [record['team_id']]
    code, result, _ = request(console, '/api/team/history?team_id=' + record['team_id'], session=admin)
    assert code == 200 and result['phase'] == 'interrupted' and result['workers'][0]['phase'] == 'unknown'
    assert request(console, '/api/team/history?team_id=other-team', session=admin)[0] == 404


def test_start_returns_safe_503_if_recovery_store_unavailable(console, monkeypatch):
    class BrokenStore:
        def save(self, *args, **kwargs): raise RecoveryError('fixture unavailable')
    console['app'].recovery_store = BrokenStore()
    monkeypatch.setattr(model_team, 'AgentSession', lambda *args, **kwargs: pytest.fail('must not start a model'))
    admin = login(console, 'administrator')
    worker = dict(provider='deepseek',base_url='',privacy='standard',model='one',api_key='fixture-key')
    code, body, _ = request(console, '/api/team/start', {'task':'fixture', 'workers':[worker,worker]}, admin)
    assert code == 503 and 'fixture' not in repr(body)


def test_repeated_stop_during_provisioning_does_not_exhaust_cleanup_reserve():
    import threading
    class Agent:
        def __init__(self): self.calls = 0
        def close(self): self.calls += 1
    team = model_team.ModelTeam.__new__(model_team.ModelTeam)
    team.lock = threading.RLock(); team.cleanup_lock = threading.Lock(); team.cancelled = threading.Event()
    team.cleanup_finished = False; team.provisioning = True; team.outcome = None; team.phase = 'running'; team.error = None
    team.instance_id = 'fixture'; team.task = 'task'; team.summary = ''; team.base_sha = None; team.updates = []
    team.assignments = [dict(kind='direct',provider='deepseek',base_url='',privacy='standard',model='one',workspace='',task='task',phase='done',result='',error=None)]
    team.agents = [Agent()]; team.recovery_store = MemoryStore(); team.recovery_user = 'alice'; team.recovery_project = 'project'; team.recovery_revision = 0
    team.operations = [dict(worker=0,kind='prompt',status='receipt',result='') for _ in range(104)]; team.open_operations = {}
    for _ in range(30): team.close()
    assert team.phase == 'stopping' and team.agents[0].calls == 1
    assert len(team.operations) == 105
    team.provisioning = False; team.close()
    assert team.phase == 'stopped' and len(team.operations) == 105
