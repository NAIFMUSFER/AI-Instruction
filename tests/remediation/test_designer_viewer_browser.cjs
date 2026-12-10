'use strict';
// The ACS Designer's own model in real Three/WebGL: orbit views, the roof hidden or
// shown, the designer's cameras, and walking inside at eye height (live 2026-11-28
// the owner asked for walking and VR/AR). A small model is exported in the page with
// a roof and a camera named the way the warehouse session named its aisle camera.
// AR and VR buttons appear only where the browser offers them (Safari Quick Look,
// WebXR), so headless Chromium shows neither; the last case stubs the browser's answers.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const html=`<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<script type="importmap">{"imports":{"three":"/vendor/three@0.160.0/build/three.module.js","three/addons/":"/vendor/three@0.160.0/examples/jsm/"}}</script>
</head><body><div id="host" style="width:900px"></div></body></html>`;
(async()=>{let browser;try{
  browser=await PW.launch({headless:true,args:['--no-sandbox','--enable-unsafe-swiftshader']});
  const context=await browser.newContext({viewport:{width:960,height:800}}),page=await context.newPage(),errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  await page.route('**/*',route=>{
    const url=new URL(route.request().url());if(url.hostname!=='designer.test')return route.abort();
    if(url.pathname==='/')return route.fulfill({contentType:'text/html',body:html});
    let file=path.resolve(PUB,'.'+url.pathname);
    if(url.pathname.startsWith('/vendor/three@0.160.0/'))file=path.join(ROOT,'node_modules','three',url.pathname.slice('/vendor/three@0.160.0/'.length));
    if(!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
    return route.fulfill({contentType:url.pathname.endsWith('.css')?'text/css':'text/javascript',body:fs.readFileSync(file)});
  });
  await page.goto('https://designer.test/');
  await page.evaluate(async()=>{
    const THREE=await import('three');const {GLTFExporter}=await import('three/addons/exporters/GLTFExporter.js');
    const scene=new THREE.Scene(),material=new THREE.MeshStandardMaterial({color:0x8899aa});
    const box=(name,w,h,d,x,y,z)=>{const mesh=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),material);mesh.name=name;mesh.position.set(x,y,z);scene.add(mesh);};
    box('SLAB',40,.2,30,0,-.1,0);box('RACK_A01',1.2,6,20,-4,3,0);box('RACK_A02',1.2,6,20,4,3,0);box('ROOF',40,.3,30,0,10,0);
    const aisle=new THREE.PerspectiveCamera(60,1.5,.1,500);aisle.name='CAM_02_Forklift_Driver_Aisle_A01_A02';aisle.position.set(0,2.4,12);aisle.lookAt(0,2.4,0);scene.add(aisle);
    const top=new THREE.PerspectiveCamera(60,1.5,.1,500);top.name='CAM_01_Top';top.position.set(0,60,.1);top.lookAt(0,0,0);scene.add(top);
    const glb=await new GLTFExporter().parseAsync(scene,{binary:true});
    const {showDesignerModel}=await import('/app/ui/approved-viewer.mjs');
    window.dispose=await showDesignerModel(document.getElementById('host'),new Uint8Array(glb),{onFailure:message=>{window.failure=message;}});
  });
  const inspect=()=>page.evaluate(()=>document.getElementById('host').acsDesignerViewer.inspect());
  let state=await inspect();
  assert.deepEqual(state.buttons,['المنظر العام','إخفاء السطح','داخل الممر','من أعلى','تجوّل بالداخل','لقطة عالية الجودة'],'orbit, roof, the two cameras named in Arabic, walking and the still');
  assert.equal(state.cameras,2);assert.equal(state.roofs,1);assert.equal(state.roofShown,true);
  console.log('PASS: the designer model shows with its cameras named in Arabic, the roof control and walking');

  await page.click('text=إخفاء السطح');state=await inspect();
  assert.equal(state.roofShown,false,'the roof is hidden to see inside');
  await page.click('text=إظهار السطح');assert.equal((await inspect()).roofShown,true);
  console.log('PASS: the roof is hidden and shown');

  await page.click('text=تجوّل بالداخل');await page.waitForTimeout(300);state=await inspect();
  assert.equal(state.walking,true);
  const [x0,y0,z0]=state.camera;
  assert.ok(Math.abs(y0-(state.floor+state.eyeHeight))<1e-6,'eye height above the floor: '+y0);
  assert.ok(Math.abs(x0)<1e-6&&Math.abs(z0-12)<1e-6,'starts where the designer put the aisle camera: '+state.camera);
  assert.equal(await page.locator('.cw-walk-pad').count(),1,'a joystick for touch screens');
  await page.locator('canvas').focus().catch(()=>{});
  await page.keyboard.down('KeyW');await page.waitForTimeout(700);await page.keyboard.up('KeyW');await page.waitForTimeout(100);
  const [x1,y1,z1]=(await inspect()).camera;
  assert.ok(z1<z0-.5&&Math.abs(x1-x0)<.2&&Math.abs(y1-y0)<1e-6,'W walks forward along the aisle at eye height: '+[x1,y1,z1]);
  const pad=await page.locator('.cw-walk-pad').boundingBox();
  await page.mouse.move(pad.x+pad.width/2,pad.y+pad.height/2);await page.mouse.down();
  await page.mouse.move(pad.x+pad.width/2,pad.y+4,{steps:3});await page.waitForTimeout(500);await page.mouse.up();
  const [,,z2]=(await inspect()).camera;assert.ok(z2<z1-.3,'the joystick walks forward too: '+z2);
  console.log('PASS: walking starts in the aisle at eye height, and W and the joystick move forward');

  // A slow device walks as far for the same press: the walk counts the time held,
  // not the frames drawn (CI's software renderer once walked 0.498 m of 1.1).
  // Frames 400 ms apart, as on a software renderer: the key goes up between frames.
  await page.evaluate(()=>{window.__raf=window.requestAnimationFrame;window.requestAnimationFrame=cb=>setTimeout(()=>window.__raf(cb),400);});
  try{
    await page.keyboard.down('KeyW');await page.waitForTimeout(700);await page.keyboard.up('KeyW');await page.waitForTimeout(1300);
  }finally{await page.evaluate(()=>{window.requestAnimationFrame=window.__raf;});}
  await page.waitForTimeout(200);
  const [x3,y3,z3]=(await inspect()).camera;
  assert.ok(z3<z2-.7&&Math.abs(y3-y0)<1e-6,'at 2.5 frames a second W still walks the time it was held: '+[x3,y3,z3]+' from '+z2);
  // And no further: each frame holds the page 1.5 s, so the key's «up» waits behind a
  // frame. The time held is the events' own, not the time their handlers ran (CI 2026-12-03:
  // the visitor walk's 0.7 s press walked 2.33 m at 1 m/s). Walked back, the aisle is long.
  await page.evaluate(()=>{window.__raf=window.requestAnimationFrame;
    window.requestAnimationFrame=cb=>setTimeout(()=>window.__raf(t=>{cb(t);const end=performance.now()+1500;while(performance.now()<end){}}),400);});
  try{
    await page.keyboard.down('KeyS');await page.waitForTimeout(700);await page.keyboard.up('KeyS');await page.waitForTimeout(4600);
  }finally{await page.evaluate(()=>{window.requestAnimationFrame=window.__raf;});}
  await page.waitForTimeout(300);
  const [,y4,z4]=(await inspect()).camera;
  assert.ok(z4-z3>.7&&z4-z3<1.9&&Math.abs(y4-y0)<1e-6,'with frames holding the page 1.5 s a 0.7 s press at 1.6 m/s walks the time it was held: '+(z4-z3).toFixed(3)+' m');
  console.log('PASS: a slow device walks as far for the same press, and no further when a frame holds the page');

  await page.click('text=إنهاء التجول');state=await inspect();
  assert.equal(state.walking,false);assert.equal(await page.locator('.cw-walk-pad').count(),0,'leaving the walk removes its controls');
  assert.ok(state.buttons.includes('تجوّل بالداخل'));
  await page.evaluate(()=>window.dispose());
  assert.equal(await page.evaluate(()=>document.getElementById('host').acsDesignerViewer),undefined,'disposed');
  assert.deepEqual(errors,[],'no page errors');assert.equal(await page.evaluate(()=>window.failure||null),null);
  console.log('PASS: leaving the walk restores the orbit view, and disposal leaves nothing behind');

  // A villa as the pilot drew it (2026-11-28): storeys L0, L1, L2, no separate roof
  // and no cameras. The owner found only two buttons and «إخفاء السطح» doing nothing.
  await page.evaluate(async()=>{
    const THREE=await import('three');const {GLTFExporter}=await import('three/addons/exporters/GLTFExporter.js');
    const scene=new THREE.Scene(),material=new THREE.MeshStandardMaterial({color:0xddd5c8});
    const storey=(name,y)=>{const group=new THREE.Group();group.name=name;
      for(const [w,d,x,z] of [[16,.2,0,-6],[16,.2,0,6],[.2,12,-8,0],[.2,12,8,0],[.2,12,0,0]]){const wall=new THREE.Mesh(new THREE.BoxGeometry(w,3,d),material);wall.position.set(x,y+1.5,z);group.add(wall);}
      const slab=new THREE.Mesh(new THREE.BoxGeometry(16,.2,12),material);slab.position.set(0,y-.1,0);group.add(slab);scene.add(group);};
    storey('L0',0);storey('L1',3.2);storey('L2',6.4);
    const site=new THREE.Mesh(new THREE.BoxGeometry(30,.1,24),material);site.name='SITE';site.position.y=-.3;scene.add(site);
    const glb=await new GLTFExporter().parseAsync(scene,{binary:true});
    const {showDesignerModel}=await import('/app/ui/approved-viewer.mjs');
    window.dispose=await showDesignerModel(document.getElementById('host'),new Uint8Array(glb),{onFailure:message=>{window.failure=message;}});
  });
  state=await inspect();
  assert.deepEqual(state.buttons.filter(b=>!['الأرضي','الأول','الثاني'].includes(b)),['المنظر العام','إخفاء السطح','من أعلى','الجهة الأخرى','تجوّل بالداخل','لقطة عالية الجودة'],
    'a model without cameras gets a view from above and from the other side, and the roof button');
  assert.deepEqual(state.floors.map(f=>f.label),['الأرضي','الأول','الثاني']);
  assert.deepEqual(await page.locator('.cw-designer-viewer-floors button').allTextContents(),['الأرضي','الأول','الثاني']);
  const top=state.floors[2].floor;
  await page.click('text=إخفاء السطح');state=await inspect();
  assert.ok(Math.abs(state.cut-(top+1.4))<1e-6,'without a separate roof, the top floor is cut at plan height: '+state.cut);
  await page.click('text=إظهار السطح');assert.equal((await inspect()).cut,null,'and shown whole again');
  await page.click('.cw-designer-viewer-floors >> text=الأول');state=await inspect();
  assert.ok(Math.abs(state.cut-(state.floors[1].floor+1.4))<1e-6,'a floor is cut at plan height: '+state.cut);
  assert.equal(await page.locator('.cw-designer-viewer-floors button[aria-pressed=true]').textContent(),'الأول');
  // Audit UX3D-05: «إخفاء السطح» on a floor view kept the whole building's roof state and
  // brought the whole building back; now the floor stays cut, and so after «إظهار السطح».
  const floorCut=state.cut;
  await page.click('text=إخفاء السطح');state=await inspect();
  assert.equal(state.cut,floorCut,'the roof button on a floor view keeps that floor: '+state.cut);
  assert.equal(await page.locator('.cw-designer-viewer-floors button[aria-pressed=true]').textContent(),'الأول');
  await page.click('text=إظهار السطح');assert.equal((await inspect()).cut,floorCut,'and showing the roof again keeps it too');
  await page.click('text=المنظر العام');assert.equal((await inspect()).cut,null);
  await page.click('text=تجوّل بالداخل');state=await inspect();
  // Launch test C-7: the eye is 1.6 m above the floor's top face (the slab top, 0.00),
  // not above the storey's lowest part (the slab's underside, −0.20).
  assert.ok(Math.abs(state.floors[0].floor+.2)<1e-6,'the ground storey reaches down to its slab underside: '+state.floors[0].floor);
  assert.ok(Math.abs(state.floor)<1e-6&&Math.abs(state.camera[1]-state.eyeHeight)<1e-6&&Math.abs(state.camera[0])<1e-6&&Math.abs(state.camera[2])<1e-6,
    'with no camera inside, the walk starts in the middle of the ground floor, the eye 1.6 m above its floor: '+state.camera+' on '+state.floor);
  await page.click('text=إنهاء التجول');await page.evaluate(()=>window.dispose());

  // Audit FA-03: a designer model that carries its own pictures (textures inside the .glb).
  // three reads them from blob: addresses with fetch() where the browser has
  // createImageBitmap, and the site's connect-src does not allow blob:. The page is now
  // served under the site's own Content-Security-Policy; the pictures must still load.
  const toml=fs.readFileSync(path.join(ROOT,'netlify.toml'),'utf8');
  const csp=toml.match(/Content-Security-Policy = "([^"]+)"/)[1].replace(/script-src [^;]+/,"script-src 'self' 'unsafe-inline'");
  assert.match(csp,/connect-src 'self' https:\/\/acs-engine\.onrender\.com;/,'the site CSP as deployed');
  const strict=await context.newPage(),blocked=[],textureErrors=[];
  strict.on('console',m=>{if(/Couldn't load texture|Refused to connect/i.test(m.text()))textureErrors.push(m.text());});
  strict.on('pageerror',error=>errors.push(error.message));
  await strict.route('**/*',route=>{
    const url=new URL(route.request().url());
    if(url.hostname!=='designer.test')return route.abort();
    if(url.pathname==='/')return route.fulfill({contentType:'text/html',headers:{'Content-Security-Policy':csp},body:html});
    let file=path.resolve(PUB,'.'+url.pathname);
    if(url.pathname.startsWith('/vendor/three@0.160.0/'))file=path.join(ROOT,'node_modules','three',url.pathname.slice('/vendor/three@0.160.0/'.length));
    if(!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
    return route.fulfill({contentType:url.pathname.endsWith('.css')?'text/css':'text/javascript',body:fs.readFileSync(file)});
  });
  await strict.goto('https://designer.test/');
  await strict.evaluate(()=>document.addEventListener('securitypolicyviolation',e=>{(window.violations=window.violations||[]).push(e.violatedDirective+' '+e.blockedURI);}));
  const pictures=await strict.evaluate(async()=>{
    const THREE=await import('three');const {GLTFExporter}=await import('three/addons/exporters/GLTFExporter.js');
    const canvas=document.createElement('canvas');canvas.width=canvas.height=16;
    const g=canvas.getContext('2d');g.fillStyle='#b5651d';g.fillRect(0,0,16,16);g.fillStyle='#fff';g.fillRect(0,0,8,8);
    const map=new THREE.CanvasTexture(canvas),scene=new THREE.Scene();
    const crate=new THREE.Mesh(new THREE.BoxGeometry(2,2,2),new THREE.MeshStandardMaterial({map}));crate.name='CRATE';scene.add(crate);
    const glb=await new GLTFExporter().parseAsync(scene,{binary:true});
    const {GLTFLoader}=await import('three/addons/loaders/GLTFLoader.js');
    const images=JSON.parse(new TextDecoder().decode(new Uint8Array(glb,20,new DataView(glb).getUint32(12,true)))).images||[];
    const {showDesignerModel}=await import('/app/ui/approved-viewer.mjs');
    window.dispose=await showDesignerModel(document.getElementById('host'),new Uint8Array(glb),{onFailure:message=>{window.failure=message;}});
    await new Promise(r=>setTimeout(r,800));
    return {images:images.length,violations:window.violations||[],failure:window.failure||null};
  });
  assert.equal(pictures.images,1,'the model carries one picture inside the file');
  assert.deepEqual(pictures.violations,[],'no request blocked by the site CSP');
  assert.deepEqual(textureErrors,[],'every picture inside the model loads');
  assert.equal(pictures.failure,null);
  await strict.evaluate(()=>window.dispose());await strict.close();
  console.log('PASS: a designer model with its own pictures loads under the site CSP (audit FA-03)');
  assert.deepEqual(errors,[],'no page errors');
  console.log('PASS: a villa without roof or cameras gets views, floors cut at plan height, a working roof button, and a ground-floor walk');

  // On a phone (390×844) with the signed-in page's stylesheet, where the browser offers AR and VR:
  // V-03, UX3D-10: the stage is about 60% of the screen and the view buttons one row that scrolls
  // sideways, so the page scrolls beside the model, while a drag on the model still orbits up and down.
  // UX3D-14: the camera buttons' hints are Arabic, and a camera named RoofHidden or Interior hides the roof.
  // SLC-11: a word on the room around and the model's scale before the first AR or VR start; «ابدأ»
  // starts it, «إلغاء» and Esc do not, and a later start goes straight in.
  // UX3D-13: closing the viewer gives its WebGL context back.
  const phoneHtml=html.replace('<script type="importmap">','<link rel="stylesheet" href="/app/styles/connected-workspace.css"><script type="importmap">')
    .replace('<div id="host" style="width:900px"></div>','<main id="designWorkspace"><div id="host"></div><p>ما بعد العارض</p></main>');
  const phoneContext=await browser.newContext({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
  await phoneContext.addInitScript(()=>{
    window.xrAsked=[];
    const fake={isSessionSupported:async()=>true,requestSession:async mode=>{window.xrAsked.push(mode);throw new DOMException('No device in this test','NotSupportedError');}};
    if(navigator.xr)Object.assign(navigator.xr,fake);
    else Object.defineProperty(Navigator.prototype,'xr',{configurable:true,get:()=>({...fake,addEventListener(){},removeEventListener(){}})});
  });
  const phone=await phoneContext.newPage();phone.on('pageerror',error=>errors.push(error.message));
  await phone.route('**/*',route=>{
    const url=new URL(route.request().url());if(url.hostname!=='designer.test')return route.abort();
    if(url.pathname==='/')return route.fulfill({contentType:'text/html',body:phoneHtml});
    let file=path.resolve(PUB,'.'+url.pathname);
    if(url.pathname.startsWith('/vendor/three@0.160.0/'))file=path.join(ROOT,'node_modules','three',url.pathname.slice('/vendor/three@0.160.0/'.length));
    if(!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
    return route.fulfill({contentType:url.pathname.endsWith('.css')?'text/css':'text/javascript',body:fs.readFileSync(file)});
  });
  await phone.goto('https://designer.test/');
  const words=await phone.evaluate(async()=>{
    const THREE=await import('three');const {GLTFExporter}=await import('three/addons/exporters/GLTFExporter.js');
    const scene=new THREE.Scene(),material=new THREE.MeshStandardMaterial({color:0xddd5c8});
    for(const [name,y] of [['L0',0],['L1',3.2]]){const group=new THREE.Group();group.name=name;scene.add(group);
      for(const [w,d,x,z] of [[16,.2,0,-6],[16,.2,0,6],[.2,12,-8,0],[.2,12,8,0]]){const wall=new THREE.Mesh(new THREE.BoxGeometry(w,3,d),material);wall.position.set(x,y+1.5,z);group.add(wall);}
      const slab=new THREE.Mesh(new THREE.BoxGeometry(16,.2,12),material);slab.position.set(0,y-.1,0);group.add(slab);}
    const roof=new THREE.Mesh(new THREE.BoxGeometry(16,.3,12),material);roof.name='ROOF';roof.position.y=6.5;scene.add(roof);
    const cam=(name,x,y,z,tx,ty,tz)=>{const c=new THREE.PerspectiveCamera(60,1.5,.1,500);c.name=name;c.position.set(x,y,z);c.lookAt(tx,ty,tz);scene.add(c);};
    cam('CAM_01_Top_RoofHidden',0,60,.1,0,0,0);cam('CAM_02_Interior_Hall',-4,1.6,0,4,1.6,0);cam('CAM_03_Exterior_South',0,1.6,-25,0,3,0);
    const glb=await new GLTFExporter().parseAsync(scene,{binary:true});
    const viewer=await import('/app/ui/approved-viewer.mjs');
    window.dispose=await viewer.showDesignerModel(document.getElementById('host'),new Uint8Array(glb),{onFailure:message=>{window.failure=message;}});
    return {care:viewer.XR_CARE,failure:viewer.XR_FAILURE};
  });
  assert.equal(words.care,'انتبه لمحيطك أثناء التجوّل؛ المجسّم للعرض فقط وأبعاده تقريبية.');
  const vr=phone.getByRole('button',{name:'نظارة الواقع الافتراضي (VR)',exact:true}),ar=phone.getByRole('button',{name:'ضعه أمامك (AR)',exact:true});
  await vr.waitFor({state:'attached'});await ar.waitFor({state:'attached'});
  const phoneInspect=()=>phone.evaluate(()=>document.getElementById('host').acsDesignerViewer.inspect());
  const layout=await phone.evaluate(()=>{
    const box=s=>{const e=document.querySelector(s),r=e.getBoundingClientRect();return {top:r.top,height:r.height,scrollWidth:e.scrollWidth,clientWidth:e.clientWidth};};
    return {bar:box('.cw-designer-viewer-bar'),floors:box('.cw-designer-viewer-floors'),stage:box('.cw-designer-viewer-stage'),
      touch:getComputedStyle(document.querySelector('.cw-designer-viewer-stage canvas')).touchAction,height:innerHeight,
      hints:[...document.querySelectorAll('.cw-designer-viewer-bar button')].map(b=>[b.textContent,b.title])};
  });
  assert.ok(Math.abs(layout.stage.height-.6*layout.height)<2,'the stage is about 60% of a phone screen: '+layout.stage.height+' of '+layout.height);
  assert.ok(layout.bar.height<60&&layout.bar.scrollWidth>layout.bar.clientWidth,'the view buttons are one row that scrolls sideways: '+JSON.stringify(layout.bar));
  assert.ok(layout.floors.height<60,'and the floors one row: '+JSON.stringify(layout.floors));
  assert.ok(layout.stage.top+layout.stage.height<layout.height,'the page shows below the model, where a swipe scrolls it');
  assert.equal(layout.touch,'none','a drag on the model is the model\'s');
  const stageBox=await phone.locator('.cw-designer-viewer-stage').boundingBox(),before=(await phoneInspect()).camera;
  const cdp=await phoneContext.newCDPSession(phone),tx=stageBox.x+stageBox.width/2,ty=stageBox.y+stageBox.height/2;
  await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:tx,y:ty}]});
  for(let k=1;k<=6;k++)await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:tx,y:ty+k*15}]});
  await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});await phone.waitForTimeout(200);
  const after=(await phoneInspect()).camera;
  assert.ok(Math.abs(after[1]-before[1])>1,'a finger dragged down the model still tilts it: '+before[1]+' → '+after[1]);
  assert.equal(await phone.evaluate(()=>scrollY),0,'and does not scroll the page');
  console.log('PASS: on a phone the stage is 60% of the screen, the view buttons one sideways row, and a vertical drag still orbits (audit V-03, UX3D-10)');

  const hints=Object.fromEntries(layout.hints);
  for(const [text,hint] of layout.hints)assert.doesNotMatch(hint,/[A-Za-z]/,'an Arabic hint on «'+text+'»: '+hint);
  assert.equal(hints['من أعلى'],'من أعلى، دون السطح');assert.equal(hints['من الداخل'],'من الداخل، دون السطح');assert.equal(hints['من الخارج'],'من الخارج');
  const roofButton=()=>phone.locator('.cw-designer-viewer-bar button',{hasText:'السطح'});
  await phone.getByRole('button',{name:'من أعلى',exact:true}).click();
  assert.equal((await phoneInspect()).roofShown,false,'the RoofHidden camera hides the roof');
  assert.equal(await roofButton().textContent(),'إظهار السطح');assert.equal(await roofButton().getAttribute('aria-pressed'),'true');
  await roofButton().click();assert.equal((await phoneInspect()).roofShown,true,'and «إظهار السطح» brings it back');
  await phone.getByRole('button',{name:'من الخارج',exact:true}).click();
  assert.equal((await phoneInspect()).roofShown,true,'an outside camera leaves the roof as it is');
  await phone.getByRole('button',{name:'من الداخل',exact:true}).click();
  assert.equal((await phoneInspect()).roofShown,false,'the Interior camera looks without the roof');
  await phone.getByRole('button',{name:'المنظر العام',exact:true}).click();assert.equal((await phoneInspect()).roofShown,true);
  console.log('PASS: the designer cameras\' hints are Arabic, and RoofHidden and Interior cameras hide the roof (audit UX3D-14)');

  const care=phone.locator('.cw-designer-viewer-stage>.cw-xr-care');
  await ar.click();
  await care.waitFor({state:'visible'});
  assert.equal(await care.locator('p').textContent(),words.care,'the notice before AR');
  assert.deepEqual(await care.locator('button').allTextContents(),['ابدأ','إلغاء']);
  const careBox=await care.boundingBox();assert.ok(careBox.y>=0&&careBox.y+careBox.height<=layout.height&&careBox.x>=0&&careBox.x+careBox.width<=390,'on screen: '+JSON.stringify(careBox));
  assert.deepEqual(await phone.evaluate(()=>window.xrAsked),[],'nothing starts before «ابدأ»');
  await phone.keyboard.press('Escape');assert.equal(await care.count(),0,'Esc closes it');
  await ar.click();await care.locator('button',{hasText:'إلغاء'}).click();
  assert.equal(await care.count(),0);assert.deepEqual(await phone.evaluate(()=>window.xrAsked),[],'«إلغاء» starts nothing');
  await ar.click();await care.locator('button',{hasText:'ابدأ'}).click();
  await phone.waitForFunction(()=>window.failure);
  assert.deepEqual(await phone.evaluate(()=>window.xrAsked),['immersive-ar'],'«ابدأ» starts AR');
  assert.equal(await phone.evaluate(()=>window.failure),words.failure['immersive-ar'],'a device that cannot start says so');
  assert.equal(await care.count(),0);
  await vr.click();await phone.waitForFunction(()=>window.xrAsked.length===2);
  assert.equal(await care.count(),0,'read once, the notice does not come back in this visit');
  assert.deepEqual(await phone.evaluate(()=>window.xrAsked),['immersive-ar','immersive-vr'],'VR starts straight away');
  console.log('PASS: a word on the room around and the model\'s scale before the first AR or VR start, never in the way after (audit SLC-11)');

  const lost=await phone.evaluate(()=>{
    const canvas=document.querySelector('#host canvas'),gl=canvas.getContext('webgl2')||canvas.getContext('webgl'),open=gl.isContextLost();
    window.dispose();return {open,closed:gl.isContextLost()};
  });
  assert.deepEqual(lost,{open:false,closed:true},'closing the viewer gives its WebGL context back');
  assert.deepEqual(errors,[],'no page errors');
  await phoneContext.close();
  console.log('PASS: closing the designer viewer gives its WebGL context back (audit UX3D-13)');

  // Audit TC-09: AR and VR are offered only where the browser says it opens them, and
  // headless Chromium opens neither. Here the browser's answers are stubbed before the
  // page loads: WebXR's isSessionSupported(mode), and Safari's rel="ar" (Quick Look).
  const AR='ضعه أمامك (AR)',VR='نظارة الواقع الافتراضي (VR)',QUICK_LOOK='شاهده في مكانك (AR)';
  const offered=async(browserSays)=>{
    const xr=await context.newPage();xr.on('pageerror',error=>errors.push(error.message));
    await xr.route('**/*',route=>{
      const url=new URL(route.request().url());if(url.hostname!=='designer.test')return route.abort();
      if(url.pathname==='/')return route.fulfill({contentType:'text/html',body:html});
      let file=path.resolve(PUB,'.'+url.pathname);
      if(url.pathname.startsWith('/vendor/three@0.160.0/'))file=path.join(ROOT,'node_modules','three',url.pathname.slice('/vendor/three@0.160.0/'.length));
      if(!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
      return route.fulfill({contentType:url.pathname.endsWith('.css')?'text/css':'text/javascript',body:fs.readFileSync(file)});
    });
    await xr.addInitScript(says=>{
      if(says.quickLook){const supports=DOMTokenList.prototype.supports;DOMTokenList.prototype.supports=function(token){return token==='ar'||supports.call(this,token);};}
      const answer={'immersive-ar':says.ar,'immersive-vr':says.vr};
      Object.defineProperty(navigator,'xr',{configurable:true,value:says.webxr?{
        isSessionSupported:mode=>answer[mode]==='refuse'?Promise.reject(new DOMException('no answer','SecurityError')):Promise.resolve(answer[mode]===true),
        requestSession:mode=>{window.asked=(window.asked||[]).concat(mode);return Promise.reject(new DOMException('no device','NotSupportedError'));}}:undefined});
    },browserSays);
    await xr.goto('https://designer.test/');
    const buttons=await xr.evaluate(async()=>{
      const THREE=await import('three');const {GLTFExporter}=await import('three/addons/exporters/GLTFExporter.js');
      const scene=new THREE.Scene(),slab=new THREE.Mesh(new THREE.BoxGeometry(12,.2,10),new THREE.MeshStandardMaterial({color:0x99aabb}));slab.name='SLAB';scene.add(slab);
      const {showDesignerModel}=await import('/app/ui/approved-viewer.mjs');
      window.dispose=await showDesignerModel(document.getElementById('host'),new Uint8Array(await new GLTFExporter().parseAsync(scene,{binary:true})),{onFailure:message=>{window.failure=message;}});
      await new Promise(r=>setTimeout(r,100));
      return document.getElementById('host').acsDesignerViewer.inspect().buttons;
    });
    return {xr,offers:buttons.filter(b=>[AR,VR,QUICK_LOOK].includes(b))};
  };
  for(const [says,expected,label] of [
    [{webxr:true,ar:true,vr:false},[AR],'a phone with WebXR AR (Android, ARCore)'],
    [{webxr:true,ar:false,vr:true},[VR],'a VR headset'],
    [{webxr:true,ar:true,vr:true},[AR,VR],'a headset with passthrough AR'],
    [{webxr:true,ar:false,vr:false},[],'WebXR that opens neither'],
    [{webxr:true,ar:'refuse',vr:'refuse'},[],'WebXR that will not answer'],
    [{webxr:false,quickLook:true},[QUICK_LOOK],'an iPhone (Quick Look)'],
    [{webxr:false},[],'neither WebXR nor Quick Look']]){
    const {xr,offers}=await offered(says);
    assert.deepEqual([...offers].sort(),[...expected].sort(),label+' is offered '+JSON.stringify(expected)+', not '+JSON.stringify(offers));
    if(says.ar===true&&!says.vr){
      // The browser offered AR, then refuses the session: the page says so and leaves nothing on screen.
      // SLC-11: the first AR start of a visit shows the notice; «ابدأ» starts the session.
      await xr.click('text='+AR);
      await xr.locator('.cw-xr-care button',{hasText:'ابدأ'}).click();
      await xr.waitForFunction(()=>window.failure);
      assert.deepEqual(await xr.evaluate(()=>window.asked),['immersive-ar']);
      assert.equal(await xr.evaluate(()=>window.failure),'تعذّر بدء الواقع المعزز على هذا الجهاز. يمكنك مشاهدة المجسّم هنا أو تنزيله من ملفات التصميم.');
      assert.equal(await xr.locator('.acs-xr-exit').count(),0,'the exit button of a session that did not start is removed');
    }
    await xr.evaluate(()=>window.dispose());await xr.close();
  }
  assert.deepEqual(errors,[],'no page errors');
  console.log('PASS: AR and VR are offered as the browser answers (WebXR AR, VR, both, neither, no answer; Quick Look), and a refused session is told (audit TC-09)');
}catch(error){console.error(error);process.exitCode=1;}finally{await browser?.close();}})();
