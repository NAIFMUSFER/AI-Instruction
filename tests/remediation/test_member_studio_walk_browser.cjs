'use strict';
// The walk in the member's studio (owner 2026-12-17, a phone shot of the visitor's walk:
// «فيها اهم شيء حركات التحكم هذي ؟»). One engine: while a member's version shows in the studio on
// the account's page (ui/member-studio.mjs), «مشي» walks it with the visitor's own controls.
// In the shipped UI, with the real workspace routes, store, review and approval
// (connected_workspace_browser_server.py, its provider and designer the offline stand-ins),
// for a quick plan's approved version and a designer's draft, at 393 × 852 (a phone-sized
// Chromium, device scale 2) and 1440 × 900:
//  - «مشي» starts the walk from the studio, outside the entrance door facing it;
//  - every control shows on the screen, clear of the bars and on top where it is drawn: the
//    round pad, ▲, ▼, 🏃, ✕ and the sliders «مجال الرؤية», «ارتفاع النظر», «السرعة»; the hint
//    is plain Arabic (a phone's names no key); on a phone the bottom bar «مشروعي والأدوات» and
//    «أدوات العرض» stays and each opens its sheet and closes back to the walk;
//  - the pad walks in through the door and on until a wall stops the walker, the eye a step
//    back from it and the near plane short of it (test_walk_r3_browser.cjs), the walker never in
//    a wall (test_walk_stairs_browser.cjs); a drag on the screen looks round the way it goes;
//  - a full push of the pad walks at a walking pace (test_walk_r3_browser.cjs), and 🏃 walks the
//    same push at the run's pace, 2.2 times as fast; pressed again, the walking pace;
//  - ▲ and ▼ rise and lower as held (test_guest_walk.cjs) and, let go, the walker stands on a
//    floor, never in a wall; ▲ takes the walker up to the floor above (the villa's stair room to
//    its first floor, the quick plan's roof) and ▼ back down to the entrance storey;
//  - each slider changes its value and what it sets: the view's angle, the eye's height, the pace;
//  - on a computer Esc leaves the walk; ✕ leaves it (no inline style left behind) and gives back
//    the studio, its tabs still working: «النموذج», «مشروعي» again, a section folds and unfolds,
//    and the version shown is listed.
// Every case: no page error, no console error, no horizontal scroll during the walk or after it,
// no request leaves the page's origin or the fixture backend, the workspace is asked reads only
// while walking, and nothing paid starts.
// ACS_MEMBER_WALK_OUTPUT: the folder for the screenshots (default: under the system's temp).
// ACS_MEMBER_WALK_CASES=quick-393,designer-1440 runs some of the cases (all by default).
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {spawn}=require('node:child_process');
const PW=require('../../tools/pw_chromium.js');
const {readText}=require('../lib/fixture_files.js');
const {publicResponse}=require('../lib/public_site.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(readText(path.join(ROOT,'netlify.toml')))[1];
// Sign-in works only on the official site's origin (any other is a preview copy).
const ORIGIN=/OFFICIAL_ORIGIN\s*=\s*"([^"]+)"/.exec(readText(path.join(PUB,'app','boot','api-base.js')))[1];
const PORT=Number(process.env.ACS_MEMBER_WALK_PORT||8963);
const OUTPUT=process.env.ACS_MEMBER_WALK_OUTPUT||path.join(os.tmpdir(),'acs-member-walk');
const PHONE={width:393,height:852},DESKTOP={width:1440,height:900};
const VILLA_BRIEF='فيلا سكنية من دورين وملحق علوي على أرض ٢٠×٣٠ م، مجلس رجال قرب المدخل، أربع غرف نوم ومصعد.';
// What the workspace may be asked while the model is opened and walked: reads only.
const READS=new Set(['state','draft_model','artifact','designer_files','designer_file','review_packet','jobs','job','projects','generated_versions','design_rows','list','compare','reference_status']);
const RUN=2.2;   // 🏃: the run's pace over the walk's (ui/workspace-ui-wiring.js)
const delay=ms=>new Promise(r=>setTimeout(r,ms));

const statusHas=(page,text,timeout=30000)=>page.waitForFunction(t=>document.querySelector('#cwStatus')?.textContent.includes(t),text,{timeout});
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
// An ACS model: the quick generation of the fixture provider (two flats), approved.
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
 await page.locator('#cwApproveConfirm').check();await press('#cwApprove');await page.locator('#cwShow3D').waitFor({state:'visible'});await idle(page);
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

