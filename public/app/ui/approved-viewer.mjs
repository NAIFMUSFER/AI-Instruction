import * as THREE from 'three';
import {frameBounds} from '../render/frame-bounds.mjs';
import {floorLabel as storeyName,roomNameFromId} from '../core/plan-labels.mjs';
export {frameBounds};
import {attachAlbumViews} from './album-views.mjs';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {realismTier,solarPosition,sunDirection,northFacing,sunLight,fitShadow,createSky,createLook,classifyDesignerPart,classifyApprovedPart,createAmbientOcclusion,createStill,TIER_ORDER} from '../render/realism.mjs';

// Convert the compiler's self-contained glTF buffer into GLB in memory. The
// loader receives no external URI and therefore needs no additional CSP origin.
// Audit 2026-11-29 (PERF-01): Uint8Array.from over atob with a mapping function froze the main thread
// for 3.9 s on the 14.8 MB warehouse model. The native decoder where the browser
// has one, else a plain loop over the binary string (several times faster).
export function decodeBase64(text){
  if(typeof Uint8Array.fromBase64==='function')return Uint8Array.fromBase64(text);
  const binary=atob(text),out=new Uint8Array(binary.length);
  for(let i=0;i<binary.length;i++)out[i]=binary.charCodeAt(i);
  return out;
}

function glbFromDocument(document, revisionId, receipt) {
  const marker=document.extras?.acs_plan_baseline;
  if(marker?.revision_id!==revisionId || (receipt && ['revision_id','model_hash','content_hash','source_map_hash','provenance_hash'].some(key=>marker[key]!==receipt[key])))throw new Error('ملف 3D لا يطابق النسخة المختارة.');
  if(document.buffers?.length!==1||document.images?.length||document.extensionsRequired?.length)throw new Error('تركيب ملف 3D غير مدعوم في العارض.');
  const buffer=document.buffers[0], prefix='data:application/octet-stream;base64,';
  if(typeof buffer.uri!=='string'||!buffer.uri.startsWith(prefix))throw new Error('ملف 3D يجب أن يحتوي بياناته كاملة.');
  const raw=decodeBase64(buffer.uri.slice(prefix.length));
  if(raw.length!==buffer.byteLength||raw.length>24*1024*1024)throw new Error('حجم بيانات 3D غير صالح.');
  delete buffer.uri;
  const json=new TextEncoder().encode(JSON.stringify(document)), jsonSize=(json.length+3)&~3, binSize=(raw.length+3)&~3;
  const out=new Uint8Array(12+8+jsonSize+8+binSize), view=new DataView(out.buffer);
  view.setUint32(0,0x46546c67,true);view.setUint32(4,2,true);view.setUint32(8,out.length,true);
  view.setUint32(12,jsonSize,true);view.setUint32(16,0x4e4f534a,true);out.fill(32,20,20+jsonSize);out.set(json,20);
  view.setUint32(20+jsonSize,binSize,true);view.setUint32(24+jsonSize,0x004e4942,true);out.set(raw,28+jsonSize);
  return out.buffer;
}

export function embeddedGLB(bytes, revisionId, receipt=null) {
  return glbFromDocument(JSON.parse(new TextDecoder().decode(bytes)), revisionId, receipt);
}

const VIEW_LABELS={exterior:'منظور خارجي',aerial:'من الأعلى',street:'مستوى الشارع',interior:'داخل الفراغ',cutaway:'قص الدور',detail:'تفصيل قريب'};
const KIND_LABELS={WALL:'جدار',FLOOR:'أرضية',ROOF:'سقف',DOOR:'باب',WINDOW:'نافذة',FURN:'عنصر',MEP:'خدمة',SITE:'موقع'};
// A pool, garden, deck or path on the plot (compiler extras acs_site_feature) is
// named as the owner named it («الحديقة الخلفية»), else by its kind.
const SITE_FEATURE_WORDS={pool:'مسبح',green:'حديقة',deck:'سطح خارجي',paving:'أرضية مرصوفة',gate:'بوابة'};
export function siteFeatureTitle(feature){
  const name=typeof feature?.name==='string'?feature.name.trim().slice(0,80):'';
  return name||(Object.hasOwn(SITE_FEATURE_WORDS,String(feature?.kind))?SITE_FEATURE_WORDS[feature.kind]:'الموقع');
}
export function nodeIdentity(name){
  const parts=String(name||'').split('|'),match=/^F(-?\d+)$/.exec(parts[1]||'');
  return {name:String(name||''),kind:parts[0],level:match?Number(match[1]):null,room:parts[2]||null};
}
const objectSourceKeys=['collection','element_id','kind','level_index','room_id','template'];
function objectSourceKey(source){
  if(!source||typeof source!=='object'||Array.isArray(source)||Object.keys(source).sort().join('|')!==objectSourceKeys.join('|'))return null;
  if(source.kind!=='element'||source.collection!=='objects'||!Number.isSafeInteger(source.level_index))return null;
  if(!['template','room_id','element_id'].every(key=>typeof source[key]==='string'&&source[key].trim()&&[...source[key]].length<=160))return null;
  return JSON.stringify([source.template,source.level_index,source.room_id,source.collection,source.element_id]);
}
// A displayed name is not mutation authority. The bytes and the receipt must
// agree before explicit compiler source extras can identify a canonical object.
export async function approvedObjectSources(bytes,marker,receipt,revisionId){
  const empty=()=>new Map();
  if(!receipt||marker?.revision_id!==revisionId||!Array.isArray(receipt.source_map)||receipt.source_map.length>50000||!globalThis.crypto?.subtle)return empty();
  for(const key of ['revision_id','model_hash','content_hash','provenance_hash','source_map_hash'])if(!marker[key]||receipt[key]!==marker[key])return empty();
  const digest=async value=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',value)),byte=>byte.toString(16).padStart(2,'0')).join('');
  try{
    if(await digest(bytes)!==receipt.artifact_sha256)return empty();
    const canonical=JSON.stringify(receipt.source_map,(_,value)=>value&&typeof value==='object'&&!Array.isArray(value)?Object.fromEntries(Object.keys(value).sort().map(key=>[key,value[key]])):value);
    if(await digest(new TextEncoder().encode(canonical))!==marker.source_map_hash)return empty();
    const result=new Map(),ids=new Set();
    for(const row of receipt.source_map){
      if(typeof row?.source_id!=='string'||!row.source_id||ids.has(row.source_id))return empty();ids.add(row.source_id);
      const key=objectSourceKey(row.source);if(!key)continue;
      if(result.has(key))return empty();
      result.set(key,{source_id:row.source_id,source:{...row.source}});
    }
    return result;
  }catch(error){return empty();}
}
export function objectSourceFromExtras(extras,sources){
  const key=objectSourceKey(extras?.acs_object_source),row=key&&sources.get(key),repeat=extras?.acs_object_repeat_index;
  if(!row||!Number.isSafeInteger(repeat)||repeat<0)return null;
  return {source_id:row.source_id,source:{...row.source},repeat_index:repeat};
}
// One derived assembly may be serialized as many meshes. Group only the exact
// compiler identity, preserving level and owner; this is not a new canonical ID.
export function detailGroupKey(name){
  const parts=String(name||'').split('|');
  const rack=parts[0]==='FURN'&&/^(?:rack|goods|post|beam)(\d+)r(\d+)(?:L\d+(?:s\d+)?|p\d+)?$/.exec(parts[3]||'');
  return rack?[...parts.slice(0,3),'rack'+rack[1]+'r'+rack[2]].join('|'):String(name||'');
}
// The viewer's quality from a realism tier (render/realism.mjs).
function qualityOf(tier){return {name:tier.label,pixelRatio:tier.pixelRatio,shadow:tier.shadow};}
export function chooseQuality(sampleMs=0){
  // Conservative initial quality; only measured slow frames reduce it.
  return sampleMs>45?{name:'اقتصادي',pixelRatio:1,shadow:512}:{name:'متوازن',pixelRatio:1.5,shadow:1024};
}
// A burst of input owns one display-frame callback. Once input finishes, only
// a reduced-quality preview needs one more draw at the settled quality.
function cameraFrameQueue(canDraw,needsPreview,paint){
  let frame=0,timer=0;
  function cancel(){
    cancelAnimationFrame(frame);clearTimeout(timer);frame=0;timer=0;
  }
  function request(){
    clearTimeout(timer);timer=0;
    if(frame||!canDraw())return;
    frame=requestAnimationFrame(()=>{
      frame=0;
      if(!canDraw())return;
      const preview=needsPreview();
      paint(preview);
      if(preview)timer=setTimeout(()=>{
        timer=0;
        if(canDraw())paint(false);
      },240);
    });
  }
  return {request,cancel};
}
// Keep every canonical mesh, index, material color, and alpha mask during
// movement. Cache vertex-lit materials only for the duration of this mount.
function orbitPreview(meshes,optional){
  const materials=new Map();
  function lightweight(source){
    if(!source.isMeshStandardMaterial)return source;
    if(!materials.has(source)){
      const material=new THREE.MeshLambertMaterial({
        color:source.color,emissive:source.emissive,emissiveIntensity:source.emissiveIntensity,
        map:source.userData.acsAssumedFinish?null:source.map,alphaMap:source.alphaMap,
        alphaTest:source.alphaTest,transparent:source.transparent,opacity:source.opacity,
        side:source.side,depthWrite:source.depthWrite,vertexColors:source.vertexColors,
        clippingPlanes:source.clippingPlanes,
      });
      materials.set(source,material);
    }
    return materials.get(source);
  }
  return {
    draw(renderer,scene,camera){
      const hidden=optional.filter(object=>object.visible),restored=[];
      const shadows=renderer.shadowMap.enabled;
      try{
        renderer.shadowMap.enabled=false;
        for(const object of hidden)object.visible=false;
        for(const mesh of meshes){
          if(!mesh.visible)continue;
          const source=mesh.material;restored.push([mesh,source]);
          mesh.material=Array.isArray(source)?source.map(lightweight):lightweight(source);
        }
        renderer.render(scene,camera);
      }finally{
        for(const [mesh,source] of restored)mesh.material=source;
        for(const object of hidden)object.visible=true;
        renderer.shadowMap.enabled=shadows;
      }
    },
    dispose(){materials.forEach(material=>material.dispose());materials.clear();}
  };
}
function releaseObject(root){
  const geometry=new Set(),materials=new Set(),textures=new Set();
  root.traverse(object=>{if(object.geometry)geometry.add(object.geometry);for(const material of object.material?(Array.isArray(object.material)?object.material:[object.material]):[]){materials.add(material);for(const value of Object.values(material))if(value?.isTexture)textures.add(value);}});
  geometry.forEach(value=>value.dispose());textures.forEach(value=>value.dispose());materials.forEach(value=>value.dispose());
}
const finishTileMetres = .6;
export function floorFinishUVs(geometry, worldMatrix) {
  const positions=geometry.getAttribute('position');
  const uv=new THREE.Float32BufferAttribute(new Float32Array(positions.count*2),2);
  const point=new THREE.Vector3();
  for(let i=0;i<positions.count;i++){
    point.fromBufferAttribute(positions,i).applyMatrix4(worldMatrix);
    uv.setXY(i,point.x/finishTileMetres,point.z/finishTileMetres);
  }
  return uv;
}
function lineSet(values,color,opacity){
  const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(values,3));
  const line=new THREE.LineSegments(geometry,new THREE.LineBasicMaterial({color,transparent:true,opacity,depthWrite:false}));
  line.userData.presentationOnly=true;return line;
}
// Which storey's rooms are named. One chosen floor: that floor. Every floor in
// the cutaway: the storey the cut passes through. Every floor from outside or
// above: the top storey, the one actually seen; lower storeys are hidden by it.
export function labelLevel(floor,preset,storeys,clip){
  if(floor!==null)return floor;
  if(!storeys.length)return null;
  if(preset==='cutaway'){
    const cut=storeys.filter(row=>row.min<=clip+1e-6).sort((a,b)=>b.min-a.min)[0];
    return (cut||[...storeys].sort((a,b)=>a.min-b.min)[0]).index;
  }
  return Math.max(...storeys.map(row=>row.index));
}
// Greedy screen placement: the kept (selected) room first, then larger rooms;
// a name whose box would touch one already placed is left out.
// candidates: [{x,y,w,h,area,keep}] centred screen boxes in px; returns shown indices.
export function declutterLabels(candidates,gap=4){
  const order=candidates.map((_,index)=>index).sort((a,b)=>(candidates[b].keep===true)-(candidates[a].keep===true)||candidates[b].area-candidates[a].area||a-b);
  const placed=[],shown=new Set();
  for(const index of order){
    const c=candidates[index],box={left:c.x-c.w/2-gap/2,right:c.x+c.w/2+gap/2,top:c.y-c.h/2-gap/2,bottom:c.y+c.h/2+gap/2};
    if(c.keep!==true&&placed.some(p=>box.left<p.right&&box.right>p.left&&box.top<p.bottom&&box.bottom>p.top))continue;
    placed.push(box);shown.add(index);
  }
  return shown;
}
function element(tag,text,host,className){const node=document.createElement(tag);if(text!=null)node.textContent=text;if(className)node.className=className;if(host)host.append(node);return node;}

