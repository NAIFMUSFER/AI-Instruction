// The visitor's first sample is a villa on its plot (owner 2026-12-11, IMG_1070: «ما يجذب المستخدم
// جاي بدون مواقف وأحواش وسور خارجي او مسبح او غيره»). This suite holds the plain parts, with no
// browser: the sample itself, the site reading the 3D and the plan share (core/site-plan.mjs), the
// plan's drawing of it, and the staging that must never put furniture on the water.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {villaSample, VILLA_SAMPLE_ID, VILLA_SAMPLE_NAME, sampleKind} from '../../public/app/core/villa-sample.mjs';
import {gradeTemplate, siteBandLayout, siteCounts, siteKind, siteLayout, siteNote} from '../../public/app/core/site-plan.mjs';
import {renderGuestFloorSVG} from '../../public/app/ui/guest-floor-plan.mjs';
import {stageSite} from '../../public/app/render/staging-plan.mjs';

let passed = 0;
const check = (name, fn) => { fn(); passed++; console.log('PASS', name); };
const inside = ([x, z], [rx, rz, rw, rd], pad = 0) => x > rx - pad && x < rx + rw + pad && z > rz - pad && z < rz + rd + pad;

const villa = villaSample();
const again = villaSample();

check('the sample is a one-storey villa on a 25 × 36 m plot, the same on every call', () => {
  assert.equal(JSON.stringify(villa), JSON.stringify(again));
  assert.notEqual(villa, again, 'each call returns its own copy');
  assert.equal(villa.meta.acs_sample.id, VILLA_SAMPLE_ID);
  assert.equal(villa.meta.acs_sample.source, 'synthetic_sample');
  assert.equal(villa.meta.name, VILLA_SAMPLE_NAME);
  assert.equal(sampleKind(villa), 'villa');
  assert.deepEqual([villa.site.w, villa.site.d], [25, 36]);
  assert.equal(villa.site.boundary_wall, true);
  assert.equal(villa.levels.length, 1);
  const rooms = villa.floors[villa.levels[0].template].rooms;
  assert.ok(rooms.length >= 20, 'a full villa, not a block');
  for (const r of rooms) {
    const [x, z, w, d] = r.rect;
    assert.ok(x >= 0 && z >= 0 && x + w <= 25 + 1e-9 && z + d <= 36 + 1e-9, `${r.id} lies on the plot`);
  }
});

check('every site feature is read as a kind the band draws; nothing is skipped', () => {
  for (const f of villa.site.features) assert.ok(siteKind(f), `${f.id} has a kind`);
  const layout = siteLayout(villa);
  assert.deepEqual(layout.skipped, []);
  assert.deepEqual(layout.drawn, {yard: 2, paving: 2, parking: 1, garden: 1, porch: 2, planter: 4, deck: 2, pool: 1, gate: 4});
});

check('the wall stands on the four edges, open exactly at the three gates and the driver\'s door on the street side', () => {
  const layout = siteLayout(villa);
  assert.equal(layout.gates.filter(g => !g.door).length, 3);
  for (const g of layout.gates) assert.equal(g.side, 'S', `${g.id} sits in the south wall`);
  const south = layout.wall.filter(w => w.side === 'S').sort((a, b) => a.a - b.a);
  for (const g of layout.gates) for (const w of south) assert.ok(w.b <= g.a + 1e-9 || w.a >= g.b - 1e-9, `${g.id} is an opening, not walled over`);
  const covered = south.reduce((n, w) => n + (w.b - w.a), 0) + layout.gates.reduce((n, g) => n + (g.b - g.a), 0);
  assert.ok(Math.abs(covered - 25) < 1e-6, 'wall pieces and gates close the south edge');
  for (const side of ['N', 'W', 'E']) assert.equal(layout.wall.filter(w => w.side === side).length, 1, `${side} wall is whole`);
  assert.ok(layout.piers.length >= 30);
});

