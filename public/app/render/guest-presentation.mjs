import * as THREE from 'three';
import {frameBounds} from './frame-bounds.mjs';

// Presentation lives in the scene, outside BUILDING and its GLB/export tree.
// The authored local apartment discloses assumed finishes; every frame below
// is fitted to an actual pane. Imported, incomplete geometry is left alone.
export function apartmentJoinery(model,building){
  const group=new THREE.Group();
  group.name='PQ_GUEST_JOINERY';
  group.userData.presentation_context=true;
  if(building?.meta?.acs_apartment?.schema!=='acs.local-apartment/1')return group;
  const buckets=new Map();
  const origin=new THREE.Vector3(),size=new THREE.Vector3(),pose=new THREE.Matrix4(),identity=new THREE.Quaternion();
  const width=Number(building.site?.w),depth=Number(building.site?.d);
  // Both early drafts (axis at gross boundary) and measured new apartments
  // (exterior face at gross boundary) are valid local presentation anchors.
  const perimeterTolerance=.012+Math.min(.25,Math.max(0,Number(building.wall_t)||.15)/2);
  model.updateMatrixWorld(true);
  model.traverse(node=>{
    if(!node.isMesh)return;
    const [layer,floor]=node.name.split('|');
    const entrance=layer==='DOOR'&&node.material.transparent;
    if(layer!=='WINDOW'&&!entrance)return;
    const box=new THREE.Box3().setFromObject(node);
    box.getCenter(origin);box.getSize(size);
    const alongX=size.x>size.z;
    const span=alongX?size.x:size.z;
    const fixed=alongX?origin.z:origin.x;
    const far=alongX?depth:width;
    // Recessed glazed openings get joinery on the pane. Only perimeter
    // windows and street entrances receive projecting exterior profiles.
    const side=Math.abs(fixed)<=perimeterTolerance?-1:Math.abs(fixed-far)<=perimeterTolerance?1:0;
    function piece(finish,along,y,normal,w,h,d){
      const key=[floor,layer,finish].join('|');
      if(!buckets.has(key))buckets.set(key,[]);
      const position=origin.clone();
      position.y+=y;
      position[alongX?'x':'z']+=along;
      position[alongX?'z':'x']+=side*normal;
      const scale=new THREE.Vector3(alongX?w:d,h,alongX?d:w);
      buckets.get(key).push(pose.compose(position,identity,scale).clone());
    }
    const h=size.y,t=.065;
    for(const sign of [-1,1]){
      piece('bronze',sign*(span-t)/2,0,.015,t,h,.13);
      piece('bronze',0,sign*(h-t)/2,.015,span,t,.13);
    }
    if(span>1.35)piece('bronze',0,0,.015,t,h,.13);
    if(side&&layer==='WINDOW'){
      piece('stone',0,-h/2-.045,.075,span+.24,.09,.34);
      piece('stone',0,h/2+.055,.10,span+.32,.11,.38);
    }
  });
  return finishInstances(group,buckets,{
    bronze:{color:0x584736,metalness:.35,roughness:.44},
    stone:{color:0xd6c4ab,roughness:.84}
  });
}

