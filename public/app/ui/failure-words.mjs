// The failure card's words (#cwLastFailure): what failed, the way on, the button, FB-15's
// «needs repair» card. The reason and the kind of way on are the server's
// (acs_failure_words.py: error_message and way), one table for every code: no list of codes
// is kept here but for what a read plan and an edit's own findings say.
import {trialLimit,trialUsedUp} from './building-type.mjs';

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
// What was only read in his words is asked once before approval (ui/approval-differences.mjs): it stops nothing.
export const REPAIR_ASKED='وهذه فروق عن وصفك كما قرأناه. لا تمنع الاعتماد، وتقرؤها قبله:';
const REPAIR_ASKED_OTHER='فرق آخر عن وصفك؛ تفاصيله في «اعتماد المخطط».';
const REPAIR_OTHER='ملاحظة أخرى تمنع الاعتماد؛ تفاصيلها في ملاحظات المراجعة.';
const REPAIR_REASON='وجدت مراجعة ACS في المخطط ما يمنع اعتماده.';
const arabic=text=>typeof text==='string'&&/[\u0600-\u06FF]/.test(text);

const FAILED_WHAT={design:'لم يكتمل التصميم الكامل بالذكاء',generate:'لم يكتمل التوليد السريع',read_plan:'لم تكتمل قراءة المخطط المرفوع',chat_edit:'لم يكتمل التعديل بالكتابة'};
// A design too large to save as one version, under any of the codes the save
// refuses it with (live QA 2026-11-30: a hospital's INPUT_LIMIT offered «صمّم مرة
// أخرى», the same paid run again): the way on is a first phase, never a retry.
const SIZE_REFUSALS=new Set(['DESIGNER_BUILDING_TOO_LARGE','INPUT_LIMIT','STORE_INPUT_LIMIT','REVIEW_VIEW_LIMIT']);
const tooLarge=job=>job?.kind==='design'&&SIZE_REFUSALS.has(job.error_code);
// A written edit the model answered with the same plan (live QA 2026-11-30): often
// right, since the plan already did what was asked. A notice, not a failure, and
// the way on is how to word a change, never «أرسله مرة أخرى» (another paid request).
const unchangedEdit=job=>job?.kind==='chat_edit'&&job.error_code==='CHAT_EDIT_NO_CHANGE';
// «مقاس مقترح» (live QA 2026-12-02, C-4): a room that did not fit at the size asked,
// offered at the nearest size that does; taken from the card, with no new AI request.
export const proposedEdit=job=>job?.kind==='chat_edit'&&job.error_code==='CHAT_EDIT_PROPOSED_SIZE'&&!!job.proposal&&!job.proposal.adopted_revision_id;
export const isNotice=job=>unchangedEdit(job)||proposedEdit(job);
export const failureTitle=job=>unchangedEdit(job)?'لم يتغيّر المخطط بطلبك الأخير':proposedEdit(job)?'مقاس مقترح بانتظار موافقتك':needsRepair(job)?REPAIR_TITLE:FAILED_WHAT[job.kind];
export function failureReason(job){
  const text=arabic(job?.error_message)&&job.error_message.length<=600?job.error_message:'';
  return text||(job?.kind==='design'?'لم يكتمل التصميم.':job?.kind==='chat_edit'?'تعذّر إكمال التعديل.':'تعذّر إكمال التوليد.');
}
// The server's word for the way on (acs_failure_words.WAYS), said for what was asked. A fault of
// ours never sends him back to what he wrote, and a locked room is unlocked, not paid for again.
const UNLOCK='ألغِ القفل من المخطط (اضغط الغرفة ثم «إلغاء قفل الغرفة»)';
const WAY_ON={
  chat_edit:{wait:'أرسل التعديل نفسه لاحقًا؛ لا يلزمك تغييره.',
    again:'أرسل التعديل مرة أخرى كما هو؛ لا يلزمك تغييره.',
    // A reply the AI did not get through (live QA 2026-12-02: P-3's unusable reply, A-3's timeout).
    shorter:'أرسل الطلب مرة أخرى، ويفضَّل أن تقسمه إلى طلبات أقصر: تغيير واحد أو غرفة واحدة في كل طلب.',
    latest:'افتح آخر نسخة من مخططك، ثم أرسل التعديل عليها.',
    unlock:UNLOCK+' ثم أرسل التعديل، أو اطلب تغييرًا لا يمسّ المقفل.',
    edit:'راجع طلب التعديل وأرسله مرة أخرى.'},
  read_plan:{wait:'أعد قراءة المخطط المحفوظ لاحقًا؛ الملف الأصلي محفوظ ولا يلزمك تغيير وصفك.',
    again:'أعد قراءة المخطط المحفوظ؛ الملف الأصلي محفوظ ولا يلزمك تغيير وصفك.',
    latest:'افتح آخر نسخة من مخططك، ثم أعد قراءة المخطط المحفوظ.',
    unlock:UNLOCK+' ثم أعد قراءة المخطط المحفوظ.',
    edit:'أعد قراءة المخطط المحفوظ؛ الملف الأصلي محفوظ ولا يلزمك تغيير وصفك.'},
  brief:{wait:'حاول مرة أخرى لاحقًا بالوصف نفسه؛ لا يلزمك تغيير شيء.',
    again:'أرسل الطلب مرة أخرى بالوصف نفسه؛ لا يلزمك تغيير شيء.',
    latest:'افتح آخر نسخة من مخططك، ثم أعد الطلب بالوصف نفسه.',
    unlock:UNLOCK+' ثم أعد الطلب، أو اكتب ما تريد تغييره في «تعديل بالكتابة» فيبقى المقفل كما هو.',
    edit:'راجع وصفك في خانة الوصف ثم حاول مرة أخرى.'},
};
function wayOn(job,state){
  if(tooLarge(job))return 'اكتب في خانة الوصف المرحلة الأولى وحدها (جناحًا أو مجموعة أدوار) ثم صمّمها، ثم المراحل التالية بالطريقة نفسها.';
  if(job.beyond_quick&&state?.designer_enabled===true)return 'اضغط «صمّم المشروع بالكامل» بالوصف نفسه.';
  if(job.can_resume)return 'استأنف المراحل المحفوظة (طلبات جديدة للذكاء الاصطناعي)، أو راجع طلبك وحاول مرة أخرى.';
  if(proposedEdit(job))return 'اعتمد المقاس المقترح لنحفظه نسخة جديدة دون طلب جديد للذكاء الاصطناعي، أو اكتب تعديلًا آخر.';
  // Launch test round 4 (L4-3): the AI's plan failed the geometry check; the way on.
  if(job.kind==='chat_edit'&&job.error_code==='INVALID_GEOMETRY')return 'اطلب تغييرًا واحدًا في كل مرة، وسمِّ الغرفة ودورها وشقتها كما في المخطط. ولتغيير مقاس غرفة بلا طلب للذكاء الاصطناعي اضغطها في المخطط واكتب مقاسها.';
  const said=WAY_ON[job.kind]||WAY_ON.brief;
  return said[job.way]||said.edit;
}
// ``state`` is the project's: an account with no design left is told so in place of another try.
export function failureNext(job,state){
  if(job.kind==='read_plan'&&PLAN_READ_NEXT[job.error_code])return PLAN_READ_NEXT[job.error_code];
  if(unchangedEdit(job))return UNCHANGED_NEXT_BY[job.outcome]||UNCHANGED_NEXT;
  // Phone QA 2026-12-08 (FV-2): a size the reply reached only past the building line
  // or outside the building was not saved; the way on is a smaller size or a neighbour.
  if(job.kind==='chat_edit'&&job.error_code==='CHAT_EDIT_OUTSIDE_FOOTPRINT')return UNCHANGED_NEXT_BY.no_space;
  return 'الخطوة التالية: '+(noDesignLeft(job,state)||wayOn(job,state))+designCount(job,state);
}
const noDesignLeft=(job,state)=>job?.kind==='design'?trialUsedUp(state):'';
// Audit UXD-09: whether a failed design used one of the account's designs, as the server
// counts it. A use is told to the accounts the limit holds, an attempt that is not counted to
// everyone; it is the whole trial's unless designer_limit_scope says 'day'.
function designCount(job,state){
  if(job?.kind!=='design'||typeof job.counted!=='boolean'||job.counted&&!trialLimit(state))return '';
  const words=state?.designer_limit_scope==='day'?'تصاميمك اليومية':'تصاميم الفترة التجريبية';
  return job.counted?' حُسبت هذه المحاولة من '+words+'.':' هذه المحاولة لا تُحسب من '+words+'.';
}
// The card's button. «صمّم مرة أخرى» only where another try can be answered.
export const designsAgain=(job,state)=>job?.kind==='design'&&!tooLarge(job)&&job.way!=='wait'&&!noDesignLeft(job,state);
export const retryLabel=(job,state)=>proposedEdit(job)?'اكتب تعديلًا آخر':job.kind==='chat_edit'?'العودة إلى التعديل'
  :job.kind==='read_plan'?PLAN_READ_AGAIN:designsAgain(job,state)?'صمّم مرة أخرى':tooLarge(job)&&!noDesignLeft(job,state)?'اكتب وصف المرحلة الأولى':'العودة إلى الوصف';
