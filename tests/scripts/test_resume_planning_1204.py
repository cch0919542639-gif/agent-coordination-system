"""Synthetic planning recovery; no live credentials or native programs."""
import copy
import json
import os
from pathlib import Path
import sqlite3
import sys
import threading

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_team_recovery_store import sample
from web.team_recovery_store import TeamRecoveryStore, _crypt
from web.team_resume import ResumeError, ResumeSession

pytestmark = pytest.mark.skipif(os.name != 'nt', reason='Windows DPAPI and OS lease')


@pytest.fixture
def source(tmp_path):
    store = TeamRecoveryStore(tmp_path, lambda *args, **kwargs: None)
    record = sample(); record.update(lease_version=1, phase='stopped', summary='')
    record['workers'].reverse()
    for worker in record['workers']: worker.update(phase='paused', task='', result='', attempt=0)
    record['workers'][0].update(phase='unknown', attempt=1)
    record['operations'] = [dict(kind='prompt', worker=0, status='unknown', result='')]
    record['updates'] = []
    store.save('fixture-user', 'fixture-project', record)
    return store, record


def open_session(source, **kwargs):
    store, record = source
    return ResumeSession(store, 'fixture-user', 'fixture-project', record['team_id'], 'claim', [0],
                         allow_native_handoff=True, allow_replan=True, **kwargs)


def test_replan_receipt_is_durable_and_drives_workers_and_summary(source):
    store, record = source
    session = open_session(source)
    try:
        assert session.snapshot()['plan']['status'] == 'pending'
        with pytest.raises(ResumeError): session.dispatch(0, lambda _: 'synthetic-key', lambda *args: pytest.fail('too early'))
        calls = []
        def plan(worker, task, prompt, key):
            calls.append((task, prompt))
            assert session.snapshot()['plan']['status'] == 'unknown'
            return json.dumps(['direct work', 'native work'])
        assert session.replan(lambda _: 'synthetic-key', plan) == ['direct work', 'native work']
        assert session.snapshot()['source']['workers'][1]['task'] == 'native work'
        assert store.load('fixture-user', 'fixture-project', record['team_id'])['workers'][1]['task'] == ''
        seen = []
        session.dispatch(0, lambda _: 'synthetic-key', lambda worker, task, subtask, key: seen.append(subtask) or 'direct result')
        target = 'team-' + 'b' * 24 + '-1'
        payload = _crypt(target.encode('ascii'), session._handoff_entropy(1))
        with sqlite3.connect(store.path) as db:
            db.execute("INSERT INTO team_resume_handoffs VALUES(?,?,?,?,'receipt',?)", (session.owner,session.project_key,session.team,1,payload))
        class Native:
            cleanup_failed = False
            cleanup_done = threading.Event()
            def __call__(self, worker, task, subtask, workspace):
                seen.append(subtask); self.cleanup_done.set(); return 'native result'
        session.dispatch_native(1, Native())
        summary = []
        session.summarize(lambda _: 'synthetic-key', lambda worker, task, prompt, key: summary.append(prompt) or 'summary')
        assert seen == ['direct work', 'native work']
        assert 'direct result' in summary[0] and 'native result' in summary[0]
        assert b'direct work' not in store.path.read_bytes()
        assert len(calls) == 1
    finally: session.close()
    session = open_session(source)
    try:
        assert session.snapshot()['plan']['tasks'] == ['direct work', 'native work']
        with pytest.raises(ResumeError): session.replan(lambda _: 'synthetic-key', lambda *args: pytest.fail('resent'))
    finally: session.close()


def test_lost_or_invalid_plan_is_unknown_and_never_resent(source):
    session = open_session(source)
    try:
        with pytest.raises(ResumeError): session.replan(lambda _: 'synthetic-key', lambda *args: 'invalid json')
        assert session.snapshot()['plan']['status'] == 'unknown'
    finally: session.close()
    session = open_session(source)
    try:
        with pytest.raises(ResumeError): session.replan(lambda _: 'synthetic-key', lambda *args: pytest.fail('resent'))
        with pytest.raises(ResumeError): session.dispatch(0, lambda _: 'synthetic-key', lambda *args: pytest.fail('dispatched'))
    finally: session.close()


@pytest.mark.parametrize('case', ['no-ack', 'partial-plan', 'native-prompt', 'native-attempt', 'extra-plan', 'changed-claim'])
def test_replan_requires_explicit_mode_and_preserves_claim(source, case):
    store, record = source
    if case == 'changed-claim':
        # An older update-only claim must never be converted to a replan claim.
        record = copy.deepcopy(record); record['revision'] = 2
        record['updates'] = [dict(id='queued', status='paused', text='test update', result='')]
        store.save('fixture-user', 'fixture-project', record, expected_revision=1)
        prior = ResumeSession(store, 'fixture-user', 'fixture-project', record['team_id'], 'existing', [], allow_native_handoff=True)
        prior.close()
    elif case in ('partial-plan', 'native-prompt', 'native-attempt', 'extra-plan'):
        record = copy.deepcopy(record); record['revision'] = 2
        if case == 'partial-plan': record['workers'][0]['task'] = 'already planned'
        elif case == 'native-prompt': record['operations'].append(dict(kind='prompt', worker=1, status='receipt', result=''))
        elif case == 'native-attempt': record['workers'][1]['attempt'] = 1
        else: record['operations'].append(dict(kind='prompt', worker=0, status='receipt', result=''))
        store.save('fixture-user', 'fixture-project', record, expected_revision=1)
    with pytest.raises(ResumeError):
        if case == 'no-ack': ResumeSession(store, 'fixture-user', 'fixture-project', record['team_id'], 'claim', [0], allow_native_handoff=True)
        else: ResumeSession(store, 'fixture-user', 'fixture-project', record['team_id'], 'existing' if case == 'changed-claim' else 'claim', [0], allow_native_handoff=True, allow_replan=True)
