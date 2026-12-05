"""Synthetic successor receipts and mixed-team summary coordination."""
import os
import copy
from pathlib import Path
import sqlite3
import sys
import threading

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_team_recovery_store import sample
from web.team_recovery_store import TeamRecoveryStore, _crypt
from web.team_resume import ResumeError, ResumeSession
from web.team_resume_runner import ResumeController

pytestmark = pytest.mark.skipif(os.name != 'nt', reason='Windows user DPAPI and OS lease')


@pytest.fixture
def claimed(tmp_path):
    store = TeamRecoveryStore(tmp_path, lambda *args, **kwargs: None)
    record = sample(); record['lease_version'] = 1; record['phase'] = 'failed'
    record['workers'].reverse(); record['workers'][1]['phase'] = 'failed'
    record['updates'] = []
    store.save('alice', 'project', record)
    session = ResumeSession(store, 'alice', 'project', record['team_id'], 'resume', [], allow_native_handoff=True)
    target = 'team-' + 'b' * 24 + '-1'
    payload = _crypt(target.encode('ascii'), session._handoff_entropy(1))
    with sqlite3.connect(store.path) as db:
        db.execute("INSERT INTO team_resume_handoffs VALUES(?,?,?,?,'receipt',?)", (session.owner,session.project_key,session.team,1,payload))
    yield session, store, target
    session.close()


def test_native_receipt_unblocks_and_enters_summary(claimed):
    session, store, target = claimed
    assert session.snapshot()['blocked'] == [1]
    with pytest.raises(ResumeError): session.summarize(lambda _: 'synthetic-key', lambda *args: 'wrong')
    calls = []
    def execute(worker, task, subtask, workspace):
        calls.append((worker['kind'], task, subtask, workspace))
        assert session.snapshot()['native_attempts'][0]['status'] == 'unknown'
        return 'synthetic native completed'
    execute.cleanup_done = threading.Event(); execute.cleanup_done.set(); execute.cleanup_failed = False
    assert session.dispatch_native(1, execute) == 'synthetic native completed'
    assert calls[0][-1] == target
    state = session.snapshot(); assert state['blocked'] == []
    assert state['native_attempts'][0]['status'] == 'responded'
    session.summarize(lambda _: 'synthetic-key', lambda worker, task, prompt, key: prompt)
    assert 'synthetic native completed' in session.snapshot()['summary']['result']
    assert b'synthetic native completed' not in store.path.read_bytes()
    with pytest.raises(ResumeError): session.dispatch_native(1, execute)
    assert len(calls) == 1


def test_unknown_native_attempt_never_replays_after_reattach(claimed):
    session, store, _ = claimed
    with pytest.raises(ResumeError, match='unconfirmed'):
        session.dispatch_native(1, lambda *args: (_ for _ in ()).throw(RuntimeError('fixture')))
    assert session.snapshot()['native_attempts'][0]['status'] == 'unknown'
    session.close()
    with pytest.raises(ResumeError):
        ResumeSession(store, 'alice', 'project', session.team, 'resume', [], allow_native_handoff=True)
    # Simulate the OS dropping the lease when the owner process exits. The
    # durable unknown intent still prevents reattaching this source run.
    session.lease.close()
    with pytest.raises(ResumeError, match='cleanup is unconfirmed'):
        ResumeSession(store, 'alice', 'project', session.team, 'resume', [], allow_native_handoff=True)


def test_concurrent_completion_starts_one_summary():
    class FakeResume:
        team = 'source'; request_id = 'request'; indices = []; allow_native_handoff = True
        def __init__(self): self.count = 0
        def snapshot(self): return {'summary':{'status':'pending'},'blocked':[],'attempts':[]}
        def summarize(self, *args): self.count += 1
        def close(self): pass
    resume = FakeResume(); controller = ResumeController(resume, Path('.'), lambda row: None)
    barrier = threading.Barrier(2)
    def run(): barrier.wait(); controller._summarize()
    threads = [threading.Thread(target=run) for _ in range(2)]
    for thread in threads: thread.start()
    for thread in threads: thread.join(2)
    assert resume.count == 1
    controller.close()


def test_prepared_successor_requires_executor_and_can_reattach(claimed):
    session, _, target = claimed
    controller = ResumeController(session, Path('.'), lambda row: None)
    controller._summarize = lambda: None
    controller.start()
    for thread in controller.threads: thread.join(2)
    assert session.snapshot()['native_attempts'] == []
    calls = []
    class Executor:
        cleanup_failed = False
        def __init__(self): self.cleanup_done = threading.Event()
        def __call__(self, worker, task, subtask, workspace): calls.append(workspace); self.cleanup_done.set(); return 'completed'
        def close(self): pass
    controller.native_executor_factory = lambda index: Executor()
    controller.start_prepared_native(1)
    for thread in controller.threads: thread.join(2)
    assert calls == [target] and session.snapshot()['blocked'] == []
    with pytest.raises(Exception): controller.start_prepared_native(1)
    controller.close()


