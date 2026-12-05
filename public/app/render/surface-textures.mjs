// Photographed surfaces for the visitor's 3D view (acs_pbr.json → texture_policy).
//
// The view draws its first picture with the patterns the code generates (plaster, tile, wood, the
// ground's paving). After that picture this module fetches the photographed sets the open building
// has a use for and puts each one in place of its pattern: same repeat in metres, same mean colour,
// the material's own colour and tint untouched. Nothing is fetched before the first frame, nothing
// outside assets/materials/, and nothing the contract's list does not name. A set that does not
// arrive leaves its pattern where it was. Presentation only: the model is not read for anything but
// the building's type, nothing is written to it, and an export is made with the patterns back on.
import * as THREE from 'three';
import { __ACS_SHARED } from '../shared-state.js';

const SITE_ROOT=new URL('../../',import.meta.url);
const MANIFEST_PATH='assets/materials/manifest.json';
// The contract's safe_asset_pattern, without .hdr: these are surface images only.
const SAFE_PATH=/^assets\/materials\/[A-Za-z0-9][A-Za-z0-9._-]{0,80}\.(png|jpg|jpeg|webp)$/;
const PHONE_WIDTH=820;

// A generated pattern names itself in userData.acsSurfacePattern (core/viewer.js getTex, the ground's
// paving in guest-presentation.mjs). userData.acsSurfaceModuleM is the metres one repeat covers when
// the texture's own `repeat` lays it out (the ground); patterns laid out by the geometry's UVs leave it
// out and the material's `texScale` is that length.
export function surfacePatternOf(texture){return texture?.userData?.acsSurfacePattern||null;}

export function surfaceSetFor(manifest,pattern,buildingType){
  const type=String(buildingType||'').toLowerCase();
  return manifest.sets.find(set=>{
    const rule=set.replaces||{};
    if(rule.pattern!==pattern)return false;
    if(rule.only_building_types&&!rule.only_building_types.includes(type))return false;
    return !(rule.except_building_types&&rule.except_building_types.includes(type));
  })||null;
}

export function validSurfaceManifest(manifest){
  if(manifest?.schema!=='acs.surface-textures/1'||!Array.isArray(manifest.sets))return false;
  const tiers=manifest.size_tiers,budget=manifest.download_budget_bytes;
  if(!tiers?.desktop||!tiers.phone||!tiers.constrained||!(budget?.phone>0)||!(budget.desktop>0))return false;
  return manifest.sets.every(set=>typeof set.id==='string'&&typeof set.replaces?.pattern==='string'
    &&Array.isArray(set.tile_size_m)&&set.tile_size_m.length===2&&set.tile_size_m.every(v=>v>0)
    &&Number.isFinite(set.normal_scale)&&set.maps&&Object.values(set.maps).every(byKind=>
      Object.values(byKind).every(file=>SAFE_PATH.test(file.path)&&file.bytes>0)));
}

/** Which file of a set a device tier takes for one map: the tier's size, else the set's other size. */
export function surfaceFile(set,kind,size){
  const exact=set.maps[String(size)]?.[kind];
  if(exact)return exact;
  for(const byKind of Object.values(set.maps))if(byKind[kind])return byKind[kind];
  return null;
}

