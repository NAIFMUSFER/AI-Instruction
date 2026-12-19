// The street beside the plot, drawn only where the design states one (owner 2026-12-08:
// «إذا أرض العميل على شارع أو شارعين أو أكثر، كيف نضيف الشارع مثل الفيديو؟»).
//
// Presentation only, like the joinery and the planting: every object is tagged
// presentation_context / visual_only and lives in the scene, never in the model or BUILDING
// group, so it is never selected, counted, exported (GLB, IFC) or compared. Site geometry is
// never invented: a street is drawn on a side the design or the plot states, never on an
// assumed one. Its width is the stated width of that street, or the plot rules' assumed 15 m
// when only its side is stated.
//
// Plan coordinates as everywhere: x grows east, z grows south; the north edge is z = 0.
// For each stated street, outward from the plot edge: a 2 m sidewalk on a 15 cm kerb, an
// asphalt carriageway (at least 3 m) with white centre-line dashes and a thin far sidewalk,
// the three as wide as the street; street lamps every ~25 m on the near sidewalk; where two
// stated streets meet at a plot corner, a junction (asphalt, no dashes) and the sidewalk
// turning the corner. A street runs a few metres on past a corner with no street beside it.
import * as THREE from 'three';

export const SIDEWALK_M = 2, KERB_M = .15, KERB_STONE_M = .15, FAR_SIDEWALK_M = 1, MIN_CARRIAGEWAY_M = 3;
export const ASSUMED_STREET_WIDTH_M = 15, LAMP_EVERY_M = 25, RUN_ON_M = 8, DASH_M = 3, GAP_M = 3, LINE_M = .15;
export const MAX_STREETS = 4;
// Keep the pole (radius .07 m) and its base away from any stated entrance.
// These distances are visual clearances, not turning or utility standards.
export const LAMP_CLEAR_M = .8;
const ASPHALT_TOP = .03, PAINT_TOP = ASPHALT_TOP + .006, POLE_M = 6, ARM_M = 1.5;
const SIDES = ['N', 'E', 'S', 'W'];
const NORMAL = {N: [0, -1], S: [0, 1], W: [-1, 0], E: [1, 0]};
// The street surfaces as render/realism.mjs PBR_PRESETS has them (asphalt, paving, coping,
// steel_painted) and its road marking: the visitor's viewer, which does not load realism,
// gets the same colours; tests/remediation/test_street_band_layout.mjs keeps them equal.
export const STREET_SURFACES = {
  asphalt: {preset: 'asphalt', color: '#3a3a3d', roughness: .95, metalness: 0},
  paving: {preset: 'paving', color: '#d3c9b5', roughness: .82, metalness: 0},
  kerb: {preset: 'coping', color: '#ece5d6', roughness: .6, metalness: 0},
  paint: {preset: null, color: '#f4f3ee', roughness: .55, metalness: 0},
  lamp: {preset: 'steel_painted', color: '#5f6a72', roughness: .5, metalness: .15},
  light: {preset: null, color: '#fff6e4', roughness: .5, metalness: 0, emissive: '#fff6e4'},
};
const KINDS = ['asphalt', 'paving', 'kerb', 'paint', 'lamp', 'light'];
const GROUNDED = new Set(['asphalt', 'paving', 'kerb']);   // reach down to the ground under them

const num = v => typeof v === 'number' && Number.isFinite(v);
const side = v => {
  const s = typeof v === 'string' ? v.trim().toUpperCase() : '';
  return SIDES.includes(s) ? s : null;
};
const width = v => num(v) && v >= 4 && v <= 120 ? v : null;

/** The streets a design states, front (entrance) street first: [{side, width, source}].
 *  width is the street's stated width or the assumed 15 m (source 'assumed').
 *  rules: stamped or summarised plot rules (acs_plot_rules.summary): their streets only
 *  when the owner gave them (street_source 'user'); assumed streets are never drawn.
 *  site: a model's site: site.streets as "N" or {side|edge, width|width_m}, with
 *  site.street_widths_m per side (then site.street_width_m is the front's) or one
 *  site.street_width_m for every street, as the designer's site sheet reads it.
 *  apartment: the visitor's local apartment (meta.acs_apartment): its street_edge when the
 *  owner's words named the entrance side (understanding.entrance.source 'text'). */
