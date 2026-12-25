// The failure card's words (#cwLastFailure) that need nothing of the page: the way on
// after a written edit that changed nothing or a plan read that failed, and FB-15's
// «needs repair» card. Kept apart from connected-workspace.mjs (its size cap) and
// imported by it.

export const UNCHANGED_NEXT='لطلب تغيير: اذكر الغرفة ودورها وما تريد فيها بالأرقام، مثل «وسّع المجلس في الدور الأرضي إلى 5 × 6 م» أو «انقل باب المطبخ إلى جداره الشرقي». ما يطابقه المخطط الآن لا يحتاج طلبًا.';
// What the reply found decides the way on (live QA 2026-12-02, C-4/V-1: the owner
// had named the room and the size; «اذكر الغرفة والمقاس» repeated them). Without
// a finding (an older receipt) the general advice stays.
export const UNCHANGED_NEXT_BY={
  already_done:'الخطوة التالية: لا يلزمك طلب آخر لهذا؛ المخطط فيه ما طلبته بحسب رد الذكاء الاصطناعي. إن رأيت غير ذلك فصف ما تراه ناقصًا في المخطط نفسه: أين هو وما الذي ينقصه.',
  no_space:'الخطوة التالية: المكان لا يتسع لما طلبته. اطلب مقاسًا أصغر قليلًا، أو اطلب تصغير غرفة مجاورة تسمّيها لتتسع له.',
  not_possible:'الخطوة التالية: الطلب كما كتبته لا يمكن تنفيذه للسبب المذكور. اطلب بديلًا يتجنبه، مثل موضع آخر أو جدار آخر.',
  // Launch test round 4 (L4-2): the reply could not tell which room was meant (two
  // flats' kitchens on one storey). The way on names the room as the plan does.
  unclear:'الخطوة التالية: سمِّ الغرفة كما تظهر في المخطط وفي «الغرف والمساحات»، ومعها شقتها ودورها، مثل «وسّع مطبخ الشقة 1 في الدور الأول إلى 4 × 3 م». أو اضغط الغرفة في المخطط وغيّر مقاسها مباشرة بلا طلب للذكاء الاصطناعي.'};
// A plan read that failed is about the drawing, never the brief (live QA 2026-11-30).
export const PLAN_READ_AGAIN='أعد قراءة المخطط';
export const PLAN_READ_NEXT={
  PLAN_SOURCE_GEOMETRY_INCOMPLETE:'الخطوة التالية: المشكلة في قراءة الصورة لا في وصفك. ارفع صورة أوضح للمخطط (مقصوصة على الرسم، بلا أجزاء من صفحات أخرى)، أو اختر «أعرف طول عنصر واحد في الرسم» بطول تعرفه، ثم أعد القراءة.',
  PLAN_SOURCE_READ_MALFORMED:'الخطوة التالية: المشكلة في قراءة الصورة لا في وصفك. أعد القراءة بعد قليل؛ الملف محفوظ ولا يلزمك رفعه من جديد.',
};

// FB-15: a quick generation whose saved draft its own review blocks never ends as a
// success. The job ends FAILED with PLAN_NEEDS_REPAIR and the draft's revision_id (the
// server's outcome «needs_repair»): the draft is a new version in the list that cannot
// be approved. The card says that, lists what blocks it in plain Arabic (the review's
// own words, or the finding's name when a row has none), says what to do next, and
// that the attempt was not counted against the generation limit.
export const REPAIR_TITLE='حُفظ المخطط مسودة تحتاج إصلاحًا';
export const REPAIR_KEPT='المسودة محفوظة نسخةً جديدة في قائمة النسخ ومفتوحة الآن، ولا تُعتمد قبل إصلاح ما في القائمة أدناه.';
export const REPAIR_NEXT='الخطوة التالية: صحّح ما في القائمة من محرر الغرف أو بتعديل بالكتابة، أو عدّل وصفك وأعد التوليد.';
export const REPAIR_UNCOUNTED=' لا تُحسب من حد التوليد أول محاولتين كهذه في اليوم.';
// A finding he settles in the review with no new request (a proposed room size, a value he
// may take as designed, a room he may accept as it is): the server marks it «decision».
export const REPAIR_DECIDE=' وما يقبل قرارك في القائمة (مثل مقاس مقترح) تقبله من ملاحظات المراجعة بلا طلب جديد.';
export const REPAIR_LIST='ما يمنع اعتماد المسودة:';
const REPAIR_OTHER='ملاحظة أخرى تمنع الاعتماد؛ تفاصيلها في ملاحظات المراجعة.';
const REPAIR_REASON='وجدت مراجعة ACS في المخطط ما يمنع اعتماده.';
const arabic=text=>typeof text==='string'&&/[\u0600-\u06FF]/.test(text);
export const needsRepair=job=>job?.outcome==='needs_repair'&&typeof job.revision_id==='string';
// One plain line per blocking finding, at most twelve, as the server lists them.
export function repairLines(job,names={}){
  return (Array.isArray(job?.blocking)?job.blocking:[]).slice(0,12)
    .map(b=>(arabic(b?.message)&&b.message.length<=400?b.message:'')||names[b?.code]||REPAIR_OTHER);
}
// The findings past the list, counted (the server lists at most twelve, each kind first).
export function moreLine(n){
  const what=n===1?'وملاحظة أخرى تمنع الاعتماد':n===2?'وملاحظتان أخريان تمنعان الاعتماد':n<=10?'و'+n+' ملاحظات أخرى تمنع الاعتماد':'و'+n+' ملاحظة أخرى تمنع الاعتماد';
  return what+'، كلها في ملاحظات المراجعة.';
}
// The card for a needs-repair job, filled through the page's own $ and el. False when
// the job is not one (the page's other failures keep their card).
export function repairCard(job,$,el,when='',names={}){
  if(!needsRepair(job))return false;
  $('cwLastFailureTitle').textContent=REPAIR_TITLE+when;
  const adopt=$('cwLastFailureAdopt');if(adopt)adopt.hidden=true;
  $('cwLastFailureReason').textContent=arabic(job.error_message)&&job.error_message.length<=600?job.error_message:REPAIR_REASON;
  $('cwLastFailureKept').textContent=REPAIR_KEPT;
  const decide=(Array.isArray(job.blocking)?job.blocking:[]).some(b=>b?.decision===true);
  $('cwLastFailureNext').textContent=REPAIR_NEXT+(decide?REPAIR_DECIDE:'')+(job.counted===false?REPAIR_UNCOUNTED:'');
  $('cwLastFailureRetry').textContent='العودة إلى الوصف';
  const box=$('cwLastFailureFiles'),lines=repairLines(job,names);
  box.replaceChildren();
  if(lines.length){
    el('p',REPAIR_LIST,box);const list=el('ul',null,box,'cw-last-failure-list');for(const line of lines)el('li',line,list);
    const more=(Number.isInteger(job.blocking_total)?job.blocking_total:0)-lines.length;if(more>0)el('li',moreLine(more),list);
  }
  box.hidden=!lines.length;
  return true;
}
// What a finished job event adds to the card's record: the draft, its list, the count,
// and the draft as the revision the card is about (it goes once the head moves past it).
export function repairRecord(job){
  return needsRepair(job)?{revision_id:job.revision_id,reference_revision_id:job.revision_id,
    blocking:Array.isArray(job.blocking)?job.blocking:[],blocking_total:Number.isInteger(job.blocking_total)?job.blocking_total:0,
    counted:job.counted===false?false:null}:{};
}
