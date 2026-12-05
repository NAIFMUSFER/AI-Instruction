'use strict';
// Baseline of the real viewers (owner's brief, 2026-12-05): the same three approved
// models in the approved viewer (ui/approved-viewer.mjs, glTF from the compiler) and
// in the visitor's engine (core/viewer.js, built in the browser from the model), and
// the designer's model in its own viewer. Run it before a change and after it, on the
// same machine, and compare the two reports.
//
//   node tests/performance/viewer_baseline.cjs OUT_DIR [--runs 3] [--label before]
//        [--models villa,apartments,warehouse] [--engines approved,visitor,designer]
//        [--profiles desktop,phone] [--reopens 8] [--switches ROUNDS] [--compare-layouts PAIRS]
//
// What it is: behaviour and relative cost in headless Chromium. Without a GPU the
// browser draws in software (the report names the renderer), so its frame times are
// not a phone's or a headset's, and the phone profile is a screen size and a touch
// input, not a phone. No account, no provider call, no backend request.
//
// What it writes: OUT_DIR/<label>.json (every sample and its summary) and
// OUT_DIR/shots/<label>-<engine>-<model>-<profile>-<view>.png at fixed cameras.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),os=require('node:os');
const {execFileSync}=require('node:child_process');
const PW=require('../../tools/pw_chromium.js');
const G=require('../remediation/lib_guest_browser.cjs');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');

const args=process.argv.slice(2);
if(!args[0]||args[0].startsWith('--')){console.error('usage: node tests/performance/viewer_baseline.cjs OUT_DIR [--runs N] [--label NAME]');process.exit(2);}
const OUT=path.resolve(args[0]);
const opt=(name,fallback)=>{const i=args.indexOf('--'+name);return i<0?fallback:args[i+1];};
const RUNS=Math.max(1,Number(opt('runs',3))),LABEL=opt('label','baseline');
const MODELS=opt('models','villa,apartments,warehouse').split(','),ENGINES=opt('engines','approved,visitor,designer').split(',');
const PROFILES={desktop:{viewport:{width:1280,height:720},deviceScaleFactor:1},
 phone:{viewport:{width:393,height:852},deviceScaleFactor:3,isMobile:true,hasTouch:true}};
const PROFILE_NAMES=opt('profiles','desktop,phone').split(',').filter(name=>PROFILES[name]);
const COMPARE=Math.max(0,Number(opt('compare-layouts',0))||0),REOPENS=Math.max(1,Number(opt('reopens',8))||8);
const SWITCHES=Math.max(0,Number(opt('switches',0))||0);
const FIXTURES=path.join(OUT,'fixtures'),SHOTS=path.join(OUT,'shots');
fs.mkdirSync(FIXTURES,{recursive:true});fs.mkdirSync(SHOTS,{recursive:true});

const round=(value,digits=1)=>value==null||!Number.isFinite(value)?null:Math.round(value*10**digits)/10**digits;
const sorted=list=>[...list].sort((a,b)=>a-b);
const median=list=>{if(!list.length)return null;const s=sorted(list),m=s.length>>1;return s.length%2?s[m]:(s[m-1]+s[m])/2;};
// Nearest rank: the smallest sample that at least 95 in 100 do not exceed.
const p95=list=>list.length?sorted(list)[Math.min(list.length-1,Math.ceil(list.length*.95)-1)]:null;
const spread=list=>({median:round(median(list)),min:round(Math.min(...list)),max:round(Math.max(...list)),n:list.length});
const frames=list=>({median_ms:round(median(list)),p95_ms:round(p95(list)),n:list.length});

// ---- the models -----------------------------------------------------------
// The apartment building is the visitor page's own example, taken from that page.
async function pageExample(browser){
 const origin='https://viewer-baseline-guest.test';
 const {context}=await G.guestContext(browser,{name:'desktop',...PROFILES.desktop},origin);
 const {page}=await G.openGuest(context,origin,'?guest=1');
 const model=await page.evaluate(()=>window.ACS.exportModel());
 await context.close();
 return model;
}
function artifactSizes(file){
 const raw=fs.readFileSync(file),document=JSON.parse(raw);
 const envelope=Buffer.from(JSON.stringify({ok:true,data_base64:raw.toString('base64')}));
 return {artifact_bytes:raw.length,binary_bytes:document.buffers[0].byteLength,
  description_bytes:raw.length-document.buffers[0].uri.length,
  nodes:document.nodes.length,meshes:document.meshes.length,accessors:document.accessors.length,buffer_views:document.bufferViews.length,
  artifact_gzip_bytes:zlib.gzipSync(raw,{level:6}).length,
  // What travels: the server's reply holds the artifact as base64 inside JSON, and the edge in
  // front of the server compresses it (its /version answered content-encoding: br on
  // 2026-12-05). These are local estimates of that, gzip 6 and Brotli 4; not the live sizes.
  reply_bytes:envelope.length,reply_gzip_bytes:zlib.gzipSync(envelope,{level:6}).length,
  reply_brotli_bytes:zlib.brotliCompressSync(envelope,{params:{[zlib.constants.BROTLI_PARAM_QUALITY]:4}}).length};
}

