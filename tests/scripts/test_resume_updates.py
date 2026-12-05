"""Synthetic recovery of unsent text updates; no live providers."""
import os
from pathlib import Path
import sqlite3
import sys
import threading

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_team_recovery_store import sample
from web.team_recovery_store import TeamRecoveryStore
from web.team_resume import ResumeError, ResumeSession
from web.team_resume_runner import ResumeController

pytestmark = pytest.mark.skipif(os.name != 'nt', reason='Windows user DPAPI and OS lease')


@pytest.fixture
def source(tmp_path):
    store = TeamRecoveryStore(tmp_path, lambda *args, **kwargs: None)
    record = sample(); record['lease_version'] = 1; record['phase'] = 'failed'
    record['workers'].reverse(); record['workers'][1].update(phase='done', result='native done')
    record['updates'] = [dict(id='first', status='queued', text='first text', result=''),
                         dict(id='second', status='queued', text='second text', result='')]
    store.save('alice', 'project', record)
    return store, record


def opened(source):
    store, record = source
    return ResumeSession(store, 'alice', 'project', record['team_id'], 'resume', [])


def test_unsent_updates_in_order_and_summary(source):
    session = opened(source); calls = []; summaries = []
    def execute(worker, task, prompt, key):
        assert session.snapshot()['update_attempts'][len(calls)]['status'] == 'unknown'
        assert '不得聲稱已完成操作' in prompt
        calls.append(prompt)
        return 'text reply ' + str(len(calls)) + ' synthetic-key'
    try:
        assert [x['status'] for x in session.snapshot()['update_attempts']] == ['pending', 'pending']
        with pytest.raises(ResumeError): session.dispatch_update('second', lambda _: 'synthetic-key', execute)
        session.dispatch_update('first', lambda _: 'synthetic-key', execute)
        session.dispatch_update('second', lambda _: 'synthetic-key', execute)
        state = session.snapshot()
        assert state['unfinished_updates'] == []
        assert 'text reply 1' in calls[1] and 'synthetic-key' not in state['update_attempts'][0]['result']
        session.summarize(lambda _: 'synthetic-key', lambda worker, task, prompt, key: summaries.append(prompt) or 'summary')
        assert 'text reply 1' in summaries[0] and 'text reply 2' in summaries[0]
        assert b'first text' not in source[0].path.read_bytes()
    finally: session.close()


def test_unknown_is_never_resent_or_overtaken(source):
    session = opened(source)
    try:
        with pytest.raises(ResumeError):
            session.dispatch_update('first', lambda _: 'synthetic-key', lambda *args: (_ for _ in ()).throw(ValueError('fixture')))
        assert session.snapshot()['update_attempts'][0]['status'] == 'unknown'
    finally: session.close()
    session = opened(source)
    try:
        with pytest.raises(ResumeError): session.dispatch_update('first', lambda _: 'synthetic-key', lambda *args: pytest.fail('resent'))
        with pytest.raises(ResumeError): session.dispatch_update('second', lambda _: 'synthetic-key', lambda *args: pytest.fail('overtook'))
        assert session.snapshot()['unfinished_updates'] == ['first', 'second']
    finally: session.close()


def test_old_failed_unknown_and_targeted_are_not_replayed(source):
    store, record = source
    record['revision'] = 2
    record['updates'] = [dict(id='old', status='failed', text='uncertain', result=''),
                         dict(id='unknown', status='unknown', text='uncertain', result=''),
                         dict(id='native', status='paused', text='native update', result='', target=1),
                         dict(id='later', status='paused', text='later', result='')]
    store.save('alice', 'project', record, expected_revision=1)
    session = opened(source)
    try:
        assert [x['id'] for x in session.snapshot()['update_attempts']] == ['later']
        with pytest.raises(ResumeError, match='Earlier update'):
            session.dispatch_update('later', lambda _: 'synthetic-key', lambda *args: pytest.fail('overtook'))
    finally: session.close()


