/* A warehouse drawn as one is built: racks with braced frames, beams and wire decks, pallets of
   real cartons, crates on the picking shelves, a ribbed roof with its lamps (owner, 2026-12-23:
   the look must rise for every kind of building, the warehouse too).

   PRESENTATION ONLY. The model's own racks give every position and size: a row, its levels, its
   loads and its bays are where the design put them, and nothing is added to a level the design
   left empty. The plain boxes they were drawn with are hidden while this is shown, as furniture's
   are (ui/workspace-ui-wiring.js buildStaging); switching the show off brings them back, and the
   plan, the counts and the exported files never see any of this. The loads are a picture of
   stock, not a storage capacity. */
import * as THREE from 'three';
import { numberSheet, sheetPattern, tonePattern } from './surface-patterns.mjs';

// The bay of each kind of rack, as core/viewer.js RACK_DEF lays it out.
const BAY = { pallet: 2.7, shelf: 1.2, bin: .9, mezz: 3, flow: 1.5, cage: 1.2 };
const NAME = /^FURN\|(F-?\d+)\|([^|]+)\|(rack|goods|post|beam)(\d+)r(\d+)(?:L(\d+))?(?:s(\d+)|p(\d+))?$/;
const CARTON = ['#c39a66', '#b98d57', '#cda878', '#b08250', '#d0b083'];
const CRATE = ['#2f63a8', '#2f63a8', '#6e7780', '#d8a52c', '#3f7d5a'];

function seeded(seed) { let a = seed >>> 0; return () => { a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
export function seedOf(text) { let h = 2166136261; for (const ch of String(text)) { h ^= ch.codePointAt(0); h = Math.imul(h, 16777619); } return h >>> 0; }

/* Boxes gathered into one mesh, each face laid out in metres (`fit`: one picture to a face; `world`:
   by its place in the building, so a pattern runs on from box to box). `unseen`: the direction of a
   face against a wall, left out. */
export function boxBatch({ fit = false, metres = 1, world = false } = {}) {
  const pos = [], nrm = [], uv = [], idx = [];
  const FACES = [[0, 1, 2, 1], [0, -1, 2, 1], [1, 1, 0, 2], [1, -1, 0, 2], [2, 1, 0, 1], [2, -1, 0, 1]];
  return {
    get empty() { return !idx.length; },
    box(cx, cy, cz, w, h, d, turn = null, unseen = null) {
      const half = [w / 2, h / 2, d / 2], at = [cx, cy, cz];
      for (const [axis, sign, u, v] of FACES) {
        if (unseen && unseen[axis] === sign) continue;
        const start = pos.length / 3;
        for (const [a, b] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
          const p = [0, 0, 0], n = [0, 0, 0]; p[axis] = sign * half[axis]; p[u] = a * half[u]; p[v] = b * half[v]; n[axis] = sign;
          if (turn) { const q = new THREE.Vector3(...p).applyMatrix4(turn), m = new THREE.Vector3(...n).transformDirection(turn); q.toArray(p); m.toArray(n); }
          pos.push(p[0] + at[0], p[1] + at[1], p[2] + at[2]); nrm.push(...n);
          if (world) uv.push((p[u] + at[u]) / metres, (p[v] + at[v]) / metres);
          else uv.push(fit ? (a + 1) / 2 : (a + 1) * half[u] / metres, fit ? (b + 1) / 2 : (b + 1) * half[v] / metres);
        }
        const flip = (axis === 1 ? -1 : 1) * (axis === 0 ? -1 : 1) * sign < 0;
        idx.push(...(flip ? [0, 2, 1, 0, 3, 2] : [0, 1, 2, 0, 2, 3]).map(k => start + k));
      }
      return this;
    },
    geometry() {
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(nrm, 3));
      g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx); return g;
    },
  };
}

