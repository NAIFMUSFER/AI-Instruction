import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import * as THREE from 'three';

// Launch test round 1 (2026-12-02): the page side of written edits and paid actions.
// The shipped code is run here against stand-ins; no network, no provider.
const source=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
const {roleName}=await import('../../public/app/core/plan-labels.mjs');
const slice=(from,to)=>{const a=source.indexOf(from),b=source.indexOf(to,a);assert.ok(a>0&&b>a,from);return source.slice(a,b);};
let passed=0;const ok=(cond,message)=>{assert.ok(cond,message);passed++;};
// Each finding is checked on its own, so a run on the code before the fix lists every one that fails.
const failed=[];
async function check(name,body){try{await body();console.log('PASS: '+name);}catch(error){failed.push(name);console.log('FAIL: '+name+' — '+String(error?.message||error).split('\n')[0].slice(0,300));}}

// ── Rule 5: «إرسال التعديل» asks first, with the edit's cost ──────────────────
await check('Rule 5: the written edit asks first, with its cost',async()=>{
  const ctx=vm.createContext({});
  vm.runInContext(slice('const requestsText=','function refusedGeneration(')+';globalThis.t={chatConfirmText,FREE_TRIAL,CHAT_CALLS};',ctx);
  const text=ctx.t.chatConfirmText();
  ok(text.includes('التكلفة: حتى 3 طلبات للذكاء الاصطناعي، مجانًا في الفترة التجريبية')&&!text.includes('رصيد'),text);
  ok(text.includes('نسخة جديدة (مسودة)')&&text.includes('مقاس مقترح'),'what it does and what happens when a size does not fit: '+text);
  const submit=slice("$('cwChatForm').addEventListener('submit'","$('cwSelection').addEventListener");
  const asked=submit.indexOf('await confirmPaid(chatConfirmText()'),sent=submit.indexOf('await api(body)');
  ok(asked>0&&sent>asked,'the edit is sent only after the confirmation');
  ok(submit.includes("max_provider_calls:CHAT_CALLS"),'the ceiling the dialog states is the one sent');
  ok(!/من الرصيد|رصيد الذكاء/.test(source),'«الرصيد» is gone from the page');
});

