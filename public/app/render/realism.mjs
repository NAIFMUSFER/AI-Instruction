// Realism layer shared by the designer model viewer and the approved 3D viewer.
// Presentation only: it changes how surfaces, light and sky LOOK. It never edits
// a geometry buffer, never adds a mesh to the model and never writes to the
// artifact, so mesh/triangle counts and model hashes stay exactly as delivered.
// Everything is generated at load time (no texture download, no HDR file).
import * as THREE from 'three';

export const REALISM_VERSION='acs-realism/1';

// ---------------------------------------------------------------- tiers ----
// high: desktop-class GPU (AO, 4K shadows); medium: phones and tablets;
// low: software renderers and constrained devices: realistic colours, sky and
// sun, without the procedural surface detail (detail:0) or water shading.
// Reduced motion only stops the water animation; it does not lower image quality.
// refine: the idle refinement of the live view (createRefiner): samples to
// converge, the most per display frame, a time cap and the sky light's shadow
// map. A phone gets a lighter budget; the economy tier none (it stays as drawn).
const TIERS={
  high:{name:'high',label:'عالية',pixelRatio:2,shadow:4096,ao:true,water:true,detail:256,still:{maxSide:2560,samples:384,seconds:60,perFrame:4},refine:{samples:64,perFrame:3,seconds:8,skyMap:2048}},
  medium:{name:'medium',label:'متوازنة',pixelRatio:1.5,shadow:2048,ao:false,water:true,detail:256,still:{maxSide:1600,samples:128,seconds:25,perFrame:1},refine:{samples:24,perFrame:1,seconds:6,skyMap:1024}},
  low:{name:'low',label:'اقتصادية',pixelRatio:1,shadow:1024,ao:false,water:false,detail:0,still:{maxSide:1024,samples:48,seconds:15,perFrame:1},refine:null},
};
export const TIER_ORDER=['high','medium','low'];
export function reducedMotion(){return globalThis.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches===true;}
export function realismTier({software=false,override=null,maxTextureSize=16384,webgl2=true}={}){
  const nav=globalThis.navigator||{},ua=String(nav.userAgent||'');
  const pick=(name,reason)=>{
    const base=TIERS[name],tier={...base,still:{...base.still},refine:base.refine?{...base.refine}:null,reason};
    tier.shadow=Math.min(tier.shadow,maxTextureSize||tier.shadow);
    if(reducedMotion())tier.water=false;
    return tier;
  };
  if(override&&TIERS[override])return pick(override,'chosen');
  if(software)return pick('low','software renderer');
  const memory=Number(nav.deviceMemory)||0,cores=Number(nav.hardwareConcurrency)||0;
  if(nav.connection?.saveData===true)return pick('low','data saver');
  if((memory&&memory<=2)||(cores&&cores<=2))return pick('low','limited memory or processor');
  const touchMac=/Macintosh/.test(ua)&&Number(nav.maxTouchPoints)>1;
  const mobile=nav.userAgentData?.mobile===true||/iPhone|iPad|iPod|Android|Mobile/i.test(ua)||touchMac||
    (globalThis.matchMedia?.('(pointer: coarse)')?.matches===true&&Math.min(globalThis.screen?.width||1e4,globalThis.screen?.height||1e4)<900);
  if(mobile)return pick('medium','phone or tablet');
  if(!webgl2||maxTextureSize<8192)return pick('medium','graphics limits');
  return pick('high','desktop graphics');
}

// ------------------------------------------------------------------ sun ----
// Solar position for a latitude, day of year and local solar hour. Azimuth is
// measured from north, clockwise. Riyadh (24.7 N), mid-April, mid-afternoon by default.
export const RIYADH={latitude:24.71,day:105,hour:15.5};
export function solarPosition({latitude=RIYADH.latitude,day=RIYADH.day,hour=RIYADH.hour}={}){
  const rad=Math.PI/180,phi=latitude*rad,decl=23.44*rad*Math.sin(2*Math.PI*(284+day)/365),h=(hour-12)*15*rad;
  const elevation=Math.asin(Math.sin(phi)*Math.sin(decl)+Math.cos(phi)*Math.cos(decl)*Math.cos(h));
  const azimuth=Math.atan2(Math.sin(h),Math.cos(h)*Math.sin(phi)-Math.tan(decl)*Math.cos(phi))+Math.PI;
  return {elevation,azimuth};
}
// Unit vector toward the sun. north is a horizontal direction in the scene
// (-Z, the designer's plan convention, unless told otherwise); east = north x up.
export function sunDirection(position,north=new THREE.Vector3(0,0,-1)){
  const n=north.clone().setY(0).normalize(),east=new THREE.Vector3().crossVectors(n,new THREE.Vector3(0,1,0)).normalize();
  const elevation=Math.max(position.elevation,THREE.MathUtils.degToRad(4));
  return new THREE.Vector3().addScaledVector(n,Math.cos(position.azimuth)*Math.cos(elevation))
    .addScaledVector(east,Math.sin(position.azimuth)*Math.cos(elevation)).setY(Math.sin(elevation)).normalize();
}
// The north that puts the default afternoon sun 35 degrees off a chosen facade,
// for models that declare no north (the approved artifact): its front stays lit.
export function northFacing(front,side,offsetDegrees=35){
  const want=front.clone().multiplyScalar(Math.cos(THREE.MathUtils.degToRad(offsetDegrees))).addScaledVector(side,Math.sin(THREE.MathUtils.degToRad(offsetDegrees)));
  const base=sunDirection(solarPosition()),turn=Math.atan2(want.x,want.z)-Math.atan2(base.x,base.z);
  return new THREE.Vector3(0,0,-1).applyAxisAngle(new THREE.Vector3(0,1,0),turn);
}
// Warm and dim near the horizon, neutral and strong high in the sky (r160 light units).
export function sunLight(light,direction){
  const s=THREE.MathUtils.clamp(direction.y,0,1),warm=1-THREE.MathUtils.smoothstep(s,.05,.6);
  light.color.setRGB(1,.95-.25*warm,.88-.45*warm);
  light.intensity=3.4*THREE.MathUtils.smoothstep(s,0,.35)+.4;
}
// Orthographic shadow camera around a box, seen from the light: tight, so a
// villa gets centimetre shadows and a warehouse still fits.
export function fitShadow(light,box,direction,mapSize){
  const sphere=box.getBoundingSphere(new THREE.Sphere()),r=Math.max(sphere.radius,1);
  light.target.position.copy(sphere.center);light.position.copy(sphere.center).addScaledVector(direction,r*2.2);
  light.target.updateMatrixWorld();light.updateMatrixWorld();
  const cam=light.shadow.camera,view=new THREE.Matrix4().lookAt(light.position,sphere.center,Math.abs(direction.y)>.999?new THREE.Vector3(0,0,1):new THREE.Vector3(0,1,0)).invert();
  view.setPosition(0,0,0);
  const local=new THREE.Box3(),point=new THREE.Vector3();
  for(let i=0;i<8;i++){point.set(i&1?box.max.x:box.min.x,i&2?box.max.y:box.min.y,i&4?box.max.z:box.min.z).sub(sphere.center).applyMatrix4(view);local.expandByPoint(point);}
  const pad=r*.02;
  Object.assign(cam,{left:local.min.x-pad,right:local.max.x+pad,bottom:local.min.y-pad,top:local.max.y+pad,near:Math.max(.05,r*2.2-local.max.z-r*.2),far:r*2.2-local.min.z+r*.2});
  cam.updateProjectionMatrix();
  if(mapSize&&light.shadow.mapSize.x!==mapSize){light.shadow.mapSize.set(mapSize,mapSize);light.shadow.map?.dispose();light.shadow.map=null;}
  const texel=Math.max(local.max.x-local.min.x,local.max.y-local.min.y)/(mapSize||light.shadow.mapSize.x);
  light.shadow.bias=-.0002;light.shadow.normalBias=Math.min(.08,texel*1.6);
}

// ------------------------------------------------------------------ sky ----
// An analytic clear sky with soft fair-weather clouds, as a half-float
// equirectangular image: the background, the fog colour and, through PMREM,
// the image-based lighting. No HDR file is downloaded.
const SKY={zenith:[.16,.33,.72],horizon:[.70,.79,.88],ground:[.34,.30,.25]};
function hashInt(x,y,seed){let h=Math.imul(x|0,374761393)+Math.imul(y|0,668265263)+Math.imul(seed|0,1442695041)|0;h=Math.imul(h^(h>>>13),1274126177);return ((h^(h>>>16))>>>0)/4294967295;}
function valueNoise(x,y,px,py,seed){
  const xi=Math.floor(x),yi=Math.floor(y),xf=x-xi,yf=y-yi,u=xf*xf*(3-2*xf),v=yf*yf*(3-2*yf);
  const x0=((xi%px)+px)%px,x1=(x0+1)%px,y0=((yi%py)+py)%py,y1=(y0+1)%py;
  const a=hashInt(x0,y0,seed),b=hashInt(x1,y0,seed),c=hashInt(x0,y1,seed),d=hashInt(x1,y1,seed);
  return a+(b-a)*u+(c-a)*v+(a-b-c+d)*u*v;
}
// Tileable fractal noise over the unit square: integer periods fu, fv.
function fbm(u,v,fu,fv,octaves,seed){
  let sum=0,amp=.5,norm=0;
  for(let o=0;o<octaves;o++){sum+=amp*valueNoise(u*fu,v*fv,fu,fv,seed+o*31);norm+=amp;amp*=.5;fu*=2;fv*=2;}
  return sum/norm;
}
const smooth=(e0,e1,x)=>{const t=Math.min(1,Math.max(0,(x-e0)/(e1-e0)));return t*t*(3-2*t);};
// Linear radiance of the sky in a direction (x, y, z), sun included as a glow only:
// the directional light is the sun itself.
export function skyRadiance(dir,sun,out=[0,0,0]){
  const y=dir.y;
  if(y<0){const t=smooth(0,-.25,y);for(let i=0;i<3;i++)out[i]=SKY.horizon[i]*(1-t)*.75+SKY.ground[i]*(.25+t*.75);return out;}
  const h=Math.pow(1-y,3.2),mu=Math.max(0,dir.x*sun.x+dir.y*sun.y+dir.z*sun.z);
  const glow=.35*Math.pow(mu,10)+1.4*Math.pow(mu,180),warm=1-smooth(.05,.5,sun.y);
  out[0]=SKY.zenith[0]*(1-h)+SKY.horizon[0]*h+glow*(1+.2*warm);
  out[1]=SKY.zenith[1]*(1-h)+SKY.horizon[1]*h+glow*(.92-.1*warm);
  out[2]=SKY.zenith[2]*(1-h)+SKY.horizon[2]*h+glow*(.8-.3*warm);
  return out;
}
// The sky image: half-float RGBA, equirectangular as three samples it (row 0 is the
// nadir, the last row the zenith: v = asin(y)/pi + 0.5). It was built upside down
// before (the zenith in row 0): the ground's brown lit roofs from above and the sky's
// blue lit ceilings from below, and the background turned brown overhead.
export function skyPixels(width,height,sun,{clouds=true,data=new Uint16Array(width*height*4)}={}){
  const color=[0,0,0],dir=new THREE.Vector3(),s=sun.clone().normalize();
  for(let j=0;j<height;j++){
    const theta=(1-(j+.5)/height)*Math.PI,y=Math.cos(theta),r=Math.sin(theta);
    for(let i=0;i<width;i++){
      const phi=(i+.5)/width*2*Math.PI;dir.set(-r*Math.cos(phi),y,-r*Math.sin(phi));
      skyRadiance(dir,s,color);
      if(clouds&&y>.02){
        // Sparse soft cumulus, flattened toward the horizon.
        const u=i/width,v=Math.min(1,(1-y)*1.1),n=fbm(u,v*.5,6,3,4,7)*.75+fbm(u,v,24,6,2,11)*.25;
        const c=smooth(.56,.8,n)*smooth(.02,.25,y)*.9,lit=.95+.6*Math.pow(Math.max(0,dir.dot(s)),6);
        for(let k=0;k<3;k++)color[k]=color[k]*(1-c)+lit*[1,.98,.96][k]*c;
      }
      const o=(j*width+i)*4;
      data[o]=THREE.DataUtils.toHalfFloat(color[0]);data[o+1]=THREE.DataUtils.toHalfFloat(color[1]);data[o+2]=THREE.DataUtils.toHalfFloat(color[2]);data[o+3]=15360;
    }
  }
  return data;
}
// The room's own light: inside a storey the open sky is not what lights a room. Its
// ceiling, walls and floor pass about the daylight that comes in, near white and even,
// most from the ceiling, least from the floor. The sky's image light lit every
// surface indoors too: walking into a villa's living room (owner, 2026-12-08) its
// polished floor mirrored the sky's blue and the walls took a blue grey, darker still
// once refined. Neutral and not brighter than a room by day, so nothing indoors washes
// out white (V-105). The sun still comes in through the openings (and, refined, the
// sky's samples through them); the background through a window stays the sky.
export const ROOM_LIGHT={ceiling:[.64,.64,.64],wall:[.48,.48,.48],floor:[.32,.32,.32]};
export function roomRadiance(dir,out=[0,0,0],light=ROOM_LIGHT){
  const up=smooth(.1,.8,dir.y),down=smooth(-.1,-.8,dir.y);
  for(let i=0;i<3;i++)out[i]=light.wall[i]*(1-up-down)+light.ceiling[i]*up+light.floor[i]*down;
  return out;
}
export function createSky(renderer,{sun,size=512,clouds=true}={}){
  const width=size,height=size/2,data=new Uint16Array(width*height*4),color=[0,0,0],dir=new THREE.Vector3();
  const texture=new THREE.DataTexture(data,width,height,THREE.RGBAFormat,THREE.HalfFloatType);
  texture.mapping=THREE.EquirectangularReflectionMapping;texture.colorSpace=THREE.LinearSRGBColorSpace;
  texture.magFilter=THREE.LinearFilter;texture.minFilter=THREE.LinearFilter;texture.generateMipmaps=false;texture.wrapS=THREE.RepeatWrapping;
  const pmrem=new THREE.PMREMGenerator(renderer);let target=null,room=null;
  const sky={texture,environment:null,fog:new THREE.Color(),sun:new THREE.Vector3(0,1,0),
    update(direction){
      sky.sun.copy(direction).normalize();skyPixels(width,height,sky.sun,{clouds,data});
      texture.needsUpdate=true;
      target?.dispose();target=pmrem.fromEquirectangular(texture);sky.environment=target.texture;
      dir.set(1,.02,0);skyRadiance(dir,new THREE.Vector3(-1,0,0),color);sky.fog.setRGB(color[0]*.95,color[1]*.95,color[2]*.95,THREE.LinearSRGBColorSpace);
      return sky;
    },
    // The room light (roomRadiance) as image light, made the first time a view is inside.
    // The sky's size, so a material swaps one for the other without a new shader.
    // acsSkyKeep 1: the refined frame keeps all of it (createAccumulator), as it stands
    // for the room's light, which the sky's samples do not bring.
    indoor(light=ROOM_LIGHT){
      if(!room){
        const pixels=new Uint16Array(width*height*4),image=new THREE.DataTexture(pixels,width,height,THREE.RGBAFormat,THREE.HalfFloatType);
        for(let j=0;j<height;j++){
          dir.set(0,Math.cos((1-(j+.5)/height)*Math.PI),0);roomRadiance(dir,color,light);
          const r=THREE.DataUtils.toHalfFloat(color[0]),g=THREE.DataUtils.toHalfFloat(color[1]),b=THREE.DataUtils.toHalfFloat(color[2]);
          for(let i=0;i<width;i++){const o=(j*width+i)*4;pixels[o]=r;pixels[o+1]=g;pixels[o+2]=b;pixels[o+3]=15360;}
        }
        image.mapping=THREE.EquirectangularReflectionMapping;image.colorSpace=THREE.LinearSRGBColorSpace;
        image.magFilter=THREE.LinearFilter;image.minFilter=THREE.LinearFilter;image.generateMipmaps=false;image.needsUpdate=true;
        room=pmrem.fromEquirectangular(image);image.dispose();
        room.texture.userData.acsRoomLight=true;room.texture.userData.acsSkyKeep=1;
      }
      return room.texture;
    },
    dispose(){target?.dispose();target=null;room?.dispose();room=null;pmrem.dispose();texture.dispose();}};
  return sky.update(sun||new THREE.Vector3(0,1,0));
}