// ------------------------------------------------------------- the parts ----
// One upright frame, H high and `depth` across (along z): two posts, their feet and the bracing.
function frameGeometry(H, depth, heavy) {
  const b = boxBatch({ metres: .5 }), t = heavy ? .09 : .04, half = depth / 2 - t / 2 - (heavy ? .0 : .005);
  for (const s of [-1, 1]) {
    b.box(0, H / 2, s * half, t, H, t);
    if (heavy) b.box(0, .008, s * half, .18, .016, .16);
  }
  const step = heavy ? 1.1 : Math.max(.5, H / 3), n = Math.max(1, Math.floor((H - .2) / step)), rise = (H - .2) / n, k = heavy ? .035 : .016;
  for (let i = 0; i < n; i++) {
    const y = .1 + rise * (i + .5), a = Math.atan2(rise, half * 2) * (i % 2 ? -1 : 1);
    if (heavy) b.box(0, y, 0, k, k, Math.hypot(rise, half * 2) - t, new THREE.Matrix4().makeRotationX(a));
    b.box(0, .1 + rise * i, 0, k, k, half * 2 - t);
  }
  b.box(0, H - .1, 0, k, k, half * 2 - t);
  return b.geometry();
}
// A pallet: five boards over three bearers, one metre each way, 0.14 high from its own floor.
function palletGeometry() {
  const b = boxBatch({ metres: .6 });
  for (let k = 0; k < 5; k++) b.box(0, .129, -.44 + k * .22, 1, .022, .15);
  for (const x of [-.44, 0, .44]) { b.box(x, .068, 0, .1, .1, 1); b.box(x, .009, 0, .1, .018, 1); }
  return b.geometry();
}
// What stands on a pallet, one metre in every direction: cartons in courses, each a little out of line.
function cartonLoad(across, deep, courses, seed) {
  const b = boxBatch({ fit: true }), R = seeded(seed), w = 1 / across, d = 1 / deep, h = 1 / courses;
  for (let y = 0; y < courses; y++) for (let x = 0; x < across; x++) for (let z = 0; z < deep; z++) {
    if (y > 0 && y < courses - 1 && x > 0 && x < across - 1 && z > 0 && z < deep - 1) continue;   // never seen
    if (y === courses - 1 && R() < .09) continue;
    b.box(-.5 + w * (x + .5) + (R() - .5) * .012, h * (y + .5), -.5 + d * (z + .5) + (R() - .5) * .012, w * .975, h * .985, d * .975);
  }
  return b.geometry();
}
// A picking crate, one metre in every direction: its body, a rim and a label.
function crateGeometry() {
  const b = boxBatch();
  b.box(0, .44, 0, .93, .88, .93); b.box(0, .93, 0, 1, .14, 1);
  return b.geometry();
}

