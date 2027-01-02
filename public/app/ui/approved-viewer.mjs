import * as THREE from 'three';
import {drawAtScale,frameBounds} from '../render/frame-bounds.mjs';
import {arabicDigits,floorLabel,levelName,roofName,roomNameFromId,storeyTitle} from '../core/plan-labels.mjs';
import {siteStreets} from '../core/site-streets.mjs';
export {frameBounds};
import {attachAlbumViews} from './album-views.mjs';
import {eyeLevelFrame,streetFront} from './album-views.mjs';
// The visitor's staging (furniture shown for presentation), carried by the 3D viewer route
// since launch round 3 (L3-8) for the designer's model; the approved model's viewer draws none.
import {footprint,seedOf,stageBuilding} from '../render/staging-plan.mjs';
import {confirmedChildBeds} from '../core/household.mjs';
import {createStaging,showRoomSurfaces} from '../render/staging.mjs';
import {furnitureFor} from '../render/furniture-models.mjs';
// 2026-12-08: the street beside the plot, on the sides the design states (presentation only).
import {createStreetBand,sidewalkEye,statedStreets,streetBandLayout,streetNote} from '../render/street-band.mjs';
// Launch round 4: the walks' one pace and one Esc (L4-5), the visitor's tap rule for a room's
// card (room tap), and the clear size the card shows, as the visitor's card shows it.
import {createTapTracker} from './tap-gesture.mjs';
// Owner 2026-12-10: the model's tools under the model itself (layers, section, measure, sun,
// notes, text, the model file), not on a second page with a second copy of the model.
import {attachModelTools,designerLayer} from './model-tools.mjs';
import {WALK_SPEED,walkEscape,walkHeading,walkEndHeading,walkTrail,eventTime,WALK_END_VIEW,viewLight,interiorTop,stepAside} from './walk-rules.mjs';
import {roomCardLines,roomFacts as roomFactsOf} from '../core/room-dimensions.mjs';
// Round 5: the sheets' north («ش» and its arrow) in the corner of every view from above.
import {createNorthMarker,planNorthDeg} from '../render/north-marker.mjs';
// Round 5: its picture is named as every saved file is (ui/file-names.mjs), not «acs-لقطة.png».
import {exportFileName} from './file-names.mjs';
// The approved file's reading (glTF to GLB, node names, object sources), shared with the studio (owner 2026-12-17).
import {approvedObjectSources,decodeBase64,detailGroupKey,embeddedGLB,glbFromDocument,nodeIdentity,objectSourceFromExtras} from '../core/approved-gltf.mjs';
export {approvedObjectSources,decodeBase64,detailGroupKey,embeddedGLB,nodeIdentity,objectSourceFromExtras};
import {arrivingParts,groundOpenings,stairPart,stairwells,walkedStair as approvedStairPart} from '../core/stair-parts.mjs';
export {approvedStairPart};
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
// Pictures inside a .glb come as blob: addresses; three reads them with fetch() where the browser
// has createImageBitmap, and the site's connect-src does not allow blob: (audit FA-03). An <img>
// may (img-src blob:), so every browser takes three's image-element path, as furniture does.
const glbReader=()=>{const r=new GLTFLoader();r.register(p=>{p.textureLoader=new THREE.TextureLoader(p.options.manager);return {name:'ACS_image_element_textures'};});return r;};
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {realismTier,solarPosition,sunDirection,northFacing,sunLight,fitShadow,createSky,createLook,classifyDesignerPart,classifyApprovedPart,createAmbientOcclusion,createStill,createRefiner,TIER_ORDER,
  plantSite,boundaryWall,gateOnPlot,createLandscape,contactShadows,sandGeometry,LANDSCAPE_VERSION,PLANTING_LIMITS} from '../render/realism.mjs';

// Convert the compiler's self-contained glTF buffer into GLB in memory. The
// loader receives no external URI and therefore needs no additional CSP origin.
// Audit 2026-11-29 (PERF-01): Uint8Array.from over atob with a mapping function froze the main thread
// for 3.9 s on the 14.8 MB warehouse model. The native decoder where the browser
// has one, else a plain loop over the binary string (several times faster).
// The low wall drawn on the plot line when the site states its gates (presentation only).
const PLOT_WALL_M=1.2;
// A gate does not establish a wall. Never add the generic 1.2 m presentation
// layer over an owner's boundary decision, whether positive or negative.
export function allowIllustrativeWall(brief){
  const text=String(brief||'').replace(/[ً-ْـ]/g,'').replace(/[أإآ]/g,'ا');
  return !/(?:^|[^ء-ي])و?[بلف]?(?:ال)?(?:سور(?:ا)?|اسوار|سياج)(?![ء-ي])|حدود الارض مفتوحة|ارض مفتوحة|دون احاطة|\b(?:fenc(?:e|ing)|(?:perimeter|boundary) wall|open boundary)\b/i.test(text);
}
// Audit UX3D-08: bounds of the iPhone AR file, made in the phone's memory and opened by
// Quick Look. A model past them is offered as a download from the design files instead.
export const USDZ_MAX_TRIANGLES=1500000,USDZ_MAX_BYTES=64*1024*1024;
// Audit UX3D-09: what a failed start of AR or VR says (the button's words do not read as a noun).
export const XR_FAILURE={'immersive-ar':'تعذّر بدء الواقع المعزز على هذا الجهاز. يمكنك مشاهدة المجسّم هنا أو تنزيله من ملفات التصميم.',
  'immersive-vr':'تعذّر بدء الواقع الافتراضي على هذا الجهاز. يمكنك مشاهدة المجسّم هنا أو تنزيله من ملفات التصميم.'};
