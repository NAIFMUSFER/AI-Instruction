import assert from 'node:assert/strict';
import {decide,localAccessRequest,reviewBrief,splitDecisions} from '../../public/app/core/brief-decisions.mjs';
const house='بيت ٢٠×٢٥ الشارع شرق، مجلس ومقلط بباب مباشر، بدون سور';
// What the visitor is always offered to add, in the order that matters for the design (outside check of
// 29 Dec 2026, fault 4), is held in its own section at the end; here, the questions each text brings itself.
const offered=q=>['streetSide','majlis','annexPlace'].includes(q.id)||(q.id==='dimensionScope'&&!q.options.length);
const questions=s=>reviewBrief(s).questions.filter(q=>!offered(q)).map(q=>q.id);
assert.deepEqual(questions(house),['dimensionScope','frontage']);
const frontage=reviewBrief(house).questions.find(q=>q.id==='frontage');
assert.deepEqual(frontage.options.map(([label])=>label),['20 م','25 م']);
const edited=decide(decide(house,'frontage',frontage.options[0][1]),'frontage',frontage.options[1][1]);
assert.equal(splitDecisions(edited).original,house);
assert.equal(edited.split('\n').length,2);
assert.equal(splitDecisions(edited).answers.get('frontage'),frontage.options[1][1]);
const wall=house.replace('بدون سور','مع سور ٢٫٤ م وبوابتين للمشاة وبوابة سيارات وموقفين');
assert.deepEqual(questions(wall),['dimensionScope','frontage']);
assert.match(reviewBrief(wall).facts.join(' '),/بوابتين/);
assert.deepEqual(questions('أبي الضيوف يروحون للمقلط بممر خاص، ما أبي باب مباشر ولا مرور بالصالة'),[]);
assert.match(reviewBrief('فيلا دورين فيها مطبخ صافي ٥٫٧٥ × ٥٫٥٠، بدون مسبح').facts.join(' '),/5\.75 × 5\.5 م صاف/);
assert.deepEqual(questions('عمارة ٣ أدوار فيها ٦ شقق'),['scope','boundary']);
assert.deepEqual(questions('عمارة ٣ أدوار فيها ٦ شقق في كل دور'),['boundary']);
assert.deepEqual(questions('مستودع مبناه ٨٠×٦٠، ارتفاع صافٍ ١٠ م، ٣ مكاتب، أرصفة شحن واستلام منفصلة ورافعات'),['forklift','boundary']);
assert.ok(questions('مستودع فيه استلام وشحن ومكاتب').includes('offices'));
assert.match(reviewBrief('مشغل خزف فيه معرض وورشة وفناء تجفيف ومخزن').warnings[0],/خارج نطاق/);
assert.match(reviewBrief('أرض ١٠×١٠ والمبنى ٢٠×٢٥').conflict,/400 وحدة مربعة/);
assert.equal(reviewBrief('أرض ٢٠×٢٥ والمبنى ١٠×١٠').conflict,'');
assert.deepEqual(questions('مجلس ومقلط بدون باب مباشر'),[]);
assert.deepEqual(questions('مجلس وغرفة طعام للضيوف'),['route']);
console.log('PASS brief decisions: frontage, scope, privacy, kitchen, industrial, unsupported type and area');

assert.match(reviewBrief('معرض أثاث وورشة ومستودع').warnings[0],/هذه الأنشطة/);
assert.match(reviewBrief(edited.replace('٢٥','٣٠')).conflict,/قرار سابق/);

