'use strict';
// «مشروعي» in the member's studio (owner 2026-12-17: «ابغى التصميم كامل سهل زي كذا», one engine):
// while his version shows in the studio on the account's page, the member does the project's main
// actions from the studio's own panel, with the workspace's own parts, checks and server calls.
// In the shipped UI, with the real workspace routes, store, review, approval and written edit
// (connected_workspace_browser_server.py, its provider and designer the offline stand-ins), at
// 393 × 852 (a phone-sized Chromium, device scale 2) and 1440 × 900:
//  - the panel's first tab «مشروعي» is selected (role tab, aria-selected); on a phone the sheet
//    takes the focus when it opens, the model is drawn above it, and Esc closes it back to its
//    button; on a wide screen Esc folds the open section; no horizontal scroll;
//  - review: the version's notes with the workspace's words, blocking apart from advisory;
//  - files: PDF, SVG, DXF, IFC, glTF, OBJ, the review file and the model JSON download, each
//    checked against the version; a file that does not match it is refused and not saved; a
//    designer's draft offers no approved file and says so;
//  - written edit: the same cost confirmation (cancelled: nothing sent; Esc closes the dialog,
//    not the sheet), then sent, and the new version appears in the panel's versions;
//  - approval: the same confirmation box and server call; the approved version then opens in
//    the studio; a version the review blocks cannot be approved and the panel says why;
//  - versions: another version opens in the studio from the list;
//  - realistic photo: ui/photoreal.mjs on the studio's view with its cost confirmation; the
//    service is faked on (the server has no key, so the start is refused and nothing renders);
//  - the way back returns every part to the workspace.
//  - a question of the review about the street: answered free with the button under its note, on
//    the steps and in the panel, and the version then approved;
// Every case: no page error, no console error, no request leaves the page's origin or the
// fixture backend, and the only writes are the edit and the approval asked for.
// ACS_MEMBER_PANEL_OUTPUT: the folder for the screenshots (default: under the system's temp).
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {spawn}=require('node:child_process');
const PW=require('../../tools/pw_chromium.js');
const {readText}=require('../lib/fixture_files.js');
const {publicResponse}=require('../lib/public_site.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(readText(path.join(ROOT,'netlify.toml')))[1];
const ORIGIN=/OFFICIAL_ORIGIN\s*=\s*"([^"]+)"/.exec(readText(path.join(PUB,'app','boot','api-base.js')))[1];
const PORT=Number(process.env.ACS_MEMBER_PANEL_PORT||8953);
const OUTPUT=process.env.ACS_MEMBER_PANEL_OUTPUT||path.join(os.tmpdir(),'acs-member-panel');
const PHONE={width:393,height:852},DESKTOP={width:1440,height:900};
const VILLA_BRIEF='فيلا سكنية من دورين وملحق علوي على أرض ٢٠×٣٠ م، مجلس رجال قرب المدخل، أربع غرف نوم ومصعد.';
// what the page reads (compare: the edit's difference from the version before, read after it is saved)
const READS=new Set(['compare','reference_status','state','draft_model','artifact','designer_files','designer_file','review_packet','jobs','job','projects','generated_versions','design_rows','list']);
const COST='التكلفة: حتى 3 طلبات للذكاء الاصطناعي، مجانًا في الفترة التجريبية';
const MISMATCH='تعذّر مطابقة ملف التسليم مع النسخة المختارة';
const delay=ms=>new Promise(r=>setTimeout(r,ms));

const statusHas=(page,text,timeout=30000)=>page.waitForFunction(t=>document.querySelector('#cwStatus')?.textContent.includes(t),text,{timeout});
// The words are on the screen: in the status line, inside every panel that scrolls over it, or in the banner.
const saidOnScreen=(page,text,timeout=30000)=>page.waitForFunction(t=>['cwStatus','cwToastText'].some(id=>{
 const node=document.getElementById(id),r=node?.getBoundingClientRect();if(!r?.height||!node.textContent.includes(t))return false;
 const at=document.elementFromPoint((r.left+r.right)/2,Math.min(Math.max(r.top+4,4),innerHeight-4));
 return !!at&&(node.contains(at)||at.id==='cwToast');
}),text,{timeout});
async function workspace(page,body){return page.evaluate(async body=>{const session=await window.ACS_AUTH.freshSession();return window.ACS_AUTH.acsFetchJSON('/v1/projects/'+window.ACS.projectId+'/workspace',body,session.access_token);},body);}
const stats=async backend=>(await fetch(backend+'/test-stats')).json();
async function shot(page,name){fs.mkdirSync(OUTPUT,{recursive:true});const file=path.join(OUTPUT,name+'.png');await page.screenshot({path:file});return file;}
const idle=page=>page.waitForFunction(()=>document.querySelector('#designWorkspace').getAttribute('aria-busy')==='false',null,{timeout:60000});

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
// An ACS Designer design: the pilot's villa, saved as a draft version; it opens in the studio by itself (step 5).
async function designedVersion(page,press,backend,name){
 await newProject(page,press,name);
 await page.locator('#cwDesigner').waitFor({state:'visible'});
 await page.locator('#cwBrief').fill(VILLA_BRIEF);
 await press('#cwDesignFull');await page.locator('#cwPaidConfirm').waitFor({state:'visible'});await press('#cwConfirmGenerate');
 await page.waitForFunction(()=>document.querySelector('#cwJobProgress')?.dataset.phase==='LAYOUT',null,{timeout:30000});
 const answer=await fetch(backend+'/test-designer',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({op:'finish'})});
 assert.ok(answer.ok,'the designer stand-in finished the run');
 await statusHas(page,'اكتمل التصميم الكامل وحُفظ كنسخة جديدة',60000);
 const landing=await landed(page);
 assert.deepEqual([landing.landing,landing.landingWhy,landing.draft],['studio','opened',true],'the finished design opens in the studio');
 await idle(page);
}
async function waitOpen(page,timeout=120000){
 await page.waitForFunction(()=>window.ACS?.memberStudioState?.()?.open===true,null,{timeout});
 await page.waitForFunction(()=>(window.ACS.guestRenderStats?.().draws||0)>1,null,{timeout:30000});
}
const studio=page=>page.evaluate(()=>window.ACS.memberStudioState());
const inPanel=(page,selector)=>page.evaluate(s=>!!document.querySelector(s)?.closest('#acsPanelMember'),selector);
const shown=(page,selector)=>page.evaluate(s=>{const n=document.querySelector(s);if(!n)return false;const st=getComputedStyle(n);return st.display!=='none'&&st.visibility!=='hidden'&&!!n.getClientRects().length;},selector);
const text=(page,selector)=>page.evaluate(s=>document.querySelector(s)?.textContent?.trim()??null,selector);

