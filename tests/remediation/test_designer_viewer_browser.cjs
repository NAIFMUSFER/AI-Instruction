'use strict';
// The ACS Designer's own model in real Three/WebGL: orbit views, the roof hidden or
// shown, the designer's cameras, and walking inside at eye height (live 2026-11-28
// the owner asked for walking and VR/AR). A small model is exported in the page with
// a roof and a camera named the way the warehouse session named its aisle camera.
// AR and VR buttons appear only where the browser offers them (Safari Quick Look,
// WebXR), so headless Chromium shows neither.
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
  assert.deepEqual(state.buttons,['المنظر العام','إخفاء السقف','داخل الممر','من أعلى','تجوّل بالداخل'],'orbit, roof, the two cameras named in Arabic, and walking');
  assert.equal(state.cameras,2);assert.equal(state.roofs,1);assert.equal(state.roofShown,true);
  console.log('PASS: the designer model shows with its cameras named in Arabic, the roof control and walking');

  await page.click('text=إخفاء السقف');state=await inspect();
  assert.equal(state.roofShown,false,'the roof is hidden to see inside');
  await page.click('text=إظهار السقف');assert.equal((await inspect()).roofShown,true);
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

  await page.click('text=إنهاء التجول');state=await inspect();
  assert.equal(state.walking,false);assert.equal(await page.locator('.cw-walk-pad').count(),0,'leaving the walk removes its controls');
  assert.ok(state.buttons.includes('تجوّل بالداخل'));
  await page.evaluate(()=>window.dispose());
  assert.equal(await page.evaluate(()=>document.getElementById('host').acsDesignerViewer),undefined,'disposed');
  assert.deepEqual(errors,[],'no page errors');assert.equal(await page.evaluate(()=>window.failure||null),null);
  console.log('PASS: leaving the walk restores the orbit view, and disposal leaves nothing behind');
}catch(error){console.error(error);process.exitCode=1;}finally{await browser?.close();}})();
