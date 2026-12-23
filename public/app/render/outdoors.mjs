/* The outside of every building in the studio: a sky with a horizon, ground that meets it, and
   the finishing a drawn wall lacks: frames in its windows, a surround and a sill round them, a
   base at the ground, a band at each storey and a coping along the top (owner, 2026-12-23: the
   details of the pictures, for every kind of building).

   PRESENTATION ONLY. Each piece is fitted to a wall or a window the design drew: its place, its
   width and its height are theirs, and no opening, storey or wall is added. Nothing here is in
   the model, the plan, the counts or the exported files. */
import * as THREE from 'three';
import { siteKind } from '../core/site-plan.mjs';
import { GOLDEN } from './cinema.mjs';
import { boxBatch, hallOf, sizeOf, warehouseKit } from './warehouse-kit.mjs';

// Light, not paint: these pass through the same tone curve as the building, so the sky keeps its
// colour whether the view is drawn at once or gathered from samples (render/realism.mjs).
const HORIZON = [1.038, 1.32, 1.391], LOW_HORIZON = [1.5, .98, .56];   // by day, and under a low sun
const glsl = c => `vec3(${c.map(v => v.toFixed(3)).join(',')})`;

/* A clear morning sky, paler to the horizon, with thin high cloud. */
export function daySky() {
  const material = new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, fog: false,
    uniforms: { sunAt: { value: new THREE.Vector3(0, 1, 0) }, golden: GOLDEN },
    vertexShader: 'varying vec3 way;void main(){way=position;vec4 p=projectionMatrix*mat4(mat3(modelViewMatrix))*vec4(position,1.);gl_Position=p.xyww;}',
    fragmentShader: `varying vec3 way;uniform vec3 sunAt;uniform float golden;
      float h2(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
      float n2(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h2(i),h2(i+vec2(1.,0.)),f.x),mix(h2(i+vec2(0.,1.)),h2(i+vec2(1.,1.)),f.x),f.y);}
      void main(){vec3 d=normalize(way);float y=max(d.y,0.);
        vec3 c=mix(${glsl(HORIZON)},${glsl([.491, .812, 1.197])},smoothstep(0.,.12,y));
        c=mix(c,${glsl([.206, .436, .863])},smoothstep(.08,.45,y));c=mix(c,${glsl([.103, .25, .558])},smoothstep(.4,1.,y));
        vec2 q=d.xz/(y+.12)*vec2(.9,1.7);float k=n2(q)*.5+n2(q*2.3+4.)*.28+n2(q*5.1+9.)*.15;
        c=mix(c,vec3(1.15,1.3,1.4),smoothstep(.46,.86,k)*.55*smoothstep(.03,.3,y));
        c=mix(c,${glsl(LOW_HORIZON)},golden*smoothstep(.26,0.,y)*(.66+.26*dot(normalize(d.xz+1e-5),normalize(sunAt.xz+1e-5))));
        float s=max(dot(d,normalize(sunAt)),0.);c+=vec3(1.,.86,.62)*(pow(s,8.)*.12+pow(s,90.)*.5);
        gl_FragColor=vec4(c,1.);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });
  const mesh = new THREE.Mesh(new THREE.SphereGeometry(1, 32, 16), material);
  mesh.name = 'PQ_GUEST_DAY_SKY'; mesh.frustumCulled = false; mesh.renderOrder = -10;
  Object.assign(mesh.userData, { presentation_context: true, presentationOnly: true }); mesh.raycast = () => {};
  return mesh;
}

/* Far from the building the ground takes the colour of the horizon, so no edge shows. */
export function groundToHorizon(material, centre, near, far) {
  material.onBeforeCompile = shader => {
    shader.uniforms.acsGolden = GOLDEN; shader.uniforms.acsAway = { value: new THREE.Vector4(centre.x, centre.z, near, far) };
    shader.vertexShader = shader.vertexShader.replace('#include <common>', '#include <common>\nvarying vec2 acsGround;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nacsGround=(modelMatrix*vec4(position,1.)).xz;');
    shader.fragmentShader = shader.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec2 acsGround;uniform vec4 acsAway;uniform float acsGolden;')
      .replace('#include <opaque_fragment>', `#include <opaque_fragment>\ngl_FragColor.rgb=mix(gl_FragColor.rgb,mix(${glsl(HORIZON)},${glsl(LOW_HORIZON)},acsGolden*.66),smoothstep(acsAway.z,acsAway.w,distance(acsGround,acsAway.xy)));`);
  };
  material.customProgramCacheKey = () => 'acs-ground-horizon'; material.needsUpdate = true;
}

