// The finishing drawn on every kind of building (render/warehouse-kit.mjs, render/outdoors.mjs):
// it is fitted to what the design drew, stays inside it, and adds nothing to the model.
import assert from 'node:assert/strict';
import * as THREE from 'three';
import { warehouseKit, rackRows, hallOf } from '../../public/app/render/warehouse-kit.mjs';
import { facadeKit, daySky, faceSun, groundToHorizon, sealJoints } from '../../public/app/render/outdoors.mjs';
import { createStaging } from '../../public/app/render/staging.mjs';

const mesh = (name, x, y, z, w, h, d) => { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), new THREE.MeshStandardMaterial()); m.name = name; m.position.set(x, y, z); return m; };
const boxOf = (kit, key) => { const box = new THREE.Box3(); for (const list of kit.levels.values()) for (const m of list) if (!key || m.name.endsWith('|' + key)) { m.updateMatrixWorld(true); if (m.isInstancedMesh) { m.computeBoundingBox(); box.union(m.boundingBox); } else box.union(new THREE.Box3().setFromObject(m)); } return box; };
const near = (a, b, t = .02) => Math.abs(a - b) <= t;

// ---- a warehouse: one row of pallet racking, two levels, one load, one dock, one conveyor
const building = { meta: { type: 'warehouse' }, wall_h: 9, floor_height: 10, levels: [{ index: 0, template: 'g' }, { index: 1, kind: 'roof', template: 'roof' }],
  floors: { g: { rooms: [{ id: 'hall', rect: [0, 0, 30, 20], racks: [{ kind: 'pallet' }] }] }, roof: { rooms: [] } } };
const furn = [mesh('FURN|F0|hall|rack0r0L0', 10, .1, 6, 8.1, .07, 1.1), mesh('FURN|F0|hall|rack0r0L1', 10, 2.1, 6, 8.1, .07, 1.1),
  mesh('FURN|F0|hall|goods0r0L0s1', 9, .9, 6, 2.5, 1.5, 1), mesh('FURN|F0|hall|post0r0p0', 6, 2, 6, .1, 4, .1), mesh('FURN|F0|hall|beam0r0', 10, .32, 6, 8.1, .1, 1.1),
  mesh('FURN|F0|hall|conv0', 20, .8, 15, 8, .1, .8), mesh('FURN|F0|hall|desk1', 25, .4, 15, 1, .8, 1)];
const shell = [mesh('WALL|F0|hall|wNs0', 15, 4.5, 0, 30, 9, .25), mesh('WALL|F0|hall|wSs0', 15, 4.5, 20, 30, 9, .25), mesh('WALL|F0|hall|wWs0', 0, 4.5, 10, .25, 9, 20),
  mesh('WALL|F0|hall|wEs0', 30, 4.5, 10, .25, 9, 20), mesh('DOOR|F0|hall|dock0_0', 5, 2, 0, 3, 4, .1)];
const before = JSON.stringify(building), kit = warehouseKit(building, furn, { shell });
assert.equal(JSON.stringify(building), before, 'the design is only read');
assert.equal(rackRows(furn).length, 1);
assert.deepEqual([...kit.hide].sort(), furn.slice(0, 5).map(m => m.name).sort(), 'only the parts of the racks give way: a conveyor and a desk stay as the design drew them');
const beams = boxOf(kit, 'beam'), posts = boxOf(kit, 'post');
assert.ok(beams.min.x >= 5.94 && beams.max.x <= 14.06 && near(beams.max.z - beams.min.z, 1.1, .03), 'beams stay within the row, at its depth');
assert.ok(near(posts.max.y, 4) && posts.min.x >= 5.9 && posts.max.x <= 14.1, 'the frames are as high and as long as the row');
const load = boxOf(kit, 'wood');
assert.ok(load.min.x >= 7.7 && load.max.x <= 10.3 && near(load.min.y, .15, .03) && load.max.y < 1.7, 'pallets stand where the design put a load, and nowhere else');
assert.equal(boxOf(kit, 'crate').isEmpty(), true, 'no crate where no shelf holds one');
const roof = boxOf(kit, 'ribbed'), clad = boxOf(kit, 'clad');
assert.ok(roof.max.y < 9 && roof.min.x >= .1 && roof.max.x <= 29.9, 'the roof sheet lies under the walls\' top, inside them');
assert.ok(clad.min.x > -.2 && clad.max.x < 30.2 && clad.max.y <= 9.01, 'the cladding is a skin on the walls');
assert.ok(kit.triangles < 40000, 'light enough: ' + kit.triangles);
for (const [, list] of kit.levels) for (const m of list) assert.ok(m.name.startsWith('PQ_WAREHOUSE|'));
assert.equal(hallOf({ ...building, meta: { type: 'villa' } }), null, 'a villa has no hall');
assert.equal(warehouseKit({ meta: { type: 'villa' }, levels: [], floors: {} }, []), null);