function materials(clippingPlanes) {
  const clip = clippingPlanes ? { clippingPlanes, clipShadows: true } : {};
  const std = o => new THREE.MeshStandardMaterial({ metalness: 0, ...clip, ...o });
  const wood = tonePattern('wood'), carton = tonePattern('carton'), sheet = name => sheetPattern(name);
  const m = {
    post: std({ color: 0xffffff, roughness: .5, metalness: .25, map: sheet('upright') }),
    shelfpost: std({ color: 0x8b939b, roughness: .5, metalness: .35 }),
    beam: std({ color: 0xffffff, roughness: .48, metalness: .2, map: sheet('beam') }),
    edge: std({ color: 0xffffff, roughness: .6, metalness: .15, map: sheet('edge') }),
    mesh: std({ color: 0xb9bfc4, roughness: .5, metalness: .4, map: sheet('wire'), alphaTest: .4, side: THREE.DoubleSide }),
    deck: std({ color: 0xaeb4ba, roughness: .55, metalness: .3 }),
    wood: std({ color: 0xc49a66, roughness: .85, map: wood?.map || null }),
    carton: std({ color: 0xffffff, roughness: .9, map: carton?.map || null, bumpMap: carton?.bumpMap || null, bumpScale: .5 }),
    film: std({ color: 0xe9eef0, roughness: .22, map: sheet('film') }),
    crate: std({ color: 0xffffff, roughness: .55 }),
    guard: std({ color: 0xffffff, roughness: .6, map: sheet('hazard') }),
    ribbed: std({ color: 0xe7e9ea, roughness: .6, metalness: .1, map: sheet('ribs'), side: THREE.DoubleSide }),
    steel: std({ color: 0xc9ced2, roughness: .5, metalness: .3 }),
    clad: std({ color: 0xdfe2e1, roughness: .58, metalness: .12, map: sheet('ribs') }),
    dado: std({ color: 0x8d9290, roughness: .9 }),
    band: std({ color: 0x1f5b4c, roughness: .5, metalness: .1, map: sheet('ribs') }),
    door: std({ color: 0xffffff, roughness: .5, map: sheet('sectional') }),
    number: std({ color: 0x1f5b4c, roughness: .6, map: numberSheet(), transparent: true, polygonOffset: true, polygonOffsetFactor: -2 }),
    rubber: std({ color: 0x1b1d1f, roughness: .95 }),
    roller: std({ color: 0xb4babf, roughness: .35, metalness: .5 }),
    lamp: new THREE.MeshBasicMaterial({ color: 0xfffaf0, ...clip }),
    shade: std({ color: 0x3d4247, roughness: .5, metalness: .4 }),
  };
  for (const [k, v] of Object.entries(m)) { v.name = 'PQ_WAREHOUSE_' + k; v.userData.presentationOnly = true; }
  return m;
}

export const sizeOf = mesh => { const p = mesh.geometry.parameters; return p && p.width > 0 ? [p.width, p.height, p.depth] : new THREE.Box3().setFromObject(mesh).getSize(new THREE.Vector3()).toArray(); };

/* The rows of racking among the model's furniture meshes. */
export function rackRows(meshes) {
  const rows = new Map();
  for (const mesh of meshes) {
    const m = NAME.exec(mesh.name || ''); if (!m) continue;
    const [, floor, room, part, rack, row, level] = m, key = `${floor}|${room}|${rack}|${row}`;
    let r = rows.get(key); if (!r) { r = { floor, room, rack: +rack, row: +row, decks: [], loads: [], posts: [], hide: [] }; rows.set(key, r); }
    const box = { at: mesh.position.toArray(), size: sizeOf(mesh), level: level === undefined ? null : +level };
    if (part === 'rack') r.decks.push(box); else if (part === 'goods') r.loads.push(box); else if (part === 'post') r.posts.push(box);
    r.hide.push(mesh.name);
  }
  return [...rows.values()].filter(r => r.decks.length && r.posts.length);
}

