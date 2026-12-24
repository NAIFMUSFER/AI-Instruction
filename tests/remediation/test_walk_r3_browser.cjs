'use strict';
// Launch test round 3, the walks (batch D1). Served like production (the visitor's
// example with the real CSP, every backend request aborted; the approved model's viewer
// with the walk_stairs villa), on a software GPU like CI.
//  L3-9   A walker stopped by a wall saw one colour: the visitor's walk a white screen (the
//         walk's lamp at the eye burnt everything within a metre and a half to white), the
//         approved model's walk a flat grey (the eye 28 cm from a plain wall). The eye now
//         stays a step (0.6 m) back from what rises above it ahead, the lamp lights the view
//         evenly, and the near plane never reaches the wall (AO frames included).
//  L3-18  The visitor's walk went 4 m/s: it walks at a walking pace (1.6 m/s, as the approved
//         model's walk of a house); its pad is proportional (half a push, half the pace).
//  L3-20  Esc leaves the walk on a computer, as ✕ / «إنهاء التجول» do.
//  #86    The walk's lurch: a key pressed while the page was busy started the walk's clock
//         at the key's own time, so the first frame also walked the time the page showed
//         nothing (CI: a 0.7 s press at 1 m/s walked 2.37 m, and 2.76 m past the 2 s
//         catch-up cap). A press walks from when the page sees it; one let go before the
//         page saw it walks the whole time it was held; a walk left mid-step does not carry
//         its clock into the next one.
// Every finding is checked and reported, then the run fails if any did.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process'),PW=require('../../tools/pw_chromium.js');
const L=require('./lib_guest_browser.cjs');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const output=path.resolve(process.env.ACS_WALK_R3_OUTPUT||path.join(os.tmpdir(),'acs-walk-r3'));
fs.rmSync(output,{recursive:true,force:true});fs.mkdirSync(output,{recursive:true});
const ORIGIN='https://acs-walk-r3.test';
const failures=[],evidence={};
function check(ok,what,detail){const line=what+(detail===undefined?'':': '+(typeof detail==='string'?detail:JSON.stringify(detail)));console.log((ok?'ok   ':'FAIL ')+line);if(!ok)failures.push(line);return ok;}
// The farthest corner of the near plane from the eye.
const reach=(near,fov,aspect)=>{const t=Math.tan(fov*Math.PI/360);return near*Math.sqrt(1+t*t+(t*aspect)**2);};
// Busy the page's main thread for ms from now (a slow first frame on a software GPU).
const busy=(page,ms)=>page.evaluate(ms=>{setTimeout(()=>{const end=performance.now()+ms;while(performance.now()<end){}},0);},ms);
// The share of near-white pixels (all channels 250 or more) and the mean light of a part of the screen.
const burnt=async(page,clip)=>page.evaluate(async bytes=>{
  const bitmap=await createImageBitmap(new Blob([new Uint8Array(bytes)],{type:'image/png'})),canvas=new OffscreenCanvas(bitmap.width,bitmap.height),g=canvas.getContext('2d');
  g.drawImage(bitmap,0,0);const d=g.getImageData(0,0,canvas.width,canvas.height).data;let white=0,sum=0,n=0;
  for(let i=0;i<d.length;i+=16){n++;sum+=(d[i]+d[i+1]+d[i+2])/3;if(Math.min(d[i],d[i+1],d[i+2])>=250)white++;}
  return {white:white/n,mean:sum/n};},[...await page.screenshot({clip})]);

