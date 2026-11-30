// «ألبوم صور واقعية» (owner 2026-11-30): the six views a 3D viewer sets by itself
// for an album, each drawn once and the owner's camera put back (ui/photoreal.mjs
// sends them to acs_photoreal.py). The order is the server's (ALBUM_VIEWS): the
// first view is the reference of the other five.
//
//   front     the front at eye level (1.65 m), the whole facade
//   rear      the rear and garden side, a little above eye level
//   pool      over the pool towards the building; without a pool the side court
//   aerial    a three-quarter view from above, the roof shown
//   living    inside the main living space (صالة / مجلس), as the viewer's interior view
//   entrance  the entrance from the street at eye level, as the viewer's street view
//
// A viewer exposes them on its container with attachAlbumViews():
//   container.acsViews.list()                  the six {name,label}
//   container.acsViews.still(name,ratio,read)  sets that view, draws it once at ratio
//     through the viewer's own container.acsStill, then puts the camera, the
//     visibility and the lights back exactly as the owner left them (one task:
//     nothing moves on screen).
import * as THREE from 'three';
import {frameBounds} from '../render/frame-bounds.mjs';

export const ALBUM_VIEWS=[['front','الواجهة الأمامية'],['rear','الجهة الخلفية والحديقة'],['pool','المسبح والفناء'],
  ['aerial','منظر جوي'],['living','الصالة والمجلس'],['entrance','المدخل من الشارع']];
const NO_POOL='الفناء الجانبي';
const EYE=1.65;
const LIVING=/living|majlis|majles|salon|lounge|family|hall|صالة|مجلس|معيشة|جلوس/i;

const boxOf=items=>{const box=new THREE.Box3();for(const b of items)box.union(b);return box;};

// The main living space: on the lowest storey, a room named for living, else the
// largest room there.
export function livingRoom(rooms){
  const usable=(rooms||[]).filter(r=>r?.box&&!r.box.isEmpty());if(!usable.length)return null;
  const lowest=Math.min(...usable.map(r=>Number.isFinite(r.level)?r.level:0));
  const here=usable.filter(r=>(Number.isFinite(r.level)?r.level:0)===lowest);
  const area=r=>{const s=r.box.getSize(new THREE.Vector3());return s.x*s.z;};
  const named=here.filter(r=>LIVING.test(String(r.name||''))).sort((a,b)=>area(b)-area(a));
  return named[0]||here.sort((a,b)=>area(b)-area(a))[0];
}

