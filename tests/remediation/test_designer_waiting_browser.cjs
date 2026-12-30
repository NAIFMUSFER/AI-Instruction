'use strict';
// Launch test 2026-12-02: waiting for a full design, and opening it elsewhere.
//  - On a phone, after confirming a full design, the progress card was above the
//    screen.
//  - Another device that opened the project while the design ran showed an empty
//    description, «لا يوجد مخطط بعد» in step ٣ and the paid quick alternatives in
//    step ٢, and its clock counted from when that page opened.
//  - The dialog said «١٥ إلى ٣٠» and the card «15 إلى 30»; the card said «قبل 0
//    ثانية» and «قبل 3 ثانية»; and one phase line ran for 34 minutes.
//  - After signing in, the account's oldest project opened, not the one used last.
// The shipped UI and the real workspace routes, store and review, with the offline
// Managed Agents stand-in of connected_workspace_browser_server.py --designer: no
// request reaches a provider and nothing is paid. The sessions move only when this
// test says so (POST /test-designer).
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {spawn}=require('node:child_process');
const PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(ROOT,'netlify.toml'),'utf8'))[1];
const ORIGIN=/OFFICIAL_ORIGIN\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(PUB,'app','boot','api-base.js'),'utf8'))[1];
const MIME={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json'};
// ACS_DESIGNER_WAIT_PORT picks the loopback port (two runs side by side need two).
const PORT=Number(process.env.ACS_DESIGNER_WAIT_PORT||8899),BACKEND='http://127.0.0.1:'+PORT;
const delay=ms=>new Promise(r=>setTimeout(r,ms));
// ACS_DESIGNER_WAIT_SHOTS, a folder for screenshots of the waiting screens.
const SHOTS=process.env.ACS_DESIGNER_WAIT_SHOTS||'';
const shot=async(page,name)=>{if(SHOTS){fs.mkdirSync(SHOTS,{recursive:true});await page.screenshot({path:path.join(SHOTS,name+'.png')});}};
const BRIEF='فيلا سكنية من دورين على أرض ٢٠×٣٠ م، مجلس رجال قرب المدخل، أربع غرف نوم ومطبخ مغلق.';
const PHONE={viewport:{width:393,height:852},isMobile:true,hasTouch:true};

async function designer(op){
 const response=await fetch(BACKEND+'/test-designer',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({op})});
 assert.ok(response.ok,'designer stand-in refused '+op+': '+response.status);
 return response.json();
}
const isWorkspace=(request,action)=>request.url().endsWith('/workspace')&&request.method()==='POST'&&request.postDataJSON()?.action===action;
const statusHas=(page,text,timeout=30000)=>page.waitForFunction(t=>document.querySelector('#cwStatus')?.textContent.includes(t),text,{timeout});
// The two requested storeys plus an unrequested annex produce one measured
// difference, and the match with his description stays unproved: both are told, and wait for his word.
const SAVED='حُفظ المخطط نسخةً جديدة. فيه فرق واحد عن وصفك كما قرأناه: اقرأه في «اعتماد المخطط»، ثم اعتمده كما هو أو اطلب إصلاحه.';
async function savedDraft(page){
 await statusHas(page,SAVED,60000);
 assert.ok((await page.locator('#cwStatus').textContent()).includes('هذه نسخة مسودة. لم نتأكد من مطابقة كل تفاصيل وصفك للمخطط.'));
 assert.match(await page.locator('#cwApprovalNote').textContent(),/مطابقة وصفك كاملًا لم تثبت/);
 assert.equal(await page.locator('#cwGraderAckRow').isVisible(),true);
 assert.equal(await page.locator('#cwDifferencesTitle').textContent(),'فرق واحد بين وصفك والتصميم');
 assert.deepEqual(await page.locator('#cwDifferences .cw-diff-said').allTextContents(),
  ['كتبتَ: «فيلا سكنية من دورين على أرض ٢٠×٣٠ م». فهمنا: دوران. في التصميم: دوران وملحق علوي.']);
 assert.equal(await page.locator('#cwApprove').isDisabled(),true);
}
const phaseIs=(page,phase)=>page.waitForFunction(p=>document.querySelector('#cwJobProgress')?.dataset.phase===p,phase,{timeout:30000});