// ---- serving --------------------------------------------------------------
const MIME={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json','.svg':'image/svg+xml','.jpg':'image/jpeg'};
function publicFile(pathname){
 let file=path.resolve(PUB,'.'+pathname);
 // public/vendor is a build product; a checkout without it reads the same pinned files from node_modules.
 if(pathname.startsWith('/vendor/three@0.160.0/')&&!fs.existsSync(file))file=path.join(ROOT,'node_modules','three',pathname.slice('/vendor/three@0.160.0/'.length));
 return file.startsWith(ROOT+path.sep)&&fs.existsSync(file)&&fs.statSync(file).isFile()?file:null;
}
const HOST='https://viewer-baseline.test';
const HTML='<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/app/styles/connected-workspace.css"><script type="importmap">{"imports":{"three":"/vendor/three@0.160.0/build/three.module.js","three/addons/":"/vendor/three@0.160.0/examples/jsm/"}}</script></head><body><main id="designWorkspace"><div id="cwViewer"></div></main></body></html>';
async function hostedPage(browser,profile,replies){
 const context=await browser.newContext({...profile,reducedMotion:'no-preference'});
 context.setDefaultTimeout(120000);
 const page=await context.newPage(),errors=[],served={files:0,bytes:0};
 page.on('pageerror',error=>errors.push(error.message));
 await page.route('**/*',route=>{
  const url=new URL(route.request().url());
  if(url.origin!==HOST)return route.abort();
  if(url.pathname==='/')return route.fulfill({contentType:'text/html',body:HTML});
  if(replies[url.pathname])return route.fulfill({contentType:replies[url.pathname].type,body:replies[url.pathname].body});
  const file=publicFile(url.pathname);
  if(!file)return route.fulfill({status:404,body:''});
  const body=fs.readFileSync(file);served.files++;served.bytes+=body.length;
  return route.fulfill({contentType:MIME[path.extname(file)]||'application/octet-stream',body});
 });
 await page.goto(HOST+'/');
 return {context,page,errors,served};
}
async function heap(page){
 const cdp=await page.context().newCDPSession(page);
 await cdp.send('HeapProfiler.collectGarbage');
 const {usedSize}=await cdp.send('Runtime.getHeapUsage');
 await cdp.detach();
 return usedSize;
}
// What is still alive after a collection, counted by class: one viewer open should
// hold one renderer and one model's worth of the rest, however often it was reopened.
const LIVE=['WebGLRenderer','Scene','Mesh','BufferGeometry','BufferAttribute','Material','Texture','WebGLRenderTarget'];
async function live(page){
 const cdp=await page.context().newCDPSession(page),counts={};
 await page.evaluate(async()=>{window.baselineThree??=await import('three');});
 await cdp.send('HeapProfiler.collectGarbage');
 for(const name of LIVE){
  const {result}=await cdp.send('Runtime.evaluate',{expression:'window.baselineThree.'+name+'.prototype',objectGroup:'baseline-live'});
  const {objects}=await cdp.send('Runtime.queryObjects',{prototypeObjectId:result.objectId,objectGroup:'baseline-live'});
  counts[name]=(await cdp.send('Runtime.callFunctionOn',{objectId:objects.objectId,functionDeclaration:'function(){return this.length;}',returnByValue:true})).result.value;
 }
 const canvases=await cdp.send('Runtime.evaluate',{expression:'HTMLCanvasElement.prototype',objectGroup:'baseline-live'});
 const {objects}=await cdp.send('Runtime.queryObjects',{prototypeObjectId:canvases.result.objectId,objectGroup:'baseline-live'});
 counts.canvas=(await cdp.send('Runtime.callFunctionOn',{objectId:objects.objectId,functionDeclaration:'function(){return this.length;}',returnByValue:true})).result.value;
 await cdp.send('Runtime.releaseObjectGroup',{objectGroup:'baseline-live'});
 await cdp.detach();
 return counts;
}
const hardware=page=>page.evaluate(()=>{const gl=document.createElement('canvas').getContext('webgl2'),ext=gl?.getExtension('WEBGL_debug_renderer_info');
 return {user_agent:navigator.userAgent,logical_cores:navigator.hardwareConcurrency,device_memory_gb:navigator.deviceMemory??null,
  webgl_renderer:ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):'unavailable',screen:[innerWidth,innerHeight],device_pixel_ratio:devicePixelRatio};});
const settle=page=>page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));
async function holdForward(page,ms){await page.keyboard.down('KeyW');await page.waitForTimeout(ms);await page.keyboard.up('KeyW');}