const choose=(text,id,i=0)=>decide(text,id,reviewBrief(text).questions.find(q=>q.id===id).options[i][1]);
const scoped=choose(house,'dimensionScope');
assert.match(scoped,/الأرض 20 × 25 م/);
assert.equal(reviewBrief(scoped).conflict,'');
assert.match(reviewBrief(scoped.replace('٢٥','٣٠')).conflict,/قرار سابق/);
assert.match(choose(house,'dimensionScope',1),/المبنى 20 × 25 م/);
assert.deepEqual(questions('أرضي ٢٠×٢٠ م والمبنى ٣٠×٢٥'),['measureUnit']);
assert.match(reviewBrief(choose('أرضي ٢٠×٢٠ م والمبنى ٣٠×٢٥','measureUnit')).conflict,/350 م²/);
assert.match(reviewBrief('الأرض ٢٠×٢٠ م والمبنى ٢٠×٢٠ م مع ساحة').conflict,/كامل الأرض/);
assert.match(reviewBrief('الأرض ٢٠×٢٠ م والمبنى ٢١×١٠ م').warnings.join(' '),/اتجاه المبنى/);
for(const item of ['ممرات الرافعات','٣ رافعات','بدون رافعات','رافعات، عدد الرافعات: ٤.'])
  assert(!questions('مستودع مع '+item).includes('forklift'),item);
assert.match(decide('مستودع ورافعات','forklift','٤'),/عدد الرافعات: 4\./);
assert.throws(()=>decide('مستودع ورافعات','forklift','٢٫٥'));
assert.match(decide('مستودع ومكاتب','offices','٤'),/4 مكاتب/);
assert.throws(()=>decide('مستودع ومكاتب','offices','٠'));
const withWall=choose('بيت','boundary');
const without=choose(choose(choose(withWall,'cars'),'people'),'boundary',1);
assert.deepEqual([...splitDecisions(without).answers.keys()],['boundary']);
assert.match(reviewBrief('بيت بدون سور مع بوابة سيارات').warnings.join(' '),/بوابات/);
assert.equal(reviewBrief('بيت بدون سور بدون بوابة سيارات').warnings.length,0);
assert.equal(reviewBrief('مستودع بدون سور مع بوابة تفريغ').warnings.length,0);
console.log('PASS explicit scope, measurements, yard, gate conflicts, equipment and dependent choices');

const {designOutline}=await import('../../public/app/core/brief-decisions.mjs');
const villa='فيلا مساحة ٢٠ في ٢٥';
for(const request of [villa,'أبي فيلا بمساحة 20 في 25 متر','فيلا مساحتها ٢٠×٢٥','فلة مقاسها ٢٠×٢٥','بيت أبعاده 20x25']){
  const r=reviewBrief(request);
  assert.equal(r.questions[0].id,'dimensionScope',request);
  assert.equal(r.questions[0].required,true);
  assert.deepEqual(r.dimensions,[]);
  assert.equal(designOutline(r).length,6);
  assert.equal(designOutline(r)[1][1],request);
}
const land=choose(villa,'dimensionScope'),building=choose(villa,'dimensionScope',1);
assert.equal(reviewBrief(land).dimensions[0],'مساحة الأرض · 20 × 25 م = 500 م²');
assert.match(designOutline(reviewBrief(land))[3][1],/مسطح البناء غير محدّد/);
assert.ok(!reviewBrief(land).facts.join(' ').includes('قياس يحتاج'));
assert.match(designOutline(reviewBrief(building))[3][1],/مساحة الأرض غير محدّدة/);
assert.equal(reviewBrief(land.replace('٢٥','٣٠')).dimensions.length,0);
assert.equal(reviewBrief('فيلا مساحة ٥٠٠ م²').questions.some(q=>q.id==='dimensionScope'),false);
assert.ok(!questions('فيلا مساحة المجلس ٥ × ٦ م').includes('dimensionScope'));
assert.equal(reviewBrief('فيلا بمساحة ٤ غرف في ٢ دور').dimensions.length,0);
assert.equal(splitDecisions(land).original,villa);
console.log('PASS villa scope, client outline, calculated areas, unknowns and exact original');
for(const s of ['فيلا على أرض مساحتها ٢٠ في ٢٥ م','فيلا أرض بمساحة ٢٠×٢٥ متر','فيلا مساحة الأرض ٢٠ × ٢٥ م']){
  assert.ok(!questions(s).includes('dimensionScope'),s);
  assert.deepEqual(reviewBrief(s).dimensions,['مساحة الأرض · 20 × 25 م = 500 م²'],s);
}
assert.equal(reviewBrief('فيلا المبنى مساحته ١٠ في ١٥ متر').dimensions[0],'مساحة مستطيل المبنى · 10 × 15 م = 150 م²');
const {analyzeBrief}=await import('../../public/app/core/brief-program.mjs');
assert.deepEqual(questions(land),['dimensionScope','villaLevels','villaBedrooms','boundary']);
for(const n of [1,2,3,4,5]){
  const result=decide(decide(land,'villaLevels','2'),'villaBedrooms',String(n));
  const {candidates}=analyzeBrief(result);
  assert.equal(candidates.find(c=>c.metric==='level_count')?.expected,2);
  assert.equal(candidates.find(c=>c.role==='bedroom'&&c.metric==='room_count')?.expected,n);
  assert.equal(splitDecisions(result).original,villa);
  assert.equal(reviewBrief(result).questions.find(q=>q.id==='villaBedrooms').selected,String(n));
}
assert.throws(()=>decide(land,'villaBedrooms','٠'));
assert.throws(()=>decide(land,'villaLevels','2.5'));
assert.deepEqual(questions(villa+' دورين و٤ غرف نوم'),['dimensionScope','boundary']);
assert.ok(!reviewBrief(villa,{levels:2}).questions.some(q=>q.id==='villaLevels'));
assert.ok(!reviewBrief('فيلا على أرض مساحتها ٢٠×٢٥ م والمبنى ٢٠×٢٥ م').conflict);
console.log('PASS one villa program, no duplicate prompts, optional counts read as totals');

