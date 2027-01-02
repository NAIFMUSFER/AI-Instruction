/* One route owner: private project review does not allocate the legacy GPU scene. */
let loading=null,route=null,routeUrls=[],watcher=null;
const routeSeen=new Set();
/* The awaits below keep evaluation order, but each one also waited for its own
   network fetch: 25 round trips in series (about 14 s of latency alone on a
   slow mobile link). modulepreload fetches and parses every module of the WebGL
   route in parallel up front; evaluation order is unchanged. Same origin only,
   so script-src 'self' already allows it. The list mirrors tools/frontend_local.txt
   (WebGL route only; the software fallback stays on demand). */
const LOCAL_ROUTE=['../core/stairs.mjs','../core/apartment-door-pairs.mjs','../core/context-details.mjs','../generated/object-library.mjs','../core/object-kinds.mjs',
  '../core/warehouse-zones.mjs','../core/viewer.js','../core/standards.js','../core/roof.mjs','../core/written-change.mjs','../core/villa-sample.mjs','../core/local-apartment.mjs','../core/site-plan.mjs','../core/plan-outline.mjs','../core/plan-import.mjs','../core/disciplines.js','../core/glb-order.mjs',
  '../generated/runtime.js','../generated/authoring.js','../generated/pbr.js','../render/scene.js',
  '../render/warehouse-canonical-identity.js','../render/guest-presentation.mjs','../render/room-framing.mjs','../render/cinema.mjs','../render/surface-textures.mjs','../render/surface-patterns.mjs','../render/interior-fitout.mjs','../render/staging-plan.mjs','../render/furniture-models.mjs','../render/staging.mjs','../render/warehouse-kit.mjs','../render/roof-kit.mjs','../render/outdoors.mjs','../render/street-band.mjs','../render/site-band.mjs','../generated/pbr-bridge.js',
  '../ui/tap-gesture.mjs','../ui/section-cut.mjs','../ui/walk-rules.mjs','../ui/finish-palette.mjs','../ui/shown-design.mjs','../ui/guest-floor-plan.mjs','../ui/building-text.mjs','../ui/presentation-board.mjs','../ui/workspace-ui-wiring.js','../render/approved-in-studio.mjs','../trust/core.js','../trust/saved-design.mjs','../trust/wiring.js','../ui/panels-entry.js',
  '../ui/workspace-viewport-selection.js','../ui/workspace-viewport-selection-runtime.js',
  '../ui/residential-quality.js','../ui/generation-jobs.js','../ui/guest-room-card.mjs','../ui/guest-tour.mjs','../ui/back-step.mjs','../ui/guest-confirm-card.mjs',
  '../ui/guest-projects.mjs','../ui/guest-workspace.js'];
// Preload the renderer's static dependencies only on this route. Missing
// import.meta.resolve falls back to the browser's normal ESM discovery.
const LOCAL_ROUTE_VENDOR=['three','three/addons/controls/OrbitControls.js',
  'three/addons/environments/RoomEnvironment.js','three/addons/webxr/VRButton.js','three/addons/webxr/ARButton.js',
  'three/addons/exporters/GLTFExporter.js','three/addons/objects/Sky.js'];
function preloadLocalRoute(){
  const urls=LOCAL_ROUTE.map(spec=>new URL(spec,import.meta.url).href);
  for(const spec of LOCAL_ROUTE_VENDOR){try{urls.push(import.meta.resolve(spec));}catch{}}
  // The files that have arrived, for the member's real progress line (ui/member-studio.mjs).
  routeUrls=urls;
  try{watcher=new globalThis.PerformanceObserver(list=>{for(const entry of list.getEntries())routeSeen.add(entry.name);});watcher.observe({type:'resource',buffered:true});}catch{}
  for(const href of urls){
    const link=document.createElement('link');link.rel='modulepreload';link.href=href;
    document.head.append(link);
  }
}
/* A file the connection lost, not a browser that cannot run the 3D: each browser says it in its own
   words. */
const notArrived=error=>error instanceof TypeError&&/dynamically imported module|module script failed|valid JavaScript MIME type/i.test(error.message);
/* Seen on the live site (31 Dec 2026): one file of the route answered 502 and the page stayed without
   its 3D, blaming the browser. What did not arrive is asked for twice more before that is said. A browser that
   remembers the failure (Chrome 151) does not fetch it again on this page: there the visitor's own press on
   «إعادة المحاولة» does. The page is never opened again by itself: he may be reading it, or on his way out. */
async function arrive(files){
  for(const wait of [1000,2000]){
    try{return await files();}catch(error){if(!notArrived(error))throw error;}
    await new Promise(done=>setTimeout(done,wait));
  }
  return files();
}
/* The WebGL route alone, once per page. The visitor's load below adds the software view when
   it fails; the signed-in member's model (ui/member-studio.mjs) goes to the account's 3D viewer. */
