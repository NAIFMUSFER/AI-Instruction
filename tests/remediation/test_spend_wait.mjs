// FB-02, the general manager's decision of 2026-12-15: a paid start refused by
// the day's AI spending limit with the member's place in line («أنت رقم N في
// الانتظار») is asked again by itself every 30 seconds while the page is open,
// with a way to stop waiting (public/app/ui/spend-wait.mjs); the server keeps the
// place only while it is asked again within two minutes. And the money ledger's
// two refusals (SPEND_DAILY_CAP_REACHED 409, SPEND_LEDGER_UNAVAILABLE 503) are
// clean refusals for the page: no «لم يصل تأكيد الطلب» before them
// (design-status.mjs refusedByServer). No browser, no network: a fake document
// and a fake clock.
//
//   node tests/remediation/test_spend_wait.mjs
import assert from 'node:assert/strict';
import {DESIGN_WAIT,STOPPED,STOP_LABEL,WAIT_MS,inLine,placeIn,waitText} from '../../public/app/ui/spend-wait.mjs';
import * as status from '../../public/app/ui/design-status.mjs';

const ARABIC=/[؀-ۿ]/;
// The server's refusal as the page receives it (acs_spend_ledger.place_text).
const refusal=(n,code='SPEND_DAILY_CAP_REACHED',status=409)=>Object.assign(new Error(
  'بلغ إنفاق اليوم على الذكاء الاصطناعي حدّه المسموح، فلم يبدأ الطلب. أنت رقم '+n+' في الانتظار لهذا النوع من الطلبات. '
  +'أعد المحاولة بعد قليل؛ ويبقى مكانك محفوظًا ما دمت تعيد المحاولة خلال دقيقتين.'),{code,status});

// A document with the status line and whatever is put after it.
function page(){
  const after=[];
  const line={id:'cwStatus',after(node){after.push(node);node.parentList=after;}};
  const doc={getElementById:id=>id==='cwStatus'?line:null,
    createElement:tag=>({tag,remove(){const i=after.indexOf(this);if(i>=0)after.splice(i,1);}})};
  return {doc,line,after};
}
// A clock the test moves by hand: each wait is recorded with its length.
function clock(){
  const waits=[];let next=1;
  return {waits,later:(fn,ms)=>{const id=next++;waits.push({id,ms,fn,live:true});return id;},
    cancel:id=>{const w=waits.find(x=>x.id===id);if(w)w.live=false;},
    tick(){const w=waits.find(x=>x.live);assert.ok(w,'a wait is running');w.live=false;w.fn();}};
}

let passed=0;
async function test(name,fn){await fn();passed++;console.log('PASS '+name);}

await test('the place is read from the refusal of the day\'s limit only',async()=>{
  assert.equal(placeIn(refusal(3)),3);
  assert.equal(placeIn(refusal(2,'PHOTOREAL_DAILY_CAP_REACHED')),2,'a photo\'s path has its line too');
  assert.equal(placeIn(refusal(3,'SPEND_LEDGER_UNAVAILABLE',503)),0,'the ledger not answering is no place');
  assert.equal(placeIn(Object.assign(new Error('بلغ إنفاق اليوم حدّه المسموح، فلم يبدأ الطلب.'),{code:'SPEND_DAILY_CAP_REACHED'})),0,
    'a refusal that names no place (no member) does not wait');
  assert.equal(placeIn(null),0);
});

await test('in line: the place is shown with a stop button, and after 30 seconds the start is asked again',async()=>{
  const {doc,after}=page(),time=clock(),shown=[];
  const again=inLine(refusal(4),text=>shown.push(text),{doc,later:time.later,cancel:time.cancel});
  assert.deepEqual(shown,[waitText(4)]);
  assert.match(shown[0],/أنت رقم 4 في الانتظار/);
  assert.match(shown[0],/كل 30 ثانية/);
  assert.match(shown[0],/لم يبدأ طلبك بعد/);
  // A design's description may have been sent and read before its start is refused (ui/brief-list.mjs).
  for(const text of [shown[0],STOPPED])assert.doesNotMatch(text,/يُرسل/);
  assert.equal(time.waits[0].ms,30000);
  assert.equal(WAIT_MS,30000);
  assert.equal(after.length,1,'«أوقف الانتظار» stands under the status line');
  assert.deepEqual([after[0].tag,after[0].type,after[0].textContent],['button','button','أوقف الانتظار']);
  time.tick();
  assert.equal(await again,true,'asked again');
  assert.equal(after.length,0,'the button goes with the wait');
});

