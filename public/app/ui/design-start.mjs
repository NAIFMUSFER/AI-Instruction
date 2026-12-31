// The free reading said before a full design starts (#cwPaidConfirm): what the review will hold
// it to, what ACS will not do, and what ACS doubts in the description. Kept apart from
// connected-workspace.mjs (its size cap) and imported by it.

// Round 5 (2026-12-07): the confirmation said «سنراجع التصميم على ما ذكرته: عدد
// الأدوار 3», while the review also held the plot, the flats on each floor and the
// lift it read in the brief. The server lists every row the review will hold
// (design_rows: no job, no paid call), the confirmation names each, and says the rest
// of the brief reaches the designer as written. Without the server's answer,
// the rows the page read itself are named.
import {isUnheld,requirementLabel,statedText,unheldText} from '../core/brief-program.mjs';

// What was read in his words never stops an approval: each difference is shown to him before it
// (ui/approval-differences.mjs). What he typed in a box is held.
const HELD_LEAD='سنقارن التصميم بما قرأناه في وصفك، ونعرض عليك كل فرق قبل الاعتماد:';
const HELD_REST='وبقية ما في وصفك يصل إلى المصمم كما كتبته';
const HELD_NONE='لم نقرأ في وصفك رقمًا أو عنصرًا نراجع التصميم عليه آليًا؛ يصل وصفك كله إلى المصمم كما كتبته';
// Beside an uploaded plan with no description there are only his boxes, and nothing says «وصفك».
const HELD_BOXES='سنراجع التصميم على ما كتبته في الخانات، ونعرض عليك كل فرق قبل الاعتماد:';
const BOXES_ONLY='يصل ما كتبته في الخانات إلى المصمم، ولا يُراجَع التصميم عليه آليًا.';
// The whole description is read again against a new design (acs_brief_judge.py), not against one
// from an uploaded plan or a quick run; a reading that fails leaves the design as it is.
const READ_AGAIN='، ثم يقارن الذكاء الاصطناعي التصميم بوصفك كله إن تيسّر، ويعرض لك النتيجة بندًا بندًا.';
const NOT_READ='، ولا يُراجَع التصميم عليه آليًا.';

// Owner 2026-12-24: «المفروض الذكاء يفهم الطلب ويحلل وينفذ». What a word rule doubts in a
// description (two sizes that differ, a count for the building or for each floor, rooms larger
// than the land) stopped the start until the sentence was rewritten. It is now said once, beside
// the way back to the description, and he may start all the same (``as_written``): the designer
// reads the whole description, settles the doubt and writes how he read it.
export const DOUBT_LEAD='لاحظنا في وصفك:';
export const DOUBT_NEXT='عدّل وصفك إن أردت، أو ابدأ الآن: يقرأ الذكاء الاصطناعي وصفك كله ويحسم هذا بنفسه، ثم يكتب لك ما فهمه في افتراضات التصميم.';
export const START_AS_WRITTEN='ابدأ ودع الذكاء يفهم وصفي';
export const EDIT_DOUBT='أعدّل وصفي';
// Said with a doubt that the land does not hold what he asked: starting is his yes to smaller sizes.
export const DOUBT_SIZES='إن بدأت الآن ولم تتسع الأرض لمقاس ذكرته، ننفّذ أقرب مقاس ممكن ونكتب لك كل مقاس تغيّر وسببه.';
// A doubt about a box of step 1: the row is what he typed (buildStatedProgram), not what the AI settles.
const BOXED=/الحقل|الحقول|حقل عدد|الأدوار المؤكد/,BOX_HOLDS='أما ما كتبته في الخانات فنأخذ به ونراجع التصميم عليه: ';
const SIZES=/لن نصغّر غرفة|لن نقلّص المبنى|لا تترك مساحة بناء/;
// The quick generator reads the boxes themselves (its land block and its rows), so a box that says
// otherwise than the description is asked about, never a stop (second check, 26 Dec 2026).
const QUICK_NEXT='صحّح الوصف أو الخانة إن أردت، أو ابدأ الآن: يأخذ التوليد السريع بما في الخانات.';
const QUICK_START='ابدأ بما في الخانات';
// more: what else his boxes did (typedNote).
export const quickDoubts=(said,more='')=>said.length||more?{said,doubts:shownOnce(said),next:QUICK_NEXT,start:QUICK_START,more}:null;
// Written for a refusal, a doubt also says that nothing started, what to correct first and that
// ACS will not shrink a room. Here the choice stands under it (DOUBT_NEXT, DOUBT_SIZES), so those
// sentences are left out; one that is nothing else stays whole.
const REFUSAL=/^(?:إن كان كذلك فاجعل |لم يبدأ (?:التصميم|التوليد)|لن نصغّر غرفة|لن نقلّص المبنى|راجع |صحّح |وضّح |عدّل |حدّد |أبقِ |اكتب العرض)|(?:قبل (?:التصميم|البدء|المتابعة)|ثم أعد الطلب|ثم تابع)\.$/;
const doubtText=text=>{
  const said=text.trim().replace('أضف إلى وصفك إجابة سؤال واحد على الأقل ثم أعد الطلب:','أسئلة تفيد التصميم:');
  return said.split(/(?<=[.؟])\s+/).filter(s=>!REFUSAL.test(s)).join(' ')||said;
};