// ------------------------------------------------------- surface library ----
// Each surface is one tileable RGBA detail image (R albedo, G roughness, B height,
// A tint mix), projected in world metres from three axes in the shader, so no
// model needs UVs or normals. Presets named like acs_pbr.json reuse its values
// (tests/remediation/test_realism.mjs keeps their colours, roughness and scale equal;
// painted steel is a paint film, so its metalness is lower here); the others are
// realism-only. under: the colour of the side and underside faces of a slab or
// roof (its plastered edge and ceiling), so only the top shows the floor finish.
export const PBR_PRESETS={
  plaster:{color:'#e8e4dc',roughness:.85,metalness:0,scale:2.2,pattern:'plaster',tint:'#d8cfbf',albedo:.22,tintMix:.55,roughVar:.25,bump:.45,env:.9},
  painted_wall:{color:'#eceae4',roughness:.6,metalness:0,scale:2.4,pattern:'plaster',tint:'#e2ddd2',albedo:.08,tintMix:.4,roughVar:.15,bump:.12,env:.9},
  concrete_exposed:{color:'#b8b5af',roughness:.92,metalness:0,scale:2.8,pattern:'concrete',tint:'#a7a39b',albedo:.3,tintMix:.5,roughVar:.2,bump:.5,env:.8},
  concrete_polished:{color:'#c4c1bb',roughness:.25,metalness:0,scale:3,pattern:'concrete',tint:'#b9b3a8',albedo:.18,tintMix:.5,roughVar:.2,bump:.08,env:1,under:'#e8e4dc'},
  ceramic_tile:{color:'#d8d5cf',roughness:.18,metalness:0,scale:1.2,pattern:'tile',tint:'#cbc5ba',albedo:.25,tintMix:.6,roughVar:.5,bump:.35,env:1,under:'#e8e4dc'},
  stone:{color:'#a99f90',roughness:.8,metalness:0,scale:2,pattern:'ashlar',tint:'#c2b293',albedo:.3,tintMix:.7,roughVar:.25,bump:.9,env:.85},
  wood:{color:'#7a4a22',roughness:.55,metalness:0,scale:1.4,pattern:'wood',tint:'#5e3818',albedo:.35,tintMix:.6,roughVar:.25,bump:.25,env:.9},
  steel_structural:{color:'#8f959c',roughness:.45,metalness:.85,scale:1,pattern:'brushed',tint:'#7f858c',albedo:.12,tintMix:.3,roughVar:.3,bump:.05,env:1},
  steel_painted:{color:'#5f6a72',roughness:.5,metalness:.15,scale:1.2,pattern:'brushed',tint:'#56606a',albedo:.1,tintMix:.3,roughVar:.25,bump:.05,env:1},
  aluminum:{color:'#c9cdd2',roughness:.3,metalness:.9,scale:.8,pattern:'brushed',tint:'#b8bdc3',albedo:.1,tintMix:.3,roughVar:.25,bump:.04,env:1},
  glass_clear:{color:'#eaf2f5',roughness:.06,metalness:0,scale:1,pattern:null,opacity:.35,env:1.8},
  glass_tinted:{color:'#7fa8b5',roughness:.08,metalness:0,scale:1,pattern:null,opacity:.45,env:2},
  // A Riyadh flat roof as built and as rendered: light thermal tiles, not a dark membrane.
  roof_tiles:{color:'#ddd5c6',roughness:.85,metalness:0,scale:1.6,pattern:'pavers',tint:'#cbc0ab',albedo:.18,tintMix:.5,roughVar:.2,bump:.45,env:.9,under:'#e8e4dc'},
  roof_membrane:{color:'#4b4e52',roughness:.9,metalness:0,scale:2.5,pattern:'membrane',tint:'#56595d',albedo:.2,tintMix:.4,roughVar:.15,bump:.3,env:1,under:'#e8e4dc'},
  asphalt:{color:'#3a3a3d',roughness:.95,metalness:0,scale:3,pattern:'concrete',tint:'#4a4946',albedo:.35,tintMix:.4,roughVar:.1,bump:.6,env:1},
  soil:{color:'#8a7a5f',roughness:.95,metalness:0,scale:3,pattern:'sand',tint:'#76664c',albedo:.3,tintMix:.6,roughVar:.1,bump:.6,env:.7},
  fabric:{color:'#5b6a86',roughness:.9,metalness:0,scale:1,pattern:'plaster',tint:'#4f5c75',albedo:.15,tintMix:.3,roughVar:.1,bump:.2,env:.8},
  plastic:{color:'#d0d3d8',roughness:.4,metalness:0,scale:1,pattern:null,env:1},
  rack_steel:{color:'#3a6ea5',roughness:.45,metalness:.25,scale:1,pattern:'brushed',tint:'#33639a',albedo:.08,tintMix:.3,roughVar:.25,bump:.03,env:1},
  carton:{color:'#b98e57',roughness:.85,metalness:0,scale:.8,pattern:'plaster',tint:'#a67c49',albedo:.2,tintMix:.5,roughVar:.1,bump:.2,env:.8},
  safety_paint:{color:'#f2b705',roughness:.5,metalness:0,scale:1,pattern:null,env:.9},
  // Realism-only surfaces: the site, water and the industrial envelope.
  // Sand takes little of the blue sky's image light: under a high sun it reads warm.
  sand:{color:'#d9c29a',roughness:.96,metalness:0,scale:3,pattern:'sand',tint:'#bfa77f',albedo:.28,tintMix:.55,roughVar:.08,bump:.7,env:.55},
  desert:{color:'#cfb385',roughness:.97,metalness:0,scale:11,pattern:'sand',tint:'#b8a077',albedo:.16,tintMix:.3,roughVar:.08,bump:.6,env:.5},
  grass:{color:'#557d33',roughness:.92,metalness:0,scale:2.5,pattern:'grass',tint:'#8c9b45',albedo:.55,tintMix:.45,roughVar:.1,bump:.9,env:.9},
  wood_deck:{color:'#94653e',roughness:.7,metalness:0,scale:2.4,pattern:'planks',tint:'#6f4a2b',albedo:.4,tintMix:.6,roughVar:.25,bump:.55,env:.85},
  paving:{color:'#d3c9b5',roughness:.82,metalness:0,scale:1.6,pattern:'pavers',tint:'#bdae93',albedo:.25,tintMix:.6,roughVar:.25,bump:.7,env:.8},
  pool_tile:{color:'#e7eef0',roughness:.25,metalness:0,scale:.5,pattern:'mosaic',tint:'#c7dfe6',albedo:.15,tintMix:.5,roughVar:.4,bump:.3,env:1},
  coping:{color:'#ece5d6',roughness:.6,metalness:0,scale:1.2,pattern:'concrete',tint:'#ddd3bf',albedo:.15,tintMix:.5,roughVar:.2,bump:.25,env:.9},
  metal_cladding:{color:'#c3c8cc',roughness:.42,metalness:.15,scale:1,pattern:'flutes',tint:'#b2b8bd',albedo:.08,tintMix:.3,roughVar:.2,bump:1.2,env:1},
  water:{color:'#1f8c9e',roughness:.05,metalness:0,scale:1,pattern:null,opacity:.86,env:1.25,water:true},
  // Planting (landscape below, and a designer's trees): leaves and palm trunks.
  foliage:{color:'#5f8c3c',roughness:.8,metalness:0,scale:1.3,pattern:'grass',tint:'#7aa24a',albedo:.3,tintMix:.4,roughVar:.1,bump:.5,env:.8},
  bark:{color:'#7d6a55',roughness:.95,metalness:0,scale:.9,pattern:'wood',tint:'#5f4e3d',albedo:.4,tintMix:.5,roughVar:.1,bump:.8,env:.6},
  // A ceiling light (the compiler's yellow 30 cm marker): a lit white diffuser, as a
  // fitting reads in a room, never a dark yellow block. glow: its own light.
  light_fixture:{color:'#f7f5f0',roughness:.5,metalness:0,scale:1,pattern:null,env:.2,emissive:'#fff6e4',glow:.9},
};
// acs_pbr.json engineering_material_map, mirrored (the approved compiler's
// material names): kept equal by tests/remediation/test_realism.mjs.
export const ENGINEERING_MATERIAL_MAP={wall:'painted_wall',ceiling:'plaster',floor:'ceramic_tile',door:'wood',window:'glass_clear',steel:'steel_structural',beam:'steel_painted',deck:'steel_painted',frame:'rack_steel',guard:'safety_paint',goods:'carton',pallet:'wood',belt:'plastic',furn:'wood',furn_soft:'fabric',ac:'aluminum',dockdoor:'steel_painted',counter:'stone',roof:'roof_membrane'};
// The compiler's site and glazing materials the map leaves out.
const SITE_MATERIAL_MAP={water:'water',pool_wall:'pool_tile',grass:'grass',deck_wood:'wood_deck',paving:'paving',concrete_m:'concrete_exposed',door_glass:'glass_clear',leaf:'grass'};

