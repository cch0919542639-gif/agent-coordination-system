"""Independent synthetic checks for queued native recovery."""
from pathlib import Path
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from web.team_resume_runner import ResumeController


def test_close_while_native_successor_waits_never_dispatches_it(tmp_path):
    entered, release, second_started = threading.Event(), threading.Event(), threading.Event()
    class Resume:
        team = 'source'; request_id = 'claim'; indices = []
        def __init__(self): self.calls = []
        def snapshot(self): return {'native_attempts': []}
        def dispatch_native(self, index, executor):
            self.calls.append(index)
            entered.set()
            assert release.wait(5)
        def close(self): pass
    class Executor:
        cleanup_failed = False
        def close(self): release.set()
    resume = Resume()
    controller = ResumeController(resume, tmp_path, lambda _: None, lambda _: Executor())
    first = threading.Thread(target=controller._run_native, args=(1,))
    def second_run():
        second_started.set()
        controller._run_native(2)
    second = threading.Thread(target=second_run)
    first.start()
    assert entered.wait(2)
    second.start()
    assert second_started.wait(2)
    controller.close()
    first.join(3); second.join(3)
    assert not first.is_alive() and not second.is_alive()
    assert resume.calls == [1]
