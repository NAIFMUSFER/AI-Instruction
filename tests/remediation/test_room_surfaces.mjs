import assert from 'node:assert/strict';
import * as T from 'three';
import {guestFloorWalker} from '../../public/app/render/guest-presentation.mjs';
import {openSurfaces,roomSurface} from '../../public/app/render/staging-plan.mjs';
import {siteKind} from '../../public/app/core/site-plan.mjs';
import {fitPoolPlot,showRoomSurfaces} from '../../public/app/render/staging.mjs';
import {createLook} from '../../public/app/render/realism.mjs';
import {boardFloors,boardPlan} from '../../public/app/ui/presentation-board.mjs';

const rooms=[
  {id:'living',name:'صالة مطلة على المسبح',role:'living',rect:[3,4,10,8]},
  {id:'d',name:'سطح المسبح',walls:'none',role:'deck',rect:[3,12,10,2]},
  {id:'p',name:'المسبح',walls:'none',role:'pool',rect:[3,14,8,3]}
];
const model={levels:[{index:0,template:'ground'}],floors:{ground:{rooms}},site:{w:20,d:25}};
const original=structuredClone(model);
const box=new T.Box3(new T.Vector3(2,0,4),new T.Vector3(23,3.2,25));
const enclosed={w:25,d:30,boundary_wall:true,boundary_wall_h:2.4};
fitPoolPlot(box,{...enclosed,boundary_wall:false});
fitPoolPlot(box,{...enclosed,d:2000});
assert.deepEqual(box.min.toArray(),[2,0,4]);assert.deepEqual(box.max.toArray(),[23,3.2,25]);
fitPoolPlot(box,enclosed);
assert.deepEqual(box.min.toArray(),[0,0,0]);assert.deepEqual(box.max.toArray(),[25,3.2,30]);
for(const role of ['living','roof_deck','roof','pool_equipment','terrace','patio','balcony','spa']){
  assert.equal(roomSurface({...rooms[2],role}),null,role);
}
for(const role of ['pool','swimming_pool','swimming-pool'])assert.equal(roomSurface({...rooms[2],role}),'pool');
for(const role of ['deck','pool_deck','Pool Deck'])assert.equal(roomSurface({...rooms[2],role}),'deck');
assert.equal(roomSurface({...rooms[2],walls:'full'}),null);
assert.equal(roomSurface({...rooms[2],chamfers:[{corner:'NW'}]}),null);
assert.deepEqual(openSurfaces(model).map(x=>x.id),['d','p']);
const existing={...model,site:{...model.site,garden:[{name:'مسبح',rect:rooms[2].rect}]}};
assert.deepEqual(openSurfaces(existing,{siteKind}).map(x=>x.id),['d']);
const tinted=structuredClone(model);
tinted.floors.ground.rooms[2].floor_color='#ff0000';
assert.deepEqual(openSurfaces(tinted).map(x=>x.id),['d']);
const packet={level_index:0,walls:[],openings:[],spaces:rooms.map(({id,rect:[x,z,w,d]})=>({
  id,name:id,boundary_basis:'rectangle_edges',x,z,w,d,area_m2:w*d
}))};
const board=boardPlan(packet,model,boardFloors(model)[0].rooms);
assert.equal(board.match(/data-room-surface="pool"/g)?.length,1);
assert.equal(board.match(/data-room-surface="deck"/g)?.length,1);
assert.equal(board.match(/data-board-number=/g)?.length,3);

// Two labelled car bays against a vehicle gate previously wrote three
// overlapping captions at the top edge of the plot on a phone.
{
  const villa=structuredClone(model),plan=structuredClone(packet);
  villa.floors.ground.rooms[0].rect=[3,6,10,6];
  Object.assign(plan.spaces[0],{z:6,d:6,area_m2:60});
  villa.site={w:25,d:30,boundary_wall:true,boundary_wall_h:2.4,features:[
    ...[4.75,7.25].map((x,i)=>({kind:'paving',id:'parking_'+i,name:'موقف سيارة',rect:[x,0,2.5,5.5],
      bays:1,stalls:[[x,0,2.5,5.5]]})),
    {kind:'gate',edge:'N',id:'entry',name:'بوابة سيارات',span:[4.6,9.9],rect:[4.6,0,5.3,.2]},
    {kind:'green',id:'edge',name:'حديقة جانبية',rect:[0,0,1,30]}
  ]};
  const sheet=boardPlan(plan,villa,boardFloors(villa)[0].rooms);
  const labels=[...sheet.matchAll(/data-site-caption="(\w+)"><text x="([.\d]+)" y="([.\d]+)"/g)];
  assert.deepEqual(labels.map(a=>a[1]),['gate','parking','parking']);
  assert.ok(+labels[1][3]-labels[0][3]>20&&+labels[2][3]-labels[0][3]>20);
  assert.ok(+labels[2][2]-labels[1][2]>40);
  assert.ok(sheet.includes('<title>حديقة جانبية</title>'),'a narrow feature retains its title');
  assert.equal(sheet.match(/data-board-number=/g)?.length,3);
}

