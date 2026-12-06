// The visitor's views that launch test round 3 found wanting (Node only: no browser).
// L3-11: «جولة تلقائية» hugged the roof parapet. Its frame now keeps the whole building in the
//        picture all the way round, on a phone and on a desktop.
// L3-20: the entrance porch was a planter close up. It is now seen as it is approached, from
//        outside beyond its open side, facing its door.
// L3-20: lamp pools near a wall showed through the wall as half-discs on the night facade. Each
//        pool now stays on its own room's floor.
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {fitGuestCamera,guestFocus} from '../../public/app/render/guest-presentation.mjs';
import {apartmentSample} from '../../public/app/core/local-apartment.mjs';
import {stageBuilding,seedOf} from '../../public/app/render/staging-plan.mjs';
import {createStaging} from '../../public/app/render/staging.mjs';

// ---------------------------------------------------------------- the auto tour (L3-11) ----
// the sample apartment block, a villa, a cold store, and a slim tower (long on one side, tall)
const samples={apartment:[-.1,-.15,-.1,20.1,11.2,25.1],villa:[-.1,-.15,-.1,16.1,7.6,22.1],warehouse:[-1.75,-.15,-1.75,121.75,13.2,81.75],tower:[0,-.15,0,10,40,30]};
const viewports={phone:{width:393,height:852,right:0,top:87,bottom:76},desktop:{width:1440,height:900,right:360,top:70,bottom:0}};
for(const[name,bounds]of Object.entries(samples)){
  const box=new THREE.Box3(new THREE.Vector3(...bounds.slice(0,3)),new THREE.Vector3(...bounds.slice(3)));
  const centre=box.getCenter(new THREE.Vector3());
  for(const[device,viewport]of Object.entries(viewports)){
    const camera=new THREE.PerspectiveCamera(52,viewport.width/viewport.height,.05,2000);
    const orbit={target:new THREE.Vector3(),update(){camera.lookAt(this.target);camera.updateMatrixWorld();}};
    fitGuestCamera(box,'tour',camera,orbit,viewport,-.1);
    assert.ok(orbit.target.distanceTo(centre)<.01,`${name}, ${device}: the tour turns about the building's middle`);
    const offset=camera.position.clone().sub(orbit.target),up=new THREE.Vector3(0,1,0);
    // a three-quarter view from above the roof, well back from it: not beside the parapet
    assert.ok(camera.position.y>box.max.y+2,`${name}, ${device}: the tour looks down on the roof (eye ${camera.position.y.toFixed(1)} m)`);
    assert.ok(offset.length()>box.getBoundingSphere(new THREE.Sphere()).radius*1.8,`${name}, ${device}: the tour stands well back (${offset.length().toFixed(1)} m)`);
    let narrowest=1;
    // the camera as OrbitControls turns it, every 5 degrees of the way round
    for(let k=0;k<72;k++){
      camera.position.copy(orbit.target).add(offset.clone().applyAxisAngle(up,k*Math.PI/36));orbit.update();
      const xs=[],ys=[];
      for(const x of [box.min.x,box.max.x])for(const y of [box.min.y,box.max.y])for(const z of [box.min.z,box.max.z]){
        const p=new THREE.Vector3(x,y,z).project(camera),px=(p.x+1)*viewport.width/2,py=(1-p.y)*viewport.height/2;
        assert.ok(p.z<1&&px>=-.5&&px<=viewport.width-viewport.right+.5&&py>=viewport.top-.5&&py<=viewport.height-viewport.bottom+.5,
          `${name}, ${device}, ${k*5}°: the whole building stays in the picture (corner at ${px.toFixed(0)}, ${py.toFixed(0)})`);
        xs.push(px);ys.push(py);
      }
      narrowest=Math.min(narrowest,Math.max((Math.max(...xs)-Math.min(...xs))/(viewport.width-viewport.right),
        (Math.max(...ys)-Math.min(...ys))/(viewport.height-viewport.top-viewport.bottom)));
    }
    // and the building is not a speck: it fills a good part of the picture all the way round
    assert.ok(narrowest>.45,`${name}, ${device}: the building fills the picture (${narrowest.toFixed(2)})`);
  }
}
console.log('PASS auto tour: the whole building in the picture all the way round, phone and desktop');

