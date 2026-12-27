import {nearFollows} from '../../public/app/render/frame-bounds.mjs';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

// Exercise the actual wall builder using a recording sink for geometry.
const src=fs.readFileSync('public/app/core/viewer.js','utf8');
const build=src.slice(src.indexOf('function roomOpenings('),src.indexOf('/* ===',src.indexOf('function buildRoom(')));
const sides=[];
const context={acsRoomRect:r=>r.rect,acsList:(r,k)=>r[k]||[],normHex:s=>s,ROLE_COLOR:{},acsCapList:a=>a,SCENE_LIMITS:{},
  edgeGeom:()=>['x',0,0,5],wallOpenings:(...args)=>sides.push(args[11]),dockOpenings:()=>({N:[],S:[],E:[],W:[]})};
// Generated rooms declare ceiling lights, so buildRoom reaches the shipped point table.
const pointKinds=src.slice(src.indexOf('const POINT_KINDS = '),src.indexOf('};',src.indexOf('const POINT_KINDS = '))+2);
context.POINT_KINDS=vm.runInNewContext(pointKinds+'\nPOINT_KINDS');
const room=vm.runInNewContext(build+'\nbuildRoom',context);
for(const [walls,expected] of [[[],[]],[['N','W'],['wN','wW']],['full',['wN','wS','wE','wW']]]){
  sides.length=0;room({}, {id:'roof',rect:[0,0,5,5],walls},'F3',9,{wall_h:.8,wall_t:.2});
  assert.deepEqual(sides,expected,'roof parapets must follow the authored exposed edges');
}
console.log('PASS roof walls follow canonical edge subsets');
const beside=vm.runInNewContext(['roomOpenings','neighbourOpenings'].map(name=>{const at=src.indexOf('function '+name+'(');
  assert.ok(at>=0,name);return src.slice(at,src.indexOf('\n}',at)+2);}).join('\n')+'\nneighbourOpenings',{
  acsRoomRect:r=>r.rect,acsList:()=>[],edgeGeom:(e,[x,z,w,d])=>({N:['x',z,x,x+w],S:['x',z+d,x,x+w],W:['z',x,z,z+d],E:['z',x+w,z,z+d]})[e],
  dockOpenings:r=>({N:r.dockIntervals||[],S:[],W:[],E:[]})
});
const shell={id:'envelope',rect:[10,8,100,60]};
const dock=(x,z,ds)=>({rect:[x,z,20,12],docks:[{}],dockIntervals:ds});
const cuts=beside([shell,dock(10,8.01,[[15,3,0,4]]),dock(10,20,[[19,2,0,3]]),dock(130,8,[[135,3,0,4]])]).get(shell);
assert.deepEqual(JSON.parse(JSON.stringify(cuts)),{N:[[15,3,0,4]]},'only a dock co-planar with and inside the host edge cuts its wall');
import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {fitGuestCamera,keepGuestAboveGrade,visibleInGuestCut,apartmentJoinery,disposeGuestJoinery} from '../../public/app/render/guest-presentation.mjs';
import {createNorthMarker,planNorthDeg} from '../../public/app/render/north-marker.mjs';
const samples=[
  {name:'apartment',bounds:[-.1,-.15,-.1,20.1,11.2,25.1]},
  {name:'warehouse',bounds:[-1.75,-.15,-1.75,121.75,13.2,81.75]},
];
for(const {bounds} of samples){
  const box=new THREE.Box3(new THREE.Vector3(...bounds.slice(0,3)),new THREE.Vector3(...bounds.slice(3)));
  for(const viewport of [{width:393,height:852,right:0,top:87,bottom:76},{width:1440,height:900,right:360,top:70,bottom:0}]){
    for(const preset of ['street','exterior','cutaway','aerial','top']){
      const camera=new THREE.PerspectiveCamera(52,viewport.width/viewport.height,.05,2000);
      const orbit={target:new THREE.Vector3(),update(){camera.lookAt(this.target);camera.updateMatrixWorld();}};
      fitGuestCamera(box,preset,camera,orbit,viewport,-.1);
      assert.ok(camera.position.y>1.5&&orbit.maxPolarAngle<Math.PI/2);
      if(preset==='top'){
        assert.ok(camera.position.clone().sub(orbit.target).normalize().y>.99999);
      }
      const pixels=[];
      for(const x of [box.min.x,box.max.x])for(const y of [box.min.y,box.max.y])for(const z of [box.min.z,box.max.z]){
        const point=new THREE.Vector3(x,y,z).project(camera);
        const px=(point.x+1)*viewport.width/2,py=(1-point.y)*viewport.height/2;
        assert.ok(point.z<1&&px>=0&&px<=viewport.width-viewport.right&&py>=viewport.top&&py<=viewport.height-viewport.bottom);
        pixels.push(px);
      }
      assert.ok((Math.max(...pixels)-Math.min(...pixels))/(viewport.width-viewport.right)>.44);
      camera.position.y=-9;orbit.target.y=-7;
      keepGuestAboveGrade(camera,orbit,-.1);
      assert.ok(camera.position.y>-.1&&orbit.target.y>-.1);
      // a basement room is seen from inside it; a ground room's view still keeps above the ground
      camera.position.y=-1.6;orbit.target.y=-2;
      keepGuestAboveGrade(camera,orbit,-.1,{source:'F-1|laundry',position:new THREE.Vector3()});
      assert.deepEqual([camera.position.y,orbit.target.y],[-1.6,-2]);
      keepGuestAboveGrade(camera,orbit,-.1,{source:'F0|living',position:new THREE.Vector3()});
      assert.ok(camera.position.y>-.1&&orbit.target.y>-.1);
    }
  }
}
// A guest requesting an east-facing entrance should approach it from the east.
const streetBox=new THREE.Box3(new THREE.Vector3(0,0,0),new THREE.Vector3(24,14,28));
for(const [edge,axis,sign] of [['N','z',-1],['E','x',1],['S','z',1],['W','x',-1]]){
  const camera=new THREE.PerspectiveCamera(52,1,.05,1000);
  const orbit={target:new THREE.Vector3(),update(){}};
  fitGuestCamera(streetBox,'street',camera,orbit,{width:900,height:900,right:0,top:0,bottom:0},0,edge);
  assert.ok(camera.position.clone().sub(orbit.target).normalize()[axis]*sign>.95);
}
for(const name of ['WALL|F0|envelope|wNs0','WALL|F0|envelope|wWs2','FLOOR|F0|office|ceil2']){
  assert.equal(visibleInGuestCut(name,true),false);
}
for(const name of ['WALL|F0|envelope|wSs0','WALL|F0|admin|wNs2','FURN|F0|storage|rack0r0L1','DOOR|F0|inbound|dock0_0']){
  assert.equal(visibleInGuestCut(name,true),true);
}
const model=new THREE.Group();
const pane=new THREE.Mesh(new THREE.BoxGeometry(2,1.3,.05),new THREE.MeshStandardMaterial());
pane.name='WINDOW|F1|west_bed|0';pane.position.set(3,5,0);model.add(pane);
const authored={wall_t:.18,site:{w:20,d:25},meta:{acs_apartment:{schema:'acs.local-apartment/1'}}};
model.updateMatrixWorld(true);
const baseline=JSON.stringify(model.toJSON());
const trim=apartmentJoinery(model,authored);
assert.equal(trim.children.length,2);
assert.ok(trim.children.every(mesh=>mesh.isInstancedMesh&&mesh.userData.floor==='F1'&&mesh.userData.sourceLayer==='WINDOW'));
assert.equal(apartmentJoinery(model,{}).children.length,0);
assert.equal(JSON.stringify(model.toJSON()),baseline,'the presentation is never added to or saved in BUILDING');
let disposed=0;trim.children[0].geometry.addEventListener('dispose',()=>disposed++);
disposeGuestJoinery(trim);assert.equal(disposed,1);
console.log('PASS shell dock apertures, 20 fits above grade, all four facade directions, cutaway predicates and disposable joinery');
const {guestFocus}=await import('../../public/app/render/guest-presentation.mjs');
const a={levels:[{index:0,template:'ground',elevation:.4}],floors:{ground:{rooms:[{id:'family',role:'living',rect:[3,2,6,5]}]}}};
const inventory=new THREE.Group(),glass=new THREE.MeshStandardMaterial({transparent:true});
const bay=(name,x,y,z,w,h,d,mat=glass)=>{
  const mesh=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),mat);mesh.name=name;
  mesh.position.set(x,y,z);inventory.add(mesh);return mesh;
};
bay('DOOR|F0|lobby|3',10,1.6,1.35,1.8,2.4,.05);
bay('DOOR|F0|inbound_docks|dock0_0',4,2.1,0,3,4.2,.1);
bay('FURN|F0|storage|rack0r0L0',14,.52,12,20,.05,1);
bay('FURN|F0|storage|rack0r1L0',14,.52,16,20,.05,1);
inventory.updateMatrixWorld(true);
const homeEye=guestFocus(inventory,a,'interior',false);
assert.ok(homeEye.position.x>3&&homeEye.position.x<9&&homeEye.position.z>2&&homeEye.position.z<7);
assert.equal(homeEye.position.y,2.05);assert.equal(homeEye.source,'F0|family');
const aisle=guestFocus(inventory,a,'interior',true);
assert.equal(aisle.position.z,14);assert.ok(aisle.position.x<aisle.target.x);
{
  // racks the design wrote one by one, back to back in pairs (the food store): the view stands in the aisle between two of them
  const store={levels:[{index:0,template:'g'}],floors:{g:{rooms:[{id:'lobby',role:'lobby',rect:[0,0,4,4]},{id:'hall',role:'storage',rect:[4,0,30,20]}]}}},racks=new THREE.Group();
  const row=(name,x,z=10,d=16)=>{const m=new THREE.Mesh(new THREE.BoxGeometry(1.1,.07,d),glass);m.name=name;m.position.set(x,.1,z);racks.add(m);};
  row('FURN|F0|hall|rack0r0L0',8);row('FURN|F0|hall|rack0r1L0',9.3);row('FURN|F0|hall|rack1r0L0',11.6);racks.updateMatrixWorld(true);
  const between=guestFocus(racks,store,'interior',true);assert.ok(between,'a store with single racks has its own view');
  const near=between.position.x;assert.ok(near>9.3+.55&&near<11.6-.55,'between two rows, not inside one: '+near);
  // racks of different depths: halfway between their faces, not between their middles
  const mixed=new THREE.Group(),rack=(name,x,w)=>{const m=new THREE.Mesh(new THREE.BoxGeometry(w,.07,16),glass);m.name=name;m.position.set(x,.1,10);mixed.add(m);};
  rack('FURN|F0|hall|rack0r0L0',8,1.1);rack('FURN|F0|hall|rack1r0L0',11.2,3.3);mixed.updateMatrixWorld(true);
  const off=guestFocus(mixed,store,'interior',true);assert.ok(Math.abs(off.position.x-9.05)<.01,'the middle of the aisle: '+off.position.x);
  // a store with no racks opens in its largest room, not nowhere
  const bare=guestFocus(new THREE.Group(),store,'interior',true);assert.ok(bare&&bare.position.x>4,'the hall, not the lobby');
}
for(const warehouse of [false,true]){
  const focus=guestFocus(inventory,a,'detail',warehouse);
  assert.ok(focus.source.startsWith('DOOR|F0|'));assert.equal(focus.box.isEmpty(),false);
}
assert.equal(guestFocus(new THREE.Group(),a,'detail',false),null);
console.log('PASS actual entrance, dock, living room and rack aisle close views, explicit missing anchor');

