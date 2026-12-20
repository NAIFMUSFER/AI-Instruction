import {decide, designOutline, localAccessRequest, reviewBrief, splitDecisions} from '../core/brief-decisions.mjs';

import { closedRequest, readBuildingType, unplaced } from '../core/building-type.mjs';
import { OTHER_BUILDING } from '../generated/building-words.mjs';

function differentDistribution(questions){
  const q=questions.find(item=>item.id==='scope');
  if(!q?.answer)return false;
  if(q.answer===q.options[1][1])return q.n!==2;
  return q.n%2!==0||q.n>12||(q.floors>0&&q.n!==2*q.floors);
}
const flatLimit='المسودة على جهازك ترسم شقتين في كل دور حتى ٦ أدوار. احتفظ بالعدد الذي طلبته وتابع في حسابك، أو عدّل الوصف.';

// Only the requested building can be drawn locally. The apartment path also
// shows a confirmation of everything it cannot draw. The warehouse has no
// such confirmation, so never silently drop a requested gate there.
function guestOffer({villa,original,questions,warnings},text){
  const site=localAccessRequest(text).label;
  const flats=differentDistribution(questions);
  if(!site&&!flats&&!villa&&!OTHER_BUILDING.test(unplaced(original))&&!/(?:فيللا|مشغل خزف|ورشة خزف|pottery studio)/i.test(original))return null;
  if(closedRequest(original))return null;
  const reading=readBuildingType(original);
  const local=!villa&&reading.confident&&['apartment','warehouse','cold_store','logistics'].includes(reading.type);
  if(!site&&!flats&&local)return null;
  const notes=[];
  if(flats)notes.push(flatLimit);
  if(site&&local)notes.push('مسودة المبنى على جهازك لا تشمل '+site+'.');
  return {note:notes.join(' '),buildingOnly:site&&local&&reading.type==='apartment'&&!flats&&!warnings.length};
}

function node(tag,parent,text) {
  const e=document.createElement(tag);
  if(text!=null)e.textContent=text;
  parent.append(e);
  return e;
}
function button(parent,label,click) {
  const b=node('button',parent,label);
  b.type='button';
  b.addEventListener('click',click);
  return b;
}

