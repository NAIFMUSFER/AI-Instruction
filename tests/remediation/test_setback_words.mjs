// Setbacks a brief states, read alike by every reader and used by the visitor's free
// generator. Live QA 2026-12-10: «الارتداد الأمامي 4 متر والخلفي 2 متر والجانبي 2 متر» on
// a 24 × 30 m land was answered on «فهمنا» with the default setbacks for apartment
// buildings (3 m from the street, 2 m elsewhere), as if the brief had said none.
// The cases are shared with tests/remediation/test_setback_words.py (acs_brief_check).
//   node tests/remediation/test_setback_words.mjs
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {apartmentConfirmation, apartmentFromBrief, apartmentFromRevision, statedSetbacks} from '../../public/app/core/local-apartment.mjs';

const {cases}=JSON.parse(readFileSync(new URL('fixtures/brief_check/setback_words.json',new URL('.',import.meta.url)),'utf8'));
let checks=0;
const ok=(name,fn)=>{fn();checks++;console.log('PASS '+name);};
const row=(model,key)=>apartmentConfirmation(model).rows.find(item=>item.key===key);

assert.ok(cases.length>=10);
for(const c of cases)
  ok('reader: '+c.brief,()=>assert.deepEqual(statedSetbacks(c.brief).map(({side,metres})=>[side,metres]),c.setbacks));

const QA='عمارة سكنية على أرض 24 × 30 متر. عرض المبنى 20 م وعمقه 24 م. ثلاثة أدوار، شقتان في كل دور. الشارع جنوب الأرض بعرض 15 متر. الارتداد الأمامي 4 متر والخلفي 2 متر والجانبي 2 متر.';
ok('the QA brief: «فهمنا» measures the land with the setbacks it states',()=>{
  const model=apartmentFromBrief(QA), setbacks=row(model,'setbacks');
  assert.equal(setbacks.note.split('. ')[0],'الارتدادات التي ذكرتها (4 م من جهة الشارع، و2 م من الخلف، و2 م من الجانبين)، ونسبة بناء افتراضية 65٪');
  assert.doesNotMatch(setbacks.note,/الافتراضية للعمائر/,'no default setback is left');
  // 20 × 24 m is what they leave; the coverage, not stated, is the assumption flagged.
  assert.deepEqual(model.meta.acs_apartment.understanding.setbacks.free,{w:20,d:24});
  assert.equal(setbacks.value,'مساحة المبنى 480 م² أكبر من نسبة البناء الافتراضية 65٪ (468 م²)');
  assert.deepEqual(apartmentConfirmation(model).notDrawn,[],'stated setbacks are applied, not listed as not applied');
});
const FRONT8='عمارة سكنية على أرض 24 × 30 متر. عرض المبنى 20 م وعمقه 24 م. ثلاثة أدوار. الشارع جنوب الأرض. الارتداد الأمامي 8 م.';
ok('one stated side: the others keep the defaults, named as such, and a building past it is flagged',()=>{
  const model=apartmentFromBrief(FRONT8), setbacks=row(model,'setbacks');
  assert.equal(setbacks.value,'المبنى أكبر مما تتركه الارتدادات (نحو 20 × 20 م)');
  assert.ok(setbacks.warn);
  assert.equal(setbacks.note.split('. ')[0],
    'الارتدادات التي ذكرتها (8 م من جهة الشارع) والافتراضية للعمائر في بقية الجهات (2 م من الخلف، و2 م من الجانبين)، ونسبة بناء افتراضية 65٪');
  assert.ok(model.meta.acs_apartment.assumptions.some(line=>line.startsWith('الارتدادات: المبنى أكبر مما تتركه الارتدادات')),'kept with the drawing');
  // An entrance revision measures again from the new street side, with the same stated front.
  const turned=apartmentFromRevision('خل المدخل من الشرق',model);
  assert.equal(turned.meta.acs_apartment.street_edge,'E');
  const lines=turned.meta.acs_apartment.assumptions.filter(line=>line.startsWith('الارتدادات: '));
  assert.equal(lines.length,1);
  assert.match(lines[0],/نحو 14 × 26 م\)\. الارتدادات التي ذكرتها \(8 م من جهة الشارع\)/);
});
ok('only the land: what the stated setbacks leave, and a size inside them to approve',()=>{
  assert.throws(()=>apartmentFromBrief('عمارة سكنية على أرض 30 × 40 م، ثلاثة أدوار. الارتداد 5 م من كل الجهات'),error=>{
    assert.equal(error.question,true);
    assert.deepEqual(error.proposal,{width:20,depth:30});
    assert.match(error.message,/تبقى بعد الارتدادات التي ذكرتها \(5 م من الشارع في الشمال افتراضاً، و5 م من الخلف، و5 م من الجانبين\) مساحة بناء نحو 20 × 30 م/);
    return true;
  });
});
ok('a yard is measured from the stated setback of the side the building keeps to',()=>{
  const model=apartmentFromBrief('عمارة سكنية على أرض 30 × 40 م. عرض المبنى 20 م وعمقه 24 م. ثلاثة أدوار. الشارع شمال الأرض. حوش أمامي. الارتداد الخلفي 6 م.');
  const yard=row(model,'yard_front');
  assert.equal(yard.value,'أرض مفتوحة أمام المبنى بعمق نحو 10 م');
  assert.match(yard.note,/نضع المبنى عند الارتداد الخلفي \(6 م\)/);
  assert.equal(row(model,'setbacks').value,'ضمن المساحة التي تتركها الارتدادات');
});
ok('without a stated setback the default reading is unchanged',()=>{
  const setbacks=row(apartmentFromBrief('عمارة سكنية على أرض 24 × 30 متر. عرض المبنى 20 م وعمقه 24 م. ثلاثة أدوار. الشارع جنوب الأرض.'),'setbacks');
  assert.equal(setbacks.note.split('. ')[0],'الارتدادات الافتراضية للعمائر (3 م من جهة الشارع و2 م من الجهات الأخرى، ونسبة بناء 65٪)');
});
ok('setbacks without the land are named as not applied',()=>{
  assert.deepEqual(apartmentConfirmation(apartmentFromBrief('عمارة سكنية ٢٤×٢٨، ٣ أدوار، وارتداد ٣ م')).notDrawn,
    ['لم يُطبَّق: الارتدادات (ذُكر في وصفك، ولا تمثله المسودة المجانية بعد)']);
});
console.log('SETBACK WORDS: '+checks+' passed');
