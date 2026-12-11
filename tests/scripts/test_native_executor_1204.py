"""Synthetic successor executor checks; no real agents or credentials."""
from pathlib import Path
import sys
import threading

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from web import team_resume_runner, team_workspace


WORKSPACE = 'team-' + 'b' * 24 + '-1'
MARKER = 'a' * 32


class Manager:
    def __init__(self, root): self.root = root
    def path(self, workspace): return self.root / workspace


class FakeAgent:
    instances = []
    def __init__(self, kind, cwd, workspace_guard=False, workspace_alert_handler=None):
        self.kind = kind; self.cwd = cwd; self.guard = workspace_guard
        self.phase = 'ready'; self.error = None; self.model = 'model'
        self.response = ''; self.deviation = False; self.permission = None
        self.cleanup_done = threading.Event(); self.cleanup_done.set()
        self.cleanup_failed = False; self.closed = False; self.job = object()
        self.prompts = []; self.selections = []
        self.instances.append(self)
    def snapshot(self):
        return dict(phase=self.phase, error=self.error, model=self.model,
                    response=self.response, workspace_deviation=self.deviation, permission=self.permission)
    def select(self, model): self.selections.append(model); self.model = model
    def prompt(self, text): self.prompts.append(text); self.response = 'synthetic completed'
    def close(self): self.closed = True; self.job = None


@pytest.fixture
def setup(tmp_path, monkeypatch):
    calls = []
    FakeAgent.instances = []
    monkeypatch.setattr(team_resume_runner, 'AgentSession', FakeAgent)
    monkeypatch.setattr(team_workspace, 'changes', lambda manager, path, base: calls.append(('checked', path, base)))
    executor = team_resume_runner.NativeResumeExecutor(
        Manager(tmp_path), 'base', lambda: calls.append(('begin',)) or MARKER,
        lambda marker: calls.append(('finish', marker)))
    return executor, calls


def test_uses_recorded_workspace_and_closes_before_finishing_fence(setup):
    executor, calls = setup
    result = executor(dict(kind='opencode', model='chosen'), 'synthetic task', 'synthetic subtask', WORKSPACE)
    agent = FakeAgent.instances[0]
    assert result == 'synthetic completed' and agent.cwd == executor.manager.path(WORKSPACE)
    assert agent.guard and agent.selections == ['chosen'] and agent.closed
    assert [x[0] for x in calls] == ['checked', 'begin', 'checked', 'finish']
    assert executor.cleanup_done.is_set() and not executor.cleanup_failed


def test_workspace_deviation_keeps_result_unknown_but_finishes_cleanup(setup, monkeypatch):
    executor, calls = setup
    def prompt(agent, text): agent.response = 'do not accept'; agent.deviation = True
    monkeypatch.setattr(FakeAgent, 'prompt', prompt)
    with pytest.raises(team_resume_runner.ResumeExecutionError, match='requires review'):
        executor(dict(kind='opencode', model='model'), 'task', 'subtask', WORKSPACE)
    assert FakeAgent.instances[0].closed and executor.cleanup_done.is_set()
    assert not executor.cleanup_failed and calls[-1] == ('finish', MARKER)


def test_unconfirmed_cleanup_keeps_fence_and_receipt_open(setup, monkeypatch):
    executor, calls = setup
    def close(agent): agent.closed = True; agent.cleanup_failed = True; agent.job = None
    monkeypatch.setattr(FakeAgent, 'close', close)
    with pytest.raises(team_resume_runner.ResumeExecutionError, match='cleanup'):
        executor(dict(kind='opencode', model='model'), 'task', 'subtask', WORKSPACE)
    assert not executor.cleanup_done.is_set() and executor.cleanup_failed
    assert not any(item[0] == 'finish' for item in calls)


def test_constructor_failure_keeps_fence_and_receipt_open(setup, monkeypatch):
    executor, calls = setup
    def bad_constructor(*args, **kwargs): raise RuntimeError('synthetic failure')
    monkeypatch.setattr(team_resume_runner, 'AgentSession', bad_constructor)
    with pytest.raises(team_resume_runner.ResumeExecutionError, match='cleanup'):
        executor(dict(kind='opencode', model='model'), 'task', 'subtask', WORKSPACE)
    assert executor.cleanup_failed and not executor.cleanup_done.is_set()
    assert not any(item[0] == 'finish' for item in calls)


def test_permission_request_fails_without_automatic_approval(setup, monkeypatch):
    executor, calls = setup
    def prompt(agent, text): agent.permission = {'title':'synthetic permission'}
    monkeypatch.setattr(FakeAgent, 'prompt', prompt)
    with pytest.raises(team_resume_runner.ResumeExecutionError, match='requires review'):
        executor(dict(kind='hermes', model='model'), 'task', 'subtask', WORKSPACE)
    assert executor.cleanup_done.is_set() and calls[-1] == ('finish', MARKER)


def test_cancel_before_start_does_not_spawn(setup):
    executor, calls = setup
    executor.close()
    with pytest.raises(team_resume_runner.ResumeExecutionError, match='stopped'):
        executor(dict(kind='opencode', model='model'), 'task', 'subtask', WORKSPACE)
    assert not FakeAgent.instances and executor.cleanup_done.is_set()
    assert not any(item[0] == 'begin' for item in calls)


def test_stop_while_fence_callback_waits_never_spawns(setup):
    executor, calls = setup
    entered, release = threading.Event(), threading.Event()
    def begin(): entered.set(); assert release.wait(3); return MARKER
    executor.begin_fence = begin
    errors = []
    def run():
        try: executor(dict(kind='opencode', model='model'), 'task', 'subtask', WORKSPACE)
        except Exception as error: errors.append(error)
    thread = threading.Thread(target=run); thread.start()
    assert entered.wait(2)
    executor.close()  # Must not wait for the callback or create a native agent.
    release.set(); thread.join(3)
    assert not thread.is_alive() and errors and not FakeAgent.instances
    assert executor.cleanup_done.is_set() and calls[-1] == ('finish', MARKER)


@pytest.mark.parametrize('marker', [None, '', 'not-a-fence', 'g' * 32, 5])
def test_invalid_fence_never_starts_agent(setup, marker):
    executor, calls = setup
    executor.begin_fence = lambda: marker
    with pytest.raises(team_resume_runner.ResumeExecutionError):
        executor(dict(kind='opencode', model='model'), 'task', 'subtask', WORKSPACE)
    assert not FakeAgent.instances and executor.cleanup_failed and not executor.cleanup_done.is_set()
    assert not any(item[0] == 'finish' for item in calls)


def test_failed_fence_completion_refuses_cleanup_receipt(setup):
    executor, _ = setup
    def fail(marker): raise RuntimeError('synthetic receipt failure')
    executor.finish_fence = fail
    with pytest.raises(team_resume_runner.ResumeExecutionError, match='receipt'):
        executor(dict(kind='opencode', model='model'), 'task', 'subtask', WORKSPACE)
    assert FakeAgent.instances[0].closed and executor.cleanup_failed
    assert not executor.cleanup_done.is_set()
