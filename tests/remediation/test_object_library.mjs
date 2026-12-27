// The pieces a plan places are what their names say, on the page as in the delivered file.
//
// The page kept a copy by hand of the server's list, and a piece its list did not know was a
// block of wood: a basement of parked cars was a floor of wooden boards, a prayer hall's rows and
// an ablution hall's seats were timber, a car ramp a wooden cube (audit, 25 Dec 2026). There is one
// list now (acs_object_library.py, written to public/app/generated/object-library.mjs).
//
// 1. The page's list is the server's, and each rule of core/object-kinds.mjs answers as its twin.
// 2. The noun of a name says what the piece is; an unknown noun is a grey block of its own size.
// 3. viewer.js draws each piece of a room where and as acs_compiler.py does (materials, sizes),
//    bays as lines on the floor, a ramp climbing from its lower level to its upper one.
// 4. No second list or rule is left in either builder.
//
// Needs numpy (acs_compiler): the plan contracts job. No three.js, DOM or npm dependency.
//     node tests/remediation/test_object_library.mjs
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import * as LIB from '../../public/app/generated/object-library.mjs';
import * as K from '../../public/app/core/object-kinds.mjs';
import {ROOT, python as run, take} from './lib_room_shape_page.mjs';

let checks = 0;
const ok = (value, message) => { checks++; assert.ok(value, message); };
const same = (a, b, message) => { checks++; assert.deepEqual(a, b, message); };
const read = path => readFileSync(ROOT + path, 'utf8');
const python = (script, input) => run('import sys; sys.path.insert(0,' + JSON.stringify(ROOT) + ')\n' + script, input);
const r4 = v => +v.toFixed(4) + 0;

// 1. One list.
same(JSON.parse(JSON.stringify({...LIB})), python(`
import json, acs_object_library as L
print(json.dumps({"OBJ_LIB": L.OBJ_LIB, "OBJ_AR": L.OBJ_AR, "LIBRARY_WORDS": L.LIBRARY_WORDS, "ALONE": L.ALONE,
  "NOT_A_KIND": L.NOT_A_KIND, "AFTER_THE_NOUN": L.AFTER_THE_NOUN, "ABOUT_THE_NOUN": L.ABOUT_THE_NOUN, "PLAN_KINDS": L.PLAN_KINDS, "OBJ_MAT": L.OBJ_MAT, "NEUTRAL": L.NEUTRAL,
  "UNSTATED_MAT": L.UNSTATED_MAT, "STALL_PAINT": L.STALL_PAINT, "STALL_LINE_M": L.STALL_LINE_M, "BAY_WIDTH_M": L.BAY_WIDTH_M,
  "RAMP_MARK_M": L.RAMP_MARK_M}))`), 'the page\'s list is the server\'s: run tools/build_object_library.py');
for (const table of [LIB.OBJ_AR, LIB.LIBRARY_WORDS, LIB.ALONE])
  ok(Object.values(table).every(k => LIB.OBJ_LIB[k]), 'every word names a piece of the list');
ok(LIB.PLAN_KINDS.every(k=>LIB.OBJ_LIB[k]),'a plan\'s own pieces are in the list');
// The noun of a name says what the piece is. Any known word inside a name used to decide: a
// visitor's chair was a visitor, a car lift a car, a TV unit a screen in the air (review 25 Dec 2026).
const nouns={visitor_chair:'chair',engineer_desk:'desk',child_bed:'bed',worker_locker:null,tv_unit:null,car_lift:null,truck_dock:null,hand_truck:null,
  curtain_wall:null,ramp_guard:null,parking_sign:'sign',side_table:'table',worker:'worker',visitor_2:'visitor',delivery_truck:'truck',reach_truck:'reachtruck',
  bed_double:'bed',sofa_l_shape:'sofa',stairs_main:'stairs','fire stairs':'stairs',parking_bay_1:'parking',prayer_rows:'rug',washing_machine:'washer',shelving_unit:'shelf',
  'سرير طفل':'bed','كرسي زائر':'chair','مكتب مهندس':'desk','خزانة عمال':'wardrobe','وحدة تلفزيون':null,'منصة شاحنة':null,'رافعة سيارات':null,
  'رافعة شوكية متوازنة 1':'forklift','عامل نظافة':'worker','رفوف تخزين':'shelf','كنبة L':'sofa','حوض نباتات':'planter',
  // a design's own pieces, in both languages, and names whose noun is another piece's
  ramp:'ramp',car_ramp:'ramp','منحدر السيارات':'ramp','مواقف الموظفين':'parking',stall_3:'parking',toilet_stall:null,'سجادة صلاة':'rug',prayer_mat:'rug',
  ablution_seats:'ablution','مقاعد وضوء':'ablution',shower:'shower','رافعة':'forklift',pallet_truck:null,water_treatment_plant:null,'لوحة كهرباء':null,
  // the words of a home and an office, in the plural too (second check, 25 Dec 2026)
  'كنب':'sofa','كنب زاوية':'sofa','طقم كنب':'sofa','الكنبات':'sofa','كراسي':'chair','كراسي انتظار':'chair','كراسي طلاب':'chair','طاولات':'table','طاولات طلاب':'table',
  'مقعد':'chair','مقاعد انتظار':'chair','مقعد طويل':'chair','مقعد حمام':'toilet','كرسي حمام':'toilet','جزيرة المطبخ':'counter','جزيرة مطبخ':'counter','جزيرة':'counter','جزيرة نخيل':null,
  'مكاتب':'desk','مكاتب الموظفين':'desk','أسرة':'bed','خزائن الموظفين':'wardrobe','دواليب المطبخ':'cabinet','خزائن المطبخ':'cabinet','ثلاجات':'fridge','مغاسل':'sink','ستائر':'curtain',
  'أرفف':'shelf','بالتات':'pallet','صناديق':'box','خزانات مياه':null,'لوحات كهرباء':null,kitchen_island:'counter',island:'counter',traffic_island:null,lab_bench:null,nightstand:'table',
  'dining table for 8':'dining',dining_table_8:'dining',desk_with_chair:'desk',table_with_chairs:'table','sofa 3 seater':'sofa','chair near door':'chair',
  stair:null,stair_flight:null,bed_single:'bed_single',bed2:'bed',chairs:'chair',shelves:'shelf','طاولة طعام':'dining','12':null,'—':null};
