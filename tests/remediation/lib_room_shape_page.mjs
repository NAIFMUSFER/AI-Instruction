// The page's own 3D of a plan with bays and chamfers, without three.js: viewer.js's
// buildRoom, buildShapedWalls, shapedFinish, shapePlates and their helpers, cut out of
// the file as shipped and run with a recording addBox and addPrism (as
// test_shape_byte_identity.mjs runs buildRoom). Used by test_room_shape_3d_parity.mjs
// (CI job 2) and test_room_shape_3d_exports.mjs (the delivery job). Not a test itself.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import * as RS from '../../public/app/core/room-shape.mjs';
import {openAir} from '../../public/app/core/room-dimensions.mjs';
import * as SG from '../../public/app/core/storey-geometry.mjs';
import {objKind, objMaterial} from '../../public/app/core/object-kinds.mjs';

export const ROOT = new URL('../../', import.meta.url).pathname;
const VIEWER = readFileSync(ROOT + 'public/app/core/viewer.js', 'utf8');

/** Python's answer to ``script`` (stdin: ``input`` as JSON, stdout: JSON). */
export function python(script, input = null) {
  const run = spawnSync(process.env.PYTHON || 'python3', ['-c', script],
    {input: JSON.stringify(input), encoding: 'utf8', maxBuffer: 1 << 28});
  assert.equal(run.status, 0, run.stderr);
  return JSON.parse(run.stdout);
}

/** room_shape_fixture.py's plan, with and without its features, its sizes, and each
 * level's plate rectangles (acs_pbr.plate_rect, the twin of the page's pqPlateRect). */
export function fixture() {
  return python(`
import json, sys
sys.path[:0] = [${JSON.stringify(ROOT)}, ${JSON.stringify(ROOT + 'tests/remediation')}]
import acs_pbr as PBR
import acs_storey_geometry as SG
import room_shape_fixture as F
model = F.shaped_building()
site = [0.0, 0.0, model["site"]["w"], model["site"]["d"]]
rects = {}
for level in model["levels"]:
    pp = PBR.plate_rect([rect for _, rect in SG.plate(model, level)[0]], site)
    rects["F%d" % level["index"]] = pp.get("rectangles") or [pp["rect"]]
print(json.dumps({"model": model, "plain": F.plain(model), "T": F.T, "H": F.H, "FH": F.FH, "rectangles": rects}))`);
}

/** The source of one top-level declaration of viewer.js, to its closing brace
 * (test_shape_byte_identity.mjs's take). */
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
  'acsRoomRect', 'acsList', 'roomOpenings', 'neighbourOpenings', 'buildRoom', 'dockOpenings', 'slabStrips', 'acsCount', 'acsPlace',
  'runBox', 'buildShapedWalls', 'shapedFinish', 'shapePlates'];
const CONSTS = ['ROLE_COLOR', 'POINT_KINDS', 'SCENE_LIMITS', 'ADMIN_ROLES'];
/** compile()'s own statements that lay a level's plate: its strips, less the rooms'
 * holes and the features' (shapePlates), and the features' pieces. */
function levelPlate() {
  const start = VIEWER.indexOf('(_pp.rectangles||[_pr]).flatMap(');
  const last = VIEWER.indexOf('if(_shape)_shape.pieces.forEach(', start);
  assert.ok(start > 0 && last > start && last - start < 400, 'compile() lays the level plate as expected');
  return 'function levelPlate(grp,_pp,_pr,holes,_shape,baseY,slabT,fkey){\n'
    + VIEWER.slice(start, VIEWER.indexOf('\n', last)) + '\n}';
}
/** compile()'s own statement that hands buildRoom the ways through written in the rooms beside:
 * what it gives is what the page draws, so a page that stops asking is seen here. */