// ---- the approved viewer --------------------------------------------------
const APPROVED_VIEWS=['aerial','street','interior','cutaway','detail','exterior'];
async function approvedRun(browser,row,profileName,run,{dir=FIXTURES,coldOnly=false}={}){
 const profile=PROFILES[profileName],raw=fs.readFileSync(path.join(dir,row.gltf));
 // The reply as the server gives it (acs_workspace_service.artifact): the artifact as base64 inside JSON.
 const reply=Buffer.from(JSON.stringify({ok:true,revision_id:row.revision,filename:'acs-approved.gltf',mime:'model/gltf+json',data_base64:raw.toString('base64'),receipt:row.receipt}));
 const {context,page,errors,served}=await hostedPage(browser,profile,{['/api/artifact/'+row.kind]:{type:'application/json',body:reply}});
 const sample={run,profile:profileName};
 // Cold: a new browser context, nothing loaded. The steps are the workspace's own
 // (connected-workspace.mjs exportFile): reply, base64, the viewer.
 sample.cold=await page.evaluate(async({kind,revision,projections})=>{
  const t={},now=()=>performance.now(),start=now();let a=now();
  const viewer=await import('/app/ui/approved-viewer.mjs');t.modules_ms=now()-a;
  a=now();const text=await (await fetch('/api/artifact/'+kind)).text();t.reply_ms=now()-a;
  a=now();const data=JSON.parse(text);t.reply_parse_ms=now()-a;
  a=now();const bytes=viewer.decodeBase64(data.data_base64);t.base64_ms=now()-a;
  a=now();window.baselineDispose=await viewer.showApprovedGLTF(document.getElementById('cwViewer'),bytes,revision,
   {projections,receipt:data.receipt,onFailure:message=>{window.baselineFailure=message;}});t.show_ms=now()-a;
  // The viewer has drawn its first settled frame when it returns. It then plants the
  // site and draws again; two frames later the page answers a press.
  t.first_image_ms=now()-start;
  await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
  t.first_usable_frame_ms=now()-start;
  window.baseline={viewer,bytes,data,revision,projections};
  return t;
 },{kind:row.kind,revision:row.revision,projections:row.projections});
 const inspect=()=>page.evaluate(()=>{const v=document.getElementById('cwViewer').acsViewer.inspect();
  return {meshes:v.meshCount,triangles:v.triangleCount,draw_calls:v.lastFrame.drawCalls,mode:v.lastFrame.mode,pixel_ratio:v.lastFrame.pixelRatio,canvas:[v.lastFrame.width,v.lastFrame.height],
   quality:v.quality,tier:v.presentation.realism.tier,tier_reason:v.presentation.realism.reason,shadow_map:v.presentation.realism.shadowMap,renderer:v.rendererName,view:v.view,
   walk:v.walk,stair_parts:v.presentation.walkStairParts??null};});
 sample.scene=await inspect();
 if(coldOnly){sample.served=served;sample.page_errors=errors.slice();await context.close();return sample;}
 if(run===1){
  sample.hardware=await hardware(page);
  // Where the viewer's own time goes, timed apart on the same bytes: the glTF document
  // to a binary glTF (two JSON passes and the buffer's base64), then the loader.
  sample.decode=await page.evaluate(async()=>{
   const {viewer,bytes,data,revision}=window.baseline,now=()=>performance.now(),t={};
   let a=now();const glb=viewer.embeddedGLB(bytes,revision,data.receipt);t.document_to_glb_ms=now()-a;
   const {GLTFLoader}=await import('three/addons/loaders/GLTFLoader.js');
   a=now();const gltf=await new GLTFLoader().parseAsync(glb,'');t.loader_ms=now()-a;
   const attributes=new Set(),geometries=new Set();let bytesHeld=0;
   gltf.scene.traverse(node=>{if(!node.isMesh)return;geometries.add(node.geometry);
    for(const attribute of [...Object.values(node.geometry.attributes),node.geometry.index])if(attribute&&!attributes.has(attribute)){attributes.add(attribute);bytesHeld+=attribute.array.byteLength;}});
   t.geometries=geometries.size;t.buffers=attributes.size;t.buffer_bytes=bytesHeld;
   for(const geometry of geometries)geometry.dispose();
   return t;
  });
 }
 // The fixed tour, first part: the viewer's six cameras in one order. Each press is
 // timed to its settled frame (an animated move where the device allows one; the
 // viewer's own frame intervals of those moves are read after).
 const drawCalls={exterior:sample.scene.draw_calls};sample.view_ms=[];
 for(const name of APPROVED_VIEWS){
  sample.view_ms.push(await page.evaluate(async name=>{const host=document.getElementById('cwViewer'),a=performance.now();
   host.querySelector('[data-view="'+name+'"]').click();
   while(host.acsViewer.activeAnimation)await new Promise(done=>requestAnimationFrame(done));
   return performance.now()-a;},name));
  drawCalls[name]=(await inspect()).draw_calls;
  if(run===1&&name==='interior'){await page.waitForTimeout(1200);await page.screenshot({path:path.join(SHOTS,[LABEL,'approved',row.kind,profileName,'interior'].join('-')+'.png')});}
 }
 sample.draw_calls=drawCalls;
 sample.transition_intervals_ms=await page.evaluate(()=>document.getElementById('cwViewer').acsViewer.frameIntervalsMs.slice());
 // Second part: one drag across the view, 300 px in 60 steps, as a hand turns the
 // model. The page's frame clock is read throughout; the viewer counts what it drew.
 {
  const box=await page.locator('#cwViewer canvas').boundingBox(),y=box.y+box.height/2,x=box.x+box.width/2-150;
  const drawn=()=>page.evaluate(()=>{const v=document.getElementById('cwViewer').acsViewer;return v.previewFrames+v.settledFrames;});
  const before=await drawn();
  await page.evaluate(()=>{const s=window.baselineClock={on:true,at:[]};const tick=now=>{if(!s.on)return;s.at.push(now);requestAnimationFrame(tick);};requestAnimationFrame(tick);});
  await page.mouse.move(x,y);await page.mouse.down();
  for(let i=1;i<=60;i++){await page.mouse.move(x+i*5,y);await page.waitForTimeout(16);}
  await page.mouse.up();
  sample.tour_intervals_ms=await page.evaluate(()=>{const s=window.baselineClock;s.on=false;return s.at.slice(1).map((now,i)=>now-s.at[i]);});
  await page.waitForTimeout(400);
  sample.tour_frames_drawn=await drawn()-before;
 }
 if(run===1){await page.waitForTimeout(1500);await page.screenshot({path:path.join(SHOTS,[LABEL,'approved',row.kind,profileName,'exterior'].join('-')+'.png')});}
 // Walking: from the press to the walker's first drawn frame, then three seconds forward.
 sample.walk=await page.evaluate(()=>{const host=document.getElementById('cwViewer'),button=[...host.querySelectorAll('button')].find(b=>b.textContent.trim()==='تجوّل');
  const a=performance.now();button.click();const v=host.acsViewer.inspect();
  return {start_ms:performance.now()-a,active:v.walk.active,draw_calls:v.lastFrame.drawCalls,colliders:v.presentation.walkColliders,stair_parts:v.presentation.walkStairParts,door:v.presentation.walkDoor};});
 const before=await page.evaluate(()=>document.getElementById('cwViewer').acsViewer.inspect().walk);
 await holdForward(page,3000);
 const after=await page.evaluate(()=>document.getElementById('cwViewer').acsViewer.inspect().walk);
 sample.walk.forward_3s={frames:after.frames-before.frames,longest_frame_ms:round(after.longestFrameS*1000),moved_m:round(Math.hypot(after.feet[0]-before.feet[0],after.feet[2]-before.feet[2]),2)};
 if(run===1)await page.screenshot({path:path.join(SHOTS,[LABEL,'approved',row.kind,profileName,'walk'].join('-')+'.png')});
 await page.evaluate(()=>{const host=document.getElementById('cwViewer');[...host.querySelectorAll('button')].find(b=>b.textContent.trim()==='إنهاء التجول')?.click();});
 if(run===1&&profileName==='desktop'){
  // Warm: the same page, the viewer's code already loaded, the model opened again;
  // REOPENS times over (eight unless told), with the heap read after each collection.
  const warm=[],alive=[await live(page)],heaps=[await heap(page)];
  for(let i=0;i<REOPENS;i++){
   warm.push(await page.evaluate(async()=>{const {viewer,bytes,data,revision,projections}=window.baseline;window.baselineDispose();
    const a=performance.now();window.baselineDispose=await viewer.showApprovedGLTF(document.getElementById('cwViewer'),bytes,revision,{projections,receipt:data.receipt,onFailure:message=>{window.baselineFailure=message;}});
    return performance.now()-a;}));
   heaps.push(await heap(page));
  }
  alive.push(await live(page));
  sample.warm_show_ms=warm.map(v=>round(v));
  sample.reopen_heap_bytes=heaps;sample.reopen_live_objects={opened_once:alive[0],after_reopens:alive[1]};
  // A lost WebGL context: the viewer tells its host, in Arabic, and leaves no canvas behind.
  sample.context_loss=await page.evaluate(async()=>{const host=document.getElementById('cwViewer');window.baselineFailure=null;
   host.querySelector('canvas').getContext('webgl2').getExtension('WEBGL_lose_context').loseContext();
   await new Promise(done=>setTimeout(done,500));
   return {message:window.baselineFailure,canvas_left:Boolean(host.querySelector('canvas'))};});
 }
 sample.served=served;sample.page_errors=errors.slice();
 await context.close();
 return sample;
}

