// FB-35 (D1-65): the repairs of this version, beside its review, in plain Arabic:
// made, waiting for the owner's yes, or not possible. Each row says the room in the
// plan's own words, its storey, its size or place before and after, and the rule that
// asked for the repair (the server's acs_self_heal.view_rows; nothing here names a room
// or a code). A repair that would change what the owner stated, or his own drawing
// read from his file, waits for his yes (accept_repair); the row says which. Kept
// apart from connected-workspace.mjs (its size cap) and imported by it.

export const REPAIRS_TITLE='تصحيحات ACS المجانية في هذه النسخة';
// The lead says only what the rows shown are: made, waiting for him, or not possible.
export const REPAIRS_LEAD={base:'بلا ذكاء اصطناعي ولا تكلفة.',
  asked:'بلا تكلفة عليك. منها ما صُحّح بطلب قصير للذكاء الاصطناعي قبل حفظ التصميم.',
  applied:'ما صُحّح أبقته المراجعة لأنه أنقص ملاحظاتها ولم يُضف غيرها.',
  proposed:'ما ينتظر موافقتك لا يُطبَّق إلا إذا وافقت عليه.',
  not_possible:'ما لم يُصحَّح بقيت ملاحظته في المراجعة، وسببه مكتوب معه.'};
export const REPAIR_ACCEPT='أوافق على هذا التصحيح';
export const REPAIR_ASK='إن وافقت تُحفظ نسخة جديدة بهذا التصحيح ويُسجَّل قرارك، والنسخة الحالية تبقى كما هي. لا يُستدعى الذكاء الاصطناعي، فهو بلا تكلفة.';
export const REPAIR_DONE='طُبّق التصحيح الذي وافقت عليه وحُفظت نسخة جديدة. لم يُستدعَ مزود ذكاء اصطناعي.';
export const REPAIR_KEPT='لم يُطبَّق التصحيح، وبقيت النسخة كما هي.';
export const REPAIR_STALE='وافق على التصحيح في آخر نسخة، بعد انتهاء المهمة الحالية.';

const text=v=>typeof v==='string'?v.trim():'';

export function repairsLead(rows){
  const list=Array.isArray(rows)?rows:[],seen=new Set(list.map(r=>r?.status));
  return [list.some(r=>r?.asked===true)?REPAIRS_LEAD.asked:REPAIRS_LEAD.base,...['applied','proposed','not_possible'].filter(s=>seen.has(s)).map(s=>REPAIRS_LEAD[s])].join(' ');
}

// One row's lines: its state and sentence, then before, after, the rule and why it waits.
export function repairLines(row){
  const lines=[text(row?.state)?text(row.state)+': '+text(row.text):text(row?.text)];
  if(text(row?.before))lines.push('قبل: '+text(row.before));
  if(text(row?.after))lines.push('بعد: '+text(row.after));
  if(text(row?.rule))lines.push('القاعدة: '+text(row.rule));
  if(text(row?.why))lines.push(text(row.why));
  return lines;
}

// Fill (or hide) the record's card, made once after ``anchor`` (#cwNotDone): one item per
// row, and the owner's yes on a held one through ``onAccept(row)``. Returns the rows shown.
export function fillRepairs(anchor,rows,onAccept){
  if(!anchor)return [];
  const doc=anchor.ownerDocument||globalThis.document;
  let box=doc.getElementById('cwRepairs');
  if(!box){
    box=doc.createElement('section');box.id='cwRepairs';box.className='cw-card cw-repairs';
    box.setAttribute('aria-labelledby','cwRepairsTitle');
    const title=doc.createElement('h2');title.id='cwRepairsTitle';title.textContent=REPAIRS_TITLE;
    box.append(title,doc.createElement('p'),doc.createElement('ul'));
    anchor.after(box);
  }
  const shown=(Array.isArray(rows)?rows:[]).filter(r=>text(r?.text)).slice(0,40);
  box.querySelector('p').textContent=repairsLead(shown);
  box.querySelector('ul').replaceChildren(...shown.map(row=>{
    const li=doc.createElement('li');
    repairLines(row).forEach((line,i)=>{const p=doc.createElement('p');if(i)p.className='cw-muted';p.textContent=line;li.append(p);});
    if(row.can_accept===true&&typeof onAccept==='function'){
      const yes=doc.createElement('button');yes.type='button';yes.textContent=REPAIR_ACCEPT;yes.dataset.mutate='';
      yes.addEventListener('click',()=>onAccept(row));li.append(yes);
    }
    return li;
  }));
  box.hidden=!shown.length;
  return shown;
}
