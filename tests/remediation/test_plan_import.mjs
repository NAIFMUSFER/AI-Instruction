// The visitor's DXF reader (public/app/core/plan-import.mjs) on drawings like the ones people
// upload: a plot with a fence, gates, a pool inside a yard, a play court, and two storeys laid
// side by side. Live upload test, 2026-12-11: pools and parking were drawn as rooms with
// doors, the upper storey was dropped, and the fence was lost. No browser.
import assert from 'node:assert/strict';
import { doorsSaid, readDxfPlan, dxfNotes, storeysAr, storeyRank, tooLarge, unitSaid, SIGNED_IN_PATH } from '../../public/app/core/plan-import.mjs';

// A tiny DXF writer: closed LWPOLYLINE rectangles and outlines (a corner's third number is its
// bulge), TEXT, ARC, DIMENSION. Written in metres, `k` drawing units a metre, turned by `turn`.
function dxf(items, { units = 6, k = 1, turn = 0 } = {}) {
  const out = ['0', 'SECTION', '2', 'HEADER', ...(units === null ? [] : ['9', '$INSUNITS', '70', String(units)]), '0', 'ENDSEC', '0', 'SECTION', '2', 'ENTITIES'];
  const cs = Math.cos(turn * Math.PI / 180), sn = Math.sin(turn * Math.PI / 180), at = ([x, y]) => [String((x * cs - y * sn) * k), String((x * sn + y * cs) * k)];
  for (const it of items) {
    if (k !== 1 || turn || it.poly || it.dim) {
      const put = (cx, cy, p) => { const [x, y] = at(p); out.push(cx, x, cy, y); };
      if (it.rect) it.poly = [[it.rect[0], it.rect[1]], [it.rect[2], it.rect[1]], [it.rect[2], it.rect[3]], [it.rect[0], it.rect[3]]];
      if (it.poly) { out.push('0', 'LWPOLYLINE', '8', it.layer || 'ROOMS', '90', String(it.poly.length), '70', '1'); for (const p of it.poly) { put('10', '20', p); if (p[2]) out.push('42', String(p[2])); } }
      else if (it.text) { out.push('0', 'TEXT', '8', 'TEXT'); put('10', '20', it.at); out.push('40', '0.25', '1', it.text); }
      else if (it.arc) { const [cx, cy, r, a0, a1] = it.arc; out.push('0', 'ARC', '8', 'DOORS'); put('10', '20', [cx, cy]); out.push('40', String(r * k), '50', String(a0 + turn), '51', String(a1 + turn)); }
      else { out.push('0', 'DIMENSION', '8', 'DIM', '70', '1'); put('13', '23', it.dim[0]); put('14', '24', it.dim[1]); out.push('1', it.dim[2]); }
      continue;
    }
    if (it.rect) {
      const [x0, y0, x1, y1] = it.rect;
      out.push('0', 'LWPOLYLINE', '8', it.layer || 'ROOMS', '90', '4', '70', '1');
      for (const [x, y] of [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]) out.push('10', String(x), '20', String(y));
    } else if (it.text) {
      out.push('0', 'TEXT', '8', it.layer || 'TEXT', '10', String(it.at[0]), '20', String(it.at[1]), '40', '0.25', '1', it.text);
    } else if (it.arc) {
      const [cx, cy, r, a0, a1] = it.arc;
      out.push('0', 'ARC', '8', 'DOORS', '10', String(cx), '20', String(cy), '40', String(r), '50', String(a0), '51', String(a1));
    }
  }
  out.push('0', 'ENDSEC', '0', 'EOF');
  return out.join('\n') + '\n';
}
const room = (name, x0, y0, x1, y1, layer) => [{ rect: [x0, y0, x1, y1], layer }, { text: name, at: [(x0 + x1) / 2, (y0 + y1) / 2] }];
const T = 0.2;   // fence thickness

