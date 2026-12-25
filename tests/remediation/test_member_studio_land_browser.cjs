'use strict';
// Studio step 5 (owner 2026-12-17: «ابغى التصميم كامل سهل زي كذا», one engine): the studio is the
// signed-in member's main screen (ui/member-studio.mjs land). In the shipped UI, with the real
// workspace routes, store, review and approval (connected_workspace_browser_server.py, its
// provider and designer the offline stand-ins), at 393 × 852 and 1440 × 900 (device scale 1):
//  (a) a project whose current version is approved opens in the studio, on «مشروعي»;
//  (b) the same for a designer's draft: when its design finishes, and when the project is opened
//      again in a new visit;
//  (c) a project with no version opens on its description, as before; a quick draft opens in the
//      studio from its own saved plan (owner 2026-12-24), its review one press away;
//  (d) «الخطوات التفصيلية» in the studio's bar returns to the steps, which still work (a file, the
//      3D step); the project is not put back in the studio in that visit (a reload) until the
//      member opens it there himself;
//  (f) a ready design opened in an empty project (free, no provider) shows as a draft in the
//      studio by itself, and again in a new visit; its review is one press away;
//  (e) a studio that cannot run here (its files unreachable) leaves the project on its steps.
// Every case: no page error, no console error, no request leaves the page's origin or the
// fixture backend, the landing asks the workspace reads only and starts nothing paid.
// ACS_MEMBER_LAND_OUTPUT: the folder for the screenshots (default: under the system's temp).
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {spawn}=require('node:child_process');
const PW=require('../../tools/pw_chromium.js');
const {readText}=require('../lib/fixture_files.js');
const {publicResponse}=require('../lib/public_site.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(readText(path.join(ROOT,'netlify.toml')))[1];
// Sign-in works only on the official site's origin (any other is a preview copy).
const ORIGIN=/OFFICIAL_ORIGIN\s*=\s*"([^"]+)"/.exec(readText(path.join(PUB,'app','boot','api-base.js')))[1];
const PORT=Number(process.env.ACS_MEMBER_LAND_PORT||8975);
const OUTPUT=process.env.ACS_MEMBER_LAND_OUTPUT||path.join(os.tmpdir(),'acs-member-land');
const PHONE={width:393,height:852},DESKTOP={width:1440,height:900};
const VILLA_BRIEF='فيلا سكنية من دورين وملحق علوي على أرض ٢٠×٣٠ م، مجلس رجال قرب المدخل، أربع غرف نوم ومصعد.';
// What the workspace may be asked while a project opens and lands: reads only.
const READS=new Set(['state','artifact','designer_files','designer_file','review_packet','jobs','job','projects','generated_versions','design_rows','list','reference_status','ready_examples','draft_model','brief_read_latest']);
const BACK='الخطوات التفصيلية';
const delay=ms=>new Promise(r=>setTimeout(r,ms));

const statusHas=(page,text,timeout=30000)=>page.waitForFunction(t=>document.querySelector('#cwStatus')?.textContent.includes(t),text,{timeout});
async function workspace(page,body){return page.evaluate(async body=>{const session=await window.ACS_AUTH.freshSession();return window.ACS_AUTH.acsFetchJSON('/v1/projects/'+window.ACS.projectId+'/workspace',body,session.access_token);},body);}
const stats=async backend=>(await fetch(backend+'/test-stats')).json();
async function shot(page,ctx,name){fs.mkdirSync(OUTPUT,{recursive:true});const file=path.join(OUTPUT,name+'-'+ctx.width+'.png');await page.screenshot({path:file});ctx.shots.push(file);return file;}
const idle=page=>page.waitForFunction(()=>document.querySelector('#designWorkspace').getAttribute('aria-busy')==='false',null,{timeout:60000});
const stepOnScreen=page=>page.evaluate(()=>document.querySelector('[data-step][aria-current]')?.dataset.step||null);

