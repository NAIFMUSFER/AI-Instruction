import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

// A design keeps running in its Managed Agents session for half an hour or more.
// Live 2026-11-28 the owner started one on his phone; a job is only followed
// where its id was saved in that browser's storage. The project's state now
// names its one running job, and opening the project follows it on any device.
const source=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
const start=source.indexOf("  try{const saved=JSON.parse(localStorage.getItem(jobKey())");
const end=source.indexOf('  listGenerated();',start);
assert.ok(start>0&&end>start,'the restore code on opening a project is found');
const restore=source.slice(start,end);
// The follow itself is one helper, shared with «تحديث» (live 2026-11-29).
const fStart=source.indexOf('function followRunning(){'),fEnd=source.indexOf('\n}\n',fStart)+3;
assert.ok(fStart>0&&fEnd>fStart,'the follow helper is found');
const follow=source.slice(fStart,fEnd);

function open({stored=null,running}){
  const begun=[];let polled=0;
  const context=vm.createContext({
    localStorage:{getItem:()=>stored?JSON.stringify(stored):null},jobKey:()=>'job',
    state:{running_job:running},pendingJob:null,Date,Number,JSON,
    beginJob(id,saved){begun.push({id,saved:JSON.parse(JSON.stringify(saved))});context.pendingJob=id;},
    $:()=>({hidden:true}),setBusy(){},safeError(){},autoPoll:async()=>{polled++;},
  });
  vm.runInContext(follow+restore,context);
  return {begun,polled};
}
const JOB='3cd9ccbe-2bd5-4d8c-9749-042099a2eeb1';
{
  const at='2026-11-28T19:59:16.492707+00:00';
  const {begun,polled}=open({running:{id:JOB,design:true,created_at:at}});
  assert.deepEqual(begun,[{id:JOB,saved:{startedAt:Date.parse(at),fromSubmission:false,design:true}}]);
  assert.equal(polled,1,'it is polled at once');
  console.log('PASS: opening the project follows its running design, timed from when it started');
}
{
  const {begun}=open({stored:{jobId:'saved-here',startedAt:1},running:{id:JOB,design:true,created_at:null}});
  assert.deepEqual(begun.map(b=>b.id),['saved-here'],'a job this browser saved is followed as before');
  console.log('PASS: a job saved in this browser keeps priority');
}
{
  const {begun,polled}=open({running:null});
  assert.deepEqual([begun,polled],[[],0]);
  const later=open({running:{id:JOB,design:false,created_at:'2999-01-01T00:00:00Z'}});
  assert.ok(Math.abs(later.begun[0].saved.startedAt-Date.now())<5000,'a start time in the future is not trusted');
  assert.equal(later.begun[0].saved.design,false);
  console.log('PASS: nothing is followed without a running job, and a bad start time falls back to now');
}
