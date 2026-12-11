// Bays and chamfers in the page's own 3D (room shapes, stage 3), against the Python
// geometry the exported model is built from:
//
// A. core/room-shape.mjs wallRuns, cornerInfills, platePieces, solidCorners and covers
//    give what acs_room_shape.py's wall_runs, corner_infills, plate_pieces,
//    solid_corners and covers give, on the same random rooms (a fixed seed);
// B. viewer.js, run as shipped (buildRoom, buildShapedWalls, shapedFinish, shapePlates
//    and their helpers cut out of the file, a recording addBox and addPrism in place of
//    three.js: lib_room_shape_page.mjs), draws the plan of room_shape_fixture.py from
//    the Python runs:
//    * each facet and each chord of an arc is a box on its run, turned to it (its local
//      X along the run), t thick, from past one joint to past the other, walled
//      everywhere but its doors and windows;
//    * the host walls stop at a bay's mouth and between a chamfer's legs;
//    * a door or window on a facet stands in its cut, turned with the facet;
//    * a solid chamfer's corner is filled by its infill, an open one is not;
//    * the floor and ceiling finishes and the level plates follow the outline, and the
//      storey above roofs the bays below it;
//    * the same plan without features draws none of these.
//
// The page against the compiler's glTF itself (and the USDZ made from it) is
// test_room_shape_3d_exports.mjs, in the delivery job that has numpy and three.js.
// No three.js, DOM, network or npm dependency, and only the Python standard library:
// CI job 2 runs it.
//
//     node tests/remediation/test_room_shape_3d_parity.mjs
import assert from 'node:assert/strict';
import * as RS from '../../public/app/core/room-shape.mjs';
import {ROOT, SLAB_T, fixture, pageScene, python} from './lib_room_shape_page.mjs';

let compared = 0;
function same(a, b, path, tol = 1e-9) {
  if (typeof a === 'number' && typeof b === 'number') {
    compared++;
    assert.ok(Math.abs(a - b) <= tol * Math.max(1, Math.abs(a)), path + ': ' + a + ' (js) != ' + b + ' (py)');
    return;
  }
  if (Array.isArray(a) || Array.isArray(b)) {
    assert.ok(Array.isArray(a) && Array.isArray(b) && a.length === b.length,
      path + ': ' + JSON.stringify(a)?.slice(0, 300) + ' (js) != ' + JSON.stringify(b)?.slice(0, 300) + ' (py)');
    a.forEach((v, i) => same(v, b[i], path + '[' + i + ']', tol));
    return;
  }
  if (a && b && typeof a === 'object' && typeof b === 'object') {
    assert.deepEqual(Object.keys(a).sort(), Object.keys(b).sort(), path + ': keys');
    for (const k of Object.keys(a)) same(a[k], b[k], path + '.' + k, tol);
    return;
  }
  compared++;
  assert.equal(a, b, path);
}

