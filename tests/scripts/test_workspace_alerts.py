"""Durable workspace alerts and authenticated owner acknowledgements."""
import json
import threading
import sys
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts'), str(ROOT / 'tests/scripts')]

from test_web_console import console, login, request
from test_parallel_runtime import system
from web import agent_control
from web.team_recovery_store import TeamRecoveryStore


def store(tmp_path):
    return TeamRecoveryStore(tmp_path, lambda *args, **kwargs: None)


def test_alert_dedup_ack_restart_and_owner_isolation(tmp_path):
    db = store(tmp_path); incident = 'a' * 32
    db.workspace_alert('owner', 'project', 'team', 1, incident)
    alert = db.workspace_alerts('owner', 'project')[0][0]
    assert alert['stop'] == 'pending' and not alert['acknowledged_at']
    db.workspace_alert('owner', 'project', 'team', 1, incident, 'confirmed')
    db.workspace_alert('owner', 'project', 'team', 1, incident, 'unconfirmed')
    assert db.workspace_alerts('other', 'project')[0] == []
    assert not db.acknowledge_workspace_alert('other', 'project', alert['id'], 'confirmed')
    assert db.acknowledge_workspace_alert('owner', 'project', alert['id'], 'confirmed')
    assert not db.acknowledge_workspace_alert('owner', 'project', alert['id'], 'confirmed')
    again = store(tmp_path).workspace_alerts('owner', 'project')[0]
    assert len(again) == 1 and again[0]['stop'] == 'confirmed'
    assert again[0]['acknowledged_by'] == 'owner' and again[0]['acknowledged_at']
    db.workspace_alert('owner', 'project', 'team', 1, 'b' * 32, 'unconfirmed')
    assert len(db.workspace_alerts('owner', 'project')[0]) == 2
    assert 'secret-path' not in json.dumps(again)


def test_pending_after_restart_can_be_acknowledged_without_claiming_stopped(tmp_path):
    db = store(tmp_path); db.workspace_alert('owner', 'project', 'team', 0, 'c' * 32)
    db = store(tmp_path); alert = db.workspace_alerts('owner', 'project')[0][0]
    assert db.acknowledge_workspace_alert('owner', 'project', alert['id'], 'pending')
    assert db.workspace_alerts('owner', 'project')[0][0]['stop'] == 'pending'
    db.workspace_alert('owner', 'project', 'team', 0, 'c' * 32, 'unconfirmed')
    updated = db.workspace_alerts('owner', 'project')[0][0]
    assert updated['acknowledged_stop'] == 'pending' and updated['stop'] == 'unconfirmed'
    assert not db.acknowledge_workspace_alert('owner', 'project', alert['id'], 'pending')
    assert db.acknowledge_workspace_alert('owner', 'project', alert['id'], 'unconfirmed')
    with db._connect() as connection:
        assert connection.execute('SELECT count(*) FROM workspace_alert_acknowledgements').fetchone()[0] == 2


def test_handler_installed_before_agent_thread_starts(tmp_path, monkeypatch):
    observed = threading.Event()
    handler = lambda status: None
    def run(agent):
        assert agent.workspace_alert_handler is handler
        observed.set()
    monkeypatch.setattr(agent_control.AgentSession, '_run', run)
    agent_control.AgentSession('opencode', tmp_path, workspace_guard=True, workspace_alert_handler=handler)
    assert observed.wait(2)