// A 20 m gross facade has its hosted pane 90 mm inside the outer face.
pane.position.z=.09;model.updateMatrixWorld(true);
const measuredTrim=apartmentJoinery(model,authored);
assert.equal(measuredTrim.children.length,2,'both bronze frame and stone sill must follow measured exterior axes');
const sill=measuredTrim.children.find(o=>o.name.endsWith('|stone'));
const sillMatrix=new THREE.Matrix4();sill.getMatrixAt(0,sillMatrix);
assert.ok(Math.abs(new THREE.Vector3().setFromMatrixPosition(sillMatrix).z-(.09-.075))<1e-6);
pane.position.z=1.35;model.updateMatrixWorld(true);
const recessed=apartmentJoinery(model,authored);
assert.equal(recessed.children.length,1,'a recessed interior pane must not acquire an exterior projecting hood');
disposeGuestJoinery(measuredTrim);disposeGuestJoinery(recessed);
console.log('PASS hosted trim follows exterior wall centre on gross footprint and leaves recessed opening clear');

// Execute the shipped browser buildRoom/wallOpenings, then read the emitted
// wall solids with Three. Gross dimensions must include the exterior skin.
const {apartmentSample,apartmentFromBrief,apartmentDoorPairs}=await import('../../public/app/core/local-apartment.mjs');
const sample=apartmentSample(),rendered=new THREE.Group(),wallBounds=new THREE.Box3();
const openingMath=src.slice(src.indexOf('function normEdge('),src.indexOf('/* KI-25/F-42',src.indexOf('function wallOpenings(')));
const actualRoom=vm.runInNewContext(openingMath+'\n'+build+'\nbuildRoom',{
  ...context,buildObjects(){},slabStrips(){return [];},
  addBox:(group,x,y,z,w,h,d,mat,name)=>{
    if(!/^(WALL|WINDOW|DOOR)\|/.test(name))return;
    const m=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),new THREE.MeshStandardMaterial({transparent:mat==='window'||mat==='door_glass'}));
    m.name=name;m.position.set(x,y,z);group.add(m);
    if(name.startsWith('WALL|'))wallBounds.union(new THREE.Box3().setFromObject(m));
    return m;
  }
});
for(const level of sample.levels){
  const rooms=sample.floors[level.template].rooms,doorPairs=apartmentDoorPairs(rooms);
  for(const r of rooms)
    actualRoom(rendered,r,'F'+level.index,level.elevation,{wall_t:sample.wall_t,wall_h:sample.wall_h,doorPairs});
  const leaves=rendered.children.filter(m=>m.name.startsWith('DOOR|F'+level.index+'|'));
  assert.equal(leaves.length,doorPairs.size/2);
  assert.ok(leaves.every(m=>m.userData.acs_door_pair?.hosts?.length===2));
}
// 107 until the night audit 2026-12-23: each of the six flats now has the guest way from its foyer
// to its dining room, two more doors a flat.
assert.equal(rendered.children.filter(m=>m.name.startsWith('DOOR|')).length,119);
const footprint=wallBounds.getSize(new THREE.Vector3());
assert.ok(Math.abs(footprint.x-20)<1e-5&&Math.abs(footprint.z-25)<1e-5);
assert.ok(Math.abs(wallBounds.min.x)+Math.abs(wallBounds.min.z)<1e-5);
for(const mode of ['interior','detail'])assert.ok(guestFocus(rendered,sample,mode,false)?.source);
const authoredTrim=apartmentJoinery(rendered,sample);
assert.ok(authoredTrim.children.filter(o=>o.name.endsWith('|stone')).length>=3,'all three original storeys have hosted sill/cornice detail');
// Rebuild the same three floors after setting the example back from the
// lot boundary. The same windows must retain their sills and exterior heads.
// So must a visitor's own building once it stands on the plot he stated (2026-12-23).
const statedPlot=apartmentFromBrief('عمارة سكنية ثلاثة أدوار، عرض المبنى 20 م وعمقه 25 م على أرض 26 × 33 م');
assert.deepEqual([statedPlot.site.w,statedPlot.site.d],[26,33]);
for(const plotted of [apartmentSample({withSite:true}),statedPlot]){
  const plottedModel=new THREE.Group();
  for(const level of plotted.levels){
    const rooms=plotted.floors[level.template].rooms,doorPairs=apartmentDoorPairs(rooms);
    for(const r of rooms)actualRoom(plottedModel,r,'F'+level.index,level.elevation,{wall_t:plotted.wall_t,wall_h:plotted.wall_h,doorPairs});
  }
  const plottedTrim=apartmentJoinery(plottedModel,plotted);
  assert.deepEqual(plottedTrim.children.map(o=>[o.name,o.count]),authoredTrim.children.map(o=>[o.name,o.count]));
  disposeGuestJoinery(plottedTrim);
}
console.log('PASS actual browser-built wall faces span '+footprint.x.toFixed(3)+' m × '+footprint.z.toFixed(3)+' m and all occupied floors retain hosted trim');
const pairA={id:'a',rect:[0,0,3,4],walls:'full',doors:[{id:'a_to_b',edge:'E',offset:2,width:1,height:2.2}]};
const pairB={id:'b',rect:[3,0,3,4],walls:'full',doors:[{id:'b_to_a',edge:'W',offset:2,width:1,height:2.2}]};
const hosts=[{room_id:'a',door_id:'a_to_b',door_index:0},{room_id:'b',door_id:'b_to_a',door_index:0}];
const registered=new Map([[pairA.doors[0],{pair_id:'door|a|b',primary:true,hosts}],[pairB.doors[0],{pair_id:'door|a|b',primary:false,hosts}]]);
function leaves(doorPairs){
  const g=new THREE.Group();
  for(const r of [pairB,pairA])actualRoom(g,r,'F0',0,{wall_t:.18,wall_h:3.18,doorPairs});
  return g;
}
const pairModel=leaves(registered);
const pairLeaves=pairModel.children.filter(o=>o.name.startsWith('DOOR|'));
assert.equal(pairLeaves.length,1,'one physical leaf must serve two registered co-planar openings');
assert.deepEqual(pairLeaves[0].userData.acs_door_pair.hosts,hosts);
assert.equal(pairLeaves[0].userData.acs_door_pair.floor_key,'F0');
assert.equal(leaves(null).children.filter(o=>o.name.startsWith('DOOR|')).length,2,'unrelated or historical inputs retain both leaves');
for(const name of ['a','b']){
  const wall=pairModel.children.filter(o=>o.name.match(new RegExp('^WALL\\|F0\\|'+name+'\\|w[EW]')));
  assert.ok(wall.length>0&&wall.every(o=>!new THREE.Box3().setFromObject(o).containsPoint(new THREE.Vector3(3,1,2))));
}
console.log('PASS one reciprocal leaf, two hosted apertures, both source references and legacy inputs');
// Self-finish of the single displayed leaf updates both registered sources
// so the next build can still validate their fit/material compatibility.
const wiring=fs.readFileSync('public/app/ui/workspace-ui-wiring.js','utf8');
const finishBlock=wiring.slice(wiring.indexOf('function applyFinish('),wiring.indexOf('/* ===',wiring.indexOf('function applyFinish(')));
const roomSet={rooms:[pairA,pairB]};
const change=vm.runInNewContext(finishBlock+'\napplyFinish',{
  normHex:c=>c,getMat:()=>({}),section:{sync(){}},roomOfTag:()=>({room:pairA,rid:'a',fkey:'F0'}),isolateTemplate:()=>roomSet});
