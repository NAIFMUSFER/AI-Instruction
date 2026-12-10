import assert from 'node:assert/strict';
import * as local from '../../public/app/core/local-apartment.mjs';
import {statedShapes, SHAPE_SHOWN} from '../../public/app/core/brief-program.mjs';

// Stage 1 of shapes (2026-12-10): the visitor's FREE local draft draws every wall straight,
// and a curved or angled shape his brief states («مجلس بواجهة نصف دائرية»، «جدار مائل»،
// «مستودع بسقف مائل») came out rectangular without a word. Each shape is now said in his own
// words: the apartment's card lists it under what the draft does not draw, a revision that
// asks for one is refused with the reason, and the warehouse's report says it. The rows and
// the review's note are test_brief_shape_words.py.
const BASE='عمارة سكنية 3 أدوار، عرض المبنى 20 م وعمقه 25 م، شقتين في كل دور، ';
const read=(text,options)=>{const model=local.apartmentFromBrief(text,{},options);return {model,card:local.apartmentConfirmation(model)};};
const shapesOf=card=>card.notDrawn.filter(n=>n.includes('يرسم ACS حاليًا'));
const caught=fn=>{try{fn();}catch(error){return error;}assert.fail('expected a refusal');};
const STRAIGHT=': يرسم ACS حاليًا الجدران مستقيمة ومتعامدة فقط';

// A · the apartment lists each shape he asked for, in his words, and draws as before.
{
  const asked=read(BASE+'مجلس بواجهة نصف دائرية، وجدار مائل في الصالة'),plain=read(BASE.replace(/، $/,''));
  assert.deepEqual(shapesOf(asked.card),['«مجلس بواجهة نصف دائرية»'+STRAIGHT,'«جدار مائل»'+STRAIGHT],JSON.stringify(asked.card.notDrawn));
  assert.deepEqual(shapesOf(plain.card),[]);
  assert.equal(JSON.stringify(asked.model.floors),JSON.stringify(plain.model.floors),'the draft is drawn as it always is');
  const studio=read(BASE+'مجلس بواجهة نصف دائرية',{fields:false});
  assert.deepEqual(shapesOf(studio.card),['«مجلس بواجهة نصف دائرية»'+STRAIGHT],'the studio\'s draft says it too');
  for(const said of ['بدون جدران مائلة','قريب من الدائري الشمالي','مجلس بأقواس','على أرض زاوية'])
    assert.deepEqual(shapesOf(read(BASE+said).card),[],said+' is not a shape');
  console.log('PASS A: «مجلس بواجهة نصف دائرية» is listed as not drawn, in his words; a road, an arch or a negation is not');
}

// B · a revision that asks for a shape is refused with the reason, before anything is drawn.
{
  const {model}=read(BASE.replace(/، $/,''));
  const refused=caught(()=>local.apartmentFromRevision('اجعل المجلس دائري',model));
  assert.equal(refused.code,'LOCAL_APARTMENT_UNSUPPORTED');
  assert.equal(refused.message,'طلبتَ «المجلس دائري»، ويرسم ACS حاليًا الجدران مستقيمة ومتعامدة فقط، فلا يُرسم هذا الشكل في المسودة المجانية. '
    +'يمكنك في هذا التعديل تغيير الفناء الداخلي أو جهة المدخل.');
  assert.doesNotMatch(refused.message.replace('ACS',''),/[A-Za-z]/,'plain Arabic');
  console.log('PASS B: «اجعل المجلس دائري» is refused in plain Arabic, saying why');
}

// C · the warehouse's report says it with its other assumptions (the page reads the shapes and passes them).
{
  const viewer=await import('../../public/app/core/viewer.js');
  const brief='مستودع، المبنى 60×40 م، رصيف استلام شمالي وشحن جنوبي، تخزين بالتات';
  const roofed=viewer.warehouseFromText(brief+'، بسقف مائل',60,40,{shapes:statedShapes(brief+'، بسقف مائل')});
  const plain=viewer.warehouseFromText(brief,60,40,{shapes:statedShapes(brief)});
  assert.ok(roofed.added.includes('«سقف مائل»: '+SHAPE_SHOWN+'.'),JSON.stringify(roofed.added));
  assert.deepEqual(roofed.added.filter(a=>!plain.added.includes(a)),['«سقف مائل»: '+SHAPE_SHOWN+'.'],'nothing else changes');
  assert.deepEqual(statedShapes(brief),[]);
  console.log('PASS C: a warehouse «بسقف مائل» says it is drawn with straight walls');
}
