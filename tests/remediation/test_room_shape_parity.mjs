// Room shapes on the page against the Python module (curved and angled rooms, PR1):
// public/app/core/room-shape.mjs and acs_room_shape.py give the same outline, spans,
// bounds, areas, clear sizes, overlaps, feature openings and Arabic findings on the
// same random rooms. The rooms come from a fixed seed, so a failure is the same on
// every run. No DOM or provider. The architecture layer's twin (core/disciplines.js)
// loads core/viewer.js, which imports three.js, so CI runs this in the delivery job
// that installs it.
//
//     node tests/remediation/test_room_shape_parity.mjs
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import * as RS from '../../public/app/core/room-shape.mjs';

const ROOT = new URL('../../', import.meta.url).pathname;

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
const rand = rng(20261210);
const pick = list => list[Math.floor(rand() * list.length)];
const cm = (lo, hi) => Math.round((lo + rand() * (hi - lo)) * 100) / 100;

function opening(facets) {
  const op = {id: 'o' + Math.floor(rand() * 1e6), facet: Math.floor(rand() * (facets + 1)), offset: cm(0, 3), width: cm(0.5, 1.6)};
  if (rand() < 0.3) op.height = pick([2.1, 1.2, 0, -1]);
  if (rand() < 0.2) op.sill = pick([0.9, -0.2]);
  if (rand() < 0.05) delete op.width;
  return op;
}

function bay(n, w, d) {
  const edge = rand() < 0.95 ? pick(RS.EDGES) : 'X';
  const kind = rand() < 0.95 ? pick(RS.BAY_KINDS) : 'oval';
  const length = (edge === 'N' || edge === 'S') ? w : d;
  const width = cm(1.0, Math.min(5, length));
  const b = {id: rand() < 0.95 ? 'bay_' + n : '', edge, kind, offset: cm(width / 2 - 0.4, length - width / 2 + 0.4),
    width, depth: cm(0.3, width * 0.6)};
  if (kind === 'polygon3' && rand() < 0.6) b.angle_deg = pick([30, 45, 60, 90, 0, 120]);
  if (kind !== 'polygon3' && rand() < 0.05) b.angle_deg = 45;
  const facets = kind === 'polygon3' ? 3 : kind === 'polygon5' ? 5 : 1;
  if (rand() < 0.5) b.windows = [opening(facets)];
  if (rand() < 0.3) b.doors = [opening(facets)];
  return b;
}

function chamfer(n, corner) {
  const c = {id: 'ch_' + n, corner, size: pick([cm(0.3, 2.5), cm(0.3, 2.5), 0.03, -1])};
  if (rand() < 0.5) c.residual = pick(['outside', 'solid', 'air']);
  if (rand() < 0.3) c.doors = [{id: 'cd' + n, offset: cm(0.3, 1.5), width: 0.9}];
  if (rand() < 0.3) c.windows = [{id: 'cw' + n, facet: 0, offset: cm(0.3, 1.5), width: 0.8}];
  return c;
}

function room(n) {
  const w = cm(3, 9), d = cm(3, 9);
  const r = {id: 'r' + n, rect: [cm(0, 12), cm(0, 12), w, d]};
  if (rand() < 0.1) return r;                                   // a plain rectangle
  if (rand() < 0.05) r.bays = [];
  if (rand() < 0.03) r.chamfers = 'NE';
  if (rand() < 0.03) r.bays = [1, 'x'];
  const nb = Math.floor(rand() * 4);
  if (nb) r.bays = Array.from({length: nb}, (_, k) => bay(n * 10 + k, w, d));
  const corners = RS.CORNERS.filter(() => rand() < 0.35);
  if (corners.length) r.chamfers = corners.map((c, k) => chamfer(n * 10 + k, c));
  if (rand() < 0.05 && Array.isArray(r.chamfers)) r.chamfers.push(chamfer(n * 10 + 9, r.chamfers[0].corner));
  if (rand() < 0.05 && Array.isArray(r.bays) && r.bays.length) r.bays.push({...r.bays[0]});
  if (rand() < 0.6) {
    r.doors = [{id: 'd' + n, edge: pick(RS.EDGES), offset: cm(0.3, 3), width: 0.9}];
    r.windows = [{id: 'w' + n, edge: pick(RS.EDGES), offset: cm(0.5, 4), width: cm(0.8, 2)}];
  }
  if (rand() < 0.1) r.walls = pick([['N', 'E'], 'none', ['S']]);
  return r;
}

