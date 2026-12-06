import assert from 'node:assert/strict';
import fs from 'node:fs';
import * as THREE from 'three';
import {designerPlan,designerStaging,entranceRoom,standBefore,wayIn} from '../../public/app/ui/approved-viewer.mjs';

// Launch round 3 (L3-2): «تجوّل بالداخل» in the designer's model (the one that opens first
// after approval) began in the men's majlis; the approved model's walk begins outside its
// entrance door, facing it. Both now find the door and the spot by one rule (wayIn,
// standBefore), the designer's from its building.json (designerPlan) where that lies over
// its model. The tester's villa: fixtures/designer/villa_kit.building (a live revision).
const villa=JSON.parse(fs.readFileSync('tests/remediation/fixtures/designer/villa_kit.building','utf8'));
// The kit's L0 storey of that villa (its walls 0.1 m outside the rooms; slab to stair top).
const L0={n:0,box:new THREE.Box3(new THREE.Vector3(1.4,-.2,8.9),new THREE.Vector3(18.6,3.2,20.9))};

// The entrance room, by id or name, not a service or emergency way in.
assert.ok(entranceRoom('level_0_entrance_1','')&&entranceRoom('','المدخل الرئيسي')&&entranceRoom('','بهو المدخل')&&entranceRoom('hotel_lobby',''));
assert.ok(!entranceRoom('level_0_majlis_1','مجلس الرجال')&&!entranceRoom('','مدخل الخدمة')&&!entranceRoom('','مدخل طوارئ'));

// The plan over the model: the entrance room's north door, on the street (north) side.
const plan=designerPlan(villa,[L0],null);
assert.ok(plan,'the villa\'s building.json lies over its model');
assert.equal(plan.storey,0);
assert.deepEqual(plan.plot,[0,0,20,30]);
assert.deepEqual([plan.front.x+0,plan.front.z+0],[0,-1],'the street is north (-z)');
assert.equal(plan.door.room,'level_0_entrance_1');assert.equal(plan.door.id,'d1');
assert.ok(Math.abs(plan.door.c.x-8.775)<1e-9&&Math.abs(plan.door.c.z-9)<1e-9,'the door\'s middle: '+plan.door.c.toArray());
assert.deepEqual([plan.door.n.x+0,plan.door.n.z+0],[0,-1],'the way out is north');
// Only outside doors: the men's majlis's north door is one, the hall's south door (to the corridor) is not.
assert.ok(wayIn(plan.doors.filter(d=>d.room==='level_0_majlis_1'&&d.id==='d1'),plan.inRoom,plan.front));
assert.equal(wayIn(plan.doors.filter(d=>d.room==='level_0_entrance_1'&&d.id==='d2'),plan.inRoom,plan.front),null);
console.log('PASS: the villa\'s way in is the entrance room\'s north door, on the street side');

// Not over the model (another file's storey, or shifted): no plan, the viewer goes on as before.
assert.equal(designerPlan(villa,[{n:0,box:L0.box.clone().translate(new THREE.Vector3(6,0,0))}],null),null);
assert.equal(designerPlan(villa,[],new THREE.Box3(new THREE.Vector3(-50,-1,-50),new THREE.Vector3(-30,9,-30))),null);
assert.ok(designerPlan(villa,[],new THREE.Box3(new THREE.Vector3(-15,-1,-15),new THREE.Vector3(35,9,45))),'a model naming no storeys: within its bounds');
assert.equal(designerPlan(null,[L0]),null);assert.equal(designerPlan({levels:[],floors:{}},[L0]),null);
// The designer writes a street as {"side":"S"}; with none, the side with the most outside door width.
const south=structuredClone(villa);south.site.streets=[{side:'S',width:12}];
assert.deepEqual([designerPlan(south,[L0]).front.x+0,designerPlan(south,[L0]).front.z+0],[0,1]);
const none=structuredClone(villa);none.site.streets=[];
assert.deepEqual([designerPlan(none,[L0]).front.x+0,designerPlan(none,[L0]).front.z+0],[0,-1],'most outside door width is on the north');
assert.equal(designerPlan(none,[L0]).door.room,'level_0_entrance_1');
console.log('PASS: the plan is used only over its own model; the street side as the designer writes it');

