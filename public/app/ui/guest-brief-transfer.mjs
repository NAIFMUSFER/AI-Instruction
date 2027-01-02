// An explicit, one-use handoff from the visitor to the owner of a private project.
// Never use localStorage as a fallback. It is shared across tabs and accounts.
// An isolated build cannot transfer sessionStorage to the official site.
// Only a deliberate copy touches the clipboard. Navigation is a separate action.
export function previewRoute(field, partial=false){
  const box=document.createElement('section');
  box.className='guest-preview-route';
  const add=(tag,text)=>{
    const el=document.createElement(tag);
    el.textContent=text;
    box.append(el);
    return el;
  };
  const title=add('strong',partial?'المسودة المحلية تغطّي جزءًا من وصفك فقط.':'توزيعات الضيف لا تغطّي طلبك بالكامل. لم نغيّر الرسم.');
  box.setAttribute('aria-label',title.textContent);
  add('p','لتجربة التصميم الكامل بالذكاء الاصطناعي، انسخ وصفك ثم سجّل الدخول في الموقع الرئيسي والصقه في مشروعك.');
  const copy=add('button','نسخ الوصف');
  copy.type='button';
  copy.className='guest-copy-brief';
  const link=add('a','تسجيل الدخول للتصميم الكامل ↗');
  link.className='guest-open-designer';
  link.href=globalThis.ACS_API.previewSignIn;
  link.target='_blank';
  link.rel='noopener noreferrer';
  link.referrerPolicy='no-referrer';
  add('small','يفتح الموقع في تبويب جديد. لا ينتقل وصفك تلقائيًا. راجع التكلفة قبل تأكيد التصميم.');
  const status=add('p','');
  status.setAttribute('role','status');
  let attempt=0;
  copy.addEventListener('click',async()=>{
    const text=field.value, token=++attempt;
    if(!text.trim())return;
    const current=()=>token===attempt && box.isConnected && !box.hidden && field.value===text;
    status.textContent='';
    try{
      await navigator.clipboard.writeText(text);
      if(current())status.textContent='تم نسخ الوصف. ألصقه في مشروعك بعد الدخول.';
    }catch{
      if(!current())return;
      status.textContent='تعذّر النسخ التلقائي. حدّدنا وصفك، اختر «نسخ» من جهازك.';
      field.focus();
      field.select();
    }
  });
  return box;
}

const lifetime=15*60*1000;
const key='acs_carry_brief', stamp='acs_carry_origin', account='acs_supabase_session_v1';
// What may lie between the description and the project: the sign-in card, the pages it links to, and the
// first page, which their «الرئيسية» opens (boot/engine-guard.js carriedFor keeps the same list).
// The published host names a page without «.html», and writes the links to it that way.
const reading=['/','/terms','/privacy','/pricing','/help','/install/'];
const onTheWay=url=>{const u=new URL(url);return u.searchParams.get('signin')==='1' || reading.includes(u.pathname.replace(/\.html$/,''));};
function clear(){
  sessionStorage.removeItem(key);
  sessionStorage.removeItem(stamp);
}
export function carryGuestBrief(event,field,failed){
  const link=event.target?.closest?.('a[href^="/?signin=1"]');
  if(!link || event.defaultPrevented || event.button>0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey ||
      (link.target && link.target!=='_self'))return;
  const text=/[?&]example=/.test(link.getAttribute('href'))?'':(field?.value||'').trim();
  try{
    // Words kept for an account whose project did not open wait for it, unless new ones are written.
    if(text || !/"owner":/.test(sessionStorage.getItem(stamp)))clear();
    if(!text)return;
    // An account already open in this browser may be another person's: its project is asked about first.
    // (ACS_AUTH.loadSession() answers null on the visitor's page, whoever is signed in.)
    sessionStorage.setItem(stamp,JSON.stringify({at:Date.now(),entry:globalThis.navigation?.currentEntry?.key,
      open:!!localStorage.getItem(account)}));
    sessionStorage.setItem(key,text);
  }catch{
    try{clear();}catch{}
    if(text){
      event.preventDefault();
      failed('تعذّر نقل وصفك. انسخه أولًا ثم افتح الدخول من تبويب جديد.');
    }
  }
}
// ``back``: taken by the visitor's own page, which may be the very one the words left.
export function takeGuestBrief(back=false){
  try{localStorage.removeItem(key);}catch{}
  try{
    const text=sessionStorage.getItem(key);
    let origin=null;try{origin=JSON.parse(sessionStorage.getItem(stamp));}catch{}
    // Kept for one account when its project did not open (boot/engine-guard.js keepHere): they wait for it.
    if(origin?.owner && origin.owner!==globalThis.ACS?.authSession?.user?.id && Date.now()-origin.at<lifetime)return null;
    clear();
    if(!text || !Number.isSafeInteger(origin?.at) || globalThis.opener)return null;
    const age=Date.now()-origin.at;
    if(age<0 || age>=lifetime)return null;
    // sessionStorage can be copied when a window is opened. Require this history's
    // originating entry where supported. A sign-in redirect may sit between them.
    // Google's page empties the list of entries; the tab that left for Google and came back with
    // the answer to that very request is the same tab (boot/engine-guard.js marks both ends).
    const google=Number.isSafeInteger(origin.google) && origin.google===globalThis.ACS_AUTH?.googleTrip();
    if(origin.entry && !google){
      const nav=globalThis.navigation;
      const previous=nav.entries().slice(0,nav.currentEntry.index+(back?1:0));
      // `here`: the page that kept them before it was opened again (boot/engine-guard.js keepHere).
      const reached=from=>{
        const index=from?previous.findIndex(e=>e.key===from):-1;
        return index>=0 && previous.slice(index+1).every(e=>onTheWay(e.url));
      };
      if(!(origin.here && origin.here===nav.currentEntry.key) && !reached(origin.entry) && !reached(origin.here))return null;
    }
    try{sessionStorage.setItem('acs_first_used',String(Date.now()));}catch{}   // boot/landing.js: older copies on the pages behind are old
    return {text,expires:origin.at+lifetime,open:origin.open!==false};
  }catch{return null;}
}
// He left the sign-up card without signing up: his words are in the visitor's box again.
export function returnGuestBrief(field){
  if(!field || field.value.trim())return false;
  const copy=takeGuestBrief(true);
  if(!copy)return false;
  field.value=copy.text;field.dispatchEvent(new Event('input',{bubbles:true}));
  return true;
}

