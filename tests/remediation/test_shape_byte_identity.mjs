// Plans without room features keep the page's own scene byte for byte (curved and
// angled rooms, PR0). Twin of test_shape_byte_identity.py, on the same fourteen
// fixtures (the Python suite loads them, so both read the same plans).
//
// What is hashed, per fixture:
// * the page's 3D rooms: viewer.js buildRoom, the function the curved rooms will
//   change, run as shipped with its own helpers (wallSolids, wallOpenings, edgeGeom,
//   openU, dockOpenings, slabStrips ...) cut out of viewer.js, and a recording addBox
//   in place of three.js. Every box (centre, size, material, tag, tint) is kept to
//   1e-6 m. The warehouse builders (racks, lanes, stations, docks, objects) and the
//   slab are outside buildRoom's walls and recorded by name only;
// * every room's clear size and card lines (room-dimensions.mjs clearRoomSize and
//   roomCardLines), as the page's room cards write them.
// No three.js, DOM, network or npm dependency: CI job 2 runs it.
//
// Record again (only for an intended change of output):
//   node tests/remediation/test_shape_byte_identity.mjs --record
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {readFileSync, writeFileSync} from 'node:fs';
import vm from 'node:vm';
import * as R from '../../public/app/core/room-dimensions.mjs';

const ROOT = new URL('../../', import.meta.url).pathname;
const GOLDEN = ROOT + 'tests/remediation/fixtures/shape_identity/page_scene.json';
const VIEWER = readFileSync(ROOT + 'public/app/core/viewer.js', 'utf8');

/** The source of one top-level declaration of viewer.js, to its closing brace. */
export function take(src, head) {
  const start = src.indexOf(head);
  assert.ok(start >= 0, head + ' is in viewer.js');
  let depth = 0, i = src.indexOf('{', start), quote = null;
  for (; i < src.length; i++) {
    const c = src[i];
    if (quote) {
      if (c === '\\') { i++; continue; }
      if (c === quote) quote = null;
      continue;
    }
    if (c === '/' && src[i + 1] === '/') { i = src.indexOf('\n', i); continue; }
    if (c === '/' && src[i + 1] === '*') { i = src.indexOf('*/', i) + 1; continue; }
    if (c === "'" || c === '"') { quote = c; continue; }
    if (c === '{') depth++;
    else if (c === '}' && --depth === 0) break;
  }
  let end = i + 1;
  while (src[end] === ')' || src[end] === ';') end++;
  return src.slice(start, end);
}

const FUNCTIONS = ['normHex', 'acsCapList', 'normEdge', 'edgeGeom', 'openU', 'wallSolids', 'wallOpenings',
  'acsRoomRect', 'acsList', 'roomOpenings', 'buildRoom', 'dockOpenings', 'slabStrips', 'acsCount', 'acsPlace'];
const CONSTS = ['ROLE_COLOR', 'POINT_KINDS', 'SCENE_LIMITS', 'ADMIN_ROLES'];
const source = CONSTS.map(name => take(VIEWER, 'const ' + name)).join('\n') + '\n'
  + FUNCTIONS.map(name => take(VIEWER, 'function ' + name + '(')).join('\n');

const round = v => typeof v === 'number' ? Math.round(v * 1e6) / 1e6 + 0 : v;

function scene(model) {
  const boxes = [], defects = [];
  const record = name => (group, room) => { boxes.push([name, String(room && room.id)]); };
  const context = {
    acsBuildDefect: (kind, reason, sample) => defects.push([kind, reason, String(sample)]),
    addBox: (group, ...args) => { boxes.push(args.map(round)); return null; },
    buildRacks: record('racks'), buildLanes: record('lanes'), buildStations: record('stations'),
    buildDocks: record('docks'), buildObjects: record('objects'), Math, Number, String, Array, Object,
    JSON, Set, isFinite,
  };
  const buildRoom = vm.runInNewContext(source + '\nbuildRoom', context);
  const bt = String((model.meta || {}).type || 'residential').toLowerCase();
  const def = {site: model.site, wall_h: model.wall_h || 3.0, wall_t: model.wall_t || 0.15,
    industrial: /warehouse|industrial|factory|logistic/.test(bt)};
  const fh = model.floor_height || (def.wall_h + 0.2);
  for (const level of model.levels || []) {
    const rooms = ((model.floors || {})[level.template] || {}).rooms || [];
    const baseY = Number.isFinite(level.elevation) ? level.elevation : level.index * fh;
    // buildRoom writes the opening edges it normalises back into the room: a copy.
    for (const room of JSON.parse(JSON.stringify(rooms)))
      buildRoom({}, room, 'F' + level.index, baseY, {...def, holes: [], ceilingHoles: [], doorPairs: null,
        beside: null});
  }
  return {boxes, defects};
}

function cards(model) {
  const rows = [];
  for (const level of model.levels || []) {
    const rooms = ((model.floors || {})[level.template] || {}).rooms || [];
    for (const room of rooms) {
      if (!Array.isArray(room.rect)) continue;
      let clear = null;
      try { clear = R.clearRoomSize(room, rooms, model).map(round); } catch (e) { clear = 'ERROR'; }
      rows.push([level.index, room.id, clear,
        R.roomCardLines(room.rect[2], room.rect[3], Array.isArray(clear) ? clear : null)]);
    }
  }
  return rows;
}

const sha = value => createHash('sha256').update(JSON.stringify(value)).digest('hex');

const loader = `
import json, sys
sys.path.insert(0, ${JSON.stringify(ROOT + 'tests/remediation')})
import test_shape_byte_identity as T
print(json.dumps({name: T.CASES[name]()[0] for name in T.CASES}, ensure_ascii=False))`;
const run = spawnSync(process.env.PYTHON || 'python3', ['-c', loader], {encoding: 'utf8', maxBuffer: 64 << 20});
assert.equal(run.status, 0, run.stderr);
const models = JSON.parse(run.stdout);

const now = {};
for (const [name, model] of Object.entries(models)) {
  const built = scene(model);
  assert.ok(built.boxes.length > 0, name + ': the page builds its rooms');
  now[name] = {page_rooms: sha(built), room_cards: sha(cards(model))};
}

if (process.argv.includes('--record')) {
  writeFileSync(GOLDEN, JSON.stringify({schema: 'acs.shape-byte-identity-page/1',
    note: 'sha256 of the page scene of plans without room features; see tests/remediation/test_shape_byte_identity.mjs.',
    outputs: now}, null, 1) + '\n');
  console.log('recorded ' + Object.keys(now).length + ' fixtures');
} else {
  const golden = JSON.parse(readFileSync(GOLDEN, 'utf8')).outputs;
  assert.deepEqual(Object.keys(golden).sort(), Object.keys(now).sort(), 'the same fixtures as recorded');
  const drift = [];
  for (const [name, row] of Object.entries(golden))
    for (const [key, want] of Object.entries(row))
      if (now[name][key] !== want) drift.push(name + '/' + key);
  assert.deepEqual(drift, [], 'the page scene changed for plans without room features');
  // The same run twice gives the same bytes.
  const again = scene(models.owner_villa);
  assert.equal(sha(again), now.owner_villa.page_rooms);
  console.log('SHAPE BYTE IDENTITY (page): ok (' + Object.keys(now).length + ' fixtures)');
}
