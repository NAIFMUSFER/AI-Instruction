// Bays and chamfers: the page's own 3D against the exported model, and the phone's
// USDZ made from that model (room shapes, stage 3).
//
// The plan of room_shape_fixture.py (a curved bay with a window across its chords, a
// three-sided bay with a door on a facet, a solid chamfer, an open chamfer with a
// window, a storey above; the hall's floor and ceiling coloured) is compiled by
// acs_compiler into the glTF the approved viewer loads, read with the pinned
// three@0.160.0 GLTFLoader, and:
//
// C. viewer.js (run as shipped, lib_room_shape_page.mjs) draws the same parts: each
//    facet wall piece, solid corner, finish, level plate strip and plate piece at the
//    same corners,
//    each door and window on a facet over the same stretch and heights (the leaf's
//    thickness is each side's own, as for every door and window), and each host
//    edge's walled pieces from and to the same points;
// D. the USDZ the approved viewer makes for Quick Look (three's USDZExporter on the
//    loaded scene, scaled to the table as designerUSDZ scales it) carries every one of
//    those parts with the glTF's points and triangles;
// E. the approved viewer's walk stops a walker where a wall at an angle stands
//    (standingCells), not over its box in plan, and keeps a square wall's box.
//
// Needs numpy (acs_compiler) and three.js: the delivery job runs it. The page against
// the Python geometry alone is test_room_shape_3d_parity.mjs (CI job 2).
//
//     node tests/remediation/test_room_shape_3d_exports.mjs
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {USDZExporter} from 'three/addons/exporters/USDZExporter.js';
import {strFromU8, unzipSync} from 'three/addons/libs/fflate.module.js';
import {standingCells} from '../../public/app/ui/approved-viewer.mjs';
import {ROOT, boxCorners, fixture, pageScene, python} from './lib_room_shape_page.mjs';

globalThis.ProgressEvent ??= class { constructor(type, detail) { this.type = type; Object.assign(this, detail); } };

const shared = fixture();
const {T, H, FH} = shared;
const model = JSON.parse(JSON.stringify(shared.model));
Object.assign(model.floors.g.rooms[0], {floor_color: '#c8b89a', ceiling_color: '#f4f1ea'});
const FEATURE = /\|(b\d+f\d+p\d+|c\d+)(_seg\d+|s\d+|[dw]\d+)$|\|solid_[NS][EW]$|\|(plate|ceil)_shape_\d+$|\|slab\|shape_\d+$/;

// The compiler writes the glTF in a folder of its own; Python hands back its text.
const built = python(`
import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, ${JSON.stringify(ROOT)})
import acs_compiler as C
import acs_room_shape as RS
model = json.loads(sys.stdin.read())
with tempfile.TemporaryDirectory(prefix="acs-room-shape-exports-") as folder:
    path = Path(folder) / "model.gltf"
    C.compile_building(json.loads(json.dumps(model)), str(path))
    text = path.read_bytes().decode("utf-8")
runs = {}
for level in model["levels"]:
    for room in model["floors"][level["template"]]["rooms"]:
        runs["F%d|%s" % (level["index"], room["id"])] = RS.wall_runs(room, model["wall_t"])
print(json.dumps({"runs": runs, "text": text}))`, model);

// The glTF as the approved viewer reads it: each part's node name and world points.
const {scene: gltfScene, parser} = await new GLTFLoader().parseAsync(built.text, '');
gltfScene.updateMatrixWorld(true);
const parts = new Map();
gltfScene.traverse(object => {
  if (!object.isMesh) return;
  const name = parser.json.nodes[parser.associations.get(object).nodes].name;
  object.userData.acsNode = name;
  const attr = object.geometry.attributes.position, points = [];
  for (let i = 0; i < attr.count; i++)
    points.push(new THREE.Vector3().fromBufferAttribute(attr, i).applyMatrix4(object.matrixWorld).toArray());
  assert.ok(!parts.has(name), name + ': one part of that name');
  parts.set(name, {object, points});
});

// ---------------------------------------------------------------------------
// C. The page against the exported model.
// ---------------------------------------------------------------------------
const page = pageScene(model, shared.rectangles);
assert.deepEqual(page.defects, []);
const pageName = name => name.replace(/s(\d+)$/, '_seg$1');
const exported = [...parts.keys()].filter(n => FEATURE.test(n)).sort();
const drawn = [...page.boxes, ...page.prisms].map(p => p.name).filter(n => FEATURE.test(n)).map(pageName).sort();
assert.deepEqual(drawn, exported, 'the page and the exported model draw the same feature parts');
assert.ok(exported.length >= 40, 'feature parts: ' + exported.length);

