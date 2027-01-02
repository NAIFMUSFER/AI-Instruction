import assert from 'node:assert/strict';
import fs from 'node:fs';
import * as local from '../../public/app/core/local-apartment.mjs';
import { buildingText } from '../../public/app/ui/building-text.mjs';

// Round 4 (testers, 2026-12-06): the visitor's FREE local draft said less than it did.
// A stair asked for on the east was drawn in the middle without a word; «حوش خلفي», a
// yard on the plot, was refused as a courtyard the layout cannot draw; the simplified
// studio asked for fields it does not show; the 2D fallback said generation was
// unavailable while a local draft could still be drawn. Each case here is what the
// visitor now reads. The browser side is test_free_draft_honesty_browser.cjs.
const BASE='عمارة سكنية 3 أدوار، عرض المبنى 20 م وعمقه 25 م، شقتين في كل دور، ';
const read=text=>{const model=local.apartmentFromBrief(text);return {model,card:local.apartmentConfirmation(model)};};
const row=(card,key)=>card.rows.find(r=>r.key===key);
const caught=fn=>{try{fn();}catch(error){return error;}assert.fail('expected a refusal or a question');};
const stairOf=model=>JSON.stringify(Object.values(model.floors).flatMap(f=>f.rooms).filter(r=>/درج|مصعد/.test(r.name||'')).map(r=>r.rect));

// The fixed layout may contain something the visitor expressly rejected.
{
  for(const [words,label] of [['بدون مجلس','مجلس الضيوف'],['ما أبي مطبخ','المطبخ'],['الصالة مو لازمة','الصالة العائلية'],
    ['بلا مقلط','صالة الطعام'],['بدون غرفة غسيل','غرفة الغسيل'],['بدون مخزن','المخزن'],['بدون حمام','دورات المياه'],['بدون درج','الدرج المشترك']]){
    const {model,card}=read(BASE+words);
    assert.equal(model.meta.acs_apartment.brief,BASE+words);
    assert.ok(card.notDrawn.some(line=>line.includes('استبعاد '+label)),words);
  }
  for(const words of ['بدون مطبخ خارجي','بدون مجلس نساء','لا تنس المطبخ والمجلس','بدون قبو ومجلس ضيوف']){
    assert.ok(!read(BASE+words).card.notDrawn.some(line=>line.includes('طلبت استبعاد')),words);
  }
  for(const phrase of ['ما أبي عمارة، أبي فيلا','أبي فيلا بجوار عمارة','مستودع مثل العمارة','تصميم مصنع بجوار عمارة'])
    assert.equal(local.apartmentFromBrief(phrase+' 20×25 م 3 أدوار'),null,phrase);
  assert.equal(read('نبغى عمارة 20×25 م 3 أدوار، بدون قبو').model.meta.acs_apartment.source,'local_brief');
}
// A · nothing asked for is dropped in silence.
{
  const central=read(BASE+'بدرج مركزي'),east=read(BASE+'والدرج في الطرف الشرقي'),west=read(BASE+'والدرج والمصعد في الجهة الغربية');
  assert.deepEqual([row(central.card,'place_stair')?.label,row(central.card,'place_stair')?.value],['موقع الدرج','في الوسط بين الشقتين، كما طلبت'],'a central stair is shown as applied');
  assert.ok(!central.card.notDrawn.some(n=>/موقع/.test(n)));
  assert.ok(east.card.notDrawn.includes('موقع الدرج: طلبت الطرف الشرقي، وتضع المسودة المجانية الدرج والمصعد في وسط المبنى دائماً. لنقله صمّم مع المصمم بالذكاء الاصطناعي'),
    'an east stair is listed as not applied: '+JSON.stringify(east.card.notDrawn));
  assert.ok(west.card.notDrawn.some(n=>n.startsWith('موقع الدرج: طلبت الجهة الغربية، وتضع المسودة المجانية الدرج والمصعد في وسط المبنى دائماً')));
  assert.ok(west.card.notDrawn.some(n=>n.startsWith('موقع المصعد: طلبت الجهة الغربية')),'the lift asked with it is listed too');
  assert.equal(row(east.card,'place_stair'),undefined,'a position not drawn is never shown as applied');
  assert.equal(stairOf(east.model),stairOf(central.model),'the stair is drawn where it always is');
  assert.equal(stairOf(west.model),stairOf(central.model));
  for(const {card} of [central,east,west])
    assert.match(row(card,'fixed')?.value||'',/^درج ومصعد مشتركان في الوسط بين الشقتين، شقتان في كل دور، ثلاث غرف نوم لكل شقة/,'what the free draft always draws is said');
  assert.equal(row(central.card,'fixed').label,'ثابت في المسودة المجانية');
  // Rooms the plan places: applied where the plan has them, listed where it does not.
  const rooms=read(BASE+'والمطبخ في الشمال، والمجلس على الشارع');
  assert.equal(row(rooms.card,'place_majlis')?.value,'على واجهة الشارع قرب مدخل الشقة، كما طلبت');
  assert.ok(rooms.card.notDrawn.some(n=>n.startsWith('موقع المطبخ: طلبت الجهة الشمالية، وتثبّت المسودة المجانية مواقع الغرف')),JSON.stringify(rooms.card.notDrawn));
  // The product's own briefs gain no position they did not ask for.
  for(const file of fs.readdirSync('tests/fixtures/briefs')){
    const {card}=read(fs.readFileSync('tests/fixtures/briefs/'+file,'utf8'));
    assert.ok(!card.notDrawn.some(n=>/^موقع/.test(n)),file+': '+JSON.stringify(card.notDrawn));
  }
  console.log('PASS A: a stair, lift or room position is shown as applied or listed as not applied, never dropped');
}