change(pairLeaves[0].name,'self','#906c46',pairLeaves[0]);
assert.equal(pairA.doors[0].color,'#906c46');assert.equal(pairB.doors[0].color,'#906c46');
console.log('PASS selected physical leaf finish persists on both matched canonical host records');

// Exercise the studio's real framing path: the approved site is a layer separate
// from the building. Only its measured wall belongs in a phone's opening shot.
{
 const code=wiring.slice(wiring.indexOf('function guestFrame()'),wiring.indexOf('function guestView('));
 const viewport={width:393,height:852,right:0,top:87,bottom:141};
 const camera=new THREE.PerspectiveCamera(52,1,.05,2000),model=new THREE.Group();
 const orbit={target:new THREE.Vector3(),update(){camera.lookAt(this.target);camera.updateMatrixWorld();}};
 function piece(name,x,y,z,w,h,d){
  const mesh=new THREE.Mesh(new THREE.BoxGeometry(w,h,d));mesh.position.set(x+w/2,y+h/2,z+d/2);
  mesh.userData.acs_approved={name,site:name.startsWith('SITE|')};model.add(mesh);return mesh;
 }
 const home=piece('WALL|F0|hall',2,0,5,21,8,19);
 const north=piece('SITE|boundary_wall|N|0',0,0,0,25,2.4,.2);
 const south=piece('SITE|boundary_wall|S|1',0,0,29.8,25,2.4,.2);
 piece('SITE|GROUND|plane|0',-5,-.1,-5,35,.1,40);
 piece('SITE|green|garden|0',-4,0,-4,33,.1,38);
 const ctx={THREE,model,registry:{layer:{visible:true,meshes:model.children}},guestViewport:()=>viewport,
  approvedShown:{},bounds:{c:new THREE.Vector3(12,4,15),r:24},guestCameraMode:'exterior',floorSel:'F0',
  fitGuestCamera,orbit,camera,guestStreet:null,guestFocusTarget:null,guestRoomSurfaces:null,lastBuilding:null,ground:null,squeezeView(){}};
 const reframe=vm.runInNewContext(code+'\nguestFrame',ctx);
 const buildingOnly=()=>{reframe();assert.ok(ctx.guestFramedBox.equals(new THREE.Box3().setFromObject(home)),ctx.guestCameraMode);};
 model.updateMatrixWorld(true);const before=JSON.stringify(model.toJSON());
 for(const mode of ['exterior','aerial','cutaway']){
  ctx.guestCameraMode=mode;ctx.floorSel=mode==='cutaway'?'F0':'all';reframe();
  const xs=[];
  for(const x of [0,25])for(const y of [0,8])for(const z of [0,30]){
   const p=new THREE.Vector3(x,y,z).project(camera),py=(1-p.y)*viewport.height/2;
   assert.ok(Math.abs(p.x)<.92&&py>viewport.top&&py<viewport.height-viewport.bottom&&Math.abs(p.z)<1,mode+' fits wall and roof');
   xs.push(p.x);
  }
  assert.ok(Math.max(...xs)-Math.min(...xs)>1.5,mode+' still fills the phone');
 }
 assert.equal(JSON.stringify(model.toJSON()),before,'fitting a wall cannot edit the model');
 ctx.floorSel='F1';buildingOnly();
 for(const mode of ['street','top','interior','detail']){ctx.guestCameraMode=mode;buildingOnly();}
 ctx.guestCameraMode='exterior';ctx.floorSel='all';orbit.autoRotate=true;buildingOnly();orbit.autoRotate=false;
 viewport.width=1440;buildingOnly();viewport.width=393;
 ctx.approvedShown=null;buildingOnly();ctx.approvedShown={};
 north.visible=south.visible=false;buildingOnly();
 north.visible=true;north.scale.x=2000;buildingOnly();north.scale.x=1;south.visible=true;
 home.scale.y=14;home.position.y=56;reframe();
 for(const x of [2,23])for(const z of [5,24]){
  const roof=new THREE.Vector3(x,112,z).project(camera);
  assert.ok((1-roof.y)*viewport.height/2>viewport.top&&Math.abs(roof.x)<1&&Math.abs(roof.z)<1,'a tall roof stays below the toolbar');
 }
 console.log('PASS approved phone exterior, aerial and ground cutaway keep the measured wall with a margin');
}

