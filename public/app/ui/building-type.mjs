/* «ما نوع مبناك؟»: type chips above the brief in the signed-in workspace, the way each
   type takes (the quick generator, or the AI designer for a type it does not draw) and
   the designer's free trial, said before the owner writes, and «هل تقصد … أم …؟» when
   the brief's words do not settle the type. The reading is the server's
   (core/building-type.mjs). An owner's choice (a chip, an answer, the form's «نوع
   المبنى», or the type of the saved version) wins over the words he had written, and is
   sent with the quick generation as building_type; a building he describes after it wins
   over the choice, and the page says so. No network, model or approval access. */
import { readBuildingType, namedType, quickRoute, typeName, programOf, trialClosedType, closedBeside, closedQuestion, unplaced } from '../core/building-type.mjs';
import { trialClosed } from '../generated/building-words.mjs';
import { briefStarters, ownerText } from './brief-review.mjs';

// The designs the free trial holds an account to, counted the same way:
// «تصميم كامل واحد» / «تصميمان كاملان» / «5 تصاميم كاملة» / «12 تصميمًا كاملًا» (Western digits, audit VB-12)
// (acs_designer_workspace.designs_text says the server's refusal the same way).
export function designsText(n){
  if(n===1)return 'تصميم كامل واحد';
  if(n===2)return 'تصميمان كاملان';
  const rest=n%100;
  return n+' '+(rest>=3&&rest<=10?'تصاميم كاملة':rest>=11?'تصميمًا كاملًا':'تصميم كامل');
}
// The free-trial limit is told only to the accounts it holds, with the server's own
// number (designer_daily_limit): the owner and QA have none, and a limit of 100 or
// more holds nobody in practice (owner 2026-11-30: the site opened to everyone). The
// number is the whole trial's (owner 2026-12-09) unless designer_limit_scope says 'day'.
export const trialLimit=state=>state?.designer_unlimited!==true&&Number.isInteger(state?.designer_daily_limit)&&state.designer_daily_limit>0?state.designer_daily_limit:null;
// Owner 2026-12-09: free during the trial, then every design is paid at a price
// announced before the trial ends. Told to the accounts the trial holds, not to
// the owner and QA (designer_unlimited).
const AFTER_TRIAL='بعد انتهاء الفترة التجريبية يصبح كل تصميم مدفوعًا بسعر نعلنه قبلها.';
const afterTrial=state=>state?.designer_unlimited===true?'':' '+AFTER_TRIAL;
const perAccount=state=>state?.designer_limit_scope==='day'?' لكل حساب يوميًا':' لكل حساب';
const trialClosedForAccount=state=>state?.designer_daily_limit===0&&state?.designer_unlimited!==true;
const NO_TRIAL_DESIGNS='التصميم الكامل غير متاح لحسابك حاليًا في الفترة التجريبية.';
const DESIGNER_KEYS=['designer_enabled','designer_unlimited','designer_daily_limit','designer_limit_scope','designer_brief_max_chars','designer_text_provider'];
export function fillDesignerFields(out,source){
  // A full state may omit the balance (unlimited, disabled, or unavailable).
  // Only a command without account data may inherit the previous pair.
  if(!Object.hasOwn(out,'designer_daily_limit')&&!Object.hasOwn(out,'designer_remaining')&&!Object.hasOwn(out,'designer_pending')){
    for(const key of ['designer_remaining','designer_pending'])if(Object.hasOwn(source,key))out[key]=source[key];
  }
  for(const key of DESIGNER_KEYS)if(!Object.hasOwn(out,key)&&Object.hasOwn(source,key))out[key]=source[key];
}
export function resetTrialBalance(state){
  const next={...state,designer_remaining:null};
  delete next.designer_pending;
  return next;
}
// The balance as the server says it now, over an older one (a design that failed changed it).
export function takeTrialBalance(state,source){
  const next=resetTrialBalance(state);
  for(const key of ['designer_remaining','designer_pending'])if(Object.hasOwn(source||{},key))next[key]=source[key];
  return next;
}
function hasBalance(state){
  const left=state?.designer_remaining;
  return Number.isInteger(left)&&left>=0&&left<=trialLimit(state);
}
// The account has no design left (none held for a request still open): said on the failure card in
// place of another try, and before the confirmation, never after it. '' when one may be left.
export function trialUsedUp(state){
  if(!trialLimit(state)||!hasBalance(state)||state.designer_remaining!==0||state.designer_pending>0)return '';
  return 'لم يبق لحسابك تصميم كامل '+(state.designer_limit_scope==='day'?'اليوم':'في الفترة التجريبية')+'. يمكنك اختيار «التوليد السريع»، أو مراسلتنا من «تواصل معنا».';
}
// Show the last known allowance before expanding details. A zero limit closes
// the trial for the account. A zero balance may include pending reservations.
export function trialSummary(state){
  if(trialClosedForAccount(state))return NO_TRIAL_DESIGNS;
  const n=trialLimit(state);
  if(!n)return 'مجاني خلال الفترة التجريبية · التفاصيل';
  if(!hasBalance(state))return 'التجربة المجانية · '+designsText(n)+perAccount(state);
  return 'المتاح عند آخر تحديث · '+state.designer_remaining+' من '+n+(state.designer_limit_scope==='day'?' اليوم':' خلال التجربة');
}
function trialBalance(state){
  const limit=trialLimit(state), left=state?.designer_remaining;
  if(!limit||left===undefined)return '';
  if(!hasBalance(state))return ' نتحقق من رصيدك عند إرسال الطلب.';
  const pending=state.designer_pending;
  return ' رصيدك المتاح عند آخر تحديث '+left+' من '+limit+'.'+
    (pending===1?' حُجزت محاولة مؤقتًا لطلب قيد التحقق.':
     Number.isInteger(pending)&&pending>1?' توجد محاولات محجوزة مؤقتًا لطلبات قيد التحقق.':'');
}
// In the paid confirmation: «… وهو مجاني في الفترة التجريبية (تصميمان كاملان لكل حساب).»
export function freeTrialText(state){
  if(trialClosedForAccount(state))return NO_TRIAL_DESIGNS;
  const n=trialLimit(state);
  return (n?'وهو مجاني في الفترة التجريبية ('+designsText(n)+perAccount(state)+').':'وهو مجاني في الفترة التجريبية.')+trialBalance(state)+afterTrial(state);
}
// The same at the head of the list «فهمنا من وصفك», where the whole confirmation stands far below. '' for an account with no limit.
export const designTerms=state=>trialLimit(state)?'مجاني في الفترة التجريبية: '+designsText(trialLimit(state))+perAccount(state)+'. يُحتسب التصميم حين يصلك.':'';
// The usual minutes of a design by the way it is made, for every line that says them.
// text: a written brief answered in one request, measured on the live site to 25 Dec 2026: 17
// designs in 2.5 to 6.8 minutes, a hotel of 48 rooms in 10.4 and six flats from a long
// description in 15.4. session: an uploaded plan, or a brief the first service could not take
// (acs_agent_designer.USUAL_MINUTES).
export const DESIGN_MINUTES=Object.freeze({text:Object.freeze([3,16]),session:Object.freeze([20,37])});
export const usualMinutes=way=>DESIGN_MINUTES[way].join(' إلى ')+' دقيقة';
const usually=(state,uploaded)=>'يستغرق عادةً من '+usualMinutes(!uploaded&&state?.designer_text_provider==='openai'?'text':'session');
// A drawing and a written brief have different turnaround and disclosure copy.
// Keep the trial balance and the conceptual status in both confirmations.
export function designConfirmation(state,briefNotice,planNotice=''){
  const allowance=freeTrialText(state)+(trialLimit(state)?' يُحتسب التصميم حين يصلك، حتى لو احتاج إلى تصحيح قبل الاعتماد، ولا يُحتسب إن لم يكتمل.':'');
  if(planNotice)return 'يفتح المصمم مخططك المرفوع نفسه ويقرأ مقاسات DXF من الملف. يضيف ما تختاره ويعدّ المخططات والمجسم وملف AutoCAD وتقريرًا. راجع المقاسات والفتحات، خصوصًا عند استخدام صورة أو PDF. '+planNotice+' '+briefNotice+' '+usually(state,true)+'، '+allowance+' النتيجة تصميم مبدئي للدراسة، وليست للتنفيذ أو الترخيص.';
  return 'يحوّل المصمم وصفك إلى مخططات ومجسم وملف AutoCAD، ويعرض الافتراضات ونتائج الفحص في التقرير. '+briefNotice+' '+usually(state)+'، '+allowance+' النتيجة تصميم مبدئي للدراسة، وليست للتنفيذ أو الترخيص. يمكنك مغادرة الصفحة والعودة لمتابعته.';
}
// The designer's usual time and how the owner learns it ended (final audit UX-3, P3-3):
// a background tab that follows the job is retitled «✓ اكتملت المهمة» (tabNotice in
// connected-workspace.mjs); a closed one finds the design in the project.
const DESIGN_WAIT=' ويستمر إن غادرت الصفحة: إن بقي التبويب مفتوحًا صار عنوانه «✓ اكتملت المهمة» عند الانتهاء، وإلا تجد التصميم في مشروعك عند عودتك.';
// Above the brief, before the owner writes: the trial and the designer's usual time.
export function trialNote(state){
  if(trialClosedForAccount(state))return NO_TRIAL_DESIGNS;
  const n=trialLimit(state);
  const wait=usually(state)+(state?.designer_text_provider==='openai'?'، ويستمر إذا غادرت الصفحة. يمكنك متابعة تقدّمه عند العودة إلى مشروعك.':DESIGN_WAIT);
  return (n?'مجاني في الفترة التجريبية: '+designsText(n)+perAccount(state)+'.':'مجاني في الفترة التجريبية.')+trialBalance(state)+afterTrial(state)+' '+wait;
}

