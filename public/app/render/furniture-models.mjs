// Real furniture for the furnished show: pieces (Poly Haven's, CC0, and ACS's own) that stand in for
// some of the shapes render/staging.mjs draws itself.
//
// PRESENTATION ONLY, like the rest of the staging. A piece is drawn only where the staging plan
// already put an item of its kind, in that item's place and turn, inside that item's box; the
// plan, the colliders and the design are the same with or without them.
//
// Loading: never in the page's first work. The page builds its staging as before; afterwards it
// asks furnitureFor() for the pieces that set may use and, once they are here, builds the set
// again with them (createStaging's `models`). A piece that cannot be fetched or read is left
// out and its item keeps the drawn shape. The loader of the glTF format is imported only then,
// so the page's opening modules are what they were.
//
// Cost: a set spends at most PIECE_TRIANGLES on pieces (all its instances, every storey), by
// its detail; kinds are taken in PIECE_ORDER while they fit, and only those are fetched. A kind
// that does not fit keeps its drawn shape everywhere, so a room never mixes the two.
//
// The files are prepared by tools/build_furniture_models.py and listed, with their source and
// licence, in public/assets/furniture/manifest.json; the page learns their addresses from it.
import * as THREE from 'three';

export const FURNITURE_VERSION='acs-furniture/1';
export const FURNITURE_MANIFEST='/assets/furniture/manifest.json';

// What a set may spend on pieces, in triangles: at full detail (a desktop, a house) and at the
// lighter detail a phone or a large building is drawn with. The example apartment building
// (1,010 items) is drawn in about 260,000 triangles at full detail and 85,000 at the lighter.
export const PIECE_TRIANGLES={full:400000,light:150000};
// The order kinds are taken in: what a visitor looks at first in a room, and cheap, first.
export const PIECE_ORDER=['sofa','armchair','coffee_long','coffee_round','pendant','bed','side_table','dining_chair','plant_small','plant_tall','wc','forklift'];
// Shades hung over a table: three over a long one, as the drawn pendant (staging.mjs).
export function pendantGlobes(item){return item&&item.w>.8?3:1;}

// Which piece stands in for an item of the staging plan, or null to keep the drawn shape.
// Every piece faces +z (its front), as an item's own frame does (staging.mjs Pen).
// How far a piece may be stretched one way against another before it no longer looks like itself.
const STRETCH=1.3;
// A sofa or a double bed only where the item is near the piece's own proportions (width to
// depth, within what fitScale may stretch): a single bed or a very long sofa keeps its drawn shape.
const near=(i,ratio)=>{const r=i.w/i.d/ratio;return r<=STRETCH&&r>=1/STRETCH;};
const PICK={
  sofa:i=>near(i,2.23)?'sofa':null,
  bed:i=>!i.clinical&&near(i,.893)?'bed':null,
  // its item is wider than a WC (the room to use it): the piece keeps its shape inside it
  wc:i=>i.w>=.36&&i.d>=.6?'wc':null,
  forklift:()=>'forklift',
  armchair:()=>'armchair',
  chair:()=>'dining_chair',
  // the low square majlis table with its tray keeps its own shape
  coffee:i=>i.square?null:(Math.max(i.w,i.d)/Math.max(.01,Math.min(i.w,i.d))>=1.4?'coffee_long':'coffee_round'),
  plant:i=>(i.h||1.4)>=.9&&Math.min(i.w,i.d)>=.4?'plant_tall':'plant_small',
  nightstand:()=>'side_table',
  pendant:()=>'pendant',
};
// What the design itself holds is drawn as a real piece where one is a plain likeness of it, fitted to
// the design's own place and size; a cupboard of its own keeps its drawn shape.
const GIVEN_PIECES=new Set(['chair','armchair','coffee','plant','sofa','bed','wc']);
// A sofa narrower than 1.3 m is drawn as an armchair by staging.mjs: the same piece stands in.
export function modelFor(item){
  if(!item||item.given&&!GIVEN_PIECES.has(item.kind))return null;
  if(item.kind==='sofa'&&item.w<1.3)return item.given?null:'armchair';
  const pick=PICK[item.kind];
  return pick?pick(item):null;
}
// The pieces a staging plan would use (stageBuilding / designerStaging output).
export function modelsWanted(plan){
  const names=new Set();
  for(const entry of plan?.rooms||[])for(const item of entry.items||[]){const name=modelFor(item);if(name)names.add(name);}
  return names;
}

