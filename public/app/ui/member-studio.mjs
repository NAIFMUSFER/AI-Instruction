// The signed-in member's 3D in the visitor's studio, on this same page (owner 2026-12-17:
// «ابغى التصميم كامل سهل زي كذا», one engine). «عرض المجسّم» opens an approved version there
// from its own approved 3D file, checked as every delivered file is (core/approved-files.mjs
// verifyArtifactDelivery in ui/connected-workspace.mjs, then render/approved-in-studio.mjs
// reads it with core/approved-gltf.mjs against the version and its receipt). A designer's draft
// opens from the designer's own model and is said to be a draft, never approved.
// The account's 3D viewer (ui/approved-viewer.mjs) stays the fallback: a studio that cannot
// load, cannot read the file or loses its WebGL leaves the model to it, with its own messages.
//
// Read only. The studio runs as the visitor's (window.ACS.guest), so it refuses every server
// call (ui/workspace-ui-wiring.js acsFetchJSON) and starts no AI; its local recovery never runs,
// so nothing is saved on this device (trust/wiring.js refuses every local save); it offers no
// file of the building (the member's files come from his account: styles/guest-workspace.css,
// body.acs-member-open); and no colour, roof or local edit changes the building
// (ui/workspace-ui-wiring.js, window.ACS.memberStudio). Pictures put on the elements stay
// materials on screen. Engineer notes travel as text to «تعديل بالكتابة», unsent: the cost is
// confirmed there. The way back returns to the step and the version the member left.
//
// No three and no studio module is imported here: ui/local-studio-entry.mjs loads the studio's
// route (window.ACS.studioRoute) as it does for the visitor, without the visitor's software view.
// The panel's «مشروعي» (ui/member-studio-panel.mjs) holds the project's own actions meanwhile.
import {createMemberPanel} from './member-studio-panel.mjs';
const $=id=>document.getElementById(id);
const A=()=>window.ACS||(window.ACS={});
// Who the studio's bar and panel speak of, read by the studio while it shows the member's model.
const member={project_name:'',version:null,draft:false,attach:ui=>attach(ui)};
let route=null,broken='',chrome=null,open=null,held=null,failure=null,lastFocus=null,opened=0;
const panel=createMemberPanel(()=>memberStudio);

const failed=(error,fallback)=>{failure={code:String(error?.code||fallback||'STUDIO_FAILED'),message:String(error?.message||'').slice(0,200)};return false;};
function projectName(){
  const o=$('cwProject')?.selectedOptions?.[0];
  return String(o?.dataset?.name??o?.textContent??'').trim()||'مشروعي';
}
// Where the wait is said: the 3D step's loading line while it is on screen, else the status line.
const line=()=>{const note=$('cwViewerLoading');return note&&!note.hidden&&note.offsetParent?note:$('cwStatus');};
// Real progress while the studio's files load: how many of its modules have arrived.
function progress(){
  const note=line();if(!note)return()=>{};
  const said=note.textContent;
  const tick=()=>{const p=A().studioRoute?.progress?.();if(p?.total)note.textContent='نجهّز عرض المجسّم: وصل '+Math.min(p.done,p.total)+' من '+p.total+' ملفًا…';};
  tick();const timer=setInterval(tick,250);
  return()=>{clearInterval(timer);note.textContent=said;};
}
function stage(text){
  const note=line();if(!note)return()=>{};
  const said=note.textContent;note.textContent=text;
  return()=>{note.textContent=said;};
}