await test('stopping: nothing more is asked, and the refusal says the member stopped',async()=>{
  const {doc,after}=page(),time=clock(),e=refusal(1);
  const again=inLine(e,()=>{},{doc,later:time.later,cancel:time.cancel});
  after[0].onclick();
  assert.equal(await again,false);
  assert.equal(time.waits.filter(w=>w.live).length,0,'the 30-second wait is cancelled');
  assert.equal(after.length,0);
  assert.equal(e.message,STOPPED);
  assert.match(STOPPED,/لم يبدأ طلبك/,'said as a refusal: the page adds nothing to it');
  assert.match(STOPPED,/خلال دقيقتين/,'the place is kept two minutes, as the server keeps it');
});

await test('a refusal with no place, or any other error, does not wait',async()=>{
  const {doc,after}=page(),time=clock(),shown=[];
  for(const e of [refusal(2,'SPEND_LEDGER_UNAVAILABLE',503),Object.assign(new Error('x'),{code:'PLAN_GEOMETRY_ROOM_OVERLAP',status:409}),new Error('network')]){
    assert.equal(await inLine(e,t=>shown.push(t),{doc,later:time.later,cancel:time.cancel}),false);
  }
  assert.deepEqual([shown,after,time.waits],[[],[],[]]);
});

await test('a photo bar puts the button after its own note',async()=>{
  const {doc}=page(),time=clock(),placed=[];
  const note={after:node=>placed.push(node)};
  const again=inLine(refusal(2,'PHOTOREAL_DAILY_CAP_REACHED'),()=>{},{near:note,doc,later:time.later,cancel:time.cancel});
  assert.equal(placed.length,1);
  time.tick();
  assert.equal(await again,true);
});

await test('every word the member reads is Arabic',async()=>{
  for(const text of [waitText(1),STOPPED,STOP_LABEL])assert.match(text,ARABIC);
});

await test('the ledger\'s two refusals are clean refusals whatever their status (no «لم يصل تأكيد الطلب»)',async()=>{
  const {refusedByServer}=status;
  assert.equal(refusedByServer(Object.assign(new Error('x'),{code:'SPEND_LEDGER_UNAVAILABLE',status:503})),true);
  assert.equal(refusedByServer(Object.assign(new Error('x'),{code:'SPEND_DAILY_CAP_REACHED',status:409})),true);
  assert.equal(refusedByServer(Object.assign(new Error('x'),{code:'STORE_UNAVAILABLE',status:503})),false,
    'another 5xx may have left a job: followed, not refused');
  assert.equal(refusedByServer(Object.assign(new Error('x'),{code:'SPEND_LEDGER_UNAVAILABLE',status:0})),false,
    'no answer from the server is never a refusal');
  assert.equal(refusedByServer(Object.assign(new Error('x'),{code:'SPEND_LEDGER_UNAVAILABLE'})),false);
  assert.equal(refusedByServer(Object.assign(new Error('x'),{code:'GENERATION_BUSY',status:503})),true,'full before admission, no job to follow');
  assert.equal(refusedByServer(Object.assign(new Error('x'),{code:'GENERATION_BUSY',status:409})),true,'a 4xx as before');
  assert.equal(refusedByServer(Object.assign(new Error('x'),{code:'ACS_TIMEOUT',status:408})),false,'408 as before');
  assert.equal(status.inLine,inLine,'the page imports the line with its design-status helpers');
});

await test('a design paused at its cost step and waiting for the day\'s limit says so, with its work kept and the reset in Saudi time',async()=>{
  // FB-02 round 3: the job's progress.spend_wait (acs_designer_workspace.advance).
  assert.match(DESIGN_WAIT,ARABIC);
  assert.doesNotMatch(DESIGN_WAIT,/[A-Za-z٠-٩]/,'plain Arabic, one digit style');
  for(const words of ['توقف المصمم مؤقتًا','ولم يُنفق شيئًا بعده','عملك محفوظ','يكمل المصمم وحده حين يتسع الحد','ولو أغلقت هذه الصفحة',
    'يتجدد الحد يوميًا الساعة 3 فجرًا بتوقيت السعودية'])assert.ok(DESIGN_WAIT.includes(words),words);
  assert.equal(status.DESIGN_WAIT,DESIGN_WAIT,'the page imports it with its design-status helpers');
});

console.log(`spend wait: ${passed} passed`);