export async function showApprovedGLTF(container, bytes, revisionId, options={}) {
  const current=options.isCurrent||(()=>true);
  const original=JSON.parse(new TextDecoder().decode(bytes));
  const buffer=glbFromDocument(original,revisionId,options.receipt);
  const marker=original.extras.acs_plan_baseline;
  const objectSources=await approvedObjectSources(bytes,marker,options.receipt,revisionId);
  if(!current())return()=>{};
  const gltf=await new GLTFLoader().parseAsync(buffer,'');
  if(!current()){releaseObject(gltf.scene);return()=>{};}
  const scene=new THREE.Scene();scene.background=new THREE.Color('#dce5e9');scene.add(gltf.scene);
  const bounds=new THREE.Box3().setFromObject(gltf.scene);
  if(bounds.isEmpty()){releaseObject(gltf.scene);throw new Error('لم يتضمن الملف عناصر قابلة للعرض.');}
  const center=bounds.getCenter(new THREE.Vector3()),size=bounds.getSize(new THREE.Vector3()),extent=Math.max(size.x,size.y,size.z,1);
  const camera=new THREE.PerspectiveCamera(43,1,Math.max(.015,extent/10000),extent*40);
  const meshes=[],levels=new Map(),roomBounds=new Map(),groups=new Map(),built=new THREE.Box3(),envelope=new THREE.Box3(),kinds=new Set(),obstacles=[];let triangles=0;
  // Site features (a pool dug into the plot, a lawn on it) are not where the ground is:
  // the context ground and the scale grid keep to the plot and the building.
  const grounded=new THREE.Box3();
  gltf.scene.updateMatrixWorld(true);
  // One clipping plane always exists on the artifact materials, so entering or
  // leaving the cutaway never recompiles them, and cut parts stop casting shadows.
  const clipOff=bounds.max.y+1e4,clipPlane=new THREE.Plane(new THREE.Vector3(0,-1,0),clipOff),clipPlanes=[clipPlane];
  gltf.scene.traverse(object=>{
    if(!object.isMesh)return;
    const association=gltf.parser.associations.get(object);
    const name=original.nodes?.[association?.nodes]?.name||object.userData.name||object.name;
    const identity=nodeIdentity(name),box=new THREE.Box3().setFromObject(object);
    object.userData.acsViewerIdentity=identity;
    object.userData.acsOptionalWallFinish=original.nodes?.[association?.nodes]?.extras?.acs_optional_wall_finish;
    const siteFeature=original.nodes?.[association?.nodes]?.extras?.acs_site_feature;
    object.userData.acsSiteFeature=identity.kind==='SITE'&&siteFeature&&typeof siteFeature==='object'?siteFeature:null;
    if(!object.userData.acsSiteFeature)grounded.union(box);
    const source=objectSourceFromExtras(original.nodes?.[association?.nodes]?.extras,objectSources);
    object.userData.acsApprovedObjectSource=source;
    const groupKey=source?'source|'+source.source_id+'|'+source.repeat_index:detailGroupKey(name);object.userData.acsDetailGroup=groupKey;
    if(!groups.has(groupKey))groups.set(groupKey,[]);groups.get(groupKey).push(object);
    object.castShadow=true;object.receiveShadow=true;meshes.push(object);kinds.add(identity.kind);
    if(identity.kind!=='SITE')built.union(box);
    if(identity.kind==='WALL')envelope.union(box);
    if(['FURN','OBJ','SAFETY'].includes(identity.kind))obstacles.push({level:identity.level,box});
    triangles+=(object.geometry.index?.count||object.geometry.attributes.position?.count||0)/3;
    if(identity.level!==null){
      if(!levels.has(identity.level))levels.set(identity.level,new THREE.Box3());levels.get(identity.level).union(box);
      if(identity.room&&identity.room!=='slab'){
        const key=identity.level+'|'+identity.room;if(!roomBounds.has(key))roomBounds.set(key,{identity,box:new THREE.Box3()});roomBounds.get(key).box.union(box);
      }
    }
    // Keep supplied colors/alpha/roughness and UVs: these are the exact artifact's
    // materials. Lighting/environment is presentation only, never model data.
    for(const material of Array.isArray(object.material)?object.material:[object.material]){
      if(!material.isMeshStandardMaterial)continue;
      // Reflection strength and shadow clipping are presentation settings.
      material.envMapIntensity=material.transparent?1.3:.75;material.clippingPlanes=clipPlanes;material.clipShadows=true;
      if(material.transparent)material.depthWrite=false;
    }
  });
  if(built.isEmpty())built.copy(bounds);
  if(envelope.isEmpty())envelope.copy(built);
  const builtCenter=built.getCenter(new THREE.Vector3()),builtSize=built.getSize(new THREE.Vector3());
  // Entrance side: exterior doors on the building perimeter decide which facade
  // the hero/street cameras face. This only chooses a camera; it adds no geometry.
  const facade={px:0,nx:0,pz:0,nz:0};
  for(const mesh of meshes){
    if(mesh.userData.acsViewerIdentity.kind!=='DOOR')continue;
    const box=new THREE.Box3().setFromObject(mesh),span=box.getSize(new THREE.Vector3()),area=Math.max(span.x,span.z)*span.y,near=.65;
    if(span.x<span.z){if(Math.abs(box.max.x-envelope.max.x)<near)facade.px+=area;if(Math.abs(box.min.x-envelope.min.x)<near)facade.nx+=area;}
    else{if(Math.abs(box.max.z-envelope.max.z)<near)facade.pz+=area;if(Math.abs(box.min.z-envelope.min.z)<near)facade.nz+=area;}
  }
  const facadeKey=Object.entries(facade).sort((a,b)=>b[1]-a[1])[0],frontKey=facadeKey[1]>0?facadeKey[0]:'pz';
  const front=new THREE.Vector3(frontKey==='px'?1:frontKey==='nx'?-1:0,0,frontKey==='pz'?1:frontKey==='nz'?-1:0),side=new THREE.Vector3(front.z,0,-front.x),up=new THREE.Vector3(0,1,0);
  // Edge articulation derived from the exact approved meshes (one draw per level).
  const edgeLines=new Map();let edgeSegments=0;
  if(triangles<=400000){
    const buckets=new Map(),point=new THREE.Vector3();
    for(const mesh of meshes){
      const identity=mesh.userData.acsViewerIdentity;if(identity.kind==='SITE'||identity.kind==='LIGHT')continue;
      const edges=new THREE.EdgesGeometry(mesh.geometry,30),positions=edges.attributes.position,key=identity.level===null?'all':String(identity.level);
      if(!buckets.has(key))buckets.set(key,[]);const values=buckets.get(key);
      for(let index=0;index<positions.count;index++){point.fromBufferAttribute(positions,index).applyMatrix4(mesh.matrixWorld);values.push(point.x,point.y,point.z);}
      edgeSegments+=positions.count/2;edges.dispose();
    }
    for(const [key,values]of buckets){const line=lineSet(values,0x1f2d36,.34);line.material.clippingPlanes=clipPlanes;line.renderOrder=2;scene.add(line);edgeLines.set(key,line);}
  }
  // Architectural dressing of elements that EXIST in the approved artifact: frames,
  // mullions and sills around approved windows, frames/handles/ribs on approved
  // doors. Plus two clearly labelled assumptions: a flat roof over the top floor
  // plate and two human scale figures at the entrance. None of it is selectable,
  // counted, exported or added to the approved mesh list.
  // Only the compiler's explicit canonical level kind identifies a roof. Names
  // such as roof_bedroom remain ordinary occupied spaces when no kind is declared.
  const roofLevels=new Set((Array.isArray(original.scenes?.[original.scene??0]?.extras?.acs_levels)?original.scenes[original.scene??0].extras.acs_levels:[])
    .filter(row=>Number.isSafeInteger(row?.index)&&row.kind==='roof'&&levels.has(row.index)).map(row=>row.index));
  const isRoofRow=row=>roofLevels.has(row.identity.level);
  const detailMaterials={
    frame:new THREE.MeshStandardMaterial({color:0x353c43,roughness:.36,metalness:.7}),
    timber:new THREE.MeshStandardMaterial({color:0x4b3019,roughness:.58,metalness:0}),
    metal:new THREE.MeshStandardMaterial({color:0xc2c7cc,roughness:.22,metalness:.92}),
    sill:new THREE.MeshStandardMaterial({color:0xd2cdc3,roughness:.86,metalness:0}),
    roof:new THREE.MeshStandardMaterial({color:0xd6d2c8,roughness:.93,metalness:0}),
    figure:new THREE.MeshStandardMaterial({color:0xf3f5f6,roughness:.9,metalness:0,transparent:true,opacity:.6,depthWrite:false})};
  for(const material of Object.values(detailMaterials)){material.clippingPlanes=clipPlanes;material.clipShadows=true;material.envMapIntensity=.75;}
  const detailBoxes=new Map(),detailObjects=[];let detailInstances=0,roofPieces=0;
  const put=(group,level,material,cx,cy,cz,sx,sy,sz)=>{
    if(!(sx>0&&sy>0&&sz>0))return;const key=group+'|'+(level===null?'all':level)+'|'+material;
    if(!detailBoxes.has(key))detailBoxes.set(key,[]);
    detailBoxes.get(key).push(new THREE.Matrix4().compose(new THREE.Vector3(cx,cy,cz),new THREE.Quaternion(),new THREE.Vector3(sx,sy,sz)));
  };
  if(meshes.length<=20000)for(const mesh of meshes){
    const identity=mesh.userData.acsViewerIdentity;if(identity.kind!=='WINDOW'&&identity.kind!=='DOOR')continue;
    const box=new THREE.Box3().setFromObject(mesh),d=box.getSize(new THREE.Vector3()),c=box.getCenter(new THREE.Vector3());
    const alongX=d.x>=d.z,width=alongX?d.x:d.z,thin=alongX?d.z:d.x;
    if(thin>width*.35||width<.3||d.y<.3)continue;   // only flat, axis-aligned openings are dressed
    const bar=THREE.MathUtils.clamp(Math.min(width,d.y)*.06,.045,.09);
    const at=(u,y,su,sy,sd,material)=>put('detail',identity.level,material,alongX?c.x+u:c.x,y,alongX?c.z:c.z+u,alongX?su:sd,sy,alongX?sd:su);
    if(identity.kind==='WINDOW'){
      const depth=Math.max(thin+.08,.12),panes=Math.max(1,Math.round(width/1.1));
      at(0,box.max.y-bar/2,width,bar,depth,'frame');at(0,box.min.y+bar/2,width,bar,depth,'frame');
      at(-width/2+bar/2,c.y,bar,d.y,depth,'frame');at(width/2-bar/2,c.y,bar,d.y,depth,'frame');
      for(let index=1;index<panes;index++)at(-width/2+width*index/panes,c.y,bar*.7,d.y-bar,depth*.8,'frame');
      if(d.y>1.7)at(0,box.min.y+d.y*.62,width-bar,bar*.7,depth*.8,'frame');
      at(0,box.min.y-.03,width+.14,.06,depth+.2,'sill');
    }else{
      const large=width>2.2,proud=Math.max(thin+.1,.27),jamb=bar*1.5,material=large?'frame':'timber';
      at(-width/2,c.y+jamb/4,jamb,d.y+jamb/2,proud,material);at(width/2,c.y+jamb/4,jamb,d.y+jamb/2,proud,material);at(0,box.max.y,width+jamb,jamb,proud,material);
      if(large){const ribs=Math.max(2,Math.floor(d.y/.55));for(let index=1;index<ribs;index++)at(0,box.min.y+d.y*index/ribs,width-jamb,.03,thin+.05,'frame');}
      else{at(width/2-.15,box.min.y+Math.min(1.02,d.y*.48),.16,.035,thin+.11,'metal');at(0,box.min.y+d.y*.5,width-.34,.028,thin+.02,'timber');}
    }
  }
  const roofLevel=levels.size?Math.max(...levels.keys()):null;
  if(roofLevel!==null&&!kinds.has('ROOF')&&!roofLevels.size){
    const top=levels.get(roofLevel).max.y;
    for(const mesh of meshes){
      const identity=mesh.userData.acsViewerIdentity;if(identity.kind!=='FLOOR'||identity.level!==roofLevel||!identity.name.includes('|slab|'))continue;
      const box=new THREE.Box3().setFromObject(mesh),d=box.getSize(new THREE.Vector3()),c=box.getCenter(new THREE.Vector3());
      put('roof',roofLevel,'roof',c.x,top+.11,c.z,d.x+.5,.22,d.z+.5);roofPieces++;
    }
  }
  const unitBox=new THREE.BoxGeometry(1,1,1);
  for(const [key,matrices]of detailBoxes){
    const [group,level,material]=key.split('|'),instances=new THREE.InstancedMesh(unitBox,detailMaterials[material],matrices.length);
    matrices.forEach((matrix,index)=>instances.setMatrixAt(index,matrix));instances.instanceMatrix.needsUpdate=true;
    instances.castShadow=true;instances.receiveShadow=true;instances.frustumCulled=false;instances.userData.presentationOnly=true;scene.add(instances);
    detailObjects.push({object:instances,group,level:level==='all'?null:Number(level)});if(group==='detail')detailInstances+=matrices.length;
  }
  const figures=new THREE.Group();figures.userData.presentationOnly=true;scene.add(figures);
  {
    const entrance=meshes.find(mesh=>mesh.userData.acsViewerIdentity.kind==='DOOR'&&onFront(mesh));
    if(entrance){
      const box=new THREE.Box3().setFromObject(entrance),c=box.getCenter(new THREE.Vector3());
      const clearOfDoor=Math.max(box.max.x-box.min.x,box.max.z-box.min.z)/2;
      // Beside the entrance, never in front of it: they give scale without hiding the door.
      for(const [offset,height]of [[clearOfDoor+1.1,1.76],[clearOfDoor+1.75,1.6]]){
        const foot=new THREE.Vector3(c.x,box.min.y,c.z).addScaledVector(front,1.5+(height-1.6)*2).addScaledVector(side,offset);
        const body=new THREE.Mesh(new THREE.CylinderGeometry(.13,.17,height-.26,14),detailMaterials.figure),head=new THREE.Mesh(new THREE.SphereGeometry(.11,14,10),detailMaterials.figure);
        body.position.set(foot.x,foot.y+(height-.26)/2,foot.z);head.position.set(foot.x,foot.y+height-.12,foot.z);
        for(const part of [body,head]){part.castShadow=true;part.receiveShadow=true;part.userData.presentationOnly=true;figures.add(part);}
      }
    }
  }
  let renderer;
  try{renderer=new THREE.WebGLRenderer({antialias:true,alpha:false,preserveDrawingBuffer:false});}
  catch(error){releaseObject(scene);throw new Error('العرض ثلاثي الأبعاد غير متاح في هذا المتصفح. يمكنك متابعة المخطط ثنائي الأبعاد والحفظ والتصدير.');}
  const gl=renderer.getContext(),debug=gl.getExtension('WEBGL_debug_renderer_info');
  const rendererName=String(debug?gl.getParameter(debug.UNMASKED_RENDERER_WEBGL):'unavailable'),software=/swiftshader|llvmpipe|software|microsoft basic render/i.test(rendererName);
  // Device tier (render/realism.mjs): resolution, shadow map, AO and water motion.
  const tierFor=name=>realismTier({software,override:name,maxTextureSize:renderer.capabilities.maxTextureSize,webgl2:renderer.capabilities.isWebGL2});
  let tier=tierFor(options.quality),quality=qualityOf(tier),disposed=false,lost=false,frame=0,transition=null,selected=null,currentPreset='exterior',ao=null,still=null,realOn=true;
  renderer.setPixelRatio(Math.min(globalThis.devicePixelRatio||1,quality.pixelRatio));
  renderer.outputColorSpace=THREE.SRGBColorSpace;renderer.toneMapping=THREE.ACESFilmicToneMapping;renderer.toneMappingExposure=.85;
  renderer.shadowMap.enabled=true;renderer.shadowMap.type=THREE.PCFSoftShadowMap;renderer.localClippingEnabled=true;
  // The artifact declares no north: the Riyadh sun path is turned so that the
  // default mid-afternoon sun lights the entrance facade obliquely.
  const north=northFacing(front,side);
  const sky=createSky(renderer,{sun:sunDirection(solarPosition(),north),size:tier.name==='high'?384:256});
  scene.environment=sky.environment;scene.background=sky.texture;scene.fog=new THREE.Fog(sky.fog,extent*4,extent*17);
  const hemisphere=new THREE.HemisphereLight(0xcfe2ff,0x8a7a62,.3);scene.add(hemisphere);
  const sun=new THREE.DirectionalLight(0xffffff,3);
  let sunHour=15.5;
  // A presentation sun, not a solar study: the artifact declares no north.
  function applySun(hour,skyToo=true){
    sunHour=THREE.MathUtils.clamp(Number(hour)||15.5,6,18);
    const direction=sunDirection(solarPosition({hour:sunHour}),north);
    sunLight(sun,direction);fitShadow(sun,bounds,direction,quality.shadow);
    if(skyToo){sky.update(direction);scene.environment=sky.environment;}
  }
  sun.castShadow=true;scene.add(sun,sun.target);applySun(sunHour,false);
  const fill=new THREE.DirectionalLight(0xcfe2ff,.2);fill.position.copy(center).addScaledVector(front,-extent).addScaledVector(side,-extent).addScaledVector(up,extent*.4);scene.add(fill);
  // One room lamp for the interior view only. It always exists (fixed light count,
  // no shader recompiles) and is off in every other view.
  const lamp=new THREE.PointLight(0xfff1dc,0,0,2);lamp.userData.presentationOnly=true;scene.add(lamp);
  // Context plane is explicitly separate; it is not selectable/exported/quantified.
  const ground=new THREE.Mesh(new THREE.CircleGeometry(extent*18,72),new THREE.MeshStandardMaterial({color:0xb4b7ae,roughness:.97,metalness:0,envMapIntensity:.35}));
  ground.rotation.x=-Math.PI/2;ground.position.set(center.x,(grounded.isEmpty()?bounds:grounded).min.y-.035,center.z);ground.receiveShadow=true;ground.userData.presentationOnly=true;scene.add(ground);
  // Scale cue: a metric reference grid around the building. Presentation only.
  const gridCell=Math.max(builtSize.x,builtSize.z)>60?5:1,gridMajor=gridCell*5,gridPad=Math.max(gridMajor,Math.ceil(Math.max(builtSize.x,builtSize.z)*.3/gridMajor)*gridMajor);
  const gx0=Math.floor((built.min.x-gridPad)/gridMajor)*gridMajor,gx1=Math.ceil((built.max.x+gridPad)/gridMajor)*gridMajor,gz0=Math.floor((built.min.z-gridPad)/gridMajor)*gridMajor,gz1=Math.ceil((built.max.z+gridPad)/gridMajor)*gridMajor;
  let siteTop=bounds.min.y;for(const mesh of meshes)if(mesh.userData.acsViewerIdentity.kind==='SITE'&&!mesh.userData.acsSiteFeature)siteTop=Math.max(siteTop,new THREE.Box3().setFromObject(mesh).max.y);
  const gridY=siteTop+.012,minor=[],major=[];
  for(let x=gx0;x<=gx1+1e-6;x+=gridCell)(Math.round(x/gridCell)%5===0?major:minor).push(x,gridY,gz0,x,gridY,gz1);
  for(let z=gz0;z<=gz1+1e-6;z+=gridCell)(Math.round(z/gridCell)%5===0?major:minor).push(gx0,gridY,z,gx1,gridY,z);
  const gridMinor=lineSet(minor,0x43535c,.13),gridMajorLines=lineSet(major,0x43535c,.3);scene.add(gridMinor,gridMajorLines);
  // Realistic surfaces (render/realism.mjs), reversible and in groups: walls follow
  // «ألوان الجدران», floor slabs the tile choice, the rest «خامات واقعية». The
  // approved meshes keep their geometry; only the material shown on them changes.
  const surfaces=createLook({tier,maxAnisotropy:renderer.capabilities.getMaxAnisotropy()}),floorSlabs=[];let eligibleWalls=0;
  for(const mesh of meshes){
    const identity=mesh.userData.acsViewerIdentity,material=mesh.material,roofLevel=roofLevels.has(identity.level);
    if(Array.isArray(material)||!material?.isMeshStandardMaterial)continue;
    const hinted=['plaster','industrial_cladding'].includes(mesh.userData.acsOptionalWallFinish)&&!material.transparent&&!material.map?mesh.userData.acsOptionalWallFinish:null;
    const choice=classifyApprovedPart({kind:identity.kind,material:material.name,finish:hinted,roofLevel});
    if(!choice||!surfaces.assign(mesh,choice.kind,{keepColor:choice.keepColor,group:choice.group}))continue;
    if(hinted&&choice.group==='walls')eligibleWalls++;
    if(choice.group==='floors'&&!roofLevel&&identity.name.includes('|slab|')&&!material.map)floorSlabs.push([mesh,choice.keepColor]);
  }
  surfaces.assign(ground,'desert',{group:'site'});
  // The scale grid reads as a drawing over a realistic ground: off until asked for.
  let gridOn=false;gridMinor.visible=gridMajorLines.visible=false;
  const edgeOpacity=on=>{for(const line of edgeLines.values())line.material.opacity=on?.14:.34;};edgeOpacity(true);
  // Sun and model are static: the shadow map is refreshed only when visibility
  // or the cut changes, not on every camera frame.
  renderer.shadowMap.autoUpdate=false;renderer.shadowMap.needsUpdate=true;
  const shell=element('div',null,null,'av-shell'),stage=element('div',null,shell,'av-stage');
  const canvas=renderer.domElement;canvas.tabIndex=0;canvas.setAttribute('aria-label','عرض تفاعلي للنسخة المعتمدة. الأسهم لتدوير العرض، زائد وناقص للتقريب، Home لإعادة الضبط.');stage.append(canvas);
  const toolbar=element('div',null,shell,'av-toolbar');toolbar.setAttribute('role','toolbar');toolbar.setAttribute('aria-label','زوايا عرض المخطط');
  // Presets are one row of chips (it scrolls sideways on a phone) so the model keeps the screen.
  const presets=element('div',null,toolbar,'av-presets');presets.setAttribute('role','group');presets.setAttribute('aria-label','زاوية العرض');
  const buttons={};for(const [name,label]of Object.entries(VIEW_LABELS)){const button=element('button',label,presets);button.type='button';button.dataset.view=name;buttons[name]=button;}
  const floorLabel=element('label','الدور المعروض',toolbar);const floors=element('select',null,floorLabel);floors.setAttribute('aria-label','الدور المعروض في 3D');
  const all=element('option','جميع الأدوار',floors);all.value='all';
  [...levels.keys()].sort((a,b)=>a-b).forEach(index=>{const option=element('option',roofLevels.has(index)?'السطح':storeyName(index),floors);option.value=String(index);});
  floors.disabled=!levels.size;
  const reset=element('button','إعادة الضبط',toolbar);reset.type='button';
  const tourButton=element('button','جولة تلقائية',toolbar);tourButton.type='button';tourButton.setAttribute('aria-pressed','false');
  // «لقطة عالية الجودة»: the current view as a still with soft shadows and sky
  // occlusion, accumulated over several seconds and saved as a PNG.
  const stillButton=element('button','لقطة عالية الجودة',toolbar);stillButton.type='button';stillButton.title='صورة ثابتة بظلال ناعمة وإضاءة أدقّ للمنظر الحالي، تُحفظ على جهازك';
  const more=element('details',null,toolbar,'av-more');element('summary','خيارات العرض',more);const moreBody=element('div',null,more,'av-more-body');
  const walls={available:eligibleWalls>0,count:eligibleWalls},finish={available:floorSlabs.length>0};
  const wallLabel=element('label','ألوان الجدران',moreBody),wallMode=element('select',null,wallLabel);
  wallMode.setAttribute('aria-label','ألوان الجدران');
  const sourceOption=element('option','ألوان الملف المصدر',wallMode);sourceOption.value='source';
  if(walls.available){const choice=element('option','تشطيب معماري افتراضي',wallMode);choice.value='assumed';wallMode.value='assumed';}
  else wallLabel.hidden=true;
  const realButton=element('button','خامات واقعية',moreBody);realButton.type='button';realButton.setAttribute('aria-pressed','true');
  const finishButton=element('button','تشطيب أرضية افتراضي · بلاط ٦٠ سم',moreBody);
  finishButton.type='button';finishButton.hidden=!finish.available;finishButton.setAttribute('aria-pressed','false');
  const gridButton=element('button','شبكة القياس',moreBody);gridButton.type='button';gridButton.setAttribute('aria-pressed','false');
  const qualityButton=element('button','الجودة: '+quality.name,moreBody);qualityButton.type='button';
  // On a phone the room names pile over the model, so they start hidden there.
  const phone=globalThis.matchMedia?.('(max-width: 600px)')?.matches===true;
  const labelButton=element('button','أسماء الفراغات',moreBody);labelButton.type='button';labelButton.setAttribute('aria-pressed',String(!phone));
  const detailButton=element('button','تفاصيل الفتحات',moreBody);detailButton.type='button';detailButton.setAttribute('aria-pressed','true');
  const roofButton=element('button',roofLevels.size?'السطح':'سقف افتراضي',moreBody);roofButton.type='button';roofButton.setAttribute('aria-pressed',String(roofLevels.size>0));roofButton.disabled=!roofPieces&&!roofLevels.size;
  const sunLabel=element('label','الشمس',moreBody),sunRange=element('input',null,sunLabel);sunRange.type='range';sunRange.min='6';sunRange.max='18';sunRange.step='0.5';sunRange.value=String(sunHour);sunRange.setAttribute('aria-label','موضع الشمس للعرض، من الصباح إلى المساء');
  const badge=element('div',null,stage,'av-badge');element('strong','النسخة المعتمدة',badge);
  const finishNote=element('span',walls.available?'تشطيب جدران افتراضي':'ألوان الملف المصدر',badge);
  const roofNote=element('span','السقف غير موجود في الملف المعتمد',badge,'av-roof-note');
  roofNote.hidden=Boolean(roofLevels.size||kinds.has('ROOF'));
  const inspector=element('div',null,stage,'av-inspector');inspector.setAttribute('role','status');inspector.setAttribute('aria-live','polite');inspector.hidden=true;
  const roomTitle=(level,room)=>options.projections?.find(p=>p.level_index===level)?.primitives?.find(p=>p.source?.room_id===room)?.label||(room?roomNameFromId(room):'الموقع');
  const levelTitle=level=>level===null?'لا يحمل معرّف دور':roofLevels.has(level)?'السطح':storeyName(level);
  // Tapping shows a small card with the Arabic room name; ids only in the engineer view.
  function showInfo(title,detail){
    inspector.replaceChildren();if(!title){inspector.hidden=true;return null;}
    const head=element('div',null,inspector,'av-info-head');element('strong',title,head);
    const close=element('button','✕',head,'av-info-close');close.type='button';close.setAttribute('aria-label','إغلاق البطاقة');close.addEventListener('click',()=>select(null));
    if(detail)element('span',detail,inspector);inspector.hidden=false;return inspector;
  }
  const hint=element('p','',shell,'av-help');
  const hintText=()=>{hint.textContent='اسحب للتدوير · إصبعان للتقريب والتحريك'+(gridOn?' · مربع الشبكة = '+gridCell+' م':'');};hintText();
  const disclosure=element('details',null,shell,'av-evidence');element('summary','حدود العرض',disclosure);
  element('p','الأبعاد من الملف المعتمد. الخامات والإضاءة والسماء وأسماء الغرف وشخصا المقياس للعرض فقط ولا تدخل في التصدير. الملف لا يحدد الشمال، فالظلال ليست دراسة شمسية.',disclosure);
  element('p','«خامات واقعية» مظهر تقريبي للجص والبلاط والزجاج والماء والعشب والأرض حول المبنى، يُرسم في جهازك ولا يغيّر شكل المبنى ولا أبعاده.',disclosure);
  if(walls.available)element('p','«تشطيب معماري افتراضي» يُطبَّق على الجدران التي لم تُحدَّد خامتها؛ اختر «ألوان الملف المصدر» لرؤية الألوان الأصلية.',disclosure);
  if(roofLevels.size)element('p','السطح جزء من النسخة المعتمدة وغير مشغول؛ الحواجز الظاهرة هي الموجودة في الملف فقط.',disclosure);
  else if(!kinds.has('ROOF'))element('p','هذا الملف لا يحتوي سقفًا علويًا. «سقف افتراضي» بلاطة للعرض فقط ولا تدخل في النسخة أو التصدير.',disclosure);
  const evidence=element('output','',disclosure);evidence.dir='ltr';evidence.hidden=globalThis.document?.getElementById('cwEngineerIds')?.checked!==true; // engineer view only
  // Short room names anchored to the approved rooms. Names come from the review
  // packet when supplied, otherwise from the artifact's own room identifiers.
  const labelLayer=element('div',null,stage,'av-labels');labelLayer.setAttribute('aria-hidden','true');
  const labels=[],projected=new THREE.Vector3();let labelsOn=!phone;
  for(const row of roomBounds.values()){
    if(labels.length>=400)break;if(isRoofRow(row))continue;
    const source=options.projections?.find(p=>p.level_index===row.identity.level)?.primitives?.find(p=>p.source?.room_id===row.identity.room);
    const node=element('span',source?.label||row.identity.room,labelLayer,'av-label');node.dir='auto';node.hidden=true;node.dataset.level=String(row.identity.level);
    const size=row.box.getSize(new THREE.Vector3());
    labels.push({node,row,key:row.identity.level+'|'+row.identity.room,area:size.x*size.z,center:row.box.getCenter(new THREE.Vector3())});
  }
  // Names of one storey only (see labelLevel), placed without overlap by room
  // size; the selected room keeps its name. Hidden and occluded storeys get none.
  function placeLabels(){
    const show=labelsOn&&['exterior','aerial','cutaway'].includes(currentPreset),floor=floors.value==='all'?null:Number(floors.value),w=stage.clientWidth,h=stage.clientHeight;
    const storeys=storeyLevels.map(index=>({index,min:levels.get(index).min.y,max:levels.get(index).max.y}));
    const level=show?labelLevel(floor,currentPreset,storeys,clipPlane.constant):null;
    const chosen=selected?selected.userData.acsViewerIdentity.level+'|'+selected.userData.acsViewerIdentity.room:null;
    const candidates=[];
    for(const label of labels){
      const box=label.row.box,keep=label.key===chosen;
      let visible=show&&(label.row.identity.level===level||(keep&&(floor===null||label.row.identity.level===floor)));
      if(visible){
        projected.set(label.center.x,currentPreset==='cutaway'?Math.min(box.max.y,clipPlane.constant):box.max.y,label.center.z).project(camera);
        visible=projected.z>-1&&projected.z<1&&Math.abs(projected.x)<.97&&Math.abs(projected.y)<.94;
        if(visible)candidates.push({label,keep,area:label.area,x:(projected.x+1)/2*w,y:(1-projected.y)/2*h});
      }
    }
    // Write every position, then read every size once, then decide.
    for(const c of candidates){c.label.node.hidden=false;c.label.node.classList.toggle('av-label-selected',c.keep);c.label.node.style.transform=`translate(-50%,-50%) translate(${c.x.toFixed(1)}px,${c.y.toFixed(1)}px)`;}
    for(const c of candidates){c.w=c.label.node.offsetWidth||Math.min(16,c.label.node.textContent.length)*7+14;c.h=c.label.node.offsetHeight||18;}
    const shown=declutterLabels(candidates),placed=new Set([...shown].map(index=>candidates[index].label));
    for(const label of labels)label.node.hidden=!placed.has(label);
    Object.assign(telemetry.presentation,{labelLevel:level,labelsShown:placed.size,labelsDecluttered:candidates.length-placed.size});
  }
  const controls=new OrbitControls(camera,canvas);controls.target.copy(center);controls.minDistance=.05;controls.maxDistance=extent*8;controls.enableDamping=false;controls.maxPolarAngle=Math.PI*.98;
  let selectionBox=null,samples=[],measuredMs=null,autoAdjusted=false,slowDevice=false,detailOn=true,roofOn=roofLevels.size>0,tour=0,tourIndex=0,updatingControls=false,framedBounds=null;
  const updateControls=()=>{updatingControls=true;try{controls.update();}finally{updatingControls=false;}};
  const controlsChanged=()=>{if(!updatingControls)motion.request();};
  const storeyLevels=[...levels.keys()].filter(index=>!roofLevels.has(index));
  const telemetry={revisionId,modelHash:marker.model_hash,meshCount:meshes.length,triangleCount:triangles,quality:quality.name,qualityReason:software?'reported software renderer; canonical geometry unchanged':'conservative initial quality; optional measured adjustment',rendererName,renderCalls:0,previewFrames:0,settledFrames:0,lastFrame:null,activeAnimation:false,frameIntervalsMs:[],frameIntervalScope:'consecutive requestAnimationFrame callbacks within one active preset transition; excludes idle/screenshot gaps',detailGroupSize:0,
    objectGroups:[...groups.entries()].filter(([key])=>key.startsWith('source|')).slice(0,256).map(([,items])=>{const box=new THREE.Box3();for(const mesh of items)box.union(new THREE.Box3().setFromObject(mesh));return {...items[0].userData.acsApprovedObjectSource,meshCount:items.length,center:box.getCenter(new THREE.Vector3()).toArray()};}),
    rackGroups:[...groups.entries()].filter(([key,items])=>/^FURN\|F-?\d+\|[^|]+\|rack\d+r\d+$/.test(key)&&items.length>1).map(([name,items])=>{const box=new THREE.Box3();for(const mesh of items)box.union(new THREE.Box3().setFromObject(mesh));return{name,meshCount:items.length,center:box.getCenter(new THREE.Vector3()).toArray()};}),
    presentation:{wallFinish:wallMode.value,eligibleWalls:walls.count,floorFinishShown:false,detailInstances,roofPieces,assumedRoofShown:false,roofSource:roofLevels.size?'artifact':roofPieces?'assumed':'none',roofShown:roofLevels.size>0,figures:figures.children.length/2,sunHour,tour:false,edgeSegments,edgeLayers:edgeLines.size,roomLabels:labels.length,labelLevel:null,labelsShown:0,labelsDecluttered:0,gridCellM:gridCell,clippingPlanes:1,animatedTransitions:true,roofInArtifact:kinds.has('ROOF')||roofLevels.size>0,entranceSide:frontKey,entranceDetected:facadeKey[1]>0,
      realism:{tier:tier.name,reason:tier.reason,materials:true,kinds:{...surfaces.kinds},sky:true,shadowMap:sun.shadow.mapSize.x,ao:false,grid:false,still:'idle'}}};
  container.acsViewer=telemetry;container.dataset.revision=revisionId;
  // One still of the view as the owner placed it (ui/photoreal.mjs): drawn at `ratio`, handed to `read` in the same task, then drawn as it was.
  container.acsStill=(ratio,read)=>{if(disposed||lost)return null;const before=renderer.getPixelRatio();try{renderer.setPixelRatio(ratio);renderer.render(scene,camera);return read(canvas);}finally{renderer.setPixelRatio(before);render();}};
  // «ألبوم صور واقعية» (ui/album-views.mjs): six views set and drawn once each; the owner's camera, floor, grid and lamp put back.
  attachAlbumViews(container,{camera,render,scene:()=>({built,front,ground:built.min.y,fov:43,obstacles,
    door:(entrance=>entrance?new THREE.Box3().setFromObject(entrance):null)(meshes.find(mesh=>mesh.userData.acsViewerIdentity.kind==='DOOR'&&onFront(mesh))),
    gate:meshes.filter(mesh=>mesh.userData.acsSiteFeature?.kind==='gate').map(mesh=>new THREE.Box3().setFromObject(mesh)).sort((a,b)=>b.getCenter(new THREE.Vector3()).dot(front)-a.getCenter(new THREE.Vector3()).dot(front))[0]||null,
    pools:meshes.filter(mesh=>mesh.userData.acsSiteFeature?.kind==='pool').map(mesh=>new THREE.Box3().setFromObject(mesh)),
    rooms:[...roomBounds.values()].filter(row=>!isRoofRow(row)).map(row=>({box:row.box,level:row.identity.level,name:row.identity.room+' '+roomTitle(row.identity.level,row.identity.room)}))}),
    prepare:view=>{const kept={preset:currentPreset,floor:floors.value,lamp:lamp.intensity,at:lamp.position.clone()};
      floors.value='all';currentPreset=view.name==='living'?'interior':'exterior';gridMinor.visible=gridMajorLines.visible=false;setVisibility();if(selectionBox)selectionBox.visible=false;
      lamp.intensity=view.lamp?view.lamp.intensity:0;if(view.lamp)lamp.position.copy(view.lamp.position);
      return()=>{floors.value=kept.floor;currentPreset=kept.preset;gridMinor.visible=gridMajorLines.visible=gridOn;setVisibility();lamp.intensity=kept.lamp;lamp.position.copy(kept.at);};}});
  const info=()=>{evidence.textContent=`revision=${revisionId}\nmodel=${marker.model_hash}\nmeshes=${meshes.length}; triangles=${triangles}; quality=${quality.name}\nrender CPU submission (ms)=${measuredMs===null?'not measured':measuredMs.toFixed(2)}; device/browser=${navigator.userAgent}\nviewport=${stage.clientWidth}x${stage.clientHeight}; DPR=${renderer.getPixelRatio()}`;};
  const preview=orbitPreview([...meshes,ground],[figures,gridMinor,...edgeLines.values(),...detailObjects.filter(item=>item.group!=='roof').map(item=>item.object)]);
  const canDraw=()=>!disposed&&!lost&&!still?.active&&!document.hidden&&current()&&container.isConnected&&stage.clientWidth>0&&stage.clientHeight>0;
  const motion=cameraFrameQueue(canDraw,()=>software||slowDevice||measuredMs>45,paint);
  function render(){motion.cancel();paint(false);}
  function paint(moving){
    if(!canDraw())return;
    const fullRatio=Math.min(globalThis.devicePixelRatio||1,quality.pixelRatio);
    const ratio=moving?Math.min(fullRatio,.65,Math.sqrt(60000/(stage.clientWidth*stage.clientHeight))):fullRatio;
    if(renderer.getPixelRatio()!==ratio)renderer.setPixelRatio(ratio);
    labelLayer.hidden=moving;
    const start=performance.now();
    // Water moves with time on every drawn frame; there is no idle loop for it.
    surfaces.tick(start);
    if(moving)preview.draw(renderer,scene,camera);else if(ao)ao.render();else renderer.render(scene,camera);
    const ms=performance.now()-start;telemetry.renderCalls++;
    telemetry.lastFrame={mode:moving?'motion-preview':'settled',pixelRatio:ratio,width:canvas.width,height:canvas.height,drawCalls:renderer.info.render.calls};
    if(moving){telemetry.previewFrames++;return;}
    telemetry.settledFrames++;placeLabels();
    if(samples.length<12){samples.push(ms);measuredMs=samples.reduce((a,b)=>a+b,0)/samples.length;}
    info();
    if(!autoAdjusted&&samples.length===12){
      autoAdjusted=true;const stable=samples.slice(2).sort((a,b)=>a-b);
      if(stable[Math.floor(stable.length/2)]>45&&quality.pixelRatio>1)Promise.resolve().then(()=>{if(!disposed)applyQuality('low');});
    }
  }
  function stopMotion(){if(frame)cancelAnimationFrame(frame);frame=0;transition=null;telemetry.activeAnimation=false;}
  function animate(now){
    if(disposed||lost||document.hidden||!current()){stopMotion();return;}
    if(transition.previousFrame&&telemetry.frameIntervalsMs.length<600)telemetry.frameIntervalsMs.push(now-transition.previousFrame);
    // A frame gap above 120 ms means this device cannot animate smoothly: finish
    // this move at once and stop animating later moves. Geometry is unaffected.
    if(transition.previousFrame&&now-transition.previousFrame>120){slowDevice=true;telemetry.presentation.animatedTransitions=false;}
    transition.previousFrame=now;
    const t=slowDevice?1:Math.min(1,(now-transition.start)/450),ease=t*t*(3-2*t);
    camera.position.lerpVectors(transition.fromPosition,transition.position,ease);controls.target.lerpVectors(transition.fromTarget,transition.target,ease);updateControls();render();
    if(t<1)frame=requestAnimationFrame(animate);else stopMotion();
  }
  function move(position,target,smooth=true){
    stopMotion();if(!smooth||slowDevice||globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches){camera.position.copy(position);controls.target.copy(target);updateControls();render();return;}
    transition={start:performance.now(),fromPosition:camera.position.clone(),fromTarget:controls.target.clone(),position,target};telemetry.activeAnimation=true;frame=requestAnimationFrame(animate);
  }
  function chosenBounds(){return floors.value==='all'?built:levels.get(Number(floors.value))||built;}
  function detailMeshes(object){return groups.get(object.userData.acsDetailGroup)||[object];}
  function detailBounds(object){const box=new THREE.Box3();for(const mesh of detailMeshes(object))box.union(new THREE.Box3().setFromObject(mesh));return box;}
  function chosenRoom(){
    if(selected){const identity=selected.userData.acsViewerIdentity;const match=roomBounds.get(identity.level+'|'+identity.room);if(match)return match;}
    return [...roomBounds.values()].filter(row=>floors.value==='all'?!isRoofRow(row):row.identity.level===Number(floors.value)).sort((a,b)=>{const x=a.box.getSize(new THREE.Vector3()),y=b.box.getSize(new THREE.Vector3());return y.x*y.z-x.x*x.z;})[0];
  }
  function setVisibility(){
    const floor=floors.value==='all'?null:Number(floors.value);
    const roofVisible=roofOn&&!['aerial','cutaway'].includes(currentPreset);
    for(const mesh of meshes){const id=mesh.userData.acsViewerIdentity;mesh.visible=floor===null?(roofVisible||!roofLevels.has(id.level)):(id.level===null||id.level===floor);}
    for(const [key,line]of edgeLines)line.visible=floor===null?(key==='all'||roofVisible||!roofLevels.has(Number(key))):(key==='all'||Number(key)===floor);
    const cut=chosenBounds();clipPlane.constant=currentPreset==='cutaway'?cut.min.y+Math.min(1.5,cut.getSize(new THREE.Vector3()).y*.65):clipOff;renderer.shadowMap.needsUpdate=true;
    for(const item of detailObjects)item.object.visible=(item.group==='roof'?roofVisible:detailOn)&&(floor===null||item.level===null||item.level===floor);
    figures.visible=detailOn&&floor===null&&!['detail','interior'].includes(currentPreset);
    telemetry.presentation.assumedRoofShown=detailObjects.some(item=>item.group==='roof'&&item.object.visible);
    telemetry.presentation.visibleRoofMeshCount=meshes.filter(mesh=>mesh.visible&&roofLevels.has(mesh.userData.acsViewerIdentity.level)).length;
    telemetry.presentation.roofShown=telemetry.presentation.assumedRoofShown||telemetry.presentation.visibleRoofMeshCount>0;
    if(!roofNote.hidden)roofNote.textContent=telemetry.presentation.assumedRoofShown?'سقف افتراضي للعرض فقط':'السقف غير موجود في الملف المعتمد';
    if(selectionBox)selectionBox.visible=selected?.visible!==false;
  }
  function preset(name,smooth=true){
    currentPreset=name;setVisibility();for(const [key,button]of Object.entries(buttons))button.setAttribute('aria-pressed',String(key===name));
    const box=chosenBounds().clone();if(name==='cutaway')box.max.y=Math.min(box.max.y,clipPlane.constant);framedBounds=box.clone();
    lamp.intensity=0;
    const fov=name==='interior'?64:43;if(camera.fov!==fov){camera.fov=fov;camera.updateProjectionMatrix();}
    const along=(a,b,d)=>new THREE.Vector3().addScaledVector(front,a).addScaledVector(side,b).addScaledVector(up,d).normalize();
    let {position,target}=frameBounds(box,along(1,.82,.5),camera.fov,camera.aspect);
    if(name==='aerial')({position,target}=frameBounds(box,along(.03,0,1),camera.fov,camera.aspect));
    if(name==='cutaway')({position,target}=frameBounds(box,along(.62,.45,1),camera.fov,camera.aspect));
    if(name==='street'){
      // Fit the actual envelope from standing eye height on the entrance side.
      target=box.getCenter(new THREE.Vector3());target.y=box.min.y+1.65;
      ({position,target}=frameBounds(box,along(1,.42,0),camera.fov,camera.aspect,1.12,target));
    }
    if(name==='interior'){
      const room=chosenRoom();if(!room){showInfo('لم يُحدّد الملف فراغًا صالحًا لكاميرا داخلية.','اختر عنصرًا أو استخدم القص.');return;}
      framedBounds=null;const r=room.box,rs=r.getSize(new THREE.Vector3());target=r.getCenter(new THREE.Vector3());target.y=r.min.y+Math.min(1.45,Math.max(.2,rs.y*.5));
      const eye=r.min.y+Math.min(1.6,Math.max(.25,rs.y*.6)),inside=obstacles.filter(row=>row.level===room.identity.level&&row.box.intersectsBox(r));
      let best=null;
      for(const [fx,fz]of [[.16,.16],[.84,.16],[.16,.84],[.84,.84],[.5,.16],[.5,.84],[.16,.5],[.84,.5]]){
        const spot=new THREE.Vector3(r.min.x+rs.x*fx,eye,r.min.z+rs.z*fz),clear=inside.reduce((nearest,row)=>Math.min(nearest,row.box.distanceToPoint(spot)),Infinity);
        if(!best||clear>best.clear+.05)best={spot,clear,fx,fz};
      }
      position=best.spot;target.x=r.min.x+rs.x*(1-best.fx*.6-.2);target.z=r.min.z+rs.z*(1-best.fz*.6-.2);
      showInfo('كاميرا داخل '+roomTitle(room.identity.level,room.identity.room),'حركة حرة؛ اتصال الدرج والممرات غير متحقق هنا.');
      const middle=r.getCenter(new THREE.Vector3());lamp.position.set(middle.x,r.min.y+rs.y*.82,middle.z);lamp.intensity=1.6*rs.y*rs.y+.12*rs.x*rs.z;
    }
    if(name==='detail'){
      const shown=meshes.filter(mesh=>mesh.visible),kindOf=mesh=>mesh.userData.acsViewerIdentity.kind;
      const object=selected||shown.find(mesh=>kindOf(mesh)==='DOOR'&&onFront(mesh))||shown.find(mesh=>kindOf(mesh)==='WINDOW')||shown.find(mesh=>kindOf(mesh)==='DOOR')||shown.find(mesh=>['FURN','OBJ'].includes(kindOf(mesh)))||shown[0];
      if(object){
        select(object,false);const detail=detailBounds(object),d=detail.getSize(new THREE.Vector3());framedBounds=detail.clone();target=detail.getCenter(new THREE.Vector3());
        // Face a flat element (door, window, panel) square-on from the side away from the building centre.
        const thinX=d.x<d.z,flat=Math.min(d.x,d.z)<Math.max(d.x,d.z)*.35,normal=flat?new THREE.Vector3(thinX?1:0,0,thinX?0:1):new THREE.Vector3(1,0,1).normalize();
        if(normal.dot(target.clone().sub(builtCenter))<0)normal.negate();
        const tangent=new THREE.Vector3(normal.z,0,-normal.x),direction=normal.clone().addScaledVector(tangent,.16).addScaledVector(up,.16);
        ({position,target}=frameBounds(detail,direction,camera.fov,camera.aspect,1.2));
      }
    }
    move(position,target,smooth);
  }
  function onFront(mesh){const box=new THREE.Box3().setFromObject(mesh),probe=front.x?(front.x>0?envelope.max.x-box.max.x:box.min.x-envelope.min.x):(front.z>0?envelope.max.z-box.max.z:box.min.z-envelope.min.z);return Math.abs(probe)<.65;}
  function select(object,draw=true){
    if(selectionBox){scene.remove(selectionBox);selectionBox.geometry.dispose();selectionBox.material.dispose();selectionBox=null;}
    selected=object;
    const bound=object?.userData.acsApprovedObjectSource;
    if(current())options.onSelectObject?.(bound?{revision_id:revisionId,model_hash:marker.model_hash,...bound,source:{...bound.source}}:null);
    if(!object){showInfo(null);if(draw)render();return;}
    telemetry.detailGroupSize=detailMeshes(object).length;selectionBox=new THREE.Box3Helper(detailBounds(object),0x078bba);selectionBox.material.depthTest=false;selectionBox.material.toneMapped=true;selectionBox.material.transparent=true;selectionBox.userData.presentationOnly=true;selectionBox.renderOrder=10;scene.add(selectionBox);
    const identity=object.userData.acsViewerIdentity;
    const source=options.projections?.find(p=>p.level_index===identity.level)?.primitives?.find(p=>p.source?.room_id===identity.room);
    const site=object.userData.acsSiteFeature;
    showInfo((KIND_LABELS[identity.kind]||'عنصر')+' · '+(site?siteFeatureTitle(site):roomTitle(identity.level,identity.room)),site?'في الموقع، خارج المبنى':levelTitle(identity.level));
    if(telemetry.detailGroupSize>1)element('span','مجموعة عرض مترابطة · '+telemetry.detailGroupSize+' أجزاء من الملف',inspector);
    const ids=element('details',null,inspector,'av-info-ids');ids.hidden=globalThis.document?.getElementById('cwEngineerIds')?.checked!==true;element('summary','معرّفات للمهندس',ids);
    if(source?.source_id)element('bdi','الفراغ المصدر: '+source.source_id,ids);
    element('bdi',identity.name,ids);element('small','معرّف ملف العرض · النسخة '+revisionId,ids);if(draw)render();
  }
  const tourViews=['exterior','street','interior','cutaway','aerial','detail'];
  function stopTour(){if(!tour)return;clearInterval(tour);tour=0;tourButton.setAttribute('aria-pressed','false');telemetry.presentation.tour=false;}
  function startTour(){
    stopTour();tourIndex=0;select(null,false);preset(tourViews[0]);tourButton.setAttribute('aria-pressed','true');telemetry.presentation.tour=true;
    tour=setInterval(()=>{if(disposed||lost||document.hidden||!current()){stopTour();return;}tourIndex=(tourIndex+1)%tourViews.length;select(null,false);preset(tourViews[tourIndex]);},3800);
  }
  const ray=new THREE.Raycaster(),pointer=new THREE.Vector2();let down=null;
  const pointerDown=event=>{down={x:event.clientX,y:event.clientY};stopTour();stopMotion();};
  const pointerUp=event=>{if(!down||Math.hypot(event.clientX-down.x,event.clientY-down.y)>5)return;const rect=canvas.getBoundingClientRect();pointer.set((event.clientX-rect.left)/rect.width*2-1,-(event.clientY-rect.top)/rect.height*2+1);ray.setFromCamera(pointer,camera);const hit=ray.intersectObjects(meshes.filter(mesh=>mesh.visible),false).find(item=>clipPlane.distanceToPoint(item.point)>=0);select(hit?.object||null);};
  const keydown=event=>{
    if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','+','=','-','Home'].includes(event.key))return;event.preventDefault();stopTour();stopMotion();
    if(event.key==='Home'){preset('exterior');return;}
    const offset=camera.position.clone().sub(controls.target),spherical=new THREE.Spherical().setFromVector3(offset);
    if(event.key==='ArrowLeft')spherical.theta+=.12;if(event.key==='ArrowRight')spherical.theta-=.12;
    if(event.key==='ArrowUp')spherical.phi=Math.max(.03,spherical.phi-.1);if(event.key==='ArrowDown')spherical.phi=Math.min(Math.PI-.03,spherical.phi+.1);
    if(event.key==='+'||event.key==='=')spherical.radius=Math.max(.05,spherical.radius*.85);if(event.key==='-')spherical.radius=Math.min(extent*8,spherical.radius/ .85);
    camera.position.copy(controls.target).add(new THREE.Vector3().setFromSpherical(spherical));updateControls();motion.request();
  };
  const resize=()=>{if(disposed||lost)return;const w=stage.clientWidth,h=stage.clientHeight;if(!w||!h)return;camera.aspect=w/h;camera.updateProjectionMatrix();renderer.setSize(w,h,false);render();};
  const visibility=()=>{if(document.hidden){stopTour();stopMotion();motion.cancel();}else resize();};
  // Quality is a device tier: resolution, shadow map size and AO change; the
  // approved meshes do not.
  function applyQuality(name){
    tier=tierFor(name);quality=qualityOf(tier);telemetry.quality=quality.name;
    renderer.setPixelRatio(Math.min(globalThis.devicePixelRatio||1,quality.pixelRatio));applySun(sunHour,false);
    renderer.shadowMap.needsUpdate=true;qualityButton.textContent='الجودة: '+quality.name;useAO(tier.ao);
    Object.assign(telemetry.presentation.realism,{tier:tier.name,reason:tier.reason,shadowMap:quality.shadow});resize();
  }
  let aoRequest=0;
  function useAO(on){
    const request=++aoRequest;
    if(!on){ao?.dispose();ao=null;telemetry.presentation.realism.ao=false;return;}
    if(ao)return;
    createAmbientOcclusion(renderer,scene,camera,{clippingPlanes:clipPlanes,transparent:mesh=>mesh.material?.transparent===true,focus:()=>camera.position.distanceTo(controls.target)})
      .then(pass=>{if(disposed||request!==aoRequest){pass.dispose();return;}ao=pass;telemetry.presentation.realism.ao=true;render();}).catch(()=>{});
  }
  const observer=new ResizeObserver(resize);controls.addEventListener('change',controlsChanged);
  canvas.addEventListener('pointerdown',pointerDown);canvas.addEventListener('pointerup',pointerUp);canvas.addEventListener('keydown',keydown);document.addEventListener('visibilitychange',visibility);
  for(const [name,button]of Object.entries(buttons))button.addEventListener('click',()=>{stopTour();preset(name);});
  tourButton.addEventListener('click',()=>{if(tour)stopTour();else startTour();});
  detailButton.addEventListener('click',()=>{detailOn=!detailOn;detailButton.setAttribute('aria-pressed',String(detailOn));setVisibility();render();});
  roofButton.addEventListener('click',()=>{roofOn=!roofOn;roofButton.setAttribute('aria-pressed',String(roofOn));setVisibility();render();});
  // Dragging moves the sun and its shadows; the sky's glow follows on release.
  sunRange.addEventListener('input',()=>{applySun(sunRange.value,false);telemetry.presentation.sunHour=sunHour;renderer.shadowMap.needsUpdate=true;render();});
  sunRange.addEventListener('change',()=>{applySun(sunRange.value,true);render();});
  floors.addEventListener('change',()=>{select(null,false);preset(currentPreset);});reset.addEventListener('click',()=>{stopTour();floors.value='all';select(null,false);preset('exterior');});qualityButton.addEventListener('click',()=>applyQuality(TIER_ORDER[(TIER_ORDER.indexOf(tier.name)+1)%TIER_ORDER.length]));
  wallMode.addEventListener('change',()=>{
    const assumed=wallMode.value==='assumed';
    surfaces.setGroup('walls',assumed);finishNote.textContent=assumed?'تشطيب جدران افتراضي':'ألوان الملف المصدر';
    telemetry.presentation.wallFinish=wallMode.value;render();
  });
  finishButton.addEventListener('click',()=>{
    const on=finishButton.getAttribute('aria-pressed')!=='true';
    for(const [mesh,keepColor] of floorSlabs)surfaces.assign(mesh,on?'ceramic_tile':'concrete_polished',{group:'floors',keepColor});
    finishButton.setAttribute('aria-pressed',String(on));telemetry.presentation.floorFinishShown=on;telemetry.presentation.realism.kinds={...surfaces.kinds};render();
  });
  realButton.addEventListener('click',()=>{
    realOn=!realOn;for(const group of ['site','floors','other'])surfaces.setGroup(group,realOn);edgeOpacity(realOn);
    realButton.setAttribute('aria-pressed',String(realOn));telemetry.presentation.realism.materials=realOn;renderer.shadowMap.needsUpdate=true;render();
  });
  gridButton.addEventListener('click',()=>{
    gridOn=!gridOn;gridMinor.visible=gridMajorLines.visible=gridOn;gridButton.setAttribute('aria-pressed',String(gridOn));telemetry.presentation.realism.grid=gridOn;hintText();render();
  });
  still=createStill({renderer,scene,camera,host:stage,sun,bounds,tier,lights:[hemisphere,fill],fileName:'acs-لقطة.png',
    onStart:()=>{stopTour();stopMotion();motion.cancel();controls.enabled=false;labelLayer.hidden=true;telemetry.presentation.realism.still='rendering';},
    onEnd:state=>{controls.enabled=true;telemetry.presentation.realism.still=state;applySun(sunHour,false);renderer.shadowMap.needsUpdate=true;render();}});
  stillButton.addEventListener('click',()=>{if(!still.active)still.start(options.still);});
  labelButton.addEventListener('click',()=>{labelsOn=!labelsOn;labelButton.setAttribute('aria-pressed',String(labelsOn));render();});
  function dispose(){
    if(disposed)return;disposed=true;stopTour();stopMotion();motion.cancel();preview.dispose();observer.disconnect();controls.dispose();document.removeEventListener('visibilitychange',visibility);
    if(current())options.onSelectObject?.(null);
    canvas.removeEventListener('pointerdown',pointerDown);canvas.removeEventListener('pointerup',pointerUp);canvas.removeEventListener('keydown',keydown);canvas.removeEventListener('webglcontextlost',contextLost);canvas.removeEventListener('webglcontextrestored',contextRestored);
    still?.dispose();ao?.dispose();ao=null;surfaces.dispose();releaseObject(scene);Object.values(detailMaterials).forEach(material=>material.dispose());unitBox.dispose();sky.dispose();scene.background=null;scene.environment=null;sun.shadow.map?.dispose();renderer.renderLists.dispose();renderer.dispose();renderer.forceContextLoss();shell.remove();if(container.acsViewer===telemetry){delete container.acsViewer;delete container.acsStill;}
  }
  const contextLost=event=>{event.preventDefault();lost=true;stopMotion();dispose();options.onFailure?.('فُقد سياق الرسوم. المخطط ثنائي الأبعاد متاح؛ استخدم إعادة محاولة 3D لاستعادة العرض.');};
  const contextRestored=()=>{lost=false;resize();};canvas.addEventListener('webglcontextlost',contextLost);canvas.addEventListener('webglcontextrestored',contextRestored);
  if(!current()){dispose();return()=>{};}
  container.replaceChildren(shell);observer.observe(stage);resize();preset('exterior',false);useAO(tier.ao);
  // This is telemetry, not an FPS/GPU-completion benchmark. First software frames
  // can be slow; the user can choose economy without dropping canonical meshes.
  telemetry.inspect=()=>({...telemetry,inspect:undefined,camera:camera.position.toArray(),target:controls.target.toArray(),visibleMeshCount:meshes.filter(mesh=>mesh.visible).length,view:currentPreset,framedBounds:framedBounds?{min:framedBounds.min.toArray(),max:framedBounds.max.toArray()}:null,aspect:camera.aspect,fov:camera.fov});
  return dispose;
}

