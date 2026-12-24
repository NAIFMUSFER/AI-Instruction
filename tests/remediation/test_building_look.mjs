// The finishing drawn on every kind of building (render/warehouse-kit.mjs, render/outdoors.mjs):
// it is fitted to what the design drew, stays inside it, and adds nothing to the model.
import assert from 'node:assert/strict';
import * as THREE from 'three';
import { warehouseKit, rackRows, hallOf } from '../../public/app/render/warehouse-kit.mjs';
import { openAir } from '../../public/app/core/room-dimensions.mjs';
import { createOutdoors, facadeKit, daySky, faceSun, filePart, finishBuilding, groundToHorizon, sealJoints } from '../../public/app/render/outdoors.mjs';
import { roofKit } from '../../public/app/render/roof-kit.mjs';
import { approvedBand, createSiteBand, siteBandLayout } from '../../public/app/render/site-band.mjs';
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
assert.ok(stone.max.z < 0 && stone.min.z > -.3, 'the surround is on the outside face only');
assert.ok(base.max.z > 5.09 && base.max.z < 5.2, 'the wall of a court has a base on the court\'s side');
const inner = [...face.levels.get('F0')].filter(m => m.name.endsWith('|base'))[0].geometry.getAttribute('position');
for (let i = 0; i < inner.count; i++) assert.ok(!(Math.abs(inner.getX(i) - 6) < .15 && inner.getZ(i) > .5 && inner.getZ(i) < 4.5), 'a wall between two rooms gets nothing');
assert.equal(facadeKit(villa, []), null);
face.dispose();

