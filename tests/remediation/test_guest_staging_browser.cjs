'use strict';
// The furnished show in the visitor's 3D view, in a real browser, served like production (real
// CSP, every backend request aborted), on a phone and on a desktop:
//  - the furniture is built after the model is on screen, never before its first frame;
//  - it is added to the scene, not to the model: the model's own meshes are not touched;
//  - the pieces the design itself holds are drawn once (their plain boxes step aside);
//  - «إخفاء الأثاث» takes all of it away and brings the model's own pieces back, and the note
//    says the furniture is not part of the design;
//  - a ceiling is drawn only under a whole building: an opened storey shows its rooms;
//  - the real pieces (Poly Haven, CC0) come after the drawn set, under the page's own CSP, and
//    take the place of some drawn shapes: the same items, nothing else changed.
const assert=require('node:assert/strict');
const PW=require('../../tools/pw_chromium.js');
const G=require('./lib_guest_browser.cjs');
const ORIGIN='https://acs-guest-staging.test';

const state=page=>page.evaluate(()=>window.ACS.stagingState());
async function view(page){
 return page.evaluate(async()=>{
  const W=await import('/app/ui/workspace-ui-wiring.js');
  let scene=Object.values(W.registry).flatMap(r=>r.meshes)[0];while(scene.parent)scene=scene.parent;
  const group=scene.getObjectByName('PQ_GUEST_STAGING'),out={inScene:!!group,levels:0,shownLevels:0,ceilings:0,shownCeilings:0,model:0,objShown:0,objAll:0,lightShown:0,lightAll:0,marked:true};
  if(group)for(const level of group.children){
   out.levels++;if(level.visible)out.shownLevels++;
   for(const mesh of level.children){
    if(!(mesh.userData.presentationOnly&&mesh.userData.presentation_context&&mesh.name.startsWith('PQ_')))out.marked=false;
    if(mesh.userData.ceiling&&mesh.userData.surface!=='pool'){out.ceilings++;   // pools of lamp light are a night matter
     if(level.visible&&mesh.visible)out.shownCeilings++;}
   }
  }
  for(const layer in W.registry)for(const mesh of W.registry[layer].meshes){
   out.model++;if(mesh.userData.staging||String(mesh.name).startsWith('PQ_'))out.marked=false;
   if(layer==='OBJ'){out.objAll++;if(mesh.visible)out.objShown++;}
   if(layer==='LIGHT'){out.lightAll++;if(mesh.visible)out.lightShown++;}
  }
  const button=document.getElementById('guestStaging'),note=document.getElementById('guestStagingNote');
  return {...out,button:{hidden:button.hidden,text:button.textContent.trim(),pressed:button.getAttribute('aria-pressed')},note:{hidden:note.hidden,text:note.textContent.trim()}};
 });
}
const ready=page=>page.waitForFunction(()=>{const s=window.ACS.stagingState?.();return s&&s.ready&&!s.pending;},null,{timeout:60000});
const pieces=page=>page.waitForFunction(()=>window.ACS.stagingState?.().pieces>0,null,{timeout:60000});
async function pieceMeshes(page){
 return page.evaluate(async()=>{
  const W=await import('/app/ui/workspace-ui-wiring.js');
  let scene=Object.values(W.registry).flatMap(r=>r.meshes)[0];while(scene.parent)scene=scene.parent;
  const out=[];scene.getObjectByName('PQ_GUEST_STAGING')?.traverse(o=>{if(o.isInstancedMesh)out.push({piece:o.userData.piece,count:o.count,textured:!!o.material.map,marked:!!o.userData.presentationOnly});});
  return out;
 });
}

