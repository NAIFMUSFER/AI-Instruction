'use strict';
// «أعد استيراد التصميم» in the shipped UI (owner 2026-12-01). «بيتي» was approved
// while the importer of the time dropped its loading docks, and the owner edited its
// toilets after the import. A saved design whose building.json is kept in our own
// Storage is imported again with today's importer into a new version for review: the
// button sits with the design's files, its confirmation lists the later edits it
// leaves out (cancel changes nothing), the new version opens in review naming them,
// and a second press says «لا تغيير». The workspace routes, store and review are real;
// the Managed Agents API is the offline stand-in of connected_workspace_browser_server.py
// --designer, and the re-import asks it nothing: no request reaches a provider, no key
// is read and nothing is paid.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {spawn}=require('node:child_process');
const PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(ROOT,'netlify.toml'),'utf8'))[1];
const ORIGIN=/OFFICIAL_ORIGIN\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(PUB,'app','boot','api-base.js'),'utf8'))[1];
const MIME={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json'};
// ACS_REIMPORT_UI_PORT picks the loopback port (two runs side by side need two).
const PORT=Number(process.env.ACS_REIMPORT_UI_PORT||8897),BACKEND='http://127.0.0.1:'+PORT;
// ACS_REIMPORT_UI_SHOTS, a folder for phone screenshots of the button and its confirmation.
const SHOTS=process.env.ACS_REIMPORT_UI_SHOTS||'';
const delay=ms=>new Promise(r=>setTimeout(r,ms));
const BRIEF=JSON.parse(fs.readFileSync(path.join(__dirname,'fixtures','brief_check','baiti_warehouse.json'),'utf8')).brief;
const TOILETS='تعديل أبعاد وموضع دورات المياه';

async function designer(op,extra={}){
 const response=await fetch(BACKEND+'/test-designer',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({op,...extra})});
 assert.ok(response.ok,'designer stand-in refused '+op+': '+response.status);
 return response.json();
}
async function standIn(){return (await fetch(BACKEND+'/test-designer')).json();}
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
async function workspace(page,body){return page.evaluate(async body=>{const session=await window.ACS_AUTH.freshSession();return window.ACS_AUTH.acsFetchJSON('/v1/projects/'+window.ACS.projectId+'/workspace',body,session.access_token);},body);}
const statusHas=(page,text,timeout=30000)=>page.waitForFunction(t=>document.querySelector('#cwStatus')?.textContent.includes(t),text,{timeout});
const fits=page=>page.evaluate(()=>document.querySelector('#designWorkspace').scrollWidth<=innerWidth&&document.documentElement.scrollWidth<=innerWidth);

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
}
// The design files of the version shown, once the page has asked for them again.
async function reopen(page){
 const listed=page.waitForResponse(r=>r.url().endsWith('/workspace')&&r.request().postDataJSON()?.action==='designer_files');
 await page.locator('#cwReload').click();
 await listed;
 await page.locator('#cwDesignFiles').waitFor({state:'visible'});
}

