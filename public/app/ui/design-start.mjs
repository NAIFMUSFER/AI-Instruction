// The free reading said before a full design starts (#cwPaidConfirm): what the review will hold
// it to, what ACS will not do, and what ACS doubts in the description. Kept apart from
// connected-workspace.mjs (its size cap) and imported by it.

// Round 5 (2026-12-07): the confirmation said «سنراجع التصميم على ما ذكرته: عدد
// الأدوار 3», while the review also held the plot, the flats on each floor and the
// lift it read in the brief. The server lists every row the review will hold
// (design_rows: no job, no paid call), the confirmation names each, and says the rest
// of the brief reaches the designer as written. Without the server's answer,
// the rows the page read itself are named.
import {statedText} from '../core/brief-program.mjs';

const HELD_LEAD='سنراجع التصميم على ما قرأناه في وصفك، فإن خالفه لن يُعتمد حتى يُصحَّح أو تغيّر طلبك:';
const HELD_REST='وبقية ما في وصفك يصل إلى المصمم كما كتبته';
const HELD_NONE='لم نقرأ في وصفك رقمًا أو عنصرًا نراجع التصميم عليه آليًا؛ يصل وصفك كله إلى المصمم كما كتبته';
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
const SIZES=/لن نصغّر غرفة|لن نقلّص المبنى|لا تترك مساحة بناء/;
// Written for a refusal, a doubt also says that nothing started, what to correct first and that
// ACS will not shrink a room. Here the choice stands under it (DOUBT_NEXT, DOUBT_SIZES), so those
// sentences are left out; one that is nothing else stays whole.
const REFUSAL=/^(?:لم يبدأ التصميم|لن نصغّر غرفة|لن نقلّص المبنى|راجع |صحّح |وضّح |عدّل |حدّد |أبقِ |اكتب العرض)|(?:قبل (?:التصميم|البدء|المتابعة)|ثم أعد الطلب|ثم تابع)\.$/;
const doubtText=text=>{
  const said=text.trim().replace('أضف إلى وصفك إجابة سؤال واحد على الأقل ثم أعد الطلب:','أسئلة تفيد التصميم:');
  return said.split(/(?<=[.؟])\s+/).filter(s=>!REFUSAL.test(s)).join(' ')||said;
};

// {lead, items, more, notDone, doubts, said}. ``said``: the doubts word for word, sent with a start
// (``as_written``), so his yes covers what he read and no more. Advisory rows (a shape drawn straight, an element not drawn
// yet) never hold the design back: they are listed apart, in notDone (B6). ``doubts``: the page's own
// (brief-decisions doubts, buildStatedProgram); the server's are added. Without the list (the quick
// run) a doubt of the server's is thrown, as before.
export async function designHeld(api,brief,requirements,source,doubts=null){
  let items=null,notDone=null;
  const said=[],say=text=>{if(typeof text==='string'&&text.trim()&&!said.includes(text))said.push(text);};
  (doubts||[]).forEach(say);
  try{
    const read=await api({action:'design_rows',brief,...(source.source_id?{source_id:source.source_id}:{}),...(source.quick?{quick:true}:{}),
      ...(requirements.length?{requirements}:{}),...(doubts?{as_written:true}:{})});
    if(Array.isArray(read?.rows)){
      const rows=read.rows.filter(r=>typeof r?.label==='string'&&typeof r?.shown==='string'&&r.label&&r.shown).slice(0,40);
      items=rows.filter(r=>r.advisory!==true).map(r=>r.label+': '+r.shown);
      notDone=rows.filter(r=>r.advisory===true).slice(0,16);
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
  const plan=source.source_id||source.quick;
  return {...(items.length?{lead:HELD_LEAD,items,more:HELD_REST+(plan?NOT_READ:READ_AGAIN)}:{lead:'',items:[],more:said.length?'':HELD_NONE+(plan?'.':READ_AGAIN)}),notDone,said,doubts:[...new Set(said.map(doubtText))]};
}

// The brief a design is sent with. A typed value that contradicts the description leaves no row
// (buildStatedProgram), but its line still goes with the brief: the designer reads both.
export const sentBrief=(stated,words,brief)=>stated.requirements.length||stated.brief!==words.trim()?stated.brief:brief;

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
  line('p',DOUBT_NEXT,box);
  if(held.said.some(text=>SIZES.test(text)))line('p',DOUBT_SIZES,box);
  go.textContent=START_AS_WRITTEN;
}
