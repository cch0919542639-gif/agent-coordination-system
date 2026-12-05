"""Independent synthetic cleanup failure regression."""
from pathlib import Path
import sys
import threading

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from web import team_resume_runner


def test_planning_executor_close_exception_fences_followup_work(tmp_path, monkeypatch):
    class FakeAgent:
        def __init__(self, kind, cwd, direct_config):
            self.cleanup_done = threading.Event()
            self.cleanup_failed = False
            self.response = ''
        def snapshot(self): return dict(phase='ready', error=None, response=self.response)
        def prompt(self, text): self.response = '["ok"]'
        def close(self): raise RuntimeError('synthetic close failure')
    monkeypatch.setattr(team_resume_runner, 'AgentSession', FakeAgent)
    executor = team_resume_runner.DirectResumeExecutor(tmp_path, planning=True)
    worker = dict(model='test', provider='deepseek', base_url='', privacy='standard')
    with pytest.raises(Exception): executor(worker, 'task', 'subtask', 'synthetic-key')
    assert executor.cleanup_failed
