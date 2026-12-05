"""Independent functional regressions for saved direct-model recovery."""
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from web import team_resume_runner


def test_rate_limit_recovery_reports_safe_actionable_reason(tmp_path, monkeypatch):
    class FakeAgent:
        def __init__(self, *args, **kwargs):
            self.cleanup_done = threading.Event(); self.cleanup_done.set()
            self.cleanup_failed = False; self.error = None
        def snapshot(self): return dict(phase='ready', error=self.error, response='')
        def prompt(self, text): self.error = 'Agent 請求失敗（HTTP 429）。private-provider-detail'
        def close(self): pass
    class FakeResume:
        indices = [0]
        team = 'source'; request_id = 'claim'
        def dispatch(self, index, resolver, execute):
            return execute(dict(provider='deepseek',base_url='',privacy='standard',model='fixture'), 'task', 'subtask', 'synthetic-key')
        def snapshot(self): return {'status':'requires_review','attempts':[{'worker':0,'status':'pending','result':''}]}
        def close(self): pass
    monkeypatch.setattr(team_resume_runner, 'AgentSession', FakeAgent)
    controller = team_resume_runner.ResumeController(FakeResume(), tmp_path, lambda _: 'synthetic-key')
    controller.start()
    for thread in controller.threads: thread.join(5)
    state = controller.snapshot()
    assert 'HTTP 429' in state['errors'][0]
    assert 'private-provider-detail' not in str(state) and 'synthetic-key' not in str(state)
    controller.close()


def test_reattach_dispatches_only_pending_attempts(tmp_path):
    calls = []
    class FakeResume:
        team = 'source'; request_id = 'claim'; indices = [0, 1, 2]
        def snapshot(self):
            return {'status':'requires_review', 'attempts':[
                {'worker':0,'status':'responded','result':'kept'},
                {'worker':1,'status':'unknown','result':''},
                {'worker':2,'status':'pending','result':''}]}
        def dispatch(self, index, resolver, execute): calls.append(index)
        def close(self): pass
    controller = team_resume_runner.ResumeController(FakeResume(), tmp_path, lambda _: 'synthetic-key')
    controller.start()
    for thread in controller.threads: thread.join(5)
    state = controller.snapshot()
    assert calls == [2]
    assert state['attempts'][0]['result'] == 'kept'
    assert state['attempts'][1]['status'] == 'unknown'
    assert 0 not in state['errors']
    controller.close()


def test_credential_service_failure_is_not_reported_as_missing_key(tmp_path):
    from web.team_resume import ResumeError
    class FakeResume:
        team = 'source'; request_id = 'claim'; indices = [0]
        def snapshot(self): return {'status':'requires_review', 'attempts':[{'worker':0,'status':'pending','result':''}]}
        def dispatch(self, index, resolver, execute): raise ResumeError('Credential unavailable.')
        def close(self): pass
    controller = team_resume_runner.ResumeController(FakeResume(), tmp_path, lambda _: None)
    controller.start()
    for thread in controller.threads: thread.join(5)
    message = controller.snapshot()['errors'][0]
    assert '無法取得' in message and '找不到' not in message
    controller.close()


@pytest.mark.parametrize('attempt_status, expected_calls', [('responded',1), ('unknown',0)])
def test_summary_retains_blocked_native_and_never_redispatches(tmp_path, attempt_status, expected_calls):
    calls = []
    class FakeResume:
        team = 'source'; request_id = 'claim'; indices = [1]
        def snapshot(self):
            return {'status':'requires_review', 'attempts':[{'worker':1,'status':attempt_status,'result':'kept'}],
                    'blocked':[0], 'unfinished_updates':['update-1'], 'summary':{'status':'pending','result':''}}
        def dispatch(self, *args): pytest.fail('must not redispatch a prior attempt')
        def summarize(self, resolver, execute): calls.append('summary')
        def close(self): pass
    controller = team_resume_runner.ResumeController(FakeResume(), tmp_path, lambda _: 'synthetic-key')
    controller.start()
    for thread in controller.threads: thread.join(5)
    state = controller.snapshot()
    assert len(calls) == expected_calls
    assert state['status'] == 'requires_review' and state['blocked'] == [0]
    assert state['unfinished_updates'] == ['update-1']
    controller.close()


