import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

// Audit 2026-11-29: one page open read the same 370 KB project state three times
// (the workspace, «تحديث» and the locks panel), so a phone waited 7 s on 4G. A
// state read is now shared for 3 s, under the asked and the answered revision,
// by the workspace and the locks panel; any other action drops it first.
const source=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
const start=source.indexOf('const STATE_TTL_MS=');
const end=source.indexOf('async function fetchApi(');
assert.ok(start>0&&end>start,'the shared state reader is found');
const code=source.slice(start,end);

function page(){
  const calls=[];let clock=1000;const gates=[];
  const window={ACS:{projectId:'P1'}};
  const context=vm.createContext({window,Map,Promise,Object,
    Date:{now:()=>clock},
    fetchApi:(body,commands)=>{calls.push([body.action,body.revision_id||null,commands]);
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