// ---- the finishing of a whole façade (2026-12-23: «our site lacks details», the outsides read as
// plain boxes): shades, stone, timber and a framed door, on the walls the design drew and nowhere else.
// A block of W × D metres: rooms on both sides of a corridor, `storeys` of them over a basement.
function block({ type, storeys, W = 18, D = 14, H = 3, rise = 3.2, basement = true, street = 'N', ground = null }) {
  const t = .2, z = D / 2, meshes = [], levels = [], plate = [['a', 0, 0, W / 2, z - 1], ['b', W / 2, 0, W / 2, z - 1], ['ممر', 0, z - 1, W, 2], ['c', 0, z + 1, W, z - 1]];
  const rooms = plate.map(([id, x, zz, w, d]) => ({ id, role: id === 'ممر' ? 'corridor' : ground?.[id] || 'bedroom', name: id === 'ممر' ? 'ممر الغرف' : id, rect: [x, zz, w, d] }));
  // one straight wall with its openings [at, width, sill, height, kind], cut as the viewer cuts them
  const wall = (F, room, tag, alongX, line, a, b, low, high, openings = []) => {
    let k = 0; const box = (u0, u1, y0, y1) => { if (u1 - u0 < .01 || y1 - y0 < .01) return; const u = (u0 + u1) / 2, y = (y0 + y1) / 2; meshes.push(mesh(`WALL|${F}|${room}|${tag}s${k++}`, alongX ? u : line, y, alongX ? line : u, alongX ? u1 - u0 : t, y1 - y0, alongX ? t : u1 - u0)); };
    let from = a; for (const [at, w, sill, h, kind] of openings) {
      box(from, at, low, high); box(at, at + w, low, low + sill); box(at, at + w, low + sill + h, high); from = at + w;
      const u = at + w / 2, y = low + sill + h / 2; meshes.push(mesh(`${kind}|${F}|${room}|0`, alongX ? u : line, y, alongX ? line : u, alongX ? w : .05, h, alongX ? .05 : w));
    }
    box(from, b, low, high);
  };
  for (let i = basement ? -1 : 0; i < storeys; i++) {
    const F = 'F' + i, low = i * rise, high = low + H; levels.push({ index: i, template: 'g' });
    const row = i < 0 ? [] : [[1.2, 1.8, .9, 1.4, 'WINDOW'], [4.4, .7, 1.6, .6, 'WINDOW'], [6, .7, 1.6, .6, 'WINDOW']], back = i < 0 ? [] : [[2, 1.6, .9, 1.4, 'WINDOW'], [9, 1.6, .9, 1.4, 'WINDOW']];
    wall(F, 'a', 'wN', true, 0, 0, W / 2, low, high, row);
    wall(F, 'b', 'wN', true, 0, W / 2, W, low, high, i ? row.map(([u, ...r]) => [u + W / 2, ...r]) : [[W / 2 + 2, 1.3, 0, 2.3, 'DOOR'], [W / 2 + 5, 1.8, .9, 1.4, 'WINDOW']]);
    wall(F, 'c', 'wS', true, D, 0, W, low, high, back);
    for (const [line, tag] of [[0, 'wW'], [W, 'wE']]) { wall(F, tag === 'wW' ? 'a' : 'b', tag, false, line, 0, z - 1, low, high, i < 0 ? [] : [[2, 1.4, .9, 1.4, 'WINDOW']]); wall(F, 'ممر', tag, false, line, z - 1, z + 1, low, high); wall(F, 'c', tag, false, line, z + 1, D, low, high); }
    wall(F, 'a', 'wS', true, z - 1, 0, W, low, high, [[3, .9, 0, 2.1, 'DOOR'], [12, .9, 0, 2.1, 'DOOR']]); wall(F, 'c', 'wN', true, z + 1, 0, W, low, high, [[7, .9, 0, 2.1, 'DOOR']]); wall(F, 'a', 'wE', false, W / 2, 0, z - 1, low, high);
  }
  const top = storeys * rise, R = 'F' + storeys; levels.push({ index: storeys, kind: 'roof', template: 'roof' });
  for (const [tag, alongX, line, b] of [['wN', true, 0, W], ['wS', true, D, W], ['wW', false, 0, D], ['wE', false, W, D]]) wall(R, 'roof', tag, alongX, line, 0, b, top, top + .9);
  return { building: { meta: { type }, site: { w: W, d: D, streets: [street] }, wall_h: H, wall_t: t, floor_height: rise, levels, floors: { g: { rooms }, roof: { rooms: [{ id: 'roof', role: 'roof_deck', rect: [0, 0, W, D] }] } } }, meshes, top };
}
// every face of every piece of a kit, as a box
function* patches(kit) {
  for (const [floor, list] of kit.levels) for (const m of list) { const p = m.geometry.getAttribute('position');
    for (let i = 0; i < p.count; i += 4) { const box = new THREE.Box3(); for (let j = i; j < i + 4; j++) box.expandByPoint(new THREE.Vector3(p.getX(j), p.getY(j), p.getZ(j))); yield { floor, key: m.name.split('|')[2], box }; } }
}
function audit(kit, { building, meshes }, what) {
  const openings = meshes.filter(m => /^(WINDOW|DOOR)/.test(m.name)).map(m => { const box = new THREE.Box3().setFromObject(m), alongX = box.max.x - box.min.x > box.max.z - box.min.z; return { box, u: alongX ? 'x' : 'z', v: alongX ? 'z' : 'x' }; });
  const { w: W, d: D } = building.site, rooms = building.floors.g.rooms.filter(r => !openAir(r)).map(r => r.rect), roof = 'F' + building.levels.at(-1).index;
  for (const { floor, key, box } of patches(kit)) {
    assert.ok(box.min.x >= -.75 && box.max.x <= W + .75 && box.min.z >= -.75 && box.max.z <= D + .75, `${what}: ${key} stands at most .6 m out of the wall`);
    if (key === 'frame') continue;   // the frame stands in the opening itself
    for (const o of openings) if (box.max[o.u] - box.min[o.u] > .02 && box.max.y - box.min.y > .02) assert.ok(!(box.min[o.u] < o.box.max[o.u] - .005 && box.max[o.u] > o.box.min[o.u] + .005 && box.min.y < o.box.max.y - .005 && box.max.y > o.box.min.y + .005 && box.min[o.v] < o.box.max[o.v] + .7 && box.max[o.v] > o.box.min[o.v] - .7), `${what}: ${key} covers no opening`);
    if (floor === roof && key !== 'cap' && key !== 'metal') assert.ok(!(box.min.x > .11 && box.max.x < W - .11 && box.min.z > .11 && box.max.z < D - .11), `${what}: ${key} is on the outside of the parapet, not over the roof`);
    if (floor !== roof) for (const [x, z, w, d] of rooms) for (const c of [box.min, box.max]) assert.ok(!(c.x > x + .11 && c.x < x + w - .11 && c.z > z + .11 && c.z < z + d - .11), `${what}: ${key} is not inside a room`);
  }
}
const shapeOf = kit => JSON.stringify([...patches(kit)].map(p => [p.key, ...p.box.min.toArray(), ...p.box.max.toArray()].map(v => typeof v === 'number' ? +v.toFixed(3) : v)));
const colourOf = kit => [...kit.levels.values()].flat().map(m => m.name + m.material.color.getHexString()).join();
for (const [what, plan] of Object.entries({ villa: { type: 'villa', storeys: 2 }, flats: { type: 'apartment', storeys: 4 }, offices: { type: 'office', storeys: 3, W: 24, street: 'E' } })) {
  const made = block(plan), was = JSON.stringify(made.building), kit = facadeKit(made.building, made.meshes, { open: openAir }), again = facadeKit(made.building, made.meshes, { open: openAir });
  assert.equal(JSON.stringify(made.building), was, 'the plan is only read');
  audit(kit, made, what);
  assert.equal(shapeOf(kit) + colourOf(kit), shapeOf(again) + colourOf(again), what + ': the same plan always looks the same');
  const keys = new Set([...kit.levels.values()].flat().map(m => m.name.split('|')[2]));
  for (const key of ['stone', 'frame', 'metal', 'clad', 'wood', 'base', 'glow', 'cap']) assert.ok(keys.has(key), `${what} has its ${key}`);
  for (const [floor, list] of kit.levels) assert.ok(list.length <= 7, `${what}: ${floor} is drawn in ${list.length} calls`);
  assert.equal(kit.levels.has('F-1'), false, 'a basement under the ground gets nothing');
  const base = boxOf(kit, 'base'), cap = boxOf(kit, 'cap'); assert.ok(near(base.min.y, 0) && base.max.y < .5, 'the plinth stands on the ground, not in the basement');
  assert.ok(cap.min.y > made.top + .85, 'only the parapet has a coping: no wall under a storey');
  // the entrance: its canopy is over the door on the street's side, the one the plan has
  const lamps = boxOf(kit, 'glow'); assert.ok(lamps.max.z < 0 && lamps.min.x > 9 && lamps.max.x < 18 + (plan.W || 0) && lamps.max.y < 2.3, 'lamps stand beside the main door');
  assert.ok(kit.triangles < 1700 * (plan.storeys + 1), `${what}: ${kit.triangles} triangles`);
  // a view cut open shows the design's own walls
  for (const [floor, list] of kit.levels) for (const m of list) if (/clad|wood|metal|cap|glow/.test(m.name)) assert.equal(!!m.userData.ceiling, floor !== 'F' + plan.storeys, 'the roof seen alone keeps its coping');
  kit.dispose(); again.dispose();
}
{
  // a room painted by the owner keeps his colour outside too: no stone or timber is laid over it
  const made = block({ type: 'villa', storeys: 2 }); for (const m of made.meshes) if (/^WALL/.test(m.name)) m.material.userData.tint = '#22c55e';
  const kit = facadeKit(made.building, made.meshes, { open: openAir }); assert.ok(boxOf(kit, 'clad').isEmpty()); assert.ok(!boxOf(kit, 'stone').isEmpty()); kit.dispose();
  // an approved version wears the same finishing over its file's own parts, which write their corners in place
  const inPlace = m => { m.updateMatrix(); const o = new THREE.Mesh(m.geometry.clone().applyMatrix4(m.matrix).toNonIndexed(), m.material); delete o.geometry.parameters; o.name = m.name.replace(/s(\d+)$/, '_seg$1'); return o; };
  const layers = meshes => Object.fromEntries(['WALL', 'WINDOW', 'DOOR'].map(l => [l, { meshes: meshes.filter(m => m.name.startsWith(l + '|')) }])), registry = layers(made.meshes), joined = [], staging = { join: k => joined.push(k) };
  const file = made.meshes.map(inPlace), corners = file.map(m => [...m.geometry.attributes.position.array]), names = file.map(m => m.name);
  assert.ok(file.some(m => /_seg\d+$/.test(m.name)) && file.every(m => m.position.length() === 0), 'as the approved file writes them');
  finishBuilding(staging, made.building, layers(file), new Set(), 1, true); assert.equal(joined.length, 1, 'an approved version is finished too'); const worn = joined.pop();
  const drawn = facadeKit(made.building, made.meshes, { open: openAir }); assert.equal(worn.triangles, drawn.triangles, 'the same finishing as on its draft');
  for (const key of ['stone', 'frame', 'metal']) { const a = boxOf(worn, key), b = boxOf(drawn, key); assert.ok(a.min.distanceTo(b.min) < .01 && a.max.distanceTo(b.max) < .01, 'in the same places: ' + key); }
  assert.deepEqual(file.map(m => [...m.geometry.attributes.position.array]), corners); assert.deepEqual(file.map(m => m.name), names); worn.dispose(); drawn.dispose();
  // a wall that is not an upright box (angled, or a facet of a bay) keeps its plain face
  const wall = new THREE.Mesh(new THREE.BoxGeometry(4, 3, .2).rotateY(.6).translate(5, 1.5, 5), new THREE.MeshStandardMaterial()); wall.name = 'WALL|F0|a|wN_seg0'; delete wall.geometry.parameters;
  assert.equal(filePart(wall).box, false); assert.equal(filePart(file.find(m => /^WALL/.test(m.name))).box, true); assert.equal(filePart(new THREE.Mesh(new THREE.BufferGeometry())), null);
  finishBuilding(staging, made.building, registry, new Set(), 1, false); assert.equal(joined.length, 1); joined[0].dispose();
}
{
  // ---- the top of a building: pavers, a gravel margin, a water tank and air conditioners on its flat roof
  const topped = (plan, decks, slabs = [[0, 0, plan.W || 18, plan.D || 14]]) => { const made = block(plan), F = 'F' + plan.storeys; made.building.floors.roof.rooms = decks; for (const [k, [x, z, w, d]] of slabs.entries()) made.meshes.push(mesh(`FLOOR|${F}|slab|${k}`, x + w / 2, made.top - .075, z + d / 2, w, .15, d)); return { ...made, F }; };
  const deck = (id, ...rect) => ({ id: 'roof_level_1_' + id, role: 'roof_deck', rect }), corners = (kit, key) => { const at = []; for (const list of kit.levels.values()) for (const m of list) if (m.name.endsWith('|' + key)) { const p = m.geometry.getAttribute('position'); for (let i = 0; i < p.count; i++) at.push([p.getX(i), p.getY(i), p.getZ(i)]); } return at; };
  const rooms = [deck('hall', 0, 0, 18, 6), deck('stair', 0, 6, 5, 8), deck('bed', 5, 6, 13, 8)], made = topped({ type: 'villa', storeys: 2 }, rooms), was = JSON.stringify(made.building), kit = roofKit(made.building, made.meshes);
  assert.equal(JSON.stringify(made.building), was, 'the plan is only read'); assert.deepEqual([...kit.levels.keys()], ['F2'], 'only on the roof');
  const paved = boxOf(kit, 'paved'), plant = corners(kit, 'plant'); assert.deepEqual([paved.min.x, paved.max.x, paved.min.z, paved.max.z].map(v => +v.toFixed(3)), [0, 18, 0, 14], 'the pavers cover the roof the design drew, and end with it');
  assert.ok(paved.min.y >= made.top - .001 && paved.max.y < made.top + .02);
  const high = plant.filter(p => p[1] > made.top + .1); assert.ok(high.length > 100 && high.every(([x, , z]) => x > .55 && x < 17.45 && z > .55 && z < 13.45), 'the plant stands clear of the parapet');
  assert.ok(Math.max(...plant.map(p => p[1])) < made.top + 2, 'and is no taller than a tank'); assert.ok(plant.filter(p => p[1] > made.top + 1.5).every(([x, , z]) => x < 5 && z > 6), 'the tank stands over the stair, away from the street');
  assert.ok([...kit.levels.values()].flat().length <= 3 && kit.triangles < 6000, `light enough: ${kit.triangles}`); assert.ok([...kit.levels.values()].flat().every(m => !m.userData.ceiling), 'the roof seen alone keeps it');
  const again = roofKit(made.building, made.meshes); assert.equal(JSON.stringify(corners(again, 'plant')), JSON.stringify(plant), 'the same plan always looks the same'); again.dispose(); kit.dispose();
  // what the design itself put on the roof is left clear
  const shade = mesh('OBJ|F2|roof_level_1_stair|0', 2.5, made.top + 1.3, 10, 4, 2.6, 6), beside = roofKit(made.building, made.meshes, { objects: [shade, mesh('OBJ|F0|a|0', 9, 1, 9, 18, 2, 14)] });
  const stands = corners(beside, 'plant').filter(p => p[1] > made.top + .1); assert.ok(stands.length > 100 && stands.every(([x, , z]) => !(x > .5 && x < 4.95 && z > 6.55)), 'plant keeps half a metre from it'); beside.dispose();
  // a hole in the slab stays a hole, a floor the design finished keeps its finish, a deck that is not a rectangle keeps the roof plain
  const holed = topped({ type: 'villa', storeys: 2 }, [deck('all', 0, 0, 18, 14)], [[0, 0, 18, 6], [0, 6, 6, 8], [9, 6, 9, 8]]), open = roofKit(holed.building, holed.meshes);
  assert.ok(['paved', 'plant'].every(key => corners(open, key).every(([x, , z]) => !(x > 6.01 && x < 8.99 && z > 6.01))), 'nothing over the opening of a stair'); open.dispose();
  const own = topped({ type: 'villa', storeys: 2 }, [{ ...deck('terrace', 0, 0, 18, 6) }, deck('bed', 0, 6, 18, 8)]); own.meshes.push(mesh('FLOOR|F2|roof_level_1_terrace|plate', 9, own.top + .012, 3, 18, .024, 6)); const kept = roofKit(own.building, own.meshes); assert.ok(boxOf(kept, 'paved').min.z > 5.99); kept.dispose();
  const cut = topped({ type: 'villa', storeys: 2 }, [{ ...deck('a', 0, 0, 18, 6), chamfers: [{ corner: 'NE', size: 2 }] }, deck('b', 0, 6, 18, 8)]), plainRoof = roofKit(cut.building, cut.meshes); assert.ok(boxOf(plainRoof, 'paved').isEmpty() && corners(plainRoof, 'plant').every(([, , z]) => z > 6.5)); plainRoof.dispose();
  // a store: a ribbed sheet, its ridge and vents over the hall, pavers over the offices, and no house tank
  const store = topped({ type: 'warehouse', storeys: 1, W: 40, D: 24 }, [deck('storage', 0, 0, 30, 24), deck('office', 30, 0, 10, 24)]), sheeted = roofKit(store.building, store.meshes, { industrial: true });
  assert.ok(near(boxOf(sheeted, 'sheet').max.x, 30) && near(boxOf(sheeted, 'paved').min.x, 30), 'each over its own rooms'); assert.ok(Math.max(...corners(sheeted, 'plant').filter(p => p[0] > 30).map(p => p[1])) < store.top + 1.4, 'no tank'); assert.ok(corners(sheeted, 'plant').some(p => p[0] < 30 && p[1] > store.top + .6), 'vents along the ridge'); sheeted.dispose();
  // nothing where the design draws no roof, or no deck on it
  assert.equal(roofKit(made.building, []), null); assert.equal(roofKit({ ...made.building, levels: made.building.levels.slice(0, 2) }, made.meshes), null); assert.equal(roofKit(topped({ type: 'villa', storeys: 2 }, []).building, made.meshes), null); assert.equal(roofKit({}, []), null);
}
{
  // a street front without a window: the stone rises over its door
  const made = block({ type: 'apartment', storeys: 3 }), blank = { ...made, meshes: made.meshes.filter(m => !(m.name.startsWith('WINDOW') && Math.abs(m.position.z) < .01)) }, kit = facadeKit(blank.building, blank.meshes, { open: openAir });
  audit(kit, blank, 'blank front'); const over = [...patches(kit)].filter(p => p.key === 'clad' && p.floor === 'F2' && p.box.max.z < 0); assert.ok(over.length && over.some(p => p.box.min.x < 11 && p.box.max.x > 12.3)); kit.dispose();
}
{
  // a building on its plot's line: nothing stands over the neighbour's land, the street's side keeps its canopy
  const made = block({ type: 'villa', storeys: 2 }), kit = facadeKit(made.building, made.meshes, { open: openAir }), { w: W, d: D } = made.building.site;
  for (const { key, box } of patches(kit)) if (key !== 'frame' && key !== 'cap') assert.ok(box.min.x > -.185 && box.max.x < W + .185 && box.max.z < D + .185, `${key} stays on the plot`);
  assert.ok(boxOf(kit, 'metal').min.z < -.5, 'over the street the canopy stands out');
  // what is pressed thin keeps its order: two finishes never share a plane on a face, or they flicker
  const shared = (k, side, line) => { const flat = [...patches(k)].filter(p => p.box.max[side] - p.box.min[side] < 1e-5 && (line < 1 ? p.box.min[side] < 0 : p.box.min[side] > line)), u = side === 'x' ? 'z' : 'x'; let sum = 0;
    flat.forEach((p, i) => flat.slice(i + 1).forEach(q => { if (p.key === q.key || Math.abs(p.box.min[side] - q.box.min[side]) > 5e-4) return; const l = Math.min(p.box.max[u], q.box.max[u]) - Math.max(p.box.min[u], q.box.min[u]), h = Math.min(p.box.max.y, q.box.max.y) - Math.max(p.box.min.y, q.box.min.y); if (l > .02 && h > .02) sum += l * h; })); return sum; };
  const flats = block({ type: 'apartment', storeys: 4 }), tight = facadeKit(flats.building, flats.meshes, { open: openAir }); assert.ok(shared(tight, 'z', D) < .1, 'the back of the flats, on the plot line'); tight.dispose();
  // no plot was stated: the site is the building's own outline, no side is a neighbour's, and the front keeps its canopy
  for (const type of ['villa', 'apartment']) { const none = block({ type, storeys: 2 }); none.building.site.streets = []; const k = facadeKit(none.building, none.meshes, { open: openAir }); assert.ok(boxOf(k, 'metal').min.z < -.5, `${type}: a canopy at its door`); assert.ok(shared(k, 'z', 0) < .1); k.dispose(); }
  // with land beside it the window boxes and shades are back
  const wide = structuredClone(made.building); wide.site.d = D + 6; const free = facadeKit(wide, made.meshes, { open: openAir }); assert.ok(boxOf(free, 'metal').max.z > D + .3); free.dispose();
  // a wall moved by an edit does not repaint the building
  const edited = structuredClone(made.building); edited.floors.g.rooms[0].rect[2] -= .1; const same = facadeKit(edited, made.meshes, { open: openAir }); assert.equal(colourOf(same), colourOf(kit)); same.dispose(); kit.dispose();
  // a curved bay keeps its own face: no surround on the one facet that lies square
  const bay = [mesh('WALL|F0|a|b0f0p4', 6, 1.6, -1, 1, 3.2, .2), mesh('WINDOW|F0|a|b0f0p5', 6, 1.6, -1, .8, 1.2, .1)], round = facadeKit(made.building, [...made.meshes, ...bay], { open: openAir }); assert.ok(![...patches(round)].some(p => p.key !== 'metal' && p.box.min.z < -.95)); round.dispose();
  // a ground floor raised over a basement that shows: no dark foot in mid-air
  const up = made.meshes.map(m => { const c = m.clone(); c.position.y += 1; return c; }), high = facadeKit({ ...made.building, levels: made.building.levels.map(l => ({ ...l, elevation: (l.elevation ?? l.index * 3.6) + 1 })) }, up, { open: openAir });
  assert.ok(boxOf(high, 'base').isEmpty() || boxOf(high, 'base').min.y < .3); high.dispose();
}
assert.equal(openAir({ name: 'ممر الغرف', role: 'corridor' }), false, 'a corridor inside is no garden path');
assert.equal(openAir({ name: 'منطقة الاستلام والشحن', role: 'dock' }), false, 'the loading hall of a warehouse is inside: it is clad like the hall, not faced in stone');
assert.equal(openAir({ name: 'ممر الحديقة', role: 'path' }), true); assert.equal(openAir({ role: 'courtyard' }), true);
{
  // a factory: its gate and its hall in steel, the offices beside it finished as a front; nothing over the gate
  const works = { meta: { type: 'factory' }, site: { w: 30, d: 20, streets: ['N'] }, wall_h: 7, floor_height: 7.4, levels: [{ index: 0, template: 'g' }, { index: 1, kind: 'roof', template: 'roof' }], floors: { g: { rooms: [{ id: 'hall', role: 'production', rect: [8, 0, 22, 20] }, { id: 'office', role: 'office', rect: [0, 0, 8, 20] }] }, roof: { rooms: [{ id: 'roof', role: 'roof_deck', rect: [0, 0, 30, 20] }] } } };
  const parts = [mesh('WALL|F0|hall|wNs0', 11, 3.5, 0, 6, 7, .2), mesh('WALL|F0|hall|wNs1', 16.5, 6, 0, 5, 2, .2), mesh('WALL|F0|hall|wNs2', 24.5, 3.5, 0, 11, 7, .2), mesh('DOOR|F0|hall|0', 16.5, 2.5, 0, 5, 5, .06), mesh('WALL|F0|office|wNs0', 1, 3.5, 0, 2, 7, .2), mesh('WALL|F0|office|wNs1', 2.6, 4.7, 0, 1.2, 4.6, .2), mesh('WALL|F0|office|wNs2', 5.6, 3.5, 0, 4.8, 7, .2), mesh('DOOR|F0|office|0', 2.6, 1.2, 0, 1.2, 2.4, .06), mesh('WALL|F0|hall|wSs0', 19, 3.5, 20, 22, 7, .2), mesh('WALL|F0|office|wEs0', 8, 3.5, 10, .2, 7, 20), mesh('WALL|F1|roof|wNs0', 15, 7.85, 0, 30, .9, .2)];
  const kit = facadeKit(works, parts, { open: openAir, industrial: true }), canopy = [...patches(kit)].filter(p => p.key === 'metal' && p.box.min.z < -.6);
  audit(kit, { building: works, meshes: parts }, 'factory');
  assert.ok(canopy.some(p => p.box.min.x < 14 && p.box.max.x > 19 && p.box.min.y > 5), 'a canopy over the gate, clear of it');
  assert.ok(boxOf(kit, 'clad').max.x < 8.01 && boxOf(kit, 'clad').min.z < -.1, 'the offices wear stone, the hall its sheet');
  assert.ok(!canopy.some(p => p.box.min.y < 2.4)); kit.dispose();
}