// A (warehouse) · «والمكاتب في الجهة الشرقية» was not read («مكاتب» is not «مكتب») and its side was lost.
{
  const viewer=await import('../../public/app/core/viewer.js');
  const brief=side=>'مستودع، المبنى 60×40 م، رصيف استلام شمالي وشحن جنوبي، تخزين بالتات، والمكاتب في الجهة '+side;
  const east=viewer.warehouseFromText(brief('الشرقية'),60,40,{}),west=viewer.warehouseFromText(brief('الغربية'),60,40,{});
  assert.ok(east.building.floors.ops.rooms.some(r=>r.id==='inventory_office'),'the offices are drawn');
  assert.ok(east.added.includes('المكاتب في الجهة الشرقية، كما طلبت.'),JSON.stringify(east.added));
  assert.ok(west.added.includes('موقع المكاتب: طلبت الجهة الغربية، وتضعها المسودة المجانية في الجهة الشرقية على الضلع الخالي من الأرصفة. لنقلها صمّم مع المصمم بالذكاء الاصطناعي.'),JSON.stringify(west.added));
  console.log('PASS A: a warehouse\'s offices are drawn, and the side asked for them is said, applied or not');
}

// A (fields) · a size typed in one field without its pair was left out in silence: a warehouse 60 m
// wide was drawn 80, and an apartment's land was «not given» though its width was typed (25 Dec audit).
{
  const viewer=await import('../../public/app/core/viewer.js');
  const flats=(text,form)=>local.askHalfSize(form,local.apartmentFromBrief(text,form));
  const store=(text,form)=>{const {building}=viewer.warehouseFromText(text,30,25,{form});local.askHalfSize(form,building);return building;};
  const STORE='مستودع على أرض 80×50 فيه استلام وتخزين بالتات وشحن';
  const land=caught(()=>flats(BASE+'بدرج مركزي',{plotWidth:'30'}));
  assert.equal(land.question,true);assert.deepEqual(land.missing,['plotDepth']);
  assert.match(land.message,/^كتبت عرض الأرض 30 م دون عمقها\. .*كم عمق الأرض بالمتر؟$/);
  const built=caught(()=>store(STORE,{width:'60'}));
  assert.deepEqual([built.question,built.missing],[true,['depth']]);
  assert.match(built.message,/^كتبت عرض المبنى 60 م دون عمقه\./);
  assert.deepEqual(caught(()=>store('مستودع، المبنى 60×40 م، استلام وتخزين بالتات وشحن',{plotDepth:'70'})).missing,['plotWidth']);
  // A side the drawing already has, both sides, or none: nothing to ask.
  flats(BASE+'على أرض 30 × 40 م، بدرج مركزي',{plotWidth:'30'});flats(BASE,{plotWidth:'30',plotDepth:'40'});flats(BASE,{});
  store(STORE,{plotWidth:'80'});
  // The free warehouse has one storey: more is said, one is not.
  const one=store(STORE,{});
  assert.equal(viewer.requestedFloorsFromText('مستودع من دورين على أرض 80×50'),2);
  // Rack levels are not storeys (2026-12-25).
  assert.notEqual(viewer.requestedFloorsFromText('مستودع 60 × 40 م برفوف 5 طوابق'),5);
  assert.match(local.storeysNotDrawn(2,one),/^طلبت دورين، وترسم المسودة المجانية المستودع بدور واحد\./);
  assert.equal(local.storeysNotDrawn('1',one),'');assert.equal(local.storeysNotDrawn('',one),'');
  assert.equal(local.storeysNotDrawn(3,local.apartmentFromBrief(BASE)),'','an apartment building is drawn with its storeys');
  // The depth of a size is no count of storeys: «40×60 دور واحد» was told «طلبت 60 دورًا».
  for(const size of ['40×60','٤٠×٦٠','40 × 60','40x60','40 في 60','40×60م','40×60 م','40.5×60.5'])
    for(const [words,n] of [['دور واحد',1],['دورين',2],['طابقين',2],['3 أدوار',3],['أربعة أدوار',4],['دور أرضي',null]]) assert.equal(viewer.requestedFloorsFromText('مستودع '+size+' '+words),n,size+' '+words);
  for(const [text,n] of [['مستودع تخزين بالتات 5 أدوار',null],
    // Only a count tied to the shelves is theirs: a two-storey warehouse was drawn with one and nothing said (checker, 27 December).
    ['رفوف بارتفاع 4 ادوار',null],['مستودع بالتات 5 مستويات',null],['مستودع بالتات من دورين، المبنى 40×60 م',2],['تخزين بالتات دورين',2],['لتخزين البالتات 40×60 من طابقين',2],['رفوف 40×60 من دورين',2],['رفوف عالية المبنى 3 طوابق',3],['تخزين بالتات في مبنى من 3 أدوار',3],
    ['عمارة 3 دور ارضي واول وثاني 20×25',3],['عمارة 2 دور ارضي واول',2],['مبنى مستودع 2 دور ارضي واول 40×60',2],['عدد الشقق 40 في 10 ادوار',10],
    // «دورين» is two, whatever number stands before it: «طلبت 60 دورًا» was told of a warehouse of two storeys (checker, 27 December).
    ['مستودع عرضه ٤٠ وعمقه ٦٠ دورين',2],['هنجر عرض ٢٠ طول ٤٠ دورين',2],['مستودع مساحته ٦٠٠ دورين',2],['مستودع مساحة 2400 دورين',2],['مستودع على شارع ١٥ دورين',2],['مستودع على شارع ٢٠ طابقين',2],['مستودع 40×60 ستاندات 4 أدوار',null],
    ['مستودع مساحته 900 دور أرضي',null],['عمارة 5 أدوار 20×25',5],['برج 12 طابق على أرض 30×40',12],['شقتين في 3 أدوار',3]]) assert.equal(viewer.requestedFloorsFromText(text),n,text);
  // The ready sample is not passed off as his warehouse (checker, 27 December): it has 8 docks where he wrote 5. It
  // stands on his land or at his building's size where he gave one, and the line names what was drawn.
  const sample=(text,form={})=>{const model=viewer.warehouseSample(text,{width:'',depth:'',plotWidth:'',plotDepth:'',...form},30,25);
    return {line:local.sampleDrawn(model),land:buildingText(model).land,built:model.meta.acs_warehouse.building_rect.slice(2)};};
  const none={w:null,d:null}, five=' مع 5 أرصفة تحميل';
  for(const [text,form,built,land,said] of [
    ['أبغى مستودع',{},[30,25],none,/نموذجيًا مبناه 30 × 25 م\. مقاس مبناه وأقسامه وأعداد أرصفته من النموذج، لا من وصفك\. اكتب/],
    ['مستودع 1200 متر مربع',{},[30,25],none,/نموذجيًا مبناه 30 × 25 م\./],
    ['مستودع، المبنى 40 × 60 م'+five,{},[40,60],none,/نموذجيًا بمقاس مبناك 40 × 60 م\. أقسامه وأعداد أرصفته من النموذج/],
    ['مستودع كبير'+five,{width:'50',depth:'70'},[50,70],none,/بمقاس مبناك 50 × 70 م/],
    ['مستودع'+five+'، الأرض 40 في 60',{},[40,36],{w:40,d:60},/على أرض 40 × 60 م، مبناه 40 × 36 م\. مقاس مبناه وأقسامه/],
    ['مستودع كبير'+five,{plotWidth:'50',plotDepth:'70'},[50,46],{w:50,d:70},/على أرض 50 × 70 م، مبناه 50 × 46 م/],
    ['مستودع 40 × 60 م'+five,{},[40,36],{w:40,d:60},/عددنا 40 × 60 م مقاس الأرض\. إن كان مقاس المبنى فأضف إلى وصفك «المبنى 40 × 60 م»\./],
    ['مستودع بعرض 40 م وعمق 60 م',{},[40,36],{w:40,d:60},/عددنا 40 × 60 م مقاس الأرض/],
    ['مستودع صغير 20 × 15 م',{},[30,25],none,/مبناه 30 × 25 م.*المقاس الذي ذكرته \(20 × 15 م\) لم يُستعمل، فأصغر أرض للنموذج 30 × 25 م\./],
    ['مستودع 2500 × 3000 م',{},[2000,1976],none,/المقاس الذي ذكرته \(2500 × 3000 م\) لم يُستعمل، فأكبر أرض للنموذج 2000 × 2000 م\./],
    ['مستودع، المبنى 20 × 15 م',{},[30,25],none,/مقاس المبنى الذي ذكرته \(20 × 15 م\) لم يُستعمل/],
    // His land and his warehouse in one sentence, in either order: neither is told as the other.
    ['عندي أرض 60×100 وأبغى عليها مستودع 40×60',{},[60,76],{w:60,d:100},/على أرض 60 × 100 م، مبناه 60 × 76 م.*المقاس 40 × 60 م الذي ذكرته لم يُستعمل\./],
    ['مستودع 40×60 على أرض 50×80',{},[50,56],{w:50,d:80},/على أرض 50 × 80 م.*المقاس 40 × 60 م الذي ذكرته لم يُستعمل/],
    ['هنقر حديد ٢٠×٤٠ بالأرض ٤٠×٧٠',{},[40,46],{w:40,d:70},/على أرض 40 × 70 م.*المقاس 20 × 40 م/],
    ['مستودع مقاس 35 في 50 متر، مساحة الأرض 60 في 90 متر',{},[60,66],{w:60,d:90},/على أرض 60 × 90 م.*المقاس 35 × 50 م/],
    ['أبغى مستودع 30×50 م',{plotWidth:'60',plotDepth:'80'},[60,56],{w:60,d:80},/على أرض 60 × 80 م.*المقاس 30 × 50 م/],
    ['أرض المستودع 40×60',{},[40,36],{w:40,d:60},/على أرض 40 × 60 م، مبناه 40 × 36 م\. مقاس مبناه وأقسامه وأعداد أرصفته من النموذج، لا من وصفك\. اكتب/],
    ['أرض جاهزة للبناء 60×90 أبغى عليها مستودع 40×60',{},[60,66],{w:60,d:90},/المقاس 40 × 60 م الذي ذكرته لم يُستعمل/],
    ['المستودع:\n40×60\nالأرض:\n- 60×100',{},[60,76],{w:60,d:100},/المقاس 40 × 60 م الذي ذكرته لم يُستعمل/],
    ['مستودع 50×80 والأرض 40×60',{},[40,36],{w:40,d:60},/المقاس 50 × 80 م الذي ذكرته لم يُستعمل/],
    // A door is no land; a yard, an office or a second land is named, not refused.
    ['مستودع على أرض 60×80 باب الدخول 5×6',{},[60,56],{w:60,d:80},/على أرض 60 × 80 م، مبناه 60 × 56 م\. مقاس مبناه وأقسامه وأعداد أرصفته من النموذج، لا من وصفك\. اكتب/],
    ['مستودع المبنى 40×50 م وبابين مقاس 4×5',{},[40,50],none,/بمقاس مبناك 40 × 50 م\. أقسامه وأعداد أرصفته من النموذج، لا من وصفك\. اكتب/],
    ['مستودع على أرض 70×90 م بجانب أرض ثانية 20×30',{},[70,66],{w:70,d:90},/على أرض 70 × 90 م.*المقاس 20 × 30 م الذي ذكرته لم يُستعمل\./],
    ['أرض 60×100 عليها مستودع مع ساحة 60×30',{},[60,76],{w:60,d:100},/المقاس 60 × 30 م الذي ذكرته لم يُستعمل\./],
    ['أرض 50×80 مطلوب مستودع مع ورشة 10×12',{},[50,56],{w:50,d:80},/المقاس 10 × 12 م الذي ذكرته لم يُستعمل\./],
    ['مستودع كبير وساحة 90 × 20 على أرض 50×80',{},[50,56],{w:50,d:80},/المقاس 90 × 20 م الذي ذكرته لم يُستعمل/],
  ]){
    const seen=sample(text,form);
    assert.deepEqual([seen.built,seen.land],[built,land],text);assert.match(seen.line,said,text);
    assert.match(seen.line,/^لم نجد في وصفك أقسامًا تكفي لرسم مستودعك، فعرضنا .*لا من وصفك\..*اكتب ما تريده فيه، مثل: استلام من 5 أرصفة/,text);
  }
  // Once he names its parts the size of one of them is never the land's or the whole warehouse's.
  const drawn=text=>{const {meta,site}=viewer.warehouseFromText(text,30,25,{form:{}}).building;return [meta.acs_warehouse.building_rect.slice(2),[site.w,site.d]];};
  for(const [text,land,own] of [
    ['أبغى مستودع على أرض 60×100 يحتوي على:\n- غرفة تبريد 10×12\n- استلام\n- تخزين\n- شحن',[60,100],[60,76]],
    ['مستودع على أرض أبعادها 80×100 م، ويشمل المبنى:\n- مكاتب إدارية 10×12 م\n- منطقة تخزين\n- استلام\n- شحن',[80,100],[80,76]],
    ['أرض 60×90، المستودع استلام 10×20 وتخزين وشحن',[60,90],[60,66]],
    ['أرض 60×100. بداخل المستودع استلام 10×12 وتخزين وشحن ومكتب',[60,100],[60,76]],
    ['مستودع، الأرض 60×100 والمبنى 40×60، استلام وتخزين وشحن',[60,100],[40,60]],
  ]) assert.deepEqual(drawn(text),[own,land],text);
  for(const text of ['مستودع لوجستي، الأرض 60×100\nالمبنى يحتوي على:\n- تخزين 30×40\n- استلام 10×20\n- شحن','أرض 60×100، نبي بالمستودع تخزين 30×40 واستلام وشحن'])
    assert.match(caught(()=>drawn(text)).message,/^هل 30×40 م أبعاد الأرض/,text);
  assert.match(caught(()=>sample('مستودع، الأرض 40 × 60 م والمبنى 50 × 70 م')).message,/المبنى 50×70 م أكبر من الأرض 40×60 م/);
  assert.deepEqual(buildingText(viewer.warehouseModel(120,80,{exampleSite:true})).land,{w:120,d:80},'the example has its own land');
  assert.equal(local.sampleDrawn(one),'');assert.equal(local.sampleDrawn(local.apartmentFromBrief(BASE)),'');
  console.log('PASS A: a size typed without its pair is asked, and storeys a warehouse is not given are said');
}

