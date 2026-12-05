from pathlib import Path
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from web.team_resume_runner import ResumeController, ResumeExecutionError
import pytest


def test_auto_handoff_serializes_and_stops_on_unknown(tmp_path):
    class Resume:
        indices = []
        allow_replan = True
        def __init__(self): self.handoffs = []; self.attempts = []; self.calls = []
        def snapshot(self):
            return {'source': {'workers': [
                {'kind': 'opencode', 'phase': 'paused', 'attempt': 0, 'task': 'one'},
                {'kind': 'opencode', 'phase': 'paused', 'attempt': 0, 'task': 'two'},
                {'kind': 'opencode', 'phase': 'paused', 'attempt': 1, 'task': 'unsafe'},
            ], 'operations': []}, 'attempts': [], 'native_handoffs': self.handoffs[:],
                'native_attempts': self.attempts[:], 'summary': {'status': 'pending'}}
        def handoff_native(self, index, *args):
            self.calls.append(('handoff', index)); self.handoffs.append({'worker': index, 'status': 'prepared'})
        def dispatch_native(self, index, executor):
            self.calls.append(('run', index)); self.attempts.append({'worker': index, 'status': 'unknown'})
    resume = Resume()
    controller = ResumeController(resume, tmp_path, lambda _: None, lambda _: object())
    controller.auto_handoff_factory = lambda index: (None, None, 'HEAD')
    controller._summarize = lambda: None
    controller._start_work(resume.snapshot())
    for thread in controller.threads: thread.join(5)
    assert resume.calls == [('handoff', 0), ('run', 0)]
    assert not any(thread.is_alive() for thread in controller.threads)


def test_reattach_continues_unsent_worker_and_excludes_manual_race(tmp_path):
    entered, release = threading.Event(), threading.Event()
    class Resume:
        indices = []; allow_replan = True
        def __init__(self):
            self.handoffs = [{'worker': 0, 'status': 'prepared'}]
            self.attempts = [{'worker': 0, 'status': 'responded'}]
            self.calls = []
        def snapshot(self):
            workers = [{'kind': 'opencode', 'phase': 'paused', 'attempt': 0, 'task': 'task'} for _ in range(2)]
            return {'source': {'workers': workers, 'operations': []}, 'attempts': [],
                    'native_handoffs': self.handoffs[:], 'native_attempts': self.attempts[:]}
        def handoff_native(self, index, *args):
            self.calls.append(('handoff', index)); entered.set(); assert release.wait(5)
            self.handoffs.append({'worker': index, 'status': 'prepared'})
        def dispatch_native(self, index, executor):
            self.calls.append(('run', index)); self.attempts.append({'worker': index, 'status': 'responded'})
    resume = Resume()
    controller = ResumeController(resume, tmp_path, lambda _: None, lambda _: object())
    controller.auto_handoff_factory = lambda index: (None, None, 'HEAD')
    controller._summarize = lambda: None
    controller._start_work(resume.snapshot())
    assert entered.wait(3)
    with pytest.raises(ResumeExecutionError): controller.prepare_native(1, None, None, 'HEAD')
    release.set()
    for thread in controller.threads: thread.join(5)
    assert resume.calls == [('handoff', 1), ('run', 1)]