// ── A-3, P-7, C-4: how a finished written edit is said ─────────────────────
const handler=slice('async function handleJob(','function download(');
function jobSetup({state={head:'R1',revision_id:'R1'},refreshTo=null}={}){
  const statuses=[],failures=[],refreshes=[];
  const node=new Map(),$=id=>{if(!node.has(id))node.set(id,{id,hidden:false,dataset:{},options:[],value:'',textContent:''});return node.get(id);};
  const context=vm.createContext({$,pendingJob:'J1',pollTimer:null,state,packet:null,progressState:null,
    stopProgress(){},clearTimeout(){},setTimeout(){},progressPhase(){},setBusy(){},schedulePoll(){},clearOfBanner(){},
    renderLastFailure:job=>failures.push(job),jobKey:()=>'job',localStorage:{removeItem(){},setItem(){}},
    status:(text,error)=>statuses.push([error?'error':'info',text]),showComparison(){},hideChoice(){},showChoice(){},listGenerated:async()=>{},
    designNotices:()=>[],api:async()=>{throw new Error('no request expected');}});
  context.refresh=async rid=>{refreshes.push(rid??null);context.state=rid?{head:refreshTo||rid,revision_id:rid,history:[{},{},{},{}]}:{head:refreshTo,revision_id:refreshTo,history:[{},{},{},{}]};};
  vm.runInContext(handler,context);
  return {context,statuses,failures,refreshes};
}
await check('A-3: a failed edit is said as an edit',async()=>{
  // A-3: an edit followed from another device (no progress state here) ended as
  // «لم يكتمل التوليد السريع» with «راجع وصفك»: the job's own kind is used.
  const t=jobSetup();
  await t.context.handleJob({id:'J1',kind:'chat_edit',state:'FAILED',error_code:'ACS_TIMEOUT',provider_calls:2,can_resume:false,choice:null,
    error_message:'لم يُنهِ الذكاء الاصطناعي التعديل خلال مهلته (14 دقيقة)، فأوقفناه ولم يُطبّق. نسختك كما هي. استُخدم في هذه المحاولة طلبان للذكاء الاصطناعي، مجانًا في الفترة التجريبية.'});
  ok(t.failures[0].kind==='chat_edit','the failure card is an edit\'s: '+t.failures[0].kind);
  const [kind,text]=t.statuses.at(-1);
  ok(kind==='error'&&text.includes('أرسل الطلب مرة أخرى، ويفضَّل أن تقسمه')&&!text.includes('راجع وصفك'),text);
  const fallback=jobSetup();
  await fallback.context.handleJob({id:'J1',kind:'chat_edit',state:'FAILED',error_code:'X',provider_calls:0,choice:null,error_message:'Upstream error'});
  ok(fallback.statuses.at(-1)[1].startsWith('تعذّر إكمال التعديل.'),'an edit is never «تعذّر إكمال التوليد»: '+fallback.statuses.at(-1)[1]);
});
await check('C-4/V-1: a no-change edit gives the way on that fits',async()=>{
for(const [outcome,words] of [['already_done','لا يلزمك طلب آخر لهذا'],['no_space','اطلب مقاسًا أصغر قليلًا'],['not_possible','اطلب بديلًا يتجنب السبب']]){
  // C-4, V-1: the way on follows what the reply found, never «اذكر الغرفة والمقاس» to an owner who did.
  const t=jobSetup();
  await t.context.handleJob({id:'J1',kind:'chat_edit',state:'FAILED',error_code:'CHAT_EDIT_NO_CHANGE',outcome,provider_calls:1,choice:null,
    error_message:'لم يتغيّر المخطط: أعاد الذكاء الاصطناعي المخطط نفسه دون أي تعديل في الغرف أو الأبواب أو النوافذ، فلم نحسب طلبك منفّذًا.'});
  const [kind,text]=t.statuses.at(-1);
  ok(kind==='info'&&text.includes(words)&&!text.includes('اذكر الغرفة'),outcome+': '+text);
  ok(t.failures[0].outcome===outcome,'the card is told the finding');
}
});
await check('C-4: «مقاس مقترح» is offered, not refused',async()=>{
  // «مقاس مقترح»: a notice, kept for the owner; the card offers it.
  const t=jobSetup();
  const proposal={proposed:[3,4],requested:[3,4.3],before:[3,3.5],room_name:'غرفة الأشعة',adopted_revision_id:null};
  await t.context.handleJob({id:'J1',kind:'chat_edit',state:'FAILED',error_code:'CHAT_EDIT_PROPOSED_SIZE',proposal,provider_calls:1,choice:null,
    error_message:'مقاس مقترح لـ«غرفة الأشعة»: 3 × 4 م صافية بين الجدران، بدل 3 × 4.3 م التي طلبتها، لأنها لا تتسع في مكانها.'});
  const [kind,text]=t.statuses.at(-1);
  ok(kind==='info'&&text.startsWith('مقاس مقترح لـ«غرفة الأشعة»')&&text.includes('اعتمد المقاس المقترح'),text);
  ok(JSON.stringify(t.failures[0].proposal)===JSON.stringify(proposal),'the card gets the proposal');
});
await check("P-7: the latest version is reopened, not a stale job's",async()=>{
  // P-7: this browser kept the id of a design that ended long ago; reopening followed
  // it and opened its version (V2), not the latest, and the edit stayed locked.
  const t=jobSetup({refreshTo:'R4'});
  await t.context.handleJob({id:'J1',state:'SUCCEEDED',revision_id:'R2',reference_revision_id:'R1',provider_calls:0,choice:null,kind:'design'});
  ok(JSON.stringify(t.refreshes)===JSON.stringify(['R2',null]),'then the latest version is opened: '+JSON.stringify(t.refreshes));
  ok(t.context.state.revision_id==='R4','the head is on screen');
  ok(t.statuses.at(-1)[1].startsWith('فتحنا آخر نسخة من مشروعك (V4)')&&!t.statuses.at(-1)[1].includes('اكتمل'),t.statuses.at(-1)[1]);
  const fresh=jobSetup();
  await fresh.context.handleJob({id:'J1',state:'SUCCEEDED',revision_id:'R2',reference_revision_id:'R1',provider_calls:1,choice:null});
  ok(JSON.stringify(fresh.refreshes)===JSON.stringify(['R2']),'a job that made the latest version opens it once');
});