const {guestFrameScheduler,guestRenderLoop,onViewMoved}=await import('../../public/app/render/guest-presentation.mjs');
assert.equal(typeof guestFrameScheduler,'function','a static public model must stop submitting frames');
{
 let available=true,moving=false,drawn=0,sequence=0,damping=0;
 const callbacks=new Map();
 const q=guestFrameScheduler({available:()=>available,moving:()=>moving,
   paint(){drawn++;if(damping-->0)q.request();},
   schedule:cb=>{callbacks.set(++sequence,cb);return sequence;},cancel:id=>callbacks.delete(id)});
 function next(){const callbacksThisTick=[...callbacks.values()];callbacks.clear();for(const cb of callbacksThisTick)cb();}
 q.request();q.request();next();for(let i=0;i<12;i++)next();
 assert.equal(drawn,1,'static scene must remain idle');
 damping=2;q.request();next();next();next();next();assert.equal(drawn,4,'Orbit damping draws until the last change');
 moving=true;q.request();next();next();moving=false;next();next();assert.equal(drawn,7,'walk and tour continue until they stop');
 q.request();available=false;q.stop();next();q.request();next();assert.equal(drawn,7,'hidden or lost context cannot redraw or retain work');
 available=true;q.request();next();assert.equal(drawn,8);assert.equal(q.pending(),false);
}
console.log('PASS guest frame ownership, idle, damping, animation and visibility recovery');

// Opening the project sheet cannot change a mesh or camera. A sample click
// still schedules a frame, and canvas gestures continue to render.
{
 const start=wiring.indexOf("for(const event of ['input'");
 const handlers={},document={addEventListener:(name,fn)=>{handlers[name]=fn;}};
 let paints=0;
 vm.runInNewContext(wiring.slice(start,wiring.indexOf('// Late image/texture',start)),{document,guestFrames:{request:()=>paints++}});
 const fire=(type,id)=>handlers[type]({type,target:{closest:s=>s.split(',').includes('#'+id)}});
 for(const id of ['guestTools','guestStart','guestStartClose'])for(const type of ['pointerdown','pointerup','click'])fire(type,id);
 assert.equal(paints,0);
 for(const type of ['pointerdown','pointerup','click'])fire(type,'guestStartDialog');
 assert.equal(paints,1);
 fire('click','guestViewToggle');fire('pointerdown','canvas');assert.equal(paints,3);
}
console.log('PASS guest menu avoids redundant paints and view controls still invalidate');

