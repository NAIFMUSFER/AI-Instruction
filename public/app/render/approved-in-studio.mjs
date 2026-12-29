// An approved version in the visitor's studio (owner 2026-12-17: one engine). The studio's
// presentation (textures, wood door casings, the street and the plot, the furnished rooms, the
// tour, the walk) over the approved version's OWN geometry: the server's approved 3D file
// (core/approved-gltf.mjs embeddedGLB), read here with three's glTF reader. It is never rebuilt
// in the browser by compile(): compile() does not draw what the server draws for an approved
// version (its raised floors, outer walls and stairs, acs_compiler level parity).
//
// window.ACS.setApprovedModel({glb, building, revisionId}): glb the binary glTF (ArrayBuffer),
// building the version's own canonical model (the tour, the room cards, the plan and the
// furnished rooms read it), revisionId its revision. The meshes keep the file's geometry,
// positions and names (KIND|F<level>|<room>|<detail>, two plate and ceiling details written as
// the studio writes them, below); each takes the studio's material for its kind, from the same
// material cache and textures compile() uses (so the photographed surfaces, the colours of the
// layers and the night lighting reach them), with texture coordinates in metres as compile()
// gives its boxes. A material the studio has no palette entry for (a pool's water, a lawn)
// keeps the file's own colour. Nothing approved is moved or removed, and what steps aside for the
// furnished view (racks, furniture) comes back when «الأثاث» is switched off.
//
// A draft is drawn from its file too (setDraftGLTF: acs_edit_preview.draft_file, read with its saved
// plan): the server draws it with the builder of the approved files, so a design looks the same
// before and after its approval, with its stairs, its floors and the doorways the room beside
// records (audit 2026-12-25). It carries a draft's marker and is never said to be approved.
//
// What compile() alone gives its meshes, and how an approved version does without it:
//  - a pair of doors drawn as one leaf (acs_door_pair) is read from the file's
//    acs_opening_sources and acs_door_pair_id;
//  - the door casings, the dock finish and the joinery are fitted to the meshes' names and
//    boxes, so they need nothing more;
//  - the design's own furniture is drawn in detail in its own place and size, and the file's plain
//    boxes of it step aside while the furnished view is on, as a draft's do (owner 2026-12-24);
//    the file's light fittings are not drawn again, and no floor finish is laid over its floors;
//  - the site's surfaces, pools and gates are the file's: the site band adds only the wall the
//    site states, its piers, the cars, the planting and the bay lines.
// Presentation only: nothing here writes to the version, its model or its files.
import { THREE, MAT, TEXMAP, getMat, matCache } from '../core/viewer.js';
import { draftGLB, embeddedGLB, nodeIdentity } from '../core/approved-gltf.mjs';
import { STAIR_STONE, stairPart } from '../core/stair-parts.mjs';
import { givenNames, stageBuilding } from './staging-plan.mjs';
import { openedBuilding, showApprovedModel } from '../ui/workspace-ui-wiring.js';

let approvedStudioTicket=0;