// An authored dock gate owns the roll-up face. Sheet ribs and guides attach
// to its actual exposed plane, never to an arbitrary position on the shell.
export function warehouseDockFinish(model,building){
  const group=new THREE.Group();group.name='PQ_GUEST_DOCK_FINISH';
  group.userData.presentation_context=true;
  const buckets=new Map(),box=new THREE.Box3(),center=new THREE.Vector3(),size=new THREE.Vector3();
  model.updateMatrixWorld(true);
  for(const gate of model.children){
    const [layer,floor,,part='']=gate.name.split('|');
    if(!gate.isMesh||layer!=='DOOR'||!/^dock\d+_\d+$/.test(part))continue;
    box.setFromObject(gate);box.getCenter(center);box.getSize(size);
    const alongX=size.x>size.z,span=alongX?size.x:size.z;
    const fixed=alongX?center.z:center.x,far=alongX?building.site?.d:building.site?.w;
    const sign=Math.abs(fixed)<.02?-1:Math.abs(fixed-far)<.02?1:0;
    if(!sign||span<.4||size.y<.5)continue;
    function piece(finish,along,y,normal,w,h,d){
      const key=[floor,layer,finish].join('|');
      if(!buckets.has(key))buckets.set(key,[]);
      const m=new THREE.Matrix4().makeScale(alongX?w:d,h,alongX?d:w);
      const pos=center.clone();pos[alongX?'x':'z']+=along;pos.y+=y;pos[alongX?'z':'x']+=sign*normal;
      buckets.get(key).push(m.setPosition(pos));
    }
    const face=(alongX?size.z:size.x)/2;
    piece('shutter',0,0,face+.012,span-.09,size.y-.07,.018);
    const rows=Math.min(16,Math.max(2,Math.round(size.y/.38)));
    for(let i=1;i<rows;i++)piece('seam',0,-size.y/2+size.y*i/rows,face+.029,span-.10,.026,.025);
    for(const side of [-1,1])piece('guide',side*(span-.075)/2,0,face+.037,.075,size.y,.09);
    piece('guide',0,size.y/2+.03,face+.04,span+.08,.08,.12);
  }
  return finishInstances(group,buckets,{
    shutter:{color:0x92a3a5,roughness:.64,metalness:.08},
    seam:{color:0x63767b,roughness:.71,metalness:.10},
    guide:{color:0x3f5255,roughness:.64,metalness:.12}
  });
}
function finishInstances(group,buckets,palette){
  if(!buckets.size)return group;
  const geometry=new THREE.BoxGeometry(1,1,1),finishes={};
  for(const [key,values] of Object.entries(palette))finishes[key]=new THREE.MeshStandardMaterial(values);
  for(const [key,matrices] of buckets){
    const [floor,layer,finish]=key.split('|');
    const mesh=new THREE.InstancedMesh(geometry,finishes[finish],matrices.length);
    mesh.name=group.name+'_'+key;
    Object.assign(mesh.userData,{presentation_context:true,floor,sourceLayer:layer});
    matrices.forEach((m,i)=>mesh.setMatrixAt(i,m));mesh.computeBoundingSphere();
    mesh.castShadow=true;mesh.receiveShadow=true;group.add(mesh);
  }
  for(const mat of Object.values(finishes)){
    if(!group.children.some(mesh=>mesh.material===mat))mat.dispose();
  }
  return group;
}

export function disposeGuestJoinery(group){
  if(!group)return;
  group.removeFromParent();
  const geometries=new Set(),materials=new Set();
  for(const node of group.children){
    geometries.add(node.geometry);materials.add(node.material);node.dispose();
  }
  for(const g of geometries)g.dispose();
  for(const m of materials)m.dispose();
}

// A low-contrast two-metre paving module gives scale without geometry calls.
export function guestPaving(size){
  const n=128,data=new Uint8Array(n*n*4);
  for(let y=0;y<n;y++)for(let x=0;x<n;x++){
    const i=(y*n+x)*4;
    const joint=y%32===0||(x+(Math.floor(y/32)%2)*32)%64===0;
    const grain=(Math.imul(x+1,73856093)^Math.imul(y+1,19349663))>>>28;
    const tone=joint?-24:(grain-7)*.62;
    data[i]=157+tone;data[i+1]=151+tone;data[i+2]=136+tone;data[i+3]=255;
  }
  const tex=new THREE.DataTexture(data,n,n,THREE.RGBAFormat);
  tex.colorSpace=THREE.SRGBColorSpace;tex.wrapS=tex.wrapT=THREE.RepeatWrapping;
  tex.repeat.set(size/2,size/2);tex.generateMipmaps=true;
  tex.minFilter=THREE.LinearMipmapLinearFilter;tex.magFilter=THREE.LinearFilter;
  tex.anisotropy=4;tex.needsUpdate=true;
  tex.userData.acsSurfacePattern='paving';tex.userData.acsSurfaceModuleM=2;
  return tex;
}

export function visibleInGuestCut(name,warehouse){
  const [layer,,room,part='']=name.split('|');
  if(layer==='FLOOR'&&/^ceil\d*$/.test(part))return false;
  // This northwest quarter opens the actual logistics shell for inspection.
  return !(warehouse&&layer==='WALL'&&room==='envelope'&&/^w[NW]s\d+$/.test(part));
}

