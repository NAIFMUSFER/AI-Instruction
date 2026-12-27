/* The outside of every building in the studio: a sky with a horizon, ground that meets it, and
   the finishing a drawn wall lacks: frames in its windows, a surround and a sill round them, a
   base at the ground, a band at each storey and a coping along the top (owner, 2026-12-23: the
   details of the pictures, for every kind of building).

   PRESENTATION ONLY. Each piece is fitted to a wall or a window the design drew: its place, its
   width and its height are theirs, and no opening, storey or wall is added. Nothing here is in
   the model, the plan, the counts or the exported files. */
import * as THREE from 'three';
import { openAir } from '../core/room-dimensions.mjs';
import { gradeLevel } from '../core/site-plan.mjs';
import { GOLDEN } from './cinema.mjs';
import { roofKit } from './roof-kit.mjs';
import { statedStreets } from './street-band.mjs';
import { tonePattern } from './surface-patterns.mjs';
import { SHED, boxBatch, hallOf, seedOf, sizeOf, warehouseKit } from './warehouse-kit.mjs';

// Light, not paint: these pass through the same tone curve as the building, so the sky keeps its
// colour whether the view is drawn at once or gathered from samples (render/realism.mjs).
const HORIZON = [1.038, 1.32, 1.391], LOW_HORIZON = [1.5, .98, .56];   // by day, and under a low sun
const NIGHT_HORIZON = [.021, .031, .056];
// dark: «ليلاً» is on. meets: the studio's own sky stands behind the ground, which fades into it.
const DARK = { value: 0 }, MEETS = { value: 1 };
const glsl = c => `vec3(${c.map(v => v.toFixed(3)).join(',')})`;

/* A clear morning sky, paler to the horizon, with thin high cloud; by night a dark one with stars. */
export function daySky() {
  const material = new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, fog: false,
    uniforms: { sunAt: { value: new THREE.Vector3(0, 1, 0) }, golden: GOLDEN, dark: DARK },
    vertexShader: 'varying vec3 way;void main(){way=position;vec4 p=projectionMatrix*mat4(mat3(modelViewMatrix))*vec4(position,1.);gl_Position=p.xyww;}',
    fragmentShader: `varying vec3 way;uniform vec3 sunAt;uniform float golden,dark;
      float h2(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
      float n2(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h2(i),h2(i+vec2(1.,0.)),f.x),mix(h2(i+vec2(0.,1.)),h2(i+vec2(1.,1.)),f.x),f.y);}
      void main(){vec3 d=normalize(way);float y=max(d.y,0.);
        vec3 c=mix(${glsl(HORIZON)},${glsl([.491, .812, 1.197])},smoothstep(0.,.12,y));
        c=mix(c,${glsl([.206, .436, .863])},smoothstep(.08,.45,y));c=mix(c,${glsl([.103, .25, .558])},smoothstep(.4,1.,y));
        vec2 q=d.xz/(y+.12)*vec2(.9,1.7);float k=n2(q)*.5+n2(q*2.3+4.)*.28+n2(q*5.1+9.)*.15;
        c=mix(c,vec3(1.15,1.3,1.4),smoothstep(.46,.86,k)*.55*smoothstep(.03,.3,y));
        c=mix(c,${glsl(LOW_HORIZON)},golden*smoothstep(.26,0.,y)*(.66+.26*dot(normalize(d.xz+1e-5),normalize(sunAt.xz+1e-5))));
        float s=max(dot(d,normalize(sunAt)),0.);c+=vec3(1.,.86,.62)*(pow(s,8.)*.12+pow(s,90.)*.5);
        if(dark>0.){vec2 g=d.xz/(y+.3)*70.;float t=h2(floor(g));
          vec3 n=mix(${glsl(NIGHT_HORIZON)},${glsl([.005, .009, .022])},smoothstep(0.,.6,y))*(1.+.35*k*smoothstep(.02,.2,y));
          n+=vec3(.8,.88,1.)*step(.993,t)*smoothstep(.22,.04,length(fract(g)-.5))*(.25+.75*h2(floor(g)+7.))*smoothstep(.1,.35,y);c=mix(c,n,dark);}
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
    shader.uniforms.acsGolden = GOLDEN; shader.uniforms.acsDark = DARK; shader.uniforms.acsMeets = MEETS; shader.uniforms.acsAway = { value: new THREE.Vector4(centre.x, centre.z, near, far) };
    shader.vertexShader = shader.vertexShader.replace('#include <common>', '#include <common>\nvarying vec2 acsGround;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nacsGround=(modelMatrix*vec4(position,1.)).xz;');
    shader.fragmentShader = shader.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec2 acsGround;uniform vec4 acsAway;uniform float acsGolden,acsDark,acsMeets;')
      .replace('#include <opaque_fragment>', `#include <opaque_fragment>\ngl_FragColor.rgb=mix(gl_FragColor.rgb,mix(mix(${glsl(HORIZON)},${glsl(LOW_HORIZON)},acsGolden*.66),${glsl(NIGHT_HORIZON)},acsDark),acsMeets*smoothstep(acsAway.z,acsAway.w,distance(acsGround,acsAway.xy)));`);
  };
  material.customProgramCacheKey = () => 'acs-ground-horizon'; material.needsUpdate = true;
}

/* The outside of the studio's scene: its own sky stands before the measured one while the sun is up
   and at night; at dusk and in AR the measured sky (or none) is what shows. */
