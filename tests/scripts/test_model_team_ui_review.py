"""Independent UI regression checks using disposable sessions and fixture keys."""
from pathlib import Path
import os
import shutil
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from worker_process_guard import JobProcess


@pytest.mark.skipif(os.name != 'nt', reason='Windows owned Job')
def test_team_controls_and_delayed_session_responses(tmp_path):
    markup = (ROOT / 'web/static/index.html').read_text(encoding='utf-8')
    assert '模型彙整，未由控制器驗證；測試結果須另行核對。' in markup
    binary = shutil.which('node')
    if not binary:
        pytest.skip('Node required')
    script = tmp_path / 'review-ui.cjs'
    script.write_text(r'''
const fs = require('fs'), vm = require('vm'), assert = require('assert');
class E {
  constructor() { this.children=[]; this.listeners={}; this.value=''; this.hidden=false;
    this.disabled=false; this.dataset={}; this.textContent=''; }
  append(...args) { this.children.push(...args); }
  replaceChildren(...args) { this.children=args; }
  addEventListener(name, fn) { this.listeners[name]=fn; }
  setAttribute() {} removeAttribute() {} focus() {}
}
const nodes = new Map(), get = id => { if (!nodes.has(id)) nodes.set(id,new E()); return nodes.get(id); };
const requests = [];
const take = path => { const i=requests.findIndex(r=>r.path===path); assert(i>=0, path); return requests.splice(i,1)[0]; };
const posts = () => requests.filter(r=>r.opts?.method==='POST').length;
let uuidCounter=0;
const ctx = {AbortController,Date,Set,Number,JSON,Error,crypto:{randomUUID:()=>`00000000-0000-4000-8000-${String(++uuidCounter).padStart(12,'0')}`},
  document:{hidden:false,getElementById:get,createElement:()=>new E(),querySelectorAll:()=>[],addEventListener(){}},
  clearTimeout(){},setTimeout(){return 1},fetch(path,opts){return new Promise(resolve=>requests.push({path,opts,resolve}));}};
const run = s => vm.runInContext(s,ctx);
const reply = (req,status,body={}) => { assert(req); req.resolve({ok:status===200,status,json:async()=>body}); };
const fixtureTeam = (phase='done', summary='') => ({instance_id:'old-team',phase,assignments:[],summary});
const setRows = () => run("teamRows[0].provider.value='openrouter';teamRows[0].privacy.value='zdr';teamRows[0].model.value='one';teamRows[0].key.value='fixture-one';teamRows[1].provider.value='deepseek';teamRows[1].privacy.value='standard';teamRows[1].model.value='two';teamRows[1].key.value='fixture-two'");
const newSession = () => run("session={role:'administrator',csrf:'fresh'};agentSnapshot={sessions:{},agents:[],team:null};renderTeam(null)");
(async()=>{
  get('action').value='resource.probe'; vm.createContext(ctx); run(fs.readFileSync(process.argv[2],'utf8'));
  reply(requests.shift(),401); await new Promise(r=>setImmediate(r)); newSession(); setRows();
  // Accidental addition is reversible without clearing the other keys.
  assert.equal(run('teamRows.length'),2); get('team-add').listeners.click();
  assert.equal(run('teamRows.length'),3); run("teamRows[2].key.value='fixture-third'");
  get('team-remove').listeners.click(); assert.equal(run('teamRows.length'),2);
  for (let i=0;i<4;i++) get('team-add').listeners.click();
  assert.equal(run('teamRows.length'),6); assert(get('team-add').disabled);
  get('team-add').listeners.click(); assert.equal(run('teamRows.length'),6);
  for (let i=0;i<4;i++) get('team-remove').listeners.click();
  assert.equal(run('teamRows.length'),2);
  assert.equal(run('teamRows[0].key.value'),'fixture-one');
  assert(get('team-remove').disabled);
  // Polling unchanged results must not replace the DOM being selected/copied.
  run("agentSnapshot.team={instance_id:'old-team',phase:'done',summary:'summary',assignments:[{provider:'openrouter',model:'one',privacy:'zdr',phase:'done',task:'task',result:'result'}]};renderTeam(agentSnapshot.team)");
  const existingResult = get('team-results').children[0];
  assert(existingResult); run('renderTeam(agentSnapshot.team)');
  assert.strictEqual(get('team-results').children[0],existingResult);
  // Summary failures retain worker results and surface the safe reason.
  run("agentSnapshot.team={instance_id:'old-team',phase:'failed',error:'彙整模型請求失敗（HTTP 429）；請檢查額度或稍後再試。',summary:'彙整失敗，請查看各模型的個別結果。',assignments:[{provider:'deepseek',model:'one',privacy:'standard',phase:'done',task:'task',result:'retained'}]};renderTeam(agentSnapshot.team)");
  assert(get('team-status').textContent.includes('HTTP 429'));
  assert(get('team-summary').textContent.includes('彙整失敗'));
  assert(get('team-results').children[0]);
  // A failed native worker must show its error even when a partial result exists.
  run("agentSnapshot.team={instance_id:'guard',phase:'failed',assignments:[{provider:'opencode',model:'fixture',phase:'failed',workspace:'fixture',workspace_scope:'deviation_detected',result:'partial',error:'fixed warning'}]};renderTeam(agentSnapshot.team)");
  assert(get('team-results').children[0].children.some(x => x.textContent === 'partial'));
  assert(get('team-results').children[0].children.some(x => x.textContent === 'fixed warning'));
  assert(get('team-results').children[0].children.some(x => x.textContent.includes('疑似工作目錄切換')));
  run("agentSnapshot.team.assignments[0].workspace_scope='unverified';renderTeam(agentSnapshot.team)");
  assert(get('team-results').children[0].children.some(x => x.textContent.includes('工作範圍未經驗證')));
  // Worker claims and historical/missing observations are not verified evidence.
  assert(get('team-results').children[0].children.some(x => x.textContent.includes('Agent 回報，未由此畫面驗證')));
  assert(get('team-results').children[0].children.some(x => x.textContent.includes('狀態未知')));
  run("agentSnapshot.team={instance_id:'snapshot',phase:'done',base_sha:'base',assignments:[{provider:'opencode',model:'fixture',phase:'done',workspace:'fixture',workspace_snapshot:'collected',workspace_snapshot_ms:1,changes:['a\\nb.txt','x\\u202ey\\u2066z','c\\u007f\\u0085'],result:'all tests passed'}]};renderTeam(agentSnapshot.team)");
  assert(get('team-results').children[0].children.some(x => x.textContent.includes('已採集當時的快照')));
  assert(get('team-results').children[0].children.some(x => x.textContent.includes('a\\nb.txt')));
  assert(get('team-results').children[0].children.some(x => x.textContent.includes('\\u202e') && x.textContent.includes('\\u2066')));
  assert(get('team-results').children[0].children.some(x => x.textContent.includes('\\u007f') && x.textContent.includes('\\u0085')));
  run("agentSnapshot.team.summary='all tests passed';renderTeam(agentSnapshot.team)");
  assert.equal(get('team-summary').textContent, 'all tests passed'); // Static warning remains beside every model summary.
  run("agentSnapshot.team.phase='running';renderTeam(agentSnapshot.team)");
  // A phase-only update must repaint rather than leave a misleading result.
  assert(get('team-results').children[0].children.some(x => x.textContent.includes('可能已過期')));
  run("agentSnapshot.team.assignments[0].phase='running';renderTeam(agentSnapshot.team)");
  assert(get('team-results').children[0].children.some(x => x.textContent.includes('可能已過期')));
  run("agentSnapshot.team.assignments[0].workspace_snapshot='failed';renderTeam(agentSnapshot.team)");
  assert(get('team-results').children[0].children.some(x => x.textContent.includes('採集失敗')));
  run("agentSnapshot.team.assignments[0].workspace_snapshot='not_collected';renderTeam(agentSnapshot.team)");
  assert(get('team-results').children[0].children.some(x => x.textContent.includes('尚未採集')));
  run("agentSnapshot.team={instance_id:'guard',phase:'failed',assignments:[{provider:'opencode',model:'fixture',phase:'failed',workspace:'fixture',workspace_scope:'unverified',result:'partial',error:'fixed warning'}]};renderTeam(agentSnapshot.team)");
  run("agentSnapshot.team.assignments[0].recovery={status:'failed',worker:2,reason:'HTTP 429',error:'無法改派'};renderTeam(agentSnapshot.team)");
  assert(get('team-results').children[0].children.some(x => x.textContent.includes('自動改派：失敗 · 工作者 2 · HTTP 429 · 無法改派')));
  // Existing completed result does not mask a rejected new request.
  run("agentSnapshot.team={instance_id:'old-team',phase:'done',assignments:[],summary:''};renderTeam(agentSnapshot.team)");
  get('team-task').value='fixture task';
  const failedStart = get('team-start').listeners.click(); const failedReq = take('/api/team/start');
  assert.equal(failedReq.path,'/api/team/start');
  assert(get('team-add').disabled && get('team-remove').disabled && get('team-start').disabled);
  assert(run('teamRows.every(r=>r.provider.disabled && r.model.disabled && r.key.disabled)'));
  get('team-add').listeners.click(); assert.equal(run('teamRows.length'),2);
  reply(failedReq,400); await failedStart;
  assert(requests.some(r=>r.path.startsWith('/api/view?')));
  assert(get('team-status').textContent.includes('拒絕'));
  run('renderTeam(agentSnapshot.team)'); assert(get('team-status').textContent.includes('拒絕'));
  // Updates are queued, retries keep their ID, and completed teams cannot accept them.
  run("agentSnapshot.team={instance_id:'update-team',phase:'running',assignments:[],summary:''};renderTeam(agentSnapshot.team)");
  get('team-update-text').value='new priority';
  const update=get('team-update-send').listeners.click(), updateReq=take('/api/team/update');
  const updateBody=JSON.parse(updateReq.opts.body);
  assert.equal(updateBody.instance_id,'update-team'); assert.equal(updateBody.text,'new priority');
  assert(get('team-update-send').disabled);
  reply(updateReq,409); await update;
  assert(get('team-status').textContent.includes('拒絕'));
  const retry=get('team-update-send').listeners.click(), retryReq=take('/api/team/update');
  assert.equal(JSON.parse(retryReq.opts.body).update_id,updateBody.update_id);
  reply(retryReq,200,{instance_id:'update-team',phase:'running',summary:'',assignments:[],updates:[{text:'new priority',status:'pending'}]}); await retry;
  assert.equal(get('team-update-text').value,'');
  assert(get('team-updates').children[0].children.some(x=>x.textContent==='new priority'));
  get('team-update-text').value='adjust native work'; get('team-update-worker').value='2';
  const nativeUpdate=get('team-update-send').listeners.click(), nativeUpdateReq=take('/api/team/update');
  assert.equal(JSON.parse(nativeUpdateReq.opts.body).worker,1);
  reply(nativeUpdateReq,200,{instance_id:'update-team',phase:'running',summary:'',assignments:[],updates:[{text:'adjust native work',status:'cancelling'}]}); await nativeUpdate;
  assert(get('team-updates').children[0].children.some(x=>x.textContent.includes('等待原生工作中止')));
  get('team-update-worker').value='';
  const history=get('team-history-load').listeners.click(), historyReq=take('/api/team/history');
  reply(historyReq,200,{teams:['team-fixture']}); await history;
  const detail=get('team-history-list').children[0].listeners.click(), detailReq=take('/api/team/history?team_id=team-fixture');
  reply(detailReq,200,{phase:'interrupted',task:'fixture history'}); await detail;
  assert(get('team-history-detail').textContent.includes('fixture history'));
  get('team-resume-workers').value='1, 2'; get('team-resume-unknown').checked=true; get('team-resume-native').checked=true;
  const resumed=get('team-resume-start').listeners.click(), claimReq=take('/api/team/resume/claim?team_id=team-fixture');
  reply(claimReq,200,{claim:null}); await new Promise(r=>setImmediate(r));
  const resumeReq=take('/api/team/resume'), resumeBody=JSON.parse(resumeReq.opts.body);
  assert.deepEqual(resumeBody.workers,[0,1]); assert.equal(resumeBody.allow_unknown_direct,true); assert.equal(resumeBody.allow_native_handoff,true);
  reply(resumeReq,200,{status:'requires_review',active:true,blocked:[2]}); await resumed;
  assert(get('team-resume-detail').textContent.includes('requires_review'));
  get('team-resume-native-worker').value='3';
  const handoff=get('team-resume-handoff').listeners.click(), handoffReq=take('/api/team/resume/handoff');
  assert.deepEqual(JSON.parse(handoffReq.opts.body),{team_id:'team-fixture',request_id:resumeBody.request_id,worker:2});
  reply(handoffReq,200,{status:'requires_review',active:true}); await handoff;
  assert(get('team-resume-status').textContent.includes('續跑進行中'));
  const checkUnknown=get('team-resume-check').listeners.click(), checkUnknownReq=take('/api/team/resume');
  reply(checkUnknownReq,200,{status:'requires_review',active:false,native_attempts:[{status:'unknown'}]}); await checkUnknown;
  assert(get('team-resume-status').textContent.includes('結果未確認'));
  const stoppedResume=get('team-resume-stop').listeners.click(), stopResumeReq=take('/api/team/resume/stop');
  assert.equal(JSON.parse(stopResumeReq.opts.body).request_id,resumeBody.request_id);
  reply(stopResumeReq,200,{status:'stopped',active:false}); await stoppedResume;
  const staleHistory=get('team-history-list').children[0].listeners.click(), staleHistoryReq=take('/api/team/history?team_id=team-fixture');
  run('signedOut()'); newSession();
  reply(staleHistoryReq,200,{phase:'interrupted',task:'private old history'}); await staleHistory;
  assert.equal(get('team-history-detail').textContent,'');
  setRows(); run("agentSnapshot.team={instance_id:'update-team',phase:'running',assignments:[],summary:''};renderTeam(agentSnapshot.team)");
  const summaryHistory=get('team-history-load').listeners.click(), summaryHistoryReq=take('/api/team/history');
  reply(summaryHistoryReq,200,{teams:['summary-source']}); await summaryHistory;
  const summaryDetail=get('team-history-list').children[0].listeners.click(), summaryDetailReq=take('/api/team/history?team_id=summary-source');
  reply(summaryDetailReq,200,{phase:'interrupted'}); await summaryDetail;
  get('team-resume-workers').value='';
  const summaryOnly=get('team-resume-start').listeners.click(), summaryClaim=take('/api/team/resume/claim?team_id=summary-source');
  reply(summaryClaim,200,{claim:null}); await new Promise(r=>setImmediate(r));
  const summaryReq=take('/api/team/resume'); assert.deepEqual(JSON.parse(summaryReq.opts.body).workers,[]);
  reply(summaryReq,200,{status:'requires_review',active:true}); await summaryOnly;
  const summaryStop=get('team-resume-stop').listeners.click(), summaryStopReq=take('/api/team/resume/stop');
  reply(summaryStopReq,200,{status:'stopped',active:false}); await summaryStop;
  get('team-resume-native').checked=true;
  const nativeOnly=get('team-resume-start').listeners.click(), nativeClaim=take('/api/team/resume/claim?team_id=summary-source');
  reply(nativeClaim,200,{claim:null}); await new Promise(r=>setImmediate(r));
  const nativeOnlyReq=take('/api/team/resume'); assert.equal(JSON.parse(nativeOnlyReq.opts.body).allow_native_handoff,true);
  reply(nativeOnlyReq,200,{status:'requires_review',active:false,blocked:[0]}); await nativeOnly;
  assert(get('team-resume-status').textContent.includes('需要檢查'));
  run("agentSnapshot.team.phase='done';renderTeam(agentSnapshot.team)"); assert(get('team-update-send').disabled);
  // A response from a prior login cannot replace the new team's state.
  run("agentSnapshot.team={instance_id:'old-update-team',phase:'running',summary:'',assignments:[]};renderTeam(agentSnapshot.team)");
  get('team-update-text').value='old update';
  const oldUpdate=get('team-update-send').listeners.click(), oldUpdateReq=take('/api/team/update');
  run('signedOut()'); newSession();
  reply(oldUpdateReq,200,{instance_id:'old-update-team',phase:'running',summary:'old',assignments:[],updates:[{text:'old update'}]}); await oldUpdate;
  assert.equal(run('agentSnapshot.team'),null); assert.equal(get('team-updates').children.length,0);
  setRows();
  // Failed stop stays visible rather than reporting the previous running state.
  run("agentSnapshot.team={instance_id:'old-team',phase:'running',assignments:[],summary:''};renderTeam(agentSnapshot.team)");
  const failedStop = get('team-stop').listeners.click(); const stopReq = take('/api/team/stop');
  assert.equal(stopReq.path,'/api/team/stop'); assert(get('team-stop').disabled);
  reply(stopReq,409); await failedStop; assert(get('team-status').textContent.includes('拒絕'));
  run('renderTeam(agentSnapshot.team)'); assert(get('team-status').textContent.includes('拒絕'));
  // A late start response from a previous login cannot clear the next user's
  // keys, overwrite their task, or unlock their own pending request.
  run("agentSnapshot.team={instance_id:'old-team',phase:'done',assignments:[],summary:''};renderTeam(agentSnapshot.team)");
  const oldStart=get('team-start').listeners.click(), oldReq=take('/api/team/start');
  run('signedOut()'); newSession(); setRows(); get('team-task').value='new task';
  const newStart=get('team-start').listeners.click(), newReq=take('/api/team/start');
  reply(oldReq,200,fixtureTeam('planning','old secret')); await oldStart;
  assert.equal(run('teamRows[0].key.value'),'fixture-one'); assert.equal(run('teamRows[1].key.value'),'fixture-two');
  assert.equal(run('agentSnapshot.team'),null); assert.equal(run('teamBusy'),true);
  assert(get('team-start').disabled);
  reply(newReq,400); await newStart;
  // A late stop response must not expose the previous account's output.
  run("agentSnapshot.team={instance_id:'old-team',phase:'running',assignments:[],summary:'private old'};renderTeam(agentSnapshot.team)");
  const oldStop=get('team-stop').listeners.click(), oldStopReq=take('/api/team/stop');
  run('signedOut()'); newSession(); setRows();
  reply(oldStopReq,200,fixtureTeam('stopped','private old')); await oldStop;
  assert.equal(run('agentSnapshot.team'),null); assert.equal(get('team-summary').textContent,'');
  assert.equal(run('teamRows[0].key.value'),'fixture-one');
  // Native agents require explicit workspace acknowledgement; their row does not send an API key.
  run("teamRows[1].kind.value='opencode';teamRows[1].kind.listeners.change();renderTeam(null)");
  assert.equal(run('teamRows[1].model.value'),'');
  run("teamRows[1].model.value='native/model';teamRows[1].kind.value='direct';teamRows[1].kind.listeners.change()");
  assert.equal(run('teamRows[1].model.value'),'');
  run("teamRows[1].kind.value='opencode';teamRows[1].kind.listeners.change()");
  assert(run('teamRows[1].key.disabled && teamRows[1].provider.disabled'));
  get('team-task').value='fixture task'; get('team-workspace-ack').checked=false;
  await get('team-start').listeners.click(); assert.equal(posts(),0);
  const checkSource=get('team-workspace-check').listeners.click(), sourceReq=take('/api/team/workspace');
  reply(sourceReq,200,{repository:'C:/fixture',base_sha:'fixture-sha'}); await checkSource;
  assert(get('team-workspace-source').textContent.includes('C:/fixture'));
  get('team-workspace-ack').checked=true;
  get('team-task').value='a'.repeat(3001);
  await get('team-start').listeners.click(); assert.equal(posts(),0);
  assert(get('team-status').textContent.includes('3000'));
  get('team-task').value='fixture task';
  const staleStart=get('team-start').listeners.click(), staleStartReply=take('/api/team/start');
  reply(staleStartReply,409,{error:'專案版本已改變；請重新確認來源專案及版本。'}); await staleStart;
  assert.equal(run('teamWorkspace'),null); assert.equal(get('team-workspace-ack').checked,false);
  assert(get('team-workspace-source').textContent.includes('版本已改變'));
  const recheck=get('team-workspace-check').listeners.click(), recheckReq=take('/api/team/workspace');
  reply(recheckReq,200,{repository:'C:/fixture',base_sha:'fixture-sha'}); await recheck;
  get('team-workspace-ack').checked=true;
  get('team-workspace-ref').value='origin/main'; get('team-workspace-ref').listeners.change();
  assert.equal(run('teamWorkspace'),null); assert.equal(get('team-workspace-ack').checked,false);
  const mainCheck=get('team-workspace-check').listeners.click(), mainReq=take('/api/team/workspace?ref=origin%2Fmain');
  reply(mainReq,200,{repository:'C:/fixture',base_sha:'main-sha'}); await mainCheck;
  assert(get('team-workspace-source').textContent.includes('origin/main'));
  get('team-workspace-ack').checked=true;
  run("if (pending) pending.abort();pending=null;view='agents'"); requests.length=0;
  const staleStartPoll=run('refresh()'), staleStartReq=take('/api/agents');
  const nativeStart=get('team-start').listeners.click(), nativeReq=take('/api/team/start');
  await run('refresh()'); assert(!requests.some(r=>r.path==='/api/agents'));
  const nativeBody=JSON.parse(nativeReq.opts.body);
  assert.deepEqual(nativeBody.workers[1],{kind:'opencode',model:''});
  assert.equal(nativeBody.workspace_ack,true);
  assert.equal(nativeBody.workspace_base,'main-sha');
  assert.equal(nativeBody.workspace_ref,'origin/main');
  reply(nativeReq,200,{instance_id:'team-native',phase:'running',summary:'',assignments:[]});
  await nativeStart;
  assert(requests.some(r=>r.path==='/api/agents'));
  reply(staleStartReq,200,{sessions:{},agents:[],team:null}); await staleStartPoll;
  assert.equal(run('agentSnapshot.team.instance_id'),'team-native');
  // Each visible approval is bound to its team, worker, and request token.
  run("agentSnapshot.team={instance_id:'team-native',phase:'running',summary:'',assignments:[{provider:'hermes',model:'fixture',phase:'running',task:'edit',workspace:'C:/fixture',changes:[],permission:{token:'permission-token',title:'Approve edit',details:'fixture',options:[{id:'deny',kind:'reject_once'}]}}]};renderTeam(agentSnapshot.team)");
  run('if (pending) pending.abort();pending=null'); requests.length=0;
  const stalePermissionPoll=run('refresh()'), stalePermissionReq=take('/api/agents');
  const row=get('team-results').children[0], approval=row.children.find(item=>item.listeners.click);
  assert(approval); const answer=approval.listeners.click(), answerReq=take('/api/team/permission');
  assert.equal(answerReq.path,'/api/team/permission');
  assert.deepEqual(JSON.parse(answerReq.opts.body),{instance_id:'team-native',index:0,token:'permission-token',choice:'deny'});
  reply(answerReq,200,{instance_id:'team-native',phase:'running',summary:'',assignments:[]});await answer;
  assert(requests.some(r=>r.path==='/api/agents'));
  reply(stalePermissionReq,200,{sessions:{},agents:[],team:null}); await stalePermissionPoll;
  assert.equal(run('agentSnapshot.team.instance_id'),'team-native');
  run('if (pending) pending.abort();pending=null'); requests.length=0;
  const staleStopPoll=run('refresh()'), staleStopReq=take('/api/agents');
  const stop=get('team-stop').listeners.click(), goodStop=take('/api/team/stop');
  reply(goodStop,200,{instance_id:'team-native',phase:'stopped',summary:'',assignments:[]}); await stop;
  assert(requests.some(r=>r.path==='/api/agents'));
  reply(staleStopReq,200,{sessions:{},agents:[],team:{instance_id:'team-native',phase:'running'}}); await staleStopPoll;
  assert.equal(run('agentSnapshot.team.phase'),'stopped');
  // Saving never returns the key; later team calls refer to the saved credential.
  run("if (pending) pending.abort();pending=null;teamRows[1].kind.value='direct';teamRows[1].kind.listeners.change();teamRows[1].provider.value='deepseek';teamRows[1].key.value='synthetic-key';teamRows[1].model.value='model-two';teamRows[0].key.value='synthetic-first';teamRows[0].model.value='model-one';renderTeam(agentSnapshot.team)");
  requests.length=0;
  const save=run('teamRows[1].credentials.save.listeners.click()'), saveReq=take('/api/keys/save');
  assert.equal(JSON.parse(saveReq.opts.body).api_key,'synthetic-key');
  run("teamRows[1].key.value='synthetic-new';teamRows[1].key.listeners.input();renderAgents(agentSnapshot)");
  assert(run('teamRows[1].credentials.save.disabled && teamRows[0].credentials.remove.disabled'));
  assert(get('team-start').disabled);
  await run('teamRows[0].credentials.remove.listeners.click()');
  assert(!requests.some(r=>r.path==='/api/keys/delete'));
  reply(saveReq,200,{saved:true}); await save;
  assert.equal(run('teamRows[1].key.value'),'synthetic-new'); assert(!run('teamRows[1].credentials.use.checked'));
  const saveNew=run('teamRows[1].credentials.save.listeners.click()'), saveNewReq=take('/api/keys/save');
  assert.equal(JSON.parse(saveNewReq.opts.body).api_key,'synthetic-new');
  reply(saveNewReq,200,{saved:true}); await saveNew;
  assert.equal(run('teamRows[1].key.value'),''); assert(run('teamRows[1].credentials.use.checked'));
  const storedStart=get('team-start').listeners.click(), storedReq=take('/api/team/start');
  const stored=JSON.parse(storedReq.opts.body).workers[1];
  assert.equal(stored.use_saved,true); assert.equal(stored.api_key,'');
  reply(storedReq,400,{}); await storedStart;
  // A hung credential request releases controls and never reports success.
  ctx.setTimeout=fn=>{ctx.credentialTimeout=fn;return 1};
  ctx.fetch=(path,opts)=>new Promise((resolve,reject)=>{
    requests.push({path,opts,resolve});
    if(opts.signal) opts.signal.addEventListener('abort',()=>reject(Object.assign(new Error('abort'),{name:'AbortError'})));
  });
  run("teamRows[1].key.value='synthetic-timeout';teamRows[1].credentials.use.checked=false");
  const hungSave=run('teamRows[1].credentials.save.listeners.click()'); take('/api/keys/save');
  assert(run('credentialBusy')); ctx.credentialTimeout(); await hungSave;
  assert(!run('credentialBusy')); assert(run("teamRows[1].credentials.status.textContent.includes('結果未確認')"));
  const check=run('teamRows[1].credentials.check.listeners.click()'), checkReq=take('/api/keys/status');
  reply(checkReq,200,{saved:true}); await check;
  assert(run("teamRows[1].credentials.status.textContent.includes('無法檢查其內容')"));
  // Logout and a fresh login cannot inherit a permanently blocked operation.
  const hungAgain=run('teamRows[1].credentials.save.listeners.click()'); take('/api/keys/save');
  run('signedOut()'); newSession(); ctx.credentialTimeout(); await hungAgain;
  assert(!run('credentialBusy'));
  console.log('independent team UI checks passed');
})().catch(error=>{console.error(error);process.exitCode=1});
''', encoding='utf-8')
    job = JobProcess([binary, str(script), str(ROOT / 'web/static/app.js')], cwd=tmp_path, capture_output=True)
    try:
        job.resume()
        code = job.wait(10)
        assert job.wait_empty(3)
        stdout = job.stdout.read()
        assert code == 0
        assert b'independent team UI checks passed' in stdout
    finally:
        job.close()