async function signIn(page,press){
 await page.goto(ORIGIN+'/?signin=1');
 await press('#acsAuthEmailToggle');await page.locator('#lgEmail').fill('fixture@example.test');await page.locator('#lgPassword').fill('fixture-password');await press('#lgGo');
 await statusHas(page,'مشروعك جاهز');
}
// The project's landing, once it has settled: the studio, or the steps, and why.
async function landed(page,timeout=120000){
 await page.waitForFunction(()=>{const s=window.ACS?.memberStudioState?.();return !!s&&(s.landing==='studio'||s.landing==='steps');},null,{timeout});
 return page.evaluate(()=>window.ACS.memberStudioState());
}
async function waitOpen(page,timeout=120000){
 await page.waitForFunction(()=>window.ACS?.memberStudioState?.()?.open===true,null,{timeout});
 await page.waitForFunction(()=>(window.ACS.guestRenderStats?.().draws||0)>1,null,{timeout:30000});
}
async function waitSteps(page){
 await page.waitForFunction(()=>window.ACS?.memberStudioState?.()?.open===false&&document.body.classList.contains('acs-connected')&&!document.getElementById('designWorkspace').hidden,null,{timeout:15000});
}
// A quick draft of the fixture provider (two flats), from the project's description.
async function quickDraft(page,press){
 await page.locator('#cwBrief').waitFor({state:'visible'});
 await page.locator('#cwType').selectOption('residential');
 await page.locator('#cwBrief').fill('🏡 مشروع سكني تجريبي؛ عرض الموقع ٢٠ متر؛ عمق الموقع ٢٠ متر؛ عدد الأدوار ١');
 await press('#cwReadBrief');
 for(const metric of ['site_width_m','site_depth_m','level_count'])await press('[data-brief-metric="'+metric+'"]');
 await page.locator('#cwUnits').fill('2');await page.locator('#cwUnitsScope').selectOption('total');
 await page.locator('#cwConfirmed').check();await press('#cwBriefForm button[type=submit]');
 await page.locator('[data-option="A"]').waitFor({state:'visible'});
 await press('[data-option="A"]');
 await page.locator('#cwPaidConfirm').waitFor({state:'visible'});await press('#cwConfirmGenerate');
 await page.locator('#cwReviewContent').waitFor({state:'visible',timeout:60000});
 await page.waitForFunction(()=>document.querySelector('#cwJobProgress').hidden&&document.querySelector('#designWorkspace').getAttribute('aria-busy')==='false');
}
async function approve(page,press){
 await page.locator('#cwApproveConfirm').check();await press('#cwApprove');
 await page.locator('#cwShow3D').waitFor({state:'visible'});
 await idle(page);
}

