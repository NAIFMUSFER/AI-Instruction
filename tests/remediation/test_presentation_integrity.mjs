// Node-only proof of diagram labels and 3D details against recorded dimensions.
import assert from 'node:assert/strict';
import * as T from 'three';
import {boardPins} from '../../public/app/ui/guest-floor-plan.mjs';
import {boardShot,boardFurnishings,furnitureDetails,canIllustrateBoard,roomCamera} from '../../public/app/ui/presentation-board.mjs';
import {createStaging} from '../../public/app/render/staging.mjs';
import {createSiteBand} from '../../public/app/render/site-band.mjs';
import {gradeLevel,siteBandLayout} from '../../public/app/core/site-plan.mjs';

{
  const empty={levels:[{index:0},{index:1}],floors:{ground:{rooms:[{id:'a',rect:[0,0,4,4]}]},upper:{rooms:[{id:'b'}]}}};
  assert.equal(canIllustrateBoard(empty),true);
  assert.equal(canIllustrateBoard(empty,true),false);
  assert.equal(canIllustrateBoard({...empty,plan_source:{}}),false);
  for(const meta of [{acs_plan_source:true},{acs_emptied_rooms:['0|a']},{plan_source:{}}]){
    assert.equal(canIllustrateBoard({...empty,meta}),false);
  }
  for(const key of ['objects','racks','furniture','furnishings','stations','equipment','fixtures','furnished']){
    const other=structuredClone(empty);other.floors.upper.rooms[0][key]=key==='furnished'?true:[{}];
    assert.equal(canIllustrateBoard(other),false,'recorded '+key+' on an upper floor');
  }
  const room=empty.floors.ground.rooms[0];
  const base=roomCamera(room,'A'),[x,z]=base.pos;
  const stage={colliders:[{floor:'F0',minX:x-.2,maxX:x+.2,minZ:z-.4,maxZ:z+.4}]};
  assert.notDeepEqual(roomCamera(room,'A',stage,0).pos,base.pos);
  assert.deepEqual(roomCamera(room,'A',stage,1),base);
  assert.deepEqual(roomCamera(room,'A'),base);
}
console.log('PASS optional board furniture excludes reference and furnished plans and keeps the camera clear');

{
  // Upstairs twin room. Both old positions clear the cupboard's footprint,
  // but its near side hid most of one bed and half the window from angle B.
  const beds=[.875,4.475].map(x=>({kind:'bed_single',x,z:1.425,w:1.05,d:2.05,h:.5}));
  const cabinet={kind:'wardrobe',x:2.4,z:3.45,w:2.5,d:.6,h:2.3};
  const room={rect:[2,6,5.5,4],centred:true,objects:[...beds,cabinet]};
  const before=structuredClone(room),box=new T.Box3(new T.Vector3(3.15,0,9.15),new T.Vector3(5.65,2.3,9.75));
  const blocked=({pos,center})=>{
    const camera=new T.PerspectiveCamera(57,1440/960,.06,2000);
    camera.position.set(pos[0],1.5,pos[1]);camera.lookAt(center[0],1.5,center[1]);camera.updateMatrixWorld();
    const ray=new T.Raycaster();
    let hits=0;
    for(let i=-100;i<=100;i++){
      ray.setFromCamera(new T.Vector2(i/100,0),camera);
      if(ray.ray.intersectsBox(box))hits++;
    }
    return hits;
  };
  const low={...room,objects:[...beds,{...cabinet,h:.9}]};
  const rotated={...room,objects:[...beds,{...cabinet,w:.6,d:2.5,rot:90}]};
  const stage={colliders:[{floor:'F1',kind:'wardrobe',minY:3.2,maxY:5.5,minX:3.15,maxX:5.65,minZ:9.15,maxZ:9.75}]};
  const angles=[];
  for(const angle of ['A','B']){
    const old=roomCamera(low,angle),view=roomCamera(room,angle);
    assert.deepEqual(old.pos,angle==='A'?[6.84,9.52]:[2.66,9.52],'low pieces keep the clear original angle');
    assert.ok(blocked(old)>70,'raising the same cabinet blocks the old view');
    assert.equal(blocked(view),0,'no near wardrobe panel across the frame');
    assert.deepEqual(view.center,old.center,'keep the bed or room centre as the subject');
    assert.ok(view.pos[1]>8.6&&view.pos[1]<9,'stand in the aisle facing the beds');
    assert.deepEqual(roomCamera(rotated,angle),view);
    const emptyAisle={...room,objects:beds};
    assert.deepEqual(roomCamera(emptyAisle,angle,stage,1,3.2),view,'use the elevated preview colliders');
    assert.deepEqual(roomCamera(emptyAisle,angle,stage,0,0),roomCamera(emptyAisle,angle),'ignore another floor');
    angles.push(view.pos);
  }
  assert.ok(angles[0][0]-angles[1][0]>1,'two distinct directions');
  assert.deepEqual(room,before,'recorded furniture remains in place');
}
console.log('PASS both twin-room angles clear the wardrobe and preserve the bed positions');