check('the driver\'s room opens to the street, not into the yard (owner 2026-12-25, IMG_1182)', () => {
  const rooms = villa.floors.level_0.rooms, own = rooms.filter(r => /_driver/.test(r.id)), ids = new Set(own.map(r => r.id));
  const out = own.flatMap(r => r.doors.filter(d => !ids.has(d.to)).map(d => ({...d, rect: r.rect})));
  assert.deepEqual(out.map(d => [d.to, d.edge]), [['outside', 'S']], 'one way out, on the street side');
  const layout = siteLayout(villa), [gap] = layout.gates.filter(g => g.door), at = out[0].rect[0] + out[0].offset;
  assert.equal(gap.name, 'باب غرفة السائق');
  assert.ok(gap.a <= at - out[0].width / 2 && gap.b >= at + out[0].width / 2, 'the wall is open for the whole door');
  const beside = layout.wall.filter(w => w.side === 'S' && (Math.abs(w.b - gap.a) < .01 || Math.abs(w.a - gap.b) < .01));
  assert.ok(beside.length === 2 && beside.every(w => w.b - w.a >= .3), 'a solid return stands on both sides of it');
  // A gate with no room's door behind it keeps its leaf, and so does a wide one.
  const [cars] = villa.site.features.filter(f => f.id === 'gate_cars');
  assert.ok(!layout.gates.find(g => g.id === cars.id).door);
  const away = structuredClone(villa);
  away.floors.level_0.rooms.find(r => r.id === 'level_0_driver_way').doors.at(-1).edge = 'E';
  assert.ok(!siteLayout(away).gates.some(g => g.door));
});

check('the example as saved before that change is still known, byte for byte', () => {
  const before = JSON.stringify(villaSample(true));
  assert.equal(createHash('sha256').update(before).digest('hex').slice(0, 16), 'e0984af21ddb8d8c');
  assert.notEqual(before, JSON.stringify(villa));
});

check('the cars stand in the parking, side by side, facing the car gate', () => {
  const layout = siteLayout(villa);
  const parking = villa.site.features.find(f => f.id === 'parking').rect;
  assert.equal(layout.cars.length, 2);
  for (const c of layout.cars) {
    assert.equal(c.along, 'z', 'nose to the south wall, where the gate is');
    assert.ok(inside([c.x, c.z], parking));
    assert.ok(c.z + c.len / 2 <= parking[1] + parking[3] + 1e-9 && c.z - c.len / 2 >= parking[1] - 1e-9);
  }
  assert.ok(Math.abs(layout.cars[0].x - layout.cars[1].x) >= 1.9, 'two stalls, not one on the other');
  // Final audit 2026-12-11 (AE-13): two stalls of at least 2.5 × 5 m, under the car gate.
  // Each stall has its own rectangle since the night audit 2026-12-23 (A): the review measures them.
  const {stalls, bays} = villa.site.features.find(f => f.id === 'parking');
  assert.equal(stalls.length, 2); assert.equal(bays, 2);
  for (const [x, z, w, d] of stalls) {
    assert.ok(w >= 2.5 && d >= 5, 'a real stall, not ' + w + ' × ' + d + ' m');
    assert.ok(x >= parking[0] && z >= parking[1] && x + w <= parking[0] + parking[2] + 1e-9 && z + d <= parking[1] + parking[3] + 1e-9);
  }
  const gate = villa.site.features.find(f => f.id === 'gate_cars').rect;
  assert.ok(parking[0] >= gate[0] && parking[0] + parking[2] <= gate[0] + gate[2], 'the stalls open onto the car gate');
});

check('a guest in the hall or the men\'s majlis sees no family room (final audit 2026-12-11, AE-3)', () => {
  const rooms = villa.floors.level_0.rooms, byId = Object.fromEntries(rooms.map(r => [r.id.replace('level_0_', ''), r]));
  const guest = new Set(['hall', 'majlis_s', 'sitting', 'wash_se', 'wc_se']);
  // Every way out of the guest rooms to another room, other than the street, is a door that closes.
  for (const g of guest) for (const d of byId[g].doors) {
    const to = d.to.replace('level_0_', '');
    if (to === 'outside' || guest.has(to)) continue;
    assert.notEqual(d.type, 'opening', `${d.id} to ${to} closes with a door`);
  }
  // The men's majlis takes the court's light above eye height.
  const court = byId.courtyard.rect, majlis = byId.majlis_s;
  for (const w of majlis.windows.filter(w => w.edge === 'N')) {
    assert.ok(Math.abs(majlis.rect[1] - (court[1] + court[3])) < 1e-6, 'this north window looks onto the court');
    assert.ok(w.sill >= 1.8, `${w.id} is a high band: sill ${w.sill} m`);
  }
  // The women's majlis meets the family hall through a door, not a wall-wide opening.
  const link = byId.majlis_nw.doors.find(d => d.to === 'level_0_family');
  assert.ok(link && link.type !== 'opening' && link.width <= 2, JSON.stringify(link));
});

