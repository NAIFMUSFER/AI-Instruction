'use strict';
// «أدوات المجسّم» for a signed-in customer, in the shipped UI (owner 2026-12-02:
// «أول ما يدخل بيتوقع نفس هذي المميزات، وإذا سجل تختفي هذي المميزات»). The visitor's
// model tools (layers and their counts, section, finishes, engineer notes, sun study,
// VR, exports, quality, the text alternative) lived only on the visitor page. From
// step ٤ of an approved version the member now opens them on his own model:
//   - an approved ACS model (quick generation), at 393 px and 1440 px;
//   - an approved ACS Designer design (the pilot's villa), at 393 px.
// The tools page calls no server, saves nothing on the device and starts nothing paid;
// leaving it returns to the same version, unchanged. Engineer notes travel as text to
// «تعديل بالكتابة», where nothing is sent until the member sends it himself.
// Since owner 2026-12-10 (IMG_7900) there is one way into the 3D: step ٤ shows «عرض المجسّم»
// alone, and the tools page is reached from under the model once it is on screen.
// The workspace routes, store, review and approval are real; the provider and the
// Managed Agents API are the offline stand-ins of connected_workspace_browser_server.py.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {spawn}=require('node:child_process');
const PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(ROOT,'netlify.toml'),'utf8'))[1];
// Sign-in works only on the official site's origin (any other is a preview copy).
const ORIGIN=/OFFICIAL_ORIGIN\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(PUB,'app','boot','api-base.js'),'utf8'))[1];
const MIME={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json','.svg':'image/svg+xml','.jpg':'image/jpeg'};
// ACS_MODEL_TOOLS_UI_PORT picks the first of two loopback ports (two runs side by side need their own).
const PORT=Number(process.env.ACS_MODEL_TOOLS_UI_PORT||8899);
// ACS_MODEL_TOOLS_UI_SHOTS, a folder for screenshots of the button, the tools page and the return.
const SHOTS=process.env.ACS_MODEL_TOOLS_UI_SHOTS||'';
const delay=ms=>new Promise(r=>setTimeout(r,ms));
const VILLA_BRIEF='فيلا سكنية من دورين وملحق علوي على أرض ٢٠×٣٠ م، مجلس رجال قرب المدخل، أربع غرف نوم ومصعد.';
const PHONE={width:393,height:852},SHORT_PHONE={width:390,height:664},DESKTOP={width:1440,height:900};
const STUDIO_KEYS=['acs_member_studio_v1','acs_member_studio_v1:model','acs_member_studio_v1:notes'];

const statusHas=(page,text,timeout=30000)=>page.waitForFunction(t=>document.querySelector('#cwStatus')?.textContent.includes(t),text,{timeout});
async function workspace(page,body){return page.evaluate(async body=>{const session=await window.ACS_AUTH.freshSession();return window.ACS_AUTH.acsFetchJSON('/v1/projects/'+window.ACS.projectId+'/workspace',body,session.access_token);},body);}
const stats=async backend=>(await fetch(backend+'/test-stats')).json();
async function shot(page,name){if(!SHOTS)return;fs.mkdirSync(SHOTS,{recursive:true});await page.screenshot({path:path.join(SHOTS,name+'.png')});}

async function signIn(page,press){
 await page.goto(ORIGIN+'/?signin=1');
 await press('#acsAuthEmailToggle');await page.locator('#lgEmail').fill('fixture@example.test');await page.locator('#lgPassword').fill('fixture-password');await press('#lgGo');
 await statusHas(page,'مشروعك جاهز');
}
async function newProject(page,press,name){
 await press('#cwNewProject');
 await page.locator('#cwProjectName').fill(name);
 await Promise.all([page.waitForEvent('framenavigated',frame=>frame===page.mainFrame()),press('#cwNewProjectForm button[type=submit]')]);
 await statusHas(page,'مشروعك جاهز');
 assert.equal(await page.locator('#cwProject option:checked').textContent(),name);
}
// An approved ACS model: the quick generation of the fixture provider, reviewed and approved.
async function approvedQuickVersion(page,press,name){
 await newProject(page,press,name);
 await page.locator('#cwBrief').waitFor({state:'visible'});
 await page.locator('#cwType').selectOption('residential');
 await page.locator('#cwBrief').fill('🏡 مشروع سكني تجريبي؛ عرض الموقع ٢٠ متر؛ عمق الموقع ٢٠ متر؛ عدد الأدوار ١');
 await press('#cwReadBrief');
 for(const metric of ['site_width_m','site_depth_m','level_count'])await press('[data-brief-metric="'+metric+'"]');
 // Two flats in all: the fixture provider's synthetic two-apartment plan, with walls, doors and lights.
 await page.locator('#cwUnits').fill('2');await page.locator('#cwUnitsScope').selectOption('total');
 await page.locator('#cwConfirmed').check();await press('#cwBriefForm button[type=submit]');
 await page.locator('[data-option="A"]').waitFor({state:'visible'});
 await press('[data-option="A"]');
 await page.locator('#cwPaidConfirm').waitFor({state:'visible'});await press('#cwConfirmGenerate');
 await page.locator('#cwReviewContent').waitFor({state:'visible',timeout:60000});
 await page.waitForFunction(()=>document.querySelector('#cwJobProgress').hidden&&document.querySelector('#designWorkspace').getAttribute('aria-busy')==='false');
}
// An approved ACS Designer design: the pilot's villa, imported as an ordinary version.
async function designedVersion(page,press,backend,name){
 await newProject(page,press,name);
 await page.locator('#cwDesigner').waitFor({state:'visible'});
 await page.locator('#cwBrief').fill(VILLA_BRIEF);
 await press('#cwDesignFull');await page.locator('#cwPaidConfirm').waitFor({state:'visible'});await press('#cwConfirmGenerate');
 await page.waitForFunction(()=>document.querySelector('#cwJobProgress')?.dataset.phase==='LAYOUT',null,{timeout:30000});
 const answer=await fetch(backend+'/test-designer',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({op:'finish'})});
 assert.ok(answer.ok,'the designer stand-in finished the run');
 await statusHas(page,'اكتمل التصميم الكامل وحُفظ كنسخة جديدة',60000);
 await page.locator('#cwReviewContent').waitFor({state:'visible'});
 await page.waitForFunction(()=>document.querySelector('#designWorkspace').getAttribute('aria-busy')==='false');
}
async function approve(page,press){
 await page.locator('#cwApproveConfirm').check();await press('#cwApprove');
 await page.locator('#cwShow3D').waitFor({state:'visible'});
 await page.waitForFunction(()=>document.querySelector('#designWorkspace').getAttribute('aria-busy')==='false');
}

