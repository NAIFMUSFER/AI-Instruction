// FB-35 (D1-65): what ACS repaired by itself when this version was made, beside its
// review, in plain Arabic. Each row says the room in the plan's own words, its storey,
// its size or place before and after, and the rule that asked for the repair (the
// server's acs_self_heal.view_rows; nothing here names a room or a code). A repair
// that would change what the owner stated waits for his yes (accept_repair). Kept
// apart from connected-workspace.mjs (its size cap) and imported by it.

export const REPAIRS_TITLE='ما صحّحه ACS بنفسه في هذه النسخة';
export const REPAIRS_LEAD='تصحيحات مجانية بلا ذكاء اصطناعي، أبقت المراجعة كل واحد منها لأنه أنقص ملاحظاتها ولم يُضف غيرها:';
export const REPAIR_ACCEPT='أوافق على هذا التصحيح';
export const REPAIR_ASK='يغيّر هذا التصحيح ما ذكرتَه في طلبك، فلم يُطبَّق دون موافقتك. إن وافقت تُحفظ نسخة جديدة به ويُسجَّل قرارك في طلبك، والنسخة الحالية تبقى كما هي. لا يُستدعى الذكاء الاصطناعي، فهو بلا تكلفة.';
export const REPAIR_DONE='طُبّق التصحيح الذي وافقت عليه وحُفظت نسخة جديدة. لم يُستدعَ مزود ذكاء اصطناعي.';
export const REPAIR_KEPT='لم يُطبَّق التصحيح، وبقيت النسخة كما هي.';
export const REPAIR_STALE='وافق على التصحيح في آخر نسخة، بعد انتهاء المهمة الحالية.';

const text=v=>typeof v==='string'?v.trim():'';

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
    const lead=doc.createElement('p');lead.textContent=REPAIRS_LEAD;
    box.append(title,lead,doc.createElement('ul'));
    anchor.after(box);
  }
  const shown=(Array.isArray(rows)?rows:[]).filter(r=>text(r?.text)).slice(0,40);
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