const TOL = 2e-5;                         // the glTF's 32-bit floats at the plan's size
function sameCorners(a, b, what) {
  const distinct = list => list.filter((p, i) => list.findIndex(q => q.every((v, k) => Math.abs(v - p[k]) < 1e-7)) === i);
  const [x, y] = [distinct(a), distinct(b)];
  assert.equal(x.length, y.length, what + ': as many corners');
  for (const p of x) assert.ok(y.some(q => q.every((v, k) => Math.abs(v - p[k]) <= TOL)), what + ': the corner ' + p);
}
const prismPoints = (points, y0, y1) => points.flatMap(([x, z]) => [[x, y0, z], [x, y1, z]]);
let checked = 0;
for (const box of page.boxes.filter(b => /^WALL\|/.test(b.name) && FEATURE.test(b.name))) {
  sameCorners(parts.get(pageName(box.name)).points, boxCorners(box), box.name);
  checked++;
}
for (const prism of page.prisms) {
  sameCorners(parts.get(prism.name).points, prismPoints(prism.points, prism.y0, prism.y1), prism.name);
  checked++;
}
// The level plates' strips, less the rooms' holes and the features'.
const strips = page.boxes.filter(b => /^FLOOR\|F\d+\|slab\|\d+$/.test(b.name));
assert.deepEqual(strips.map(b => b.name).sort(), [...parts.keys()].filter(n => /^FLOOR\|F\d+\|slab\|\d+$/.test(n)).sort(),
  'the same plate strips');
for (const box of strips) { sameCorners(parts.get(box.name).points, boxCorners(box), box.name); checked++; }

/** (along min, along max, across min, across max, y min, y max) of points in a run's frame. */
function extent(run, points) {
  const [x0, z0] = run.p0, dx = (run.p1[0] - x0) / run.length, dz = (run.p1[1] - z0) / run.length;
  const along = points.map(([x, , z]) => (x - x0) * dx + (z - z0) * dz);
  const across = points.map(([x, , z]) => -(x - x0) * dz + (z - z0) * dx);
  const ys = points.map(p => p[1]);
  return [Math.min(...along), Math.max(...along), Math.min(...across), Math.max(...across), Math.min(...ys), Math.max(...ys)];
}
let leaves = 0, hosts = 0;
for (const [key, runs] of Object.entries(built.runs)) {
  const [fkey, room] = key.split('|');
  for (const run of runs) {
    if (run.kind === 'edge') {
      // The host edge's walled piece: from and to the same points, at the top of the storey.
      const head = `WALL|${fkey}|${room}|w${run.edge}p${run.piece}`;
      const mine = page.boxes.filter(b => b.name.startsWith(head + 's')).map(b => boxCorners(b));
      const theirs = [...parts.entries()].filter(([n]) => n.startsWith(head + '_seg')).map(([, p]) => p.points);
      assert.ok(mine.length && theirs.length, head + ': on both sides');
      const span = list => { const e = list.map(points => extent(run, points)); return [Math.min(...e.map(v => v[0])), Math.max(...e.map(v => v[1]))]; };
      const [a, b] = [span(mine), span(theirs)];
      assert.ok(Math.abs(a[0] - b[0]) <= TOL && Math.abs(a[1] - b[1]) <= TOL, head + `: ${a} (page) != ${b} (glTF)`);
      hosts++;
      continue;
    }
    // Each door and window on a facet: the same stretch and heights, on the run.
    const tag = run.kind === 'bay' ? `b${run.feature}f${run.facet}p${run.piece}` : `c${run.feature}`;
    for (const cut of run.cuts) {
      const name = `${cut.key === 'doors' ? 'DOOR' : 'WINDOW'}|${fkey}|${room}|${tag}${cut.key === 'doors' ? 'd' : 'w'}${cut.index}`;
      const mine = extent(run, boxCorners(page.boxes.find(b => b.name === name))), theirs = extent(run, parts.get(name).points);
      for (const k of [0, 1, 4, 5]) assert.ok(Math.abs(mine[k] - theirs[k]) <= TOL, `${name}: ${mine} (page) != ${theirs} (glTF)`);
      for (const e of [mine, theirs]) assert.ok(Math.abs(e[2] + e[3]) <= TOL && e[3] > 0, name + ': centred on the run');
      leaves++;
    }
  }
}
assert.ok(checked >= 30 && leaves >= 7 && hosts >= 10, `parts ${checked}, leaves ${leaves}, host pieces ${hosts}`);
console.log(`PASS the page draws the exported model's ${checked} feature and plate parts at the same corners, `
  + `${leaves} doors and windows over the same stretches and ${hosts} host pieces between the same points`);

