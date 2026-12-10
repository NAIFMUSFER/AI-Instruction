// Owner 2026-12-10 (option «أ»): an approved design may help ACS design for other members,
// only once its owner ticks the box (off by default, and offered to the project's owner
// only). The database keeps a copy without names, notes or place (acs_design_library.py);
// «إيقاف استخدامه مرجعًا» deletes that copy at once. Split out of connected-workspace.mjs
// under the 300 KB module cap.
export const REFERENCE={shared:'هذه النسخة مستخدمة مرجعًا لتحسين التصاميم، بلا اسمك ولا اسم المشروع ولا موقعه.',
  offer:'يمكنك السماح لـ ACS باستخدام هذا التصميم المعتمد مرجعًا لتحسين تصاميم المستخدمين الآخرين، بلا اسمك ولا اسم المشروع ولا موقعه. يحفظ ACS هندسة المخطط وبرنامج غرفه فقط، ويمكن لحسابات ACS المسجّلة قراءتها، ويمكنك إيقاف ذلك متى شئت.',
  stop:'إيقاف استخدامه مرجعًا',allow:'السماح باستخدامه مرجعًا',
  added:'أُضيف تصميمك المعتمد مرجعًا بلا اسمك ولا اسم المشروع ولا موقعه. يمكنك إيقاف ذلك في أي وقت.',
  withdrawn:'أوقفنا استخدام هذه النسخة مرجعًا وحذفنا نسختها من مكتبة المراجع.',
  failed:'لم تُحفظ موافقتك على استخدامه مرجعًا، والاعتماد قائم. يمكنك المحاولة من بطاقة النسخة المعتمدة.'};

// view() describes the version on screen: {rid, approved, head, busy}. read(body) asks the
// server without the busy guard (a status), write(body) is the page's own mutating request.
export function createReferenceConsent({$,read,write,view}){
  const known=new Map();   // revision id -> {available, owner, shared}
  let epoch=0;
  function sync(){
    if(!$('cwRefBox'))return;
    const v=view(),ref=v.rid?known.get(v.rid):null,offered=!!ref?.available&&!!ref?.owner;
    $('cwShareRefRow').hidden=!offered||v.approved||!v.head;
    $('cwRefBox').hidden=!offered||!v.approved;
    if(offered&&v.approved){$('cwRefNote').textContent=ref.shared?REFERENCE.shared:REFERENCE.offer;
      $('cwRefToggle').textContent=ref.shared?REFERENCE.stop:REFERENCE.allow;$('cwRefToggle').dataset.shared=String(!!ref.shared);}
    $('cwRefToggle').disabled=v.busy;
  }
  async function load(rid){
    if(!rid||known.has(rid)){sync();return;}
    const mine=++epoch;let found={available:false,owner:false,shared:false};
    try{const r=await read({action:'reference_status',revision_id:rid});
      if(r?.available===true)found={available:true,owner:r.owner===true,shared:r.shared===true};}
    catch{/* not offered: the library is not installed or could not be read */}
    known.set(rid,found);
    if(mine===epoch)sync();
  }
  async function send(rid,share){
    const r=await write({action:share?'share_reference':'withdraw_reference',revision_id:rid});
    known.set(rid,{available:true,owner:true,shared:r?.shared===true});sync();
    return r?.shared===true?REFERENCE.added:REFERENCE.withdrawn;
  }
  return {sync,load,
    // Read before the approval's answer redraws the card (the box is off again after).
    asked:()=>!$('cwShareRefRow').hidden&&$('cwShareRef').checked,
    // After an approval the owner ticked the box for: {text, failed}. The approval stands either way.
    async share(rid){
      try{return {text:await send(rid,true)};}
      catch(error){known.delete(rid);load(view().rid);return {text:REFERENCE.failed,failed:error};}
    },
    toggle:()=>{const rid=view().rid;return send(rid,$('cwRefToggle').dataset.shared!=='true');}};
}
