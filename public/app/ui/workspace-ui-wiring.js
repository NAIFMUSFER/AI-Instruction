/* ============================================================
   public/app/ui/workspace-ui-wiring.js
   مُستخرَج من public/index.html بـ tools/frontend_split.js (F-09).
   لا تحرّره يدوياً إن كان مولَّداً — حرّر المولّد وأعِد التوليد.
   ============================================================ */
import { COLOR_SWATCH, swatchClass } from './finish-palette.mjs';
import { attachAlbumViews, streetFront } from './album-views.mjs';
import { openPresentationBoard, boardShot, boardFurnishings, furnitureDetails } from './presentation-board.mjs';
import { __ACS_SHARED } from '../shared-state.js';
import { __ACS_LATE } from '../late-bindings.js';
import { apartmentJoinery, disposeGuestJoinery, doorCasings, fitGuestCamera, guestEntrance, guestFloorWalker, guestFocus, guestKeepSight, guestPaving, guestRenderLoop, interiorPicture, guestWalkBand, guestWalkStart, guestWalkStep, GUEST_WALK_BODY, keepGuestAboveGrade, visibleInGuestCut, warehouseDockFinish } from '../render/guest-presentation.mjs';
import { createSurfaceTextures } from '../render/surface-textures.mjs';
import { glbInImageOrder } from '../core/glb-order.mjs';
import { _sMaterialName, archDoorConnectsConfirmed, archElementById, archSharedWallBetween, archSummary, compileArchitecture, compileFls, compileMep, compileStructure, flsAudit, flsEgressFacts, flsElementById, flsRenderItems, flsRuleInputs, flsSummary, mepElementById, mepInterferences, mepRenderItems, mepRuleInputs, mepSummary, mepSystemById, structElementById, structGridToWorld, structRenderItems, structRuleInputs, structSummary, suggestStructuralGrid } from '../core/disciplines.js';
import { activeOccupancyPacks, addOccupancyClassification, aggregateRuleResults, allRules, assessCandidate, auditOccupancy, canonicalBuilding, canonicalProject, checkResultIntegrity, declareOccupancy, evaluateProject, evaluateRule, evaluateRuleSet, exportOccupancy, exportSnapshot, fragmentsOf, ingCandidate, ingRulePack, ingestAuditExport, ingestStoreIssues, modelHash, modelRevision, occClassification, occPack, occPacks, occupancyIndex, occupancyIssues, regulatoryRuleCount, resolveActiveRules, resolveOccupancy, resolveSubject, revisionDiff, ruleDefinitionHash, ruleIssues, ruleMatches, ruleSetById, ruleSets, ruleSources, snapshotResult, staleResults, suggestOccupancyFromProgram, validateRule, verifyCandidate, verifyOccupancy, verifyOccupancyPack, verifyPack } from '../core/standards.js';
import { ACS_PROJECT_CODE_CONTEXT, RoomEnvironment, ARButton, SCENE_LIMITS, acsBuildDefect, acsBuildDefects, acsCompileSummary, acsFloorIndex, acsFloorName, acsFloorOrder, acsRenderLevel, GLTFExporter, LAYER_NAMES, LAYER_ORDER, OrbitControls, THREE, VRButton, activeBuilding, addBox, attachObjects, auditEgress, buildNavGraph, buildRelationships, classifyReport, compile, detectMeta, distanceSummary, egressSummary, extractExits, findEgress, findPath, getMat, isProjectModel, knownSpaces, matCache, measurePath, navIssues, normDigits, normHex, objCoverage, objectsFromText, parseDescription, pathSummary, projectEnvelope, relationshipSummary, stampMeta, stripBidi, toProject, validateExits, validateMeasurement, validateRelationships, warehouseClearHeight, warehouseFromText, warehouseModel } from '../core/viewer.js';
import { givenKind, seedOf, stageBuilding } from '../render/staging-plan.mjs';
import { createStaging, fitPoolPlot, showRoomSurfaces } from '../render/staging.mjs';
import { createOutdoors, finishBuilding, faceSun } from '../render/outdoors.mjs';
import { createStreetBand, sidewalkEye, statedStreets, streetBandLayout } from '../render/street-band.mjs';
import { approvedBand, createSiteBand, groundRooms, siteBandLayout, siteKind } from '../render/site-band.mjs';
import { furnitureFor } from '../render/furniture-models.mjs';
import { hasUStairs, stairConnections, validateStairReport, withDefaultStairs } from '../core/stairs.mjs';
import { apartmentFromBrief, apartmentFromRevision, apartmentSample } from '../core/local-apartment.mjs';
import { villaSample } from '../core/villa-sample.mjs';
import { assumeDoors, doorsSaid, dxfNotes, readDxfPlan, roomsFromList, SIGNED_IN_PATH, storeysAr } from '../core/plan-import.mjs';
import { statedShapes, statedFeatures } from '../core/brief-program.mjs';
import { listContextDetails, withContextDetails } from '../core/context-details.mjs';
import { autoRoofLevels, carryAutoRoof, isRoofLevel, removeAutoRoof, restoreDefaultRoof, roofDisclosure, roofRemovedByUser, withDefaultRoof } from '../core/roof.mjs';
import { createTapTracker } from './tap-gesture.mjs';
import { WALK_SPEED, walkEscape, walkFinger, fingerId, walkHeading, stationaryControls } from './walk-rules.mjs';
import { attachVoiceInput } from './voice-input.mjs';
import { createNorthMarker, planNorthDeg } from '../render/north-marker.mjs';
import { nearFollows } from '../render/frame-bounds.mjs';
import { createCinema, steadyTurn } from '../render/cinema.mjs';
import { roomPlace } from '../render/room-framing.mjs';
import { buildingFileName, exportFileName } from './file-names.mjs';
import { acsReconcileCamera, acsRecoverBlackViewport } from '../generated/pbr-bridge.js';
import { VIS_CAMERA_PRESETS, VIS_MATERIALS, VIS_MODES, VIS_STATE, VIS_THEMES, applyVisualMode, checkCoordSnapshot, clearVisualMode, compileCoordination, compileVisualScene, coordClashById, coordDebugView, coordExportSnapshot, coordFilterClashes, coordReconcile, coordRuleInputs, coordSetStatus, detectTypeJS, isIndustrialProgram, pmrem, renderer, scene, sky, statusEl, su, sun, visAiEnhancementRequest, visAssetLibrary, visCheckConsistency, visCheckRenderCurrency, visControlBuffers, visElevation, visExportScene, visFloorPlan, visFrameCamera, visGeometrySignature, visInstancingPlan, visLodPlan, visMaterial, visObjectById, visObjectsByLayer, visPresentationBlock, visRenderMetadata, visRuleInputs, visSection, visSetLayerVisible, visSnapshotRequest, visValidateAsset, visValidateScene } from '../render/scene.js';



function setSun(elev,azi){globalThis.window?.ACS?.requestGuestRender?.();
  const phi=THREE.MathUtils.degToRad(90-elev),th=THREE.MathUtils.degToRad(azi);
  const v=new THREE.Vector3().setFromSphericalCoords(1,phi,th); su.sunPosition.value.copy(v);
  sun.position.copy(v).multiplyScalar(sun.userData?.guestDistance??120);
  if(sun.userData?.guestDistance){sun.position.add(sun.target.position);showGuestSky();}}
setSun(52,135);

const camera=new THREE.PerspectiveCamera(52,innerWidth/innerHeight,0.05,6000);
/* حامل اللاعب (dolly): في VR تتحكّم النظارة بالكاميرا، ونحن نحرّك الحامل */
const player=new THREE.Group(); player.name='PLAYER'; scene.add(player); player.add(camera);
const orbit=new OrbitControls(camera,renderer.domElement); orbit.enableDamping=true;
/* OrbitControls يكتب `style.touchAction='none'` على عنصره في المُنشئ — إسناد CSSOM
   لا تحجبه السياسة، لكنه يُسلسَل سمةَ style في الوثيقة المخدومة (العنصر الأخير
   الذي قاسته وظيفة CI ٣ بعد إزالة العشرة والكانفس: inlineStyleAttrs = 1).
   السلوك نفسه تحمله قاعدة `#app > canvas{touch-action:none}` في app.css، فتُزال
   السمة المُسلسَلة هنا. لا يُكتب المُنشئ هذه القيمة إلا مرّةً واحدة.
   القراءة قبل الإزالة مقصودة ومقيسة: Blink يُسلسِل سمة style كسولاً، وإزالتها
   وهي غير مُسلسَلة بعدُ تترك `style=""` قائمةً (قِيس في Chromium 141: set ثم
   removeAttribute مباشرةً ⇒ hasAttribute=true؛ set ثم getAttribute ثم
   removeAttribute ⇒ false). القراءة تُزامنها فتُزال فعلاً. */
renderer.domElement.getAttribute('style');
renderer.domElement.removeAttribute('style');
/* ---- متحكّم مشي يعمل على الحاسب والجوال (بلا Pointer Lock) ---- */
/* A walking pace (launch test round 3, L3-18: 4 m/s overshot a room in one touch): 1.6 m/s,
   the approved model's walk of a house; 🏃 and «السرعة» go faster. The pad is proportional. */
const walkState={active:false, yaw:0, pitch:0, eye:1.6, speed:WALK_SPEED, run:1, vx:0, vz:0, vy:0, feet:0, solid:null, door:null, landed:false};
function walkLook(dx,dy){
  walkState.yaw   -= dx*0.0032;
  walkState.pitch  = Math.max(-1.3, Math.min(1.3, walkState.pitch - dy*0.0032));
}
function applyWalkCamera(){
  const e=new THREE.Euler(walkState.pitch, walkState.yaw, 0, 'YXZ');
  camera.quaternion.setFromEuler(e);
}
function walkMove(dt){
  const sp=walkState.speed*walkState.run*dt;
  const fwd=new THREE.Vector3(-Math.sin(walkState.yaw),0,-Math.cos(walkState.yaw));
  const rgt=new THREE.Vector3(Math.cos(walkState.yaw),0,-Math.sin(walkState.yaw));
  const dx=(fwd.x*walkState.vz+rgt.x*walkState.vx)*sp, dz=(fwd.z*walkState.vz+rgt.z*walkState.vx)*sp;
  // Walls stop a step (launch test 2026-12-02, A-10), in steps of at most 10 cm
  // so a long frame never carries the walker across a thin wall.
  // A model redrawn mid-walk: its own walls stop the walker.
  if(walkState.solid&&walkState.model!==model){walkState.solid=walkSetup().solid;walkState.model=model;updateVis();}
  // Each 10 cm step also finds the floor there: a stair is climbed riser by riser (guestFooting.step).
  // The eye stays a step back from what rises above it ahead (L3-9, guestKeepSight).
  const tall=list=>list&&list.filter(b=>b.max.y>walkState.feet+walkState.eye);
  let boxes=walkState.solid?walkState.solid(walkState.feet):null,sight=tall(boxes);const steps=Math.max(1,Math.ceil(Math.hypot(dx,dz)/0.1)),flying=Boolean(walkState.vy);
  for(let i=0;i<steps&&(dx||dz);i++){
    const to={x:camera.position.x+dx/steps,z:camera.position.z+dz/steps};
    const aim=sight?guestKeepSight(camera.position,to,walkState.yaw,sight):to;
    const next=boxes?guestWalkStep(camera.position,aim,boxes):aim;
    const placed=flying?{x:next.x,z:next.z,feet:walkState.feet}:guestFooting.step(camera.position,next,walkState);
    camera.position.x=placed.x; camera.position.z=placed.z;
    if(placed.feet!==walkState.feet){walkState.feet=placed.feet;boxes=walkState.solid?walkState.solid(walkState.feet):null;sight=tall(boxes);}
  }
  if(flying){walkState.feet += walkState.vy*sp;walkState.landed=false;}
  else if(!walkState.landed){
    // Let go of ▲ / ▼ (or the walk's first frame): on to a floor within reach below, else it stays.
    const y=guestFooting.landing(camera.position.x,camera.position.z,walkState.feet);
    if(y!==null){walkState.feet=y;walkState.landed=true;}
  }
  // The eye: 1.6 m (the slider) above the feet; on a stair it rises and falls to it smoothly.
  const want=walkState.feet+walkState.eye,gap=want-camera.position.y;
  camera.position.y=flying||Math.abs(gap)<.002||Math.abs(gap)>1?want:camera.position.y+gap*(1-Math.exp(-dt*16));
}

let ground=null;
// Photographed surfaces of the visitor's view (render/surface-textures.mjs); made at the first visitor build.
let surfaceTextures=null;
/* مستوى الموقع/الأرض العرضي — PHASE10_FOOTPRINT_PLATE §site_plane.
   هذا المستوى وحده هو ما يمثّل قطعة الأرض: يغطّي مستطيل الموقع كاملاً ويتمركز
   عليه، ويعيش في المشهد لا في مجموعة BUILDING، فهو مستثنى بنيوياً من الحدود
   القانونية ومن التصدير ومن الكميات. ألواح أدوار المبنى فوقه لم تعد تمتدّ على
   الموقع بل على بصمة غرف كل دور. */
function ensureGround(cx,cz,size,siteRect){
  if(ground){
    surfaceTextures?.release(ground.material);   // its own generated paving is what is disposed below
    scene.remove(ground);ground.geometry.dispose();ground.material.map?.dispose();ground.material.dispose();
  }
  const sr=(Array.isArray(siteRect)&&siteRect.length===4
    &&siteRect.every(v=>Number.isFinite(Number(v)))
    &&Number(siteRect[2])>0&&Number(siteRect[3])>0)
    ?siteRect.map(Number):null;
  const sz=sr?Math.max(Number(size)||0,sr[2],sr[3]):size;
  const gx=sr?(sr[0]+sr[2]/2):cx, gz=sr?(sr[1]+sr[3]/2):cz;
  // In cells for the visitor: one square of kilometres, cut at the camera's feet, loses so much depth
  // that it covers the street and the yard that lie on it.
  const cells=window.ACS?.guest?Math.min(64,Math.ceil(sz/40)):1;
  const g=new THREE.Mesh(new THREE.PlaneGeometry(sz,sz,cells,cells),
    new THREE.MeshStandardMaterial(window.ACS?.guest?{map:guestPaving(sz),roughness:.93,metalness:0}:{color:0x2b2f36,roughness:0.95,metalness:0}));
  g.rotation.x=-Math.PI/2; g.position.set(gx,-0.1,gz); g.receiveShadow=true;
  g.name='GROUND_PLANE'; g.userData.presentation_context=true;
  g.userData.acs_site_plane={site_rect:sr,covers_site:!!sr,size_m:sz,
    policy:'PHASE10_FOOTPRINT_PLATE',separate_from_level_slabs:true,
    in_building_group:false};
  ground=g; scene.add(g);}

let model=null,registry={},floorsFound=new Set(),floorSel='all',doorMeshes=[],doorTexture=null,bounds={c:new THREE.Vector3(),r:60};
function tagOf(o){let p=o;while(p){if(p.name&&p.name.indexOf('|')>=0)return p.name;p=p.parent;}return null;}

let guestBounce=null,guestJoinery=null,guestCameraMode='exterior',guestFocusTarget=null;
/* Staging (render/staging.mjs): furniture drawn for PRESENTATION ONLY. It is built after the
   model's first frame, stands in the scene beside the model (never inside BUILDING) and is
   never saved, counted or exported. Where it draws a room's own furniture objects, their
   plain boxes are hidden for as long as it is shown; hiding it brings them back. */
let guestStaging=null,stagingOn=true,stagingHidden=new Set(),stagingLights=new Set(),stagingJob=0,stagingPending=false,stagingIllustrative=false;
function stagingState(){
  return {on:stagingOn,ready:!!guestStaging,pending:stagingPending,items:guestStaging?.stats.items||0,pieces:guestStaging?.stats.pieces||0,triangles:guestStaging?.stats.triangles||0,
    meshes:guestStaging?.stats.meshes||0,bedNote:guestStaging?.bedNote||'',illustrative:!!guestStaging&&stagingIllustrative,hidden:stagingHidden.size,lights:stagingLights.size,floors:guestStaging?.floors()||[],scheme:guestStaging?.scheme||null,night:guestStaging?.night()||0};
}
function stagingChanged(){updateVis();renderer.shadowMap.needsUpdate=true;window.dispatchEvent(new CustomEvent('acs:guest-staging',{detail:stagingState()}));}
// «ليلاً» on the visitor's tour (owner 2026-12-05, after the reference video): the sun goes
// down, the sky and the light the rooms take from it go dark, and the show's lamps light the
// rooms. The picture only: nothing in the model changes, and turning it off puts the day back
// as it was. The rooms' light from the sky is the scene's environment map, which outweighs the
// sun indoors: a darkened copy of it takes its place, made once.
let guestNight=null,nightEnvironment=null;
function nightEnv(){
  if(!nightEnvironment){
    const room=new RoomEnvironment();
    room.traverse(o=>{if(o.material){o.material.color?.multiplyScalar(.15);o.material.emissive?.multiplyScalar(.15);}if(o.isLight)o.intensity*=.15;});
    nightEnvironment=pmrem.fromScene(room,.04).texture;
    room.traverse(o=>{o.geometry?.dispose?.();o.material?.dispose?.();});
  }
  return nightEnvironment;
}
let guestSky=null,sunAsked=false;   // render/outdoors.mjs; the sun study
function showGuestSky(){guestSky?.show(!!guestNight);}
function setGuestNight(on){
  guestLight?.pause();
  if(!window.ACS?.guest||!!on===!!guestNight)return !!guestNight;
  if(on){
    const at=su.sunPosition.value,hemis=[];
    scene.traverse(o=>{if(o.isHemisphereLight)hemis.push([o,o.intensity]);});
    guestNight={environment:scene.environment,exposure:renderer.toneMappingExposure,sun:sun.intensity,hemis,
      elev:90-THREE.MathUtils.radToDeg(Math.acos(Math.min(1,Math.max(-1,at.y)))),azi:THREE.MathUtils.radToDeg(Math.atan2(at.x,at.z)),
      turbidity:su.turbidity.value,rayleigh:su.rayleigh.value,lamps:guestStaging?.night()||0};
    scene.environment=nightEnv();renderer.toneMappingExposure=1;
    setSun(-6,guestNight.azi);sun.intensity=0;su.turbidity.value=2;su.rayleigh.value=.4;
    for(const [light] of hemis)light.intensity=light===guestBounce?0.12:0.08;
    guestStaging?.setNight(1);
  }else{
    const day=guestNight;guestNight=null;
    scene.environment=day.environment;renderer.toneMappingExposure=day.exposure;
    setSun(day.elev,day.azi);sun.intensity=day.sun;su.turbidity.value=day.turbidity;su.rayleigh.value=day.rayleigh;
    for(const [light,intensity] of day.hemis)light.intensity=intensity;
    guestStaging?.setNight(day.lamps);
  }
  stagingChanged();window.ACS?.requestGuestRender?.();
  window.dispatchEvent(new CustomEvent('acs:guest-night',{detail:{night:!!guestNight}}));
  return !!guestNight;
}
function disposeStaging(){stagingJob++;stagingPending=false;if(guestStaging){guestStaging.dispose();guestStaging=null;}stagingHidden=new Set();stagingLights=new Set();stagingIllustrative=false;}
const STAGING_FULL_ITEMS=320;
function buildStaging(building,models=null){
  // An approved version's rooms are furnished on its file's floors and under its ceilings, less
  // what the file draws itself (approved-in-studio.mjs stage): nothing of it is hidden or replaced.
  const childBeds=window.ACS?.memberStudio?.childBedsFor?.(building);
  const plan=approvedShown?approvedShown.stage(building,childBeds):stageBuilding(building,{childBeds}),hidden=new Set(),given=new Set(plan.rooms.filter(r=>r.given).map(r=>r.room.level+'|'+r.room.roomId));
  (building.levels||[]).forEach((level,i)=>{
    if(level?.kind==='roof')return;
    const li=Number.isInteger(level?.index)?level.index:i;
    // Detail only the exact FURN boxes of this draft. The approved file
    // owns all its meshes. Turning staging off restores the source boxes.
    if(!approvedShown&&building.meta?.acs_item_anchor==='centre'&&registry.FURN?.meshes?.length){
      const rows=(building.floors?.[level.template]?.rooms||[]).map(r=>({...r,centred:true}));
      const y=Number.isFinite(level.elevation)?level.elevation:li*(building.floor_height||3.2);
      const detail=furnitureDetails({index:li},rows,y,registry.FURN.meshes,false);
      if(detail&&hidden.size+detail.hide.length<=360){
        plan.rooms.push(...detail.rooms);
        for(const mesh of detail.hide)hidden.add(mesh.name);
      }
    }
    for(const room of building.floors?.[level.template]?.rooms||[]){
      if(!given.has(li+'|'+(room.id||null)))continue;
      (room.objects||[]).forEach((o,oi)=>{
        const kind=givenKind(o);if(!kind)return;
        const n=Math.min(40,Math.max(1,Math.floor(+o.count||1)));
        for(let k=0;k<n;k++)hidden.add(`OBJ|F${li}|${room.id||'room'}|${o.name||kind}${oi*1000+k}`);
      });
    }
  });
  // A house-sized set (about 55,000 triangles in 18 draws) is built in full on every device; a
  // larger building follows the page's own detail level. Fixed finishing is not counted.
  const count=plan.rooms.reduce((n,r)=>n+r.items.reduce((m,i)=>m+(i.fitout?0:1),0),0)+(plan.site?.length||0);
  // the design's light points that are drawn as fittings, by the names of their plain markers
  const lights=new Set();
  for(const r of plan.rooms)for(const l of r.lights||[])lights.add(`LIGHT|F${r.room.level}|${r.room.roomId||'room'}|${l.type}${l.index}`);
  // racks drawn where a store has none of its own: the page says they are no measure of capacity
  const detail=count<=STAGING_FULL_ITEMS?1:__ACS_SHARED.DETAIL??1;
  const staging=createStaging(plan,{seed:seedOf(building?.meta?.name||''),detail,name:'PQ_GUEST_STAGING',models});
  finishBuilding(staging,building,registry,hidden,__ACS_SHARED.DETAIL,!!approvedShown);
  return {plan,detail,hidden,lights,illustrative:!!plan.illustrative,staging};
}
function scheduleStaging(){
  disposeStaging();const job=stagingJob;stagingPending=true;
  const show=built=>{
    if(job!==stagingJob){built.staging.dispose();return;}   // a newer model came while this one was prepared
    stagingPending=false;guestStaging=built.staging;stagingHidden=built.hidden;stagingLights=built.lights;stagingIllustrative=built.illustrative;scene.add(guestStaging.group);
    if(guestNight)guestStaging.setNight(1);
    stagingChanged();
    furnish(job,built.plan,built.detail);
    wantStudioLight();
  };
  const run=()=>{
    if(job!==stagingJob)return;
    // staging must never cost the visitor the model: a fault leaves the view as it was
    let built;
    try{built=buildStaging(lastBuilding);}
    catch(error){console.warn('ACS staging skipped:',error?.message||error);stagingPending=false;stagingChanged();return;}
    // its shaders are prepared off the main thread where the browser can, so the frame that
    // first draws the furniture does not wait for them; where it cannot (no parallel shader
    // compile) they are prepared here, before that frame, and nothing is logged
    let ready=null;
    try{
      if(typeof renderer.compileAsync==='function'&&renderer.extensions?.has?.('KHR_parallel_shader_compile'))ready=renderer.compileAsync(built.staging.group,camera,scene);
      else if(typeof renderer.compile==='function')renderer.compile(built.staging.group,camera,scene);
    }catch{ready=null;}
    if(ready&&typeof ready.then==='function')ready.then(()=>show(built),()=>show(built));else show(built);
  };
  // After the model's first frames, and never in the page's own opening work: the staging waits
  // for the page to finish opening (at most a few seconds) and then for the browser to be idle.
  let waited=0;
  const idle=()=>{
    if(job!==stagingJob)return;
    if(document.getElementById('acsGuestBanner')?.dataset.recovery==='pending'&&waited<6000){waited+=120;setTimeout(idle,120);return;}
    if(typeof window.requestIdleCallback==='function')window.requestIdleCallback(run,{timeout:1200});else setTimeout(run,160);
  };
  requestAnimationFrame(()=>requestAnimationFrame(()=>setTimeout(idle,0)));
}
/* The street beside the plot (render/street-band.mjs), presentation only (owner 2026-12-08): drawn
   on the sides the design states (its plot rules, its site's streets, or the entrance side the
   visitor's own words named), never on an assumed one. It stands in the scene beside the model,
   never in it: never selected, counted or exported. */
let guestStreet=null,guestSite=null,guestRoomSurfaces=null;
function disposeGuestStreet(){guestStreet?.dispose();guestStreet=null;guestSite?.dispose();guestSite=null;}
function buildGuestStreet(data,approved=null){
  disposeGuestStreet();
  // The plot inside its wall (render/site-band.mjs, owner 2026-12-11): the design's own site
  // features, its wall and gates, presentation only like the street.
  let gates=[];
  try{let layout=siteBandLayout(data?.site,groundRooms(data));
    gates=layout.gates; // keep the measured spans even when the approved file already draws the gates
    if(approved)layout=approvedBand(layout,approved.parts);
    const drawn=approved?layout.dress||layout.wall.length||layout.piers.length||layout.cars.length||layout.trees.length||layout.shrubs.length||layout.lines.length
      :layout.surfaces.length||layout.pools.length||layout.wall.length||layout.gates.length;
    if(layout.plot&&drawn){guestSite=createSiteBand(layout,{ground:approved?approved.siteTop:ground?.position.y??-.1,floor:0,finish:true});scene.add(guestSite.group);}}
  catch(error){console.warn('ACS site skipped:',error?.message||error);guestSite?.dispose();guestSite=null;}
  const w=Number(data?.site?.w)||0,d=Number(data?.site?.d)||0;
  const streets=statedStreets({site:data?.site,rules:data?.meta?.acs_plot_rules,apartment:data?.meta?.acs_apartment});
  if(!streets.length||!(w>0&&d>0))return;
  // a street must never cost the visitor the model: a fault leaves the view without it
  try{guestStreet=createStreetBand(streetBandLayout([0,0,w,d],streets,gates),{level:ground?.position.y??0});scene.add(guestStreet.group);}
  catch(error){console.warn('ACS street skipped:',error?.message||error);disposeGuestStreet();}
}
function siteState(){
  return guestSite?{shown:guestSite.group.visible&&!!guestSite.group.parent,...guestSite.group.userData.acs_site_band}:{shown:false};
}
function streetState(){
  if(!guestStreet)return {shown:false,sides:[],widths:{},sources:{},junctions:[],lamps:0,triangles:0};
  return {shown:guestStreet.group.visible&&!!guestStreet.group.parent,...guestStreet.group.userData.acs_street_band,
    bands:guestStreet.layout.bands.map(b=>({side:b.side,rect:b.rect,total:b.total})),plot:guestStreet.layout.plot};
}
// The real pieces (render/furniture-models.mjs): fetched once the drawn set is on screen, then
// the set is built again with them and put in its place. Nothing fetched (an old browser, a slow
// or data-saving link, a missing file) leaves the drawn set as it is.
function furnish(job,plan,detail){
  if(!plan)return;
  furnitureFor(plan,{detail}).then(models=>{
    if(job!==stagingJob||!guestStaging||!models.size)return;
    let built;
    try{built=buildStaging(lastBuilding,models);}catch(error){console.warn('ACS furniture skipped:',error?.message||error);return;}
    if(!built.staging.stats.pieces){built.staging.dispose();return;}
    const swap=()=>{
      if(job!==stagingJob||!guestStaging){built.staging.dispose();return;}
      const night=guestStaging.night(),old=guestStaging;
      guestStaging=built.staging;stagingHidden=built.hidden;stagingLights=built.lights;stagingIllustrative=built.illustrative;
      scene.add(guestStaging.group);old.dispose();guestStaging.setNight(night);
      stagingChanged();window.ACS?.requestGuestRender?.();
    };
    let ready=null;
    try{
      if(typeof renderer.compileAsync==='function'&&renderer.extensions?.has?.('KHR_parallel_shader_compile'))ready=renderer.compileAsync(built.staging.group,camera,scene);
      else if(typeof renderer.compile==='function')renderer.compile(built.staging.group,camera,scene);
    }catch{ready=null;}
    if(ready&&typeof ready.then==='function')ready.then(swap,swap);else swap();
  },()=>{});
}
let lastBuilding=null;
/* An approved version shown in this studio (render/approved-in-studio.mjs, owner 2026-12-17):
   its own meshes, read from the server's approved 3D file, never rebuilt here by compile(). The
   record holds them with what the studio needs to present them: build() gives them the studio's
   materials (again on a presentation rebuild, setModel(null)), stage(building) the rooms to
   furnish on the file's own floors, pieces the file's furniture boxes, release() the file's own
   materials. Null while the model shown is compiled here. */
let approvedShown=null;
/* The member's panel open over a phone's lower screen (ui/member-studio-panel.mjs, owner
   2026-12-17): the same picture drawn smaller in the screen above it, the camera where it was, so
   the model stays in view. {scale, top, base: the view offset framed before}, or null. */
let guestSqueezed=null,guestFramedBox=null;
function squeezeView(fresh){
  if(!guestSqueezed||walkState.active)return;
  if(fresh||guestSqueezed.base===undefined)guestSqueezed.base=camera.view?.enabled?{...camera.view}:null;
  const width=renderer.domElement.clientWidth||innerWidth,height=renderer.domElement.clientHeight||innerHeight;
  const b=guestSqueezed.base||{fullWidth:width,fullHeight:height,offsetX:0,offsetY:0,width,height},s=guestSqueezed.scale;
  const shift=guestSqueezed.shift??(-(guestSqueezed.top/height)*(1-s)/s);
  camera.setViewOffset(b.fullWidth,b.fullHeight,b.offsetX-b.width*(1-s)/(2*s),b.offsetY+b.height*shift,b.width/s,b.height/s);
}
function unsqueezeView(){
  const was=guestSqueezed;guestSqueezed=null;
  if(!was||walkState.active)return was;
  const b=was.base;if(b)camera.setViewOffset(b.fullWidth,b.fullHeight,b.offsetX,b.offsetY,b.width,b.height);else camera.clearViewOffset();
  return was;
}
function guestIsWarehouse(){return String(lastBuilding?.meta?.type).toLowerCase()==='warehouse';}
function guestViewState(){
  return {mode:guestCameraMode,floorKey:floorSel==='all'?null:floorSel,focusSource:guestFocusTarget?.source??null,
    orbitMaxPolar:orbit.maxPolarAngle,cameraY:camera.position.y,targetY:orbit.target.y,groundY:ground?.position.y??0,
    lookAcross:Math.hypot(camera.position.x-orbit.target.x,camera.position.z-orbit.target.z),focusClear:guestFocusTarget?.seen??null,night:!!guestNight};
}
function guestViewport(){
  const width=renderer.domElement.clientWidth||innerWidth,height=renderer.domElement.clientHeight||innerHeight;
  const panel=document.getElementById('left')?.getBoundingClientRect();
  const banner=document.getElementById('acsGuestBanner')?.getBoundingClientRect();
  const dock=document.getElementById('panelToggle')?.getBoundingClientRect();
  // the line of room names (ui/guest-tour.mjs) sits under the building in these views
  const tour=document.getElementById('guestTour'),line=tour&&!tour.hidden?tour.getBoundingClientRect():null;
  const under=Math.max(width<=820&&dock?.height?height-dock.top+8:0,line?.height?height-line.top+8:0);
  return {width,height,right:width>820&&panel?.width?Math.max(0,width-panel.left):0,
    top:Math.min(banner?.bottom||0,height*.24),bottom:Math.max(0,Math.min(under,height*.4))};
}
function guestFrame(){
  const box=new THREE.Box3(),part=new THREE.Box3(),viewport=guestViewport();
  // On a phone the villa can fill the width before either end of its wall is visible.
  // Fit only the boundary delivered with the approved model, not the context street,
  // an empty site plane or a garden. Retain the full height of the visible building.
  const fitWall=approvedShown&&viewport.width<=820&&!orbit.autoRotate&&!guestFocusTarget&&
    (guestCameraMode==='exterior'||guestCameraMode==='aerial'||guestCameraMode==='cutaway'&&floorSel==='F0');
  const wall=fitWall?new THREE.Box3():null;
  model.updateMatrixWorld(true);
  for(const layer of Object.values(registry)){
    if(!layer.visible)continue;
    for(const mesh of layer.meshes){
      if(!mesh.visible)continue;
      const approved=mesh.userData.acs_approved;
      if(approved?.site&&!(wall&&approved.name?.startsWith('SITE|boundary_wall|')))continue;
      part.setFromObject(mesh);
      if(!Number.isFinite(part.min.x+part.min.y+part.min.z+part.max.x+part.max.y+part.max.z))continue;
      // A rejected bounds outlier must not regain control via a preset.
      if(part.distanceToPoint(bounds.c)>bounds.r*1.5)continue;
      if(approved?.site)wall.union(part);else box.union(part);
    }
  }
  if(box.isEmpty())return;
  if(guestRoomSurfaces?.pools&&guestCameraMode==='cutaway'&&floorSel==='F0'&&!orbit.autoRotate)fitPoolPlot(box,lastBuilding?.site);
  if(wall&&!wall.isEmpty()){
    // A stray long wall must not zoom the scene out past twice the building diagonal.
    const size=new THREE.Vector3(),diagonal=box.getSize(size).length();
    if(wall.union(box).getSize(size).length()<=2*diagonal)box.copy(wall);
  }
  guestFramedBox=guestFocusTarget?.box||box;
  // The front is the drawn street's entrance side where one is drawn (the same side), else as before.
  fitGuestCamera(guestFocusTarget?.box||box,orbit.autoRotate?'tour':guestCameraMode,camera,orbit,viewport,ground?.position.y??0,
    guestStreet?.layout.streets[0]?.side||lastBuilding?.meta?.acs_apartment?.street_edge);
  squeezeView(true);
  if(guestFocusTarget?.position){
    camera.position.copy(guestFocusTarget.position);orbit.target.copy(guestFocusTarget.target);orbit.update();
  }else if(guestStreet&&guestCameraMode==='street'&&!orbit.autoRotate){
    // «مستوى الشارع» stands on the far sidewalk of the street it looks from, when the building
    // is still whole in the picture from there (else it stays as far back as it was framed)
    const eye=sidewalkEye(guestStreet.layout,camera.position,orbit.target,ground?.position.y??0);
    if(eye){camera.position.copy(eye);orbit.update();}
  }
}
// A furnished room is entered where it is best seen (render/room-framing.mjs, the cinematic view's
// own choice); a porch, a rack aisle and an empty room keep the place guestFocus gave them.
function placeInRoom(focus,blocked){
  const [floor,id]=String(focus.source).split('|'),level=lastBuilding?.levels?.find(l=>'F'+l?.index===floor);
  const room=level&&lastBuilding.floors?.[level.template]?.rooms?.find(r=>r?.id===id&&Array.isArray(r.rect));
  if(focus.approach||!room||!stagingOn||!guestStaging)return;
  const height=Number(level.height)||Number(lastBuilding.floor_height)||3.2,base=Number.isFinite(level.elevation)?level.elevation:level.index*height;
  const place=roomPlace(room,{base,height:Number(room.height)||height,pieces:[...guestStaging.colliders,...guestStaging.hanging||[]].filter(p=>p.floor===floor),...interiorPicture(camera,guestViewport())});
  if(!place||blocked(place.position[0],place.position[2],floor))return;
  focus.position.fromArray(place.position);focus.target.fromArray(place.target);
  const way=focus.target.clone().sub(focus.position).setY(0).normalize(),[x,z,w,d]=room.rect;let seen=0;
  for(;seen<30;seen+=.1){const px=focus.position.x+way.x*seen,pz=focus.position.z+way.z*seen;if(px<x||px>x+w||pz<z||pz>z+d||blocked(px,pz,floor))break;}
  focus.seen=Math.round(seen*100)/100;
}
// guestView('interior','F1','<room id>') stands inside one named room of that storey.
function guestView(name,floorKey,roomId){
  if(!window.ACS?.guest||!model||!['exterior','street','aerial','top','cutaway','detail','interior'].includes(name))return false;
  const close=name==='detail'||name==='interior';
  // the view never stands inside a piece of staged furniture on the storey it stands on
  // and never inside a piece an approved file draws itself
  const blocked=(x,z,floor)=>!!(stagingOn&&guestStaging)&&guestStaging.colliders.some(c=>(!floor||c.floor===floor)&&x>c.minX-.3&&x<c.maxX+.3&&z>c.minZ-.3&&z<c.maxZ+.3)
    ||!!approvedShown?.pieces.some(c=>(!floor||c.floor===floor)&&x>c.minX-.3&&x<c.maxX+.3&&z>c.minZ-.3&&z<c.maxZ+.3);
  // the staged pieces of a storey, for a room seen as it is photographed (a bedroom from its bed's foot)
  const furniture=floor=>stagingOn&&guestStaging?guestStaging.colliders.filter(c=>c.floor===floor):[];
  const where=name==='interior'?{floor:typeof roomId==='string'&&roomId?floorKey:null,room:typeof roomId==='string'&&roomId?roomId:null,blocked,furniture}:null;
  const focus=close?guestFocus(model,lastBuilding,name,guestIsWarehouse(),where):null;
  if(close&&!focus)return false;
  if(where&&focus&&mode!=='cinema')placeInRoom(focus,blocked);   // the cinematic view brings its own place
  // the storey being seen before this view: one cut open, or the one a room or a door is on
  const seen=floorSel!=='all'?floorSel:/(?:^|\|)(F-?\d+)\|/.exec(guestFocusTarget?.source||'')?.[1]||null;
  guestFocusTarget=focus;
  // A preset view moves the camera off the room a card names (FM-18): the card closes with it.
  window.ACS?.guestRoomCard?.close?.();
  if(walkState.active)stopWalk();
  fly.on=false; mode='orbit'; markView('orbit'); orbit.autoRotate=false;
  if(name==='cutaway'||name==='top'){
    // «مسقط علوي» looks down into one storey cut above it, as «كشف الدور» does from the side:
    // over the whole building it showed only the roof (launch test round 3, L3-10). The storey
    // asked for, else the one being seen, else the ground storey; the line of names under it
    // chooses another.
    const available=acsFloorOrder(floorsFound);
    const asked=available.includes(floorKey)?floorKey:name==='top'&&available.includes(seen)?seen:null;
    floorSel=asked||(available.includes('F0')?'F0':available[0]||'all');
  }else floorSel='all';
  guestCameraMode=name;
  for(const button of document.querySelectorAll('#floors [data-floor]')){
    button.classList.toggle('active',button.dataset.floor===floorSel);
    button.setAttribute('aria-pressed',String(button.dataset.floor===floorSel));
  }
  // «ليلاً» lasts outside too: the building by night, its rooms lit behind the windows (launch
  // test round 3, L3-20: it went off on the way out, and there was no night outside)
  // the room names show (or go) before the view is framed above them
  try{window.ACS?.guestTour?.sync?.();}catch{}
  updateVis();guestFrame();
  window.dispatchEvent(new CustomEvent('acs:guest-view',{detail:guestViewState()}));return true;
}
function setModel(data){
  // المرحلة 2: يقبل مشروعاً أو مبنى — يعرض المبنى النشط بلا أي تغيير في العارض
  if(isProjectModel(data)){ const ab=activeBuilding(data); if(ab) data=ab; }
  const incoming = data || lastBuilding;
  if(!incoming) return;
  // A presentation rebuild (null: the textures, the detail level, the headset) of an approved
  // version shown here gives its own meshes the studio's materials again: never compile().
  const approved=data?null:approvedShown;
  /* ═══ KI-25/F-43 · يُبنى الجديد قبل أن يُهدَم القديم ══════════════════════
     كان الترتيب معكوساً: يُحرَّر المشهد القديم وتُتلَف خاماته كلّها، **ثم**
     يُستدعى compile. فاستثناءٌ واحد فيه — غرفةٌ بلا rect مثلاً — يترك
     المستخدم أمام نافذة فارغة بلا نموذج قديم يعود إليه ولا رسالة، لأن
     `lastBuilding` كان قد صار النموذجَ المعطوب في السطر الذي سبق. حتى
     `setModel(null)` بعدها (تغيير مستوى التفصيل، إطفاء الخامات) يعيد رمي
     الاستثناء نفسه: الصفحة تبقى معطّلة حتى تُحدَّث.
     الآن: البناء أوّلاً على خاماتٍ جديدة، والتراجع معرَّف — إن رمى compile
     عادت الخامات القديمة كما كانت والمشهد لم يُمَسّ، ثم يصعد الاستثناء إلى
     حاجز التطبيق ليُصنَّف. ولا يصير النموذج الجديد هو `lastBuilding` إلّا
     بعد أن يُبنى فعلاً. */
  const _prevMats={};
  for(const k in matCache){ _prevMats[k]=matCache[k]; delete matCache[k]; }
  let _next;
  try{
    if(approved) _next=approved.build();
    else _next=compile(incoming);
  }catch(e){
    for(const k in matCache) delete matCache[k];
    for(const k in _prevMats) matCache[k]=_prevMats[k];
    throw e;
  }
  adoptModel(_next,_prevMats,data,incoming,approved);
}
/* An approved version (render/approved-in-studio.mjs): its meshes are built by record.build()
   on fresh materials, by the same rule as setModel (the old scene is retired only once the new
   one is built; a fault puts the old materials back), then adopted as any model is. */
function showApprovedModel(record){
  if(!record||typeof record.build!=='function'||typeof record.stage!=='function'||!record.building)throw new TypeError('APPROVED_MODEL_INVALID');
  const _prevMats={};
  for(const k in matCache){ _prevMats[k]=matCache[k]; delete matCache[k]; }
  let _next;
  try{
    _next=record.build();
  }catch(e){
    for(const k in matCache) delete matCache[k];
    for(const k in _prevMats) matCache[k]=_prevMats[k];
    throw e;
  }
  adoptModel(_next,_prevMats,record.building,record.building,record);
  return true;
}
function approvedModelState(){
  if(!approvedShown)return null;
  let meshes=0;approvedShown.group.traverse(o=>{if(o.isMesh)meshes++;});
  return {revision_id:approvedShown.revisionId,meshes,shown:model===approvedShown.group,pools:approvedShown.pools};
}
/* Everything after a model's meshes exist (setModel's «adopt»): the old scene retired, the
   layers and storeys registered, the camera, ground and sun reconciled, the visitor's
   presentation (joinery, street, staging, photographed surfaces) and the status line.
   _next: the new BUILDING group; _prevMats: the materials it replaced; data: the new model, or
   null for a presentation rebuild; incoming: the model shown; approved: the approved record
   when the meshes are an approved version's (showApprovedModel), else null. */
function adoptModel(_next,_prevMats,data,incoming,approved=null){
  // Every successful rebuild retires the old meshes, including presentation
  // rebuilds. Remove palette handlers that still capture those mesh identities.
  // Query locally: initial model application can precede infoEl's declaration.
  const retiredInfo=document.getElementById('info');
  if(retiredInfo){retiredInfo.replaceChildren();retiredInfo.style.display='none';}
  window.ACS?.guestRoomCard?.retire?.();
  // The inspector can own a highlight after the card has closed. Its
  // wireframe belongs to the old project and sits outside the model.
  window.__ACS_VIEWPORT_SELECTION?.clearHighlight?.();
  guestRoomSurfaces?.dispose();guestRoomSurfaces=null;
  // Reset the floor filter only for a new model; null is a presentation rebuild.
  if(data) floorSel='all';
  if(data){
    // Measurement marks and hints belong to the previous scene, not the incoming project.
    if(lastBuilding&&lastBuilding!==data&&document.getElementById('measHUD')?.style.display==='block')setTool('none');
    lastBuilding=data;
    if(approvedShown&&approvedShown!==approved){ try{ approvedShown.release(); }catch(e){} }
    approvedShown=approved;
    if(approved){
      // A saved, approved version is not the visitor's draft: nothing marks it as a change to
      // save on this device, and the autosave stops until the visitor's own model returns.
      if(window.ACS) window.ACS.guestAutosaveReady=false;
      try{ window.ACS?.guestTour?.sync?.(); }catch(e){}
    }
    else window.ACS?.guestWorkspace?.modelChanged?.();
  }
  for(const k in _prevMats){ const m=_prevMats[k];
    if(m&&m.dispose){ try{ m.dispose(); }catch(e){} } }
  if(model){                                        // حرّر ذاكرة الرسوميات بعد نجاح البناء
    // an approved version's presentation rebuild keeps its own meshes: they are not released
    if(model!==_next) model.traverse(o=>{ if(o.isMesh&&o.geometry) o.geometry.dispose(); });
    scene.remove(model);
  }
  data=incoming;
  model=_next; scene.add(model);
  registry={};floorsFound=new Set();doorMeshes=[];
  model.traverse(o=>{ if(!o.isMesh)return;
    const tag=o.name||'MISC|F0|?|0'; const parts=tag.split('|');
    // An approved file's plot and site features (SITE|GROUND|plane|0, SITE|pool|…) are on no
    // storey: they stand in every view of the building, as the site band does.
    const approvedPart=o.userData?.acs_approved;
    const floor=approvedPart?.site?'SITE':parts[1];
    /* طبقة MEP تُفهرس بالتخصّص، وطبقة الحريق بفئتها، ليُظهَر كلٌّ وحده */
    const fl=o.userData&&o.userData.fls;
    const layer=(parts[0]==='MEP')?('MEP_'+parts[1])
               :((parts[0]==='FLS'&&fl)?fl.layer:parts[0]);
    const st=o.userData&&o.userData.struct, mp=o.userData&&o.userData.mep;
    const doorPair=o.userData?.acs_door_pair;
    o.userData={layer,floor,tag};
    if(doorPair)o.userData.acs_door_pair=doorPair;
    if(approvedPart)o.userData.acs_approved=approvedPart;
    if(st) o.userData.struct=st; if(mp) o.userData.mep=mp; if(fl) o.userData.fls=fl;
    const debugLayer=(layer==='STRUCT'||layer.indexOf('MEP_')===0||layer.indexOf('FLS_')===0);
    if(!debugLayer&&!approvedPart?.site) floorsFound.add(floor);   // الطبقات الهندسية ليست أدواراً
    if(!registry[layer])registry[layer]={meshes:[],visible:!debugLayer,
      color:'#'+o.material.color.getHexString()};
    registry[layer].meshes.push(o); if(layer==='DOOR')doorMeshes.push(o);
  });
  /* ═══ مصالحة الكاميرا الوحيدة المخوَّلة بعد تحميل نموذج ═══════════════════
     كان هنا: Box3().setFromObject(model) على كل شبكة في مجموعة المبنى بلا فحص
     صلاحية، ثم موضع كاميرا مشتقّ من نصف القطر — و**بلا أي إعادة ضبط لـ
     camera.near/far**، فيبقيان على قيمتَي الإنشاء 0.05 / 6000 مهما تغيّر
     النموذج. فإحداثيّة واحدة تالفة بين مئات العناصر المولَّدة (نقطة عند
     x=99999) ترفع نصف القطر من ٨٤ م إلى ٥٠ كم وتضع الكاميرا على بُعد ١٠٧ كم
     خلف مستوى قصّ ثابت عند ٦ كم: لا يتقاطع شيء، فيُمسح الإطار أسود بينما
     الواجهة حيّة وعدّادات الطبقات ممتلئة. هذا هو البلاغ الإنتاجي بالحرف.
     الآن يمرّ التأطير كلّه بعقد أمان المشهد نفسه الذي تستعمله الإعدادات. */
  const _rr=(typeof acsReconcileCamera==='function')?acsReconcileCamera():null;
  if(_rr&&_rr.bounds&&_rr.applied){
    bounds.c.set(_rr.bounds.cx,_rr.bounds.cy,_rr.bounds.cz);
    bounds.r=_rr.bounds.radius||60;
  }else{
    /* احتياط: العقد غير متاح (شجرة جزئية) — السلوك السابق حرفياً، ومع ذلك
       تُضبط مستويات القصّ حتى لا يبقى الخلل الأصلي قائماً في المسار الاحتياطي. */
    const box=new THREE.Box3().setFromObject(model);
    const s=box.getBoundingSphere(new THREE.Sphere());
    if(isFinite(s.radius)&&isFinite(s.center.x)){
      bounds.c.copy(s.center); bounds.r=s.radius||60; }
    else { bounds.c.set(0,0,0); bounds.r=60; }
    orbit.target.copy(bounds.c);
    camera.position.set(bounds.c.x+bounds.r*1.4,bounds.c.y+bounds.r*0.85,
                        bounds.c.z+bounds.r*1.4);
    camera.near=Math.max(0.05,bounds.r*0.002);
    camera.far=Math.max(200,bounds.r*8);
    camera.updateProjectionMatrix();
    orbit.update();
  }
  // ظل الشمس يغطي المبنى
  const sc=sun.shadow.camera; const R=bounds.r*1.3;
  sc.left=-R;sc.right=R;sc.top=R;sc.bottom=-R;sc.near=1;sc.far=bounds.r*6; sc.updateProjectionMatrix();
  sun.target.position.copy(bounds.c); scene.add(sun.target);
  const groundSize=window.ACS?.guest?Math.max(600,bounds.r*44):bounds.r*10;
  ensureGround(bounds.c.x,bounds.c.z,groundSize,
    [0,0,Number((data.site||{}).w)||0,Number((data.site||{}).d)||0]);
  // An approved file draws its own plot at the ground's height: the presentation ground lies
  // under it (approved.groundY), so the two never fight; the plot is never moved.
  if(approved&&Number.isFinite(approved.groundY)) ground.position.y=approved.groundY;
  buildFloors(); buildLayers(); updateVis();
  if(!window.ACS?.guest)disposeGuestStreet();
  if(window.ACS?.guest){
    // another building opens by day: the check for a black screen after it is built stays true
    if(guestNight)setGuestNight(false);
    sun.userData.guestDistance=Math.max(bounds.r*3,8);
    sun.position.copy(su.sunPosition.value).multiplyScalar(sun.userData.guestDistance).add(bounds.c);
    guestSky||=createOutdoors(scene,sky);guestSky.ground(ground.material,bounds);showGuestSky();
    if(!guestBounce){
      guestBounce=new THREE.HemisphereLight(0xf2f7ff,0xead5bf,1.05);
      guestBounce.name='PQ_GUEST_BOUNCE';guestBounce.userData.presentation_context=true;scene.add(guestBounce);
    }
    disposeGuestJoinery(guestJoinery);
    guestJoinery=guestIsWarehouse()?warehouseDockFinish(model,data):doorCasings(model,data,apartmentJoinery(model,data));scene.add(guestJoinery);
    buildGuestStreet(data,approved);
    if(!sunAsked)faceSun(setSun,guestStreet,data);
    guestRoomSurfaces=showRoomSurfaces(data,registry.FLOOR?.meshes||[],siteKind);
    scheduleStaging();
    // a pool (in a court, behind a wall) is seen from above: the first view shows it
    // (an approved file draws its pools itself: the record counts them)
    const pools=approved?approved.pools:guestSite?.counts.pools;
    // A rear basin recorded in the floor is hidden behind the roof even
    // from the high front angle. Open its own ground-floor cutaway.
    guestView(guestIsWarehouse()?'cutaway':pools?'aerial':guestRoomSurfaces?.pools?'cutaway':'exterior');
    // After this build's first frame: photographs in place of the generated surface patterns.
    surfaceTextures??=createSurfaceTextures({renderer,scene,requestRender:()=>window.ACS?.requestGuestRender?.()});
    window.ACS.surfaceTextures=surfaceTextures;
    surfaceTextures.refresh({buildingType:String(lastBuilding?.meta?.type??data?.meta?.type??'').toLowerCase()});
  }
  let n=0; model.traverse(o=>{if(o.isMesh)n++});
  const localCounts=localModelCounts(data),nz=localCounts.occupied_rooms;
  const roofCountLabel=localCounts.roof_levels?` · ${localCounts.roof_levels} سطح غير مشغول`:'';
  /* KI-26/F-46 · «تم التوليد ✓» كانت تُكتب مهما سقط من النموذج. setModel هو
     المسار المشترك (خادم · مثال · مستودع محلي · استيراد)، فالصدق يبدأ هنا. */
  // An approved version was not compiled here: the last compile's summary says nothing of it.
  let _sum=null; if(!approved){ try{ _sum=acsCompileSummary(); }catch(e){ _sum=null; } }
  const _deg=!!(_sum&&_sum.degraded);
  // Review 2026-12-08 (FM-17): the line read «تم التوليد ✓ 2326 عنصر · 139 منطقة/غرفة · 7 طبقة ·
  // 4 دور مشغول · 1 سطح غير مشغول»: counts of meshes and layers nobody building a home has a
  // use for, with nouns that did not agree with their numbers. It says what was built, in the
  // building's own words: «جاهز: 4 أدوار و8 شقق». Agreement: one and two have their own forms
  // (دور واحد، دوران), 3–10 the plural, 11–99 the singular (دورًا), 100 and more the singular
  // (arCount, at the module's top so the other counts in this file use it: audit AR-06).
  const apartmentMeta=data?.meta?.acs_apartment,warehouseMeta=String(data?.meta?.type||'').toLowerCase()==='warehouse';
  const builtWhat=arCount(localCounts.occupied_levels,['دور واحد','دوران','أدوار','دور','دورًا'])+' و'
    +(apartmentMeta?.units_total>0?arCount(apartmentMeta.units_total,['شقة واحدة','شقتان','شقق','شقة'])
      :arCount(nz,warehouseMeta?['منطقة واحدة','منطقتان','مناطق','منطقة']:['غرفة واحدة','غرفتان','غرف','غرفة']));
  statusEl.textContent=(window.ACS?.memberStudio?.preview?window.ACS.memberStudio.preview+' · ':'')+(_deg?'⚠ بُني ناقصاً: ':window.ACS?.memberStudio?.preview?'':approved?'النسخة المعتمدة: ':window.ACS?.memberStudio?.draft?'مسودة — قبل الاعتماد: ':window.ACS?.memberStudio?'مجسّم نسختك ✓ ':'جاهز: ')+builtWhat
    +(_deg?(' — سقط: '+(_sum.degradation_reasons||[]).join(' · ')):'');
  const statEl=document.getElementById('statCount');
  if(statEl) statEl.innerHTML=`<b>${n}</b> عنصر ثلاثي الأبعاد مبنيّ من <b>${nz}</b> منطقة مشغولة في الأدوار.`+roofCountLabel
    +(n>6000?' <span class="acs-warn">— خفّض «مستوى التفصيل» إن تباطأت الحركة.</span>':'');
  if(window.ACS&&window.ACS.closePanel) window.ACS.closePanel();
  showTab('model'); document.querySelectorAll('.tabs button').forEach(b=>b.classList.toggle('active',b.dataset.tab==='model'));
  /* §14: بعد إطارين من الاستقرار، إن بقي المشهد أسود مع وجود هندسة ونداءات
     رسم، تُجرّب دورة استرداد واحدة (لا حلقة) وتُسمّى الطبقة المسؤولة. */
  if(typeof acsRecoverBlackViewport==='function'){
    if(window.__ACS_RR__) window.__ACS_RR__.cycles=0;
    requestAnimationFrame(()=>requestAnimationFrame(()=>{
      if(window.ACS?.guest&&window.ACS.guestRenderStats?.()?.owner==='hidden')return;
      try{
        const rec=acsRecoverBlackViewport();
        if(rec&&rec.plan&&rec.plan.needed){
          acsFail(rec.recovered?ACS_FAIL.RENDER_POSTPROCESS_ERROR
                                :ACS_FAIL.RENDER_BLACK_VIEWPORT,
                  'attempted: '+rec.attempted.join(' > '));
          console.warn('[ACS-RENDER] black viewport with geometry — recovery:',
            rec.attempted.join(' > '), rec.recovered?('recovered at '+rec.applied_step)
              :'NOT RECOVERED');
          if(!rec.recovered&&statusEl) statusEl.textContent=
            '⚠ المشهد لا يعرض النموذج رغم بنائه — افتح الكونسول وشغّل '
            +'ACS.renderRecoveryReport() لمعرفة الطبقة المسؤولة.';
        }
      }catch(e){ console.error('[ACS-RENDER] recovery failed', e); }
    }));
  }
}

/* الأدوار */
function buildFloors(){const wrap=document.getElementById('floors');wrap.innerHTML='';
  const mk=(k,l)=>{const b=document.createElement('button');b.className='ghost';b.textContent=l;
    b.dataset.floor=k;
    if(k===floorSel)b.classList.add('active');
    b.setAttribute('aria-pressed',String(k===floorSel));
    b.onclick=()=>{if(window.ACS?.guest){guestView(k==='all'?'exterior':'cutaway',k);return;}floorSel=k;
      for(const c of wrap.querySelectorAll('[data-floor]')){c.classList.toggle('active',c===b);c.setAttribute('aria-pressed',String(c===b));}updateVis();};
    wrap.appendChild(b);};
  mk('all','الكل');
  /* ═══ KI-26/F-46 · ترتيب الأدوار طبيعيّ لا معجميّ ═══════════════════════
     كان: ‎[...floorsFound].sort()‎ — مقارنةٌ نصّية على مفاتيح مثل 'F10'، فينتج
     F0,F1,F10,F11,F2,…,F9 في كل مبنى فيه عشرة أدوار فأكثر. المستخدم يرى
     شريطاً لا يطابق مبناه، ويضغط «الدور ٢» فيقفز إلى العاشر بصرياً.
     والاسم كان ‎FLOOR_NAMES[f]||f‎ — جدولٌ يقف عند F6 (وF6 نفسه مسمّى
     «السطح» كذباً)، فما فوقه يُعرَض مفتاحاً خاماً «F7».
     الترتيب عددي من acsFloorOrder؛ واسم السطح الآن من kind الصريح
     في النموذج، لا يُستنتج من أعلى رقم أو اسم قالب. */
  acsFloorOrder(floorsFound).forEach(f=>mk(f,floorLabel(f)));
  buildLocalRoofControl(wrap);
  buildLocalStairsDisclosure(wrap);
  buildLocalContextDetailsDisclosure(wrap);}
/* Roof identity is explicit, including imported models: the highest floor is not evidence. */
function floorLabel(fkey){
  const levels=Array.isArray(lastBuilding?.levels)?lastBuilding.levels.slice(0,SCENE_LIMITS.max_levels):[];
  const level=levels.find((row,index)=>'F'+acsRenderLevel(row,index).index===fkey);
  if(!isRoofLevel(level))return acsFloorName(fkey);
  // A building roofed at several heights (a warehouse's office, hall and canopy) names each
  // roof, lowest first, as the review plan does; a single roof stays «السطح».
  const roofs=levels.filter(isRoofLevel);
  return roofs.length>1?'السطح '+(roofs.indexOf(level)+1):'السطح';
}
function localModelCounts(building){
  const counts={occupied_levels:0,occupied_rooms:0,roof_levels:0,roof_decks:0};
  const levels=Array.isArray(building?.levels)?building.levels.slice(0,SCENE_LIMITS.max_levels):[];
  for(const [index,row]of levels.entries()){
    const level=acsRenderLevel(row,index).raw;
    const rooms=building.floors?.[level.template]?.rooms||[];
    if(isRoofLevel(level)){counts.roof_levels++;counts.roof_decks+=rooms.length;}
    else {counts.occupied_levels++;counts.occupied_rooms+=rooms.length;}
  }
  return counts;
}
function localRoofState(){
  const levels=(Array.isArray(lastBuilding?.levels)?lastBuilding.levels.slice(0,SCENE_LIMITS.max_levels):[]).filter(isRoofLevel);
  return {automatic:levels.some(level=>level.auto===true),removed:roofRemovedByUser(lastBuilding),
    present:levels.length>0,disclosures:levels.map(level=>roofDisclosure(lastBuilding,level))};
}
function assertLocalRoofMutable(building){
  // The local panel cannot adjudicate a locked project. Fail closed; leave its model untouched.
  if(building?._authoring_locks&&Object.keys(building._authoring_locks).length)
    throw new Error('LOCK_CONTEXT_CHANGED');
}
/* The signed-in member's version or draft shown here (ui/member-studio.mjs) is not edited from
   its view: a change goes through the project's written edit, where its cost is confirmed. */
const MEMBER_READ_ONLY='لا يتغيّر مجسّم نسختك من هنا. اكتب التعديل ملاحظةً وانقلها إلى «تعديل بالكتابة» في مشروعك.';
function assertMemberEditable(){
  if(window.ACS?.memberStudio)throw Object.assign(new Error(MEMBER_READ_ONLY),{code:'MEMBER_READ_ONLY'});
}
function applyLocalEdit(candidate,{generated=false}={}){
  assertMemberEditable();
  assertLocalRoofMutable(lastBuilding);
  const next=generated?localGeneratedModel(candidate):carryAutoRoof(lastBuilding,candidate);
  if(next.meta?.acs_roof?.omitted)throw new Error(next.meta.acs_roof.omitted);
  if((next.levels||[]).length>SCENE_LIMITS.max_levels)throw new Error('ROOF_LEVEL_LIMIT_EXCEEDED');
  setModel(next);return next;
}
function changeLocalRoof(action){
  assertMemberEditable();
  assertLocalRoofMutable(lastBuilding);
  const next=action==='remove'?removeAutoRoof(lastBuilding):restoreDefaultRoof(lastBuilding);
  if((next.levels||[]).length>SCENE_LIMITS.max_levels)throw new Error('ROOF_LEVEL_LIMIT_EXCEEDED');
  setModel(next);
  return next;
}
/* The failure's own code (LOCAL_PROGRAM_UNSUPPORTED, ROOF_LEVEL_LIMIT_EXCEEDED…), never
   its words: the journey's «failed» step carries it (core/journey.mjs, review finding 22). */
function localFailureCode(error){
  const code=typeof error?.code==='string'?error.code:String(error?.message||'');
  return /^[A-Z][A-Z0-9_]{1,63}$/.test(code)?code:null;
}
function localGenerationError(error){
  if(error.code==='MEMBER_READ_ONLY'||error.code==='LOCAL_APARTMENT_UNSUPPORTED'||error.code==='LOCAL_WAREHOUSE_UNSUPPORTED'||error.code==='LOCAL_PROGRAM_UNSUPPORTED')return error.message;
  if(error.message==='ROOF_LEVEL_LIMIT_EXCEEDED')return 'تعذّر التوليد: الحد المدعوم 64 مستوى شاملاً السطح؛ قلّل عدد الأدوار. بقي النموذج السابق كما هو.';
  if(error.message==='LOCAL_LEVEL_LIMIT_EXCEEDED')return 'تعذّر التوليد: أدخل عدداً صحيحاً غير سالب؛ الحد المدعوم 64 مستوى شاملاً الأرضي والسطح. بقي النموذج السابق كما هو.';
  if(error.message==='LOCK_CONTEXT_CHANGED')return 'لا يمكن تعديل النموذج المحلي مع وجود نطاق مقفول.';
  if(error.message==='STAIR_RESOURCE_LIMIT')return 'تعذّر إنشاء السلالم ضمن الحد المدعوم؛ قلّل عدد الأدوار أو النوى أو حجم وصف النموذج ثم أعد المحاولة. بقي النموذج السابق كما هو.';
  if(error.message==='CONTEXT_DETAILS_RESOURCE_LIMIT')return 'تعذّر إضافة التفاصيل ضمن الحد المدعوم؛ قلّل عدد الفراغات أو العناصر ثم أعد المحاولة. بقي النموذج السابق كما هو.';
  if(error.message==='CONTEXT_DETAILS_PROVENANCE_INVALID')return 'مصدر التفاصيل الافتراضية غير صالح؛ راجع بيانات العناصر. بقي النموذج السابق كما هو.';
  if(String(error.message).startsWith('STAIR_'))return 'تعذّر عرض السلم: راجع أبعاد النواة وباب الدخول ومناسيب المستويات؛ لم نعدّل الهندسة أو نفترض وصلة بديلة. بقي النموذج السابق كما هو.';
  const roofMessages={
    ROOF_HEIGHT_NOT_SPECIFIED:'أكمل ارتفاع الدور والجدران في النموذج قبل إضافة السطح؛ لم نفترض ارتفاعاً بديلاً.',
    ROOF_HEIGHT_INVALID:'صحّح ارتفاع الدور والجدران إلى أرقام موجبة قبل إضافة السطح.',
    ROOF_LEVEL_ELEVATION_NOT_SPECIFIED:'أكمل رقم المستوى ومنسوبه المفقود قبل إضافة السطح.',
    ROOF_LEVEL_ELEVATION_INVALID:'صحّح رقم المستوى إلى عدد صحيح ومنسوبه إلى رقم صالح قبل إضافة السطح.',
    ROOF_TOP_LEVEL_HAS_NO_ROOMS:'أضف غرفاً أو مناطق ذات أبعاد صالحة إلى أعلى مستوى ليُبنى السطح على بصمتها.',
    ROOF_NO_OCCUPIED_LEVEL:'أضف مستوى مشغولاً مرتبطاً بقالب غرف قبل إضافة السطح.',
    ROOF_LEVEL_EXISTS:'يوجد سطح معلن بالفعل؛ راجعه بدلاً من إضافة سطح ثانٍ.',
    ROOF_NOT_AUTOMATIC:'لا يوجد سطح افتراضي قابل للإزالة بهذه الأداة؛ السطح المؤلف يدوياً يبقى كما هو.',
    ROOF_PREFERENCE_CONFLICT:'اختر استعادة السطح أولاً أو أزل السطح من التعديل؛ اختيارك الحالي هو إبقاء النموذج بلا سطح افتراضي.',
    ROOF_PARAPET_HEIGHT_INVALID:'صحّح ارتفاع حاجز السطح إلى رقم بين 0 و2 متر.',
    ROOF_MODEL_INVALID:'تعذّرت قراءة بيانات المبنى؛ راجع ملف النموذج قبل إضافة السطح.'
  };
  return roofMessages[error.message]||('تعذّر التعديل: '+error.message);
}
let roofViewHidden=false;
function roofFloorKeys(){
  const levels=Array.isArray(lastBuilding?.levels)?lastBuilding.levels.slice(0,SCENE_LIMITS.max_levels):[];
  return new Set(levels.map((row,index)=>isRoofLevel(row)?'F'+acsRenderLevel(row,index).index:null).filter(Boolean));
}
function syncRoofViewButton(button){
  button.textContent=roofViewHidden?'إظهار السطح':'إخفاء السطح';
  button.setAttribute('aria-pressed',String(roofViewHidden));
}
function buildLocalRoofControl(wrap){
  const state=localRoofState();
  if(!state.automatic&&!state.removed&&!state.present)return;
  const guest=!!window.ACS?.guest;
  // The member's model tools show a saved version: its roof is added from the project's own review, never here.
  // So does an approved version shown in the studio.
  const member=!!window.ACS?.memberStudio||!!approvedShown;
  const disclosure=document.createElement('p');disclosure.id='localRoofDisclosure';disclosure.className='note';
  const gaps=state.disclosures.reduce((sum,row)=>sum+row.parapet_gaps.length,0);
  disclosure.textContent=state.removed?(member?'نسختك محفوظة بلا سطح افتراضي. إضافة السطح تكون من مراجعة المخطط في مشروعك، ضمن «أدوات متقدمة».':guest?'هذه المسودة محفوظة بلا سطح افتراضي. يمكنك استعادته إلى التصميم.':'أزلت السطح الافتراضي. يبقى هذا الاختيار في المسودة المحلية حتى تستعيده.'):
    // Launch test L3-20: said to the visitor in plain words, not «ضمن النموذج… هندسته المعلنة».
    (state.automatic?'سطح افتراضي مسطّح أضفناه للعرض، وليس دورًا مستخدمًا؛ وحاجزه (الدروة) كما رُسم. ':'سطح من التصميم نفسه؛ لا يُحذف من هنا. ')
    +(gaps?`في ${gaps} من حوافّه حاجز غير مكتمل. `:'')
    +(guest&&state.present?'«إخفاء السطح» للعرض فقط؛ يبقى السطح في التصميم وفي الملفات المنزّلة. ':'')
    +(state.present?'كسوته والمكيفات والخزانات فوقه للعرض فقط، وليست في التصميم ولا في ملفاته. ':'')
    +'لم يُراجَع إنشاؤه ولا تصريف مياهه ولا عزله ولا الصعود إليه ولا مطابقته للأنظمة؛ يراجعها المكتب الهندسي.';
  if(guest){
    // Guests look inside by hiding the roof from view; the design is never edited here.
    if(state.present){
      const view=document.createElement('button');view.type='button';view.id='localRoofToggle';view.className='btn ghost acs-u-15';
      view.setAttribute('aria-describedby',disclosure.id);syncRoofViewButton(view);
      view.onclick=()=>{roofViewHidden=!roofViewHidden;syncRoofViewButton(view);updateVis();
        statusEl.textContent=roofViewHidden?'أُخفي السطح من العرض فقط؛ ما زال في التصميم.':'ظهر السطح.';};
      wrap.appendChild(view);
    }
    if(state.removed&&!member){
      // Drafts saved before this change may lack the roof: offer its return to the design.
      const restore=document.createElement('button');restore.type='button';restore.id='localRoofRestore';restore.className='btn ghost acs-u-15';
      restore.textContent='استعادة السطح الافتراضي';restore.setAttribute('aria-describedby',disclosure.id);
      restore.onclick=()=>{try{
        changeLocalRoof('restore');
        window.ACS?.setProjectPanelOpen?.(true);document.getElementById('localRoofToggle')?.focus();
      }catch(error){statusEl.textContent=localGenerationError(error);}};
      wrap.appendChild(restore);
    }
    wrap.appendChild(disclosure);
    return;
  }
  // an approved version's roof is not edited from its view
  if((state.automatic||state.removed)&&!approvedShown){
    const button=document.createElement('button');button.type='button';button.id='localRoofToggle';button.className='btn ghost acs-u-15';
    button.textContent=state.automatic?'إزالة السطح الافتراضي':'استعادة السطح الافتراضي';button.setAttribute('aria-describedby',disclosure.id);
    button.onclick=()=>{try{
      changeLocalRoof(state.automatic?'remove':'restore');
      window.ACS?.setProjectPanelOpen?.(true);document.getElementById('localRoofToggle')?.focus();
    }catch(error){statusEl.textContent=localGenerationError(error);}};
    wrap.appendChild(button);
  }
  wrap.appendChild(disclosure);
}
/* Physical stair disclosure is contextual and never authors imported geometry. */
function localStairsText(building){
  const report=building?.meta?.acs_stairs;
  // Launch test L3-20: plain words for the visitor («الخلوص الرأسي» is the height above the stair).
  // Final audit 524 (X-6): «تحقّق» takes «من»; «لم تُتحقّق قابلية» was not Arabic.
  const caveat='لم نتحقّق من سهولة المشي عليه، ولا من ارتفاع السقف فوقه، ولا من الدرابزين أو الإنشاء أو سهولة الوصول أو مطابقة الأنظمة؛ يراجعها المكتب الهندسي.';
  const messages={
    STAIR_CORE_NOT_DECLARED:'لا توجد نواة درج معلنة ومتطابقة بين المستويات؛ اسم الغرفة وحده لا ينشئ درجات.',
    STAIR_CORE_ID_NOT_SPECIFIED:'أكمل هوية نواة الدرج لربط الغرف بين المستويات.',
    STAIR_CORE_ALIGNMENT_CHANGED:'غرف النواة غير متطابقة بين المستويات؛ لم نغيّر مواضعها.',
    STAIR_AUTHORED_GEOMETRY_PRESERVED:'احتفظنا بهندسة الدرج المؤلفة؛ لم نضف درجاً افتراضياً فوقها.',
    STAIR_CORE_DIMENSION_NOT_SPECIFIED:'أكمل أبعاد النواة وسماكة الجدار قبل إنشاء الدرج.',
    STAIR_CORE_TOO_SMALL:'مساحة النواة لا تتسع للسلم المدعوم؛ لم نوسّع الغرفة أو نصغّر الدرج.',
    STAIR_ENTRY_UNSUPPORTED:'موضع باب النواة لا يطابق بسطة الدخول المدعومة؛ راجع الباب والمساحة.',
    STAIR_INSTANCE_LIMIT_EXCEEDED:'تكرار قوالب الدرج يتجاوز حد الغرف المدعوم؛ لم ننسخ القوالب أو نضف درجات جزئية.',
    STAIR_ENTRY_CHANGED:'تغيّر باب الدخول أو الوصول؛ راجع اتصاله بالبسطة قبل عرض الدرج.',
    STAIR_DEFAULT_RISE_UNSUPPORTED:'فرق المنسوب خارج نطاق السلم الافتراضي المدعوم (2.4 إلى 3.6 م).'
  };
  if(report){
    let connections;try{validateStairReport(building);connections=stairConnections(building);}
    catch(error){return 'تقرير السلالم لا يطابق الهندسة المعلنة؛ لا نعتمد العدد أو حالة التحقق الواردة فيه. '+caveat;}
    const count=connections.filter(connection=>connection.object.stair_provenance?.source==='system_default').length;
    const prefix=count?'الدرج مرسوم بين الأدوار بمقاسات افتراضية: قلبتان بينهما بسطة وسطية. ':'لم يُنشأ درج افتراضي مادي. ';
    const reasons=[...new Set(report.unsupported.map(item=>Object.hasOwn(messages,item?.code)?messages[item.code]:'توجد حالة درج غير مدعومة؛ راجع بيانات النواة.'))];
    return prefix+reasons.join(' ')+(reasons.length?' ':'')+caveat;
  }
  if(hasUStairs(building))return 'هندسة سلالم معلنة في النموذج؛ تظهر كما هي دون توليد بديل. '+caveat;
  if(localModelCounts(building).occupied_levels>1)return 'لم تُنشأ سلالم مادية تلقائياً لهذا النموذج. '+caveat;
  return '';
}
function buildLocalStairsDisclosure(wrap){
  const text=localStairsText(lastBuilding);if(!text)return;
  const note=document.createElement('p');note.id='localStairsDisclosure';note.className='note';note.textContent=text;wrap.appendChild(note);
}
function localContextDetailsText(building){
  let rows;try{rows=listContextDetails(building);}catch(error){return 'تعذّر التحقق من مصدر تفاصيل النموذج؛ لا نعتمد أعدادًا من التقرير.';}
  if(!rows.length)return '';
  const counts={column:0,railing:0,plant:0,planter:0},labels={column:'أعمدة',railing:'درابزين',plant:'نباتات',planter:'أحواض نباتات'};
  for(const row of rows)if(Object.hasOwn(counts,row.kind))counts[row.kind]++;
  return 'عناصر افتراضية ضمن النموذج: '+Object.entries(counts).filter(([,n])=>n).map(([kind,n])=>n+' '+labels[kind]).join('،')+'. افتراضات تخطيطية؛ لا تثبت كفاية إنشائية أو حماية من السقوط أو خلوصًا آمنًا. الاستيراد والاستعادة لا يضيفان هذه العناصر تلقائيًا.';
}
function buildLocalContextDetailsDisclosure(wrap){
  const text=localContextDetailsText(lastBuilding);if(!text)return;
  const note=document.createElement('p');note.id='localContextDetailsDisclosure';note.className='note';note.textContent=text;wrap.appendChild(note);
}
/* Launch test L3-20: the visitor's layer list read «إنارة MEP (تمثيل)» and part counts
   («جدران 997»). The owner (visitor or member) reads the representation layers in plain
   words; the engineering names, with their disclaimers, stay for the engineer's tools.
   The part count is the member's check of the approved model, not the visitor's. */
const OWNER_LAYER_NAMES={STRUCT:'الهيكل الإنشائي (توضيحي)',
  MEP_ELECTRICAL:'تمديدات الكهرباء (توضيحية)',MEP_LIGHTING:'نقاط الإنارة (توضيحية)',MEP_ICT:'الشبكات والاتصالات (توضيحية)',
  MEP_PLUMBING:'السباكة (توضيحية)',MEP_DRAINAGE:'الصرف (توضيحي)',MEP_HVAC:'التكييف (توضيحي)',MEP_FIRE:'أنظمة الحريق (توضيحية)',
  MEP_OTHER:'تمديدات أخرى (توضيحية)',MEP_RISER:'مناور التمديدات (توضيحية)',
  FLS_DETECTION:'كاشفات الحريق (توضيحية)',FLS_ALARM:'إنذار الحريق (توضيحي)',FLS_SUPPRESSION:'إطفاء الحريق (توضيحي)',
  FLS_FIRE_WATER:'مياه الحريق (توضيحية)',FLS_EMERGENCY_LIGHTING:'إنارة الطوارئ (توضيحية)',FLS_SIGNAGE:'لافتات المخارج (توضيحية)',
  FLS_BARRIER:'حواجز الحريق (توضيحية)',FLS_FIRE_DOOR:'أبواب الحريق (توضيحية)',FLS_ZONE:'مناطق الحريق (توضيحية)',FLS_OTHER:'سلامة أخرى (توضيحية)'};
const ownerLayerView=()=>!!(window.ACS?.guest||window.ACS?.memberStudio);
const layerName=l=>(ownerLayerView()&&OWNER_LAYER_NAMES[l])||LAYER_NAMES[l]||l;
/* الطبقات */
function buildLayers(){const wrap=document.getElementById('layers');wrap.innerHTML='';
  LAYER_ORDER.filter(l=>registry[l]).forEach(l=>{const r=registry[l];
    const row=document.createElement('div');row.className='lay';
    const cb=document.createElement('input');cb.type='checkbox';cb.checked=r.visible;
    cb.onchange=()=>{r.visible=cb.checked;updateVis();};
    const col=document.createElement('input');col.type='color';col.value=r.color;
    col.oninput=()=>{r.color=col.value;r.meshes.forEach(m=>{m.material.color.set(col.value);if(l==='DOOR'){surfaceTextures?.release(m.material);m.material.map=null;}m.material.needsUpdate=true;});};
    const nm=document.createElement('span');nm.className='nm';nm.textContent=layerName(l);
    cb.setAttribute('aria-label','إظهار طبقة '+nm.textContent);col.setAttribute('aria-label','لون طبقة '+nm.textContent);
    // Audit A11Y-10: the 15 px switch answers a press anywhere in a 24×24 area (app.css .lay-hit).
    const hit=document.createElement('label');hit.className='lay-hit';hit.append(cb);
    row.append(hit,col,nm);
    // A member's model tools run on the guest workspace too (window.ACS.guest with memberStudio).
    if(!window.ACS?.guest||window.ACS?.memberStudio){const ct=document.createElement('span');ct.className='ct';ct.textContent=r.meshes.length;row.append(ct);}
    wrap.appendChild(row);});}
function updateVis(){globalThis.window?.ACS?.requestGuestRender?.();
  // A hidden roof is a view choice only: the roof stays in the model, saves and exports.
  // Choosing the roof floor itself always shows it.
  const roofKeys=roofViewHidden&&floorSel==='all'?roofFloorKeys():null;
  const shown=floor=>(floorSel==='all'||floor===floorSel)&&!(roofKeys&&roofKeys.has(floor));
  // an opened view (a cut, one storey, the roof off) looks down into the rooms: no ceiling is drawn
  // the visitor's storey views, from the side and from above, cut the storey under its ceiling
  const guestCut=!!window.ACS?.guest&&(guestCameraMode==='cutaway'||guestCameraMode==='top');
  const opened=guestCut||floorSel!=='all'||!!roofKeys;
  for(const l in registry){const r=registry[l];
  // a store's shell opens its two near sides to a view from the side, not from above
  const cut=guestCut,warehouse=cut&&guestCameraMode==='cutaway'&&guestIsWarehouse();
  const walking=walkState.active&&l==='DOOR';   // walking, the doorways stand open (a loading dock's door stays shut)
  const staged=(l==='OBJ'||l==='FURN')&&stagingOn&&guestStaging&&stagingHidden.size>0;   // furniture the staging draws in its place
  // the design's light points the staging draws as fittings: their plain markers step aside
  // for as long as the ceiling they hang from is drawn (an opened view shows the markers)
  const fitted=l==='LIGHT'&&stagingOn&&guestStaging&&stagingLights.size>0&&!opened;
  r.meshes.forEach(m=>{m.visible=r.visible&&!(walking&&!/^dock/.test(String(m.name).split('|')[3]||''))&&(m.userData.acs_approved?.site||shown(m.userData.floor))&&(!cut||visibleInGuestCut(m.name,warehouse))&&!(staged&&stagingHidden.has(m.name))&&!(fitted&&stagingLights.has(m.name));});}
  if(guestJoinery)for(const mesh of guestJoinery.children){
    mesh.visible=registry[mesh.userData.sourceLayer]?.visible===true&&shown(mesh.userData.floor)&&!(walkState.active&&mesh.userData.sourceLayer==='DOOR');
  }
  if(guestStaging){
    // a ceiling is drawn only under a whole building with its roof on: any opened view looks down into the rooms
    const cut=opened,lit=guestStaging.night()>.02;
    for(const level of guestStaging.group.children){
      level.visible=stagingOn&&(level.userData.floor==='SITE'||shown(level.userData.floor));
      for(const mesh of level.children){
        // what hangs from a ceiling goes with it when the storey is cut open
        const here=!(cut&&mesh.userData.ceiling);
        if(mesh.userData.surface==='pool'){mesh.userData.shown=here;mesh.visible=here&&lit;}else mesh.visible=here;
      }
    }
  }
}

/* صورة الباب */
const applyAllBtn=document.getElementById('applyAll');
const texTargetEl=document.getElementById('texTarget');
const texRepeatEl=document.getElementById('texRepeat');
const photoApplied=[];                       // لتراجع التطبيق
function useDoorImage(file){const url=URL.createObjectURL(file);
  new THREE.TextureLoader().load(url,tex=>{
    globalThis.window?.ACS?.requestGuestRender?.();
    tex.colorSpace=THREE.SRGBColorSpace; tex.wrapS=tex.wrapT=THREE.RepeatWrapping; tex.anisotropy=8;
    doorTexture=tex; applyAllBtn.disabled=false;
    document.getElementById('doorbox').classList.add('hot');
    statusEl.textContent='الصورة جاهزة — اختر الطبقة واضغط «تطبيق»، أو انقر عنصراً بعينه.';});}
function applyDoorTex(m){
  if(!doorTexture)return;
  const t=doorTexture.clone(); t.needsUpdate=true;
  const rep=Math.max(0.1,+texRepeatEl.value||1); t.repeat.set(rep,rep);
  if(!m.userData._origMat) m.userData._origMat=m.material;
  m.material=m.material.clone(); m.material.map=t; m.material.bumpMap=null; m.material.normalMap=null;
  m.material.color.set(0xffffff); m.material.needsUpdate=true;
  if(photoApplied.indexOf(m)<0) photoApplied.push(m);
}
applyAllBtn.onclick=()=>{
  const layer=texTargetEl.value;
  const list=(registry[layer]&&registry[layer].meshes)||[];
  list.forEach(applyDoorTex);
  statusEl.textContent='طُبّقت الصورة على '+list.length+' عنصراً في طبقة «'+(LAYER_NAMES[layer]||layer)+'».';
};
document.getElementById('clearDoor').onclick=()=>{
  doorTexture=null; applyAllBtn.disabled=true;
  document.getElementById('doorbox').classList.remove('hot');
  photoApplied.forEach(m=>{ if(m.userData._origMat){m.material=m.userData._origMat; delete m.userData._origMat;} });
  photoApplied.length=0; statusEl.textContent='أُلغيت الصور المطبّقة.';
};
document.getElementById('doorfile').onchange=e=>{if(e.target.files[0])useDoorImage(e.target.files[0]);};
document.getElementById('texOn').onchange=e=>{
  __ACS_SHARED.USE_TEX=e.target.checked;
  statusEl.textContent=__ACS_SHARED.USE_TEX?'إعادة البناء بالخامات الواقعية…':'إعادة البناء بألوان مسطّحة…';
  setTimeout(()=>setModel(null),20);
};
document.getElementById('detailSel').onchange=e=>{
  __ACS_SHARED.DETAIL=parseFloat(e.target.value)||1;
  statusEl.textContent='إعادة البناء بمستوى تفصيل جديد…';
  setTimeout(()=>setModel(null),20);
};
/* على الأجهزة الضعيفة (جوال) نبدأ بتفصيل خفيف تلقائياً */
if(navigator.hardwareConcurrency&&navigator.hardwareConcurrency<=4||innerWidth<720){
  __ACS_SHARED.DETAIL=0.5; const ds=document.getElementById('detailSel'); if(ds) ds.value='0.5';
}

/* نقر عنصر */
const ray=new THREE.Raycaster(),mouse=new THREE.Vector2(),infoEl=document.getElementById('info');
// Orbiting or pinching ends with a click event too; only a real tap acts on the model.
const canvasTaps=createTapTracker(renderer.domElement);
renderer.domElement.addEventListener('click',ev=>{ if(walkState.active||!model)return;
  if(!canvasTaps.wasTap(ev))return;
  mouse.x=(ev.clientX/innerWidth)*2-1;mouse.y=-(ev.clientY/innerHeight)*2+1;
  ray.setFromCamera(mouse,camera);
  const hits=ray.intersectObjects([model],true).filter(h=>h.object.visible);
  if(!hits.length){infoEl.style.display='none';return;}
  const hit=hits[0], o=hit.object, t=(o.userData.tag||'').split('|');
  if(TOOL!=='none'){ addMeasurePoint(hit.point); return; }
  if(noteMode){ openNote(o, hit.point); return; }
  // Guests get the room card (details and colours) from the viewport selection.
  if(window.ACS?.guest&&!doorTexture&&window.ACS.guestRoomCard){ infoEl.style.display='none'; return; }
  infoEl.style.display='block';
  if(t[0]==='STRUCT'){ infoEl.innerHTML=structInfoCard(o); return; }
  if(t[0]==='MEP'){ infoEl.innerHTML=mepInfoCard(o); return; }
  if(t[0]==='FLS'){ infoEl.innerHTML=flsInfoCard(o); return; }
  infoEl.innerHTML=`<b>${esc(layerName(t[0]))}</b><br>الدور: ${esc(floorLabel(t[1]))} · الغرفة: ${esc(roomTitle(o.userData.tag))}`;
  if(doorTexture){applyDoorTex(o);infoEl.innerHTML+='<br><span class="acs-ok">✓ طُبّقت الصورة على هذا العنصر</span>';}
  else infoQuickColors(o);});

/* بطاقة عنصر إنشائي: حقائق النموذج فقط — لا حكم سلامة ولا كفاية ولا مطابقة.
   وإن كانت الأبعاد المرسومة احتياط عرض قيل ذلك صراحةً بدل تمريرها كقياس. */
function structInfoCard(o){
  const u=(o.userData&&o.userData.struct)||{};
  let el=null, mat=null;
  try{ const ST=compileStructure(lastBuilding,'bld_0');
       el=structElementById(ST,u.id);
       mat=el?_sMaterialName(ST,el.material_ref):null; }
  catch(e){ /* KI-26/F-46: كان ‎catch(e){}‎ فارغاً — بطاقةٌ تُعرض بلا حقائق
     النموذج تبدو «عنصراً بلا بيانات» وهي في الحقيقة «مصرِّفٌ سقط». */
    acsBuildDefect('specialization_failed','INFOCARD_STRUCT_COMPILE_FAILED','STRUCT'); }
  const L=[];
  L.push('<b>'+esc(LAYER_NAMES.STRUCT)+'</b>');
  L.push('المعرّف: '+esc(u.id||'-'));
  L.push('النوع: '+esc(u.kind||'-'));
  L.push('المصدر: '+esc((el&&el.source)||u.element_source||'unknown'));
  if(el&&el.level_id) L.push('المستوى: '+esc(el.level_id));
  if(el&&el.base_level_id) L.push('من '+esc(el.base_level_id)+' إلى '+esc(el.top_level_id||'-'));
  if(el&&el.level_ids&&el.level_ids.length) L.push('المستويات: '+esc(el.level_ids.join(' · ')));
  L.push('المادة: '+esc(mat||'غير مذكورة'));
  if(el&&el.section) L.push('المقطع: '+esc(el.section.shape)+' '+
      esc([el.section.width_m,el.section.depth_m,el.section.diameter_m]
          .filter(v=>v!==null&&v!==undefined).join('×')||'-'));
  else if(u.kind==='COLUMN'||u.kind==='BEAM') L.push('المقطع: غير مذكور');
  if(el&&el.stack) L.push('التكديس: '+esc(el.stack.state));
  L.push('<span class="acs-dim-65">هندسة العرض: '+
    (u.geometry_source==='display_fallback'
      ?'احتياط عرض — ليست قياساً إنشائياً'
      :'من النموذج')+'</span>');
  L.push('<span class="acs-dim-65">تمثيل إنشائي فقط — لا تصميم ولا أحمال ولا مطابقة كود'+
         '</span>');
  return L.join('<br>'); }
/* بطاقة عنصر MEP: حقائق النموذج فقط — لا كفاية خدمة ولا مطابقة ولا حالة سلامة.
   وإن كانت الأبعاد المرسومة احتياط عرض قيل ذلك صراحةً بدل تمريرها كمقاس. */
function mepInfoCard(o){
  const u=(o.userData&&o.userData.mep)||{};
  let el=null, sys=null;
  try{ const MP=compileMep(lastBuilding,'bld_0');
       el=mepElementById(MP,u.id);
       sys=el?mepSystemById(MP,el.system_id):null; }
  catch(e){ /* KI-26/F-46: كان ‎catch(e){}‎ فارغاً */
    acsBuildDefect('specialization_failed','INFOCARD_MEP_COMPILE_FAILED','MEP'); }
  const L=[];
  L.push('<b>'+esc(LAYER_NAMES['MEP_'+(u.discipline||'OTHER')]||'MEP')+'</b>');
  L.push('المعرّف: '+esc(u.id||'-'));
  L.push('النوع: '+esc(u.kind||'-')+(u.terminal_type?(' · '+esc(u.terminal_type)):''));
  L.push('النظام: '+esc(sys?((sys.name||sys.system_type)+' ['+sys.system_type+']'):'غير مذكور'));
  L.push('الوسيط: '+esc(sys?sys.medium:'-'));
  L.push('المصدر: '+esc((el&&el.source)||u.element_source||'unknown'));
  if(u.adapted) L.push('محوَّل من نقطة المرحلة 1 — الإسناد الأصلي: '+
    esc((el&&el.original_source)||'system_default'));
  if(el&&el.level_id) L.push('المستوى: '+esc(el.level_id));
  if(el&&el.space_id) L.push('الفراغ: '+esc(el.space_id));
  if(el&&el.routing_status) L.push('حالة التوجيه: '+esc(el.routing_status));
  if(el&&el.size) L.push('المقاس: '+esc([el.size.diameter_m,el.size.width_m,el.size.height_m]
      .filter(v=>v!==null&&v!==undefined).join('×')||'-'));
  else if(u.kind==='SEGMENT') L.push('المقاس: غير مذكور');
  L.push('<span class="acs-dim-65">هندسة العرض: '+
    (u.geometry_source==='display_fallback'
      ?'احتياط عرض — ليست مقاساً هندسياً'
      :'من النموذج')+'</span>');
  L.push('<span class="acs-dim-65">تمثيل MEP فقط — لا تصميم ولا حساب أحمال ولا كفاية '+
         'خدمة ولا مطابقة كود</span>');
  return L.join('<br>'); }
/* بطاقة عنصر حريق/سلامة: حقائق النموذج فقط — لا تغطية ولا كفاية ولا مطابقة.
   ولا يُعرض أي لون كحكم: اللون يميّز نوع العنصر لا حالته. */
function flsInfoCard(o){
  const u=(o.userData&&o.userData.fls)||{};
  let el=null;
  try{ const FL=compileFls(lastBuilding,'bld_0'); el=flsElementById(FL,u.id); }
  catch(e){ /* KI-26/F-46: كان ‎catch(e){}‎ فارغاً */
    acsBuildDefect('specialization_failed','INFOCARD_FLS_COMPILE_FAILED','FLS'); }
  const L=[];
  L.push('<b>'+esc(LAYER_NAMES[u.layer]||'حريق/سلامة')+'</b>');
  L.push('المعرّف: '+esc(u.id||'-'));
  L.push('النوع: '+esc(u.device_type||u.kind||'-'));
  L.push('المصدر: '+esc((el&&el.source)||u.element_source||'unknown'));
  if(el&&el.origin&&el.origin!=='model')
    L.push('مُشار إليه عبر: '+esc(el.origin)+' — الإسناد الأصلي: '+
      esc(el.original_source||'unknown'));
  if(el&&el.level_id) L.push('المستوى: '+esc(el.level_id));
  if(el&&el.space_id) L.push('الفراغ: '+esc(el.space_id));
  if(el&&el.indicates_exit) L.push('يشير إلى المخرج: '+esc(el.indicates_exit)+
    (el.target_resolved?'':' — الهدف غير موجود'));
  if(el&&el.rating_minutes) L.push('المقاومة: '+
    (el.rating_minutes.value===null?'غير مذكورة (لا تُستنتج)':esc(el.rating_minutes.value)+' د'));
  L.push('<span class="acs-dim-65">هندسة العرض: احتياط عرض — ليست قياساً هندسياً</span>');
  L.push('<span class="acs-dim-65">تمثيل بيانات فقط — الجهاز موجود ≠ التغطية مؤكّدة؛ '+
         'لا تصميم حريق ولا محاكاة ولا مطابقة كود</span>');
  return L.join('<br>'); }
/* لوحة ألوان سريعة داخل بطاقة العنصر: نقرة واحدة تلوّن جدران هذه الغرفة فقط */
function infoQuickColors(o){ infoEl.append(...quickColourControls(o)); }
function quickColourControls(o){
  // An approved version is a saved version: its colours are not changed from its view; nor the member's draft.
  if(approvedShown||window.ACS?.memberStudio)return [];
  const tag=o.userData.tag||'', t=tag.split('|');
  const surf = t[0]==='FLOOR' ? 'floor' : (t[0]==='WALL' ? 'wall' : 'self');
  const lbl = surf==='wall'?'لوّن جدران هذه الغرفة':(surf==='floor'?'لوّن الأرضية':'لوّن هذا العنصر');
  const wrap=document.createElement('div'); wrap.className='qcl'; wrap.textContent='🎨 '+lbl+':';
  const bar=document.createElement('div'); bar.className='qc';
  const palette=document.createElement('div'); palette.className='qc-grid';
  const more=document.createElement('details'), caption=document.createElement('summary');
  caption.textContent='كل الألوان ('+COLOR_SWATCH.length+')';
  const extra=document.createElement('div'); extra.className='qc-grid';
  more.append(caption,extra);
  const custom=document.createElement('label'); custom.className='qc-custom';
  const cst=document.createElement('input'); cst.type='color'; cst.className='acs-swatch-btn';
  cst.setAttribute('aria-label','لون مخصص'); cst.title='لون مخصص';
  custom.append(cst,'لون مخصص');
  const code=document.createElement('input'); code.type='text'; code.maxLength=7; code.dir='ltr';
  code.setAttribute('aria-label','رمز اللون السداسي'); code.autocomplete='off'; code.spellcheck=false;
  code.placeholder='#AABBCC';
  const message=document.createElement('span'); message.setAttribute('role','status');
  message.className='qc-message';
  const swatches=[];
  const source=lastBuilding;
  function indicate(hex){
    cst.value=hex; code.value=hex;
    for(const btn of swatches)btn.setAttribute('aria-pressed',String(btn.dataset.hex===hex));
  }
  function choose(hex){
    if(source!==lastBuilding||!bar.isConnected||approvedShown||window.ACS?.memberStudio)return;
    if(!/^#?[a-f0-9]{6}$/i.test(hex)){
      message.textContent='أدخل ست خانات من الأرقام أو حروف اللون.'; code.setAttribute('aria-invalid','true'); return;
    }
    hex='#'+hex.replace('#','').toLowerCase();
    const msg=applyFinish(tag,surf,hex,o);
    statusEl.textContent=msg;
    message.textContent=msg;
    if(!msg.includes('✓'))return;
    code.removeAttribute('aria-invalid');indicate(hex);
    window.ACS?.guestWorkspace?.modelChanged?.();
  }
  COLOR_SWATCH.forEach(([nm,hx],ix)=>{
    const btn=document.createElement('button');btn.type='button';btn.title=nm;
    btn.setAttribute('aria-label',nm);btn.dataset.hex=hx;
    const i=document.createElement('i'); i.className=swatchClass(ix);
    btn.append(i); btn.onclick=ev=>{ev.stopPropagation();choose(hx);};
    swatches.push(btn);(ix<6?palette:extra).append(btn);
  });
  cst.oninput=()=>choose(cst.value);
  cst.onchange=()=>{ if(cst.value!==code.value)choose(cst.value); };
  code.onchange=()=>choose(code.value.trim());
  code.onkeydown=ev=>{
    ev.stopPropagation();
    if(ev.key==='Enter'){ev.preventDefault();code.blur();}
    if(ev.key==='Escape'){code.value=cst.value;code.removeAttribute('aria-invalid');message.textContent='';}
  };
  // Looking up a finish must not detach a shared template just by opening a card.
  const level=source?.levels?.find(l=>'F'+l.index===t[1]);
  const room=source?.floors?.[level?.template]?.rooms?.find(r=>String(r.id)===t[2]);
  const saved=surf==='wall'?room?.wall_color:surf==='floor'?room?.floor_color:null;
  const initial=normHex(saved)||('#'+(o.material?.color?.getHexString?.()||'ffffff'));
  indicate(initial.toLowerCase());
  bar.append(palette,more,custom,code,message);
  return [wrap,bar];
}

/* ========================= محرّك الألوان والتشطيبات (فوري · بلا خادم) ========================= */
const AR_COLORS={
  'اخضر':'#22c55e','أخضر':'#22c55e','خضراء':'#22c55e','خضر':'#22c55e','green':'#22c55e',
  'زيتوني':'#6b8e23','زيتي':'#6b8e23','فستقي':'#a7d129','نعناعي':'#7fd1ae','زمردي':'#0f9d58',
  'احمر':'#e11d48','أحمر':'#e11d48','حمراء':'#e11d48','red':'#e11d48','عنابي':'#7b1f2b','خمري':'#7b1f2b',
  'وردي':'#f472b6','زهري':'#f472b6','pink':'#f472b6','برتقالي':'#f97316','orange':'#f97316',
  'ازرق':'#2563eb','أزرق':'#2563eb','زرقاء':'#2563eb','blue':'#2563eb','سماوي':'#38bdf8','لبني':'#8ecae6',
  'كحلي':'#1e293b','نيلي':'#3730a3','تركوازي':'#14b8a6','فيروزي':'#14b8a6',
  'اصفر':'#facc15','أصفر':'#facc15','صفراء':'#facc15','yellow':'#facc15','ذهبي':'#d4af37','gold':'#d4af37',
  'بني':'#6b4423','brown':'#6b4423','خشبي':'#7a4a22','بيج':'#e3d5b8','beige':'#e3d5b8','كريمي':'#f2e8d5',
  'رمادي':'#8b8f96','رصاصي':'#6b7280','gray':'#8b8f96','grey':'#8b8f96','فضي':'#c0c4cc',
  'ابيض':'#f5f5f2','أبيض':'#f5f5f2','بيضاء':'#f5f5f2','white':'#f5f5f2',
  'اسود':'#17181b','أسود':'#17181b','سوداء':'#17181b','black':'#17181b',
  'بنفسجي':'#8b5cf6','موف':'#a78bfa','purple':'#8b5cf6','ليلكي':'#c4b5fd',
  'ترابي':'#a89078','رملي':'#dcc9a6','شمبانيا':'#e8d9bd'
};
function detectColor(txt){
  const s=stripBidi(String(txt||''));
  const hx=s.match(/#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b/);
  if(hx) return normHex(hx[0]);
  // أطول اسم لون مطابق أولاً، مع احترام حدود الكلمة والسوابق العربية (ال/بال/و…)
  const keys=Object.keys(AR_COLORS).sort((a,b)=>b.length-a.length);
  const AL='\\u0621-\\u064a';
  for(const k of keys){
    const esc=k.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
    const re=new RegExp('(^|[^'+AL+'\\w])(?:ال|بال|لل|كال|وال|و|ب|ل)?'+esc+'(?:ة|ه|ا|ين|ات)?([^'+AL+'\\w]|$)');
    if(re.test(' '+s+' ')) return shadeBy(AR_COLORS[k], s);
  }
  return null;
}
function shadeBy(hex,s){
  let f=0;
  if(/فاتح|لايت|light/.test(s)) f=0.35;
  if(/غامق|داكن|غامقة|dark/.test(s)) f=-0.3;
  if(!f) return hex;
  const n=parseInt(hex.slice(1),16); let r=(n>>16)&255,g=(n>>8)&255,b=n&255;
  const mix=v=>Math.round(f>0? v+(255-v)*f : v*(1+f));
  r=mix(r);g=mix(g);b=mix(b);
  return '#'+[r,g,b].map(v=>v.toString(16).padStart(2,'0')).join('');
}
function detectSurface(txt){
  const s=stripBidi(String(txt||''));
  if(/سقف|السقف|ceiling/.test(s)) return 'ceiling';
  if(/ارضي|أرضي|الارض|الأرض|بلاط|سيراميك|باركيه|floor/.test(s)) return 'floor';
  if(/جدار|الجدار|جدران|حائط|حيطان|الحيطان|wall/.test(s)) return 'wall';
  if(/باب|الباب|door/.test(s)) return 'self';
  return null;
}

/* يفصل قالب الدور إذا كان مشتركاً بين عدّة أدوار، حتى لا يتلوّن باقي الأدوار */
function isolateTemplate(fkey){
  if(!lastBuilding) return null;
  const idx=parseInt(String(fkey).replace(/[^0-9]/g,''),10);
  const lvl=(lastBuilding.levels||[]).find(l=>+l.index===idx);
  if(!lvl) return null;
  const shared=(lastBuilding.levels||[]).filter(l=>l.template===lvl.template).length>1;
  if(shared){
    const nt=lvl.template+'__'+fkey;
    if(!lastBuilding.floors[nt])
      lastBuilding.floors[nt]=JSON.parse(JSON.stringify(lastBuilding.floors[lvl.template]||{rooms:[]}));
    lvl.template=nt;
  }
  return lastBuilding.floors[lvl.template]||null;
}
function roomOfTag(tag){
  const t=String(tag||'').split('|'); if(t.length<3) return null;
  const fdef=isolateTemplate(t[1]); if(!fdef) return null;
  const room=(fdef.rooms||[]).find(r=>String(r.id)===t[2]);
  return room? {room:room, fkey:t[1], rid:t[2]} : null;
}
/* Owner rule 4 (2026-12-02): the customer reads the room's own name («المجلس»), not its
   identifier (level_0_majlis). The identifier stays where no name was given. */
function roomTitle(tag){
  const rr=roomOfTag(tag), name=typeof rr?.room?.name==='string'?rr.room.name.trim().slice(0,80):'';
  const id=String(tag||'').split('|')[2]||'-';
  return name||(id==='slab'?'بلاطة الدور':id);
}
function meshesOfRoom(fkey,rid,layers){
  const out=[]; if(!model) return out;
  model.traverse(o=>{ if(!o.isMesh) return;
    const t=(o.userData.tag||'').split('|');
    if(t[1]===fkey && t[2]===rid && layers.indexOf(t[0])>=0) out.push(o);
  });
  return out;
}
/* التطبيق الفوري: يغيّر المشهد الآن ويحفظ اللون في النموذج ليبقى بعد إعادة البناء */
function applyFinish(tag, surface, hex, mesh){
  if(globalThis.window?.ACS?.memberStudio)return MEMBER_READ_ONLY;
  globalThis.window?.ACS?.requestGuestRender?.();
  hex=normHex(hex); if(!hex) return 'لون غير صالح.';
  if(surface==='self'){
    if(!mesh) return 'لم يُحدَّد عنصر.';
    const base=(mesh.material&&mesh.material.userData&&mesh.material.userData.matName)||'wall';
    mesh.material=getMat(base,hex); mesh.material.needsUpdate=true;
    const rr=roomOfTag(tag), t=String(tag||'').split('|');
    if(rr && t[0]==='DOOR'){ const i=parseInt(t[3],10);
      if(rr.room.doors&&rr.room.doors[i])rr.room.doors[i].color=hex;
      const hosts=mesh.userData.acs_door_pair?.hosts;
      if(hosts){
        const template=isolateTemplate(rr.fkey);
        for(const host of hosts){
          const owner=template?.rooms?.find(r=>r.id===host.room_id);
          const door=owner?.doors?.[host.door_index];
          if(door?.id===host.door_id)door.color=hex;
        }
      }
    }
    return 'طُبّق اللون على العنصر المحدّد ✓';
  }
  const rr=roomOfTag(tag);
  if(!rr) return 'هذا العنصر ليس ضمن غرفة معرّفة — استخدم «هذا العنصر».';
  const KEY={wall:'wall_color',floor:'floor_color',ceiling:'ceiling_color'}[surface];
  rr.room[KEY]=hex;
  if(surface==='wall'){
    const ms=meshesOfRoom(rr.fkey,rr.rid,['WALL']);
    const m=getMat('wall',hex);
    ms.forEach(o=>{o.material=m;});
    return 'طُبّق اللون على '+ms.length+' جزء جدار في غرفة «'+roomTitle(tag)+'» (الدور '+floorLabel(rr.fkey)+') ✓';
  }
  // أرضية/سقف: قد لا يكون اللوح موجوداً بعد → أنشئه في مكانه
  const det=surface==='floor'?'plate':'ceil';
  let found=meshesOfRoom(rr.fkey,rr.rid,['FLOOR']).filter(o=>(o.userData.tag||'').endsWith('|'+det));
  if(found.length){ const m=getMat(surface==='floor'?'floor':'ceiling',hex); found.forEach(o=>{o.material=m;}); }
  else {
    const def={wall_h:lastBuilding.wall_h||3.0, wall_t:lastBuilding.wall_t||0.15};
    const fh=lastBuilding.floor_height||(def.wall_h+0.2);
    const idx=parseInt(rr.fkey.replace(/[^0-9]/g,''),10);
    const [x,z,w,d]=rr.room.rect; const H=rr.room.wall_h||def.wall_h, baseY=idx*fh, t=def.wall_t;
    const g=new THREE.Group();
    if(surface==='floor') addBox(g,x+w/2,baseY+0.012,z+d/2,Math.max(w-t,0.1),0.024,Math.max(d-t,0.1),
        'floor',`FLOOR|${rr.fkey}|${rr.rid}|plate`,false,hex);
    else addBox(g,x+w/2,baseY+H-0.03,z+d/2,Math.max(w-t,0.1),0.05,Math.max(d-t,0.1),
        'ceiling',`FLOOR|${rr.fkey}|${rr.rid}|ceil`,false,hex);
    while(g.children.length){ const o=g.children[0]; g.remove(o);
      o.userData={layer:'FLOOR',floor:rr.fkey,tag:o.name}; model.add(o);
      if(!registry.FLOOR) registry.FLOOR={meshes:[],visible:true,color:'#ffffff'};
      registry.FLOOR.meshes.push(o); }
    updateVis();
  }
  return 'طُبّق لون ال'+(surface==='floor'?'أرضية':'سقف')+' في غرفة «'+roomTitle(tag)+'» ✓';
}


/* ==================================================================
   أدوات المهندس: قياس · مقاطع · دراسة الشمس والظل
   ================================================================== */
let TOOL='none';                    // none | measure | area
const measure={pts:[], marks:new THREE.Group(), line:null};
scene.add(measure.marks);
const MEAS_MAT=new THREE.LineBasicMaterial({color:0x38bdf8});

function fmt(m){ return m>=1 ? m.toFixed(2)+' م' : Math.round(m*100)+' سم'; }
function clearMeasure(){
  while(measure.marks.children.length){ const o=measure.marks.children[0];
    measure.marks.remove(o); if(o.geometry)o.geometry.dispose(); }
  measure.pts=[]; setMeasureHUD('');
}
function setMeasureHUD(html){
  const el=document.getElementById('measHUD'); if(!el) return;
  el.innerHTML=html; el.style.display=html?'block':'none';
}
function addMeasurePoint(p){
  measure.pts.push(p.clone());
  const s=new THREE.Mesh(new THREE.SphereGeometry(0.09,12,10),
    new THREE.MeshBasicMaterial({color:0x38bdf8}));
  s.position.copy(p); measure.marks.add(s);

  if(TOOL==='measure'){
    if(measure.pts.length===2){
      const [a,b]=measure.pts;
      const g=new THREE.BufferGeometry().setFromPoints([a,b]);
      measure.marks.add(new THREE.Line(g,MEAS_MAT));
      const d=a.distanceTo(b);
      const dx=Math.abs(a.x-b.x), dy=Math.abs(a.y-b.y), dz=Math.abs(a.z-b.z);
      setMeasureHUD('<b>'+fmt(d)+'</b><span>أفقي '+fmt(Math.hypot(dx,dz))+
                    ' · رأسي '+fmt(dy)+'</span>');
      measure.pts=[];      // ابدأ قياساً جديداً بالنقرة التالية
      setTimeout(()=>{ if(TOOL==='measure'&&measure.marks.children.length>60) clearMeasure(); },50);
    }
  }else if(TOOL==='area'){
    const n=measure.pts.length;
    if(n>=2){
      const g=new THREE.BufferGeometry().setFromPoints(measure.pts.slice(-2));
      measure.marks.add(new THREE.Line(g,MEAS_MAT));
    }
    if(n>=3){
      let A=0; const P=measure.pts;                    // مساحة المضلّع في المستوي الأفقي
      for(let i=0;i<P.length;i++){ const q=P[(i+1)%P.length];
        A += P[i].x*q.z - q.x*P[i].z; }
      A=Math.abs(A)/2;
      let per=0; for(let i=0;i<P.length;i++){ const q=P[(i+1)%P.length];
        per+=Math.hypot(P[i].x-q.x, P[i].z-q.z); }
      setMeasureHUD('<b>'+A.toFixed(2)+' م²</b><span>'+n+' نقاط · محيط '+fmt(per)+
                    ' — انقر «مسح» للبدء من جديد</span>');
    }else setMeasureHUD('<b>—</b><span>انقر 3 نقاط على الأقل لحساب المساحة</span>');
  }
}
function setTool(t){
  TOOL=(TOOL===t)?'none':t;
  clearMeasure();
  document.querySelectorAll('#camBar button[data-tool]').forEach(b=>
    b.classList.toggle('on', b.dataset.tool===TOOL));
  if(TOOL==='measure') setMeasureHUD('<b>القياس</b><span>انقر نقطتين لقياس المسافة بينهما</span>');
  if(TOOL==='area')    setMeasureHUD('<b>المساحة</b><span>انقر أركان المساحة ثم اقرأ الناتج</span>');
  statusEl.textContent = TOOL==='none' ? 'أُوقفت أداة القياس.' :
    (TOOL==='measure' ? 'أداة القياس: انقر نقطتين.' : 'أداة المساحة: انقر الأركان.');
}

/* ── المقاطع: قصّ المبنى بمستويات لرؤية الداخل بلا دخول وضع المشي ── */
renderer.localClippingEnabled=true;
const clip={x:new THREE.Plane(new THREE.Vector3(-1,0,0),1e6),
            y:new THREE.Plane(new THREE.Vector3(0,-1,0),1e6),
            z:new THREE.Plane(new THREE.Vector3(0,0,-1),1e6), on:false};
function applyClip(){
  const planes = clip.on ? [clip.x,clip.y,clip.z] : [];
  for(const k in matCache){ const m=matCache[k];
    if(m){ m.clippingPlanes=planes; m.clipShadows=true; m.needsUpdate=true; } }
  if(model) model.traverse(o=>{ if(o.isMesh&&o.material&&!o.material.clippingPlanes)
    { o.material.clippingPlanes=planes; o.material.needsUpdate=true; } });
}
function setClip(axis,pct){
  const b=bounds, r=b.r;
  const lo={x:b.c.x-r, y:b.c.y-r, z:b.c.z-r}[axis];
  const v=lo + 2*r*(pct/100);
  clip[axis].constant = v;                       // normal سالب ⇒ يبقى ما قبل المستوي
  clip.on=true; applyClip();
  const lbl=document.getElementById('clipVal_'+axis);
  if(lbl) lbl.textContent=v.toFixed(1)+' م';
}
function resetClip(){
  clip.on=false; clip.x.constant=clip.y.constant=clip.z.constant=1e6; applyClip();
  ['x','y','z'].forEach(a=>{ const s=document.getElementById('clip_'+a); if(s)s.value=100;
    const l=document.getElementById('clipVal_'+a); if(l)l.textContent='—'; });
  statusEl.textContent='أُلغي المقطع.';
}

/* ── دراسة الشمس والظل: موضع الشمس الحقيقي بالتاريخ والوقت وخط العرض ── */
const sunStudy={lat:24.71, lon:46.68, day:172, hour:12};   // الرياض
function sunAngles(lat, dayOfYear, hour){
  const rad=Math.PI/180;
  const dec = 23.45*Math.sin(2*Math.PI*(284+dayOfYear)/365)*rad;   // الميل
  const H   = (hour-12)*15*rad;                                    // الزاوية الساعية
  const la  = lat*rad;
  const alt = Math.asin(Math.sin(la)*Math.sin(dec)+Math.cos(la)*Math.cos(dec)*Math.cos(H));
  let az = Math.atan2(-Math.sin(H)*Math.cos(dec),
                      Math.cos(la)*Math.sin(dec)-Math.sin(la)*Math.cos(dec)*Math.cos(H));
  az = (az/rad+360)%360;
  return {elev: alt/rad, azim: az};
}
function applySunStudy(){
  const a=sunAngles(sunStudy.lat, sunStudy.day, sunStudy.hour);
  const el=Math.max(a.elev, -3);
  setSun(el, a.azim);
  sun.intensity = el<=0 ? 0.05 : 1.4+2.0*Math.min(el/60,1);
  su.turbidity.value = el<12 ? 9 : 6;
  su.rayleigh.value  = el<12 ? 3.2 : 2.2;
  const d=new Date(2026,0,1); d.setDate(sunStudy.day);
  const hh=Math.floor(sunStudy.hour), mm=Math.round((sunStudy.hour-hh)*60);
  const out=document.getElementById('sunOut');
  if(out) out.innerHTML='<b>'+String(hh).padStart(2,'0')+':'+String(mm).padStart(2,'0')+'</b> · '
    + d.toLocaleDateString('ar-SA',{month:'long',day:'numeric'})
    + ' · ارتفاع الشمس <b>'+a.elev.toFixed(0)+'°</b>'
    + (a.elev<=0?' — <span class="acs-warn">بعد الغروب</span>':'');
}

/* ========================= ملاحظات المهندس (تحديد + طلب تعديل) ========================= */
let noteMode=false, notes=[], noteTarget=null, notePoint=null, noteMarkers=new THREE.Group();
scene.add(noteMarkers);
const noteModal=document.getElementById('noteModal');

function openNote(obj, point){
  noteTarget=obj; notePoint=point.clone();
  const t=(obj.userData.tag||'').split('|');
  document.getElementById('nmTarget').textContent=
    (LAYER_NAMES[t[0]]||t[0])+' · الدور: '+floorLabel(t[1])+' · الغرفة: '+roomTitle(obj.userData.tag);
  document.getElementById('nmText').value='';
  document.getElementById('nmColorMsg').textContent='';
  noteModal.classList.add('on');
  setTimeout(()=>document.getElementById('nmText').focus(),50);
}
/* لوحة الألوان السريعة داخل النافذة */
(function initSwatches(){
  const box=document.getElementById('nmSwatches'), inp=document.getElementById('nmColor');
  COLOR_SWATCH.forEach(([nm,hx],ix)=>{
    const i=document.createElement('i'); i.className=swatchClass(ix); i.title=nm;
    i.dataset.hex=hx;
    i.onclick=()=>{ inp.value=hx;
      [...box.children].forEach(c=>c.classList.remove('on')); i.classList.add('on'); };
    box.appendChild(i);
  });
})();
document.querySelectorAll('.nm-color .cbtn').forEach(b=>{
  b.onclick=()=>{
    if(!noteTarget){document.getElementById('nmColorMsg').textContent='حدّد عنصراً أولاً.';return;}
    const hex=document.getElementById('nmColor').value;
    const msg=applyFinish(noteTarget.userData.tag||'', b.dataset.surface, hex, noteTarget);
    document.getElementById('nmColorMsg').textContent=msg;
    statusEl.textContent=msg;
  };
});
function addMarker(p,idx){
  const g=new THREE.SphereGeometry(0.22,14,12);
  const m=new THREE.Mesh(g,new THREE.MeshBasicMaterial({color:0xffb020}));
  m.position.copy(p); m.name='NOTE|'+idx; noteMarkers.add(m);
  const ring=new THREE.Mesh(new THREE.RingGeometry(0.3,0.42,20),
    new THREE.MeshBasicMaterial({color:0xffb020,side:THREE.DoubleSide,transparent:true,opacity:0.7}));
  ring.position.copy(p); ring.lookAt(camera.position); noteMarkers.add(ring);
}
function renderNotes(){
  const box=document.getElementById('notesList'); box.innerHTML='';
  document.getElementById('noteCount').textContent=notes.length;
  notes.forEach((n,i)=>{
    const d=document.createElement('div'); d.className='noteItem'+(n.done?' done':'');
    d.innerHTML='<span class="del" data-i="'+i+'">✕</span><b>'+esc(n.kind)+'</b> — '+
      esc(n.room)+' ('+esc(n.layer)+')<br><span class="acs-dim-80">'+esc(n.text)+'</span>'+
      (n.done?'<br><span class="ok">✓ نُفّذ فوراً محلياً</span>':'');
    d.querySelector('.del').onclick=()=>{notes.splice(i,1);rebuildMarkers();renderNotes();};
    box.appendChild(d);
  });
}
function rebuildMarkers(){
  while(noteMarkers.children.length) noteMarkers.remove(noteMarkers.children[0]);
  notes.forEach((n,i)=>addMarker(new THREE.Vector3(n.p[0],n.p[1],n.p[2]),i));
}
document.getElementById('nmSave').onclick=()=>{
  const txt=document.getElementById('nmText').value.trim();
  if(!txt){document.getElementById('nmText').focus();return;}
  const tag=noteTarget.userData.tag||'';
  const t=tag.split('|');
  const note={kind:document.getElementById('nmKind').value, text:txt,
    layer:LAYER_NAMES[t[0]]||t[0], floor:floorLabel(t[1]), room:roomTitle(tag),
    tag:tag, p:[notePoint.x,notePoint.y,notePoint.z]};

  /* تنفيذ فوري لطلبات اللون — بلا انتظار الخادم */
  let done='';
  const hex=detectColor(txt);
  // the member's colour request stays a note, carried to his written edit
  if(hex&&!window.ACS?.memberStudio){
    let surf=detectSurface(txt);
    if(!surf) surf = (t[0]==='WALL')?'wall' : (t[0]==='FLOOR')?'floor' : 'self';
    done=applyFinish(tag, surf, hex, noteTarget);
    note.done=true; note.applied=surf+' '+hex;
  }
  notes.push(note);
  addMarker(notePoint, notes.length-1);
  noteModal.classList.remove('on'); renderNotes();
  statusEl.textContent = done ? ('✓ '+done+' — نُفّذ محلياً بلا خادم.')
    : ('أُضيفت ملاحظة ('+notes.filter(n=>!n.done).length+' بانتظار التنفيذ). '
       +(window.ACS?.memberStudio?'انقلها إلى «تعديل بالكتابة» في مشروعك لتنفيذها.'
         :window.ACS?.guest?'تنفيذها بالذكاء الاصطناعي يكون من حسابك بعد تسجيل الدخول؛ ويمكنك تصديرها الآن.'
         :'اضغط «تنفيذ التعديلات».'));
};
document.getElementById('nmCancel').onclick=()=>noteModal.classList.remove('on');

document.getElementById('bNoteMode').onclick=function(){
  noteMode=!noteMode; this.classList.toggle('active',noteMode);
  statusEl.textContent=noteMode?'وضع التعليق مفعّل — انقر أي عنصر لكتابة طلب تعديل.':'أُوقف وضع التعليق.';
};
document.getElementById('bNotesExport').onclick=()=>{
  if(!notes.length){statusEl.textContent='لا توجد ملاحظات.';return;}
  const lines=notes.map((n,i)=>(i+1)+'. ['+n.kind+'] '+n.layer+' · '+n.floor+' · '+n.room+' → '+n.text);
  const blob=new Blob([lines.join('\n')+'\n\n---\nJSON:\n'+JSON.stringify(notes,null,1)],
    {type:'text/plain;charset=utf-8'});
  const a=document.createElement('a'); a.href=URL.createObjectURL(blob);
  a.download=exportName('notes'); a.click();
};
document.getElementById('bNotesApply').onclick=async()=>{
  if(!notes.length){statusEl.textContent='أضِف ملاحظة واحدة على الأقل.';return;}
  const pend=notes.filter(n=>!n.done);
  if(!pend.length){statusEl.textContent='✓ كل الملاحظات نُفّذت فوراً محلياً — لا حاجة للخادم.';return;}
  const llm=srvURL();
  if(!llm){statusEl.textContent='محرّك الفهم غير مضبوط — الألوان والتعديلات المباشرة تعمل بلا خادم.';return;}
  if(!lastBuilding){statusEl.textContent='ولّد نموذجاً أولاً.';return;}
  statusEl.textContent='🤖 تنفيذ '+pend.length+' تعديلاً على النموذج… قد يأخذ دقائق.';
  try{
    const res=await __ACS_SHARED.acsFetchJSON('/v1/edit',{method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({building:lastBuilding, notes:pend})}, 900000);
    if(res.status!==ACS_NET.SUCCESS||!(res.body&&res.body.building))
      throw new Error(res.message+(res.request_id?(' · معرّف الطلب '+res.request_id):''));
    const data=res.body;
    setModel(data.building);
    notes=[]; rebuildMarkers(); renderNotes();
    statusEl.textContent='✓ نُفّذت التعديلات — '+(data.rooms||'?')+' غرفة · '+(data.levels||'?')+' مستوى';
  }catch(e){ statusEl.textContent='تعذّر التنفيذ: '+e.message; console.error(e); }
};

/* أوضاع */
let mode='orbit',tourT=0,real=false;
/* ── انتقال ناعم بين المناظير (يُلغى فور لمس المستخدم للمشهد) ── */
const fly={on:false,t0:0,ms:1100,p0:new THREE.Vector3(),p1:new THREE.Vector3(),
           t0v:new THREE.Vector3(),t1v:new THREE.Vector3()};
function flyTo(pos,target,ms){
  globalThis.window?.ACS?.requestGuestRender?.();
  // A visitor who asked for less motion gets the view at once, as the approved viewer does
  // (final audit 2026-12-11, A-7).
  if(renderer.xr.isPresenting||walkState.active||globalThis.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches){ camera.position.copy(pos);
    orbit.target.copy(target); orbit.update(); return; }
  fly.p0.copy(camera.position); fly.p1.copy(pos);
  fly.t0v.copy(orbit.target);   fly.t1v.copy(target);
  fly.ms=ms||1100; fly.t0=performance.now(); fly.on=true;
}
function flyStep(){
  if(!fly.on) return false;
  const k=Math.min((performance.now()-fly.t0)/fly.ms,1);
  const e=k<0.5 ? 4*k*k*k : 1-Math.pow(-2*k+2,3)/2;      // easeInOutCubic
  camera.position.lerpVectors(fly.p0,fly.p1,e);
  orbit.target.lerpVectors(fly.t0v,fly.t1v,e);
  orbit.update();
  if(k>=1) fly.on=false;
  return true;
}
renderer.domElement.addEventListener('pointerdown',()=>{fly.on=false;});
renderer.domElement.addEventListener('wheel',()=>{fly.on=false;},{passive:true});

/* ── المناظير ── */
const VIEWS={
  orbit:   {ar:'مداري',      icon:'🔄'},
  arch:    {ar:'لقطة معمارية',icon:'🏛️'},
  bird:    {ar:'عين الطائر',  icon:'🦅'},
  top:     {ar:'مسقط علوي',   icon:'⬛'},
  tour:    {ar:'جولة تلقائية',icon:'🎬'},
  walk:    {ar:'منظور شخصي', icon:'🚶'}
};
function viewPose(m){
  const c=bounds.c, r=bounds.r;
  if(m==='top')   return [new THREE.Vector3(c.x, c.y+r*2.6, c.z+0.01), c.clone()];
  if(m==='bird')  return [new THREE.Vector3(c.x-r*1.15, c.y+r*1.55, c.z+r*1.15), c.clone()];
  if(m==='arch')  // كاميرا معمارية: أفقية بارتفاع النظر، بلا ميل رأسي (خطوط رأسية مستقيمة)
    return [new THREE.Vector3(c.x, Math.max((ground?.position.y??0)+1.65,c.y-r*0.30), c.z+r*2.5),
            new THREE.Vector3(c.x, Math.max((ground?.position.y??0)+1.65,c.y-r*0.30), c.z)];
  return [new THREE.Vector3(c.x+r*1.45, c.y+r*0.80, c.z+r*1.45), c.clone()];
}
// «جولة تلقائية» turns round the whole building (L3-11). Any other view ends it.
const turnRound=steadyTurn(orbit,()=>window.ACS?.guest);
function guestTour(){
  guestView('exterior');turnRound();
  guestFrame();markView('tour');window.ACS?.requestGuestRender?.();
  return true;
}
// «عرض سينمائي» (render/cinema.mjs)
const cinema=createCinema({camera,orbit,setSun,su,frame:()=>window.ACS?.requestGuestRender?.(),
  view:(...a)=>{const ok=guestView(...a);mode='cinema';markView(mode);return ok;},
  stage:()=>({building:lastBuilding,box:guestFramedBox,viewport:guestViewport(),ground:ground?.position.y??0,warehouse:guestIsWarehouse(),
    side:guestStreet?.layout.streets[0]?.side||lastBuilding?.meta?.acs_apartment?.street_edge,pieces:guestStaging?[...guestStaging.colliders,...guestStaging.hanging||[]]:[]}),
  done:()=>{if(mode==='cinema'){mode='orbit';markView(mode);}}});
window.ACS.cinema=cinema;
const rolling=()=>mode==='tour'||mode==='cinema'&&cinema.moving();
function setMode(m){
  globalThis.window?.ACS?.requestGuestRender?.();
  if(window.ACS?.guest)orbit.autoRotate=false;
  if(m==='cinema'){if(cinema.active())cinema.stop();else if(window.ACS?.guest&&model)cinema.start();return;}
  if(window.ACS?.guest&&model&&m==='tour'){guestTour();return;}
  if(window.ACS?.guest&&model&&['arch','bird','top','orbit'].includes(m)){
    guestView({arch:'street',bird:'aerial',top:'top',orbit:'exterior'}[m]);markView(m);return;
  }
  if(m==='walk'){ mode=m; startWalk(); markView(m); return; }
  if(walkState.active) stopWalk();
  mode=m; markView(m);
  if(m==='tour'){ tourT=performance.now(); return; }
  const [p,t]=viewPose(m);
  flyTo(p,t,1100);
  statusEl.textContent='المنظور: '+(VIEWS[m]?VIEWS[m].ar:m);
}
function markView(m){
  if(m!=='cinema')cinema.stop();
  document.querySelectorAll('#camBar button[data-view]').forEach(b=>
    b.classList.toggle('on', b.dataset.view===m));
}
/* The member's model tools name every file with its version (ACS-V3-model.glb): an Arabic
   name on a blob link was saved as «download», with no extension (live 2026-11-30).
   Round 5: the visitor's files are named as the signed-in files are (ui/file-names.mjs):
   «ACS-عمارة-تجريبية-المجسم.glb», «…-ملف-المشروع.json», «…-لقطة.png», «…-ملاحظات.txt» where
   the browser keeps Arabic, else «ACS-amara-tjribia-model.glb»; the member's
   «ACS-V3-المجسم.glb» or «ACS-V3-model.glb». */
function exportName(kind){
  const member=window.ACS?.memberStudio,format={model:'glb',building:'json',view:'png',notes:'txt'}[kind];
  if(member)return exportFileName({format,version:member.version,what:{model:'model',building:'model-data',view:'view',notes:'notes'}[kind]});
  return exportFileName({format,project:buildingFileName(lastBuilding&&lastBuilding.meta),what:{model:'model',building:'project',view:'snapshot',notes:'notes'}[kind]});
}
document.getElementById('bShot').onclick=()=>{if(!guestLight?.holding())renderer.render(scene,camera);
  const a=document.createElement('a');a.download=exportName('view');a.href=renderer.domElement.toDataURL('image/png');a.click();
  statusEl.textContent='✓ حُفظت صورة العرض الحالي.';};

/* تصدير GLB — الجسر إلى Unreal Engine وبقية برامج الـ3D */
function dl(blob,name){ const u=URL.createObjectURL(blob); const a=document.createElement('a');
  a.href=u; a.download=name; a.click(); setTimeout(()=>URL.revokeObjectURL(u),4000); }
document.getElementById('bGlb').onclick=()=>{
  if(!model){statusEl.textContent='ولّد نموذجاً أولاً.';return;}
  statusEl.textContent='جارٍ تجهيز ملف GLB…';
  const nm=exportName('model');
  // The file carries the generated patterns it always carried, not the visitor's photographed surfaces.
  surfaceTextures?.suspend();
  new GLTFExporter().parse(model, res=>{
      surfaceTextures?.resume();
      // The exporter writes texture images as each finishes reading: put them in image order (task #246).
      dl(new Blob([glbInImageOrder(res)],{type:'model/gltf-binary'}), nm);
      let n=0; model.traverse(o=>{if(o.isMesh)n++;});
      statusEl.textContent='✓ صُدِّر '+nm+' — '+n+' عنصراً · جاهز لبرامج المجسّمات ثلاثية الأبعاد.';
    }, err=>{ surfaceTextures?.resume(); statusEl.textContent='تعذّر التصدير: '+err; console.error(err); },
    {binary:true, onlyVisible:false, truncateDrawRange:false});
};
document.getElementById('bJson').onclick=()=>{
  if(!lastBuilding){statusEl.textContent='ولّد نموذجاً أولاً.';return;}
  const nm=exportName('building');
  const payload=projectEnvelope(lastBuilding);   // هرمية المشروع + حقول المرحلة 1 كما هي
  dl(new Blob([JSON.stringify(payload,null,1)],{type:'application/json'}), nm);
  statusEl.textContent='✓ صُدِّرت بيانات المبنى JSON.';
};

/* مشي */
const keys={};
/* A press walks for as long as it is held, whatever the frame rate (owner 2026-12-02: on
   a software renderer a short press walked one 1/30 s step, 1 cm). A key going down at
   rest starts the walk's clock; a key let go between frames first walks the time it was
   held (walkAdvance), as the approved model's walk does (createWalker).
   A release is walked to its own time (eventTime): a slow frame holds the page a second or
   more and the key's «up» waits behind it.
   A press starts the clock when the page sees it (task #86, CI 2026-12-03 and 2026-12-06): a
   key that went down while the page was busy (the walk's first rooms drawn on a software GPU)
   started it at the key's own time, so the first frame also walked the second the page could
   show nothing: a 0.7 s press at 1 m/s lurched 2.37 m. A press the page sees only after it
   was let go (both behind one long task) walks the time it was held, once (walkRelease). */
function eventTime(e){const now=performance.now(),at=e?.timeStamp;return at>0&&at<=now&&now-at<10000?at:now;}
/* Esc leaves the walk on a computer, as ✕ does (L3-20). A field typed in, an open dialog or the
   room's card keeps it: Esc closes those first (seen before their own handlers close them).
   The rule is the signed-in viewers' too (ui/walk-rules.mjs walkEscape, launch round 4 L4-5). */
addEventListener('keydown',e=>{
  if(!walkState.active||!walkEscape(e))return;
  setMode('orbit');
},true);
addEventListener('keydown',e=>{
  if(walkState.active&&WALK_KEYS.includes(e.code)&&!keys[e.code])walkPress(e.code,e);
  keys[e.code]=true;if(walkState.active)window.ACS?.requestGuestRender?.();});
addEventListener('keyup',e=>{if(walkState.active&&keys[e.code]&&WALK_KEYS.includes(e.code))walkRelease(e.code,e);keys[e.code]=false;});
/* The walk draws only while it moves (launch test 2026-12-02): a walker standing
   still costs no frames, and a key, the pad, a look or a slider wakes it. */
const WALK_KEYS=['KeyW','KeyA','KeyS','KeyD','KeyQ','KeyE','Space','ShiftLeft','ArrowUp','ArrowDown','ArrowLeft','ArrowRight'];
/* The walk's clock: when it last walked (null at rest, and when the walk or its frames stop:
   a clock left running by a walk ended mid-step walked its next press 2 s at once). */
let walkClock=null;
function walkWake(at=performance.now()){if(walkClock===null)walkClock=at;}
/* What is held (a key, the pad, ▲ ▼): when it went down and when the page saw it. */
const walkPresses=new Map();
function walkPress(id,e){const seen=performance.now();walkPresses.set(id,{at:eventTime(e),seen});walkWake(seen);}
function walkRelease(id,e){
  const press=walkPresses.get(id),at=eventTime(e);walkPresses.delete(id);
  // Let go before the page saw it go down, the clock untouched since: the time it was held, now.
  if(press&&walkClock===press.seen&&at<press.seen){const now=performance.now();walkClock=now-Math.max(0,at-press.at);walkCatchUp(now);return;}
  walkCatchUp(at);
}
function walkRest(){walkClock=null;walkPresses.clear();}
/* Walk the time since the clock, at most 2 s, in steps of at most 1/30 s, so a slow frame
   walks as far as many fast ones and the walls and stairs meet every step. */
function walkAdvance(now){
  if(walkClock===null)walkClock=now;     // woken by a look or a slider: nothing to walk yet
  let total=Math.min(2,Math.max(0,(now-walkClock)/1000));walkClock=Math.max(walkClock,now);   // an event's time may be before a frame already walked
  do{const dt=Math.min(total,1/30);total-=dt;walkStep(dt);}while(total>1e-6);
}
function walkCatchUp(at=performance.now()){if(walkClock!==null)walkAdvance(at);window.ACS?.requestGuestRender?.();}
function walkMoving(){
  if(!walkState.active)return false;
  return WALK_KEYS.some(k=>keys[k])||walkState.joy===true||!!walkState.vy||!!walkState.tx||!!walkState.tz||
    Math.abs(walkState.vx)>1e-3||Math.abs(walkState.vz)>1e-3||
    Math.abs(camera.position.y-(walkState.feet+walkState.eye))>.002;   // the eye still rising or falling to a tread
}
// ضوء داخلي يتبع الكاميرا حتى لا تكون الغرف مظلمة أثناء المشي
/* L3-9: a lamp at the eye whose light falls off with the square of the distance (55 cd)
   burnt whatever stood within a metre and a half to plain white: a walker stopped by a wall
   saw a white screen. While walking it lights the view evenly (decay 0, startWalk): the rooms
   are as bright as before and a wall a step away keeps its colour and grain. VR keeps its own. */
const headLamp=new THREE.PointLight(0xfff2d8,0,26,2); scene.add(headLamp);
const WALK_LAMP={day:2,night:.6};

const walkHUD=document.getElementById('walkHUD');
/* Launch test 2026-12-02 (A-10): the walk began at the middle of the building,
   inside its core, on a blank view, and walked through walls; on a phone ✕ and
   🏃 sat under the bottom bar and the sliders under the top bar.
   It now begins on the entrance storey, outside the entrance door and facing it;
   the walls, windows, furniture and objects of the storey stop a step; and its
   controls keep clear of the bars around the view. */
const WALK_SOLID_LAYERS=['WALL','WINDOW','FURN','OBJ'];
const STREET_FRONT={N:{x:0,z:-1},S:{x:0,z:1},E:{x:1,z:0},W:{x:-1,z:0}};
function walkSetup(){
  const levels=(lastBuilding?.levels||[]).filter(l=>Number.isInteger(l?.index));
  const own=levels.filter(l=>l.index>=0), storey=(own.length?own:levels).slice().sort((a,b)=>a.index-b.index)[0];
  const fh=Number(lastBuilding?.floor_height)||((Number(lastBuilding?.wall_h)||3)+0.2);
  const feet=storey?(Number.isFinite(storey.elevation)?storey.elevation:storey.index*fh):0;
  const fkey=storey?'F'+storey.index:null;
  const boxes=[];
  const shut=doorMeshes.filter(mesh=>/^dock/.test(String(mesh.name).split('|')[3]||''));   // a loading dock's door stays shut
  for(const layer of [...WALK_SOLID_LAYERS,'DOCK']){const r=layer==='DOCK'?{visible:registry.DOOR?.visible,meshes:shut}:registry[layer];if(!r||!r.visible)continue;
    for(const mesh of r.meshes){if(walkStairPart(mesh))continue;   // a stair is walked on (guestFooting.step), not a wall
      if((layer==='OBJ'||layer==='FURN')&&stagingOn&&guestStaging&&stagingHidden.has(mesh.name))continue;   // drawn by the staging: its own box stands below
      const box=new THREE.Box3().setFromObject(mesh);if(!box.isEmpty()&&Number.isFinite(box.min.x+box.max.x+box.min.z+box.max.z))boxes.push(box);}}
  // the staged furniture stops a step as the model's own does (rugs and low mats do not)
  if(stagingOn&&guestStaging)for(const c of guestStaging.colliders)if(c.maxY-c.minY>.25)boxes.push(new THREE.Box3(new THREE.Vector3(c.minX,c.minY,c.minZ),new THREE.Vector3(c.maxX,c.maxY,c.maxZ)));
  let cache=null,cacheFeet=NaN;
  const solid=at=>{if(cache&&Math.abs(at-cacheFeet)<0.05)return cache;cacheFeet=at;return (cache=guestWalkBand(boxes,at));};
  const blocked=(x,z)=>guestRoomSurfaces?.waterAt(x,z,feet)||solid(feet).some(b=>x+GUEST_WALK_BODY>b.min.x&&x-GUEST_WALK_BODY<b.max.x&&z+GUEST_WALK_BODY>b.min.z&&z-GUEST_WALK_BODY<b.max.z);
  const rooms=(storey&&lastBuilding?.floors?.[storey.template]?.rooms)||[];
  const industrial=/warehouse|industrial|factory|logistic/.test(String(lastBuilding?.meta?.type||'').toLowerCase());
  const walled=room=>Array.isArray(room?.rect)&&room.rect.length===4&&room.rect.every(Number.isFinite)&&
    !(Array.isArray(room.walls)?room.walls.length===0:room.walls==='none'||room.walls==='line'||(room.walls==null&&industrial&&room.role));
  const enclosed=(x,z)=>rooms.some(room=>walled(room)&&x>room.rect[0]&&x<room.rect[0]+room.rect[2]&&z>room.rect[1]&&z<room.rect[1]+room.rect[3]);
  const doors=[];
  for(const mesh of doorMeshes){
    const [,floor,roomId,index='']=String(mesh.userData?.tag||mesh.name||'').split('|');
    if(floor!==fkey||/^dock/.test(index))continue;
    const box=new THREE.Box3().setFromObject(mesh),c=box.getCenter(new THREE.Vector3()),size=box.getSize(new THREE.Vector3());
    const room=rooms.find(r=>String(r?.id)===roomId),door=room?.doors?.[Number(index)]||{};
    doors.push({x:c.x,z:c.z,alongX:size.x>=size.z,label:[door.id,door.name,door.kind,roomId,room?.role,room?.name].filter(v=>typeof v==='string').join(' ')});
  }
  // The front is the drawn street's side where one is drawn (the villa's is south), as the first view takes it.
  const edge=guestStreet?.layout.streets[0]?.side||lastBuilding?.meta?.acs_apartment?.street_edge||lastBuilding?.meta?.street_edge;
  const front=STREET_FRONT[edge]||STREET_FRONT.N;
  const door=guestEntrance(doors,enclosed,front);
  let start=door?guestWalkStart(door,blocked):null;
  if(!start){
    // No door to the outside: from the street side of the storey, facing it.
    const fp=new THREE.Box3();rooms.forEach(r=>{if(walled(r)){fp.expandByPoint(new THREE.Vector3(r.rect[0],0,r.rect[1]));fp.expandByPoint(new THREE.Vector3(r.rect[0]+r.rect[2],0,r.rect[1]+r.rect[3]));}});
    const c=fp.isEmpty()?bounds.c.clone():fp.getCenter(new THREE.Vector3()),half=fp.isEmpty()?bounds.r:Math.abs(front.x)*(fp.max.x-fp.min.x)/2+Math.abs(front.z)*(fp.max.z-fp.min.z)/2;
    for(const d of [4,3,6,2,8]){const x=c.x+front.x*(half+d),z=c.z+front.z*(half+d);if(!blocked(x,z)){start={x,z,yaw:Math.atan2(front.x,front.z)};break;}}
    start=start||{x:c.x+front.x*(half+4),z:c.z+front.z*(half+4),yaw:Math.atan2(front.x,front.z)};
  }
  return {start,feet,solid,door:door?{label:door.label,x:door.x,z:door.z}:null};
}
// The walk's controls keep clear of the bars around the view: below the project
// bar at the top, above the phone's bottom bar, left of the desktop side panel.
function walkInsets(){
  // The bars are fixed in place (no offsetParent): drawn means a size and not hidden.
  const shown=el=>{const r=el?.getBoundingClientRect?.();if(!r||!(r.width>0&&r.height>0))return null;
    const style=getComputedStyle(el);return style.display==='none'||style.visibility==='hidden'?null:r;};
  const banner=shown(document.getElementById('acsGuestBanner'));
  const docks=['panelToggle','mobileToolsToggle'].map(id=>shown(document.getElementById(id))).filter(r=>r&&r.top>innerHeight/2);
  const panel=innerWidth>820?shown(document.getElementById('left')):null;
  return {top:banner&&banner.top<innerHeight*0.3?Math.ceil(banner.bottom):0,
    bottom:docks.length?Math.max(0,Math.ceil(innerHeight-Math.min(...docks.map(r=>r.top)))):0,
    right:panel&&panel.left>innerWidth/2?Math.ceil(innerWidth-panel.left):0};
}
function placeWalkHUD(){
  const {top,bottom,right}=walkInsets(),at=(id,prop,px)=>{const el=document.getElementById(id);if(el)el.style[prop]=px+'px';};
  at('walkOpts','top',top+12); at('joy','bottom',bottom+26); at('walkBtns','bottom',bottom+26); at('walkBtns','right',right+18);
}
function clearWalkHUD(){
  // Read before removing: Blink serialises style lazily (see the canvas above).
  for(const id of ['walkOpts','joy','walkBtns']){const el=document.getElementById(id);if(el){el.getAttribute('style');el.removeAttribute('style');}}
}
// The hint for this device: the round pad on a phone, the keys on a computer. A touch
// device is read as app.css reads it for #walkHint .walk-keys (live QA 2026-12-02: a
// phone whose primary pointer reads «fine» was shown the keys).
function walkHintText(){
  return globalThis.matchMedia?.('(pointer: coarse), (any-pointer: coarse) and (hover: none)')?.matches===true
    ?'حرّك الدائرة لتمشي · اسحب الشاشة لتنظر حولك · ▲▼ صعود ونزول · ✕ للخروج'
    :'الأسهم أو WASD للمشي والالتفات · اسحب بالفأرة لتنظر حولك · ▲▼ أو Q وE صعود ونزول · ✕ للخروج';
}
function startWalk(){
  globalThis.window?.ACS?.requestGuestRender?.();
  // A walk leaves the room a card names (FM-18): the card closes, as Esc would.
  globalThis.window?.ACS?.guestRoomCard?.close?.();
  walkRest();headLamp.decay=0;
  walkState.active=true; walkHUD.classList.add('on'); placeWalkHUD();
  document.getElementById('walkHint').textContent=walkHintText();
  orbit.enabled=false; fly.on=false;
  // A walk is of the whole building: a cut or a single storey shown before is put back.
  if(window.ACS?.guest&&(guestCameraMode==='cutaway'||floorSel!=='all')){
    guestFocusTarget=null; guestCameraMode='exterior'; floorSel='all';
    for(const button of document.querySelectorAll('#floors [data-floor]')){
      button.classList.toggle('active',button.dataset.floor==='all');button.setAttribute('aria-pressed',String(button.dataset.floor==='all'));}
    window.dispatchEvent(new CustomEvent('acs:guest-view',{detail:guestViewState()}));
  }
  const setup=walkSetup();
  walkState.feet=setup.feet; walkState.solid=setup.solid; walkState.door=setup.door; walkState.model=model;
  walkState.vx=walkState.vz=walkState.vy=0; walkState.landed=false;
  camera.clearViewOffset?.();
  camera.position.set(setup.start.x, setup.feet+walkState.eye, setup.start.z);
  // Launch round 5: it begins able to walk ahead, as the other two walks (ui/walk-rules.mjs
  // walkHeading): facing a wall nearer than the eye's 60 cm, it turns the least it must, each
  // stride met as walkMove meets it (guestKeepSight, guestWalkStep).
  const boxes=setup.solid(setup.feet),sight=boxes.filter(b=>b.max.y>setup.feet+walkState.eye);
  const stride=(at,to,yaw)=>{const aim=guestKeepSight(at,to,yaw,sight);if(aim.blocked)return null;const next=guestWalkStep(at,aim,boxes);return next.blocked?null:next;};
  walkState.yaw=walkHeading({x:setup.start.x,y:setup.feet,z:setup.start.z},setup.start.yaw,stride);
  walkState.turned=Math.atan2(Math.sin(walkState.yaw-setup.start.yaw),Math.cos(walkState.yaw-setup.start.yaw));
  walkState.pitch=0; applyWalkCamera();
  camera.fov=+document.getElementById('optFov').value; camera.updateProjectionMatrix();
  updateVis();
  if(window.ACS?.guest)window.dispatchEvent(new CustomEvent('acs:guest-walk',{detail:{active:true}}));
}
function stopWalk(){ walkState.active=false; walkState.solid=null; walkRest(); headLamp.decay=2; walkHUD.classList.remove('on'); clearWalkHUD(); orbit.enabled=true;
  camera.fov=52; camera.updateProjectionMatrix(); updateVis();
  if(window.ACS?.guest)window.dispatchEvent(new CustomEvent('acs:guest-walk',{detail:{active:false}})); }

/* النظر بالسحب (فأرة/لمس) داخل وضع المشي */
(function(){
  let last=null,id=null;   // the finger that looks round
  const el=renderer.domElement;
  const start=e=>{ if(!walkState.active||last)return; const t=walkFinger(e); id=fingerId(t); last=[t.clientX,t.clientY]; };
  const move=e=>{ const t=walkState.active&&last&&walkFinger(e,id); if(!t)return;
    walkLook(t.clientX-last[0], t.clientY-last[1]); last=[t.clientX,t.clientY]; window.ACS?.requestGuestRender?.();
    if(e.cancelable)e.preventDefault(); };
  const end=e=>{ if(walkFinger(e,id))last=null; };
  el.addEventListener('mousedown',start); addEventListener('mousemove',move); addEventListener('mouseup',end);
  el.addEventListener('touchstart',start,{passive:true});
  el.addEventListener('touchmove',move,{passive:false});
  addEventListener('touchend',end); addEventListener('touchcancel',end);
})();

/* الجويستيك */
(function(){
  const joy=document.getElementById('joy'), knob=document.getElementById('joyKnob');
  let id=null, cx=0, cy=0;
  const R=41;
  function set(dx,dy){
    const len=Math.hypot(dx,dy), k=len>R?R/len:1;
    dx*=k; dy*=k; knob.style.left=(41+dx)+'px'; knob.style.top=(41+dy)+'px';
    walkState.tx = dx/R; walkState.tz = -dy/R; walkState.joy = true; window.ACS?.requestGuestRender?.();
  }
  function reset(){ knob.style.left='41px'; knob.style.top='41px';
    walkState.tx=walkState.tz=0; walkState.joy=false; }
  function down(e){ const r=joy.getBoundingClientRect(); cx=r.left+r.width/2; cy=r.top+r.height/2;
    if(id!==null)return; const t=walkFinger(e); id=fingerId(t); if(walkState.active)walkPress('joy',e); set(t.clientX-cx,t.clientY-cy); if(e.cancelable)e.preventDefault(); }
  function mv(e){ const t=id!==null&&walkFinger(e,id); if(!t)return; set(t.clientX-cx,t.clientY-cy);
    if(e.cancelable)e.preventDefault(); }
  // its last move may come with the release (a slow frame)
  function up(e){ const t=id!==null&&walkFinger(e,id); if(!t)return; if(walkState.active){set(t.clientX-cx,t.clientY-cy);walkRelease('joy',e);} id=null; reset(); }
  joy.addEventListener('mousedown',down); addEventListener('mousemove',mv); addEventListener('mouseup',up);
  joy.addEventListener('touchstart',down,{passive:false});
  joy.addEventListener('touchmove',mv,{passive:false});
  addEventListener('touchend',up); addEventListener('touchcancel',up);
})();

/* أزرار المشي وخيارات الرؤية */
(function(){
  const hold=(id,on,off)=>{const b=document.getElementById(id);
    const s=e=>{if(walkState.active)walkPress(id,e); on(); b.classList.add('active'); window.ACS?.requestGuestRender?.(); if(e.cancelable)e.preventDefault();};
    const t=e=>{if(walkState.active&&b.classList.contains('active'))walkRelease(id,e); off(); b.classList.remove('active');};
    b.addEventListener('mousedown',s); b.addEventListener('mouseup',t); b.addEventListener('mouseleave',t);
    b.addEventListener('touchstart',s,{passive:false}); b.addEventListener('touchend',t);
    // Final audit 2026-12-11 (A-5): a focused ▲ or ▼ did nothing on Enter, and Space on ▼ made
    // the walker rise (the page reads Space as «up»). Enter and Space hold the button as a press
    // does, and stay with it; leaving the button lets it go.
    const key=e=>e.key==='Enter'||e.key===' ';
    b.addEventListener('keydown',e=>{if(!key(e))return;e.stopPropagation();if(e.repeat){if(e.cancelable)e.preventDefault();return;}s(e);});
    b.addEventListener('keyup',e=>{if(!key(e))return;e.stopPropagation();if(e.cancelable)e.preventDefault();if(b.classList.contains('active'))t(e);});
    b.addEventListener('blur',e=>{if(b.classList.contains('active'))t(e);});};
  hold('wUp',  ()=>walkState.vy= 1, ()=>walkState.vy=0);
  hold('wDown',()=>walkState.vy=-1, ()=>walkState.vy=0);
  const run=document.getElementById('wRun');
  run.onclick=()=>{ walkState.run = walkState.run>1?1:2.2; run.classList.toggle('active', walkState.run>1); };
  document.getElementById('wExit').onclick=()=>setMode('orbit');
  document.getElementById('optFov').oninput=e=>{ camera.fov=+e.target.value; camera.updateProjectionMatrix(); window.ACS?.requestGuestRender?.(); };
  document.getElementById('optEye').oninput=e=>{ walkState.eye=(+e.target.value)/100; camera.position.y=walkState.feet+walkState.eye; window.ACS?.requestGuestRender?.(); };
  document.getElementById('optSpd').oninput=e=>{ walkState.speed=+e.target.value; };
})();

/* الدرج في المشي (owner 2026-12-02: «في التجول ما يطلع الدرج»): the walker stands on the
   model's floors and on its stairs' treads and landings, and goes up and down a stair
   riser by riser, its eye 1.6 m (the eye slider) above the tread and easing to it as a
   head does. A floor is found every 10 cm along a move, so no riser is skipped on a slow
   device; a step up is at most 45 cm on a floor and 30 cm on a stair (a riser is 15 to
   19 cm), a stair's side or a flight overhead stops it, and a drop deeper than 90 cm
   (a stairwell's or a landing's edge, the end of the ground) stops it as a railing
   would; the walls stop it as before (walkSetup). While ▲ or ▼ is held the walker
   flies, as before; let go, it lands on a floor within that drop, or stays where it is.
   The approved viewer's walk follows the same rules (ui/approved-viewer.mjs). */
const WALK_STEP_UP=.45;
let walkFloors=null;
/* A tread, landing or rail of a stair: an object named a stair (stairs_…, درج, سلم). */
function walkStairPart(o){const parts=String(o?.name||'').split('|');return parts[0]==='OBJ'&&/stair|درج|سلم/i.test(parts.slice(3).join('|'));}
function walkSurfaces(){
  if(walkFloors&&walkFloors.model===model&&walkFloors.ground===ground)return walkFloors;
  const floors=[],stairs=[];
  if(ground){ground.updateMatrixWorld(true);floors.push({mesh:ground,box:new THREE.Box3().setFromObject(ground)});}
  if(model){model.updateMatrixWorld(true);model.traverse(o=>{
    if(!o.isMesh)return;const parts=String(o.name||'').split('|');
    const stair=walkStairPart(o);
    if(parts[0]!=='FLOOR'&&parts[0]!=='SITE'&&!stair)return;
    const box=new THREE.Box3().setFromObject(o);
    if(stair)stairs.push(box);
    if(stair&&Math.min(box.max.x-box.min.x,box.max.z-box.min.z)<.15)return;   // a handrail
    floors.push({mesh:o,box});
  });}
  walkFloors={model,ground,floors,stairs};return walkFloors;
}
function walkShown(o){for(let p=o;p;p=p.parent)if(p.visible===false)return false;return true;}
/* The highest shown floor or tread top at (x,z) within a step above the feet; null: none. */
function walkFloorAt(x,z,feet){
  let best=null;
  for(const {mesh,box} of walkSurfaces().floors){
    if(x<box.min.x||x>box.max.x||z<box.min.z||z>box.max.z||box.max.y>feet+WALK_STEP_UP||!walkShown(mesh))continue;
    if(best===null||box.max.y>best)best=box.max.y;
  }
  return best;
}
const guestFooting=guestFloorWalker({
  floorAt:walkFloorAt,stairs:()=>walkSurfaces().stairs,
  waterAt:(x,z,y)=>guestRoomSurfaces?.waterAt(x,z,y)
});
function walkStep(dt){
  const f=(keys.KeyW||keys.ArrowUp?1:0)-(keys.KeyS||keys.ArrowDown?1:0), s=(keys.KeyD?1:0)-(keys.KeyA?1:0);
  // The left and right arrows turn, as in the approved model's walk.
  const turn=(keys.ArrowLeft?1:0)-(keys.ArrowRight?1:0); if(turn) walkState.yaw+=turn*1.6*Math.min(dt,0.1);
  const q=(keys.KeyQ||keys.Space?1:0)-(keys.KeyE||keys.ShiftLeft?1:0);
  /* تنعيم: نقترب من السرعة المطلوبة تدريجياً فتبدو الحركة سلسة لا مفاجئة */
  if(walkState.tx===undefined){walkState.tx=0;walkState.tz=0;}
  if(f||s){ walkState.tz=f; walkState.tx=s; }
  else if(!walkState.joy){ const decay=Math.exp(-dt*12);   // by time, not by frame: a slow device does not glide on
    walkState.tz*=decay; walkState.tx*=decay;
    if(Math.abs(walkState.tz)<0.02)walkState.tz=0; if(Math.abs(walkState.tx)<0.02)walkState.tx=0; }
  const k=Math.min(dt*9,1);
  walkState.vz += (walkState.tz-walkState.vz)*k;
  walkState.vx += (walkState.tx-walkState.vx)*k;
  if(!walkState.tz&&Math.abs(walkState.vz)<1e-3)walkState.vz=0; if(!walkState.tx&&Math.abs(walkState.vx)<1e-3)walkState.vx=0;
  if(q) walkState.vy=q;
  walkState.run = keys.ShiftRight?2.2:walkState.run;
  applyWalkCamera(); walkMove(dt);
  if(!q&&!document.getElementById('wUp').classList.contains('active')
     &&!document.getElementById('wDown').classList.contains('active')) walkState.vy=0;
}
function tourStep(){const t=(performance.now()-tourT)/1000,a=(t%45)/45*Math.PI*2,R=bounds.r*1.5;
  camera.position.set(bounds.c.x+Math.cos(a)*R,bounds.c.y+bounds.r*0.55,bounds.c.z+Math.sin(a)*R);orbit.target.copy(bounds.c);}

/* إفلات صورة */
const drop=document.getElementById('drop');
addEventListener('dragover',e=>{e.preventDefault();drop.style.display='flex';});
drop.addEventListener('dragleave',()=>drop.style.display='none');
addEventListener('drop',e=>{e.preventDefault();drop.style.display='none';
  const f=e.dataTransfer.files[0];if(f&&/^image\//.test(f.type))useDoorImage(f);});

addEventListener('resize',()=>{globalThis.window?.ACS?.requestGuestRender?.();camera.aspect=innerWidth/innerHeight;camera.updateProjectionMatrix();
  /* updateStyle=false: الأبعاد من ورقة الأنماط (#app > canvas)، فلا يكتب
     three.js سمة style على الكانفس. */
  renderer.setSize(innerWidth,innerHeight,false);if(walkState.active)placeWalkHUD();if(window.ACS?.guest&&model&&!walkState.active){guestFrame();cinema.refit();}});
let last=performance.now();
/* ==================================================================
   الواقع الافتراضي — Meta Quest 3 وغيرها عبر WebXR
   معاينة من نقطة ثابتة. لا ينقل المتحكم المشاهد إلى سطح غير متحقق.
   ================================================================== */
const vr={on:false, mode:'vr', turnCool:0, snap:true,
          savedDetail:1, savedShadow:true, rays:[], maq:null, arSaved:null};

function vrSetup(){
  for(let i=0;i<2;i++){
    const c=renderer.xr.getController(i);
    const g=new THREE.BufferGeometry().setFromPoints(
      [new THREE.Vector3(0,0,0), new THREE.Vector3(0,0,-1)]);
    const line=new THREE.Line(g,new THREE.LineBasicMaterial({color:0x38bdf8}));
    line.scale.z=3; c.add(line);
    const grip=new THREE.Mesh(new THREE.BoxGeometry(0.04,0.04,0.12),
      new THREE.MeshStandardMaterial({color:0x1b1d21,roughness:0.5}));
    grip.position.z=0.03; c.add(grip);
    c.addEventListener('selectstart',vrTeleport);
    player.add(c); vr.rays.push(c);
  }
}
const {camWorld,vrRotate,vrTeleport,vrStep}=stationaryControls({THREE,renderer,camera,player,vr,modelRef:()=>model});
/* وضع الماكيت (Passthrough): المبنى مصغَّر على طاولتك في غرفتك الحقيقية */
function arScale(){
  if(!model) return;
  const s=Math.min(1.2/Math.max(bounds.r*2,0.001),1);
  vr.arSaved={pos:model.position.clone(),scale:model.scale.clone()};
  model.scale.setScalar(s);
  model.position.set(-bounds.c.x*s, 0, -bounds.c.z*s);
  const g=new THREE.Group(); g.name='MAQUETTE';
  scene.remove(model); g.add(model); scene.add(g); vr.maq=g;
  g.position.set(0,0.75,-0.9);              // أمامك بارتفاع طاولة
  if(ground) ground.visible=false;
  sky.visible=false; scene.background=null;showGuestSky();
}
function arRestore(){
  if(vr.maq&&model){ vr.maq.remove(model); scene.add(model); scene.remove(vr.maq); }
  vr.maq=null;
  if(vr.arSaved&&model){ model.position.copy(vr.arSaved.pos); model.scale.copy(vr.arSaved.scale); }
  vr.arSaved=null;
  if(ground) ground.visible=true;
  sky.visible=true;showGuestSky();
}
function vrEnter(){
  vr.on=true;
  const ses=renderer.xr.getSession();
  vr.mode=((ses&&ses.environmentBlendMode)||'opaque')==='opaque'?'vr':'ar';   // شفاف = تمرير كاميرا Quest
  vr.savedShadow=renderer.shadowMap.enabled;
  vr.savedDetail=__ACS_SHARED.DETAIL;
  if(walkState.active) stopWalk();
  try{ renderer.xr.setFoveation(1); }catch(e){}
  let n=0; if(model) model.traverse(o=>{if(o.isMesh)n++;});
  // ثبات الإطار أهم من الظلال داخل النظارة، والمشاهد الثقيلة تُبنى بتفصيل أخفّ
  renderer.shadowMap.enabled=false; sun.castShadow=false;
  if(n>2200&&__ACS_SHARED.DETAIL>0.5){ __ACS_SHARED.DETAIL=0.5; const ds=document.getElementById('detailSel');
    if(ds) ds.value='0.5'; setModel(null); }
  player.rotation.y=0;
  if(vr.mode==='ar'){
    player.position.set(0,0,0); arScale(); headLamp.intensity=0;
    statusEl.textContent='وضع الماكيت (Passthrough) — المبنى مصغّر أمامك في غرفتك · '
      +'العصا اليمنى تدوّره · الزناد يعيد وضعه أمامك.';
  }else{
    const box=model?new THREE.Box3().setFromObject(model):null;
    const z=Number.isFinite(box?.max.z)?box.max.z:bounds.c.z+bounds.r;
    player.position.set(bounds.c.x,0,z+1.5);
    vr.turnCool=0;
    headLamp.intensity=28;
    statusEl.textContent='معاينة ثابتة بالنظّارة. استخدم العصا اليمنى للالتفاف وابق في مكانك.';
  }
}
function vrExit(){
  vr.on=false;
  if(vr.mode==='ar') arRestore();
  vr.mode='vr';
  renderer.shadowMap.enabled=vr.savedShadow; sun.castShadow=true;
  headLamp.intensity=0;
  player.position.set(0,0,0); player.rotation.y=0;
  if(__ACS_SHARED.DETAIL!==vr.savedDetail){ __ACS_SHARED.DETAIL=vr.savedDetail;
    const ds=document.getElementById('detailSel'); if(ds) ds.value=String(__ACS_SHARED.DETAIL); setModel(null); }
  statusEl.textContent='خرجت من وضع النظارة.';
}
renderer.xr.addEventListener('sessionstart',vrEnter);
renderer.xr.addEventListener('sessionend',vrExit);
vrSetup();

/* زر الدخول للنظارة داخل لوحة العرض + كشف التوفّر */
// Three's VRButton and ARButton write their own English words (ENTER VR, START AR...) on each
// change of state; each is written again in Arabic the moment it appears (plain-Arabic rule).
const XR_BUTTON_WORDS={'ENTER VR':'ادخل بالنظارة','EXIT VR':'اخرج من النظارة','VR NOT SUPPORTED':'النظارة غير مدعومة على هذا الجهاز','VR NOT ALLOWED':'لم يسمح المتصفّح بتشغيل النظارة',
  'START AR':'🏠 ماكيت في غرفتك','STOP AR':'أنهِ الماكيت','AR NOT SUPPORTED':'الماكيت غير مدعوم على هذا الجهاز','AR NOT ALLOWED':'لم يسمح المتصفّح بتشغيل الماكيت'};
function arabicXRButton(button){
  const say=()=>{const words=XR_BUTTON_WORDS[button.textContent.trim()];if(words)button.textContent=words;};
  say();new MutationObserver(say).observe(button,{childList:true,characterData:true,subtree:true});
  return button;
}
(function initVR(){
  const box=document.getElementById('vrbox'); if(!box) return;
  const st=document.getElementById('vrState');
  if(!navigator.xr?.isSessionSupported){
    st.innerHTML='هذا المتصفّح لا يشغّل نظّارات الواقع الافتراضي. افتح الرابط نفسه من '
      +'<b>متصفّح نظّارة ميتا كويست</b> لتجربة العرض التجريبي عند توفّره.';
    return;
  }
  const secure=globalThis.isSecureContext;
  if(!secure){
    st.innerHTML='الواقع الافتراضي يحتاج اتصالًا آمنًا بالموقع. افتح الموقع من رابطه الرسمي، '
      +'ثم من <b>متصفّح نظّارة ميتا كويست</b> داخل النظارة.';
    return;
  }
  navigator.xr.isSessionSupported('immersive-vr').then(ok=>{
    if(!ok){ st.innerHTML='لم تُكتشف نظارة على هذا الجهاز. افتح الرابط نفسه من '
      +'<b>متصفّح نظّارة ميتا كويست</b> للتحقق من توفر العرض التجريبي.'; return; }
    // Audit SLC-11: above the buttons that start the headset (VR) and the room model (AR), a
    // word on the room around and the model's scale; the same words as approved-viewer.mjs XR_CARE.
    const care=document.createElement('p');care.id='vrCare';care.className='note';
    care.textContent='انتبه لمحيطك أثناء التجوّل؛ المجسّم للعرض فقط وأبعاده تقريبية.';
    box.appendChild(care);
    const b=arabicXRButton(VRButton.createButton(renderer));
    box.appendChild(b);
    st.textContent='عرض النظارة تجريبي. يسمح المتصفح بطلب الدخول من الزر أدناه.';
    // Quest 3: وضع الماكيت بتمرير الكاميرا (Passthrough)
    navigator.xr.isSessionSupported('immersive-ar').then(ar=>{
      if(!ar) return;
      const a=arabicXRButton(ARButton.createButton(renderer,{optionalFeatures:['local-floor','bounded-floor']}));
      box.appendChild(a);
    }).catch(()=>{});
  }).catch(()=>{ st.textContent='تعذّر فحص دعم النظارة.'; });
  document.getElementById('vrSnap').onchange=e=>{ vr.snap=e.target.checked; };
})();

let last2=performance.now();
/* Round 5: «مسقط علوي» (and any view that looks down on the plan) shows the sheets' north,
   «ش» and its arrow, turned with the camera, under the visitor's banner (render/north-marker.mjs). */
const guestNorth=createNorthMarker(renderer.domElement.parentElement||document.body,{place:()=>({top:guestViewport().top+10,left:10})});
// A slow device walks as far for the same press (launch test 2026-12-02: rule 3): the
// time held is walked (walkAdvance), in 1/30 s steps and 10 cm moves.
function acsLegacyFrame(){
  const now=performance.now(),elapsed=(now-last2)/1000,dt=Math.min(elapsed,0.1); last2=now;
  // OrbitControls r160 damps per update. Use elapsed time for guest inertia so a
  // software GPU also stops drawing when a gesture has visibly settled.
  if(guestFrames.isGuest())orbit.dampingFactor=1-Math.exp(-Math.min(elapsed,.35)/.12);
  if(renderer.xr.isPresenting){
    vrStep(dt);
    headLamp.position.copy(camWorld());
  }else{
    if(walkState.active){walkAdvance(now);if(!walkMoving())walkClock=null;}
    else if(flyStep()){ /* انتقال ناعم جارٍ */ }
    else{ if(mode==='tour')tourStep();else if(mode==='cinema')cinema.step(now); orbit.update(); }
    if(window.ACS?.guest&&!walkState.active)keepGuestAboveGrade(camera,orbit,ground?.position.y??0);
    headLamp.intensity = walkState.active ? (guestNight?WALK_LAMP.night:WALK_LAMP.day) : 0;
    if(walkState.active) headLamp.position.copy(camera.position);
  }
  const lit=window.ACS?.guest&&!renderer.xr.isPresenting&&!window.__ACS_PQ__?.composer;
  if(lit)nearFollows(camera,bounds);
  guestLight?.before(lit);
  if(window.__ACS_PQ__&&window.__ACS_PQ__.composer&&!renderer.xr.isPresenting){window.__ACS_PQ__.composer.render();}else{renderer.render(scene,camera);}
  if(lit)guestLight?.after((walkState.active&&walkMoving())||fly.on||rolling()||orbit.autoRotate);
  if(!renderer.xr.isPresenting)guestNorth.update(camera,planNorthDeg(lastBuilding?.meta));
}

/* The local route owns this loop. CSS-hidden work and background tabs do not
   keep submitting frames; private workspace entry does not import this route. */
let guestSuspended=false,guestContextLost=false;
const guestFrames=guestRenderLoop({
  document,host:window,orbit,paint:acsLegacyFrame,
  engine:{
    presenting:()=>renderer.xr.isPresenting,
    frameNumber:()=>renderer.info?.render?.frame??null,
    setLoop:fn=>renderer.setAnimationLoop(fn)
  },
  moving:()=>(walkState.active&&walkMoving())||fly.on||rolling(),
  reset:()=>{if(walkState.active)walkRest();}, // A walk's clock stops with its frames.
  schedule:fn=>requestAnimationFrame(fn),cancel:id=>cancelAnimationFrame(id)
});
// A change asks for a frame first: the refinement then puts its lights back.
window.ACS.requestGuestRender=()=>{guestLight?.pause();guestFrames.request();};
// render/studio-light.mjs, fetched once a furnished building shows
let guestLight=null,guestLightAsked=false;
function wantStudioLight(){
  const load=window.ACS?.guest&&window.ACS.studioRoute?.light,tier=window.ACS?.lookTier||null;
  if(guestLightAsked||!load||!tier&&renderer.acsInitialQuality?.profile==='SOFTWARE_CONSERVATIVE')return;
  guestLightAsked=true;
  load().then(({createStudioLight})=>{
    guestLight=createStudioLight({renderer,scene,camera,sun,tier,building:()=>lastBuilding,bounds:()=>model?bounds:null,
      indoors:()=>walkState.active||guestCameraMode==='interior',walking:()=>walkState.active,night:()=>!!guestNight,
      canRun:()=>guestFrames.isGuest()&&!guestContextLost&&!document.hidden&&!guestFrames.stats().pending});
    window.ACS.studioLight=guestLight.inspect;guestFrames.request();
  }).catch(error=>console.warn('ACS light skipped:',error));
}
/* The member's studio panel (ui/member-studio-panel.mjs). studioStill: the view as it is now for
   «صورة واقعية» (ui/photoreal.mjs captureStill), drawn as «حفظ صورة العرض» draws it (#bShot), at
   the pixel ratio asked and whole (not drawn smaller above the panel), then put back.
   guestSqueeze(top): the picture drawn above a phone's open panel whose top is at «top»; null
   puts it back. */
// The board may borrow the live illustrative layer only on request in a
// truly empty model. A file's own furniture always takes precedence.
// Illustrative rack arrays are a capacity study, outside this option.
const boardStaging=()=>stagingIllustrative||registry.FURN?.meshes?.length||
  registry.OBJ?.meshes?.some(m=>!walkStairPart(m))?null:guestStaging;
window.ACS.openPresentationBoard=options=>openPresentationBoard(window.ACS,options,(...args)=>{
  if(!model||renderer.xr.isPresenting||walkState.active||guestContextLost)throw new Error('اخرج من المشي وافتح المجسّم قبل إعداد اللوحة.');
  guestLight?.pause();
  const [level,room,,rows,illustration]=args;
  if(illustration&&illustration!==boardStaging())throw new Error('تغيّر عرض الأثاث أثناء التصوير. أعد المحاولة لمطابقة جميع اللقطات.');
  let detail=null;
  const highlights=scene.children.filter(m=>m.visible&&m.userData.acs_selection_highlight);
  const previous={floorSel,guestCameraMode,stagingOn,ratio:renderer.getPixelRatio(),size:renderer.getSize(new THREE.Vector2())};
  try{
    for(const h of highlights)h.visible=false;
    floorSel=room?'all':'F'+level.index;
    guestCameraMode=room?'interior':'top';
    stagingOn=!!illustration;
    updateVis();
    if(!illustration&&!approvedShown){
      const y=Number.isFinite(level.elevation)?level.elevation:level.index===0?0:level.index*lastBuilding.floor_height;
      if(Number.isFinite(y))detail=boardFurnishings(level,rows,y,registry.FURN?.meshes||[],createStaging,registry.OBJ?.meshes||[]);
      if(detail)scene.add(detail.group);
    }
    return boardShot(THREE,scene,renderer,lastBuilding,...args);
  }finally{
    detail?.dispose();
    for(const h of highlights)h.visible=true;
    floorSel=previous.floorSel;guestCameraMode=previous.guestCameraMode;stagingOn=previous.stagingOn;
    // Restore the viewport before DPR so a phone doesn't allocate another
    // 1920 x 1250 capture buffer at the full screen's device pixel ratio.
    renderer.setSize(previous.size.x,previous.size.y,false);renderer.setPixelRatio(previous.ratio);
    updateVis();guestFrames.request();
  }
},boardStaging);
window.ACS.studioStill=(ratio,read)=>{
  if(renderer.xr.isPresenting)return null;
  const before=renderer.getPixelRatio(),squeezed=unsqueezeView();
  try{guestLight?.before();renderer.setPixelRatio(ratio);renderer.render(scene,camera);return read(renderer.domElement);}
  finally{renderer.setPixelRatio(before);if(squeezed){guestSqueezed=squeezed;squeezeView(true);}guestFrames.request();}
};
// Use the studio's own geometry, never a second copy of the project. A separate
// lens leaves OrbitControls, the phone's view offset and a focused room alone.
window.ACS.studioAlbum=current=>{
  const building=lastBuilding;
  if(!model||!building||!window.ACS.memberStudio)return null;
  const built=new THREE.Box3(),rooms=[],pools=[],obstacles=[];
  const box=([x,z,w,d],y,h)=>new THREE.Box3(new THREE.Vector3(x,y,z),new THREE.Vector3(x+w,y+h,z+d));
  model.updateMatrixWorld(true);
  for(const layer of ['WALL','FLOOR','ROOF'])for(const mesh of registry[layer]?.meshes||[]){
    if(mesh.userData.acs_approved?.site)continue;
    const part=new THREE.Box3().setFromObject(mesh);
    if(!part.isEmpty()&&part.distanceToPoint(bounds.c)<=bounds.r*1.5)built.union(part);
  }
  if(built.isEmpty()||![...built.min,...built.max].every(Number.isFinite))return null;
  const level=building.levels?.find(l=>l.index===0)||building.levels?.find(l=>l.index>=0);
  if(!level)return null;
  const ground=Number.isFinite(level.elevation)?level.elevation:level.index*(Number(building.floor_height)||3.2);
  for(const r of building.floors?.[level.template]?.rooms||[]){
    if(!Array.isArray(r?.rect)||r.rect.length!==4||!r.rect.every(Number.isFinite))continue;
    const kind=siteKind(r);
    if(kind==='pool')pools.push(box(r.rect,ground,.1));
    if(kind||['terrace','balcony','courtyard'].includes(r.role))continue;
    const h=Number(r.wall_h)||Number(building.wall_h)||3;
    rooms.push({level:level.index,name:[r.role,r.name].join(' '),box:box(r.rect,ground,h)});
  }
  if(!rooms.length)return null;
  const site=siteBandLayout(building.site,groundRooms(building));
  for(const pool of site?.pools||[])pools.push(box(pool.rect,ground,.1));
  const streets=guestStreet?.layout?.streets?.map(s=>s.side)||[];
  const gates=site?.gates||[];
  const gate=gates.find(g=>g.side===streets[0]&&/مشاة|pedestrian/i.test(g.name))||gates.find(g=>g.side===streets[0]);
  const front=streetFront({streets})||new THREE.Vector3(0,0,1);
  const lens=new THREE.PerspectiveCamera(43,camera.aspect,.05,Math.max(camera.far,bounds.r*20));
  const valid=()=>current()&&lastBuilding===building&&model&&!guestContextLost;
  let active;
  const views=attachAlbumViews({acsStill(ratio,read){
    if(!valid()||renderer.xr.isPresenting||walkState.active)return null;
    guestLight?.pause();
    const previous={floorSel,guestCameraMode,roofViewHidden,ratio:renderer.getPixelRatio(),
      lamp:headLamp.intensity,at:headLamp.position.clone()};
    const highlights=scene.children.filter(m=>m.visible&&m.userData.acs_selection_highlight);
    try{
      for(const h of highlights)h.visible=false;
      floorSel='all';roofViewHidden=false;guestCameraMode=active.name==='living'?'interior':'exterior';
      updateVis();
      headLamp.intensity=active.lamp?.intensity||0;
      if(active.lamp)headLamp.position.copy(active.lamp.position);
      renderer.setPixelRatio(ratio);renderer.render(scene,lens);
      return read(renderer.domElement);
    }finally{
      for(const h of highlights)h.visible=true;
      floorSel=previous.floorSel;roofViewHidden=previous.roofViewHidden;guestCameraMode=previous.guestCameraMode;
      headLamp.intensity=previous.lamp;headLamp.position.copy(previous.at);
      renderer.setPixelRatio(previous.ratio);updateVis();guestFrames.request();
    }
  }},{camera:lens,render:()=>{},prepare:view=>{active=view;},scene:()=>{
    obstacles.length=0;
    for(const pieces of [stagingOn&&guestStaging?.colliders,approvedShown?.pieces])for(const c of pieces||[]){
      if(c.floor==='F'+level.index)obstacles.push({level:level.index,box:new THREE.Box3(
        new THREE.Vector3(c.minX,c.minY,c.minZ),new THREE.Vector3(c.maxX,c.maxY,c.maxZ))});
    }
    return {built,front,ground,pools,rooms,obstacles,gate:gate&&box(gate.rect,ground,2.4)};
  }});
  return {list:()=>valid()?views.list():[],still(name,ratio,read){
    lens.aspect=camera.aspect;
    return valid()?views.still(name,ratio,read):null;
  }};
};
window.ACS.guestSqueeze=(top,room=false)=>{
  if(room&&guestSqueezed&&!guestSqueezed.room)return 1;
  unsqueezeView();
  const view=guestViewport(),free=view.height-view.bottom-view.top;
  const scale=Number.isFinite(top)&&free>0?Math.max(.35,Math.min(1,(top-8-view.top)/free)):1;
  if(scale<.97&&!walkState.active){
    guestSqueezed={scale,top:view.top,room};
    // A phone's room card obscures the lower half of a centred model.
    // Shift the visible building up and shrink only when it cannot fit.
    if(room&&guestFramedBox&&guestCameraMode!=='interior'){
      const {min,max}=guestFramedBox,ys=[];
      camera.updateMatrixWorld();
      for(const x of [min.x,max.x])for(const y of [min.y,max.y])for(const z of [min.z,max.z]){
        const p=new THREE.Vector3(x,y,z).project(camera);
        if(Math.abs(p.z)<=1)ys.push((1-p.y)*view.height/2);
      }
      const first=Math.max(view.top,Math.min(...ys)),last=Math.min(view.top+free,Math.max(...ys));
      if(ys.length===8&&last>first){
        const s=Math.max(.35,Math.min(1,(top-view.top-16)/(last-first)));
        guestSqueezed.scale=s;
        guestSqueezed.shift=((first+last)-(view.top+top-8)/s)/(2*view.height);
      }
    }
    squeezeView(true);
  }
  guestFrames.request();
  return guestSqueezed?.scale??1;
};
window.ACS.guestRenderStats=guestFrames.stats;
function syncLegacyRendering(){guestFrames.sync(guestSuspended,guestContextLost);}
const acsLegacyVisibility=guestFrames.observe(MutationObserver,syncLegacyRendering);
document.addEventListener('visibilitychange',syncLegacyRendering);
window.addEventListener('pagehide',()=>{guestSuspended=true;syncLegacyRendering();});
window.addEventListener('pageshow',()=>{guestSuspended=false;syncLegacyRendering();});
renderer.domElement.addEventListener('webglcontextlost',()=>{guestContextLost=true;syncLegacyRendering();});
renderer.domElement.addEventListener('webglcontextrestored',()=>{guestContextLost=false;syncLegacyRendering();});
renderer.xr.addEventListener('sessionstart',syncLegacyRendering);
renderer.xr.addEventListener('sessionend',syncLegacyRendering);
orbit.addEventListener?.('start',()=>{
  if(guestFrames.isGuest()){last2=performance.now();orbit.dampingFactor=.12;}
});
orbit.addEventListener?.('change',window.ACS.requestGuestRender);
for(const event of ['input','change','click','pointerdown','pointerup','keydown','keyup']){
  document.addEventListener(event,e=>{
    // Opening a menu does not change the model. A software GPU can spend
    // seconds repainting the canvas on each down, up and click. Controls that
    // replace a project or alter the view still wake the scheduler.
    if(e.target?.closest?.('#guestTools,#guestStart,#guestStartClose,#guestSignin,#guestSigninTop,#guestIntroClose'))return;
    if((e.type==='pointerdown'||e.type==='pointerup')&&e.target?.closest?.('#guestStartDialog'))return;
    guestFrames.request();
  },{capture:true,passive:true});
}
// Late image/texture loads arrive after their initiating control event.
if(THREE.DefaultLoadingManager){
  const previous=THREE.DefaultLoadingManager.onProgress;
  THREE.DefaultLoadingManager.onProgress=function(...args){
    try{return previous?.apply(this,args);}finally{guestFrames.request();}
  };
}
syncLegacyRendering();

/* ========================= الواجهة / التبويبات / الدخول ========================= */
function showTab(t){
  // The stylesheet owns panel layout; toggling the class is sufficient and
  // avoids reintroducing inline attributes when the guest sample boots.
  document.querySelectorAll('[data-panel]').forEach(p=>{
    const on = p.dataset.panel===t;
    p.classList.toggle('acs-hidden', !on);
  });
  const bd=document.querySelector('.body'); if(bd) bd.scrollTop=0;
}
document.querySelectorAll('.tabs button').forEach(b=>b.onclick=()=>{
  document.querySelectorAll('.tabs button').forEach(x=>x.classList.remove('active'));b.classList.add('active');showTab(b.dataset.tab);});

/* يعرض للعميل تقرير تغطية المسار المحلي بنفس صيغة تقرير الخادم */
function showCoverage(cov, added, msg, excluded){
  const box=document.getElementById('reportBox'); if(!box) return;
  if(cov===null){ box.className='report'; box.innerHTML=''; return; }
  if(msg){ box.innerHTML='<div class="rq warn">'+esc(msg)+'</div>'; box.className='report on'; return; }
  // excluded تُمرَّر كفئة مستقلّة — لا تُدمَج مع «مُثِّل بطريقة بديلة»،
  // والتصنيف حسب المصدر يتم داخل showReport (طلب مستخدم/استنتاج/إضافة نظام)
  showReport({requirements:cov, extras:[], excluded:(excluded||[]), added:added||[]});
}

/* نوع المبنى المختار (يُشارَك بين كل التبويبات) — auto يكشفه من النص */
function pickedType(txt){
  const sel=(document.getElementById('bType')||{}).value||'auto';
  return sel==='auto' ? detectTypeJS(txt||'') : sel;
}
/* New local generation has explicit roof provenance. An import never enters this boundary. */
function localGeneratedModel(building,{freshSample=false}={}){
  // Only a fresh local creation may author default physical stairs. Existing
  // drafts/imports/server results and same-project regeneration are not repaired.
  if(freshSample||!lastBuilding){
    const [withStairs,,reason]=withDefaultStairs(building);
    if(reason&&reason!=='STAIR_NOT_APPLICABLE')throw new Error(reason);
    building=withStairs;
  }
  let next;
  if(!freshSample&&(roofRemovedByUser(lastBuilding)||autoRoofLevels(lastBuilding).length))next=carryAutoRoof(lastBuilding,building);
  else {
    const result=withDefaultRoof(building);next=result[0];
    if(result[2]&&result[2]!=='ROOF_LEVEL_EXISTS')throw new Error(result[2]);
  }
  if(next.meta?.acs_roof?.omitted)throw new Error(next.meta.acs_roof.omitted);
  if((next.levels||[]).length>SCENE_LIMITS.max_levels)throw new Error('ROOF_LEVEL_LIMIT_EXCEEDED');
  if(freshSample||!lastBuilding){
    const [detailed,,reason]=withContextDetails(next);
    if(reason&&reason!=='CONTEXT_DETAILS_INPUT_UNSUPPORTED')throw new Error(reason);
    next=detailed;
  }
  return next;
}
/* قيم كتبها الزائر في الحقول فقط. الحقل الفارغ ليس قيمة، ولا تُملأ الحقول مسبقاً. */
function localFormValues(){
  const value=id=>document.getElementById(id)?.value??'';
  // prefer: the visitor's pick when the description and a field disagreed (never decided silently).
  return {width:value('bldW'),depth:value('bldD'),levels:value('nFloors'),plotWidth:value('siteW'),plotDepth:value('siteD'),
    prefer:{...(window.ACS?.guestFieldPreference||{})}};
}
/* المولّد المحلي الموحّد: يخدم «وصف نصّي» و«سريع» و«ملفات» بنفس القدرات */
function buildLocal(txt,W,D,nF,form=localFormValues()){
  const t=pickedType(txt);
  __ACS_SHARED.LAST_REQUEST_TEXT = txt||'';            // للتحقّق من ادّعاءات التقرير مقابل طلب العميل
  const selectedProgram=document.getElementById('bType')?.value||'auto';
  if(selectedProgram==='auto'||selectedProgram==='residential'){
    // The apartment reads building size and floors from the text or the visitor's
    // own fields, never from a fallback; its assumptions are shown once it is drawn.
    const apartment=apartmentFromBrief(txt,form);
    if(apartment) return apartment;
  }
  const oi=objectsFromText(txt);          // بشر/روبوتات/رافعات… من طلب العميل — لا تُسقَط
  if(isIndustrialProgram(t)){            // مسار البرنامج الصناعي (مستودع/مصنع/…) — واحد من عدّة برامج
    const T=normDigits(txt||'');
    const m=T.match(/(\d{2,4})\s*[×xX*]\s*(\d{2,4})/);            // «120x80» في النص يغلب الحقول
    const w=m?+m[1]:W, d=m?+m[2]:D;
    const clear=warehouseClearHeight(T);       // «الارتفاع الصافي 11 متر» ارتفاعٌ لا عدد مستويات
    const strict=!!(document.getElementById('strictMode')||{}).checked;
    /* الأولوية المطلقة لوصف العميل: نبني ما ذكره هو فقط، بأعداده ومقاساته */
    const ft=warehouseFromText(txt,w,d,{clear:clear,strict:strict,form,shapes:[...statedShapes(txt),...statedFeatures(txt)]});
    if(ft){
      attachObjects(ft.building, oi.objects);
      const reqs=ft.coverage.concat(objCoverage(oi.objects)),
            exc=(ft.excluded||[]).concat(oi.excluded);
      // meta already holds zone coverage/excluded/added — add only the object-level items
      stampMeta(ft.building,'warehouse',objCoverage(oi.objects),oi.excluded,[]);
      showCoverage(reqs, ft.added, null, exc);
      // مقاس المبنى وسببه سطرٌ صريح في رأس التقرير، لا افتراضٌ بين الافتراضات
      const box=document.getElementById('reportBox');
      if(box&&ft.sizeNote){const lead=document.createElement('div');lead.id='warehouseSizeNote';lead.className='rq warn';
        lead.textContent=ft.sizeNote;box.prepend(lead);box.classList.add('on');}
      return ft.building;
    }
    /* لم يذكر أي منطقة صناعية معروفة → لكن قد يكون ذكر عناصر (عمّال/رافعات) فلا نُسقِطها */
    const wm=warehouseModel(w,d,{clear:clear||12});
    if(oi.objects.length){
      attachObjects(wm, oi.objects);
      const reqs=objCoverage(oi.objects);
      stampMeta(wm,'warehouse',reqs,oi.excluded,[]);
      showCoverage(reqs, [], null, oi.excluded);
      return wm;
    }
    stampMeta(wm,'warehouse',[],oi.excluded,[]);
    showCoverage([], [], 'لم أتعرّف على مناطق في وصفك لأبنيها. اذكر ما تريده '
      +'(أرصفة، تخزين بالتات، أرفف، التقاط، تغليف، فرز، شحن، مكاتب، صيانة…) '
      +'بأعداده ومقاساته، وسأبني ما ذكرتَه وحده. أو جرّب «مثال: مستودع 120×80» للاطّلاع.');
    return wm;
  }
  /* A list of rooms is not a building this device can design. Packed in a row and
     repeated on every storey above a lobby nobody asked for, it drew doors that open
     onto a drop (the owner's phone, 2026-12-04). The device draws apartment buildings
     and warehouses; every other building is the AI designer's, and the page says so. */
  const error=new Error('يرسم المولّد على جهازك العمائر السكنية والمستودعات فقط. هذا المبنى يصمّمه المصمم بالذكاء الاصطناعي من وصفك كما كتبته.');
  error.code='LOCAL_PROGRAM_UNSUPPORTED';
  throw error;
}
document.getElementById('genText').onclick=()=>{
  const txt=document.getElementById('descText').value.trim();
  // An empty brief is answered in the page's own words, where the visitor is looking (round 4, F).
  if(!txt){statusEl.textContent='اكتب وصف مبناك أولاً.';document.getElementById('descText').focus();
    window.dispatchEvent(new CustomEvent('acs:local-generation',{detail:{ok:false,empty:true,message:statusEl.textContent}}));return;}
  const W=+document.getElementById('siteW').value||30,D=+document.getElementById('siteD').value||25,
    nF=+document.getElementById('nFloors').value||3;
  statusEl.textContent='جارٍ التحليل والتوليد…';
  const failed=error=>{
    statusEl.textContent=localGenerationError(error);
    window.dispatchEvent(new CustomEvent('acs:local-generation',{detail:{ok:false,message:statusEl.textContent,code:localFailureCode(error),
      question:error.question===true,missing:error.missing||[],conflicts:error.conflicts||[],
      unsupported:error.code==='LOCAL_PROGRAM_UNSUPPORTED',proposal:error.proposal||null,answers:error.answers,designer:error.designer===true}}));
  };
  try {
    const candidate=buildLocal(txt,W,D,nF);
    const draw=()=>{
      try {
        const building=applyLocalEdit(candidate,{generated:true});
        if(candidate.meta?.acs_apartment) showCoverage([],[],candidate.meta.acs_apartment.assumptions.join(' '));
        window.dispatchEvent(new CustomEvent('acs:local-generation',{detail:{ok:true,building}}));
      } catch(error) { failed(error); }
    };
    // Guests confirm what was understood before an apartment is drawn (owner decision 2).
    if(window.ACS.guest&&candidate?.meta?.acs_apartment?.source==='local_brief'&&window.ACS.confirmGuestApartment){
      statusEl.textContent='راجع ما فهمناه، ثم اضغط «ارسم».';
      window.ACS.confirmGuestApartment(candidate,draw);
    } else draw();
  } catch(error) { failed(error); }
};
if(window.ACS.guest)window.ACS.reviseGuestApartment=text=>{
  let result;
  try{
    const candidate=apartmentFromRevision(text,lastBuilding);
    const building=applyLocalEdit(candidate,{generated:true});
    showCoverage([],[],building.meta.acs_apartment.assumptions.join(' '));
    result={ok:true,building};
  }catch(error){
    statusEl.textContent=localGenerationError(error);
    result={ok:false,message:statusEl.textContent,code:localFailureCode(error)};
  }
  window.dispatchEvent(new CustomEvent('acs:local-generation',{detail:result}));
  return result;
};
/* ===== الخادم المدمج: يعمل لكل زائر بلا كتابة أي رابط ===== */
let SRV_OK=false;
/* ===== عقد نداء الواجهة: عنوان واحد، تصنيف صريح، جسد يُقرأ مرّة واحدة ===== */
function srvURL(){
  /* المصدر الوحيد window.ACS_API. الحقل اليدوي تجاوزٌ يُغذّيه، لا عنوان ثانٍ. */
  const manual=((document.getElementById('llmURL')||{}).value||'').trim();
  window.ACS_API.override=manual;
  return window.ACS_API.base();
}
function apiURL(path){ srvURL(); return window.ACS_API.url(path); }

const ACS_NET={
  SUCCESS:'SUCCESS', OFFLINE:'NETWORK_OFFLINE', DNS:'NETWORK_DNS', ERROR:'NETWORK_ERROR',
  TIMEOUT:'TIMEOUT', NOT_CONFIGURED:'NOT_CONFIGURED',
  HTTP_4XX:'HTTP_4XX', HTTP_429:'HTTP_429', HTTP_5XX:'HTTP_5XX',
  INVALID_JSON:'INVALID_JSON', API_ERROR:'VALID_API_ERROR'
};
let ACS_LAST_CALL=null;      /* آخر نتيجة نداء — يقرأها ACS.apiDiagnostics() */

/* نداء واحد مصنَّف. لا نستدعي response.json() على العمياء أبداً: الجسد يُقرأ
   نصّاً مرّة واحدة ثمّ يُحلَّل، فخطأ التحليل يصير حالة معلنة لا استثناءً مبهماً،
   ولا يقع «body stream already read» عند محاولة قراءته مرّتين. */
__ACS_SHARED.acsFetchJSON = async function acsFetchJSON(path, opts, timeoutMs){
  const started=Date.now();
  const url=apiURL(path);
  const out={status:'', http:0, request_id:'', url:url, path:path,
             ms:0, body:null, message:'', retryable:false, retry_after:0};
  const done=(o)=>{ o.ms=Date.now()-started; ACS_LAST_CALL=o; return o; };
  // Local guest preview has no network generation, upload, or private API path.
  if(window.ACS&&window.ACS.guest){
    out.status=ACS_NET.HTTP_4XX;out.http=401;
    out.message='سجّل الدخول لاستخدام الذكاء أو إرسال ملفات إلى الخادم. التجربة الحالية محلية.';
    out.body={error:{code:'GUEST_SIGNIN_REQUIRED',message:out.message}};
    return done(out);
  }
  if(!window.ACS_API.base()){
    out.status=ACS_NET.NOT_CONFIGURED;
    out.message='عنوان محرّك الفهم غير مضبوط في هذه النسخة من الصفحة.';
    return done(out);
  }
  if(typeof navigator!=='undefined' && navigator.onLine===false){
    out.status=ACS_NET.OFFLINE; out.message='لا يوجد اتصال بالإنترنت على هذا الجهاز.';
    return done(out);
  }
  const c=new AbortController();
  const callerSignal=opts&&opts.signal;
  const cancel=()=>c.abort();
  if(callerSignal){
    if(callerSignal.aborted) cancel();
    else callerSignal.addEventListener('abort',cancel,{once:true});
  }
  let timedOut=false;
  const t=setTimeout(()=>{ timedOut=true; c.abort(); }, Math.max(1000, timeoutMs||60000));
  let r, raw='';
  try{
    r=await fetch(url, Object.assign({}, opts||{}, {signal:c.signal}));
    out.http=r.status;
    out.request_id=(r.headers&&r.headers.get&&r.headers.get('X-Request-ID'))||'';
    const ra=(r.headers&&r.headers.get&&r.headers.get('Retry-After'))||'';
    out.retry_after=parseInt(ra,10)||0;
    raw=await r.text(); // The deadline covers headers AND the response body.
  }catch(e){
    if(timedOut){
      out.status=ACS_NET.TIMEOUT;
      out.message='انتهت المهلة قبل رد الخادم ('+Math.round((timeoutMs||60000)/1000)+' ثانية).';
      out.retryable=true; return done(out);
    }
    /* المتصفّح لا يكشف سبب فشل الشبكة لسكربت الصفحة (TypeError: Failed to fetch
       تغطّي DNS وCORS والرفض). نُعلن ذلك صراحةً بدل ادّعاء سبب بعينه. */
    out.status=ACS_NET.ERROR;
    out.message='تعذّر إكمال الاتصال بالخادم. لا يكشف المتصفح السبب، وقد يكون الطلب قد وصل ونُفّذ.';
    out.retryable=true; return done(out);
  }finally{
    clearTimeout(t);
    if(callerSignal) callerSignal.removeEventListener('abort',cancel);
  }
  let data=null, parsed=false;
  if(raw){ try{ data=JSON.parse(raw); parsed=true; }catch(e){ parsed=false; } }
  out.body=data;
  if(!parsed){
    out.status=ACS_NET.INVALID_JSON;
    out.message='رد الخادم ليس JSON صالحاً (HTTP '+r.status+'، '
      +raw.length+' حرفاً). أول ما ورد: '+raw.slice(0,80).replace(/\s+/g,' ');
    return done(out);
  }
  if(data && data.ok===false && data.error){
    out.status=ACS_NET.API_ERROR;
    out.request_id=data.error.request_id||out.request_id;
    out.message=data.error.message||'فشل معلن من الخادم.';
    out.code=data.error.code||''; out.retryable=!!data.error.retryable;
    return done(out);
  }
  if(!r.ok){
    out.status = r.status===429?ACS_NET.HTTP_429
               : (r.status>=500?ACS_NET.HTTP_5XX:ACS_NET.HTTP_4XX);
    out.message=(data&&(data.detail||data.message))||('HTTP '+r.status+' من الخادم.');
    out.retryable=(r.status===429||r.status>=500);
    return done(out);
  }
  out.status=ACS_NET.SUCCESS;
  return done(out);
};
function srvPill(cls,txt){
  const p=document.getElementById('srvPill'); if(!p) return;
  p.className='srv'+(cls?' '+cls:''); p.innerHTML=txt;
}
async function checkServer(quiet){
  if(window.ACS&&window.ACS.guest){
    SRV_OK=false;srvPill('','تجربة محلية بدون تسجيل. الذكاء والحفظ السحابي يتطلبان تسجيل الدخول.');return false;
  }
  const u=srvURL();
  if(!u){ SRV_OK=false;
    srvPill('bad','محرّك الفهم غير مضبوط — التوليد سيكون محلياً تقريبياً. '
      +'<span class="acs-dim-75">(ضع رابط الخادم في الإعدادات المتقدّمة أو في أعلى ملف الموقع)</span>');
    return false; }
  const res=await __ACS_SHARED.acsFetchJSON('/health',{method:'GET'},12000);
  if(res.status!==ACS_NET.SUCCESS){
    SRV_OK=false;
    srvPill('bad','تعذّر الوصول لمحرّك الفهم على '+esc(window.ACS_API.host())+' — '
      +esc(res.status)+'. <span class="acs-dim-75">(قد يكون الخادم نائماً؛ أعِد المحاولة بعد دقيقة)</span>');
    return false;
  }
  const j=res.body||{};
  /* الحقول الجديدة أولاً، والقديمة توافقاً — الخادم يعلن كليهما في /health */
  const keyed=(j.api_key_configured!==undefined)?!!j.api_key_configured:!!j.key;
  SRV_OK=!!(j.ok&&keyed);
  if(SRV_OK){ const L=j.limits||{};
    srvPill('ok','✓ محرّك الفهم متصل — التوليد يقرأ وصفك ويبني عليه'
      +(L.gen_hour?(' <span class="acs-dim-70">(حتى '+L.gen_hour+' عمليات/ساعة)</span>'):'')); }
  else srvPill('bad','الخادم يعمل لكن بلا مفتاح API — التوليد سيكون محلياً.');
  return SRV_OK;
}
/* تقرير التغطية: يعرض كل بند من طلب العميل وأين نُفِّذ */
/* تقرير التغطية — فئات متمايزة لا تُدمَج أبداً:
   طُلب ونُفِّذ · مُثِّل بطريقة بديلة (غير مدعوم مباشرةً) · مُستبعَد بنفيك · أُضيف تلقائياً */
function showReport(rep, userText){
  const box=document.getElementById('reportBox'); if(!box) return;
  const c=classifyReport(rep, userText!=null?userText:__ACS_SHARED.LAST_REQUEST_TEXT);
  const n=c.user.length+c.ai.length+c.system.length+c.rule.length
         +c.alt.length+c.unsupported.length+c.excluded.length;
  if(!n){ box.className='report'; box.innerHTML=''; return; }
  const full=(r,cls)=>'<div class="rq '+cls+'"><b>'+esc(r.req||'')+'</b>'
      +(r.where?'<br><span class="w">↳ في: '+esc(r.where)+'</span>':'')
      +(r.how?'<br><span class="w">'+esc(r.how)+'</span>':'')+'</div>';
  const line=(t,cls)=>'<div class="rq '+cls+'"><span class="w">'+esc(String(t))+'</span></div>';
  let h='<h3>تقرير التغطية</h3>';
  if(c.floors&&c.floors.requested!=null)
    h+=line('عدد الأدوار الذي طلبته: '+c.floors.requested,'');
  if(c.user.length){ h+='<div class="rqhdr">✓ طلبتَه ونُفِّذ — '+c.user.length+' بند</div>';
    c.user.forEach(r=>h+=full(r,'')); }
  if(c.ai.length){ h+='<div class="rqhdr">◇ استُنتج (لم يرد صراحةً في طلبك)</div>';
    c.ai.forEach(r=>h+=full(r,'ai')); }
  if(c.system.length){ h+='<div class="rqhdr">＋ أضافه النظام تلقائياً</div>';
    c.system.forEach(r=>h+=full(r,'add')); }
  if(c.rule.length){ h+='<div class="rqhdr">⚖ مطلوب بقاعدة موثّقة</div>';
    c.rule.forEach(r=>{ h+='<div class="rq rule"><b>'+esc(r.req||'')+'</b><br><span class="w">'
      +esc([r.standard,r.edition,r.rule_id].filter(Boolean).join(' · ')
           +' — '+r.condition+' ⇒ '+r.result)+'</span></div>'; }); }
  if(c.alt.length){ h+='<div class="rqhdr">↺ مُثِّل بطريقة بديلة</div>';
    c.alt.forEach(t=>h+=line(t,'x')); }
  if(c.unsupported.length){ h+='<div class="rqhdr">⚠ غير مدعوم</div>';
    c.unsupported.forEach(t=>h+=line(t,'x')); }
  if(c.excluded.length){ h+='<div class="rqhdr">− مُستبعَد بناءً على نفيك — لم يُضَف</div>';
    c.excluded.forEach(t=>h+=line(t,'neg')); }
  // إفصاح صريح: لا تحقّق مطابقة لأي كود في هذه المرحلة
  if(!c.rule.length && (c.system.length||c.ai.length))
    h+='<div class="rqnote">ملاحظة: العناصر التلقائية إعدادات افتراضية للنظام — '
      +'لم يُنفَّذ تحقّق مطابقة لأي كود أو معيار في هذه المرحلة.</div>';
  box.innerHTML=h; box.className='report on';
}
function esc(s){return String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));}

/* ===== لوحة خطأ ظاهرة: تشرح، وتُظهر معرّف الطلب، وتُعيد المحاولة ==========
   قاعدة §11: عند فشل التوليد لا يُحمَّل أي نموذج من رد فاشل، ولا يُترك المشهد
   موهماً بالنجاح. البديل المحلي التقريبي خيار صريح يضغطه المستخدم بنفسه ويُسمّى
   ما هو: تقريبي، لا ناتج المحرّك. */
const ACS_ERR_HINT={
  NOT_CONFIGURED:'عنوان محرّك الفهم غير مضبوط في هذه النسخة من الصفحة.',
  NETWORK_OFFLINE:'الجهاز غير متصل بالإنترنت.',
  NETWORK_ERROR:'تعذّر إكمال الاتصال. السبب غير محدد وقد يكون الطلب قد نُفّذ؛ تحقّق قبل تكرار التوليد.',
  NETWORK_DNS:'تعذّر الوصول إلى مضيف الخادم. قد يكون اسم النطاق لا يُترجَم، أو الخدمة متوقّفة، أو أصل الصفحة غير مسموح في CORS.',
  TIMEOUT:'انتهت المهلة قبل أن يردّ الخادم. الطلبات الكبيرة تحتاج وقتاً أطول — قصّر الوصف أو أعِد المحاولة.',
  HTTP_429:'تجاوزت حدّ الطلبات المسموح. انتظر ثم أعِد المحاولة.',
  HTTP_4XX:'رفض الخادم الطلب.',
  HTTP_5XX:'عطل داخلي في الخادم.',
  INVALID_JSON:'رد الخادم ليس JSON صالحاً — هذا عطل في الخادم لا في وصفك.',
  VALID_API_ERROR:'أعلن الخادم فشلاً مصنّفاً.'
};
/* §15 فئات الفشل مفصولة: فشل شبكة شيء، وفشل عرض بعد HTTP 200 شيء آخر تماماً.
   ردّ ناجح ثمّ مشهد أسود لا يجوز أن يُعرض NETWORK_DNS أبداً — ذلك يرسل المستخدم
   يفحص اتصاله بينما العطل في الكاميرا أو المعالجة اللاحقة. */
const ACS_FAIL={
  API_NETWORK_ERROR:'API_NETWORK_ERROR', API_HTTP_ERROR:'API_HTTP_ERROR',
  MODEL_PARSE_ERROR:'MODEL_PARSE_ERROR', MODEL_VALIDATION_ERROR:'MODEL_VALIDATION_ERROR',
  MODEL_LOAD_ERROR:'MODEL_LOAD_ERROR',
  /* KI-26/F-46 — «حُمِّل النموذج وسقط منه جزء». ليس MODEL_LOAD_ERROR: النموذج
     وصل وبُني وعُرض فعلاً، لكن تخصّصاً كاملاً سقط أو حدَّ تعقيدٍ قصّ محتوى.
     الخلط بينهما كذبتان: إعلانُ فشلٍ تامّ على مبنًى معروض، أو إعلانُ نجاحٍ
     تامّ على مبنًى ناقص. هذه الفئة هي المنزلة بينهما. */
  MODEL_DEGRADED_RENDER:'MODEL_DEGRADED_RENDER',
  RENDER_CAMERA_ERROR:'RENDER_CAMERA_ERROR',
  RENDER_POSTPROCESS_ERROR:'RENDER_POSTPROCESS_ERROR',
  RENDER_BLACK_VIEWPORT:'RENDER_BLACK_VIEWPORT'};
const ACS_TRANSPORT_CLASSES=['NETWORK_ERROR','NETWORK_DNS','NETWORK_OFFLINE','TIMEOUT','NOT_CONFIGURED',
  'HTTP_4XX','HTTP_429','HTTP_5XX','INVALID_JSON','VALID_API_ERROR','SUCCESS'];
let ACS_LAST_FAILURE=null;
function acsFail(cls,detail){
  ACS_LAST_FAILURE={class:cls,detail:String(detail||'').slice(0,180),
    phase:(cls.indexOf('RENDER_')===0)?'RENDER'
      :(cls.indexOf('MODEL_')===0)?'MODEL':'API'};
  return ACS_LAST_FAILURE; }
/* ═══════════ KI-25/F-44 · حاجز تطبيق ما بعد 200 ═══════════════════════════
   العطل الذي يغلقه هذا الحاجز
   ---------------------------
   كان بين «الخادم أجاب 200 بنموذج صالح» و«المستخدم يرى مبنى» ستّ خطوات بلا
   حارس واحد:

       setModel(data.building);
       SRV_OK=true; srvPill('ok','✓ محرّك الفهم متصل');

   لا try/catch، ولا سؤال واحد عمّا إذا كان النموذج قد وصل المشهد فعلاً. فكان
   للفشل بعد 200 وجهان، وكلاهما مسكوت عنه:

     · **استثناء** داخل compile — غرفةٌ بلا rect مثلاً — يصعد من دالّة async
       فيصير رفضاً غير ملتقَط. لا لوحة خطأ، ولا زرّ إعادة، وشريط الحالة يبقى
       إلى الأبد على «🤖 محرّك الفهم يقرأ وصفك…». المستخدم ينتظر ما لن يأتي.
     · **لا استثناء إطلاقاً** — وهو ما وقع فعلاً في KI-25: مستوىً بلا `index`
       يبني ألفي شبكة عند إحداثيّة NaN. عقدُ الحدود يستبعدها بحقّ (لأنها
       تالفة)، والعدّاد يعدّها، فتُكتب «تم التوليد ✓ 2001 عنصر» فوق نافذة
       فارغة. **نجاحٌ مُعلَن على لا شيء.**

   ما يفعله الحاجز
   ---------------
   لا يُعلَن نجاح قبل أن تثبت أربع حقائق بالقياس لا بالافتراض:
     ١ · setModel رجع بلا استثناء.
     ٢ · ما بُني هو ما أُعطي: لا غرف مرفوضة، ولا هندسة غير منتهية، ولا مناطق
         سقطت بين البيان والمشهد.
     ٣ · الكاميرا محدودة وحدود المشهد صالحة والنموذج داخل الهرم.
     ٤ · إطارٌ حقيقيّ واحد رُسم على الأقلّ، وبكسلاته ليست خلفيّةً موحّدة.

   وإخفاق أيٍّ منها يُصنَّف بدقّة — MODEL_LOAD_ERROR أو RENDER_CAMERA_ERROR أو
   RENDER_BLACK_VIEWPORT — ويُعرَض بلوحة فيها زرّ إعادة. لا يُنسَب أبداً إلى
   الشبكة ولا إلى الخادم: الخادم أجاب 200 وأجاب صحيحاً، والعطل عندنا.
   ═══════════════════════════════════════════════════════════════════════ */
const ACS_APPLY_CONTRACT='acs.apply-boundary/1.0.0';
/* حصّة الهندسة التي إن سقطت صار المعروض شيئاً آخر غير المطلوب. ليست صفراً:
   عنصرٌ شاذّ واحد يُستبعَد من الحدود سلوكٌ سليم قائم منذ KI-3. */
const ACS_APPLY_MIN_KEPT=0.90;
let ACS_LAST_APPLY=null;
let ACS_APPLY_SEQ=0;
/* KI-25/F-45 · عدّاد الأجيال: ردٌّ قديم لا يكتب فوق نموذج أحدث منه. زرّ
   «إعادة المحاولة» في لوحة الخطأ لم يكن يمرّ بقفل الزرّ الرئيس، فثلاث نقرات
   تعني ثلاثة نداءات متزامنة، والفائز هو آخر الواصلين لا آخر المطلوبين. */
function acsApplyTicket(){ ACS_APPLY_SEQ+=1; return ACS_APPLY_SEQ; }

function _acsZonesAsked(b){
  let n=0;
  const floors=(b||{}).floors||{};
  const levels=Array.isArray((b||{}).levels)?(b||{}).levels:[];
  if(levels.length){
    levels.forEach(l=>{ const f=floors[(l||{}).template];
      n+=(((f||{}).rooms)||[]).length; });
    return n;
  }
  for(const k in floors) n+=((floors[k]||{}).rooms||[]).length;
  return n;
}

function acsApplyBuilding(building, opts){
  opts=opts||{};
  const steps=[];
  const mark=s=>{ steps.push(s); return s; };
  const out={contract:ACS_APPLY_CONTRACT, ok:false, class:null, reached:null,
    steps:steps, error:null, at:null, defects:null, scene:null,
    zones_asked:_acsZonesAsked(building), stale:false};
  mark('RESPONSE_RECEIVED');

  /* ١ · جيل الطلب: ردٌّ سبقه ردٌّ أحدث لا يُطبَّق ولا يُعدّ فشلاً. */
  if(opts.seq!==undefined&&opts.seq!==ACS_APPLY_SEQ){
    out.stale=true; out.class='STALE_RESPONSE_IGNORED';
    out.reached=mark('STALE_IGNORED'); ACS_LAST_APPLY=out; return out;
  }
  mark('BUILDING_ACCEPTED');

  /* ٢ · التطبيق. setModel يبني الجديد قبل هدم القديم (F-43)، فاستثناءٌ هنا
        يترك المشهد السابق سليماً — تراجعٌ معرَّف لا حالة نصفيّة. */
  try{
    setModel(building);
    out.reached=mark('SET_MODEL_COMPLETE');
  }catch(e){
    out.class=ACS_FAIL.MODEL_LOAD_ERROR;
    out.reached=mark('SET_MODEL_THREW');
    out.error=String((e&&e.message)||e).slice(0,200);
    out.at=_acsErrorSite(e);
    out.stack=_acsStackHead(e);
    ACS_LAST_APPLY=out; return out;
  }

  /* ٣ · هل بُني ما أُعطي؟ */
  let dfx=null;
  try{ dfx=acsBuildDefects(); }catch(e){ dfx=null; }
  out.defects=dfx?{non_finite_box:dfx.non_finite_box,
    rejected_room:dfx.rejected_room, rejected_field:dfx.rejected_field,
    derived_level_index:dfx.derived_level_index,
    unknown_object:dfx.unknown_object,
    reasons:dfx.reasons, samples:(dfx.samples||[]).slice(0,8)}:null;

  /* KI-26/F-46 · خلاصة المترجم: سقوط تخصّص أو قرار تدهور تعقيد.
     كان الحاجز يسأل «هل رُفضت غرفة؟ هل هندسةٌ غير منتهية؟» فقط، فمبنًى بُني
     بلا فراغات نوى إطلاقاً (ARCH سقط) أو بلا نصف رفوفه (حدّ تعقيد) كان يمرّ
     إلى «تم التوليد ✓» بلا كلمة. */
  let sum=null;
  try{ sum=acsCompileSummary(); }catch(e){ sum=null; }
  out.summary=sum;

  let v=null;
  try{ v=window.ACS.verifyVisibleModel(); }catch(e){ v=null; }
  out.scene=v?{canonical_meshes:v.canonical_meshes,
    included_in_bounds:v.included_in_bounds,
    excluded_invalid_bounds:v.excluded_invalid_bounds,
    bounds_valid:v.bounds_valid, scene_radius:v.scene_radius,
    camera_in_frustum:v.camera_in_frustum, clip_valid:v.clip_valid,
    camera_near:v.camera_near, camera_far:v.camera_far,
    draw_calls:v.draw_calls, webgl_context_ok:v.webgl_context_ok}:null;

  const built=(v&&v.canonical_meshes)||0;
  const kept=(v&&v.included_in_bounds)||0;
  if(built>0&&kept/built<ACS_APPLY_MIN_KEPT){
    out.class=ACS_FAIL.MODEL_LOAD_ERROR;
    out.reached=mark('GEOMETRY_LOST');
    out.error='بُنيت '+built+' شبكة ولم تصل الحدود إلّا '+kept
      +' — الهندسة المعروضة ليست الهندسة المطلوبة.';
    ACS_LAST_APPLY=out; return out;
  }
  if(dfx&&(dfx.rejected_room>0||dfx.non_finite_box>0)){
    out.class=ACS_FAIL.MODEL_LOAD_ERROR;
    out.reached=mark('MODEL_ELEMENTS_REJECTED');
    out.error='رُفض من النموذج: '+dfx.rejected_room+' غرفة و'
      +dfx.non_finite_box+' عنصراً بإحداثيّات غير صالحة.';
    ACS_LAST_APPLY=out; return out;
  }
  if(built===0&&out.zones_asked>0){
    out.class=ACS_FAIL.MODEL_LOAD_ERROR;
    out.reached=mark('NO_GEOMETRY_BUILT');
    out.error='الرد يحمل '+out.zones_asked+' منطقة ولم تُبنَ منها هندسة.';
    ACS_LAST_APPLY=out; return out;
  }
  mark('GEOMETRY_VERIFIED');

  /* ٤ · الكاميرا: محدودة، وحدودها صالحة، والنموذج داخل هرم الرؤية. */
  const camOk=!!(v&&v.bounds_valid&&v.clip_valid
    &&_acsFin(v.camera_near)!==null&&_acsFin(v.camera_far)!==null
    &&_acsFin(v.scene_radius)!==null);
  if(!camOk||(v&&v.camera_in_frustum===false)){
    out.class=ACS_FAIL.RENDER_CAMERA_ERROR;
    out.reached=mark('CAMERA_FIT_FAILED');
    out.error='تعذّرت مصالحة الكاميرا مع حدود النموذج'
      +(v&&v.camera_in_frustum===false?' (النموذج خارج هرم الرؤية).':'.');
    ACS_LAST_APPLY=out; return out;
  }
  out.reached=mark('CAMERA_FIT_COMPLETE');

  /* ٥ · هل المعروض هو المطلوب كاملاً؟ التخصّص الساقط والتعقيد المقصوص لا
        يمنعان العرض — النموذج على الشاشة — لكنّهما يمنعان **ادّعاء اكتماله**.
        ولهذا تُصنَّف الحالة MODEL_DEGRADED_RENDER لا MODEL_LOAD_ERROR. */
  out.degraded=!!(sum&&sum.degraded);
  out.degradation=out.degraded?{
    specialization_failures:sum.specialization_failures,
    complexity_degradations:sum.complexity_degradations,
    capped_expansions:sum.capped_expansions,
    suppressed_meshes:sum.suppressed_meshes,
    reasons:(sum.degradation_reasons||[]).slice(0,12)}:null;
  if(out.degraded) mark('COMPLEXITY_DEGRADED');

  /* ٦ · الإطار الحقيقيّ يُقاس بعد الرسم لا الآن. النجاح مؤقّت حتى يعود
        acsApplyFirstFrame بجواب البكسلات. */
  out.ok=true;
  out.class=out.degraded?ACS_FAIL.MODEL_DEGRADED_RENDER:null;
  out.reached=mark('AWAITING_FIRST_FRAME');
  ACS_LAST_APPLY=out; return out;
}

/* الشطر الثاني من الحاجز: يُستدعى بعد إطارين حقيقيّين. لا يدّعي نجاحاً قبل
   أن تكون النافذة قد رسمت شيئاً غير خلفيّتها. */
function acsApplyFirstFrame(res){
  if(!res||!res.ok) return res;
  let blank=null, probe=null;
  try{ const b=window.ACS.viewportBlank(); blank=b.blank; probe=b.probe; }
  catch(e){ blank=null; }
  res.pixel_probe=probe?{method:probe.method,non_zero_pct:probe.non_zero_pct,
    max_luminance:probe.max_luminance,reason:probe.reason}:null;
  res.steps.push('FIRST_FRAME_MEASURED');
  if(blank===true){
    res.ok=false; res.class=ACS_FAIL.RENDER_BLACK_VIEWPORT;
    res.reached='VIEWPORT_EMPTY';
    res.error='بُني النموذج وضُبطت الكاميرا، ولم تُرسَم النافذة.';
  }else if(blank===null){
    /* لا سياق بكسلات (عتاد غير متاح): يُعلَن NOT VERIFIED ولا يُدّعى نجاح
       ولا يُدّعى فشل. الادّعاء بلا قياس هو ما أوقعنا في KI-25. */
    res.reached='FIRST_FRAME_NOT_VERIFIED';
    res.pixels_verified=false;
  }else{
    /* KI-26/F-46: مرسومةٌ نعم، كاملةٌ لا. لا يُكتب VISIBLE على مبنًى ناقص. */
    res.reached=res.degraded?'VISIBLE_DEGRADED':'VISIBLE';
    res.pixels_verified=true;
  }
  ACS_LAST_APPLY=res; return res;
}

function _acsErrorSite(e){
  const s=String((e&&e.stack)||'');
  const m=s.match(/((?:https?:\/\/|\/)[^\s()]+?\.js):(\d+):(\d+)/);
  return m?(m[1].split('/').slice(-2).join('/')+':'+m[2]+':'+m[3]):null;
}
function _acsStackHead(e){
  return String((e&&e.stack)||'').split('\n').slice(0,4)
    .map(l=>l.trim()).join(' | ').slice(0,320);
}

/* تلميح إضافي حسب رمز الخادم — يشرح ما يفعله المستخدم، لا ما يعنيه الرمز تقنياً */
const ACS_CODE_HINT={
  ACS_UPSTREAM_TRUNCATED:'الطلب أنتج نموذجاً أكبر من حدّ التوليد في نداء واحد. '
    +'أعِد المحاولة (يُعاد التوليد على مراحل تلقائياً)، أو قلّل التفاصيل المطلوبة.',
  ACS_UPSTREAM_TRAILING_JSON:'ردّ المحرّك جاء بأكثر من كائن واحد؛ لن نخمّن أيّهما النموذج.',
  ACS_UPSTREAM_RATE_LIMIT:'المحرّك مشغول — انتظر قليلاً ثم أعِد المحاولة.',
  ACS_UPSTREAM_NOT_CONFIGURED:'الخادم يعمل لكن بلا مفتاح محرّك — راجع إعدادات النشر.'
};
const ROOMS_AR=['غرفة واحدة','غرفتان','غرف','غرفة'];
function arCount(k,[one,two,few,many,manyAcc=many]){const r=k%100;
  return k===1?one:k===2?two:r>=3&&r<=10?k+' '+few:r>=11?k+' '+manyAcc:k+' '+many;}
__ACS_SHARED.acsErrorPanel = function acsErrorPanel(res, onRetry, onLocal){
  const box=document.getElementById('reportBox'); if(!box) return;
  const rid=res.request_id||'';
  const code=res.code||res.status||'';
  const wait=res.retry_after?(' — أعِد المحاولة بعد '+arCount(Math.ceil(res.retry_after/60),['دقيقة واحدة','دقيقتين','دقائق','دقيقة'])):'';
  box.className='report open';
  box.innerHTML=
    '<div class="acs-errbox">'
    +'<div class="acs-errtitle">✕ لم يُنفَّذ التوليد على الخادم</div>'
    +'<div>'+esc(res.message||'')+'</div>'
    +'<div class="acs-errbody">'
      +esc(ACS_CODE_HINT[res.code]||ACS_ERR_HINT[res.status]||'')+esc(wait)+'</div>'
    +'<div class="acs-errhint">'
      +'التصنيف: <code>'+esc(code)+'</code>'
      +(res.http?(' · HTTP '+esc(String(res.http))):'')
      +' · الخادم: <code>'+esc(window.ACS_API.host()||'—')+'</code>'
      +(rid?(' · معرّف الطلب: <code id="acsReqId">'+esc(rid)+'</code>'):'')
    +'</div>'
    +'<div class="acs-errrow">'
      +'<button id="acsRetryBtn" type="button">إعادة المحاولة</button>'
      +'<button id="acsLocalBtn" type="button">توليد محلي تقريبي (ليس ناتج المحرّك)</button>'
    +'</div></div>';
  const rb=document.getElementById('acsRetryBtn'); if(rb) rb.onclick=onRetry;
  const lb=document.getElementById('acsLocalBtn'); if(lb) lb.onclick=onLocal;
};

/* KI-25/F-44 · لوحة عطل ما بعد 200 — منفصلة عمداً عن لوحة عطل الخادم.
   الخلط بينهما هو الكذبة التي يمنعها هذا الفصل: «لم يُنفَّذ التوليد على
   الخادم» جملةٌ خاطئة تماماً حين يكون الخادم قد نفّذ وأجاب 200 ونجح، وعطبُنا
   نحن في العرض. المستخدم الذي يقرأ الأولى يتّهم الشبكة ويعيد المحاولة إلى ما
   لا نهاية؛ والذي يقرأ الثانية يعرف أن نموذجه موجود ومحفوظ. */
__ACS_SHARED.acsApplyErrorPanel = function acsApplyErrorPanel(ap, res, onRetry, onLocal){
  const box=document.getElementById('reportBox'); if(!box) return;
  const rid=(res||{}).request_id||'';
  const d=ap.defects||{}; const s=ap.scene||{};
  const deg=ap.degradation||null;
  const bits=[];
  if(deg){
    if(deg.specialization_failures) bits.push(deg.specialization_failures
      +' تخصّصاً سقط كاملاً');
    if(deg.complexity_degradations) bits.push(deg.complexity_degradations
      +' قرار تدهور تعقيد');
    if(deg.capped_expansions) bits.push(deg.capped_expansions+' توسّعاً مقصوصاً');
    if(deg.suppressed_meshes) bits.push(deg.suppressed_meshes+' عنصراً مكبوتاً');
    if((deg.reasons||[]).length) bits.push('الأسباب: '+deg.reasons.join(' · '));
  }
  if(d.rejected_room) bits.push(d.rejected_room+' غرفة مرفوضة');
  if(d.non_finite_box) bits.push(d.non_finite_box+' عنصراً بإحداثيّات غير صالحة');
  if(d.derived_level_index) bits.push(d.derived_level_index+' دوراً بلا رقم');
  if(d.rejected_field) bits.push(d.rejected_field+' حقلاً بشكل غير متوقّع');
  if(s.canonical_meshes!=null) bits.push('بُني '+s.canonical_meshes
    +' عنصراً، وصل الحدود '+s.included_in_bounds);
  box.className='report open';
  /* KI-26/F-46 · العنوان يتبع الحقيقة: مبنًى معروضٌ ناقص ليس مبنًى لم يُعرَض.
     لوحةٌ تقول «لم يُعرَض» فوق مشهدٍ ظاهر تُفقد المستخدمَ الثقةَ في اللوحة
     كلّها، فيتجاهل التحذير الحقيقي: أن جزءاً من مبناه ليس أمامه. */
  const _degTitle=(ap.degraded===true&&ap.ok!==false);
  box.innerHTML=
    '<div class="acs-errbox">'
    +'<div class="acs-errtitle">'
      +(_degTitle?'⚠ عُرض النموذج ناقصاً — سقط منه جزء'
                 :'✕ وصل النموذج من الخادم ولم يُعرَض')+'</div>'
    +'<div>'+esc(ap.error||(_degTitle?('لم يُبنَ كل ما في النموذج: '
      +((ap.degradation||{}).reasons||[]).join(' · ')):''))+'</div>'
    +'<div class="acs-errbody">'
      +(_degTitle
        ?('الخادم نفّذ التوليد وأجاب بنجاح، والنموذج مبنيّ ومعروض — لكن جزءاً '
          +'منه لم يُبنَ (تخصّصٌ سقط أو حدُّ تعقيدٍ قصّ محتوى). ما تراه ليس '
          +'كامل النموذج. عقد الحدود: <code>'
          +esc(((ap.summary||{}).contract)||'')+'</code>.')
        :('الخادم نفّذ التوليد وأجاب بنجاح — العطل في تحميل النموذج داخل '
          +'المتصفّح، لا في الشبكة ولا في المحرّك. النموذج محفوظ ويمكن تنزيله '
          +'للفحص عبر <code>ACS.captureRenderFailure()</code>.'))+'</div>'
    +'<div class="acs-errhint">'
      +'التصنيف: <code>'+esc(ap.class||'')+'</code>'
      +' · توقّف عند: <code>'+esc(ap.reached||'')+'</code>'
      +(ap.at?(' · <code>'+esc(ap.at)+'</code>'):'')
      +(rid?(' · معرّف الطلب: <code id="acsReqId">'+esc(rid)+'</code>'):'')
      +(bits.length?('<br>'+esc(bits.join(' · '))):'')
    +'</div>'
    +'<div class="acs-errrow">'
      +'<button id="acsRetryBtn" type="button">إعادة التوليد</button>'
      +'<button id="acsLocalBtn" type="button">توليد محلي تقريبي (ليس ناتج المحرّك)</button>'
    +'</div></div>';
  const rb=document.getElementById('acsRetryBtn'); if(rb) rb.onclick=onRetry;
  const lb=document.getElementById('acsLocalBtn'); if(lb) lb.onclick=onLocal;
};

async function acsGenerateFromServer(){
  const txt=document.getElementById('descText').value.trim();
  if(!txt){statusEl.textContent='اكتب وصفاً أولاً.';return;}
  const W=+document.getElementById('siteW').value||30,D=+document.getElementById('siteD').value||25,
        nF=+document.getElementById('nFloors').value||3;
  const localOnDemand=()=>{
    statusEl.textContent='⚠ نموذج محلي تقريبي — ليس ناتج محرّك الفهم.';
    try{ applyLocalEdit(buildLocal(txt,W,D,nF),{generated:true}); }catch(e){ statusEl.textContent=localGenerationError(e); }
  };
  /* KI-25/F-45 · تذكرة الجيل تُسحب قبل النداء. أي نداء يبدأ بعدها يُبطلها،
     فردُّ النداء الأقدم يصل ويُهمَل بدل أن يكتب فوق نموذج أحدث منه. */
  const _seq=acsApplyTicket();
  const big=txt.length>2200||(txt.match(/(?:^|\n)\s*(?:[-*•]|\d+[.)])\s+/g)||[]).length>=12;
  statusEl.textContent='🤖 محرّك الفهم يقرأ وصفك بنداً بنداً ويبني المبنى'
    +(big?' — طلبك كبير، يُبنى على مرحلتين وقد يأخذ عدّة دقائق…':'… لحظات.');
  srvPill('','… جارٍ التوليد — انتظر اكتمال الطلب.');
  document.getElementById('reportBox').className='report';
  document.dispatchEvent(new CustomEvent('acs:generation-started'));

  const res=await __ACS_SHARED.acsFetchJSON('/v1/understand',{method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({text:txt,
      btype:((document.getElementById('bType')||{}).value||'auto'),
      strict:!!(document.getElementById('strictMode')||{}).checked,
      site_w:(+document.getElementById('siteW').value||null),
      site_d:(+document.getElementById('siteD').value||null),
      floors:(+document.getElementById('nFloors').value||null)})}, 900000);

  // A superseded response must not repaint the current request's status.
  if(_seq!==ACS_APPLY_SEQ) return;
  if(res.status!==ACS_NET.SUCCESS){
    /* لا setModel هنا إطلاقاً: نموذج من رد فاشل ادّعاءُ نجاح. */
    SRV_OK=false;
    srvPill('bad','تعذّر إكمال طلب التوليد — '+esc(res.status));
    statusEl.textContent='✕ فشل التوليد على الخادم ('+res.status+')'
      +(res.request_id?(' · معرّف الطلب '+res.request_id):'');
    __ACS_SHARED.acsErrorPanel(res, acsGenerateFromServer, localOnDemand);
    acsFail((res.status==='HTTP_4XX'||res.status==='HTTP_5XX'
             ||res.status==='HTTP_429'||res.status==='VALID_API_ERROR')
            ?ACS_FAIL.API_HTTP_ERROR:ACS_FAIL.API_NETWORK_ERROR, res.status);
    console.error('[ACS-API]', res.status, res.code||'', res.request_id||'', res.message);
    return;
  }
  SRV_OK=true; srvPill('ok','✓ محرّك الفهم متصل');
  const data=res.body||{};
  if(!data.building){                 /* 200 بلا نموذج = فشل، لا نجاح صامت */
    __ACS_SHARED.acsErrorPanel({status:ACS_NET.INVALID_JSON, http:res.http, request_id:res.request_id,
      message:'ردّ الخادم بنجاح لكن بلا حقل building.'}, acsGenerateFromServer, localOnDemand);
    acsFail(ACS_FAIL.MODEL_VALIDATION_ERROR,'200 without a building field');
    statusEl.textContent='✕ رد غير مكتمل من الخادم.';
    return;
  }
  /* KI-25/F-44: التطبيق يمرّ بالحاجز. الخادم أجاب 200 وأجاب صحيحاً — وما
     يفشل بعد هذه النقطة عطلٌ عندنا، يُصنَّف ويُعرَض ولا يُنسَب إلى الشبكة. */
  const ap=acsApplyBuilding(data.building,{seq:_seq});
  if(ap.stale){
    console.warn('[ACS-APPLY] رد أقدم من الطلب الحالي — أُهمل بلا تطبيق.');
    return;
  }
  if(!ap.ok){
    acsFail(ap.class, ap.reached+(ap.at?(' @'+ap.at):''));
    statusEl.textContent='✕ وصل النموذج من الخادم ولم يُعرَض — '+ap.class;
    __ACS_SHARED.acsApplyErrorPanel(ap, res, acsGenerateFromServer, localOnDemand);
    console.error('[ACS-APPLY]', ap.class, ap.reached, ap.at||'', ap.error||'',
                  ap.stack||'');
    return;
  }
  __ACS_SHARED.LAST_REQUEST_TEXT = txt;            // نص العميل الأصلي مرجع التحقّق
  showReport(data.report, txt);       // يُصنَّف حسب المصدر ولا يُرفَع بلا إثبات
  const n=((data.report||{}).requirements||[]).length;
  /* «جارٍ العرض» لا «تمّ»: النجاح لا يُعلَن قبل قياس إطار حقيقيّ. */
  statusEl.textContent='… النموذج مبنيّ — يُنتظَر أوّل إطار مرسوم';
  const _finish=()=>{
    const fr=acsApplyFirstFrame(ap);
    if(!fr.ok){
      acsFail(fr.class, fr.reached);
      statusEl.textContent='✕ بُني النموذج ولم تُرسَم النافذة — '+fr.class;
      __ACS_SHARED.acsApplyErrorPanel(fr, res, acsGenerateFromServer, localOnDemand);
      console.error('[ACS-APPLY]', fr.class, fr.reached, fr.error||'');
      return;
    }
    /* KI-26/F-46: «بُني من وصفك» جملةُ اكتمال. لا تُكتب فوق مبنًى سقط منه
       تخصّصٌ أو قُصّ منه محتوى — يُقال الناقصُ ناقصاً، وتُفتَح لوحة التفصيل. */
    if(fr.degraded){
      acsFail(ACS_FAIL.MODEL_DEGRADED_RENDER,
              ((fr.degradation||{}).reasons||[]).join(',').slice(0,120));
      statusEl.textContent='⚠ عُرض النموذج ناقصاً — لم يُبنَ كل ما في وصفك ('
        +((fr.degradation||{}).reasons||[]).join(' · ')+')';
      __ACS_SHARED.acsApplyErrorPanel(fr, res, acsGenerateFromServer, localOnDemand);
      console.warn('[ACS-APPLY]', ACS_FAIL.MODEL_DEGRADED_RENDER, fr.degradation);
      return;
    }
    statusEl.textContent='✓ بُني من وصفك — '+(data.rooms||'?')+' منطقة · '+(data.levels||'?')+' مستوى'
      +(n?(' · '+n+' بنداً في تقرير التوليد'):'')
      +((data.mode==='deep')?' · (توليد على مرحلتين)':'')
      +(fr.pixels_verified===false?' · (تعذّر قياس البكسلات في هذا العتاد)':'')
      +' · '+window.ACS.trust.modelReviewSummary(data,document.documentElement.lang);
    document.dispatchEvent(new CustomEvent('acs:generation-succeeded',{detail:{
      rooms:data.rooms||null,levels:data.levels||null,mode:data.mode||null,request_id:res.request_id||''}}));
  };
  if(typeof requestAnimationFrame==='function')
    requestAnimationFrame(()=>requestAnimationFrame(_finish));
  else _finish();
}
document.getElementById('genLLM').onclick=acsGenerateFromServer;
function showResidentialExample(){
  const example=window.ACS.guest?apartmentSample({withSite:true}):EXAMPLE;
  return setModel(localGeneratedModel(example,{freshSample:true}));
}
// The visitor's first sample (owner 2026-12-11): the courtyard villa with its plot, wall,
// parking and pool (core/villa-sample.mjs), drawn through the same boundary as any sample.
function showVillaExample(){
  return setModel(localGeneratedModel(villaSample(),{freshSample:true}));
}
// A fresh copy of a sample as it is drawn, without showing it: an untouched sample saved on
// this device is told apart from the visitor's own design by being equal to it.
function sampleCopy(kind){
  return localGeneratedModel(kind==='villa'?villaSample():apartmentSample({withSite:true}),{freshSample:true});
}
document.getElementById('loadExample').onclick=showResidentialExample;
document.getElementById('loadWarehouse').onclick=()=>{
  statusEl.textContent='بناء مستودع تجارة إلكترونية 120×80 م…';
  setModel(localGeneratedModel(warehouseModel(120,80,{clear:12,exampleSite:Boolean(globalThis.ACS?.guest)}),{freshSample:true}));
};

/* لوحة الجوال: زر إظهار/إخفاء */
(function(){
  const p=document.getElementById('left');
  // The boot script owns mobile navigation, including its ARIA state.
  // أغلق اللوحة تلقائياً بعد التوليد على الجوال
  window.ACS=window.ACS||{};
  /* ===== تشخيص الواجهة ↔ الخادم — قراءة فقط، بلا أي نداء شبكة =====
     يجيب سؤالاً واحداً بعد أي عطل: أيّ عنوان استُعمل فعلاً، من أين جاء، وكيف
     صُنِّف آخر نداء. لا يُصدِر طلباً ولا يغيّر حالة، ولا يكشف أي سرّ. */
  /* آخر فشل مصنَّف — قراءة فقط. يفصل فشل الشبكة عن فشل العرض صراحةً. */
  window.ACS.lastFailure=()=>ACS_LAST_FAILURE?
    {class:ACS_LAST_FAILURE.class,phase:ACS_LAST_FAILURE.phase,
     detail:ACS_LAST_FAILURE.detail,
     is_transport:ACS_TRANSPORT_CLASSES.indexOf(ACS_LAST_FAILURE.class)>=0}:null;
  window.ACS.failureClasses=()=>Object.keys(ACS_FAIL).map(k=>ACS_FAIL[k]);
  /* KI-26/F-46 · عقد حدود التعقيد معروضٌ للقراءة: أي قصٍّ في المشهد يمكن
     مطابقته بالحدّ الذي سبّبه، بلا قراءة الشيفرة. */
  window.ACS.sceneLimits=()=>Object.assign({},SCENE_LIMITS);
  window.ACS.compileSummary=()=>acsCompileSummary();
  window.ACS.apiDiagnostics=()=>({
    contract:(window.ACS_API||{}).contract||'',
    base:(window.ACS_API&&window.ACS_API.base())||'',
    host:(window.ACS_API&&window.ACS_API.host())||'',
    scheme:(window.ACS_API&&window.ACS_API.scheme())||'',
    source:(window.ACS_API&&window.ACS_API.source())||'',
    configured:(window.ACS_API||{}).configured||'',
    override_present:!!((window.ACS_API||{}).override||''),
    page_origin:(location&&location.origin)||'',
    online:(typeof navigator!=='undefined')?navigator.onLine!==false:null,
    server_ok:SRV_OK,
    classes:Object.keys(ACS_NET).map(k=>ACS_NET[k]),
    last_call:ACS_LAST_CALL?{status:ACS_LAST_CALL.status,code:ACS_LAST_CALL.code||'',
      http:ACS_LAST_CALL.http,path:ACS_LAST_CALL.path,ms:ACS_LAST_CALL.ms,
      request_id:ACS_LAST_CALL.request_id||'',retryable:!!ACS_LAST_CALL.retryable}:null
  });
  /* مفتّش علاقات للمطوّر فقط (Console): ACS.relationships() / ACS.relationshipIssues() */
  window.ACS.relationships=()=>lastBuilding?buildRelationships(lastBuilding,'bld_0'):[];
  window.ACS.relationshipSummary=()=>relationshipSummary(window.ACS.relationships());
  window.ACS.relationshipIssues=()=>lastBuilding?validateRelationships(
      buildRelationships(lastBuilding,'bld_0'),lastBuilding,'bld_0'):[];
  window.ACS.spaceLinks=(sid)=>window.ACS.relationships().filter(e=>e.from===sid||e.to===sid);
  /* التنقّل — للمطوّر فقط (Console) */
  window.ACS.navigationGraph=()=>lastBuilding?buildNavGraph(lastBuilding,window.ACS.relationships(),'bld_0'):null;
  window.ACS.findPath=(a,b,opt)=>lastBuilding?findPath(lastBuilding,window.ACS.relationships(),a,b,'bld_0',!!(opt&&opt.includeUnresolved)):null;
  window.ACS.pathSummary=(a,b)=>pathSummary(window.ACS.findPath(a,b));
  window.ACS.navigationIssues=()=>lastBuilding?navIssues(lastBuilding,window.ACS.relationships(),'bld_0'):null;
  /* المخارج والإخلاء — للمطوّر فقط (Console) */
  window.ACS.exits=()=>lastBuilding?extractExits(lastBuilding,window.ACS.relationships(),'bld_0'):[];
  window.ACS.findEgress=(sid)=>lastBuilding?findEgress(lastBuilding,window.ACS.relationships(),sid,'bld_0'):null;
  window.ACS.egressCandidates=(sid)=>{const r=window.ACS.findEgress(sid);
    return r&&r.status==='FOUND'?[{exit_id:r.exit.id,hops:r.route.hops,primary:true}].concat(r.alternative_exits):[];};
  window.ACS.egressAudit=()=>lastBuilding?auditEgress(lastBuilding,window.ACS.relationships(),'bld_0'):null;
  window.ACS.egressIssues=()=>lastBuilding?validateExits(lastBuilding,window.ACS.exits(),'bld_0'):[];
  window.ACS.egressSummary=(sid)=>egressSummary(window.ACS.findEgress(sid));
  /* قياس المسافة الهندسية — للمطوّر فقط (Console). قياس فقط، بلا أي حكم مطابقة */
  window.ACS.measurePath=(a,b,opt)=>{ if(!lastBuilding) return null;
    const p=window.ACS.findPath(a,b,opt); if(!p) return null;
    return measurePath(lastBuilding,p,'bld_0',opt&&opt.origin,opt&&opt.destination); };
  window.ACS.pathGeometry=(a,b,opt)=>{ const m=window.ACS.measurePath(a,b,opt); if(!m) return null;
    return {segments:m.segments,origin_basis:m.origin_basis,units:m.units,
            measurement_basis:m.measurement_basis,unmeasured_segments:m.unmeasured_segments,
            distance_status:m.distance_status,compliance:m.compliance}; };
  window.ACS.measureEgress=(sid)=>{ const r=window.ACS.findEgress(sid);
    return (r&&r.distance_measurement)?r.distance_measurement:null; };
  window.ACS.distanceIssues=(a,b)=>{ if(!lastBuilding) return [];
    if(a&&b) return validateMeasurement(window.ACS.measurePath(a,b)||{});
    const rels=window.ACS.relationships(), issues=[];
    knownSpaces(lastBuilding,'bld_0').forEach(sid=>{
      const r=findEgress(lastBuilding,rels,sid,'bld_0');
      if(!r||r.status!=='FOUND'||!r.distance_measurement) return;
      validateMeasurement(r.distance_measurement).forEach(i=>issues.push('['+sid+'] '+i)); });
    return issues; };
  window.ACS.distanceSummary=(a,b)=>{ const m=window.ACS.measurePath(a,b);
    return m?distanceSummary(m):null; };
  /* محرّك القواعد — للمطوّر فقط (Console). تقييم فقط: لا تعديل ولا إصلاح تلقائي */
  window.ACS.rules=()=>allRules(__ACS_SHARED.ACS_EXTRA_RULESETS).map(p=>({ruleset_id:p[0].ruleset_id,
    rule_id:p[1].rule_id,regulatory:p[1].regulatory===true,standard:p[1].standard,
    edition:p[1].edition,section:p[1].section,operator:p[1].operator,
    subject_type:p[1].subject_type,enabled:p[1].enabled!==false,
    definition_valid:!validateRule(p[1]).length}));
  window.ACS.ruleSources=()=>ruleSources();
  window.ACS.ruleSets=()=>ruleSets();
  window.ACS.ruleSubject=(sid)=>lastBuilding?resolveSubject(lastBuilding,window.ACS.relationships(),sid,'bld_0',
    occupancyIndex(__ACS_SHARED.ACS_OCCUPANCY_STORE,[sid])):null;
  window.ACS.evaluateRule=(ruleId,subjectId,ctx,ruleSetId)=>{ if(!lastBuilding) return null;
    const hits=ruleMatches(ruleId,__ACS_SHARED.ACS_EXTRA_RULESETS)
      .filter(h=>ruleSetId===undefined||ruleSetId===null||h[0].ruleset_id===ruleSetId);
    if(!hits.length) return {rule_id:ruleId,status:'INVALID_RULE_DEFINITION',reason:'RULE_NOT_FOUND'};
    if(hits.length>1) return {rule_id:ruleId,status:'UNSUPPORTED',
      reason:'AMBIGUOUS_RULE_ID — specify ruleset_id ('+hits.map(h=>h[0].ruleset_id).join(', ')+')'};
    return evaluateRule(hits[0][1],window.ACS.ruleSubject(subjectId),ctx||{},hits[0][0],__ACS_SHARED.ACS_EXTRA_RULESETS); };
  window.ACS.evaluateRuleSet=(ruleSetId,subjectIds,ctx)=>{ if(!lastBuilding) return null;
    const subs=(subjectIds||[]).map(window.ACS.ruleSubject).filter(Boolean);
    return evaluateRuleSet(ruleSetId,subs,ctx||{},__ACS_SHARED.ACS_EXTRA_RULESETS); };
  window.ACS.ruleIssues=()=>ruleIssues(__ACS_SHARED.ACS_EXTRA_RULESETS);
  window.ACS.complianceSummary=(ruleSetId,subjectIds,ctx)=>{
    const run=window.ACS.evaluateRuleSet(ruleSetId,subjectIds,ctx);
    return run?aggregateRuleResults(run.results,ruleSetById(ruleSetId,__ACS_SHARED.ACS_EXTRA_RULESETS)):null; };
  window.ACS.regulatoryRuleCount=()=>regulatoryRuleCount(__ACS_SHARED.ACS_EXTRA_RULESETS);
  /* استيراد المصادر والتحقّق من الحزم — للمطوّر فقط (Console). لا تفعيل ضمني */
  window.ACS.ruleDocuments=()=>__ACS_SHARED.ACS_INGEST_STORE.documents.map(d=>({document_id:d.document_id,
    title:d.title,standard:d.standard,edition:d.edition,official:d.official===true,
    synthetic:d.synthetic===true,sha256:(d.integrity||{}).sha256,
    status:(d.verification||{}).status}));
  window.ACS.ruleFragments=(docId)=>(docId?fragmentsOf(__ACS_SHARED.ACS_INGEST_STORE,docId):__ACS_SHARED.ACS_INGEST_STORE.fragments)
    .map(f=>({fragment_id:f.fragment_id,document_id:f.document_id,section:f.section,
              clause:f.clause,kind:f.kind,status:f.status,text_reference:f.text_reference}));
  window.ACS.ruleCandidates=()=>__ACS_SHARED.ACS_INGEST_STORE.candidates.map(c=>({candidate_id:c.candidate_id,
    status:c.status,assessed:assessCandidate(c,__ACS_SHARED.ACS_INGEST_STORE)[0],
    rule_id:(c.proposed_rule||{}).rule_id,regulatory:(c.proposed_rule||{}).regulatory===true,
    ai_assisted:c.ai_assisted===true,document_id:c.document_id,
    verified:!!c.verification,rule_definition_hash:ruleDefinitionHash(c.proposed_rule)}));
  window.ACS.rulePacks=()=>__ACS_SHARED.ACS_INGEST_STORE.rulepacks.map(p=>({rulepack_id:p.rulepack_id,
    version:p.version,status:(p.verification||{}).status,completeness:p.completeness,
    coverage_scope:(p.coverage_scope||[]).slice(),rules:(p.candidate_ids||[]).length,
    regulatory:p.regulatory===true}));
  window.ACS.ruleSourceIssues=()=>ingestStoreIssues(__ACS_SHARED.ACS_INGEST_STORE);
  window.ACS.verifyCandidate=(cid,opts)=>{ const c=ingCandidate(__ACS_SHARED.ACS_INGEST_STORE,cid);
    if(!c) return {ok:false,reason:'CANDIDATE_NOT_FOUND'};
    opts=opts||{};
    const r=verifyCandidate(c,__ACS_SHARED.ACS_INGEST_STORE,opts.verifier,opts.at,opts.method,opts.notes);
    return {ok:r[0],reason:r[1],record:r[2],status:c.status}; };
  window.ACS.verifyRulePack=(pid,version,opts)=>{ const p=ingRulePack(__ACS_SHARED.ACS_INGEST_STORE,pid,version);
    if(!p) return {ok:false,reason:'RULEPACK_NOT_FOUND'};
    opts=opts||{};
    const r=verifyPack(p,__ACS_SHARED.ACS_INGEST_STORE,opts.to,opts.verifier,opts.at,opts.method,opts.notes);
    return {ok:r[0],reason:r[1],status:(p.verification||{}).status}; };
  const _syncActive=()=>{ const a=resolveActiveRules(ACS_PROJECT_CODE_CONTEXT,__ACS_SHARED.ACS_INGEST_STORE);
    __ACS_SHARED.ACS_EXTRA_RULESETS=a.rulesets; return a; };
  window.ACS.projectCodeContext=()=>JSON.parse(JSON.stringify(ACS_PROJECT_CODE_CONTEXT));
  window.ACS.setJurisdiction=(j)=>{ ACS_PROJECT_CODE_CONTEXT.jurisdiction=j||null;
    return window.ACS.projectCodeContext(); };
  window.ACS.activateRulePack=(pid,version,enabled)=>{
    const refs=ACS_PROJECT_CODE_CONTEXT.rulepacks;
    const i=refs.findIndex(r=>r.rulepack_id===pid&&r.version===version);
    const ref={rulepack_id:pid,version:version,enabled:enabled!==false};
    if(i>=0) refs[i]=ref; else refs.push(ref);
    return _syncActive(); };
  window.ACS.deactivateRulePack=(pid,version)=>{
    ACS_PROJECT_CODE_CONTEXT.rulepacks=ACS_PROJECT_CODE_CONTEXT.rulepacks
      .filter(r=>!(r.rulepack_id===pid&&r.version===version));
    return _syncActive(); };
  window.ACS.activeRulePacks=()=>_syncActive();
  window.ACS.rulePackSummary=(subjectIds,ctx)=>{ if(!lastBuilding) return null;
    _syncActive();
    const subs=(subjectIds||[]).map(window.ACS.ruleSubject).filter(Boolean);
    return evaluateProject(ACS_PROJECT_CODE_CONTEXT,subs,__ACS_SHARED.ACS_INGEST_STORE,ctx||{}).summary; };
  window.ACS.ruleAudit=()=>ingestAuditExport(__ACS_SHARED.ACS_INGEST_STORE,ACS_PROJECT_CODE_CONTEXT);
  /* الإشغال النظامي وسياق الكود — للمطوّر فقط (Console). لا تصنيف تلقائي */
  const _occSubjects=()=>{ if(!lastBuilding) return [];
    const ids=['BUILDING:bld_0'];
    knownSpaces(lastBuilding,'bld_0').forEach(sid=>ids.push('SPACE:'+sid));
    (lastBuilding.levels||[]).forEach(l=>ids.push('LEVEL:bld_0.flr_'+(l.index||0)));
    return ids; };
  window.ACS.classificationPacks=()=>occPacks(__ACS_SHARED.ACS_OCCUPANCY_STORE).map(p=>({pack_id:p.pack_id,
    version:p.version,classification_system:p.classification_system,standard:p.standard,
    edition:p.edition,status:(p.verification||{}).status,regulatory:p.regulatory===true,
    synthetic:p.synthetic===true,classifications:(p.classifications||[]).length}));
  window.ACS.verifyClassificationPack=(id,version,opts)=>{ const p=occPack(__ACS_SHARED.ACS_OCCUPANCY_STORE,id,version);
    if(!p) return {ok:false,reason:'CLASSIFICATION_PACK_NOT_FOUND'};
    opts=opts||{};
    const r=verifyOccupancyPack(p,opts.to,opts.verifier,opts.at,opts.method,opts.notes);
    return {ok:r[0],reason:r[1],status:(p.verification||{}).status}; };
  window.ACS.activateClassificationPack=(id,version,enabled)=>{
    const cc=ACS_PROJECT_CODE_CONTEXT.code_context;
    const i=cc.classification_packs.findIndex(r=>r.pack_id===id&&r.version===version);
    const ref={pack_id:id,version:version,enabled:enabled!==false};
    if(i>=0) cc.classification_packs[i]=ref; else cc.classification_packs.push(ref);
    return activeOccupancyPacks(ACS_PROJECT_CODE_CONTEXT,__ACS_SHARED.ACS_OCCUPANCY_STORE); };
  window.ACS.occupancies=()=>exportOccupancy(__ACS_SHARED.ACS_OCCUPANCY_STORE,ACS_PROJECT_CODE_CONTEXT);
  window.ACS.occupancyFor=(sid)=>resolveOccupancy(sid,__ACS_SHARED.ACS_OCCUPANCY_STORE);
  window.ACS.occupancyCandidates=(sid,subjectType)=>{ if(!lastBuilding) return [];
    const prog=(lastBuilding.meta||{}).type;
    const made=suggestOccupancyFromProgram(sid,subjectType||'BUILDING',prog,
      __ACS_SHARED.ACS_OCCUPANCY_STORE,ACS_PROJECT_CODE_CONTEXT,null);
    made.forEach(c=>addOccupancyClassification(__ACS_SHARED.ACS_OCCUPANCY_STORE,c));
    return made.map(c=>({id:c.id,group:c.group,status:c.status,source:c.source})); };
  window.ACS.declareOccupancy=(sid,group,opts)=>{ opts=opts||{};
    const r=declareOccupancy(sid,opts.subject_type||'BUILDING',group,__ACS_SHARED.ACS_OCCUPANCY_STORE,
      ACS_PROJECT_CODE_CONTEXT,opts.subgroup,opts.declared_by,opts.at,opts.note);
    if(r[0]) addOccupancyClassification(__ACS_SHARED.ACS_OCCUPANCY_STORE,r[0]);
    return {ok:!!r[0],reason:r[1],classification:r[0]}; };
  window.ACS.verifyOccupancy=(cid,opts)=>{ const c=occClassification(__ACS_SHARED.ACS_OCCUPANCY_STORE,cid);
    if(!c) return {ok:false,reason:'CLASSIFICATION_NOT_FOUND'};
    opts=opts||{};
    const r=verifyOccupancy(c,__ACS_SHARED.ACS_OCCUPANCY_STORE,ACS_PROJECT_CODE_CONTEXT,opts.verifier,opts.at,
      opts.method,opts.evidence,opts.notes);
    return {ok:r[0],reason:r[1],record:r[2],status:c.status,source:c.source}; };
  window.ACS.occupancyIssues=()=>occupancyIssues(__ACS_SHARED.ACS_OCCUPANCY_STORE,ACS_PROJECT_CODE_CONTEXT);
  window.ACS.occupancyAudit=()=>auditOccupancy(__ACS_SHARED.ACS_OCCUPANCY_STORE,_occSubjects());
  window.ACS.codeContext=()=>JSON.parse(JSON.stringify(ACS_PROJECT_CODE_CONTEXT));
  /* مراجعة النموذج ونزاهة اللقطات — للمطوّر فقط (Console). لا إعادة تقييم صامتة */
  let ACS_SNAPSHOTS=[];
  window.ACS.modelHash=(scope,bid)=>lastBuilding?modelHash(
    (scope==='project')?toProject(JSON.parse(JSON.stringify(lastBuilding))):lastBuilding,
    scope||'building', bid||'bld_0'):null;
  window.ACS.modelRevision=(scope,bid,at)=>lastBuilding?modelRevision(
    (scope==='project')?toProject(JSON.parse(JSON.stringify(lastBuilding))):lastBuilding,
    scope||'building', bid||'bld_0', at===undefined?null:at):null;
  window.ACS.canonicalModel=(scope,bid)=>lastBuilding?((scope==='project')
    ?canonicalProject(toProject(JSON.parse(JSON.stringify(lastBuilding))))
    :canonicalBuilding(lastBuilding,bid||'bld_0')):null;
  window.ACS.snapshotResult=(ruleId,subjectId,opt)=>{ if(!lastBuilding) return null;
    opt=opt||{};
    const hits=ruleMatches(ruleId,__ACS_SHARED.ACS_EXTRA_RULESETS);
    if(!hits.length) return {error:'RULE_NOT_FOUND'};
    const rs=hits[0][0], rule=hits[0][1];
    const subj=window.ACS.ruleSubject(subjectId);
    const result=evaluateRule(rule,subj,opt.ctx||{},rs,__ACS_SHARED.ACS_EXTRA_RULESETS);
    const snap=snapshotResult({result:result,model:lastBuilding,scope:opt.scope||'building',
      building_id:opt.building_id||'bld_0',rule:rule,ruleset:rs,
      occupancy_store:__ACS_SHARED.ACS_OCCUPANCY_STORE,occupancy_subjects:[subjectId],
      project_ctx:ACS_PROJECT_CODE_CONTEXT,ingest_store:__ACS_SHARED.ACS_INGEST_STORE,
      created_at:(opt.at===undefined?null:opt.at)});
    ACS_SNAPSHOTS.push(snap);            // التاريخ يُحفَظ، ولا يُستبدل
    return snap; };
  window.ACS.resultIntegrity=(snap)=>{ if(!lastBuilding) return null;
    const hits=ruleMatches((snap.integrity||{}).rule_id,__ACS_SHARED.ACS_EXTRA_RULESETS);
    return checkResultIntegrity(snap,{model:lastBuilding,
      rule:hits.length?hits[0][1]:null, ruleset:hits.length?hits[0][0]:null,
      occupancy_store:__ACS_SHARED.ACS_OCCUPANCY_STORE, project_ctx:ACS_PROJECT_CODE_CONTEXT,
      ingest_store:__ACS_SHARED.ACS_INGEST_STORE}); };
  window.ACS.snapshots=()=>ACS_SNAPSHOTS.map(exportSnapshot);
  window.ACS.staleResults=()=>{ if(!lastBuilding) return [];
    return staleResults(ACS_SNAPSHOTS,{model:lastBuilding,
      occupancy_store:__ACS_SHARED.ACS_OCCUPANCY_STORE, project_ctx:ACS_PROJECT_CODE_CONTEXT,
      ingest_store:__ACS_SHARED.ACS_INGEST_STORE}); };
  window.ACS.revisionDiff=(otherModel,scope,bid)=>lastBuilding?
    revisionDiff(lastBuilding,otherModel,scope||'building',bid||'bld_0'):null;
  /* الهندسة المعمارية وغلاف المبنى — للمطوّر فقط (Console). عناصر معمارية بحتة:
     لا إنشاء ولا ميكانيكا ولا حريق ولا مطابقة كود، ولا قيمة افتراضية تُقدَّم
     كقيمة هندسية — الاحتياط يظهر دائماً في render_fallback منفصلاً. */
  const _archOf=(bid,pos,rot)=>lastBuilding?
    compileArchitecture(lastBuilding,bid||'bld_0',pos||null,rot||0):null;
  window.ACS.architecture=(bid,pos,rot)=>_archOf(bid,pos,rot);
  window.ACS.archElements=(bid)=>{ const a=_archOf(bid); if(!a) return null;
    const pick=t=>(a[t]||[]).map(e=>({id:e.id,type:e.type||t,level_id:e.level_id||null}));
    return {levels:a.levels.map(l=>({id:l.id,index:l.index,kind:l.kind,
              elevation_m:l.elevation_m,elevation_source:l.elevation_source})),
      spaces:(a.spaces||[]).map(s=>({id:s.id,space_id:s.space_id,level_id:s.level_id,
              area_m2:s.area_m2,boundary_basis:s.boundary_basis})),
      walls:pick('walls'),openings:pick('openings'),slabs:pick('slabs'),voids:pick('voids'),
      ceilings:pick('ceilings'),roofs:pick('roofs'),cores:pick('cores'),
      envelope:a.envelope?a.envelope.id:null,
      summary:archSummary(a)}; };
  window.ACS.walls=(bid)=>{ const a=_archOf(bid); return a?a.walls.map(w=>({id:w.id,
    level_id:w.level_id,axis:w.axis,length_m:w.length_m,start:w.start,end:w.end,
    height_m:w.height_m,thickness_m:w.thickness_m,spaces:w.spaces,shared:w.shared,
    exposure:w.exposure,exposure_status:w.exposure_status,exposure_basis:w.exposure_basis,
    openings:w.openings})):null; };
  window.ACS.openings=(bid)=>{ const a=_archOf(bid); return a?a.openings.slice():null; };
  window.ACS.envelope=(bid)=>{ const a=_archOf(bid); return a?a.envelope:null; };
  window.ACS.geometryIssues=(bid)=>{ const a=_archOf(bid); return a?a.issues.slice():[]; };
  window.ACS.archApproximations=(bid)=>{ const a=_archOf(bid);
    return a?a.approximations.slice():[]; };
  window.ACS.elementById=(id,bid)=>{ const a=_archOf(bid);
    return a?archElementById(a,id):null; };
  window.ACS.sharedWall=(x,y,bid)=>{ const a=_archOf(bid);
    return a?archSharedWallBetween(a,x,y):null; };
  window.ACS.doorEvidence=(openingRef,bid)=>{ const a=_archOf(bid);
    return a?archDoorConnectsConfirmed(a,openingRef):null; };
  window.ACS.archSummary=(bid)=>{ const a=_archOf(bid); return a?archSummary(a):null; };
  /* النموذج الإنشائي — للمطوّر فقط (Console). تمثيل فقط: لا تصميم ولا أحمال ولا
     تحجيم ولا تسليح ولا مطابقة كود، ولا احتياط عرض يُقدَّم كقياس إنشائي. */
  const _structOf=(bid,pos,rot)=>lastBuilding?
    compileStructure(lastBuilding,bid||'bld_0',pos||null,rot||0):null;
  window.ACS.structuralModel=(bid,pos,rot)=>_structOf(bid,pos,rot);
  window.ACS.structuralElements=(bid)=>{ const st=_structOf(bid); if(!st) return null;
    const pick=k=>(st[k]||[]).map(e=>({id:e.id,type:e.type,source:e.source,
      material_ref:e.material_ref===undefined?null:e.material_ref}));
    return {status:st.status,status_basis:st.status_basis,
      columns:pick('columns'),beams:pick('beams'),slabs:pick('slabs'),walls:pick('walls'),
      cores:pick('cores'),foundations:pick('foundations'),nodes:pick('nodes'),
      materials:(st.materials||[]).map(m=>({id:m.id,material:m.material,source:m.source})),
      relationships:(st.relationships||[]).map(r=>({id:r.id,type:r.type,from:r.from,to:r.to,
        status:r.status})),
      summary:structSummary(st)}; };
  window.ACS.structuralGrid=(bid)=>{ const st=_structOf(bid);
    return st?st.grid_systems.map(gs=>({id:gs.id,label:gs.label,origin:gs.origin,
      rotation_deg:gs.rotation_deg,source:gs.source,
      grids:gs.grids.map(g=>({id:g.id,axis:g.axis,label:g.label,position_m:g.position_m,
        source:g.source,world:structGridToWorld(st,gs,g,100)}))})):null; };
  window.ACS.structuralIssues=(bid)=>{ const st=_structOf(bid); return st?st.issues.slice():[]; };
  window.ACS.structuralElement=(id,bid)=>{ const st=_structOf(bid);
    return st?structElementById(st,id):null; };
  window.ACS.structuralSummary=(bid)=>{ const st=_structOf(bid);
    return st?structSummary(st):null; };
  window.ACS.structuralRenderItems=(bid)=>{ const st=_structOf(bid);
    return st?structRenderItems(st):[]; };
  window.ACS.structuralRuleInputs=(bid)=>{ const st=_structOf(bid);
    return st?structRuleInputs(st):{}; };
  /* اقتراح شبكة: مقترح صريح لا يُكتب في النموذج ولا يُعتمد تلقائياً */
  window.ACS.suggestStructuralGrid=(sx,sz,bid)=>lastBuilding?
    suggestStructuralGrid(lastBuilding,sx===undefined?null:sx,sz===undefined?null:sz,
      bid||'bld_0'):null;
  /* إظهار/إخفاء الطبقة الإنشائية — حالة عرض بحتة لا تدخل بصمة المراجعة */
  window.ACS.structuralLayerVisible=(on)=>{ const r=registry&&registry.STRUCT;
    if(!r) return false;
    if(on!==undefined){ globalThis.window?.ACS?.requestGuestRender?.(); r.visible=!!on; r.meshes.forEach(m=>{m.visible=!!on;}); }
    return !!r.visible; };
  /* أنظمة الكهروميكانيك — للمطوّر فقط (Console). تمثيل فقط: لا تصميم ولا حساب
     أحمال/تدفّق/ضغط ولا تحجيم ولا كفاية خدمة ولا مطابقة كود. */
  const _mepOf=(bid,pos,rot)=>lastBuilding?
    compileMep(lastBuilding,bid||'bld_0',pos||null,rot||0):null;
  window.ACS.mepModel=(bid,pos,rot)=>_mepOf(bid,pos,rot);
  window.ACS.mepSystems=(bid)=>{ const m=_mepOf(bid);
    return m?m.systems.map(s=>({id:s.id,system_type:s.system_type,discipline:s.discipline,
      name:s.name,medium:s.medium,source:s.source})):null; };
  window.ACS.mepElements=(bid)=>{ const m=_mepOf(bid); if(!m) return null;
    const pick=k=>(m[k]||[]).map(e=>({id:e.id,type:e.type,system_id:e.system_id,
      source:e.source}));
    return {status:m.status,status_basis:m.status_basis,
      nodes:pick('nodes'),segments:pick('segments'),equipment:pick('equipment'),
      terminals:pick('terminals'),adapted_terminals:pick('adapted_terminals'),
      risers:pick('risers'),penetrations:pick('penetrations'),
      relationships:(m.relationships||[]).map(r=>({id:r.id,type:r.type,from:r.from,to:r.to,
        status:r.status})),
      summary:mepSummary(m)}; };
  window.ACS.mepSystem=(id,bid)=>{ const m=_mepOf(bid); return m?mepSystemById(m,id):null; };
  window.ACS.mepElement=(id,bid)=>{ const m=_mepOf(bid); return m?mepElementById(m,id):null; };
  window.ACS.mepIssues=(bid)=>{ const m=_mepOf(bid); return m?m.issues.slice():[]; };
  window.ACS.mepInterferences=(bid)=>{ const m=_mepOf(bid); return m?mepInterferences(m):[]; };
  window.ACS.mepSummary=(bid)=>{ const m=_mepOf(bid); return m?mepSummary(m):null; };
  window.ACS.mepRenderItems=(bid)=>{ const m=_mepOf(bid); return m?mepRenderItems(m):[]; };
  window.ACS.mepRuleInputs=(bid)=>{ const m=_mepOf(bid); return m?mepRuleInputs(m):{}; };
  /* إظهار/إخفاء طبقة تخصّص — حالة عرض بحتة لا تدخل بصمة المراجعة */
  window.ACS.mepLayerVisible=(disc,on)=>{ const key='MEP_'+String(disc||'').toUpperCase();
    const r=registry&&registry[key];
    if(!r) return false;
    if(on!==undefined){ globalThis.window?.ACS?.requestGuestRender?.(); r.visible=!!on; r.meshes.forEach(x=>{x.visible=!!on;}); }
    return !!r.visible; };
  /* الحريق وسلامة الأرواح — للمطوّر فقط (Console). تمثيل وطوبولوجيا فقط:
     لا تصميم ولا محاكاة ولا تغطية ولا هيدروليك ولا مطابقة كود، والغياب ليس مخالفة. */
  const _flsOf=(bid,pos,rot)=>lastBuilding?
    compileFls(lastBuilding,bid||'bld_0',pos||null,rot||0):null;
  window.ACS.fireLifeSafety=(bid,pos,rot)=>_flsOf(bid,pos,rot);
  window.ACS.flsDevices=(bid)=>{ const f=_flsOf(bid);
    return f?f.devices.map(d=>({id:d.id,device_type:d.device_type,
      category:d.device_category,origin:d.origin,source:d.source,
      original_source:d.original_source===undefined?null:d.original_source,
      space_id:d.space_id,level_id:d.level_id,references:d.mep_element_id})):null; };
  window.ACS.flsSystems=(bid)=>{ const f=_flsOf(bid);
    return f?f.systems.map(s=>({id:s.id,mep_system_id:s.mep_system_id,
      mep_system_type:s.mep_system_type,role:s.role,origin:s.origin,source:s.source})):null; };
  window.ACS.flsZones=(bid)=>{ const f=_flsOf(bid); return f?f.zones.slice():null; };
  window.ACS.flsBarriers=(bid)=>{ const f=_flsOf(bid); return f?f.barriers.slice():null; };
  window.ACS.flsOpenings=(bid)=>{ const f=_flsOf(bid); return f?f.openings.slice():null; };
  window.ACS.flsExits=(bid)=>{ const f=_flsOf(bid); return f?f.exits.slice():null; };
  window.ACS.flsSigns=(bid)=>{ const f=_flsOf(bid); return f?f.signs.slice():null; };
  window.ACS.flsStairs=(bid)=>{ const f=_flsOf(bid); return f?f.stairs.slice():null; };
  window.ACS.flsIssues=(bid)=>{ const f=_flsOf(bid); return f?f.issues.slice():[]; };
  window.ACS.flsAudit=(bid)=>{ const f=_flsOf(bid); return f?flsAudit(f):null; };
  window.ACS.flsSummary=(bid)=>{ const f=_flsOf(bid); return f?flsSummary(f):null; };
  window.ACS.flsElement=(id,bid)=>{ const f=_flsOf(bid); return f?flsElementById(f,id):null; };
  window.ACS.flsRenderItems=(bid)=>{ const f=_flsOf(bid); return f?flsRenderItems(f):[]; };
  window.ACS.flsRuleInputs=(bid)=>{ const f=_flsOf(bid); return f?flsRuleInputs(f):{}; };
  /* واقعة قياس إخلاء مقتبَسة — بلا أي مقارنة بحدّ ولا حكم مطابقة */
  window.ACS.flsEgressFacts=(spaceId,bid)=>lastBuilding?
    flsEgressFacts(lastBuilding,bid||'bld_0',spaceId):null;
  window.ACS.flsLayerVisible=(layer,on)=>{ const key=String(layer||'').toUpperCase();
    const r=registry&&registry[key.indexOf('FLS_')===0?key:('FLS_'+key)];
    if(!r) return false;
    if(on!==undefined){ globalThis.window?.ACS?.requestGuestRender?.(); r.visible=!!on; r.meshes.forEach(x=>{x.visible=!!on;}); }
    return !!r.visible; };
  /* ---- عرض بصري وتقديم: تصوير يحفظ الهندسة. لا تعديل هندسي إطلاقاً ---- */
  let _visCache=null, _visKey=null;
  const _visOf=(opts)=>{ if(!lastBuilding) return null;
    opts=opts||{};
    const key=JSON.stringify([opts,lastBuilding]);
    if(_visKey===key) return _visCache;
    _visCache=compileVisualScene(lastBuilding,opts.building_id||'bld_0',
      opts.position||null,opts.rotation_deg||0,opts);
    _visKey=key; return _visCache; };
  window.ACS.visualScene=(opts)=>_visOf(opts);
  window.ACS.visualModes=()=>VIS_MODES.slice();
  window.ACS.visualThemes=()=>VIS_THEMES.slice();
  window.ACS.visualMaterials=()=>Object.keys(VIS_MATERIALS).sort()
    .map(k=>visMaterial(k));
  window.ACS.visualSummary=(opts)=>{ const s=_visOf(opts); return s?s.summary:null; };
  window.ACS.visualObjects=(layer,opts)=>{ const s=_visOf(opts);
    return s?(layer?visObjectsByLayer(s,String(layer).toUpperCase()):s.objects.slice()):[]; };
  window.ACS.visualObject=(id,opts)=>{ const s=_visOf(opts);
    return s?visObjectById(s,id):null; };
  window.ACS.visualValidate=(opts)=>{ const s=_visOf(opts);
    return s?visValidateScene(s):[]; };
  window.ACS.visualRuleInputs=(opts)=>{ const s=_visOf(opts);
    return s?visRuleInputs(s):{}; };
  window.ACS.visualLayerVisible=(layer,on,opts)=>{ const s=_visOf(opts);
    if(!s) return [false,'NO_MODEL',null];
    const r=visSetLayerVisible(s,layer,on);
    if(r[0]){ const key=String(layer).toUpperCase();
      const reg=registry&&registry[key==='ARCHITECTURE'?'WALL':key];
      Object.keys(registry||{}).forEach(k=>{ /* حالة عرض فقط */ }); }
    return r; };
  /* المساقط والقطاعات والواجهات — كلّها مشتقّة من الهندسة نفسها */
  // Use the inspector's current revision, including undo/redo, never the background scene.
  window.ACS.inspectionPlan=(state,index)=>visFloorPlan(state.arch,index,'TECHNICAL',state.project.building_id);
  window.ACS.floorPlan2D=(levelIndex,style,bid)=>lastBuilding?
    visFloorPlan(compileArchitecture(lastBuilding,bid||'bld_0',null,0),
      (levelIndex===undefined||levelIndex===null)?0:levelIndex,style||null,bid||'bld_0'):null;
  window.ACS.sectionView=(axis,position,bid)=>lastBuilding?
    visSection(compileArchitecture(lastBuilding,bid||'bld_0',null,0),axis||'x',
      (position===undefined)?null:position,bid||'bld_0'):null;
  window.ACS.elevationView=(face,bid)=>lastBuilding?
    visElevation(compileArchitecture(lastBuilding,bid||'bld_0',null,0),face||'NORTH',
      bid||'bld_0'):null;
  /* الكاميرات والأداء */
  window.ACS.cameraPresets=()=>VIS_CAMERA_PRESETS.slice();
  window.ACS.frameCamera=(preset,roomId,opts)=>{ const s=_visOf(opts);
    return s?visFrameCamera(s,preset,(roomId===undefined)?null:roomId):null; };
  window.ACS.visualInstancing=(opts)=>{ const s=_visOf(opts);
    return s?visInstancingPlan(s):null; };
  window.ACS.visualLod=(budget,opts)=>{ const s=_visOf(opts);
    return s?visLodPlan(s,(budget===undefined)?null:budget):null; };
  /* اللقطة وبياناتها — تنفيذ البكسل في المتصفّح، والوصف حتميّ ومتحقَّق منه */
  window.ACS.snapshotRequest=(o,opts)=>{ const s=_visOf(opts);
    return s?visSnapshotRequest(s,o||{}):null; };
  window.ACS.renderMetadata=(req,kind,at,opts)=>{ const s=_visOf(opts);
    return s?visRenderMetadata(s,req||null,kind||'DETERMINISTIC_RENDER',
      (at===undefined)?null:at,null):null; };
  window.ACS.renderCurrency=(meta,bid)=>lastBuilding?
    visCheckRenderCurrency(meta,lastBuilding,bid||'bld_0'):null;
  window.ACS.snapshot=(o,opts)=>{
    const s=_visOf(opts); if(!s) return null;
    const req=visSnapshotRequest(s,o||{});
    const meta=visRenderMetadata(s,req,'DETERMINISTIC_RENDER',null,null);
    let data=null;
    try{
      const prev={w:renderer.domElement.width,h:renderer.domElement.height,
        ratio:renderer.getPixelRatio()};
      renderer.setPixelRatio(1);
      renderer.setSize(req.width,req.height,false);
      if(camera.isPerspectiveCamera){ camera.aspect=req.width/req.height;
        camera.updateProjectionMatrix(); }
      renderer.render(scene,camera);
      data=renderer.domElement.toDataURL(req.format==='JPEG'?'image/jpeg':'image/png',
        req.quality);
      renderer.setPixelRatio(prev.ratio);
      renderer.setSize(innerWidth,innerHeight,false);
      if(camera.isPerspectiveCamera){ camera.aspect=innerWidth/innerHeight;
        camera.updateProjectionMatrix(); }
    }catch(e){ data=null; }
    return {request:req,metadata:meta,data_url:data,
      rendered:!!data,
      note:data?'a deterministic image of the compiled scene at the stated model hash'
                :'NOT VERIFIED — a real WebGL context is required to produce the pixels'}; };
  /* الذكاء الاصطناعي: واجهة فقط. لا مولّد ولا شبكة ولا أي مسار كتابة في النموذج */
  window.ACS.controlBuffers=(kinds,opts)=>{ const s=_visOf(opts);
    return s?visControlBuffers(s,kinds||null):null; };
  window.ACS.geometrySignature=(opts)=>{ const s=_visOf(opts);
    return s?visGeometrySignature(s,lastBuilding?
      compileArchitecture(lastBuilding,'bld_0',null,0):null):null; };
  window.ACS.aiEnhancementRequest=(prompt,buffers,strength,opts)=>{ const s=_visOf(opts);
    return s?visAiEnhancementRequest(s,prompt||null,buffers||null,
      (strength===undefined)?0.35:strength,
      lastBuilding?compileArchitecture(lastBuilding,'bld_0',null,0):null):null; };
  window.ACS.checkVisualConsistency=(req,reported,tol)=>
    visCheckConsistency(req,reported,(tol===undefined)?0.5:tol);
  /* التصدير: الهندسي يبقى بدلالته، والتقديمي منفصل وصريح */
  window.ACS.exportVisualScene=(presentationGlb,opts)=>{ const s=_visOf(opts);
    return s?visExportScene(s,!!presentationGlb):null; };
  window.ACS.presentationBlock=(opts)=>{ const s=_visOf(opts);
    return s?visPresentationBlock(s):null; };
  window.ACS.applyVisualMode=(mode,opts)=>applyVisualMode(mode,opts||{});
  window.ACS.clearVisualMode=()=>clearVisualMode();
  window.ACS.visualState=()=>VIS_STATE;
  window.ACS.visualAssets=()=>visAssetLibrary();
  window.ACS.validateVisualAsset=(a)=>visValidateAsset(a);
  /* ---- تنسيق بين التخصّصات: كشف وتتبّع فقط. لا إصلاح ولا إعادة توجيه ---- */
  let _coordCache=null, _coordKey=null;
  const _coordOf=(bid,pos,rot)=>{ if(!lastBuilding) return null;
    const key=JSON.stringify([bid||'bld_0',pos||null,rot||0,lastBuilding]);
    if(_coordKey===key) return _coordCache;
    _coordCache=compileCoordination(lastBuilding,bid||'bld_0',pos||null,rot||0,
      null,null,null,null,null);
    _coordKey=key; return _coordCache; };
  window.ACS.coordination=(bid,pos,rot)=>_coordOf(bid,pos,rot);
  window.ACS.clashes=(bid)=>{ const s=_coordOf(bid); return s?s.clashes.slice():[]; };
  window.ACS.clash=(id,bid)=>{ const s=_coordOf(bid); return s?coordClashById(s,id):null; };
  window.ACS.clashesByDiscipline=(a,b,bid)=>{ const s=_coordOf(bid);
    return s?coordFilterClashes(s,{discipline_a:a,discipline_b:b}):[]; };
  window.ACS.coordinationIssues=(bid)=>{ const s=_coordOf(bid);
    return s?s.clashes.filter(c=>c.type==='SEMANTIC_CONFLICT'||c.type==='INVALID_REFERENCE'):[]; };
  window.ACS.coordinationSummary=(bid)=>{ const s=_coordOf(bid); return s?s.summary:null; };
  window.ACS.coordinationPenetrations=(bid)=>{ const s=_coordOf(bid);
    return s?s.penetrations.slice():[]; };
  window.ACS.coordinationSuppressed=(bid)=>{ const s=_coordOf(bid);
    return s?s.suppressed.slice():[]; };
  window.ACS.coordinationRuleInputs=(bid)=>{ const s=_coordOf(bid);
    return s?coordRuleInputs(s):{}; };
  /* حالة التعارض تتغيّر بقرار بشري صريح فقط، ولا تُشتقّ من الهندسة */
  window.ACS.setClashStatus=(id,status,by,at,note,bid)=>{ const s=_coordOf(bid);
    return s?coordSetStatus(s,id,status,by,at,note):[false,'NO_MODEL',null]; };
  /* هل اللقطة ما زالت مطابقة للنموذج الحالي؟ القِدَم يُعلَن ولا يُخفى */
  window.ACS.coordinationSnapshotStatus=(snapshot,bid)=>lastBuilding?
    checkCoordSnapshot(snapshot||_coordOf(bid),lastBuilding,bid||'bld_0'):null;
  window.ACS.compareCoordinationRevisions=(a,b)=>coordReconcile(a,b);
  /* تصدير صريح للقطة التنسيق — لا يُدمَج في تصدير النموذج العادي إطلاقاً */
  window.ACS.exportCoordination=(bid)=>{ const s=_coordOf(bid);
    return s?coordExportSnapshot(s):null; };
  /* ---- إبراز للتصحيح: لا يغيّر مظهر النموذج ولا يُخبز في أي تصدير ---- */
  window.ACS.clashDebugView=(id,bid)=>{ const s=_coordOf(bid);
    return s?coordDebugView(s,id):null; };
  window.ACS.highlightClash=(id,bid)=>{
    const s=_coordOf(bid); if(!s) return null;
    const v=coordDebugView(s,id); if(!v) return null;
    _coordClearOverlay();
    const ids={}; v.highlight.forEach(x=>{ids[x]=true;});
    _coordOverlay.targets=[];
    Object.keys(registry).forEach(k=>{ registry[k].meshes.forEach(m=>{
      const u=m.userData||{};
      const eid=(u.struct&&u.struct.id)||(u.mep&&u.mep.id)||(u.fls&&u.fls.id)||u.element_id||
                (m.name||'').split('|').pop();
      if(ids[eid]||ids[m.name]){ _coordOverlay.targets.push({mesh:m,visible:m.visible});
        m.visible=true; } }); });
    if(v.marker&&window.__ACS_ADD_MARKER__) _coordOverlay.marker=window.__ACS_ADD_MARKER__(v.marker);
    _coordOverlay.active=id;
    return {clash_id:id,highlighted:_coordOverlay.targets.length,marker:!!_coordOverlay.marker,
      note:'debug overlay only — the model itself is unchanged and nothing is exported'}; };
  window.ACS.clearClashHighlight=()=>{ _coordClearOverlay(); return true; };
  const _coordOverlay={active:null,targets:[],marker:null};
  function _coordClearOverlay(){
    globalThis.window?.ACS?.requestGuestRender?.();
    _coordOverlay.targets.forEach(t=>{ t.mesh.visible=t.visible; });
    _coordOverlay.targets=[];
    if(_coordOverlay.marker&&window.__ACS_DEL_MARKER__) window.__ACS_DEL_MARKER__(_coordOverlay.marker);
    _coordOverlay.marker=null; _coordOverlay.active=null; }
  window.ACS.closePanel=()=>{ if(innerWidth<=820){
    if(window.ACS.setProjectPanelOpen) window.ACS.setProjectPanelOpen(false);
    else p.classList.remove('open');
  } };
})();

/* حفظ رابط الخادم بين الجلسات */
(function(){
  const el=document.getElementById('llmURL');
  if(window.ACS&&window.ACS.guest)return;
  try{ const s=localStorage.getItem('acs_llm'); if(s) el.value=s; }catch(e){}
  el.addEventListener('change',()=>{ try{ localStorage.setItem('acs_llm', el.value.trim()); }catch(e){}
    checkServer(); });
  checkServer();                       // فحص تلقائي عند الفتح — بلا تدخّل من الزائر
  setTimeout(()=>{ if(!SRV_OK) checkServer(true); }, 45000);   // الخوادم المجانية تنام؛ نعيد المحاولة
})();

/* جسر مع سكربت الدخول العادي: المحرّك جاهز الآن */
window.ACS = window.ACS || {};
window.ACS.showExample = showResidentialExample;
window.ACS.showVillaExample = showVillaExample;
window.ACS.sampleCopy = sampleCopy;
window.ACS.setModel = setModel;
// The approved version shown in the studio, read only: its revision and mesh count, or null
// (render/approved-in-studio.mjs adds window.ACS.setApprovedModel).
window.ACS.approvedModelState=approvedModelState;
window.ACS.guestView=guestView;
window.ACS.guestNorth=()=>guestNorth.state();
window.ACS.stagingState=stagingState;
window.ACS.streetState=streetState;
window.ACS.siteState=siteState;
window.ACS.setStaging=on=>{stagingOn=!!on;stagingChanged();return stagingState();};
window.ACS.setStagingNight=level=>{guestStaging?.setNight(level);stagingChanged();return stagingState();};
window.ACS.setGuestNight=setGuestNight;
window.ACS.guestNight=()=>!!guestNight;
window.ACS.guestViewState=guestViewState;
// «تجوّل في الفيلا التجريبية» on the first-visit card starts the walk (launch test 2026-12-02).
window.ACS.startWalk=()=>{if(!model)return false;setMode('walk');return true;};
window.ACS.walking=()=>walkState.active;
window.ACS.walkState=()=>({active:walkState.active,feet:walkState.feet,eye:walkState.eye,yaw:walkState.yaw,turned:walkState.turned||0,door:walkState.door,
  position:camera.position.toArray(),hint:document.getElementById('walkHint')?.textContent||''});
window.ACS.quickColourControls=o=>(o?.isMesh&&o.userData?.tag?quickColourControls(o):[]);
window.ACS.viewportBusy=()=>walkState.active||TOOL!=='none'||noteMode;
window.ACS.applyLocalEdit=applyLocalEdit;
window.ACS.localRoof={state:localRoofState,remove:()=>changeLocalRoof('remove'),restore:()=>changeLocalRoof('restore')};
/* F-27: المبنى المعروض حالياً — قراءة فقط. lastBuilding كان محبوساً داخل هذه
   الوحدة، فلم يكن لأي مقطع آخر طريق إلى النموذج النشط، ولهذا لم تكن لوحات
   المراحل ٦…٩٫٢ قابلة للفتح أصلاً (لا مشروع تُبنى عليه). لا نسخة ثانية ولا
   حالة موازية: هذا هو نفس المرجع الذي يعرضه العارض. */
window.ACS.exportModel = ()=>lastBuilding;
/* Engineer notes, read-only: the member's model tools hand the unexecuted ones, as text,
   to «تعديل بالكتابة» in the project (ui/guest-workspace.js). Nothing is sent from here. */
window.ACS.engineerNotes = ()=>notes.map(n=>({kind:n.kind,text:n.text,layer:n.layer,floor:n.floor,room:n.room,done:!!n.done}));
window.ACS.ready = true;
if(window.ACS.pending==='example'){ window.ACS.pending=null; showResidentialExample(); }

/* ========================= استيراد: JSON / DXF / صورة / PDF ========================= */
/* A room that comes without a door gets one, so it can be entered, and the page says the
   doors are assumed. It gets nothing else: the lights, sockets, air conditioner and smoke
   detector that used to be put in every opened room were never in the file (V-104). */
function decorateRoom(r){const w=+r.rect[2];
  if(!r.doors)r.doors=[{edge:'N',offset:Math.max(0.6,Math.min(w/2,w-0.6)),width:0.9,height:2.1}];
  if(!r.points)r.points=[];
  return r;}
/* An opened plan is one storey: the one that was drawn. It used to be repeated on three
   storeys above a lobby nobody drew, under tanks and solar panels nobody asked for, on a
   lot of 30 × 25 m nobody typed (V-104). The lot a visitor did not type is the plan's own
   extent and a metre around it. The roof is the canonical one, marked automatic and
   disclosed like every roof this device adds; a plan it cannot cover is shown without one. */
function wrapBuilding(rooms, W, D, given={}){
  // A drawing of several storeys laid on its ground storey (core/plan-import.mjs), and the
  // plot and site features the file draws, when it draws them.
  const storeys=Array.isArray(given.storeys)&&given.storeys.length>1?given.storeys:[{name:'الأرضي',rooms}];
  let maxX=0,maxZ=0;
  for(const s of storeys)for(const r of s.rooms){maxX=Math.max(maxX,(+r.rect[0]||0)+(+r.rect[2]||0));maxZ=Math.max(maxZ,(+r.rect[1]||0)+(+r.rect[3]||0));}
  for(const f of given.site?.features||[]){maxX=Math.max(maxX,f.rect[0]+f.rect[2]);maxZ=Math.max(maxZ,f.rect[1]+f.rect[3]);}
  const own=given.site||{};
  const site={w:Math.max(W||0,own.w||+(maxX+1).toFixed(2)),d:Math.max(D||0,own.d||+(maxZ+1).toFixed(2))};
  if(own.features?.length)site.features=own.features;
  if(own.boundary_wall===true)site.boundary_wall=true;
  const levels=storeys.map((s,i)=>({index:i,name:s.name,template:i?'level_'+i:'ground'}));
  const floors={};storeys.forEach((s,i)=>{floors[levels[i].template]={rooms:s.rooms};});
  const plan={site,floor_height:3.2,wall_h:3.0,wall_t:0.15,levels,floors};
  const [roofed,,reason]=withDefaultRoof(plan);
  return reason?plan:roofed;
}
/* ---- DXF: the rooms a drawing outlines, the doors it draws, what it leaves out (core/plan-import.mjs) ---- */
function dxfToBuilding(text,W,D){
  const read=readDxfPlan(text,{W,D});
  const fitW=W||30, fitD=D||25;
  for(const s of read.storeys)for(const r of s.rooms)if(!r.points)r.points=[];
  const b=wrapBuilding(read.rooms,read.trueScale?W:fitW,read.trueScale?D:fitD,{storeys:read.storeys,site:read.site});
  b.meta={...(b.meta||{}),north:'-Z',acs_dxf_import:{insunits:read.insunits,metres_per_unit:read.unit,true_scale:read.trueScale,
    doors_read:read.doorsRead,doors_assumed:read.said.between.length+read.said.alone.length,entrance_assumed:!!read.said.entrance,parts:read.parts,
    storeys:read.storeys.length,aligned_by:read.alignedBy,site_features:read.site?.features?.length||0,boundary_wall:!!read.site?.boundary_wall}};
  return {b,read};
}
/* An error a visitor reads is Arabic: a message this page wrote, else what the file is not. */
function importError(err,name){
  const msg=String(err&&err.message||'');
  if(/[\u0600-\u06FF]/.test(msg))return msg;
  if(/\.json$/i.test(name))return 'الملف ليس JSON سليمًا أو ليس بصيغة مشروع نقرؤها.';
  if(/\.dxf$/i.test(name))return 'تعذّرت قراءة ملف DXF هذا. '+SIGNED_IN_PATH;
  return 'تعذّر فتح الملف.';
}
/* ---- استقبال الملف ---- */
function fileToImage(f){return new Promise((res,rej)=>{const img=new Image();img.onload=()=>res(img);img.onerror=rej;img.src=URL.createObjectURL(f);});}
async function loadPdfJs(){
  const pdfjs=await import('/vendor/pdfjs@4.10.38/pdf.min.mjs');   // محلي — بلا CDN
  pdfjs.GlobalWorkerOptions.workerSrc='/vendor/pdfjs@4.10.38/pdf.worker.min.mjs';
  return pdfjs;
}
async function pdfFirstPage(f){
  const pdfjs=await loadPdfJs();
  const buf=await f.arrayBuffer(); const pdf=await pdfjs.getDocument({data:buf,isEvalSupported:false}).promise; const page=await pdf.getPage(1);
  const vp=page.getViewport({scale:2}); const c=document.createElement('canvas'); c.width=vp.width;c.height=vp.height;
  await page.render({canvasContext:c.getContext('2d'),viewport:vp}).promise;
  const img=new Image(); await new Promise(r=>{img.onload=r;img.src=c.toDataURL('image/png');}); return img;
}
/* استخراج نص الـPDF مع إعادة بناء الأسطر حسب الإحداثي الرأسي */
async function pdfText(f){
  const pdfjs=await loadPdfJs();
  const buf=await f.arrayBuffer(); const pdf=await pdfjs.getDocument({data:buf,isEvalSupported:false}).promise; let out='';
  for(let p=1;p<=pdf.numPages;p++){ const page=await pdf.getPage(p); const tc=await page.getTextContent();
    const lines={};
    tc.items.forEach(it=>{ if(!it.str) return; const y=Math.round(it.transform[5]);
      (lines[y]=lines[y]||[]).push([it.transform[4], it.str]); });
    Object.keys(lines).map(Number).sort((a,b)=>b-a).forEach(y=>{
      out += lines[y].sort((a,b)=>a[0]-b[0]).map(o=>o[1]).join(' ') + '\n'; });
    out+='\n';
  }
  return out;
}
/* يرسل صور المخطط لمحرّك الرؤية */
async function planToLLM(blobs, llm, W, D, nF, info){
  const fd=new FormData();
  blobs.forEach((b,i)=>fd.append('files', b, 'plan'+i+'.png'));
  fd.append('site_w', W); fd.append('site_d', D); fd.append('floors', nF);
  const bt=pickedType(document.getElementById('descText').value||'');
  if(bt&&bt!=='auto') fd.append('btype', bt);
  if((document.getElementById('strictMode')||{}).checked) fd.append('strict','1');
  const res=await __ACS_SHARED.acsFetchJSON('/v1/understand/image',{method:'POST',body:fd}, 900000);
  if(res.status!==ACS_NET.SUCCESS||!(res.body&&res.body.building))
    throw new Error(res.message+(res.request_id?(' · معرّف الطلب '+res.request_id):''));
  const data=res.body;
  setModel(data.building);
  info.textContent='✓ قُرئ المخطط بالرؤية — '+(data.rooms||'?')+' غرفة · '+(data.levels||'?')+' مستوى'
                   +' · '+window.ACS.trust.modelReviewSummary(data,document.documentElement.lang);
}
function canvasToBlob(c){return new Promise(res=>c.toBlob(res,'image/png'));}
async function pdfPagesToBlobs(f, maxPages){
  const pdfjs=await loadPdfJs(); const buf=await f.arrayBuffer();
  const pdf=await pdfjs.getDocument({data:buf,isEvalSupported:false}).promise; const out=[];
  const n=Math.min(pdf.numPages, maxPages||3);
  for(let p=1;p<=n;p++){ const page=await pdf.getPage(p);
    let sc=2; const vp0=page.getViewport({scale:1});
    sc=Math.min(2.2, 1600/Math.max(vp0.width,vp0.height));      // دقّة كافية للقراءة
    const vp=page.getViewport({scale:Math.max(sc,1)});
    const c=document.createElement('canvas'); c.width=vp.width; c.height=vp.height;
    await page.render({canvasContext:c.getContext('2d'),viewport:vp}).promise;
    out.push(await canvasToBlob(c));
  }
  return out;
}

async function handleImport(f){
  if(window.ACS&&window.ACS.guest&&!/\.(json|dxf)$/i.test(f.name)){
    document.getElementById('impInfo').textContent='يمكن استيراد JSON وDXF محليًا. سجّل الدخول لقراءة الصور وPDF بالذكاء.';return;
  }
  const info=document.getElementById('impInfo'), name=f.name.toLowerCase();
  // What the visitor typed, or null: an opened plan is not fitted to a lot nobody stated.
  const typedW=+document.getElementById('siteW').value||null,
        typedD=+document.getElementById('siteD').value||null;
  const W=typedW||30, D=typedD||25,
        nF=+document.getElementById('nFloors').value||3;
  info.textContent='جارٍ القراءة…';
  // On a phone the sheet closes over this line as soon as the plan is drawn, so what the
  // device assumed is also handed to the page that shows the drawing.
  const opened=assumed=>window.dispatchEvent(new CustomEvent('acs:local-import',{detail:{assumed}}));
  try{
    if(name.endsWith('.json')){ const data=JSON.parse(await f.text());
      if(data.levels&&data.floors){ setModel(data); info.textContent='تم استيراد JSON ✓'; }
      else { const drawn=Array.isArray(data.rooms)?data.rooms:[], noDoors=drawn.some(r=>!r||!r.doors);
        if(!drawn.length) throw new Error('لا توجد غرف في الملف.');
        const rooms=roomsFromList(drawn);
        if(noDoors)assumeDoors(rooms,{entrance:true});
        const b=wrapBuilding(rooms.map(decorateRoom),typedW||+data.site?.w||null,typedD||+data.site?.d||null);
        const assumed=noDoors?'الأبواب مفترضة حيث لم يحددها الملف.':'';
        setModel(b); info.textContent='تم استيراد JSON ✓ ('+arCount(drawn.length,ROOMS_AR)+' · دور واحد كما في الملف).'+(assumed&&' '+assumed);
        opened(assumed&&'رُسم الملف دورًا واحدًا كما هو. '+assumed); } }
    else if(name.endsWith('.dxf')){ const {b,read}=dxfToBuilding(await f.text(),typedW,typedD);
      // No door drawn in the file: the doors are the page's, said as before. Doors read from
      // the file's door swings: the ones the page added, and the entrance, are named.
      const doors=doorsSaid(b.floors.ground.rooms,read.said,read.doorsRead);
      const assumed=read.doorsRead?doors:'الأبواب مفترضة لأن الملف يرسم حدود الغرف فقط.';
      const notes=dxfNotes(read), n=read.storeys.length, count=read.storeys.reduce((t,s)=>t+s.rooms.length,0);
      setModel(b); info.textContent='تم استيراد DXF ✓ ('+arCount(count,ROOMS_AR)+' · '+storeysAr(n)+' كما في الملف · '
        +(b.meta.acs_dxf_import.true_scale?'بالأبعاد الفعلية للملف':'الملف بلا وحدة معلنة، فوُسِّع ليلائم حدود الموقع')
        +'). '+assumed+(!read.doorsRead&&doors?' '+doors:'')+(notes.length?' '+notes.join(' '):'');
      // Beside the drawing: what was assumed, and anything in the file that was not drawn.
      const told=dxfNotes(read,{drawn:false});
      opened('رُسم المخطط '+storeysAr(n,true)+' كما في الملف. '+assumed+(told.length?' '+told.join(' '):'')); }
    else if(name.endsWith('.pdf')){
      // (أ) الأفضل: أرسل الـPDF نفسه لمحرّك الفهم — استخراج نصّ سليم + مواضع دقيقة
      const llm=srvURL();
      if(llm){
        info.textContent='🤖 إرسال الـPDF لمحرّك الفهم (LLM)… قد يأخذ دقيقة.';
        try{
          const fd=new FormData(); fd.append('file', f);
          const bt0=(document.getElementById('bType')||{}).value||'auto';
          if(bt0!=='auto') fd.append('btype', bt0);
          const res=await __ACS_SHARED.acsFetchJSON('/v1/understand/pdf',{method:'POST',body:fd}, 900000);
          if(res.http===422){                       // PDF بلا نص = مخطط مرسوم → الرؤية
            info.textContent='📐 المخطط مرسوم بلا نص — أقرأه بالرؤية… قد يأخذ دقيقة.';
            const blobs=await pdfPagesToBlobs(f,3);
            await planToLLM(blobs, llm, W, D, nF, info);
            return;
          }
          if(res.status!==ACS_NET.SUCCESS||!(res.body&&res.body.building))
            throw new Error(res.message+(res.request_id?(' · معرّف الطلب '+res.request_id):''));
          const data=res.body;
          setModel(data.building);
          info.textContent='✓ تولّد بالذكاء من الـPDF — '+(data.rooms||'?')+' غرفة · '+(data.levels||'?')+' مستوى';
          return;
        }catch(e){ info.textContent='تعذّر عبر LLM ('+e.message+') — نجرّب القراءة المحلية…'; }
      }
      // (ب) احتياطي: قراءة محلية بلا خادم
      info.textContent='جارٍ قراءة نص الـPDF محلياً…';
      let txt=''; try{ txt=await pdfText(f); }catch(e){ txt=''; }
      const meta=detectMeta(txt);
      const b=parseDescription(txt, meta.W||W, meta.D||D, meta.nF||nF);
      const nR=b.floors.typical.rooms.length;
      if(nR>=3){ setModel(b);
        // A curved or angled shape, or an element ACS does not draw yet, its text states is said in its own words.
        const shapes=[...statedShapes(txt),...statedFeatures(txt)].map(s=>'«'+s.label+'»: '+s.shown).join('؛ ');
        info.textContent='✓ تولّد من نص الـPDF — '+arCount(nR,ROOMS_AR)+' · أرض '+(meta.W||W)+'×'+(meta.D||D)+' · '+arCount(meta.nF||nF,['دور واحد','دوران','أدوار','دور'])
          +(shapes?' · '+shapes:''); }
      else {
        // مخطط مصوّر بلا نص: اقرأه بالرؤية دائماً — لا نطلب من العميل رسمه يدوياً
        if(llm){
          try{ info.textContent='📐 مخطط مرسوم — أقرأه بالرؤية…';
               const blobs=await pdfPagesToBlobs(f,3);
               await planToLLM(blobs, llm, W, D, nF, info); return; }
          catch(e){}
        }
        offerTracer(await pdfFirstPage(f), info, 'تعذّرت القراءة الآلية للمخطط.');
      }
    }
    else if(f.type.startsWith('image/')||/\.(png|jpe?g|webp)$/.test(name)){
      const llm=srvURL();
      if(llm){
        info.textContent='📐 قراءة المخطط بالرؤية… قد يأخذ دقيقة.';
        try{ await planToLLM([f], llm, W, D, nF, info); return; }
        catch(e){ info.textContent='تعذّرت القراءة بالرؤية ('+e.message+') — افتح محرّر الرسم.'; }
      }
      offerTracer(f, info, !llm ? 'محرّك القراءة غير متاح الآن.' : 'تعذّرت القراءة الآلية.');
    }
    else info.textContent='صيغة غير مدعومة (JSON / DXF / صورة / PDF).';
  }catch(err){ info.textContent='خطأ: '+importError(err,name); console.error(err); }
}
/* محرّر الرسم اليدوي لم يعد يُفتح تلقائياً — يبقى مخرجاً أخيراً باختيار المستخدم */
async function offerTracer(fileOrImg, info, why){
  info.innerHTML = why + ' يمكنك إعادة المحاولة، أو رسم الغرف يدوياً كحلّ أخير.'
    + ' <button class="ghost acs-mt-6" id="trFallback">✏️ رسم يدوي</button>';
  const b=document.getElementById('trFallback');
  if(b) b.onclick=async()=>{
    const img=(fileOrImg instanceof Blob) ? await fileToImage(fileOrImg) : fileOrImg;
    openTracer(img);
  };
}
document.getElementById('impFile').onchange=e=>{ if(e.target.files[0]) handleImport(e.target.files[0]); };
// Launch goal «الكلام» (2026-12-09): the visitor speaks the description instead of typing it.
// The browser writes the words into the box; nothing is read until «ابنِ» is pressed.
attachVoiceInput(document.getElementById('descText'));

/* ---- محرّر رسم الغرف فوق المخطط ---- */
let trImg=null, trRooms=[], trStart=null, trView=1;
const trCanvas=document.getElementById('trCanvas'), trCtx=trCanvas.getContext('2d');
function openTracer(img){ trImg=img; trRooms=[];
  const maxW=Math.min(innerWidth-30,1500), maxH=innerHeight-100;
  trView=Math.min(maxW/img.naturalWidth, maxH/img.naturalHeight, 1);
  trCanvas.width=Math.round(img.naturalWidth*trView); trCanvas.height=Math.round(img.naturalHeight*trView);
  document.getElementById('tracer').style.display='flex'; drawTracer(); updTrCount(); }
function drawTracer(){ trCtx.clearRect(0,0,trCanvas.width,trCanvas.height);
  trCtx.drawImage(trImg,0,0,trCanvas.width,trCanvas.height);
  trCtx.lineWidth=2; trCtx.font='13px sans-serif';
  trRooms.forEach((r,i)=>{ trCtx.fillStyle='rgba(56,189,248,0.16)'; trCtx.strokeStyle='#38bdf8';
    trCtx.fillRect(r.x*trView,r.y*trView,r.w*trView,r.h*trView);
    trCtx.strokeRect(r.x*trView,r.y*trView,r.w*trView,r.h*trView);
    trCtx.fillStyle='#eaf4ff'; trCtx.fillText('غرفة '+(i+1), r.x*trView+5, r.y*trView+16); }); }
function trPos(e){const rc=trCanvas.getBoundingClientRect(); return [(e.clientX-rc.left)/trView,(e.clientY-rc.top)/trView];}
trCanvas.addEventListener('mousedown',e=>{trStart=trPos(e);});
trCanvas.addEventListener('mousemove',e=>{ if(!trStart)return; const [x,y]=trPos(e); drawTracer();
  trCtx.strokeStyle='#22c55e'; trCtx.setLineDash([6,4]);
  trCtx.strokeRect(trStart[0]*trView,trStart[1]*trView,(x-trStart[0])*trView,(y-trStart[1])*trView); trCtx.setLineDash([]); });
addEventListener('mouseup',e=>{ if(!trStart)return; const [x,y]=trPos(e);
  const rx=Math.min(trStart[0],x),ry=Math.min(trStart[1],y),rw=Math.abs(x-trStart[0]),rh=Math.abs(y-trStart[1]);
  trStart=null; if(rw>8&&rh>8){trRooms.push({x:rx,y:ry,w:rw,h:rh}); drawTracer(); updTrCount();} });
function updTrCount(){document.getElementById('trCount').textContent=arCount(trRooms.length,ROOMS_AR);}
document.getElementById('trUndo').onclick=()=>{trRooms.pop();drawTracer();updTrCount();};
document.getElementById('trClear').onclick=()=>{trRooms=[];drawTracer();updTrCount();};
document.getElementById('trClose').onclick=()=>{document.getElementById('tracer').style.display='none';};
document.getElementById('trGen').onclick=()=>{
  if(!trRooms.length){document.getElementById('trCount').textContent='ارسم غرفة أولاً';return;}
  const Wm=+document.getElementById('trW').value||30, mpp=Wm/trImg.naturalWidth, Dm=trImg.naturalHeight*mpp;
  const rooms=trRooms.map((r,i)=>decorateRoom({id:'room'+(i+1),
    rect:[+(r.x*mpp).toFixed(2),+(r.y*mpp).toFixed(2),+(r.w*mpp).toFixed(2),+(r.h*mpp).toFixed(2)]}));
  document.getElementById('tracer').style.display='none';
  setModel(wrapBuilding(rooms, Wm, +Dm.toFixed(1)));
};

/* ========================= مثال عمارة الرياض (مضمّن) ========================= */
// Synthetic example: prior default roof utilities were illustrations, not user requests.
// A footprint-based canonical roof is now added by the sample boundary.
const EXAMPLE = {
  "meta": { "name": "Riyadh Residential 30x25", "city": "Riyadh", "north": "-Z" },
  "site": { "w": 30.0, "d": 25.0 },
  "floor_height": 3.2,
  "wall_h": 3.0,
  "wall_t": 0.15,

  "levels": [
    { "index": 0, "name": "الأرضي",  "template": "ground" },
    { "index": 1, "name": "الأول",   "template": "typical" },
    { "index": 2, "name": "الثاني",  "template": "typical" },
    { "index": 3, "name": "الثالث",  "template": "typical" },
    { "index": 4, "name": "الرابع",  "template": "typical" }
  ],

  "floors": {
    "ground": {
      "rooms": [
        {
          "id": "lobby", "rect": [10, 1, 10, 8], "wall_h": 3.0,
          "doors": [
            { "edge": "N", "offset": 5, "width": 2.5, "height": 2.5, "material": "glass" },
            { "edge": "S", "offset": 5, "width": 2.0, "height": 2.1 }
          ],
          "windows": [ { "edge": "N", "offset": 1.5, "width": 2.0, "sill": 1.0, "height": 1.6 } ],
          "points": [
            { "type": "light", "x": 3, "z": 4 }, { "type": "light", "x": 7, "z": 4 },
            { "type": "camera", "x": 0.5, "z": 0.5 }, { "type": "camera", "x": 9.5, "z": 0.5 },
            { "type": "tv", "x": 9.8, "z": 4 }, { "type": "smoke", "x": 5, "z": 4 },
            { "type": "sprinkler", "x": 2.5, "z": 2 }, { "type": "sprinkler", "x": 7.5, "z": 6 },
            { "type": "outlet", "x": 5, "z": 0.2 }, { "type": "ac", "x": 5, "z": 0.2 }
          ],
          "furniture": [
            { "name": "reception", "x": 5, "z": 4, "w": 2.4, "d": 0.8, "h": 1.1, "mat": "counter" },
            { "name": "sofa", "x": 8, "z": 2, "w": 1.8, "d": 0.9, "h": 0.8, "mat": "furn_soft" },
            { "name": "sofa", "x": 8, "z": 6, "w": 1.8, "d": 0.9, "h": 0.8, "mat": "furn_soft" },
            { "name": "coffee", "x": 8, "z": 4, "w": 1.0, "d": 0.6, "h": 0.45, "mat": "furn" }
          ]
        },
        { "id": "elevator1", "rect": [12.5, 9.2, 1.8, 2.0],
          "doors": [ { "edge": "N", "offset": 0.9, "width": 0.9, "height": 2.1 } ],
          "points": [ { "type": "light", "x": 0.9, "z": 1.0 }, { "type": "camera", "x": 0.3, "z": 0.3 } ] },
        { "id": "elevator2", "rect": [15.0, 9.2, 1.8, 2.0],
          "doors": [ { "edge": "N", "offset": 0.9, "width": 0.9, "height": 2.1 } ],
          "points": [ { "type": "light", "x": 0.9, "z": 1.0 }, { "type": "camera", "x": 0.3, "z": 0.3 } ] },
        { "id": "stair1", "rect": [10.0, 9.2, 2.0, 3.0],
          "doors": [ { "edge": "N", "offset": 1.0, "width": 0.95, "height": 2.1 } ],
          "points": [ { "type": "light", "x": 1.0, "z": 1.5 }, { "type": "exit", "x": 1.0, "z": 0.2 } ] },
        { "id": "stair2", "rect": [18.0, 9.2, 2.0, 3.0],
          "doors": [ { "edge": "N", "offset": 1.0, "width": 0.95, "height": 2.1 } ],
          "points": [ { "type": "light", "x": 1.0, "z": 1.5 }, { "type": "exit", "x": 1.0, "z": 0.2 } ] },
        { "id": "guard", "rect": [1, 1, 3, 3],
          "doors": [ { "edge": "E", "offset": 1.5, "width": 0.9, "height": 2.1 } ],
          "windows": [ { "edge": "N", "offset": 1.5, "width": 1.2, "sill": 1.0, "height": 1.2 } ],
          "points": [ { "type": "light", "x": 1.5, "z": 1.5 }, { "type": "outlet", "x": 0.3, "z": 1.5 },
                      { "type": "camera", "x": 2.7, "z": 0.3 } ] },
        { "id": "electrical", "rect": [4.2, 1, 3, 3],
          "doors": [ { "edge": "E", "offset": 1.5, "width": 0.9, "height": 2.1 } ],
          "points": [ { "type": "light", "x": 1.5, "z": 1.5 }, { "type": "smoke", "x": 1.5, "z": 1.5 } ] },
        { "id": "generator", "rect": [1, 21, 4, 3],
          "doors": [ { "edge": "N", "offset": 2.0, "width": 1.1, "height": 2.1 } ],
          "points": [ { "type": "light", "x": 2, "z": 1.5 }, { "type": "smoke", "x": 2, "z": 1.5 } ] },
        { "id": "parking", "rect": [21, 12, 8, 12], "wall_h": 3.0,
          "points": [
            { "type": "light", "x": 2, "z": 3 }, { "type": "light", "x": 6, "z": 3 },
            { "type": "light", "x": 2, "z": 9 }, { "type": "light", "x": 6, "z": 9 },
            { "type": "ev", "x": 7, "z": 11 }, { "type": "camera", "x": 0.3, "z": 0.3 },
            { "type": "camera", "x": 7.7, "z": 11.7 } ],
          "furniture": [
            { "name": "car", "x": 2, "z": 2, "w": 2.0, "d": 4.5, "h": 1.4, "mat": "furn" },
            { "name": "car", "x": 5, "z": 2, "w": 2.0, "d": 4.5, "h": 1.4, "mat": "furn" },
            { "name": "car", "x": 2, "z": 8, "w": 2.0, "d": 4.5, "h": 1.4, "mat": "furn" }
          ] }
      ]
    },

    "typical": {
      "rooms": [
        {
          "id": "corridor", "rect": [13, 2, 2, 21], "wall_h": 3.0,
          "doors": [
            { "edge": "W", "offset": 8, "width": 1.1, "height": 2.1 },
            { "edge": "E", "offset": 8, "width": 1.1, "height": 2.1 }
          ],
          "points": [
            { "type": "spot", "x": 1, "z": 3 }, { "type": "spot", "x": 1, "z": 7 },
            { "type": "spot", "x": 1, "z": 11 }, { "type": "spot", "x": 1, "z": 15 },
            { "type": "spot", "x": 1, "z": 19 },
            { "type": "camera", "x": 0.3, "z": 0.3 }, { "type": "camera", "x": 1.7, "z": 20 },
            { "type": "smoke", "x": 1, "z": 6 }, { "type": "smoke", "x": 1, "z": 15 },
            { "type": "sprinkler", "x": 1, "z": 10 }, { "type": "vent", "x": 1, "z": 4 }
          ]
        },

        {
          "id": "majlis", "rect": [0.5, 0.5, 6, 5], "wall_h": 3.0,
          "doors": [ { "edge": "E", "offset": 2.5, "width": 0.9, "height": 2.1, "material": "oak" } ],
          "windows": [ { "edge": "N", "offset": 3.0, "width": 4.0, "sill": 0.9, "height": 2.0 } ],
          "points": [
            { "type": "light", "x": 3, "z": 2.5 },
            { "type": "tv", "x": 5.8, "z": 2.5 },
            { "type": "outlet", "x": 5.8, "z": 1.9 }, { "type": "outlet", "x": 5.8, "z": 2.3 },
            { "type": "outlet", "x": 5.8, "z": 2.7 }, { "type": "outlet", "x": 5.8, "z": 3.1 },
            { "type": "network", "x": 5.8, "z": 1.5 },
            { "type": "switch", "x": 5.7, "z": 0.6 },
            { "type": "ac", "x": 3, "z": 0.2 },
            { "type": "smoke", "x": 3, "z": 2.5 }, { "type": "sprinkler", "x": 1.5, "z": 3.5 }
          ],
          "furniture": [
            { "name": "sofa", "x": 3, "z": 0.6, "w": 4.0, "d": 0.8, "h": 0.8, "mat": "furn_soft" },
            { "name": "sofa", "x": 0.7, "z": 2.5, "w": 0.8, "d": 3.0, "h": 0.8, "mat": "furn_soft" },
            { "name": "sofa", "x": 3, "z": 4.4, "w": 4.0, "d": 0.8, "h": 0.8, "mat": "furn_soft" },
            { "name": "table", "x": 3, "z": 2.5, "w": 1.4, "d": 0.8, "h": 0.4, "mat": "furn" }
          ]
        },

        {
          "id": "living", "rect": [0.5, 6, 8, 6], "wall_h": 3.0,
          "doors": [ { "edge": "E", "offset": 3.0, "width": 1.0, "height": 2.1 } ],
          "windows": [ { "edge": "S", "offset": 4.0, "width": 3.0, "sill": 0.3, "height": 2.4 } ],
          "points": [
            { "type": "light", "x": 2.5, "z": 3 }, { "type": "light", "x": 5.5, "z": 3 },
            { "type": "tv", "x": 4, "z": 5.8 },
            { "type": "outlet", "x": 1, "z": 0.2 }, { "type": "outlet", "x": 3, "z": 0.2 },
            { "type": "outlet", "x": 5, "z": 0.2 }, { "type": "outlet", "x": 7, "z": 0.2 },
            { "type": "outlet", "x": 0.2, "z": 2 }, { "type": "outlet", "x": 0.2, "z": 4 },
            { "type": "outlet", "x": 7.8, "z": 2 }, { "type": "outlet", "x": 7.8, "z": 4 },
            { "type": "usb", "x": 1.5, "z": 1 }, { "type": "usb", "x": 2.0, "z": 1 },
            { "type": "network", "x": 7.8, "z": 3 },
            { "type": "camera", "x": 0.3, "z": 0.3 },
            { "type": "ac", "x": 4, "z": 5.8 }, { "type": "smoke", "x": 4, "z": 3 }
          ],
          "furniture": [
            { "name": "Lsofa", "x": 2, "z": 1.2, "w": 3.5, "d": 0.9, "h": 0.8, "mat": "furn_soft" },
            { "name": "Lsofa", "x": 0.9, "z": 2.5, "w": 0.9, "d": 2.5, "h": 0.8, "mat": "furn_soft" },
            { "name": "dining", "x": 5.5, "z": 3, "w": 2.2, "d": 1.0, "h": 0.75, "mat": "furn" }
          ]
        },

        {
          "id": "kitchen", "rect": [0.5, 12.5, 5, 4], "wall_h": 3.0,
          "doors": [ { "edge": "N", "offset": 2.5, "width": 1.0, "height": 2.1 } ],
          "windows": [ { "edge": "W", "offset": 2.0, "width": 1.2, "sill": 1.1, "height": 1.2 } ],
          "points": [
            { "type": "light", "x": 2.5, "z": 2 },
            { "type": "outlet", "x": 1, "z": 0.2 }, { "type": "outlet", "x": 2, "z": 0.2 },
            { "type": "outlet", "x": 3, "z": 0.2 }, { "type": "outlet", "x": 4, "z": 0.2 },
            { "type": "network", "x": 0.2, "z": 2 }, { "type": "smoke", "x": 2.5, "z": 2 },
            { "type": "ac", "x": 2.5, "z": 3.8 }
          ],
          "furniture": [
            { "name": "counter", "x": 2.5, "z": 0.4, "w": 4.6, "d": 0.6, "h": 0.9, "mat": "counter" },
            { "name": "island", "x": 2.5, "z": 2.2, "w": 3.0, "d": 0.9, "h": 0.9, "mat": "counter" },
            { "name": "fridge", "x": 0.5, "z": 3.4, "w": 0.8, "d": 0.8, "h": 1.9, "mat": "furn" }
          ]
        },

        {
          "id": "master_bed", "rect": [0.5, 17, 6, 5], "wall_h": 3.0,
          "doors": [ { "edge": "N", "offset": 3.0, "width": 1.0, "height": 2.1 } ],
          "windows": [ { "edge": "S", "offset": 3.0, "width": 3.5, "sill": 0.4, "height": 2.2 } ],
          "points": [
            { "type": "light", "x": 3, "z": 2.5 },
            { "type": "tv", "x": 3, "z": 0.2 },
            { "type": "outlet", "x": 1.5, "z": 4.5 }, { "type": "outlet", "x": 4.5, "z": 4.5 },
            { "type": "usb", "x": 1.7, "z": 4.5 }, { "type": "usb", "x": 4.3, "z": 4.5 },
            { "type": "network", "x": 0.2, "z": 3 },
            { "type": "switch", "x": 3.5, "z": 0.4 }, { "type": "switch", "x": 1.5, "z": 4.3 },
            { "type": "camera", "x": 0.3, "z": 0.3 },
            { "type": "ac", "x": 3, "z": 4.8 }, { "type": "smoke", "x": 3, "z": 2.5 }
          ],
          "furniture": [
            { "name": "kingbed", "x": 3, "z": 3.6, "w": 2.0, "d": 2.1, "h": 0.6, "mat": "furn_soft" },
            { "name": "wardrobe", "x": 0.7, "z": 2, "w": 0.7, "d": 3.5, "h": 2.4, "mat": "furn" },
            { "name": "desk", "x": 5, "z": 4.2, "w": 1.4, "d": 0.7, "h": 0.75, "mat": "furn" }
          ]
        },
        { "id": "closet", "rect": [6.7, 17, 3, 3.5],
          "doors": [ { "edge": "W", "offset": 1.5, "width": 0.8, "height": 2.1 } ],
          "points": [ { "type": "light", "x": 1.5, "z": 1.7 }, { "type": "switch", "x": 0.4, "z": 1.5 } ],
          "furniture": [ { "name": "island", "x": 1.5, "z": 1.7, "w": 1.5, "d": 0.7, "h": 0.9, "mat": "furn" } ] },
        { "id": "master_bath", "rect": [9.9, 17, 3, 3.5],
          "doors": [ { "edge": "W", "offset": 1.5, "width": 0.8, "height": 2.1 } ],
          "points": [ { "type": "light", "x": 1.5, "z": 1.7 }, { "type": "outlet", "x": 0.4, "z": 1 },
                      { "type": "vent", "x": 1.5, "z": 1.7 } ] },

        { "id": "bed2", "rect": [7, 0.5, 4.5, 4.5], "wall_h": 3.0,
          "doors": [ { "edge": "S", "offset": 2.2, "width": 0.9, "height": 2.1 } ],
          "windows": [ { "edge": "N", "offset": 2.2, "width": 1.5, "sill": 1.0, "height": 1.5 } ],
          "points": [ { "type": "light", "x": 2.2, "z": 2.2 }, { "type": "tv", "x": 2.2, "z": 0.2 },
                      { "type": "outlet", "x": 1, "z": 4.3 }, { "type": "outlet", "x": 3.5, "z": 4.3 },
                      { "type": "usb", "x": 1.2, "z": 4.3 }, { "type": "network", "x": 0.2, "z": 2 },
                      { "type": "ac", "x": 2.2, "z": 0.2 }, { "type": "smoke", "x": 2.2, "z": 2.2 } ],
          "furniture": [ { "name": "bed", "x": 2.2, "z": 3.2, "w": 1.6, "d": 2.0, "h": 0.6, "mat": "furn_soft" },
                         { "name": "desk", "x": 4, "z": 1, "w": 1.2, "d": 0.6, "h": 0.75, "mat": "furn" } ] },

        { "id": "kids", "rect": [7, 5.2, 4.5, 4], "wall_h": 3.0,
          "doors": [ { "edge": "S", "offset": 2.2, "width": 0.9, "height": 2.1 } ],
          "windows": [ { "edge": "E", "offset": 2.0, "width": 1.4, "sill": 1.0, "height": 1.4 } ],
          "points": [ { "type": "light", "x": 2.2, "z": 2 }, { "type": "outlet", "x": 1, "z": 0.2 },
                      { "type": "outlet", "x": 3.5, "z": 0.2 }, { "type": "smoke", "x": 2.2, "z": 2 },
                      { "type": "ac", "x": 2.2, "z": 0.2 } ],
          "furniture": [ { "name": "bed", "x": 1.2, "z": 3, "w": 1.0, "d": 2.0, "h": 0.6, "mat": "furn_soft" },
                         { "name": "bed", "x": 3.2, "z": 3, "w": 1.0, "d": 2.0, "h": 0.6, "mat": "furn_soft" } ] },

        { "id": "maid", "rect": [7, 10, 3, 3],
          "doors": [ { "edge": "S", "offset": 1.5, "width": 0.8, "height": 2.1 } ],
          "points": [ { "type": "light", "x": 1.5, "z": 1.5 }, { "type": "outlet", "x": 0.3, "z": 1.5 } ],
          "furniture": [ { "name": "bed", "x": 1, "z": 1.8, "w": 0.9, "d": 1.9, "h": 0.5, "mat": "furn_soft" } ] },
        { "id": "laundry", "rect": [10.2, 10, 2.8, 3],
          "doors": [ { "edge": "S", "offset": 1.4, "width": 0.8, "height": 2.1 } ],
          "points": [ { "type": "light", "x": 1.4, "z": 1.5 }, { "type": "outlet", "x": 0.5, "z": 0.2 } ],
          "furniture": [ { "name": "washer", "x": 0.8, "z": 0.6, "w": 0.7, "d": 0.7, "h": 0.9, "mat": "furn" },
                         { "name": "dryer", "x": 1.7, "z": 0.6, "w": 0.7, "d": 0.7, "h": 0.9, "mat": "furn" } ] },

        { "id": "apt2_living", "rect": [16, 0.5, 6, 6], "wall_h": 3.0,
          "doors": [ { "edge": "W", "offset": 3.0, "width": 1.0, "height": 2.1 } ],
          "windows": [ { "edge": "N", "offset": 3.0, "width": 3.0, "sill": 0.9, "height": 2.0 } ],
          "points": [ { "type": "light", "x": 3, "z": 3 }, { "type": "tv", "x": 5.8, "z": 3 },
                      { "type": "outlet", "x": 2, "z": 0.2 }, { "type": "outlet", "x": 4, "z": 0.2 },
                      { "type": "camera", "x": 0.3, "z": 0.3 }, { "type": "ac", "x": 3, "z": 0.2 } ],
          "furniture": [ { "name": "sofa", "x": 3, "z": 5, "w": 3.0, "d": 0.9, "h": 0.8, "mat": "furn_soft" } ] },
        { "id": "apt2_bed", "rect": [16, 7, 6, 5], "wall_h": 3.0,
          "doors": [ { "edge": "W", "offset": 2.5, "width": 0.9, "height": 2.1 } ],
          "windows": [ { "edge": "E", "offset": 2.5, "width": 2.0, "sill": 0.9, "height": 1.6 } ],
          "points": [ { "type": "light", "x": 3, "z": 2.5 }, { "type": "outlet", "x": 1, "z": 4.5 },
                      { "type": "outlet", "x": 5, "z": 4.5 }, { "type": "ac", "x": 3, "z": 0.2 } ],
          "furniture": [ { "name": "bed", "x": 3, "z": 3.5, "w": 1.8, "d": 2.0, "h": 0.6, "mat": "furn_soft" } ] },
        { "id": "apt2_kitchen", "rect": [16, 12.5, 5, 4],
          "doors": [ { "edge": "N", "offset": 2.5, "width": 1.0, "height": 2.1 } ],
          "points": [ { "type": "light", "x": 2.5, "z": 2 }, { "type": "outlet", "x": 2, "z": 0.2 },
                      { "type": "smoke", "x": 2.5, "z": 2 } ],
          "furniture": [ { "name": "counter", "x": 2.5, "z": 0.4, "w": 4.5, "d": 0.6, "h": 0.9, "mat": "counter" } ] },
        { "id": "apt2_master", "rect": [16, 17, 6, 5],
          "doors": [ { "edge": "N", "offset": 3.0, "width": 1.0, "height": 2.1 } ],
          "windows": [ { "edge": "S", "offset": 3.0, "width": 3.5, "sill": 0.4, "height": 2.2 } ],
          "points": [ { "type": "light", "x": 3, "z": 2.5 }, { "type": "tv", "x": 3, "z": 0.2 },
                      { "type": "outlet", "x": 1.5, "z": 4.5 }, { "type": "outlet", "x": 4.5, "z": 4.5 },
                      { "type": "camera", "x": 5.7, "z": 0.3 }, { "type": "ac", "x": 3, "z": 4.8 } ],
          "furniture": [ { "name": "kingbed", "x": 3, "z": 3.5, "w": 2.0, "d": 2.1, "h": 0.6, "mat": "furn_soft" } ] }
      ]
    }
  }
};

/* ═══════════ ربط شريط الأدوات العائم وأدوات المهندس ═══════════
   (يُنفَّذ في نهاية الوحدة بعد تعريف كل الدوال) */
document.querySelectorAll('#camBar button[data-view]').forEach(b=>{
  b.onclick=()=>setMode(b.dataset.view);
});
document.querySelectorAll('#camBar button[data-tool]').forEach(b=>{
  b.onclick=()=>setTool(b.dataset.tool);
});
document.getElementById('cbShot').onclick=()=>document.getElementById('bShot').click();
document.getElementById('cbNote').onclick=()=>{
  document.getElementById('bNoteMode').click();
  document.getElementById('cbNote').classList.toggle('on', noteMode);
};
document.getElementById('cbClip').onclick=()=>{
  const el=document.getElementById('clipBox');
  const show=el.classList.contains('acs-hidden')
    || !(el.style.display&&el.style.display!=='none');
  /* الإخفاء الابتدائي صنفٌ الآن (style-src 'self')، فالإظهار يزيله */
  el.classList.toggle('acs-hidden', !show);
  el.style.display=show?'block':'none';
  const hint=document.getElementById('clipHint'); if(hint) hint.style.display=show?'none':'';
  document.getElementById('cbClip').classList.toggle('on',show);
  if(show){ showTab('model');
    document.querySelectorAll('.tabs button').forEach(b=>
      b.classList.toggle('active', b.dataset.tab==='model'));
  } else resetClip();
};
['x','y','z'].forEach(ax=>{
  const sl=document.getElementById('clip_'+ax);
  if(sl) sl.oninput=()=>setClip(ax, +sl.value);
});
document.getElementById('clipReset').onclick=resetClip;
/* The section tools open from their own heading too: on a phone the ✂️ of the toolbar is
   two taps away, under «أدوات العرض» (owner 2026-12-02). */
{const open=document.getElementById('clipOpen');if(open)open.onclick=()=>document.getElementById('cbClip').click();}
(function initSun(){
  const h=document.getElementById('sunHour'), d=document.getElementById('sunDay'),
        c=document.getElementById('sunCity');
  if(!h||!d||!c) return;
  const upd=()=>{ sunStudy.hour=+h.value; sunStudy.day=+d.value; sunStudy.lat=+c.value;
                  applySunStudy(); };
  upd(); h.oninput=d.oninput=c.onchange=()=>{sunAsked=true;upd();};
})();
markView('orbit');

/* ==== ACS RUNTIME RENDER DIAGNOSTICS (F-08 · hand-written, NOT generated) ====
   عقد تشخيص دائم يعمل في الإنتاج: كل قيمة هنا مقيسة فعلاً من المُصيِّر ومن
   المشهد ومن البكسلات، وما لا يمكن قياسه في هذا المتصفّح يُعاد null — لا رقم
   مختلَق أبداً. لا يكتب في النموذج، ولا يرسل شيئاً إلى أي جهة. */
const ACS_DIAG_KEYS=['build_sha','model_hash','revision_id','canvas_size',
  'device_pixel_ratio','webgl_version','renderer','object_count','mesh_count',
  'triangle_count','draw_calls','scene_bounds','camera_position',
  'camera_target','near','far','frustum_intersections',
  'invalid_coordinate_count','max_coordinate_abs','render_mode',
  'postprocessing','xr_state','context_lost','pixel_probe'];

function _acsFin(v){ return (typeof v==='number'&&isFinite(v))?v:null; }

/* بصمة البناء — من window.ACS_BUILD_INFO وحده، وغيابها null لا قيمة بديلة */
function _acsBuildSha(){
  try{ const b=window.ACS_BUILD_INFO;
    return (b&&typeof b.git_sha==='string'&&b.git_sha)?b.git_sha:null;
  }catch(e){ return null; } }

/* اسم المُصيِّر الحقيقي من WebGL — لا سلسلة ثابتة */
function _acsRendererName(gl){
  try{
    const ext=gl.getExtension('WEBGL_debug_renderer_info');
    if(ext){ const s=gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
      if(s) return String(s); }
    const s2=gl.getParameter(gl.RENDERER);
    return s2?String(s2):null;
  }catch(e){ return null; } }

/* مسح فعلي للبكسلات: عدد البكسلات غير الصفرية ومتوسّط النصوع.
   يُقرأ من مخزن الرسم نفسه بـ readPixels؛ وإن تعذّر فمن نسخة مصغَّرة عبر
   getImageData. تعذُّر الاثنين ⇒ كل الأرقام null وسبب معلَن. */
function _acsPixelProbe(){
  const out={method:null,sampled:0,non_zero_pixels:null,non_zero_pct:null,
    luminance_mean:null,max_luminance:null,reason:null};
  let el=null;
  try{ el=renderer.domElement; }catch(e){ el=null; }
  if(!el){ out.reason='NO_CANVAS'; return out; }
  try{
    const gl=renderer.getContext();
    if(gl&&!gl.isContextLost()){
      const w=Math.max(1,Math.min(el.width||1,320));
      const h=Math.max(1,Math.min(el.height||1,180));
      const px=new Uint8Array(w*h*4);
      gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,px);
      const n=w*h; let nz=0,sum=0,mx=0;
      for(let i=0;i<n;i++){
        const r=px[i*4],g=px[i*4+1],b=px[i*4+2];
        if(r!==0||g!==0||b!==0) nz++;
        const l=0.2126*r+0.7152*g+0.0722*b;
        sum+=l; if(l>mx) mx=l; }
      out.method='READ_PIXELS'; out.sampled=n; out.non_zero_pixels=nz;
      out.non_zero_pct=Math.round((nz/n)*10000)/100;
      out.luminance_mean=Math.round((sum/n)*1000)/1000;
      out.max_luminance=Math.round(mx*1000)/1000;
      return out; }
    out.reason='CONTEXT_LOST';
  }catch(e){ out.reason='READ_PIXELS_FAILED:'+String(e&&e.message||e).slice(0,60); }
  try{
    const w=Math.max(1,Math.min(el.width||1,160));
    const h=Math.max(1,Math.min(el.height||1,90));
    const c=document.createElement('canvas'); c.width=w; c.height=h;
    const cx=c.getContext('2d');
    if(!cx){ out.reason=(out.reason||'')+'|NO_2D_CONTEXT'; return out; }
    cx.drawImage(el,0,0,w,h);
    const d=cx.getImageData(0,0,w,h).data;
    const n=w*h; let nz=0,sum=0,mx=0;
    for(let i=0;i<n;i++){
      const r=d[i*4],g=d[i*4+1],b=d[i*4+2];
      if(r!==0||g!==0||b!==0) nz++;
      const l=0.2126*r+0.7152*g+0.0722*b;
      sum+=l; if(l>mx) mx=l; }
    out.method='GET_IMAGE_DATA'; out.sampled=n; out.non_zero_pixels=nz;
    out.non_zero_pct=Math.round((nz/n)*10000)/100;
    out.luminance_mean=Math.round((sum/n)*1000)/1000;
    out.max_luminance=Math.round(mx*1000)/1000;
    out.reason=out.reason||null;
  }catch(e){
    out.reason=(out.reason?out.reason+'|':'')
      +'GET_IMAGE_DATA_FAILED:'+String(e&&e.message||e).slice(0,60); }
  return out; }

// Cheap optional telemetry: no pixel readback and no change to the fixed
// renderDiagnostics contract. Effective settings may differ after explicit PBR.
window.ACS.legacyRenderQuality=function(){
  const initial=renderer.acsInitialQuality||{};
  return {profile:initial.profile||null,reason:initial.reason||null,renderer:initial.renderer||null,
    initial_pixel_ratio:initial.pixel_ratio??null,initial_shadow_map_size:initial.shadow_map_size??null,
    pixel_ratio:renderer.getPixelRatio(),shadow_map_size:sun.shadow.mapSize.x,
    shadows_enabled:!!renderer.shadowMap.enabled&&!!sun.castShadow};
};

window.ACS.renderDiagnostics=function(){
  const D={}; ACS_DIAG_KEYS.forEach(k=>{ D[k]=null; });
  D.build_sha=_acsBuildSha();
  /* هويّة النموذج المحمَّل — مشتقّة من النموذج القانوني نفسه، لا مخزَّنة */
  try{
    if(lastBuilding){
      const rev=modelRevision(lastBuilding,'building','bld_0',null);
      D.model_hash=rev.model_hash||null;
      D.revision_id=rev.revision_id||null; }
  }catch(e){ D.model_hash=null; D.revision_id=null; }
  let gl=null,el=null;
  try{ el=renderer.domElement; gl=renderer.getContext(); }catch(e){ }
  if(el) D.canvas_size={width:_acsFin(el.width),height:_acsFin(el.height),
    css_width:_acsFin(el.clientWidth),css_height:_acsFin(el.clientHeight)};
  try{ D.device_pixel_ratio=(typeof window.devicePixelRatio==='number')
    ?window.devicePixelRatio:null; }catch(e){ D.device_pixel_ratio=null; }
  try{ D.webgl_version=renderer.capabilities
    ?(renderer.capabilities.isWebGL2?2:1):null; }catch(e){ D.webgl_version=null; }
  D.renderer=gl?_acsRendererName(gl):null;
  try{ D.context_lost=gl?!!gl.isContextLost():null; }catch(e){ D.context_lost=null; }
  /* عدّ حقيقي بمرور على الشجرة، لا رقم مخزَّن */
  try{
    scene.updateMatrixWorld(true);
    let objects=0,meshes=0,bad=0,maxAbs=0,inFrustum=0;
    const box=new THREE.Box3(); let boxed=0;
    let frustum=null;
    try{
      camera.updateMatrixWorld(true);
      const m=new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix,
        camera.matrixWorldInverse);
      frustum=new THREE.Frustum().setFromProjectionMatrix(m);
    }catch(e){ frustum=null; }
    const b3=new THREE.Box3(), sp=new THREE.Sphere();
    scene.traverse(o=>{
      objects++;
      if(!o.isMesh) return;
      meshes++;
      let ok=true;
      try{
        b3.setFromObject(o);
        const vs=[b3.min.x,b3.min.y,b3.min.z,b3.max.x,b3.max.y,b3.max.z];
        if(!vs.every(v=>isFinite(v))) ok=false;
        else{
          vs.forEach(v=>{ if(Math.abs(v)>maxAbs) maxAbs=Math.abs(v); });
          if(frustum){ b3.getBoundingSphere(sp);
            if(frustum.intersectsSphere(sp)) inFrustum++; }
          box.union(b3); boxed++; }
      }catch(e){ ok=false; }
      if(!ok) bad++; });
    D.object_count=objects; D.mesh_count=meshes;
    D.invalid_coordinate_count=bad;
    D.max_coordinate_abs=boxed?Math.round(maxAbs*1000)/1000:null;
    D.frustum_intersections=frustum?inFrustum:null;
    if(boxed&&isFinite(box.min.x)){
      const c=box.getCenter(new THREE.Vector3());
      const s=box.getSize(new THREE.Vector3());
      D.scene_bounds={min:[box.min.x,box.min.y,box.min.z],
        max:[box.max.x,box.max.y,box.max.z],
        center:[c.x,c.y,c.z],size:[s.x,s.y,s.z],
        radius:Math.max(s.x,s.y,s.z)/2,measured_meshes:boxed}; }
  }catch(e){ }
  /* أرقام المُصيِّر من renderer.info.render مباشرةً */
  try{
    const inf=renderer.info&&renderer.info.render?renderer.info.render:null;
    D.draw_calls=inf?_acsFin(inf.calls):null;
    D.triangle_count=inf?_acsFin(inf.triangles):null;
  }catch(e){ }
  try{
    D.camera_position=[camera.position.x,camera.position.y,camera.position.z];
    D.near=_acsFin(camera.near); D.far=_acsFin(camera.far);
  }catch(e){ }
  try{
    D.camera_target=(typeof orbit!=='undefined'&&orbit&&orbit.target)
      ?[orbit.target.x,orbit.target.y,orbit.target.z]:null;
  }catch(e){ D.camera_target=null; }
  /* وضع العرض الفعلي المطبَّق — من الحالة المطبَّقة لا من نيّة المستخدم */
  try{
    const pq=(window.__ACS_PQ__&&window.__ACS_PQ__.applied)
      ?window.__ACS_PQ__.applied:null;
    const ad=(window.__ACS_AD__&&window.__ACS_AD__.applied)
      ?window.__ACS_AD__.applied:null;
    const parts=[];
    if(pq) parts.push('PBR:'+JSON.stringify(pq).slice(0,80));
    if(ad) parts.push('AD:'+JSON.stringify(ad).slice(0,80));
    try{ if(renderer.xr&&renderer.xr.isPresenting) parts.push('XR'); }catch(e){}
    D.render_mode=parts.length?parts.join('|'):'BASE';
  }catch(e){ D.render_mode=null; }
  try{
    const comp=(window.__ACS_PQ__||{}).composer||null;
    D.postprocessing={composer_active:!!comp,
      pass_count:(comp&&comp.passes)?comp.passes.length:null,
      fail_open_reason:(window.__ACS_RR__
        &&window.__ACS_RR__.postprocess_fail_open)
        ?window.__ACS_RR__.postprocess_fail_open:null};
  }catch(e){ D.postprocessing=null; }
  try{
    const xr=renderer.xr||null;
    D.xr_state=xr?{enabled:!!xr.enabled,presenting:!!xr.isPresenting,
      session:!!(xr.getSession&&xr.getSession()),
      supported:(typeof navigator!=='undefined'&&navigator.xr)?true:false}
      :null;
  }catch(e){ D.xr_state=null; }
  D.pixel_probe=_acsPixelProbe();
  /* العقد مضبوط المفاتيح: لا مفتاح زائد ولا ناقص */
  const out={}; ACS_DIAG_KEYS.forEach(k=>{ out[k]=(k in D)?D[k]:null; });
  return out; };

/* هل نافذة العرض خالية فعلاً؟ سؤال بكسلات، لا ظنّ. */
window.ACS.viewportBlank=function(){
  const p=_acsPixelProbe();
  if(p.non_zero_pct===null) return {blank:null,probe:p};
  return {blank:p.non_zero_pct<=1.5,probe:p}; };

/* حزمة تشخيص قابلة للتنزيل. لا شبكة إطلاقاً: لا fetch ولا XMLHttpRequest ولا
   sendBeacon ولا أي إرسال — Blob و objectURL ورابط تنزيل محلي فقط. */
window.ACS.captureRenderFailure=function(opts){
  const o=opts||{};
  const rec={contract:'acs-render-failure/1.0.0',
    captured_at_ms:(typeof performance!=='undefined'&&performance.now)
      ?Math.round(performance.now()):null,
    uploaded:false,upload_target:null,transmits_anything:false,
    build_info:null,viewport_blank:null,diagnostics:null,
    camera:null,render_mode:null,building_json:null,
    building_json_included:false,building_json_excluded_reason:null,
    detail:null,download:null,issues:[]};
  try{ rec.build_info=window.ACS_BUILD_INFO||null; }catch(e){ rec.build_info=null; }
  let blank=null;
  try{ const v=window.ACS.viewportBlank(); rec.viewport_blank=v; blank=v.blank; }
  catch(e){ rec.issues.push('VIEWPORT_PROBE_FAILED'); }
  try{ rec.diagnostics=window.ACS.renderDiagnostics(); }
  catch(e){ rec.issues.push('DIAGNOSTICS_FAILED'); }
  try{ rec.detail=(typeof window.ACS.renderDiagnosticsDetail==='function')
    ?window.ACS.renderDiagnosticsDetail():null; }catch(e){ rec.detail=null; }
  try{
    rec.camera={position:(rec.diagnostics||{}).camera_position||null,
      target:(rec.diagnostics||{}).camera_target||null,
      near:(rec.diagnostics||{}).near,far:(rec.diagnostics||{}).far,
      fov:_acsFin(camera.fov),aspect:_acsFin(camera.aspect)};
  }catch(e){ rec.camera=null; }
  rec.render_mode=(rec.diagnostics||{}).render_mode||null;
  /* نموذج المبنى يُرفَق إن كان إرفاقه آمناً: قابل للتسلسل وتحت سقف الحجم */
  try{
    if(!lastBuilding) rec.building_json_excluded_reason='NO_MODEL_LOADED';
    else{
      const s=JSON.stringify(lastBuilding);
      if(s.length>4000000) rec.building_json_excluded_reason='TOO_LARGE';
      else{ rec.building_json=JSON.parse(s); rec.building_json_included=true; } }
  }catch(e){ rec.building_json_excluded_reason='NOT_SERIALISABLE'; }
  rec.blank_detected=blank;
  let text=null;
  try{ text=JSON.stringify(rec,null,2); }
  catch(e){ text=JSON.stringify({contract:rec.contract,
    issues:['REPORT_NOT_SERIALISABLE']},null,2); }
  const name='acs-render-diagnostics-'
    +((rec.diagnostics||{}).build_sha||'unprovenanced')+'.json';
  let url=null;
  try{
    const blob=new Blob([text],{type:'application/json'});
    url=URL.createObjectURL(blob);
    rec.download={filename:name,object_url:url,bytes:text.length,
      revoked:false,uploaded:false};
    if(o.download!==false){
      const a=document.createElement('a');
      a.href=url; a.download=name; a.rel='noopener';
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(()=>{ try{ URL.revokeObjectURL(url); }catch(e){} },30000); }
  }catch(e){
    rec.issues.push('BLOB_UNAVAILABLE:'+String(e&&e.message||e).slice(0,60));
    rec.download={filename:name,object_url:null,bytes:text.length,
      revoked:null,uploaded:false}; }
  rec.report_json=text;
  return rec; };

/* زرّ التنزيل ومعرّف البناء المرئي — عناصر مكتوبة يدوياً في DOM الصفحة */
(function(){
  try{
    /* المعالِج الكامل يستبدل الاحتياطي الكلاسيكي الآن وقد أقلع المحرّك */
    const btn=document.getElementById('acsDiagBtn');
    if(btn) btn.onclick=function(){
      const r=window.ACS.captureRenderFailure();
      const st=document.getElementById('acsDiagState');
      if(st) st.textContent='تم تجهيز ملفّ التشخيص ('+((r.download||{}).bytes||0)
        +' بايت) — لم يُرسَل إلى أي جهة.';
    };
    /* معرّف البناء يُرسَم في السكربت الكلاسيكي في <head> حتى يظهر حتى لو مات
       سكربت الوحدة؛ هنا نعيد رسمه فقط إن لم يكن قد رُسم بعد. */
    const b=window.ACS_BUILD_INFO||{};
    const idEl=document.getElementById('acsBuildId');
    if(idEl&&(!idEl.textContent||idEl.textContent==='…')){
      idEl.textContent=b.label||'UNPROVENANCED BUILD';
      if(!b.substituted) idEl.setAttribute('data-unprovenanced','1'); }
  }catch(e){ }
})();
/* ==== END ACS RUNTIME RENDER DIAGNOSTICS ==== */



/* نشر الارتباطات التي يقرأها مقطع أسبق — تُقرأ داخل دوالّ فقط،
   فالنشر عند نهاية تقييم هذه الوحدة يسبق أي قراءة حتماً.
   `model` و`lastBuilding` يُعاد إسنادهما عند كل تحميل، وObject.assign ينسخ
   القيمة (null) لا الربط؛ فيُنشر معهما مرجعٌ حيّ يقرؤه السجلّ عند كل قراءة
   (انظر late-bindings.js). */
const modelRef = () => model;
const lastBuildingRef = () => lastBuilding;
Object.assign(__ACS_LATE, { camera, lastBuilding, lastBuildingRef, model, modelRef, orbit, setSun });


export { ACS_APPLY_CONTRACT, ACS_APPLY_MIN_KEPT, floorLabel, ACS_LAST_APPLY, acsApplyBuilding, acsApplyFirstFrame, acsApplyTicket, _acsErrorSite, _acsStackHead, _acsZonesAsked, ACS_CODE_HINT, ACS_DIAG_KEYS, ACS_ERR_HINT, ACS_FAIL, ACS_LAST_CALL, ACS_LAST_FAILURE, ACS_NET, ACS_TRANSPORT_CLASSES, AR_COLORS, COLOR_SWATCH, EXAMPLE, MEAS_MAT, SRV_OK, TOOL, VIEWS, _acsBuildSha, _acsFin, _acsPixelProbe, _acsRendererName, acsFail, acsGenerateFromServer, addMarker, addMeasurePoint, apiURL, applyAllBtn, applyClip, applyDoorTex, applyFinish, applySunStudy, applyWalkCamera, arRestore, arScale, bounds, buildFloors, buildLayers, buildLocal, camWorld, camera, canvasToBlob, checkServer, clearMeasure, clip, decorateRoom, detectColor, detectSurface, dl, doorMeshes, doorTexture, drawTracer, drop, dxfToBuilding, ensureGround, esc, fileToImage, floorSel, floorsFound, flsInfoCard, fly, flyStep, flyTo, fmt, ground, handleImport, headLamp, infoEl, infoQuickColors, isolateTemplate, keys, last, last2, lastBuilding, loadPdfJs, markView, measure, mepInfoCard, meshesOfRoom, mode, model, mouse, noteMarkers, noteModal, noteMode, notePoint, noteTarget, notes, offerTracer, openNote, openTracer, orbit, pdfFirstPage, pdfPagesToBlobs, pdfText, photoApplied, pickedType, planToLLM, player, ray, real, rebuildMarkers, registry, renderNotes, resetClip, roomOfTag, setClip, setMeasureHUD, setMode, setModel, setSun, showApprovedModel, approvedModelState, setTool, shadeBy, showCoverage, showReport, showTab, srvPill, srvURL, startWalk, stopWalk, structInfoCard, sunAngles, sunStudy, tagOf, texRepeatEl, texTargetEl, tourStep, tourT, trCanvas, trCtx, trImg, trPos, trRooms, trStart, trView, updTrCount, updateVis, useDoorImage, viewPose, vr, vrEnter, vrExit, vrRotate, vrSetup, vrStep, vrTeleport, walkHUD, walkLook, walkMove, walkState, walkStep, wrapBuilding };
