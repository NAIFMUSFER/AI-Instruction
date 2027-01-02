'use strict';
// «عرض المجسّم» for a signed-in member opens his model in the visitor's studio, on the same page
// (owner 2026-12-17: «ابغى التصميم كامل سهل زي كذا», one engine; ui/member-studio.mjs).
// In the shipped UI, with the real workspace routes, store, review and approval
// (connected_workspace_browser_server.py, its provider and designer the offline stand-ins):
//  - an approved version opens in the studio from its own approved 3D file, at 393 × 852 and
//    1440 × 900: one WebGL context (the account's viewer makes none), the project's name and
//    version in the bar, labelled approved, read only (colours, roof and local edits refused
//    with an Arabic note), no visitor save, project file or model file, and the way back to the
//    workspace's step and version (the page's button and the browser's Back); opened again, the
//    model the studio holds shows again with nothing fetched;
//  - a designer's draft opens from the server's drawing of its saved plan, labelled a draft, never approved,
//    by itself when its design finishes (step 5, ui/member-studio.mjs land), and the way back
//    returns to its review; opened again from there, the model the studio holds shows again;
//  - a studio that cannot load (its files unreachable) leaves the version to the account's 3D
//    viewer, with its own messages; a studio whose WebGL is lost while it shows the version
//    returns to the workspace and the viewer shows it.
//  - a file of the page's own module that does not arrive leaves a signed-in member one message that
//    names the connection, over the page's dead panel; his press opens his projects.
// Every case: no page error, no console error, no request leaves the page's origin or the
// fixture backend, the workspace is asked reads only, and nothing paid starts.
// ACS_MEMBER_STUDIO_OUTPUT: the folder for the screenshots (default: under the system's temp).
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {spawn}=require('node:child_process');
const PW=require('../../tools/pw_chromium.js');
const {readText}=require('../lib/fixture_files.js');
const {publicResponse}=require('../lib/public_site.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(readText(path.join(ROOT,'netlify.toml')))[1];
// Sign-in works only on the official site's origin (any other is a preview copy).
const ORIGIN=/OFFICIAL_ORIGIN\s*=\s*"([^"]+)"/.exec(readText(path.join(PUB,'app','boot','api-base.js')))[1];
const PORT=Number(process.env.ACS_MEMBER_STUDIO_PORT||8941);
const OUTPUT=process.env.ACS_MEMBER_STUDIO_OUTPUT||path.join(os.tmpdir(),'acs-member-studio');
const PHONE={width:393,height:852},DESKTOP={width:1440,height:900};
const VILLA_BRIEF='فيلا سكنية من دورين وملحق علوي على أرض ٢٠×٣٠ م، مجلس رجال قرب المدخل، أربع غرف نوم ومصعد.';
// What the workspace may be asked while the model is opened and looked at: reads only.
const READS=new Set(['state','draft_model','artifact','designer_files','designer_file','review_packet','jobs','job','projects','generated_versions','design_rows','list','compare','reference_status']);
const delay=ms=>new Promise(r=>setTimeout(r,ms));

const statusHas=(page,text,timeout=30000)=>page.waitForFunction(t=>document.querySelector('#cwStatus')?.textContent.includes(t),text,{timeout});
async function workspace(page,body){return page.evaluate(async body=>{const session=await window.ACS_AUTH.freshSession();return window.ACS_AUTH.acsFetchJSON('/v1/projects/'+window.ACS.projectId+'/workspace',body,session.access_token);},body);}
const stats=async backend=>(await fetch(backend+'/test-stats')).json();
async function shot(page,name){fs.mkdirSync(OUTPUT,{recursive:true});const file=path.join(OUTPUT,name+'.png');await page.screenshot({path:file});return file;}