// The picture on screen, sampled on a grid after one forced frame of the studio's own renderer.
async function picture(page){
 return page.evaluate(async()=>{
  const w=await import('/app/ui/workspace-ui-wiring.js'),s=await import('/app/render/scene.js');
  const sample=()=>{s.renderer.render(s.scene,w.camera);const gl=s.renderer.getContext(),W=gl.drawingBufferWidth,H=gl.drawingBufferHeight,px=new Uint8Array(4),out=[];
   for(let y=1;y<24;y++)for(let x=1;x<24;x++){gl.readPixels(Math.floor(W*x/24),Math.floor(H*y/24),1,1,gl.RGBA,gl.UNSIGNED_BYTE,px);out.push(px[0]|px[1]<<8|px[2]<<16);}
   return out;};
  // A camera move still easing gives two different frames: wait until two agree.
  let last=sample();
  for(let i=0;i<40;i++){await new Promise(r=>setTimeout(r,120));const now=sample();if(now.every((v,k)=>v===last[k]))return now;last=now;}
  return last;
 });
}
// A screen point on a wall of a room of the live scene, not under any bar.
async function wallPoint(page){
 return page.evaluate(async()=>{
  const {model,camera}=await import('/app/ui/workspace-ui-wiring.js'),{Raycaster,Vector2}=await import('three');
  const ray=new Raycaster(),canvas=document.querySelector('#app canvas');
  for(let gy=8;gy<=16;gy++)for(let gx=4;gx<=20;gx++){
   const x=Math.round(innerWidth*gx/24),y=Math.round(innerHeight*gy/24);
   if(document.elementFromPoint(x,y)!==canvas)continue;
   ray.setFromCamera(new Vector2(x/innerWidth*2-1,-y/innerHeight*2+1),camera);
   const tag=ray.intersectObject(model,true).find(hit=>hit.object.visible)?.object.userData.tag||'';
   if(/^WALL\|F\d+\|/.test(tag))return {x,y,tag};
  }
  return null;
 });
}
const differing=(a,b)=>a.reduce((n,v,i)=>n+(v!==b[i]?1:0),0);
// Reachable: the control's own centre is the control, not a bar or sheet lying over it.
async function reachable(page,selector){
 return page.evaluate(selector=>{
  const node=document.querySelector(selector);if(!node)return 'missing';
  node.scrollIntoView({block:'center',inline:'nearest'});
  const r=node.getBoundingClientRect();if(!r.width||!r.height)return 'not shown';
  const x=r.left+r.width/2,y=r.top+r.height/2;
  if(x<0||y<0||x>innerWidth||y>innerHeight)return 'outside the screen';
  const at=document.elementFromPoint(x,y);
  return at===node||node.contains(at)||at?.closest('label')?.contains(node)||at?.closest('label')?.htmlFor===node.id?'ok':'under '+(at?.id?'#'+at.id:at?.className||at?.tagName);
 },selector);
}
// What the layers list says, and what is really in the scene.
async function layers(page){
 return page.evaluate(async()=>{
  const w=await import('/app/ui/workspace-ui-wiring.js'),scene={};
  w.model.traverse(o=>{if(o.isMesh&&o.userData?.layer)scene[o.userData.layer]=(scene[o.userData.layer]||0)+1;});
  return {rows:[...document.querySelectorAll('#layers .lay')].map(row=>({name:row.querySelector('.nm').textContent,count:row.querySelector('.ct').textContent,shown:row.querySelector('input[type=checkbox]').checked})),scene};
 });
}

