"""Synthetic direct-only recovery tests; no real credentials or providers."""
import copy
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_team_recovery_store import sample
from web.team_recovery_store import TeamRecoveryStore, RecoveryError
from web.team_resume import ResumeSession, ResumeError
from web import model_team

pytestmark = pytest.mark.skipif(os.name != 'nt', reason='Windows user DPAPI and OS lease')


@pytest.fixture
def source(tmp_path):
    store = TeamRecoveryStore(tmp_path, lambda *args, **kwargs: None)
    record = sample(); record['lease_version'] = 1
    direct = copy.deepcopy(record['workers'][1]); direct.update(phase='running', task='pending direct task', result='partial')
    record['workers'].append(direct)
    store.save('alice', 'project-root-digest', record)
    return store, record


def opened(source, request='resume-1', indices=None, allow=True):
    store, record = source
    return ResumeSession(store, 'alice', 'project-root-digest', record['team_id'], request, [2] if indices is None else indices, allow_unknown_direct=allow)


def test_preserves_completed_and_blocks_unknown_native(source):
    session = opened(source)
    try:
        state = session.snapshot()
        assert state['source']['workers'][1]['result'] == 'synthetic-completed-result'
        assert state['source']['workers'][0]['result'] == 'synthetic-partial-result'
        assert state['source']['workers'][0]['phase'] == 'unknown' and state['blocked'] == [0]
        assert state['status'] == 'requires_review' and state['unfinished_updates'] == ['update-1']
        assert state['attempts'] == [{'worker':2,'status':'pending','result':''}]
        with pytest.raises(ResumeError): session.dispatch(0, lambda _: 'key', lambda *args: 'done')
    finally: session.close()


def test_no_dispatch_without_key_and_no_key_is_saved(source):
    session = opened(source); calls = []
    try:
        with pytest.raises(ResumeError): session.dispatch(2, lambda _: None, lambda *args: calls.append('sent'))
        assert session.snapshot()['attempts'][0]['status'] == 'pending' and not calls
        result = session.dispatch(2, lambda _: 'synthetic-private-key', lambda *args: 'reply synthetic-private-key')
        assert 'synthetic-private-key' not in result
        assert session.snapshot()['attempts'][0]['status'] == 'responded'
        assert b'synthetic-private-key' not in source[0].path.read_bytes()
        with pytest.raises(ResumeError): session.dispatch(2, lambda _: 'synthetic-private-key', lambda *args: calls.append('resent'))
        assert not calls
    finally: session.close()


def test_crash_after_intent_never_resends(source):
    session = opened(source)
    try:
        def uncertain(*args): raise OSError('private error')
        with pytest.raises(ResumeError, match='unconfirmed'): session.dispatch(2, lambda _: 'synthetic-key', uncertain)
        assert session.snapshot()['attempts'][0]['status'] == 'unknown'
    finally: session.close()
    claim = ResumeSession.lookup(source[0], 'alice', 'project-root-digest', source[1]['team_id'])
    assert claim['request_id'] == 'resume-1' and claim['worker_indices'] == [2]
    assert ResumeSession.lookup(source[0], 'bob', 'project-root-digest', source[1]['team_id']) is None
    session = opened(source)
    try:
        assert session.snapshot()['attempts'][0]['status'] == 'unknown'
        with pytest.raises(ResumeError): session.dispatch(2, lambda _: 'synthetic-key', lambda *args: pytest.fail('resent'))
    finally: session.close()
    with pytest.raises(ResumeError): opened(source, request='different-request')