// Plot 20 × 20 named on the room layer; fence pieces along its edges with two gaps; the house
// in the middle; a pool whose yard's label falls inside the pool; a play court; a carport.
// The upper storey is drawn 30 m to the east with its own title.
const ground = [
  ...room('مجلس', 4, 8, 9, 13), ...room('مدخل', 9, 8, 12, 13), ...room('درج', 12, 8, 14.5, 13), ...room('مطبخ', 14.5, 8, 18, 13),
];
const upper = [
  ...room('غرفة نوم', 34, 8, 39, 13), ...room('ممر', 39, 8, 42, 13), ...room('درج', 42, 8, 44.5, 13), ...room('منور', 44.5, 11, 46.5, 13),
  ...room('غرفة نوم 2', 44.5, 8, 48, 11),
  { text: 'الدور الأول', at: [41, 6.8] },
];
const site = [
  { rect: [0, 0, 20, 20] }, { text: 'حدود الأرض', at: [17, 19.4] },
  { rect: [2, 14, 12, 19.5], layer: 'ROOMS' }, { text: 'حوش خلفي', at: [7, 16.6] },        // the yard's label lies in the pool
  { rect: [4, 15.5, 10, 18] }, { text: 'مسبح', at: [7, 16.8] },
  ...room('ملعب', 13, 14, 19.5, 19.5), ...room('مظلة سيارات', 1, 1, 6, 6), ...room('سطح المسبح', 14.5, 2, 19, 6),
  // fence: south edge with a car gate 7..11 and a door gate 12..13; the other edges whole
  { rect: [0, 0, 7, T] }, { rect: [11, 0, 12, T] }, { rect: [13, 0, 20, T] },
  { rect: [0, 20 - T, 20, 20] }, { rect: [0, 0, T, 20] }, { rect: [20 - T, 0, 20, 20] },
  { rect: [7, -0.1, 11, 0.35], layer: 'DOORS' }, { text: 'بوابة سيارات', at: [9, -0.8] },
  { rect: [12, -0.1, 13, 0.35], layer: 'DOORS' }, { text: 'بوابة', at: [12.5, -0.8] },
];
// A door swing on the wall between مجلس and مدخل (x = 9), hinge at y 9, leaf into the مجلس.
const arcs = [{ arc: [9, 9, 0.9, 90, 180] }];
const read = readDxfPlan(dxf([...ground, ...upper, ...site, ...arcs]));