// The page as the member sees it, read in one go.
const view=page=>page.evaluate(()=>{
 const shown=node=>!!node&&getComputedStyle(node).display!=='none'&&getComputedStyle(node).visibility!=='hidden'&&!!(node.offsetWidth||node.offsetHeight||node.getClientRects().length);
 const tab=document.getElementById('acsTabMember'),panel=document.getElementById('acsPanelMember'),back=document.getElementById('memberBack');
 return {state:window.ACS.memberStudioState(),open:document.body.classList.contains('acs-member-open'),connected:document.body.classList.contains('acs-connected'),
  workspaceHidden:!!document.getElementById('designWorkspace')?.hidden,canvasShown:shown(document.querySelector('#app canvas')),
  tab:{selected:tab?.getAttribute('aria-selected')??null,text:tab?.textContent??null,first:!!tab&&tab.parentElement.querySelector('button[role=tab]')===tab},
  panelShown:!!panel&&!panel.classList.contains('acs-hidden'),shownLine:document.getElementById('mpShown')?.textContent??null,note:document.getElementById('memberStudioNote')?.textContent??null,
  dock:document.querySelector('#panelToggle .mobile-label')?.textContent??null,
  back:shown(back)?back.textContent:null,backLabel:back?.getAttribute('aria-label')??null,
  saveStatus:document.getElementById('guestSaveStatus')?.textContent?.trim()??null,
  inPanel:['cwApprove','cwChatForm','cwIssues','cwStatus'].filter(id=>!!document.getElementById(id)?.closest('#acsPanelMember')),
  inWorkspace:['cwApprove','cwChatForm','cwIssues','cwStatus'].filter(id=>!!document.getElementById(id)?.closest('#designWorkspace')),
  viewerCanvases:document.querySelectorAll('#cwViewer canvas').length,glCanvases:window.__acsGlCanvases(),
  pageWide:document.documentElement.scrollWidth>innerWidth};
});
function assertStudio(v,{version,draft,ready,own}){
 assert.equal(v.open,true,'the studio is on screen');assert.equal(v.connected,false);
 assert.equal(v.workspaceHidden,true,'the steps wait behind it');
 assert.equal(v.canvasShown,true,'the studio\'s canvas is shown');
 assert.equal(v.state.draft,draft);assert.equal(v.state.version,version);
 assert.deepEqual(v.tab,{selected:'true',text:'مشروعي',first:true},'«مشروعي», the panel\'s first tab, is selected');
 assert.equal(v.panelShown,true,'its panel is the one shown');
 assert.equal(v.shownLine,ready?'في الاستوديو: مجسّم التصميم الجاهز، مسودة النسخة '+version+'، قبل الاعتماد. الأقسام أدناه لهذه النسخة.':own?'في الاستوديو: مجسّم مسودة النسخة '+version+'، قبل الاعتماد. الأقسام أدناه لهذه النسخة.':draft?'في الاستوديو: مجسّم المصمم لمسودة النسخة '+version+'، قبل الاعتماد. الأقسام أدناه لهذه النسخة.':'في الاستوديو: النسخة '+version+' المعتمدة. الأقسام أدناه لهذه النسخة.');
 assert.ok(v.note.startsWith('هذا مجسّم '+(ready?'التصميم الجاهز، مسودة النسخة '+version+' قبل':own?'مسودة النسخة '+version+' من مخططها المحفوظ':draft?'المصمم لمسودة النسخة '+version+'، قبل':'النسخة '+version+' المعتمدة')),'the note under the tools says whose model it is: '+v.note.slice(0,80));
 assert.deepEqual(v.inPanel,['cwApprove','cwChatForm','cwIssues','cwStatus'],'the project\'s review, approval, edit and status are in «مشروعي»');
 assert.equal(v.saveStatus,draft?'النسخة '+version+' · مسودة — قبل الاعتماد':'النسخة '+version+' المعتمدة · للعرض فقط');
 assert.equal(v.dock,draft?'راجع واعتمد':'مشروعي والأدوات','a phone\'s button to the panel says what a draft waits for');
 assert.equal(v.back,BACK,'one plain way to the steps, in the bar');
 assert.match(v.backLabel,/^الخطوات التفصيلية للمشروع: /);
 assert.equal(v.glCanvases,1,'one WebGL context: the studio\'s');assert.equal(v.viewerCanvases,0,'the account\'s viewer made none');
 assert.equal(v.pageWide,false,'no horizontal scroll');
}
function assertSteps(v){
 assert.equal(v.open,false,'no studio');assert.equal(v.connected,true);assert.equal(v.workspaceHidden,false,'the steps are on screen');
 assert.deepEqual(v.inWorkspace,['cwApprove','cwChatForm','cwIssues','cwStatus'],'every part is in the steps');
 assert.equal(v.pageWide,false,'no horizontal scroll');
}
const readsOnly=(ctx,what)=>assert.deepEqual(ctx.workspaceActions.filter(a=>!READS.has(a)),[],what+': reads only ('+ctx.workspaceActions.join(' ')+')');