// ------------------------------------------------------------------ the walk, read and driven
// The walk as the studio holds it (the visitor's walk suites read it the same way).
const walkRead=page=>page.evaluate(async()=>{
 const W=await import('/app/ui/workspace-ui-wiring.js'),p=W.camera.position,s=W.walkState;
 return {active:s.active,hud:document.getElementById('walkHUD').classList.contains('on'),x:p.x,y:p.y,z:p.z,feet:s.feet,eye:s.eye,yaw:s.yaw,pitch:s.pitch,
  speed:s.speed,run:s.run,landed:s.landed,fov:W.camera.fov,near:W.camera.near,aspect:W.camera.aspect,
  sliders:{fov:+document.getElementById('optFov').value,eye:+document.getElementById('optEye').value,speed:+document.getElementById('optSpd').value}};
});
const plan=(a,b)=>Math.hypot(b.x-a.x,b.z-a.z);
// Wait until the walker stands still (three looks 0.3 s apart within 1 cm, the eye on its
// height), at most 20 s, as test_walk_r3_browser.cjs does.
async function still(page,from=Date.now(),settleMs=600){
 let a=await walkRead(page),n=0;
 while(Date.now()-from<20000){await delay(300);const b=await walkRead(page);if(Date.now()-from>settleMs&&plan(a,b)<.01&&Math.abs(b.y-a.y)<.01){if(++n>=3)return b;}else n=0;a=b;}
 return a;
}
const setSpeed=(page,v)=>page.evaluate(v=>{const s=document.getElementById('optSpd');s.value=String(v);s.dispatchEvent(new Event('input',{bubbles:true}));},v);
// Busy the page's main thread for ms from now (a slow first frame on a software GPU).
const busy=(page,ms)=>page.evaluate(ms=>{setTimeout(()=>{const end=performance.now()+ms;while(performance.now()<end){}},0);},ms);
// A finger on a phone, the mouse on a computer: down, move and up, as the input reaches the page.
function pointer(cdp,ctx){
 if(ctx.phone)return {
  down:(x,y)=>cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x,y,id:1}]}),
  move:(x,y)=>cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x,y,id:1}]}),
  up:()=>cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]})};
 let at=[0,0];
 return {
  down:(x,y)=>{at=[x,y];return cdp.send('Input.dispatchMouseEvent',{type:'mousePressed',x,y,button:'left',buttons:1,clickCount:1});},
  move:(x,y)=>{at=[x,y];return cdp.send('Input.dispatchMouseEvent',{type:'mouseMoved',x,y,button:'left',buttons:1});},
  up:()=>cdp.send('Input.dispatchMouseEvent',{type:'mouseReleased',x:at[0],y:at[1],button:'left',buttons:0,clickCount:1})};
}
const centre=async(page,selector)=>{const b=await page.locator(selector).boundingBox();return [b.x+b.width/2,b.y+b.height/2];};
// The round pad pushed up dy px and held until the walker stands still, at most 20 s
// (test_guest_walk.cjs): every look on the way, for the walls.
async function padHold(page,ctx,dy){
 const [cx,cy]=await centre(page,'#joy'),input=pointer(ctx.cdp,ctx),samples=[];
 await input.down(cx,cy);for(let i=1;i<=6;i++){await input.move(cx,cy-dy*i/6);await delay(20);}
 const t0=Date.now();let at=await walkRead(page),n=0;samples.push(at);
 try{
  while(Date.now()-t0<20000){
   await delay(300);const next=await walkRead(page),moved=plan(at,next);samples.push(next);at=next;
   if(Date.now()-t0>1200&&moved<.01){if(++n>=3)break;}else n=0;
  }
 }finally{await input.up();}
 samples.push(await still(page));
 return samples;
}
// The pace of a push of the pad held ms from the walk's start, as test_walk_r3_browser.cjs
// measures a phone's: the page busy, so it gets the push at once afterwards and walks the time
// the pad was held, in the 1/30 s steps its frames take, whatever the GPU.
async function padPace(page,ctx,dy,ms){
 await page.evaluate(async()=>(await import('/app/ui/workspace-ui-wiring.js')).setMode('walk'));await delay(400);
 const start=await still(page),[cx,cy]=await centre(page,'#joy'),input=pointer(ctx.cdp,ctx);
 await page.evaluate(()=>{window.__press=[];});
 await busy(page,ms+700);await delay(100);
 const sent=[input.down(cx,cy),input.move(cx,cy-dy)];
 await delay(ms);
 sent.push(input.up());
 await Promise.all(sent);
 const end=await still(page),press=await page.evaluate(()=>window.__press),down=press.find(p=>/start|down/.test(p[0])),up=press.find(p=>/end|up/.test(p[0]));
 const walked=plan(start,end),held=down&&up?(up[1]-down[1])/1000:NaN;
 return {walked,held,pace:walked/held,together:Boolean(down&&up&&down[2]>up[1])};
}
// ▲ or ▼ held until done(state), at most 20 s, then let go. A software GPU's slow frames can
// carry the walker on past done before the release arrives: only the way it went is judged.
async function buttonHold(page,ctx,id,done){
 const [x,y]=await centre(page,'#'+id),input=pointer(ctx.cdp,ctx);
 await input.down(x,y);
 const t0=Date.now();let at=await walkRead(page);
 try{while(Date.now()-t0<20000&&!done(at)){await delay(80);at=await walkRead(page);}}
 finally{await input.up();}
 return at;
}
// ▲ or ▼ pressed for ms while the page is busy: the page gets the press and its release at once
// afterwards and moves the walker the time it was held, whatever the GPU (the quick press of
// test_walk_r3_browser.cjs); then it lands on a floor within reach.
async function buttonPress(page,ctx,id,ms){
 const [x,y]=await centre(page,'#'+id),input=pointer(ctx.cdp,ctx);
 await page.evaluate(()=>{window.__press=[];});
 await busy(page,ms+700);await delay(100);
 const sent=[input.down(x,y)];await delay(ms);sent.push(input.up());await Promise.all(sent);
 const state=await still(page),press=await page.evaluate(()=>window.__press),down=press.find(p=>/start|down/.test(p[0])),up=press.find(p=>/end|up/.test(p[0]));
 return {state,held:down&&up?(up[1]-down[1])/1000:NaN,together:Boolean(down&&up&&down[2]>up[1])};
}
// A drag across the view (not on a control): the look the walker turns.
async function drag(page,ctx,dx){
 const vp=page.viewportSize(),y=Math.round(vp.height*.45);
 const x=await page.evaluate(([w,y])=>{const canvas=document.querySelector('#app canvas');
  for(const r of [.5,.45,.55,.4,.6,.35]){const x=Math.round(w*r);if(document.elementFromPoint(x,y)===canvas&&document.elementFromPoint(x+120,y)===canvas)return x;}return null;},[vp.width,y]);
 assert.ok(x!==null,'a free point of the view to drag');
 const input=pointer(ctx.cdp,ctx);
 await input.down(x,y);for(let i=1;i<=8;i++){await input.move(x+dx*i/8,y);await delay(20);}await input.up();
 await delay(300);
}
// The model's walls (layer WALL, shown) and its floor tops at a point, by storey.
const walls=page=>page.evaluate(async()=>{const W=await import('/app/ui/workspace-ui-wiring.js'),THREE=await import('three'),out=[];W.model.updateMatrixWorld(true);
 const shown=o=>{for(let p=o;p;p=p.parent)if(p.visible===false)return false;return true;};
 W.model.traverse(o=>{if(o.isMesh&&o.userData?.layer==='WALL'&&shown(o)){const b=new THREE.Box3().setFromObject(o);if(!b.isEmpty())out.push({name:o.name,min:b.min.toArray(),max:b.max.toArray()});}});return out;});
