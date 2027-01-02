import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {fillDesignerFields} from '../../public/app/ui/building-type.mjs';

// Audit 2026-11-29: one page open read the same 370 KB project state three times
// (the workspace, «تحديث» and the locks panel), so a phone waited 7 s on 4G. A
// state read is now shared for 3 s, under the asked and the answered revision,
// by the workspace and the locks panel; any other action drops it first.
const source=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
const start=source.indexOf('const STATE_TTL_MS=');
const end=source.indexOf('async function fetchApi(');
assert.ok(start>0&&end>start,'the shared state reader is found');
const code=source.slice(start,end);

function page(refusals=[]){
  const calls=[];let clock=1000;const gates=[];
  const window={ACS:{projectId:'P1'}};
  const context=vm.createContext({window,Map,Promise,Object,journey:()=>{},
    Date:{now:()=>clock},setTimeout:fn=>gates.push(fn),arrivedAfterAll:async()=>null,
    fetchApi:(body,commands)=>{calls.push([body.action,body.revision_id||null,commands]);
      if(refusals.length)return Promise.reject(Object.assign(new Error('refused'),{code:refusals.shift()}));
      return new Promise(resolve=>gates.push(()=>resolve(body.action==='state'?{revision_id:body.revision_id||'R9',head:'R9'}:{ok:true})));},
  });
  vm.runInContext('let projectId="P1";'+code+';globalThis.api=api;',context);
  return {context,window,calls,gates,tick:ms=>{clock+=ms;},flush:async()=>{while(gates.length)gates.shift()();await new Promise(r=>setImmediate(r));}};
}