// Two storeys, the upper laid on the ground by its stair.
assert.equal(read.storeys.length, 2, 'both storeys are read');
assert.deepEqual(read.storeys.map((s) => s.name), ['الأرضي', 'الأول']);
assert.equal(read.alignedBy, 'stair');
const stairOf = (s) => s.rooms.find((r) => r.name === 'درج').rect;
assert.deepEqual(stairOf(read.storeys[1]), stairOf(read.storeys[0]), 'the stairs stand on one another');
assert.deepEqual(stairOf(read.storeys[0]), [12, 7, 2.5, 5], 'plan coordinates start at the plot corner');
// The light well gets no door; the upper storey gets no assumed entrance.
assert.deepEqual(read.storeys[1].rooms.find((r) => r.name === 'منور').doors, []);
assert.equal(read.storeys[1].said.entrance, null);
assert.ok(read.doorsRead >= 1, 'the drawn door swing is read');
// Site things are not rooms.
const names = read.storeys.flatMap((s) => s.rooms.map((r) => r.name));
for (const n of ['مسبح', 'حوش خلفي', 'ملعب', 'مظلة سيارات', 'حدود الأرض', 'سطح المسبح']) assert.ok(!names.includes(n), n + ' is not a room');
// The site: plot size, wall, features by kind, the yard keeps its own outline.
assert.equal(read.site.w, 20); assert.equal(read.site.d, 20);
assert.equal(read.site.boundary_wall, true, 'fence pieces along the plot edge are a boundary wall');
const f = (n) => read.site.features.find((x) => x.name === n);
assert.equal(f('مسبح').kind, 'pool'); assert.deepEqual(f('مسبح').rect, [4, 2, 6, 2.5]);
assert.equal(f('حوش خلفي').kind, 'yard'); assert.deepEqual(f('حوش خلفي').rect, [2, 0.5, 10, 5.5]);
assert.equal(f('مظلة سيارات').kind, 'parking');
assert.equal(f('سطح المسبح').kind, 'deck');
assert.equal(f('ملعب').kind, 'other');
const gates = read.site.features.filter((x) => x.kind === 'gate');
assert.deepEqual(gates.map((g) => g.name).sort(), ['بوابة', 'بوابة سيارات'], 'each gate once, by its label, no fence piece');
assert.ok(gates.every((g) => g.rect[1] + g.rect[3] <= 20.001), 'gates stay on the plot');
// What the page says.
const notes = dxfNotes(read);
assert.match(notes[0], /قرأنا من الملف دورين \(الأرضي، الأول\)/);
assert.ok(notes.some((n) => n.includes('«مسبح»') && n.endsWith('والسور.')));
assert.ok(notes.some((n) => n.startsWith('لم نرسم «ملعب»')));
// Beside the drawing: the storeys and what was not drawn; the list of what was drawn stays in the info line.
const told = dxfNotes(read, { drawn: false });
assert.ok(!told.some((n) => n.startsWith('رسمنا من الموقع')));
assert.ok(told.some((n) => n.startsWith('لم نرسم «ملعب»')) && told.some((n) => n.startsWith('قرأنا من الملف دورين')));

// A second drawing with rooms but no stair or lift of the same size is said, not stacked.
const odd = readDxfPlan(dxf([...ground, ...room('غرفة', 40, 8, 45, 13), ...room('حمام', 45, 8, 47, 13)]));
assert.equal(odd.storeys.length, 1);
assert.equal(odd.unread, 1);
assert.ok(dxfNotes(odd).some((n) => n.startsWith('في الملف جزء آخر') && n.includes(SIGNED_IN_PATH)));
// No plot: a metre around the rooms, as before.
assert.equal(odd.site, null);
assert.deepEqual(odd.rooms.find((r) => r.name === 'مجلس').rect, [1, 1, 5, 5]);

// Walls only: a plain Arabic refusal that names the rooms and the signed-in path.
const walls = dxf([{ text: 'مجلس', at: [2, 2] }, { text: 'مطبخ', at: [6, 2] }]);
assert.throws(() => readDxfPlan(walls), (e) => /وجدنا في الملف أسماء غرف \(مجلس، مطبخ\)/.test(e.message) && e.message.includes(SIGNED_IN_PATH));

