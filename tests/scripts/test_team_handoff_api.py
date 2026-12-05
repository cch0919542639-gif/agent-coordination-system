"""Synthetic ownership and asynchronous preparation checks; no model calls."""
from pathlib import Path
from types import SimpleNamespace
import sys
import threading
import time

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_parallel_runtime import system
from test_web_console import console, login, request
from web.team_resume_runner import ResumeController
from web import api


def test_handoff_uses_only_original_owned_team(console, monkeypatch):
    app = console['app']
    admin, other, viewer = login(console, 'administrator'), login(console, 'administrator'), login(console, 'viewer')
    entered, release = threading.Event(), threading.Event()
    manager = app.p.workspace
    workspace = manager.path('synthetic-source')
    class SyntheticAgent:
        def __init__(self, kind): self.agent = kind
    monkeypatch.setattr(api, 'AgentSession', SyntheticAgent)
    agent = SyntheticAgent('opencode')
    class Resume:
        team = 'source'; request_id = 'claim'; indices = []
        def snapshot(self):
            return {'source': {'base_sha':'base', 'workers':[{'kind':'opencode', 'workspace_id':'synthetic-source'}]},
                    'attempts':[], 'native_handoffs':[], 'summary':{'status':'pending'}}
        def handoff_native(self, index, given_manager, given_agent, ref):
            assert (index, given_manager, given_agent, ref) == (0, manager, agent, 'HEAD')
            entered.set(); release.wait(5)
        def close(self): pass
    class Team:
        instance_id = 'source'; phase = 'failed'; cleanup_finished = True
        recovery_user = 'administrator'; recovery_project = app.recovery_project
        recovery_store = app.recovery_store; workspace_manager = manager
        workspace_ref = 'HEAD'; base_sha = 'base'; lock = threading.RLock()
        agents = [agent]; assignments = [{'kind':'opencode', 'workspace':str(workspace)}]
        def snapshot(self): return {'phase':self.phase}
        def close(self): pass
    team = Team(); controller = ResumeController(Resume(), app.p.root, lambda row: None)
    app.model_teams[admin['sid']] = team; app.resume_runs[admin['sid']] = controller
    body = {'team_id':'source', 'request_id':'claim', 'worker':0}
    try:
        assert request(console, '/api/team/resume/handoff', body, viewer)[0] == 403
        assert request(console, '/api/team/resume/handoff', body, other)[0] == 409
        assert request(console, '/api/team/resume/handoff', {**body, 'worker':True}, admin)[0] == 409
        team.cleanup_finished = False
        assert request(console, '/api/team/resume/handoff', body, admin)[0] == 409
        team.cleanup_finished = True; team.agents[0] = SyntheticAgent('hermes')
        assert request(console, '/api/team/resume/handoff', body, admin)[0] == 409
        team.agents[0] = agent
        status, state, _ = request(console, '/api/team/resume/handoff', body, admin)
        assert status == 200 and entered.wait(2) and state['active']
        assert request(console, '/api/team/resume/handoff', body, admin)[0] == 409
        status, state, _ = request(console, '/api/team/resume/stop', {'team_id':'source', 'request_id':'claim'}, admin)
        assert status == 200 and state['active'] and state['status'] == 'stopping'
    finally:
        release.set()
        for thread in controller.threads: thread.join(5)
        app.model_teams.pop(admin['sid'], None); app.resume_runs.pop(admin['sid'], None)


def test_failed_prepare_is_visible_and_never_starts_agent():
    class Resume:
        team = 'source'; request_id = 'claim'; indices = []
        def snapshot(self): return {'native_handoffs':[], 'attempts':[]}
        def handoff_native(self, *args): raise RuntimeError('synthetic failure')
        def close(self): pass
    controller = ResumeController(Resume(), Path('.'), lambda row: None)
    controller.prepare_native(0, object(), object(), 'HEAD')
    for thread in controller.threads: thread.join(2)
    state = controller.snapshot()
    assert not state['active'] and 'native-0' in state['errors']
    assert 'synthetic failure' not in str(state)
    controller.close()


def test_native_recovery_does_not_summarize_blocked_work():
    class Resume:
        team = 'source'; request_id = 'claim'; indices = []; allow_native_handoff = True
        def snapshot(self):
            return {'attempts':[], 'blocked':[0], 'summary':{'status':'pending'}}
        def summarize(self, *args): raise AssertionError('must not summarize unfinished native work')
        def close(self): pass
    controller = ResumeController(Resume(), Path('.'), lambda row: None)
    controller.start()
    for thread in controller.threads: thread.join(2)
    assert controller.snapshot()['errors'] == {}
    controller.close()
