import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {fromList,ownerText} from '../../public/app/ui/brief-review.mjs';
// The card's word tables live in failure-words.mjs (FB-15, the page's size cap); the
// page imports them, so the card's slice runs with them as the page does.
import * as failureWords from '../../public/app/ui/failure-words.mjs';
import {trialUsedUp} from '../../public/app/ui/building-type.mjs';

// Live QA 2026-11-30. N-5: a hospital design that failed too large to save
// (INPUT_LIMIT, from before the save said DESIGNER_BUILDING_TOO_LARGE) offered
// «صمّم مرة أخرى» and «راجع وصفك… ثم حاول مرة أخرى»: the same paid run that had
// already failed for its size. N-6: a written edit the model answered with the
// same plan (correctly: the plan already did it) showed a red failure card that
// invited «أرسله مرة أخرى», another paid request. The shipped card code is run
// here against stand-ins; no network, no provider.
const source=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
const start=source.indexOf('const JOB_KINDS=');
const cardSource=source.slice(start,source.indexOf('// The report on the page',start));
assert.ok(start>0&&cardSource.includes('function renderLastFailure('),'failure card source found');

function setup({head='R1',answer=null,agree=true,limit=null,scope,left}={}){
  const nodes=new Map(),statuses=[],steps=[],requests=[],asked=[],refreshed=[];
  const node=id=>{if(!nodes.has(id)){const classes=new Set();nodes.set(id,{id,hidden:id==='cwLastFailure',dataset:{},children:[],textContent:'',value:'',
    classList:{toggle:(name,on)=>{on?classes.add(name):classes.delete(name);},contains:name=>classes.has(name)},
    replaceChildren(){this.children=[];},append(child){this.children.push(child);},focus(){},scrollIntoView(){},dispatchEvent(){}});}
    return nodes.get(id);};
  const context=vm.createContext({...failureWords,
    $:node,pendingJob:null,state:{head,revision_id:head,designer_limit_scope:scope,designer_daily_limit:limit,...(left===undefined?{}:{designer_remaining:left})},trialUsedUp,Event:class{constructor(name){this.type=name;}},ownerWords:ownerText,fromList,
    el:(tag,text,parent,className)=>{const n={tag,textContent:text,className,dataset:{},childElementCount:0,children:[],listeners:{},setAttribute(){},
      addEventListener(type,fn){this.listeners[type]=fn;},append(child){this.children.push(child);this.childElementCount++;}};parent?.append?.(n);return n;},
    fileButtons:(list,job,files)=>{for(const f of files)list.append({tag:'button',textContent:f.filename});},
    api:async body=>{requests.push(body);return answer?answer(body):{files:[{filename:'plans.pdf'},{filename:'model.glb'}]};},
    run:fn=>fn(),confirmPaid:async(text,go,title)=>{asked.push({text,go,title});return agree;},refresh:async head=>{refreshed.push(head);},
    quickOpen:open=>steps.push('quick '+open),planUpload:{reread:()=>'«مخطط.png» محفوظ ومختار.'},
    step:(n)=>steps.push(n),status:(text,error)=>statuses.push([error?'error':'info',text]),
  });
  vm.runInContext(cardSource+';globalThis.__card={renderLastFailure,retryAfterFailure,failureFiles,restoreFailureBrief,failedAttempt:typeof failedAttempt==="function"?failedAttempt:null};',context);
  return {card:context.__card,node,statuses,steps,requests,asked,refreshed};
}
const text=(t,id)=>t.node(id).textContent;