// The chips, each with a short example brief it fills into an empty description. The
// first SHOWN_TYPES show; «أنواع أخرى» opens the rest in place. A type closed during the
// trial (clinics and hospitals, trialClosed) has no chip (readiness FB-01).
export const typeChips=Object.freeze([
  {id:'apartment',text:'أبغى عمارة سكنية من 3 أدوار على أرض 20 × 25 م، بشقتين في كل دور.'},
  {id:'villa',text:'أبغى فيلا من دورين على أرض 20 × 30 م، فيها مجلس رجال وصالة وأربع غرف نوم.'},
  {id:'warehouse',text:'أبغى مستودعًا 40 × 60 م بارتفاع صافٍ 10 م، مع رصيفي تحميل ومكتب صغير.'},
  {id:'mosque',text:'أبغى مسجدًا جامعًا لـ 500 مصلٍّ على أرض 30 × 40 م، مع مصلى للنساء وميضأة ودورات مياه.'},
  {id:'event_hall',text:'أبغى قاعة مناسبات على أرض 40 × 60 م، بقسم للرجال وقسم للنساء ومطبخ ومواقف.'},
  {id:'istiraha',text:'أبغى استراحة على أرض 30 × 50 م، فيها مجلس كبير ومسبح وجلسات خارجية.'},
  {id:'office',text:'أبغى مبنى مكاتب من 4 أدوار على أرض 25 × 35 م، فيه استقبال وقاعة اجتماعات.'},
  {id:'school',text:'أبغى مدرسة ابتدائية من دورين، فيها 12 فصلًا ومكتبة وصالة رياضية.'},
  {id:'restaurant',text:'أبغى مطعمًا بصالة طعام لـ 80 شخصًا ومطبخ مفتوح وجلسات عائلية.'},
  {id:'hotel',text:'أبغى فندقًا من 6 أدوار فيه 60 غرفة نزلاء ولوبي ومطعم.'},
  {id:'bank_branch',text:'أبغى فرع بنك في الدور الأرضي، فيه صالة عملاء وصرافات وقسم لكبار العملاء.'},
  {id:'auto_showroom',text:'أبغى معرض سيارات بصالة عرض لعشر سيارات ومكتب مبيعات وموقع تسليم.'},
  {id:'auto_workshop',text:'أبغى ورشة صيانة سيارات بستة مواقع صيانة ومستودع قطع غيار.'},
  {id:'cold_store',text:'أبغى مستودع تبريد 30 × 40 م فيه غرفتا تبريد وغرفة تجميد.'},
]);
export const SHOWN_TYPES=6;