// Tileable detail images, generated once per surface pattern and size.
function detailPixels(pattern,size){
  const px=new Uint8Array(size*size*4),rnd=(a,b,s)=>hashInt(a,b,s);
  for(let y=0;y<size;y++)for(let x=0;x<size;x++){
    const u=x/size,v=y/size;let R=.5,G=.5,B=.5,A=0;
    if(pattern==='plaster'){
      const m=fbm(u,v,4,4,4,1),g=fbm(u,v,64,64,2,2),s=fbm(u,v,16,16,3,3);
      R=.5+(m-.5)*.7+(g-.5)*.4;G=.5+(s-.5)*.9;B=.5+(g-.5)*.8+(s-.5)*.5;A=smooth(.35,.75,m);
    }else if(pattern==='concrete'){
      const m=fbm(u,v,3,3,4,5),g=fbm(u,v,48,48,3,6),pore=rnd(x,y,9)>.985?1:0;
      R=.5+(m-.5)*.55+(g-.5)*.35-pore*.25;G=.5+(g-.5)*.6+pore*.3;B=.5+(g-.5)*.6-pore*.4;A=smooth(.3,.8,fbm(u,v,2,2,3,8));
    }else if(pattern==='tile'){
      // 2 x 2 tiles of 60 cm per 1.2 m, 3 mm grout, faint veining.
      const cu=Math.floor(u*2),cv=Math.floor(v*2),fu=u*2-cu,fv=v*2-cv,j=Math.max(1.2/size,.0025)*2,joint=fu<j||fv<j;
      const vein=fbm(u+rnd(cu,cv,3),v,6,6,4,13);
      R=joint?.32:.5+(vein-.5)*.25;G=joint?.85:.4;B=joint?.15:.55;A=joint?0:rnd(cu,cv,4)*.7+smooth(.6,.8,vein)*.3;
    }else if(pattern==='pavers'){
      // 40 x 20 cm pavers in running bond over 1.6 m: 4 across, 8 down.
      const row=Math.floor(v*8),shift=row%2?.5:0,cu=Math.floor(u*4+shift),fu=u*4+shift-cu,fv=v*8-row;
      const e=Math.min(fu,1-fu,fv*.5,(1-fv)*.5),g=fbm(u,v,32,32,2,15);
      B=e<.02?.1:.35+.3*smooth(.02,.09,e)+(g-.5)*.2;R=e<.02?.38:.5+(g-.5)*.3;G=e<.02?.8:.5+(g-.5)*.3;A=rnd(((cu%4)+4)%4,row,16);
    }else if(pattern==='ashlar'){
      // Limestone cladding over 2 m: 25 cm courses, 50 cm blocks, half bond, thin light joints.
      const row=Math.floor(v*8),shift=row%2?.5:0,cu=Math.floor(u*4+shift),fu=u*4+shift-cu,fv=v*8-row;
      const e=Math.min(fu*2,(1-fu)*2,fv,1-fv),g=fbm(u,v,24,24,3,17),k=rnd(((cu%4)+4)%4,row,18);
      const joint=e<.035;R=joint?.62:.5+(g-.5)*.35+(k-.5)*.15;G=joint?.7:.5+(g-.5)*.4;B=joint?.15:.45+.25*smooth(.035,.12,e)+(g-.5)*.3;A=joint?0:k;
    }else if(pattern==='grass'){
      const blade=fbm(u,v,96,96,2,21),clump=fbm(u,v,24,24,3,22),patch=fbm(u,v,3,3,3,23);
      R=.5+(blade-.5)*.9+(clump-.5)*.4;G=.5+(blade-.5)*.4;B=blade*.7+clump*.3;A=smooth(.45,.75,patch)*.8+(rnd(x,y,24)>.97?.2:0);
    }else if(pattern==='sand'){
      const g=fbm(u,v,48,48,2,31),m=fbm(u,v,4,4,3,32),ripple=.5+.5*Math.sin((v*10+fbm(u,v,3,3,2,33)*1.5)*2*Math.PI),peb=rnd(x,y,34)>.975?1:0;
      R=.5+(m-.5)*.35+(g-.5)*.35-peb*.2;G=.5+(g-.5)*.3;B=.35+ripple*.25+(g-.5)*.4+peb*.2;A=Math.min(1,smooth(.4,.8,m)*.7+peb);
    }else if(pattern==='planks'){
      // 15 cm deck boards along u with 6 mm gaps and staggered butt joints.
      const n=16,row=Math.floor(v*n),fv=v*n-row,end=rnd(row,0,41),gap=fv<.04||fv>.96,butt=Math.abs(((u-end)%.5+.5)%.5)<.004;
      const grain=fbm(u,v,4,128,3,42),k=rnd(row,1,43);
      R=gap||butt?.18:.5+(grain-.5)*.6;G=gap?.9:.5+(grain-.5)*.4;B=gap||butt?.05:.55+(grain-.5)*.3;A=k;
    }else if(pattern==='wood'){
      const grain=fbm(u,v,2,48,4,44);R=.5+(grain-.5)*.7;G=.5+(grain-.5)*.3;B=.5+(grain-.5)*.3;A=smooth(.4,.7,grain);
    }else if(pattern==='brushed'){
      const s=fbm(u,v,4,192,2,51);R=.5+(s-.5)*.35;G=.5+(s-.5)*.6;B=.5+(s-.5)*.2;A=fbm(u,v,2,2,2,52)*.5;
    }else if(pattern==='membrane'){
      const g=fbm(u,v,64,64,2,61),seam=Math.abs((u*3%1)-.5)>.495;R=.5+(g-.5)*.3;G=.5+(g-.5)*.3;B=seam?.85:.45+(g-.5)*.3;A=fbm(u,v,2,2,3,62);
    }else if(pattern==='mosaic'){
      // 2.5 cm pool mosaic: 20 per 50 cm, light grout.
      const cu=Math.floor(u*20),cv=Math.floor(v*20),fu=u*20-cu,fv=v*20-cv,joint=fu<.1||fv<.1;
      R=joint?.62:.5;G=joint?.8:.3;B=joint?.25:.55;A=joint?0:rnd(cu,cv,71);
    }else if(pattern==='flutes'){
      // Trapezoidal steel cladding, 8 ribs per metre across u.
      const t=u*8%1,rib=smooth(.05,.2,t)*(1-smooth(.45,.6,t)),g=fbm(u,v,8,64,2,81);
      R=.5+(g-.5)*.15-(t<.04?.08:0);G=.5+(g-.5)*.3;B=.25+.5*rib;A=fbm(u,v,2,2,2,82)*.4;
    }
    const o=(y*size+x)*4,c=k=>Math.max(0,Math.min(255,Math.round(k*255)));
    px[o]=c(R);px[o+1]=c(G);px[o+2]=c(B);px[o+3]=c(A);
  }
  return px;
}

// ------------------------------------------------------- shader patches ----
const DETAIL_VERTEX=`#include <project_vertex>
#ifdef USE_INSTANCING
  vAcsWorld=(modelMatrix*instanceMatrix*vec4(transformed,1.0)).xyz;
#else
  vAcsWorld=(modelMatrix*vec4(transformed,1.0)).xyz;
#endif`;
const PERTURB=`
varying vec3 vAcsWorld;
// A degenerate pixel (no screen-space change: an edge-on sliver) keeps its normal:
// a NaN would be one black pixel live, and a lasting one in an accumulated image.
vec3 acsSafeNormal(vec3 v,vec3 fallback){float l=dot(v,v);return l>1e-24?v*inversesqrt(l):fallback;}
vec3 acsPerturb(vec3 surfPos,vec3 surfNorm,vec2 dHdxy,float faceDir){
  vec3 dx=dFdx(surfPos),dy=dFdy(surfPos);if(dot(dx,dx)<1e-24||dot(dy,dy)<1e-24)return surfNorm;
  vec3 sx=normalize(dx),sy=normalize(dy),r1=cross(sy,surfNorm),r2=cross(surfNorm,sx);
  float det=dot(sx,r1)*faceDir;vec3 grad=sign(det)*(dHdxy.x*r1+dHdxy.y*r2);
  return acsSafeNormal(abs(det)*surfNorm-grad,surfNorm);
}`;
function patchDetail(material,uniforms){
  material.onBeforeCompile=shader=>{
    Object.assign(shader.uniforms,uniforms);
    shader.vertexShader='varying vec3 vAcsWorld;\n'+shader.vertexShader.replace('#include <project_vertex>',DETAIL_VERTEX);
    shader.fragmentShader=`uniform sampler2D acsDetail;uniform float acsScale;uniform vec3 acsTint;uniform vec4 acsParams;uniform vec4 acsUnder;${PERTURB}
vec3 acsNormal;float acsMacro;
vec4 acsSample(){
  acsNormal=acsSafeNormal(cross(dFdx(vAcsWorld),dFdy(vAcsWorld)),vec3(0.0,1.0,0.0));vec3 w=pow(abs(acsNormal),vec3(4.0));w/=max(w.x+w.y+w.z,1e-4);
  vec3 p=vAcsWorld/acsScale;
  // A second, much larger sample breaks the repetition of the tile across a big surface.
  acsMacro=texture2D(acsDetail,vAcsWorld.xz/(acsScale*9.37)+0.31).a*w.y+texture2D(acsDetail,vec2(vAcsWorld.x+vAcsWorld.z,vAcsWorld.y)/(acsScale*9.37)).a*(1.0-w.y);
  return texture2D(acsDetail,p.zy)*w.x+texture2D(acsDetail,p.xz)*w.y+texture2D(acsDetail,vec2(p.x,p.y))*w.z;
}
`+shader.fragmentShader
      .replace('#include <color_fragment>','#include <color_fragment>\nvec4 acsD=acsSample();\nfloat acsTop=mix(1.0,smoothstep(0.35,0.6,acsNormal.y),acsUnder.a);\ndiffuseColor.rgb=mix(acsUnder.rgb,diffuseColor.rgb,acsTop);\ndiffuseColor.rgb=mix(diffuseColor.rgb,diffuseColor.rgb*acsTint,acsD.a*acsParams.w)*clamp(1.0+(acsD.r-0.5)*2.0*acsParams.x+(acsMacro-0.5)*0.22,0.0,2.0);')
      .replace('#include <roughnessmap_fragment>','#include <roughnessmap_fragment>\nroughnessFactor=mix(0.88,clamp(roughnessFactor+(acsD.g-0.5)*acsParams.y,0.03,1.0),acsTop);')
      .replace('#include <normal_fragment_maps>','#include <normal_fragment_maps>\nnormal=acsPerturb(-vViewPosition,normal,vec2(dFdx(acsD.b),dFdy(acsD.b))*acsParams.z,faceDirection);');
  };
  material.customProgramCacheKey=()=>'acs-detail-2';
}
// Economy tier: only a slab's or roof's plastered edge and ceiling (no texture).
function patchUnder(material,under){
  material.onBeforeCompile=shader=>{
    shader.uniforms.acsUnder={value:under};
    shader.vertexShader='varying vec3 vAcsWorld;\n'+shader.vertexShader.replace('#include <project_vertex>',DETAIL_VERTEX);
    shader.fragmentShader='uniform vec3 acsUnder;varying vec3 vAcsWorld;\n'+shader.fragmentShader.replace('#include <color_fragment>',
      '#include <color_fragment>\nvec3 acsC=cross(dFdx(vAcsWorld),dFdy(vAcsWorld));float acsTop=dot(acsC,acsC)>1e-24?smoothstep(0.35,0.6,normalize(acsC).y):1.0;\ndiffuseColor.rgb=mix(acsUnder,diffuseColor.rgb,acsTop);');
  };
  material.customProgramCacheKey=()=>'acs-under-1';
}
// Pool water: a sum of slow travelling waves, evaluated in world space on the
// horizontal face (no UVs, no normal map download); the sides stay flat.
function patchWater(material,uniforms){
  material.onBeforeCompile=shader=>{
    Object.assign(shader.uniforms,uniforms);
    shader.vertexShader='varying vec3 vAcsWorld;\n'+shader.vertexShader.replace('#include <project_vertex>',DETAIL_VERTEX);
    shader.fragmentShader=`uniform float acsTime;uniform float acsWaveScale;${PERTURB}
vec2 acsWave(vec2 p,vec2 d,float k,float s,float a){float ph=dot(p,d)*k+acsTime*s;return d*(a*k*cos(ph));}
`+shader.fragmentShader.replace('#include <normal_fragment_maps>',`#include <normal_fragment_maps>
{
  vec3 nW=acsSafeNormal(cross(dFdx(vAcsWorld),dFdy(vAcsWorld)),vec3(0.0));
  if(abs(nW.y)>0.6){
    vec2 p=vAcsWorld.xz,g=vec2(0.0);
    g+=acsWave(p,normalize(vec2(1.0,0.35)),2.1,1.3,0.020);g+=acsWave(p,normalize(vec2(-0.45,1.0)),3.3,1.7,0.012);
    g+=acsWave(p,normalize(vec2(0.8,-0.7)),5.9,2.3,0.006);g+=acsWave(p,normalize(vec2(-1.0,-0.2)),9.7,3.1,0.003);
    g+=acsWave(p,normalize(vec2(0.2,1.0)),15.0,4.2,0.0015);
    vec3 w=normalize(vec3(-g.x*acsWaveScale,1.0,-g.y*acsWaveScale));
    normal=normalize((viewMatrix*vec4(w,0.0)).xyz);
  }
}`);
  };
  material.customProgramCacheKey=()=>'acs-water-1';
}

// Window glass: the reflection grows toward grazing angles (Fresnel), as real
// glazing turns from see-through head-on to a mirror of the sky along a facade.
function patchGlass(material){
  material.onBeforeCompile=shader=>{
    shader.fragmentShader=shader.fragmentShader.replace('#include <opaque_fragment>',`#include <opaque_fragment>
{
  float acsF=pow(1.0-saturate(abs(dot(normalize(normal),normalize(vViewPosition)))),5.0);
  gl_FragColor.a=clamp(gl_FragColor.a+(1.0-gl_FragColor.a)*acsF*1.2,0.0,0.96);
}`);
  };
  material.customProgramCacheKey=()=>'acs-glass-1';
}