/* The outside of the studio's scene: its own day sky stands before the measured one while the sun
   is up; at dusk, at night and in AR the measured sky (or none) is what shows. */
export function createOutdoors(scene, sky) {
  const day = daySky(), sunAt = sky.material.uniforms.sunPosition.value; scene.add(day);
  return {
    sky: day,
    show(night) {
      day.visible = sky.visible && !night && sunAt.y > .2; sky.material.visible = !day.visible;   // one of the two is drawn
      day.material.uniforms.sunAt.value.copy(sunAt);
    },
    ground: (material, bounds) => groundToHorizon(material, bounds.c, Math.max(60, bounds.r * 3), Math.max(170, bounds.r * 9)),
  };
}

/* Until the sun and shadow study is used the sun is the studio's: high, on the front's side and to
   one hand of it, so the façade is seen lit and its details cast their shadows. The study's own
   noon in June stands overhead and leaves every façade in shade. The page says which sun it is. */
export function faceSun(setSun, street, building) {
  const side = street?.layout.streets[0]?.side || building?.meta?.acs_apartment?.street_edge;
  setSun(50, { N: 140, S: 40, E: 50, W: 230 }[side] ?? 140);
  const note = globalThis.document?.getElementById('sunOut');
  if (note) note.textContent = 'الشمس الآن للعرض: مائلة على الواجهة لتظهر تفاصيلها. حرّك الوقت أو التاريخ لترى الشمس الحقيقية.';
}

/* What the studio adds to a furnished building of its own drawing: the racks and the hall of a
   warehouse, the façades of any. registry: the drawn layers; hidden: names the show stands in for. */
export function finishBuilding(staging, building, registry, hidden, detail = 1, approved = false) {
  const of = (...layers) => layers.flatMap(l => registry[l]?.meshes || []);
  sealJoints(of('WALL', 'FLOOR'));
  if (approved) return;   // an approved version is shown as its file draws it
  const kits = [warehouseKit(building, of('FURN'), { detail, shell: of('WALL', 'DOOR') }), facadeKit(building, of('WALL', 'WINDOW'), { open: room => !!siteKind(room), industrial: !!hallOf(building) })];
  for (const kit of kits) if (kit) { staging.join(kit); for (const name of kit.hide) hidden.add(name); }
}

/* No sun through a joint. three.js lets only the far face of a solid cast a shadow, so where two
   walls met a line of sun fell on the wall inside the room. Both faces cast here. A very wide
   building keeps the far face alone: its shadow map is too coarse for a lit face to cast from. */
export function sealJoints(meshes, widest = 60) {
  const at = k => meshes.map(m => m.position[k]), wide = k => Math.max(...at(k)) - Math.min(...at(k));
  const both = meshes.length > 0 && meshes.length < 6000 && Math.max(wide('x'), wide('z')) <= widest;
  for (const m of new Set(meshes.map(mesh => mesh.material))) if (m?.isMaterial) m.shadowSide = both && !m.transparent ? THREE.DoubleSide : null;
  return both;
}