const answers=python('import json,sys,acs_object_library as L\nprint(json.dumps([L.obj_kind({"kind":w}) for w in json.load(sys.stdin)]))',Object.keys(nouns));
Object.entries(nouns).forEach(([name,kind],i)=>same([K.objKind({kind:name}),K.objKind({name}),answers[i]],[kind,kind,kind],name));
for (const kind of Object.keys(LIB.OBJ_LIB)) same(K.objKind({kind}), kind, kind);
for (const [word, kind] of [...Object.entries(LIB.OBJ_AR), ...Object.entries(LIB.LIBRARY_WORDS), ...Object.entries(LIB.ALONE)])
  same(K.objKind({kind: word}), kind, word);
{
  const asked = [{}, {mat: 'furn'}, {mat: 'counter'}].flatMap(o => [null, ...Object.keys(LIB.OBJ_LIB)].map(k => [o, k]));
  same(asked.map(([o, k]) => K.objMaterial(o, k)),
    python('import json,sys,acs_object_library as L\nprint(json.dumps([L.obj_material(o,k) for o,k in json.load(sys.stdin)]))', asked), 'each piece\'s material');
  const bays = [[2.5, 5.5], [5.5, 2.5], [10, 5.5, 4], [5, 5.5, 2], [5.5, 5, 2], [5.5, 25, 10], [3, 6, 0], [3, 6, 2.5], [0.2, 4, 1], [12, 5, '4']];
  same(bays.map(b => K.stallLines(...b).map(l => l.map(r4))),
    python('import json,sys,acs_object_library as L\nprint(json.dumps([[[round(v,4)+0 for v in l] for l in L.stall_lines(*b)] for b in json.load(sys.stdin)]))', bays), 'a bay\'s lines');
  same([K.stallLines(10, 5.5, 4).length, K.stallLines(5, 5.5, 2)[4][0], K.stallLines(5.5, 5, 2)[4][1]], [7, 0, 0], 'bays stand side by side, each near a car\'s width');
  const ramps = [[{}, 3, -3.5], [{direction: 'N'}, 3, -3.5], [{from: -3.5, to: 0, direction: 'e'}, 9, -3.5], [{from: 0, to: -3.5, direction: 'E'}, 9, -3.5],
    [{from: -3.5, to: 0, down: 'S'}, 1, 0], [{from: -3.5, to: 0}, 1, 0], [{from: 'x', to: 0, direction: 'W'}, 1.2, 0], [{direction: 'up'}, 0.01, 0]];
  same(ramps.map(([o, h, y]) => { const c = K.rampClimb(o, h, y); return [c.foot, c.rise, c.way]; }),
    python('import json,sys,acs_object_library as L\nprint(json.dumps([L.ramp_climb(o,h,y) for o,h,y in json.load(sys.stdin)]))', ramps), 'a ramp\'s climb');
}

