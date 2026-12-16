'use strict';
// Photographed surfaces in the visitor's 3D view (owner 2026-12-05). The view draws its first
// picture with the patterns the code generates; after that picture it fetches the photographed
// sets the open building has a use for (CC0, listed in acs_pbr.json) and puts each in place of
// its pattern. Served like production (the shipped public/ tree, the real CSP, every backend
// request aborted).
//
// The page refuses the photographs on a software renderer, and a CI browser is one. The cases
// that need them tell the page it has a hardware GPU; the pixels are still drawn in software, so
// nothing here measures speed or judges the look. What is proved:
//  - the building is drawn before any request under assets/materials/ leaves, and stays drawn
//    with its patterns for as long as those requests take;
//  - what is requested is the contract's list for the device tier, once, inside its byte budget;
//  - every patterned surface takes its photograph at the pattern's size in metres;
//  - a rebuild asks for nothing again; a warehouse floor takes concrete, a dwelling floor tile;
//  - an export is byte for byte the export of a page that never loaded a photograph;
//  - a missing image, a missing list, an unreadable list and a list that names another address
//    leave the patterns where they were, with no error and no request to that address;
//  - a software renderer, data saver and «?surfaces=generated» request nothing at all.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const PW=require('../../tools/pw_chromium.js');
const G=require('./lib_guest_browser.cjs');
const ORIGIN='https://acs-surface-textures.test';
const MATERIALS=path.join(G.PUB,'assets/materials');
const MANIFEST=JSON.parse(fs.readFileSync(path.join(MATERIALS,'manifest.json'),'utf8'));
const LISTED=new Set(MANIFEST.sets.flatMap(set=>Object.values(set.maps).flatMap(byKind=>Object.values(byKind).map(file=>'/'+file.path))));
const bytesOf=pathname=>fs.statSync(path.join(G.PUB,pathname)).size;
const PHONE=G.SIZES.find(size=>size.name==='phone'),DESKTOP=G.SIZES.find(size=>size.name==='desktop');
let checks=0;
const ok=(condition,message)=>{assert.ok(condition,message);checks++;};
const same=(actual,expected,message)=>{assert.deepEqual(actual,expected,message);checks++;};