export function statedStreets({site = null, rules = null, apartment = null} = {}) {
  const out = [];
  const add = (s, w, source) => {
    if (s && out.length < MAX_STREETS && !out.some(row => row.side === s))
      out.push({side: s, width: w ?? ASSUMED_STREET_WIDTH_M, source: w == null ? 'assumed' : source});
  };
  if (rules && typeof rules === 'object' && Array.isArray(rules.streets) && typeof rules.street_source === 'string') {
    if (rules.street_source !== 'user') return out;
    const widths = rules.street_widths_m && typeof rules.street_widths_m === 'object' ? rules.street_widths_m : {};
    const sources = rules.street_width_sources && typeof rules.street_width_sources === 'object' ? rules.street_width_sources : {};
    rules.streets.forEach((value, i) => {
      const s = side(value), w = width(widths[s]) ?? (i === 0 ? width(rules.street_width_m) : null);
      const given = (sources[s] ?? (i === 0 ? rules.street_width_source : null)) === 'user';
      add(s, given ? w : null, 'user');
    });
    return out;
  }
  if (site && typeof site === 'object') {
    const list = Array.isArray(site.streets) ? site.streets : site.streets != null ? [site.streets] : [];
    const perSide = site.street_widths_m && typeof site.street_widths_m === 'object' ? site.street_widths_m : null;
    const shared = width(site.street_width_m) ?? width(site.street_width);
    list.forEach(item => {
      const s = side(item && typeof item === 'object' ? item.side ?? item.edge : item);
      if (!s) return;
      const own = item && typeof item === 'object' ? width(item.width_m) ?? width(item.width) : null;
      add(s, width(perSide?.[s]) ?? own ?? (!perSide || !out.length ? shared : null), 'user');
    });
    if (out.length) return out;
  }
  if (apartment && typeof apartment === 'object' && apartment.understanding?.entrance?.source === 'text')
    add(side(apartment.street_edge), null, 'user');
  return out;
}

// [x0,z0,x1,z1] of the strip `along` a0..a1 the edge and d0..d1 out from it.
function strip(plot, s, a0, a1, d0, d1) {
  const [x0, z0, x1, z1] = plot;
  return s === 'N' ? [a0, z0 - d1, a1, z0 - d0] : s === 'S' ? [a0, z1 + d0, a1, z1 + d1]
    : s === 'W' ? [x0 - d1, a0, x0 - d0, a1] : [x1 + d0, a0, x1 + d1, a1];
}
// The two plot corners at the ends of a side, low end first, each as the side across it.
const ENDS = {N: ['W', 'E'], S: ['W', 'E'], W: ['N', 'S'], E: ['N', 'S']};
const box = ([x0, z0, x1, z1], y0, y1) => [x0, y0, z0, x1, y1, z1];

// The public site plan calls the measurement side / a / b. An approved
// GLTF uses gateOnPlot's edge / from / to. Both are in world metres. Merge
// adjoining clearances so a thin pier never becomes a post location.
function lampExclusions(gates, street, lo, hi) {
  const spans = [];
  for (const gate of Array.isArray(gates) ? gates : []) {
    if (side(gate?.side ?? gate?.edge) !== street) continue;
    const a = gate.a ?? gate.from, b = gate.b ?? gate.to;
    if (!num(a) || !num(b)) continue;
    const x = Math.max(lo, Math.min(a, b)), y = Math.min(hi, Math.max(a, b));
    if (y > x) spans.push([x - LAMP_CLEAR_M, y + LAMP_CLEAR_M]);
  }
  const merged = [];
  for (const span of spans.sort((a, b) => a[0] - b[0])) {
    const prev = merged.at(-1);
    if (prev && span[0] <= prev[1]) prev[1] = Math.max(prev[1], span[1]);
    else merged.push(span);
  }
  return merged;
}

// Stick to each lamp's own interval with at least 4 m to the next lamp.
// Omit the lamp if every possible position in its interval blocks a gate.
function lampPosition(target, step, blocked) {
  const span = blocked.find(([a, b]) => a < target && target < b);
  if (!span) return target;
  const [left, right] = span;
  const closest = target - left <= right - target ? left : right;
  return Math.abs(closest - target) <= step / 2 - 2 ? closest : null;
}