for(const request of ['أبغى فيلا على أرض ٢٠×٢٥','أرض ٢٠ في ٢٥ أبي عليها فيلا','تصميم فيلا على أرضي ٢٠ × ٢٥']){
  const [unit]=reviewBrief(request).questions;
  assert.ok(unit.required&&unit.unitOnly,request);
  assert.equal(unit.options.length,1);
  assert.equal(reviewBrief(request).dimensions.length,0);
  const metres=choose(request,'dimensionScope');
  assert.match(reviewBrief(metres).dimensions[0],/الأرض .*500 م²/);
  assert.equal(analyzeBrief(metres).questions.some(q=>q.includes('وحدة أبعاد')),false);
  assert.equal(analyzeBrief(metres.replace('٢٥','٣٠')).questions.some(q=>q.includes('وحدة أبعاد')),true);
  assert.equal(reviewBrief(metres.replace('٢٥','٣٠')).stale.id,'dimensionScope');
}
assert.ok(questions(villa+' مع غرفة غسيل').includes('villaBedrooms'));
assert.ok(!questions('أرض 20×25 م ما أبي فيلا').includes('villaLevels'));
const side=choose(choose(house,'dimensionScope'),'frontage');
const footprintOnly=choose(side,'dimensionScope',1);
assert.equal(reviewBrief(footprintOnly).conflict,'');
assert.ok(!footprintOnly.includes('الضلع بطول'));
const later=choose(choose(land,'villaLevels',1),'villaBedrooms',1)+'\nوأبي مجلس بدون مسبح';
assert.equal(splitDecisions(later).original,villa+'\nوأبي مجلس بدون مسبح');
assert.deepEqual(reviewBrief(later).questions.filter(q=>!q.answer).map(q=>q.id),['streetSide','boundary']);
assert.equal(reviewBrief(later).dimensions.length,1);
assert.equal(reviewBrief(later).conflict,'');
const again=choose(later,'villaBedrooms',0);
assert.equal((again.match(/إجمالي غرف النوم/g)||[]).length,1);
assert.ok(again.includes('3 غرف نوم')&&again.includes('وأبي مجلس بدون مسبح'));
assert.match(reviewBrief(again+'\nإجمالي غرف النوم: 4 غرف نوم.').conflict,/تكرر/);
assert.equal(reviewBrief(land+'\nفيها ٤ غرف نوم').questions.some(q=>q.id==='villaBedrooms'),false);
console.log('PASS explicit units, changing scope, later free text, conflicting and dependent answers');