def test_requires_retry_ack_and_rejects_legacy_or_wrong_owner(source):
    with pytest.raises(ResumeError, match='acknowledgement'): opened(source, allow=False)
    store, record = source
    with pytest.raises(ResumeError): ResumeSession(store, 'bob', 'project-root-digest', record['team_id'], 'resume', [2], True)
    with pytest.raises(ResumeError): ResumeSession(store, 'alice', 'other-root-digest', record['team_id'], 'resume', [2], True)
    legacy = copy.deepcopy(record); legacy.pop('lease_version'); legacy['team_id'] = 'legacy'
    store.save('alice', 'project-root-digest', legacy)
    with pytest.raises(ResumeError, match='lease'): ResumeSession(store, 'alice', 'project-root-digest', 'legacy', 'resume', [2], True)


def test_exclusive_lease_blocks_competing_resume(source):
    first = opened(source)
    try:
        with pytest.raises(ResumeError): opened(source)
    finally: first.close()
    again = opened(source); again.close()


def test_concurrent_sessions_have_one_durable_claim(source):
    barrier = threading.Barrier(2); attempted = threading.Barrier(2); outcomes = []
    def run(label):
        barrier.wait()
        session = None
        try:
            session = opened(source, request=label)
            outcomes.append('claimed')
        except ResumeError:
            outcomes.append('refused')
        finally:
            attempted.wait()
            if session: session.close()
    threads = [threading.Thread(target=run, args=(label,)) for label in ('first', 'second')]
    for thread in threads: thread.start()
    for thread in threads: thread.join(8)
    assert not any(thread.is_alive() for thread in threads)
    assert sorted(outcomes) == ['claimed', 'refused']


def test_snapshot_and_close_do_not_wait_for_active_dispatch(source):
    session = opened(source); entered, release = threading.Event(), threading.Event(); results = []
    def execute(*args):
        entered.set(); assert release.wait(5); return 'finished'
    def run():
        try: results.append(session.dispatch(2, lambda _: 'synthetic-key', execute))
        except Exception as exc: results.append(type(exc).__name__)
    thread = threading.Thread(target=run); thread.start()
    try:
        assert entered.wait(5)
        assert session.snapshot()['attempts'][0]['status'] == 'unknown'
        session.close()
        with pytest.raises(ResumeError): opened(source)
    finally:
        release.set(); thread.join(5)
    assert not thread.is_alive() and results == ['finished']
    again = opened(source)
    try: assert again.snapshot()['attempts'][0]['status'] == 'responded'
    finally: again.close()


