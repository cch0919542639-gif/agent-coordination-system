"""Independent concurrency regression for the team supervisor."""
from pathlib import Path
import json
import sys
import threading
import time

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_parallel_runtime import system
from test_web_console import console, login, request
from web import model_team


def test_blocked_update_does_not_block_reassignment_or_reuse_busy_worker(console, monkeypatch):
    update_entered = threading.Event()
    release_update = threading.Event()
    failed_worker_started = threading.Event()
    fail_worker = threading.Event()
    reassignment_entered = threading.Event()
    violations = []

    class FakeAgent:
        def __init__(self, agent, root, direct_config):
            self.provider = direct_config['provider']
            self.phase = 'ready'; self.error = None; self.response = ''
            self.lock = threading.RLock()

        def snapshot(self):
            with self.lock: return dict(phase=self.phase, error=self.error, response=self.response)

        def prompt(self, text):
            with self.lock:
                if self.phase != 'ready':
                    violations.append((self.provider, text[:40])); raise ValueError('busy worker')
                self.error = None
                if text.startswith('將以下總任務'):
                    self.response = '["one", "two", "three"]'
                elif text.startswith('根據任務更新'):
                    self.phase = 'running'; update_entered.set()
                    def finish_update():
                        release_update.wait(5)
                        with self.lock:
                            if self.phase == 'running':
                                self.response = json.dumps({'worker': 1, 'task': 'answer'})
                                self.phase = 'ready'
                    threading.Thread(target=finish_update, daemon=True).start()
                elif text.startswith('先前文字工作者'):
                    assert self.provider == 'deepseek'
                    self.response = 'reassigned result'; reassignment_entered.set()
                elif text.startswith('這是新增的獨立文字任務'):
                    self.response = 'update result'
                elif text.startswith('請根據以下'):
                    self.response = 'summary'
                elif self.provider == 'openrouter':
                    self.phase = 'running'; failed_worker_started.set()
                    def fail():
                        fail_worker.wait(5)
                        with self.lock:
                            if self.phase == 'running':
                                self.error = 'Agent 請求失敗（HTTP 429）。'; self.phase = 'ready'
                    threading.Thread(target=fail, daemon=True).start()
                else:
                    self.response = 'original ' + self.provider

        def close(self):
            with self.lock: self.phase = 'stopped'
            fail_worker.set(); release_update.set()

    monkeypatch.setattr(model_team, 'AgentSession', FakeAgent)
    admin = login(console, 'administrator')
    worker = dict(provider='agnes', base_url='', privacy='standard', model='one', api_key='fixture-key')
    workers = [worker, {**worker, 'provider':'deepseek'}, {**worker, 'provider':'openrouter'}]
    try:
        code, initial, _ = request(console, '/api/team/start', {'task':'fixture', 'workers':workers}, admin)
        assert code == 200 and failed_worker_started.wait(5)
        end = time.monotonic() + 5
        while time.monotonic() < end:
            state = request(console, '/api/agents', session=admin)[1]['team']
            if all(row['phase'] == 'done' for row in state['assignments'][:2]): break
            time.sleep(.03)
        assert all(row['phase'] == 'done' for row in state['assignments'][:2])
        payload = {'instance_id':initial['instance_id'], 'update_id':'blocked-update', 'text':'new instruction'}
        assert request(console, '/api/team/update', payload, admin)[0] == 200
        assert update_entered.wait(5)
        fail_worker.set()
        assert reassignment_entered.wait(3), 'failure recovery was blocked by the in-flight update'
        state = request(console, '/api/agents', session=admin)[1]['team']
        assert not release_update.is_set() and state['updates'][0]['status'] == 'planning'
        assert state['assignments'][2]['recovery']['worker'] == 2
        assert not violations
    finally:
        release_update.set(); fail_worker.set()
        if 'initial' in locals(): request(console, '/api/team/stop', {'instance_id':initial['instance_id']}, admin)


