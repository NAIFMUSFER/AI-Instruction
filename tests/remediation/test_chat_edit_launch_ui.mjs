import assert from 'node:assert/strict';
import fs from 'node:fs';
import {CHANGED_AFTER,OTHER_WORDS} from '../../public/app/ui/step-one.mjs';
import vm from 'node:vm';
import * as THREE from 'three';
// The card's words live in failure-words.mjs; the page imports them, so its slices run with them.
import * as failureWords from '../../public/app/ui/failure-words.mjs';
import {ownerReport} from '../../public/app/ui/design-report.mjs';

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
  vm.runInContext(slice('const requestsText=','const RUNNING_REFUSALS=')+';globalThis.t={chatConfirmText,FREE_TRIAL,CHAT_CALLS};',ctx);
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
const handler=slice('const unproved=','\n')+'\n'+slice('async function handleJob(','function download(');
// card: the failure card is on screen once the job ends (renderLastFailure shows it).
// Without it the status line says the reason and the way on itself.
function jobSetup({state={head:'R1',revision_id:'R1'},refreshTo=null,card=false}={}){
  const statuses=[],failures=[],refreshes=[],toasts=[],landed=[],made=[];
  const node=new Map(),$=id=>{if(!node.has(id))node.set(id,{id,hidden:false,dataset:{},options:[],value:'',textContent:'',closest:()=>null,scrollIntoView(){toasts.push('scroll:'+id);}});return node.get(id);};
  $('cwLastFailure').hidden=!card;
  const context=vm.createContext({...failureWords,trialUsedUp:()=>'',freshTrialBalance:async()=>{},lastFailure:null,$,pendingJob:'J1',pollTimer:null,state,packet:null,progressState:null,
    runWords:null,stopProgress(){},clearTimeout(){},setTimeout(){},progressPhase(){},setBusy(){},schedulePoll(){},clearOfBanner(){},journey(){return false;},projectId:null,
    hideToast:()=>toasts.push('hidden'),matchMedia:()=>({matches:true}),scrollMotion:()=>'auto',
    renderLastFailure:job=>failures.push(job),jobKey:()=>'job',localStorage:{removeItem(){},setItem(){}},
    status:(text,error,opts)=>statuses.push([error?'error':'info',text,opts]),showComparison(){},hideChoice(){},showChoice(){},listGenerated:async()=>{},
    designNotices:()=>[],api:async()=>{throw new Error('no request expected');},window:{ACS:{engineerNotesCarried:text=>made.push(text)}},
    memberStudio:{land(){landed.push(context.state?.revision_id);},inspect:()=>({open:false})}});
  context.refresh=async rid=>{refreshes.push(rid??null);context.state=rid?{head:refreshTo||rid,revision_id:rid,history:[{},{},{},{}]}:{head:refreshTo,revision_id:refreshTo,history:[{},{},{},{}]};};
  vm.runInContext(handler+";sentEdits.set('J1',{text:'المطبخ: وسّعه',asked:'المطبخ: وسّعه'});",context);
  return {context,statuses,failures,refreshes,toasts,landed,made,$};
}
await check('A-3: a failed edit is said as an edit',async()=>{
  // A-3: an edit followed from another device (no progress state here) ended as
  // «لم يكتمل التوليد السريع» with «راجع وصفك»: the job's own kind is used.
  const t=jobSetup();
  await t.context.handleJob({id:'J1',kind:'chat_edit',state:'FAILED',error_code:'ACS_TIMEOUT',way:'shorter',provider_calls:2,can_resume:false,choice:null,
    error_message:'لم يُنهِ الذكاء الاصطناعي التعديل خلال مهلته (14 دقيقة)، فأوقفناه ولم يُطبّق. نسختك كما هي. استُخدم في هذه المحاولة طلبان للذكاء الاصطناعي، مجانًا في الفترة التجريبية.'});
  ok(t.failures[0].kind==='chat_edit','the failure card is an edit\'s: '+t.failures[0].kind);
  assert.deepEqual(t.made,[],'a failed edit carried out no note');
  // Audit 25 Dec 2026: the page's own record dropped both, so the card guessed the way on from
  // a list of its own and never said whether a failed design was counted.
  ok(t.failures[0].way==='shorter','the card is told the server\'s way on');
  const design=jobSetup();
  await design.context.handleJob({id:'J1',kind:'design',state:'FAILED',error_code:'STALE_REVISION',way:'latest',counted:true,provider_calls:1,choice:null,error_message:'تغيّر المشروع.'});
  ok(design.failures[0].counted===true&&design.failures[0].way==='latest','and whether the design was counted');
  const [kind,text]=t.statuses.at(-1);
  ok(kind==='error'&&text.includes('أرسل الطلب مرة أخرى، ويفضَّل أن تقسمه')&&!text.includes('راجع وصفك'),text);
  const fallback=jobSetup();
  await fallback.context.handleJob({id:'J1',kind:'chat_edit',state:'FAILED',error_code:'X',provider_calls:0,choice:null,error_message:'Upstream error'});
  ok(fallback.statuses.at(-1)[1].startsWith('تعذّر إكمال التعديل.'),'an edit is never «تعذّر إكمال التوليد»: '+fallback.statuses.at(-1)[1]);
});
await check('C-4/V-1: a no-change edit gives the way on that fits',async()=>{
for(const [outcome,words] of [['already_done','لا يلزمك طلب آخر لهذا'],['no_space','اطلب مقاسًا أصغر قليلًا'],['not_possible','اطلب بديلًا يتجنبه']]){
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
  ok(t.statuses.at(-1)[1].startsWith('فتحنا آخر نسخة من مشروعك (النسخة 4)')&&!t.statuses.at(-1)[1].includes('اكتمل'),t.statuses.at(-1)[1]);
  ok(JSON.stringify(t.landed)===JSON.stringify(['R4']),'the 3D studio opens on the latest version, never the old one: '+JSON.stringify(t.landed));
  const fresh=jobSetup();
  await fresh.context.handleJob({id:'J1',state:'SUCCEEDED',revision_id:'R2',reference_revision_id:'R1',provider_calls:1,choice:null});
  ok(JSON.stringify(fresh.refreshes)===JSON.stringify(['R2']),'a job that made the latest version opens it once');
  ok(fresh.landed.length===0,'only a finished design opens the studio by itself');
  const design=jobSetup();
  await design.context.handleJob({id:'J1',state:'SUCCEEDED',revision_id:'R2',reference_revision_id:'R1',provider_calls:1,choice:null,kind:'design'});
  ok(JSON.stringify(design.landed)===JSON.stringify(['R2']),'a design that just finished opens in the studio');
  ok(!design.statuses.at(-1)[1].includes('غيّرت'),'nothing was changed meanwhile: nothing is said of it');
  // What he typed during the run is said at its end, for a full design as for the other jobs (member_journey#2).
  for(const kind of ['design','generate']){
    const typed=jobSetup();Object.assign(typed.context,{CHANGED_AFTER,OTHER_WORDS,runWords:{end:()=>'changed'}});
    await typed.context.handleJob({id:'J1',state:'SUCCEEDED',revision_id:'R2',reference_revision_id:'R1',provider_calls:0,choice:null,kind});
    ok(typed.statuses.at(-1)[1].endsWith(CHANGED_AFTER),kind+': '+typed.statuses.at(-1)[1]);
  }
});

// ── The failure card ──────────────────────────────────────────────────────
const cardSource=slice('const JOB_KINDS=','// The report on the page');
function card({head='R1'}={}){
  const nodes=new Map();
  const node=id=>{if(!nodes.has(id)){const classes=new Set();nodes.set(id,{id,hidden:id==='cwLastFailure'||id==='cwLastFailureAdopt',dataset:{},children:[],textContent:'',value:'',
    classList:{toggle:(name,on)=>{on?classes.add(name):classes.delete(name);},contains:name=>classes.has(name)},
    replaceChildren(){this.children=[];},append(child){this.children.push(child);},focus(){},scrollIntoView(){},dispatchEvent(){}});}return nodes.get(id);};
  const requests=[],statuses=[],made=[];
  const context=vm.createContext({...failureWords,editMade:(...told)=>made.push(told),$:node,pendingJob:null,state:{head,revision_id:head},Event:class{},
    el:()=>({append(){},setAttribute(){}}),fileButtons(){},step(){},status:(text)=>statuses.push(text),
    api:async body=>{requests.push(body);return {revision_id:'R2'};},refresh:async()=>{}});
  vm.runInContext(cardSource+';globalThis.__card={renderLastFailure,adoptProposedSize};',context);
  return {...context.__card,node,requests,statuses,made};
}
await check('the size confirmation identifies the persisted question and its revision',async()=>{
  const receipt={id:'J9',kind:'chat_edit',error_code:'CHAT_EDIT_PROPOSED_SIZE',
    proposal:{proposed:[9,9],requested:[10,9]},error_message:'مقاس مقترح.',
    decision:{id:'Q9',revision_id:'R1',state:'WAITING_FOR_DECISION'}};
  const c=card();
  c.renderLastFailure(receipt);
  await c.adoptProposedSize();
  ok(c.requests.length===1 && c.requests[0].question_id==='Q9' && c.requests[0].expected_head==='R1','question and head travel together');
  assert.deepEqual(c.made,[['J9','مقاس مقترح.']],'the notes this edit carried are done with its version, unless the card said a part was left');
  const stale=card({head:'R3'});
  stale.renderLastFailure(receipt);
  await assert.rejects(stale.adoptProposedSize(),/تغيّرت النسخة/);
  ok(!stale.requests.length,'a newer revision prevents submission');
});
await check('the failure card: edits, findings, the proposal taken free',async()=>{
  const c=card();
  c.renderLastFailure({id:'J1',kind:'chat_edit',error_code:'ACS_UPSTREAM_INVALID_JSON',way:'shorter',error_message:'أعاد الذكاء الاصطناعي ردًا لا يمكن تطبيقه على مخططك، فلم يُطبّق التعديل.'});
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
function words({engineer=false,packet=null}={}){
  const names={'level_0/level_0_warehouse_1':'المستودع – الدور الأرضي','/level_0_warehouse_1':'المستودع – الدور الأرضي'};
  const ctx=vm.createContext({roleName,hasArabic:t=>/[؀-ۿ]/.test(t),engineerIds:()=>engineer,packet,WALL_NAMES:{N:'الشمالي',S:'الجنوبي',E:'الشرقي',W:'الغربي'},
    roomName:(template,id)=>names[(template||'')+'/'+id]||'فراغ'});
  vm.runInContext(lockSlice+';globalThis.w={ownerText,slotLabel,moduleWord,moduleCall:MODULE_CALL};',ctx);
  return {...ctx.w,ownerReport:text=>ownerReport(text,{engineer,...ctx.w})};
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
  const show=slice('function showComparison(data) {','const planViews=');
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
  // Final audit FA-8: the album takes the viewer's own front (the stated street, else the plot
  // rules' streets, else the front setback), and the entrance door on it.
  ok(viewer.includes('const albumFront=front;')&&viewer.includes('streetSides(streetSite,options.assumptions,options.streets)')
    &&viewer.includes('onSide(mesh,albumFront)')&&viewer.includes('way.n.dot(albumFront)>.5'),'the approved model\'s album faces the stated street');
});

// ── Launch test round 4 (2026-12-06) ─────────────────────────────────────
await check('round 4 (L3-14): a fresh failure is said once, in its card, with no banner over the plan',async()=>{
  // 393 × 852: the same sentence in the status line, the card and a banner over the plan.
  const t=jobSetup({card:true});
  await t.context.handleJob({id:'J1',kind:'chat_edit',state:'FAILED',error_code:'ACS_TIMEOUT',way:'shorter',provider_calls:2,can_resume:false,choice:null,
    error_message:'لم يُنهِ الذكاء الاصطناعي التعديل خلال مهلته (14 دقيقة)، فأوقفناه ولم يُطبّق. نسختك كما هي.'});
  const [kind,text,opts]=t.statuses.at(-1);
  ok(t.failures[0].id==='J1','the card is given the job');
  ok(kind==='error'&&text.includes('في البطاقة أدناه')&&!text.includes('خلال مهلته')&&!text.includes('أرسل الطلب مرة أخرى'),'the line points to the card, without repeating it: '+text);
  ok(opts?.toast===false,'no banner opens over the plan: '+JSON.stringify(opts));
  ok(t.toasts.includes('hidden'),'a banner still open from the request is closed');
  const quiet=jobSetup({card:true});
  await quiet.context.handleJob({id:'J1',kind:'chat_edit',state:'FAILED',error_code:'CHAT_EDIT_NO_CHANGE',outcome:'unclear',provider_calls:1,choice:null,error_message:'لم يتغيّر المخطط.'});
  ok(quiet.statuses.at(-1)[0]==='info'&&quiet.statuses.at(-1)[1].startsWith('لم يتغيّر المخطط بطلبك الأخير؛'),quiet.statuses.at(-1)[1]);
  const step2=slice("planUpload.step2(uploaded);step(2,{record:true});status(","catch(err){safeError(err,e.submitter);}");
  ok(step2.includes(",false,{toast:false})"),'step 2 says «اختر بديلًا» in its line, not in a banner over the first option: '+step2);
});
await check('round 4 (L4-2, L4-3): the card says what to do after an unclear reply or a failed geometry check',async()=>{
  const c=card();
  c.renderLastFailure({id:'J5',kind:'chat_edit',error_code:'CHAT_EDIT_NO_CHANGE',outcome:'unclear',
    error_message:'لم يتغيّر المخطط بطلبك. ذكر الذكاء الاصطناعي أنه لم يتضح المقصود بالمطبخ: في الدور الأول مطبخان، واحد لكل شقة.'});
  const unclear=c.node('cwLastFailureNext').textContent;
  ok(unclear.includes('مطبخ الشقة 1 في الدور الأول')&&unclear.includes('اضغط الغرفة في المخطط'),'name the room with its flat, or edit it free: '+unclear);
  ok(!/[{}]|"kind"|unclear/.test(c.node('cwLastFailureReason').textContent+unclear),'no JSON, no codes');
  c.renderLastFailure({id:'J6',kind:'chat_edit',error_code:'INVALID_GEOMETRY',
    error_message:'أعاد الذكاء الاصطناعي مخططًا لم يجتز فحص الهندسة (غرف متداخلة، أو خارج حدود الأرض، أو بمقاسات غير صالحة)، فلم يُطبّق التعديل. نسختك كما هي.'});
  const geometry=c.node('cwLastFailureNext').textContent;
  ok(geometry.includes('تغييرًا واحدًا')&&geometry.includes('اضغطها في المخطط')&&!geometry.includes('راجع طلب التعديل وأرسله مرة أخرى'),geometry);
  ok(!c.node('cwLastFailureReason').textContent.includes('القديمة'),'never «المحاولة القديمة»');
});
await check('phone QA 2026-12-08 (FV-2, FA-2): a size past the building line, and a room an edit skipped, are said',async()=>{
  // FV-2: the reply reached the kitchen's size only past the building line; nothing was
  // saved, and the way on is a smaller size or a neighbour, never «أرسله مرة أخرى».
  const message='لا يتسع ما طلبته داخل خط البناء (الارتداد): «المطبخ» بمقاس 4.5 × 3.5 م، وأكبر ما يتسع لها في مكانها مقاسها الحالي 4 × 3.2 م. كان رد الذكاء الاصطناعي سيُخرج الغرفة عنه، فلم تُحفظ نسخة جديدة ولم تتغير نسختك.';
  const t=jobSetup();
  await t.context.handleJob({id:'J1',kind:'chat_edit',state:'FAILED',error_code:'CHAT_EDIT_OUTSIDE_FOOTPRINT',outcome:'no_space',provider_calls:1,choice:null,error_message:message});
  const text=t.statuses.at(-1)[1];
  ok(text.startsWith(message)&&text.includes('اطلب مقاسًا أصغر قليلًا')&&!text.includes('أرسل الطلب مرة أخرى'),text);
  const c=card();
  c.renderLastFailure({id:'J7',kind:'chat_edit',error_code:'CHAT_EDIT_OUTSIDE_FOOTPRINT',outcome:'no_space',error_message:message});
  ok(c.node('cwLastFailureNext').textContent.startsWith('الخطوة التالية: المكان لا يتسع لما طلبته'),c.node('cwLastFailureNext').textContent);
  // FA-2: a saved edit that left a room of the request as it was says so, not only «تم الحفظ».
  const line='لم يُنفَّذ كل طلبك: مقاس «المطبخ» بقي 4 × 3.2 م كما كان، لا 4.5 × 3.5 م التي طلبتها؛ لم يغيّره الرد.';
  for(const [notes,start] of [[[line,'افتراض آخر'],'تم حفظ المخطط سحابيًا، لكن '+line],[['افتراض آخر'],'تم حفظ المخطط سحابيًا. راجعه']]){
    const done=jobSetup();
    done.context.refresh=async rid=>{done.context.state={head:rid,revision_id:rid,history:[{},{}],planning_assumptions:notes};};
    // What was sent leaves the box with its version (the next request is written after what is there); what he typed meanwhile stays.
    // An edit that did only part of it leaves the box and the notes that wait on the model as they are: they are what he
    // asks again with (checker, 26 December).
    const part=notes[0]===line,typed=part?'المطبخ: وسّعه':'المطبخ: وسّعه، والمجلس';done.$('cwChat').value=typed;
    await done.context.handleJob({id:'J1',kind:'chat_edit',state:'SUCCEEDED',revision_id:'R2',reference_revision_id:'R1',provider_calls:1,choice:null});
    ok(done.$('cwChat').value===typed,'the box: '+done.$('cwChat').value);
    ok(done.statuses.at(-1)[1].startsWith(start),done.statuses.at(-1)[1]);
    assert.deepEqual(done.made,part?[]:['المطبخ: وسّعه'],part?'a note whose request was not carried out still waits':'the notes this edit carried are done once its version is saved');
  }
  // The same on every way a finished edit becomes a version: the one kept apart and used, here or on another device.
  for(const [notes,left] of [[[line],true],[['افتراض آخر'],false]]) for(const way of ['adopted','used']){
    const t=jobSetup();t.$('cwChat').value='المطبخ: وسّعه';t.$('cwGeneratedVersions').replaceChildren=()=>{};t.context.memberStudio.sync=()=>{};
    t.context.refresh=async rid=>{t.context.state={head:rid,revision_id:rid,history:[{},{}],planning_assumptions:notes};};
    t.context.api=async()=>({revision_id:'R2',job:{error_message:'حُفظت.'}});
    if(way==='used')await t.context.useGenerated('J1');
    else await t.context.handleJob({id:'J1',kind:'chat_edit',state:'FAILED',provider_calls:1,error_message:'حُفظت.',choice:{kind:'generated_version',adopted_revision_id:'R2'}});
    assert.deepEqual([t.$('cwChat').value,t.made],left?['المطبخ: وسّعه',[]]:['',['المطبخ: وسّعه']],way+' · '+notes[0]);
  }
  // A size he accepted: the card that offered it said which other rooms were left, and his words for them stay.
  for(const [said,left] of [['مقاس مقترح لـ«المجلس»: 6 × 5 م صافية بين الجدران. '+line+' لم نحفظه بعد.',true],['مقاس مقترح لـ«المجلس»: 6 × 5 م صافية بين الجدران. لم نحفظه بعد.',false]]){
    const t=jobSetup();t.$('cwChat').value='المطبخ: وسّعه';t.context.editMade('J1',said);
    assert.deepEqual([t.$('cwChat').value,t.made],left?['المطبخ: وسّعه',[]]:['',['المطبخ: وسّعه']],said);
  }
});
await check('round 4 (L4-2): which flat\'s kitchen is asked on the page, before any request is spent',async()=>{
  const {ambiguousTarget,answerIn}=await import('../../public/app/core/chat-target.mjs');
  // V1's own rooms (fixtures/launch/r4_apartments_v1.layout): the first floor's two kitchens are both «مطبخ».
  const v1=JSON.parse(fs.readFileSync('tests/remediation/fixtures/launch/r4_apartments_v1.layout','utf8')).model;
  const rooms=v1.levels.flatMap(level=>v1.floors[level.template].rooms.map(r=>({level:level.index,name:r.name,rect:r.rect})));
  const asked='وسّع المطبخ في الدور الأول إلى 4 × 3';
  const old=ambiguousTarget(asked,rooms);
  ok(old&&old.where==='في الدور الأول'&&old.options.length===2,'V1 as saved: asked about '+JSON.stringify(old));
  ok(old.options.map(o=>o.text).join('|')==='وسّع المطبخ (في الجهة الغربية) في الدور الأول إلى 4 × 3|وسّع المطبخ (في الجهة الشرقية) في الدور الأول إلى 4 × 3',
    'the same name twice is told apart by where it stands: '+old.options.map(o=>o.text).join(' | '));
  // A new generation names each flat's rooms (acs_flat_names): the request gets the plan's own name.
  const named=rooms.map(r=>r.level>0&&/^مطبخ$/.test(r.name)?{...r,name:'مطبخ الشقة '+(r.rect[0]<8?1:2)}:r);
  const now=ambiguousTarget(asked,named);
  ok(now.options.map(o=>o.text).join('|')==='وسّع مطبخ الشقة 1 في الدور الأول إلى 4 × 3|وسّع مطبخ الشقة 2 في الدور الأول إلى 4 × 3',now.options.map(o=>o.text).join(' | '));
  for(const sure of ['وسّع مطبخ الشقة 1 في الدور الأول إلى 4 × 3','وسّع الدرج في الدور الأول','وسّع المطبخ في كل الأدوار','وسّع المطبخ الغربي في الدور الأول','وسّع بهو المدخل في الدور الأرضي'])
    ok(ambiguousTarget(sure,named)===null,'nothing to ask: '+sure);
  // The page: asked in the form, nothing sent; the choice writes the name; «أرسله كما كتبته» goes on to the paid confirmation.
  class Node{constructor(tag){this.tag=tag;this.hidden=false;this.children=[];this.dataset={};this.value='';this.textContent='';this.listeners={};}
    append(c){this.children.push(c);}replaceChildren(){this.children=[];}addEventListener(type,f){this.listeners[type]=f;}
    click(){this.listeners.click?.();}focus(){}scrollIntoView(){}requestSubmit(){this.listeners.submit?.({preventDefault(){}});}}
  const nodes=new Map(),$=id=>{if(!nodes.has(id))nodes.set(id,new Node(id));return nodes.get(id);};
  $('cwChatAsk').hidden=true;$('cwEditApprovalNotice').hidden=true;
  const confirms=[],sent=[];let busy=Promise.resolve();
  const packet={projections:v1.levels.map(level=>({level_index:level.index,level_kind:null,primitives:v1.floors[level.template].rooms.map(r=>({label:r.name,rect_xz_m:r.rect}))}))};
  const ctx=vm.createContext({$,packet,state:{head:'R1',revision_id:'R1'},pendingJob:null,ambiguousTarget,answerIn,isRoofProjection:p=>p?.level_kind==='roof',roomLabel:l=>l,
    el:(tag,text,parent)=>{const n=new Node(tag);n.textContent=text;parent?.append(n);return n;},run:f=>{busy=f();},confirmDraft(){},status(){},
    confirmPaid:async text=>{confirms.push(text);return false;},chatConfirmText:()=>'cost',api:async b=>{sent.push(b);},crypto:{randomUUID:()=>'U'},CHAT_CALLS:3});
  vm.runInContext(slice('let chatAskSkip=','function showChoice(')+slice("$('cwChat').addEventListener('input'","$('cwSelection').addEventListener"),ctx);
  $('cwChat').value=asked;$('cwChatForm').requestSubmit();await busy;
  ok(!$('cwChatAsk').hidden&&confirms.length===0&&sent.length===0,'asked on the page; no confirmation, no request');
  ok($('cwChatAskText').textContent.startsWith('«المطبخ» في الدور الأول أكثر من غرفة واحدة')&&$('cwChatAskText').textContent.includes('لم يُستخدم أي طلب'),$('cwChatAskText').textContent);
  const buttons=$('cwChatAskOptions').children;
  ok(buttons.map(b=>b.textContent).join('|')==='مطبخ في الجهة الغربية|مطبخ في الجهة الشرقية|أرسله كما كتبته',buttons.map(b=>b.textContent).join(' | '));
  buttons[0].click();
  ok($('cwChat').value==='وسّع المطبخ (في الجهة الغربية) في الدور الأول إلى 4 × 3'&&$('cwChatAsk').hidden,'the choice is written into the request: '+$('cwChat').value);
  $('cwChatForm').requestSubmit();await busy;
  ok(confirms.length===1&&$('cwChatAsk').hidden,'named: on to the paid confirmation');
  $('cwChat').value=asked;$('cwChat').listeners.input();$('cwChatForm').requestSubmit();await busy;
  ok(confirms.length===1&&!$('cwChatAsk').hidden,'asked again for the bare request');
  $('cwChatAskOptions').children.at(-1).click();await busy;
  ok(confirms.length===2&&$('cwChat').value===asked,'«أرسله كما كتبته» goes on with the request as written');
});

await check('round 4 (L4-1): a draft with interior voids gets «حوّل الفراغات إلى مخازن», free, once',async()=>{
  const loop=slice("let fixCount=0,infoCount=0,offered=false","if(!findings.length)el('li'");
  const offer=loop.indexOf("issue.code==='PLAN_INTERIOR_VOID'&&issue.severity!=='advisory'&&!storesOffered");
  ok(offer>0&&loop.indexOf('storesOffered=true',offer)>0&&loop.indexOf('closeVoidsVersion()',offer)>0,'the first blocking void note offers it, once');
  ok(/export const CLOSE_VOIDS_LABEL='حوّل الفراغات إلى مخازن';/.test(source),'its words');
  // V1's void notes carry a room_ref and no decision of the owner's: no empty button beside «اطلب إصلاحها بالكتابة».
  const decision=/\/\/ Review 2026-12-01 \(#7\)[^\n]*\n(?:\s*\/\/[^\n]*\n)*\s*if\((.+)\)\{\n/.exec(loop)?.[1];
  ok(decision,'the owner\'s room decision is offered on a condition');
  const offers=new Function('ROOM_ACCEPT','issue','return !!('+decision+')');
  const ROOM_ACCEPT={ROOM_NO_EXTERIOR_WINDOW:'أقبل غرفة بلا نافذة',ROOM_TOO_NARROW:'أقبل غرفة ضيقة'};
  ok(!offers(ROOM_ACCEPT,{code:'PLAN_INTERIOR_VOID',severity:'blocking',room_ref:['residential_2','residential_2_apartment_1_corridor_1']}),'no decision button on a void note');
  ok(offers(ROOM_ACCEPT,{code:'ROOM_NO_EXTERIOR_WINDOW',accept_room:'أقبل غرفة بلا نافذة',room_ref:['residential_2','b']}),'a windowless room still gets its decision');
  const confirms=[],sent=[],refreshed=[],statuses=[];
  const ctx=vm.createContext({pendingJob:null,headRevisionSelected:()=>true,state:{head:'R1'},CLOSE_VOIDS_LABEL:'حوّل الفراغات إلى مخازن',
    confirmPaid:async(text,go)=>{confirms.push([text,go]);return confirms.length>1;},
    api:async body=>{sent.push(body);return {head:'R2',edit_notes:['أُضيف «مخزن المطبخ - شقة 1» 1.5 × 3.2 م في الدور الأول مكان فراغ داخلي لم تغطّه أي غرفة، وبابه من «مطبخ»؛ لم يتغير مقاس أي غرفة.']};},
    refresh:async(head,keep)=>refreshed.push([head,keep]),status:(text,bad)=>statuses.push([text,!!bad]),findingMessage:t=>t});
  vm.runInContext(slice('async function closeVoidsVersion(','async function acceptRoomFinding(')+';globalThis.go=closeVoidsVersion;',ctx);
  await ctx.go();
  ok(sent.length===0&&statuses.at(-1)[0]==='لم تُنشأ نسخة.','asked first; nothing saved when the owner holds back');
  ok(confirms[0][0].includes('لا يتغير مقاس أي غرفة ذكرته')&&confirms[0][0].includes('بلا تكلفة')&&confirms[0][1]==='حوّل الفراغات إلى مخازن',confirms[0][0]);
  // Live 2026-12-07: a light well the kitchens' windows open onto is named, never stored.
  ok(confirms[0][0].includes('الفراغ الذي تطل عليه نافذة أو يفتح عليه باب يُسمّى «منورًا» مفتوحًا للسماء ولا يُسد'),confirms[0][0]);
  await ctx.go();
  ok(JSON.stringify(sent)===JSON.stringify([{action:'close_voids',expected_head:'R1'}]),JSON.stringify(sent));
  ok(JSON.stringify(refreshed)===JSON.stringify([['R2',true]]),'the new version is opened and reviewed again');
  ok(statuses.at(-1)[0].includes('«مخزن المطبخ - شقة 1»')&&statuses.at(-1)[0].includes('لم يُستدعَ مزود ذكاء اصطناعي')&&!statuses.at(-1)[1],statuses.at(-1)[0]);
});

await check('owner 2026-12-08: a draft short of its en-suite gets «اجعل للغرفة حمامًا خاصًّا», free, once',async()=>{
  const loop=slice("let fixCount=0,infoCount=0,offered=false","if(!findings.length)el('li'");
  const offer=loop.indexOf("issue.code==='REQUIREMENT_MISMATCH'&&requirement?.metric==='ensuite_bedroom_count'&&issue.severity!=='advisory'&&!ensuiteOffered");
  ok(offer>0&&loop.indexOf('ensuiteOffered=true',offer)>0&&loop.indexOf('ensuiteVersion()',offer)>0,'the blocking en-suite note offers it, once');
  ok(/export const OWN_BATH_LABEL='اجعل للغرفة حمامًا خاصًّا';/.test(source),'its words');
  ok(/const SAVE_ACTIONS=new Set\([^)]*'ensuite_version'/.test(source),'a saving action: the page waits for the new version');
  const confirms=[],sent=[],refreshed=[],statuses=[];
  const note='صار «حمام الغرفة الرئيسية» خاصًّا بـ«غرفة النوم الرئيسية» في الدور الأول: امتدّ الحمام فوق آخر 3 م من «ممر الدور العلوي أ» حتى جدار الغرفة فصار مقاسه الصافي 2.8 × 4.3 م، وبابه الآن من الغرفة لا من الممر، وانتقل باب الغرفة إلى ما بقي من الممر. لم يتغير مقاس غرفة أخرى.';
  const ctx=vm.createContext({pendingJob:null,headRevisionSelected:()=>true,state:{head:'R3'},OWN_BATH_LABEL:'اجعل للغرفة حمامًا خاصًّا',
    confirmPaid:async(text,go)=>{confirms.push([text,go]);return confirms.length>1;},
    api:async body=>{sent.push(body);return {head:'R4',edit_notes:[note]};},
    refresh:async(head,keep)=>refreshed.push([head,keep]),status:(text,bad)=>statuses.push([text,!!bad]),findingMessage:t=>t});
  vm.runInContext(slice('async function ensuiteVersion(','function syncAssumptions(')+';globalThis.go=ensuiteVersion;',ctx);
  await ctx.go();
  ok(sent.length===0&&statuses.at(-1)[0]==='لم تُنشأ نسخة.','asked first; nothing saved when the owner holds back');
  ok(confirms[0][0].includes('يمتد الحمام فوق نهاية الممر حتى جدار الغرفة ويُفتح بابه من الغرفة')&&confirms[0][0].includes('لا يتغير مقاس غرفة ذكرته ولا غرفة مقفلة')&&confirms[0][0].includes('بلا تكلفة')&&confirms[0][1]==='اجعل للغرفة حمامًا خاصًّا',confirms[0][0]);
  await ctx.go();
  ok(JSON.stringify(sent)===JSON.stringify([{action:'ensuite_version',expected_head:'R3'}]),JSON.stringify(sent));
  ok(JSON.stringify(refreshed)===JSON.stringify([['R4',true]]),'the new version is opened and reviewed again');
  ok(statuses.at(-1)[0].includes(note)&&statuses.at(-1)[0].includes('لم يُستدعَ مزود ذكاء اصطناعي')&&!statuses.at(-1)[1],statuses.at(-1)[0]);
});

await check('FE-1: a stair door onto the flights gets «انقل باب الدرج إلى البسطة», free, on every such note',async()=>{
  const loop=slice("let fixCount=0,infoCount=0,offered=false","if(!findings.length)el('li'");
  const at=loop.indexOf("if(issue.code==='STAIR_DOOR_ON_FLIGHT'&&issue.severity!=='advisory'){");
  ok(at>0&&loop.indexOf('stairDoorVersion()',at)>0&&loop.indexOf("dataset.stairDoor='true'",at)>0,'the blocking door note offers it');
  ok(!/stairDoorOffered/.test(loop),'on every blocking door note, not only the first');
  ok(/export const STAIR_DOOR_LABEL='انقل باب الدرج إلى البسطة';/.test(source),'its words');
  ok(/const SAVE_ACTIONS=new Set\([^)]*'stair_door_version'/.test(source),'a saving action: the page waits for the new version');
  const confirms=[],sent=[],refreshed=[],statuses=[];
  const note='انتقل باب «الدرج» في الدور الأرضي 0.35 م على جداره نفسه، ومعه باب «مدخل العمارة» المقابل، ليفتح على بسطة الدور لا على درجات القلبة. لم يتغير مقاس أي غرفة.';
  const ctx=vm.createContext({pendingJob:null,headRevisionSelected:()=>true,state:{head:'R5'},STAIR_DOOR_LABEL:'انقل باب الدرج إلى البسطة',
    confirmPaid:async(text,go)=>{confirms.push([text,go]);return confirms.length>1;},
    api:async body=>{sent.push(body);return {head:'R6',edit_notes:[note]};},
    refresh:async(head,keep)=>refreshed.push([head,keep]),status:(text,bad)=>statuses.push([text,!!bad]),findingMessage:t=>t});
  vm.runInContext(slice('async function stairDoorVersion(','// Owner 2026-12-08: a bedroom facing')+';globalThis.go=stairDoorVersion;',ctx);
  await ctx.go();
  ok(sent.length===0&&statuses.at(-1)[0]==='لم تُنشأ نسخة.','asked first; nothing saved when the owner holds back');
  ok(confirms[0][0].includes('ينتقل فيها باب الدرج الذي يفتح على درجات القلبة على جداره نفسه إلى بسطة الدور')&&confirms[0][0].includes('لا يتغير مقاس أي غرفة ولا غرفة مقفلة')&&confirms[0][0].includes('بلا تكلفة')&&confirms[0][1]==='انقل باب الدرج إلى البسطة',confirms[0][0]);
  await ctx.go();
  ok(JSON.stringify(sent)===JSON.stringify([{action:'stair_door_version',expected_head:'R5'}]),JSON.stringify(sent));
  ok(JSON.stringify(refreshed)===JSON.stringify([['R6',true]]),'the new version is opened and reviewed again');
  ok(statuses.at(-1)[0].includes(note)&&statuses.at(-1)[0].includes('لم يُستدعَ مزود ذكاء اصطناعي')&&!statuses.at(-1)[1],statuses.at(-1)[0]);
});

// 26 Dec 2026: «هل الدور الأول على شارع؟» and «أي الدورين على مستوى الشارع؟» stop the approval, and only he
// knows. The note's own `answer` draws the button: the page adds no word to it.
await check('a question of the review gets a button for each answer of the note itself, free, and the written edit asks for the change only',async()=>{
  const answer={question:'upper_street',level_index:1,label:'نعم، الدور الأول على شارع',change:'في الدور الأول: ارسم خلف باب «المدخل العلوي» في الجدار الشمالي شرفة بحاجز، أو احذف هذا الباب.'};
  const no={question:'no_upper_street',level_index:1,label:'لا، احذف هذا الباب',removes:'حذف باب «المدخل العلوي» في الجدار الشمالي من الدور الأول'};
  const findings=[{code:'PLOT_UPPER_EXTERIOR_DOOR',room_ref:['upper','land'],message:'باب على الفراغ. هل الدور الأول على شارع؟',answer:{...answer,no}},
    {code:'ANY_OTHER_QUESTION',message:'أي الدورين على مستوى الشارع؟',answer:{...answer,question:'street_storey',label:'الدور الأول هو الذي على مستوى الشارع'}},
    {code:'STAIR_WIDTH',message:'الدرج أضيق من حده.'},
    {code:'PLOT_UPPER_EXTERIOR_DOOR',message:'باب على الفراغ. احذف هذا الباب. وإن أردته مدخلًا من شارع فاطلب في تعديل مكتوب: «أضف بهو مدخل».',change:'باب «الصالة» في الجدار الشمالي على الفراغ. احذف هذا الباب.'}];
  const node=(tag,text)=>({tag,textContent:text||'',dataset:{},children:[],value:'',on:{},addEventListener(e,f){this.on[e]=f;},focus(){},scrollIntoView(){},replaceChildren(){this.children=[];}});
  const nodes=new Map(),$=id=>{if(!nodes.has(id))nodes.set(id,node(id));return nodes.get(id);};
  const el=(tag,text,parent)=>{const n=node(tag,text);parent?.children.push(n);return n;};
  const answered=[];
  const ctx=vm.createContext({data:{review_findings:findings},packet:{projections:[]},$,el,issueNames:{},engineerIds:()=>false,roomName:()=>'',placedTitles:rows=>rows.map(r=>r.title),
    findingPlace:()=>'',faultTitle:()=>null,requirementPlace:()=>'',findingMessage:t=>t,autoRoofFinding:()=>false,scrollMotion:()=>'auto',run:f=>f(),streetAnswerVersion:a=>answered.push(a)});
  vm.runInContext(slice('const findings=data.review_findings||packet.review.issues;',"if(!findings.length)el('li'"),ctx);
  const buttons=$('cwIssues').children.map(li=>li.children.find(n=>n.tag==='details').children.filter(n=>n.tag==='button'));
  const general='اطلب إصلاحها بالكتابة';
  ok(JSON.stringify(buttons.map(row=>row.map(b=>b.textContent)))===JSON.stringify([[answer.label,no.label,general],['الدور الأول هو الذي على مستوى الشارع',general],[general],[general]]),
    'the answers of each question under it, whatever its code: '+JSON.stringify(buttons.map(row=>row.map(b=>b.textContent))));
  ok(buttons[0][0].dataset.streetAnswer==='upper_street'&&buttons[0][0].type==='button','marked with its question');
  buttons[0][0].on.click();buttons[0][1].on.click();
  ok(answered.length===2&&answered[0].question==='upper_street'&&answered[0].level_index===1&&answered[1]===no,'each answers that question');
  buttons[0][2].on.click();
  ok($('cwChat').value==='عالج الملاحظة التالية مع الحفاظ على المتطلبات المؤكدة والأقفال وعدم حذف الغرف: '+answer.change,$('cwChat').value);
  ok(!$('cwChat').value.includes('؟'),'the question itself is never sent as the request');
  // What he had written stays before it, and a second press writes nothing more.
  const request=$('cwChat').value;$('cwChat').value='وسّع المجلس مترًا.';buttons[0][2].on.click();buttons[0][2].on.click();
  ok($('cwChat').value==='وسّع المجلس مترًا.\n'+request,'after his own words, once: '+$('cwChat').value);
  buttons[2][0].on.click();ok($('cwChat').value.endsWith('الدرج أضيق من حده.'),'another note is sent as before');
  buttons[3][0].on.click();ok($('cwChat').value.endsWith(': '+findings[3].change),'the way to an entrance there is his to take, not sent for him: '+$('cwChat').value);
  ok(/const SAVE_ACTIONS=new Set\([^)]*'street_answer'/.test(source),'a saving action: the page waits for the new version');

  const confirms=[],sent=[],refreshed=[],statuses=[];let job=null,head=true;
  const note='سجّلنا جوابك في اسم الدور: أصبح «الدور الأول» يُسمّى «الدور الأول (على الشارع العلوي)»، وعددنا بابه الخارجي مدخلًا من الشارع.';
  const page=vm.createContext({get pendingJob(){return job;},headRevisionSelected:()=>head,state:{head:'R7'},
    confirmPaid:async(text,go,title)=>{confirms.push([text,go,title]);return confirms.length>1;},
    api:async body=>{sent.push(body);return {head:'R8',edit_notes:[note]};},
    refresh:async(id,keep)=>refreshed.push([id,keep]),status:(text,bad)=>statuses.push([text,!!bad]),findingMessage:t=>t});
  vm.runInContext(slice('async function streetAnswerVersion(','// FE-1 (2026-12-08): a stair door')+';globalThis.go=streetAnswerVersion;',page);
  for(const [busy,latest] of [['J1',true],[null,false]]){
    job=busy;head=latest;await assert.rejects(()=>page.go(answer),/على آخر نسخة، بعد انتهاء المهمة الحالية/);
  }
  job=null;head=true;ok(confirms.length===0&&sent.length===0,'refused on an old version or while a job runs, before anything is asked');
  await page.go(answer);
  ok(sent.length===0&&statuses.at(-1)[0]==='لم يُحفظ جوابك، ولم يتغيّر شيء.','asked first; nothing saved when he holds back');
  ok(confirms[0][0].includes('«'+answer.label+'»')&&confirms[0][0].includes('لا يتغير فراغ ولا باب ولا مقاس')&&confirms[0][0].includes('لا يُستدعى الذكاء الاصطناعي، فهو بلا تكلفة')&&!/[A-Za-z]/.test(confirms[0].join(' ')),confirms[0][0]);
  await page.go(answer);
  ok(JSON.stringify(sent)===JSON.stringify([{action:'street_answer',expected_head:'R7',question:'upper_street',level_index:1}]),JSON.stringify(sent));
  ok(JSON.stringify(refreshed)===JSON.stringify([['R8',true]]),'the new version is opened and reviewed again');
  ok(statuses.at(-1)[0].includes(note)&&statuses.at(-1)[0].includes('لم يُستدعَ مزود ذكاء اصطناعي')&&!statuses.at(-1)[1],statuses.at(-1)[0]);
  // The other answer: what goes is named before he presses, and the names of the storeys are not spoken of.
  await page.go(no);
  const asked=confirms.at(-1)[0];
  ok(asked.includes('«'+no.label+'»')&&asked.includes('بعد '+no.removes+'، فلا يتغير فراغ ولا مقاس.')&&!asked.includes('أسماء الأدوار')&&asked.includes('فهو بلا تكلفة'),asked);
  ok(sent.at(-1).question==='no_upper_street'&&sent.at(-1).level_index===1,JSON.stringify(sent.at(-1)));
});

// 26 Dec 2026, the checker: he wrote the very words the note gives him, and the page still asked him to send them to
// the AI, for up to three requests and five minutes; and the end of the job never said that it was free.
await check('the words of an answer the review carries are kept as its button keeps them, not sent to the AI',async()=>{
  const {answerIn}=await import('../../public/app/core/chat-target.mjs');
  const answer={question:'street_storey',level_index:1,label:'الدور الأول هو الذي على مستوى الشارع',words:'الدور الأرضي تحت مستوى الشارع، والمدخل من الدور الأول',short:[],change:'في الدور الأرضي: أضف باب المدخل.'};
  const other={question:'upper_street',level_index:2,label:'نعم، الدور الثاني على شارع',words:'نعم، الدور الثاني على شارع',
    short:['نعم','نعم على شارع','نعم على الشارع','الدور الثاني على شارع','الدور الثاني على الشارع'],change:'احذف الباب.',
    no:{question:'no_upper_street',level_index:2,label:'لا، احذف هذا الباب',words:'لا، احذف هذا الباب',short:['لا']}};
  const findings=[{code:'STAIR_WIDTH',message:'الدرج أضيق من حده.'},{code:'A',answer:other},{code:'B',answer}];
  for(const said of [answer.words,'  «'+answer.words+'».\n',answer.words.replace('،',''),answer.label])ok(answerIn(said,findings)===answer,said);
  ok(answerIn('نعم الدور الثاني على شارع',findings)===other,'the words of the other button');
  // The short words that the note carries as an answer too: «نعم» was shown the paid confirmation, and then kept free.
  for(const said of [...other.short,' نعم. ','نعم!','نَعَم','الدور الثانى على شارع'])ok(answerIn(said,findings)===other,said);
  ok(answerIn('الدور الارضي تحت مستوي الشارع والمدخل من الدور الاول',findings)===answer,'one spelling, as the server reads it');
  for(const said of ['لا',' لا. ','لا، احذف هذا الباب','لا احذف هذا الباب'])ok(answerIn(said,findings)===other.no,said);
  for(const said of ['نعم؟','لا؟','لا، ليس على شارع','احذف هذا الباب','نعم، ووسّع الصالة','نعم الدور الأول على شارع'])ok(answerIn(said,findings)===null,'no answer: '+said);
  ok(answerIn('لا',[{code:'A',answer:{...other,no:undefined}}])===null,'where the plan needs the door, «لا» is an edit');
  ok(answerIn('نعم',[{code:'B',answer}])===null&&answerIn('نعم',[{code:'B',answer:{...answer,short:undefined}}])===null,'«نعم» does not say which storey');
  for(const said of [answer.words+'، ووسّع الصالة',answer.words+'؟','وسّع الصالة','','؟',null])ok(answerIn(said,findings)===null,'an edit, or a question: '+said);
  for(const none of [undefined,null,[],[{code:'A'}],[{code:'A',answer:{question:'q',label:'',words:undefined}}]])ok(answerIn('',none)===null&&answerIn(answer.words,none)===null,'nothing is asked');
  ok(answerIn('دور ثاني؟ على الشارع العلوي',[{answer:{words:'دور ثاني؟ على الشارع العلوي',label:'نعم'}}])!==null,'the note\'s own words, whatever the storey is named');

  const nodes=new Map(),$=id=>{if(!nodes.has(id))nodes.set(id,{hidden:true,value:'',on:{},addEventListener(e,f){this.on[e]=f;}});return nodes.get(id);};
  const confirms=[],kept=[],sent=[];let busy=null,yes=false;
  const ctx=vm.createContext({$,state:{head:'R1',revision_id:'R1',review_findings:findings},pendingJob:null,answerIn,ambiguousTarget:()=>null,chatRooms:()=>[],chatAskSkip:false,hideChatAsk(){},
    run:f=>{busy=f();},confirmDraft(){},status(){},confirmPaid:async text=>{confirms.push(text);return false;},chatConfirmText:()=>'cost',api:async b=>{sent.push(b);},streetAnswerVersion:async a=>{kept.push(a);return yes;}});
  vm.runInContext(slice("$('cwChatForm').addEventListener('submit'","$('cwSelection').addEventListener"),ctx);
  const send=async text=>{$('cwChat').value=text;$('cwChatForm').on.submit({preventDefault(){}});await busy;};
  await send(answer.words);
  ok(kept.length===1&&kept[0]===answer&&confirms.length===0&&sent.length===0,'the button\'s own free confirmation, no request');
  ok($('cwChat').value===answer.words,'he held back: his words stay');
  await send('نعم');
  ok(kept.length===2&&kept.pop()===other&&confirms.length===0&&sent.length===0&&$('cwChat').value==='نعم','«نعم»: the free confirmation of the question it answers');
  yes=true;await send(answer.words);
  ok(kept.length===2&&$('cwChat').value==='','kept: nothing is left to send');
  await send(answer.words+'، ووسّع الصالة');
  ok(kept.length===2&&confirms.length===1&&confirms[0]==='cost','anything more is an edit, with its cost');
  const answers=slice('async function streetAnswerVersion(','// FE-1 (2026-12-08): a stair door');
  ok(!/cwChat|engineerNotes|editMade|sentEdits/.test(answers),'the button leaves what is in the box, and the notes that wait on the model, as they are');
  ok(/return false;\}/.test(answers)&&/return true;\s*\}\s*$/.test(answers),'it says whether the answer was kept');

  // «نعم» alone still goes through the written edit: its end says what was kept, and that it was free. The version's own
  // last note decides it, never the count alone: an edit counted as 0 is no answer, nor is a paid edit after an answer.
  const older='سجّلنا جوابك في اسم الدور: أصبح «الدور الأرضي» يُسمّى «الدور الأرضي (تحت مستوى الشارع)».',line='سجّلنا جوابك في اسم الدور: أصبح «الدور الثاني» يُسمّى «الدور الثاني (على الشارع العلوي)».';
  const ended=async(kind,calls,notes,more={})=>{
    const t=jobSetup();Object.assign(t.context,more);
    t.context.refresh=async rid=>{t.context.state={head:rid,revision_id:rid,history:[{},{}],planning_assumptions:notes};};
    // «نعم», with a note still waiting on the model: only what he sent is told to the notes, so it waits on; and
    // his next request is not sent with «نعم» before it.
    vm.runInContext("sentEdits.set('J1',{text:'نعم',asked:'نعم'})",t.context);t.$('cwChat').value='نعم';
    await t.context.handleJob({id:'J1',kind,state:'SUCCEEDED',revision_id:'R2',reference_revision_id:'R1',provider_calls:calls,choice:null});
    ok(JSON.stringify(t.made)===JSON.stringify(['نعم'])&&t.$('cwChat').value==='','what he sent, and it is in the version: '+t.made);
    return t.statuses.at(-1)[1];
  };
  const free=await ended('chat_edit',0,['افتراض آخر',older,line]);
  ok(free==='حُفظت نسخة جديدة: '+line+' لم يُستخدم أي طلب للذكاء الاصطناعي. راجعها قبل الاعتماد.',free);
  const meanwhile=await ended('chat_edit',0,[line],{CHANGED_AFTER,OTHER_WORDS,runWords:{end:()=>'changed'}});
  ok(meanwhile===free+CHANGED_AFTER,'and that what he changed in step 1 meanwhile is not in it: '+meanwhile);
  for(const [kind,calls,notes] of [['chat_edit',0,['افتراض آخر']],['chat_edit',0,undefined],['chat_edit',1,[line]],['quick',0,[line]]]){
    const text=await ended(kind,calls,notes);
    ok(text.startsWith('تم حفظ المخطط سحابيًا')&&!text.includes('جوابك'),text);
  }
});

await check('round 5: the facts heading names the building file once, and the stall count is not «فحص السلامة» again',async()=>{
  const w=words();
  // The ثبات-1 report (2026-12-06), as the designer wrote it and as main showed it.
  const report=['## حقائق التصميم (من ملف المبنى النهائي building.json)','',
    'نُفّذت فحوص ACS على ملف المبنى النهائي building.json، ونتيجتها كاملة في checks.json.',
    '4. **المواقف المطلوبة 9** = 1.5 موقف لكل شقة × 6 شقق (§4-2-4 (6)، acs_life_safety.apartment_parking).',
    '| الفحص | النتيجة |','|---|---|',
    '| acs_life_safety.check (عدد المخارج، اتساع غرفة الدرج لارتفاع الدور) | لا ملاحظات مانعة |',
    '| acs_life_safety.apartment_parking | المطلوب 9 مواقف، والمرسوم في القبو 9 |',
    '- acs_life_safety · apartment_parking: 9 مواقف.','- acs_life_safety · check: لا ملاحظات مانعة.',
    'أرفقنا program.json وbuilding.json وchecks.json.'].join('\n');
  const shown=w.ownerReport(report).split('\n');
  ok(shown[0]==='## حقائق التصميم (من ملف المبنى النهائي)',shown[0]);
  ok(shown[2]==='نُفّذت فحوص ACS على ملف المبنى النهائي، ونتيجتها كاملة في ملف الفحوص.',shown[2]);
  ok(!shown.join('\n').includes('ملف المبنى النهائي ملف المبنى'),'never «ملف المبنى النهائي ملف المبنى»');
  ok(shown[3].includes('(§4-2-4 (6)، حساب المواقف المطلوبة)'),shown[3]);
  ok(shown[6].startsWith('| فحص السلامة')&&shown[7].startsWith('| حساب المواقف المطلوبة |'),shown[6]+' / '+shown[7]);
  ok(shown[8]==='- حساب المواقف المطلوبة: 9 مواقف.'&&shown[9]==='- فحص السلامة: لا ملاحظات مانعة.',shown[8]+' / '+shown[9]);
  ok(shown[10]==='أرفقنا برنامج الطلب وملف المبنى وملف الفحوص.',shown[10]);
  ok(w.ownerText('المطلوب حسب acs_life_safety.apartment_parking(6) تسعة مواقف').includes('حسب حساب المواقف المطلوبة تسعة'),'in a sentence too');
  ok(/'acs_life_safety\.apartment_parking':'حساب المواقف المطلوبة'/.test(source),'the page names it as the server does');
});

await check('live 2026-12-07: the report names the ministry in Arabic, not «MOMAH»',async()=>{
  const w=words();
  // The بدون-قبو-1 report (2026-12-07), as the designer wrote it.
  const line='- المطلوب **9 مواقف** (1.5 موقف لكل شقة × 6 شقق، MOMAH 2024 §4-2-4 (6))، ويتسع الارتداد الأمامي لـ **6 مواقف** فقط؛ **النقص 3 مواقف**.';
  const shown=w.ownerReport(line);
  ok(shown.includes('6 شقق، وزارة البلديات والإسكان 2024 §4-2-4 (6))')&&!/MOMAH/i.test(shown),shown);
  ok(!/MoMAH|momah/.test(w.ownerReport('حسب اشتراطات MoMAH للمباني السكنية')),'any spelling');
  ok(words({engineer:true}).ownerReport(line)===line,'the engineer view keeps the report as written');
});

// 26 Dec 2026: every refused edit was told to try other sizes, whatever stopped it.
await check('the sentence for a plan that cannot be drawn is the server’s own, and tells no one to try other sizes',async()=>{
  const said=vm.runInNewContext('('+slice('{\n  INVALID_GEOMETRY:','\nfunction ownerMessage(').replace(/;\s*$/,'')+')').INVALID_GEOMETRY;
  ok(!said.includes('أبعادًا أخرى')&&fs.readFileSync('acs_plan_http.py','utf8').includes('"INVALID_GEOMETRY": "'+said+'"'),said);
});

if(failed.length){console.log('CHAT EDIT LAUNCH UI: '+failed.length+' failed: '+failed.join(' | '));process.exit(1);}
console.log('CHAT EDIT LAUNCH UI: '+passed+' passed; the edit asks first with its cost, failures and no-changes said as edits with their way on, «مقاس مقترح» taken free, the latest version reopened, no codes or English, the walk tip per device, the album from the street; round 4: a fresh failure said once in its card, the way on after an unclear reply or a failed geometry check, which flat asked before any request');