def test_close_retains_lease_until_native_executor_returns(claimed):
    session, store, _ = claimed
    entered, release = threading.Event(), threading.Event()
    def execute(*args): entered.set(); assert release.wait(5); execute.cleanup_done.set(); return 'completed after stop'
    execute.cleanup_failed = False; execute.cleanup_done = threading.Event()
    thread = threading.Thread(target=lambda: session.dispatch_native(1, execute)); thread.start()
    assert entered.wait(3)
    try:
        session.close()
        with pytest.raises(ResumeError):
            ResumeSession(store, 'alice', 'project', session.team, 'resume', [], allow_native_handoff=True)
    finally:
        release.set(); thread.join(5)
    assert not thread.is_alive()
    again = ResumeSession(store, 'alice', 'project', session.team, 'resume', [], allow_native_handoff=True)
    try: assert again.snapshot()['native_attempts'][0]['status'] == 'responded'
    finally: again.close()


@pytest.mark.parametrize('failed,done', [(True, True), (False, False)])
def test_missing_or_failed_cleanup_never_confirms_native_work(claimed, failed, done):
    session, _, _ = claimed
    def execute(*args): return 'unverified completion'
    execute.cleanup_failed = failed; execute.cleanup_done = threading.Event()
    if done: execute.cleanup_done.set()
    with pytest.raises(ResumeError, match='unconfirmed'): session.dispatch_native(1, execute)
    state = session.snapshot()
    assert state['native_attempts'][0]['status'] == 'unknown' and state['blocked'] == [1]
    assert session.cleanup_uncertain
    session.close()
    with pytest.raises(ResumeError):
        ResumeSession(session.store, 'alice', 'project', session.team, 'resume', [], allow_native_handoff=True)


def test_close_continues_after_executor_exception():
    class FakeResume:
        team = 'source'; request_id = 'request'; indices = []
        def __init__(self): self.closed = False
        def close(self): self.closed = True
    class BadExecutor:
        cleanup_failed = False
        def close(self): raise RuntimeError('fixture')
    resume = FakeResume(); controller = ResumeController(resume, Path('.'), lambda row: None)
    controller.native_executors[1] = BadExecutor()
    controller.close()
    assert resume.closed and controller.snapshot()['cleanup_failed']


def test_failed_but_cleaned_executor_can_reattach_without_replay(claimed):
    session, store, _ = claimed
    def execute(*args): raise RuntimeError('synthetic provider quota')
    execute.cleanup_failed = False; execute.cleanup_done = threading.Event(); execute.cleanup_done.set()
    with pytest.raises(ResumeError, match='unconfirmed'): session.dispatch_native(1, execute)
    assert not session.cleanup_uncertain and session.snapshot()['native_attempts'][0]['status'] == 'unknown'
    session.close()
    again = ResumeSession(store, 'alice', 'project', session.team, 'resume', [], allow_native_handoff=True)
    try:
        assert again.snapshot()['blocked'] == [1]
        with pytest.raises(ResumeError): again.dispatch_native(1, execute)
    finally: again.close()


@pytest.mark.parametrize('first', ['native', 'direct'])
def test_mixed_workers_finish_in_either_order_before_summary(tmp_path, first):
    store = TeamRecoveryStore(tmp_path, lambda *args, **kwargs: None)
    record = sample(); record['lease_version'] = 1; record['phase'] = 'failed'
    record['workers'].reverse(); record['workers'][1]['phase'] = 'failed'
    pending = copy.deepcopy(record['workers'][0]); pending.update(phase='failed', result='', task='pending direct')
    record['workers'].append(pending); record['updates'] = []
    store.save('alice', 'project', record)
    session = ResumeSession(store, 'alice', 'project', record['team_id'], 'resume', [2], allow_native_handoff=True)
    target = 'team-' + 'c' * 24 + '-1'
    with sqlite3.connect(store.path) as db:
        db.execute("INSERT INTO team_resume_handoffs VALUES(?,?,?,?,'receipt',?)", (session.owner,session.project_key,session.team,1,_crypt(target.encode('ascii'),session._handoff_entropy(1))))
    entered = {name:threading.Event() for name in ('native', 'direct')}
    release = {name:threading.Event() for name in ('native', 'direct')}
    prompts = []
    class Executor:
        cleanup_failed = False
        def __init__(self, name): self.name = name; self.cleanup_done = threading.Event()
        def __call__(self, *args):
            entered[self.name].set(); assert release[self.name].wait(5)
            self.cleanup_done.set(); return 'result ' + self.name
        def close(self): release[self.name].set()
    class Summary:
        cleanup_failed = False
        failure_detail = None
        def __call__(self, worker, task, prompt, key): prompts.append(prompt); return 'synthetic summary'
        def close(self): pass
    controller = ResumeController(session, Path('.'), lambda row: 'synthetic-key', lambda index: Executor('native'))
    controller.executors[2] = Executor('direct'); controller.summary_executor = Summary()
    try:
        controller.start()
        assert entered['native'].wait(3) and entered['direct'].wait(3)
        release[first].set()
        first_thread = next(t for t in controller.threads if (getattr(t, 'handoff_worker', None) == 1) == (first == 'native'))
        first_thread.join(3); assert not first_thread.is_alive()
        assert not prompts
        release['direct' if first == 'native' else 'native'].set()
        for thread in controller.threads: thread.join(4)
        assert len(prompts) == 1 and 'result direct' in prompts[0] and 'result native' in prompts[0]
        assert session.snapshot()['blocked'] == []
    finally:
        for event in release.values(): event.set()
        controller.close()