/* ---- The unit (audit 2026-12-25): a wrong header is not believed, and the page says so ---- */
const house = () => [
  ...room('مجلس', 0, 0, 5, 5), ...room('مدخل', 5, 0, 8, 5), ...room('مطبخ', 8, 0, 12, 5), ...room('غرفة نوم', 0, 5, 6, 9), ...room('حمام', 6, 5, 12, 9),
  { arc: [5, 1, 0.9, 90, 180] }, { arc: [8, 1, 0.9, 0, 90] }, { arc: [1, 5, 0.9, 0, 90] }, { arc: [7, 5, 0.9, 0, 90] },
];
const sizes = (r) => r.rooms.map((x) => x.name + ' ' + x.rect.slice(2).map((v) => +v.toFixed(3)).join('×')).sort();
const right = readDxfPlan(dxf(house()));
assert.deepEqual([right.measure.code, right.measure.source, right.trueScale], ['m', 'file', true]);
assert.deepEqual(unitSaid(right), { line: 'بالأبعاد الفعلية للملف، 12 × 9 م', note: '' });
for (const [why, options, code, source, said] of [
  ['centimetres declared as inches', { units: 1, k: 100 }, 'cm', 'doors', /يذكر أن وحدته البوصة، لكن عرض الأبواب المرسومة فيه يصبح بها 2\.3 م؛ قرأناه بالسنتيمتر، فمقاس المخطط 12 × 9 م/],
  ['millimetres declared as centimetres', { units: 5, k: 1000 }, 'mm', 'doors', /يذكر أن وحدته السنتيمتر، لكن عرض الأبواب المرسومة فيه يصبح بها 9 م؛ قرأناه بالمليمتر/],
  ['metres declared as millimetres', { units: 4 }, 'm', 'assumed', /يذكر أن وحدته المليمتر، لكن المقاس بها لا يناسب مبنى؛ افترضنا أنها المتر/],
  ['millimetres declared as metres: ten kilometres wide', { units: 6, k: 1000 }, 'mm', 'assumed', /يذكر أن وحدته المتر، لكن المقاس بها لا يناسب مبنى/],
  ['no unit, a building of centimetres', { units: null, k: 100 }, 'cm', 'assumed', /لا يذكر وحدة الرسم؛ افترضنا أنها السنتيمتر، فمقاس المخطط 12 × 9 م/],
]) {
  const r = readDxfPlan(dxf(house(), options)), words = unitSaid(r);
  assert.deepEqual([r.measure.code, r.measure.source], [code, source], why);
  assert.deepEqual(sizes(r), sizes(right), why + ': the rooms at their own size');
  // The way on when the page is wrong: the unit set right in the file, or the account where the file is right and the
  // doors are not. The account has no unit to pick for a file that states one (checker, 27 December).
  assert.match(words.note, said, why); assert.match(words.note, /فاضبط وحدة الرسم في برنامج الرسم/);
  assert.equal(/إن كانت الوحدة المذكورة في الملف هي الصحيحة فافتح حسابًا مجانيًا/.test(words.note), source === 'doors', why);
  assert.doesNotMatch(words.note, /تختار وحدة الرسم بنفسك/, why);
  assert.equal(r.trueScale, source === 'doors', why);
}
/* A header that is right stays right, whatever the drawing's arcs are (checker, 26 December): a warehouse
   of 60 m with truck gates opened 18 m long in feet, and a shop with four rounded kerbs 9 m long. */
