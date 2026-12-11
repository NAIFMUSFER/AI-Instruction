// The visitor's DXF reader (public/app/core/plan-import.mjs) on drawings like the ones people
// upload: a plot with a fence, gates, a pool inside a yard, a play court, and two storeys laid
// side by side. Live upload test, 2026-12-11: pools and parking were drawn as rooms with
// doors, the upper storey was dropped, and the fence was lost. No browser.
import assert from 'node:assert/strict';
import { readDxfPlan, dxfNotes, storeysAr, SIGNED_IN_PATH } from '../../public/app/core/plan-import.mjs';

// A tiny DXF writer: metres ($INSUNITS 6), closed LWPOLYLINE rectangles, TEXT, ARC.
function dxf(items) {
  const out = ['0', 'SECTION', '2', 'HEADER', '9', '$INSUNITS', '70', '6', '0', 'ENDSEC', '0', 'SECTION', '2', 'ENTITIES'];
  for (const it of items) {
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

assert.equal(storeysAr(1), 'دور واحد'); assert.equal(storeysAr(2, true), 'دورين'); assert.equal(storeysAr(3), '3 أدوار');
console.log('plan import: storeys by their stair, site by name (pool in its yard, gates by their labels, fence), unread parts said');