const floorsAt=(page,x,z)=>page.evaluate(async([x,z])=>{const W=await import('/app/ui/workspace-ui-wiring.js'),THREE=await import('three'),out={};W.model.updateMatrixWorld(true);
 W.model.traverse(o=>{if(!o.isMesh||o.userData?.layer!=='FLOOR')return;const b=new THREE.Box3().setFromObject(o);
  if(x>=b.min.x&&x<=b.max.x&&z>=b.min.z&&z<=b.max.z){const f=o.userData.floor;out[f]=Math.max(out[f]??-Infinity,b.max.y);}});return out;},[x,z]);
// What the walker faces at eye height: the first shown surface ahead, in plan (test_walk_r3_browser.cjs).
const ahead=page=>page.evaluate(async()=>{const W=await import('/app/ui/workspace-ui-wiring.js'),THREE=await import('three'),c=W.camera;
 const dir=new THREE.Vector3(-Math.sin(W.walkState.yaw),0,-Math.cos(W.walkState.yaw)),ray=new THREE.Raycaster(c.position.clone(),dir,0,50);
 const hit=ray.intersectObject(W.model,true).find(h=>{for(let o=h.object;o;o=o.parent)if(!o.visible)return false;return true;});
 return hit?{distance:hit.distance,name:hit.object.name||null,layer:hit.object.userData?.layer||null}:null;});
// The farthest corner of the near plane from the eye.
const reach=(near,fov,aspect)=>{const t=Math.tan(fov*Math.PI/360);return near*Math.sqrt(1+t*t+(t*aspect)**2);};
// No look stands in a wall across the walker's body (feet+0.3 to feet+1.75), as in test_walk_stairs_browser.cjs.
function noWallCrossed(samples,boxes,what){
 for(const s of samples){const x=s.x,z=s.z,f=s.feet;
  const inside=boxes.find(b=>b.max[1]>f+.3&&b.min[1]<f+1.75&&x>b.min[0]-.2&&x<b.max[0]+.2&&z>b.min[2]-.2&&z<b.max[2]+.2);
  assert.ok(!inside,what+': the walker stood in '+inside?.name+' at '+[x,f,z].map(v=>v.toFixed(2)));}
}
const overlap=(a,b)=>a&&b&&a.x<b.x+b.width&&b.x<a.x+a.width&&a.y<b.y+b.height&&b.y<a.y+a.height;
const box=(page,selector)=>page.locator(selector).first().evaluate(n=>{const r=n.getBoundingClientRect(),s=getComputedStyle(n);
 return r.width>0&&r.height>0&&s.display!=='none'&&s.visibility!=='hidden'?{x:r.x,y:r.y,width:r.width,height:r.height}:null;});
const noSideScroll=async(page,where)=>assert.deepEqual(await page.evaluate(()=>({page:document.documentElement.scrollWidth>innerWidth,body:document.body.scrollWidth>innerWidth})),{page:false,body:false},'no horizontal scroll: '+where);