export function createSurfaceTextures({renderer,scene,requestRender}){
  const records=new WeakMap();   // material → {set, generated:{map,bumpMap,bumpScale,normalMap,normalScale}}
  const targets=new Set();       // materials in the scene that show a generated pattern (or its stand-in)
  const loaded=new Map();        // set id → {set, base_color, normal} once every file of the set is in
  const pending=new Map();       // set id → promise of the above (null when the set failed)
  const variants=new Map();      // file path + repeat → texture sharing the file's one upload
  // frames_before_request: how many times the renderer had drawn the open building when the first
  // request for a photograph left (null until one does). It is never 0.
  const status={state:'idle',reason:null,error:null,tier:null,budget_bytes:null,bytes:0,frames_before_request:null,sets:{}};
  let manifestPromise=null,manifest=null,generation=0,suspended=false,buildingType=null,settled=Promise.resolve();
  let drawnAtRefresh=0;

  function skipReason(){
    try{
      if(new URLSearchParams(location.search).get('surfaces')==='generated')return 'asked_for_generated';
    }catch(e){/* no address to read */}
    if(renderer.acsInitialQuality?.profile==='SOFTWARE_CONSERVATIVE')return 'software_renderer';
    const link=typeof navigator!=='undefined'?navigator.connection:null;
    if(link&&(link.saveData||/(^|-)2g$/.test(link.effectiveType||'')))return 'data_saver';
    return null;
  }
  function tier(){
    const memory=typeof navigator!=='undefined'?navigator.deviceMemory:undefined;
    if(renderer.capabilities.maxTextureSize<4096||(memory&&memory<=2))return 'constrained';
    const narrow=typeof matchMedia==='function'&&matchMedia('(max-width: '+PHONE_WIDTH+'px)').matches;
    return narrow?'phone':'desktop';
  }
  function generatedOf(material){return records.get(material)?.generated.map||material.map;}
  function scan(){
    targets.clear();
    scene.traverse(node=>{
      if(!node.isMesh)return;
      for(const material of Array.isArray(node.material)?node.material:[node.material]){
        if(material?.isMeshStandardMaterial&&surfacePatternOf(generatedOf(material)))targets.add(material);
      }
    });
  }
  function variant(base,rx,ry){
    const key=base.name+'|'+rx.toFixed(5)+'|'+ry.toFixed(5);
    let texture=variants.get(key);
    if(!texture){
      texture=base.clone();texture.repeat.set(rx,ry);texture.needsUpdate=true;
      variants.set(key,texture);
    }
    return texture;
  }
  function put(material,entry){
    const record=records.get(material);
    const generated=record?.generated||{map:material.map,bumpMap:material.bumpMap,bumpScale:material.bumpScale,
      normalMap:material.normalMap,normalScale:material.normalScale.clone()};
    const moduleM=generated.map.userData.acsSurfaceModuleM||material.userData.texScale;
    if(!(moduleM>0))return false;
    const [tx,ty]=entry.set.tile_size_m;
    const rx=generated.map.repeat.x*moduleM/tx,ry=generated.map.repeat.y*moduleM/ty;
    material.map=variant(entry.base_color,rx,ry);
    material.bumpMap=null;
    if(entry.normal){
      material.normalMap=variant(entry.normal,rx,ry);
      material.normalScale.set(entry.set.normal_scale,entry.set.normal_scale);
    }
    records.set(material,{set:entry.set.id,generated});
    material.needsUpdate=true;
    return true;
  }
  function restore(material){
    const record=records.get(material);
    if(!record)return false;
    const g=record.generated;
    material.map=g.map;material.bumpMap=g.bumpMap;material.bumpScale=g.bumpScale;
    material.normalMap=g.normalMap;material.normalScale.copy(g.normalScale);
    records.delete(material);material.needsUpdate=true;
    return true;
  }
  function entryFor(material){
    if(!manifest)return null;
    const set=surfaceSetFor(manifest,surfacePatternOf(generatedOf(material)),buildingType);
    return set?loaded.get(set.id)||null:null;
  }
  // A set is put on, or taken back off when the building's type changed which set a pattern takes.
  function settle(material){
    const entry=entryFor(material),record=records.get(material);
    if(!entry)return record?restore(material):false;
    if(record?.set===entry.set.id)return false;
    return put(material,entry);
  }
  function settleAll(){
    if(suspended||status.reason)return 0;
    let changed=0;
    for(const material of targets)if(settle(material))changed++;
    if(changed)requestRender?.();
    return changed;
  }
  function loadImage(path,colour){
    const image=new Image();
    image.decoding='async';
    const arrived=new Promise((done,fail)=>{image.onload=done;image.onerror=()=>fail(new Error('image '+path));});
    image.src=new URL(path,SITE_ROOT).href;
    // decode() keeps the decoding off the frame that first draws the image; a browser that refuses
    // it for an image it did load still has the image.
    const ready=typeof image.decode==='function'?image.decode().catch(()=>arrived):arrived;
    return ready.then(()=>{
      if(!image.naturalWidth)throw new Error('empty image');
      const texture=new THREE.Texture(image);
      texture.name=path;
      texture.wrapS=texture.wrapT=THREE.RepeatWrapping;
      texture.colorSpace=colour?THREE.SRGBColorSpace:THREE.NoColorSpace;
      texture.anisotropy=Math.min(status.tier==='desktop'?8:4,renderer.capabilities.getMaxAnisotropy());
      return texture;
    });
  }
  function readManifest(){
    manifestPromise??=fetch(new URL(MANIFEST_PATH,SITE_ROOT),{credentials:'same-origin'})
      .then(reply=>{if(!reply.ok)throw new Error('manifest '+reply.status);return reply.json();})
      .then(data=>{if(!validSurfaceManifest(data))throw new Error('manifest refused');return manifest=data;});
    return manifestPromise;
  }
  function loadSet(set){
    if(pending.has(set.id))return pending.get(set.id);
    const sizes=manifest.size_tiers[status.tier],info=status.sets[set.id]={state:'loading',bytes:0};
    const colour=surfaceFile(set,'base_color',sizes.base_color),normal=surfaceFile(set,'normal',sizes.normal);
    const cost=(colour?.bytes||0)+(normal?.bytes||0);
    if(!colour||status.bytes+cost>status.budget_bytes){
      info.state=colour?'over_budget':'failed';
      pending.set(set.id,Promise.resolve(null));
      return pending.get(set.id);
    }
    status.bytes+=cost;info.bytes=cost;
    const promise=Promise.all([loadImage(colour.path,true),normal?loadImage(normal.path,false):null])
      .then(([base_color,normalMap])=>{
        const entry={set,base_color,normal:normalMap};
        loaded.set(set.id,entry);info.state='ready';
        return entry;
      },()=>{status.bytes-=cost;info.bytes=0;info.state='failed';return null;});
    pending.set(set.id,promise);
    return promise;
  }
  const frame=()=>new Promise(done=>requestAnimationFrame(done));
  const pause=()=>new Promise(done=>setTimeout(done,200));
  const idle=()=>new Promise(done=>typeof window.requestIdleCallback==='function'
    ?window.requestIdleCallback(done,{timeout:1500}):setTimeout(done,120));
  async function run(mine){
    // The building is on screen before any request: wait until the renderer has drawn it, then one
    // more frame and the browser's next idle moment. A page that is not drawing (the landing over
    // it, a hidden tab) waits, looking five times a second.
    while(renderer.info.render.frame===drawnAtRefresh){
      await pause();
      if(mine!==generation)return;
    }
    await frame();await idle();
    if(mine!==generation)return;
    status.frames_before_request??=renderer.info.render.frame-drawnAtRefresh;
    await readManifest();
    if(mine!==generation)return;
    status.tier??=tier();
    status.budget_bytes??=manifest.download_budget_bytes[status.tier==='desktop'?'desktop':'phone'];
    scan();
    const wanted=manifest.sets.filter(set=>[...targets].some(material=>
      surfaceSetFor(manifest,surfacePatternOf(generatedOf(material)),buildingType)===set));
    for(const set of wanted){
      const entry=await loadSet(set);
      if(mine!==generation)return;
      if(!entry)continue;
      scan();settleAll();
      await frame();                                    // one set's upload per frame
      if(mine!==generation)return;
    }
    status.state='ready';
  }
  function refresh(context={}){
    if('buildingType' in context)buildingType=context.buildingType;
    const mine=++generation;
    drawnAtRefresh=renderer.info.render.frame;
    scan();
    status.reason=skipReason();
    if(status.reason){status.state='skipped';return settled=Promise.resolve();}
    settleAll();                                        // sets already in memory: no flash on a rebuild
    requestRender?.();                                  // the frame `run` waits for
    status.state='loading';
    return settled=run(mine).catch(error=>{
      if(mine!==generation)return;
      status.state='failed';status.error=String(error?.message||error).slice(0,120);
    });
  }
  // A material made after the build (a recolour) takes its set at once when the set is in memory.
  function adopt(material){
    if(!material?.isMeshStandardMaterial||!surfacePatternOf(material.map))return;
    targets.add(material);
    if(!suspended&&!status.reason&&settle(material))requestRender?.();
  }
  __ACS_SHARED.surfaceMaterial=adopt;
  return {
    refresh,
    /** Patterns back on one material that is about to be disposed or handed elsewhere. */
    release(material){targets.delete(material);return restore(material);},
    /** Patterns back on everything (an export carries what it carried before); `resume` undoes it. */
    suspend(){suspended=true;scan();let n=0;for(const material of targets)if(restore(material))n++;return n;},
    resume(){suspended=false;scan();return settleAll();},
    whenSettled(){return settled;},
    // materials: surfaces of the open building that show a generated pattern or its photograph;
    // without_set: those whose pattern no photographed set stands in for (metal, marble, fabric).
    state(){
      let shown=0,bare=0;
      for(const material of targets){
        if(records.has(material))shown++;
        else if(manifest&&!surfaceSetFor(manifest,surfacePatternOf(material.map),buildingType))bare++;
      }
      return {...status,sets:JSON.parse(JSON.stringify(status.sets)),materials:targets.size,photographed:shown,
        without_set:manifest?bare:null,suspended};
    },
  };
}