// ------------------------------------------------------------------ the visitor's walk
async function visitorDesktop(browser){
  const size=L.SIZES[1],{context,backend}=await L.guestContext(browser,size,ORIGIN);
  const {page,errors}=await L.openGuest(context,ORIGIN);
  await L.showResidential(page);   // the residential building's stair and storeys
  try{
  // The keys as the page got them: [type, code, the event's time, the time its handler ran].
  await page.evaluate(()=>{window.__keys=[];for(const type of ['keydown','keyup'])addEventListener(type,e=>window.__keys.push([type,e.code,e.timeStamp,performance.now()]),true);});
  const read=()=>page.evaluate(async()=>{const live=await import('/app/ui/workspace-ui-wiring.js'),p=live.camera.position;
    return {x:p.x,y:p.y,z:p.z,yaw:live.walkState.yaw,active:live.walkState.active,speed:live.walkState.speed,slider:+document.getElementById('optSpd').value,near:live.camera.near,fov:live.camera.fov,aspect:live.camera.aspect};});
  const keyLog=()=>page.evaluate(()=>window.__keys.splice(0));
  const plan=(a,b)=>Math.hypot(b.x-a.x,b.z-a.z);
  // Wait until the walker stands still (three looks 0.3 s apart within 1 cm), at most 20 s.
  const still=async(from=Date.now(),settleMs=600)=>{let a=await read(),n=0;while(Date.now()-from<20000){await page.waitForTimeout(300);const b=await read();if(Date.now()-from>settleMs&&plan(a,b)<.01){if(++n>=3)return b;}else n=0;a=b;}return a;};
  // Back to the walk's start, at rest.
  const again=async()=>{await page.evaluate(async()=>(await import('/app/ui/workspace-ui-wiring.js')).setMode('walk'));await page.waitForTimeout(400);return still();};
  const setSpeed=v=>page.evaluate(v=>{const s=document.getElementById('optSpd');s.value=String(v);s.dispatchEvent(new Event('input',{bubbles:true}));},v);
  await page.locator('#camBar button[data-view="walk"]').click();
  await page.waitForFunction(()=>document.getElementById('walkHUD').classList.contains('on'));
  await page.mouse.move(5,5);
  let s=await still();
  // L3-18: a walking pace.
  check(Math.abs(s.speed-1.6)<1e-9&&Math.abs(s.slider-1.6)<1e-9,'L3-18 visitor: the walk starts at a walking pace, 1.6 m/s («السرعة» at 1.6)',{speed:s.speed,slider:s.slider});
  // L3-20: Esc leaves the walk on a computer.
  await page.keyboard.press('Escape');await page.waitForTimeout(300);
  s=await read();check(!s.active&&!await page.evaluate(()=>document.getElementById('walkHUD').classList.contains('on')),'L3-20 visitor: Esc leaves the walk',{active:s.active});
  await page.locator('#camBar button[data-view="walk"]').click();
  await page.waitForFunction(()=>document.getElementById('walkHUD').classList.contains('on'));await page.mouse.move(5,5);
  // #86: the times below are at 1 m/s, as in test_walk_stairs_browser.cjs.
  await setSpeed(1);
  // A 0.7 s press of a key that went down while the page was busy: 1.5 s (2.17 m walked on
  // main), and 2.6 s, past the 2 s catch-up cap (2.76 m on CI, PR #342, part C of the stairs walk).
  let start,keys,down,up;evidence.busyPress=[];
  for(const ms of [1500,2600]){
    start=await again();await keyLog();
    await busy(page,ms);await page.waitForTimeout(100);
    await page.keyboard.down('KeyW');await page.waitForTimeout(700);await page.keyboard.up('KeyW');
    s=await still();keys=await keyLog();down=keys.find(k=>k[0]==='keydown'&&k[1]==='KeyW');up=keys.find(k=>k[0]==='keyup'&&k[1]==='KeyW');
    const lag=down?down[3]-down[2]:0,walked=plan(start,s);
    check(lag>ms*.6,`#86 visitor: the key went down while the page was busy ${ms/1000} s (its handler ran late)`,{lagMs:Math.round(lag)});
    check(walked>.35&&walked<1.3,`#86 visitor: a 0.7 s press after a page busy ${ms/1000} s walks about 0.7 m at 1 m/s, not the time the page was busy`,{walked:+walked.toFixed(3),heldByStamps:up&&down?Math.round(up[2]-down[2]):null});
    evidence.busyPress.push({busyMs:ms,walked,lagMs:lag});
  }
  // A quick press that goes down and up while the page is busy still walks the time it was held.
  start=await again();await keyLog();
  await busy(page,1500);await page.waitForTimeout(100);
  {const d=page.keyboard.down('KeyW');await page.waitForTimeout(400);const u=page.keyboard.up('KeyW');await Promise.all([d,u]);}
  s=await still();keys=await keyLog();down=keys.find(k=>k[0]==='keydown'&&k[1]==='KeyW');up=keys.find(k=>k[0]==='keyup'&&k[1]==='KeyW');
  const held=up&&down?(up[2]-down[2])/1000:0,quick=plan(start,s);
  check(down&&up&&down[3]>up[2],'#86 visitor: both events of the quick press waited behind the busy page',{down,up});
  check(held>.2&&quick>held*.6&&quick<held+.35,'#86 visitor: a press let go before the page saw it walks the time it was held',{walked:+quick.toFixed(3),heldS:+held.toFixed(3)});
  // A walk left mid-step (✕ with W held) and entered again: its old clock walks nothing.
  // The two buttons are clicked in the page (their own click handlers), in one call each: a
  // walk drawing every frame on a software GPU waits each of Playwright's ten or so checks
  // of a click behind a frame (6 s here at 0.6 s a frame; past 30 s on CI, 2026-12-06), and
  // the time held after entering again would grow with them.
  start=await again();
  await page.keyboard.down('KeyW');await page.waitForTimeout(600);
  await page.locator('#wExit').dispatchEvent('click');await page.waitForTimeout(2500);
  await page.locator('#camBar button[data-view="walk"]').dispatchEvent('click');await page.waitForTimeout(300);
  await page.keyboard.up('KeyW');s=await still();
  const reentry=plan(start,s);
  check(s.active&&reentry<1.2,'#86 visitor: a walk entered again with W held walks from then, not the old clock',{walked:+reentry.toFixed(3)});
  // L3-9: walk on into the lobby until a wall stops the walker.
  await setSpeed(1.6);start=await again();
  await page.keyboard.down('KeyW');s=await still(Date.now(),1500);await page.keyboard.up('KeyW');s=await still();
  const ahead=await page.evaluate(async()=>{const live=await import('/app/ui/workspace-ui-wiring.js'),THREE=await import('three'),c=live.camera;
    const dir=new THREE.Vector3(-Math.sin(live.walkState.yaw),0,-Math.cos(live.walkState.yaw)),ray=new THREE.Raycaster(c.position.clone(),dir,0,50);
    const hit=ray.intersectObject(live.model,true).find(h=>{for(let o=h.object;o;o=o.parent)if(!o.visible)return false;return true;});
    return hit?{distance:hit.distance,name:hit.object.name||hit.object.userData?.tag||null}:null;});
  check(plan(start,s)>2,'L3-9 visitor: walked in through the entrance',{from:[start.x,start.z],to:[s.x,s.z]});
  check(ahead&&ahead.distance>=.55,'L3-9 visitor: the walker stops with the eye a step (0.6 m) back from the wall it faces',ahead);
  check(ahead&&reach(s.near,s.fov,s.aspect)<ahead.distance,'L3-9 visitor: the near plane never reaches that wall',{near:s.near,reach:+reach(s.near,s.fov,s.aspect).toFixed(3)});
  await page.waitForTimeout(600);
  const clip={x:220,y:240,width:640,height:420};
  await page.screenshot({path:path.join(output,'visitor-desktop-at-wall.png')});
  const light=await burnt(page,clip);
  check(light.white<.2&&light.mean<240,'L3-9 visitor: at the wall the view is not burnt to white by the walk\'s lamp',light);
  evidence.visitorWall={at:[s.x,s.y,s.z],ahead,light};
  check(errors.length===0,'visitor desktop: no page errors',errors);check(backend.length===0,'visitor desktop: no backend request',backend);
  }finally{await context.close();}
}
// L3-18 on a phone: the pad is proportional.
async function visitorPhone(browser){
  const size=L.SIZES[0],{context}=await L.guestContext(browser,size,ORIGIN);
  const {page,errors}=await L.openGuest(context,ORIGIN);
  await L.showResidential(page);   // the residential building's stair and storeys
  try{
  const read=()=>page.evaluate(async()=>{const live=await import('/app/ui/workspace-ui-wiring.js'),p=live.camera.position;return {x:p.x,z:p.z,speed:live.walkState.speed};});
  const plan=(a,b)=>Math.hypot(b.x-a.x,b.z-a.z);
  const still=async()=>{const from=Date.now();let a=await read(),n=0;while(Date.now()-from<20000){await page.waitForTimeout(300);const b=await read();if(Date.now()-from>600&&plan(a,b)<.01){if(++n>=3)return b;}else n=0;a=b;}return a;};
  await page.locator('#mobileToolsToggle').tap();await page.waitForTimeout(300);
  await page.locator('#camBar button[data-view="walk"]').tap();
  await page.waitForFunction(()=>document.getElementById('walkHUD').classList.contains('on'));
  let s=await still();
  check(Math.abs(s.speed-1.6)<1e-9,'L3-18 phone: the walk starts at a walking pace, 1.6 m/s',{speed:s.speed});
  const cdp=await context.newCDPSession(page);
  // When the finger went down and up: the event's own time, and when the page ran it.
  await page.evaluate(()=>{window.__touch=[];for(const type of ['touchstart','touchend'])addEventListener(type,e=>window.__touch.push([type,e.timeStamp,performance.now()]),true);});
  // Push the pad up by dy px for ms, as a finger does (down at its centre, out, up), while the page
  // is busy: the page gets the three touches together afterwards and walks the time the finger was
  // held at once, at the pad's pace, in the 1/30 s steps its frames take. The pace is then the
  // pad's whatever the GPU. With the touches seen one by one it was not, on CI (2026-12-06): each
  // waited behind a walk frame of over 2 s, so a 1 s push was held 10 to 12.6 s, a frame walks at
  // most 2 s (a hitch must not lurch the walker), and the full push ran into the lobby's wall
  // 7.6 m ahead: both pushes 0.6 m/s.
  const push=async(dy,ms)=>{
    await page.evaluate(async()=>(await import('/app/ui/workspace-ui-wiring.js')).setMode('walk'));await page.waitForTimeout(400);
    const start=await still(),box=await page.locator('#joy').boundingBox(),cx=box.x+box.width/2,cy=box.y+box.height/2;
    await page.evaluate(()=>{window.__touch=[];});
    await busy(page,ms+700);await page.waitForTimeout(100);
    const sent=[cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:cx,y:cy,id:1}]}),
      cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:cx,y:cy-dy,id:1}]})];
    await page.waitForTimeout(ms);
    sent.push(cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]}));
    await Promise.all(sent);
    const walked=plan(start,await still()),touch=await page.evaluate(()=>window.__touch),down=touch.find(t=>t[0]==='touchstart'),up=touch.find(t=>t[0]==='touchend');
    return {walked,held:down&&up?(up[1]-down[1])/1000:NaN,together:Boolean(down&&up&&down[2]>up[1])};
  };
  const half=await push(20,1000),full=await push(60,1000),pace=full.walked/full.held;
  check(half.together&&full.together,'L3-18 phone: each push went down and up while the page was busy',{half:half.together,full:full.together});
  check(pace>.9&&pace<2.2,'L3-18 phone: a full push walks at about 1.6 m/s',{walked:+full.walked.toFixed(3),heldS:+full.held.toFixed(3),pace:+pace.toFixed(2)});
  const ratio=(half.walked/half.held)/pace;
  check(ratio>.3&&ratio<.7,'L3-18 phone: half a push walks at about half the pace of a full one',{half:+half.walked.toFixed(3),halfHeldS:+half.held.toFixed(3),ratio:+ratio.toFixed(2)});
  evidence.pad={half,full};
  // Two thumbs: one holds the pad, the other looks round, whichever went down first. Until 2026-12-24
  // a finger on the pad left the other unable to look, and lifting the looking one stopped the walk.
  const state=()=>page.evaluate(async()=>{const live=await import('/app/ui/workspace-ui-wiring.js'),p=live.camera.position;return {x:p.x,z:p.z,yaw:live.walkState.yaw,joy:live.walkState.joy===true,tz:live.walkState.tz};});
  const touch=(type,...points)=>cdp.send('Input.dispatchTouchEvent',{type,touchPoints:points.map(([x,y,id])=>({x,y,id}))});
  for(const first of ['pad','look']){
    await page.evaluate(async()=>(await import('/app/ui/workspace-ui-wiring.js')).setMode('walk'));await page.waitForTimeout(400);await still();
    const box=await page.locator('#joy').boundingBox(),px=box.x+box.width/2,py=box.y+box.height/2,lx=size.viewport.width/2,ly=size.viewport.height*.45,pad=[px,py-60,1],look=[lx,ly,2];
    const before=await state();
    if(first==='pad'){await touch('touchStart',[px,py,1]);await touch('touchMove',pad);await touch('touchStart',pad,look);}
    else{await touch('touchStart',look);await touch('touchStart',look,[px,py,1]);await touch('touchMove',look,pad);}
    for(let i=1;i<=6;i++)await touch('touchMove',pad,[lx+i*10,ly,2]);
    const both=await state();
    check(Math.abs(both.yaw-before.yaw)>.05&&both.joy&&both.tz>.9,'two thumbs, '+first+' first: one looks round while the other walks',{turned:+(both.yaw-before.yaw).toFixed(3),pad:both.tz});
    await touch('touchMove',pad);   // the driver lifts the finger that is no longer listed
    const walking=await state();check(walking.joy&&walking.tz>.9,'two thumbs, '+first+' first: lifting the looking thumb leaves the pad pushed',walking);
    await touch('touchEnd');const after=await state();check(!after.joy&&after.tz===0,'two thumbs, '+first+' first: lifting the pad\'s thumb stops the walk',after);
  }
  check(errors.length===0,'visitor phone: no page errors',errors);
  }finally{await context.close();}
}