// On a phone each walk starts with its sliders folded under «إعدادات المشي»; a press opens them.
const unfold=async page=>{if(!await page.evaluate(()=>document.getElementById('walkSet').open))await page.locator('#walkSet summary').click();};
// Every control on the screen, clear of the bars and on top where it is drawn (test_guest_walk.cjs).
async function controls(page,ctx,where){
 const vp=page.viewportSize(),banner=await box(page,'#acsGuestBanner');
 const bars=[banner,await box(page,'#panelToggle'),await box(page,'#mobileToolsToggle'),ctx.phone?null:await box(page,'#left'),ctx.phone?null:await box(page,'#camBar')].filter(Boolean);
 await unfold(page);
 for(const id of ['wExit','wRun','wUp','wDown','joy','optFov','optEye','optSpd']){
  const r=await box(page,'#'+id);
  assert.ok(r,where+': #'+id+' is shown');
  assert.ok(r.x>=0&&r.y>=0&&r.x+r.width<=vp.width&&r.y+r.height<=vp.height,where+': #'+id+' is on the screen '+JSON.stringify(r));
  for(const bar of bars)assert.ok(!overlap(r,bar),where+': #'+id+' is clear of the bars '+JSON.stringify({control:r,bar}));
  const top=await page.evaluate(([x,y])=>document.elementFromPoint(x,y)?.closest('#walkHUD')!==null,[r.x+r.width/2,r.y+r.height/2]);
  assert.ok(top,where+': #'+id+' is on top where it is drawn');
 }
 const labels=await page.evaluate(()=>['optFov','optEye','optSpd'].map(id=>document.querySelector('label[for="'+id+'"]').firstChild.textContent.trim()));
 assert.deepEqual(labels,['مجال الرؤية','ارتفاع النظر','السرعة'],where+': the sliders\' names');
 const text=await page.locator('#walkOpts').innerText();
 assert.doesNotMatch(text,/Speed|Field of view|Eye height|الجويستيك/,where+': the hint and sliders are plain Arabic: '+text);
 const hint=await page.locator('#walkHint').innerText();
 if(ctx.phone)assert.doesNotMatch(hint,/[A-Za-z]/,where+': a phone hint names no key: '+hint);
 else assert.match(hint,/WASD/,where+': a computer hint names the keys');
}

