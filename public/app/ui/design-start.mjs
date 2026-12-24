// The free reading said before a full design starts (#cwPaidConfirm): what the review will hold
// it to, what ACS will not do, and what ACS doubts in the description. Kept apart from
// connected-workspace.mjs (its size cap) and imported by it.

// Round 5 (2026-12-07): the confirmation said «سنراجع التصميم على ما ذكرته: عدد
// الأدوار 3», while the review also held the plot, the flats on each floor and the
// lift it read in the brief. The server lists every row the review will hold
// (design_rows: no job, no paid call), the confirmation names each, and says the rest
// of the brief reaches the designer as written, unchecked. Without the server's answer,
// the rows the page read itself are named.
import {statedText} from '../core/brief-program.mjs';

const HELD_LEAD='سنراجع التصميم على ما قرأناه في وصفك، فإن خالفه لن يُعتمد حتى يُصحَّح أو تغيّر طلبك:';
const HELD_REST='وبقية ما في وصفك يصل إلى المصمم كما كتبته، ولا يُراجَع التصميم عليه آليًا.';
const HELD_NONE='لم نقرأ في وصفك رقمًا أو عنصرًا نراجع التصميم عليه آليًا؛ يصل وصفك كله إلى المصمم كما كتبته.';

// Owner 2026-12-24: «المفروض الذكاء يفهم الطلب ويحلل وينفذ». What a word rule doubts in a
// description (two sizes that differ, a count for the building or for each floor, rooms larger
// than the land) stopped the start until the sentence was rewritten. It is now said once, beside
// the way back to the description, and he may start all the same (``as_written``): the designer
// reads the whole description, settles the doubt and writes how he read it.
export const DOUBT_LEAD='لاحظنا في وصفك:';
export const DOUBT_NEXT='عدّل وصفك إن أردت، أو ابدأ الآن: يقرأ الذكاء الاصطناعي وصفك كله ويحسم هذا بنفسه، ثم يكتب لك ما فهمه في افتراضات التصميم.';
export const START_AS_WRITTEN='ابدأ ودع الذكاء يفهم وصفي';
export const EDIT_DOUBT='أعدّل وصفي';
const DOUBTS_SHOWN=6;
// Written for a refusal, a doubt ends by saying that nothing started and what to correct first.
// Here the choice stands under it (DOUBT_NEXT), so that ending is left out.
const doubtText=text=>text.replace(/\s*لم يبدأ التصميم ولم يُحتسب[^.]*\.\s*$/,'')
  .replace(/([.؟])\s+[^.]*(?:قبل (?:التصميم|البدء)|ثم أعد الطلب)\.\s*$/,'$1').trim();

// {lead, items, more, notDone, doubts}. Advisory rows (a shape drawn straight, an element not drawn
// yet) never hold the design back: they are listed apart, in notDone (B6). ``doubts``: the page's own
// (brief-decisions doubts, buildStatedProgram); the server's are added. Without the list (the quick
// run) a doubt of the server's is thrown, as before.
export async function designHeld(api,brief,requirements,source,doubts=null){
  let items=null,notDone=null;
  const said=[],say=text=>{const d=typeof text==='string'?doubtText(text):'';if(d&&!said.includes(d))said.push(d);};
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
  return {...(items.length?{lead:HELD_LEAD,items,more:HELD_REST}:{lead:'',items:[],more:said.length?'':HELD_NONE}),notDone,doubts:said.slice(0,DOUBTS_SHOWN)};
}

// The doubts at the top of the confirmation (box: a lead, a list, what each button does), or
// nothing. The start and the way back to the description are named for what they do.
export function fillDoubts(box,doubts,go,edit){
  const doc=box.ownerDocument;
  box.hidden=!doubts.length;box.replaceChildren();
  edit.textContent=doubts.length?EDIT_DOUBT:'تعديل الطلب';
  if(!doubts.length)return;
  const line=(tag,text,to)=>{const e=doc.createElement(tag);e.textContent=text;to.append(e);return e;};
  line('p',DOUBT_LEAD,box);
  const list=line('ul','',box);
  for(const doubt of doubts)line('li',doubt,list);
  line('p',DOUBT_NEXT,box);
  go.textContent=START_AS_WRITTEN;
}