// Studio step 5 (ui/member-studio.mjs land): a project whose current version is approved or the
// designer's draft opens in the studio by itself. landed() waits until that has settled; toSteps()
// takes the studio's way back where a case begins on the steps.
async function landed(page,timeout=120000){
 await page.waitForFunction(()=>{const s=window.ACS?.memberStudioState?.();return !!s&&(s.landing==='studio'||s.landing==='steps');},null,{timeout});
 return page.evaluate(()=>window.ACS.memberStudioState());
}
async function toSteps(page,press){
 if(!(await landed(page)).open)return;
 await press('#memberBack');
 await page.waitForFunction(()=>window.ACS.memberStudioState().open===false&&!document.getElementById('designWorkspace').hidden,null,{timeout:15000});
}
async function signIn(page,press){
 await page.goto(ORIGIN+'/?signin=1');
 await press('#acsAuthEmailToggle');await page.locator('#lgEmail').fill('fixture@example.test');await page.locator('#lgPassword').fill('fixture-password');await press('#lgGo');
 await statusHas(page,'مشروعك جاهز');
 // the account's last project may open in the studio (a case before this one): this case begins on the steps
 await toSteps(page,press);
}
async function newProject(page,press,name){
 await press('#cwNewProject');
 await page.locator('#cwProjectName').fill(name);
 await Promise.all([page.waitForEvent('framenavigated',frame=>frame===page.mainFrame()),press('#cwNewProjectForm button[type=submit]')]);
 await statusHas(page,'مشروعك جاهز');
}
// An ACS model: the quick generation of the fixture provider (two flats).
async function quickVersion(page,press,name){
 await newProject(page,press,name);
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
// An ACS Designer design: the pilot's villa, saved as a draft version.
// It opens in the studio by itself (step 5); actions: the workspace's requests from the run's end.
async function designedVersion(page,press,backend,name,actions=null,studioRuns=true){
 await newProject(page,press,name);
 await page.locator('#cwDesigner').waitFor({state:'visible'});
 await page.locator('#cwBrief').fill(VILLA_BRIEF);
 await press('#cwDesignFull');await page.locator('#cwPaidConfirm').waitFor({state:'visible'});await press('#cwConfirmGenerate');
 await page.waitForFunction(()=>document.querySelector('#cwJobProgress')?.dataset.phase==='LAYOUT',null,{timeout:30000});
 if(actions)actions.length=0;
 const answer=await fetch(backend+'/test-designer',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({op:'finish'})});
 assert.ok(answer.ok,'the designer stand-in finished the run');
 await statusHas(page,'اكتمل التصميم الكامل وحُفظ كنسخة جديدة',60000);
 const landing=await landed(page);
 assert.deepEqual([landing.landing,landing.landingWhy,landing.draft],studioRuns?['studio','opened',true]:['steps','broken',false],'the finished design opens in the studio, or stays on its review where the studio cannot run');
 await page.waitForFunction(()=>document.querySelector('#designWorkspace').getAttribute('aria-busy')==='false');
}
async function approve(page,press){
 await page.locator('#cwApproveConfirm').check();await press('#cwApprove');
 await page.locator('#cwShow3D').waitFor({state:'visible'});
 await page.waitForFunction(()=>document.querySelector('#designWorkspace').getAttribute('aria-busy')==='false');
}

// The page as the member sees it, read in one go.
const studioView=page=>page.evaluate(()=>{
 const shown=node=>!!node&&getComputedStyle(node).display!=='none'&&getComputedStyle(node).visibility!=='hidden'&&!!(node.offsetWidth||node.offsetHeight||node.getClientRects().length);
 const text=id=>document.getElementById(id)?.textContent?.trim()??null;
 return {state:window.ACS.memberStudioState?.()||null,
  open:document.body.classList.contains('acs-member-open'),connected:document.body.classList.contains('acs-connected'),
  workspaceHidden:!!document.getElementById('designWorkspace')?.hidden,canvasShown:shown(document.querySelector('#app canvas')),
  name:text('acsGuestStatus'),saveStatus:text('guestSaveStatus'),status:text('status'),sub:document.querySelector('#left header .sub')?.textContent?.trim()??null,
  note:text('memberStudioNote'),tip:text('tip'),back:shown(document.getElementById('memberBack'))?text('memberBack'):null,
  hidden:Object.fromEntries(['guestStart','guestSigninTop','guestSignin','guestProjects','guestExport','guestDownload','bGlb','bJson','acsTabMake','acsSaveNow','acsExportBackup','acsLogout','guestIntro']
   .map(id=>[id,!shown(document.getElementById(id))])),
  shot:!!document.getElementById('bShot')&&getComputedStyle(document.getElementById('bShot')).display!=='none',
  viewerCanvases:document.querySelectorAll('#cwViewer canvas').length,viewerHidden:!!document.getElementById('cwViewer')?.hidden,
  glCanvases:window.__acsGlCanvases(),approved:window.ACS.approvedModelState?.()||null,
  autosave:{ready:window.ACS.guestAutosaveReady,pending:window.ACS.guestRecoveryPending,readable:window.ACS.guestRecoveryReadable},
  bannerText:document.getElementById('acsGuestBanner')?.innerText||''};
});
// Edits that would change the building, asked of the studio directly: each refused, in Arabic.
// The colour controls are asked for an element of a room (a tagged mesh, as a tap passes it).
const editsRefused=page=>page.evaluate(()=>{
 const A=window.ACS,out={};
 out.colours=A.quickColourControls({isMesh:true,userData:{tag:'WALL|F0|living|0'}}).length;
 for(const [name,run] of [['edit',()=>A.applyLocalEdit(structuredClone(A.exportModel()))],['roofRemove',()=>A.localRoof.remove()],['roofRestore',()=>A.localRoof.restore()]]){
  try{run();out[name]='applied';}catch(error){out[name]={code:error.code||null,message:error.message};}
 }
 out.notesApply=document.getElementById('bNotesApply')?.textContent;
 out.notesHint=document.getElementById('notesApplyHint')?.textContent;
 out.finishNote=document.getElementById('memberFinishNote')?.textContent;
 return out;
});
async function waitOpen(page,timeout=120000){
 await page.waitForFunction(()=>window.ACS?.memberStudioState?.()?.open===true,null,{timeout});
 // its first frames drawn
 await page.waitForFunction(()=>(window.ACS.guestRenderStats?.().draws||0)>1,null,{timeout:30000});
}
async function waitWorkspace(page){
 await page.waitForFunction(()=>window.ACS?.memberStudioState?.()?.open===false&&document.body.classList.contains('acs-connected')&&!document.getElementById('designWorkspace').hidden,null,{timeout:15000});
}
const stepOnScreen=page=>page.evaluate(()=>document.querySelector('[data-step][aria-current]')?.dataset.step||null);