// A software rasteriser (SwiftShader, llvmpipe) gets the economy tier.
function softwareRenderer(renderer){
  const gl=renderer.getContext(),debug=gl.getExtension('WEBGL_debug_renderer_info');
  return /swiftshader|llvmpipe|software|microsoft basic render/i.test(String(debug?gl.getParameter(debug.UNMASKED_RENDERER_WEBGL):''));
}
// Realistic surfaces for the designer's parts (by their names, colours and shape),
// a tiled coping around each pool and the ground beyond the plot. The coping and
// the ground are presentation objects outside the model: never exported, never
// counted, never in AR.
const INDUSTRIAL=/rack|pallet|dock|sectional|forklift|warehouse|crane|مستودع/i;
function dressDesignerModel(root,surfaces,presentation,bounds){
  const meshes=[];root.traverse(object=>{if(object.isMesh)meshes.push(object);});
  const names=object=>{const out=[];if(object.material&&!Array.isArray(object.material))out.push(object.material.name);for(let node=object;node&&node!==root;node=node.parent)out.push(node.name);return out;};
  const industrial=meshes.some(mesh=>names(mesh).some(name=>INDUSTRIAL.test(name||'')));
  const pools=[],grounds=[];
  for(const mesh of meshes){
    if(Array.isArray(mesh.material)||!mesh.material)continue;
    const box=new THREE.Box3().setFromObject(mesh),d=box.getSize(new THREE.Vector3());
    const {kind,keepColor}=classifyDesignerPart(names(mesh),{color:mesh.material.color,vertexColors:Boolean(mesh.geometry.attributes.color),flat:d.y<.6&&Math.max(d.x,d.z)>1,industrial});
    if(!kind||!surfaces.assign(mesh,kind,{keepColor,group:'model'}))continue;
    if(kind==='water'&&d.x>1&&d.z>1&&d.x<80&&d.z<80)pools.push(box);
    if(['sand','asphalt','paving','grass'].includes(kind)&&d.y<.6)grounds.push(box.min.y);
  }
  const coping=new THREE.MeshStandardMaterial({color:0xece5d6});
  for(const box of pools){
    const w=.3,y0=box.max.y-.02,y1=box.max.y+.1;
    for(const [x0,z0,x1,z1] of [[box.min.x-w,box.min.z-w,box.max.x+w,box.min.z],[box.min.x-w,box.max.z,box.max.x+w,box.max.z+w],[box.min.x-w,box.min.z,box.min.x,box.max.z],[box.max.x,box.min.z,box.max.x+w,box.max.z]]){
      const piece=new THREE.Mesh(new THREE.BoxGeometry(x1-x0,y1-y0,z1-z0),coping);piece.position.set((x0+x1)/2,(y0+y1)/2,(z0+z1)/2);
      piece.castShadow=piece.receiveShadow=true;piece.userData.acsCoping=true;piece.userData.presentationOnly=true;presentation.add(piece);surfaces.assign(piece,'coping',{group:'context'});
    }
  }
  const size=bounds.getSize(new THREE.Vector3()),radius=Math.max(size.x,size.z,20)*14;
  const land=new THREE.Mesh(new THREE.CircleGeometry(radius,72),new THREE.MeshStandardMaterial({color:0xc8b28a}));
  land.rotation.x=-Math.PI/2;land.position.set((bounds.min.x+bounds.max.x)/2,(grounds.length?Math.min(...grounds):bounds.min.y)-.03,(bounds.min.z+bounds.max.z)/2);
  land.receiveShadow=true;land.userData.presentationOnly=true;presentation.add(land);surfaces.assign(land,'desert',{group:'context'});
  return {industrial,pools:pools.length};
}

