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

// His request item by item, as the AI read the whole description against the design
// (acs_brief_judge.view): what is missing first, each with why, then what was corrected
// and not read again or nobody looked for, then what a plan does not show, then what is there
// and what the AI found there and ACS did not prove, each folded.
// ``stale``: the drawing changed since it was read.
export const REQUEST_TITLE='طلبك بندًا بندًا';
export const REQUEST_STATE={unmet:'ناقص',part:'ناقص جزئيًا',recheck:'تأكد منه بنفسك',unseen:'لا يظهر في المخطط',met:'موجود'};
export const REQUEST_FOUND='ترى المراجعة الآلية أنه متحقق، ولم تثبته قياسات ACS';
export const REQUEST_MISSING='اكتب الناقص في تعديل بالكتابة، أو اتركه إن غيّرت رأيك. ما يمنع الاعتماد مذكور في ملاحظات المراجعة.';
export const REQUEST_STALE='هذه المراجعة سبقت آخر تعديل على التصميم.';

// Where an item is listed: found by the AI, not proved; for him to look at; else its state.
const standing=d=>d.found===true?'found':d.recheck===true?'recheck':d.state;

export function requestLead(judged){
  const list=judged.demands,n=state=>list.filter(d=>standing(d)===state).length,missing=n('unmet')+n('part'),found=n('found');
  const intro=found?(judged.unproved?'التصميم مسودة. ':'')+'ترى المراجعة الآلية أن '+(n('met')+found)+' من '+list.length+
      ' من البنود المعروضة متحققة في التصميم، ولم تثبت قياسات ACS '+found+' منها. راجعها على الرسم قبل الاعتماد.':
    judged.unproved?'التصميم مسودة. لم نتأكد من مطابقة الوصف كله. راجع البنود والقياسات قبل الاعتماد.':
    'وجدت المراجعة '+n('met')+' من '+list.length+' من البنود المعروضة في التصميم.';
  return [intro,list.length>=60?'وصلت القائمة إلى حد العرض وهو ٦٠ بندًا. قد تبقى تفاصيل من وصفك دون تحقق.':'',
    missing?REQUEST_MISSING:'',judged.stale===true?REQUEST_STALE:''].filter(Boolean).join(' ');
}

// Fill (or hide) the card, made once after ``anchor``. Returns the items shown.
export function fillRequest(anchor,judged){
  if(!anchor)return [];
  const doc=anchor.ownerDocument||globalThis.document;
  const list=(Array.isArray(judged?.demands)?judged.demands:[]).filter(d=>text(d?.words)&&Object.hasOwn(REQUEST_STATE,d.state)).slice(0,60);
  let box=doc.getElementById('cwRequest');
  if(!box){
    if(!list.length)return [];
    box=doc.createElement('section');box.id='cwRequest';box.className='cw-card cw-repairs';
    box.setAttribute('aria-labelledby','cwRequestTitle');
    const title=doc.createElement('h2'),fold=doc.createElement('details');
    title.id='cwRequestTitle';title.textContent=REQUEST_TITLE;
    fold.append(doc.createElement('summary'),doc.createElement('ul'));
    const seen=doc.createElement('details');seen.append(doc.createElement('summary'),doc.createElement('ul'));
    box.append(title,doc.createElement('p'),doc.createElement('ul'),fold,seen);
    anchor.after(box);
  }
  box.hidden=!list.length;
  if(!list.length)return [];
  const [lead,open,fold,seen]=[box.children[1],box.children[2],box.children[3],box.children[4]];
  const item=d=>{
    const li=doc.createElement('li'),line=doc.createElement('p');line.textContent=REQUEST_STATE[standing(d)]+': «'+text(d.words)+'»';li.append(line);
    if(text(d.why)){const why=doc.createElement('p');why.className='cw-muted';why.textContent=text(d.why);li.append(why);}
    return li;
  };
  const of=(...states)=>states.flatMap(s=>list.filter(d=>standing(d)===s)),met=of('met'),found=of('found');
  lead.textContent=requestLead({demands:list,stale:judged.stale,unproved:judged.unproved});
  open.replaceChildren(...of('unmet','part','recheck','unseen').map(item));
  fold.hidden=!met.length;
  fold.children[0].textContent='الموجود في التصميم ('+met.length+')';
  fold.children[1].replaceChildren(...met.map(item));
  seen.hidden=!found.length;
  seen.children[0].textContent=REQUEST_FOUND+' ('+found.length+')';
  // The fold's title says it once for all of them.
  seen.children[1].replaceChildren(...found.map(d=>{const li=doc.createElement('li'),line=doc.createElement('p');line.textContent='«'+text(d.words)+'»';li.append(line);return li;}));
  return list;
}

// Both cards of a version's review, from the server's state.
export function fillRecord(anchor,data,onAccept){
  const rows=fillRepairs(anchor,data?.repairs,onAccept);
  fillRequest(anchor,data?.brief_judgement);
  return rows;
}