const gate = (x, y, r) => [{ arc: [x, y, r, 0, 90] }, { arc: [x + 2 * r, y, r, 90, 180] }];
const kerbs = (x0, y0, x1, y1, r) => [{ arc: [x0, y0, r, 180, 270] }, { arc: [x1, y0, r, 270, 360] }, { arc: [x1, y1, r, 0, 90] }, { arc: [x0, y1, r, 90, 180] }];
const store = [...room('تخزين', 0, 0, 50, 40), ...room('مكاتب', 50, 0, 60, 20), ...room('استقبال', 50, 20, 60, 40)];
const shop = [...room('معرض', 0, 0, 20, 14), ...room('مخزن', 20, 0, 30, 14)];
const sofa = (x, y) => kerbs(x + 0.1, y + 0.1, x + 1.9, y + 0.7, 0.1);
for (const [why, items, options, w, d] of [
  ['a warehouse with two gates of 2 m leaves and a staff door', [...store, ...gate(10, 0, 2), ...gate(25, 0, 2), { arc: [50, 5, 1, 0, 90] }], {}, 60, 40],
  ['the same in millimetres', [...store, ...gate(10, 0, 2), ...gate(25, 0, 2), { arc: [50, 5, 1, 0, 90] }], { units: 4, k: 1000 }, 60, 40],
  ['the same in inches, its gates alone', [...store, ...gate(10, 0, 2), ...gate(25, 0, 2)], { units: 1, k: 1 / 0.0254 }, 60, 40],
  ['a shop without a door drawn, its kerbs rounded', [...shop, ...kerbs(-2, -2, 32, 16, 3)], {}, 30, 14],
  ['the same with one door', [...shop, { arc: [5, 0, 1, 0, 90] }, ...kerbs(-2, -2, 32, 16, 3)], {}, 30, 14],
  ['a farm house with one gate of 2.5 m leaves', [...room('مجلس', 0, 0, 20, 30), ...room('صالة', 20, 0, 40, 30), ...gate(10, 0, 2.5)], {}, 40, 30],
  ['a hall of vehicles with three gates and two doors', [...room('صالة السيارات', 0, 0, 20, 20), ...room('سكن', 20, 0, 30, 20), ...gate(1, 0, 2), ...gate(6, 0, 2), ...gate(11, 0, 2), { arc: [20, 5, 0.9, 0, 90] }, { arc: [20, 12, 0.9, 0, 90] }], {}, 30, 20],
  ['a yard of centimetres whose kerbs turn a truck', [...store, ...kerbs(-9, -9, 69, 49, 9)], { units: 5, k: 100 }, 60, 40],
  ['a house of millimetres full of rounded furniture', [...house(), ...[[1, 2], [3, 2], [9, 1], [1, 6], [3, 6], [8, 7]].flatMap(([x, y]) => sofa(x, y))], { units: 4, k: 1000 }, 12, 9],
]) {
  const r = readDxfPlan(dxf(items, options));
  assert.deepEqual([r.measure.source, +r.measure.w.toFixed(2), +r.measure.d.toFixed(2), unitSaid(r).note], ['file', w, d, ''], why);
}
// A double door of a wrong header is one opening, not two gates that vouch for it; and the written dimensions decide.
const wide = [...house(), ...gate(9, 0, 0.9)];
assert.deepEqual([readDxfPlan(dxf(wide, { units: 1, k: 100 })).measure.code, readDxfPlan(dxf(wide, { units: 1, k: 100 })).measure.source], ['cm', 'doors']);
const written = [{ dim: [[0, 0], [5, 0], '50.00'] }, { dim: [[5, 0], [8, 0], '30.00'] }];
assert.deepEqual([readDxfPlan(dxf([...house(), ...written], { units: 5, k: 1000 })).measure.code, readDxfPlan(dxf([...house(), ...written], { units: 5, k: 1000 })).measure.source], ['cm', 'file'],
  'dimensions that agree with the header win over the doors');
// The written dimensions say the unit where the header does not.
const dims = [{ dim: [[0, 0], [5, 0], '5.00'] }, { dim: [[5, 0], [8, 0], '3.00'] }];
const measured = readDxfPlan(dxf([...house(), ...dims], { units: null, k: 1000 }));
assert.deepEqual([measured.measure.code, measured.measure.source, measured.trueScale], ['mm', 'dimensions', true]);
assert.match(unitSaid(measured).note, /استنتجنا من الأبعاد المكتوبة عليه أنها المليمتر/);
// No unit gives a building's size: fitted to the land as before, and said.
const none = readDxfPlan(dxf([...room('أ', 0, 0, 0.004, 0.004), ...room('ب', 0.004, 0, 0.008, 0.004)], { units: null }), { W: 20, D: 18 });
assert.equal(none.unit, null); assert.match(unitSaid(none).line, /بلا وحدة معلنة/);
// A large drawing the header states is believed: a real compound is not shrunk.
const compound = readDxfPlan(dxf(Array.from({ length: 12 }, (_, i) => room('مستودع ' + (i + 1), i * 40, 0, i * 40 + 40, 60)).flat()));
assert.deepEqual([compound.measure.source, compound.measure.w], ['file', 480]);
assert.equal(tooLarge(12, 9), null); assert.equal(tooLarge(1000, 900), null);
assert.match(tooLarge(12000, 9000), /12,000 م، ولا مبنى بهذا المقاس.*بالمليمتر/); assert.match(tooLarge(1200, 900), /بالسنتيمتر/);