// Shared by the visitor and member. No fetch, project write or paid action.
export function installDecisions(panel,field,{guest=false,guestSubmit=null,guestFields=[],context=()=>({}),onScope=()=>{},validate=()=>{}}={}) {
  let timer,history=[],writing=false;
  const submitLabel=guestSubmit?.textContent;
  // Skipping is local navigation, never an answer inserted into the prompt.
  const skipped=new Set();
  const waiting=q=>!q.answer&&(q.required||!skipped.has(q.id));
  // The in-progress guest text belongs to one history entry, never all projects.
  if(guest){
    const scope=window.ACS_AUTH?.storageScope?.();
    if(!field.value && scope && historyState()?.acsScope===scope && typeof historyState()?.acsDescription==='string')field.value=historyState().acsDescription;
    field.addEventListener('input',()=>{
      try{window.history.replaceState({...historyState(),acsScope:scope,acsDescription:field.value},'');}catch(e){}
    });
  }
  function historyState(){return window.history.state;}
  panel.setAttribute('aria-label','مراجعة الوصف قبل التصميم');
  const status=node('p',panel);
  status.setAttribute('role','status');
  function read(){
    if(field.value.length>60000)throw new Error('الوصف طويل جدًا للمراجعة المحلية. اختصره إلى ٦٠ ألف حرف أو أقل.');
    return reviewBrief(field.value,context());
  }
  function errorMessage(message){
    status.textContent=message;
    status.scrollIntoView?.({block:'nearest'});
  }
  // Only this launcher and the short review stay in the form. Keep the dialog
  // mounted while dependent questions change so focus never escapes to submit.
  const launch=button(panel,'',()=>start());
  launch.className='cw-ask-start';
  launch.setAttribute('aria-haspopup','dialog');
  const body=node('div',panel);
  // Only the description travels through sign-in. Do not silently combine
  // separate measurements with text that may say something different.
  const fieldsHint=guest&&guestFields.length?document.createElement('p'):null;
  if(fieldsHint){
    fieldsHint.id=panel.id+'Fields';
    const sync=()=>{
      const active=guestFields.some(input=>input.value.trim());
      fieldsHint.hidden=!active;
      fieldsHint.textContent=active?'ينتقل نص الوصف فقط. تأكّد من ذكر المقاسات وعدد الأدوار فيه قبل الدخول.':'';
    };
    for(const input of guestFields)input.addEventListener('input',sync);
    sync();
  }
  const dialog=node('dialog',panel);
  dialog.className='cw-ask';
  dialog.dir='rtl';
  // Keep native Escape (including focus restoration) local to this dialog.
  // The mobile project drawer also listens for Escape on document.
  dialog.addEventListener('keydown',event=>{if(event.key==='Escape')event.stopPropagation();});
  dialog.addEventListener('close',()=>{if(!dialog.open)dialog.replaceChildren();});
  dialog.setAttribute('aria-labelledby',panel.id+'Prompt');
  const number=n=>String(n).replace(/[0-9]/g,d=>'٠١٢٣٤٥٦٧٨٩'[d]);
  function close(){
    if(dialog.open)dialog.close();
  }
  function outline(parent,model){
    const note=guest&&guestOffer(model,field.value)?.note;
    if(note)node('p',parent,note).className='cw-guest-limit';
    const pairs=node('dl',parent);
    pairs.className='cw-design-outline';
    for(const [title,content] of designOutline(model)){
      node('dt',pairs,title);
      node('dd',pairs,content);
    }
  }
  function update(text,id,value,previous,scope,n){
    if(field.value!==text){close();render();return;}
    const next=decide(text,id,value);
    validate(next);
    skipped.delete(id);
    if(next!==text){
      history=[...history,{id,previous:previous??null,value}].slice(-40);
      field.value=next;
      if(id==='scope'&&scope)onScope(n,scope);
      writing=true;
      try{field.dispatchEvent(new Event('input',{bubbles:true}));}
      finally{writing=false;}
    }
    return render();
  }
  function render(){
    clearTimeout(timer);timer=null;
    body.replaceChildren();
    delete panel.dataset.review;
    if(guest){
      delete panel.dataset.account;
      if(panel.dataset.buildingOnly){
        delete panel.dataset.buildingOnly;
        guestSubmit.textContent=submitLabel;
      }
    }
    panel.hidden=!field.value.trim();
    status.textContent='';
    if(panel.hidden){close();return;}
    let model;
    try{model=read();}catch(e){close();launch.hidden=true;status.textContent=e.message;return;}
    const {facts,questions,warnings}=model;
    for(const message of warnings)node('p',body,message).setAttribute('role','alert');
    if(facts.length){
      const details=node('details',body);
      node('summary',details,'هذا اللي فهمناه من وصفك');
      const list=node('ul',details);
      for(const fact of facts)node('li',list,fact);
    }
    if(model.stale){
      const {id,label,answer}=model.stale;
      const text=field.value;
      node('p',body,label+' · '+answer);
      button(body,'حذف القرار السابق',()=>{
        try{update(text,id,'',answer);launch.focus();}
        catch(e){errorMessage(e.message);}
      });
    }
    const remaining=questions.filter(waiting).length;
    panel.dataset.review=remaining?'pending':'ready';
    launch.hidden=false;
    launch.textContent=remaining?(remaining===questions.length?'ابدأ الأسئلة':'تابع الأسئلة')+' · '+number(remaining):
      questions.length?'مراجعة الإجابات والموجز':'عرض موجز التصميم';
    const offer=guest&&guestOffer(model,field.value);
    if(offer){
      panel.dataset.account=remaining?'pending':'ready';
      if(offer.note)node('p',body,offer.note).className='cw-guest-limit';
      if(offer.buildingOnly&&!remaining&&guestSubmit){
        panel.dataset.buildingOnly='true';
        guestSubmit.textContent='رسم المبنى فقط على جهازي';
      }
      if(fieldsHint)body.append(fieldsHint);
      node('p',body,(offer.note?'':'تصميم هذا المبنى يحتاج حسابًا مجانيًا. ')+'بعد الدخول اختر «استخدام وصف الزائر» في مشروعك.');
      const link=node('a',body,'دخول لمتابعة الوصف');
      if(fieldsHint)link.setAttribute('aria-describedby',fieldsHint.id);
      link.href='/?signin=1';
      link.className='cw-guest-continue';
    }else node('p',body,'مراجعة مجانية قبل التصميم').className='cw-muted';
    return model;
  }
  function start(id){
    const model=render();
    if(!model)return;
    const first=model.questions.findIndex(q=>id?q.id===id:waiting(q));
    show(model,first<0?model.questions.length:first);
  }
  function show(model,index){
    const text=field.value;
    const {questions}=model;
    const q=questions[index];
    dialog.replaceChildren();
    const head=node('div',dialog);
    head.className='cw-ask-top';
    const position=q?'السؤال '+number(index+1)+' من '+number(questions.length):'مراجعة التصميم';
    let title;
    if(q)node('span',head,position+(q.required?' · مطلوب':' · اختياري'));
    else title=node('h2',head,'موجز التصميم من وصفك');
    const dismiss=button(head,'×',close);
    dismiss.setAttribute('aria-label','إغلاق');
    if(q){
      const meter=node('progress',dialog);
      meter.max=questions.length;meter.value=index+1;
      meter.setAttribute('aria-label',position);
    }
    const content=node('div',dialog);
    content.className='cw-ask-content';
    if(q)title=node('h2',content,q.label);
    title.tabIndex=-1;
    title.id=panel.id+'Prompt';
    const actions=node('div',dialog);
    actions.className='cw-ask-actions';
    if(index>0)button(actions,'السابق',()=>show(model,index-1));
    if(!q){
      outline(content,model);
      if(questions.length)button(content,'مراجعة الأسئلة من البداية',()=>show(model,0));
      button(actions,'تم',()=>{
        close();
        // Finish the review without drawing, signing in or spending anything.
        // A deliberate press of the next action is still required. Escape and
        // × keep their normal focus return to the question launcher.
        const next=guest?body.querySelector('.cw-guest-continue')||guestSubmit:
          panel.closest('#cwDesigner')?.querySelector('#cwDesignFull');
        if(!next||next.disabled||!next.getClientRects().length)return;
        next.focus({preventScroll:true});
        next.scrollIntoView({block:'center'});
      }).className='cw-ask-primary';
    }else{
      content.dataset.question=q.id;
      node('p',content,q.why);
      const choices=node('div',content);
      choices.className='cw-ask-options';
      const error=node('p',content);
      error.setAttribute('role','alert');
      function apply(value,scope){
        let updated;
        try{updated=update(text,q.id,value,q.answer,scope,q.n);}
        catch(e){error.textContent=e.message;error.scrollIntoView?.({block:'nearest'});return;}
        if(!updated)return;
        // Re-read the live list. Choosing a wall or changing the dining room
        // can insert or remove several follow-up questions in one step.
        const current=updated.questions.findIndex(item=>item.id===q.id);
        const target=current<0?index:current+1;
        show(updated,Math.min(target,updated.questions.length));
      }
      for(const [label,value,scope] of q.options){
        const choice=button(choices,label,()=>apply(value,scope));
        if(q.id==='dimensionScope'){
          const symbol=node('span',choice);
          symbol.className=value.startsWith('الأرض')?'cw-plot':'cw-building';
          symbol.setAttribute('aria-hidden','true');
        }
        choice.setAttribute('aria-pressed',String(value===q.selected));
        if(scope && (scope==='total'||q.floors>0)){
          const total=scope==='total'?q.n:q.n*q.floors;
          node('small',choice,'الإجمالي المتوقع '+total+(total>=3&&total<=10?' شقق':' شقة'));
        }
      }
      if(q.unitOnly)button(actions,'أعدّل الوحدة في الوصف',()=>{close();field.focus();});
      if(!q.required||q.count){
        const custom=node('details',content);
        node('summary',custom,'أكتب اختياري');
        const input=node('input',custom);
        input.type='text';input.maxLength=q.count?4:160;
        if(q.count)input.inputMode='numeric';
        input.setAttribute('aria-label',q.label);
        if(q.count)input.placeholder='اكتب العدد';
        if(q.answer&&!q.options.some(([,v])=>v===q.selected)){
          input.value=q.selected;
          custom.open=true;
        }else if(!q.options.length)custom.open=true;
        const save=()=>{
          if(!input.value.trim()){error.textContent='اكتب اختيارك أولًا.';input.focus();return;}
          apply(input.value.trim());
        };
        input.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();save();}});
        button(custom,'استخدام اختياري',save).className='cw-ask-primary';
      }
      if(!q.required && q.answer)button(content,'مسح الاختيار',()=>apply(''));
      if(!q.required || q.answer){
        button(actions,q.answer?'التالي':'تخطّي',()=>{
          if(!q.answer){skipped.add(q.id);render();}
          show(model,index+1);
        });
      }
    }
    actions.hidden=!actions.children.length;
    if(!dialog.open)dialog.showModal();
    content.scrollTop=0;
    title.focus({preventScroll:true});
  }
  field.addEventListener('input',()=>{
    clearTimeout(timer);
    if(!writing){skipped.clear();close();}
    if(!field.value.trim()){history=[];render();return;}
    timer=setTimeout(render,220);
  });
  return {
    render,errorMessage,
    restore(saved){skipped.clear();history=Array.isArray(saved?.history)?saved.history.slice(-40):[];close();render();},
    snapshot(){
      const {original,answers}=splitDecisions(field.value);
      return {original,answers:Object.fromEntries(answers),history};
    },
    check({quick=false}={}){
      // A quick submit can beat the input debounce. Settle the panel above
      // the confirmation first, so it cannot push the focused choice away.
      if(timer!=null)render();
      const {questions,warnings,conflict}=read();
      if(conflict)throw new Error(conflict);
      const missing=questions.find(q=>q.required&&!(q.count?/^[1-9]\d{0,3}$/.test(q.answer||''):q.options.some(([,v])=>v===q.answer)));
      if(guest&&differentDistribution(questions))throw new Error(flatLimit);
      if(missing){start(missing.id);throw new Error((missing.id==='scope'?'حدّد نطاق العدد قبل التصميم. ':'نحتاج قرارك قبل التصميم. ')+missing.label);}
      // A unit question can resolve its own warning. Ask it before showing
      // a non-actionable warning, then re-check on the next deliberate submit.
      if(quick && warnings.length)throw new Error(warnings[0]);
      if(guest&&panel.dataset.account&&!panel.dataset.buildingOnly)
        throw new Error('تابع بوصفك في حسابك أو عدّل الوصف قبل الرسم على جهازك.');
    }
  };
}
