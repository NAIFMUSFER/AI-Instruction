'use strict';
// The approved version in the visitor's studio (owner 2026-12-17, step 2 of 6: one engine). The
// studio's presentation over the approved version's OWN geometry: the server's approved 3D file,
// read through core/approved-gltf.mjs embeddedGLB and handed to window.ACS.setApprovedModel
// (render/approved-in-studio.mjs). Never rebuilt in the browser by compile().
//
// On the visitor's page with its real CSP, every backend request aborted, the approved fixtures
// built by the backend's own compiler (approved_viewer_fixtures.py, no provider call):
//  - compile() is not called, neither for the version nor for a presentation rebuild
//    (acsBuildDefects() keeps its identity: compile() replaces it first thing; negative witness:
//    the same building through setModel does replace it);
//  - the building's meshes are exactly the file's: the same names, count, positions, normals,
//    indices and world matrices as an independent parse of the same bytes;
//  - each takes the studio's material for its kind (the shared material cache, its textures,
//    coordinates in metres), not the file's own;
//  - its layers and storeys are registered, the plot is on no storey, the studio's joinery stands
//    beside the doors, the furnished rooms draw the design's own pieces in detail in the place of the
//    file's plain ones, which come back with the furniture off, and hide nothing else approved;
//  - the tour's room names and the room card read the version's own model;
//  - no page error and no console error; desktop and phone screenshots.
const assert=require('node:assert/strict');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const PW=require('../../tools/pw_chromium.js');
const L=require('./lib_guest_browser.cjs');
const {readJSON,readText}=require('../lib/fixture_files.js');
const ORIGIN='https://acs-studio-approved.test';
const output=process.env.ACS_STUDIO_APPROVED_OUTPUT?path.resolve(process.env.ACS_STUDIO_APPROVED_OUTPUT):fs.mkdtempSync(path.join(os.tmpdir(),'acs-studio-approved-'));
fs.mkdirSync(output,{recursive:true});
const fixtureDir=fs.mkdtempSync(path.join(os.tmpdir(),'acs-studio-approved-fixtures-'));
execFileSync(process.env.PYTHON||'python',['tests/remediation/approved_viewer_fixtures.py',fixtureDir,'furnished'],{cwd:L.ROOT,stdio:'inherit'});
const fixtures=readJSON(path.join(fixtureDir,'fixtures.json')).map(f=>({
 ...f,text:readText(path.join(fixtureDir,f.gltf)),building:readJSON(path.join(fixtureDir,f.kind+'.canonical.json'))}));
const RUNS=[['residential','phone'],['residential','desktop'],['warehouse','desktop']];

