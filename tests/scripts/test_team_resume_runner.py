"""Synthetic direct-model recovery runner checks."""
from pathlib import Path
import sys
import threading
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from web import team_resume_runner


@pytest.mark.parametrize('cleanup_failed', [False, True])
def test_resume_executor_owns_cleanup_and_hides_key(tmp_path, monkeypatch, cleanup_failed):
    class FakeAgent:
        def __init__(self, kind, cwd, direct_config):
            assert kind == 'direct' and direct_config['key'] == 'synthetic-key'
            self.cleanup_done = threading.Event(); self.cleanup_done.set()
            self.cleanup_failed = cleanup_failed; self.response = ''
        def snapshot(self): return dict(phase='ready', error=None, response=self.response)
        def prompt(self, text):
            assert 'synthetic-key' not in text
            self.response = 'finished'
        def close(self): pass
    monkeypatch.setattr(team_resume_runner, 'AgentSession', FakeAgent)
    runner = team_resume_runner.DirectResumeExecutor(tmp_path)
    worker = dict(model='test', provider='deepseek', base_url='', privacy='standard')
    if cleanup_failed:
        with pytest.raises(team_resume_runner.ResumeExecutionError): runner(worker, 'task', 'subtask', 'synthetic-key')
    else:
        assert runner(worker, 'task', 'subtask', 'synthetic-key') == 'finished'
    runner.close()


def test_resume_executor_stop_interrupts_active_agent(tmp_path, monkeypatch):
    entered = threading.Event(); stopped = threading.Event(); outcome = []
    class FakeAgent:
        def __init__(self, kind, cwd, direct_config):
            self.cleanup_done = threading.Event(); self.cleanup_done.set()
            self.cleanup_failed = False; self.phase = 'ready'; self.response = ''
        def snapshot(self): return dict(phase=self.phase, error=None, response=self.response)
        def prompt(self, text): self.phase = 'running'; entered.set()
        def close(self): self.phase = 'stopped'; stopped.set()
    monkeypatch.setattr(team_resume_runner, 'AgentSession', FakeAgent)
    runner = team_resume_runner.DirectResumeExecutor(tmp_path)
    worker = dict(model='test', provider='deepseek', base_url='', privacy='standard')
    def run():
        try: runner(worker, 'task', 'subtask', 'synthetic-key')
        except team_resume_runner.ResumeExecutionError: outcome.append('stopped')
    thread = threading.Thread(target=run); thread.start()
    assert entered.wait(3); runner.close(); thread.join(3)
    assert not thread.is_alive() and stopped.is_set() and outcome == ['stopped']


def test_planning_executor_sends_json_instruction_without_text_wrapper(tmp_path, monkeypatch):
    prompts = []
    class FakeAgent:
        def __init__(self, kind, cwd, direct_config):
            self.cleanup_done = threading.Event(); self.cleanup_done.set()
            self.cleanup_failed = False; self.response = ''
        def snapshot(self): return dict(phase='ready', error=None, response=self.response)
        def prompt(self, text): prompts.append(text); self.response = '["task"]'
        def close(self): pass
    monkeypatch.setattr(team_resume_runner, 'AgentSession', FakeAgent)
    runner = team_resume_runner.DirectResumeExecutor(tmp_path, planning=True)
    worker = dict(model='test', provider='deepseek', base_url='', privacy='standard')
    assert runner(worker, 'total', 'Only JSON: synthetic task', 'synthetic-key') == '["task"]'
    assert prompts == ['Only JSON: synthetic task\n總任務：\ntotal']


@pytest.mark.parametrize('planning,problem', [(False, 'close'), (True, 'close'), (False, 'missing'), (True, 'missing')])
def test_direct_executor_cleanup_must_be_confirmed(tmp_path, monkeypatch, planning, problem):
    class FakeAgent:
        def __init__(self, kind, cwd, direct_config):
            if problem != 'missing': self.cleanup_done = threading.Event(); self.cleanup_done.set()
            self.cleanup_failed = False; self.response = ''
        def snapshot(self): return dict(phase='ready', error=None, response=self.response)
        def prompt(self, text): self.response = 'result'
        def close(self):
            if problem == 'close': raise RuntimeError('private process error')
    monkeypatch.setattr(team_resume_runner, 'AgentSession', FakeAgent)
    runner = team_resume_runner.DirectResumeExecutor(tmp_path, planning=planning)
    worker = dict(model='test', provider='deepseek', base_url='', privacy='standard')
    with pytest.raises(team_resume_runner.ResumeExecutionError, match='cleanup'):
        runner(worker, 'total', 'subtask', 'synthetic-key')
    assert runner.cleanup_failed