function assertApprovedStudio(view,{name,version,revisionId,statusLine=true}){
 assert.equal(view.open,true,'the studio is on screen');
 assert.equal(view.connected,false,'the workspace layer is off');
 assert.equal(view.workspaceHidden,true,'the workspace is hidden behind it');
 assert.equal(view.canvasShown,true,'the studio\'s canvas is shown');
 assert.equal(view.state.draft,false);assert.equal(view.state.version,version);
 assert.equal(view.approved?.revision_id,revisionId,'the approved version\'s own file is in the studio');
 assert.equal(view.approved.shown,true);assert.ok(view.approved.meshes>0,'its meshes are drawn');
 assert.equal(view.glCanvases,1,'one WebGL context: the studio\'s');
 assert.equal(view.viewerCanvases,0,'the account\'s viewer made no canvas');
 assert.equal(view.viewerHidden,true);
 assert.equal(view.name,name,'the bar names the project');
 assert.equal(view.saveStatus,'النسخة '+version+' المعتمدة · للعرض فقط');
 assert.equal(view.sub,name+' · النسخة '+version+' المعتمدة · للعرض فقط');
 if(statusLine)assert.match(view.status,/^النسخة المعتمدة: /,'the status line says it is the approved version');
 for(const word of ['فيلا تجريبية','مشروع تجريبي','غير محفوظ على هذا الجهاز','مسودة','مشروع جديد','تنزيل ملف المشروع','مشاريعي على هذا الجهاز','تسجيل الدخول'])
  assert.ok(!view.bannerText.includes(word),'the bar does not say «'+word+'»: '+view.bannerText);
 assert.equal(view.back,'الخطوات التفصيلية','the way back is in the bar');
 assert.deepEqual(Object.entries(view.hidden).filter(([,hidden])=>!hidden).map(([id])=>id),[],'no visitor project, save, sign-in or file of the building');
 assert.equal(view.shot,true,'a picture of the view can still be saved');
 assert.match(view.note,/لا يتغيّر شيء في نسختك من هنا ولا يُحفظ شيء على هذا الجهاز/);
 assert.doesNotMatch(view.tip,/تلوين/,'the hint does not offer colours');
 assert.deepEqual(view.autosave,{ready:false,pending:true,readable:false},'the studio\'s local save never opens');
}
function assertRefused(edits){
 assert.equal(edits.colours,0,'no colour controls for the member\'s model');
 for(const name of ['edit','roofRemove','roofRestore']){
  assert.equal(edits[name]?.code,'MEMBER_READ_ONLY',name+' is refused');
  assert.match(edits[name].message,/^لا يتغيّر مجسّم نسختك من هنا\. .*«تعديل بالكتابة»/,name+' says why, in Arabic');
 }
 assert.equal(edits.notesApply,'انقلها إلى «تعديل بالكتابة» في مشروعي');
 assert.match(edits.notesHint,/^لا يُرسل شيء من هنا/);
 assert.match(edits.finishNote,/للعرض فقط: لا تغيّر نسختك ولا تُحفظ/);
}

