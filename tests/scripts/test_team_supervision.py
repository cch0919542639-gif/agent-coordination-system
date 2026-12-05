"""Synthetic checks of team updates and bounded recovery."""
import json
from pathlib import Path
import sys
import threading
import time
import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_parallel_runtime import system
from test_web_console import console, login, request
from web import model_team


def test_automatic_reassignment_discloses_other_provider():
    html = (Path(__file__).resolve().parents[2] / 'web/static/index.html').read_text(encoding='utf-8')
    assert '408、429 或部分 5xx' in html and '子任務傳給不同供應商' in html


def wait_team(console, admin, predicate):
    end = time.monotonic() + 8
    while time.monotonic() < end:
        team = request(console, '/api/agents', session=admin)[1]['team']
        if predicate(team): return team
        time.sleep(.05)
    raise AssertionError(team)


@pytest.mark.parametrize('status', [429, 503])
def test_rate_limit_reassigned_once_without_losing_other_result(console, monkeypatch, status):
    prompts = []
    class FakeAgent:
        def __init__(self, agent, root, direct_config):
            self.provider = direct_config['provider']; self.phase = 'ready'; self.error = None; self.response = ''
        def snapshot(self): return dict(phase=self.phase, error=self.error, response=self.response)
        def prompt(self, text):
            prompts.append((self.provider, text)); self.error = None
            if text.startswith('將以下總任務'): self.response = '["first", "second"]'
            elif text.startswith('請根據以下'): self.response = 'summary'
            elif text.startswith('先前文字工作者'): self.response = 'recovered'
            elif self.provider == 'deepseek': self.error = f'Agent 請求失敗（HTTP {status}）。'
            else: self.response = 'original'
        def close(self): self.phase = 'stopped'
    monkeypatch.setattr(model_team, 'AgentSession', FakeAgent)
    admin = login(console, 'administrator')
    worker = dict(provider='agnes', base_url='', privacy='standard', model='one', api_key='fixture-key')
    assert request(console, '/api/team/start', {'task':'fixture', 'workers':[worker,{**worker,'provider':'deepseek'}]}, admin)[0] == 200
    team = wait_team(console, admin, lambda t: t['phase'] in ('done', 'failed'))
    assert team['phase'] == 'done'
    assert team['assignments'][0]['result'] == 'original'
    assert team['assignments'][1]['result'] == 'recovered'
    assert team['assignments'][1]['recovery']['status'] == 'done'
    assert len([t for _, t in prompts if t.startswith('先前文字工作者')]) == 1


def test_update_is_deduplicated_and_processed_after_workers(console, monkeypatch):
    entered, release = threading.Event(), threading.Event()
    prompts = []
    class FakeAgent:
        def __init__(self, agent, root, direct_config):
            self.phase = 'ready'; self.error = None; self.response = ''
        def snapshot(self): return dict(phase=self.phase, error=self.error, response=self.response)
        def prompt(self, text):
            prompts.append(text); self.error = None
            if text.startswith('將以下總任務'): self.response = '["first", "second"]'
            elif text.startswith('根據任務更新'): self.response = json.dumps({'worker':1, 'task':'answer update'})
            elif text.startswith('這是新增的獨立文字任務'): self.response = 'updated result'
            elif text.startswith('請根據以下'): self.response = 'final summary'
            else:
                self.phase = 'running'; entered.set()
                def finish():
                    release.wait(5); self.response = 'original result'; self.phase = 'ready'
                threading.Thread(target=finish, daemon=True).start()
        def close(self): self.phase = 'stopped'; release.set()
    monkeypatch.setattr(model_team, 'AgentSession', FakeAgent)
    admin, viewer = login(console, 'administrator'), login(console, 'viewer')
    worker = dict(provider='agnes', base_url='', privacy='standard', model='one', api_key='fixture-key')
    code, initial, _ = request(console, '/api/team/start', {'task':'fixture', 'workers':[worker,worker]}, admin)
    assert code == 200 and entered.wait(5)
    payload = {'instance_id':initial['instance_id'], 'update_id':'update-1', 'text':'new instruction'}
    assert request(console, '/api/team/update', payload, viewer)[0] == 403
    assert request(console, '/api/team/update', payload, admin)[0] == 200
    assert request(console, '/api/team/update', payload, admin)[0] == 200
    assert request(console, '/api/team/update', {**payload,'text':'different'}, admin)[0] == 409
    assert request(console, '/api/team/update', {**payload,'instance_id':'stale'}, admin)[0] == 409
    release.set()
    team = wait_team(console, admin, lambda t: t['phase'] in ('done', 'failed'))
    assert team['phase'] == 'done' and len(team['updates']) == 1
    assert team['updates'][0]['status'] == 'responded' and team['updates'][0]['result'] == 'updated result'
    assert [row['result'] for row in team['assignments']] == ['original result'] * 2
    assert sum(text.startswith('這是新增的獨立文字任務') for text in prompts) == 1
    assert any('updated result' in text for text in prompts if text.startswith('請根據以下'))


