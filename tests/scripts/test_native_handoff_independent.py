"""Verify tracked changes cannot overwrite an existing target worktree."""
from pathlib import Path
import sys
import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_parallel_runtime import system
from test_team_native_handoff import pair
from coordination_runtime.state_controller import StateError
from web import team_native_handoff as handoff


def test_stopped_agent_cannot_apply_tracked_change_to_existing_target(pair):
    manager, base, source, target, agent = pair
    file = source / 'src/task-a.txt'; file.write_text('synthetic modified content')
    before = (target / 'src/task-a.txt').read_bytes()
    captured = handoff.capture(manager, source, base, agent)
    with pytest.raises(StateError, match='fresh target'):
        handoff.apply(manager, target, captured, agent)
    assert file.read_text() == 'synthetic modified content'
    assert (target / 'src/task-a.txt').read_bytes() == before