// The kinds a set may draw as pieces: `triangles` gives each kind's triangles (the manifest's,
// or a loaded piece's); a kind with none given is never taken.
export function piecesFor(plan,triangles,detail=1){
  const cost=new Map();
  for(const entry of plan?.rooms||[])for(const item of entry.items||[]){
    const name=modelFor(item);if(!name)continue;
    const each=Number(triangles?.[name]);
    cost.set(name,(cost.get(name)||0)+(each>0?each:Infinity)*(name==='pendant'?pendantGlobes(item):1));
  }
  const budget=detail>=.75?PIECE_TRIANGLES.full:PIECE_TRIANGLES.light,out=new Set();let spent=0;
  for(const name of PIECE_ORDER)if(cost.has(name)&&spent+cost.get(name)<=budget){out.add(name);spent+=cost.get(name);}
  return out;
}

// A larger building on a phone is furnished lightly, but for the storey people are shown first: its
// lowest one above ground is drawn in full, with a budget of its own (owner, 2026-12-24: the
// moving picture looked poor on his phone). Null where every storey is drawn alike.
export const NEAR_ITEMS=200;   // standing pieces
export function nearStorey(plan,detail=1){
  if(detail>=.75)return null;
  const count=new Map();
  for(const {room,items} of plan?.rooms||[])if(room?.level>=0)count.set(room.level,(count.get(room.level)||0)+(items||[]).filter(i=>!i.soft&&!i.wall&&!i.ceiling).length);
  const level=Math.min(...[...count].filter(([,n])=>n>0).map(([l])=>l));
  return count.size>1&&Number.isFinite(level)&&count.get(level)<=NEAR_ITEMS?level:null;
}
// The kinds drawn as pieces on each storey: `on(level)` gives the set, `all` every kind used.
export function piecesByStorey(plan,triangles,detail=1){
  const near=nearStorey(plan,detail),part=keep=>({rooms:(plan?.rooms||[]).filter(r=>keep(r.room?.level))});
  if(near===null){const all=piecesFor(plan,triangles,detail);return {near,all,on:()=>all};}
  const first=piecesFor(part(l=>l===near),triangles,detail),rest=piecesFor(part(l=>l!==near),triangles,detail);
  return {near,all:new Set([...first,...rest]),on:level=>level===near?first:rest};
}

// How a piece is fitted into its item's box (x across, y up, z front to back, metres):
//   scale each way to the box, unless that would stretch the piece more than STRETCH between two
//   of its directions; then the smallest of the three, alike in all directions. Height follows
//   the footprint (an item's `h` is the height of its collider, not of the piece), up to `tall`
//   where the piece names one: a sofa of 2.6 m is no higher than one of 2 m.
export const TALL={sofa:.88,bed:1.2};
export function fitScale(size,w,d,{h=null,grow=1,tall=Infinity}={}){
  const sx=w/size[0],sz=d/size[2];
  if(!(sx>0&&sz>0))return [1,1,1];
  if(Math.max(sx,sz)/Math.min(sx,sz)<=STRETCH){const sy=Math.min(Math.sqrt(sx*sz),tall/size[1]);return [sx,sy,sz];}
  const s=Math.min(sx,sz)*grow,limit=h?h/size[1]:Infinity;const u=Math.min(s,limit);return [u,u,u];
}
// A plant keeps its own shape, as tall as its item wants but never wider than a quarter more
// than its item's footprint (a corner plant must not reach through the wall behind it).
export function plantScale(size,w,d,h){
  const u=Math.min((h||1.4)/size[1],1.25*w/size[0],1.25*d/size[2]);
  return [u,u,u];
}