// The panel on screen: the phone's sheet opened from its dock button.
async function panelOnScreen(page,press,ctx){
 if(!ctx.phone)return;
 if(!await page.evaluate(()=>document.getElementById('left').classList.contains('open')))await press('#panelToggle');
 await page.waitForFunction(()=>getComputedStyle(document.getElementById('left')).visibility==='visible'&&document.getElementById('left').getBoundingClientRect().bottom<=innerHeight);
 await delay(400);
}
// One section of «مشروعي» unfolded, its heading at the top of the panel.
async function section(page,press,ctx,key){
 await panelOnScreen(page,press,ctx);
 const summary='#mpSec-'+key+' > summary';
 await page.evaluate(s=>document.querySelector(s).scrollIntoView({block:'start'}),summary);
 if(!await page.evaluate(k=>document.getElementById('mpSec-'+k).open,key))await press(summary);
 await page.waitForFunction(k=>document.getElementById('mpSec-'+k).open,key);
 await page.evaluate(s=>document.querySelector(s).scrollIntoView({block:'start'}),summary);
 await delay(150);
}
// No horizontal scroll on the page or in the panel; nothing wider than the panel but a table's own scroll.
async function assertLayout(page,where){
 const view=await page.evaluate(()=>{
  const panel=document.getElementById('acsPanelMember'),left=document.getElementById('left').getBoundingClientRect();
  const wide=[...panel.querySelectorAll('*')].filter(n=>{if(n.closest('.cw-table-wrap')||!n.getClientRects().length)return false;const r=n.getBoundingClientRect();return r.width>0&&(r.right>left.right+1||r.left<left.left-1);}).map(n=>n.id||n.className||n.tagName).slice(0,6);
  return {page:document.documentElement.scrollWidth>innerWidth,panel:panel.scrollWidth>panel.clientWidth+1,wide};
 });
 assert.deepEqual(view,{page:false,panel:false,wide:[]},'no horizontal scroll: '+where);
}
// What the panel says, read in one go.
const panelView=page=>page.evaluate(()=>{
 const tab=document.getElementById('acsTabMember'),panel=document.getElementById('acsPanelMember');
 return {tab:{role:tab?.getAttribute('role'),selected:tab?.getAttribute('aria-selected'),controls:tab?.getAttribute('aria-controls'),text:tab?.textContent,first:tab?.parentElement?.querySelector('button[role=tab]')===tab},
  panel:{role:panel?.getAttribute('role'),hidden:panel?.classList.contains('acs-hidden')},
  shown:document.getElementById('mpShown')?.textContent,
  versions:[...document.querySelectorAll('#mpVersions > li')].map(li=>({revision:li.dataset.revision,current:li.getAttribute('aria-current')==='true',words:li.querySelector('strong')?.textContent,action:(li.querySelector('button')||li.querySelector('.mp-now'))?.textContent})),
  badges:Object.fromEntries([...document.querySelectorAll('#acsPanelMember .mp-badge')].map(b=>[b.id.slice(8),b.textContent])),
  workspaceHidden:!!document.getElementById('designWorkspace')?.hidden};
});
// The review's notes as the workspace wrote them: severity, title.
const reviewNotes=page=>page.evaluate(()=>[...document.querySelectorAll('#acsPanelMember #cwIssues > li')].map(li=>({severity:li.dataset.severity,label:li.querySelector('.cw-sev')?.textContent||null,title:li.querySelector('.cw-issue-title')?.textContent||li.textContent})));
function assertReview(notes,badge,summary){
 assert.ok(notes.length>0,'the review is listed');
 for(const note of notes){
  if(note.severity==='ok')continue;
  assert.equal(note.label,note.severity==='fix'?'يحتاج إصلاحًا':'للعلم','blocking apart from advisory, in the workspace\'s words');
 }
 const fix=notes.filter(n=>n.severity==='fix').length,info=notes.filter(n=>n.severity==='info').length;
 assert.equal(badge,[fix?'يحتاج إصلاحًا: '+fix:'',info?'للعلم: '+info:''].filter(Boolean).join(' · '));
 assert.ok(summary&&summary.length>3,'the workspace\'s own summary line');
}
async function download(page,press,selector){
 const [file]=await Promise.all([page.waitForEvent('download',{timeout:45000}),press(selector)]);
 await idle(page);
 return file.suggestedFilename();
}
// «صورة واقعية»: the bar on the studio's view, its cost confirmation, then the start, refused here.
// The engineer's notes on the studio's model: one written on the ground floor, and what is listed.
const writeNote=(page,words)=>page.evaluate(async words=>{
 const W=await import('/app/ui/workspace-ui-wiring.js'),T=await import('three');let floor;
 W.model.traverse(o=>{if(!floor&&(o.userData.tag||'').startsWith('FLOOR|F0|'))floor=o;});
 W.shownDesign.openNote(floor,new T.Vector3(1,0,1));document.getElementById('nmText').value=words;document.getElementById('nmSave').click();
},words);
const engineerNotes=page=>page.evaluate(()=>window.ACS.engineerNotes().map(n=>n.text));
async function photoCase(page,press,ctx,{source,revision,width}){
 await section(page,press,ctx,'photo');
 await page.locator('#mpPhoto .pr-bar').waitFor({state:'visible'});
 // the service asked first (faked on): what it costs is said before the button
 await page.waitForFunction(()=>{const b=document.querySelector('#mpPhoto .pr-go');return b&&!b.disabled&&/وتؤكدها قبل الإرسال/.test(document.querySelector('#mpPhoto .pr-note')?.textContent||'');},null,{timeout:20000});
 if(ctx.phone&&source==='designer'){
  await press('#mpPhoto .pr-board');
  const board=page.locator('#acsPresentationBoard[open]');
  await board.waitFor();
  const canvas=board.locator(':scope > canvas');
  await page.waitForFunction(()=>{const b=document.querySelector('#acsPresentationBoard');return b&&(!b.querySelector(':scope > canvas').hidden||!b.querySelector('[role=status]').textContent.startsWith('جارٍ'));});
  assert.ok(await canvas.isVisible(),await board.locator('[role=status]').textContent());
  assert.deepEqual(await canvas.evaluate(c=>[c.width,c.height]),[2160,3840]);
  assert.ok(await board.evaluate(b=>b.scrollWidth<=b.clientWidth+1),'fits the phone');
  assert.ok(await board.locator('[aria-label="الفراغ"] option').count()>1);
  await board.locator('[aria-label="زاوية التصوير"]').selectOption('B');
  assert.match(await board.locator('[role=status]').textContent(),/ B /);
  await board.getByText('صورة تخيلية للمنظور',{exact:true}).click();
  await board.getByText('إلغاء',{exact:true}).click();
  assert.deepEqual(ctx.photoreal.filter(b=>b.action!=='list'),[],'the board and cancellation are free');
  const [file]=await Promise.all([page.waitForEvent('download'),board.getByText('حفظ اللوحة PNG',{exact:true}).click()]);
  await file.saveAs(path.join(OUTPUT,'board.png'));
  assert.ok(fs.statSync(path.join(OUTPUT,'board.png')).size>80000);
  await board.getByText('إغلاق',{exact:true}).click();
 }
 await press('#mpPhoto .pr-go');
 const dialog=page.locator('dialog.pr-confirm[open]');await dialog.waitFor({state:'visible'});
 assert.match(await dialog.locator('.pr-cost').textContent(),/^التكلفة التقريبية: نحو .+ للصورة، مجانًا في الفترة التجريبية\.$/);
 ctx.shots.push(await shot(page,(source==='designer'?'designer':'panel')+'-photo-confirm-'+width));
 await dialog.locator('button',{hasText:'إلغاء'}).click();
 await delay(300);
 assert.deepEqual(ctx.photoreal.filter(b=>b.action!=='list'),[],'cancelled: nothing sent');
 if(source==='designer'){
  // Test the actual member panel, not the account viewer used when studio loading fails.
  const album='#mpPhoto .pr-album-go';
  await page.locator(album).waitFor({state:'visible'});
  await assertLayout(page,'six-view album');
  await press('#mpPhoto [data-lighting=sunset]');
  await press(album);await dialog.waitFor();
  assert.match(await dialog.innerText(),/غروب/);
  assert.match(await dialog.innerText(),/0\.48/);
  await dialog.getByText('إلغاء',{exact:true}).click();
  assert.equal(ctx.photoreal.filter(b=>b.action==='album').length,0);
  const state=()=>page.evaluate(()=>{
    const {mode,floorKey,focusSource,night,cameraY,targetY}=window.ACS.guestViewState();
    return {mode,floorKey,focusSource,night,y:cameraY.toFixed(3),target:targetY.toFixed(3)};
  });
  await page.evaluate(()=>window.ACS.guestView('cutaway','F0'));
  await delay(500);
  const before=await state();
  assert.equal(before.mode,'cutaway');
  await press(album);await dialog.waitFor();
  await dialog.getByText('ابدأ الألبوم',{exact:true}).click();
  await page.waitForFunction(()=>!document.querySelector('#mpPhoto .pr-album-go')?.disabled&&
    document.querySelector('#mpPhoto .pr-note')?.textContent.includes('تعذّر إعداد الألبوم'),null,{timeout:150000});
  const sent=ctx.photoreal.filter(b=>b.action==='album');
  assert.deepEqual(sent.map(b=>b.view),['front','rear','pool','aerial','living','entrance']);
  assert.equal(new Set(sent.map(b=>b.album_id)).size,1);
  assert.equal(new Set(sent.map(b=>b.render_id)).size,6);
  assert.equal(new Set(sent.map(b=>b.capture_base64)).size,6,'six different pictures');
  for(const [i,b] of sent.entries()){
   assert.equal(b.index,i);assert.equal(b.view_source,source);assert.equal(b.revision_id,revision);
   assert.equal(b.lighting,'sunset');assert.match(b.capture_base64,/^iVBORw0KGgo/);
   assert.ok(b.capture_base64.length>2000);
  }
  assert.deepEqual(await state(),before,'the album leaves the same storey, cut, focus and camera');
  await page.evaluate(()=>window.ACS.guestView('exterior'));
  await press('#mpPhoto [data-lighting=day]');
 }
 await press('#mpPhoto .pr-go');await dialog.waitFor({state:'visible'});
 await dialog.locator('.pr-start').click();
 await page.waitForFunction(()=>document.querySelector('#mpPhoto .pr-note')?.textContent==='الخدمة غير مفعّلة بعد.',null,{timeout:30000});
 const start=ctx.photoreal.find(b=>b.action==='start');
 assert.ok(start,'the start was asked of the photo service');
 assert.equal(start.view_source,source);assert.equal(start.revision_id,revision,'of the version the studio shows');
 assert.ok(String(start.capture_base64||'').length>2000,'with the studio\'s view as a picture');
 assert.equal(start.lighting,'day');
 if(ctx.phone)assert.equal(await page.evaluate(()=>document.getElementById('left').classList.contains('open')),true,'the dialog\'s close leaves the sheet open');
}