async function device(browser,options){
 const context=await browser.newContext({...options,acceptDownloads:true}),page=await context.newPage(),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',async route=>{
  try{
   const request=route.request(),url=new URL(request.url());
   if(url.hostname==='acs-engine.onrender.com')return await route.fulfill({response:await route.fetch({url:BACKEND+url.pathname+url.search})});
   if(url.origin!==ORIGIN)return await route.abort();
   // Studio step 5: a project whose version is approved or the designer's draft opens in the studio
   // by itself (test_member_studio_land_browser.cjs). Its files are left unreachable here, so the
   // project stays on the steps this suite checks, as it does where the studio cannot run.
   if(url.pathname==='/app/core/stairs.mjs')return await route.abort('failed');
   const f=path.resolve(PUB,'.'+(url.pathname==='/'?'/index.html':url.pathname));
   if(!f.startsWith(PUB+path.sep)||!fs.existsSync(f)||!fs.statSync(f).isFile())return await route.fulfill({status:404,body:''});
   return await route.fulfill({status:200,headers:{'content-type':MIME[path.extname(f)]||'application/octet-stream','content-security-policy':CSP,'x-content-type-options':'nosniff'},body:fs.readFileSync(f)});
  }catch(error){if(!page.isClosed())try{await route.abort('failed');}catch(_){}}
 });
 return {context,page,errors};
}
async function signIn(page){
 await page.goto(ORIGIN+'/?signin=1');
 await page.locator('#acsAuthEmailToggle').click();await page.locator('#lgEmail').fill('fixture@example.test');await page.locator('#lgPassword').fill('fixture-password');await page.locator('#lgGo').click();
 await page.waitForFunction(()=>document.querySelector('#cwProject option:checked')&&!document.querySelector('#designWorkspace')?.classList.contains('cw-loading'),null,{timeout:30000});
}
async function newProject(page,name){
 await page.locator('#cwNewProject').click();
 await page.locator('#cwProjectName').fill(name);
 await Promise.all([page.waitForEvent('framenavigated',frame=>frame===page.mainFrame()),page.locator('#cwNewProjectForm button[type=submit]').click()]);
 await statusHas(page,'مشروعك جاهز');
}
const inView=(page,selector)=>page.locator(selector).evaluate(n=>{const r=n.getBoundingClientRect();return r.height>0&&r.top>=0&&r.top<innerHeight-40;});