// Page and server each compare the same box with his words, in a sentence of their own: it is shown once.
// Both sentences go with the start (``said``).
const subject=text=>/^تعارض بين الوصف (?:والحقول في |و)([^:]+?)(?: \(م\))?:/.exec(text)?.[1]
  ??(/^(?:قرأنا في وصفك ارتدادات|الارتدادات التي ذكرتها) \(/.test(text)?'الارتدادات':text);
const shownOnce=said=>{
  const seen=new Map();for(const text of said.map(doubtText)){const key=subject(text);if(!seen.has(key))seen.set(key,text);}
  if(seen.has('أبعاد الأرض'))for(const side of ['عرض الموقع','عمق الموقع'])seen.delete(side);
  return [...seen.values()];
};

// The quick start's third reading (the checker's look of 28 December 2026): a room count the server read in his words and
// the option he presses holds otherwise («خمسه غرف نوم» beside 4; «الشقة ثلاث غرف نوم» beside 2 a flat) is named with those
// the page read. One of a room already named, or asked against its box, is not said again.
export function withUnheld(told,counts,requirements){
  const said=new Map();
  for(const {roles,count,words,min} of counts||[]){
    const held=requirements.filter(r=>/^room_count(?:_per_unit)?$/.test(r.metric)&&roles.includes(r.role));
    if(!held.length||held.some(r=>r.expected===count||(min&&r.expected>=count)))continue;
    const label=requirementLabel({metric:'room_count',role:held[0].role});
    if(!told.some(t=>t.includes(label)))said.set(label,(said.get(label)||new Set()).add('«'+words+'»'));
  }
  if(!said.size)return told;
  const at=told.findIndex(isUnheld);
  return at<0?[...told,unheldText(said)]:told.map((t,i)=>i===at?unheldText(said,t):t);
}
// One difference that only the server found, asked before a full design is sent again.
export const designDoubt=text=>({said:[text],doubts:shownOnce([text])});

// {lead, items, more, notDone, doubts, said}. ``said``: the doubts word for word, sent with a start
// (``as_written``), so his yes covers what he read and no more. Advisory rows (a shape drawn straight, an element not drawn
// yet) never hold the design back: they are listed apart, in notDone (B6). ``doubts``: the page's own
// (brief-decisions doubts, buildStatedProgram); the server's are added. Without the list (the quick
// run) a doubt of the server's is thrown, as before. ``note``: what is said with the list whether
// the server answers or not (typedNote). words: false when he wrote no description; what is said
// then is of his boxes alone, and with none of them to send the server is not asked. typed: the lines
// of the brief that come from his boxes (``typed_lines``: what rests on one is held, not asked about);
// the answer names those the server takes, for the start itself.
export async function designHeld(api,brief,requirements,source,doubts=null,note='',words=true,typed=[]){
  typed=typedLinesSent(typed);
  if(!words&&!brief)return {lead:'',items:[],more:note,notDone:[],said:[],doubts:[],typed};
  let items=null,notDone=null,counts=[];
  const said=[],say=text=>{if(typeof text==='string'&&text.trim()&&!said.includes(text))said.push(text);};
  (doubts||[]).forEach(say);
  try{
    const body={action:'design_rows',brief,...(source.source_id?{source_id:source.source_id}:{}),...(source.quick?{quick:true}:{}),
      ...(requirements.length?{requirements}:{}),...(doubts?{as_written:true}:{})};
    let read;
    try{read=await api(typed.length?{...body,typed_lines:typed}:body);}
    catch(e){
      // The pages go live some minutes before the server: one that knows no such field is asked without it.
      if(e?.code!=='INVALID_PLAN_COMMAND'||!typed.length)throw e;
      typed=[];read=await api(body);
    }
    if(Array.isArray(read?.rows)){
      const rows=read.rows.filter(r=>typeof r?.label==='string'&&typeof r?.shown==='string'&&r.label&&r.shown).slice(0,40);
      items=rows.filter(r=>r.advisory!==true).map(r=>r.label+': '+r.shown);
      notDone=rows.filter(r=>r.advisory===true).slice(0,16);
      counts=rows.map(r=>r.room).filter(c=>c&&Array.isArray(c.roles)&&Number.isFinite(c.count)&&typeof c.words==='string');
    }
    if(doubts&&Array.isArray(read?.doubts))read.doubts.forEach(say);
  }catch(e){
    // A plot in the fields the brief contradicts (acs_brief_check.plot_conflict), and FB-08's free
    // checks (a brief with nothing to design to, setbacks or clear sizes the plot cannot hold):
    // said now, before the paid dialog, as the start itself would refuse it.
    if(/^BRIEF_/.test(e?.code))throw e;
    items=null;notDone=null;
  }
  if(!items)items=statedText(requirements).split('، ').filter(Boolean);
  const boxes=statedText(requirements.filter(r=>r.source_id==='brief:form'));
  if(!words)return {lead:items.length?HELD_BOXES:'',items,more:[items.length||said.length?'':BOXES_ONLY,note].filter(Boolean).join(' '),notDone,said,boxes,typed,counts,doubts:shownOnce(said)};
  const plan=source.source_id||source.quick;
  return {...(items.length?{lead:HELD_LEAD,items,more:[HELD_REST+(plan?NOT_READ:READ_AGAIN),note].filter(Boolean).join(' ')}:{lead:'',items:[],more:[said.length?'':HELD_NONE+(plan?'.':READ_AGAIN),note].filter(Boolean).join(' ')}),notDone,said,boxes,typed,counts,doubts:shownOnce(said)};
}

// «فهمنا من وصفك» (ui/brief-list.mjs): his words read by the AI and said back before the start. Fetched only
// where the server reads them (``reading_facts``); null, and the start is today's, where it does not, for
// words it can not take, or when the file does not arrive. clashes: boxClashes().
export async function startReading(state,{clashes=[],...asked}){
  if(state?.reading_facts!==true)return null;
  try{const list=await import('./brief-list.mjs');return list.readable(asked.text)?list.openReading({...asked,clashes}):null;}catch(e){return null;}
}
// His boxes that say otherwise than his words: [{said, shown, lines, held}]. own: what buildStatedProgram
// found; what his words say against themselves is left to the reading, which asks it. lines: the sentences of
// his boxes it is about, as they stand in the text that is read: a question that quotes one takes its place.
// held: what the design is held to of them. more: the other boxes' (typed-lines.mjs clashes).
export function boxClashes(own,rows,more=[]){
  const typed=rows.filter(r=>r.source_id==='brief:form'),clash=(said,its=[])=>({said,shown:shownOnce([said])[0],lines:its.map(r=>r.evidence),held:statedText(its)});
  const about=said=>typed.filter(r=>(r.metric==='level_count'?/عدد الأدوار/:/أبعاد الأرض/).test(said));
  return [...own.filter(said=>typed.length&&!said.startsWith('تعارض في الوصف')).map(said=>clash(said,about(said))),...more.map(said=>clash(said))];
}

// The land's boxes of step 1 that say otherwise than his description, [{box, label, said, typed}]:
// compared by the server alone (acs_plot_rules.field_conflicts), free and with no job. Nothing to
// ask without a description; without the server's answer the start itself still refuses.
export async function landClashes(api,brief,{plot=null,front=''}={}){
  if(!plot||!String(brief??'').trim())return [];
  let read=null;
  try{read=await api({action:'design_rows',brief,as_written:true,plot,...(front?{front}:{})});}catch(e){return [];}
  return (Array.isArray(read?.clashes)?read.clashes:[]).filter(c=>[c?.box,c?.label,c?.said,c?.typed].every(v=>typeof v==='string'&&v));
}

// What step 1's boxes added to the description, and which gave way to it (core/typed-lines.mjs):
// said before the start, so no box is sent or left out in silence. '' for neither. unused: what boxes of
// another kind of building held; unread: a value off the page that no box takes. reading: the quick
// reading of his own plan, which none of these boxes goes with. words: false with no description.
export function typedNote({lines=[],left=[],unused=[],unread=[]}={},reading=false,words=true){
  if(reading){const off=[...lines,...unused];return off.length?'لا تدخل خانات الأرض والغرف مع مخططك المرفوع، فلم نأخذ منها: '+off.join(' '):'';}
  const parts=[];
  if(lines.length)parts.push('أضفنا إلى '+(words?'وصفك':'طلبك')+' ما كتبته في خانات الخطوة 1: '+lines.join(' '));
  if(left.length)parts.push((lines.length?'وأخذنا':'أخذنا')+' بوصفك لا بالخانة في '+left.join('، ')+'.');
  if(unused.length)parts.push('ولم نُدخل خانات لا تخص نوع مبناك: '+unused.join(' ')+' اكتبها في '+(words?'وصفك':'خانة الوصف')+' إن أردتها.');
  if(unread.length)parts.push('ولم نأخذ قيمة لا تصح في خانتها: '+unread.join('، ')+'.');
  return parts.join(' ').replace(/^و(?=لم )/,'');
}

// The boxes' sentences as the server takes them: at most 60, each at most 300 characters.
export const typedLinesSent=lines=>lines.filter(l=>[...l].length<=300).slice(0,60);
// The brief a design is sent with, the typed values' own lines in it (buildStatedProgram). The other
// boxes' sentences (typedLines) come last: the rows' evidence is measured in the brief before them.
// Beside an uploaded plan with no description, PLAN_BRIEF (``words``) heads them.
export const sentBrief=(stated,words,brief,lines=[])=>[stated.requirements.length||stated.brief!==words.trim()?stated.brief:brief||(lines.length?words:''),...lines].filter(Boolean).join('\n');

// The doubts at the top of the confirmation (box: a lead, a list, what each button does), or
// nothing. The start and the way back to the description are named for what they do.
export function fillDoubts(box,held,go,edit){
  const doubts=held?.doubts||[];
  const doc=box.ownerDocument;
  box.hidden=!doubts.length;box.replaceChildren();
  edit.textContent=doubts.length?EDIT_DOUBT:'تعديل الطلب';
  if(!doubts.length)return;
  const line=(tag,text,to)=>{const e=doc.createElement(tag);e.textContent=text;to.append(e);return e;};
  line('p',DOUBT_LEAD,box);
  const list=line('ul','',box);
  for(const doubt of doubts)line('li',doubt,list);
  line('p',held.next||DOUBT_NEXT,box);
  if(held.boxes&&held.said.some(text=>BOXED.test(text)))line('p',BOX_HOLDS+held.boxes+'.',box);
  if(held.said.some(text=>SIZES.test(text)))line('p',DOUBT_SIZES,box);
  go.textContent=held.start||START_AS_WRITTEN;
}