async function quickCase(page,press,ctx){
 const width=ctx.width,name='مشروعي في الاستوديو '+width;
 await quickVersion(page,press,name);
 await page.locator('#cwApproveConfirm').check();await press('#cwApprove');await page.locator('#cwShow3D').waitFor({state:'visible'});await idle(page);
 const first=await workspace(page,{action:'state'});
 const v1=first.head,version1=first.history.find(v=>v.revision_id===v1).version;
 const paid=await stats(ctx.backend);
 await press('#cwShow3D');await waitOpen(page);
 ctx.workspaceActions.length=0;
 let view=await panelView(page);
 assert.deepEqual(view.tab,{role:'tab',selected:'true',controls:'acsPanelMember',text:'مشروعي',first:true},'«مشروعي» is the panel\'s first tab, selected');
 assert.deepEqual(view.panel,{role:'tabpanel',hidden:false});
 assert.equal(view.workspaceHidden,true,'the workspace stays behind the studio');
 assert.equal(view.shown,'في الاستوديو: النسخة '+version1+' المعتمدة. الأقسام أدناه لهذه النسخة.');
 for(const id of ['#cwApprove','#cwChatForm','#cwIssues','#cwStatus','#cwExportLevelPick'])assert.equal(await inPanel(page,id),true,id+' is the workspace\'s own, in the panel');
 assert.equal(await inPanel(page,'.cw-downloads'),true,'the downloads too');
 if(ctx.phone){
  // the dock's button opens the sheet; the focus goes into it and the model is drawn above it
  assert.equal(await text(page,'#panelToggle .mobile-label'),'مشروعي والأدوات');
  await press('#panelToggle');await panelOnScreen(page,press,ctx);
  assert.equal(await page.evaluate(()=>document.getElementById('left').contains(document.activeElement)),true,'the focus moves into the sheet');
  assert.ok((await studio(page)).panel.squeeze<1,'the model is drawn above the open sheet');
  ctx.shots.push(await shot(page,'panel-open-'+width));
  await page.keyboard.press('Escape');
  await page.waitForFunction(()=>!document.getElementById('left').classList.contains('open'));
  assert.equal(await page.evaluate(()=>document.activeElement?.id),'panelToggle','Esc closes it, back to its button');
  assert.equal((await studio(page)).panel.squeeze,1,'the picture is whole again');
 }else ctx.shots.push(await shot(page,'panel-open-'+width));

 // Review: the version's notes, blocking apart from advisory.
 await section(page,press,ctx,'review');
 view=await panelView(page);
 assertReview(await reviewNotes(page),view.badges.review,await text(page,'#cwIssuesSummary'));
 await assertLayout(page,'review');
 ctx.shots.push(await shot(page,'panel-review-'+width));
 if(!ctx.phone){
  // Esc folds the open section, the focus on its heading
  await page.locator('#mpSec-review > summary').focus();await page.keyboard.press('Escape');
  assert.equal(await page.evaluate(()=>document.getElementById('mpSec-review').open),false,'Esc folds the open section');
  assert.equal(await page.evaluate(()=>document.activeElement?.closest('summary')?.parentElement?.id),'mpSec-review','the focus stays on its heading');
  assert.equal((await studio(page)).open,true,'the studio stays open');
 }

 // Files: each one checked against the version, then saved.
 await section(page,press,ctx,'files');
 assert.equal(await shown(page,'#mpDraftFiles'),false,'an approved version: no draft line');
 const names=[];
 names.push(await download(page,press,'#acsPanelMember [data-format=pdf]'));
 await statusHas(page,'تم تنزيل الملف: ');
 names.push(await download(page,press,'#mpModelFile'));
 if(!ctx.phone){
  names.push(await download(page,press,'#acsPanelMember [data-format=svg]:not([data-levels])'));
  await page.locator('#mpSec-files .cw-more > summary').click();
  for(const format of ['dxf','ifc','gltf','obj','review'])names.push(await download(page,press,'#acsPanelMember [data-format='+format+']:not([data-levels])'));
 }
 const ext=names.map(n=>n.slice(n.lastIndexOf('.')));
 assert.deepEqual(ext,ctx.phone?['.pdf','.json']:['.pdf','.json','.svg','.dxf','.ifc','.gltf','.zip','.json'],'the files: '+names.join(' '));
 // a file that does not match its version is refused and not saved
 ctx.tamper='pdf';let saved=false;const onDownload=()=>{saved=true;};page.on('download',onDownload);
 await press('#acsPanelMember [data-format=pdf]');
 await statusHas(page,MISMATCH);await idle(page);await delay(500);
 page.off('download',onDownload);ctx.tamper=null;
 assert.equal(saved,false,'the file that does not match is not saved');
 await assertLayout(page,'files');
 ctx.shots.push(await shot(page,'panel-files-'+width));
 assert.deepEqual(ctx.workspaceActions.filter(a=>!READS.has(a)),[],'reads only so far');
 assert.deepEqual(await stats(ctx.backend),paid,'nothing paid started');

 // Two notes on the model: the first is moved to the written edit, the second is still to move.
 await writeNote(page,'وسّع المدخل');
 await page.evaluate(()=>document.getElementById('bNotesApply').click());
 assert.ok((await page.locator('#cwChat').inputValue()).includes(': وسّع المدخل'),'carried to the written edit');
 await writeNote(page,'أضف نافذة هنا');
 assert.deepEqual(await engineerNotes(page),['وسّع المدخل','أضف نافذة هنا']);

 // Written edit: the same cost confirmation; cancelled sends nothing; sent, a new version.
 await section(page,press,ctx,'edit');
 assert.equal(await shown(page,'#cwEditApprovalNotice'),true,'an approved version: the new-draft box');
 await page.locator('#cwEditApprovalConfirm').check();
 // his own request before the note, which stays in the box
 await page.locator('#cwChat').fill('غيّر عرض الفراغ B مع تثبيت الفراغ المقفل.\n'+await page.locator('#cwChat').inputValue());
 await press('#cwChatSubmit');
 const confirm=page.locator('#cwPaidConfirm[open]');await confirm.waitFor({state:'visible'});
 assert.ok((await confirm.textContent()).includes(COST),'the cost, as in the workspace');
 assert.equal(await text(page,'#cwConfirmGenerate'),'أرسل التعديل');
 ctx.shots.push(await shot(page,'panel-edit-confirm-'+width));
 if(ctx.phone){
  await page.keyboard.press('Escape');
  await page.waitForFunction(()=>!document.querySelector('#cwPaidConfirm[open]'));
  assert.equal(await page.evaluate(()=>document.getElementById('left').classList.contains('open')),true,'Esc closes the dialog, not the sheet');
 }else await press('#cwCancelGenerate');
 await page.waitForFunction(()=>document.querySelector('#cwStatus').textContent.startsWith('لم يُرسل التعديل'));
 assert.equal(await inPanel(page,'#cwStatus'),true,'said in the panel');
 await saidOnScreen(page,'لم يُرسل التعديل');
 assert.deepEqual(ctx.workspaceActions.filter(a=>!READS.has(a)),[],'cancelled: nothing sent');
 await press('#cwChatSubmit');await confirm.waitFor({state:'visible'});await press('#cwConfirmGenerate');
 await page.waitForFunction(()=>document.querySelector('#cwStatus').textContent.includes('تم حفظ المخطط'),null,{timeout:60000});
 await idle(page);
 const second=await workspace(page,{action:'state'});
 const v2=second.head,version2=second.history.find(v=>v.revision_id===v2).version;
 assert.notEqual(v2,v1,'a new version');
 let state=await studio(page);
 assert.deepEqual([state.open,state.revision,state.draft,state.own,state.designer],[true,v2,true,true,false],'the studio stays open, on what the edit made');
 // a note not sent yet is still there on the new version of the same project; the sent one is not
 assert.deepEqual(await engineerNotes(page),['أضف نافذة هنا'],'the unsent note follows the project');
 await section(page,press,ctx,'versions');
 view=await panelView(page);
 assert.equal(view.versions.length,2,'the new version is listed');
 const row2=view.versions.find(v=>v.revision===v2),row1=view.versions.find(v=>v.revision===v1);
 assert.equal(row2.current,true);assert.match(row2.words,/^النسخة \d+ · مسودة$/);assert.equal(row2.action,'معروضة الآن');
 assert.equal(row1.action,'اعرضها هنا');assert.match(row1.words,/معتمدة تخطيطيًا$/);
 assert.equal(view.shown,'في الاستوديو: مجسّم مسودة النسخة '+version2+'، قبل الاعتماد. الأقسام أدناه لهذه النسخة.');
 assert.equal(view.badges.files,'بعد الاعتماد');
 ctx.shots.push(await shot(page,'panel-versions-'+width));
 // its files wait for its approval
 await section(page,press,ctx,'files');
 assert.equal(await text(page,'#mpDraftFiles'),'النسخة '+version2+' مسودة: لا ملفات معتمدة لها قبل اعتمادها.');
 assert.equal(await shown(page,'#acsPanelMember .cw-downloads'),false,'no approved file offered for a draft');

 // Approval: the same box and call; then the approved version opens in the studio.
 await section(page,press,ctx,'approve');
 assert.equal(await page.locator('#cwApprove').isDisabled(),true,'not before the box is ticked');
 assert.ok((await text(page,'#cwApprovalNote')).length>0,'the approval line');
 await page.locator('#cwApproveConfirm').check();
 assert.equal(await page.locator('#cwApprove').isDisabled(),false);
 ctx.shots.push(await shot(page,'panel-approve-'+width));
 const said=saidOnScreen(page,'اعتُمد المخطط',120000);said.catch(()=>{});
 await press('#cwApprove');
 await page.waitForFunction(v=>{const s=window.ACS.memberStudioState();return s.open&&s.revision===v&&!s.draft;},v2,{timeout:120000});
 await idle(page);
 state=await studio(page);assert.equal(state.version,version2);
 assert.deepEqual(await engineerNotes(page),['أضف نافذة هنا'],'and stays when the version is approved');
 view=await panelView(page);
 assert.equal(view.shown,'في الاستوديو: النسخة '+version2+' المعتمدة. الأقسام أدناه لهذه النسخة.');
 assert.equal(view.badges.approve,'معتمدة تخطيطيًا');
 await said;   // 26 December 2026: the status line was scrolled out of the panel, and nothing was said
 ctx.shots.push(await shot(page,'panel-approved-'+width));

 // Versions: the first one opens in the studio from the list.
 await section(page,press,ctx,'versions');
 await press('#mpVersions > li[data-revision="'+v1+'"] button');
 await page.waitForFunction(v=>{const s=window.ACS.memberStudioState();return s.open&&s.revision===v;},v1,{timeout:120000});
 await idle(page);
 assert.equal((await panelView(page)).shown,'في الاستوديو: النسخة '+version1+' المعتمدة. الأقسام أدناه لهذه النسخة.');
 assert.deepEqual(await engineerNotes(page),['أضف نافذة هنا'],'and when an earlier version opens');
 ctx.shots.push(await shot(page,'panel-version-opened-'+width));

 await photoCase(page,press,ctx,{source:'approved',revision:v1,width});
 ctx.shots.push(await shot(page,'panel-photo-'+width));
 assert.deepEqual(ctx.workspaceActions.filter(a=>!READS.has(a)),['chat_edit','approve'],'the edit and the approval, nothing else written');
 const after=await stats(ctx.backend);
 assert.equal(after.generation,paid.generation,'no new generation');assert.equal(after.chat,paid.chat+1,'one written edit (the offline stand-in)');

 // The way back: every part back in the workspace.
 if(ctx.phone)await page.evaluate(()=>window.ACS.setProjectPanelOpen(false));
 await press('#memberBack');
 await page.waitForFunction(()=>window.ACS.memberStudioState().open===false&&!document.getElementById('designWorkspace').hidden);
 for(const id of ['#cwApprove','#cwChatForm','#cwIssues','#cwStatus','#cwExportLevelPick','.cw-downloads'])
  assert.equal(await page.evaluate(s=>!!document.querySelector(s)?.closest('#designWorkspace'),id),true,id+' is back in the workspace');
 assert.equal((await studio(page)).panel.moved,0);
 ctx.shots.push(await shot(page,'panel-back-'+width));
}