for(const code of ['INPUT_LIMIT','STORE_INPUT_LIMIT','REVIEW_VIEW_LIMIT','DESIGNER_BUILDING_TOO_LARGE']){
  const t=setup({head:null});
  t.card.renderLastFailure({id:'J1',kind:'design',error_code:code,files:false,brief:'مستشفى',
    error_message:'المبنى أكبر من حد الحفظ في تصميم واحد، فلم تُحفظ نسخة جديدة. قسّمه إلى مراحل، مثل جناح أو مجموعة أدوار في كل تصميم، ثم صمّم كل مرحلة.'});
  assert.equal(t.node('cwLastFailure').hidden,false);
  assert.match(text(t,'cwLastFailureNext'),/^الخطوة التالية: اكتب في خانة الوصف المرحلة الأولى وحدها/,code);
  assert.equal(text(t,'cwLastFailureRetry'),'اكتب وصف المرحلة الأولى',code+': never «صمّم مرة أخرى»');
  assert.ok(!text(t,'cwLastFailureNext').includes('حاول مرة أخرى'),code);
  t.node('cwBrief').value='مستشفى';
  t.card.retryAfterFailure();
  assert.equal(t.statuses.at(-1)[1],'اكتب وصف المرحلة الأولى من المبنى؛ وصفك السابق كاملًا في الخانة لتأخذ منه.',code);
}
{
  const t=setup({head:null});
  t.card.renderLastFailure({id:'J2',kind:'design',error_code:'DESIGNER_FAILED',error_message:'لم يكتمل التصميم.',files:false});
  assert.equal(text(t,'cwLastFailureRetry'),'صمّم مرة أخرى','another failure keeps its retry');
  const g=setup();
  g.card.renderLastFailure({id:'J3',kind:'generate',error_code:'INPUT_LIMIT',error_message:'الطلب أكبر من الحد المسموح.'});
  assert.equal(text(g,'cwLastFailureRetry'),'العودة إلى الوصف','a quick generation\'s INPUT_LIMIT is not a design too large');
}
console.log('PASS: a design too large to save, under any of its codes, offers a first phase, never the same paid run (N-5)');

{
  const t=setup({head:null});
  t.card.renderLastFailure({id:'J4',kind:'design',error_code:'INPUT_LIMIT',error_message:'المبنى أكبر من حد الحفظ.',files:true});
  await new Promise(resolve=>setTimeout(resolve,0));
  const files=t.node('cwLastFailureFiles');
  assert.equal(files.hidden,false);
  assert.equal(files.children[0].textContent,'ملفات المصمم من هذه المحاولة محفوظة ومتاحة للتنزيل:','said from the files listed');
  assert.deepEqual(files.children[1].children.map(c=>c.textContent),['plans.pdf','model.glb']);
  assert.equal(JSON.stringify(t.requests),JSON.stringify([{action:'designer_files',job_id:'J4'}]));
  console.log('PASS: the kept files are said from the list of files kept, not promised by the reason (N-5)');
}

