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