// ------------------------------------------------------------ the look ----
// Registers meshes with a surface kind and swaps their material for a realistic
// variant, reversibly. Variants are shared per (kind, source material, colour policy).
// Groups let a viewer switch walls, floors or everything separately.
export function createLook({tier=TIERS.medium,maxAnisotropy=4}={}){
  const textures=new Map(),variants=new Map(),parts=new Map(),groups=new Map(),water=[];
  const time={value:0},waveScale={value:1};
  function detailTexture(pattern){
    if(!textures.has(pattern)){
      const size=tier.detail||256,texture=new THREE.DataTexture(detailPixels(pattern,size),size,size);
      texture.wrapS=texture.wrapT=THREE.RepeatWrapping;texture.magFilter=THREE.LinearFilter;texture.minFilter=THREE.LinearMipmapLinearFilter;
      texture.generateMipmaps=true;texture.anisotropy=Math.min(8,maxAnisotropy);texture.colorSpace=THREE.NoColorSpace;texture.needsUpdate=true;
      textures.set(pattern,texture);
    }
    return textures.get(pattern);
  }
  function variant(kind,source,keepColor){
    const preset=PBR_PRESETS[kind],key=kind+'|'+(source?.uuid||'-')+'|'+(keepColor?1:0);
    if(!preset)return source;
    if(variants.has(key))return variants.get(key);
    // The economy tier keeps the colours and the light, not the shader work.
    const plain=!(tier.detail>0),glass=/^glass/.test(kind),physical=!plain&&(glass||preset.water);
    const material=physical?new THREE.MeshPhysicalMaterial():new THREE.MeshStandardMaterial();
    material.name='acs-realism:'+kind;
    material.color.set(keepColor&&source?.color?source.color:preset.color);
    material.roughness=preset.roughness;material.metalness=preset.metalness;material.envMapIntensity=preset.env??1;
    if(source){
      for(const k of ['side','vertexColors','flatShading','clippingPlanes','clipShadows','alphaTest','alphaMap','polygonOffset','polygonOffsetFactor','polygonOffsetUnits'])if(source[k]!==undefined)material[k]=source[k];
      if(keepColor&&source.transparent){material.transparent=true;material.opacity=source.opacity;material.depthWrite=source.depthWrite;}
      if(keepColor&&source.map)material.map=source.map;
    }
    if(preset.opacity!=null){material.transparent=true;material.opacity=preset.opacity;material.depthWrite=false;}
    if(preset.emissive){material.emissive.set(preset.emissive);material.emissiveIntensity=preset.glow??1;}
    if(glass){material.side=THREE.DoubleSide;if(physical){material.specularIntensity=1;material.ior=1.5;patchGlass(material);}}
    if(plain){if(preset.under)patchUnder(material,new THREE.Color(preset.under));}
    else if(preset.water){material.clearcoat=.6;material.clearcoatRoughness=.06;patchWater(material,{acsTime:time,acsWaveScale:waveScale});}
    else if(preset.pattern){
      // The tint is a colour ratio, so it also shifts a kept (designer) colour.
      const base=new THREE.Color(preset.color),t=new THREE.Color(preset.tint);
      const tint=new THREE.Color(t.r/Math.max(base.r,1e-3),t.g/Math.max(base.g,1e-3),t.b/Math.max(base.b,1e-3));
      const under=preset.under?new THREE.Color(preset.under):null;
      patchDetail(material,{acsDetail:{value:detailTexture(preset.pattern)},acsScale:{value:preset.scale},acsTint:{value:tint},
        acsUnder:{value:under?new THREE.Vector4(under.r,under.g,under.b,1):new THREE.Vector4(0,0,0,0)},
        acsParams:{value:new THREE.Vector4(preset.albedo??.2,preset.roughVar??.2,(preset.bump??.3)*.02,keepColor?Math.min(.35,preset.tintMix??.5):preset.tintMix??.5)}});
    }
    material.userData.acsAssumedFinish=true;material.userData.acsRealism=kind;if(kind==='foliage')material.userData.acsSkyKeep=.85;
    variants.set(key,material);return material;
  }
  const look={
    tier,kinds:{},
    // kind: a PBR_PRESETS key or null (left as delivered). Returns whether it is realistic.
    assign(mesh,kind,{group='other',keepColor=false}={}){
      if(!mesh?.isMesh||!PBR_PRESETS[kind])return false;
      const source=Array.isArray(mesh.material)?null:mesh.material;if(!source)return false;
      const prior=parts.get(mesh);
      const part=prior||{mesh,source,castShadow:mesh.castShadow,on:false};
      part.kind=kind;part.keepColor=keepColor;part.group=group;parts.set(mesh,part);
      if(!groups.has(group))groups.set(group,true);
      look.kinds[kind]=(look.kinds[kind]||0)+(prior?0:1);
      if(PBR_PRESETS[kind].water&&!water.includes(mesh))water.push(mesh);
      if(part.on||groups.get(group))apply(part,true);
      return true;
    },
    kindOf(mesh){return parts.get(mesh)?.kind||null;},
    setGroup(group,on){groups.set(group,on);for(const part of parts.values())if(part.group===group)apply(part,on);},
    groupOn(group){return groups.get(group)!==false;},
    get count(){return parts.size;},
    get hasWater(){return water.some(mesh=>parts.get(mesh)?.on&&mesh.visible!==false);},
    waterMeshes(){return water.filter(mesh=>parts.get(mesh)?.on);},
    tick(now){time.value=(now||0)/1000;},
    setWaveScale(value){waveScale.value=value;},
    sourceOf(mesh){return parts.get(mesh)?.source||mesh.material;},
    // Run fn with every registered mesh on its delivered material (AR export, preview).
    withSource(fn){const on=[...parts.values()].filter(part=>part.on);on.forEach(part=>apply(part,false));try{return fn();}finally{on.forEach(part=>apply(part,true));}},
    dispose(){for(const part of parts.values())apply(part,false);variants.forEach(material=>material.dispose());textures.forEach(texture=>texture.dispose());variants.clear();textures.clear();parts.clear();},
  };
  function apply(part,on){
    const {mesh}=part;
    if(on){
      mesh.material=variant(part.kind,part.source,part.keepColor);
      // Glass and water let the sun through; everything else keeps its shadow.
      mesh.castShadow=/^glass/.test(part.kind)||part.kind==='water'?false:part.castShadow;
    }else{mesh.material=part.source;mesh.castShadow=part.castShadow;}
    part.on=on;
  }
  return look;
}

// ---------------------------------------------------- classification ----
// Designer model (model.glb): a surface kind from the names a part carries
// (material, mesh, then its parents) and, failing that, its colour and shape.
const RULES=[
  // Trees, palms and shrubs before any site word: «SITE_trees» is planting, not ground.
  ['bark',/(?:^|[^a-z])(?:trunk|stem|bark)|جذع/],
  ['foliage',/(?:^|[^a-z])(?:tree|palm|shrub|bush|hedge|foliage|frond|leaf|leaves|vegetation|flower|plant(?!er|[_\s-]?room))|شجر|أشجار|نخل|نخيل|شجير|نبات|زهور/],
  ['coping',/coping|pool[_\s-]?(edge|wall|tile|border|surround)|حافة المسبح/],
  ['wood_deck',/pool[_\s-]?deck|deck|terrace|decking|سطح المسبح|تراس|جلسة خارجية|خشب خارجي/],
  ['water',/pool|swim|water|jacuzzi|fountain|مسبح|ماء|نافورة/],
  ['glass_tinted',/glass|glaz|window|curtain|skylight|زجاج|نافذ|شباك/],
  ['aluminum',/sectional|roller|shutter|overhead|frame|mullion|louver|louvre|الألمنيوم|ألمنيوم/],
  ['steel_painted',/gate|fence|rail|guard|balustrade|grille|grill|canopy|shade|pergola|بوابة|سياج|درابزين|مظلة/],
  ['wood',/door|باب/],
  ['plaster',/parapet|دروة|boundary|compound|perimeter|سور/],
  ['metal_cladding',/cold|insulat|sandwich|cladding|panel|corrugat|steel[_\s-]?wall|metal[_\s-]?wall/],
  ['stone',/stone|plinth|base[_\s-]?course|حجر|رخام|marble|granite/],
  ['painted_wall',/wall[_\s-]?int|int[_\s-]?wall|interior|partition|^l\d+[_\s-]int$|_int$|داخلي/],
  ['plaster',/wall|ext|facade|façade|elevation|envelope|جدار|واجهة/],
  ['roof_membrane',/roof|سقف|سطح|^rf$|^rf[_\s-]/],
  ['stair',/stair|step|درج|سلم/],
  ['concrete_polished',/slab|floor|بلاطة|أرضية|ceiling/],
  ['grass',/grass|lawn|garden|green|turf|planter|bed|حديقة|عشب|زرع|نجيل/],
  ['asphalt',/asphalt|road|street|parking|car[_\s-]?park|driveway|شارع|طريق|أسفلت|موقف/],
  ['paving',/paving|pav|path|walk|court|plaza|patio|sidewalk|kerb|curb|ممر|رصيف|رصف|فناء|بلاط خارجي/],
  ['sand',/ground|site|plot|land|terrain|soil|sand|earth|gravel|أرض|موقع|رمل|تربة|حصى/],
  ['rack_steel',/rack|shelf|shelving|رف/],
  ['steel_structural',/beam|column|truss|crane|structure|steel|عمود|كمرة/],
  ['wood',/pallet|wood|timber|خشب/],
  ['carton',/goods|carton|box|cargo|بضاع/],
  ['concrete_exposed',/dock|ramp|leveller|leveler|concrete|خرسان|منصة/],
  ['keep',/furn|sofa|bed|table|chair|desk|cabinet|kitchen|wc|toilet|sink|carpet|rug|counter|bath|أثاث|car|truck|forklift|tree|plant|palm|shrub|leaf|شجر|نخل|stall|line|mark|sign|light|lamp|mep|duct|pipe|cam/],
];
// Colour kinds stay as the designer painted them; finishes take a realistic colour
// unless the designer chose a clearly coloured (non-grey) finish.
const KEEP_COLOR=new Set(['rack_steel','steel_structural','carton','wood','steel_painted','aluminum']);
// A designer's tree keeps its own green or brown; a beige or grey one gets the planting's.
function plantColour(kind,color){
  if(!color)return false;const {h,s,l}=hsl(color);
  return kind==='foliage'?s>.15&&h>.13&&h<.47&&l>.08&&l<.75:s>.12&&h<.14&&l<.6;
}
export function hsl(color){const out={};new THREE.Color(color).getHSL(out,THREE.SRGBColorSpace);return out;}
export function classifyDesignerPart(names,{color=null,vertexColors=false,flat=false,industrial=false,visualAppearance=null}={}){
  // The designer kit's optional, explicit GLB material extras. Keep declared
  // appearance colours instead of replacing them with generic realism defaults.
  const material=String(names?.[0]||'');
  const appearance=visualAppearance?.acs_visual_only===true?visualAppearance.acs_facade_appearance:null;
  const primary={stone_light:'stone',stone_beige:'stone',plaster_white:'plaster',panel_gray:'metal_cladding'};
  const glass={clear:'glass_clear',tinted:'glass_tinted'};
  const declared=material==='facade_wall'&&Object.hasOwn(primary,appearance)?primary[appearance]:
    material==='facade_glass'&&Object.hasOwn(glass,appearance)?glass[appearance]:null;
  if(declared)return {kind:declared,keepColor:true,reason:'declared visual appearance'};
  let kind=null;
  for(const name of names){
    const text=String(name||'').toLowerCase();if(!text)continue;
    const rule=RULES.find(([,pattern])=>pattern.test(text));
    if(rule){kind=rule[0];break;}
  }
  if(kind==='keep')return {kind:null,keepColor:true,reason:'name'};
  if(kind==='stair')kind=industrial?'concrete_exposed':'stone';
  if(kind==='roof_membrane')kind=industrial?'metal_cladding':'roof_tiles';
  if(kind==='plaster'&&industrial&&!names.some(name=>/parapet|دروة|boundary|compound|perimeter|سور/i.test(String(name||''))))kind='metal_cladding';
  if(!kind&&color){
    // No telling name: a clearly blue flat part is water, a green one a lawn.
    const {h,s,l}=hsl(color);
    if(flat&&s>.25&&h>.47&&h<.62&&l>.35)kind='water';
    else if(flat&&s>.18&&h>.2&&h<.42)kind='grass';
  }
  if(!kind)return vertexColors?{kind:'plaster',keepColor:true,reason:'vertex colours'}:{kind:null,keepColor:true,reason:'unknown'};
  if(kind==='foliage'||kind==='bark')return {kind,keepColor:vertexColors||plantColour(kind,color),reason:'name'};
  let keepColor=KEEP_COLOR.has(kind)||vertexColors;
  if(!keepColor&&color&&['plaster','painted_wall','stone','metal_cladding'].includes(kind)){const {s}=hsl(color);keepColor=s>=.22;}
  return {kind,keepColor,reason:'name'};
}
// Approved artifact: the compiler's material name (acs_pbr engineering map) and
// node identity. Owner-chosen colours ('wall@#hex') are kept; only the realism
// detail is added to them.
export function classifyApprovedPart({kind,level,roofLevel=false,material='',finish=null,industrial=false}){
  const [base,tint]=String(material||'').split('@');
  const keepColor=Boolean(tint);
  if(kind==='SITE'){
    if(base==='floor')return {kind:'sand',keepColor:false,group:'site'};
    const site=SITE_MATERIAL_MAP[base];return site?{kind:site,keepColor:false,group:'site'}:null;
  }
  if(kind==='WALL'&&base==='wall'){
    if(finish==='industrial_cladding')return {kind:'metal_cladding',keepColor:false,group:'walls'};
    if(finish==='plaster')return {kind:'plaster',keepColor:false,group:'walls'};
    return {kind:roofLevel?'plaster':'painted_wall',keepColor:true,group:'walls'};
  }
  if(kind==='FLOOR'&&base==='floor')return {kind:roofLevel?'roof_tiles':'concrete_polished',keepColor,group:'floors'};
  if(kind==='ROOF')return {kind:'roof_membrane',keepColor,group:'other'};
  if(base==='window')return {kind:'glass_tinted',keepColor:false,group:'other'};
  if(base==='door_glass')return {kind:'glass_clear',keepColor:false,group:'other'};
  if(base==='door'||base==='dockdoor')return {kind:ENGINEERING_MATERIAL_MAP[base],keepColor,group:'other'};
  if(['FURN','OBJ','SAFETY'].includes(kind)&&ENGINEERING_MATERIAL_MAP[base])return {kind:ENGINEERING_MATERIAL_MAP[base],keepColor:true,group:'other'};
  // The compiler's trees and potted plants: their leaves (its own green kept).
  if(base==='leaf')return {kind:'foliage',keepColor:true,group:'other'};
  if(base==='ceiling')return {kind:'plaster',keepColor,group:'other'};
  // A ceiling light point: a white, lit fitting (its yellow marker read as an olive block inside).
  if(kind==='LIGHT'&&base==='light')return {kind:'light_fixture',keepColor:false,group:'other'};
  return null;
}