// (c), (a), (d): the account's first project, a quick draft, its approval, then the project opened again.
async function approvedCase(page,press,ctx){
 let s=await landed(page);
 assert.deepEqual([s.landing,s.landingWhy,s.open],['steps','none',false],'a project with no version stays on its steps');
 assert.equal(await stepOnScreen(page),'1','its description');
 await page.locator('#cwBrief').waitFor({state:'visible'});
 assertSteps(await view(page));
 await shot(page,ctx,'c-new-project-description');
 // A quick draft: its review is what shows when it is ready.
 await quickDraft(page,press);
 assert.equal((await landed(page)).open,false,'its review is what shows');
 // The project opened in another tab: the draft in the studio, from its own saved plan.
 {
  const draft=await workspace(page,{action:'state'}),next=await ctx.newPage();
  ctx.workspaceActions.length=0;
  await next.goto(ORIGIN+'/');await statusHas(next,'مشروعك جاهز');await waitOpen(next);
  s=await landed(next);
  assert.deepEqual([s.landing,s.landingWhy,s.revision,s.draft,s.own,s.ready],['studio','opened',draft.head,true,true,false]);
  assertStudio(await view(next),{version:1,draft:true,own:true});
  await next.waitForFunction(()=>window.ACS.stagingState().ready,null,{timeout:60000});
  assert.ok(await next.evaluate(()=>window.ACS.exportModel().levels.length)>0);
  readsOnly(ctx,'a quick draft opened in the studio');
  await shot(next,ctx,'c-quick-draft-in-studio');
  await next.close();
 }
 // On the steps too: «ثلاثي الأبعاد والملفات» opens its model, its files wait for its approval.
 assert.equal(await page.locator('#cwEditPreview button').isVisible(),true,'its model, one press from its review');
 await approve(page,press);
 const data=await workspace(page,{action:'state'});
 const revisionId=data.head,version=data.history.find(v=>v.revision_id===revisionId).version;
 assert.equal(data.history.find(v=>v.revision_id===revisionId).state,'APPROVED');
 const paid=await stats(ctx.backend);
 // (a) The project opened again: its approved version in the studio, on «مشروعي».
 ctx.workspaceActions.length=0;
 await page.reload();await statusHas(page,'مشروعك جاهز');
 await waitOpen(page);
 s=await landed(page);
 assert.deepEqual([s.landing,s.landingWhy,s.revision],['studio','opened',revisionId]);
 assertStudio(await view(page),{version,draft:false});
 assert.equal(await page.evaluate(()=>window.ACS.approvedModelState?.()?.revision_id),revisionId,'the approved version\'s own file');
 readsOnly(ctx,'opening the project in the studio');
 assert.ok(ctx.workspaceActions.filter(a=>a==='artifact').length>=1,'its checked file was read');
 await shot(page,ctx,'a-approved-in-studio');
 if(ctx.phone){
  await press('#panelToggle');
  await page.waitForFunction(()=>getComputedStyle(document.getElementById('left')).visibility==='visible'&&document.getElementById('left').classList.contains('open'));
  await delay(500);
  assert.equal(await page.evaluate(()=>document.getElementById('acsTabMember').getAttribute('aria-selected')),'true');
  await shot(page,ctx,'a-approved-in-studio-panel');
  await page.evaluate(()=>window.ACS.setProjectPanelOpen(false));await delay(300);
 }
 // (d) «الخطوات التفصيلية»: the steps, on the model and files of the version just seen.
 await press('#memberBack');await waitSteps(page);
 assert.equal(await stepOnScreen(page),'4','its model and files');
 assert.equal(await page.locator('#cwShow3D').isVisible(),true);
 assert.equal(await page.locator('#cwRevision').inputValue(),revisionId,'the same version');
 assertSteps(await view(page));
 assert.equal((await page.evaluate(()=>window.ACS.memberStudioState())).steps,true,'this project stays on the steps in this visit');
 await shot(page,ctx,'d-back-on-steps');
 // Opened again in this visit: the steps, not the studio.
 ctx.workspaceActions.length=0;
 await page.reload();await statusHas(page,'مشروعك جاهز');
 s=await landed(page);
 assert.deepEqual([s.landing,s.landingWhy,s.open],['steps','left',false],'not put back in the studio in this visit');
 assert.equal(await stepOnScreen(page),'3');
 assertSteps(await view(page));
 // The steps still work: a file of the approved version, then its model in the studio.
 await press('[data-step="4"]');await page.locator('#cwShow3D').waitFor({state:'visible'});
 const [file]=await Promise.all([page.waitForEvent('download',{timeout:60000}),press('[data-format=svg]:not([data-levels])')]);
 assert.match(file.suggestedFilename(),/^ACS-.*-V\d+-L0\.svg$/,'a file from the steps: '+file.suggestedFilename());
 await idle(page);
 await shot(page,ctx,'d-steps-still-work');
 await press('#cwShow3D');await waitOpen(page);
 assert.equal((await page.evaluate(()=>window.ACS.memberStudioState())).steps,false,'opened there by the member: the studio is his main screen again');
 await press('#memberBack');await waitSteps(page);
 assert.equal(await stepOnScreen(page),'4','back on the step it was opened from');
 readsOnly(ctx,'the steps after the way back');
 assert.deepEqual(await stats(ctx.backend),paid,'nothing paid started');
 const after=await workspace(page,{action:'state'});
 assert.equal(after.head,revisionId,'the version is as it was');
 ctx.approved={revisionId,version};
}