// ---- the visitor's engine -------------------------------------------------
async function visitorRun(browser,row,profileName,run){
 const origin='https://viewer-baseline-guest.test',profile=PROFILES[profileName];
 const {context}=await G.guestContext(browser,{name:profileName,...profile},origin);
 context.setDefaultTimeout(120000);
 const opened=Date.now(),{page,errors}=await G.openGuest(context,origin,'?guest=1');
 const sample={run,profile:profileName,page_ready_ms:Date.now()-opened};
 const model=JSON.parse(fs.readFileSync(path.join(FIXTURES,row.model),'utf8'));
 // The model is built in the browser: setModel compiles it into the scene.
 sample.build_ms=round(await page.evaluate(async model=>{const a=performance.now();window.ACS.setModel(model);
  await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));return performance.now()-a;},model));
 await page.waitForTimeout(600);
 const scene=()=>page.evaluate(()=>{window.ACS.requestGuestRender();const d=window.ACS.renderDiagnosticsDetail(),p=window.ACS.renderResourcePressure();
  return {meshes:d.mesh_count,visible_meshes:d.visible_meshes,geometries:d.geometry_count,materials:d.material_count,draw_calls:p.draw_calls,triangles:p.triangles,
   gpu_geometries:p.geometries,textures:p.textures,pixel_ratio:d.pixel_ratio,canvas:[d.canvas_width,d.canvas_height],shadow_map:d.shadow_map_size,profile:d.presentation_profile};});
 await page.evaluate(()=>window.ACS.guestView('exterior'));await page.waitForTimeout(900);
 sample.scene=await scene();
 if(run===1){sample.hardware=await hardware(page);await page.screenshot({path:path.join(SHOTS,[LABEL,'visitor',row.kind,profileName,'exterior'].join('-')+'.png')});}
 // The fixed tour: one turn around the building in 90 frames, a frame asked for at each step.
 sample.tour_intervals_ms=await page.evaluate(async()=>{
  const W=await import('/app/ui/workspace-ui-wiring.js'),THREE=await import('three');
  const box=new THREE.Box3().setFromObject(W.model),c=box.getCenter(new THREE.Vector3()),s=box.getSize(new THREE.Vector3());
  const radius=Math.max(s.x,s.z)*1.1+6,height=c.y+Math.max(s.y,6)*.9,intervals=[];let last=null;
  for(let i=0;i<90;i++){
   const angle=i/90*Math.PI*2;W.camera.position.set(c.x+radius*Math.cos(angle),height,c.z+radius*Math.sin(angle));W.camera.lookAt(c);
   window.ACS.requestGuestRender();
   const now=await new Promise(done=>requestAnimationFrame(done));
   if(last!==null)intervals.push(now-last);last=now;
  }
  return intervals;
 });
 if(run===1&&await page.evaluate(()=>window.ACS.guestView('interior'))){await page.waitForTimeout(1200);
  await page.screenshot({path:path.join(SHOTS,[LABEL,'visitor',row.kind,profileName,'interior'].join('-')+'.png')});}
 // Walking: from the call to the walk's own display being on and a frame drawn, then three seconds forward.
 sample.walk=await page.evaluate(async()=>{const a=performance.now(),started=window.ACS.startWalk();
  await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
  return {start_ms:performance.now()-a,active:started&&document.getElementById('walkHUD').classList.contains('on')};});
 const draws=()=>page.evaluate(async()=>{const W=await import('/app/ui/workspace-ui-wiring.js');return {draws:window.ACS.guestRenderStats().draws,at:W.camera.position.toArray()};});
 const before=await draws();await holdForward(page,3000);const after=await draws();
 sample.walk.forward_3s={frames:after.draws-before.draws,moved_m:round(Math.hypot(after.at[0]-before.at[0],after.at[2]-before.at[2]),2)};
 if(run===1)await page.screenshot({path:path.join(SHOTS,[LABEL,'visitor',row.kind,profileName,'walk'].join('-')+'.png')});
 if(run===1&&profileName==='desktop'){
  // Opened again eight times, the heap and the renderer's own counts read after each.
  const heaps=[await heap(page)],builds=[],held=[];
  for(let i=0;i<REOPENS;i++){
   builds.push(round(await page.evaluate(async model=>{const a=performance.now();window.ACS.setModel(model);
    await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));return performance.now()-a;},model)));
   heaps.push(await heap(page));
   held.push(await page.evaluate(()=>{const p=window.ACS.renderResourcePressure();return [p.geometries,p.textures];}));
  }
  sample.warm_build_ms=builds;sample.reopen_heap_bytes=heaps;sample.reopen_gpu_counts=held;
 }
 sample.page_errors=errors.slice();
 await context.close();
 return sample;
}