// Storeys and roof of a designer model, from the names its parts carry: L0, L1,
// level_L2, B1 (a basement) and RF, ROOF, roof or «ROOF_السطح». A part belongs to
// the nearest named storey above it; a storey's floor is the bottom of its parts.
const STOREY=/^(?:level[_\s-]*)?([BL])(\d{1,2})(?=$|[_\s-])/i,ROOF_PART=/^(?:RF|ROOF)(?=$|[_\s-])|roof|سقف|parapet/i;
const STOREY_NAMES=['الأرضي','الأول','الثاني','الثالث','الرابع','الخامس','السادس','السابع','الثامن','التاسع','العاشر'];
export function storeyLabel(kind,n){
  if(String(kind).toUpperCase()==='B')return n<=1?'القبو':'القبو '+n;
  return n<STOREY_NAMES.length?STOREY_NAMES[n]:'الدور '+n;
}
function designerParts(root){
  const roofs=[],boxes=new Map();
  root.traverse(object=>{if(object!==root&&!object.isCamera&&ROOF_PART.test(object.name||'')&&!roofs.some(r=>{let o=object.parent;while(o){if(o===r)return true;o=o.parent;}return false;}))roofs.push(object);});
  root.updateMatrixWorld(true);
  root.traverse(object=>{
    if(!object.isMesh)return;
    let node=object,match=null;
    while(node&&node!==root){if(roofs.includes(node))return;const m=STOREY.exec(node.name||'');if(m){match=m;break;}node=node.parent;}
    if(!match)return;
    const kind=match[1].toUpperCase(),n=Number(match[2]),key=kind+n;
    if(!boxes.has(key))boxes.set(key,{key,kind,n:kind==='B'?-n:n,box:new THREE.Box3()});
    boxes.get(key).box.union(new THREE.Box3().setFromObject(object));
  });
  const levels=[...boxes.values()].filter(level=>!level.box.isEmpty()).sort((a,b)=>a.n-b.n)
    .map(level=>({...level,floor:level.box.min.y,label:storeyLabel(level.kind,Math.abs(level.n))}));
  return {levels,roofs};
}