// ── The failure card ──────────────────────────────────────────────────────
const cardSource=slice('const JOB_KINDS=','// The report on the page');
function card({head='R1'}={}){
  const nodes=new Map();
  const node=id=>{if(!nodes.has(id)){const classes=new Set();nodes.set(id,{id,hidden:id==='cwLastFailure'||id==='cwLastFailureAdopt',dataset:{},children:[],textContent:'',value:'',
    classList:{toggle:(name,on)=>{on?classes.add(name):classes.delete(name);},contains:name=>classes.has(name)},
    replaceChildren(){this.children=[];},append(child){this.children.push(child);},focus(){},scrollIntoView(){},dispatchEvent(){}});}return nodes.get(id);};
  const requests=[],statuses=[];
  const context=vm.createContext({$:node,pendingJob:null,state:{head,revision_id:head},Event:class{},hasArabic:t=>/[؀-ۿ]/.test(t),
    el:()=>({append(){},setAttribute(){}}),fileButtons(){},step(){},status:(text)=>statuses.push(text),
    api:async body=>{requests.push(body);return {revision_id:'R2'};},refresh:async()=>{}});
  vm.runInContext(cardSource+';globalThis.__card={renderLastFailure,adoptProposedSize};',context);
  return {...context.__card,node,requests,statuses};
}
await check('the failure card: edits, findings, the proposal taken free',async()=>{
  const c=card();
  c.renderLastFailure({id:'J1',kind:'chat_edit',error_code:'ACS_UPSTREAM_INVALID_JSON',error_message:'أعاد الذكاء الاصطناعي ردًا لا يمكن تطبيقه على مخططك، فلم يُطبّق التعديل.'});
  ok(c.node('cwLastFailureTitle').textContent==='لم يكتمل التعديل بالكتابة','P-3\'s card is titled as an edit');
  ok(c.node('cwLastFailureNext').textContent.includes('قسمه')||c.node('cwLastFailureNext').textContent.includes('تقسمه'),c.node('cwLastFailureNext').textContent);
  c.renderLastFailure({id:'J2',kind:'chat_edit',error_code:'CHAT_EDIT_NO_CHANGE',outcome:'already_done',error_message:'لم يتغيّر المخطط.'});
  ok(c.node('cwLastFailureNext').textContent.startsWith('الخطوة التالية: لا يلزمك طلب آخر لهذا'),c.node('cwLastFailureNext').textContent);
  c.renderLastFailure({id:'J3',kind:'chat_edit',error_code:'CHAT_EDIT_PROPOSED_SIZE',proposal:{proposed:[3,4],requested:[3,4.3]},
    error_message:'مقاس مقترح لـ«غرفة الأشعة»: 3 × 4 م صافية.'});
  ok(c.node('cwLastFailureTitle').textContent==='مقاس مقترح بانتظار موافقتك','a proposal is a notice: '+c.node('cwLastFailureTitle').textContent);
  ok(c.node('cwLastFailure').classList.contains('cw-last-notice'));
  ok(c.node('cwLastFailureAdopt').hidden===false&&c.node('cwLastFailureRetry').textContent==='اكتب تعديلًا آخر');
  await c.adoptProposedSize();
  ok(JSON.stringify(c.requests)===JSON.stringify([{action:'adopt_proposed_size',job_id:'J3',expected_head:'R1',confirmed:true}]),JSON.stringify(c.requests));
  ok(c.statuses.at(-1).includes('دون طلب جديد للذكاء الاصطناعي'),'said free');
  c.renderLastFailure({id:'J4',kind:'chat_edit',error_code:'CHAT_EDIT_PROPOSED_SIZE',proposal:{proposed:[3,4],adopted_revision_id:'R2'},error_message:'مقاس مقترح.'});
  ok(c.node('cwLastFailureAdopt').hidden===true,'taken once: no button');
});

