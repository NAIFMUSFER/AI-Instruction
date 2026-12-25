/* ============================================================
   public/app/trust/wiring.js
   مُستخرَج من public/index.html بـ tools/frontend_split.js (F-09).
   المصدر المولِّد: hand-written · DOM · IndexedDB · network
   لا تحرّره يدوياً إن كان مولَّداً — حرّر المولّد وأعِد التوليد.
   ============================================================ */
import { __ACS_SHARED } from '../shared-state.js';
import { ACS_AUTHORING_SPEC } from '../generated/authoring.js';
import { statusEl } from '../render/scene.js';
import { ACS_TRUST } from './core.js';
import { contentOf, designOf, keepAsOwnProject, openStore, saveDraft } from './saved-design.mjs';
import { acsGenerateFromServer, lastBuilding, restoreProject, shownDesign } from '../ui/workspace-ui-wiring.js';
import { journey } from '../core/journey.mjs';

/* ===== ACS PRODUCTION TRUST WIRING (hand-written · DOM · IndexedDB · network) =====
   الطبقة الوحيدة التي تلمس المتصفّح. كل منطقٍ قابلٍ للاختبار يعيش في النواة
   النقيّة أعلاه؛ ما هنا هو التوصيل وحده: IndexedDB، DOM، BroadcastChannel،
   واعتراض مسارات الشبكة القائمة. لا نظام إشعارات ثانٍ: نُعيد استعمال
   #status و#reportBox و#engineWarn وشريط رسائل مساحة العمل كما هي.
   كتلة مكتوبة يدوياً — لا يولّدها مولّد ولا تُقارَن بايتياً. */