const rooms = Array.from({length: 400}, (_, n) => room(n));
const clears = Array.from({length: 60}, () => [pick(RS.BAY_KINDS), cm(1.2, 5), cm(0.3, 1.5), pick([0, 0.15, 0.2, 0.3]),
  pick([null, 30, 45, 60, 90])]);
const T = 0.2;

function jsAll() {
  return {
    rooms: rooms.map(r => ({
      has: RS.hasShape(r), check: RS.checkRoom(r, T), bounds: RS.bounds(r),
      parts: RS.areaParts(r), clear_parts: RS.areaParts(r, T, 20.0), footprint: RS.footprint(r),
      boundary: RS.boundary(r), boundary_walled: RS.boundary(r, ['N']),
      spans: Object.fromEntries(RS.EDGES.map(e => [e, RS.edgeSpans(r, e)])),
      taken: Object.fromEntries(RS.EDGES.map(e => [e, RS.featureSpans(r, e)])),
      shape: RS.shapeOf(r, T), words: RS.shapeWords(r, T), words0: RS.shapeWords(r),
      openings: RS.featureOpenings(r), door: RS.hasFeatureDoor(r),
      area_words: RS.areaParts(r, T, 20.0) ? RS.areaWords(RS.areaParts(r, T, 20.0)) : null,
      loop: RS.outlineLoop(r), path: RS.svgPath(RS.outlineLoop(r)), page_path: RS.svgPath(RS.outlineLoop(r), 37.5, -12.25, 3.5),
      walls: RS.featureWallPaths(r, T), wall_paths: RS.featureWallPaths(r, T).map(p => RS.svgPath(p, 20, 1, 2, false))})),
    pairs: rooms.slice(0, -1).map((r, i) => [RS.overlapArea(r, rooms[i + 1]), RS.bayOverlap(r, rooms[i + 1]),
      RS.bayOverlap(r, rooms[i + 1], 1e-7)]),
    clear: clears.map(([k, w, d, t, a]) => RS.bayForClear(k, w, d, t, a)),
    chamfer: [RS.chamferForClear(1.5, 0.2), RS.chamferForClear(1.0, 0.3)],
    fmt: [0.125, 0.375, 0.625, 0.875, 1.005, 2.675, -0.125, -0.001, 0, 12.345, 7.125, 0.165, 0.115].map(RS.fmt),
    wall_t: [RS.wallTOf({wall_t: 0.2}), RS.wallTOf({wall_t: 0.2, meta: {exterior_wall_t: 0.3}}),
      RS.wallTOf({wall_t: 0.2}, {wall_t: 0.25}), RS.wallTOf({}), RS.wallTOf({wall_t: 5})],
    present: [RS.featuresPresent({floors: {g: {rooms}}}), RS.featuresPresent({floors: {g: {rooms: [{rect: [0, 0, 1, 1]}]}}})],
  };
}

const script = `
import json, sys
sys.path.insert(0, ${JSON.stringify(ROOT)})
import acs_room_shape as RS
data = json.loads(sys.stdin.read())
rooms, T = data["rooms"], data["T"]
def parts(r, *a):
    return RS.area_parts(r, *a)
out = {
  "rooms": [{"has": RS.has_shape(r), "check": RS.check_room(r, T), "bounds": RS.bounds(r),
             "parts": parts(r), "clear_parts": parts(r, T, 20.0), "footprint": RS.footprint(r),
             "boundary": RS.boundary(r), "boundary_walled": RS.boundary(r, ["N"]),
             "spans": {e: RS.edge_spans(r, e) for e in RS.EDGES},
             "taken": {e: RS.feature_spans(r, e) for e in RS.EDGES},
             "shape": RS.shape_of(r, T), "words": RS.shape_words(r, T), "words0": RS.shape_words(r),
             "openings": RS.feature_openings(r), "door": RS.has_feature_door(r),
             "area_words": RS.area_words(parts(r, T, 20.0)) if parts(r, T, 20.0) else None,
             "loop": RS.outline_loop(r), "path": RS.svg_path(RS.outline_loop(r)),
             "page_path": RS.svg_path(RS.outline_loop(r), 37.5, -12.25, 3.5),
             "walls": RS.feature_wall_paths(r, T),
             "wall_paths": [RS.svg_path(p, 20, 1, 2, False) for p in RS.feature_wall_paths(r, T)]} for r in rooms],
  "pairs": [[RS.overlap_area(r, rooms[i + 1]), RS.bay_overlap(r, rooms[i + 1]), RS.bay_overlap(r, rooms[i + 1], 1e-7)]
            for i, r in enumerate(rooms[:-1])],
  "clear": [RS.bay_for_clear(k, w, d, t, a) for k, w, d, t, a in data["clears"]],
  "chamfer": [RS.chamfer_for_clear(1.5, 0.2), RS.chamfer_for_clear(1.0, 0.3)],
  "fmt": [RS.fmt(v) for v in (0.125, 0.375, 0.625, 0.875, 1.005, 2.675, -0.125, -0.001, 0, 12.345, 7.125, 0.165, 0.115)],
  "wall_t": [RS.wall_t_of({"wall_t": 0.2}), RS.wall_t_of({"wall_t": 0.2, "meta": {"exterior_wall_t": 0.3}}),
             RS.wall_t_of({"wall_t": 0.2}, {"wall_t": 0.25}), RS.wall_t_of({}), RS.wall_t_of({"wall_t": 5})],
  "present": [RS.features_present({"floors": {"g": {"rooms": rooms}}}),
              RS.features_present({"floors": {"g": {"rooms": [{"rect": [0, 0, 1, 1]}]}}})],
}
print(json.dumps(out, ensure_ascii=False))`;

