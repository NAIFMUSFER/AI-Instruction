'use strict';
// Launch test round 1 (2026-12-02), the approved 3D and the designer's 3D in real
// Three/WebGL, on the saved live clinic and warehouse (tests/remediation/fixtures/
// launch_round1, read by read-only SQL; compiled by launch_viewer_fixtures.py):
//  W-2  the approved 3D faces the street the design states (site.streets, else its
//       street assumption): «مستوى الشارع» and «منظور خارجي» look from it and the walk
//       starts at the main entrance on it, not at the warehouse's rear emergency exit;
//  C-2  the clinic's ramp and steps are not planted as garden, and its floor stands on
//       its plinth over the −0.45 ground;
//  C-7  the designer-model walk stands on the floor (the eye 1.6 m above it), not on
//       the storey's lowest part at the natural ground;
//  V-2/C-15  «تجوّل بالداخل» keeps the view, its pad and its advice on screen at
//       1440×900 and 393×852 under a page of content and a full bar of buttons.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');const PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const output=fs.mkdtempSync(path.join(os.tmpdir(),'acs-launch-3d-'));
execFileSync(process.env.PYTHON||'python',['tests/remediation/launch_viewer_fixtures.py',output],{cwd:ROOT,stdio:'inherit'});
const fixtures=Object.fromEntries(JSON.parse(fs.readFileSync(path.join(output,'launch_fixtures.json'),'utf8')).map(row=>[row.name,row]));
const html=`<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/app/styles/connected-workspace.css"><script type="importmap">{"imports":{"three":"/vendor/three@0.160.0/build/three.module.js","three/addons/":"/vendor/three@0.160.0/examples/jsm/"}}</script></head><body><main id="designWorkspace"><h1>المخطط المعتمد</h1><p style="height:260px">اختبار الإطلاق — نماذج محفوظة، لا توليد بالذكاء</p><div id="cwViewer"></div><p style="height:900px">ما بعد العارض</p></main></body></html>`;
async function open(browser,viewport){
 const context=await browser.newContext({viewport,reducedMotion:'reduce'}),page=await context.newPage(),errors=[];
 page.on('pageerror',error=>errors.push(error.message));
 await page.route('**/*',route=>{
  const url=new URL(route.request().url());if(url.hostname!=='launch.test')return route.abort();
  if(url.pathname==='/')return route.fulfill({contentType:'text/html',body:html});
  let file=path.resolve(PUB,'.'+url.pathname);
  if(url.pathname.startsWith('/vendor/three@0.160.0/'))file=path.join(ROOT,'node_modules','three',url.pathname.slice('/vendor/three@0.160.0/'.length));
  if(!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
  return route.fulfill({contentType:url.pathname.endsWith('.css')?'text/css':'text/javascript',body:fs.readFileSync(file)});
 });
 await page.goto('https://launch.test/');
 return {context,page,errors};
}
async function showApproved(page,fixture,{streets=true,assumptions=true,plotStreets=null}={}){
 const bytes=[...fs.readFileSync(path.join(output,fixture.gltf))];
 const projections=fixture.projections.map(p=>streets?p:{...p,site:Object.fromEntries(Object.entries(p.site).filter(([key])=>key!=='streets'))});
 await page.evaluate(async({bytes,revision,projections,assumptions,plotStreets})=>{
  const host=document.getElementById('cwViewer');window.fixtureDispose?.();host.replaceChildren();
  const {showApprovedGLTF}=await import('/app/ui/approved-viewer.mjs');
  window.fixtureDispose=await showApprovedGLTF(host,new Uint8Array(bytes),revision,{projections,assumptions,streets:plotStreets,onFailure:message=>{window.failure=message;}});
 },{bytes,revision:fixture.revision,projections,assumptions:Array.isArray(assumptions)?assumptions:assumptions?fixture.assumptions:[],plotStreets});
 await page.locator('#cwViewer canvas').waitFor({state:'visible'});
}
const inspect=page=>page.evaluate(()=>document.querySelector('#cwViewer').acsViewer.inspect());
async function view(page,name){
 await page.locator('[data-view="'+name+'"]').click();
 await page.waitForFunction(()=>!document.querySelector('#cwViewer').acsViewer.activeAnimation);
 return inspect(page);
}
const inViewport=(box,size)=>box&&box.y>=-1&&box.y+box.height<=size.height+1&&box.x>=-1&&box.x+box.width<=size.width+1;

(async()=>{let browser;try{
 browser=await PW.launch({headless:true,args:['--no-sandbox','--enable-unsafe-swiftshader']});
 {
  const {context,page,errors}=await open(browser,{width:1440,height:900});
  // W-2: the warehouse's street is on the south (+z).
  const warehouse=fixtures.warehouse_v1;
  for(const [label,options] of [['site.streets',{streets:true,assumptions:false}],['the street assumption',{streets:false,assumptions:true}]]){
   await showApproved(page,warehouse,options);
   let state=await inspect(page);
   assert.equal(state.presentation.entranceSide,'pz','the warehouse faces its south street, from '+label+': '+state.presentation.entranceSide);
   state=await view(page,'street');
   const box=state.framedBounds;assert.ok(box,'the street view frames the building');
   assert.ok(state.camera[2]>box.max[2],'«مستوى الشارع» stands south of the building, on the street: camera z '+state.camera[2]+' > '+box.max[2]+' ('+label+')');
   state=await view(page,'exterior');
   assert.ok(state.camera[2]>(state.framedBounds.min[2]+state.framedBounds.max[2])/2,'«منظور خارجي» looks from the street side: camera z '+state.camera[2]+' ('+label+')');
   await page.locator('#cwViewer button',{hasText:'تجوّل'}).first().click();state=await inspect(page);
   assert.equal(state.presentation.walkDoor,'DOOR|F0|level_0_lobby_1|0','the walk starts at the main entrance (the lobby\'s street door), not a rear exit: '+state.presentation.walkDoor);
   assert.ok(state.camera[2]>46.2&&state.camera[2]<52,'the walker stands in front of the south entrance: '+state.camera);
   await page.locator('#cwViewer button',{hasText:'إنهاء التجول'}).click();
  }
  console.log('PASS W-2: the warehouse\'s approved 3D faces its south street (site.streets or the assumption); the street and exterior views look from it and the walk starts at the lobby\'s street door');
  // Final audit FA-8 (an apartment on streets S then E; here the warehouse with those streets): the site carried no streets and the first
  // street assumption was «الشارع الثاني (الشرق)», so «مستوى الشارع» and the album faced a side
  // with no door; and the street view's level look at eye height cut the roof or left half the
  // frame ground. Now it stands at eye height and looks up at the whole building, framed to its margin.
  const second='افتراض: ارتداد على الشارع الثاني (الشرق) 3 م بافتراض عرضه 15 م — §4-2-4 (4): الشوارع الخلفية والجانبية خمس عرض الشارع ولا يقل عن 2 م.';
  for(const [label,options] of [['the front setback',{streets:false,assumptions:[second,'افتراض: ارتداد أمامي (الجنوب) 4 م — §4-2-4 (4): خمس عرض الشارع ولا يقل عن 3 م.']}],
    ['the plot rules\' streets',{streets:false,assumptions:[second],plotStreets:['S']}]]){
   await showApproved(page,warehouse,options);
   let state=await inspect(page);
   assert.equal(state.presentation.entranceSide,'pz','not the second street, from '+label+': '+state.presentation.entranceSide);
   state=await view(page,'street');
   const box=state.framedBounds;
   assert.ok(state.camera[2]>box.max[2]&&Math.abs(state.camera[1]-(box.min[1]+1.65))<.01,'«مستوى الشارع» stands at eye height on the south street ('+label+'): '+state.camera);
   assert.ok(state.target[1]>state.camera[1]+.5,'and looks up at the facade, not level: '+state.target+' from '+state.camera);
   const shown=await page.evaluate(async()=>{const stats=document.querySelector('#cwViewer').acsViewer.inspect(),THREE=await import('three');
    const camera=new THREE.PerspectiveCamera(stats.fov,stats.aspect,.001,1e4);camera.position.fromArray(stats.camera);camera.lookAt(new THREE.Vector3().fromArray(stats.target));camera.updateMatrixWorld();
    const [min,max]=[stats.framedBounds.min,stats.framedBounds.max];let low=1,high=-1,left=1,right=-1;
    for(const x of [min[0],max[0]])for(const y of [min[1],max[1]])for(const z of [min[2],max[2]]){const p=new THREE.Vector3(x,y,z).project(camera);low=Math.min(low,p.y);high=Math.max(high,p.y);left=Math.min(left,p.x);right=Math.max(right,p.x);}
    return {low,high,left,right};});
   assert.ok(shown.high<=1.001&&shown.low>=-1.001&&shown.left>=-1.001&&shown.right<=1.001,'the whole facade, roof included: '+JSON.stringify(shown));
   assert.ok(Math.max(-shown.low,shown.high,-shown.left,shown.right)>.85,'and the building reaches the frame\'s margin, not a small view: '+JSON.stringify(shown));
  }
  console.log('PASS FA-8: without site.streets the 3D faces the plot rules\' street or the front setback\'s, not the corner\'s second street; «مستوى الشارع» looks up at the whole facade from eye height');

  // C-2: the clinic's ramp and steps are themselves, nothing is planted on them, and the floor stands on a plinth.
  const clinic=fixtures.clinic_v1;await showApproved(page,clinic);
  let state=await inspect(page);
  assert.equal(state.presentation.entranceSide,'nz','the clinic faces its north street');
  const site=clinic.projections[0].site,rect=id=>site.features.find(f=>f.id===id).rect;
  const access=['ramp_entry','ramp_waste','steps_entry','steps_exit'].map(rect);
  state=await inspect(page);
  const plants=[...state.plants.palms,...state.plants.trees,...state.plants.shrubs];
  const on=(p,[x,z,w,d])=>p[0]>x&&p[0]<x+w&&p[1]>z&&p[1]<z+d;
  assert.equal(plants.filter(p=>access.some(r=>on(p,r))).length,0,'no palm, tree or shrub stands on a ramp or steps');
  await page.locator('#cwViewer button',{hasText:'تجوّل'}).first().click();state=await inspect(page);
  assert.ok(/^DOOR\|F0\|level_0_entrance_1\|/.test(state.presentation.walkDoor||''),'the clinic walk starts at its entrance door: '+state.presentation.walkDoor);
  assert.ok(state.camera[2]<3,'in front of the north entrance, on the street side: '+state.camera);
  await page.locator('#cwViewer button',{hasText:'إنهاء التجول'}).click();
  console.log('PASS C-2 (3D): nothing is planted on the clinic\'s ramp and steps, and its walk starts at the street entrance');
  assert.deepEqual(errors,[],'no page errors');
  await page.evaluate(()=>window.fixtureDispose?.());await context.close();
 }
 // C-7, V-2/C-15: the designer's model as the clinic's designer delivered it: storey L0
 // from its slab on the −0.45 ground to its walls, floors at 0.00, six cameras.
 for(const viewport of [{width:1440,height:900},{width:393,height:852}]){
  const {context,page,errors}=await open(browser,viewport);
  await page.evaluate(async()=>{
   const THREE=await import('three');const {GLTFExporter}=await import('three/addons/exporters/GLTFExporter.js');
   const scene=new THREE.Scene(),mat=name=>{const m=new THREE.MeshStandardMaterial({color:0xd8d2c6});m.name=name;return m;};
   const L0=new THREE.Group();L0.name='L0';scene.add(L0);
   const box=(group,name,material,w,h,d,x,y,z)=>{const mesh=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),mat(material));mesh.name=name;mesh.position.set(x,y,z);group.add(mesh);};
   box(L0,'L0_slab','slab',14.2,.43,17.2,9,-.235,11.5);
   box(L0,'L0_floor_public','floor_public',14,.02,17,9,-.01,11.5);
   for(const [w,d,x,z] of [[14.2,.2,9,3],[14.2,.2,9,20],[.2,17,2,11.5],[.2,17,16,11.5],[.2,8,8,9]])box(L0,'L0_wall_ext','wall_ext',w,3.4,d,x,1.7,z);
   const roof=new THREE.Group();roof.name='ROOF';scene.add(roof);box(roof,'ROOF_roof','roof',14.2,.2,17.2,9,3.5,11.5);
   const site=new THREE.Group();site.name='SITE';scene.add(site);box(site,'SITE_ground','ground',18,.1,22,9,-.5,11);
   const camera=(name,x,y,z,tx,tz)=>{const c=new THREE.PerspectiveCamera(60,1.5,.1,500);c.name=name;c.position.set(x,y,z);c.lookAt(tx,y,tz);scene.add(c);};
   camera('CAM_01_من أعلى',9,40,11.6,9,11.5);camera('CAM_02_المدخل',9,1.6,4.5,9,10);camera('CAM_03_الاستقبال',6.5,1.6,7,6.5,9);
   camera('CAM_04_الممر الرئيسي',9,1.6,9,9,13);camera('CAM_05_ممر العيادات',6,1.6,15,12,15);camera('CAM_06_من الخارج',9,1.6,-8,9,10);
   const glb=await new GLTFExporter().parseAsync(scene,{binary:true});
   const {showDesignerModel}=await import('/app/ui/approved-viewer.mjs');
   window.dispose=await showDesignerModel(document.getElementById('cwViewer'),new Uint8Array(glb),{onFailure:message=>{window.failure=message;}});
  });
  const inspectDesigner=()=>page.evaluate(()=>document.getElementById('cwViewer').acsDesignerViewer.inspect());
  let state=await inspectDesigner();
  assert.ok(Math.abs(state.storeyFloor+.45)<1e-3,'the storey reaches down to the natural ground: '+state.storeyFloor);
  await page.evaluate(()=>{document.getElementById('designWorkspace').scrollTop=0;});
  await page.locator('button',{hasText:'تجوّل بالداخل'}).click();await page.waitForTimeout(400);
  state=await inspectDesigner();
  assert.ok(Math.abs(state.floor)<1e-3,'the walk stands on the floor (0.00), not on the ground under the plinth: '+state.floor+' at '+viewport.width);
  assert.ok(Math.abs(state.camera[1]-1.6)<1e-3,'the eye is 1.6 m above the floor: '+state.camera[1]);
  const size=page.viewportSize();
  const boxes=await page.evaluate(()=>['#cwViewer canvas','.cw-walk-pad','.cw-walk-hint'].map(s=>{const r=document.querySelector(s)?.getBoundingClientRect();return r?{x:r.x,y:r.y,width:r.width,height:r.height}:null;}));
  for(const [i,name] of ['the view','the pad','the advice'].entries())assert.ok(inViewport(boxes[i],size),name+' is on screen at '+viewport.width+'×'+viewport.height+': '+JSON.stringify(boxes[i]));
  const shown=await page.evaluate(()=>[...document.querySelectorAll('.cw-designer-viewer-bar button')].filter(b=>!b.hidden&&b.getBoundingClientRect().height>0).map(b=>b.textContent));
  assert.deepEqual(shown,['إنهاء التجول'],'while walking the bar folds to its stop button');
  const stop=await page.locator('button',{hasText:'إنهاء التجول'}).boundingBox();assert.ok(inViewport(stop,size),'and the stop button is on screen');
  await page.locator('button',{hasText:'إنهاء التجول'}).click();
  const after=await page.evaluate(()=>[...document.querySelectorAll('.cw-designer-viewer-bar button')].filter(b=>!b.hidden).length);
  assert.ok(after>=8,'leaving the walk brings the bar back: '+after);
  assert.deepEqual(errors,[],'no page errors');
  await page.evaluate(()=>window.dispose?.());await context.close();
  console.log('PASS C-7, V-2/C-15 at '+viewport.width+'×'+viewport.height+': the designer walk stands on the floor with the eye 1.6 m above it, and the view, pad, advice and stop button are on screen');
 }
}catch(error){console.error(error);process.exitCode=1;}finally{await browser?.close();}})();