{
  const text='أبغى فيلا من دورين على أرض عرضها ٢٠ م وعمقها ٢٥ م.\nنطاق القياس: الأرض 20 × 25 م.\nأدوار الفيلا: دوران.\nإجمالي غرف النوم: 4 غرف نوم.\nالشارع شمالي عرضه ١٥ م على الضلع ٢٠ م. وزّع غرف النوم بواقع واحدة في الأرضي وثلاث في الأول.';
  const result=reviewBrief(text);
  assert.equal(result.conflict,'');
  assert.deepEqual(result.dimensions,['مساحة الأرض · 20 × 25 م = 500 م²']);
  assert.deepEqual(result.questions.map(q=>q.id),['majlis','boundary']);
  assert.equal(reviewBrief(text.replace('٢٥','٢٨')).stale.id,'dimensionScope');
  assert.equal(reviewBrief(text.replace('الأرض 20','المبنى 20')).stale.id,'dimensionScope');
  assert.equal(reviewBrief(text.replace('دورين','3 أدوار')).stale.id,'villaLevels');
  assert.equal(reviewBrief(text.replace(/وزّع.*/,'أبغى 5 غرف نوم')).stale.id,'villaBedrooms');
  assert.equal(reviewBrief(text.replace('وثلاث','وأربع')).stale.id,'villaBedrooms');
  assert.equal(reviewBrief(text.replace('فيلا','عمارة')).conflict.includes('قرار سابق'),true);
}

for(const type of ['استراحة','مسجد','مدرسة','فندق','فرع بنك','معرض سيارات','ورشة سيارات','مبنى مكاتب','مطعم','قاعة مناسبات']){
  assert.ok(questions(type+' على أرض ٣٠ × ٤٠ م').includes('boundary'),type);
  assert.ok(!questions(type+' على أرض مفتوحة بدون سور').includes('boundary'));
}
assert.ok(!questions('مطعم داخل مجمع تجاري').includes('boundary'));
console.log('PASS perimeter choice for standalone plots across the building catalogue');

for(const s of ['بسور و٣ مواقف سيارات','مع سور وارتفاع صافٍ ١٠ م','بسور مع بوابة سيارات عرضها ٣ م',
  'مع سور، المدخل على بعد ٣ م من السور','مع سور و٣ بوابات مشاة'])
  assert.ok(questions('بيت '+s).includes('height'),s);
for(const s of ['بسور خارجي بارتفاع ٣ م','بسور على حدود الأرض بارتفاع ٢٫٤ مترًا','بسياج ارتفاعه ٢٤٠ سم',
  'ارتفاع السور: ٣ م.','boundary wall height 3 m'])
  assert.ok(!questions('بيت '+s).includes('height'),s);
for(const s of ['سور السطح بارتفاع ١ م','بدون سياج للمسبح','سور حول الدرج','أرض مفتوحة على شارعين'])
  assert.ok(questions('بيت '+s).includes('boundary'),s);
for(const s of ['من غير سياج','ما أبغى سور','مابي سور','بدون سور','أرض مفتوحة'])
  assert.deepEqual(questions('بيت '+s),[],s);