async function designerCase(page,press,ctx){
 const width=ctx.width,name='مسودة في الاستوديو '+width;
 await designedVersion(page,press,ctx.backend,name);
 const data=await workspace(page,{action:'state'});
 assert.equal(data.authority.can_approve_concept,true,data.authority.brief_match_block||'the imported villa passes the server review');
 assert.ok(!data.authority.brief_match_block,'the panel starts from a verified design');
 const revision=data.head,version=data.history.find(v=>v.revision_id===revision).version;
 const paid=await stats(ctx.backend);
 await waitOpen(page);
 ctx.workspaceActions.length=0;
 let view=await panelView(page);
 assert.equal(view.tab.selected,'true');
 assert.equal(view.shown,'في الاستوديو: مجسّم المصمم لمسودة النسخة '+version+'، قبل الاعتماد. الأقسام أدناه لهذه النسخة.');
 // Files: a draft has no approved ones, and says so; what the designer delivered stands under that (25 Dec audit, page_ui4#0).
 await section(page,press,ctx,'files');
 assert.equal(await text(page,'#mpDraftFiles'),'النسخة '+version+' مسودة: لا ملفات معتمدة لها قبل اعتمادها. ما سلّمه المصمم متاح أدناه.');
 assert.equal(await shown(page,'#mpSec-files #cwDesignFiles'),true,'the designer\'s own files are here');
 assert.equal(await shown(page,'#acsPanelMember .cw-downloads'),false);
 assert.equal(await shown(page,'#mpModelFile'),false);
 assert.equal((await panelView(page)).badges.files,'ملفات التصميم','the folded section says there is something in it');
 await assertLayout(page,'designer files');
 ctx.shots.push(await shot(page,'designer-files-'+width));
 // Approval blocked: the review holds it (faked here: a note that blocks it), and the panel says why.
 ctx.block=true;
 await page.evaluate(()=>document.getElementById('mpStatus').scrollIntoView({block:'start'}));
 await press('#cwReload');await statusHas(page,'فتحنا آخر نسخة محفوظة');await idle(page);
 assert.equal((await studio(page)).open,true,'the studio stays open');
 await section(page,press,ctx,'approve');
 assert.match(await text(page,'#cwApprovalNote'),/^يمنع الاعتماد: ملاحظة واحدة — تعذّر إكمال التحقق\./);
 await page.locator('#cwApproveConfirm').check();
 assert.equal(await page.locator('#cwApprove').isDisabled(),true,'a blocked version cannot be approved');
 await assertLayout(page,'designer approve');
 ctx.shots.push(await shot(page,'designer-approve-blocked-'+width));
 await section(page,press,ctx,'review');
 const notes=await reviewNotes(page);
 assertReview(notes,(await panelView(page)).badges.review,await text(page,'#cwIssuesSummary'));
 assert.ok(notes.some(n=>n.severity==='fix'&&n.title.includes('تعذّر إكمال التحقق')),'the blocking note, apart');
 ctx.shots.push(await shot(page,'designer-review-'+width));
 ctx.block=false;
 // Versions: the draft is the one shown.
 await section(page,press,ctx,'versions');
 view=await panelView(page);
 assert.deepEqual(view.versions.map(v=>v.action),['معروضة الآن']);
 // The photo of the designer's model.
 await photoCase(page,press,ctx,{source:'designer',revision,width});
 ctx.shots.push(await shot(page,'designer-photo-'+width));
 assert.deepEqual(ctx.workspaceActions.filter(a=>!READS.has(a)),[],'nothing written');
 assert.deepEqual(await stats(ctx.backend),paid,'nothing paid started');
 if(ctx.phone){
  await press('#mpBoundary');
  const editor=page.locator('#mpBoundaryEditor');
  assert.ok(await editor.evaluate(d=>d.scrollWidth<=d.clientWidth+1));
  if(!await editor.locator('fieldset').count())await editor.getByText('+ فتحة بوابة').tap();
  const gate=editor.locator('fieldset').first();
  await gate.locator('select[aria-label="ضلع البوابة"]').selectOption('N');
  await gate.locator('input').first().fill('999');
  const submit=editor.getByText('حفظ السور في مسودة جديدة');
  assert.ok(await submit.isDisabled());
  await gate.locator('input').first().fill('3');
  assert.ok(await submit.isEnabled());
  ctx.shots.push(await shot(page,'wall-preview-'+width));
  await submit.tap();
  await page.waitForFunction(id=>window.ACS?.memberStudioState?.().revision!==id&&window.ACS?.memberStudioState?.().own,revision,{timeout:40000});
  const after=await workspace(page,{action:'state'});
  assert.notEqual(after.head,revision);
  const current=await page.evaluate(()=>window.ACS.exportModel().site);
  assert.ok(current.boundary_wall&&current.boundary_wall_h===2.4);
  assert.ok(current.features.some(g=>g.kind==='gate'&&g.edge==='N'&&g.span[0]===3));
  assert.deepEqual(ctx.workspaceActions.filter(a=>!READS.has(a)),['add_boundary']);
  assert.deepEqual(await stats(ctx.backend),paid,'the new perimeter needs no paid call');
  ctx.shots.push(await shot(page,'wall-draft-'+width));
 }
 if(ctx.phone)await page.evaluate(()=>window.ACS.setProjectPanelOpen(false));
 await press('#memberBack');
 await page.waitForFunction(()=>window.ACS.memberStudioState().open===false&&!document.getElementById('designWorkspace').hidden);
 assert.equal(await page.evaluate(()=>!!document.getElementById('cwApprove').closest('#designWorkspace')),true);
}

