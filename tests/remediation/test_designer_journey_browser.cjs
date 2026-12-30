'use strict';
// The paid AI-designer journey in the shipped UI (audit TC-01): the designer-first
// step 1, the start and its confirmation, the run followed through its phases and
// across a reload, the designer's files listed and one downloaded, the design
// imported as a version, approved, and its 3D opened on the designer's own model.
// The workspace routes, store and review are real. The Managed Agents API is the
// offline stand-in of connected_workspace_browser_server.py --designer: no request
// reaches a provider, no key is read and nothing is paid. Its sessions move only
// when this test says so (POST /test-designer). The refusals (a run stopped at its
// budget, one design a day per account, the day's cap, the provider's credit) are
// checked once, at phone width, and so is a design too large to save, reopened on
// a browser that kept nothing (live QA 2026-11-29): its failure, reason, brief and
// files come back from the server's state.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {spawn}=require('node:child_process');
const PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
// What the page says when an uploaded plan has no type chosen yet (FB-01 re-review).
const UPLOAD_TYPE=JSON.parse(fs.readFileSync(path.join(ROOT,'acs_programs.json'),'utf8')).trial_closed.upload_type_ar;
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(ROOT,'netlify.toml'),'utf8'))[1];
// Sign-in works only on the official site's origin (any other is a preview copy).
const ORIGIN=/OFFICIAL_ORIGIN\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(PUB,'app','boot','api-base.js'),'utf8'))[1];
const MIME={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json'};
// ACS_DESIGNER_UI_PORT picks the loopback port (two runs side by side need two).
const PORT=Number(process.env.ACS_DESIGNER_UI_PORT||8895),BACKEND='http://127.0.0.1:'+PORT;
// ACS_DESIGNER_UI_SHOTS, a folder for phone screenshots of the banner, the design files and the report.
const SHOTS=process.env.ACS_DESIGNER_UI_SHOTS||'';
const delay=ms=>new Promise(r=>setTimeout(r,ms));
// CI 2026-12-09 (PR #386, twice): the job reached its 55-minute limit inside «a design
// whose files disagree» with nothing said after the case before it, so a step waited on
// something with no time limit of its own (an evaluate on a page that stopped answering).
// Each case now has a limit, and the step it reached goes into the failure diagnostics.
const CASE_LIMIT_MS=Number(process.env.ACS_DESIGNER_UI_CASE_MS||240000);
let step='';const mark=at=>{step=at;};
function inTime(label,work){
 let timer;mark(label);
 return Promise.race([work(),new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error(label+' did not finish within '+CASE_LIMIT_MS/1000+' s; last step reached: '+step)),CASE_LIMIT_MS);})])
  .finally(()=>clearTimeout(timer));
}
const BRIEF='فيلا سكنية من دورين وملحق علوي على أرض ٢٠×٣٠ م، مجلس رجال قرب المدخل، أربع غرف نوم ومصعد.';
// Final audit FV-4: before a design starts the description is kept in this browser only.
const SAVED_AS_IS=' لم يبدأ التصميم ولم يُحتسب عليك شيء، ووصفك محفوظ في هذا المتصفح فقط، ولا يُحفظ في حسابك قبل أن يبدأ التصميم.';
// FB-02: a start the money ledger refused names the member's place in line; the page
// waits in it, asking again every 30 s, until the member stops (the spend-wait module under the UI folder).
const IN_LINE=n=>'أنت رقم '+n+' في الانتظار: بلغ إنفاق اليوم على الذكاء الاصطناعي حدّه، فلم يبدأ طلبك ولم يُرسل شيء. نعيد المحاولة تلقائيًا كل 30 ثانية ما دامت هذه الصفحة مفتوحة، ويبدأ طلبك حين يحين دورك ويتسع الحد.';
const STOPPED_WAITING='أوقفت الانتظار، فلم يبدأ طلبك ولم يُرسل شيء إلى الذكاء الاصطناعي. يبقى مكانك محفوظًا إن أعدت المحاولة خلال دقيقتين.';

// The stand-in's sessions, and the moves this test makes them take.
async function designer(op,extra={}){
 const response=await fetch(BACKEND+'/test-designer',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({op,...extra})});
 assert.ok(response.ok,'designer stand-in refused '+op+': '+response.status);
 return response.json();
}
async function sessions(){return (await (await fetch(BACKEND+'/test-designer')).json()).sessions;}
// Audit DB-02: downloads from the provider's sessions, by file id, and the
// design-files bucket stand-in (its objects, and the reads it served).
async function providerReads(){return (await (await fetch(BACKEND+'/test-designer')).json()).content_reads;}
async function designObjects(){return (await fetch(BACKEND+'/test-design-objects')).json();}
async function storedDesign(folder,timeout=20000){
 const until=Date.now()+timeout;
 for(;;){
  const found=await designObjects();
  if(found.objects.some(o=>o.key===folder+'manifest.json'))return found;
  assert.ok(Date.now()<until,'the saved design was not copied to storage: '+JSON.stringify(found.objects.map(o=>o.key)));
  await delay(200);
 }
}
// Read the actual authorized workspace state, independently of visible button labels.
async function workspaceState(page){return page.evaluate(async()=>{const session=await window.ACS_AUTH.freshSession();return window.ACS_AUTH.acsFetchJSON('/v1/projects/'+window.ACS.projectId+'/workspace',{action:'state'},session.access_token);});}
const isWorkspace=(request,action)=>request.url().endsWith('/workspace')&&request.method()==='POST'&&request.postDataJSON()?.action===action;
const phaseIs=(page,phase)=>page.waitForFunction(p=>document.querySelector('#cwJobProgress')?.dataset.phase===p,phase,{timeout:30000});
const statusHas=(page,text,timeout=30000)=>page.waitForFunction(t=>document.querySelector('#cwStatus')?.textContent.includes(t),text,{timeout});
const fits=page=>page.evaluate(()=>document.querySelector('#designWorkspace').scrollWidth<=innerWidth);
// QA 2026-11-29: an error goes to a banner in the viewport (#cwToast), not only to
// the status line at the top. It covers neither the control pressed nor, scrolled
// to the end, the page's last controls.
async function bannerShows(page,text,pressed){
 await page.waitForFunction(t=>{const box=document.querySelector('#cwToast');return box&&!box.hidden&&box.textContent.includes(t);},text,{timeout:30000});
 if(pressed)await page.waitForFunction(id=>{const b=document.querySelector('#cwToast').getBoundingClientRect(),d=document.querySelector(id).getBoundingClientRect();return d.bottom<=b.top||d.top>=b.bottom||!d.height;},pressed);
 const seen=await page.evaluate(()=>{const box=document.querySelector('#cwToast'),r=box.getBoundingClientRect();
  return {role:box.getAttribute('role'),top:r.top,bottom:r.bottom,left:r.left,right:r.right,close:!!box.querySelector('#cwToastClose')};});
 const view=page.viewportSize();
 assert.equal(seen.role,'alert');assert.ok(seen.close,'the banner has a close control');
 assert.ok(seen.top>=0&&seen.bottom<=view.height&&seen.left>=0&&seen.right<=view.width,'the banner is in the viewport: '+JSON.stringify(seen));
 const last=await page.evaluate(()=>{const root=document.querySelector('#designWorkspace');root.scrollTo(0,root.scrollHeight);
  const box=document.querySelector('#cwToast').getBoundingClientRect();
  const controls=[...root.querySelectorAll('button,a[href],input,select,textarea')].filter(n=>!n.closest('#cwToast')&&n.getBoundingClientRect().height>0);
  const end=controls.at(-1).getBoundingClientRect();return {end:end.bottom,top:box.top};});
 assert.ok(last.end<=last.top,'scrolled to the end, the last control sits above the banner: '+JSON.stringify(last));
 return seen;
}

async function signIn(page){
 await page.goto(ORIGIN+'/?signin=1');
 await page.locator('#acsAuthEmailToggle').click();await page.locator('#lgEmail').fill('fixture@example.test');await page.locator('#lgPassword').fill('fixture-password');await page.locator('#lgGo').click();
 await statusHas(page,'مشروعك جاهز');
}
async function newProject(page,name){
 await page.locator('#cwNewProject').click();
 await page.locator('#cwProjectName').fill(name);
 await Promise.all([page.waitForEvent('framenavigated',frame=>frame===page.mainFrame()),page.locator('#cwNewProjectForm button[type=submit]').click()]);
 await statusHas(page,'مشروعك جاهز');
 assert.equal(await page.locator('#cwProject option:checked').textContent(),name);
}
// Audit SLC-03: the first download of a design's files in a tab asks the member to
// say they are a concept for study; «ليس الآن» downloads nothing.
async function sayConcept(page,cancelFirst=false){
 await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
 assert.equal(await page.locator('#cwPaidConfirmTitle').textContent(),'ملفات تصميم مبدئي');
 assert.ok((await page.locator('#cwPaidConfirmText').textContent()).includes('وليست مخططات تنفيذ ولا ترخيص'),'the dialog says what the files are');
 assert.equal(await page.locator('#cwConfirmGenerate').textContent(),'أفهم، نزّل الملف');
 await page.locator(cancelFirst?'#cwCancelGenerate':'#cwConfirmGenerate').click();
}
// The start confirmed in its dialog; resolves to the server's answer.
async function confirmDesign(page){
 const answer=page.waitForResponse(response=>isWorkspace(response.request(),'design'));
 await page.locator('#cwDesignFull').click();
 await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
 await page.locator('#cwConfirmGenerate').click();
 return answer;
}
// A match with his whole description that was not proved, or was made before the last change (acs_designer_workspace.approval_verdict).
const UNPROVED=['brief_review','brief_changed'];
function assertConceptApproval(view,stage){
 const blockers=(view.review_findings||[]).slice(0,16).map(issue=>({code:issue.code,requirement_id:issue.requirement_id}));
 assert.ok(!UNPROVED.includes(view.authority?.grader?.why),stage+' must satisfy the brief: '+view.authority?.grader?.reasons);
 assert.equal(view.authority?.can_approve_concept,true,stage+' must satisfy the actual canonical review: '+JSON.stringify(blockers));
}