def test_update_waits_if_selected_worker_was_reserved_during_planning(console, monkeypatch):
    planner_waiting, release_plan = threading.Event(), threading.Event()
    third_started, fail_third = threading.Event(), threading.Event()
    recovery_waiting, release_recovery = threading.Event(), threading.Event()
    class FakeAgent:
        def __init__(self, agent, root, direct_config):
            self.provider = direct_config['provider']; self.phase = 'ready'; self.error = None; self.response = ''
            self.lock = threading.RLock()
        def snapshot(self):
            with self.lock: return dict(phase=self.phase, error=self.error, response=self.response)
        def prompt(self, text):
            with self.lock:
                assert self.phase == 'ready'; self.error = None
                if text.startswith('將以下總任務'): self.response = '["one", "two", "three"]'
                elif text.startswith('根據任務更新'):
                    self.phase = 'running'; planner_waiting.set()
                    def plan():
                        release_plan.wait(5)
                        with self.lock:
                            if self.phase == 'running': self.response = json.dumps({'worker':2,'task':'answer'}); self.phase = 'ready'
                    threading.Thread(target=plan, daemon=True).start()
                elif text.startswith('先前文字工作者'):
                    self.phase = 'running'; recovery_waiting.set()
                    def recover():
                        release_recovery.wait(5)
                        with self.lock:
                            if self.phase == 'running': self.response = 'recovered'; self.phase = 'ready'
                    threading.Thread(target=recover, daemon=True).start()
                elif text.startswith('這是新增的獨立文字任務'): self.response = 'updated'
                elif text.startswith('請根據以下'): self.response = 'summary'
                elif self.provider == 'openrouter':
                    self.phase = 'running'; third_started.set()
                    def fail():
                        fail_third.wait(5)
                        with self.lock:
                            if self.phase == 'running': self.error = 'Agent 請求失敗（HTTP 429）。'; self.phase = 'ready'
                    threading.Thread(target=fail, daemon=True).start()
                else: self.response = 'original'
        def close(self):
            with self.lock: self.phase = 'stopped'
            fail_third.set(); release_plan.set(); release_recovery.set()
    monkeypatch.setattr(model_team, 'AgentSession', FakeAgent)
    admin = login(console, 'administrator')
    worker = dict(provider='agnes', base_url='', privacy='standard', model='one', api_key='fixture-key')
    workers = [worker, {**worker,'provider':'deepseek'}, {**worker,'provider':'openrouter'}]
    try:
        code, initial, _ = request(console, '/api/team/start', {'task':'fixture','workers':workers}, admin)
        assert code == 200 and third_started.wait(5)
        end = time.monotonic() + 5
        while time.monotonic() < end:
            state = request(console, '/api/agents', session=admin)[1]['team']
            if all(row['phase'] == 'done' for row in state['assignments'][:2]): break
            time.sleep(.03)
        assert all(row['phase'] == 'done' for row in state['assignments'][:2])
        payload = {'instance_id':initial['instance_id'], 'update_id':'competing', 'text':'update'}
        assert request(console, '/api/team/update', payload, admin)[0] == 200
        assert planner_waiting.wait(5)
        fail_third.set(); assert recovery_waiting.wait(5)
        release_plan.set(); time.sleep(.3)
        state = request(console, '/api/agents', session=admin)[1]['team']
        assert state['updates'][0]['status'] != 'failed', 'temporarily occupied worker caused a permanent update failure'
        release_recovery.set()
        end = time.monotonic() + 5
        while time.monotonic() < end:
            state = request(console, '/api/agents', session=admin)[1]['team']
            if state['updates'][0]['status'] in ('responded','failed'): break
            time.sleep(.03)
        assert state['updates'][0]['status'] == 'responded'
    finally:
        release_plan.set(); fail_third.set(); release_recovery.set()
        if 'initial' in locals(): request(console, '/api/team/stop', {'instance_id':initial['instance_id']}, admin)
