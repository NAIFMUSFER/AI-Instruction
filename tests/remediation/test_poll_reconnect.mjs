import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {ARRIVED,START_TOLD,lostWords,startFate,transientPoll} from '../../public/app/ui/design-status.mjs';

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
// Its second cause is the server's: the job is written last, so "no such job" was no proof that nothing began.
const from=source.indexOf('async function poll(){'),to=source.indexOf('\n',source.indexOf('function followLost(){',from))+1;
assert.ok(from>0&&to>from,'the code of a start without an answer is found');
function unseen({seen=false,kind='generate',answers,edit='',brief='فيلا دورين'}){
  const said=[],polls=[],nodes={cwBrief:{value:brief},cwChat:{value:edit}},t={now:1000,freed:0,offered:0,handled:[],forgot:[],refused:[],began:[],phases:[],key:'key'};let calls=0;
  const next=()=>{const a=answers[Math.min(calls++,answers.length-1)];if(a instanceof Error)throw a;return {job:a};};
  const later=[],store=new Map([['key',JSON.stringify({jobId:'J1',startedAt:5,kind,words:'w'})]]);
  const context=vm.createContext({pendingJob:'J1',pollTimer:null,busy:false,progressState:{unseen:!seen,kind},Object,Error,Set,transientPoll,START_TOLD,startFate,lostWords,ARRIVED,
    JSON,jobKey:()=>t.key,localStorage:{getItem:k=>store.get(k)??null},setTimeout:(run,ms)=>later.push([run,ms]),beginJob:(id,saved)=>{context.pendingJob=id;context.progressState={unseen:true,kind:saved.kind};t.began.push([id,saved]);},
    Date:{now:()=>t.now},$:id=>nodes[id]??={hidden:true},clearTimeout:()=>{},api:async()=>next(),fetchApi:async()=>next(),
    handleJob:async job=>{t.handled.push(job);},progressPhase:phase=>t.phases.push(phase),status:(text,bad=false,more={})=>said.push([text,bad,more]),
    schedulePoll:ms=>polls.push(ms),stopProgress:()=>{context.progressState=null;},forgetOwnJob:id=>t.forgot.push(id),
    refusedGeneration:async(e,what)=>{t.refused.push([e.message,what]);context.pendingJob=null;},
    offerFailureActions:()=>{t.offered++;},setBusy:()=>{t.freed++;}});
  vm.runInContext(source.slice(from,to)+';globalThis.ask=poll;globalThis.again=arrivedAfterAll;globalThis.lost=()=>lostStart?.jobId??null;globalThis.follow=followLost;',context);
  return {context,said,polls,nodes,t,later,step:async(ms=5000)=>{t.now+=ms;await context.ask();}};
}
const noJob=Object.assign(new Error('المهمة غير متاحة لهذا الحساب والمشروع.'),{code:'REVISION_NOT_FOUND',status:404});
const onItsWay=Object.assign(new Error('وصل طلبك إلى الخادم، ونجهّزه الآن. لا ترسل طلبًا جديدًا.'),{code:'START_BEING_ADMITTED',status:409});
const noQuota=Object.assign(new Error('تعذّر التحقق من حصة التوليد. حاول لاحقًا.'),{code:'START_REFUSED',status:409});
{
  const p=unseen({answers:[noJob]});
  await p.context.ask();
  assert.deepEqual(p.polls,[5000],'the request may still be travelling: asked again');
  assert.equal(p.context.pendingJob,'J1');assert.match(p.said.at(-1)[0],/نتأكد هل وصل طلبك/);
  await p.step();await p.step();
  assert.deepEqual(p.said.map(s=>s[2].toast),[undefined,false,false],'said once; the line stays and no banner comes back');
  await p.step();
  assert.equal(p.context.pendingJob,null,'the start is his again');assert.deepEqual(p.t.forgot,['J1']);
  assert.equal(p.t.freed,1);assert.equal(p.t.offered,1,'a run that failed before offers its ways on again');
  assert.equal(p.said.at(-1)[0],'لم يصل طلبك إلى الخادم لأن الاتصال انقطع. لم يبدأ شيء ولم يُحتسب عليك، وما كتبته كما هو. أرسل طلبك مرة أخرى.');
  assert.notEqual(p.nodes.cwDismissJob?.hidden,false);assert.equal(p.polls.length,3);
  // «متابعة المهمة» pressed many times in one second is no proof.
  const fast=unseen({answers:[noJob]});for(let i=0;i<12;i++)await fast.step(50);
  assert.equal(fast.context.pendingJob,'J1');
  // One answer, a long outage and one more answer are no proof either.
  const gap=unseen({answers:[noJob]});await gap.context.ask();await gap.step(600000);assert.equal(gap.context.pendingJob,'J1');
  console.log('PASS: a start the server never had is asked about, then said plainly, and the start is free');
}
{
  const p=unseen({answers:[noJob,noJob,onItsWay,onItsWay,onItsWay,onItsWay,onItsWay,onItsWay,noJob,{id:'J1',state:'RUNNING'}]});
  await p.context.ask();for(let i=0;i<9;i++)await p.step(9000);
  assert.ok(p.said.some(s=>s[0]===onItsWay.message&&!s[1]),'he is told that it arrived');
  assert.ok(!p.said.some(s=>/لم يبدأ شيء/.test(s[0])),'a slow admission is never told as nothing');
  assert.deepEqual(p.t.phases.slice(0,3),['CHECKING','CHECKING','ADMITTING'],'the panel under the line says the same, never that it cannot tell');assert.ok(!p.t.phases.includes('UNKNOWN'));
  assert.equal(p.t.handled.length,1,'and the run is followed');assert.equal(p.context.pendingJob,'J1');
  const no=unseen({kind:'chat_edit',answers:[noQuota]});await no.context.ask();
  assert.deepEqual(no.t.refused,[[noQuota.message,'التعديل']],'the server\'s own reason, not «انقطع الاتصال»');
  assert.equal(no.t.freed,1,'and the start is his again');assert.equal(no.t.offered,1);
  console.log('PASS: a start on its way is waited for, and a refused one keeps its reason');
}
{
  const edit=unseen({kind:'chat_edit',answers:[noJob]});   // the page was opened again: his words of the edit are gone
  await edit.context.ask();for(let i=0;i<3;i++)await edit.step();
  assert.doesNotMatch(edit.said.at(-1)[0],/وما كتبته كما هو/,'nothing is claimed of words that are not there');
  const known=unseen({seen:true,answers:[noJob]});
  await assert.rejects(known.context.ask(),e=>e.code==='REVISION_NOT_FOUND');
  assert.equal(known.nodes.cwDismissJob.hidden,false,'a job the server once had is never said not to have begun');assert.equal(known.context.pendingJob,'J1');
  console.log('PASS: a job the server once confirmed keeps its own message');
}
{
  const lose=async(...then)=>{const p=unseen({answers:[noJob,noJob,noJob,noJob,...then]});await p.context.ask();for(let i=0;i<3;i++)await p.step();assert.equal(p.context.lost(),'J1');return p;};
  const ring=async p=>{const [run]=p.later.shift();await run();};
  // Asked about again quietly: the sentence is put right when the start arrived after all.
  for(const found of [{id:'J1',state:'SUCCEEDED'},onItsWay]){
    const p=await lose(noJob,lost,found);assert.equal(p.later[0][1],15000);
    await ring(p);await ring(p);assert.equal(p.context.pendingJob,null,'nothing known yet, or no connection');
    const before=p.said.length;await ring(p);
    assert.deepEqual(p.t.began.map(([id,saved])=>[id,saved.startedAt,saved.words,saved.seen]),[['J1',5,'w',false]],'followed as the start it was');
    assert.deepEqual([p.said.length-before,p.said.at(-1)[0]],[1,ARRIVED]);assert.equal(p.polls.at(-1),0);assert.equal(p.context.lost(),null);
  }
  const never=await lose(noJob);for(let i=0;i<4;i++)await ring(never);
  assert.equal(never.later.length,0,'the asking has an end');assert.equal(never.t.began.length,0);assert.equal(never.context.lost(),'J1');
  const busy=await lose({id:'J1',state:'RUNNING'});busy.context.pendingJob='J2';await ring(busy);assert.equal(busy.t.began.length,0,'never over another run of his');
  // And once more before the next paid start, so one request never becomes two.
  assert.equal(await (await lose({id:'J1',state:'SUCCEEDED'})).context.again(),true);
  assert.equal(await (await lose(onItsWay)).context.again(),true);
  assert.equal(await (await lose(noJob)).context.again(),false);assert.equal(await (await lose(noQuota)).context.again(),false);
  const away=await lose(lost);await assert.rejects(away.context.again(),e=>e===lost);assert.equal(away.context.lost(),'J1','no answer: nothing is sent, and it is asked again next time');
  const other=await lose({id:'J1',state:'SUCCEEDED'});other.t.key='another project';assert.equal(await other.context.again(),false,'of this project only');
  const api=source.slice(source.indexOf('async function api('),source.indexOf('async function fetchApi('));
  assert.ok(api.indexOf('await arrivedAfterAll()')>0&&api.indexOf('await arrivedAfterAll()')<api.indexOf('data=await fetchApi(body,commands)'),'asked before the start is sent');
  assert.match(api,/code:'EARLIER_START',status:409/);
  assert.match(source,/if\(e\.code==='EARLIER_START'&&lostStart\)return followLost\(\);/,'and the earlier one is followed in its place');
  console.log('PASS: a start that arrived late is followed, and the next one never doubles it');
}