// -------------------------------------------------------------- landscape ----
// Presentation-only planting and site dressing, as in an architectural render:
// palms, shrubs and ground cover in the gardens the site states, a sand ground
// with soft variation, a low wall on the plot line (only where the site states
// its gates) and soft contact shadows under objects. Planting is deterministic per
// garden (seeded by its id), its density follows the area, and it keeps off paths,
// paving, decks, pools, the building and the wall. Instanced and low-poly (a few
// draws in all), it is never part of the model, its counts, its hash or an export.
export const LANDSCAPE_VERSION='acs-landscape/1';
export function seedOf(text){let h=2166136261;for(const ch of String(text)){h^=ch.codePointAt(0);h=Math.imul(h,16777619);}return h>>>0;}
export function seededRandom(seed){let a=(seed>>>0)||1;return()=>{a=a+0x6D2B79F5|0;let t=Math.imul(a^a>>>15,1|a);t=t+Math.imul(t^t>>>7,61|t)^t;return ((t^t>>>14)>>>0)/4294967296;};}
export const PLANTING_LIMITS={palms:160,trees:400,shrubs:1800,cover:7000};
// garden: {id, rect:[x0,z0,x1,z1] (its extent in plan), y (its top), inside(x,z)
// (optional: the planted area when it is not the whole rect), trees (optional: the
// number of trees the site states for it)}; free(x,z,margin): false where a plant
// of that reach would touch something kept clear.
export function plantGarden(garden,free=()=>true){
  const [x0,z0,x1,z1]=garden.rect,w=x1-x0,d=z1-z0,y=garden.y,out={palms:[],trees:[],shrubs:[],cover:[]};
  if(!(w>.3&&d>.3)||!Number.isFinite(y))return out;
  // A very large lawn is planted on a coarser grid (bounded work, same look from afar).
  const rnd=seededRandom(seedOf(garden.id)),area=w*d,k=Math.max(1,Math.sqrt(area/1500));
  const within=garden.inside||((x,z)=>x>=x0&&x<=x1&&z>=z0&&z<=z1);
  // A plant of reach e fits when its footprint stays on the garden.
  const fits=(x,z,e)=>within(x,z)&&within(x-e,z-e)&&within(x+e,z-e)&&within(x-e,z+e)&&within(x+e,z+e);
  const edge=(x,z)=>Math.min(x-x0,x1-x,z-z0,z1-z);
  const grid=(cell,each)=>{const nx=Math.max(1,Math.round(w/cell)),nz=Math.max(1,Math.round(d/cell));
    for(let i=0;i<nx;i++)for(let j=0;j<nz;j++){const jx=rnd(),jz=rnd(),r=rnd();each(x0+(i+.25+jx*.5)*w/nx,z0+(j+.25+jz*.5)*d/nz,r);}};
  // Trees the site states for this bed: exactly that many, in even rows across it.
  const stated=Number.isInteger(garden.trees)&&garden.trees>0?Math.min(garden.trees,200):0;
  if(stated){
    const cols=Math.max(1,Math.min(stated,Math.round(Math.sqrt(stated*w/d)))),rows=Math.ceil(stated/cols),cw=w/cols,cd=d/rows;
    const crown=Math.min(2.2,Math.max(.45,Math.min(cw,cd)*.42));
    for(let n=0;n<stated;n++){
      const i=n%cols,j=Math.floor(n/cols),jx=rnd(),jz=rnd(),size=rnd(),turn=rnd()*Math.PI*2,tint=rnd();
      out.trees.push({x:x0+(i+.5)*cw+(jx-.5)*cw*.2,z:z0+(j+.5)*cd+(jz-.5)*cd*.2,y,crown:crown*(.85+.3*size),height:crown*1.6+1.4+size*.8,turn,tint});
    }
  }
  // Palms: about one per 18 m², in beds at least 1.6 m across and 5 m² large
  // (none where the site states the bed's trees).
  if(!stated&&Math.min(w,d)>=1.6&&area>=5)grid(4.2*k,(x,z,r)=>{
    const height=4.2+rnd()*2.6,turn=rnd()*Math.PI*2,lean=(rnd()-.5)*.14,leanTurn=rnd()*Math.PI*2,scale=.85+rnd()*.3,tint=rnd();
    if(r>.88||!fits(x,z,.5)||!free(x,z,1.1))return;
    out.palms.push({x,z,y,height,turn,lean,leanTurn,scale,tint});
  });
  // Shrubs: dense along the garden's edges, sparse inside, clear of the trunks.
  grid(1.25*k,(x,z,r)=>{
    const size=.35+rnd()*.5,squash=.6+rnd()*.35,turn=rnd()*Math.PI*2,tint=rnd();
    if(r>(edge(x,z)<1.1?.8:.32)||!fits(x,z,Math.min(.25,size*.5))||!free(x,z,size*.75+.1))return;
    if(out.palms.some(p=>Math.hypot(p.x-x,p.z-z)<.6)||out.trees.some(t=>Math.hypot(t.x-x,t.z-z)<.5))return;
    out.shrubs.push({x,z,y,size,squash,turn,tint});
  });
  // Ground cover: small tufts all over.
  grid(.55*k,(x,z,r)=>{
    const size=.12+rnd()*.16,turn=rnd()*Math.PI*2,tint=rnd();
    if(r>.72||!fits(x,z,.06)||!free(x,z,.08))return;
    out.cover.push({x,z,y,size,turn,tint});
  });
  return out;
}
// Every garden of a site, in a fixed order, within the limits.
export function plantSite(gardens,free=()=>true,limits=PLANTING_LIMITS){
  const out={palms:[],trees:[],shrubs:[],cover:[]};
  for(const garden of [...gardens].sort((a,b)=>String(a.id).localeCompare(String(b.id)))){
    const plants=plantGarden(garden,free);
    for(const key of Object.keys(out))out[key].push(...plants[key].slice(0,Math.max(0,(limits[key]??Infinity)-out[key].length)));
  }
  return out;
}
// The plot line as a low wall, open at each stated gate: [x0,z0,x1,z1] boxes in
// plan, inside the plot. gates: [{edge:'N'|'S'|'W'|'E', from, to}] along the edge
// (x for N/S, z for W/E); N is the plot's min z. No gate: no wall (the site says
// nothing about how it is entered, so a closed wall would mislead).
export function boundaryWall(plot,gates,{thickness=.2}={}){
  const [x0,z0,x1,z1]=plot,t=thickness;
  if(!(x1-x0>2*t&&z1-z0>2*t)||!gates?.length)return [];
  const runs={N:[x0,x1],S:[x0,x1],W:[z0+t,z1-t],E:[z0+t,z1-t]},out=[];
  for(const [edge,[a,b]] of Object.entries(runs)){
    const cuts=gates.filter(g=>g.edge===edge).map(g=>[Math.max(a,Math.min(g.from,g.to)),Math.min(b,Math.max(g.from,g.to))]).filter(([p,q])=>q>p).sort((p,q)=>p[0]-q[0]);
    let at=a;
    const piece=(p,q)=>{if(q-p<.05)return;out.push(edge==='N'?[p,z0,q,z0+t]:edge==='S'?[p,z1-t,q,z1]:edge==='W'?[x0,p,x0+t,q]:[x1-t,p,x1,q]);};
    for(const [p,q] of cuts){piece(at,p);at=Math.max(at,q);}
    piece(at,b);
  }
  return out;
}
// The nearest plot edge of a box in plan, and its span along that edge.
export function gateOnPlot(plot,box){
  const [x0,z0,x1,z1]=plot,cx=(box[0]+box[2])/2,cz=(box[1]+box[3])/2;
  const edges=[['N',Math.abs(cz-z0)],['S',Math.abs(cz-z1)],['W',Math.abs(cx-x0)],['E',Math.abs(cx-x1)]].sort((a,b)=>a[1]-b[1]);
  const edge=edges[0][0];
  return edge==='N'||edge==='S'?{edge,from:box[0],to:box[2]}:{edge,from:box[1],to:box[3]};
}