check('the pool lies in the open court: it sits on the court floor, not the ground', () => {
  const layout = siteLayout(villa);
  assert.equal(layout.pools.length, 1);
  assert.equal(layout.pools[0].floor, true);
  const counts = siteCounts(layout);
  assert.equal(counts.wall, 8, 'the corner beside the side gate stands'); assert.equal(counts.gates, 3); assert.equal(counts.pools, 1); assert.equal(counts.cars, 2);
  assert.match(siteNote(counts), /للتوضيح فقط/);
  assert.equal(siteNote(siteCounts(siteBandLayout({w: 20, d: 25}))), '', 'a bare plot draws nothing and says nothing');
});

check('the storey at grade is the level nearest 0 that is not a roof', () => {
  assert.equal(gradeTemplate(villa), 'level_0');
  assert.equal(gradeTemplate({levels: [{template: 'roof', kind: 'roof', elevation: 0}, {template: 'g', elevation: .3}, {template: 'up', elevation: 3.5}]}), 'g');
  assert.equal(gradeTemplate({}), 'level_0');
});

check('staging never puts furniture on the water', () => {
  const pool = villa.site.features.find(f => f.id === 'pool').rect;
  const items = stageSite(villa.site.features);
  assert.ok(items.some(i => i.kind === 'lounger'), 'the court deck has its loungers');
  for (const item of items.filter(i => i.kind !== 'pool_ladder')) assert.ok(!inside([item.x, item.z], pool, .2), `${item.kind} at ${item.x},${item.z} stands off the water`);
  const ladder = items.find(i => i.kind === 'pool_ladder');
  assert.ok(ladder && inside([ladder.x, ladder.z], pool, .1), 'the steps go into the water at its edge');
  const raised = items.filter(i => i.y === .45);
  assert.ok(raised.length, 'the raised seating carries its pieces at its own height');
});

// The plan: a packet as the projection gives it, one rectangle per room, no walls needed here.
const level = villa.levels[0];
const rooms = villa.floors[level.template].rooms;
const packet = {level_index: level.index, walls: [], openings: [], spaces: rooms.map(r => ({
  id: `${r.id}@0`, space_id: r.id, name: r.id, x: r.rect[0], z: r.rect[1], w: r.rect[2], d: r.rect[3], area_m2: r.rect[2] * r.rect[3], boundary_basis: 'rectangle_edges'}))};

check('the plan at grade takes in the plot, its wall, gates, pool, parking and gardens', () => {
  const before = JSON.stringify(villa);
  const svg = renderGuestFloorSVG(packet, villa);
  assert.equal(JSON.stringify(villa), before, 'drawing changes nothing in the model');
  for (const token of ['data-plot-width-m="25"', 'data-plot-depth-m="36"', 'data-layout="site"', 'data-layout="site-floor"',
    'data-site-kind="pool" data-site-id="pool" data-width-m="9" data-depth-m="5.7"', 'الأرض 25 م', 'الأرض 36 م', 'موقفان',
    'القياس العام: حدود الأرض', 'السيارات والأشجار في المخطط للتوضيح فقط.', 'والمتقطع البني في السور بوابة']) assert.ok(svg.includes(token), token);
  const count = kind => (svg.match(new RegExp(`data-site-kind="${kind}"`, 'g')) || []).length;
  assert.equal(count('boundary_wall'), 8); assert.equal(count('gate'), 3); assert.equal(count('street_door'), 1); assert.equal(count('car'), 2); assert.equal(count('pool'), 1);
  assert.match(svg, /الأرض 25 × 36 م · سور و3 بوابات · مسبح 9 × 5\.7 م · موقفان/);
  // the building keeps its own measure; the pool on the court floor is drawn over the court's fill
  assert.match(svg, /data-width-m="23" data-depth-m="35.4"/);
  assert.ok(svg.indexOf('data-layout="site-floor"') > svg.indexOf('data-room-key="courtyard@0"'), 'pool above the court');
  assert.ok(svg.indexOf('data-layout="site"') < svg.indexOf('data-room-key='), 'yards under the rooms');
});

check('what the design puts on the land and the drawing leaves out is named under the plan', () => {
  assert.ok(!renderGuestFloorSVG(packet, villa).includes('لم يُرسم من الموقع'), 'the sample is drawn whole');
  const more = names => renderGuestFloorSVG(packet, {...villa, site: {...villa.site,
    features: [...villa.site.features, ...names.map(name => ({kind: 'fountain', name, rect: [1, 1, 2, 2]}))]}});
  assert.ok(more(['غرفة كهرباء', 'بيت شعر']).includes('لم يُرسم من الموقع: «غرفة كهرباء» و«بيت شعر».'));
  assert.ok(more(['غرفة كهرباء', 'بيت شعر', '', 'كشك', 'كشك ثان']).includes('لم يُرسم من الموقع: «غرفة كهرباء» و«بيت شعر» وعنصر بلا اسم وعنصران آخران.'));
  // A long name is cut between two words and a name in English is said as it was written: neither is «بلا اسم».
  assert.ok(more(['نافورة المدخل الرئيسي للموظفين والزوار', 'Main <fountain>']).includes('لم يُرسم من الموقع: «نافورة المدخل الرئيسي…» و«Main &lt;fountain&gt;».'));
});