// Owner 2026-11-30: «موجود بس أمثلة لعمائر — أضف مستودعات ووش ممكن للموقع يسوي».
// «ابدأ بمثال وعدّله» shows the range the designer takes, six at a time with
// «المزيد من الأمثلة»; an example the quick generator does not make (offices, a
// showroom…) says it is the designer's, and «التالي» takes it there. Nothing is sent.
async function examples(page,width){
 await newProject(page,'أمثلة '+width);
 await page.locator('#cwDesigner').waitFor({state:'visible'});
 const before=(await sessions()).length;
 const chip=id=>page.locator('[data-brief-starter="'+id+'"]'),more=page.locator('#cwMoreStarters'),note=page.locator('#cwStarterRoute');
 const shown=()=>page.locator('#cwBriefStarters .cw-starter-buttons button').evaluateAll(b=>b.filter(n=>n.getBoundingClientRect().height>0).map(n=>n.textContent));
 const layout=()=>page.evaluate(()=>{
  const group=document.querySelector('#cwBriefStarters').getBoundingClientRect();
  const chips=[...document.querySelectorAll('#cwBriefStarters .cw-starter-buttons button')].map(b=>b.getBoundingClientRect()).filter(r=>r.height>0);
  return {page:document.querySelector('#designWorkspace').scrollWidth<=innerWidth&&document.documentElement.scrollWidth<=innerWidth,
   inside:chips.every(r=>r.left>=group.left-1&&r.right<=group.right+1),tappable:chips.every(r=>r.height>=44),
   rows:new Set(chips.map(r=>Math.round(r.top))).size,height:Math.round(group.height)};});
 assert.deepEqual(await shown(),['عمارة بشقتين في كل دور','فيلا بمسبح وحديقة','مستودع أغذية بأرصفة تحميل','مبنى مكاتب','معرض مع مستودع خلفي','فيلا عائلية','المزيد من الأمثلة (6)','اكتب وصفك بنفسك']);
 assert.equal(await more.getAttribute('aria-expanded'),'false');
 const folded=await layout();
 assert.deepEqual([folded.page,folded.inside,folded.tappable],[true,true,true],'the examples fit '+width+' px with 44 px targets: '+JSON.stringify(folded));
 if(width===393){
  assert.equal(folded.rows,4,'six examples, «المزيد» and «اكتب وصفك بنفسك» in four rows: '+JSON.stringify(folded));
  assert.ok(folded.height<=300,'and a bounded height: '+JSON.stringify(folded));
  // CI's fonts are wider than this machine's (live CI 2026-11-30: seven rows). With a
  // much wider face forced on the chips, still four rows, inside the screen, bounded.
  const face=on=>page.evaluate(on=>{for(const b of document.querySelectorAll('#cwBriefStarters .cw-starter-buttons button'))
   for(const [k,v] of [['font-family','"DejaVu Sans Mono","Courier New",monospace'],['letter-spacing','0.12em'],['font-size','16px']])on?b.style.setProperty(k,v,'important'):b.style.removeProperty(k);},on);
  await face(true);
  const wide=await layout();
  if(SHOTS){fs.mkdirSync(SHOTS,{recursive:true});await page.locator('#cwBriefStarters').screenshot({path:path.join(SHOTS,'examples-393-wide-font.png')});}
  await face(false);
  assert.deepEqual([wide.page,wide.inside,wide.tappable,wide.rows],[true,true,true,4],'a wider font keeps four rows: '+JSON.stringify(wide));
  assert.ok(wide.height>folded.height&&wide.height<=360,'its height grows within a bound: '+JSON.stringify({folded,wide}));
 }
 if(width===393&&SHOTS){fs.mkdirSync(SHOTS,{recursive:true});await page.locator('#cwBriefStarters').screenshot({path:path.join(SHOTS,'examples-393.png')});}
 await more.click();
 assert.equal(await more.getAttribute('aria-expanded'),'true');assert.equal(await more.textContent(),'أمثلة أقل');
 assert.equal((await shown()).length,14,'twelve examples (no clinic in the trial, FB-01), «أمثلة أقل» and «اكتب وصفك بنفسك»');
 assert.equal(await chip('courtyard').evaluate(n=>n===document.activeElement),true,'the first example opened takes the focus');
 const open=await layout();
 assert.deepEqual([open.page,open.inside,open.tappable],[true,true,true],'all examples fit '+width+' px: '+JSON.stringify(open));
 if(width===393&&SHOTS)await page.locator('#cwBriefStarters').screenshot({path:path.join(SHOTS,'examples-393-more.png')});
 // A warehouse fills the description, the land and the floors, and sets the quick generator's type.
 await chip('foodstore').click();
 assert.ok((await page.locator('#cwBrief').inputValue()).startsWith('مستودع مواد غذائية 50 × 36 م بارتفاع صافي 9 م،'));
 assert.deepEqual(await Promise.all(['cwType','cwWidth','cwDepth','cwLevels'].map(id=>page.locator('#'+id).inputValue())),['warehouse','73','80','2']);
 assert.equal(await note.isVisible(),false);
 // A showroom chosen with the quick generator open: it folds, and the note says where it goes.
 await page.locator('#cwQuickToggle').click();
 assert.equal(await page.locator('#designWorkspace').evaluate(n=>n.classList.contains('cw-quick-open')),true);
 await chip('showroom').click();await page.locator('#cwReplaceBrief').click();
 assert.ok((await page.locator('#cwBrief').inputValue()).startsWith('أبغى معرضًا للأثاث'));
 assert.deepEqual(await Promise.all(['cwWidth','cwDepth','cwLevels'].map(id=>page.locator('#'+id).inputValue())),['20','40','2']);
 assert.equal(await page.locator('#designWorkspace').evaluate(n=>n.classList.contains('cw-quick-open')),false,'the quick generator folds away');
 assert.equal(await note.textContent(),'«معرض مع مستودع خلفي» يصمّمه «صمّم بالذكاء الاصطناعي» أدناه؛ التوليد السريع للسكني والمستودعات فقط. عدّل الوصف كما تريد، ثم اضغط «صمّم المشروع بالكامل».');
 assert.equal(await note.isVisible(),true);
 if(width===393&&SHOTS)await page.locator('#cwBriefStarters').screenshot({path:path.join(SHOTS,'examples-393-route.png')});
 // «التالي» on the quick generator takes it to «صمّم المشروع بالكامل», as a project too large for it.
 await page.locator('#cwQuickToggle').click();await page.locator('#cwConfirmed').check();
 await page.locator('#cwBriefForm button[type=submit]').click();
 await statusHas(page,'«معرض مع مستودع خلفي» يصمّمه «صمّم بالذكاء الاصطناعي»؛ التوليد السريع للسكني والمستودعات فقط.');
 assert.equal(await page.locator('#cwDesignFull').evaluate(n=>n===document.activeElement),true,'«صمّم المشروع بالكامل» takes the focus');
 assert.equal(await page.locator('[data-step-panel="2"]').isVisible(),false,'no alternatives are offered for it');
 assert.equal(await page.locator('#designWorkspace').evaluate(n=>n.classList.contains('cw-quick-open')),false);
 // The draft keeps where it goes; «اكتب وصفك بنفسك» ends it.
 await page.reload();await page.locator('#cwDesigner').waitFor({state:'visible'});
 await page.waitForFunction(()=>!document.querySelector('#cwStarterRoute').hidden);
 assert.ok((await page.locator('#cwBrief').inputValue()).startsWith('أبغى معرضًا للأثاث'));
 await chip('custom').click();
 assert.equal(await note.isVisible(),false);
 assert.equal((await sessions()).length,before,'choosing examples opens no design');
 // Audit G-02: «ما نوع مبناك؟» above the brief says the way each type takes and the
 // designer's trial before the owner writes; words that do not settle the type are asked
 // about («هل تقصد … أم …؟»), never read as a house, and nothing is sent until answered.
 const types=page.locator('#cwTypeChips'),typeChip=id=>page.locator('#cwTypeChips [data-type="'+id+'"]'),ask=page.locator('#cwTypeAsk'),route=page.locator('#cwTypeRoute');
 assert.equal(await types.locator('legend').textContent(),'ما نوع مبناك؟');
 assert.deepEqual(await page.locator('#cwTypeChips > .cw-starter-buttons button').evaluateAll(b=>b.filter(n=>n.getBoundingClientRect().height>0).map(n=>n.textContent)),
  ['عمارة سكنية','فيلا','مستودع','مسجد','قاعة مناسبات','استراحة','أنواع أخرى (8)']);
 assert.equal(await page.evaluate(()=>document.querySelector('#cwTypeChips').getBoundingClientRect().bottom<=document.querySelector('#cwBrief').getBoundingClientRect().top),true,'the types are above the description');
 const trialAbove=await types.locator('.cw-designer-time').textContent();
 assert.ok(trialAbove.startsWith('مجاني في الفترة التجريبية')&&trialAbove.endsWith('يستغرق عادةً من 20 إلى 37 دقيقة ويستمر إن غادرت الصفحة: إن بقي التبويب مفتوحًا صار عنوانه «✓ اكتملت المهمة» عند الانتهاء، وإلا تجد التصميم في مشروعك عند عودتك.'),'the trial is said before the owner writes: '+trialAbove);
 assert.equal(await typeChip('mosque').getAttribute('title'),'«مسجد» يصمّمه «صمّم بالذكاء الاصطناعي» أدناه؛ التوليد السريع للسكني والمستودعات فقط.');
 await page.locator('#cwBrief').fill('مبنى متعدد الاستخدامات: محلات تجارية ومكاتب وشقق');
 await page.locator('#cwDesignFull').click();
 await statusHas(page,'هل تقصد «متعدد الاستخدامات» أم «عمارة سكنية»؟');
 assert.equal(await page.locator('#cwTypeAskText').textContent(),'هل تقصد «متعدد الاستخدامات» أم «عمارة سكنية»؟');
 assert.deepEqual(await ask.locator('button').allTextContents(),['متعدد الاستخدامات','عمارة سكنية']);
 assert.equal(await ask.locator('button').first().evaluate(n=>n===document.activeElement),true,'the first answer takes the focus');
 assert.equal(await page.locator('#cwPaidConfirm').isVisible(),false,'nothing is confirmed before the type is known');
 assert.equal((await sessions()).length,before,'nothing is sent');
 if(width===393&&SHOTS)await types.screenshot({path:path.join(SHOTS,'type-ask-393.png')});
 await ask.locator('[data-answer="apartment"]').click();
 assert.equal(await ask.isVisible(),false,'answered, the question goes');
 assert.equal(await typeChip('apartment').getAttribute('aria-pressed'),'true','the answer is the chosen type');
 assert.equal(await page.locator('#cwType').inputValue(),'residential','the quick generator follows it');
 assert.equal(await route.textContent(),'«عمارة سكنية»: يصمّمه «صمّم بالذكاء الاصطناعي» أدناه، أو التوليد السريع في «متقدم».');
 await typeChip('apartment').click();
 assert.equal(await typeChip('apartment').getAttribute('aria-pressed'),'false','pressed again, the choice is undone');
 // Audit 2026-12-25: a type pressed earlier overrode the building he then described: his later
 // words win and the page says so; a type pressed after the words are written stays his answer.
 await page.locator('#cwBrief').fill('');
 await typeChip('warehouse').click();
 assert.equal(await typeChip('warehouse').getAttribute('aria-pressed'),'true');
 await page.locator('#cwBrief').fill('أبغى فيلا من دورين على أرض 20 × 30 م فيها مجلس وأربع غرف نوم');
 assert.equal(await typeChip('warehouse').getAttribute('aria-pressed'),'false','the building he describes wins over the earlier press');
 assert.match(await route.textContent(),/^وصفك يذكر «فيلا»، فاعتمدناه بدل «مستودع» الذي اخترته قبل كتابته/);
 assert.equal(await route.isVisible(),true);
 assert.equal(await page.locator('#cwType').inputValue(),'residential','and the quick generator follows the words');
 await typeChip('apartment').click();
 await page.locator('#cwBrief').fill('أبغى فيلا من دورين على أرض 20 × 30 م فيها مجلس وخمس غرف نوم');
 assert.equal(await typeChip('apartment').getAttribute('aria-pressed'),'true','pressed after the words, it is his answer');
 await typeChip('apartment').click();
 // A type the quick generator does not draw: its chip fills an empty description and says
 // first that the designer draws it; «التالي» takes it there and nothing is sent.
 await page.locator('#cwBrief').fill('');
 await typeChip('mosque').click();
 assert.equal(await page.locator('#cwBrief').inputValue(),'أبغى مسجدًا جامعًا لـ 500 مصلٍّ على أرض 30 × 40 م، مع مصلى للنساء وميضأة ودورات مياه.');
 assert.equal(await typeChip('mosque').getAttribute('aria-pressed'),'true');
 assert.equal(await route.textContent(),'«مسجد» يصمّمه «صمّم بالذكاء الاصطناعي» أدناه؛ التوليد السريع للسكني والمستودعات فقط.');
 assert.equal(await route.isVisible(),true);
 await page.locator('#cwMoreTypes').click();
 assert.equal(await page.locator('#cwMoreTypes').textContent(),'أنواع أقل');
 assert.equal(await typeChip('cold_store').isVisible(),true,'the other types open in place');
 await page.locator('#cwMoreTypes').click();
 await page.locator('#cwQuickToggle').click();await page.locator('#cwConfirmed').check();
 await page.locator('#cwBriefForm button[type=submit]').click();
 await statusHas(page,'«مسجد» يصمّمه «صمّم بالذكاء الاصطناعي»؛ التوليد السريع للسكني والمستودعات فقط.');
 assert.equal(await page.locator('#cwDesignFull').evaluate(n=>n===document.activeElement),true,'«صمّم المشروع بالكامل» takes the focus');
 assert.equal(await page.locator('[data-step-panel="2"]').isVisible(),false,'no quick alternatives are drawn for a mosque');
 assert.equal((await sessions()).length,before,'nothing is sent');
 await typeChip('mosque').click();await page.locator('#cwBrief').fill('');
 assert.equal(await fits(page),true);
 // Owner 2026-11-30: a long description was refused with no numbers. Its length is
 // under it, red from 90% of the designer's limit; over it, nothing is sent and the
 // numbers are said (the quick generator, opened, has its own limit).
 const count=page.locator('#cwBriefCount'),countState=()=>count.evaluate(n=>({text:n.textContent,cls:n.className,hidden:n.hidden,color:getComputedStyle(n).color}));
 await page.locator('#cwBrief').fill('أبغى فيلا '+'ب'.repeat(100));
 const short=await countState();
 assert.deepEqual([short.text,short.cls,short.hidden],['\u200e110 من \u200e20000 حرف','cw-muted cw-brief-count',false]);
 await page.locator('#cwBrief').fill('ب'.repeat(18000));
 const near=await countState();
 assert.deepEqual([near.text,near.cls],['\u200e18000 من \u200e20000 حرف','cw-muted cw-brief-count cw-near']);
 assert.notEqual(near.color,short.color,'red near the limit');
 await page.locator('#cwBrief').fill('ب'.repeat(20001));
 const over=await countState();
 assert.deepEqual([over.text,over.cls],['الوصف \u200e20001 حرف، والحد \u200e20000 حرف. اختصره ثم أرسله.','cw-muted cw-brief-count cw-over']);
 assert.equal(over.color,near.color);
 if(width===393&&SHOTS)await page.locator('#cwBrief').evaluate(n=>n.scrollIntoView({block:'center'})).then(()=>page.screenshot({path:path.join(SHOTS,'brief-count-393.png')}));
 await page.locator('#cwDesignFull').click();
 await statusHas(page,'الوصف \u200e20001 حرف، والحد \u200e20000 حرف. اختصره ثم أرسله.');
 assert.equal(await page.locator('#cwPaidConfirm').isVisible(),false,'no confirmation is asked for a description over the limit');
 assert.equal((await sessions()).length,before,'nothing is sent');
 if(await page.locator('#cwToastClose').isVisible())await page.locator('#cwToastClose').click();
 // FB-08 (D1-04): «فيلا» alone is asked plain questions for free, before anything is started or paid.
 // Owner 2026-12-24 («المفروض الذكاء يفهم الطلب ويحلل وينفذ»): what ACS doubts in his words is said
 // once in the confirmation, with both ways on: his description, or a start the AI settles it in.
 const doubtLines=()=>page.locator('#cwPaidConfirmDoubts li').allTextContents();
 const askStart=async words=>{
  await page.locator('#cwBrief').fill(words);
  await page.locator('#cwDesignFull').click();
  await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
  assert.equal(await page.locator('#cwConfirmGenerate').textContent(),'ابدأ ودع الذكاء يفهم وصفي');
  assert.equal(await page.locator('#cwEditRequest').textContent(),'أعدّل وصفي');
  assert.equal((await page.locator('#cwPaidConfirmDoubts p').allTextContents())[0],'لاحظنا في وصفك:');
 };
 await askStart('فيلا');
 const [asked]=await doubtLines();
 assert.ok(asked.includes('وصفك «فيلا» لا يذكر ما نصمم عليه')&&asked.includes('كم عدد الأدوار؟')&&!asked.includes('لم يبدأ'),asked);
 assert.deepEqual(await page.evaluate(()=>{const d=document.querySelector('#cwPaidConfirm');return [d.scrollWidth<=d.clientWidth,d.scrollTop];}),[true,0],'the doubt fits the dialog and is read first');
 if(width===393&&SHOTS)await page.screenshot({path:path.join(SHOTS,'designer-asks-393.png')});
 await page.locator('#cwEditRequest').click();
 await statusHas(page,'وصفك «فيلا» لا يذكر ما نصمم عليه');
 assert.equal(await page.locator('#cwPaidConfirm').isVisible(),false);
 if(await page.locator('#cwToastClose').isVisible())await page.locator('#cwToastClose').click();
 // One the page itself finds, two sizes that differ, said as it is.
 await askStart('فيلا دورين، مساحة الأرض ٣٠٠ م²، أبعاد الأرض ٢٠ × ٢٥ م');
 assert.deepEqual(await doubtLines(),['مساحة الأرض المذكورة 300 م²، لكن أبعادها تعطي 500 م².']);
 await page.locator('#cwCancelGenerate').click();
 await statusHas(page,'لم يبدأ التصميم. وصفك محفوظ في هذا المتصفح فقط');
 assert.equal((await sessions()).length,before,'nothing is sent');
 // He starts as written: the command says so, and his words go untouched. (Answered here by a
 // refusal, so the journey's own design starts below.)
 let sent=null;
 const refuseStart=async route=>{
  const body=route.request().method()==='POST'?route.request().postDataJSON():null;
  if(body?.action!=='design')return route.fallback();
  sent=body;
  return route.fulfill({status:409,headers:{'access-control-allow-origin':ORIGIN,'access-control-allow-credentials':'true'},
   json:{ok:false,error:{code:'DESIGNER_DAILY_CAP_REACHED',message:'اكتمل حد اليوم.'}}});
 };
 await page.route('**/workspace',refuseStart);
 await askStart('فيلا دورين على أرض 10 × 12 م، الارتداد الأمامي 6 م والخلفي 6 م والجانبي 2 م');
 assert.ok((await doubtLines()).some(t=>t.includes('الارتدادات')),(await doubtLines()).join(' | '));
 await page.locator('#cwConfirmGenerate').click();
 await statusHas(page,'لم يبدأ التصميم ولم يُحتسب عليك شيء');
 assert.ok(sent?.as_written.length===1&&sent.as_written[0].includes('الارتدادات'),'what he was shown, word for word');
 assert.equal(sent.brief,'فيلا دورين على أرض 10 × 12 م، الارتداد الأمامي 6 م والخلفي 6 م والجانبي 2 م');
 if(await page.locator('#cwToastClose').isVisible())await page.locator('#cwToastClose').click();
 // A number typed in a field that differs from his words goes with them: nothing he gave is dropped.
 sent=null;
 await page.locator('#cwQuickToggle').click();
 await page.locator('#cwBrief').fill('فيلا دورين فيها 4 غرف نوم على أرض 20 × 30 م');
 await page.locator('#cwLevels').fill('3');
 await page.locator('#cwDesignFull').click();
 await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
 assert.ok((await doubtLines()).some(t=>t.includes('عدد الأدوار')&&t.includes('3')),(await doubtLines()).join(' | '));
 await Promise.all([page.waitForResponse(r=>r.request().method()==='POST'&&r.request().postDataJSON()?.action==='design'),page.locator('#cwConfirmGenerate').click()]);
 await statusHas(page,'لم يبدأ التصميم ولم يُحتسب عليك شيء');
 assert.ok(sent?.brief.startsWith('فيلا دورين فيها 4 غرف نوم على أرض 20 × 30 م')&&sent.brief.includes('عدد الأدوار: 3'),sent?.brief);
 assert.ok(sent.as_written.some(t=>t.includes('عدد الأدوار')));
 await page.locator('#cwLevels').fill('');
 await page.locator('#cwQuickToggle').click();
 await page.unroute('**/workspace',refuseStart);
 assert.equal((await sessions()).length,before,'nothing is sent');
 if(await page.locator('#cwToastClose').isVisible())await page.locator('#cwToastClose').click();
 await page.locator('#cwBrief').fill('ب'.repeat(20001));
 await page.locator('#cwQuickToggle').click();
 assert.equal((await countState()).text,'\u200e20001 من \u200e58000 حرف','the quick generator\'s own limit while it is open');
 await page.locator('#cwQuickToggle').click();
 assert.equal((await countState()).cls,'cw-muted cw-brief-count cw-over');
 await page.locator('#cwBrief').fill('');
 assert.equal((await countState()).hidden,true,'nothing to count, nothing said');
 assert.equal(await fits(page),true);
 console.log('PASS designer examples at '+width+'px: the range in six chips and «المزيد», a warehouse sets its type, a showroom goes to the designer, the types above the brief and «هل تقصد … أم …؟»');
}