def test_plan_receipt_precedes_workers_and_unknown_never_dispatches(tmp_path):
    entered, release = threading.Event(), threading.Event()
    class Resume:
        team = 'source'; request_id = 'claim'; indices = [0]; allow_replan = True
        allow_native_handoff = True
        def __init__(self): self.plan = 'pending'; self.attempt = 'pending'; self.dispatched = []
        def snapshot(self):
            return dict(plan=dict(status=self.plan), attempts=[dict(worker=0, status=self.attempt)],
                        native_handoffs=[], native_attempts=[], blocked=[1], update_attempts=[],
                        summary=dict(status='pending'))
        def replan(self, resolver, executor):
            self.plan = 'unknown'; entered.set(); assert release.wait(3); self.plan = 'responded'
        def dispatch(self, index, resolver, executor):
            self.dispatched.append((index, self.plan)); self.attempt = 'responded'
        def close(self): pass
    resume = Resume(); controller = team_resume_runner.ResumeController(resume, tmp_path, lambda _: 'synthetic-key')
    try:
        controller.start(); assert entered.wait(2)
        controller.start()  # No second plan while the first is in flight.
        assert not resume.dispatched and len(controller.threads) == 1
        release.set()
        for thread in controller.threads: thread.join(3)
        assert resume.dispatched == [(0, 'responded')]
    finally: release.set(); controller.close()
    resume = Resume(); resume.plan = 'unknown'
    controller = team_resume_runner.ResumeController(resume, tmp_path, lambda _: 'synthetic-key')
    try:
        controller.start()
        assert not resume.dispatched and not controller.threads
        assert '未確認' in controller.snapshot()['errors']['plan']
    finally: controller.close()


def test_close_during_plan_never_dispatches_workers(tmp_path):
    entered, release = threading.Event(), threading.Event()
    class Resume:
        team = 'source'; request_id = 'claim'; indices = [0]; allow_replan = True
        def snapshot(self): return dict(plan=dict(status='pending'), attempts=[], blocked=[], summary=dict(status='pending'))
        def replan(self, resolver, executor): entered.set(); assert release.wait(3)
        def dispatch(self, *args): pytest.fail('stopped controller dispatched work')
        def close(self): pass
    controller = team_resume_runner.ResumeController(Resume(), tmp_path, lambda _: 'synthetic-key')
    controller.start(); assert entered.wait(2)
    controller.close(); release.set()
    for thread in controller.threads: thread.join(3)
    assert not any(thread.is_alive() for thread in controller.threads)


def test_native_successors_serialize_before_recording_intent(tmp_path):
    entered, release = threading.Event(), threading.Event()
    class Resume:
        team = 'source'; request_id = 'claim'; indices = []
        def __init__(self): self.rows = []; self.calls = []
        def snapshot(self): return {'native_attempts': list(self.rows)}
        def dispatch_native(self, index, executor):
            self.calls.append(index); self.rows.append({'worker': index, 'status': 'unknown'})
            entered.set(); assert release.wait(3)
        def close(self): pass
    class Executor:
        cleanup_failed = False
        def close(self): pass
    resume = Resume(); controller = team_resume_runner.ResumeController(resume, tmp_path, lambda _: None, lambda _: Executor())
    errors = []
    def dispatch(index):
        try: controller._run_native(index)
        except team_resume_runner.ResumeExecutionError: errors.append(index)
    first = threading.Thread(target=dispatch, args=(1,)); first.start(); assert entered.wait(2)
    second = threading.Thread(target=dispatch, args=(2,)); second.start()
    try:
        assert resume.calls == [1]
        release.set(); first.join(3); second.join(3)
        assert resume.calls == [1] and errors == [2]
    finally: release.set(); controller.close()
