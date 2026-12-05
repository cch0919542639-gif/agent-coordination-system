"""Independent synthetic check for a mixed team needing summary only."""
import os
from pathlib import Path
import sys
import threading
import time

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_team_recovery_store import sample
from test_parallel_runtime import system
from test_web_console import console, login, request
from web import team_resume_runner
from web.team_recovery_store import TeamRecoveryStore
from web.team_resume import ResumeError, ResumeSession


@pytest.mark.skipif(os.name != 'nt', reason='Windows DPAPI and OS lease')
def test_completed_direct_and_unknown_native_can_summarize_without_native_rerun(tmp_path):
    store = TeamRecoveryStore(tmp_path, lambda *args, **kwargs: None)
    record = sample(); record['lease_version'] = 1
    record['workers'] = [record['workers'][1], record['workers'][0]]
    store.save('alice', 'fixture-project', record)
    run = ResumeSession(store, 'alice', 'fixture-project', record['team_id'], 'summary-only', [], False)
    calls = []
    try:
        state = run.snapshot()
        assert state['attempts'] == [] and state['blocked'] == [1]
        assert state['status'] == 'requires_review' and state['unfinished_updates'] == ['update-1']
        assert state['source']['workers'][0]['result'] == 'synthetic-completed-result'
        assert state['source']['workers'][1]['phase'] == 'unknown'
        def summarize(planner, task, prompt, key):
            calls.append((planner['kind'], prompt))
            assert planner['kind'] == 'direct'
            assert '工作者 2 尚未完成或狀態未知' in prompt and '1 筆任務更新尚未完成' in prompt
            return 'summary: native remains incomplete'
        result = run.summarize(lambda _: 'synthetic-secret-key', summarize)
        assert 'native remains incomplete' in result and len(calls) == 1
        state = run.snapshot()
        assert state['summary']['status'] == 'responded' and state['status'] == 'requires_review'
        assert state['blocked'] == [1] and state['source']['workers'][0]['result'] == 'synthetic-completed-result'
        assert b'synthetic-secret-key' not in store.path.read_bytes()
        with pytest.raises(ResumeError):
            run.summarize(lambda _: 'synthetic-secret-key', lambda *args: pytest.fail('summary resent'))
    finally:
        run.close()


@pytest.mark.skipif(os.name != 'nt', reason='Windows DPAPI and OS lease')
def test_summary_only_refuses_unfinished_direct_without_consuming_claim(tmp_path):
    store = TeamRecoveryStore(tmp_path, lambda *args, **kwargs: None)
    record = sample(); record['lease_version'] = 1
    direct, native = record['workers'][1], record['workers'][0]
    direct.update(phase='running', result='partial direct')
    record['workers'] = [direct, native]
    store.save('alice', 'fixture-project', record)
    with pytest.raises(ResumeError, match='completed direct'):
        ResumeSession(store, 'alice', 'fixture-project', record['team_id'], 'only-summary', [], False)
    assert ResumeSession.lookup(store, 'alice', 'fixture-project', record['team_id']) is None
    run = ResumeSession(store, 'alice', 'fixture-project', record['team_id'], 'retry-direct', [0], True)
    try:
        assert run.snapshot()['attempts'] == [{'worker':0, 'status':'pending', 'result':''}]
        assert run.snapshot()['blocked'] == [1]
    finally:
        run.close()


@pytest.mark.skipif(os.name != 'nt', reason='Windows DPAPI and OS lease')
def test_summary_only_through_console_api_preserves_blocked_native(console, tmp_path, monkeypatch):
    private = tmp_path / 'synthetic-recovery'; private.mkdir()
    store = TeamRecoveryStore(private, lambda *args, **kwargs: None)
    console['app'].recovery_store = store
    record = sample(); record['lease_version'] = 1
    record['workers'] = [record['workers'][1], record['workers'][0]]
    store.save('administrator', console['app'].recovery_project, record)
    captured = []
    class FakeAgent:
        def __init__(self, kind, root, direct_config):
            assert kind == 'direct' and direct_config['key'] == 'synthetic-secret-key'
            self.cleanup_done = threading.Event(); self.cleanup_done.set()
            self.cleanup_failed = False; self.response = ''
        def snapshot(self): return dict(phase='ready', error=None, response=self.response)
        def prompt(self, text):
            captured.append(text)
            self.response = 'summary: native remains incomplete'
        def close(self): pass
    monkeypatch.setattr(team_resume_runner, 'AgentSession', FakeAgent)
    monkeypatch.setattr('web.api.credential_store.load', lambda name: 'synthetic-secret-key')
    admin = login(console, 'administrator')
    body = {'team_id':record['team_id'], 'request_id':'only-summary', 'workers':[], 'allow_unknown_direct':False}
    status, state, _ = request(console, '/api/team/resume', body, admin)
    assert status == 200
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        status, state, _ = request(console, '/api/team/resume', session=admin)
        if not state['active']: break
        time.sleep(.05)
    assert state['summary']['status'] == 'responded' and state['blocked'] == [1]
    assert state['status'] == 'requires_review' and state['attempts'] == []
    assert len(captured) == 1 and '工作者 2 尚未完成或狀態未知' in captured[0]
    assert 'synthetic-secret-key' not in str(state) and b'synthetic-secret-key' not in store.path.read_bytes()
    assert request(console, '/api/team/resume/stop', {'team_id':record['team_id'], 'request_id':'only-summary'}, admin)[0] == 200
