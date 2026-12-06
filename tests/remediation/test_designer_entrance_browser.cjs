'use strict';
// Launch round 3 (L3-2, L3-8): the designer's own model, as the ACS Designer's drawing kit
// draws it, opens first after approval. On the tester's villa (its building.json is
// fixtures/designer/villa_kit.building, the kit draws model.glb from it here, with the
// cameras the designer asked for):
//   L3-2  «تجوّل بالداخل» began in the men's majlis; the approved model's walk begins
//         outside the entrance door, facing it. It begins there now, by the same rule, and
//         W walks in through the door.
//   L3-8  the overview stood some 140 m off on a phone; «المدخل» looked at the plot wall a
//         few metres away; the rooms were empty while the tour and the model tools are furnished.
// Without building.json the walk starts at the designer's «المدخل» camera, stepped onto the plot.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process'),PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const SOURCE=path.join(ROOT,'tests/remediation/fixtures/designer/villa_kit.building');
const building=JSON.parse(fs.readFileSync(SOURCE,'utf8'));
// The kit's model.glb of that building.json, with the tester's three room cameras.
const output=fs.mkdtempSync(path.join(os.tmpdir(),'acs-designer-entrance-'));
const glbPath=path.join(output,'model.glb');
execFileSync(process.env.PYTHON||'python',['-c',[
  'import json,sys',"sys.path.insert(0,sys.argv[1])",'import acs_designer_draw as K',
  "d=K.Design(json.load(open(sys.argv[2],encoding='utf-8')))",
  "K.write_glb(d,K.build_model(d,['level_0_majlis_1','level_0_majlis_2','level_0_dining_1']),sys.argv[3])"].join('\n'),ROOT,SOURCE,glbPath],{cwd:ROOT,stdio:'inherit'});
