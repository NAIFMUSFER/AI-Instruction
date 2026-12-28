'use strict';
// The box of differences in the approval card (ui/approval-differences.mjs): what a machine read in his
// words and the plan does not show is read and ticked once, and never stops him. The real page, routes
// and store (lib_member_browser.cjs); the server's ``differences`` are laid over its state answers, as
// acs_workspace_service writes them. ACS_MEMBER_CASES=a,b runs those; ACS_MEMBER_OUTPUT keeps the pictures.
const assert=require('node:assert/strict');
const {cases,delay}=require('./lib_member_browser.cjs');
const PHONE={width:360,height:740,phone:true},DESK={width:1280,height:900};

// A line and the review's own note behind it, as one row here.
const D=(id,group,said,understood,drawn,more={})=>({id,group,said,understood,drawn,code:'REQUIREMENT_MISMATCH',requirement_id:'r-'+id,room_ref:null,tick:null,why:null,judged:null,edit:false,
 accept_design_value:false,room_size:null,change:null,message:'نص الخادم الخام عن '+understood,...more});
const BEDS=D('beds','own','خمس غرف نوم','5 غرف نوم','4',{tick:'أقبل 4 بدل 5',why:'قرأها الذكاء الاصطناعي كما قرأناها، فالأرجح أنها طلبك.',judged:'right',accept_design_value:true});
const POOL=D('pool','own','المسبح ما نبيه','لا مسبح','فيه مسبح',{code:'RULED_OUT_PRESENT',tick:'وجود المسبح يناسبني',change:'احذف المسبح من الحوش.'});
const SALON=D('salon','sizes','المجلس 6 × 5','المجلس 6 × 5 م صافية','5.6 × 5 م',{room_size:'short',accept_design_value:true});
const KITCHEN=D('kitchen','sizes','والمطبخ 5 × 4','المطبخ 5 × 4 م صافية','4.5 × 4 م',{room_size:'proposed',accept_design_value:true});
const FENCE=D('fence','common',null,'سور حول الأرض','لا سور',{code:'STATED_PART_MISSING'});
const HALL=D('hall','common','صالة كبيرة تفتح على الحديقة','باب من الصالة إلى الحديقة','لا باب بينهما',{code:'STATED_PART_MISSING',judged:'misread',why:'قرأ الذكاء الاصطناعي وصفك كاملًا، ويرى أن المقصود غير ذلك: أن تطل الصالة على الحديقة بنافذة.'});
const ALL=[BEDS,POOL,SALON,KITCHEN,FENCE,HALL];
const keyOf=(row,revision)=>row.id+'-'+revision;

// rows(answer): the lines of the latest draft. box holds what a test changes while the page is open.
const server=box=>({
 change:(action,answer,sent)=>{
  if(action!=='state'||!answer.revision_id)return null;
  const approved=answer.history?.find(v=>v.revision_id===answer.revision_id)?.state==='APPROVED',latest=answer.revision_id===answer.head;
  const rows=box.rows(answer)||[],notes=rows.map(({id,said,understood,drawn,group,tick,why,judged,edit,...r})=>({...r,severity:'error',asked:true}));
  const out={...answer,review_findings:[...(answer.review_findings||[]).filter(f=>f.severity==='advisory').slice(0,box.advice??0),...(box.held||[]),...notes],
   differences:latest&&!approved?rows.map(({message,id,...r})=>({key:keyOf({id},answer.revision_id),...r})):[]};
  if(approved&&box.accepted)out.accepted_differences=box.accepted.map(r=>({key:keyOf(r,'v'),said:r.said,understood:r.understood,drawn:r.drawn}));
  out.authority={...answer.authority,...(latest&&!approved?{can_approve_concept:!box.held?.length}:{}),...(box.uploaded?{source_transcription:true}:{})};
  return box.old?{...answer}:out;
 },
 // These lines are laid over the answer, so their keys are unknown to the server, which passes over them
 // (theServersOwnLines has the real ones).
 before:async(action,sent)=>{
  if(action==='approve'&&box.refuse)return box.refuse(sent);
  return box.before?box.before(action,sent):null;
 }});