// The tools page on the member's own approved version. `kind` is 'quick' or 'designer'.
async function modelTools(page,press,{kind,phone,name,backend,workspaceActions,engineRequests,tag}){
 // The sheet slides in over a quarter of a second. On a slow runner its first frames come
 // late (CI 2026-12-04: the tabs at its top were on the screen, the floor chips below them
 // not yet), so the sheet is waited for where it rests, not only for a fixed time.
 const panel=async open=>{if(!phone)return;if(await page.evaluate(()=>document.getElementById('left').classList.contains('open'))!==open){await press(open?'#panelToggle':'#projectPanelClose');await delay(450);
  await page.waitForFunction(open=>{const left=document.getElementById('left'),style=getComputedStyle(left);
   return left.classList.contains('open')===open&&(open?['none','matrix(1, 0, 0, 1, 0, 0)'].includes(style.transform):style.visibility==='hidden');},open,{timeout:20000});}};
 const before=await workspace(page,{action:'state'});
 const revisionId=before.head,version=before.history.find(v=>v.revision_id===revisionId).version;
 assert.equal(before.history.find(v=>v.revision_id===revisionId).state,'APPROVED');
 const approvedModel=JSON.parse(Buffer.from((await workspace(page,{action:'artifact',format:'model',revision_id:revisionId})).data_base64,'base64').toString('utf8'));
 const paidBefore=await stats(backend),storageBefore=await page.evaluate(()=>JSON.stringify(Object.keys(localStorage).sort()));
 // 1. Step ٤ has one way into the 3D (owner 2026-12-10, IMG_7900: «عرض المجسّم» and «أدوات المجسّم»
 //    side by side were two choices for one thing). «عرض المجسّم» alone opens the model with its
 //    tools, and the full tools page is the last of them, right under the model, where the page
 //    does not scroll sideways.
 await press('[data-step="4"]');
 await page.locator('#cwShow3D').waitFor({state:'visible'});
 assert.equal(await page.locator('#cwStudioTools').isVisible(),false,'no second choice beside «عرض المجسّم»');
 await shot(page,tag+'-0-one-entry');
 await press('#cwShow3D');
 await page.locator('#cwViewer canvas').first().waitFor({state:'visible',timeout:90000});
 const button=page.locator('#cwStudioTools');
 await button.waitFor({state:'visible'});
 assert.equal(await page.locator('#cwShow3D').isVisible(),false,'the model is on screen');
 assert.equal(await page.evaluate(()=>document.getElementById('cwViewer').nextElementSibling?.id),'cwModelTools','the tools page is reached from under the model');
 assert.equal(await button.textContent(),'كل أدوات المجسّم');
 assert.equal(await button.isEnabled(),true,'an approved version opens its tools');
 assert.match(await page.locator('#cwModelTools p').textContent(),/^الطبقات، مقطع المبنى، الشمس والظل.*للعرض فقط: لا تتغيّر نسختك، ولا يُستدعى الذكاء الاصطناعي/);
 assert.equal(await reachable(page,'#cwStudioTools'),'ok');
 assert.equal(await page.evaluate(()=>document.querySelector('#designWorkspace').scrollWidth<=innerWidth),true,'step ٤ fits the screen');
 await shot(page,tag+'-1-step4');
 workspaceActions.length=0;
 await Promise.all([page.waitForURL(url=>url.searchParams.get('studio')==='1',{timeout:60000}),press('#cwStudioTools')]);
 assert.equal(workspaceActions.filter(action=>action==='artifact').length,1,'one read of the approved model');
 assert.deepEqual(workspaceActions.filter(action=>!['artifact','state'].includes(action)),[],'and nothing but reads: '+workspaceActions);
 await page.waitForFunction(()=>window.ACS?.guestWorkspace&&document.getElementById('acsGuestBanner')?.dataset.recovery==='complete',null,{timeout:90000});
 const asked=engineRequests.length;
 // 2. The visitor's studio under the member's own project: its name, its version, the way back;
 //    no sign-in, no new project, no description tab, no local save.
 const identity=await page.evaluate(()=>({
  member:document.body.classList.contains('acs-member-studio'),
  name:document.getElementById('acsGuestStatus').textContent,version:document.getElementById('guestSaveStatus').textContent,
  back:document.getElementById('memberBack')?.textContent,
  tabs:[...document.querySelectorAll('#left .tabs button')].filter(b=>b.offsetParent!==null||getComputedStyle(b).display!=='none').map(b=>b.textContent),
  shown:Object.fromEntries(['guestStart','guestSigninTop','guestSignin','guestProjects','guestRevise','guestReviseExisting','acsTabMake','acsPanelMake','genLLM','descText','acsSaveState','acsSaveNow','acsLocalNote','acsClearLocal']
   .map(id=>[id,(n=>!!n&&getComputedStyle(n).display!=='none'&&!n.closest('[hidden]')&&!!n.getClientRects().length)(document.getElementById(id))])),
  bar:document.getElementById('acsGuestBanner').innerText,
 }));
 assert.equal(identity.member,true);
 assert.equal(identity.name,name,'the project\'s own name');
 assert.equal(identity.version,'النسخة '+version+' المعتمدة · للعرض فقط');
 assert.equal(identity.back,'العودة إلى مشروعي');
 assert.deepEqual(identity.tabs,['النموذج','العرض'],'the model and display tabs, no description tab');
 assert.deepEqual(Object.entries(identity.shown).filter(([,on])=>on).map(([id])=>id),[],'no visitor-only or local-save control is shown');
 assert.ok(!/دخول|مشروع جديد|محفوظ محلي|غير محفوظ/.test(identity.bar),'the bar offers no sign-in, new project or local save: '+identity.bar);
 assert.equal(await reachable(page,'#memberBack'),'ok');
 await shot(page,tag+'-2-tools');
 // 3. «النموذج»: the layers with their counts, as in the scene itself.
 await panel(true);
 const listed=await layers(page);
 assert.ok(listed.rows.length>=4,'walls, floors, doors and the points: '+JSON.stringify(listed.rows));
 for(const row of listed.rows)assert.match(row.count,/^[1-9]\d*$/,row.name+' has a count');
 assert.deepEqual(listed.rows.map(r=>Number(r.count)).sort((a,b)=>a-b),Object.values(listed.scene).sort((a,b)=>a-b),'each count is the number of parts of its layer in the scene');
 const count=layer=>Number(listed.rows.find(r=>r.name===layer)?.count||0);
 assert.ok(listed.scene.WALL>0&&listed.scene.DOOR>0,'the model has walls and doors: '+JSON.stringify(listed.scene));
 assert.equal(count('جدران'),listed.scene.WALL);assert.equal(count('أبواب'),listed.scene.DOOR);assert.ok(count('أرضيات')>0);
 // The service points of the member's own model (lights here), one part each, and their colour key.
 const lights=approvedModel.levels.reduce((n,level)=>n+approvedModel.floors[level.template].rooms.reduce((m,room)=>m+(room.points||[]).filter(p=>p.type==='light').length,0),0);
 assert.ok(lights>0);assert.equal(count('إنارة'),lights,'every light point of the approved model');
 if(kind==='designer')assert.ok(count('نوافذ')>0&&count('جدران')>100,'the villa\'s own walls and windows: '+JSON.stringify(listed.rows));
 for(const selector of ['#projectPanelClose','#acsTabModel','#acsTabShow','#floors button','#clipOpen','#layers input[type=checkbox]','#texTarget','#doorfile','#bNoteMode','#bNotesExport','#bNotesApply'].filter(s=>phone||s!=='#projectPanelClose'))
  assert.equal(await reachable(page,selector==='#doorfile'?'label:has(#doorfile)':selector),'ok',selector+' is reachable at '+tag);
 const said=await page.locator('#memberStudioNote').textContent();
 assert.match(said,/لا يُحفظ في مشروعك ولا يغيّر نسختك/);
 // The plot's own features (the villa's pool and gates) are not drawn here, and the page says so.
 assert.equal(/عناصر الموقع خارج المبنى .+ لا تُرسم في هذه الأدوات/.test(said),(approvedModel.site?.features||[]).length>0,said);
 if(kind==='designer')assert.ok((approvedModel.site?.features||[]).length>0,'the villa has site features');
 assert.match(await page.locator('#memberFinishNote').textContent(),/لا تُحفظ في مشروعك/,'finishes say plainly that they are not saved to the project');
 await shot(page,tag+'-3-layers');
 await panel(false);
 const whole=await picture(page);
 // A layer switched off leaves the picture; switched on, it is back.
 await panel(true);
 await page.locator('#layers .lay').filter({hasText:'جدران'}).locator('input[type=checkbox]').uncheck();
 await panel(false);
 const noWalls=await picture(page);
 assert.ok(differing(whole,noWalls)>20,'hiding the walls changes the view ('+differing(whole,noWalls)+' of 529 points)');
 await panel(true);
 await page.locator('#layers .lay').filter({hasText:'جدران'}).locator('input[type=checkbox]').check();
 // 4. The section cut: opened from its own heading, it cuts the building and says where.
 await press('#clipOpen');
 await page.waitForFunction(()=>!document.getElementById('clipBox').classList.contains('acs-hidden'));
 for(const selector of ['#clip_x','#clip_y','#clip_z','#clipReset'])assert.equal(await reachable(page,selector),'ok',selector+' is reachable at '+tag);
 assert.deepEqual(await page.locator('#clipBox .clipRow span').allTextContents(),['بالعرض','بالارتفاع','بالعمق']);
 await page.locator('#clip_y').evaluate(node=>{node.value='35';node.dispatchEvent(new Event('input',{bubbles:true}));});
 assert.match(await page.locator('#clipVal_y').textContent(),/^-?\d+(\.\d)? م$/,'the cut states its height in metres');
 await panel(false);
 const cut=await picture(page);
 assert.ok(differing(whole,cut)>20,'the section cut changes the view ('+differing(whole,cut)+' of 529 points)');
 await shot(page,tag+'-4-section');
 await panel(true);await press('#clipReset');await panel(false);
 assert.ok(differing(whole,await picture(page))<differing(whole,cut),'«إلغاء المقطع» brings the building back');
 // 5. «العرض»: the sun study moves the sun and says where it is.
 await panel(true);await press('#acsTabShow');
 for(const selector of ['#sunHour','#sunDay','#sunCity','#vrSnap','#vrSpeed','#bGlb','#bJson','#bShot','#texOn','#detailSel','#acsA11yOpen'])
  assert.equal(await reachable(page,selector),'ok',selector+' is reachable at '+tag);
 const noon=await page.locator('#sunOut').textContent();
 await page.locator('#sunHour').evaluate(node=>{node.value='17.5';node.dispatchEvent(new Event('input',{bubbles:true}));});
 const evening=await page.locator('#sunOut').textContent();
 assert.match(noon,/^12:00 · .+ · ارتفاع الشمس \d+°$/);assert.match(evening,/^17:30 · .+ · ارتفاع الشمس \d+°$/);
 assert.ok(Number(/(\d+)°/.exec(evening)[1])<Number(/(\d+)°/.exec(noon)[1]),'a lower sun at 17:30: '+noon+' / '+evening);
 await panel(false);
 assert.ok(differing(whole,await picture(page))>20,'the evening sun changes the light on the building');
 // The colour key of the service points is with the display tools, as on the visitor page.
 assert.deepEqual(await page.locator('#left .legend span').allTextContents(),['فيش','مفتاح','شبكة','إنارة','كاميرا','تكييف','سلامة','شاشة']);
 // VR where the browser has no headset: said plainly in Arabic, the product by its name.
 await panel(true);
 const vr=await page.locator('#vrState').textContent();
 assert.ok(/ميتا كويست/.test(vr)&&!/[A-Za-z]/.test(vr),'the VR line, the headset named in Arabic letters (launch test L3-17): '+vr);
 // 6. Exports: three files, named in ASCII with the version, with real contents.
 const files={};
 for(const [id,key] of [['bGlb','glb'],['bJson','json'],['bShot','png']]){
  await page.locator('#'+id).scrollIntoViewIfNeeded();
  const [download]=await Promise.all([page.waitForEvent('download',{timeout:90000}),press('#'+id)]);
  assert.equal(await download.failure(),null,key+' saved');
  files[key]={name:download.suggestedFilename(),bytes:fs.readFileSync(await download.path())};
 }
 assert.deepEqual(Object.values(files).map(f=>f.name),['ACS-V'+version+'-model.glb','ACS-V'+version+'-model-data.json','ACS-V'+version+'-view.png']);
 assert.equal(files.glb.bytes.subarray(0,4).toString('latin1'),'glTF','a binary glTF');assert.ok(files.glb.bytes.length>10000,'with the building in it: '+files.glb.bytes.length);
 const exported=JSON.stringify(JSON.parse(files.json.bytes.toString('utf8')));
 for(const level of approvedModel.levels)for(const room of approvedModel.floors[level.template].rooms)assert.ok(exported.includes(JSON.stringify(room.id)),'the project data holds the room '+room.id);
 assert.deepEqual([...files.png.bytes.subarray(0,8)],[137,80,78,71,13,10,26,10],'a PNG image');assert.ok(files.png.bytes.length>5000);
 await shot(page,tag+'-5-display');
 // 7. Quality and performance: the detail level rebuilds the same model.
 // (Between «خفيف» and «متوازن»: the heaviest level only slows a software renderer down.)
 await page.locator('#detailSel').selectOption(await page.locator('#detailSel').inputValue()==='1'?'0.5':'1');
 await page.waitForFunction(()=>document.getElementById('status').textContent.startsWith('مجسّم نسختك ✓'));
 assert.equal(JSON.stringify((await layers(page)).rows.map(r=>r.name)),JSON.stringify(listed.rows.map(r=>r.name)),'the same layers after the rebuild');
 // 8. The text alternative reads the rooms by their names, in Arabic.
 await delay(400);await panel(true);await press('#acsTabShow');
 await page.locator('#acsA11yOpen').scrollIntoViewIfNeeded();
 await press('#acsA11yOpen');
 await page.waitForFunction(()=>document.getElementById('acsA11yBody').querySelector('table'));
 const alternative=await page.evaluate(()=>({text:document.getElementById('acsA11yAlt').innerText,english:[...document.querySelectorAll('#acsA11yAlt [lang=en]')].filter(n=>n.getClientRects().length).length}));
 const first=approvedModel.floors[approvedModel.levels[0].template].rooms[0];
 assert.ok(alternative.text.includes(first.name),'the first room by its name «'+first.name+'»');
 if(kind==='designer')assert.ok(!/level_\d|majlis|kitchen|corridor/.test(alternative.text),'no room identifiers in the text alternative');
 assert.equal(alternative.english,0,'no English lines in the text alternative');
 assert.ok(!/WARNING|ERROR|Not specified|Space schedule|Project tree/.test(alternative.text));
 assert.equal(await reachable(page,'#acsA11yClose'),'ok');
 await press('#acsA11yClose');
 // 9. Plain Arabic in the panel: no English twin of any line, no local-save wording.
 const panelText=await page.evaluate(()=>document.getElementById('left').innerText);
 assert.deepEqual([...new Set(panelText.match(/[A-Za-z]{4,}(?: [A-Za-z]+)*/g)||[])],[],'no English in the tools panel (launch test L3-17: not «Meta Quest», «JSON» or «GLB» either)');
 assert.ok(!/محفوظ محلياً|IndexedDB|سجّل الدخول|تسجيل الدخول/.test(panelText),'no local-save or sign-in wording for a member');
 // 10. Nothing left the page, nothing was saved on the device, nothing paid started.
 assert.equal(engineRequests.length,asked,'the tools page calls no server: '+JSON.stringify(engineRequests.slice(asked)));
 assert.equal(await page.evaluate(()=>JSON.stringify(Object.keys(localStorage).sort())),storageBefore,'nothing new in this device\'s storage');
 assert.deepEqual(await page.evaluate(async()=>indexedDB.databases?(await indexedDB.databases()).map(d=>d.name).filter(n=>/guest|local_project/.test(n||'')):[]),[],'no local project record');
 assert.deepEqual(await stats(backend),paidBefore,'no provider call');
 return {before,revisionId,version,approvedModel,panel};
}
async function backInTheProject(page,{before,revisionId,version},message){
 await page.waitForURL(url=>url.pathname==='/'&&!url.searchParams.has('studio'),{timeout:60000});
 await statusHas(page,message,60000);
 // Owner 2026-12-10 (live shots oi4/od4): the return was said twice, in the status line and again
 // in the banner at the foot of the screen. Once is enough: the banner speaks only when the line
 // is out of view, and the owner sees it one way or the other.
 const said=await page.evaluate(()=>{const line=document.getElementById('cwStatus'),box=document.getElementById('cwToast'),r=line.getBoundingClientRect();
  return {line:r.height>0&&r.bottom>0&&r.top<innerHeight,banner:!!box&&!box.hidden};});
 assert.ok(!(said.line&&said.banner),'said once: the status line shows the return, so no banner repeats it');
 assert.ok(said.line||said.banner,'the return is said where the owner is looking');
 assert.equal(await page.locator('#cwRevision').inputValue(),revisionId,'the same version is on screen');
 assert.equal(await page.locator('#cwVersionBadge').textContent(),'النسخة '+version+' · معتمدة تخطيطيًا');   // audit SLC-10: approval is a planning approval
 const after=await workspace(page,{action:'state'});
 assert.equal(after.head,before.head);assert.deepEqual(after.history,before.history,'the version and its history are unchanged');
 assert.equal(after.review_packet.payload_sha256,before.review_packet.payload_sha256,'the same model, to the hash');
 assert.deepEqual(await page.evaluate(keys=>keys.map(key=>sessionStorage.getItem(key)),STUDIO_KEYS),[null,null,null],'what was handed to the tools page is forgotten');
}