const glb=[...fs.readFileSync(glbPath)];
// The entrance: «المدخل الرئيسي» (level_0_entrance_1), its door d1 on the north wall (the street side).
const DOOR=[7.45+1.325,9.0];
const html=`<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/app/styles/connected-workspace.css">
<script type="importmap">{"imports":{"three":"/vendor/three@0.160.0/build/three.module.js","three/addons/":"/vendor/three@0.160.0/examples/jsm/"}}</script>
</head><body><main id="designWorkspace"><div id="cwViewer"></div></main></body></html>`;
(async()=>{let browser;try{
  browser=await PW.launch({headless:true,args:['--no-sandbox','--enable-unsafe-swiftshader']});
  // The tester's phone.
  const context=await browser.newContext({viewport:{width:390,height:844},deviceScaleFactor:1,hasTouch:true}),page=await context.newPage(),errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  await page.route('**/*',route=>{
    const url=new URL(route.request().url());if(url.hostname!=='designer-entrance.test')return route.abort();
    if(url.pathname==='/')return route.fulfill({contentType:'text/html',body:html});
    let file=path.resolve(PUB,'.'+url.pathname);
    if(url.pathname.startsWith('/vendor/three@0.160.0/'))file=path.join(ROOT,'node_modules','three',url.pathname.slice('/vendor/three@0.160.0/'.length));
    if(!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
    return route.fulfill({contentType:file.endsWith('.css')?'text/css':'text/javascript',body:fs.readFileSync(file)});
  });
  await page.goto('https://designer-entrance.test/');
  const show=withBuilding=>page.evaluate(async ([bytes,building])=>{
    window.dispose?.();
    const {showDesignerModel}=await import('/app/ui/approved-viewer.mjs');
    window.dispose=await showDesignerModel(document.getElementById('cwViewer'),new Uint8Array(bytes),{quality:'low',building,onFailure:message=>{window.failure=message;}});
  },[glb,withBuilding?building:null]);
  const inspect=()=>page.evaluate(()=>document.getElementById('cwViewer').acsDesignerViewer.inspect());
  const sight=(from,to)=>page.evaluate(([a,b])=>document.getElementById('cwViewer').acsDesignerViewer.sight(a,b),[from,to]);
  const press=async name=>{await page.getByRole('button',{name,exact:true}).click();await page.waitForTimeout(150);};
  await show(true);
  let state=await inspect();
  assert.equal(state.plan,true,'the designer\'s building.json lies over its model');

  // ---- L3-8 (a): the overview frames the building, on a phone.
  // How much of the canvas's width the built storeys and roof take, as seen from the view.
  const share=()=>page.evaluate(async()=>{
    const THREE=await import('three'),s=document.getElementById('cwViewer').acsDesignerViewer.inspect();
    const camera=new THREE.PerspectiveCamera(s.fov,s.aspect,.1,5000);camera.position.fromArray(s.camera);camera.lookAt(new THREE.Vector3(...s.target));camera.updateMatrixWorld(true);
    const xs=[];for(const x of [s.built[0][0],s.built[1][0]])for(const y of [s.built[0][1],s.built[1][1]])for(const z of [s.built[0][2],s.built[1][2]])xs.push(new THREE.Vector3(x,y,z).project(camera).x);
    const centre=new THREE.Vector3(...s.built[0]).add(new THREE.Vector3(...s.built[1])).multiplyScalar(.5);
    return {width:(Math.min(1,Math.max(...xs))-Math.max(-1,Math.min(...xs)))/2,distance:camera.position.distanceTo(centre)};
  });
  let framed=await share();
  assert.ok(framed.width>=.6&&framed.distance<60,'the overview frames the villa (not the plot and the street band): it spans '+(framed.width*100).toFixed(0)+'% of the width from '+framed.distance.toFixed(1)+' m');
  await press('من أعلى');await press('المنظر العام');framed=await share();
  assert.ok(framed.width>=.6&&framed.distance<60,'«المنظر العام» frames it the same: '+(framed.width*100).toFixed(0)+'% from '+framed.distance.toFixed(1)+' m');
  console.log('PASS L3-8: the overview and «المنظر العام» frame the villa on a phone ('+(framed.width*100).toFixed(0)+'% of the width, '+framed.distance.toFixed(1)+' m)');

  // ---- L3-8 (b): «المدخل» looks at the entrance, not at the plot wall.
  await press('المدخل');state=await inspect();
  const eye=state.camera,ahead=[state.target[0]-eye[0],0,state.target[2]-eye[2]],flat=Math.hypot(ahead[0],ahead[2]);
  const level=[eye[0]+ahead[0]/flat*8,eye[1],eye[2]+ahead[2]/flat*8];
  const straight=await sight(eye,level),door=await sight(eye,[DOOR[0],1.0,DOOR[1]]);
  assert.ok(!/SITE_boundary/.test(String(straight)),'at eye level, 8 m ahead of «المدخل», no plot wall: '+straight+' from '+eye.map(v=>v.toFixed(2)));
  assert.ok(door===null||/^L0\//.test(door),'from «المدخل» the entrance door is in sight (nothing on the way, or the ground storey itself): '+door);
  assert.ok(eye[2]>.5&&eye[2]<DOOR[1]-2,'the eye stands on the plot, in front of the villa: '+eye.map(v=>v.toFixed(2)));
  console.log('PASS L3-8: «المدخل» stands on the plot past its wall, the entrance in sight ('+eye.map(v=>v.toFixed(2))+')');

  // ---- L3-2: the walk starts outside the entrance door, facing it; W walks in.
  await press('المنظر العام');await press('تجوّل بالداخل');await page.waitForTimeout(200);state=await inspect();
  assert.equal(state.walking,true);
  assert.equal(state.walkFrom,'door','the walk starts at a door: '+state.walkFrom);
  assert.equal(state.walkDoor?.room,'level_0_entrance_1','the entrance room\'s door: '+JSON.stringify(state.walkDoor));
  const [fx,,fz]=state.walk.feet,yaw=state.walk.yaw,look=[-Math.sin(yaw),-Math.cos(yaw)];
  assert.ok(Math.abs(fx-DOOR[0])<.05&&fz<DOOR[1]-1.1&&fz>DOOR[1]-6.1,'outside the entrance door, in front of it: '+[fx,fz].map(v=>v.toFixed(2)));
  const toDoor=[DOOR[0]-fx,DOOR[1]-fz],toward=(look[0]*toDoor[0]+look[1]*toDoor[1])/Math.hypot(...toDoor);
  assert.ok(toward>.98,'facing the door: '+toward.toFixed(3));
  assert.ok(Math.abs(state.camera[1]-(state.floor+state.eyeHeight))<1e-6&&state.floor<.05,'eye height on the ground outside: '+state.camera[1]+' on '+state.floor);
  await page.locator('canvas').focus().catch(()=>{});
  await page.keyboard.down('KeyW');
  let inside=null;for(let t=0;t<120&&!inside;t++){await page.waitForTimeout(100);const s=await inspect();if(s.walk.feet[2]>DOOR[1]+.8)inside=s;}
  await page.keyboard.up('KeyW');
  assert.ok(inside,'W walks through the door into the entrance hall: '+(await inspect()).walk.feet);
  assert.ok(Math.abs(inside.walk.feet[0]-DOOR[0])<.3,'straight in: '+inside.walk.feet);
  console.log('PASS L3-2: the walk starts '+(DOOR[1]-fz).toFixed(1)+' m outside the entrance door, facing it, and W walks in');
  await press('إنهاء التجول');

  // ---- L3-8 (c): the rooms are furnished, as in the tour.
  state=await inspect();
  assert.ok(state.staging&&state.staging.items>40&&state.staging.colliders>5,'the rooms are furnished: '+JSON.stringify(state.staging));
  await press('مجلس الرجال');state=await inspect();
  // The men's majlis (1.5, 9.0, 5.95 × 5.7): its seats, and from its camera the first of them in sight.
  const inMajlis=state.staging.pieces.filter(p=>p.floor==='F0'&&p.box[0]>1.5&&p.box[3]<7.45&&p.box[2]>9&&p.box[5]<14.7);
  assert.ok(inMajlis.length>=3,'the men\'s majlis is furnished: '+JSON.stringify(inMajlis));
  let seen=null;
  for(const p of inMajlis){seen=await sight(state.camera,[(p.box[0]+p.box[3])/2,(p.box[1]+p.box[4])/2,(p.box[2]+p.box[5])/2]);if(/PQ_DESIGNER_STAGING/.test(String(seen)))break;}
  assert.ok(/PQ_DESIGNER_STAGING/.test(String(seen)),'from «مجلس الرجال» the room\'s furniture is in sight: '+seen);
  const lamp=await sight([1.5+5.95/2,1.5,9+5.7/2],[1.5+5.95/2,3.5,9+5.7/2]);
  assert.ok(lamp==='ceiling'||/^L1\//.test(String(lamp))||/CEILING/.test(String(lamp)),'over the room its ceiling, not the sky: '+lamp);
  console.log('PASS L3-8: the designer\'s rooms are furnished ('+state.staging.items+' pieces), seen from «مجلس الرجال»');

  // ---- Without building.json: from the designer's «المدخل» camera, stepped onto the plot.
  await show(false);state=await inspect();
  assert.equal(state.plan,false);assert.equal(state.staging,null,'no building.json: the model as delivered');
  await press('تجوّل بالداخل');state=await inspect();
  assert.equal(state.walkFrom,'entrance','the walk starts at the designer\'s «المدخل»: '+state.walkFrom);
  const [ex,,ez]=state.walk.feet,elook=[-Math.sin(state.walk.yaw),-Math.cos(state.walk.yaw)];
  assert.ok(ez>.5&&ez<DOOR[1]-2&&ex>.5&&ex<19.5,'on the plot, in front of the villa: '+[ex,ez].map(v=>v.toFixed(2)));
  assert.ok(elook[1]>.9,'facing the villa: '+elook.map(v=>v.toFixed(2)));
  await press('إنهاء التجول');
  await page.evaluate(()=>window.dispose());
  assert.deepEqual(errors,[],'no page errors');
  assert.equal(await page.evaluate(()=>window.failure||null),null);
  console.log('PASS: without building.json the walk starts at the designer\'s «المدخل» camera, on the plot, facing the villa');
}catch(error){console.error(error);process.exitCode=1;}finally{await browser?.close();fs.rmSync(output,{recursive:true,force:true});}})();
