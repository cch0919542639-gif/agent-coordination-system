"""Functional checks for versioned, persisted native stop evidence."""
import sys
from pathlib import Path
import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_team_native_handoff import pair
from test_parallel_runtime import system
from test_team_recovery_store import sample
from coordination_runtime.state_controller import StateError
from web.team_native_handoff import DurableStoppedReceipt, provision_and_apply
from web.team_recovery_store import RecoveryError, TeamRecoveryStore
from web.team_resume import ResumeSession


@pytest.mark.parametrize('failure', [None, 'missing_version', 'missing_global_receipt', 'unknown_native_prompt', 'wrong_order', 'unowned'])
def test_receipt_requires_source_bound_confirmed_cleanup(pair, tmp_path, failure):
    manager, base, source, _, _ = pair
    local_dir = tmp_path / 'local'; local_dir.mkdir()
    global_dir = tmp_path / 'global'; global_dir.mkdir()
    local = TeamRecoveryStore(local_dir, lambda *args, **kwargs: None)
    shared = TeamRecoveryStore(global_dir, lambda *args, **kwargs: None)
    marker = 'a' * 32
    for store in (local, shared): store.begin_native_fence(marker)
    local.finish_native_fence(marker)
    if failure != 'missing_global_receipt': shared.finish_native_fence(marker)
    record = sample(); record['lease_version'] = 1; record['phase'] = 'stopped'; record['base_sha'] = base
    record['workers'].reverse()
    record['workers'][1].update(phase='stopped', task='native fixture task', result='', workspace_id=source.name, attempt=0)
    record['updates'] = []
    if failure != 'missing_version': record['native_fence'] = {'version': 1, 'marker': marker}
    kinds = ['spawn', 'provision', 'cleanup'] if failure == 'wrong_order' else ['provision', 'spawn', 'cleanup']
    record['operations'] = [dict(worker=1, kind=kind, status='receipt', result='') for kind in kinds]
    if failure == 'unknown_native_prompt': record['operations'].insert(2, dict(worker=1, kind='prompt', status='unknown', result=''))
    local.save('alice', 'project', record)
    resume = ResumeSession(local, 'alice', 'project', record['team_id'], 'claim', [], allow_native_handoff=True)
    try:
        proof = DurableStoppedReceipt(resume, manager, 1, shared, lambda: failure != 'unowned')
        if failure:
            with pytest.raises((StateError, RecoveryError)): proof.verify(source)
        else:
            proof.verify(source)
            target, changed = provision_and_apply(manager, source, base, proof, 3)
            assert target != source and changed == []
    finally:
        resume.close()
