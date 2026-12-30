import assert from 'node:assert/strict';
import {roomSizes} from '../../public/app/core/brief-program.mjs';

const family = "الوحدة الرابعة: غرفة عائلية\n\n- غرفة بمقاس صافٍ ٣٫٥ × ٤ م.\n- سرير مزدوج ودولاب.";
const multi = "وحدة 7: غرفة متعددة الأسرة\n• غرفة بأبعاد ٧ × ٣ أمتار.\n• خمسة أسرّة مفردة.";
const text = "🏠 جناح رئيسي 4 × 3\n" + family + "\n" + multi;
const rows = roomSizes(text);
assert.deepEqual(rows.map(r=>[r.family, r.sides, r.basis]),[
  ['bedroom',[4,3],'clear'], ['bedroom',[3.5,4],'clear'], ['bedroom',[7,3],'clear']]);
for (const row of rows) {
  const {start,end} = row.source_span;
  assert.equal(Array.from(text).slice(start,end).join(''), row.evidence);
}
assert.equal(rows[0].master, true);
assert.ok(!rows[1].master);
for (const other of [family.slice(family.indexOf('\n')),family.slice(0, family.lastIndexOf('\n')),
  family.replace("غرفة عائلية", "صالة"),family.replace("سرير", "بدون سرير"),family.replace("مزدوج", "مزدوج اختياري"),
  family + "\nألغ الغرفة العائلية","لا أريد " + family,
  family.replace("غرفة بمقاس", "بدون غرفة بمقاس"),family.replace("غرفة بمقاس", "غرفة بمقاس اختياري"),
  multi.replace("خمسة أسرّة", "بابان"), multi + "\nاحذف الوحدة ٧"]) {
  assert.deepEqual(roomSizes(other), [], other);
}
assert.deepEqual(roomSizes(family + "\n" + multi + "\nألغ الوحدة الرابعة").map(r=>r.sides), [[7,3]]);
assert.deepEqual(roomSizes(family.replace("غرفة بمقاس", "غرفة غسيل بمقاس")).map(r=>r.family),['laundry']);
assert.deepEqual(roomSizes("غرفة بمقاس غير محدد، مطبخ 4 × 4").map(r=>r.family), ['kitchen']);
console.log('Scoped sleeping unit dimensions and evidence passed.');
