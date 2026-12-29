// «ألبوم صور واقعية» (owner 2026-11-30): the six views a 3D viewer sets by itself
// for an album, each drawn once and the owner's camera put back (ui/photoreal.mjs
// sends them to acs_photoreal.py). The order is the server's (ALBUM_VIEWS): the
// first view is the reference of the other five.
//
//   front     the main facade from a three-quarter view a little raised, framed on
//             the building (live 2026-11-30: at eye level it was about half sand
//             and nearly the same picture as the entrance)
//   rear      the rear and garden side, a little above eye level
//   pool      over the pool towards the building; without a pool the side court
//   aerial    a three-quarter view from above, the roof shown
//   living    inside the main living space (صالة / مجلس), as the viewer's interior view
//   entrance  closer, from eye level, on the entrance door (else the gate, else the
//             middle of the entrance side) up to the roof, as the viewer's street view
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
const LIVING=/living|majlis|majles|salon|lounge|family|صالة|مجلس|معيشة|جلوس/i;
const SERVICE=/corridor|entrance|circulation|stair|bath|toilet|garage|parking|ممر|مدخل|درج|حمام|مياه|مواقف/i;

const boxOf=items=>{const box=new THREE.Box3();for(const b of items)box.union(b);return box;};

// The main living space: on the lowest storey, a room named for living, else the
// largest room there. Prefer above-ground rooms to a basement garage.
export function livingRoom(rooms){
  const usable=(rooms||[]).filter(r=>r?.box&&!r.box.isEmpty());if(!usable.length)return null;
  const levels=usable.map(r=>Number.isFinite(r.level)?r.level:0);
  const lowest=levels.some(n=>n>=0)?Math.min(...levels.filter(n=>n>=0)):Math.min(...levels);
  const here=usable.filter(r=>(Number.isFinite(r.level)?r.level:0)===lowest);
  const area=r=>{const s=r.box.getSize(new THREE.Vector3());return s.x*s.z;};
  const rank=r=>SERVICE.test(r.name)?0:LIVING.test(r.name)?3:/hall/i.test(r.name)?2:1;
  return here.sort((a,b)=>rank(b)-rank(a)||area(b)-area(a))[0];
}

// frameBounds keeps its target in the middle of the frame, so a raised three-quarter
// view of a wide building left bands of sand and sky around it. For the same
// direction this puts the camera where the box's corners just fill the frame
// (within 1/margin of its edges) along the tighter side, in the middle across, and
// with less ground than sky under a wide building on a tall frame (a phone): each
// side of the frustum is a plane through the camera, so the position across, up
// and back is solved directly from the corners.
export function fillFrame(box,direction,fov,aspect,margin=1.06){
  const f=direction.clone().normalize(),r=new THREE.Vector3(0,1,0).cross(f).normalize(),u=f.clone().cross(r).normalize();
  const kv=Math.tan(THREE.MathUtils.degToRad(fov/2))/margin,kh=kv*Math.max(aspect,.1);
  let A=-Infinity,B=-Infinity,C=-Infinity,D=-Infinity;
  for(const x of [box.min.x,box.max.x])for(const y of [box.min.y,box.max.y])for(const z of [box.min.z,box.max.z]){
    const p=new THREE.Vector3(x,y,z),pr=p.dot(r),pu=p.dot(u),pf=p.dot(f);
    A=Math.max(A,pr+kh*pf);B=Math.max(B,kh*pf-pr);C=Math.max(C,pu+kv*pf);D=Math.max(D,kv*pf-pu);
  }
  // Up: between the lowest camera that keeps the top in and the highest that keeps the bottom in, 0.8 of the way up.
  const back=Math.max((A+B)/(2*kh),(C+D)/(2*kv)),low=C-kv*back,high=kv*back-D;
  const position=new THREE.Vector3().addScaledVector(r,(A-B)/2).addScaledVector(u,low+.8*(high-low)).addScaledVector(f,back);
  return {position,target:position.clone().addScaledVector(f,box.getCenter(new THREE.Vector3()).dot(f)-back)};
}