def test_queued_update_runs_while_another_worker_is_still_busy(console, monkeypatch):
    entered, release = threading.Event(), threading.Event()
    class FakeAgent:
        def __init__(self, agent, root, direct_config):
            self.provider = direct_config['provider']; self.phase = 'ready'; self.error = None; self.response = ''
        def snapshot(self): return dict(phase=self.phase, error=self.error, response=self.response)
        def prompt(self, text):
            self.error = None
            if text.startswith('將以下總任務'): self.response = '["first", "second", "third"]'
            elif text.startswith('根據任務更新'): self.response = json.dumps({'worker':2, 'task':'answer update'})
            elif text.startswith('這是新增的獨立文字任務'): self.response = 'updated result'
            elif text.startswith('請根據以下'): self.response = 'final summary'
            elif self.provider == 'openrouter':
                self.phase = 'running'; entered.set()
                def finish():
                    release.wait(8); self.response = 'original openrouter'; self.phase = 'ready'
                threading.Thread(target=finish, daemon=True).start()
            else: self.response = 'original ' + self.provider
        def close(self): self.phase = 'stopped'; release.set()
    monkeypatch.setattr(model_team, 'AgentSession', FakeAgent)
    admin = login(console, 'administrator')
    worker = dict(provider='agnes', base_url='', privacy='standard', model='one', api_key='fixture-key')
    workers = [worker, {**worker, 'provider':'deepseek'}, {**worker, 'provider':'openrouter'}]
    try:
        code, initial, _ = request(console, '/api/team/start', {'task':'fixture', 'workers':workers}, admin)
        assert code == 200 and entered.wait(5)
        wait_team(console, admin, lambda t: all(row['phase'] == 'done' for row in t['assignments'][:2]))
        payload = {'instance_id':initial['instance_id'], 'update_id':'while-running', 'text':'new instruction'}
        assert request(console, '/api/team/update', payload, admin)[0] == 200
        team = wait_team(console, admin, lambda t: bool(t['updates']) and t['updates'][0]['status'] == 'responded')
        assert not release.is_set() and team['assignments'][2]['phase'] == 'running'
        assert team['updates'][0]['result'] == 'updated result'
        release.set()
        team = wait_team(console, admin, lambda t: t['phase'] in ('done', 'failed'))
        assert team['phase'] == 'done'
        assert [row['result'] for row in team['assignments']] == ['original agnes', 'original deepseek', 'original openrouter']
    finally:
        release.set()


def test_last_worker_failure_is_scanned_after_thread_finishes():
    class FakeAgent:
        def __init__(self): self.response = ''
        def snapshot(self): return dict(phase='ready', error=None, response=self.response)
        def prompt(self, text): self.response = 'recovered'
    team = model_team.ModelTeam.__new__(model_team.ModelTeam)
    team.lock = threading.RLock(); team.cancelled = threading.Event(); team.task = 'fixture'
    team.reserved_workers = set()
    team.assignments = [dict(kind='direct', provider='agnes', phase='done', result='ok', task='a'),
                        dict(kind='direct', provider='deepseek', phase='running', result='', task='b')]
    team.agents = [FakeAgent(), FakeAgent()]
    class LastThread:
        changed = False
        def is_alive(self):
            if not self.changed:
                team.assignments[1].update(phase='failed', error='Agent 請求失敗（HTTP 429）。')
                self.changed = True
            return False
        def join(self): pass
    team.recover_transient_failures([LastThread()])
    assert team.assignments[1]['result'] == 'recovered'
    assert team.assignments[1]['recovery']['status'] == 'done'


def test_native_or_auth_failure_is_not_reassigned():
    class FakeAgent:
        def snapshot(self): return dict(phase='ready', error=None, response='')
        def prompt(self, text): raise AssertionError('must not dispatch')
    team = model_team.ModelTeam.__new__(model_team.ModelTeam)
    team.lock = threading.RLock(); team.cancelled = threading.Event(); team.task = 'fixture'
    team.reserved_workers = set()
    team.agents = [FakeAgent(), FakeAgent(), FakeAgent()]
    team.assignments = [dict(kind='direct', provider='agnes', phase='done', result='ok', task='a'),
                        dict(kind='direct', provider='deepseek', phase='failed', result='', task='b', error='Agent 請求失敗（HTTP 401）。'),
                        dict(kind='opencode', provider='opencode', phase='failed', result='', task='c', error='Agent 請求失敗（HTTP 429）。')]
    team.recover_transient_failures([])
    assert all('recovery' not in row for row in team.assignments)