/* ---- The storey: a basement goes under the ground, whatever word names it ---- */
for (const [title, n] of [['القبو', -1], ['قبو', -1], ['دور البدروم', -1], ['تسوية', -1], ['دور التسوية', -1], ['طابق تحت الأرضي', -1], ['السرداب', -1], ['BASEMENT PLAN', -1], ['القبو الثاني', -2],
  ['مسقط الدور الأرضي', 0], ['GROUND FLOOR', 0], ['الميزانين', 0.5], ['الدور الأول', 1], ['الطابق الثاني', 2], ['الدور السابع', 7], ['الدور ٣', 3], ['FLOOR 4', 4], ['الملحق العلوي', 90], ['دور متكرر', 50]])
  assert.equal(storeyRank(title), n, title);
const plate = (dx, title, big) => [...room(big, dx, 0, dx + 5, 5), ...room('درج', dx + 5, 0, dx + 8, 5), ...room('حمام', dx + 8, 0, dx + 12, 5), ...(title ? [{ text: title, at: [dx + 5, -1.5] }] : [])];
const levels = (r) => r.storeys.map((s) => [s.index, s.name, s.rooms.find((x) => x.name !== 'درج' && x.name !== 'حمام').name]);
const three = readDxfPlan(dxf([...plate(0, 'القبو', 'مستودع'), ...plate(20, 'الدور الأرضي', 'مجلس'), ...plate(40, 'الدور الأول', 'غرفة نوم')]));
assert.deepEqual(levels(three), [[-1, 'القبو', 'مستودع'], [0, 'الأرضي', 'مجلس'], [1, 'الأول', 'غرفة نوم']]);
assert.equal(three.rooms[0].name, 'مجلس', 'the plan drawn first on the page is the ground storey');
assert.match(dxfNotes(three)[0], /3 أدوار \(القبو، الأرضي، الأول\)، ووضعنا كل دور في مكانه فوق الأرضي أو تحته بمطابقة الدرج\./);
assert.ok(three.storeys.every((s) => s.index === 0 || s.said.entrance === null), 'no door to the street is assumed in a basement');
const levelled = readDxfPlan(dxf([...plate(0, 'مسقط الدور الأرضي', 'مجلس'), ...plate(20, 'تسوية', 'مستودع')]));
assert.deepEqual(levels(levelled), [[-1, 'تسوية', 'مستودع'], [0, 'الأرضي', 'مجلس']]);
assert.match(dxfNotes(levelled)[0], /في مكانه تحت الأرضي بمطابقة الدرج/);
// English titles get the storey's Arabic name; a storey the file skips is said.
const english = readDxfPlan(dxf([...plate(0, 'BASEMENT FLOOR PLAN', 'store'), ...plate(20, 'GROUND FLOOR PLAN', 'hall'), ...plate(40, 'SECOND FLOOR', 'bed')]));
assert.deepEqual(levels(english), [[-1, 'القبو', 'store'], [0, 'الأرضي', 'hall'], [1, 'الثاني', 'bed']]);
assert.ok(dxfNotes(english).some((n) => n.startsWith('لا يرسم الملف كل الأدوار، فوضعنا «الثاني»')));
// A basement whose name is written inside its one hall; a basement drawn alone is shown, and said.
const hall = readDxfPlan(dxf([...plate(0, 'الدور الأرضي', 'مجلس'), ...plate(20, null, 'القبو')]));
assert.deepEqual(levels(hall).map((l) => l[0]), [-1, 0]);
const alone = readDxfPlan(dxf(plate(0, 'القبو', 'مستودع')));
assert.deepEqual(levels(alone), [[0, 'القبو', 'مستودع']]); assert.ok(dxfNotes(alone).some((n) => /«القبو» وحده/.test(n)));

