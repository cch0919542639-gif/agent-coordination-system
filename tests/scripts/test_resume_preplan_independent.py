"""Independent pre-plan interruption recovery checks, synthetic data only."""
import copy
import os
from pathlib import Path
import sys

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_team_recovery_store import sample
from web.team_recovery_store import TeamRecoveryStore
from web.team_resume import ResumeError, ResumeSession
from web.team_resume_runner import ResumeController

pytestmark = pytest.mark.skipif(os.name != 'nt', reason='Windows user DPAPI and OS lease')


def test_preplan_paused_update_recovers_once_without_claiming_workers(tmp_path):
    store = TeamRecoveryStore(tmp_path, lambda *args, **kwargs: None)
    record = sample(); record.update(lease_version=1, phase='stopped', summary='')
    planner = copy.deepcopy(record['workers'][1])
    native = copy.deepcopy(record['workers'][0])
    for worker in (planner, native):
        worker.update(phase='paused', task='', result='', attempt=0)
    record['workers'] = [planner, native]
    record['updates'] = [dict(id='queued-1', status='paused', text='請補充一項驗收條件', result='')]
    store.save('fixture-user', 'fixture-project', record)
    args = (store, 'fixture-user', 'fixture-project', record['team_id'], 'claim', [])
    with pytest.raises(ResumeError): ResumeSession(*args, allow_native_handoff=False)
    session = ResumeSession(*args, allow_native_handoff=True)
    try:
        state = session.snapshot()
        assert state['blocked'] == [0, 1]
        assert [u['id'] for u in state['update_attempts']] == ['queued-1']
        prompts = []
        session.dispatch_update('queued-1', lambda _: 'synthetic-key', lambda worker, task, prompt, key: prompts.append(prompt) or 'synthetic text response')
        assert len(prompts) == 1 and '尚未完成' in prompts[0]
        assert session.snapshot()['update_attempts'][0]['status'] == 'responded'
    finally: session.close()
    session = ResumeSession(*args, allow_native_handoff=True)
    try:
        with pytest.raises(ResumeError):
            session.dispatch_update('queued-1', lambda _: 'synthetic-key', lambda *args: pytest.fail('resent'))
        assert session.snapshot()['blocked'] == [0, 1]
    finally: session.close()


def test_preplan_unknown_update_remains_ineligible(tmp_path):
    store = TeamRecoveryStore(tmp_path, lambda *args, **kwargs: None)
    record = sample(); record.update(lease_version=1, phase='stopped', summary='')
    record['workers'].reverse()
    for worker in record['workers']: worker.update(phase='paused', task='', result='', attempt=0)
    record['updates'] = [dict(id='unknown-1', status='unknown', text='possibly sent', result='')]
    store.save('fixture-user', 'fixture-project', record)
    with pytest.raises(ResumeError):
        ResumeSession(store, 'fixture-user', 'fixture-project', record['team_id'], 'claim', [])


@pytest.mark.parametrize('case', ['earlier-unknown', 'targeted', 'partially-planned'])
def test_preplan_exceptions_do_not_consume_claim(tmp_path, case):
    store = TeamRecoveryStore(tmp_path, lambda *args, **kwargs: None)
    record = sample(); record.update(lease_version=1, phase='stopped', summary='')
    record['workers'].reverse()
    for worker in record['workers']: worker.update(phase='paused', task='', result='', attempt=0)
    record['updates'] = [dict(id='candidate', status='paused', text='test update', result='')]
    if case == 'earlier-unknown':
        record['updates'].insert(0, dict(id='unknown', status='unknown', text='possibly sent', result=''))
    elif case == 'targeted': record['updates'][0]['target'] = 1
    else: record['workers'][1]['task'] = 'already assigned native task'
    store.save('fixture-user', 'fixture-project', record)
    with pytest.raises(ResumeError):
        ResumeSession(store, 'fixture-user', 'fixture-project', record['team_id'], 'claim', [], allow_native_handoff=True)
    assert ResumeSession.lookup(store, 'fixture-user', 'fixture-project', record['team_id']) is None


def test_preplan_controller_updates_without_summarizing_or_running_workers(tmp_path):
    store = TeamRecoveryStore(tmp_path, lambda *args, **kwargs: None)
    record = sample(); record.update(lease_version=1, phase='stopped', summary='')
    record['workers'].reverse()
    for worker in record['workers']: worker.update(phase='paused', task='', result='', attempt=0)
    record['updates'] = [dict(id='queued-1', status='paused', text='add criteria', result='')]
    store.save('fixture-user', 'fixture-project', record)
    session = ResumeSession(store, 'fixture-user', 'fixture-project', record['team_id'], 'claim', [], allow_native_handoff=True)
    controller = ResumeController(session, Path('.'), lambda _: 'synthetic-key')
    calls = []
    class Executor:
        cleanup_failed = False
        failure_detail = None
        def __call__(self, worker, task, prompt, key): calls.append(prompt); return 'synthetic result'
        def close(self): pass
    controller.update_executor = Executor()
    try:
        controller.start()
        for thread in controller.threads: thread.join(3)
        state = controller.snapshot()
        assert len(calls) == 1 and state['blocked'] == [0, 1]
        assert state['summary']['status'] == 'pending'
        assert state['update_attempts'][0]['status'] == 'responded'
        assert state['attempts'] == []
    finally: controller.close()