// 3. The page's builder, as shipped, with a recording addBox; the server's, its own parts.
const VIEWER = read('public/app/core/viewer.js');
const NAMES = ['normHex', 'acsCapList', 'acsCount', 'acsFit', 'acsList', 'buildObject', 'buildObjects'];
function page(room, baseY) {
  const boxes = [];
  const context = {...LIB, objKind: K.objKind, objMaterial: K.objMaterial, stallLines: K.stallLines, rampClimb: K.rampClimb, rampTop: K.rampTop,
    acsBuildDefect() {}, OBJ_UNKNOWN: [], ADMIN_ROLES: [], _pyRound: Math.round, resolveStairGeometry() { throw new Error('no U stair here'); },
    addBox(group, cx, cy, cz, ex, ey, ez, material, name, shadow, tint, rot) {
      const at = [];
      for (const x of [-1, 1]) for (const y of [-1, 1]) for (const z of [-1, 1]) at.push([x * ex / 2, y * ey / 2, z * ez / 2]);
      const box = {name, material, tint: tint || null, center: [cx, cy, cz], size: [ex, ey, ez], rot: rot || 0, at};
      boxes.push(box);
      return {geometry: {attributes: {position: {count: 8, getX: i => at[i][0], getY: i => at[i][1], getZ: i => at[i][2], setY(i, v) { at[i][1] = v; }}},
        computeVertexNormals() {}, computeBoundingBox() {}, computeBoundingSphere() {}}};
    }};
  const source = [take(VIEWER, 'const SCENE_LIMITS'), ...NAMES.map(name => take(VIEWER, 'function ' + name + '('))].join('\n');
  vm.runInNewContext(source + '\n({buildObjects})', context).buildObjects({}, JSON.parse(JSON.stringify(room)), 'F0', baseY);
  return boxes;
}
const boxes = (room, baseY) => python(`
import json, sys, acs_compiler as C
room, base = json.load(sys.stdin)
bld = C.Builder()
C.build_objects(bld, room, "F0", base)
out = []
for pos, nrm, uv, idx, mat, name in bld.parts:
    lo, hi = pos.min(axis=0), pos.max(axis=0)
    out.append([mat, name, [float(a + b) / 2 for a, b in zip(lo, hi)], [float(b - a) for a, b in zip(lo, hi)],
                sorted(set((round(float(p[0]), 3), round(float(p[1]), 3), round(float(p[2]), 3)) for p in pos))])
print(json.dumps(out))`, [room, baseY]);

const BUILDING = JSON.parse(read('tests/remediation/fixtures/viewer/office_basement.json'));
let drawn = 0;
for (const level of BUILDING.levels) for (const room of BUILDING.floors[level.template].rooms) {
  if (!room.objects) continue;
  const here = page(room, level.elevation), there = boxes(room, level.elevation);
  same(here.map(b => b.name), there.map(b => b[1]), room.name);
  here.forEach((b, i) => {
    const [material, name, center, size] = there[i];
    same(b.tint ? b.material + '@' + b.tint : b.material, material, name);
    if (b.rot === 0) same([b.center, b.size].map(v => v.map(x => +x.toFixed(3) + 0)), [center, size].map(v => v.map(x => +x.toFixed(3) + 0)), name);
    drawn++;
  });
}
ok(drawn === 85, 'the office\'s pieces were compared: ' + drawn);
{
  const room = id => BUILDING.floors.base.rooms.find(r => r.id === id) || BUILDING.floors.ground.rooms.find(r => r.id === id);
  const park = page(room('b_park'), -3.5), bays = park.filter(b => /parking/.test(b.name) && b.material === 'paint_zone');
  same(bays.length, 7 + 4, 'four bays in a row, and one wider');
  ok(bays.every(b => b.tint === LIB.STALL_PAINT && b.center[1] < -3.48 && b.size[1] === .02), 'their lines lie on the floor, never a block a car would stand on');
  const told = page({...room('b_park'), objects: [{kind: 'parking', x: 3, z: 3, w: 2.5, d: 5.5, color: '#ffffff'}]}, -3.5);
  ok(told.every(b => b.tint === '#ffffff'), 'a colour the plan states for its bays wins');
  const rows = page(room('prayer'), 0);
  ok(rows.length === 4 && rows.every(b => b.material === 'fabric' && b.center[1] === .01), 'prayer rows are carpet on the floor');
  const wash = page(room('wash'), 0);
  same(wash.filter(b => b.material === 'sanitary').length, 8, 'seats, WCs and basins are glazed, not wood');
  same(wash.filter(b => b.material === 'neutral').map(b => b.size), [[.9, 1.8, .5]], 'a locker is a grey block of its own size');
}
// A piece of no known noun is one block of its own size, standing on its floor.
{
  const named=[['worker_locker',.9,.5,1.8],['tv_unit',2,.45,.5],['car_lift',2.7,5.5,.2],['truck_dock',3,2,1.2],['وحدة تلفزيون',2,.45,.5]];
  const model={id:'r',rect:[0,0,30,20],objects:named.map(([kind,w,d,h],i)=>({kind,x:3+i*5,z:6,w,d,h}))};
  const blocks=named.map(([,w,d,h],i)=>['neutral',[3+i*5,h/2,6],[w,h,d]]);
  same(page(model,0).map(b=>[b.material,b.center.map(r4),b.size.map(r4)]),blocks,'in the page');
  same(boxes(model,0).map(b=>[b[0],b[2].map(r4),b[3].map(r4)]),blocks,'in the delivered file');
}