async function reimport(page){
 await newProject(page,'بيتي');
 // 1. The warehouse is designed (the stand-in stopped at its budget before the grader
 // finished, as «بيتي»'s run did) and saved as V1; its files are kept in our Storage.
 await page.locator('#cwDesigner').waitFor({state:'visible'});
 await page.locator('#cwBrief').fill(BRIEF);
 // The description asks for forklifts without a count. The confirmation says so, and
 // «أعدّل وصفي» opens the question on the review card, answered in one press.
 await page.locator('#cwDesignFull').click();await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
 assert.match(await page.locator('#cwPaidConfirmDoubts').textContent(),/كم رافعة تحتاج/);
 await page.locator('#cwEditRequest').click();
 const fleet=page.locator('[data-question="forklift"]');
 await fleet.getByRole('button',{name:'ثلاث رافعات',exact:true}).click();
 assert.match(await page.locator('#cwBrief').inputValue(),/عدد الرافعات/);
 await page.locator('#cwClarifications dialog').getByRole('button',{name:'إغلاق',exact:true}).click();
 const answer=page.waitForResponse(r=>r.url().endsWith('/workspace')&&r.request().postDataJSON()?.action==='design');
 await page.locator('#cwDesignFull').click();await page.locator('#cwPaidConfirm').waitFor({state:'visible'});await page.locator('#cwConfirmGenerate').click();
 const {job}=await (await answer).json();
 await page.waitForFunction(()=>document.querySelector('#cwJobProgress')?.dataset.phase==='LAYOUT',null,{timeout:30000});
 await designer('finish',{building:'baiti',stale:true});
 await statusHas(page,'اكتمل التصميم الكامل وحُفظ كنسخة جديدة',60000);
 const folder=(await page.evaluate(()=>window.ACS.projectId))+'/'+job.id+'/';
 await storedDesign(folder);
 const v1=(await workspace(page,{action:'state'})).head;
 // 2. The owner's own edit after the import, as «بيتي»'s toilets (V2).
 const edited=await workspace(page,{action:'edit_geometry',expected_head:v1,room_ref:['level_0','level_0_toilet_1'],rect:[65.6,53.5,2,4.2]});
 assert.equal(edited.history.at(-1).note,TOILETS);
 const v2=edited.head;
 await reopen(page);
 // 3. The button sits with the design's files, offered because its building.json is kept.
 const button=page.locator('#cwDesignReimport button');
 await button.waitFor({state:'visible'});
 assert.equal(await button.textContent(),'أعد استيراد التصميم');
 assert.match(await page.locator('#cwDesignReimport p').textContent(),/لا يُستدعى الذكاء الاصطناعي/);
 assert.equal(await fits(page),true,'the files card and its button fit 393 px');
 if(SHOTS){fs.mkdirSync(SHOTS,{recursive:true});await page.locator('#cwDesignFiles').screenshot({path:path.join(SHOTS,'reimport-button-393.png')});}
 const before=await standIn(),read=(await designObjects()).reads[folder+'file_bld0000001']||0;
 // 4. The confirmation lists the later edit it leaves out; cancelling changes nothing.
 await button.click();
 await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
 assert.equal(await page.locator('#cwPaidConfirmTitle').textContent(),'إعادة استيراد التصميم؟');
 const text=await page.locator('#cwPaidConfirmText').textContent();
 for(const part of ['للنسخة 1','بالمستورد الحالي','لا يُستدعى الذكاء الاصطناعي، فهو بلا تكلفة',
   'ستُفقد هذه التعديلات اللاحقة من النسخة الجديدة: النسخة 2 «'+TOILETS+'».','تبقى في سجل النسخ'])
  assert.ok(text.includes(part),'the confirmation says «'+part+'»: '+text);
 assert.equal(await page.locator('#cwConfirmGenerate').textContent(),'أعد الاستيراد دون هذه التعديلات');
 if(SHOTS)await page.screenshot({path:path.join(SHOTS,'reimport-confirm-393.png')});
 await page.locator('#cwCancelGenerate').click();
 await statusHas(page,'لم يُعد استيراد التصميم، ولم يتغيّر شيء.');
 assert.equal((await workspace(page,{action:'state'})).head,v2,'cancelled: no version');
 // 5. Confirmed: a new version opens in review, naming the edit it left out.
 await button.click();await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
 const saved=page.waitForResponse(r=>r.url().endsWith('/workspace')&&r.request().postDataJSON()?.action==='reimport_design'&&r.request().postDataJSON()?.confirmed===true);
 await page.locator('#cwConfirmGenerate').click();
 const sent=(await saved).request().postDataJSON();
 assert.deepEqual([sent.job_id,sent.expected_head,sent.later_edits],[job.id,v2,[v2]],'confirmed against the head and the edit it listed');
 await statusHas(page,'أُعيد استيراد التصميم وحُفظ نسخة جديدة؛ راجعها قبل الاعتماد. لم تُنقل إليها تعديلاتك اللاحقة (النسخة 2 «'+TOILETS+'»)');
 const view=await workspace(page,{action:'state'});
 assert.equal(view.history.length,3);
 assert.equal(view.history.at(-1).note,'تصميم ACS Designer · إعادة استيراد · reimport:'+job.id);
 assert.deepEqual(view.history.slice(0,2).map(h=>h.revision_id),[v1,v2],'the earlier versions are kept');
 await page.locator('#cwReviewContent').waitFor({state:'visible'});
 assert.equal(await page.locator('[data-step="3"]').getAttribute('aria-current'),'step','it opens in the review');
 assert.equal(await page.locator('#cwRevision').inputValue(),view.head);
 assert.ok((await page.locator('#cwRevision option:checked').textContent()).includes('تصميم المصمّم الذكي · إعادة استيراد'),'the version list names it in Arabic, without its marker');
 assert.ok((await page.locator('#cwAssumptions li').first().textContent()).startsWith('أُعيد استيراد التصميم من ملف المصمم المحفوظ، ولم تُنقل إليه تعديلاتك اللاحقة: النسخة 2 «'+TOILETS+'»'));
 const codes=(view.review_findings||[]).map(f=>f.code);
 assert.ok(!codes.includes('WAREHOUSE_NO_LOADING_DOORS')&&!codes.includes('WAREHOUSE_DOCKS_FEWER_THAN_STATED'),'its docks are there: '+codes);
 // The grader stopped at the budget. Re-import must keep that verdict, and a
 // full design whose match is unverified cannot be approved by ticking a box.
 assert.equal(view.authority.grader.verdict,'unfinished');
 assert.equal(view.authority.can_approve_concept,false);
 assert.match(view.authority.brief_match_block,/توجد فروق|لم تثبت مطابقة/);
 assert.equal(await page.locator('#cwApprovalNote').textContent(),view.authority.brief_match_block);
 assert.equal(await page.locator('#cwGraderAckRow').isHidden(),true);
 assert.equal(await page.locator('#cwApproveConfirmRow').isHidden(),true);
 assert.equal(await page.locator('#cwApprove').isDisabled(),true);
 const refusal=await page.evaluate(async body=>{
  const session=await window.ACS_AUTH.freshSession();
  try{
   await window.ACS_AUTH.acsFetchJSON('/v1/projects/'+window.ACS.projectId+'/plan/commands',body,session.access_token);
   return 'approved';
  }catch(error){return error.code;}
 },{action:'approve',expected_head:view.head,confirmed:true,acknowledge_concept_only:true,
   acknowledge_grader_unfinished:true,acknowledge_unmet:(view.differences||[]).map(line=>line.key)});
 assert.equal(refusal,'PLAN_NOT_READY','the server enforces the same block even with all acknowledgements');
 const unchanged=await workspace(page,{action:'state'});
 assert.equal(unchanged.head,view.head);
 assert.deepEqual(unchanged.history,view.history,'the refused approval leaves all three versions untouched');
 const after=await standIn();
 assert.deepEqual(after.content_reads,before.content_reads,'no file was asked of the provider');
 assert.equal(after.sessions.length,before.sessions.length,'no session was opened');
 assert.ok(((await designObjects()).reads[folder+'file_bld0000001']||0)>read,'building.json was read from our storage');
 // 6. Pressed again on the re-imported version: nothing later to lose, and «لا تغيير».
 await page.locator('#cwDesignReimport button').waitFor({state:'visible'});
 await page.locator('#cwDesignReimport button').click();await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
 assert.ok(!(await page.locator('#cwPaidConfirmText').textContent()).includes('ستُفقد'),'no later edit is listed');
 assert.equal(await page.locator('#cwConfirmGenerate').textContent(),'أعد استيراد التصميم');
 await page.locator('#cwConfirmGenerate').click();
 await statusHas(page,'لا تغيير: إعادة استيراد التصميم بالمستورد الحالي تعطي النسخة الحالية نفسها، فلم تُحفظ نسخة جديدة.');
 assert.equal((await workspace(page,{action:'state'})).history.length,3,'no version is saved');
 assert.equal(await fits(page),true);
 console.log('PASS re-import at 393px: offered with the stored files, the later edit listed and kept out, cancel changes nothing, the new version opens in review with its gates, a second press says «لا تغيير», nothing asked of the provider');
}

