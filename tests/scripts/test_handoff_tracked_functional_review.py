"""Independent ordinary-function checks on synthetic Git worktrees."""
from pathlib import Path
import subprocess
import sys

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_parallel_runtime import system
from test_team_native_handoff import pair
from coordination_runtime.state_controller import StateError
from web.team_native_handoff import HandoffIncomplete, provision_and_apply, capture, apply
from web.team_workspace import base_revision, provision, run_id
from test_team_native_handoff import Agent


def test_fresh_handoff_preserves_source_for_edits_deletes_and_additions(pair):
    manager, base, source, existing, agent = pair
    (source / 'src/task-a.txt').write_bytes(b'synthetic revised bytes')
    (source / 'src/task-b.txt').unlink()
    (source / 'src/new.txt').write_bytes(b'synthetic new bytes')
    target, names = provision_and_apply(manager, source, base, agent, 4)
    assert target != source and target != existing
    assert names == ['src/new.txt','src/task-a.txt','src/task-b.txt']
    assert (target/'src/task-a.txt').read_bytes() == b'synthetic revised bytes'
    assert not (target/'src/task-b.txt').exists()
    assert (target/'src/new.txt').read_bytes() == b'synthetic new bytes'
    assert (source/'src/task-a.txt').read_bytes() == b'synthetic revised bytes'
    assert not (source/'src/task-b.txt').exists()
    assert (source/'src/new.txt').read_bytes() == b'synthetic new bytes'


def test_fresh_handoff_creates_nested_directories_for_new_file(pair):
    manager, base, source, _, agent = pair
    directory = source / 'src' / 'new' / 'nested'
    directory.mkdir(parents=True)
    (directory / 'new.txt').write_bytes(b'nested synthetic content')
    target, names = provision_and_apply(manager, source, base, agent, 4)
    assert names == ['src/new/nested/new.txt']
    assert (target / names[0]).read_bytes() == b'nested synthetic content'
    assert (source / names[0]).read_bytes() == b'nested synthetic content'


def test_existing_dirty_target_is_preserved(pair):
    manager, base, source, target, agent = pair
    (source/'src/task-a.txt').write_bytes(b'source work')
    (target/'src/task-a.txt').write_bytes(b'existing target work')
    payload = capture(manager, source, base, agent)
    with pytest.raises(StateError): apply(manager, target, payload, agent)
    assert (target/'src/task-a.txt').read_bytes() == b'existing target work'
    assert (source/'src/task-a.txt').read_bytes() == b'source work'


def test_failed_apply_preserves_new_target_and_source(pair, monkeypatch):
    from web import team_native_handoff as handoff
    manager, base, source, _, agent = pair
    (source/'src/task-a.txt').write_bytes(b'source work')
    def partial(manager, target, handoff_data, agent, fresh):
        assert fresh
        (target/'src/task-a.txt').write_bytes(b'partial target work')
        raise StateError('fixture failure')
    monkeypatch.setattr(handoff, '_apply', partial)
    with pytest.raises(HandoffIncomplete) as failure:
        provision_and_apply(manager, source, base, agent, 4)
    assert (failure.value.target/'src/task-a.txt').read_bytes() == b'partial target work'
    assert (source/'src/task-a.txt').read_bytes() == b'source work'


def test_tracked_text_with_git_crlf_checkout_can_be_handed_off(system):
    parallel, _, _ = system
    repo, manager = parallel.root, parallel.workspace
    (repo/'.gitattributes').write_text('src/task-a.txt text eol=crlf\n', encoding='utf-8')
    (repo/'src/task-a.txt').write_bytes(b'first\nsecond\n')
    subprocess.run(['git','add','.gitattributes','src/task-a.txt'], cwd=repo, check=True, capture_output=True)
    subprocess.run(['git','commit','-qm','fixture CRLF checkout'], cwd=repo, check=True, capture_output=True)
    base = base_revision(manager)
    source = provision(manager, base, run_id(0))
    assert (source/'src/task-a.txt').read_bytes() == b'first\r\nsecond\r\n'
    (source/'src/task-a.txt').write_bytes(b'edited\r\nsecond\r\n')
    target, _ = provision_and_apply(manager, source, base, Agent(source), 4)
    assert (target/'src/task-a.txt').read_bytes() == b'edited\r\nsecond\r\n'


def test_tracked_text_with_core_autocrlf_can_be_handed_off(system):
    parallel, _, _ = system
    repo, manager = parallel.root, parallel.workspace
    subprocess.run(['git','config','core.autocrlf','true'], cwd=repo, check=True, capture_output=True)
    (repo/'src/task-a.txt').write_bytes(b'first\nsecond\n')
    subprocess.run(['git','add','src/task-a.txt'], cwd=repo, check=True, capture_output=True)
    subprocess.run(['git','commit','-qm','fixture autocrlf'], cwd=repo, check=True, capture_output=True)
    base = base_revision(manager)
    source = provision(manager, base, run_id(0))
    assert (source/'src/task-a.txt').read_bytes() == b'first\r\nsecond\r\n'
    (source/'src/task-a.txt').write_bytes(b'edited\r\nsecond\r\n')
    target, _ = provision_and_apply(manager, source, base, Agent(source), 4)
    assert (target/'src/task-a.txt').read_bytes() == b'edited\r\nsecond\r\n'