async function approvedCase(page,press,ctx){
 const name='مجسّم المشروع '+ctx.width;
 await quickVersion(page,press,name);await approve(page,press);
 const before=await workspace(page,{action:'state'});
 const revisionId=before.head,version=before.history.find(v=>v.revision_id===revisionId).version;
 const paid=await stats(ctx.backend);
 await press('[data-step="4"]');await page.locator('#cwShow3D').waitFor({state:'visible'});
 assert.equal(await page.evaluate(()=>window.__acsGlCanvases()),0,'no WebGL before the model is asked for');
 const idbBefore=await page.evaluate(()=>window.__acsIdbWrites.length);
 const storageBefore=await page.evaluate(()=>Object.keys(localStorage).sort());
 ctx.workspaceActions.length=0;
 // The wait is said as it goes: the studio's files counted as they arrive, then the reading.
 await page.evaluate(()=>{window.__acsWaitLines=[];const note=document.getElementById('cwViewerLoading');
  new MutationObserver(()=>{if(!note.hidden)window.__acsWaitLines.push(note.textContent);}).observe(note,{childList:true,characterData:true,subtree:true,attributes:true});});
 await press('#cwShow3D');
 await waitOpen(page);
 const opened=await studioView(page);
 assertApprovedStudio(opened,{name,version,revisionId});
 const lines=await page.evaluate(()=>window.__acsWaitLines);
 assert.ok(lines.some(t=>/^نجهّز عرض المجسّم: وصل \d+ من \d+ ملفًا…$/.test(t)),'the files counted: '+JSON.stringify(lines.slice(0,4)));
 assert.ok(lines.includes('نقرأ ملف النسخة المعتمدة ونرسمه في الاستوديو…'),'then the reading');
 // the version's two files (its 3D file and its model); the locks panel may read the state
 // again when the workspace's busy mark changes, as it does for every action
 assert.deepEqual(ctx.workspaceActions.filter(a=>a!=='state'),['artifact','artifact'],'the version\'s files, nothing else: '+ctx.workspaceActions);
 assertRefused(await editsRefused(page));
 // Nothing saved on this device: past two autosave ticks, no draft was written.
 await delay(5500);
 assert.deepEqual((await page.evaluate(()=>window.__acsIdbWrites)).slice(idbBefore),[],'no local save');
 const storageAfter=await page.evaluate(()=>Object.keys(localStorage).sort());
 assert.deepEqual(storageAfter.filter(k=>!storageBefore.includes(k)&&/project|draft|guest/i.test(k)),[],'no draft kept in this browser');
 // The notes button, with no note yet, says what to do; nothing is sent.
 await page.evaluate(()=>document.getElementById('bNotesApply').click());
 assert.match(await page.locator('#status').textContent(),/^لا توجد ملاحظات بانتظار التنفيذ/);
 ctx.shots.push(await shot(page,'approved-studio-'+ctx.width));
 if(ctx.phone){
  await page.evaluate(()=>window.ACS.setProjectPanelOpen?.(true));await delay(500);
  ctx.shots.push(await shot(page,'approved-studio-panel-'+ctx.width));
  await page.evaluate(()=>window.ACS.setProjectPanelOpen?.(false));await delay(300);
 }
 // The way back: the workspace's step ٤, the same version.
 await press('#memberBack');await waitWorkspace(page);
 assert.equal(await stepOnScreen(page),'4','back on step ٤');
 assert.equal(await page.locator('#cwRevision').inputValue(),revisionId,'the same version');
 assert.equal(await page.locator('#cwShow3D').isVisible(),true,'«عرض المجسّم» is there again');
 ctx.shots.push(await shot(page,'approved-back-'+ctx.width));
 // Opened again: the model the studio holds shows again, nothing fetched or read again.
 ctx.workspaceActions.length=0;
 await press('#cwShow3D');await waitOpen(page,30000);
 assert.deepEqual(ctx.workspaceActions.filter(a=>a!=='state'),[],'opened again without fetching a file');
 // (the status line keeps the last thing it said: here the notes button's answer)
 assertApprovedStudio(await studioView(page),{name,version,revisionId,statusLine:false});
 // The browser's Back returns to the workspace too.
 await page.goBack();await waitWorkspace(page);
 assert.equal(await stepOnScreen(page),'4');
 assert.equal(await page.locator('#cwRevision').inputValue(),revisionId);
 const after=await workspace(page,{action:'state'});
 assert.equal(after.head,revisionId,'the version is as it was');
 assert.equal(after.history.find(v=>v.revision_id===revisionId).state,'APPROVED');
 assert.deepEqual(await stats(ctx.backend),paid,'nothing paid started');
 assert.deepEqual(ctx.workspaceActions.filter(a=>!READS.has(a)),[],'reads only');
 if(!ctx.lose)return;
 // The studio loses its WebGL while it shows the version: the account's viewer shows it.
 await press('#cwShow3D');await waitOpen(page,30000);
 await page.evaluate(()=>{const c=document.querySelector('#app canvas');(c.getContext('webgl2')||c.getContext('webgl')).getExtension('WEBGL_lose_context').loseContext();});
 ctx.workspaceActions.length=0;
 await waitWorkspace(page);
 await page.waitForFunction(()=>!!document.getElementById('cwViewer')?.acsViewer,null,{timeout:90000});
 const lost=await studioView(page);
 assert.equal(lost.state.broken,'CONTEXT_LOST');
 assert.equal(lost.viewerHidden,false);assert.ok(lost.viewerCanvases>=1,'the account\'s viewer shows the version');
 assert.equal(await page.locator('#cwViewer').getAttribute('data-revision'),revisionId);
 await statusHas(page,'هذا مجسّم النسخة المعتمدة نفسها');
 ctx.shots.push(await shot(page,'approved-context-lost-viewer-'+ctx.width));
 // From then on this page opens the viewer directly.
 await press('[data-step="3"]');await page.locator('#cwShow3D').waitFor({state:'hidden'});
 await press('[data-step="4"]');await page.locator('#cwShow3D').waitFor({state:'visible'});
 await page.waitForFunction(()=>document.querySelector('#designWorkspace').getAttribute('aria-busy')==='false'&&document.getElementById('cwViewer').hidden);
 await press('#cwShow3D');
 await page.waitForFunction(()=>!!document.getElementById('cwViewer')?.acsViewer,null,{timeout:90000});
 assert.equal((await studioView(page)).open,false);
 assert.deepEqual(await stats(ctx.backend),paid,'nothing paid started');
}

