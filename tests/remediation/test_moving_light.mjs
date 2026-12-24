// The light of a view that moves (owner, 2026-12-24: «الجودة ضعيفة وقت الحركة حتى التوقف»), without a
// browser: the room's soft light is kept in the room (render/room-volume.mjs), the sun's shadows are
// drawn again only when something changed (render/studio-light.mjs), and nothing outside flickers.
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {VOLUME_SAMPLES,volumeGrid} from '../../public/app/render/room-volume.mjs';
import {drawnState,roomAround,roomsAround,sunState} from '../../public/app/render/studio-light.mjs';
import {ROOM_LAMP,roomLamp,skySample} from '../../public/app/render/realism.mjs';
import {nearFollows} from '../../public/app/render/frame-bounds.mjs';
import {guestGround,interiorPicture,fitGuestCamera} from '../../public/app/render/guest-presentation.mjs';
import {apart} from '../../public/app/render/roof-kit.mjs';

const box=(...n)=>new THREE.Box3(new THREE.Vector3(...n.slice(0,3)),new THREE.Vector3(...n.slice(3)));

// ---- the grid: every height of a room has its tile, and no picture is too large for a phone ----
for(const[name,b]of Object.entries({bath:box(0,0,0,2,3,1.6),living:box(0,0,0,6,3.2,5),hall:box(0,0,0,28,12,28),corridor:box(0,0,0,1.5,3,24)})){
  const g=volumeGrid(b),[nx,ny,nz]=g.n;
  assert.ok(nx*ny*nz<=90000*1.2&&Math.min(nx,ny,nz)>=2,`${name}: ${g.n}`);
  assert.ok(g.wide*Math.ceil(ny/g.wide)>=ny&&g.width===6*nx*g.wide&&g.height===nz*Math.ceil(ny/g.wide),`${name}: a tile for each height`);
  assert.ok(g.width<=4096&&g.height<=4096,`${name}: ${g.width} x ${g.height}`);
  assert.ok(Math.abs(g.cell.x*nx-(b.max.x-b.min.x))<1e-6&&g.cell.y>=.05);
}

// ---- the lamps hang inside the room, under its ceiling, and always the same ones ----
const room={box:box(2,0,3,7,3,8),keep:.46,level:1.45};
for(let i=1;i<=VOLUME_SAMPLES;i++){
  const l=roomLamp(i,room);assert.ok(room.box.containsPoint(l.at)&&l.at.y>1.8&&l.to.y===0&&l.intensity>0);
  assert.deepEqual(roomLamp(i,room).at.toArray(),l.at.toArray());
  const sky=skySample(i,new THREE.Vector3(.4,.6,.3).normalize(),new THREE.Color());assert.ok(sky.way.y>0&&Math.abs(sky.way.length()-1)<1e-6&&sky.intensity>0);
}
assert.ok(ROOM_LAMP.angle<Math.PI/2);

// ---- which rooms are lit: the one the eye is in, then those beside it; from a doorstep, those behind the door ----
const building={floor_height:3.2,levels:[{index:0,template:'g',elevation:0},{index:1,template:'u',elevation:3.2}],
  floors:{g:{rooms:[{id:'hall',rect:[0,0,4,6]},{id:'living',rect:[4,0,5,6]},{id:'far',rect:[14,0,4,6]}]},u:{rooms:[{id:'bed',rect:[0,0,4,4]}]}}};
const at=(x,y,z)=>new THREE.Vector3(x,y,z),names=list=>list.map(b=>b&&[b.min.x,b.min.y].join());
assert.deepEqual(names(roomsAround(building,at(3,1.6,3),2.5)),['0,0','4,0']);
assert.deepEqual(names(roomsAround(building,at(6,1.6,3),2.5)),['4,0','0,0'],'the room the eye is in comes first');
assert.deepEqual(names(roomsAround(building,at(2,1.6,-1.5),2.5)),[null,'0,0','4,0'],'outside the door: in no room, but near two');
assert.deepEqual(names(roomsAround(building,at(2,4.8,2),2.5)),['0,3.2'],'only the storey the eye is on');
assert.deepEqual(roomsAround(building,at(2,1.6,-30)),[null]);assert.equal(roomAround(building,at(2,1.6,-1.5)),null);
assert.ok(roomAround(building,at(2,1.6,2)).max.y<3.2,'clear of the ceiling');