assert.ok(questions('بيت بسور وبوابة مشاة وموقف سيارات').includes('cars'));
const height=decide(withWall,'height','٢٫٤');
const gates=decide(decide(height,'people','٢'),'cars','٠');
assert.deepEqual([...splitDecisions(gates).answers.values()].slice(-3),['2.4 م','بوابتان للمشاة','بدون بوابة سيارات']);
assert.equal(reviewBrief(gates).conflict,'');
assert.deepEqual(reviewBrief(gates).questions.filter(q=>!q.answer&&!offered(q)),[]);
assert.equal(splitDecisions(decide(gates,'height','٢،٥')).answers.get('height'),'2.5 م');
assert.equal(splitDecisions(decide(gates,'cars','٣')).answers.get('cars'),'3 بوابات سيارات');
for(const [id,value] of [['height','٧'],['height','٠'],['cars','١٫٥'],['people','-١']])
  assert.throws(()=>decide(withWall,id,value),/ارتفاع السور|عدد البوابات/);
const formal=designOutline(reviewBrief(side))[3][1];
assert.match(formal,/«مجلس ومقلط بباب مباشر»/);
assert.match(formal,/«بدون سور»/);
assert.match(designOutline(reviewBrief('ما أبي باب مباشر ولا مرور بالصالة'))[3][1],/«ما أبي باب مباشر ولا مرور بالصالة»/);
assert.equal(splitDecisions(side).original,house);
console.log('PASS measured wall height, gate answers, related rails and exact owner conditions in the design outline');

for(const text of [
  'فيلا على أرض عرضها ٢٠ م وعمقها ٢٥ م والمبنى ٢٥×٣٠ م',
  'فيلا أرض ٢٠×٢٥ م، عرض المبنى ٢٥ م وعمقه ٣٠ م',
  'عرض الأرض ٢٠ م وعمقها ٢٥ م، المبنى ٢٥×٣٠ م',
  'أرضي عرضها ٢٠ م وعمقها ٢٥ م، المبنى ٢٥×٣٠ م',
  'عرض المبنى ٢٥ م وعمقه ٣٠ م وأرضي عرضها ٢٠ م وعمقها ٢٥ م',
  'أرضي عمقها ٢٥ م وعرضها ٢٠ م والمبنى عرضه ٢٥ م وعمقه ٣٠ م',
  'مستودع على أرض ٢٠×٢٥ م، مبناه عرضه ٢٥ م وعمقه ٣٠ م',
]){
  const result=reviewBrief(text);
  assert.match(result.conflict,/500 م².*750 م².*250 م²/,text);
  assert.deepEqual(result.dimensions,[],text);
  assert.match(designOutline(result)[0][1],/استكمال/,text);
}
const fits='فيلا على أرض عرضها ٢٠ م وعمقها ٢٥ م، عرض المبنى ١٥ م وعمقه ٢٠ م';
assert.deepEqual(reviewBrief(fits).dimensions,['مساحة الأرض · 20 × 25 م = 500 م²','مساحة مستطيل المبنى · 15 × 20 م = 300 م²']);
assert.equal(reviewBrief(fits+'\nنطاق القياس: الأرض 20 × 25 م.').conflict,'');
assert.equal(reviewBrief(fits+'\nنطاق القياس: الأرض 21 × 25 م.').stale.id,'dimensionScope');
const measure=choose('أرض ٢٠×٢٥ م والمبنى ١٥×٢٠','measureUnit');
assert.deepEqual(reviewBrief(measure).dimensions,reviewBrief(fits).dimensions);
assert.ok(!reviewBrief(measure).facts.join('').includes('الوحدة غير مذكورة'));
assert.match(reviewBrief('بيت على أرض مساحتها ٢٠٠م²، عرض المبنى ٢٥ م وعمقه ٣٠ م').conflict,/550 م²/);
assert.match(reviewBrief('أرض ٢٠×٢٥ م مساحة الأرض ٦٠٠ م²').conflict,/600 م².*500 م²/);
assert.equal(reviewBrief('أرض غير منتظمة مساحتها ٢٠٠م²، المبنى ٢٥×٣٠ م على شكل حرف L').conflict,'');
const withScope='فيلا ١٥×٢٠ م على أرض ٢٠×٢٥ م';
assert.match(reviewBrief(choose(withScope,'dimensionScope')).conflict,/نطاق القياس/);
assert.equal(reviewBrief(choose(withScope,'dimensionScope',1)).conflict,'');
const english='Villa 20x25, entrance facing east, no fence, two bedrooms';
assert.equal(reviewBrief(english).villa,true);
assert.deepEqual(questions(english),['dimensionScope','villaLevels']);
assert.equal(reviewBrief('A renovation inside a villa 20x25').villa,false);
assert.equal(reviewBrief('Warehouse beside a villa 20x25').villa,false);
console.log('PASS separate plot and building sizes, area disagreements, confirmed units and English villa questions');