// A single existing slab spans a lounge, deck and basin. Its geometry
// must remain byte-for-byte identical to the one in the approved file.
const slab=new T.Mesh(new T.BoxGeometry(10,.15,13),new T.MeshStandardMaterial());
slab.name='FLOOR|F0|slab|1';slab.position.set(8,-.075,10.5);slab.updateMatrixWorld();
const upper=slab.clone();upper.name='FLOOR|F1|slab|1';upper.position.y+=3;
upper.material=slab.material.clone();upper.updateMatrixWorld();
const outside=slab.clone();outside.position.x+=18;outside.updateMatrixWorld();
assert.equal(showRoomSurfaces(model,[upper,outside]),null);
const siteBasin=slab.clone();siteBasin.name='SITE|pool|independent|0';
const alreadyPresent=showRoomSurfaces(model,[slab,siteBasin]);
assert.equal(alreadyPresent.pools,0);
assert.equal(alreadyPresent.decks,1);
alreadyPresent.dispose();
const initial=slab.material,hooks=[initial.onBeforeCompile,initial.customProgramCacheKey];
const geometry=slab.geometry,positions=geometry.attributes.position.array.slice();
const effect=showRoomSurfaces(model,[slab,upper]);
assert.equal(effect.pools,1);
assert.equal(effect.decks,1);
assert.equal(effect.waterAt(6,16,0),true);
for(const [x,z,y] of [[6,13.99,0],[6,14,0],[2.99,16,0],[11.01,16,0],[6,17,0],[6,16,.15],[6,16,-3],[6,16,3]]){
  assert.equal(effect.waterAt(x,z,y),false,`dry path at ${x}/${z} on ${y}`);
}
const path=guestFloorWalker({floorAt:(_x,_z,y)=>y,stairs:()=>[],waterAt:(x,z,y)=>effect.waterAt(x,z,y)});
const walk={feet:0,landed:true};
const stride=(from,to)=>path.step(from,to,walk);
const at=(x,z)=>({x,z});
const toBasin=()=>stride(at(5,13.98),at(5.05,14.05));
assert.equal(toBasin().z,13.98,'a foot cannot stride onto the water');
assert.equal(toBasin().x,5.05,'it can continue along the edge');
assert.equal(stride(at(11.01,13.98),at(11.01,14.05)).z,14.05,'adjacent dry path is open');
walk.feet=3;assert.equal(toBasin().z,14.05,'upper floor is open');
walk.feet=0;walk.landed=false;
assert.equal(toBasin().z,14.05,'free movement above the ground is unchanged');
assert.equal(path.landing(5,14.05,0),null,'releasing the vertical controls does not land on water');
assert.equal(path.landing(5,13.98,0),0);
{
  const flight=guestFloorWalker({
    floorAt:x=>x<1 ? 0 : x<1.1 ? null : x<2 ? .2 : -1,waterAt:()=>false,
    stairs:()=>[{min:{x:1.6,y:.5,z:0},max:{x:1.9,y:1,z:1}}]
  });
  assert.equal(flight.landing(1.05,.5,0),.2,'a foot bridges the narrow gap');
  assert.equal(flight.landing(3,.5,0),null,'a full metre down is beyond a step');
  assert.deepEqual(flight.step(at(1.4,.5),at(1.55,.52),{feet:0,landed:true}),{x:1.4,z:.52,feet:.2});
}
assert.equal(slab.material,initial);
assert.equal(upper.material.onBeforeCompile,hooks[0]);
const shader={...T.ShaderLib.standard,uniforms:{}};
initial.onBeforeCompile(shader);
assert.deepEqual(shader.uniforms.acsOpenRect.value.map(v=>v.toArray()),[[3,12,10,2],[3,14,8,3]]);
assert.match(shader.fragmentShader,/acsOpenLevel\[i\]/);
assert.match(shader.vertexShader,/vAcsFinish=/);
assert.equal(slab.geometry,geometry);
assert.deepEqual(geometry.attributes.position.array,positions);
const key=initial.customProgramCacheKey();
effect.refresh();assert.equal(initial.customProgramCacheKey(),key);
slab.material=new T.MeshStandardMaterial();
effect.refresh();assert.equal(slab.material.customProgramCacheKey(),key);
effect.dispose();
assert.equal(initial.onBeforeCompile,hooks[0]);
assert.equal(initial.customProgramCacheKey,hooks[1]);
assert.equal(slab.material.onBeforeCompile,hooks[0]);
const tintedEffect=showRoomSurfaces(tinted,[slab]);
const tintedShader={...T.ShaderLib.standard,uniforms:{}};
slab.material.onBeforeCompile(tintedShader);
assert.deepEqual(tintedShader.uniforms.acsOpenRect.value.map(v=>v.toArray()),[rooms[1].rect]);
assert.equal(tintedEffect.waterAt(6,16,0),true);
tintedEffect.dispose();
for(const detail of [0,16]){
  const look=createLook({tier:{detail}});
  const fresh=slab.clone();fresh.material=new T.MeshStandardMaterial();
  look.assign(fresh,'ceramic_tile',{group:'floors'});
  const key=fresh.material.customProgramCacheKey();
  const layer=showRoomSurfaces(model,[fresh]);
  const shader={...T.ShaderLib.standard,uniforms:{}};
  fresh.material.onBeforeCompile(shader);
  assert.match(shader.fragmentShader,/acsOpenRect/);
  if(detail)assert.ok(shader.uniforms.acsDetail,'retain the normal tile texture outside the basin');
  assert.equal(shader.vertexShader.match(/#include <project_vertex>/g)?.length,1);
  layer.dispose();
  assert.equal(fresh.material.customProgramCacheKey(),key);
  look.dispose();
}
assert.deepEqual(model,original);
console.log('PASS role-based pool and deck finishes preserve existing geometry and room identity');