// (f) A ready design in an empty project: its own model in the studio, as the draft it is.
async function readyCase(page,press,ctx){
 if((await landed(page)).landingWhy!=='none'){
  // not the account's first project: a new, empty one
  if(await page.evaluate(()=>window.ACS.memberStudioState().open)){await press('#memberBack');await waitSteps(page);}
  await press('#cwNewProject');await page.locator('#cwProjectName').fill('تصميم جاهز '+ctx.width);
  await Promise.all([page.waitForEvent('framenavigated',frame=>frame===page.mainFrame()),press('#cwNewProjectForm button[type=submit]')]);
  await statusHas(page,'مشروعك جاهز');
  assert.equal((await landed(page)).landingWhy,'none');
 }
 const paid=await stats(ctx.backend);
 await page.locator('[data-first-ready="villa"]').waitFor({state:'visible'});
 ctx.workspaceActions.length=0;
 await press('[data-first-ready="villa"]');
 await statusHas(page,'فُتح التصميم الجاهز «فيلا عائلية» نسخةً أولى لمشروعك');
 await waitOpen(page);
 let s=await landed(page);
 const data=await workspace(page,{action:'state'}),revisionId=data.head;
 assert.equal(data.history.length,1);assert.notEqual(data.history[0].state,'APPROVED','a draft');
 assert.deepEqual([s.landing,s.landingWhy,s.revision,s.draft,s.ready],['studio','opened',revisionId,true,true]);
 assertStudio(await view(page),{version:1,draft:true,ready:true});
 assert.match(await page.locator('#cwStatus').textContent(),/لم يُستدعَ الذكاء الاصطناعي/,'what opened is said in «مشروعي»');
 assert.deepEqual(ctx.workspaceActions.filter(a=>!READS.has(a)),['open_example'],'it was opened once, the rest are reads: '+ctx.workspaceActions.join(' '));
 await shot(page,ctx,'f-ready-design-in-studio');
 await press('#memberBack');await waitSteps(page);
 assert.equal(await stepOnScreen(page),'3','its review');
 // A new visit (another tab): the same.
 const next=await ctx.newPage();
 ctx.workspaceActions.length=0;
 await next.goto(ORIGIN+'/');await statusHas(next,'مشروعك جاهز');
 await waitOpen(next);
 s=await landed(next);
 assert.deepEqual([s.landingWhy,s.revision,s.draft,s.ready],['opened',revisionId,true,true]);
 assertStudio(await view(next),{version:1,draft:true,ready:true});
 readsOnly(ctx,'the project opened again');
 assert.deepEqual(await stats(ctx.backend),paid,'nothing paid started');
 await next.close();
}