async function quickCase(page,press,context){
 const {phone,width,backend,workspaceActions}=context,name='أدوات المجسّم '+width,tag='quick-'+width;
 await approvedQuickVersion(page,press,name);
 // A draft has no tools yet, as it has no 3D and no downloads.
 await press('[data-step="4"]');
 assert.equal(await page.locator('#cwStudioTools').isDisabled(),true,'a draft does not open the tools');
 await press('[data-step="3"]');
 await approve(page,press);
 const opened=await modelTools(page,press,{...context,kind:'quick',name,tag});
 const {panel}=opened;
 if(phone){
  // The short phone (390 × 664): the same controls, none under a bar.
  await page.setViewportSize(SHORT_PHONE);await delay(400);
  await panel(false);
  assert.equal(await reachable(page,'#memberBack'),'ok');
  for(const selector of ['#panelToggle','#mobileToolsToggle','#guestPlan','#guestViewToggle'])assert.equal(await reachable(page,selector),'ok',selector+' at 390 × 664');
  await panel(true);await press('#acsTabModel');
  // The open sheet stops under the project bar: the way back stays in reach above it.
  const sheet=await page.evaluate(()=>({top:document.getElementById('left').getBoundingClientRect().top,bar:document.getElementById('acsGuestBanner').getBoundingClientRect().bottom}));
  assert.ok(sheet.top>=sheet.bar,'the sheet starts under the bar at 390 × 664: '+JSON.stringify(sheet));
  assert.equal(await reachable(page,'#memberBack'),'ok','«العودة إلى مشروعي» with the sheet open at 390 × 664');
  for(const selector of ['#projectPanelClose','#acsTabModel','#acsTabShow','#floors button','#layers input[type=checkbox]','#clip_x','#clip_y','#clipReset','#texTarget','#bNoteMode','#bNotesExport','#bNotesApply'])
   assert.equal(await reachable(page,selector),'ok',selector+' at 390 × 664');
  await press('#acsTabShow');
  for(const selector of ['#sunHour','#sunDay','#sunCity','#bGlb','#bJson','#bShot','#texOn','#detailSel','#acsA11yOpen'])assert.equal(await reachable(page,selector),'ok',selector+' at 390 × 664');
  await shot(page,tag+'-6-short-phone');
  // «أدوات العرض»: the views, measuring, section, comment and snapshot, each in reach.
  await panel(false);await press('#mobileToolsToggle');await delay(350);
  for(const selector of ['#camBar [data-view="orbit"]','#camBar [data-view="top"]','#camBar [data-view="walk"]','#camBar [data-tool="measure"]','#cbClip','#cbNote','#cbShot'])
   assert.equal(await reachable(page,selector),'ok',selector+' at 390 × 664');
  await shot(page,tag+'-6a-short-phone-view-tools');
  // The walk through the member's own building: its pad and its buttons above the dock, then out.
  await press('#camBar [data-view="walk"]');
  await page.waitForFunction(()=>{const exit=document.getElementById('wExit');return !!exit&&exit.getBoundingClientRect().width>0;});
  await delay(600);
  for(const selector of ['#joy','#wRun','#wExit'])assert.equal(await reachable(page,selector),'ok',selector+' in the walk at 390 × 664');
  assert.ok(!/[A-Za-z]{3,}/.test(await page.locator('#walkHint').innerText()),'the walk tip on a phone is Arabic');
  await shot(page,tag+'-6c-short-phone-walk');
  await press('#wExit');await delay(400);
  await page.evaluate(()=>window.ACS.setProjectPanelOpen(false));
  await page.setViewportSize(PHONE);await delay(400);
 }
 // Finishes with the member's own picture: on every wall at once, and taken off again.
 await panel(false);
 const plain=await picture(page);
 await panel(true);await press('#acsTabModel');
 await page.locator('#texTarget').selectOption('WALL');
 await page.locator('#doorfile').setInputFiles(path.join(ROOT,'tests/phase7/outputs/warehouse_buffer_depth.png'));
 await page.waitForFunction(()=>!document.getElementById('applyAll').disabled);
 await page.locator('#applyAll').scrollIntoViewIfNeeded();await press('#applyAll');
 assert.match(await page.locator('#status').textContent(),/^طُبّقت الصورة على [1-9]\d* عنصراً في طبقة «جدران»\.$/);
 await panel(false);
 const pictured=await picture(page);
 assert.ok(differing(plain,pictured)>20,'the picture shows on the walls ('+differing(plain,pictured)+' of 529 points)');
 await shot(page,tag+'-6b-own-picture');
 await panel(true);await page.locator('#clearDoor').scrollIntoViewIfNeeded();await press('#clearDoor');
 assert.equal(await page.locator('#status').textContent(),'أُلغيت الصور المطبّقة.');
 // Engineer notes: select a wall, colour it at once (kept on this page only), write a request.
 await panel(true);await press('#acsTabModel');
 await page.locator('#bNoteMode').scrollIntoViewIfNeeded();await press('#bNoteMode');
 await panel(false);
 const point=await wallPoint(page);assert.ok(point,'a wall of the model is on screen');
 if(phone)await page.touchscreen.tap(point.x,point.y);else await page.mouse.click(point.x,point.y);
 await page.waitForFunction(()=>document.getElementById('noteModal').classList.contains('on'));
 const target=await page.locator('#nmTarget').textContent();
 const rooms=opened.approvedModel.levels.flatMap(level=>opened.approvedModel.floors[level.template].rooms);
 const noted=/الغرفة: (.+)$/.exec(target)?.[1];
 assert.ok(rooms.some(room=>room.name===noted)&&(!rooms.some(room=>room.id===noted)||rooms.some(room=>room.id===noted&&room.name===noted)),'the room by its name, not its identifier: '+target);
 await press('#nmSwatches i:nth-child(2)');await press('.nm-color .cbtn[data-surface="wall"]');
 const coloured=await page.locator('#nmColorMsg').textContent();
 assert.ok(coloured.startsWith('طُبّق اللون على ')&&coloured.includes('في غرفة «'+noted+'»'),'the wall colour is applied at once, the room by its name: '+coloured);
 await page.locator('#nmText').fill('وسّع هذه الغرفة مترًا واحدًا نحو الشرق');await press('#nmSave');
 await page.waitForFunction(()=>!document.getElementById('noteModal').classList.contains('on'));
 await panel(true);
 assert.equal(await page.locator('#noteCount').textContent(),'1');
 assert.match(await page.locator('#notesList').textContent(),/وسّع هذه الغرفة مترًا واحدًا نحو الشرق/);
 const [notes]=await Promise.all([page.waitForEvent('download'),(async()=>{await page.locator('#bNotesExport').scrollIntoViewIfNeeded();await press('#bNotesExport');})()]);
 assert.equal(notes.suggestedFilename(),'ACS-V'+opened.version+'-notes.txt');
 assert.match(fs.readFileSync(await notes.path(),'utf8'),/وسّع هذه الغرفة مترًا واحدًا نحو الشرق/);
 // «تنفيذ التعديلات» asks the AI: here it only carries the notes to the member's written edit.
 assert.equal(await page.locator('#bNotesApply').textContent(),'انقلها إلى «تعديل بالكتابة» في مشروعي');
 assert.match(await page.locator('#notesApplyHint').textContent(),/لا يُرسل شيء من هذه الصفحة.+ترى تكلفة التعديل وتؤكّده قبل إرساله/);
 const paid=await stats(backend);
 workspaceActions.length=0;
 await page.locator('#bNotesApply').scrollIntoViewIfNeeded();await press('#bNotesApply');
 await backInTheProject(page,opened,'ملاحظاتك من أدوات المجسّم مكتوبة في «تعديل بالكتابة»');
 assert.equal(await page.locator('[data-step="3"]').getAttribute('aria-current'),'step','the written edit is in the review step');
 const request=await page.locator('#cwChat').inputValue();
 assert.match(request,/^نفّذ ملاحظات المهندس التالية على التصميم/);assert.ok(request.includes(' · '+noted+': وسّع هذه الغرفة مترًا واحدًا نحو الشرق')&&/\n1\. تعديل · /.test(request),'the note with its room by name: '+request);
 assert.ok(!workspaceActions.includes('chat_edit'),'nothing is sent until the member sends it: '+workspaceActions);
 // Sending is the member's own written edit: it stops at its cost confirmation, and cancelling sends nothing.
 await page.locator('#cwEditApprovalConfirm').check();
 await page.locator('#cwChatSubmit').scrollIntoViewIfNeeded();await press('#cwChatSubmit');
 await page.locator('#cwPaidConfirm').waitFor({state:'visible'});
 assert.equal(await page.locator('#cwPaidConfirmTitle').textContent(),'إرسال التعديل إلى الذكاء الاصطناعي؟');
 assert.match(await page.locator('#cwPaidConfirmText').textContent(),/التكلفة: حتى /,'the confirmation states the cost');
 await press('#cwCancelGenerate');
 await statusHas(page,'لم يُرسل التعديل');
 assert.ok(!workspaceActions.includes('chat_edit'),'cancelled: nothing sent');
 assert.equal(await page.locator('#cwChat').inputValue(),request,'the notes stay in the box');
 assert.deepEqual(await stats(backend),paid,'and nothing paid started');
 await shot(page,tag+'-7-notes-in-project');
 // Opened again from step ٤ (the model first, then its tools), the plain way back lands on step ٤ of the same version.
 await press('[data-step="4"]');
 await press('#cwShow3D');await page.locator('#cwStudioTools').waitFor({state:'visible',timeout:90000});
 await Promise.all([page.waitForURL(url=>url.searchParams.get('studio')==='1',{timeout:60000}),press('#cwStudioTools')]);
 await page.waitForFunction(()=>document.getElementById('acsGuestBanner')?.dataset.recovery==='complete',null,{timeout:90000});
 assert.equal(await page.locator('#noteCount').textContent(),'0','a fresh copy of the approved version: the earlier colour and note stayed on that page');
 // A reload keeps the tools on the same version (this tab holds what was handed over).
 await page.reload();
 await page.waitForFunction(()=>document.getElementById('acsGuestBanner')?.dataset.recovery==='complete',null,{timeout:90000});
 assert.equal(await page.locator('#guestSaveStatus').textContent(),'النسخة '+opened.version+' المعتمدة · للعرض فقط');
 await press('#memberBack');
 await backInTheProject(page,opened,'عدت إلى مشروعك. النسخة '+opened.version+' كما هي');
 assert.equal(await page.locator('[data-step="4"]').getAttribute('aria-current'),'step','back at step ٤');
 assert.equal(await page.locator('#cwStudioTools').isEnabled(),true);
 assert.equal(await page.locator('#cwStudioTools').isVisible(),false,'back on step ٤: one way into the 3D again');
 assert.equal(await page.locator('#cwShow3D').isVisible(),true);
 await shot(page,tag+'-8-back');
 // Without a hand-over the address is the ordinary entry: the project, never an empty tools page.
 await page.goto(ORIGIN+'/?studio=1');
 await statusHas(page,'مشروعك جاهز');
 assert.equal(new URL(page.url()).search,'');assert.equal(await page.locator('#acsGuestBanner').count(),0);
 console.log('PASS member model tools on an approved ACS model at '+width+'px: opened from step ٤, layers counted as in the scene, section and sun change the view, GLB/JSON/PNG exported, text alternative by room names, '
  +(phone?'every control reachable at 393 × 852 and 390 × 664, ':'')+'notes carried to «تعديل بالكتابة» unsent, back on the same unchanged version');
}
async function designerCase(page,press,context){
 const name='فيلا بأدوات المجسّم',tag='designer-'+context.width;
 await designedVersion(page,press,context.backend,name);
 await approve(page,press);
 const opened=await modelTools(page,press,{...context,kind:'designer',name,tag});
 // The villa's rooms carry the designer's Arabic names into the visitor's floor plan too.
 await opened.panel(false);
 await press('#guestPlan');
 await page.waitForFunction(()=>document.getElementById('guestPlanDialog')?.open);
 const plan=await page.locator('#guestPlanDialog').innerText();
 assert.ok(/مجلس/.test(plan)&&!/level_\d/.test(plan),'the floor plan names the rooms: '+plan.replace(/\s+/g,' ').slice(0,160));
 await shot(page,tag+'-6-plan');
 await page.evaluate(()=>document.getElementById('guestPlanDialog').close());
 await press('#memberBack');
 await backInTheProject(page,opened,'عدت إلى مشروعك. النسخة '+opened.version+' كما هي');
 assert.equal(await page.locator('[data-step="4"]').getAttribute('aria-current'),'step');
 console.log('PASS member model tools on an approved ACS Designer design at '+context.width+'px: the villa\'s own layers, section, sun, exports, Arabic room names, back on the same unchanged version');
}

