// While walking, a door stands open the way the approved sheets draw it: the approved
// file tells its hinge and its side (extras.acs_door, from acs_storey_geometry), and the
// page turns the closed leaf by them instead of deciding again (audit, 25 Dec 2026:
// 45 of 90 doors opened the other way). The closed leaf is a 5 cm box on the wall line, so
// a turned one is within half its thickness of the jamb.
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {openDoor} from '../../public/app/ui/approved-viewer.mjs';
let checks=0;
const near=(a,b,label)=>{assert.ok(Math.abs(a-b)<.03,`${label}: ${a} is not ${b}`);checks++;};
// The leaf's box after a part is turned: its corners through T(to) turn T(-from).
function turned(box,{from,to,turn}){
  const matrix=new THREE.Matrix4().makeTranslation(...to).multiply(turn).multiply(new THREE.Matrix4().makeTranslation(-from.x,-from.y,-from.z));
  return box.clone().applyMatrix4(matrix);
}
const box=(x0,z0,x1,z1)=>new THREE.Box3(new THREE.Vector3(x0,0,z0),new THREE.Vector3(x1,2.1,z1));
const room=box(0,0,6,1.5),onX=box(3,-.025,4,.025),onZ=box(-.025,.3,.025,1.2);
const told=(hinge,closed,open,style='single')=>({style,leaves:[{hinge,closed,open}]});

// On a wall along x: each jamb and each side.
for(const [hinge,latch]of [[3,4],[4,3]])for(const side of [-1,1]){
  const [part]=openDoor(told([hinge,0],[latch,0],[hinge,side]),onX,room),open=turned(onX,part);
  near(side>0?open.max.z:-open.min.z,Math.sin(THREE.MathUtils.degToRad(85)),`x wall, hinge ${hinge}, side ${side}: reach`);
  near(hinge===3?open.min.x:open.max.x,hinge,`x wall, hinge ${hinge}, side ${side}: at its jamb`);
}
// On a wall along z.
for(const [hinge,latch]of [[.3,1.2],[1.2,.3]])for(const side of [-1,1]){
  const [part]=openDoor(told([0,hinge],[0,latch],[side*.9,hinge]),onZ,room),open=turned(onZ,part);
  near(side>0?open.max.x:-open.min.x,.9*Math.sin(THREE.MathUtils.degToRad(85)),`z wall, hinge ${hinge}, side ${side}: reach`);
  near(hinge===.3?open.min.z:open.max.z,hinge,`z wall, hinge ${hinge}, side ${side}: at its jamb`);
}
// A wide door opens as two leaves, not one two metres long.
{
  const wide=box(1,-.025,3,.025),parts=openDoor({style:'double',leaves:[{hinge:[1,0],closed:[2,0],open:[1,1]},{hinge:[3,0],closed:[2,0],open:[3,1]}]},wide,room).map(part=>turned(wide,part));
  assert.equal(parts.length,2);
  for(const part of parts)near(part.max.z,Math.sin(THREE.MathUtils.degToRad(85)),'a leaf half the opening');
  near(parts[0].min.x,1,'one on each jamb');near(parts[1].max.x,3,'one on each jamb');
}
// A lift's door slides into the wall, a roller goes up; neither swings into a room.
{
  const parts=openDoor({style:'sliding',leaves:[]},onX,room).map(part=>turned(onX,part));
  near(parts[0].max.x,3,'the opening is free');near(parts[1].min.x,4,'the opening is free');
  for(const part of parts){near(part.max.z,.025,'inside the wall');near(part.max.x-part.min.x,.5,'half the opening');}
  const [up]=openDoor({style:'roller',leaves:[]},onX,room).map(part=>turned(onX,part));
  assert.ok(up.min.y>1.8&&Math.abs(up.max.y-2.1)<1e-6,'a roller is under its head');checks++;
}
// A file made before the decision was told: into the room that lists the door, as before.
{
  const old=openDoor(undefined,onX,box(2,0,8,3)).map(part=>turned(onX,part));
  assert.equal(old.length,1);near(old[0].max.z,1,'into the room');near(old[0].min.x,3,'by the nearer side wall');
  near(-openDoor({opens:'outward'},onX,box(2,0,8,3)).map(part=>turned(onX,part))[0].min.z,1,'an exit outward');
}
console.log(`PASS open doors while walking: ${checks} checks`);