// Launch QA 2026-12-03: a villa the designer finished after 37 minutes was refused when
// ACS saved it (a door id written twice), and the card said «راجع وصفك… ثم حاول مرة
// أخرى» beside «صمّم مرة أخرى»: another paid design for one already drawn and kept.
{
  const kept={files:[{filename:'plans.pdf'},{filename:'building.json'}],reimport:true};
  const answers=body=>body.action==='designer_files'?kept
    :body.preview?{reimport:{job_id:'J9',version:null,head:null,later_edits:[],recover:true}}
    :{head:'R9',revision_id:'R9',recovered:true};
  const t=setup({head:null,answer:answers});
  t.card.renderLastFailure({id:'J9',kind:'design',error_code:'AMBIGUOUS_PROVENANCE_TARGET',error_message:'لم يكتمل التصميم.',files:true,brief:'فيلا دورين'});
  assert.equal(text(t,'cwLastFailureNext'),'الخطوة التالية: راجع وصفك في خانة الوصف ثم حاول مرة أخرى.','until its files are listed');
  await new Promise(resolve=>setTimeout(resolve,0));
  const files=t.node('cwLastFailureFiles'),offer=files.children[0],button=offer.children[1];
  assert.equal(files.hidden,false);
  assert.equal(offer.id,'cwRecoverOffer','offered first, above the files');
  assert.ok(offer.children[0].textContent.startsWith('اكتمل هذا التصميم عند المصمم وملف المبنى محفوظ لدينا'),offer.children[0].textContent);
  assert.ok(offer.children[0].textContent.endsWith('لا يُستدعى الذكاء الاصطناعي.'));
  assert.equal(button.textContent,'احفظ التصميم كنسخة');assert.equal(button.id,'cwRecoverDesign');assert.equal(button.dataset.mutate,'');
  assert.equal(text(t,'cwLastFailureNext'),'الخطوة التالية: احفظ التصميم كنسخة من ملف المصمم المحفوظ؛ لا يلزمك تغيير وصفك ولا تصميم جديد.','never «راجع وصفك» for a design already drawn');
  assert.equal(files.children[1].textContent,'ملفات المصمم من هذه المحاولة محفوظة ومتاحة للتنزيل:');
  await button.listeners.click();
  assert.equal(JSON.stringify(t.requests.slice(1)),JSON.stringify([{action:'reimport_design',job_id:'J9',preview:true},
    {action:'reimport_design',job_id:'J9',expected_head:null,confirmed:true,later_edits:[]}]),'previewed, then saved on the head the preview named');
  assert.equal(t.asked.length,1);assert.equal(t.asked[0].go,'احفظ التصميم كنسخة');
  assert.ok(t.asked[0].text.includes('نسخة أولى لمشروعك')&&t.asked[0].text.includes('لا يُستدعى الذكاء الاصطناعي.'),t.asked[0].text);
  assert.deepEqual(t.refreshed,['R9']);
  assert.equal(t.statuses.at(-1)[1],'حُفظ التصميم نسخة من ملف المصمم المحفوظ؛ راجعها قبل الاعتماد. لم يُستدعَ مزود ذكاء اصطناعي.');
  // Declined: nothing is asked of the server after the preview, and it says so.
  const no=setup({head:'R1',answer:body=>body.action==='designer_files'?kept:{reimport:{job_id:'J9',version:null,head:'R2',recover:true,
    later_edits:[{revision_id:'R2',version:2,label:'النسخة 2 «إعادة تسمية الممر»'}]}},agree:false});
  no.card.renderLastFailure({id:'J9',kind:'design',error_code:'STALE_REVISION',error_message:'تغيّرت النسخة الحالية أثناء التصميم؛ لم تُحفظ نسخة فوقها.',files:true});
  await new Promise(resolve=>setTimeout(resolve,0));
  await no.node('cwLastFailureFiles').children[0].children[1].listeners.click();
  assert.equal(no.requests.length,2,'the files and the preview only');
  assert.ok(no.asked[0].text.includes('نسخة جديدة فوق النسخة الحالية')&&no.asked[0].text.includes('فلا تحمل هذه التعديلات: النسخة 2 «إعادة تسمية الممر»'),no.asked[0].text);
  assert.equal(no.statuses.at(-1)[1],'لم يُحفظ التصميم، ولم يتغيّر شيء.');
  // A failed design whose building file is not kept is offered nothing more than before.
  const none=setup({head:null});
  none.card.renderLastFailure({id:'J8',kind:'design',error_code:'DESIGNER_FAILED',error_message:'لم يكتمل التصميم.',files:true});
  await new Promise(resolve=>setTimeout(resolve,0));
  assert.equal(none.node('cwLastFailureFiles').children[0].textContent,'ملفات المصمم من هذه المحاولة محفوظة ومتاحة للتنزيل:');
  assert.equal(text(none,'cwLastFailureNext'),'الخطوة التالية: راجع وصفك في خانة الوصف ثم حاول مرة أخرى.');
  console.log('PASS: a finished design whose save was refused is saved as a version from its kept file, with no new paid design');
}

// Repair 2026-12-25: a design refused for its own drawing is refused again by the same press.
// The server offers the button only where the import is accepted now (reimport_ready); without
// it the card keeps the way on its reason gives, and names files only where there are any.
{
  const reason='يوجد فراغ خارج حدود الأرض في المخطط الناتج.';
  const refused=async answer=>{
    const t=setup({head:null,answer:()=>answer});
    t.card.renderLastFailure({id:'J10',kind:'design',error_code:'PLAN_GEOMETRY_OUTSIDE_SITE',error_message:reason,way:'edit',files:true,brief:'فيلا دورين'});
    await new Promise(resolve=>setTimeout(resolve,0));
    return t;
  };
  const dead=await refused({files:[],reimport:false});
  assert.equal(dead.node('cwLastFailureFiles').hidden,true,'nothing to press and nothing to download: no empty box');
  assert.equal(dead.node('cwLastFailureFiles').children.length,0,'no title over an empty list');
  assert.equal(text(dead,'cwLastFailureNext'),'الخطوة التالية: راجع وصفك في خانة الوصف ثم حاول مرة أخرى.');
  assert.equal(text(dead,'cwLastFailureRetry'),'صمّم مرة أخرى');
  const kept=await refused({files:[],reimport:true}),box=kept.node('cwLastFailureFiles');
  assert.equal(box.hidden,false);
  assert.deepEqual(box.children.map(c=>c.id),['cwRecoverOffer'],'offered, and no title over an empty list');
  assert.ok(text(kept,'cwLastFailureNext').startsWith('الخطوة التالية: احفظ التصميم كنسخة'));
  console.log('PASS: a design that would be refused again offers no press that cannot work, and no empty list of files');
}