(async()=>{
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'acs-model-tools-'));
 const servers=[],logs=[];
 const start=(port,designer)=>{
  const child=spawn(process.env.PYTHON||'python',['tests/remediation/connected_workspace_browser_server.py','--port',String(port),'--database',path.join(tmp,'plans-'+port+'.sqlite3'),...(designer?['--designer']:[])],
   {cwd:ROOT,stdio:['ignore','pipe','pipe'],env:{...process.env,ACS_RL_GEN_HOUR:'40',ACS_RL_GEN_DAY:'80'}});
  const log={port,text:''};logs.push(log);const append=b=>{log.text=(log.text+String(b)).slice(-8000);};
  child.stdout.on('data',append);child.stderr.on('data',append);servers.push(child);
  return 'http://127.0.0.1:'+port;
 };
 const quickBackend=start(PORT,false),designerBackend=start(PORT+1,true);
 let browser,activePage,activeCase;
 try{
  for(const backend of [quickBackend,designerBackend]){
   let ready=false;for(let i=0;i<80;i++){try{if((await fetch(backend+'/health')).ok){ready=true;break;}}catch(e){}await delay(250);}
   assert.ok(ready,'fixture backend did not start: '+JSON.stringify(logs));
  }
  // The studio needs WebGL: software rendering, as in the designer viewer tests.
  browser=await PW.launch({headless:true,args:['--no-sandbox','--enable-unsafe-swiftshader']});
  const cases=[{width:393,viewport:PHONE,phone:true,run:quickCase,backend:quickBackend},
   {width:1440,viewport:DESKTOP,phone:false,run:quickCase,backend:quickBackend},
   {width:393,viewport:PHONE,phone:true,run:designerCase,backend:designerBackend}];
  for(const item of cases){
   const context=await browser.newContext({viewport:item.viewport,acceptDownloads:true,...(item.phone?{isMobile:true,hasTouch:true}:{})}),page=await context.newPage();
   context.setDefaultTimeout(45000);
   activePage=page;activeCase={width:item.width,kind:item.run.name};
   const errors=[],workspaceActions=[],engineRequests=[],routeErrors=[];let closing=false;
   page.on('pageerror',e=>errors.push(e.message.slice(0,600)));
   const press=selector=>item.phone?page.locator(selector).first().tap():page.locator(selector).first().click();
   const handleRoute=async route=>{
    const request=route.request(),url=new URL(request.url());
    if(url.hostname==='acs-engine.onrender.com'){
     const body=request.method()==='POST'&&url.pathname.endsWith('/workspace')?request.postDataJSON():null;
     engineRequests.push(request.method()+' '+url.pathname+(body?.action?' '+body.action:''));
     if(body)workspaceActions.push(body.action);
     return route.fulfill({response:await route.fetch({url:item.backend+url.pathname+url.search})});
    }
    if(url.origin!==ORIGIN)return route.abort();
    const file=path.resolve(PUB,'.'+(url.pathname==='/'?'/index.html':url.pathname));
    if(!file.startsWith(PUB+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
    return route.fulfill({status:200,headers:{'content-type':MIME[path.extname(file)]||'application/octet-stream','content-security-policy':CSP,'x-content-type-options':'nosniff'},body:fs.readFileSync(file)});
   };
   await page.route('**/*',async route=>{
    try{return await handleRoute(route);}
    catch(error){if(closing||page.isClosed())return;routeErrors.push(String(error?.message||error).slice(0,300));try{await route.abort('failed');}catch(_){}}
   });
   await signIn(page,press);
   await item.run(page,press,{width:item.width,phone:item.phone,backend:item.backend,workspaceActions,engineRequests});
   assert.deepEqual(errors,[],'no page errors');
   assert.deepEqual(routeErrors.filter(e=>!/disposed|closed|aborted|navigat/i.test(e)),[],'request routing failed during the case');
   closing=true;await context.close();
  }
 }catch(error){
  const evidence={case:activeCase,backend_logs:logs};
  if(activePage&&!activePage.isClosed()){
   let timer;
   try{evidence.ui=await Promise.race([activePage.evaluate(()=>({url:location.href,status:document.querySelector('#cwStatus')?.textContent,studio_status:document.querySelector('#status')?.textContent,
     busy:document.querySelector('#designWorkspace')?.getAttribute('aria-busy'),active_step:document.querySelector('[data-step][aria-current]')?.dataset.step,revision:document.querySelector('#cwRevision')?.value,
     banner:document.querySelector('#acsGuestBanner')?.innerText,fallback:document.querySelector('#acsGuestFallbackStatus')?.textContent})),new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error('UI diagnostic timeout')),2000);})]);}
   catch(e){evidence.ui_error=e.message;}finally{clearTimeout(timer);}
  }
  const logDir=path.join(ROOT,'logs');fs.mkdirSync(logDir,{recursive:true});
  fs.writeFileSync(path.join(logDir,'member-model-tools-failure.json'),JSON.stringify(evidence,null,2));
  console.error('MEMBER MODEL TOOLS FAILURE DIAGNOSTICS '+JSON.stringify(evidence));
  if(activePage&&!activePage.isClosed())try{await activePage.screenshot({path:path.join(logDir,'member-model-tools-failure.png'),timeout:5000});}catch(e){console.error('Failure screenshot unavailable: '+e.message);}
  throw error;
 }finally{if(browser)await browser.close();for(const child of servers)child.kill('SIGTERM');fs.rmSync(tmp,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
