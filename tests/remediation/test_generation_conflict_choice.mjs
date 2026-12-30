import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import * as failureWords from '../../public/app/ui/failure-words.mjs';   // imported by the page

// A paid request (a quick generation or, since the audit of 25 Dec 2026, a written edit)
// finished after the owner saved a manual edit (another tab).
// The shipped job handler must show a plain Arabic two-option choice, never a
// raw code, never silently discard the paid version and never write it over the
// manual edit. Choosing makes no paid request; the other option stays recoverable.
const source=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
const start=source.indexOf('async function handleJob(');
const handlerSource=source.match(/^const unproved=.*$/m)[0]+'\n'+source.slice(start,source.indexOf('function download(',start));
assert.ok(start>0&&handlerSource.length>0,'job handler source found');

const JOB='33333333-3333-4333-8333-333333333333';
const SERVER_WORDS=/CONFLICT_CODE:"([^"]+)"/.exec(fs.readFileSync('acs_workspace_service.py','utf8'))[1];
const ADOPTED_WORDS='حُفظت نتيجة طلبك كنسخة جديدة. النسخة التي كانت قبلها محفوظة في سجل النسخ ويمكن استعادتها.';
const conflict=(extra={})=>({id:JOB,state:'FAILED',error_code:'GENERATION_CONFLICT',
  error_message:SERVER_WORDS,   // the server's own sentence: the page has none of its own
  phase:'REVIEW',provider_calls:1,can_resume:false,revision_id:null,reference_revision_id:'R1',
  choice:{kind:'generated_version',options:['keep_edit','use_generated'],current_head:'R2',adopted_revision_id:null,generated_summary:{levels:1,rooms:2}},...extra});

function setup({versions=[]}={}){
  let told=0;
  const nodes=new Map(),requests=[],statuses=[],refreshed=[],storage=new Map([['job','x']]),failures=[];
  // The failure card is a stand-in here (renderLastFailure) and stays hidden: the status line
  // then says it all (with the card on screen it points to it: test_chat_edit_launch_ui.mjs).
  const node=id=>{if(!nodes.has(id))nodes.set(id,{id,hidden:id==='cwChoice'||id==='cwGeneratedVersions'||id==='cwLastFailure',dataset:{},children:[],textContent:'',
    replaceChildren(){this.children=[];},append(child){this.children.push(child);},addEventListener(name,fn){this['on'+name]=fn;}});return nodes.get(id);};
  const context=vm.createContext({...failureWords,
    $:node,pendingJob:JOB,pollTimer:null,state:{head:'R2',revision_id:'R2'},progressState:null,
    // QA 2026-11-30: a failure is also kept on the page as a card (renderLastFailure).
    renderLastFailure:info=>failures.push(info),
    runWords:null,stopProgress(){},clearTimeout(){},setTimeout(){},progressPhase(){},setBusy(){},safeError(e){statuses.push(['error',e.message]);},
    journey(){return false;},projectId:null,   // core/journey.mjs, an import of the module
    jobKey:()=>'job',localStorage:{removeItem:key=>storage.delete(key),setItem:(key,value)=>storage.set(key,value)},
    status:(text,error)=>statuses.push([error?'error':'info',text]),
    refresh:async rid=>{refreshed.push(rid??'head');},
    showComparison(){},memberStudio:{sync(){told++;}},
    el:(tag,text,parent)=>{const n={tag,textContent:text,dataset:{},addEventListener(name,fn){this['on'+name]=fn;}};parent?.append(n);return n;},
    run:async fn=>fn(),
    api:async body=>{requests.push(body);
      if(body.action==='adopt_generated')return {ok:true,revision_id:'R3',job:{id:JOB,error_message:ADOPTED_WORDS}};
      if(body.action==='generated_versions')return {ok:true,versions};
      throw new Error('unexpected '+body.action);},
  });
  vm.runInContext(handlerSource,context);
  return {context,node,requests,statuses,refreshed,storage,failures,told:()=>told};
}
const plain=value=>JSON.parse(JSON.stringify(value));  // objects from the vm realm
const rawCode=/[A-Z][A-Z0-9]*_[A-Z0-9_]+/;
const paid=requests=>requests.filter(r=>['generate','chat_edit','resume'].includes(r.action));