{
  const t=setup();
  const reason='لم يتغيّر المخطط: أعاد الذكاء الاصطناعي المخطط نفسه دون أي تعديل في الغرف أو الأبواب أو النوافذ، فلم نحسب طلبك منفّذًا. وذكر في رده: «مداخل الشقق أصلاً من بسطة الدرج المشترك كما هو مطلوب.». استُخدم في هذه المحاولة طلب واحد من رصيد الذكاء الاصطناعي.';
  t.card.renderLastFailure({id:'J5',kind:'chat_edit',error_code:'CHAT_EDIT_NO_CHANGE',error_message:reason,finished_at:null,reference_revision_id:'R1'});
  const card=t.node('cwLastFailure');
  assert.equal(card.hidden,false);
  assert.equal(card.classList.contains('cw-last-notice'),true,'a notice, not a failure');
  assert.equal(text(t,'cwLastFailureTitle'),'لم يتغيّر المخطط بطلبك الأخير');
  assert.ok(!text(t,'cwLastFailureTitle').includes('لم يكتمل'),'never «لم يكتمل التعديل بالكتابة»');
  assert.equal(text(t,'cwLastFailureReason'),reason);
  const next=text(t,'cwLastFailureNext');
  assert.ok(next.startsWith('لطلب تغيير: اذكر الغرفة ودورها')&&next.includes('لا يحتاج طلبًا'),next);
  assert.ok(!next.includes('مرة أخرى'),'no invitation to send the same request again: '+next);
  assert.equal(text(t,'cwLastFailureRetry'),'العودة إلى التعديل');
  t.card.renderLastFailure({id:'J6',kind:'chat_edit',error_code:'ACS_UPSTREAM_BILLING',error_message:'متوقف مؤقتًا.'});
  assert.equal(card.classList.contains('cw-last-notice'),false,'a real failure stays a failure');
  assert.equal(text(t,'cwLastFailureTitle'),'لم يكتمل التعديل بالكتابة');
  console.log('PASS: an edit that changed nothing is a neutral notice that says how to word a change (N-6)');
}

// Live 2026-11-30 (job b6ae01a0): a design the provider's credit stopped 915 s in
// showed «الخطوة التالية: راجع وصفك في خانة الوصف» and «صمّم مرة أخرى». A stop on
// ACS's side says so, the brief is not the problem, and the same run is not
// offered at once; the attempt is not one of the day's designs.
for(const code of ['DESIGNER_PROVIDER_CREDIT','DESIGNER_PROVIDER_LIMIT','DESIGNER_NOT_CONFIGURED','DESIGNER_PROVIDER_BUSY']){
  const t=setup({head:null,limit:2});
  t.card.renderLastFailure({id:'J7',kind:'design',error_code:code,way:'wait',counted:false,files:false,brief:'فيلا',
    error_message:'التصميم الكامل متوقف مؤقتًا لسبب تشغيلي من جهتنا، وقد أُبلغ فريق ACS. حاول لاحقًا.'});
  const next=text(t,'cwLastFailureNext');
  assert.ok(next.startsWith('الخطوة التالية: حاول مرة أخرى لاحقًا بالوصف نفسه')&&next.endsWith(' هذه المحاولة لا تُحسب من تصاميم الفترة التجريبية.'),code+': '+next);
  assert.ok(!next.includes('راجع وصفك'),code+': never «راجع وصفك»');
  assert.equal(text(t,'cwLastFailureRetry'),'العودة إلى الوصف',code+': never «صمّم مرة أخرى»');
  t.node('cwBrief').value='فيلا';
  t.card.retryAfterFailure();
  assert.equal(t.statuses.at(-1)[1],'وصفك محفوظ في خانة الوصف، ولم يكن التوقف بسببه. حاول لاحقًا بالوصف نفسه.',code);
}
// A design may start from his drawing alone: the box is empty, and the line sends him to the plan and
// to the button as it reads now, never to a description he did not write.
for(const [way,line] of [[undefined,'راجع مخططك ثم اضغط «صمّم المشروع من مخططي المرفوع».'],['wait','مخططك محفوظ في مشروعك، ولم يكن التوقف بسببه. حاول لاحقًا بالمخطط نفسه.'],
  ['again','مخططك محفوظ في مشروعك. اضغط «صمّم المشروع من مخططي المرفوع» بالمخطط نفسه؛ لا يلزمك تغيير شيء.']]){
  const t=setup({head:null});t.node('cwDesignFull').textContent='صمّم المشروع من مخططي المرفوع';
  t.card.renderLastFailure({id:'J9b',kind:'design',error_code:'DESIGNER_FAILED',way,files:false,brief:null,error_message:'لم يكتمل التصميم.'});
  t.card.retryAfterFailure();
  assert.equal(t.statuses.at(-1)[1],line,String(way));
}
console.log('PASS: a design the provider stopped mid-run is ours: no «راجع وصفك», no «صمّم مرة أخرى», not the day\'s design');

