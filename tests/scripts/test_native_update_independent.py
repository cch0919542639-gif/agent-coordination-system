"""Independent regression for interrupted native update outcomes."""
import json
from pathlib import Path
import sys
import threading
import time

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_parallel_runtime import system
from test_web_console import console, login, request
from web import model_team


def test_stop_marks_awaiting_cancel_as_unconfirmed():
    team = model_team.ModelTeam.__new__(model_team.ModelTeam)
    team.lock = threading.RLock(); team.cleanup_lock = threading.Lock()
    team.cleanup_finished = False; team.agents = []; team.provisioning = False
    team.updates = [{'status':'cancelling', 'error':None}]; team.assignments = []
    team.outcome = 'stopped'; team.phase = 'stopping'; team.error = None
    team.finish_cleanup()
    assert team.phase == 'stopped' and team.updates[0]['status'] == 'failed'
    assert '未確認' in team.updates[0]['error']


def test_failed_updated_native_turn_keeps_both_partial_responses(console, monkeypatch):
    started = threading.Event()
    class FakeAgent:
        def __init__(self, kind, cwd, direct_config=None, workspace_guard=False, workspace_alert_handler=None):
            self.kind = kind; self.phase = 'ready'; self.error = None; self.response = ''
            self.model = 'plan' if kind == 'direct' else 'native'; self.cancel_status = None; self.cancel_turn = None
        def snapshot(self):
            return dict(phase=self.phase, error=self.error, response=self.response, model=self.model,
                        cancel_status=self.cancel_status, cancel_turn=self.cancel_turn)
        def prompt(self, text):
            if text.startswith('將以下總任務'): self.response = json.dumps(['review','edit'])
            elif text.startswith('請根據以下'): self.response = 'summary'
            elif self.kind == 'direct': self.response = 'review'
            elif text.startswith('使用者更新了目前工作'):
                self.cancel_status = None; self.cancel_turn = None
                self.response = 'new partial'; self.error = 'Agent 請求失敗（HTTP 503）。'; self.phase = 'ready'
            else:
                self.phase = 'running'; self.response = 'old partial'; started.set()
        def request_cancel(self):
            self.cancel_status = 'confirmed'; self.cancel_turn = 1
            self.error = 'Agent 已取消這次請求。'; self.phase = 'ready'; return 1
        def close(self): self.phase = 'stopped'
    monkeypatch.setattr(model_team, 'AgentSession', FakeAgent)
    monkeypatch.setattr('web.api.executable', lambda kind: 'fixture.exe')
    admin = login(console, 'administrator')
    direct = dict(provider='deepseek',base_url='',privacy='standard',model='plan',api_key='fixture-key')
    base = request(console, '/api/team/workspace', session=admin)[1]['base_sha']
    payload = {'task':'edit','workers':[direct,{'kind':'opencode','model':''}], 'workspace_ack':True, 'workspace_base':base}
    code, team, _ = request(console, '/api/team/start', payload, admin)
    assert code == 200 and started.wait(5)
    body = {'instance_id':team['instance_id'], 'update_id':'native-fail', 'text':'revise', 'worker':1}
    assert request(console, '/api/team/update', body, admin)[0] == 200
    end = time.monotonic() + 10
    while time.monotonic() < end:
        team = request(console, '/api/agents', session=admin)[1]['team']
        if team['phase'] in ('done', 'failed'): break
        time.sleep(.05)
    assert team['phase'] == 'failed'
    assert team['updates'][0]['status'] == 'failed'
    assert team['updates'][0]['original_result'] == 'old partial'
    assert team['updates'][0]['result'] == 'new partial'
