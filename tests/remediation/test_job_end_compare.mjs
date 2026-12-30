import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import * as failureWords from '../../public/app/ui/failure-words.mjs';   // imported by the page

// Live QA 2026-11-29. R-20: one 400 POST /plan/commands at the end of every job:
// the page asked for the measured revision comparison although a version had no
// recorded building type, which the server refuses (OPTION_TYPOLOGY_UNKNOWN).
// R-1: a chat edit whose reply was the same plan reported «تم حفظ المخطط سحابيًا».
// The shipped job handler is run here against stand-ins; no network, no provider.
const source=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
const start=source.indexOf('async function handleJob(');
const handlerSource=source.match(/^const unproved=.*$/m)[0]+'\n'+source.slice(start,source.indexOf('function download(',start));
assert.ok(start>0&&handlerSource.length>0,'job handler source found');

const JOB='33333333-3333-4333-8333-333333333333';
const typed=typology=>({scorecard:{typology}});

function setup({before,after}){
  const nodes=new Map(),requests=[],statuses=[];
  const node=id=>{if(!nodes.has(id))nodes.set(id,{id,hidden:false,dataset:{},options:[],value:'',textContent:''});return nodes.get(id);};
  const context=vm.createContext({...failureWords,
    $:node,pendingJob:JOB,pollTimer:null,state:{head:'R1',revision_id:'R1'},packet:before,progressState:null,
    runWords:null,stopProgress(){},clearTimeout(){},setTimeout(){},progressPhase(){},setBusy(){},schedulePoll(){},renderLastFailure(){},
    journey(){return false;},projectId:null,   // core/journey.mjs, an import of the module
    jobKey:()=>'job',localStorage:{removeItem(){},setItem(){}},
    status:(text,error)=>statuses.push([error?'error':'info',text]),
    showComparison(){},hideChoice(){},showChoice(){},listGenerated:async()=>{},
    api:async(body,commands)=>{requests.push({body,commands});if(body.action==='compare')return {comparison:{}};throw new Error('unexpected '+body.action);},
  });
  context.refresh=async rid=>{context.state={head:rid,revision_id:rid};context.packet=after;};
  // The failure card is a stand-in here (renderLastFailure) and stays hidden: the status
  // line then says it all (with the card on screen it points to it: test_chat_edit_launch_ui.mjs).
  node('cwLastFailure').hidden=true;
  vm.runInContext(handlerSource,context);
  return {context,requests,statuses};
}
const done={id:JOB,state:'SUCCEEDED',revision_id:'R2',reference_revision_id:'R1',provider_calls:1,choice:null};
const compares=t=>t.requests.filter(r=>r.body.action==='compare');

{
  const t=setup({before:typed('unknown'),after:typed('apartment')});
  await t.context.handleJob(done);
  assert.equal(compares(t).length,0,'no comparison is asked when the source version has no building type');
  assert.ok(t.statuses.at(-1)[1].startsWith('تم حفظ المخطط سحابيًا. راجعه قبل الاعتماد.'),t.statuses.at(-1)[1]);
  console.log('PASS: no refused comparison request after a job on an untyped version (R-20)');
}
{
  const t=setup({before:typed('unknown'),after:typed('unknown')});
  await t.context.handleJob(done);
  assert.equal(compares(t).length,0,'nor between two untyped versions');
  console.log('PASS: no comparison request between untyped versions');
}
{
  const t=setup({before:typed('apartment'),after:typed('apartment')});
  await t.context.handleJob(done);
  assert.equal(compares(t).length,1,'versions with one recorded type are compared once');
  assert.equal(compares(t)[0].commands,true);
  assert.equal(compares(t)[0].body.reference_revision_id,'R1');
  assert.ok(t.statuses.at(-1)[1].includes('عرض أثره المقاس'),t.statuses.at(-1)[1]);
  console.log('PASS: typed versions still show the measured comparison');
}
{
  const t=setup({before:typed('warehouse'),after:typed('warehouse')});
  t.context.state={head:'R0',revision_id:'R0'};          // the owner was looking at another version
  await t.context.handleJob(done);
  assert.equal(compares(t).length,0,'an unknown source type is not guessed');
  console.log('PASS: the source type is read from the source version only');
}
{
  const t=setup({before:typed('apartment'),after:typed('apartment')});
  await t.context.handleJob({id:JOB,kind:'chat_edit',state:'FAILED',error_code:'CHAT_EDIT_NO_CHANGE',revision_id:null,can_resume:false,choice:null,provider_calls:2,
    error_message:'لم يتغيّر المخطط: أعاد الذكاء الاصطناعي المخطط نفسه دون أي تعديل في الغرف أو الأبواب أو النوافذ، فلم نحسب طلبك منفّذًا. وذكر في رده: «المدخل على البسطة بالفعل.». استُخدم في هذه المحاولة طلبان من رصيد الذكاء الاصطناعي.'});
  const [kind,text]=t.statuses.at(-1);
  assert.equal(kind,'info','a notice, not a failure: the plan may already do what was asked (live QA 2026-11-30)');
  assert.ok(text.includes('لم يتغيّر المخطط')&&text.includes('«المدخل على البسطة بالفعل.»'),text);
  assert.ok(text.includes('طلبان من رصيد الذكاء الاصطناعي'),'the paid requests are named: '+text);
  assert.ok(text.includes('لم تُحفظ نسخة جديدة')&&text.includes('اذكر الغرفة ودورها'),text);
  assert.ok(!text.includes('تم حفظ'),'never reported as saved: '+text);
  assert.equal(t.requests.length,0,'nothing is requested');
  assert.equal(t.context.pendingJob,null,'the finished job no longer blocks new work');
  console.log('PASS: an unchanged chat edit says nothing changed, why, and what it used (R-1)');
}
{
  // Audit UXD-07: a job that ends while the tab is in the background says so in the
  // tab's title, and the title comes back when the page is seen again.
  const t=setup({before:typed('unknown'),after:typed('unknown')});
  const listeners=new Map();
  t.context.document={hidden:true,title:'ACS — مشروعي',
    addEventListener:(type,fn)=>listeners.set(type,fn),removeEventListener:type=>listeners.delete(type)};
  await t.context.handleJob(done);
  assert.equal(t.context.document.title,'✓ اكتملت المهمة — ACS — مشروعي','the background tab says the job is done');
  t.context.document.hidden=false;listeners.get('visibilitychange')();
  assert.equal(t.context.document.title,'ACS — مشروعي','its own title is back once the page is seen');
  assert.equal(listeners.size,0,'and nothing is left listening');
  const shown=setup({before:typed('unknown'),after:typed('unknown')});
  shown.context.document={hidden:false,title:'ACS',addEventListener(){throw new Error('not needed');}};
  await shown.context.handleJob(done);
  assert.equal(shown.context.document.title,'ACS','a tab in view keeps its title');
  console.log('PASS: a job that ends in a background tab is told in the tab title until the page is seen (UXD-07)');
}