// Low-poly plant shapes, built once (non-indexed: faceted like an architect's model).
function palmCrownGeometry(){
  const positions=[];
  const frond=(angle,length,rise,droop,width)=>{
    const S=6,dx=Math.cos(angle),dz=Math.sin(angle),px=-dz,pz=dx,rows=[];
    for(let k=0;k<=S;k++){
      const t=k/S,r=length*t,h=rise*t-droop*t*t,half=width*Math.sin(Math.PI*Math.min(1,t*1.12+.02))*(1-.3*t)+.015;
      const cx=dx*r,cz=dz*r;
      rows.push([[cx+px*half,h-half*.15,cz+pz*half],[cx,h+half*.32,cz],[cx-px*half,h-half*.15,cz-pz*half]]);
    }
    for(let k=0;k<S;k++){const [a0,b0,c0]=rows[k],[a1,b1,c1]=rows[k+1];positions.push(...a0,...b0,...a1,...b0,...b1,...a1,...b0,...c0,...b1,...c0,...c1,...b1);}
  };
  for(let i=0;i<11;i++)frond(i*2*Math.PI/11+.21*Math.sin(i*1.7),2.35+.25*Math.sin(i*2.3),.62,1.35,.42);
  for(let i=0;i<5;i++)frond(i*2*Math.PI/5+.6,1.35,1.05,.55,.26);
  const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(positions,3));geometry.computeVertexNormals();
  return geometry;
}
function lumpGeometry(detail,seed,lift){
  const geometry=new THREE.IcosahedronGeometry(1,detail),position=geometry.attributes.position,v=new THREE.Vector3();
  for(let i=0;i<position.count;i++){
    v.fromBufferAttribute(position,i);
    const k=1+.24*(hashInt(Math.round(v.x*1000),Math.round(v.y*1000)*7+Math.round(v.z*1000),seed)-.5);
    position.setXYZ(i,v.x*k,v.y*k+lift,v.z*k);
  }
  geometry.computeVertexNormals();return geometry;
}
// A soft dark disc for contact shadows (alpha only, generated: no image download).
function contactTexture(size=64){
  const data=new Uint8Array(size*size*4);
  for(let y=0;y<size;y++)for(let x=0;x<size;x++){
    const r=Math.hypot((x+.5)/size*2-1,(y+.5)/size*2-1),a=Math.round(255*Math.pow(Math.max(0,1-r),1.8));
    const o=(y*size+x)*4;data[o]=data[o+1]=data[o+2]=a;data[o+3]=255;
  }
  const texture=new THREE.DataTexture(data,size,size);texture.magFilter=texture.minFilter=THREE.LinearFilter;texture.needsUpdate=true;return texture;
}
// Soft contact shadows: one instanced draw of dark discs, [x,y,z,sx,sz] each.
export function contactShadows(spots,{opacity=.42,clippingPlanes=null}={}){
  const texture=contactTexture(),material=new THREE.MeshBasicMaterial({color:0x000000,alphaMap:texture,transparent:true,opacity,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-2,polygonOffsetUnits:-2,toneMapped:false});
  if(clippingPlanes)material.clippingPlanes=clippingPlanes;
  const geometry=new THREE.PlaneGeometry(1,1).rotateX(-Math.PI/2),mesh=new THREE.InstancedMesh(geometry,material,Math.max(1,spots.length));
  const m=new THREE.Matrix4(),q=new THREE.Quaternion();
  spots.forEach(([x,y,z,sx,sz],i)=>mesh.setMatrixAt(i,m.compose(new THREE.Vector3(x,y,z),q,new THREE.Vector3(sx,1,sz))));
  mesh.count=spots.length;mesh.instanceMatrix.needsUpdate=true;mesh.frustumCulled=false;mesh.renderOrder=1;
  mesh.castShadow=false;mesh.receiveShadow=false;mesh.userData.presentationOnly=true;mesh.userData.acsContactShadow=true;
  mesh.userData.dispose=()=>{geometry.dispose();material.dispose();texture.dispose();};
  return mesh;
}
// The planting as instanced meshes in one presentation group. look: a createLook()
// (the plants then follow «خامات واقعية»); wall: [x0,z0,x1,z1] boxes with y0, height;
// overlays: [{kind, box:[x0,y0,z0,x1,y1,z1]}], flat or low site details (a planter's
// kerb and soil, pavers over a walk, a parking bay's asphalt), kind a surface preset
// or 'paint' (white road marking).
export function createLandscape({plants,wall=[],wallBase=0,wallHeight=1.2,overlays=[],look=null,group='site',clippingPlanes=null}){
  const root=new THREE.Group();root.name='acs-landscape';root.userData.presentationOnly=true;
  const owned=[],matrix=new THREE.Matrix4(),q=new THREE.Quaternion(),e=new THREE.Euler(),color=new THREE.Color();
  const make=(geometry,material,count,{cast=true}={})=>{
    if(clippingPlanes){material.clippingPlanes=clippingPlanes;material.clipShadows=true;}
    const mesh=new THREE.InstancedMesh(geometry,material,Math.max(1,count));mesh.count=count;
    mesh.castShadow=cast;mesh.receiveShadow=true;mesh.frustumCulled=false;mesh.userData.presentationOnly=true;owned.push(geometry,material);root.add(mesh);return mesh;
  };
  const tinted=(mesh,i,t,a,b)=>mesh.setColorAt(i,color.setRGB(a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t,a[2]+(b[2]-a[2])*t));
  const palms=plants.palms||[],trees=plants.trees||[],shrubs=plants.shrubs||[],cover=plants.cover||[];
  const trunkGeometry=new THREE.CylinderGeometry(.13,.21,1,7,4,true).translate(0,.5,0);
  const trunks=make(trunkGeometry,new THREE.MeshStandardMaterial({color:0x8a735a,roughness:.95,flatShading:true}),palms.length);
  const crowns=make(palmCrownGeometry(),new THREE.MeshStandardMaterial({color:0x8fbd5a,roughness:.72,side:THREE.DoubleSide,flatShading:true}),palms.length);
  palms.forEach((p,i)=>{
    e.set(Math.cos(p.leanTurn)*p.lean,p.turn,Math.sin(p.leanTurn)*p.lean,'YXZ');q.setFromEuler(e);
    trunks.setMatrixAt(i,matrix.compose(new THREE.Vector3(p.x,p.y,p.z),q,new THREE.Vector3(p.scale,p.height,p.scale)));
    const top=new THREE.Vector3(0,p.height,0).applyQuaternion(q).add(new THREE.Vector3(p.x,p.y,p.z));
    crowns.setMatrixAt(i,matrix.compose(top,q,new THREE.Vector3(p.scale,p.scale,p.scale)));
    tinted(crowns,i,p.tint,[.9,.95,.82],[1.16,1.1,.9]);
  });
  // Round-crowned trees (a planter's stated trees): a trunk and a lumpy crown.
  const treeTrunks=make(trunkGeometry.clone(),new THREE.MeshStandardMaterial({color:0x7a6450,roughness:.95,flatShading:true}),trees.length);
  const treeCrowns=make(lumpGeometry(1,13,0),new THREE.MeshStandardMaterial({color:0x5f8f3e,roughness:.85,flatShading:true}),trees.length);
  trees.forEach((t,i)=>{
    q.setFromAxisAngle(new THREE.Vector3(0,1,0),t.turn);const stem=t.height-t.crown*.6;
    treeTrunks.setMatrixAt(i,matrix.compose(new THREE.Vector3(t.x,t.y,t.z),q,new THREE.Vector3(.75+t.crown*.25,stem,.75+t.crown*.25)));
    treeCrowns.setMatrixAt(i,matrix.compose(new THREE.Vector3(t.x,t.y+stem+t.crown*.55,t.z),q,new THREE.Vector3(t.crown,t.crown*.82,t.crown)));
    tinted(treeCrowns,i,t.tint,[.86,.92,.8],[1.1,1.06,.88]);
  });
  const shrubMesh=make(lumpGeometry(1,5,.72),new THREE.MeshStandardMaterial({color:0x5f9442,roughness:.85,flatShading:true}),shrubs.length);
  shrubs.forEach((s,i)=>{q.setFromAxisAngle(new THREE.Vector3(0,1,0),s.turn);shrubMesh.setMatrixAt(i,matrix.compose(new THREE.Vector3(s.x,s.y,s.z),q,new THREE.Vector3(s.size,s.size*s.squash,s.size)));tinted(shrubMesh,i,s.tint,[.78,.86,.74],[1.1,1.06,.82]);});
  const coverMesh=make(lumpGeometry(0,9,.55),new THREE.MeshStandardMaterial({color:0x6f9a45,roughness:.9,flatShading:true}),cover.length,{cast:false});
  cover.forEach((c,i)=>{q.setFromAxisAngle(new THREE.Vector3(0,1,0),c.turn);coverMesh.setMatrixAt(i,matrix.compose(new THREE.Vector3(c.x,c.y,c.z),q,new THREE.Vector3(c.size,c.size*.7,c.size)));tinted(coverMesh,i,c.tint,[.8,.9,.7],[1.12,1.08,.84]);});
  let wallMesh=null;
  if(wall.length){
    wallMesh=make(new THREE.BoxGeometry(1,1,1),new THREE.MeshStandardMaterial({color:0xe2dacb,roughness:.85}),wall.length);
    wall.forEach(([x0,z0,x1,z1],i)=>wallMesh.setMatrixAt(i,matrix.compose(new THREE.Vector3((x0+x1)/2,wallBase+wallHeight/2,(z0+z1)/2),new THREE.Quaternion(),new THREE.Vector3(x1-x0,wallHeight,z1-z0))));
  }
  // Site details, one draw per surface.
  const byKind=new Map();for(const row of overlays){if(!byKind.has(row.kind))byKind.set(row.kind,[]);byKind.get(row.kind).push(row.box);}
  const details=[];
  for(const [kind,boxes] of byKind){
    const paint=kind==='paint',mesh=make(new THREE.BoxGeometry(1,1,1),new THREE.MeshStandardMaterial({color:paint?0xf4f3ee:0x999999,roughness:paint?.55:.9}),boxes.length,{cast:boxes.some(b=>b[4]-b[1]>.05)});
    boxes.forEach(([x0,y0,z0,x1,y1,z1],i)=>mesh.setMatrixAt(i,matrix.compose(new THREE.Vector3((x0+x1)/2,(y0+y1)/2,(z0+z1)/2),new THREE.Quaternion(),new THREE.Vector3(x1-x0,y1-y0,z1-z0))));
    details.push([mesh,kind]);
  }
  for(const mesh of root.children){mesh.instanceMatrix.needsUpdate=true;if(mesh.instanceColor)mesh.instanceColor.needsUpdate=true;}
  if(look){
    const assign=(mesh,kind,keepColor=false)=>{if(mesh&&mesh.count>0)look.assign(mesh,kind,{group,keepColor});};
    assign(trunks,'bark');assign(crowns,'foliage',true);assign(shrubMesh,'foliage',true);assign(coverMesh,'foliage',true);
    assign(wallMesh,'plaster');assign(treeTrunks,'bark');assign(treeCrowns,'foliage',true);
    for(const [mesh,kind] of details)if(kind!=='paint'&&PBR_PRESETS[kind])assign(mesh,kind);
  }
  // Contact shadows under the plants (the trunk's under its crown).
  const blobs=contactShadows([...palms.map(p=>[p.x,p.y+.006,p.z,2.6*p.scale,2.6*p.scale]),...trees.map(t=>[t.x,t.y+.006,t.z,t.crown*2.6,t.crown*2.6]),...shrubs.map(s=>[s.x,s.y+.006,s.z,s.size*2.6,s.size*2.6])],{opacity:.36,clippingPlanes});
  if(palms.length||trees.length||shrubs.length)root.add(blobs);
  // Empty instanced meshes draw nothing and are left out.
  for(const mesh of [...root.children])if(mesh.isInstancedMesh&&mesh.count===0&&mesh!==blobs)root.remove(mesh);
  return {group:root,blobs,wall:wallMesh,counts:{palms:palms.length,trees:trees.length,shrubs:shrubs.length,cover:cover.length,wallSegments:wall.length,overlays:overlays.length},
    dispose(){owned.forEach(item=>item.dispose());blobs.userData.dispose();}};
}
// The desert around the plot: a disc in the circle's plane (rotate it to lie flat,
// as a CircleGeometry), finer near the middle, with soft vertex-colour variation:
// broad paler and darker drifts and a little grain, never a pattern.
export function sandGeometry(radius,{centre=[0,0],segments=96,rings=30,seed=17}={}){
  const positions=[],colors=[],normals=[],uvs=[],index=[];
  const tone=(x,z)=>{const broad=valueNoise(x/38,z/38,1e6,1e6,seed),mid=valueNoise(x/9,z/9,1e6,1e6,seed+1),fine=valueNoise(x/2.2,z/2.2,1e6,1e6,seed+2);
    return 1+(broad-.5)*.16+(mid-.5)*.07+(fine-.5)*.03;};
  const push=(x,y)=>{const wx=centre[0]+x,wz=centre[1]-y,k=tone(wx,wz);positions.push(x,y,0);normals.push(0,0,1);uvs.push(x/radius*.5+.5,y/radius*.5+.5);colors.push(k,k*.995,k*.985);};
  push(0,0);
  for(let r=1;r<=rings;r++){const rr=radius*Math.pow(r/rings,2.2);for(let s=0;s<segments;s++){const a=s/segments*Math.PI*2;push(Math.cos(a)*rr,Math.sin(a)*rr);}}
  for(let s=0;s<segments;s++)index.push(0,1+s,1+(s+1)%segments);
  for(let r=1;r<rings;r++)for(let s=0;s<segments;s++){
    const a=1+(r-1)*segments+s,b=1+(r-1)*segments+(s+1)%segments,c=1+r*segments+s,d=1+r*segments+(s+1)%segments;
    index.push(a,c,b,b,c,d);
  }
  const geometry=new THREE.BufferGeometry();geometry.setIndex(index);
  geometry.setAttribute('position',new THREE.Float32BufferAttribute(positions,3));geometry.setAttribute('normal',new THREE.Float32BufferAttribute(normals,3));
  geometry.setAttribute('uv',new THREE.Float32BufferAttribute(uvs,2));geometry.setAttribute('color',new THREE.Float32BufferAttribute(colors,3));
  return geometry;
}

// --------------------------------------------------------------- AO pass ----
// Ground-truth AO (three's GTAOPass) for settled frames on capable devices only.
// Loaded on demand; any failure leaves the plain renderer in place.
export async function createAmbientOcclusion(renderer,scene,camera,{clippingPlanes=null,transparent=()=>false,focus=()=>0}={}){
  const [{EffectComposer},{RenderPass},{GTAOPass},{OutputPass}]=await Promise.all([
    import('three/addons/postprocessing/EffectComposer.js'),import('three/addons/postprocessing/RenderPass.js'),
    import('three/addons/postprocessing/GTAOPass.js'),import('three/addons/postprocessing/OutputPass.js')]);
  const size=renderer.getDrawingBufferSize(new THREE.Vector2());
  const target=new THREE.WebGLRenderTarget(Math.max(1,size.x),Math.max(1,size.y),{type:THREE.HalfFloatType,samples:Math.min(4,renderer.capabilities.maxSamples||0)});
  const composer=new EffectComposer(renderer,target);composer.addPass(new RenderPass(scene,camera));
  const gtao=new GTAOPass(scene,camera,Math.max(1,size.x),Math.max(1,size.y));
  gtao.output=GTAOPass.OUTPUT.Default;gtao.blendIntensity=.9;
  gtao.updateGtaoMaterial({radius:.9,distanceExponent:1.4,thickness:1.2,scale:1,samples:12,distanceFallOff:1,screenSpaceRadius:false});
  gtao.updatePdMaterial({lumaPhi:10,depthPhi:2,normalPhi:3,radius:6,rings:2,samples:12});
  // Face normals from screen derivatives: a designer model often carries no normals.
  gtao.normalMaterial.flatShading=true;gtao.normalMaterial.needsUpdate=true;
  if(clippingPlanes)gtao.normalMaterial.clippingPlanes=clippingPlanes;
  // Glass and water do not occlude; neither does a hidden part.
  const hide=gtao.overrideVisibility.bind(gtao);
  gtao.overrideVisibility=()=>{hide();scene.traverse(object=>{if(object.isMesh&&object.visible&&transparent(object))object.visible=false;});};
  composer.addPass(gtao);composer.addPass(new OutputPass());
  let width=size.x,height=size.y,ratio=renderer.getPixelRatio();
  return {
    // toTexture: the finished (tone-mapped) frame stays in the composer's buffer
    // and is returned, for the idle refinement to fade in from.
    render(toTexture=false){
      const now=renderer.getDrawingBufferSize(new THREE.Vector2());
      if(now.x!==width||now.y!==height||renderer.getPixelRatio()!==ratio){ratio=renderer.getPixelRatio();composer.setPixelRatio(ratio);const css=renderer.getSize(new THREE.Vector2());composer.setSize(css.x,css.y);width=now.x;height=now.y;}
      // Depth precision: a far camera gets a near plane that scales with its
      // distance, so the AO does not read depth noise as occlusion.
      const near=camera.near,wanted=Math.max(near,focus()*.004);
      if(wanted!==near){camera.near=wanted;camera.updateProjectionMatrix();}
      try{composer.renderToScreen=!toTexture;composer.render();}
      finally{composer.renderToScreen=true;renderer.setRenderTarget(null);if(wanted!==near){camera.near=near;camera.updateProjectionMatrix();}}
      return toTexture?composer.readBuffer.texture:null;
    },
    dispose(){gtao.dispose();composer.dispose();target.dispose();},
  };
}