// Runs in the page before any of its scripts. `gpu` makes the renderer's name a hardware one.
function device({gpu,memory,saveData}){
 if(gpu)for(const proto of [window.WebGLRenderingContext?.prototype,window.WebGL2RenderingContext?.prototype]){
  if(!proto)continue;const real=proto.getParameter;
  proto.getParameter=function(name){if(name===37446)return 'Apple GPU';if(name===37445)return 'Apple Inc.';return real.call(this,name);};
 }
 Object.defineProperty(Navigator.prototype,'deviceMemory',{configurable:true,get:()=>memory});
 Object.defineProperty(Navigator.prototype,'connection',{configurable:true,get:()=>({saveData,effectiveType:'4g'})});
}
async function visitor(browser,size,{gpu=true,memory=8,saveData=false,query='?guest=1',hold=false,answer=null}={}){
 const {context,backend}=await G.guestContext(browser,size,ORIGIN);
 context.setDefaultTimeout(90000);
 await context.addInitScript(device,{gpu,memory,saveData});
 const asked=[];let release=()=>{};const gate=hold?new Promise(done=>{release=done;}):null;
 // Registered after the harness's own route, so it is asked first; `fallback` hands the request on.
 await context.route('**/assets/materials/**',async route=>{
  const pathname=new URL(route.request().url()).pathname;
  asked.push(pathname);
  if(gate)await gate;
  const reply=answer?.(pathname);
  return reply?route.fulfill(reply):route.fallback();
 });
 const {page,errors}=await G.openGuest(context,ORIGIN,query);
 const noisy=[];
 // The driver's note that this test's own readPixels stalls the pipeline is not a complaint.
 page.on('console',message=>{const text=message.text();
  if(/^(error|warning)$/.test(message.type())&&/texture|WebGL|GL_|THREE/i.test(text)&&!/GPU stall due to ReadPixels/.test(text))noisy.push(text.slice(0,160));});
 return {context,backend,page,errors,noisy,asked,release};
}
const state=page=>page.evaluate(()=>window.ACS.surfaceTextures?.state()??null);
async function settled(page){
 await page.waitForFunction(()=>window.ACS.surfaceTextures&&window.ACS.guestRenderStats().draws>0);
 return page.evaluate(async()=>{await window.ACS.surfaceTextures.whenSettled();return window.ACS.surfaceTextures.state();});
}
// Every material of the scene that shows a generated pattern or a photograph.
function surfaces(page){
 return page.evaluate(async()=>{
  const {scene}=await import('/app/render/scene.js'),rows=[],seen=new Set();
  // A furniture piece's own picture comes from inside its .glb as a blob: image (render/furniture-models.mjs);
  // it is no surface of the building and this feature never swaps it, so it is not counted here.
  const address=image=>image instanceof HTMLImageElement&&!image.src.startsWith('blob:')?new URL(image.src).pathname:null;
  scene.traverse(node=>{
   if(!node.isMesh)return;
   for(const material of Array.isArray(node.material)?node.material:[node.material]){
    if(!material?.isMeshStandardMaterial||!material.map||seen.has(material))continue;
    seen.add(material);
    const map=material.map,photo=address(map.image);
    if(!photo&&!map.userData?.acsSurfacePattern)continue;
    rows.push({id:material.uuid,name:material.userData.matName||node.name||'',photo,pattern:map.userData?.acsSurfacePattern||null,
     repeat:[map.repeat.x,map.repeat.y],metres:map.userData?.acsSurfaceModuleM||material.userData.texScale||null,
     bump:!!material.bumpMap,normal:material.normalMap?address(material.normalMap.image):null});
   }
  });
  return rows;
 });
}
// The picture on screen, sampled on a grid after one forced frame of the page's own renderer.
function picture(page){
 return page.evaluate(async()=>{
  const w=await import('/app/ui/workspace-ui-wiring.js'),s=await import('/app/render/scene.js');
  s.renderer.render(s.scene,w.camera);
  const gl=s.renderer.getContext(),W=gl.drawingBufferWidth,H=gl.drawingBufferHeight,px=new Uint8Array(4),out=[];
  for(let y=1;y<32;y++)for(let x=1;x<32;x++){gl.readPixels(Math.floor(W*x/32),Math.floor(H*y/32),1,1,gl.RGBA,gl.UNSIGNED_BYTE,px);out.push(px[0]|px[1]<<8|px[2]<<16);}
  return out;
 });
}
const colours=samples=>new Set(samples).size;
// The look before this feature: the pattern as its map, its relief as a bump map (the ground's
// paving has none), no normal map.
const generated=rows=>rows.length>0&&rows.every(row=>row.pattern&&!row.photo&&!row.normal&&(row.bump||row.pattern==='paving'));
const GLBS=new Map();
async function exported(page){
 const [download]=await Promise.all([page.waitForEvent('download',{timeout:60000}),page.evaluate(()=>document.getElementById('bGlb').click())]);
 const blob=fs.readFileSync(await download.path());
 const file={bytes:blob.length,sha256:crypto.createHash('sha256').update(blob).digest('hex')};
 GLBS.set(file.sha256,blob);
 return file;
}
// When two exports differ, say where: the JSON paths whose values differ, the binary chunk's
// length, and the first bytes of it that differ. Both files are kept under logs/ for the CI
// artifact. Only a failing comparison writes anything.
function glbParts(blob){
 const jsonLength=blob.readUInt32LE(12),json=JSON.parse(blob.slice(20,20+jsonLength).toString('utf8').replace(/[ \u0000]+$/,''));
 const at=20+jsonLength,bin=at<blob.length?blob.slice(at+8,at+8+blob.readUInt32LE(at)):Buffer.alloc(0);
 return {json,bin};
}
function jsonDifferences(a,b,where,out){
 if(out.length>=40)return out;
 if(a&&b&&typeof a==='object'&&typeof b==='object'){
  for(const key of new Set([...Object.keys(a),...Object.keys(b)]))jsonDifferences(a[key],b[key],where+'/'+key,out);
 }else if(JSON.stringify(a)!==JSON.stringify(b))out.push(where+': '+JSON.stringify(a)+' → '+JSON.stringify(b));
 return out;
}
function explainGlb(plain,photographed,label){
 const a=GLBS.get(plain.sha256),b=GLBS.get(photographed.sha256);
 if(!a||!b||plain.sha256===photographed.sha256)return;
 const dir=path.join(__dirname,'..','..','logs','glb-mismatch');
 try{fs.mkdirSync(dir,{recursive:true});fs.writeFileSync(path.join(dir,label+'-plain.glb'),a);fs.writeFileSync(path.join(dir,label+'-photographed.glb'),b);}catch(error){console.log('GLB evidence not written: '+error.message);}
 const pa=glbParts(a),pb=glbParts(b);
 console.log('GLB difference ('+label+'): '+a.length+' → '+b.length+' bytes; binary chunk '+pa.bin.length+' → '+pb.bin.length);
 for(const line of jsonDifferences(pa.json,pb.json,'',[]))console.log('  json '+line);
 const first=pa.bin.findIndex((value,index)=>value!==pb.bin[index]);
 if(first>=0)console.log('  binary differs first at byte '+first);
}
async function chooseStart(page,id){
 if(!await page.locator('#guestStartDialog').evaluate(element=>element.open))await page.locator('#guestStart').click();
 await page.locator('#'+id).click();
}
function assertQuiet(run,what){
 same(run.errors,[],what+': no page error');
 same(run.noisy,[],what+': no renderer complaint about a texture');
 ok(!run.backend.some(url=>!url.startsWith(ORIGIN)),what+': no request leaves the site ('+run.backend.filter(url=>!url.startsWith(ORIGIN)).join(' ')+')');
}