// 4. A ramp climbs from its own level to the one it states, the way it states, in both.
for (const [way, low] of [['N', b => b[2] === 9], ['S', b => b[2] === 3], ['E', b => b[0] === 3], ['W', b => b[0] === 7]]) {
  const model = {id: 'r', rect: [0, 0, 10, 12], objects: [{kind: 'car_ramp', x: 5, z: 6, w: 4, d: 6, h: 3.5, from: -3.5, to: 0, direction: way}]};
  const [slope] = page(model, -3.5), [[material, , , , corners]] = boxes(model, -3.5);
  const here = slope.at.map(([x, y, z]) => [r4(slope.center[0] + x), r4(slope.center[1] + y), r4(slope.center[2] + z)]);
  same([...new Set(here.map(String))].sort(), [...new Set(corners.map(c => String(c.map(r4))))].sort(), way + ': the same solid');
  same([slope.material, material], ['concrete_m', 'concrete_m'], 'a ramp is concrete');
  for (const c of corners) same(low(c) ? c[1] : [-3.5, 0].includes(c[1]), low(c) ? -3.5 : true, way + ': its foot is at the lower end');
}
{
  const flat = {id: 'r', rect: [0, 0, 10, 12], objects: [{kind: 'ramp', x: 5, z: 6, w: 4, d: 6, h: 3.5}]};
  same([page(flat, 0)[0].size[1], r4(boxes(flat, 0)[0][3][1])], [LIB.RAMP_MARK_M, LIB.RAMP_MARK_M], 'with no way up stated it is marked on the floor: none is invented');
}

// 5. A bench or a dock the plan puts at 0 stands at the wall, in both; one with no place stated, at the usual one.
{
  const model = {id: 'r', rect: [4, 6, 20, 12], stations: [{kind: 'pack', x: 0, z: 0, count: 2}, {kind: 'qc', z: 5}, {kind: 'desk', x: 0, z: 9, dir: 'z'}],
    docks: [{edge: 'S', offset: 0, count: 2}, {edge: 'E'}]};
  const seen = [], context = {STA_DEF: null, acsBuildDefect() {}, addBox: (g, x, y, z, w, h, d, m, name) => seen.push([name, ...[x, y, z, w, h, d].map(r4)])};
  vm.runInNewContext([...['SCENE_LIMITS', 'STA_DEF'].map(n => take(VIEWER, 'const ' + n)),
    ...['normHex', 'acsCapList', 'acsCount', 'acsPlace', 'acsList', 'normEdge', 'edgeGeom', 'openU', 'buildStations', 'dockOpenings', 'buildDocks'].map(n => take(VIEWER, 'function ' + n + '('))].join('\n')
    + '\nbuildStations({}, room, "F0", 0, {});buildDocks({}, room, "F0", 0, {});ways = dockOpenings(room);', Object.assign(context, {room: model, ways: null}));
  const [there, ways] = python(`
import json, sys, acs_compiler as C
room, out, bld = json.load(sys.stdin), [], C.Builder()
bld.add_box = lambda x, y, z, w, h, d, mat, name, *a: out.append([name] + [round(v, 4) + 0.0 for v in (x, y, z, w, h, d)])
C.build_stations(bld, room, "F0", 0); C.build_docks(bld, room, "F0", 0)
print(json.dumps([out, C.dock_openings(room)]))`, model);
  same(seen, there, 'the same benches and docks');
  same(JSON.parse(JSON.stringify(context.ways)), ways, 'and the wall is open for each dock');
  const counters = seen.filter(b => /\|st\d+_0$/.test(b[0])).map(b => [r4(b[1] - b[4] / 2), r4(b[3] - b[6] / 2)]);
  same(counters, [[4, 6], [4.6, 11], [4, 15]], 'where the plan puts them');
}

// 6. One owner: neither builder, the import nor the show keeps a list or a reading of its own.
for (const [path, copies] of [['public/app/core/viewer.js', /const OBJ_LIB\b|const OBJ_AR\b|const OBJ_MAT\b|function objKind|function _wordIn/],
  ['public/app/render/staging-plan.mjs', /GIVEN_DEFAULT/], ['acs_compiler.py', /^OBJ_(?:LIB|AR|MAT)\s*=/m], ['acs_agent_designer.py', /^LIBRARY_WORDS = \{|def _singular/m]])
  ok(!copies.test(read(path)), path + ' keeps no list of its own');
console.log('PASS object library: ' + checks + ' checks, ' + drawn + ' pieces drawn alike on the page and in the file');