// The studio, loaded once for this page; false when it cannot be used here (no WebGL, its files
// not reachable, its WebGL lost): the caller then shows the account's viewer.
async function ready(){
  if(broken)return false;
  const a=A();
  if(!route){
    if(typeof a.studioRoute?.load!=='function'){broken='STUDIO_ROUTE_MISSING';return failed(null,broken);}
    // As the visitor's studio: its presentation, and every server call refused.
    a.guest=true;a.memberStudio=member;
    // The boot watchdog (boot/engine-guard.js) leaves this load to this module.
    a.guestBootFailure=a.guestBootFailure||(()=>{});a.guestBootSlow=a.guestBootSlow||(()=>{});
    route=(async()=>{
      await a.studioRoute.load();
      // a studio this page loaded before (a local test host) opens its bar now
      if(!chrome)await a.openGuestWorkspace?.();
      if(!chrome)throw Object.assign(new Error('the studio did not open'),{code:'STUDIO_NOT_ATTACHED'});
      watchContext();
    })();
  }
  const done=progress();
  try{await route;}
  catch(error){broken=String(error?.code||'STUDIO_ROUTE_FAILED');return failed(error,broken);}
  finally{done();}
  return !broken;
}
// A lost WebGL leaves the model to the account's viewer, now and for the rest of this page.
function watchContext(){
  const canvas=document.querySelector('#app canvas');
  canvas?.addEventListener('webglcontextlost',()=>{
    broken='CONTEXT_LOST';failure={code:broken,message:''};held=null;
    const retry=open?.retry;
    if(open){close();retry?.();}
  });
}

// The studio already holds this model, as it was put up: shown again, nothing fetched or read.
function reopen(key){
  if(broken||!held||held.key!==key)return false;
  const a=A(),state=a.approvedModelState?.();
  const same=held.view.designer?a.exportModel?.()===held.building:state?.revision_id===key&&state.shown;
  if(!same){held=null;return false;}
  Object.assign(member,{version:held.view.version,draft:held.view.draft,preview:held.view.preview});
  show(held.view);
  return true;
}
// An approved version: its 3D file (bytes, checked) and receipt, its own model (building, a
// promise of it), its version; current() false once the member has moved on. True when it is
// shown (or nothing is to be shown any more), false when the account's viewer should show it.
async function approved({bytes,receipt,revisionId,building,version,current=()=>true,retry=null}){
  if(broken)return false;
  const a=A(),before={version:member.version,draft:member.draft,preview:member.preview},done=stage('نقرأ ملف النسخة المعتمدة ونرسمه في الاستوديو…');
  try{
    if(!receipt||typeof receipt!=='object')throw Object.assign(new Error('receipt'),{code:'APPROVED_RECEIPT_MISSING'});
    const model=await building;
    if(!current())return true;
    if(!model)throw Object.assign(new Error('model'),{code:'APPROVED_BUILDING_MISSING'});
    Object.assign(member,{version,draft:false,preview:null});
    const result=await a.setApprovedGLTF({gltf:bytes,receipt,building:model,revisionId});
    if(!result?.shown||!current())return true;
    const view={key:revisionId,revisionId,version,draft:false,retry};
    held={key:revisionId,view};
    show(view);
    return true;
  }catch(error){
    Object.assign(member,before);
    // the account's viewer shows it in the workspace, which comes back on screen for it
    close();
    return failed(error,'APPROVED_STUDIO_FAILED');
  }
  finally{done();}
}
// Keep the source of the geometry separate from approval of the selected plan.
function designer({building,key,preview,draft,revisionId,version,retry=null}){
  if(broken||!building||typeof building!=='object')return false;
  const a=A(),before={version:member.version,draft:member.draft,preview:member.preview};
  Object.assign(member,{version,draft,preview});
  try{a.setModel(structuredClone(building));}
  catch(error){Object.assign(member,before);return failed(error,'DRAFT_STUDIO_FAILED');}
  const view={key,revisionId,version,draft,designer:true,preview,retry};
  held={key:view.key,building:a.exportModel?.(),view};
  show(view);
  return true;
}