// ---- the designer's model in its own viewer --------------------------------
async function designerRun(browser,profileName,run){
 const glb=fs.readFileSync(path.join(ROOT,'tests/remediation/fixtures/designer/villa_launch_model.glb'));
 const {context,page,errors}=await hostedPage(browser,PROFILES[profileName],{'/api/designer/model.glb':{type:'model/gltf-binary',body:glb}});
 const sample={run,profile:profileName,model_bytes:glb.length};
 sample.cold=await page.evaluate(async()=>{
  const t={},now=()=>performance.now(),start=now();let a=now();
  const viewer=await import('/app/ui/approved-viewer.mjs');t.modules_ms=now()-a;
  a=now();const bytes=new Uint8Array(await (await fetch('/api/designer/model.glb')).arrayBuffer());t.reply_ms=now()-a;
  a=now();window.baselineDispose=await viewer.showDesignerModel(document.getElementById('cwViewer'),bytes,{onFailure:message=>{window.baselineFailure=message;}});t.show_ms=now()-a;
  await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
  t.first_usable_frame_ms=now()-start;
  return t;
 });
 if(run===1){await page.waitForTimeout(1500);await page.screenshot({path:path.join(SHOTS,[LABEL,'designer','villa',profileName,'exterior'].join('-')+'.png')});}
 sample.page_errors=errors.slice();
 await context.close();
 return sample;
}