// The whole path on one screen size: first picture, the requests, the swap, a rebuild, an export.
async function photographs(browser,size,tier,plainExport){
 const run=await visitor(browser,size,{hold:true}),{page}=run;
 // 1. The list is asked for only after the building is drawn; it is held here, unanswered.
 await page.waitForFunction(()=>window.ACS.surfaceTextures?.state().frames_before_request>0);
 for(let i=0;i<100&&!run.asked.length;i++)await page.waitForTimeout(100);
 same(run.asked,['/assets/materials/manifest.json'],size.name+': the first and only request so far is the list');
 const waiting=await state(page);
 ok(waiting.frames_before_request>=1&&(await page.evaluate(()=>window.ACS.guestRenderStats().draws))>=1,size.name+': the building was drawn before that request left');
 same([waiting.state,waiting.photographed],['loading',0],size.name+': nothing is photographed while the request is out');
 ok(waiting.materials>0,size.name+': the building has patterned surfaces to replace');
 const before=await surfaces(page),beforePicture=await picture(page);
 ok(before.length===waiting.materials&&generated(before),size.name+': every one of them shows its generated pattern ('+before.length+' of '+waiting.materials+')');
 ok(colours(beforePicture)>24,size.name+': the canvas shows the building while the photographs are still out ('+colours(beforePicture)+' colours)');
 // 2. Answered: exactly the tier's files, once each, inside the budget, and every surface swapped.
 run.release();
 const ready=await settled(page);
 same([ready.state,ready.error,ready.tier],['ready',null,tier],size.name+': ready on the '+tier+' tier');
 same([ready.photographed,ready.materials,ready.without_set],[waiting.materials,waiting.materials,0],size.name+': every patterned surface took its photograph');
 const images=run.asked.slice(1),sizes=MANIFEST.size_tiers[tier];
 ok(images.length>0&&images.every(pathname=>LISTED.has(pathname)),size.name+': every image asked for is in the contract list');
 same(new Set(run.asked).size,run.asked.length,size.name+': nothing is asked for twice');
 ok(images.filter(p=>/-color-/.test(p)).every(p=>p.endsWith(sizes.base_color===1024?'-1k.jpg':'-512.jpg'))
  &&images.filter(p=>/-normal-/.test(p)).every(p=>p.endsWith(sizes.normal===1024?'-1k.jpg':'-512.jpg')),size.name+': the '+tier+' tier takes its own sizes ('+images.join(' ')+')');
 const total=images.reduce((sum,pathname)=>sum+bytesOf(pathname),0);
 same(ready.bytes,total,size.name+': the page counts the bytes it was sent');
 same(ready.budget_bytes,MANIFEST.download_budget_bytes[tier==='desktop'?'desktop':'phone'],size.name+': the tier budget is the contract budget');
 ok(total<=ready.budget_bytes,size.name+': '+total+' bytes is inside the '+ready.budget_bytes+'-byte budget');
 const after=await surfaces(page),byId=new Map(before.map(row=>[row.id,row]));
 for(const row of after){
  const was=byId.get(row.id),set=MANIFEST.sets.find(entry=>row.photo.startsWith('/assets/materials/'+entry.id+'-color-'));
  ok(was&&set&&set.replaces.pattern===was.pattern,size.name+': '+row.name+' shows the set of its own pattern');
  ok(!row.bump&&(row.normal?LISTED.has(row.normal):!Object.values(set.maps).some(byKind=>byKind.normal)),size.name+': '+row.name+' has the set\'s normal map and no generated bump');
  const want=[was.repeat[0]*was.metres/set.tile_size_m[0],was.repeat[1]*was.metres/set.tile_size_m[1]];
  ok(Math.abs(row.repeat[0]-want[0])<1e-6&&Math.abs(row.repeat[1]-want[1])<1e-6,size.name+': '+row.name+' repeats every '+set.tile_size_m.join('×')+' m');
 }
 const afterPicture=await picture(page);
 ok(colours(afterPicture)>24,size.name+': the canvas shows the building with its photographs');
 ok(afterPicture.some((value,index)=>value!==beforePicture[index]),size.name+': the photographs are in the picture, not only in the materials');
 // 3. A rebuild of the same building: the photographs are back at once and nothing is fetched.
 const requests=run.asked.length;
 await page.evaluate(()=>window.ACS.setModel(window.ACS.exportModel()));
 const rebuilt=await settled(page);
 same([rebuilt.state,rebuilt.photographed===rebuilt.materials,run.asked.length],['ready',true,requests],size.name+': a rebuild reuses what is in memory');
 // 4. An export carries what it carried before the photographs existed.
 if(plainExport){
  const photographedExport=await exported(page);
  explainGlb(plainExport,photographedExport,size.name);
  same(photographedExport,plainExport,size.name+': the exported GLB is byte for byte the one a page without photographs exports');
  const back=await state(page);
  same([back.suspended,back.photographed===back.materials],[false,true],size.name+': the photographs are back after the export');
 }
 assertQuiet(run,size.name);
 await run.context.close();
 console.log('PASS '+size.name+': '+images.length+' images, '+total+' bytes on the '+tier+' tier, '+after.length+' surfaces');
}