(async()=>{
 const browser=await PW.launch();
 try{
  for(const size of G.SIZES){
   const {context}=await G.guestContext(browser,size,ORIGIN);
   context.setDefaultTimeout(90000);
   const {page,errors}=await G.openGuest(context,ORIGIN,'?guest=1');
   await G.leaveLanding(page);
   await G.showResidential(page);   // the residential building: three storeys, its own furniture
   await ready(page);
   const before=await state(page);
   await pieces(page);
   await page.evaluate(()=>window.ACS.guestView('interior'));   // inside the whole building, its roof on
   const first=await state(page),drawn=await view(page),real=await pieceMeshes(page);
   assert.equal(first.items,before.items,`${size.name}: the real pieces stand in for drawn shapes: the same ${before.items} items`);
   assert.ok(first.pieces>=4&&real.length>=4&&real.every(m=>m.marked&&m.count>0)&&real.some(m=>m.textured),`${size.name}: real pieces are drawn, textured and marked: ${JSON.stringify(real)}`);
   assert.ok(first.on&&first.items>100&&first.triangles>10000,`${size.name}: the example building is furnished: ${JSON.stringify(first)}`);
   // One mesh to a surface on each storey (its ceiling's apart), and the frame they cost. The woven,
   // brass and framed surfaces took the example from 78 meshes to 119, and a furnished frame from
   // 228 draw calls to 262 (measured on a phone's size, 23 Dec 2026).
   const cost=await page.evaluate(async()=>{
    const W=await import('/app/ui/workspace-ui-wiring.js'),{renderer}=await import('/app/render/scene.js');
    let scene=Object.values(W.registry).flatMap(r=>r.meshes)[0];while(scene.parent)scene=scene.parent;
    const names=[];scene.getObjectByName('PQ_GUEST_STAGING').traverse(o=>{if(o.isMesh&&!o.isInstancedMesh)names.push(o.name);});
    const shadows=renderer.shadowMap.autoUpdate;renderer.shadowMap.autoUpdate=false;
    renderer.render(scene,W.camera);const calls=renderer.info.render.calls;renderer.shadowMap.autoUpdate=shadows;
    return {calls,twice:names.filter((n,i)=>names.indexOf(n)!==i)};
   });
   assert.deepEqual(cost.twice,[],`${size.name}: no surface is drawn in two meshes on a storey`);
   assert.ok(first.meshes<=40*drawn.levels,`${size.name}: furniture is batched into few meshes: ${first.meshes} on ${drawn.levels} storeys`);
   assert.ok(cost.calls>0&&cost.calls<=300,`${size.name}: a furnished frame stays light: ${cost.calls} draw calls`);
   assert.equal(first.scheme,'warm');
   assert.ok(drawn.inScene&&drawn.marked&&drawn.levels>=3&&drawn.shownLevels===drawn.levels,`${size.name}: staging stands in the scene, marked as presentation: ${JSON.stringify(drawn)}`);
   assert.ok(first.hidden>0&&drawn.objShown<drawn.objAll,`${size.name}: the design's own furniture is drawn once (${first.hidden} named, ${drawn.objShown} of ${drawn.objAll} boxes shown)`);
   assert.ok(drawn.ceilings>0&&drawn.shownCeilings===drawn.ceilings,`${size.name}: ceilings are drawn under the whole building: ${drawn.shownCeilings} of ${drawn.ceilings}`);
   assert.ok(first.lights>0&&drawn.lightAll>=first.lights&&drawn.lightShown===drawn.lightAll-first.lights,
    `${size.name}: the design's light points are drawn as fittings, their plain markers aside (${first.lights} points, ${drawn.lightShown} of ${drawn.lightAll} markers shown)`);
   assert.deepEqual(drawn.button,{hidden:false,text:'إخفاء الأثاث',pressed:'true'});
   assert.equal(drawn.note.hidden,false);assert.match(drawn.note.text,/للتوضيح فقط: ليست من التصميم ولا تدخل في ملفاته/);

   // hide: everything goes, the model's own pieces come back
   await page.evaluate(()=>document.getElementById('guestStaging').click());
   const off=await state(page),hidden=await view(page);
   assert.equal(off.on,false);assert.equal(hidden.shownLevels,0,`${size.name}: no furniture is drawn once hidden`);
   assert.ok(hidden.objShown>drawn.objShown&&hidden.objShown===hidden.objAll,`${size.name}: the design's own pieces are back (${drawn.objShown} -> ${hidden.objShown} of ${hidden.objAll} part boxes, ${first.hidden} pieces)`);
   assert.equal(hidden.lightShown,hidden.lightAll,`${size.name}: the design's light markers are back: ${hidden.lightShown} of ${hidden.lightAll}`);
   assert.deepEqual(hidden.button,{hidden:false,text:'إظهار الأثاث',pressed:'false'});assert.equal(hidden.note.hidden,true);
   assert.equal(hidden.model,drawn.model,`${size.name}: the model's own meshes are the same set`);
   await page.evaluate(()=>document.getElementById('guestStaging').click());
   assert.equal((await state(page)).on,true);assert.equal((await view(page)).shownLevels,drawn.levels);

   // an opened storey: the ceiling goes with the storey above
   await page.evaluate(()=>window.ACS.guestView('cutaway','F0'));
   const cut=await view(page);
   assert.equal(cut.shownCeilings,0,`${size.name}: an opened storey shows its rooms, not a ceiling`);
   assert.ok(cut.lightShown>0,`${size.name}: with no ceiling drawn, the opened storey shows the design's own light markers: ${cut.lightShown}`);
   assert.ok(cut.shownLevels>=1&&cut.shownLevels<cut.levels,`${size.name}: only the opened storey's furniture is drawn: ${cut.shownLevels} of ${cut.levels}`);

   // a new model: the old furniture leaves at once and the new set waits for the first frames
   const pending=await page.evaluate(async()=>{
    const W=await import('/app/ui/workspace-ui-wiring.js'),model=JSON.parse(JSON.stringify(W.lastBuilding));
    window.ACS.setModel(model);
    let scene=Object.values(W.registry).flatMap(r=>r.meshes)[0];while(scene.parent)scene=scene.parent;
    return {state:window.ACS.stagingState(),inScene:!!scene.getObjectByName('PQ_GUEST_STAGING')};
   });
   assert.ok(pending.state.pending&&!pending.state.ready&&!pending.inScene,`${size.name}: furniture is built after the model's first frames: ${JSON.stringify(pending)}`);
   await ready(page);await pieces(page);
   const again=await state(page);
   assert.equal(again.items,first.items,`${size.name}: the same model is furnished the same way`);
   assert.equal(again.pieces,first.pieces,`${size.name}: with the same real pieces`);
   assert.deepEqual(errors,[],`${size.name}: no page errors: ${errors.join(' | ')}`);
   console.log(`PASS ${size.name}: boxes ${drawn.objShown}->${hidden.objShown}/${hidden.objAll}; ${first.items} items (${first.pieces} real pieces), ${first.triangles} triangles in ${first.meshes} meshes; hide, show, cutaway and reload hold`);
   await context.close();
  }
 }finally{await browser.close();}
})().catch(e=>{console.error('FAIL',String(e&&e.stack||e).split('\n').slice(0,6).join('\n'));process.exit(1);});