/* The kit of a building: the meshes of each storey, the names of the boxes they stand in for. */
// meshes: the model's furniture; shell: its walls and doors, for the cladding and the loading doors.
export function warehouseKit(building, meshes, { detail = 1, clippingPlanes = null, shell = [] } = {}) {
  const hall = hallOf(building), rows = hall || (building?.floors && meshes.length) ? rackRows(meshes) : [];
  if (!rows.length && !hall) return null;
  const M = materials(clippingPlanes), hide = new Set(), levels = new Map(), geometries = [];
  const put = (floor, mesh, ceiling = false) => { if (!levels.has(floor)) levels.set(floor, []); if (ceiling) mesh.userData.ceiling = true; levels.get(floor).push(mesh); };
  const plain = (floor, batch, key, { cast = true, ceiling = false } = {}) => {
    if (batch.empty) return; const g = batch.geometry(); geometries.push(g);
    const mesh = new THREE.Mesh(g, M[key]); mesh.name = `PQ_WAREHOUSE|${floor}|${key}`; mesh.castShadow = cast; mesh.receiveShadow = true;
    mesh.userData.triangles = g.index.count / 3; put(floor, mesh, ceiling);
  };
  const crowd = (floor, geometry, key, list, { cast = true, ceiling = false } = {}) => {
    if (!list.length) return; if (!geometries.includes(geometry)) geometries.push(geometry);
    const mesh = new THREE.InstancedMesh(geometry, M[key], list.length); mesh.name = `PQ_WAREHOUSE|${floor}|${key}`;
    list.forEach((e, i) => { mesh.setMatrixAt(i, e.m); if (e.c) mesh.setColorAt(i, e.c); });
    mesh.computeBoundingBox(); mesh.computeBoundingSphere(); mesh.castShadow = cast; mesh.receiveShadow = true;
    mesh.userData.triangles = list.length * geometry.index.count / 3; put(floor, mesh, ceiling);
  };
  const colours = list => list.map(c => new THREE.Color(c)), cartons = colours(CARTON), crates = colours(CRATE);
  const pose = (x, y, z, sx, sy, sz, turn = 0) => new THREE.Matrix4().compose(new THREE.Vector3(x, y, z), new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), turn), new THREE.Vector3(sx, sy, sz));

  const floors = new Map();
  const of = floor => { if (!floors.has(floor)) floors.set(floor, { beam: boxBatch(), edge: boxBatch(), mesh: boxBatch({ metres: .5 }), deck: boxBatch(), guard: boxBatch({ metres: .6 }), frames: new Map(), pallets: [], film: [], a: [], b: [], crates: [], boxes: [] }); return floors.get(floor); };
  const kinds = new Map();
  for (const level of building?.levels || []) for (const room of building.floors?.[level.template]?.rooms || [])
    (Array.isArray(room.racks) ? room.racks : []).forEach((rack, i) => kinds.set(`F${Number.isInteger(level.index) ? level.index : 0}|${room.id || 'room'}|${i}`, { kind: rack.kind, bay: Number(rack.bay) || 0 }));

  for (const row of rows) {
    const F = of(row.floor), R = seeded(seedOf(row.floor + row.room + row.row + '.' + row.rack));
    const deck = row.decks[0], alongX = deck.size[0] >= deck.size[2], u = alongX ? 0 : 2, v = alongX ? 2 : 0;
    const run = deck.size[u], depth = deck.size[v], mid = deck.at[u], line = deck.at[v];
    const base = row.posts[0].at[1] - row.posts[0].size[1] / 2, H = row.posts[0].size[1];
    const given = kinds.get(`${row.floor}|${row.room}|${row.rack}`) || {}, kind = BAY[given.kind] ? given.kind : 'pallet';
    const heavy = kind === 'pallet' || kind === 'mezz', bay = given.bay > .3 ? given.bay : BAY[kind];
    const place = (batch, along, y, across, l, h, w) => alongX ? batch.box(mid + along, y, line + across, l, h, w) : batch.box(line + across, y, mid + along, w, h, l);
    for (const name of row.hide) hide.add(name);
    // the frames, one at every bay of the design's rack
    const n = Math.max(1, Math.min(60, Math.floor(run / bay + .02))), gauge = `${H.toFixed(2)}|${depth.toFixed(2)}|${heavy ? 1 : 0}`;
    if (!F.frames.has(gauge)) F.frames.set(gauge, { geometry: frameGeometry(H, depth, heavy), heavy, list: [] });
    for (let k = 0; k <= n; k++) {
      const s = -run / 2 + (heavy ? .05 : .02) + (run - (heavy ? .1 : .04)) * k / n, x = alongX ? mid + s : line, z = alongX ? line : mid + s;
      F.frames.get(gauge).list.push({ m: pose(x, base, z, 1, 1, 1, alongX ? 0 : Math.PI / 2) });
    }
    // the levels
    for (const d of row.decks) {
      const y = d.at[1];
      if (heavy) {
        for (const s of [-1, 1]) place(F.beam, 0, y - .02, s * (depth / 2 - .025), run - .1, .12, .05);
        place(F.mesh, 0, y + .038, 0, run - .12, .006, depth - .1);
      } else {
        place(F.deck, 0, y + .02, 0, run - .05, .022, depth - .03);
        for (const s of [-1, 1]) place(F.edge, 0, y + .012, s * (depth / 2 - .008), run - .05, .045, .012);
      }
    }
    // a guard at each end of a heavy row, where a truck turns into the aisle
    if (heavy) for (const s of [-1, 1]) place(F.guard, s * (run / 2 + .07), base + .2, 0, .06, .4, depth + .06);
    // the loads, inside the boxes the design drew them as
    for (const load of row.loads) {
      const l = load.size[u], h = load.size[1], w = load.size[v], foot = load.at[1] - h / 2;
      const set = (list, along, y, across, sl, sh, sw, c, turn = 0) => list.push({ m: alongX ? pose(load.at[0] + along, y, load.at[2] + across, sl, sh, sw, turn) : pose(load.at[0] + across, y, load.at[2] + along, sl, sh, sw, turn + Math.PI / 2), c });
      if (h >= .75 && w >= .75) {
        const step = Math.min(l, 1.32), count = Math.max(1, Math.floor(l / step + .05));
        for (let k = 0; k < count; k++) {
          const along = -l / 2 + l / count * (k + .5), turn = (R() - .5) * .03, pick = R();
          const pl = Math.min(1.2, l / count - .08), pw = Math.min(1, w - .02), tall = (h - .15) * (pick < .25 ? .62 + R() * .2 : .86 + R() * .13);
          set(F.pallets, along, foot, 0, pl, 1, pw, null, turn);
          const c = cartons[Math.floor(R() * cartons.length)];
          set(pick > .74 ? F.film : pick > .4 ? F.a : F.b, along, foot + .14, 0, pl * .96, tall, pw * .96, pick > .74 ? null : c, turn);
        }
      } else {
        const unit = kind === 'bin' ? .3 : kind === 'cage' ? .55 : .42, count = Math.max(1, Math.min(detail < .8 ? 4 : 9, Math.floor(l / unit)));
        for (let k = 0; k < count; k++) {
          if (R() < .07) continue;
          const along = -l / 2 + l / count * (k + .5), crate = kind === 'bin' || kind === 'flow' ? R() < .8 : R() < .3;
          const tall = crate ? Math.min(h * .92, .34) : h * (.55 + R() * .42);
          set(crate ? F.crates : F.boxes, along, foot - .03, 0, l / count * (crate ? .92 : .7 + R() * .22), tall, w * (crate ? .96 : .75 + R() * .2),
            (crate ? crates : cartons)[Math.floor(R() * 5)], crate ? 0 : (R() - .5) * .12);
        }
      }
    }
  }
  const pallet = palletGeometry(), a = cartonLoad(3, 2, 3, 5), b = cartonLoad(2, 2, 2, 9), one = cartonLoad(1, 1, 1, 3), crate = crateGeometry(), film = cartonLoad(1, 1, 1, 3);
  for (const [floor, F] of floors) {
    for (const f of F.frames.values()) crowd(floor, f.geometry, f.heavy ? 'post' : 'shelfpost', f.list);
    for (const key of ['beam', 'edge', 'mesh', 'deck', 'guard']) plain(floor, F[key], key);
    crowd(floor, pallet, 'wood', F.pallets); crowd(floor, a, 'carton', F.a); crowd(floor, b, 'carton', F.b); crowd(floor, one, 'carton', F.boxes);
    crowd(floor, film, 'film', F.film); crowd(floor, crate, 'crate', F.crates);
  }
  if (hall) { roof(hall, { plain, crowd, pose }); envelope(hall, shell, { plain, put, geometries, M }); conveyors(meshes, { crowd, pose, cartons, one }); }
  let triangles = 0; for (const list of levels.values()) for (const mesh of list) triangles += mesh.userData.triangles;
  return { levels, hide, rows: rows.length, triangles, materials: M,
    dispose() { for (const g of geometries) g.dispose(); for (const list of levels.values()) for (const mesh of list) if (mesh.isInstancedMesh) mesh.dispose(); for (const m of Object.values(M)) m.dispose(); } };
}

