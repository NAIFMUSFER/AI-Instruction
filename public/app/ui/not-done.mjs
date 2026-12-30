// Plan B6, «nothing dropped without a word», in the signed-in workspace: what ACS does
// not do from his request, in his words. Kept apart from connected-workspace.mjs (its
// size cap) and imported by it. Each label is his and each «shown» comes from the rows
// (acs_brief_check.UNSUPPORTED_WORDS, through brief-program's notDone or the state's
// not_done); none is written here.

import {notDone} from '../core/brief-program.mjs';

// The rows of a request that ACS will not carry out, {label, shown}, as the server's not_done.
export const notDoneRows=notDone;

// The review card's lead (#cwNotDone), on every version; NOT_READ_LEAD when a size or an area
// of his no row read is listed too (FB-06, D1-12: acs_brief_check.unread_items, «unread»).
export const NOT_DONE_LEAD='ذكرتَ في وصفك ما لا يرسمه ACS بعد؛ رُسم الباقي، ولا يمنعك هذا من الاعتماد:';
export const NOT_READ_LEAD='ذكرتَ في وصفك ما لا يرسمه ACS بعد أو ما لم نقرأه آليًا؛ رُسم الباقي، ولا يمنعك هذا من الاعتماد:';
// The paid run's lead (#cwPaidConfirmNotDone), before anything starts.
export const notDoneLead=(n,unread=false)=>'في طلبك ما '+(unread?'لا نرسمه بعد أو لم نقرأه آليًا':'لا نرسمه بعد')+' ('+n+')، وننفّذ الباقي. لا يمنعك هذا من اعتماد التصميم، ويمكنك تعديل طلبك قبل البدء:';

// Text designs need an independent match on every requested item.
export const unverifiedLead=(n,unread=false)=>'في طلبك ما '+(unread?'لا نرسمه بعد أو لم نقرأه آليًا':'لا نرسمه بعد')+' ('+n+'). سيبقى التصميم مسودة، ولا يُعتمد ما لم تثبت مطابقته لوصفك إلا بإقرارك. يمكنك تعديل الوصف قبل البدء.';
export const pendingLead='ذكرتَ في وصفك ما لا يرسمه ACS بعد أو ما لم نتأكد منه. راجع هذه البنود قبل الاعتماد:';

// Fill a block (box, its lead, its list) with one «label»: shown line per item, or hide it
// when there is none. ``lead`` is a text or a function of the count. Returns the lines.
export function fillNotDone(box,leadEl,list,items,lead){
  const kept=(Array.isArray(items)?items:[]).filter(i=>typeof i?.label==='string'&&typeof i?.shown==='string'&&i.label&&i.shown).slice(0,16);
  const lines=kept.map(i=>'«'+i.label+'»: '+i.shown),unread=kept.some(i=>i.unread===true);
  if(!box)return lines;
  const doc=list.ownerDocument||globalThis.document;
  list.replaceChildren(...lines.map(line=>{const li=doc.createElement('li');li.textContent=line;return li;}));
  leadEl.textContent=lines.length?(typeof lead==='function'?lead(lines.length,unread):unread&&lead===NOT_DONE_LEAD?NOT_READ_LEAD:lead):'';
  box.hidden=!lines.length;
  return lines;
}
