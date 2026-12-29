// An explicit, one-use handoff from the visitor to the owner of a private project.
// Never use localStorage as a fallback. It is shared across tabs and accounts.
const lifetime=15*60*1000;
const key='acs_carry_brief', stamp='acs_carry_origin';
// What may lie between the description and the project: the sign-in card and the pages it links to.
const reading=['/terms.html','/privacy.html','/pricing.html','/help.html','/install/'];
const onTheWay=url=>{const u=new URL(url);return u.searchParams.get('signin')==='1' || reading.includes(u.pathname);};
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
    clear();
    if(!text)return;
    sessionStorage.setItem(stamp,JSON.stringify({at:Date.now(),entry:globalThis.navigation?.currentEntry?.key}));
    sessionStorage.setItem(key,text);
  }catch{
    try{clear();}catch{}
    if(text){
      event.preventDefault();
      failed('تعذّر نقل وصفك. انسخه أولًا ثم افتح الدخول من تبويب جديد.');
    }
  }
}
export function takeGuestBrief(){
  try{localStorage.removeItem(key);}catch{}
  try{
    const text=sessionStorage.getItem(key), raw=sessionStorage.getItem(stamp);
    clear();
    const origin=JSON.parse(raw);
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
      const previous=nav.entries().slice(0,nav.currentEntry.index);
      const index=previous.findIndex(e=>e.key===origin.entry);
      if(index<0 || previous.slice(index+1).some(e=>!onTheWay(e.url)))return null;
    }
    return {text,expires:origin.at+lifetime};
  }catch{return null;}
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
    // His own project, its description empty and on the screen: his words go in, as if typed.
    // They are saved and reviewed like typed ones; no design starts.
    if(!field.value.trim() && fits && field.offsetParent){
      pending=null;fill(editor,field,handoff.text);return;
    }
    const box=document.createElement('section');
    box.id='cwGuestTransfer';box.className='cw-card';box.setAttribute('aria-label','نقل وصف الزائر');
    const message=document.createElement('p');
    message.textContent='لديك وصف من تجربة الزائر. هل تريد استخدامه في «'+selector.selectedOptions[0].dataset.name+'»؟ سنُبقي أي وصف حالي كما هو.';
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
    const checkAccount=event=>{if((!event.key || event.key==='acs_supabase_session_v1')&&!valid())discard();};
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