// Exercise the actual frame handler, ownership transitions, scheduler and
// pinned OrbitControls. The negative witness restores fixed per-frame damping;
// the corrected path must settle by elapsed time at both fast and slow rates.
const frameSource=wiring.slice(wiring.indexOf('let last2=performance.now();'),wiring.indexOf('const acsLegacyVisibility='));
const controlSource=wiring.slice(wiring.indexOf("orbit.addEventListener?.('start'"),wiring.indexOf("for(const event of ['input'"));
assert.ok(frameSource.startsWith('let last2=performance.now();')&&controlSource.includes('onViewMoved(orbit,'));
function orbitIdleFixture(width,pointerType,frameMs,oldDamping=false){
  const height=width===393?852:900,listeners=new Map(),callbacks=new Map(),classes=new Set(['acs-entered']);
  let sequence=0,clock=0,rendered=0;
  const element={style:{},clientWidth:width,clientHeight:height,
    setPointerCapture(){},releasePointerCapture(){},
    getBoundingClientRect:()=>({left:0,top:0,width,height}),
    addEventListener(type,fn){if(!listeners.has(type))listeners.set(type,new Set());listeners.get(type).add(fn);},
    removeEventListener(type,fn){listeners.get(type)?.delete(fn);}};
  const camera=new THREE.PerspectiveCamera(52,width/height,.05,6000);
  camera.position.set(46.1662,36.4746,-52.0825);
  const orbit=new OrbitControls(camera,element);orbit.enableDamping=true;orbit.dampingFactor=.17;
  orbit.target.set(10,5.475,12.5);orbit.update();
  // Round 5: the frame also turns the north marker of the view from above (render/north-marker.mjs);
  // this camera looks across, so it is never made here.
  const state={orbit,camera,guestFrameScheduler,guestRenderLoop,onViewMoved,keepGuestAboveGrade,guestFocusTarget:null,createNorthMarker,planNorthDeg,lastBuilding:null,
    // a closer near plane with distance is render/frame-bounds.mjs's own; the lens here stays as it is
    nearFollows,bounds:{c:new THREE.Vector3(10,5,12),r:18},
    guestViewport:()=>({top:0,height}),
    performance:{now:()=>clock},window:{ACS:{guest:true}},
    document:{hidden:false,querySelector:()=>null,body:{classList:{contains:name=>classes.has(name)}}},
    renderer:{xr:{isPresenting:false},info:{render:{frame:0}},domElement:element,setAnimationLoop(fn){this.loop=fn;},
      render(){rendered++;this.info.render.frame++;}},
    scene:{},ground:{position:{y:-.1}},headLamp:{position:new THREE.Vector3()},
    walkState:{active:false},fly:{on:false},mode:'orbit',flyStep:()=>false,
    vrStep(){},walkStep(){},tourStep(){},rolling:()=>state.mode==='tour',camWorld:()=>camera.position,
    requestAnimationFrame:fn=>{callbacks.set(++sequence,{fn,at:clock+frameMs});return sequence;},
    cancelAnimationFrame:id=>callbacks.delete(id)};
  const controls=vm.runInNewContext(frameSource+'\n'+controlSource+'\n({sync:syncLegacyRendering,frame:acsLegacyFrame})',state);
  const stats=state.window.ACS.guestRenderStats;
  function advance(ms){
    const end=clock+ms;
    while(callbacks.size){
      const at=Math.min(...[...callbacks.values()].map(row=>row.at));
      if(at>end)break;
      clock=at;const tick=[...callbacks].filter(([,row])=>row.at===at);
      for(const [id,row] of tick){callbacks.delete(id);row.fn();}
    }
    clock=end;
  }
  function event(type,x,y,extra={}){
    const e={pointerType,pointerId:1,button:0,clientX:x,clientY:y,pageX:x,pageY:y,preventDefault(){},...extra};
    [...listeners.get(type)||[]].forEach(fn=>fn(e));
  }
  controls.sync();advance(frameMs);assert.equal(stats().pending,false,'initial view must settle');
  if(oldDamping){
    // Recreate the old public policy using the real controls: their factor
    // cannot adapt to elapsed time and remains at its previous default .05.
    Object.defineProperty(orbit,'dampingFactor',{configurable:true,get:()=>.05,set(){}});
  }
  const before=camera.position.clone(),beforeStats=stats(),x=Math.round(width*.35),y=Math.round(height*.52);
  event('pointerdown',x,y);
  for(let i=1;i<=5;i++){advance(16);event('pointermove',x+28*i/5,y-10*i/5);}
  event('pointerup',x+28,y-10);
  const released=clock;
  if(oldDamping){
    advance(64*frameMs);
    assert.equal(stats().pending,true,'fixed damping must reproduce the still-running slow-frame tail');
  }else{
    while(stats().pending&&clock-released<6000)advance(frameMs);
    assert.equal(stats().pending,false,'elapsed-time guest inertia must settle within six seconds even on a slow renderer');
  }
  assert.ok(camera.position.distanceTo(before)>.1,'actual pointer gesture must move the camera');
  assert.ok(stats().draws>beforeStats.draws&&stats().rendererFrames>beforeStats.rendererFrames,'actual frame handler must draw the gesture');
  const outcome={width,pointerType,frameMs,elapsedMs:clock-released,frames:stats().draws-beforeStats.draws,position:camera.position.toArray()};
  if(!oldDamping){
    assert.equal(orbit.enableDamping,true,'elapsed-time policy retains smooth guest inertia');
    const radius=camera.position.distanceTo(orbit.target),wheelFrames=rendered;
    event('wheel',x,y,{deltaY:-120});advance(frameMs);
    assert.ok(camera.position.distanceTo(orbit.target)<radius,'wheel zoom must still move the actual camera');
    assert.ok(rendered>wheelFrames,'wheel zoom must receive its actual redraw');
    const settled=stats();advance(6000);
    assert.deepEqual(stats(),settled,'settled controls must submit no more frames');
    // A connected/hidden route restores the original factor even while the
    // guest flag still exists; a stray control event must not overwrite it.
    classes.add('acs-connected');controls.sync();
    assert.equal(orbit.dampingFactor,.17,'connected ownership must restore the original factor');
    event('pointerdown',x,y);event('pointerup',x,y);
    assert.equal(orbit.dampingFactor,.17,'inactive guest input cannot overwrite the restored factor');
    classes.delete('acs-connected');state.window.ACS.guest=false;controls.sync();
    assert.equal(orbit.enableDamping,true);
    assert.equal(orbit.dampingFactor,.17,'legacy ownership must retain its configured damping');
    assert.equal(state.renderer.loop,controls.frame,'legacy frame ownership remains intact');
    clock+=frameMs;controls.frame();assert.equal(orbit.dampingFactor,.17,'legacy frames cannot reuse a guest factor');
    orbit.dampingFactor=.23;state.window.ACS.guest=true;controls.sync();advance(frameMs);
    state.window.ACS.guest=false;controls.sync();
    assert.equal(orbit.dampingFactor,.23,'a later guest visit must restore the latest legacy preference');
  }
  state.window.ACS.guest=false;controls.sync();orbit.dispose();
  return outcome;
}
const previousControlWindow=globalThis.window,settling=[];
try{
  // The real controls read browser DPR when normalizing a wheel delta.
  globalThis.window={devicePixelRatio:1};
  for(const width of [393,1440])for(const pointerType of ['mouse','touch']){
    orbitIdleFixture(width,pointerType,400,true);
    const rates=[1000/60,400,800].map(ms=>orbitIdleFixture(width,pointerType,ms));
    const reference=new THREE.Vector3(...rates[0].position);
    assert.ok(rates.every(row=>new THREE.Vector3(...row.position).distanceTo(reference)<.03),'fast and slow frame rates must converge to the same user-requested view');
    settling.push(...rates.map(({position,...row})=>row));
  }
}finally{
  if(previousControlWindow===undefined)delete globalThis.window;
  else globalThis.window=previousControlWindow;
}
console.log('PASS real pinned orbit controls: elapsed-time settling, fixed-frame negative witness, gestures, idle and original legacy damping restored '+JSON.stringify(settling));
const {warehouseDockFinish}=await import('../../public/app/render/guest-presentation.mjs');
const shutters=warehouseDockFinish(inventory,{site:{w:40,d:30}});
assert.equal(shutters.children.length,3,'one batched sheet, seams and guide profile for actual dock gate');
assert.ok(shutters.children.every(o=>o.userData.sourceLayer==='DOOR'&&o.userData.floor==='F0'));
assert.equal(shutters.children.find(o=>o.name.endsWith('|shutter')).count,1);
assert.equal(warehouseDockFinish(new THREE.Group(),{site:{}}).children.length,0);
// The warehouse's dock faces are 12 m inside both ends of the lot. A
// door inside the hall or at the plot fence must get no roll-up profile.
const {warehouseModel}=await import('../../public/app/core/viewer.js');
const warehouseDemo=warehouseModel(120,80,{exampleSite:true,clear:12});
const dockHall=new THREE.Group();
for(const room of warehouseDemo.floors.ops.rooms)for(const dock of room.docks||[])for(let i=0;i<dock.count;i++){
  const gate=new THREE.Mesh(new THREE.BoxGeometry(dock.width,dock.height,.1),glass);
  gate.position.set(room.rect[0]+dock.offset+dock.pitch*i,dock.height/2,room.rect[1]+(dock.edge==='N'?0:room.rect[3]));
  gate.name='DOOR|F0|'+room.id+'|dock0_'+i;dockHall.add(gate);
}
const dockCount=dockHall.children.length;
assert.ok(dockCount>0);
for(const z of [0,22,80]){
  const gate=dockHall.children[0].clone();gate.position.z=z;dockHall.add(gate);
}
const doorFinish=warehouseDockFinish(dockHall,warehouseDemo);
const shutter=doorFinish.children.find(o=>o.name.endsWith('|shutter'));
assert.equal(shutter.count,dockCount);
for(let i=0;i<shutter.count;i++){
  const matrix=new THREE.Matrix4();shutter.getMatrixAt(i,matrix);
  const z=new THREE.Vector3().setFromMatrixPosition(matrix).z;
  assert.ok((z<12&&z>11.90)||(z>68&&z<68.10),'shutter is on the exterior face of a hosted dock');
}
disposeGuestJoinery(doorFinish);
console.log('PASS translated apartment trim and warehouse dock shutters outside the hall');
const phone=new THREE.PerspectiveCamera(52,393/852,.01,400),controller={target:new THREE.Vector3(),update(){}};
const viewport={width:393,height:852,right:0,top:79,bottom:76},roomBounds=new THREE.Box3(new THREE.Vector3(0,0,0),new THREE.Vector3(4,3,7));
fitGuestCamera(roomBounds,'interior',phone,controller,viewport,-.1);
const hfov=2*THREE.MathUtils.radToDeg(Math.atan(Math.tan(THREE.MathUtils.degToRad(phone.fov/2))*393/852));
assert.ok(hfov>=48.9,'portrait indoor field must show a meaningful room width');
fitGuestCamera(roomBounds,'exterior',phone,controller,viewport,-.1);assert.equal(phone.fov,52);
disposeGuestJoinery(shutters);
console.log('PASS measured portrait interior lens and non-exported, gate-hosted shutter finish');

