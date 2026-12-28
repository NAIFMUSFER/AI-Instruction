import assert from 'node:assert/strict';
import * as local from '../../public/app/core/local-apartment.mjs';
import {analyzeBrief, ruledMentions, statedFeatures, statedShapes, notDone, namesBasement, buildBriefProgram, requirementLabel,
  FEATURE_METRIC, NOT_DONE_METRICS, SHAPE_SHOWN} from '../../public/app/core/brief-program.mjs';
import {unsupportedWords} from '../../public/app/generated/unsupported-words.mjs';

// B6 (2026-12-10), «nothing dropped without a word»: «مجلس بقبة»، «سقف جملون»، «صالة دبل هايت»،
// «مشربيات»، «سكاي لايت»، «درج على شكل L» were drawn flat, plain or as the one stair ACS draws,
// and nothing said so. The page reads each in the owner's words (statedFeatures, the rows
// acs_brief_check._features reads), lists them with the shapes before a paid run (notDone), and
// the free local draft and the warehouse say them too. An uploaded plan says up front when it
// names a basement (namesBasement). Python's side and the parity are test_brief_not_done.py.
const shown=Object.fromEntries(unsupportedWords.map(f=>[f.key,f.shown]));
const said=brief=>statedFeatures(brief).map(r=>[r.label,r.expected]);

// A · each element he asks for is a row in his words; a negation, a removal or a near word is not.
{
  assert.deepEqual(said('فيلا دورين، مجلس بقبة، وسقف جملون، وصالة دبل هايت، ومشربيات على الواجهة، وسكاي لايت فوق الدرج، ودرج على شكل L'),
    [['قبة','dome'],['سقف جملون','pitched_roof'],['دبل هايت','double_height'],['مشربيات','mashrabiya'],['سكاي لايت','glass_roof'],['درج على شكل L','stair_form']]);
  assert.deepEqual(said('a villa with a domed majlis, no skylight, a double-height living room and an L-shaped staircase'),
    [['domed','dome'],['double-height','double_height'],['L-shaped staircase','stair_form']]);
  assert.deepEqual(said('مجلس بقبّة كبيرة، والقبة مزخرفة'),[['قبّة','dome']],'once per element, with his marks');
  for(const brief of ['فيلا بدون قبة ولا مشربيات، سقف غير جملوني','لا نريد قبة','بدون قبة أو مشربية','قبة مستقبلاً',
    'احذف القبة وأضف مجلسًا','remove the skylight','مبنى بارتفاع دورين','غرفة مراقبة','مسبح وحديقة وبوابة','فيلا بقبو'])
    assert.deepEqual(said(brief),[],brief+' asks for none');
  const rows=statedFeatures('مجلس بقبة وسقف جملون');
  assert.deepEqual(rows.map(r=>[r.id,r.metric,r.source,r.confirmed,r.shown]),
    [['brief-unsupported',FEATURE_METRIC,'requested',true,shown.dome],['brief-unsupported-2',FEATURE_METRIC,'requested',true,shown.pitched_roof]]);
  assert.equal([...'مجلس بقبة وسقف جملون'].slice(rows[1].source_span.start,rows[1].source_span.end).join(''),'سقف جملون');
  for(const f of unsupportedWords) assert.doesNotMatch(f.shown.replace('ACS',''),/[A-Za-z]/,f.key+' says it in plain Arabic');
  console.log('PASS A: «قبة»، «سقف جملون»، «دبل هايت» are rows in his words; «بدون قبة»، «احذف القبة»، «مراقبة» are not');
}

// A planned provision is disclosed before starting, separately from a pool needed now.
{
  for (const [brief,label] of [['تأسيس حمام سباحة','تأسيس حمام سباحة'],['تأسيس مسبح 4×8','تأسيس مسبح'],
    ['بدون مسبح الآن مع تأسيس مسبح','تأسيس مسبح'],['حجز مساحة للمسبح','حجز مساحة للمسبح']]) {
    const program=buildBriefProgram({brief,type:'residential',width:'20',depth:'25',levels:'1',rows:[]});
    assert.deepEqual(notDone(program.requirements), [{label,shown:shown.pool_preparation}]);
  }
  assert.deepEqual(ruledMentions('بدون مسبح الان مع تاسيس مسبح').map(m=>m.state), ['ruled','neutral']);
  assert.deepEqual(ruledMentions('بدون تاسيس مسبح').map(m=>m.state), ['neutral']);
  for (const brief of ['بدون تأسيس مسبح','تجهيز مسبح','مسبح 4×8']) assert.deepEqual(said(brief),[]);
  for (const brief of ['لا أريد دور أرضي مصمم يتحمل دور أول مستقبلاً','ما أبي دور أرضي مصمم يتحمل دور أول مستقبلاً'])
    assert.equal(analyzeBrief(brief).candidates.some(r=>r.metric==='level_count'),false);
  for (const [brief,n] of [['دور أرضي مصمم يتحمل دور أول مستقبلاً',1],['دور أرضي وأول',2]])
    assert.deepEqual(analyzeBrief(brief).candidates.filter(r=>r.metric==='level_count').map(r=>r.expected),[n]);
}