def test_alert_ui_ignores_stale_response_and_displays_truncation(tmp_path):
    node = shutil.which('node')
    if not node: pytest.skip('Node required')
    script = tmp_path / 'ui.cjs'
    script.write_text(r'''
const fs=require('fs'), vm=require('vm'), assert=require('assert');
class Element { constructor(tag, text) {this.tag=tag;this.textContent=text||'';this.children=[];this.hidden=false;this.disabled=false;} append(...x){this.children.push(...x)} replaceChildren(...x){this.children=x} addEventListener(){} }
const box=new Element('section'), requests=[];
const ctx={session:{role:'administrator'},alertGeneration:0,$:()=>box,node:(tag,text)=>new Element(tag,text),window:{confirm:()=>true},api:()=>new Promise(resolve=>requests.push(resolve))};
vm.createContext(ctx);
const source=fs.readFileSync(process.argv[2],'utf8');
vm.runInContext(source.slice(source.indexOf('async function refreshWorkspaceAlerts('),source.indexOf('function signedIn(')),ctx);
(async()=>{
 const first=ctx.refreshWorkspaceAlerts(), second=ctx.refreshWorkspaceAlerts();
 requests[1]({alerts:[],truncated:true}); await second;
 assert.equal(box.hidden,false); assert(box.children.some(x=>x.textContent.includes('最近 100')));
 requests[0]({alerts:[],truncated:false}); await first; assert.equal(box.hidden,false);
 const third=ctx.refreshWorkspaceAlerts(); requests[2]({alerts:[],truncated:false}); await third; assert.equal(box.hidden,true);
})().catch(e=>{console.error(e);process.exitCode=1});
''', encoding='utf-8')
    subprocess.run([node, str(script), str(ROOT / 'web/static/app.js')], check=True, timeout=10, capture_output=True)


def test_alert_poll_runs_when_page_hangs_and_stops_on_logout(tmp_path):
    node = shutil.which('node')
    if not node: pytest.skip('Node required')
    script = tmp_path / 'alert-poll.cjs'
    script.write_text(r'''
const fs=require('fs'),vm=require('vm'),assert=require('assert');
class E {constructor(){this.children=[];this.listeners={};this._value='';this.hidden=false;this.disabled=false;this.dataset={};this.textContent=''}
 get value(){return this._value} set value(v){this._value=v} get options(){return this.children}
 append(...v){this.children.push(...v)} replaceChildren(...v){this.children=v} addEventListener(n,f){this.listeners[n]=f} setAttribute(){} removeAttribute(){} focus(){} }
const nodes=new Map(),get=id=>{if(!nodes.has(id))nodes.set(id,new E());return nodes.get(id)}, timers=[], requests=[];
let count=0, held;
const ctx={AbortController,Date,Set,Number,JSON,Error,document:{hidden:false,getElementById:get,createElement:()=>new E(),querySelectorAll:()=>[],addEventListener(){}},
 clearTimeout(id){if(id)id.cancel=true},setTimeout(fn,ms){let t={fn,ms,cancel:false};timers.push(t);return t},
 fetch(path){requests.push(path);if(path==='/api/session')return Promise.resolve({ok:true,json:async()=>({username:'owner',role:'administrator',csrf:'x'})});
 if(path==='/api/workspace-alerts'){count++;if(count===3)return new Promise(resolve=>held=resolve);
 return Promise.resolve({ok:true,json:async()=>({alerts:[{id:'a',team:'team',worker:0,created:'now',stop:'pending',acknowledged_stop:null}],truncated:false})})}
 return new Promise(()=>{});}};
get('action').value='resource.probe';vm.createContext(ctx);vm.runInContext(fs.readFileSync(process.argv[2],'utf8'),ctx);
const tick=()=>new Promise(r=>setImmediate(r));
(async()=>{await tick();await tick();assert(requests.some(x=>x.startsWith('/api/view')));assert.equal(count,1);assert.equal(get('workspace-alerts').hidden,false);
 vm.runInContext('teamBusy=true',ctx);let poll=timers.find(x=>x.ms===5000&&!x.cancel);assert(poll);poll.fn();await tick();await tick();assert.equal(count,2);
 poll=timers.filter(x=>x.ms===5000&&!x.cancel).at(-1);poll.fn();await tick();assert.equal(count,3);
 vm.runInContext('signedOut()',ctx);held({ok:true,json:async()=>({alerts:[{team:'old',worker:0,stop:'pending',acknowledged_stop:null}],truncated:false})});await tick();await tick();
 assert.equal(get('workspace-alerts').hidden,true);assert.equal(get('workspace-alerts').children.length,0);
})().catch(e=>{console.error(e);process.exitCode=1});
''', encoding='utf-8')
    subprocess.run([node, str(script), str(ROOT / 'web/static/app.js')], check=True, timeout=10, capture_output=True)


