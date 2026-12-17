// D3-02 (FB-21): the design's assumptions in the review card (#cwAssumptions). A note the
// AI wrote in another language is never hidden: the server sends it apart, as written
// (acs_plan_bridge.owner_notes, «assumptions_other_language»), its count line says how many
// there are, and the button on that line opens them, each marked untranslated. Kept apart
// from connected-workspace.mjs (its size cap) and imported by it.

// The words of the server's count line (acs_plan_bridge.OTHER_LANGUAGE_WORDS).
export const OTHER_LANGUAGE_LINE=/بلغة غير العربية أو برموز هندسية/;
export const SHOW_OTHER='اعرضها كما كُتبت';
export const HIDE_OTHER='أخفِ الملاحظات غير المترجمة';
export const UNTRANSLATED='غير مترجمة: ';

const make=(doc,tag,text,cls)=>{const n=doc.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;};

// The lines in another language, as written, under their count line; closed until asked.
function otherLines(doc,line,other){
  const li=make(doc,'li',null,'cw-other-notes');
  const list=make(doc,'ul',null,'cw-other-list');list.hidden=true;
  for(const text of other){
    const row=make(doc,'li');
    row.append(make(doc,'span',UNTRANSLATED,'cw-muted'),make(doc,'bdi',text));
    list.append(row);
  }
  const open=make(doc,'button',SHOW_OTHER,'cw-link');open.type='button';open.setAttribute('aria-expanded','false');
  open.addEventListener('click',()=>{
    list.hidden=!list.hidden;
    open.textContent=list.hidden?SHOW_OTHER:HIDE_OTHER;open.setAttribute('aria-expanded',String(!list.hidden));
  });
  li.append(make(doc,'span',line+' '),open,list);
  return li;
}

// Fill the card's list from a state read: each line as ``ownerText`` reads it, and the
// count line of the notes in another language with its button. Returns the number of lines.
export function fillAssumptions(list,data,ownerText){
  const doc=list.ownerDocument||globalThis.document;
  const other=(Array.isArray(data?.assumptions_other_language)?data.assumptions_other_language:[])
    .filter(text=>typeof text==='string'&&text.trim());
  const lines=Array.isArray(data?.planning_assumptions)?data.planning_assumptions:[];
  list.replaceChildren(...lines.map(item=>other.length&&typeof item==='string'&&OTHER_LANGUAGE_LINE.test(item)
    ?otherLines(doc,item,other):make(doc,'li',ownerText(item))));
  return lines.length;
}

// The card's «عرض كل الافتراضات» button: shown past three lines, said by the card's state.
export function syncMore(card,more,list){
  if(!more)return;
  const open=card.classList.contains('cw-open'),count=list.children.length;more.hidden=count<=3;
  more.textContent=open?'عرض أقل':'عرض كل الافتراضات ('+count+')';more.setAttribute('aria-expanded',String(open));
}