// «العلوي» and «السفلي» say their place beside the other storeys: a villa opened upside down (checker, 26 December).
const stack = (...drawn) => { const r = readDxfPlan(dxf(drawn.flatMap(([title, big], i) => plate(i * 20, title, big)))); return [levels(r), dxfNotes(r)[0], r.orderAssumed]; };
for (const drawn of [[['الدور العلوي', 'غرفة نوم'], ['الدور السفلي', 'مجلس']], [['الدور السفلي', 'مجلس'], ['الدور العلوي', 'غرفة نوم']]]) {
  const [at, note] = stack(...drawn);
  assert.deepEqual(at, [[0, 'السفلي', 'مجلس'], [1, 'العلوي', 'غرفة نوم']]); assert.match(note, /ووضعنا كل دور في مكانه فوق الأرضي/);
}
assert.deepEqual(stack(['الدور الأرضي', 'مجلس'], ['الدور الأول', 'غرفة نوم'], ['الطابق السفلي', 'مستودع'])[0], [[-1, 'السفلي', 'مستودع'], [0, 'الأرضي', 'مجلس'], [1, 'الأول', 'غرفة نوم']]);
assert.deepEqual(stack(['الدور العلوي', 'جلسة'], ['الدور الأول', 'غرفة نوم'], ['الدور الأرضي', 'مجلس'])[0], [[0, 'الأرضي', 'مجلس'], [1, 'الأول', 'غرفة نوم'], [2, 'العلوي', 'جلسة']]);
// The lowest title is the ground storey when none is titled so, however many rooms the others have.
const more = readDxfPlan(dxf([...plate(0, 'الدور الثاني', 'غرفة نوم'), ...room('مكتب', 0, 5, 5, 9), ...plate(20, 'الدور الأول', 'مجلس')]));
assert.deepEqual(levels(more).map((l) => l.slice(0, 2)), [[0, 'الأول'], [1, 'الثاني']]);
// Titles that do not say which storey stands on which: laid in the order drawn, and said to be assumed.
const [guessed, guess, assumed] = stack([null, 'مجلس'], [null, 'غرفة نوم']);
assert.equal(assumed, true); assert.equal(guessed.length, 2); assert.match(guess, /وطابقناها بالدرج\. لا يقول الملف أي دور فوق الآخر، فافترضنا ترتيبها/); assert.doesNotMatch(guess, /في مكانه/);
assert.equal(stack(['الدور الأرضي', 'مجلس'], ['دور متكرر', 'غرفة نوم'])[2], false);

/* ---- What was assumed is one sentence, whether doors, the entrance or both were ---- */
const rooms_said = [{ name: 'مدخل' }, { name: 'مجلس' }], way = { room: 0, edge: 'S' };
assert.equal(doorsSaid(rooms_said, { between: [], alone: [], entrance: way }, 3), 'قرأنا 3 أبواب من أقواس الأبواب في الملف، وافترضنا مدخلًا في «مدخل» من جهة أسفل الرسم.');
assert.equal(doorsSaid(rooms_said, { between: [], alone: [], entrance: way }, 0), 'افترضنا مدخلًا في «مدخل» من جهة أسفل الرسم.');
assert.equal(doorsSaid(rooms_said, { between: [[1, 0]], alone: [], entrance: way }, 1),
  'قرأنا بابًا واحدًا من أقواس الأبواب في الملف، وافترضنا بابًا واحدًا لغرف لا يرسم الملف بابها، على جدار تشاركه مع غرفة مجاورة ومدخلًا في «مدخل» من جهة أسفل الرسم.');

