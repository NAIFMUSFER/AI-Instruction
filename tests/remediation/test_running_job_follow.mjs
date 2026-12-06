import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {ownerText} from '../../public/app/ui/brief-review.mjs';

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

function open({stored=null,running,brief=''}){
  const begun=[],inputs=[];let polled=0;
  const box={value:brief,dispatchEvent:event=>inputs.push(event.type)};
  const context=vm.createContext({
    localStorage:{getItem:()=>stored?JSON.stringify(stored):null},jobKey:()=>'job',
    state:{running_job:running},pendingJob:null,Date,Number,JSON,Event:class{constructor(type){this.type=type;}},
    beginJob(id,saved){begun.push({id,saved:JSON.parse(JSON.stringify(saved))});context.pendingJob=id;},
    $:id=>id==='cwBrief'?box:{hidden:true},setBusy(){},safeError(){},autoPoll:async()=>{polled++;},ownerWords:ownerText,
  });
  vm.runInContext(follow+restore,context);
  return {begun,polled,box,inputs};
}
const JOB='3cd9ccbe-2bd5-4d8c-9749-042099a2eeb1';
{
  // Launch test 2026-12-02: the clock counts from the job's start and says so
  // («الوقت منذ إرسال الطلب»), on any device; the job's kind travels with it.
  const at='2026-11-28T19:59:16.492707+00:00';
  const {begun,polled}=open({running:{id:JOB,design:true,created_at:at,kind:'design'}});
  assert.deepEqual(begun,[{id:JOB,saved:{startedAt:Date.parse(at),fromSubmission:true,design:true,kind:'design'}}]);
  assert.equal(polled,1,'it is polled at once');
  console.log('PASS: opening the project follows its running design, timed from when it started');
}
{
  // Launch test 2026-12-02: another device found the description box empty.
  const brief='فيلا من دورين على أرض ٢٠×٣٠ م';
  const filled=open({running:{id:JOB,design:true,created_at:'2026-11-28T19:59:16Z',kind:'design',brief}});
  assert.equal(filled.box.value,brief,'the brief the design was given comes back to an empty box');
  assert.deepEqual(filled.inputs,['input'],'as typed: the editor and counters follow it');
  const kept=open({running:{id:JOB,design:true,created_at:'2026-11-28T19:59:16Z',kind:'design',brief},brief:'وصفي الحالي'});
  assert.equal(kept.box.value,'وصفي الحالي','a description already in the box is never replaced');
  const edit=open({running:{id:JOB,design:false,created_at:'2026-11-28T19:59:16Z',kind:'chat_edit',brief:'وسّع المجلس'}});
  assert.equal(edit.box.value,'','a written edit\'s request is not a description');
  // Launch test round 3 (L3-6): a quick generation's request carries the lines the page adds
  // («نوع المشروع: …», the flats and rooms of the card); the box gets the owner's words.
  const quick=open({running:{id:JOB,design:false,created_at:'2026-11-28T19:59:16Z',kind:'generate',
    brief:brief+'\n\nنوع المشروع: سكني / عمارة / فيلا\nإجمالي الشقق: 6\nعدد الشقق في كل دور: 2'}});
  assert.equal(quick.box.value,brief,'the owner\'s words, not the lines the page added');
  console.log('PASS: the running design\'s description fills an empty box, never a written one');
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
