// The building in words (public/app/ui/building-text.mjs, «وصف المبنى نصًّا»): the same storeys,
// names and sizes as the visitor's own plan and the 3D room's card, for every kind of building.
// Audit page_ui1#0: the page drew the first storey of the list alone and called a basement «الدور
// الأرضي». Audit page_ui1#1: it measured on the wall centrelines what the plan gives clear.
//   node tests/remediation/test_building_text.mjs
import assert from 'node:assert/strict';
import {buildingText, showBuildingText} from '../../public/app/ui/building-text.mjs';
import {guestPlanChoices, guestRoomFacts} from '../../public/app/ui/guest-floor-plan.mjs';
import {apartmentFromBrief} from '../../public/app/core/local-apartment.mjs';
import {villaSample} from '../../public/app/core/villa-sample.mjs';
import {roomCardLines, roomFacts} from '../../public/app/core/room-dimensions.mjs';
import {withDefaultRoof} from '../../public/app/core/roof.mjs';
import {warehouseFromText, warehouseModel} from '../../public/app/core/viewer.js';
import {compileArchitecture, projectArchitecturalLevel} from '../../public/app/core/disciplines.js';
import {ACS_TRUST} from '../../public/app/trust/core.js';

let passed = 0;
const check = (name, run) => { run(); passed++; console.log('PASS ' + name); };
const plansOf = model => {
  const architecture = compileArchitecture(model, 'bld_0', null, 0);
  return index => projectArchitecturalLevel(architecture, index);
};
const metres = value => new Intl.NumberFormat('ar-SA-u-nu-latn', {maximumFractionDigits: 2}).format(value);

/* Every room of a building, in the words, on its plan and on its card. Returns how many were compared. */
function same(name, model) {
  const said = buildingText(model), packet = plansOf(model), acs = {exportModel: () => model, floorPlan2D: packet};
  let rooms = 0;
  assert.equal(said.levels.length, model.levels.length, name + ': every storey is described');
  for (const level of model.levels) {
    const spoken = said.levels.find(item => item.index === level.index);
    if (level.kind === 'roof' && level.auto === true) {
      assert.equal(spoken.rooms.length, 1, name + ': the added roof is one place, not its pieces');
      continue;
    }
    const drawn = guestPlanChoices(packet(level.index), model);
    for (const room of model.floors[level.template].rooms) {
      const space = drawn.spaces.find(item => String(item.name) === String(room.id));
      const row = spoken.rooms.find(item => item.id === room.id), where = name + ' · ' + room.id;
      assert.ok(row && space, where + ': on the plan and in the words');
      assert.equal(row.name, space.displayName, where + ': one name');
      const [w, d] = [space.clearW ?? space.w, space.clearD ?? space.d];
      assert.deepEqual([metres(row.w), metres(row.d)], [metres(w), metres(d)], where + ': the size on the plan');
      assert.equal(metres(row.area), metres(space.shapeArea ?? w * d), where + ': the area on the plan');
      const card = guestRoomFacts(acs, level.index, room.id);
      assert.equal(card.size, `${metres(row.w)} × ${metres(row.d)} م`, where + ': the size on the card');
      assert.equal(card.area, `${metres(row.area)} م²`, where + ': the area on the card');
      assert.equal(card.floor, spoken.name, where + ': the storey on the card');
      rooms++;
    }
  }
  return rooms;
}

/* Three storeys, a basement among them, and rooms of every sort. */
const model = {floor_height: 3.4, wall_h: 3.2, site: {w: 18, d: 24}, wall_t: .2,
  levels: [{index: 1, template: 'first'}, {index: -1, template: 'under'}, {index: 0, name: 'الأرضي', template: 'ground'}],
  floors: {
    under: {rooms: [{id: 'store', name: 'مخزن القبو', rect: [2, 2, 6, 5], doors: [{}], windows: [{}, {}], points: [{}]}]},
    ground: {rooms: [
      {id: 'majlis', name: 'المجلس', rect: [2, 2, 5.95, 5.7]},
      {id: 'hall', role: 'living', rect: [7.95, 2, 6, 5.7], chamfers: [{id: 'c', corner: 'NE', size: 1.5}]}]},
    first: {rooms: [{id: 'bed', name: 'غرفة نوم', rect: [2, 2, 4, 4]}]}}};

