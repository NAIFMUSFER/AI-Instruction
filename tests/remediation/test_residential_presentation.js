'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const ROOT = path.resolve(__dirname, '..', '..');
const SRC = fs.readFileSync(path.join(ROOT, 'public/app/ui/residential-quality.js'), 'utf8');
let passed = 0;
function chk(name, value) {
  assert.ok(value, name); passed++; console.log('PASS ' + name);
}

async function flush() {
  await Promise.resolve(); await Promise.resolve(); await new Promise(r => setTimeout(r, 0));
}

(async () => {
  // Use the repository's pure-source loader: this companion gate also runs
  // without npm dependencies. Evaluate the real shipped config and its real
  // numeric/hash helpers, without importing the browser's Three.js entry.
  const APP=require(path.join(ROOT,'tests/lib/app_source.js'));
  const {pqConfig}=vm.runInNewContext(APP.nodeBundle([
    'core/viewer.js','core/standards.js','generated/pbr.js',
  ])+'\n;({pqConfig});',{}, {filename:'residential-pbr-contract.js'});
  let current = null;
  let pbrApply = 0, detailApply = 0, ensure = 0, camera = null;
  let pbrRestore = 0, adRestore = 0;
  const pbrCalls = [], adCalls = [];
  const generatedVilla = {meta:{type:'villa'},site:{w:20,d:25},levels:[],floors:{}};

  const ACS = {
    setModel(building) { current = building; return 'SET_OK'; },
    exportModel() { return current; },
    pbr: { config(...args) {
      pbrCalls.push(args);
      return pqConfig(...args);
    }},
    pbrCaps() { return {webgl2:true,max_texture_size:8192,device_pixel_ratio:2}; },
    pbrBounds() { return {cx:0,cy:1,cz:0,radius:10,min_y:0}; },
    pbrApply() { pbrApply++; return {applied:true}; },
    pbrCameraPreset(name) { camera = name; return {applied:true}; },
    pbrRestore() { pbrRestore++; return {restored:true}; },
    adRestore() { adRestore++; return true; },
    async ensureLayer(ns) {
      ensure++;
      assert.equal(ns, 'archdetail');
      ACS.archdetail = {config(...args) {
        adCalls.push(args);
        return {valid:true,config:{writes_to_model:false,detail:{effective:'DETAIL_HIGH'}}};
      }};
      ACS.adModelSummary = () => ({exterior_walls:4,windows:6});
      ACS.adApply = () => { detailApply++; return {applied:true}; };
      return true;
    },
  };

  const genButton = {onclick: async function () { current = generatedVilla; }};
  const context = {
    window:{ACS,innerWidth:1280},
    document:{getElementById:id=>id==='genLLM'?genButton:null},
    requestAnimationFrame:fn=>fn(),
    Promise, Set, String, Object, console,
  };
  vm.runInNewContext(SRC, context, {filename:'residential-quality.js'});

  chk('public setModel keeps its synchronous return contract',
      context.window.ACS.setModel({meta:{type:'villa'}}) === 'SET_OK');
  await flush();
  chk('villa automatically receives the shipped PBR presentation', pbrApply === 1);
  chk('desktop residential quality asks for HIGH PBR quality', pbrCalls[0][0] === 'HIGH');
  chk('PBR uses the declared realistic/noon/sky path',
      pbrCalls[0][1] === 'CLEAR_NOON' && pbrCalls[0][2] === 'REALISTIC' && pbrCalls[0][3] === 'SKY');
  chk('residential presentation uses the hero exterior camera', camera === 'EXTERIOR_HERO');
  chk('architectural detail is loaded through the existing lazy owner', ensure === 1);
  chk('architectural detail is applied after PBR', detailApply === 1);
  chk('detail request is HIGH + REALISTIC without inventing user facade intent',
      adCalls[0][0] === 'DETAIL_HIGH' && adCalls[0][1] === 'REALISTIC'
      && Array.isArray(adCalls[0][8]) && adCalls[0][8].length === 0);

  const beforeWarehousePbr = pbrApply, beforeWarehouseEnsure = ensure;
  context.window.ACS.setModel({meta:{type:'warehouse'}});
  await flush();
  chk('warehouse never receives residential PBR automatically', pbrApply === beforeWarehousePbr);
  chk('warehouse never loads residential architectural detail automatically', ensure === beforeWarehouseEnsure);
  chk('leaving residential mode restores only the presentation that this policy owned',
      pbrRestore >= 1 && adRestore >= 1);

  const typedDraft=structuredClone(generatedVilla),canonicalBefore=JSON.stringify(typedDraft);
  const beforeSoftware={pbr:pbrApply,detail:detailApply,ensure,config:pbrCalls.length};
  ACS.legacyRenderQuality=()=>({profile:'SOFTWARE_CONSERVATIVE',reason:'SOFTWARE_RENDERER_REPORTED',pixel_ratio:.75,shadow_map_size:512});
  context.window.ACS.setModel(typedDraft);await flush();
  chk('software recovery does not automatically call PBR or its quality compiler',pbrApply===beforeSoftware.pbr&&pbrCalls.length===beforeSoftware.config);
  chk('software recovery does not load or apply automatic architectural detail',detailApply===beforeSoftware.detail&&ensure===beforeSoftware.ensure);
  chk('software recovery leaves the exact canonical model unchanged',JSON.stringify(typedDraft)===canonicalBefore&&current===typedDraft);
  const softwareState=ACS.residentialQuality.state();
  chk('automatic decline explicitly explains the software budget',softwareState.applied===false&&softwareState.reason==='software_renderer_budget'&&softwareState.pbr===false&&softwareState.architectural_detail===false);
  const explicit=pqConfig('ULTRA','CLEAR_NOON','REALISTIC','SKY',null,null,ACS.pbrCaps(),ACS.pbrBounds());
  chk('explicit ULTRA is still valid through the actual capability validator',explicit.valid&&explicit.config.quality.requested==='ULTRA');
  ACS.pbrApply(explicit.config);chk('manual PBR remains callable on software rendering',pbrApply===beforeSoftware.pbr+1);
  delete ACS.legacyRenderQuality;

  context.window.innerWidth = 390;
  context.window.ACS.setModel({meta:{type:'apartment'}});
  await flush();
  chk('mobile residential presentation uses supported BALANCED PBR quality',
      pbrCalls[pbrCalls.length - 1][0] === 'BALANCED');
  const mobileConfig=pqConfig(...pbrCalls[pbrCalls.length-1]);
  chk('actual shipped PBR capability validator accepts the mobile request',mobileConfig.valid&&mobileConfig.config.quality.requested==='BALANCED');
  chk('actual shipped PBR capability validator rejects the old MEDIUM enum',pqConfig('MEDIUM').valid===false);
  chk('mobile flag is passed to architectural detail so its declared fallback applies',
      adCalls[adCalls.length - 1][7] === true);

  const pbrBeforeGenerated = pbrApply;
  current = {meta:{type:'warehouse'}};
  await genButton.onclick();
  await flush();
  chk('server-generation path is observed even though it uses module-local setModel',
      pbrApply === pbrBeforeGenerated + 1);
  chk('the enhancer never mutates the generated canonical object',
      generatedVilla.meta.type === 'villa' && generatedVilla.site.w === 20);
  chk('diagnostic state reports presentation only after a residential model',
      context.window.ACS.residentialQuality.state().applied === true);
  chk('classifier is narrow: office is not silently treated as residential',
      context.window.ACS.residentialQuality.isResidential({meta:{type:'office'}}) === false);

  // V-105 (owner's phone, 2026-12-04): the visitor shell, where the member's model tools
  // also open, lights the model itself. A project restored there on a real GPU was given
  // the automatic presentation on top of that light and came out white; a software
  // browser never applied it, and neither did the first draw.
  context.window.innerWidth = 390;
  const beforeGuest={pbr:pbrApply,detail:detailApply,ensure,config:pbrCalls.length};
  ACS.guest=true;
  for(const type of ['residential','villa','apartment']){
    context.window.ACS.setModel({meta:{type}});await flush();
    const state=ACS.residentialQuality.state();
    chk(`a restored ${type} in the visitor shell is left in that shell's own light`,
        state.applied===false&&state.reason==='guest_shell_lighting'&&state.pbr===false&&state.architectural_detail===false&&state.type===type);
  }
  chk('the visitor shell never receives the automatic PBR presentation or its quality compiler',
      pbrApply===beforeGuest.pbr&&pbrCalls.length===beforeGuest.config);
  chk('the visitor shell never loads or applies automatic architectural detail',
      detailApply===beforeGuest.detail&&ensure===beforeGuest.ensure);
  context.window.ACS.setModel({meta:{type:'apartment',acs_apartment:{schema:'acs.local-apartment/1'}}});await flush();
  chk('an authored apartment keeps its own report there, still without PBR',
      ACS.residentialQuality.state().reason==='authored_guest_joinery'&&pbrApply===beforeGuest.pbr);
  ACS.pbrApply(explicit.config);
  chk('PBR by hand remains callable in the visitor shell',pbrApply===beforeGuest.pbr+1);
  delete ACS.guest;
  context.window.ACS.setModel({meta:{type:'villa'}});await flush();
  chk('outside the visitor shell a villa still receives the presentation',
      pbrApply===beforeGuest.pbr+2&&ACS.residentialQuality.state().pbr===true);

  console.log(`RESIDENTIAL PRESENTATION: ${passed} passed, 0 failed`);
})().catch(err => { console.error(err); process.exitCode = 1; });