// Audit UXD-09: the card never said whether a failed design used one of the trial's two
// designs, and a stop on our side spoke of «تصاميمك اليومية» although the limit is the whole
// trial's. The server says counted (a session opened, the provider did not stop it).
{
  const fail={id:'J10',kind:'design',error_code:'DESIGNER_FAILED',files:true,brief:'فيلا',error_message:'لم يكتمل التصميم.'};
  let t=setup({head:null,limit:2});
  t.card.renderLastFailure({...fail,counted:true});
  assert.ok(text(t,'cwLastFailureNext').endsWith(' حُسبت هذه المحاولة من تصاميم الفترة التجريبية.'),text(t,'cwLastFailureNext'));
  t=setup({head:null,limit:2,scope:'day'});
  t.card.renderLastFailure({...fail,counted:true});
  assert.ok(text(t,'cwLastFailureNext').endsWith(' حُسبت هذه المحاولة من تصاميمك اليومية.'),text(t,'cwLastFailureNext'));
  t=setup({head:null,limit:2});
  t.card.renderLastFailure({...fail,counted:false,files:false});
  assert.ok(text(t,'cwLastFailureNext').endsWith(' هذه المحاولة لا تُحسب من تصاميم الفترة التجريبية.'),'a run that never started is not counted');
  t=setup({head:null,limit:null});
  t.card.renderLastFailure({...fail,counted:true});
  assert.ok(!text(t,'cwLastFailureNext').includes('تُحسب'),'an account the limit does not hold is told nothing of it');
  t.card.renderLastFailure({...fail,counted:false});
  assert.ok(text(t,'cwLastFailureNext').endsWith(' هذه المحاولة لا تُحسب من تصاميم الفترة التجريبية.'),'an attempt that is not counted is told to everyone');
  t=setup({head:null,limit:2});
  t.card.renderLastFailure({...fail,kind:'chat_edit',counted:true});
  assert.ok(!text(t,'cwLastFailureNext').includes('تُحسب'),'only a design counts');
}
console.log('PASS: a failed design says whether it used one of the trial\'s designs (UXD-09)');

