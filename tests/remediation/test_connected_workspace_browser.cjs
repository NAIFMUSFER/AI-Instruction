'use strict';
// Actual shipped UI + actual workspace routes, with a controlled CI-only identity
// and provider. The backend lifecycle is also tested independently in Python.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {spawn,execFileSync}=require('node:child_process');
const {createHash}=require('node:crypto');
const PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(ROOT,'netlify.toml'),'utf8'))[1];
// Sign-in works only on the official site's origin (any other is a preview copy).
const ORIGIN=/OFFICIAL_ORIGIN\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(PUB,'app','boot','api-base.js'),'utf8'))[1];
const MIME={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json'};
const delay=ms=>new Promise(r=>setTimeout(r,ms));
const SHOTS=process.env.ACS_WORKSPACE_UI_SHOTS||'';
// Read the actual authorized workspace state, independently of visible button labels.
async function workspaceState(page){return page.evaluate(async()=>{const session=await window.ACS_AUTH.freshSession();return window.ACS_AUTH.acsFetchJSON('/v1/projects/'+window.ACS.projectId+'/workspace',{action:'state'},session.access_token);});}
const roofRows=view=>JSON.parse(view.review_packet.payload_json).projections.filter(p=>p.level_kind==='roof');
const revisionState=(view,id=view.head)=>view.history.find(row=>row.revision_id===id)?.state;
function assertConceptApproval(view,stage){
 const blockers=(view.review_findings||[]).slice(0,16).map(issue=>{
  const requirement=view.requirements?.find(row=>row.id===issue.requirement_id);
  return {code:issue.code,requirement_id:issue.requirement_id,metric:requirement?.metric,expected:requirement?.expected};
 });
 assert.equal(view.authority?.can_approve_concept,true,stage+' must satisfy the actual canonical review: '+JSON.stringify(blockers));
}

// The review keeps engineer tools (roof toggle, restore, compare, nested locks)
// and the room list folded; tests open them the way an owner would.
async function openReviewTools(page){await page.evaluate(()=>{for(const id of ['cwMore','cwSpacesBox'])document.getElementById(id).open=true;});}

// Every generation is a paid, multi-minute run and is confirmed in a dialog first.
async function confirmPaidGeneration(page){
 await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
 await page.locator('#cwConfirmGenerate').click();
}

async function newProject(page,name){
 await page.locator('#cwNewProject').click();
 await page.locator('#cwProjectName').fill(name);
 await Promise.all([page.waitForEvent('framenavigated',frame=>frame===page.mainFrame()),page.locator('#cwNewProjectForm button[type=submit]').click()]);
 await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('مشروعك جاهز'));
 assert.equal(await page.locator('#cwProject option:checked').textContent(),name);
}

// Launch goal «الكلام» (2026-12-09): a stand-in for the browser's speech recognition, so the
// microphone button can be pressed and words «heard» (window.__acsVoice.say / end).
function fakeRecognition(){
 class FakeRecognition{constructor(){window.__acsVoice.last=this;window.__acsVoice.made++;}start(){this.started=true;}stop(){this.onend?.();}}
 window.__acsVoice={made:0,last:null,
  say(text,final){const result=[{transcript:text}];result.isFinal=final;this.last?.onresult?.({results:[result]});},
  fail(code){this.last?.onerror?.({error:code});},end(){this.last?.onend?.();}};
 // Chromium has its own (prefixed and, lately, plain): both names are the stand-in here
 window.SpeechRecognition=FakeRecognition;window.webkitSpeechRecognition=FakeRecognition;
}
async function verifyDictation(page){
 const brief=page.locator('#cwBrief'),voice=page.locator('#cwBriefVoice'),note=page.locator('#cwBriefVoiceNote');
 assert.equal(await page.locator('#cwChatVoice').count(),1,'the written edit has its microphone too');
 assert.equal(await voice.textContent(),'تكلّم بدل الكتابة');
 assert.match(await note.textContent(),/ولا يصلنا صوتك/,'before the first press it says where the voice goes');
 await voice.click();
 assert.equal(await voice.getAttribute('data-state'),'listening');
 assert.equal(await voice.getAttribute('aria-pressed'),null);
 assert.match(await note.textContent(),/أستمع/);
 assert.equal(await page.evaluate(()=>window.__acsVoice.last.lang),'ar-SA');
 await page.evaluate(()=>window.__acsVoice.say('فيلا من دورين',false));
 assert.equal(await brief.inputValue(),'فيلا من دورين','what is being heard shows as it is said');
 await page.evaluate(()=>{window.__acsVoice.say('فيلا من دورين على أرض ٢٠ في ٣٠',true);window.__acsVoice.end();});
 assert.equal(await brief.inputValue(),'فيلا من دورين على أرض ٢٠ في ٣٠');
 assert.equal(await voice.getAttribute('data-state'),'idle');
 assert.equal(await note.textContent(),'أُضيف كلامك إلى النص. راجعه وعدّل ما تحتاج.');
 // typing while listening ends the listening and keeps what was typed
 await voice.click();
 await page.evaluate(()=>window.__acsVoice.say('كلام',false));
 await brief.fill('نص كتبته بيدي');
 assert.equal(await voice.getAttribute('data-state'),'idle');
 await page.evaluate(()=>{window.__acsVoice.say('كلام متأخر',true);window.__acsVoice.end();});
 assert.equal(await brief.inputValue(),'نص كتبته بيدي','what was typed is never overwritten');
 assert.match(await note.textContent(),/وبقي كما هو/);
 await brief.fill('فيلا من دورين على أرض ٢٠ في ٣٠');
 // a refused microphone is said plainly, and the text already there stays
 await voice.click();
 await page.evaluate(()=>{window.__acsVoice.fail('not-allowed');window.__acsVoice.end();});
 assert.equal(await brief.inputValue(),'فيلا من دورين على أرض ٢٠ في ٣٠');
 assert.match(await note.textContent(),/لم يُسمح باستعمال الميكروفون/);
 await brief.fill('');
}

async function verifyPromptStarters(page,port,width){
 await newProject(page,'تجربة وصف قابل للتعديل '+width);
 const brief=page.locator('#cwBrief'),start=id=>page.locator('[data-brief-starter="'+id+'"]');
 const generationCount=async()=>(await (await fetch('http://127.0.0.1:'+port+'/test-stats')).json()).generation;
 const initialCount=await generationCount();
 assert.equal(await brief.inputValue(),'','a new account project starts without another project’s draft');
 await verifyDictation(page);
 // Without the AI designer only the examples the quick generator makes are offered,
 // six at a time; «المزيد من الأمثلة» opens the rest in place (owner 2026-11-30).
 const offered=()=>page.locator('#cwBriefStarters [data-brief-starter]').evaluateAll(b=>b.filter(n=>!n.hidden).map(n=>n.dataset.briefStarter));
 assert.deepEqual(await offered(),['apartments','poolvilla','foodstore','villa','courtyard','coldstore','custom']);
 assert.equal(await page.locator('#cwMoreStarters').textContent(),'المزيد من الأمثلة (2)');
 for(const id of ['clinic','offices','showroom','istiraha','workshop'])assert.equal(await start(id).count(),0,id+' is the designer\'s alone');
 await start('apartments').click();
 assert.equal(await page.locator('#cwWidth').inputValue(),'20');
 assert.equal(await page.locator('#cwLevels').inputValue(),'3');
 assert.equal(await page.locator('#cwUnits').inputValue(),'2');
 assert.equal(await page.locator('#cwUnitsScope').inputValue(),'per_level');
 const apartmentEdit=(await brief.inputValue()).replace('عرض الأرض 20 متر','عرض الأرض 22 متر')+'\nأبغى مجلسًا قريبًا من المدخل.';
 await brief.fill(apartmentEdit);
 assert.equal(await page.locator('#cwWidth').inputValue(),'22','edited template dimensions should follow my words');
 await start('courtyard').click();
 await page.locator('#cwKeepBrief').click();
 assert.equal(await brief.inputValue(),apartmentEdit,'keeping my edits must preserve the draft');
 await start('custom').click();
 assert.equal(await brief.inputValue(),apartmentEdit);
 assert.ok(await brief.evaluate(el=>el===document.activeElement),'custom writing must focus my text');
 await start('courtyard').click();
 await page.locator('#cwReplaceBrief').click();
 assert.notEqual(await brief.inputValue(),apartmentEdit);
 assert.equal(await page.locator('#cwDepth').inputValue(),'28');
 await page.locator('#cwDepth').fill('30');
 await brief.fill((await brief.inputValue()).replace('عمق الأرض 28 متر','عمق الأرض 31 متر'));
 assert.equal(await page.locator('#cwDepth').inputValue(),'30','manually entered values must not be overwritten by later edits');
 await page.locator('#cwDepth').fill('');
 assert.equal(await page.locator('#cwType').inputValue(),'residential');
 await page.locator('#cwMoreStarters').click();
 assert.equal(await page.locator('#cwMoreStarters').getAttribute('aria-expanded'),'true');
 await start(width===393?'distribution':'storage').click();
 await page.locator('#cwReplaceBrief').click();
 assert.equal(await page.locator('#cwType').inputValue(),'warehouse','a warehouse example sets its project type');
 // B6: «سقف جملون» is not drawn yet; it is said before the run and pinned on the result.
 const edited=await brief.inputValue()+'\nأبغى فصل مسار دخول الموظفين عن باب التحميل، وسقف جملون.';
 const GABLE='«سقف جملون»: يُرسم السقف مستويًا — السقف المائل أو الجملون غير مدعوم بعد';
 await brief.fill(edited);
 await page.reload();
 await brief.waitFor({state:'visible'});
 assert.equal(await brief.inputValue(),edited,'the chosen and edited prompt must survive a reload');
 assert.equal(await page.locator('#cwConfirmed').isChecked(),false);
 assert.equal(await generationCount(),initialCount,'choosing, editing and restoring a prompt must not generate');
 await page.locator('#cwConfirmed').check();
 await page.locator('#cwBriefForm button[type=submit]').click();
 await page.locator('[data-option="A"]').click();
 // FB-06 (D1-12): the server's reading of the brief is asked first (design_rows), then the dialog opens.
 await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
 const dialogText=await page.locator('#cwPaidConfirmText').textContent();
 // Rule 5 (live QA 2026-12-02): the cost said one way everywhere: AI requests, free in the trial; never the unexplained «الرصيد».
 assert.ok(dialogText.includes('من ثلاث إلى عشر دقائق')&&dialogText.includes('التكلفة: حتى 12 طلبًا للذكاء الاصطناعي، مجانًا في الفترة التجريبية')&&!dialogText.includes('رصيد'),'the paid confirmation states the time and the cost: '+dialogText);
 assert.equal(await page.locator('#cwPaidConfirmNotDoneLead').textContent(),'في طلبك ما لا نرسمه بعد (1)، وننفّذ الباقي. لا يمنعك هذا من اعتماد التصميم، ويمكنك تعديل طلبك قبل البدء:');
 assert.deepEqual(await page.locator('#cwPaidConfirmNotDoneList li').allTextContents(),[GABLE],'the quick generator says it before the run');
 assert.equal(await page.locator('#cwEditRequest').isVisible(),true);
 await page.locator('#cwCancelGenerate').click();
 await page.waitForFunction(()=>document.querySelector('#designWorkspace').getAttribute('aria-busy')==='false');
 assert.equal(await generationCount(),initialCount,'cancelling the confirmation starts no generation');
 assert.ok((await page.locator('#cwStatus').textContent()).includes('لم يبدأ التوليد'));
 const response=page.waitForResponse(r=>r.url().endsWith('/workspace')&&r.request().method()==='POST'&&r.request().postDataJSON()?.action==='generate');
 await page.locator('[data-option="A"]').click();await confirmPaidGeneration(page);
 const admitted=await response;
 assert.ok(admitted.ok(),'the account generation request must be admitted');
 const submitted=admitted.request().postDataJSON().brief;
 assert.equal(submitted.split('\n\nنوع المشروع:')[0],edited,'generation must submit the exact edited text');
 await page.locator('#cwReviewContent').waitFor({state:'visible',timeout:45000});
 assert.equal((await workspaceState(page)).brief,submitted,'the real workspace route must save the exact admitted brief');
 assert.equal(await generationCount(),initialCount+1,'explicit generation invokes the controlled provider once');
 await page.locator('#cwNotDone').waitFor({state:'visible'});
 assert.equal(await page.locator('#cwNotDoneTitle').textContent(),'ما لم ننفّذه من طلبك بعد');
 assert.deepEqual(await page.locator('#cwNotDoneList li').allTextContents(),[GABLE],'and pins it on the result');
 assert.deepEqual((await workspaceState(page)).not_done,[{label:'سقف جملون',shown:GABLE.split('»: ')[1]}]);
 if(width===393&&SHOTS){fs.mkdirSync(SHOTS,{recursive:true});await page.locator('#cwNotDone').screenshot({path:path.join(SHOTS,'not-done-result-393.png')});}
 console.log('PASS signed-in editable prompt choices at '+width+'px: edited text saved by the workspace, one controlled provider call, «سقف جملون» said before and after');
}

