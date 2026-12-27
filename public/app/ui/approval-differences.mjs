// What a machine read in the customer's words and the plan does not show, said once before he
// approves (release A, 27 Dec 2026). A misread sentence used to stop an approval for good; now it is
// a line in the approval card: his words, what was understood, what is drawn, and what he can do.
// He ticks what he has read, and the approval sends the keys of the ticked lines
// (``acknowledge_unmet``; the server refuses without them). What he typed in a box, pressed or decided
// is not here: it stays a note that stops the approval. Kept apart from connected-workspace.mjs (its
// size cap) and imported by it. The server writes the lines (view ``differences``); every text here
// is a text node.

const text=v=>typeof v==='string'?v.trim():'';
// «5 × 4 م» is not cut at the end of a line on a phone.
const whole=v=>v.replace(/(\d) × (?=\d)/g,'$1\u00a0×\u00a0').replace(/(×\u00a0\d+(?:\.\d+)?) (?=م(?![\u0621-\u064a]))/g,'$1\u00a0');
const bare=v=>text(v).replace(/[.،؛\s]+$/,'');
const few=n=>n%100>=3&&n%100<=10,many=n=>n%100>=11;

// «فرق واحد», «فرقان», «3 فروق», «11 فرقًا»; fresh: «فرق جديد», «3 فروق جديدة».
export function differencesCount(n,fresh=false){
  if(n===1)return fresh?'فرق جديد':'فرق واحد';
  if(n===2)return fresh?'فرقان جديدان':'فرقان';
  return n+(few(n)?fresh?' فروق جديدة':' فروق':many(n)?fresh?' فرقًا جديدًا':' فرقًا':fresh?' فرق جديد':' فرق');
}
const NAMED='«اعتماد المخطط»';
export const READ_FIRST='بقي قبل الاعتماد أن تقرأ الفروق وتضع علامة أمامها. وما لا يناسبك منها اطلب إصلاحه بالكتابة.';
// The server's refusal tells a page left open to load itself again; this one has done it.
export const REFUSED_SHOWN='لم يُعتمد المخطط بعد: فيه فروق عن وصفك لم تضع علامة أمامها. هي أمامك الآن في '+NAMED+': اقرأها وضع علامة أمامها.';
export const differencesTitle=(n,uploaded=false)=>differencesCount(n)+' بين وصفك و'+(uploaded?'مخططك':'التصميم');
export const differencesLead=(uploaded=false)=>'قرأنا وصفك آليًا وقارنّاه '+(uploaded?'بمخططك':'بالتصميم')+'. قد نكون فهمنا بعض كلامك خطأ، وقد يفوتنا فرق ليس هنا، فراجع المخطط بنفسك.';
const its=(n,one,two,more)=>n===1?one:n===2?two:more;
// stops: the version has notes to repair too, so it cannot be approved as it is.
export const savedWithDifferences=(n,stops=false)=>stops?'حُفظ المخطط نسخةً جديدة. فيه ملاحظات تحتاج إصلاحًا قبل الاعتماد، وفيه '+differencesCount(n)+' عن وصفك كما قرأناه: '+its(n,'اقرأه','اقرأهما','اقرأها')+' في '+NAMED+'.'
  :'حُفظ المخطط نسخةً جديدة. فيه '+differencesCount(n)+' عن وصفك كما قرأناه: '+its(n,'اقرأه','اقرأهما','اقرأها')+' في '+NAMED+'، ثم اعتمده كما هو أو اطلب '+its(n,'إصلاحه','إصلاحهما','إصلاحها')+'.';
// The notes list with nothing left to repair, or beside what is.
export const waitingInApproval=n=>'في '+NAMED+' '+differencesCount(n)+' عن وصفك '+its(n,'ينتظر','ينتظران','تنتظر')+' نظرتك.';
export const NOTHING_TO_FIX='لا ملاحظات تحتاج إصلاحًا.';

// One line, as its parts: his words, what was understood, what is drawn.
export function differenceParts(row,uploaded=false){
  const said=text(row?.said).replace(/^«([^«»]*)»$/,'$1'),understood=bare(row?.understood),drawn=bare(row?.drawn);
  const parts=[];
  if(row?.edit===true){if(understood||said)parts.push('طلبتَ في تعديلك: '+(understood||said)+'.');}
  else if(said){parts.push('كتبتَ: «'+said+'».');if(understood)parts.push('فهمنا: '+understood+'.');}
  else if(understood)parts.push('فهمنا من وصفك أنك تريد: '+understood+'.');
  if(drawn)parts.push('في '+(uploaded?'مخططك':'التصميم')+': '+drawn+'.');
  // A line the server could not word still needs his tick: it is never hidden.
  return parts.length?parts:['فرق عن وصفك لم نستطع صياغته؛ راجعه في المخطط.'];
}
export const differenceLine=(row,uploaded)=>differenceParts(row,uploaded).join(' ');

