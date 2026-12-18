import {decide, reviewBrief, splitDecisions} from '../core/brief-decisions.mjs';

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
export function installDecisions(panel,field,{guest=false,context=()=>({}),onScope=()=>{},validate=()=>{}}={}) {
  let timer,editing=null,history=[];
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
  const body=node('div',panel);
  function read(){
    if(field.value.length>60000)throw new Error('الوصف طويل جدًا للمراجعة المحلية. اختصره إلى ٦٠ ألف حرف أو أقل.');
    return reviewBrief(field.value,context());
  }
  function errorMessage(message){
    status.textContent=message;
    status.scrollIntoView?.({block:'nearest'});
  }
  function render() {
    clearTimeout(timer);timer=null;
    const text=field.value;
    body.replaceChildren();
    panel.hidden=!text.trim();
    status.textContent='';
    if(panel.hidden)return;
    let model;
    try{model=read();}catch(e){status.textContent=e.message;return;}
    const {facts,questions,warnings,original}=model;
    node('h3',body,'هذا اللي فهمناه من وصفك');
    if(facts.length){
      const list=node('ul',body);
      for(const fact of facts)node('li',list,fact);
    }else node('p',body,'راجع النص في خانة الوصف. ما عندنا قياسات مؤكدة حتى الآن.');
    for(const message of warnings)node('p',body,message).setAttribute('role','alert');
    if(guest && /(?:فيلا|فيللا|فلة|بيت|منزل|خزف)/.test(original)){
      node('p',body,'على جهازك نرسم العمائر السكنية والمستودعات فقط. تقدر تنقل وصفك للمراجعة بعد الدخول.');
      node('a',body,'دخول لمتابعة الوصف').href='/?signin=1';
    }
    if(guest)node('p',body,'لمتابعة وصفك بعد الدخول ارجع لهذا التبويب.').className='cw-muted';
    const pending=questions.filter(q=>!q.answer || q.id===editing);
    const done=questions.filter(q=>q.answer && q.id!==editing);
    node('p',body,(pending.length?'قرارات قبل التصميم ('+pending.length+'). ':'')+'المراجعة هنا مجانية. غيّر ما كتبته في الوصف أو عدّل اختياراتك هنا.').className='cw-muted';
    let more;
    for(const [i,q] of [...pending,...done].entries()){
      const shown=Math.max(3,pending.filter(q=>q.required).length);
      if(i===shown && pending.length>shown){
        more=node('details',body);
        node('summary',more,'بقية الأسئلة ('+(pending.length-shown)+')');
      }
      const answered=q.answer && q.id!==editing;
      const card=node('article',!answered&&more?more:body);
      card.className='cw-brief-candidate';
      card.dataset.question=q.id;
      node('strong',card,q.label);
      if(answered){
        node('p',card,q.answer);
        const scope=q.options.find(([,v])=>v===q.answer)?.[2];
        if(scope && (scope==='total' || q.floors>0)){
          const total=scope==='total'?q.n:q.n*q.floors;
          node('p',card,'الإجمالي المتوقع '+total+(total>=3 && total<=10?' شقق':' شقة'));
        }
        button(card,'تعديل',()=>{editing=q.id;render();focusCard(q.id);}).setAttribute('aria-label','تعديل · '+q.label);
        continue;
      }
      node('p',card,q.why);
      function apply(value,scope){
        if(field.value!==text){render();return;}
        let next;
        try{next=decide(text,q.id,value);validate(next);}catch(error){errorMessage(error.message);return;}
        history=[...history,{id:q.id,previous:q.answer??null,value}].slice(-40);
        editing=null;
        field.value=next;
        if(q.id==='scope')onScope(q.n,scope);
        field.dispatchEvent(new Event('input',{bubbles:true}));
        render();
        status.textContent='تم تعديل الوصف.';
        focusCard(q.id);
      }
      for(const [label,value,scope] of q.options)button(card,label,()=>apply(value,scope));
      if(!q.required||q.count){
        const custom=node('details',card);
        node('summary',custom,'أكتب اختياري');
        const input=node('input',custom);
        input.type='text';input.maxLength=q.count?4:160;
        if(q.count)input.inputMode='numeric';
        input.setAttribute('aria-label',q.label);
        const invalid=node('p',custom);
        invalid.setAttribute('role','alert');
        const save=()=>{
          if(!input.value.trim()){invalid.textContent='اكتب اختيارك أولًا.';input.focus();invalid.scrollIntoView?.({block:'nearest'});return;}
          apply(input.value.trim());
        };
        input.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();save();}});
        button(custom,'استخدام اختياري',save);
        if(!q.required&&q.id!=='frontage')button(card,'ما عندي تفضيل',()=>apply('ما عندي تفضيل'));
      }
    }
  }
  function focusCard(id){
    const card=panel.querySelector('[data-question="'+id+'"]');
    if(card){card.tabIndex=-1;card.focus?.({preventScroll:true});card.scrollIntoView?.({block:'nearest'});}
  }
  field.addEventListener('input',()=>{
    clearTimeout(timer);editing=null;
    if(!field.value.trim()){history=[];render();return;}
    timer=setTimeout(render,220);
  });
  return {
    render,errorMessage,
    restore(saved){history=Array.isArray(saved?.history)?saved.history.slice(-40):[];editing=null;render();},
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
      if(quick && warnings.length)throw new Error(warnings[0]);
      const missing=questions.find(q=>q.required&&!(q.count?/^[1-9]\d{0,3}$/.test(q.answer||''):q.options.some(([,v])=>v===q.answer)));
      const scope=questions.find(q=>q.id==='scope');
      if(guest && scope?.answer && (scope.answer===scope.options[1][1] ? scope.n!==2 : scope.floors>0 && scope.n!==2*scope.floors))
        throw new Error('المسودة على جهازك ترسم شقتين في كل دور. لن نغيّر عددك. تابع بعد تسجيل الدخول أو عدّل الوصف.');
      if(missing){render();throw new Error((missing.id==='scope'?'حدّد نطاق العدد قبل التصميم. ':'نحتاج قرارك قبل التصميم. ')+missing.label);}
    }
  };
}