// Owner 2026-12-09: «المشاريع الأمثلة تأخذ تصميم جديد واستخدام الذكاء برصيد، والمفروض تكون جاهزة».
// An example with a ready design (the CI server keeps «فيلا عائلية» and «عمارة بفناء داخلي»)
// opens it as V1: no provider call. In a project with a design it opens in a new project.
async function verifyReadyExamples(page,port,width){
 await newProject(page,'أمثلة جاهزة '+width);
 const brief=page.locator('#cwBrief'),chip=id=>page.locator('[data-brief-starter="'+id+'"]');
 const note=page.locator('#cwStarterReady'),open=page.locator('#cwOpenReady');
 const generationCount=async()=>(await (await fetch('http://127.0.0.1:'+port+'/test-stats')).json()).generation;
 const before=await generationCount();
 await page.waitForFunction(()=>document.querySelector('[data-brief-starter="villa"]')?.hasAttribute('data-ready'));
 assert.deepEqual(await page.locator('#cwBriefStarters [data-ready]').evaluateAll(b=>b.map(n=>n.dataset.briefStarter)),['villa','courtyard']);
 assert.equal(await note.isVisible(),false,'no note before an example is chosen');
 await chip('villa').click();
 await note.waitFor({state:'visible'});
 assert.match(await note.textContent(),/«فيلا عائلية» تصميم جاهز صمّمته ACS وراجعته: يُفتح مجانًا دون استدعاء الذكاء الاصطناعي، ولا يُحسب من تصاميمك\./);
 assert.equal(await open.textContent(),'افتح التصميم الجاهز');
 // An edit makes the description the owner's own: it is designed from his words.
 await brief.fill((await brief.inputValue())+'\nأبغى ملحقًا خارجيًا.');
 assert.equal(await note.isVisible(),false,'an edited example is not the ready design');
 await chip('villa').click();await page.locator('#cwReplaceBrief').click();
 await note.waitFor({state:'visible'});
 if(width===393&&SHOTS){fs.mkdirSync(SHOTS,{recursive:true});await page.locator('#cwBriefStarters').screenshot({path:path.join(SHOTS,'ready-example-393.png')});}
 const chips=await page.locator('#cwBriefStarters .cw-starter-buttons button').evaluateAll(b=>b.filter(n=>n.getBoundingClientRect().height>0).map(n=>Math.round(n.getBoundingClientRect().height)));
 assert.ok(chips.every(h=>h>=44),'the mark keeps every chip tappable: '+chips);
 await open.click();
 await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('فُتح التصميم الجاهز «فيلا عائلية» نسخةً أولى لمشروعك'));
 const view=await workspaceState(page);
 assert.equal(view.history.length,1,'the ready design is V1');
 assert.ok(view.history[0].note.endsWith('«فيلا عائلية»'));
 assert.equal(view.brief,'مثال جاهز للاختبار: فيلا عائلية.','the review checks it against the example\'s own words');
 assert.equal(await brief.inputValue(),view.brief,'the description is the example\'s own');
 assert.equal(await page.locator('#cwRevision option').count(),1);
 assert.equal(await generationCount(),before,'a ready example calls no provider');
 // The studio's files are unreachable in this suite: the design stays on its review, with what
 // opened still said (where the studio runs it opens there: test_member_studio_land_browser.cjs).
 await page.waitForFunction(()=>window.ACS.memberStudioState().landing==='steps',null,{timeout:60000});
 assert.equal(await page.evaluate(()=>window.ACS.memberStudioState().landingWhy),'broken');
 assert.equal(await page.evaluate(()=>document.querySelector('[data-step][aria-current]')?.dataset.step),'3','its review');
 assert.match(await page.locator('#cwStatus').textContent(),/فُتح التصميم الجاهز «فيلا عائلية»/);
 // In the project it was opened in, it is not offered again.
 await page.locator('[data-step="1"]').click();
 await chip('villa').click();await page.locator('#cwReplaceBrief').click();
 assert.equal(await note.isVisible(),false,'the example open here is not offered again');
 // Another ready example, with this project's design kept: it opens in a new project.
 await chip('courtyard').click();await page.locator('#cwReplaceBrief').click();
 await note.waitFor({state:'visible'});
 assert.match(await note.textContent(),/يُفتح في مشروع جديد باسم «مثال: عمارة بفناء داخلي»، ومشروعك الحالي لا يتغيّر\./);
 assert.equal(await open.textContent(),'افتح التصميم الجاهز في مشروع جديد');
 const left=await page.evaluate(()=>window.ACS.projectId);
 await Promise.all([page.waitForEvent('framenavigated',frame=>frame===page.mainFrame()),open.click()]);
 await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('فُتح التصميم الجاهز «عمارة بفناء داخلي» نسخةً أولى لمشروعك'),null,{timeout:30000});
 assert.equal(await page.locator('#cwProject option:checked').textContent(),'مثال: عمارة بفناء داخلي');
 assert.notEqual(await page.evaluate(()=>window.ACS.projectId),left);
 const opened=await workspaceState(page);
 assert.equal(opened.history.length,1);
 assert.equal(await generationCount(),before,'neither example called a provider');
 // A reload does not open it twice (the request is taken once, in this tab).
 await page.reload();await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('مشروعك جاهز'));
 assert.equal((await workspaceState(page)).history.length,1);
 console.log('PASS ready examples at '+width+'px: V1 in an empty project, a new project otherwise, no provider call');
}

// 2026-12-23: two of the first three people from outside left the empty form without a word typed.
// An empty project starts with the ready designs, one press each, and the way to write instead.
async function verifyFirstStep(page,port,width){
 await newProject(page,'البداية '+width);
 const first=page.locator('#cwFirst'),card=id=>page.locator('[data-first-ready="'+id+'"]');
 const generationCount=async()=>(await (await fetch('http://127.0.0.1:'+port+'/test-stats')).json()).generation;
 const before=await generationCount();
 await first.waitFor({state:'visible'});
 assert.equal(await page.locator('#cwBriefForm').evaluate(form=>form.firstElementChild.id),'cwFirst','the first thing in the form');
 assert.match(await page.locator('#cwStatus').textContent(),/مشروعك جاهز\. ابدأ بوصف مبناك\./);
 assert.match(await first.textContent(),/يُفتح فورًا ومجانًا/);
 assert.equal(await first.locator('button').count(),3,'two ready designs and the way to write: nothing else lands inside');
 assert.deepEqual(await first.locator('[data-first-ready]').allTextContents(),['فيلا عائلية','عمارة بفناء داخلي']);
 const boxes=await first.locator('button').evaluateAll(b=>b.map(n=>{const r=n.getBoundingClientRect();return [Math.round(r.height),r.left>=0&&r.right<=innerWidth];}));
 assert.ok(boxes.every(([h,inside])=>h>=44&&inside),'every button is tappable and on the screen: '+JSON.stringify(boxes));
 if(SHOTS){fs.mkdirSync(SHOTS,{recursive:true});await page.screenshot({path:path.join(SHOTS,'first-step-'+width+'.png')});}
 await page.locator('#cwFirstWrite').click();
 assert.equal(await page.evaluate(()=>document.activeElement.id),'cwBrief','«أو صف مبناك بكلماتك» goes to the description');
 await card('villa').click();
 await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('فُتح التصميم الجاهز «فيلا عائلية» نسخةً أولى لمشروعك'));
 assert.equal((await workspaceState(page)).history.length,1,'one press opens the ready design as V1');
 assert.equal(await generationCount(),before,'and calls no provider');
 await page.locator('[data-step="1"]').click();
 assert.equal(await first.isVisible(),false,'a project with a design does not start over');
 // 2026-12-23, seen on the live site: opened from a project with a description, an empty project
 // kept the ready designs hidden, because the box still held the other project's text.
 const full=await page.locator('#cwProject').inputValue();
 await newProject(page,'فارغ '+width);await first.waitFor({state:'visible'});
 const empty=await page.locator('#cwProject').inputValue();
 await page.locator('#cwProject').selectOption(full);
 await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.trim()==='مشروعك جاهز.');
 assert.equal(await first.isVisible(),false,'back in the project with a design');
 await page.locator('#cwProject').selectOption(empty);await first.waitFor({state:'visible'});
 assert.equal(await page.locator('#cwBrief').inputValue(),'','the empty project has no description of its own');
 console.log('PASS first step at '+width+'px: ready designs first, one press opens one, no provider call');
}