for(const text of ['عمارة ٣ أدوار فيها ٦ شقق','عمارة ٣ أدوار فيها ٦ شقق، لكل شقة مطبخ','عمارة فيها ٦ شقق في كل شقة غرفتا نوم']){
  assert.ok(questions(text).includes('scope'),text);
  assert.match(designOutline(reviewBrief(choose(text,'scope')))[3][1],/إجمالي الشقق في المبنى — 6/);
}
assert.match(designOutline(reviewBrief(choose('عمارة ٣ أدوار فيها ٦ شقق','scope',1)))[3][1],/كل دور — 6.*18/);
for(const text of ['٦ شقق بالمجموع','٦ شقق لكل دور','٦ شقق في كل دور','في كل دور ٦ شقق','٦ شقق إجمالًا',
  'إجمالي ٦ شقق','٦ شقق لكامل المبنى','بدون ٦ شقق','٣ إلى ٦ شقق','٦٫٥ شقق'])
  assert.ok(!questions('عمارة ٣ أدوار، '+text).includes('scope'),text);
console.log('PASS only a flat-count qualifier resolves scope, with totals in the final decisions');

const partial=choose('بيت','boundary',2);
for(const s of [partial,'بيت بسور من ثلاث جهات','فيلا بدون سور أمامي','سياج على جهتين','partial boundary wall']){
  const r=reviewBrief(s);
  assert.equal(r.partial,true,s);
  assert.ok(!r.facts.includes('بدون سور'),s);
  assert.match(r.warnings.join(' '),/رسمًا منفصلًا/,s);
  assert.match(designOutline(r)[3][1],/لن يظهر السور الجزئي/,s);
}
assert.ok(!questions('بيت بسور على ثلاث جهات بارتفاع ٢٫٤ م').includes('height'));
for(const s of [choose(partial,'boundary'),choose(partial,'boundary',1),'بيت بسور كامل و٣ بوابات',
  'بيت دون سور','بيت ما أبي سور جزئي، أبي سور كامل','سور حول المسبح']){
  const r=reviewBrief(s);
  assert.equal(r.partial,false,s);
  assert.ok(!r.warnings.some(v=>v.includes('السور الجزئي')),s);
}
console.log('PASS partial perimeter limitations shown before generation and removed after a change of choice');

// Human descriptions and the answers written by the dialog must take the
// same guest route. A loading door is not a gate in the plot perimeter.
const fenced=choose('عمارة ٣ أدوار','boundary');
for(const text of [fenced,wall,'أريد سورًا وبوابتين للمشاة','سياج وبوابة سيارات',
  'a perimeter wall and pedestrian gate',decide(decide(fenced,'cars','0'),'people','1')])
  assert.equal(localAccessRequest(text).label,'السور والبوابات',text);
for(const text of [partial,'أريد سورًا','عمارة بسور','سور ٢٫٤ م','سياج حول الأرض','أرض مسوّرة','لا تنسى السور','ما يكون بدون سور',
  'مع سور وبدون بوابة سيارات','سور مع بوابات تحميل','fence','boundary wall'])
  assert.equal(localAccessRequest(text).label,'السور',text);