// The spot: 2.5 m out, facing the door, where the way in is clear; else nearer or farther.
const everywhere={clear:()=>true,step:()=>true};
let stand=standBefore(plan.door,0,everywhere);
assert.deepEqual(stand.start.toArray().map(v=>Math.round(v*1000)/1000),[8.775,0,6.5]);
assert.equal(stand.way,true);
const look=[-Math.sin(stand.yaw),-Math.cos(stand.yaw)];
assert.ok(Math.abs(look[0])<1e-9&&Math.abs(look[1]-1)<1e-9,'the walker looks at the door (+z): '+look);
// A palm at 2.5 m: the next open spot (2 m).
stand=standBefore(plan.door,0,{...everywhere,open:spot=>Math.abs(spot.z-6.5)>.01});
assert.ok(Math.abs(stand.start.z-7)<1e-9&&stand.way);
// The way in blocked (a wall where the drawing has a door): the spot merely clear, way false.
stand=standBefore(plan.door,0,{clear:()=>true,step:(from,to)=>to.z<8.8});
assert.equal(stand.way,false);assert.ok(Math.abs(stand.start.z-6.5)<1e-9);
assert.equal(standBefore(plan.door,0,{clear:()=>false,step:()=>true}),null);
// Each step of the way is from where the last ended, 0.2 m or less, to 0.6 m inside.
const steps=[];standBefore(plan.door,0,{clear:()=>true,step:(from,to)=>{steps.push([from.clone(),to.clone()]);return true;}});
assert.ok(steps.every(([a,b])=>a.distanceTo(b)<=.2+1e-9)&&Math.abs(steps.at(-1)[1].z-9.6)<1e-9&&Math.abs(steps[0][0].z-6.5)<1e-9);
console.log('PASS: the walk stands 2.5 m before the door, facing it, where W walks in');

// One rule in both viewers: the approved walk and the designer's call the same helpers.
const source=fs.readFileSync('public/app/ui/approved-viewer.mjs','utf8');
const approvedDoor=source.slice(source.indexOf('  function entranceDoor(){'),source.indexOf('  function startWalk(){'));
assert.ok(/return wayIn\(doors,inRoom,front\);/.test(approvedDoor),'the approved walk\'s door is wayIn\'s');
const approvedWalk=source.slice(source.indexOf('  function startWalk(){'),source.indexOf('  function stopWalk(next'));
assert.ok(/standBefore\(door,siteTop,/.test(approvedWalk),'the approved walk\'s spot is standBefore\'s');
const designer=source.slice(source.indexOf('export async function showDesignerModel'));
assert.ok(/standBefore\(plan\.door,floor,/.test(designer)&&/const entry=from\?null:walkEntrance\(\);/.test(designer),'the designer\'s walk starts at standBefore\'s spot unless the owner looks from a camera inside');
assert.equal((source.match(/\[2\.5,2,3,1\.6,3\.5,4,1\.2,5,6\]/g)||[]).length,1,'the spots are listed once');
console.log('PASS: the approved and the designer walks share one rule for the way in');

// L3-8: the rooms furnished as the tour furnishes them, on the model's floor, lit from its ceiling.
const staged=designerStaging(villa,{floorAt:(x,z,y)=>y+.02,ceilingAt:(x,z,y)=>y+2.95});
const room=id=>staged.rooms.find(r=>r.room.roomId===id);
assert.ok(room('level_0_majlis_1').items.some(i=>i.kind==='majlis'),'the men\'s majlis has its seating');
assert.ok(room('level_1_bedroom_1').items.some(i=>i.kind==='bed'),'the master bedroom has its bed');
assert.ok(staged.rooms.every(r=>r.items.every(i=>i.kind!=='ceiling')),'the model keeps its own ceilings');
assert.ok(staged.rooms.every(r=>r.items.filter(i=>i.ceiling&&['downlight','ceiling_lamp'].includes(i.kind)).every(i=>Math.abs(i.y-(2.95-.012))<1e-9)),'lamps on the model\'s ceiling');
assert.ok(Math.abs(room('level_0_majlis_1').room.y-.02)<1e-9&&Math.abs(room('level_1_bedroom_1').room.y-3.22)<1e-9,'on the model\'s floor');
assert.deepEqual(staged.site,[]);assert.equal(staged.illustrative,false);
// A floor or ceiling far from the plan's is not the room's: the plan's own heights stay.
const far=designerStaging(villa,{floorAt:()=>-9,ceilingAt:()=>null});
assert.ok(Math.abs(far.rooms.find(r=>r.room.roomId==='level_1_bedroom_1').room.y-3.2)<1e-9);
// A room the designer furnished itself keeps its own pieces only.
const own=structuredClone(villa);own.floors.level_0.rooms[0].objects=[{kind:'sofa',rect:[.5,.5,2,.9]}];
assert.equal(designerStaging(own).rooms.find(r=>r.room.roomId==='level_0_majlis_1'),undefined);
console.log('PASS: the designer\'s rooms are furnished on its floors and lit from its ceilings; its own pieces stay');