// B · «حوش خلفي» is a yard on the plot, never a refused courtyard.
{
  const plot=read(BASE+'على قطعة أرض 28 × 34 م، بدرج مركزي وحوش خلفي');
  assert.equal(row(plot.card,'yard_rear')?.label,'الحوش الخلفي');
  assert.equal(row(plot.card,'yard_rear').value,'أرض مفتوحة خلف المبنى بعمق نحو 6 م','the yard\'s depth on this plot');
  assert.match(row(plot.card,'yard_rear').note,/نضع المبنى عند ارتداد الشارع \(3 م\) ليبقى الحوش خلفه/);
  assert.deepEqual(plot.model.meta.acs_apartment.yards.map(y=>[y.kind,y.placement]),[['rear','building_at_street_setback']]);
  const none=read(BASE+'وحوش خلفي');
  assert.ok(none.card.notDrawn.includes('الحوش الخلفي: ترسم المسودة المبنى وحده؛ يبقى الحوش في أرضك خلفه'),JSON.stringify(none.card.notDrawn));
  const front=read(BASE+'وحوش أمامي');
  assert.ok(front.card.notDrawn.some(n=>n.startsWith('الحوش الأمامي: ترسم المسودة المبنى وحده')));
  // The testers' brief: a plot too small for this layout is the honest question, not a courtyard refusal.
  const testers=caught(()=>local.apartmentFromBrief('عمارة سكنية 3 أدوار على أرض 20 × 25 م، شقتين في كل دور، بدرج مركزي وحوش خلفي'));
  assert.equal(testers.question,true,testers.message);
  assert.doesNotMatch(testers.message,/فناء|الحوش/,'the yard is not what stops it');
  // A courtyard inside the building keeps today's behaviour; a side «فناء» says exactly what was asked.
  const inner=read(fs.readFileSync('tests/fixtures/briefs/riyadh-apartment-courtyard-ar.txt','utf8'));
  assert.notEqual(row(inner.card,'courtyard')?.value,'لا يوجد','an internal courtyard is still drawn');
  assert.match(caught(()=>local.apartmentFromBrief(BASE+'بفناء جانبي')).message,/^طلبت فناءً جانبياً، ويرسم هذا التوزيع فناءً واحداً داخل المبنى/);
  // In a revision the yard is said, not refused as a courtyard.
  const base=local.apartmentFromBrief(BASE+'بدرج مركزي');
  assert.match(caught(()=>local.apartmentFromRevision('أضف حوش خلفي',base)).message,/^الحوش الخلفي: ترسم المسودة المبنى وحده، ويبقى الحوش في أرضك خلفه/);
  console.log('PASS B: a back, front or side yard is read on the plot, with its depth or as not drawn; refusals name what was asked');
}