// The page: the studio in place of the workspace, until the way back.
function show(view){
  const a=A(),body=document.body,first=!open;
  open=view;
  labels(view);
  if(first){
    opened++;lastFocus=document.activeElement;
    body.classList.add('acs-member-open');body.classList.remove('acs-connected');
    const ws=$('designWorkspace');if(ws)ws.hidden=true;
    // the phone's Back returns to the workspace too
    try{history.pushState({...(history.state||{}),acsStudio:true},'');}catch(e){}
  }
  // the workspace's review, versions, approval, edit and files in «مشروعي», the panel's first tab
  panel.adopt();
  if(innerWidth<=820)a.setProjectPanelOpen?.(false);
  // «مشروعي» first, and again when another version opens from it (the model's load shows «النموذج»)
  if(first||panel.chosen())panel.select();
  try{chrome?.facts?.();chrome?.syncViewButton?.();}catch(e){}
  a.requestGuestRender?.();
  panel.focusAfter(first);
}
function close(){
  if(!open)return false;
  open=null;
  panel.release();
  const body=document.body;
  body.classList.remove('acs-member-open');body.classList.add('acs-connected');
  const ws=$('designWorkspace');if(ws)ws.hidden=false;
  const back=lastFocus?.isConnected&&lastFocus.offsetParent?lastFocus:$('cwShow3D');
  lastFocus=null;back?.focus?.({preventScroll:false});
  return true;
}
function leave(){
  if(!open)return;
  // the Back closes it (popstate); this closes it where Back did not, never a later opening
  const n=opened;
  if(history.state?.acsStudio){history.back();setTimeout(()=>{if(open&&opened===n)close();},600);}
  else close();
}
// Closed where the member's action took the workspace (its first steps): that entry is no longer the studio's.
function closeHere(){
  if(!close())return;
  if(history.state?.acsStudio)try{history.replaceState({...history.state,acsStudio:false},'');}catch(e){}
}

function labels({version,draft,preview}){
  const name=projectName();
  member.project_name=name;
  const state=preview?preview:draft?'النسخة '+version+' · مسودة — قبل الاعتماد':'النسخة '+version+' المعتمدة · للعرض فقط';
  chrome?.notice?.(name);
  if(chrome?.saveStatus)chrome.saveStatus.textContent=state;
  const sub=document.querySelector('#left header .sub');if(sub)sub.textContent=name+' · '+state;
  const note=$('memberStudioNote');
  if(note)note.textContent=(preview|| (draft
    ?'هذا مجسّم المصمم لمسودة النسخة '+version+' كما سلّمه، قبل الاعتماد: للعرض والتجوّل فقط، والمرجع هو المخطط بعد مراجعته واعتماده.'
    :'هذا مجسّم النسخة '+version+' المعتمدة من مشروعك، من ملفها نفسه.'))
    +' لا يتغيّر شيء في نسختك من هنا ولا يُحفظ شيء على هذا الجهاز: الطبقات والمقاطع والصور على العناصر للعرض فقط. لتغيير التصميم اكتب ملاحظاتك وانقلها إلى «تعديل بالكتابة». المراجعة والنسخ والاعتماد والتعديل والملفات والصورة الواقعية في تبويب «مشروعي».';
  $('memberBack')?.setAttribute('aria-label','العودة إلى خطوات المشروع: المراجعة والنسخ والاعتماد والملفات');
}