{
  const t=page();
  const a=t.context.api({action:'state'}),b=t.context.api({action:'state'}),c=t.window.ACS_WORKSPACE_STATE({action:'state'});
  await t.flush();
  assert.deepEqual(await Promise.all([a,b,c]).then(v=>v.map(x=>x.revision_id)),['R9','R9','R9']);
  assert.equal(t.calls.length,1,'one request for three readers on open');
  await t.context.api({action:'state',revision_id:'R9'});
  assert.equal(t.calls.length,1,'the locks panel asking for the answered revision gets the same read');
  const u=page();
  u.context.api({action:'state',revision_id:'R9'});await u.flush();
  await u.context.api({action:'state'});
  assert.equal(u.calls.length,1,'the head asked for without its id reuses the read of that head revision');
  console.log('PASS: the workspace, «تحديث» and the locks panel share one state read');
}
{
  const t=page();
  t.context.api({action:'state'});await t.flush();
  t.tick(3500);t.context.api({action:'state'});await t.flush();
  assert.equal(t.calls.length,2,'after 3 s the state is read again');
  t.context.api({action:'job',job_id:'J'});t.context.api({action:'state'});await t.flush();
  assert.deepEqual(t.calls.slice(2).map(c=>c[0]),['job','state'],'any other action drops the shared read');
  console.log('PASS: the shared read lasts 3 s and any change drops it');
}
{
  const t=page();
  const before=t.context.api({action:'state'});
  t.context.api({action:'design',job_id:'J'});   // a change sent while the read is in flight
  await t.flush();await before;
  t.context.api({action:'state',revision_id:'R9'});await t.flush();
  assert.equal(t.calls.filter(c=>c[0]==='state').length,2,'a read answered after a change is not kept');
  t.window.ACS.projectId='P2';
  assert.equal(t.window.ACS_WORKSPACE_STATE({action:'state'}),null,'another project falls back to its own read');
  console.log('PASS: a read that crossed a change is not reused, and another project is never served this one');
}
{
  const t=page(['STATE_BUSY']);
  const first=t.context.api({action:'state'});
  t.tick(16000);
  const second=t.window.ACS_WORKSPACE_STATE({action:'state'});
  assert.equal(t.calls.length,1,'expiry starts at completion even when opening a project takes over 3s');
  await t.flush();await t.flush();await t.flush();
  assert.deepEqual((await Promise.all([first,second])).map(o=>o.head),['R9','R9']);
  assert.equal(t.calls.length,2,'one shared retry for the whole page');
  const busy=page(['STATE_BUSY','STATE_BUSY']);
  const failed=assert.rejects(busy.context.api({action:'state'}),{code:'STATE_BUSY'});
  await busy.flush();await busy.flush();await failed;
  assert.equal(busy.calls.length,2);
  const denied=page(['PROJECT_ACCESS_DENIED']);
  await assert.rejects(denied.context.api({action:'state'}),{code:'PROJECT_ACCESS_DENIED'});
  assert.equal(denied.calls.length,1);
  console.log('PASS: slow state reads coalesce, only a busy read is retried, at most once');
}
{
  const t=page(['STATE_BUSY']);
  const failed=assert.rejects(t.context.api({action:'state'}),{code:'STATE_BUSY'});
  await t.flush();
  t.window.ACS.authSession={user:{id:'another'}};
  await t.flush();await failed;
  assert.equal(t.calls.length,1,'no retry after account switch');
  const old=assert.rejects(t.context.api({action:'state'}));
  t.window.ACS.projectId='P2';
  await t.flush();await old;
  const w=page(['STATE_BUSY']);
  await assert.rejects(w.context.api({action:'design'}),{code:'STATE_BUSY'});
  assert.equal(w.calls.length,1,'no retry for a paid request');
  console.log('PASS: a delayed answer cannot cross accounts or projects, writes are never repeated');
}
{
  // CI 2026-11-29: a lock is sent by the locks panel itself, not through api();
  // «تحديث» then got the pre-lock head from the shared read and the lock never showed.
  const t=page();
  t.context.api({action:'state'});await t.flush();
  t.window.ACS_WORKSPACE_STATE_DROP();
  t.context.api({action:'state'});await t.flush();
  assert.equal(t.calls.length,2,'after a lock command the head is read again');
  const locks=fs.readFileSync('public/app/ui/connected-semantic-locks.mjs','utf8');
  const submit=locks.slice(locks.indexOf('async function submit('),locks.indexOf('function lockedSelectors('));
  assert.ok(/drop\(\);\s*try \{[\s\S]*plan\/commands[\s\S]*\} finally \{\s*drop\(\);/.test(submit),'the locks panel drops the shared read before and after its command');
  assert.ok(source.includes("$('cwReload').addEventListener('click',()=>run(async()=>{dropSharedState();await refresh();"),
    '«تحديث» reads the newest copy: another device may have changed the project within the 3 s');
  console.log('PASS: a lock sent by the locks panel, or «تحديث», drops the shared read');
}
{
  // QA 2026-12-08 (FE-7): after a resize or a lock the plan was redrawn from the
  // command's answer, which carries no doors, dock lines or clear sizes, so the
  // rooms showed axis sizes and the dock doors left until a reload. The answer is
  // filled from the state read of the same version before the plan is drawn.
  const begin=source.indexOf('const VIEW_KEYS=');
  const stop=source.indexOf('async function renderState(');
  assert.ok(begin>0&&stop>begin,'the command answer filler is found');
  const calls=[];let answer=null,fail=false;
  const context=vm.createContext({Object,fillDesignerFields,
    api:async body=>{calls.push(body);if(fail)throw new Error('offline');return answer;}});
  vm.runInContext(source.slice(begin,stop)+';globalThis.withView=withView;',context);
  const command={revision_id:'R2',head:'R2',review_packet:{},semantic_diff:{changes:1},edit_notes:['n']};
  answer={revision_id:'R2',head:'R2',review_packet:{},semantic_diff:null,openings:[{kind:'dock'}],
    room_sizes:{clear:{'g/hall':[39.6,57.6]}},review_findings:[{code:'X'}],planning_assumptions:['a'],
    brief_judgement:{demands:[{words:'مجلس',state:'met'}]},brief:'مستودع',requirements:[],last_failed_job:{id:'J'},
    designer_daily_limit:3,designer_remaining:1,designer_pending:1};
  const filled=await context.withView(command);
  assert.equal(JSON.stringify(calls),JSON.stringify([{action:'state',revision_id:'R2'}]),'the same version is read, by its id');
  assert.deepEqual(filled.openings,[{kind:'dock'}],'the dock doors come back');
  assert.deepEqual(filled.room_sizes,{clear:{'g/hall':[39.6,57.6]}},'the clear sizes come back');
  assert.equal(filled.review_findings.length,1);assert.deepEqual(filled.planning_assumptions,['a']);
  assert.equal(filled.brief_judgement.demands.length,1,'his request item by item stays on the page after an approval');
  assert.deepEqual(filled.semantic_diff,{changes:1},'what the command answered stays');
  assert.deepEqual(filled.edit_notes,['n']);
  assert.deepEqual([filled.designer_daily_limit,filled.designer_remaining,filled.designer_pending],[3,1,1],
    'the balance and pending count come from the fresh state of the same revision');
  assert.ok(!Object.hasOwn(filled,'last_failed_job'),'a past failure is not brought back by the fill');
  calls.length=0;
  assert.equal(await context.withView(answer),answer,'a state read is drawn as it is');
  assert.equal(calls.length,0,'and is not read twice');
  answer={revision_id:'R1',openings:[]};
  assert.equal(await context.withView(command),command,'a read of another version is not mixed in');
  fail=true;
  assert.equal(await context.withView(command),command,'an unanswered read leaves the answer as it was');
  const render=source.slice(stop,source.indexOf('async function refresh('));
  assert.ok(/data=await withView\(data\);\s*if\(epoch!==revisionEpoch\)return;\s*const parsed=/.test(render),
    'every redraw is filled before the plan is parsed and drawn');
  console.log('PASS: a resize, a lock or an approval redraws the plan as the first draw did (doors, docks, clear sizes)');
}