// A designer café: a single paid edit in the isolated fixture must display the new
// draft with the original counter and the added items before any second approval.
async function cafeCase(page,press,ctx){
 // step 5: neither the draft's own model nor the café's designer files can be had, so the opening
 // leaves the member on its review, quietly
 const start=await page.evaluate(()=>({...window.ACS.memberStudioState(),step:document.querySelector('[data-step][aria-current]')?.dataset.step,status:document.getElementById('cwStatus').textContent,bad:document.getElementById('cwStatus').classList.contains('bad')}));
 assert.deepEqual([start.landing,start.landingWhy,start.open,start.step,start.bad],['steps','failed',false,'3',false],JSON.stringify(start));
 assert.match(start.status,/مشروعك جاهز/);
 ctx.modelBack=true;
 await page.locator('#cwApproveConfirm').check();await press('#cwApprove');await idle(page);
 const first=await workspace(page,{action:'state'}),v1=first.head;
 await press('#cwShow3D');await waitOpen(page);
 assert.equal((await studio(page)).revision,v1);
 await page.evaluate(()=>window.ACS.guestView('cutaway','F0'));
 await delay(800);await shot(page,'cafe-before-'+ctx.width);
 await section(page,press,ctx,'edit');
 await page.locator('#cwEditApprovalConfirm').check();
 await page.locator('#cwChat').fill('أضف للمقهى طاولتين وأربعة كراسي مع الاحتفاظ بالكاونتر');
 await press('#cwChatSubmit');await press('#cwConfirmGenerate');
 await statusHas(page,'تم حفظ المخطط',60000);await idle(page);
 const current=await workspace(page,{action:'state'});
 const view=await studio(page);
 assert.notEqual(current.head,v1);assert.equal(view.revision,current.head);
 assert.equal(view.draft,true);assert.ok(view.own);assert.equal(view.designer,false);
 assert.equal(current.baseline,v1);
 // The design's own pieces, as they are with the display finishing off: it draws them in detail.
 const inspect=()=>page.evaluate(async()=>{
   const {model}=await import('/app/ui/workspace-ui-wiring.js');
   const pieces=[];window.ACS.setStaging(false);
   model.traverseVisible(obj=>{if(obj.isMesh&&/^(FURN|OBJ)\|/.test(obj.userData.tag))pieces.push(obj.userData.tag);});
   window.ACS.setStaging(true);
   return {pieces,mode:window.ACS.guestViewState().mode,text:document.getElementById('cwEditPreview').textContent};
 });
 // finished like the version it came from (owner 2026-12-24), not left as plain walls
 await page.waitForFunction(()=>window.ACS.stagingState().ready,null,{timeout:60000});
 await delay(1200);
 const after=await inspect();
 assert.equal(after.mode,'cutaway');assert.match(after.text,/طاولة × 2/);assert.match(after.text,/كرسي × 4/);
 assert.equal(new Set(after.pieces.filter(name=>name.includes('طاولة'))).size,2);
 assert.equal(after.pieces.filter(name=>name.includes('كاونتر')).length,1);
 assert.equal(new Set(after.pieces.filter(name=>name.includes('كرسي'))).size,4);
 await shot(page,'cafe-after-'+ctx.width);
 await panelOnScreen(page,press,ctx);
 assert.equal(await shown(page,'#mpSec-photo'),false);await assertLayout(page,'edited café');
 await shot(page,'cafe-review-'+ctx.width);
 // The edited draft opens in the studio by itself on coming back; its button on the steps opens the same one.
 await page.reload();const again=await landed(page);
 assert.deepEqual([again.landing,again.landingWhy,again.revision],['studio','opened',current.head],JSON.stringify(again));
 await toSteps(page,press);await page.locator('#cwEditPreview button').waitFor({state:'visible',timeout:60000});
 await press('#cwEditPreview button');await waitOpen(page);
 assert.equal((await studio(page)).revision,current.head);
 assert.deepEqual((await inspect()).pieces,after.pieces);
 if(ctx.phone)await press('#mobileToolsToggle');
 await press('#camBar button[data-view="walk"]');
 await page.waitForFunction(()=>document.getElementById('walkHUD').classList.contains('on'));
 await delay(600);
 assert.deepEqual((await inspect()).pieces,after.pieces,'the walk keeps all seven items visible in the scene');
 assert.equal((await studio(page)).revision,current.head);
 // On a phone, actually enter through the door and look right at the seating.
 if(ctx.phone){
   const cdp=await page.context().newCDPSession(page);
   const touch=(type,x,y)=>cdp.send('Input.dispatchTouchEvent',{type,touchPoints:type==='touchEnd'?[]:[{x,y,id:1}]});
   const position=()=>page.evaluate(async()=>{
     const w=await import('/app/ui/workspace-ui-wiring.js');
     const {x,z}=w.camera.position;
     return {x,z,yaw:w.walkState.yaw};
   });
   const pad=await page.locator('#joy').boundingBox(),x=pad.x+pad.width/2,y=pad.y+pad.height/2;
   const start=await position();
   await touch('touchStart',x,y);await touch('touchMove',x,y-58);
   let walked=0;
   try{
     for(let i=0;i<60&&walked<3.4;i++){
       await delay(120);const at=await position();walked=Math.hypot(at.x-start.x,at.z-start.z);
     }
   }finally{await touch('touchEnd');}
   assert.ok(walked>=3,'crossed the doorway');
   await touch('touchStart',36,360);
   for(let i=1;i<=8;i++)await touch('touchMove',36+i*39,360+i*8);
   await touch('touchEnd');await delay(400);
   assert.ok((await position()).yaw<start.yaw-.5,'turned to the right');
   assert.deepEqual((await inspect()).pieces,after.pieces);
   console.log('PASS: entered the café on foot, turned toward the seating',walked.toFixed(2));
 }
 await shot(page,'cafe-walk-'+ctx.width);
 await press('#wExit');
 await page.waitForFunction(()=>!document.getElementById('walkHUD').classList.contains('on'));
 assert.equal((await stats(ctx.backend)).chat,1);
 assert.equal(ctx.workspaceActions.filter(a=>a==='approve').length,1);
 console.log('PASS: draft, visible geometry and reopen, one edit, no auto-approval',JSON.stringify(after));
 await section(page,press,ctx,'approve');
 await page.locator('#cwApproveConfirm').check();await press('#cwApprove');
 await page.waitForFunction(v=>{const s=window.ACS.memberStudioState();return s.open&&s.revision===v&&!s.draft;},current.head,{timeout:90000});
 await idle(page);
 const approved=await studio(page);
 assert.equal(approved.own,false);assert.equal(approved.designer,false);
 assert.equal((await stats(ctx.backend)).chat,1);
 assert.equal((await workspace(page,{action:'state'})).baseline,current.head);
 console.log('PASS: explicit approval opened the edited version without fallback');
}