def test_close_during_summary_keeps_status_stopping_until_return(tmp_path):
    entered, release = threading.Event(), threading.Event()
    class FakeResume:
        team = 'source'; request_id = 'claim'; indices = [0]
        def snapshot(self):
            return {'status':'requires_review', 'attempts':[{'worker':0,'status':'responded','result':'done'}],
                    'blocked':[1], 'unfinished_updates':[], 'summary':{'status':'pending','result':''}}
        def dispatch(self, *args): pytest.fail('already responded')
        def summarize(self, resolver, execute): entered.set(); release.wait(5)
        def close(self): pass
    controller = team_resume_runner.ResumeController(FakeResume(), tmp_path, lambda _: 'synthetic-key')
    try:
        controller.start(); assert entered.wait(3)
        controller.close()
        state = controller.snapshot()
        assert state['status'] == 'stopping' and state['active']
    finally:
        release.set()
        for thread in controller.threads: thread.join(5)
    assert not controller.snapshot()['active'] and controller.snapshot()['status'] == 'stopped'


def test_fresh_page_can_stop_existing_recovery(tmp_path):
    node = shutil.which('node')
    if not node: pytest.skip('Node required')
    script = tmp_path / 'review.cjs'
    script.write_text(r'''
const fs=require('fs'), vm=require('vm'), assert=require('assert');
class E { constructor(){this.children=[];this.listeners={};this.value='';this.textContent='';this.dataset={};this.disabled=false;}
  append(...args){this.children.push(...args)} replaceChildren(...args){this.children=args}
  addEventListener(n,f){this.listeners[n]=f} setAttribute(){} removeAttribute(){} focus(){} }
const nodes=new Map(), get=id=>{if(!nodes.has(id))nodes.set(id,new E());return nodes.get(id)}, requests=[];
const ctx={AbortController,Date,Set,Number,JSON,Error,crypto:{randomUUID:()=> 'fixture-id'},
 document:{hidden:false,getElementById:get,createElement:()=>new E(),querySelectorAll:()=>[],addEventListener(){}},
 clearTimeout(){},setTimeout(){return 1},fetch(path,opts){return new Promise(resolve=>requests.push({path,opts,resolve}));}};
const reply=(r,body)=>r.resolve({ok:true,status:200,json:async()=>body});
(async()=>{
 get('action').value='resource.probe';vm.createContext(ctx);vm.runInContext(fs.readFileSync(process.argv[2],'utf8'),ctx);
 requests.shift().resolve({ok:false,status:401,json:async()=>({})});await new Promise(r=>setImmediate(r));
 vm.runInContext("session={role:'administrator',csrf:'fresh'}",ctx);
 const check=get('team-resume-check').listeners.click(), getReq=requests.shift();assert.equal(getReq.path,'/api/team/resume');
 reply(getReq,{team_id:'source',request_id:'claim',status:'requires_review',active:true});await check;
 const stop=get('team-resume-stop').listeners.click(), stopReq=requests.shift();
 assert(stopReq,'stop must work after refreshing the page');assert.equal(stopReq.path,'/api/team/resume/stop');
 assert.deepEqual(JSON.parse(stopReq.opts.body),{team_id:'source',request_id:'claim'});
 reply(stopReq,{status:'stopped',active:false});await stop;
})().catch(e=>{console.error(e);process.exitCode=1});
''',encoding='utf-8')
    completed=subprocess.run([node,str(script),str(ROOT/'web/static/app.js')],capture_output=True,text=True,timeout=15)
    assert completed.returncode == 0, completed.stderr