// C · a plot too small: the simplified studio shows no fields, so it never mentions them,
// and the way on carries the visitor's own brief to the designer.
{
  const brief='عمارة سكنية 3 أدوار على أرض 20 × 25 م، شقتين في كل دور';
  const page=caught(()=>local.apartmentFromBrief(brief));
  assert.match(page.message,/في الوصف أو في الحقول/,'the 3D page has the fields');
  const studio=caught(()=>local.apartmentFromBrief(brief,{},{fields:false}));
  assert.equal(studio.designer,true);
  assert.doesNotMatch(studio.message,/الحقول|الحقل/,studio.message);
  // Review 2026-12-09: the smaller-setbacks way on names the smallest size to write.
  assert.match(studio.message,/اكتب في الوصف «عرض المبنى 18 م وعمقه 22 م»، أصغر ما يرسمه المولّد على جهازك بما طلبت، أو مقاساً آخر\./);
  const source=fs.readFileSync('public/app/ui/guest-software-studio.mjs','utf8');
  assert.ok(source.includes('apartmentFromBrief(text,{},{fields:false})'),'the studio asks without fields');
  assert.ok(source.includes('<a id="guestSoftwareDesigner" href="/?signin=1">سجّل مجانًا وصمّم بوصفك</a>'));
  const guest=fs.readFileSync('public/app/ui/guest-workspace.js','utf8');
  const transfer=fs.readFileSync('public/app/ui/guest-brief-transfer.mjs','utf8');
  assert.ok(transfer.includes("key='acs_carry_brief'")&&transfer.includes('sessionStorage.setItem(key,text)'));
  assert.ok(!transfer.includes('localStorage.setItem'));
  for(const page of [source,guest]){
    assert.ok(page.includes('carryGuestBrief(event,'));
    assert.ok(!page.includes("localStorage.setItem('acs_carry_brief'"));
  }
  console.log('PASS C: the studio asks for the size in the description, and its designer link carries the brief');
}