check('an apartment draft: every room of every storey, once and at one size', () => {
  const [draft] = withDefaultRoof(apartmentFromBrief('عمارة سكنية 20 × 25 م على أرض 30 × 34 م، 3 أدوار، شقتان في كل دور'));
  assert.ok(same('apartments', draft) > 40);
  const names = buildingText(draft).levels.map(level => level.name);
  assert.deepEqual(names.slice(0, 3), ['الدور الأرضي', 'الدور الأول', 'الدور الثاني']);
  // Two flats a storey hold rooms of one name: the words tell them apart by the flat, as the plan does.
  const flats = new Set(buildingText(draft).levels[1].rooms.map(room => room.unit).filter(Boolean));
  assert.equal(flats.size, 2);
  const land = buildingText(draft).land;
  assert.deepEqual([land.w, land.d], [draft.site.w, draft.site.d]);
});
check('the example villa and the example warehouse', () => {
  assert.ok(same('villa', villaSample()) > 15);
  assert.ok(same('warehouse', warehouseModel(60, 40)) > 10);
});
check('a basement, the ground floor and an unnamed storey: each under its own name, from the bottom up', () => {
  assert.equal(same('basement', model), 4);
  const said = buildingText(model);
  assert.deepEqual(said.levels.map(level => level.name), ['القبو', 'الدور الأرضي', 'الدور الأول']);
  const store = said.levels[0].rooms[0];
  assert.deepEqual([store.w, store.d, store.area].map(metres), ['5.8', '4.8', '27.84']);
  assert.deepEqual([store.name, store.doors, store.windows, store.points], ['مخزن القبو', 1, 2, 1]);
  assert.deepEqual(said.issues, []);
});
check('the owner’s room: 5.95 × 5.7 on the centrelines is said as 5.75 × 5.5, clear', () => {
  const [majlis] = buildingText(model).levels[1].rooms;
  assert.deepEqual([majlis.w, majlis.d].map(v => +v.toFixed(3)), [5.75, 5.5]);
});
check('a room with a cut corner has one area everywhere, and its card says what the size is', () => {
  const rooms = model.floors.ground.rooms, facts = roomFacts(rooms[1], rooms, model), [w, d] = facts.clear;
  assert.ok(facts.outline < w * d - 1, 'the corner is taken off the area');
  assert.equal(buildingText(model).levels[1].rooms[1].area, facts.outline);
  assert.deepEqual(facts.lines, roomCardLines(facts.w, facts.d, facts.clear, facts.outline));
  assert.match(facts.lines.basis, /شكل الجدار/);
  assert.equal(facts.lines.area, metres(facts.outline) + ' م²');
  assert.equal(roomFacts({id: 'x'}, [], model), null, 'a room without a rectangle has no size');
});
check('a size the design does not give is said to be missing, with the room and the storey', () => {
  const bare = {levels: [{index: 0, template: 'g'}], floors: {g: {rooms: [{id: 'r', name: 'مخزن'}, {id: 'q', name: 'مكتب', rect: [0, 0, 0, 4]}]}}};
  const before = JSON.stringify(bare), said = buildingText(bare);
  assert.deepEqual(said.levels[0].rooms.map(room => [room.w, room.d, room.area]), [[null, null, null], [null, null, null]]);
  assert.deepEqual(said.land, {w: null, d: null}, 'nor does the land get one');
  assert.deepEqual(buildingText({...model, site: {w: 18, d: 0}}).land, {w: 18, d: null});
  assert.deepEqual(said.issues.map(issue => issue.ar), ['مقاس «مخزن» في الدور الأرضي غير محدد في هذا التصميم.',
    'مقاس «مكتب» في الدور الأرضي غير محدد في هذا التصميم.']);
  assert.equal(JSON.stringify(bare), before, 'the model is not touched');
  assert.equal(buildingText(null).empty, true);
  assert.deepEqual(buildingText({}).issues.map(issue => issue.severity), ['ERROR']);
});
check('the land is said only where it was given (checker, 27 December): not the ground a building was drawn on', () => {
  const words = drawn => { const host = {innerHTML: '', querySelectorAll: () => []}; showBuildingText(host, drawn, plansOf(drawn)); return host.innerHTML.match(/id="acsA11yLand">([^<]+)</)[1]; };
  const unknown = 'مقاس الأرض غير محدد في هذا التصميم.';
  const flats = text => apartmentFromBrief(text), store = (text, form) => warehouseFromText(text, 30, 25, {form}).building;
  const alone = flats('عمارة سكنية 3 أدوار، شقتان في كل دور، المبنى 24 × 28 م');
  assert.ok(alone.site.w > 0 && alone.meta.acs_apartment.plot_given !== true);
  assert.equal(words(alone), unknown);
  assert.equal(words(flats('عمارة سكنية 20 × 25 م على أرض 30 × 34 م، 3 أدوار، شقتان في كل دور')), 'الأرض: العرض 30 م، والعمق 34 م.');
  assert.equal(words(store('مستودع، المبنى 30×50 م، فيه استلام وتخزين بالتات وشحن', {})), unknown);
  assert.equal(words(store('مستودع على أرض 80×50 فيه استلام وتخزين بالتات وشحن', {})), 'الأرض: العرض 80 م، والعمق 50 م.');
  assert.equal(words(store('مستودع فيه استلام وتخزين بالتات وشحن', {plotWidth: '80', plotDepth: '50'})), 'الأرض: العرض 80 م، والعمق 50 م.');
  // An opened file: its own land or the one typed; else the page put the plan on a lot of its own.
  const opened = meta => words({...model, meta});
  assert.equal(opened({acs_land: 'given', acs_dxf_import: {}}), 'الأرض: العرض 18 م، والعمق 24 م.');
  assert.equal(opened({acs_land: 'assumed', acs_dxf_import: {}}), unknown);
  assert.equal(opened({acs_dxf_import: {}}), unknown, 'one opened before this was recorded');
  assert.equal(words(model), 'الأرض: العرض 18 م، والعمق 24 م.');
  assert.match(words(villaSample()), /العرض 25 م، والعمق 36 م/);
  assert.match(words(warehouseModel(60, 40)), /العرض 60 م، والعمق 40 م/);
});
check('the page draws every storey with the visitor’s own plan, each under its name', () => {
  const host = {innerHTML: '', querySelectorAll: () => []}, asked = [];
  const packet = plansOf(model);
  showBuildingText(host, model, index => { asked.push(index); return packet(index); });
  assert.deepEqual(asked, [-1, 0, 1]);
  const plans = [...host.innerHTML.matchAll(/<figcaption id="([^"]+)">([^<]+)<\/figcaption><div class="acs-a11y-plan"><svg[^>]*data-level-index="(-?\d+)"/g)];
  assert.deepEqual(plans.map(([, id, name, index]) => [id, name, index]), [['acsA11yPlan-1', 'القبو', '-1'],
    ['acsA11yPlan0', 'الدور الأرضي', '0'], ['acsA11yPlan1', 'الدور الأول', '1']]);
  assert.equal((host.innerHTML.match(/<table/g) || []).length, 1, 'one table: the rooms are not listed twice');
});
check('one owner: the page’s core no longer measures or draws rooms of its own', () => {
  assert.equal(ACS_TRUST.accessibility, undefined);
});
console.log(`BUILDING TEXT: ${passed} passed, 0 failed`);
