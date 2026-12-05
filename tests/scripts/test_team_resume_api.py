"""Synthetic API wiring for explicitly selected direct recovery."""
from pathlib import Path
import copy
import os
import sys
import threading
import time

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_parallel_runtime import system
from test_web_console import console, login, request
from test_team_recovery_store import sample
from web import team_resume, team_resume_runner
from web.team_recovery_store import TeamRecoveryStore
import pytest


def test_resume_is_authorized_scoped_and_stoppable(console, monkeypatch):
    entered, release = threading.Event(), threading.Event()
    received = []
    class FakeResume:
        def __init__(self, store, user, project, team, request_id, indices, allow_unknown_direct=False):
            received.append((user, project, team, indices, allow_unknown_direct))
            self.team = team; self.request_id = request_id; self.indices = indices; self.closed = False
        def snapshot(self): return dict(status='requires_review', source={}, attempts=[dict(worker=0,status='pending',result='')], blocked=[2], unfinished_updates=[])
        def dispatch(self, index, resolver, execute): entered.set(); release.wait(5)
        def close(self): self.closed = True; release.set()
        @staticmethod
        def lookup(store, user, project, team): return dict(request_id='claim', worker_indices=[0])
    monkeypatch.setattr(team_resume, 'ResumeSession', FakeResume)
    class RecoveryStub:
        def acquire_console_lease(self): return type('Lease', (), {'close':lambda self: None})()
        def assert_no_uncertain_native(self, active=()): pass
    console['app'].recovery_store = RecoveryStub()
    admin, viewer = login(console, 'administrator'), login(console, 'viewer')
    body = {'team_id':'source', 'request_id':'claim', 'workers':[0], 'allow_unknown_direct':True}
    assert request(console, '/api/team/resume', body, viewer)[0] == 403
    console['app'].team_cleanup_failed = True
    assert request(console, '/api/team/resume', body, admin)[0] == 503
    console['app'].team_cleanup_failed = False
    status, state, _ = request(console, '/api/team/resume', body, admin)
    assert status == 200 and entered.wait(5) and state['active']
    assert received == [('administrator',console['app'].recovery_project,'source',[0],True)]
    assert request(console, '/api/team/resume', body, admin)[0] == 409
    assert request(console, '/api/team/resume/stop', {'team_id':'wrong','request_id':'claim'}, admin)[0] == 409
    assert request(console, '/api/team/resume/stop', {'team_id':'source','request_id':'claim'}, admin)[0] == 200
    end = time.monotonic() + 5
    while time.monotonic() < end:
        status, state, _ = request(console, '/api/team/resume', session=admin)
        if status == 200 and not state['active']: break
        time.sleep(.05)
    assert state['status'] == 'stopped' and not state['active']
    status, result, _ = request(console, '/api/team/resume/claim?team_id=source', session=admin)
    assert status == 200 and result['claim']['request_id'] == 'claim'


@pytest.mark.skipif(os.name != 'nt', reason='Windows DPAPI and OS lease')
def test_saved_key_resume_preserves_prior_results_and_blocks_native(console, tmp_path, monkeypatch):
    private = tmp_path / 'resume-store'; private.mkdir()
    store = TeamRecoveryStore(private, lambda *args, **kwargs: None)
    console['app'].recovery_store = store
    record = sample(); record['lease_version'] = 1
    worker = copy.deepcopy(record['workers'][1]); worker.update(phase='running', task='continue text', result='partial')
    record['workers'] = [record['workers'][1], record['workers'][0], worker]
    store.save('administrator', console['app'].recovery_project, record)
    class FakeAgent:
        def __init__(self, kind, root, direct_config):
            assert direct_config['key'] == 'synthetic-key'
            self.cleanup_done = threading.Event(); self.cleanup_done.set(); self.cleanup_failed = False; self.response = ''
        def snapshot(self): return dict(phase='ready', error=None, response=self.response)
        def prompt(self, text): self.response = 'recovered response'
        def close(self): pass
    monkeypatch.setattr(team_resume_runner, 'AgentSession', FakeAgent)
    monkeypatch.setattr('web.api.credential_store.load', lambda name: 'synthetic-key')
    admin = login(console, 'administrator')
    body = {'team_id':record['team_id'], 'request_id':'resume-request', 'workers':[2], 'allow_unknown_direct':True}
    status, state, _ = request(console, '/api/team/resume', body, admin)
    assert status == 200
    end = time.monotonic() + 8
    while time.monotonic() < end:
        status, state, _ = request(console, '/api/team/resume', session=admin)
        if not state['active']: break
        time.sleep(.05)
    assert state['attempts'][0]['status'] == 'responded' and state['attempts'][0]['result'] == 'recovered response'
    assert state['summary']['status'] == 'responded'
    assert state['blocked'] == [1] and state['source']['workers'][0]['result'] == 'synthetic-completed-result'
    assert 'synthetic-key' not in str(state) and b'synthetic-key' not in store.path.read_bytes()
    assert request(console, '/api/team/resume/stop', {'team_id':record['team_id'],'request_id':'resume-request'}, admin)[0] == 200


def test_resume_start_failure_closes_claim_and_reports_unknown(console, monkeypatch):
    closed = []
    class FakeResume:
        def __init__(self, store, user, project, team, request_id, indices, allow_unknown_direct=False):
            self.team = team; self.request_id = request_id; self.indices = indices
        def close(self): closed.append(True)
    monkeypatch.setattr(team_resume, 'ResumeSession', FakeResume)
    def fail_start(controller): raise RuntimeError('fixture')
    monkeypatch.setattr(team_resume_runner.ResumeController, 'start', fail_start)
    class RecoveryStub:
        def acquire_console_lease(self): return type('Lease', (), {'close':lambda self: None})()
        def assert_no_uncertain_native(self, active=()): pass
    console['app'].recovery_store = RecoveryStub()
    admin = login(console, 'administrator')
    status, data, _ = request(console, '/api/team/resume', {'team_id':'source','request_id':'claim','workers':[0], 'allow_unknown_direct':True}, admin)
    assert status == 503 and '未確認' in data['error'] and closed