// Live QA 2026-11-30: the owner's plan read failed and the card said «راجع وصفك في
// خانة الوصف»: the way on of a read is about the drawing, never the brief.
for(const [code,words] of [['PLAN_SOURCE_GEOMETRY_INCOMPLETE','ارفع صورة أوضح للمخطط'],['PLAN_SOURCE_READ_MALFORMED','أعد القراءة بعد قليل'],['ACS_UPSTREAM_TIMEOUT','أعد قراءة المخطط المحفوظ']]){
  const t=setup();
  t.card.renderLastFailure({id:'J8',kind:'read_plan',error_code:code,error_message:'تعذّر استخراج حدود الغرف دون تداخل بعد مراجعة الصورة.'});
  const next=text(t,'cwLastFailureNext');
  assert.ok(next.includes(words),code+': '+next);
  assert.ok(!next.includes('راجع وصفك'),code+': never «راجع وصفك»: '+next);
  assert.equal(text(t,'cwLastFailureTitle').startsWith('لم تكتمل قراءة المخطط المرفوع'),true);
  // page_ui2#4: its button reads the saved drawing again, and never sends him to an empty description box.
  assert.equal(text(t,'cwLastFailureRetry'),'أعد قراءة المخطط',code);
  t.card.retryAfterFailure();
  assert.deepEqual(t.steps,[1,'quick true'],code+': the way the read started is open');
  assert.equal(t.statuses.at(-1)[1],'«مخطط.png» محفوظ ومختار.',code+': the saved drawing is named');
}
{
  const t=setup();
  t.card.renderLastFailure({id:'J9',kind:'read_plan',error_code:'ACS_UPSTREAM_BILLING',way:'wait',error_message:'متوقف مؤقتًا.'});
  assert.ok(text(t,'cwLastFailureNext').startsWith('الخطوة التالية: أعد قراءة المخطط المحفوظ لاحقًا'),'a stop on our side, whatever was asked');
  assert.ok(!text(t,'cwLastFailureNext').includes('تُحسب'),'only a design is counted in the trial\'s designs');
}
console.log('PASS: a plan read that failed gives the drawing\'s way on, never «راجع وصفك»');

// Launch test round 3 (L3-6, job 32b72080): on another device the failed quick generation came
// back as its request's brief, the owner's sentence and sixteen lines the page had added, and
// every value he had confirmed was empty. The box gets his words; with no saved version, the
// attempt's rows and plot block fill step ١ as a version's do.
{
  const OWNER='عمارة سكنية في الرياض على أرض 20 × 25 م، الشارع جنوب، ثلاثة أدوار، شقتان في كل دور، مواقف في القبو';
  const BRIEF=OWNER+'\n\nنوع المشروع: سكني / عمارة / فيلا\nإجمالي الشقق: 6\nعدد الشقق في كل دور: 2\nالمدينة: الرياض؛ جهة الشارع: جنوب.';
  const rows=[{id:'brief-2',metric:'level_count',expected:3,source:'requested',source_id:'brief:text',confirmed:true}];
  const plot={parking:{placement:'none'},streets:['S'],setbacks_m:{},landing_entries:false};
  const t=setup({head:null});
  t.card.renderLastFailure({id:'J10',kind:'generate',error_code:'ACS_PROVIDER_BUDGET_EXHAUSTED',error_message:'بلغ المقترح حد الاستدعاءات.',
    brief:BRIEF,requirements:rows,plot});
  t.node('cwBrief').value='';
  assert.equal(t.card.restoreFailureBrief(),true);
  assert.equal(t.node('cwBrief').value,OWNER,'his words, not the sixteen lines');
  assert.equal(t.node('cwLastFailureBrief').hidden,true,'the box holds the attempt\'s words: nothing to offer');
  t.node('cwBrief').value='وصف آخر';t.card.renderLastFailure({id:'J10',kind:'generate',brief:BRIEF});
  assert.equal(t.node('cwLastFailureBrief').hidden,false,'another text in the box: the attempt\'s words are offered');
  t.card.renderLastFailure({id:'J10',kind:'generate',error_code:'ACS_PROVIDER_BUDGET_EXHAUSTED',brief:BRIEF,requirements:rows,plot});
  const state={ok:true,head:null,history:[]};
  assert.deepEqual(JSON.parse(JSON.stringify(t.card.failedAttempt(state))),{...state,brief:BRIEF,requirements:rows,plot_input:plot},
    'filled as a version: brief, rows, plot');
  assert.equal(t.card.failedAttempt({...state,brief:'نسخة محفوظة'}),null,'a saved version opens as before');
  t.card.renderLastFailure({id:'J11',kind:'generate',brief:BRIEF});
  assert.deepEqual(JSON.parse(JSON.stringify(t.card.failedAttempt(state).requirements)),[],'an older job without rows: the words alone');
}
console.log('PASS: a failed attempt opened on another device brings back the owner\'s words, rows and plot (L3-6)');