// -------------------------------------------------------------------- the porch (L3-20) ----
const building=apartmentSample();
const level=building.levels.find(l=>l.index===0),porch=building.floors[level.template].rooms.find(r=>r.role==='porch');
assert.ok(porch,'the sample apartment has an entrance porch');
const plan=stageBuilding(building),staging=createStaging(plan,{seed:seedOf(building?.meta?.name||'')});
assert.ok(plan.rooms.some(r=>r.room.roomId===porch.id&&r.items.length),'the porch is dressed (its planters stand in the way)');
// as the visitor's view asks: no standing inside a piece of staged furniture
const blocked=(x,z,floor)=>staging.colliders.some(c=>(!floor||c.floor===floor)&&x>c.minX-.3&&x<c.maxX+.3&&z>c.minZ-.3&&z<c.maxZ+.3);
const furniture=floor=>staging.colliders.filter(c=>c.floor===floor);
const view=guestFocus(new THREE.Group(),building,'interior',false,{floor:'F0',room:porch.id,blocked,furniture});
assert.ok(view?.position&&view.target,'the porch has a view');
assert.equal(view.source,'F0|'+porch.id);
const [x,z,w,d]=porch.rect,door=porch.doors.find(o=>Number.isFinite(o.offset));
const at={N:[x+door.offset,z],S:[x+door.offset,z+d],W:[x,z+door.offset],E:[x+w,z+door.offset]}[door.edge];
const out={N:[0,1],S:[0,-1],W:[1,0],E:[-1,0]}[door.edge],across=/^[NS]$/.test(door.edge)?d:w;
const eye=[view.position.x,view.position.z];
const inside=eye[0]>x&&eye[0]<x+w&&eye[1]>z&&eye[1]<z+d;
assert.equal(inside,false,`the eye stands outside the porch, not in it (eye ${eye.map(v=>v.toFixed(2))}, porch ${porch.rect})`);
const beyond=(eye[0]-at[0])*out[0]+(eye[1]-at[1])*out[1];
assert.ok(beyond>=across+2,`the eye stands a few steps beyond the porch's open side (${beyond.toFixed(2)} m from the door)`);
assert.ok(Math.hypot(view.target.x-at[0],view.target.z-at[1])<.3,'it looks at the porch\'s door into the building');
const look=new THREE.Vector3().subVectors(view.target,view.position).normalize();
assert.ok(look.x*-out[0]+look.z*-out[1]>.9,'facing the door, not along the porch');
// nothing staged stands between the eye and the door
const length=Math.hypot(at[0]-eye[0],at[1]-eye[1]);
for(let t=.15;t<length-.45;t+=.15)assert.equal(blocked(eye[0]+(at[0]-eye[0])*t/length,eye[1]+(at[1]-eye[1])*t/length,'F0'),false,`the way to the door is clear at ${t.toFixed(2)} m`);
// a room with walls is still seen from a step inside its door
const lobby=building.floors[level.template].rooms.find(r=>r.role==='lobby');
const inLobby=guestFocus(new THREE.Group(),building,'interior',false,{floor:'F0',room:lobby.id,blocked,furniture});
const [lx,lz,lw,ld]=lobby.rect;
assert.ok(inLobby.position.x>lx&&inLobby.position.x<lx+lw&&inLobby.position.z>lz&&inLobby.position.z<lz+ld,'a walled room is seen from inside it');
console.log(`PASS porch: seen from ${beyond.toFixed(1)} m beyond its open side, facing its door`);

// ---------------------------------------------- lamp pools stay on their floor (L3-20) ----
// by night the view outside lasts, so a pool through a wall would show on the facade
const rooms=plan.rooms.map(r=>r.room);
let pools=0;
staging.group.traverse(o=>{
  if(!o.isMesh||o.userData.surface!=='pool')return;
  // each pool is a disc of 21 points: its middle, then its rim
  const p=o.geometry.getAttribute('position').array,floor=o.parent?.userData?.floor;
  assert.equal(p.length%(21*3),0,'pools are discs of a middle and 20 rim points');
  for(let k=0;k<p.length;k+=21*3){
    const [cx,cz]=[p[k],p[k+2]],home=rooms.filter(r=>'F'+r.level===floor&&cx>r.x&&cx<r.x+r.w&&cz>r.z&&cz<r.z+r.d);
    assert.ok(home.length,`a lamp pool's middle is on a room's floor (${floor} at ${cx.toFixed(2)}, ${cz.toFixed(2)})`);
    pools++;
    for(let j=k+3;j<k+21*3;j+=3){
      const [px,pz]=[p[j],p[j+2]];
      assert.ok(home.some(r=>px>=r.x-.02&&px<=r.x+r.w+.02&&pz>=r.z-.02&&pz<=r.z+r.d+.02),
        `a pool of lamp light stays on its own room's floor, not through its wall (${floor} at ${px.toFixed(2)}, ${pz.toFixed(2)})`);
    }
  }
});
assert.ok(pools>100,'the sample apartment has lamp pools: '+pools);
staging.dispose();
console.log(`PASS lamp pools: ${pools} pools, each on its own room's floor`);
