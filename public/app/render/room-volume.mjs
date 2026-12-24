/* The soft light of a room, kept in the room (owner, 2026-12-24: the view was weak while it moved and
   good once it stopped).

   The refinement of a resting view (realism.mjs createRefiner) averages many frames, each with one
   shadowed lamp under the ceiling and one direction of the sky. It needs the camera at rest, so a view
   that moved was drawn flat: no shadow under the bed, no dark corner. But that light belongs to the room
   and not to the camera. Here the same lamps and the same sky are gathered once into a grid of points
   through the room: at each point, the light that arrives from six sides, shadows included. Every frame
   then reads it back, moving or not, for six texture reads a pixel. The room the eye stands in and the
   two beside it are read together, so nothing changes at a doorway.

   A grid is a picture: one tile for each side and each height, side by side. A device that cannot draw
   to such a picture keeps the frame it had.
   Presentation only: nothing in the model, the plan or a file changes. */
import * as THREE from 'three';
import { fitShadow, ROOM_LAMP, roomLamp, skySample } from './realism.mjs';

const CELLS = 90000, FINEST = .08;   // points in a room at most, and metres between them at least
const DEPTH = 768;                   // the side of the picture of what stands before a lamp
const KEPT = 8;                      // rooms remembered, so walking back costs nothing
export const SLOTS = 3;              // rooms read by one frame
export const VOLUME_SAMPLES = 48;    // lamps, and as many directions of the sky

/* How a box is cut into points: how many each way, how far apart, and where their tiles stand. */
export function volumeGrid(box, cells = CELLS) {
  const size = box.getSize(new THREE.Vector3()), step = Math.max(FINEST, Math.cbrt(size.x * size.y * size.z / cells));
  const n = [size.x, size.y, size.z].map(v => Math.max(2, Math.ceil(v / step)));
  // six sides across, `wide` heights to a row: near a square, so neither side of the picture is too long
  const wide = Math.max(1, Math.min(n[1], Math.round(Math.sqrt(n[1] * n[2] / (6 * n[0])))));
  return { n, cell: new THREE.Vector3(size.x / n[0], size.y / n[1], size.z / n[2]), wide, width: 6 * n[0] * wide, height: n[2] * Math.ceil(n[1] / wide) };
}

// ------------------------------------------------------------- the reading ----
// Shared by every material. mix: the share of the even light that stays, the picture's gain, and how
// far the room is lit by it (0 to 1).
const slots = Array.from({ length: SLOTS }, () => ({ map: { value: null }, min: { value: new THREE.Vector3() }, cell: { value: new THREE.Vector3(1, 1, 1) },
  dim: { value: new THREE.Vector4(1, 1, 1, 1) }, texel: { value: new THREE.Vector2(1, 1) }, mix: { value: new THREE.Vector3(1, 0, 0) } }));
const TYPES = { map: 'sampler2D', min: 'vec3', cell: 'vec3', dim: 'vec4', texel: 'vec2', mix: 'vec3' };
const uniforms = Object.fromEntries(slots.flatMap((slot, i) => Object.entries(slot).map(([k, u]) => [`acsV${i}${k}`, u])));
const PARS = slots.map((_, i) => Object.entries(TYPES).map(([k, type]) => `uniform ${type} acsV${i}${k};`).join('')).join('\n') + `
vec3 acsVTap(sampler2D map,vec2 q,float side,float j,vec4 dim,vec2 texel){float row=floor(j/dim.w+0.001),col=j-row*dim.w;return texture2D(map,vec2((side+6.0*col)*dim.x+q.x,row*dim.z+q.y)*texel).rgb;}
vec3 acsVSide(sampler2D map,vec3 c,float side,vec4 dim,vec2 texel){vec2 q=clamp(c.xz,vec2(0.5),dim.xz-0.5);float y=clamp(c.y-0.5,0.0,dim.y-1.0),j=floor(y);return mix(acsVTap(map,q,side,j,dim,texel),acsVTap(map,q,side,min(j+1.0,dim.y-1.0),dim,texel),y-j);}
vec3 acsVLight(sampler2D map,vec3 c,vec3 n,vec4 dim,vec2 texel){vec3 w=n*n;return w.x*acsVSide(map,c,n.x>0.0?0.0:1.0,dim,texel)+w.y*acsVSide(map,c,n.y>0.0?2.0:3.0,dim,texel)+w.z*acsVSide(map,c,n.z>0.0?4.0:5.0,dim,texel);}
`;
// Read a point's own width off the surface, so the inside of a wall or a bed is never read for its face.
const HOOK = '#include <lights_fragment_maps>';
const APPLY = `${HOOK}
#if defined( RE_IndirectDiffuse ) && defined( USE_ENVMAP ) && defined( STANDARD )
if(acsV0mix.z+acsV1mix.z+acsV2mix.z>0.0){
  vec3 acsP=cameraPosition-vViewPosition*mat3(viewMatrix),acsN=normalize(geometryNormal*mat3(viewMatrix)),acsO;float acsIn,acsLeft=1.0;
${slots.map((_, i) => `  if(acsLeft>0.0&&acsV${i}mix.z>0.0){acsO=max(acsV${i}min-acsP,acsP-acsV${i}min-acsV${i}cell*acsV${i}dim.xyz);acsIn=acsLeft*acsV${i}mix.z*(1.0-smoothstep(0.12,0.4,max(acsO.x,max(acsO.y,acsO.z))));
    if(acsIn>0.0){acsLeft-=acsIn;float acsK=mix(1.0,acsV${i}mix.x,acsIn);vec3 acsE=acsVLight(acsV${i}map,(acsP-acsV${i}min)/acsV${i}cell+acsN*1.05,acsN,acsV${i}dim,acsV${i}texel)*acsV${i}mix.y*acsIn;
      iblIrradiance*=acsK;irradiance+=acsE;radiance=radiance*acsK+acsE*RECIPROCAL_PI;}}