// With no GPU, a real court changes pixels in the central roof field. The
// preserved facade and the surrounding site keep the same color and position.
const {drawGuestSoftwareView}=await import('../../public/app/render/guest-software-view.mjs');
const {apartmentFromRevision}=await import('../../public/app/core/local-apartment.mjs');
const {withDefaultRoof}=await import('../../public/app/core/roof.mjs');
const images=[];
const context2d={
  createImageData:(w,h)=>({data:new Uint8ClampedArray(w*h*4)}),
  putImageData:image=>images.push(image.data)
};
const canvas2d={clientWidth:300,clientHeight:200,getContext(type){assert.equal(type,'2d');return context2d;}};
const court=apartmentFromRevision('خلّ وسط العمارة فناء مفتوح للسماء وحافظ على عدد الشقق',sample);
for(const project of [sample,court]){
  const renderedRoof=drawGuestSoftwareView(canvas2d,withDefaultRoof(project)[0],{view:'top'});
  assert.ok(renderedRoof.meshCount>100);
}
let changedRoofPixels=0,changedOutside=0;
for(let y=0;y<200;y++)for(let x=0;x<300;x++){
  const offset=4*(300*y+x);
  if(Math.abs(images[0][offset]-images[1][offset])<3)continue;
  if(x>100&&x<200&&y>50&&y<150)changedRoofPixels++;
  // The top storey's two balconies, open to the sky, are 1.78 m deep in one plan and 1.60 in the other.
  else if(y>28)changedOutside++;
}
assert.ok(changedRoofPixels>200);
assert.ok(changedOutside<10);
console.log('PASS CPU-only 3D renderer distinguishes the physical sky court at the center of the same roof');

