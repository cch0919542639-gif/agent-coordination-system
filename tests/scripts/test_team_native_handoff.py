"""Fail closed until native worktree path confinement is verified."""
from pathlib import Path
import sys
import threading
import os
import subprocess
import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_parallel_runtime import system
from coordination_runtime.state_controller import StateError
from web.team_native_handoff import capture, apply, provision_and_apply, HandoffIncomplete
from web.team_workspace import base_revision, provision, run_id


class Agent:
    def __init__(self, path):
        self.lock = threading.RLock(); self.closed = True; self.job = None
        self.cleanup_done = threading.Event(); self.cleanup_done.set()
        self.cleanup_failed = False; self.workspace_deviation = False; self.cwd = str(path)


@pytest.fixture
def pair(system):
    parallel, _, _ = system
    manager = parallel.workspace; base = base_revision(manager)
    source = provision(manager, base, run_id(0)); target = provision(manager, base, run_id(1))
    return manager, base, source, target, Agent(source)


def test_tracked_change_cannot_be_applied_to_existing_target(pair):
    manager, base, source, target, agent = pair
    (source / 'src/task-a.txt').write_text('fixture')
    captured = capture(manager, source, base, agent)
    original = (target / 'src/task-a.txt').read_bytes()
    with pytest.raises(StateError, match='fresh target'):
        apply(manager, target, captured, agent)
    assert (target / 'src/task-a.txt').read_bytes() == original


def test_apply_fails_without_changing_target(pair):
    manager, base, source, target, agent = pair
    original = (target / 'src/task-a.txt').read_bytes()
    with pytest.raises(StateError, match='safe path confinement unverified'):
        apply(manager, target, {'files': {'src/task-a.txt': (b'bad', 0o600)}}, agent)
    assert (target / 'src/task-a.txt').read_bytes() == original


def test_transfer_new_file_via_relative_handles(pair):
    manager, base, source, target, agent = pair
    (source / 'src/new-file.txt').write_bytes(b'synthetic bytes')
    captured = capture(manager, source, base, agent)
    assert captured['files'] == {'src/new-file.txt': b'synthetic bytes'}
    assert apply(manager, target, captured, agent) == ['src/new-file.txt']
    assert (target / 'src/new-file.txt').read_bytes() == b'synthetic bytes'
    assert (source / 'src/new-file.txt').read_bytes() == b'synthetic bytes'


def test_fresh_handoff_preserves_clean_source(pair):
    manager, base, source, _, agent = pair
    target, names = provision_and_apply(manager, source, base, agent, 5)
    assert names == [] and target != source
    assert (target / 'src/task-a.txt').read_bytes() == (source / 'src/task-a.txt').read_bytes()


def test_fresh_handoff_transfers_tracked_edit_and_deletion(pair):
    manager, base, source, _, agent = pair
    (source / 'src/task-a.txt').write_bytes(b'edited')
    (source / 'src/task-b.txt').unlink()
    target, names = provision_and_apply(manager, source, base, agent, 3)
    assert names == ['src/task-a.txt', 'src/task-b.txt']
    assert (target / 'src/task-a.txt').read_bytes() == b'edited'
    assert not (target / 'src/task-b.txt').exists()
    assert (source / 'src/task-a.txt').read_bytes() == b'edited'
    assert not (source / 'src/task-b.txt').exists()


def test_fresh_handoff_transfers_new_nested_directory(pair):
    manager, base, source, _, agent = pair
    nested = source / 'src' / 'newdir' / 'child'; nested.mkdir(parents=True)
    (nested / 'result.txt').write_bytes(b'synthetic')
    target, names = provision_and_apply(manager, source, base, agent, 4)
    assert names == ['src/newdir/child/result.txt']
    assert (target / 'src/newdir/child/result.txt').read_bytes() == b'synthetic'
    assert (nested / 'result.txt').read_bytes() == b'synthetic'


def test_staged_edits_require_manual_handoff(pair):
    manager, base, source, _, agent = pair
    (source / 'src/task-a.txt').write_text('staged', encoding='utf-8')
    subprocess.run(['git', 'add', 'src/task-a.txt'], cwd=source, check=True)
    with pytest.raises(StateError, match='Staged'):
        capture(manager, source, base, agent)


def test_explicit_crlf_baseline_requires_exact_conversion(monkeypatch):
    from web import team_native_handoff as handoff
    values = {b'text':b'set', b'eol':b'crlf', b'filter':b'unspecified',
              b'working-tree-encoding':b'unspecified', b'ident':b'unspecified'}
    def attributes(root, *args):
        return b''.join(b'src/file.txt\0' + key + b'\0' + value + b'\0' for key, value in values.items())
    monkeypatch.setattr(handoff, 'git', attributes)
    assert handoff._checkout_matches('fixture', 'src/file.txt', b'one\ntwo\n', b'one\r\ntwo\r\n')
    assert not handoff._checkout_matches('fixture', 'src/file.txt', b'one\ntwo\n', b'one\r\nchanged\r\n')
    assert not handoff._checkout_matches('fixture', 'src/file.txt', b'one\r\ntwo\n', b'one\r\r\ntwo\r\n')
    values[b'filter'] = b'fixture'
    with pytest.raises(StateError, match='Special Git attributes'):
        handoff._checkout_matches('fixture', 'src/file.txt', b'one\n', b'one\r\n')