// An Arabic label for one of the designer's cameras, from the name it gave it
// ("CAM_02_Forklift_Driver_Aisle_A06_A07"); «لقطة n» when the name says nothing known.
const DESIGNER_CAMERAS=[[/forklift|aisle|driver/i,'داخل الممر'],[/crane/i,'الرافعة الجسرية'],[/receiv/i,'رصيف الاستلام'],
  [/ship/i,'رصيف الشحن'],[/dock/i,'الرصيف'],[/top|plan|above|bird/i,'من أعلى'],[/exterior|outside|street|facade/i,'من الخارج'],
  [/interior|inside|hall/i,'من الداخل']];
export function designerCameraLabel(name,index){
  // The designer names its cameras in Arabic («CAM_03_المجلس»): that name is the label.
  const text=String(name||'');
  if(/[\u0600-\u06FF]/.test(text))return text.replace(/^cam[_\s-]*\d*[_\s-]*/i,'').replace(/_+/g,' ').trim().slice(0,30)||'لقطة '+(index+1);
  const found=DESIGNER_CAMERAS.find(([pattern])=>pattern.test(String(name||'')));
  return found?found[1]:'لقطة '+(index+1);
}

// The ACS Designer's own model (model.glb from its session), shown as the
// designer delivered it: racks, cranes, trucks and fittings it modelled. It is
// presentation only and never the approved baseline; the approved plan stays
// the reference. Orbit, the designer's own cameras, and the roof hidden or shown.
export async function showDesignerModel(container, bytes, options={}) {
  const current=options.isCurrent||(()=>true);
  const data=bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength);
  const gltf=await new GLTFLoader().parseAsync(data,'');
  if(!current()){releaseObject(gltf.scene);return()=>{};}
  // The holder lets AR and VR scale and place the model without touching it.
  const scene=new THREE.Scene(),holder=new THREE.Group();holder.add(gltf.scene);scene.add(holder);gltf.scene.updateMatrixWorld(true);
  const bounds=new THREE.Box3().setFromObject(gltf.scene);
  if(bounds.isEmpty()){releaseObject(gltf.scene);throw new Error('لم يتضمن ملف المصمم عناصر قابلة للعرض.');}
  const center=bounds.getCenter(new THREE.Vector3()),size=bounds.getSize(new THREE.Vector3()),extent=Math.max(size.x,size.y,size.z,1);
  let renderer;
  // alpha: an AR session shows the camera behind the model.
  try{renderer=new THREE.WebGLRenderer({antialias:true,alpha:true,preserveDrawingBuffer:false});}
  catch(error){releaseObject(gltf.scene);throw new Error('العرض ثلاثي الأبعاد غير متاح في هذا المتصفح. يمكنك تنزيل ملف المجسّم من ملفات التصميم.');}
  // Realism (presentation only, see render/realism.mjs): a device tier, a sky and
  // its image-based light, the Riyadh afternoon sun, and PBR surfaces by part name.
  const tier=realismTier({software:softwareRenderer(renderer),override:options.quality,maxTextureSize:renderer.capabilities.maxTextureSize,webgl2:renderer.capabilities.isWebGL2});
  renderer.setPixelRatio(Math.min(globalThis.devicePixelRatio||1,tier.pixelRatio));
  renderer.outputColorSpace=THREE.SRGBColorSpace;renderer.toneMapping=THREE.ACESFilmicToneMapping;renderer.toneMappingExposure=.85;
  renderer.localClippingEnabled=true;
  const sunDir=sunDirection(solarPosition());
  const sky=createSky(renderer,{sun:sunDir,size:tier.name==='high'?384:256});
  scene.environment=sky.environment;scene.background=sky.texture;scene.fog=new THREE.Fog(sky.fog,extent*3,extent*16);
  const hemisphere=new THREE.HemisphereLight(0xcfe2ff,0x8a7a62,.35);scene.add(hemisphere);
  const sun=new THREE.DirectionalLight(0xffffff,3);sunLight(sun,sunDir);scene.add(sun,sun.target);fitShadow(sun,bounds,sunDir,tier.shadow);
  // Shadows give a small model (a villa, a building) its depth; a very large one
  // (every pallet of a warehouse) keeps the frame rate instead.
  let triangles=0,modelMeshes=0;gltf.scene.traverse(object=>{if(object.isMesh){modelMeshes++;triangles+=(object.geometry.index?.count||object.geometry.attributes.position?.count||0)/3;}});
  if(triangles<400000){
    renderer.shadowMap.enabled=true;renderer.shadowMap.type=THREE.PCFSoftShadowMap;sun.castShadow=true;
    gltf.scene.traverse(object=>{if(object.isMesh){object.castShadow=true;object.receiveShadow=true;}});
  }
  // One horizontal cut for every material: a floor's rooms seen from above, or
  // the top floor without its roof. Off until a floor is chosen.
  const cut=new THREE.Plane(new THREE.Vector3(0,-1,0),1e9);
  gltf.scene.traverse(object=>{if(!object.isMesh)return;for(const material of Array.isArray(object.material)?object.material:[object.material])material.clippingPlanes=[cut];});
  const surfaces=createLook({tier,maxAnisotropy:renderer.capabilities.getMaxAnisotropy()});
  const presentation=new THREE.Group();presentation.userData.presentationOnly=true;scene.add(presentation);
  dressDesignerModel(gltf.scene,surfaces,presentation,bounds);
  const camera=new THREE.PerspectiveCamera(45,1,Math.max(.05,extent/4000),extent*30);
  const shell=element('div',null,null,'cw-designer-viewer');
  const bar=element('div',null,shell,'cw-designer-viewer-bar');bar.style.cssText='display:flex;flex-wrap:wrap;gap:6px;margin:0 0 8px';
  const stage=element('div',null,shell,'cw-designer-viewer-stage');stage.style.cssText='position:relative;width:100%;height:min(70vh,640px);border-radius:12px;overflow:hidden';
  const canvas=renderer.domElement;canvas.style.cssText='width:100%;height:100%;display:block;touch-action:none';canvas.tabIndex=0;
  canvas.setAttribute('aria-label','مجسّم المصمم ثلاثي الأبعاد');stage.append(canvas);
  const controls=new OrbitControls(camera,canvas);controls.maxDistance=extent*8;controls.maxPolarAngle=Math.PI*.98;controls.enableDamping=false;
  let disposed=false,ao=null,settleTimer=0,water=null,lastInput=performance.now(),visible=true,degraded=false,still=null;
  // A frame: water time, then AO only for a settled view (never while walking or
  // dragging), so moving stays as fast as it was.
  const draw=settled=>{
    if(disposed||still?.active||renderer.xr.isPresenting)return;
    surfaces.tick(performance.now());
    if(ao&&settled&&!walk)ao.render();else renderer.render(scene,camera);
  };
  const render=()=>{
    if(disposed)return;draw(!ao);lastInput=performance.now();
    if(ao){clearTimeout(settleTimer);settleTimer=setTimeout(()=>draw(true),180);}
    startWater();
  };
  // The pool's surface moves at about 30 frames a second while the model is on
  // screen and someone used it in the last minute; never on weak devices or with
  // reduced motion, and never while the page is hidden.
  function startWater(){
    if(water||disposed||!tier.water||!surfaces.hasWater)return;
    let last=0;const gaps=[],frustum=new THREE.Frustum(),matrix=new THREE.Matrix4(),box=new THREE.Box3();
    // Only while a pool is actually in the picture.
    const pool=()=>{matrix.multiplyMatrices(camera.projectionMatrix,camera.matrixWorldInverse);frustum.setFromProjectionMatrix(matrix);
      return surfaces.waterMeshes().some(mesh=>mesh.visible&&frustum.intersectsBox(box.setFromObject(mesh)));};
    const tick=now=>{
      if(disposed||document.hidden||!visible||now-lastInput>60000){water=null;return;}
      if(now-last>=32&&pool()){
        if(last&&!walk&&!still?.active){gaps.push(now-last);if(gaps.length>=24){gaps.sort((a,b)=>a-b);if(gaps[12]>70)degrade();gaps.length=0;}}
        last=now;if(!walk)draw(true);
      }
      water=requestAnimationFrame(tick);
    };
    water=requestAnimationFrame(tick);
  }
  // A device that cannot keep up drops AO, then resolution and the water motion.
  function degrade(){
    if(ao){ao.dispose();ao=null;}else if(renderer.getPixelRatio()>1){renderer.setPixelRatio(Math.max(1,renderer.getPixelRatio()*.75));resize();}
    else{tier.water=false;surfaces.setWaveScale(.6);}
    degraded=true;
  }
  if(tier.ao)createAmbientOcclusion(renderer,scene,camera,{clippingPlanes:[cut],transparent:mesh=>mesh.material?.transparent===true,focus:()=>camera.position.distanceTo(controls.target)})
    .then(pass=>{if(disposed){pass.dispose();return;}ao=pass;draw(true);}).catch(()=>{});
  const look=(position,target)=>{camera.position.copy(position);controls.target.copy(target);camera.updateProjectionMatrix();controls.update();render();};
  // Frame a box from a direction, wide enough for the canvas: a phone in portrait
  // sees less across than up and down.
  const fit=(box,direction)=>{
    const sphere=box.getBoundingSphere(new THREE.Sphere()),vertical=THREE.MathUtils.degToRad(camera.fov),across=2*Math.atan(Math.tan(vertical/2)*(camera.aspect||1));
    const distance=sphere.radius/Math.sin(Math.min(vertical,across)/2)*1.02;
    look(sphere.center.clone().addScaledVector(direction.clone().normalize(),distance),sphere.center);
  };
  // From the sunny side, 55 degrees off the sun and a little above eye level:
  // the facades in view are lit, the shadows fall away from the camera.
  const homeDirection=new THREE.Vector3(sunDir.x,0,sunDir.z).normalize().applyAxisAngle(new THREE.Vector3(0,1,0),THREE.MathUtils.degToRad(55)).multiplyScalar(.9).setY(.42);
  const home=()=>fit(bounds,homeDirection);
  // Floors and the roof from the names the designer gives its parts: every pilot
  // model names storeys L0, L1, level_L2 or B1, and the roof RF, ROOF, roof or
  // «ROOF_السطح»; some (the villa) have no separate roof.
  const {levels,roofs}=designerParts(gltf.scene);
  const button=(label,action,pressed,host=bar)=>{const b=element('button',label,host);b.type='button';if(pressed!==undefined)b.setAttribute('aria-pressed',String(pressed));b.addEventListener('click',action);return b;};
  const cutHeight=1.4;     // a plan cut: walls, doors and furniture below it, nothing above
  let cutAt=null,roofShown=true,roofButton=null;
  const setCut=height=>{cutAt=height;cut.constant=height==null?1e9:height;};
  const setRoof=shown=>{roofShown=shown;for(const roof of roofs)roof.visible=shown;};
  const floorButtons=[];
  const markFloor=active=>floorButtons.forEach(([b,key])=>b.setAttribute('aria-pressed',String(key===active)));
  const resetLabels=()=>{if(roofButton){roofButton.textContent='إخفاء السقف';roofButton.setAttribute('aria-pressed','false');}};
  const lookDown=box=>fit(box,new THREE.Vector3(.3,1,.6));
  button('المنظر العام',()=>{setCut(null);setRoof(true);markFloor(null);resetLabels();home();});
  // «إخفاء السقف» always shows the inside: a separate roof is hidden; without one,
  // the top floor is cut at plan height.
  if(roofs.length||levels.length){
    roofButton=button('إخفاء السقف',()=>{
      const hide=roofShown&&cutAt==null;
      if(!hide){setCut(null);setRoof(true);markFloor(null);resetLabels();render();return;}
      if(roofs.length)setRoof(false);else setCut(levels[levels.length-1].floor+cutHeight);
      roofButton.textContent='إظهار السقف';roofButton.setAttribute('aria-pressed','true');render();
    },false);
  }
  // The designer's own cameras (top, a forklift driver in an aisle, a dock...);
  // a model without any gets a view from above and one from the other side.
  (gltf.cameras||[]).forEach((source,index)=>{
    const position=source.getWorldPosition(new THREE.Vector3()),direction=source.getWorldDirection(new THREE.Vector3());
    const reach=Math.max(3,Math.min(extent,position.distanceTo(center)*.6));
    const target=position.clone().addScaledVector(direction,reach);
    const name=String(source.name||'').replace(/[_-]+/g,' ').trim();
    const b=button(designerCameraLabel(name,index),()=>look(position,target));if(name)b.title=name;
  });
  if(!(gltf.cameras||[]).length){
    button('من أعلى',()=>fit(bounds,new THREE.Vector3(0,1,.02)));
    button('الجهة الأخرى',()=>fit(bounds,new THREE.Vector3(-.55,.45,-.75)));
  }
  // A floor at a time: that floor and the ones below, cut at plan height, seen
  // from above. Shown for buildings of two floors or more.
  if(levels.length>=2){
    const floors=element('div',null,shell,'cw-designer-viewer-floors');floors.style.cssText='display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:0 0 8px';
    floors.setAttribute('role','group');floors.setAttribute('aria-label','الأدوار');stage.before(floors);
    element('span','الأدوار:',floors).style.cssText='font-weight:700';
    for(const level of levels){
      const b=button(level.label,()=>{setRoof(true);setCut(level.floor+cutHeight);markFloor(level.key);resetLabels();lookDown(level.box);},false,floors);
      floorButtons.push([b,level.key]);
    }
  }
  const resize=()=>{if(disposed||renderer.xr.isPresenting)return;const w=stage.clientWidth,h=stage.clientHeight;if(!w||!h)return;camera.aspect=w/h;camera.updateProjectionMatrix();renderer.setSize(w,h,false);render();};
  const observer=new ResizeObserver(resize);controls.addEventListener('change',render);

  // Walk inside at eye height (every device): a joystick (or WASD / arrows) moves,
  // dragging looks around. It starts where the designer put a camera inside.
  const ground=levels.find(level=>level.n>=0)||levels[0];
  const floor=ground?ground.floor:bounds.min.y,eyeHeight=1.6,speed=Math.max(2,Math.min(8,extent/60));
  // The walk starts at the first camera standing inside a storey (the designer
  // puts two or three at 1.6 m in the main spaces), else one named for an inside place.
  const insideCamera=(gltf.cameras||[]).find(c=>{const at=c.getWorldPosition(new THREE.Vector3());
      return levels.some(({box})=>at.x>box.min.x&&at.x<box.max.x&&at.z>box.min.z&&at.z<box.max.z&&at.y>box.min.y&&at.y<box.min.y+3.2);})
    ||(gltf.cameras||[]).find(c=>/aisle|driver|inside|interior|hall|dock|walk|lobby|living|majlis/i.test(c.name||''));
  let walk=null;
  const walkButton=button('تجوّل بالداخل',()=>{if(walk)stopWalk();else startWalk();},false);
  // «لقطة عالية الجودة»: the current view as a still with soft shadows and sky
  // occlusion, accumulated over several seconds, saved as a PNG (render/realism.mjs).
  still=createStill({renderer,scene,camera,host:stage,sun,bounds,tier,lights:[hemisphere],fileName:'acs-لقطة.png',
    onStart:()=>{if(walk)stopWalk();controls.enabled=false;},onEnd:()=>{controls.enabled=true;fitShadow(sun,bounds,sunDir,tier.shadow);renderer.shadowMap.needsUpdate=true;render();}});
  const stillButton=button('لقطة عالية الجودة',()=>{if(!still.active)still.start(options.still);});
  stillButton.title='صورة ثابتة بظلال ناعمة وإضاءة أدقّ للمنظر الحالي، تُحفظ على جهازك';
  function startWalk(){
    setCut(null);setRoof(true);markFloor(null);resetLabels();
    const start=insideCamera?insideCamera.getWorldPosition(new THREE.Vector3()):(ground?ground.box.getCenter(new THREE.Vector3()):center.clone());
    const look=insideCamera?insideCamera.getWorldDirection(new THREE.Vector3()):new THREE.Vector3(0,0,-1);
    walk={yaw:Math.atan2(-look.x,-look.z),pitch:0,keys:new Set(),stick:{x:0,y:0},drag:null,frame:0,last:performance.now()};
    controls.enabled=false;camera.position.set(start.x,floor+eyeHeight,start.z);
    const pad=element('div',null,stage,'cw-walk-pad');
    pad.style.cssText='position:absolute;left:16px;bottom:16px;width:112px;height:112px;border-radius:50%;background:rgba(8,16,28,.38);border:2px solid rgba(255,255,255,.55);touch-action:none';
    pad.setAttribute('aria-hidden','true');
    const knob=element('div',null,pad);knob.style.cssText='position:absolute;left:36px;top:36px;width:40px;height:40px;border-radius:50%;background:rgba(255,255,255,.85);pointer-events:none';
    const hint=element('p','حرّك الدائرة للمشي، واسحب الشاشة للالتفات. على الحاسب: الأسهم أو WASD.',stage);
    hint.style.cssText='position:absolute;top:10px;inset-inline:10px;margin:0;padding:6px 10px;border-radius:8px;background:rgba(8,16,28,.6);color:#fff;font-size:13px;text-align:center;pointer-events:none';
    const stickAt=event=>{const box=pad.getBoundingClientRect(),dx=(event.clientX-box.left-56)/46,dy=(event.clientY-box.top-56)/46,len=Math.hypot(dx,dy)||1,k=Math.min(1,len)/len;
      walk.stick={x:dx*k,y:dy*k};knob.style.left=(36+walk.stick.x*36)+'px';knob.style.top=(36+walk.stick.y*36)+'px';};
    const stickEnd=()=>{walk.stick={x:0,y:0};knob.style.left=knob.style.top='36px';};
    pad.addEventListener('pointerdown',event=>{event.stopPropagation();pad.setPointerCapture(event.pointerId);stickAt(event);});
    pad.addEventListener('pointermove',event=>{if(pad.hasPointerCapture(event.pointerId))stickAt(event);});
    pad.addEventListener('pointerup',stickEnd);pad.addEventListener('pointercancel',stickEnd);
    walk.down=event=>{if(event.target===canvas){walk.drag={x:event.clientX,y:event.clientY};canvas.setPointerCapture(event.pointerId);}};
    walk.move=event=>{if(!walk.drag)return;walk.yaw-=(event.clientX-walk.drag.x)*.005;walk.pitch=Math.max(-1.2,Math.min(1.2,walk.pitch-(event.clientY-walk.drag.y)*.004));walk.drag={x:event.clientX,y:event.clientY};};
    walk.up=()=>{walk.drag=null;};
    walk.keyDown=event=>{if(/^(Arrow|Key[WASD])/.test(event.code)){walk.keys.add(event.code);event.preventDefault();}};
    walk.keyUp=event=>walk.keys.delete(event.code);
    canvas.addEventListener('pointerdown',walk.down);canvas.addEventListener('pointermove',walk.move);canvas.addEventListener('pointerup',walk.up);
    window.addEventListener('keydown',walk.keyDown);window.addEventListener('keyup',walk.keyUp);
    walk.pad=pad;walk.hint=hint;
    const tick=now=>{
      if(!walk||disposed)return;
      const dt=Math.min(.1,(now-walk.last)/1000);walk.last=now;
      let forward=-walk.stick.y,strafe=walk.stick.x;
      if(walk.keys.has('KeyW')||walk.keys.has('ArrowUp'))forward+=1;if(walk.keys.has('KeyS')||walk.keys.has('ArrowDown'))forward-=1;
      if(walk.keys.has('KeyD')||walk.keys.has('ArrowRight'))strafe+=1;if(walk.keys.has('KeyA')||walk.keys.has('ArrowLeft'))strafe-=1;
      const sin=Math.sin(walk.yaw),cos=Math.cos(walk.yaw);
      camera.position.x+=(-sin*forward+cos*strafe)*speed*dt;camera.position.z+=(-cos*forward-sin*strafe)*speed*dt;
      camera.rotation.set(walk.pitch,walk.yaw,0,'YXZ');render();
      walk.frame=requestAnimationFrame(tick);
    };
    walk.frame=requestAnimationFrame(tick);
    walkButton.textContent='إنهاء التجول';walkButton.setAttribute('aria-pressed','true');
  }
  function stopWalk(){
    if(!walk)return;cancelAnimationFrame(walk.frame);
    canvas.removeEventListener('pointerdown',walk.down);canvas.removeEventListener('pointermove',walk.move);canvas.removeEventListener('pointerup',walk.up);
    window.removeEventListener('keydown',walk.keyDown);window.removeEventListener('keyup',walk.keyUp);
    walk.pad.remove();walk.hint.remove();walk=null;controls.enabled=true;
    walkButton.textContent='تجوّل بالداخل';walkButton.setAttribute('aria-pressed','false');home();
  }

  // AR on an iPhone or iPad: the model as USDZ in Apple's viewer (Quick Look),
  // table-top size; pinch to scale it. Made in the browser on the first tap.
  const probe=document.createElement('a');
  if(probe.relList?.supports?.('ar')){
    const arButton=button('شاهده في مكانك (AR)',async()=>{
      arButton.disabled=true;const label=arButton.textContent;arButton.textContent='جارٍ تجهيز الواقع المعزز…';
      try{
        const url=await designerUSDZ();
        const link=document.createElement('a');link.rel='ar';link.href=url+'#allowsContentScaling=1';link.append(document.createElement('img'));link.click();
      }catch(error){options.onFailure?.('تعذّر تجهيز الواقع المعزز على هذا الجهاز. يمكنك تنزيل المجسّم من ملفات التصميم.');}
      finally{arButton.disabled=false;arButton.textContent=label;}
    });
  }
  let usdzUrl=null;
  async function designerUSDZ(){
    if(usdzUrl)return usdzUrl;
    const {USDZExporter}=await import('three/addons/exporters/USDZExporter.js');
    const scale=1.2/Math.max(size.x,size.z,1),copy=surfaces.withSource(()=>gltf.scene.clone(true)),wrap=new THREE.Group();
    copy.scale.setScalar(scale);copy.position.set(-center.x*scale,-floor*scale,-center.z*scale);wrap.add(copy);wrap.updateMatrixWorld(true);
    const data=await new USDZExporter().parse(wrap,{quickLookCompatible:true});
    usdzUrl=URL.createObjectURL(new Blob([data],{type:'model/vnd.usdz+zip'}));
    return usdzUrl;
  }

  // AR (Android with ARCore) and VR headsets through WebXR, where the browser has it.
  // AR: the model at table-top size on the floor 1.5 m ahead. VR: full size, standing
  // where the designer put a camera inside.
  async function enterXR(mode){
    if(walk)stopWalk();
    const session=await navigator.xr.requestSession(mode,{optionalFeatures:['local-floor']});
    const kept={background:scene.background,fog:scene.fog,position:holder.position.clone(),scale:holder.scale.clone()};
    presentation.visible=false;scene.fog=null;
    if(mode==='immersive-ar'){
      const s=1.2/Math.max(size.x,size.z,1);scene.background=null;holder.scale.setScalar(s);holder.position.set(-center.x*s,-floor*s,-center.z*s-1.5);
    }else{
      const at=insideCamera?insideCamera.getWorldPosition(new THREE.Vector3()):center;holder.scale.setScalar(1);holder.position.set(-at.x,-floor,-at.z);
    }
    renderer.xr.enabled=true;renderer.xr.setReferenceSpaceType('local-floor');
    session.addEventListener('end',()=>{
      renderer.setAnimationLoop(null);renderer.xr.enabled=false;
      scene.background=kept.background;scene.fog=kept.fog;presentation.visible=true;holder.position.copy(kept.position);holder.scale.copy(kept.scale);resize();home();
    });
    await renderer.xr.setSession(session);
    renderer.setAnimationLoop(()=>renderer.render(scene,camera));
  }
  if(navigator.xr?.isSessionSupported){
    const offer=(mode,label)=>navigator.xr.isSessionSupported(mode).then(ok=>{
      if(ok&&!disposed)button(label,()=>enterXR(mode).catch(()=>options.onFailure?.('تعذّر بدء '+label+' على هذا الجهاز.')));
    }).catch(()=>{});
    offer('immersive-ar','ضعه أمامك (AR)');offer('immersive-vr','نظارة الواقع الافتراضي (VR)');
  }

  function dispose(){
    if(disposed)return;still?.dispose();disposed=true;stopWalk();renderer.xr.getSession?.()?.end?.().catch?.(()=>{});
    if(water)cancelAnimationFrame(water);water=null;clearTimeout(settleTimer);seen?.disconnect();ao?.dispose();ao=null;
    if(usdzUrl)URL.revokeObjectURL(usdzUrl);delete container.acsDesignerViewer;delete container.acsStill;
    observer.disconnect();controls.removeEventListener('change',render);controls.dispose();
    canvas.removeEventListener('webglcontextlost',contextLost);
    surfaces.dispose();releaseObject(scene);sky.dispose();scene.environment=null;scene.background=null;renderer.renderLists.dispose();renderer.dispose();
    if(container.contains(shell))shell.remove();
  }
  const contextLost=event=>{event.preventDefault();dispose();options.onFailure?.('فُقد سياق الرسوم على هذا الجهاز. أعد فتح المجسّم أو نزّل الملف من ملفات التصميم.');};
  canvas.addEventListener('webglcontextlost',contextLost);
  if(!current()){dispose();return()=>{};}
  // The water and AO only run while the viewer is on screen.
  const seen=globalThis.IntersectionObserver?new IntersectionObserver(rows=>{visible=rows.some(row=>row.isIntersecting);if(visible)startWater();}):null;
  container.replaceChildren(shell);observer.observe(stage);seen?.observe(stage);resize();home();
  // Read-only state for tests and support; it changes nothing.
  container.acsDesignerViewer={inspect:()=>({walking:!!walk,camera:camera.position.toArray(),floor,eyeHeight,
    roofs:roofs.length,roofShown:roofs.every(roof=>roof.visible),cameras:(gltf.cameras||[]).length,
    floors:levels.map(level=>({key:level.key,label:level.label,floor:level.floor})),cut:cutAt,shadows:renderer.shadowMap.enabled,
    buttons:[...bar.querySelectorAll('button')].map(b=>b.textContent),xr:!!renderer.xr.isPresenting,
    model:{meshes:modelMeshes,triangles},
    realism:{tier:tier.name,reason:tier.reason,pixelRatio:renderer.getPixelRatio(),shadowMap:sun.shadow.mapSize.x,ao:!!ao,water:!!water,waterSurfaces:surfaces.waterMeshes().length,
      kinds:{...surfaces.kinds},sky:scene.background===sky.texture,coping:presentation.children.filter(o=>o.userData.acsCoping).length,degraded,still:still?.rendering?'rendering':still?.active?'done':'idle'}})};
  // One still of the view as the owner placed it (ui/photoreal.mjs), as the approved viewer draws one.
  container.acsStill=(ratio,read)=>{if(disposed||renderer.xr.isPresenting)return null;const before=renderer.getPixelRatio();try{renderer.setPixelRatio(ratio);renderer.render(scene,camera);return read(canvas);}finally{renderer.setPixelRatio(before);render();}};
  // «ألبوم صور واقعية» (ui/album-views.mjs), as the approved viewer: the whole building (no cut, the roof shown) for each view.
  attachAlbumViews(container,{camera,render,scene:()=>({built:[...levels.map(level=>level.box),...roofs.map(roof=>new THREE.Box3().setFromObject(roof))].reduce((box,part)=>box.union(part),new THREE.Box3()).union(levels.length?new THREE.Box3():bounds),
    front:new THREE.Vector3(homeDirection.x,0,homeDirection.z),ground:floor,fov:45,pools:surfaces.waterMeshes().map(mesh=>new THREE.Box3().setFromObject(mesh)),
    inside:insideCamera?{position:insideCamera.getWorldPosition(new THREE.Vector3()),direction:insideCamera.getWorldDirection(new THREE.Vector3())}:null}),
    prepare:()=>{const kept={cut:cutAt,roof:roofShown};setCut(null);setRoof(true);return()=>{setCut(kept.cut);setRoof(kept.roof);};}});
  return dispose;
}
