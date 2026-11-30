'use strict';
// The realism layer in real Chromium/WebGL, under the production CSP (its
// import-map hash swapped for this page's): the designer's villa with a central
// pool and a warehouse, and the exact approved courtyard villa. Surfaces are
// realistic by part name, the sky lights the scene, AO loads on the high tier,
// the water moves only where allowed, «لقطة عالية الجودة» accumulates a still and
// saves a PNG, and nothing about the models changes: mesh and triangle counts,
// the approved model hash, idle rendering and disposal stay as they were.
// Screenshots: ACS_REALISM_VISUAL_OUTPUT (default: a temporary folder).
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');const PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const output=path.resolve(process.env.ACS_REALISM_VISUAL_OUTPUT||path.join(os.tmpdir(),'acs-realism-visuals'));
fs.rmSync(output,{recursive:true,force:true});fs.mkdirSync(output,{recursive:true});
execFileSync(process.env.PYTHON||'python',['tests/remediation/realism_fixtures.py',output],{cwd:ROOT,stdio:'inherit'});
const fixture=JSON.parse(fs.readFileSync(path.join(output,'realism-fixtures.json'),'utf8'))[0];
const importmap='{"imports":{"three":"/vendor/three@0.160.0/build/three.module.js","three/addons/":"/vendor/three@0.160.0/examples/jsm/"}}';
const CSP=/Content-Security-Policy\s*=\s*"([^"]+)"/.exec(fs.readFileSync(path.join(ROOT,'netlify.toml'),'utf8'))[1]
  .replace(/'sha256-[^']+'/,"'sha256-"+crypto.createHash('sha256').update(importmap).digest('base64')+"'");