def test_controller_updates_before_single_summary(source):
    session = opened(source); entered = threading.Event(); release = threading.Event(); calls = []; summaries = []
    class Executor:
        cleanup_failed = False; failure_detail = None
        def __call__(self, worker, task, prompt, key):
            calls.append(prompt)
            if len(calls) == 1: entered.set(); assert release.wait(5)
            return 'updated ' + str(len(calls))
        def close(self): release.set()
    class Summary:
        cleanup_failed = False; failure_detail = None
        def __call__(self, worker, task, prompt, key): summaries.append(prompt); return 'summary'
        def close(self): pass
    controller = ResumeController(session, Path('.'), lambda _: 'synthetic-key')
    controller.update_executor = Executor(); controller.summary_executor = Summary()
    try:
        controller.start(); assert entered.wait(4)
        thread = threading.Thread(target=controller._summarize); thread.start(); thread.join(3)
        assert not summaries
        release.set()
        for thread in controller.threads: thread.join(5)
        assert len(calls) == 2 and len(summaries) == 1
        assert 'updated 1' in summaries[0] and 'updated 2' in summaries[0]
    finally: release.set(); controller.close()


def test_core_cannot_summarize_while_update_inflight(source):
    store, record = source
    record['revision'] = 2; record['updates'] = record['updates'][:1]
    store.save('alice', 'project', record, expected_revision=1)
    session = opened(source); entered = threading.Event(); release = threading.Event(); errors = []
    def execute(*args): entered.set(); assert release.wait(5); return 'updated'
    def run():
        try: session.dispatch_update('first', lambda _: 'synthetic-key', execute)
        except Exception as exc: errors.append(exc)
    thread = threading.Thread(target=run); thread.start()
    try:
        assert entered.wait(3)
        with pytest.raises(ResumeError): session.summarize(lambda _: 'synthetic-key', lambda *args: pytest.fail('early summary'))
    finally:
        release.set(); thread.join(5); session.close()
    assert not errors and not thread.is_alive()


def test_close_waits_for_inflight_update_receipt_before_lease_release(source):
    session = opened(source); entered = threading.Event(); release = threading.Event(); errors = []
    def execute(*args): entered.set(); assert release.wait(5); return 'updated'
    def run():
        try: session.dispatch_update('first', lambda _: 'synthetic-key', execute)
        except Exception as exc: errors.append(exc)
    thread = threading.Thread(target=run); thread.start()
    try:
        assert entered.wait(3); session.close()
        with pytest.raises(ResumeError): opened(source)
    finally:
        release.set(); thread.join(5)
    assert not errors and not thread.is_alive()
    again = opened(source)
    try: assert again.snapshot()['update_attempts'][0]['status'] == 'responded'
    finally: again.close()


@pytest.mark.parametrize('key,detail,expected', [(None, None, '金鑰'), ('synthetic-key', '模型請求失敗（HTTP 429）；請檢查速率限制或額度。', '429')])
def test_update_failure_is_attributed_to_update(source, key, detail, expected):
    session = opened(source)
    class Executor:
        cleanup_failed = False; failure_detail = detail
        def __call__(self, *args): raise RuntimeError('fixture')
        def close(self): pass
    controller = ResumeController(session, Path('.'), lambda _: key)
    controller.update_executor = Executor()
    try:
        controller.start()
        for thread in controller.threads: thread.join(4)
        errors = controller.snapshot()['errors']
        assert expected in errors['update-first'] and 'summary' not in errors
    finally: controller.close()


def test_prior_completed_update_is_in_next_prompt_and_summary(source):
    store, record = source
    record['revision'] = 2
    record['updates'].insert(0, dict(id='earlier', status='responded', text='earlier question', result='earlier answer'))
    store.save('alice', 'project', record, expected_revision=1)
    session = opened(source); prompts = []
    try:
        for update in ('first', 'second'):
            session.dispatch_update(update, lambda _: 'synthetic-key', lambda worker, task, prompt, key: prompts.append(prompt) or 'ok')
        session.summarize(lambda _: 'synthetic-key', lambda worker, task, prompt, key: prompts.append(prompt) or 'summary')
        assert all('earlier answer' in prompt for prompt in prompts)
    finally: session.close()