// The way a type takes, said on its chip and under the chips. designer: this account
// has the AI designer.
export function routeText(id,designer){
  const name='«'+typeName(id)+'»';
  if(quickRoute(id))return designer?name+': يصمّمه «صمّم بالذكاء الاصطناعي» أدناه، أو التوليد السريع في «متقدم».':name+' يرسمه التوليد السريع.';
  return designer?name+' يصمّمه «صمّم بالذكاء الاصطناعي» أدناه؛ التوليد السريع للسكني والمستودعات فقط.'
    :name+' يحتاج المصمم بالذكاء الاصطناعي، وهو غير متاح لحسابك الآن؛ التوليد السريع للسكني والمستودعات فقط.';
}

// Ask about a brief when its own words (before the form's «نوع المشروع:» line) do not
// settle the type and the owner chose none. An example as written is asked about only
// before the quick generator (quick), which is sent the type; the designer reads its words.
export function typeToAsk(brief,chosen,quick=false){
  const own=ownerText(brief).trim();
  if(chosen||!quick&&briefStarters.some(starter=>starter.text===brief))return null;
  // The text the server's closure reads: a hospital named as a place asks nothing (FB-01 re-review).
  // A clinic beside another building («مجمع مكاتب لشركة تدير عيادات») is asked too, never refused.
  const beside=closedBeside(own);if(beside)return beside;
  if(own.length<20)return null;
  const reading=readBuildingType(unplaced(own));
  return reading.confident?null:reading;
}

