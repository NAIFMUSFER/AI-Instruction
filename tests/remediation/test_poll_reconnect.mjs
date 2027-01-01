import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {transientPoll} from '../../public/app/ui/design-status.mjs';

// Live 2026-11-29: the owner followed a design on his iPhone, left Safari for a
// moment while online, and came back to «انقطع الاتصال. اضغط متابعة المهمة»: iOS
// suspends a page in the background and cuts its request, and one failed status
// check stopped the follow-up until he pressed. A passing failure is now asked
// again by itself, and the page asks at once when it is shown again.
const source=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
const start=source.indexOf('let pollFailures=0');
const end=source.indexOf('\n',source.indexOf('function pollNow(){',start))+1;
assert.ok(start>0&&end>start,'the reconnect code is found');
const code=source.slice(start,end);

function page({answers,busy=false}){
  const timers=[],statuses=[],phases=[];let calls=0;
  const context=vm.createContext({
    pendingJob:'J1',progressState:{},busy,pollTimer:null,Number,Math,transientPoll,
    setTimeout:(fn,delay)=>{timers.push({fn,delay});return timers.length;},clearTimeout:()=>{},
    poll:async()=>{const answer=answers[Math.min(calls,answers.length-1)];calls++;if(answer)throw answer;},
    progressPhase:phase=>phases.push(phase),status:(text,bad=false)=>statuses.push([text,bad]),
    ownerMessage:(code,message,fallback)=>message||fallback,
  });
  vm.runInContext(code+';globalThis.api={autoPoll,pollNow,failures:()=>pollFailures};',context);
  return {context,timers,statuses,phases,calls:()=>calls};
}
const lost=Object.assign(new Error('تعذّر الاتصال. تحقق من الإنترنت وحاول مجددًا؛ لم تُحذف جلستك.'),{code:'AUTH_NETWORK',status:0});

{
  const t=page({answers:[lost,null]});
  await t.context.api.autoPoll();
  assert.deepEqual(t.statuses.at(-1),['جارٍ إعادة الاتصال بالخادم…',false],'no alarm for one cut request');
  assert.deepEqual(t.phases,['RECONNECTING']);
  assert.equal(t.timers.at(-1).delay,1500,'asked again within seconds');
  await t.timers.at(-1).fn();
  assert.equal(t.calls(),2);assert.equal(t.context.api.failures(),0,'a good answer resets the count');
  console.log('PASS: a request cut by the phone is asked again by itself, quietly');
}
{
  const t=page({answers:[lost]});
  for(let i=0;i<6;i++){await (i?t.timers.at(-1).fn():t.context.api.autoPoll());}
  assert.deepEqual(t.timers.map(x=>x.delay),[1500,8000,16000,30000,30000,30000],'less often, never more than every 30 s, never given up');
  assert.equal(t.phases.at(-1),'OFFLINE');
  assert.deepEqual(t.statuses.at(-1),['لا نصل إلى الخادم منذ دقائق. نعيد المحاولة تلقائيًا، ويمكنك الضغط على متابعة المهمة.',true]);
  console.log('PASS: a longer outage is said plainly after a few minutes while the page keeps asking');
}
{
  for(const refusal of [{code:'AUTH_REQUIRED',status:401,message:'انتهت جلسة الدخول. أعد تحميل الصفحة لتسجيل الدخول؛ نسخك محفوظة.'},
    {code:'REVISION_NOT_FOUND',status:404,message:'لا توجد هذه المهمة.'}]){
    const t=page({answers:[Object.assign(new Error(refusal.message),refusal)]});
    await t.context.api.autoPoll();
    assert.equal(t.timers.length,0,'a refusal is not retried: '+refusal.code);
    assert.deepEqual(t.statuses.at(-1),[refusal.message,true]);
  }
  console.log('PASS: a refusal (signed out, unknown job) still stops and says why');
}
{
  const t=page({answers:[null]});
  t.context.api.pollNow();
  assert.deepEqual(t.timers.map(x=>x.delay),[0],'shown again: asked at once');
  const busy=page({answers:[null],busy:true});busy.context.api.pollNow();
  assert.equal(busy.timers.length,0,'not while a start or another action is in flight');
  const none=page({answers:[null]});none.context.pendingJob=null;none.context.api.pollNow();
  assert.equal(none.timers.length,0,'nothing to follow, nothing asked');
  let release;const slow=page({answers:[null]});
  let asked=0;slow.context.poll=()=>{asked++;return new Promise(resolve=>{release=resolve;});};
  const first=slow.context.api.autoPoll();await slow.context.api.autoPoll();release();await first;
  assert.equal(asked,1,'a second check while one is in flight is skipped');
  console.log('PASS: returning to the page asks at once, and two checks never overlap');
}
{
  assert.ok(source.includes("document.addEventListener('visibilitychange',()=>{if(document.visibilityState!=='visible'){hiddenAt=Date.now();return;}pollNow();"),'shown again');
  assert.ok(source.includes("window.addEventListener('pageshow',event=>{if(event.persisted)pollNow();});"),'back from the page cache');
  assert.ok(source.includes("window.addEventListener('online',pollNow);"),'back online');
  assert.ok(source.includes('  schedulePoll(pollDelay(job,document.hidden));   // audit SC-08\n}'),'a running job is followed through the same scheduler');
  assert.ok(!source.includes("انقطع الاتصال. اضغط متابعة المهمة عند عودة الشبكة."),'the dead-end message is gone');
  assert.ok(source.includes("if(followRunning()){status('فتحنا آخر نسخة محفوظة، ونتابع التصميم الجاري.');schedulePoll(0);}"),'«تحديث» follows a running design too');
  console.log('PASS: the page wires visibility, the page cache, going online and «تحديث» to the follow-up');
}