// 26 Dec 2026: the review asks him which storey is on the street, and he answers without paying: on the
// steps for one question, in the studio's panel for the other, whose «لا» is pressed on the steps too. The note goes
// and the version is approved.
async function streetCase(page,press,ctx){
 const paid=await stats(ctx.backend);
 const yes='نعم، الدور الأول على شارع',no='لا، احذف هذا الباب';
 for(const [question,label,panel] of [['street_storey','الدور الأول هو الذي على مستوى الشارع',false],['upper_street',yes,true],['no_upper_street',no,false]]){
  const step=(panel?'panel-':label===no?'no-':'steps-')+ctx.width;
  await toSteps(page,press);
  await newProject(page,press,'سؤال الشارع '+step);
  const project=await page.evaluate(()=>window.ACS.projectId);
  const seeded=await fetch(ctx.backend+'/test-seed-street',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({project,question:question.replace('no_','')})});
  assert.ok(seeded.ok,'the plan is in the project');
  const first=(await seeded.json()).revision_id;
  await page.reload();await statusHas(page,'مشروعك جاهز');
  if(panel){if(!(await landed(page)).open){await press('#cwShow3D');await waitOpen(page);}await section(page,press,ctx,'review');}
  else await toSteps(page,press);
  assert.equal((await workspace(page,{action:'state'})).authority.can_approve_concept,false,'the question stops the approval');
  ctx.workspaceActions.length=0;
  const button='#cwIssues button[data-street-answer="'+question+'"]';
  assert.equal(await inPanel(page,'#cwIssues'),panel);
  const summary='#cwIssues > li:has(button[data-street-answer]) details > summary';
  await press(summary);
  assert.deepEqual(await page.locator('#cwIssues button[data-street-answer]').allTextContents(),question==='street_storey'?[label]:[yes,no]);
  await page.locator(button).scrollIntoViewIfNeeded();await delay(200);
  ctx.shots.push(await shot(page,'street-question-'+step));
  // each a finger high, and none touches the next: the free answers, and the paid way beside or under them
  const [gap,high,wide]=await page.locator('#cwIssues > li:has(button[data-street-answer]) details button').evaluateAll(all=>{
   const at=all.map(n=>n.getBoundingClientRect());
   return [Math.min(...at.flatMap((a,i)=>at.slice(i+1).map(b=>Math.max(a.left-b.right,b.left-a.right,b.top-a.bottom)))),
    Math.min(...at.map(r=>r.height)),at.every(r=>r.left>=0&&r.right<=innerWidth)];});
  assert.ok(gap>=6&&high>=44&&wide,'a finger\'s way between the buttons, each 44 high and whole: '+[gap,high,wide]);
  // the written edit is given the change to draw, never our question
  await press('#cwIssues > li:has(button[data-street-answer]) details button:not([data-street-answer])');
  const asked=await page.locator('#cwChat').inputValue();
  assert.ok(!asked.includes('؟')&&!asked.includes('على شارع')&&/الباب|باب المدخل/.test(asked),asked);
  // the same answer, typed: «نعم», or the words of the note in his own spelling. He is shown the free confirmation, and may hold back
  const typed=panel?'نعم':label===no?'لا':'الدور الارضي تحت مستوى الشارع والمدخل من الدور الاول';
  await page.locator('#cwChat').fill(typed);await press('#cwChatForm button[type="submit"]');
  await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
  const told=await page.locator('#cwPaidConfirm').textContent();
  assert.ok(told.includes('«'+label+'»')&&/لا يُستدعى الذكاء الاصطناعي، فهو بلا تكلفة/.test(told),told);
  await delay(300);ctx.shots.push(await shot(page,'street-typed-'+step));
  await press('#cwCancelGenerate');await page.locator('#cwPaidConfirm').waitFor({state:'hidden'});
  assert.equal(await page.locator('#cwChat').inputValue(),typed,'he held back: his words stay');
  assert.deepEqual(ctx.workspaceActions.filter(a=>!READS.has(a)),[],'nothing was sent');
  await page.locator('#cwChat').fill('');
  if(panel)await section(page,press,ctx,'review');
  await press(button);
  await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
  assert.match(await page.locator('#cwPaidConfirm').textContent(),label===no?/بعد حذف باب «المدخل العلوي» في الجدار الشمالي من الدور الأول.*فهو بلا تكلفة/:/لا يُستدعى الذكاء الاصطناعي، فهو بلا تكلفة/);
  await delay(300);ctx.shots.push(await shot(page,'street-confirm-'+step));
  await press('#cwConfirmGenerate');
  await statusHas(page,label===no?'سجّلنا جوابك: تم حذف باب «المدخل العلوي»':'سجّلنا جوابك في اسم الدور',60000);await idle(page);
  const after=await workspace(page,{action:'state'});
  assert.notEqual(after.head,first);assert.equal(after.history.length,2,'one new version, and the first is kept');
  assert.equal(after.authority.can_approve_concept,true,JSON.stringify(after.review_findings));
  assert.equal(await page.locator('#cwIssues button[data-street-answer]').count(),0,'the question is gone');
  assert.deepEqual(ctx.workspaceActions.filter(a=>!READS.has(a)),['street_answer']);
  assert.deepEqual(await stats(ctx.backend),paid,'nothing paid started');
  if(panel){await landed(page);if(!(await studio(page)).open){await press('#cwShow3D');await waitOpen(page);}await section(page,press,ctx,'approve');}
  await page.locator('#cwApproveConfirm').check();await press('#cwApprove');await idle(page);
  await page.waitForFunction(async head=>{const s=await window.ACS_AUTH.freshSession();const v=await window.ACS_AUTH.acsFetchJSON('/v1/projects/'+window.ACS.projectId+'/workspace',{action:'state'},s.access_token);return v.baseline===head;},after.head,{timeout:60000});
  console.log('PASS: «'+label+'» free '+(panel?'in the studio\'s panel':'on the steps')+', then approved');
 }
}