const open=async(K,box,size=DESK,studio=false)=>{
 const context=await K.device({...size,studio,...(box.brief?{}:server(box))}),page=await context.newPage();
 await K.signIn(page);await K.project(page,'فروق');
 const project=await page.evaluate(()=>window.ACS.projectId);
 const seeded=await fetch(K.backend+'/test-seed-plain',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({project,...(box.brief?{brief:box.brief}:{})})});assert.ok(seeded.ok);
 await page.reload();await K.says(page,'مشروعك جاهز');await K.idle(page);
 if(!studio)await page.locator('[data-step="3"]').click();
 return {context,page};
};
const read=page=>page.evaluate(()=>{
 const box=document.querySelector('#cwDifferences'),shown=n=>!!n&&n.checkVisibility();
 return {shown:shown(box),title:box.querySelector('#cwDifferencesTitle')?.textContent||'',text:box.innerText,
  lines:[...box.querySelectorAll('.cw-diff-line')].map(li=>li.querySelector('.cw-diff-said').textContent.replaceAll('\u00a0',' ')),
  ticks:[...box.querySelectorAll('.cw-diff-tick')].map(t=>t.textContent),ticked:[...box.querySelectorAll('.cw-diff-tick input')].map(i=>i.checked),
  note:document.querySelector('#cwApprovalNote').textContent,left:shown(document.querySelector('#cwDifferencesLeft'))?document.querySelector('#cwDifferencesLeft').textContent:'',
  approve:!document.querySelector('#cwApprove').disabled,summary:document.querySelector('#cwIssuesSummary').textContent,
  notes:[...document.querySelectorAll('#cwIssues>li')].map(li=>li.textContent),wide:document.documentElement.scrollWidth-innerWidth};
});
const tick=(page,text)=>page.locator('.cw-diff-tick',{hasText:text}).click();
const ASK='بقي قبل الاعتماد أن تقرأ الفروق وتضع علامة أمامها. وما لا يناسبك منها اطلب إصلاحه بالكتابة.';