// D · the field names what the visitor describes.
{
  const studio=fs.readFileSync('public/app/ui/guest-software-studio.mjs','utf8'),guest=fs.readFileSync('public/app/ui/guest-workspace.js','utf8');
  assert.ok(studio.includes('<label for="descText">وصف المبنى</label>')&&!studio.includes('وصف العمارة السكنية'));
  assert.ok(studio.includes("model.meta?.type==='warehouse'?'المستودع':'المبنى'"),'a restored warehouse is not titled as an apartment building');
  assert.ok(guest.includes("if (descriptionLabel) descriptionLabel.textContent = 'وصف المبنى';"));
  console.log('PASS D: the description is labelled «وصف المبنى»');
}

// E and H · the 2D fallback names the two ways on and what each needs, and never says
// generation is unavailable; its warehouse is a simplified zone plan.
{
  const guard=fs.readFileSync('public/app/boot/engine-guard.js','utf8');
  const from=guard.indexOf("panel.innerHTML='<div class=\"guest-fallback-card\">"),to=guard.indexOf('document.body.appendChild(panel);',from);
  assert.ok(from>0&&to>from,'the fallback panel is found');
  const panel=guard.slice(from,to);
  assert.ok(panel.includes('<a id="guestFallbackLocal" href="/?guest=1&amp;new=1">مسودة مبسطة على جهازك — بدون حساب</a>'));
  assert.ok(panel.includes('<a id="guestFallbackSignin" href="/?signin=1">التصميم بالذكاء الاصطناعي — بعد تسجيل مجاني</a>'));
  assert.doesNotMatch(panel,/غير متاح/,'no sentence says generation is unavailable');
  assert.ok(guard.includes("byId('guestFallbackTitle').textContent = active === 'warehouse' ? 'مخطط مناطق مبسّط' : 'مخطط المبنى';"));
  const plan=fs.readFileSync('public/app/ui/guest-floor-plan.mjs','utf8');
  assert.ok(plan.includes("model?.meta?.type==='warehouse'?'مخطط مناطق مبسّط':'مخطط الدور'"),'the plan dialog of a warehouse says the same');
  console.log('PASS E/H: the fallback names both ways and what each needs; a warehouse is a simplified zone plan');
}