/** The street band of a plot [x0,z0,x1,z1] (metres) for the stated streets
 *  ([{side, width}], statedStreets()): boxes by surface, heights from the street level
 *  (0) up, and what was laid out. Pure: no three.js object is made. */
export function streetBandLayout(plot, streets, gates = []) {
  const boxes = Object.fromEntries(KINDS.map(k => [k, []]));
  const layout = {plot, streets: [], bands: [], junctions: [], lamps: [], dashes: 0, boxes};
  if (!Array.isArray(plot) || plot.length !== 4 || !plot.every(num) || !(plot[2] > plot[0] && plot[3] > plot[1])) return layout;
  const rows = [];
  for (const row of Array.isArray(streets) ? streets : []) {
    const s = side(row?.side);
    if (!s || rows.some(r => r.side === s) || rows.length >= MAX_STREETS) continue;
    const w = width(row.width) ?? ASSUMED_STREET_WIDTH_M;
    const carriageway = Math.max(MIN_CARRIAGEWAY_M, w - SIDEWALK_M - FAR_SIDEWALK_M);
    const far = Math.max(0, Math.min(FAR_SIDEWALK_M, w - SIDEWALK_M - carriageway));
    rows.push({side: s, width: w, source: row.source || null, carriageway, far, total: SIDEWALK_M + carriageway + far});
  }
  const by = Object.fromEntries(rows.map(r => [r.side, r]));
  const [x0, z0, x1, z1] = plot;
  for (const r of rows) {
    const s = r.side, alongX = s === 'N' || s === 'S';
    const [lowSide, highSide] = ENDS[s];
    const lo = alongX ? x0 : z0, hi = alongX ? x1 : z1;
    const a0 = by[lowSide] ? lo : lo - RUN_ON_M, a1 = by[highSide] ? hi : hi + RUN_ON_M;
    const c0 = SIDEWALK_M, c1 = SIDEWALK_M + r.carriageway;
    boxes.paving.push(box(strip(plot, s, a0, a1, 0, SIDEWALK_M - KERB_STONE_M), 0, KERB_M));
    boxes.kerb.push(box(strip(plot, s, a0, a1, SIDEWALK_M - KERB_STONE_M, SIDEWALK_M), 0, KERB_M + .01));
    boxes.asphalt.push(box(strip(plot, s, a0, a1, c0, c1), 0, ASPHALT_TOP));
    if (r.far > 0) {
      const stone = Math.min(KERB_STONE_M, r.far);
      boxes.kerb.push(box(strip(plot, s, a0, a1, c1, c1 + stone), 0, KERB_M + .01));
      if (r.far > stone) boxes.paving.push(box(strip(plot, s, a0, a1, c1 + stone, r.total), 0, KERB_M));
    }
    // White centre-line dashes along the carriageway, never into a junction.
    const mid = (c0 + c1) / 2;
    for (let a = a0 + GAP_M / 2; a + DASH_M <= a1 - GAP_M / 2 + 1e-6; a += DASH_M + GAP_M) {
      boxes.paint.push(box(strip(plot, s, a, a + DASH_M, mid - LINE_M / 2, mid + LINE_M / 2), ASPHALT_TOP, PAINT_TOP));
      layout.dashes++;
    }
    // Street lamps on the near sidewalk by the kerb, their arms over the carriageway.
    const run = a1 - a0, count = Math.max(1, Math.round(run / LAMP_EVERY_M)), step = run / count;
    const blocked = lampExclusions(gates, s, lo, hi);
    for (let k = 0; k < count; k++) {
      const a = lampPosition(a0 + step * (k + .5), step, blocked), at = SIDEWALK_M - .45;
      if (a === null) continue;
      boxes.lamp.push(box(strip(plot, s, a - .07, a + .07, at - .07, at + .07), KERB_M, KERB_M + POLE_M));
      boxes.lamp.push(box(strip(plot, s, a - .05, a + .05, at, at + ARM_M), KERB_M + POLE_M - .1, KERB_M + POLE_M));
      boxes.light.push(box(strip(plot, s, a - .14, a + .14, at + ARM_M - .5, at + ARM_M), KERB_M + POLE_M - .2, KERB_M + POLE_M - .08));
      const [px0, pz0, px1, pz1] = strip(plot, s, a, a, at, at);
      layout.lamps.push({side: s, x: (px0 + px1) / 2, z: (pz0 + pz1) / 2});
    }
    const rect = strip(plot, s, a0, a1, 0, r.total);
    layout.bands.push({side: s, rect, normal: NORMAL[s], total: r.total, far: r.far, run: [a0, a1]});
    layout.streets.push({side: s, width: r.width, source: r.source, carriageway: r.carriageway, far: r.far, total: r.total});
  }
  // Junctions: where two stated streets meet at a plot corner.
  for (const [a, b] of [['N', 'W'], ['N', 'E'], ['S', 'W'], ['S', 'E']]) {
    if (!by[a] || !by[b]) continue;
    const ta = by[a].total, tb = by[b].total, s = SIDEWALK_M;
    const [fx0, fx1] = b === 'E' ? [x1, x1 + tb] : [x0 - tb, x0], [nx0, nx1] = b === 'E' ? [x1, x1 + s] : [x0 - s, x0];
    const [fz0, fz1] = a === 'N' ? [z0 - ta, z0] : [z1, z1 + ta], [nz0, nz1] = a === 'N' ? [z0 - s, z0] : [z1, z1 + s];
    boxes.paving.push(box([nx0, nz0, nx1, nz1], 0, KERB_M));   // the sidewalk turns the corner
    boxes.asphalt.push(box(b === 'E' ? [nx1, fz0, fx1, fz1] : [fx0, fz0, nx0, fz1], 0, ASPHALT_TOP));
    boxes.asphalt.push(box(a === 'N' ? [nx0, fz0, nx1, nz0] : [nx0, nz1, nx1, fz1], 0, ASPHALT_TOP));
    layout.junctions.push({corner: a + b, rect: [fx0, fz0, fx1, fz1]});
  }
  return layout;
}