// The camera of each view. scene: {built (Box3, the building), front (horizontal
// unit vector to the entrance side), ground (y), pools [Box3], rooms [{box,name,
// level}], obstacles [{level,box}], door (Box3 of the entrance door or null),
// inside ({position,direction} of a camera the designer put inside, or null),
// fov (the viewer's exterior lens)}; aspect: the canvas's.
export function albumCameras(scene,aspect){
  const built=scene.built.clone(),front=scene.front.clone().setY(0).normalize(),up=new THREE.Vector3(0,1,0);
  const side=new THREE.Vector3(front.z,0,-front.x),fov=scene.fov||43,ground=Number.isFinite(scene.ground)?scene.ground:built.min.y;
  const along=(a,b,d)=>new THREE.Vector3().addScaledVector(front,a).addScaledVector(side,b).addScaledVector(up,d).normalize();
  const center=built.getCenter(new THREE.Vector3()),eye=center.clone().setY(ground+EYE);
  const out=[];const add=(name,label,{position,target},lens=fov,lamp=null)=>out.push({name,label,position,target,fov:lens,lamp});
  // The front at eye level, the whole facade.
  add('front',ALBUM_VIEWS[0][1],frameBounds(built,along(1,.12,0),fov,aspect,1.1,eye));
  // The rear and garden, a little raised to see over a boundary wall.
  add('rear',ALBUM_VIEWS[1][1],frameBounds(built,along(-1,-.45,.16),fov,aspect,1.1));
  // Over the pool towards the building, else the side court.
  const pools=(scene.pools||[]).filter(b=>b&&!b.isEmpty());
  if(pools.length){
    const pool=boxOf(pools),middle=pool.getCenter(new THREE.Vector3()),away=middle.clone().sub(center).setY(0);
    if(away.lengthSq()<1e-4)away.copy(side);away.normalize();
    const target=middle.clone().lerp(center,.4).setY(ground+1.2),box=pool.clone().expandByScalar(1.5).union(built);
    add('pool',ALBUM_VIEWS[2][1],frameBounds(box,away.addScaledVector(up,.32).normalize(),fov,aspect,1.02,target));
  }else add('pool',NO_POOL,frameBounds(built,along(-.25,1,.3),fov,aspect,1.1));
  // From above, three-quarters, with the plot's pools.
  add('aerial',ALBUM_VIEWS[3][1],frameBounds(pools.length?boxOf([built,...pools]):built,along(.72,.62,1.05),fov,aspect,1.08));
  // Inside the main living space (the viewer's interior view: a corner clear of furniture, a wide lens).
  const room=livingRoom(scene.rooms);
  if(room){
    const r=room.box,rs=r.getSize(new THREE.Vector3()),target=r.getCenter(new THREE.Vector3());target.y=r.min.y+Math.min(1.45,Math.max(.2,rs.y*.5));
    const height=r.min.y+Math.min(1.6,Math.max(.25,rs.y*.6)),inside=(scene.obstacles||[]).filter(o=>o.level===room.level&&o.box.intersectsBox(r));
    let best=null;
    for(const [fx,fz]of [[.16,.16],[.84,.16],[.16,.84],[.84,.84],[.5,.16],[.5,.84],[.16,.5],[.84,.5]]){
      const spot=new THREE.Vector3(r.min.x+rs.x*fx,height,r.min.z+rs.z*fz),clear=inside.reduce((n,o)=>Math.min(n,o.box.distanceToPoint(spot)),Infinity);
      if(!best||clear>best.clear+.05)best={spot,clear,fx,fz};
    }
    target.x=r.min.x+rs.x*(1-best.fx*.6-.2);target.z=r.min.z+rs.z*(1-best.fz*.6-.2);
    const middle=r.getCenter(new THREE.Vector3());
    add('living',ALBUM_VIEWS[4][1],{position:best.spot,target},64,{position:new THREE.Vector3(middle.x,r.min.y+rs.y*.82,middle.z),intensity:1.6*rs.y*rs.y+.12*rs.x*rs.z});
  }else if(scene.inside){
    const reach=Math.max(3,Math.min(12,built.getSize(new THREE.Vector3()).length()*.3));
    add('living',ALBUM_VIEWS[4][1],{position:scene.inside.position.clone(),target:scene.inside.position.clone().addScaledVector(scene.inside.direction.clone().normalize(),reach)},64);
  }else{
    // No room is known: across the ground floor from a corner, at eye level.
    const b=built,s=b.getSize(new THREE.Vector3());
    add('living',ALBUM_VIEWS[4][1],{position:new THREE.Vector3(b.min.x+s.x*.18,ground+1.6,b.min.z+s.z*.18),target:new THREE.Vector3(b.max.x-s.x*.2,ground+1.4,b.max.z-s.z*.2)},64);
  }
  // The entrance from the street at eye level (the viewer's street view), closer on the door when it is known.
  if(scene.door&&!scene.door.isEmpty()){
    // The door with 3.2 m either side of it, from the ground to 2 m above it.
    const door=scene.door,c=door.getCenter(new THREE.Vector3()),box=new THREE.Box3();
    for(const across of [-3.2,3.2])for(const depth of [-.5,.5])for(const y of [ground,Math.max(door.max.y+2,ground+4)])
      box.expandByPoint(new THREE.Vector3(c.x,y,c.z).addScaledVector(side,across).addScaledVector(front,depth));
    add('entrance',ALBUM_VIEWS[5][1],frameBounds(box,along(1,.3,0),fov,aspect,1.15,c.clone().setY(ground+EYE)));
  }else add('entrance',ALBUM_VIEWS[5][1],frameBounds(built,along(1,.42,0),fov,aspect,1.12,eye));
  return out;
}

// container.acsViews for a viewer: scene() gives albumCameras' input as the viewer
// stands; prepare(view) shows what the view needs (the whole building, the room
// lamp) and returns what puts the owner's state back; render() draws the view as
// it was.
export function attachAlbumViews(container,{camera,scene,prepare=null,render}){
  const still=container.acsStill;
  const views=()=>albumCameras(scene(),camera.aspect||1);
  container.acsViews={
    list:()=>views().map(({name,label})=>({name,label})),
    still(name,ratio,read){
      if(typeof still!=='function'||container.acsStill!==still)return null;     // the viewer has gone
      const view=views().find(v=>v.name===name);if(!view)return null;
      const kept={position:camera.position.clone(),quaternion:camera.quaternion.clone(),fov:camera.fov};
      const undo=prepare?.(view);
      try{
        camera.position.copy(view.position);camera.fov=view.fov;camera.updateProjectionMatrix();camera.lookAt(view.target);camera.updateMatrixWorld();
        return still(ratio,read);
      }finally{
        camera.position.copy(kept.position);camera.quaternion.copy(kept.quaternion);camera.fov=kept.fov;camera.updateProjectionMatrix();camera.updateMatrixWorld();
        undo?.();render();
      }
    }};
  return container.acsViews;
}