export function fitGuestCamera(box,mode,camera,orbit,viewport,groundY,streetEdge='N'){
  const {width,height,right,top,bottom}=viewport;
  const availableW=Math.max(width*.28,width-right),availableH=Math.max(height*.4,height-top-bottom);
  // Keep a useful horizontal field of view inside a real room on portrait
  // phones. Exterior presets restore the lens used before entering the room.
  if(mode==='interior'){
    camera.userData.guestBaseFov??=camera.fov;
    const interiorFov=2*Math.atan(Math.tan(THREE.MathUtils.degToRad(49/2))*height/availableW);
    camera.fov=Math.max(camera.userData.guestBaseFov,Math.min(100,THREE.MathUtils.radToDeg(interiorFov)));
  }else if(camera.userData.guestBaseFov!==undefined){
    camera.fov=camera.userData.guestBaseFov;delete camera.userData.guestBaseFov;
  }
  // Same optical centre and physical FOV in the unobstructed screen region.
  camera.setViewOffset(width,height,right/2,(bottom-top)/2,width,height);
  const effective=THREE.MathUtils.radToDeg(2*Math.atan(Math.tan(THREE.MathUtils.degToRad(camera.fov/2))*availableH/height));
  const direction=mode==='top'?new THREE.Vector3(0,1,.0001):mode==='cutaway'?new THREE.Vector3(-.62,1.1,-1):
    mode==='detail'?new THREE.Vector3(.18,.12,-1):mode==='aerial'?new THREE.Vector3(.48,1.65,-1):new THREE.Vector3(.56,.48,-1);
  const target=box.getCenter(new THREE.Vector3());
  if(mode==='street'){
    target.y=groundY+1.7;
    direction.set(.24,0,-1);
  }
  // Show the requested facade and keep north at the top in the overhead view.
  const turn={N:0,E:-Math.PI/2,S:Math.PI,W:Math.PI/2}[streetEdge]||0;
  if(mode!=='top'&&turn)direction.applyAxisAngle(new THREE.Vector3(0,1,0),turn);
  const frame=frameBounds(box,direction,effective,availableW/availableH,1.1,target);
  const radius=box.getBoundingSphere(new THREE.Sphere()).radius;
  const distance=frame.position.distanceTo(frame.target);
  camera.near=Math.max(.025,Math.min(.3,radius*.001));
  camera.far=Math.max(350,distance+radius*15);
  orbit.minDistance=.35;
  orbit.maxDistance=Math.max(120,radius*9,distance*2);
  orbit.maxPolarAngle=Math.PI/2-.001;
  camera.position.copy(frame.position);orbit.target.copy(frame.target);
  camera.updateProjectionMatrix();orbit.update();
}

// OrbitControls limits pitch, but two-finger panning also shifts its target.
export function keepGuestAboveGrade(camera,orbit,groundY){
  const lift=Math.max(0,groundY+.08-orbit.target.y,groundY+.16-camera.position.y);
  if(lift){orbit.target.y+=lift;camera.position.y+=lift;}
}

