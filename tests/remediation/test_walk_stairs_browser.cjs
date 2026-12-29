'use strict';
// «في التجول ما يطلع الدرج» (owner 2026-12-02): in each of the three walks a walker
// on the ground floor walks onto a real villa's stair, climbs it riser by riser, arrives
// on the floor above through the slab opening, walks there and comes back down; walls
// still stop it, the eye rests 1.6 m above the tread, and the stair is seen from the
// foot of the climb (no ceiling over the stairwell).
//   A. The approved model's «تجوّل»: the ACS Designer's pilot villa
//      (fixtures/designer/villa_pilot.building) approved and compiled; keys, the pad and
//      a tap on a tread.
//   B. The designer model's «تجوّل بالداخل»: the designer's own model.glb of the launch
//      QA villa (fixtures/designer/villa_launch_model.glb), from its «صالة التوزيع» camera.
//   C. The visitor example's «🚶 مشي»: the shipped apartment example and its shared stair.
//   D. The designer model as the drawing kit draws it (fixtures/designer/villa_kit.building):
//      owner 2026-12-10 (IMG_7902) «في الدرج طلعت بالتجول ما اقدر ادخل الدور الاول مافيه مسار».
//      As saved before the kit's version 2 (the whole stair room open above) the viewer lays
//      the floor the stair arrives on; as the kit draws it now, the slab is that floor.
//   E. A draft with a basement (fixtures/viewer/office_basement.json) in the studio: from the ground
//      floor its stair is seen going down, and is walked down to the basement and back up (29 Dec
//      2026: the ground under the building was laid over it).
// Walking counts time, not frames (a software renderer draws a few frames a second):
// every wait is for a place or a height, within a time limit.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process'),PW=require('../../tools/pw_chromium.js');
const L=require('./lib_guest_browser.cjs');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const output=path.resolve(process.env.ACS_WALK_STAIRS_OUTPUT||path.join(os.tmpdir(),'acs-walk-stairs'));
fs.rmSync(output,{recursive:true,force:true});fs.mkdirSync(output,{recursive:true});
execFileSync(process.env.PYTHON||'python',['tests/remediation/walk_stairs_fixture.py',output],{cwd:ROOT,stdio:'inherit'});
const fixture=JSON.parse(fs.readFileSync(path.join(output,'walk-stairs-fixture.json'),'utf8'));
const approvedBytes=fs.readFileSync(path.join(output,fixture.gltf));
const decoded=JSON.parse(execFileSync('node',['tests/remediation/stairs_gltf_reader.mjs',path.join(output,fixture.gltf)],{cwd:ROOT,encoding:'utf8',maxBuffer:1<<28}));
const parts=decoded.meshes.map(mesh=>({name:mesh.name,min:[0,1,2].map(k=>Math.min(...mesh.vertices.map(v=>v[k]))),max:[0,1,2].map(k=>Math.max(...mesh.vertices.map(v=>v[k])))}));
const part=name=>{const found=parts.find(p=>p.name===name);assert.ok(found,'the approved villa has '+name);return found;};
const topOf=p=>[(p.min[0]+p.max[0])/2,p.max[1],(p.min[2]+p.max[2])/2];
const STAIR='OBJ|F0|stair_1_l0|stair_room|',stairParts=parts.filter(p=>p.name.startsWith(STAIR));
// The second flight's top tread, by name: the stair drawn is the comfortable one only when it
// leaves the 0.85 m floor landing, else the code stair, so the tread count is the model's (FE-1).
const lastTreadB=stairParts.map(p=>p.name).filter(n=>/\|flight_b_\d+$/.test(n)).sort().at(-1);
const landingTop=part(STAIR+'half_landing').max[1],upperFloor=part('FLOOR|F1|slab|4').max[1];
const walls=parts.filter(p=>p.name.startsWith('WALL|'));
const tops=[0,upperFloor,...stairParts.map(p=>p.max[1])];
const designerGlb=fs.readFileSync(path.join(ROOT,'tests/remediation/fixtures/designer/villa_launch_model.glb'));
// D's two models of the tester's villa, with a camera in its stair room: as the kit draws it, and
// as it was saved before its version 2 (stair_openings then opened the whole stair room).
const kitSource=path.join(ROOT,'tests/remediation/fixtures/designer/villa_kit.building'),kitModels={};
for(const [name,old] of [['saved',true],['now',false]]){
  const file=path.join(output,'kit-'+name+'.glb');
  execFileSync(process.env.PYTHON||'python',['-c',['import json,sys',"sys.path.insert(0,sys.argv[1])",'import acs_designer_draw as K',
    "if sys.argv[4]=='1': K.stair_openings=lambda layout:[layout['room']]",
    "d=K.Design(json.load(open(sys.argv[2],encoding='utf-8')))","K.write_glb(d,K.build_model(d,['level_0_stairs_1']),sys.argv[3])"].join('\n'),
    ROOT,kitSource,file,old?'1':'0'],{cwd:ROOT,stdio:'inherit'});
  kitModels[name]=[...fs.readFileSync(file)];
}
const IMPORTMAP='{"imports":{"three":"/vendor/three@0.160.0/build/three.module.js","three/addons/":"/vendor/three@0.160.0/examples/jsm/"}}';
const html=`<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/app/styles/connected-workspace.css"><script type="importmap">${IMPORTMAP}</script></head><body><main id="designWorkspace"><div id="cwViewer"></div></main></body></html>`;
// ACS_WALK_STAIRS_ONLY=approved,designer,visitor,kit,basement runs some of the walks (all by default).
const only=new Set((process.env.ACS_WALK_STAIRS_ONLY||'approved,designer,visitor,kit,basement').split(','));
const evidence={owner_words:'في التجول ما يطلع الدرج',walks:{}};
async function viewerPage(browser,host){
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
  return {context,page,errors};
}
// Hold a key until the walk's state passes test (or the limit), sampling it on the way.
async function hold(page,read,key,test,samples,limit=60000){
  const start=Date.now();await page.keyboard.down(key);
  try{while(Date.now()-start<limit){const state=await read();samples.push(state);if(test(state))return state;await page.waitForTimeout(100);}
    assert.fail(key+' did not get the walker there in '+limit/1000+' s: '+JSON.stringify(samples.at(-1)));}
  finally{await page.keyboard.up(key);}
}
// Step to a place on one axis (0: x, 2: z) within a tolerance, with short presses measured at
// rest: a loaded machine's late key-up never overshoots a doorway or a flight.
async function nudge(page,read,settle,axis,target,tolerance,plusKey,minusKey,samples,msPerMetre=220,minMs=20){
  for(let k=0;k<40;k++){
    const state=await settle();samples.push(state);const d=target-state.feet[axis];if(Math.abs(d)<=tolerance)return state;
    const key=d>0?plusKey:minusKey;await page.keyboard.down(key);await page.waitForTimeout(Math.min(900,minMs+Math.abs(d)*msPerMetre));await page.keyboard.up(key);
  }
  assert.fail('could not step to '+target+' on axis '+axis+': '+JSON.stringify(samples.slice(-6).map(s=>s.feet)));
}
// Look round to a heading by dragging the view (0.0055 rad a pixel in both viewers).
async function turnTo(page,canvas,readYaw,yaw){
  for(let k=0;k<5;k++){
    const d=((yaw-await readYaw()+Math.PI)%(2*Math.PI)+2*Math.PI)%(2*Math.PI)-Math.PI;if(Math.abs(d)<.01)return;
    const box=await page.locator(canvas).boundingBox(),x=box.x+box.width/2,y=box.y+box.height/2,dx=Math.max(-480,Math.min(480,-d/.0055));
    await page.mouse.move(x,y);await page.mouse.down();await page.mouse.move(x+dx/2,y,{steps:4});await page.mouse.move(x+dx,y,{steps:4});await page.mouse.up();await page.waitForTimeout(150);
  }
  assert.fail('could not turn to '+yaw);
}
const near=(a,b,tolerance,what)=>assert.ok(Math.abs(a-b)<=tolerance,what+': '+a+' (expected '+b+' within '+tolerance+')');
// No sampled position stands in a wall that stands across the walker's body (feet+0.3 to feet+1.75).
function noWallCrossed(samples,boxes,what){
  for(const s of samples){const [x,,z]=s.feet,f=s.floor;
    const inside=boxes.find(b=>b.max[1]>f+.3&&b.min[1]<f+1.75&&x>b.min[0]-.2&&x<b.max[0]+.2&&z>b.min[2]-.2&&z<b.max[2]+.2);
    assert.ok(!inside,what+': the walker stood in '+inside?.name+' at '+s.feet);}
}