check('a roof, an upper storey, or a plot with nothing on it draws no site', () => {
  const twoStorey = {...villa, levels: [...villa.levels, {id: 'L1', name: 'الأول', index: 1, template: 'level_1', elevation: 3.6}],
    floors: {...villa.floors, level_1: {rooms: rooms.slice(0, 3)}}};
  const upper = renderGuestFloorSVG({...packet, level_index: 1, spaces: packet.spaces.slice(0, 3)}, twoStorey);
  assert.ok(!upper.includes('data-site-kind') && !upper.includes('data-plot-width-m'));
  const roofed = {...villa, levels: [{...villa.levels[0], kind: 'roof', index: 5}, {...villa.levels[0]}]};
  const roof = renderGuestFloorSVG({...packet, level_index: 5}, roofed);
  assert.ok(!roof.includes('data-site-kind'));
  const bare = {...villa, site: {w: 25, d: 36}};
  const plain = renderGuestFloorSVG(packet, bare);
  assert.ok(!plain.includes('data-site-kind') && !plain.includes('حدود الأرض'));
  const open = {...villa, site: {...villa.site, boundary_wall: false}};
  const noWall = renderGuestFloorSVG(packet, open);
  assert.ok(noWall.includes('data-site-kind="plot_edge"') && !noWall.includes('data-site-kind="boundary_wall"'), 'no wall stated, the plot edge is dashed');
});

check('a saved truck court uses its role and a long staff parking row respects the available depth', () => {
  const layout = siteBandLayout({w: 60, d: 80, features: [
    {role: 'paving', rect: [10, 0, 40, 16.5]}, {role: 'gate', rect: [50, 0, 10, .3]},
    {role: 'parking', rect: [.5, 1.5, 5.5, 15], stalls: 6},
  ]});
  assert.deepEqual(layout.drawn, {paving: 1, parking: 1, gate: 1});
  assert.equal(layout.cars.length, 6);
  assert.ok(layout.cars.every(c => c.along === 'x'));
  assert.deepEqual(layout.wall, [], 'a gate alone never implies a physical boundary wall');
});

check('a single measured parking stall stays one in the plan and in 3D', () => {
  const layout = siteBandLayout({w: 24, d: 28, features: [
    {kind: 'parking', rect: [.5, 0, 2.75, 5.5], bays: 1},
    {kind: 'parking', rect: [18.5, 10, 5.5, 2.75], bays: 1},
  ]});
  assert.deepEqual(layout.surfaces.map(f => f.stalls), [1, 1]);
  assert.deepEqual(layout.cars.map(c => [c.along, c.x, c.z]), [['z', 1.875, 2.75], ['x', 21.25, 11.375]]);
});

check('explicit parking bays take precedence over an inferred car orientation', () => {
  const layout = siteBandLayout({w: 20, d: 25, features: [
    {kind: 'parking', rect: [14.5, 11, 5.5, 5], stalls: [[14.5, 11, 5.5, 2.5], [14.5, 13.5, 5.5, 2.5]]},
  ]});
  assert.deepEqual(layout.cars.map(c => [c.along, c.x, c.z]), [['x', 17.25, 12.25], ['x', 17.25, 14.75]]);
});

check('east gates declared by the designer interrupt the wall at their true spans',()=>{
  const layout=siteBandLayout({w:25,d:20,boundary_wall_h:2.4,features:[
    {kind:'gate',edge:'E',x:8.5,width:1.5},{kind:'gate',edge:'E',span:[10.75,12.25]},
    {kind:'gate',edge:'E',offset:16.65,width_m:5.5},{kind:'gate',edge:'W',x:-2,width:1}]});
  assert.equal(layout.wallHeight,2.4);
  assert.equal(layout.gates.length,3);
  assert.deepEqual(layout.wall.filter(s=>s.side==='E').map(s=>[+s.a.toFixed(2),+s.b.toFixed(2)]),
    [[0,7.75],[9.25,10.75],[12.25,13.9],[19.4,20]]);
});
console.log(`VILLA SAMPLE SITE: ${passed} passed, 0 failed`);