const PALETTE = {
  stone: { color: 0xe2d6c2, roughness: .86 }, base: { color: 0xa99a86, roughness: .92 },
  frame: { color: 0x3b3a38, roughness: .42, metalness: .45 }, cap: { color: 0xd8cbb5, roughness: .8 }, metal: { color: 0x5f676b, roughness: .5, metalness: .35 },
};

/* The finishing of the outside walls. shell: the model's wall and window meshes; open: whether a
   room stands under the sky (a court, a garden), whose side of a wall is an outside too. */
export function facadeKit(building, shell, { open = () => false, industrial = false } = {}) {
  const floors = new Map(), indoors = new Map(), walls = new Map(), windows = [];
  (building?.levels || []).forEach(level => {
    const key = 'F' + (Number.isInteger(level?.index) ? level.index : 0);
    indoors.set(key, level?.kind === 'roof' ? [] : (building.floors?.[level.template]?.rooms || []).filter(r => Array.isArray(r?.rect) && !open(r)).map(r => r.rect.map(Number)));
  });
  for (const mesh of shell) {
    const [layer, floor] = String(mesh.name).split('|'); if (!indoors.has(floor)) continue;
    const q = mesh.quaternion; if (Math.abs(q.y) > 1e-4 || Math.abs(q.x) > 1e-4) continue;   // an angled wall keeps its plain face
    const size = sizeOf(mesh), at = mesh.position.toArray(), o = { floor, at, size, alongX: size[0] >= size[2], low: at[1] - size[1] / 2, high: at[1] + size[1] / 2 };
    o.t = o.alongX ? size[2] : size[0]; o.long = o.alongX ? size[0] : size[2]; o.line = o.alongX ? at[2] : at[0]; o.mid = o.alongX ? at[0] : at[2];
    if (layer === 'WALL' && o.t <= .6 && !mesh.material?.transparent) { if (!walls.has(floor)) walls.set(floor, []); walls.get(floor).push(o); }
    else if (layer === 'WINDOW') windows.push(o);
  }
  if (!walls.size) return null;
  const inside = (floor, x, z) => (indoors.get(floor) || []).some(([a, b, w, d]) => x > a + .02 && x < a + w - .02 && z > b + .02 && z < b + d - .02);
  // the sides of a wall that look out: -1, 1
  const outs = (o, along = o.mid) => [-1, 1].filter(s => { const v = o.line + s * (o.t / 2 + .3); return !(o.alongX ? inside(o.floor, along, v) : inside(o.floor, v, along)); });
  const of = floor => { if (!floors.has(floor)) floors.set(floor, Object.fromEntries(Object.keys(PALETTE).map(k => [k, boxBatch()]))); return floors.get(floor); };
  const put = (batch, o, along, y, across, l, h, t) => o.alongX ? batch.box(o.mid + along, y, o.line + across, l, h, t) : batch.box(o.line + across, y, o.mid + along, t, h, l);
  const all = [...walls.values()].flat(), roofs = new Set((building.levels || []).filter(l => l?.kind === 'roof').map(l => 'F' + l.index));
  const lowest = Math.min(...all.map(o => o.low));

  for (const [floor, list] of walls) {
    const B = of(floor), foot = Math.min(...list.map(o => o.low));
    for (const o of list) {
      const sides = outs(o); if (!sides.length) continue;
      const skin = (batch, y, h, proud) => sides.length === 2 ? put(batch, o, 0, y, 0, o.long + proud * 2, h, o.t + proud * 2) : put(batch, o, 0, y, sides[0] * (o.t / 2 + proud / 2), o.long + proud * 2, h, proud);
      if (!industrial && !roofs.has(floor) && o.low - foot < .02 && o.high - o.low > .5) {
        if (foot - lowest < .02) skin(B.base, o.low + .2, .4, .022); else skin(B.stone, o.low + .06, .2, .035);
      }
      // the top of a wall with nothing standing on it
      const bare = !all.some(p => p !== o && p.low > o.high - .3 && p.low < o.high + .6 && Math.abs((p.alongX ? p.line : p.mid) - (o.alongX ? o.line : o.mid)) < (o.alongX ? .3 : o.long / 2 + p.long / 2) && covers(p, o));
      const tall = o.high - lowest > 2.2;
      if (bare && tall && !covered(o)) put(industrial ? B.metal : B.cap, o, 0, o.high + .03, 0, o.long + .1, .07, o.t + .1);
    }
  }
  // whether one wall stands over another in plan
  function covers(p, o) { const x = v => v.alongX ? [v.mid - v.long / 2, v.mid + v.long / 2] : [v.line - v.t / 2, v.line + v.t / 2], z = v => v.alongX ? [v.line - v.t / 2, v.line + v.t / 2] : [v.mid - v.long / 2, v.mid + v.long / 2]; const hit = (a, b) => Math.min(a[1], b[1]) - Math.max(a[0], b[0]) > .01; return hit(x(p), x(o)) && hit(z(p), z(o)); }
  // an inner wall under its own roof has no coping: only one with the sky on a side, or a parapet
  function covered(o) { return !roofs.has(o.floor) && outs(o).length === 0; }

  for (const w of windows) {
    const B = of(w.floor), host = (walls.get(w.floor) || []).find(o => o.alongX === w.alongX && Math.abs(o.line - w.line) < o.t / 2 + .06 && Math.abs(o.mid - w.mid) < (o.long + w.long) / 2 + .02);
    const t = host ? host.t : .2, line = host ? host.line : w.line, H = w.high - w.low, L = w.long, face = { ...w, line, t };
    if (L < .25 || H < .25) continue;
    const pane = { ...w }, bar = .05, deep = .07;
    for (const s of [-1, 1]) { put(B.frame, pane, s * (L - bar) / 2, (w.low + w.high) / 2, 0, bar, H, deep); put(B.frame, pane, 0, s < 0 ? w.low + bar / 2 : w.high - bar / 2, 0, L, bar, deep); }
    const leaves = Math.max(1, Math.round(L / 1.15)); for (let k = 1; k < leaves; k++) put(B.frame, pane, -L / 2 + L * k / leaves, (w.low + w.high) / 2, 0, .042, H, deep * .9);
    if (H > 2.3) put(B.frame, pane, 0, w.low + H * .76, 0, L, .042, deep * .9);
    if (industrial) continue;
    for (const s of outs(face)) {
      const out = s * (t / 2 + .022), edge = .11;
      for (const e of [-1, 1]) put(B.stone, face, e * (L / 2 + edge / 2), (w.low + w.high) / 2, out, edge, H, .044);
      put(B.stone, face, 0, w.high + edge / 2, out, L + edge * 2, edge, .056);
      if (w.low - Math.min(...(walls.get(w.floor) || [w]).map(o => o.low)) > .15) put(B.stone, face, 0, w.low - .035, s * (t / 2 + .045), L + .3, .07, .09);
    }
  }
  const materials = {}, levels = new Map(), geometries = []; let triangles = 0;
  for (const [floor, B] of floors) for (const key of Object.keys(PALETTE)) {
    if (B[key].empty) continue;
    materials[key] ||= Object.assign(new THREE.MeshStandardMaterial(PALETTE[key]), { name: 'PQ_FACADE_' + key });
    const g = B[key].geometry(), mesh = new THREE.Mesh(g, materials[key]); geometries.push(g);
    mesh.name = `PQ_FACADE|${floor}|${key}`; mesh.castShadow = mesh.receiveShadow = true; mesh.userData.triangles = g.index.count / 3; triangles += mesh.userData.triangles;
    if (key === 'cap' || key === 'metal') mesh.userData.ceiling = true;
    if (!levels.has(floor)) levels.set(floor, []); levels.get(floor).push(mesh);
  }
  return { levels, hide: new Set(), triangles, dispose() { geometries.forEach(g => g.dispose()); Object.values(materials).forEach(m => m.dispose()); } };
}