/** The band as instanced meshes, one draw a surface, in a presentation group. level: the
 *  street level (the ground beside the plot); bottom: the lowest ground under it, which the
 *  sidewalks and the asphalt reach down to; look: a createLook() (render/realism.mjs), so
 *  the surfaces follow «خامات واقعية»; clippingPlanes: the viewer's cut. */
export function createStreetBand(layout, {level = 0, bottom = null, look = null, group = 'site', clippingPlanes = null} = {}) {
  const root = new THREE.Group();
  root.name = 'PQ_STREET_BAND';
  const tag = node => Object.assign(node.userData, {presentation_context: true, visual_only: true, presentationOnly: true});
  tag(root);
  const owned = [], matrix = new THREE.Matrix4(), q = new THREE.Quaternion();
  const counts = {streets: layout.streets.length, junctions: layout.junctions.length, lamps: layout.lamps.length, dashes: layout.dashes, boxes: 0};
  const low = num(bottom) ? Math.min(bottom, level) : level;
  for (const kind of KINDS) {
    const list = layout.boxes[kind];
    if (!list.length) continue;
    const surface = STREET_SURFACES[kind];
    const material = new THREE.MeshStandardMaterial({color: surface.color, roughness: surface.roughness, metalness: surface.metalness});
    // At the long framing distance of a warehouse the 3 cm asphalt,
    // 6 mm lines and ground can share one depth value. Separate the depth
    // tests only. Preserve world elevations for walks, cuts and exports.
    if (GROUNDED.has(kind) || kind === 'paint') {
      material.polygonOffset = true;
      material.polygonOffsetUnits = kind === 'paint' ? -6 : -3;
    }
    if (surface.emissive) { material.emissive.set(surface.emissive); material.emissiveIntensity = .6; }
    if (clippingPlanes) { material.clippingPlanes = clippingPlanes; material.clipShadows = true; }
    const geometry = new THREE.BoxGeometry(1, 1, 1);
    const mesh = new THREE.InstancedMesh(geometry, material, list.length);
    list.forEach(([bx0, by0, bz0, bx1, by1, bz1], i) => {
      const y0 = GROUNDED.has(kind) && by0 === 0 ? low - level : by0;
      mesh.setMatrixAt(i, matrix.compose(new THREE.Vector3((bx0 + bx1) / 2, level + (y0 + by1) / 2, (bz0 + bz1) / 2), q,
        new THREE.Vector3(Math.max(1e-3, bx1 - bx0), Math.max(1e-3, by1 - y0), Math.max(1e-3, bz1 - bz0))));
    });
    mesh.instanceMatrix.needsUpdate = true;
    mesh.name = 'PQ_STREET_' + kind.toUpperCase();
    mesh.castShadow = false; mesh.receiveShadow = kind !== 'light'; mesh.frustumCulled = false;
    tag(mesh); mesh.userData.streetPart = kind;
    if (look && surface.preset) look.assign(mesh, surface.preset, {group});
    owned.push(geometry, material); root.add(mesh);
    counts.boxes += list.length;
  }
  const triangles = counts.boxes * 12;
  root.userData.acs_street_band = {sides: layout.streets.map(s => s.side), widths: Object.fromEntries(layout.streets.map(s => [s.side, s.width])),
    sources: Object.fromEntries(layout.streets.map(s => [s.side, s.source])), junctions: layout.junctions.map(j => j.corner), lamps: counts.lamps, triangles};
  return {group: root, counts, triangles, layout,
    dispose() { root.removeFromParent(); for (const item of owned) item.dispose(); for (const mesh of root.children) mesh.dispose?.(); }};
}