const run = spawnSync(process.env.PYTHON || 'python3', ['-c', script],
  {input: JSON.stringify({rooms, clears, T}), encoding: 'utf8', maxBuffer: 1 << 28});
assert.equal(run.status, 0, run.stderr);
const py = JSON.parse(run.stdout);
const js = JSON.parse(JSON.stringify(jsAll()));

let compared = 0;
function same(a, b, path) {
  if (typeof a === 'number' && typeof b === 'number') {
    compared++;
    assert.ok(Math.abs(a - b) <= 1e-7 * Math.max(1, Math.abs(a)), path + ': ' + a + ' (js) != ' + b + ' (py)');
    return;
  }
  if (Array.isArray(a) || Array.isArray(b)) {
    assert.ok(Array.isArray(a) && Array.isArray(b) && a.length === b.length,
      path + ': ' + JSON.stringify(a)?.slice(0, 300) + ' (js) != ' + JSON.stringify(b)?.slice(0, 300) + ' (py)');
    a.forEach((v, i) => same(v, b[i], path + '[' + i + ']'));
    return;
  }
  if (a && b && typeof a === 'object' && typeof b === 'object') {
    assert.deepEqual(Object.keys(a).sort(), Object.keys(b).sort(), path + ': keys');
    for (const k of Object.keys(a)) same(a[k], b[k], path + '.' + k);
    return;
  }
  compared++;
  assert.equal(a, b, path);
}

same(js, py, 'out');
const shaped = py.rooms.filter(r => r.has).length;
const found = new Set(py.rooms.flatMap(r => r.check.map(i => i.code)));
const kinds = new Set(py.rooms.flatMap(r => (r.shape?.bays || []).map(b => b.kind)));
// The random rooms reach every kind and most findings, or the comparison proves little.
assert.ok(shaped > 300, 'rooms with a shape: ' + shaped);
assert.deepEqual([...kinds].sort(), ['polygon3', 'polygon5', 'semicircle']);
for (const code of ['BAY_OUTSIDE_EDGE', 'BAYS_OVERLAP', 'BAY_TOO_DEEP', 'BAY_FRONT_NOT_POSITIVE', 'BAY_ANGLE_INVALID',
  'BAY_KIND_INVALID', 'BAY_EDGE_INVALID', 'CHAMFER_SIZE_INVALID', 'CHAMFER_CORNER_DUPLICATE', 'CHAMFER_RESIDUAL_INVALID',
  'DOOR_ON_SOLID_CHAMFER', 'FEATURE_OPENING_INVALID', 'FEATURE_OPENING_OUTSIDE_FACET', 'OPENING_IN_BAY_MOUTH',
  'OPENING_ON_CHAMFER_LEG', 'FEATURES_NOT_LIST', 'FEATURE_ID_DUPLICATE', 'FEATURE_ID_INVALID'])
  assert.ok(found.has(code), 'the random rooms reach ' + code);
assert.ok(py.pairs.some(p => p[0] > 0) && py.pairs.some(p => p[1] > 0), 'some neighbours overlap, some through a bay');
assert.ok(py.rooms.some(r => r.openings.length), 'feature openings are placed');
// The page draws a room's outline and its features' walls as SVG paths (PR2): arcs as arcs.
assert.ok(py.rooms.some(r => r.path.includes('A')) && py.rooms.some(r => r.wall_paths.some(p => p.includes('A'))),
  'paths hold arcs');