// ---- one project after another ---------------------------------------------
// The approved models opened in turn in one page, ROUNDS times over, as a member moves
// between projects. Every opening must show that model's own parts (never the last
// one's) on one canvas that is not blank, and a late round must leave alive what the
// first round left.
async function picture(page){
 const shot=(await page.locator('#cwViewer canvas').screenshot()).toString('base64');
 return page.evaluate(async shot=>{
  const image=new Image();image.src='data:image/png;base64,'+shot;await image.decode();
  const canvas=document.createElement('canvas');canvas.width=image.width;canvas.height=image.height;
  const context=canvas.getContext('2d');context.drawImage(image,0,0);
  const {data}=context.getImageData(0,0,canvas.width,canvas.height),colours=new Set();let dark=0;
  for(let i=0;i<data.length;i+=4){if(data[i]+data[i+1]+data[i+2]<24)dark++;colours.add((data[i]>>3)<<10|(data[i+1]>>3)<<5|data[i+2]>>3);}
  return {size:[canvas.width,canvas.height],near_black_pct:Math.round(dark/(data.length/4)*1000)/10,distinct_colours:colours.size};
 },shot);
}
async function switchRun(browser,rows,profileName){
 const replies={};
 for(const row of rows){
  const raw=fs.readFileSync(path.join(FIXTURES,row.gltf));
  replies['/api/artifact/'+row.kind]={type:'application/json',body:Buffer.from(JSON.stringify({ok:true,revision_id:row.revision,data_base64:raw.toString('base64'),receipt:row.receipt}))};
 }
 const {context,page,errors}=await hostedPage(browser,PROFILES[profileName],replies);
 const open=row=>page.evaluate(async({kind,revision,projections})=>{
  const viewer=window.baselineViewer??=await import('/app/ui/approved-viewer.mjs'),host=document.getElementById('cwViewer');
  const data=await (await fetch('/api/artifact/'+kind)).json();
  window.baselineDispose?.();window.baselineFailure=null;
  const a=performance.now();
  window.baselineDispose=await viewer.showApprovedGLTF(host,viewer.decodeBase64(data.data_base64),revision,{projections,receipt:data.receipt,onFailure:message=>{window.baselineFailure=message;}});
  await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
  const v=host.acsViewer.inspect();
  return {show_ms:performance.now()-a,meshes:v.meshCount,draw_calls:v.lastFrame.drawCalls,canvases:host.querySelectorAll('canvas').length,failure:window.baselineFailure};
 },{kind:row.kind,revision:row.revision,projections:row.projections});
 const opened=[],heaps=[],alive={},pictures={};
 for(let turn=1;turn<=SWITCHES;turn++){
  for(const row of rows){
   opened.push({round:turn,kind:row.kind,expected_meshes:row.drawn_parts,...await open(row)});
   if(turn===1||turn===SWITCHES){await page.waitForTimeout(1200);(pictures[row.kind]??={})[turn===1?'first_round':'last_round']=await picture(page);}
  }
  heaps.push(await heap(page));
  // The same model is open at the end of every round, so the counts compare like with like.
  if(turn===1||turn===SWITCHES)alive[turn===1?'first_round':'last_round']=await live(page);
  console.error('switching round',turn,'of',SWITCHES,'heap',round(heaps.at(-1)/2**20),'MB');
 }
 const out={profile:profileName,rounds:SWITCHES,order:rows.map(row=>row.kind),openings:opened.length,
  own_parts_every_time:opened.every(row=>row.meshes===row.expected_meshes),one_canvas_every_time:opened.every(row=>row.canvases===1),
  failures:opened.filter(row=>row.failure).map(row=>({round:row.round,kind:row.kind,failure:row.failure})),
  show_ms:Object.fromEntries(rows.map(row=>[row.kind,spread(opened.filter(item=>item.kind===row.kind).map(item=>item.show_ms))])),
  heap_mb_after_each_round:heaps.map(value=>round(value/2**20)),live_objects:alive,pictures,page_errors:errors.slice()};
 await context.close();
 return out;
}