// A real factory (2026-12-23): the lobby south of the hall showed the hall's steel sheet over its own
// panelled walls, and the store beside it met the street in plain plaster beside a clad hall.
{
  const works = structuredClone(building);
  works.floors.g.rooms.push({ id: 'lobby', role: 'lobby', rect: [0, 20, 10, 8] }, { id: 'store', role: 'storage', rect: [10, 20, 20, 8] });
  const walls = [...shell.slice(0, 4), mesh('WALL|F0|lobby|wSs0', 5, 2, 28, 10, 4, .25), mesh('WALL|F0|store|wSs0', 20, 4.5, 28, 20, 9, .25), mesh('WALL|F0|store|wWs0', 10, 4.5, 24, .25, 9, 8)];
  walls[1] = mesh('WALL|F0|hall|wSs0', 5, 4.5, 20, 10, 9, .25); walls.push(mesh('WALL|F0|hall|wSs1', 20, 4.5, 20, 20, 9, .25));
  // its truck gate, 5 m wide and written as «wood» in the design, is steel on both faces; a room's door keeps its leaf
  walls.push(mesh('DOOR|F0|store|d_truck', 20, 2.5, 28, 5, 5, .06), mesh('DOOR|F0|lobby|d_in', 5, 1.05, 28, 1, 2.1, .06));
  const sheets = warehouseKit(works, [], { shell: walls }), at = [];
  for (const list of sheets.levels.values()) for (const m of list) if (/\|(clad|dado|band)$/.test(m.name)) {
    m.updateMatrixWorld(true); const p = m.geometry.getAttribute('position'), v = new THREE.Vector3();
    for (let i = 0; i < p.count; i++) at.push(v.fromBufferAttribute(p, i).applyMatrix4(m.matrixWorld).clone());
  }
  assert.ok(at.length > 0);
  const inside = (x, z, w, d) => at.filter(v => v.x > x + .13 && v.x < x + w - .13 && v.z > z + .05 && v.z < z + d - .05);
  assert.equal(inside(0, 20, 10, 8).length, 0, 'no sheet inside the lobby');
  assert.equal(at.filter(v => v.z > 28 && v.x < 9.9).length, 0, 'the lobby keeps its own street front');
  assert.ok(at.some(v => v.z > 28.1 && v.x > 11), 'the store is clad on the street like the hall');
  assert.equal(at.filter(v => v.z < 28 && v.z > 27.5 && v.x > 10.3 && v.x < 29.7).length, 0, 'and plain inside');
  const gate = boxOf(sheets, 'door');
  assert.ok(near(gate.max.x - gate.min.x, 4.98) && gate.min.z < 27.97 && gate.max.z > 28.03, 'the truck gate is steel, inside and out');
}

// joined to the show, it is presentation and leaves with it
const stage = createStaging({ items: [], rooms: [] }, { seed: 1, detail: 1, name: 'T' });
stage.join(kit);
let marked = 0; stage.group.traverse(o => { if (o.isMesh) { marked++; assert.equal(o.userData.presentationOnly, true); } });
assert.ok(marked >= 8); stage.dispose();