// Visitor door frames: walnut casings on both faces of an opaque leaf, just outside the wall's
// own faces, a jamb dropped where a cross wall meets the opening, and a lever on the side away
// from that corner. Glass and dock doors keep their own frames; nothing goes into BUILDING.
const {doorCasings}=await import('../../public/app/render/guest-presentation.mjs');
const wood=new THREE.MeshStandardMaterial(),framed=new THREE.Group();
const part=(name,x0,y0,z0,x1,y1,z1,mat=wood)=>{
  const mesh=new THREE.Mesh(new THREE.BoxGeometry(x1-x0,y1-y0,z1-z0),mat);mesh.name=name;
  mesh.position.set((x0+x1)/2,(y0+y1)/2,(z0+z1)/2);framed.add(mesh);return mesh;
};
part('WALL|F0|hall|wN0',-1,0,-.09,1,3,.09);
part('WALL|F0|hall|wN1',2,0,-.09,4,3,.09);
part('WALL|F0|hall|wN2',1,2.2,-.09,2,3,.09);
part('WALL|F0|bath|wW0',.9,0,.09,1,3,3);
part('DOOR|F0|hall|0',1,0,-.03,2,2.2,.03);
part('DOOR|F0|hall|1',6,0,-.03,7,2.2,.03,new THREE.MeshStandardMaterial({transparent:true}));
part('DOOR|F0|inbound_docks|dock0_0',9,0,-.05,12,4.2,.05);
framed.updateMatrixWorld(true);
const framedJson=JSON.stringify(framed.toJSON());
const casings=doorCasings(framed,{wall_t:.18});
assert.equal(JSON.stringify(framed.toJSON()),framedJson,'the frames are presentation only, never part of BUILDING');
assert.ok(casings.userData.presentation_context&&casings.children.every(m=>m.isInstancedMesh&&m.userData.presentation_context&&m.userData.floor==='F0'));
const boxesOf=layer=>casings.children.filter(m=>m.userData.sourceLayer===layer).flatMap(mesh=>{
  const out=[],matrix=new THREE.Matrix4();
  for(let i=0;i<mesh.count;i++){mesh.getMatrixAt(i,matrix);out.push(new THREE.Box3(new THREE.Vector3(-.5,-.5,-.5),new THREE.Vector3(.5,.5,.5)).applyMatrix4(matrix));}
  return out;
});
const frame=boxesOf('WALL'),lever=boxesOf('DOOR');
// lining: two jamb sides and the soffit; the hall face: two jambs and the head;
// the bath face: the jamb by the cross wall is left out, its other jamb and the head stay
assert.equal(frame.length,8);assert.equal(lever.length,6,'rosette, neck and bar on each face of the one opaque leaf');
assert.ok([...frame,...lever].every(b=>b.max.x<2.2&&b.min.x>.8),'glass and dock doors are not framed');
const outside=frame.filter(b=>b.min.z>=.09-1e-6||b.max.z<=-.09+1e-6);
assert.equal(outside.length,5);
assert.ok(outside.every(b=>Math.abs(b.max.z-b.min.z-.018)<1e-6),'casings stand proud of the finished faces');
assert.equal(outside.filter(b=>b.min.z>0&&b.max.x<=1+1e-6).length,0,'no jamb runs into the cross wall');
assert.equal(outside.filter(b=>b.max.z<0&&b.max.x<=1+1e-6).length,1);
assert.ok(outside.filter(b=>b.max.y>2.2+1e-6).every(b=>Math.abs(b.max.y-2.27)<1e-6),'the head sits on the jambs, over the leaf');
for(const piece of frame)for(const wall of framed.children.filter(m=>m.name.startsWith('WALL|'))){
  assert.ok(!piece.clone().expandByScalar(-1e-4).intersectsBox(new THREE.Box3().setFromObject(wall)),'no frame piece inside a wall');
}
assert.ok(lever.every(b=>b.min.x>1.75),'the lever is on the side away from the corner, the hinge by it');
assert.equal(doorCasings(new THREE.Group(),{}).children.length,0);
disposeGuestJoinery(casings);
// The shipped sample: every opaque leaf gets its lever pair and no piece enters a wall.
const shipped=doorCasings(rendered,sample),shippedWalls=rendered.children.filter(m=>m.name.startsWith('WALL|')).map(m=>new THREE.Box3().setFromObject(m));
const opaque=rendered.children.filter(m=>m.name.startsWith('DOOR|')&&!m.material.transparent&&!/\|dock/.test(m.name));
const shippedBoxes=layer=>shipped.children.filter(m=>m.userData.sourceLayer===layer).flatMap(mesh=>{
  const out=[],matrix=new THREE.Matrix4();
  for(let i=0;i<mesh.count;i++){mesh.getMatrixAt(i,matrix);out.push(new THREE.Box3(new THREE.Vector3(-.5,-.5,-.5),new THREE.Vector3(.5,.5,.5)).applyMatrix4(matrix));}
  return out;
});
assert.ok(opaque.length>40);
assert.equal(shippedBoxes('DOOR').length,6*opaque.length);
let inside=0;
for(const piece of shippedBoxes('WALL')){
  const shrunk=piece.clone().expandByScalar(-1e-3);
  if(shippedWalls.some(w=>shrunk.intersectsBox(w)))inside++;
}
assert.equal(inside,0,'no walnut piece passes into a wall of the sample apartment');
disposeGuestJoinery(shipped);
console.log('PASS visitor door frames: casings on both finished faces, a jamb dropped at a cross wall, lever away from the corner, '+opaque.length+' sample leaves');

// A bedroom is seen from the foot of its bed toward the headboard, from in front of the
// headboard only, even where a wardrobe and a plant hold both corners at the foot.
const sleep={levels:[{index:0,template:'g',elevation:0}],floors:{g:{rooms:[
  {id:'bed1',role:'bedroom',rect:[0,0,3.6,3.4],doors:[{id:'d',edge:'S',offset:.8,width:.9}]}]}}};
const inBox=(x,z,b)=>x>=b.minX&&x<=b.maxX&&z>=b.minZ&&z<=b.maxZ;
for(const {bed,head,front} of [
  {bed:{floor:'F0',kind:'bed',rot:0,minX:1,maxX:2.6,minZ:.1,maxZ:2.2},head:[1.8,.1],front:[0,1]},
  {bed:{floor:'F0',kind:'bed',rot:-Math.PI/2,minX:1.4,maxX:3.5,minZ:.9,maxZ:2.5},head:[3.5,1.7],front:[-1,0]},
]){
  const held=[bed,{minX:2.9,maxX:3.6,minZ:2.4,maxZ:3.4},{minX:0,maxX:.6,minZ:2.8,maxZ:3.4}];
  const blocked=(x,z)=>held.some(b=>inBox(x,z,b));
  const view=guestFocus(new THREE.Group(),sleep,'interior',false,{floor:'F0',room:'bed1',blocked,furniture:f=>f==='F0'?[bed]:[]});
  assert.equal(view.bed,true);assert.equal(view.source,'F0|bed1');
  assert.ok(Math.abs(view.target.x-head[0])<1e-9&&Math.abs(view.target.z-head[1])<1e-9,'looking at the head of the bed');
  const to=[view.position.x-head[0],view.position.z-head[1]];
  assert.ok(to[0]*front[0]+to[1]*front[1]>=1,'standing in front of the headboard, never behind it');
  assert.ok(Math.hypot(...to)>=2.4,'from the foot side of the room');
  assert.ok(!blocked(view.position.x,view.position.z));
  assert.ok(view.target.y<view.position.y&&view.target.y>=.9,'the eye drops a little toward the pillows');
}
const plain=guestFocus(new THREE.Group(),sleep,'interior',false,{floor:'F0',room:'bed1',blocked:()=>false});
assert.ok(plain&&!plain.bed,'with no staged bed the room is entered as before');
console.log('PASS bedroom seen from the foot of its bed toward the headboard, both foot corners held');

// A kitchen is seen facing its main run of counters, from the far side of the room, past the
// island; the second run of the L, the island and a bin by the door hold their floor. A bed
// staged in the same storey's next room is not this room's.
const cook={levels:[{index:0,template:'g',elevation:0}],floors:{g:{rooms:[
  {id:'kitchen',role:'kitchen',rect:[0,0,4.2,3.8],doors:[{id:'d',edge:'N',offset:3.6,width:.9}]}]}}};