// (e) A studio that cannot run here: the project opens on its steps, as before.
async function failureCase(page,press,ctx){
 let s=await landed(page);
 if(s.landingWhy==='none'||s.landingWhy==='draft'){
  // run alone: an approved version of its own first
  await quickDraft(page,press);await approve(page,press);
  await page.reload();await statusHas(page,'مشروعك جاهز');
  s=await landed(page);
 }
 const paid=await stats(ctx.backend);
 assert.deepEqual([s.landing,s.landingWhy,s.open],['steps','broken',false],'the studio could not run: the steps');
 assert.equal(s.broken,'STUDIO_ROUTE_FAILED');
 assert.equal(await stepOnScreen(page),'3','the review, as before');
 assert.equal(await page.locator('#cwReviewContent').isVisible(),true);
 const v=await view(page);
 assertSteps(v);
 assert.equal(v.glCanvases,0,'no WebGL context');
 assert.match(await page.locator('#cwStatus').textContent(),/مشروعك جاهز/,'the status line as before');
 await shot(page,ctx,'e-failure-on-steps');
 // the steps work: the 3D step and its button
 await press('[data-step="4"]');await page.locator('#cwShow3D').waitFor({state:'visible'});
 assert.equal(await page.locator('#cwShow3D').isEnabled(),true);
 readsOnly(ctx,'the failed landing');
 assert.deepEqual(await stats(ctx.backend),paid,'nothing paid started');
}

// (b) The designer's draft: in the studio when its design finishes, and when opened again.
async function designerCase(page,press,ctx){
 let s=await landed(page);
 assert.deepEqual([s.landing,s.landingWhy],['steps','none']);
 await page.locator('#cwDesigner').waitFor({state:'visible'});
 await page.locator('#cwBrief').fill(VILLA_BRIEF);
 await press('#cwDesignFull');await page.locator('#cwPaidConfirm').waitFor({state:'visible'});await press('#cwConfirmGenerate');
 await page.waitForFunction(()=>document.querySelector('#cwJobProgress')?.dataset.phase==='LAYOUT',null,{timeout:30000});
 assert.equal((await page.evaluate(()=>window.ACS.memberStudioState())).open,false,'the design\'s progress shows on the steps');
 const answer=await fetch(ctx.backend+'/test-designer',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({op:'finish'})});
 assert.ok(answer.ok,'the designer stand-in finished the run');
 ctx.workspaceActions.length=0;
 await statusHas(page,'اكتمل التصميم الكامل وحُفظ كنسخة جديدة',60000);
 await waitOpen(page);
 s=await landed(page);
 const data=await workspace(page,{action:'state'});
 const revisionId=data.head,row=data.history.find(v=>v.revision_id===revisionId);
 assert.notEqual(row.state,'APPROVED','a draft');
 assert.deepEqual([s.landing,s.landingWhy,s.revision,s.draft],['studio','opened',revisionId,true]);
 assertStudio(await view(page),{version:row.version,draft:true});
 const drawn=await page.evaluate(()=>window.ACS.approvedModelState?.()||null);
 assert.deepEqual([drawn?.draft,drawn?.shown,drawn?.revision_id],[true,true,revisionId],'the server\'s drawing of its saved plan, as a draft');
 assert.match(await page.evaluate(()=>document.getElementById('localStairsDisclosure')?.textContent||''),/^الدرج مرسوم بين الأدوار/,'its stair is in the 3D, and the page says so');
 assert.match(await page.locator('#cwStatus').textContent(),/اكتمل التصميم الكامل وحُفظ كنسخة جديدة/,'what finished is said in «مشروعي»');
 readsOnly(ctx,'the finished design in the studio');
 const paid=await stats(ctx.backend);
 await shot(page,ctx,'b-designer-draft-in-studio');
 await press('#memberBack');await waitSteps(page);
 assert.equal(await stepOnScreen(page),'3','its review');
 assert.equal(await page.locator('#cwRevision').inputValue(),revisionId);
 await page.reload();await statusHas(page,'مشروعك جاهز');
 s=await landed(page);
 assert.deepEqual([s.landing,s.landingWhy],['steps','left'],'not put back in the studio in this visit');
 // A new visit (another tab): the designer's draft opens in the studio again.
 const next=await ctx.newPage();
 ctx.workspaceActions.length=0;
 await next.goto(ORIGIN+'/');await statusHas(next,'مشروعك جاهز');
 await waitOpen(next);
 s=await landed(next);
 assert.deepEqual([s.landing,s.landingWhy,s.revision,s.draft],['studio','opened',revisionId,true]);
 assertStudio(await view(next),{version:row.version,draft:true});
 readsOnly(ctx,'the project opened again');
 await shot(next,ctx,'b-designer-draft-opened-again');
 assert.deepEqual(await stats(ctx.backend),paid,'nothing paid started');
 await next.close();
}

