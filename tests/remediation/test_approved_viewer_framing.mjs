import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import * as THREE from 'three';
import {drawAtScale} from '../../public/app/render/frame-bounds.mjs';
import {allowIllustrativeWall,frameBounds,detailGroupKey,floorFinishUVs,embeddedGLB,labelLevel,declutterLabels,siteFeatureTitle} from '../../public/app/ui/approved-viewer.mjs';
let checks=0;
for(const brief of ['بيت مع بوابة بدون سور','أريد سورًا على حدود الأرض','سور ٢٫٤ م','فيلا بسور وبوابات','No fence','2.4 m perimeter wall']){
  assert.equal(allowIllustrativeWall(brief),false,brief); checks++;
}
assert.equal(allowIllustrativeWall('عمارة في حي السوريات'),true);

{
 const camera=new THREE.PerspectiveCamera(43,369/512,.015,4000);
 const bounds=new THREE.Box3(new THREE.Vector3(),new THREE.Vector3(100,12,80));
 const original=camera.projectionMatrix.clone();
 camera.position.set(20,1.5,20);
 assert.equal(drawAtScale(camera,bounds,()=>camera.near),.015,'walk retains a centimetre-scale near plane');
 camera.position.set(100,80,300);
 const depths=()=>[250,250.004].map(d=>Math.round((new THREE.Vector3(0,0,-d)
   .applyMatrix4(camera.projectionMatrix).z+1)*.5*(2**24-1)));
 const [a,b]=drawAtScale(camera,bounds,depths);
 assert.ok(b>a,'24-bit far view separates the measured asphalt and paint');
 assert.ok(original.equals(camera.projectionMatrix));
 assert.throws(()=>drawAtScale(camera,bounds,()=>{throw Error('lost')}),/lost/);
 assert.equal(camera.near,.015);
 assert.ok(original.equals(camera.projectionMatrix));checks+=6;
}