// In the page: the fixture through embeddedGLB, then setApprovedModel; what the studio shows,
// against an independent parse of the same bytes.
async function showApproved(page,fixture){
 return page.evaluate(async({text,building,revision,receipt})=>{
  const {embeddedGLB}=await import('/app/core/approved-gltf.mjs');
  const V=await import('/app/core/viewer.js');
  const witness=V.acsBuildDefects();
  window.__studioApprovedWitness=witness;
  const glb=embeddedGLB(new TextEncoder().encode(text),revision,receipt),copy=glb.slice(0);
  const result=await window.ACS.setApprovedModel({glb,building,revisionId:revision});
  window.__studioApprovedCopy=copy;
  return {result,compiled:V.acsBuildDefects()!==witness,state:window.ACS.approvedModelState()};
 },{text:fixture.text,building:fixture.building,revision:fixture.revision,receipt:fixture.receipt});
}
// What the scene holds, measured in the page.
async function inspect(page){
 return page.evaluate(async()=>{
  const W=await import('/app/ui/workspace-ui-wiring.js'),V=await import('/app/core/viewer.js');
  const {approvedStudioName}=await import('/app/render/approved-in-studio.mjs');
  const {STAIR_STONE,stairPart}=await import('/app/core/stair-parts.mjs');
  const {GLTFLoader}=await import('three/addons/loaders/GLTFLoader.js');
  const ref=await new GLTFLoader().parseAsync(window.__studioApprovedCopy.slice(0),'');
  const refMeshes=[];ref.scene.updateMatrixWorld(true);ref.scene.traverse(o=>{if(o.isMesh)refMeshes.push(o);});
  const refName=o=>ref.parser.json.nodes[ref.parser.associations.get(o).nodes].name;
  const shown=[];W.model.updateMatrixWorld(true);W.model.traverse(o=>{if(o.isMesh)shown.push(o);});
  const same=(a,b)=>!!a&&!!b&&a.length===b.length&&a.every((v,i)=>v===b[i]);
  const cached=new Set(Object.values(V.matCache)),refMaterials=new Set(refMeshes.map(o=>o.material));
  const problems=[];
  shown.forEach((mesh,i)=>{
   const r=refMeshes[i],original=mesh.userData.acs_approved?.name;
   if(original!==refName(r))problems.push('name '+i+' '+original+' ≠ '+refName(r));
   if(mesh.name!==approvedStudioName(original))problems.push('studio name '+mesh.name);
   if(!same(mesh.geometry.attributes.position.array,r.geometry.attributes.position.array))problems.push('position '+original);
   if(!same(mesh.geometry.attributes.normal.array,r.geometry.attributes.normal.array))problems.push('normal '+original);
   if(!same(mesh.geometry.index?.array,r.geometry.index?.array))problems.push('index '+original);
   if(!same(mesh.matrixWorld.elements,r.matrixWorld.elements))problems.push('matrix '+original);
   if(!cached.has(mesh.material)||refMaterials.has(mesh.material))problems.push('material not the studio\'s '+original);
   const [base,tint]=String(r.material.name).split('@');
   if(Object.hasOwn(V.MAT,base)){
    if(mesh.material!==V.getMat(base,tint||(base==='concrete_m'&&stairPart(refName(r))?STAIR_STONE:null)))problems.push('material '+original+' is not getMat('+base+')');
    if(V.TEXMAP[base]&&!(mesh.material.map&&mesh.material.userData.texScale===V.TEXMAP[base][1]))problems.push('texture '+original);
   }else if(!mesh.material.userData.approvedFile)problems.push('file material '+original);
   if(mesh.parent!==W.model)problems.push('not a direct child '+original);
  });
  // a wall's texture coordinates are in metres over the plaster's 2.2 m, as compile() gives its boxes
  const wall=shown.find(o=>o.userData.acs_approved.kind==='WALL'),box=new (wall.geometry.boundingBox?.constructor||Object)();
  wall.geometry.computeBoundingBox();const b=wall.geometry.boundingBox;
  const uv=wall.geometry.attributes.uv.array,maxUV=Math.max(...uv),maxDim=Math.max(b.max.x-b.min.x,b.max.y-b.min.y,b.max.z-b.min.z);
  const site=shown.filter(o=>o.userData.acs_approved.site),groundPlane=site.find(o=>o.userData.acs_approved.name.startsWith('SITE|GROUND|'));
  let planeBottom=null;if(groundPlane){groundPlane.geometry.computeBoundingBox();planeBottom=groundPlane.geometry.boundingBox.min.y;}
  const registry=Object.fromEntries(Object.entries(W.registry).map(([k,v])=>[k,v.meshes.length]));
  const joinery=W.model.parent?.children.filter(o=>/^PQ_GUEST_(JOINERY|DOCK_FINISH)$/.test(o.name)).reduce((n,g)=>n+g.children.length,0)??0;
  return {count:shown.length,refCount:refMeshes.length,nodes:ref.parser.json.nodes.length,problems:problems.slice(0,12),problemCount:problems.length,
   kinds:[...new Set(shown.map(o=>o.userData.acs_approved.kind))].sort(),registry,floors:[...W.floorsFound].sort(),
   siteFloors:[...new Set(site.map(o=>o.userData.floor))],siteCount:site.length,
   buttons:[...document.querySelectorAll('#floors [data-floor]')].map(b=>[b.dataset.floor,b.textContent]),
   uv:{maxUV,maxDim,scale:V.TEXMAP.wall[1]},groundY:W.ground.position.y,planeBottom,joinery,
   hiddenApproved:shown.filter(o=>!o.visible).map(o=>o.name).slice(0,8),
   building:JSON.stringify(window.ACS.exportModel()),status:document.getElementById('status').textContent,
   autosave:window.ACS.guestAutosaveReady,witness:V.acsBuildDefects()===window.__studioApprovedWitness};
 });
}
// A point over a room of the version: the first hit the viewport's selection resolves (its own rule).
async function approvedRoomPoint(page){
 return page.evaluate(async()=>{
  const {model,camera,lastBuilding}=await import('/app/ui/workspace-ui-wiring.js');
  const {canonicalSelectionForMesh}=await import('/app/ui/workspace-viewport-selection.js');
  const {Raycaster,Vector2}=await import('three'),ray=new Raycaster();
  const canvas=document.querySelector('#app canvas');
  for(const ry of [.5,.45,.55,.4,.6,.35,.65])for(const rx of [.4,.45,.35,.5,.3,.55,.6]){
   const x=Math.round(innerWidth*rx),y=Math.round(innerHeight*ry);
   if(document.elementFromPoint(x,y)!==canvas)continue;
   ray.setFromCamera(new Vector2(x/innerWidth*2-1,-y/innerHeight*2+1),camera);
   for(const hit of ray.intersectObject(model,true)){
    if(!hit.object.visible)continue;
    const selection=canonicalSelectionForMesh(hit.object,lastBuilding,'bld_0');
    if(!selection)continue;
    if(selection.target_kind==='SPACE')return {x,y,room:selection.room_id,level:selection.level_index,tag:hit.object.name};
    break;
   }
  }
  return null;
 });
}
async function run(){
 const browser=await PW.launch();let passed=0,stairsSeen=0;const shots=[];
 try{
  for(const [kind,sizeName] of RUNS){
   const fixture=fixtures.find(f=>f.kind===kind),size=L.SIZES.find(s=>s.name===sizeName),label=kind+' '+sizeName;
   const {context,backend}=await L.guestContext(browser,size,ORIGIN);
   const consoleErrors=[];
   context.on('console',message=>{if(message.type()==='error')consoleErrors.push(message.text());});
   const {page,errors}=await L.openGuest(context,ORIGIN);
   const shown=await showApproved(page,fixture);
   assert.equal(shown.result.shown,true,label+': the approved version is shown');
   assert.equal(shown.compiled,false,label+': compile() was not called for the approved version');
   assert.equal(shown.state.revision_id,fixture.revision);assert.equal(shown.state.shown,true);
   // the first frames, the staging after them
   await page.waitForFunction(()=>{const s=window.ACS.stagingState();return !s.pending;},null,{timeout:30000});
   const seen=await inspect(page);
   assert.equal(seen.witness,true,label+': compile() was not called by the presentation either');
   assert.equal(seen.count,seen.refCount,label+': as many meshes as the file');
   assert.equal(seen.count,seen.nodes,label+': one mesh per node of the file');
   assert.equal(shown.result.meshes,seen.count);
   assert.deepEqual(seen.problems,[],label+': each mesh is the file\'s own, in the studio\'s material ('+seen.problemCount+' problems)');
   assert.ok(Math.abs(seen.uv.maxUV-seen.uv.maxDim/seen.uv.scale)<1e-3,label+': texture coordinates in metres '+JSON.stringify(seen.uv));
   for(const layer of seen.kinds.filter(k=>k!=='SITE'))assert.ok(seen.registry[layer]>0,label+': layer registered '+layer);
   const levels=[...new Set(fixture.building.levels.map(l=>'F'+l.index))].sort();
   assert.deepEqual(seen.floors,levels,label+': the storeys are the version\'s');
   assert.deepEqual(seen.buttons.map(b=>b[0]),['all',...levels],label+': a button per storey');
   if(fixture.building.levels.some(l=>l.kind==='roof'))assert.ok(seen.buttons.some(b=>b[1]==='السطح'),label+': the roof is named');
   assert.ok(seen.siteCount>0,label+': the file\'s plot is shown');
   assert.deepEqual(seen.siteFloors,['SITE'],label+': the plot is on no storey');
   assert.ok(seen.planeBottom!==null&&seen.groundY<seen.planeBottom,label+': the presentation ground lies under the file\'s plot');
   if(kind==='residential')assert.ok(seen.joinery>0,label+': the studio\'s joinery stands beside the doors');
   assert.equal(seen.building,JSON.stringify(fixture.building),label+': the version\'s own model is the studio\'s model');
   assert.match(seen.status,/^النسخة المعتمدة: /,label+': the status line names the approved version');
   assert.equal(seen.autosave,false,label+': the visitor\'s autosave does not save the approved version');
   const staging=await page.evaluate(()=>window.ACS.stagingState());
   // A store's racks and their loads are drawn in detail where the file put them; the file's own
   // boxes come back with the furniture off, and nothing else approved ever steps aside.
   const aside=await page.evaluate(async()=>{const W=await import('/app/ui/workspace-ui-wiring.js'),seen=()=>{const out=new Set();W.model.traverse(o=>{if(o.isMesh&&o.visible)out.add(o.name);});return out;};
    const furnished=seen();window.ACS.setStaging(false);const own=seen();window.ACS.setStaging(true);return {gone:[...own].filter(n=>!furnished.has(n)),back:JSON.stringify([...seen()])===JSON.stringify([...furnished])};});
   assert.equal(aside.back,true);assert.equal(aside.gone.length,staging.hidden,label+': what steps aside for the furnished view comes back without it');
   if(kind==='warehouse')assert.ok(aside.gone.length>0&&aside.gone.every(n=>/^FURN\|F\d+\|[^|]+\|(?:rack|goods|post|beam)\d/.test(n)),label+': only the racks, drawn in detail: '+aside.gone.filter(n=>!/(?:rack|goods|post|beam)\d/.test(n)).slice(0,5));
   else{
    // the design's own sofa and low table; its column has no detailed shape and stays the file's
    assert.deepEqual(aside.gone.sort(),levels.filter(f=>fixture.building.floors[fixture.building.levels.find(l=>'F'+l.index===f).template].rooms.some(r=>r.objects)).flatMap(f=>['OBJ|'+f+'|living|sofa0','OBJ|'+f+'|living|table1000']),label+': only the design\'s own pieces, drawn in detail in their place');
    const pieces=await page.evaluate(async building=>{const W=await import('/app/ui/workspace-ui-wiring.js'),S=await import('/app/render/staging-plan.mjs'),THREE=await import('three');
     const box=new THREE.Box3();W.model.updateMatrixWorld(true);W.model.traverse(o=>{if(o.isMesh&&o.name==='OBJ|F0|living|sofa0')box.union(new THREE.Box3().setFromObject(o));});
     const {room,items}=S.stageBuilding(building).rooms.find(e=>e.room.level===0&&e.room.roomId==='living');
     return {file:[box.min.x-room.x,box.min.z-room.z,box.max.x-room.x,box.max.z-room.z],drawn:items.filter(i=>i.kind==='sofa').map(S.footprint)};},fixture.building);
    assert.equal(pieces.drawn.length,1,label+': one sofa, the design\'s own');
    pieces.drawn[0].forEach((v,i)=>assert.ok(Math.abs(v-pieces.file[i])<.02,label+': at the file\'s place and size '+JSON.stringify(pieces)));
   }
   assert.equal(staging.lights,0,label+': no approved light marker steps aside');
   const view=await page.evaluate(()=>window.ACS.guestViewState().mode);
   assert.equal(view,kind==='warehouse'?'cutaway':'exterior',label+': the studio\'s first view');
   if(view==='exterior')assert.deepEqual(seen.hiddenApproved.filter(n=>!aside.gone.includes(n)),[],label+': every approved mesh is drawn from outside, or its detailed piece in its place');
   await page.waitForTimeout(400);
   const shot=path.join(output,`studio-approved-${kind}-${sizeName}.png`);await page.screenshot({path:shot});shots.push(shot);

   // A presentation rebuild (the textures, the detail level, the headset) builds no new geometry.
   const rebuild=await page.evaluate(async()=>{
    const W=await import('/app/ui/workspace-ui-wiring.js'),V=await import('/app/core/viewer.js');
    const before=[];W.model.traverse(o=>{if(o.isMesh)before.push([o,o.material]);});
    window.ACS.setModel(null);
    const after=[];W.model.traverse(o=>{if(o.isMesh)after.push(o);});
    return {same:after.length===before.length&&after.every((o,i)=>o===before[i][0]),fresh:before.every(([o,m])=>o.material!==m||!m.userData.matName),
     witness:V.acsBuildDefects()===window.__studioApprovedWitness,state:window.ACS.approvedModelState()};
   });
   assert.equal(rebuild.witness,true,label+': a presentation rebuild does not compile');
   assert.equal(rebuild.same,true,label+': and keeps the approved meshes');
   assert.equal(rebuild.state.shown,true);
   assert.equal((await inspect(page)).problemCount,0,label+': still the file\'s meshes in the studio\'s materials');

   // A storey shown alone shows the last steps of the stair that comes up to it (28 December 2026), and no other
   // part of another storey; the whole building again shows every step.
   const steps=await page.evaluate(async view=>{
    const {model}=await import('/app/ui/workspace-ui-wiring.js'),{stairPart}=await import('/app/core/stair-parts.mjs');
    const read=()=>{const out={stairs:{},others:0,floor:window.ACS.guestViewState().floorKey};
     model.traverse(o=>{if(!o.isMesh||!o.visible||o.userData.acs_approved?.site)return;const level=o.name.split('|')[1];
      if(stairPart(o.name))out.stairs[level]=(out.stairs[level]||0)+1;else if(out.floor&&level!==out.floor)out.others++;});return out;};
    const out={whole:read()};
    for(const floor of ['F0','F1']){window.ACS.guestView('cutaway',floor);out[floor]=read();}
    window.ACS.guestView('exterior');out.after=read();window.ACS.guestView(view);return out;
   },view);
   if(steps.whole.stairs.F0&&steps.F1.floor==='F1'){
    assert.equal(steps.F0.stairs.F0,steps.whole.stairs.F0,label+': the whole stair in the storey it starts from');
    assert.ok(steps.F1.stairs.F0>=4&&steps.F1.stairs.F0<steps.whole.stairs.F0,label+': its last steps in the storey it comes up to: '+JSON.stringify(steps));
    assert.equal(steps.F0.others+steps.F1.others,0,label+': and nothing else of another storey');
    assert.deepEqual(steps.after.stairs,steps.whole.stairs,label+': every step again with the whole building');stairsSeen++;
   }
   // The tour's room names and the room card, from the version's own model.
   if(view!=='cutaway'){await L.press(page,size,'#guestViewToggle');await page.waitForFunction(()=>window.ACS.guestViewState().mode==='cutaway');}
   await page.locator('#guestTour').waitFor({state:'visible'});
   const chip=await page.evaluate(()=>{const b=document.querySelector('#guestTourRooms [data-room]');return b?{room:b.dataset.room,name:b.textContent}:null;});
   assert.ok(chip,label+': the tour names a room');
   const shot2=path.join(output,`studio-approved-${kind}-${sizeName}-cutaway.png`);await page.screenshot({path:shot2});shots.push(shot2);
   const point=await approvedRoomPoint(page);assert.ok(point,label+': a room is under the pointer');
   await L.tapAt(page,size,point.x,point.y);
   const card=page.locator('#guestRoomCard');await card.waitFor({state:'visible'});
   const facts=await page.evaluate(({room,level})=>{
    const model=window.ACS.exportModel(),lv=model.levels.find(l=>l.index===level),r=model.floors[lv.template].rooms.find(x=>x.id===room);
    return {expected:r.name,name:document.getElementById('guestRoomName').textContent.trim(),colours:document.getElementById('guestRoomColours').childElementCount,
     area:document.getElementById('guestRoomArea').textContent.trim()};
   },point);
   assert.equal(facts.name,facts.expected,label+': the card names the tapped room of the version');
   assert.match(facts.area,/^[\d.,]+ م²$/,label+': its area in m²');
   assert.equal(facts.colours,0,label+': no colour is changed on an approved version');
   await page.keyboard.press('Escape');await card.waitFor({state:'hidden'});
   await L.press(page,size,`#guestTourRooms [data-room="${chip.room}"]`);
   await page.waitForFunction(room=>{const v=window.ACS.guestViewState();return v.mode==='interior'&&new RegExp('^F-?\\d+\\|'+room+'(\\||$)').test(v.focusSource||'');},chip.room);
   // by night and back: the rooms lit, nothing approved changed
   await page.evaluate(()=>{window.ACS.setGuestNight(true);window.ACS.setGuestNight(false);});
   const end=await inspect(page);
   assert.equal(end.problemCount,0,label+': after the tour, the night and the card the meshes are still the file\'s');
   assert.equal(end.witness,true,label+': and nothing was compiled');

   // Negative witness: the same building through setModel is compiled, and the approved view ends.
   const compiled=await page.evaluate(async building=>{
    const V=await import('/app/core/viewer.js'),W=await import('/app/ui/workspace-ui-wiring.js');window.ACS.setModel(building);
    const joinery=W.model.parent.children.filter(o=>/^PQ_GUEST_(JOINERY|DOCK_FINISH)$/.test(o.name)).reduce((n,g)=>n+g.children.length,0);
    return {compiled:V.acsBuildDefects()!==window.__studioApprovedWitness,state:window.ACS.approvedModelState(),joinery};
   },fixture.building);
   assert.equal(compiled.compiled,true,label+': setModel compiles (the witness sees a compile)');
   assert.equal(compiled.state,null,label+': and the approved view ends');
   // A building opened while a file is still being read stays; a change he makes to the one on the
   // screen does not stop the version he asked for.
   const race=await page.evaluate(async({building,revision})=>{
    const A=window.ACS,read=()=>A.setApprovedModel({glb:window.__studioApprovedCopy.slice(0),building,revisionId:revision});
    let file=read();const other=structuredClone(building);A.setModel(other);const late=await file;
    const kept=A.exportModel()===other&&A.approvedModelState()===null;
    file=read();A.setModel(structuredClone(other),{edit:true});const asked=await file;
    return {late:[late.shown,late.reason],kept,asked:asked.shown,state:A.approvedModelState()?.revision_id};
   },{building:fixture.building,revision:fixture.revision});
   assert.deepEqual(race,{late:[false,'SUPERSEDED'],kept:true,asked:true,state:fixture.revision},label+': the building opened last is the one shown');
   // the file's doors take the same joinery as the doors compile() draws for the same building
   // (the warehouse fixture's docks open on an inner wall, off the plot's edge: none either way)
   assert.equal(seen.joinery,compiled.joinery,label+': as much joinery as the compiled building');

   assert.deepEqual(errors,[],label+': no page error');
   assert.deepEqual(consoleErrors,[],label+': no console error');
   assert.deepEqual(backend,[],label+': no backend request');
   passed++;console.log('STUDIO APPROVED MODEL '+label+': ok ('+seen.count+' meshes, '+seen.joinery+' joinery pieces)');
   await context.close();
  }
 }finally{await browser.close();}
 assert.equal(passed,RUNS.length);
 for(const shot of shots)console.log('screenshot: '+shot);
 assert.ok(stairsSeen>0,'a stair between two storeys was looked at');
 console.log('PASS test_studio_approved_model_browser (393x852 + 1440x900)');
}
run().catch(error=>{console.error(error);process.exit(1);});