function webglRoute(){
  if(route)return route;
  preloadLocalRoute();
  route=arrive(async()=>{
    await import('../core/stairs.mjs');
    await import('../core/apartment-door-pairs.mjs');
    await import('../core/context-details.mjs');
    await import('../generated/object-library.mjs');
    await import('../core/object-kinds.mjs');
    await import('../core/warehouse-zones.mjs');
    await import('../core/viewer.js');
    await import('../core/standards.js');
    await import('../core/roof.mjs');
    await import('../core/written-change.mjs');
    await import('../core/villa-sample.mjs');
    await import('../core/local-apartment.mjs');
    await import('../core/site-plan.mjs');
    await import('../core/plan-outline.mjs');
    await import('../core/plan-import.mjs');
    await import('../core/disciplines.js');
    await import('../core/glb-order.mjs');
    await import('../generated/runtime.js');
    await import('../generated/authoring.js');
    await import('../generated/pbr.js');
    await import('../render/scene.js');
    await import('../render/warehouse-canonical-identity.js');
    await import('../render/guest-presentation.mjs');
    await import('../render/room-framing.mjs');
    await import('../render/cinema.mjs');
    await import('../render/surface-textures.mjs');
    await import('../render/surface-patterns.mjs');
    await import('../render/interior-fitout.mjs');
    await import('../render/staging-plan.mjs');
    await import('../render/furniture-models.mjs');
    await import('../render/staging.mjs');
    await import('../render/warehouse-kit.mjs');
    await import('../render/roof-kit.mjs');
    await import('../render/outdoors.mjs');
    await import('../render/street-band.mjs');
    await import('../render/site-band.mjs');
    await import('../generated/pbr-bridge.js');
    await import('../ui/tap-gesture.mjs');
    await import('../ui/section-cut.mjs');
    await import('../ui/walk-rules.mjs');
    await import('../ui/finish-palette.mjs');
    await import('../ui/shown-design.mjs');
    await import('../ui/guest-floor-plan.mjs');
    await import('../ui/building-text.mjs');
    await import('../ui/presentation-board.mjs');
    await import('../ui/workspace-ui-wiring.js');
    await import('../render/approved-in-studio.mjs');
    await import('../trust/core.js');
    await import('../trust/saved-design.mjs');
    await import('../trust/wiring.js');
    await import('../ui/panels-entry.js');
    await import('../ui/workspace-viewport-selection.js');
    await import('../ui/workspace-viewport-selection-runtime.js');
    await import('../ui/residential-quality.js');
    await import('../ui/generation-jobs.js');
    await import('../ui/guest-room-card.mjs');
    await import('../ui/guest-tour.mjs');
    await import('../ui/back-step.mjs');
    await import('../ui/guest-confirm-card.mjs');
    await import('../ui/guest-projects.mjs');
    await import('../ui/guest-workspace.js');
  });
  const stop=()=>{try{watcher?.disconnect();}catch{}};
  route.then(stop,stop);
  return route;
}
function loadLocalStudio(){
  if(loading)return loading;
  loading=webglRoute().catch(async error=>{
    const lost=notArrived(error);
    // Review 13: the visitor at «/» whose browser cannot run the 3D still reaches the
    // design this browser saved for them, in the simplified studio; with nothing saved,
    // the plan sheet below, as before.
    const project=window.ACS_AUTH?.guestProjectId;
    let saved=null;
    try{
      const store=await import('../trust/guest-draft-store.mjs');
      const scope=window.ACS_AUTH?.storageScope?.();
      if(!project&&await store.guestDraftSaved(scope))saved=scope;
    }catch(failure){if(project){window.ACS?.guestBootFailure?.(notArrived(failure));throw failure;}}
    // He is writing on the first page: his saved design opens when he has left it, not under his hands.
    const box=(project||saved)&&document.getElementById('guestIntroBrief'), first=window.ACS_LANDING;
    if(box&&first&&(box.value.trim()||document.activeElement===box))await new Promise(go=>{
      const then=first.left;first.left=()=>{first.left=then;go();};
    });
    if(project||saved)try{
      await import('../render/guest-software-view.mjs');
      const software = await import('../ui/guest-software-studio.mjs');
      return await software.openGuestSoftwareStudio(saved?{scope:saved,lost}:{lost});
    }catch(failure){window.ACS?.guestBootFailure?.(notArrived(failure));throw failure;}
    window.ACS?.guestBootFailure?.(lost);
    const status=document.getElementById('status');if(status)status.textContent='تعذّر تشغيل المشهد المحلي. أعد المحاولة أو استخدم المخطط البديل.';
    throw error;
  });
  return loading;
}
// Owner 2026-12-17 (one engine): the signed-in member's model opens in this studio on the
// account's page; ui/member-studio.mjs loads the route through this, and reads its progress.
(window.ACS=window.ACS||{}).studioRoute={load:webglRoute,
  progress:()=>({done:routeUrls.filter(url=>routeSeen.has(url)).length,total:routeUrls.length}),
  // the soft light of a resting view, fetched once a furnished building is on a device that can draw it
  light:async()=>{await import('../render/realism.mjs');await import('../render/room-volume.mjs');return import('../render/studio-light.mjs');}};
if(window.ACS?.guest||window.ACS_AUTH?.isLocalTestHost?.())loadLocalStudio().catch(()=>{});
document.addEventListener('acs:guest',()=>loadLocalStudio().catch(()=>{}));