// ---- the wall the site states is finished too, within its own line and clear of its gates
{
  const site = { w: 20, d: 24, boundary_wall: true, streets: ['N'], gates: [{ name: 'بوابة', rect: [8, 0, 4, .2] }] }, layout = siteBandLayout(site), plain = createSiteBand(layout), done = createSiteBand(layout, { finish: true });
  assert.ok(layout.wall.length && layout.gates.some(g => g.side === 'N'), 'a wall with its gate');
  const parts = band => { const out = [], m = new THREE.Matrix4(); band.group.updateMatrixWorld(true); band.group.traverse(o => { if (!o.isInstancedMesh) return; o.geometry.computeBoundingBox(); for (let i = 0; i < o.count; i++) { o.getMatrixAt(i, m); out.push(o.geometry.boundingBox.clone().applyMatrix4(m)); } }); return out; };
  const a = parts(plain), b = parts(done), gate = layout.gates.find(g => g.side === 'N'); assert.ok(b.length > a.length, 'finished');
  for (const box of b) assert.ok(box.min.x > -.08 && box.max.x < 20.08 && box.min.z > -.08 && box.max.z < 24.08, 'the finish stays on the wall');
  const between = list => list.filter(q => q.min.z < .3 && q.max.x > gate.a + .1 && q.min.x < gate.b - .1).length; assert.equal(between(b), between(a), 'nothing is added in the gate');
  // An approved file that draws the wall itself: its wall stays, the same finish is laid on it, and its gates get their leaves.
  const own = [mesh('w0', 4, 1.1, .1, 8, 2.4, .2), mesh('w1', 16, 1.1, .1, 8, 2.4, .2)].map((m, k) => { m.userData.acs_approved = { name: 'SITE|boundary_wall|N|' + k }; return { mesh: m }; });
  const over = approvedBand(layout, own), band = createSiteBand(over, { finish: true, ground: -.1 }), worn = parts(band);
  assert.deepEqual([over.wall, over.piers, over.surfaces, over.dress.length], [[], [], [], 2], 'the wall is drawn once: by the file');
  assert.equal(band.group.getObjectByName('PQ_SITE_WALL'), undefined);
  for (const [a, b] of [[0, 8], [12, 20]]) assert.ok(worn.some(q => near(q.min.x, a, .08) && near(q.max.x, b, .08) && q.min.y >= 2.29 && q.max.y < 2.36), 'a coping on top of each piece of it');
  assert.ok(worn.some(q => q.min.x > 7.9 && q.max.x < 12.1 && q.max.y - q.min.y > 1.5), 'a leaf in its gate');
  assert.ok(worn.every(q => q.min.x > -.08 && q.max.x < 20.08 && q.max.z < .3), 'and nothing off its line');
  const none = approvedBand(layout, [{ mesh: mesh('WALL|F0|a', 1, 1, 1, 1, 1, 1) }]); assert.deepEqual([none.gates, none.dress, none.wall.length], [[], undefined, layout.wall.length], 'a file without the wall keeps the band\'s');
  plain.dispose(); done.dispose(); band.dispose();
}