// F · an empty brief or revision is answered in Arabic, never by the browser's English.
{
  const studio=fs.readFileSync('public/app/ui/guest-software-studio.mjs','utf8'),guest=fs.readFileSync('public/app/ui/guest-workspace.js','utf8');
  const wiring=fs.readFileSync('public/app/ui/workspace-ui-wiring.js','utf8');
  assert.ok(studio.includes('<form id="guestSoftwareForm" novalidate>')&&studio.includes('<form id="guestRevisionForm" novalidate>'));
  assert.ok(studio.includes("'اكتب التعديل الذي تريده أولاً.':'اكتب وصف مبناك أولاً.'"));
  assert.ok(guest.includes('<form id="guestRevisionForm" novalidate>')&&guest.includes("revisionError.textContent = 'اكتب التعديل الذي تريده أولاً.';"));
  assert.ok(wiring.includes("if(!txt){statusEl.textContent='اكتب وصف مبناك أولاً.';"),'the 3D page says it where the visitor looks');
  console.log('PASS F: empty fields are answered in the page\'s own Arabic words');
}

// G · the landing has a way in without an account, «ارسم مسودتي» under its box, beside «أنشئ حسابًا».
{
  // FM-5: the landing is written in index.html (drawn with the first paint); FM-6: the
  // trial's scope is read with the button.
  const shell=fs.readFileSync('public/index.html','utf8');
  const labels = shell.replace(/<svg aria-hidden="true"[^>]*>[^]*?<\/svg>/g, '');
  assert.match(labels,/<textarea id="guestIntroBrief"[^>]*aria-describedby="guestIntroTrial"[^>]*>[^]*?<button id="guestIntroTry"[^>]*aria-describedby="guestIntroTrial"[^>]*>ارسم مسودتي<\/button>\s*<a id="guestIntroStart"[^>]*>أنشئ حسابًا<\/a>/);
  console.log('PASS G: «ارسم مسودتي» stands under the box, beside «أنشئ حسابًا»');
}

