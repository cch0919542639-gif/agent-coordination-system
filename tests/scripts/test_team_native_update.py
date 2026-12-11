"""Exercise an update directed to a running native session."""
import json
from pathlib import Path
import sys
import threading
import time

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_parallel_runtime import system
from test_web_console import console, login, request
from web import model_team


def test_native_update_waits_for_cancel_and_keeps_workspace(console, monkeypatch):
    started = threading.Event()
    class FakeAgent:
        def __init__(self, kind, cwd, direct_config=None, workspace_guard=False, workspace_alert_handler=None):
            self.kind = kind; self.cwd = Path(cwd); self.phase = 'ready'; self.error = None
            self.model = 'plan' if kind == 'direct' else 'opencode/fixture'; self.response = ''
            self.cancel_status = None; self.cancel_turn = None
        def snapshot(self):
            return dict(phase=self.phase, error=self.error, response=self.response, model=self.model,
                        cancel_status=self.cancel_status, cancel_turn=self.cancel_turn)
        def prompt(self, text):
            if text.startswith('將以下總任務'): self.response = json.dumps(['review','edit'])
            elif text.startswith('請根據以下'): self.response = 'summary'
            elif self.kind == 'direct': self.response = 'review'
            elif text.startswith('使用者更新了目前工作'):
                assert self.cancel_status == 'confirmed'
                (self.cwd / 'src' / 'updated.txt').write_text('updated', encoding='utf8')
                self.error = None; self.response = 'updated response'; self.phase = 'ready'
            else:
                self.phase = 'running'; self.response = 'partial'; started.set()
        def request_cancel(self):
            assert self.phase == 'running'; self.cancel_status = 'confirmed'; self.cancel_turn = 1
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
    body = {'instance_id':team['instance_id'],'update_id':'native-update','text':'change the result','worker':1}
    assert request(console, '/api/team/update', body, admin)[0] == 200
    end = time.monotonic() + 10
    while time.monotonic() < end:
        team = request(console, '/api/agents', session=admin)[1]['team']
        if team['phase'] in ('done','failed'): break
        time.sleep(.05)
    assert team['phase'] == 'done', team
    assert team['updates'][0]['status'] == 'responded' and team['updates'][0]['original_result'] == 'partial'
    assert 'src/updated.txt' in team['assignments'][1]['changes']