// The server's lines, each with a key; a key said twice is one line.
export function differencesOf(rows){
  const seen=new Set();
  return (Array.isArray(rows)?rows:[]).filter(r=>r&&typeof r==='object'&&text(r.key)&&!seen.has(r.key)&&seen.add(r.key)).slice(0,128);
}
// What he ticks: each line of his own words alone, the sizes together, the common ones together.
export function differenceTicks(rows,uploaded=false){
  const list=differencesOf(rows),sizes=list.filter(r=>r.group==='sizes'),common=list.filter(r=>r.group!=='own'&&r.group!=='sizes');
  const kept='كما هو يناسبني.',ticks=list.filter(r=>r.group==='own')
    .map(r=>({group:'own',rows:[r],text:text(r.tick)||(uploaded?'مخططي ':'التصميم ')+kept}));
  if(sizes.length)ticks.push({group:'sizes',rows:sizes,text:sizes.length===1?'هذا المقاس يناسبني.':'هذه المقاسات تناسبني.'});
  if(common.length)ticks.push({group:'common',rows:common,text:'قرأت ما سبق، و'+(uploaded?'مخططي ':'التصميم ')+kept});
  return ticks.map(t=>({...t,keys:t.rows.map(r=>r.key)}));
}

const place=v=>JSON.stringify([v?.code??null,v?.requirement_id??null,v?.room_ref??null]);
// The review's own note behind a line: its free presses, and the words an edit is asked with.
export const noteOf=(row,notes)=>(Array.isArray(notes)?notes:[]).find(f=>f?.asked===true&&place(f)===place(row))||null;
// The notes the card's lines stand for. A line whose note did not come gets one of its own words, so
// that it can be asked for in writing like the others.
export function askedNotes(rows,findings,uploaded=false){
  const notes=(Array.isArray(findings)?findings:[]).filter(f=>f?.asked===true);
  return [...notes,...differencesOf(rows).filter(r=>!noteOf(r,notes)).map(r=>({code:r.code,requirement_id:r.requirement_id,room_ref:r.room_ref,asked:true,message:differenceLine(r,uploaded),change:r.change}))];
}

// What a free edit saved, in one sentence: its notes, then what it adds to the review. A note that is
// only asked before approval stops nothing, and is said as the difference it is. ``warnings``: the
// server's words for every new finding (``edit_warnings``); before, after: the review on each side.
export function editSaved(saved,data,before,after,words=v=>v){
  const list=v=>Array.isArray(v)?v.filter(t=>text(t)):[];
  const notes=list(data?.edit_notes),warnings=list(data?.edit_warnings);
  let stops=warnings.map(words),fresh=[];
  const found=Array.isArray(after?.review_findings)?after.review_findings:[];
  if(found.some(f=>f?.asked===true)){
    const id=f=>place(f)+text(f?.message),old=new Set((Array.isArray(before?.review_findings)?before.review_findings:[]).map(id));
    const added=found.filter(f=>f?.severity!=='advisory'&&!old.has(id(f))),asked=new Set(added.filter(f=>f.asked===true).map(place));
    if(warnings.length)stops=added.filter(f=>f.asked!==true).map(f=>words(text(f.message)||'ملاحظة جديدة تحتاج المراجعة'));
    fresh=differencesOf(after?.differences).filter(r=>asked.has(place(r)));
  }
  const uploaded=after?.authority?.source_transcription===true;
  const told=fresh.length?'وفيها '+differencesCount(fresh.length,true)+' عن وصفك: '+fresh.map(r=>differenceLine(r,uploaded)).join(' · '):'';
  const ended=v=>/[.؟!»]$/.test(v)?v:v+'.',said=[saved+(notes.length?': '+notes.map(ended).join(' '):'')];
  if(stops.length)said.push('لكنها أضافت ملاحظات تمنع الاعتماد: '+stops.join(' · '));
  // Alone, the difference goes on from the first sentence.
  if(told&&said.length===1&&!notes.length)said[0]+='، '+told;else if(told)said.push(told);
  return {text:said.map(ended).join(' '),stops:stops.length>0,fresh:fresh.length};
}