// Live 1 January 2027: a start pressed while the connection was cut. The server never had the request, and the page kept
// «المهمة غير متاحة لهذا الحساب والمشروع.» with the start switched off until he cleared it by hand.
const from=source.indexOf('async function poll(){'),to=source.indexOf('\n}\n',source.indexOf('async function notArrived(){',from))+3;
assert.ok(from>0&&to>from,'the code of an unknown job is found');
function unknown({unseen=true,answers,refresh=null,running=false}){
  const said=[],polls=[],nodes={},t={now:1000,freed:0,offered:0,handled:[],forgot:[]};let calls=0;
  const context=vm.createContext({pendingJob:'J1',pollTimer:null,busy:false,progressState:{unseen},Object,
    Date:{now:()=>t.now},$:id=>nodes[id]??={hidden:true},clearTimeout:()=>{},
    api:async()=>{const a=answers[Math.min(calls++,answers.length-1)];if(a instanceof Error)throw a;return {job:a};},
    handleJob:async job=>{t.handled.push(job);},progressPhase:()=>{},status:(text,bad=false)=>said.push([text,bad]),
    schedulePoll:ms=>polls.push(ms),dropSharedState:()=>{},refresh:async()=>{if(refresh)throw refresh;},
    stopProgress:()=>{context.progressState=null;},forgetOwnJob:id=>t.forgot.push(id),followRunning:()=>running,
    offerFailureActions:()=>{t.offered++;},setBusy:()=>{t.freed++;}});
  vm.runInContext(source.slice(from,to)+';globalThis.ask=poll;',context);
  return {context,said,polls,nodes,t};
}
const noJob=Object.assign(new Error('المهمة غير متاحة لهذا الحساب والمشروع.'),{code:'REVISION_NOT_FOUND',status:404});
{
  const p=unknown({answers:[noJob]});
  await p.context.ask();
  assert.deepEqual(p.polls,[5000],'the request may still be on its way: asked again');
  assert.equal(p.context.pendingJob,'J1');assert.match(p.said.at(-1)[0],/نتأكد هل وصل طلبك/);
  p.t.now+=12000;await p.context.ask();assert.deepEqual(p.polls,[5000,5000]);
  p.t.now+=9000;await p.context.ask();
  assert.equal(p.context.pendingJob,null,'the start is his again');assert.deepEqual(p.t.forgot,['J1']);
  assert.equal(p.t.freed,1);assert.equal(p.t.offered,1,'a run that failed before offers its ways on again');
  assert.match(p.said.at(-1)[0],/لم يصل طلبك إلى الخادم.*لم يبدأ شيء ولم يُحتسب عليك/);
  assert.notEqual(p.nodes.cwDismissJob?.hidden,false);assert.equal(p.polls.length,2);
  console.log('PASS: a start the server never had is asked about, then said plainly, and the start is free');
}
{
  const p=unknown({answers:[noJob,{id:'J1',state:'RUNNING'}]});
  await p.context.ask();p.t.now+=6000;await p.context.ask();
  assert.equal(p.t.handled.length,1,'a request that arrived late is followed');assert.equal(p.context.pendingJob,'J1');
  const late=unknown({answers:[noJob],running:true});
  await late.context.ask();late.t.now+=21000;await late.context.ask();
  assert.deepEqual(late.polls,[5000,0],'a run the project shows is followed');assert.equal(late.said.length,1,'nothing is said to have failed');
  console.log('PASS: a request that arrived after all is followed');
}
{
  const p=unknown({answers:[noJob],refresh:lost});
  await p.context.ask();p.t.now+=21000;await p.context.ask();
  assert.equal(p.context.pendingJob,'J1','nothing is decided while the server cannot be reached');assert.deepEqual(p.polls,[5000,5000]);
  const known=unknown({unseen:false,answers:[noJob]});
  await assert.rejects(known.context.ask(),e=>e.code==='REVISION_NOT_FOUND');
  assert.equal(known.nodes.cwDismissJob.hidden,false,'a job the server once had is never said not to have begun');assert.equal(known.context.pendingJob,'J1');
  console.log('PASS: a job the server once confirmed keeps its own message');
}