// ---- the two file layouts, opened in turn ---------------------------------
// The same approved versions compiled in each layout of acs_compiler.GLTF_LAYOUTS and
// opened cold one after the other, PAIRS times a model and profile. Which of the two
// goes first alternates, so a drift of the machine falls on both. A difference is
// read from the pairs: three runs of each, minutes apart, differ by more than the
// layouts do (the visitor's engine, which reads no glTF, moved by a fifth between them).
const fixturesFor=(dir,layout)=>execFileSync(process.env.PYTHON||'python3',['tests/performance/viewer_baseline_fixtures.py',dir,path.join(FIXTURES,'apartment.page.json')],
 {cwd:ROOT,stdio:['ignore','ignore','inherit'],env:layout?{...process.env,ACS_GLTF_LAYOUT:layout}:process.env});
async function compareLayouts(browser){
 const sets={};
 for(const layout of ['legacy','compact']){
  const dir=path.join(FIXTURES,layout);fs.mkdirSync(dir,{recursive:true});fixturesFor(dir,layout);
  sets[layout]={dir,rows:JSON.parse(fs.readFileSync(path.join(dir,'fixtures.json'),'utf8')).filter(row=>MODELS.includes(row.kind))};
 }
 const out={pairs:COMPARE,order:'legacy first in even pairs, compact first in odd pairs',models:{}};
 for(const legacy of sets.legacy.rows){
  const rows={legacy,compact:sets.compact.rows.find(row=>row.kind===legacy.kind)};
  const entry=out.models[legacy.kind]={title:legacy.title,same_model:rows.legacy.model_hash===rows.compact.model_hash,drawn_parts:legacy.drawn_parts,
   artifact_bytes:{legacy:fs.statSync(path.join(sets.legacy.dir,legacy.gltf)).size,compact:fs.statSync(path.join(sets.compact.dir,rows.compact.gltf)).size}};
  for(const profileName of PROFILE_NAMES){
   const samples={legacy:[],compact:[]};
   for(let pair=0;pair<COMPARE;pair++)for(const layout of pair%2?['compact','legacy']:['legacy','compact'])
    samples[layout].push(await approvedRun(browser,rows[layout],profileName,pair+2,{dir:sets[layout].dir,coldOnly:true}));
   const cold={};
   for(const name of Object.keys(samples.legacy[0].cold)){
    const a=samples.legacy.map(sample=>sample.cold[name]),b=samples.compact.map(sample=>sample.cold[name]),difference=b.map((value,index)=>value-a[index]);
    cold[name]={legacy:spread(a),compact:spread(b),median_change_pct:round((median(b)-median(a))/median(a)*100),
     paired_difference_ms:spread(difference),compact_faster_in:difference.filter(value=>value<0).length};
   }
   const seen=sample=>({meshes:sample.scene.meshes,triangles:sample.scene.triangles,draw_calls:sample.scene.draw_calls,tier:sample.scene.tier,canvas:sample.scene.canvas});
   entry[profileName]={cold,scene:{legacy:seen(samples.legacy[0]),compact:seen(samples.compact[0])},
    page_errors:[...samples.legacy,...samples.compact].flatMap(sample=>sample.page_errors)};
   console.error('layouts',legacy.kind,profileName,'first usable frame',cold.first_usable_frame_ms.legacy.median,'->',cold.first_usable_frame_ms.compact.median,
    'ms; paired median',cold.first_usable_frame_ms.paired_difference_ms.median,'ms; compact faster in',cold.first_usable_frame_ms.compact_faster_in,'of',COMPARE);
  }
 }
 return out;
}

function summarise(samples,pick){
 const out={};
 for(const profileName of PROFILE_NAMES){
  const rows=samples.filter(sample=>sample.profile===profileName);
  if(rows.length)out[profileName]=pick(rows);
 }
 return out;
}
const timings=(rows,key)=>Object.fromEntries(Object.keys(rows[0][key]).filter(name=>name.endsWith('_ms')).map(name=>[name,spread(rows.map(row=>row[key][name]))]));