// What the same page exports when it was asked for the generated patterns only.
async function plainExport(browser){
 const run=await visitor(browser,PHONE,{query:'?guest=1&surfaces=generated'});
 const skipped=await settled(run.page);
 same([skipped.state,skipped.reason,skipped.photographed],['skipped','asked_for_generated',0],'«?surfaces=generated» keeps the patterns');
 const file=await exported(run.page);
 same(run.asked,[],'«?surfaces=generated» requests nothing under assets/materials/');
 assertQuiet(run,'generated only');
 await run.context.close();
 console.log('PASS «?surfaces=generated»: no request, export '+file.bytes+' bytes');
 return file;
}

async function refusals(browser){
 for(const [what,options,reason] of [
  ['a software renderer',{gpu:false},'software_renderer'],
  ['data saver',{saveData:true},'data_saver'],
 ]){
  const run=await visitor(browser,PHONE,options);
  const skipped=await settled(run.page);
  same([skipped.state,skipped.reason,skipped.photographed,skipped.frames_before_request],['skipped',reason,0,null],what+' keeps the patterns');
  ok(generated(await surfaces(run.page)),what+': every surface shows its generated pattern');
  await run.page.waitForTimeout(1500);
  same(run.asked,[],what+' requests nothing under assets/materials/');
  assertQuiet(run,what);
  await run.context.close();
  console.log('PASS '+what+': skipped, no request');
 }
 // Little memory: the small files of every map.
 const small=await visitor(browser,PHONE,{memory:2});
 const ready=await settled(small.page);
 same([ready.state,ready.tier,ready.photographed===ready.materials],['ready','constrained',true],'2 GB of memory takes the constrained tier');
 ok(small.asked.slice(1).every(pathname=>pathname.endsWith('-512.jpg')),'the constrained tier takes 512 px files only');
 assertQuiet(small,'constrained');
 await small.context.close();
 console.log('PASS constrained tier: '+(small.asked.length-1)+' images of 512 px');
}