// Supported close views use the authored door, living room or two real rack
// rows. A broken/missing anchor leaves the previous camera untouched.
// `where` ({floor:'F1', room:'<id>'}) asks for the inside of one named room; without it the
// interior view is the ground storey's living room, as before.
export function guestFocus(model,building,kind,warehouse,where=null){
  const level=(where?.floor&&building?.levels?.find(l=>'F'+l?.index===where.floor))||
    building?.levels?.find(l=>l?.index===0)||building?.levels?.find(l=>l?.index>=0);
  if(!level)return null;
  const rooms=building.floors?.[level.template]?.rooms||[];
  const floor='F'+level.index;
  const base=Number.isFinite(level.elevation)?level.elevation:level.index*(Number(building.floor_height)||3.2);
  const meshes=model.children.filter(o=>o.isMesh&&o.name.split('|')[1]===floor);
  if(kind==='detail'){
    const door=warehouse?meshes.find(o=>/^DOOR\|[^|]+\|inbound_docks\|dock/.test(o.name)):
      meshes.filter(o=>o.name.startsWith('DOOR|')&&o.material.transparent&&
        (o.name.startsWith('DOOR|'+floor+'|lobby|')||o.userData.acs_door_pair?.hosts?.some(h=>h.room_id==='lobby')))
        .sort((a,b)=>a.position.z-b.position.z)[0];
    if(!door)return null;
    const box=new THREE.Box3().setFromObject(door),mid=box.getCenter(new THREE.Vector3());
    const extent=box.getSize(new THREE.Vector3());
    const alongX=extent.x>=extent.z,span=Math.max(extent.x,extent.z,1.8)*1.1;
    const dx=alongX?span:.55,dz=alongX?.55:span;
    return {source:door.name,box:new THREE.Box3(
      new THREE.Vector3(mid.x-dx,base,mid.z-dz),
      new THREE.Vector3(mid.x+dx,base+extent.y+.55,mid.z+dz))};
  }
  const eye=base+1.65;
  // a warehouse's own view runs down its first rack aisle; a named zone is entered like any room
  if(warehouse&&!where?.room){
    const first=meshes.find(o=>/^FURN\|[^|]+\|[^|]+\|rack\d+r0L0$/.test(o.name));
    const next=first&&meshes.find(o=>o.name===first.name.replace('r0L0','r1L0'));
    if(!next)return null;
    const box=new THREE.Box3().setFromObject(first),size=box.getSize(new THREE.Vector3());
    const along=size.x>=size.z?'x':'z',across=along==='x'?'z':'x';
    if(Math.abs(first.position[across]-next.position[across])-size[across]<.6)return null;
    const position=box.getCenter(new THREE.Vector3());
    position[across]=(first.position[across]+next.position[across])/2;
    position[along]=box.min[along]+size[along]*.10;position.y=eye;
    const target=position.clone();target[along]+=Math.min(12,size[along]*.73);
    target[across]+=(first.position[across]-position[across])*.48;target.y-=.1;
    return {source:first.name,position,target};
  }
  // Where to stand: `where.blocked(x,z)` (furniture drawn for presentation) rules a spot out;
  // the first free one is used, the first of all where none is free.
  const free=list=>list.find(c=>!where?.blocked?.(c[0],c[1],floor))||list[0];
  if(where?.room){
    // one named room, seen as on walking in: from a step inside its first door, else a corner
    const room=rooms.find(r=>r?.id===where.room&&Array.isArray(r.rect));
    if(!room||!room.rect.every(Number.isFinite)||room.rect[2]<1.2||room.rect[3]<1.2)return null;
    const [x,z,w,d]=room.rect,list=[];
    for(const door of room.doors||[]){
      if(!Number.isFinite(door?.offset))continue;
      const at={N:[x+door.offset,z+.4],S:[x+door.offset,z+d-.4],W:[x+.4,z+door.offset],E:[x+w-.4,z+door.offset]}[door.edge];if(at)list.push(at);
    }
    for(const[u,v]of[[.89,.91],[.11,.91],[.89,.09],[.11,.09]])list.push([x+w*u,z+d*v]);
    // How far the eye sees across the room before the first piece of furniture: a dining
    // table's edge a step in front is no picture of a dining room. A door is kept while it sees
    // a fair way across; else the first free spot, unless another sees clearly farther.
    const cx=x+w/2,cz=z+d/2;
    const sight=([sx,sz])=>{
      const len=Math.hypot(cx-sx,cz-sz);if(len<.01)return {seen:0,far:0};
      const ux=(cx-sx)/len,uz=(cz-sz)/len;
      const far=Math.min(ux>0?(x+w-sx)/ux:ux<0?(x-sx)/ux:Infinity,uz>0?(z+d-sz)/uz:uz<0?(z-sz)/uz:Infinity);
      for(let t=.15;t<far;t+=.15)if(where.blocked(sx+ux*t,sz+uz*t,floor))return {seen:t,far};
      return {seen:far,far};
    };
    const open=where.blocked?list.filter(c=>!where.blocked(c[0],c[1],floor)).map(c=>({c,...sight(c)})):[];
    const best=open.length?open.reduce((a,b)=>b.seen>a.seen?b:a):null;
    const pick=open.length?open.find(s=>s.seen>=Math.min(1.5,s.far*.55))||(best.seen>=open[0].seen+.3?best:open[0]):null;
    const stand=pick?pick.c:free(list),seen=pick?Math.round(pick.seen*100)/100:null;
    // a shallow room (a balcony, a porch) seen from its door: along its length, not at its floor
    const target=Math.hypot(cx-stand[0],cz-stand[1])>=1.4?new THREE.Vector3(cx,base+.95,cz):
      w>=d?new THREE.Vector3(stand[0]<=cx?x+w-.3:x+.3,base+1.2,cz):new THREE.Vector3(cx,base+1.2,stand[1]<=cz?z+d-.3:z+.3);
    return {source:floor+'|'+room.id,position:new THREE.Vector3(stand[0],eye,stand[1]),target,seen};
  }
  const room=rooms.find(r=>r?.role==='living'&&Array.isArray(r.rect));
  if(!room)return null;
  const [x,z,w,d]=room.rect;
  if(![x,z,w,d].every(Number.isFinite)||w<2||d<2)return null;
  // the corner this view has always used, then the other three, each looking across the room
  const corners=[[.89,.91],[.11,.91],[.89,.09],[.11,.09]],stand=corners.find(c=>!where?.blocked?.(x+w*c[0],z+d*c[1],floor))||corners[0];
  return {source:floor+'|'+room.id,position:new THREE.Vector3(x+w*stand[0],eye,z+d*stand[1]),
    target:new THREE.Vector3(x+w*(stand[0]>.5?.39:.61),base+1.02,z+d*(stand[1]>.5?.31:.69))};
}