// ---- a villa: a window gets its frame and a surround outside only; a court is an outside too
const villa = { meta: { type: 'villa' }, wall_t: .2, levels: [{ index: 0, template: 'g' }], floors: { g: { rooms: [{ id: 'a', rect: [0, 0, 6, 5] }, { id: 'b', rect: [6, 0, 4, 5] }, { id: 'court', type: 'courtyard', rect: [0, 5, 6, 4] }] } } };
const walls = [mesh('WALL|F0|a|wN', 3, 1.6, 0, 6, 3.2, .2), mesh('WALL|F0|a|wE', 6, 1.6, 2.5, .2, 3.2, 5), mesh('WALL|F0|a|wS', 3, 1.6, 5, 6, 3.2, .2), mesh('WINDOW|F0|a|w0', 3, 1.6, 0, 2, 1.4, .06)];
const face = facadeKit(villa, walls, { open: r => r.type === 'courtyard' });
const frame = boxOf(face, 'frame'), stone = boxOf(face, 'stone'), base = boxOf(face, 'base');
assert.deepEqual([frame.min.x, frame.max.x, frame.min.y, frame.max.y].map(v => +v.toFixed(2)), [2, 4, .9, 2.3], 'the frame is as large as the opening the design cut');
assert.ok(stone.max.z < 0 && stone.min.z > -.25, 'the surround is on the outside face only');
assert.ok(base.max.z > 5.09 && base.max.z < 5.2, 'the wall of a court has a base on the court\'s side');
const inner = [...face.levels.get('F0')].filter(m => m.name.endsWith('|base'))[0].geometry.getAttribute('position');
for (let i = 0; i < inner.count; i++) assert.ok(!(Math.abs(inner.getX(i) - 6) < .15 && inner.getZ(i) > .5 && inner.getZ(i) < 4.5), 'a wall between two rooms gets nothing');
assert.equal(facadeKit(villa, []), null);
face.dispose();

const sky = daySky(); assert.equal(sky.userData.presentation_context, true);
const ground = new THREE.MeshStandardMaterial(); groundToHorizon(ground, new THREE.Vector3(), 60, 170); assert.equal(typeof ground.onBeforeCompile, 'function');

// The sun stands on the front's side, high but not overhead, whichever side the street is on. The
// page used to open on the sun study's own noon in June, straight above: every façade in shade.
const FRONT = { N: [0, -1], S: [0, 1], E: [1, 0], W: [-1, 0] };
for (const [side, [nx, nz]] of Object.entries(FRONT)) {
  let sun = null; faceSun((elev, azi) => { sun = new THREE.Vector3().setFromSphericalCoords(1, THREE.MathUtils.degToRad(90 - elev), THREE.MathUtils.degToRad(azi)); }, { layout: { streets: [{ side }] } }, null);
  const facing = sun.x * nx + sun.z * nz;
  assert.ok(facing > .4 && sun.y > .6 && sun.y < .9, `the sun lights a façade that faces ${side} (${facing.toFixed(2)})`);
}

// No sun through a joint: both faces of a wall cast its shadow; glass, and a building too wide for
// its shadow map, are left as they were. A smaller building after a wide one is sealed again.
{
  const plaster = new THREE.MeshStandardMaterial(), glass = new THREE.MeshStandardMaterial({ transparent: true }), at = (x, m) => { const o = new THREE.Mesh(new THREE.BoxGeometry(1, 3, .2), m); o.position.x = x; return o; };
  assert.equal(sealJoints([at(0, plaster), at(1, plaster), at(2, glass)]), true);
  assert.equal(plaster.shadowSide, THREE.DoubleSide); assert.equal(glass.shadowSide, null);
  assert.equal(sealJoints([at(0, plaster), at(90, plaster)]), false); assert.equal(plaster.shadowSide, null);
  assert.equal(sealJoints([]), false);
}
console.log('PASS building look: racks, loads, roof, cladding and façades fitted to the design, presentation only');