// ------------------------------------------------------------------ one walk, start to ✕
async function walkCase(page,press,ctx){
 const width=ctx.width,phone=ctx.phone;
 const name=(ctx.source==='designer'?'مسودة تجوّل ':'مشروع تجوّل ')+width;
 let version;
 if(ctx.source==='designer'){
  await designedVersion(page,press,ctx.backend,name);
  const data=await workspace(page,{action:'state'});version=data.history.find(v=>v.revision_id===data.head).version;
 }else{
  await quickVersion(page,press,name);
  const data=await workspace(page,{action:'state'});version=data.history.find(v=>v.revision_id===data.head).version;
  await press('#cwShow3D');
 }
 await waitOpen(page);
 let state=await studio(page);
 assert.equal(state.draft,ctx.source==='designer','the version in the studio: '+(ctx.source==='designer'?'the designer\'s draft':'the approved version'));
 const paid=await stats(ctx.backend);
 ctx.workspaceActions.length=0;
 ctx.cdp=await page.context().newCDPSession(page);
 await page.evaluate(()=>{window.__press=[];for(const type of ['touchstart','touchend','mousedown','mouseup'])addEventListener(type,e=>window.__press?.push([type,e.timeStamp,performance.now()]),true);});

 // «مشي» from the studio's view tools (on a phone, under «أدوات العرض»).
 if(phone){
  assert.equal((await page.locator('#mobileToolsToggle').innerText()).trim().replace(/\s+/g,' '),'◈ أدوات العرض');
  await press('#mobileToolsToggle');await page.locator('#camBar button[data-view="walk"]').waitFor({state:'visible'});
 }
 await press('#camBar button[data-view="walk"]');
 await page.waitForFunction(()=>document.getElementById('walkHUD').classList.contains('on'));
 let w=await still(page);
 assert.equal(w.active,true,'the walk starts in the member\'s studio');
 assert.equal((await studio(page)).open,true,'the studio stays open');
 assert.equal(await page.evaluate(()=>document.querySelector('#camBar button[data-view="walk"]').classList.contains('on')),true,'«مشي» is the view');
 if(phone)assert.equal(await page.evaluate(()=>document.getElementById('camBar').classList.contains('mobile-open')),false,'the view tools close for the walk');
 const door=await page.evaluate(()=>window.ACS.walkState().door);
 assert.ok(door,'the walk starts at the entrance door');
 const toDoor=Math.hypot(door.x-w.x,door.z-w.z),facing=[-Math.sin(w.yaw),-Math.cos(w.yaw)],cos=((door.x-w.x)*facing[0]+(door.z-w.z)*facing[1])/toDoor;
 assert.ok(toDoor<6&&cos>.9,'outside the entrance door, facing it '+JSON.stringify({toDoor,cos,door,at:[w.x,w.z]}));
 assert.ok(Math.abs(w.speed-1.6)<1e-9&&Math.abs(w.sliders.speed-1.6)<1e-9,'at a walking pace, 1.6 m/s («السرعة» at 1.6)');
 await controls(page,ctx,width+' '+ctx.source);
 await noSideScroll(page,'the walk\'s start');
 ctx.shots.push(await shot(page,'walk-'+ctx.source+'-'+width));

 // The bottom bar on a phone: «مشروعي والأدوات» («راجع واعتمد» for a draft) and «أدوات العرض» stay, each opens its sheet
 // and closes back to the walk.
 if(phone){
  assert.equal((await page.locator('#panelToggle .mobile-label').innerText()).trim(),ctx.source==='designer'?'راجع واعتمد':'مشروعي والأدوات');
  await press('#mobileToolsToggle');
  await page.waitForFunction(()=>document.getElementById('camBar').classList.contains('mobile-open'));
  assert.equal(await page.locator('#mobileToolsToggle').getAttribute('aria-expanded'),'true');
  assert.equal(await page.evaluate(()=>getComputedStyle(document.getElementById('walkHUD')).display),'none','the open «أدوات العرض» sheet sits above the walk\'s controls');
  await press('#mobileToolsToggle');
  await page.waitForFunction(()=>!document.getElementById('camBar').classList.contains('mobile-open'));
  await press('#panelToggle');
  await page.waitForFunction(()=>document.getElementById('left').classList.contains('open'));
  assert.equal(await page.locator('#panelToggle').getAttribute('aria-expanded'),'true');
  assert.equal(await page.evaluate(()=>document.getElementById('acsTabMember')?.getAttribute('aria-selected')),'true','the sheet opens on «مشروعي»');
  await press('#projectPanelClose');
  await page.waitForFunction(()=>!document.getElementById('left').classList.contains('open'));
  w=await walkRead(page);
  assert.equal(w.active&&w.hud,true,'back to the walk');
  await controls(page,ctx,width+' '+ctx.source+' after the bottom bar');
 }

 // A drag on the screen looks round the way it goes.
 const before=await walkRead(page);
 await drag(page,ctx,140);
 w=await walkRead(page);
 assert.ok(w.yaw<before.yaw-.05,'a drag to the right turns the view to the right '+JSON.stringify({from:before.yaw,to:w.yaw}));
 assert.ok(plan(before,w)<.01,'a look does not walk');
 await drag(page,ctx,-140);
 w=await walkRead(page);
 assert.ok(Math.abs(w.yaw-before.yaw)<.05,'and back '+JSON.stringify({from:before.yaw,to:w.yaw}));

 // The pad walks in through the door and on until a wall stops the walker.
 const boxes=await walls(page);
 assert.ok(boxes.length>4,'the model\'s walls: '+boxes.length);
 const start=await walkRead(page);
 const samples=await padHold(page,ctx,60);
 w=samples.at(-1);
 noWallCrossed(samples,boxes,width+' '+ctx.source);
 assert.ok(plan(start,w)>2,'the pad walks in through the entrance '+JSON.stringify({from:[start.x,start.z],to:[w.x,w.z]}));
 const wall=await ahead(page);
 // (or a stair's half landing, its edge at the height of the eye: the body stops under it, the eye
 // nearer to it than to a wall. The approved file draws one in a stair room, and so does a draft.)
 const under=/^OBJ\|[^|]+\|stair_/.test(wall?.name||'');
 assert.ok(wall&&wall.distance>=(under?.1:.55)&&wall.distance<.9,'a wall stops the walker, the eye a step (0.6 m) back from it '+JSON.stringify({wall,at:[w.x,w.feet,w.z]}));
 assert.ok(reach(w.near,w.fov,w.aspect)<wall.distance,'the near plane never reaches that wall '+JSON.stringify({near:w.near,reach:reach(w.near,w.fov,w.aspect)}));
 const inside=w;
 ctx.shots.push(await shot(page,'walk-'+ctx.source+'-'+width+'-at-wall'));

 // ▲ and ▼: up and down as held (test_guest_walk.cjs); let go, the walker stands on a floor
 // within reach. Where a stair leads to a storey above, ▲ takes the walker up to that storey's
 // floor and ▼ back down to the entrance storey.
 const tops=await floorsAt(page,inside.x,inside.z);
 const here=Object.entries(tops).find(([,y])=>Math.abs(y-inside.feet)<.05);
 assert.ok(here,'the walker stands on a floor '+JSON.stringify({tops,feet:inside.feet}));
 // Held: up, then down, as long as the button is held (at «السرعة»'s slowest, 0.5 m/s).
 await setSpeed(page,.5);
 const up=await buttonHold(page,ctx,'wUp',s=>s.y>inside.y+.4);
 assert.ok(up.y>inside.y+.3,'▲ held rises '+JSON.stringify([inside.y,up.y]));
 const down=await buttonHold(page,ctx,'wDown',s=>s.y<up.y-.3);
 assert.ok(down.y<up.y-.2,'▼ held lowers '+JSON.stringify([up.y,down.y]));
 assert.equal(await page.evaluate(()=>['wUp','wDown'].filter(id=>document.getElementById(id).classList.contains('active')).length),0,'letting go lets the button go');
 // Pressed for a set time (at 3 m/s): the walker goes that far, then stands on the floor there.
 await setSpeed(page,3);
 w=await still(page);
 const toFloor=async(id,floor,what)=>{
  const target=floor+.2,ms=Math.round(Math.abs(target-w.feet)/3*1000);
  const press=await buttonPress(page,ctx,id,ms);
  assert.ok(press.together,what+': the press went down and up while the page was busy '+JSON.stringify(press));
  const s=press.state;
  assert.ok(s.landed&&Math.abs(s.feet-floor)<.05,what+' '+JSON.stringify({feet:s.feet,floor,landed:s.landed,held:press.held}));
  assert.ok(Math.abs(s.y-s.feet-1.6)<.01,what+': the eye 1.6 m above the floor '+JSON.stringify({y:s.y,feet:s.feet}));
  return s;
 };
 w=await toFloor(w.feet<inside.feet?'wUp':'wDown',inside.feet,'let go, the walker stands on its floor');
 // Up a storey and back. The designer's villa: storeys joined by a stair room, the walker put
 // in it on the entrance storey, clear of its stair and under the landing the first floor has
 // there, ▲ to that landing and ▼ back (the stair itself is walked in test_walk_stairs_browser.cjs).
 // The draft is the server's own drawing of its building.json, with the stair of its stair room.
 // The quick plan: one storey, ▲ to its roof and ▼ back.
 const plan0=await page.evaluate(()=>{const m=window.ACS.exportModel(),own=(m.levels||[]).filter(l=>l.kind!=='roof'),first=own.slice().sort((a,b)=>a.index-b.index)[0];
  const stairs=(m.floors?.[first?.template]?.rooms||[]).filter(r=>/stair|درج|سلم/i.test(String(r.role||''))&&Array.isArray(r.rect));
  return {levels:own.length,stair:stairs[0]?{id:stairs[0].id,rect:stairs[0].rect}:null};});
 const put=place=>page.evaluate(async({x,z,feet,yaw})=>{const W=await import('/app/ui/workspace-ui-wiring.js');W.camera.position.set(x,feet+W.walkState.eye,z);
  W.walkState.feet=feet;W.walkState.landed=false;if(yaw!==undefined)W.walkState.yaw=yaw;window.ACS.requestGuestRender();},place);
 let at=inside;
 if(ctx.source==='designer'){
  assert.ok(plan0.levels>1&&plan0.stair,'the villa\'s storeys and its stair room '+JSON.stringify(plan0));
  // the first floor's nearest part over the room, and nothing but the floor under it
  const spot=await page.evaluate(async({rect:[rx,rz,rw,rd],feet})=>{const W=await import('/app/ui/workspace-ui-wiring.js'),T=await import('three'),ray=new T.Raycaster(),down=new T.Vector3(0,-1,0);
   const first=(x,z,from,far)=>{ray.set(new T.Vector3(x,from,z),down);ray.far=far;return ray.intersectObject(W.model,true).find(h=>h.object.visible);};
   const isFloor=h=>h?.object.userData?.layer==='FLOOR',clear=(x,z)=>[[0,0],[.3,.3],[-.3,.3],[.3,-.3],[-.3,-.3]].every(([a,b])=>{
    const low=first(x+a,z+b,feet+2,2.3),high=first(x+a,z+b,feet+5,2.8);return isFloor(low)&&Math.abs(low.point.y-feet)<.05&&isFloor(high)&&high.point.y>feet+2;});
   for(let x=rx+.5;x<=rx+rw-.5;x+=.1)for(let z=rz+.5;z<=rz+rd-.5;z+=.1)if(clear(x,z))return {x,z};return null;},{rect:plan0.stair.rect,feet:inside.feet});
  assert.ok(spot,'the stair room has a landing on both storeys '+JSON.stringify(plan0));
  await put({...spot,feet:inside.feet});
  at=await still(page);
  assert.ok(at.landed&&Math.abs(at.feet-inside.feet)<.05,'in the stair room, on the entrance storey '+JSON.stringify(at));
 }else assert.equal(plan0.levels,1,'the quick plan is of one storey');
 const over=await floorsAt(page,at.x,at.z),above=Object.entries(over).filter(([,y])=>y>at.feet+2).sort((a,b)=>a[1]-b[1])[0];
 assert.ok(above,'a floor above the walker '+JSON.stringify(over));
 w=await toFloor('wUp',above[1],'▲ takes the walker up to the floor above ('+above[0]+')');
 noWallCrossed([w],boxes,'up on '+above[0]);
 ctx.shots.push(await shot(page,'walk-'+ctx.source+'-'+width+'-up'));
 w=await toFloor('wDown',at.feet,'▼ takes the walker back down to the entrance storey');
 noWallCrossed([w],boxes,'back down');
 await setSpeed(page,1.6);
 // From the stair room, back where the way in ended, facing out of the entrance: a free way to walk and run.
 if(ctx.source==='designer')await put({x:inside.x,z:inside.z,feet:inside.feet,yaw:inside.yaw+Math.PI});

 // The pace: a full push walks at a walking pace; with 🏃 the same push at the run's.
 const walking=await padPace(page,ctx,60,1000);
 assert.ok(walking.together,'the push went down and up while the page was busy');
 assert.ok(walking.pace>.9&&walking.pace<2.2,'a full push walks at about 1.6 m/s '+JSON.stringify(walking));
 assert.equal(await page.locator('#wRun').getAttribute('class'),'wbtn');
 await press('#wRun');
 w=await walkRead(page);
 assert.equal(w.run,RUN,'🏃 runs');
 assert.equal(await page.evaluate(()=>document.getElementById('wRun').classList.contains('active')),true,'🏃 shows pressed');
 const running=await padPace(page,ctx,60,1000);
 assert.ok(running.together,'the run\'s push went down and up while the page was busy');
 assert.ok(running.pace>.9*RUN&&running.pace<2.2*RUN,'with 🏃 the same push walks at the run\'s pace '+JSON.stringify({running,walking,ratio:running.pace/walking.pace}));
 assert.ok(running.pace/walking.pace>1.5,'🏃 walks faster '+JSON.stringify({ratio:running.pace/walking.pace}));
 await press('#wRun');
 w=await walkRead(page);
 assert.equal(w.run,1,'🏃 pressed again: the walking pace');
 assert.equal(await page.evaluate(()=>document.getElementById('wRun').classList.contains('active')),false);

 // Each slider changes its value and what it sets.
 await unfold(page);
 for(const [id,key,read] of [['optFov','fov',s=>s.fov],['optEye','eye',s=>s.eye*100],['optSpd','speed',s=>s.speed]]){
  const was=(await walkRead(page)).sliders[key];
  if(phone){
   const r=await box(page,'#'+id);
   await page.touchscreen.tap(r.x+r.width*.2,r.y+r.height/2);
  }else{
   await page.locator('#'+id).focus();
   for(let i=0;i<5;i++)await page.keyboard.press('ArrowUp');
  }
  await delay(300);
  w=await walkRead(page);
  assert.notEqual(w.sliders[key],was,'«'+{fov:'مجال الرؤية',eye:'ارتفاع النظر',speed:'السرعة'}[key]+'» changes its value');
  assert.ok(Math.abs(read(w)-w.sliders[key])<1e-6,'«'+{fov:'مجال الرؤية',eye:'ارتفاع النظر',speed:'السرعة'}[key]+'» sets the walk '+JSON.stringify({slider:w.sliders[key],walk:read(w)}));
  assert.equal(w.active,true,'still walking');
 }
 w=await still(page);
 assert.ok(Math.abs(w.y-(w.feet+w.eye))<.01,'the eye at its new height above the floor '+JSON.stringify({y:w.y,feet:w.feet,eye:w.eye}));
 if(!phone)await page.evaluate(()=>document.activeElement?.blur());
 await noSideScroll(page,'the walk');
 assert.deepEqual(ctx.workspaceActions.filter(a=>!READS.has(a)),[],'the walk asks the workspace reads only');
 assert.deepEqual(await stats(ctx.backend),paid,'nothing paid started');

 // On a computer Esc leaves the walk too (test_walk_r3_browser.cjs), and the studio stays.
 if(!phone){
  await page.keyboard.press('Escape');
  await page.waitForFunction(()=>!document.getElementById('walkHUD').classList.contains('on'));
  assert.equal((await walkRead(page)).active,false,'Esc leaves the walk');
  assert.equal((await studio(page)).open,true,'Esc leaves the studio open');
  await press('#camBar button[data-view="walk"]');
  await page.waitForFunction(()=>document.getElementById('walkHUD').classList.contains('on'));
 }
 // ✕ leaves the walk and gives back the studio, «مشروعي» still working.
 await press('#wExit');
 await page.waitForFunction(()=>!document.getElementById('walkHUD').classList.contains('on'));
 w=await walkRead(page);
 assert.equal(w.active,false,'✕ leaves the walk');
 assert.equal(await page.evaluate(()=>['walkOpts','joy','walkBtns'].filter(id=>document.getElementById(id).hasAttribute('style')).length),0,'leaving the walk leaves no inline style behind');
 state=await studio(page);
 assert.equal(state.open,true,'the studio stays open');assert.equal(state.version,version,'with the version');
 assert.equal(await page.evaluate(()=>document.body.classList.contains('acs-member-open')&&document.getElementById('designWorkspace').hidden),true,'the workspace stays behind the studio');
 if(phone){await press('#panelToggle');await page.waitForFunction(()=>getComputedStyle(document.getElementById('left')).visibility==='visible'&&document.getElementById('left').classList.contains('open'));await delay(400);}
 // Its tabs: «النموذج», then «مشروعي» again.
 const tabs=()=>page.evaluate(()=>({member:document.getElementById('acsTabMember').getAttribute('aria-selected'),model:document.getElementById('acsTabModel').getAttribute('aria-selected'),
  memberShown:!document.getElementById('acsPanelMember').classList.contains('acs-hidden')}));
 await press('#acsTabModel');
 assert.deepEqual(await tabs(),{member:'false',model:'true',memberShown:false},'«النموذج» opens');
 await press('#acsTabMember');
 assert.deepEqual(await tabs(),{member:'true',model:'false',memberShown:true},'«مشروعي» opens again');
 // A section folds and unfolds; the versions list the one shown.
 await page.evaluate(()=>document.querySelector('#mpSec-versions > summary').scrollIntoView({block:'start'}));
 for(let i=0;i<2;i++){
  const open=await page.evaluate(()=>document.getElementById('mpSec-versions').open);
  await press('#mpSec-versions > summary');
  await page.waitForFunction(was=>document.getElementById('mpSec-versions').open!==was,open);
 }
 if(!await page.evaluate(()=>document.getElementById('mpSec-versions').open))await press('#mpSec-versions > summary');
 await page.waitForFunction(()=>document.getElementById('mpSec-versions').open);
 const rows=await page.evaluate(()=>[...document.querySelectorAll('#mpVersions > li')].map(li=>({revision:li.dataset.revision,action:(li.querySelector('button')||li.querySelector('.mp-now'))?.textContent})));
 assert.ok(rows.some(r=>r.revision===state.revision&&r.action==='معروضة الآن'),'«مشروعي» lists the version shown '+JSON.stringify(rows));
 await noSideScroll(page,'the studio after the walk');
 ctx.shots.push(await shot(page,'walk-'+ctx.source+'-'+width+'-after'));
 await ctx.cdp.detach();
}