assert.ok(py.rooms.filter(r => r.has).every(r => r.walls.length > 0 || !r.shape || !(r.shape.bays.length + r.shape.chamfers.length)),
  'every drawn feature has its wall');
assert.equal(RS.svgPath([[0, 0, 0], [2, 0, 1], [2, 1, 0]]), 'M0 0L2 0A0.5 0.5 0 0 1 2 1Z');
assert.deepEqual(py.fmt.slice(0, 4), ['0.12', '0.38', '0.62', '0.88'], 'Python writes a tie to the even digit');
// The architecture layer (acs_arch and its twin in core/disciplines.js): since room
// shapes stage 3 a room with features is its outline there (the 3D, the drawings and
// the IFC draw the features truly), and the layer says its own walls stay on the
// rectangle's edges, alike on both sides. The module as the browser loads it: it reads
// the outline from core/room-shape.mjs.
const {compileArchitecture} = await import('../../public/app/core/disciplines.js');
const archModel = {wall_t: 0.2, wall_h: 3, floor_height: 3.2, levels: [{index: 0, template: 'g'}], floors: {g: {rooms: [
  {id: 'plain', rect: [0, 0, 4, 4]},
  {id: 'empty', rect: [4, 0, 4, 4], bays: [], chamfers: null},
  {id: 'bay', rect: [0, 4, 6, 4], bays: [{id: 'b', edge: 'S', kind: 'polygon3', offset: 3, width: 2, depth: 0.6}]},
  {id: 'chamfer', rect: [6, 4, 4, 4], chamfers: [{id: 'c', corner: 'NE', size: 1}]},
  {id: 'odd', rect: [8, 0, 2, 4], chamfers: 'NE'},
  {id: 'polygon', rect: [10, 0, 2, 4], polygon: [[10, 0], [12, 0], [12, 4]], bays: [{id: 'p'}]}]}}};
const archJs = compileArchitecture(JSON.parse(JSON.stringify(archModel)), 'bld_0');
const archRun = spawnSync(process.env.PYTHON || 'python3', ['-c', `
import json, sys
sys.path.insert(0, ${JSON.stringify(ROOT)})
import acs_arch
arch = acs_arch.compile_architecture(json.loads(sys.stdin.read()), "bld_0")
print(json.dumps({"approximations": arch["approximations"], "issues": arch["issues"], "spaces": arch["spaces"]}))`],
{input: JSON.stringify(archModel), encoding: 'utf8'});
assert.equal(archRun.status, 0, archRun.stderr);
const archPy = JSON.parse(archRun.stdout);
const shapes = list => list.filter(a => String(a.reason || a.code).startsWith('SPACE_SHAPE'));
assert.deepEqual(shapes(archJs.approximations), shapes(archPy.approximations));
assert.deepEqual(shapes(archJs.issues), shapes(archPy.issues));
assert.deepEqual(shapes(archPy.approximations).map(a => [a.space_id, a.reason]), [
  ['bld_0.g.bay', 'SPACE_SHAPE_WALLS_ON_RECTANGLE'], ['bld_0.g.chamfer', 'SPACE_SHAPE_WALLS_ON_RECTANGLE'],
  ['bld_0.g.odd', 'SPACE_SHAPE_APPROXIMATED'], ['bld_0.g.polygon', 'SPACE_SHAPE_UNSUPPORTED']]);
const outlines = spaces => spaces.map(s => [s.space_id, s.boundary_basis, s.area_m2, s.outline || null]);
assert.deepEqual(outlines(archJs.spaces), outlines(archPy.spaces), 'the spaces carry one outline and area on both sides');
const space = id => archPy.spaces.find(s => s.space_id === 'bld_0.g.' + id);
assert.equal(space('plain').boundary_basis, 'rectangle_edges');
assert.equal(space('plain').area_m2, 16);
assert.equal(space('odd').boundary_basis, 'rectangle_edges', 'no feature read: the rectangle');
assert.equal(space('chamfer').boundary_basis, 'outline');
assert.ok(Math.abs(space('chamfer').area_m2 - 15.5) < 1e-9, 'the chamfer takes its corner');
assert.equal(space('chamfer').outline.length, 5);
const bayArea = RS.areaParts(archModel.floors.g.rooms[2]).bay_area;
assert.ok(bayArea > 0 && Math.abs(space('bay').area_m2 - (24 + bayArea)) < 1e-9, 'the bay adds its area');

console.log('ROOM SHAPE PARITY: ok (' + rooms.length + ' rooms, ' + shaped + ' with a shape, ' + compared + ' values, '
  + found.size + ' kinds of finding)');