// Owner decision 3: the building's size is reviewed separately from the land, and a
// count that excludes the ground floor is confirmed with the ground floor added.
async function verifyBuildingSeparateFromLand(page,width){
 await newProject(page,'أرض ومبنى '+width);
 await page.locator('#cwType').selectOption('residential');
 const brief='عمارة سكنية على أرض ٢٥×٣٠ م، والمبنى ٢٠×٢٥ م، ٣ أدوار غير الأرضي';
 await page.locator('#cwBrief').fill(brief);
 await page.locator('#cwReadBrief').click();
 const offered=await page.locator('#cwBriefCandidates [data-brief-metric]').evaluateAll(buttons=>buttons.map(b=>b.dataset.briefMetric+'='+b.textContent.replace(/[^0-9.]/g,'')));
 for(const value of ['building_width_m=20','building_depth_m=25','site_width_m=25','site_depth_m=30','level_count=4'])
  assert.ok(offered.includes(value),'review offers '+value+': '+offered);
 assert.equal(await page.locator('label[for="cwBldWidth"]').textContent(),'عرض المبنى (م)');
 for(const button of await page.locator('#cwBriefCandidates [data-brief-metric]').all())await button.click();
 assert.deepEqual(await Promise.all(['cwWidth','cwDepth','cwBldWidth','cwBldDepth','cwLevels'].map(id=>page.locator('#'+id).inputValue())),['25','30','20','25','4']);
 const questions=await page.locator('#cwBriefQuestions').textContent();
 assert.ok(!questions.includes('تعارض'),'land 25 x 30 with building 20 x 25 and four floors is not a conflict: '+questions);
 await page.locator('#cwUnits').fill('2');await page.locator('#cwUnitsScope').selectOption('per_level');
 await page.locator('#cwConfirmed').check();
 await page.locator('#cwBriefForm button[type=submit]').click();
 // Owner launch test 2026-12-02 (A-2): parking under the building would take the ground floor's
 // two flats, so step ١ asks where the parking goes, with both answers, before any card.
 await page.locator('#cwParkingAsk').waitFor({state:'visible'});
 assert.match(await page.locator('#cwStatus').textContent(),/^أين المواقف؟ 8 شقق تحتاج 12 موقفًا/);
 assert.ok(await page.locator('[data-step-panel="2"]').isHidden(),'no card before the answer');
 await page.locator('#cwParkingAskPilotis').click();
 assert.ok(await page.locator('#cwParkingAsk').isHidden());
 await page.locator('#cwConfirmed').check();
 await page.locator('#cwBriefForm button[type=submit]').click();
 await page.locator('[data-step-panel="2"]').waitFor({state:'visible'});
 assert.ok(!(await page.locator('#cwStatus').textContent()).includes('تعارض'));
 console.log('PASS signed-in land and building at '+width+'px: 25 x 30 land, 20 x 25 building and four floors confirmed');
}