(async()=>{
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'acs-designer-wait-'));
 const child=spawn(process.env.PYTHON||'python',['tests/remediation/connected_workspace_browser_server.py','--port',String(PORT),'--database',path.join(tmp,'plans.sqlite3'),'--designer'],
  {cwd:ROOT,stdio:['ignore','pipe','pipe'],env:{...process.env,ACS_RL_GEN_HOUR:'40'}});
 let backendLog='';child.stdout.on('data',b=>{backendLog=(backendLog+b).slice(-8000);});child.stderr.on('data',b=>{backendLog=(backendLog+b).slice(-8000);});
 let browser;
 try{
  let ready=false;for(let i=0;i<60;i++){try{if((await fetch(BACKEND+'/health')).ok){ready=true;break;}}catch(e){}await delay(250);}
  assert.ok(ready,'fixture backend did not start: '+backendLog);
  browser=await PW.launch();
  // 1. The phone that starts the design.
  const phone=await device(browser,PHONE),page=phone.page;
  await signIn(page);
  await newProject(page,'انتظار التصميم');
  await page.locator('#cwDesigner').waitFor({state:'visible'});
  assert.match(await page.locator('.cw-designer-time').textContent(),/20 إلى 37 دقيقة/,'the usual time is said above the brief');
  await page.locator('#cwBrief').fill(BRIEF);
  await page.locator('#cwDesignFull').scrollIntoViewIfNeeded();
  await page.locator('#cwDesignFull').click();
  await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
  const dialog=await page.locator('#cwPaidConfirmText').textContent();
  assert.match(dialog,/20 إلى 37 دقيقة/,'the confirmation says the usual time as the card does: '+dialog);
  for(const text of [dialog,await page.locator('.cw-designer-time').textContent()])assert.doesNotMatch(text,/[٠-٩]/,'one digit style for the design\'s time: '+text);
  const started=page.waitForResponse(response=>isWorkspace(response.request(),'design'));
  await page.locator('#cwConfirmGenerate').click();
  const {job}=await (await started).json();
  assert.equal(job.state,'RUNNING');
  await delay(1200);
  assert.ok(await inView(page,'#cwJobProgress'),'on a phone the progress card is on the screen after the start');
  assert.ok(await inView(page,'#cwJobPhase'),'and its phase line');
  await shot(page,'phone-after-confirm');
  await phaseIs(page,'LAYOUT');
  // «قبل 0 ثانية» / «قبل 3 ثانية»: never; a fresh answer is «الآن».
  await delay(1500);
  const beat=await page.locator('#cwJobHeartbeat').textContent();
  assert.match(beat,/آخر تحديث من الخادم (الآن|قبل \d+ ثوانٍ)\./,'the last answer is said in Arabic counting: '+beat);
  assert.doesNotMatch(beat,/قبل ([0-9]|10) ثانية/,beat);
  // 2. The grader's rounds under the one phase line.
  await designer('review');
  await phaseIs(page,'REVIEW');
  await page.waitForFunction(()=>document.querySelector('#cwJobStep')?.textContent==='المراجعة المستقلة: الجولة 1 من 3.',null,{timeout:30000});
  await designer('revise');
  await phaseIs(page,'LAYOUT');
  await page.waitForFunction(()=>/أعاد المقيّم المستقل التصميم للتحسين بعد الجولة 1 من 3/.test(document.querySelector('#cwJobStep')?.textContent||''),null,{timeout:30000});
  await shot(page,'phone-revising');
  // 3. A desktop that signs in while it runs: the project used last opens and shows the running design.
  await delay(2000);
  const desk=await device(browser,{viewport:{width:1280,height:900}}),other=desk.page;
  await signIn(other);
  assert.equal(await other.locator('#cwProject option:checked').textContent(),'انتظار التصميم','sign-in opens the project used last, not the oldest');
  await other.locator('#cwJobProgress').waitFor({state:'visible'});
  // Round 5 (2026-12-07): «إنشاء المشروع» stood greyed out with no word while the design ran.
  await other.locator('#cwNewProject').click();
  assert.equal(await other.locator('#cwNewProjectForm button[type=submit]').isDisabled(),true,'no new project while this one\'s design runs');
  assert.equal(await other.locator('#cwNewProjectWhy').isVisible(),true,'and the reason stands beside the button');
  const why=await other.locator('#cwNewProjectWhy').textContent();
  assert.match(why,/^يتاح إنشاء مشروع جديد بعد انتهاء العمل الجاري في هذا المشروع\./,why);
  assert.doesNotMatch(why,/[A-Za-z]/,'in plain Arabic: '+why);
  await other.locator('#cwCancelProject').click();
  assert.equal(await other.locator('#cwBrief').inputValue(),BRIEF,'the description the design was given is in its box');
  const seconds=Number(await other.locator('#cwJobElapsed').getAttribute('data-seconds'));
  assert.ok(seconds>=4,'the clock counts from the job\'s start, not from this page: '+seconds);
  assert.match(await other.locator('#cwJobElapsed').textContent(),/^الوقت منذ إرسال الطلب: /,'and says so');
  await other.locator('[data-step="2"]').click();
  assert.equal(await other.locator('[data-option="A"]').isVisible(),false,'no paid quick alternative is offered while the design runs');
  assert.equal(await other.locator('#cwRunningNote').isVisible(),true);
  assert.match(await other.locator('#cwRunningNote').textContent(),/يجري الآن تصميم كامل لهذا المشروع/);
  await shot(other,'desktop-step2-running');
  await other.locator('[data-step="3"]').click();
  const review=await other.locator('[data-step-panel="3"]').innerText();
  assert.ok(!review.includes('لا يوجد مخطط بعد'),'step ٣ does not say there is no plan: '+review);
  assert.match(review,/التصميم الكامل جارٍ/);
  await shot(other,'desktop-step3-running');
  // 4. It finishes: both devices leave the waiting state.
  await designer('finish');
  // Both devices poll automatically. The desktop can finish first and
  // hide its refresh button before the phone has observed completion.
  await Promise.all([page,other].map(savedDraft));
  assert.equal(await other.locator('#designWorkspace').evaluate(n=>n.classList.contains('cw-job-running')),false);
  await other.locator('#cwNewProject').click();
  await other.waitForFunction(()=>!document.querySelector('#cwNewProjectForm button[type=submit]').disabled);
  assert.equal(await other.locator('#cwNewProjectWhy').isVisible(),false,'the reason goes with the job');
  await other.locator('#cwCancelProject').click();
  await other.locator('[data-step="2"]').click();
  assert.equal(await other.locator('#cwRunningNote').isVisible(),false,'the note goes with the job');
  // 5. Audit UXD-13: the server writes the job and opens the designer's session before it
  //    answers; here that answer is lost (a 504 after the server took the start). The page
  //    follows the same job by itself, with no second start and no press.
  await newProject(other,'تأكيد ضائع');
  await other.locator('#cwBrief').fill(BRIEF);
  let starts=0;
  await other.route(url=>url.hostname==='acs-engine.onrender.com',async route=>{
   const request=route.request();
   if(!isWorkspace(request,'design'))return route.fallback();
   starts++;const url=new URL(request.url());
   await route.fetch({url:BACKEND+url.pathname+url.search});   // the server takes the start
   return route.fulfill({status:504,contentType:'application/json',body:JSON.stringify({error:{code:'UPSTREAM_TIMEOUT',message:'انتهت مهلة الرد.'}})});
  });
  await other.locator('#cwDesignFull').scrollIntoViewIfNeeded();
  await other.locator('#cwDesignFull').click();
  await other.locator('#cwPaidConfirm').waitFor({state:'visible'});
  await other.locator('#cwConfirmGenerate').click();
  await statusHas(other,'نتحقق من حالة التصميم تلقائيًا');
  await other.waitForFunction(()=>['UNDERSTANDING','LAYOUT','REVIEW'].includes(document.querySelector('#cwJobProgress')?.dataset.phase),null,{timeout:30000});
  await designer('finish');
  await savedDraft(other);
  assert.equal(starts,1,'one start only: the lost answer is followed, not sent again');
  assert.deepEqual([...phone.errors,...desk.errors],[]);
  await phone.context.close();await desk.context.close();
  console.log('PASS waiting for a full design: the card in view on a phone, one digit style, «الآن» not «قبل 0 ثانية», the grader\'s rounds; another device opens it with its brief, its clock, no quick alternatives and no «لا يوجد مخطط بعد»; a start whose answer is lost is followed by itself');
 }catch(error){console.error('BACKEND LOG '+backendLog.slice(-3000));throw error;}
 finally{if(browser)await browser.close();child.kill('SIGTERM');fs.rmSync(tmp,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