(async()=>{
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'acs-reimport-ui-'));
 const child=spawn(process.env.PYTHON||'python',['tests/remediation/connected_workspace_browser_server.py','--port',String(PORT),'--database',path.join(tmp,'plans.sqlite3'),'--designer'],{cwd:ROOT,stdio:['ignore','pipe','pipe'],env:process.env});
 let backendLog='';const appendBackend=b=>{backendLog=(backendLog+String(b)).slice(-12000);};
 child.stdout.on('data',appendBackend);child.stderr.on('data',appendBackend);
 let browser,page;
 const errors=[],routeErrors=[];let closing=false;
 try{
  let ready=false;for(let i=0;i<60;i++){try{if((await fetch(BACKEND+'/health')).ok){ready=true;break;}}catch(e){}await delay(250);}
  assert.ok(ready,'fixture backend did not start: '+backendLog);
  browser=await PW.launch({headless:true,args:['--no-sandbox','--enable-unsafe-swiftshader']});
  const context=await browser.newContext({viewport:{width:393,height:900},acceptDownloads:true});page=await context.newPage();
  page.on('pageerror',e=>errors.push(e.message.slice(0,1000)));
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
   }catch(error){
    // A poll in flight when the context closes: teardown, not product behaviour.
    if(closing||page.isClosed())return;
    routeErrors.push(String(error?.message||error).slice(0,500));
    try{await route.abort('failed');}catch(_){}
   }
  });
  await signIn(page);
  await reimport(page);
  assert.deepEqual(errors,[],'no page errors');
  assert.deepEqual(routeErrors,[],'request routing failed');
  closing=true;await context.close();
 }catch(error){
  // Bounded diagnostics of this synthetic fixture only, never auth data or a provider payload.
  const evidence={backend_process:{exit_code:child.exitCode,signal:child.signalCode},backend_log:backendLog,page_errors:errors};
  if(page&&!page.isClosed()){
   try{evidence.ui=await page.evaluate(()=>({status:document.querySelector('#cwStatus')?.textContent,
    step:document.querySelector('[data-step][aria-current]')?.dataset.step,revision:document.querySelector('#cwRevision')?.value,
    files:[...document.querySelectorAll('#cwDesignFileList button')].map(b=>b.textContent),
    reimport:document.querySelector('#cwDesignReimport')?.textContent}));}catch(e){evidence.ui_error=e.message;}
  }
  try{evidence.backend=await (await fetch(BACKEND+'/test-diagnostics',{signal:AbortSignal.timeout(2000)})).json();}catch(e){evidence.backend_error=e.message;}
  const logDir=path.join(ROOT,'logs');fs.mkdirSync(logDir,{recursive:true});
  fs.writeFileSync(path.join(logDir,'designer-reimport-failure.json'),JSON.stringify(evidence,null,2));
  console.error('DESIGNER REIMPORT FAILURE DIAGNOSTICS '+JSON.stringify(evidence).slice(0,6000));
  if(page&&!page.isClosed())try{await page.screenshot({path:path.join(logDir,'designer-reimport-failure.png'),fullPage:true,timeout:5000});}catch(e){}
  throw error;
 }finally{if(browser)await browser.close();child.kill('SIGTERM');fs.rmSync(tmp,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