// ---------------------------------------------------------------------------
// D. The USDZ for Quick Look, made from the loaded model as designerUSDZ makes it.
// ---------------------------------------------------------------------------
const size = new THREE.Box3().setFromObject(gltfScene), extentOf = size.getSize(new THREE.Vector3()), center = size.getCenter(new THREE.Vector3());
const scale = 1.2 / Math.max(extentOf.x, extentOf.z, 1), copy = gltfScene.clone(true), wrap = new THREE.Group();
copy.scale.setScalar(scale); copy.position.set(-center.x * scale, -size.min.y * scale, -center.z * scale);
wrap.add(copy); wrap.updateMatrixWorld(true);
const warn = console.warn; console.warn = () => {};
let usdz;
try { usdz = await new USDZExporter().parse(wrap, {quickLookCompatible: true}); } finally { console.warn = warn; }
const files = unzipSync(usdz), main = strFromU8(files['model.usda']);
const xforms = new Map();
for (const m of main.matchAll(/def Xform "Object_(\d+)" \(\s*prepend references = @\.\/geometries\/(Geometry_\d+)\.usda@<\/Geometry>[\s\S]*?matrix4d xformOp:transform = \( (\([^)]*\)), (\([^)]*\)), (\([^)]*\)), (\([^)]*\)) \)/g))
  xforms.set(Number(m[1]), {geometry: m[2], rows: m.slice(3, 7).map(r => r.slice(1, -1).split(',').map(Number))});
const numbers = text => text.split(/[^-0-9.e+]+/).filter(Boolean).map(Number);
let carried = 0;
copy.traverse(object => {
  if (!object.isMesh || !FEATURE.test(object.userData.acsNode)) return;
  const name = object.userData.acsNode, x = xforms.get(object.id);
  assert.ok(x, name + ': in the USDZ');
  const text = strFromU8(files[`geometries/${x.geometry}.usda`]);
  const flat = numbers(/point3f\[\] points = \[([^\]]*)\]/.exec(text)[1]), R = x.rows;
  const points = [];
  for (let i = 0; i < flat.length; i += 3) {
    const [px, py, pz] = flat.slice(i, i + 3);
    points.push([0, 1, 2].map(k => px * R[0][k] + py * R[1][k] + pz * R[2][k] + R[3][k]));
  }
  const want = parts.get(name).points.map(p => new THREE.Vector3(...p).applyMatrix4(copy.matrixWorld).toArray());
  assert.equal(points.length, want.length, name + ': as many points in the USDZ');
  points.forEach((p, i) => assert.ok(p.every((v, k) => Math.abs(v - want[i][k]) <= 1e-5 * scale + 1e-7),
    `${name}: point ${i} ${p} (USDZ) != ${want[i]} (glTF)`));
  const indices = numbers(/int\[\] faceVertexIndices = \[([^\]]*)\]/.exec(text)[1]);
  assert.equal(indices.length, object.geometry.index.count, name + ': as many triangles in the USDZ');
  carried++;
});
assert.equal(carried, exported.length, 'every feature part reaches the USDZ');
console.log(`PASS the USDZ for Quick Look carries all ${carried} feature parts with the glTF's points and triangles`);

// ---------------------------------------------------------------------------
// E. The approved viewer's walk: a wall at an angle stops a walker where it stands.
// ---------------------------------------------------------------------------
const R = .28;                                   // the walker (approved-viewer startWalk)
const plan = name => parts.get(name).points.map(([x, , z]) => [x, z]);
const boxOf = points => [Math.min(...points.map(p => p[0])), Math.min(...points.map(p => p[1])),
  Math.max(...points.map(p => p[0])), Math.max(...points.map(p => p[1]))];
