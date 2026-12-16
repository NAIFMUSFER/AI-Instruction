'use strict';
// Moving around the 3D like the AI photo (owner 2026-11-30: «يخليها صوره بس ما
// اقدر أتنقل»), in real Chromium/WebGL under the production CSP. The exact approved
// courtyard villa on a desktop (high tier) and a phone (medium tier, touch): the
// view refines in place once the camera rests and then draws nothing; input stops
// the refinement at once; palms, shrubs and ground cover stand in the stated
// gardens and keep off its paving, pool, deck and building; a low wall stands on
// the plot line, open at the stated gate, disclosed «للعرض فقط»; «تجوّل» walks at
// 1.6 m with one thumb (the pad walks and turns, a tap walks there), the walls stop
// it and the pool is not walked on. The approved meshes, triangles and model hash
// never change. The designer's model: its lawns planted, its beige trees green,
// its walls stop a walker, a roofless storey keeps a ceiling over a walker, and
// «لقطة عالية الجودة» names itself apart from the AI image.
// The owner's approved villa (QA run 4 on build 21b4482): the walk starts before its
// entrance door, set back 2.25 m behind the majlis, and W walks in; a moving frame
// keeps the planting; the doors stand open while walking and a tap on the floor behind
// one walks there; a tap by a wall stops 1.2 m short of it; the top view frames the
// parking and the entrance path; the advice fits the device; «حدود العرض» says what
// the active tier does; a ceiling light is a white fitting flush under the ceiling.
// The designer's walk previews its moving frames on a slow device, planting kept,
// and its top camera frames the whole site.
// Inside a storey (a walk, the interior view) the view is lit by the room's own light,
// the hall's floor and wall a neutral indoor tone live and refined, not the open sky's
// blue (owner's walk, 2026-12-08); outside, in the open courtyard and out of the walk,
// by the sky as before.
// Screenshots and measurements: ACS_NAVREAL_VISUAL_OUTPUT (default: a temporary folder).
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');const PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const output=path.resolve(process.env.ACS_NAVREAL_VISUAL_OUTPUT||path.join(os.tmpdir(),'acs-navreal-visuals'));
fs.rmSync(output,{recursive:true,force:true});fs.mkdirSync(output,{recursive:true});
execFileSync(process.env.PYTHON||'python',['tests/remediation/realism_fixtures.py',output],{cwd:ROOT,stdio:'inherit'});
const fixtures=JSON.parse(fs.readFileSync(path.join(output,'realism-fixtures.json'),'utf8')),fixture=fixtures[0];
const owner=fixtures.find(row=>row.kind==='owner-villa');
const gltf=JSON.parse(fs.readFileSync(path.join(output,fixture.gltf),'utf8'));
// The canonical model as the file holds it: every mesh node and its triangles.
const canonical={meshes:gltf.nodes.filter(node=>node.mesh!==undefined).length,
  triangles:gltf.nodes.filter(node=>node.mesh!==undefined).reduce((n,node)=>n+gltf.meshes[node.mesh].primitives.reduce((m,p)=>m+gltf.accessors[p.indices].count/3,0),0)};
// What the planting keeps clear of, from realism_fixtures.py (plot metres): paving, pool, deck, the building.
const KEEP_CLEAR={court:[8.5,14,16.5,23],pool:[9.5,16,15.5,20],drive:[15,.5,22,6],walk:[11.5,.5,13.5,6],deck:[14,31,23,35.5],building:[3.375,5.875,21.625,30.125],'garden path':[7.5,31,8.7,35.5]};
const PLANTER=[1,31.6,6,35];   // «حوض أشجار», 4 trees stated, inside the back garden
const importmap='{"imports":{"three":"/vendor/three@0.160.0/build/three.module.js","three/addons/":"/vendor/three@0.160.0/examples/jsm/"}}';
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(ROOT,'netlify.toml'),'utf8'))[1]
  .replace(/'sha256-[^']+'/,"'sha256-"+crypto.createHash('sha256').update(importmap).digest('base64')+"'");