(async()=>{
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'acs-member-panel-'));
 const servers=[],logs=[];
 const start=(port,designer,cafe=false)=>{
  const child=spawn(process.env.PYTHON||'python',['tests/remediation/connected_workspace_browser_server.py','--port',String(port),'--database',path.join(tmp,'plans-'+port+'.sqlite3'),...(designer?['--designer']:[]),...(cafe?['--cafe']:[])],
   {cwd:ROOT,stdio:['ignore','pipe','pipe'],env:{...process.env,ACS_RL_GEN_HOUR:'40',ACS_RL_GEN_DAY:'80'}});
  const log={port,text:''};logs.push(log);const append=b=>{log.text=(log.text+String(b)).slice(-8000);};
  child.stdout.on('data',append);child.stderr.on('data',append);servers.push(child);
  return 'http://127.0.0.1:'+port;
 };
 const only=process.env.ACS_MEMBER_PANEL_CASES?new Set(process.env.ACS_MEMBER_PANEL_CASES.split(',')):null;
 const quickBackend=start(PORT,false),designerBackend=start(PORT+1,true);
 // Each café case starts from the same approved source in its own SQLite project.
 const cafes=[393,1440].filter(width=>!only||only.has('cafe-'+width)).map((width,i)=>({
   key:'cafe-'+width,width,viewport:width===393?PHONE:DESKTOP,phone:width===393,
   run:cafeCase,backend:start(PORT+2+i,false,true)
 }));
 const shots=[];
 let browser,activePage,activeCase;
 try{
  for(const backend of [quickBackend,designerBackend,...cafes.map(c=>c.backend)]){
   let ready=false;for(let i=0;i<80;i++){try{if((await fetch(backend+'/health')).ok){ready=true;break;}}catch(e){}await delay(250);}
   assert.ok(ready,'fixture backend did not start: '+JSON.stringify(logs));
  }
  browser=await PW.launch({headless:true,args:['--no-sandbox','--enable-unsafe-swiftshader']});
  const cases=[
   ...cafes,
   {key:'quick-393',width:393,viewport:PHONE,phone:true,run:quickCase,backend:quickBackend},
   {key:'quick-1440',width:1440,viewport:DESKTOP,phone:false,run:quickCase,backend:quickBackend},
   {key:'street-393',width:393,viewport:PHONE,phone:true,run:streetCase,backend:quickBackend},
   {key:'street-1440',width:1440,viewport:DESKTOP,phone:false,run:streetCase,backend:quickBackend},
   {key:'designer-393',width:393,viewport:PHONE,phone:true,run:designerCase,backend:designerBackend},
   {key:'designer-1440',width:1440,viewport:DESKTOP,phone:false,run:designerCase,backend:designerBackend},
  ].filter(item=>!only||only.has(item.key));
  for(const item of cases){
   const context=await browser.newContext({viewport:item.viewport,acceptDownloads:true,...(item.phone?{isMobile:true,hasTouch:true,deviceScaleFactor:2}:{})});
   context.setDefaultTimeout(45000);
   const page=await context.newPage();
   activePage=page;activeCase=item.key;
   const ctx={width:item.width,phone:item.phone,backend:item.backend,workspaceActions:[],photoreal:[],shots,tamper:null,block:false};
   const errors=[],consoleErrors=[],outside=[],routeErrors=[];let closing=false;
   page.on('pageerror',e=>errors.push(e.message.slice(0,600)));
   page.on('console',message=>{
    if(message.type()!=='error')return;
    const where=message.location()?.url||'';
    // the designer's rows on the backend without the designer; the photo start the server refuses (no key)
    if(/status of 403/.test(message.text())&&/\/workspace$/.test(where))return;
    if(/status of 5\d\d/.test(message.text())&&/\/workspace\/photoreal$/.test(where))return;
    consoleErrors.push(message.text().slice(0,300)+(where?' @ '+where:''));
   });
   const press=selector=>item.phone?page.locator(selector).first().tap():page.locator(selector).first().click();
   const handleRoute=async route=>{
    const request=route.request(),url=new URL(request.url());
    if(url.hostname==='acs-engine.onrender.com'){
     const body=request.method()==='POST'?request.postDataJSON():null;
     const photo=url.pathname.endsWith('/workspace/photoreal');
     if(body&&/\/(workspace|plan\/commands)$/.test(url.pathname))ctx.workspaceActions.push(body.action);
     if(body&&photo)ctx.photoreal.push(body);
     // Intercept locally before even the fixture server. Exercise the entire capture
     // and submission loop, then end the simulated job without producing paid images.
     if(photo&&['album','album_status'].includes(body?.action)){
      const album={id:body.album_id,state:body.action==='album'?'RUNNING':'FAILED',items:[]};
      return route.fulfill({headers:{'Access-Control-Allow-Origin':ORIGIN},json:{ok:true,album}});
     }
     // No original archive was produced by the synthetic café seed.
     if(item.key.startsWith('cafe-')&&body?.action==='draft_model'&&!ctx.modelBack)
      return route.fulfill({json:{ok:true,revision_id:body.revision_id,building:null}});
     if(item.key.startsWith('cafe-')&&body?.action==='designer_files')return route.fulfill({json:{ok:true,files:[],notices:[]}});
     const response=await route.fetch({url:item.backend+url.pathname+url.search});
     // the photo service, on as far as the page can tell (the server has no key: the start is refused)
     if(photo&&body?.action==='list'&&response.ok()){const data=await response.json();return route.fulfill({response,json:{...data,enabled:true,remaining:3,per_day:5,albums_remaining:1}});}
     // a file that does not match its version (one byte changed)
     if(body?.action==='artifact'&&body.format===ctx.tamper&&response.ok()){
      const data=await response.json();const bytes=Buffer.from(data.data_base64,'base64');bytes[bytes.length>>1]^=1;
      return route.fulfill({response,json:{...data,data_base64:bytes.toString('base64')}});
     }
     // a review that blocks the approval: one note that blocks it, and the server's «not approvable»
     if(body?.action==='state'&&ctx.block&&response.ok()){
      const data=await response.json();
      const advisory=(Array.isArray(data.review_findings)?data.review_findings:[]).filter(f=>f?.severity==='advisory');
      const findings=[...advisory,{code:'VERIFICATION_UNAVAILABLE',severity:'error'}];
      return route.fulfill({response,json:{...data,review_findings:findings,acceptance_gate:null,authority:{...(data.authority||{}),can_approve_concept:false,grader:null}}});
     }
     return route.fulfill({response});
    }
    if(url.origin!==ORIGIN){outside.push(request.url().slice(0,160));return route.abort();}
    return route.fulfill(publicResponse(PUB,url.pathname,CSP));
   };
   await page.route('**/*',async route=>{
    try{return await handleRoute(route);}
    catch(error){if(closing||page.isClosed())return;routeErrors.push(String(error?.message||error).slice(0,300));try{await route.abort('failed');}catch(_){}}
   });
   await signIn(page,press);
   await item.run(page,press,ctx);
   assert.deepEqual(errors,[],'no page errors');
   assert.deepEqual(consoleErrors,[],'no console errors');
   assert.deepEqual(outside,[],'no request leaves the page\'s origin and the fixture backend');
   assert.deepEqual(routeErrors.filter(e=>!/disposed|closed|aborted|navigat/i.test(e)),[],'request routing failed during the case');
   console.log('PASS member studio panel '+item.key);
   closing=true;await context.close();
  }
  console.log('Screenshots: '+shots.join(' '));
 }catch(error){
  const evidence={case:activeCase,backend_logs:logs.map(log=>({port:log.port,text:log.text.slice(-1500)}))};
  if(activePage&&!activePage.isClosed()){
   try{evidence.ui=await activePage.evaluate(()=>({status:document.querySelector('#cwStatus')?.textContent,studio:window.ACS?.memberStudioState?.(),line:document.getElementById('status')?.textContent,shown:document.getElementById('mpShown')?.textContent}));}catch(e){evidence.ui_error=e.message;}
   try{fs.mkdirSync(OUTPUT,{recursive:true});await activePage.screenshot({path:path.join(OUTPUT,'failure.png'),timeout:5000});}catch(e){}
  }
  console.error('MEMBER STUDIO PANEL FAILURE DIAGNOSTICS '+JSON.stringify(evidence).slice(0,5000));
  throw error;
 }finally{if(browser)await browser.close();for(const child of servers)child.kill('SIGTERM');fs.rmSync(tmp,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