(async()=>{
 const browser=await PW.launch({headless:true,args:['--no-sandbox','--enable-unsafe-swiftshader']});
 const report={label:LABEL,git:execFileSync('git',['rev-parse','HEAD'],{cwd:ROOT}).toString().trim(),
  dirty:execFileSync('git',['status','--porcelain','--untracked-files=no'],{cwd:ROOT}).toString().trim().split('\n').filter(Boolean).length,
  scope:'headless Chromium; behaviour and relative cost on this machine, not a phone or a headset',
  machine:{cpu:os.cpus()[0]?.model,logical_cores:os.cpus().length,memory_gb:round(os.totalmem()/2**30),platform:os.platform()+' '+os.release()},
  browser:browser.version(),runs:RUNS,profiles:Object.fromEntries(PROFILE_NAMES.map(name=>[name,PROFILES[name]])),models:{},designer:null};
 try{
  fs.writeFileSync(path.join(FIXTURES,'apartment.page.json'),JSON.stringify(await pageExample(browser)));
  if(COMPARE){
   report.compare_layouts=await compareLayouts(browser);
   fs.writeFileSync(path.join(OUT,LABEL+'.json'),JSON.stringify(report,null,1));
   console.log('VIEWER LAYOUTS: '+path.join(OUT,LABEL+'.json'));
   return;
  }
  fixturesFor(FIXTURES,null);
  const rows=JSON.parse(fs.readFileSync(path.join(FIXTURES,'fixtures.json'),'utf8')).filter(row=>MODELS.includes(row.kind));
  for(const row of rows){
   const entry=report.models[row.kind]={title:row.title,revision:row.revision,model_hash:row.model_hash,levels:row.levels,
    model_elements:row.elements,drawn_parts:row.drawn_parts,materials:row.materials,asset:artifactSizes(path.join(FIXTURES,row.gltf))};
   if(ENGINES.includes('approved')){
    const samples=[];
    for(const profileName of PROFILE_NAMES)for(let run=1;run<=RUNS;run++){samples.push(await approvedRun(browser,row,profileName,run));console.error('approved',row.kind,profileName,run,'first frame',round(samples.at(-1).cold.first_usable_frame_ms),'ms');}
    entry.approved={samples,summary:summarise(samples,list=>({cold:timings(list,'cold'),decode:list[0].decode,scene:list[0].scene,draw_calls:list[0].draw_calls,
     view_ms:spread(list.flatMap(row=>row.view_ms)),transition_frames:frames(list.flatMap(row=>row.transition_intervals_ms)),
     tour:{...frames(list.flatMap(row=>row.tour_intervals_ms)),frames_drawn:spread(list.map(row=>row.tour_frames_drawn))},
     walk_start_ms:spread(list.map(row=>row.walk.start_ms)),walk:list[0].walk,
     walk_forward_frames_3s:spread(list.map(row=>row.walk.forward_3s.frames)),warm_show_ms:list[0].warm_show_ms?spread(list[0].warm_show_ms):null,
     reopen_heap_mb:list[0].reopen_heap_bytes?list[0].reopen_heap_bytes.map(v=>round(v/2**20)):null,reopen_live_objects:list[0].reopen_live_objects??null,context_loss:list[0].context_loss??null,
     hardware:list[0].hardware,page_errors:list.flatMap(row=>row.page_errors)}))};
   }
   if(ENGINES.includes('visitor')){
    const samples=[];
    for(const profileName of PROFILE_NAMES)for(let run=1;run<=RUNS;run++){samples.push(await visitorRun(browser,row,profileName,run));console.error('visitor',row.kind,profileName,run,'build',samples.at(-1).build_ms,'ms');}
    entry.visitor={samples,summary:summarise(samples,list=>({page_ready_ms:spread(list.map(row=>row.page_ready_ms)),build_ms:spread(list.map(row=>row.build_ms)),scene:list[0].scene,
     tour:frames(list.flatMap(row=>row.tour_intervals_ms)),walk_start_ms:spread(list.map(row=>row.walk.start_ms)),walk_active:list.every(row=>row.walk.active),
     walk_forward_frames_3s:spread(list.map(row=>row.walk.forward_3s.frames)),warm_build_ms:list[0].warm_build_ms?spread(list[0].warm_build_ms):null,
     reopen_heap_mb:list[0].reopen_heap_bytes?list[0].reopen_heap_bytes.map(v=>round(v/2**20)):null,reopen_gpu_counts:list[0].reopen_gpu_counts??null,
     hardware:list[0].hardware,page_errors:list.flatMap(row=>row.page_errors)}))};
   }
   fs.writeFileSync(path.join(OUT,LABEL+'.json'),JSON.stringify(report,null,1));
  }
  if(SWITCHES&&ENGINES.includes('approved'))report.switching=await switchRun(browser,rows,PROFILE_NAMES[0]);
  if(ENGINES.includes('designer')){
   const samples=[];
   for(const profileName of PROFILE_NAMES)for(let run=1;run<=RUNS;run++)samples.push(await designerRun(browser,profileName,run));
   report.designer={fixture:'tests/remediation/fixtures/designer/villa_launch_model.glb',samples,summary:summarise(samples,list=>({model_bytes:list[0].model_bytes,cold:timings(list,'cold'),page_errors:list.flatMap(row=>row.page_errors)}))};
  }
  fs.writeFileSync(path.join(OUT,LABEL+'.json'),JSON.stringify(report,null,1));
  console.log('VIEWER BASELINE: '+path.join(OUT,LABEL+'.json'));
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exit(1);});