def test_autocrlf_accepts_only_exact_utf8_text_conversion(monkeypatch):
    from web import team_native_handoff as handoff
    values = {b'text':b'unspecified', b'eol':b'unspecified', b'filter':b'unspecified',
              b'working-tree-encoding':b'unspecified', b'ident':b'unspecified'}
    def attributes(root, *args):
        return b''.join(b'src/file.txt\0' + key + b'\0' + value + b'\0' for key, value in values.items())
    monkeypatch.setattr(handoff, 'git', attributes)
    monkeypatch.setattr(handoff, '_autocrlf_enabled', lambda root: True)
    assert handoff._checkout_matches('fixture', 'src/file.txt', b'one\ntwo\n', b'one\r\ntwo\r\n')
    assert not handoff._checkout_matches('fixture', 'src/file.txt', b'one\ntwo\n', b'one\r\nchanged\r\n')
    assert not handoff._checkout_matches('fixture', 'src/file.txt', b'one\x01\ntwo\n', b'one\x01\r\ntwo\r\n')
    assert not handoff._checkout_matches('fixture', 'src/file.txt', b'\xff\n', b'\xff\r\n')
    values[b'text'] = b'unset'
    assert not handoff._checkout_matches('fixture', 'src/file.txt', b'one\n', b'one\r\n')


def test_active_git_filter_is_refused_before_it_runs(system, tmp_path):
    parallel, _, _ = system
    repo, manager = parallel.root, parallel.workspace
    (repo / '.gitattributes').write_text('src/task-a.txt filter=fixture\n', encoding='utf-8')
    subprocess.run(['git', 'add', '.gitattributes'], cwd=repo, check=True, capture_output=True)
    subprocess.run(['git', 'commit', '-qm', 'fixture filter attributes'], cwd=repo, check=True, capture_output=True)
    base = base_revision(manager)
    source = provision(manager, base, run_id(0))
    (source / 'src/task-a.txt').write_bytes(b'changed')
    marker = tmp_path / 'filter-was-run'
    subprocess.run(['git', 'config', '--local', 'filter.fixture.clean', 'echo invoked > "' + str(marker) + '"'], cwd=repo, check=True)
    with pytest.raises(StateError, match='External Git filters'):
        capture(manager, source, base, Agent(source))
    assert not marker.exists()


def test_failed_fresh_handoff_reports_retained_target(pair, monkeypatch):
    from web import team_native_handoff as handoff
    manager, base, source, _, agent = pair
    (source / 'src/task-a.txt').write_bytes(b'edited')
    def refuse(*args, **kwargs): raise StateError('synthetic failure')
    monkeypatch.setattr(handoff, '_apply', refuse)
    with pytest.raises(HandoffIncomplete) as failure:
        provision_and_apply(manager, source, base, agent, 3)
    assert failure.value.target.is_dir()
    assert (source / 'src/task-a.txt').read_bytes() == b'edited'


def test_reject_hardlink_to_file_outside_source(pair, tmp_path):
    manager, base, source, target, agent = pair
    outside = tmp_path / 'outside.txt'; outside.write_bytes(b'synthetic outside')
    os.link(outside, source / 'src/linked.txt')
    with pytest.raises(StateError): capture(manager, source, base, agent)
    assert outside.read_bytes() == b'synthetic outside'


def test_parent_directory_cannot_be_renamed_while_file_handle_is_open(pair):
    from web.team_native_handoff import _Tree
    manager, base, source, target, agent = pair
    (source / 'src/new-file.txt').write_bytes(b'data')
    tree = _Tree(source)
    try:
        with tree.open('src/new-file.txt'):
            with pytest.raises(OSError): os.rename(source / 'src', source / 'src-moved')
    finally: tree.close()
    assert (source / 'src/new-file.txt').read_bytes() == b'data'


def test_reject_named_data_stream(pair):
    manager, base, source, target, agent = pair
    path = source / 'src/new-file.txt'; path.write_bytes(b'data')
    with open(str(path) + ':fixture', 'wb') as stream: stream.write(b'extra')
    with pytest.raises(StateError): capture(manager, source, base, agent)


def test_reject_empty_directory_and_special_index(pair):
    manager, base, source, target, agent = pair
    (source / 'src/new-file.txt').write_bytes(b'data')
    (source / 'src/empty').mkdir()
    with pytest.raises(StateError): capture(manager, source, base, agent)
    (source / 'src/empty').rmdir()
    subprocess.run(['git', 'update-index', '--assume-unchanged', 'src/task-a.txt'], cwd=source, check=True)
    with pytest.raises(StateError): capture(manager, source, base, agent)


def test_target_existing_file_is_never_replaced(pair):
    manager, base, source, target, agent = pair
    (source / 'src/new-file.txt').write_bytes(b'from source')
    captured = capture(manager, source, base, agent)
    (target / 'src/new-file.txt').write_bytes(b'preserve target')
    with pytest.raises(StateError): apply(manager, target, captured, agent)
    assert (target / 'src/new-file.txt').read_bytes() == b'preserve target'