export function createOutdoors(scene, sky) {
  const day = daySky(), sunAt = sky.material.uniforms.sunPosition.value; scene.add(day);
  return {
    sky: day,
    show(night) {
      day.visible = sky.visible && (!!night || sunAt.y > .2); sky.material.visible = !day.visible;   // one of the two is drawn
      DARK.value = night ? 1 : 0; MEETS.value = day.visible ? 1 : 0;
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

/* What the studio adds to a furnished building: the racks and the hall of a warehouse, the façades
   of any. registry: the drawn layers; hidden: names the show stands in for. An approved version wears
   it over its own file's parts (approved): a layer of the show, gone with it («إخفاء الأثاث») and in
   no file. Its racks stand exactly where the file draws them, its walls and openings stay the file's. */
export function finishBuilding(staging, building, registry, hidden, detail = 1, approved = false) {
  const all = (...layers) => layers.flatMap(l => registry[l]?.meshes || []), parts = approved ? new Map(all('WALL', 'FLOOR', 'WINDOW', 'DOOR', 'FURN').map(m => [m, filePart(m)])) : null;
  const of = (...layers) => approved ? all(...layers).map(m => parts.get(m)).filter(p => p?.box) : all(...layers);
  sealJoints(approved ? all('WALL', 'FLOOR').map(m => parts.get(m)).filter(Boolean) : of('WALL', 'FLOOR'));
  const kits = [warehouseKit(building, of('FURN'), { detail, shell: of('WALL', 'DOOR') }), facadeKit(building, of('WALL', 'WINDOW', 'DOOR'), { open: openAir, industrial: !!hallOf(building) }), roofKit(building, of('FLOOR', 'WALL'), { industrial: !!hallOf(building), objects: all('OBJ', 'FURN') })];
  for (const kit of kits) if (kit) { staging.join(kit); for (const name of kit.hide) hidden.add(name); }
}

/* A part of an approved file, as the kits read a part the studio drew: the file writes its corners in
   place on the plot, so its middle and size are read from them. box: false for a part that is not an
   upright box (an angled wall, a facet of a bay), which keeps its plain face. Nothing of it changes. */
export function filePart(mesh) {
  const p = mesh.geometry?.getAttribute?.('position'); if (!p?.count) return null;
  const low = [Infinity, Infinity, Infinity], high = [-Infinity, -Infinity, -Infinity], v = new THREE.Vector3(), at = []; mesh.updateMatrix();
  for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i).applyMatrix4(mesh.matrix).toArray(at, i * 3); for (let k = 0; k < 3; k++) { low[k] = Math.min(low[k], at[i * 3 + k]); high[k] = Math.max(high[k], at[i * 3 + k]); } }
  // the file keeps single precision: a tenth of a millimetre is what it means
  const exact = x => Math.round(x * 1e4) / 1e4, [width, height, depth] = high.map((x, k) => exact(x - low[k]));
  return { name: String(mesh.name).replace(/_seg(\d+)$/, 's$1'), material: mesh.material, quaternion: new THREE.Quaternion(), position: new THREE.Vector3(...high.map((x, k) => exact((x + low[k]) / 2))),
    geometry: { parameters: { width, height, depth } }, box: at.every((x, i) => x < low[i % 3] + .002 || x > high[i % 3] - .002) };
}

/* The design's own pieces as the studio draws them (ui/presentation-board.mjs matches them to the plan
   by place and size): a file's (approved: the record shown from one) are measured, and hiding one hides the file's. */
export function measured(meshes, approved = null) {
  if (!approved) return meshes || [];
  return (meshes || []).flatMap(mesh => {
    const part = filePart(mesh); if (!part?.box) return [];
    return [Object.defineProperty({ ...part, name: mesh.name }, 'visible', { get: () => mesh.visible, set: shown => { mesh.visible = shown; } })];
  });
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

/* What a building wears outside, chosen by its plan: the same plan always wears the same. */
const FINISHES = [
  { clad: 0x928a80, base: 0x625d57, wood: 0x5f4a3d, stone: 0xf0e9de, cap: 0x35373a, metal: 0x2d3033 },
  { clad: 0x807e7b, base: 0x545453, wood: 0x6b5344, stone: 0xf1ece4, cap: 0x303438, metal: 0x292d31 },
  { clad: 0x9e9484, base: 0x67605a, wood: 0x524139, stone: 0xf3ebdf, cap: 0x3a3836, metal: 0x312f2e },
];
const SURFACE = {
  stone: { roughness: .86 }, base: { roughness: .92 }, frame: { color: 0x2f2f2e, roughness: .42, metalness: .45 }, cap: { roughness: .9 },
  plaster: {}, metal: { roughness: .85 }, clad: { roughness: .88 }, wood: { roughness: .7 }, glow: { color: 0xfff1d6, emissive: 0xffd9a0, emissiveIntensity: .7, roughness: .4 },
};
const PATTERN = { clad: ['ashlar', 1.2], base: ['ashlar', 1.2], wood: ['slats', 1] };
const HIDES_WITH_ROOF = new Set(['cap', 'metal', 'clad', 'wood', 'glow']);   // a view cut open shows the design's own walls
const BAY = /b\d+f\d+p\d+/;   // the parts of a curved or angled bay (core/viewer.js)
const LOOKS = { x: { '-1': 'N', 1: 'S' }, z: { '-1': 'W', 1: 'E' } };

/* The finishing of the outside walls. shell: the model's wall, window and door meshes; open: whether
   a room stands under the sky (a court, a garden), whose side of a wall is an outside too.

   Every piece is laid on a part of a wall the design drew and only where that part looks out, so no
   opening is ever covered and nothing is inside a room; what stands proud stays within .6 m. */
export function facadeKit(building, shell, { open = () => false, industrial = false } = {}) {
  const floors = new Map(), indoors = new Map(), sheds = new Map(), walls = new Map(), windows = [], doors = [], finishes = Object.keys(SURFACE); let plaster = null;   // the design's own wall finish
  const nameOf = level => 'F' + (Number.isInteger(level?.index) ? level.index : 0), grade = nameOf(gradeLevel(building));
  const roofs = new Set((building?.levels || []).filter(l => l?.kind === 'roof').map(nameOf)), decks = new Map(), roofed = [];
  (building?.levels || []).forEach(level => {
    const key = nameOf(level), rooms = (building.floors?.[level?.template]?.rooms || []).filter(r => Array.isArray(r?.rect) && (level?.kind === 'roof' || !open(r)));
    (level?.kind === 'roof' ? decks : indoors).set(key, rooms.map(r => [...r.rect.map(Number), Number(r.wall_h) || Number(building.wall_h) || 3])); if (level?.kind === 'roof') indoors.set(key, []);
    for (const r of rooms) { roofed.push([key, ...r.rect.map(Number)]); if (industrial && SHED.test(String(r.role || ''))) sheds.set(`${key}|${r.id || 'room'}`, true); }
  });
  for (const mesh of shell) {
    const [layer, floor, room = '', part = ''] = String(mesh.name).split('|'); if (!indoors.has(floor)) continue;
    const q = mesh.quaternion; if (Math.abs(q.y) > 1e-4 || Math.abs(q.x) > 1e-4 || BAY.test(part)) continue;   // an angled wall, and every facet of a curved bay, keeps its plain face
    const size = sizeOf(mesh), at = mesh.position.toArray(), o = { floor, room, part, at, size, alongX: size[0] >= size[2], low: at[1] - size[1] / 2, high: at[1] + size[1] / 2 };
    o.t = o.alongX ? size[2] : size[0]; o.long = o.alongX ? size[0] : size[2]; o.line = o.alongX ? at[2] : at[0]; o.mid = o.alongX ? at[0] : at[2]; o.a = o.mid - o.long / 2; o.b = o.mid + o.long / 2;
    if (layer === 'WALL' && o.t <= .6 && !mesh.material?.transparent) { o.painted = !!mesh.material?.userData?.tint; if (!o.painted) plaster ||= mesh.material; if (!walls.has(floor)) walls.set(floor, []); walls.get(floor).push(o); }
    else if (layer === 'WINDOW') windows.push(o); else if (layer === 'DOOR') { o.glass = !!mesh.material?.transparent; doors.push(o); }
  }
  if (!walls.size) return null;
  // its colours come from the kind of building, its plot and its storeys: moving a wall does not repaint it
  const plot = [Number(building?.site?.w), Number(building?.site?.d)].every(v => v > 0) ? [Number(building.site.w), Number(building.site.d)] : null;
  const streets = statedStreets({ site: building?.site, rules: building?.meta?.acs_plot_rules, apartment: building?.meta?.acs_apartment }).map(s => s.side);
  const all = [...walls.values()].flat();
  const feet = new Map([...walls].map(([floor, row]) => [floor, Math.min(...row.map(o => o.low))])), ground = Math.min(...(walls.get(grade) || all).map(o => o.low)), buried = floor => !roofs.has(floor) && Math.max(...(walls.get(floor) || []).map(o => o.high)) < ground + .6;
  const storeys = [...walls.keys()].filter(k => !roofs.has(k) && !buried(k)).length, look = FINISHES[seedOf([building?.meta?.type, ...(plot || []), storeys].join(';')) % FINISHES.length];
  // the parts of a wall's side s (-1, 1) that look out
  const outside = (o, s) => {
    const v = o.line + s * (o.t / 2 + .3), deck = decks.get(o.floor), across = r => o.alongX ? [r[1], r[1] + r[3], r[0], r[0] + r[2]] : [r[0], r[0] + r[2], r[1], r[1] + r[3]];
    let free = [[o.a, o.b]];
    // the rooms of its own storey, and a hall that rises past it from another
    const rooms = deck || [...indoors].flatMap(([key, list]) => key === o.floor ? list : list.filter(r => Math.min(feet.get(key) + r[4], o.high) - Math.max(feet.get(key), o.low) > .8 * (o.high - o.low)));
    for (const r of rooms) {
      const [c, d, a, b] = across(r); if (v <= c + .02 || v >= d - .02) continue;
      free = free.flatMap(([l, m]) => b + o.t / 2 <= l || a - o.t / 2 >= m ? [[l, m]] : [[l, Math.min(m, a - o.t / 2)], [Math.max(l, b + o.t / 2), m]].filter(([p, q]) => q - p > .04));
    }
    return free;
  };
  const batch = key => boxBatch(PATTERN[key] ? { metres: PATTERN[key][1], world: true } : {});
  const put = (key, floor, alongX, along, y, across, l, h, t, unseen = 0) => {
    if (!floors.has(floor)) floors.set(floor, {}); const B = floors.get(floor)[key] ||= batch(key);
    return alongX ? B.box(along, y, across, l, h, t, null, unseen ? [0, 0, unseen] : null) : B.box(across, y, along, t, h, l, null, unseen ? [unseen, 0, 0] : null);
  };

  // How far a piece may stand out of a face: over a street freely, on any other side to the plot line
  // and not over the neighbour's land; a wall that stands on the line itself keeps a thin finish only.
  // A site that is no more than the building's own outline, with no street, wall or garden, is no plot anyone stated.
  const reach = axis => { const across = all.filter(o => o.alongX === (axis === 'x')).map(o => [o.line - o.t / 2, o.line + o.t / 2]).flat(); return [Math.min(...across), Math.max(...across)]; }, own = building?.site || {};
  const stated = !!plot && (streets.length > 0 || !!own.boundary_wall || own.features?.length > 0 || !!building?.meta?.acs_plot_rules || building?.meta?.acs_apartment?.plot_given === true || ['x', 'z'].some(axis => { const [low, high] = reach(axis), far = plot[axis === 'x' ? 1 : 0]; return low > .5 || far - high > .5; }));
  const reachOf = (plane, s, axis, looks) => !stated || streets.includes(looks) ? Infinity : Math.max(.08, s < 0 ? plane : plot[axis === 'x' ? 1 : 0] - plane);
  // what does not fit is pressed into the last 3 cm in its own order, so no two finishes share a plane
  const held = (out, room) => { const free = room - .03; return out <= free ? out : free + .03 * (1 - free / out); };
  // ---- the elevations: every outward part of a wall, gathered by the plane it stands in
  const faces = new Map(), tops = new Map();
  for (const o of all) { const k = `${o.floor}|${o.room}|${o.wall = o.part.replace(/s\d+$/, '')}`; tops.set(k, Math.max(tops.get(k) ?? -Infinity, o.high)); }
  for (const o of all) {
    o.top = o.high > tops.get(`${o.floor}|${o.room}|${o.wall}`) - .02; if (buried(o.floor)) continue;
    for (const s of [-1, 1]) for (const [a, b] of outside(o, s)) {
      const axis = o.alongX ? 'x' : 'z', plane = o.line + s * o.t / 2, key = `${axis}|${s}|${Math.round(plane * 20)}`; o.out = true;
      if (!faces.has(key)) faces.set(key, { alongX: o.alongX, s, plane, t: o.t, looks: LOOKS[axis][s], reach: reachOf(plane, s, axis, LOOKS[axis][s]), pieces: [], holes: [] });
      faces.get(key).pieces.push({ a, b, low: o.low, high: o.high, floor: o.floor, shed: sheds.has(`${o.floor}|${o.room}`), painted: o.painted, before: 0, after: 0 });
    }
  }
  const near = (a, b, t = .06) => Math.abs(a - b) < t;
  // two rooms drawn a wall's thickness apart leave an open joint in the face: it is closed, and the finishes run over it
  for (const f of faces.values()) for (const p of f.pieces.slice()) {
    const next = f.pieces.filter(q => q !== p && q.floor === p.floor && q.b > p.b + .01 && Math.min(p.high, q.high) - Math.max(p.low, q.low) > .1), gap = Math.min(...next.map(q => q.a)) - p.b;
    if (gap > .04 && gap < .36) for (const q of next) if (near(q.a - p.b, gap, .01)) f.pieces.push({ ...p, a: p.b, b: q.a, low: Math.max(p.low, q.low), high: Math.min(p.high, q.high), joint: true });
  }
  for (const f of faces.values()) for (const g of faces.values()) if (g.alongX !== f.alongX) for (const p of f.pieces) for (const q of g.pieces) if (p.floor === q.floor) {
    // where two outside faces meet at a corner of the building, each runs on over the wall's own thickness
    const u = g.plane - g.s * g.t / 2, v = f.plane - f.s * f.t / 2; if (!near(f.s < 0 ? q.a : q.b, v)) continue;
    const alone = low => !f.pieces.some(r => r !== p && r.floor === p.floor && (low ? near(r.b, p.a) || r.a < p.a - .06 && r.b > p.a - .36 : near(r.a, p.b) || r.b > p.b + .06 && r.a < p.b + .36));
    if (g.s < 0 && near(p.a, u) && alone(true)) { p.before = g.t / 2; p.left = g.reach; } if (g.s > 0 && near(p.b, u) && alone(false)) { p.after = g.t / 2; p.right = g.reach; }
  }
  for (const f of faces.values()) {
    f.a = Math.min(...f.pieces.map(p => p.a)); f.b = Math.max(...f.pieces.map(p => p.b)); f.low = Math.min(...f.pieces.map(p => p.low)); f.high = Math.max(...f.pieces.map(p => p.high));
    // the edge of the slab between one storey's walls and the next
    const own = f.pieces.slice();
    for (const p of own) {
      const foot = feet.get(p.floor); if (p.floor === grade || p.low > foot + .02) continue;
      const under = own.filter(q => q.floor !== p.floor && q.high <= foot + .02 && q.high > foot - .8 && Math.min(p.b, q.b) - Math.max(p.a, q.a) > .02).map(q => q.high);
      const from = under.length ? Math.max(...under) : foot - .2; if (foot - from > .01) f.pieces.push({ ...p, low: from, high: foot, slab: true });
    }
  }
  for (const [kind, list] of [['window', windows], ['door', doors]]) for (const w of list) for (const f of faces.values()) {
    if (f.alongX !== w.alongX || Math.abs(f.plane - f.s * f.t / 2 - w.line) > f.t / 2 + .06 || !f.pieces.some(p => p.floor === w.floor && w.mid > p.a - w.long && w.mid < p.b + w.long)) continue;
    if (outside({ ...w, line: f.plane - f.s * f.t / 2, t: f.t, a: w.mid - .1, b: w.mid + .1 }, f.s).length) f.holes.push({ ...w, kind });
  }
  // whether a rectangle on a face keeps clear of every opening but `but`
  const clear = (f, a, b, low, high, but = null) => !f.holes.some(h => h !== but && h.a < b - .001 && h.b > a + .001 && h.low < high - .001 && h.high > low + .001);
  // lays a finish on the walls within a rectangle of a face, over nothing but wall
  const lay = (key, f, a, b, low, high, out, only = () => true) => {
    const proud = held(out, f.reach);
    const rows = new Map();
    for (const p of f.pieces) {
      if (!only(p)) continue; const l = Math.max(a, p.a), r = Math.min(b, p.b), lo = Math.max(low, p.low), hi = Math.min(high, p.high); if (r - l < .02 || hi - lo < .02) continue;
      const k = `${p.floor}|${lo.toFixed(3)}|${hi.toFixed(3)}`, more = far => f.alongX ? held(proud, far) : 0; if (!rows.has(k)) rows.set(k, { floor: p.floor, lo, hi, spans: [] });
      rows.get(k).spans.push([l - (p.before && l < p.a + .001 ? p.before + more(p.left) : 0), r + (p.after && r > p.b - .001 ? p.after + more(p.right) : 0)]);
    }
    for (const { floor, lo, hi, spans } of rows.values()) {
      const joined = []; for (const [l, r] of spans.sort((x, y) => x[0] - y[0])) { const last = joined.at(-1); if (last && l < last[1] + .02) last[1] = Math.max(last[1], r); else joined.push([l, r]); }
      for (const [l, r] of joined) put(key, floor, f.alongX, (l + r) / 2, (lo + hi) / 2, f.plane + f.s * proud / 2, r - l, hi - lo, proud, -f.s);
    }
  };
  // one piece standing on a face: from `low` to `high`, `deep` out of it
  const stand = (key, f, floor, a, b, low, high, out) => { const deep = held(out, f.reach); if (b - a > .01 && high - low > .01) put(key, floor, f.alongX, (a + b) / 2, (low + high) / 2, f.plane + f.s * deep / 2, b - a, high - low, deep, -f.s); };
  const wall = p => !p.painted, plain = p => !industrial || !p.shed;

  // ---- which side is the front, and its main door
  const list = [...faces.values()];
  const doorOf = f => f.holes.filter(h => h.kind === 'door' && h.floor === grade && h.low < ground + .4 && h.high - h.low > 1.9 && h.long < (industrial ? 2.4 : 3.6) && !/^dock/.test(h.part));
  const worth = h => (/entr|lobby|recep|foyer/i.test(roleOf(h)) ? 2 : 0) + Math.min(h.long, 2);
  function roleOf(h) { const level = (building.levels || []).find(l => nameOf(l) === h.floor), room = (building.floors?.[level?.template]?.rooms || []).find(r => r.id === h.room); return `${room?.role || ''} ${room?.type || ''} ${h.room}`; }
  const entrances = list.flatMap(f => doorOf(f).map(h => ({ f, h, worth: worth(h) + (f.looks === streets[0] ? 4 : streets.includes(f.looks) ? 2 : 0) }))).sort((x, y) => y.worth - x.worth || x.h.mid - y.h.mid);
  const main = entrances[0] || null, front = streets[0] || main?.f.looks || null;

  // ---- the stone: the foot of the building, the whole ground storey of a tall one, a field on the front
  // A ground floor raised over a basement stands on the basement's own wall: no dark foot starts in mid-air.
  const raised = ground > .15 && [...walls.keys()].some(k => buried(k)), foot0 = raised ? ground : ground + .45;
  const type = String(building?.meta?.type || ''), tall = storeys >= 3 && !/villa|house|duplex/.test(type);
  for (const f of list) {
    if (!industrial && !raised) lay('base', f, f.a, f.b, ground, ground + .45, .05, p => p.floor === grade);
    if (industrial || tall) lay('clad', f, f.a, f.b, industrial ? ground : foot0, Infinity, .035, p => wall(p) && plain(p) && p.floor === grade);
    // every storey stands on a pale band over the edge of its slab, a shadow line beneath it
    for (const floor of new Set(f.pieces.filter(p => p.slab).map(p => p.floor))) {
      const slab = f.pieces.filter(p => p.slab && p.floor === floor), foot = slab[0].high, from = Math.min(...slab.map(p => p.low));
      lay(industrial ? 'metal' : 'stone', f, f.a, f.b, from, foot + .07, industrial ? .05 : .045, p => p.floor === floor);
    }
  }
  const fields = [];
  const field = (f, key, a, b, low, high, proud, only) => { lay(key, f, a, b, low, high, proud, only); fields.push({ f, a, b, low, high }); };
  const inField = (f, u, y) => fields.some(x => x.f === f && u > x.a && u < x.b && y > x.low && y < x.high);
  const span = f => f.b - f.a, glazed = f => f.holes.some(h => h.kind === 'window'), fronts = list.filter(f => f.looks === front && span(f) > 3).sort((x, y) => glazed(y) - glazed(x) || (y === main?.f) - (x === main?.f) || span(y) - span(x));
  if (!industrial) for (const f of fronts.slice(0, 1)) {
    // the field takes the largest window near an end of the face, whole, and stops short of its neighbours
    const own = f.holes.filter(h => glazed(f) ? h.kind === 'window' : h === main?.h), stacks = [];   // on a front without a window, over the main door
    for (const h of own) { const s = stacks.find(x => near(x.mid, h.mid, .4)); if (s) { s.a = Math.min(s.a, h.a); s.b = Math.max(s.b, h.b); s.size += h.long * (h.high - h.low); } else stacks.push({ mid: h.mid, a: h.a, b: h.b, size: h.long * (h.high - h.low) }); }
    const end = s => Math.round(Math.min(s.a - f.a, f.b - s.b) * 10); if (!stacks.length) continue;
    // its edges stand between windows, at the end of the face where that is near, and cut none
    const busy = []; for (const h of f.holes.slice().sort((x, y) => x.a - y.a)) { const last = busy.at(-1); if (last && h.a < last[1] + .3) last[1] = Math.max(last[1], h.b); else busy.push([h.a, h.b]); }
    const reach = Math.min(5, Math.max(2.8, span(f) * .24)), widest = Math.max(6.5, span(f) * .45); let a = 0, b = 0;
    const most = Math.max(...stacks.map(s => s.size)), order = stacks.sort((x, y) => (y.size > most * .8) - (x.size > most * .8) || end(x) - end(y) || x.mid - y.mid);
    if (!order.some(s => {
      const k = busy.findIndex(([l, r]) => s.mid > l && s.mid < r); if (k < 0) return false; const [l, r] = busy[k], from = k ? busy[k - 1][1] : f.a, to = busy[k + 1]?.[0] ?? f.b;
      const left = extra => { const u = Math.max((from + l) / 2, l - extra); return !k && u - f.a < 1.3 ? f.a : u; }, right = extra => { const u = Math.min((to + r) / 2, r + extra); return k === busy.length - 1 && f.b - u < 1.3 ? f.b : u; };
      a = left(.55); b = right(.55); if (b - a < reach) { if (a <= f.a) b = right(reach - (r - a)); else a = left(reach - (b - l)); } return b - a > 1.4 && b - a <= widest;
    })) continue;
    field(f, 'clad', a, b, foot0, f.high, .07, wall);
    // at a corner it turns and runs on to the first opening of the side wall
    for (const g of list) for (const [at, turn] of [[a, -1], [b, 1]]) {
      if (g.alongX === f.alongX || g.s !== turn || !near(at, turn < 0 ? f.a : f.b) || !near(at, g.plane - g.s * g.t / 2, .2)) continue;
      const line = f.plane - f.s * f.t / 2; if (!near(f.s < 0 ? g.a : g.b, line, .2)) continue;
      const first = Math.min(3.2, ...g.holes.map(h => f.s < 0 ? h.a - line - .35 : line - h.b - .35)); if (first < .7) continue;
      field(g, 'clad', f.s < 0 ? g.a : g.b - first, f.s < 0 ? g.a + first : g.b, foot0, g.high, .07, wall);
    }
  }
  // ---- timber: what ties the windows of a row, or of a stack, into one opening of the composition
  for (const f of list) {
    const own = f.holes.filter(h => h.kind === 'window' && h.floor !== grade || !tall && h.kind === 'window');
    // windows far apart that stand over each other are tied upward, windows close together along the storey
    const gaps = own.flatMap(h => { const next = own.filter(g => g.floor === h.floor && g.a > h.b).map(g => g.a - h.b); return next.length ? [Math.min(...next)] : []; }).sort((x, y) => x - y), upright = tall && gaps[gaps.length >> 1] > 1.7;
    if (upright) for (const h of own) {
      const over = own.filter(g => near(g.a, h.a, .1) && near(g.b, h.b, .1) && g.low > h.high).sort((x, y) => x.low - y.low)[0]; if (!over || over.low - h.high > 2.605 || industrial && inShed(f, h) || inField(f, h.mid, h.at[1])) continue;
      if (clear(f, h.a, h.b, h.high, over.low)) lay('wood', f, h.a, h.b, h.high, over.low, .06, wall);
    }
    for (const floor of new Set(own.map(h => h.floor))) {
      const row = own.filter(h => h.floor === floor && (!industrial || !inShed(f, h))).sort((x, y) => x.a - y.a);
      for (let k = 0; k < row.length;) {
        let n = k + 1; while (!upright && n < row.length && row[n].a - row[n - 1].b < 2.4 && inField(f, row[n].mid, row[n].at[1]) === inField(f, row[k].mid, row[k].at[1])) n++;
        const strip = row.slice(k, n), low = Math.min(...strip.map(h => h.low)), high = Math.max(...strip.map(h => h.high)); let a = strip[0].a, b = strip.at(-1).b;
        if (n - k === 1 && !upright && f.looks === front && high - low < 2.2) {   // a window alone on a long blank wall: the timber runs on beside it
          const before = Math.max(f.a, ...f.holes.filter(h => h.floor === floor && h.b <= a).map(h => h.b), ...fields.filter(x => x.f === f && x.b <= a).map(x => x.b)), after = Math.min(f.b, ...f.holes.filter(h => h.floor === floor && h.a >= b).map(h => h.a), ...fields.filter(x => x.f === f && x.a >= b).map(x => x.a));
          const run = Math.min(3.4, Math.max(a - before, after - b) * .4); if (run > 1.2 && !inField(f, strip[0].mid, strip[0].at[1])) { if (after - b >= a - before) b += run; else a -= run; }
        }
        if (n - k > 1 || b - a > strip[0].long + .1) lay('wood', f, a, b, low, high, .03, p => wall(p) && p.floor === floor);
        k = n;
      }
    }
  }
  function inShed(f, h) { return f.pieces.some(p => p.shed && p.floor === h.floor && h.mid > p.a - h.long && h.mid < p.b + h.long); }

  // ---- the openings
  for (const w of windows) {
    const H = w.high - w.low, L = w.long; if (L < .25 || H < .25) continue;
    const bar = .05, deep = .07, mid = (w.low + w.high) / 2, leaf = (along, y, l, h, t) => put('frame', w.floor, w.alongX, w.mid + along, y, w.line, l, h, t);
    for (const s of [-1, 1]) { leaf(s * (L - bar) / 2, mid, bar, H, deep); leaf(0, s < 0 ? w.low + bar / 2 : w.high - bar / 2, L, bar, deep); }
    const leaves = Math.max(1, Math.round(L / 1.15)); for (let k = 1; k < leaves; k++) leaf(-L / 2 + L * k / leaves, mid, .042, H, deep * .9);
    if (H > 2.3) leaf(0, w.low + H * .76, L, .042, deep * .9);
  }
  for (const f of list) for (const h of f.holes) {
    const shed = industrial && inShed(f, h), H = h.high - h.low; if (h.long < .25 || H < .25) continue;
    if (h.kind === 'door') {
      if (h.glass) for (const s of [-1, 1]) put('frame', h.floor, h.alongX, h.mid + s * (h.long / 2 - .03), (h.low + h.high) / 2, h.line, .06, H, .09);
      continue;
    }
    // a window stands in a thin box that runs out past the wall, so its glass lies deep in shade
    const edge = shed ? .06 : .08, deep = shed ? .05 : .16, key = shed || inField(f, h.mid, h.at[1]) ? 'metal' : 'stone', room = Math.min(edge, ...f.holes.filter(g => g !== h && g.floor === h.floor).map(g => Math.max(0, g.a >= h.b ? g.a - h.b : g.b <= h.a ? h.a - g.b : edge) / 2));
    if (room > .02) for (const s of [-1, 1]) stand(key, f, h.floor, s < 0 ? h.a - room : h.b, s < 0 ? h.a : h.b + room, h.low, h.high, deep);
    const over = !shed && h.long > 1.1 ? .36 : deep + .02, sill = h.low > feet.get(h.floor) + .15;
    if (clear(f, h.a - room, h.b + room, h.high, h.high + edge, h)) stand(over > .3 ? 'metal' : key, f, h.floor, h.a - room, h.b + room, h.high, h.high + edge, over);
    if (sill && clear(f, h.a - room, h.b + room, h.low - edge, h.low, h)) stand(key, f, h.floor, h.a - room, h.b + room, h.low - edge, h.low, deep + .03);
  }

  // ---- the main door: a surround, a thin canopy and a lamp to each side
  if (main) {
    const { f, h } = main, side = s => Math.min(.3, ...f.holes.filter(g => g !== h && g.floor === h.floor).map(g => s < 0 && g.b <= h.a + .01 ? h.a - g.b - .1 : s > 0 && g.a >= h.b - .01 ? g.a - h.b - .1 : .3)), l = side(-1), r = side(1);
    const ceiling = Math.max(...f.pieces.filter(p => p.floor === grade && !p.slab && p.a < h.mid && p.b > h.mid).map(p => p.high), h.high), top = Math.min(ceiling, h.high + .34);
    if (l > .06) stand('wood', f, h.floor, h.a - l, h.a, h.low, top, .13); if (r > .06) stand('wood', f, h.floor, h.b, h.b + r, h.low, top, .13);
    if (clear(f, h.a, h.b, h.high, top, h)) stand('wood', f, h.floor, h.a, h.b, h.high, top, .13);
    if (clear(f, h.a - .5, h.b + .5, top, top + .1, h)) stand('metal', f, h.floor, Math.max(f.a, h.a - .5), Math.min(f.b, h.b + .5), top, top + .1, .58);
    for (const s of [-1, 1]) { const u = s < 0 ? h.a - l - .24 : h.b + r + .24; if (u > f.a + .1 && u < f.b - .1 && clear(f, u - .1, u + .1, h.low + 1.75, h.low + 2.1, h) && onWall(f, u, h.low + 1.9)) stand('glow', f, h.floor, u - .05, u + .05, h.low + 1.78, h.low + 2.06, .1); }
  }
  function onWall(f, u, y) { return f.pieces.some(p => !p.slab && u - .06 > p.a && u + .06 < p.b && y - .16 > p.low && y + .18 < p.high); }

  // ---- a store's gates and its long sheeted walls
  if (industrial) for (const f of list) {
    const gates = f.holes.filter(h => h.kind === 'door' && h.floor === grade && h.long >= 2.4 && h.high - h.low >= 2.4);
    for (const h of gates) {
      const dock = /^dock/.test(h.part), up = h.high + (dock ? .5 : .16); if (!dock) { for (const s of [-1, 1]) stand('metal', f, h.floor, s < 0 ? h.a - .16 : h.b, s < 0 ? h.a : h.b + .16, h.low, up, .12); stand('metal', f, h.floor, h.a, h.b, h.high, up, .12); }
      if (clear(f, h.a - .6, h.b + .6, up + .1, up + .26, h)) stand('metal', f, h.floor, h.a - .6, h.b + .6, up + .1, up + .24, .6);
    }
    const tallest = p => p.shed && !p.slab, runs = f.pieces.filter(tallest); if (!runs.length) continue;
    const from = Math.min(...runs.map(p => p.a)), to = Math.max(...runs.map(p => p.b)), n = Math.max(1, Math.round((to - from) / 5.5));
    for (let k = 1; k < n; k++) { const u = from + (to - from) * k / n; if (clear(f, u - .3, u + .3, ground, Infinity)) lay('metal', f, u - .07, u + .07, ground, Infinity, .07, tallest); }
  }

  // ---- the corner of two walls and the joint of two rooms, left open by the design's own boxes, are closed
  for (const f of list) for (const p of f.pieces) if (p.joint && !p.slab) put('plaster', p.floor, f.alongX, (p.a + p.b) / 2, (p.low + p.high) / 2, f.plane - f.s * .024, p.b - p.a, p.high - p.low, .05);
  if (!industrial) for (const f of list) if (f.alongX) for (const p of f.pieces) if (!p.slab && p.high - p.low > .3 && !(tall && p.floor === grade && !p.painted)) {
    if (p.before) put('stone', p.floor, true, p.a - p.before / 2, (p.low + p.high) / 2, f.plane - f.s * f.t / 4, p.before + .002, p.high - p.low, f.t / 2 + .002);
    if (p.after) put('stone', p.floor, true, p.b + p.after / 2, (p.low + p.high) / 2, f.plane - f.s * f.t / 4, p.after + .002, p.high - p.low, f.t / 2 + .002);
  }

  // ---- the coping: the top of an outside wall with nothing standing on it
  const copings = new Map();
  for (const o of all) {
    if (!o.top || !o.out && !roofs.has(o.floor) || buried(o.floor) || o.high - ground < 2.2) continue;
    if (all.some(p => p !== o && p.low > o.high - .3 && p.low < o.high + .6 && covers(p, o)) || !roofs.has(o.floor) && under(o)) continue;
    const k = `${o.floor}|${o.alongX}|${o.line.toFixed(2)}|${o.high.toFixed(2)}|${o.t}`; if (!copings.has(k)) copings.set(k, []); copings.get(k).push(o);
  }
  // whether one wall stands over another in plan
  function covers(p, o) { const x = v => v.alongX ? [v.a, v.b] : [v.line - v.t / 2, v.line + v.t / 2], z = v => v.alongX ? [v.line - v.t / 2, v.line + v.t / 2] : [v.a, v.b], hit = (a, b) => Math.min(a[1], b[1]) - Math.max(a[0], b[0]) > .01; return hit(x(p), x(o)) && hit(z(p), z(o)); }
  // or a storey or the roof lies over it
  function under(o) { return [-1, 1].some(s => { const v = o.line + s * .15, [x, z] = o.alongX ? [o.mid, v] : [v, o.mid]; return roofed.some(([key, a, b, w, d]) => { const foot = feet.get(key) ?? NaN; return key !== o.floor && foot > o.high - .3 && foot < o.high + .9 && x > a && x < a + w && z > b && z < b + d; }); }); }
  for (const row of copings.values()) {
    const joined = []; for (const o of row.sort((x, y) => x.a - y.a)) { const last = joined.at(-1); if (last && o.a < last.b + .02) last.b = Math.max(last.b, o.b); else joined.push({ a: o.a, b: o.b }); }
    const o = row[0], corner = (u, low) => list.some(f => f.alongX === o.alongX && Math.abs(f.plane - f.s * f.t / 2 - o.line) < .06 && f.pieces.some(p => p.floor === o.floor && (low ? p.before && near(p.a, u) : p.after && near(p.b, u))));
    for (const { a, b } of joined) { const l = a - (corner(a, true) ? o.t / 2 + .06 : 0), r = b + (corner(b, false) ? o.t / 2 + .06 : 0); const [e, g] = [-1, 1].map(s => roofs.has(o.floor) || row.some(w => outside(w, s).length) ? .06 : 0); put(industrial ? 'metal' : 'cap', o.floor, o.alongX, (l + r) / 2, o.high + .035, o.line + (g - e) / 2, r - l, .08, o.t + e + g); }
  }

  const materials = {}, levels = new Map(), geometries = []; let triangles = 0;
  for (const [floor, B] of floors) for (const key of finishes) {
    if (!B[key] || B[key].empty) continue;
    materials[key] ||= key === 'plaster' && plaster || finish(key, look);
    const g = B[key].geometry(), mesh = new THREE.Mesh(g, materials[key]); geometries.push(g);
    mesh.name = `PQ_FACADE|${floor}|${key}`; mesh.castShadow = mesh.receiveShadow = true; mesh.userData.triangles = g.index.count / 3; triangles += mesh.userData.triangles;
    if (HIDES_WITH_ROOF.has(key) && !roofs.has(floor)) mesh.userData.ceiling = true;   // nothing stands over the roof's own
    if (!levels.has(floor)) levels.set(floor, []); levels.get(floor).push(mesh);
  }
  return { levels, hide: new Set(), triangles, dispose() { geometries.forEach(g => g.dispose()); Object.values(materials).forEach(m => { if (m !== plaster) m.dispose(); }); } };
}
function finish(key, look) {
  const pattern = PATTERN[key] && tonePattern(PATTERN[key][0]);
  const m = new THREE.MeshStandardMaterial({ ...SURFACE[key], ...(pattern ? { map: pattern.map, bumpMap: pattern.bumpMap, bumpScale: 1.2 } : {}) });
  if (look[key] !== undefined) m.color.set(look[key]); m.name = 'PQ_FACADE_' + key; return m;
}