// In the studio the card stands in the panel's «الاعتماد»; on a phone the panel is a sheet.
async function approvalSection(K,page,size){
 await K.studio(page);
 if(size.phone&&!await page.evaluate(()=>document.getElementById('left').classList.contains('open')))await page.locator('#panelToggle').click();
 await page.waitForFunction(()=>getComputedStyle(document.getElementById('left')).visibility==='visible');await delay(500);
 if(!await page.evaluate(()=>document.getElementById('mpSec-approve').open))await page.locator('#mpSec-approve > summary').click();
 await page.waitForFunction(()=>document.getElementById('mpSec-approve').open);
 assert.equal(await page.evaluate(()=>!!document.querySelector('#cwDifferences').closest('#acsPanelMember')),true,'the box came with its card');
}
// Own words, sizes and common lines together; then exactly the ticked keys are sent.
async function readsAndApproves(K,size,name,studio=false){
 const box={rows:()=>ALL,accepted:ALL},{context,page}=await open(K,box,size,studio);
 if(studio)await approvalSection(K,page,size);
 await page.locator('#cwDifferences').scrollIntoViewIfNeeded();
 let now=await read(page);
 assert.equal(now.title,'6 فروق بين وصفك والتصميم');
 assert.deepEqual(now.lines,['كتبتَ: «خمس غرف نوم». فهمنا: 5 غرف نوم. في التصميم: 4.','كتبتَ: «المسبح ما نبيه». فهمنا: لا مسبح. في التصميم: فيه مسبح.',
  'كتبتَ: «المجلس 6 × 5». فهمنا: المجلس 6 × 5 م صافية. في التصميم: 5.6 × 5 م.','كتبتَ: «والمطبخ 5 × 4». فهمنا: المطبخ 5 × 4 م صافية. في التصميم: 4.5 × 4 م.',
  'فهمنا من وصفك أنك تريد: سور حول الأرض. في التصميم: لا سور.','كتبتَ: «صالة كبيرة تفتح على الحديقة». فهمنا: باب من الصالة إلى الحديقة. في التصميم: لا باب بينهما.']);
 assert.deepEqual(now.ticks,['أقبل 4 بدل 5','وجود المسبح يناسبني','هذه المقاسات تناسبني.','قرأت ما سبق، والتصميم كما هو يناسبني.']);
 assert.ok(!now.text.includes('نص الخادم الخام'),'the raw message of a finding is not in the box');
 assert.ok(now.text.includes('قرأها الذكاء الاصطناعي كما قرأناها، فالأرجح أنها طلبك.'),'what the AI thinks of a line stands under it');
 assert.equal(now.summary,'لا ملاحظات تحتاج إصلاحًا. وفي «اعتماد المخطط» 6 فروق عن وصفك تنتظر نظرتك.');
 assert.deepEqual(now.notes,[],'the lines are not said twice');
 assert.ok(now.wide<=0,'nothing runs off the side: '+now.wide);
 assert.equal(now.note,ASK);assert.equal(now.left,'بقيت 4 علامات أمام الفروق أعلاه.');
 await K.shot(page,name+'-1-box');
 // Every press of the box can be hit with a finger, and none is covered.
 const small=await page.evaluate(()=>[...document.querySelectorAll('#cwDifferences button,#cwDifferences label')].map(b=>{const r=b.getBoundingClientRect();return [b.textContent,Math.round(r.height)];}).filter(([,h])=>h<44));
 assert.deepEqual(small,[]);
 await page.locator('#cwApproveConfirm').check();assert.equal((await read(page)).approve,false,'his general tick alone does not open the button');
 await tick(page,'أقبل 4 بدل 5');await tick(page,'وجود المسبح يناسبني');await tick(page,'هذه المقاسات تناسبني.');
 now=await read(page);assert.equal(now.approve,false);assert.equal(now.note,ASK);assert.equal(now.left,'بقيت علامة واحدة أمام الفروق أعلاه.');
 await page.locator('#cwApprove').scrollIntoViewIfNeeded();await K.shot(page,name+'-2-one-left');
 // A redraw of the same version keeps his ticks.
 await page.evaluate(()=>{const b=document.querySelector('#cwEngineerIds');b.checked=!b.checked;b.dispatchEvent(new Event('change',{bubbles:true}));});await delay(400);
 assert.deepEqual((await read(page)).ticked,[true,true,true,false],'drawn again, his ticks stay');
 await page.locator('#cwApproveConfirm').check();
 await tick(page,'قرأت ما سبق');now=await read(page);
 assert.equal(now.approve,true);assert.equal(now.left,'');assert.ok(!now.note.includes('بقي قبل الاعتماد'),now.note);
 await page.locator('#cwApprove').scrollIntoViewIfNeeded();await K.shot(page,name+'-3-ready');
 const head=await page.evaluate(()=>document.querySelector('#cwRevision').value);
 await page.locator('#cwApprove').click();await K.says(page,'اعتُمد المخطط');await K.idle(page);
 const sent=context.sent.filter(b=>b.action==='approve');
 assert.equal(sent.length,1);assert.deepEqual([...sent[0].acknowledge_unmet].sort(),ALL.map(r=>keyOf(r,head)).sort(),'exactly the keys of the lines he ticked');
 // The approved version keeps one quiet folded line with what he accepted.
 if(!studio)await page.locator('[data-step="3"]').click();else await approvalSection(K,page,size);
 await page.locator('#cwDifferences').scrollIntoViewIfNeeded();
 now=await read(page);assert.equal(now.title,'اعتمدتَ هذه النسخة وفيها 6 فروق عن وصفك');assert.deepEqual(now.ticks,[]);assert.equal(now.lines.length,6);
 assert.ok(now.summary.startsWith('لا ملاحظات تحتاج إصلاحًا.'),'what he accepted is no note to repair: '+now.summary);
 assert.equal(await page.locator('#cwDifferences details').evaluate(d=>d.open),false);
 await K.shot(page,name+'-4-approved');await page.locator('#cwDifferences summary').click();
 assert.equal(await page.locator('#cwDifferences .cw-diff-line').first().isVisible(),true);await K.shot(page,name+'-5-approved-open');
 assert.deepEqual(context.errors,[]);
}
// One line, whatever its kind, is one tick. An edit is said as his edit, with no quotation marks.
async function oneLineOneTick(K){
 const box={rows:()=>[BEDS]},{context,page}=await open(K,box,PHONE);
 for(const [row,title,line,ticks] of [[BEDS,'فرق واحد بين وصفك والتصميم','كتبتَ: «خمس غرف نوم». فهمنا: 5 غرف نوم. في التصميم: 4.','أقبل 4 بدل 5'],
   [SALON,'فرق واحد بين وصفك والتصميم','كتبتَ: «المجلس 6 × 5». فهمنا: المجلس 6 × 5 م صافية. في التصميم: 5.6 × 5 م.','هذا المقاس يناسبني.'],
   [{...FENCE,edit:true,said:'وأضف سورًا'},'فرق واحد بين وصفك والتصميم','طلبتَ في تعديلك: سور حول الأرض. في التصميم: لا سور.','قرأت ما سبق، والتصميم كما هو يناسبني.']]){
  box.rows=()=>[row];await page.locator('#cwRefresh').click().catch(()=>{});await page.reload();await K.says(page,'مشروعك جاهز');await K.idle(page);await page.locator('[data-step="3"]').click();
  const now=await read(page);assert.equal(now.title,title);assert.deepEqual([now.lines,now.ticks],[[line],[ticks]]);assert.equal(now.left,'بقيت علامة واحدة أمام الفروق أعلاه.');
  await page.locator('#cwDifferences').scrollIntoViewIfNeeded();await K.shot(page,'one-'+row.id);
 }
 assert.deepEqual(context.errors,[]);
}
// Another version starts with no tick; an older one is read only and asks nothing.
async function ticksBelongToTheirVersion(K){
 const box={rows:a=>a.history.length>1&&a.revision_id===a.head?[BEDS,FENCE]:[BEDS]},{context,page}=await open(K,box);
 await tick(page,'أقبل 4 بدل 5');assert.deepEqual((await read(page)).ticked,[true]);
 await page.evaluate(()=>{const m=document.querySelector('#cwMore');if(m)m.open=true;});
 await page.locator('#cwRoof').click();await page.waitForFunction(()=>document.querySelector('#cwRevision').options.length===2,null,{timeout:60000});await K.idle(page);
 let now=await read(page);assert.equal(now.title,'فرقان بين وصفك والتصميم');assert.deepEqual(now.ticked,[false,false],'a new version starts with no tick');
 const older=await page.evaluate(()=>[...document.querySelector('#cwRevision').options].map(o=>o.value).find(v=>v!==document.querySelector('#cwRevision').value));
 await page.evaluate(v=>{const s=document.querySelector('#cwRevision');s.value=v;s.dispatchEvent(new Event('change',{bubbles:true}));},older);
 await page.waitForFunction(()=>document.querySelector('#cwApprovalNote').textContent.includes('نسخة سابقة للقراءة فقط'));await K.idle(page);
 now=await read(page);assert.equal(now.shown,false,'an older version asks nothing');assert.equal(now.left,'');assert.equal(now.approve,false);
 assert.ok(now.notes.some(t=>t.startsWith('فرق عن وصفك')),'and still says what differs: '+JSON.stringify(now.notes));
 assert.ok(!now.summary.includes('«اعتماد المخطط»'),'it sends him to no box: '+now.summary);
 await page.locator('#cwIssues').scrollIntoViewIfNeeded();await K.shot(page,'older-version');
 assert.deepEqual(context.errors,[]);
}
// The server knows a line this page did not show: the page reads the plan again and shows it.
async function aRefusalBringsTheLine(K){
 const box={rows:()=>[BEDS],refuse:()=>{box.rows=()=>[BEDS,FENCE];return {status:409,body:{ok:false,error:{code:'UNMET_ACKNOWLEDGEMENT_REQUIRED',message:'لم يُعتمد المخطط بعد: فيه فروق عن وصفك لم تضع علامة أمامها. حدّث الصفحة، ثم اقرأها في «اعتماد المخطط» وضع علامة أمامها.'}}};}};
 const {context,page}=await open(K,box,PHONE);
 await tick(page,'أقبل 4 بدل 5');await page.locator('#cwApproveConfirm').check();await page.locator('#cwApprove').click();
 await K.says(page,'لم يُعتمد المخطط بعد');await K.idle(page);await delay(700);
 assert.ok(!(await K.status(page)).includes('حدّث الصفحة'),'the page did it itself');
 const now=await read(page);assert.equal(now.title,'فرقان بين وصفك والتصميم');assert.deepEqual(now.ticked,[true,false],'what he read stays read');assert.equal(now.approve,false);
 const top=await page.locator('#cwDifferencesTitle').evaluate(n=>n.getBoundingClientRect().top);assert.ok(top>=0&&top<600,'the box is on the screen: '+top);
 await K.shot(page,'refused');
 box.refuse=null;await page.locator('#cwApproveConfirm').check();await tick(page,'قرأت ما سبق');await page.locator('#cwApprove').click();await K.says(page,'اعتُمد المخطط');
 assert.deepEqual(context.errors,[]);
}
// A plan he uploaded is his, not a design.
async function anUploadedPlan(K){
 const box={rows:()=>[{...BEDS,tick:null},FENCE],uploaded:true},{context,page}=await open(K,box,PHONE);
 const now=await read(page);assert.equal(now.title,'فرقان بين وصفك ومخططك');
 assert.deepEqual(now.lines,['كتبتَ: «خمس غرف نوم». فهمنا: 5 غرف نوم. في مخططك: 4.','فهمنا من وصفك أنك تريد: سور حول الأرض. في مخططك: لا سور.']);
 assert.deepEqual(now.ticks,['مخططي كما هو يناسبني.','قرأت ما سبق، ومخططي كما هو يناسبني.']);
 assert.ok(now.text.includes('وقارنّاه بمخططك')&&!now.text.includes('التصميم:'),now.text);assert.equal(now.note,ASK);
 await page.locator('#cwDifferences').scrollIntoViewIfNeeded();await K.shot(page,'uploaded');
 assert.deepEqual(context.errors,[]);
}
// A server from before this release sends no ``differences``: the card is as it was.
async function anOlderServer(K){
 const box={rows:()=>ALL,old:true},{context,page}=await open(K,box);
 const now=await read(page);assert.equal(now.shown,false);assert.equal(now.left,'');assert.ok(now.note.startsWith('الفحوصات التخطيطية جاهزة'),now.note);
 await page.locator('#cwApproveConfirm').check();await page.locator('#cwApprove').click();await K.says(page,'اعتُمد المخطط');
 assert.equal(Object.hasOwn(context.sent.find(b=>b.action==='approve'),'acknowledge_unmet'),false,'and nothing new is sent to it');
 assert.deepEqual(context.errors,[]);
}
// Beside a line stand the presses of today, with the commands of today.
async function pressesBesideALine(K){
 const kept=[],box={rows:()=>ALL,before:(action,sent)=>{if(!['clear_sizes_version','accept_design_value'].includes(action))return null;kept.push(sent);return {status:200,body:{head:sent.expected_head,edit_notes:[]}};}};
 const {context,page}=await open(K,box,PHONE),line=id=>page.locator('.cw-diff-line[data-key^="'+id+'-"]'),labels=id=>line(id).locator('button').allTextContents();
 const CHANGE='غيّر طلبي إلى ما في التصميم',WRITE='اطلب إصلاحها بالكتابة',SIZES='أنشئ نسخة بالمقاسات الصافية المطلوبة';
 assert.deepEqual([await labels('beds'),await labels('pool'),await labels('salon'),await labels('fence')],[[WRITE,CHANGE],[WRITE],[WRITE,CHANGE],[WRITE]]);
 // One press sets every room's size, so it stands once for both lines, over their tick.
 const sizes=page.locator('.cw-diff-group[data-group="sizes"]');assert.equal(await sizes.getByText(SIZES).count(),1);
 for(const b of await page.locator('#cwDifferences .cw-diff-actions button').all())assert.equal(await b.isVisible(),true,'seen without opening anything');
 await sizes.getByText(SIZES).click();await page.locator('#cwConfirmGenerate').click();await K.says(page,'حُفظت نسخة بالمقاسات الصافية المطلوبة');await K.idle(page);
 await line('beds').getByText(CHANGE).click();
 const asked=await page.locator('#cwPaidConfirm').innerText();assert.ok(asked.includes('فهمنا: 5 غرف نوم. في التصميم: 4.')&&asked.includes('بلا تكلفة')&&!asked.includes('نص الخادم الخام'),asked);
 await K.shot(page,'change-my-request');await page.locator('#cwConfirmGenerate').click();await K.says(page,'تغيّر طلبك إلى ما في التصميم');await K.idle(page);
 const head=await page.evaluate(()=>document.querySelector('#cwRevision').value);
 assert.deepEqual(kept,[{action:'clear_sizes_version',expected_head:head,confirmed:true},{action:'accept_design_value',expected_head:head,requirement_id:'r-beds',confirmed:true}]);
 box.rows=()=>[SALON,POOL];await page.reload();await K.says(page,'مشروعك جاهز');await K.idle(page);await page.locator('[data-step="3"]').click();
 assert.deepEqual(await labels('salon'),[SIZES,WRITE,CHANGE],'one size: beside its line, first');
 await line('pool').getByText(WRITE).click();
 assert.ok((await page.locator('#cwChat').inputValue()).endsWith(': احذف المسبح من الحوش.'),await page.locator('#cwChat').inputValue());
 await delay(700);assert.equal(await page.locator('#cwChat').evaluate(n=>{const r=n.getBoundingClientRect();return r.top>=0&&r.bottom<=innerHeight&&document.activeElement===n;}),true,'the box he writes in is on the screen');
 await K.shot(page,'asked-in-writing');
 assert.deepEqual(context.errors,[]);
}
// Something else stops the approval: the lines are said, and his ticks are asked for only once it can go on.
async function besideAStop(K){
 const stop={code:'STAIR_WIDTH',requirement_id:null,room_ref:null,severity:'error',message:'الدرج أضيق من حده.'};
 const box={rows:()=>[BEDS,FENCE],held:[stop]},{context,page}=await open(K,box,PHONE);
 const now=await read(page);assert.equal(now.lines.length,2);assert.deepEqual(now.ticks,[]);assert.equal(now.left,'');assert.ok(!now.note.includes('بقي قبل الاعتماد'),now.note);
 assert.equal(now.notes.length,1);assert.ok(now.summary.startsWith('ملاحظة واحدة تحتاج إصلاحًا. وفي «اعتماد المخطط» فرقان عن وصفك ينتظران نظرتك.'),now.summary);
 await page.locator('#cwApproveTitle').scrollIntoViewIfNeeded();await K.shot(page,'beside-a-stop');
 assert.deepEqual(context.errors,[]);
}
// Nothing laid over the answers: the server reads the words, measures the plan, gives the line and its
// key, takes the approval with it, and keeps what he accepted.
async function theServersOwnLines(K){
 const {context,page}=await open(K,{brief:'عمارة سكنية فيها 9 غرف نوم'},PHONE);
 let now=await read(page);assert.ok(now.shown,JSON.stringify(now));
 assert.equal(now.lines.length,1,now.lines.join(' | '));assert.ok(now.lines[0].includes('9 غرف نوم'),now.lines[0]);
 assert.equal(now.approve,false);assert.equal(now.note,ASK);assert.ok(now.wide<=0);await K.shot(page,'server-1-asked');
 const line=now.lines[0];
 await page.locator('.cw-diff-tick').first().click();await page.locator('#cwApproveConfirm').check();
 now=await read(page);assert.equal(now.approve,true,now.note);
 await page.locator('#cwApprove').click();await K.says(page,'اعتُمد المخطط');await K.idle(page);
 await page.locator('[data-step="3"]').click();
 now=await read(page);assert.equal(now.title,'اعتمدتَ هذه النسخة وفيها فرق واحد عن وصفك');assert.deepEqual(now.lines,[line]);
 await page.locator('#cwDifferences').scrollIntoViewIfNeeded();await K.shot(page,'server-2-approved');
 assert.deepEqual(context.errors,[]);
}
// A full design that ends with differences says where they are, never that they stop him; and the lines he
// typed in the boxes go apart from the text, with the free list and with the design.
async function aDesignEndsWithDifferences(K){
 const box={rows:()=>[BEDS,FENCE,HALL]};
 const context=await K.device({...DESK,studio:false,...server(box)}),page=await context.newPage();
 await K.signIn(page);await K.project(page,'فيلا بفروق');
 await page.locator('#cwBrief').fill('فيلا على أرض 25 × 30 م، من دورين، فيها مجلس وصالة ومطبخ و4 غرف نوم.');
 await page.locator('#cwQuickToggle').click();
 await page.evaluate(()=>{const n=document.querySelector('#cwPlotParkingCount');n.value='4';for(const e of ['input','change'])n.dispatchEvent(new Event(e,{bubbles:true}));});
 const asked=await K.askDesign(page);assert.ok(!/لن يُعتمد|تمنع الاعتماد/.test(asked),asked);await K.shot(page,'before-a-design');
 await page.locator('#cwConfirmGenerate').click();await K.running(page);
 for(const action of ['design_rows','design']){const sent=context.sent.findLast(b=>b.action===action);
  assert.deepEqual(sent.typed_lines,['4 مواقف سيارات.'],action);assert.ok(sent.brief.split('\n').includes(sent.typed_lines[0]),'a whole line of the brief: '+sent.brief);}
 await K.op('finish');await K.says(page,'حُفظ المخطط نسخةً جديدة');await K.idle(page);
 const says=await K.status(page);
 assert.ok(says.startsWith('حُفظ المخطط نسخةً جديدة. فيه 3 فروق عن وصفك كما قرأناه: اقرأها في «اعتماد المخطط»، ثم اعتمده كما هو أو اطلب إصلاحها.'),says);assert.ok(!says.includes('تمنع'),says);
 await K.shot(page,'design-saved');
 assert.deepEqual(context.errors,[]);
}