// ---------------------------------------------------------------------------
// A. The twins, on random rooms.
// ---------------------------------------------------------------------------
function rng(seed) {                     // mulberry32: the same rooms on every run
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6D2B79F5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const rand = rng(20261211);
const pick = list => list[Math.floor(rand() * list.length)];
const cm = (lo, hi) => Math.round((lo + rand() * (hi - lo)) * 100) / 100;

function opening(facets) {
  const op = {id: 'o' + Math.floor(rand() * 1e6), facet: Math.floor(rand() * facets), offset: cm(0.2, 2.5), width: cm(0.5, 1.4)};
  if (rand() < 0.5) op.height = pick([2.1, 1.2, 1.5]);
  if (rand() < 0.4) op.sill = pick([0.9, 0.6, 1.1]);
  if (rand() < 0.05) op.facet = facets + 1;                       // not on any facet
  return op;
}

function room(n) {
  const w = cm(3, 9), d = cm(3, 9);
  const r = {id: 'r' + n, rect: [cm(0, 12), cm(0, 12), w, d]};
  if (rand() < 0.08) return r;                                    // a plain rectangle
  const nb = Math.floor(rand() * 3);
  const used = new Set();
  r.bays = [];
  for (let k = 0; k < nb; k++) {
    const edge = pick(RS.EDGES);
    if (used.has(edge) && rand() < 0.8) continue;
    used.add(edge);
    const kind = pick(RS.BAY_KINDS), length = (edge === 'N' || edge === 'S') ? w : d;
    const width = cm(1.0, Math.min(4, length - 1.2));
    const bay = {id: 'bay_' + n + '_' + k, edge, kind, offset: cm(width / 2 + 0.6, length - width / 2 - 0.6), width,
      depth: cm(0.3, width * 0.6)};
    if (kind === 'polygon3' && rand() < 0.6) bay.angle_deg = pick([30, 45, 60, 90]);
    const facets = kind === 'polygon3' ? 3 : kind === 'polygon5' ? 5 : 1;
    if (rand() < 0.6) bay.windows = [opening(facets)];
    if (rand() < 0.4) bay.doors = [opening(facets)];
    r.bays.push(bay);
  }
  const corners = RS.CORNERS.filter(() => rand() < 0.4);
  if (corners.length) r.chamfers = corners.map((corner, k) => {
    const c = {id: 'ch_' + n + '_' + k, corner, size: rand() < 0.95 ? cm(0.4, 1.6) : 40};
    if (rand() < 0.7) c.residual = pick(['outside', 'solid', 'outside', 'air']);
    if (rand() < 0.3) c.windows = [{id: 'cw' + n + k, offset: cm(0.2, 0.8), width: 0.5, sill: 1.0, height: 1.2}];
    if (rand() < 0.2) c.doors = [{id: 'cd' + n + k, offset: cm(0.3, 0.9), width: 0.8}];
    return c;
  });
  if (rand() < 0.05) r.bays = 'N';                                // not a list: nothing drawn
  if (rand() < 0.1) r.walls = pick([['N', 'E'], 'none', ['S', 'W']]);
  return r;
}

const rooms = Array.from({length: 240}, (_, n) => room(n));
// Neighbours standing against some of each room's edges, part or whole, for solid_corners.
const others = rooms.map(r => {
  const [x, z, w, d] = r.rect, out = [];
  if (rand() < 0.5) out.push([x - 3, z + cm(-1, 1), 3, d]);
  if (rand() < 0.5) out.push([x + w, z, cm(1, 4), cm(0.5, d)]);
  if (rand() < 0.5) out.push([x + cm(0, w / 2), z - 2, w, 2]);
  if (rand() < 0.5) out.push({id: 'n', rect: [x, z + d, cm(0.2, w), 2.5]});
  return out;
});
const points = rooms.map(r => {
  const [x, z, w, d] = r.rect, out = [];
  for (let i = 0; i < 8; i++) for (let j = 0; j < 8; j++)
    out.push([x - 1.6 + (w + 3.2) * (i + 0.37) / 8, z - 1.6 + (d + 3.2) * (j + 0.41) / 8]);
  return out;
});
const TS = [0.2, 0.3], GS = [0, -0.1, 0.1, 0.15];

function jsTwins() {
  return rooms.map((r, i) => {
    const solid = RS.solidCorners(r, others[i]);
    const cut = new Set(RS.CORNERS.filter(c => !solid.has(c)));
    return {
      solid: [...solid].sort(), solid0: [...RS.solidCorners(r)].sort(),
      runs: Object.fromEntries(TS.map(t => [String(t), RS.wallRuns(r, t)])),
      infills: RS.cornerInfills(r, 0.2), infills_solid: RS.cornerInfills(r, 0.2, solid),
      plates: Object.fromEntries(GS.map(g => [String(g), RS.platePieces(r, g)])),
      plates_cut: RS.platePieces(r, 0.1, cut), plates_none: RS.platePieces(r, 0, new Set()),
      covers: points[i].map(([x, z]) => RS.covers(r, x, z)),
    };
  });
}

const twins = python(`
import json, sys
sys.path.insert(0, ${JSON.stringify(ROOT)})
import acs_room_shape as RS
data = json.loads(sys.stdin.read())
out = []
for r, others, points in zip(data["rooms"], data["others"], data["points"]):
    solid = RS.solid_corners(r, others)
    cut = set(RS.CORNERS) - solid
    out.append({
        "solid": sorted(solid), "solid0": sorted(RS.solid_corners(r)),
        "runs": {str(t): RS.wall_runs(r, t) for t in data["ts"]},
        "infills": RS.corner_infills(r, 0.2), "infills_solid": RS.corner_infills(r, 0.2, solid),
        "plates": {str(g): RS.plate_pieces(r, g) for g in data["gs"]},
        "plates_cut": RS.plate_pieces(r, 0.1, cut), "plates_none": RS.plate_pieces(r, 0, set()),
        "covers": [RS.covers(r, x, z) for x, z in points]})
print(json.dumps(out, ensure_ascii=False))`, {rooms, others, points, ts: TS, gs: GS});

same(JSON.parse(JSON.stringify(jsTwins())), twins, 'twins');
const runs = twins.flatMap(row => row.runs['0.2']);
const reached = {
  arcs: runs.filter(r => r.kind === 'bay' && r.piece > 0).length,
  facets: runs.filter(r => r.kind === 'bay' && r.facet > 0).length,
  chamfers: runs.filter(r => r.kind === 'chamfer').length,
  joints: runs.filter(r => r.kind === 'edge' && (r.ext0 > 0 || r.ext1 > 0)).length,
  cuts: runs.filter(r => r.cuts.length).length,
  through: runs.filter(r => r.cuts.some(c => c.u0 < 0 || c.u1 > r.length)).length,
  solid: twins.filter(row => row.infills_solid.length > row.infills.length).length,
  bays: twins.filter(row => row.plates['0'].bays.length).length,
  open: twins.filter(row => row.plates_cut.corners.length).length,
  inside: twins.filter(row => row.covers.some(Boolean) && !row.covers.every(Boolean)).length,
};
// The random rooms reach every case, or the comparison proves little.
for (const [what, count] of Object.entries(reached)) assert.ok(count > 5, 'the random rooms reach ' + what + ': ' + count);
console.log('PASS room-shape.mjs and acs_room_shape.py give the same 3D runs, infills, plates and cover ('
  + rooms.length + ' rooms, ' + compared + ' values)');

// ---------------------------------------------------------------------------
// B. The page's 3D of the shared plan, against the Python runs and plates.
// ---------------------------------------------------------------------------
const shared = fixture();
const {T, H, FH} = shared;
// Colour the hall's floor and ceiling, so its finish plates are drawn too.
const model = JSON.parse(JSON.stringify(shared.model));
Object.assign(model.floors.g.rooms[0], {floor_color: '#c8b89a', ceiling_color: '#f4f1ea'});

// What the exported model is built from (acs_compiler.build_shaped_walls, _shape_plates,
// _bay_caps): the Python runs, infills, finishes and plates of each room and level.
const ref = python(`
import json, sys
sys.path.insert(0, ${JSON.stringify(ROOT)})
import acs_room_shape as RS
model = json.loads(sys.stdin.read())
T = model["wall_t"]
levels = sorted(model["levels"], key=lambda l: l["index"])
out = {"rooms": {}, "plates": {}}
for n, level in enumerate(levels):
    fkey = "F%d" % level["index"]
    rooms = model["floors"][level["template"]]["rooms"]
    holes, pieces = [], []
    for room in rooms:
        others = [o for o in rooms if o is not room]
        solid = RS.solid_corners(room, others)
        finish = RS.plate_pieces(room, -T / 2.0)
        out["rooms"][fkey + "|" + room["id"]] = {
            "runs": RS.wall_runs(room, T), "solid": sorted(solid),
            "infills": RS.corner_infills(room, T, solid),
            "finish": [p["points"] for p in finish["bays"] + finish["corners"]], "finish_holes": finish["holes"]}
        if RS.has_shape(room):
            plate = RS.plate_pieces(room, 0.0, set(RS.CORNERS) - solid)
            holes += plate["holes"]
            pieces += [p["points"] for p in plate["bays"] + plate["corners"]]
    if n:
        for room in model["floors"][levels[n - 1]["template"]]["rooms"]:
            if not RS.has_shape(room):
                continue
            for bay in RS.plate_pieces(room, 0.0)["bays"]:
                if any(RS.covers(r, *bay["inside"]) for r in rooms) and not any(RS.covers(r, *bay["outside"]) for r in rooms):
                    pieces.append(bay["points"])
    out["plates"][fkey] = {"holes": holes, "pieces": pieces} if holes or pieces else None
    below = model["floors"][levels[n - 1]["template"]]["rooms"] if n else []
    # The outlines' areas, arcs as their chords as the plates draw them, a solid corner kept.
    sizes = lambda r: {c["corner"]: c["size"] for c in (RS.shape_of(r) or {"chamfers": []})["chamfers"]}
    out.setdefault("areas", {})[fkey] = sum(abs(RS._signed_area(RS.footprint(r))) + sum(
        sizes(r)[c] ** 2 / 2.0 for c in RS.solid_corners(r, [o for o in rooms if o is not r])) for r in rooms) + sum(
        abs(RS._signed_area(b["points"])) for r in below if RS.has_shape(r) for b in RS.plate_pieces(r, 0.0)["bays"]
        if any(RS.covers(o, *b["inside"]) for o in rooms) and not any(RS.covers(o, *b["outside"]) for o in rooms))
print(json.dumps(out))`, model);

const scene = pageScene(model, shared.rectangles);
assert.deepEqual(scene.defects, [], 'the page builds the plan without a defect');

const EPS = 1e-9;
const near = (a, b, what, tol = 1e-9) => assert.ok(Math.abs(a - b) <= tol, what + ': ' + a + ' != ' + b);
const tagOf = run => run.kind === 'bay' ? `b${run.feature}f${run.facet}p${run.piece}` : `c${run.feature}`;
function frame(run) {
  const [x0, z0] = run.p0, [x1, z1] = run.p1;
  return {x0, z0, dx: (x1 - x0) / run.length, dz: (z1 - z0) / run.length};
}
/** (along, across) of a plan point in the run's frame, from its p0. */
function local(run, x, z) {
  const {x0, z0, dx, dz} = frame(run);
  return [(x - x0) * dx + (z - z0) * dz, -(x - x0) * dz + (z - z0) * dx];
}
/** A box of the page on a run: its span along the run, its heights, checked turned to it. */
function onRun(run, box, depth, what) {
  const {dx, dz} = frame(run);
  // three.js turns about +Y: the box's local X goes to (cos rot, -sin rot) in (x, z).
  near(Math.cos(box.rot), dx, what + ': turned to its run (x)', 1e-12);
  near(-Math.sin(box.rot), dz, what + ': turned to its run (z)', 1e-12);
  near(box.e[2], depth, what + ': its thickness');
  const [along, across] = local(run, box.c[0], box.c[2]);
  near(across, 0, what + ': on the run\'s centreline');
  return {a: along - box.e[0] / 2, b: along + box.e[0] / 2, y0: box.c[1] - box.e[1] / 2, y1: box.c[1] + box.e[1] / 2};
}
const heights = (key, item) => key === 'doors' ? [0, item.height ?? 2.1]
  : [item.sill ?? 0.9, (item.sill ?? 0.9) + (item.height ?? 1.6)];
const itemOf = (room, run, cut) => room[run.kind === 'bay' ? 'bays' : 'chamfers'][run.feature][cut.key][cut.index];
const named = (list, prefix) => list.filter(p => p.name.startsWith(prefix));
const inPoly = (pts, x, z) => {
  let inside = false;
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
    const [xi, zi] = pts[i], [xj, zj] = pts[j];
    if ((zi > z) !== (zj > z) && x < xi + (z - zi) * (xj - xi) / (zj - zi)) inside = !inside;
  }
  return inside;
};