// The rooms clad like the hall on the street; an office block in front keeps its plaster.
export const SHED = /storage|bulk|receiv|ship|dispatch|load|dock|inbound|outbound|pack|pick|stag|sort|production|workshop|assembly|hall|cold|freez|chill|charg|cross|warehouse/;
/* The hall of a warehouse: its largest room under a high ceiling. */
export function hallOf(building) {
  const type = String(building?.meta?.type || building?.meta?.building_type || '');
  if (!/warehouse|factory|industrial|workshop|hangar|cold/.test(type)) return null;
  const level = (building.levels || []).find(l => l.kind !== 'roof'); if (!level) return null;
  const base = Number.isFinite(level.elevation) ? level.elevation : 0, wall = Number(building.wall_h) || Number(building.floor_height) || 0;
  let best = null; const rooms = [];
  for (const room of building.floors?.[level.template]?.rooms || []) {
    const h = Number(room.wall_h) || wall, [x, z, w, d] = Array.isArray(room.rect) ? room.rect.map(Number) : [];
    if (w > 0 && d > 0) rooms.push({ x, z, w, d, shed: SHED.test(String(room.role || '')) });
    if (h >= 5 && w * d >= 150 && (!best || w * d > best.w * best.d)) best = { x, z, w, d, base, h, floor: 'F' + (Number.isInteger(level.index) ? level.index : 0), roof: 'F' + (building.levels || []).find(l => l.kind === 'roof')?.index };
  }
  if (best) best.rooms = rooms;
  return best;
}
// The underside of the roof: ribbed sheeting on light purlins, and rows of lamps over the floor.
function roof(hall, { plain, crowd, pose }) {
  const { x, z, w, d, floor } = hall, top = hall.base + hall.h - .06, t = .13, sheet = boxBatch(), steel = boxBatch({ metres: 1 }), lamps = [], shades = [];
  sheet.box(x + w / 2, top - .02, z + d / 2, w - t * 2, .02, d - t * 2);
  const longX = w >= d, long = longX ? w : d, wide = longX ? d : w;
  const bar = (along, across, y, l, h, b) => longX ? steel.box(x + along, y, z + across, l, h, b) : steel.box(x + across, y, z + along, b, h, l);
  const purlins = Math.max(2, Math.round(wide / 2.4)), ribs = Math.max(2, Math.round(long / 7));
  for (let k = 1; k < purlins; k++) bar(long / 2, wide * k / purlins, top - .1, long - t * 2, .14, .06);
  for (let k = 1; k < ribs; k++) {
    const u = long * k / ribs, put = (y, h, b) => longX ? steel.box(x + u, y, z + d / 2, b, h, d - t * 2) : steel.box(x + w / 2, y, z + u, w - t * 2, h, b);
    put(top - .2, .02, .2); put(top - .4, .38, .02); put(top - .6, .02, .2);
  }
  const rows = Math.max(1, Math.min(8, Math.round(wide / 8))), each = Math.max(1, Math.min(16, Math.round(long / 8)));
  for (let r = 0; r < rows; r++) for (let k = 0; k < each; k++) {
    const u = long * (k + .5) / each, s = wide * (r + .5) / rows, px = longX ? x + u : x + s, pz = longX ? z + s : z + u;
    lamps.push({ m: pose(px, top - .83, pz, 1, 1, 1) }); shades.push({ m: pose(px, top - .74, pz, 1, 1, 1) });
  }
  plain(floor, sheet, 'ribbed', { cast: false, ceiling: true }); plain(floor, steel, 'steel', { cast: false, ceiling: true });
  const indexed = g => { if (!g.index) g.setIndex([...Array(g.attributes.position.count).keys()]); return g; };
  crowd(floor, indexed(new THREE.CylinderGeometry(.08, .27, .2, 20)), 'shade', shades, { cast: false, ceiling: true });
  crowd(floor, indexed(new THREE.CylinderGeometry(.245, .245, .015, 20)), 'lamp', lamps, { cast: false, ceiling: true });
}