async function fallbacks(browser){
 const gone={status:404,body:''};
 const broken=JSON.stringify({...MANIFEST,sets:MANIFEST.sets.map((set,index)=>index?set:{...set,maps:{...set.maps,
  1024:{...set.maps['1024'],base_color:{...set.maps['1024'].base_color,path:'https://textures.invalid/paving.jpg'}}}})});
 const json=body=>({status:200,headers:{'content-type':'application/json'},body});
 for(const [what,answer,expected] of [
  ['one image missing',pathname=>pathname.endsWith('/tile-color-1k.jpg')?gone:null,{state:'ready',failed:['tile']}],
  ['an image that is not an image',pathname=>pathname.endsWith('/wood-normal-512.jpg')?{status:200,headers:{'content-type':'image/jpeg'},body:'not a picture'}:null,{state:'ready',failed:['wood']}],
  ['the list missing',pathname=>pathname.endsWith('/manifest.json')?gone:null,{state:'failed',failed:null}],
  ['the list unreadable',pathname=>pathname.endsWith('/manifest.json')?json('{"schema":'):null,{state:'failed',failed:null}],
  ['a list that names another address',pathname=>pathname.endsWith('/manifest.json')?json(broken):null,{state:'failed',failed:null}],
 ]){
  const run=await visitor(browser,PHONE,{answer}),{page}=run;
  const end=await settled(page),rows=await surfaces(page);
  same(end.state,expected.state,what+': the loader ends '+expected.state);
  if(expected.failed){
   same(Object.keys(end.sets).filter(id=>end.sets[id].state==='failed'),expected.failed,what+': only that set is given up');
   const lost=new Set(MANIFEST.sets.filter(set=>expected.failed.includes(set.id)).map(set=>set.replaces.pattern));
   const kept=rows.filter(row=>!row.photo);
   ok(generated(kept)&&kept.every(row=>lost.has(row.pattern)),what+': its surfaces keep their generated pattern');
   ok(rows.some(row=>row.photo)&&rows.filter(row=>row.photo).every(row=>!lost.has(MANIFEST.sets.find(set=>row.photo.startsWith('/assets/materials/'+set.id+'-color-')).replaces.pattern)),what+': the other sets are shown');
   same(end.bytes,run.asked.slice(1).filter(pathname=>!expected.failed.some(id=>pathname.startsWith('/assets/materials/'+id+'-'))).reduce((sum,pathname)=>sum+bytesOf(pathname),0),what+': a set that failed is not counted');
  }else{
   same([end.photographed,run.asked],[0,['/assets/materials/manifest.json']],what+': no image is asked for');
   ok(typeof end.error==='string'&&end.error.length>0,what+': the reason is kept ('+end.error+')');
   ok(generated(rows),what+': every surface keeps its generated pattern');
  }
  ok(colours(await picture(page))>24,what+': the canvas still shows the building');
  assertQuiet(run,what);
  await run.context.close();
  console.log('PASS '+what+': '+end.state+', patterns kept');
 }
}

async function warehouse(browser){
 const run=await visitor(browser,PHONE),{page}=run;
 const dwelling=await settled(page);
 ok(dwelling.sets.tile?.state==='ready'&&!dwelling.sets['concrete-floor'],'the example building takes floor tile');
 await chooseStart(page,'guestWarehouse');
 await page.waitForFunction(()=>window.ACS.exportModel()?.site.w===120);
 const shed=await settled(page),rows=await surfaces(page);
 same([shed.state,shed.sets['concrete-floor']?.state,shed.photographed],['ready','ready',shed.materials-shed.without_set],'the warehouse takes the concrete floor');
 // Its cameras, counters and sofas show patterns no photographed set stands in for: they stay as they were.
 const answered=new Set(MANIFEST.sets.map(set=>set.replaces.pattern)),bare=rows.filter(row=>!row.photo);
 same(bare.length,shed.without_set,'the page counts the surfaces it has no photograph for');
 ok(bare.every(row=>!answered.has(row.pattern)&&row.bump&&!row.normal),'a pattern without a set keeps its generated look ('+[...new Set(bare.map(row=>row.pattern))].join(' ')+')');
 const floors=rows.filter(row=>row.photo&&/\/(tile|concrete-floor)-color-/.test(row.photo));
 ok(floors.length>0&&floors.every(row=>row.photo.includes('/concrete-floor-color-')&&!row.normal),'a warehouse floor is concrete, with no normal map');
 ok(shed.bytes<=shed.budget_bytes,'both buildings together stay inside the budget ('+shed.bytes+' of '+shed.budget_bytes+')');
 assertQuiet(run,'warehouse');
 await run.context.close();
 console.log('PASS warehouse: concrete floor in place of tile');
}

(async()=>{
 const browser=await PW.launch();
 try{
  const plain=await plainExport(browser);
  await photographs(browser,PHONE,'phone',plain);
  await photographs(browser,DESKTOP,'desktop',null);
  await refusals(browser);
  await fallbacks(browser);
  await warehouse(browser);
 }finally{await browser.close();}
 console.log('SURFACE TEXTURES BROWSER: '+checks+' checks passed (software-drawn; no speed or look is claimed).');
})().catch(error=>{console.error(error);process.exit(1);});