// ------------------------------------------------------------------ the approved model's walk
const IMPORTMAP='{"imports":{"three":"/vendor/three@0.160.0/build/three.module.js","three/addons/":"/vendor/three@0.160.0/examples/jsm/"}}';
const html=`<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/app/styles/connected-workspace.css"><script type="importmap">${IMPORTMAP}</script></head><body><main id="designWorkspace"><div id="cwViewer"></div></main></body></html>`;
async function approvedPage(browser,host,bytes,revision,options){
  const context=await browser.newContext({viewport:{width:1280,height:860}}),page=await context.newPage(),errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  await page.route('**/*',route=>{
    const url=new URL(route.request().url());if(url.hostname!==host)return route.abort();
    if(url.pathname==='/')return route.fulfill({contentType:'text/html',body:html});
    let file=path.resolve(PUB,'.'+url.pathname);
    if(url.pathname.startsWith('/vendor/three@0.160.0/'))file=path.join(ROOT,'node_modules/three',url.pathname.slice('/vendor/three@0.160.0/'.length));
    if(!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
    return route.fulfill({contentType:file.endsWith('.css')?'text/css':'text/javascript',body:fs.readFileSync(file)});
  });
  await page.goto('https://'+host+'/');
  // Every near plane the cameras are given, from now on.
  await page.evaluate(async()=>{const THREE=await import('three');window.__near=[];const update=THREE.PerspectiveCamera.prototype.updateProjectionMatrix;
    THREE.PerspectiveCamera.prototype.updateProjectionMatrix=function(){if(window.__near)window.__near.push(this.near);return update.call(this);};});
  await page.evaluate(async({bytes,revision,options})=>{const {showApprovedGLTF}=await import('/app/ui/approved-viewer.mjs');window.disposeFixture=await showApprovedGLTF(document.querySelector('#cwViewer'),new Uint8Array(bytes),revision,options);},{bytes:[...bytes],revision,options});
  const inspect=()=>page.evaluate(()=>document.querySelector('#cwViewer').acsViewer.inspect());
  const rest=()=>page.waitForFunction(()=>{const w=document.querySelector('#cwViewer').acsViewer.inspect().walk;return w.active&&!w.moving;},null,{timeout:60000});
  const walk=async()=>{await page.getByRole('button',{name:'تجوّل',exact:true}).click();await rest();await page.mouse.move(5,5);return inspect();};
  return {context,page,errors,inspect,rest,walk};
}
async function approved(browser){
  execFileSync(process.env.PYTHON||'python',['tests/remediation/walk_stairs_fixture.py',output],{cwd:ROOT,stdio:'inherit'});
  const fixture=JSON.parse(fs.readFileSync(path.join(output,'walk-stairs-fixture.json'),'utf8'));
  const bytes=fs.readFileSync(path.join(output,fixture.gltf));
  const decoded=JSON.parse(execFileSync('node',['tests/remediation/stairs_gltf_reader.mjs',path.join(output,fixture.gltf)],{cwd:ROOT,encoding:'utf8',maxBuffer:1<<28}));
  const parts=decoded.meshes.map(mesh=>({name:mesh.name,min:[0,1,2].map(k=>Math.min(...mesh.vertices.map(v=>v[k]))),max:[0,1,2].map(k=>Math.max(...mesh.vertices.map(v=>v[k])))}));
  const walls=parts.filter(p=>/^WALL\|/.test(p.name));
  // The distance from (x, z), along the view in plan, to the first of the boxes.
  const first=(x,z,yaw,boxes)=>{const dx=-Math.sin(yaw),dz=-Math.cos(yaw);let best=Infinity,name=null,box=null;
    for(const b of boxes){if(x>b.min[0]&&x<b.max[0]&&z>b.min[2]&&z<b.max[2])continue;
      let lo=0,hi=Infinity;for(const [p,d,a,c] of [[x,dx,b.min[0],b.max[0]],[z,dz,b.min[2],b.max[2]]]){
        if(Math.abs(d)<1e-12){if(p<a||p>c){lo=Infinity;break;}continue;}const t1=(a-p)/d,t2=(c-p)/d;lo=Math.max(lo,Math.min(t1,t2));hi=Math.min(hi,Math.max(t1,t2));}
      if(lo<=hi&&lo<best){best=lo;name=b.name;box=b;}}
    return {distance:Number.isFinite(best)?best:null,name,box};};
  // The first wall at eye height ahead.
  const wallAhead=(eye,yaw)=>{const {distance,name}=first(eye[0],eye[2],yaw,walls.filter(b=>b.min[1]<eye[1]&&b.max[1]>eye[1]));return {distance,name};};
  // A heading whose first obstacle at body height (knee to head) is a wall rising above the eye, 1 to 4 m away.
  const headingToWall=(eye,feet)=>{const band=parts.filter(b=>b.max[1]>feet+.3&&b.min[1]<feet+1.75);
    for(const yaw of [-Math.PI/2,Math.PI/2,0,Math.PI]){const f=first(eye[0],eye[2],yaw,band);
      if(f.name&&/^WALL\|/.test(f.name)&&f.box.max[1]>eye[1]&&f.distance>1&&f.distance<4)return {yaw,distance:f.distance,name:f.name};}
    return null;};
  {
    const {context,page,errors,inspect,rest,walk}=await approvedPage(browser,'walk-r3.test',bytes,fixture.revision,{});
    try{
    // The villa's pace: its size over 25 s, at least 1.6 m/s (the walker reports it; main's did not).
    let s=await walk();const speed=s.walk.speed??1.6;
    check(speed>=1.6&&speed<=4,'approved: the walk\'s pace',{speed});
    const plan=(a,b)=>Math.hypot(b.walk.feet[0]-a.walk.feet[0],b.walk.feet[2]-a.walk.feet[2]);
    // L3-20: Esc leaves the walk.
    await page.keyboard.press('Escape');await page.waitForTimeout(300);s=await inspect();
    check(!s.walk.active&&await page.getByRole('button',{name:'تجوّل',exact:true}).count()===1,'L3-20 approved: Esc leaves the walk',{walk:s.walk.active});
    if(s.walk.active)await page.getByRole('button',{name:'إنهاء التجول',exact:true}).click();
    // #86: a 0.7 s press of a key that went down while the page was busy 1.5 s.
    let start=await walk();
    await busy(page,1500);await page.waitForTimeout(100);
    await page.keyboard.down('KeyW');await page.waitForTimeout(700);await page.keyboard.up('KeyW');
    await rest();s=await inspect();
    const walked=plan(start,s);
    check(walked>speed*.35&&walked<speed*1.25,'#86 approved: a 0.7 s press after a busy page walks about 0.7 s of the pace, not the time the page was busy',{walked:+walked.toFixed(3),speed});
    // A quick press that goes down and up while the page is busy still walks.
    start=s;await busy(page,1500);await page.waitForTimeout(100);
    {const d=page.keyboard.down('KeyW');await page.waitForTimeout(400);const u=page.keyboard.up('KeyW');await Promise.all([d,u]);}
    await rest();s=await inspect();const quick=plan(start,s);
    check(quick>speed*.2&&quick<speed*.8,'#86 approved: a press let go before the page saw it walks the time it was held (about 0.4 s)',{walked:+quick.toFixed(3),speed});
    // L3-9: face the nearest wall across the stair room (east) and walk on until it stops the walker.
    const turnTo=async yaw=>{
      for(let k=0;k<6;k++){
        const d=((yaw-(await inspect()).walk.yaw+Math.PI)%(2*Math.PI)+2*Math.PI)%(2*Math.PI)-Math.PI;if(Math.abs(d)<.01)return true;
        const box=await page.locator('#cwViewer canvas').boundingBox(),x=box.x+box.width/2,y=box.y+box.height/2,dx=Math.max(-480,Math.min(480,-d/.0055));
        await page.mouse.move(x,y);await page.mouse.down();await page.mouse.move(x+dx/2,y,{steps:4});await page.mouse.move(x+dx,y,{steps:4});await page.mouse.up();await page.waitForTimeout(150);
      }
      return false;};
    // On in through the entrance until a wall stands across a room beside the walker.
    s=await inspect();
    if(!headingToWall(s.camera,s.walk.floor)){
      await page.keyboard.down('KeyW');const from=Date.now();
      while(Date.now()-from<15000){s=await inspect();if(headingToWall(s.camera,s.walk.floor))break;await page.waitForTimeout(150);}
      await page.keyboard.up('KeyW');await rest();s=await inspect();
    }
    const wall0=headingToWall(s.camera,s.walk.floor);
    check(wall0&&await turnTo(wall0.yaw),'approved: the walker faces a wall across the room',wall0||{at:s.camera});
    await page.keyboard.down('KeyW');
    {const from=Date.now();let a=await inspect(),n=0;while(Date.now()-from<30000){await page.waitForTimeout(300);const b=await inspect();if(Date.now()-from>1500&&plan(a,b)<.01){if(++n>=3)break;}else n=0;a=b;}}
    await page.keyboard.up('KeyW');await rest();s=await inspect();
    const ahead=wallAhead(s.camera,s.walk.yaw);
    check(ahead.distance>=.55&&ahead.distance<.9,'L3-9 approved: the walker stops with the eye a step (0.6 m) back from the wall it faces',{...ahead,eye:s.camera,yaw:s.walk.yaw});
    const near=await page.evaluate(()=>window.__near.slice(-1)[0]);
    check(reach(near,s.fov,s.aspect)<ahead.distance,'L3-9 approved: the near plane never reaches that wall',{near,reach:+reach(near,s.fov,s.aspect).toFixed(3)});
    await page.screenshot({path:path.join(output,'approved-at-wall.png')});
    evidence.approvedWall={eye:s.camera,yaw:s.walk.yaw,ahead};
    check(errors.length===0,'approved: no page errors',errors);
    }finally{await context.close();}
  }
  {
    // L3-9: with the ambient occlusion on (the high quality), a walking frame keeps the walk's own
    // near plane: the orbit's centre left far behind does not push it out (a large building's
    // 60 m pushed it to 24 cm, past a wall 28 cm away).
    const {context,page,errors,inspect,walk}=await approvedPage(browser,'walk-r3-ao.test',bytes,fixture.revision,{quality:'high'});
    try{
    await page.waitForFunction(()=>document.querySelector('#cwViewer').acsViewer.inspect().presentation?.realism?.ao===true,null,{timeout:60000}).catch(()=>{});
    let s=await inspect();check(s.presentation?.realism?.ao===true,'approved (high quality): the ambient occlusion is on');
    await page.evaluate(()=>{window.__near=[];});
    s=await walk();
    await page.keyboard.down('KeyW');await page.waitForTimeout(600);await page.keyboard.up('KeyW');
    await page.waitForFunction(()=>{const w=document.querySelector('#cwViewer').acsViewer.inspect().walk;return w.active&&!w.moving;},null,{timeout:60000});
    await page.waitForTimeout(1500);
    const nears=await page.evaluate(()=>window.__near.splice(0));
    const own=Math.min(...nears),most=Math.max(...nears);
    check(nears.length>0&&most<=own+1e-9,'L3-9 approved: walking with the ambient occlusion, every frame keeps the walk\'s near plane',{nears:[...new Set(nears.map(v=>+v.toFixed(4)))]});
    check(errors.length===0,'approved (high quality): no page errors',errors);
    }finally{await context.close();}
  }
}

(async()=>{let browser;try{
  browser=await PW.launch({headless:true,args:['--no-sandbox','--enable-unsafe-swiftshader']});
  const only=new Set((process.env.ACS_WALK_R3_ONLY||'visitor,phone,approved').split(','));
  if(only.has('visitor'))await visitorDesktop(browser);
  if(only.has('phone'))await visitorPhone(browser);
  if(only.has('approved'))await approved(browser);
  fs.writeFileSync(path.join(output,'walk-r3-evidence.json'),JSON.stringify({evidence,failures},null,2));
  assert.deepEqual(failures,[],'the walks: '+failures.length+' check(s) failed');
  console.log('PASS: the walks keep the eye a step from a wall and the view legible there, walk at a walking pace with a proportional pad, leave on Esc, and walk a press from when the page sees it. '+output);
}catch(error){console.error(error);process.exitCode=1;}finally{if(browser)await browser.close();}})();