def test_stop_preserves_undispatched_update_for_resume(console, monkeypatch):
    entered = threading.Event()
    prompts = []
    class FakeAgent:
        def __init__(self, agent, root, direct_config):
            self.phase = 'ready'; self.error = None; self.response = ''
        def snapshot(self): return dict(phase=self.phase, error=self.error, response=self.response)
        def prompt(self, text):
            prompts.append(text)
            if text.startswith('將以下總任務'): self.response = '["first", "second"]'
            else: self.phase = 'running'; entered.set()
        def close(self): self.phase = 'stopped'
    monkeypatch.setattr(model_team, 'AgentSession', FakeAgent)
    admin = login(console, 'administrator')
    worker = dict(provider='agnes', base_url='', privacy='standard', model='one', api_key='fixture-key')
    _, initial, _ = request(console, '/api/team/start', {'task':'fixture', 'workers':[worker,worker]}, admin)
    assert entered.wait(5)
    payload = {'instance_id':initial['instance_id'], 'update_id':'stop-update', 'text':'new instruction'}
    assert request(console, '/api/team/update', payload, admin)[0] == 200
    _, team, _ = request(console, '/api/team/stop', {'instance_id':initial['instance_id']}, admin)
    assert team['phase'] == 'stopped' and team['updates'][0]['status'] == 'paused'
    assert '尚未送出' in team['updates'][0]['error']
    assert not any(text.startswith('根據任務更新') for text in prompts)


def test_stop_during_reassignment_marks_recovery_unconfirmed(console, monkeypatch):
    entered = threading.Event()
    class FakeAgent:
        def __init__(self, agent, root, direct_config):
            self.provider = direct_config['provider']; self.phase = 'ready'; self.error = None; self.response = ''
        def snapshot(self): return dict(phase=self.phase, error=self.error, response=self.response)
        def prompt(self, text):
            if text.startswith('將以下總任務'): self.response = '["first", "second"]'
            elif text.startswith('先前文字工作者'): self.phase = 'running'; entered.set()
            elif self.provider == 'deepseek': self.error = 'Agent 請求失敗（HTTP 429）。'
            else: self.response = 'original'
        def close(self): self.phase = 'stopped'
    monkeypatch.setattr(model_team, 'AgentSession', FakeAgent)
    admin = login(console, 'administrator')
    worker = dict(provider='agnes', base_url='', privacy='standard', model='one', api_key='fixture-key')
    _, initial, _ = request(console, '/api/team/start', {'task':'fixture', 'workers':[worker,{**worker,'provider':'deepseek'}]}, admin)
    assert entered.wait(5)
    _, team, _ = request(console, '/api/team/stop', {'instance_id':initial['instance_id']}, admin)
    assert team['phase'] == 'stopped'
    assert team['assignments'][1]['recovery']['status'] == 'failed'
    assert '未確認' in team['assignments'][1]['recovery']['error']


def test_many_long_updates_keep_summary_within_model_limit(console, monkeypatch):
    entered, release = threading.Event(), threading.Event()
    summaries = []
    class FakeAgent:
        def __init__(self, agent, root, direct_config):
            self.phase = 'ready'; self.error = None; self.response = ''
        def snapshot(self): return dict(phase=self.phase, error=self.error, response=self.response)
        def prompt(self, text):
            if text.startswith('將以下總任務'): self.response = '["first", "second"]'
            elif text.startswith('根據任務更新'): self.response = json.dumps({'worker':1, 'task':'answer'})
            elif text.startswith('這是新增的獨立文字任務'): self.response = 'r' * 5000
            elif text.startswith('請根據以下'): summaries.append(text); self.response = 'summary'
            else:
                self.phase = 'running'; entered.set()
                def finish():
                    release.wait(5); self.response = 'x' * 5000; self.phase = 'ready'
                threading.Thread(target=finish, daemon=True).start()
        def close(self): self.phase = 'stopped'; release.set()
    monkeypatch.setattr(model_team, 'AgentSession', FakeAgent)
    admin = login(console, 'administrator')
    worker = dict(provider='agnes', base_url='', privacy='standard', model='one', api_key='fixture-key')
    _, initial, _ = request(console, '/api/team/start', {'task':'fixture', 'workers':[worker,worker]}, admin)
    assert entered.wait(5)
    for i in range(10):
        payload = {'instance_id':initial['instance_id'], 'update_id':f'update-{i}', 'text':'u' * 2000}
        assert request(console, '/api/team/update', payload, admin)[0] == 200
    release.set()
    team = wait_team(console, admin, lambda t: t['phase'] in ('done', 'failed'))
    assert team['phase'] == 'done' and len(team['updates']) == 10
    assert len(summaries) == 1 and len(summaries[0]) < 50000
    assert '已截短' in team['summary'] and '已截短' in summaries[0]