for(const text of ['بوابة للمشاة','بوابتان للسيارات','مستودع مع بوابة شاحنات',
  'بدون سور مع بوابة سيارات','بوابات المشاة: ٢.','بوابات المشاة: واحدة.','site gate'])
  assert.equal(localAccessRequest(text).label,'بوابات الأرض',text);
for(const text of [choose(fenced,'boundary',1),house,'بدون السور','ما أبي سياج','ما أبغى بوابة سيارات',
  'السور مو لازم','أرض مفتوحة بدون سور','لا أريد سورًا','بدون بوابتين للمشاة','السور غير مطلوب',
  'سور حول المسبح','سور الشرفة','بجوار بوابة المشاة','مستودع ببوابة تحميل',
  'بوابات التفريغ','بوابات السيارات: بدون بوابة سيارات.','بوابات المشاة: ٠.','No fence',
  'لا أريد بوابة سيارات أو بوابة للمشاة','بوابة السيارة غير مطلوبة','بوابات المشاة: لا توجد.',
  'without a boundary wall','بوابة استلام واحدة ومكتب','المدخل عند السور','السوريات'])
  assert.equal(localAccessRequest(text).label,'',text);
for(const text of ['السور مو لازم','ما أحتاج سور','لا نحتاج سور','السور غير مطلوب','لا حاجة لسور',
  'بدون سور وبوابات','لا أريد السور أو البوابات','ما أبي سور ولا بوابة سيارات','مفتوح بدون أسوار']){
  const brief='عمارة ثلاثة أدوار، '+text;
  assert.equal(localAccessRequest(brief).label,'',brief);
  assert.deepEqual(questions(brief),[],brief);
  assert.equal(reviewBrief(brief).warnings.length,0,brief);
}
assert.ok(questions('عمارة لا تنسى السور').includes('height'));
assert.ok(questions('عمارة ما يكون بدون سور').includes('height'));
assert.deepEqual(questions('عمارة المدخل جهة السور'),['boundary']);
console.log('PASS guest perimeter requests, exclusions, structured choices, loading doors and reference locations');

const {familySize}=await import('../../public/app/core/household.mjs');
const household='فيلا على أرض ٢٠×٢٥ م، أنا وزوجتي وولدين وبنت';
const interview=s=>reviewBrief(s).household;
assert.equal(interview('عمارة فيها ست شقق'),undefined);
assert.deepEqual(interview(household).initial,[2,2,1]);
assert.deepEqual(interview(household.replace('وولدين وبنت','وبنتين وولد، بدون سور')).initial,[2,1,2]);
assert.deepEqual(interview(household.replace('أنا وزوجتي','أم وأب')).initial,[2,2,1]);
assert.equal(interview(villa).initial,undefined);
const home={household:familySize(['٢','٢','١'])};
for(const values of [['','',''],['١٫٥','٠','٢'],['-١','١','١'],['٢','abc','١']])
  assert.throws(()=>familySize(values));
assert(!interview(villa).questions({household:familySize(['۲','',''])}).some(q=>q.id==='children'));
for(const q of interview(household).questions(home).slice(1))
  home[q.id]=q.options[q.id==='children'?1:0][0];
const size=interview(household).review(home);
assert.equal(size.total,5);
assert.ok(size.setTotal&&!size.conflict);
assert.equal(interview(household).review({...home,visitors:undefined}).setTotal,false);
const day=interview(household).questions(home).find(q=>q.id==='visitors').options[1][0];
const noElders=interview(household).questions(home).find(q=>q.id==='elders').options[2][0];
assert.equal(interview(household).review({...home,visitors:day,elders:noElders}).total,3);
for(const text of [household+'، ٣ غرف نوم',household+'، ثلاث غرف نوم',decide(household,'villaBedrooms','٢')]){
  const result=interview(text).review(home);
  assert.ok(result.conflict&&!result.setTotal);
}
const fixed=interview(household+'، ٦ غرف نوم').review(home);
assert.ok(!fixed.conflict&&!fixed.setTotal);
const specific=interview(household+'، غرفة للأجداد، بدون مبيت، حمام خاص لكل غرفة');
assert(!specific.questions(home).some(q=>['elders','visitors','circulation'].includes(q.id)));
assert.equal(specific.review(home).setTotal,false);
for(const note of ['٤ حمامات','٣ دورات مياه','4 bathrooms'])
  assert(interview(household+'، '+note).questions(home).some(q=>q.id==='circulation'));