async function journey(page,width,actions){
 await newProject(page,'تصميم كامل '+width);
 // 1. Step 1 is the brief and one action; the quick generator waits behind «متقدم».
 await page.locator('#cwDesigner').waitFor({state:'visible'});
 assert.equal(await page.locator('#designWorkspace').evaluate(n=>n.classList.contains('cw-designer-first')),true,'designer-first layout for a designer account');
 // Launch goal «الكلام» (2026-12-09): with a microphone in the browser, its button and note sit
 // under the length, and the card under them.
 const mic=await page.locator('#cwBriefVoice').count()===1,above=mic?['cwBriefVoiceNote','cwBriefVoiceRow','cwBriefCount','cwBrief']:['cwBriefCount','cwBrief'];
 assert.deepEqual(await page.locator('#cwDesigner').evaluate((n,k)=>{const ids=[];for(let p=n.previousElementSibling;p&&ids.length<k;p=p.previousElementSibling)ids.push(p.id);return ids;},above.length),above,
  'the designer card sits right under the brief, its length and its microphone');
 // Live check 2026-12-09 (37058bd): the designer-first layout hid every other part of the brief
 // form, the microphone with them; it is shown, 44 px tall, under the brief.
 if(mic){
  assert.equal(await page.locator('#cwBriefVoice').isVisible(),true,'the brief\'s microphone is shown in the designer-first layout');
  const [b,v]=await page.evaluate(()=>['cwBrief','cwBriefVoice'].map(id=>{const r=document.getElementById(id).getBoundingClientRect();return {bottom:r.bottom,y:r.y,height:r.height};}));
  assert.ok(v.y>=b.bottom-1&&v.height>=44,'it sits under the brief, 44 px or more '+JSON.stringify([b,v]));
 }
 // Seen on the live site 2026-12-23: the same layout hid the ready designs an empty project opens
 // with, for every account that has the designer. They come first, above the form's heading.
 const ready=page.locator('#cwFirst');
 await ready.waitFor({state:'visible'});
 const [cards,head,box]=await page.evaluate(()=>['#cwFirst','#cwBriefForm > h2','#cwBrief'].map(q=>{const r=document.querySelector(q).getBoundingClientRect();return {top:r.top,bottom:r.bottom,left:r.left,right:r.right};}));
 assert.ok(cards.bottom<=head.top+1&&head.bottom<=box.top+1,'the ready designs, then the heading, then the brief: '+JSON.stringify([cards,head,box]));
 assert.ok(await ready.locator('[data-first-ready]').count()>=1,'at least one ready design to press');
 if(SHOTS){fs.mkdirSync(SHOTS,{recursive:true});await page.screenshot({path:path.join(SHOTS,'designer-first-'+width+'.png')});}
 assert.equal(await page.locator('#cwDesignFull').textContent(),'صمّم المشروع بالكامل');
 // Live QA 2026-11-29 (E-12): the card promises what the rubric requires, at least one section.
 assert.ok((await page.locator('#cwDesigner').textContent()).includes('يرسم المخططات ومقطعًا رأسيًا للمبنى على الأقل والمجسّم ثلاثي الأبعاد'),'the start card promises the section the designer must draw');
 assert.equal(await page.locator('#cwQuickToggle').isVisible(),true);
 assert.equal(await page.locator('#cwReadBrief').isVisible(),false,'the quick generator\'s reading is folded');
 assert.equal(await fits(page),true,'designer-first step 1 fits at '+width+'px');
 // QA 2026-11-29: the owner and QA (listed, no limit) were told «تصميمان كاملان لكل حساب يوميًا».
 const card=await page.locator('#cwDesigner').textContent();
 assert.ok(!/كامل(?:ان)? لكل حساب|كامل واحد لكل حساب/.test(card),'a listed account is not told a limit it does not have: '+card);
 assert.ok(!card.includes('يصبح كل تصميم مدفوعًا'),'nor that the trial ends in paid designs: '+card);
 // An empty description is refused where the owner is looking (the banner), not only at the top.
 await page.locator('#cwDesignFull').click();
 await page.waitForFunction(()=>!document.querySelector('#cwToast').hidden);
 // The page's own move above the banner (smooth unless reduced motion) settles first.
 for(let last=-1,now=0;last!==now;){last=now;await delay(250);now=await page.evaluate(()=>document.querySelector('#designWorkspace').scrollTop);}
 if(width===393&&SHOTS){fs.mkdirSync(SHOTS,{recursive:true});await page.screenshot({path:path.join(SHOTS,'toast-393.png')});}
 await bannerShows(page,'اكتب وصف مشروعك أولًا.','#cwDesignFull');
 await page.locator('#cwToastClose').click();
 assert.equal(await page.locator('#cwToast').isVisible(),false,'the banner closes');
 // Audit UXD-12/UXF-06: with nothing designed, step ٢ opened on the quick generator's A/B/C
 // cards; it says the design has not started and where it starts. Audit UXAD-03/FA-04: the
 // quick way opens its confirmation box in step ١, focused; opened, the cards show as before.
 if(width===393){
  await page.locator('[data-step="2"]').click();
  await page.locator('#cwDesignStart').waitFor({state:'visible'});
  assert.equal(await page.locator('#cwDesignStart h2').textContent(),'لم يبدأ التصميم بعد');
  for(const hidden of ['[data-option="A"]','[data-step-panel="2"] .cw-step-intro','#cwGenerationSettings','#cwDesignDone'])
   assert.equal(await page.locator(hidden).isVisible(),false,hidden+' waits until a design or the quick generator');
  assert.equal(await fits(page),true,'the start card fits at '+width+'px');
  if(SHOTS){fs.mkdirSync(SHOTS,{recursive:true});await page.screenshot({path:path.join(SHOTS,'step2-not-started-393.png')});}
  await page.locator('#cwDesignStartBrief').click();
  assert.equal(await page.locator('[data-step-panel="1"]').isVisible(),true,'back in step ١');
  assert.equal(await page.evaluate(()=>document.activeElement?.id),'cwBrief','at the description');
  await page.locator('[data-step="2"]').click();
  await page.locator('#cwDesignStartQuick').click();
  assert.equal(await page.locator('[data-step-panel="1"]').isVisible(),true,'back in step ١');
  assert.equal(await page.locator('#cwConfirmed').isVisible(),true,'its confirmation box is shown');
  assert.equal(await page.evaluate(()=>document.activeElement?.id),'cwConfirmed','and focused');
  await page.locator('[data-step="2"]').click();
  assert.equal(await page.locator('#cwDesignStart').isVisible(),false);
  await page.locator('[data-option="A"]').click();
  await bannerShows(page,'علّم «راجعت الوصف والأرقام» في خطوة الوصف');
  await page.locator('#cwToastClose').click();
  await page.locator('[data-step="1"]').click();
  await page.locator('#cwQuickToggle').click();
  assert.equal(await page.locator('#cwConfirmed').isVisible(),false,'folded again for the rest of the journey');
 }
 await page.locator('#cwBrief').fill(BRIEF);
 // The confirmation says what the run does, how long it takes and that it is free;
 // cancelling it opens no session.
 const before=(await sessions()).length;
 await page.locator('#cwDesignFull').click();
 await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
 assert.equal(await page.locator('#cwPaidConfirmTitle').textContent(),'بدء التصميم الكامل؟');
 const dialogText=await page.locator('#cwPaidConfirmText').textContent();
 // Launch test 2026-12-02: the dialog said «١٥ إلى ٣٠» and the progress card «15 إلى 30»; one digit style now.
 for(const part of ['20 إلى 37 دقيقة','مجاني في الفترة التجريبية','ليست للتنفيذ أو الترخيص','نرسل وصفك إلى خدمة ذكاء اصطناعي خارجية.',
  'عند إرفاق مخطط أو تعذّر بدء الطلب','نستخدم خدمة بديلة تحتفظ بجلسة التصميم.'])assert.ok(dialogText.includes(part),'the confirmation states «'+part+'»: '+dialogText);
 assert.doesNotMatch(dialogText,/OpenAI|Anthropic|Claude|fal\.ai/i);
 assert.equal(await page.locator('#cwPaidConfirmText a').getAttribute('href'),'/privacy.html');
 assert.doesNotMatch(dialogText,/[٠-٩]/,'one digit style in the confirmation: '+dialogText);
 assert.ok(!/كامل(?:ان)? لكل حساب|كامل واحد لكل حساب/.test(dialogText),'nor in the confirmation: '+dialogText);
 assert.equal(await page.locator('#cwConfirmGenerate').textContent(),'ابدأ التصميم الكامل');
 // Round 5 (2026-12-07): the confirmation names every row the review will compare the
 // design with, as the server reads the brief (here the page itself read none and said
 // nothing), and says the rest of the brief goes to the designer as written.
 assert.equal(await page.locator('#cwPaidConfirmHeldLead').textContent(),'سنقارن التصميم بما قرأناه في وصفك، ونعرض عليك كل فرق قبل الاعتماد:');
 // A2 (2026-12-10): «مجلس رجال» is read as the space it names, and held too.
 assert.deepEqual(await page.locator('#cwPaidConfirmList li').allTextContents(),['أبعاد الأرض: 20 × 30 م','عدد غرف النوم: 4','مصعد: موجود','مجلس الرجال: موجود']);
 assert.equal(await page.locator('#cwPaidConfirmMore').textContent(),'وبقية ما في وصفك يصل إلى المصمم كما كتبته، ثم يقارن الذكاء الاصطناعي التصميم بوصفك كله إن تيسّر، ويعرض لك النتيجة بندًا بندًا.');
 assert.doesNotMatch(await page.locator('#cwPaidConfirmHeld').textContent(),/[A-Za-z٠-٩]/,'plain Arabic, one digit style');
 await page.locator('#cwCancelGenerate').click();
 await statusHas(page,'لم يبدأ التصميم. وصفك محفوظ في هذا المتصفح فقط، ولا يُحفظ في حسابك قبل أن يبدأ التصميم.');
 assert.equal((await sessions()).length,before,'cancelling the confirmation opens no session');
 assert.equal(await page.locator('#cwJobProgress').isVisible(),false);
 // Curved shapes can be submitted, but approval still requires a match. The confirmation
 // lists drawing limits separately. Room shapes stage 4 (2026-12-12): ACS draws a curved
 // front on the saved design where it fits («مجلس بواجهة نصف دائرية»), so it is not listed
 // before the start; its review says it when it does not fit. A round room is drawn only
 // in part («صالة دائرية»: one curved outside wall) and is listed with what is drawn of it.
 // B6: so is an element ACS does not draw yet («سقف جملون»), each in his words, with a way
 // back to his description before anything starts.
 await page.locator('#cwBrief').fill(BRIEF+'، ومجلس بواجهة نصف دائرية وصالة دائرية وسقف جملون');
 await page.locator('#cwDesignFull').click();
 await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
 assert.ok(!(await page.locator('#cwPaidConfirmList li').allTextContents()).some(t=>t.includes('دائرية')||t.includes('جملون')),'drawing limits are separate from measured inputs');
 assert.equal(await page.locator('#cwPaidConfirmMore').textContent(),'وبقية ما في وصفك يصل إلى المصمم كما كتبته، ثم يقارن الذكاء الاصطناعي التصميم بوصفك كله إن تيسّر، ويعرض لك النتيجة بندًا بندًا.');
 assert.equal(await page.locator('#cwPaidConfirmNotDoneLead').textContent(),'في طلبك ما لا نرسمه بعد (2). سيبقى التصميم مسودة، ولا يُعتمد ما لم تثبت مطابقته لوصفك إلا بإقرارك. يمكنك تعديل الوصف قبل البدء.');
 assert.deepEqual(await page.locator('#cwPaidConfirmNotDoneList li').allTextContents(),
  ['«صالة دائرية»: يُرسم بجدار خارجي منحني — الغرفة الدائرية بالكامل غير مدعومة بعد',
   '«سقف جملون»: يُرسم السقف مستويًا — السقف المائل أو الجملون غير مدعوم بعد']);
 assert.ok(!(await page.locator('#cwPaidConfirm').textContent()).includes('نصف دائرية'),'the curved front ACS draws is not listed as not drawn');
 assert.equal(await page.locator('#cwEditRequest').isVisible(),true,'he can go back and change his request');
 if(width===393&&SHOTS){fs.mkdirSync(SHOTS,{recursive:true});await page.locator('#cwPaidConfirm').screenshot({path:path.join(SHOTS,'not-done-confirm-393.png')});}
 await page.locator('#cwCancelGenerate').click();
 assert.equal((await sessions()).length,before,'cancelling it opens no session either');
 await page.locator('#cwDesignFull').click();
 await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
 await page.locator('#cwEditRequest').click();
 assert.equal(await page.locator('#cwPaidConfirm').isVisible(),false);
 assert.equal(await page.locator('[data-step-panel="1"]').isVisible(),true,'«تعديل الطلب» goes back to his description');
 // The dialog's close event comes a moment after the click: wait for the focus it moves.
 await page.waitForFunction(()=>document.activeElement?.id==='cwBrief',null,{timeout:5000}).catch(()=>{});
 assert.equal(await page.evaluate(()=>document.activeElement?.id),'cwBrief','at the description');
 assert.equal((await sessions()).length,before,'and starts nothing');
 // A description with nothing ACS cannot draw: no such list, no edit button.
 await page.locator('#cwBrief').fill(BRIEF);
 await page.locator('#cwDesignFull').click();
 await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
 assert.equal(await page.locator('#cwPaidConfirmNotDone').isVisible(),false);
 assert.equal(await page.locator('#cwEditRequest').isVisible(),false);
 await page.locator('#cwCancelGenerate').click();
 await page.locator('#cwBrief').fill(BRIEF);
 await page.evaluate(()=>{
  window.__phases=[];const node=document.querySelector('#cwJobProgress');
  new MutationObserver(()=>{const phase=node.dataset.phase;if(phase&&window.__phases.at(-1)!==phase)window.__phases.push(phase);}).observe(node,{attributes:true,attributeFilter:['data-phase']});
 });
 const started=await confirmDesign(page);
 assert.equal(started.status(),202);
 assert.equal(started.request().postDataJSON().brief,BRIEF,'the brief is sent as written');
 assert.equal('as_written' in started.request().postDataJSON(),false,'a clear description starts as before');
 const {job}=await started.json();
 assert.deepEqual([job.kind,job.state,job.phase],['design','RUNNING','UNDERSTANDING']);
 const opened=(await sessions()).filter(s=>s.job===job.id);
 assert.equal(opened.length,1,'one session for the job');assert.equal(opened[0].status,'running');
 // The phases advance as the session does.
 await phaseIs(page,'LAYOUT');
 assert.equal(await page.locator('#cwJobPhase').textContent(),'تصميمك يتشكّل الآن… نوزّع الغرف ونحدّد مواقع الأبواب والنوافذ.');
 assert.equal(await page.locator('#cwRecoverJob').isVisible(),true);
 assert.equal(await page.locator('#cwDesignFull').isDisabled(),true,'no second design while one runs');
 await designer('review');
 await phaseIs(page,'REVIEW');
 assert.equal(await page.locator('#cwJobPhase').textContent(),'مقيّم مستقل يراجع التصميم وقد يعيده للتحسين');
 await delay(2500);   // past the next one-second tick of the elapsed clock
 assert.match(await page.locator('#cwJobHeartbeat').textContent(),/مضت 15 دقيقة من عمل المصمم، والمعتاد لهذا التصميم 20 إلى 37 دقيقة\./,'the designer\'s working minutes stay shown between polls');
 // Live 2026-11-29: at 40 minutes the card still promised «١٥ إلى ٣٠ دقيقة». Past the
 // usual time (37 minutes, acs_agent_designer.USUAL_MINUTES) it says the design is taking
 // longer than usual and is still working.
 await designer('long');
 await page.waitForFunction(()=>/مضت 40 دقيقة من عمل المصمم\. يستغرق هذا التصميم أطول من المعتاد؛ ما زال يعمل ويمكنك المغادرة والعودة\./
  .test(document.querySelector('#cwJobHeartbeat')?.textContent||''),null,{timeout:30000});
 assert.ok(!(await page.locator('#cwJobHeartbeat').textContent()).includes('20 إلى 37'),'no longer the usual time once past it');
 const phases=(await page.evaluate(()=>window.__phases)).filter(p=>['SUBMITTING','UNDERSTANDING','LAYOUT','REVIEW'].includes(p));
 assert.deepEqual(phases,['SUBMITTING','UNDERSTANDING','LAYOUT','REVIEW'],'progress phases in order');
 // 4. A reload during the run keeps following the same job. At 1280 px the page's
 // saved job is removed first, as on another device: the project's running job is followed.
 if(width===1280)await page.evaluate(()=>{for(const key of Object.keys(localStorage))if(key.startsWith('acs_plan_job:'))localStorage.removeItem(key);});
 // The reloaded page opens the project (state) and then asks for the job; a poll
 // the old page sent before it unloaded does not count.
 const followed=new Promise(resolve=>{let reopened=false;const listen=request=>{
  if(isWorkspace(request,'state'))reopened=true;else if(reopened&&isWorkspace(request,'job')){page.off('request',listen);resolve(request);}};page.on('request',listen);});
 await page.reload();
 assert.equal((await followed).postDataJSON().job_id,job.id,'the reloaded page follows the same job');
 await phaseIs(page,'REVIEW');
 assert.equal(await page.locator('#cwJobPhase').textContent(),'مقيّم مستقل يراجع التصميم وقد يعيده للتحسين','still the designer\'s phase after the reload');
 assert.equal(await page.locator('#cwRecoverJob').isVisible(),true);
 await page.waitForFunction(()=>document.querySelector('#cwDesignFull')?.disabled===true);
 assert.equal((await sessions()).filter(s=>s.status==='running').length,1,'the reload opened no second session');
 // The run finishes; the next poll imports its building as a version.
 await designer('finish');
 await statusHas(page,'اكتمل التصميم الكامل وحُفظ كنسخة جديدة',60000);
 assert.ok(!(await page.locator('#cwStatus').textContent()).includes('انتبه'),'files that agree with the design add no notice');
 await page.locator('#cwReviewContent').waitFor({state:'visible'});
 assert.equal(await page.locator('#cwJobProgress').isVisible(),false);
 const view=await workspaceState(page);
 assert.equal(view.history.find(v=>v.revision_id===view.head)?.note,'تصميم ACS Designer · task:'+job.id,'the design is saved as a version marked with its job');
 assert.equal(await page.locator('#cwRevision').inputValue(),view.head);
 // Live 2026-12-07: the version list read «V1 · مسودة · تصميم ACS Designer».
 const versionName=await page.locator('#cwRevision option:checked').textContent();
 assert.ok(versionName.includes('تصميم المصمّم الذكي')&&!/ACS Designer/.test(versionName),'the version reads in Arabic: '+versionName);
 assert.ok(await page.locator('#cwPlan g[role=button]').count()>0,'the 2D review draws the designer\'s rooms');
 // Owner 2026-11-29: an added pool was saved but not drawn. The ground floor shows
 // the site's features (the villa's pool, its deck and three gates).
 assert.equal(await page.locator('#cwPlan [data-site-feature="pool"]').count(),1,'the pool is drawn on the ground floor');
 assert.ok((await page.locator('#cwPlan [data-site-feature="pool"] text').textContent()).startsWith('مسبح'),'and named');
 assert.equal(await page.locator('#cwPlan line[data-site-feature="gate"]').count(),3,'the gates are marked on the boundary');
 assert.match(await page.locator('#cwExtent').textContent(),/المسبح بالأزرق الفاتح/);
 assertConceptApproval(view,'The imported designer villa');
 assert.ok(view.brief_judgement.demands.some(d=>d.words===BRIEF&&d.state==='met'),'the measured brief includes the annex, rooms and proximity to the entrance');
 // 2. The designer's deliverables, without ACS's own checks or the agent's scripts.
 await page.locator('#cwDesignFiles').waitFor({state:'visible'});
 await page.waitForFunction(()=>document.querySelectorAll('#cwDesignFileList button').length>=8);
 const ownerActions=['تنزيل كتيّب البناء PDF','عرض المجسّم هنا'];
 const originals=['المخططات PDF','المجسم GLB','تقرير التصميم','مخطط الدور الأرضي (صورة)','مقطع 1','منظور 1','بديل: مخطط الدور الأرضي (صورة)','ملف المبنى'];
 const booklet=page.locator('#cwDesignerBooklet');
 assert.deepEqual(await page.locator('#cwDesignFileList > button').allTextContents(),ownerActions);
 assert.equal(await booklet.isVisible(),true);
 assert.equal(await fits(page),true,'the two actions and disclosure fit');
 assert.ok(!actions.includes('designer_booklet'),'no eager booklet request');
 // Final audit 2026-12-11 (P2-4): the start card promises a section; step 4 says where the designer's is.
 assert.equal(await page.locator('#cwSectionsNote').textContent(),'المقاطع والواجهات: لا تشملها هذه الملفات بعد؛ مقاطع المصمم وواجهاته (لم نراجعها) في «ملفات التصميم».');
 // Round 5 (2026-12-07): the report names «ملف المبنى», «برنامج الطلب» and «ملف الفحوص»; the
 // card offers the ones delivered under «ملفات للمهندس», by the same names, closed for the owner.
 const data=page.locator('#cwDesignFileList details.cw-design-data');
 assert.equal(await data.locator('summary').textContent(),'ملفات للمهندس');
 assert.equal(await data.evaluate(d=>d.open),false,'closed in the owner view');
 assert.deepEqual(await data.locator('button').allTextContents(),originals,'all original files are kept');
 assert.equal(await data.locator('button:visible').count(),0,'no individual file competes with the booklet');
 assert.ok(!/\.json|\.md/.test(await data.textContent()),'no technical filenames in the owner view');
 // Launch test 2026-12-06 (L3-15): two sets of files (these, and the approved ones of step ٤) and
 // nothing said which is the reference. This one says the approved set is.
 assert.equal(await page.locator('#cwDesignFilesRef').textContent(),'المرجع بعد الاعتماد هو «مخططات نسختك» في الخطوة 4، لأنها تُرسم من النسخة التي راجعتها واعتمدتها نفسها.');
 // Audit V-04 (the browser half of V-02): the files cannot be fetched. The card says they
 // are kept and offers «إعادة المحاولة»; a press while the server still refuses asks once
 // and offers it again; a press once it answers lists the files.
 {
  let refuse=true,asked=0;
  const refuseFiles=async route=>{
   const request=route.request();
   if(request.method()!=='POST'||request.postDataJSON()?.action!=='designer_files')return route.fallback();
   asked++;
   const url=new URL(request.url()),response=await route.fetch({url:BACKEND+url.pathname+url.search});
   if(!refuse)return route.fulfill({response});
   return route.fulfill({response,status:503,body:JSON.stringify({ok:false,error:{code:'ACS_STORAGE_UNAVAILABLE',message:'synthetic outage'}})});
  };
  const askedReaches=async n=>{for(const until=Date.now()+20000;asked<n;await delay(100))assert.ok(Date.now()<until,'designer_files asked '+asked+' times, not '+n);};
  await page.route('**/workspace',refuseFiles);
  try{
   await page.locator('#cwReload').click();await statusHas(page,'فتحنا آخر نسخة محفوظة');
   const retry=page.locator('#cwDesignFileList button[data-retry="design-files"]');
   await retry.waitFor({state:'visible'});
   assert.equal(await retry.textContent(),'إعادة المحاولة');
   assert.equal(await page.locator('#cwDesignFileList > p').textContent(),'تعذّر جلب ملفات التصميم الآن. ملفاتك محفوظة؛ اضغط «إعادة المحاولة».');
   assert.deepEqual(await page.locator('#cwDesignFileList > button').allTextContents(),['إعادة المحاولة'],'no file is offered while they cannot be fetched');
   const first=asked;await retry.click();await askedReaches(first+1);
   await page.waitForFunction(()=>{const b=document.querySelector('#cwDesignFileList button[data-retry="design-files"]');return b&&!b.disabled;});
   assert.equal(asked,first+1,'one press asks once');
   refuse=false;await retry.click();await askedReaches(first+2);
   await booklet.waitFor({state:'visible'});
   assert.equal(await retry.count(),0,'the retry goes once the files show');
   assert.deepEqual(await page.locator('#cwDesignFileList > button').allTextContents(),ownerActions);
   assert.deepEqual(await data.locator('button').allTextContents(),originals,'the same files as before the outage');
  }finally{await page.unroute('**/workspace',refuseFiles);}
 }
 if(width===393&&SHOTS){
  await page.locator('#cwDesignFiles').scrollIntoViewIfNeeded();
  fs.mkdirSync(SHOTS,{recursive:true});await page.locator('#cwDesignFiles').screenshot({path:path.join(SHOTS,'design-files-393.png')});
 }
 // Cancelling the booklet does not send a request or waive consent for the individual files.
 await booklet.click();await sayConcept(page,true);
 await statusHas(page,'لم يُنزَّل الملف.');
 assert.ok(!actions.includes('designer_booklet'));
 await data.locator('summary').click();
 // The report opens as text on the page: headings, a list and a table, no Markdown marks.
 await page.locator('#cwDesignFileList button').filter({hasText:'تقرير التصميم'}).click();
 await page.locator('#cwReportViewer').waitFor({state:'visible'});
 // Audit ENG-08: the «الفحوص» section ACS writes from checks.json comes first, naming that
 // file as its source, then the designer's report; a report that agrees with the saved
 // design gets no ACS notice.
 // Plan B1: then «ما لم نفحصه لهذا النوع», from ACS's own review of the saved version, in
 // the words the review page shows; then the designer's report.
 const unchecked=(await workspaceState(page)).type_scope.rows.filter(r=>r.status==='NOT_CHECKED').map(r=>r.label_ar+' — '+r.status_ar);
 assert.ok(unchecked.includes('الإنشاء: الأعمدة والجسور والأحمال — غير مفحوص'),JSON.stringify(unchecked));
 assert.deepEqual((await page.locator('#cwReportViewer .cw-report-body h3').allTextContents()).slice(0,3),['الفحوص','ما لم نفحصه لهذا النوع','تقرير التصميم'],'no ACS notice before a report that agrees');
 {const body=await page.locator('#cwReportViewer .cw-report-body').textContent();
  // The owner's view names the file once, in words: «ملف الفحوص», never its file name.
  const named=body.indexOf('لم يسلّم المصمم ملف الفحوص،');
  assert.ok(named>=0&&named<body.indexOf('تقرير التصميم'),'the checks section names its source before the report: '+body.slice(0,400));
  assert.ok(!/checks\.json|ملف الفحوص\s*\(/.test(body),'the file is named once, in words: '+body.slice(0,400));}
 assert.equal(await page.locator('#cwDesignNotices').count(),0,'nor above the files');
 assert.deepEqual(await page.locator('#cwReportViewer li').allTextContents(),[...unchecked,'مجلس رجال قرب المدخل','أربع غرف نوم']);
 assert.equal(await page.locator('#cwReportViewer strong').textContent(),'فيلا سكنية');
 assert.deepEqual(await page.locator('#cwReportViewer td').allTextContents(),['الأرضي','180 م²']);
 assert.ok(!/[#|*]/.test(await page.locator('#cwReportViewer .cw-report-body').textContent()),'no Markdown marks are shown');
 if(width===393&&SHOTS)await page.locator('#cwReportViewer').screenshot({path:path.join(SHOTS,'design-report-393.png')});
 const report=page.waitForEvent('download');await page.locator('#cwReportViewer button').filter({hasText:'تنزيل التقرير نصًا'}).click();
 // Saved with the project and «designer» (L3-15), never as one more «report.txt».
 const reportFile=await report;assert.match(reportFile.suggestedFilename(),new RegExp('^ACS-tsmim-kaml-'+width+'-V\\d+-designer-report\\.txt$'),reportFile.suggestedFilename());
 const reportText=fs.readFileSync(await reportFile.path(),'utf8');
 assert.ok(reportText.includes('فهمنا فيلا سكنية من دورين')&&!reportText.includes('**')&&reportText.includes('الأرضي · 180 م²'),'the report downloads as plain text: '+reportText);
 await page.locator('#cwReportViewer button').filter({hasText:'إغلاق التقرير'}).click();
 assert.equal(await page.locator('#cwReportViewer').isVisible(),false);
 // The engineer view adds the JSON and the report as written.
 await page.evaluate(()=>{document.querySelector('#cwMore').open=true;});
 await page.locator('#cwEngineerIds').check();
 await page.waitForFunction(()=>[...document.querySelectorAll('#cwDesignFileList details.cw-design-data button')].some(b=>b.textContent==='ملف المبنى · building.json'));
 assert.equal(await data.evaluate(d=>d.open),false,'technical file names do not expand all downloads');
 await data.locator('summary').click();
 await data.locator('button').filter({hasText:'ملف المبنى · building.json'}).waitFor({state:'visible'});
 await page.locator('#cwEngineerIds').uncheck();
 await page.waitForFunction(()=>![...document.querySelectorAll('#cwDesignFileList button')].some(b=>/json/i.test(b.textContent)));
 {const json=page.waitForEvent('download');await page.locator('#cwDesignFileList details.cw-design-data summary').click();
  const building=page.locator('#cwDesignFileList details.cw-design-data button').filter({hasText:'ملف المبنى'});
  await building.click();await sayConcept(page,true);
  await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent==='لم يُنزَّل الملف.');
  await building.click();await sayConcept(page);
  assert.match((await json).suggestedFilename(),/-designer-building\.json$/,'the building file downloads');}
 // The area table names each room use in Arabic (the villa has dressing rooms and a maid's room).
 const metrics=await page.locator('#cwMetrics').textContent();
 for(const word of ['غرفة ملابس','غرفة خادمة','غرفة النوم'])assert.ok(metrics.includes(word),'the area table says «'+word+'»');
 assert.ok(!/\b(?:dressing|maid_room|bedroom|majlis|laundry)\b/.test(metrics),'no English room use in the area table: '+metrics);
 // Audit DB-02: the saved design's deliverables are copied to our own Storage,
 // the manifest last, and from then on are read from there, not the provider.
 const folder=(await page.evaluate(()=>window.ACS.projectId))+'/'+job.id+'/';
 const stored=(await storedDesign(folder)).objects.filter(o=>o.key.startsWith(folder));
 assert.deepEqual(stored.map(o=>o.key.slice(folder.length)),
  ['file_bld0000001','file_glb0000001','file_pdf0000001','file_png0000001','file_png0000002','file_png0000003','file_png0000004','file_rep0000001','manifest.json'],
  'every deliverable and the manifest, without ACS\'s checks or the agent\'s script');
 assert.equal(stored.find(o=>o.key.endsWith('/file_glb0000001')).media,'model/gltf-binary');
 const fromProvider=await providerReads(),fromStorage=(await designObjects()).reads;
 const downloaded=page.waitForEvent('download');
 await page.locator('#cwDesignFileList button').filter({hasText:'المخططات PDF'}).click();
 const file=await downloaded;
 assert.equal(fs.readFileSync(await file.path()).toString('latin1'),'%PDF-1.7 plans','the PDF the designer wrote, byte for byte');
 // «plans.pdf» of every project collided (L3-15): the project «تصميم كامل …», the version, «designer».
 assert.match(file.suggestedFilename(),new RegExp('^ACS-tsmim-kaml-'+width+'-V\\d+-designer-plans\\.pdf$'),file.suggestedFilename());
 await statusHas(page,'نُزّل الملف');
 assert.ok(((await designObjects()).reads[folder+'file_pdf0000001']||0)>(fromStorage[folder+'file_pdf0000001']||0),'the PDF came from storage');
 assert.equal((await providerReads()).file_pdf0000001,fromProvider.file_pdf0000001,'the provider was not asked for the PDF');
 // The fixture's original PDF intentionally contains only its marker above.
 // Stub just the booklet to test download, freshness and an unavailable release.
 {
  const sent=[];
  const reply=async route=>{
   if(!isWorkspace(route.request(),'designer_booklet'))return route.fallback();
   sent.push(route.request().postDataJSON());
   const body=sent.length===1?{ok:false,error:{code:'UNKNOWN_ACTION'}}:
     {ok:true,name:'booklet.pdf',data_base64:Buffer.from('%PDF-1.7\n'+sent.length+'\n%%EOF').toString('base64')};
   return route.fulfill({status:body.ok?200:400,headers:{'access-control-allow-origin':ORIGIN,'access-control-allow-credentials':'true'},json:body});
  };
  await page.route('**/workspace',reply);
  try{
   await data.locator('summary').click();
   assert.equal(await data.evaluate(d=>d.open),false);
   await booklet.click();await statusHas(page,'تعذّر إعداد الكتيّب الآن');
   assert.equal(await data.evaluate(d=>d.open),true,'originals immediately accessible on failure');
   assert.equal(await booklet.isEnabled(),true);
   for(const attempt of [2,3]){
    const take=page.waitForEvent('download');
    await booklet.click();
    const file=await take;
    assert.match(file.suggestedFilename(),new RegExp('^ACS-tsmim-kaml-'+width+'-V\\d+-designer-booklet\\.pdf$'));
    assert.equal(fs.readFileSync(await file.path(),'latin1'),'%PDF-1.7\n'+attempt+'\n%%EOF');
    await statusHas(page,'نُزّل كتيّب البناء.');
   }
   assert.deepEqual(sent,Array.from({length:3},()=>({action:'designer_booklet',job_id:job.id})));
  }finally{await page.unroute('**/workspace',reply);}
 }
 // QA 2026-11-29: after a command (approval, a lock, a resize) the «متقدم» toggle read
 // «إخفاء التوليد السريع» over a closed section. It is opened here and checked after the approval.
 await page.locator('[data-step="1"]').click();
 await page.locator('#cwQuickToggle').click();
 assert.equal(await page.locator('#cwQuickToggle').textContent(),'إخفاء التوليد السريع');
 await page.locator('[data-step="3"]').click();
 // 3. Approve, then 3D opens on the designer's own model; the approved one is one press away.
 assert.equal(await page.locator('#cwApprove').isDisabled(),true,'approval waits for its confirmation');
 await page.locator('#cwApproveConfirm').check();await page.locator('#cwApprove').click();
 await page.locator('#cwShow3D').waitFor({state:'visible'});
 const approved=await workspaceState(page);
 assert.equal(approved.history.find(v=>v.revision_id===approved.head)?.state,'APPROVED');
 assert.equal(approved.head,view.head,'approval keeps the imported version');
 // Step ٤ says its files are the reference, and what the designer's files of step ٣ are (L3-15).
 assert.equal(await page.locator('#cwDownloadsRef').textContent(),'هذه ملفات المرجع: تُرسم من النسخة المعتمدة نفسها، بالمقاسات التي راجعتها. أما «ملفات التصميم» في الخطوة 3 فهي ما سلّمه المصمم كما هو، للاطلاع.');
 const built=actions.filter(action=>action==='artifact').length;
 await page.locator('#cwShow3D').click();
 await page.locator('#cwViewer canvas').waitFor({state:'visible',timeout:45000});
 await page.waitForFunction(()=>!!document.querySelector('#cwViewer')?.acsDesignerViewer);
 const model=await page.evaluate(()=>document.querySelector('#cwViewer').acsDesignerViewer.inspect());
 assert.deepEqual(model.floors.map(floor=>floor.label),['الأرضي','الأول','الملحق العلوي'],'the designer\'s model.glb, each storey by its name in the plan, not the ACS model');
 assert.ok(((await designObjects()).reads[folder+'file_glb0000001']||0)>(fromStorage[folder+'file_glb0000001']||0),'the model came from storage');
 assert.equal((await providerReads()).file_glb0000001,fromProvider.file_glb0000001,'the provider was not asked for the model');
 assert.ok((await page.locator('#cwStatus').textContent()).includes('هذا مجسّم المصمم كما سلّمه'));
 assert.equal(actions.filter(action=>action==='artifact').length,built,'the designer\'s model is shown first, before any ACS model is built');
 assert.equal(await page.locator('#cwShowApproved3D').isVisible(),true,'the approved version stays one press away');
 assert.equal(await page.locator('#cwShowApproved3D').textContent(),'عرض النسخة المعتمدة (للتحقق)');
 assert.equal(await fits(page),true,'the designer\'s 3D fits at '+width+'px');
 if(width===1280){
  // Audit 2026-11-29: the approved ACS model of a designer villa was refused
  // (its doors had no material). Import now states the defaults, so it builds.
  const artifact=page.waitForResponse(response=>isWorkspace(response.request(),'artifact'),{timeout:120000});
  await page.locator('#cwShowApproved3D').click();
  assert.equal((await artifact).status(),200,'the approved version of the designer\'s design is built');
  await page.waitForFunction(()=>!!document.querySelector('#cwViewer')?.acsViewer,null,{timeout:90000});
  assert.ok(!/تحتاج عناصر النسخة إلى أبعاد/.test(await page.locator('#cwStatus').textContent()),'no missing-geometry refusal');
 }
 await page.locator('[data-step="1"]').click();
 const quick=await page.evaluate(()=>({card:!document.querySelector('#cwDesigner').hidden,open:document.querySelector('#designWorkspace').classList.contains('cw-quick-open'),
  label:document.querySelector('#cwQuickToggle').textContent,expanded:document.querySelector('#cwQuickToggle').getAttribute('aria-expanded')}));
 assert.deepEqual(quick,{card:true,open:true,label:'إخفاء التوليد السريع',expanded:'true'},'the designer card and the open section stay, the toggle true to them');
 await page.locator('#cwQuickToggle').click();
 assert.equal(await page.locator('#cwQuickToggle').textContent(),'التوليد السريع وتعديل الأرقام بنفسك (متقدم)');
 console.log('PASS designer journey at '+width+'px: designer-first start, confirmed run followed through its phases and a reload'
  +(width===1280?' (another device)':'')+', files listed, kept in our storage and the PDF downloaded from it, version imported, approved, designer 3D first from storage'+(width===1280?', then the approved ACS model built':''));
}

// Refusals keep the brief as written and leave nothing running.
async function refusals(page){
 await newProject(page,'حدود التصميم');
 const brief='مستودع تبريد على أرض ٤٠×٦٠ م مع رصيفي تحميل ومكتب إداري.';
 await page.locator('#cwBrief').fill(brief);
 const kept=async stage=>{
  assert.equal(await page.locator('#cwBrief').inputValue(),brief,stage+': the brief keeps its text');
  assert.equal(await page.locator('#cwJobProgress').isVisible(),false,stage+': nothing is left running');
  assert.equal(await page.locator('#cwDesignFull').isEnabled(),true,stage+': the owner can try again');
  assert.equal(await page.locator('#cwStatus').isVisible(),true);assert.equal(await page.locator('#cwStatus').getAttribute('role'),'alert');
  await bannerShows(page,await page.locator('#cwStatus').textContent());
  await page.locator('#cwToastClose').click();
 };
 // A run that reached its USD 10 budget before writing its building saves nothing.
 const head=(await workspaceState(page)).head;
 const started=await confirmDesign(page);
 assert.equal(started.status(),202);
 const {job}=await started.json();
 await designer('budget');
 const budget='بلغ المصمم حد تكلفة الجلسة قبل أن يكتب ملف المبنى، فلم تُحفظ نسخة جديدة. جرّب وصفًا أقصر أو قسّم المشروع إلى مراحل.';
 await statusHas(page,budget);
 // Live QA 2026-11-30: «لم تُحفظ نسخة جديدة» was said twice in this line; once now.
 assert.equal(await page.locator('#cwStatus').textContent(),budget+' نسخك السابقة كما هي.');
 await kept('budget');
 assert.equal((await workspaceState(page)).head,head,'budget: no version is saved');
 assert.ok((await sessions()).some(s=>s.job===job.id&&s.status==='idle'));
 // Start refusals: the server answers before any session opens. «place»: the
 // member's place in the money ledger's line, which the refusal names (FB-02).
 const refused=async(stage,code,message,place)=>{
  const count=(await sessions()).length;
  const response=await confirmDesign(page);
  const answer=await response.json();
  assert.equal(answer.error?.code,code,stage);
  // Audit BE-03: the refusal ends with the reference the server logged it under.
  const reference=answer.error?.request_id||response.headers()['x-request-id'];
  assert.match(reference||'',/^[A-Za-z0-9_-]{4,64}$/,stage+': the server names its reference');
  if(place){
   // The ledger's own words, as the server sends them; the page waits in line and
   // says so, then the member stops waiting and is told nothing started or was sent.
   assert.equal(response.status(),409,stage);
   assert.equal(answer.error?.message,message,stage+': the ledger says it word for word');
   await statusHas(page,IN_LINE(place));
   assert.equal(await page.locator('#cwStatus').textContent(),IN_LINE(place),stage+': the place in line');
   assert.equal((await sessions()).length,count,stage+': no session is opened while waiting');
   await page.getByRole('button',{name:'أوقف الانتظار'}).click();
   await statusHas(page,STOPPED_WAITING);
   assert.equal(await page.locator('#cwStatus').textContent(),STOPPED_WAITING+' (رقم المرجع: '+reference+')',stage);
  }else{
   await statusHas(page,message);
   const said=await page.locator('#cwStatus').textContent();
   assert.equal(said,message+SAVED_AS_IS+' (رقم المرجع: '+reference+')',stage);
  }
  assert.equal((await sessions()).length,count,stage+': no session is opened');
  await kept(stage);
 };
 // Open to every account: one design each in the trial (owner 2026-12-23; two
 // before it), and this account had more.
 await designer('access',{value:'everyone'});
 // An account held to the limit is told it, above the brief (audit G-02: it was on the card).
 await page.locator('#cwReload').click();await statusHas(page,'فتحنا آخر نسخة محفوظة');
 assert.ok((await page.locator('#cwTypeChips .cw-designer-time').textContent()).includes('مجاني في الفترة التجريبية: تصميم كامل واحد لكل حساب. بعد انتهاء الفترة التجريبية يصبح كل تصميم مدفوعًا بسعر نعلنه قبلها.'),'a limited account is told its two designs in the trial and that designs are paid after it (owner 2026-12-09)');
 await refused('per-account limit','DESIGNER_ACCOUNT_DAILY_LIMIT','لكل حساب تصميم كامل واحد مجانًا في الفترة التجريبية، واستخدمته. بعد انتهاء الفترة التجريبية يصبح كل تصميم مدفوعًا؛ وصفك محفوظ.');
 // Owner 2026-11-30: the site opened to everyone at 1000 designs a day. A limit of
 // 100 or more holds nobody in practice, so neither the card nor the confirmation
 // states a number; any other limit is said with its own number, refusal included.
 const time=()=>page.locator('#cwTypeChips .cw-designer-time').textContent();
 await designer('per_account',{value:1000});
 await page.locator('#cwReload').click();await statusHas(page,'فتحنا آخر نسخة محفوظة');
 assert.equal(await time(),'مجاني في الفترة التجريبية. بعد انتهاء الفترة التجريبية يصبح كل تصميم مدفوعًا بسعر نعلنه قبلها. يستغرق عادةً من 20 إلى 37 دقيقة ويستمر إن غادرت الصفحة: إن بقي التبويب مفتوحًا صار عنوانه «✓ اكتملت المهمة» عند الانتهاء، وإلا تجد التصميم في مشروعك عند عودتك.','no practical limit: no number; paid after the trial (owner 2026-12-09)');
 await page.locator('#cwDesignFull').click();await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
 const open=await page.locator('#cwPaidConfirmText').textContent();
 assert.ok(open.includes('وهو مجاني في الفترة التجريبية. بعد انتهاء الفترة التجريبية يصبح كل تصميم مدفوعًا')&&!open.includes('لكل حساب'),'nor in the confirmation, which says the design is paid after the trial: '+open);
 await page.locator('#cwCancelGenerate').click();await statusHas(page,'لم يبدأ التصميم');
 await designer('per_account',{value:1});
 await page.locator('#cwReload').click();await statusHas(page,'فتحنا آخر نسخة محفوظة');
 assert.ok((await time()).startsWith('مجاني في الفترة التجريبية: تصميم كامل واحد لكل حساب.'),'one is told as one: '+await time());
 await refused('one in the trial','DESIGNER_ACCOUNT_DAILY_LIMIT','لكل حساب تصميم كامل واحد مجانًا في الفترة التجريبية، واستخدمته. بعد انتهاء الفترة التجريبية يصبح كل تصميم مدفوعًا؛ وصفك محفوظ.');
 // ACS_DESIGNER_LIMIT_SINCE=24h restores the rolling day, and the page and the refusal say «يوميًا».
 await designer('limit_since',{value:'24h'});
 await page.locator('#cwReload').click();await statusHas(page,'فتحنا آخر نسخة محفوظة');
 assert.ok((await time()).startsWith('مجاني في الفترة التجريبية: تصميم كامل واحد لكل حساب يوميًا.'),'one a day is told as one: '+await time());
 await refused('one a day','DESIGNER_ACCOUNT_DAILY_LIMIT','لكل حساب تصميم كامل واحد يوميًا في الفترة التجريبية المجانية. يمكنك التصميم من جديد بعد 24 ساعة من تصميمك.');
 await designer('limit_since',{value:null});
 await designer('per_account',{value:5});
 await page.locator('#cwReload').click();await statusHas(page,'فتحنا آخر نسخة محفوظة');
 assert.ok((await time()).startsWith('مجاني في الفترة التجريبية: 5 تصاميم كاملة لكل حساب.'),await time());
 // Another account's spend fills the day's cap for every account but the owner's
 // and QA's (listed accounts are neither held to it nor counted in it). FB-02: the
 // day's designer spend is the money ledger's; a new design's first hold does not
 // fit, so the ledger refuses the start before any job or session, and puts the
 // member first in the designer's line.
 await designer('per_account',{value:99});
 await designer('spend_day');
 await refused('daily cap','SPEND_DAILY_CAP_REACHED','بلغ إنفاق اليوم على الذكاء الاصطناعي حدّه المسموح، فلم يبدأ الطلب ولم يُستخدم أي طلب. يتجدد الحد يوميًا الساعة 3 فجرًا بتوقيت السعودية؛ وصفك وعملك محفوظان. أنت رقم 1 في الانتظار لهذا النوع من الطلبات. أعد المحاولة بعد قليل، فقد يتحرر جزء من حد اليوم حين تنتهي الطلبات الجارية؛ ويبقى مكانك محفوظًا ما دمت تعيد المحاولة خلال دقيقتين.',1);
 await designer('clear_day');
 await designer('per_account',{value:null});
 await designer('access',{value:'listed'});
 // The provider refuses for its credit: the owner is told it is on ACS's side, not about any balance.
 await designer('refuse_start',{value:'credit'});
 await refused('provider credit','DESIGNER_PROVIDER_CREDIT','التصميم الكامل متوقف مؤقتًا لسبب تشغيلي من جهتنا، وقد أُبلغ فريق ACS. حاول لاحقًا.');
 await designer('refuse_start',{value:null});
 assert.equal(await fits(page),true,'refusals fit at phone width');
 console.log('PASS designer refusals at 393px: budget, two designs per account in the trial (or a day), the day\'s cap and the provider\'s credit each say so in Arabic and keep the brief');
}

// Live 2026-11-29: a paid hospital design ran 35-40 minutes and failed at save, too
// large for one revision. (Healthcare is closed during the trial, FB-01: the same
// failure is shown here for a large office block.) The page dropped its job id when it saw the failure, so
// the reopened project showed an empty brief, «مشروعك جاهز» and «لا يوجد مخطط بعد».
// The failure now comes from the server's state: reloaded on a browser that kept
// nothing, the page shows what failed, why, that nothing was saved, the way on,
// the brief it was given, and the designer's files, which are kept.
async function failureReopened(page){
 await newProject(page,'مبنى كبير');
 const brief='مبنى مكاتب من ستة أدوار على أرض ١٢٠×٩٠ م: مكاتب مفتوحة وقاعات اجتماعات وأرشيف ومواقف.';
 await page.locator('#cwBrief').fill(brief);
 const head=(await workspaceState(page)).head;
 const started=await confirmDesign(page);
 assert.equal(started.status(),202);
 const {job}=await started.json();
 await designer('oversize');
 await statusHas(page,'المبنى أكبر من حد الحفظ',60000);
 await page.locator('#cwLastFailure').waitFor({state:'visible'});
 assert.equal(await page.locator('#cwJobProgress').isVisible(),false,'nothing is left running');
 // Another device, or this one with its storage cleared: no job id, no brief draft.
 await page.evaluate(()=>{for(const key of Object.keys(localStorage))if(/^acs_(plan_job|brief_draft)/.test(key))localStorage.removeItem(key);});
 await page.reload();
 await statusHas(page,'لم يكتمل التصميم الكامل بالذكاء في آخر محاولة');
 const view=await workspaceState(page);
 assert.deepEqual([view.last_failed_job?.id,view.last_failed_job?.kind,view.last_failed_job?.error_code],
  [job.id,'design','DESIGNER_BUILDING_TOO_LARGE'],'the state names the last failed job');
 assert.equal(view.running_job,null);
 assert.equal(await page.locator('#cwStatus').getAttribute('role'),'alert');
 assert.ok(!(await page.locator('#cwStatus').textContent()).includes('مشروعك جاهز'),'not «ready» over a failure');
 await page.locator('#cwLastFailure').waitFor({state:'visible'});
 assert.match(await page.locator('#cwLastFailureTitle').textContent(),/^لم يكتمل التصميم الكامل بالذكاء/,'what failed');
 const reason=await page.locator('#cwLastFailureReason').textContent();
 for(const part of ['المبنى أكبر من حد الحفظ','قسّمه إلى مراحل'])assert.ok(reason.includes(part),'the reason says «'+part+'»: '+reason);
 // Live QA 2026-11-30: the reason promised «والتقرير» to a session that wrote none; the kept files are said from their list.
 assert.ok(!reason.includes('التقرير'),'the reason promises no file: '+reason);
 assert.equal(await page.locator('#cwLastFailureKept').textContent(),'لم تُحفظ نسخة، ولم يتغير شيء في مشروعك.','nothing was saved');
 assert.match(await page.locator('#cwLastFailureNext').textContent(),/^الخطوة التالية: .*المرحلة الأولى/,'the way on: a first phase');
 assert.equal(await page.locator('#cwBrief').inputValue(),brief,'the brief the design was given is back in the field');
 assert.equal(await page.locator('#cwVersionBadge').textContent(),'لا يوجد مخطط بعد');
 assert.equal((await workspaceState(page)).head,head,'no version was saved');
 // The paid files stay downloadable, kept in our own storage like a saved design's.
 // Named as in the design files list: the model's JSON is for the engineer view only (#262).
 await page.waitForFunction(()=>document.querySelectorAll('#cwLastFailureFiles button').length>=3,null,{timeout:30000});
 assert.deepEqual(await page.locator('#cwLastFailureFiles > .cw-actions > button').allTextContents(),['المخططات PDF','المجسم GLB','تقرير التصميم']);
 // Round 5 (2026-12-07): the data file the report names, in its own closed group, as in the design files list.
 assert.deepEqual(await page.locator('#cwLastFailureFiles details.cw-design-data:not([open]) button').allTextContents(),['ملف المبنى']);
 assert.equal(await page.locator('#cwLastFailureFiles .cw-last-failure-files-title').textContent(),'ملفات المصمم من هذه المحاولة محفوظة ومتاحة للتنزيل:');
 const folder=(await page.evaluate(()=>window.ACS.projectId))+'/'+job.id+'/';
 const stored=(await storedDesign(folder)).objects.filter(o=>o.key.startsWith(folder));
 assert.deepEqual(stored.map(o=>o.key.slice(folder.length)),
  ['file_bld0000001','file_glb0000001','file_pdf0000001','file_rep0000001','manifest.json'],'the failed design\'s files are kept');
 const downloaded=page.waitForEvent('download');
 await page.locator('#cwLastFailureFiles button').filter({hasText:'المخططات PDF'}).click();
 await sayConcept(page);
 const failed=await downloaded;
 assert.equal(fs.readFileSync(await failed.path()).toString('latin1'),'%PDF-1.7 plans','the PDF the designer wrote');
 assert.equal(failed.suggestedFilename(),'ACS-mbna-kbir-designer-plans.pdf','the project, and no version: none was saved (L3-15)');
 // The way on: back to the brief for a first phase.
 assert.equal(await page.locator('#cwLastFailureRetry').textContent(),'اكتب وصف المرحلة الأولى');
 await page.locator('#cwLastFailureRetry').click();
 assert.equal(await page.evaluate(()=>document.activeElement?.id),'cwBrief');
 assert.equal(await fits(page),true,'the failure card fits at phone width');
 console.log('PASS a failed design reopened at 393px on a browser that kept nothing: the failure, its reason, nothing saved, the way on, the kept brief and the designer\'s kept files');
}

// Live 2026-11-30 (job b6ae01a0): the provider's credit ran out 915 s into a run.
// The page said «لم يكتمل التصميم… يمكنك المحاولة مرة أخرى», «الخطوة التالية: راجع
// وصفك في خانة الوصف» and «صمّم مرة أخرى», its status line said «لم تُحفظ نسخة
// جديدة» twice, and /health had no alert. Now: on our side, the team alerted, not
// the owner's brief, the day's design not used, the drawings it wrote kept, and no
// banner over the card's own button at 393 px.
async function creditMidRun(page){
 await newProject(page,'نفد الرصيد أثناء التصميم');
 await page.locator('#cwBrief').fill(BRIEF);
 const started=await confirmDesign(page);
 assert.equal(started.status(),202);
 await designer('credit');
 await page.locator('#cwLastFailure').waitFor({state:'visible',timeout:60000});
 await statusHas(page,'من جهتنا');
 const reason=await page.locator('#cwLastFailureReason').textContent();
 assert.equal(reason,'التصميم الكامل متوقف مؤقتًا لسبب تشغيلي من جهتنا، وقد أُبلغ فريق ACS. حاول لاحقًا.');
 const next=await page.locator('#cwLastFailureNext').textContent();
 assert.ok(next.includes('لا يلزمك تغيير شيء')&&next.includes('لا تُحسب من تصاميم الفترة التجريبية'),next);
 assert.ok(!next.includes('راجع وصفك'),'never «راجع وصفك»: '+next);
 assert.equal(await page.locator('#cwLastFailureRetry').textContent(),'العودة إلى الوصف','never «صمّم مرة أخرى» for a stop on our side');
 const line=await page.locator('#cwStatus').textContent();
 assert.equal(line.split('لم تُحفظ').length-1,1,'said once: '+line);
 // The error banner never covers the card's own button (live QA 2026-11-30, 393 px).
 await page.waitForFunction(()=>{const box=document.querySelector('#cwToast');return box&&!box.hidden&&box.textContent.includes('من جهتنا');});
 const clear=await page.evaluate(()=>{const b=document.querySelector('#cwLastFailureRetry').getBoundingClientRect(),
  t=document.querySelector('#cwToast').getBoundingClientRect();return {button:b.bottom,banner:t.top,top:b.top};});
 assert.ok(clear.button<=clear.banner&&clear.top>=0,'the card\'s button sits whole above the banner: '+JSON.stringify(clear));
 await page.locator('#cwToastClose').click();
 // The drawings it wrote are listed, as the job said.
 await page.waitForFunction(()=>document.querySelectorAll('#cwLastFailureFiles button').length>=1,null,{timeout:30000});
 assert.deepEqual(await page.locator('#cwLastFailureFiles button').allTextContents(),['المخططات PDF']);
 const view=await workspaceState(page);
 assert.deepEqual([view.last_failed_job?.error_code,view.last_failed_job?.files],['DESIGNER_PROVIDER_CREDIT',true]);
 const health=await (await fetch(BACKEND+'/health')).json();
 assert.ok((health.alerts||[]).some(a=>a.code==='DESIGNER_PROVIDER_CREDIT'),'the operator is alerted on /health: '+JSON.stringify(health.alerts));
 await page.locator('#cwLastFailureRetry').click();
 assert.equal(await page.evaluate(()=>document.activeElement?.id),'cwBrief');
 await statusHas(page,'ولم يكن التوقف بسببه');
 assert.equal(await fits(page),true,'the card fits at phone width');
 console.log('PASS a design stopped mid-run by the provider\'s credit: ours, alerted on /health, the brief kept, its drawings listed, no «راجع وصفك», no «صمّم مرة أخرى», no banner over the card');
}

// Check the server independently of which acknowledgement boxes the page offers.
async function approvalAttempt(page,head,acknowledge=false){
 return page.evaluate(async({head,acknowledge})=>{
  const session=await window.ACS_AUTH.freshSession();
  try{await window.ACS_AUTH.acsFetchJSON('/v1/projects/'+window.ACS.projectId+'/plan/commands',
   {action:'approve',expected_head:head,confirmed:true,acknowledge_concept_only:true,...(acknowledge?{acknowledge_grader_unfinished:true}:{})},session.access_token);
   return {code:'approved'};}
  catch(e){return {code:e.code,message:e.message};}
 },{head,acknowledge});
}

// The same designer returns a villa with straight walls and a satisfied grader.
// A requested curved room still needs evidence: the version is a draft that says so, and is approved
// only with his own acknowledgement of exactly that (30 December 2026: a doubt never closes approval for good).
async function unverifiedDescription(page){
 mark('unverified description: submit');
 await newProject(page,'مجلس بواجهة خاصة');
 const brief='فيلا على أرض ٢٠×٣٠ م، مع مجلس بواجهة نصف دائرية';
 await page.locator('#cwBrief').fill(brief);
 const started=await confirmDesign(page);
 assert.equal(started.status(),202);
 assert.equal(started.request().postDataJSON().brief,brief,'the whole request reaches the designer');
 assert.ok(!started.request().postDataJSON().source_id);
 await designer('finish');
 await statusHas(page,'اكتمل التصميم الكامل وحُفظ كنسخة جديدة',60000);
 const status=await page.locator('#cwStatus').textContent();
 assert.match(status,/مسودة/);
 assert.ok(!status.includes('راجعه واعتمده'),'no plain invitation to approve the unproved draft');
 await page.locator('#cwReviewContent').waitFor({state:'visible'});
 const view=await workspaceState(page),reason=view.authority.grader?.reasons?.[0];
 assert.ok(reason&&status.includes(reason),'the saved status explains the doubt');
 assert.deepEqual([view.authority.grader.verdict,view.authority.grader.why],['unfinished','brief_review']);
 assert.equal(view.authority.can_approve_concept,true);
 assert.equal(view.brief_judgement.unproved,true);
 assert.ok(view.brief_judgement.demands.some(d=>d.words===brief&&d.state==='unseen'),'the unproven request remains visible');
 assert.equal(await page.locator('#cwNotDoneLead').textContent(),'ذكرتَ في وصفك ما لا يرسمه ACS بعد أو ما لم نتأكد منه. راجع هذه البنود قبل الاعتماد:');
 assert.match(await page.locator('#cwNotDoneList').textContent(),/نصف دائرية/);
 assert.match(await page.locator('#cwApprovalNote').textContent(),/مطابقة وصفك كاملًا لم تثبت.*لا يُعتمد إلا بإقرارك/);
 await page.locator('#cwGraderAckRow').waitFor({state:'visible'});
 assert.equal(await page.locator('#cwGraderWhy').textContent(),'لم تثبت مطابقة هذه النسخة لوصفك كاملًا:');
 assert.deepEqual(await page.locator('#cwGraderReasons li').allTextContents(),[reason]);
 assert.equal(await page.locator('#cwApprove').isDisabled(),true);
 mark('unverified description: approval refused without his acknowledgement');
 const refusal=await approvalAttempt(page,view.head,false);
 assert.equal(refusal.code,'GRADER_UNFINISHED_ACKNOWLEDGEMENT_REQUIRED');
 assert.ok(refusal.message.includes(reason),refusal.message);
 const after=await workspaceState(page);
 assert.equal(after.head,view.head);
 assert.equal(after.history.find(v=>v.revision_id===after.head)?.state,'DRAFT');
 mark('unverified description: approved with both boxes');
 await page.locator('#cwApproveConfirm').check();
 assert.equal(await page.locator('#cwApprove').isDisabled(),true,'the concept box alone does not approve it');
 await page.locator('#cwGraderAck').check();
 await page.waitForFunction(()=>!document.querySelector('#cwApprove').disabled);
 assert.equal((await approvalAttempt(page,view.head,true)).code,'approved');
 assert.equal((await workspaceState(page)).history.find(v=>v.revision_id===view.head)?.state,'APPROVED');
 console.log('PASS an unproved description stays a draft that says why, and is approved only with his own acknowledgement');
}

// Live QA 2026-11-29: the warehouse stopped at its budget before the grader
// finished, its report described an earlier iteration (E-6) and no section was
// delivered (E-12). The design is saved, and ACS says so plainly: when it is
// saved, above its files, and at the top of the report. The fake's plans.pdf is
// no PDF ACS can read, so whether it holds a section is told as unknown, not as
// «no section» (review 57).
const UNCONFIRMED_BUDGET='توقف المصمم عند حد تكلفة الجلسة قبل أن يكمل المقيّم المستقل مراجعته. التصميم محفوظ كما كتبه؛ راجعه مع تقرير المصمم ونتائج فحص ACS قبل الاعتماد.';
const SECTION_MISSING='تعذّر على ACS فحص ملف المخططات PDF، فلم يتحقق من وجود مقطع رأسي للمبنى فيه؛ افتح الملف للتأكد.';
async function filesDisagree(page,tmp){
 mark('files disagree: new project');
 await newProject(page,'تقرير لا يطابق');
 // A real uploaded drawing with no text brief retains the unfinished-grader
 // acknowledgement. It must never override the text-to-plan match gate.
 await attachDrawing(page,tmp);
 await page.locator('#cwTypeChips [data-type="villa"]').click();
 mark('files disagree: confirm the design');
 const started=await confirmDesign(page);
 assert.equal(started.status(),202);
 assert.ok(started.request().postDataJSON().source_id,'the uploaded drawing is the source');
 mark('files disagree: the stand-in finishes');
 await designer('finish',{stale:true});
 mark('files disagree: the saved design is said');
 await statusHas(page,'اكتمل التصميم الكامل وحُفظ كنسخة جديدة، وقبل اعتماده انتبه: ',60000);
 const said=await page.locator('#cwStatus').textContent();
 for(const part of [UNCONFIRMED_BUDGET,'تقرير المصمم لا يطابق التصميم المحفوظ في موضعين',SECTION_MISSING])
  assert.ok(said.includes(part),'the saved design says «'+part+'»: '+said);
 mark('files disagree: the notices above the files');
 await page.locator('#cwDesignFiles').waitFor({state:'visible'});
 await page.waitForFunction(()=>document.querySelectorAll('#cwDesignNotices li').length===3);
 const notes=await page.locator('#cwDesignNotices li').allTextContents();
 assert.deepEqual([notes[0],notes[2]],[UNCONFIRMED_BUDGET,SECTION_MISSING],'above the files: '+notes);
 assert.ok(notes[1].startsWith('تقرير المصمم لا يطابق التصميم المحفوظ في موضعين، مثل: ')&&notes[1].endsWith('المرجع هو التصميم المحفوظ، لا التقرير.'),notes[1]);
 assert.equal(await page.locator('#cwDesignNotices').getAttribute('role'),'note');
 assert.equal(await fits(page),true,'the notice fits at 393px');
 if(SHOTS){await page.locator('#cwDesignFiles').scrollIntoViewIfNeeded();await page.locator('#cwDesignFiles').screenshot({path:path.join(SHOTS,'design-notices-393.png')});}
 await page.locator('#cwDesignFileList details.cw-design-data summary').click();
 // The report opens with ACS's notice and each difference, then the designer's report as written.
 mark('files disagree: the report');
 await page.locator('#cwDesignFileList button').filter({hasText:'تقرير التصميم'}).click();
 await page.locator('#cwReportViewer').waitFor({state:'visible'});
 assert.deepEqual((await page.locator('#cwReportViewer .cw-report-body h3').allTextContents()).slice(0,4),['تنبيه من ACS قبل قراءة هذا التقرير','الفحوص','ما لم نفحصه لهذا النوع','تقرير التصميم'],'ACS\'s notice comes first, then its checks section (audit ENG-08), then what was not checked for this type (B1)');
 const items=await page.locator('#cwReportViewer li').allTextContents();
 for(const part of [UNCONFIRMED_BUDGET,'عدد الأدراج في التقرير 2، وفي التصميم المحفوظ 1.','يذكر التقرير «غرفة السينما»، ولا يوجد فراغ بهذا الاسم في التصميم المحفوظ.'])
  assert.ok(items.includes(part),'the report lists «'+part+'»: '+items);
 await page.locator('#cwReportViewer button').filter({hasText:'إغلاق التقرير'}).click();
 // Review 2026-12-01 (#2): a design the grader did not finish is approved only with the
 // owner's own «لم يكتمل التحقق الآلي», which the server checks whatever the page sends.
 mark('files disagree: the approval step');
 await page.locator('[data-step="3"]').click();
 await page.locator('#cwGraderAckRow').waitFor({state:'visible'});
 assert.equal(await page.locator('#cwGraderAckText').textContent(),'لم يكتمل التحقق الآلي');
 assert.deepEqual(await page.locator('#cwGraderReasons li').allTextContents(),[UNCONFIRMED_BUDGET],'the reason is listed');
 assert.ok((await page.locator('#cwApprovalNote').textContent()).includes('لم يكمل التحقق من هذا التصميم'));
 await page.locator('#cwApproveConfirm').check();
 assert.equal(await page.locator('#cwApprove').isDisabled(),true,'the concept box alone does not approve it');
 mark('files disagree: approval refused by the server without the acknowledgement');
 const legacy=await workspaceState(page);
 assert.equal(legacy.authority.grader.why,'budget');
 const refused=await approvalAttempt(page,legacy.head);
 assert.equal(refused.code,'GRADER_UNFINISHED_ACKNOWLEDGEMENT_REQUIRED');
 assert.ok(refused.message.includes('«لم يكتمل التحقق الآلي»'),refused.message);
 await page.locator('#cwGraderAck').check();
 assert.equal(await page.locator('#cwApprove').isDisabled(),false,'both boxes ticked, approval opens');
 if(SHOTS){await page.locator('.cw-approve-card').scrollIntoViewIfNeeded();await page.locator('.cw-approve-card').screenshot({path:path.join(SHOTS,'grader-acknowledgement-393.png')});}
 mark('files disagree: approved with the acknowledgement');
 const approve=page.waitForRequest(request=>request.url().endsWith('/plan/commands')&&request.postDataJSON()?.action==='approve');
 await page.locator('#cwApprove').click();
 assert.equal((await approve).postDataJSON().acknowledge_grader_unfinished,true);
 mark('files disagree: the approved version');
 await page.locator('#cwShow3D').waitFor({state:'visible'});
 const approved=await workspaceState(page);
 assert.equal(approved.history.find(v=>v.revision_id===approved.head)?.state,'APPROVED');
 assert.equal(await page.locator('#cwGraderAckRow').isVisible(),false,'an approved version asks nothing more');
 assert.equal(await fits(page),true,'the approval card fits at 393px');
 console.log('PASS a design whose files disagree at 393px: saved, and the grader\'s missing review, the report\'s differences and the missing section said when saved, above the files and atop the report; approved only with «لم يكتمل التحقق الآلي», checked by the server');
}

// Owner 2026-11-29: with «عندي مخطط جاهز أرفعه» the designer was sent only the
// brief, and a generic villa came out instead of his plan. The saved drawing now
// goes into the session, and the task holds the design to it.
async function attachDrawing(page,tmp){
 await page.locator('#cwStartMode').selectOption('upload');
 assert.equal(await page.locator('#cwDesignFull').textContent(),'صمّم المشروع من مخططي المرفوع');
 const plan=path.join(tmp,'villa_plan.png');
 require('node:child_process').execFileSync(process.env.PYTHON||'python',['-c',`import sys
from PIL import Image, ImageDraw
im=Image.new('RGB',(1000,1440),(255,255,255)); g=ImageDraw.Draw(im)
g.rectangle([20,20,980,1420],outline=(0,0,0),width=8)
for x0,y0,x1,y1 in ((80,200,560,620),(560,200,960,620),(170,640,610,980),(80,1000,600,1400)):
  g.rectangle([x0,y0,x1,y1],outline=(0,0,0),width=8)
g.rectangle([240,700,550,920],fill=(90,160,230))
im.save(sys.argv[1])`,plan]);
 await page.locator('#cwPlanFile').setInputFiles(plan);
 await page.locator('#cwSaveSource').waitFor({state:'visible'});
 await page.waitForFunction(()=>!document.querySelector('#cwSaveSource').disabled,null,{timeout:30000});
 await page.locator('#cwSaveSource').click();
 await page.waitForFunction(()=>document.querySelector('#cwSourceStatus')?.textContent.includes('حُفظ الأصل'),null,{timeout:30000});
 await page.locator('#cwSourceScale').selectOption('written');
 await page.locator('#cwSourceNorth').selectOption('right');
 await page.locator('#cwSourceMode').selectOption('complete');
}
async function uploadedPlan(page,tmp){
 await newProject(page,'من مخططي');
 await attachDrawing(page,tmp);
 // Live QA 2026-12-11: one picture of both floors, with «عدد الأدوار» 2 (the smart reading fills it
 // from «دورين»), went nowhere: «التالي» and this button both wanted a different page per floor.
 // The designer reads every floor one drawing shows; «التالي» (one read per page) says so.
 await page.evaluate(()=>{const f=document.querySelector('#cwLevels');f.value='2';f.dispatchEvent(new Event('input',{bubbles:true}));});
 await page.locator('#cwFloorMap').waitFor({state:'visible'});
 const button=await page.locator('#cwDesignFull').textContent(),whole='وإن كانت الأدوار كلها في صورة واحدة فاضغط «'+button+'»: يقرأ المصمم الأدوار كلها منها.';
 assert.equal(await page.locator('#cwFloorWhole').textContent(),whole,'the floor map names the button that reads one picture whole');
 assert.equal(await page.locator('#cwFloorWhole').isVisible(),true);
 await page.evaluate(()=>document.querySelector('#cwBriefForm').requestSubmit());
 await statusHas(page,'اختر مخطط الدور الأرضي في «أي مخطط لكل دور؟» قبل المتابعة. '+whole);
 const count=(await sessions()).length;
 // FB-01 re-review: an uploaded plan names its type first, from «ما نوع مبناك؟», before
 // anything is confirmed, paid or sent; the chip adds no example words over the drawing.
 await page.locator('#cwDesignFull').click();
 await statusHas(page,UPLOAD_TYPE);
 assert.equal(await page.locator('#cwPaidConfirm').isVisible(),false,'no type: nothing to confirm');
 assert.equal((await sessions()).length,count,'no type: no design starts');
 await page.locator('#cwTypeChips [data-type="villa"]').click();
 assert.equal(await page.locator('#cwBrief').inputValue(),'','the villa chip writes no example over the uploaded plan');
 const levels=v=>page.evaluate(v=>{const f=document.querySelector('#cwLevels');f.value=v;f.dispatchEvent(new Event('input',{bubbles:true}));},v);
 await levels('');
 await page.locator('#cwDesignFull').click();
 await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
 assert.equal(await page.locator('#cwPaidConfirmTitle').textContent(),'تصميم كامل من مخططك المرفوع؟');
 assert.ok((await page.locator('#cwPaidConfirmText').textContent()).includes('يفتح المصمم مخططك المرفوع نفسه'));
 assert.equal(await page.locator('#cwPaidConfirmHeld').isVisible(),false,'a drawing without a description or a box he filled: no list');
 await page.locator('#cwCancelGenerate').click();
 await statusHas(page,'لم يبدأ التصميم. مخططك المرفوع محفوظ في مشروعك.');
 // The floors he typed beside the drawing travel with it, and are said before he starts (audit 25 Dec 2026).
 await levels('2');
 await page.locator('#cwDesignFull').click();
 await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
 assert.match(await page.locator('#cwPaidConfirmHeld').innerText(),/عدد الأدوار: 2/,'the floors he typed are listed');
 const answer=page.waitForResponse(response=>isWorkspace(response.request(),'design'));
 await page.locator('#cwConfirmGenerate').click();
 const started=await answer;
 assert.equal(started.status(),202,'the design from the saved plan starts');
 const sent=started.request().postDataJSON();
 assert.equal(sent.brief,'صمّم المبنى كما في مخططي المرفوع.\nعدد الأدوار: 2','no description: the drawing is the request, with the floors he typed');
 assert.deepEqual(sent.requirements.map(r=>[r.metric,r.expected,r.source_id]),[['level_count',2,'brief:form']]);
 assert.ok(sent.source_id,'the saved plan is sent with the start');
 assert.equal(sent.building_type,'villa','the chosen type is sent with the start');
 assert.deepEqual([sent.source_mode,sent.source_read],['complete',{scale:{kind:'written'},north:'right'}],'one picture for two floors goes whole, no page per floor');
 const opened=(await sessions()).slice(count);
 assert.equal(opened.length,1,'one session');
 assert.equal(opened[0].plans.length,1,'the drawing is mounted in the session');
 assert.match(opened[0].plans[0],/^\/owner_plan\/owner_plan_[0-9a-f]{16}\.png$/);
 assert.equal(opened[0].plan_task,true,'the task holds the design to the drawing');
 // End the run so the project can be deleted next.
 await designer('budget');
 await statusHas(page,'بلغ المصمم حد تكلفة الجلسة');
 console.log('PASS a design from an uploaded plan at 393px: the saved drawing goes into the session with the task to transcribe it');
}

// Audit DB-01: the owner deletes a project, then the account, from «⋯». Each
// button stays disabled until its confirmation; the last case, as it ends the account.
async function deletion(page){
 const name=await page.locator('#cwProject option:checked').textContent();
 const before=await page.locator('#cwProject option').count();
 await page.locator('#cwSettingsToggle').click();
 await page.locator('#cwSettings').waitFor({state:'visible'});
 assert.equal(await page.locator('#cwDeleteProjectName').textContent(),'«'+name+'»');
 assert.equal(await page.locator('#cwDeleteProject').isDisabled(),true,'project deletion waits for its checkbox');
 assert.equal(await page.locator('#cwDeleteAccount').isDisabled(),true,'account deletion waits for its word');
 assert.equal(await fits(page),true,'the settings card fits');
 // Audit UXAD-09: the owner renames the open project from the same card.
 assert.equal(await page.locator('#cwRenameName').inputValue(),name.split(' · ')[0],'the name field starts with the project name');
 await page.locator('#cwRenameName').fill('فيلا العائلة');
 await page.locator('#cwRenameProject').click();
 await statusHas(page,'تغيّر اسم المشروع إلى «فيلا العائلة».');
 const renamed=await page.locator('#cwProject option:checked').textContent();
 assert.ok(renamed.startsWith('فيلا العائلة'),'the picker shows the new name: '+renamed);
 assert.equal(await page.locator('#cwDeleteProjectName').textContent(),'«فيلا العائلة»','the deletion names the project as it is now called');
 assert.equal(await fits(page),true,'the settings card still fits');
 console.log('PASS a project renamed at 393px from its settings: the picker and the deletion card take the new name');
 await page.locator('#cwDeleteProjectConfirm').check();
 await Promise.all([page.waitForEvent('framenavigated',frame=>frame===page.mainFrame()),page.locator('#cwDeleteProject').click()]);
 // QA 2026-11-29: the next project opened with no word of the deletion.
 await statusHas(page,'حُذف المشروع «'+renamed+'» نهائيًا');
 await page.waitForFunction(()=>{const box=document.querySelector('#cwToast');return !box.hidden&&box.textContent.includes('أنت الآن في مشروع «');});
 const left=await page.locator('#cwProject option').allTextContents();
 assert.equal(left.length,before-1);assert.ok(!left.includes(renamed),'the deleted project is gone from the list');
 await page.locator('#cwSettingsToggle').click();
 await page.locator('#cwDeleteAccountWord').fill('احذف');
 assert.equal(await page.locator('#cwDeleteAccount').isDisabled(),true,'only the exact word arms it');
 await page.locator('#cwDeleteAccountWord').fill('حذف');
 await Promise.all([page.waitForURL(url=>url.searchParams.get('signin')==='1'),page.locator('#cwDeleteAccount').click()]);
 await page.waitForFunction(()=>document.body.textContent.includes('حُذف حسابك وكل مشاريعه وملفاتها نهائيًا.'),null,{timeout:30000});
 assert.equal(await page.evaluate(()=>localStorage.getItem('acs_supabase_session_v1')),null,'the session is gone from the device');
 assert.deepEqual((await designObjects()).objects,[],'the designer files of every project went with them (audit DB-02)');
 console.log('PASS project and account deletion at 393px: each waits for its confirmation, the project leaves the list, the account ends at sign-in');
}

(async()=>{
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'acs-designer-ui-'));
 const child=spawn(process.env.PYTHON||'python',['tests/remediation/connected_workspace_browser_server.py','--port',String(PORT),'--database',path.join(tmp,'plans.sqlite3'),'--designer'],{cwd:ROOT,stdio:['ignore','pipe','pipe'],
  // One server answers every case of this journey from one address: the hourly
  // generation limit (8 by default, acs_rate_limit) is raised so the cases, not the
  // limiter, decide each start; the limiter has its own tests.
  env:{...process.env,ACS_RL_GEN_HOUR:'40'}});
 let backendLog='';const appendBackend=b=>{backendLog=(backendLog+String(b)).slice(-12000);};
 child.stdout.on('data',appendBackend);child.stderr.on('data',appendBackend);
 let browser,activePage,activeCase,pageCrashed='';
 const networkEvents=[],pageErrors=[];
 const recordNetwork=event=>{networkEvents.push(event);if(networkEvents.length>36)networkEvents.shift();};
 try{
  let ready=false;for(let i=0;i<60;i++){try{if((await fetch(BACKEND+'/health')).ok){ready=true;break;}}catch(e){}await delay(250);}
  assert.ok(ready,'fixture backend did not start: '+backendLog);
  // The designer's model needs WebGL: software rendering, as in the designer viewer test.
  browser=await PW.launch({headless:true,args:['--no-sandbox','--enable-unsafe-swiftshader']});
  for(const {width,refuse} of [{width:393},{width:1280},{width:393,refuse:true}]){
   const context=await browser.newContext({viewport:{width,height:900},acceptDownloads:true}),page=await context.newPage();
   activePage=page;activeCase={width,refusals:!!refuse};networkEvents.length=0;pageErrors.length=0;
   const actions=[],errors=[];
   page.on('pageerror',e=>{errors.push(e.message);pageErrors.push(e.message.slice(0,1000));if(pageErrors.length>12)pageErrors.shift();});
   page.on('crash',()=>{pageCrashed=step||'before the first step';});
   // A poll still in flight when the case closes its context gets 'Fetch response
   // has been disposed': teardown, not product behaviour. Any other routing error
   // is recorded and fails the case.
   let closing=false;const routeErrors=[];
   const handleRoute=async route=>{
    const request=route.request(),url=new URL(request.url());
    if(url.hostname==='acs-engine.onrender.com'){
     const body=request.method()==='POST'&&url.pathname.endsWith('/workspace')?request.postDataJSON():null;
     if(body)actions.push(body.action);
     const response=await route.fetch({url:BACKEND+url.pathname+url.search});
     if(body){
      const receipt={action:body.action,status:response.status()};
      try{const reply=await response.json();receipt.error_code=reply.error?.code;receipt.head=reply.head;if(reply.job){receipt.job={};for(const key of ['id','state','phase','kind','revision_id','error_code'])receipt.job[key]=reply.job[key];}}catch(e){receipt.invalid_json=true;}
      recordNetwork(receipt);
     }
     return route.fulfill({response});
    }
    if(url.origin!==ORIGIN)return route.abort();
    // «عرض المجسّم» opens the version in the studio on this page where it can run (the member
    // studio, test_member_studio_open_browser.cjs). Its files are left unreachable here, so the
    // press shows the account's 3D viewer this suite checks, as it does where the studio cannot run.
    if(url.pathname==='/app/core/stairs.mjs')return route.abort('failed');
    const f=path.resolve(PUB,'.'+(url.pathname==='/'?'/index.html':url.pathname));
    if(!f.startsWith(PUB+path.sep)||!fs.existsSync(f)||!fs.statSync(f).isFile())return route.fulfill({status:404,body:''});
    return route.fulfill({status:200,headers:{'content-type':MIME[path.extname(f)]||'application/octet-stream','content-security-policy':CSP,'x-content-type-options':'nosniff'},body:fs.readFileSync(f)});
   };
   await page.route('**/*',async route=>{
    try{return await handleRoute(route);}
    catch(error){
     if(closing||page.isClosed())return;
     routeErrors.push(String(error?.message||error).slice(0,500));
     try{await route.abort('failed');}catch(_){}
    }
   });
   await signIn(page);
   const cases=refuse?[['refusals',()=>refusals(page)],['failure reopened',()=>failureReopened(page)],['credit mid-run',()=>creditMidRun(page)],
    ['unverified description',()=>unverifiedDescription(page)],['files disagree',()=>filesDisagree(page,tmp)],['uploaded plan',()=>uploadedPlan(page,tmp)],['deletion',()=>deletion(page)]]
    :[['examples '+width,()=>examples(page,width)],['journey '+width,()=>journey(page,width,actions)]];
   for(const [label,run] of cases)await inTime(label,run);
   assert.deepEqual(errors,[],'no page errors');
   assert.deepEqual(routeErrors,[],'request routing failed during the case');
   closing=true;await context.close();
  }
 }catch(error){
  // Preserve the original assertion/timeout. Diagnostics are bounded and hold only
  // this synthetic fixture's state, never auth data or a provider payload.
  const evidence={case:activeCase,step,page_crashed_at:pageCrashed,network:networkEvents,page_errors:pageErrors,
   backend_process:{exit_code:child.exitCode,signal:child.signalCode},backend_log:backendLog};
  if(activePage&&!activePage.isClosed()){
   let timer;
   try{evidence.ui=await Promise.race([activePage.evaluate(()=>({
    status:document.querySelector('#cwStatus')?.textContent,
    busy:document.querySelector('#designWorkspace')?.getAttribute('aria-busy'),
    active_step:document.querySelector('[data-step][aria-current]')?.dataset.step,
    designer_hidden:document.querySelector('#cwDesigner')?.hidden,
    review_hidden:document.querySelector('#cwReviewContent')?.hidden,
    revision:document.querySelector('#cwRevision')?.value,
    job_phase:document.querySelector('#cwJobProgress')?.dataset.phase,
    job_hidden:document.querySelector('#cwJobProgress')?.hidden,
    heartbeat:document.querySelector('#cwJobHeartbeat')?.textContent,
    design_files:[...document.querySelectorAll('#cwDesignFileList button')].map(b=>b.textContent)
   })),new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error('UI diagnostic timeout')),2000);})]);}
   catch(e){evidence.ui_error=e.message;}finally{clearTimeout(timer);}
  }
  try{const response=await fetch(BACKEND+'/test-diagnostics',{signal:AbortSignal.timeout(2000)});evidence.backend=await response.json();}
  catch(e){evidence.backend_error=e.message;}
  const logDir=path.join(ROOT,'logs');fs.mkdirSync(logDir,{recursive:true});
  fs.writeFileSync(path.join(logDir,'designer-journey-failure.json'),JSON.stringify(evidence,null,2));
  console.error('DESIGNER JOURNEY FAILURE DIAGNOSTICS '+JSON.stringify(evidence));
  if(activePage&&!activePage.isClosed())try{await activePage.screenshot({path:path.join(logDir,'designer-journey-failure.png'),fullPage:true,timeout:5000});}catch(e){console.error('Designer journey failure screenshot unavailable: '+e.message);}
  throw error;
 }finally{
  // A page that stopped answering can hold the browser's close and the server's own
  // shutdown: both are bounded, so the failure above ends the run.
  if(browser)await Promise.race([browser.close().catch(()=>{}),delay(15000)]);
  child.kill('SIGTERM');
  if(child.exitCode===null&&child.signalCode===null)await Promise.race([new Promise(r=>child.once('exit',r)),delay(5000)]);
  if(child.exitCode===null&&child.signalCode===null)child.kill('SIGKILL');
  fs.rmSync(tmp,{recursive:true,force:true});
 }
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>{setTimeout(()=>process.exit(process.exitCode||0),5000).unref();});