// D4-05 (FB-24): a job a deploy cut (SERVER_RESTART). With saved stages the card offers
// the resume as for any resumable stop; without them it says to send the same request
// again, unchanged, never «راجع وصفك»; an edit, to send the same edit again.
{
  const t=setup({head:null});
  t.card.renderLastFailure({id:'J12',kind:'generate',error_code:'SERVER_RESTART',way:'again',can_resume:false,brief:'فيلا',
    error_message:'توقف التوليد قبل أن يكتمل لأن الخادم أُعيد تشغيله لتحديثه، فلم تُحفظ نسخة ونسختك كما هي.'});
  assert.equal(text(t,'cwLastFailureNext'),'الخطوة التالية: أرسل الطلب مرة أخرى بالوصف نفسه؛ لا يلزمك تغيير شيء.');
  t.node('cwBrief').value='فيلا';
  t.card.retryAfterFailure();
  assert.equal(t.statuses.at(-1)[1],'وصفك في خانة الوصف. حاول مرة أخرى بالوصف نفسه؛ لا يلزمك تغيير شيء.');
  t.card.renderLastFailure({id:'J13',kind:'generate',error_code:'SERVER_RESTART',can_resume:true,brief:'فيلا',error_message:'احتُفظ بالمراحل التي اكتملت.'});
  assert.match(text(t,'cwLastFailureNext'),/^الخطوة التالية: استأنف المراحل المحفوظة/);
  t.card.renderLastFailure({id:'J14',kind:'chat_edit',error_code:'SERVER_RESTART',way:'again',can_resume:false,error_message:'توقف التعديل قبل أن يكتمل.'});
  assert.equal(text(t,'cwLastFailureNext'),'الخطوة التالية: أرسل التعديل مرة أخرى كما هو؛ لا يلزمك تغييره.');
}
console.log('PASS: a job a deploy cut is resumed, or sent again unchanged (D4-05)');

// Audit 25 Dec 2026 (member_journey#1): with both free designs used the card still offered «صمّم
// مرة أخرى», and the refusal came only after the confirmation. An account with none left is told
// so in place of another try, a building too large for one design included (phases need designs).
for(const code of ['DESIGNER_FAILED','DESIGNER_BUILDING_TOO_LARGE']){
  const fail={id:'J15',kind:'design',error_code:code,way:'again',counted:false,files:false,brief:'فيلا',error_message:'لم يكتمل التصميم.'};
  const none=setup({head:null,limit:2,left:0});
  none.card.renderLastFailure(fail);
  assert.ok(text(none,'cwLastFailureNext').startsWith('الخطوة التالية: لم يبق لحسابك تصميم كامل في الفترة التجريبية. '),text(none,'cwLastFailureNext'));
  assert.equal(text(none,'cwLastFailureRetry'),'العودة إلى الوصف');
  none.node('cwBrief').value='فيلا';none.card.retryAfterFailure();
  assert.match(none.statuses.at(-1)[1],/^لم يبق لحسابك تصميم كامل/);
  for(const other of [{limit:2,left:1},{limit:2,left:null},{limit:2},{limit:null,left:0}]){
    const t=setup({head:null,...other});t.card.renderLastFailure(fail);
    assert.doesNotMatch(text(t,'cwLastFailureNext'),/لم يبق/,'a design may be left, or the limit does not hold the account: '+JSON.stringify(other));
  }
}
console.log('PASS: an account with no design left is told so in place of another try (member_journey#1)');

// Audit 25 Dec 2026 (service2#2): a locked room is unlocked; the same edit again is paid for again.
{
  const t=setup();
  t.card.renderLastFailure({id:'J16',kind:'chat_edit',error_code:'LOCK_VIOLATION',way:'unlock',error_message:'هذه الغرفة مقفلة.'});
  assert.match(text(t,'cwLastFailureNext'),/^الخطوة التالية: ألغِ القفل من المخطط .*أو اطلب تغييرًا لا يمسّ المقفل/);
  assert.ok(!text(t,'cwLastFailureNext').includes('مرة أخرى'));
}
console.log('PASS: a refusal for a locked room says to unlock it (service2#2)');