function levelOpenings() {
  const said = [...VIEWER.matchAll(/^ *(def\.beside=.+;)$/gm)].map(m => m[1]);
  assert.equal(said.length, 1, 'compile() gives buildRoom the openings of the rooms beside, once');
  return 'function levelOpenings(rooms){\nconst def={};' + said[0] + '\nreturn def.beside;\n}';
}
const SOURCE = CONSTS.map(name => take(VIEWER, 'const ' + name)).join('\n') + '\n'
  + FUNCTIONS.map(name => take(VIEWER, 'function ' + name + '(')).join('\n') + '\n' + levelPlate() + '\n' + levelOpenings();

/** The page's scene of a plan, level by level, as compile() builds its rooms and level
 * plates (the plan's levels are on the ground, none open to the air), each plate over
 * ``rectangles[F<i>]`` (acs_pbr.plate_rect's, as compile() reads pqPlateRect's):
 * {boxes: [{name, c, e, mat, rot}], prisms: [{name, points, y0, y1, mat}], defects,
 *  plates: {F<i>: shapePlates(...)}}. */
export function pageScene(model, rectangles) {
  const boxes = [], prisms = [], defects = [];
  const record = () => () => {};
  const context = {
    acsBuildDefect: (kind, reason, sample) => defects.push([kind, reason, String(sample)]),
    addBox: (group, cx, cy, cz, ex, ey, ez, mat, name, shadow, tint, rotY) => {
      boxes.push({name, c: [cx, cy, cz], e: [ex, ey, ez], mat, rot: rotY || 0}); return null; },
    addPrism: (group, pts, y0, y1, mat, name) => { prisms.push({name, points: pts, y0, y1, mat}); return null; },
    RoomShape: RS, openAir, objKind, objMaterial,
    buildRacks: record(), buildLanes: record(), buildStations: record(), buildDocks: record(), buildObjects: record(),
    Math, Number, String, Array, Object, JSON, Set, Map, isFinite,
  };
  const page = vm.runInNewContext(SOURCE + '\n({buildRoom, levelOpenings, shapePlates, levelPlate})', context);
  const def = {site: model.site, wall_h: model.wall_h, wall_t: model.wall_t, industrial: model.meta?.type === 'warehouse'};
  const levels = [...model.levels].sort((a, b) => a.index - b.index);
  const plates = {}, slabT = SG.slabThickness(model);
  const rows = levels.map(level => ({level, index: level.index, at: level.index * model.floor_height,
    rooms: JSON.parse(JSON.stringify(model.floors[level.template].rooms))}));
  const plated = row => [...new Set(SG.plated(model, rows, row).map(([room]) => room))];
  levels.forEach((level, n) => {
    const {rooms, at: baseY} = rows[n], fkey = 'F' + level.index, tops = SG.wallHeights(model, rows, rows[n]);
    plates[fkey] = page.shapePlates(rooms, plated(rows[n]), SG.plateOutset(model), n ? plated(rows[n - 1]) : null);
    const rects = rectangles[fkey];
    page.levelPlate({}, {valid: true, rect: rects[0], rectangles: rects}, rects[0], [], plates[fkey], baseY, slabT, fkey);
    const shapeOthers = rooms.filter(r => !openAir(r)), beside = page.levelOpenings(rooms);
    for (const room of rooms)
      page.buildRoom({}, room, fkey, baseY, {...def, tops, holes: [], ceilingHoles: [], doorPairs: null, beside,
        shapeOthers});
  });
  return {boxes, prisms, defects, plates: JSON.parse(JSON.stringify(plates))};
}

/** The eight corners of a page box, turned as three.js turns it about +Y. */
export function boxCorners(box) {
  const [cx, cy, cz] = box.c, [ex, ey, ez] = box.e, c = Math.cos(box.rot), s = Math.sin(box.rot), out = [];
  for (const a of [-ex / 2, ex / 2]) for (const y of [-ey / 2, ey / 2]) for (const b of [-ez / 2, ez / 2])
    out.push([cx + a * c + b * s, cy + y, cz - a * s + b * c]);
  return out;
}