for(const note of ['غرفة نوم للضيوف','غرفة للجدين','غرفة نوم للأولاد','غرفتين للأطفال']){
  const result=interview(household+'، '+note).review(home);
  assert.ok(!result.complete&&!result.setTotal,note);
}
const withFamily=Object.entries(home).reduce((s,[k,v])=>decide(s,k,v),household);
const confirmed=decide(withFamily,'villaBedrooms',String(size.total));
assert.equal(splitDecisions(confirmed).original,household);
assert.deepEqual(interview(confirmed).saved,home);
assert.equal(reviewBrief(confirmed+'\nبدون مبيت').stale?.id,'visitors');
assert.equal(reviewBrief(confirmed).conflict,'');
assert.match(reviewBrief(decide(confirmed,'villaBedrooms','3')).conflict,/العدد المحدد/);
assert.match(reviewBrief(confirmed.replace('فيلا','عمارة')).conflict,/قرار سابق/);
assert.deepEqual(analyzeBrief(confirmed).candidates.filter(c=>c.role==='bedroom').map(c=>c.expected),[5]);
assert.match(designOutline(reviewBrief(confirmed))[3][1],/قرب حمام مهيأ/);
console.log('PASS optional household interview, sharing, overnight guests, skipped answers, explicit totals and program handoff');

// A manual phone edit must resolve against the same quantities as a button
// press. The original remains authoritative until the owner changes it.
for(const n of ['٣','۳','3']){
  const reduced=confirmed.replace('5 غرف نوم',n+' غرف نوم');
  assert.equal(interview(reduced).review(home).fixed,3);
  assert.match(reviewBrief(reduced).conflict,/العدد المحدد ٣/);
  assert.equal(reviewBrief(reduced).questions.find(q=>q.id==='villaBedrooms').selected,'3');
}
const arabicDigits=confirmed.replace(/[0-9]/g,d=>'٠١٢٣٤٥٦٧٨٩'[d]);
assert.equal(reviewBrief(arabicDigits).conflict,'');
assert.deepEqual(interview(arabicDigits).initial,[2,2,1]);
const differingFamily={...home,household:familySize(['٢','٠','١'])};
const draftReview=interview(household).review(differingFamily);
assert.match(draftReview.conflict,/في الوصف.*الأولاد ٢.*في الإجابات.*الأولاد ٠/);
assert.equal(draftReview.setTotal,false);
const changedFamily=confirmed.replace('وولدين وبنت','وبنت');
assert.match(reviewBrief(changedFamily).conflict,/صحّح الإجابات/);
assert.deepEqual(interview(changedFamily).initial,[2,0,1]);
assert.equal(splitDecisions(changedFamily).original,household.replace('وولدين وبنت','وبنت'));
assert.match(reviewBrief(confirmed.replace('5 من أفراد الأسرة','٤ من أفراد الأسرة')).conflict,/مجموع البالغين/);
const reconciled=decide(decide(changedFamily,'household',differingFamily.household),'children','غرفة مستقلة لكل طفل');
assert.equal(reviewBrief(reconciled).conflict,'');
assert.equal(splitDecisions(reconciled).original,splitDecisions(changedFamily).original);
console.log('PASS manually edited household composition, original precedence and Arabic/Persian bedroom totals');