let facetWalls = 0, openings = 0, hostPieces = 0;
const levels = [...model.levels].sort((a, b) => a.index - b.index);
for (const level of levels) {
  const fkey = 'F' + level.index, baseY = level.index * FH;
  for (const room of model.floors[level.template].rooms) {
    const want = ref.rooms[fkey + '|' + room.id];
    const head = `WALL|${fkey}|${room.id}|`;
    for (const run of want.runs) {
      if (run.kind === 'edge') {
        // The host edge's walled pieces, each from past its joints, and nothing in its gaps.
        const prefix = head + `w${run.edge}p${run.piece}s`, boxes = named(scene.boxes, prefix);
        assert.ok(boxes.length > 0, prefix + ': the page walls the piece');
        const [x, z, w, d] = room.rect, alongX = run.edge === 'N' || run.edge === 'S';
        const fixed = {N: z, S: z + d, W: x, E: x + w}[run.edge], base = alongX ? x : z;
        const spans = boxes.map(b => {
          near(b.rot, 0, prefix + ': square to the plan');
          near(alongX ? b.c[2] : b.c[0], fixed, prefix + ': on the edge');
          near(alongX ? b.e[2] : b.e[0], T, prefix + ': its thickness');
          const c = alongX ? b.c[0] : b.c[2], e = alongX ? b.e[0] : b.e[2];
          return [c - e / 2, c + e / 2, b.c[1] - b.e[1] / 2, b.c[1] + b.e[1] / 2];
        });
        const lo = base + run.u0 - run.ext0, hi = base + run.u1 + run.ext1, y = baseY + H - 0.05;
        near(Math.min(...spans.map(s => s[0])), lo, prefix + ': starts past its joint');
        near(Math.max(...spans.map(s => s[1])), hi, prefix + ': ends past its joint');
        for (let k = 1; k < 20; k++) {
          const u = lo + (hi - lo) * k / 20;
          assert.ok(spans.some(s => s[0] < u && u < s[1] && s[2] < y && y < s[3]), prefix + ': walled at ' + u);
        }
        hostPieces++;
        continue;
      }
      const tag = tagOf(run), prefix = head + tag + 's', boxes = named(scene.boxes, prefix);
      assert.ok(boxes.length > 0, prefix + ': the page draws the facet');
      const spans = boxes.map((b, k) => onRun(run, b, T, prefix + k));
      for (const s of spans) {
        assert.ok(s.a >= -run.ext0 - EPS && s.b <= run.length + run.ext1 + EPS, prefix + ': within its run and joints');
        assert.ok(s.y0 >= baseY - EPS && s.y1 <= baseY + H + EPS, prefix + ': within the storey');
      }
      near(Math.min(...spans.map(s => s.a)), -run.ext0, prefix + ': goes on past its first joint');
      near(Math.max(...spans.map(s => s.b)), run.length + run.ext1, prefix + ': goes on past its last joint');
      // Walled everywhere along the run and up the storey but in its doors and windows.
      const cuts = run.cuts.map(c => [c.u0, c.u1, ...heights(c.key, itemOf(room, run, c))]);
      for (let i = 1; i < 24; i++) for (const h of [0.05, 0.5, 0.95, 1.5, 2.0, 2.25, 2.6, H - 0.05]) {
        const u = -run.ext0 + (run.length + run.ext0 + run.ext1) * i / 24;
        if (cuts.some(([a, b, y0, y1]) => Math.abs(u - a) < 1e-3 || Math.abs(u - b) < 1e-3
          || Math.abs(h - y0) < 1e-3 || Math.abs(h - y1) < 1e-3)) continue;
        const open = cuts.some(([a, b, y0, y1]) => a < u && u < b && y0 < h && h < y1);
        const walled = spans.some(s => s.a < u && u < s.b && s.y0 < baseY + h && baseY + h < s.y1);
        assert.equal(walled, !open, `${prefix}: at ${u.toFixed(3)} m along, ${h} m up, ${open ? 'open' : 'walled'}`);
      }
      facetWalls++;
      // Its doors and windows stand in their cuts, turned with the facet.
      for (const cut of run.cuts) {
        const item = itemOf(room, run, cut), [bottom, top] = heights(cut.key, item);
        const name = `${cut.key === 'doors' ? 'DOOR' : 'WINDOW'}|${fkey}|${room.id}|${tag}${cut.key === 'doors' ? 'd' : 'w'}${cut.index}`;
        const found = scene.boxes.filter(b => b.name === name);
        assert.equal(found.length, 1, name + ': drawn once');
        const s = onRun(run, found[0], cut.key === 'doors' ? 0.06 : 0.05, name);
        near(s.a, cut.u0, name + ': from its cut'); near(s.b, cut.u1, name + ': to its cut');
        near(s.y0, baseY + bottom, name + ': its sill'); near(s.y1, baseY + top, name + ': its head');
        assert.equal(found[0].mat, cut.key === 'doors' ? 'door' : 'window', name + ': its material');
        openings++;
      }
    }
    // A solid chamfer's corner is filled to the walls' outer faces; an open one is not.
    const fills = named(scene.prisms, head + 'solid_');
    same(fills.map(p => [p.name, p.points, p.y0, p.y1]),
      want.infills.map(f => [head + 'solid_' + f.corner, f.points, baseY, baseY + H]), head + 'infills');
    // The finish plates follow the walls' inside faces.
    if (room.floor_color) {
      same(named(scene.prisms, `FLOOR|${fkey}|${room.id}|plate_shape_`).map(p => [p.points, p.y0, p.y1]),
        want.finish.map(points => [points, baseY, baseY + 0.024]), room.id + ': floor finish');
      same(named(scene.prisms, `FLOOR|${fkey}|${room.id}|ceil_shape_`).map(p => [p.points, p.y0, p.y1]),
        want.finish.map(points => [points, baseY + H - 0.055, baseY + H - 0.005]), room.id + ': ceiling finish');
    } else {
      assert.equal(named(scene.prisms, `FLOOR|${fkey}|${room.id}|`).length, 0, room.id + ': no finish asked');
    }
  }
  same(scene.plates[fkey], ref.plates[fkey], fkey + ': the level plate');
}