// storageKey(): the brief draft's key (the choice is kept beside it).
export function createBuildingType(root,{storageKey,onAsk=()=>{}}){
  const $=id=>root.querySelector('#'+id);
  const brief=$('cwBrief'),select=$('cwType');
  const el=(tag,text,parent,cls)=>{const node=document.createElement(tag);if(text!=null)node.textContent=text;if(cls)node.className=cls;if(parent)parent.append(node);return node;};
  const group=el('fieldset',null,null,'cw-brief-starters cw-type-chips');group.id='cwTypeChips';
  el('legend','ما نوع مبناك؟',group);
  const buttons=el('div',null,group,'cw-starter-buttons');
  const note=el('p','',group,'cw-muted cw-starter-route');note.id='cwTypeRoute';note.setAttribute('role','status');note.hidden=true;
  // The designer's trial and usual time (it was on the designer's card): said before the owner writes.
  const limits=el('details',null,group,'cw-trial');limits.hidden=true;
  const line=el('summary','',limits);
  const trial=el('p','',limits,'cw-muted cw-designer-time');
  const ask=el('div',null,group,'cw-card cw-notice cw-type-ask');ask.id='cwTypeAsk';ask.setAttribute('role','group');ask.hidden=true;
  const askText=el('p','',ask);askText.id='cwTypeAskText';ask.setAttribute('aria-labelledby',askText.id);
  const answers=el('div',null,ask,'cw-starter-buttons');
  const starters=$('cwBriefStarters');
  (starters||root.querySelector('label[for="cwBrief"]')).before(group);
  // Type presets already provide one easy starting point. Keep the full
  // examples below the writer, but surface a chosen example's route and
  // free ready design with the text, before the paid action.
  if(starters){
    group.append($('cwStarterRoute'),$('cwStarterReady'));
    $('cwBriefCount').after(starters);
    const browse=el('button','تصفّح الأمثلة',null,'cw-quiet');
    browse.type='button';browse.id='cwBrowseExamples';browse.setAttribute('aria-controls',starters.id);
    browse.addEventListener('click',()=>{
      starters.scrollIntoView({block:'start'});
      starters.querySelector('[data-brief-starter]:not([hidden])')?.focus({preventScroll:true});
    });
    root.querySelector('#cwBriefForm > h2').before(browse);
  }
  // wordsThen: the type his words named when he chose. replaced: the choice his later words set aside.
  let chosen=null,wordsThen=null,replaced=null,designer=false,expanded=false,state=null,example='';
  const key=()=>storageKey()+':type';
  function keep(){try{chosen?localStorage.setItem(key(),chosen):localStorage.removeItem(key());}catch(e){}}
  function sync(){
    for(const button of buttons.querySelectorAll('[data-type]'))button.setAttribute('aria-pressed',String(button.dataset.type===chosen));
    const instead=!chosen&&replaced?namedType(ownerText(brief.value)):null;
    note.hidden=!chosen&&!instead;
    note.textContent=chosen?routeText(chosen,designer):instead?'وصفك يذكر «'+typeName(instead)+'»، فاعتمدناه بدل «'+typeName(replaced)+'» الذي اخترته قبل كتابته. إن قصدت غيره فاضغط نوعه.':'';
    limits.hidden=!designer;
    line.textContent=trialSummary(state);
    trial.textContent=designer?trialNote(state):'';
  }
  // The form's «نوع المبنى» follows a type the quick generator draws, as an example sets it.
  function follow(id){
    const route=quickRoute(id);
    if(!route||!select||select.value===route)return;
    select.value=route;
    for(const kind of ['input','change'])select.dispatchEvent(new Event(kind,{bubbles:true}));
  }
  function choose(id,{fill=false}={}){
    chosen=programOf(id)&&!trialClosedType(id)?id:null;replaced=null;wordsThen=namedType(ownerText(brief.value));ask.hidden=true;
    if(chosen){follow(chosen);
      const chip=typeChips.find(c=>c.id===chosen);
      // Not over an uploaded plan: the drawing is the request, and the example's plot would be held against it.
      // Switching presets may replace only our own untouched example.
      if(fill&&chip&&(!brief.value.trim()||brief.value===example)&&$('cwStartMode')?.value!=='upload'){
        example=brief.value=chip.text;wordsThen=namedType(ownerText(brief.value));
        brief.dispatchEvent(new Event('input',{bubbles:true}));
      }
    }
    keep();sync();
  }
  function show(){
    buttons.replaceChildren();
    const extra=[];
    typeChips.forEach((chip,index)=>{
      const button=el('button',typeName(chip.id),buttons);
      button.type='button';button.dataset.type=chip.id;button.title=routeText(chip.id,designer);
      if(index>=SHOWN_TYPES){button.hidden=!expanded;extra.push(button);}
      // Pressed again, the choice is undone and the words decide again.
      button.addEventListener('click',()=>{choose(chip.id===chosen?null:chip.id,{fill:true});brief.focus();});
    });
    const more=el('button',null,buttons,'cw-starter-more');more.type='button';more.id='cwMoreTypes';
    const label=()=>{more.textContent=expanded?'أنواع أقل':'أنواع أخرى ('+extra.length+')';more.setAttribute('aria-expanded',String(expanded));};
    label();
    more.addEventListener('click',()=>{expanded=!expanded;label();for(const button of extra)button.hidden=!expanded;if(expanded)extra[0].focus();});
    sync();
  }
  // A change of «نوع المبنى» made by the owner (not by an example) is his choice.
  select?.addEventListener('change',event=>{if(event.isTrusted)choose(select.value);});
  // An explicitly loaded full example supersedes a different preset. A
  // restored draft keeps the owner's chosen type even for similar text.
  brief.addEventListener('cw:starter',()=>{if(chosen)choose(null);});
  // A question already shown goes away once the words settle the type.
  brief.addEventListener('input',event=>{
    if(event.isTrusted||brief.value!==example)example='';
    // A type pressed earlier overrode the building he then described (audit 2026-12-25). With an
    // uploaded plan the drawing is the request, and its type stays the one he chose.
    const named=namedType(ownerText(brief.value));
    if(chosen&&named&&named!==chosen&&named!==wordsThen&&$('cwStartMode')?.value!=='upload'){replaced=chosen;chosen=null;follow(named);keep();}
    if(replaced||chosen)sync();
    if(!ask.hidden&&!typeToAsk(brief.value,chosen))ask.hidden=true;
  });
  // Both submit paths call ask() before any request. Do not insert this
  // fieldset on textarea blur. It moves the pressed action between pointerdown
  // and click, so the first tap after writing can disappear on a phone.
  function open(quick=false){
    const reading=typeToAsk(brief.value,chosen,quick);
    if(!reading){ask.hidden=true;return false;}
    // A type closed during the trial is said, never offered as an answer (FB-01).
    askText.textContent=closedQuestion(reading);
    answers.replaceChildren();
    for(const id of [...new Set([reading.type,reading.runner_up].map(id=>trialClosedType(id)?null:id))]){
      const button=el('button',id?typeName(id):'نوع آخر',answers);button.type='button';
      if(id){button.dataset.answer=id;button.addEventListener('click',()=>{choose(id);brief.focus();});}
      else button.addEventListener('click',()=>{if(!expanded)$('cwMoreTypes').click();buttons.querySelector('[data-type]').focus();});
    }
    ask.hidden=false;
    return true;
  }
  show();
  return {
    // The owner's chosen type, or null.
    chosen:()=>chosen,
    // The building the design is started for, said first on the confirmation: a wrong reading is
    // seen before anything is spent. '' when neither he nor his words settle it.
    line(){
      const id=chosen||namedType(ownerText(brief.value));
      return id?'نوع المبنى: '+typeName(id)+(chosen?'، كما اخترته. ':'، كما في وصفك. '):'';
    },
    // Before «صمّم المشروع بالكامل», or «التالي» (quick): true when the type is asked first.
    ask(quick=false){if(!open(quick))return false;onAsk(askText.textContent);answers.querySelector('button').focus();return true;},
    // The type the description is for when the quick generator does not draw it ({id,label}), or null.
    designerType(){
      const id=chosen||namedType(ownerText(brief.value));
      return id&&!quickRoute(id)?{id,label:typeName(id)}:null;
    },
    // «نوع آخر، أختاره فوق وصفي»: every type in front of him, on a phone too, where they stand above his words.
    show(){
      if(!expanded)$('cwMoreTypes')?.click();
      buttons.querySelector('[data-type]')?.focus({preventScroll:true});group.scrollIntoView({block:'start'});
    },
    // An uploaded plan's type, chosen before it is read or designed (FB-01 re-review): '' when
    // chosen, else the request to choose, the chips shown and the first one focused.
    forUpload(){
      if(chosen)return '';
      if(!expanded)$('cwMoreTypes')?.click();buttons.querySelector('[data-type]')?.focus();
      return trialClosed.upload_type_ar;
    },
    // The brief the designer reads: the owner's answer named in it when his words do not say it.
    forDesigner(text){
      if(!chosen||!text.trim()||readBuildingType(ownerText(text)).type===chosen)return text;
      return text+'\nنوع المبنى: '+typeName(chosen);
    },
    // A project opened: the choice kept with its draft, else the type of its saved version.
    fill(typology){
      example='';replaced=null;wordsThen=namedType(ownerText(brief.value));
      let kept=null;try{kept=localStorage.getItem(storageKey())?localStorage.getItem(key()):null;}catch(e){}
      chosen=programOf(kept)?kept:programOf(typology)&&typology!=='residential'?String(typology):null;
      ask.hidden=true;sync();
    },
    // The workspace state (the designer on or off, its trial).
    update(next){state=next;const on=next?.designer_enabled===true;if(on!==designer){designer=on;show();}else sync();},
  };
}