// The hall's own walls, clad in ribbed panels above a plain dado, with one coloured band outside;
// and its loading doors: panelled inside, a number on both faces, a dark shelter round the opening.
function envelope(hall, shell, { plain, put, geometries, M }) {
  const clad = boxBatch(), dado = boxBatch(), band = boxBatch(), parapet = boxBatch(), door = boxBatch({ fit: true }), rubber = boxBatch(), skin = .012, foot = hall.base + 1.05;
  const bandLow = hall.base + hall.h * .74, bandHigh = bandLow + Math.min(1.1, hall.h * .1), docks = [];
  for (const mesh of shell) {
    const [layer, floor, room, part = ''] = String(mesh.name).split('|'); if (floor !== hall.floor && floor !== hall.roof) continue;
    const [w, h, d] = sizeOf(mesh), [x, y, z] = mesh.position.toArray(), low = y - h / 2, high = y + h / 2;
    if (layer === 'WALL' && mesh.material && !mesh.material.transparent) {
      const longX = w > d, t = longX ? d : w; if (t > .6 || high - low < .2) continue;
      // What each face of the wall looks at: the hall and, on a shed's wall, the street wear the sheet; a room keeps its own finish.
      const edge = r => longX ? (Math.abs(z - r.z) < .2 || Math.abs(z - r.z - r.d) < .2) && x > r.x - .2 && x < r.x + r.w + .2 : (Math.abs(x - r.x) < .2 || Math.abs(x - r.x - r.w) < .2) && z > r.z - .2 && z < r.z + r.d + .2;
      const owner = edge(hall), shed = owner || hall.rooms.some(r => r.shed && edge(r)); if (!shed) continue;
      const seen = side => { const a = longX ? x : x + side * (t / 2 + .3), b = longX ? z + side * (t / 2 + .3) : z, on = r => a > r.x && a < r.x + r.w && b > r.z && b < r.z + r.d; return on(hall) ? 'hall' : hall.rooms.some(on) ? null : 'street'; };
      const faces = [-1, 1].filter(side => floor === hall.roof ? seen(side) === 'street' || owner : seen(side));
      const lay = (batch, from, to, extra) => { const a = Math.max(low, from), b = Math.min(high, to); if (b - a > .02) for (const side of faces) { const out = side * (t / 2 + extra / 4); batch.box(longX ? x : x + out, (a + b) / 2, longX ? z + out : z, longX ? w : extra / 2, b - a, longX ? extra / 2 : d); } };
      if (floor === hall.roof) { lay(parapet, low, high, skin * 2); continue; }
      lay(dado, low, foot, skin * 2.6); lay(clad, foot, bandLow, skin * 2); lay(band, bandLow, bandHigh, skin * 2); lay(clad, bandHigh, high, skin * 2);
    } else if (layer === 'DOOR' && /^dock\d+_\d+$/.test(part)) docks.push({ room, x, y, z, w, h, d });
    // A roller or sliding door for a truck or a forklift is ribbed steel, whatever leaf the design names.
    else if (layer === 'DOOR' && Math.max(w, d) >= 2.4 && h >= 2.4 && Math.min(w, d) < .2) for (const side of [-1, 1]) {
      const alongX = w > d, out = side * (Math.min(w, d) / 2 + .012);
      door.box(alongX ? x : x + out, y, alongX ? z + out : z, alongX ? w - .02 : .02, h - .02, alongX ? .02 : d - .02);
    }
  }
  docks.sort((a, b) => a.z - b.z || a.x - b.x);
  const pos = [], uv = [], nrm = [], idx = [];
  docks.forEach((o, k) => {
    const alongX = o.w > o.d, span = alongX ? o.w : o.d, line = alongX ? o.z : o.x, middle = alongX ? hall.z + hall.d / 2 : hall.x + hall.w / 2, inward = line < middle ? 1 : -1;
    const put3 = (batch, along, y, out, l, h, t) => alongX ? batch.box(o.x + along, y, o.z + out, l, h, t) : batch.box(o.x + out, y, o.z + along, t, h, l);
    put3(door, 0, o.y, inward * .075, span - .06, o.h - .04, .03);
    for (const s of [-1, 1]) { put3(rubber, s * (span / 2 + .06), o.y + .15, inward * .19, .1, o.h + .5, .12); put3(rubber, s * (span / 2 + .16), o.y, -inward * .3, .3, o.h, .34); }
    put3(rubber, 0, o.y + o.h / 2 + .16, -inward * .34, span + .62, .32, .42);
    if (k < 32) for (const side of [inward, -inward]) {
      // a number .9 m high in the upper part of the door, read from the face it is on
      const s = .45, out = side === inward ? .096 : .17, right = (alongX ? 1 : -1) * side, base = pos.length / 3, col = k % 8, row = Math.floor(k / 8);
      for (const [a, b] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
        const along = a * s * right, y = o.y + o.h * .3 + b * s;
        pos.push(...(alongX ? [o.x + along, y, o.z + side * out] : [o.x + side * out, y, o.z + along])); nrm.push(...(alongX ? [0, 0, side] : [side, 0, 0]));
        uv.push((col + (a + 1) / 2) / 8, 1 - (row + 1 - (b + 1) / 2) / 4);
      }
      idx.push(base, base + 1, base + 2, base, base + 2, base + 3);
    }
  });
  // the walls' skin goes with the roof: a view cut open shows the design's own walls
  plain(hall.floor, clad, 'clad', { ceiling: true }); plain(hall.floor, dado, 'dado', { ceiling: true }); plain(hall.floor, band, 'band', { ceiling: true });
  plain(hall.floor, door, 'door', { ceiling: true }); plain(hall.floor, rubber, 'rubber', { ceiling: true });
  plain(hall.roof, parapet, 'clad');
  if (idx.length && M.number.map) {
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(nrm, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx);
    geometries.push(g); const mesh = new THREE.Mesh(g, M.number); mesh.name = `PQ_WAREHOUSE|${hall.floor}|number`; mesh.userData.triangles = idx.length / 3; put(hall.floor, mesh, true);
  }
}