// The studio's bar and panel for the member (ui/guest-workspace.js calls this once, when the
// studio opens on this page): the way back first, then the panel under the project's name.
function attach(ui){
  chrome=ui;
  if(!$('memberBack')){
    const back=document.createElement('button');
    back.id='memberBack';back.type='button';back.textContent='العودة إلى المشروع';
    back.addEventListener('click',leave);
    $('guestStart')?.before(back);
  }
  const heading=document.querySelector('#left header h1');
  if(heading?.firstChild)heading.firstChild.textContent='أدوات المجسّم ';
  const dock=document.querySelector('#panelToggle .mobile-label');if(dock)dock.textContent='مشروعي والأدوات';
  // the visitor's hint offers to colour what is tapped: the member's model is not coloured here
  const tip=$('tip');if(tip)tip.textContent='انقر عنصرًا لتفاصيله · اسحب للتدوير · عجلة للتقريب';
  for(const id of ['acsLocalH','acsSaveState','acsTabState','acsRecoverBox','acsRestoreState','acsLocalNote'])$(id)?.classList.add('acs-member-off');
  for(const id of ['acsSaveNow','acsRestoreBackup','acsClearLocal'])$(id)?.closest('.row')?.classList.add('acs-member-off');
  panel.mount();
  // what the model tools can and cannot do, at the head of their tab
  const tools=$('acsPanelModel')||document.querySelector('#left .body');
  if(tools&&!$('memberStudioNote')){const note=document.createElement('p');note.id='memberStudioNote';note.className='note';tools.prepend(note);}
  const finishes=document.querySelector('#doorbox .hintline');
  if(finishes&&!$('memberFinishNote')){
    const note=document.createElement('div');note.id='memberFinishNote';note.className='hintline';
    note.textContent='الصورة التي تضعها على العناصر هنا للعرض فقط: لا تغيّر نسختك ولا تُحفظ. ألوان الغرف لا تُغيَّر من هنا؛ اكتبها ملاحظةً وانقلها إلى «تعديل بالكتابة».';
    finishes.after(note);
  }
  // «تنفيذ التعديلات» would ask the AI: from here the pending notes go, as text, to «تعديل
  // بالكتابة» in «مشروعي», where the cost is shown and confirmed before anything is sent.
  const apply=$('bNotesApply'),hint=$('notesApplyHint');
  if(apply){
    apply.textContent='انقلها إلى «تعديل بالكتابة» في مشروعي';
    apply.disabled=false;apply.removeAttribute('aria-disabled');apply.removeAttribute('title');
    apply.onclick=()=>{
      const pending=(A().engineerNotes?.()||[]).filter(note=>!note.done);
      if(!pending.length){$('status').textContent='لا توجد ملاحظات بانتظار التنفيذ. فعّل «وضع التحديد والتعليق» واكتب ملاحظتك على العنصر أولًا.';return;}
      const lines=pending.map((note,i)=>(i+1)+'. '+note.kind+' · '+note.layer+' · الدور '+note.floor+' · '+note.room+': '+note.text);
      const text=('نفّذ ملاحظات المهندس التالية على التصميم، مع الحفاظ على المتطلبات المؤكدة والأقفال وعدم حذف الغرف:\n'+lines.join('\n')).slice(0,4000);
      panel.edit(text);
    };
  }
  if(hint){hint.textContent='لا يُرسل شيء من هنا. تُنقل ملاحظاتك غير المنفّذة نصًا إلى «تعديل بالكتابة» في تبويب «مشروعي»؛ هناك ترى تكلفة التعديل وتؤكّده قبل إرساله.';hint.hidden=false;}
}

// What the page and its tests read: open, the model held, why the studio was last not used.
function inspect(){return {open:!!open,designer:!!open?.designer,preview:open?.preview||null,draft:!!open?.draft,version:open?.version??null,revision:open?.revisionId??null,held:held?.key??null,broken,failure,panel:panel.inspect()};}
// carry and workspace: set by the workspace (ui/connected-workspace.mjs mount); sync: its approval sync.
export const memberStudio={ready,reopen,approved,designer,close,closeHere,inspect,carry:null,workspace:null,sync:()=>{if(open)panel.sync();}};
if(typeof window!=='undefined'){
  // The Back that closes the studio only closes it: the workspace's own step listener (added
  // later, ui/connected-workspace.mjs) would move to the step the entry below last recorded.
  window.addEventListener('popstate',event=>{if(open&&!history.state?.acsStudio){close();event.stopImmediatePropagation();}});
  A().memberStudioState=inspect;
}