const runN={floor:'F0',kind:'kitchen_run',rot:0,minX:.09,maxX:3,minZ:.09,maxZ:.71};
const runW={floor:'F0',kind:'kitchen_run',rot:Math.PI/2,minX:.09,maxX:.71,minZ:.71,maxZ:2.6};
const island={floor:'F0',kind:'island',rot:0,minX:1.3,maxX:3.1,minZ:1.5,maxZ:2.4};
const bin={floor:'F0',kind:'bin',rot:0,minX:3.8,maxX:4.1,minZ:.5,maxZ:.8};
const nextBed={floor:'F0',kind:'bed',rot:0,minX:5,maxX:6.6,minZ:.1,maxZ:2.2};
const cookHeld=[runN,runW,island,bin],cookBlocked=(x,z)=>cookHeld.some(b=>inBox(x,z,b));
const kv=guestFocus(new THREE.Group(),cook,'interior',false,{floor:'F0',room:'kitchen',blocked:cookBlocked,
  furniture:f=>f==='F0'?[nextBed,runN,runW,island,bin]:[]});
assert.equal(kv.counters,true);assert.ok(!kv.bed);assert.equal(kv.source,'F0|kitchen');
assert.ok(Math.abs(kv.target.x-1.545)<1e-9&&Math.abs(kv.target.z-.09)<1e-9,'looking at the back of the main run');
assert.ok(kv.position.z-.09>=2.4,'from the far side of the room, facing the counters');
assert.ok(!cookBlocked(kv.position.x,kv.position.z));
assert.ok(kv.target.y<kv.position.y&&kv.target.y>=.9);
const bare=guestFocus(new THREE.Group(),cook,'interior',false,{floor:'F0',room:'kitchen',blocked:()=>false});
assert.ok(bare&&!bare.counters,'with nothing staged the kitchen is entered as before');
console.log('PASS kitchen seen from its far side facing the main run of counters');

// A kitchen the design fitted itself, as the sample's west kitchen: a cabinet and a sink on its
// west wall, a fridge and an oven on its south wall, a plant in a corner. It is seen from the
// free spot farthest from the middle of its fittings, across to that middle, and a hall the
// same fittings stand in is not a kitchen.
const fittedRooms=[{id:'west_kitchen',role:'kitchen',rect:[0,0,4.36,3.97],doors:[{id:'n',edge:'N',offset:2.18,width:1.08},{id:'e',edge:'E',offset:1.99,width:.95}]},
  {id:'west_hall',role:'corridor',rect:[0,0,4.36,3.97],doors:[{id:'n',edge:'N',offset:2.18,width:1.08}]}];
const fittedHome={levels:[{index:0,template:'g',elevation:0}],floors:{g:{rooms:fittedRooms}}};
const fit=(kind,x,z,w,d)=>({floor:'F0',kind,rot:0,minX:x-w/2,maxX:x+w/2,minZ:z-d/2,maxZ:z+d/2});
const fittings=[fit('cabinet',.57,1.59,.55,1.95),fit('sink_unit',.65,.83,.5,.46),fit('fridge',.7,3.34,.72,.66),fit('oven',1.74,3.38,.6,.65)];
const fittedHeld=[...fittings,fit('plant',3.95,3.56,.5,.5)],fittedBlocked=(x,z)=>fittedHeld.some(b=>inBox(x,z,b));
const mid=[(.57+.65+.7+1.74)/4,(1.59+.83+3.34+3.38)/4];
const fv=guestFocus(new THREE.Group(),fittedHome,'interior',false,{floor:'F0',room:'west_kitchen',blocked:fittedBlocked,furniture:f=>f==='F0'?fittedHeld:[]});
assert.equal(fv.counters,true);
assert.ok(Math.abs(fv.target.x-mid[0])<1e-9&&Math.abs(fv.target.z-mid[1])<1e-9,'looking across to the middle of the fittings');
assert.ok(fv.position.x>3.5&&fv.position.z<1,'from the far corner, with both walls of fittings in sight');
assert.ok(!fittedBlocked(fv.position.x,fv.position.z));
const hall=guestFocus(new THREE.Group(),fittedHome,'interior',false,{floor:'F0',room:'west_hall',blocked:fittedBlocked,furniture:f=>f==='F0'?fittedHeld:[]});
assert.ok(hall&&!hall.counters,'a room that is not a kitchen is entered as before');
console.log('PASS kitchen fitted by its design seen across to the middle of its fittings');

// A saved open warehouse is not an outdoor yard. Give only its exposed edges
// a shell, including the recessed truck court, with the two declared dock cuts.
{
  const {warehouseEnvelope}=await import('../../public/app/core/room-dimensions.mjs');
  const dockZone={id:'dock_zone',role:'shipping',walls:'none',rect:[5,0,10,8],
    doors:[{edge:'S',offset:3,width:3,height:3}],
    docks:[{edge:'S',offset:3,count:2,pitch:4,width:3,height:3}]};
  const store={id:'store',role:'storage',walls:'none',rect:[0,0,5,12]};
  const court={id:'yard',role:'truck_court',walls:'none',rect:[5,8,10,4]};
  const spans=warehouseEnvelope([dockZone,store,court]);
  assert.ok(!spans.has(court));
  assert.deepEqual(spans.get(store).filter(r=>r.edge==='E'),[{edge:'E',axis:'z',fixed:5,start:8,end:12}]);
  assert.ok(!spans.get(dockZone).some(r=>r.edge==='W'));
  assert.equal(warehouseEnvelope([dockZone,store,court,{id:'envelope',walls:'full',rect:[0,0,15,12]}]).size,0);
  const geometry=[];
  const cut=src.slice(src.indexOf('function dockOpenings('),src.indexOf('const ADMIN_ROLES='));
  const run=vm.runInNewContext(openingMath+'\n'+cut+'\n'+build+'\nbuildRoom',{
    ...context,acsCount:n=>n,acsPlace:(v,usual)=>v??usual,buildDocks(){},addBox:(g,x,y,z,w,h,d,mat,id)=>{
      if(id.startsWith('WALL|'))geometry.push({x,y,z,w,h,d,id});
    }});
  run({},dockZone,'F0',0,{industrial:true,wall_h:9,wall_t:.2,outline:spans.get(dockZone)});
  const front=geometry.filter(r=>r.id.includes('|envS'));
  assert.equal(front.length,5);
  for(const door of [8,12]){
    assert.ok(front.some(w=>Math.abs(w.x-door)<.001&&Math.abs(w.y-w.h/2-3)<.001));
    assert.ok(!front.some(w=>w.y-w.h/2<3&&Math.abs(w.x-door)<(w.w+3)/2-.001));
  }
  const north=geometry.find(w=>w.id.includes('|envN'));
  assert.equal(visibleInGuestCut(north.id,true),false);
  assert.equal(visibleInGuestCut(north.id,false),true);
  assert.equal(visibleInGuestCut(front[0].id,true),true);
}