(function ACS_TRUST_WIRING(){
'use strict';
const T=ACS_TRUST;
window.ACS=window.ACS||{};
const $=id=>document.getElementById(id);
const escT=s=>String(s==null?'':s).replace(/[&<>"]/g,
  c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

/* ═══════════ 0 · إعلان النواة على window (قابل للفحص من الاختبارات) ═══════════ */
window.ACS.trust        = T;
window.ACS.errorStates  = T.errorStates;
window.ACS.errorCodeMap = T.errorCodeMap;
window.ACS.resolveErrorState = r=>T.resolveErrorState(r);
window.ACS.errorStateCoverage = c=>T.errorStateCoverage(c);
window.ACS.concurrency  = T.concurrency;

/* ═══════════ 1 · F-15 · الحفظ المحلي على IndexedDB ═══════════ */
const P=T.persistence;
const DB_NAME='acs_local_project';
const ST_REC='records', ST_META='meta', ST_VER='design_versions';
const PTR_KEY='pointer';
let pState={pointer:null, records:[], last_good:null, last_error:null,
            last_saved_at_ms:null};
let pStatusKey='IDLE', pLastCode='', pDbError=null, pRecovered=null;

function storageScope(){
  const auth=window.ACS_AUTH;
  if(auth&&typeof auth.storageScope==='function')return auth.storageScope();
  return ['localhost','127.0.0.1','::1','[::1]'].includes(location.hostname)?DB_NAME:null;
}

function idbOpen(){
  const scope=storageScope();
  return scope?openStore(scope):Promise.reject(new Error('Authenticated project required for local storage'));
}
function idbTx(db, stores, mode, work){
  return new Promise((res,rej)=>{
    let tx;
    try{ tx=db.transaction(stores,mode); }catch(e){ rej(e); return; }
    let out=null;
    tx.oncomplete=()=>res(out);
    tx.onerror=()=>rej(tx.error||new Error('transaction failed'));
    tx.onabort=()=>rej(tx.error||Object.assign(new Error('transaction aborted'),
                                               {name:'AbortError'}));
    try{ out=work(tx); }catch(e){ try{tx.abort();}catch(_e){} rej(e); }
  });
}
function req(r){ return new Promise((res,rej)=>{
  r.onsuccess=()=>res(r.result); r.onerror=()=>rej(r.error); }); }

async function pReadAll(){
  const db=await idbOpen();
  let recs=[], ptr=null;
  try {
    await idbTx(db,[ST_REC,ST_META],'readonly',tx=>{
      tx.objectStore(ST_REC).getAll().onsuccess=e=>{ recs=e.target.result||[]; };
      tx.objectStore(ST_META).get(PTR_KEY).onsuccess=e=>{ ptr=e.target.result||null; };
    });
  } finally { db.close(); }
  return {records:recs, pointer:ptr};
}

/* What this window last read or wrote (saved-design.mjs `seen`), the visitor's designs that
   left the screen since the last save, and the saves of this window, one after the other. */
let pSeen={id:null,content:''}, pLeft=[], pTurn=Promise.resolve();
const guestKeeps=()=>!!window.ACS.guest && !window.ACS.memberStudio
  && (window.ACS.guestRecoveryPending!==false || !!window.ACS.guestRecoveryReadable);
/* A design about to leave the page (ui/shown-design.mjs), as it is now. */
window.ACS.designLeaves=()=>{ if(!guestKeeps()) return;
  const design=pProject(); if(design.model && design.own!==false) pLeft.push(design); };
/* الكتابة المعاملاتية في saved-design.mjs: سجلّ جديد ⇒ قراءة تحقّق ⇒ قلب المؤشّر ⇒ تقليم.
   لا نكتب فوق السجلّ السليم الوحيد أبداً، ولا يحلّ تصميمٌ محلّ آخر قبل حفظ الآخر مستقلاً. */
function pSave(project, origin){
  const run=pTurn.then(()=>pWrite(project,origin||'AUTOSAVE'));
  pTurn=run.catch(()=>{});
  return run;
}
async function pWrite(project, origin){
  // A temporary guest sample must not replace a snapshot still being recovered.
  // Fail closed before guest UI initialization as well as during a slow read.
  if(window.ACS.guest && window.ACS.guestRecoveryPending!==false)
    return {ok:false,code:'RECOVERY_PENDING'};
  if(window.ACS.guest && (!window.ACS.guestRecoveryReadable || (origin==='AUTOSAVE' && !window.ACS.guestAutosaveReady)))
    return {ok:false,code:'RECOVERY_UNAVAILABLE'};
  // another window's newer design is still there: the line that says so stays while it is asked again
  if(pStatusKey!=='CHANGED') pSetStatus('SAVING');
  const guest=!!window.ACS.guest, left=guest?pLeft.slice():[];
  let db=null;
  try{
    db=await idbOpen();
    const r=await saveDraft(db, project, {left, seen:pSeen, origin,
      owns:saved=>guest && (saved.own??(saved.notes?.length>0 || !window.ACS.guestWorkspace?.untouched?.(saved.model)))});
    pLeft=pLeft.filter(design=>!left.includes(design));
    if(r.written){
      pSeen={id:r.plan.new_record_id, content:contentOf(r.written)};
      pApply(P.applyWriteResult(pState,r.plan,{ok:true}));
    }
    if(r.kept) document.dispatchEvent(new CustomEvent('acs:design-kept',{detail:{count:r.kept}}));
    if(guest && project.model !== lastBuilding) pSetStatus('IDLE');
    else if(r.code==='EXAMPLE'){ pSetStatus('EXAMPLE'); document.dispatchEvent(new CustomEvent('acs:design-behind')); }
    return {ok:true, code:r.code, record_id:r.plan?r.plan.new_record_id:null};
  }catch(e){
    if(e?.code==='DRAFT_CHANGED'){
      pLastCode=e.code; pSetStatus('CHANGED');
      document.dispatchEvent(new CustomEvent('acs:draft-changed',{detail:{here:e.here===true}}));
      return {ok:false, code:e.code};
    }
    const r=P.applyWriteResult(pState, {new_record:true}, {ok:false, error:e});
    pApply(r);
    return {ok:false, code:typeof e?.code==='string'?e.code:r.code, error_name:String(e&&e.name||'')};
  }finally{ if(db) try{ db.close(); }catch(_e){} }
}
/* What this window holds, as projects of their own; resolves to the one on screen. */
async function pKeepApart(){
  for(const design of pLeft) await keepAsOwnProject(design);
  pLeft=[];
  return keepAsOwnProject(pProject());
}
function pApply(r){
  pState=r.state; pLastCode=r.code;
  pSetStatus(r.status==='SAVED'?'SAVED':(r.code==='STORAGE_QUOTA'?'QUOTA':'FAILED'));
  /* Review finding 22 (core/journey.mjs): the visitor's own draft saved on this
     device, or its save failed with its code. The example is not the visitor's. */
  if(window.ACS.guest && window.ACS.guestRecoveryReadable){
    let own=false;
    try{ own=window.ACS.guestWorkspace?.savedSubject?.()==='draft'; }catch(e){ own=false; }
    if(own && r.status==='SAVED') journey('saved',{surface:'visitor',kind:'save'});
    else if(own) journey('failed',{surface:'visitor',code:r.code});
  }
  if(r.code==='STORAGE_QUOTA') showErrorState({class:'STORAGE_QUOTA',
    operation:'LOCAL_SAVE', request_id:''});
}
function pSetStatus(key){
  pStatusKey=key;
  const L=P.statusLabel(key);
  const guestLabel=$('guestSaveStatus');
  if(guestLabel && !window.ACS.guestRecoveryPending && window.ACS.guestRecoveryReadable){
    // Review 12: the visitor's bar says what is saved, the example or his own draft.
    let subject=null;
    try{ subject=window.ACS.guestWorkspace?.savedSubject?.()||null; }catch(e){ subject=null; }
    guestLabel.textContent=P.statusLabel(key, subject).ar;
    const download=$('guestDownload');
    if(download) download.hidden=key!=='FAILED' && key!=='QUOTA';
  }
  const el=$('acsSaveState'); if(!el) return;
  el.setAttribute('data-acs-save', L.key);
  el.setAttribute('data-tone', L.tone);
  el.innerHTML='<span class="ar" lang="ar">'+escT(L.ar)+'</span>'
    +'<span class="en" lang="en" dir="ltr">'+escT(L.en)+'</span>'
    +(pState.last_saved_at_ms
      ?('<span class="ts" lang="ar"> · '
        +escT(new Date(pState.last_saved_at_ms).toLocaleTimeString('ar'))+'</span>')
      :'');
}
async function pRecover(){
  const scope=storageScope();
  if(!scope)return {ok:false,code:'AUTH_REQUIRED'};
  let all;
  try{ all=await pReadAll(); }
  catch(e){ pDbError=P.classifyStorageError(e); pSetStatus('FAILED');
            return {ok:false, code:pDbError}; }
  if(scope!==storageScope())return {ok:false,code:'PROJECT_CHANGED'};
  const pick=P.chooseRecovery(all.records);
  pState={pointer:all.pointer, records:all.records.map(r=>r&&r.record_id),
          last_good:pick.chosen_id, last_error:null,
          last_saved_at_ms:pick.chosen?pick.chosen.saved_at_ms:null};
  pRecovered=pick;
  /* الحجر لا يحذف: يُعلَّم السجلّ الفاسد ويُنقل جانباً، ولا يقع أصلاً إن لم
     يبقَ سجلّ سليم واحد. */
  if(pick.quarantine.length){
    try{
      const db=await idbOpen();
      await idbTx(db,[ST_REC],'readwrite',tx=>{
        const s=tx.objectStore(ST_REC);
        pick.quarantine.forEach(id=>{ if(!id) return;
          const g=s.get(id);
          g.onsuccess=()=>{ const rec=g.result; if(!rec) return;
            rec.quarantined=true; rec.quarantined_at_ms=Date.now();
            s.put(rec); }; }); });
      db.close();
    }catch(e){ /* الحجر تحسين لا شرط — فشله لا يفقد شيئاً */ }
  }
  if(!pick.chosen){
    pSetStatus('IDLE');
    if(pick.rejected.length) pBanner(pick);
    return {ok:false, code:pick.code, rejected:pick.rejected};
  }
  const d=P.decode(pick.chosen);
  if(!d.ok){ pSetStatus('FAILED'); pBanner(pick); return {ok:false, code:d.code}; }
  d.project.design_id=designOf(d.project);
  pSeen={id:pick.chosen_id, content:contentOf(d.project)};
  pSetStatus('RECOVERED');
  pBanner(pick, d);
  return {ok:true, code:'RECOVERED', project:d.project, migrated:d.migrated,
          record_id:pick.chosen_id};
}
function pBanner(pick, decoded){
  const box=$('acsRecoverBox'); if(!box) return;
  const bad=pick.rejected.length;
  let h='';
  if(decoded&&decoded.ok){
    h+='<div class="acs-rec-line"><b lang="ar">وُجد عمل محفوظ محلياً على هذا الجهاز</b>'
      +'<span lang="en" dir="ltr">Work saved locally on this device was found</span></div>'
      +'<div class="acs-rec-meta" lang="ar">النسخة <code dir="ltr">'+escT(decoded.revision_id||'—')+'</code>'
      +' · البصمة <code dir="ltr">'+escT(String(decoded.model_hash||'').slice(0,10))+'</code>'
      +' · '+escT(new Date(decoded.saved_at_ms||0).toLocaleString('ar-u-nu-latn'))
      +(decoded.migrated?' · حُوِّل من صيغة حفظ أقدم':'')+'</div>'
      +'<div class="acs-rec-act">'
      +'<button type="button" id="acsRecRestore" class="ghost">استعادة هذا العمل / Restore</button>'
      +'<button type="button" id="acsRecDismiss" class="ghost">تجاهل / Dismiss</button></div>';
  }
  if(bad){
    h+='<div class="acs-rec-bad"><b lang="ar">سجلّات محلية لم تُقبل — لم تُحذف</b>'
      +'<span lang="en" dir="ltr">Local records were not accepted — nothing was deleted</span>'
      +'<ul>'+pick.rejected.map(r=>'<li dir="ltr">'+escT(r.record_id||'(no id)')
        +' — '+escT(r.code)+'</li>').join('')+'</ul></div>';
  }
  box.innerHTML=h; box.style.display=h?'block':'none';
  const rb=$('acsRecRestore');
  if(rb) rb.onclick=()=>{
    if(decoded.project&&decoded.project.model){
      try{ restoreProject(decoded.project,{saved:true}); }catch(e){}
      statusEl.textContent='✓ استُعيد آخر عمل محفوظ محلياً على هذا الجهاز.';
    }
    box.style.display='none'; };
  const db2=$('acsRecDismiss');
  if(db2) db2.onclick=()=>{ box.style.display='none'; };
}
async function pClear(){
  const ok=window.confirm('سيُمسح كل ما هو محفوظ محلياً لهذا المشروع على هذا الجهاز '
    +'ولا يمكن التراجع. صدّر نسخة احتياطية أولاً إن أردت الاحتفاظ بها.\n\n'
    +'This deletes everything saved locally for this project on this device and '
    +'cannot be undone. Export a backup first if you want to keep it.');
  if(!ok) return {ok:false, code:'CANCELLED'};
  try{
    const db=await idbOpen();
    await idbTx(db,[ST_REC,ST_META,ST_VER],'readwrite',tx=>{
      tx.objectStore(ST_REC).clear(); tx.objectStore(ST_META).delete(PTR_KEY);
      tx.objectStore(ST_VER).clear(); });
    db.close();
    pState={pointer:null,records:[],last_good:null,last_error:null,last_saved_at_ms:null};
    pSeen={id:null,content:''}; pLeft=[];
    pSetStatus('IDLE');
    const box=$('acsRecoverBox'); if(box){ box.innerHTML=''; box.style.display='none'; }
    return {ok:true, code:'CLEARED'};
  }catch(e){ return {ok:false, code:P.classifyStorageError(e)}; }
}
function pProject(){
  const guest=!!window.ACS.guest, shown=shownDesign.saved();
  // `own`: the visitor's, not an example as it was drawn.
  const example=guest && window.ACS.guestWorkspace?.savedSubject?.()==='example';
  return {contract:'acs-local-project-payload/1',
    project_id:'default',
    current_revision:(window.ACS_CURRENT_REVISION||null),
    model:(typeof lastBuilding!=='undefined')?lastBuilding:null,
    ...shown,
    own:!example||shown.notes.length>0,
    generation_in_flight:!!ACS_GEN_IN_FLIGHT};
}

/* ═══════════ 1b · نسخ التصميم التي يعتمدها المهندس ═══════════════════════
   تختلف عن AUTOSAVE: لا تدخل في تقليم السجلات الدوّارة، ولا تُستبدل عند توليد
   نموذج جديد. كل نسخة سجلّ P.encode متحقق الهاش، محفوظ محلياً على هذا الجهاز. */
async function vList(){
  const db=await idbOpen(); let rows=[];
  await idbTx(db,[ST_VER],'readonly',tx=>{
    tx.objectStore(ST_VER).getAll().onsuccess=e=>{ rows=e.target.result||[]; }; });
  db.close();
  return rows.filter(r=>P.validateRecord(r).usable).sort((a,b)=>(b.saved_at_ms||0)-(a.saved_at_ms||0));
}
async function vSave(){
  const project=pProject();
  if(!project.model) return {ok:false,code:'NO_MODEL'};
  const now=Date.now(), current=await vList();
  const enc=P.encode(project,{now:now,origin:'DESIGN_VERSION',project_id:'default',
    record_id:'ver_'+now+'_'+T.hash(T.canonical(project.model)).slice(0,10)});
  if(!enc.ok) return enc;
  const rec=enc.record;
  rec.version_number=current.reduce((m,r)=>Math.max(m,Number(r.version_number)||0),0)+1;
  rec.version_label='V'+rec.version_number; rec.accepted=false; rec.saved_by_user=true;
  const db=await idbOpen();
  await idbTx(db,[ST_VER],'readwrite',tx=>tx.objectStore(ST_VER).put(rec)); db.close();
  await vRender();
  return {ok:true,code:'VERSION_SAVED',record_id:rec.record_id,label:rec.version_label};
}
async function vRestore(id){
  const db=await idbOpen(); let rec=null;
  await idbTx(db,[ST_VER],'readonly',tx=>{
    tx.objectStore(ST_VER).get(id).onsuccess=e=>{rec=e.target.result||null;}; }); db.close();
  const d=P.decode(rec);
  if(!d.ok||!d.project||!d.project.model) return {ok:false,code:d.code||'VERSION_INVALID'};
  restoreProject(d.project);
  try{ if(typeof statusEl!=='undefined'&&statusEl)
    statusEl.textContent='✓ استُعيدت '+(rec.version_label||'نسخة محفوظة')+' — يمكنك متابعة التعديل أو توليد نسخة جديدة.'; }catch(e){}
  return {ok:true,code:'VERSION_RESTORED',label:rec.version_label};
}
async function vAccept(id){
  const db=await idbOpen();
  await idbTx(db,[ST_VER],'readwrite',tx=>{
    const s=tx.objectStore(ST_VER), g=s.getAll();
    g.onsuccess=()=>{ (g.result||[]).forEach(r=>{r.accepted=r.record_id===id; s.put(r);}); }; });
  db.close(); await vRender(); return {ok:true,code:'VERSION_ACCEPTED'};
}
async function vDelete(id){
  const db=await idbOpen();
  await idbTx(db,[ST_VER],'readwrite',tx=>tx.objectStore(ST_VER).delete(id)); db.close();
  await vRender(); return {ok:true,code:'VERSION_DELETED'};
}
function vShowBar(show){ const bar=$('acsDesignVersionBar'); if(bar) bar.classList.toggle('acs-hidden',show===false); }
async function vRender(){
  const box=$('acsDesignVersionList'), st=$('acsDesignVersionState'); if(!box) return [];
  const rows=await vList();
  if(!rows.length){ box.innerHTML='<span lang="ar">لا توجد نسخ محفوظة بعد.</span>'; return rows; }
  box.innerHTML='<b>نسخ التصميم المحفوظة</b><br>'+rows.map(r=>
    '<div class="acs-rec-act" data-version="'+escT(r.record_id)+'">'
    +'<b>'+escT(r.version_label||'نسخة')+(r.accepted?' ⭐':'')+'</b> · '
    +escT(new Date(r.saved_at_ms||0).toLocaleString('ar-u-nu-latn'))+'<br>'
    +'<button type="button" class="ghost" data-vrestore="'+escT(r.record_id)+'">فتح</button> '
    +'<button type="button" class="ghost" data-vaccept="'+escT(r.record_id)+'">اعتماد ⭐</button> '
    +'<button type="button" class="ghost" data-vdelete="'+escT(r.record_id)+'">حذف</button></div>').join('');
  box.querySelectorAll('[data-vrestore]').forEach(b=>b.onclick=()=>vRestore(b.dataset.vrestore));
  box.querySelectorAll('[data-vaccept]').forEach(b=>b.onclick=()=>vAccept(b.dataset.vaccept));
  box.querySelectorAll('[data-vdelete]').forEach(b=>b.onclick=()=>vDelete(b.dataset.vdelete));
  if(st){ st.textContent=(rows.length===1?'نسخة واحدة':rows.length===2?'نسختان':rows.length<=10?rows.length+' نسخ':rows.length+' نسخة')+' محفوظة على هذا الجهاز'; st.classList.remove('acs-hidden'); }
  return rows;
}

function pDownload(name, mime, text){
  const blob=new Blob([text],{type:mime});
  const url=URL.createObjectURL(blob);
  const a=document.createElement('a');
  a.href=url; a.download=name; a.rel='noopener';
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(()=>{ try{ URL.revokeObjectURL(url); }catch(e){} },30000);
}

window.ACS.persistence={
  /* النواة النقيّة كما هي — هي المُختبَرة في Node */
  encode:P.encode, decode:P.decode, validateRecord:P.validateRecord,
  chooseRecovery:P.chooseRecovery, planWrite:P.planWrite,
  applyWriteResult:P.applyWriteResult, classifyStorageError:P.classifyStorageError,
  statusLabel:P.statusLabel, assertNoCloudClaim:P.assertNoCloudClaim,
  exportBackup:P.exportBackup, restoreBackup:P.restoreBackup,
  CONTRACT:P.CONTRACT, SCHEMA_VERSION:P.SCHEMA_VERSION, CODES:P.CODES,
  /* غلاف IndexedDB */
  save:(origin)=>pSave(pProject(), origin||'MANUAL'),
  recover:()=>pRecover(),
  keepApart:()=>pKeepApart(),
  clear:()=>pClear(),
  state:()=>JSON.parse(JSON.stringify(pState)),
  status:()=>({key:pStatusKey, label:P.statusLabel(pStatusKey),
               last_code:pLastCode, db_error:pDbError}),
  lastRecovery:()=>pRecovered?{code:pRecovered.code, chosen_id:pRecovered.chosen_id,
    accepted:pRecovered.accepted.length, rejected:pRecovered.rejected.slice(),
    preserved:pRecovered.preserve.slice(), quarantined:pRecovered.quarantine.slice()}:null,
  storage_kind:'INDEXEDDB_LOCAL_TO_THIS_DEVICE',
  is_cloud_backup:false
};
window.ACS.designVersions={save:vSave,list:vList,restore:vRestore,accept:vAccept,remove:vDelete,render:vRender,
  storage_kind:'INDEXEDDB_LOCAL_TO_THIS_DEVICE',is_cloud_backup:false};

/* ═══════════ 2 · حالات الخطأ الظاهرة — مسار عرض واحد ═══════════ */
function showErrorState(res, onRetry, onLocal){
  const st=T.resolveErrorState(res||{});
  const box=$('reportBox');
  const rid=st.request_id||'';
  const wait=st.retry_after?(' — أعِد المحاولة بعد '+T.waitText(st.retry_after)):'';
  if(box){
    box.className='report open';
    box.innerHTML=
      '<div class="acs-err" data-acs-error="'+escT(st.class)+'" role="alert">'
      +'<div class="acs-err-h" lang="ar">✕ '+escT(st.ar)+'</div>'
      +'<div class="acs-err-en" lang="en" dir="ltr">'+escT(st.en)+'</div>'
      /* The support line in plain Arabic: the state's code and the request id stay
         as they are, for support; the rest says whether trying again helps. */
      +'<div class="acs-err-meta" lang="ar">'
        +'رمز الحالة <code dir="ltr">'+escT(st.class)+'</code>'
        +' · إعادة المحاولة '+(st.retryable?'قد تنجح':'لن تفيد')
        +' · تكرار الطلب '+(st.retry_safe_for_operation?'آمن':'غير مضمون: ربما وصل الطلب')
        +(st.http?(' · رمز الخادم '+escT(String(st.http))):'')
        +escT(wait)
        +(rid?(' · معرّف الطلب <code id="acsReqId" dir="ltr">'+escT(rid)+'</code>')
             :' · <span data-acs-noreqid="1">معرّف الطلب غير متاح، فلا نعرف إن وصل الطلب</span>')
      +'</div>'
      +'<div class="acs-err-act">'
        +(st.show_retry_button
          ?'<button id="acsRetryBtn" type="button">إعادة المحاولة / Retry</button>':'')
        +'<button id="acsLocalBtn" type="button">توليد محلي تقريبي (ليس ناتج المحرّك) / Local approximation</button>'
      +'</div></div>';
    const rb=$('acsRetryBtn'); if(rb&&onRetry) rb.onclick=onRetry;
    const lb=$('acsLocalBtn');
    if(lb){ if(onLocal) lb.onclick=onLocal; else lb.style.display='none'; }
  }
  try{ if(typeof statusEl!=='undefined'&&statusEl)
    statusEl.textContent='✕ '+st.ar+(rid?(' · معرّف الطلب '+rid):''); }catch(e){}
  const live=$('acsLiveRegion');
  if(live) live.textContent=st.ar+' — '+st.en;
  return st;
}
window.ACS.showErrorState=(res,onRetry,onLocal)=>showErrorState(res,onRetry,onLocal);

/* نُبدّل مسار الخطأ القائم بدل أن نبني نظاماً ثانياً: نفس العنصر، نفس
   معرّفات الأزرار، نفس المستدعين — والنصّ الآن من الجدول المعلن. */
__ACS_SHARED.acsErrorPanel=function(res,onRetry,onLocal){
  const r=res||{};
  return showErrorState({status:r.status, code:r.code, http:r.http,
    request_id:r.request_id, retry_after:r.retry_after,
    operation:r.operation||'GENERATE',
    idempotency_key:ACS_ACTIVE_IDEMPOTENCY_KEY}, onRetry, onLocal);
};

/* ═══════════ 3 · التزامن: قفل التنفيذ ومفتاح التكرار ═══════════ */
let cState={inflight:{},intent_seq:{},keys:{},completed:{}};
let ACS_ACTIVE_IDEMPOTENCY_KEY='';
let ACS_GEN_IN_FLIGHT=false;
const OP_PATHS={'/v1/understand':'GENERATE','/v1/edit':'EDIT',
  '/v1/understand/image':'UNDERSTAND_IMAGE','/v1/understand/pdf':'UNDERSTAND_PDF'};

/* نغلّف ناقل الشبكة القائم — لا ناقل ثانٍ: نضيف الرأس فقط. */
const _acsFetchBase=__ACS_SHARED.acsFetchJSON;
__ACS_SHARED.acsFetchJSON=function(path, opts, timeoutMs){
  const op=OP_PATHS[String(path||'').split('?')[0]];
  if(op&&ACS_ACTIVE_IDEMPOTENCY_KEY){
    const o=Object.assign({}, opts||{});
    o.headers=Object.assign({}, o.headers||{});
    o.headers['Idempotency-Key']=ACS_ACTIVE_IDEMPOTENCY_KEY;
    return _acsFetchBase(path,o,timeoutMs);
  }
  return _acsFetchBase(path,opts,timeoutMs);
};

function lockedRun(op, btnId, payload, fn, opts){
  const o=opts||{};
  const own=tabOwnership();
  if(o.requires_ownership&&own.owner_id&&!own.is_self){
    showErrorState({class:'STALE_REVISION', operation:op});
    liveSay(own.ar);
    return Promise.resolve({ok:false, code:'ANOTHER_TAB_OWNS'});
  }
  const r=T.concurrency.beginIntent(cState,{op:op, project_id:'default',
    base_revision:o.base_revision, payload_hash:T.concurrency.payloadHash(payload),
    now:Date.now()});
  if(!r.allowed){
    liveSay(r.ar+' / '+r.en);
    try{ if(typeof statusEl!=='undefined'&&statusEl) statusEl.textContent='⏳ '+r.ar; }catch(e){}
    return Promise.resolve({ok:false, code:r.code,
      idempotency_key:r.idempotency_key});
  }
  cState=r.state;
  ACS_ACTIVE_IDEMPOTENCY_KEY=r.idempotency_key;
  if(op==='GENERATE') ACS_GEN_IN_FLIGHT=true;
  const btn=btnId?$(btnId):null;
  if(btn){ btn.disabled=true; btn.setAttribute('aria-disabled','true');
           btn.setAttribute('aria-busy','true');
           btn.setAttribute('data-acs-inflight','1'); }
  const finish=(ok)=>{
    cState=T.concurrency.endIntent(cState,{op:op,project_id:'default'},{ok:!!ok}).state;
    ACS_ACTIVE_IDEMPOTENCY_KEY='';
    if(op==='GENERATE') ACS_GEN_IN_FLIGHT=false;
    if(btn){ btn.disabled=false; btn.removeAttribute('aria-disabled');
             btn.removeAttribute('aria-busy'); btn.removeAttribute('data-acs-inflight'); }
    tabSend('HEARTBEAT');
  };
  let p;
  try{ p=Promise.resolve(fn(r.idempotency_key)); }
  catch(e){ finish(false); throw e; }
  return p.then(v=>{ finish(true); return {ok:true, value:v,
                      idempotency_key:r.idempotency_key}; },
                e=>{ finish(false); throw e; });
}
window.ACS.inFlight=(op)=>T.concurrency.isInFlight(cState, op||'GENERATE','default');
window.ACS.activeIdempotencyKey=()=>ACS_ACTIVE_IDEMPOTENCY_KEY;
window.ACS.concurrencyState=()=>JSON.parse(JSON.stringify(cState));

/* ═══════════ 4 · تعدّد الألسنة ═══════════ */
const TAB_ID='tab_'+Math.random().toString(36).slice(2,8)+'_'+Date.now().toString(36);
let tState=T.concurrency.tabsReduce({self_id:TAB_ID},{type:'SELF',tab_id:TAB_ID},Date.now());
let bc=null;
try{ if(typeof BroadcastChannel!=='undefined'){
  const guestChannel=window.ACS_AUTH?.guestProjectId?'acs_guest_tabs_'+window.ACS_AUTH.guestProjectId:'acs_guest_project_tabs';
  bc=new BroadcastChannel(window.ACS.guest?guestChannel:'acs_project_tabs');
} }
catch(e){ bc=null; }
function tabSend(type){
  const msg={type:type, tab_id:TAB_ID, project_id:'default', ts:Date.now()};
  tState=T.concurrency.tabsReduce(tState,msg,Date.now());
  if(bc) try{ bc.postMessage(msg); }catch(e){}
  paintTabs();
}
if(bc) bc.onmessage=ev=>{
  tState=T.concurrency.tabsReduce(tState, ev&&ev.data, Date.now());
  if(ev&&ev.data&&ev.data.type==='HELLO') tabSend('HEARTBEAT');
  paintTabs(); };
function tabOwnership(){ return T.concurrency.tabOwner(tState,'default',Date.now()); }
const tabsPainted=new WeakMap();
function paintTabs(){
  const el=$('acsTabState'); if(!el) return;
  const o=tabOwnership();
  // Final a11y audit FX-05: rewritten on every heartbeat, the status was read out again every
  // 5 s. It is written only when what it says changes.
  const html='<span class="ar" lang="ar">'+escT(o.ar)+'</span>'
    +'<span class="en" lang="en" dir="ltr">'+escT(o.en)+'</span>';
  el.setAttribute('data-acs-tabs', o.code);
  if(tabsPainted.get(el)===html) return;
  tabsPainted.set(el,html);
  el.innerHTML=html;
}
window.ACS.tabs=()=>({self:TAB_ID, owner:tabOwnership(),
  channel:bc?'BroadcastChannel':'UNAVAILABLE',
  state:JSON.parse(JSON.stringify(tState))});

/* ═══════════ 5 · F-16 · إفصاح القدرات ═══════════ */
const DISCLOSURE=T.capability.capabilityDisclosure(
  (typeof ACS_AUTHORING_SPEC!=='undefined')?ACS_AUTHORING_SPEC:{});
window.ACS.capabilityDisclosure=()=>JSON.parse(JSON.stringify(DISCLOSURE));

function discloseEl(el, kind, value){
  const e=DISCLOSURE.all_entries.filter(x=>x.kind===kind&&x.value===value)[0];
  if(!e) return false;
  el.disabled=true;
  el.setAttribute('aria-disabled','true');
  el.setAttribute('data-acs-unimplemented', kind+':'+value);
  el.setAttribute('title', value+' — '+e.label+' — '+e.why_en);
  el.setAttribute('aria-description', e.why_ar+' / '+e.why_en);
  el.setAttribute('aria-label', value+' — '+e.label_ar+' / '+e.label_en);
  el.onclick=null;
  return true;
}
/* التدقيق يجري على الصفحة المشحونة فعلاً وليس على ورق: أي عنصر يعلن أمراً
   أو التقاطاً أو مقبضاً غير منفَّذ ولا يُفصح ⇒ يُسجَّل ويُفصَح عنه قسراً. */
function auditCapabilityAffordances(root){
  const scope=root||document;
  const sel='[data-acs-cmd],[data-acs-snap],[data-acs-gizmo],[data-ws-op],[data-au-command]';
  const out={checked:0, violations:[], repaired:[]};
  Array.prototype.forEach.call(scope.querySelectorAll(sel), el=>{
    const kind=el.hasAttribute('data-acs-snap')?'SNAP'
              :el.hasAttribute('data-acs-gizmo')?'GIZMO':'COMMAND';
    const value=el.getAttribute('data-acs-cmd')||el.getAttribute('data-acs-snap')
      ||el.getAttribute('data-acs-gizmo')||el.getAttribute('data-ws-op')
      ||el.getAttribute('data-au-command')||'';
    out.checked++;
    const r=T.capability.auditAffordance({kind:kind, value:value,
      disabled:el.disabled===true,
      aria_disabled:el.getAttribute('aria-disabled'),
      text:(el.textContent||''), aria_label:el.getAttribute('aria-label')||'',
      title:el.getAttribute('title')||'',
      aria_description:el.getAttribute('aria-description')||'',
      has_handler:!!el.onclick}, DISCLOSURE);
    if(!r.ok){
      out.violations.push({value:value, kind:kind, violations:r.violations,
        id:el.id||null});
      if(discloseEl(el,kind,value)) out.repaired.push(value);
    }
  });
  return out;
}
window.ACS.auditCapabilityAffordances=(r)=>auditCapabilityAffordances(r);

function paintDisclosure(){
  const box=$('acsCapList'); if(!box) return;
  const gr=[['COMMAND','أوامر التحرير / Editing commands'],
            ['SNAP','أنواع الالتقاط / Snap types'],
            ['GIZMO','عمليات المقبض / Gizmo operations']];
  let h='';
  gr.forEach(([k,t])=>{
    const es=DISCLOSURE.all_entries.filter(e=>e.kind===k);
    if(!es.length) return;
    h+='<div class="acs-cap-g"><h4>'+escT(t)+'</h4>';
    es.forEach(e=>{
      h+='<button type="button" class="ghost acs-cap-btn" disabled '
        +'aria-disabled="true" '
        +'data-acs-'+(k==='COMMAND'?'cmd':k==='SNAP'?'snap':'gizmo')+'="'+escT(e.value)+'" '
        +'title="'+escT(e.value+' — '+e.label+' — '+e.why_en)+'" '
        +'aria-description="'+escT(e.why_ar+' / '+e.why_en)+'" '
        +'aria-label="'+escT(e.value+' — '+e.label_ar+' / '+e.label_en)+'">'
        +'<code dir="ltr">'+escT(e.value)+'</code> '
        +'<span class="acs-cap-lbl">'+escT(e.label)+'</span>'
        +'<span class="acs-cap-why" lang="ar">'+escT(e.why_ar)+'</span>'
        +'</button>';
    });
    h+='</div>';
  });
  box.innerHTML=h;
}

/* ═══════════ 6 · إتاحة الوصول — البديل النصّي للعرض ثلاثي الأبعاد ═══════════ */
function liveSay(t){ const el=$('acsLiveRegion'); if(el) el.textContent=String(t||''); }
window.ACS.announce=liveSay;

/* البنّاء نقيّ في النواة؛ هنا نُمرّر له النموذج الحيّ من نطاق الوحدة. */
const a11yBuild=b=>T.accessibility.buildModel(
  b||((typeof lastBuilding!=='undefined')?lastBuilding:null));
const a11yPlanSvg=p=>T.accessibility.planSvg(p, escT);
/* Owner rule 4 (2026-12-02): the customer reads the severity in Arabic; the code and
   every English twin below are for the developer view (styles/app.css, [lang="en"]). */
const SEVERITY_AR={ERROR:'خطأ',WARNING:'تنبيه',INFO:'للعلم'};
function a11yRender(){
  const host=$('acsA11yBody'); if(!host) return null;
  const d=a11yBuild(null);
  const N='<span class="unk" lang="ar">غير محدد</span>'
        +'<span class="unk en" lang="en" dir="ltr">Not specified</span>';
  const num=v=>(v==null||!isFinite(v))?N:escT(String(Math.round(v*100)/100));
  let h='';
  if(d.empty){
    h='<p lang="ar">لا يوجد مشروع محمَّل بعد. ولّد مبنى أو افتح مثالاً، ثمّ عُد إلى هنا.</p>'
     +'<p lang="en" dir="ltr">No project is loaded yet. Generate a building or open an '
     +'example, then return here.</p>';
    host.innerHTML=h; return d;
  }
  h+='<h3 id="acsA11yTreeH" lang="ar">الأدوار والغرف <span lang="en" dir="ltr">· Project tree</span></h3>'
    +'<ul role="tree" aria-labelledby="acsA11yTreeH" class="acs-a11y-tree">';
  d.tree.forEach(l=>{
    h+='<li role="treeitem" aria-expanded="true"><span>'+escT(l.name)+'</span><ul role="group">'
      +l.children.map(c=>'<li role="treeitem">'+escT(c.name)+'</li>').join('')
      +'</ul></li>';
  });
  h+='</ul>';
  /* Owner's phone 2026-12-08: the table ran off the screen and «نقاط» meant nothing.
     Each table scrolls inside its own frame; the points column is named and explained. */
  h+='<h3 id="acsA11yElH" lang="ar">الغرف ومقاساتها '
    +'<span lang="en" dir="ltr">· Element list and properties</span></h3>'
    +'<div class="acs-a11y-scroll" tabindex="0" role="region" aria-labelledby="acsA11yElH">'
    +'<table class="acs-a11y-tbl"><caption>نقاط الخدمات: الإنارة والفيش والمفاتيح والتكييف وما يشبهها في الغرفة. '
    +'وما لم يُحدَّد بعدُ يُكتب «غير محدد». على الجوال اسحب الجدول جانبيًا لترى بقية الأعمدة. '
    +'<span lang="en" dir="ltr">/ Any unknown value is shown as Not specified, '
    +'never as zero or an estimate.</span></caption><thead><tr>'
    +'<th scope="col">الدور</th><th scope="col">الفراغ</th>'
    +'<th scope="col">العرض (م)</th><th scope="col">العمق (م)</th>'
    +'<th scope="col">المساحة (م²)</th><th scope="col">أبواب</th>'
    +'<th scope="col">نوافذ</th><th scope="col">نقاط الخدمات</th></tr></thead><tbody>';
  d.elements.forEach(e=>{
    h+='<tr><td>'+escT(e.level)+'</td><th scope="row">'+escT(e.name||e.id)+'</th>'
      +'<td>'+num(e.w)+'</td><td>'+num(e.d)+'</td><td>'+num(e.area)+'</td>'
      +'<td>'+escT(String(e.doors))+'</td><td>'+escT(String(e.windows))+'</td>'
      +'<td>'+escT(String(e.points))+'</td></tr>';
  });
  h+='</tbody></table></div>';
  h+='<h3 lang="ar">المسقط الأفقي <span lang="en" dir="ltr">· Floor plan</span></h3>'
    +'<div class="acs-a11y-plan">'+a11yPlanSvg(d.plan)+'</div>';
  h+='<h3 id="acsA11yIsH" lang="ar">الملاحظات <span lang="en" dir="ltr">· Issues</span></h3>'
    +'<ul aria-labelledby="acsA11yIsH" class="acs-a11y-iss">'
    +(d.issues.length?d.issues.map(i=>'<li data-sev="'+escT(i.severity)+'">'
      +'<b>'+escT(SEVERITY_AR[i.severity]||'ملاحظة')+'</b> <b lang="en" dir="ltr">'+escT(i.severity)+'</b> <span lang="ar">'+escT(i.ar)+'</span> '
      +'<span lang="en" dir="ltr">'+escT(i.en)+'</span></li>').join('')
      :'<li lang="ar">لا ملاحظات مسجّلة على النموذج الحالي.</li>')
    +'</ul>';
  d.schedules.forEach((s,si)=>{
    const title=String(s.name).split(' / ');
    h+='<h3 id="acsA11ySch'+si+'">'+escT(title[0])
      +(title[1]?' <span lang="en" dir="ltr">· '+escT(title.slice(1).join(' / '))+'</span>':'')+'</h3>'
      +'<div class="acs-a11y-scroll" tabindex="0" role="region" aria-labelledby="acsA11ySch'+si+'">'
      +'<table class="acs-a11y-tbl" aria-labelledby="acsA11ySch'+si+'"><thead><tr>'
      +'<th scope="col">الدور</th><th scope="col">الفراغ</th>'
      +'<th scope="col">العرض</th><th scope="col">العمق</th>'
      +'<th scope="col">المساحة</th><th scope="col">أبواب</th>'
      +'<th scope="col">نوافذ</th></tr></thead><tbody>'
      +s.rows.map(r=>'<tr><td>'+escT(r.level)+'</td><th scope="row">'+escT(r.name||r.id)
        +'</th><td>'+num(r.w)+'</td><td>'+num(r.d)+'</td><td>'+num(r.area)
        +'</td><td>'+escT(String(r.doors))+'</td><td>'+escT(String(r.windows))
        +'</td></tr>').join('')
      +'</tbody></table></div>';
  });
  host.innerHTML=h;
  return d;
}
window.ACS.accessibleModel=()=>a11yBuild(null);
window.ACS.renderAccessibleAlternative=()=>a11yRender();

/* إدارة تركيز الحوارات — للبديل النصّي ولنافذة ملاحظة المهندس */
const FOCUSABLE='a[href],button:not([disabled]),input:not([disabled]),'
  +'select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])';
function trapFocus(el, ev){
  const items=Array.prototype.filter.call(el.querySelectorAll(FOCUSABLE),
    n=>n.offsetParent!==null||n===document.activeElement);
  if(!items.length) return;
  const first=items[0], last=items[items.length-1];
  if(ev.shiftKey && document.activeElement===first){ ev.preventDefault(); last.focus(); }
  else if(!ev.shiftKey && document.activeElement===last){ ev.preventDefault(); first.focus(); }
}
function makeModal(el, closeFn){
  if(!el||el.getAttribute('data-acs-modal')==='1') return;
  el.setAttribute('data-acs-modal','1');
  el.addEventListener('keydown', ev=>{
    if(ev.key==='Escape'){ ev.stopPropagation(); closeFn(); }
    else if(ev.key==='Tab'){ trapFocus(el, ev); }
  });
}
let a11yReturnFocus=null;
function a11yOpen(){
  const p=$('acsA11yAlt'); if(!p) return;
  a11yReturnFocus=document.activeElement;
  a11yRender();
  p.classList.add('on');
  p.removeAttribute('aria-hidden');
  const c=$('acsA11yClose'); if(c) c.focus();
  liveSay('فُتح وصف المبنى نصًّا.');
}
function a11yClose(){
  const p=$('acsA11yAlt'); if(!p) return;
  p.classList.remove('on');
  p.setAttribute('aria-hidden','true');
  if(a11yReturnFocus&&a11yReturnFocus.focus) a11yReturnFocus.focus();
}
window.ACS.openAccessibleAlternative=a11yOpen;
window.ACS.closeAccessibleAlternative=a11yClose;

/* ═══════════ 7 · التوصيل بعناصر الصفحة القائمة ═══════════ */
function wireAll(){
  /* 7a-c · أساس ARIA (لغة مساحة العمل، المناطق الحيّة، حوار الملاحظة، مصيدة
     التركيز، Escape) يملكه السكربت الكلاسيكي «ACS A11Y BASELINE» وحده، فيبقى
     عاملاً حتى إن فشل استيراد Three.js ومات سكربت الوحدة كلّه. لا نكرّره هنا:
     مالك واحد لكل سلوك. */

  /* 7d · الحفظ المحلي */
  const bs=$('acsSaveNow');
  if(bs) bs.onclick=()=>{ window.ACS.persistence.save('MANUAL'); };
  const sv=$('acsSaveDesign');
  if(sv) sv.onclick=async()=>{
    const r=await vSave(), st=$('acsDesignVersionState');
    if(st){ st.classList.remove('acs-hidden'); st.textContent=r.ok
      ?('✓ حُفظ التصميم كـ '+r.label+' — لن يضيع عند توليد نسخة جديدة.')
      :'تعذّر حفظ نسخة التصميم ('+r.code+').'; }
    if(r.ok) liveSay('حُفظت '+r.label+' من التصميم.'); };
  const vl=$('acsShowVersions');
  if(vl) vl.onclick=async()=>{ const box=$('acsDesignVersionList'); await vRender(); if(box) box.classList.toggle('acs-hidden'); };
  document.addEventListener('acs:generation-started',()=>vShowBar(false));
  document.addEventListener('acs:generation-succeeded',async()=>{vShowBar(true); await vRender();});
  const be=$('acsExportBackup');
  if(be) be.onclick=()=>{
    const r=P.exportBackup(pProject(),{now:Date.now()});
    if(!r.ok){ liveSay('تعذّر تجهيز النسخة الاحتياطية.'); return; }
    pDownload(r.file.filename, r.file.mime, r.file.text);
    liveSay('نُزِّلت نسخة احتياطية إلى جهازك — لم تُرفع إلى أي خادم.'); };
  const br=$('acsRestoreBackup');
  if(br) br.onchange=ev=>{
    const f=ev.target.files&&ev.target.files[0]; if(!f) return;
    const rd=new FileReader();
    rd.onload=()=>{
      const r=P.restoreBackup(rd.result);
      const out=$('acsRestoreState');
      if(r.ok&&r.project&&r.project.model){
        try{ restoreProject(r.project); }catch(e){}
        if(out) out.textContent='✓ استُعيدت النسخة الاحتياطية من ملفّك المحلي.';
        liveSay('استُعيدت النسخة الاحتياطية.');
      }else{
        if(out) out.textContent='✕ لم تُقبل النسخة الاحتياطية، ولم يتغيّر شيء. '
          +'اختر ملف نسخة احتياطية صحيحًا صدر من هذا التطبيق وأعِد المحاولة.';
      }
      ev.target.value='';
    };
    rd.readAsText(f); };
  const bc2=$('acsClearLocal');
  if(bc2) bc2.onclick=async()=>{
    const r=await pClear();
    const out=$('acsRestoreState');
    if(out) out.textContent=(r.ok?'✓ مُسحت البيانات المحلية على هذا الجهاز.'
      :'لم يُمسح شيء ('+r.code+').'); };

  /* 7e · إفصاح القدرات */
  paintDisclosure();
  const audit=auditCapabilityAffordances(document);
  window.ACS.lastCapabilityAudit=()=>JSON.parse(JSON.stringify(audit));
  if(audit.violations.length)
    console.warn('[ACS-F16] undisclosed unimplemented affordance(s) repaired at runtime:',
                 audit.violations);

  /* 7f · البديل النصّي — الفتح والإغلاق ومصيدة التركيز يملكها السكربت
     الكلاسيكي؛ هنا نملأ محتواه من النموذج وحسب. */
  const ob=$('acsA11yOpen');
  if(ob) ob.addEventListener('click', ()=>{ a11yRender();
    liveSay('فُتح وصف المبنى نصًّا.'); });
  const rb=$('acsA11yRefresh'); if(rb) rb.onclick=()=>{ a11yRender();
    liveSay('حُدِّث وصف المبنى من التصميم الحالي.'); };

  /* 7g · قفل النقر المزدوج على التوليد + مفتاح التكرار */
  const g=$('genLLM');
  if(g){
    g.onclick=()=>{
      const txt=($('descText')||{}).value||'';
      lockedRun('GENERATE','genLLM',
        {text:txt, w:($('siteW')||{}).value, d:($('siteD')||{}).value,
         f:($('nFloors')||{}).value},
        ()=>acsGenerateFromServer());
    };
  }
  /* 7h · قفل الإيداع + حارس المراجعة القاعدية */
  const na=$('bNotesApply');
  if(na){
    const base=na.onclick;
    na.onclick=()=>{
      const cur=window.ACS_CURRENT_REVISION||null;
      const chk=T.concurrency.checkBaseRevision(cur, ACS_EDIT_BASE_REVISION||cur);
      if(!chk.ok&&chk.code==='STALE_BASE_REVISION'){
        showErrorState({class:'STALE_REVISION', operation:'COMMIT'});
        return; }
      lockedRun('EDIT','bNotesApply',
        {notes:shownDesign.notes, base:cur},
        ()=>base.call(na), {requires_ownership:true, base_revision:cur});
    };
  }
  /* 7i · قفل التصدير — لا ملفّان من نقرة مزدوجة */
  [['bGlb','EXPORT'],['bJson','EXPORT'],['bShot','EXPORT'],
   ['acsExportBackup','EXPORT']].forEach(([id,op])=>{
    const el=$(id); if(!el||!el.onclick) return;
    const base=el.onclick;
    el.onclick=()=>lockedRun(op+':'+id, id, {t:Date.now()},
      ()=>new Promise(r=>{ base.call(el); setTimeout(r,400); }));
  });

  /* 7i2 · مزامنة aria مع أصناف CSS يملكها السكربت الكلاسيكي وحده. */

  /* 7j · الحفظ التلقائي واستعادة ما بعد إعادة التحميل */
  pSetStatus('IDLE');
  paintTabs(); tabSend('HELLO');
  setInterval(()=>tabSend('HEARTBEAT'), 5000);
  window.addEventListener('pagehide',()=>{ if(bc) try{ bc.postMessage(
    {type:'BYE',tab_id:TAB_ID,project_id:'default',ts:Date.now()}); }catch(e){} });

  /* Review 40: what was saved is remembered only once the write succeeded, and covers
     the notes and the request text too (T.persistence.autosaver). One write at a time;
     a failed one is tried again after a growing pause. */
  const autosave=P.autosaver(project=>pSave(project,'AUTOSAVE'), ()=>Date.now());
  const tick=flush=>{
    if(!storageScope())return;
    if(window.ACS.guest && (window.ACS.guestRecoveryPending!==false || !window.ACS.guestAutosaveReady))return;
    let m=null;
    try{ m=(typeof lastBuilding!=='undefined')?lastBuilding:null; }catch(e){ m=null; }
    if(!m) return;
    autosave.tick(pProject(), {flush:flush===true});
  };
  setInterval(tick, 2500);
  document.addEventListener('visibilitychange',()=>{
    if(document.visibilityState==='hidden') tick(true); });

  function recoverCurrentProject(){
  // Guest boot owns recovery, so a late second restore cannot overwrite edits.
  if(window.ACS.guest)return;
  const scope=storageScope();
  if(!scope)return;
  vRender().catch(()=>{});
  pRecover().then(r=>{
    if(scope!==storageScope())return;
    window.ACS.recoveryResult=()=>r;
    if(r.ok&&r.project&&r.project.model){
      let has=false;
      try{ has=!!lastBuilding; }catch(e){ has=false; }
      if(!has){
        try{ restoreProject(r.project,{saved:true}); }catch(e){}
        pSetStatus('RECOVERED');
        try{ if(typeof statusEl!=='undefined'&&statusEl)
          statusEl.textContent='✓ استُعيد آخر عمل محفوظ محلياً على هذا الجهاز'
            +(r.project.generation_in_flight
              ?' — كان التوليد جارياً وقت الإغلاق؛ استخدم متابعة المهمة السابقة قبل بدء توليد جديد.'
              :'.'); }catch(e){}
      }
    }
  }).catch(()=>{});
  }
  document.addEventListener('acs:authenticated',recoverCurrentProject);
  recoverCurrentProject();
}
let ACS_EDIT_BASE_REVISION=null;

if(document.readyState==='loading')
  document.addEventListener('DOMContentLoaded', wireAll);
else wireAll();

window.ACS.trustReady=true;
})();
/* ===== END ACS PRODUCTION TRUST WIRING ===== */
