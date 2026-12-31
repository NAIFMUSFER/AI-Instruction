import {decide, designOutline, localAccessRequest, reviewBrief, splitDecisions} from '../core/brief-decisions.mjs';

import {familySize,householdBasis,householdNames} from '../core/household.mjs';
import { closedRequest, readBuildingType, unplaced } from '../core/building-type.mjs';
import { OTHER_BUILDING } from '../generated/building-words.mjs';
import {previewRoute} from './guest-brief-transfer.mjs';

function differentDistribution(questions){
  const q=questions.find(item=>item.id==='scope');
  if(!q?.answer)return false;
  if(q.answer===q.options[1][1])return q.n!==2;
  return q.n%2!==0||q.n>12||(q.floors>0&&q.n!==2*q.floors);
}
// A question whose answer changes the design, still open.
const unanswered=q=>q.required&&!(q.count?/^[1-9]\d{0,3}$/.test(q.answer||''):q.options.some(([,v])=>v===q.answer));
const flatLimit='المسودة على جهازك ترسم شقتين في كل دور حتى ٦ أدوار. احتفظ بالعدد الذي طلبته وتابع في حسابك، أو عدّل الوصف.';

// Only the requested building can be drawn locally. A warehouse gate, for
// instance, is outside the local design and cannot silently be dropped.
function guestOffer({villa,original,questions,warnings,facts},text){
  // letters that say nothing about a building are no reason to open an account
  if(!facts.length)return null;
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
  // Two things he wrote that he said hold together: kept by his own words, so other words ask again.
  // ``asked``: brought up once when he pressed a start; the next press goes on, whatever he left open.
  const settled=new Set(), asked=new Set();
  const waiting=q=>!q.answer&&(q.required||!skipped.has(q.id));
  // The in-progress guest text belongs to one history entry, never all projects.
  function pendingText(){
    const scope=window.ACS_AUTH?.storageScope?.(), state=historyState();
    return scope && state?.acsScope===scope && typeof state.acsDescription==='string'?state.acsDescription:null;
  }
  if(guest){
    const scope=window.ACS_AUTH?.storageScope?.();
    if(!field.value)field.value=pendingText()??'';
    const remember=()=>{
      try{window.history.replaceState({...historyState(),acsScope:scope,acsDescription:field.value},'');}catch(e){}
    };
    field.addEventListener('input',remember);
    // Back inside the page (ui/back-step.mjs) lands on an entry that holds an older text.
    window.addEventListener('popstate',()=>{if(field.value||historyState()?.acsDescription)remember();});
  }
  function historyState(){return window.history.state;}
  panel.setAttribute('aria-label','مراجعة الوصف قبل التصميم');
  const status=node('p',panel);
  status.setAttribute('role','status');
  const isolated=guest&&!!globalThis.ACS_API?.previewSignIn;
  const reason=guest&&!isolated?node('p',panel):null;
  if(reason)reason.hidden=true;
  let preview;
  function offerPreview(){
    if(!isolated)return false;
    if(!preview?.isConnected){
      preview=previewRoute(field);
      status.after(preview);
    }
    return true;
  }
  // An account link, never a submit. The guest can start from their words
  // without agreeing to this device's layout or completing its questions.
  // It opens «إنشاء حساب», and the description goes with them (outside check of 29 Dec 2026).
  const direct=guest?node('a',panel):null, directLabel=direct&&node('strong',direct);
  if(direct){
    direct.id='guestDirectDesign';
    direct.href='/?signin=1&signup=1';
    direct.hidden=true;
    node('small',direct,'ينتقل وصفك معك إلى مشروعك (النص فقط)، والأسئلة تكمّلها قبل التسجيل أو بعده.');
  }
  function read(){
    if(field.value.length>60000)throw new Error('الوصف طويل جدًا للمراجعة المحلية. اختصره إلى ٦٠ ألف حرف أو أقل.');
    return reviewBrief(field.value,{...context(),settled});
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
  // Closed by the page when its step went off screen (ui/dialogs.mjs): the question stays as he
  // left it, the answer he was typing included, and opens again while the description is the same.
  let heldFor=null;
  dialog.addEventListener('close',()=>{
    if(dialog.open)return;
    const held=dialog.dataset.held;delete dialog.dataset.held;
    if(held)heldFor=field.value;
    else dialog.replaceChildren();
  });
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
    return write(text,decide(text,id,value),[{id,previous:previous??null,value}],scope,n);
  }
  // A household review is one atomic edit: validate the final text before
  // saving anything or notifying the draft and guest handoff listeners.
  function write(text,next,changes,scope,n){
    if(field.value!==text){close();render();return;}
    validate(next);
    for(const {id} of changes)skipped.delete(id);
    if(next!==text){
      history=[...history,...changes].slice(-40);
      field.value=next;
      if(changes[0]?.id==='scope'&&scope)onScope(n,scope);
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
      direct.hidden=true;
      if(reason)reason.hidden=true;
      preview?.remove();
      direct.className='';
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
    const {facts,unread,guesses,ideas,questions,warnings}=model;
    inviteHousehold(body,model);
    for(const message of warnings)node('p',body,message).setAttribute('role','alert');
    const details=facts.length?node('details',body):null;
    if(details){
      node('summary',details,'هذا اللي فهمناه من وصفك');
      // He sees at once that everything he wrote is there (outside check of 29 Dec 2026).
      details.open=guest;
      const list=node('ul',details);
      list.className='cw-understood';
      for(const fact of facts){
        const at=fact.indexOf(' · '),item=node('li',list);
        if(at<0){item.textContent=fact;continue;}
        node('b',item,fact.slice(0,at));node('span',item,' · '+fact.slice(at+3));
      }
    }
    if(unread.length){
      const box=node('div',body);
      box.className='cw-unread';
      node('b',box,'لم نفهم هذا');
      const list=node('ul',box);
      for(const quote of unread.slice(0,8))node('li',list,'«'+quote+'»');
      if(unread.length>8)node('li',list,'وعبارات أخرى، عددها '+number(unread.length-8));
      // The nearest name, asked and never taken by itself: «قبوو» may be «قبو» (owner, 29 Dec 2026).
      for(const {word,instead,start,end} of guesses.slice(0,3))button(box,'«'+word+'»: تقصد «'+instead+'»؟',()=>{
        const text=field.value;
        if(text.slice(start,end)!==word)return;
        try{write(text,text.slice(0,start)+instead+text.slice(end),[]);launch.focus();}
        catch(e){errorMessage(e.message);}
      });
      node('p',box,'هل تقصد به شيئًا في التصميم؟ اكتبه بكلمات أخرى. وإذا تركته بقي في وصفك كما كتبته'+(facts.length?'، ويقرؤه المصمم الذكي معه':'')+'.');
    }
    if(ideas.length){
      const box=node('div',body);
      box.className='cw-ideas';
      node('b',box,'وش تحب نبدأ به؟');
      node('p',box,'اختر فكرة ونكتبها تحت كلامك، وتقدر تعدّلها.');
      for(const [label,words] of ideas)button(box,label,()=>{
        const text=field.value.trimEnd();
        try{write(field.value,text+'\n'+words,[]);field.focus();}
        catch(e){errorMessage(e.message);}
      });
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
    launch.hidden=!facts.length&&!questions.length;
    launch.textContent=remaining?(remaining===questions.length?'ابدأ الأسئلة':'تابع الأسئلة')+' · '+number(remaining):
      questions.length?'مراجعة الإجابات والموجز':'عرض موجز التصميم';
    const offer=guest&&guestOffer(model,field.value);
    if(guest){
      direct.hidden=isolated||!facts.length||!!closedRequest(model.original);
      directLabel.textContent=!offer?'سجّل مجانًا للتصميم الكامل بالذكاء الاصطناعي':model.villa?'سجّل مجانًا وصمّم فيلتك':'سجّل مجانًا وصمّم مبناك';
      if(offer&&fieldsHint)direct.setAttribute('aria-describedby',fieldsHint.id);else direct.removeAttribute('aria-describedby');
    }
    if(offer){
      panel.dataset.account=remaining?'pending':'ready';
      if(!offerPreview()){
        reason.textContent='توزيعات الضيف الجاهزة لا تغطّي كل تفاصيل وصفك.'+(offer.note?'':' تصميم هذا المبنى يحتاج حسابًا مجانيًا.');
        reason.hidden=false;
        direct.className='cw-guest-continue';
      }
      if(offer.note)node('p',body,offer.note).className='cw-guest-limit';
      if(offer.buildingOnly&&!remaining&&guestSubmit){
        panel.dataset.buildingOnly='true';
        guestSubmit.textContent='رسم المبنى فقط على جهازي';
      }
      if(fieldsHint)body.append(fieldsHint);
      if(facts.length>8){
        button(details,'العودة إلى خيارات التصميم',()=>{
          const target=preview?.isConnected?preview.querySelector('button'):direct;
          target.focus({preventScroll:true});
          target.scrollIntoView({block:'center'});
        });
      }
    }else if(!guest)node('p',body,'مراجعة مجانية قبل التصميم').className='cw-muted';
    if(guest&&facts.length&&(!offer||panel.dataset.buildingOnly)){
      node('p',body,'المسودة على جهازك محدودة بتوزيعات جاهزة ولا تستخدم الذكاء الاصطناعي.').className='guest-local-scope';
    }
    return model;
  }
  function start(id){
    const model=render();
    if(!model)return;
    const held=heldFor;heldFor=null;
    if(!id&&held!==null&&held===field.value&&dialog.children.length){dialog.showModal();return;}
    if(!id){resume(model);return;}
    const first=model.questions.findIndex(q=>q.id===id);
    show(model,first<0?model.questions.length:first);
  }
  // Freeze only answers already completed before this pass. Back still
  // reaches choices made during the pass, including dependent questions.
  // A full review from the outline deliberately includes every answer.
  function resume(model){
    const done=new Set(model.questions.filter(q=>!waiting(q)).map(q=>q.id));
    if(done.size===model.questions.length)show(model,model.questions.length);
    else show(model,0,done);
  }
  const visible=(model,done)=>done?model.questions.filter(q=>!done.has(q.id)||waiting(q)):model.questions;
  function frame(every,at,heading,section){
    const q=every[at];
    // The wall's own details are counted apart: choosing a wall must not make «١ من ١» jump to «٢ من ٤».
    const questions=q?every.filter(item=>(item.group||'')===(q.group||'')):every, index=q?questions.indexOf(q):at;
    if(q?.group)section=q.group;
    dialog.replaceChildren();
    const head=node('div',dialog);
    head.className='cw-ask-top';
    const dynamic=q?.id==='household';
    const position=dynamic?section:section+' '+number(index+1)+' من '+number(questions.length);
    let title;
    if(q)node('span',head,position+(q.required?' · مطلوب':q.id==='clash'?' · للتأكد':' · اختياري'));
    else title=node('h2',head,heading);
    const dismiss=button(head,'×',close);
    dismiss.setAttribute('aria-label','إغلاق');
    if(q&&!dynamic){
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
    function present(){
      actions.hidden=!actions.children.length;
      if(!dialog.open)dialog.showModal();
      content.scrollTop=0;
      title.focus({preventScroll:true});
    }
    return {content,actions,present};
  }
  function inviteHousehold(parent,model,returnTo){
    const family=model.household;
    if(!family)return;
    const saved=Object.keys(family.saved).length;
    const label=saved?'راجع توزيع غرف الأسرة':'وزّع الغرف حسب الأسرة';
    const open=button(parent,label,()=>{
      // A click may beat the text input debounce. Never apply the old
      // project's survey or create a second dialog over an existing question.
      let current;
      try{current=read();}catch(e){errorMessage(e.message);return;}
      if(current.household)askHousehold(current,returnTo);
    });
    open.className='cw-family-start';
    open.setAttribute('aria-haspopup','dialog');
  }
  function askHousehold(model,returnTo){
    const text=field.value;
    const {saved,initial,questions,review,compositionIssue}=model.household;
    const draft={...saved};
    let countsEntered=initial;
    const exit=returnTo||close;
    const summary=()=>step(questions(draft).length);
    function step(index,editing=false){
      const steps=questions(draft),q=steps[index];
      const {content,actions,present}=frame(steps,index,'توزيع غرف الأسرة','احتياجات الأسرة');
      const error=node('p',content);
      error.setAttribute('role','alert');
      const warn=message=>{error.textContent=message;error.scrollIntoView?.({block:'nearest'});};
      function save(setTotal){
        const result=review(draft);
        if(result.conflict){warn(result.conflict);return;}
        const changes=[];
        for(const id of Object.keys(householdNames)){
          if(saved[id]!==draft[id])changes.push({id,previous:saved[id]??null,value:draft[id]||''});
        }
        const {answers}=splitDecisions(text);
        if(setTotal&&result.setTotal){
          changes.push({id:'villaBedrooms',previous:answers.get('villaBedrooms')??null,value:String(result.total)});
          changes.push({id:'bedroomBasis',previous:answers.get('bedroomBasis')??null,value:householdBasis});
        }else if(!result.keepBasis&&answers.has('bedroomBasis')){
          changes.push({id:'bedroomBasis',previous:answers.get('bedroomBasis'),value:''});
        }
        try{
          const next=changes.reduce((brief,{id,value})=>decide(brief,id,value),text);
          const updated=write(text,next,changes);
          if(!updated)return;
          resume(updated);
        }catch(e){warn(e.message);}
      }
      if(editing)button(actions,'رجوع',summary);
      else if(index>0)button(actions,'السابق',()=>step(index-1));
      else if(returnTo)button(actions,'رجوع',exit);
      if(!q){
        const result=review(draft);
        const lines=Object.entries(draft);
        if(!lines.length)node('p',content,'لم تضف أي تفضيلات للأسرة.');
        if(result.complete&&result.rooms.length){
          node('strong',content,'عدد غرف النوم في اختياراتك · '+number(result.total)).className='cw-family-total';
        }
        if(!result.complete&&lines.length)
          node('p',content,'التوزيع جزئي. راجع عدد الغرف في وصفك مع احتساب أي غرف مذكورة مسبقًا.');
        const replacing=result.fixed&&result.setTotal;
        if(replacing)node('p',content,'سيتغيّر إجمالي غرف النوم من '+number(result.fixed)+' إلى '+number(result.total)+' عند الاعتماد.');
        else if(result.fixed)node('p',content,'الإجمالي المحدّد في وصفك · '+number(result.fixed)+'، ويشمل غرف الأسرة والضيوف.');
        if(result.conflict){
          warn(result.conflict);
          button(content,'أراجع توزيع الغرف',()=>step(0));
          button(content,'أعدّل الوصف دون حفظ الإجابات',()=>{close();field.focus();});
        }else{
          const label=replacing?'حدّث الإجمالي إلى '+number(result.total):result.setTotal?'اعتمد التوزيع والإجمالي':'اعتمد التفضيلات';
          if(lines.length||Object.keys(saved).length){
            if(!replacing)node('p',content,result.setTotal?'الإجمالي يشمل غرف المبيت المختارة. راجع التفاصيل قبل إضافتها للوصف.':'لن يتغيّر عدد غرف النوم في وصفك.');
            button(actions,label,()=>save(result.setTotal)).className='cw-ask-primary';
          }else button(actions,'رجوع للأسئلة',exit);
        }
        // Each choice can be revised here without replaying the rest of the
        // interview. Keep the draft private until the final confirmation.
        if(lines.length){
          const list=node('dl',content);
          list.className='cw-family-review';
          steps.forEach(({id,options},i)=>{
            const row=node('div',list);
            const rooms=options?.find(([label])=>label===draft[id])?.[1];
            const count=rooms&&result.complete?' · '+number(rooms):'';
            node('dt',row,householdNames[id]+count);
            const value=node('dd',row);
            node('span',value,draft[id]?number(draft[id]):'لم تحدّد');
            const edit=button(value,draft[id]?'تعديل':'إضافة',()=>step(i,true));
            edit.setAttribute('aria-label',edit.textContent+' '+householdNames[id]);
          });
        }
      }else{
        content.dataset.question=q.id;
        node('p',content,q.why);
        const answer=value=>{
          const changedCounts=q.id==='household'&&draft.household!==value;
          if(changedCounts){
            delete draft.adults;
            delete draft.children;
          }
          if(value)draft[q.id]=value;
          else delete draft[q.id];
          if(editing&&!changedCounts)summary();
          else step(index+1);
        };
        if(q.id==='household'){
          if(compositionIssue&&draft.household===saved.household)warn(compositionIssue);
          if(initial&&(!draft.household||compositionIssue))node('p',content,'هذه قراءتنا لوصفك. صحّح الأعداد قبل المتابعة.');
          const counts=node('div',content);
          counts.className='cw-family-counts';
          const fields=['البالغون','الأولاد','البنات'].map((label,i)=>{
            const input=node('input',node('label',counts,label));
            input.type='text';input.inputMode='numeric';input.autocomplete='off';
            input.placeholder='٠';input.setAttribute('aria-label',label);
            input.value=countsEntered?number(countsEntered[i]):'';
            return input;
          });
          const proceed=()=>{
            const entered=fields.map(el=>el.value);
            let size;
            try{size=familySize(entered);}catch(e){warn(e.message);return;}
            countsEntered=entered;
            answer(size);
          };
          for(const input of fields)input.addEventListener('keydown',event=>{
            if(event.key==='Enter'){event.preventDefault();proceed();}
          });
          const total=node('p',content);
          total.setAttribute('role','status');
          const preview=()=>{
            const values=fields.map(input=>input.value.trim());
            if(!values.some(Boolean)){
              total.textContent='مثال لأم وأب وولدين وبنت، اكتب ٢ للبالغين و٢ للأولاد و١ للبنات.';
              return;
            }
            // Share validation with the saved answer. Invalid drafts must not
            // show a stale total or silently count a fractional entry.
            try{total.textContent='إجمالي أفراد الأسرة · '+number(familySize(values).split(' ')[0]);}
            catch{total.textContent='';}
          };
          for(const input of fields)input.addEventListener('input',preview);
          preview();
          if(Object.keys(saved).length)button(content,'مسح تفضيلات الأسرة ومراجعة التغيير',()=>{
            for(const key of Object.keys(draft))delete draft[key];
            countsEntered=null;
            step(questions(draft).length);
          });
          button(actions,'متابعة',proceed).className='cw-ask-primary';
        }else{
          const choices=node('div',content);
          choices.className='cw-ask-options';
          for(const [label] of q.options){
            const choice=button(choices,label,()=>answer(label));
            choice.setAttribute('aria-pressed',String(draft[q.id]===label));
          }
        }
        button(actions,draft[q.id]?'مسح وتخطّي':'تخطّي',()=>answer(''));
      }
      present();
    }
    step(0);
  }
  function show(model,index,done){
    const text=field.value;
    const questions=visible(model,done);
    const returnTo=()=>show(model,index,done);
    const q=questions[index];
    const {content,actions,present}=frame(questions,index,'موجز التصميم من وصفك','السؤال');
    if(index>0)button(actions,'السابق',()=>show(model,index-1,done));
    if(!q){
      outline(content,model);
      inviteHousehold(content,model,returnTo);
      if(model.questions.length)button(content,'مراجعة الأسئلة من البداية',()=>show(model,0));
      button(actions,'تم',()=>{
        close();
        // Finish the review without drawing, signing in or spending anything.
        // A deliberate press of the next action is still required. Escape and
        // × keep their normal focus return to the question launcher.
        const next=guest?panel.querySelector('.cw-guest-continue,.guest-copy-brief')||guestSubmit:
          panel.closest('#cwDesigner')?.querySelector('#cwDesignFull');
        if(!next||next.disabled||!next.getClientRects().length)return;
        next.focus({preventScroll:true});
        next.scrollIntoView({block:'center'});
      }).className='cw-ask-primary';
    }else{
      content.dataset.question=q.id;
      node('p',content,q.why);
      if(q.id==='villaBedrooms')inviteHousehold(content,model,returnTo);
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
        const nextQuestions=visible(updated,done);
        const current=nextQuestions.findIndex(item=>item.id===q.id);
        const target=current<0?index:current+1;
        show(updated,Math.min(target,nextQuestions.length),done);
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
      if(q.keep)button(choices,q.keep,()=>{
        settled.add(q.label);
        const updated=render();
        if(updated)show(updated,Math.min(index,visible(updated,done).length),done);
      });
      if(q.unitOnly||q.id==='clash')button(actions,q.unitOnly?'أعدّل الوحدة في الوصف':q.fix||'أعدّل الوصف بنفسي',()=>{close();field.focus();});
      if(q.id!=='clash'&&(!q.required||q.count)){
        // Nothing to choose from (the land's size, the wall's height): the box itself, not a line to open.
        const typed=!q.options.length, custom=node(typed?'div':'details',content);
        if(typed)custom.className='cw-ask-typed';
        else node('summary',custom,'أكتب اختياري');
        const input=node('input',custom);
        input.type='text';input.maxLength=q.count?4:160;
        if(q.count)input.inputMode='numeric';
        input.setAttribute('aria-label',q.label);
        if(q.count)input.placeholder='اكتب العدد';
        else if(q.id==='dimensionScope')input.placeholder='٢٠ × ٢٥ أو ٤٠٠';
        if(q.answer&&!q.options.some(([,v])=>v===q.selected)){
          input.value=q.selected;
          custom.open=true;
        }
        const save=()=>{
          if(!input.value.trim()){error.textContent='اكتب اختيارك أولًا.';input.focus();return;}
          apply(input.value.trim());
        };
        input.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();save();}});
        button(custom,typed?'متابعة':'استخدام اختياري',save).className='cw-ask-primary';
      }
      if(!q.required && q.answer)button(content,'مسح الاختيار',()=>apply(''));
      if(q.id!=='clash'&&(!q.required||q.answer)){
        button(actions,q.answer?'التالي':'تخطّي',()=>{
          if(!q.answer){skipped.add(q.id);render();}
          show(model,index+1,done);
        });
      }
    }
    present();
  }
  field.addEventListener('input',()=>{
    clearTimeout(timer);
    if(direct)direct.hidden=true;
    if(reason)reason.hidden=true;
    preview?.remove();
    if(!writing){skipped.clear();close();}
    if(!field.value.trim()){history=[];render();return;}
    timer=setTimeout(render,220);
  });
  return {
    render,errorMessage,
    afterGuestRecovery(){
      // Auto-recovery puts the last drawn model back. In this same history
      // entry the guest may already have started (or cleared) another brief.
      if(!guest)return;
      const pending=pendingText();
      if(pending!==null)field.value=pending;
      render();
    },
    // A renderer may discover unsupported details after the first review.
    // Keep the description and the next action together, including on mobile.
    showPreviewRoute(){
      if(!isolated||!field.value.trim()||closedRequest(field.value))return false;
      if(timer!=null)render();
      offerPreview();
      preview.querySelector('button').focus({preventScroll:true});
      preview.scrollIntoView({block:'center'});
      return true;
    },
    restore(saved){skipped.clear();history=Array.isArray(saved?.history)?saved.history.slice(-40):[];close();render();},
    snapshot(){
      const {original,answers}=splitDecisions(field.value);
      return {original,answers:Object.fromEntries(answers),history};
    },
    // What a full design doubts in the description, one line each (design-start.mjs says them
    // and lets the owner start all the same): the contradiction, or every open question.
    doubts(){
      if(timer!=null)render();
      const {questions,conflict}=read();
      return conflict?[conflict]:questions.filter(q=>unanswered(q)||q.id==='clash').map(q=>q.label);
    },
    // ``doubts`` (a list, the quick generation): the contradiction and the reading's warnings are kept
    // there and said once in its confirmation; a question that is still open is asked as before.
    check({quick=false,doubts=null}={}){
      // A quick submit can beat the input debounce. Settle the panel above
      // the confirmation first, so it cannot push the focused choice away.
      if(timer!=null)render();
      const {questions,warnings,conflict}=read();
      const doubt=text=>{if(!doubts)throw new Error(text);if(!doubts.includes(text))doubts.push(text);};
      if(conflict)doubt(conflict);
      const clash=questions.find(q=>q.id==='clash');
      if(clash&&asked.has(clash.label)){if(doubts)doubt(clash.label);}
      else if(clash){asked.add(clash.label);start('clash');throw new Error('سؤال واحد قبل أن نكمل. '+clash.label);}
      const missing=questions.find(unanswered);
      if(guest&&differentDistribution(questions))throw new Error(flatLimit);
      if(missing){start(missing.id);throw new Error((missing.id==='scope'?'حدّد نطاق العدد قبل التصميم. ':'نحتاج قرارك قبل التصميم. ')+missing.label);}
      // A unit question can resolve its own warning. Ask it before showing
      // a non-actionable warning, then re-check on the next deliberate submit.
      if(quick)for(const warning of warnings)doubt(warning);
      if(guest&&panel.dataset.account&&!panel.dataset.buildingOnly)
        throw new Error('تابع بوصفك في حسابك أو عدّل الوصف قبل الرسم على جهازك.');
    }
  };
}
