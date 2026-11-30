import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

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

function setup({head='R1'}={}){
  const nodes=new Map(),statuses=[],steps=[],requests=[];
  const node=id=>{if(!nodes.has(id)){const classes=new Set();nodes.set(id,{id,hidden:id==='cwLastFailure',dataset:{},children:[],textContent:'',value:'',
    classList:{toggle:(name,on)=>{on?classes.add(name):classes.delete(name);},contains:name=>classes.has(name)},
    replaceChildren(){this.children=[];},append(child){this.children.push(child);},focus(){},scrollIntoView(){},dispatchEvent(){}});}
    return nodes.get(id);};
  const context=vm.createContext({
    $:node,pendingJob:null,state:{head,revision_id:head},Event:class{constructor(name){this.type=name;}},
    hasArabic:text=>/[؀-ۿ]/.test(text),
    el:(tag,text,parent)=>{const n={tag,textContent:text,dataset:{},childElementCount:0,children:[],setAttribute(){},
      append(child){this.children.push(child);this.childElementCount++;}};parent?.append?.(n);return n;},
    fileButtons:(list,job,files)=>{for(const f of files)list.append({tag:'button',textContent:f.filename});},
    api:async body=>{requests.push(body);return {files:[{filename:'plans.pdf'},{filename:'model.glb'}]};},
    step:(n)=>steps.push(n),status:(text,error)=>statuses.push([error?'error':'info',text]),
  });
  vm.runInContext(cardSource+';globalThis.__card={renderLastFailure,retryAfterFailure,failureFiles};',context);
  return {card:context.__card,node,statuses,steps,requests};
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
  const t=setup({head:null});
  t.card.renderLastFailure({id:'J7',kind:'design',error_code:code,files:false,brief:'فيلا',
    error_message:'التصميم الكامل متوقف مؤقتًا لسبب تشغيلي من جهتنا، وقد أُبلغ فريق ACS. حاول لاحقًا.'});
  const next=text(t,'cwLastFailureNext');
  assert.ok(next.startsWith('الخطوة التالية: حاول مرة أخرى بعد قليل بالوصف نفسه')&&next.includes('لا تُحسب من تصاميمك اليومية'),code+': '+next);
  assert.ok(!next.includes('راجع وصفك'),code+': never «راجع وصفك»');
  assert.equal(text(t,'cwLastFailureRetry'),'العودة إلى الوصف',code+': never «صمّم مرة أخرى»');
  t.node('cwBrief').value='فيلا';
  t.card.retryAfterFailure();
  assert.equal(t.statuses.at(-1)[1],'وصفك محفوظ في خانة الوصف. التوقف كان من جهتنا وأُبلغ فريق ACS؛ حاول بعد قليل بالوصف نفسه.',code);
}
console.log('PASS: a design the provider stopped mid-run is ours: no «راجع وصفك», no «صمّم مرة أخرى», not the day\'s design');

// Live QA 2026-11-30: the owner's plan read failed and the card said «راجع وصفك في
// خانة الوصف»: the way on of a read is about the drawing, never the brief.
for(const [code,words] of [['PLAN_SOURCE_GEOMETRY_INCOMPLETE','ارفع صورة أوضح للمخطط'],['PLAN_SOURCE_READ_MALFORMED','أعد القراءة بعد قليل'],['ACS_UPSTREAM_TIMEOUT','أعد قراءة المخطط المحفوظ']]){
  const t=setup();
  t.card.renderLastFailure({id:'J8',kind:'read_plan',error_code:code,error_message:'تعذّر استخراج حدود الغرف دون تداخل بعد مراجعة الصورة.'});
  const next=text(t,'cwLastFailureNext');
  assert.ok(next.includes(words),code+': '+next);
  assert.ok(!next.includes('راجع وصفك'),code+': never «راجع وصفك»: '+next);
  assert.equal(text(t,'cwLastFailureTitle').startsWith('لم تكتمل قراءة المخطط المرفوع'),true);
}
{
  const t=setup();
  t.card.renderLastFailure({id:'J9',kind:'read_plan',error_code:'ACS_UPSTREAM_BILLING',error_message:'متوقف مؤقتًا.'});
  assert.ok(text(t,'cwLastFailureNext').startsWith('الخطوة التالية: حاول مرة أخرى بعد قليل'),'a stop on our side, whatever was asked');
  assert.ok(!text(t,'cwLastFailureNext').includes('تصاميمك اليومية'),'only a design is counted in the day\'s designs');
}
console.log('PASS: a plan read that failed gives the drawing\'s way on, never «راجع وصفك»');