(async()=>{
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'acs-member-land-'));
 const servers=[],logs=[];
 const start=(port,designer)=>{
  const child=spawn(process.env.PYTHON||'python',['tests/remediation/connected_workspace_browser_server.py','--port',String(port),'--database',path.join(tmp,'plans-'+port+'.sqlite3'),...(designer?['--designer']:[])],
   {cwd:ROOT,stdio:['ignore','pipe','pipe'],env:{...process.env,ACS_RL_GEN_HOUR:'40',ACS_RL_GEN_DAY:'80'}});
  const log={port,text:''};logs.push(log);const append=b=>{log.text=(log.text+String(b)).slice(-8000);};
  child.stdout.on('data',append);child.stderr.on('data',append);servers.push(child);
  return 'http://127.0.0.1:'+port;
 };
 // One account per width and kind, so each case begins with the account's first project.
 const backends={quick393:start(PORT,false),quick1440:start(PORT+1,false),designer393:start(PORT+2,true),designer1440:start(PORT+3,true)};
 const shots=[];
 let browser,activePage,activeCase;
 try{
  for(const backend of Object.values(backends)){
   let ready=false;for(let i=0;i<80;i++){try{if((await fetch(backend+'/health')).ok){ready=true;break;}}catch(e){}await delay(250);}
   assert.ok(ready,'fixture backend did not start: '+JSON.stringify(logs));
  }
  browser=await PW.launch({headless:true,args:['--no-sandbox','--enable-unsafe-swiftshader']});
  const only=process.env.ACS_MEMBER_LAND_CASES?new Set(process.env.ACS_MEMBER_LAND_CASES.split(',')):null;
  const cases=[
   {key:'approved-393',width:393,viewport:PHONE,phone:true,run:approvedCase,backend:backends.quick393},
   {key:'failure-393',width:393,viewport:PHONE,phone:true,run:failureCase,backend:backends.quick393,blocked:/\/app\/core\/stairs\.mjs$/},
   {key:'ready-393',width:393,viewport:PHONE,phone:true,run:readyCase,backend:backends.quick393},
   {key:'designer-393',width:393,viewport:PHONE,phone:true,run:designerCase,backend:backends.designer393},
   {key:'approved-1440',width:1440,viewport:DESKTOP,phone:false,run:approvedCase,backend:backends.quick1440},
   {key:'failure-1440',width:1440,viewport:DESKTOP,phone:false,run:failureCase,backend:backends.quick1440,blocked:/\/app\/core\/stairs\.mjs$/},
   {key:'ready-1440',width:1440,viewport:DESKTOP,phone:false,run:readyCase,backend:backends.quick1440},
   {key:'designer-1440',width:1440,viewport:DESKTOP,phone:false,run:designerCase,backend:backends.designer1440},
  ].filter(item=>!only||only.has(item.key));
  for(const item of cases){
   const context=await browser.newContext({viewport:item.viewport,deviceScaleFactor:1,acceptDownloads:true,...(item.phone?{isMobile:true,hasTouch:true}:{})});
   context.setDefaultTimeout(45000);
   // Every WebGL context the page makes.
   await context.addInitScript(()=>{
    const canvases=new Set(),get=HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext=function(type,...rest){const made=get.call(this,type,...rest);if(made&&/^webgl/.test(String(type)))canvases.add(this);return made;};
    window.__acsGlCanvases=()=>canvases.size;
   });
   const errors=[],consoleErrors=[],workspaceActions=[],outside=[],routeErrors=[],refused=[];let closing=false;
   const watch=page=>{
    page.on('pageerror',e=>errors.push(e.message.slice(0,600)));
    page.on('console',message=>{
     if(message.type()!=='error')return;
     const where=message.location()?.url||'';
     // the request this case refuses on purpose
     if(item.blocked&&(item.blocked.test(where)||/net::ERR_FAILED/.test(message.text())))return;
     // a workspace answer refused (checked below: only the designer's rows, on the backend without it)
     if(/status of 403/.test(message.text())&&/\/workspace$/.test(where))return;
     consoleErrors.push(message.text().slice(0,300)+(where?' @ '+where:''));
    });
   };
   const handleRoute=async route=>{
    const request=route.request(),url=new URL(request.url());
    if(url.hostname==='acs-engine.onrender.com'){
     const body=request.method()==='POST'&&url.pathname.endsWith('/workspace')?request.postDataJSON():null;
     if(body)workspaceActions.push(body.action);
     const response=await route.fetch({url:item.backend+url.pathname+url.search});
     if(response.status()>=400)refused.push((body?.action||url.pathname)+' '+response.status());
     return route.fulfill({response});
    }
    if(url.origin!==ORIGIN){outside.push(request.url().slice(0,160));return route.abort();}
    if(item.blocked?.test(url.pathname))return route.abort('failed');
    return route.fulfill(publicResponse(PUB,url.pathname,CSP));
   };
   await context.route('**/*',async route=>{
    try{return await handleRoute(route);}
    catch(error){if(closing)return;routeErrors.push(String(error?.message||error).slice(0,300));try{await route.abort('failed');}catch(_){}}
   });
   const page=await context.newPage();watch(page);
   activePage=page;activeCase=item.key;
   const press=selector=>item.phone?page.locator(selector).first().tap():page.locator(selector).first().click();
   await signIn(page,press);
   const newPage=async()=>{const next=await context.newPage();watch(next);activePage=next;return next;};
   await item.run(page,press,{width:item.width,phone:item.phone,backend:item.backend,workspaceActions,shots,newPage});
   activePage=page;
   assert.deepEqual(errors,[],'no page errors');
   assert.deepEqual(consoleErrors,[],'no console errors');
   const designer=item.backend===backends.designer393||item.backend===backends.designer1440;
   assert.deepEqual(refused.filter(r=>designer||r!=='design_rows 403'),[],'no workspace request refused (but the designer\'s rows where there is none)');
   assert.deepEqual(outside,[],'no request leaves the page\'s origin and the fixture backend');
   assert.deepEqual(routeErrors.filter(e=>!/disposed|closed|aborted|navigat/i.test(e)),[],'request routing failed during the case');
   console.log('PASS member studio landing '+item.key);
   closing=true;await context.close();
  }
  console.log('Screenshots: '+shots.join(' '));
 }catch(error){
  const evidence={case:activeCase,backend_logs:logs.map(log=>({port:log.port,text:log.text.slice(-1500)}))};
  if(activePage&&!activePage.isClosed()){
   try{evidence.ui=await activePage.evaluate(()=>({status:document.querySelector('#cwStatus')?.textContent,studio:window.ACS?.memberStudioState?.(),step:document.querySelector('[data-step][aria-current]')?.dataset.step,line:document.getElementById('status')?.textContent}));}catch(e){evidence.ui_error=e.message;}
   try{fs.mkdirSync(OUTPUT,{recursive:true});await activePage.screenshot({path:path.join(OUTPUT,'failure.png'),timeout:5000});}catch(e){}
  }
  console.error('MEMBER STUDIO LANDING FAILURE DIAGNOSTICS '+JSON.stringify(evidence).slice(0,5000));
  throw error;
 }finally{if(browser)await browser.close();for(const child of servers)child.kill('SIGTERM');fs.rmSync(tmp,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