const sky = daySky(); assert.equal(sky.userData.presentation_context, true);
const ground = new THREE.MeshStandardMaterial(); groundToHorizon(ground, new THREE.Vector3(), 60, 170); assert.equal(typeof ground.onBeforeCompile, 'function');
// By night the studio's own sky goes dark and the far ground with it: the ground kept the colour of
// the day's horizon, a white band behind a dark building (seen on the live site 2026-12-23).
{
  const measured = { visible: true, material: { visible: true, uniforms: { sunPosition: { value: new THREE.Vector3(0, .8, .6) } } } }, scene = new THREE.Scene();
  const out = createOutdoors(scene, measured), shader = { uniforms: {}, vertexShader: '#include <common>\n#include <begin_vertex>', fragmentShader: '#include <common>\n#include <opaque_fragment>' };
  ground.onBeforeCompile(shader); const dark = shader.uniforms.acsDark, meets = shader.uniforms.acsMeets;
  assert.equal(out.sky.material.uniforms.dark, dark, 'the sky and the ground are dark together');
  const state = (night, height) => { measured.material.uniforms.sunPosition.value.y = height; out.show(night); return [out.sky.visible, measured.material.visible, dark.value, meets.value]; };
  assert.deepEqual(state(false, .8), [true, false, 0, 1], 'by day');
  assert.deepEqual(state(true, -.1), [true, false, 1, 1], 'by night');
  assert.deepEqual(state(false, .1), [false, true, 0, 0], 'under the study\'s low sun the measured sky shows, and the ground does not fade into another');
  assert.deepEqual(state(false, .8), [true, false, 0, 1], 'and the day comes back');
}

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
{
  // a tree keeps its leaves off the building: a palm in a 2 m strip beside a wall stands towards the plot's wall
  const room = [2, 5, 20, 20], layout = siteBandLayout({ w: 25, d: 30, boundary_wall: true, features: [{ kind: 'garden', rect: [0, 5, 2, 20] }, { kind: 'garden', rect: [0, 25, 25, 5] }] }, [room]);
  assert.ok(layout.trees.length > 4);
  for (const t of layout.trees) { const dx = Math.max(room[0] - t.x, 0, t.x - room[0] - room[2]), dz = Math.max(room[1] - t.z, 0, t.z - room[1] - room[3]); assert.ok(Math.hypot(dx, dz) >= t.crown * 1.25 + .1, `a crown of ${t.crown} at ${t.x}, ${t.z} meets the wall`); assert.ok(t.x > .2 && t.z < 29.8, 'and stands inside its bed'); }
  assert.ok(layout.trees.some(t => t.crown > 1.4), 'a palm with room for it is full');
  // in a court between rooms, or a strip between two wings, the far edge is another wall: it stays in the middle
  const court = siteBandLayout({ w: 15, d: 15, features: [{ kind: 'garden', rect: [6, 6, 3, 3] }] }, [[0, 0, 15, 6], [0, 6, 6, 3], [9, 6, 6, 3], [0, 9, 15, 6], [6, 6, 3, 3]]).trees;
  assert.ok(court.length && court.every(t => Math.abs(t.x - 7.5) < .01 && Math.abs(t.z - 7.5) < .01 && t.crown * 1.25 <= 1.31), 'the palm of a small court stands in its middle, clear of its walls');
  for (const t of siteBandLayout({ w: 20, d: 20, features: [{ kind: 'garden', rect: [8, 0, 4, 18] }] }, [[0, 0, 8, 18], [12, 0, 8, 18]]).trees) assert.ok(Math.abs(t.x - 10) < .01 && t.crown * 1.25 <= 1.81);
}