const stops = (boxes, x, z) => boxes.some(([x0, z0, x1, z1]) => x + R > x0 && x - R < x1 && z + R > z0 && z - R < z1);
const runOf = name => {
  const [, fkey, room, tag] = /^WALL\|(F\d+)\|([^|]+)\|(b\d+f\d+p\d+|c\d+)_seg\d+$/.exec(name);
  return built.runs[fkey + '|' + room].find(r => (r.kind === 'bay' ? `b${r.feature}f${r.facet}p${r.piece}` : `c${r.feature}`) === tag);
};
const hullArea = points => {                     // the part's footprint: its distinct corners around their middle
  const distinct = points.filter((p, i) => points.findIndex(q => Math.abs(q[0] - p[0]) < 1e-7 && Math.abs(q[1] - p[1]) < 1e-7) === i);
  const mx = distinct.reduce((a, p) => a + p[0], 0) / distinct.length, mz = distinct.reduce((a, p) => a + p[1], 0) / distinct.length;
  const ring = distinct.sort((a, b) => Math.atan2(a[1] - mz, a[0] - mx) - Math.atan2(b[1] - mz, b[0] - mx));
  return Math.abs(ring.reduce((a, [x, z], i) => { const [u, v] = ring[(i + 1) % ring.length]; return a + x * v - u * z; }, 0)) / 2;
};
let angled = 0, cellArea = 0, boxArea = 0;
for (const name of exported.filter(n => /^WALL\|.*_seg\d+$/.test(n))) {
  const points = plan(name), box = boxOf(points), cells = standingCells(points, box), run = runOf(name);
  const area = (box[2] - box[0]) * (box[3] - box[1]);
  if (Math.abs((run.p1[0] - run.p0[0]) * (run.p1[1] - run.p0[1])) < 1e-9) {
    assert.equal(cells, null, name + ': a wall square to the plan keeps its box'); continue;
  }
  if (cells === null) { assert.ok(hullArea(points) >= 0.9 * area, name + ': its box is nearly the wall'); continue; }
  // Every point of the part is in a cell, and the cells cover no more than its box.
  for (const [x, z] of points)
    assert.ok(cells.some(([x0, z0, x1, z1]) => x >= x0 - 1e-9 && x <= x1 + 1e-9 && z >= z0 - 1e-9 && z <= z1 + 1e-9), name + ': covers ' + [x, z]);
  const covered = cells.reduce((a, [x0, z0, x1, z1]) => a + (x1 - x0) * (z1 - z0), 0);
  assert.ok(covered <= area + 1e-9, name + ': no more than its box');
  angled++; cellArea += covered; boxArea += area;
}
assert.ok(angled >= 8, 'walls at an angle: ' + angled);
assert.ok(cellArea < 0.75 * boxArea, `the cells cover ${cellArea.toFixed(2)} m² of the walls' ${boxArea.toFixed(2)} m² of boxes`);
// The bedroom's open chamfer (16, 10 cut by 1 m): a walker 0.6 m in from its wall, inside the
// wall's box in plan, is free; on the wall, stopped. A square wall stops as its box did.
const chamfer = exported.filter(n => n.startsWith('WALL|F0|bed|c0_seg')).flatMap(n => standingCells(plan(n), boxOf(plan(n))));
const [cx, cz] = [15.5 - 0.6 / Math.SQRT2, 9.5 - 0.6 / Math.SQRT2];
const chamferBox = boxOf(exported.filter(n => n.startsWith('WALL|F0|bed|c0_seg')).flatMap(plan));
assert.ok(cx > chamferBox[0] && cz > chamferBox[1], 'the spot is inside the chamfer wall\'s box in plan');
assert.ok(stops([chamferBox], cx, cz) && !stops(chamfer, cx, cz), 'the walker passes inside the chamfer');
assert.ok(stops(chamfer, 15.5, 9.5), 'the chamfer wall stops a walker');
const host = [...parts.keys()].find(n => n.startsWith('WALL|F0|hall|wSp0_seg'));
assert.equal(standingCells(plan(host), boxOf(plan(host))), null, host + ': a host wall keeps its box');
console.log(`PASS the approved walk stands ${angled} walls at an angle on their cells (${cellArea.toFixed(2)} of `
  + `${boxArea.toFixed(2)} m² of boxes) and keeps square walls' boxes`);