// The status line once the button brought him back to his words. `button`: the words on the design
// button now; `words`: whether the box holds a description (a design may start from his plan alone).
export function retryStatus(job,state,{button='صمّم المشروع بالكامل',words=true}={}){
  if(noDesignLeft(job,state))return noDesignLeft(job,state);
  if(tooLarge(job))return 'اكتب وصف المرحلة الأولى من المبنى؛ وصفك السابق كاملًا في الخانة لتأخذ منه.';
  const plan=job.kind==='design'&&!words;
  if(job.way==='wait')return plan?'مخططك محفوظ في مشروعك، ولم يكن التوقف بسببه. حاول لاحقًا بالمخطط نفسه.':'وصفك محفوظ في خانة الوصف، ولم يكن التوقف بسببه. حاول لاحقًا بالوصف نفسه.';
  const press=job.kind==='design'?'اضغط «'+button+'»':'حاول مرة أخرى';
  if(plan)return job.way==='again'?'مخططك محفوظ في مشروعك. '+press+' بالمخطط نفسه؛ لا يلزمك تغيير شيء.':'راجع مخططك ثم '+press+'.';
  return 'وصفك في خانة الوصف. '+(job.way==='again'?press+' بالوصف نفسه؛ لا يلزمك تغيير شيء.':'راجعه ثم '+press+'.');
}
export const needsRepair=job=>job?.outcome==='needs_repair'&&typeof job.revision_id==='string';
// One plain line per blocking finding, at most twelve, as the server lists them; ``asked``: the
// lines he only reads before he approves, listed apart, as many.
export function repairLines(job,names={},asked=false){
  return (Array.isArray(job?.blocking)?job.blocking:[]).filter(b=>(b?.asked===true)===asked).slice(0,12)
    .map(b=>(arabic(b?.message)&&b.message.length<=400?b.message:'')||names[b?.code]||(asked?REPAIR_ASKED_OTHER:REPAIR_OTHER));
}
// The findings past the list, counted (the server lists at most twelve, each kind first).
// ``mixed``: some of them may be asked only, so they are not said to stop the approval.
export function moreLine(n,mixed=false){
  if(mixed)return 'و'+(n===1?'واحدة أخرى':n===2?'اثنتان أخريان':n+' أخرى')+' في ملاحظات المراجعة و«اعتماد المخطط».';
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
  const decide=(Array.isArray(job.blocking)?job.blocking:[]).some(b=>b?.decision===true&&b.asked!==true);
  $('cwLastFailureNext').textContent=REPAIR_NEXT+(decide?REPAIR_DECIDE:'')+(job.counted===false?REPAIR_UNCOUNTED:'');
  $('cwLastFailureRetry').textContent='العودة إلى الوصف';
  const box=$('cwLastFailureFiles'),lines=repairLines(job,names),asked=repairLines(job,names,true);
  box.replaceChildren();
  if(lines.length){
    el('p',REPAIR_LIST,box);const list=el('ul',null,box,'cw-last-failure-list');for(const line of lines)el('li',line,list);
    const more=(Number.isInteger(job.blocking_total)?job.blocking_total:0)-lines.length-asked.length;if(more>0)el('li',moreLine(more,asked.length>0),list);
  }
  if(asked.length){el('p',REPAIR_ASKED,box);const list=el('ul',null,box,'cw-last-failure-list');for(const line of asked)el('li',line,list);}
  box.hidden=!lines.length&&!asked.length;
  return true;
}
// What a finished job event adds to the card's record: the draft, its list, the count,
// and the draft as the revision the card is about (it goes once the head moves past it).
export function repairRecord(job){
  return needsRepair(job)?{revision_id:job.revision_id,reference_revision_id:job.revision_id,
    blocking:Array.isArray(job.blocking)?job.blocking:[],blocking_total:Number.isInteger(job.blocking_total)?job.blocking_total:0,
    counted:job.counted===false?false:null}:{};
}