// Audit SLC-11: said before an AR or VR session starts: the room around the viewer, and the
// model's scale. The visitor's headset panel (workspace-ui-wiring.js) says the same words.
export const XR_CARE='انتبه لمحيطك أثناء التجوّل؛ المجسّم للعرض فقط وأبعاده تقريبية.';
let xrCareRead=false,xrCareCount=0;
// Before the first AR or VR start of a visit, XR_CARE over the view with «ابدأ» and «إلغاء».
// «ابدأ» starts the session (its tap is the gesture the browser asks for) and later starts go
// straight in; «إلغاء» or Esc leaves the view as it was and the button asks again. It is page
// content shown once before the session, never drawn into the session's frames.
export function xrCare(host,start){
  host.querySelector(':scope>.cw-xr-care')?.remove();
  if(xrCareRead){start();return null;}
  const box=element('div',null,host,'cw-xr-care'),id='cw-xr-care-'+(++xrCareCount);
  box.setAttribute('role','alertdialog');box.setAttribute('aria-label','قبل البدء');box.setAttribute('aria-describedby',id);
  box.style.cssText='position:absolute;inset-inline:12px;inset-block-end:12px;z-index:6;display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:10px 12px;border-radius:12px;background:Canvas;color:CanvasText;font-size:15px;line-height:1.6;box-shadow:0 6px 20px rgba(0,0,0,.3)';
  const text=element('p',XR_CARE,box);text.id=id;text.style.cssText='flex:1 1 100%;margin:0';
  const go=element('button','ابدأ',box),no=element('button','إلغاء',box);
  for(const b of [go,no]){b.type='button';b.style.cssText='min-height:44px;padding:0 18px;border-radius:22px;font:inherit';}
  go.style.fontWeight='700';
  go.addEventListener('click',()=>{xrCareRead=true;box.remove();start();});
  no.addEventListener('click',()=>box.remove());
  box.addEventListener('keydown',event=>{if(event.key==='Escape'){event.preventDefault();box.remove();}});
  go.focus({preventScroll:true});
  return box;
}
const VIEW_LABELS={exterior:'منظور خارجي',aerial:'من الأعلى',street:'مستوى الشارع',interior:'داخل الفراغ',cutaway:'قص الدور',detail:'تفصيل قريب'};
const KIND_LABELS={WALL:'جدار',FLOOR:'أرضية',ROOF:'سقف',DOOR:'باب',WINDOW:'نافذة',FURN:'عنصر',MEP:'خدمة',SITE:'موقع'};
// A pool, garden, deck or path on the plot (compiler extras acs_site_feature) is
// named as the owner named it («الحديقة الخلفية»), else by its kind.
const SITE_FEATURE_WORDS={boundary_wall:'سور الأرض',parking_stall:'موقف سيارة',pool:'مسبح',green:'حديقة',deck:'سطح خارجي',paving:'أرضية مرصوفة',gate:'بوابة',ramp:'منحدر',steps:'درج'};
export function siteFeatureTitle(feature){
  const name=typeof feature?.name==='string'?feature.name.trim().slice(0,80):'';
  return name||(Object.hasOwn(SITE_FEATURE_WORDS,String(feature?.kind))?SITE_FEATURE_WORDS[feature.kind]:'الموقع');
}
// Launch test 2026-12-02 (W-2): the warehouse's street is on the south (site.streets,
// and the design's assumption «الشارع من جهة الجنوب»), but the approved 3D chose its
// front from the doors on the envelope, which the guard house far to the south
// stretched: «مستوى الشارع» and «منظور خارجي» looked at the rear and the walk began at
// a rear emergency exit. The street side the design states decides the front.
// Plan sides as the model states them: N is -z, S +z, W -x, E +x.
const SIDE_OF_WORD={'الشمال':'N','شمال':'N','الجنوب':'S','جنوب':'S','الشرق':'E','شرق':'E','الغرب':'W','غرب':'W'};
export const STREET_FRONT={N:'nz',S:'pz',W:'nx',E:'px'};
// Final audit FA-8 (apartment, streets S then E): the projection's site carried no streets
// and the first street assumption read was «ارتداد على الشارع الثاني (الشرق)», so the
// street view and the album faced the east side, which has no door. The plot rules' streets
// (workspace state plot_rules.streets, `streets`) come next, then the front setback's side,
// then a street assumption that is not a corner plot's other street.
export function streetSides(site,assumptions,streets=null){
  const sides=list=>[...new Set((Array.isArray(list)?list:[]).map(s=>String(s).trim().toUpperCase()).filter(s=>Object.hasOwn(STREET_FRONT,s)))];
  const stated=siteStreets(site);
  if(stated.length)return stated;
  const plot=sides(streets);
  if(plot.length)return plot;
  const texts=(Array.isArray(assumptions)?assumptions:[]).filter(text=>typeof text==='string');
  for(const text of texts){const front=/ارتداد\s+أمامي\s*\((الشمال|الجنوب|الشرق|الغرب)\)/.exec(text);if(front)return [SIDE_OF_WORD[front[1]]];}
  for(const text of texts){
    for(const sentence of text.split(/[.؛\n]/)){
      for(const found of sentence.matchAll(/(?:ال)?شارع[^،,؛]{0,24}?(?:من\s+)?(?:جهة|ناحية|جانب)?\s*(الشمال|الجنوب|الشرق|الغرب|شمال|جنوب|شرق|غرب)/g))
        if(!/الثاني|ثانٍ|الخلفي|الجانبي/.test(found[0]))return [SIDE_OF_WORD[found[1]]];
    }
  }
  return [];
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
// ambient: a share of each surface's own colour added as glow, standing in for the
// sky's image light a plain material does not take (a room's walls would read black).
function orbitPreview(meshes,optional,ambient=.4){
  const materials=new Map();
  function lightweight(source){
    if(!source.isMeshStandardMaterial)return source;
    if(!materials.has(source)){
      const glow=source.emissive.clone().multiplyScalar(source.emissiveIntensity);
      if(!source.vertexColors)glow.add(source.color.clone().multiplyScalar(ambient*Math.min(1,source.envMapIntensity??1)));
      const material=new THREE.MeshLambertMaterial({
        color:source.color,emissive:glow,emissiveIntensity:1,
        map:source.userData.acsAssumedFinish?null:source.map,alphaMap:source.alphaMap,
        alphaTest:source.alphaTest,transparent:source.transparent,opacity:source.opacity,
        side:source.side,depthWrite:source.depthWrite,vertexColors:source.vertexColors,flatShading:source.flatShading,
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
// Turn a mesh in world space: `rotation` about the point `from`, which lands on `to`.
// Presentation only (where the viewer shows a part); its file geometry is unchanged.
function placeAbout(mesh,from,to,rotation){
  const world=new THREE.Matrix4().makeTranslation(to.x,to.y,to.z).multiply(rotation).multiply(new THREE.Matrix4().makeTranslation(-from.x,-from.y,-from.z)).multiply(mesh.matrixWorld);
  new THREE.Matrix4().copy(mesh.parent.matrixWorld).invert().multiply(world).decompose(mesh.position,mesh.quaternion,mesh.scale);mesh.updateMatrixWorld(true);
}
// A model is released whole. The parts of a compact approved file share their normal,
// UV and index arrays (acs_compiler GLTF_LAYOUTS), so disposing one part's geometry
// while the others are drawn would delete the buffers they still draw from.
function releaseObject(root){
  const geometry=new Set(),materials=new Set(),textures=new Set();
  root.traverse(object=>{if(object.geometry)geometry.add(object.geometry);for(const material of object.material?(Array.isArray(object.material)?object.material:[object.material]):[]){materials.add(material);for(const value of Object.values(material))if(value?.isTexture)textures.add(value);}});
  geometry.forEach(value=>value.dispose());textures.forEach(value=>value.dispose());materials.forEach(value=>value.dispose());
}
// How a door stands open while walking: one part or two of its closed leaf, each turned
// (and cut to its share) about the point `from`, which lands on `to`. The approved file
// tells how each door opens (extras.acs_door: the decision the sheets and the IFC draw):
// a leaf turns about 85 degrees on its hinge, a sliding door's halves go into the wall,
// a roller up under its head. An older file tells nothing: into the room that lists the
// door, hinged at the end nearer that room's side wall.
export function openDoor(told,box,room){
  const d=box.getSize(new THREE.Vector3()),c=box.getCenter(new THREE.Vector3()),alongX=d.x>=d.z,width=alongX?d.x:d.z,k=alongX?0:1;
  if(width<.3||(alongX?d.z:d.x)>width*.35)return [];
  const at=u=>alongX?new THREE.Vector3(u,c.y,c.z):new THREE.Vector3(c.x,c.y,u),lo=alongX?box.min.x:box.min.z,hi=lo+width;
  const cut=share=>new THREE.Matrix4().makeScale(alongX?share:1,1,alongX?1:share);
  const head=new THREE.Vector3(c.x,box.max.y,c.z);
  if(told?.style==='roller')return [{from:head,to:head,turn:new THREE.Matrix4().makeScale(1,.12,1)}];
  if(told?.style==='sliding')return [[lo,-1],[hi,1]].map(([end,way])=>({from:at(end),to:at(end+way*width/2),turn:cut(.5)}));
  let ways=Array.isArray(told?.leaves)?told.leaves.map(({hinge,closed,open})=>({hinge:hinge[k],latch:closed[k],side:Math.sign(open[1-k]-hinge[1-k])||1})):null;
  if(!ways){
    const middle=room.getCenter(new THREE.Vector3()),side=((alongX?Math.sign(middle.z-c.z):Math.sign(middle.x-c.x))||1)*(told?.opens==='outward'?-1:1);
    const high=alongX?room.max.x-box.max.x<box.min.x-room.min.x:room.max.z-box.max.z<box.min.z-room.min.z;
    ways=[{hinge:high?hi:lo,latch:high?lo:hi,side}];
  }
  // A turn about +Y takes +x towards -z and +z towards +x.
  return ways.map(({hinge,latch,side})=>({from:at(hinge),to:at(hinge),turn:new THREE.Matrix4().makeRotationY(THREE.MathUtils.degToRad(85)*side*Math.sign(latch-hinge)*(alongX?-1:1)).multiply(cut(Math.min(1,Math.abs(latch-hinge)/width)))}));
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
// Launch test 2026-12-06 (L3-16): with the roof shown over every floor, the top
// storey is under it, and its names floated over the roof: none then (null).
export function labelLevel(floor,preset,storeys,clip,roofShown=false){
  if(floor!==null)return floor;
  if(!storeys.length)return null;
  if(roofShown&&preset!=='cutaway')return null;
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

// --------------------------------------------------------------- room card ----
// Launch round 4 (room tap): the visitor's tour opens a room's card on the first tap on a
// room (ui/guest-room-card.mjs); the designer's model opened nothing and the approved model
// only an element's card («جدار · …»). Both viewers now open the room's card: its name, its
// storey, its area and its clear size, in the visitor's words (core/room-dimensions.mjs
// roomCardLines). ✕, Esc, a tap away from the rooms, a walk or another view closes it.
// action: an optional {label, run} button (the approved model's «تفاصيل هندسية»).
// Presentation only: nothing here writes to the model.
export function createRoomCard(stage,{onClose=null}={}){
  const card=element('section',null,stage,'cw-room-card');card.hidden=true;card.setAttribute('aria-live','polite');
  card.style.cssText='position:absolute;inset-block-end:12px;inset-inline-start:12px;z-index:4;width:min(300px,calc(100% - 24px));max-height:calc(100% - 24px);overflow-y:auto;box-sizing:border-box;padding:10px 12px;border:1px solid #c8cbc3;border-radius:12px;background:#fbfaf6;color:#213c40;font:14px/1.5 system-ui,sans-serif;text-align:start;box-shadow:0 7px 22px #21393033';
  const head=element('header',null,card);head.style.cssText='display:flex;align-items:center;justify-content:space-between;gap:8px';
  const name=element('h3',null,head);name.style.cssText='margin:0;padding:0;border:0;font-size:1.05rem;color:inherit';
  const close=element('button','✕',head);close.type='button';close.setAttribute('aria-label','إغلاق بطاقة الغرفة');
  const buttonStyle='min-height:44px;min-width:44px;padding:4px 12px;border:1px solid #a0b1ab;border-radius:8px;background:#fffdf8;color:#1e383a;font:inherit;cursor:pointer';
  close.style.cssText='flex:none;'+buttonStyle;
  const where=element('p',null,card);where.style.cssText='margin:2px 0 6px;color:#34594d';
  const list=element('dl',null,card);list.style.cssText='display:flex;gap:16px;margin:4px 0';
  const fact=label=>{const row=element('div',null,list);element('dt',label,row).style.cssText='color:#4a5c53;font-size:12px';const value=element('dd',null,row);value.style.cssText='margin:0;font-weight:700;font-size:15px';return value;};
  const area=fact('المساحة'),size=fact('الأبعاد');size.dir='rtl';
  const basis=element('p',null,card);basis.style.cssText='margin:2px 0 0;color:#4a5c53;font-size:12px';
  const more=element('button',null,card);more.type='button';more.style.cssText='margin-top:8px;'+buttonStyle;more.hidden=true;
  // onClose(facts, reason): 'close' (✕ or Esc), 'action' (its button), 'drop' (the viewer let it go).
  let shown=null,run=null;
  const hide=(reason='drop')=>{if(card.hidden)return;card.hidden=true;const was=shown;shown=null;run=null;onClose?.(was,reason);};
  close.addEventListener('click',()=>hide('close'));
  more.addEventListener('click',()=>{const action=run;hide('action');action?.();});
  // Esc closes the card first (a walk's Esc waits for it: ui/walk-rules.mjs).
  const key=event=>{if(event.key==='Escape'&&!card.hidden&&!event.defaultPrevented&&!document.querySelector('dialog[open]')){event.preventDefault();hide('close');}};
  document.addEventListener('keydown',key);
  return {
    show(facts,action=null){
      name.textContent=facts.name;where.textContent=facts.floor||'';where.hidden=!facts.floor;area.textContent=facts.area;size.textContent=facts.size;basis.textContent=facts.basis;
      card.setAttribute('aria-label','بطاقة '+facts.name);more.hidden=!action;more.textContent=action?.label||'';run=action?.run||null;
      shown=facts;card.hidden=false;return true;
    },
    hide:()=>hide('drop'),get shown(){return shown;},element:card,
    dispose(){document.removeEventListener('keydown',key);card.remove();},
  };
}
// The room of a storey at a tapped point: the plan rooms ({x,z,w,d,...}) holding the point,
// the smallest first (a room inside a hall); a tap on a wall looks just short of it, on the
// tapper's side, then just past it (an outside wall seen from the street: the room behind it).
// point, toward: the hit point and the way back to the eye ([x,z] unit vector).
export function roomAtTap(rooms,point,toward){
  const inside=(x,z)=>rooms.filter(r=>x>r.x-1e-6&&x<r.x+r.w+1e-6&&z>r.z-1e-6&&z<r.z+r.d+1e-6).sort((a,b)=>a.w*a.d-b.w*b.d)[0]||null;
  for(const step of [.05,-.4]){const room=inside(point.x+toward[0]*step,point.z+toward[1]*step);if(room)return room;}
  return null;
}
// Launch round 4 (L4-4): the designer's interior views stood where its cameras stand. On
// «إطلاق2-فيلا» a phone saw «الصالة» as one flat brown: on the phone's narrow lens a piece or a
// wall a step ahead was all the view. An interior view now stands in its room: inside the
// plan's rectangle at least VIEW_CLEAR from its walls and from what stands at eye height (a
// wardrobe, a shelf, a tall plant), with open room ahead (VIEW_OPEN, or half the diagonal of a
// small room). The designer's own camera is kept when it is all that, its height and heading
// too; else the spot nearest it that is, looking across the room to its farthest corner, 1.2 m
// up, as the approved model's «داخلي» and the album's living-room view look.
// room {x,z,w,d}; eye {x,y,z}; look {x,y,z}, a unit vector; pieces [{minX,minZ,maxX,maxZ}] that
// stand at eye height; ahead(x,z,dx,dz,far): the open distance along (dx,dz) at eye height;
// floor: the floor under the room. Returns {eye, look, moved}.
export const VIEW_CLEAR=.6,VIEW_OPEN=2;
// Final UI/UX audit FU-02: «الصالة» of «إطلاق2-فيلا» still showed a flat brown over half the desktop
// frame. The line of sight was open; a wall end beside the eye filled one side of the lens. A view
// is open across the lens too: SIDE_SPREAD (rad) either side of its heading, SIDE_OPEN deep.
export const SIDE_SPREAD=.45,SIDE_OPEN=1;
export function roomViewpoint(room,eye,look,{pieces=[],ahead=()=>Infinity,floor=0,height=WALK_EYE}={}){
  const inset=Math.max(.05,Math.min(VIEW_CLEAR,room.w/2-.05,room.d/2-.05));
  const x0=room.x+inset,x1=room.x+room.w-inset,z0=room.z+inset,z1=room.z+room.d-inset;
  const need=Math.min(VIEW_OPEN,Math.hypot(room.w,room.d)/2),apart=Math.min(VIEW_CLEAR,inset);
  const gap=(x,z)=>pieces.reduce((n,c)=>Math.min(n,Math.hypot(Math.max(c.minX-x,0,x-c.maxX),Math.max(c.minZ-z,0,z-c.maxZ))),Infinity);
  const inRoom=(x,z)=>x>=x0-1e-9&&x<=x1+1e-9&&z>=z0-1e-9&&z<=z1+1e-9;
  const side=Math.min(SIDE_OPEN,need);
  const open=(x,z,d)=>ahead(x,z,d.x,d.z,need)>=need-1e-9
    &&[SIDE_SPREAD,-SIDE_SPREAD].every(t=>{const c=Math.cos(t),n=Math.sin(t);return ahead(x,z,d.x*c-d.z*n,d.x*n+d.z*c,side)>=side-1e-9;});
  const flat=Math.hypot(look.x,look.z),heading=flat>.2?{x:look.x/flat,z:look.z/flat}:null;
  if(heading&&inRoom(eye.x,eye.z)&&gap(eye.x,eye.z)>=apart-1e-9&&open(eye.x,eye.z,heading))return {eye:{x:eye.x,y:eye.y,z:eye.z},look:{x:look.x,y:look.y,z:look.z},moved:false};
  const y=floor+height,clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
  // Across the room: to its farthest corner, 1.2 m above the floor.
  const across=(x,z)=>{
    const cx=x-room.x<room.x+room.w-x?room.x+room.w:room.x,cz=z-room.z<room.z+room.d-z?room.z+room.d:room.z;
    const dx=cx-x,dz=cz-z,dy=floor+1.2-y,len=Math.hypot(dx,dy,dz)||1,h=Math.hypot(dx,dz)||1;
    return {look:{x:dx/len,y:dy/len,z:dz/len},flat:{x:dx/h,z:dz/h}};
  };
  const mx=(x0+x1)/2,mz=(z0+z1)/2;
  const spots=[[clamp(eye.x,x0,x1),clamp(eye.z,z0,z1)],[x0,z0],[x1,z0],[x0,z1],[x1,z1],[mx,z0],[mx,z1],[x0,mz],[x1,mz],[mx,mz]]
    .map(([x,z])=>({x,z,away:Math.hypot(x-eye.x,z-eye.z),gap:gap(x,z)})).sort((a,b)=>a.away-b.away);
  let best=null;
  for(const spot of spots){
    // The designer's heading where it is open from there, else across the room.
    const view=heading&&open(spot.x,spot.z,heading)?{look:{x:look.x,y:look.y,z:look.z},flat:heading}:across(spot.x,spot.z);
    const free=spot.gap>=apart-1e-9,seen=open(spot.x,spot.z,view.flat);
    if(free&&seen)return {eye:{x:spot.x,y,z:spot.z},look:view.look,moved:true};
    const score=(free?2:0)+(seen?1:0)+Math.min(spot.gap,VIEW_CLEAR)/VIEW_CLEAR*.5;
    if(!best||score>best.score)best={score,eye:{x:spot.x,y,z:spot.z},look:view.look};
  }
  return {eye:best.eye,look:best.look,moved:true};
}

// ----------------------------------------------------------------- walking ----
// Walking at eye level, in both viewers. One thumb is enough on a phone: the round
// pad (bottom right, under the right thumb) walks forward and back when pushed up
// or down and turns smoothly when pushed left or right; a tap on the ground walks
// there; dragging the view looks around. On a computer: W/S or the up and down
// arrows walk, A/D step aside, the left and right arrows (or Q/E) turn, Shift walks
// faster. Motion eases in and out. The loop runs only while something moves; at
// rest the viewer draws its settled frame once (and may refine it): no idle loop.
export const WALK_EYE=1.6;
// One step against axis-aligned boxes (the approved walls and windows are boxes):
// the body is a square of half-width r in plan and each axis moves on its own, so
// a wall stops the step across it and the walker slides along it. A box the walker
// already stands in (a start inside a wall) does not hold it, and a corner is stepped
// round (stepAside). blocked(x,z): any other place the walker may not stand (water).
// The walk's advice goes this long after the first step, turn or look (owner QA 2026-12-01).
export const HINT_AFTER_FIRST_STEP_MS=4000;
export function walkStep(from,to,boxes,r=.28,blocked=null){
  const overlaps=(x,z,b)=>x+r>b.min.x&&x-r<b.max.x&&z+r>b.min.z&&z-r<b.max.z;
  const solid=boxes.filter(b=>!overlaps(from.x,from.z,b));
  const hit=(x,z)=>solid.some(b=>overlaps(x,z,b))||Boolean(blocked?.(x,z));
  let x=from.x,z=from.z,stopped=false;
  if(hit(to.x,z))stopped=true;else x=to.x;
  if(hit(x,to.z))stopped=true;else z=to.z;
  return stopped?stepAside(from,to,{x,z,blocked:true},hit):{x,z,blocked:false};
}
// The floor under a point: the highest top within a step (45 cm) above the feet;
// surfaces: [{box,water}]; none: the fallback (the ground around the plot).
export function groundUnder(x,z,feet,surfaces,fallback,step=.45){
  let best=null;
  for(const s of surfaces){const b=s.box;if(x<b.min.x||x>b.max.x||z<b.min.z||z>b.max.z||b.max.y>feet+step)continue;if(!best||b.max.y>best.y)best={y:b.max.y,water:Boolean(s.water)};}
  return best||{y:fallback,water:false};
}
// Stairs (owner 2026-12-02, «في التجول ما يطلع الدرج»): a walker goes up and down a
// stair riser by riser, as a person does. Its treads and landings are floors to stand
// on, never walls. A walker steps up at most STAIR_STEP at once (a riser is 15 to 19 cm),
// so the side of a flight stops it, as does a flight or landing overhead (below the
// head). It steps down at most MAX_DROP: the edge of a stairwell, a landing or a roof
// stops it as a railing would. A move is at most WALK_STEP_M, so no riser is skipped.
export const STAIR_STEP=.3,MAX_DROP=.9,STAIR_REACH=.1,WALK_HEAD=1.75,WALK_STEP_M=.1;
// Whether feet at height `feet` may stand at (x,z): `floor` is the floor there (null:
// unknown), `stairs` the stair parts' boxes.
export function stairClear(x,z,feet,stairs,floor=null){
  if(floor!==null&&floor<feet-MAX_DROP)return false;
  for(const b of stairs)if(x+STAIR_REACH>b.min.x&&x-STAIR_REACH<b.max.x&&z+STAIR_REACH>b.min.z&&z-STAIR_REACH<b.max.z&&b.max.y>feet+STAIR_STEP&&b.min.y<feet+WALK_HEAD)return false;
  return true;
}
// The floor a foot finds at (x,z): `at(x,z,feet)` there (a number, or null for none);
// over a gap narrower than a stride (the drawn opening runs 29 cm past a flight's top
// riser), the floor within FOOT of the point.
export const FOOT=.15;
export function footing(at,x,z,feet){
  const here=at(x,z,feet);if(here!==null&&here>=feet-MAX_DROP)return here;
  let best=here;
  for(const [dx,dz] of [[FOOT,0],[-FOOT,0],[0,FOOT],[0,-FOOT]]){const y=at(x+dx,z+dz,feet);if(y!==null&&(best===null||y>best))best=y;}
  return best;
}
// Where a walk starts (shared by the approved model's walk and the designer's: launch
// round 3, L3-2, the designer's walk began in the majlis while the approved one began
// at the door). The entrance room: «المدخل», «بهو المدخل», «المدخل والاستقبال» or a
// lobby (not a service or emergency way in), by its id or its name.
export function entranceRoom(id,title){
  return /(?:^|_)(?:entrance|foyer|lobby)(?:_|$)/i.test(id||'')||/^(?:بهو\s+)?(?:ال)?مدخل(?!\s*(?:ال)?(?:خدمة|طوارئ))/.test(title||'');
}
// The way in, of the entrance storey's doors [{c,alongX,room,title}] (c its middle in
// plan, alongX: set in a wall along x): a door with a room on one side only (an outside
// door; inRoom(x,z) says whether a point is in a room of that storey), given n, the way
// out. On the street side first (W-2): the entrance room's door facing the street
// (front), else any entrance door, else any door facing the street, else any door; of
// those the one most to the front. A door set back behind a wing is still the way in. null: none.
export function wayIn(doors,inRoom,front){
  const out=[];
  for(const door of doors){
    const c=door.c,n=new THREE.Vector3(door.alongX?0:1,0,door.alongX?1:0),ahead=inRoom(c.x+n.x*.6,c.z+n.z*.6),behind=inRoom(c.x-n.x*.6,c.z-n.z*.6);
    if(ahead===behind)continue;if(ahead)n.negate();   // n: out of the building
    out.push({...door,n});
  }
  const facing=door=>Boolean(front)&&door.n.dot(front)>.5,entrance=door=>entranceRoom(door.room,door.title);
  const pool=[out.filter(door=>facing(door)&&entrance(door)),out.filter(entrance),out.filter(facing),out].find(list=>list.length)||[];
  return pool.sort((a,b)=>front?b.c.dot(front)-a.c.dot(front):0)[0]||null;
}
// In front of that door, however far it is set back, facing it: at 2.5 m (else nearer
// or farther), on open ground (open(spot)) from which the way through the door is clear
// (step(from,to) for each 0.2 m to 0.6 m inside), so W walks in; else the first spot
// merely clear (clear(spot)). Spots are at height y. {start,yaw,way} (way: the way in was
// found clear), or null.
export function standBefore(door,y,{clear,open=clear,step}){
  const inside=door.c.clone().addScaledVector(door.n,-.6).setY(y);
  const way=spot=>{const steps=Math.ceil(spot.distanceTo(inside)/.2);let at=spot;
    for(let k=1;k<=steps;k++){const next=new THREE.Vector3().lerpVectors(spot,inside,k/steps);if(!step(at,next))return false;at=next;}return true;};
  const spots=[2.5,2,3,1.6,3.5,4,1.2,5,6].map(distance=>door.c.clone().addScaledVector(door.n,distance).setY(y));
  const yaw=Math.atan2(door.n.x,door.n.z),walked=spots.find(spot=>open(spot)&&way(spot));
  if(walked)return {start:walked,yaw,way:true};
  const near=spots.find(spot=>clear(spot));
  return near?{start:near,yaw,way:false}:null;
}
// Plan rectangles [x0,z0,x1,z1] less the holes, as rectangles (a ceiling open over a stair).
export function rectsMinus(rects,holes){
  let out=rects.filter(r=>r[2]-r[0]>1e-6&&r[3]-r[1]>1e-6);
  for(const [hx0,hz0,hx1,hz1] of holes){
    const next=[];
    for(const r of out){
      const [x0,z0,x1,z1]=r;
      if(hx1<=x0||hx0>=x1||hz1<=z0||hz0>=z1){next.push(r);continue;}
      const ix0=Math.max(x0,hx0),ix1=Math.min(x1,hx1);
      for(const piece of [[x0,z0,ix0,z1],[ix1,z0,x1,z1],[ix0,z0,ix1,Math.max(z0,hz0)],[ix0,Math.min(z1,hz1),ix1,z1]])
        if(piece[2]-piece[0]>1e-6&&piece[3]-piece[1]>1e-6)next.push(piece);
    }
    out=next;
  }
  return out;
}
// A part standing at an angle in plan (a bay's facet or a chord of its arc, a chamfer, a
// chamfer's solid corner: room shapes, stage 3) is far smaller than its box in plan (a
// diagonal wall's box is a square), which would stop a walker well inside the room. The
// cells [x0,z0,x1,z1] of a `cell` grid over the box that reach the hull of its plan
// points stand for it instead; null when the box is the part (every wall square to the plan).
export function standingCells(points,[minX,minZ,maxX,maxZ],cell=.1){
  const cross=(o,a,b)=>(a[0]-o[0])*(b[1]-o[1])-(a[1]-o[1])*(b[0]-o[0]),sorted=[...points].sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
  const half=list=>{const out=[];for(const p of list){while(out.length>=2&&cross(out[out.length-2],out[out.length-1],p)<=1e-12)out.pop();out.push(p);}return out.slice(0,-1);};
  const hull=half(sorted).concat(half(sorted.reverse())),box=(maxX-minX)*(maxZ-minZ);
  let area=0;hull.forEach((a,i)=>{const b=hull[(i+1)%hull.length];area+=a[0]*b[1]-b[0]*a[1];});
  if(hull.length<3||!(box>0)||area/2>=box*.9)return null;
  // 0 inside the hull (counterclockwise in x, z), else the distance to it.
  const gap=(x,z)=>{let near=Infinity,inside=true;
    hull.forEach(([ax,az],i)=>{const [bx,bz]=hull[(i+1)%hull.length],dx=bx-ax,dz=bz-az,t=Math.max(0,Math.min(1,((x-ax)*dx+(z-az)*dz)/(dx*dx+dz*dz||1)));
      if(dx*(z-az)-dz*(x-ax)<0)inside=false;near=Math.min(near,Math.hypot(x-ax-t*dx,z-az-t*dz));});
    return inside?0:near;};
  const out=[];
  for(let x=minX;x<maxX-1e-9;x+=cell)for(let z=minZ;z<maxZ-1e-9;z+=cell){
    const x1=Math.min(x+cell,maxX),z1=Math.min(z+cell,maxZ);
    if(gap((x+x1)/2,(z+z1)/2)<=cell*Math.SQRT1_2)out.push([x,z,x1,z1]);
  }
  return out;
}
// A small part's points in plan [x, z], in the world; none for a part of many points.
function planPoints(mesh,limit=64){
  const attr=mesh.geometry?.attributes?.position,v=new THREE.Vector3(),out=[];
  if(!attr||attr.count>limit)return out;
  for(let i=0;i<attr.count;i++){v.fromBufferAttribute(attr,i).applyMatrix4(mesh.matrixWorld);out.push([v.x,v.z]);}
  return out;
}
// A tap on the floor walks there; a tap by a wall stops about this far short of it
// (one stops before a wall, not with the nose on it). Open floor is reached.
export const WALL_GAP=1.2;
// How far along the unit direction (dx,dz) from (x,z) the first box begins in plan;
// `far` when none is nearer. A box the point stands in does not count.
export function boxAhead(x,z,dx,dz,boxes,far=Infinity){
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
// The walk target for a tapped point `to` from `from`, given the distance to the first
// wall in that direction: stopped `gap` short of a wall just beyond the point; the
// point itself when the way past it is open (or already blocked before it).
// Launch test round 3 (L3-9): a walker that walked into a wall stood 28 cm from it, and the
// wall filled the view in one colour. The eye stays WALK_SIGHT back from what rises above it
// straight ahead (a wall, a window, a wardrobe): a step brings it no nearer than that (or than
// it already is), and it slides along what it may. Only the line of sight is held back, not
// the body: a doorway is still looked and walked through, a counter below the eye walked up to.
// ahead(feet,dx,dz,far): the distance to the first thing above the eye along (dx,dz).
// Twin of guestKeepSight in render/guest-presentation.mjs.
export const WALK_SIGHT=.6;
export function keepSight(from,to,yaw,ahead,gap=WALK_SIGHT){
  const dx=-Math.sin(yaw),dz=-Math.cos(yaw),at=(x,z)=>ahead({x,y:from.y,z},dx,dz,gap);
  const limit=Math.min(gap,at(from.x,from.z)),clear=(x,z)=>at(x,z)>=limit-1e-9;
  if(clear(to.x,to.z))return {x:to.x,z:to.z,blocked:false};
  if(clear(to.x,from.z))return {x:to.x,z:from.z,blocked:true};
  if(clear(from.x,to.z))return {x:from.x,z:to.z,blocked:true};
  return {x:from.x,z:from.z,blocked:true};
}
export function stopShort(from,to,wall,gap=WALL_GAP){
  const dx=to.x-from.x,dz=to.z-from.z,dist=Math.hypot(dx,dz);
  if(!(dist>1e-6)||!(wall>=dist-.3&&wall<dist+gap))return {x:to.x,z:to.z};
  const keep=Math.max(0,Math.min(dist,wall-gap));
  return {x:from.x+dx/dist*keep,z:from.z+dz/dist*keep};
}
// Whether the device is touch first (a phone or tablet): its walk advice is the pad
// and a tap; a computer's is the keys. Live QA 2026-12-02: a phone showed the keys'
// advice (WASD) when its primary pointer read «fine»; any coarse pointer without
// hover, or touch points with no fine pointer at all, is a touch device too.
export function touchFirst(env=globalThis){
  const media=query=>env.matchMedia?.(query)?.matches===true;
  if(media('(pointer: coarse)'))return true;
  if(media('(any-pointer: coarse)')&&!media('(hover: hover)'))return true;
  return Number(env.navigator?.maxTouchPoints)>0&&!media('(any-pointer: fine)');
}
// The walk's advice, short, in phrases that wrap whole (a key name never on a line alone).
export function walkAdvice(touch){
  return touch?['الدائرة: أعلى للمشي، يمين ويسار للالتفات','المس الأرض لتمشي إليها','اسحب للنظر حولك']
    :['الأسهم أو WASD للمشي والالتفات','Shift أسرع','انقر الأرض لتمشي إليها','اسحب للنظر حولك'];
}
// ground(x,z,feet): the floor under a point for feet at that height (a stair's tread
// too); collide(feet,to) and ahead(feet,...) get the feet on that floor. The eye rises
// and falls to it smoothly, as one's head does on a stair, and rests 1.6 m above it.
// sight(feet,dx,dz,far): what rises above the eye ahead (keepSight); exit(): Esc ends the walk.
function createWalker({camera,stage,canvas,start,yaw:startYaw=0,eye=WALK_EYE,speed=WALK_SPEED,collide=null,ground=null,pick=null,ahead=null,sight=null,exit=null,onFrame,onRest}){
  const feet=start.clone(),keys=new Set(),stick={x:0,y:0,on:false},presses=new Map();
  let yaw=startYaw,pitch=0,vx=0,vz=0,turn=0,frame=0,last=0,drag=null,target=null,stuck=0,steps=0,frames=0,longest=0;
  // face: the heading a tap-walk ends on, turned to smoothly (endTapWalk); ended: how the last one ended.
  let face=null,ended=null;
  // support: the floor the feet stand on (found at every move); feet.y eases to it.
  let support=ground?ground(feet.x,feet.z,feet.y+.05):feet.y;feet.y=support;
  const standing=()=>({x:feet.x,y:support,z:feet.z});
  // Launch round 5: the walk begins able to walk ahead (ui/walk-rules.mjs walkHeading): facing a
  // wall or a wardrobe nearer than the eye's WALK_SIGHT, it turns the least it must to where its
  // strides go on, each stride met as step() meets it (keepSight, collide, the floors).
  const stride=(at,to,heading)=>{
    const aim=sight?keepSight(at,to,heading,sight):{x:to.x,z:to.z,blocked:false};if(aim.blocked)return null;
    const next=collide?collide(at,{x:aim.x,z:aim.z}):{x:aim.x,z:aim.z,blocked:false};if(next.blocked)return null;
    return {x:next.x,z:next.z,y:ground?ground(next.x,next.z,at.y):at.y};
  };
  yaw=walkHeading(standing(),startYaw,stride);const turned=Math.atan2(Math.sin(yaw-startYaw),Math.cos(yaw-startYaw));
  const clamp=THREE.MathUtils.clamp;
  const pad=element('div',null,stage,'cw-walk-pad');pad.setAttribute('aria-hidden','true');
  pad.style.cssText='position:absolute;right:16px;bottom:16px;z-index:3;width:116px;height:116px;border-radius:50%;background:rgba(8,16,28,.38);border:2px solid rgba(255,255,255,.6);touch-action:none;user-select:none;-webkit-user-select:none';
  const knob=element('div',null,pad);knob.style.cssText='position:absolute;left:36px;top:36px;width:40px;height:40px;border-radius:50%;background:rgba(255,255,255,.88);pointer-events:none';
  for(const [x,y,mark] of [[50,6,'▲'],[50,92,'▼'],[8,50,'↶'],[92,50,'↷']]){const tip=element('span',mark,pad);tip.style.cssText=`position:absolute;left:${x}%;top:${y}%;transform:translate(-50%,-50%);color:rgba(255,255,255,.85);font-size:13px;line-height:1;pointer-events:none`;}
  // The advice for this device, over the view beside the pad: it stays until the person
  // first walks, turns or looks around, then goes by itself a few seconds later, or with ✕
  // at any time. A slow device, a slow first frame or a long read never hides it unread.
  const touch=touchFirst(),hint=element('div',null,stage,'cw-walk-hint');hint.setAttribute('role','note');hint.dataset.device=touch?'touch':'keys';
  hint.style.cssText='position:absolute;left:12px;bottom:16px;z-index:3;max-width:min(420px,calc(100% - 160px));display:flex;align-items:flex-start;gap:6px;padding:6px 6px 6px 10px;border-radius:9px;background:rgba(8,16,28,.66);color:#fff;font-size:12px;line-height:1.55;pointer-events:none';
  const advice=element('span',null,hint);advice.style.cssText='flex:1;min-width:0';
  // A phone: a phrase a line; a computer: one line of phrases, each kept whole.
  walkAdvice(touch).forEach((text,index)=>{if(index&&!touch)advice.append(' · ');element('span',text,advice).style.display=touch?'block':'inline-block';});
  const dismiss=element('button','✕',hint);dismiss.type='button';dismiss.setAttribute('aria-label','إخفاء إرشاد التجوّل');
  dismiss.style.cssText='flex:none;min-width:32px;min-height:32px;padding:0;border:0;border-radius:7px;background:rgba(255,255,255,.16);color:#fff;font-size:13px;line-height:1;pointer-events:auto;cursor:pointer';
  let hintTimer=0;const hideHint=()=>{hint.hidden=true;clearTimeout(hintTimer);};dismiss.addEventListener('click',hideHint);
  const armHint=()=>{if(!hintTimer&&!hint.hidden&&hint.isConnected)hintTimer=setTimeout(hideHint,HINT_AFTER_FIRST_STEP_MS);};
  const stickAt=event=>{
    const box=pad.getBoundingClientRect(),dx=(event.clientX-box.left-box.width/2)/48,dy=(event.clientY-box.top-box.height/2)/48,len=Math.hypot(dx,dy)||1,k=Math.min(1,len)/len;
    stick.x=dx*k;stick.y=dy*k;knob.style.left=(36+stick.x*36)+'px';knob.style.top=(36+stick.y*36)+'px';wake();
  };
  const stickEnd=event=>{catchUp(event,'pad');stick.x=stick.y=0;stick.on=false;knob.style.left=knob.style.top='36px';wake();};
  const padDown=event=>{event.preventDefault();event.stopPropagation();pad.setPointerCapture?.(event.pointerId);press('pad',event);stick.on=true;target=null;face=null;stickAt(event);armHint();};
  const padMove=event=>{if(stick.on)stickAt(event);};
  pad.addEventListener('pointerdown',padDown);pad.addEventListener('pointermove',padMove);pad.addEventListener('pointerup',stickEnd);pad.addEventListener('pointercancel',stickEnd);
  const down=event=>{if(event.target!==canvas)return;drag={x:event.clientX,y:event.clientY,x0:event.clientX,y0:event.clientY,t:performance.now(),id:event.pointerId};canvas.setPointerCapture?.(event.pointerId);};
  const move=event=>{
    if(!drag||event.pointerId!==drag.id)return;
    yaw-=(event.clientX-drag.x)*.0055;pitch=clamp(pitch-(event.clientY-drag.y)*.0045,-1.2,1.2);drag.x=event.clientX;drag.y=event.clientY;
    if(Math.hypot(drag.x-drag.x0,drag.y-drag.y0)>6){target=null;face=null;armHint();}wake();
  };
  const up=event=>{
    if(!drag||event.pointerId!==drag.id)return;
    const tap=Math.hypot(event.clientX-drag.x0,event.clientY-drag.y0)<7&&performance.now()-drag.t<450;drag=null;
    if(tap&&pick){const point=pick(event.clientX,event.clientY);if(point){target=aim(point);face=null;armHint();}}
    wake();
  };
  const field=event=>event.target?.closest?.('input,select,textarea');
  const keyDown=event=>{
    // Esc ends the walk, as «إنهاء التجول» does (launch test round 3, L3-20), by the rule all
    // three walks share (ui/walk-rules.mjs; round 4, L4-5): a room's card open over the walk
    // takes Esc first.
    if(exit&&walkEscape(event)){event.preventDefault();exit();return;}
    if(field(event)||!/^(Arrow(Up|Down|Left|Right)|Key[WASDQE]|Shift(Left|Right))$/.test(event.code))return;
    if(!/^Shift/.test(event.code))event.preventDefault();if(!keys.has(event.code))press(event.code,event);keys.add(event.code);target=null;face=null;armHint();wake();
  };
  const keyUp=event=>{if(keys.has(event.code))catchUp(event,event.code);keys.delete(event.code);wake();};
  const blur=()=>{keys.clear();stickEnd();};
  canvas.addEventListener('pointerdown',down);canvas.addEventListener('pointermove',move);canvas.addEventListener('pointerup',up);canvas.addEventListener('pointercancel',up);
  window.addEventListener('keydown',keyDown);window.addEventListener('keyup',keyUp);window.addEventListener('blur',blur);
  // Where a tap leads: the point, or WALL_GAP short of a wall just beyond it.
  function aim(point){
    const dx=point.x-feet.x,dz=point.z-feet.z,dist=Math.hypot(dx,dz);
    return ahead&&dist>1e-6?stopShort(feet,point,ahead(standing(),dx/dist,dz/dist,dist+WALL_GAP)):{x:point.x,z:point.z};
  }
  function place(){camera.position.set(feet.x,feet.y+eye,feet.z);camera.rotation.set(pitch,yaw,0,'YXZ');camera.updateMatrixWorld();}
  // Audit FM-20 / FV-8: a tap-walk ends (at its point, or held up on the way) able to see. With
  // less than WALK_END_CLEAR open straight ahead of the eye (a wall, glazing, a wardrobe: what
  // `sight` sees, else `ahead`), it turns to the most open way (ui/walk-rules.mjs walkEndHeading),
  // smoothly, at the pace a tap-walk turns (at once where the device asks for reduced motion).
  function endTapWalk(){
    target=null;stuck=0;
    const look=sight||ahead;if(!look)return;
    const at=standing(),open=heading=>look(at,-Math.sin(heading),-Math.cos(heading),WALK_END_VIEW);
    const to=walkEndHeading(yaw,open),turned=Math.atan2(Math.sin(to-yaw),Math.cos(to-yaw));
    ended={ahead:Math.round(Math.min(WALK_END_VIEW,open(yaw))*1000)/1000,from:yaw,to,turned};
    if(to===yaw)return;
    if(globalThis.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches){yaw=to;turn=0;return;}
    face=to;
  }
  // A release is walked to its own time: a slow frame holds the page a second or more and
  // the event waits behind it. A press starts the walk when the page sees it (task #86): one
  // that went down while the page was busy started at its own time, and the first frame also
  // walked the time the page could show nothing (a 0.7 s press lurched 2.37 m in the visitor
  // walk on CI). A press the page sees only after it was let go walks the time it was held.
  // A release that comes after a frame walked past it takes the walker back there (walkTrail).
  const past=walkTrail(()=>[feet.toArray(),support,vx,vz,turn,yaw],([at,floor,x,z,spin,look],id)=>{
    feet.fromArray(at);support=floor;vx=x;vz=z;turn=spin;if(/^(pad|Arrow[LR]|Key[QE])/.test(id))yaw=look;});
  function wake(at=performance.now()){if(!frame){last=at;frame=requestAnimationFrame(tick);}}
  function press(id,event){const seen=performance.now();presses.set(id,{at:eventTime(event),seen});if(frame)advance(seen);wake(seen);}
  // Walking covers the time that passed, not the frames drawn: a slow phone or a
  // software renderer walks as far in a second as a fast one, in steps of at most
  // 1/30 s so walls still stop the walker. A key or the pad let go between frames
  // first walks the time it was held.
  // A move is at most WALK_STEP_M long, so a walker meets every riser of a stair.
  function advance(now){
    let at=last;const raw=Math.max(.001,(now-last)/1000),elapsed=Math.min(2,raw);last=Math.max(last,now);longest=Math.max(longest,raw);
    let total=elapsed;const longestStep=Math.min(1/30,WALK_STEP_M/(speed*2.2));
    while(total>1e-6){const dt=Math.min(total,longestStep);total-=dt;past.mark(at);step(dt);at=last-total*1000;}
    return feet.y!==support;
  }
  function catchUp(event,id){
    const held=presses.get(id),at=eventTime(event);presses.delete(id);
    if(!frame||!(keys.size||stick.on))return;
    if(!presses.size)last=past.back(Math.max(at,held?.seen??0),last,id);
    // Let go before the page saw it go down, nothing walked since: the time it was held, now.
    if(held&&last===held.seen&&at<held.seen){const now=performance.now();last=now-Math.max(0,at-held.at);advance(now);return;}
    advance(at);
  }
  function tick(now){
    frame=0;frames++;const settling=advance(now);
    place();onFrame();
    if(keys.size||stick.on||drag||target||face!==null||vx||vz||turn||settling)frame=requestAnimationFrame(tick);
    else onRest();
  }
  function step(dt){
    const has=code=>keys.has(code);
    let forward=-stick.y,side=0,spin=-stick.x;
    if(has('KeyW')||has('ArrowUp'))forward+=1;if(has('KeyS')||has('ArrowDown'))forward-=1;
    if(has('KeyD'))side+=1;if(has('KeyA'))side-=1;
    if(has('ArrowLeft')||has('KeyQ'))spin+=1;if(has('ArrowRight')||has('KeyE'))spin-=1;
    if(target){
      const dx=target.x-feet.x,dz=target.z-feet.z,dist=Math.hypot(dx,dz);
      if(dist<.3)endTapWalk();
      else{const delta=((Math.atan2(-dx,-dz)-yaw+Math.PI)%(2*Math.PI)+2*Math.PI)%(2*Math.PI)-Math.PI;spin=delta*2.4;forward=Math.min(1,dist/1.2)*Math.max(0,Math.cos(delta));}
    }
    if(!target&&face!==null){
      const delta=Math.atan2(Math.sin(face-yaw),Math.cos(face-yaw));
      if(Math.abs(delta)<.01){yaw=face;face=null;turn=0;spin=0;}else spin=delta*2.4;
    }
    forward=clamp(forward,-1,1);side=clamp(side,-1,1);spin=clamp(spin,-1,1);
    const run=has('ShiftLeft')||has('ShiftRight')?2.2:1,sin=Math.sin(yaw),cos=Math.cos(yaw);
    const wantX=(-sin*forward+cos*side)*speed*run,wantZ=(-cos*forward-sin*side)*speed*run,ease=1-Math.exp(-dt*9);
    vx+=(wantX-vx)*ease;vz+=(wantZ-vz)*ease;turn+=(spin*1.6-turn)*(1-Math.exp(-dt*10));
    if(!wantX&&Math.abs(vx)<.01)vx=0;if(!wantZ&&Math.abs(vz)<.01)vz=0;if(!spin&&Math.abs(turn)<.005)turn=0;
    yaw+=turn*dt;
    if(vx||vz){
      const free={x:feet.x+vx*dt,z:feet.z+vz*dt},aim=sight?keepSight(standing(),free,yaw,sight):free;
      const next=collide?collide(standing(),aim):{x:aim.x,z:aim.z,blocked:false};
      if(aim.blocked)next.blocked=true;
      if(target&&next.blocked&&Math.hypot(next.x-feet.x,next.z-feet.z)<speed*dt*.25){if(++stuck>10)endTapWalk();}else stuck=0;
      if(next.x!==feet.x||next.z!==feet.z){steps++;feet.x=next.x;feet.z=next.z;if(ground)support=ground(feet.x,feet.z,support);}
    }
    // The eye follows the floor smoothly (a riser is not a jolt) and rests 1.6 m above it.
    if(feet.y!==support){const gap=support-feet.y;feet.y=Math.abs(gap)<.002?support:feet.y+gap*(1-Math.exp(-dt*16));}
    // Walking levels the gaze slowly; looking around keeps it where it is put.
    if(!drag&&(vx||vz)&&pitch)pitch=Math.abs(pitch)<.002?0:pitch*Math.exp(-dt*1.2);
  }
  place();
  return {
    get moving(){return Boolean(frame);},wake,
    inspect:()=>({feet:feet.toArray(),floor:support,eye,yaw,pitch,speed,turned,moving:Boolean(frame),target:target?[target.x,target.z]:null,face,ended:ended?{...ended}:null,steps,frames,longestFrameS:Math.round(longest*1000)/1000,
      hint:{shown:!hint.hidden,device:hint.dataset.device,text:walkAdvice(touch).join(' · ')}}),
    stop(){
      if(frame)cancelAnimationFrame(frame);frame=0;
      canvas.removeEventListener('pointerdown',down);canvas.removeEventListener('pointermove',move);canvas.removeEventListener('pointerup',up);canvas.removeEventListener('pointercancel',up);
      window.removeEventListener('keydown',keyDown);window.removeEventListener('keyup',keyUp);window.removeEventListener('blur',blur);pad.remove();clearTimeout(hintTimer);hint.remove();
    },
  };
}
// Holds the live view's idle refinement back while anything in the viewer is
// touched or typed into (the capture phase runs before the viewer's own handlers),
// and lets it go on when the input ends.
function refineAround(shell,refiner){
  const pause=()=>refiner.pause(),resume=()=>refiner.schedule(),options={capture:true,passive:true};
  for(const type of ['pointerdown','keydown','wheel','touchstart'])shell.addEventListener(type,pause,options);
  for(const type of ['pointerup','pointercancel','keyup'])shell.addEventListener(type,resume,options);
  return ()=>{for(const type of ['pointerdown','keydown','wheel','touchstart'])shell.removeEventListener(type,pause,options);for(const type of ['pointerup','pointercancel','keyup'])shell.removeEventListener(type,resume,options);};
}

export async function showApprovedGLTF(container, bytes, revisionId, options={}) {
  const current=options.isCurrent||(()=>true);
  const original=JSON.parse(new TextDecoder().decode(bytes));
  const buffer=glbFromDocument(original,revisionId,options.receipt);
  const marker=original.extras.acs_plan_baseline;
  const objectSources=await approvedObjectSources(bytes,marker,options.receipt,revisionId);
  if(!current())return()=>{};
  // A file the pinned loader cannot read is told apart from every other failure (no
  // WebGL, a lost context): the page then asks once for the same approved version in
  // the legacy file layout (acs_compiler GLTF_LAYOUTS). Nothing is generated again.
  // The loader is the same on every device, so the message names the file, not the device.
  let gltf;
  try{gltf=await glbReader().parseAsync(buffer,'');}
  catch(cause){throw Object.assign(new Error('تعذّرت قراءة ملف المجسّم لهذه النسخة.'),{code:'MODEL_UNREADABLE',cause});}
  if(!current()){releaseObject(gltf.scene);return()=>{};}
  const scene=new THREE.Scene();scene.background=new THREE.Color('#dce5e9');scene.add(gltf.scene);
  const bounds=new THREE.Box3().setFromObject(gltf.scene);
  if(bounds.isEmpty()){releaseObject(gltf.scene);throw new Error('لم يتضمن الملف عناصر قابلة للعرض.');}
  const center=bounds.getCenter(new THREE.Vector3()),size=bounds.getSize(new THREE.Vector3()),extent=Math.max(size.x,size.y,size.z,1);
  // What the sun's shadow covers: the model, and the planting once it is placed.
  const lightBounds=bounds.clone();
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
    const identity=nodeIdentity(name),box=new THREE.Box3().setFromObject(object);object.userData.acsBox=box;
    object.userData.acsViewerIdentity=identity;
    object.userData.acsStair=approvedStairPart(name,original.nodes?.[association?.nodes]?.extras);
    object.userData.acsStairOwn=stairPart(name,original.nodes?.[association?.nodes]?.extras);
    object.userData.acsDoor=original.nodes?.[association?.nodes]?.extras?.acs_door;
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
  // The stairs: their treads and landings are floors to a walker (rails are thin), and
  // each stair's opening is the plan box of its treads and landings, on the storey it
  // rises from: [x0,z0,x1,z1,top] per storey.
  const stairParts=meshes.filter(mesh=>mesh.userData.acsStair);
  const stairFloors=stairParts.filter(mesh=>{const b=mesh.userData.acsBox;return Math.min(b.max.x-b.min.x,b.max.z-b.min.z)>=.15;});
  const stairVoids=new Map();
  {
    const byRoom=new Map();
    for(const mesh of stairFloors){const {level,room}=mesh.userData.acsViewerIdentity,key=level+'|'+room;if(level===null)continue;if(!byRoom.has(key))byRoom.set(key,{level,box:new THREE.Box3()});byRoom.get(key).box.union(mesh.userData.acsBox);}
    for(const {level,box} of byRoom.values()){if(!stairVoids.has(level))stairVoids.set(level,[]);stairVoids.get(level).push([box.min.x,box.min.z,box.max.x,box.max.z,box.max.y]);}
  }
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
  const facadeKey=Object.entries(facade).sort((a,b)=>b[1]-a[1])[0];
  // The street the design states (site.streets, else its street assumption) is the front;
  // on a corner plot the street side with the most door area. Else the doors decide.
  const streetSite=(options.projections||[]).find(p=>p?.revision_id===revisionId&&p?.model_hash===marker.model_hash)?.site||null;
  const streetKeys=streetSides(streetSite,options.assumptions,options.streets).map(s=>STREET_FRONT[s]).sort((a,b)=>facade[b]-facade[a]);
  const frontKey=streetKeys[0]||(facadeKey[1]>0?facadeKey[0]:'pz');
  const front=new THREE.Vector3(frontKey==='px'?1:frontKey==='nx'?-1:0,0,frontKey==='pz'?1:frontKey==='nz'?-1:0),side=new THREE.Vector3(front.z,0,-front.x),up=new THREE.Vector3(0,1,0);
  // Edge articulation derived from the exact approved meshes (one draw per level).
  const edgeLines=new Map();let edgeSegments=0;
  if(triangles<=400000){
    const buckets=new Map(),point=new THREE.Vector3();
    for(const mesh of meshes){
      const identity=mesh.userData.acsViewerIdentity;if(identity.kind==='SITE'||identity.kind==='LIGHT')continue;
      const edges=new THREE.EdgesGeometry(mesh.geometry,30),positions=edges.attributes.position,key=(identity.level===null?'all':String(identity.level))+(identity.kind==='DOOR'?'|leaf':'');
      if(!buckets.has(key))buckets.set(key,[]);const values=buckets.get(key);
      for(let index=0;index<positions.count;index++){point.fromBufferAttribute(positions,index).applyMatrix4(mesh.matrixWorld);values.push(point.x,point.y,point.z);}
      edgeSegments+=positions.count/2;edges.dispose();
    }
    // A line set per storey; a door leaf's outline apart, so it can go while the leaf stands open.
    for(const [key,values]of buckets){const line=lineSet(values,0x1f2d36,.34);line.material.clippingPlanes=clipPlanes;line.renderOrder=2;[line.userData.level]=key.split('|');line.userData.leaf=key.endsWith('|leaf');scene.add(line);edgeLines.set(key,line);}
  }
  // Architectural dressing of elements that EXIST in the approved artifact: frames,
  // mullions and sills around approved windows, frames/handles/ribs on approved
  // doors. Plus two clearly labelled assumptions: a flat roof over the top floor
  // plate and two human scale figures at the entrance. None of it is selectable,
  // counted, exported or added to the approved mesh list.
  // Only the compiler's explicit canonical level kind identifies a roof. Names
  // such as roof_bedroom remain ordinary occupied spaces when no kind is declared.
  const levelRows=[original.scenes?.[original.scene??0]?.extras?.acs_levels].filter(Array.isArray).flat();
  const roofLevels=new Set(levelRows.filter(row=>Number.isSafeInteger(row?.index)&&row.kind==='roof'&&levels.has(row.index)).map(row=>row.index));
  const isRoofRow=row=>roofLevels.has(row.identity.level);
  // A stair's last steps are shown with the storey they come up to as well (core/stair-parts.mjs).
  const ownStairs=stairParts.filter(mesh=>mesh.userData.acsStairOwn&&mesh.userData.acsViewerIdentity.level!==null).map(mesh=>({item:mesh,level:mesh.userData.acsViewerIdentity.level,room:mesh.userData.acsViewerIdentity.room,box:mesh.userData.acsBox,top:mesh.userData.acsBox.max.y}));
  const storeyFloors=[...levels.keys()].map(index=>{const at=levelRows.find(row=>row?.index===index)?.elevation_m;
    return [index,Number.isFinite(at)?at:Math.max(...meshes.filter(mesh=>mesh.userData.acsViewerIdentity.kind==='FLOOR'&&mesh.userData.acsViewerIdentity.level===index).map(mesh=>mesh.userData.acsBox.max.y))];});
  const arriving=arrivingParts(ownStairs,storeyFloors);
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
    const at=(u,y,su,sy,sd,material,group='detail')=>put(group,identity.level,material,alongX?c.x+u:c.x,y,alongX?c.z:c.z+u,alongX?su:sd,sy,alongX?sd:su);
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
      // The ribs, handle and rail are on the leaf itself ('leaf': they go while it stands open).
      if(large){const ribs=Math.max(2,Math.floor(d.y/.55));for(let index=1;index<ribs;index++)at(0,box.min.y+d.y*index/ribs,width-jamb,.03,thin+.05,'frame','leaf');}
      else{at(width/2-.15,box.min.y+Math.min(1.02,d.y*.48),.16,.035,thin+.11,'metal','leaf');at(0,box.min.y+d.y*.5,width-.34,.028,thin+.02,'timber','leaf');}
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
    // Over a stair that arrives at the top floor the roof is closed (its plate is open there).
    const floorTop=levels.get(roofLevel).min.y;
    if(roofPieces)for(const [x0,z0,x1,z1,rise] of stairVoids.get(roofLevel-1)||[])if(rise>floorTop-.6){put('roof',roofLevel,'roof',(x0+x1)/2,top+.11,(z0+z1)/2,x1-x0+.5,.22,z1-z0+.5);roofPieces++;}
  }
  const unitBox=new THREE.BoxGeometry(1,1,1);
  for(const [key,matrices]of detailBoxes){
    const [group,level,material]=key.split('|'),instances=new THREE.InstancedMesh(unitBox,detailMaterials[material],matrices.length);
    matrices.forEach((matrix,index)=>instances.setMatrixAt(index,matrix));instances.instanceMatrix.needsUpdate=true;
    instances.castShadow=true;instances.receiveShadow=true;instances.frustumCulled=false;instances.userData.presentationOnly=true;scene.add(instances);
    detailObjects.push({object:instances,group,level:level==='all'?null:Number(level)});if(group==='detail'||group==='leaf')detailInstances+=matrices.length;
  }
  // Inside (the interior view, a walk, the album's living room) every room has a
  // ceiling, whatever the file holds above it (an upper floor hidden by the floor
  // choice, a roof switched off, no roof at all): a plain plate under each storey's
  // wall tops (or at its clear height), over its floor slabs, never over a courtyard. Presentation only, per
  // storey, not the roof: «السقف» is still reported as the file has it.
  const ceilingLayers=[];
  {
    const material=ceilingMaterial();material.clippingPlanes=clipPlanes;material.clipShadows=true;
    if(meshes.length<=20000)for(const level of levels.keys()){
      if(roofLevels.has(level))continue;
      const own=meshes.filter(mesh=>mesh.userData.acsViewerIdentity.level===level),walls=own.filter(mesh=>mesh.userData.acsViewerIdentity.kind==='WALL');
      if(!walls.length)continue;
      // Walls that go on past the clear height to a slab well above: the ceiling hangs at the clear height the file states.
      const stated=levelRows.find(row=>row?.index===level&&Number.isFinite(row.clear_height_m)&&Number.isFinite(row.elevation_m));
      const top=stated?stated.elevation_m+stated.clear_height_m:Math.max(...walls.map(mesh=>mesh.userData.acsBox.max.y)),floorsOf=own.filter(mesh=>mesh.userData.acsViewerIdentity.kind==='FLOOR');
      const slabs=floorsOf.filter(mesh=>mesh.userData.acsViewerIdentity.name.includes('|slab|')),under=(slabs.length?slabs:floorsOf).filter(mesh=>mesh.userData.acsBox.max.y<top-1.8);
      // A bay's or a chamfer's piece of the plate (|slab|shape_k) is no rectangle: its ceiling is its outline.
      const shapes=under.filter(mesh=>/\|slab\|shape_\d+$/.test(mesh.userData.acsViewerIdentity.name)),boxes=under.map(mesh=>mesh.userData.acsBox);
      if(!boxes.length)continue;
      // Open over a stair that rises from this storey through its ceiling (the stair and
      // the floor above are seen up the stairwell); closed over one arriving from below.
      const floorTop=Math.max(...boxes.map(box=>box.max.y));
      const rising=(stairVoids.get(level)||[]).filter(v=>v[4]>top-.6),arriving=(stairVoids.get(level-1)||[]).filter(v=>v[4]>floorTop-.6);
      const rects=rectsMinus([...under.filter(mesh=>!shapes.includes(mesh)).map(({userData:{acsBox:box}})=>[box.min.x,box.min.z,box.max.x,box.max.z]),...arriving.map(v=>v.slice(0,4))],rising);
      if(!rects.length)continue;
      const layer=new THREE.InstancedMesh(unitBox,material,rects.length);
      rects.forEach(([x0,z0,x1,z1],i)=>layer.setMatrixAt(i,new THREE.Matrix4().compose(new THREE.Vector3((x0+x1)/2,top-.025,(z0+z1)/2),new THREE.Quaternion(),new THREE.Vector3(x1-x0,.03,z1-z0))));
      layer.instanceMatrix.needsUpdate=true;layer.castShadow=layer.receiveShadow=true;layer.frustumCulled=false;layer.visible=false;
      layer.userData.presentationOnly=true;layer.userData.acsCeiling=true;layer.userData.level=level;scene.add(layer);ceilingLayers.push(layer);
      // Where an eye is inside this storey (indoors below): over its floors, its stairwell
      // too, between its floor and its ceiling (a little beyond each, so a walker on the
      // stair is never between two storeys).
      layer.userData.indoors={y0:floorTop-.3,y1:top+.3,rects:[...boxes.map(box=>[box.min.x,box.min.z,box.max.x,box.max.z]),...arriving.map(v=>v.slice(0,4))]};
      // Each shaped piece: its own plate's solid, 3 cm deep under the ceiling line, shown with the layer.
      for(const mesh of shapes){
        const box=mesh.userData.acsBox,geometry=mesh.geometry.clone().applyMatrix4(mesh.matrixWorld);
        geometry.translate(0,-box.min.y,0);geometry.scale(1,.03/Math.max(box.max.y-box.min.y,1e-6),1);geometry.translate(0,top-.04,0);
        const piece=new THREE.Mesh(geometry,material);piece.castShadow=piece.receiveShadow=true;piece.frustumCulled=false;piece.visible=false;
        Object.assign(piece.userData,layer.userData);scene.add(piece);ceilingLayers.push(piece);
      }
    }
  }
  // While walking the doors stand open (presentation only, never exported), as openDoor
  // reads them; put back as they were when the walk ends.
  const leaves=[];
  for(const mesh of meshes){
    const identity=mesh.userData.acsViewerIdentity,room=roomBounds.get(identity.level+'|'+identity.room)?.box;if(identity.kind!=='DOOR'||!room)continue;
    const parts=openDoor(mesh.userData.acsDoor,mesh.userData.acsBox,room);
    if(parts.length)leaves.push({mesh,parts,twin:null,position:mesh.position.clone(),quaternion:mesh.quaternion.clone(),scale:mesh.scale.clone()});
  }
  let doorsOpen=false;
  function swingDoors(open){
    if(open!==doorsOpen){
      doorsOpen=open;
      for(const leaf of leaves){
        const {mesh,parts}=leaf;mesh.position.copy(leaf.position);mesh.quaternion.copy(leaf.quaternion);mesh.scale.copy(leaf.scale);mesh.updateMatrixWorld(true);
        if(leaf.twin){leaf.twin.removeFromParent();leaf.twin=null;}
        if(!open)continue;
        if(parts[1]){leaf.twin=mesh.clone(false);leaf.twin.userData={presentationOnly:true};mesh.parent.add(leaf.twin);leaf.twin.updateMatrixWorld(true);placeAbout(leaf.twin,parts[1].from,parts[1].to,parts[1].turn);}
        placeAbout(mesh,parts[0].from,parts[0].to,parts[0].turn);
      }
    }
    for(const {mesh,twin}of leaves)if(twin){twin.visible=mesh.visible;twin.material=mesh.material;}
  }
  // A ceiling light point is compiled as a 30 cm square standing on edge under the
  // ceiling: inside it read as a block hanging in the room. It is shown lying flat,
  // flush under the ceiling, as a fitting is (white and lit: render/realism.mjs).
  const lights=meshes.filter(mesh=>mesh.userData.acsViewerIdentity.kind==='LIGHT');
  for(const mesh of lights){
    const box=mesh.userData.acsBox,d=box.getSize(new THREE.Vector3()),c=box.getCenter(new THREE.Vector3()),thin=Math.min(d.x,d.z);
    if(!(d.y>thin*2))continue;
    placeAbout(mesh,c,new THREE.Vector3(c.x,box.max.y-.02-thin/2,c.z),d.z<=d.x?new THREE.Matrix4().makeRotationX(Math.PI/2):new THREE.Matrix4().makeRotationZ(Math.PI/2));
    mesh.userData.acsBox=new THREE.Box3().setFromObject(mesh);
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
  catch(error){releaseObject(scene);throw new Error('عرض المجسّم غير متاح في هذا المتصفح. يمكنك متابعة المخطط ثنائي الأبعاد والحفظ والتصدير.');}
  const gl=renderer.getContext(),debug=gl.getExtension('WEBGL_debug_renderer_info');
  const rendererName=String(debug?gl.getParameter(debug.UNMASKED_RENDERER_WEBGL):'unavailable'),software=/swiftshader|llvmpipe|software|microsoft basic render/i.test(rendererName);
  // Device tier (render/realism.mjs): resolution, shadow map, AO and water motion.
  const tierFor=name=>realismTier({software,override:name,maxTextureSize:renderer.capabilities.maxTextureSize,webgl2:renderer.capabilities.isWebGL2});
  let tier=tierFor(options.quality),quality=qualityOf(tier),disposed=false,lost=false,frame=0,transition=null,selected=null,currentPreset='exterior',ao=null,still=null,realOn=true,walker=null,cardTimer=0,cardShown=0;
  // The rooms' furniture (approvedStaging, furnishRooms after the first frames, below): shown or not
  // («أثاث (للعرض)»), its pieces that stop a walker (as boxes), what hangs from a ceiling.
  let staging=null,stagingOn=true,stagingSet=null,stagingPieces=[],stagingBoxes=[],stagingRows=[],stagingCeilings=[],stagingMs=null;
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
  // study: the sun of «الشمس» in the model's tools (options.tools, model-tools.mjs), on the
  // plan's north, until it is put back or the presentation sun below is moved.
  let sunHour=15.5,study=null,tools=null;
  // A presentation sun, not a solar study: the artifact declares no north.
  function applySun(hour,skyToo=true){
    sunHour=THREE.MathUtils.clamp(Number(hour)||15.5,6,18);
    const direction=study||sunDirection(solarPosition({hour:sunHour}),north);
    sunLight(sun,direction);fitShadow(sun,lightBounds,direction,quality.shadow);
    if(skyToo){sky.update(direction);light();}
  }
  sun.castShadow=true;scene.add(sun,sun.target);applySun(sunHour,false);
  const fill=new THREE.DirectionalLight(0xcfe2ff,.2);fill.position.copy(center).addScaledVector(front,-extent).addScaledVector(side,-extent).addScaledVector(up,extent*.4);scene.add(fill);
  // One room lamp for the interior view only. It always exists (fixed light count,
  // no shader recompiles) and is off in every other view.
  const lamp=new THREE.PointLight(0xfff1dc,0,0,2);lamp.userData.presentationOnly=true;scene.add(lamp);
  // Context plane is explicitly separate; it is not selectable/exported/quantified.
  const ground=new THREE.Mesh(sandGeometry(extent*18,{centre:[center.x,center.z]}),new THREE.MeshStandardMaterial({color:0xb4b7ae,roughness:.97,metalness:0,envMapIntensity:.35,vertexColors:true}));
  ground.rotation.x=-Math.PI/2;ground.position.set(center.x,(grounded.isEmpty()?bounds:grounded).min.y-.035,center.z);ground.receiveShadow=true;ground.userData.presentationOnly=true;scene.add(ground);
  // a stair up from the basement comes through the file's plot (and through this ground where it lies near it)
  const wells=stairwells(THREE,{scene,ground,rects:original.scenes?.[original.scene??0]?.extras?.acs_ground_openings||groundOpenings(ownStairs,ground.position.y),plane:meshes.find(mesh=>/^SITE\|GROUND\|plane/.test(mesh.userData.acsViewerIdentity.name)),storeys:storeyFloors});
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
  const surfaces=createLook({tier,maxAnisotropy:renderer.capabilities.getMaxAnisotropy()}),floorSlabs=[];let eligibleWalls=0,roomSurfaces=null;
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
  // Site dressing (render/realism.mjs landscape), presentation only: planting in the
  // gardens the site states, a low wall on the plot line when the site states its
  // gates (open at each), soft contact shadows under the approved objects. None of
  // it is in `meshes`: never selectable, counted, hashed, compared or exported.
  const plan2d=box=>[box.min.x,box.min.z,box.max.x,box.max.z];
  const siteRows=meshes.filter(mesh=>mesh.userData.acsViewerIdentity.kind==='SITE').map(mesh=>({mesh,box:mesh.userData.acsBox,feature:mesh.userData.acsSiteFeature,plane:/^SITE\|GROUND\|/.test(mesh.userData.acsViewerIdentity.name)}));
  const plotBox=siteRows.filter(row=>row.plane).reduce((box,row)=>box.union(row.box),new THREE.Box3());
  const plot=plotBox.isEmpty()?null:plan2d(plotBox);
  // Everything on the site: the plot, its parking, paths and gardens (the top view frames them).
  const siteBox=siteRows.reduce((box,row)=>box.union(row.box),new THREE.Box3());
  const gates=plot?siteRows.filter(row=>row.feature?.kind==='gate').map(row=>gateOnPlot(plot,plan2d(row.box))):[];
  const statedSite=(options.projections||[]).find(p=>p?.revision_id===revisionId&&p?.model_hash===marker.model_hash&&p?.site)?.site||null;
  const measuredWall=siteRows.find(row=>row.feature?.kind==='boundary_wall');
  const measuredStalls=new Set(siteRows.filter(row=>row.feature?.kind==='parking_stall').map(row=>row.feature.id));
  const plotWall=plot&&!measuredWall&&statedSite?.boundary_wall===undefined&&statedSite?.boundary_wall_h==null&&allowIllustrativeWall(options.revisionBrief)&&meshes.length<=20000?boundaryWall(plot,gates):[];
  // The site as the approved model states it: the review packet's projection of this
  // revision and model (its planters' tree counts, parking bays, streets).
  const stated=new Map((Array.isArray(statedSite?.features)?statedSite.features:[]).filter(f=>f&&typeof f.id==='string').map(f=>[f.id,f]));
  const greens=siteRows.filter(row=>row.feature?.kind==='green'),within=(a,b,t=.05)=>a!==b&&a.min.x>=b.min.x-t&&a.max.x<=b.max.x+t&&a.min.z>=b.min.z-t&&a.max.z<=b.max.z+t;
  const meets=(a,b)=>a.min.x<b.max.x&&a.max.x>b.min.x&&a.min.z<b.max.z&&a.max.z>b.min.z;
  // Details the compiled site hides or does not draw: a bed inside a lawn (same green,
  // same height) gets a low kerb and dark soil; a walk under a lawn its pavers on top;
  // a parking bay its asphalt and white bay lines, open towards the street.
  const overlays=[],soilTop=new Map();
  if(meshes.length<=20000){
    for(const row of greens){
      if(!greens.some(other=>within(row.box,other.box)))continue;
      const b=row.box,y=b.max.y,k=Math.min(.12,(b.max.x-b.min.x)/6,(b.max.z-b.min.z)/6),h=.14;
      overlays.push({kind:'coping',box:[b.min.x,y,b.min.z,b.max.x,y+h,b.min.z+k]},{kind:'coping',box:[b.min.x,y,b.max.z-k,b.max.x,y+h,b.max.z]},
        {kind:'coping',box:[b.min.x,y,b.min.z+k,b.min.x+k,y+h,b.max.z-k]},{kind:'coping',box:[b.max.x-k,y,b.min.z+k,b.max.x,y+h,b.max.z-k]},
        {kind:'soil',box:[b.min.x+k,y,b.min.z+k,b.max.x-k,y+.012,b.max.z-k]});
      soilTop.set(row,y+.012);
    }
    for(const row of siteRows.filter(r=>['paving','deck'].includes(r.feature?.kind))){
      const over=greens.filter(g=>g.box.max.y>row.box.max.y+.001&&meets(g.box,row.box));if(!over.length)continue;
      const y=Math.max(...over.map(g=>g.box.max.y));overlays.push({kind:row.feature.kind==='deck'?'wood_deck':'paving',box:[row.box.min.x,y,row.box.min.z,row.box.max.x,y+.01,row.box.max.z]});
    }
    const streets=siteStreets(statedSite);
    for(const row of siteRows){
      if(measuredStalls.size)break;
      const f=stated.get(row.feature?.id);if(!f||!(f.kind==='parking'||/parking|موقف/i.test(String(f.role||''))))continue;
      const b=row.box,y=b.max.y+.006,t=.1,line=(x0,z0,x1,z1)=>overlays.push({kind:'paint',box:[x0,y,z0,x1,y+.004,z1]});
      overlays.push({kind:'asphalt',box:[b.min.x,b.max.y,b.min.z,b.max.x,y,b.max.z]});
      if(b.max.z-b.min.z>=b.max.x-b.min.x){
        line(b.min.x,b.min.z,b.min.x+t,b.max.z);line(b.max.x-t,b.min.z,b.max.x,b.max.z);
        if(streets.includes('S')&&!streets.includes('N'))line(b.min.x,b.min.z,b.max.x,b.min.z+t);else if(streets.includes('N')&&!streets.includes('S'))line(b.min.x,b.max.z-t,b.max.x,b.max.z);
      }else{
        line(b.min.x,b.min.z,b.max.x,b.min.z+t);line(b.min.x,b.max.z-t,b.max.x,b.max.z);
        if(streets.includes('E')&&!streets.includes('W'))line(b.min.x,b.min.z,b.min.x+t,b.max.z);else if(streets.includes('W')&&!streets.includes('E'))line(b.max.x-t,b.min.z,b.max.x,b.max.z);
      }
    }
  }
  const gardens=greens.map(row=>({id:String(row.feature.id||'green')+'|'+row.mesh.userData.acsViewerIdentity.name,rect:plan2d(row.box),y:soilTop.get(row)??row.box.max.y,row,
    trees:Number.isInteger(stated.get(row.feature.id)?.trees)?stated.get(row.feature.id).trees:undefined}));
  const nearGardens=box=>gardens.some(({rect:[a,b,c,d]})=>box[0]<c+2&&box[2]>a-2&&box[1]<d+2&&box[3]>b-2);
  const keepClear=gardens.length?[...siteRows.filter(row=>['pool','paving','deck','gate','boundary_wall','parking_stall'].includes(row.feature?.kind)).map(row=>plan2d(row.box)),
    ...meshes.filter(mesh=>!['SITE','LIGHT'].includes(mesh.userData.acsViewerIdentity.kind)).map(mesh=>plan2d(mesh.userData.acsBox)),...plotWall].filter(nearGardens):[];
  // Each garden keeps clear of the beds inside it (they are planted on their own).
  const plants={palms:[],trees:[],shrubs:[],cover:[]};
  for(const garden of [...gardens].sort((a,b)=>a.id.localeCompare(b.id))){
    const beds=greens.filter(row=>within(row.box,garden.row.box)).map(row=>plan2d(row.box)),clear=keepClear.concat(beds);
    const one=plantSite([garden],(x,z,m)=>clear.every(([a,b,c,d])=>x<a-m||x>c+m||z<b-m||z>d+m));
    for(const key of Object.keys(plants))plants[key].push(...one[key].slice(0,Math.max(0,PLANTING_LIMITS[key]-plants[key].length)));
  }
  const landscape=createLandscape({plants,wall:plotWall,wallBase:siteTop,wallHeight:PLOT_WALL_M,overlays,look:surfaces,group:'site',clippingPlanes:clipPlanes});
  scene.add(landscape.group);landscape.group.updateMatrixWorld(true);
  if(landscape.group.children.length)lightBounds.union(new THREE.Box3().setFromObject(landscape.group));
  // The street beside the plot (render/street-band.mjs, owner 2026-12-08), presentation only like
  // the planting: on the sides the design states (its plot rules, options.plotRules, else its
  // site's streets), never on an assumed side; at the plot's level, down to the sand around it.
  // Not in `meshes`: never selectable, counted, hashed, compared or exported.
  const streetRows=plot?statedStreets({site:streetSite,rules:options.plotRules}):[];
  const street=streetRows.length?createStreetBand(streetBandLayout(plot,streetRows,gates),{level:siteTop,bottom:ground.position.y,look:surfaces,group:'site',clippingPlanes:clipPlanes}):null;
  if(street)scene.add(street.group);
  // The first view is the building; the planting follows once its shader programs are
  // compiled in the background (where the browser compiles in parallel), so it does
  // not delay the first view.
  landscape.group.visible=false;let landscapeReady=false;
  let landscapeOn=true;const dressed=landscape.counts.palms+landscape.counts.trees+landscape.counts.shrubs+landscape.counts.cover+landscape.counts.wallSegments+landscape.counts.overlays>0;
  const contactLayers=[];
  {
    const byLevel=new Map();let spots=0;
    for(const items of groups.values()){
      const identity=items[0].userData.acsViewerIdentity;if(!['FURN','OBJ'].includes(identity.kind)||spots>=800)continue;
      const box=new THREE.Box3();for(const mesh of items)box.union(mesh.userData.acsBox);
      const d=box.getSize(new THREE.Vector3()),c=box.getCenter(new THREE.Vector3());if(d.x*d.z<.04||d.x*d.z>16||d.y>3.5)continue;
      if(!byLevel.has(identity.level))byLevel.set(identity.level,[]);byLevel.get(identity.level).push([c.x,box.min.y+.004,c.z,d.x*1.2+.25,d.z*1.2+.25]);spots++;
    }
    for(const [level,list] of byLevel){const layer=contactShadows(list,{clippingPlanes:clipPlanes});scene.add(layer);contactLayers.push(layer);detailObjects.push({object:layer,group:'contact',level});}
  }
  applySun(sunHour,false);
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
  const floors=element('select',null,element('label','الدور المعروض',toolbar));floors.setAttribute('aria-label','الدور المعروض في المجسّم');
  const all=element('option','جميع الأدوار',floors);all.value='all';
  // Launch test 2026-12-06 (L3-16): a warehouse roofed at three heights listed «السطح»
  // three times. Several roofs are each named by what they cover (roofName).
  const roofOrder=[...roofLevels].sort((a,b)=>a-b);
  const roofTitle=index=>roofOrder.length<2?'السطح':roofName(options.projections?.find(p=>p?.level_index===index),options.projections)||'السطح '+arabicDigits(roofOrder.indexOf(index)+1);
  const levelTitle=level=>level===null?'لا يحمل معرّف دور':roofLevels.has(level)?roofTitle(level):levelName(level,options.projections);
  [...levels.keys()].sort((a,b)=>a-b).forEach(index=>{const option=element('option',levelTitle(index),floors);option.value=String(index);});
  floors.disabled=!levels.size;
  const reset=element('button','إعادة الضبط',toolbar);reset.type='button';
  const tourButton=element('button','جولة تلقائية',toolbar);tourButton.type='button';tourButton.setAttribute('aria-pressed','false');
  // «تجوّل»: walk at eye level from the entrance (one thumb on a phone).
  const walkButton=element('button','تجوّل',toolbar);walkButton.type='button';walkButton.setAttribute('aria-pressed','false');walkButton.title='امشِ بمستوى النظر من باب المدخل';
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
  const finishButton=element('button','تشطيب أرضية افتراضي · بلاط 60 سم',moreBody);
  finishButton.type='button';finishButton.hidden=!finish.available;finishButton.setAttribute('aria-pressed','false');
  const gridButton=element('button','شبكة القياس',moreBody);gridButton.type='button';gridButton.setAttribute('aria-pressed','false');
  const landscapeButton=element('button',plotWall.length?'نباتات وسور (للعرض)':'نباتات (للعرض)',moreBody);landscapeButton.type='button';landscapeButton.setAttribute('aria-pressed','true');landscapeButton.hidden=!dressed;
  // «أثاث (للعرض)», as «نباتات (للعرض)» beside it and on the designer's model: offered once the
  // rooms are furnished (furnishRooms), the furniture shown or hidden.
  const furnitureButton=element('button','أثاث (للعرض)',moreBody);furnitureButton.type='button';furnitureButton.setAttribute('aria-pressed','true');furnitureButton.hidden=true;
  const qualityButton=element('button','الجودة: '+quality.name,moreBody);qualityButton.type='button';
  // On a phone the room names pile over the model, so they start hidden there.
  const phone=globalThis.matchMedia?.('(max-width: 600px)')?.matches===true;
  const labelButton=element('button','أسماء الفراغات',moreBody);labelButton.type='button';labelButton.setAttribute('aria-pressed',String(!phone));
  const detailButton=element('button','تفاصيل الفتحات',moreBody);detailButton.type='button';detailButton.setAttribute('aria-pressed','true');
  const roofButton=element('button',roofLevels.size?'السطح':'سطح افتراضي',moreBody);roofButton.type='button';roofButton.setAttribute('aria-pressed',String(roofLevels.size>0));roofButton.disabled=!roofPieces&&!roofLevels.size;
  const sunLabel=element('label','الشمس',moreBody),sunRange=element('input',null,sunLabel);sunRange.type='range';sunRange.min='6';sunRange.max='18';sunRange.step='0.5';sunRange.value=String(sunHour);sunRange.setAttribute('aria-label','موضع الشمس للعرض، من الصباح إلى المساء');
  const badge=element('div',null,stage,'av-badge');element('strong','النسخة المعتمدة',badge);
  const finishNote=element('span',walls.available?'تشطيب جدران افتراضي':'ألوان الملف المصدر',badge);
  const roofNote=element('span','السطح غير موجود في الملف المعتمد',badge,'av-roof-note');
  roofNote.hidden=Boolean(roofLevels.size||kinds.has('ROOF'));
  const inspector=element('div',null,stage,'av-inspector');inspector.setAttribute('role','status');inspector.setAttribute('aria-live','polite');inspector.hidden=true;
  // Launch round 4 (room tap): a tap on a room opens its card (createRoomCard), over the element's
  // card, which stays one button away («تفاصيل هندسية»). ✕ or Esc on it chooses nothing, as ✕ on
  // the element's card does. roomChoice: the room of the card, which «داخلي» then looks into.
  let roomChoice=null;
  const roomCard=createRoomCard(stage,{onClose:(facts,reason)=>{if(reason==='close')select(null);}});
  const roomTitle=(level,room)=>options.projections?.find(p=>p.level_index===level)?.primitives?.find(p=>p.source?.room_id===room)?.label||(room?roomNameFromId(room):'الموقع');
  // Tapping shows a small card with the Arabic room name; ids only in the engineer view.
  function showInfo(title,detail){
    inspector.replaceChildren();if(!title){inspector.hidden=true;return null;}
    roomCard.hide();
    const head=element('div',null,inspector,'av-info-head');element('strong',title,head);
    const close=element('button','✕',head,'av-info-close');close.type='button';close.setAttribute('aria-label','إغلاق البطاقة');close.addEventListener('click',()=>select(null));
    if(detail)element('span',detail,inspector);inspector.hidden=false;return inspector;
  }
  const hint=element('p','',shell,'av-help');
  // What the furniture is, under the view while it is shown (as on the designer's model).
  const furnitureNote=element('p','',shell,'av-furniture-note');furnitureNote.style.cssText='margin:0;padding:6px 12px;font-size:12px;opacity:.85';furnitureNote.hidden=true;
  const hintText=()=>{hint.textContent=walker?walkAdvice(touchFirst()).join(' · '):'اسحب للتدوير · إصبعان للتقريب والتحريك'+(gridOn?' · مربع الشبكة = '+gridCell+' م':'');};hintText();
  const disclosure=element('details',null,shell,'av-evidence');element('summary','حدود العرض',disclosure);
  element('p','الأبعاد من الملف المعتمد. الخامات والإضاءة والسماء وأسماء الغرف وشخصا المقياس للعرض فقط ولا تدخل في التصدير. الملف لا يحدد الشمال، فالظلال ليست دراسة شمسية.',disclosure);
  element('p','«خامات واقعية» مظهر تقريبي للجص والبلاط والزجاج والماء والعشب والأرض حول المبنى، يُرسم في جهازك ولا يغيّر شكل المبنى ولا أبعاده.',disclosure);
  if(measuredWall)element('p','ارتفاع سور الأرض '+(measuredWall.box.max.y-measuredWall.box.min.y).toLocaleString('ar-SA')+' م، وسُمكه المفترض ٢٠ سم. تظهر البوابات كفتحات بعروضها وعلامات أرضية دون ضلف.',disclosure);
  else if(statedSite?.boundary_wall===false)element('p','حدود الأرض مفتوحة دون سور.',disclosure);
  else if(statedSite?.boundary_wall_h!=null&&statedSite?.boundary_wall!==true)element('p','تحتوي بيانات الموقع على ارتفاع دون تأكيد وجود السور. لم يُرسم السور في هذه النسخة. أكّد السور ومواضع البوابات قبل الاعتماد.',disclosure);
  else if(statedSite?.boundary_wall||!allowIllustrativeWall(options.revisionBrief))element('p','ذكرت حدود الأرض في وصفك. لم نضف سورًا توضيحيًا للعرض. تحقّق من السور والبوابات في ملفات النسخة قبل الاعتماد.',disclosure);
  if(measuredStalls.size)element('p','عدد المواقف المرسومة بحدودها في النسخة '+measuredStalls.size.toLocaleString('ar-SA')+'.',disclosure);
  if(dressed)element('p','النخيل والأشجار (بالعدد الذي يذكره الموقع لكل حوض) والشجيرات والغطاء النباتي في الحدائق، وحواف الأحواض وبلاط الممرات'+(measuredStalls.size?'':' وخطوط مواقف السيارات')+(plotWall.length?'، والسور المنخفض على حد الأرض (مفتوح عند البوابات المذكورة، وارتفاعه '+PLOT_WALL_M.toLocaleString('ar-SA')+' م)':'')+' للعرض فقط: تنسيق تقريبي يُرسم في جهازك ولا يدخل في النسخة المعتمدة ولا في التصدير ولا في الحسابات.',disclosure).dataset.acsLandscapeNote='1';
  if(street)element('p',streetNote(street.layout.streets),disclosure).dataset.acsStreetNote='1';
  // What happens when the view rests depends on the active tier: the economy tier has no refinement.
  const refineNote=element('p','',disclosure);refineNote.dataset.acsRefineNote='1';
  const refineText=()=>{refineNote.textContent=(tier.refine?'عند توقف الحركة تتحسّن الصورة تدريجيًا في مكانها (ظلال ناعمة وإضاءة سماء أدق) على جهازك دون أي تكلفة، وتعود للعرض السريع فور الحركة.'
    :'بالجودة الاقتصادية تبقى الصورة كما رُسمت عند توقف الحركة، دون تحسين تدريجي للظلال والإضاءة، وقد تُرسم أثناء الحركة بدقة أقل وبلا ظلال. لصورة أنعم اختر جودة أعلى من «خيارات العرض» إن احتمل جهازك.')
    +' «تجوّل» يمنع المرور عبر الجدران والنوافذ والأثاث المعتمد فقط (والنباتات والسور والأثاث المعروض حين تظهر)؛ الأبواب تُعرض مفتوحة أثناء التجوّل للعرض فقط، واتصال الدرج غير متحقق. وفي المنظر الداخلي والتجوّل يظهر فوق كل غرفة سقفٌ محايد للعرض فقط، ونقاط الإنارة ألواحٌ بيضاء مضيئة ملاصقة له.';};
  refineText();
  if(walls.available)element('p','«تشطيب معماري افتراضي» يُطبَّق على الجدران التي لم تُحدَّد خامتها؛ اختر «ألوان الملف المصدر» لرؤية الألوان الأصلية.',disclosure);
  if(roofLevels.size)element('p','السطح جزء من النسخة المعتمدة وغير مشغول؛ الحواجز الظاهرة هي الموجودة في الملف فقط.',disclosure);
  else if(!kinds.has('ROOF'))element('p','هذا الملف لا يحتوي سطحًا علويًا. «سطح افتراضي» بلاطة للعرض فقط ولا تدخل في النسخة أو التصدير.',disclosure);
  const evidence=element('output','',disclosure);evidence.dir='ltr';evidence.hidden=globalThis.document?.getElementById('cwEngineerIds')?.checked!==true; // engineer view only
  // Short room names anchored to the approved rooms. Names come from the review
  // packet when supplied, otherwise from the artifact's own room identifiers.
  const labelLayer=element('div',null,stage,'av-labels');labelLayer.setAttribute('aria-hidden','true');
  // Round 5: from above («من الأعلى», a floor seen from above, an orbit over the plan) the
  // sheets' north arrow with «ش», turned with the camera (render/north-marker.mjs). North is
  // the sheets' own: the plan's top, turned as the owner stated (options.planNorthDeg).
  const northMarker=createNorthMarker(stage,{northDeg:Number.isFinite(options.planNorthDeg)?options.planNorthDeg:0});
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
    const level=show?labelLevel(floor,currentPreset,storeys,clipPlane.constant,telemetry.presentation.roofShown===true):null;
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
      realism:{tier:tier.name,reason:tier.reason,materials:true,kinds:{...surfaces.kinds},sky:true,light:'sky',shadowMap:sun.shadow.mapSize.x,ao:false,grid:false,still:'idle'}}};
  container.acsViewer=telemetry;container.dataset.revision=revisionId;
  // One still of the view as the owner placed it (ui/photoreal.mjs): drawn at `ratio`, handed to `read` in the same task, then drawn as it was.
  container.acsStill=(ratio,read)=>{if(disposed||lost)return null;refiner?.pause();const before=renderer.getPixelRatio();
    return drawAtScale(camera,bounds,()=>{
      try{renderer.setPixelRatio(ratio);light();renderer.render(scene,camera);return read(canvas);}finally{renderer.setPixelRatio(before);render();}
    });
  };
  // «ألبوم صور واقعية» (ui/album-views.mjs): six views set and drawn once each; the owner's camera, floor, grid and lamp put back.
  // Its front is the street side the site states, when it states one (live QA 2026-12-02:
  // «الواجهة الأمامية» showed the rear), and its entrance a door on that side.
  // Final audit FA-8: the viewer's own front (the stated street, the plot rules' streets or
  // the front setback; on a corner plot the street side with the entrance), and its entrance
  // the walk's way in when it faces that side, else the lowest door on it (not any door,
  // an upper balcony's included).
  const albumFront=front;
  const albumDoor=()=>{
    const way=entranceDoor();if(way&&way.n.dot(albumFront)>.5)return way.mesh;
    return meshes.filter(mesh=>mesh.userData.acsViewerIdentity.kind==='DOOR'&&onSide(mesh,albumFront)).sort((a,b)=>new THREE.Box3().setFromObject(a).min.y-new THREE.Box3().setFromObject(b).min.y)[0]||null;
  };
  attachAlbumViews(container,{camera,render,scene:()=>({built,front:albumFront,ground:built.min.y,fov:43,obstacles:obstacles.concat(stagedObstacles()),
    door:(entrance=>entrance?new THREE.Box3().setFromObject(entrance):null)(albumDoor()),
    gate:meshes.filter(mesh=>mesh.userData.acsSiteFeature?.kind==='gate').map(mesh=>new THREE.Box3().setFromObject(mesh)).sort((a,b)=>b.getCenter(new THREE.Vector3()).dot(front)-a.getCenter(new THREE.Vector3()).dot(front))[0]||null,
    pools:meshes.filter(mesh=>mesh.userData.acsSiteFeature?.kind==='pool').map(mesh=>new THREE.Box3().setFromObject(mesh)),
    rooms:[...roomBounds.values()].filter(row=>!isRoofRow(row)).map(row=>({box:row.box,level:row.identity.level,name:row.identity.room+' '+roomTitle(row.identity.level,row.identity.room)}))}),
    prepare:view=>{const kept={preset:currentPreset,floor:floors.value,lamp:lamp.intensity,at:lamp.position.clone()};
      floors.value='all';currentPreset=view.name==='living'?'interior':'exterior';gridMinor.visible=gridMajorLines.visible=false;setVisibility();dress();if(selectionBox)selectionBox.visible=false;
      lamp.intensity=view.lamp?view.lamp.intensity:0;if(view.lamp)lamp.position.copy(view.lamp.position);
      return()=>{floors.value=kept.floor;currentPreset=kept.preset;gridMinor.visible=gridMajorLines.visible=gridOn;setVisibility();dress();lamp.intensity=kept.lamp;lamp.position.copy(kept.at);};}});
  const info=()=>{evidence.textContent=`revision=${revisionId}\nmodel=${marker.model_hash}\nmeshes=${meshes.length}; triangles=${triangles}; quality=${quality.name}\nrender CPU submission (ms)=${measuredMs===null?'not measured':measuredMs.toFixed(2)}; device/browser=${navigator.userAgent}\nviewport=${stage.clientWidth}x${stage.clientHeight}; DPR=${renderer.getPixelRatio()}`;};
  // A moving frame keeps what is instanced and cheap and what a walker can bump into:
  // the planting, its paving and the plot wall, and the opening details. Only the
  // scale figures, the grid, the outlines and the soft contact shadows wait for rest.
  // The door leaves keep their own material (a dark leaf standing open in the shade
  // would read black under the preview's plain light).
  const preview=orbitPreview([...meshes.filter(mesh=>mesh.userData.acsViewerIdentity.kind!=='DOOR'),ground],[figures,gridMinor,landscape.blobs,...edgeLines.values(),...contactLayers]);
  const canDraw=()=>!disposed&&!lost&&!still?.active&&!document.hidden&&current()&&container.isConnected&&stage.clientWidth>0&&stage.clientHeight>0;
  // The idle refinement (render/realism.mjs createRefiner): 300 ms after the last
  // live frame the view accumulates the still's soft shadows and sky occlusion in
  // place, until converged or anything moves. Off on the economy tier.
  // options.refine narrows or widens the tier's budget (tests on a software renderer).
  const refiner=createRefiner({renderer,scene,camera,sun,bounds:lightBounds,lights:[hemisphere,fill],tier:()=>tier.refine&&options.refine?{...tier,refine:{...tier.refine,...options.refine}}:tier,
    canRun:()=>canDraw()&&!walker?.moving&&!transition,base:()=>ao?{texture:ao.render(true),linear:false}:null,
    hide:()=>[landscape.blobs,...contactLayers],onChange:()=>{telemetry.presentation.realism.refine=refiner.inspect();}});
  telemetry.presentation.realism.refine=refiner.inspect();
  telemetry.presentation.streets=street?{...street.group.userData.acs_street_band}:{sides:[],widths:{},sources:{},junctions:[],lamps:0,triangles:0};
  telemetry.presentation.landscape={version:LANDSCAPE_VERSION,...landscape.counts,gardens:gardens.length,plot:Boolean(plot),gates:gates.length,contactShadows:contactLayers.reduce((n,layer)=>n+layer.count,0),shown:dressed};
  const unbindRefine=refineAround(shell,refiner);
  const motion=cameraFrameQueue(canDraw,()=>software||slowDevice||measuredMs>45,paint);
  function render(){motion.cancel();paint(false);}
  // The image light a view is drawn in, chosen for every frame drawn (ui/walk-rules.mjs
  // viewLight): inside a storey, under a ceiling the walk or the interior view draws over
  // the eye, the room's own light (render/realism.mjs createSky indoor); anywhere else the
  // open sky's. The sky stays the background through the windows and the view from
  // outside is lit as it was.
  function light(){
    const chosen=viewLight(camera.position,ceilingLayers.map(layer=>({...layer.userData.indoors,shown:layer.visible})));
    scene.environment=chosen==='room'?sky.indoor():sky.environment;telemetry.presentation.realism.light=chosen;
  }
  function paint(moving){
    if(!canDraw())return;
    refiner.invalidate();light();
    const fullRatio=Math.min(globalThis.devicePixelRatio||1,quality.pixelRatio);
    const ratio=moving?Math.min(fullRatio,.65,Math.sqrt(60000/(stage.clientWidth*stage.clientHeight))):fullRatio;
    if(renderer.getPixelRatio()!==ratio)renderer.setPixelRatio(ratio);
    labelLayer.hidden=moving;
    const start=performance.now();
    // Water moves with time on every drawn frame; there is no idle loop for it.
    surfaces.tick(start);
    drawAtScale(camera,bounds,()=>{
      if(moving)preview.draw(renderer,scene,camera);else if(ao)ao.render();else renderer.render(scene,camera);
    });
    northMarker.update(camera);telemetry.presentation.north=northMarker.state();
    const ms=performance.now()-start;telemetry.renderCalls++;
    telemetry.lastFrame={mode:moving?'motion-preview':'settled',pixelRatio:ratio,width:canvas.width,height:canvas.height,drawCalls:renderer.info.render.calls,planting:dressed?landscape.group.visible:null};
    if(moving){telemetry.previewFrames++;return;}
    telemetry.settledFrames++;placeLabels();
    if(samples.length<12){samples.push(ms);measuredMs=samples.reduce((a,b)=>a+b,0)/samples.length;}
    info();
    if(!autoAdjusted&&samples.length===12){
      autoAdjusted=true;const stable=samples.slice(2).sort((a,b)=>a-b);
      if(stable[Math.floor(stable.length/2)]>45&&quality.pixelRatio>1)Promise.resolve().then(()=>{if(!disposed)applyQuality('low');});
    }
    refiner.schedule();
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
    if(roomChoice&&roomBounds.has(roomChoice))return roomBounds.get(roomChoice);
    if(selected){const identity=selected.userData.acsViewerIdentity;const match=roomBounds.get(identity.level+'|'+identity.room);if(match)return match;}
    return [...roomBounds.values()].filter(row=>floors.value==='all'?!isRoofRow(row):row.identity.level===Number(floors.value)).sort((a,b)=>{const x=a.box.getSize(new THREE.Vector3()),y=b.box.getSize(new THREE.Vector3());return y.x*y.z-x.x*x.z;})[0];
  }
  // The view's dressing, after setVisibility: the planting's switch, the furniture
  // (stageShown) and, while walking, no scale figures and the roof over the rooms (the
  // assumed one too: inside, a room keeps its ceiling).
  function dress(){
    landscape.group.visible=landscapeOn&&landscapeReady;telemetry.presentation.landscape.shown=landscapeOn&&dressed&&landscapeReady;
    const inside=Boolean(walker)||currentPreset==='interior',storey=floors.value==='all'?null:Number(floors.value);
    for(const layer of ceilingLayers)layer.visible=inside&&(storey===null||layer.userData.level===storey);
    telemetry.presentation.ceilingShown=ceilingLayers.some(layer=>layer.visible);renderer.shadowMap.needsUpdate=true;stageShown();
    // Walking, the doors stand open: their leaves turned, the handle, rail and outline drawn on the closed leaf gone.
    const open=Boolean(walker)&&currentPreset==='walk';swingDoors(open);telemetry.presentation.doorsOpen=open?leaves.length:0;
    if(open){for(const item of detailObjects)if(item.group==='leaf')item.object.visible=false;for(const line of edgeLines.values())if(line.userData.leaf)line.visible=false;}
    if(!walker)return;
    figures.visible=false;
    if(floors.value==='all'){
      for(const mesh of meshes)if(roofLevels.has(mesh.userData.acsViewerIdentity.level))mesh.visible=true;
      for(const line of edgeLines.values())if(roofLevels.has(Number(line.userData.level))&&!line.userData.leaf)line.visible=true;
    }
    const p=telemetry.presentation;
    p.assumedRoofShown=detailObjects.some(item=>item.group==='roof'&&item.object.visible);
    p.visibleRoofMeshCount=meshes.filter(mesh=>mesh.visible&&roofLevels.has(mesh.userData.acsViewerIdentity.level)).length;
    p.roofShown=p.assumedRoofShown||p.visibleRoofMeshCount>0;
    if(!roofNote.hidden)roofNote.textContent=p.assumedRoofShown?'سطح افتراضي للعرض فقط':'السطح غير موجود في الملف المعتمد';
    stageShown();renderer.shadowMap.needsUpdate=true;
  }
  // The way in (wayIn above): of the entrance storey's door meshes, the outside door
  // of the entrance room (المدخل) on the street side, else the one most to the front.
  function entranceDoor(){
    const own=storeyLevels.filter(index=>index>=0),level=own.length?Math.min(...own):storeyLevels.length?Math.min(...storeyLevels):null;
    const rooms=[...roomBounds.values()].filter(row=>row.identity.level===level).map(row=>row.box);
    const inRoom=(x,z)=>rooms.some(box=>x>box.min.x&&x<box.max.x&&z>box.min.z&&z<box.max.z);
    const doors=meshes.filter(mesh=>mesh.userData.acsViewerIdentity.kind==='DOOR'&&mesh.userData.acsViewerIdentity.level===level).map(mesh=>{
      const box=mesh.userData.acsBox,room=mesh.userData.acsViewerIdentity.room;
      return {mesh,c:box.getCenter(new THREE.Vector3()),alongX:box.max.x-box.min.x>=box.max.z-box.min.z,room,title:roomTitle(level,room)};
    });
    return wayIn(doors,inRoom,front);
  }
  // «تجوّل»: eye level (1.6 m), from outside the entrance door (or from the interior
  // view's spot), on the approved floors and site; the approved walls, windows and
  // furniture, the plot wall and the palm trunks stop a step, water is not walked on.
  function startWalk(){
    const from=currentPreset;
    stopTour();stopMotion();motion.cancel();select(null,false);
    floors.value='all';currentPreset='walk';framedBounds=null;lamp.intensity=0;
    for(const button of Object.values(buttons))button.setAttribute('aria-pressed','false');
    setVisibility();
    // A stair is walked on, not walked into: its treads and landings are floors (below).
    const standing=meshes.filter(mesh=>mesh.userData.acsSiteFeature?.kind==='boundary_wall'||['WALL','WINDOW','FURN','OBJ'].includes(mesh.userData.acsViewerIdentity.kind)&&!mesh.userData.acsStair);
    // A wall or window at an angle stops a walker where it stands, not over its box (standingCells).
    const fixed=standing.flatMap(mesh=>{
      const box=mesh.userData.acsBox,cells=['WALL','WINDOW'].includes(mesh.userData.acsViewerIdentity.kind)?standingCells(planPoints(mesh),[box.min.x,box.min.z,box.max.x,box.max.z]):null;
      return cells?cells.map(([x0,z0,x1,z1])=>new THREE.Box3(new THREE.Vector3(x0,box.min.y,z0),new THREE.Vector3(x1,box.max.y,z1))):[box];});
    const stairs=stairParts.map(mesh=>mesh.userData.acsBox);
    // The plot wall and the trunks stop a walker only while the planting is drawn:
    // nothing unseen ever stands in the way.
    const planting=[...plotWall.map(([x0,z0,x1,z1])=>new THREE.Box3(new THREE.Vector3(x0,siteTop,z0),new THREE.Vector3(x1,siteTop+PLOT_WALL_M,z1))),
      ...[...plants.palms,...plants.trees].map(p=>new THREE.Box3(new THREE.Vector3(p.x-.2,p.y,p.z-.2),new THREE.Vector3(p.x+.2,p.y+p.height,p.z+.2)))];
    const under=meshes.filter(mesh=>mesh.userData.acsSiteFeature?.kind!=='boundary_wall'&&['FLOOR','SITE'].includes(mesh.userData.acsViewerIdentity.kind)).map(mesh=>({box:mesh.userData.acsBox,water:surfaces.sourceOf(mesh)?.name==='water'}))
      .concat(stairFloors.map(mesh=>({box:mesh.userData.acsBox,water:false})));
    const fallback=ground.position.y,reach=extent*2.5,groundAt=(x,z,feet)=>groundUnder(x,z,feet,under,fallback);
    const floorAt=(x,z,feet)=>footing((px,pz,f)=>groundAt(px,pz,f).y,x,z,feet);
    // The furniture shown stops a walker too (as on the designer's model and the tour): its
    // pieces taller than 25 cm, as boxes (stagingBoxes), read at each step (it may come mid-walk).
    const body=feet=>(landscapeOn&&landscapeReady?fixed.concat(planting):fixed).concat(staging&&stagingOn?stagingBoxes:[]).filter(b=>b.max.y>feet+.3&&b.min.y<feet+1.75);
    const away=(x,z,feet,from=null)=>{
      const at=groundAt(x,z,feet);
      // The room data can arrive when a walk has already started.
      // Keep a walker who was inside the basin free to walk back out.
      return at.water||Math.hypot(x-center.x,z-center.z)>reach||
        roomSurfaces?.waterAt(x,z,at.y)&&!(from&&roomSurfaces.waterAt(from.x,from.z,feet));
    };
    // Inside the plot when there is one (the walk starts on the owner's land).
    const clearAt=(x,z,feet)=>(!plot||x>plot[0]+.5&&x<plot[2]-.5&&z>plot[1]+.5&&z<plot[3]-.5)&&!away(x,z,feet)&&!body(feet).some(b=>x+.28>b.min.x&&x-.28<b.max.x&&z+.28>b.min.z&&z-.28<b.max.z);
    let start=null,yaw=Math.atan2(front.x,front.z),door=null;
    if(from==='interior'&&!roomSurfaces?.waterAt(camera.position.x,camera.position.z,camera.position.y-WALK_EYE)){const look=camera.getWorldDirection(new THREE.Vector3());start=camera.position.clone();start.y-=WALK_EYE;yaw=Math.atan2(-look.x,-look.z);}
    else if((door=entranceDoor())){
      // In front of the entrance door, however far it is set back, facing it: on open
      // ground (not in a planter's soil or among its trees) from which the way through
      // the door is clear, so W walks in.
      const beds=greens.map(row=>row.box);
      const open=spot=>clearAt(spot.x,spot.z,siteTop)&&!beds.some(b=>spot.x>b.min.x-.3&&spot.x<b.max.x+.3&&spot.z>b.min.z-.3&&spot.z<b.max.z+.3);
      const step=(from,p)=>!(away(p.x,p.z,siteTop)||body(siteTop).some(b=>p.x+.28>b.min.x&&p.x-.28<b.max.x&&p.z+.28>b.min.z&&p.z-.28<b.max.z));
      const stand=standBefore(door,siteTop,{clear:spot=>clearAt(spot.x,spot.z,siteTop),open,step});
      if(stand)({start,yaw}=stand);else door=null;
    }
    if(!start){
      const door=meshes.find(mesh=>mesh.userData.acsViewerIdentity.kind==='DOOR'&&onFront(mesh));
      const at=door?door.userData.acsBox.getCenter(new THREE.Vector3()):builtCenter.clone().addScaledVector(front,Math.abs(front.x)*builtSize.x/2+Math.abs(front.z)*builtSize.z/2);
      for(const distance of [8,6,5,4,3,2.2,1.5,1]){const spot=at.clone().addScaledVector(front,distance);spot.y=siteTop;if(clearAt(spot.x,spot.z,spot.y)){start=spot;break;}}
      start=start||at.clone().addScaledVector(front,4).setY(siteTop);
    }
    start.y=groundAt(start.x,start.z,start.y+.2).y;
    camera.fov=camera.aspect<1?70:60;camera.updateProjectionMatrix();controls.enabled=false;
    walker=createWalker({camera,stage,canvas,start,yaw,speed:WALK_SPEED,
      collide:(feet,to)=>walkStep(feet,to,body(feet.y),.28,(x,z)=>away(x,z,feet.y,feet)||!stairClear(x,z,feet.y,stairs,floorAt(x,z,feet.y))),ground:floorAt,pick:pickGround,
      ahead:(feet,dx,dz,far)=>boxAhead(feet.x,feet.z,dx,dz,body(feet.y),far),
      sight:(feet,dx,dz,far)=>boxAhead(feet.x,feet.z,dx,dz,body(feet.y).filter(b=>b.max.y>feet.y+WALK_EYE),far),exit:()=>stopWalk(),
      onFrame:()=>paint(software||slowDevice||measuredMs>45),onRest:()=>render()});
    walkButton.textContent='إنهاء التجول';walkButton.setAttribute('aria-pressed','true');hintText();dress();
    telemetry.presentation.walkColliders=standing.length+plotWall.length;telemetry.presentation.walkStaged=Boolean(staging&&stagingOn)?stagingBoxes.length:0;telemetry.presentation.walkStairParts=stairFloors.length;telemetry.presentation.walkDoor=door?door.mesh.userData.acsViewerIdentity.name:null;render();
  }
  function stopWalk(next='exterior'){
    if(!walker)return;walker.stop();walker=null;
    if(disposed)return;
    controls.enabled=true;walkButton.textContent='تجوّل';walkButton.setAttribute('aria-pressed','false');hintText();
    if(next){preset(next,false);return;}
    // Stay where the walk stopped: orbit about a point a few metres ahead.
    controls.target.copy(camera.position).addScaledVector(camera.getWorldDirection(new THREE.Vector3()),4);updateControls();setVisibility();dress();
  }
  // A tap while walking: the floor or ground point under it (not water, not a wall).
  // Door leaves are looked through: a tap on the floor behind a door walks there.
  function pickGround(clientX,clientY){
    const rect=canvas.getBoundingClientRect();pointer.set((clientX-rect.left)/rect.width*2-1,-(clientY-rect.top)/rect.height*2+1);ray.setFromCamera(pointer,camera);
    const hit=ray.intersectObjects([ground,...meshes.filter(mesh=>mesh.visible&&!['LIGHT','DOOR'].includes(mesh.userData.acsViewerIdentity.kind))],false)[0];
    // A staged piece in front of it is no floor (a bed, a table top: the tap walks nowhere);
    // a rug lies on one, and the floor under it is walked to.
    const staged=stagedHit(ray);
    if(staged&&(!hit||staged.distance<hit.distance)){
      const standing=walker?walker.inspect().floor:camera.position.y-WALK_EYE;
      if(staged.point.y>standing+.1)return null;
      const up=staged.face?.normal?.clone().transformDirection(staged.object.matrixWorld);
      return up&&up.y>=.6?staged.point:null;
    }
    if(!hit)return null;
    // A stair's tread or landing is a floor: a tap on one walks up (or down) to it.
    const kind=hit.object===ground?'SITE':hit.object.userData.acsViewerIdentity.kind;
    if(!(['FLOOR','SITE'].includes(kind)||stairFloors.includes(hit.object))||surfaces.sourceOf(hit.object)?.name==='water'||
       roomSurfaces?.waterAt(hit.point.x,hit.point.z,hit.point.y))return null;
    const normal=hit.face?.normal?.clone().transformDirection(hit.object.matrixWorld);
    return normal&&normal.y<.6?null:hit.point;
  }
  // Read-only, for tests and support: what an eye at `from` sees first on its way to `to`
  // ([x,y,z]): the shown model part's name, 'ceiling' (a walk's ceiling) or null (nothing).
  telemetry.sight=(from,to)=>{
    const a=new THREE.Vector3(...from),d=new THREE.Vector3(...to).sub(a),far=d.length();
    const caster=new THREE.Raycaster(a,d.normalize(),0,far+.002);
    const model=caster.intersectObjects([...meshes.filter(mesh=>mesh.visible&&mesh.userData.acsViewerIdentity.kind!=='LIGHT'),...ceilingLayers.filter(layer=>layer.visible)],false)[0];
    const staged=stagedHit(caster),hit=staged&&(!model||staged.distance<model.distance)?staged:model;
    return hit?(hit===staged?hit.object.name:hit.object.userData.acsCeiling?'ceiling':hit.object.userData.acsViewerIdentity.name):null;
  };
  // Launch audit (the approved model furnished): its rooms were empty while the designer's model
  // and the visitor's tour are furnished. The version's own model (building JSON), which the page
  // hands over only when asked (options.loadBuilding, after the first frames: the model never
  // waits on it), furnishes them as the designer's model is furnished (approvedStaging), each room
  // on the file's own floor and under its own ceiling. Presentation only: in the scene beside the
  // approved meshes, never in `meshes` (never tapped, selected, counted, hashed, compared or
  // exported), never in a download or a measure. A fault, or another version chosen meanwhile,
  // leaves the rooms as the file draws them.
  function furnishRooms(building,models=null){
    if(!(models instanceof Map))models=null;   // only furnitureFor's pieces replace the drawn set
    if(disposed||lost||!current()||(staging&&!models)||(models&&!stagingSet))return;
    const began=performance.now();
    let made=null,set=stagingSet,detail=1;
    try{
      if(!set){
        const probe=new THREE.Raycaster(),from=new THREE.Vector3(),down=new THREE.Vector3(0,-1,0),normal=new THREE.Vector3();
        const slabs=meshes.filter(mesh=>mesh.userData.acsViewerIdentity.kind==='FLOOR'),over=[...slabs,...meshes.filter(mesh=>mesh.userData.acsViewerIdentity.kind==='ROOF'),...ceilingLayers];
        // The file's floor under a room (its top face), and the first ceiling, slab or roof over it.
        const floorAt=(x,z,y)=>{probe.set(from.set(x,y+1.5,z),down);probe.far=6;for(const hit of probe.intersectObjects(slabs,false))if(hit.face&&normal.copy(hit.face.normal).transformDirection(hit.object.matrixWorld).y>.5)return hit.point.y;return null;};
        const ceilingAt=(x,z,y)=>{probe.set(from.set(x,y+1.5,z),up);probe.far=30;const hit=probe.intersectObjects(over,false)[0];return hit?hit.point.y:null;};
        set=approvedStaging(building,{floorAt,ceilingAt,childBeds:confirmedChildBeds(options.revisionBrief),built:[built.min.x,built.min.z,built.max.x,built.max.z]});
        if(!set.rooms.length)return;
      }
      // A house-sized set is built in full on every device, as on the tour; a larger one lighter.
      const count=set.rooms.reduce((n,r)=>n+r.items.length,0);detail=count<=320?1:.5;
      made=createStaging(set,{seed:seedOf(building?.meta?.name||''),detail,clippingPlanes:clipPlanes,name:'PQ_APPROVED_STAGING',models});
      made.illustrative=set.illustrative;
      if(models&&!made.stats.pieces){made.dispose();return;}
    }catch(error){made?.dispose();console.warn('ACS staging skipped:',error?.message||error);return;}
    const show=()=>{
      if(disposed||lost||!current()||(models&&!staging)){made.dispose();return;}
      // the real pieces take the drawn set's place: the same items, the same colliders
      const before=staging;before?.dispose();
      staging=made;stagingSet=set;if(!before)stagingMs=Math.round(performance.now()-began);
      scene.add(staging.group);
      stagingCeilings=[];staging.group.traverse(object=>{if(object.isMesh&&object.userData.ceiling)stagingCeilings.push(object);});
      // What stops a walker and what the interior view keeps clear of: pieces taller than 25 cm.
      stagingPieces=staging.colliders.filter(c=>c.maxY-c.minY>.25);
      stagingRows=stagingPieces.map(c=>({level:Number(String(c.floor).slice(1)),kind:c.kind,box:new THREE.Box3(new THREE.Vector3(c.minX,c.minY,c.minZ),new THREE.Vector3(c.maxX,c.maxY,c.maxZ))}));
      stagingBoxes=stagingRows.map(row=>row.box);
      if(!before){
        furnitureNote.textContent=staging.illustrative?'الأثاث والمعدات والرفوف المعروضة للتوضيح فقط: ليست من النسخة المعتمدة ولا تدخل في ملفاتها ولا في التصدير، ولا تمثل سعة تخزين.'
          :'الأثاث المعروض للتوضيح فقط: ليس من النسخة المعتمدة ولا يدخل في ملفاتها ولا في التصدير.';
        if(staging.bedNote)furnitureNote.textContent+=' '+staging.bedNote;
        furnitureButton.hidden=false;
      }
      stageShown();render();
      // then the real pieces, as on the tour: fetched after the first frames, built in place
      if(!before)furnitureFor(set,{detail}).then(found=>{if(found.size&&!disposed&&current())furnishRooms(building,found);},()=>{});
    };
    // Its shaders are prepared before the frame that first draws it, as on the designer's model.
    let ready=null;
    try{
      if(typeof renderer.compileAsync==='function'&&renderer.extensions?.has?.('KHR_parallel_shader_compile'))ready=renderer.compileAsync(made.group,camera,scene);
      else if(typeof renderer.compile==='function')renderer.compile(made.group,camera,scene);
    }catch{ready=null;}
    if(ready&&typeof ready.then==='function')ready.then(show,show);else show();
  }
  // The furniture with the storeys it stands on (the floor chosen, or all), and what hangs from a
  // ceiling only under a ceiling drawn: the viewer's own (inside), a storey above it, or the roof.
  function stageShown(){
    if(!staging)return;
    const floor=floors.value==='all'?null:Number(floors.value),top=storeyLevels.length?Math.max(...storeyLevels):null;
    staging.group.visible=stagingOn;furnitureNote.hidden=!stagingOn;
    for(const storey of staging.group.children)storey.visible=floor===null||storey.userData.floor==='F'+floor;
    for(const mesh of stagingCeilings){
      const level=Number(String(mesh.parent?.userData.floor||'').slice(1));
      mesh.visible=ceilingLayers.some(layer=>layer.visible&&layer.userData.level===level)||(floor===null&&(level<top||telemetry.presentation.roofShown===true));
    }
    renderer.shadowMap.needsUpdate=true;
  }
  // The furniture shown, as the interior view and the album keep clear of it ({level,box}).
  function stagedObstacles(){return staging&&stagingOn?stagingRows:[];}
  // The first staged part shown along a ray (a hidden storey, a pool of light off, are not).
  function stagedHit(caster){
    if(!staging||!staging.group.visible)return null;
    return caster.intersectObject(staging.group,true).find(row=>{for(let o=row.object;o;o=o.parent)if(o.visible===false)return false;return true;})||null;
  }
  function setVisibility(){
    const floor=floors.value==='all'?null:Number(floors.value);
    const roofVisible=roofOn&&!['aerial','cutaway'].includes(currentPreset);
    for(const mesh of meshes){const id=mesh.userData.acsViewerIdentity;mesh.visible=floor===null?(roofVisible||!roofLevels.has(id.level)):(id.level===null||id.level===floor||arriving.get(mesh)===floor);}wells.show(floor);
    for(const line of edgeLines.values()){const key=line.userData.level;line.visible=floor===null?(key==='all'||roofVisible||!roofLevels.has(Number(key))):(key==='all'||Number(key)===floor);}
    const cut=chosenBounds();clipPlane.constant=currentPreset==='cutaway'?cut.min.y+Math.min(1.5,cut.getSize(new THREE.Vector3()).y*.65):clipOff;renderer.shadowMap.needsUpdate=true;
    for(const item of detailObjects)item.object.visible=(item.group==='roof'?roofVisible:detailOn)&&(floor===null||item.level===null||item.level===floor);
    figures.visible=detailOn&&floor===null&&!['detail','interior'].includes(currentPreset);
    telemetry.presentation.assumedRoofShown=detailObjects.some(item=>item.group==='roof'&&item.object.visible);
    telemetry.presentation.visibleRoofMeshCount=meshes.filter(mesh=>mesh.visible&&roofLevels.has(mesh.userData.acsViewerIdentity.level)).length;
    telemetry.presentation.roofShown=telemetry.presentation.assumedRoofShown||telemetry.presentation.visibleRoofMeshCount>0;
    if(!roofNote.hidden)roofNote.textContent=telemetry.presentation.assumedRoofShown?'سطح افتراضي للعرض فقط':'السطح غير موجود في الملف المعتمد';
    if(selectionBox)selectionBox.visible=selected?.visible!==false;
  }
  function preset(name,smooth=true){
    if(walker)stopWalk(null);if(!VIEW_LABELS[name])name='exterior';
    currentPreset=name;setVisibility();dress();for(const [key,button]of Object.entries(buttons))button.setAttribute('aria-pressed',String(key===name));
    const box=chosenBounds().clone();if(name==='cutaway')box.max.y=Math.min(box.max.y,clipPlane.constant);
    // Include the measured frontage and gates in the first exterior view.
    // A blank plot alone should not shrink the building on a phone.
    const showSite=name==='aerial'||name==='exterior'&&siteRows.some(row=>row.feature);
    if(showSite&&floors.value==='all'&&!siteBox.isEmpty())box.union(siteBox);
    framedBounds=box.clone();
    lamp.intensity=0;
    const fov=name==='interior'?64:43;if(camera.fov!==fov){camera.fov=fov;camera.updateProjectionMatrix();}
    const along=(a,b,d)=>new THREE.Vector3().addScaledVector(front,a).addScaledVector(side,b).addScaledVector(up,d).normalize();
    let {position,target}=frameBounds(box,along(1,.82,.5),camera.fov,camera.aspect);
    if(name==='aerial')({position,target}=frameBounds(box,along(.03,0,1),camera.fov,camera.aspect));
    if(name==='cutaway')({position,target}=frameBounds(box,along(.62,.45,1),camera.fov,camera.aspect));
    if(name==='street'){
      // Fit the actual envelope from standing eye height on the entrance side. Final audit
      // FA-8: a level look at eye height left half the frame ground; the camera stays at
      // eye height and looks up enough to hold the whole facade, roof included.
      ({position,target}=eyeLevelFrame(box,along(1,.42,0),camera.fov,camera.aspect,box.min.y+1.65,1.12));
      // On the far sidewalk of the street it looks from, when the building is still whole from there.
      const eye=street?sidewalkEye(street.layout,position,target,siteTop):null;if(eye)position=eye;
    }
    if(name==='interior'){
      const room=chosenRoom();if(!room){showInfo('لم يُحدّد الملف فراغًا صالحًا لكاميرا داخلية.','اختر عنصرًا أو استخدم القص.');return;}
      framedBounds=null;const r=room.box.clone();r.max.y=interiorTop(r.min.y,r.max.y,levels.get(room.identity.level)?.max.y);const rs=r.getSize(new THREE.Vector3());target=r.getCenter(new THREE.Vector3());target.y=r.min.y+Math.min(1.45,Math.max(.2,rs.y*.5));
      const eye=r.min.y+Math.min(1.6,Math.max(.25,rs.y*.6)),inside=obstacles.concat(stagedObstacles()).filter(row=>row.level===room.identity.level&&row.box.intersectsBox(r));
      let best=null;
      for(const [fx,fz]of [[.16,.16],[.84,.16],[.16,.84],[.84,.84],[.5,.16],[.5,.84],[.16,.5],[.84,.5]]){
        const spot=new THREE.Vector3(r.min.x+rs.x*fx,eye,r.min.z+rs.z*fz),clear=inside.reduce((nearest,row)=>Math.min(nearest,row.box.distanceToPoint(spot)),Infinity);
        if(!best||clear>best.clear+.05)best={spot,clear,fx,fz};
      }
      position=best.spot;target.x=r.min.x+rs.x*(1-best.fx*.6-.2);target.z=r.min.z+rs.z*(1-best.fz*.6-.2);
      // On a phone the card is one line and goes by itself after a few seconds (the
      // stairs note stays in «حدود العرض»): the room keeps the screen.
      const card=showInfo('كاميرا داخل '+roomTitle(room.identity.level,room.identity.room),phone?null:'حركة حرة؛ اتصال الدرج والممرات غير متحقق هنا.');
      // The seconds count from the second frame drawn with it: a slow first render on a
      // weak phone does not spend them before the card is seen.
      clearTimeout(cardTimer);cardTimer=0;
      if(phone){const shownAt=++cardShown;requestAnimationFrame(()=>requestAnimationFrame(()=>{if(disposed||shownAt!==cardShown)return;
        cardTimer=setTimeout(()=>{if(!disposed&&!selected&&card&&card===inspector&&inspector.textContent.startsWith('كاميرا داخل'))showInfo(null);},4000);}));}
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
  function onSide(mesh,dir){const box=new THREE.Box3().setFromObject(mesh),probe=dir.x?(dir.x>0?envelope.max.x-box.max.x:box.min.x-envelope.min.x):(dir.z>0?envelope.max.z-box.max.z:box.min.z-envelope.min.z);return Math.abs(probe)<.65;}
  function onFront(mesh){const box=new THREE.Box3().setFromObject(mesh),probe=front.x?(front.x>0?envelope.max.x-box.max.x:box.min.x-envelope.min.x):(front.z>0?envelope.max.z-box.max.z:box.min.z-envelope.min.z);return Math.abs(probe)<.65;}
  // The outline of the choice: an element's parts, or a room's box while its card is open.
  function mark(box){
    if(selectionBox){scene.remove(selectionBox);selectionBox.geometry.dispose();selectionBox.material.dispose();selectionBox=null;}
    if(!box)return;
    selectionBox=new THREE.Box3Helper(box,0x078bba);selectionBox.material.depthTest=false;selectionBox.material.toneMapped=true;selectionBox.material.transparent=true;selectionBox.userData.presentationOnly=true;selectionBox.renderOrder=10;scene.add(selectionBox);
  }
  function select(object,draw=true){
    mark(null);roomCard.hide();roomChoice=null;
    selected=object;
    const bound=object?.userData.acsApprovedObjectSource;
    if(current())options.onSelectObject?.(bound?{revision_id:revisionId,model_hash:marker.model_hash,...bound,source:{...bound.source}}:null);
    if(!object){showInfo(null);if(draw)render();return;}
    telemetry.detailGroupSize=detailMeshes(object).length;mark(detailBounds(object));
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
  const ray=new THREE.Raycaster(),pointer=new THREE.Vector2();
  const pointerDown=()=>{stopTour();stopMotion();};
  // The approved rooms of a storey, from the review packet: each space's rectangle and name.
  const packetRooms=level=>(options.projections?.find(p=>p?.level_index===level)?.primitives||[])
    .filter(p=>p?.source?.kind==='space'&&typeof p.source.room_id==='string'&&Array.isArray(p.rect_xz_m)&&p.rect_xz_m.length===4&&p.rect_xz_m.every(Number.isFinite)&&p.rect_xz_m[2]>0&&p.rect_xz_m[3]>0)
    .map(p=>({x:p.rect_xz_m[0],z:p.rect_xz_m[1],w:p.rect_xz_m[2],d:p.rect_xz_m[3],room:p.source.room_id,template:p.source.template,label:p.label}));
  // The card's facts: the size clear between the wall faces the server gives (options.roomSizes,
  // "template/room_id" → [clear w, clear d, area]; options.roomShapes, the area of a room with bays
  // or cut corners on its own outline), else measured on the room's rectangle.
  const roomFacts=(level,row)=>{
    const clear=options.roomSizes?.[row.template+'/'+row.room],known=Array.isArray(clear)&&[clear[0],clear[1]].every(v=>Number.isFinite(v)&&v>0);
    return {name:row.label||roomTitle(level,row.room),floor:levelTitle(level),level,room:row.room,...roomCardLines(row.w,row.d,known?[clear[0],clear[1]]:null,options.roomShapes?.[row.template+'/'+row.room]?.total)};
  };
  function chooseRoom(object,level,row){
    select(object,false);inspector.hidden=true;roomChoice=level+'|'+row.room;
    const lv=levels.get(level);
    mark(roomBounds.get(roomChoice)?.box.clone()||(lv?new THREE.Box3(new THREE.Vector3(row.x,lv.min.y,row.z),new THREE.Vector3(row.x+row.w,lv.max.y,row.z+row.d)):null));
    roomCard.show(roomFacts(level,row),{label:'تفاصيل هندسية',run:()=>select(object)});
    const live=document.getElementById('acsLiveRegion');if(live)live.textContent='اخترت '+roomCard.shown.name+' في '+roomCard.shown.floor+': '+roomCard.shown.area+'.';
    render();
  }
  // A view or a walk lets the room card go: the element's card comes back for what was tapped.
  function dropRoomCard(){if(!roomCard.shown)return;roomCard.hide();if(selected){mark(detailBounds(selected));inspector.hidden=!inspector.childElementCount;}}
  // A tap (ui/tap-gesture.mjs, the visitor's rule: one pointer, little travel, a short press):
  // on a room of a storey, that room's card; on an object the owner can change, the site or a
  // roof, its own card as before; on nothing, nothing chosen.
  function tapAt(event){
    if(walker||disposed||lost||tools?.tap(event))return;   // a measure in the model's tools takes the tap
    const rect=canvas.getBoundingClientRect();pointer.set((event.clientX-rect.left)/rect.width*2-1,-(event.clientY-rect.top)/rect.height*2+1);ray.setFromCamera(pointer,camera);
    const hit=ray.intersectObjects(meshes.filter(mesh=>mesh.visible),false).find(item=>clipPlanes.every(plane=>plane.distanceToPoint(item.point)>=0));
    if(!hit){select(null);return;}
    const object=hit.object,identity=object.userData.acsViewerIdentity;
    if(!object.userData.acsApprovedObjectSource&&identity.kind!=='SITE'&&identity.level!==null&&!roofLevels.has(identity.level)){
      const rooms=packetRooms(identity.level),dir=ray.ray.direction,flat=Math.hypot(dir.x,dir.z);
      const row=roomAtTap(rooms,hit.point,flat>1e-6?[-dir.x/flat,-dir.z/flat]:[0,0])||rooms.find(r=>r.room===identity.room);
      if(row){chooseRoom(object,identity.level,row);return;}
    }
    select(object);
  }
  const taps=createTapTracker(canvas,{onTap:tapAt});
  const keydown=event=>{
    if(walker)return;   // walking reads the keys itself
    if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','+','=','-','Home'].includes(event.key))return;event.preventDefault();stopTour();stopMotion();
    if(event.key==='Home'){preset('exterior');return;}
    const offset=camera.position.clone().sub(controls.target),spherical=new THREE.Spherical().setFromVector3(offset);
    if(event.key==='ArrowLeft')spherical.theta+=.12;if(event.key==='ArrowRight')spherical.theta-=.12;
    if(event.key==='ArrowUp')spherical.phi=Math.max(.03,spherical.phi-.1);if(event.key==='ArrowDown')spherical.phi=Math.min(Math.PI-.03,spherical.phi+.1);
    if(event.key==='+'||event.key==='=')spherical.radius=Math.max(.05,spherical.radius*.85);if(event.key==='-')spherical.radius=Math.min(extent*8,spherical.radius/ .85);
    camera.position.copy(controls.target).add(new THREE.Vector3().setFromSpherical(spherical));updateControls();motion.request();
  };
  const resize=()=>{if(disposed||lost)return;const w=stage.clientWidth,h=stage.clientHeight;if(!w||!h)return;camera.aspect=w/h;camera.updateProjectionMatrix();renderer.setSize(w,h,false);render();};
  const visibility=()=>{if(document.hidden){refiner.pause();stopTour();stopMotion();motion.cancel();}else resize();};
  // Quality is a device tier: resolution, shadow map size and AO change; the
  // approved meshes do not.
  function applyQuality(name){
    tier=tierFor(name);quality=qualityOf(tier);telemetry.quality=quality.name;
    renderer.setPixelRatio(Math.min(globalThis.devicePixelRatio||1,quality.pixelRatio));applySun(sunHour,false);
    renderer.shadowMap.needsUpdate=true;qualityButton.textContent='الجودة: '+quality.name;useAO(tier.ao);refineText();
    Object.assign(telemetry.presentation.realism,{tier:tier.name,reason:tier.reason,shadowMap:quality.shadow});resize();
  }
  let aoRequest=0;
  function useAO(on){
    const request=++aoRequest;
    if(!on){ao?.dispose();ao=null;telemetry.presentation.realism.ao=false;return;}
    if(ao)return;
    // While walking the orbit's centre is far behind: its distance would push the AO's near plane
    // into a wall a step ahead (L3-9). A walk keeps the camera's own near plane.
    createAmbientOcclusion(renderer,scene,camera,{clippingPlanes:clipPlanes,transparent:mesh=>mesh.material?.transparent===true,focus:()=>walker?0:camera.position.distanceTo(controls.target)})
      .then(pass=>{if(disposed||request!==aoRequest){pass.dispose();return;}ao=pass;telemetry.presentation.realism.ao=true;render();}).catch(()=>{});
  }
  const observer=new ResizeObserver(resize);controls.addEventListener('change',controlsChanged);
  canvas.addEventListener('pointerdown',pointerDown);canvas.addEventListener('keydown',keydown);document.addEventListener('visibilitychange',visibility);
  for(const [name,button]of Object.entries(buttons))button.addEventListener('click',()=>{stopTour();dropRoomCard();preset(name);});
  tourButton.addEventListener('click',()=>{if(tour)stopTour();else startTour();});
  detailButton.addEventListener('click',()=>{detailOn=!detailOn;detailButton.setAttribute('aria-pressed',String(detailOn));setVisibility();dress();render();});
  roofButton.addEventListener('click',()=>{roofOn=!roofOn;roofButton.setAttribute('aria-pressed',String(roofOn));setVisibility();dress();render();});
  // Dragging moves the sun and its shadows; the sky's glow follows on release.
  sunRange.addEventListener('input',()=>{study=null;tools?.endStudy();applySun(sunRange.value,false);telemetry.presentation.sunHour=sunHour;renderer.shadowMap.needsUpdate=true;render();});
  sunRange.addEventListener('change',()=>{applySun(sunRange.value,true);render();});
  // «أدوات المجسّم» (model-tools.mjs), under the view's buttons, when the workspace asks for them.
  // A hidden layer moves its edges, its openings' details and its furniture shadows with it.
  if(options.tools){
    tools=attachModelTools({...options.tools,host:container,scene,camera,canvas,parts:meshes,kindOf:mesh=>mesh.userData.acsViewerIdentity.kind,bounds:built,clipPlanes,
      pick:caster=>caster.intersectObjects(meshes.filter(mesh=>mesh.visible),false).find(item=>clipPlanes.every(plane=>plane.distanceToPoint(item.point)>=0))||null,
      linked:hidden=>{
        for(const line of edgeLines.values())line.layers.set(hidden.size?31:0);
        for(const item of detailObjects)item.object.layers.set((item.group==='contact'?hidden.has('FURN'):item.group==='roof'?hidden.has('ROOF'):hidden.has('DOOR')||hidden.has('WINDOW'))?31:0);
      },
      changed:()=>{renderer.shadowMap.needsUpdate=true;render();},light:sun,northDeg:Number.isFinite(options.planNorthDeg)?options.planNorthDeg:0,
      sun:(direction,skyToo)=>{study=direction;applySun(sunHour,skyToo);renderer.shadowMap.needsUpdate=true;render();},
      selection:()=>{
        if(roomCard.shown)return {floor:roomCard.shown.floor,room:roomCard.shown.name};
        const identity=selected?.userData?.acsViewerIdentity,site=selected?.userData?.acsSiteFeature;if(!identity)return null;
        return {what:KIND_LABELS[identity.kind]||'عنصر',floor:site?null:levelTitle(identity.level),room:site?siteFeatureTitle(site):roomTitle(identity.level,identity.room)};
      },
      storeys:()=>storeyLevels.filter(level=>level!==null).sort((x,y)=>x-y).map(level=>({title:levelTitle(level),rooms:packetRooms(level).map(row=>roomFacts(level,row))}))});
    toolbar.after(tools.element);
  }
  floors.addEventListener('change',()=>{select(null,false);preset(currentPreset);});
  landscapeButton.addEventListener('click',()=>{landscapeOn=!landscapeOn;landscapeButton.setAttribute('aria-pressed',String(landscapeOn));dress();renderer.shadowMap.needsUpdate=true;render();});
  walkButton.addEventListener('click',()=>{if(walker)stopWalk();else startWalk();});reset.addEventListener('click',()=>{stopTour();floors.value='all';select(null,false);preset('exterior');});qualityButton.addEventListener('click',()=>applyQuality(TIER_ORDER[(TIER_ORDER.indexOf(tier.name)+1)%TIER_ORDER.length]));
  wallMode.addEventListener('change',()=>{
    const assumed=wallMode.value==='assumed';
    surfaces.setGroup('walls',assumed);finishNote.textContent=assumed?'تشطيب جدران افتراضي':'ألوان الملف المصدر';
    telemetry.presentation.wallFinish=wallMode.value;render();
  });
  finishButton.addEventListener('click',()=>{
    const on=finishButton.getAttribute('aria-pressed')!=='true';
    for(const [mesh,keepColor] of floorSlabs)surfaces.assign(mesh,on?'ceramic_tile':'concrete_polished',{group:'floors',keepColor});
    if(realOn)roomSurfaces?.refresh();
    finishButton.setAttribute('aria-pressed',String(on));telemetry.presentation.floorFinishShown=on;telemetry.presentation.realism.kinds={...surfaces.kinds};render();
  });
  realButton.addEventListener('click',()=>{
    realOn=!realOn;for(const group of ['site','floors','other'])surfaces.setGroup(group,realOn);edgeOpacity(realOn);
    if(realOn)roomSurfaces?.refresh();else roomSurfaces?.dispose();
    realButton.setAttribute('aria-pressed',String(realOn));telemetry.presentation.realism.materials=realOn;renderer.shadowMap.needsUpdate=true;render();
  });
  gridButton.addEventListener('click',()=>{
    gridOn=!gridOn;gridMinor.visible=gridMajorLines.visible=gridOn;gridButton.setAttribute('aria-pressed',String(gridOn));telemetry.presentation.realism.grid=gridOn;hintText();render();
  });
  still=createStill({renderer,scene,camera,host:stage,sun,bounds:lightBounds,tier,lights:[hemisphere,fill],hide:()=>[landscape.blobs,...contactLayers],fileName:options.stillName||exportFileName({format:'png'}),
    onStart:()=>{refiner.pause();stopWalk(null);stopTour();stopMotion();motion.cancel();controls.enabled=false;labelLayer.hidden=true;light();telemetry.presentation.realism.still='rendering';},
    onEnd:state=>{controls.enabled=true;telemetry.presentation.realism.still=state;applySun(sunHour,false);renderer.shadowMap.needsUpdate=true;render();}});
  stillButton.addEventListener('click',()=>{if(!still.active)still.start(options.still);});
  labelButton.addEventListener('click',()=>{labelsOn=!labelsOn;labelButton.setAttribute('aria-pressed',String(labelsOn));render();});
  furnitureButton.addEventListener('click',()=>{stagingOn=!stagingOn;furnitureButton.setAttribute('aria-pressed',String(stagingOn));stageShown();render();});
  function dispose(){
    if(disposed)return;disposed=true;tools?.dispose();clearTimeout(cardTimer);stopWalk(null);stopTour();stopMotion();motion.cancel();refiner.dispose();unbindRefine();landscape.dispose();street?.dispose();staging?.dispose();staging=null;contactLayers.forEach(layer=>layer.userData.dispose());ceilingLayers[0]?.material.dispose();preview.dispose();observer.disconnect();controls.dispose();document.removeEventListener('visibilitychange',visibility);
    if(current())options.onSelectObject?.(null);
    canvas.removeEventListener('pointerdown',pointerDown);taps.destroy();roomCard.dispose();canvas.removeEventListener('keydown',keydown);canvas.removeEventListener('webglcontextlost',contextLost);canvas.removeEventListener('webglcontextrestored',contextRestored);
    roomSurfaces?.dispose();
    still?.dispose();ao?.dispose();ao=null;surfaces.dispose();releaseObject(scene);Object.values(detailMaterials).forEach(material=>material.dispose());unitBox.dispose();sky.dispose();scene.background=null;scene.environment=null;sun.shadow.map?.dispose();renderer.renderLists.dispose();renderer.dispose();renderer.forceContextLoss();shell.remove();if(container.acsViewer===telemetry){delete container.acsViewer;delete container.acsStill;}
  }
  const contextLost=event=>{event.preventDefault();lost=true;stopMotion();dispose();options.onFailure?.('توقف عرض المجسّم على هذا الجهاز. المخطط ثنائي الأبعاد متاح؛ اضغط «إعادة محاولة عرض المجسّم» لاستعادة العرض.');};
  const contextRestored=()=>{lost=false;resize();};canvas.addEventListener('webglcontextlost',contextLost);canvas.addEventListener('webglcontextrestored',contextRestored);
  if(!current()){dispose();return()=>{};}
  container.replaceChildren(shell);observer.observe(stage);resize();preset('exterior',false);useAO(tier.ao);
  if(dressed){
    landscape.group.visible=true;const compiled=renderer.compileAsync&&renderer.extensions?.has?.('KHR_parallel_shader_compile')?renderer.compileAsync(landscape.group,camera,scene):Promise.resolve();landscape.group.visible=false;
    compiled.catch(()=>{}).then(()=>requestAnimationFrame(()=>{if(disposed||lost)return;landscapeReady=true;dress();renderer.shadowMap.needsUpdate=true;render();}));
  }
  // The rooms' furniture after the model's first frames, when the browser is idle: the version's
  // own model is asked for only now (options.loadBuilding); none, or a fault, and no furniture.
  if(typeof options.loadBuilding==='function')requestAnimationFrame(()=>requestAnimationFrame(()=>{
    if(disposed||lost||!current())return;
    Promise.resolve().then(()=>options.loadBuilding()).then(building=>{
      if(!building||typeof building!=='object'||disposed||lost||!current())return;
      // Only the model loaded for this exact revision can identify a
      // pool drawn as a room. A name in an unrelated plan cannot.
      roomSurfaces=showRoomSurfaces(building,meshes);
      if(roomSurfaces){
        const {pools,decks}=roomSurfaces;
        telemetry.presentation.roomSurfaces={pools,decks};
        if(realOn)render();else roomSurfaces.dispose();
      }
      // Called with the model only: an idle callback is handed an IdleDeadline, which is not a set of pieces.
      if(typeof globalThis.requestIdleCallback==='function')globalThis.requestIdleCallback(()=>furnishRooms(building),{timeout:1200});else setTimeout(()=>furnishRooms(building),160);
    },()=>{});
  }));
  // This is telemetry, not an FPS/GPU-completion benchmark. First software frames
  // can be slow; the user can choose economy without dropping canonical meshes.
  telemetry.inspect=()=>({...telemetry,inspect:undefined,roomCard:roomCard.shown?{...roomCard.shown}:null,
    staging:staging?{on:stagingOn,shown:staging.group.visible,items:staging.stats.items,pieces:staging.stats.pieces||0,meshes:staging.stats.meshes,triangles:staging.stats.triangles,builtMs:stagingMs,
      illustrative:Boolean(staging.illustrative),rooms:stagingSet?.rooms.length||0,colliders:stagingPieces.length,button:!furnitureButton.hidden,pressed:furnitureButton.getAttribute('aria-pressed')==='true',note:furnitureNote.hidden?null:furnitureNote.textContent,
      storeys:staging.group.children.map(storey=>({floor:storey.userData.floor,shown:storey.visible})),ceilingItems:stagingCeilings.length,ceilingShown:stagingCeilings.filter(mesh=>mesh.visible).length,
      boxes:stagingPieces.map(c=>({kind:c.kind,floor:c.floor,box:[c.minX,c.minY,c.minZ,c.maxX,c.maxY,c.maxZ].map(v=>Math.round(v*1000)/1000)}))}:null,
    lightFixture:lights.length?(material=>({count:lights.length,color:'#'+material.color.getHexString(),emissive:'#'+(material.emissive?.getHexString()||'000000'),glow:material.emissiveIntensity??0,realism:material.userData.acsRealism||null,
      box:(box=>[box.min.toArray(),box.max.toArray()])(new THREE.Box3().setFromObject(lights[0])),level:lights[0].userData.acsViewerIdentity.level}))(lights[0].material):null,walk:walker?{active:true,...walker.inspect()}:{active:false},refine:refiner.inspect(),plants:{palms:plants.palms.map(p=>[p.x,p.z]),trees:plants.trees.map(p=>[p.x,p.z]),shrubs:plants.shrubs.map(p=>[p.x,p.z,p.size])},camera:camera.position.toArray(),target:controls.target.toArray(),visibleMeshCount:meshes.filter(mesh=>mesh.visible).length,view:currentPreset,framedBounds:framedBounds?{min:framedBounds.min.toArray(),max:framedBounds.max.toArray()}:null,aspect:camera.aspect,fov:camera.fov});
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
// What stops a walker in a designer model: its walls, glazing, fences and racks. Its
// stairs are walked up and down (their treads are floors), and stop a walker only at a
// riser too high to step or a flight overhead (DESIGNER_STAIR).
const DESIGNER_SOLID=new Set(['plaster','painted_wall','metal_cladding','stone','glass_tinted','glass_clear','steel_painted','rack_steel']);
const DESIGNER_STAIR=/stair|step|درج|سلم/i,DESIGNER_RAIL=/rail|guard|balustrade|درابزين/i;
// What a designer model's walker stands on: its floors, paving, decks, ground and roofs, and its stairs.
const DESIGNER_FLOOR=new Set(['concrete_polished','ceramic_tile','wood_deck','paving','asphalt','sand','desert','grass','coping','concrete_exposed','roof_membrane','roof_tiles']);
// The planted area of a designer's lawn meshes: their upward faces, grouped by
// height (a courtyard bed sits higher than a garden), each a garden in plan.
// A room's ceiling: matt white plaster. The open sky's image light (blurred over the
// whole sky for a matt surface) would tint it the sky's blue and read as no ceiling,
// so it takes none; a soft warm glow stands for the light bounced up from the floor.
function ceilingMaterial(){return new THREE.MeshStandardMaterial({color:0xefebe3,roughness:1,metalness:0,envMapIntensity:0,emissive:0xb8b0a2,emissiveIntensity:.9});}
// The upward faces of meshes in plan, grouped by height (5 cm): [{key,y,tris,rect,inside(x,z)}].
const inTriangle=(x,z,t)=>{const d1=(x-t[2])*(t[1]-t[3])-(t[0]-t[2])*(z-t[3]),d2=(x-t[4])*(t[3]-t[5])-(t[2]-t[4])*(z-t[5]),d3=(x-t[0])*(t[5]-t[1])-(t[4]-t[0])*(z-t[1]);
  return !((d1<-1e-9||d2<-1e-9||d3<-1e-9)&&(d1>1e-9||d2>1e-9||d3>1e-9));};
function upwardFaces(meshes,limit=6000){
  const groups=new Map(),a=new THREE.Vector3(),b=new THREE.Vector3(),c=new THREE.Vector3(),ab=new THREE.Vector3(),ac=new THREE.Vector3();
  for(const mesh of meshes){
    const position=mesh.geometry.attributes.position,index=mesh.geometry.index,count=index?index.count:position?.count;
    if(!position||count/3>limit)continue;
    for(let i=0;i+2<count;i+=3){
      a.fromBufferAttribute(position,index?index.getX(i):i).applyMatrix4(mesh.matrixWorld);b.fromBufferAttribute(position,index?index.getX(i+1):i+1).applyMatrix4(mesh.matrixWorld);c.fromBufferAttribute(position,index?index.getX(i+2):i+2).applyMatrix4(mesh.matrixWorld);
      const n=ab.subVectors(b,a).cross(ac.subVectors(c,a));if(n.y<=0||n.y<n.length()*.95)continue;
      const key=(mesh.name||'')+'|'+Math.round(a.y*20);
      if(!groups.has(key))groups.set(key,{key,name:mesh.name||'',y:-Infinity,tris:[],rect:[Infinity,Infinity,-Infinity,-Infinity]});
      const group=groups.get(key);group.y=Math.max(group.y,a.y,b.y,c.y);group.tris.push([a.x,a.z,b.x,b.z,c.x,c.z]);
      for(const p of [a,b,c]){group.rect[0]=Math.min(group.rect[0],p.x);group.rect[1]=Math.min(group.rect[1],p.z);group.rect[2]=Math.max(group.rect[2],p.x);group.rect[3]=Math.max(group.rect[3],p.z);}
    }
  }
  return [...groups.values()].map(group=>({...group,inside:(x,z)=>x>=group.rect[0]&&x<=group.rect[2]&&z>=group.rect[1]&&z<=group.rect[3]&&group.tris.some(t=>inTriangle(x,z,t))}));
}
// The planted area of a designer's lawn meshes: their upward faces, grouped by
// height (a courtyard bed sits higher than a garden), each a garden in plan.
export function designerGardens(lawns,limit=6000){
  return upwardFaces(lawns,limit).map(group=>({id:(group.name||'lawn')+'|'+group.key.split('|').pop(),rect:group.rect,y:group.y,inside:group.inside}));
}
// Plan triangles ([x0,z0,x1,z1,x2,z2] each) less a rectangle [x0,z0,x1,z1]: each triangle
// clipped to the four regions around the rectangle (left, right, before, behind).
export function trianglesMinus(tris,[rx0,rz0,rx1,rz1]){
  const clip=(poly,a,b,c)=>{const out=[];for(let i=0;i<poly.length;i++){const p=poly[i],q=poly[(i+1)%poly.length],fp=a*p[0]+b*p[1]-c,fq=a*q[0]+b*q[1]-c;
    if(fp<=0)out.push(p);if((fp<0&&fq>0)||(fp>0&&fq<0)){const t=fp/(fp-fq);out.push([p[0]+(q[0]-p[0])*t,p[1]+(q[1]-p[1])*t]);}}return out;};
  const regions=[[[1,0,rx0]],[[-1,0,-rx1]],[[-1,0,-rx0],[1,0,rx1],[0,1,rz0]],[[-1,0,-rx0],[1,0,rx1],[0,-1,-rz1]]],out=[];
  for(const t of tris){
    const x0=Math.min(t[0],t[2],t[4]),x1=Math.max(t[0],t[2],t[4]),z0=Math.min(t[1],t[3],t[5]),z1=Math.max(t[1],t[3],t[5]);
    if(x1<=rx0||x0>=rx1||z1<=rz0||z0>=rz1){out.push(t);continue;}
    for(const region of regions){
      let poly=[[t[0],t[1]],[t[2],t[3]],[t[4],t[5]]];
      for(const [a,b,c] of region){poly=clip(poly,a,b,c);if(poly.length<3)break;}
      for(let i=1;i+1<poly.length;i++){const tri=[...poly[0],...poly[i],...poly[i+1]];if(Math.abs((tri[2]-tri[0])*(tri[5]-tri[1])-(tri[4]-tri[0])*(tri[3]-tri[1]))>1e-6)out.push(tri);}
    }
  }
  return out;
}
// A plain ceiling over each storey's floors (their upward faces lifted to the storey's
// top, facing down): over the rooms, never over a courtyard. levels: the storeys
// found by name ({floor,box}); without any, the floors' own heights make the storeys.
// stairs: the stairs' boxes. A ceiling is open over a stair rising through it (the stair
// and the floor above are seen up the stairwell) and closed over one arriving from below.
export function designerCeilings(floors,levels,bounds,stairs=[]){
  const faces=upwardFaces(floors).sort((p,q)=>p.y-q.y),out=[];
  const storeys=levels.length?levels.map(level=>({floor:level.floor,top:level.box.max.y,box:level.box})):
    faces.reduce((list,face)=>{if(!list.length||face.y-list[list.length-1].floor>.6)list.push({floor:face.y,top:null,box:null});return list;},[])
      .map((storey,i,list)=>({...storey,top:i+1<list.length?list[i+1].floor:Math.min(bounds.max.y,storey.floor+4.5)}));
  for(const storey of storeys){
    if(!(storey.top-storey.floor>1.8))continue;
    let tris=faces.filter(face=>face.y>=storey.floor-.25&&face.y<storey.floor+1.2).flatMap(face=>face.tris)
      .filter(t=>!storey.box||((t[0]+t[2]+t[4])/3>=storey.box.min.x-.01&&(t[0]+t[2]+t[4])/3<=storey.box.max.x+.01&&(t[1]+t[3]+t[5])/3>=storey.box.min.z-.01&&(t[1]+t[3]+t[5])/3<=storey.box.max.z+.01));
    if(!tris.length&&storey.box){const b=storey.box;tris=[[b.min.x,b.min.z,b.min.x,b.max.z,b.max.x,b.max.z],[b.min.x,b.min.z,b.max.x,b.max.z,b.max.x,b.min.z]];}
    if(!tris.length)continue;
    const y=storey.top-.03,positions=[],footprint=tris;
    for(const b of stairs)if(b.max.y>y-.6&&b.min.y<y-.6)tris=trianglesMinus(tris,[b.min.x,b.min.z,b.max.x,b.max.z]);
    for(const b of stairs)if(b.min.y<storey.floor-1&&Math.abs(b.max.y-storey.floor)<.6)tris=tris.concat([[b.min.x,b.min.z,b.min.x,b.max.z,b.max.x,b.max.z],[b.min.x,b.min.z,b.max.x,b.max.z,b.max.x,b.min.z]]);
    if(!tris.length)continue;
    // Reversed winding: the face looks down, into the room.
    for(const t of tris)positions.push(t[0],y,t[1],t[4],y,t[5],t[2],y,t[3]);
    // Shown while the camera is over the storey's floors (in its stairwell too).
    const rect=[Math.min(...footprint.flatMap(t=>[t[0],t[2],t[4]])),Math.min(...footprint.flatMap(t=>[t[1],t[3],t[5]])),Math.max(...footprint.flatMap(t=>[t[0],t[2],t[4]])),Math.max(...footprint.flatMap(t=>[t[1],t[3],t[5]]))];
    out.push({floor:storey.floor,top:storey.top,positions,inside:(x,z)=>x>=rect[0]&&x<=rect[2]&&z>=rect[1]&&z<=rect[3]&&footprint.some(t=>inTriangle(x,z,t))});
  }
  return out;
}
// A stair's treads and landings in plan: its upward faces, each height's faces joined
// where they touch ([{y,rect:[x0,z0,x1,z1]}]).
function treadPieces(stairs){
  const pieces=[];
  for(const group of upwardFaces(stairs,20000)){
    const rects=group.tris.map(t=>[Math.min(t[0],t[2],t[4]),Math.min(t[1],t[3],t[5]),Math.max(t[0],t[2],t[4]),Math.max(t[1],t[3],t[5])]);
    for(let joined=true;joined;){joined=false;
      for(let i=0;i<rects.length&&!joined;i++)for(let j=i+1;j<rects.length;j++){const a=rects[i],b=rects[j];
        if(a[0]<=b[2]+.01&&b[0]<=a[2]+.01&&a[1]<=b[3]+.01&&b[1]<=a[3]+.01){rects[i]=[Math.min(a[0],b[0]),Math.min(a[1],b[1]),Math.max(a[2],b[2]),Math.max(a[3],b[3])];rects.splice(j,1);joined=true;break;}}}
    for(const rect of rects)pieces.push({y:group.y,rect});
  }
  return pieces;
}
// Owner 2026-12-10, touring a designer's villa (IMG_7902): «في الدرج طلعت بالتجول ما اقدر
// ادخل الدور الاول مافيه مسار». The drawing kit (acs_designer_draw before its version 2)
// opened the whole stair room in the slab above, so the top tread stood 1.26 m short of the
// slab's edge and the walk stopped there. For a model saved so, the floor the stair arrives
// on (presentation only): where, past a top tread (no tread a riser above it), the floor one
// riser up begins further than a stride away, a plate at that floor's height from the tread
// to it, and across the stairwell to its walls (or that floor), never over a flight still
// high. pieces: treadPieces; floorAt(x,z,from): the first floor below `from` ({y}, or null);
// wallAt(x0,z0,x1,z1,y): a wall between two points at height y. The plates: [{y,rect,floor}].
export function stairArrivals(pieces,floorAt,wallAt,{step=.02,reach=3,stride=.45}={}){
  const touch=(p,q)=>Math.max(p.rect[0]-q.rect[2],q.rect[0]-p.rect[2],p.rect[1]-q.rect[3],q.rect[1]-p.rect[3])<.05;
  const riser=(p,q)=>q.y-p.y>.05&&q.y-p.y<STAIR_STEP,plates=[];
  for(const top of pieces){
    if(pieces.some(q=>riser(top,q)&&touch(top,q)))continue;
    const below=pieces.find(q=>riser(q,top)&&touch(q,top));if(!below)continue;
    const [x0,z0,x1,z1]=top.rect,c=[(x0+x1)/2,(z0+z1)/2],b=[(below.rect[0]+below.rect[2])/2,(below.rect[1]+below.rect[3])/2];
    // u runs along the climb, v across it.
    const alongX=Math.abs(c[0]-b[0])>=Math.abs(c[1]-b[1]),sign=Math.sign(alongX?c[0]-b[0]:c[1]-b[1])||1,xz=(u,v)=>alongX?[u,v]:[v,u];
    const edge=alongX?(sign>0?x1:x0):(sign>0?z1:z0),[v0,v1]=alongX?[z0,z1]:[x0,x1],v=(v0+v1)/2,from=top.y+1;
    const level=f=>Boolean(f)&&f.y>top.y+.05&&f.y<top.y+STAIR_STEP;
    let floor=null,length=0;
    for(let s=step;s<=reach+1e-9;s+=step){
      const f=floorAt(...xz(edge+sign*s,v),from);
      if(level(f)){floor=f;length=s-step;break;}
      if(wallAt(...xz(edge+sign*(s-step),v),...xz(edge+sign*s,v),from))break;
    }
    if(!floor||length<stride)continue;      // it arrives on a floor (a narrow gap is stepped over: footing)
    const mid=edge+sign*length/2,high=(x,z)=>pieces.some(q=>q.y>top.y-1.2&&x>=q.rect[0]&&x<=q.rect[2]&&z>=q.rect[1]&&z<=q.rect[3]);
    const side=(start,dir)=>{
      for(let s=step;s<=reach+1e-9;s+=step){
        const at=xz(mid,start+dir*s);
        if(level(floorAt(...at,from))||high(...at)||wallAt(...xz(mid,start+dir*(s-step)),...at,from))return start+dir*(s-step);
      }
      return start;
    };
    const [ax,az]=xz(Math.min(edge,edge+sign*length),side(v0,-1)),[bx,bz]=xz(Math.max(edge,edge+sign*length),side(v1,1));
    plates.push({y:floor.y,rect:[Math.min(ax,bx),Math.min(az,bz),Math.max(ax,bx),Math.max(az,bz)],floor});
  }
  return plates;
}
// stairArrivals' plates as meshes of the floor they meet (its delivered material and finish,
// beside it in its storey's node, so a storey shown or hidden takes them along).
function layStairArrivals(root,stairs,floors,solid,looks,surfaces){
  if(!stairs.length||!floors.length)return [];
  const ray=new THREE.Raycaster(),from=new THREE.Vector3(),dir=new THREE.Vector3(),down=new THREE.Vector3(0,-1,0),normal=new THREE.Vector3();
  const floorAt=(x,z,y)=>{from.set(x,y,z);ray.set(from,down);ray.far=80;
    for(const hit of ray.intersectObjects(floors,false))if(hit.face&&normal.copy(hit.face.normal).transformDirection(hit.object.matrixWorld).y>.5)return {y:hit.point.y,object:hit.object};
    return null;};
  const wallAt=(x0,z0,x1,z1,y)=>{const d=Math.hypot(x1-x0,z1-z0);if(!solid.length||d<1e-9)return false;
    from.set(x0,y,z0);dir.set((x1-x0)/d,0,(z1-z0)/d);ray.set(from,dir);ray.far=d;return ray.intersectObjects(solid,false).length>0;};
  const out=[];
  for(const plate of stairArrivals(treadPieces(stairs),floorAt,wallAt)){
    const slab=plate.floor.object,look=looks.get(slab),[x0,z0,x1,z1]=plate.rect;
    let parent=slab.parent||root;parent.updateWorldMatrix(true,false);
    const e=parent.matrixWorld.elements;
    if([e[0]-1,e[1],e[2],e[4],e[5]-1,e[6],e[8],e[9],e[10]-1].some(value=>Math.abs(value)>1e-6))parent=root;
    const mesh=new THREE.Mesh(new THREE.BoxGeometry(x1-x0,.15,z1-z0),look?.source||slab.material);
    mesh.position.copy(parent.worldToLocal(new THREE.Vector3((x0+x1)/2,plate.y-.075,(z0+z1)/2)));
    mesh.name=(slab.name||'floor')+'_arrival';mesh.castShadow=slab.castShadow;mesh.receiveShadow=slab.receiveShadow;
    mesh.userData.presentationOnly=true;mesh.userData.acsStairArrival=true;
    parent.add(mesh);mesh.updateMatrixWorld(true);
    if(look)surfaces.assign(mesh,look.kind,{keepColor:look.keepColor,group:'model'});
    out.push(mesh);
  }
  return out;
}
function dressDesignerModel(root,surfaces,presentation,bounds,clippingPlanes=null){
  const meshes=[];root.traverse(object=>{if(object.isMesh)meshes.push(object);});
  const names=object=>{const out=[];if(object.material&&!Array.isArray(object.material))out.push(object.material.name);for(let node=object;node&&node!==root;node=node.parent)out.push(node.name);return out;};
  const industrial=meshes.some(mesh=>names(mesh).some(name=>INDUSTRIAL.test(name||'')));
  const pools=[],grounds=[],solid=[],lawns=[],plain=new Set(),stairs=[],walkable=[],floorLook=new Map();
  for(const mesh of meshes){
    if(Array.isArray(mesh.material)||!mesh.material)continue;
    const box=new THREE.Box3().setFromObject(mesh),d=box.getSize(new THREE.Vector3());
    const flat=d.y<.6&&Math.max(d.x,d.z)>1,{kind,keepColor,reason}=classifyDesignerPart(names(mesh),{color:mesh.material.color,vertexColors:Boolean(mesh.geometry.attributes.color),flat,industrial,
      visualAppearance:mesh.material.userData});
    // A stair (by its name, whatever its finish) is walked on: never a wall.
    if(names(mesh).some(name=>DESIGNER_STAIR.test(name||''))&&!names(mesh).some(name=>DESIGNER_RAIL.test(name||''))){stairs.push(mesh);walkable.push(mesh);if(kind)surfaces.assign(mesh,kind,{keepColor,group:'model'});continue;}
    // A flat, wide part with no telling name (a slab the designer left unnamed) is a floor too.
    if(!kind&&reason==='unknown'&&flat)walkable.push(mesh);
    const source=mesh.material;
    if(!kind||!surfaces.assign(mesh,kind,{keepColor,group:'model'}))continue;
    if(DESIGNER_FLOOR.has(kind)){walkable.push(mesh);floorLook.set(mesh,{source,kind,keepColor});}
    if(kind==='water'&&d.x>1&&d.z>1&&d.x<80&&d.z<80)pools.push(box);
    if(['sand','asphalt','paving','grass'].includes(kind)&&d.y<.6)grounds.push(box.min.y);
    if(DESIGNER_SOLID.has(kind))solid.push(mesh);
    if(kind==='grass'&&d.y<.6)lawns.push(mesh);
    if(['sand','desert'].includes(kind))plain.add(mesh);
  }
  const arrivals=layStairArrivals(root,stairs,walkable.filter(mesh=>!stairs.includes(mesh)),solid,floorLook,surfaces);
  walkable.push(...arrivals);
  const coping=new THREE.MeshStandardMaterial({color:0xece5d6});
  for(const box of pools){
    const w=.3,y0=box.max.y-.02,y1=box.max.y+.1;
    for(const [x0,z0,x1,z1] of [[box.min.x-w,box.min.z-w,box.max.x+w,box.min.z],[box.min.x-w,box.max.z,box.max.x+w,box.max.z+w],[box.min.x-w,box.min.z,box.min.x,box.max.z],[box.max.x,box.min.z,box.max.x+w,box.max.z]]){
      const piece=new THREE.Mesh(new THREE.BoxGeometry(x1-x0,y1-y0,z1-z0),coping);piece.position.set((x0+x1)/2,(y0+y1)/2,(z0+z1)/2);
      piece.castShadow=piece.receiveShadow=true;piece.userData.acsCoping=true;piece.userData.presentationOnly=true;presentation.add(piece);surfaces.assign(piece,'coping',{group:'context'});walkable.push(piece);
    }
  }
  const size=bounds.getSize(new THREE.Vector3()),radius=Math.max(size.x,size.z,20)*14;
  const middle=[(bounds.min.x+bounds.max.x)/2,(bounds.min.z+bounds.max.z)/2];
  const land=new THREE.Mesh(sandGeometry(radius,{centre:middle}),new THREE.MeshStandardMaterial({color:0xc8b28a,vertexColors:true}));
  land.rotation.x=-Math.PI/2;land.position.set(middle[0],(grounds.length?Math.min(...grounds):bounds.min.y)-.03,middle[1]);
  land.receiveShadow=true;land.userData.presentationOnly=true;presentation.add(land);surfaces.assign(land,'desert',{group:'context'});walkable.push(land);
  // Planting on the designer's lawns (render/realism.mjs landscape): where nothing of
  // the model stands over the spot or within the plant's reach.
  const gardens=designerGardens(lawns),ray=new THREE.Raycaster(),down=new THREE.Vector3(0,-1,0),origin=new THREE.Vector3();
  const over=meshes.filter(mesh=>!lawns.includes(mesh)&&!plain.has(mesh)&&!mesh.userData.acsCoping).concat(presentation.children.filter(object=>object.userData.acsCoping));
  const boxes=over.map(mesh=>[mesh,new THREE.Box3().setFromObject(mesh)]);
  const clearAbove=(x,z,y)=>{
    const near=boxes.filter(([,box])=>x>=box.min.x&&x<=box.max.x&&z>=box.min.z&&z<=box.max.z&&box.max.y>y+.02).map(([mesh])=>mesh);
    if(!near.length)return true;origin.set(x,bounds.max.y+5,z);ray.set(origin,down);ray.far=bounds.max.y+5-(y+.02);
    return ray.intersectObjects(near,false).length===0;
  };
  const free=garden=>(x,z,m)=>clearAbove(x,z,garden.y)&&(m<.1||[[m,0],[-m,0],[0,m],[0,-m]].every(([dx,dz])=>clearAbove(x+dx,z+dz,garden.y)));
  const plants={palms:[],trees:[],shrubs:[],cover:[]};
  for(const garden of gardens){const one=plantSite([garden],free(garden));for(const key of Object.keys(plants))plants[key].push(...one[key]);}
  for(const key of Object.keys(plants))plants[key].length=Math.min(plants[key].length,PLANTING_LIMITS[key]);
  const landscape=createLandscape({plants,look:surfaces,group:'context',clippingPlanes});
  presentation.add(landscape.group);
  return {industrial,pools:pools.length,solid,stairs,walkable,landscape,gardens:gardens.length,plants,arrivals};
}

// The designer's building.json over its model.glb (launch round 3, L3-2 and L3-8): the
// entrance storey's rooms and doors in plan, the plot, the street side and the way in
// (wayIn). Used only where the plan lies over the model: its entrance storey's rooms
// within 1.5 m on every side of that storey's parts (L0, else the lowest storey at or
// above the ground), or, for a model without named storeys, within the model's bounds.
// null otherwise: the walk and the views then go on as before.
export function designerPlan(building,levels=[],bounds=null){
  if(!building||typeof building!=='object'||!Array.isArray(building.levels)||!building.floors||typeof building.floors!=='object')return null;
  const rect=r=>Array.isArray(r)&&r.length===4&&r.every(Number.isFinite)&&r[2]>0&&r[3]>0;
  const storeys=building.levels.map((level,i)=>({level,index:Number.isInteger(level?.index)?level.index:i}))
    .filter(({level})=>level&&level.kind!=='roof'&&Array.isArray(building.floors[level.template]?.rooms));
  const own=storeys.filter(s=>s.index>=0),entry=(own.length?own:storeys).sort((a,b)=>a.index-b.index)[0];
  if(!entry)return null;
  const rooms=building.floors[entry.level.template].rooms.filter(room=>rect(room?.rect));
  if(!rooms.length)return null;
  const box=rooms.reduce((b,{rect:[x,z,w,d]})=>[Math.min(b[0],x),Math.min(b[1],z),Math.max(b[2],x+w),Math.max(b[3],z+d)],[Infinity,Infinity,-Infinity,-Infinity]);
  const above=levels.filter(level=>level.n>=0),storey=levels.find(level=>level.n===entry.index)||above.sort((a,b)=>a.n-b.n)[0]||levels[0];
  if(storey){const b=storey.box;if(![b.min.x-box[0],b.min.z-box[1],box[2]-b.max.x,box[3]-b.max.z].every(gap=>Math.abs(gap)<=1.5))return null;}
  else if(!bounds||box[0]<bounds.min.x-.5||box[1]<bounds.min.z-.5||box[2]>bounds.max.x+.5||box[3]>bounds.max.z+.5)return null;
  const doors=[];
  for(const room of rooms){
    const [x,z,w,d]=room.rect;
    for(const door of Array.isArray(room.doors)?room.doors:[]){
      const offset=Number(door?.offset),edge=String(door?.edge||'').toUpperCase();
      const at=!Number.isFinite(offset)?null:edge==='N'?[x+offset,z]:edge==='S'?[x+offset,z+d]:edge==='W'?[x,z+offset]:edge==='E'?[x+w,z+offset]:null;
      if(at)doors.push({c:new THREE.Vector3(at[0],0,at[1]),alongX:edge==='N'||edge==='S',room:String(room.id||''),title:String(room.name||''),id:String(door.id||''),width:Number(door.width)||1});
    }
  }
  const inRoom=(px,pz)=>rooms.some(({rect:[x,z,w,d]})=>px>x&&px<x+w&&pz>z&&pz<z+d);
  // The street the design states is the front (as in the approved viewer); else the side
  // with the most outside door width.
  let front=streetFront({streets:streetSides(building.site,building.meta?.assumptions)});
  if(!front){
    const width=new Map();
    for(const door of doors){const out=wayIn([door],inRoom,null);if(out){const key=Math.round(out.n.x)+','+Math.round(out.n.z);width.set(key,(width.get(key)||0)+door.width);}}
    const best=[...width.entries()].sort((a,b)=>b[1]-a[1])[0];
    if(best){const [fx,fz]=best[0].split(',').map(Number);front=new THREE.Vector3(fx,0,fz);}
  }
  const w=Number(building.site?.w),d=Number(building.site?.d);
  return {storey:entry.index,rooms,doors,inRoom,front,plot:w>0&&d>0?[0,0,w,d]:null,door:wayIn(doors,inRoom,front)};
}
// The designer's rooms furnished as the visitor's tour furnishes them (launch round 3,
// L3-8): the same plan (render/staging-plan stageBuilding: each room's furniture, rugs,
// curtains and lamps for its use), with what the designer's model already holds left to it:
//  - a room the designer furnished itself (furniture, objects, racks, stations: the kit
//    draws them as its own boxes) keeps its own pieces, nothing is added to it;
//  - no ceiling is added (the model has its own slabs) and nothing on the site (the
//    planting and paths are the viewer's own dressing);
//  - each room stands on the model's floor there (floorAt(x,z,y), near the plan's height)
//    and what hangs from a ceiling hangs from the model's own (ceilingAt(x,z,y)).
// Racking drawn where a store holds none is marked illustrative, as on the tour.
export function designerStaging(building,{floorAt=null,ceilingAt=null,albumRoom=null,childBeds=null}={}){
  const plan=stageBuilding(building,{childBeds}),rooms=[];
  const own=room=>room.furnished||[room.furniture,room.objects,room.racks,room.stations].some(list=>Array.isArray(list)&&list.length);
  for(const entry of plan.rooms){
    const room=entry.room,provided=own(room),lounge=albumRoom&&(entry.kind==='living'||entry.kind==='majlis');
    if(provided&&!lounge)continue;
    const cx=room.x+room.w/2,cz=room.z+room.d/2,found=floorAt?.(cx,cz,room.y);
    const y=Number.isFinite(found)&&Math.abs(found-room.y)<1.2?found:room.y,top=ceilingAt?.(cx,cz,y);
    const h=Number.isFinite(top)&&top-y>1.8?top-y:room.h;
    // A living room fitted out in the original file remains a camera
    // candidate even though the preview must never add furniture to it.
    if(lounge)albumRoom({kind:entry.kind,room:{...room,y,h},given:entry.items.filter(i=>i.given&&!i.soft&&i.w&&i.d)});
    if(provided)continue;
    const items=entry.items.filter(item=>item.kind!=='ceiling')
      .map(item=>!item.ceiling?item:{...item,y:['downlight','ceiling_lamp'].includes(item.kind)?h-.012:h-(room.h-item.y)});
    if(items.length)rooms.push({...entry,room:{...room,y,h},items});
  }
  return {...plan,rooms,illustrative:rooms.some(r=>r.items.some(i=>i.illustrative)),site:[]};
}
// The approved model's rooms furnished as the designer's model's are (designerStaging: the
// tour's rules, each room on the model's floor and under its ceiling), from the version's own
// model (building JSON), less what the approved file already draws or the viewer already shows:
//  - the design's own light points (the file has a fitting at each: «given» lights), and a
//    room with its own pieces (objects, furniture, racks, stations) is left as the file draws it;
//  - no laid floor (the file's floors and «تشطيب أرضية افتراضي» stay what is seen) and no
//    ceiling (the viewer has its own over every room);
//  - only rooms that lie on the model (built: [x0,z0,x1,z1] in plan, the file's x and z are the
//    plan's), so another version's model never furnishes this one.
// Presentation only: nothing here is the approved version.
export function approvedStaging(building,{floorAt=null,ceilingAt=null,built=null,childBeds=null}={}){
  const set=designerStaging(building,{floorAt,ceilingAt,childBeds}),rooms=[];
  const over=room=>!built||room.x>=built[0]-.5&&room.z>=built[1]-.5&&room.x+room.w<=built[2]+.5&&room.z+room.d<=built[3]+.5;
  for(const entry of set.rooms){
    if(!over(entry.room))continue;
    const items=entry.items.filter(item=>!item.given&&!item.finish);
    if(items.length)rooms.push({...entry,items});
  }
  return {...set,rooms,illustrative:rooms.some(r=>r.items.some(i=>i.illustrative))};
}
function isIn(object,root){for(let o=object;o;o=o.parent)if(o===root)return true;return false;}
// Whether a walker whose feet are at `feet` may step from `from` to (x,z) past the staged
// furniture, by the visitor's tour's rule (render/guest-presentation.mjs guestWalkBand and
// walkStep): pieces taller than 25 cm stop a body 28 cm wide each way between knee (30 cm)
// and head (1.75 m); a piece the walker already stands in does not hold it.
export function furnitureStops(pieces,from,x,z,feet,r=.28){
  const over=(px,pz,c)=>px+r>c.minX&&px-r<c.maxX&&pz+r>c.minZ&&pz-r<c.maxZ;
  return pieces.some(c=>c.maxY-c.minY>.25&&c.maxY>feet+.3&&c.minY<feet+WALK_HEAD&&over(x,z,c)&&!over(from.x,from.z,c));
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
// Audit UX3D-02: the storey «إخفاء السطح» cuts at plan height when the model has no separate
// roof. A top storey under half the floor of the one below (a stair head, a roof annex) is
// the roof's: the storey under it is cut, so its rooms show, not the annex's floor slab.
export function roofCutFloor(levels){
  const area=({box})=>(box.max.x-box.min.x)*(box.max.z-box.min.z),top=levels.at(-1),under=levels.at(-2);
  return under&&area(top)<.5*area(under)?under.floor:top.floor;
}
// The designer's album uses the very rooms that were fitted to this GLB,
// including their floor heights. If no staged lounge exists we retain the
// file's own interior camera. Hidden furniture must not affect a photograph.
export function stagedAlbumInterior(rooms,colliders){
  const living=rooms.filter(({kind})=>kind==='living'||kind==='majlis').map(({room,kind})=>{
    const {x,y,z,w,h,d,level}=room;
    return {name:kind,level,box:new THREE.Box3(new THREE.Vector3(x,y,z),new THREE.Vector3(x+w,y+h,z+d))};
  });
  if(!living.length)return {};
  const obstacles=colliders.map(c=>({level:Number(c.floor.slice(1)),
    box:new THREE.Box3(new THREE.Vector3(c.minX,c.minY,c.minZ),new THREE.Vector3(c.maxX,c.maxY,c.maxZ))}));
  for(const {room,given}of rooms)for(const item of given||[]){
    const [x0,z0,x1,z1]=footprint(item);
    obstacles.push({level:room.level,box:new THREE.Box3(
      new THREE.Vector3(room.x+x0,room.y,room.z+z0),
      new THREE.Vector3(room.x+x1,room.y+item.h,room.z+z1))});
  }
  return {rooms:living,obstacles};
}

// What the designer's own sheets call its storey number n («الميزانين»), from its building.json.
function designerTitle(building,n){
  const list=Array.isArray(building?.levels)?building.levels:[];
  return storeyTitle({...list.find((l,i)=>l&&l.kind!=='roof'&&(Number.isInteger(l.index)?l.index:i)===n),index:n},list);
}
// The designer's storeys and their rooms in words («وصف» of the model's tools), from its
// building.json: each room's clear size where the rooms beside it give one, as its card does.
function designerStoreys(building){
  const list=Array.isArray(building?.levels)?building.levels:[];
  return list.map((level,i)=>({level,n:Number.isInteger(level?.index)?level.index:i}))
    .filter(({level})=>level&&level.kind!=='roof'&&Array.isArray(building.floors?.[level.template]?.rooms)).sort((a,b)=>a.n-b.n)
    .map(({level,n})=>{
      const rooms=building.floors[level.template].rooms.filter(room=>Array.isArray(room?.rect)&&room.rect.length===4&&room.rect.every(Number.isFinite)&&room.rect[2]>0&&room.rect[3]>0);
      return {title:designerTitle(building,n),rooms:rooms.map(room=>{
        return {name:String(room.name||'').trim()||roomNameFromId(String(room.id||'')),...roomFactsOf(room,rooms,building).lines};
      })};
    });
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
  let gltf;
  try{gltf=await glbReader().parseAsync(data,'');}
  catch(cause){throw Object.assign(new Error('تعذّرت قراءة ملف مجسّم المصمم. أعد تحميله بزر إعادة المحاولة.'),{code:'DESIGNER_MODEL_UNREADABLE',cause});}
  if(!current()){releaseObject(gltf.scene);return()=>{};}
  // The holder lets AR and VR scale and place the model without touching it.
  const scene=new THREE.Scene(),holder=new THREE.Group();holder.add(gltf.scene);scene.add(holder);gltf.scene.updateMatrixWorld(true);
  const bounds=new THREE.Box3().setFromObject(gltf.scene);
  if(bounds.isEmpty()){releaseObject(gltf.scene);throw Object.assign(new Error('لم يتضمن ملف المصمم عناصر قابلة للعرض.'),{code:'DESIGNER_MODEL_UNREADABLE'});}
  const center=bounds.getCenter(new THREE.Vector3()),size=bounds.getSize(new THREE.Vector3()),extent=Math.max(size.x,size.y,size.z,1);
  let renderer;
  // alpha: an AR session shows the camera behind the model.
  try{renderer=new THREE.WebGLRenderer({antialias:true,alpha:true,preserveDrawingBuffer:false});}
  catch(error){releaseObject(gltf.scene);throw new Error('عرض المجسّم غير متاح في هذا المتصفح. يمكنك تنزيل ملف المجسّم من ملفات التصميم.');}
  // Realism (presentation only, see render/realism.mjs): a device tier, a sky and
  // its image-based light, the Riyadh afternoon sun, and PBR surfaces by part name.
  const software=softwareRenderer(renderer);
  const tier=realismTier({software,override:options.quality,maxTextureSize:renderer.capabilities.maxTextureSize,webgl2:renderer.capabilities.isWebGL2});
  // The settled resolution (a slow device lowers it, see degrade); a moving walk frame may draw lower still.
  let fullRatio=Math.min(globalThis.devicePixelRatio||1,tier.pixelRatio);
  renderer.setPixelRatio(fullRatio);
  renderer.outputColorSpace=THREE.SRGBColorSpace;renderer.toneMapping=THREE.ACESFilmicToneMapping;renderer.toneMappingExposure=.85;
  renderer.localClippingEnabled=true;
  // sunDir: the Riyadh afternoon (homeSun), or the sun «الشمس» of the model's tools sets (model-tools.mjs).
  const homeSun=sunDirection(solarPosition());let sunDir=homeSun;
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
  // cuts: one array every material shares, so the section of the model's tools joins it.
  const cut=new THREE.Plane(new THREE.Vector3(0,-1,0),1e9),cuts=[cut];
  gltf.scene.traverse(object=>{if(!object.isMesh)return;for(const material of Array.isArray(object.material)?object.material:[object.material])material.clippingPlanes=cuts;});
  const surfaces=createLook({tier,maxAnisotropy:renderer.capabilities.getMaxAnisotropy()});
  const presentation=new THREE.Group();presentation.userData.presentationOnly=true;scene.add(presentation);
  const dressing=dressDesignerModel(gltf.scene,surfaces,presentation,bounds,cuts);
  dressing.landscape.group.visible=false;   // shown after the first view (below)
  // The sun's shadow covers the planting too.
  const lightBounds=bounds.clone();presentation.updateMatrixWorld(true);
  if(dressing.landscape.group.children.length)lightBounds.union(new THREE.Box3().setFromObject(dressing.landscape.group));
  fitShadow(sun,lightBounds,sunDir,tier.shadow);
  const camera=new THREE.PerspectiveCamera(45,1,Math.max(.05,extent/4000),extent*30);
  const shell=element('div',null,null,'cw-designer-viewer');
  const bar=element('div',null,shell,'cw-designer-viewer-bar');bar.style.cssText='display:flex;gap:6px;margin:0 0 8px';   // wrap or scroll: connected-workspace.css (FU-05)
  // Audit V-03, UX3D-10: on a phone the stage is shorter (connected-workspace.css sets the
  // height, about 60% of the screen), so a swipe beside the model scrolls the page while a
  // drag on it still orbits, up and down too.
  const stage=element('div',null,shell,'cw-designer-viewer-stage');stage.style.cssText='position:relative;width:100%;height:var(--cw-designer-stage-height,min(70vh,640px));border-radius:12px;overflow:hidden';
  // Round 5: «من أعلى» and the floors seen from above show the north of the designer's own
  // sheets («ش», turned as building.json's plan north says), turned with the camera.
  const northMarker=createNorthMarker(stage,{northDeg:planNorthDeg(options.building?.meta)});
  const canvas=renderer.domElement;canvas.style.cssText='width:100%;height:100%;display:block;touch-action:none';canvas.tabIndex=0;
  canvas.setAttribute('aria-label','مجسّم المصمم ثلاثي الأبعاد. الأسهم لتدوير العرض، زائد وناقص للتقريب، Home للمنظر العام.');stage.append(canvas);
  const controls=new OrbitControls(camera,canvas);controls.maxDistance=extent*8;controls.maxPolarAngle=Math.PI*.98;controls.enableDamping=false;
  let disposed=false,ao=null,settleTimer=0,water=null,lastInput=performance.now(),visible=true,degraded=false,still=null,walk=null;
  // The rooms' furniture (designerStaging, built after the first frames, below): shown or
  // hidden by «أثاث (للعرض)», its lamps under the model's ceilings, its pieces a walker stops at.
  let staging=null,stagingOn=true,stagingCeilings=[],furniture=[],stagingMs=null,albumRooms=[];
  // The idle refinement (render/realism.mjs createRefiner), as in the approved viewer.
  const refiner=createRefiner({renderer,scene,camera,sun,bounds:lightBounds,lights:[hemisphere],
    tier:()=>tier.refine&&options.refine?{...tier,refine:{...tier.refine,...options.refine}}:tier,
    canRun:()=>!disposed&&!still?.active&&!renderer.xr.isPresenting&&visible&&!document.hidden&&!walk?.moving,
    base:()=>ao?{texture:ao.render(true),linear:false}:null,hide:()=>[dressing.landscape.blobs]});
  const unbindRefine=refineAround(shell,refiner);
  // Inside the top storey of a model without a roof, a plain ceiling (presentation
  // only, shown only while the camera is under it): rooms are not open to the sky.
  const ceilings=[];
  // A moving walk frame on a slow device (a software renderer, or settled frames above
  // 45 ms), as in the approved viewer: a lower resolution, plain light, no shadow pass.
  // The planting and the coping stay (a walker sees what is there); the soft shadows under the plants wait.
  const parts=[];gltf.scene.traverse(object=>{if(object.isMesh)parts.push(object);});
  const preview=orbitPreview(parts,[dressing.landscape.blobs]),samples=[];let settledMs=null,previewFrames=0,lastFrame=null;
  // Album stills move the camera without going through draw(). Use the
  // same ceiling and room light in both paths, restoring the sky outdoors.
  const syncCeilings=()=>{
    for(const ceiling of ceilings){const p=camera.position,c=ceiling.userData.acsStorey;ceiling.visible=cutAt==null&&p.y>c.floor&&p.y<c.top&&c.inside(p.x,p.z);}
    // What hangs from the rooms' ceilings goes with the roof, as on the tour (never over a cut floor).
    for(const mesh of stagingCeilings)mesh.visible=cutAt==null&&roofShown;
    scene.environment=ceilings.some(c=>c.visible)?sky.indoor():sky.environment;
  };
  // A frame: water time, then AO only for a settled view (never while walking or
  // dragging), so moving stays as fast as it was. live: a new view (it replaces any
  // refined image; settled, it schedules the refinement); the water's own frames are not.
  // stepping: a frame of the walker in motion.
  const draw=(settled,live=true,stepping=false)=>{
    if(disposed||still?.active||renderer.xr.isPresenting)return;
    if(live)refiner.invalidate();
    syncCeilings();
    surfaces.tick(performance.now());
    const moving=stepping&&(software||settledMs>45);
    const ratio=moving?Math.min(fullRatio,.65,Math.sqrt(60000/Math.max(1,stage.clientWidth*stage.clientHeight))):fullRatio;
    if(renderer.getPixelRatio()!==ratio)renderer.setPixelRatio(ratio);
    const start=performance.now();
    drawAtScale(camera,bounds,()=>{
      if(moving){preview.draw(renderer,scene,camera);previewFrames++;}
      else if(ao&&settled&&!walk?.moving)ao.render();
      else{renderer.render(scene,camera);if(samples.length<12){samples.push(performance.now()-start);settledMs=samples.reduce((a,b)=>a+b,0)/samples.length;}}
    });
    northMarker.update(camera);
    lastFrame={mode:moving?'motion-preview':'settled',pixelRatio:ratio,width:renderer.domElement.width,height:renderer.domElement.height,planting:dressing.landscape.group.visible};
    if(live&&settled&&!walk?.moving)refiner.schedule();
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
      // The refinement holds a still image of this view: the water rests with it,
      // and once it has converged nothing is drawn until the next change.
      if(refiner.state==='converged'){water=null;return;}
      if(refiner.state==='refining'||refiner.holding){last=0;water=requestAnimationFrame(tick);return;}
      if(now-last>=32&&pool()){
        if(last&&!walk&&!still?.active){gaps.push(now-last);if(gaps.length>=24){gaps.sort((a,b)=>a-b);if(gaps[12]>70)degrade();gaps.length=0;}}
        last=now;if(!walk)draw(true,false);
      }
      water=requestAnimationFrame(tick);
    };
    water=requestAnimationFrame(tick);
  }
  // A device that cannot keep up drops AO, then resolution and the water motion.
  function degrade(){
    if(ao){ao.dispose();ao=null;}else if(fullRatio>1){fullRatio=Math.max(1,fullRatio*.75);renderer.setPixelRatio(fullRatio);resize();}
    else{tier.water=false;surfaces.setWaveScale(.6);}
    degraded=true;
  }
  if(tier.ao)createAmbientOcclusion(renderer,scene,camera,{clippingPlanes:cuts,transparent:mesh=>mesh.material?.transparent===true,focus:()=>walk?0:camera.position.distanceTo(controls.target)})
    .then(pass=>{if(disposed){pass.dispose();return;}ao=pass;draw(true);}).catch(()=>{});
  const look=(position,target)=>{camera.position.copy(position);controls.target.copy(target);camera.updateProjectionMatrix();controls.update();render();};
  // The lens: the overview's 45°, or at eye height in a room as wide as the walk's (L4-4: on a
  // phone in portrait the 45° lens saw some 21° across, a step of a room).
  const lens=inside=>{const fov=inside?(camera.aspect<1?70:60):45;if(camera.fov!==fov){camera.fov=fov;camera.updateProjectionMatrix();}};
  // Frame a box from a direction, wide enough for the canvas: a phone in portrait
  // sees less across than up and down.
  const fit=(box,direction)=>{
    lens(false);
    const sphere=box.getBoundingSphere(new THREE.Sphere()),vertical=THREE.MathUtils.degToRad(camera.fov),across=2*Math.atan(Math.tan(vertical/2)*(camera.aspect||1));
    const distance=sphere.radius/Math.sin(Math.min(vertical,across)/2)*1.02;
    look(sphere.center.clone().addScaledVector(direction.clone().normalize(),distance),sphere.center);
  };
  // From the sunny side, 55 degrees off the sun and a little above eye level:
  // the facades in view are lit, the shadows fall away from the camera.
  const homeDirection=new THREE.Vector3(sunDir.x,0,sunDir.z).normalize().applyAxisAngle(new THREE.Vector3(0,1,0),THREE.MathUtils.degToRad(55)).multiplyScalar(.9).setY(.42);
  // Floors and the roof from the names the designer gives its parts: every pilot
  // model names storeys L0, L1, level_L2 or B1, and the roof RF, ROOF, roof or
  // «ROOF_السطح»; some (the villa) have no separate roof.
  const {levels,roofs}=designerParts(gltf.scene);
  for(const level of levels){const title=designerTitle(options.building,level.n);if(title!==floorLabel(level.n))level.label=title;}
  // The building itself: its storeys and roof (the whole model when it names none).
  const built=[...levels.map(level=>level.box),...roofs.map(roof=>new THREE.Box3().setFromObject(roof))].reduce((box,part)=>box.union(part),new THREE.Box3()).union(levels.length?new THREE.Box3():bounds);
  // Launch round 3 (L3-8): the overview framed the whole file, the plot and the street band
  // beyond it, so a phone saw the villa from some 140 m. It frames the building, as the
  // approved viewer's overview does.
  const home=()=>{lens(false);const {position,target}=frameBounds(built,homeDirection,camera.fov,camera.aspect);look(position,target);};
  // The designer's building.json (options.building), where it lies over this model.
  const plan=designerPlan(options.building,levels,bounds);
  // Inside a storey (a designer's camera inside, a walk) its rooms have a ceiling,
  // whatever the model holds above: a plain one under the storey's top, over its
  // floors. Presentation only; shown only while the camera is under it.
  {
    const floorMeshes=[];gltf.scene.traverse(object=>{if(object.isMesh&&['concrete_polished','ceramic_tile'].includes(surfaces.kindOf(object)))floorMeshes.push(object);});
    const material=ceilingMaterial();material.side=THREE.DoubleSide;material.clippingPlanes=cuts;
    for(const storey of designerCeilings(floorMeshes,levels,bounds,dressing.stairs.map(mesh=>new THREE.Box3().setFromObject(mesh)))){
      const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(storey.positions,3));geometry.computeVertexNormals();
      const ceiling=new THREE.Mesh(geometry,material);ceiling.visible=false;ceiling.castShadow=ceiling.receiveShadow=true;
      ceiling.userData.presentationOnly=true;ceiling.userData.acsCeiling=true;ceiling.userData.acsStorey=storey;presentation.add(ceiling);ceilings.push(ceiling);
    }
  }
  // viewFrom: the interior view the owner is looking from ({position, direction}: a designer's
  // camera inside a storey, its button, placed in its room); «تجوّل بالداخل» then starts there.
  // Any other view or an orbit clears it.
  let viewFrom=null;
  // Any view, floor or walk closes an open AR or VR notice (xrCare) before it acts.
  const button=(label,action,pressed,host=bar)=>{const b=element('button',label,host);b.type='button';if(pressed!==undefined)b.setAttribute('aria-pressed',String(pressed));b.addEventListener('click',event=>{const from=viewFrom;viewFrom=null;roomCard.hide();stage.querySelector(':scope>.cw-xr-care')?.remove();action(event,from);});return b;};
  const insideStorey=source=>{const at=source.getWorldPosition(new THREE.Vector3());return levels.some(({box})=>at.x>box.min.x&&at.x<box.max.x&&at.z>box.min.z&&at.z<box.max.z&&at.y>box.min.y&&at.y<box.min.y+3.2);};
  controls.addEventListener('start',()=>{viewFrom=null;});
  const cutHeight=1.4;     // a plan cut: walls, doors and furniture below it, nothing above
  let cutAt=null,roofShown=true,roofButton=null,roofCut=false;
  const setCut=height=>{cutAt=height;cut.constant=height==null?1e9:height;};
  const setRoof=shown=>{roofShown=shown;for(const roof of roofs)roof.visible=shown;};
  const floorButtons=[];
  const markFloor=active=>floorButtons.forEach(([b,key])=>b.setAttribute('aria-pressed',String(key===active)));
  const resetLabels=()=>{roofCut=false;if(roofButton){roofButton.textContent='إخفاء السطح';roofButton.setAttribute('aria-pressed','false');}};
  const lookDown=box=>fit(box,new THREE.Vector3(.3,1,.6));
  button('المنظر العام',()=>{setCut(null);setRoof(true);markFloor(null);resetLabels();home();});
  // «إخفاء السطح» always shows the inside: a separate roof is hidden; without one,
  // the top floor is cut at plan height.
  const hideRoof=()=>{
    if(!roofButton||roofButton.getAttribute('aria-pressed')==='true')return;
    if(roofs.length)setRoof(false);else if(cutAt==null){setCut(roofCutFloor(levels)+cutHeight);roofCut=true;}
    roofButton.textContent='إظهار السطح';roofButton.setAttribute('aria-pressed','true');
  };
  if(roofs.length||levels.length){
    // Audit UX3D-05: on a floor view it hides or shows the roof alone and the floor stays;
    // only the cut it made itself (no separate roof) is undone when the roof is shown again.
    roofButton=button('إخفاء السطح',()=>{
      if(roofButton.getAttribute('aria-pressed')==='true'){setRoof(true);if(roofCut){setCut(null);markFloor(null);}resetLabels();render();return;}
      hideRoof();render();
    },false);
  }
  // The designer's own cameras (top, a forklift driver in an aisle, a dock...);
  // a model without any gets a view from above and one from the other side.
  // A camera looking down («من أعلى») frames the whole model from its direction, the
  // plot, parking and paths too, whatever the screen's shape.
  (gltf.cameras||[]).forEach((source,index)=>{
    const position=source.getWorldPosition(new THREE.Vector3()),direction=source.getWorldDirection(new THREE.Vector3());
    const reach=Math.max(3,Math.min(extent,position.distanceTo(center)*.6));
    const target=position.clone().addScaledVector(direction,reach);
    const name=String(source.name||'').replace(/[_-]+/g,' ').trim();
    const above=direction.clone().negate();if(Math.hypot(above.x,above.z)<.02)above.z+=.02;
    // Audit UX3D-14: a camera the designer names «RoofHidden» (its top view) or «Interior» looks
    // without the roof, as «إخفاء السطح» hides it; an interior view never cuts a model that has no
    // separate roof (its walls would be cut below the eye). The hint is the Arabic label, not the file's name.
    const label=designerCameraLabel(name,index),roofless=/roof\s*hidden/i.test(name)||(/interior/i.test(name)&&roofs.length>0);
    const b=button(label,()=>{
      if(roofless)hideRoof();
      if(direction.y<-.8){fit(bounds,above);return;}
      // Inside a storey: in its room, clear of the walls and the pieces, the lens of eye height (L4-4).
      if(insideStorey(source)){
        const view=interiorView(position,direction);lens(true);
        look(view.eye,view.eye.clone().addScaledVector(view.look,reach));viewFrom={position:view.eye.clone(),direction:view.look.clone(),moved:view.moved};return;
      }
      lens(false);const eye=eyeAt(position,direction);look(eye,eye.equals(position)?target:eye.clone().addScaledVector(direction,reach));
    });b.title=roofless&&roofButton?label+'، دون السطح':label;
  });
  if(!(gltf.cameras||[]).length){
    button('من أعلى',()=>fit(bounds,new THREE.Vector3(0,1,.02)));
    button('الجهة الأخرى',()=>fit(bounds,new THREE.Vector3(-.55,.45,-.75)));
  }
  // A floor at a time: that floor and the ones below, cut at plan height, seen
  // from above. Shown for buildings of two floors or more.
  let floorsRow=null;
  if(levels.length>=2){
    const floors=floorsRow=element('div',null,shell,'cw-designer-viewer-floors');floors.style.cssText='display:flex;align-items:center;gap:6px;margin:0 0 8px';
    floors.setAttribute('role','group');floors.setAttribute('aria-label','الأدوار');stage.before(floors);
    element('span','الأدوار:',floors).style.cssText='font-weight:700';
    for(const level of levels){
      const b=button(level.label,()=>{setRoof(true);setCut(level.floor+cutHeight);markFloor(level.key);resetLabels();lookDown(level.box);},false,floors);
      floorButtons.push([b,level.key]);
    }
  }
  const resize=()=>{if(disposed||renderer.xr.isPresenting)return;const w=stage.clientWidth,h=stage.clientHeight;if(!w||!h)return;camera.aspect=w/h;camera.updateProjectionMatrix();renderer.setSize(w,h,false);render();};
  const observer=new ResizeObserver(resize);controls.addEventListener('change',render);
  // Final a11y audit FX-04: the canvas takes the focus but only a mouse or a finger moved it.
  // As the approved viewer's: arrows orbit, + and - zoom, Home frames the whole; not while walking.
  const keydown=event=>{
    if(walk)return;
    if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','+','=','-','Home'].includes(event.key))return;event.preventDefault();viewFrom=null;
    if(event.key==='Home'){setCut(null);setRoof(true);markFloor(null);resetLabels();home();return;}
    const offset=camera.position.clone().sub(controls.target),spherical=new THREE.Spherical().setFromVector3(offset);
    if(event.key==='ArrowLeft')spherical.theta+=.12;if(event.key==='ArrowRight')spherical.theta-=.12;
    if(event.key==='ArrowUp')spherical.phi=Math.max(.03,spherical.phi-.1);if(event.key==='ArrowDown')spherical.phi=Math.min(controls.maxPolarAngle,spherical.phi+.1);
    if(event.key==='+'||event.key==='=')spherical.radius=Math.max(.05,spherical.radius*.85);if(event.key==='-')spherical.radius=Math.min(extent*8,spherical.radius/.85);
    camera.position.copy(controls.target).add(new THREE.Vector3().setFromSpherical(spherical));controls.update();render();
  };
  canvas.addEventListener('keydown',keydown);
  // Launch round 4 (room tap): a tap on a room opened nothing here. Where the designer's
  // building.json lies over the model (plan), the first tap on a room opens its card, as on
  // the visitor's tour (createRoomCard): its name, storey, area and clear size (the visitor's
  // roomFacts), the room outlined. A tap away from the rooms, ✕, Esc,
  // another view or a walk closes it.
  let roomMark=null;
  const unmarkRoom=()=>{if(roomMark){presentation.remove(roomMark);roomMark.geometry.dispose();roomMark.material.dispose();roomMark=null;}};
  const roomCard=createRoomCard(stage,{onClose:()=>{unmarkRoom();render();}});
  const shownInView=object=>{for(let o=object;o;o=o.parent)if(o.visible===false)return false;return true;};
  // The designer's storey at a height (the highest whose floor is at or below it; the plan's
  // own storey for a model that names none) and its rooms from building.json.
  const storeyAt=y=>levels.filter(level=>level.floor<=y+.15).sort((a,b)=>b.floor-a.floor)[0]||levels[0]||null;
  const planRooms=n=>{
    const list=Array.isArray(options.building?.levels)?options.building.levels:[];
    const level=list.find((l,i)=>l&&l.kind!=='roof'&&(Number.isInteger(l.index)?l.index:i)===n);
    const rooms=(level&&options.building.floors?.[level.template]?.rooms||[]).filter(room=>Array.isArray(room?.rect)&&room.rect.length===4&&room.rect.every(Number.isFinite)&&room.rect[2]>0&&room.rect[3]>0);
    return rooms.map(room=>({x:room.rect[0],z:room.rect[1],w:room.rect[2],d:room.rect[3],room,rooms}));
  };
  let tools=null;   // «أدوات المجسّم» (below): a measure takes the tap
  function tapRoom(event){
    if(walk||still?.active||renderer.xr.isPresenting||disposed||tools?.tap(event)||!plan)return;
    const rect=canvas.getBoundingClientRect(),pointer=new THREE.Vector2((event.clientX-rect.left)/rect.width*2-1,-(event.clientY-rect.top)/rect.height*2+1);
    const probe=new THREE.Raycaster();probe.setFromCamera(pointer,camera);
    const hit=probe.intersectObjects([gltf.scene,presentation],true).find(row=>shownInView(row.object)&&!row.object.userData.acsCeiling&&row.object!==roomMark&&cuts.every(plane=>plane.distanceToPoint(row.point)>=0));
    const storey=hit?storeyAt(hit.point.y):null,n=storey?storey.n:plan.storey;
    const dir=probe.ray.direction,flat=Math.hypot(dir.x,dir.z);
    const row=hit?roomAtTap(planRooms(n),hit.point,flat>1e-6?[-dir.x/flat,-dir.z/flat]:[0,0]):null;
    if(!row){roomCard.hide();return;}
    const base=storey?storey.floor:walkFloor,top=storey?Math.min(storey.box.max.y,base+4):base+3;
    unmarkRoom();roomMark=new THREE.Box3Helper(new THREE.Box3(new THREE.Vector3(row.x,base,row.z),new THREE.Vector3(row.x+row.w,top,row.z+row.d)),0x078bba);
    roomMark.material.depthTest=false;roomMark.material.transparent=true;roomMark.renderOrder=10;roomMark.userData.presentationOnly=true;presentation.add(roomMark);
    roomCard.show({name:String(row.room.name||'').trim()||roomNameFromId(String(row.room.id||'')),floor:designerTitle(options.building,n),level:n,room:String(row.room.id||''),
      ...roomFactsOf(row.room,row.rooms,options.building).lines});
    render();
  }
  const taps=createTapTracker(canvas,{onTap:tapRoom});
  // «أدوات المجسّم» (model-tools.mjs) under the model, as on the approved model, when the workspace asks for them.
  if(options.tools){
    tools=attachModelTools({...options.tools,host:container,scene,camera,canvas,parts,kindOf:designerLayer,bounds:built,clipPlanes:cuts,changed:render,light:sun,northDeg:planNorthDeg(options.building?.meta),
      pick:caster=>caster.intersectObjects([gltf.scene,presentation],true).find(row=>shownInView(row.object)&&!row.object.userData.acsCeiling&&row.object!==roomMark&&cuts.every(plane=>plane.distanceToPoint(row.point)>=0))||null,
      sun:(direction,skyToo)=>{sunDir=direction||homeSun;sunLight(sun,sunDir);fitShadow(sun,lightBounds,sunDir,tier.shadow);if(skyToo){scene.environment=sky.update(sunDir).environment;scene.fog.color.copy(sky.fog);}render();},
      selection:()=>roomCard.shown?{floor:roomCard.shown.floor,room:roomCard.shown.name}:null,storeys:()=>designerStoreys(options.building)});
    shell.append(tools.element);
  }
  // L4-4: the view from a designer's camera inside a storey, moved into its room where it
  // stands in a wall, a piece or a step from one (roomViewpoint); as the designer put it
  // otherwise, and wherever building.json does not lie over the model.
  function interiorView(position,direction){
    const keep={eye:position.clone(),look:direction.clone(),moved:false};
    if(!plan)return keep;
    const storey=storeyAt(position.y-.2),n=storey?storey.n:plan.storey,rows=planRooms(n);
    const outside=r=>Math.hypot(Math.max(r.x-position.x,0,position.x-r.x-r.w),Math.max(r.z-position.z,0,position.z-r.z-r.d));
    const room=rows.filter(r=>outside(r)<1).sort((a,b)=>outside(a)-outside(b)||a.w*a.d-b.w*b.d)[0];
    if(!room)return keep;
    const under=floorBelow(position.x,position.z,position.y),base=Number.isFinite(under)&&position.y-under>.5&&position.y-under<3?under:storey?storey.floor:floor;
    const pieces=stagingOn?furniture.filter(c=>c.maxY>base+1.2&&c.minY<base+eyeHeight+.2):[];
    const view=roomViewpoint(room,position,direction,{pieces,ahead:(x,z,dx,dz,far)=>eyeSight({x,y:base,z},dx,dz,far),floor:base,height:eyeHeight});
    return {eye:new THREE.Vector3(view.eye.x,view.eye.y,view.eye.z),look:new THREE.Vector3(view.look.x,view.look.y,view.look.z).normalize(),moved:view.moved};
  }

  // Walk inside at eye height (every device): a joystick (or WASD / arrows) moves,
  // dragging looks around. It starts where the designer put a camera inside.
  const ground=levels.find(level=>level.n>=0)||levels[0];
  // Launch round 4 (L4-5): at the pace of the approved model's walk and the visitor's (WALK_SPEED),
  // not one that grew with the model's size (2 m/s and more).
  const floor=ground?ground.floor:bounds.min.y,eyeHeight=1.6,speed=WALK_SPEED;
  // Launch test 2026-12-02 (C-7): a storey's lowest part is not its floor. The clinic's
  // L0 holds its slab and plinth down to the natural ground (−0.45), so the walk stood
  // there and the eye was 1.15 m above the floor. The walk stands on the floor under
  // its start: the first upward face below it (water and the open ground aside).
  // The floor finishes first (a table top is not a floor); else the highest upward face
  // within a plinth's height (0.6 m) of the storey's lowest part.
  let walkFloor=floor;
  const finishes=parts.filter(mesh=>['concrete_polished','ceramic_tile'].includes(surfaces.kindOf(mesh)));
  const floorBelow=(x,z,top)=>{
    const upward=list=>{
      caster.far=top-bounds.min.y+1;caster.set(rayFrom.set(x,top,z),rayDir.set(0,-1,0));
      return caster.intersectObjects(list,false).filter(hit=>{
        if(!hit.object.visible||surfaces.kindOf(hit.object)==='water')return false;
        const normal=hit.face?.normal?.clone().transformDirection(hit.object.matrixWorld);return normal&&normal.y>.7;
      }).map(hit=>hit.point.y);
    };
    const finish=upward(finishes)[0];
    if(finish!==undefined)return finish;
    const near=upward(parts).filter(y=>y<=floor+.6);
    return near.length?Math.max(...near):null;
  };
  // The walk starts at the first camera standing inside a storey (the designer
  // puts two or three at 1.6 m in the main spaces), else one named for an inside place.
  const insideCamera=(gltf.cameras||[]).find(insideStorey)
    ||(gltf.cameras||[]).find(c=>/aisle|driver|inside|interior|hall|dock|walk|lobby|living|majlis/i.test(c.name||''));
  const walkButton=button('تجوّل بالداخل',(event,from)=>{if(walk)stopWalk();else startWalk(from);},false);
  // «لقطة عالية الجودة»: the current view as a still with soft shadows and sky
  // occlusion, accumulated over several seconds, saved as a PNG (render/realism.mjs).
  still=createStill({renderer,scene,camera,host:stage,sun,bounds:lightBounds,tier,lights:[hemisphere],hide:()=>[dressing.landscape.blobs],fileName:options.stillName||exportFileName({format:'png'}),
    onStart:()=>{refiner.pause();if(walk)stopWalk();controls.enabled=false;},onEnd:()=>{controls.enabled=true;fitShadow(sun,lightBounds,sunDir,tier.shadow);renderer.shadowMap.needsUpdate=true;render();}});
  const stillButton=button('لقطة عالية الجودة',()=>{if(!still.active)still.start(options.still);});
  stillButton.title='صورة ثابتة بظلال ناعمة وإضاءة أدقّ للمنظر الحالي، تُحفظ على جهازك';
  // «أثاث (للعرض)», as «نباتات (للعرض)» in the approved model's viewer and «إخفاء الأثاث» on
  // the visitor's tour: the furniture shown or hidden, and said to be for illustration.
  // Offered once the rooms are furnished (buildStaging); it leaves the view, and a walk
  // begun from a camera inside, as they were.
  let furnitureButton=null;
  const toggleFurniture=(event,from)=>{
    viewFrom=from;stagingOn=!stagingOn;furnitureButton.setAttribute('aria-pressed',String(stagingOn));
    if(staging)staging.group.visible=stagingOn;furnitureNote.hidden=!stagingOn;render();
  };
  const furnitureNote=element('p','',null,'cw-designer-viewer-note');furnitureNote.style.cssText='margin:6px 0 0;font-size:.85em;opacity:.8';furnitureNote.hidden=true;stage.after(furnitureNote);
  // A step against the designer's walls, glazing, fences and racks: two rays (knee and
  // chest) along the step; blocked, the walker slides along the wall. A stair stops it
  // only where a riser is too high to step (a ray just above a step's height) or a
  // flight is overhead (a ray at head height), and a stairwell's edge where the floor
  // drops away. A very heavy model walks freely rather than slowly.
  const triangleCount=list=>list.reduce((n,mesh)=>n+(mesh.geometry.index?.count||mesh.geometry.attributes.position?.count||0)/3,0);
  const solidTriangles=triangleCount(dressing.solid);
  const caster=new THREE.Raycaster(),rayFrom=new THREE.Vector3(),rayDir=new THREE.Vector3();
  // The floor under a point for feet at a height: the first upward face below a step
  // above the feet (a tread, a floor, the ground); null where there is none.
  const floorRay=new THREE.Raycaster(),down=new THREE.Vector3(0,-1,0),normal=new THREE.Vector3();
  const walkable=triangleCount(dressing.walkable)<=150000?dressing.walkable:[];
  const floorUnder=(x,z,feet)=>{
    rayFrom.set(x,feet+.45,z);floorRay.set(rayFrom,down);floorRay.far=80;
    for(const hit of floorRay.intersectObjects(walkable,false)){if(!hit.object.visible||!hit.face)continue;if(normal.copy(hit.face.normal).transformDirection(hit.object.matrixWorld).y>.5)return hit.point.y;}
    return null;
  };
  const groundAt=walkable.length?(x,z,feet)=>{const y=footing(floorUnder,x,z,feet);return y===null?feet:y;}:null;
  const stairRays=[STAIR_STEP+.02,WALK_HEAD-.25];
  const blockedAlong=(feet,dx,dz)=>{
    const distance=Math.hypot(dx,dz);if(distance<1e-9)return false;
    rayDir.set(dx/distance,0,dz/distance);caster.far=distance+.3;
    if(solidTriangles&&[.5,1.3].some(h=>{rayFrom.set(feet.x,feet.y+h,feet.z);caster.set(rayFrom,rayDir);return caster.intersectObjects(dressing.solid,false).length>0;}))return true;
    caster.far=distance+STAIR_REACH;
    if(dressing.stairs.length&&stairRays.some(h=>{rayFrom.set(feet.x,feet.y+h,feet.z);caster.set(rayFrom,rayDir);return caster.intersectObjects(dressing.stairs,false).length>0;}))return true;
    // The furniture, while it is shown, as on the visitor's tour (furnitureStops).
    if(stagingOn&&furniture.length&&furnitureStops(furniture,feet,feet.x+dx,feet.z+dz,feet.y))return true;
    if(groundAt){const y=footing(floorUnder,feet.x+dx,feet.z+dz,feet.y);if(y!==null&&y<feet.y-MAX_DROP)return true;}
    return false;
  };
  const collideDesigner=solidTriangles<=150000&&(solidTriangles>0||dressing.stairs.length||groundAt)?(feet,to)=>{
    const dx=to.x-feet.x,dz=to.z-feet.z;
    if(!blockedAlong(feet,dx,dz))return {x:to.x,z:to.z,blocked:false};
    if(dx&&!blockedAlong(feet,dx,0))return {x:to.x,z:feet.z,blocked:true};
    if(dz&&!blockedAlong(feet,0,dz))return {x:feet.x,z:to.z,blocked:true};
    return {x:feet.x,z:feet.z,blocked:true};
  }:null;
  // Launch round 4 (L3-9): walked into a wall, the eye stood 30 cm from it and the whole view
  // was the wall in one flat colour. As in the approved model's walk (keepSight), the eye stays
  // WALK_SIGHT (60 cm, some ten times the near plane) back from what stands at eye height
  // straight ahead: a wall, glazing, a fence, a rack, or a staged piece that rises past the eye
  // (a wardrobe; not a bed or a table, which a walker walks up to). A doorway is looked through.
  const eyeSight=(feet,dx,dz,far)=>{
    let best=far;
    if(solidTriangles&&solidTriangles<=150000){
      rayDir.set(dx,0,dz);caster.far=far;rayFrom.set(feet.x,feet.y+eyeHeight,feet.z);caster.set(rayFrom,rayDir);
      const hit=caster.intersectObjects(dressing.solid,false).find(row=>row.object.visible);if(hit&&hit.distance<best)best=hit.distance;
    }
    if(stagingOn&&furniture.length){
      const eye=feet.y+eyeHeight,tall=furniture.filter(c=>c.maxY>eye&&c.minY<eye).map(c=>({min:{x:c.minX,z:c.minZ},max:{x:c.maxX,z:c.maxZ}}));
      if(tall.length)best=Math.min(best,boxAhead(feet.x,feet.z,dx,dz,tall,best));
    }
    return best;
  };
  // The nearest wall along a unit direction (knee or chest height), for a tap's stop.
  const wallAhead=(feet,dx,dz,far)=>{
    let best=far;rayDir.set(dx,0,dz);caster.far=far;
    for(const h of [.5,1.3]){rayFrom.set(feet.x,feet.y+h,feet.z);caster.set(rayFrom,rayDir);const hit=caster.intersectObjects(dressing.solid,false)[0];if(hit&&hit.distance<best)best=hit.distance;}
    return best;
  };
  // A tap while walking: a floor of the walker's storey under the finger, or a stair's
  // tread or landing (a tap on one walks up or down to it).
  const pickFloor=(clientX,clientY)=>{
    const rect=canvas.getBoundingClientRect(),pointer=new THREE.Vector2((clientX-rect.left)/rect.width*2-1,-(clientY-rect.top)/rect.height*2+1);
    caster.far=Infinity;caster.setFromCamera(pointer,camera);
    const hit=caster.intersectObjects([gltf.scene,presentation],true).find(row=>row.object.visible&&!row.object.isInstancedMesh&&!row.object.userData.acsCeiling);
    const normal=hit?.face?.normal?.clone().transformDirection(hit.object.matrixWorld),standing=walk?walk.inspect().floor:walkFloor;
    // A staged piece is no floor (a bed or a table top); a rug or a floor finish lies on one.
    if(hit&&staging&&isIn(hit.object,staging.group)&&hit.point.y>standing+.1)return null;
    return hit&&normal&&normal.y>.7&&(dressing.stairs.includes(hit.object)||Math.abs(hit.point.y-standing)<1.2)&&surfaces.kindOf(hit.object)!=='water'?hit.point:null;
  };
  // Launch round 3 (L3-8): the rooms were empty here while the visitor's tour is furnished.
  // Where the designer's building.json lies over the model (plan), its rooms are furnished
  // as the tour furnishes them (designerStaging), presentation only: in `presentation`,
  // beside the model and never in it, so never in the AR file, a download or a measure.
  // Built after the first frames, as on the tour; a fault leaves the rooms as they were.
  function buildStaging(models=null){
    if(!(models instanceof Map))models=null;   // only furnitureFor's pieces replace the drawn set
    if(!plan||(staging&&!models)||disposed)return;
    const began=performance.now();
    let made=null,set=null,detail=1;
    try{
      const lift=new THREE.Raycaster(),from=new THREE.Vector3(),up=new THREE.Vector3(0,1,0);
      const ceilingAt=(x,z,y)=>{lift.set(from.set(x,y+1.5,z),up);lift.far=30;const hit=lift.intersectObjects([...parts,...ceilings],false)[0];return hit?hit.point.y:null;};
      const lounges=[];
      set=designerStaging(options.building,{childBeds:confirmedChildBeds(options.revisionBrief),floorAt:(x,z,y)=>floorBelow(x,z,y+1.5),ceilingAt,albumRoom:entry=>lounges.push(entry)});
      albumRooms=lounges;
      if(!set.rooms.length)return;
      // A house-sized set is built in full on every device, as on the tour; a larger one lighter.
      const count=set.rooms.reduce((n,r)=>n+r.items.length,0);detail=count<=320?1:.5;
      made=createStaging(set,{seed:seedOf(options.building?.meta?.name||''),detail,clippingPlanes:cuts,name:'PQ_DESIGNER_STAGING',models});
      made.illustrative=set.illustrative;
      if(models&&!made.stats.pieces){made.dispose();return;}
    }catch(error){made?.dispose();console.warn('ACS staging skipped:',error?.message||error);return;}
    const show=()=>{
      if(disposed||(models&&!staging)){made.dispose();return;}
      // the real pieces take the drawn set's place: the same items, the same colliders
      const before=staging,night=before?.night()||0;
      if(before){before.dispose();stagingCeilings.length=0;}
      staging=made;if(!before)stagingMs=Math.round(performance.now()-began);
      staging.group.visible=stagingOn;presentation.add(staging.group);if(night)staging.setNight(night);
      staging.group.traverse(object=>{if(object.isMesh&&object.userData.ceiling)stagingCeilings.push(object);});
      for(const mesh of stagingCeilings)mesh.visible=cutAt==null&&roofShown;
      furniture=staging.colliders.filter(c=>c.maxY-c.minY>.25);
      if(before){renderer.shadowMap.needsUpdate=true;render();return;}
      furnitureNote.textContent=staging.illustrative?'الأثاث والمعدات والرفوف المعروضة للتوضيح فقط: ليست من التصميم ولا تدخل في ملفاته، ولا تمثل سعة تخزين.'
        :'الأثاث والتشطيبات المعروضة للتوضيح فقط: ليست من التصميم ولا تدخل في ملفاته.';
      if(staging.bedNote)furnitureNote.textContent+=' '+staging.bedNote;
      furnitureButton=button('أثاث (للعرض)',toggleFurniture,stagingOn);furnitureNote.hidden=!stagingOn;
      renderer.shadowMap.needsUpdate=true;render();
      // then the real pieces, as on the tour: fetched after the first frames, built in place
      furnitureFor(set,{detail}).then(found=>{if(found.size&&!disposed)buildStaging(found);},()=>{});
    };
    // Its shaders are prepared before the frame that first draws it, as on the tour.
    let ready=null;
    try{
      if(typeof renderer.compileAsync==='function'&&renderer.extensions?.has?.('KHR_parallel_shader_compile'))ready=renderer.compileAsync(made.group,camera,scene);
      else if(typeof renderer.compile==='function')renderer.compile(made.group,camera,scene);
    }catch{ready=null;}
    if(ready&&typeof ready.then==='function')ready.then(show,show);else show();
  }
  // Launch round 3 (L3-2): «تجوّل بالداخل» from the overview began at the designer's first
  // camera inside (the men's majlis), while the approved model's walk and the visitor's
  // begin outside the entrance door, facing it. It begins there now, by the same rule
  // (wayIn, standBefore): at the entrance door of the designer's building.json where it
  // lies over the model; else at the designer's own «المدخل» camera, stepped onto the
  // plot (eyeAt); else, as before, at its first camera inside.
  const feel=new THREE.Raycaster(),feelFrom=new THREE.Vector3(),feelDir=new THREE.Vector3();
  const plants=[...dressing.plants.palms,...dressing.plants.trees,...dressing.plants.shrubs];
  // Something solid (a wall, glazing, a fence) within a body's reach.
  const solidNear=(feet,reach=.28)=>{
    if(!collideDesigner)return false;
    for(const h of [.5,1.3])for(let k=0;k<8;k++){
      const a=k*Math.PI/4;feel.set(feelFrom.set(feet.x,feet.y+h,feet.z),feelDir.set(Math.sin(a),0,Math.cos(a)));feel.far=reach;
      if(feel.intersectObjects(dressing.solid,false).length)return true;
    }
    return false;
  };
  const wetAt=(x,z,y)=>{feel.set(feelFrom.set(x,y+1.5,z),feelDir.set(0,-1,0));feel.far=3;const hit=feel.intersectObjects(parts,false).find(row=>row.object.visible);return Boolean(hit)&&surfaces.kindOf(hit.object)==='water';};
  // Standing ground at a spot outside: on the plot, not in a room, not in water, nothing in the way.
  const standable=spot=>{
    const plot=plan?.plot;
    if(plot&&!(spot.x>plot[0]+.5&&spot.x<plot[2]-.5&&spot.z>plot[1]+.5&&spot.z<plot[3]-.5))return false;
    if(plan?.inRoom(spot.x,spot.z))return false;
    const y=walkable.length?floorUnder(spot.x,spot.z,floor+1.2):floor;
    if(y===null||wetAt(spot.x,spot.z,y))return false;
    spot.y=y;return !solidNear(spot);
  };
  const planted=spot=>plants.some(p=>Math.hypot(p.x-spot.x,p.z-spot.z)<.7);
  // One step of the way in, as the walker takes it (its walls and floors).
  const stepIn=(from,to)=>{
    if(!collideDesigner){to.y=from.y;return true;}
    if(blockedAlong(from,to.x-from.x,to.z-from.z))return false;
    to.y=groundAt?groundAt(to.x,to.z,from.y):from.y;return true;
  };
  // Launch round 3 (L3-8): the kit's «المدخل» camera stands on the street 1.6 m up, behind
  // the 1.8 m plot wall, which filled the lower half of its view five metres off. A camera
  // at eye level outside the building steps along its own heading past a wall or fence
  // between it and the building (and clear of a palm or a tree), keeping its direction; it
  // never steps into the building or within 2 m of it.
  function eyeAt(position,direction){
    const flat=new THREE.Vector3(direction.x,0,direction.z),near=built.clone().expandByScalar(2);
    if(flat.lengthSq()<.25||position.y>floor+3||!solidTriangles||solidTriangles>150000||near.containsPoint(position))return position.clone();
    flat.normalize();
    const eye=position.clone(),ray=new THREE.Ray(),meet=new THREE.Vector3();
    for(let k=0;k<4;k++){
      const at=ray.set(eye,flat).intersectBox(near,meet),limit=Math.min(at?eye.distanceTo(at):Infinity,80);
      let wall=null;
      for(const h of [0,-.7]){feel.set(feelFrom.set(eye.x,eye.y+h,eye.z),flat);feel.far=limit;const hit=feel.intersectObjects(dressing.solid,false)[0];if(hit&&(wall===null||hit.distance<wall))wall=hit.distance;}
      if(wall===null)break;
      const next=eye.clone().addScaledVector(flat,wall+.8);if(near.containsPoint(next))break;
      eye.copy(next);
    }
    for(let k=0;k<6&&plants.some(p=>Math.hypot(p.x-eye.x,p.z-eye.z)<1.2);k++){const next=eye.clone().addScaledVector(flat,.5);if(near.containsPoint(next))break;eye.copy(next);}
    return eye;
  }
  const entranceCamera=(gltf.cameras||[]).find(c=>/المدخل|entrance/i.test(c.name||'')&&c.getWorldDirection(new THREE.Vector3()).y>-.5);
  // {start (the feet), yaw, door, from} outside the entrance, facing it; null: none known.
  function walkEntrance(){
    if(plan?.door){
      const stand=standBefore(plan.door,floor,{clear:standable,open:spot=>standable(spot)&&!planted(spot),step:stepIn});
      if(stand?.way)return {start:stand.start,yaw:stand.yaw,door:plan.door,from:'door'};
    }
    if(entranceCamera){
      const position=entranceCamera.getWorldPosition(new THREE.Vector3()),look=entranceCamera.getWorldDirection(new THREE.Vector3()),eye=eyeAt(position,look);
      const feet=new THREE.Vector3(eye.x,floor,eye.z);
      if(standable(feet))return {start:feet,yaw:Math.atan2(-look.x,-look.z),door:null,from:'entrance'};
    }
    return null;
  }
  let walkFrom=null,walkDoor=null;
  // Launch test 2026-12-02 (V-2, C-15): «تجوّل بالداخل» left the view, its pad and its
  // advice below the screen under some thirteen buttons. While walking the bar folds to
  // «إنهاء التجول» and the view is scrolled wholly into the screen.
  let folded=[];
  const fold=()=>{folded=[...bar.children,floorsRow].filter(node=>node&&node!==walkButton&&!node.hidden);for(const node of folded)node.hidden=true;};
  const unfold=()=>{for(const node of folded)node.hidden=false;folded=[];};
  const intoView=()=>{
    const r=shell.getBoundingClientRect(),h=globalThis.innerHeight||0;
    if(h&&(r.top<0||r.bottom>h))shell.scrollIntoView({block:r.height<=h?'start':'end',inline:'nearest'});
  };
  // From the inside camera the owner is looking from; else outside the entrance door,
  // facing it (walkEntrance); else the designer's first inside camera. The feet land on
  // the floor under it (its storey's, a tread's, the ground's).
  function startWalk(from=null){
    roomCard.hide();setCut(null);setRoof(true);markFloor(null);resetLabels();
    gltf.scene.updateMatrixWorld(true);presentation.updateMatrixWorld(true);
    const entry=from?null:walkEntrance();
    // from: the interior view the owner is looking from ({position, direction}: L4-4 may have moved it into its room).
    const source=entry?null:from||(insideCamera?{position:insideCamera.getWorldPosition(new THREE.Vector3()),direction:insideCamera.getWorldDirection(new THREE.Vector3())}:null);
    const start=entry?entry.start:source?source.position.clone():(ground?ground.box.getCenter(new THREE.Vector3()):center.clone());
    const look=source?source.direction.clone():new THREE.Vector3(0,0,-1);
    // The floor under the start: the ground outside the door, below the designer's camera, or a storey's height above the storey's lowest part.
    walkFloor=entry?start.y:floorBelow(start.x,start.z,source?start.y:floor+2.2)??floor;
    walkFrom=entry?entry.from:source?'camera':'storey';
    walkDoor=entry?.door?{room:entry.door.room,title:entry.door.title,id:entry.door.id,at:[entry.door.c.x,entry.door.c.z],out:[entry.door.n.x,entry.door.n.z]}:null;
    // At eye height a person sees wider than the overview's lens, as in the approved model's walk:
    // on a phone the 45° lens showed only the doorway from 2.5 m.
    camera.fov=camera.aspect<1?70:60;camera.updateProjectionMatrix();
    controls.enabled=false;
    fold();
    // From there the feet follow the floors and the stair (groundAt), riser by riser.
    walk=createWalker({camera,stage,canvas,start:new THREE.Vector3(start.x,walkFloor,start.z),yaw:entry?entry.yaw:Math.atan2(-look.x,-look.z),eye:eyeHeight,speed,
      collide:collideDesigner,ground:groundAt,pick:pickFloor,ahead:solidTriangles>0&&solidTriangles<=150000?wallAhead:null,
      // Round 4: the eye kept back from walls and tall pieces (L3-9); Esc ends the walk, as in the others (L4-5).
      sight:eyeSight,exit:()=>stopWalk(),onFrame:()=>draw(false,true,true),onRest:()=>draw(true)});
    walkButton.textContent='إنهاء التجول';walkButton.setAttribute('aria-pressed','true');draw(true);
    intoView();
  }
  function stopWalk(){
    if(!walk)return;walk.stop();walk=null;controls.enabled=true;unfold();camera.fov=45;camera.updateProjectionMatrix();
    walkButton.textContent='تجوّل بالداخل';walkButton.setAttribute('aria-pressed','false');home();
  }

  // AR on an iPhone or iPad: the model as USDZ in Apple's viewer (Quick Look),
  // table-top size; pinch to scale it. Made in the browser on the first tap.
  const probe=document.createElement('a');
  if(probe.relList?.supports?.('ar')){
    // Audit SLC-11: XR_CARE first (xrCare), then the file is made and opened.
    const arButton=button('شاهده في مكانك (AR)',()=>xrCare(stage,async()=>{
      arButton.disabled=true;const label=arButton.textContent;arButton.textContent='جارٍ تجهيز الواقع المعزز…';
      try{
        const url=await designerUSDZ();
        const link=document.createElement('a');link.rel='ar';link.href=url+'#allowsContentScaling=1';link.append(document.createElement('img'));link.click();
      }catch(error){options.onFailure?.(error?.tooLarge?'المجسّم أكبر من أن يُفتح في الواقع المعزز على هذا الجهاز. يمكنك تنزيله من ملفات التصميم.':'تعذّر تجهيز الواقع المعزز على هذا الجهاز. يمكنك تنزيل المجسّم من ملفات التصميم.');}
      finally{arButton.disabled=false;arButton.textContent=label;}
    }));
  }
  let usdzUrl=null;
  async function designerUSDZ(){
    if(usdzUrl)return usdzUrl;
    const {USDZExporter}=await import('three/addons/exporters/USDZExporter.js');
    const scale=1.2/Math.max(size.x,size.z,1),copy=surfaces.withSource(()=>gltf.scene.clone(true)),wrap=new THREE.Group();
    copy.scale.setScalar(scale);copy.position.set(-center.x*scale,-floor*scale,-center.z*scale);wrap.add(copy);wrap.updateMatrixWorld(true);
    // Audit UX3D-08: the file is made in the phone's memory and opened by Quick Look, so a
    // model past these bounds is refused before it is made, and a file past them is not opened.
    const tooLarge=()=>Object.assign(new Error('USDZ too large'),{tooLarge:true});
    let triangles=0;copy.traverse(o=>{const g=o.isMesh&&o.geometry;if(g)triangles+=(g.index?g.index.count:g.attributes?.position?.count||0)/3*(o.isInstancedMesh?o.count:1);});
    if(triangles>USDZ_MAX_TRIANGLES)throw tooLarge();
    const data=await new USDZExporter().parse(wrap,{quickLookCompatible:true});
    if(data.byteLength>USDZ_MAX_BYTES)throw tooLarge();
    usdzUrl=URL.createObjectURL(new Blob([data],{type:'model/vnd.usdz+zip'}));
    return usdzUrl;
  }

  // AR (Android with ARCore) and VR headsets through WebXR, where the browser has it.
  // AR: the model at table-top size on the floor 1.5 m ahead. VR: full size, standing
  // where the designer put a camera inside.
  async function enterXR(mode){
    refiner.pause();if(walk)stopWalk();
    // Audit UX3D-09: a button on the camera view ends the session where the browser shows
    // page content over it (dom-overlay); otherwise the browser's own back or exit does.
    const exit=document.createElement('div');exit.className='acs-xr-exit';
    const leave=document.createElement('button');leave.type='button';leave.textContent=mode==='immersive-ar'?'إنهاء الواقع المعزز':'إنهاء الواقع الافتراضي';exit.append(leave);
    exit.style.cssText='position:fixed;inset:auto 0 max(16px,env(safe-area-inset-bottom)) 0;display:flex;justify-content:center;pointer-events:none';
    leave.style.cssText='pointer-events:auto;min-height:48px;padding:0 20px;border-radius:24px;border:0;font:inherit;font-size:16px;background:Canvas;color:CanvasText';
    document.body.append(exit);
    let session;
    try{session=await navigator.xr.requestSession(mode,mode==='immersive-ar'?{optionalFeatures:['local-floor','dom-overlay'],domOverlay:{root:exit}}:{optionalFeatures:['local-floor']});}
    catch(error){exit.remove();throw error;}
    if(disposed||!current()){exit.remove();await session.end().catch(()=>{});return;}
    leave.onclick=()=>session.end().catch(()=>{});
    const kept={background:scene.background,fog:scene.fog,position:holder.position.clone(),scale:holder.scale.clone()};
    presentation.visible=false;scene.fog=null;
    if(mode==='immersive-ar'){
      const s=1.2/Math.max(size.x,size.z,1);scene.background=null;holder.scale.setScalar(s);holder.position.set(-center.x*s,-floor*s,-center.z*s-1.5);
    }else{
      const at=insideCamera?insideCamera.getWorldPosition(new THREE.Vector3()):center;holder.scale.setScalar(1);holder.position.set(-at.x,-floor,-at.z);
    }
    renderer.xr.enabled=true;renderer.xr.setReferenceSpaceType(session.enabledFeatures&&!session.enabledFeatures.includes('local-floor')?'local':'local-floor');
    let ended=false;
    session.addEventListener('end',()=>{
      ended=true;
      exit.remove();if(disposed)return;
      renderer.setAnimationLoop(null);renderer.xr.enabled=false;
      scene.background=kept.background;scene.fog=kept.fog;presentation.visible=true;holder.position.copy(kept.position);holder.scale.copy(kept.scale);resize();home();
    });
    try{await renderer.xr.setSession(session);}catch(error){if(ended)return;session.end().catch(()=>{});throw error;}
    if(ended)return;
    if(disposed||!current()){await session.end().catch(()=>{});return;}
    renderer.setAnimationLoop(()=>renderer.render(scene,camera));
  }
  if(globalThis.isSecureContext&&navigator.xr?.isSessionSupported){
    const offer=(mode,label)=>navigator.xr.isSessionSupported(mode).then(ok=>{
      if(ok&&!disposed){
        const start=button(label,()=>xrCare(stage,()=>enterXR(mode).catch(()=>options.onFailure?.(XR_FAILURE[mode]))));
        if(mode==='immersive-vr')start.after(element('span','عرض النظارة تجريبي',null,'cw-muted'));
      }
    }).catch(()=>{});
    offer('immersive-ar','ضعه أمامك (AR)');offer('immersive-vr','نظارة الواقع الافتراضي (VR)');
  }

  function dispose(){
    if(disposed)return;still?.dispose();disposed=true;tools?.dispose();stopWalk();taps.destroy();roomCard.dispose();unmarkRoom();refiner.dispose();unbindRefine();dressing.landscape.dispose();staging?.dispose();preview.dispose();renderer.xr.getSession?.()?.end?.().catch?.(()=>{});
    if(water)cancelAnimationFrame(water);water=null;clearTimeout(settleTimer);seen?.disconnect();ao?.dispose();ao=null;
    if(usdzUrl)URL.revokeObjectURL(usdzUrl);delete container.acsDesignerViewer;delete container.acsStill;
    observer.disconnect();controls.removeEventListener('change',render);controls.dispose();canvas.removeEventListener('keydown',keydown);
    canvas.removeEventListener('webglcontextlost',contextLost);
    // Audit UX3D-13, FA-12: the GPU context is given back at once, as the approved viewer's is,
    // so opening and closing models does not run a phone out of WebGL contexts (one already lost is left).
    const gl=renderer.getContext();
    surfaces.dispose();releaseObject(scene);sky.dispose();scene.environment=null;scene.background=null;renderer.renderLists.dispose();renderer.dispose();if(!gl.isContextLost())renderer.forceContextLoss();
    if(container.contains(shell))shell.remove();
  }
  const contextLost=event=>{event.preventDefault();dispose();(options.onContextLost||options.onFailure)?.('توقف عرض المجسّم على هذا الجهاز. أعد فتحه أو نزّل الملف من ملفات التصميم.');};
  // The water and AO only run while the viewer is on screen.
  const seen=globalThis.IntersectionObserver?new IntersectionObserver(rows=>{visible=rows.some(row=>row.isIntersecting);if(visible)startWater();}):null;
  canvas.addEventListener('webglcontextlost',contextLost);
  if(!current()){dispose();return()=>{};}
  container.replaceChildren(shell);observer.observe(stage);seen?.observe(stage);resize();home();
  if(dressing.landscape.group.children.length){
    const group=dressing.landscape.group;group.visible=true;const compiled=renderer.compileAsync&&renderer.extensions?.has?.('KHR_parallel_shader_compile')?renderer.compileAsync(group,camera,scene):Promise.resolve();group.visible=false;
    compiled.catch(()=>{}).then(()=>requestAnimationFrame(()=>{if(disposed)return;group.visible=true;render();}));
  }
  // The furniture after the model's first frames, when the browser is idle, as on the tour.
  if(plan)requestAnimationFrame(()=>requestAnimationFrame(()=>{
    if(disposed)return;
    // Called with no argument: an idle callback is handed an IdleDeadline, which is not a set of pieces.
    if(typeof globalThis.requestIdleCallback==='function')globalThis.requestIdleCallback(()=>buildStaging(),{timeout:1200});else setTimeout(()=>buildStaging(),160);
  }));
  // Read-only state for tests and support; it changes nothing.
  // sight(from,to): what an eye at `from` sees first on its way to `to` ([x,y,z]): the
  // part's name, 'ceiling' (a walk's ceiling) or null. Read-only, for tests and support.
  const sight=(from,to)=>{
    const a=new THREE.Vector3(...from),d=new THREE.Vector3(...to).sub(a),far=d.length(),probe=new THREE.Raycaster(a,d.normalize(),0,far+.002);
    const hit=probe.intersectObjects([gltf.scene,...ceilings,...(staging?[staging.group]:[])],true).find(row=>{for(let o=row.object;o;o=o.parent)if(o.visible===false)return false;return true;});
    if(!hit)return null;if(hit.object.userData.acsCeiling)return 'ceiling';
    const path=[];for(let o=hit.object;o&&o!==gltf.scene&&o!==presentation;o=o.parent)path.unshift(o.name);return path.join('/');
  };
  container.acsDesignerViewer={sight,inspect:()=>({walking:!!walk,walk:walk?walk.inspect():null,roomCard:roomCard.shown?{...roomCard.shown}:null,walkFrom:walk?walkFrom:null,walkDoor:walk?walkDoor:null,
    built:[built.min.toArray(),built.max.toArray()],plan:Boolean(plan),north:northMarker.state(),
    staging:staging?{on:stagingOn,shown:staging.group.visible,items:staging.stats.items,pieces:staging.stats.pieces||0,meshes:staging.stats.meshes,triangles:staging.stats.triangles,builtMs:stagingMs,
      illustrative:Boolean(staging.illustrative),colliders:furniture.length,button:Boolean(furnitureButton),note:furnitureNote.hidden?null:furnitureNote.textContent,
      pieces:furniture.map(c=>({kind:c.kind,floor:c.floor,box:[c.minX,c.minY,c.minZ,c.maxX,c.maxY,c.maxZ].map(v=>Math.round(v*1000)/1000)}))}:null,
    refine:refiner.inspect(),ceiling:ceilings.some(ceiling=>ceiling.visible),ceilings:ceilings.length,camera:camera.position.toArray(),floor:walk?walk.inspect().floor:floor,storeyFloor:floor,eyeHeight,
    target:controls.target.toArray(),fov:camera.fov,near:camera.near,aspect:camera.aspect,viewFrom:viewFrom?{position:viewFrom.position.toArray(),direction:viewFrom.direction.toArray(),moved:viewFrom.moved}:null,lastFrame,previewFrames,settledMs,
    landscape:{...dressing.landscape.counts,gardens:dressing.gardens,solid:dressing.solid.length,stairs:dressing.stairs.length,arrivals:dressing.arrivals.map(mesh=>{const b=new THREE.Box3().setFromObject(mesh);return [b.min.x,b.min.z,b.max.x,b.max.z,b.max.y].map(v=>Math.round(v*1000)/1000);}),collision:Boolean(collideDesigner),shown:dressing.landscape.group.visible},
    roofs:roofs.length,roofShown:roofs.every(roof=>roof.visible),cameras:(gltf.cameras||[]).length,
    floors:levels.map(level=>({key:level.key,label:level.label,floor:level.floor})),cut:cutAt,shadows:renderer.shadowMap.enabled,
    buttons:[...bar.querySelectorAll('button')].map(b=>b.textContent),xr:!!renderer.xr.isPresenting,
    model:{meshes:modelMeshes,triangles},
    realism:{tier:tier.name,reason:tier.reason,pixelRatio:renderer.getPixelRatio(),shadowMap:sun.shadow.mapSize.x,ao:!!ao,water:!!water,waterSurfaces:surfaces.waterMeshes().length,
      kinds:{...surfaces.kinds},sky:scene.background===sky.texture,coping:presentation.children.filter(o=>o.userData.acsCoping).length,degraded,still:still?.rendering?'rendering':still?.active?'done':'idle'}})};
  // One still of the view as the owner placed it (ui/photoreal.mjs), as the approved viewer draws one.
  container.acsStill=(ratio,read)=>{if(disposed||renderer.xr.isPresenting)return null;refiner.pause();const before=renderer.getPixelRatio();
    return drawAtScale(camera,bounds,()=>{
      try{renderer.setPixelRatio(ratio);syncCeilings();renderer.render(scene,camera);return read(canvas);}finally{renderer.setPixelRatio(before);render();}
    });
  };
  // «ألبوم صور واقعية» (ui/album-views.mjs), as the approved viewer: the whole building (no cut, the roof shown) for each view.
  // Its front is the side the designer's street lies on (SITE_street), and its entrance
  // the plot's gate (SITE_gate); the sunny side only when the model has no street.
  const siteNode=name=>{let found=null;gltf.scene.traverse(object=>{if(!found&&String(object.name||'').toLowerCase()==='site_'+name)found=object;});return found;};
  const streetNode=siteNode('street'),gateNode=siteNode('gate');
  const nodeBox=node=>{if(!node)return null;const box=new THREE.Box3().setFromObject(node);return box.isEmpty()?null:box;};
  attachAlbumViews(container,{camera,render,scene:()=>{
    return {built:built.clone(),front:streetFront({street:nodeBox(streetNode),built})||new THREE.Vector3(homeDirection.x,0,homeDirection.z),gate:nodeBox(gateNode),
    ground:floor,fov:45,pools:surfaces.waterMeshes().map(mesh=>new THREE.Box3().setFromObject(mesh)),
    ...stagedAlbumInterior(albumRooms,stagingOn?furniture:[]),
    inside:insideCamera?{position:insideCamera.getWorldPosition(new THREE.Vector3()),direction:insideCamera.getWorldDirection(new THREE.Vector3())}:null};},
    prepare:()=>{const kept={cut:cutAt,roof:roofShown};setCut(null);setRoof(true);return()=>{setCut(kept.cut);setRoof(kept.roof);};}});
  return dispose;
}