def test_cross_process_crash_releases_os_lease(source):
    store, record = source
    code = '''import sys,time\nfrom web.team_recovery_store import TeamRecoveryStore\ns=TeamRecoveryStore(sys.argv[1],lambda *a,**k:None)\nlease=s.acquire_lease("alice","project-root-digest",sys.argv[2])\nprint("locked",flush=True)\ntime.sleep(20)\n'''
    process = subprocess.Popen([sys.executable, '-u', '-c', code, str(store.root), record['team_id']], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        assert process.stdout.readline().strip() == b'locked'
        with pytest.raises(ResumeError): opened(source)
    finally:
        process.kill(); process.wait(timeout=5)
    session = opened(source); session.close()


def test_initial_persistence_failure_releases_lease(tmp_path, monkeypatch):
    store = TeamRecoveryStore(tmp_path, lambda *args, **kwargs: None)
    acquired = []
    original = store.acquire_lease
    def lease(user, project, team):
        acquired.append((user, project, team))
        return original(user, project, team)
    monkeypatch.setattr(store, 'acquire_lease', lease)
    monkeypatch.setattr(store, 'save', lambda *args, **kwargs: (_ for _ in ()).throw(RecoveryError('fixture')))
    config = dict(provider='deepseek',base_url='',privacy='standard',models=['one'],key='synthetic-key')
    with pytest.raises(RecoveryError):
        model_team.ModelTeam(tmp_path, 'fixture', [config], recovery_store=store, recovery_user='alice', recovery_project='project')
    assert len(acquired) == 1
    lease = original(*acquired[0]); lease.close()


def test_original_run_keeps_lease_until_owned_agents_stopped(tmp_path, monkeypatch):
    store = TeamRecoveryStore(tmp_path, lambda *args, **kwargs: None)
    entered, release = threading.Event(), threading.Event()
    class FakeAgent:
        def __init__(self, *args, **kwargs): self.phase='ready'; self.error=None; self.response=''
        def snapshot(self): return dict(phase=self.phase,error=self.error,response=self.response,model='one')
        def prompt(self, text): self.phase='running'; entered.set()
        def close(self): release.wait(5); self.phase='stopped'
    monkeypatch.setattr(model_team, 'AgentSession', FakeAgent)
    config = dict(provider='deepseek',base_url='',privacy='standard',models=['one'],key='synthetic-key')
    team = model_team.ModelTeam(tmp_path, 'fixture', [config], recovery_store=store, recovery_user='alice', recovery_project='project')
    try:
        assert entered.wait(5)
        with pytest.raises(RecoveryError): store.acquire_lease('alice','project',team.instance_id)
        stopper = threading.Thread(target=team.close); stopper.start()
        with pytest.raises(RecoveryError): store.acquire_lease('alice','project',team.instance_id)
        release.set(); stopper.join(10); assert not stopper.is_alive()
        lease = store.acquire_lease('alice','project',team.instance_id); lease.close()
    finally:
        release.set(); team.close()


def test_agent_spawn_failure_releases_lease_after_cleanup(tmp_path, monkeypatch):
    store = TeamRecoveryStore(tmp_path, lambda *args, **kwargs: None)
    monkeypatch.setattr(model_team, 'AgentSession', lambda *args, **kwargs: (_ for _ in ()).throw(OSError('fixture')))
    config = dict(provider='deepseek',base_url='',privacy='standard',models=['one'],key='synthetic-key')
    team = model_team.ModelTeam(tmp_path, 'fixture', [config], recovery_store=store, recovery_user='alice', recovery_project='project')
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and not team.cleanup_finished: time.sleep(.02)
    assert team.snapshot()['phase'] == 'failed'
    lease = store.acquire_lease('alice','project',team.instance_id); lease.close()


@pytest.fixture
def summary_source(tmp_path):
    store = TeamRecoveryStore(tmp_path, lambda *args, **kwargs: None)
    record = sample(); record['lease_version'] = 1
    direct = copy.deepcopy(record['workers'][1]); direct.update(phase='running', task='pending text', result='partial')
    record['workers'] = [record['workers'][1], record['workers'][0], direct]
    store.save('alice', 'project-root-digest', record)
    return store, record


def test_summary_retains_missing_native_and_update_and_is_not_resent(summary_source):
    session = opened(summary_source)
    try:
        with pytest.raises(ResumeError, match='not ready'):
            session.summarize(lambda _: 'synthetic-key', lambda *args: pytest.fail('premature'))
        session.dispatch(2, lambda _: 'synthetic-key', lambda *args: 'new direct result')
        calls = []
        def execute(planner, task, prompt, key):
            calls.append((planner, task, prompt, key))
            return 'summary synthetic-key'
        result = session.summarize(lambda _: 'synthetic-key', execute)
        assert result == 'summary [已隱藏憑證]'
        assert 'synthetic-completed-result' in calls[0][2] and 'new direct result' in calls[0][2]
        assert '工作者 2 尚未完成或狀態未知' in calls[0][2] and '1 筆任務更新尚未完成' in calls[0][2]
        state = session.snapshot()
        assert state['blocked'] == [1] and state['unfinished_updates'] == ['update-1']
        assert state['summary'] == {'status':'responded', 'result':result}
        assert b'synthetic-key' not in summary_source[0].path.read_bytes()
        with pytest.raises(ResumeError, match='already sent'):
            session.summarize(lambda _: 'synthetic-key', lambda *args: pytest.fail('resent'))
    finally: session.close()
    session = opened(summary_source)
    try: assert session.snapshot()['summary'] == {'status':'responded', 'result':'summary [已隱藏憑證]'}
    finally: session.close()


def test_unknown_summary_after_interruption_cannot_be_resent(summary_source):
    session = opened(summary_source)
    try:
        session.dispatch(2, lambda _: 'synthetic-key', lambda *args: 'new direct result')
        def uncertain(*args): raise OSError('private fixture')
        with pytest.raises(ResumeError, match='unconfirmed'):
            session.summarize(lambda _: 'synthetic-key', uncertain)
        assert session.snapshot()['summary'] == {'status':'unknown', 'result':''}
    finally: session.close()
    session = opened(summary_source)
    try:
        assert session.snapshot()['summary']['status'] == 'unknown'
        with pytest.raises(ResumeError, match='already sent'):
            session.summarize(lambda _: 'synthetic-key', lambda *args: pytest.fail('resent'))
    finally: session.close()


def test_concurrent_summary_has_one_durable_attempt(summary_source):
    session = opened(summary_source)
    entered, release = threading.Event(), threading.Event()
    outcomes = []
    try:
        session.dispatch(2, lambda _: 'synthetic-key', lambda *args: 'result')
        def execute(*args):
            entered.set(); assert release.wait(5); return 'summary'
        def first():
            try: outcomes.append(session.summarize(lambda _: 'synthetic-key', execute))
            except ResumeError: outcomes.append('failed')
        thread = threading.Thread(target=first); thread.start()
        assert entered.wait(5)
        assert session.snapshot()['summary']['status'] == 'unknown'
        with pytest.raises(ResumeError, match='already sent'):
            session.summarize(lambda _: 'synthetic-key', lambda *args: pytest.fail('resent'))
        release.set(); thread.join(5)
        assert not thread.is_alive() and outcomes == ['summary']
    finally:
        release.set(); session.close()


@pytest.fixture
def native_handoff_source(tmp_path):
    store = TeamRecoveryStore(tmp_path, lambda *args, **kwargs: None)
    record = sample(); record['lease_version'] = 1
    record['phase'] = 'stopped'; record['workers'][0]['phase'] = 'stopped'
    direct = copy.deepcopy(record['workers'][1]); direct.update(phase='failed', task='pending direct task')
    record['workers'].append(direct)
    store.save('alice', 'project-root-digest', record)
    class Manager:
        def path(self, name): return tmp_path / name
    manager = Manager()
    source = manager.path(record['workers'][0]['workspace_id']); source.mkdir()
    (source / 'existing.txt').write_text('original')
    class Agent: pass
    agent = Agent(); agent.lock = threading.Lock(); agent.closed = True
    agent.job = None; agent.cleanup_done = threading.Event(); agent.cleanup_done.set()
    agent.cleanup_failed = False; agent.workspace_deviation = False; agent.cwd = source
    return store, record, manager, agent


def test_native_handoff_receipt_survives_reattach_and_preserves_source(native_handoff_source, monkeypatch):
    store, record, manager, agent = native_handoff_source
    target = manager.path('team-' + 'b' * 24 + '-0')
    def transfer(manager, source, base, agent, index, ref):
        target.mkdir(); (target / 'existing.txt').write_text((source / 'existing.txt').read_text())
        return target, ['existing.txt']
    monkeypatch.setattr('web.team_native_handoff.provision_and_apply', transfer)
    session = ResumeSession(store, 'alice', 'project-root-digest', record['team_id'], 'resume', [2], True, True)
    try:
        assert session.handoff_native(0, manager, agent) == target.name
        assert session.snapshot()['native_handoffs'] == [dict(worker=0, status='prepared', target=target.name)]
        assert session.snapshot()['blocked'] == [0]
        with pytest.raises(ResumeError, match='already attempted'): session.handoff_native(0, manager, agent)
        assert (agent.cwd / 'existing.txt').read_text() == (target / 'existing.txt').read_text() == 'original'
    finally: session.close()
    session = ResumeSession(store, 'alice', 'project-root-digest', record['team_id'], 'resume', [2], True, True)
    try: assert session.snapshot()['native_handoffs'][0]['target'] == target.name
    finally: session.close()


def test_failed_native_handoff_retains_target_and_cannot_repeat(native_handoff_source, monkeypatch):
    from web.team_native_handoff import HandoffIncomplete
    store, record, manager, agent = native_handoff_source
    target = manager.path('team-' + 'c' * 24 + '-0')
    def transfer(*args):
        target.mkdir(); (target / 'partial.txt').write_text('partial')
        raise HandoffIncomplete(target)
    monkeypatch.setattr('web.team_native_handoff.provision_and_apply', transfer)
    session = ResumeSession(store, 'alice', 'project-root-digest', record['team_id'], 'resume', [2], True, True)
    try:
        with pytest.raises(ResumeError, match='unconfirmed'): session.handoff_native(0, manager, agent)
        assert session.snapshot()['native_handoffs'] == [dict(worker=0, status='unknown', target=target.name)]
        with pytest.raises(ResumeError, match='already attempted'): session.handoff_native(0, manager, agent)
        assert (agent.cwd / 'existing.txt').read_text() == 'original'
        assert (target / 'partial.txt').read_text() == 'partial'
    finally: session.close()


def test_native_handoff_requires_live_confirmed_stop(native_handoff_source, monkeypatch):
    store, record, manager, agent = native_handoff_source
    monkeypatch.setattr('web.team_native_handoff.provision_and_apply', lambda *args: pytest.fail('unsafe transfer'))
    session = ResumeSession(store, 'alice', 'project-root-digest', record['team_id'], 'resume', [2], True, True)
    try:
        agent.cleanup_done.clear()
        with pytest.raises(ResumeError, match='unconfirmed'): session.handoff_native(0, manager, agent)
        with pytest.raises(ResumeError, match='unconfirmed'): session.handoff_native(0, manager, None)
        assert session.snapshot()['native_handoffs'] == []
    finally: session.close()


def test_interrupted_native_work_remains_blocked(source, monkeypatch):
    monkeypatch.setattr('web.team_native_handoff.provision_and_apply', lambda *args: pytest.fail('unsafe transfer'))
    store, record = source
    session = ResumeSession(store, 'alice', 'project-root-digest', record['team_id'], 'resume', [2], True, True)
    try:
        with pytest.raises(ResumeError, match='requires review'):
            session.handoff_native(0, None, None)
        assert session.snapshot()['native_handoffs'] == []
        assert session.snapshot()['blocked'] == [0]
    finally: session.close()


def test_native_only_mode_is_durable_and_must_match(native_handoff_source):
    store, record, _, _ = native_handoff_source
    session = ResumeSession(store, 'alice', 'project-root-digest', record['team_id'], 'resume', [], True, True)
    session.close()
    claim = ResumeSession.lookup(store, 'alice', 'project-root-digest', record['team_id'])
    assert claim['allow_native_handoff'] is True and claim['worker_indices'] == []
    with pytest.raises(ResumeError):
        ResumeSession(store, 'alice', 'project-root-digest', record['team_id'], 'resume', [], True)
    session = ResumeSession(store, 'alice', 'project-root-digest', record['team_id'], 'resume', [], True, claim['allow_native_handoff'])
    try: assert session.snapshot()['blocked'] == [0, 2]
    finally: session.close()


def test_existing_direct_claim_rejects_native_mode_mismatch(source):
    session = opened(source); session.close()
    assert ResumeSession.lookup(source[0], 'alice', 'project-root-digest', source[1]['team_id'])['allow_native_handoff'] is False
    with pytest.raises(ResumeError, match='already claimed'):
        ResumeSession(source[0], 'alice', 'project-root-digest', source[1]['team_id'], 'resume-1', [2], True, True)
