"""Adversarial synthetic tests for the cross-process resume lease."""
import hashlib
import os
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from web.team_recovery_store import TeamRecoveryStore, RecoveryError


@pytest.mark.skipif(os.name != 'nt', reason='Windows byte lock')
def test_lease_file_cannot_be_replaced_between_open_and_lock(tmp_path, monkeypatch):
    import msvcrt
    store = TeamRecoveryStore(tmp_path, lambda *args, **kwargs: None)
    owner = hashlib.sha256(b'alice').hexdigest(); project = hashlib.sha256(b'project').hexdigest()
    name = hashlib.sha256((owner + '\0' + project + '\0' + 'fixture-run').encode()).hexdigest()
    path = tmp_path / ('lease-' + name + '.lock'); displaced = tmp_path / 'displaced'
    real_lock = msvcrt.locking; replaced = []
    def race(fd, mode, count):
        if not replaced:
            replaced.append(True)
            try: os.replace(path, displaced)
            except OSError: pass
        return real_lock(fd, mode, count)
    monkeypatch.setattr(msvcrt, 'locking', race)
    first = store.acquire_lease('alice', 'project', 'fixture-run')
    try:
        with pytest.raises(RecoveryError): store.acquire_lease('alice', 'project', 'fixture-run')
    finally: first.close()


@pytest.mark.skipif(os.name != 'nt', reason='Windows byte lock')
def test_lease_parent_cannot_be_swapped_before_lock(tmp_path, monkeypatch):
    import msvcrt
    root = tmp_path / 'recovery'; root.mkdir()
    moved = tmp_path / 'old-recovery'
    store = TeamRecoveryStore(root, lambda *args, **kwargs: None)
    real_lock = msvcrt.locking; attempted = []
    def race(fd, mode, count):
        if not attempted:
            attempted.append(True)
            try:
                os.replace(root, moved)
                root.mkdir()
            except OSError: pass
        return real_lock(fd, mode, count)
    monkeypatch.setattr(msvcrt, 'locking', race)
    first = store.acquire_lease('alice', 'project', 'fixture-run')
    try:
        with pytest.raises(RecoveryError): store.acquire_lease('alice', 'project', 'fixture-run')
    finally: first.close()
