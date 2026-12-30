import assert from 'node:assert/strict';
import {statedRooms, ruledMentions} from '../../public/app/core/brief-program.mjs';
import {warehouseClearHeight, warehouseFromText} from '../../public/app/core/viewer.js';

for (const [phrase, value] of [
  ['الارتفاع الصافي للتخزين ٩ أمتار', 9],
  ['clear height for storage 875 cm', 8.75],
  ['ارتفاع صافي للتخزين لا يقل عن ٨ م', 8],
]) {
  assert.equal(warehouseClearHeight(phrase), value);
  const {building} = warehouseFromText('مستودع مبناه ٧٢×٤٨ م، أرصفة شحن واستلام، '+phrase, 72, 48, {form:{}});
  assert.equal(building.meta.acs_warehouse.clear_height_m, value);
  assert.equal(building.meta.acs_warehouse.clear_height_verified, false);
}
assert.equal(warehouseClearHeight('لا أريد ارتفاع صافي للتخزين ٨ م'), null);
const exclusions = statedRooms('بدون ميزانين وبدون مخزن تبريد');
assert.ok(exclusions.some(r=>r.metric==='stated_space_absent' && r.key==='mezzanine' && r.evidence==='بدون ميزانين'));
assert.deepEqual(ruledMentions('بدون ميزانين ومصعد').map(m=>m.state), ['ruled','unclear']);
console.log('PASS warehouse storage height and repeated exclusions');