// ------------------------------------------------------ accumulation ----
// Progressive accumulation of the current camera into a half-float image, shared
// by «لقطة عالية الجودة» (a still saved as a PNG) and the idle refinement of the
// live view. Each sample jitters the camera by a sub-pixel (anti-aliasing), the sun
// across its disc (soft shadows) and adds one shadowed light from a random sky
// direction in place of part of the unshadowed sky light, so courtyards, eaves
// and rooms darken where the sky cannot reach them (sky occlusion).
const QUAD_VERTEX='varying vec2 vUv;void main(){vUv=uv;gl_Position=vec4(position.xy,0.0,1.0);}';
const ACES=`vec3 acsRRT(vec3 v){vec3 a=v*(v+0.0245786)-0.000090537;vec3 b=v*(0.983729*v+0.4329510)+0.238081;return a/b;}
vec3 acsACES(vec3 c){const mat3 i=mat3(vec3(0.59719,0.07600,0.02840),vec3(0.35458,0.90834,0.13383),vec3(0.04823,0.01566,0.83777));
const mat3 o=mat3(vec3(1.60475,-0.10208,-0.00327),vec3(-0.53108,1.10813,-0.07276),vec3(-0.07367,-0.00605,1.07602));
c*=exposure/0.6;c=i*c;c=acsRRT(c);c=o*c;return clamp(c,0.0,1.0);}
vec3 acsSRGB(vec3 c){return mix(c*12.92,1.055*pow(c,vec3(1.0/2.4))-0.055,step(vec3(0.0031308),c));}`;
function halton(index,base){let f=1,r=0,i=index;while(i>0){f/=base;r+=f*(i%base);i=Math.floor(i/base);}return r;}
export function stillSize(aspect,maxSide,limit=8192){
  const side=Math.max(256,Math.min(maxSide,limit));
  return aspect>=1?{width:side,height:Math.max(1,Math.round(side/aspect))}:{width:Math.max(1,Math.round(side*aspect)),height:side};
}
// The share of the sky light (image-based light and fill lights) left unshadowed;
// the rest comes from the shadowed sky-light samples.
export const SKY_KEEP=.4;
const WHITE=new THREE.Color(1,1,1);
// The i-th lamp (from 1) of a room {box, keep, level}: where it hangs, where it looks and how strong it is.
export const ROOM_LAMP={color:0xfff6ea,angle:1.36,penumbra:.55};
export function roomLamp(i,{box,keep,level}){
  const {min,max}=box,w=max.x-min.x,d=max.z-min.z,u=halton(i,17),v=halton(i,19),height=Math.max(1.2,max.y-min.y);
  return {at:new THREE.Vector3(min.x+w*(.06+.88*u),max.y-.06-height*.22*halton(i,23),min.z+d*(.06+.88*v)),
    // leaning towards the middle of the room, so its walls are lit as well as its floor
    to:new THREE.Vector3(min.x+w*(.5+(u-.5)*.35),min.y,min.z+d*(.5+(v-.5)*.35)),
    intensity:level*(1-keep)*Math.max(height*height,w*d/Math.PI)*1.25};
}
// The i-th direction (from 1) of the open sky and the light that comes from it: uniform over the upper
// hemisphere, estimator 2*pi*L(w). Half the sky's hue: the image-based light that stays carries its blue.
export function skySample(i,sun,color){
  const z=halton(i,11)*.98+.02,phi=2*Math.PI*halton(i,13),s=Math.sqrt(1-z*z),way=new THREE.Vector3(s*Math.cos(phi),z,s*Math.sin(phi)),radiance=skyRadiance(way,sun);
  const peak=Math.max(radiance[0],radiance[1],radiance[2]);
  color.setRGB(radiance[0],radiance[1],radiance[2]).multiplyScalar(1/Math.max(1e-4,peak)).lerp(WHITE,.5);
  return {way,intensity:2*Math.PI*(1-SKY_KEEP)*peak};
}
// One accumulation: begin() puts the scene in its sampled form, sample() adds one
// sample, show() draws the tone-mapped estimate, end() restores the scene exactly
// (sun, its shadow camera, light and reflection strengths, hidden helpers).
// room: a function giving the room the eye stands in ({box, keep, level}) or null. The light its
// ceiling and walls pass about is then sampled too: each sample hangs one shadowed lamp somewhere
// under that ceiling in place of part (1-keep) of the even room light, so furniture is
// grounded on the floor and corners darken as they do in a photograph.
// sampling: told true when the samples begin and false when the scene is put back (render/room-volume.mjs).
export function createAccumulator({renderer,scene,camera,sun,bounds,lights=[],room=null,sampling=null}){
  const quad=new THREE.Mesh(new THREE.PlaneGeometry(2,2)),quadScene=new THREE.Scene(),quadCamera=new THREE.OrthographicCamera(-1,1,1,-1,0,1);
  quad.frustumCulled=false;quadScene.add(quad);
  const blank=new THREE.DataTexture(new Uint8Array(4),1,1);blank.needsUpdate=true;
  const accumulate=new THREE.ShaderMaterial({uniforms:{previous:{value:null},current:{value:null},weight:{value:1}},vertexShader:QUAD_VERTEX,depthTest:false,depthWrite:false,
    // A sample pixel that is not a finite colour (NaN, or beyond half float) is left out,
    // so one bad pixel never stays black in the image.
    fragmentShader:'uniform sampler2D previous,current;uniform float weight;varying vec2 vUv;void main(){vec4 p=texture2D(previous,vUv),c=texture2D(current,vUv);bool ok=c.r==c.r&&c.g==c.g&&c.b==c.b&&max(max(c.r,c.g),c.b)<6.0e4;gl_FragColor=ok?mix(p,c,weight):p;}'});
  // Tone-mapped like the live view (three's ACES and sRGB). blend < 1 fades in from
  // base, the live frame (linear, or already display-referred from the AO pass).
  const display=new THREE.ShaderMaterial({uniforms:{image:{value:null},base:{value:blank},blend:{value:1},baseLinear:{value:1},exposure:{value:1},flip:{value:0}},vertexShader:QUAD_VERTEX,depthTest:false,depthWrite:false,toneMapped:false,
    fragmentShader:'uniform sampler2D image,base;uniform float exposure,flip,blend,baseLinear;varying vec2 vUv;'+ACES+
      'void main(){vec2 uv=vec2(vUv.x,flip>0.5?1.0-vUv.y:vUv.y);vec3 c=acsSRGB(acsACES(texture2D(image,uv).rgb));if(blend<1.0){vec3 b=texture2D(base,uv).rgb;if(baseLinear>0.5)b=acsSRGB(acsACES(b));c=mix(b,c,blend);}gl_FragColor=vec4(c,1.0);}'});
  const skyLight=new THREE.DirectionalLight(0xffffff,0);skyLight.castShadow=true;skyLight.userData.acsSkySample=true;
  const roomLight=room?new THREE.SpotLight(ROOM_LAMP.color,0,0,ROOM_LAMP.angle,ROOM_LAMP.penumbra,2):null;let inside=null;
  if(roomLight){roomLight.castShadow=true;roomLight.shadow.mapSize.set(1024,1024);roomLight.shadow.bias=-.0006;roomLight.shadow.normalBias=.02;roomLight.userData.acsSkySample=true;}
  const sunRadius=THREE.MathUtils.degToRad(.9);
  let targets=null,width=0,height=0,saved=null,n=0,latest=null,sunDir=null,sa=null,sb=null;
  // The camera's own view offset (the studio's picture drawn smaller above a phone's open panel),
  // as it was when the refinement began.
  function ownView(){
    const v=saved?.view,aspect=camera.aspect;
    if(!v){camera.clearViewOffset();return;}
    camera.setViewOffset(v.fullWidth,v.fullHeight,v.offsetX,v.offsetY,v.width,v.height);
    if(camera.aspect!==aspect){camera.aspect=aspect;camera.updateProjectionMatrix();}
  }
  // One sample of the room's own light: a lamp at an even spread of points under the ceiling,
  // turned down with a lean, as strong as the share of the even light it stands in for.
  function hangLamp(i){
    roomLight.intensity=0;if(!inside)return;
    const lamp=roomLamp(i,inside);
    roomLight.position.copy(lamp.at);roomLight.target.position.copy(lamp.to);roomLight.intensity=lamp.intensity;
    roomLight.target.updateMatrixWorld();roomLight.updateMatrixWorld();
  }
  const disposeTargets=()=>{targets?.forEach(target=>target.dispose());targets=null;latest=null;n=0;};
  const acc={
    skyLight,roomLight,
    get n(){return n;},get active(){return Boolean(saved);},get latest(){return latest;},get width(){return width;},get height(){return height;},
    // (Re)allocates the images for a size; true when the accumulation starts over.
    size(w,h){
      if(targets&&w===width&&h===height)return false;
      disposeTargets();width=w;height=h;
      const floatOK=renderer.extensions.has('EXT_color_buffer_float')||renderer.extensions.has('EXT_color_buffer_half_float');
      const type=floatOK?THREE.HalfFloatType:THREE.UnsignedByteType,opts={type,depthBuffer:false,magFilter:THREE.LinearFilter,minFilter:THREE.LinearFilter};
      targets=[new THREE.WebGLRenderTarget(w,h,{type,depthBuffer:true}),new THREE.WebGLRenderTarget(w,h,opts),new THREE.WebGLRenderTarget(w,h,opts)];
      return true;
    },
    reset(){n=0;latest=null;},
    begin({sunMap=null,skyMap=1024,hide=[]}={}){
      if(saved)return;
      const cam=sun.shadow.camera;
      saved={view:camera.view?.enabled?{...camera.view}:null,sunPosition:sun.position.clone(),sunTarget:sun.target.position.clone(),sunMap:sun.shadow.mapSize.x,
        shadowCamera:{left:cam.left,right:cam.right,top:cam.top,bottom:cam.bottom,near:cam.near,far:cam.far},bias:sun.shadow.bias,normalBias:sun.shadow.normalBias,
        autoUpdate:renderer.shadowMap.autoUpdate,lights:lights.map(light=>[light,light.intensity]),env:new Map(),hidden:hide.filter(object=>object?.visible)};
      scene.traverse(object=>{for(const material of object.material?(Array.isArray(object.material)?object.material:[object.material]):[])if(material.envMapIntensity!==undefined&&!saved.env.has(material))saved.env.set(material,material.envMapIntensity);});
      // Leaves pass light on (they are lit through): they keep more of the open sky's light.
      // Inside, the room light (createSky indoor) is kept whole: the sky's samples, through
      // the openings, do not bring the light a room's surfaces pass about it.
      inside=room?.()||null;
      const kept=inside?inside.keep:scene.environment?.userData?.acsSkyKeep;
      for(const [material,value] of saved.env)material.envMapIntensity=value*(kept??material.userData.acsSkyKeep??SKY_KEEP);
      for(const light of lights)light.intensity*=SKY_KEEP;
      for(const object of saved.hidden)object.visible=false;
      if(sunMap&&sunMap!==sun.shadow.mapSize.x){sun.shadow.mapSize.set(sunMap,sunMap);sun.shadow.map?.dispose();sun.shadow.map=null;}
      if(skyLight.shadow.mapSize.x!==skyMap){skyLight.shadow.mapSize.set(skyMap,skyMap);skyLight.shadow.map?.dispose();skyLight.shadow.map=null;}
      sampling?.(true);
      scene.add(skyLight,skyLight.target);
      if(roomLight){roomLight.intensity=0;scene.add(roomLight,roomLight.target);}
      renderer.shadowMap.autoUpdate=true;
      sunDir=saved.sunPosition.clone().sub(saved.sunTarget).normalize();
      const t=Math.abs(sunDir.y)<.99?new THREE.Vector3(0,1,0):new THREE.Vector3(1,0,0);
      sa=new THREE.Vector3().crossVectors(sunDir,t).normalize();sb=new THREE.Vector3().crossVectors(sunDir,sa);
    },
    sample(){
      const i=n+1,[sampleTarget,...accum]=targets;
      // setViewOffset sets the camera's aspect to the image's; the sample puts it back
      // at once, so the camera is never left changed between samples. Ending a
      // refinement used to put back the aspect saved when it began: a view resized
      // meanwhile (an iPhone toolbar folding as the page scrolls) was then drawn
      // stretched (owner's iPhone, 2026-12-16).
      const aspect=camera.aspect;
      const v=saved?.view,jx=halton(i,2)-.5,jy=halton(i,3)-.5;
      if(v){camera.setViewOffset(v.fullWidth,v.fullHeight,v.offsetX+jx*v.width/width,v.offsetY+jy*v.height/height,v.width,v.height);
        if(camera.aspect!==aspect){camera.aspect=aspect;camera.updateProjectionMatrix();}}
      else camera.setViewOffset(width,height,jx,jy,width,height);
      // Sun disc.
      const r=Math.sqrt(halton(i,5))*sunRadius,a=2*Math.PI*halton(i,7);
      fitShadow(sun,bounds,sunDir.clone().addScaledVector(sa,Math.cos(a)*r).addScaledVector(sb,Math.sin(a)*r).normalize(),sun.shadow.mapSize.x);
      const sky=skySample(i,sunDir,skyLight.color);skyLight.intensity=sky.intensity;
      fitShadow(skyLight,bounds,sky.way,skyLight.shadow.mapSize.x);
      if(roomLight)hangLamp(i);
      try{renderer.setRenderTarget(sampleTarget);renderer.render(scene,camera);}
      finally{camera.aspect=aspect;ownView();}
      const read=accum[n%2],write=accum[(n+1)%2];
      accumulate.uniforms.previous.value=read.texture;accumulate.uniforms.current.value=sampleTarget.texture;accumulate.uniforms.weight.value=1/i;
      quad.material=accumulate;renderer.setRenderTarget(write);renderer.render(quadScene,quadCamera);renderer.setRenderTarget(null);
      n=i;latest=write;
    },
    show({target=null,flip=0,base=null,baseLinear=true,blend=1}={}){
      if(!latest)return;
      display.uniforms.image.value=latest.texture;display.uniforms.flip.value=flip;display.uniforms.exposure.value=renderer.toneMappingExposure;
      display.uniforms.base.value=base||blank;display.uniforms.baseLinear.value=baseLinear?1:0;display.uniforms.blend.value=base?blend:1;
      quad.material=display;renderer.setRenderTarget(target);renderer.render(quadScene,quadCamera);if(target)renderer.setRenderTarget(null);
    },
    end(){
      if(!saved)return;ownView();const s=saved;saved=null;sampling?.(false);
      sun.position.copy(s.sunPosition);sun.target.position.copy(s.sunTarget);sun.target.updateMatrixWorld();sun.updateMatrixWorld();
      if(s.sunMap!==sun.shadow.mapSize.x){sun.shadow.mapSize.set(s.sunMap,s.sunMap);sun.shadow.map?.dispose();sun.shadow.map=null;}
      Object.assign(sun.shadow.camera,s.shadowCamera);sun.shadow.camera.updateProjectionMatrix();sun.shadow.bias=s.bias;sun.shadow.normalBias=s.normalBias;
      scene.remove(skyLight,skyLight.target);
      if(roomLight)scene.remove(roomLight,roomLight.target);
      for(const [light,intensity] of s.lights)light.intensity=intensity;
      for(const [material,value] of s.env)material.envMapIntensity=value;
      for(const object of s.hidden)object.visible=true;
      renderer.shadowMap.autoUpdate=s.autoUpdate;renderer.shadowMap.needsUpdate=true;
      renderer.setRenderTarget(null);
    },
    dispose(){acc.end();disposeTargets();quad.geometry.dispose();accumulate.dispose();display.dispose();blank.dispose();skyLight.shadow.map?.dispose();skyLight.shadow.map=null;skyLight.dispose?.();roomLight?.shadow.map?.dispose();roomLight?.dispose?.();},
  };
  return acc;
}