// I · review 26: a room size the visitor states is named in «فهمنا» beside the size the free
// draft draws, clear between the wall faces unless he said centreline (the owner's rule);
// it was dropped in silence and the kitchen drawn 5.61 × 4.78 m clear whatever was asked.
{
  const {clearRoomSize,fmt}=await import('../../public/app/core/room-dimensions.mjs');
  const reviewer='أبغى عمارة سكنية عرض المبنى ٢٦٫٥ م وعمقه ٣١٫٢ م، ثلاثة أدوار شاملة الأرضي، شقتين في كل دور.';
  const kitchenOf=model=>{const rooms=model.floors.level_0.rooms;const k=rooms.find(r=>r.id==='west_kitchen');return {rect:k.rect,clear:clearRoomSize(k,rooms,model)};};
  const plain=read(reviewer),asked=read(reviewer+' مطبخ ٥٫٧٥ × ٥٫٥٠ م صافيًا.');
  const drawn=kitchenOf(asked.model);
  assert.deepEqual(drawn,kitchenOf(plain.model),'the free draft still draws its own kitchen');
  // The drawing keeps the whole sentence; «فهمنا» shows one line and a table (UI review 2026-12-10).
  const sizesText=r=>r.model.meta.acs_apartment.understanding.not_drawn.find(item=>item.key==='room_sizes')?.text;
  assert.deepEqual(plain.card.notDrawn,[],'no size asked, nothing listed');
  assert.deepEqual(plain.card.sizes,[],'no size asked, no table');
  assert.equal(sizesText(asked),'مقاسات الغرف: طلبت المطبخ 5.75 × 5.50 م صافيًا ويُرسم '+fmt(drawn.clear[0])+' × '+fmt(drawn.clear[1])+
    ' م صافيًا. تثبّت المسودة المجانية مقاسات الغرف في كل شقة؛ لتغييرها صمّم مع المصمم بالذكاء الاصطناعي');
  assert.deepEqual(asked.card.notDrawn,[local.SIZES_LINE],JSON.stringify(asked.card.notDrawn));
  assert.deepEqual(asked.card.sizes,[{label:'المطبخ',asked:'5.75 × 5.50 م صافيًا',drawn:[fmt(drawn.clear[0])+' × '+fmt(drawn.clear[1])+' م صافيًا']}]);
  assert.deepEqual(asked.card.sizes[0].drawn,['5.61 × 4.78 م صافيًا'],'the size drawn is the clear one');
  assert.ok(asked.model.meta.acs_apartment.assumptions.some(line=>line.includes('طلبت المطبخ 5.75 × 5.50 م صافيًا')),'kept with the drawing');
  // A draft saved before the table keeps its sentence on «فهمنا».
  const older=structuredClone(asked.model);
  for(const item of older.meta.acs_apartment.understanding.not_drawn) delete item.sizes;
  assert.deepEqual(local.apartmentConfirmation(older).notDrawn,[sizesText(asked)]);
  assert.deepEqual(local.apartmentConfirmation(older).sizes,[]);
  // On the centrelines when the visitor says so, and every room asked for, the longer side first as written.
  const axis=read(reviewer+' مطبخ 5.75 × 5.50 م محوري.');
  assert.match(sizesText(axis),new RegExp('^مقاسات الغرف: طلبت المطبخ محوري 5.75 × 5.50 م ويُرسم محوري '+fmt(drawn.rect[2])+' × '+fmt(drawn.rect[3])+' م\\.'));
  assert.deepEqual(axis.card.sizes,[{label:'المطبخ',asked:'محوري 5.75 × 5.50 م',drawn:['محوري '+fmt(drawn.rect[2])+' × '+fmt(drawn.rect[3])+' م']}]);
  const two=read(reviewer+' المطبخ 2.75 × 3.50 م وغرفة النوم الرئيسية 5 × 4.5 م.');
  assert.match(sizesText(two),/^مقاسات الغرف: طلبت المطبخ 2\.75 × 3\.50 م صافيًا ويُرسم 4\.78 × 5\.61 م صافيًا، وطلبت غرفة النوم الرئيسية 5\.00 × 4\.50 م صافيًا وتُرسم [\d.]+ × [\d.]+ م صافيًا\./);
  assert.deepEqual(two.card.sizes.map(size=>[size.label,size.asked]),[['المطبخ','2.75 × 3.50 م صافيًا'],['غرفة النوم الرئيسية','5.00 × 4.50 م صافيًا']]);
  assert.deepEqual(two.card.sizes[0].drawn,['4.78 × 5.61 م صافيًا']);
  // A living room or bedrooms sized in the brief are rooms, not the building («أبعاد متعارضة للمبنى» before).
  const living=read(BASE+'الصالة 5 × 5 م، ثلاث غرف نوم 4 × 4 م');
  assert.deepEqual(living.model.site,{w:20,d:25});
  // Final audit 2026-12-11 (M-1): each drawn size names the storey or the room it is drawn for.
  assert.match(sizesText(living),/^مقاسات الغرف: طلبت الصالة 5\.00 × 5\.00 م صافيًا وتُرسم [\d.]+ × [\d.]+ م صافيًا \(الأرضي\) و[\d.]+ × [\d.]+ م صافيًا \(الأول والثاني\)، وطلبت غرف النوم 4\.00 × 4\.00 م صافيًا وتُرسم [\d.]+ × [\d.]+ م صافيًا \(غرفة نوم ١\) و[\d.]+ × [\d.]+ م صافيًا \(غرفة نوم ٢\) و[\d.]+ × [\d.]+ م صافيًا \(غرفة النوم الرئيسية\)\./);
  assert.equal(living.card.sizes[0].label,'الصالة');assert.equal(living.card.sizes[0].drawn.length,2,'one line per size drawn');
  // The building's, the land's and the courtyard's sizes are never read as a room's.
  for(const text of ['عمارة سكنية فيها صالة ومطبخ والمبنى ٢٠ × ٢٥ م، 3 أدوار',BASE+'على قطعة أرض 28 × 34 م، بدرج مركزي',BASE+'بفناء مركزي 4 × 5 م'])
    assert.ok(!read(text).card.notDrawn.some(n=>n.startsWith('مقاسات الغرف')),text);
  assert.deepEqual(read('عمارة سكنية فيها صالة ومطبخ والمبنى ٢٠ × ٢٥ م، 3 أدوار').model.site,{w:20,d:25});
  // The size the draft already has is shown as applied, not as missing.
  const same=read(reviewer+' مطبخ 5.61 × 4.78 م.');
  assert.deepEqual(same.card.notDrawn,[]);
  assert.equal(row(same.card,'size_kitchen')?.value,'5.61 × 4.78 م صافيًا، كما طلبت');
  // A revision has no card: it refuses, naming the size, as it refuses a position.
  assert.equal(caught(()=>local.apartmentFromRevision('خل المدخل من الشرق والمطبخ 5 × 4 م',plain.model)).message,
    'تثبّت المسودة المجانية مقاسات الغرف في كل شقة؛ تحديد مقاس المطبخ (5.00 × 4.00 م صافيًا) يحتاج إلى المصمم بالذكاء الاصطناعي.');
  console.log('PASS I: a room size asked for is named beside the clear size drawn, never dropped; a revision refuses it');
}