// The plan's own cases, so the checks above had something to check.
const want = ref.rooms;
assert.ok(want['F0|hall'].runs.filter(r => r.kind === 'bay').length >= 4, 'the hall\'s bay is drawn as chords');
assert.deepEqual(want['F0|hall'].solid, ['SW']);
assert.deepEqual(want['F0|bed'].solid, []);
assert.equal(named(scene.prisms, 'WALL|F0|bed|solid_').length, 0, 'the bedroom\'s open chamfer is not filled');
assert.equal(scene.plates.F0.holes.length, 1, 'the open chamfer takes its corner out of the ground plate');
assert.equal(scene.plates.F1.pieces.length, 2, 'the upper floor roofs both bays below it');
assert.ok(facetWalls >= 9 && openings >= 6 && hostPieces >= 10, `facets ${facetWalls}, openings ${openings}, host pieces ${hostPieces}`);

// The hall's finish: open over its bay, closed over its chamfered corner.
const hallFloor = [...named(scene.boxes, 'FLOOR|F0|hall|plate'), ...named(scene.prisms, 'FLOOR|F0|hall|plate_shape_')];
const floorCovers = (x, z) => hallFloor.some(p => p.points ? inPoly(p.points, x, z)
  : Math.abs(x - p.c[0]) < p.e[0] / 2 && Math.abs(z - p.c[2]) < p.e[2] / 2);