const anchors=[
  {x:100,y:100,number:'01',radius:18},
  {x:100,y:100,number:'02',radius:13},
  {x:101,y:102,number:'03',radius:10},
  {x:6,y:100,number:'103',radius:10}
];
const pins=boardPins(anchors,[0,0,200,200],10);
assert.deepEqual(pins.map(p=>p.number).sort(),anchors.map(p=>p.number).sort());
assert.deepEqual(pins,boardPins(anchors,[0,0,200,200],10));
for(const p of pins){
  assert.ok(p.cx-p.radius>=0&&p.cx+p.radius<=200&&p.cy-p.radius>=0&&p.cy+p.radius<=200);
  assert.ok(p.leader||p.cx===p.x&&p.cy===p.y);
  for(const q of pins)if(q!==p)assert.ok(Math.hypot(p.cx-q.cx,p.cy-q.cy)>p.radius+q.radius);
}
console.log('PASS shared centres and constrained margins keep distinct, stable room references');

const level={index:0,template:'same'};
assert.equal(gradeLevel({levels:[{...level,index:2},level]}),level);
const site={w:20,d:25,boundary_wall:true,boundary_wall_h:2.4,
  garden:[{rect:[4,18,8,4],name:'مسبح'},{rect:[2,1,10,2],name:'حديقة'}],
  paths:[{rect:[1,4,1,5]}],
  features:[{kind:'gate',edge:'E',rect:[19.8,3,.2,1.2]},{kind:'gate',edge:'E',span:[9,10.2]}],
  gates:[{edge:'East',centre:20,width_m:5.6}]};