`).join('')}}
#endif`;
let reader = null;
function teach(shader, renderer) {
  if (renderer !== reader || !shader.fragmentShader.includes(HOOK)) return;
  Object.assign(shader.uniforms, uniforms);
  shader.fragmentShader = PARS + shader.fragmentShader.replace(HOOK, APPLY);
}
/* The standard material learns to read a room's light. It is taught on its prototype, not on each
   material: furniture, joinery and finishes come and go while the page lives, each with materials of its
   own. One that changes its shader for itself (staging.mjs paintMaterial) calls this first. Only this
   renderer is taught: another viewer on the page draws as before. */
export function teachRoomLight(renderer) { reader = renderer; THREE.MeshStandardMaterial.prototype.onBeforeCompile = teach; }

// ----------------------------------------------------------- the gathering ----
const QUAD = 'void main(){gl_Position=vec4(position.xy,0.0,1.0);}';
// What stands before a lamp: how far the first thing in each direction is.
const NEAREST_VERTEX = `varying vec3 vAt;void main(){vec4 p=vec4(position,1.0);
#ifdef USE_INSTANCING
p=instanceMatrix*p;
#endif
p=modelMatrix*p;vAt=p.xyz;gl_Position=projectionMatrix*viewMatrix*p;}`;
const NEAREST = 'uniform vec3 eye;uniform vec4 way;varying vec3 vAt;void main(){gl_FragColor=vec4(way.w>0.5?dot(vAt-eye,way.xyz):distance(vAt,eye),0.0,0.0,1.0);}';
// way: a direction of the sky (w 1), or a lamp at `eye` (w 0) that looks along `aim`.
const GATHER = `uniform sampler2D seen;uniform mat4 lens;uniform vec3 low,cell,eye,tint,aim;uniform vec4 dim,way;uniform vec2 cone;
void main(){
  vec2 px=floor(gl_FragCoord.xy),t=floor((px+0.01)/dim.xz);float col=floor((t.x+0.01)/6.0),side=t.x-6.0*col,j=t.y*dim.w+col;
  if(j>dim.y-0.5)discard;
  vec2 q=px-t*dim.xz;vec3 p=low+cell*(vec3(q.x,j,q.y)+0.5),l;float power=1.0,far;
  if(way.w>0.5){l=-way.xyz;far=dot(p-eye,way.xyz);}
  else{vec3 v=eye-p;far=length(v);l=v/far;power=smoothstep(cone.x,cone.y,dot(-l,aim))/max(far*far,0.01);}
  vec3 n=side<0.5?vec3(1,0,0):side<1.5?vec3(-1,0,0):side<2.5?vec3(0,1,0):side<3.5?vec3(0,-1,0):side<4.5?vec3(0,0,1):vec3(0,0,-1);
  float e=dot(n,l)*power;if(e<=0.0)discard;
  vec4 s=lens*vec4(p,1.0);vec2 uv=s.xy/s.w*0.5+0.5;float open=0.0;
  if(s.w<=0.0||any(lessThan(uv,vec2(0.0)))||any(greaterThan(uv,vec2(1.0))))open=1.0;
  else for(int k=0;k<4;k++)open+=0.25*step(far-0.03,texture2D(seen,uv+vec2(k==0||k==2?-0.75:0.75,k<2?-0.75:0.75)/${DEPTH}.0).r);
  gl_FragColor=vec4(tint*e*open,1.0);
}`;