function approvedStudioError(message,code,cause){
  return Object.assign(new Error(message),{code,...(cause?{cause}:{})});
}
// The file names a room's plate and ceiling pieces «plate_0», «ceil_0»…; the studio «plate»,
// «plate1», «ceil», «ceil1»… (its storey cut opens the ceilings by that name). The file's own
// name stays in userData.acs_approved.name.
export function approvedStudioName(name){
  const parts=String(name||'').split('|'),detail=/^(plate|ceil)_(\d+)$/.exec(parts[3]||'');
  if(parts[0]!=='FLOOR'||!detail||parts.length!==4)return String(name||'');
  return [...parts.slice(0,3),detail[1]+(Number(detail[2])?String(Number(detail[2])):'')].join('|');
}
// A pair of doors the file draws as one leaf: its two openings, as compile() writes them.
function approvedStudioDoorPair(extras,identity){
  const sources=Array.isArray(extras?.acs_opening_sources)?extras.acs_opening_sources:[];
  if(identity.kind!=='DOOR'||sources.length<2)return null;
  const hosts=sources.filter(s=>s&&typeof s.room_id==='string'&&Number.isInteger(s.opening_index))
    .map(s=>({room_id:s.room_id,door_id:typeof s.opening_id==='string'?s.opening_id:null,door_index:s.opening_index}));
  if(hosts.length<2)return null;
  const declared=typeof extras.acs_door_pair_id==='string'&&extras.acs_door_pair_id?extras.acs_door_pair_id:null;
  return {pair_id:declared||sources.map(s=>String(s.node_name||'')).join('+'),floor_key:identity.level===null?null:'F'+identity.level,hosts};
}
// Texture coordinates in metres over `scale` (the studio's metres per repeat for the material,
// TEXMAP): the file gives each face 0..1. Read per triangle (how many metres one unit of u and v
// spans on it) and written as a new attribute: the file's own coordinates, which its parts may
// share, are never changed, nor are its positions, normals or indices.
export function approvedStudioMetreUV(geometry,scale){
  const uv=geometry?.getAttribute?.('uv'),pos=geometry?.getAttribute?.('position');
  if(!uv||!pos||!(scale>0))return false;
  const n=uv.count,out=new Float32Array(n*2),seen=new Uint8Array(n),index=geometry.index;
  const count=index?index.count:pos.count,at=k=>index?index.getX(k):k;
  for(let k=0;k+2<count;k+=3){
    const i0=at(k),i1=at(k+1),i2=at(k+2);
    if(seen[i0]&&seen[i1]&&seen[i2])continue;
    const ex=pos.getX(i1)-pos.getX(i0),ey=pos.getY(i1)-pos.getY(i0),ez=pos.getZ(i1)-pos.getZ(i0);
    const fx=pos.getX(i2)-pos.getX(i0),fy=pos.getY(i2)-pos.getY(i0),fz=pos.getZ(i2)-pos.getZ(i0);
    const du1=uv.getX(i1)-uv.getX(i0),dv1=uv.getY(i1)-uv.getY(i0),du2=uv.getX(i2)-uv.getX(i0),dv2=uv.getY(i2)-uv.getY(i0);
    const det=du1*dv2-du2*dv1;
    if(!(Math.abs(det)>1e-12))continue;
    // dP/du and dP/dv on this triangle: the metres one unit of u and of v spans
    const su=Math.hypot(ex*dv2-fx*dv1,ey*dv2-fy*dv1,ez*dv2-fz*dv1)/Math.abs(det)/scale;
    const sv=Math.hypot(fx*du1-ex*du2,fy*du1-ey*du2,fz*du1-ez*du2)/Math.abs(det)/scale;
    for(const i of [i0,i1,i2])if(!seen[i]){out[2*i]=uv.getX(i)*su;out[2*i+1]=uv.getY(i)*sv;seen[i]=1;}
  }
  for(let i=0;i<n;i++)if(!seen[i]){out[2*i]=uv.getX(i);out[2*i+1]=uv.getY(i);}
  geometry.setAttribute('uv',new THREE.BufferAttribute(out,2));
  return true;
}
// The file's names of a room's own pieces, when the file holds every one of them where the room's
// plan puts it and at its size; null when one is missing or elsewhere, or when none has a detailed
// shape: the room then stays as the file draws it. `boxes`: each name's box in the file, all its
// parts together.
export function approvedStudioPieces(room,boxes){
  const names=givenNames(room.level,room.roomId,room.objects,room.w,room.d),near=(p,q)=>Math.abs(p-q)<.2;
  for(const [name,[a,b,c,d]] of names){
    const box=boxes.get(name);
    if(!box||!near(box.min.x-room.x,a)||!near(box.max.x-room.x,c)||!near(box.min.z-room.z,b)||!near(box.max.z-room.z,d))return null;
  }
  return names.size?[...names.keys()]:null;
}
// The furnished rooms of an approved version: the tour's rules (stageBuilding), each room on the
// file's floor and under its ceiling. The design's own pieces are drawn in the place of the file's
// plain ones, whose names are in `hide`. ui/approved-viewer.mjs approvedStaging (the account's own
// viewer, not on this route) leaves such rooms as the file draws them; the studio also keeps its
// plastered ceiling under the file's slab, as on every model it shows.
function approvedStudioStage(building,parts,built,childBeds){
  const plan=stageBuilding(building,{childBeds}),rooms=[],hide=[],boxes=new Map(),part=new THREE.Box3();
  const slabs=parts.filter(p=>p.identity.kind==='FLOOR').map(p=>p.mesh);
  const over=[...slabs,...parts.filter(p=>p.identity.kind==='ROOF').map(p=>p.mesh)];
  const probe=new THREE.Raycaster(),from=new THREE.Vector3(),down=new THREE.Vector3(0,-1,0),up=new THREE.Vector3(0,1,0),normal=new THREE.Vector3();
  for(const mesh of over)mesh.updateMatrixWorld(true);
  // the file's floor under a room (its top face), and the first slab or roof over it
  const floorAt=(x,z,y)=>{probe.set(from.set(x,y+1.5,z),down);probe.far=6;
    for(const hit of probe.intersectObjects(slabs,false))if(hit.face&&normal.copy(hit.face.normal).transformDirection(hit.object.matrixWorld).y>.5)return hit.point.y;return null;};
  const ceilingAt=(x,z,y)=>{probe.set(from.set(x,y+.05,z),up);probe.far=30;const hit=probe.intersectObjects(over,false)[0];return hit?hit.point.y:null;};
  for(const {mesh,identity} of parts)if(identity.kind==='OBJ'){
    part.setFromObject(mesh);boxes.has(mesh.name)?boxes.get(mesh.name).union(part):boxes.set(mesh.name,part.clone());
  }
  const working=room=>room.furnished||[room.racks,room.stations].some(list=>Array.isArray(list)&&list.length);
  const on=room=>!built||room.x>=built[0]-.5&&room.z>=built[1]-.5&&room.x+room.w<=built[2]+.5&&room.z+room.d<=built[3]+.5;
  for(const entry of plan.rooms){
    const room=entry.room;
    if(working(room)||!on(room))continue;
    const pieces=room.objects?.length?approvedStudioPieces(room,boxes):[];
    if(!pieces)continue;
    hide.push(...pieces);
    const cx=room.x+room.w/2,cz=room.z+room.d/2,found=floorAt(cx,cz,room.y);
    const y=Number.isFinite(found)&&Math.abs(found-room.y)<1.2?found:room.y,top=ceilingAt(cx,cz,y);
    const h=Number.isFinite(top)&&top-y>1.8?top-y:room.h;
    const items=entry.items.filter(item=>!(item.given&&item.point!=null)&&!(item.finish&&item.kind!=='ceiling'))
      .map(item=>!item.ceiling?item:{...item,y:['downlight','ceiling_lamp'].includes(item.kind)?h-.012:h-(room.h-item.y)});
    // no light point of the design is drawn as a fitting here: none of its markers steps aside
    const {lights,...rest}=entry;
    if(items.length)rooms.push({...rest,given:0,room:{...room,y,h},items});
  }
  return {...plan,rooms,hide,illustrative:rooms.some(r=>r.items.some(i=>i.illustrative)),site:[]};
}
// The approved record the studio adopts (ui/workspace-ui-wiring.js showApprovedModel).
function approvedStudioRecord(gltf,building,revisionId,draft){
  const nodes=Array.isArray(gltf.parser?.json?.nodes)?gltf.parser.json.nodes:[];
  const found=[];
  gltf.scene.updateMatrixWorld(true);
  gltf.scene.traverse(o=>{if(o.isMesh)found.push(o);});
  if(!found.length)throw approvedStudioError('لم يتضمن ملف المجسّم عناصر قابلة للعرض.','APPROVED_MODEL_EMPTY');
  const group=new THREE.Group();group.name='BUILDING';
  group.userData[draft?'acs_draft_model':'acs_approved_model']={revision_id:revisionId};
  const parts=[],sources=new Set(),pieces=[],built=new THREE.Box3(),box=new THREE.Box3();
  let pools=0,stairs=false,plane=null,groundBottom=Infinity,groundTop=-Infinity;
  for(const mesh of found){
    const ref=gltf.parser.associations?.get(mesh),node=nodes[ref?.nodes]||{};
    const original=String(node.name??mesh.userData?.name??mesh.name??'');
    const extras=node.extras&&typeof node.extras==='object'?node.extras:{};
    const identity=nodeIdentity(original),site=identity.kind==='SITE';
    const source=Array.isArray(mesh.material)?mesh.material[0]:mesh.material;
    if(source)sources.add(source);
    const [base,given=null]=String(source?.name||'').split('@'),stair=stairPart(original,extras);
    const tint=given||(stair&&base==='concrete_m'?STAIR_STONE:null);
    // the same world place: attach() keeps it (the file's nodes carry no transform)
    group.attach(mesh);
    mesh.name=approvedStudioName(original);
    mesh.userData={acs_approved:{name:original,kind:identity.kind,level:identity.level,room:identity.room,site}};
    const pair=approvedStudioDoorPair(extras,identity);
    if(pair)mesh.userData.acs_door_pair=pair;
    if(TEXMAP[base])approvedStudioMetreUV(mesh.geometry,TEXMAP[base][1]);
    const glass=!!source?.transparent;
    mesh.castShadow=!glass&&!site&&identity.kind!=='LIGHT';mesh.receiveShadow=true;
    parts.push({mesh,identity,base,tint,studio:Object.hasOwn(MAT,base),source});
    box.setFromObject(mesh);
    if(site){
      if(identity.room==='plane'&&original.startsWith('SITE|GROUND|')){plane||=mesh;groundBottom=Math.min(groundBottom,box.min.y);groundTop=Math.max(groundTop,box.max.y);}
      if(original.split('|')[1]==='pool')pools++;
    }else built.union(box);
    // the file's own furniture: no view stands inside a piece of it (stairs are walked on)
    stairs||=stair;
    if((identity.kind==='FURN'||identity.kind==='OBJ')&&identity.level!==null&&!stair&&box.max.y-box.min.y>.25)
      pieces.push({floor:'F'+identity.level,kind:identity.kind,minX:box.min.x,maxX:box.max.x,minY:box.min.y,maxY:box.max.y,minZ:box.min.z,maxZ:box.max.z});
  }
  const plan=built.isEmpty()?null:[built.min.x,built.min.z,built.max.x,built.max.z];
  // A material the studio has no palette entry for keeps the file's values, in the same cache
  // (so a rebuild releases it, and the layers' colours and the clipping reach it).
  const fileMaterial=part=>{
    const key='approved:'+part.source.name;
    if(matCache[key])return matCache[key];
    const m=part.source.clone();
    m.userData={matName:part.base||'approved',tint:part.tint,approvedFile:true};
    matCache[key]=m;
    return m;
  };
  return {
    revisionId,draft,building,group,parts,pieces,pools,stairs,plane,
    // where the file's plot is open over what comes up from a basement (an older file says nothing: it is closed)
    openings:gltf.parser?.json?.scenes?.[gltf.parser.json.scene??0]?.extras?.acs_ground_openings,
    // the presentation ground lies under the file's plot, as the account's viewer lays its own
    groundY:Number.isFinite(groundBottom)?groundBottom-.035:null,
    siteTop:Number.isFinite(groundTop)?groundTop:-.1,
    build(){
      for(const part of parts)part.mesh.material=part.studio?getMat(part.base,part.tint):part.source?fileMaterial(part):getMat('wall');
      return group;
    },
    stage(model,childBeds){return approvedStudioStage(model,parts,plan,childBeds);},
    release(){for(const m of sources)m.dispose?.();sources.clear();},
  };
}
function approvedStudioDrop(...roots){
  for(const root of roots)root?.traverse(o=>{if(o.isMesh){o.geometry?.dispose?.();for(const m of [].concat(o.material||[]))m?.dispose?.();}});
}
export async function setApprovedModel({glb,building,revisionId}={}){
  if(!(glb instanceof ArrayBuffer)||!glb.byteLength)throw approvedStudioError('ملف المجسّم للنسخة المعتمدة غير صالح.','APPROVED_GLB_INVALID');
  if(!building||typeof building!=='object'||!Array.isArray(building.levels))throw approvedStudioError('نموذج النسخة المعتمدة غير صالح.','APPROVED_BUILDING_INVALID');
  if(typeof revisionId!=='string'||!revisionId)throw approvedStudioError('رقم النسخة المعتمدة مفقود.','APPROVED_REVISION_MISSING');
  return approvedStudioShow(glb,building,revisionId,false);
}
async function approvedStudioShow(glb,building,revisionId,draft){
  const ticket=++approvedStudioTicket,before=openedBuilding;
  // the reader is fetched on first use only: the visitor's own studio never waits on it
  const {GLTFLoader}=await import('three/addons/loaders/GLTFLoader.js');
  let gltf;
  try{gltf=await new GLTFLoader().parseAsync(glb,'');}
  catch(cause){throw approvedStudioError('تعذّرت قراءة ملف المجسّم لهذه النسخة.','MODEL_UNREADABLE',cause);}
  // a later call wins, or a building opened while this file was read: it is released unseen
  if(ticket!==approvedStudioTicket||openedBuilding!==before){approvedStudioDrop(gltf.scene);return {shown:false,revision_id:revisionId,reason:'SUPERSEDED'};}
  let record;
  try{
    record=approvedStudioRecord(gltf,structuredClone(building),revisionId,draft);
    showApprovedModel(record);
  }catch(error){
    // a file that never reached the scene is released; one the scene shows stays as it is
    if(!record?.group.parent){approvedStudioDrop(gltf.scene,record?.group);record?.release();}
    throw error;
  }
  return {shown:true,revision_id:revisionId,meshes:record.parts.length,pools:record.pools};
}
// The signed-in member's approved version (ui/member-studio.mjs): the account's 3D file as it
// arrived (its glTF, already checked against its receipt: core/approved-files.mjs), made a binary
// glTF only when its marker names this version and its receipt's hashes (core/approved-gltf.mjs,
// as the account's viewer reads it), then shown as above. A receipt is required.
export async function setApprovedGLTF({gltf,receipt,building,revisionId}={}){
  if(!(gltf instanceof Uint8Array)||!gltf.byteLength||!receipt||typeof receipt!=='object')throw approvedStudioError('ملف المجسّم للنسخة المعتمدة غير صالح.','APPROVED_GLB_INVALID');
  let glb;
  try{glb=embeddedGLB(gltf,revisionId,receipt);}
  catch(cause){throw approvedStudioError(cause?.message||'ملف المجسّم لا يطابق النسخة المختارة.','APPROVED_GLB_INVALID',cause);}
  return setApprovedModel({glb,building,revisionId});
}
// The signed-in member's draft: the server's drawing of its saved plan (gltf: the file's own object,
// read with that plan), shown when its marker names this version and the plan it was drawn from.
export async function setDraftGLTF({gltf,building,revisionId,modelHash}={}){
  if(!building||typeof building!=='object'||!Array.isArray(building.levels))throw approvedStudioError('نموذج المسودة غير صالح.','DRAFT_BUILDING_INVALID');
  let glb;
  try{glb=draftGLB(gltf,revisionId,modelHash);}
  catch(cause){throw approvedStudioError(cause?.message||'ملف المجسّم لا يطابق النسخة المختارة.','DRAFT_GLB_INVALID',cause);}
  return approvedStudioShow(glb,building,revisionId,true);
}
window.ACS=window.ACS||{};
window.ACS.setApprovedModel=setApprovedModel;
window.ACS.setApprovedGLTF=setApprovedGLTF;
window.ACS.setDraftGLTF=setDraftGLTF;
