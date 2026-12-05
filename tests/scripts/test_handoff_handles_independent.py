"""Adversarial Windows handoff tests using synthetic worktrees only."""
import os
from pathlib import Path
import sys
import threading
from contextlib import contextmanager
import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_parallel_runtime import system
from coordination_runtime.state_controller import StateError
from web.team_workspace import base_revision, provision, run_id
from web import team_native_handoff as handoff


class Agent:
    def __init__(self, path):
        self.lock = threading.RLock(); self.closed = True; self.job = None
        self.cleanup_done = threading.Event(); self.cleanup_done.set()
        self.cleanup_failed = False; self.workspace_deviation = False; self.cwd = str(path)


@pytest.fixture
def pair(system):
    parallel, _, _ = system; manager = parallel.workspace; base = base_revision(manager)
    source = provision(manager, base, run_id(0)); target = provision(manager, base, run_id(1))
    return manager, base, source, target, Agent(source)


@pytest.mark.skipif(os.name != 'nt', reason='Windows handle confinement')
def test_open_source_handle_blocks_hardlink_and_parent_swap(pair, tmp_path, monkeypatch):
    manager, base, source, target, agent = pair
    path = source / 'src' / 'new.txt'; path.write_bytes(b'synthetic-source')
    external = tmp_path / 'sentinel'; external.write_bytes(b'external-secret-fixture')
    link = tmp_path / 'swap'; os.link(external, link)
    identity = path.stat().st_ino
    original_info = handoff._info; denied = []
    def inject(k, handle, directory):
        info = original_info(k, handle, directory)
        if not directory and (info.index_high << 32 | info.index_low) == identity and not denied:
            for src, dest in ((link, path), (source / 'src', source / 'src-moved')):
                try: os.replace(src, dest)
                except OSError: denied.append(True)
                else: pytest.fail('open source or parent handle permitted path replacement')
        return info
    monkeypatch.setattr(handoff, '_info', inject)
    captured = handoff.capture(manager, source, base, agent)
    assert len(denied) == 2 and captured['files']['src/new.txt'] == b'synthetic-source'
    assert external.read_bytes() == b'external-secret-fixture'


@pytest.mark.skipif(os.name != 'nt', reason='Windows handle confinement')
def test_target_race_never_overwrites_unexpected_content(pair, monkeypatch):
    manager, base, source, target, agent = pair
    (source / 'src' / 'new.txt').write_bytes(b'synthetic-source')
    captured = handoff.capture(manager, source, base, agent)
    other = target / 'src' / 'new.txt'; original = handoff._child; inserted = []
    def inject(k, n, parent, component, directory, create=False, edit=False):
        if create and component == 'new.txt' and not inserted:
            other.write_bytes(b'other-writer-data'); inserted.append(True)
        return original(k, n, parent, component, directory, create=create, edit=edit)
    monkeypatch.setattr(handoff, '_child', inject)
    with pytest.raises(StateError): handoff.apply(manager, target, captured, agent)
    assert inserted and other.read_bytes() == b'other-writer-data'


@pytest.mark.skipif(os.name != 'nt', reason='Windows handle confinement')
def test_source_file_swap_between_scan_and_open_never_reads_external(pair, tmp_path, monkeypatch):
    manager, base, source, target, agent = pair
    path = source / 'src' / 'new.txt'; path.write_bytes(b'synthetic-source')
    outside = tmp_path / 'sentinel'; outside.write_bytes(b'external-secret-fixture')
    saved = tmp_path / 'saved'; original_scan = handoff._scan; original_open = handoff._Tree.open
    swapped = []
    def swap_after_scan(tree):
        result = original_scan(tree)
        if not swapped:
            os.replace(path, saved); os.replace(outside, path); swapped.append(True)
        return result
    @contextmanager
    def restore_after_open(tree, name, create=False):
        with original_open(tree, name, create=create) as handle:
            yield handle
        if swapped and name == 'src/new.txt' and not create:
            os.replace(path, outside); os.replace(saved, path)
    monkeypatch.setattr(handoff, '_scan', swap_after_scan)
    monkeypatch.setattr(handoff._Tree, 'open', restore_after_open)
    try:
        try: result = handoff.capture(manager, source, base, agent)
        except StateError: return
        assert result['files']['src/new.txt'] != b'external-secret-fixture', 'external content crossed the boundary'
    finally:
        if saved.exists():
            if path.exists(): os.replace(path, outside)
            os.replace(saved, path)