def test_unacknowledged_alerts_are_not_hidden_by_acknowledged_history(tmp_path):
    db = store(tmp_path)
    db.workspace_alert('owner', 'project', 'team', 0, '0' * 32, 'confirmed')
    for i in range(101):
        db.workspace_alert('owner', 'project', 'team', 1, f'{i + 1:032x}', 'confirmed')
        current = next(x for x in db.workspace_alerts('owner', 'project')[0] if x['worker'] == 1 and not x['acknowledged_at'])
        assert db.acknowledge_workspace_alert('owner', 'project', current['id'], 'confirmed')
    alerts, truncated = db.workspace_alerts('owner', 'project')
    assert not truncated and alerts[0]['worker'] == 0 and not alerts[0]['acknowledged_at']
    assert db.acknowledge_workspace_alert('owner', 'project', alerts[0]['id'], 'confirmed')
    assert not db.workspace_alerts('owner', 'project')[1]
    for i in range(101): db.workspace_alert('owner', 'project', 'team', 2, f'{i + 200:032x}', 'confirmed')
    assert db.workspace_alerts('owner', 'project')[1]


def test_alert_api_requires_owner_admin_and_csrf(console):
    c = console; admin = login(c, 'administrator'); viewer = login(c, 'viewer')
    c['app'].recovery_store = c['app'].recovery_factory(True)
    db = c['app'].recovery_store
    db.workspace_alert('administrator', c['app'].recovery_project, 'team', 0, 'a' * 32, 'unconfirmed')
    assert request(c, '/api/workspace-alerts', session=viewer)[0] == 403
    status, body, _ = request(c, '/api/workspace-alerts', session=admin)
    alert_id = body['alerts'][0]['id']; assert status == 200
    assert request(c, '/api/workspace-alerts/ack', {'id':alert_id, 'stop':'unconfirmed'}, admin, headers={'X-CSRF-Token':'wrong'})[0] == 403
    assert request(c, '/api/workspace-alerts/ack', {'id':alert_id, 'stop':'unconfirmed'}, viewer)[0] == 403
    assert request(c, '/api/workspace-alerts/ack', {'id':alert_id, 'stop':'unconfirmed'}, admin)[0] == 200
    assert request(c, '/api/workspace-alerts/ack', {'id':alert_id, 'stop':'unconfirmed'}, admin)[0] == 409
    assert request(c, '/api/workspace-alerts', session=admin)[1]['alerts'][0]['acknowledged_by'] == 'administrator'


@pytest.mark.parametrize('fail,cleanup_fails', [(False, False), (True, False), (True, True)])
def test_detection_attempts_cleanup_even_when_alert_storage_fails(tmp_path, fail, cleanup_fails):
    agent = agent_control.AgentSession.__new__(agent_control.AgentSession)
    agent.lock = threading.RLock(); agent.closed = False; agent.agent = 'opencode'
    agent.cwd = str(tmp_path); agent.session = 'owned'; agent.phase = 'running'
    agent.workspace_guard = True; agent.workspace_deviation = False; agent.error = None
    agent.cleanup_failed = False; agent.workspace_alert_error = False
    steps = []
    def record(status):
        steps.append(status)
        if fail: raise OSError('private-secret')
    agent.workspace_alert_handler = record
    def cleanup():
        steps.append('cleanup'); agent.cleanup_failed = cleanup_fails
    agent._cleanup = cleanup
    agent._message({'method':'session/update', 'params':{'sessionId':'owned',
        'update':{'sessionUpdate':'tool_call', 'name':'opencode_session_move'}}})
    assert steps == ['pending', 'cleanup', 'unconfirmed' if cleanup_fails else 'confirmed']
    assert agent.workspace_deviation and agent.phase == 'failed'
    assert agent.workspace_alert_error is fail
    if fail: assert ('告警保存及程序停止均未確認' if cleanup_fails else '無法保存告警') in agent.error and 'private-secret' not in agent.error