(async()=>{
 // ACS_CONNECTED_UI_PORT picks the loopback port (two runs side by side need two).
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'acs-ui-')),port=Number(process.env.ACS_CONNECTED_UI_PORT||8891);
 // Four cases share the fixture account's generation quota (8 an hour by default);
 // the fourth (three.js unreachable) needs room for its own generations.
 const env={...process.env,ACS_RL_GEN_HOUR:process.env.ACS_RL_GEN_HOUR||'16',ACS_RL_GEN_DAY:process.env.ACS_RL_GEN_DAY||'50'};
 const child=spawn(process.env.PYTHON||'python',['tests/remediation/connected_workspace_browser_server.py','--port',String(port),'--database',path.join(tmp,'plans.sqlite3')],{cwd:ROOT,env,stdio:['ignore','pipe','pipe']});
 let backendLog='';const appendBackend=b=>{backendLog=(backendLog+String(b)).slice(-12000);};
 child.stdout.on('data',appendBackend);child.stderr.on('data',appendBackend);
 let browser,activePage,activeCase;
 const networkEvents=[],pageErrors=[];
 const recordNetwork=event=>{networkEvents.push(event);if(networkEvents.length>36)networkEvents.shift();};
 try{
  const pdfFixture=path.join(tmp,'two-page-plan.pdf');
  execFileSync(process.env.PYTHON||'python',['-c',`import sys
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject
w=PdfWriter()
for x in (20,100):
 p=w.add_blank_page(width=300,height=300)
 s=DecodedStreamObject(); s.set_data(('0 0 0 RG %s 20 80 100 re S' % x).encode())
 p[NameObject('/Contents')]=w._add_object(s)
w.write(sys.argv[1])`,pdfFixture]);
  let ready=false;for(let i=0;i<60;i++){try{if((await fetch('http://127.0.0.1:'+port+'/health')).ok){ready=true;break;}}catch(e){}await delay(250);}
  assert.ok(ready,'fixture backend did not start: '+backendLog);browser=await PW.launch();
  // Review 2026-11-30 (#22): with three.js unreachable (every /vendor/three@ request
  // fails), sign-in, generation, the 2D review, approval and the SVG export still work,
  // nothing asks for three before 3D is opened, and opening 3D says it could not load.
  for(const {width,noWebGL,noThree} of [{width:393},{width:1280},{width:393,noWebGL:true},{width:393,noThree:true}]){
   const limited=noWebGL||noThree,threeRequests=[];
   const context=await browser.newContext({viewport:{width,height:900},acceptDownloads:true}),page=await context.newPage();
   activePage=page;activeCase={width,noWebGL:!!noWebGL,noThree:!!noThree};networkEvents.length=0;pageErrors.length=0;
   let blockJobPoll=false,comparisonPause=null,comparisonStarted=null;
   // Owner brief 2026-12-05: the approved 3D file is compact by default (acs_compiler
   // GLTF_LAYOUTS). A browser whose loader cannot read it asks once for the same approved
   // version in the legacy layout; no other failure asks again. unreadable: how many of
   // the next 3D files reach the page as a file its loader cannot read. refuseLegacy: how
   // many of the next legacy requests the server refuses (review 2026-12-05: a legacy
   // file past the delivery limit, or a server that predates the layouts). gltfLayouts:
   // the layout every 3D file request named, downloads included.
   let watchModel=false,unreadable=0,refuseLegacy=0;const modelRequests=[],gltfLayouts=[];
   // On the slow mobile path, keep a dependency back until the main viewer
   // request arrives. A serial waterfall cannot pass this barrier. Never use a
   // wall-clock speed threshold as the pass condition on a shared CI runner.
   let viewerRequested, parallelObserved=false;
   const viewerStarted=new Promise(resolve=>{viewerRequested=resolve;});
   const checkParallel=width===393&&!limited;
   const workspaceActions=[];
   // Audit V-03: in one case the first read of the project fails (the network drops it);
   // the page offers «أعد فتح المشروع», says the saved versions are safe, and a press opens it.
   let failFirstState=noThree?1:0;
   const errors=[];page.on('pageerror',e=>{errors.push(e.message);pageErrors.push(e.message.slice(0,1000));if(pageErrors.length>12)pageErrors.shift();});
   if(!limited)await page.addInitScript(fakeRecognition);
   if(noWebGL)await page.addInitScript(()=>{const original=HTMLCanvasElement.prototype.getContext;HTMLCanvasElement.prototype.getContext=function(type,...args){return /webgl/i.test(type)?null:original.call(this,type,...args);};});
   // A poll still in flight when the case closes its context gets
   // 'Fetch response has been disposed' from route.fetch/fulfill. That is
   // teardown, not product behaviour; any other handler error is recorded
   // and fails the case below instead of crashing the process unhandled.
   let closing=false;const routeErrors=[];
   const handleRoute=async route=>{
    const req=route.request(),url=new URL(req.url());
    if(url.hostname==='acs-engine.onrender.com'){
      const body=req.method()==='POST'&&/\/(?:workspace|plan\/commands)$/.test(url.pathname)?req.postDataJSON():null;
      if(url.pathname.endsWith('/workspace'))workspaceActions.push(body?.action);
      if(failFirstState>0&&body?.action==='state'){failFirstState--;recordNetwork({action:'state',outcome:'intentional_first_read_failure'});return route.abort('failed');}
      if(comparisonPause&&url.pathname.endsWith('/plan/commands')&&body?.action==='compare'){comparisonStarted?.();await comparisonPause;}
      if(blockJobPoll&&url.pathname.endsWith('/workspace')&&req.method()==='POST'&&req.postDataJSON()?.action==='job'){recordNetwork({action:body?.action,outcome:'intentional_poll_disconnect'});return route.abort('failed');}
      const gltfFile=body?.action==='artifact'&&body.format==='gltf';
      if(gltfFile)gltfLayouts.push(body.layout||'default');
      if(watchModel&&gltfFile&&body.layout==='legacy'&&refuseLegacy>0){
       // The server's own refusal, of a layout it does not know.
       refuseLegacy--;modelRequests.push('legacy');
       const refusal=await route.fetch({url:'http://127.0.0.1:'+port+url.pathname+url.search,postData:JSON.stringify({...body,layout:'unknown-to-this-server'})});
       recordNetwork({action:body.action,status:refusal.status(),outcome:'legacy_layout_refused'});
       assert.equal(refusal.status(),400,'the server refuses a layout it does not know');
       return route.fulfill({response:refusal});
      }
      const response=await route.fetch({url:'http://127.0.0.1:'+port+url.pathname+url.search});
      if(watchModel&&gltfFile){
       modelRequests.push(body.layout||'default');
       if(unreadable>0){
        // One accessor names a buffer view that is not in the file; the receipt is the
        // changed file's own, so only the loader refuses it.
        unreadable--;
        const reply=await response.json(),file=JSON.parse(Buffer.from(reply.data_base64,'base64').toString('utf8'));
        file.accessors[0].bufferView=file.bufferViews.length+7;
        const bytes=Buffer.from(JSON.stringify(file));
        reply.data_base64=bytes.toString('base64');reply.receipt.artifact_bytes=bytes.length;
        reply.receipt.artifact_sha256=createHash('sha256').update(bytes).digest('hex');
        const headers={};for(const [key,value] of Object.entries(response.headers()))if(/^(?:access-control-|content-type$|vary$)/.test(key))headers[key]=value;
        recordNetwork({action:body.action,status:200,outcome:'unreadable_3d_file',layout:body.layout||'default'});
        return route.fulfill({status:200,headers,body:JSON.stringify(reply)});
       }
      }
      if(body){
       const receipt={action:body.action,status:response.status()};
       try{const reply=await response.json();receipt.error_code=reply.error?.code;receipt.head=reply.head;receipt.revision_id=reply.revision_id;if(reply.job){receipt.job={};for(const key of ['id','state','phase','revision_id','error_code','can_resume'])receipt.job[key]=reply.job[key];}}catch(e){receipt.invalid_json=true;}
       recordNetwork(receipt);
      }
      return route.fulfill({response});
    }
    if(url.origin!==ORIGIN)return route.abort();
    // «عرض المجسّم» opens the version in the studio on this page where it can run (the member
    // studio, test_member_studio_open_browser.cjs). Its files are left unreachable here, so the
    // press shows the account's 3D viewer this suite checks, as it does where the studio cannot run.
    if(url.pathname==='/app/core/stairs.mjs')return route.abort('failed');
    // Observe module requests in the browser, independently of the bytes being served.
    const uiModule=path.posix.dirname(url.pathname)==='/app/ui'?path.posix.basename(url.pathname):'';
    if(checkParallel&&uiModule==='approved-viewer.mjs')viewerRequested(true);
    if(checkParallel&&uiModule==='album-views.mjs'){
     let timeout;
     try{
      assert.equal(await Promise.race([viewerStarted,new Promise(resolve=>{timeout=setTimeout(()=>resolve(false),10000);})]),
       true,'opening the viewer requests its modules in parallel on mobile');
      parallelObserved=true;
     }finally{clearTimeout(timeout);}
    }
    if(url.pathname.startsWith('/vendor/three@')){threeRequests.push(url.pathname);if(noThree)return route.abort('failed');}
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
   await page.goto(ORIGIN+'/?signin=1');
   assert.equal(await page.locator('#app canvas').count(),0,'public sign-in allocates no hidden legacy renderer');
   await page.locator('#acsAuthEmailToggle').click();await page.locator('#lgEmail').fill('fixture@example.test');await page.locator('#lgPassword').fill('fixture-password');await page.locator('#lgGo').click();
   if(noThree){
    const again=page.locator('#cwRetryOpen');
    await again.waitFor({state:'visible'});
    const said=await page.locator('#cwStatus').textContent();
    assert.match(said,/تعذّر فتح مشروعك الآن، ونسخك المحفوظة كما هي/,said);
    assert.match(said,/أعد فتح المشروع/,said);
    assert.equal(failFirstState,0,'the first read of the project was the one refused');
    await again.click();
    await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('مشروعك جاهز'));
    assert.equal(await again.isHidden(),true,'once the project opens the retry button goes away');
    console.log('PASS: a first read of the project that fails offers «أعد فتح المشروع», and a press opens it (audit V-03)');
   }
   await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('مشروعك جاهز'));
   if(!limited){await verifyBuildingSeparateFromLand(page,width);await verifyPromptStarters(page,port,width);await verifyFirstStep(page,port,width);await verifyReadyExamples(page,port,width);}
   await newProject(page,'مشروع قبول '+width);
   // A ready design opens on its 3D by itself (unreachable here, so its review showed): what this
   // project asks for is counted from its own page on.
   threeRequests.length=0;
   await page.locator('#cwBrief').waitFor({state:'visible'});
   await page.locator('#cwType').selectOption(width===393?'warehouse':'residential');
   const dimensionEvidence=width===393?'٢٠ متر في ٢٠ متر':'عرض الموقع ٢٠ متر';
   const description=width===393?'🏭 مستودع تجريبي\n٢٠ متر في ٢٠ متر\nعدد الأدوار ١':'🏡 مشروع سكني تجريبي؛ عرض الموقع ٢٠ متر؛ عمق الموقع ٢٠ متر؛ عدد الأدوار ١';
   await page.locator('#cwBrief').fill(description);
   const beforeRead=(await (await fetch('http://127.0.0.1:'+port+'/test-stats')).json()).generation;
   await page.locator('#cwReadBrief').click();
   assert.equal(await page.locator('#cwBriefCandidates article').count(),3);
   for(const metric of ['site_width_m','site_depth_m','level_count'])await page.locator('[data-brief-metric="'+metric+'"]').click();
   assert.equal(await page.locator('#cwWidth').inputValue(),'20');
   assert.equal(await page.locator('#cwDepth').inputValue(),'20');
   assert.equal(await page.locator('#cwLevels').inputValue(),'1');
   assert.equal((await (await fetch('http://127.0.0.1:'+port+'/test-stats')).json()).generation,beforeRead,'reading or accepting requirements must not call a provider');
   await page.locator('#cwConfirmed').check();await page.locator('#cwWidth').fill('21');
   assert.equal(await page.locator('#cwConfirmed').isChecked(),false,'changing a quantity invalidates confirmation');
   await page.locator('#cwBriefForm button[type=submit]').click();
   assert.ok(await page.locator('#cwBrief').isVisible(),'without his confirmation the requirements form stays open');
   assert.ok((await page.locator('#cwStatus').textContent()).includes('أكد المتطلبات قبل المتابعة'));
   // QA 2026-11-29: the refusal is shown where the owner is (a banner inside the
   // screen, role=alert, with a close button), and it does not cover «التالي».
   await page.waitForFunction(()=>{const box=document.querySelector('#cwToast');return box&&!box.hidden&&box.textContent.includes('أكد المتطلبات');});
   // The page's own move above the banner (smooth unless reduced motion) settles first.
   for(let last=-1,now=0;last!==now;){last=now;await delay(250);now=await page.evaluate(()=>document.querySelector('#designWorkspace').scrollTop);}
   const banner=await page.evaluate(()=>{const box=document.querySelector('#cwToast'),r=box.getBoundingClientRect(),next=document.querySelector('#cwBriefForm button[type=submit]').getBoundingClientRect();
    return {role:box.getAttribute('role'),close:!!box.querySelector('#cwToastClose'),top:r.top,bottom:r.bottom,left:r.left,right:r.right,h:innerHeight,w:innerWidth,next:[next.top,next.bottom]};});
   assert.ok(banner.role==='alert'&&banner.close,'an alert banner with a close control: '+JSON.stringify(banner));
   assert.ok(banner.top>=0&&banner.bottom<=banner.h&&banner.left>=0&&banner.right<=banner.w,'the banner is inside the '+width+'px viewport: '+JSON.stringify(banner));
   assert.ok(banner.next[1]<=banner.top||banner.next[0]>=banner.bottom,'the banner does not cover «التالي»: '+JSON.stringify(banner));
   await page.locator('#cwToastClose').click();
   // A box that says otherwise than his words ends no start (reading step 1, B): it is said once before it, and the box wins. (A flat building without its count of flats is asked for it first: the warehouse shows this.)
   if(width===393){
    await page.locator('#cwConfirmed').check();await page.locator('#cwBriefForm button[type=submit]').click();
    await page.locator('[data-option]').first().click();await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
    const differs=await page.locator('#cwPaidConfirm').innerText();
    assert.equal(differs.split('تعارض').length-1,1,'the difference is said once: '+differs);
    assert.ok(/21/.test(differs)&&/٢٠|20/.test(differs)&&differs.includes('يأخذ التوليد السريع بما في الخانات')&&!/صحّح أحدهما|قبل التوليد/.test(differs),differs);
    await page.locator('#cwEditRequest').click();await page.locator('#cwBrief').waitFor({state:'visible'});
    assert.equal((await (await fetch('http://127.0.0.1:'+port+'/test-stats')).json()).generation,beforeRead,'going back to the description starts nothing');
   }
   await page.locator('#cwWidth').fill('20');
   await page.reload();await page.locator('#cwBrief').waitFor({state:'visible'});
   assert.equal(await page.locator('#cwBrief').inputValue(),description,'unsubmitted brief survives reload');
   assert.equal(await page.locator('#cwConfirmed').isChecked(),false,'reopening must not restore confirmation');
   assert.equal(await page.evaluate(()=>document.querySelector('#designWorkspace').scrollWidth>innerWidth),false,'brief evidence fits mobile width');
   if(!limited){
    if(width===1280){
     await page.locator('#cwUnits').fill('2');
     await page.locator('#cwUnitsScope').selectOption('total');
     await page.locator('#cwConfirmed').check();
     await page.locator('#cwBriefForm button[type=submit]').click();
     await page.locator('[data-option="A"]').waitFor({state:'visible'});
     assert.ok((await page.locator('[data-residential-detail]').first().textContent()).includes('شقتان'),'Arabic dual form for two flats');
     assert.ok((await page.locator('.cw-options').textContent()).includes('خصوصية الضيوف'));
     assert.equal(await page.locator('[data-option="A"]').isEnabled(),true);
     await page.locator('[data-step="1"]').click();
     await page.locator('#cwUnits').fill('50');await page.locator('#cwConfirmed').check();
     await page.locator('#cwBriefForm button[type=submit]').click();
     assert.equal(await page.locator('[data-option="A"]').isDisabled(),true,'oversized apartment programs must not start paid generation');
     await page.locator('[data-step="1"]').click();await page.locator('#cwUnits').fill('2');
    }
    const inputFile=width===393?path.join(ROOT,'tests/phase7/outputs/warehouse_buffer_depth.png'):pdfFixture;
    // An upload names its type first, from «ما نوع مبناك؟» (FB-01 re-review).
    await page.locator('#cwTypeChips [data-type="'+(width===393?'warehouse':'apartment')+'"]').click();
    await page.locator('#cwStartMode').selectOption('upload');
    // The read asks how the drawing is scaled and where north is (U5).
    await page.locator('#cwSourceScale').selectOption('written');await page.locator('#cwSourceNorth').selectOption('up');
    await page.locator('#cwPlanFile').setInputFiles(inputFile);
    await page.waitForFunction(()=>!document.querySelector('#cwSaveSource').disabled);
    if(width===1280){assert.equal(await page.locator('#cwPdfPage option').count(),2);const firstPreview=await page.locator('#cwSourcePreview').getAttribute('src');await page.locator('#cwPdfPage').selectOption('2');await page.waitForFunction(()=>!document.querySelector('#cwSaveSource').disabled);assert.notEqual(await page.locator('#cwSourcePreview').getAttribute('src'),firstPreview,'page selection changes the preview');}
    const beforeUpload=(await (await fetch('http://127.0.0.1:'+port+'/test-stats')).json()).generation;
    await page.locator('#cwSaveSource').click();
    await page.waitForFunction(()=>document.querySelector('#cwSourceStatus').textContent.includes('حُفظ الأصل'));
    assert.equal((await (await fetch('http://127.0.0.1:'+port+'/test-stats')).json()).generation,beforeUpload,'uploading does not call the provider');
    const sourceId=await page.locator('#cwSavedSource').inputValue();assert.ok(sourceId);
    await page.reload();await page.waitForFunction(()=>document.querySelector('#cwSavedSource')?.value);
    assert.equal(await page.locator('#cwSavedSource').inputValue(),sourceId,'stored source is available after reload');
    const originalPromise=page.waitForEvent('download');await page.locator('#cwDownloadSource').click();
    const original=await originalPromise;assert.deepEqual(fs.readFileSync(await original.path()),fs.readFileSync(inputFile),'original bytes survive cloud-source roundtrip');
    assert.equal(await page.evaluate(()=>document.querySelector('#designWorkspace').scrollWidth>innerWidth),false,'upload fits mobile');
   }
   await page.locator('#cwConfirmed').check();await page.locator('#cwBriefForm button[type=submit]').click();
   const before=(await (await fetch('http://127.0.0.1:'+port+'/test-stats')).json()).generation;
   assert.equal(await page.locator('#cwJobProgress').isVisible(),false,'idle projects show no running activity');
   await page.locator(limited?'[data-option=A]':'#cwGenerateSource').click();await confirmPaidGeneration(page);await page.locator('#cwRecoverJob').waitFor({state:'visible'});
   await page.locator('#cwJobProgress').waitFor({state:'visible'});
   assert.equal(await page.locator('#cwJobActivity').getAttribute('value'),null,'activity has no invented completion percentage');
   await page.waitForFunction(()=>Number(document.querySelector('#cwJobElapsed').dataset.seconds)>=1);
   const startedAt=await page.locator('#cwJobProgress').getAttribute('data-started-at');
   blockJobPoll=true;await page.reload();
   // Live 2026-11-29: iPhone Safari cut the status request when the owner left the
   // page; one failure used to stop the follow-up until he pressed. A failed status
   // fetch now says it is reconnecting, claims no activity, keeps the manual action,
   // and the follow-up resumes by itself once the server answers again.
   await page.waitForFunction(()=>document.querySelector('#cwJobProgress')?.dataset.phase==='RECONNECTING');
   assert.equal(await page.locator('#cwJobProgress').getAttribute('data-started-at'),startedAt,'elapsed time keeps the original submission time after reload');
   assert.equal(await page.locator('#cwJobActivity').isVisible(),false,'a failed status fetch must stop claiming current activity');
   assert.ok((await page.locator('#cwJobPhase').textContent()).includes('جارٍ إعادة الاتصال'));
   assert.equal(await page.locator('#cwRecoverJob').isVisible(),true,'the manual follow-up stays available');
   blockJobPoll=false;
   await page.locator('#cwReviewContent').waitFor({state:'visible',timeout:45000});
   // QA 2026-11-29: the area tables name each room use in Arabic, never its key.
   {const metricText=await page.locator('#cwMetrics').textContent();assert.ok(!/\b(?:storage|staging|living|bedroom|corridor|entrance|parking)\b/.test(metricText),'room uses are named in Arabic: '+metricText);}
   if(width===393){const metricText=await page.locator('#cwMetrics').textContent();assert.ok(metricText.includes('المواضع الهندسية للرفوف عبر المستويات'));assert.ok(metricText.includes('غير متاح / غير قابل للقياس'));assert.ok(metricText.includes('ليس سعة تخزين قابلة للاستخدام'),'unavailable scorecard reasons are shown in Arabic');assert.ok(!/canonical|explicit|not usable|is defined/i.test(metricText),'no English engine reason reaches the owner: '+metricText);}
   await page.waitForFunction(()=>document.querySelector('#cwJobProgress').hidden);
   // Live QA 2026-11-30 (N-8): the requirement rows read in Arabic; their JSON is the engineer view's.
   {const readable=await page.locator('#cwRequirementEvidence').textContent();
    assert.ok(readable.includes('«'+dimensionEvidence+'»')&&readable.includes('عرض الموقع')&&!/site_width_m|source_id|source_span/.test(readable),'requirements in Arabic outside the engineer view: '+readable);}
   const engineer=on=>page.evaluate(on=>{const box=document.querySelector('#cwEngineerIds');box.checked=on;box.dispatchEvent(new Event('change'));},on);
   await engineer(true);
   await page.waitForFunction(()=>document.querySelector('#cwRequirementEvidence').textContent.trim().startsWith('['));
   const program=JSON.parse(await page.locator('#cwRequirementEvidence').textContent());
   assert.equal(program.find(r=>r.metric==='site_width_m').evidence,dimensionEvidence);
   assert.ok(program.every(r=>r.source_span&&r.confirmed));
   await engineer(false);
   await page.waitForFunction(()=>!document.querySelector('#cwRequirementEvidence').textContent.trim().startsWith('['));
   assert.equal((await (await fetch('http://127.0.0.1:'+port+'/test-stats')).json()).generation,before+1,'reload must not submit a second paid job');
   assert.ok(await page.locator('#cwPlan g[role=button]').count());
   // Room names are crisp: the room outline and fill-opacity do not reach the text, a thin halo sits under the
   // glyphs, and each line stays inside its room along its reading direction.
   const planText=await page.evaluate(()=>[...document.querySelectorAll('#cwPlan g.cw-room')].flatMap(g=>{const room=g.querySelector('rect').getBoundingClientRect();return [...g.querySelectorAll('text')].map(text=>{const box=text.getBoundingClientRect(),style=getComputedStyle(text),vertical=/rotate/.test(text.getAttribute('transform')||'');return{text:text.textContent,fillOpacity:style.fillOpacity,paintOrder:style.paintOrder,stroke:style.stroke,halo:parseFloat(style.strokeWidth)/parseFloat(style.fontSize),inside:vertical?box.top>=room.top-1&&box.bottom<=room.bottom+1:box.left>=room.left-1&&box.right<=room.right+1};});}));
   assert.ok(planText.length>0,'rooms are named on the plan');
   for(const row of planText){assert.equal(row.fillOpacity,'1',row.text);assert.match(row.paintOrder,/^stroke/,row.text);assert.notEqual(row.stroke,'rgb(68, 106, 126)','no room outline on '+row.text);assert.ok(row.halo>0&&row.halo<=.2,'thin halo on '+row.text+': '+row.halo);assert.ok(row.inside,'«'+row.text+'» stays inside its room');}
   await page.evaluate(()=>document.querySelector('#designWorkspace').scrollTo(0,0));
   const planBox=await page.locator('#cwPlan').boundingBox();
   assert.ok(planBox&&planBox.y+planBox.height/2<900,'the 2D plan is in the first screen of the review at '+width+'px: '+JSON.stringify(planBox));
   assert.equal(await page.locator('#cwMore').evaluate(d=>d.open),false,'engineer tools are folded until asked');
   assert.equal(await page.locator('#cwMore #cwRoof').count(),1,'the roof toggle is an advanced tool');
   assert.match(await page.locator('#cwIssuesSummary').textContent(),/لا ملاحظات في فحوص ACS التخطيطية|تحتاجان? إصلاحًا|للعلم/,'findings start with a one-line summary');
   assert.equal(await page.locator('#app canvas').count(),0,'private 2D review allocates no hidden legacy renderer');
   // Actual cwRoof journey: an approved automatic roof is removed as a new
   // draft, survives reload and another controlled generation, then is restored.
   const initialRoof=await workspaceState(page);assert.equal(roofRows(initialRoof).length,1);assert.equal(roofRows(initialRoof)[0].level_auto,true);assertConceptApproval(initialRoof,'Initial source/sample fixture');
   // QA 2026-11-29: a saved change sent the plan back to «الدور الأرضي». The floor on
   // screen stays when the version is drawn again.
   await page.locator('#cwLevel').selectOption('1');
   await page.locator('#cwReload').click();await page.waitForFunction(()=>document.querySelector('#cwStatus').textContent.includes('فتحنا آخر نسخة محفوظة'));
   assert.equal(await page.locator('#cwLevel').inputValue(),'1','the roof stays on screen after the version is drawn again');
   // Launch test 2026-12-06 (L3-16): the roof deck drawn in pieces over the rooms below showed
   // their outlines, unnamed. The pieces draw no outline; the deck's own is drawn once.
   {const pieces=roofRows(initialRoof)[0].primitives.length,plan=await page.evaluate(()=>({edges:document.querySelectorAll('#cwPlan path.cw-roof-edge').length,
     strokes:[...document.querySelectorAll('#cwPlan .cw-room > rect')].map(r=>getComputedStyle(r).stroke),names:[...document.querySelectorAll('#cwPlan .cw-room-name')].map(t=>t.textContent)}));
    assert.equal(plan.strokes.length,pieces);
    if(pieces>1){assert.equal(plan.edges,1,'one outline for the deck');assert.ok(plan.strokes.every(v=>v==='none'),'no piece outlined: '+plan.strokes);assert.equal(plan.names.length,1,'named once: '+plan.names);}
    else assert.equal(plan.edges,0,'a deck of one piece is its own room outline');}
   await page.locator('#cwLevel').selectOption('0');
   // A tapped room shows no focus box over its name (a thin accent line is for the keyboard).
   await page.locator('#cwPlan g[role=button]').first().click();
   const focus=await page.evaluate(()=>{const g=document.activeElement,style=getComputedStyle(g);return {room:g?.classList?.contains('cw-room'),outline:style.outlineStyle,width:style.outlineWidth};});
   assert.ok(focus.room&&focus.outline==='none','no focus box on a tapped room: '+JSON.stringify(focus));
   assert.equal(await page.locator('#cwRoof').textContent(),'إزالة السطح الافتراضي');
   const roofProviderBefore=(await (await fetch('http://127.0.0.1:'+port+'/test-stats')).json()).generation;
   await page.locator('#cwApproveConfirm').check();await page.locator('#cwApprove').click();await page.locator('#cwShow3D').waitFor({state:'visible'});
   const approvedRoof=await workspaceState(page);assert.equal(revisionState(approvedRoof),'APPROVED');
   await page.locator('[data-step="3"]').click();
   // Audit A11Y-08/A11Y-09: a step chosen in the stepper takes the focus to its heading; the
   // workspace is the page's one <main>, and its first link skips to the current step.
   const stepFocus=()=>page.evaluate(()=>{const a=document.activeElement;return [a?.tagName,a?.closest('[data-step-panel]')?.dataset.stepPanel||null];});
   assert.deepEqual(await stepFocus(),['H2','3'],'the chosen step\'s heading has the focus');
   const landmark=await page.evaluate(()=>{const main=document.getElementById('designWorkspace');
    return [main?.tagName,document.querySelectorAll('main,[role=main]').length,main?.querySelector('a[href],button,input,select,textarea')?.id||null];});
   assert.deepEqual(landmark,['MAIN',1,'cwSkip'],'one <main>, the skip link first in it');
   await page.locator('#cwStatus').evaluate(n=>{n.tabIndex=-1;n.focus();});
   await page.locator('#cwSkip').focus();await page.keyboard.press('Enter');
   assert.deepEqual(await stepFocus(),['H2','3'],'the skip link takes the focus to the current step');
   // Owner journey J3-2: the approved version on screen says so, with its date, and
   // offers neither the unticked box nor a second «اعتماد المخطط».
   const approvedAt=approvedRoof.history.find(row=>row.revision_id===approvedRoof.head).approved_at;
   assert.ok(approvedAt&&!Number.isNaN(Date.parse(approvedAt)),'an approved row states when');
   const approvedDate=await page.evaluate(at=>new Date(at).toLocaleDateString('ar-u-nu-latn',{day:'numeric',month:'long',year:'numeric'}),approvedAt);
   assert.equal(await page.locator('#cwApproveTitle').textContent(),'النسخة المعتمدة');
   assert.equal(await page.locator('#cwApprovalNote').textContent(),'هذه النسخة معتمدة بتاريخ '+approvedDate+'، اعتمادًا تخطيطيًا فقط. أي تعديل عليها يُنشئ مسودة جديدة تُعتمد وحدها.');
   assert.equal(await page.locator('#cwApprove').isVisible(),false,'no second approval of the same version');
   assert.equal(await page.locator('#cwApproveConfirm').isVisible(),false,'and no unticked box');
   await openReviewTools(page);await page.locator('#cwRoof').click();
   await page.waitForFunction(()=>document.querySelector('#cwStatus').textContent.includes('أكد إنشاء مسودة'));
   assert.equal((await workspaceState(page)).head,approvedRoof.head,'roof editing needs explicit approval-invalidation acknowledgement');
   await page.locator('#cwEditApprovalConfirm').check();await page.locator('#cwRoof').click();
   await page.waitForFunction(id=>document.querySelector('#cwRevision').value!==id&&document.querySelector('#cwRoof').dataset.enabled==='false',approvedRoof.head);
   const removedRoof=await workspaceState(page);assert.notEqual(removedRoof.head,approvedRoof.head);assert.equal(removedRoof.history.length,approvedRoof.history.length+1);assert.notEqual(revisionState(removedRoof),'APPROVED');assert.equal(revisionState(removedRoof,approvedRoof.head),'APPROVED');assert.equal(roofRows(removedRoof).length,0);
   // Owner 2026-12-24: a draft is seen in 3D from its own saved plan; files still need an approval.
   assert.equal(await page.evaluate(()=>[...document.querySelectorAll('[data-format]:not([data-format=review])')].every(b=>b.disabled)),true,'the new roofless draft cannot borrow the old approval');
   assert.equal(await page.locator('#cwShow3D').isEnabled(),true,'its own model can be seen');
   assert.equal(await page.locator('#cwApprove').isVisible(),true,'a newer unapproved version is offered for approval');
   assert.equal(await page.locator('#cwApproveConfirm').isChecked(),false);
   assert.equal(await page.locator('#cwApproveTitle').textContent(),'اعتماد المخطط');
   assert.equal((await (await fetch('http://127.0.0.1:'+port+'/test-stats')).json()).generation,roofProviderBefore,'roof removal must not invoke the controlled provider');
   // Final audit FA-6/FV-3: step ٤ on the new draft locked everything behind «اعتمد المخطط
   // أولًا» while the approved version sat in step ٣'s select. It names that version and
   // opens it in one press, on a 393 px phone too; the draft stays the latest version.
   await page.locator('[data-step="4"]').click();
   const openApproved=page.locator('#cwOpenApproved'),approvedVersion=approvedRoof.history.find(row=>row.revision_id===approvedRoof.head).version;
   assert.equal(await openApproved.textContent(),'افتح النسخة '+approvedVersion+' المعتمدة');
   assert.match(await page.locator('#cwExportNote').textContent(),new RegExp('مسودة لم تُعتمد بعد.*النسخة '+approvedVersion+' المعتمدة محفوظة'));
   const offerBox=await openApproved.boundingBox();
   assert.ok(offerBox&&offerBox.x>=0&&offerBox.x+offerBox.width<=width,'the approved-version button fits the '+width+'px screen: '+JSON.stringify(offerBox));
   await openApproved.click();
   await page.waitForFunction(id=>document.querySelector('#cwRevision').value===id&&!document.querySelector('#cwShow3D').disabled,approvedRoof.head);
   assert.equal(await page.locator('[data-step-panel="4"]').isVisible(),true,'the approved version opens on step ٤');
   assert.equal(await openApproved.isVisible(),false);
   assert.match(await page.locator('#cwExportNote').textContent(),/بعدها مسودة أحدث \(النسخة \d+\) لم تُعتمد بعد/);
   assert.equal((await workspaceState(page)).head,removedRoof.head,'opening the approved version leaves the draft as the latest version');
   await page.reload();await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('مشروعك جاهز'));
   assert.equal((await workspaceState(page)).head,removedRoof.head);assert.equal(await page.locator('#cwRoof').textContent(),'إضافة سطح افتراضي');
   await page.locator('[data-step="1"]').click();await page.locator('#cwStartMode').selectOption('describe');await page.locator('#cwConfirmed').check();await page.locator('#cwBriefForm button[type=submit]').click();await page.locator('[data-option="A"]').click();await confirmPaidGeneration(page);
   await page.waitForFunction(id=>document.querySelector('#cwRevision').value!==id&&document.querySelector('#cwJobProgress').hidden,removedRoof.head,{timeout:45000});
   const regeneratedBare=await workspaceState(page);assert.equal(roofRows(regeneratedBare).length,0,'a later generated revision respects the saved roof-removal preference');assert.notEqual(regeneratedBare.head,removedRoof.head);assert.equal(regeneratedBare.history.length,removedRoof.history.length+1);
   if(width===1280)assert.equal(regeneratedBare.requirements.find(row=>row.metric==='unit_count')?.expected,2,'desktop regeneration must retain the selected two-apartment program');
   assertConceptApproval(regeneratedBare,'Regenerated residential/warehouse fixture');
   await openReviewTools(page);
   // Plan B1: the review names, in grey, what it did not check for this building type,
   // in the state's own words (no row text in the page's code).
   const unchecked=(regeneratedBare.type_scope?.rows||[]).filter(r=>r.status==='NOT_CHECKED');
   assert.ok(unchecked.length>0&&regeneratedBare.type_scope.rows.every(r=>['CHECKED','NOT_CHECKED'].includes(r.status)),JSON.stringify(regeneratedBare.type_scope));
   assert.equal(await page.locator('#cwTypeScope').getAttribute('hidden'),null);
   assert.equal(await page.locator('#cwTypeScope h3').textContent(),'ما لم نفحصه لهذا النوع');
   assert.equal(await page.locator('#cwTypeScope p').textContent(),regeneratedBare.type_scope.line_ar);
   assert.deepEqual(await page.locator('#cwTypeScope li').allTextContents(),unchecked.map(r=>r.label_ar+' — غير مفحوص'));
   assert.equal((await (await fetch('http://127.0.0.1:'+port+'/test-stats')).json()).generation,roofProviderBefore+1,'the explicit regeneration invokes the controlled provider exactly once');
   await page.locator('#cwRoof').click();await page.waitForFunction(()=>document.querySelector('#cwRoof').dataset.enabled==='true');
   const restoredRoof=await workspaceState(page);assert.equal(roofRows(restoredRoof).length,1);assert.equal(roofRows(restoredRoof)[0].level_auto,true);assert.notEqual(restoredRoof.head,regeneratedBare.head);assert.equal(restoredRoof.history.length,regeneratedBare.history.length+1);assert.notEqual(revisionState(restoredRoof),'APPROVED');
   assert.equal((await (await fetch('http://127.0.0.1:'+port+'/test-stats')).json()).generation,roofProviderBefore+1,'restoring a roof must not invoke the controlled provider');
   // The nested-lock panel was mounted while this project was empty. It must
   // follow the newly generated revision without asking the owner to reload.
   await page.waitForFunction(()=>document.querySelectorAll('#cwSemanticLockTarget option').length>=2);
   assert.equal(await page.locator('#cwMore #cwSemanticLocks').count(),1,'nested locks live under the folded advanced tools');
   await page.locator('#cwSemanticLockTarget').selectOption(JSON.stringify(['element','ground','a','points','light-a']));
   await page.locator('#cwSemanticLockScope').selectOption('position');
   await page.locator('#cwSemanticLockToggle').click();
   await page.waitForFunction(()=>document.querySelector('#cwSemanticLockScope option:checked')?.textContent.includes('🔒')&&document.querySelector('#cwSemanticLockToggle')?.textContent==='إلغاء هذا القفل'&&!document.querySelector('#cwSemanticLockToggle').disabled);
   assert.equal(await page.locator('#cwApprove').isEnabled(),false);
   await page.locator('#cwSpaces button').first().click();await page.locator('#cwLock').click();
   await page.waitForFunction(()=>document.querySelector('#cwStatus').textContent.includes('القفل'));
   await page.locator('#cwSpaces button').first().click();assert.equal(await page.locator('#cwSaveGeometry').isEnabled(),false);
   const lockedBeforeRoof=await workspaceState(page);await page.locator('#cwRoof').click();
   await page.waitForFunction(()=>document.querySelector('#cwStatus').textContent.includes('فكّ أقفال الفراغات'));
   const lockedAfterRoof=await workspaceState(page);assert.equal(lockedAfterRoof.head,lockedBeforeRoof.head);assert.deepEqual(lockedAfterRoof.history,lockedBeforeRoof.history,'server refusal leaves immutable history unchanged');assert.equal(roofRows(lockedAfterRoof).length,1);
   assertConceptApproval(lockedAfterRoof,'Locked fixture after rejected roof removal');
   assert.equal((await (await fetch('http://127.0.0.1:'+port+'/test-stats')).json()).generation,roofProviderBefore+1,'locked roof refusal never invokes a provider');

   await page.locator('#cwApproveConfirm').check();await page.locator('#cwApprove').click();
   await page.locator('#cwShow3D').waitFor({state:'visible'});assert.equal(await page.locator('#cwShow3D').isEnabled(),true);
   // Launch test 2026-12-06 (L3-15): the approved files say they are the reference (no designer files here to compare).
   assert.equal(await page.locator('#cwDownloadsRef').textContent(),'هذه ملفات المرجع: تُرسم من النسخة المعتمدة نفسها، بالمقاسات التي راجعتها.');
   // Plan B1 (G-15, G-21): the approved files are the checked drawings, and what they do not hold is said.
   assert.equal(await page.locator('.cw-final .cw-downloads-title').textContent(),'مخططات نسختك');
   assert.equal(await page.locator('.cw-final .cw-downloads-ref + p').innerText(),'المقاطع والواجهات: لا تشملها هذه الملفات بعد.\nالأثاث والرفوف تظهر في المجسّم فقط.');
   // Live 2026-11-30: every approved export was saved as «download», no extension (an
   // Arabic name on a blob link, a Chromium without a UTF-8 locale). ASCII names with the
   // floor, the version and the right extension (ui/file-names.mjs), and (launch test
   // 2026-12-06, L3-15) the project «مشروع قبول …» in Latin letters, so two projects' files never collide.
   const downloadPromise=page.waitForEvent('download');await page.locator('[data-format=svg]:not([data-levels])').click();const download=await downloadPromise;assert.match(download.suggestedFilename(),new RegExp('^ACS-mshrua-qbul-'+width+'-V\\d+-L0\\.svg$'),'one file per floor, no manifest beside it');
   // QA E-4 (2026-11-29): every floor in one SVG, through the same approved route.
   const allPromise=page.waitForEvent('download');await page.locator('[data-format=svg][data-levels=all]').click();const allFloors=await allPromise;assert.match(allFloors.suggestedFilename(),new RegExp('^ACS-mshrua-qbul-'+width+'-V\\d+-all-floors\\.svg$'),'one file with every floor');
   const sheets=(await fs.promises.readFile(await allFloors.path(),'utf8')).match(/class="acs-sheet"/g)||[];assert.equal(sheets.length,JSON.parse(lockedAfterRoof.review_packet.payload_json).projections.length,'one sheet per approved level');
   // Owner 2026-12-08 («every one came out L0»): the floor chosen beside the downloads is the
   // floor that is asked for, named and drawn; the choice is put back for what follows.
   {const floors=JSON.parse(lockedAfterRoof.review_packet.payload_json).projections,ground=floors[0].primitives.map(r=>r.label);
    const upper=floors.length-1,rooms=[...new Set(floors[upper].primitives.map(r=>r.label))].filter(name=>!ground.includes(name));
    assert.ok(upper>0&&rooms.length>0,'the approved version has a second floor with rooms of its own');
    const groundFile=await fs.promises.readFile(await download.path(),'utf8');
    assert.deepEqual(rooms.filter(name=>groundFile.includes(name)),[],'the first file is the ground floor');
    await page.locator('#cwExportLevel').selectOption(String(upper));
    for(const format of ['svg','dxf']){
     await page.evaluate(()=>{for(const more of document.querySelectorAll('[data-step-panel="4"] details.cw-more'))more.open=true;});
     const [file]=await Promise.all([page.waitForEvent('download',{timeout:120000}),page.locator('[data-format='+format+']:not([data-levels])').click()]);
     assert.match(file.suggestedFilename(),new RegExp('-L'+floors[upper].level_index+'\\.'+format+'$'),'the chosen floor: '+file.suggestedFilename());
     const text=await fs.promises.readFile(await file.path(),'utf8');
     assert.deepEqual(rooms.filter(name=>!text.includes(name)),[],format+': the chosen floor\'s rooms are in the file');
    }
    await page.locator('#cwExportLevel').selectOption('0');
   }
   if(!limited){
    // Every export button, as the owner presses it: one file each, named in ASCII with its own extension.
    const named=tail=>new RegExp('^ACS-mshrua-qbul-'+width+'-V\\d+'+tail+'$');
    const want={'pdf':named('-plan-all-floors\\.pdf'),'dxf':named('-L0\\.dxf'),'dxf-all':named('-all-floors\\.dxf'),'ifc':named('\\.ifc'),'gltf':named('-model\\.gltf'),'obj':named('-model\\.zip'),'review':named('-review\\.json')};
    const saved={svg:download.suggestedFilename(),'svg-all':allFloors.suggestedFilename()};
    await page.evaluate(()=>{for(const more of document.querySelectorAll('[data-step-panel="4"] details.cw-more'))more.open=true;});   // «ملفات للمهندس»: DXF, IFC, glTF, OBJ, the review file
    // Chromium drops, without an event or an error, the eleventh download pressed within one second of the
    // first. Four files are saved above and seven here: a fast machine got there in time (30 Dec 2026).
    await page.waitForTimeout(1100);
    for(const key of Object.keys(want)){
     const [format,levels]=key.split('-'),button=page.locator('[data-format='+format+']'+(levels?'[data-levels=all]':':not([data-levels])'));
     const [file]=await Promise.all([page.waitForEvent('download',{timeout:120000}),button.click()]);
     saved[key]=file.suggestedFilename();
     assert.match(saved[key],want[key],key+': '+saved[key]);
     assert.equal(await file.failure(),null,key+' saved');
     await page.waitForFunction(()=>!document.getElementById('designWorkspace').getAttribute('aria-busy')||document.getElementById('designWorkspace').getAttribute('aria-busy')==='false');
    }
    assert.ok(Object.values(saved).every(name=>/^[A-Za-z0-9._-]+\.(pdf|svg|dxf|ifc|gltf|zip|json)$/.test(name)),JSON.stringify(saved));
    assert.equal(new Set(Object.values(saved)).size,9,'nine different files: '+JSON.stringify(saved));
    assert.deepEqual(gltfLayouts,['default'],'the downloaded 3D file names no layout: it is the server\'s default');
   }
   // Owner 2026-12-24: a project with a draft opens on its model, so the page may have asked for
   // three.js by itself. Where that cannot run, all of the above was done on the steps, without it.
   if(limited){
    const studio=await page.evaluate(()=>window.ACS.memberStudioState?.()??null);
    assert.ok(!studio||studio.open===false&&studio.landing!=='studio','the plan stays where the studio cannot run: '+JSON.stringify(studio));
   }
   // 1280 px: the compact file cannot be read once. 393 px: the compact file cannot be
   // read and the server refuses the legacy one; then neither layout can be read; then
   // «إعادة محاولة عرض المجسّم» gets a readable file. Each failure leaves the plan and the retry.
   watchModel=true;unreadable=limited?0:1;refuseLegacy=!limited&&width===393?1:0;
   await page.locator('#cwShow3D').click();
   if(!limited&&width===393){
    const unreadablePanel=async why=>{
     await page.waitForFunction(()=>document.querySelector('#cwViewer .cw-viewer-fallback')&&document.querySelector('#cwStatus')?.textContent.includes('تعذّرت قراءة ملف المجسّم لهذه النسخة'));
     assert.deepEqual(modelRequests,['default','legacy'],why+': the legacy layout is asked for once, and only once');
     assert.equal(await page.locator('#cwViewer canvas').count(),0);
     assert.equal(await page.locator('#cwViewer').isVisible(),true,why+': the panel is on screen');
     assert.ok((await page.locator('#cwViewer').textContent()).includes('تعذّرت قراءة ملف المجسّم لهذه النسخة'),why+': the viewer says why');
     assert.equal(await page.locator('#cwViewer button',{hasText:'متابعة المخطط ثنائي الأبعاد'}).count(),1,why+': the plan is one press away');
     assert.equal(await page.locator('[data-format=svg]:not([data-levels])').isEnabled(),true,why+': the plan is still there');
     modelRequests.length=0;
    };
    await unreadablePanel('the legacy file refused by the server');
    assert.equal(refuseLegacy,0,'the refusal was the server\'s');
    unreadable=2;
    await page.locator('#cwViewer button',{hasText:'إعادة محاولة عرض المجسّم'}).click();
    await page.waitForFunction(()=>!document.querySelector('#cwViewer .cw-viewer-fallback'));
    await unreadablePanel('neither layout readable');
    await page.locator('#cwViewer button',{hasText:'إعادة محاولة عرض المجسّم'}).click();
   }
   if(noThree){
    await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('تعذّر تحميل المجسّم الآن'));
    assert.ok(threeRequests.length>0,'opening 3D asked for three.js');
    assert.equal(await page.locator('#cwViewer canvas').count(),0);
    assert.ok((await page.locator('#cwViewer').textContent()).includes('تعذّر تحميل المجسّم'),'the viewer says why');
    assert.equal(await page.locator('#cwShow3D').isEnabled(),true,'3D can be tried again');
    const svgAgain=page.waitForEvent('download');await page.locator('[data-format=svg]:not([data-levels])').click();
    assert.match((await svgAgain).suggestedFilename(),/\.svg$/,'file export still works after the failed 3D load');
   }else if(noWebGL){
    await page.waitForFunction(()=>document.querySelector('#cwStatus')?.textContent.includes('عرض المجسّم غير متاح'));
    assert.equal(await page.locator('#cwViewer canvas').count(),0);
    assert.equal(await page.locator('[data-format=svg]:not([data-levels])').isEnabled(),true);
   }else{
    await page.locator('#cwViewer canvas').waitFor({state:'visible',timeout:45000});
    assert.ok((await page.locator('#cwViewer canvas').boundingBox()).width>100);
    assert.deepEqual(modelRequests,width===1280?['default','legacy']:['default'],
     width===1280?'the unreadable compact file was asked for again once, in the legacy layout':'a readable file is asked for once');
    assert.ok((await page.locator('#cwStatus').textContent()).includes('هذا مجسّم النسخة المعتمدة نفسها'),'the same approved version is on screen');
    const names=await page.locator('#cwViewer .av-label').allTextContents();assert.ok(names.includes('A')&&names.includes('B'),'the connected viewer uses exact review-packet labels, not lowercase artifact room IDs');
   }
   if(limited)assert.deepEqual(modelRequests,['default'],'no WebGL or no three.js is not a file the loader could not read: nothing is asked for again');
   if(checkParallel)assert.ok(parallelObserved,'the phone exercised the real module request barrier');
   watchModel=false;
   assert.equal(await page.evaluate(()=>document.querySelector('#designWorkspace').scrollWidth>innerWidth),false);
   const revisionsBeforeChat=await page.locator('#cwRevision option').count();
   const chatReferenceRevision=await page.locator('#cwRevision').inputValue();
   await page.locator('[data-step="3"]').click();await page.locator('#cwEditApprovalConfirm').check();await page.locator('#cwChat').fill('غيّر عرض الفراغ B مع تثبيت الفراغ المقفل.');await page.locator('#cwChatSubmit').click();
   // Rule 5 (live QA 2026-12-02): «إرسال التعديل» asks first, with the edit's cost; «ليس الآن» sends nothing.
   const chatConfirm=page.locator('#cwPaidConfirm[open]');await chatConfirm.waitFor();
   const chatConfirmText=await chatConfirm.textContent();
   assert.ok(chatConfirmText.includes('التكلفة: حتى 3 طلبات للذكاء الاصطناعي، مجانًا في الفترة التجريبية')&&chatConfirmText.includes('مقاس مقترح'),chatConfirmText);
   assert.equal(await page.locator('#cwConfirmGenerate').textContent(),'أرسل التعديل');
   await page.locator('#cwCancelGenerate').click();
   await page.waitForFunction(()=>document.querySelector('#cwStatus').textContent.startsWith('لم يُرسل التعديل'));
   assert.equal(await page.locator('#cwRevision option').count(),revisionsBeforeChat,'cancelled: no edit');
   await page.locator('#cwChatSubmit').click();await chatConfirm.waitFor();await page.locator('#cwConfirmGenerate').click();
   assert.equal(await page.locator('#cwSemanticLockToggle').isDisabled(),true,'pending generation disables nested lock writes');
   await page.waitForFunction(()=>document.querySelector('#cwStatus').textContent.includes('تم حفظ المخطط'),{},{timeout:45000});
   assert.equal(await page.locator('#cwRevision option').count(),revisionsBeforeChat+1,'one chat edit must append one revision; approval itself preserves the selected version');
   assert.ok((await page.locator('#cwRevision option').allTextContents()).every(t=>!/معرّف متابعة التعديل|task:|from connected design review/.test(t)),'version names carry no follow-up id or English note');
   assert.ok((await page.locator('#cwRevision option').allTextContents()).some(t=>t.includes('معتمدة')),'the previous approval remains in history');
   await page.locator('#cwComparison').waitFor({state:'visible'});
   assert.equal(await page.locator('#cwCompareRevision').inputValue(),chatReferenceRevision,'the async receipt must select the exact source revision, not an inferred neighbor');
   assert.ok(await page.locator('#cwComparisonRows tr').count()>2);
   // Hold the real comparison response: a visible existing comparison is not
   // evidence that the latest request completed. Revision selection must stay
   // disabled until the serialized request has settled, rather than be dropped.
   let releaseComparison,comparisonTimer;comparisonPause=new Promise(resolve=>{releaseComparison=resolve;});
   const comparisonEntered=new Promise(resolve=>{comparisonStarted=resolve;});
   try{
    await page.locator('#cwCompare').click();
    await Promise.race([comparisonEntered,new Promise((resolve,reject)=>{comparisonTimer=setTimeout(()=>reject(new Error('comparison did not reach the controlled route')),10000);})]);
    assert.equal(await page.locator('#cwRevision').isDisabled(),true,'comparison cannot silently drop a concurrent revision selection');
   }finally{clearTimeout(comparisonTimer);releaseComparison();comparisonPause=null;comparisonStarted=null;}
   await page.waitForFunction(()=>document.querySelector('#designWorkspace').getAttribute('aria-busy')==='false');
   await page.locator('#cwComparison').waitFor({state:'visible'});
   const firstRevision=await page.locator('#cwRevision option').first().getAttribute('value');
   await page.locator('#cwRevision').selectOption(firstRevision);
   await page.waitForFunction(()=>document.querySelector('#cwSemanticLockStatus')?.textContent.includes('نسخة سابقة للقراءة فقط'));
   assert.equal(await page.locator('#cwSemanticLockToggle').isDisabled(),true,'a historical revision must stay read only');
   assert.equal(await page.locator('#cwRoof').isDisabled(),true,'a historical revision cannot change the current roof');
   await page.waitForFunction(()=>document.querySelector('#designWorkspace').getAttribute('aria-busy')==='false');
   assert.equal(await page.locator('#cwRevision').inputValue(),firstRevision,'the selected historical revision must finish loading');
   const beforeHistoricalClick=await workspaceState(page),roofRequests=workspaceActions.filter(action=>action==='set_roof').length;
   await page.evaluate(()=>document.querySelector('#cwRoof').dispatchEvent(new MouseEvent('click',{bubbles:true})));
   await page.waitForFunction(()=>document.querySelector('#cwStatus').textContent.includes('اختر آخر نسخة قبل تعديل السطح'));
   assert.equal(workspaceActions.filter(action=>action==='set_roof').length,roofRequests,'a forced historical roof event sends no write request');
   const afterHistoricalClick=await workspaceState(page);assert.equal(afterHistoricalClick.head,beforeHistoricalClick.head);assert.deepEqual(afterHistoricalClick.history,beforeHistoricalClick.history,'historical roof refusal preserves immutable history');
   await page.locator('#cwLogout').click();await page.locator('#acsAuthEmailToggle').waitFor({state:'visible'}); // signed out: the sign-in screen is back (email folded under its button)
   if(noWebGL)assert.ok(errors.every(e=>/WebGL context/.test(e)),JSON.stringify(errors));
   else assert.deepEqual(errors,[]);
   console.log('PASS connected workspace '+width+(noThree?' with three.js unreachable: sign-in, 2D, save, approve, SVG, recover and logout remain available; 3D says it could not load':noWebGL?' without WebGL: 2D, save, approve, SVG, recover and logout remain available':': generation, reload, lock, approval, SVG, exact 3D, chat revision, logout'));
   assert.deepEqual(routeErrors,[],'request routing failed during the case');
   closing=true;await context.close();
  }
 }catch(error){
  // Preserve the original assertion/timeout. Diagnostics are independently
  // bounded and contain only this synthetic fixture's state, never auth data.
  const evidence={case:activeCase,network:networkEvents,page_errors:pageErrors,
   backend_process:{exit_code:child.exitCode,signal:child.signalCode},backend_log:backendLog};
  if(activePage&&!activePage.isClosed()){
   let timer;
   try{evidence.ui=await Promise.race([activePage.evaluate(()=>({
    status:document.querySelector('#cwStatus')?.textContent,
    busy:document.querySelector('#designWorkspace')?.getAttribute('aria-busy'),
    active_step:document.querySelector('[data-step][aria-current]')?.dataset.step,
    review_hidden:document.querySelector('#cwReviewContent')?.hidden,
    review_panel_hidden:document.querySelector('[data-step-panel="3"]')?.hidden,
    revision:document.querySelector('#cwRevision')?.value,
    job_phase:document.querySelector('#cwJobProgress')?.dataset.phase,
    job_hidden:document.querySelector('#cwJobProgress')?.hidden,
    recover_disabled:document.querySelector('#cwRecoverJob')?.disabled,
    recover_hidden:document.querySelector('#cwRecoverJob')?.hidden
   })),new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error('UI diagnostic timeout')),2000);})]);}
   catch(e){evidence.ui_error=e.message;}finally{clearTimeout(timer);}
  }
  try{const response=await fetch('http://127.0.0.1:'+port+'/test-diagnostics',{signal:AbortSignal.timeout(2000)});evidence.backend=await response.json();}
  catch(e){evidence.backend_error=e.message;}
  const logDir=path.join(ROOT,'logs');fs.mkdirSync(logDir,{recursive:true});
  fs.writeFileSync(path.join(logDir,'connected-workspace-failure.json'),JSON.stringify(evidence,null,2));
  console.error('CONNECTED WORKSPACE FAILURE DIAGNOSTICS '+JSON.stringify(evidence));
  if(activePage&&!activePage.isClosed())try{await activePage.screenshot({path:path.join(logDir,'connected-workspace-failure.png'),fullPage:true,timeout:5000});}catch(e){console.error('Connected failure screenshot unavailable: '+e.message);}
  throw error;
 }finally{if(browser)await browser.close();child.kill('SIGTERM');fs.rmSync(tmp,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