for(const [label,min,max] of [
 ['villa',[0,-.1,0],[10,7.4,9]],['warehouse',[0,-.1,0],[20,6,16]],['rack',[2,0,2],[18,4.4,3.2]],
])for(const aspect of [1220/522,369/400])for(const direction of [new THREE.Vector3(.95,.72,.95),new THREE.Vector3(0,1,.0001),new THREE.Vector3(.8,0,.6)]){
 const bounds=new THREE.Box3(new THREE.Vector3(...min),new THREE.Vector3(...max));
 const original=JSON.stringify(bounds),frame=frameBounds(bounds,direction,43,aspect);
 const camera=new THREE.PerspectiveCamera(43,aspect,.001,10000);camera.position.copy(frame.position);camera.lookAt(frame.target);camera.updateMatrixWorld();
 let largest=0;
 for(const x of [min[0],max[0]])for(const y of [min[1],max[1]])for(const z of [min[2],max[2]]){
  const point=new THREE.Vector3(x,y,z).project(camera);
  assert.ok(Math.abs(point.x)<=.9&&Math.abs(point.y)<=.9&&point.z<1,`${label} must fit all8 corners at ${aspect}`);
  largest=Math.max(largest,Math.abs(point.x),Math.abs(point.y));
 }
 assert.ok(largest>.7,'the model must use a meaningful share of the viewport');
 assert.equal(JSON.stringify(bounds),original,'camera framing cannot change geometry');checks++;
}
// Presentation UVs follow world metres across slab boundaries without moving vertices.
{
 const geometry=new THREE.PlaneGeometry(2.4,1.2);
 geometry.rotateX(-Math.PI/2);
 const placement=new THREE.Matrix4().makeRotationY(Math.PI/2).setPosition(3,7.5,4.2);
 const original=Array.from(geometry.attributes.position.array),uv=floorFinishUVs(geometry,placement);
 for(let i=0;i<uv.count;i++){
  const p=new THREE.Vector3().fromBufferAttribute(geometry.attributes.position,i).applyMatrix4(placement);
  assert.ok(Math.abs(uv.getX(i)*.6-p.x)<1e-5 && Math.abs(uv.getY(i)*.6-p.z)<1e-5);checks++;
 }
 assert.deepEqual(Array.from(geometry.attributes.position.array),original);checks++;
}
{
 const receipt={revision_id:'R1',model_hash:'model',content_hash:'content',source_map_hash:'sources',provenance_hash:'provenance'};
 const document={buffers:[{byteLength:4,uri:'data:application/octet-stream;base64,AAAAAA=='}],extras:{acs_plan_baseline:receipt}};
 const bytes=new TextEncoder().encode(JSON.stringify(document));
 assert.ok(embeddedGLB(bytes,'R1',receipt).byteLength>0);checks++;
 for(const key of Object.keys(receipt)){
  assert.throws(()=>embeddedGLB(bytes,'R1',{...receipt,[key]:'different'}));checks++;
 }
}
const names=['rack0r0L0','rack0r0L1','post0r0p0','beam0r0','goods0r0L1s2'];
assert.equal(new Set(names.map(name=>detailGroupKey('FURN|F0|storage|'+name))).size,1);checks++;
for(const other of ['FURN|F1|storage|rack0r0L0','FURN|F0|dispatch|rack0r0L0','FURN|F0|storage|rack1r0L0','FURN|F0|storage|rack0r1L0']){
 assert.notEqual(detailGroupKey(other),detailGroupKey('FURN|F0|storage|rack0r0L0'),'derived grouping may not cross level, room, rack or row');checks++;
}
assert.equal(detailGroupKey('OBJ|F-1|living|table0'),'OBJ|F-1|living|table0');checks++;
// Execute the shipped classifiers: naming a normal room roof_* must not hide
// an occupied storey or promote it to a canonical roof. Metadata wins by kind.
const viewerSource=fs.readFileSync('public/app/ui/approved-viewer.mjs','utf8');
// A presentation material must follow the live plane when the selected cut changes,
// and switching it off must give back the exact delivered material and geometry.
{
 const {createLook,classifyApprovedPart}=await import('../../public/app/render/realism.mjs');
 const plane=new THREE.Plane(new THREE.Vector3(0,-1,0),1000),original=new THREE.MeshStandardMaterial();
 original.clippingPlanes=[plane];original.name='floor';
 const slab=new THREE.Mesh(new THREE.BoxGeometry(1,.12,1),original),geometry=slab.geometry,position=geometry.attributes.position;
 const look=createLook();const choice=classifyApprovedPart({kind:'FLOOR',material:'floor'});
 assert.equal(choice.group,'floors');assert.ok(look.assign(slab,'ceramic_tile',{group:choice.group}));
 assert.notEqual(slab.material,original);plane.constant=.7;assert.equal(slab.material.clippingPlanes[0].constant,.7);checks++;
 look.setGroup('floors',false);assert.equal(slab.material,original);assert.equal(slab.geometry,geometry);assert.equal(geometry.attributes.position,position);checks++;
 look.setGroup('floors',true);plane.constant=1000;assert.equal(slab.material.clippingPlanes[0].constant,1000);assert.equal(slab.geometry,geometry);checks++;
 look.dispose();assert.equal(slab.material,original);geometry.dispose();original.dispose();
}
// Only a wall the compiler marked as an assumed finish takes the realistic plaster
// or cladding colour; an owner-coloured wall keeps its colour, a lane is not a wall.
{
 const {classifyApprovedPart}=await import('../../public/app/render/realism.mjs');
 assert.deepEqual(classifyApprovedPart({kind:'WALL',material:'wall',finish:'industrial_cladding'}),{kind:'metal_cladding',keepColor:false,group:'walls'});
 assert.deepEqual(classifyApprovedPart({kind:'WALL',material:'wall',finish:'plaster'}),{kind:'plaster',keepColor:false,group:'walls'});
 assert.equal(classifyApprovedPart({kind:'WALL',material:'wall@#2563eb',finish:null}).keepColor,true);
 assert.equal(classifyApprovedPart({kind:'SAFETY',material:'guard',finish:'industrial_cladding'}).group,'other');
 assert.equal(classifyApprovedPart({kind:'SAFETY',material:'paint_lane'}),null);checks+=5;
}
// Demand scheduling must not redraw every pointer event or leave work queued
// after a switch, lost context, or hide. Use deterministic frame/timer clocks.
{
 const code=viewerSource.slice(viewerSource.indexOf('function cameraFrameQueue'),viewerSource.indexOf('function orbitPreview'));
 const frames=new Map(),timers=new Map(),painted=[];let id=0,visible=true,slow=true;
 const make=vm.runInNewContext(code+'\ncameraFrameQueue',{
   requestAnimationFrame:fn=>{frames.set(++id,fn);return id;},cancelAnimationFrame:key=>frames.delete(key),
   setTimeout:fn=>{timers.set(++id,fn);return id;},clearTimeout:key=>timers.delete(key)
 });
 const queue=make(()=>visible,()=>slow,preview=>painted.push(preview));
 const run=map=>{const callbacks=[...map.values()];map.clear();callbacks.forEach(fn=>fn());};
 queue.request();queue.request();assert.equal(frames.size,1);run(frames);assert.deepEqual(painted,[true]);checks++;
 queue.request();assert.equal(timers.size,0);run(frames);run(timers);assert.deepEqual(painted,[true,true,false]);checks++;
 run(timers);run(frames);assert.equal(painted.length,3);checks++;
 queue.request();visible=false;run(frames);assert.equal(painted.length,3);checks++;
 visible=true;queue.request();run(frames);visible=false;run(timers);assert.equal(painted.length,4);checks++;
 visible=true;queue.request();queue.cancel();assert.equal(frames.size,0);assert.equal(timers.size,0);checks++;
 slow=false;queue.request();run(frames);assert.equal(timers.size,0);assert.equal(painted.at(-1),false);checks++;
}
{
 const code=viewerSource.slice(viewerSource.indexOf('function orbitPreview'),viewerSource.indexOf('function releaseObject'));
 const make=vm.runInNewContext(code+'\norbitPreview',{THREE});
 const geometry=new THREE.BoxGeometry(),source=new THREE.MeshStandardMaterial({color:0x447799,transparent:true,opacity:.7});
 source.clippingPlanes=[new THREE.Plane()];source.alphaTest=.2;
 const mesh=new THREE.Mesh(geometry,source),identity=mesh.uuid,detail=new THREE.Object3D();
 const preview=make([mesh],[detail]);let simplified,draws=0;
 const renderer={shadowMap:{enabled:true},render(){
   draws++;assert.equal(mesh.uuid,identity);assert.equal(mesh.geometry,geometry);assert.equal(mesh.visible,true);
   assert.equal(mesh.material.isMeshLambertMaterial,true);assert.ok(mesh.material.color.equals(source.color));
   assert.equal(mesh.material.opacity,source.opacity);assert.equal(mesh.material.alphaTest,source.alphaTest);assert.equal(mesh.material.clippingPlanes,source.clippingPlanes);
   assert.equal(detail.visible,false);assert.equal(this.shadowMap.enabled,false);
   if(simplified)assert.equal(mesh.material,simplified);simplified=mesh.material;
 }};
 preview.draw(renderer);preview.draw(renderer);assert.equal(draws,2);assert.equal(mesh.material,source);
 assert.equal(detail.visible,true);assert.equal(renderer.shadowMap.enabled,true);checks+=5;
 renderer.render=()=>{throw new Error('synthetic context failure');};
 assert.throws(()=>preview.draw(renderer));assert.equal(mesh.material,source);assert.equal(detail.visible,true);checks++;
 let freed=false;simplified.addEventListener('dispose',()=>{freed=true;});preview.dispose();assert.ok(freed);checks++;
 geometry.dispose();source.dispose();
}
const roofCode=viewerSource.slice(viewerSource.indexOf('  const levelRows='),viewerSource.indexOf('  const isRoofRow='));
const connectedSource=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
const projectionCode=connectedSource.match(/^const isRoofProjection = (.*);$/m)[1];
for(const [kind,room,expected]of [[null,'roof_bedroom',false],['occupied','roof_living',false],['roof','terrace',true]]){
 const rows=new Map([['3|'+room,{identity:{level:3,room}}]]),context=vm.createContext({levels:new Map([[3,{}]]),roomBounds:rows,original:{scene:0,scenes:[{extras:{acs_levels:[{index:3,kind,template:'upper',elevation_m:7.5}]}}]}});
 vm.runInContext(roofCode+'globalThis.detected=roofLevels.has(3);',context);assert.equal(context.detected,expected,'artifact roof recognition must use explicit canonical kind, not room prefix');checks++;
 const classify=vm.runInNewContext('('+projectionCode+')');assert.equal(classify({level_kind:kind,primitives:[{source:{room_id:room}}]}),expected,'review roof recognition must use explicit level_kind');checks++;
}
// A selected canonical roof remains visible even in plan-like views; the
// disclosure must describe actual meshes, not only the default all-floor filter.
const visibilityCode=viewerSource.slice(viewerSource.indexOf('  function setVisibility(){'),viewerSource.indexOf('  function preset('));
for(const [floor,view,expected]of [['2','aerial',true],['2','cutaway',true],['all','aerial',false]]){
 const roofMesh={userData:{acsViewerIdentity:{level:2}},visible:false},context=vm.createContext({floors:{value:floor},roofOn:true,currentPreset:view,roofLevels:new Set([2]),meshes:[roofMesh],edgeLines:new Map(),clipPlane:{constant:0},clipOff:1000,chosenBounds:()=>({min:{y:8.4},getSize:()=>({y:.9})}),THREE:{Vector3:class{}},renderer:{shadowMap:{}},detailObjects:[],detailOn:true,figures:{},wells:{show(){}},telemetry:{presentation:{}},roofPieces:0,roofNote:{hidden:true},selectionBox:null,selected:null});
 vm.runInContext(visibilityCode+'setVisibility();',context);assert.equal(roofMesh.visible,expected,'explicit roof selection overrides the all-floor default filter');assert.equal(context.telemetry.presentation.roofShown,expected,'roof disclosure agrees with actual canonical visibility');checks++;
}
// Room names over the 3D model (live review: a 3-storey building's names piled up in
// the all-floor exterior/aerial view). One storey is named; names never overlap.
{
 const storeys=[{index:0,min:-.1,max:3.2},{index:1,min:3.2,max:6.4},{index:2,min:6.4,max:9.6}];
 assert.equal(labelLevel(null,'exterior',storeys,1e9),2,'all floors from outside: the top storey');checks++;
 assert.equal(labelLevel(null,'aerial',storeys,1e9),2,'all floors from above: the top storey');checks++;
 assert.equal(labelLevel(null,'cutaway',storeys,1.4),0,'all floors cut: the storey the cut passes through');checks++;
 assert.equal(labelLevel(null,'cutaway',storeys,4.7),1);checks++;
 assert.equal(labelLevel(1,'exterior',storeys,1e9),1,'a chosen floor names its own rooms');checks++;
 assert.equal(labelLevel(0,'cutaway',storeys,1.4),0);checks++;
 assert.equal(labelLevel(null,'aerial',[],1e9),null);checks++;
 // Launch test 2026-12-06 (L3-16): the approved villa's names floated over its roof. With
 // the roof shown over every floor, the top storey is under it: no storey is named.
 assert.equal(labelLevel(null,'exterior',storeys,1e9,true),null,'names do not float over the roof');checks++;
 assert.equal(labelLevel(null,'exterior',storeys,1e9,false),2,'the roof off: the top storey again');checks++;
 assert.equal(labelLevel(1,'exterior',storeys,1e9,true),1,'a chosen floor still names its own rooms');checks++;
 assert.equal(labelLevel(null,'cutaway',storeys,1.4,true),0,'the cutaway names the cut storey');checks++;
 // 19 rooms of one flat projected into a 1200 × 500 stage: none of the shown boxes overlap.
 const rooms=Array.from({length:19},(_,i)=>({x:420+(i%5)*55,y:200+Math.floor(i/5)*16,w:96,h:20,area:30-i}));
 const shown=declutterLabels(rooms),boxes=[...shown].map(i=>rooms[i]);
 assert.ok(shown.size>1&&shown.size<rooms.length,'some names shown, the colliding ones left out');checks++;
 for(const a of boxes)for(const b of boxes)if(a!==b)assert.ok(Math.abs(a.x-b.x)>=(a.w+b.w)/2||Math.abs(a.y-b.y)>=(a.h+b.h)/2,'shown names do not overlap');checks++;
 assert.ok(shown.has(0),'the largest room is named first');checks++;
 const kept=declutterLabels(rooms.map((row,i)=>({...row,keep:i===7})));
 assert.ok(kept.has(7),'the selected room keeps its name');checks++;
 assert.ok(![...kept].some(i=>i!==7&&Math.abs(rooms[i].x-rooms[7].x)<(rooms[i].w+rooms[7].w)/2&&Math.abs(rooms[i].y-rooms[7].y)<(rooms[i].h+rooms[7].h)/2),'and names that would cover it give way');checks++;
 assert.deepEqual([...declutterLabels([{x:10,y:10,w:20,h:10,area:1},{x:200,y:10,w:20,h:10,area:2}])].sort(),[0,1],'apart: both named');checks++;
 assert.equal(declutterLabels([]).size,0);checks++;
 // The shipped placement uses both, and the old all-floor exterior exception is gone.
 const placement=viewerSource.slice(viewerSource.indexOf('  function placeLabels(){'),viewerSource.indexOf('  const controls=new OrbitControls'));
 assert.match(placement,/labelLevel\(floor,currentPreset,storeys,clipPlane\.constant,telemetry\.presentation\.roofShown===true\)/);assert.match(placement,/declutterLabels\(candidates\)/);
 assert.doesNotMatch(placement,/currentPreset!=='exterior'/);checks++;
 // Launch test 2026-12-06 (L3-16): the warehouse's three roofs read «السطح» three times in the
 // floor list. Several roofs are named by what they cover (roofName, test_plan_labels.mjs).
 assert.ok(viewerSource.includes("const roofTitle=index=>roofOrder.length<2?'السطح':roofName(options.projections?.find(p=>p?.level_index===index),options.projections)||'السطح '+arabicDigits(roofOrder.indexOf(index)+1);"));
 // One name for the floor list, the tapped part's card and the sheets (test_plain_facts.py).
 assert.ok(viewerSource.includes("roofLevels.has(level)?roofTitle(level):levelName(level,options.projections)"),'a storey keeps the name its sheet has');
 assert.ok(viewerSource.includes("element('option',levelTitle(index),floors)"),'the floor list');checks++;
}
// Site features (compiler extras acs_site_feature): a tapped pool or lawn reads as
// the owner named it, else by its kind; the pool basin never lowers the ground.
{
 assert.equal(siteFeatureTitle({kind:'green',name:' الحديقة الخلفية '}),'الحديقة الخلفية');checks++;
 assert.equal(siteFeatureTitle({kind:'pool',name:''}),'مسبح');checks++;
 assert.equal(siteFeatureTitle({kind:'paving'}),'أرضية مرصوفة');checks++;
 assert.equal(siteFeatureTitle({kind:'gate',name:''}),'بوابة');checks++;   // review #12: a gate marker
 for(const odd of [{kind:'constructor'},{kind:'__proto__'},null,{name:7}])assert.equal(siteFeatureTitle(odd),'الموقع');checks++;
 assert.match(viewerSource,/if\(!object\.userData\.acsSiteFeature\)grounded\.union\(box\)/);
 assert.match(viewerSource,/ground\.position\.set\(center\.x,\(grounded\.isEmpty\(\)\?bounds:grounded\)\.min\.y-\.035,center\.z\)/);
 assert.match(viewerSource,/kind==='SITE'&&!mesh\.userData\.acsSiteFeature\)siteTop=/);checks++;
}
console.log(`APPROVED VIEWER FRAMING: ${checks} passed; aspect fit, useful scale, immutable bounds and derived assembly isolation.`);