(async()=>{let browser;try{
  browser=await PW.launch({headless:true,args:['--no-sandbox','--enable-unsafe-swiftshader']});

  // ---------------------------------------------------------------- A. approved
  if(only.has('approved')){
    const {context,page,errors}=await viewerPage(browser,'walk-stairs.test');
    await page.evaluate(async({bytes,revision})=>{const {showApprovedGLTF}=await import('/app/ui/approved-viewer.mjs');window.disposeFixture=await showApprovedGLTF(document.querySelector('#cwViewer'),new Uint8Array(bytes),revision,{});},{bytes:[...approvedBytes],revision:fixture.revision});
    const inspect=()=>page.evaluate(()=>document.querySelector('#cwViewer').acsViewer.inspect());
    const settle=()=>page.waitForFunction(()=>!document.querySelector('#cwViewer').acsViewer.activeAnimation,null,{timeout:30000});
    const walk=async()=>{const s=await inspect();return {...s.walk,floor:s.walk?.floor??s.walk?.feet?.[1],camera:s.camera};};
    const rest=()=>page.waitForFunction(()=>{const w=document.querySelector('#cwViewer').acsViewer.inspect().walk;return w.active&&!w.moving;},null,{timeout:60000});
    const samples=[];
    // The owner's way into the stair room: choose a tread, «داخلي», then «تجوّل».
    await page.locator('select[aria-label="الدور المعروض في المجسّم"]').selectOption('0');await settle();
    await page.locator('[data-view="aerial"]').click();await settle();
    const screen=async(state,point,walking)=>{
      const [x,y,z]=await page.evaluate(async({state,point,walking})=>{const THREE=await import('three'),camera=new THREE.PerspectiveCamera(state.fov,state.aspect,.05,5000);camera.position.fromArray(state.camera);
        if(walking)camera.rotation.set(state.walk.pitch,state.walk.yaw,0,'YXZ');else camera.lookAt(new THREE.Vector3().fromArray(state.target));camera.updateMatrixWorld();return new THREE.Vector3(...point).project(camera).toArray();},{state,point,walking});
      assert.ok(Math.abs(x)<.95&&Math.abs(y)<.95&&z<1,'the point '+point+' is in the view');
      const box=await page.locator('#cwViewer canvas').boundingBox();return [box.x+(x+1)/2*box.width,box.y+(1-y)/2*box.height];};
    let [px,py]=await screen(await inspect(),topOf(part(STAIR+'flight_a_03')),false);await page.mouse.click(px,py);
    await page.waitForFunction(()=>document.querySelector('.av-inspector')?.textContent.includes('stair_room'),null,{timeout:10000});
    await page.locator('[data-view="interior"]').click();await settle();
    await page.getByRole('button',{name:'تجوّل',exact:true}).click();await rest();
    let w=await walk();samples.push(w);
    assert.equal(w.floor,0,'the walk starts on the ground floor: '+w.feet);
    assert.ok(w.feet[2]<part(STAIR+'flight_a_01').min[2]&&w.feet[0]>8.9&&w.feet[0]<11.3,'at the foot of the stair: '+w.feet);
    const footEye=w.camera;
    // A tap on a tread higher up walks up the flight to it.
    [px,py]=await screen(await inspect(),topOf(part(STAIR+'flight_a_07')),true);await page.mouse.click(px,py);
    await page.waitForFunction(()=>{const w=document.querySelector('#cwViewer').acsViewer.inspect().walk;return w.moving||w.target;},null,{timeout:10000});
    await rest();w=await walk();samples.push(w);
    assert.ok(w.floor>=part(STAIR+'flight_a_05').max[1]-.01,'a tap on a tread climbs the flight to it: '+w.floor);
    near(w.camera[1]-w.floor,1.6,.01,'the eye rests 1.6 m above the tread');
    assert.ok(tops.some(t=>Math.abs(t-w.floor)<.005),'standing on a tread top: '+w.floor);
    // The phone pad (pushed up) climbs on to the half landing.
    const pad=await page.locator('.cw-walk-pad').boundingBox(),cx=pad.x+pad.width/2,cy=pad.y+pad.height/2;
    await page.mouse.move(cx,cy);await page.mouse.down();await page.mouse.move(cx,cy-40,{steps:3});
    try{const start=Date.now();while(Date.now()-start<60000){w=await walk();samples.push(w);if(w.floor>landingTop-.01)break;await page.waitForTimeout(100);}}finally{await page.mouse.up();}
    await rest();w=await walk();samples.push(w);near(w.floor,landingTop,.05,'the pad climbs to the half landing');
    // The keys: across the landing, up the second flight and through the opening to the floor above.
    const yaw=async()=>(await inspect()).walk.yaw;
    await turnTo(page,'#cwViewer canvas',yaw,0);
    const at=async()=>{await rest();return walk();};
    await nudge(page,walk,at,0,10.75,.15,'KeyD','KeyA',samples);   // on to the second flight (10.15 to 11.30)
    await hold(page,walk,'KeyW',s=>s.floor>upperFloor-.2&&s.feet[2]<part(lastTreadB).min[2]-.2,samples);await rest();
    w=await walk();samples.push(w);near(w.feet[1],upperFloor,.05,'the feet arrive on the upper floor');near(w.camera[1]-w.feet[1],1.6,.01,'the eye 1.6 m above it');
    // The floor above is walked on: out through its stair room's door.
    await nudge(page,walk,at,0,10.1,.12,'KeyD','KeyA',samples);   // before the door (9.5 to 10.7)
    await hold(page,walk,'KeyW',s=>s.feet[2]<14.5,samples);await rest();
    w=await walk();samples.push(w);near(w.floor,upperFloor,.05,'walking on the upper floor');assert.ok(w.feet[2]<14.6,'out of the stair room: '+w.feet);
    // And back down: the second flight, the landing, the first flight, the ground floor.
    await turnTo(page,'#cwViewer canvas',yaw,Math.PI);
    await nudge(page,walk,at,2,15.56,.07,'KeyW','KeyS',samples);   // back on the landing, clear of the doorway (wall face + 0.28 = 15.38) and short of the stairwell (15.78)
    await nudge(page,walk,at,0,10.75,.15,'KeyA','KeyD',samples);
    await hold(page,walk,'KeyW',s=>s.floor<landingTop+.05,samples);await rest();
    w=await walk();samples.push(w);near(w.floor,landingTop,.05,'down the second flight to the landing');
    await turnTo(page,'#cwViewer canvas',yaw,0);
    await nudge(page,walk,at,0,9.45,.15,'KeyD','KeyA',samples);   // on to the first flight (8.90 to 10.05)
    await hold(page,walk,'KeyW',s=>s.floor<.01&&s.feet[2]<part(STAIR+'flight_a_01').min[2],samples);await rest();
    w=await walk();samples.push(w);near(w.feet[1],0,.05,'back down on the ground floor');near(w.camera[1],1.6,.01,'the eye 1.6 m above it');
    noWallCrossed(samples,walls,'approved walk');
    // Seen from the foot of the climb, while walking (its ceilings shown): every tread and the
    // landing, nothing over them (the ground floor's ceiling was laid over the stairwell and hid
    // the flight's top and the floor above).
    const seen=await page.evaluate(({targets,eye})=>{const v=document.querySelector('#cwViewer').acsViewer;return targets.map(([name,to])=>[name,v.sight(eye,to)]);},
      {eye:footEye,targets:stairParts.map(p=>[p.name,[(p.min[0]+p.max[0])/2,p.max[1]-.002,(p.min[2]+p.max[2])/2]])});
    for(const [name,first] of seen)assert.ok(first&&first.startsWith(STAIR),'from the foot of the stair '+name+' is seen, not hidden by '+first);
    assert.ok((await inspect()).presentation.ceilingShown,'with the walk\'s ceilings shown');
    for(const s of samples){assert.ok(tops.some(t=>Math.abs(t-s.floor)<.005),'always on a floor or a tread, never in the air: '+s.floor);
      assert.ok(Math.abs(s.camera[1]-s.feet[1]-1.6)<.01&&s.feet[1]>Math.min(...tops)-.01,'the eye stays 1.6 m above the (eased) feet');}
    assert.ok((await inspect()).presentation.walkStairParts>=stairParts.length,'the stair parts are walked on');
    assert.deepEqual(errors,[]);
    evidence.walks.approved={fixture:fixture.source,samples:samples.length,landing:landingTop,upper:upperFloor,longestFrameS:w.longestFrameS};
    await page.evaluate(()=>window.disposeFixture());await context.close();
    console.log('PASS A: the approved walk climbs the pilot villa\'s stair (tap, pad, keys) to the floor above and back down; the stair is seen from its foot');
  }

  // ---------------------------------------------------------------- B. designer
  if(only.has('designer')){
    const {context,page,errors}=await viewerPage(browser,'walk-stairs-designer.test');
    await page.evaluate(async glb=>{const {showDesignerModel}=await import('/app/ui/approved-viewer.mjs');window.disposeDesigner=await showDesignerModel(document.querySelector('#cwViewer'),new Uint8Array(glb),{});},[...designerGlb]);
    const inspect=()=>page.evaluate(()=>document.querySelector('#cwViewer').acsDesignerViewer.inspect());
    const walk=async()=>{const s=await inspect();return {...s.walk,floor:s.walk?.floor??s.walk?.feet?.[1],camera:s.camera};};
    const rest=()=>page.waitForFunction(()=>{const w=document.querySelector('#cwViewer').acsDesignerViewer.inspect().walk;return w&&!w.moving;},null,{timeout:60000});
    const yaw=async()=>(await inspect()).walk.yaw;
    // The designer's stair (one mesh), its treads read from the file itself.
    const treads=await page.evaluate(async glb=>{const THREE=await import('three'),{GLTFLoader}=await import('three/addons/loaders/GLTFLoader.js'),bytes=new Uint8Array(glb);
      const gltf=await new GLTFLoader().parseAsync(bytes.buffer,'');gltf.scene.updateMatrixWorld(true);let stair=null;gltf.scene.traverse(o=>{if(o.isMesh&&/stair/i.test(o.name))stair=o;});
      const p=stair.geometry.attributes.position,v=new THREE.Vector3(),out=[];for(let b=0;b*8<p.count;b++){const box=new THREE.Box3();for(let i=b*8;i<b*8+8&&i<p.count;i++)box.expandByPoint(v.fromBufferAttribute(p,i).applyMatrix4(stair.matrixWorld));out.push([box.min.toArray(),box.max.toArray()]);}
      return out;},[...designerGlb]);
    assert.ok(treads.length>=18,'the designer\'s stair: '+treads.length+' treads and a landing');
    assert.deepEqual((await inspect()).landscape.arrivals,[],'its stair arrives on its own floor: no floor is laid (walk D)');
    const landing=treads.find(([lo,hi])=>hi[0]-lo[0]>2),stairRoom={x0:15.9,x1:18.5,z0:13.7,z1:18.5},samples=[];
    await page.getByRole('button',{name:'صالة التوزيع'}).click();await page.waitForTimeout(200);
    await page.getByRole('button',{name:'تجوّل بالداخل'}).click();await rest();
    let w=await walk();samples.push(w);near(w.floor,0,.05,'the walk starts on the ground floor, at the hall camera');near(w.camera[0],15.2,.05,'from «صالة التوزيع»');
    const at=async()=>{await rest();return walk();};
    // Round 4 (L3-9): the eye keeps 60 cm back from a wall straight ahead, so the walker no longer
    // walks at the hall's wall to line up with the stair room's door: facing the door, it steps
    // sideways to its middle, then walks through it.
    await turnTo(page,'#cwViewer canvas',yaw,-Math.PI/2);await nudge(page,walk,at,2,14.25,.08,'KeyD','KeyA',samples);
    await nudge(page,walk,at,0,16.6,.15,'KeyW','KeyS',samples);   // through the door, before the first flight (16.00 to 17.15)
    await turnTo(page,'#cwViewer canvas',yaw,Math.PI);
    w=await walk();assert.ok(w.feet[0]>stairRoom.x0&&w.feet[2]<14.7,'in the stair room, at the foot of the stair: '+w.feet);
    // Seen from the foot: every tread, no ceiling over the stairwell.
    const seen=await page.evaluate(({targets})=>{const v=document.querySelector('#cwViewer').acsDesignerViewer,eye=v.inspect().camera;return targets.map(to=>v.sight(eye,to));},
      {targets:treads.map(([lo,hi])=>[(lo[0]+hi[0])/2,hi[1]-.002,(lo[2]+hi[2])/2])});
    seen.forEach((first,i)=>assert.ok(first&&/stair/i.test(first),'from the foot of the stair tread '+i+' is seen, not hidden by '+first));
    await hold(page,walk,'KeyW',s=>s.floor>landing[1][1]-.05,samples);await rest();
    w=await walk();samples.push(w);near(w.floor,landing[1][1],.05,'up the first flight to the landing');near(w.camera[1]-w.feet[1],1.6,.01,'the eye 1.6 m above it');
    await turnTo(page,'#cwViewer canvas',yaw,0);await nudge(page,walk,at,0,17.8,.15,'KeyD','KeyA',samples);   // the second flight (17.25 to 18.40)
    await hold(page,walk,'KeyW',s=>s.floor>3.1&&s.feet[2]<14.5,samples);await rest();
    w=await walk();samples.push(w);near(w.feet[1],3.2,.05,'the feet arrive on the first floor (+3.20)');
    await hold(page,walk,'KeyW',s=>s.feet[2]<12.8,samples);await rest();
    w=await walk();samples.push(w);near(w.floor,3.2,.05,'walking on the first floor');assert.ok(w.feet[2]<13.6,'out through the stair room door: '+w.feet);
    await turnTo(page,'#cwViewer canvas',yaw,Math.PI);await hold(page,walk,'KeyW',s=>s.floor<landing[1][1]+.05,samples);await rest();
    w=await walk();samples.push(w);near(w.floor,landing[1][1],.05,'back down the second flight');
    await nudge(page,walk,at,0,16.55,.15,'KeyA','KeyD',samples);
    await turnTo(page,'#cwViewer canvas',yaw,0);await hold(page,walk,'KeyW',s=>s.floor<.05&&s.feet[2]<14.6,samples);await rest();
    w=await walk();samples.push(w);near(w.feet[1],0,.05,'and down the first, on the ground floor');
    // Walls stop it: on the stair it never leaves the stair room, and the upper door is the way out.
    for(const s of samples)if(s.floor>.1&&s.floor<3.1)assert.ok(s.feet[0]>stairRoom.x0+.05&&s.feet[0]<stairRoom.x1-.05&&s.feet[2]>stairRoom.z0+.05&&s.feet[2]<stairRoom.z1-.05,'on the stair, inside the stair room: '+s.feet);
    for(const s of samples)if(s.feet[2]>13.5&&s.feet[2]<13.85)assert.ok(s.feet[0]>17.3&&s.feet[0]<18.3||s.feet[0]<15.9,'through the stair room\'s doors only: '+s.feet);
    for(const s of samples)assert.ok(Math.abs(s.camera[1]-s.feet[1]-1.6)<.01,'the eye stays 1.6 m above the feet');
    assert.deepEqual(errors,[]);
    evidence.walks.designer={fixture:'tests/remediation/fixtures/designer/villa_launch_model.glb',samples:samples.length,landing:landing[1][1]};
    await page.evaluate(()=>window.disposeDesigner());await context.close();
    console.log('PASS B: the designer walk climbs the launch villa\'s stair to the first floor and back down; the stair is seen from its foot');
  }

  // ---------------------------------------------------------------- C. visitor
  if(only.has('visitor')){
    const ORIGIN='https://acs-walk-stairs.test';
    const {context}=await L.guestContext(browser,L.SIZES[1],ORIGIN);const {page,errors}=await L.openGuest(context,ORIGIN);await L.showResidential(page);
    page.on('console',message=>{if(message.type()==='error')errors.push(message.text());});
    const samples=[];
    try{
    // The page's CSP allows no eval: each look into the live studio is its own function.
    const stair=await page.evaluate(async()=>{const live=await import('/app/ui/workspace-ui-wiring.js'),THREE=await import('three'),out=[];
      live.model.updateMatrixWorld(true);live.model.traverse(o=>{if(o.isMesh&&/^OBJ\|F0\|stair\|/.test(o.name)){const b=new THREE.Box3().setFromObject(o);out.push([o.name,b.min.toArray(),b.max.toArray()]);}});return out;});
    // Put on its feet there: it lands on the floor under that point (as after a flight with ▲ / ▼).
    const setWalk=(position,yaw)=>page.evaluate(async({position,yaw})=>{const live=await import('/app/ui/workspace-ui-wiring.js');
      if(position){live.camera.position.set(...position);live.walkState.feet=position[1]-live.walkState.eye;live.walkState.landed=false;}live.walkState.yaw=yaw;window.ACS.requestGuestRender();},{position,yaw});
    assert.ok(stair.length>=19,'the example\'s shared stair: '+stair.length+' parts');
    const first=stair.filter(([n])=>/f1_t\d+$/.test(n)),second=stair.filter(([n])=>/f2_t\d+$/.test(n)),mid=stair.find(([n])=>/mid_landing$/.test(n));
    const foot=first[0],x1=(foot[1][0]+foot[2][0])/2,x2=(second[0][1][0]+second[0][2][0])/2,landingY=mid[2][1];
    const read=()=>page.evaluate(async()=>{const live=await import('/app/ui/workspace-ui-wiring.js'),p=live.camera.position,floor=live.walkState.feet??p.y-live.walkState.eye;
      return {feet:[p.x,floor,p.z],floor,camera:p.toArray(),eye:live.walkState.eye,landed:live.walkState.landed};});
    const settleV=async()=>{let a=await read();for(let k=0;k<40;k++){await page.waitForTimeout(150);const b=await read();if(Math.hypot(b.camera[0]-a.camera[0],b.camera[1]-a.camera[1],b.camera[2]-a.camera[2])<.001)return b;a=b;}return a;};
    // The press itself is what is checked here; on a slow runner the page is still drawing long after it.
    await page.locator('#camBar button[data-view="walk"]').click({noWaitAfter:true});
    await page.waitForFunction(()=>document.getElementById('walkHUD').classList.contains('on'),null,{timeout:120000});
    // A slow pace (the walk's «السرعة» slider at 1 m/s; it starts at 1.6), so a short press is a short step.
    await page.evaluate(()=>{const speed=document.getElementById('optSpd');speed.value='1';speed.dispatchEvent(new Event('input',{bubbles:true}));});
    // A slow device walks as far for the same press: frames 400 ms apart, as on a software
    // renderer, and W held 0.7 s at 1 m/s from the walk's start outside the entrance. The walk
    // walked one 1/30 s step per press (1 cm) and lost the time a key was held between frames.
    // Then with each frame holding the page 1.5 s, so the key's «up» waits behind a frame
    // (CI 2026-12-03 walked 2.33 m: the time its handler ran, not the time the key went up).
    // How long the key was down is read from the page: it is 0.7 s only where the page answers the
    // press at once. On a slow runner the «down» itself waits behind a frame before the 0.7 s begin
    // (CI walked 2.77 m of a press that was that much longer), and it is what was held that is walked.
    await page.evaluate(()=>{window.__keys=[];for(const type of ['keydown','keyup'])addEventListener(type,e=>{if(/^Key[WS]$/.test(e.code)&&!e.repeat)window.__keys.push([type,e.timeStamp,performance.now()]);},true);});
    // And with the page busy 1.5 s before the walk's own step in the frame (late): the frame walks as
    // if the key were still down, and its «up» takes the walker back (CI 2026-12-24 walked 2.47 m).
    for(const [hold,late] of [[0,false],[1500,false],[1500,true]]){
      const before=await page.evaluate(async()=>{window.__keys.length=0;return (await import('/app/ui/workspace-ui-wiring.js')).camera.position.toArray();});
      await page.evaluate(([hold,late])=>{window.__raf=window.requestAnimationFrame;const busy=()=>{const end=performance.now()+hold;while(performance.now()<end){}};
        window.requestAnimationFrame=cb=>setTimeout(()=>window.__raf(t=>{if(late)busy();cb(t);if(!late)busy();}),400);},[hold,late]);
      try{await page.keyboard.down('KeyW');await page.waitForTimeout(700);await page.keyboard.up('KeyW');await page.waitForTimeout(1600+2*hold);}
      finally{await page.evaluate(()=>{window.requestAnimationFrame=window.__raf;});}
      await page.waitForTimeout(300);
      const after=await page.evaluate(async()=>(await import('/app/ui/workspace-ui-wiring.js')).camera.position.toArray());
      const walked=Math.hypot(after[0]-before[0],after[2]-before[2]),keys=await page.evaluate(()=>window.__keys),[down,up]=['keydown','keyup'].map(type=>keys.find(k=>k[0]===type));
      // from when the page saw it go down to when it went up; one frame walks at most 2 s
      const held=(up[1]>down[2]?up[1]-down[2]:up[1]-down[1])/1000;
      assert.ok(held>.3&&walked>Math.min(held,2)-.35&&walked<held+.35,'at 2.5 frames a second'+(hold?', each holding the page '+hold/1000+' s'+(late?' before the walk steps,':','):'')+' a press at 1 m/s walks the time it was held: '+walked.toFixed(3)+' m in '+held.toFixed(3)+' s');
    }
    // A second press while the first still glides, frames 400 ms apart holding the page 1.5 s: it walks
    // the time it was held, not also the time since the last frame before it (CI 2026-12-24 walked
    // 2.47 m for 0.7 s, a slow runner's walker being still at the end of its last step).
    {
      const before=await page.evaluate(async()=>{window.__keys.length=0;return (await import('/app/ui/workspace-ui-wiring.js')).camera.position.toArray();});
      await page.evaluate(()=>{window.__raf=window.requestAnimationFrame;
        window.requestAnimationFrame=cb=>setTimeout(()=>window.__raf(t=>{cb(t);const end=performance.now()+1500;while(performance.now()<end){}}),400);});
      try{for(let k=0;k<2;k++){await page.keyboard.down('KeyS');await page.waitForTimeout(500);await page.keyboard.up('KeyS');}await page.waitForTimeout(4600);}
      finally{await page.evaluate(()=>{window.requestAnimationFrame=window.__raf;});}
      await page.waitForTimeout(300);
      const after=await page.evaluate(async()=>(await import('/app/ui/workspace-ui-wiring.js')).camera.position.toArray()),keys=await page.evaluate(()=>window.__keys);
      const walked=Math.hypot(after[0]-before[0],after[2]-before[2]),held=[0,2].reduce((sum,k)=>sum+(keys[k+1][1]>keys[k][2]?keys[k+1][1]-keys[k][2]:keys[k+1][1]-keys[k][1])/1000,0);
      assert.equal(keys.length,4);assert.ok(walked<held+.5&&walked>Math.min(held,2)-.5,'two presses one after the other walk the time they were held: '+walked.toFixed(3)+' m in '+held.toFixed(3)+' s');
    }
    // The walk starts at the entrance (A-10), and the stair is behind a door. «الدرج» puts the walker at the
    // stair's foot, facing up it (owner 28 Dec 2026: «الدرج عند المشي في المجسم غير موجود»).
    const button=page.locator('#wStair');assert.ok(await button.isVisible(),'the walk offers the stair');assert.equal((await button.innerText()).trim(),'الدرج');
    const eyeAt=()=>page.evaluate(async()=>{const live=await import('/app/ui/workspace-ui-wiring.js');return {yaw:live.walkState.yaw,pitch:live.walkState.pitch};});
    await button.click();
    let w=await settleV();near(w.floor,.024,.03,'on the ground floor, at the foot of the stair');near(w.camera[1]-w.floor,1.6,.01,'the eye 1.6 m above it');
    near(w.camera[0],x1,.02,'on the middle of the first flight');assert.ok(w.camera[2]<foot[1][2]-.28&&w.camera[2]>foot[1][2]-1,'a step before its first tread: '+w.camera[2]);
    let look=await eyeAt();near(Math.cos(look.yaw-Math.PI),1,.001,'facing up it');assert.equal(look.pitch,0);
    // Space is «up» in the walk: after a click it is not another press of the button. A key on the button only presses it.
    assert.notEqual(await page.evaluate(()=>document.activeElement?.id),'wStair','a click leaves the button');
    await button.focus();await page.keyboard.press('Space');w=await settleV();near(w.floor,.024,.03,'Space on the button presses it');near(w.camera[1]-w.floor,1.6,.01,'and does not rise');
    assert.equal(await page.evaluate(()=>document.activeElement?.id),'wStair','a key keeps its focus');await button.evaluate(b=>b.blur());
    // Space went down in the walk and is let go on a button: the walk hears it, and he comes down again (he rose without end).
    // Software rendering takes seconds for one frame there, so it is waited for by time, not frame by frame, as long as the walk's other waits.
    const stood=w.camera,feet=()=>page.evaluate(async()=>(await import('/app/ui/workspace-ui-wiring.js')).walkState.feet),slow={timeout:120000,polling:200};
    const atRest=()=>page.waitForFunction(()=>!window.ACS.guestRenderStats().pending,null,slow);   // the walk draws only while it moves
    for(const id of ['wStair','wUp']){
      await page.keyboard.down('Space');await page.waitForFunction(async()=>(await import('/app/ui/workspace-ui-wiring.js')).walkState.feet>.3,null,slow);
      await page.locator('#'+id).focus();await page.keyboard.up('Space');await page.locator('#'+id).evaluate(b=>b.blur());
      await atRest();const at=await feet();await page.waitForTimeout(700);
      near(await feet(),at,.001,'Space let go on '+id+' ends the rise');
      // slow frames may have raised him past a storey: set him down where he stood
      await setWalk([stood[0],stood[1],stood[2]],Math.PI);w=await settleV();near(w.floor,.024,.03,'back at the foot of the stair');near(w.camera[2],stood[2],.02,'where he stood');
    }
    const seen=await page.evaluate(async parts=>{const live=await import('/app/ui/workspace-ui-wiring.js'),THREE=await import('three'),ray=new THREE.Raycaster(),eye=live.camera.position.clone(),out=[];
      for(const [name,lo,hi] of parts){const to=new THREE.Vector3((lo[0]+hi[0])/2,hi[1]-.002,(lo[2]+hi[2])/2),d=to.clone().sub(eye),far=d.length();ray.set(eye,d.normalize());ray.far=far+.002;
        const hit=ray.intersectObject(live.model,true).find(h=>{for(let o=h.object;o;o=o.parent)if(!o.visible)return false;return true;});out.push([name,hit?hit.object.name:null]);}
      return out;},stair);
    for(const [name,firstHit] of seen)assert.ok(firstHit&&/^OBJ\|F0\|stair\|/.test(firstHit),'from the foot of the stair '+name+' is seen, not hidden by '+firstHit);
    await hold(page,read,'KeyW',s=>s.floor>landingY-.05,samples);w=await settleV();samples.push(w);near(w.floor,landingY,.03,'up the first flight to the landing');near(w.camera[1]-w.floor,1.6,.01,'the eye 1.6 m above it');
    await nudge(page,read,settleV,0,x2,.3,'KeyA','KeyD',samples,600,60);   // on to the second flight (1 m wide; 1 m/s)
    await setWalk(null,0);
    await hold(page,read,'KeyW',s=>s.floor>3.35&&s.camera[2]<second[0][1][2]-.1,samples);w=await settleV();samples.push(w);
    near(w.floor,3.4,.05,'the feet arrive on the first floor (+3.40)');near(w.camera[1]-w.floor,1.6,.01,'the eye 1.6 m above it');
    // On along the first floor's landing (1 m deep, from the flight's top at z 8.33 to the hall's
    // north wall at 7.33): 0.3 m past the top of the flight. The eye stays 0.6 m back from that
    // wall (launch test round 3, L3-9), so it stops at about 7.93; before, at 7.61.
    const top=Math.min(...second.map(([,lo])=>lo[2]));
    await hold(page,read,'KeyW',s=>s.floor>3.35&&s.camera[2]<top-.3,samples);w=await settleV();samples.push(w);near(w.floor,3.4,.05,'walking on the first floor (its stair hall)');
    // From here «الدرج» goes to the first floor's own stair, if it goes on up, else back to this one's head; never to another storey.
    await button.click();w=await settleV();samples.push(w);near(w.floor,3.4,.05,'the stair of the storey the walker stands on');
    await setWalk([x2,3.4+1.6,top-.6],Math.PI);await settleV();
    await setWalk(null,Math.PI);
    await hold(page,read,'KeyW',s=>s.floor<landingY+.05,samples);w=await settleV();samples.push(w);near(w.floor,landingY,.03,'back down the second flight');
    await nudge(page,read,settleV,0,x1,.3,'KeyA','KeyD',samples,600,60);   // on to the first flight
    await setWalk(null,0);
    await hold(page,read,'KeyW',s=>s.floor<.05&&s.camera[2]<foot[1][2],samples);w=await settleV();samples.push(w);
    near(w.floor,.024,.03,'and down the first, on the ground floor');near(w.camera[1]-w.floor,1.6,.01,'the eye 1.6 m above it');
    // Walls stop it: on the stair it never leaves the stair hall (the plate under the stair).
    const hall=await page.evaluate(async()=>{const live=await import('/app/ui/workspace-ui-wiring.js'),THREE=await import('three');let box=null;
      live.model.traverse(o=>{if(o.isMesh&&o.name==='FLOOR|F0|stair|plate')box=new THREE.Box3().setFromObject(o);});return box&&[box.min.x,box.min.z,box.max.x,box.max.z];});
    assert.ok(hall,'the example\'s stair hall');
    for(const s of samples)if(s.floor>.1&&s.floor<3.3)assert.ok(s.camera[0]>hall[0]&&s.camera[0]<hall[2]&&s.camera[2]>hall[1]&&s.camera[2]<hall[3],'on the stair, inside the stair hall: '+s.camera);
    // The walker never stood in the air beside the stair: off the landing's edge is not walked.
    for(const s of samples)assert.ok(s.floor!==null&&s.camera[1]-s.floor<1.6+.35&&s.camera[1]-s.floor>1.6-.35,'the eye follows the floor: '+JSON.stringify(s));
    assert.deepEqual(errors,[]);
    evidence.walks.visitor={example:'apartment sample (shared stair)',samples:samples.length,landing:landingY};
    }catch(error){console.error('visitor page errors: '+JSON.stringify(errors)+'; frames drawn: '+JSON.stringify(await page.evaluate(()=>window.ACS.guestRenderStats?.()).catch(()=>null)));throw error;}
    await context.close();
    console.log('PASS C: the visitor walk climbs the example\'s shared stair to the first floor and back down; the stair is seen from its foot');
  }
  // ---------------------------------------------------------------- D. the kit's stair
  // The stair room (clear x 15.4..18.4, z 9.6..14.6): flight one north up x 15.4..16.9 from
  // z 13.62, the landing (+1.684) at z 9.6..11.1, flight two south up x 16.9..18.4 to its top
  // tread (+3.032) ending at z 13.34; the first floor at +3.20, the door south (x 16.4..17.4).
  if(only.has('kit'))for(const [name,laid] of [['saved',true],['now',false]]){
    const {context,page,errors}=await viewerPage(browser,'walk-stairs-kit-'+name+'.test');
    await page.evaluate(async glb=>{const {showDesignerModel}=await import('/app/ui/approved-viewer.mjs');window.disposeDesigner=await showDesignerModel(document.querySelector('#cwViewer'),new Uint8Array(glb),{quality:'low'});},kitModels[name]);
    const inspect=()=>page.evaluate(()=>document.querySelector('#cwViewer').acsDesignerViewer.inspect());
    const walk=async()=>{const s=await inspect();return {...s.walk,floor:s.walk?.floor??s.walk?.feet?.[1],camera:s.camera};};
    const rest=()=>page.waitForFunction(()=>{const w=document.querySelector('#cwViewer').acsDesignerViewer.inspect().walk;return w&&!w.moving;},null,{timeout:60000});
    const yaw=async()=>(await inspect()).walk.yaw,at=async()=>{await rest();return walk();},samples=[];
    const arrivals=(await inspect()).landscape.arrivals;
    if(laid){assert.equal(arrivals.length,1,'saved so, one floor is laid where the stair arrives: '+JSON.stringify(arrivals));
      const [x0,z0,x1,z1,y]=arrivals[0];near(y,3.2,.005,'at the first floor\'s height');near(z0,13.34,.03,'from the top tread');near(z1,14.6,.03,'to the stair room\'s south wall');
      near(x0,15.4,.03,'across the stairwell from its west wall');near(x1,18.4,.03,'to its east wall');}
    else assert.deepEqual(arrivals,[],'as the kit draws it now, the slab is the floor the stair arrives on: nothing laid');
    await page.getByRole('button',{name:'الدرج',exact:true}).click();await page.waitForTimeout(200);
    await page.getByRole('button',{name:'تجوّل بالداخل'}).click();await rest();
    let w=await walk();samples.push(w);near(w.floor,0,.05,'the walk starts on the ground floor, in the stair room');
    await turnTo(page,'#cwViewer canvas',yaw,0);await nudge(page,walk,at,0,16.15,.12,'KeyD','KeyA',samples);
    await hold(page,walk,'KeyW',s=>s.floor>1.63,samples);await rest();
    w=await walk();samples.push(w);near(w.floor,1.684,.05,'up flight one to the landing');
    await turnTo(page,'#cwViewer canvas',yaw,Math.PI);await nudge(page,walk,at,0,17.65,.15,'KeyA','KeyD',samples);
    await hold(page,walk,'KeyW',s=>s.floor>3.15&&s.feet[2]>13.45,samples);await rest();
    w=await walk();samples.push(w);near(w.feet[1],3.2,.05,'past the top tread, onto the first floor');
    await nudge(page,walk,at,0,17.0,.12,'KeyA','KeyD',samples);
    await hold(page,walk,'KeyW',s=>s.feet[2]>15.1,samples);await rest();
    w=await walk();samples.push(w);near(w.floor,3.2,.05,'out through the stair room\'s door, in the first floor\'s corridor');
    await turnTo(page,'#cwViewer canvas',yaw,0);await hold(page,walk,'KeyW',s=>s.feet[2]<14.1,samples);await rest();
    await nudge(page,walk,at,0,17.65,.15,'KeyD','KeyA',samples);
    await hold(page,walk,'KeyW',s=>s.floor<1.684+.05,samples);await rest();
    w=await walk();samples.push(w);near(w.floor,1.684,.05,'and back down flight two to the landing');
    for(const s of samples)assert.ok(Math.abs(s.camera[1]-s.feet[1]-1.6)<.01&&s.feet[1]>-.01&&s.feet[1]<3.21,'the eye 1.6 m above feet on a floor or a tread: '+s.feet);
    assert.deepEqual(errors,[]);
    evidence.walks['kit_'+name]={fixture:'tests/remediation/fixtures/designer/villa_kit.building',samples:samples.length,laid:arrivals};
    await page.evaluate(()=>window.disposeDesigner());await context.close();
    console.log('PASS D ('+name+'): the kit\'s stair is climbed to the first floor, out of its door and back down'+(laid?'; the floor it arrives on is laid':''));
  }

  // ---------------------------------------------------------------- E. a basement's stair
  if(only.has('basement')){
    const file=path.join(output,'basement-draft.json');
    execFileSync(process.env.PYTHON||'python',['-c',['import json,sys','from types import SimpleNamespace as N',"sys.path.insert(0,sys.argv[1])",'from tools.acs_plan_handoff import compile_draft_view',
      "plan=json.load(open(sys.argv[2],encoding='utf-8'))","json.dump({'plan':plan,'gltf':compile_draft_view(N(model=plan,id='plan_basement',model_hash='h'),1<<28)},open(sys.argv[3],'w',encoding='utf-8'))"].join('\n'),
      ROOT,path.join(ROOT,'tests/remediation/fixtures/viewer/office_basement.json'),file],{cwd:ROOT,stdio:'inherit'});
    const ORIGIN='https://acs-walk-stairs.test',{context}=await L.guestContext(browser,L.SIZES[1],ORIGIN),{page,errors}=await L.openGuest(context,ORIGIN),samples=[];
    const head=await page.evaluate(async({plan,gltf})=>{
      await import('/app/render/approved-in-studio.mjs');await window.ACS.setDraftGLTF({gltf,building:plan,revisionId:'plan_basement',modelHash:'h'});
      const live=await import('/app/ui/workspace-ui-wiring.js'),THREE=await import('three'),{stairPart,stairStand}=await import('/app/core/stair-parts.mjs'),boxes=[],seen=[],meshes=[];
      // a cut left on is put back by the walk; one made during it leaves the way down open (it was paved over)
      const cut=document.getElementById('clip_z'),slice=()=>{cut.value=90;cut.oninput();};slice();window.ACS.startWalk();const put=cut.value;slice();
      let scene=live.model;while(scene.parent)scene=scene.parent;scene.updateMatrixWorld(true);
      scene.traverseVisible(o=>{if(o.isMesh&&![].concat(o.material).some(m=>m.isShaderMaterial))meshes.push(o);});
      live.model.traverse(o=>{if(o.isMesh&&stairPart(o.name)&&o.userData.floor==='F-1')boxes.push(new THREE.Box3().setFromObject(o));});
      // straight down from under the flight that goes up: the first thing over each upper tread is the tread
      for(const b of boxes)if(b.max.y>-1.6&&b.max.y<-.05&&Math.min(b.max.x-b.min.x,b.max.z-b.min.z)>=.15){
        const hit=new THREE.Raycaster(new THREE.Vector3((b.min.x+b.max.x)/2,.9,(b.min.z+b.max.z)/2),new THREE.Vector3(0,-1,0)).intersectObjects(meshes,false).find(h=>h.point.y<=.01);
        seen.push([hit?.object.name||null,hit?+(hit.point.y-b.max.y).toFixed(3):null]);}
      const at=stairStand(boxes,()=>true,true);
      live.camera.position.set(at.x,live.walkState.eye,at.z);live.walkState.feet=0;live.walkState.landed=true;live.walkState.yaw=at.yaw;window.ACS.requestGuestRender();
      return {at,seen,put,low:Math.min(...boxes.map(b=>b.min.y)),landing:boxes.filter(b=>b.max.x-b.min.x>1&&b.max.z-b.min.z>1).map(b=>[b.min.toArray(),b.max.toArray()])[0]};
    },JSON.parse(fs.readFileSync(file,'utf8')));
    assert.equal(head.put,'100','a walk is of the whole building');
    assert.ok(head.seen.length>=5&&head.seen.every(([name,gap])=>/^OBJ\|F-1\|b_stair\|/.test(name||'')&&Math.abs(gap)<.02),'nothing lies over the stair down from the ground floor: '+JSON.stringify(head.seen));
    const walk=()=>page.evaluate(async()=>{const live=await import('/app/ui/workspace-ui-wiring.js'),c=live.camera.position,f=live.walkState.feet;return {feet:[c.x,f,c.z],floor:f};});
    const look=yaw=>page.evaluate(async yaw=>{const live=await import('/app/ui/workspace-ui-wiring.js');live.walkState.yaw=yaw;window.ACS.requestGuestRender();},yaw);
    const mid=head.landing[1][1];assert.ok(mid<-1&&mid>head.low+1,'a half landing between the two floors: '+mid);
    await hold(page,walk,'KeyW',s=>Math.abs(s.floor-mid)<.03,samples);
    for(const s of samples)assert.ok(s.floor<=.03&&s.floor>=mid-.03,'down the flight, tread by tread: '+s.feet);
    // round the half landing to the other flight, down to the basement's floor, and back up to the landing
    const other=head.at.z>(head.landing[0][2]+head.landing[1][2])/2?head.landing[0][2]+.6:head.landing[1][2]-.6;
    await look(other<head.at.z?0:Math.PI);await hold(page,walk,'KeyW',s=>Math.abs(s.feet[2]-other)<.35,samples);
    await look(head.at.yaw+Math.PI);await hold(page,walk,'KeyW',s=>s.floor<-3.4,samples);
    const down=await walk();near(down.floor,-3.5,.03,'on the basement\'s floor');
    await look(head.at.yaw);await hold(page,walk,'KeyW',s=>Math.abs(s.floor-mid)<.03,samples);
    await page.screenshot({path:path.join(output,'basement-stair.png')});
    // One storey shown alone hides the basement: the plot is whole again over the upper storeys (it was a hole to the
    // sky beside the building), and the ground storey keeps the stair's last steps over a floor under them.
    const alone=async(storey)=>page.evaluate(async storey=>{
      const live=await import('/app/ui/workspace-ui-wiring.js'),THREE=await import('three'),[x0,z0,x1,z1]=live.ground.userData.open[0],meshes=[],out={open:live.ground.userData.open.length};
      window.ACS.guestView(storey==='all'?'exterior':'top',storey);let scene=live.model;while(scene.parent)scene=scene.parent;scene.updateMatrixWorld(true);
      scene.traverseVisible(o=>{if(o.isMesh&&![].concat(o.material).some(m=>m.isShaderMaterial))meshes.push(o);});
      for(let x=x0+.1;x<x1;x+=.3)for(let z=z0+.1;z<z1;z+=.3){const hit=new THREE.Raycaster(new THREE.Vector3(x,-.02,z),new THREE.Vector3(0,-1,0)).intersectObjects(meshes,false)[0];
        const what=!hit?'nothing':/^OBJ\|F-1\|/.test(hit.object.name)?'steps':hit.object.parent?.name==='STAIRWELLS'?'at '+hit.point.y.toFixed(2):hit.object.name.split('|').slice(0,2).join('|');out[what]=(out[what]||0)+1;}
      return out;},storey);
    await page.evaluate(()=>{document.getElementById('wExit').click();document.getElementById('clipReset').onclick();});
    const F1=await alone('F1'),F0=await alone('F0'),all=await alone('all');
    assert.deepEqual(Object.keys(F1).sort(),['at -0.10','open'],'over the first floor shown alone the plot is whole: '+JSON.stringify(F1));
    assert.ok(F0.steps>=10&&F0['at -1.50']>=10&&Object.keys(F0).length===3,'the ground floor alone: the last steps, over a floor under them: '+JSON.stringify(F0));
    assert.ok(all.steps>50&&!all.nothing&&!Object.keys(all).some(k=>k.startsWith('at')),'every storey: the whole stair: '+JSON.stringify(all));
    // «أدوات المقطع»: the page's ground stays whole when the building is cut open (it showed the sky where the basement was cut away)
    await page.evaluate(()=>{const s=document.getElementById('clip_x');s.value=60;s.oninput();});
    for(const storey of ['all','F0','F1']){const cut=await alone(storey);assert.ok(cut.open===1&&!cut.nothing,'cut open, '+storey+': '+JSON.stringify(cut));}
    await page.evaluate(()=>document.getElementById('clipReset').onclick());assert.deepEqual(await alone('all'),all,'the section off: open again');
    // the account's own viewer, over the same file as an approved version
    const own=await viewerPage(browser,'acs-basement-viewer.test'),doc=JSON.parse(fs.readFileSync(file,'utf8')).gltf;
    doc.extras={...doc.extras,acs_plan_baseline:{...doc.extras.acs_plan_draft,revision_id:'rev-1'}};delete doc.extras.acs_plan_draft;
    const views=await own.page.evaluate(async doc=>{
      const THREE=await import('three'),add=THREE.Scene.prototype.add,scenes=new Set();THREE.Scene.prototype.add=function(...a){scenes.add(this);return add.apply(this,a);};
      const {showApprovedGLTF}=await import('/app/ui/approved-viewer.mjs');await showApprovedGLTF(document.getElementById('cwViewer'),new TextEncoder().encode(JSON.stringify(doc)),'rev-1',{});
      const scene=[...scenes].find(s=>s.getObjectByName('STAIRWELLS')),pick=document.querySelector('select[aria-label="الدور المعروض في المجسّم"]'),rect=doc.scenes[0].extras.acs_ground_openings[0],out={};
      for(const storey of ['1','0','all']){
        pick.value=storey;pick.dispatchEvent(new Event('change',{bubbles:true}));scene.updateMatrixWorld(true);const meshes=[],got={};scene.traverseVisible(o=>{if(o.isMesh&&!o.isInstancedMesh&&![].concat(o.material).some(m=>m.isShaderMaterial))meshes.push(o);});
        for(let x=rect[0]+.1;x<rect[2];x+=.3)for(let z=rect[1]+.1;z<rect[3];z+=.3){const hit=new THREE.Raycaster(new THREE.Vector3(x,-.02,z),new THREE.Vector3(0,-1,0)).intersectObjects(meshes,false)[0];
          const what=!hit?'nothing':hit.object.parent?.name==='STAIRWELLS'?'at '+hit.point.y.toFixed(2):hit.object.userData.acsStairOwn?'steps':hit.object.userData.acsViewerIdentity?.kind||'the sand '+hit.point.y.toFixed(1);got[what]=(got[what]||0)+1;}
        out[storey]=got;}
      // its sand lies under the basement, so nothing opens it: a hole there showed the sky from the street
      const low=new THREE.Vector3(),box=new THREE.Box3();let sand=null;scene.traverse(o=>{if(o.isMesh&&o.geometry.type==='PlaneGeometry'||o.isMesh&&o.rotation.x===-Math.PI/2){box.setFromObject(o);if(!sand||box.min.y<sand.y)sand={y:box.min.y,o};}});
      out.sand={y:sand.y,whole:new THREE.Raycaster(low.set((rect[0]+rect[2])/2,sand.y+.05,(rect[1]+rect[3])/2),new THREE.Vector3(0,-1,0)).intersectObject(sand.o).length>0};
      return out;},doc);
    assert.ok(views.sand.y<-3.5&&views.sand.whole,'the sand under the basement is whole: '+JSON.stringify(views.sand));
    assert.deepEqual(Object.keys(views['1']),['at -0.10'],'the account\'s viewer, the first floor alone: '+JSON.stringify(views));
    assert.ok(views['0'].steps>=10&&views['0']['at -1.50']>=10&&Object.keys(views['0']).length===2,'the ground floor alone: '+JSON.stringify(views));
    assert.ok(views.all.steps>50&&!Object.keys(views.all).some(k=>k.startsWith('at')||k.startsWith('the sand')),'every storey: '+JSON.stringify(views));
    assert.deepEqual(own.errors,[]);await own.context.close();
    assert.deepEqual(errors,[]);evidence.walks.basement={fixture:'tests/remediation/fixtures/viewer/office_basement.json',samples:samples.length,landing:mid};
    await context.close();console.log('PASS E: a basement\'s stair is seen from the ground floor, walked down to its floor and back up');
  }
  fs.writeFileSync(path.join(output,'walk-stairs-evidence.json'),JSON.stringify(evidence,null,2));
  console.log('PASS: in the approved, designer, visitor, kit and basement walks a walker takes a real stair riser by riser to the next floor and back. '+output);
}catch(error){console.error(error);process.exitCode=1;}finally{if(browser)await browser.close();}})();