// The box in the approval card, made once before ``anchor`` (the row of the approval's own tick), and
// the line beside the button. ``onTick`` runs when a tick changes. The ticks belong to one version:
// drawing it again keeps them, another version starts with none, and so does a line that changed.
export function attachDifferences(anchor,button,onTick){
  const doc=anchor.ownerDocument||globalThis.document;
  const el=(tag,words,parent,cls)=>{const n=doc.createElement(tag);if(words!=null)n.textContent=words;if(cls)n.className=cls;if(parent)parent.append(n);return n;};
  const box=doc.createElement('section');box.id='cwDifferences';box.className='cw-diff';box.hidden=true;box.setAttribute('aria-labelledby','cwDifferencesTitle');
  anchor.before(box);
  const left=doc.createElement('p');left.id='cwDifferencesLeft';left.className='cw-diff-left';left.hidden=true;button.before(left);
  let revision=null,ticks=[];const ticked=new Set(),id=t=>t.keys.join(' ');
  const open=()=>ticks.filter(t=>!ticked.has(id(t)));
  function line(row,parent,uploaded,buttons){
    const li=el('li',null,parent,'cw-diff-line');li.dataset.key=row.key;
    const said=el('p',null,li,'cw-diff-said');
    differenceParts(row,uploaded).forEach((part,i,all)=>{if(i)said.append(' ');el('span',whole(part),said,i===all.length-1&&all.length>1?'cw-diff-drawn':'');});
    if(text(row.why))el('p',text(row.why),li,'cw-muted cw-diff-why');
    press(buttons,li);
  }
  function press(list,parent){
    if(!list?.length)return;
    const host=el('div',null,parent,'cw-diff-actions');
    for(const b of list){if(b.nodeType){host.append(b);continue;}const n=el('button',b.label,host);n.type='button';if(b.key)n.dataset[b.key]=b.value;n.addEventListener('click',b.go);}
  }
  function tick(t,parent){
    const row=el('label',null,parent,'cw-check cw-diff-tick'),input=el('input',null,row);
    input.type='checkbox';input.checked=ticked.has(id(t));input.dataset.differences=t.keys.join(' ');
    el('span',t.text,row);
    input.addEventListener('change',()=>{if(input.checked)ticked.add(id(t));else ticked.delete(id(t));onTick?.();});
  }
  return {
    // show: the latest version, not approved. ready: nothing else stops its approval, so his ticks
    // are asked for now; before that the lines are said without them (a repair is a new version, and
    // its ticks start again). accepted: what an approved version was approved with.
    fill({revisionId='',differences=[],accepted=[],show=false,ready=true,uploaded=false,buttons=null}={}){
      if(revision!==revisionId){ticked.clear();revision=revisionId;}
      const rows=show?differencesOf(differences):[];
      ticks=show&&ready?differenceTicks(rows,uploaded):[];
      for(const kept of [...ticked])if(!ticks.some(t=>id(t)===kept)&&ready)ticked.delete(kept);
      box.replaceChildren();left.hidden=true;
      const taken=rows.length?[]:differencesOf(accepted);
      box.hidden=!rows.length&&!taken.length;box.classList.toggle('cw-diff-taken',!!taken.length);
      if(taken.length){
        const fold=el('details',null,box),name=el('summary','اعتمدتَ هذه النسخة وفيها '+differencesCount(taken.length)+' عن وصفك',fold);name.id='cwDifferencesTitle';
        const list=el('ul',null,fold,'cw-diff-list');for(const row of taken)line(row,list,uploaded,null);
        return 0;
      }
      if(!rows.length)return 0;
      const title=el('h3',differencesTitle(rows.length,uploaded),box);title.id='cwDifferencesTitle';title.tabIndex=-1;
      el('p',differencesLead(uploaded),box,'cw-muted');
      for(const t of ready?ticks:differenceTicks(rows,uploaded)){
        const group=el('div',null,box,'cw-diff-group');group.dataset.group=t.group;
        const list=el('ul',null,group,'cw-diff-list'),many=t.rows.length>1,shared=new Map();
        for(const row of t.rows){
          // A press that acts on every line of the group (the sizes of all rooms) stands once, over their tick.
          const own=buttons?.(row)||[];if(many)for(const b of own)if(b.all)shared.set(b.label,b);
          line(row,list,uploaded,own.filter(b=>!shared.has(b.label)));
        }
        press([...shared.values()],group);
        if(ready)tick(t,group);
      }
      return rows.length;
    },
    missing:()=>open().length,
    keys:()=>ticks.filter(t=>ticked.has(id(t))).flatMap(t=>t.keys),
    // Beside the button, which may stand a long way under the list on a phone.
    sync(missing){
      left.hidden=!missing;
      left.textContent=!missing?'':missing===1?'بقيت علامة واحدة أمام الفروق أعلاه.':missing===2?'بقيت علامتان أمام الفروق أعلاه.':'بقيت '+missing+(few(missing)?' علامات':' علامة')+' أمام الفروق أعلاه.';
    },
    // The first line still waiting for his tick, else the box itself.
    show(behavior='smooth'){
      if(box.hidden)return false;
      const next=[...box.querySelectorAll('.cw-diff-tick input')].find(i=>!i.checked),title=box.querySelector('#cwDifferencesTitle');
      box.scrollIntoView?.({block:'start',behavior});(title||next)?.focus?.({preventScroll:true});
      return true;
    },
  };
}