assert.ok(floorCovers(7.0, 3.4), 'the hall\'s floor goes into its bay');
assert.ok(!floorCovers(3.3, 9.7), 'the hall\'s floor stops at its chamfer');
assert.ok(floorCovers(6.0, 7.0), 'the hall\'s floor covers the room');
console.log(`PASS the page draws ${facetWalls} facet walls, ${openings} doors and windows on them, ${hostPieces} host pieces, `
  + 'the solid corner, the finishes and the plates from the Python geometry');

// The level plates as compile() lays them: the strips less the holes, and the pieces. The
// ground plate's area is the rooms' outlines (arcs as their chords, the solid corner
// kept, the open one out); the upper one's is its room's and the two bays it roofs.
const area = pts => Math.abs(pts.reduce((a, [x, z], i) => { const [u, v] = pts[(i + 1) % pts.length]; return a + x * v - u * z; }, 0)) / 2;
for (const level of levels) {
  const fkey = 'F' + level.index, baseY = level.index * FH;
  const strips = named(scene.boxes, `FLOOR|${fkey}|slab|`), pieces = named(scene.prisms, `FLOOR|${fkey}|slab|shape_`);
  for (const b of strips) { near(b.c[1] - b.e[1] / 2, baseY - SLAB_T, b.name + ': under the floor'); near(b.e[1], SLAB_T, b.name); }
  same(pieces.map(p => [p.points, p.y0, p.y1]), scene.plates[fkey].pieces.map(points => [points, baseY - SLAB_T, baseY]),
    fkey + ': the plate pieces as shapePlates gives them');
  const total = strips.reduce((a, b) => a + b.e[0] * b.e[2], 0) + pieces.reduce((a, p) => a + area(p.points), 0);
  near(total, ref.areas[fkey], fkey + ': the plate\'s area', 1e-9);
  const plate = (x, z) => strips.some(b => Math.abs(x - b.c[0]) < b.e[0] / 2 && Math.abs(z - b.c[2]) < b.e[2] / 2)
    || pieces.some(p => inPoly(p.points, x, z));
  assert.ok(plate(7.0, 3.4) && plate(16.4, 7.0), fkey + ': the plate goes under (or over) both bays');
  assert.ok(plate(6.0, 7.0) && plate(13.0, 6.0), fkey + ': the plate covers the rooms');
  assert.equal(plate(3.15, 9.85), true, fkey + ': the hall\'s solid corner is on the plate');
  assert.equal(plate(15.85, 9.85), level.index > 0, fkey + ': the bedroom\'s open corner is off the ground plate');
}
console.log('PASS the level plates follow the outlines: ' + levels.map(l => 'F' + l.index + ' ' + ref.areas['F' + l.index].toFixed(3) + ' m²').join(', '));

// The same plan without features: none of these parts, and no plate change.
const flat = pageScene(shared.plain, shared.rectangles);
const featureName = /\|(b\d+f\d+p\d+|c\d+)(s\d+|[dw]\d+)$|\|w[NSEW]p\d+s\d+$|\|solid_|_shape_|\|slab\|shape_/;
assert.deepEqual([...flat.boxes, ...flat.prisms].filter(p => featureName.test(p.name)).map(p => p.name), []);
assert.deepEqual(flat.prisms, [], 'no prism without a feature');
assert.deepEqual(flat.plates, {F0: null, F1: null});
console.log('PASS the same plan without features draws none of them');