// ── The visitor's walk «🚶 مشي» (launch test 2026-12-02, A-10) ──────────────────
// It began at the middle of the building, inside its core (a blank view), and
// walked through walls. It now begins outside the entrance door, facing it, and
// the walls, windows, furniture and objects of the storey stop a step.
export const GUEST_WALK_BODY=.28;          // half the walker's width in plan (m)
const WALK_KNEE=.3,WALK_HEAD=1.75;         // what stops a step: knee to head above the feet
// The boxes (THREE.Box3) that stop a walker whose feet are at `feet`.
export function guestWalkBand(boxes,feet){return boxes.filter(b=>b.max.y>feet+WALK_KNEE&&b.min.y<feet+WALK_HEAD);}
// One step against axis-aligned boxes in plan: each axis moves on its own, so a
// wall stops the step across it and the walker slides along it. A box the walker
// already stands in does not hold it. Twin of walkStep in ui/approved-viewer.mjs
// (the account's 3D route, which this local route does not load).
export function guestWalkStep(from,to,boxes,r=GUEST_WALK_BODY){
  const overlaps=(x,z,b)=>x+r>b.min.x&&x-r<b.max.x&&z+r>b.min.z&&z-r<b.max.z;
  const solid=boxes.filter(b=>!overlaps(from.x,from.z,b)),hit=(x,z)=>solid.some(b=>overlaps(x,z,b));
  let x=from.x,z=from.z,blocked=false;
  if(hit(to.x,z))blocked=true;else x=to.x;
  if(hit(x,to.z))blocked=true;else z=to.z;
  return {x,z,blocked};
}
const ENTRY_WORDS=/entrance|entry|foyer|lobby|porch|reception|personnel|مدخل|بهو|رواق|استقبال/i;
const EXIT_WORDS=/exit|emergency|fire|طوارئ|مخرج/i;
// The way in: on the entrance storey, a door with a walled room on one side only
// (a door to the outside). Among those, one named as the entrance (by its own
// name or its room's), never an emergency exit when another door is there; the
// one most toward the street. doors: [{x,z,alongX,label}]; enclosed(x,z): inside
// a walled room of that storey; front: the unit plan vector toward the street.
// Returns the door with n, its unit normal out of the building, or null.
export function guestEntrance(doors,enclosed,front={x:0,z:-1}){
  const out=[];
  for(const door of doors){
    const n=door.alongX?{x:0,z:1}:{x:1,z:0};
    const ahead=enclosed(door.x+n.x*.6,door.z+n.z*.6),behind=enclosed(door.x-n.x*.6,door.z-n.z*.6);
    if(ahead===behind)continue;
    if(ahead){n.x=-n.x||0;n.z=-n.z||0;}
    out.push({...door,n});
  }
  const label=door=>String(door.label||'');
  const named=out.filter(door=>ENTRY_WORDS.test(label(door))&&!EXIT_WORDS.test(label(door)));
  const plain=out.filter(door=>!EXIT_WORDS.test(label(door)));
  const pool=named.length?named:plain.length?plain:out;
  const toward=door=>door.x*front.x+door.z*front.z;
  return pool.sort((a,b)=>toward(b)-toward(a))[0]||null;
}
// Where the walk starts: outside the door, facing it, at the first distance whose
// spot is clear and from which the way in through the door is clear; blocked(x,z):
// a walker there touches something. yaw faces the door (forward is (-sin, -cos)).
export function guestWalkStart(door,blocked){
  const inside={x:door.x-door.n.x*.6,z:door.z-door.n.z*.6};
  const way=spot=>{
    const steps=Math.max(1,Math.ceil(Math.hypot(inside.x-spot.x,inside.z-spot.z)/.2));
    for(let k=0;k<=steps;k++){const t=k/steps;if(blocked(spot.x+(inside.x-spot.x)*t,spot.z+(inside.z-spot.z)*t))return false;}
    return true;
  };
  const spots=[2.5,2,3,1.6,3.5,4,1.2,5,6].map(d=>({x:door.x+door.n.x*d,z:door.z+door.n.z*d}));
  const spot=spots.find(s=>!blocked(s.x,s.z)&&way(s))||spots.find(s=>!blocked(s.x,s.z));
  return spot?{x:spot.x,z:spot.z,yaw:Math.atan2(door.n.x,door.n.z),through:way(spot)}:null;
}

// At most one requested frame. A changing orbit schedules its next step through
// its normal change event. Walk, tour and camera flights opt into animation.
export function guestFrameScheduler({available,moving,paint,schedule,cancel}){
  let frame=null;
  function request(){
    if(frame!==null||!available())return;
    frame=schedule(()=>{
      frame=null;
      if(!available())return;
      paint();
      if(moving())request();
    });
  }
  function stop(){if(frame!==null)cancel(frame);frame=null;}
  return {request,stop,pending:()=>frame!==null};
}
