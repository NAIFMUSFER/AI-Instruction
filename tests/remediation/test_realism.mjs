// The realism layer of both 3D viewers (public/app/render/realism.mjs), in Node:
// its PBR values mirror acs_pbr.json, surfaces are named from the designer's parts
// and the compiler's materials, the Riyadh sun and the shadow fit are right, the
// device tiers degrade as intended, swapping materials is exactly reversible, and
// the shader patches still find every three.js chunk they hook into.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import * as THREE from 'three';
import * as R from '../../public/app/render/realism.mjs';

let checks=0;const ok=(value,message)=>{assert.ok(value,message);checks++;};
const pbr=JSON.parse(fs.readFileSync(new URL('../../acs_pbr.json',import.meta.url),'utf8'));

// 1. Presets named like acs_pbr.json keep its colour, roughness and texture scale.
//    Painted steel is a paint film (a dielectric): only its metalness may be lower.
const PAINTED=new Set(['steel_painted','rack_steel']);
// The viewer's floor finish choice is a 60 cm tile (two per 1.2 m pattern).
const SCALE_EXCEPTIONS={ceramic_tile:1.2};
let shared=0;
for(const material of pbr.materials){
  const preset=R.PBR_PRESETS[material.id];if(!preset)continue;shared++;
  assert.equal(preset.color.toLowerCase(),material.base_color.toLowerCase(),material.id+' colour');
  assert.equal(preset.roughness,material.roughness,material.id+' roughness');
  assert.equal(preset.scale,SCALE_EXCEPTIONS[material.id]??material.texture_scale_m,material.id+' texture scale');
  if(PAINTED.has(material.id))ok(preset.metalness<=material.metalness,material.id+' metalness');
  else assert.equal(preset.metalness,material.metalness,material.id+' metalness');
  checks+=3;
}
ok(shared===pbr.materials.length,'every acs_pbr material has a realism preset ('+shared+'/'+pbr.materials.length+')');
assert.deepEqual(R.ENGINEERING_MATERIAL_MAP,pbr.engineering_material_map);checks++;
for(const [id,preset] of Object.entries(R.PBR_PRESETS)){
  ok(/^#[0-9a-f]{6}$/i.test(preset.color)&&preset.roughness>0&&preset.roughness<=1&&preset.metalness>=0&&preset.metalness<=1,id+' is a valid PBR preset');
  if(preset.pattern)ok(preset.scale>0&&/^#[0-9a-f]{6}$/i.test(preset.tint),id+' pattern has a scale and a tint');
}

// 2. Designer parts: by material, mesh and parent names (English and Arabic).
const kind=(names,extra)=>R.classifyDesignerPart(names,extra).kind;
const table=[
  [['wall_ext','L0_wall_ext','L0'],'plaster'],[['wall_int','L1_wall_int','L1'],'painted_wall'],[['glass','L0_glass'],'glass_tinted'],
  [['door','L0_door'],'wood'],[['roof','ROOF_roof','ROOF'],'roof_tiles'],[['parapet','ROOF_parapet','ROOF'],'plaster'],
  [['slab','L0_slab'],'concrete_polished'],[['pool','SITE_pool','SITE'],'water'],[['pool_deck'],'wood_deck'],[['سطح المسبح'],'wood_deck'],
  [['coping','SITE_pool_edge'],'coping'],[['garden','SITE_garden'],'grass'],[['حديقة'],'grass'],[['paving','SITE_paving'],'paving'],
  [['ground','SITE_ground','SITE'],'sand'],[['asphalt'],'asphalt'],[['gate','SITE_gate'],'steel_painted'],[['boundary_wall'],'plaster'],
  [['مسبح'],'water'],[['زجاج'],'glass_tinted'],[['stair','L0_stair'],'stone'],[['rack','L0_rack'],'rack_steel'],[['pallet'],'wood'],
  [['sectional','L0_sectional'],'aluminum'],[['wall_cold'],'metal_cladding'],[['furn','L0_furn'],null],[['stall','SITE_stall'],null],
];
for(const [names,expected] of table)assert.equal(kind(names),expected,names.join('/'));checks+=table.length;
// An industrial model: its envelope is steel cladding, its roof metal sheet, its stairs concrete.
assert.equal(kind(['wall_ext','L0_wall_ext'],{industrial:true}),'metal_cladding');
assert.equal(kind(['roof','ROOF_roof'],{industrial:true}),'metal_cladding');
assert.equal(kind(['parapet'],{industrial:true}),'plaster');assert.equal(kind(['stair'],{industrial:true}),'concrete_exposed');checks+=4;
// No telling name: a blue flat part is water, a green one a lawn, a merged vertex-coloured storey keeps its colours.
assert.equal(kind(['mesh_12'],{color:new THREE.Color('#2f8fc0'),flat:true}),'water');
assert.equal(kind(['mesh_13'],{color:new THREE.Color('#5c9a3a'),flat:true}),'grass');
assert.deepEqual(R.classifyDesignerPart(['L0'],{vertexColors:true}),{kind:'plaster',keepColor:true,reason:'vertex colours'});
assert.equal(kind(['mesh_14'],{color:new THREE.Color('#888888')}),null);checks+=4;
// A designer who painted a facade terracotta keeps the colour, a grey one gets plaster's.
ok(R.classifyDesignerPart(['wall_ext'],{color:new THREE.Color('#b5583a')}).keepColor,'coloured facade kept');
ok(!R.classifyDesignerPart(['wall_ext'],{color:new THREE.Color('#d6d2ca')}).keepColor,'grey facade becomes plaster');
const declaredAppearance=value=>({acs_visual_only:true,acs_facade_appearance:value});
assert.deepEqual(R.classifyDesignerPart(['facade_wall'],{visualAppearance:declaredAppearance('stone_light')}),
  {kind:'stone',keepColor:true,reason:'declared visual appearance'});
assert.deepEqual(R.classifyDesignerPart(['facade_glass'],{visualAppearance:declaredAppearance('tinted')}),
  {kind:'glass_tinted',keepColor:true,reason:'declared visual appearance'});
assert.notEqual(R.classifyDesignerPart(['wall_int'],{visualAppearance:declaredAppearance('stone_light')}).reason,'declared visual appearance');
assert.notEqual(R.classifyDesignerPart(['facade_wall'],{visualAppearance:declaredAppearance('unknown')}).reason,'declared visual appearance');

// 3. Approved artifact: the compiler's material names, via the acs_pbr map.
const approved=args=>R.classifyApprovedPart(args);
assert.deepEqual(approved({kind:'SITE',material:'water'}),{kind:'water',keepColor:false,group:'site'});
assert.deepEqual(approved({kind:'SITE',material:'pool_wall'}),{kind:'pool_tile',keepColor:false,group:'site'});
assert.deepEqual(approved({kind:'SITE',material:'grass'}),{kind:'grass',keepColor:false,group:'site'});
assert.deepEqual(approved({kind:'SITE',material:'deck_wood'}),{kind:'wood_deck',keepColor:false,group:'site'});
assert.deepEqual(approved({kind:'SITE',material:'floor'}),{kind:'sand',keepColor:false,group:'site'});
assert.equal(approved({kind:'FLOOR',material:'floor',roofLevel:true}).kind,'roof_tiles','a flat roof deck reads as light roof tiles');
assert.equal(approved({kind:'FLOOR',material:'floor@#aa3322'}).keepColor,true);
assert.equal(approved({kind:'WINDOW',material:'window'}).kind,'glass_tinted');assert.equal(approved({kind:'DOOR',material:'door'}).kind,'wood');
assert.equal(approved({kind:'FURN',material:'frame'}).kind,'rack_steel');assert.equal(approved({kind:'MEP',material:'outlet'}),null);checks+=11;
// A ceiling light (the compiler's yellow marker) is a white, lit fitting, never an olive block.
{
  assert.deepEqual(approved({kind:'LIGHT',material:'light'}),{kind:'light_fixture',keepColor:false,group:'other'});checks++;
  for(const tier of ['high','low']){
    const look=R.createLook({tier:R.realismTier({override:tier})}),mesh=new THREE.Mesh(new THREE.BoxGeometry(),new THREE.MeshStandardMaterial({color:new THREE.Color(1,.86,.35)}));
    look.assign(mesh,'light_fixture');const m=mesh.material,{s,l}=R.hsl(m.color),glow=R.hsl(m.emissive);
    ok(l>.9&&s<.35&&glow.l>.85&&m.emissiveIntensity>=.8,tier+': a white diffuser that glows: '+m.color.getHexString()+' / '+m.emissive.getHexString());
    look.dispose();ok(mesh.material.color.getHexString()==='ffdb59'||mesh.material.color.r===1,'switched off, the delivered marker is back');
  }
}

// 4. The Riyadh sun: high at an equinox noon, in the west-south-west mid-afternoon.
{
  const deg=v=>v*180/Math.PI,noon=R.solarPosition({day:80,hour:12}),afternoon=R.solarPosition();
  ok(Math.abs(deg(noon.elevation)-(90-24.71))<1.5,'equinox noon elevation '+deg(noon.elevation));
  ok(deg(afternoon.elevation)>30&&deg(afternoon.elevation)<45,'mid-afternoon elevation '+deg(afternoon.elevation));
  ok(deg(afternoon.azimuth)>240&&deg(afternoon.azimuth)<280,'mid-afternoon azimuth '+deg(afternoon.azimuth));
  const d=R.sunDirection(afternoon);ok(Math.abs(d.length()-1)<1e-9&&d.y>0&&d.x<0,'sun in the west, above the horizon (north is -Z)');
  const morning=R.sunDirection(R.solarPosition({hour:6}));ok(morning.y>=Math.sin(THREE.MathUtils.degToRad(4))-1e-9&&morning.x>0,'early sun in the east, never below 4 degrees');
  // No declared north: the default sun lights the given facade 35 degrees off its normal.
  for(const front of [new THREE.Vector3(0,0,1),new THREE.Vector3(1,0,0),new THREE.Vector3(0,0,-1)]){
    const side=new THREE.Vector3(front.z,0,-front.x),flat=R.sunDirection(R.solarPosition(),R.northFacing(front,side)).setY(0).normalize();
    ok(Math.abs(THREE.MathUtils.radToDeg(flat.angleTo(front))-35)<.5,'facade-relative sun');
  }
  const light=new THREE.DirectionalLight();R.sunLight(light,R.sunDirection(R.solarPosition({hour:17.5})));const warm=light.color.b;
  R.sunLight(light,R.sunDirection(R.solarPosition({hour:12})));ok(light.color.b>warm,'a low sun is warmer');
}
// 5. The shadow camera covers the model from the light, whatever the model's size.
for(const box of [new THREE.Box3(new THREE.Vector3(-12.5,-.1,-18),new THREE.Vector3(12.5,7.1,18)),new THREE.Box3(new THREE.Vector3(-50,-.1,-45),new THREE.Vector3(50,10.4,45))]){
  const light=new THREE.DirectionalLight(),direction=R.sunDirection(R.solarPosition());R.fitShadow(light,box,direction,2048);
  light.shadow.updateMatrices(light);const frustum=light.shadow.getFrustum();
  for(let i=0;i<8;i++)ok(frustum.containsPoint(new THREE.Vector3(i&1?box.max.x:box.min.x,i&2?box.max.y:box.min.y,i&4?box.max.z:box.min.z)),'corner '+i+' in the shadow camera');
  ok(light.shadow.mapSize.x===2048&&light.shadow.normalBias>0&&light.shadow.normalBias<=.08,'map size and bias set');
}
// 6. Tiers: a software renderer is economy, a choice wins, reduced motion stops only the water.
assert.equal(R.realismTier({software:true}).name,'low');assert.equal(R.realismTier({software:true,override:'high'}).name,'high');
ok(R.realismTier({override:'high',maxTextureSize:2048}).shadow===2048,'shadow map within the texture limit');
for(const name of R.TIER_ORDER){const tier=R.realismTier({override:name});ok(tier.still.samples>0&&tier.still.seconds>0&&tier.still.maxSide>=1024,name+' still caps');}
ok(R.realismTier({override:'medium'}).still.maxSide<R.realismTier({override:'high'}).still.maxSide,'a phone renders smaller stills');
ok(!R.realismTier({override:'low'}).water&&!R.realismTier({override:'low'}).ao&&!R.realismTier({override:'medium'}).ao,'AO only on the high tier, no water motion on low');
{
  const saved=Object.getOwnPropertyDescriptor(globalThis,'navigator'),savedMatch=globalThis.matchMedia;
  const as=(nav,match=()=>({matches:false}))=>{Object.defineProperty(globalThis,'navigator',{value:nav,configurable:true});globalThis.matchMedia=match;};
  try{
    as({userAgent:'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1',hardwareConcurrency:6});
    assert.equal(R.realismTier().name,'medium');
    as({userAgent:'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15',maxTouchPoints:5,hardwareConcurrency:8});
    assert.equal(R.realismTier().name,'medium','an iPad reporting a Mac');
    as({userAgent:'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131',hardwareConcurrency:12,deviceMemory:8});
    assert.equal(R.realismTier().name,'high');
    as({userAgent:'Mozilla/5.0 (Linux; Android 14) Chrome/131 Mobile',hardwareConcurrency:8,connection:{saveData:true}});
    assert.equal(R.realismTier().name,'low','data saver');
    as({userAgent:'Mozilla/5.0 (Windows NT 10.0) Chrome/131',hardwareConcurrency:2});
    assert.equal(R.realismTier().name,'low','two cores');
    as({userAgent:'Mozilla/5.0 (Windows NT 10.0) Chrome/131',hardwareConcurrency:12},query=>({matches:/reduce/.test(query)}));
    const calm=R.realismTier();assert.equal(calm.name,'high');assert.equal(calm.water,false,'reduced motion stops the water only');
    checks+=7;
  }finally{if(saved)Object.defineProperty(globalThis,'navigator',saved);globalThis.matchMedia=savedMatch;}
}
// 7. Swapping materials is exactly reversible and never touches geometry.
{
  const plane=new THREE.Plane(new THREE.Vector3(0,-1,0),3),source=new THREE.MeshStandardMaterial({color:0x8899aa});source.clippingPlanes=[plane];source.flatShading=true;
  const geometry=new THREE.BoxGeometry(2,3,4),position=geometry.attributes.position,a=new THREE.Mesh(geometry,source),b=new THREE.Mesh(geometry,source);
  const glassSource=new THREE.MeshStandardMaterial(),glass=new THREE.Mesh(geometry,glassSource);glass.castShadow=true;
  const look=R.createLook({tier:R.realismTier({override:'medium'})});
  ok(look.assign(a,'plaster')&&look.assign(b,'plaster')&&look.assign(glass,'glass_tinted'),'assigned');
  ok(a.material===b.material&&a.material!==source,'one shared variant per source material');
  ok(a.material.clippingPlanes===source.clippingPlanes&&a.material.flatShading===true,'clipping and flat shading carried over');
  ok(a.geometry===geometry&&geometry.attributes.position===position&&!geometry.attributes.uv2,'geometry untouched');
  ok(glass.castShadow===false&&glass.material.transparent&&glass.material.isMeshPhysicalMaterial,'glass lets the sun through');
  ok(!look.assign(a,'no_such_kind')&&!look.assign(new THREE.Object3D(),'plaster'),'unknown kinds and non-meshes are refused');
  assert.deepEqual(look.kinds,{plaster:2,glass_tinted:1});checks++;
  const copy=look.withSource(()=>a.material);ok(copy===source&&a.material!==source,'withSource lends the delivered material');
  look.setGroup('other',false);ok(a.material===source&&glass.material===glassSource&&glass.castShadow===true,'switched off: delivered materials and shadows');
  look.setGroup('other',true);ok(a.material.name==='acs-realism:plaster','switched on again');
  ok(R.createLook().assign(new THREE.Mesh(geometry,new THREE.MeshStandardMaterial()),'water'),'water assignable');
  look.dispose();ok(a.material===source&&glass.material===glassSource,'disposal restores');
}
// 8. The shader patches find every chunk they hook into (guards a three.js upgrade).
{
  const look=R.createLook({tier:R.realismTier({override:'medium'})});
  for(const [kind,needles] of [['plaster',['acsSample()','acsPerturb(','roughnessFactor=mix(','vAcsWorld=(modelMatrix']],['water',['acsWave(p,','normal=normalize((viewMatrix*vec4(w,0.0)).xyz)','vAcsWorld=(modelMatrix']]]){
    const mesh=new THREE.Mesh(new THREE.BoxGeometry(),new THREE.MeshStandardMaterial());look.assign(mesh,kind);
    const material=mesh.material,lib=THREE.ShaderLib[material.isMeshPhysicalMaterial?'physical':'standard'];
    const shader={uniforms:THREE.UniformsUtils.clone(lib.uniforms),vertexShader:lib.vertexShader,fragmentShader:lib.fragmentShader};
    // Resolve the material shader's top-level includes once, as three does before onBeforeCompile hooks run.
    material.onBeforeCompile(shader);
    for(const needle of needles)ok((shader.vertexShader+shader.fragmentShader).includes(needle),kind+' patch applied: '+needle);
    ok(material.customProgramCacheKey().startsWith('acs-'),kind+' has its own program key');
  }
  look.dispose();
}
// The economy tier keeps realistic colours and light but no shader work at all.
{
  const look=R.createLook({tier:R.realismTier({override:'low'})});
  for(const kind of ['plaster','water','glass_tinted','grass','sand']){
    const mesh=new THREE.Mesh(new THREE.BoxGeometry(),new THREE.MeshStandardMaterial());look.assign(mesh,kind);
    ok(mesh.material.isMeshStandardMaterial&&!mesh.material.isMeshPhysicalMaterial&&mesh.material.customProgramCacheKey()===mesh.material.onBeforeCompile.toString(),kind+' is a plain PBR material on the economy tier');
    ok(mesh.material.color.equals(new THREE.Color(R.PBR_PRESETS[kind].color)),kind+' keeps its realistic colour');
  }
  const roof=new THREE.Mesh(new THREE.BoxGeometry(),new THREE.MeshStandardMaterial());look.assign(roof,'roof_membrane');
  ok(roof.material.customProgramCacheKey()==='acs-under-1','a roof keeps its plastered edge on the economy tier');
  look.dispose();
}
// 9. The detail images are deterministic and tile seamlessly.
{
  const grab=()=>{const look=R.createLook({tier:{detail:64}}),mesh=new THREE.Mesh(new THREE.BoxGeometry(),new THREE.MeshStandardMaterial());look.assign(mesh,'paving');const shader={uniforms:{},vertexShader:'#include <project_vertex>',fragmentShader:'#include <color_fragment>#include <roughnessmap_fragment>#include <normal_fragment_maps>'};mesh.material.onBeforeCompile(shader);return shader.uniforms.acsDetail.value.image;};
  const one=grab(),two=grab();ok(one.width===64&&Buffer.from(one.data).equals(Buffer.from(two.data)),'same pixels every load');
  let seam=0;for(let y=0;y<64;y++)for(const c of [0,2])seam=Math.max(seam,Math.abs(one.data[(y*64)*4+c]-one.data[(y*64+63)*4+c]));
  ok(seam<140,'no hard seam across the tile edge: '+seam);
}
// 10. Still sizes follow the view's shape and the device cap.
assert.deepEqual(R.stillSize(16/9,1600),{width:1600,height:900});assert.deepEqual(R.stillSize(393/400,1600),{width:1572,height:1600});
assert.deepEqual(R.stillSize(2,4096,2048),{width:2048,height:1024});checks+=3;
// 11. The sky: blue above, bright at the horizon, warm-dark below; no NaN.
{
  const sun=R.sunDirection(R.solarPosition()),up=R.skyRadiance(new THREE.Vector3(0,1,0),sun),horizon=R.skyRadiance(new THREE.Vector3(1,.01,0).normalize(),sun),down=R.skyRadiance(new THREE.Vector3(0,-1,0),sun);
  ok(up[2]>up[0]&&horizon[0]>up[0]&&down[0]>down[2]&&[...up,...horizon,...down].every(Number.isFinite),'sky gradient');
}
console.log('REALISM LAYER: '+checks+' passed; acs_pbr parity, surface naming, Riyadh sun, shadow fit, tiers, reversible materials, shader hooks, tiling, still sizes, sky.');
