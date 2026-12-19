'use strict';
// The street beside the plot (render/street-band.mjs; owner 2026-12-08: «إذا أرض العميل على شارع
// أو شارعين أو أكثر، كيف نضيف الشارع مثل الفيديو؟»), in a real browser served like production
// (real CSP, every backend request aborted), on a phone and on a desktop:
//  - the sample has one named street. The building without one draws none. Rules that assume their street
//    draw none either, whatever the site lists;
//  - a plot on two stated streets (south 20 m, east 12 m) gets a band on exactly those two sides,
//    each as wide as its street, outside the plot, with a junction at their shared corner and
//    nothing on the sides with no stated street;
//  - the band stands in the scene, never in the model: the GLB export is the same file it was
//    without it; one instanced draw a surface, a few thousand triangles, all presentation;
//  - «مستوى الشارع» looks from the entrance street, at eye height on its side;
//  - the visitor's own words naming the entrance side draw that one street;
//  - the software view draws the same streets; the approved model's viewer draws them from its
//    plot rules and says so in «حدود العرض», and draws none when they are assumed;
//  - no page or console error.
// ACS_STREET_SHOTS=<folder> keeps a picture of each size there, one a view (exterior, street, aerial).
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const PW=require('../../tools/pw_chromium.js');
const G=require('./lib_guest_browser.cjs');
const ORIGIN='https://acs-street-band.test';
const SHOTS=process.env.ACS_STREET_SHOTS?path.resolve(process.env.ACS_STREET_SHOTS):null;

const TWO_STREETS={streets:['S','E'],street_source:'user',street_width_m:20,street_width_source:'user',
 street_widths_m:{S:20,E:12},street_width_sources:{S:'user',E:'user'}};
const ASSUMED={streets:['N'],street_source:'assumed',street_width_m:15,street_width_source:'assumed',
 street_widths_m:{N:15},street_width_sources:{N:'assumed'}};

// The example's own building with `change` applied to a copy, shown as a new model.
async function show(page,change){
 await page.evaluate(async change=>{
  const W=await import('/app/ui/workspace-ui-wiring.js');
  const model=JSON.parse(JSON.stringify(window.__streetBase||(window.__streetBase=JSON.parse(JSON.stringify(W.lastBuilding)))));
  model.meta=model.meta||{};
  if(change.rules!==undefined)model.meta.acs_plot_rules=change.rules;
  if(change.streets)model.site.streets=change.streets;
  if(change.entrance){
   model.meta.acs_apartment.street_edge=change.entrance;
   model.meta.acs_apartment.understanding={...model.meta.acs_apartment.understanding,entrance:{value:change.entrance,source:'text'}};
  }
  window.ACS.setModel(model);
 },change);
}
// What the scene holds: the band's instances as world boxes, and whether any of it is in the model.
const scene=page=>page.evaluate(async()=>{
 const W=await import('/app/ui/workspace-ui-wiring.js');
 const {Box3,Matrix4,Vector3}=await import('three');
 let root=W.model;while(root.parent)root=root.parent;
 const group=root.getObjectByName('PQ_STREET_BAND'),site=W.lastBuilding.site;
 const out={state:window.ACS.streetState(),inScene:!!group,plot:[0,0,Number(site.w),Number(site.d)],groundY:W.ground.position.y,
  boxes:[],meshes:0,instanced:true,marked:true,triangles:0,inModel:0};
 if(group){
  group.updateMatrixWorld(true);
  if(!(group.userData.presentation_context&&group.userData.visual_only))out.marked=false;
  const m=new Matrix4(),unit=new Box3(new Vector3(-.5,-.5,-.5),new Vector3(.5,.5,.5));
  for(const mesh of group.children){
   out.meshes++;if(!mesh.isInstancedMesh)out.instanced=false;
   if(!(mesh.userData.presentation_context&&mesh.userData.visual_only&&mesh.name.startsWith('PQ_STREET_')))out.marked=false;
   out.triangles+=mesh.count*(mesh.geometry.index.count/3);
   for(let i=0;i<mesh.count;i++){
    mesh.getMatrixAt(i,m);const b=unit.clone().applyMatrix4(m).applyMatrix4(mesh.matrixWorld);
    out.boxes.push({part:mesh.userData.streetPart,b:[b.min.x,b.min.y,b.min.z,b.max.x,b.max.y,b.max.z]});
   }
  }
 }
 W.model.traverse(o=>{if(String(o.name).startsWith('PQ_STREET')||o.userData?.streetPart||o.userData?.acs_street_band)out.inModel++;});
 return out;
});
// The GLB the visitor downloads: its node names.
async function exported(page){
 const [download]=await Promise.all([page.waitForEvent('download'),page.evaluate(()=>document.getElementById('bGlb').click())]);
 const bytes=fs.readFileSync(await download.path());
 assert.equal(bytes.readUInt32LE(0),0x46546c67,'a GLB file');
 const json=JSON.parse(bytes.subarray(20,20+bytes.readUInt32LE(12)).toString('utf8'));
 return {nodes:(json.nodes||[]).map(n=>String(n.name||'')),meshes:(json.meshes||[]).length,bytes:bytes.length};
}
const eps=1e-3;
const onPlot=([x0,,z0,x1,,z1],[px0,pz0,px1,pz1])=>x0<px1-eps&&x1>px0+eps&&z0<pz1-eps&&z1>pz0+eps;
const northOf=([x0,,,x1,,z1],[px0,pz0,px1])=>z1<=pz0+eps&&x1>px0+eps&&x0<px1-eps;
const westOf=([,,z0,x1,,z1],[px0,pz0,,pz1])=>x1<=px0+eps&&z1>pz0+eps&&z0<pz1-eps;
const southOf=([,,z0],[,,,pz1])=>z0>=pz1-eps;
const eastOf=([x0],[,,px1])=>x0>=px1-eps;