def test_native_blocked_allows_text_updates_but_not_summary(source):
    store, record = source
    record['revision'] = 2; record['workers'][1].update(phase='failed', result='')
    store.save('alice', 'project', record, expected_revision=1)
    session = ResumeSession(store, 'alice', 'project', record['team_id'], 'resume', [], allow_native_handoff=True)
    controller = ResumeController(session, Path('.'), lambda _: 'synthetic-key')
    prompts = []
    class Executor:
        cleanup_failed = False; failure_detail = None
        def __call__(self, worker, task, prompt, key): prompts.append(prompt); return 'text reply'
        def close(self): pass
    controller.update_executor = Executor()
    try:
        controller.start()
        for thread in controller.threads: thread.join(3)
        assert [item['status'] for item in session.snapshot()['update_attempts']] == ['responded', 'responded']
        assert all('尚未完成' in prompt and '不得聲稱已完成操作' in prompt for prompt in prompts)
        assert session.snapshot()['summary']['status'] == 'pending'
    finally: controller.close()


def test_interrupted_before_plan_resumes_only_unsent_update(source):
    store, record = source
    record['revision'] = 2
    for worker in record['workers']:
        worker.update(phase='paused', task='', result='')
    record['updates'] = [dict(id='queued-update', status='paused', text='one text rule', result='')]
    store.save('alice', 'project', record, expected_revision=1)
    session = ResumeSession(store, 'alice', 'project', record['team_id'], 'resume', [], allow_native_handoff=True)
    try:
        calls = []
        session.dispatch_update('queued-update', lambda _: 'synthetic-key',
                                lambda worker, task, prompt, key: calls.append(prompt) or 'one rule')
        state = session.snapshot()
        assert state['update_attempts'][0]['status'] == 'responded'
        assert state['blocked'] == [0, 1] and state['summary']['status'] == 'pending'
        assert '尚未完成' in calls[0]
        with pytest.raises(ResumeError): session.summarize(lambda _: 'synthetic-key', lambda *args: 'wrong')
        with pytest.raises(ResumeError): session.dispatch_update('queued-update', lambda _: 'synthetic-key', lambda *args: pytest.fail('resent'))
    finally: session.close()


def test_preplan_update_does_not_claim_when_earlier_update_unknown(source):
    store, record = source
    record['revision'] = 2
    for worker in record['workers']:
        worker.update(phase='paused', task='', result='')
    record['updates'] = [dict(id='unknown', status='unknown', text='earlier', result=''),
                         dict(id='paused', status='paused', text='later', result='')]
    store.save('alice', 'project', record, expected_revision=1)
    with pytest.raises(ResumeError):
        ResumeSession(store, 'alice', 'project', record['team_id'], 'resume', [], allow_native_handoff=True)
    assert ResumeSession.lookup(store, 'alice', 'project', record['team_id']) is None


@pytest.mark.parametrize('summary_state', ['pending', 'intent', 'receipt'])
def test_old_claim_migrates_only_before_summary_attempt(source, summary_state):
    session = opened(source); session.close()
    with sqlite3.connect(source[0].path) as db:
        db.execute('DELETE FROM team_resume_updates')
        db.execute('UPDATE team_resume_summaries SET state=?', (summary_state,))
        if summary_state == 'receipt':
            from web.team_recovery_store import _crypt
            db.execute('UPDATE team_resume_summaries SET result=?', (_crypt(b'old summary', session._summary_entropy()),))
    session = opened(source)
    try:
        assert [x['id'] for x in session.snapshot()['update_attempts']] == (['first', 'second'] if summary_state == 'pending' else [])
    finally: session.close()


def test_summary_budget_covers_workers_and_all_long_update_results(source):
    store, record = source
    record['revision'] = 2
    for worker in record['workers']: worker['result'] = 'W' * 30000
    record['updates'] = [dict(id='done-' + str(i), status='responded', text='prior', result='U' * 30000) for i in range(8)]
    record['updates'] += [dict(id='new', status='queued', text='new', result=''),
                          dict(id='unknown', status='unknown', text='unknown', result='')]
    store.save('alice', 'project', record, expected_revision=1)
    session = opened(source); prompts = []
    try:
        session.dispatch_update('new', lambda _: 'synthetic-key', lambda *args: 'N' * 30000)
        session.summarize(lambda _: 'synthetic-key', lambda worker, task, prompt, key: prompts.append(prompt) or 'summary')
        prompt = prompts[0]
        assert len(prompt) <= 18000 and prompt.count('[截短]') == 11
        assert '工作者 1 已回報' in prompt and '工作者 2 已回報' in prompt
        assert all('done-' + str(i) in prompt for i in range(8)) and '任務更新 new' in prompt
        assert '1 筆任務更新尚未完成' in prompt
    finally: session.close()