/** The «مستوى الشارع» eye on the far sidewalk of the stated street it looks from: on the
 *  line from the target out through `position`, where that line crosses the middle of the
 *  far sidewalk. Only when the eye stands nearer than that (the whole building is still in
 *  view from further back); else null and the eye stays where it was framed. */
export function sidewalkEye(layout, position, target, level = 0) {
  const dx = position.x - target.x, dz = position.z - target.z, len = Math.hypot(dx, dz);
  if (!(len > 1e-6)) return null;
  const [x0, z0, x1, z1] = layout.plot || [];
  let best = null;
  for (const band of layout.bands || []) {
    const [nx, nz] = band.normal, along = (dx * nx + dz * nz) / len;
    if (along < .6) continue;   // not the street the eye looks from
    const out = band.total - Math.max(band.far, .5) / 2;
    const edge = band.side === 'N' ? -z0 : band.side === 'S' ? z1 : band.side === 'W' ? -x0 : x1;
    const reach = (edge + out - (target.x * nx + target.z * nz)) / along;
    if (reach > 0 && (!best || along > best.along)) best = {along, reach};
  }
  if (!best || best.reach <= len) return null;
  return new THREE.Vector3(target.x + dx / len * best.reach, level + KERB_M + 1.6, target.z + dz / len * best.reach);
}

const SIDE_AR = {N: 'الشمال', E: 'الشرق', S: 'الجنوب', W: 'الغرب'};
const metres = v => Number(v).toLocaleString('ar-SA');
/** What the viewer's «حدود العرض» says of the street drawn (layout.streets), '' with none. */
export function streetNote(streets) {
  const rows = (Array.isArray(streets) ? streets : []).filter(s => SIDE_AR[s?.side]);
  if (!rows.length) return '';
  const each = rows.map(s => 'من جهة ' + SIDE_AR[s.side] + (s.source === 'assumed'
    ? ' (عرضه غير مذكور فرُسم ' + metres(ASSUMED_STREET_WIDTH_M) + ' م)' : ' (عرضه ' + metres(s.width) + ' م)'));
  return (rows.length > 1 ? 'الشوارع بجانب الأرض ' : 'الشارع بجانب الأرض ') + each.join(' و')
    + ' للعرض فقط: رصيف وأسفلت وأعمدة إنارة تقريبية على الجهات التي يذكرها التصميم وحدها، تُرسم في جهازك ولا تدخل في النسخة المعتمدة ولا في التصدير ولا في الحسابات.';
}

/** The top faces of the band (the software view draws them flat): [{points, color}]. */
export function streetBandTops(layout, level = 0) {
  const tops = [];
  for (const kind of ['asphalt', 'paving', 'kerb', 'paint']) {
    const color = parseInt(STREET_SURFACES[kind].color.slice(1), 16);
    for (const [bx0, , bz0, bx1, by1, bz1] of layout.boxes[kind]) {
      const y = level + by1;
      tops.push({kind, color, points: [{x: bx0, y, z: bz0}, {x: bx0, y, z: bz1}, {x: bx1, y, z: bz1}, {x: bx1, y, z: bz0}]});
    }
  }
  return tops;
}