// B · before a paid run the page lists, once each, the shapes and elements it will not draw.
{
  const brief='فيلا سكنية على أرض 20 × 25 م، دورين، مجلس بقبة وواجهة نصف دائرية، وصالة دبل هايت.';
  const program=buildBriefProgram({brief,type:'residential',width:'20',depth:'25',levels:'2',rows:[]});
  assert.deepEqual(notDone(program.requirements),[{label:'واجهة نصف دائرية',shown:SHAPE_SHOWN},
    {label:'قبة',shown:shown.dome},{label:'دبل هايت',shown:shown.double_height}]);
  assert.deepEqual(program.requirements.filter(r=>r.metric===FEATURE_METRIC).map(requirementLabel),['قبة','دبل هايت'],'the card names each in his words');
  assert.deepEqual(NOT_DONE_METRICS,['stated_shape',FEATURE_METRIC]);
  assert.deepEqual(notDone([...program.requirements,...program.requirements]),notDone(program.requirements),'once each');
  assert.deepEqual(notDone(buildBriefProgram({brief:'فيلا سكنية على أرض 20 × 25 م، دورين، بدون قبة.',type:'residential',
    width:'20',depth:'25',levels:'2',rows:[]}).requirements),[],'nothing to say, nothing listed');
  assert.deepEqual(notDone(null),[]);
  console.log('PASS B: the list before a paid run is «واجهة نصف دائرية»، «قبة»، «دبل هايت», each once');
}

// C · an uploaded plan is told up front when the brief names a basement; «بدون قبو» does not.
{
  for(const brief of ['فيلا دورين مع قبو','الدور الأرضي والأول والبدروم','سرداب للتخزين','فيلا دورين مع بيسمنت','a villa with a basement'])
    assert.equal(namesBasement(brief),true,brief);
  for(const brief of ['فيلا دورين بدون قبو','فيلا دورين بدون بيسمنت','لا نريد قبو ولا ملحق','فيلا دورين وملحق','قبة في المجلس',''])
    assert.equal(namesBasement(brief),false,brief);
  console.log('PASS C: «مع قبو» is said before the plan is read; «بدون قبو» is not');
}

// D · the free local draft and the warehouse say it too, and a revision asking for one is refused with why.
{
  const BASE='عمارة سكنية 3 أدوار، عرض المبنى 20 م وعمقه 25 م، شقتين في كل دور';
  const asked=local.apartmentConfirmation(local.apartmentFromBrief(BASE+'، مدخل بقبة ومشربيات على الواجهة',{},{}));
  assert.deepEqual(asked.notDrawn.filter(n=>n.includes('غير مدعوم')),['«قبة»: '+shown.dome,'«مشربيات»: '+shown.mashrabiya],JSON.stringify(asked.notDrawn));
  const poolNotes=s=>local.apartmentConfirmation(local.apartmentFromBrief(BASE+'، '+s,{},{})).notDrawn.filter(n=>n.includes('مسبح'));
  assert.deepEqual(poolNotes('تأسيس مسبح'),['«تأسيس مسبح»: '+shown.pool_preparation]);
  assert.deepEqual(poolNotes('بدون تأسيس مسبح'),[]);
  assert.deepEqual(poolNotes('بدون مسبح الآن مع تأسيس مسبح'),['«تأسيس مسبح»: '+shown.pool_preparation]);
  assert.deepEqual(poolNotes('مسبح وتأسيس مسبح'),['«تأسيس مسبح»: '+shown.pool_preparation,'مسبح: لا ترسمه المسودة المجانية']);
  const plainModel=local.apartmentFromBrief(BASE,{},{});
  assert.deepEqual(local.apartmentConfirmation(plainModel).notDrawn.filter(n=>n.includes('غير مدعوم')),[]);
  let refused;
  try{local.apartmentFromRevision('أضف قبة للمدخل',plainModel);}catch(error){refused=error;}
  assert.equal(refused?.code,'LOCAL_APARTMENT_UNSUPPORTED');
  assert.equal(refused.message,'طلبتَ «قبة»، وهذا لا يرسمه ACS بعد، فلا يُرسم في المسودة المجانية. يمكنك في هذا التعديل تغيير الفناء الداخلي أو جهة المدخل.');
  const viewer=await import('../../public/app/core/viewer.js');
  const brief='مستودع جملون، المبنى 60×40 م، رصيف استلام شمالي وشحن جنوبي، تخزين بالتات';
  const said=viewer.warehouseFromText(brief,60,40,{shapes:[...statedShapes(brief),...statedFeatures(brief)]});
  assert.ok(said.added.includes('«جملون»: '+shown.pitched_roof+'.'),JSON.stringify(said.added));
  console.log('PASS D: the free draft lists «قبة» and «مشربيات»; «أضف قبة» is refused saying why; the warehouse says «جملون»');
}