async function draftCase(page,press,ctx){
 const name='مسودة المصمم '+ctx.width;
 // step 5: the finished design opens in the studio by itself
 await designedVersion(page,press,ctx.backend,name,ctx.workspaceActions);
 await waitOpen(page);
 const landing=[...ctx.workspaceActions];
 const before=await workspace(page,{action:'state'});
 const revisionId=before.head,version=before.history.find(v=>v.revision_id===revisionId).version;
 assert.notEqual(before.history.find(v=>v.revision_id===revisionId).state,'APPROVED','a draft');
 const paid=await stats(ctx.backend);
 const step=await stepOnScreen(page);
 assert.equal(step,'3','its review waits behind the studio');
 const view=await studioView(page);
 assert.equal(view.open,true);assert.equal(view.connected,false);assert.equal(view.workspaceHidden,true);
 assert.equal(view.state.draft,true,'a draft');assert.equal(view.state.version,version);
 assert.deepEqual([view.approved?.draft,view.approved?.shown,view.approved?.revision_id],[true,true,revisionId],'the server\'s drawing of its saved plan, as a draft');
 assert.equal(view.glCanvases,1,'one WebGL context');
 assert.equal(view.viewerCanvases,0);
 assert.equal(view.name,name);
 assert.equal(view.saveStatus,'النسخة '+version+' · مسودة — قبل الاعتماد');
 assert.equal(view.sub,name+' · النسخة '+version+' · مسودة — قبل الاعتماد');
 assert.match(view.status,/^مسودة — قبل الاعتماد: /,'the status line says draft');
 assert.ok(!view.bannerText.includes('المعتمدة'),'never said to be approved');
 assert.match(view.note,/^هذا مجسّم المصمم لمسودة النسخة \d+، قبل الاعتماد/);
 assert.deepEqual(Object.entries(view.hidden).filter(([,hidden])=>!hidden).map(([id])=>id),[]);
 assert.deepEqual(view.autosave,{ready:false,pending:true,readable:false});
 assert.doesNotMatch(view.tip,/تلوين/);
 assertRefused(await editsRefused(page));
 // Drawn from the saved plan, whose roof the designer's delivered file may not hold.
 assert.ok(landing.includes('draft_model'),'its own saved plan, read: '+landing);
 assert.ok(!landing.includes('designer_file'),'no file of the designer\'s fetched for it: '+landing);
 assert.ok(await page.evaluate(async()=>{const {model}=await import('/app/ui/workspace-ui-wiring.js'),plan=window.ACS.exportModel();
  const top=Math.max(...plan.levels.filter(l=>l.kind==='roof').map(l=>l.index));let slab=false;
  model.traverse(o=>{if(o.isMesh&&String(o.name).startsWith('FLOOR|F'+top+'|slab|'))slab=true;});return Number.isFinite(top)&&slab;}),'the roof over the top storey is drawn');
 assert.deepEqual(landing.filter(a=>!READS.has(a)),[],'reads only: '+landing);
 ctx.shots.push(await shot(page,'draft-studio-'+ctx.width));
 await press('#memberBack');await waitWorkspace(page);
 assert.equal(await stepOnScreen(page),step,'back on its review');
 assert.equal(await page.locator('#cwRevision').inputValue(),revisionId);
 ctx.shots.push(await shot(page,'draft-back-'+ctx.width));
 // Opened again from the steps: the model the studio holds shows again, nothing fetched.
 const opened=await stepOnScreen(page);
 // It opens directly even though the separate GLB download is collapsed.
 const files='#cwDesignFileList details.cw-design-data',summary=files+' > summary';
 const raw=page.locator(files+' button[data-design-file="model.glb"]');
 await page.locator(summary).waitFor({state:'visible'});
 assert.equal(await raw.count(),1,'the original GLB remains available');
 assert.equal(await raw.isVisible(),false,'the raw file starts collapsed');
 ctx.workspaceActions.length=0;
 await press(summary);await raw.waitFor({state:'visible'});
 await press(summary);await raw.waitFor({state:'hidden'});
 assert.deepEqual(ctx.workspaceActions.filter(a=>a!=='state'),[],'expanding files does not fetch them');
 ctx.workspaceActions.length=0;
 const viewButton='#cwDesignFileList button:has-text("عرض المجسّم هنا")';
 await page.locator(viewButton).scrollIntoViewIfNeeded();
 await press(viewButton);
 await waitOpen(page,30000);
 assert.equal((await studioView(page)).state.draft,true);
 assert.deepEqual(ctx.workspaceActions.filter(a=>a!=='state'),[],'opened again without fetching a file');
 await press('#memberBack');await waitWorkspace(page);
 assert.equal(await stepOnScreen(page),opened,'back on the step it was opened from');
 // Direct designer drafts are reviewable on the 3D step without giving them
 // approved files. The saved draft (studio) and the actual original GLB are separate.
 await press('[data-step="4"]');
 await page.locator('#cwShow3D').waitFor({state:'visible'});
 assert.equal(await page.locator('#cwShow3D').isEnabled(),true);
 assert.match(await page.locator('#cwShow3D').innerText(),/المسودة/);
 assert.match(await page.locator('#cwExportNote').innerText(),/دون اعتماد/);
 for(const format of ['pdf','dxf','ifc','gltf','obj'])assert.equal(await page.locator('[data-format="'+format+'"]').first().isDisabled(),true,format+' waits for approval');
 ctx.workspaceActions.length=0;
 await press('#cwShow3D');await waitOpen(page,30000);
 assert.equal((await studioView(page)).state.draft,true);
 assert.ok(!ctx.workspaceActions.includes('artifact'),'saved draft did not ask for approved files');
 await press('#memberBack');await waitWorkspace(page);
 await press('[data-step="3"]');await press(summary);
 const preview=page.locator(files+' [data-design-preview="model.glb"]');
 await preview.waitFor({state:'visible'});
 ctx.workspaceActions.length=0;
 await press(files+' [data-design-preview="model.glb"]');
 await page.waitForFunction(()=>!!document.querySelector('#cwViewer')?.acsDesignerViewer,null,{timeout:60000});
 assert.equal(await page.locator('#cwViewer').getAttribute('data-revision'),revisionId);
 assert.equal(await page.locator('#cwViewer').getAttribute('data-designer-model'),'shown');
 assert.equal(await page.locator('#cwViewer').getAttribute('aria-label'),'عارض مجسّم المصمم للمعاينة');
 assert.match(await page.locator('#cwViewer .cw-model-origin').textContent(),/لم تُعتمد بعد/);
 assert.equal(await page.locator('[data-format="ifc"]').isDisabled(),true);
 assert.equal(await page.locator('#cwShowApproved3D').isVisible(),false);
 assert.ok(ctx.workspaceActions.includes('designer_file'),'the original delivered GLB was fetched');
 assert.ok(!ctx.workspaceActions.includes('artifact'),'the original GLB never requires approved artifacts');
 ctx.shots.push(await shot(page,'draft-original-glb-'+ctx.width));
 assert.deepEqual(await stats(ctx.backend),paid,'nothing paid started');
 assert.equal((await workspace(page,{action:'state'})).head,revisionId,'the draft is as it was');
}

