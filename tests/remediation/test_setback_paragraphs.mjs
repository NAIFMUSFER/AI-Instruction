// Long Arabic briefs are read on every edit. Preserve decimal setbacks in
// their sentence and ignore unrelated dimensions from the next sentence.
import assert from 'node:assert/strict';
import {statedSetbacks} from '../../public/app/core/plot-rules.mjs';

const paragraph='وصف الفيلا والمجلس ٦ م والمطبخ ٤ م '.repeat(500);
const cases=[
  [paragraph,[]],
  ['ب'.repeat(18000),[]],
  ['الارتداد الأمامي ٦ م والخلفي ١٫٥ متر. غرفة جانبية ٧ م. الارتداد الجانبي ٢ متر.',
   [['front',6],['back',1.5],['sides',2]]],
  ['الارتداد الشمالي 4 م. شرقي 6 م.الارتداد الجنوبي 3.25 متر', [['N',4],['S',3.25]]],
  ['الارتداد 3 م من كل الجهات.'+paragraph+'\r\n\nارتداد خلفي 1.5 م', [['all',3],['back',1.5]]],
  ['غرفة ٤ م.الارتداد الجانبي ٢٫٢٥ م.\n'+paragraph, [['sides',2.25]]],
];
for(const [text,expected] of cases){
  const start=process.cpuUsage();
  const values=statedSetbacks(text).map(({side,metres})=>[side,metres]);
  const {user,system}=process.cpuUsage(start);
  const elapsed=(user+system)/1000;
  assert.deepEqual(values,expected);
  // Measure CPU time so a busy CI host waiting its turn cannot fail this test.
  if(text.length>15000)assert.ok(elapsed<750,'setback scan took '+Math.round(elapsed)+' ms');
}
console.log('PASS decimal setbacks, consecutive paragraphs, long unrelated descriptions and late matches');