(async()=>{
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'acs-member-walk-'));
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
  const only=process.env.ACS_MEMBER_WALK_CASES?new Set(process.env.ACS_MEMBER_WALK_CASES.split(',')):null;
  const cases=[
   {key:'quick-393',width:393,viewport:PHONE,phone:true,source:'quick',backend:quickBackend},
   {key:'quick-1440',width:1440,viewport:DESKTOP,phone:false,source:'quick',backend:quickBackend},
   {key:'designer-393',width:393,viewport:PHONE,phone:true,source:'designer',backend:designerBackend},
   {key:'designer-1440',width:1440,viewport:DESKTOP,phone:false,source:'designer',backend:designerBackend},
  ].filter(item=>!only||only.has(item.key));
  for(const item of cases){
   const context=await browser.newContext({viewport:item.viewport,acceptDownloads:true,...(item.phone?{isMobile:true,hasTouch:true,deviceScaleFactor:2}:{})});
   context.setDefaultTimeout(45000);
   const page=await context.newPage();
   activePage=page;activeCase=item.key;
   const ctx={width:item.width,phone:item.phone,source:item.source,backend:item.backend,workspaceActions:[],shots};
   const errors=[],consoleErrors=[],outside=[],routeErrors=[];let closing=false;
   page.on('pageerror',e=>errors.push(e.message.slice(0,600)));
   page.on('console',message=>{
    if(message.type()!=='error')return;
    const where=message.location()?.url||'';
    // the designer's rows on the backend without the designer
    if(/status of 403/.test(message.text())&&/\/workspace$/.test(where))return;
    consoleErrors.push(message.text().slice(0,300)+(where?' @ '+where:''));
   });
   const press=selector=>item.phone?page.locator(selector).first().tap():page.locator(selector).first().click();
   const handleRoute=async route=>{
    const request=route.request(),url=new URL(request.url());
    if(url.hostname==='acs-engine.onrender.com'){
     const body=request.method()==='POST'?request.postDataJSON():null;
     if(body&&/\/(workspace|plan\/commands)$/.test(url.pathname))ctx.workspaceActions.push(body.action);
     const response=await route.fetch({url:item.backend+url.pathname+url.search});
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
   await walkCase(page,press,ctx);
   assert.deepEqual(errors,[],'no page errors');
   assert.deepEqual(consoleErrors,[],'no console errors');
   assert.deepEqual(outside,[],'no request leaves the page\'s origin and the fixture backend');
   assert.deepEqual(routeErrors.filter(e=>!/disposed|closed|aborted|navigat/i.test(e)),[],'request routing failed during the case');
   console.log('PASS member studio walk '+item.key);
   closing=true;await context.close();
  }
  console.log('Screenshots: '+shots.join(' '));
 }catch(error){
  const evidence={case:activeCase,backend_logs:logs.map(log=>({port:log.port,text:log.text.slice(-1500)}))};
  if(activePage&&!activePage.isClosed()){
   try{evidence.ui=await activePage.evaluate(()=>({status:document.querySelector('#cwStatus')?.textContent,studio:window.ACS?.memberStudioState?.(),line:document.getElementById('status')?.textContent,walk:window.ACS?.walkState?.()}));}catch(e){evidence.ui_error=e.message;}
   try{fs.mkdirSync(OUTPUT,{recursive:true});await activePage.screenshot({path:path.join(OUTPUT,'failure.png'),timeout:5000});}catch(e){}
  }
  console.error('MEMBER STUDIO WALK FAILURE DIAGNOSTICS '+JSON.stringify(evidence).slice(0,5000));
  throw error;
 }finally{if(browser)await browser.close();for(const child of servers)child.kill('SIGTERM');fs.rmSync(tmp,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