// The draft's GLB arrives unreadable once. A retry must fetch the same designer
// file, even after context loss, without asking the approved artifact route.
async function draftRecovery(page,press,ctx){
 await designedVersion(page,press,ctx.backend,'استرداد مسودة',null,false);
 const before=await workspace(page,{action:'state'}),paid=await stats(ctx.backend);
 const row=before.history.find(v=>v.revision_id===before.head);
 assert.equal(row.state,'DRAFT');
 ctx.workspaceActions.length=0;
 await press('button:has-text("عرض المجسّم هنا")');
 const fallback=page.locator('#cwViewer .cw-viewer-fallback');
 const capture=async(name,selector)=>{
  await page.locator(selector).first().evaluate(el=>el.scrollIntoView({block:'center',behavior:'instant'}));
  ctx.shots.push(await shot(page,name));
 };
 const retry=async()=>{
  await fallback.locator('svg').waitFor({state:'visible'});
  assert.match(await fallback.innerText(),new RegExp('مسودة النسخة '+row.version));
  await fallback.getByRole('button',{name:'إعادة محاولة عرض المجسّم'}).tap();
  await page.waitForFunction(()=>!!document.querySelector('#cwViewer')?.acsDesignerViewer);
  assert.equal(await page.locator('#cwViewer').getAttribute('data-revision'),before.head);
  assert.equal(await page.locator('#cwShowApproved3D').isVisible(),false);
 };
 await statusHas(page,'تعذّرت قراءة ملف مجسّم المصمم');
 assert.match(await page.locator('#cwExportNote').innerText(),/دون اعتماد/);
 await capture('draft-unreadable','.cw-viewer-fallback');
 await retry();
 await capture('draft-recovered','#cwViewer canvas');
 await page.evaluate(()=>{
  const canvas=document.querySelector('#cwViewer canvas');
  (canvas.getContext('webgl2')||canvas.getContext('webgl')).getExtension('WEBGL_lose_context').loseContext();
 });
 await statusHas(page,'توقف عرض المجسّم');
 await capture('draft-context-lost','.cw-viewer-fallback');
 await retry();
 assert.equal(ctx.workspaceActions.includes('artifact'),false);
 assert.deepEqual(await stats(ctx.backend),paid,'no regeneration');
 const after=await workspace(page,{action:'state'});
 assert.equal(after.head,before.head);
 assert.equal(after.history.find(v=>v.revision_id===before.head).state,'DRAFT');
}

async function unreachableCase(page,press,ctx){
 // The studio's files cannot be fetched here: «عرض المجسّم» shows the account's viewer.
 const name='بلا استوديو '+ctx.width;
 await quickVersion(page,press,name);await approve(page,press);
 const revisionId=(await workspace(page,{action:'state'})).head;
 const paid=await stats(ctx.backend);
 await press('[data-step="4"]');await page.locator('#cwShow3D').waitFor({state:'visible'});
 await press('#cwShow3D');
 await page.waitForFunction(()=>!!document.getElementById('cwViewer')?.acsViewer,null,{timeout:120000});
 const view=await studioView(page);
 assert.equal(view.open,false,'no studio');assert.equal(view.connected,true);
 assert.equal(view.state.broken,'STUDIO_ROUTE_FAILED');
 assert.equal(view.glCanvases,1,'one WebGL context: the viewer\'s');
 assert.equal(view.viewerHidden,false);
 assert.equal(await page.locator('#cwViewer').getAttribute('data-revision'),revisionId);
 await statusHas(page,'هذا مجسّم النسخة المعتمدة نفسها');
 await page.locator('#cwViewer .mt-panel').waitFor({state:'visible',timeout:30000});
 ctx.shots.push(await shot(page,'unreachable-viewer-'+ctx.width));
 assert.deepEqual(await stats(ctx.backend),paid,'nothing paid started');
}

