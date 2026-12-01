// The page's room-size convention against the Python one (owner decision 2026-12-01):
// acs_room_dimensions.py and public/app/core/room-dimensions.mjs read the same
// words as centreline, write the same labels and measure the same clear sizes.
// No DOM, provider or npm dependency.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import * as R from '../../public/app/core/room-dimensions.mjs';

const ROOT = new URL('../../', import.meta.url).pathname;
const villa = JSON.parse(readFileSync(ROOT + 'tests/remediation/fixtures/geometry/owner_villa_plan.json', 'utf8'));
const mixed = JSON.parse(JSON.stringify(villa));
mixed.meta.exterior_wall_t = 0.3; mixed.meta.interior_wall_t = 0.1;
mixed.floors.level_0.rooms[0].walls = ['N', 'S', 'E'];
mixed.floors.level_0.rooms[3].wall_t = 0.25;
const warehouse = {meta: {type: 'warehouse'}, site: {w: 60, d: 40}, wall_t: 0.2,
  levels: [{index: 0, template: 'g'}], floors: {g: {rooms: [
    {id: 'store', role: 'storage', rect: [0, 0, 40, 30]}, {id: 'pump', role: 'plant', rect: [40, 0, 5, 4.9]},
    {id: 'office', role: 'office', rect: [45, 0, 4, 4.9]}, {id: 'c', role: 'corridor', rect: [40, 4.9, 20, 1.5]},
    {id: 'yard', role: 'truck_court', rect: [0, 30, 40, 10]}, {id: 'wc', role: 'bathroom', rect: [49, 0, 2.5, 2.5]}]}}};
const models = {villa, mixed, warehouse};
const texts = ['مطبخ 5.75 × 5.50', 'مطبخ 5.75 × 5.50 محوري', 'المقاسات محورية', 'مقاسها محوريًا', 'من محور الجدار',
  'من محاور الجدران', 'من منتصف الجدار', 'على المحاور', 'measured centreline', 'centre line sizes', 'center-line',
  'to the wall axis', 'dimensions c/c', 'المقاسات ليست محورية', 'مقاس غير محوري', 'not centreline', 'مِحْوَرِيّ',
  'kitchen 5 x 4', 'مقاسات صافية'];
const sized = ['مطبخ 5.75 × 5.50\nمجلس 7.60 × 5.50 محوري', 'مطبخ 5.75 × 5.50. المقاسات المكتوبة على محاور الجدران.',
  'غرفة ٤ × ٥\nصالة ٦ × ٧ من محور الجدار'];

const script = `
import json, sys
sys.path.insert(0, ${JSON.stringify(ROOT)})
import acs_room_dimensions as RD
data = json.loads(sys.stdin.read())
out = {"basis": [RD.basis_of(t) for t in data["texts"]],
       "size": [[RD.size_basis(t, i) for i in range(0, len(RD.plain(t)), 3)] for t in data["sized"]],
       "labels": [RD.size_label(5.75, 5.5), RD.size_label(5.75, 5.5, RD.CENTRELINE), RD.said_label(5.55, 5.3),
                  RD.size_label(3.8, 5.3)],
       "clear": {name: {"%s/%s" % k: [round(v, 6) for v in s] for k, s in RD.clear_sizes(m).items()}
                 for name, m in data["models"].items()},
       "centreline": [round(v, 6) for v in RD.centreline_size(5.75, 5.5, None, 0.2)]}
print(json.dumps(out, ensure_ascii=False))`;
const run = spawnSync('python3', ['-c', script], {input: JSON.stringify({texts, sized, models}), encoding: 'utf8'});
assert.equal(run.status, 0, run.stderr);
const py = JSON.parse(run.stdout);

assert.deepEqual(texts.map(R.basisOf), py.basis, 'the centreline words');
assert.deepEqual(sized.map(t => Array.from({length: Math.ceil(R.fold(t).length / 3)}, (_, k) => R.sizeBasis(t, k * 3))),
  py.size, 'a size takes its line, else a sentence about the sizes');
assert.deepEqual([R.sizeLabel(5.75, 5.5), R.sizeLabel(5.75, 5.5, R.CENTRELINE), R.saidLabel(5.55, 5.3), R.sizeLabel(3.8, 5.3)],
  py.labels, 'labels');
assert.deepEqual(R.centrelineSize(5.75, 5.5).map(v => Math.round(v * 1e6) / 1e6), py.centreline);
for (const [name, model] of Object.entries(models)) {
  const js = {};
  for (const level of model.levels) {
    const rooms = model.floors[level.template].rooms;
    for (const room of rooms) js[level.template + '/' + room.id] = R.clearRoomSize(room, rooms, model).map(v => Math.round(v * 1e6) / 1e6);
  }
  assert.deepEqual(js, py.clear[name], name + ': the same clear size for every room');
}
assert.deepEqual(py.clear.villa['level_0/level_0_kitchen_1'], [5.55, 5.3], "the owner's kitchen is 5.55 × 5.30 clear");
console.log('ROOM DIMENSIONS PARITY: ok (' + texts.length + ' phrases, ' + Object.keys(py.clear).length + ' models)');