// ── A-3: a running edit followed elsewhere keeps its kind and says what it does ─
await check('A-3: a running edit followed elsewhere stays an edit',async()=>{
  const follow=slice('function followRunning(){','// A control the page shows at once');
  const begun=[];const ctx=vm.createContext({pendingJob:null,state:{running_job:{id:'J1',created_at:'2026-12-02T03:32:09Z',design:false,kind:'chat_edit'}},
    beginJob:(id,saved)=>begun.push([id,saved.kind]),$:()=>({hidden:true}),Date});
  vm.runInContext(follow+';globalThis.f=followRunning;',ctx);ctx.f();
  ok(begun[0][1]==='chat_edit','the followed job is an edit');
  ok(/UNDERSTANDING:progressState\.kind==='chat_edit'\?'الذكاء الاصطناعي يطبّق تعديلك على المخطط/.test(source),'its phase is said as an edit, never «فهم برنامج المشروع»');
});

// ── Rule 4: codes and English the owner saw ──────────────────────────────
const lockSlice=slice('const LOCK_TARGETS=','\nfunction renderVersions(');
const reportSlice=()=>slice('const REPORT_FILES=','function showReport(');
function words({engineer=false,packet=null}={}){
  const names={'level_0/level_0_warehouse_1':'المستودع – الدور الأرضي','/level_0_warehouse_1':'المستودع – الدور الأرضي'};
  const ctx=vm.createContext({roleName,hasArabic:t=>/[؀-ۿ]/.test(t),engineerIds:()=>engineer,packet,WALL_NAMES:{N:'الشمالي',S:'الجنوبي',E:'الشرقي',W:'الغربي'},
    roomName:(template,id)=>names[(template||'')+'/'+id]||'فراغ'});
  vm.runInContext(lockSlice+reportSlice()+';globalThis.w={ownerText,ownerReport,slotLabel};',ctx);
  return ctx.w;
}
await check('Rule 4: module names, wall letters, slots and the designer report in Arabic',async()=>{
  const packet={projections:[{primitives:[{source:{kind:'space',template:'level_0',room_id:'level_0_warehouse_1'}}],source_map:[]}]};
  const w=words({packet});
  const assumptions=['افتراض: الارتدادات الجانبية والخلفية 1.5 م — §4-1-4 (4) (قيمة acs_plot_rules الافتراضية).',
    'افتراض: الارتدادات 3 م أمامي، أقرب قيم متاحة في acs_plot_rules (فئة العمائر، اشتراطات المباني السكنية 2024).',
    'افتراض: ارتدادات 6.00 م؛ قيمة تخطيطية من ACS وليست اشتراطًا بلديًا (acs_plot_rules لا يغطي المستودعات).'];
  for(const line of assumptions.map(w.ownerText))ok(!line.includes('عنصر في التصميم')&&line.includes('جدول اشتراطات الأرض')&&!/acs_/.test(line),line);
  ok(w.ownerText('جدرانها الثلاثة الأخرى (N, S, E) داخلية، والجدار الوحيد (W)')==='جدرانها الثلاثة الأخرى (الشمالي والجنوبي والشرقي) داخلية، والجدار الوحيد (الغربي)');
  ok(w.ownerText('موقف carport موجود أصلاً في site.features بسقيفة (canopy)')==='موقف مظلل موجود أصلاً في عناصر الموقع بسقيفة');
  ok(w.slotLabel('level_0_warehouse_1/dock-s#1')==='رصيف 1 – المستودع – الدور الأرضي',w.slotLabel('level_0_warehouse_1/dock-s#1'));
  ok(w.ownerText('الرصيف level_0_warehouse_1/dock-s#1 عند 30.1 م').includes('رصيف 1 – المستودع'),'in a sentence too');
  const report=fs.readFileSync('tests/remediation/fixtures/launch_villa_report.md','utf8');
  const shown=w.ownerReport(report);
  for(const gone of ['CONCEPT DESIGN','acs_validate','issues(every=True','acs_plot_rules','building.json','street N 15 m'])ok(!shown.includes(gone),gone+' is gone');
  ok(shown.includes('تصميم مبدئي — ليس للتنفيذ ولا للترخيص')&&shown.includes('- فحص التصميم: لا ملاحظات مانعة.'),'the checks by name');
  const latin=shown.split('\n').filter(l=>/[A-Za-z]{2,}/.test(l.replace(/ACS|PDF|AutoCAD|DXF/g,'')));
  ok(latin.length===0,'no English left: '+latin.join(' | '));
  ok(words({engineer:true,packet}).ownerReport(report)===report,'the engineer view keeps the report as written');
});
await check('Rule 4: room uses in the comparison, no X/Z',async()=>{
  // The version comparison and the metrics table: room uses in Arabic, unknown keys not raw.
  const show=slice('function showComparison(data) {','function svg(');
  ok(show.includes('value(a[k],ROLE_METRIC.test(k))')&&show.includes("metricNames[k]||(engineerIds()?k:'مؤشر آخر')"),'the comparison reads uses as the metrics table does');
  ok(roleName('electrical')==='غرفة الكهرباء'&&roleName('guard')==='غرفة الحارس','«electrical, guard» have Arabic names');
  ok(!/X \(م\)|Z \(م\)|\(X\/Z\)/.test(slice('<section data-step-panel="3"','</section>')),'the room editor names no X or Z');
  ok(!/مواضع الأرصفة [XZ]/.test(source),'nor the dock positions');
});

// ── The phone walk tip: the pad on a touch device, even when its pointer reads «fine» ─
await check('the phone walk tip: the pad on a touch device',async()=>{
  const {touchFirst,walkAdvice}=await import('../../public/app/ui/approved-viewer.mjs');
  const env=(matches,touch=0)=>({matchMedia:q=>({matches:matches.includes(q)}),navigator:{maxTouchPoints:touch}});
  ok(touchFirst(env(['(pointer: coarse)'])),'a phone');
  ok(touchFirst(env(['(any-pointer: coarse)'],5)),'a phone whose primary pointer reads fine (no hover)');
  ok(touchFirst(env([],5)),'touch points and no fine pointer');
  ok(!touchFirst(env(['(pointer: fine)','(any-pointer: fine)','(hover: hover)'])),'a computer');
  ok(!touchFirst(env(['(pointer: fine)','(any-pointer: fine)','(any-pointer: coarse)','(hover: hover)'],10)),'a touch laptop with a mouse keeps the keys');
  ok(!walkAdvice(true).join(' ').includes('WASD'));
  const page=fs.readFileSync('public/index.html','utf8'),css=fs.readFileSync('public/app/styles/app.css','utf8');
  ok(/<span id="walkHint">اسحب للنظر · الدائرة للحركة<span class="walk-keys">/.test(page)&&!/lang="en" dir="ltr">(Field of view|Eye height|Speed)/.test(page),'the visitor walk: Arabic, the keys apart');
  ok(/@media \(pointer: coarse\), \(any-pointer: coarse\) and \(hover: none\)\{#walkHint \.walk-keys\{display:none\}\}/.test(css),'and hidden on a touch device');
});

// ── The album follows the street side; the aerial is not the front again ──
await check('the album follows the street side',async()=>{
  const {albumCameras,streetFront}=await import('../../public/app/ui/album-views.mjs');
  const v=(x,y,z)=>new THREE.Vector3(x,y,z),box=(a,b)=>new THREE.Box3(v(...a),v(...b));
  const built=box([0,0,0],[16,7,12]);
  ok(streetFront({streets:['N']}).equals(v(0,0,-1))&&streetFront({streets:['S','E']}).equals(v(0,0,1)),'the first street stated');
  ok(streetFront({street:box([-2,0,-6],[18,.1,-3]),built}).equals(v(0,0,-1)),'the side a street mesh lies on');
  ok(streetFront({})===null,'neither: the viewer keeps its own front');
  const cams=albumCameras({built,front:streetFront({streets:['N']}),ground:0,fov:43,pools:[],rooms:[],door:null},1);
  const at=name=>cams.find(c=>c.name===name);
  ok(at('front').position.z<0&&at('rear').position.z>12,'the front from the street (north), the rear from the garden side');
  const dir=c=>c.position.clone().sub(c.target).setY(0).normalize();
  ok(dir(at('front')).angleTo(dir(at('aerial')))>Math.PI/3,'the aerial from the other corner: '+dir(at('front')).angleTo(dir(at('aerial'))).toFixed(2));
  const viewer=fs.readFileSync('public/app/ui/approved-viewer.mjs','utf8');
  ok(viewer.includes("streetFront({street:nodeBox(streetNode),built})")&&viewer.includes("siteNode('street'),gateNode=siteNode('gate')"),'the designer model\'s album faces its SITE_street');
  ok(viewer.includes('const albumFront=streetFront({streets:')&&viewer.includes('onSide(mesh,albumFront)'),'the approved model\'s album faces the stated street');
});

if(failed.length){console.log('CHAT EDIT LAUNCH UI: '+failed.length+' failed: '+failed.join(' | '));process.exit(1);}
console.log('CHAT EDIT LAUNCH UI: '+passed+' passed; the edit asks first with its cost, failures and no-changes said as edits with their way on, «مقاس مقترح» taken free, the latest version reopened, no codes or English, the walk tip per device, the album from the street');