/* The kept light of the rooms of one scene. sun: a function giving the direction of the sun. */
export function createRoomVolume({ renderer, scene, sun }) {
  if (renderer.capabilities.isWebGL2 === false || !(renderer.extensions.has('EXT_color_buffer_float') || renderer.extensions.has('EXT_color_buffer_half_float'))) return null;
  teachRoomLight(renderer);
  const V = () => ({ value: new THREE.Vector3() });
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2)), quadScene = new THREE.Scene(), quadCamera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  quad.frustumCulled = false; quadScene.add(quad);
  const flat = { vertexShader: QUAD, depthTest: false, depthWrite: false };
  const nearest = new THREE.ShaderMaterial({ uniforms: { eye: V(), way: { value: new THREE.Vector4() } }, vertexShader: NEAREST_VERTEX, fragmentShader: NEAREST, side: THREE.DoubleSide });
  const gather = new THREE.ShaderMaterial({ ...flat, fragmentShader: GATHER, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, transparent: true,
    uniforms: { ...nearest.uniforms, seen: { value: null }, lens: { value: new THREE.Matrix4() }, low: V(), cell: V(), tint: V(), aim: V(), dim: { value: new THREE.Vector4() },
      cone: { value: new THREE.Vector2(Math.cos(ROOM_LAMP.angle), Math.cos(ROOM_LAMP.angle * (1 - ROOM_LAMP.penumbra))) } } });
  // Where nothing stands in the way it is very far (half a float holds 65504).
  const far = new THREE.ShaderMaterial({ ...flat, fragmentShader: 'void main(){gl_FragColor=vec4(6.0e4,0.0,0.0,1.0);}' });
  const half = { type: THREE.HalfFloatType }, depth = new THREE.WebGLRenderTarget(DEPTH, DEPTH, { ...half, magFilter: THREE.NearestFilter, minFilter: THREE.NearestFilter });
  gather.uniforms.seen.value = depth.texture;
  const lampLens = new THREE.PerspectiveCamera(THREE.MathUtils.radToDeg(2 * ROOM_LAMP.angle), 1, .02, 200), skyLight = new THREE.DirectionalLight(), warm = new THREE.Color(ROOM_LAMP.color), blue = new THREE.Color();
  const rooms = new Map(); let read = [], sampling = false, inside = true;

  // What stands in the room and near it, as it is drawn now: a stand-in for each piece shares its shape
  // and its place, so the page's scene and its materials are not touched.
  function standing(box) {
    const near = box.clone().expandByScalar(1.2), at = new THREE.Box3(), stage = new THREE.Scene();
    stage.matrixAutoUpdate = stage.matrixWorldAutoUpdate = false;
    scene.traverseVisible(o => {
      if (!o.isMesh || !o.castShadow) return;
      const own = o.isInstancedMesh ? o : o.geometry; if (!own.boundingBox) own.computeBoundingBox();
      if (!at.copy(own.boundingBox).applyMatrix4(o.matrixWorld).intersectsBox(near)) return;
      const copy = o.isInstancedMesh ? new THREE.InstancedMesh(o.geometry, nearest, 0) : new THREE.Mesh(o.geometry, nearest);
      if (o.isInstancedMesh) { copy.instanceMatrix = o.instanceMatrix; copy.count = o.count; }
      copy.matrixAutoUpdate = copy.matrixWorldAutoUpdate = false; copy.matrixWorld.copy(o.matrixWorld); copy.frustumCulled = false; stage.add(copy);
    });
    return stage;
  }
  function make(room) {
    const tall = room.box.clone(); tall.max.y += .22;   // up to the ceiling itself
    const grid = volumeGrid(tall), target = new THREE.WebGLRenderTarget(grid.width, grid.height, { ...half, depthBuffer: false });
    return { ...room, tall, grid, target, stage: standing(tall), n: 0, shown: 0 };
  }
  const draw = (target, material) => { quad.material = material; renderer.setRenderTarget(target); renderer.render(quadScene, quadCamera); };
  function light(room, lens, colour, intensity) {
    const g = gather.uniforms; draw(depth, far); renderer.render(room.stage, lens);
    g.lens.value.multiplyMatrices(lens.projectionMatrix, lens.matrixWorldInverse); g.tint.value.set(colour.r, colour.g, colour.b).multiplyScalar(intensity);
    draw(room.target, gather);
  }
  function add(room) {
    const i = ++room.n, g = gather.uniforms, { n, cell, wide } = room.grid;
    g.low.value.copy(room.tall.min); g.cell.value.copy(cell); g.dim.value.set(...n, wide);
    const lamp = roomLamp(i, room);
    lampLens.position.copy(lamp.at); lampLens.up.set(0, 0, 1); lampLens.lookAt(lamp.to); lampLens.updateMatrixWorld();
    g.eye.value.copy(lamp.at); g.way.value.set(0, 0, 0, 0); lampLens.getWorldDirection(g.aim.value);
    light(room, lampLens, warm, lamp.intensity);
    // the sky, through the openings
    const sky = skySample(i, sun(), blue), eye = skyLight.shadow.camera;
    fitShadow(skyLight, room.tall.clone().expandByScalar(2.5), sky.way, 0);
    eye.position.copy(skyLight.position); eye.up.set(0, 1, 0); eye.lookAt(skyLight.target.position); eye.updateMatrixWorld();
    g.eye.value.copy(eye.position); g.way.value.set(-sky.way.x, -sky.way.y, -sky.way.z, 1);
    light(room, eye, blue, sky.intensity);
  }
  function gatherSome(room, count) {
    if (!room.stage) return;
    const before = { target: renderer.getRenderTarget(), auto: renderer.autoClear, colour: renderer.getClearColor(new THREE.Color()), alpha: renderer.getClearAlpha() };
    renderer.autoClear = false;
    try {
      for (const t of room.n ? [] : [room.target]) { renderer.setRenderTarget(t); renderer.setClearColor(0, 0); renderer.clear(); }
      for (let k = 0; k < count && room.n < VOLUME_SAMPLES; k++) { renderer.setRenderTarget(depth); renderer.clearDepth(); add(room); }
    } finally { renderer.setRenderTarget(before.target); renderer.autoClear = before.auto; renderer.setClearColor(before.colour, before.alpha); }
    if (room.n >= VOLUME_SAMPLES) room.stage = null;
  }
  function tell() {
    slots.forEach((slot, i) => {
      // The refinement of a resting view lights the room the eye stands in by itself, and has already
      // turned the even light down for the others.
      const room = read[i], on = room?.n > 0 && !(sampling && inside && i === 0);
      slot.map.value = on ? room.target.texture : null; slot.mix.value.set(room && !sampling ? room.keep : 1, on ? 1 / room.n : 0, on ? room.shown : 0);
      if (!on) return;
      const { n, cell, wide, width, height } = room.grid;
      slot.min.value.copy(room.tall.min); slot.cell.value.copy(cell); slot.dim.value.set(...n, wide); slot.texel.value.set(1 / width, 1 / height);
    });
  }
  return {
    /* list: the room the eye stands in, then those beside it ({box, keep, level}); state: a word that
       changes when what is drawn does; whole: the first is wanted at once (the view jumped there);
       within: the eye stands in the first. */
    show(list, state, whole = true, within = true) {
      inside = within; read = list.slice(0, SLOTS).map(room => {
        const key = [state, ...[room.keep, room.level, ...room.box.min, ...room.box.max].map(v => v.toFixed(2))].join();
        const found = rooms.get(key) || make(room);
        rooms.delete(key); rooms.set(key, found); return found;   // the last used is the last to go
      });
      for (const [key, room] of rooms) { if (rooms.size <= KEPT) break; if (!read.includes(room)) { rooms.delete(key); room.target.dispose(); } }
      const next = read.find(room => room.stage);
      if (next) gatherSome(next, whole && next === read[0] ? VOLUME_SAMPLES : 4);
      // one that is wanted at once is there at once; another comes in as it is gathered
      for (const room of read) room.shown = Math.max(room.shown, room.n / VOLUME_SAMPLES);
      tell();
    },
    sampling(on) { sampling = on; tell(); },
    inspect: () => ({ samples: read[0]?.n || 0, target: VOLUME_SAMPLES, points: read[0]?.grid.n.join('x') || null, beside: read.slice(1).map(r => r.n), rooms: rooms.size }),
    dispose() {
      read = []; tell(); for (const room of rooms.values()) room.target.dispose(); rooms.clear();
      depth.dispose(); for (const m of [nearest, gather, far]) m.dispose(); quad.geometry.dispose(); skyLight.dispose(); if (reader === renderer) reader = null;
    },
  };
}