// ------------------------------------------------------- idle refinement ----
// The live view, refined while the camera rests: `delay` ms after the last live
// frame has been drawn, the samples of the still accumulate in place on the canvas,
// a few per display frame, fading in from that live frame, until the tier's budget is spent
// or anything happens. Input stops it at once (pause keeps the samples, as the
// view has not changed); a new live frame discards them (invalidate). Once
// converged nothing more is drawn until the next change: no idle render loop.
// tier: the current realism tier (or a function returning it); its refine budget
// is null on the economy tier, which then stays exactly as drawn.
// A budget may carry its own delay (a viewer's options.refine, as for tests).
// Paced by the GPU, so it never holds the page: the samples are drawn off screen in
// a task of their own, and the image is shown only once the GPU has finished them
// (a WebGL2 fence, polled). A slow device (a software renderer: CI 2026-12-01, a
// tap waited 30 s behind ten samples of about 3 s each, every refined frame holding
// the page until the GPU was done) keeps answering input while a sample is drawn.
// The delay, too, counts from when the GPU has drawn the live frame: on a software
// renderer a live frame can take seconds to appear (CI 2026-12-01: the planted view
// of the desktop villa, over 5 s), and it is shown for the whole delay before the
// refinement takes the GPU.
export const REFINE_POLL_MS=10;
export function createRefiner({renderer,scene,camera,sun,bounds,lights=[],room=null,sampling=null,tier,canRun=()=>true,base=null,hide=()=>[],delay=300,onChange=null}){
  const acc=createAccumulator({renderer,scene,camera,sun,bounds,lights,room,sampling});
  const gl=renderer.getContext?.()||null,fences=typeof gl?.fenceSync==='function';
  let state='idle',timer=0,frame=0,frames=0,elapsed=0,started=0,perFrame=1,baseTarget=null,baseTexture=null,baseLinear=true,disposed=false,warmed=false,runs=0,fence=null,submitted=0,gpuMs=0,shown=0,last=0;
  const budget=()=>(typeof tier==='function'?tier():tier)?.refine||null;
  const set=next=>{if(state===next)return;state=next;onChange?.(next);};
  function drop(){if(fence){gl.deleteSync(fence);fence=null;}}
  function halt(){
    clearTimeout(timer);timer=0;if(frame)cancelAnimationFrame(frame);frame=0;drop();
    if(acc.active){elapsed+=performance.now()-started;acc.end();}
  }
  function fail(){halt();acc.reset();shown=0;baseTexture=null;set('failed');}
  const api={
    get state(){return budget()?state:'off';},
    // True while the canvas holds a refined (or refining) image of this view.
    get holding(){return ['refining','paused','converged'].includes(state)&&shown>0;},
    // samples: those in the image on the canvas; gpuMs: how long the GPU took for the
    // last batch of samples (drawn off screen before they are shown).
    inspect(){const b=budget();return {state:api.state,samples:shown,target:b?.samples||0,frames,runs,perFrame:b?.perFrame||0,paced:fences,gpuMs:Math.round(gpuMs)};},
    pause(){
      if(state==='refining'||state==='waiting'){halt();set(acc.n?'paused':'idle');}
      else{clearTimeout(timer);timer=0;}
    },
    invalidate(){halt();acc.reset();shown=0;baseTexture=null;elapsed=0;set('idle');},
    // A refinement under way or done is left as it is (its own timer and fence included).
    schedule(){
      if(disposed||!budget()||state==='converged'||state==='refining')return;
      clearTimeout(timer);timer=0;drop();
      warm();set('waiting');
      if(fences){fence=gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE,0);gl.flush();rested();}
      else timer=setTimeout(begin,budget().delay??delay);
    },
    dispose(){disposed=true;halt();acc.dispose();baseTarget?.dispose();baseTarget=null;baseTexture=null;},
  };
  // Compile the sampled form's shader programs once in the background, where the
  // browser compiles in parallel, so the first refinement does not stall.
  function warm(){
    if(warmed||!renderer.compileAsync||!renderer.extensions?.has?.('KHR_parallel_shader_compile'))return;warmed=true;
    // The programs are requested at once (compileAsync then only waits for them), so
    // the sky light is in the scene for this call only.
    const extra=[acc.skyLight,acc.roomLight].filter(Boolean);if(acc.active)return;scene.add(...extra);
    try{renderer.compileAsync(scene,camera).catch(()=>{});}finally{scene.remove(...extra);}
  }
  // The live frame drawn by the GPU: the delay starts.
  function rested(){
    timer=0;if(disposed||!budget())return;
    if(gl.isContextLost?.()){drop();set('idle');return;}
    if(gl.getSyncParameter(fence,gl.SYNC_STATUS)!==gl.SIGNALED){timer=setTimeout(rested,REFINE_POLL_MS);return;}
    drop();timer=setTimeout(begin,budget().delay??delay);
  }
  function begin(){
    timer=0;const b=budget();
    if(disposed||!b||!canRun()){set('idle');return;}
    const size=renderer.getDrawingBufferSize(new THREE.Vector2());
    if(acc.size(size.x,size.y)||!baseTexture||!acc.n){acc.reset();shown=0;elapsed=0;capture(size);}
    acc.begin({skyMap:Math.min(b.skyMap||1024,renderer.capabilities.maxTextureSize),hide:hide()});
    started=performance.now();perFrame=1;last=0;runs++;set('refining');
    submit();
  }
  // The live frame to fade in from: the viewer's own (its AO frame) or a plain render.
  function capture(size){
    const own=base?.();
    if(own?.texture){baseTexture=own.texture;baseLinear=own.linear!==false;return;}
    if(!baseTarget||baseTarget.width!==size.x||baseTarget.height!==size.y){
      baseTarget?.dispose();
      const floatOK=renderer.extensions.has('EXT_color_buffer_float')||renderer.extensions.has('EXT_color_buffer_half_float');
      baseTarget=new THREE.WebGLRenderTarget(size.x,size.y,{type:floatOK?THREE.HalfFloatType:THREE.UnsignedByteType,samples:Math.min(4,renderer.capabilities.maxSamples||0)});
    }
    renderer.setRenderTarget(baseTarget);renderer.render(scene,camera);renderer.setRenderTarget(null);
    baseTexture=baseTarget.texture;baseLinear=true;
  }
  // A task of its own, never inside a display frame: the next samples, off screen.
  function submit(){
    timer=0;const b=budget();
    if(disposed||!b||!canRun()){api.pause();return;}
    try{
      for(let k=0;k<perFrame&&acc.n<b.samples;k++)acc.sample();
      if(fences){fence=gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE,0);gl.flush();}
    }catch(error){fail();return;}
    submitted=performance.now();ready();
  }
  // Waits, without holding the page, for the GPU to finish the samples; then shows them.
  function ready(){
    timer=0;
    if(disposed||!budget()||!canRun()){api.pause();return;}
    if(fence){
      if(gl.isContextLost?.()){fail();return;}
      if(gl.getSyncParameter(fence,gl.SYNC_STATUS)!==gl.SIGNALED){timer=setTimeout(ready,REFINE_POLL_MS);return;}
      drop();
    }
    // Quick batches take more samples next time (up to the tier's), slow ones fewer.
    if(fences)adapt(gpuMs=performance.now()-submitted,20);
    frame=requestAnimationFrame(show);
  }
  function adapt(ms,quick){const most=budget().perFrame||1;if(ms>45)perFrame=Math.max(1,perFrame-1);else if(ms<=quick)perFrame=Math.min(most,perFrame+1);}
  function show(now){
    frame=0;const b=budget();
    if(disposed||!b||!canRun()){api.pause();return;}
    // Without fences (WebGL1) the time between shown frames is the measure.
    if(!fences){if(last)adapt(now-last,24);last=now;}
    const ramp=Math.max(4,Math.round(b.samples*.4));
    try{acc.show({base:baseTexture,baseLinear,blend:Math.min(1,acc.n/ramp)});frames++;shown=acc.n;}catch(error){fail();return;}
    if(acc.n>=b.samples||elapsed+performance.now()-started>=b.seconds*1000){halt();set('converged');return;}
    timer=setTimeout(submit,0);
  }
  return api;
}

// --------------------------------------------------------- still image ----
// «لقطة عالية الجودة»: the accumulation above at a larger size, one to four
// samples per display frame so the page keeps responding; time and size are
// capped by the device tier. The finished image is offered as a PNG download.
// It is named apart from the AI photoreal image (ui/photoreal.mjs).
export function createStill({renderer,scene,camera,host,sun,bounds,tier,lights=[],hide=()=>[],onStart,onEnd,fileName='acs-realistic.png'}){
  let job=null,overlay=null,url=null;
  const el=(tag,text,parent)=>{const node=document.createElement(tag);if(text!=null)node.textContent=text;parent?.append(node);return node;};
  function ui(){
    overlay?.remove();
    overlay=el('div',null,host);overlay.className='acs-still';overlay.setAttribute('role','status');overlay.setAttribute('aria-live','polite');
    overlay.style.cssText='position:absolute;inset-inline:10px;bottom:10px;z-index:4;display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:10px 12px;border-radius:10px;background:rgba(8,16,28,.78);color:#fff;font-size:14px;line-height:1.5';
    const text=el('span','',overlay);text.style.cssText='flex:1 1 160px';
    const bar=el('progress',null,overlay);bar.max=100;bar.value=0;bar.style.cssText='flex:1 1 120px;height:10px';
    const actions=el('div',null,overlay);actions.style.cssText='display:flex;gap:6px;flex-wrap:wrap';
    return {text,bar,actions};
  }
  function button(label,action,parent){const b=el('button',label,parent);b.type='button';b.style.cssText='min-height:40px;padding:6px 12px';b.addEventListener('click',action);return b;}
  function stop(state){
    if(!job)return;cancelAnimationFrame(job.frame);
    const done=job;job=null;done.acc.dispose();done.output.dispose();
    if(overlay)overlay.dataset.acsStillState=state;
    if(state!=='done'){overlay?.remove();overlay=null;onEnd?.(state);}
    return done;
  }
  function close(){
    const open=Boolean(job||overlay);if(job)stop('cancelled');
    overlay?.remove();overlay=null;if(url){URL.revokeObjectURL(url);url=null;}
    if(open)onEnd?.('closed');
  }
  function start(options={}){
    if(job)return;close();
    const settings={...tier.still,...options};
    const gl=renderer.getContext(),limit=Math.min(renderer.capabilities.maxTextureSize,gl.getParameter(gl.MAX_RENDERBUFFER_SIZE)||8192);
    const drawing=renderer.getDrawingBufferSize(new THREE.Vector2()),{width,height}=stillSize(drawing.x/Math.max(1,drawing.y),settings.maxSide,limit);
    const acc=createAccumulator({renderer,scene,camera,sun,bounds,lights});acc.size(width,height);
    const output=new THREE.WebGLRenderTarget(width,height,{type:THREE.UnsignedByteType,depthBuffer:false});
    const {text,bar,actions}=ui();overlay.dataset.acsStillState='rendering';overlay.dataset.width=width;overlay.dataset.height=height;
    text.textContent='جارٍ تجهيز اللقطة عالية الجودة…';
    button('إلغاء',()=>close(),actions);
    job={acc,output,frame:0,started:performance.now(),width,height};
    onStart?.();
    acc.begin({sunMap:Math.min(4096,renderer.capabilities.maxTextureSize),skyMap:Math.min(2048,tier.shadow),hide:hide()});
    let perFrame=1,last=performance.now();
    function frame(now){
      if(!job)return;
      const gap=now-last;last=now;
      // Adapt: up to the tier's samples per frame while frames stay quick.
      if(gap>45)perFrame=Math.max(1,perFrame-1);else if(gap<24)perFrame=Math.min(settings.perFrame||1,perFrame+1);
      try{
        for(let k=0;k<perFrame&&acc.n<settings.samples;k++)acc.sample();
        acc.show();
      }catch(error){stop('failed');return;}
      const elapsed=(performance.now()-job.started)/1000,progress=Math.min(1,Math.max(acc.n/settings.samples,elapsed/settings.seconds));
      bar.value=Math.round(progress*100);text.textContent='جارٍ تجهيز اللقطة عالية الجودة… '+Math.round(progress*100)+'٪';
      overlay.dataset.samples=acc.n;
      if(acc.n>=settings.samples||elapsed>=settings.seconds){finish();return;}
      job.frame=requestAnimationFrame(frame);
    }
    function finish(){
      const result=job,samples=acc.n;
      // Tone-map once more into 8 bits and read it back for the PNG.
      acc.show({target:output});
      const pixels=new Uint8Array(width*height*4);renderer.readRenderTargetPixels(output,0,0,width,height,pixels);
      acc.show();
      stop('done');
      const canvas=document.createElement('canvas');canvas.width=width;canvas.height=height;
      const context=canvas.getContext('2d'),image=context.createImageData(width,height),row=width*4;
      for(let y=0;y<height;y++)image.data.set(pixels.subarray((height-1-y)*row,(height-y)*row),y*row);
      context.putImageData(image,0,0);
      bar.value=100;text.textContent='اللقطة عالية الجودة جاهزة · '+width+'×'+height;
      overlay.dataset.samples=samples;
      actions.replaceChildren();
      const save=button('حفظ الصورة',()=>{
        const go=href=>{const link=document.createElement('a');link.href=href;link.download=fileName;document.body.append(link);link.click();link.remove();};
        if(url)go(url);else canvas.toBlob(blob=>{if(!blob)return;url=URL.createObjectURL(blob);go(url);},'image/png');
      },actions);
      save.dataset.acsStillSave='1';
      button('إغلاق',()=>close(),actions);
      return result;
    }
    job.frame=requestAnimationFrame(frame);
  }
  return {start,cancel:()=>close(),get active(){return Boolean(job)||Boolean(overlay);},get rendering(){return Boolean(job);},dispose(){close();}};
}
