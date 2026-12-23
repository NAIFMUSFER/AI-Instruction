'use strict';
// Owner 2026-12-10 (option «أ»): an approved design may help ACS design for other members,
// only once its owner ticks the box when approving. The shipped page and the real workspace
// routes and store (connected_workspace_browser_server.py, which answers the three database
// functions as 20261211120000_acs_design_references.sql does and lists their calls on
// /test-references). On a 393 px phone:
//  1. the box is offered with the version to approve, and it is not ticked;
//  2. approving without ticking it sends no consent;
//  3. the next version approved with the box ticked sends one consent, for that version;
//  4. a reload reads it back, and «إيقاف استخدامه مرجعًا» withdraws it at once.
// No request reaches a provider and nothing is paid.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {spawn}=require('node:child_process');
const PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(ROOT,'netlify.toml'),'utf8'))[1];
const ORIGIN=/OFFICIAL_ORIGIN\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(PUB,'app','boot','api-base.js'),'utf8'))[1];
const MIME={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json'};
// ACS_REFERENCE_CONSENT_PORT picks the loopback port (two runs side by side need two).
const PORT=Number(process.env.ACS_REFERENCE_CONSENT_PORT||8903),BACKEND='http://127.0.0.1:'+PORT;
const delay=ms=>new Promise(r=>setTimeout(r,ms));
const PHONE={viewport:{width:393,height:852},isMobile:true,hasTouch:true};
const BOX='أسمح لـ ACS باستخدام هذا التصميم المعتمد مرجعًا لتحسين تصاميم المستخدمين الآخرين، بلا اسمي ولا اسم المشروع ولا موقعه؛ تُحفظ هندسته وبرنامج غرفه فقط، ويمكن لحسابات ACS المسجّلة قراءتها.';

async function device(browser,options){
 const context=await browser.newContext(options),page=await context.newPage(),errors=[],actions=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',async route=>{
  try{
   const request=route.request(),url=new URL(request.url());
   if(url.hostname==='acs-engine.onrender.com'){
    if(request.method()==='POST'&&/\/(?:workspace|plan\/commands)$/.test(url.pathname))actions.push(request.postDataJSON()?.action);
    return await route.fulfill({response:await route.fetch({url:BACKEND+url.pathname+url.search})});
   }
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
 return {context,page,errors,actions};
}
const statusHas=(page,text,timeout=30000)=>page.waitForFunction(t=>document.querySelector('#cwStatus')?.textContent.includes(t),text,{timeout});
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
async function workspaceState(page){return page.evaluate(async()=>{const session=await window.ACS_AUTH.freshSession();return window.ACS_AUTH.acsFetchJSON('/v1/projects/'+window.ACS.projectId+'/workspace',{action:'state'},session.access_token);});}
const references=async()=>(await fetch(BACKEND+'/test-references')).json();
async function approve(page){
 await page.locator('#cwApproveConfirm').check();await page.locator('#cwApprove').click();
 await page.locator('#cwShow3D').waitFor({state:'visible'});
}

(async()=>{
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'acs-reference-consent-'));
 const child=spawn(process.env.PYTHON||'python',['tests/remediation/connected_workspace_browser_server.py','--port',String(PORT),'--database',path.join(tmp,'plans.sqlite3')],
  {cwd:ROOT,stdio:['ignore','pipe','pipe'],env:process.env});
 let backendLog='';child.stdout.on('data',b=>{backendLog=(backendLog+b).slice(-8000);});child.stderr.on('data',b=>{backendLog=(backendLog+b).slice(-8000);});
 let browser;
 try{
  let ready=false;for(let i=0;i<60;i++){try{if((await fetch(BACKEND+'/health')).ok){ready=true;break;}}catch(e){}await delay(250);}
  assert.ok(ready,'fixture backend did not start: '+backendLog);
  browser=await PW.launch();
  const phone=await device(browser,PHONE),page=phone.page;
  await signIn(page);
  await newProject(page,'مرجع التصميم');
  // A quick generation answered by the CI stand-in (no provider).
  await page.locator('#cwBrief').waitFor({state:'visible'});
  await page.locator('#cwType').selectOption('warehouse');
  await page.locator('#cwBrief').fill('🏭 مستودع تجريبي\n٢٠ متر في ٢٠ متر\nعدد الأدوار ١');
  await page.locator('#cwReadBrief').click();
  for(const metric of ['site_width_m','site_depth_m','level_count'])await page.locator('[data-brief-metric="'+metric+'"]').click();
  await page.locator('#cwConfirmed').check();await page.locator('#cwBriefForm button[type=submit]').click();
  await page.locator('[data-step-panel="2"] [data-option="A"]').click();
  await page.locator('#cwPaidConfirm[open]').waitFor();await page.locator('#cwConfirmGenerate').click();
  await page.locator('#cwReviewContent').waitFor({state:'visible',timeout:45000});
  await page.waitForFunction(()=>document.querySelector('#cwJobProgress').hidden,null,{timeout:45000});

  // 1. Offered with the version to approve, and off.
  const row=page.locator('#cwShareRefRow'),box=page.locator('#cwShareRef'),toggle=page.locator('#cwRefToggle');
  await row.waitFor({state:'visible'});
  assert.equal((await row.textContent()).trim(),BOX);
  assert.equal(await box.isChecked(),false,'the box is not ticked until the owner ticks it');
  assert.equal(await page.locator('#cwRefBox').isVisible(),false,'nothing to withdraw before an approval');
  assert.equal(await page.evaluate(()=>document.querySelector('#designWorkspace').scrollWidth>innerWidth),false,'the card fits the phone');
  const first=await workspaceState(page);
  assert.deepEqual((await references()).calls.map(c=>c.name),['status'],'only asked whether it is shared');

  // 2. Approved without ticking it: no consent is sent.
  await approve(page);
  assert.ok(!phone.actions.includes('share_reference'),'no consent sent: '+phone.actions.join(','));
  assert.ok(!(await references()).calls.some(c=>c.name==='share'));
  assert.deepEqual((await references()).shared,[]);
  await page.locator('[data-step="3"]').click();
  await page.locator('#cwRefBox').waitFor({state:'visible'});
  assert.equal(await row.isVisible(),false,'the approved version offers no box');
  assert.equal(await toggle.textContent(),'السماح باستخدامه مرجعًا');
  assert.match(await page.locator('#cwRefNote').textContent(),/^يمكنك السماح لـ ACS باستخدام هذا التصميم المعتمد مرجعًا/);

  // 3. The next version (the roof taken off: no provider), approved with the box ticked.
  await page.locator('#cwMore').evaluate(d=>{d.open=true;});
  await page.locator('#cwRoof').click();
  await statusHas(page,'أكد إنشاء مسودة');
  await page.locator('#cwEditApprovalConfirm').check();await page.locator('#cwRoof').click();
  await page.waitForFunction(id=>document.querySelector('#cwRevision').value!==id,first.head);
  const draft=await workspaceState(page);
  assert.notEqual(draft.head,first.head);
  await row.waitFor({state:'visible'});
  assert.equal(await box.isChecked(),false,'a new version starts with the box off');
  assert.equal(await page.locator('#cwRefBox').isVisible(),false);
  await box.check();
  await approve(page);
  await statusHas(page,'أُضيف تصميمك المعتمد مرجعًا');
  const shared=await references();
  assert.deepEqual(shared.calls.filter(c=>c.name==='share').map(c=>c.revision),[draft.head],'one consent, for the version approved');
  assert.deepEqual(shared.shared,[draft.head]);
  assert.equal(phone.actions.filter(a=>a==='share_reference').length,1);
  assert.equal(phone.actions.lastIndexOf('approve')<phone.actions.indexOf('share_reference'),true,'the consent follows the approval');

  // 4. A reload reads it back; «إيقاف استخدامه مرجعًا» withdraws it at once.
  await page.reload();await statusHas(page,'مشروعك جاهز');
  await page.locator('[data-step="3"]').click();
  await page.locator('#cwRefBox').waitFor({state:'visible'});
  await page.waitForFunction(()=>document.querySelector('#cwRefToggle').textContent==='إيقاف استخدامه مرجعًا');
  assert.match(await page.locator('#cwRefNote').textContent(),/^هذه النسخة مستخدمة مرجعًا لتحسين التصاميم/);
  await toggle.click();
  await statusHas(page,'أوقفنا استخدام هذه النسخة مرجعًا');
  const withdrawn=await references();
  assert.deepEqual(withdrawn.shared,[],'withdrawn at once');
  assert.deepEqual([withdrawn.calls.at(-1).name,withdrawn.calls.at(-1).revision],['withdraw',draft.head]);
  assert.equal(await toggle.textContent(),'السماح باستخدامه مرجعًا');
  assert.equal(withdrawn.calls.filter(c=>c.name==='share').length,1,'no second consent was sent');
  assert.deepEqual(phone.errors,[],'no page errors');
  console.log('PASS reference consent on a 393 px phone: the box is off by default, an approval without it sends nothing, a ticked approval sends one consent for that version, a reload reads it back and «إيقاف استخدامه مرجعًا» withdraws it at once');
 }finally{
  if(browser)await browser.close().catch(()=>{});
  child.kill();
 }
})().catch(e=>{console.error(e);process.exit(1);});