const saved=structuredClone(site),layout=siteBandLayout(site);
assert.deepEqual(layout.gates.map(g=>[g.side,g.a,g.b]),[['E',3,4.2],['E',9,10.2],['E',17.2,22.8]]);
assert.equal(layout.pools.length,1);
assert.equal(layout.drawn.garden,1);
assert.equal(layout.drawn.paving,1);
assert.equal(layout.wall.length,7);
for(const g of layout.gates){
  for(const pier of layout.piers.filter(p=>p.side===g.side))assert.ok(pier.at+.16<=g.a+1e-6||pier.at-.16>=g.b-1e-6);
  for(const wall of layout.wall.filter(p=>p.side===g.side))assert.ok(wall.b<=g.a||wall.a>=g.b);
}
assert.equal(siteBandLayout({...site,boundary_wall:false}).wall.length,0);
for(const gate of [{edge:'E',span:[8,9]},{edge:'E',span:[16,26]},{edge:'E',x:13,centre:12,width:1},{edge:'W',rect:[19.8,4,.2,2]}]){
  const bad=siteBandLayout({...site,gates:[gate]});
  assert.ok(bad.invalidAccess);
  assert.equal(bad.wall.length,0);
}
assert.deepEqual(site,saved);
const terraced=siteBandLayout({w:20,d:25,features:[
  {kind:'deck',rect:[2,16,12,8]},{kind:'pool',rect:[3,17,8,4]},
  {kind:'deck',rect:[1,1,3,3],h:.45},{kind:'planter',rect:[15,5,3,6]}
]});
const band=createSiteBand(terraced,{ground:-.15});
const part=k=>band.group.children.find(c=>c.userData.sitePart===k);
const top=(k,i)=>{const m=new T.Matrix4();part(k).getMatrixAt(i,m);return m.elements[13]+m.elements[5]/2;};
const water=part('water');
assert.ok(water.position.y>top('wood',0)&&water.position.y<top('coping',0),'water visible above its deck, below rim');
assert.ok(water.position.y<top('wood',1),'unrelated raised deck does not lift water');
assert.deepEqual([water.position.x,water.position.z,water.geometry.parameters.width,water.geometry.parameters.height],[7,19,8,4]);
assert.equal(part('leaf').count,1);
assert.ok(part('leaf').material.vertexColors&&part('leaf').geometry.getAttribute('color').count>100);
// Owner 2026-12-23 (deliberate): a tree is a crown of leaves, no longer a few faceted lumps.
assert.ok(band.triangles<3500);
band.dispose();
console.log('PASS rear pool remains visible above its original deck, foliage stays instanced');
const lot=siteBandLayout({w:20,d:25,features:[{kind:'parking',rect:[1,1,6,5],
  stalls:[[1,1,3.5,5],[4.5,1,2.5,5]]}]});
assert.deepEqual(lot.lines.map(r=>r[0]+.05),[1,4.5,7]);
assert.deepEqual(lot.cars.map(c=>c.x),[2.75,5.75]);
const paved=siteBandLayout({w:20,d:25,features:[
  {kind:'paving',name:'موقف سيارة',rect:[1,1,2.5,5.5],stalls:[[1,1,2.5,5.5]]},
  {kind:'paving',name:'مواقف السيارات',rect:[5,1,2.5,5.5],stalls:[{rect:[5,1,2.5,5.5]}]},
  {kind:'paving',name:'مواقف الشاحنات',rect:[8,1,12,18],use:'parking',stalls:3},
  {kind:'paving',name:'ممشى إلى موقف السيارة',rect:[1,7,1,4]}
]});
assert.deepEqual(paved.cars.map(c=>c.x),[2.25,6.25]);
assert.equal(paved.drawn.paving,2);
assert.deepEqual(siteBandLayout({w:20,d:25,features:[{kind:'pedestrian',name:'وصلة الموقف',rect:[3,20,6,1.5]}]}).drawn,{paving:1});
console.log('PASS the gate spans, paths and planted areas of older drawings survive; no piers block an opening');

for(const [kind,w,d,h] of [['chair',.48,.54,.9],['table',1.8,.8,.75],['desk',1.8,.8,.74],['counter',.7,3,1.1],
    ['wardrobe',.6,2.6,2.2],['bench',1.7,.7,.48],['bed',1.6,2,.55],['double_bed',2.1,1.5,.56],['sofa',.8,3,.9]]){
  const item={name:'measured',kind,x:2,z:3,w,d,h};
  const rows=[{id:'a',centred:true,rect:[3,6,5,6],furniture:[item]}];
  const original=structuredClone(rows);
  const mesh={visible:true,userData:{},name:'FURN|F0|a|measured0',position:{x:5,y:h/2,z:9},geometry:{parameters:{width:w,height:h,depth:d}}};
  assert.equal(furnitureDetails(level,rows,0,[mesh,mesh]),null);
  assert.equal(furnitureDetails(level,rows,0,[{...mesh,userData:{acs_approved:true}}]),null);
  assert.equal(furnitureDetails(level,rows,0,[{...mesh,position:{x:6,y:h/2,z:9}}]),null);
  const detail=boardFurnishings(level,rows,0,[mesh],createStaging);
  assert.ok(detail,kind);
  const box=new T.Box3().setFromObject(detail.group), c=detail.colliders[0];
  assert.equal(detail.stats.items,1);
  assert.ok(!mesh.visible);
  assert.deepEqual(rows,original);
  for(const [axis,min,max,n] of [['x',c.minX,c.maxX,w],['y',c.minY,c.maxY,h],['z',c.minZ,c.maxZ,d]]){
    assert.ok(Math.abs((max-min)-n)<.001,kind+' collider '+axis);
    assert.ok(box.min[axis]>=min-.001&&box.max[axis]<=max+.001,kind+' shape '+axis+' '+JSON.stringify(box));
  }
  detail.dispose();
}
console.log('PASS nine types of measured furnishings retain location, footprint, collision envelope and source data');