// Says where the words came from, for as long as they are the ones he wrote before signing in.
function fill(editor,field,text){
  const line=document.createElement('p'),drop=document.createElement('button');
  line.id='cwGuestFilled';line.className='cw-guest-filled';
  drop.id='cwDropGuestBrief';drop.type='button';drop.textContent='إزالته';drop.setAttribute('aria-label','إزالة الوصف المنقول');
  line.append('هذا وصفك الذي كتبته قبل الدخول. ',drop);
  editor.setGuestBrief(text);
  field.before(line);
  const leave=()=>{if(field.value===text)return;line.remove();field.removeEventListener('input',leave);};
  field.addEventListener('input',leave);
  drop.onclick=()=>{editor.setGuestBrief('');field.focus();};
}

let pending;
export function bindGuestBrief(project){
  const owner=window.ACS?.authSession?.user?.id;
  const copy=takeGuestBrief();
  if(copy)pending={...copy,owner,project};
  // A failed request can be retried in this page, never for a different owner/project.
  if(!pending || !owner || pending.owner!==owner || pending.project!==project){pending=null;return;}
  const handoff=pending;
  const valid=()=>pending===handoff && Date.now()<handoff.expires &&
    window.ACS?.authSession?.user?.id===owner && window.ACS_AUTH.loadSession()?.user?.id===owner &&
    window.ACS.projectId===project;
  return function offer(editor,editRequest){
    const field=document.getElementById('cwBrief'), selector=document.getElementById('cwProject');
    const owned=()=>valid() && selector.value===project && selector.selectedOptions[0]?.dataset.shared==='false';
    if(!owned() || !field || field.value.trim()===handoff.text){pending=null;return;}
    const fits=!(field.maxLength>0 && handoff.text.length>field.maxLength);
    // The account he opened from the card, its project's description empty and on the screen: his
    // words go in, as if typed. They are saved and reviewed like typed ones; no design starts.
    if(!handoff.open && !field.value.trim() && fits && field.offsetParent){
      pending=null;fill(editor,field,handoff.text);return;
    }
    const box=document.createElement('section');
    box.id='cwGuestTransfer';box.className='cw-card';box.setAttribute('aria-label','نقل وصف الزائر');
    const message=document.createElement('p');
    const mail=window.ACS.authSession?.user?.email;
    message.textContent='لديك وصف من تجربة الزائر. هل تريد استخدامه في «'+selector.selectedOptions[0].dataset.name+'»؟ سنُبقي أي وصف حالي كما هو.'+
      (handoff.open&&mail?' الحساب المفتوح هنا: '+mail+'.':'');
    const actions=document.createElement('div');actions.className='cw-actions';
    const use=document.createElement('button'), cancel=document.createElement('button');
    use.id='cwUseGuestBrief';use.type=cancel.type='button';use.className='cw-primary';
    use.textContent='استخدام وصف الزائر';cancel.id='cwCancelGuestBrief';cancel.textContent='إلغاء النقل';
    actions.append(use,cancel);box.append(message,actions);
    document.getElementById('cwStatus').parentElement.after(box);
    const discard=()=>{
      if(pending===handoff)pending=null;
      box.remove();clearTimeout(timer);
      selector.removeEventListener('change',discard);
      window.removeEventListener('pagehide',discard);
      window.removeEventListener('storage',checkAccount);
    };
    const checkAccount=event=>{if((!event.key || event.key===account)&&!valid())discard();};
    const timer=setTimeout(discard,handoff.expires-Date.now());
    selector.addEventListener('change',discard);
    window.addEventListener('pagehide',discard);
    window.addEventListener('storage',checkAccount);
    cancel.onclick=()=>{discard();selector.focus();};
    use.onclick=()=>{
      const allowed=owned();
      discard();
      if(!allowed)return;
      editRequest();
      if(field.value.trim() || !fits){
        editor.offerGuestCopy(handoff.text);
        const copy=document.querySelector('#cwBriefStarters details:last-of-type');
        if(copy){copy.open=true;copy.querySelector('textarea')?.focus();}
      }else{
        field.value=handoff.text;field.dispatchEvent(new Event('input',{bubbles:true}));
      }
    };
  };
}