cases('APPROVAL DIFFERENCES',Number(process.env.ACS_MEMBER_PORT||8871),[
 ['desktop','own lines, sizes and common ones: the button waits for his ticks and sends exactly their keys, then the approved version says it quietly',K=>readsAndApproves(K,DESK,'desktop')],
 ['phone','the same at 360 px',K=>readsAndApproves(K,PHONE,'phone')],
 ['studio-phone','the same in the studio\'s panel at 360 px',K=>readsAndApproves(K,PHONE,'studio-phone',true)],
 ['one','one line is one tick; a line of an edit has no quotation marks',oneLineOneTick],
 ['version','another version starts with no tick, and an older one asks nothing',ticksBelongToTheirVersion],
 ['refused','a refusal brings the missing line and shows it',aRefusalBringsTheLine],
 ['uploaded','an uploaded plan is his plan, not a design',anUploadedPlan],
 ['old-server','a server that sends no differences finds the card as it was',anOlderServer],
 ['presses','the presses beside a line send today\'s commands',pressesBesideALine],
 ['stop','beside a real stop the lines are said and no tick is asked for',besideAStop],
 ['server','the server\'s own reading of his words: asked, ticked, approved and kept',theServersOwnLines],
 ['design','a design that ends with differences says where to read them, and his typed lines travel apart',aDesignEndsWithDifferences],
]);
