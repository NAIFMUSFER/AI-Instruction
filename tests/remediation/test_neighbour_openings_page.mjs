// A door written in one room opens the wall of the room beside it too (audit 2026-12-25).
//
// Two rooms side by side each build their wall on the line between them. The page's own 3D cut a
// door only in the wall of the room that lists it, so the other room's wall stood across the way
// (and looked like a flickering panel); the sheets and the approved 3D open both. The page's
// buildRoom is cut out of viewer.js as shipped (lib_room_shape_page.mjs) and its walls are held to
// the ones the server compiles from the same plan.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {ROOT, pageScene, python} from './lib_room_shape_page.mjs';

const office = JSON.parse(fs.readFileSync(ROOT + 'tests/remediation/fixtures/viewer/office_basement.json', 'utf8'));
// A hall inside one shell: its docks and a side door are written in the zones, not in the shell.
const hall = {project: 'hall', meta: {type: 'warehouse'}, site: {w: 40, d: 30}, wall_h: 8, wall_t: 0.2, floor_height: 9,
  levels: [{index: 0, id: 'L0', name: 'G', template: 'g'}],
  floors: {g: {rooms: [
    {id: 'envelope', rect: [5, 5, 30, 20], walls: 'full'},
    {id: 'ship', rect: [5, 17, 30, 8], role: 'shipping', walls: 'none',
     docks: [{edge: 'S', count: 3, offset: 4, width: 3, height: 4, pitch: 6}]},
    {id: 'store', rect: [5, 5, 30, 12], role: 'storage', walls: 'none',
     doors: [{id: 'exit', edge: 'W', offset: 6, width: 1.2, height: 2.1}]}]}}};

const rectangles = model => Object.fromEntries(model.levels.map(level =>
  ['F' + level.index, model.floors[level.template].rooms.map(r => r.rect)]));
/** The server's wall solids of the same plan: {name: [x0, y0, z0, x1, y1, z1]}. */
const server = model => python(`
import contextlib, io, json, sys, tempfile, os
sys.path.insert(0, ${JSON.stringify(ROOT)})
import acs_compiler as C
boxes = {}
add = C.Builder.add_box
def record(self, cx, cy, cz, ex, ey, ez, mat, name, *a, **k):
    if str(name).startswith("WALL|"):
        boxes.setdefault(name.split("|")[1], []).append([cx-ex/2, cy-ey/2, cz-ez/2, cx+ex/2, cy+ey/2, cz+ez/2])
    return add(self, cx, cy, cz, ex, ey, ez, mat, name, *a, **k)
C.Builder.add_box = record
with contextlib.redirect_stdout(io.StringIO()), tempfile.TemporaryDirectory() as folder:
    C.compile_building(json.load(sys.stdin), os.path.join(folder, "b.gltf"))
print(json.dumps(boxes))`, model);
/** The page's, in the same form. */
const page = model => {
  const out = {};
  for (const {name, c, e, rot} of pageScene(model, rectangles(model)).boxes)
    if (name.startsWith('WALL|')) {
      assert.equal(rot, 0, name);
      (out[name.split('|')[1]] ||= []).push([...c.map((v, i) => v - e[i] / 2), ...c.map((v, i) => v + e[i] / 2)]);
    }
  return out;
};
const tidy = walls => Object.fromEntries(Object.entries(walls).sort(([a], [b]) => a < b ? -1 : 1)
  .map(([level, boxes]) => [level, boxes.map(b => b.map(v => (Math.round(v * 1000) / 1000 + 0).toFixed(3)).join(' ')).sort()]));

const EDGE = {N: r => ['x', r[1], r[0]], S: r => ['x', r[1] + r[3], r[0]], W: r => ['z', r[0], r[1]], E: r => ['z', r[0] + r[2], r[1]]};
let ways = 0;
for (const model of [office, hall]) {
  const here = page(model), there = server(model);
  assert.deepEqual(tidy(here), tidy(there), 'the page builds the walls of the delivered file');
  // and no wall, whichever room built it, stands in a doorway
  for (const level of model.levels) for (const room of model.floors[level.template].rooms) for (const door of [...room.doors || [],
    ...(room.docks || []).flatMap(d => Array.from({length: d.count}, (_, k) => ({edge: d.edge, offset: d.offset + k * d.pitch, width: d.width})))]) {
    const [axis, fixed, start] = EDGE[door.edge](room.rect), u = start + door.offset, y = level.index * model.floor_height + 1;
    const at = axis === 'x' ? [u, y, fixed] : [fixed, y, u];
    for (const [who, walls] of [['page', here], ['file', there]])
      assert.ok(!walls['F' + level.index].some(b => at.every((v, i) => v > b[i] + .01 && v < b[i + 3] - .01)),
        who + ': a wall stands in ' + (door.id || 'a dock') + ' of ' + room.id);
    ways++;
  }
}
assert.equal(ways, 20);

// One written on both sides is one opening; one on another storey, or past the shorter wall's end, is not this wall's.
{
  const pair = {project: 'pair', meta: {type: 'villa'}, site: {w: 20, d: 20}, wall_h: 3, wall_t: .2, floor_height: 3.4,
    levels: [{index: 0, id: 'L0', name: 'G', template: 'g'}],
    floors: {g: {rooms: [{id: 'a', rect: [2, 2, 5, 4], doors: [{id: 'd', edge: 'E', offset: 2, width: 1, height: 2.1}]},
      {id: 'b', rect: [7, 2, 5, 3], doors: [{id: 'd2', edge: 'W', offset: 2, width: 1, height: 2.1}]},
      {id: 'c', rect: [7, 5, 5, 3]}, {id: 'd', rect: [2.0004, 6.0004, 5, 4], windows: [{id: 'w', edge: 'N', offset: 2.5, width: 1, sill: 1, height: 1}]}]}}};
  assert.deepEqual(tidy(page(pair)), tidy(server(pair)), 'shared and unshared lines');
}
console.log('PASS neighbour openings: ' + ways + ' doorways of two plans, no wall across them on the page or in the file');