(async()=>{
 const browser=await PW.launch();
 try{
  for(const size of G.SIZES){
   const {context}=await G.guestContext(browser,size,ORIGIN,size.name==='desktop'?{deviceScaleFactor:1}:{});
   context.setDefaultTimeout(90000);
   const {page,errors}=await G.openGuest(context,ORIGIN,'?guest=1');
   await G.showResidential(page);
   page.on('console',m=>{if(m.type()==='error'&&!/Failed to load resource|net::ERR_FAILED/.test(m.text()))errors.push(m.text());});

   // 1. A hypothetical plot is explicit in the named example only.
   const named=await scene(page);
   assert.deepEqual(named.state.sides,['N']);
   assert.deepEqual(named.plot,[0,0,30,35]);
   const spans=await page.evaluate(()=>window.ACS.exportModel().site.features.filter(f=>f.kind==='gate').map(f=>f.span));
   const poles=named.boxes.filter(({part,b})=>part==='lamp'&&b[4]-b[1]>1);
   assert.ok(spans.length===3&&poles.length===2);
   assert.ok(poles.every(({b})=>spans.every(([a,c])=>b[3]<=a-.7||b[0]>=c+.7)),size.name+': clear access at all gates');
   // Keep the original check on an assumed entrance, without a stated street.
   await show(page,{streets:[]});
   const example=await scene(page);
   assert.equal(example.inScene,false,`${size.name}: the example's assumed entrance draws no street`);
   assert.deepEqual(example.state.sides,[]);
   const before=await exported(page);

   // 2. Plot rules that assume their street draw none, whatever the site lists.
   await show(page,{rules:ASSUMED,streets:['N']});
   assert.equal((await scene(page)).inScene,false,`${size.name}: an assumed street is never drawn`);

   // 3. Two stated streets: south 20 m (the entrance) and east 12 m.
   await show(page,{rules:TWO_STREETS});
   const two=await scene(page),plot=two.plot;
   assert.ok(two.inScene&&two.state.shown,`${size.name}: the street is drawn: ${JSON.stringify(two.state)}`);
   assert.deepEqual(two.state.sides,['S','E'],`${size.name}: on exactly the two stated sides`);
   assert.deepEqual(two.state.widths,{S:20,E:12},`${size.name}: each as wide as its street`);
   assert.deepEqual(two.state.junctions,['SE'],`${size.name}: a junction at their shared corner`);
   assert.deepEqual(two.state.bands.map(b=>[b.side,b.total]),[['S',20],['E',12]]);
   assert.ok(two.boxes.length>10&&!two.boxes.some(({b})=>onPlot(b,plot)),`${size.name}: nothing is drawn on the plot`);
   assert.ok(!two.boxes.some(({b})=>northOf(b,plot)||westOf(b,plot)),`${size.name}: nothing on the north or west, where no street is stated`);
   assert.ok(two.boxes.every(({b})=>southOf(b,plot)||eastOf(b,plot)),`${size.name}: every piece is on the south or the east`);
   const corner=two.boxes.filter(({b})=>southOf(b,plot)&&eastOf(b,plot));
   assert.ok(corner.some(c=>c.part==='asphalt')&&corner.some(c=>c.part==='paving'),`${size.name}: the junction is asphalt with the sidewalk turning the corner`);
   for(const side of ['S','E']){
    const across=two.boxes.filter(({b})=>side==='S'?southOf(b,plot)&&!eastOf(b,plot):eastOf(b,plot)&&!southOf(b,plot));
    const reach=Math.max(...across.map(({b})=>side==='S'?b[5]-plot[3]:b[3]-plot[2]));
    assert.ok(Math.abs(reach-two.state.widths[side])<.01,`${size.name}: the ${side} street reaches ${reach} m out, its width`);
    for(const part of ['asphalt','paving','kerb','paint','lamp'])assert.ok(across.some(c=>c.part===part),`${size.name}: the ${side} street has its ${part}`);
   }
   const top=Math.max(...two.boxes.filter(c=>['paving','kerb','asphalt'].includes(c.part)).map(({b})=>b[4]));
   assert.ok(Math.abs(top-(two.groundY+.16))<.01,`${size.name}: sidewalks a kerb's height above the ground: ${top}`);
   assert.ok(two.marked&&two.instanced&&two.meshes<=6&&two.triangles<5000,`${size.name}: ${two.meshes} instanced draws, ${two.triangles} triangles, all presentation`);
   assert.equal(two.inModel,0,`${size.name}: nothing of it is in the model`);
   const after=await exported(page);
   assert.ok(!after.nodes.some(n=>/STREET|^PQ_/.test(n)),`${size.name}: the export holds no street`);
   assert.deepEqual([after.nodes.length,after.meshes],[before.nodes.length,before.meshes],`${size.name}: the export is the model alone, as without the street`);

   // 4. «مستوى الشارع»: from the entrance street, at eye height.
   await page.evaluate(()=>window.ACS.guestView('street'));
   const eye=await page.evaluate(async()=>{const W=await import('/app/ui/workspace-ui-wiring.js');return {at:W.camera.position.toArray(),target:W.orbit.target.toArray()};});
   assert.ok(eye.at[2]>plot[3]+4&&eye.at[1]<two.groundY+2.2&&eye.at[1]>two.groundY+1.4,`${size.name}: the street view stands on the south street side at eye height: ${eye.at}`);
   assert.ok(eye.at[2]>=plot[3]+20-1-.01,`${size.name}: at the far sidewalk or beyond, never in the carriageway: ${eye.at}`);
   if(SHOTS){
    await page.waitForFunction(()=>{const s=window.ACS.stagingState?.();return s&&s.ready&&!s.pending;},null,{timeout:60000});
    fs.mkdirSync(SHOTS,{recursive:true});
    for(const view of ['exterior','street','aerial']){
     await page.evaluate(view=>window.ACS.guestView(view),view);
     await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>setTimeout(r,300)))));
     await page.screenshot({path:path.join(SHOTS,`streets-${size.name}-${view}.png`)});
    }
   }

   // 5. The software view draws the same streets.
   const software=await page.evaluate(async()=>{
    const W=await import('/app/ui/workspace-ui-wiring.js'),{drawGuestSoftwareView}=await import('/app/render/guest-software-view.mjs');
    const canvas=document.createElement('canvas');
    return [drawGuestSoftwareView(canvas,W.lastBuilding,{view:'aerial'}).streets,drawGuestSoftwareView(canvas,W.lastBuilding,{view:'street'}).streets,
     drawGuestSoftwareView(canvas,W.lastBuilding,{view:'cutaway',levelIndex:0}).streets];
   });
   assert.deepEqual(software,[['S','E'],['S','E'],[]],`${size.name}: the software view draws them (none in the cut view)`);

   // 6. The visitor's own words named the entrance side: that one street.
   await show(page,{rules:null,entrance:'E',streets:[]});
   const typed=await scene(page);
   assert.deepEqual([typed.state.sides,typed.state.junctions],[['E'],[]],`${size.name}: the entrance his words named is the street`);
   assert.ok(!typed.boxes.some(({b})=>onPlot(b,plot))&&typed.boxes.every(({b})=>eastOf(b,plot)),`${size.name}: only east of the plot`);

   // 7. The approved model's viewer (desktop): its plot rules decide, and its note says so.
   if(size.name==='desktop'){
    const approved=await page.evaluate(async({two,assumed})=>{
     const THREE=await import('three');
     const {GLTFExporter}=await import('three/addons/exporters/GLTFExporter.js');
     const {showApprovedGLTF}=await import('/app/ui/approved-viewer.mjs');
     const root=new THREE.Scene(),mat=new THREE.MeshStandardMaterial({color:0xd8d2c6});
     const add=(name,x0,y0,z0,x1,y1,z1)=>{const m=new THREE.Mesh(new THREE.BoxGeometry(x1-x0,y1-y0,z1-z0),mat);m.name=name;m.position.set((x0+x1)/2,(y0+y1)/2,(z0+z1)/2);root.add(m);};
     add('SITE|GROUND|plot',0,-.3,0,20,0,25);add('FLOOR|F0|living|slab',3,0,3,17,.2,20);
     add('WALL|F0|living|n',3,0,3,17,3,3.2);add('WALL|F0|living|s',3,0,19.8,17,3,20);add('WALL|F0|living|w',3,0,3,3.2,3,20);add('WALL|F0|living|e',16.8,0,3,17,3,20);
     add('DOOR|F0|living|0',9,0,19.7,10.2,2.2,20.1);
     const doc=await new Promise((ok,no)=>new GLTFExporter().parse(root,ok,no,{binary:false}));
     doc.extras={acs_plan_baseline:{revision_id:'R-street',model_hash:'street-model'}};
     const bytes=new TextEncoder().encode(JSON.stringify(doc));
     const shell=document.createElement('main');shell.id='designWorkspace';
     Object.assign(shell.style,{position:'fixed',inset:'0',zIndex:'2147483000',background:'#fff',overflow:'auto'});
     const host=document.createElement('div');host.id='cwViewer';shell.append(host);document.body.append(shell);
     const options=rules=>({isCurrent:()=>true,plotRules:rules,projections:[{revision_id:'R-street',model_hash:'street-model',site:{streets:['S','E']}}]});
     let dispose=await showApprovedGLTF(host,bytes,'R-street',options(two));
     const stated={streets:{...host.acsViewer.presentation.streets},note:host.querySelector('[data-acs-street-note]')?.textContent||''};
     host.querySelector('[data-view="street"]').click();
     await new Promise(r=>setTimeout(r,1500));
     stated.view=host.acsViewer.inspect().view;
     dispose();
     dispose=await showApprovedGLTF(host,bytes,'R-street',options(assumed));
     const none={streets:{...host.acsViewer.presentation.streets},note:!!host.querySelector('[data-acs-street-note]')};
     dispose();shell.remove();
     return {stated,none};
    },{two:TWO_STREETS,assumed:ASSUMED});
    assert.deepEqual([approved.stated.streets.sides,approved.stated.streets.widths,approved.stated.streets.junctions],[['S','E'],{S:20,E:12},['SE']],
     `approved: the stated streets are drawn: ${JSON.stringify(approved.stated)}`);
    assert.ok(approved.stated.streets.triangles>0&&approved.stated.streets.triangles<5000);
    assert.match(approved.stated.note,/^الشوارع بجانب الأرض من جهة الجنوب \(عرضه ٢٠ م\) ومن جهة الشرق \(عرضه ١٢ م\) للعرض فقط/);
    assert.equal(approved.stated.view,'street');
    assert.deepEqual([approved.none.streets.sides,approved.none.note],[[],false],'approved: an assumed street is not drawn nor noted');
   }

   assert.deepEqual(errors,[],`${size.name}: no page or console errors: ${errors.join(' | ')}`);
   console.log(`PASS ${size.name}: streets ${two.state.sides.join('+')} (${two.state.widths.S} m, ${two.state.widths.E} m), junction ${two.state.junctions}, ${two.boxes.length} pieces in ${two.meshes} draws, ${two.triangles} triangles; none on assumed sides; export unchanged (${after.nodes.length} nodes); street eye z=${eye.at[2].toFixed(1)}`);
   await context.close();
  }
 }finally{await browser.close();}
 console.log('PASS test_street_band: stated streets only, outside the plot, a junction, nothing exported, the software and approved views, no errors');
})().catch(e=>{console.error('FAIL',String(e&&e.stack||e).split('\n').slice(0,8).join('\n'));process.exit(1);});