/* ---- The shape: a room is the outline the file draws, not the rectangle around it ---- */
const named = (name, poly, at) => [{ poly }, { text: name, at }];
const cover = (rooms, name) => rooms.filter((r) => r.name.startsWith(name)).reduce((t, r) => t + r.rect[2] * r.rect[3], 0);
const over = (a, b) => Math.max(0, Math.min(a[0] + a[2], b[0] + b[2]) - Math.max(a[0], b[0])) * Math.max(0, Math.min(a[1] + a[3], b[1] + b[3]) - Math.max(a[1], b[1]));
const ell = readDxfPlan(dxf([...named('صالة', [[0, 0], [10, 0], [10, 4], [4, 4], [4, 9], [0, 9]], [2, 2]), ...room('مطبخ', 4, 4, 7, 9), ...room('حمام', 7, 4, 10, 9)]));
assert.deepEqual(ell.rooms.map((r) => r.name).sort(), ['حمام', 'صالة', 'صالة (امتداد)', 'مطبخ'], 'the L hall and both rooms in its corner');
assert.ok(Math.abs(cover(ell.rooms, 'صالة') - 60) < 1e-6, 'its own area, not the 90 m² around it');
ell.rooms.forEach((a, i) => ell.rooms.forEach((b, j) => assert.ok(j <= i || over(a.rect, b.rect) < 1e-9, a.name + ' over ' + b.name)));
const [main, wing] = ['صالة', 'صالة (امتداد)'].map((n) => ell.rooms.find((r) => r.name === n));
assert.equal(main.doors.filter((d) => d.type === 'opening').length + 4 - (wing.walls || [1, 1, 1, 1]).length, 2, 'open to its extension: one opening, one side without a wall');
assert.equal(ell.storeys[0].count, 3, 'three rooms, counted by their outlines');
assert.equal(ell.said.alone.length, 0); assert.ok(dxfNotes(ell).some((n) => n.startsWith('«صالة»: الغرفة ليست مستطيلة في الملف')));
assert.equal(unitSaid(ell).line.includes('عدا'), false, 'drawn at its true size');
// A round end is a bay, a cut corner a chamfer; a slanted room is said with the size it got.
const bay = readDxfPlan(dxf([...named('مجلس', [[0, 0, 0.5], [4, 0], [4, 5], [0, 5]], [2, 3]), ...room('مدخل', 4, 0, 7, 5)]));
assert.deepEqual(bay.rooms.find((r) => r.name === 'مجلس').rect.slice(2), [4, 5]);
assert.deepEqual(bay.rooms.find((r) => r.name === 'مجلس').bays.map((b) => [b.edge, b.kind, b.depth]), [['S', 'semicircle', 1]]);
assert.ok(dxfNotes(bay).some((n) => /«مجلس»: الجزء المستدير/.test(n)));
const cut = readDxfPlan(dxf([...named('مكتب', [[1, 0], [4, 0], [4, 5], [0, 5], [0, 1]], [2, 3]), ...named('مدخل', [[4, 0], [7, 1], [7, 5], [4, 5]], [5.5, 3])]));
assert.deepEqual(cut.rooms.find((r) => r.name === 'مكتب').chamfers.map((c) => [c.corner, c.size]), [['SW', 1]]);
assert.deepEqual(cut.rooms.find((r) => r.name === 'مدخل').rect.slice(2), [3, 4]);
assert.ok(dxfNotes(cut).some((n) => /«مدخل» \(3\.00 × 4\.00 م\) مائلة أو مقوّسة/.test(n))); assert.match(unitSaid(cut).line, /عدا ما نذكره/);
// A plan drawn turned on its sheet is drawn straight, at its own sizes, and said.
const turned = readDxfPlan(dxf(house(), { turn: 30 }));
assert.equal(turned.turned, 30); assert.deepEqual(sizes(turned), sizes(right)); assert.ok(dxfNotes(turned).some((n) => n.includes('مائلًا 30 درجة')));

assert.equal(storeysAr(1), 'دور واحد'); assert.equal(storeysAr(2, true), 'دورين'); assert.equal(storeysAr(3), '3 أدوار');
console.log('plan import: storeys by their stair, site by name (pool in its yard, gates by their labels, fence), unread parts said');
console.log('plan import: a wrong unit is not believed, a basement goes under the ground, rooms keep their shape, and each is said');