// A standing view (final audit FA-8): a level look at eye height keeps its target in the
// middle of the frame, so a building three storeys tall had its roof cut or half the frame
// was ground. The camera stays at eye height, on the side `toward` names, and looks up at
// the middle of the box just enough for the whole box to fill the frame (within 1/margin):
// the upward tilt is solved for the eye height by halving.
export function eyeLevelFrame(box,toward,fov,aspect,eye,margin=1.12){
  const level=toward.clone().setY(0).normalize(),target=box.getCenter(new THREE.Vector3()),up=new THREE.Vector3(0,1,0);
  let low=-1,high=4,view=frameBounds(box,level,fov,aspect,margin,target);
  for(let step=0;step<48;step++){
    const tilt=(low+high)/2;view=frameBounds(box,level.clone().addScaledVector(up,-tilt).normalize(),fov,aspect,margin,target);
    if(view.position.y>eye)low=tilt;else high=tilt;
  }
  return view;
}

// The camera of each view. scene: {built (Box3, the building), front (horizontal
// unit vector to the entrance side), ground (y), pools [Box3], rooms [{box,name,
// level}], obstacles [{level,box}], door (Box3 of the entrance door or null), gate
// (Box3 of the plot's entrance gate or null),
// inside ({position,direction} of a camera the designer put inside, or null),
// fov (the viewer's exterior lens)}; aspect: the canvas's.
export function albumCameras(scene,aspect){
  const built=scene.built.clone(),front=scene.front.clone().setY(0).normalize(),up=new THREE.Vector3(0,1,0);
  const side=new THREE.Vector3(front.z,0,-front.x),fov=scene.fov||43,ground=Number.isFinite(scene.ground)?scene.ground:built.min.y;
  const along=(a,b,d)=>new THREE.Vector3().addScaledVector(front,a).addScaledVector(side,b).addScaledVector(up,d).normalize();
  const center=built.getCenter(new THREE.Vector3());
  const out=[];const add=(name,label,{position,target},lens=fov,lamp=null)=>out.push({name,label,position,target,fov:lens,lamp});
  // The main facade, three-quarters and a little raised (about 15°), framed on the
  // building itself: little sand below it, and never the entrance's eye-level shot.
  add('front',ALBUM_VIEWS[0][1],fillFrame(built,along(1,.62,.28),fov,aspect,1.06));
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
  // From above, three-quarters, with the plot's pools, from the front's other corner
  // (live QA 2026-12-02: from the same corner it was nearly the front view again).
  add('aerial',ALBUM_VIEWS[3][1],frameBounds(pools.length?boxOf([built,...pools]):built,along(.62,-.75,1.05),fov,aspect,1.08));
  // Inside the main living space (the viewer's interior view: a corner clear of furniture, a wide lens).
  const room=livingRoom(scene.rooms);
  if(room){
    const r=room.box,rs=r.getSize(new THREE.Vector3()),target=r.getCenter(new THREE.Vector3());
    const height=r.min.y+Math.min(1.6,Math.max(.25,rs.y*.6)),inside=(scene.obstacles||[]).filter(o=>o.level===room.level&&o.box.intersectsBox(r));
    // A camera floating above a low chair is clear at eye height but the
    // viewer cannot stand there. Check the same floor footprint as the walk.
    // Prefer a diagonal with space at the lens over an empty patch of wall.
    let best=null;
    for(const [fx,fz]of [[.16,.16],[.84,.16],[.16,.84],[.84,.84],[.5,.16],[.5,.84],[.16,.5],[.84,.5],
      [.3,.3],[.7,.3],[.3,.7],[.7,.7],[.5,.3],[.5,.7],[.3,.5],[.7,.5]]){
      const spot=new THREE.Vector3(r.min.x+rs.x*fx,height,r.min.z+rs.z*fz);
      let clear=Infinity,eye=Infinity;
      for(const {box:b}of inside){
        eye=Math.min(eye,b.distanceToPoint(spot));
        if(b.max.y<=r.min.y+.3||b.min.y>=height+.15)continue;
        clear=Math.min(clear,Math.max(b.min.x-spot.x,spot.x-b.max.x,b.min.z-spot.z,spot.z-b.max.z,0));
      }
      const score=(eye>.25?4:0)+(clear>.28?2:0)+Math.min(clear,.6)+Math.min(eye,.6)+Math.hypot(.5-fx,.5-fz);
      if(!best||score>best.score)best={spot,score,fx,fz};
    }
    target.x=r.min.x+rs.x*(1-best.fx*.6-.2);target.z=r.min.z+rs.z*(1-best.fz*.6-.2);
    target.y=r.min.y+Math.min(1.15,Math.max(.2,rs.y*.4));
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
  // The entrance from the street at eye level (the viewer's street view), close on
  // the entrance door, else the plot's gate, else the middle of the entrance side.
  // A tall frame (a phone) takes less of the width, so the door stays large.
  // Final audit FA-8: from the ground to the top of the building (the roof was cut at
  // 2 m above the door), looking up from eye height (half the frame was ground).
  const entry=[scene.door,scene.gate].find(b=>b&&!b.isEmpty()),narrow=Math.min(1,Math.max(.6,aspect));
  const top=Math.max(built.max.y,ground+4);
  if(entry){
    // The door (or gate) with 3.2 m either side of it, from the ground to the top.
    const c=entry.getCenter(new THREE.Vector3()),box=new THREE.Box3();
    for(const across of [-3.2*narrow,3.2*narrow])for(const depth of [-.5,.5])for(const y of [ground,Math.max(entry.max.y+2,top)])
      box.expandByPoint(new THREE.Vector3(c.x,y,c.z).addScaledVector(side,across).addScaledVector(front,depth));
    add('entrance',ALBUM_VIEWS[5][1],eyeLevelFrame(box,along(1,.3,0),fov,aspect,ground+EYE,1.15));
  }else{
    // At most 12 m of the entrance side around its middle, from the ground to the top.
    const size=built.getSize(new THREE.Vector3()),reach=(v,u)=>Math.abs(v.x*u.x)+Math.abs(v.z*u.z);
    const face=center.clone().addScaledVector(front,reach(size,front)/2),half=Math.min(6*narrow,reach(size,side)/2),box=new THREE.Box3();
    for(const across of [-half,half])for(const depth of [-.5,.5])for(const y of [ground,top])
      box.expandByPoint(face.clone().setY(y).addScaledVector(side,across).addScaledVector(front,depth));
    add('entrance',ALBUM_VIEWS[5][1],eyeLevelFrame(box,along(1,.3,0),fov,aspect,ground+EYE,1.12));
  }
  return out;
}

// container.acsViews for a viewer: scene() gives albumCameras' input as the viewer
// stands; prepare(view) shows what the view needs (the whole building, the room
// lamp) and returns what puts the owner's state back; render() draws the view as
// it was.
// The street side as the album's front (live QA 2026-12-02: «الواجهة الأمامية» showed
// the rear of a villa whose street is north): the first street the site states, in
// the model's axes (plan x east, z south), or the side a street mesh lies on, from
// the building's centre; null when neither says.
const STREET_SIDES={N:[0,-1],S:[0,1],E:[1,0],W:[-1,0]};
export function streetFront({streets=null,street=null,built=null}={}){
  const side=(Array.isArray(streets)?streets:[]).find(s=>Object.hasOwn(STREET_SIDES,s));
  if(side)return new THREE.Vector3(STREET_SIDES[side][0],0,STREET_SIDES[side][1]);
  if(!street||street.isEmpty?.()||!built||built.isEmpty?.())return null;
  const away=street.getCenter(new THREE.Vector3()).sub(built.getCenter(new THREE.Vector3())).setY(0);
  if(away.lengthSq()<1e-6)return null;
  return Math.abs(away.x)>Math.abs(away.z)?new THREE.Vector3(Math.sign(away.x),0,0):new THREE.Vector3(0,0,Math.sign(away.z));
}
// An illustrative layer for a saved local shot only. Do not infer screens
// from room names, ids or captions, or re-close an opening at the plot edge.
export function localBarriers(site,maxSpan){
  const {w,d,ground_level_m:y,features}=site||{};
  if(!Array.isArray(features)||features.length>2048||!Number.isFinite(y)||y< -3||y>0||
     ![w,d].every(n=>Number.isFinite(n)&&n>0&&n<=maxSpan))return [];
  const rows=[];
  for(const f of features){
    if(!Array.isArray(f?.rect)||f.rect.length!==4||!f.rect.every(Number.isFinite)||
       f.edge!=null||f.span!=null||f.open||f.closed===false||f.openings?.length||
       [f.base_m,f.level_m,f.elevation,f.elevation_m,f.rotation,f.angle].some(a=>a!=null))continue;
    const [x,z,a,b]=f.rect,h=f.h??f.height_m;
    if(!Number.isFinite(h)||h<=0||h>6||f.height_m!=null&&f.height_m!==h||
       x<0||z<0||a<=0||b<=0||x+a>w+1e-6||z+b>d+1e-6)continue;
    const own=[f.kind,f.role,f.type,f.use].find(v=>typeof v==='string'&&v.trim());
    const k=own?.trim().toLowerCase().replace(/[ _-]+/g,' ')||'';
    if(!k||/(^| )(perimeter|boundary|open|opening|curtain|retaining)( |$)/.test(k)||
       /مفتوح|محيطي|استنادي/.test(k))continue;
    const door=/(^| )(gate|door)$|^(ال)?(باب|بوابة)( |$)/.test(k);
    const wall=/(^| )wall$|^(ال)?(جدار|حائط|سور)( |$)/.test(k);
    const fence=/(^| )(fence|screen|barrier|partition)$|^(ال)?(ساتر|سياج|حاجز|حاجب)( |$)/.test(k);
    if(!wall&&!fence&&!door)continue;
    if((door||site.boundary_wall||site.boundary_wall_h)&&Math.min(x,z,w-x-a,d-z-b)<.001)continue;
    // A fence is not evidence of opacity. Tint it without closing the view.
    const translucent=fence||f.transparent||f.opaque===false||/glass|wire|mesh|slat|زجاج|شبك/.test(k);
    rows.push({x:x+a/2,y:y+h/2,z:z+b/2,a,h,b,style:translucent?'screen':door?'door':'wall'});
    if(rows.length>128)return [];
  }
  return rows;
}

export function withLocalBarriers(scene,rows,draw){
  if(!rows?.length)return draw();
  const layer=new THREE.Group(),box=new THREE.BoxGeometry(),materials=new Map();
  layer.name='ACS_LOCAL_BARRIERS';layer.userData.presentation_context=true;
  try{
    for(const {x,y,z,a,h,b,style} of rows){
      if(!materials.has(style)){
        const tint=style==='screen';
        materials.set(style,new THREE.MeshStandardMaterial({
          color:tint?0x638b8d:style==='door'?0x75503b:0xe0cfb3,roughness:.88,
          transparent:tint,opacity:tint ? .42 : 1,depthWrite:!tint}));
      }
      const mesh=new THREE.Mesh(box,materials.get(style));
      mesh.position.set(x,y,z);mesh.scale.set(a,h,b);layer.add(mesh);
    }
    scene.add(layer);
    return draw();
  }finally{
    scene.remove(layer);box.dispose();
    for(const material of materials.values())material.dispose();
  }
}

// Locally preview the model's camera/target pairs in metres (Y up). Do not
// append them to ALBUM_VIEWS: its six slots are also the service contract.
export function savedCameras(saved,{built,ground=0},aspect=1){
  if(!Array.isArray(saved?.views)||!built||built.isEmpty())return [];
  const {w,d}=saved.site||{};
  if(![w,d].every(n=>Number.isFinite(n)&&n>0))return [];
  const extent=Math.hypot(w,d,built.max.y-ground);
  const valid=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite);
  const result=[];
  for(const [i,row] of saved.views.slice(0,12).entries()){
    if(!valid(row?.camera)||!valid(row?.target))continue;
    const position=new THREE.Vector3(...row.camera),target=new THREE.Vector3(...row.target);
    if(position.y<ground||target.x<0||target.x>w||target.z<0||target.z>d||
      target.y<ground||target.y>built.max.y)continue;
    const distance=position.distanceTo(target);
    if(distance<.1||distance>extent*5)continue;
    // Keep both saved points. Only widen the lens of a high, near-vertical
    // overview so the parcel is not cropped by a narrow phone viewport.
    let fov=43;
    if(position.y>built.max.y && (position.y-target.y)/distance>.9 && aspect>0){
      const rotation=new THREE.Matrix4().lookAt(position,target,new THREE.Vector3(0,1,0)).transpose();
      let slope=0;
      for(const x of [0,w])for(const z of [0,d])for(const y of [ground,built.max.y]){
        const v=new THREE.Vector3(x,y,z).sub(position).applyMatrix4(rotation);
        if(v.z<-.05)slope=Math.max(slope,Math.abs(v.y/v.z),Math.abs(v.x/v.z)/aspect);
      }
      fov=THREE.MathUtils.clamp(2*THREE.MathUtils.radToDeg(Math.atan(slope*1.08)),43,110);
    }
    const name='saved-'+i,label=typeof row.name==='string'?row.name.trim().slice(0,64):'';
    result.push({name,label:label||'المشهد '+(i+1),position,target,fov});
  }
  return result;
}

export function attachAlbumViews(container,{camera,scene,prepare=null,render,saved=null}){
  const still=container.acsStill;
  const views=()=>saved?savedCameras(saved,scene(),camera.aspect||1):albumCameras(scene(),camera.aspect||1);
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
