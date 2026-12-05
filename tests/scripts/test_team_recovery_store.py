"""Synthetic DPAPI recovery snapshots; no real model or credential data."""
import copy
import os
from pathlib import Path
import sqlite3
import sys
import threading

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from web.team_recovery_store import RecoveryError, TeamRecoveryStore

pytestmark = pytest.mark.skipif(os.name != 'nt', reason='Windows user DPAPI')


@pytest.fixture
def store(tmp_path, monkeypatch):
    return TeamRecoveryStore(tmp_path, lambda *args, **kwargs: None)


def sample():
    return dict(team_id='team_fixture', revision=1, phase='running', task='synthetic-task-content',
                summary='synthetic-summary', base_sha='a'*40,
                workers=[dict(kind='opencode', provider='opencode', base_url='', privacy='', model='fake-model', phase='running',
                              task='synthetic-worker-task', result='synthetic-partial-result', workspace_id='team-'+'a'*24+'-1', attempt=1, error_code=None),
                         dict(kind='direct', provider='deepseek', base_url='', privacy='standard', model='fake-model', phase='done',
                              task='synthetic-direct-task', result='synthetic-completed-result', workspace_id=None, attempt=1, error_code=None)],
                updates=[dict(id='update-1', status='running', text='synthetic-update', result='')])


def test_encrypted_roundtrip_scope_and_interrupted_state(store):
    record = sample(); store.save('alice','project',record)
    restored = store.load('alice','project',record['team_id'])
    assert restored['phase'] == 'interrupted' and restored['workers'][0]['phase'] == 'unknown'
    assert restored['workers'][1]['phase'] == 'done' and restored['updates'][0]['status'] == 'unknown'
    assert restored['task'] == record['task'] and restored['workers'][0]['result'] == 'synthetic-partial-result'
    assert store.load('bob','project',record['team_id']) is None and store.load('alice','other',record['team_id']) is None
    assert store.list_ids('alice','project') == ['team_fixture'] and store.list_ids('bob','project') == []
    raw = store.path.read_bytes()
    assert b'synthetic-task-content' not in raw and b'synthetic-partial-result' not in raw


@pytest.mark.parametrize('key', ['api_key', 'key', 'token', 'credential', 'error'])
def test_extra_potentially_sensitive_fields_rejected(store, key):
    for position in ('root', 'worker', 'update'):
        record = sample()
        container = record if position == 'root' else record['workers'][0] if position == 'worker' else record['updates'][0]
        container[key] = 'synthetic-secret'
        with pytest.raises(RecoveryError): store.save('alice', 'project', record)


def test_compare_and_swap_is_atomic_under_competing_saves(store):
    record = sample(); store.save('alice','project',record)
    barrier = threading.Barrier(2); outcomes = []
    def writer(text):
        changed = copy.deepcopy(record); changed.update(revision=2, task=text)
        barrier.wait()
        try: store.save('alice','project',changed,expected_revision=1); outcomes.append('saved')
        except RecoveryError: outcomes.append('conflict')
    threads = [threading.Thread(target=writer,args=(value,)) for value in ('first','second')]
    for thread in threads: thread.start()
    for thread in threads: thread.join(5)
    assert sorted(outcomes) == ['conflict','saved']
    assert store.load('alice','project',record['team_id'])['revision'] == 2


def test_ciphertext_tampering_fails_closed(store):
    record = sample(); store.save('alice','project',record)
    with sqlite3.connect(store.path) as db:
        data = bytearray(db.execute('SELECT payload FROM teams').fetchone()[0]); data[len(data)//2] ^= 1
        db.execute('UPDATE teams SET payload=?', (bytes(data),))
    with pytest.raises(RecoveryError): store.load('alice','project',record['team_id'])


def test_storage_privacy_must_be_verified(tmp_path, monkeypatch):
    def refuse(*args, **kwargs): raise ValueError('private check failed')
    with pytest.raises(RecoveryError): TeamRecoveryStore(tmp_path, refuse)
    assert not (tmp_path / 'team-recovery.sqlite3').exists()


def test_restore_privacy_and_reject_endpoint_credentials(store):
    record = sample()
    record['workers'][1].update(provider='openrouter', privacy='zdr')
    store.save('alice','project',record)
    assert store.load('alice','project',record['team_id'])['workers'][1]['privacy'] == 'zdr'
    record['revision'] = 2
    record['workers'][1].update(provider='custom', privacy='standard', base_url='https://secret@example.test/v1')
    with pytest.raises(RecoveryError): store.save('alice','project',record,expected_revision=1)


def test_scope_entropy_prevents_moving_payload_between_owners(store):
    record = sample(); store.save('alice','project',record)
    second = copy.deepcopy(record); second['team_id'] = 'second-team'
    store.save('bob','project',second)
    with sqlite3.connect(store.path) as db:
        first = db.execute('SELECT payload FROM teams WHERE team=?', ('team_fixture',)).fetchone()[0]
        db.execute('UPDATE teams SET payload=? WHERE team=?', (first, 'second-team'))
    with pytest.raises(RecoveryError): store.load('bob','project','second-team')


def test_history_page_is_bounded_and_discloses_truncation(store):
    import hashlib
    owner = hashlib.sha256(b'alice').hexdigest(); project = hashlib.sha256(b'project').hexdigest()
    with sqlite3.connect(store.path) as db:
        db.executemany('INSERT INTO teams VALUES(?,?,?,?,?)', [(owner, project, f'fixture-{i}', 1, b'fixture') for i in range(101)])
    ids, truncated = store.list_page('alice','project')
    assert len(ids) == 100 and truncated and ids[0] == 'fixture-100'