{
  const t=setup();
  await t.context.handleJob(conflict());
  const shown=t.statuses.map(s=>s[1]).join(' ');
  assert.equal(t.node('cwChoice').hidden,false,'the owner is offered an explicit two-option choice');
  assert.equal(t.node('cwChoice').dataset.job,JOB,'the choice is bound to the paid job');
  assert.ok(!rawCode.test(shown),'no raw error code is shown: '+shown);
  assert.equal(shown,SERVER_WORDS,'said once, in the words of the server');
  assert.equal(t.told(),1,'the open studio is told that a result waits');
  // Both options are named by what they are, for an edit and a generation alike, and the
  // member is told that the result lacks what the newer version changed.
  const box=/<section id="cwChoice".*?<\/section>/.exec(source)[0];
  for(const words of ['الإبقاء على النسخة الحالية','استخدام نتيجة طلبي','فليس فيها ما حُفظ بعدها'])assert.ok(box.includes(words),words);
  assert.ok(!/المولّدة|تعديلي/.test(box),'an edit is not called a generated version');
  assert.equal(t.context.pendingJob,null,'the finished job no longer blocks new work');
  assert.deepEqual(t.refreshed,['head'],'the current head (the manual edit) stays on screen');
  assert.equal(t.requests.length,0,'showing the choice makes no request at all');
  console.log('PASS: a conflict shows a plain Arabic keep-or-use choice without a raw code');
}
{
  const t=setup();
  await t.context.handleJob(conflict());
  await t.context.useGenerated(t.node('cwChoice').dataset.job);
  assert.deepEqual(plain(t.requests.filter(r=>r.action==='adopt_generated')),
    [{action:'adopt_generated',job_id:JOB,expected_head:'R2',confirmed:true}],'one explicit, head-bound adoption');
  assert.equal(paid(t.requests).length,0,'choosing the generated version starts no paid work');
  assert.deepEqual(t.refreshed,['head','R3'],'the adopted version is opened');
  assert.equal(t.node('cwChoice').hidden,true);
  assert.equal(t.statuses.at(-1)[1],ADOPTED_WORDS,'the version before it is said to be recoverable');
  console.log('PASS: "use the generated version" adopts it once, with no new generation');
}
{
  // The project's first plan, kept because the store was away: there is no version to stand on.
  const t=setup({versions:[{job_id:JOB,created_at:'2026-11-25T00:00:00Z',adopted_revision_id:null}]});
  t.context.state={head:null,revision_id:null};
  await t.context.listGenerated();
  await t.node('cwGeneratedVersions').children.find(c=>c.tag==='button').onclick();
  assert.deepEqual(plain(t.requests.filter(r=>r.action==='adopt_generated')),
    [{action:'adopt_generated',job_id:JOB,expected_head:null,confirmed:true}]);
  assert.deepEqual(t.refreshed,['R3']);
  console.log('PASS: a kept result can be the first version of its project');
}
{
  const t=setup({versions:[{job_id:JOB,created_at:'2026-11-25T00:00:00Z',adopted_revision_id:null}]});
  await t.context.handleJob(conflict());
  await t.context.keepEdit();
  assert.equal(t.requests.some(r=>r.action==='adopt_generated'),false,'keeping the edit writes nothing');
  assert.equal(paid(t.requests).length,0);
  assert.equal(t.node('cwChoice').hidden,true);
  const kept=t.node('cwGeneratedVersions');
  assert.equal(kept.hidden,false,'the generated version stays reachable after keeping the edit');
  assert.equal(t.told(),2,'and the studio\'s panel, where the project opens, says it');
  const button=kept.children.find(c=>c.tag==='button');
  assert.ok(button,'a recovery button is offered');
  await button.onclick();
  assert.deepEqual(plain(t.requests.filter(r=>r.action==='adopt_generated').map(r=>r.job_id)),[JOB],'it can still be adopted later');
  console.log('PASS: "keep my edit" changes nothing and leaves the generated version recoverable');
}
{
  const t=setup();
  await t.context.handleJob(conflict({error_message:ADOPTED_WORDS,choice:{...conflict().choice,adopted_revision_id:'R3'}}));
  assert.deepEqual(t.statuses.at(-1),['info',ADOPTED_WORDS]);
  assert.equal(t.node('cwChoice').hidden,true,'an already adopted version is not offered twice');
  assert.deepEqual(t.refreshed,['R3']);
  console.log('PASS: a choice already made elsewhere is shown as done');
}
{
  const t=setup();
  t.context.$('cwResumeJob');
  await t.context.handleJob({id:JOB,state:'FAILED',error_code:'PLAN_LAYOUT_INCOMPLETE',error_message:'لم يكتمل توزيع الغرف.',can_resume:true,choice:null});
  assert.equal(t.node('cwChoice').hidden,true,'ordinary failures keep their existing handling');
  assert.equal(t.node('cwResumeJob').hidden,false);
  assert.equal(t.failures.length,1,'the failure is also kept on the page as a card');
  assert.deepEqual([t.failures[0].kind,t.failures[0].error_message,t.failures[0].can_resume],['generate','لم يكتمل توزيع الغرف.',true]);
  console.log('PASS: ordinary failed jobs are unchanged, and the failure stays on the page as a card');
}
{
  // Audit M2: after a failed job the owner had to find «إنهاء المتابعة…» before
  // any generate/edit button worked again. A finished job now releases the workspace.
  const t=setup();
  await t.context.handleJob({id:JOB,state:'FAILED',error_code:'GENERATION_WORKER_FAILED',error_message:'تعذّر إكمال الطلب بسبب خطأ داخلي في الخادم. يمكنك إرساله مرة أخرى.',can_resume:false,choice:null});
  assert.equal(t.context.pendingJob,null,'a failed job no longer blocks new work');
  assert.equal(t.context.failedJob,null,'a non-resumable failure keeps no job id');
  assert.equal(t.storage.has('job'),false,'the saved job id is cleared, so a reload does not re-block');
  for(const id of ['cwRecoverJob','cwDismissJob','cwResumeJob'])assert.equal(t.node(id).hidden,true,id+' is not offered after a finished job');
  const shown=t.statuses.at(-1);
  assert.equal(shown[0],'error');assert.ok(!rawCode.test(shown[1]),'no raw error code: '+shown[1]);
  assert.ok(shown[1].includes('يمكنك إرساله مرة أخرى')&&shown[1].includes('لم تُحفظ نسخة جديدة'),shown[1]);
  assert.ok(!shown[1].includes('غير مؤكدة'),'the message does not call a finished failure uncertain');
  console.log('PASS: a failed job releases the workspace and names one next step');
}
{
  // The owner's warehouse (2026-11-28): 8 of 24 zones in 8 calls. No resume can
  // finish it under the 12-call cap, so the page offers the full designer instead.
  const beyond={id:JOB,state:'FAILED',error_code:'ACS_PROVIDER_BUDGET_EXHAUSTED',provider_calls:8,can_resume:false,beyond_quick:true,choice:null,
    error_message:'هذا المشروع أكبر مما يرسمه التوليد السريع ضمن حده الأعلى (12 طلبًا)، فتوقف قبل اكتمال المخطط.'};
  const t=setup();
  t.context.state={head:null,designer_enabled:true};
  await t.context.handleJob(beyond);
  assert.equal(t.node('cwResumeJob').hidden,true,'no resume that could never finish');
  assert.equal(t.node('cwToDesigner').hidden,false,'the full designer is offered');
  assert.equal(t.context.failedJob,null,'no job id is kept for a resume');assert.equal(t.context.failedCalls,8);
  const shown=t.statuses.at(-1)[1];
  assert.ok(shown.includes('«صمّم المشروع بالكامل»')&&shown.includes('لم تُحفظ نسخة جديدة'),shown);
  assert.equal(shown.split('لم تُحفظ نسخة جديدة').length,2,'the outcome is said once');
  assert.ok(!rawCode.test(shown),'no raw code: '+shown);
  assert.deepEqual(paid(t.requests),[],'nothing is requested');
  const u=setup();
  u.context.state={head:null,designer_enabled:false};
  await u.context.handleJob(beyond);
  assert.equal(u.node('cwToDesigner').hidden,true,'an account without the designer is not offered it');
  assert.ok(!u.statuses.at(-1)[1].includes('«صمّم المشروع بالكامل»'));
  console.log('PASS: a project beyond the quick generator offers the full designer, not a dead-end resume');
}
{
  const t=setup();
  await t.context.handleJob({id:JOB,state:'FAILED',error_code:'PLAN_DETAIL_INCOMPLETE',can_resume:true,choice:null});
  assert.equal(t.context.pendingJob,null);assert.equal(t.context.failedJob,JOB,'a resumable failure keeps its id for the paid resume');
  assert.equal(t.node('cwResumeJob').hidden,false);assert.equal(t.node('cwDismissJob').hidden,true);
  assert.ok(t.statuses.at(-1)[1].includes('(طلبات جديدة للذكاء الاصطناعي)'),'resume is named as new AI requests (audit AR-01: not «مدفوع» in the free trial)');
  assert.ok(!rawCode.test(t.statuses.at(-1)[1]),'a missing message never falls back to a raw code');
  console.log('PASS: a resumable failure offers one paid resume action and nothing else');
}