// --------------------------------------------------------------------- loading ----
const loaded=new Map();      // name → piece (kept for the page's life: every set reuses it)
let manifest=null;
function slowLink(){
  const c=typeof navigator!=='undefined'?navigator.connection:null;
  return !!(c&&(c.saveData||/(^|-)2g$/.test(String(c.effectiveType||''))));
}
async function readManifest(fetcher){
  if(!manifest)manifest=fetcher(FURNITURE_MANIFEST,{credentials:'same-origin'}).then(r=>{if(!r.ok)throw new Error('manifest '+r.status);return r.json();})
    .catch(e=>{manifest=null;throw e;});
  return manifest;
}
// A piece: its parts with the node transforms baked in, centred across and front to back, its
// lowest point on y=0. Its materials are the file's own, marked presentation-only.
// A file's quantized attributes (16-bit, normalized) are read out as plain numbers first: moved
// by its node's transform they no longer fit the [-1, 1] range they are stored in.
function plain(attr){
  const n=attr.count,s=attr.itemSize,out=new Float32Array(n*s),get=['getX','getY','getZ','getW'];
  for(let i=0;i<n;i++)for(let k=0;k<s;k++)out[i*s+k]=attr[get[k]](i);
  return new THREE.BufferAttribute(out,s);
}
export function pieceOf(name,scene){
  scene.updateMatrixWorld(true);
  const parts=[],box=new THREE.Box3();
  scene.traverse(o=>{
    if(!o.isMesh||!o.geometry)return;
    const g=new THREE.BufferGeometry();
    for(const key of ['position','normal','uv'])if(o.geometry.attributes[key])g.setAttribute(key,plain(o.geometry.attributes[key]));
    if(!g.attributes.position)return;
    if(o.geometry.index)g.setIndex(o.geometry.index.clone());
    for(const group of o.geometry.groups)g.addGroup(group.start,group.count,group.materialIndex);
    g.applyMatrix4(o.matrixWorld);
    g.computeBoundingBox();box.union(g.boundingBox);
    for(const m of Array.isArray(o.material)?o.material:[o.material]){m.userData.presentationOnly=true;}
    parts.push({geometry:g,material:o.material});
  });
  if(!parts.length||box.isEmpty())return null;
  const c=box.getCenter(new THREE.Vector3());
  let triangles=0;
  for(const p of parts){
    p.geometry.translate(-c.x,-box.min.y,-c.z);p.geometry.computeBoundingSphere();p.geometry.computeBoundingBox();
    p.geometry.userData.sharedFurniture=true;
    triangles+=(p.geometry.index?p.geometry.index.count:p.geometry.attributes.position.count)/3;
  }
  const size=box.getSize(new THREE.Vector3());
  return {name,parts,size:[size.x,size.y,size.z],triangles};
}
// The pieces a staging plan may draw at `detail`, chosen by the manifest's triangle counts and
// then fetched: a Map (only those that came). Never throws.
export async function furnitureFor(plan,{detail=1,fetcher=globalThis.fetch?.bind(globalThis),base='',force=false}={}){
  if(!fetcher||(!force&&slowLink())||!modelsWanted(plan).size)return new Map();
  let list;
  try{list=await readManifest(fetcher);}catch{return new Map();}
  const triangles={};for(const row of list?.pieces||[])triangles[row.name]=row.triangles;
  const names=piecesByStorey(plan,triangles,detail).all;
  return names.size?loadFurniture(names,{fetcher,base,force}):new Map();
}
// The named pieces as a Map (only those that came). Never throws: nothing found is an empty Map.
export async function loadFurniture(names,{fetcher=globalThis.fetch?.bind(globalThis),base='',force=false}={}){
  const out=new Map(),wanted=[...new Set(names||[])];
  for(const n of wanted)if(loaded.has(n))out.set(n,loaded.get(n));
  const missing=wanted.filter(n=>!loaded.has(n));
  if(!missing.length||!fetcher||(!force&&slowLink()))return out;
  let list;
  try{list=await readManifest(fetcher);}catch{return out;}
  let parse;
  try{
    const {GLTFLoader}=await import('three/addons/loaders/GLTFLoader.js');
    const reader=new GLTFLoader();
    // The pictures inside a .glb come as blob: addresses. three reads them with fetch() where
    // the browser has createImageBitmap, and the page's connect-src does not allow blob:; an
    // <img> may (img-src 'self' data: blob:). So every browser takes the image-element path
    // three itself takes on Safari.
    reader.register(parser=>{parser.textureLoader=new THREE.TextureLoader(parser.options.manager);return {name:'ACS_image_element_textures'};});
    parse=buf=>reader.parseAsync(buf,'');
  }catch{return out;}
  await Promise.all(missing.map(async name=>{
    const row=(list?.pieces||[]).find(p=>p.name===name);
    if(!row||!/^assets\/furniture\/[a-z0-9_]+\.glb$/.test(row.path||''))return;
    try{
      const res=await fetcher(base+'/'+row.path,{credentials:'same-origin'});if(!res.ok)return;
      const gltf=await parse(await res.arrayBuffer()),piece=pieceOf(name,gltf.scene);
      if(piece){loaded.set(name,piece);out.set(name,piece);}
    }catch(error){console.warn('ACS furniture piece skipped:',name,error?.message||error);}
  }));
  return out;
}
// Tests only: forget what was loaded.
export function forgetFurniture(){loaded.clear();manifest=null;}
