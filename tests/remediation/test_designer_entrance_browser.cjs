'use strict';
// Launch round 3 (L3-2, L3-8): the designer's own model, as the ACS Designer's drawing kit
// draws it, opens first after approval. On the tester's villa (its building.json is
// fixtures/designer/villa_kit.building, the kit draws model.glb from it here, with the
// cameras the designer asked for):
//   L3-2  «تجوّل بالداخل» began in the men's majlis; the approved model's walk begins
//         outside the entrance door, facing it. It begins there now, by the same rule, and
//         W walks in through the door.
//   L3-8  the overview stood some 140 m off on a phone; «المدخل» looked at the plot wall a
//         few metres away. (c) Its rooms stood empty where the visitor's tour furnishes
//         them; they are furnished now by the tour's rules (the shared staging), as
//         presentation: disclosed, hidden by «أثاث (للعرض)», holding the walk only while
//         shown, never in the model's measurements.
// Without building.json the walk starts at the designer's «المدخل» camera, stepped onto the
// plot, and nothing is furnished; nor where the building.json does not lie over the model.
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
  const show=given=>page.evaluate(async ([bytes,building])=>{
    window.dispose?.();
    const {showDesignerModel}=await import('/app/ui/approved-viewer.mjs');
    window.dispose=await showDesignerModel(document.getElementById('cwViewer'),new Uint8Array(bytes),{quality:'low',building,onFailure:message=>{window.failure=message;}});
  },[glb,given]);
  const inspect=()=>page.evaluate(()=>document.getElementById('cwViewer').acsDesignerViewer.inspect());
  const sight=(from,to)=>page.evaluate(([a,b])=>document.getElementById('cwViewer').acsDesignerViewer.sight(a,b),[from,to]);
  const press=async name=>{await page.getByRole('button',{name,exact:true}).click();await page.waitForTimeout(150);};
  await show(building);
  let state=await inspect();
  assert.equal(state.plan,true,'the designer\'s building.json lies over its model');
  // The furniture comes after the first frames, as on the tour (built when the page is idle).
  let staged=null;for(let t=0;t<100&&!staged;t++){staged=(await inspect()).staging;if(!staged)await page.waitForTimeout(100);}
  assert.ok(staged,'the designer\'s rooms are furnished once the model is shown');
  state=await inspect();
  const furnishedMeasures={built:state.built,model:state.model};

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

  // ---- L3-8 (c): the rooms furnished as on the visitor's tour, presentation only.
  const FURNITURE='أثاث (للعرض)',toggle=page.getByRole('button',{name:FURNITURE,exact:true});
  state=await inspect();
  assert.ok(state.staging.on&&state.staging.shown&&state.staging.items>40&&state.staging.colliders>5,'furnished: '+JSON.stringify({...state.staging,pieces:undefined}));
  assert.equal(state.staging.button,true);assert.equal(await toggle.getAttribute('aria-pressed'),'true','«'+FURNITURE+'» is offered, pressed');
  assert.equal(state.staging.note,'الأثاث والتشطيبات المعروضة للتوضيح فقط: ليست من التصميم ولا تدخل في ملفاته.','the furniture is disclosed as illustration');
  const box=p=>({minX:p.box[0],minY:p.box[1],minZ:p.box[2],maxX:p.box[3],maxY:p.box[4],maxZ:p.box[5]});
  const ground=state.staging.pieces.filter(p=>p.floor==='F0').map(box);
  // The men's majlis (1.5..7.45 x 9..14.7): its seating along the walls and its coffee tables.
  const majlis=state.staging.pieces.filter(p=>p.floor==='F0'&&p.box[0]>1.4&&p.box[3]<7.5&&p.box[2]>8.9&&p.box[5]<14.8);
  assert.ok(majlis.filter(p=>p.kind==='majlis').length>=2&&majlis.some(p=>p.kind==='coffee'),'the men\'s majlis is seated: '+majlis.map(p=>p.kind));
  assert.ok(state.staging.pieces.some(p=>p.floor==='F1'&&p.kind==='bed'),'the bedrooms upstairs have their beds');
  // The interior view «مجلس الرجال» shows them: the seating across the room, on its far wall, is in sight.
  await press('مجلس الرجال');state=await inspect();
  const middle=p=>[(p.box[0]+p.box[3])/2,(p.box[1]+p.box[4])/2,(p.box[2]+p.box[5])/2],away=p=>Math.hypot(middle(p)[0]-state.camera[0],middle(p)[2]-state.camera[2]);
  const seatMiddle=middle(majlis.filter(p=>p.kind==='majlis').sort((a,b)=>away(b)-away(a))[0]);
  let seen=await sight(state.camera,seatMiddle);
  assert.ok(/^PQ_DESIGNER_STAGING\//.test(String(seen)),'from «مجلس الرجال» the majlis seating is in sight: '+seen);
  // «أثاث (للعرض)» hides it all, and its notice; the view sees through to the room.
  await press(FURNITURE);state=await inspect();
  assert.equal(state.staging.shown,false);assert.equal(state.staging.note,null);assert.equal(await toggle.getAttribute('aria-pressed'),'false');
  seen=await sight(state.camera,seatMiddle);
  assert.ok(!/^PQ_DESIGNER_STAGING/.test(String(seen)),'hidden, the furniture is not in sight: '+seen);
  await press(FURNITURE);state=await inspect();
  assert.ok(state.staging.shown&&state.staging.note&&/^PQ_DESIGNER_STAGING\//.test(String(await sight(state.camera,seatMiddle))),'shown again');
  // The toggle leaves the view as it was: a walk begun now starts at the majlis camera.
  await press('تجوّل بالداخل');assert.equal((await inspect()).walkFrom,'camera','the walk still starts from «مجلس الرجال»');await press('إنهاء التجول');
  console.log('PASS L3-8: the designer\'s rooms are furnished ('+state.staging.items+' pieces, '+state.staging.colliders+' standing), seen from «مجلس الرجال», disclosed and hidden by «'+FURNITURE+'»');
  // The walk, as on the tour: the pieces hold it while shown, and only then. From the view
  // in the majlis, W heads across the coffee tables to the seating on the far wall.
  // (A piece the walker starts in does not hold it, as on the tour: the camera stands 4 cm from the seating.)
  const over=(feet,r,c)=>feet[0]+r>c.minX&&feet[0]-r<c.maxX&&feet[2]+r>c.minZ&&feet[2]-r<c.maxZ;
  const inPiece=(feet,r,from=null)=>ground.some(c=>c.maxY-c.minY>.25&&over(feet,r,c)&&!(from&&over(from,r,c)));
  // Three seconds of walking at least, and on (a slow computer covers less ground) until `done`.
  const walkAcross=async done=>{
    await press('مجلس الرجال');await press('تجوّل بالداخل');await page.waitForTimeout(200);
    const track=[(await inspect()).walk.feet];await page.locator('canvas').focus().catch(()=>{});
    await page.keyboard.down('KeyW');for(let t=0;t<200&&(t<30||!done(track));t++){await page.waitForTimeout(100);track.push((await inspect()).walk.feet);}
    await page.keyboard.up('KeyW');await press('إنهاء التجول');return track;
  };
  const gone=track=>Math.hypot(track.at(-1)[0]-track[0][0],track.at(-1)[2]-track[0][2]);
  let track=await walkAcross(track=>gone(track)>2);
  assert.ok(track.every(feet=>!inPiece(feet,.27,track[0])),'shown, the walker never walks into a piece: '+JSON.stringify(track.find(feet=>inPiece(feet,.27,track[0]))));
  assert.ok(gone(track)>2,'and goes round them: '+track.at(-1));
  await press(FURNITURE);track=await walkAcross(track=>track.some(feet=>inPiece(feet,0,track[0])));await press(FURNITURE);
  assert.ok(track.some(feet=>inPiece(feet,0,track[0])),'hidden, it walks where they stood: '+JSON.stringify(track.map(f=>f.map(v=>+v.toFixed(2)))));
  console.log('PASS L3-8: the furniture holds the walk while it is shown, as on the tour');

  // ---- Without building.json: from the designer's «المدخل» camera, stepped onto the plot.
  await show(null);state=await inspect();
  assert.equal(state.plan,false,'no building.json: the model as delivered');
  // The furniture is no part of the model's measurements: its box and its triangles are those of the unfurnished model.
  assert.deepEqual({built:state.built,model:state.model},furnishedMeasures,'the furniture is not measured');
  await press('تجوّل بالداخل');state=await inspect();
  assert.equal(state.walkFrom,'entrance','the walk starts at the designer\'s «المدخل»: '+state.walkFrom);
  const [ex,,ez]=state.walk.feet,elook=[-Math.sin(state.walk.yaw),-Math.cos(state.walk.yaw)];
  assert.ok(ez>.5&&ez<DOOR[1]-2&&ex>.5&&ex<19.5,'on the plot, in front of the villa: '+[ex,ez].map(v=>v.toFixed(2)));
  assert.ok(elook[1]>.9,'facing the villa: '+elook.map(v=>v.toFixed(2)));
  await press('إنهاء التجول');
  // ...and nothing is furnished, after the time the furnished model took and more.
  await page.waitForTimeout(2500);state=await inspect();
  assert.equal(state.staging,null,'no building.json: no furniture');assert.equal(await toggle.count(),0,'and no «'+FURNITURE+'»');
  // A building.json that does not lie over the model (another revision's, moved 40 m): none either.
  const moved=structuredClone(building);for(const floor of Object.values(moved.floors))for(const room of floor.rooms||[])if(Array.isArray(room.rect))room.rect[0]+=40;
  await show(moved);await page.waitForTimeout(2500);state=await inspect();
  assert.equal(state.plan,false,'the moved building.json does not lie over the model');
  assert.equal(state.staging,null,'not over the model: no furniture');assert.equal(await toggle.count(),0);
  await page.evaluate(()=>window.dispose());
  assert.deepEqual(errors,[],'no page errors');
  assert.equal(await page.evaluate(()=>window.failure||null),null);
  console.log('PASS: without building.json the walk starts at the designer\'s «المدخل» camera, on the plot, facing the villa; nothing is furnished, with it or with one not over the model');
}catch(error){console.error(error);process.exitCode=1;}finally{await browser?.close();fs.rmSync(output,{recursive:true,force:true});}})();