{
  const level={index:1},o={kind:'bed',w:1.9,d:2.1,x:2.85,z:3.5,h:.55,count:1};
  const rows=[{id:'suite',centred:true,rect:[13.5,13,4.5,5],objects:[o]}];
  const piece=(dz,dy,width,height,depth)=>({name:'OBJ|F1|suite|bed0',visible:true,
    position:{x:13.5+o.x,z:13+o.z+dz,y:3.2+dy},geometry:{parameters:{width,height,depth}}});
  const pieces=[piece(0,.18,o.w,.36,o.d),piece(0,.44,o.w*.98,.2,o.d*.94),piece(-o.d*.44,.72,o.w,.85,.1)];
  const render=(m=pieces)=>boardFurnishings(level,rows,3.2,[],createStaging,m);
  assert.equal(render(pieces.slice(1)),null);
  assert.equal(render([...pieces,pieces[2]]),null);
  assert.equal(render([{...pieces[0],userData:{acs_approved:true}},...pieces.slice(1)]),null);
  o.rot=0;assert.equal(render(),null);delete o.rot;
  const source=structuredClone(rows),detail=render();
  assert.equal(detail.stats.items,1);assert.ok(pieces.every(p=>!p.visible));
  assert.deepEqual(rows,source);
  const c=detail.colliders[0];
  assert.equal(c.rot,Math.PI);
  for(const [value,want] of [[c.minX,15.4],[c.maxX,17.3],[c.minZ,15.45],[c.maxZ,17.55],[c.maxY,4.345]])
    assert.ok(Math.abs(value-want)<.001,'same source envelope');
  const ray=new T.Raycaster(new T.Vector3(16.35,4.15,14),new T.Vector3(0,0,1));
  detail.group.updateMatrixWorld(true);
  const hit=ray.intersectObject(detail.group,true)[0];
  assert.ok(hit&&hit.point.z>17.4&&hit.point.z<=17.551,'the headboard is behind the pillows, near the wall');
  detail.dispose();
}
console.log('PASS a source bed with unspecified orientation faces into the room in the board, with its original envelope');

{
  // At a 4 cm near plane a boundary cap behind the villa could show
  // across the first-floor door. Maintain separation in projected depth
  // without sacrificing eye height or cropping nearby furnishings.
  const room={centred:true,rect:[13.5,13,4.5,5],objects:[
    {x:2.85,z:3.5,w:1.9,d:2.1},{x:2.9,z:.6,w:2.5,d:.6}]};
  let cam;
  const renderer={setPixelRatio(){},setSize(){},render(_,c){cam=c;},getContext:()=>({isContextLost:()=>true})};
  assert.throws(()=>boardShot(T,{},renderer,{floor_height:3.2},{index:1},room,'A',[room]),/توقّف/);
  assert.ok(cam.isPerspectiveCamera&&cam.near<=.1);
  assert.equal(cam.position.y,4.7);
  const eyeDepth=(x,y,z)=>new T.Vector3(x,y,z).project(cam).z;
  const gap=(eyeDepth(15.369,2.341,24.8)-eyeDepth(14.559,3.78,17.97))/2;
  assert.ok(gap>.007,'separate the exterior cap from the bedroom door');
}