const html=`<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/app/styles/connected-workspace.css"><script type="importmap">${importmap}</script><script src="/realism_models.js"></script></head><body><main id="designWorkspace"><div id="cwViewer"></div></main></body></html>`;
const evidence={scope:'synthetic exact approved courtyard villa and designer models in SwiftShader; not a physical device',measurements:[]};
async function open(browser,viewport,extra={}){
  const context=await browser.newContext({viewport,reducedMotion:'no-preference',acceptDownloads:true,...extra}),page=await context.newPage(),errors=[];
  page.on('pageerror',error=>errors.push(error.message));page.on('console',message=>{if(message.type()==='error')errors.push(message.text());});
  await page.route('**/*',route=>{
    const url=new URL(route.request().url());if(url.hostname!=='navreal.test')return route.abort();
    if(url.pathname==='/')return route.fulfill({contentType:'text/html',headers:{'Content-Security-Policy':CSP},body:html});
    let file=path.resolve(PUB,'.'+url.pathname);
    if(url.pathname==='/realism_models.js')file=path.join(__dirname,'realism_models.js');
    if(url.pathname.startsWith('/vendor/three@0.160.0/'))file=path.join(ROOT,'node_modules','three',url.pathname.slice('/vendor/three@0.160.0/'.length));
    if(!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
    return route.fulfill({contentType:file.endsWith('.css')?'text/css':'text/javascript',body:fs.readFileSync(file)});
  });
  await page.goto('https://navreal.test/');
  return {context,page,errors};
}
const approved=page=>page.evaluate(()=>document.getElementById('cwViewer').acsViewer.inspect());
const designer=page=>page.evaluate(()=>document.getElementById('cwViewer').acsDesignerViewer.inspect());
const settle=page=>page.waitForFunction(()=>!document.getElementById('cwViewer').acsViewer.activeAnimation,null,{timeout:20000});
const refineState=(page,states,which='acsViewer',timeout=400000)=>page.waitForFunction(({states,which})=>states.includes(document.getElementById('cwViewer')[which].inspect().refine.state),{states,which},{timeout});
async function showApproved(page,options,row=fixture){
  const bytes=[...fs.readFileSync(path.join(output,row.gltf))];
  return page.evaluate(async({bytes,revision,options})=>{const t=performance.now();const {showApprovedGLTF}=await import('/app/ui/approved-viewer.mjs');
    window.dispose=await showApprovedGLTF(document.getElementById('cwViewer'),new Uint8Array(bytes),revision,{...options,onFailure:m=>{window.failure=m;}});return performance.now()-t;},{bytes,revision:row.revision,options:{projections:row.projections,...options}});
}
function sameModel(state){
  assert.equal(state.modelHash,fixture.model_hash,'the approved model hash');
  assert.equal(state.meshCount,canonical.meshes,'exactly the approved meshes, none of the planting');assert.equal(state.triangleCount,canonical.triangles,'exactly the approved triangles');
}
// Where world points fall in the view (normalised device coordinates): an orbit view
// from its camera and target, a walk from its feet, eye, yaw and pitch.
const ndc=(page,state,points)=>page.evaluate(async({state,points})=>{
  const THREE=await import('three'),camera=new THREE.PerspectiveCamera(state.fov,state.aspect,.05,5000);camera.position.fromArray(state.camera);
  if(state.walk?.active)camera.rotation.set(state.walk.pitch,state.walk.yaw,0,'YXZ');else camera.lookAt(new THREE.Vector3().fromArray(state.target));
  camera.updateMatrixWorld();return points.map(p=>new THREE.Vector3(...p).project(camera).toArray());},{state,points});
// The screen point of a floor point (at height y) in a walk, for a tap.
async function screenOf(page,state,[x,z],y=0){
  const [[px,py,pz]]=await ndc(page,state,[[x,y+.005,z]]),box=await page.locator('#cwViewer canvas').boundingBox();
  assert.ok(Math.abs(px)<.95&&Math.abs(py)<.95&&pz<1,'the floor point '+[x,z]+' is in the view: '+[px,py]);
  return [box.x+(px+1)/2*box.width,box.y+(1-py)/2*box.height];
}
// The mean brightness (0-255) of what the screen shows of an element.
const meanLight=async(page,locator)=>page.evaluate(async bytes=>{
  const bitmap=await createImageBitmap(new Blob([new Uint8Array(bytes)],{type:'image/png'})),canvas=new OffscreenCanvas(bitmap.width,bitmap.height),g=canvas.getContext('2d');
  g.drawImage(bitmap,0,0);const d=g.getImageData(0,0,canvas.width,canvas.height).data;let sum=0,n=0;for(let i=0;i<d.length;i+=32){sum+=(d[i]+d[i+1]+d[i+2])/3;n++;}return sum/n;},[...await locator.screenshot()]);
// Hold the pad from its centre towards (dx, dy) px for ms.
async function pad(page,dx,dy,ms){
  const box=await page.locator('.cw-walk-pad').boundingBox(),x=box.x+box.width/2,y=box.y+box.height/2;
  await page.mouse.move(x,y);await page.mouse.down();await page.mouse.move(x+dx,y+dy,{steps:3});await page.waitForTimeout(ms);await page.mouse.up();
}
async function holdUntil(page,key,test,limit=30000){
  const start=Date.now();await page.keyboard.down(key);
  try{while(Date.now()-start<limit){if(test(await approved(page)))return true;await page.waitForTimeout(150);}return false;}finally{await page.keyboard.up(key);}
}
// Turn a resting walker to face a yaw (within a tolerance) by presses timed for the
// angle left, at the walk's 1.6 rad/s. Holding a key until the yaw is seen to pass
// turns as far again as the look and the release take: on a slow runner (CI 2026-12-04,
// frames a third of a second apart) the walker faced south-east and the east wall's
// floor was out of the view.
async function face(page,want,tolerance=.2){
  for(let turnNo=0;turnNo<10;turnNo++){
    await rest(page);const yaw=(await approved(page)).walk.yaw,off=want-yaw;
    if(Math.abs(off)<=tolerance)return yaw;
    const key=off>0?'KeyQ':'KeyE';await page.keyboard.down(key);await page.waitForTimeout(Math.max(40,Math.min(1500,Math.abs(off)/1.6*1000-60)));await page.keyboard.up(key);
  }
  await rest(page);return (await approved(page)).walk.yaw;
}
// The planting follows the first view once its programs are compiled.
const planted=page=>page.waitForFunction(()=>document.getElementById('cwViewer').acsViewer.inspect().presentation.landscape.shown,null,{timeout:120000});
// What an inside camera sees above it: the mean colour of a strip at the top of the
// frame, drawn through the viewer's own still hook (the frame as the owner sees it).
// The sky is blue (blue well above red); a ceiling is a warm white or grey.
const topStrip=page=>page.evaluate(()=>document.getElementById('cwViewer').acsStill(1,canvas=>{
  const copy=document.createElement('canvas');copy.width=canvas.width;copy.height=canvas.height;const g=copy.getContext('2d');g.drawImage(canvas,0,0);
  const d=g.getImageData(Math.floor(copy.width*.25),Math.floor(copy.height*.02),Math.floor(copy.width*.5),Math.max(1,Math.floor(copy.height*.08))).data;
  let r=0,b=0,n=0;for(let i=0;i<d.length;i+=4){r+=d[i];b+=d[i+2];n++;}return {r:Math.round(r/n),b:Math.round(b/n)};}));
async function seesCeiling(page,where){const c=await topStrip(page);assert.ok(c.b-c.r<20,where+': a ceiling above, not the sky '+JSON.stringify(c));}
// The mean colour (0-255) of a 7x7 block about where a world point falls in the frame:
// the live frame through the viewer's still hook, or (shown) the canvas as it is shown,
// a refined frame at rest.
async function toneAt(page,point,{shown=false}={}){
  const state=await approved(page),[[px,py,pz]]=await ndc(page,state,[point]);
  assert.ok(Math.abs(px)<.9&&Math.abs(py)<.9&&pz<1,'the point '+point+' is in the view: '+[px,py]);
  const bytes=shown?[...await page.locator('#cwViewer canvas').screenshot()]:null;
  return page.evaluate(async({px,py,bytes})=>{
    const block=source=>{const copy=document.createElement('canvas');copy.width=source.width;copy.height=source.height;const g=copy.getContext('2d');g.drawImage(source,0,0);
      const x=Math.round((px+1)/2*copy.width),y=Math.round((1-py)/2*copy.height),d=g.getImageData(x-3,y-3,7,7).data,c=[0,0,0];
      for(let i=0;i<d.length;i+=4)for(let k=0;k<3;k++)c[k]+=d[i+k];return c.map(v=>Math.round(v/49));};
    return bytes?block(await createImageBitmap(new Blob([new Uint8Array(bytes)],{type:'image/png'}))):document.getElementById('cwViewer').acsStill(1,block);},{px,py,bytes});
}
// A floor or wall in the room's own light (owner's walk, 2026-12-08: in the open sky's
// image light the living-room floor was blue and glossy, 111,137,172, and once refined
// dark and bluer, 59,78,108): not blue, not washed out white (V-105), not dark.
function indoorTone(c,where){assert.ok(c[2]-c[0]<=12&&Math.max(...c)<=228&&Math.min(...c)>=110,where+': a neutral indoor tone, not the sky\'s blue, not white, not dark '+JSON.stringify(c));}
const rest=page=>page.waitForFunction(()=>{const w=document.getElementById('cwViewer').acsViewer.inspect().walk;return w.active&&!w.moving;},null,{timeout:30000});
(async()=>{let browser;try{
  browser=await PW.launch({headless:true,args:['--no-sandbox','--enable-unsafe-swiftshader']});

  // A. Desktop, high tier: the refinement, the planting, the wall and the keyboard walk.
  {
    const viewport={width:1440,height:900},{context,page,errors}=await open(browser,viewport);
    // A slower start so the live frame can be photographed before it refines.
    const firstMs=await showApproved(page,{quality:'high',refine:{samples:10,seconds:400,delay:5000}});await settle(page);
    const t0=Date.now();await planted(page);const plantedMs=firstMs+Date.now()-t0;
    const live=await approved(page);sameModel(live);
    assert.equal(live.presentation.realism.tier,'high');assert.equal(live.refine.state,'waiting','the refinement waits for the camera to rest');
    const L=live.presentation.landscape;
    assert.ok(L.palms>=4&&L.shrubs>=20&&L.cover>=100,'the gardens are planted: '+JSON.stringify(L));
    const inside=([x,z],[x0,z0,x1,z1],m)=>x>x0-m&&x<x1+m&&z>z0-m&&z<z1+m;
    assert.equal(L.gardens,6);assert.equal(L.plot,true);
    // The site as stated: the planter's 4 trees in it, its kerb and soil, the garden path's pavers over the lawn, the parking bay's asphalt and lines.
    assert.equal(L.trees,4,'exactly the trees the site states');assert.ok(live.plants.trees.every(p=>inside(p,PLANTER,-.2)),'the trees stand in their planter: '+JSON.stringify(live.plants.trees));
    assert.ok(L.overlays>=9,'planter kerb and soil, walk pavers, parking asphalt and bay lines: '+L.overlays);
    assert.ok(!live.plants.palms.some(p=>inside(p,PLANTER,.3)),'the lawn\'s own palms keep out of the planter');assert.equal(L.gates,1);assert.equal(L.wallSegments,5,'the plot line walled, open at its one stated gate');
    for(const [name,rect] of Object.entries(KEEP_CLEAR)){
      assert.ok(!live.plants.palms.some(p=>inside(p,rect,.5)),'no palm on or against the '+name);
      assert.ok(!live.plants.shrubs.some(([x,z,size])=>inside([x,z],rect,size*.5)),'no shrub on the '+name);
    }
    const note=await page.locator('[data-acs-landscape-note]').textContent();
    assert.ok(note.includes('للعرض فقط')&&note.includes('السور المنخفض')&&note.includes('النخيل'),'the planting and the wall are disclosed as for display only: '+note);
    assert.ok((await page.locator('[data-acs-refine-note]').textContent()).includes('تتحسّن الصورة'),'the high tier refines at rest, and says so');
    const liveShot=await page.locator('#cwViewer').screenshot({path:path.join(output,'approved-1440-moving.png')});
    await refineState(page,['refining']);
    const startCalls=(await approved(page)).renderCalls;
    await refineState(page,['converged']);
    let done=await approved(page);assert.equal(done.refine.samples,10,'every sample accumulated');assert.equal(done.renderCalls,startCalls,'the refinement draws in place, no live frame');
    const frames=done.refine.frames;await page.waitForTimeout(700);const idle=await approved(page);
    assert.equal(idle.refine.frames,frames,'converged: nothing more is drawn');assert.equal(idle.renderCalls,done.renderCalls,'no idle render loop');sameModel(idle);
    const refinedShot=await page.locator('#cwViewer').screenshot({path:path.join(output,'approved-1440-converged.png')});
    assert.ok(!refinedShot.equals(liveShot),'the converged view differs from the live frame');
    // The aerial view, refined: the view the AI photo was made from.
    await page.locator('[data-view="aerial"]').click();await settle(page);await refineState(page,['converged']);
    await page.locator('#cwViewer').screenshot({path:path.join(output,'approved-1440-aerial-converged.png')});
    // Walking with the keyboard: through the open entrance, stopped by the hall's walls.
    await page.locator('#cwViewer canvas').scrollIntoViewIfNeeded();
    await page.getByRole('button',{name:'تجوّل',exact:true}).click();
    let walk=(await approved(page)).walk;
    // A computer's advice: the keys, short, over the view; ✕ puts it away.
    assert.equal(walk.hint.device,'keys');assert.ok(walk.hint.shown&&walk.hint.text.includes('WASD')&&!walk.hint.text.includes('الدائرة'),'the keys on a computer: '+walk.hint.text);
    await page.locator('.cw-walk-hint button').click();assert.equal((await approved(page)).walk.hint.shown,false,'✕ hides the advice');
    assert.equal(walk.active,true);assert.equal(await page.locator('.cw-walk-pad').count(),1);
    const [fx,fy,fz]=walk.feet;assert.ok(fx>0&&fx<25&&fz>0&&fz<6,'the walk starts on the plot, before the entrance: '+walk.feet);
    let shown=await approved(page);assert.match(shown.presentation.walkDoor,/^DOOR\|F0\|hall\|/,'before the entrance hall\'s own outside door');assert.ok(Math.abs(Math.cos(walk.yaw)+1)<.01,'facing it (south, into the house): '+walk.yaw);
    assert.ok(shown.presentation.doorsOpen>0,'walking, the doors stand open');
    assert.equal(shown.presentation.realism.light,'sky','before the entrance, outside: the open sky\'s light');
    assert.ok(Math.abs((await approved(page)).camera[1]-(fy+1.6))<1e-6,'eye level 1.6 m');
    assert.ok(await holdUntil(page,'KeyW',state=>state.walk.feet[2]>7.5),'W walks in through the entrance door');
    await rest(page);walk=(await approved(page)).walk;assert.ok(Math.abs(walk.feet[1])<.02,'on the hall floor: '+walk.feet);
    const roofed=await approved(page);assert.ok(roofed.presentation.visibleRoofMeshCount>0&&roofed.presentation.ceilingShown,'inside, the approved roof and a ceiling are over the walker');
    await seesCeiling(page,'walking in the hall');
    // Inside, the room's own light: the hall floor ahead of the walker (low in the view).
    assert.equal((await approved(page)).presentation.realism.light,'room','inside the house: the room\'s own light');
    {const state=await approved(page),ahead=Math.min(13.4-walk.feet[2],1.6/(.6*Math.tan(state.fov*Math.PI/360)));
      const floor=await toneAt(page,[walk.feet[0],walk.feet[1]+.005,walk.feet[2]+ahead]);indoorTone(floor,'the hall floor, live');evidence.measurements.push({hall_floor_live:floor});}
    await page.keyboard.down('KeyD');await page.waitForTimeout(3000);await page.keyboard.up('KeyD');await rest(page);
    walk=(await approved(page)).walk;assert.ok(walk.feet[0]>=10.625+.28-.01,'the hall\'s west wall stops a step: '+JSON.stringify(walk));
    await page.keyboard.down('KeyA');await page.waitForTimeout(4000);await page.keyboard.up('KeyA');await rest(page);
    walk=(await approved(page)).walk;assert.ok(walk.feet[0]<=14.375-.28+.01&&walk.feet[0]>13.3,'and its east wall: '+JSON.stringify(walk));
    await page.keyboard.down('KeyW');await page.waitForTimeout(4000);await page.keyboard.up('KeyW');await rest(page);
    walk=(await approved(page)).walk;assert.ok(walk.feet[2]<=14-.125-.28+.01,'the south wall beside the courtyard door stops it: '+walk.feet);
    sameModel(await approved(page));
    await refineState(page,['converged']);await page.locator('#cwViewer').screenshot({path:path.join(output,'approved-1440-walk-converged.png')});
    // Refined at rest, the wall ahead keeps the room's light (the open sky's was kept in part, dark and blue).
    {walk=(await approved(page)).walk;const wall=await toneAt(page,[walk.feet[0],walk.feet[1]+1.6,14-.125],{shown:true});indoorTone(wall,'the hall\'s south wall, refined');evidence.measurements.push({hall_wall_refined:wall});}
    const calls=(await approved(page)).renderCalls;await page.waitForTimeout(500);assert.equal((await approved(page)).renderCalls,calls,'a walker at rest draws nothing');
    await page.getByRole('button',{name:'إنهاء التجول',exact:true}).click();
    assert.equal((await approved(page)).walk.active,false);assert.equal(await page.locator('.cw-walk-pad').count(),0,'leaving the walk removes the pad');
    await settle(page);assert.equal((await approved(page)).presentation.realism.light,'sky','out of the walk, no ceiling drawn: the sky\'s light again');
    assert.equal((await approved(page)).presentation.doorsOpen,0,'and the doors are as the file has them again');assert.equal(await page.locator('.cw-walk-hint').count(),0);
    // The planting and wall can be hidden; the model never changes.
    await page.locator('.av-more summary').click();await page.getByRole('button',{name:'نباتات وسور (للعرض)',exact:true}).click();
    const bare=await approved(page);assert.equal(bare.presentation.landscape.shown,false);sameModel(bare);
    evidence.measurements.push({viewport,tier:'high',first_view_ms:Math.round(firstMs),planting_shown_ms:Math.round(plantedMs),refine:done.refine});
    await page.evaluate(()=>window.dispose());assert.deepEqual(errors,[],'no page errors and no CSP violations');await context.close();
    console.log('PASS: desktop: the view refines in place and then rests, the gardens are planted clear of paths, pool and building, the wall is open at the gate and disclosed, walls stop a walker, the model is unchanged');
  }

  // B. A phone (393 px, touch), medium tier: one-thumb walking, a tap, the pool, instant cancel.
  {
    const viewport={width:393,height:852},{context,page,errors}=await open(browser,viewport,{hasTouch:true,isMobile:true,deviceScaleFactor:1});
    const firstMs=await showApproved(page,{quality:'medium',refine:{samples:6,seconds:400}});await settle(page);await planted(page);sameModel(await approved(page));
    // The interior view's card on a phone: one line, and it goes by itself.
    // The card is read as it appears: on a software renderer settling the view can take
    // longer than the card's own few seconds.
    await page.locator('[data-view="interior"]').click();
    const card=page.locator('.av-inspector');await card.waitFor({state:'visible'});
    const cardText=await card.textContent(),cardBox=await card.boundingBox(),stageBox=await page.locator('.av-stage').boundingBox();
    assert.ok(cardText.startsWith('كاميرا داخل')&&!cardText.includes('اتصال الدرج'),'one line on a phone');
    assert.ok(cardBox&&cardBox.height<stageBox.height*.12,'a compact card: '+JSON.stringify(cardBox));
    await settle(page);await seesCeiling(page,'the interior view on a phone');
    assert.equal((await approved(page)).presentation.realism.light,'room','the interior view: the room\'s own light');
    await page.waitForFunction(()=>document.querySelector('.av-inspector').hidden,null,{timeout:8000});
    await page.locator('[data-view="exterior"]').click();await settle(page);
    // Input stops a refinement at once. Measured in the page as it happens: on a software
    // renderer the key, its live frame and this test's own reads can be seconds apart,
    // and by a late read the view, at rest again, has rightly started refining anew
    // (CI 2026-12-01: the frames read after the live frame, 20 !== 18 and 22 !== 19).
    await refineState(page,['refining']);
    await page.waitForFunction(()=>document.getElementById('cwViewer').acsViewer.inspect().refine.samples>=1,null,{timeout:120000});
    await page.locator('#cwViewer canvas').focus();
    await page.evaluate(()=>{
      const viewer=document.getElementById('cwViewer').acsViewer,probe=window.keyProbe={};let calls=viewer.renderCalls;
      // The refinement once the viewer has handled the key (the window hears it last),
      window.addEventListener('keydown',()=>{probe.key=viewer.inspect().refine;},{once:true});
      // and as the first live frame after the key is drawn.
      Object.defineProperty(viewer,'renderCalls',{configurable:true,enumerable:true,get:()=>calls,set:value=>{calls=value;if(probe.key&&!probe.live)probe.live=viewer.inspect().refine;}});
    });
    await page.keyboard.press('ArrowLeft');
    const probe=await (await page.waitForFunction(()=>window.keyProbe.live&&window.keyProbe,null,{timeout:20000})).jsonValue();
    await page.evaluate(()=>{const viewer=document.getElementById('cwViewer').acsViewer;Object.defineProperty(viewer,'renderCalls',{value:viewer.renderCalls,writable:true,configurable:true,enumerable:true});});
    assert.notEqual(probe.key.state,'refining','a key stops the refinement at once: '+JSON.stringify(probe.key));
    assert.equal(probe.live.frames,probe.key.frames,'no refined frame after the input, before its live frame');
    // The view resized while it refines (owner's iPhone, 2026-12-16, IMG_1157: right at
    // first, then stretched). A sample sets the camera's shape to the image's, so the view
    // looks right while it refines; the shape came back wrong when the refinement after
    // the resize ended. The camera keeps the stage's new shape once that refinement is over.
    const shape=()=>page.evaluate(()=>{const stage=document.querySelector('.av-stage'),viewer=document.getElementById('cwViewer').acsViewer.inspect();
      return {camera:viewer.aspect,stage:stage.clientWidth/stage.clientHeight,refine:viewer.refine};});
    await refineState(page,['refining']);const before=(await shape()).refine.runs,tall=(await shape()).stage;
    await page.setViewportSize({width:393,height:700});
    await page.waitForFunction(({before,tall})=>{const stage=document.querySelector('.av-stage'),refine=document.getElementById('cwViewer').acsViewer.inspect().refine;
      return Math.abs(stage.clientWidth/stage.clientHeight-tall)>1e-3&&refine.runs>before&&refine.state==='converged';},{before,tall},{timeout:400000});
    const resized=await shape();
    assert.ok(Math.abs(resized.camera-resized.stage)<1e-6,`phone: the view keeps its new shape after the refinement that follows a resize: camera ${resized.camera}, view ${resized.stage}`);
    await page.setViewportSize(viewport);
    await refineState(page,['converged']);
    // The view only: a screenshot taller than the phone's screen ends the touch emulation
    // (pointer: coarse) for the rest of the page, and the walk's advice reads it.
    await page.locator('.av-stage').screenshot({path:path.join(output,'approved-393-converged.png')});
    await page.getByRole('button',{name:'تجوّل',exact:true}).click();const advice=(await approved(page)).walk.hint,hintBox=await page.locator('.cw-walk-hint').boundingBox();
    const padBox=await page.locator('.cw-walk-pad').boundingBox(),stage=await page.locator('.av-stage').boundingBox();
    assert.ok(padBox.width>=100&&padBox.height>=100,'a thumb-sized pad');
    assert.ok(padBox.x>=stage.x&&padBox.x+padBox.width<=stage.x+stage.width&&padBox.x+padBox.width<=viewport.width&&padBox.y+padBox.height<=stage.y+stage.height,'inside the view on a 393 px phone');
    assert.ok(padBox.x>stage.x+stage.width/2&&padBox.y>stage.y+stage.height/2,'under the right thumb');
    // A phone's advice: the pad and a tap only, over the view beside the pad, and it goes by itself.
    assert.equal(advice.device,'touch');assert.ok(advice.shown&&advice.text.includes('المس الأرض')&&!/WASD|الحاسب/.test(advice.text),'the pad and a tap on a phone: '+advice.text);
    assert.ok(hintBox.x>=stage.x&&hintBox.y>=stage.y&&hintBox.y+hintBox.height<=stage.y+stage.height&&hintBox.x+hintBox.width<=padBox.x,'over the view, beside the pad: '+JSON.stringify(hintBox));
    assert.ok(hintBox.height<stage.height*.3,'short: '+hintBox.height);assert.ok(!/WASD|الحاسب/.test(await page.locator('.av-help').textContent()),'and under the view too');
    // It waits for the first step: still there after longer than its own delay.
    await page.waitForTimeout(4600);assert.equal((await approved(page)).walk.hint.shown,true,'the advice stays until the first step');
    let walk=(await approved(page)).walk;const yaw=walk.yaw;
    // A tap on the ground ahead walks there.
    const from=walk.feet;await page.touchscreen.tap(stage.x+stage.width/2,stage.y+stage.height*.85);
    // and then the advice goes by itself.
    await page.waitForFunction(()=>document.querySelector('.cw-walk-hint')?.hidden,null,{timeout:12000});
    await page.waitForTimeout(200);walk=(await approved(page)).walk;assert.ok(walk.target||walk.moving||walk.steps>0,'a tap on the ground sets a destination');
    await rest(page);walk=(await approved(page)).walk;assert.ok(walk.feet[2]-from[2]>.3,'and walks there: '+from+' -> '+walk.feet);
    // Up: forward; the screenshot is taken while walking (the live, moving view).
    const start=walk.feet,x=padBox.x+padBox.width/2,y=padBox.y+padBox.height/2;
    await page.mouse.move(x,y);await page.mouse.down();await page.mouse.move(x,y-60,{steps:3});await page.waitForTimeout(1200);
    await page.locator('#cwViewer').screenshot({path:path.join(output,'approved-393-walk-moving.png')});
    await page.waitForTimeout(600);await page.mouse.up();await rest(page);
    walk=(await approved(page)).walk;assert.ok(walk.feet[2]-start[2]>.8&&Math.abs(walk.yaw-yaw)<1e-6,'the pad pushed up walks forward: '+start+' -> '+walk.feet);
    // Right: turns, smoothly, in place.
    const there=walk.feet;await pad(page,60,0,900);await rest(page);walk=(await approved(page)).walk;
    assert.ok(walk.yaw<yaw-.3&&Math.hypot(walk.feet[0]-there[0],walk.feet[2]-there[2])<.2,'the pad pushed right turns right in place: '+walk.yaw);
    await refineState(page,['converged']);
    await page.locator('#cwViewer').screenshot({path:path.join(output,'approved-393-walk-converged.png')});
    // Through the house to the courtyard pool: the water stops the walker at its edge.
    await page.getByRole('button',{name:'إنهاء التجول',exact:true}).click();await page.getByRole('button',{name:'تجوّل',exact:true}).click();
    await holdUntil(page,'KeyW',state=>state.walk.feet[2]>15.5,40000);await page.keyboard.down('KeyW');await page.waitForTimeout(2500);await page.keyboard.up('KeyW');await rest(page);
    // The water starts at the model's own 16.2 m, stored as a 32-bit float (16.2000008); a point
    // on that edge already counts as water (groundUnder), so the walker stays short of it.
    walk=(await approved(page)).walk;assert.ok(walk.feet[2]>=15.5&&walk.feet[2]<Math.fround(16.2),'the walker reaches the courtyard and stops on the pool\'s edge, not in the water: '+walk.feet);
    assert.equal((await approved(page)).presentation.realism.light,'sky','in the open courtyard: the sky\'s light');
    sameModel(await approved(page));
    evidence.measurements.push({viewport,tier:'medium',first_view_ms:Math.round(firstMs)});
    assert.equal(await page.evaluate(()=>document.querySelector('#designWorkspace').scrollWidth>innerWidth),false,'nothing overflows the phone');
    await page.evaluate(()=>window.dispose());assert.deepEqual(errors,[]);await context.close();
    console.log('PASS: phone: input stops the refinement at once; one thumb walks, turns and taps to walk; the pool is not walked on');
  }

  // C. The designer's model on a phone: planted lawns, green trees, walls that stop, a ceiling, the still's name.
  {
    const {context,page,errors}=await open(browser,{width:393,height:852});
    const model=await page.evaluate(async()=>{
      const THREE=await import('three'),{GLTFExporter}=await import('three/addons/exporters/GLTFExporter.js');
      const scene=new THREE.Scene(),mat=(name,color)=>{const m=new THREE.MeshStandardMaterial({color});m.name=name;return m;};
      const add=(parent,name,geometry,material,x,y,z)=>{const mesh=new THREE.Mesh(geometry,material);mesh.name=name;mesh.position.set(x,y,z);parent.add(mesh);};
      const L0=new THREE.Group();L0.name='L0';scene.add(L0);
      add(scene,'SITE_ground',new THREE.BoxGeometry(40,.1,40),mat('ground',0xd8ceb6),10,-.05,10);
      add(L0,'L0_slab',new THREE.BoxGeometry(20,.2,12),mat('slab',0xbdb8ae),10,.1,6);
      const wall=mat('wall_ext',0xd6d2ca);add(L0,'L0_wall_ext',new THREE.BoxGeometry(20,3,.25),wall,10,1.7,0);add(L0,'L0_wall_ext_s',new THREE.BoxGeometry(20,3,.25),wall,10,1.7,12);
      add(scene,'SITE_garden',new THREE.BoxGeometry(14,.06,6),mat('garden',0xa9c79a),10,.03,18);
      // The designer's tree: a beige crown and trunk (as the pilot model delivered them).
      add(scene,'SITE_tree_trunk',new THREE.CylinderGeometry(.15,.2,3,6),mat('tree_trunk',0xcdbb98),2,1.5,18);
      add(scene,'SITE_tree',new THREE.IcosahedronGeometry(1.4,0),mat('tree',0xcdbb98),2,3.6,18);
      const cam=new THREE.PerspectiveCamera(60,1.5,.1,500);cam.name='CAM_02_الصالة';cam.position.set(10,1.8,8);cam.lookAt(10,1.8,0);scene.add(cam);
      let meshes=0,triangles=0;scene.traverse(o=>{if(o.isMesh){meshes++;triangles+=(o.geometry.index?.count||o.geometry.attributes.position.count)/3;}});
      const glb=new Uint8Array(await new GLTFExporter().parseAsync(scene,{binary:true}));
      const {showDesignerModel}=await import('/app/ui/approved-viewer.mjs');
      window.dispose=await showDesignerModel(document.getElementById('cwViewer'),glb,{quality:'medium',refine:{samples:4,seconds:400},still:{samples:3,seconds:60,maxSide:320},onFailure:m=>{window.failure=m;}});
      return {meshes,triangles};
    });
    await page.waitForFunction(()=>document.getElementById('cwViewer').acsDesignerViewer.inspect().landscape.shown,null,{timeout:120000});
    let state=await designer(page);assert.deepEqual(state.model,model,'the designer model as delivered, no planting in it');
    assert.ok(state.realism.kinds.foliage>0&&state.realism.kinds.bark>0,'the beige tree reads as foliage and bark: '+JSON.stringify(state.realism.kinds));
    assert.ok(state.landscape.cover>20&&state.landscape.shrubs>0&&state.landscape.gardens===1,'the lawn is planted: '+JSON.stringify(state.landscape));
    await refineState(page,['converged'],'acsDesignerViewer');
    await page.locator('#cwViewer').screenshot({path:path.join(output,'designer-393-converged.png')});
    await page.locator('button',{hasText:'تجوّل بالداخل'}).click();state=await designer(page);
    assert.equal(state.walking,true);assert.equal(state.ceiling,true,'inside a storey without a roof, a ceiling over the walker');assert.equal(state.landscape.collision,true);
    await seesCeiling(page,'walking in a roofless designer storey');
    const settledRatio=state.realism.pixelRatio;
    await page.keyboard.down('KeyW');
    // A software renderer is a slow device: a moving frame is the preview, the planting in it.
    await page.waitForFunction(()=>document.getElementById('cwViewer').acsDesignerViewer.inspect().lastFrame?.mode==='motion-preview',null,{timeout:20000}).catch(()=>{});
    const moving=(await designer(page)).lastFrame,light=await meanLight(page,page.locator('#cwViewer canvas'));
    assert.ok(moving.mode==='motion-preview'&&moving.planting===true&&moving.pixelRatio<settledRatio,'a moving designer frame is previewed, planting kept: '+JSON.stringify(moving));
    assert.ok(light>40,'and is not black: '+light);
    await page.waitForTimeout(4200);await page.keyboard.up('KeyW');
    await page.waitForFunction(()=>!document.getElementById('cwViewer').acsDesignerViewer.inspect().walk.moving,null,{timeout:30000});
    state=await designer(page);assert.ok(state.walk.feet[2]>.125+.15&&state.walk.feet[2]<7,'the wall stops the walker before it: '+state.walk.feet);
    assert.ok(state.previewFrames>0&&state.lastFrame.mode==='settled'&&state.lastFrame.pixelRatio===settledRatio,'at rest, the full frame again: '+JSON.stringify(state.lastFrame));
    await page.locator('button',{hasText:'إنهاء التجول'}).click();state=await designer(page);assert.equal(state.ceiling,false,'outside, the storey is as the designer drew it');
    // The designer's own camera inside the room: a ceiling too.
    await page.locator('button',{hasText:'الصالة'}).click();state=await designer(page);assert.equal(state.ceiling,true,'the designer\'s inside camera sees a ceiling');
    await seesCeiling(page,'the designer\'s living-room camera');
    await page.locator('#cwViewer').screenshot({path:path.join(output,'designer-393-inside-ceiling.png')});
    await page.locator('button',{hasText:'المنظر العام'}).click();
    // «لقطة عالية الجودة» names itself, never as the AI photoreal image.
    await page.locator('button',{hasText:'لقطة عالية الجودة'}).click();
    await page.waitForSelector('[data-acs-still-state="done"]',{timeout:180000});
    const text=await page.locator('.acs-still').textContent();
    assert.ok(text.includes('اللقطة عالية الجودة جاهزة')&&!text.includes('الصورة الواقعية'),'the still names itself: '+text);
    // Round 5: the still was saved «acs-لقطة.png» (on this desktop Linux runner, «download»):
    // it is named as every saved file is (ui/file-names.mjs); the workspace adds the project
    // and version («ACS-<project>-V1-designer-snapshot.png»), here none is known.
    const [still]=await Promise.all([page.waitForEvent('download'),page.locator('.acs-still button',{hasText:'حفظ الصورة'}).click()]);
    assert.equal(still.suggestedFilename(),'ACS-snapshot.png','the still, named as every saved file is');
    assert.equal(await still.failure(),null);
    await page.locator('.acs-still button',{hasText:'إغلاق'}).click();
    assert.deepEqual((await designer(page)).model,model);
    await page.evaluate(()=>window.dispose());assert.deepEqual(errors,[]);await context.close();
    console.log('PASS: designer: lawns planted, a beige tree green, walls stop a walker, a ceiling inside a roofless storey, the still named apart from the AI image');
  }
  // D. An approved file without a roof: inside (the interior view, a walk) a neutral
  // ceiling over the rooms; outside none, and the roof is still reported as not in the file.
  {
    const dir=path.join(output,'approved');fs.mkdirSync(dir,{recursive:true});
    execFileSync(process.env.PYTHON||'python',['tests/remediation/approved_viewer_fixtures.py',dir],{cwd:ROOT,stdio:'inherit'});
    const roofless=JSON.parse(fs.readFileSync(path.join(dir,'fixtures.json'),'utf8')).find(row=>!row.canonical_roof);
    assert.ok(roofless,'a fixture without a canonical roof');
    const {context,page,errors}=await open(browser,{width:1440,height:900});
    await page.evaluate(async({bytes,revision})=>{const {showApprovedGLTF}=await import('/app/ui/approved-viewer.mjs');window.dispose=await showApprovedGLTF(document.getElementById('cwViewer'),new Uint8Array(bytes),revision,{onFailure:m=>{window.failure=m;}});},{bytes:[...fs.readFileSync(path.join(dir,roofless.gltf))],revision:roofless.revision});
    await settle(page);let state=await approved(page);
    assert.equal(state.presentation.roofShown,false);assert.ok(!state.presentation.ceilingShown,'no ceiling from outside');
    await page.locator('[data-view="interior"]').click();await settle(page);state=await approved(page);
    assert.equal(state.presentation.ceilingShown,true,'inside a room of a roofless file, a ceiling over it');assert.equal(state.presentation.roofShown,false,'and the roof is still not claimed');
    await seesCeiling(page,'the interior view of a roofless file');
    // One storey chosen: its rooms keep their ceiling.
    await page.locator('select[aria-label="الدور المعروض في المجسّم"]').selectOption({index:1});await settle(page);
    await page.locator('[data-view="interior"]').click();await settle(page);assert.equal((await approved(page)).presentation.ceilingShown,true,'a chosen storey keeps its ceiling');await seesCeiling(page,'the interior view of one storey');
    assert.equal(state.modelHash,roofless.model_hash);
    await page.locator('#cwViewer').screenshot({path:path.join(output,'approved-roofless-interior-ceiling.png')});
    assert.ok((await page.locator('.av-evidence').textContent()).includes('سقفٌ محايد'),'the ceiling is disclosed');
    await page.locator('[data-view="aerial"]').click();await settle(page);assert.ok(!(await approved(page)).presentation.ceilingShown,'and gone from above');
    await page.evaluate(()=>window.dispose());assert.deepEqual(errors,[]);await context.close();
    console.log('PASS: a roofless approved file gets a neutral ceiling inside only, the roof still reported as absent');
  }
  // E. The owner's approved villa (QA run 4), on the economy tier of a software renderer.
  {
    assert.ok(owner,'the owner villa fixture');
    const site=owner.projections[0].site.features,rect=id=>{const [x,z,w,d]=site.find(f=>f.id===id).rect;return [x,z,x+w,z+d];};
    const ENTRANCE=[9.6,20.5,11.95,22.95],DOOR=[10.1,11.5],beds=site.filter(f=>f.kind==='green').map(f=>[f.rect[0],f.rect[1],f.rect[0]+f.rect[2],f.rect[1]+f.rect[3]]);
    const inside=([x,z],[x0,z0,x1,z1],m=0)=>x>x0-m&&x<x1+m&&z>z0-m&&z<z1+m;
    const viewport={width:1280,height:800},{context,page,errors}=await open(browser,viewport);
    await showApproved(page,{},owner);await settle(page);await planted(page);
    let state=await approved(page);assert.equal(state.modelHash,owner.model_hash);assert.equal(state.presentation.realism.tier,'low','a software renderer: the economy tier');
    // «حدود العرض» says what this tier does: no refinement at rest; a higher tier, the refinement.
    const refineNote=()=>page.locator('[data-acs-refine-note]').textContent();
    let text=await refineNote();assert.ok(text.includes('بالجودة الاقتصادية')&&!text.includes('تتحسّن الصورة'),'the economy tier promises no refinement: '+text);
    await page.locator('.av-more summary').click();const quality=page.locator('.av-more-body button',{hasText:'الجودة:'});
    await quality.click();assert.ok((await refineNote()).includes('تتحسّن الصورة'),'a higher tier: the refinement at rest');
    await quality.click();await quality.click();assert.equal((await approved(page)).presentation.realism.tier,'low');assert.ok((await refineNote()).includes('بالجودة الاقتصادية'));
    await page.locator('.av-more summary').click();
    // From above: the whole plot, its parking bays and the entrance path in the frame.
    await page.locator('[data-view="aerial"]').click();await settle(page);state=await approved(page);
    const corners=['parking_1','parking_2','entry_path','front_strip'].flatMap(id=>{const [x0,z0,x1,z1]=rect(id);return [[x0,0,z0],[x1,0,z0],[x0,0,z1],[x1,0,z1]];});
    const seen=await ndc(page,state,corners);
    assert.ok(seen.every(([x,y,z])=>Math.abs(x)<=1&&Math.abs(y)<=1&&z<1),'the top view holds the parking and the paths: '+JSON.stringify(seen.map(p=>p.map(v=>+v.toFixed(2)))));
    await page.locator('#cwViewer').screenshot({path:path.join(output,'owner-1280-aerial.png')});
    // The walk starts before the entrance door (set back 2.25 m behind the majlis), facing it, off the planters.
    await page.locator('#cwViewer canvas').scrollIntoViewIfNeeded();
    await page.getByRole('button',{name:'تجوّل',exact:true}).click();state=await approved(page);let walk=state.walk;
    assert.equal(state.presentation.walkDoor,'DOOR|F0|level_0_entrance_1|3','the entrance room\'s outside door');
    assert.ok(walk.feet[0]>DOOR[0]&&walk.feet[0]<DOOR[1]&&walk.feet[2]>ENTRANCE[3]+1&&walk.feet[2]<ENTRANCE[3]+4,'in front of the entrance door: '+walk.feet);
    assert.ok(!beds.some(bed=>inside([walk.feet[0],walk.feet[2]],bed,.25)),'not in a planter');assert.ok(Math.abs(walk.yaw)<.01,'facing the door (north): '+walk.yaw);
    await page.locator('#cwViewer').screenshot({path:path.join(output,'owner-1280-walk-start.png')});
    // A tap on the floor just inside, behind the leaf standing open, walks there: leaves are looked through.
    assert.ok(state.presentation.doorsOpen>0,'the doors stand open while walking');
    // (11.7, 21.7): seen through the opening past the leaf hinged at its east jamb.
    let [tx,ty]=await screenOf(page,state,[11.7,21.7]);await page.mouse.click(tx,ty);await page.waitForTimeout(150);
    assert.ok((await approved(page)).walk.target,'a tap on the floor behind a door leaf finds the floor');
    await page.getByRole('button',{name:'إنهاء التجول',exact:true}).click();assert.equal((await approved(page)).presentation.doorsOpen,0,'the doors closed again after the walk');
    // W from the start walks in through the door: the first look past the door line finds
    // the walker in the entrance room (on a slow machine perhaps through it, straight on).
    await page.getByRole('button',{name:'تجوّل',exact:true}).click();
    let entered=null;assert.ok(await holdUntil(page,'KeyW',row=>(entered=row.walk.feet)[2]<ENTRANCE[3]-.3),'W walks in through the entrance door');
    assert.ok(entered[0]>ENTRANCE[0]+.3&&entered[0]<ENTRANCE[2]-.3&&entered[2]>16.5,'W from the start enters the entrance room: '+entered);
    await rest(page);
    // A moving frame (a preview here) keeps the planting.
    await page.keyboard.down('KeyW');
    await page.waitForFunction(()=>document.getElementById('cwViewer').acsViewer.lastFrame?.mode==='motion-preview',null,{timeout:20000}).catch(()=>{});
    state=await approved(page);const light=await meanLight(page,page.locator('#cwViewer canvas'));
    assert.ok(state.lastFrame.mode==='motion-preview'&&state.lastFrame.planting===true,'a moving walk frame on the software tier keeps the planting: '+JSON.stringify(state.lastFrame));assert.ok(light>40,'and is not black: '+light);
    await page.locator('#cwViewer').screenshot({path:path.join(output,'owner-1280-walk-moving.png')});
    await page.keyboard.up('KeyW');await rest(page);
    // A tap on open floor is reached: the entrance room's floor ahead, the way past it open.
    await page.getByRole('button',{name:'إنهاء التجول',exact:true}).click();await page.getByRole('button',{name:'تجوّل',exact:true}).click();state=await approved(page);
    [tx,ty]=await screenOf(page,state,[10.8,21.95]);await page.mouse.click(tx,ty);await page.waitForTimeout(150);
    const goal=(await approved(page)).walk.target;assert.ok(goal&&Math.hypot(goal[0]-10.8,goal[1]-21.95)<.25,'the open floor tapped is the goal, not pulled back: '+goal);
    await rest(page);walk=(await approved(page)).walk;
    assert.ok(Math.hypot(walk.feet[0]-goal[0],walk.feet[2]-goal[1])<.35,'and the walk gets there: '+walk.feet);
    // In the dining room, facing its blank east wall: a tap 0.4 m before it stops about 1.2 m short.
    assert.ok(await holdUntil(page,'KeyW',row=>row.walk.feet[2]<19.6),'on into the dining room');await rest(page);
    const east=await face(page,-1.45);assert.ok(east<-1.15&&east>-1.75,'turned towards its east wall: '+east);
    state=await approved(page);const from=state.walk.feet;
    // The floor 0.4 m before the wall's face (x 16.3), mid-room.
    [tx,ty]=await screenOf(page,state,[15.9,18.5]);await page.mouse.click(tx,ty);await page.waitForTimeout(150);
    const short=(await approved(page)).walk.target;assert.ok(short&&16.3-short[0]>1.1,'the goal is set short of the wall: '+short);
    await rest(page);walk=(await approved(page)).walk;
    assert.ok(walk.feet[0]-from[0]>2&&16.3-walk.feet[0]>=1.05&&16.3-walk.feet[0]<1.8,'the walk stops about 1.2 m short of the wall: '+walk.feet+' (wall face at x 16.3)');
    await page.locator('#cwViewer').screenshot({path:path.join(output,'owner-1280-tap-by-wall.png')});
    await page.evaluate(()=>window.dispose());assert.deepEqual(errors,[]);await context.close();
  }
  // E2. The owner villa on a phone: the interior's ceiling light, and the walk's advice.
  {
    const {context,page,errors}=await open(browser,{width:393,height:852},{hasTouch:true,isMobile:true,deviceScaleFactor:1});
    await showApproved(page,{},owner);await settle(page);
    await page.locator('[data-view="interior"]').click();await settle(page);let state=await approved(page);
    const lamp=state.lightFixture,[min,max]=lamp.box,{s,l}=await page.evaluate(async([c])=>{const THREE=await import('three'),out={};new THREE.Color(c).getHSL(out,THREE.SRGBColorSpace);return out;},[lamp.color]);
    assert.ok(lamp.count===26&&lamp.realism==='light_fixture'&&l>.9&&s<.35&&lamp.glow>=.8,'a ceiling light is a white, lit fitting: '+JSON.stringify(lamp));
    assert.ok(max[1]-min[1]<=.07&&Math.min(max[0]-min[0],max[2]-min[2])>=.25&&max[1]>=3-.06&&max[1]<=3,'lying flat, flush under the 3 m ceiling: '+JSON.stringify(lamp.box));
    // As the owner sees it: the living room's light (its middle, under the ceiling) is near white, not olive.
    const [[x,y,z]]=await ndc(page,state,[[9.5,min[1]-.001,12.9]]);
    assert.ok(Math.abs(x)<.9&&Math.abs(y)<.9&&z<1,'the living room light is in the interior view: '+[x,y]);
    const pixel=await page.evaluate(([x,y])=>document.getElementById('cwViewer').acsStill(1,canvas=>{
      const copy=document.createElement('canvas');copy.width=canvas.width;copy.height=canvas.height;const g=copy.getContext('2d');g.drawImage(canvas,0,0);
      const d=g.getImageData(Math.round((x+1)/2*canvas.width)-1,Math.round((1-y)/2*canvas.height)-1,3,3).data;const c=[0,0,0];for(let i=0;i<d.length;i+=4)for(let k=0;k<3;k++)c[k]+=d[i+k]/9;return c.map(Math.round);}),[x,y]);
    assert.ok(Math.min(...pixel)>=200&&Math.max(...pixel)-Math.min(...pixel)<=30,'the fitting reads white: '+pixel);
    await page.locator('.av-stage').screenshot({path:path.join(output,'owner-393-interior-light.png')});
    await page.locator('[data-view="exterior"]').click();await settle(page);
    await page.getByRole('button',{name:'تجوّل',exact:true}).click();state=await approved(page);
    assert.equal(state.walk.hint.device,'touch');assert.ok(state.walk.hint.shown&&!/WASD|الحاسب/.test(state.walk.hint.text),'a phone is told about the pad and a tap only: '+state.walk.hint.text);
    await page.locator('.av-stage').screenshot({path:path.join(output,'owner-393-walk-advice.png')});
    await page.locator('.cw-walk-hint button').tap();assert.equal((await approved(page)).walk.hint.shown,false,'✕ hides it');
    await page.evaluate(()=>window.dispose());assert.deepEqual(errors,[]);await context.close();
    console.log('PASS: owner villa: the walk starts before the set-back entrance door and W walks in; moving frames keep the planting; doors open while walking and taps look through them; a tap by a wall stops 1.2 m short; the top view holds the parking and paths; the tier note and the advice fit; a ceiling light is a flush white fitting');
  }
  // F. The designer's top camera frames the whole site, not the building alone.
  {
    const {context,page,errors}=await open(browser,{width:393,height:852});
    await page.evaluate(async()=>{
      const THREE=await import('three'),{GLTFExporter}=await import('three/addons/exporters/GLTFExporter.js');
      const scene=new THREE.Scene(),mat=(name,color)=>{const m=new THREE.MeshStandardMaterial({color});m.name=name;return m;};
      const add=(parent,name,geometry,material,x,y,z)=>{const mesh=new THREE.Mesh(geometry,material);mesh.name=name;mesh.position.set(x,y,z);parent.add(mesh);};
      const L0=new THREE.Group();L0.name='L0';scene.add(L0);
      add(scene,'SITE_ground',new THREE.BoxGeometry(30,.1,30),mat('ground',0xd8ceb6),15,-.05,15);
      add(L0,'L0_slab',new THREE.BoxGeometry(12,.2,10),mat('slab',0xbdb8ae),12,.1,10);add(L0,'L0_wall_ext',new THREE.BoxGeometry(12,3,.25),mat('wall_ext',0xd6d2ca),12,1.7,5);
      add(scene,'SITE_parking',new THREE.BoxGeometry(6,.05,5),mat('parking',0x444444),25,.03,26);
      // The designer's top camera sees the building only.
      const top=new THREE.PerspectiveCamera(50,1.5,.1,500);top.name='CAM_01_من أعلى';top.position.set(12,16,10);top.lookAt(12,0,9.99);scene.add(top);
      const glb=new Uint8Array(await new GLTFExporter().parseAsync(scene,{binary:true}));
      const {showDesignerModel}=await import('/app/ui/approved-viewer.mjs');
      window.dispose=await showDesignerModel(document.getElementById('cwViewer'),glb,{quality:'low',onFailure:m=>{window.failure=m;}});
    });
    await page.locator('button',{hasText:'من أعلى'}).click();const state=await designer(page);
    const seen=await ndc(page,state,[[22,0,23.5],[28,0,23.5],[22,0,28.5],[28,0,28.5]]);
    assert.ok(seen.every(([x,y,z])=>Math.abs(x)<=1&&Math.abs(y)<=1&&z<1),'the designer\'s top view holds the parking at the plot\'s corner: '+JSON.stringify(seen.map(p=>p.map(v=>+v.toFixed(2)))));
    await page.locator('#cwViewer').screenshot({path:path.join(output,'designer-393-top.png')});
    await page.evaluate(()=>window.dispose());assert.deepEqual(errors,[]);await context.close();
    console.log('PASS: the designer\'s top camera frames the whole site');
  }
  fs.writeFileSync(path.join(output,'navreal-evidence.json'),JSON.stringify(evidence,null,2));
  console.log('NAVIGABLE REALISM BROWSER: all passed. Evidence: '+output);
}catch(error){console.error(error);process.exitCode=1;}finally{await browser?.close();}})();