// J · final audit 2026-12-11 (M-1, AE-4, AE-5, AE-6): the card states what the brief counted,
// names what the draft does not draw, and does not list the entrance canopy it draws.
{
  const master=BASE+'كل شقة فيها غرفة نوم رئيسية وغرفتي نوم';
  for(const words of ['غرفتي نوم','غرفتين نوم','غرفتان نوم']){
    const bedrooms=row(read(master.replace('غرفتي نوم',words)).card,'bedrooms');
    assert.deepEqual([bedrooms.value,bedrooms.assumed],['3 في كل شقة',false],words);
  }
  const listed=read(master+'، ومظلة فوق المدخل، واتجاه صعود الدرج واضح، ومجاري الخدمات مجمعة، وشاشات تظليل على الواجهة الغربية، ومظلات للسيارات في الموقع.').card.notDrawn;
  assert.deepEqual(listed,['لم يُطبَّق: المظلات، اتجاه صعود الدرج، مجاري الخدمات، شاشات التظليل (ذُكر في وصفك، ولا تمثله المسودة المجانية بعد)']);
  for(const canopy of ['ومظلة فوق المدخل.','ومظلة المدخل.','ومدخل رئيسي بمظلة.'])
    assert.deepEqual(read(master+'، '+canopy).card.notDrawn,[],canopy);
  const hidden=read(master+'، وباب الشقة لا يكشف الصالة: زاوية تحجب الرؤية.').card.notDrawn.join(' ');
  assert.match(hidden,/باب الشقة الذي يحجب رؤية الصالة \(يقابل باب الشقة باب الصالة في المسودة المجانية\)/);
  console.log('PASS J: the card counts the bedrooms said, names what it does not draw, and keeps the entrance canopy it draws off the list');
}