// ---- the sun's shadows are drawn again when something that casts one changes, and only then ----
{
  const scene=new THREE.Scene(),wall=new THREE.Mesh(new THREE.BoxGeometry(1,1,1),new THREE.MeshStandardMaterial()),rug=new THREE.Mesh(new THREE.PlaneGeometry(1,1),new THREE.MeshStandardMaterial());
  wall.castShadow=true;scene.add(wall,rug);scene.updateMatrixWorld();
  const word=()=>{scene.updateMatrixWorld();return drawnState(scene);},was=word();
  assert.equal(word(),was,'nothing moved');
  rug.position.x=3;assert.equal(word(),was,'a rug casts no shadow');
  wall.position.x=.01;const moved=word();assert.notEqual(moved,was,'a piece moved a centimetre');
  wall.visible=false;assert.notEqual(word(),moved,'a piece hidden');wall.visible=true;assert.equal(word(),moved,'and back');
  wall.material.clippingPlanes=[new THREE.Plane(new THREE.Vector3(0,-1,0),2)];const cut=word();assert.notEqual(cut,moved,'the building cut open');
  wall.material.clippingPlanes[0].constant=1;assert.notEqual(word(),cut);
  const sun=new THREE.DirectionalLight();sun.castShadow=true;const s=sunState(sun);sun.position.x+=.1;assert.notEqual(sunState(sun),s,'the sun study');
}

// ---- outside, the near plane follows the camera away from the building, and comes back ----
{
  const camera=new THREE.PerspectiveCamera(50,1,.05,6000),ball={c:new THREE.Vector3(),r:20};
  camera.position.set(0,0,10);nearFollows(camera,ball);assert.equal(camera.near,.05,'inside the building, as it was');
  camera.position.set(0,0,60);nearFollows(camera,ball);assert.ok(camera.near>.5&&camera.near<40*.05,`outside: ${camera.near}`);
  camera.position.set(0,0,5000);nearFollows(camera,ball);assert.ok(camera.near<=4);
  camera.position.set(0,0,10);nearFollows(camera,ball);assert.equal(camera.near,.05,'and back');
  camera.near=.3;camera.position.set(0,0,20.5);nearFollows(camera,ball);assert.equal(camera.near,.3,'a near plane the page set itself is its floor');
  nearFollows(camera,{c:new THREE.Vector3(NaN,0,0),r:1});assert.equal(camera.near,.3);
}

// ---- the ground is one plane in cells, so its depth holds under the street ----
assert.ok(guestGround(2476).geometry.parameters.widthSegments>=60&&guestGround(60).geometry.parameters.widthSegments===2);

// ---- the lens a room is chosen for is the lens it is then seen through ----
for(const viewport of[{width:390,height:844,right:0,top:110,bottom:150},{width:1440,height:900,right:360,top:70,bottom:0}]){
  const camera=new THREE.PerspectiveCamera(52,viewport.width/viewport.height,.05,6000),orbit={target:new THREE.Vector3(),update(){},maxDistance:0,minDistance:0},{aspect,lens}=interiorPicture(camera,viewport);
  fitGuestCamera(box(0,0,0,5,3,5),'interior',camera,orbit,viewport,0);
  const free=Math.max(viewport.height*.4,viewport.height-viewport.top-viewport.bottom),high=Math.tan(camera.fov*Math.PI/360)*free/viewport.height;
  assert.ok(Math.abs(Math.tan(lens*Math.PI/360)-high)<1e-9);assert.ok(Math.abs(aspect-(viewport.width-viewport.right)/free)<1e-9);
}

// ---- roofs: no two finishes at one height ----
{
  const decks=[{rect:[0,0,60,40],metal:false},{rect:[0,0,40,40],metal:true},{rect:[40,0,20,10],metal:false}],laid=apart(decks);
  const area=r=>r[2]*r[3],over=(a,b)=>Math.max(0,Math.min(a[0]+a[2],b[0]+b[2])-Math.max(a[0],b[0]))*Math.max(0,Math.min(a[1]+a[3],b[1]+b[3])-Math.max(a[1],b[1]));
  laid.forEach((p,i)=>laid.slice(i+1).forEach(q=>assert.equal(over(p.rect,q.rect),0)));
  assert.equal(laid.reduce((n,p)=>n+area(p.rect),0),2400,'the whole roof is covered, once');assert.equal(laid[0].metal,true,'mostly sheeted: sheeted');
  assert.deepEqual(apart([{rect:[0,0,5,5],metal:false},{rect:[5,0,5,5],metal:true}]).map(p=>p.metal),[false,true],'side by side, each keeps its own');
  const partly=apart([{rect:[0,0,10,10]},{rect:[8,8,6,6]}]);assert.equal(Math.round(partly.reduce((n,p)=>n+area(p.rect),0)),132);
}
console.log('PASS moving light: grid, lamps, rooms, shadows, near plane, ground, lens, roofs');
