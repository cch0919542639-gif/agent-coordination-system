"""Scoped delivery observations must not turn missing evidence into a pass."""
import threading
import subprocess
import sys
import json
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from web import model_team, team_workspace
from test_parallel_runtime import system
from test_web_console import console, login, request


def team():
    value = model_team.ModelTeam.__new__(model_team.ModelTeam)
    value.lock = threading.RLock()
    value.cancelled = threading.Event()
    value.assignments = [{'kind': 'opencode', 'workspace': 'fixture', 'changes': [],
                          'workspace_snapshot': 'not_collected'}]
    value.workspace_snapshot_epochs = [0]
    value.workspace_manager = object()
    value.base_sha = 'a' * 40
    return value


def test_empty_observation_is_distinct_from_missing_or_failed(monkeypatch):
    obj = team()
    assert obj.assignments[0]['workspace_snapshot'] == 'not_collected'
    monkeypatch.setattr(model_team, 'changes', lambda *_: [])
    obj.collect_workspace(0)
    assert obj.assignments[0]['workspace_snapshot'] == 'collected'
    assert obj.assignments[0]['changes'] == []
    assert obj.assignments[0]['workspace_snapshot_ms'] > 0
    def fail(*_): raise ValueError('sensitive error must not enter snapshot')
    monkeypatch.setattr(model_team, 'changes', fail)
    with pytest.raises(ValueError): obj.collect_workspace(0)
    assert obj.assignments[0]['workspace_snapshot'] == 'failed'
    assert obj.assignments[0]['changes'] == []
    assert obj.assignments[0]['workspace_snapshot_ms'] is None


@pytest.mark.parametrize('older_fails', [False, True])
def test_older_collection_cannot_override_newer_failure(monkeypatch, older_fails):
    obj = team()
    started, resume = threading.Event(), threading.Event()
    def slow(*_):
        started.set()
        assert resume.wait(10)
        if older_fails: raise ValueError('old failure')
        return ['old.txt']
    monkeypatch.setattr(model_team, 'changes', slow)
    errors = []
    def run():
        try: obj.collect_workspace(0)
        except ValueError as e: errors.append(str(e))
    thread = threading.Thread(target=run)
    thread.start()
    assert started.wait(10)
    obj.invalidate_workspace(0)
    resume.set()
    thread.join(10)
    assert not thread.is_alive()
    assert obj.assignments[0]['workspace_snapshot'] == 'failed'
    assert obj.assignments[0]['changes'] == []
    assert bool(errors) == older_fails


def test_older_collection_cannot_override_newer_success(monkeypatch):
    obj = team()
    started, resume = threading.Event(), threading.Event()
    def slow(*_):
        started.set()
        assert resume.wait(10)
        return ['old.txt']
    monkeypatch.setattr(model_team, 'changes', slow)
    thread = threading.Thread(target=obj.collect_workspace, args=(0,))
    thread.start()
    assert started.wait(10)
    monkeypatch.setattr(model_team, 'changes', lambda *_: ['new.txt'])
    obj.collect_workspace(0)
    resume.set()
    thread.join(10)
    assert not thread.is_alive()
    assert obj.assignments[0]['workspace_snapshot'] == 'collected'
    assert obj.assignments[0]['changes'] == ['new.txt']


def test_real_workspace_reports_changed_paths_but_not_ignored_files(system):
    manager = system[0].workspace
    base = team_workspace.base_revision(manager)
    path = team_workspace.provision(manager, base, 'team-evidence-fixture')
    original = path / 'src/task-a.txt'
    original.rename(path / 'src/renamed.txt')
    (path / 'src/new.txt').write_text('test', encoding='utf-8')
    (path / 'src/.gitignore').write_text('*.secret\n', encoding='utf-8')
    (path / 'src/private.secret').write_text('do not display', encoding='utf-8')
    subprocess.run(['git', 'add', '--', 'src/task-a.txt', 'src/renamed.txt'], cwd=path, check=True)
    names = team_workspace.changes(manager, path, base)
    assert set(names) == {'src/.gitignore', 'src/new.txt', 'src/renamed.txt', 'src/task-a.txt'}
    assert 'src/private.secret' not in names


def test_stop_cleanup_failure_cannot_be_overwritten_by_old_collection(console, monkeypatch):
    first_started, release = threading.Event(), threading.Event()
    calls = []
    class FakeAgent:
        def __init__(self, kind, cwd, direct_config=None, workspace_guard=False, workspace_alert_handler=None):
            self.kind = kind; self.phase = 'ready'; self.error = None; self.response = ''
            self.model = 'plan' if kind == 'direct' else 'opencode/fixture'
        def snapshot(self):
            return dict(phase=self.phase, error=self.error, response=self.response, model=self.model)
        def prompt(self, text):
            if text.startswith('將以下總任務'): self.response = json.dumps(['review', 'edit'])
            elif text.startswith('請根據以下'): self.response = 'summary'
            else: self.response = 'worker result'
        def close(self): self.phase = 'stopped'
    def collect(*_):
        calls.append(len(calls) + 1)
        if len(calls) == 1:
            first_started.set()
            assert release.wait(10)
            raise ValueError('old observation failed')
        raise ValueError('cleanup observation failed')
    monkeypatch.setattr(model_team, 'AgentSession', FakeAgent)
    monkeypatch.setattr(model_team, 'changes', collect)
    monkeypatch.setattr('web.api.executable', lambda kind: 'fixture.exe')
    admin = login(console, 'administrator')
    base = request(console, '/api/team/workspace', session=admin)[1]['base_sha']
    direct = dict(provider='deepseek', base_url='', privacy='standard', model='plan', api_key='fixture-key')
    code, started, _ = request(console, '/api/team/start',
                               {'task':'fixture', 'workers':[direct, {'kind':'opencode','model':''}],
                                'workspace_ack':True, 'workspace_base':base}, admin)
    assert code == 200 and first_started.wait(10)
    try:
        code, stopped, _ = request(console, '/api/team/stop', {'instance_id':started['instance_id']}, admin)
        assert code == 200 and stopped['assignments'][1]['workspace_snapshot'] == 'failed'
    finally:
        release.set()
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and len(calls) < 2: time.sleep(.05)
    time.sleep(.2)
    row = request(console, '/api/agents', session=admin)[1]['team']['assignments'][1]
    assert row['workspace_snapshot'] == 'failed' and row['changes'] == []
    assert len(calls) == 2
