import * as THREE from 'three';
import {frameBounds} from './frame-bounds.mjs';
import {stepAside} from '../ui/walk-rules.mjs';
import {openAir} from '../core/room-dimensions.mjs';

// The named demos, and a draft on the visitor's stated plot, have space between the
// building and its plot wall. Use the measured facade axes of the occupied floor, so front and rear profiles
// stay on their panes and shutters as the entrance rotates. Older local
// buildings retain their original plot-aligned presentation convention.
function facadeEdges(building){
  const site=[0,0,Number(building?.site?.w),Number(building?.site?.d)];
  const meta=building?.meta;
  if(!meta?.acs_apartment?.example_plot&&!meta?.acs_apartment?.on_plot&&!meta?.acs_warehouse?.example_plot)return site;
  if(!Array.isArray(building.levels))return site;
  const base=building.levels.find(level=>level?.index===0);
  const rooms=building.floors?.[base?.template]?.rooms;
  if(!Array.isArray(rooms)||!rooms.length)return site;
  let x0=Infinity,z0=Infinity,x1=-Infinity,z1=-Infinity;
  for(const room of rooms){
    const r=room?.rect;
    if(!Array.isArray(r)||r.length!==4||!r.every(Number.isFinite)||r[2]<=0||r[3]<=0)return site;
    x0=Math.min(x0,r[0]);z0=Math.min(z0,r[1]);
    x1=Math.max(x1,r[0]+r[2]);z1=Math.max(z1,r[1]+r[3]);
  }
  return [x0,z0,x1,z1];
}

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
  const [x0,z0,x1,z1]=facadeEdges(building);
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
    const near=alongX?z0:x0,far=alongX?z1:x1;
    // Recessed glazed openings get joinery on the pane. Only perimeter
    // windows and street entrances receive projecting exterior profiles.
    const side=Math.abs(fixed-near)<=perimeterTolerance?-1:Math.abs(fixed-far)<=perimeterTolerance?1:0;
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
  const [x0,z0,x1,z1]=facadeEdges(building);
  for(const gate of model.children){
    const [layer,floor,,part='']=gate.name.split('|');
    if(!gate.isMesh||layer!=='DOOR'||!/^dock\d+_\d+$/.test(part))continue;
    box.setFromObject(gate);box.getCenter(center);box.getSize(size);
    const alongX=size.x>size.z,span=alongX?size.x:size.z;
    const fixed=alongX?center.z:center.x,near=alongX?z0:x0,far=alongX?z1:x1;
    const sign=Math.abs(fixed-near)<.02?-1:Math.abs(fixed-far)<.02?1:0;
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
// Doors in wood (owner 2026-12-05, after the reference video): a door drawn as a leaf in its
// opening gets a casing round it on each face of its wall, and a lever on each face of the leaf.
// Each piece is fitted to the drawn leaf and the wall it stands in: the faces are those of the
// wall above the leaf, and a casing stops short of a wall that meets its own beside the door.
// A glass door and a loading dock's door are left as they are. Nothing here is exported.
export function doorCasings(model,building,group=null){
  if(!group){group=new THREE.Group();group.name='PQ_GUEST_JOINERY';group.userData.presentation_context=true;}
  const buckets=new Map(),walls=new Map(),doors=[];
  model.updateMatrixWorld(true);
  model.traverse(node=>{
    if(!node.isMesh)return;
    const [layer,floor,,part='']=node.name.split('|');
    if(layer==='WALL'){if(!walls.has(floor))walls.set(floor,[]);walls.get(floor).push(new THREE.Box3().setFromObject(node));}
    else if(layer==='DOOR'&&!node.material?.transparent&&!/^dock/.test(part))doors.push({floor,box:new THREE.Box3().setFromObject(node)});
  });
  const t=Number(building?.wall_t)||.15,CW=.07,CD=.018,EPS=.004,REACH=2;
  const pose=new THREE.Matrix4(),identity=new THREE.Quaternion();
  for(const {floor,box} of doors){
    const size=box.getSize(new THREE.Vector3()),mid=box.getCenter(new THREE.Vector3());
    const a=size.x>=size.z?'x':'z',c=a==='x'?'z':'x',width=size[a],height=size.y,bottom=box.min.y;
    if(!(width>.4&&width<2.6&&height>1.2)||![width,height,bottom,mid[c]].every(Number.isFinite))continue;
    const list=walls.get(floor)||[];
    // the wall over the leaf gives the two faces; with none above it, the drawn thickness
    const over=list.find(w=>w.min[a]<=mid[a]&&w.max[a]>=mid[a]&&w.min[c]<=mid[c]&&w.max[c]>=mid[c]&&
      Math.abs(w.min.y-box.max.y)<.05);
    const faces=over?[over.min[c],over.max[c]]:[mid[c]-t/2,mid[c]+t/2];
    // how far a casing on face s may run from the leaf's edge on side k before a wall meets it
    const room=(s,k,reach)=>{
      const face=faces[s<0?0:1],lo=Math.min(face,face+s*CD)+EPS,hi=Math.max(face,face+s*CD)-EPS,edge=mid[a]+k*width/2;
      let free=reach;
      for(const w of list){
        if(w.max[c]<=lo||w.min[c]>=hi||w.max.y<=bottom+.05||w.min.y>=bottom+height)continue;
        const gap=k>0?w.min[a]-edge:edge-w.max[a];
        if(gap>-EPS&&gap<free)free=Math.max(0,gap);
        else if(gap<=-EPS&&(k>0?w.max[a]>edge:w.min[a]<edge))free=0;
      }
      return free;
    };
    const add=(layer,finish,along,y,across,lenA,h,depC)=>{
      const key=[floor,layer,finish].join('|');
      if(!buckets.has(key))buckets.set(key,[]);
      const position=new THREE.Vector3();position[a]=along;position.y=y;position[c]=across;
      const scale=a==='x'?new THREE.Vector3(lenA,h,depC):new THREE.Vector3(depC,h,lenA);
      buckets.get(key).push(pose.compose(position,identity,scale).clone());
    };
    const headTop=bottom+height+CW,head=!!over&&over.max.y>=headTop-.002;
    // the lining: the wall's own sides in the opening, from face to face, are wood too
    const thick=faces[1]-faces[0],middle=(faces[0]+faces[1])/2;
    if(thick>.02){
      for(const k of [-1,1])add('WALL','wood',mid[a]+k*(width/2-.006),bottom+height/2,middle,.012,height,thick);
      if(over)add('WALL','wood',mid[a],bottom+height-.006,middle,width,.012,thick);
    }
    for(const s of [-1,1]){
      const face=faces[s<0?0:1],across=face+s*CD/2;
      const jw={};
      for(const k of [-1,1]){
        const w=Math.min(CW,room(s,k,CW));jw[k]=w>=.02?w:0;
        if(jw[k])add('WALL','wood',mid[a]+k*(width/2+jw[k]/2),bottom+(head?height+CW:height)/2,across,jw[k],head?height+CW:height,CD);
      }
      if(head)add('WALL','wood',mid[a]+(jw[1]-jw[-1])/2,bottom+height+CW/2,across,width+jw[-1]+jw[1],CW,CD);
    }
    // the lever on the side away from the nearer wall: the hinge is the side by the corner
    const gap=k=>Math.min(room(-1,k,REACH),room(1,k,REACH));
    const hk=gap(1)>=gap(-1)?1:-1,at=mid[a]+hk*(width/2-.075),y=bottom+Math.min(1.05,height*.48);
    for(const s of [-1,1]){
      const leaf=s<0?box.min[c]:box.max[c];
      add('DOOR','steel',at,y,leaf+s*.006,.045,.11,.012);
      add('DOOR','steel',at,y,leaf+s*.03,.02,.02,.05);
      add('DOOR','steel',at-hk*.06,y,leaf+s*.055,.14,.022,.022);
    }
  }
  return finishInstances(group,buckets,{
    wood:{color:0x5e412d,roughness:.56,metalness:0},
    steel:{color:0xc3c6c9,roughness:.32,metalness:.85}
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

// The ground about the building, in cells: one square of kilometres, cut at the camera's feet, loses
// so much depth that it covers the street and the yard that lie on it.
export function guestGround(size){
  const cells=Math.min(64,Math.ceil(size/40));
  return new THREE.Mesh(new THREE.PlaneGeometry(size,size,cells,cells),new THREE.MeshStandardMaterial({map:guestPaving(size),roughness:.93,metalness:0}));
}
// What surfaces pass about them at night: the studio's room, dimmed.
export function nightRoom(pmrem,RoomEnvironment){
  const room=new RoomEnvironment();
  room.traverse(o=>{if(o.material){o.material.color?.multiplyScalar(.15);o.material.emissive?.multiplyScalar(.15);}if(o.isLight)o.intensity*=.15;});
  const {texture}=pmrem.fromScene(room,.04);
  room.traverse(o=>{o.geometry?.dispose?.();o.material?.dispose?.();});
  return texture;
}

export function visibleInGuestCut(name,warehouse){
  const [layer,,room,part='']=name.split('|');
  if(layer==='FLOOR'&&/^ceil\d*$/.test(part))return false;
  // This northwest quarter opens the actual logistics shell for inspection.
  return !(warehouse&&layer==='WALL'&&((room==='envelope'&&/^w[NW]s\d+$/.test(part))||/^env[NW]\d+s\d+$/.test(part)));
}

const interiorLens=(fov,height,free)=>Math.max(fov,Math.min(100,THREE.MathUtils.radToDeg(2*Math.atan(Math.tan(THREE.MathUtils.degToRad(49/2))*height/free))));
// What the interior view shows in the free part of the screen: its shape, and its lens from top to bottom.
export function interiorPicture(camera,{width,height,right,top,bottom}){
  const w=Math.max(width*.28,width-right),h=Math.max(height*.4,height-top-bottom),fov=interiorLens(camera.userData.guestBaseFov??camera.fov,height,w);
  return {aspect:w/h,lens:THREE.MathUtils.radToDeg(2*Math.atan(Math.tan(THREE.MathUtils.degToRad(fov/2))*h/height))};
}

export function fitGuestCamera(box,mode,camera,orbit,viewport,groundY,streetEdge='N'){
  const {width,height,right,top,bottom}=viewport;
  const availableW=Math.max(width*.28,width-right),availableH=Math.max(height*.4,height-top-bottom);
  // Keep a useful horizontal field of view inside a real room on portrait
  // phones. Exterior presets restore the lens used before entering the room.
  if(mode==='interior'){
    camera.userData.guestBaseFov??=camera.fov;
    camera.fov=interiorLens(camera.userData.guestBaseFov,height,availableW);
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
  let frame=frameBounds(box,direction,effective,availableW/availableH,1.1,target);
  // 'tour' turns round the building about the vertical through its middle, as the facade view
  // sees it: it stands as far as the widest side asks, so the whole building stays in the
  // picture all the way round (a phone's narrow picture asks the most)
  if(mode==='tour'){
    const up=new THREE.Vector3(0,1,0);
    let far=frame.position.distanceTo(frame.target);
    for(let k=1;k<36;k++)far=Math.max(far,frameBounds(box,direction.clone().applyAxisAngle(up,k*Math.PI/18),effective,availableW/availableH,1.1,target).position.distanceTo(target));
    frame={position:target.clone().addScaledVector(direction.clone().normalize(),far),target};
  }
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

// OrbitControls limits pitch, but two-finger panning also shifts its target. A room of a basement
// (`focus`, guestFocus below) is seen from inside it, under the ground: the limit is not for it.
export function keepGuestAboveGrade(camera,orbit,groundY,focus=null){
  if(focus?.position&&/^F-\d/.test(focus.source))return;
  const lift=Math.max(0,groundY+.08-orbit.target.y,groundY+.16-camera.position.y);
  if(lift){orbit.target.y+=lift;camera.position.y+=lift;}
}

// Supported close views use the authored door, living room or two real rack
// rows. A broken/missing anchor leaves the previous camera untouched.
// `where` ({floor:'F1', room:'<id>'}) asks for the inside of one named room; without it the
// interior view is the ground storey's living room, as before.
// what a kitchen the design fitted itself is fitted with, as staged (an authored «sink» is a sink_unit)
const KITCHEN_FITTING=new Set(['cabinet','counter','sink_unit','oven','fridge']);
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
    // two rows that face each other over an aisle: of one rack, or of racks the design wrote one by one
    const rows=meshes.filter(o=>/^FURN\|[^|]+\|[^|]+\|rack\d+r\d+L0$/.test(o.name)).map(o=>{const box=new THREE.Box3().setFromObject(o);return {o,box,size:box.getSize(new THREE.Vector3()),zone:o.name.split('|')[2]};});
    let first=null,next=null,box,size,along,across,middle=0;
    for(const a of rows){
      const l=a.size.x>=a.size.z?'x':'z',c=l==='x'?'z':'x';
      const gap=b=>Math.abs(b.o.position[c]-a.o.position[c])-(a.size[c]+b.size[c])/2;
      // the next row on each side; one that stands back to back with it leaves no aisle there
      const beside=[-1,1].map(way=>rows.filter(b=>b!==a&&b.zone===a.zone&&(b.o.position[c]-a.o.position[c])*way>0&&Math.min(a.box.max[l],b.box.max[l])-Math.max(a.box.min[l],b.box.min[l])>a.size[l]*.6).sort((p,q)=>gap(p)-gap(q))[0]);
      const facing=beside.filter(b=>b&&gap(b)>=.6&&gap(b)<=8).sort((p,q)=>gap(p)-gap(q))[0];
      if(facing){
        first=a.o;next=facing.o;box=a.box;size=a.size;along=l;across=c;
        // halfway between the two faces: racks of different depths have their aisle off the middle of their posts
        middle=first.position[c]<next.position[c]?(a.box.max[c]+facing.box.min[c])/2:(a.box.min[c]+facing.box.max[c])/2;break;
      }
    }
    if(!next){
      // no such aisle: the largest room of the store, entered like any room
      const hall=rooms.filter(r=>Array.isArray(r?.rect)&&r.id&&!openAir(r)).sort((p,q)=>q.rect[2]*q.rect[3]-p.rect[2]*p.rect[3])[0];
      return hall?guestFocus(model,building,kind,warehouse,{...where,floor,room:hall.id}):null;
    }
    const position=box.getCenter(new THREE.Vector3());
    position[across]=middle;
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
    // An entrance porch (a canopy on columns before the way in) is seen as it is approached: from
    // outside, a few steps beyond its open side, facing its door into the building. From a step
    // inside it the picture was a planter close up (launch test round 3, L3-20).
    const entry=String(room.role||'').toLowerCase()==='porch'?(room.doors||[]).find(o=>Number.isFinite(o?.offset)&&/^[NSEW]$/.test(o.edge)):null;
    if(entry){
      const at={N:[x+entry.offset,z],S:[x+entry.offset,z+d],W:[x,z+entry.offset],E:[x+w,z+entry.offset]}[entry.edge];
      const out={N:[0,1],S:[0,-1],W:[1,0],E:[-1,0]}[entry.edge],across=/^[NS]$/.test(entry.edge)?d:w;
      // how far the eye sees toward the door before something stands in the way
      const sight=([sx,sz])=>{
        const len=Math.hypot(at[0]-sx,at[1]-sz);
        for(let t=.15;t<len-.45;t+=.15)if(where.blocked?.(sx+(at[0]-sx)*t/len,sz+(at[1]-sz)*t/len,floor))return t;
        return len;
      };
      const spots=[3.5,3,4.5,2.5,6].map(k=>[at[0]+out[0]*(across+k),at[1]+out[1]*(across+k)]);
      const stand=spots.find(s=>!where.blocked?.(s[0],s[1],floor)&&sight(s)>=Math.hypot(at[0]-s[0],at[1]-s[1]))||spots[0];
      return {source:floor+'|'+room.id,position:new THREE.Vector3(stand[0],eye,stand[1]),
        target:new THREE.Vector3(at[0],base+1.3,at[1]),seen:Math.round(sight(stand)*100)/100,approach:true};
    }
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
    // A bedroom is seen as it is photographed: from the foot side, across to the head of the bed.
    // From the door at the bed's foot every way across met the bed a step ahead, and the picture
    // was the foot of the bed; the free spot farthest from its head sees the bed and the room.
    // (a staged bed's headboard is on its own -z: turned by rot, toward (-sin rot, -cos rot))
    // A kitchen likewise, facing its main run of counters (the first run staged, the longest):
    // its back is on its own -z. From the door the west kitchen of the sample looked at a bare
    // wall and a bin with the counters behind the eye.
    const inRoom=c=>Number.isFinite(c.rot)&&(c.minX+c.maxX)/2>x&&(c.minX+c.maxX)/2<x+w&&(c.minZ+c.maxZ)/2>z&&(c.minZ+c.maxZ)/2<z+d;
    const pieces=(where.furniture?.(floor)||[]).filter(inRoom);
    const bed=pieces.find(c=>c.kind==='bed')||pieces.find(c=>c.kind==='kitchen_run');
    let head=null,hx=0,hz=0;
    if(bed){
      hx=-Math.sin(bed.rot);hz=-Math.cos(bed.rot);const sideways=Math.abs(hx)>Math.abs(hz);
      head=[(bed.minX+bed.maxX)/2+(sideways?Math.sign(hx)*(bed.maxX-bed.minX)/2:0),
        (bed.minZ+bed.maxZ)/2+(sideways?0:Math.sign(hz)*(bed.maxZ-bed.minZ)/2)];
    }
    // A kitchen the design fitted itself (its own cabinet, sink, oven and fridge, no run staged)
    // has no one front to face: it is seen across to the middle of its fittings. The sample's
    // west kitchen has them on two walls, and its door looked at the oven alone on a bare wall.
    let aim=head;
    if(!bed&&/kitchen|مطبخ/i.test(`${room.role||''} ${room.name||''} ${room.id}`)){
      const fitted=pieces.filter(c=>KITCHEN_FITTING.has(c.kind));
      if(fitted.length>=2)aim=[fitted.reduce((s,c)=>s+(c.minX+c.maxX)/2,0)/fitted.length,
        fitted.reduce((s,c)=>s+(c.minZ+c.maxZ)/2,0)/fitted.length];
    }
    // only a spot in front of the headboard (a bed standing out in the room is not seen from
    // behind), and anywhere on the floor, not only the door and the corners: a wardrobe and a
    // plant can hold both corners at the foot
    const front=[];
    if(aim&&where.blocked)for(let gx=x+.4;gx<=x+w-.4+1e-9;gx+=.3)for(let gz=z+.4;gz<=z+d-.4+1e-9;gz+=.3){
      if((head&&(gx-head[0])*-hx+(gz-head[1])*-hz<1)||where.blocked(gx,gz,floor))continue;
      front.push({c:[gx,gz],...sight([gx,gz])});
    }
    const foot=front.length?front.map(s=>({...s,to:Math.hypot(aim[0]-s.c[0],aim[1]-s.c[1])})).reduce((a,b)=>b.to>a.to+.05?b:a):null;
    if(foot&&foot.to>=1.6){
      const y=Math.max(base+.9,eye-foot.to*Math.tan(THREE.MathUtils.degToRad(12)));
      return {source:floor+'|'+room.id,position:new THREE.Vector3(foot.c[0],eye,foot.c[1]),
        target:new THREE.Vector3(aim[0],y,aim[1]),seen:Math.round(foot.seen*100)/100,[bed?.kind==='bed'?'bed':'counters']:true};
    }
    const pick=open.length?open.find(s=>s.seen>=Math.min(1.5,s.far*.55))||(best.seen>=open[0].seen+.3?best:open[0]):null;
    const stand=pick?pick.c:free(list),seen=pick?Math.round(pick.seen*100)/100:null;
    // a shallow room (a balcony, a porch) seen from its door: along its length, not at its floor.
    // Across a small room the eye stays near level, as a photograph of a room is taken: looking
    // down to the middle of a small bedroom from its door showed the foot of the bed, not the
    // room. The eye drops no more than 12° on the way to the middle.
    const across=Math.hypot(cx-stand[0],cz-stand[1]);
    const target=across>=1.4?new THREE.Vector3(cx,Math.max(base+.95,eye-across*Math.tan(THREE.MathUtils.degToRad(12))),cz):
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
// A grounded step consults the current scene through these three lookups.
// The same landing check is used when releasing the vertical controls.
export function guestFloorWalker({floorAt,waterAt,stairs}){
  const drop=.9,foot=.15;
  function landing(x,z,feet){
    const here=floorAt(x,z,feet);
    if(here!==null&&waterAt(x,z,here))return null;
    if(here!==null&&here>=feet-drop)return here;
    // A foot can bridge a narrow gap past the top riser of a flight.
    let best=here;
    for(const [dx,dz] of [[foot,0],[-foot,0],[0,foot],[0,-foot]]){
      const y=floorAt(x+dx,z+dz,feet);
      if(y!==null&&(best===null||y>best))best=y;
    }
    return best!==null&&best>=feet-drop?best:null;
  }
  // Include rails and higher flights that would strike the walker's head.
  function stairClear(x,z,feet){
    for(const b of stairs())
      if(x+.1>b.min.x&&x-.1<b.max.x&&z+.1>b.min.z&&z-.1<b.max.z&&b.max.y>feet+.3&&b.min.y<feet+1.75)return false;
    return true;
  }
  function step(from,to,{feet,landed}){
    if(!landed)return {x:to.x,z:to.z,feet};
    // Try both axes separately before stopping against an edge.
    for(const [x,z] of [[to.x,to.z],[to.x,from.z],[from.x,to.z]]){
      const y=landing(x,z,feet);
      if(y!==null&&stairClear(x,z,feet))return {x,z,feet:y};
    }
    return {x:from.x,z:from.z,feet};
  }
  return {landing,step};
}
// One step against axis-aligned boxes in plan: each axis moves on its own, so a
// wall stops the step across it and the walker slides along it. A box the walker
// already stands in does not hold it. A corner is stepped round (stepAside). Twin of walkStep in ui/approved-viewer.mjs
// (the account's 3D route, which this local route does not load).
export function guestWalkStep(from,to,boxes,r=GUEST_WALK_BODY){
  const overlaps=(x,z,b)=>x+r>b.min.x&&x-r<b.max.x&&z+r>b.min.z&&z-r<b.max.z;
  const solid=boxes.filter(b=>!overlaps(from.x,from.z,b)),hit=(x,z)=>solid.some(b=>overlaps(x,z,b));
  let x=from.x,z=from.z,blocked=false;
  if(hit(to.x,z))blocked=true;else x=to.x;
  if(hit(x,to.z))blocked=true;else z=to.z;
  return blocked?stepAside(from,to,{x,z,blocked},hit):{x,z,blocked};
}
// Launch test round 3 (L3-9): a walker that walked into a wall stood 28 cm from it, and the
// wall filled the view in one colour. The eye now stays GUEST_WALK_SIGHT back from what rises
// above it straight ahead (a wall, a window, a wardrobe): a step brings it no nearer than that,
// and it slides along what it may. A doorway is looked and walked through (only the line of
// sight is held back, not the body), and a counter or a table below the eye is walked up to.
// Twin of keepSight in ui/approved-viewer.mjs.
export const GUEST_WALK_SIGHT=.6;
// How far along the unit plan direction (dx,dz) from (x,z) the first box begins; `far` when
// none is nearer. A box the point stands in does not count. Twin of boxAhead.
export function guestAhead(x,z,dx,dz,boxes,far=Infinity){
  let best=far;
  for(const b of boxes){
    if(x>=b.min.x&&x<=b.max.x&&z>=b.min.z&&z<=b.max.z)continue;
    let near=0,end=best;
    for(const [p,d,lo,hi] of [[x,dx,b.min.x,b.max.x],[z,dz,b.min.z,b.max.z]]){
      if(Math.abs(d)<1e-12){if(p<lo||p>hi)near=Infinity;continue;}
      const a=(lo-p)/d,c=(hi-p)/d;near=Math.max(near,Math.min(a,c));end=Math.min(end,Math.max(a,c));
    }
    if(near<=end&&near<best)best=near;
  }
  return best;
}
// One step from `from` to `to` for an eye looking along `yaw` (forward is (-sin, -cos)): the
// eye comes no nearer than `gap` to the boxes ahead (or no nearer than it already is).
export function guestKeepSight(from,to,yaw,boxes,gap=GUEST_WALK_SIGHT){
  const dx=-Math.sin(yaw),dz=-Math.cos(yaw),ahead=(x,z)=>guestAhead(x,z,dx,dz,boxes,gap);
  const limit=Math.min(gap,ahead(from.x,from.z)),clear=(x,z)=>ahead(x,z)>=limit-1e-9;
  if(clear(to.x,to.z))return {x:to.x,z:to.z,blocked:false};
  if(clear(to.x,from.z))return {x:to.x,z:from.z,blocked:true};
  if(clear(from.x,to.z))return {x:from.x,z:to.z,blocked:true};
  return {x:from.x,z:from.z,blocked:true};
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

// OrbitControls (r160) rounds its target again at every update and says «change» for a difference
// of a ten-trillionth of a metre: for one building in forty or so the two roundings follow each
// other for ever, and a view at rest was drawn again and again. `told` runs only for a view that
// moved by more than a thousandth of a millimetre since it last ran.
export function onViewMoved(orbit,told){
  const near=1e-12,was={position:new THREE.Vector3(Infinity),target:new THREE.Vector3(),turn:new THREE.Quaternion(),zoom:0};
  orbit.addEventListener?.('change',()=>{
    const camera=orbit.object;
    if(camera.zoom===was.zoom&&camera.position.distanceToSquared(was.position)<near&&
      orbit.target.distanceToSquared(was.target)<near&&8*(1-Math.abs(was.turn.dot(camera.quaternion)))<near)return;
    was.position.copy(camera.position);was.target.copy(orbit.target);was.turn.copy(camera.quaternion);was.zoom=camera.zoom;
    told();
  });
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

// The regular viewer, XR and the manual guest scheduler share a single
// renderer. Only its current owner may submit animation frames.
export function guestRenderLoop({document,host,engine,orbit,paint,moving,reset,schedule,cancel}){
  let owner='hidden',draws=0,damping=null;
  const frames=guestFrameScheduler({
    available:()=>owner==='guest',
    moving:()=>moving()||orbit.autoRotate,
    paint:()=>{paint();draws++;},
    schedule,cancel
  });
  function sync(suspended=false,contextLost=false){
    // Full-screen sheets intercept input. Explicit board captures still
    // use their own camera, independent of this animation loop.
    const guest=host.ACS.guest,classes=document.body.classList;
    // The first-visit page covers the entire canvas. Do not compete with
    // its controls by submitting the hidden villa to the GPU.
    const covered=guest&&(document.documentElement?.classList.contains('acs-landing')||
      classes.contains('acs-guest-fallback-active')||
      document.querySelector('#guestPlanDialog[open],#acsPresentationBoard[open],#acsWorkspace.on'));
    const active=!covered&&!suspended&&!contextLost&&!document.hidden&&classes.contains('acs-entered')&&!classes.contains('acs-connected');
    const next=!active?'hidden':guest?(engine.presenting()?'guest-xr':'guest'):'legacy';
    const guestOwner=next==='guest'||next==='guest-xr';
    if(guestOwner&&damping===null)damping=orbit.dampingFactor;
    if(!guestOwner&&damping!==null){orbit.dampingFactor=damping;damping=null;}
    if(next===owner)return;
    frames.stop();owner=next;reset();
    engine.setLoop(owner==='legacy'||owner==='guest-xr'?paint:null);
    host.ACS.legacyRenderActive=active;
    if(owner==='guest')frames.request();
  }
  function observe(Observer,onChange){
    const panels=new Observer(onChange);
    panels.observe(document.body,{attributes:true,attributeFilter:['class']});
    if(document.documentElement)panels.observe(document.documentElement,{attributes:true,attributeFilter:['class']});
    const engineering=document.getElementById('acsWorkspace');
    if(engineering)panels.observe(engineering,{attributes:true,attributeFilter:['class']});
    const dialogs=new Observer(onChange);
    dialogs.observe(document.body,{subtree:true,attributes:true,attributeFilter:['open']});
    return {panels,dialogs};
  }
  const stats=()=>({owner,pending:frames.pending(),draws,rendererFrames:engine.frameNumber()});
  return {sync,observe,stats,request:frames.request,isGuest:()=>owner==='guest'||owner==='guest-xr'};
}