// Rollers on every conveyor the design laid, and parcels riding on it.
function conveyors(meshes, { crowd, pose, cartons, one }) {
  const rollers = new Map(), parcels = new Map();
  for (const mesh of meshes) {
    const [, floor, room, part = ''] = String(mesh.name).split('|'); if (!/^conv\d+$/.test(part)) continue;
    const [w, h, d] = sizeOf(mesh), [x, y, z] = mesh.position.toArray(), alongX = w >= d, long = alongX ? w : d, wide = alongX ? d : w, R = seeded(seedOf(room + part));
    const n = Math.min(160, Math.floor(long / .14)), list = rollers.get(floor) || [], load = parcels.get(floor) || []; rollers.set(floor, list); parcels.set(floor, load);
    for (let k = 0; k < n; k++) { const u = -long / 2 + long * (k + .5) / n; list.push({ m: pose(alongX ? x + u : x, y + h / 2 + .012, alongX ? z : z + u, wide - .1, 1, 1, alongX ? Math.PI / 2 : 0) }); }
    for (let u = -long / 2 + 1; u < long / 2 - .6; u += 1.3 + R() * 2.2) { const l = .34 + R() * .26, t = .2 + R() * .24, b = Math.min(wide * .7, .3 + R() * .2); load.push({ m: pose(alongX ? x + u : x, y + h / 2 + .04, alongX ? z : z + u, l, t, b, (alongX ? 0 : Math.PI / 2) + (R() - .5) * .3), c: cartons[Math.floor(R() * 5)] }); }
  }
  const bar = new THREE.CylinderGeometry(.028, .028, 1, 8, 1); bar.rotateZ(Math.PI / 2);
  for (const [floor, list] of rollers) { crowd(floor, bar, 'roller', list, { cast: false }); crowd(floor, one, 'carton', parcels.get(floor)); }
}