const html=`<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/app/styles/connected-workspace.css"><script type="importmap">${importmap}</script><script src="/realism_models.js"></script></head><body><main id="designWorkspace"><div id="cwViewer"></div></main></body></html>`;
const STILL={samples:6,seconds:40,maxSide:480};
async function open(browser,viewport,extra={}){
  const context=await browser.newContext({viewport,acceptDownloads:true,reducedMotion:'no-preference',...extra}),page=await context.newPage(),errors=[];
  page.on('pageerror',error=>errors.push(error.message));page.on('console',message=>{if(message.type()==='error')errors.push(message.text());});
  await page.route('**/*',route=>{
    const url=new URL(route.request().url());if(url.hostname!=='realism.test')return route.abort();
    if(url.pathname==='/')return route.fulfill({contentType:'text/html',headers:{'Content-Security-Policy':CSP},body:html});
    let file=path.resolve(PUB,'.'+url.pathname);
    if(url.pathname==='/realism_models.js')file=path.join(__dirname,'realism_models.js');
    if(url.pathname.startsWith('/vendor/three@0.160.0/'))file=path.join(ROOT,'node_modules','three',url.pathname.slice('/vendor/three@0.160.0/'.length));
    if(!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
    return route.fulfill({contentType:file.endsWith('.css')?'text/css':'text/javascript',body:fs.readFileSync(file)});
  });
  await page.goto('https://realism.test/');
  return {context,page,errors};
}
// A designer model built in the page and shown through the shipped viewer.
async function showDesigner(page,kind,options={}){
  return page.evaluate(async({kind,options})=>{
    const THREE=await import('three'),{GLTFExporter}=await import('three/addons/exporters/GLTFExporter.js'),{mergeGeometries}=await import('three/addons/utils/BufferGeometryUtils.js');
    const scene=ACSRealismModels[kind+'Scene'](THREE,mergeGeometries);
    const glb=new Uint8Array(await new GLTFExporter().parseAsync(scene,{binary:true}));
    let meshes=0,triangles=0;scene.traverse(o=>{if(o.isMesh){meshes++;triangles+=(o.geometry.index?.count||o.geometry.attributes.position.count)/3;}});
    const {showDesignerModel}=await import('/app/ui/approved-viewer.mjs');
    window.dispose=await showDesignerModel(document.getElementById('cwViewer'),glb,{...options,onFailure:m=>{window.failure=m;}});
    return {meshes,triangles};
  },{kind,options});
}
const designer=page=>page.evaluate(()=>document.getElementById('cwViewer').acsDesignerViewer.inspect());
const approved=page=>page.evaluate(()=>document.getElementById('cwViewer').acsViewer.inspect());
const settle=page=>page.waitForFunction(()=>!document.getElementById('cwViewer').acsViewer.activeAnimation,null,{timeout:20000});
// «لقطة عالية الجودة»: accumulate, save the PNG, check it, close.
async function still(page,name){
  await page.locator('button',{hasText:'لقطة عالية الجودة'}).click();
  await page.waitForSelector('[data-acs-still-state="done"]',{timeout:180000});
  const info=await page.evaluate(()=>({...document.querySelector('[data-acs-still-state]').dataset,canvas:[document.querySelector('#cwViewer canvas').width,document.querySelector('#cwViewer canvas').height]}));
  assert.equal(Number(info.samples),STILL.samples,'every requested sample accumulated');
  assert.ok(Math.max(Number(info.width),Number(info.height))===STILL.maxSide,'the still is capped at the requested size');
  assert.ok(Math.abs(Number(info.width)/Number(info.height)-info.canvas[0]/info.canvas[1])<.02,'the still keeps the view\'s shape');
  const [download]=await Promise.all([page.waitForEvent('download'),page.locator('button',{hasText:'حفظ الصورة'}).click()]);
  const file=path.join(output,name+'-still.png');await download.saveAs(file);
  const png=fs.readFileSync(file);
  assert.equal(png.subarray(1,4).toString(),'PNG','a PNG file');
  assert.equal(png.readUInt32BE(16),Number(info.width));assert.equal(png.readUInt32BE(20),Number(info.height));
  await page.locator('#cwViewer').screenshot({path:path.join(output,name+'-still-view.png')});
  await page.locator('.acs-still button',{hasText:'إغلاق'}).click();
  assert.equal(await page.locator('.acs-still').count(),0,'closing removes the panel');
  return Number(info.samples);
}
(async()=>{let browser;try{
  browser=await PW.launch({headless:true,args:['--no-sandbox','--enable-unsafe-swiftshader']});

  // A. The designer's villa on a phone: automatic tier (economy on a software renderer).
  {
    const {context,page,errors}=await open(browser,{width:393,height:852});
    const model=await showDesigner(page,'villa',{still:STILL});
    let state=await designer(page);
    assert.deepEqual(state.model,model,'the viewer shows every mesh and triangle of the model, no more');
    assert.equal(state.realism.tier,'low','a software renderer gets the economy tier');assert.equal(state.realism.sky,true);
    for(const kind of ['plaster','painted_wall','glass_tinted','wood','roof_membrane','concrete_polished','stone','water','grass','wood_deck','paving','sand','steel_painted','coping','desert'])
      assert.ok(state.realism.kinds[kind]>0,'the villa has a realistic '+kind+' surface: '+JSON.stringify(state.realism.kinds));
    assert.equal(state.realism.coping,4,'a tiled coping around the pool');assert.equal(state.realism.water,false,'no water motion on the economy tier');
    assert.ok(state.buttons.includes('لقطة عالية الجودة'));
    assert.equal(await page.evaluate(()=>document.querySelector('#designWorkspace').scrollWidth>innerWidth),false,'nothing overflows a phone');
    await page.locator('#cwViewer').screenshot({path:path.join(output,'designer-villa-393.png')});
    assert.equal(await still(page,'designer-villa-393'),STILL.samples);
    state=await designer(page);assert.equal(state.realism.still,'idle');assert.deepEqual(state.model,model,'the still changes nothing in the model');
    // The walk still works on top of the new surfaces.
    await page.locator('button',{hasText:'تجوّل بالداخل'}).click();await page.waitForTimeout(300);assert.equal((await designer(page)).walking,true);
    await page.locator('button',{hasText:'إنهاء التجول'}).click();
    await page.evaluate(()=>window.dispose());assert.equal(await page.evaluate(()=>document.getElementById('cwViewer').acsDesignerViewer),undefined);
    assert.deepEqual(errors,[],'no page errors and no CSP violations');await context.close();
    console.log('PASS: the designer villa looks real by part name on a phone, its still saves a PNG, the model is unchanged');
  }
  // B. The warehouse on a desktop with the high tier: steel envelope, racks, AO.
  {
    const {context,page,errors}=await open(browser,{width:1440,height:900});
    const model=await showDesigner(page,'warehouse',{quality:'high'});
    await page.waitForFunction(()=>document.getElementById('cwViewer').acsDesignerViewer.inspect().realism.ao,null,{timeout:60000});
    const state=await designer(page);assert.deepEqual(state.model,model);assert.equal(state.realism.tier,'high');assert.equal(state.realism.shadowMap,4096);
    for(const kind of ['metal_cladding','rack_steel','aluminum','asphalt','wood','concrete_exposed','sand'])assert.ok(state.realism.kinds[kind]>0,'warehouse '+kind+': '+JSON.stringify(state.realism.kinds));
    await page.locator('#cwViewer').screenshot({path:path.join(output,'designer-warehouse-1440-high.png')});
    await page.evaluate(()=>window.dispose());assert.deepEqual(errors,[]);await context.close();
    console.log('PASS: the warehouse on the high tier has steel cladding, racks, asphalt and ambient occlusion');
  }
  // C. The pool moves on a capable phone, and stays still with reduced motion.
  for(const reducedMotion of ['no-preference','reduce']){
    const {context,page,errors}=await open(browser,{width:393,height:852},{reducedMotion});
    await showDesigner(page,'villa',{quality:'medium',still:{samples:400,seconds:120,maxSide:480}});await page.locator('button',{hasText:'المنظر العام'}).click();
    await page.waitForTimeout(400);const state=await designer(page);
    assert.equal(state.realism.waterSurfaces,1,'one pool surface');
    assert.equal(state.realism.water,reducedMotion==='no-preference','water animates unless reduced motion is asked for');
    // Cancel while the still accumulates: the panel goes and the model can be moved again.
    await page.locator('button',{hasText:'لقطة عالية الجودة'}).click();
    await page.waitForFunction(()=>Number(document.querySelector('[data-acs-still-state="rendering"]')?.dataset.samples)>=1,null,{timeout:60000});
    assert.equal((await designer(page)).realism.still,'rendering');
    await page.locator('.acs-still button',{hasText:'إلغاء'}).click();
    assert.equal(await page.locator('.acs-still').count(),0,'cancel removes the panel');assert.equal((await designer(page)).realism.still,'idle');
    await page.locator('button',{hasText:'تجوّل بالداخل'}).click();await page.waitForTimeout(200);assert.equal((await designer(page)).walking,true,'the viewer works after a cancel');
    await page.locator('button',{hasText:'إنهاء التجول'}).click();
    await page.evaluate(()=>window.dispose());assert.deepEqual(errors,[]);await context.close();
  }
  console.log('PASS: the pool water moves on a capable device and not with reduced motion; a still can be cancelled');

  // D. The exact approved courtyard villa: realistic site, identity unchanged, no idle loop.
  for(const viewport of [{width:1440,height:900},{width:393,height:852}]){
    const {context,page,errors}=await open(browser,viewport);const bytes=[...fs.readFileSync(path.join(output,fixture.gltf))];
    await page.evaluate(async({bytes,revision,still})=>{const {showApprovedGLTF}=await import('/app/ui/approved-viewer.mjs');window.dispose=await showApprovedGLTF(document.getElementById('cwViewer'),new Uint8Array(bytes),revision,{still,onFailure:m=>{window.failure=m;}});},{bytes,revision:fixture.revision,still:STILL});
    await settle(page);const baseline=await approved(page);
    assert.equal(baseline.modelHash,fixture.model_hash);assert.equal(baseline.presentation.realism.tier,'low');assert.equal(baseline.presentation.realism.sky,true);
    for(const kind of ['water','pool_tile','grass','paving','wood_deck','sand','plaster','glass_tinted','wood','concrete_polished','roof_membrane','desert'])
      assert.ok(baseline.presentation.realism.kinds[kind]>0,'approved '+kind+': '+JSON.stringify(baseline.presentation.realism.kinds));
    assert.equal(baseline.presentation.realism.grid,false,'the scale grid waits until asked for');
    await page.locator('#cwViewer').screenshot({path:path.join(output,'approved-courtyard-villa-'+viewport.width+'-exterior.png')});
    await page.locator('[data-view="aerial"]').click();await settle(page);
    await page.locator('#cwViewer').screenshot({path:path.join(output,'approved-courtyard-villa-'+viewport.width+'-aerial.png')});
    // No idle render loop, even with water in the scene.
    const calls=(await approved(page)).renderCalls;await page.waitForTimeout(400);assert.equal((await approved(page)).renderCalls,calls,'no idle rendering');
    await page.locator('.av-more summary').click();
    for(const name of ['خامات واقعية','شبكة القياس','خامات واقعية','شبكة القياس']){
      await page.getByRole('button',{name,exact:true}).click();const after=await approved(page);
      assert.equal(after.modelHash,baseline.modelHash);assert.equal(after.meshCount,baseline.meshCount);assert.equal(after.triangleCount,baseline.triangleCount);
      assert.deepEqual(after.objectGroups,baseline.objectGroups);
    }
    assert.equal((await approved(page)).presentation.realism.materials,true);
    await page.locator('#cwViewer canvas').scrollIntoViewIfNeeded();
    assert.equal(await still(page,'approved-courtyard-villa-'+viewport.width),STILL.samples);
    const after=await approved(page);assert.equal(after.modelHash,baseline.modelHash);assert.equal(after.meshCount,baseline.meshCount);assert.equal(after.presentation.realism.still,'closed');
    assert.ok(after.renderCalls>calls,'the view is drawn again after the still');
    if(viewport.width>600){
      // The quality button cycles the tiers; the high tier brings AO.
      const quality=page.locator('.av-more-body button',{hasText:'الجودة'});await quality.click();
      assert.equal((await approved(page)).presentation.realism.tier,'high');
      await page.waitForFunction(()=>document.getElementById('cwViewer').acsViewer.inspect().presentation.realism.ao,null,{timeout:60000});
      assert.equal((await approved(page)).meshCount,baseline.meshCount);
    }
    assert.equal(await page.evaluate(()=>document.querySelector('#designWorkspace').scrollWidth>innerWidth),false);
    await page.evaluate(()=>document.querySelector('#cwViewer canvas').dispatchEvent(new Event('webglcontextlost',{cancelable:true})));
    assert.equal(await page.locator('#cwViewer canvas').count(),0,'context loss disposes the viewer');
    await page.evaluate(()=>window.dispose());assert.deepEqual(errors,[]);await context.close();
  }
  console.log('PASS: the approved courtyard villa shows real water, tiles, grass, paving and sand, keeps its exact meshes and hash, draws nothing while idle and saves a still. Evidence: '+output);
}catch(error){console.error(error);process.exitCode=1;}finally{await browser?.close();}})();