// Signing in is a script of its own; the workspace is the page's module, which needs every file it imports.
async function pageLostCase(page,press,{block,shots,width}){
 block(/\/app\/core\/journey\.mjs$/);
 await page.goto(ORIGIN+'/?signin=1');
 await press('#acsAuthEmailToggle');await page.locator('#lgEmail').fill('fixture@example.test');await page.locator('#lgPassword').fill('fixture-password');await press('#lgGo');
 const box=page.locator('#acsWorkspaceMissing');await box.waitFor({state:'visible',timeout:15000});
 assert.match(await box.innerText(),/لم تُفتح صفحة مشاريعك[^]*لم تصل كل ملفات الصفحة، والسبب غالبًا من الاتصال بالإنترنت[^]*مشاريعك المحفوظة في حسابك كما هي/);
 assert.deepEqual(await page.evaluate(()=>{
  const seen=node=>!!node.getClientRects().length&&getComputedStyle(node).visibility!=='hidden',r=document.getElementById('acsWorkspaceMissing').getBoundingClientRect();
  return {focus:document.activeElement.id,buttons:[...document.querySelectorAll('button,input,textarea,select,a[href]')].filter(seen).map(node=>node.id),
   inside:r.left>=0&&r.top>=0&&r.right<=innerWidth&&r.bottom<=innerHeight};
 }),{focus:'acsWorkspaceMissingTitle',buttons:['acsWorkspaceAgain','acsWorkspaceLeave'],inside:true},'the message alone is on the page, whole, with its two buttons');
 shots.push(await shot(page,'page-lost-'+width));
 block(null);await press('#acsWorkspaceAgain');
 await statusHas(page,'مشروعك جاهز');
 assert.equal(await box.count(),0,'the workspace opens and the message is gone');
 block(/\/app\/core\/journey\.mjs$/);await page.reload();await box.waitFor({state:'visible',timeout:15000});
 await press('#acsWorkspaceLeave');await page.locator('#acsAuthEmailToggle').waitFor({state:'visible',timeout:15000});
 assert.equal(await box.isVisible(),false,'signed out, the sign-in page is back');
}
(async()=>{
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'acs-member-studio-'));
 const servers=[],logs=[];
 const start=(port,designer)=>{
  const child=spawn(process.env.PYTHON||'python',['tests/remediation/connected_workspace_browser_server.py','--port',String(port),'--database',path.join(tmp,'plans-'+port+'.sqlite3'),...(designer?['--designer']:[])],
   {cwd:ROOT,stdio:['ignore','pipe','pipe'],env:{...process.env,ACS_RL_GEN_HOUR:'40',ACS_RL_GEN_DAY:'80'}});
  const log={port,text:''};logs.push(log);const append=b=>{log.text=(log.text+String(b)).slice(-8000);};
  child.stdout.on('data',append);child.stderr.on('data',append);servers.push(child);
  return 'http://127.0.0.1:'+port;
 };
 const quickBackend=start(PORT,false),designerBackend=start(PORT+1,true);
 const shots=[];
 let browser,activePage,activeCase;
 try{
  for(const backend of [quickBackend,designerBackend]){
   let ready=false;for(let i=0;i<80;i++){try{if((await fetch(backend+'/health')).ok){ready=true;break;}}catch(e){}await delay(250);}
   assert.ok(ready,'fixture backend did not start: '+JSON.stringify(logs));
  }
  browser=await PW.launch({headless:true,args:['--no-sandbox','--enable-unsafe-swiftshader']});
  const only=process.env.ACS_MEMBER_STUDIO_CASES?new Set(process.env.ACS_MEMBER_STUDIO_CASES.split(',')):null;
  const cases=[
   {key:'approved-393',width:393,viewport:PHONE,phone:true,run:approvedCase,backend:quickBackend},
   {key:'approved-1440',width:1440,viewport:DESKTOP,phone:false,run:approvedCase,backend:quickBackend,lose:true},
   {key:'draft-393',width:393,viewport:PHONE,phone:true,run:draftCase,backend:designerBackend},
   {key:'draft-1440',width:1440,viewport:DESKTOP,phone:false,run:draftCase,backend:designerBackend},
   {key:'draft-recovery-393',width:393,viewport:PHONE,phone:true,run:draftRecovery,backend:designerBackend,blocked:/\/app\/core\/stairs\.mjs$/,corruptGLB:true},
   {key:'page-lost-393',width:393,viewport:PHONE,phone:true,run:pageLostCase,backend:quickBackend,signedOut:true},
   {key:'page-lost-1440',width:1440,viewport:DESKTOP,phone:false,run:pageLostCase,backend:quickBackend,signedOut:true},
   {key:'unreachable-393',width:393,viewport:PHONE,phone:true,run:unreachableCase,backend:quickBackend,blocked:/\/app\/core\/stairs\.mjs$/},
  ].filter(item=>!only||only.has(item.key));
  for(const item of cases){
   const context=await browser.newContext({viewport:item.viewport,acceptDownloads:true,...(item.phone?{isMobile:true,hasTouch:true}:{})});
   context.setDefaultTimeout(45000);
   // Every WebGL context the page makes, and every write to this browser's database.
   await context.addInitScript(()=>{
    const canvases=new Set(),get=HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext=function(type,...rest){const made=get.call(this,type,...rest);if(made&&/^webgl/.test(String(type)))canvases.add(this);return made;};
    window.__acsGlCanvases=()=>canvases.size;
    window.__acsIdbWrites=[];
    for(const name of ['put','add','delete','clear']){const own=IDBObjectStore.prototype[name];IDBObjectStore.prototype[name]=function(...args){window.__acsIdbWrites.push(this.name+'.'+name);return own.apply(this,args);};}
   });
   const page=await context.newPage();
   activePage=page;activeCase=item.key;
   const errors=[],consoleErrors=[],workspaceActions=[],outside=[],routeErrors=[],refused=[];let closing=false;
   page.on('pageerror',e=>errors.push(e.message.slice(0,600)));
   page.on('console',message=>{
    if(message.type()!=='error')return;
    const where=message.location()?.url||'';
    // the request this case refuses on purpose
    if(item.signedOut&&/net::ERR_FAILED/.test(message.text()))return;
    if(item.blocked&&(item.blocked.test(where)||/net::ERR_FAILED/.test(message.text())))return;
    // a workspace answer refused (checked below: only the designer's rows, on the backend without it)
    if(/status of 403/.test(message.text())&&/\/workspace$/.test(where))return;
    consoleErrors.push(message.text().slice(0,300)+(where?' @ '+where:''));
   });
   const press=selector=>item.phone?page.locator(selector).first().tap():page.locator(selector).first().click();
   const handleRoute=async route=>{
    const request=route.request(),url=new URL(request.url());
    if(url.hostname==='acs-engine.onrender.com'){
     const body=request.method()==='POST'&&url.pathname.endsWith('/workspace')?request.postDataJSON():null;
     if(body)workspaceActions.push(body.action);
     const response=await route.fetch({url:item.backend+url.pathname+url.search});
     if(item.corruptGLB&&body?.action==='designer_file'&&body.file_id==='file_glb0000001'){
      item.corruptGLB=false;
      return route.fulfill({response,json:{...await response.json(),data_base64:'AAEC'}});
     }
     if(response.status()>=400)refused.push((body?.action||url.pathname)+' '+response.status());
     return route.fulfill({response});
    }
    if(url.origin!==ORIGIN){outside.push(request.url().slice(0,160));return route.abort();}
    if(item.blocked?.test(url.pathname))return route.abort('failed');
    return route.fulfill(publicResponse(PUB,url.pathname,CSP));
   };
   await page.route('**/*',async route=>{
    try{return await handleRoute(route);}
    catch(error){if(closing||page.isClosed())return;routeErrors.push(String(error?.message||error).slice(0,300));try{await route.abort('failed');}catch(_){}}
   });
   if(!item.signedOut)await signIn(page,press);
   await item.run(page,press,{block:files=>{item.blocked=files;},width:item.width,phone:item.phone,backend:item.backend,workspaceActions,shots,lose:!!item.lose});
   assert.deepEqual(errors,[],'no page errors');
   assert.deepEqual(consoleErrors,[],'no console errors');
   const designer=item.backend===designerBackend;
   assert.deepEqual(refused.filter(r=>designer||r!=='design_rows 403'),[],'no workspace request refused (but the designer\'s rows where there is none)');
   assert.deepEqual(outside,[],'no request leaves the page\'s origin and the fixture backend');
   assert.deepEqual(routeErrors.filter(e=>!/disposed|closed|aborted|navigat/i.test(e)),[],'request routing failed during the case');
   console.log('PASS member studio '+item.key);
   closing=true;await context.close();
  }
  console.log('Screenshots: '+shots.join(' '));
 }catch(error){
  const evidence={case:activeCase,backend_logs:logs.map(log=>({port:log.port,text:log.text.slice(-1500)}))};
  if(activePage&&!activePage.isClosed()){
   try{evidence.ui=await activePage.evaluate(()=>({status:document.querySelector('#cwStatus')?.textContent,studio:window.ACS?.memberStudioState?.(),line:document.getElementById('status')?.textContent,loading:document.getElementById('cwViewerLoading')?.textContent}));}catch(e){evidence.ui_error=e.message;}
   try{fs.mkdirSync(OUTPUT,{recursive:true});await activePage.screenshot({path:path.join(OUTPUT,'failure.png'),timeout:5000});}catch(e){}
  }
  console.error('MEMBER STUDIO FAILURE DIAGNOSTICS '+JSON.stringify(evidence).slice(0,5000));
  throw error;
 }finally{if(browser)await browser.close();for(const child of servers)child.kill('SIGTERM');fs.rmSync(tmp,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
