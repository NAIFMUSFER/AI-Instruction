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
//
// Step 5: the studio is the member's main screen (land). The version a project opens on, and
// the version a finished job saved, opens here by itself on «مشروعي» when it is approved or the
// designer's own draft. A project with no version, any other draft (its model comes after its
// approval), a running job, a studio that cannot run here, a member who started on the steps
// while it loaded, and a project he left the studio from in this visit stay on the steps, as
// before. «الخطوات التفصيلية» in the bar is the way to them.
import {createMemberPanel} from './member-studio-panel.mjs';
import {designOrigin} from './design-status.mjs';
const $=id=>document.getElementById(id);
const A=()=>window.ACS||(window.ACS={});
// Who the studio's bar and panel speak of, read by the studio while it shows the member's model.
const member={project_name:'',version:null,draft:false,attach:ui=>attach(ui)};
let route=null,broken='',chrome=null,open=null,held=null,failure=null,lastFocus=null,opened=0;
const panel=createMemberPanel(()=>memberStudio);
// The projects the member left the studio for the steps from, in this visit (this tab's storage).
const STEPS_KEY='acs_member_steps';
const steps=new Set((()=>{try{const v=JSON.parse(sessionStorage.getItem(STEPS_KEY)||'[]');return Array.isArray(v)?v.filter(id=>typeof id==='string'):[];}catch(e){return [];}})());
const projectId=()=>memberStudio.workspace?.view?.()?.projectId||A().projectId||'';
function prefer(on){
  const id=projectId();if(!id||steps.has(id)===on)return;
  if(on)steps.add(id);else steps.delete(id);
  try{sessionStorage.setItem(STEPS_KEY,JSON.stringify([...steps].slice(-20)));}catch(e){}
}
// What the last landing did: 'waiting', then 'studio' or 'steps', and why.
let landing=null,landingWhy='',landingNow=false;

const failed=(error,fallback)=>{failure={code:String(error?.code||fallback||'STUDIO_FAILED'),message:String(error?.message||'').slice(0,200)};return false;};
function projectName(){
  const o=$('cwProject')?.selectedOptions?.[0];
  return String(o?.dataset?.name??o?.textContent??'').trim()||'مشروعي';
}
// Where the wait is said: the 3D step's loading line while it is on screen, else the status line.
const line=()=>{const note=$('cwViewerLoading');return note&&!note.hidden&&note.offsetParent?note:$('cwStatus');};
// Real progress while the studio's files load: how many of its modules have arrived. What the
// page says meanwhile (a finished job's outcome) is kept: the line is given back only unchanged.
function progress(){
  const note=line();if(!note)return()=>{};
  const said=note.textContent;let mine=null;
  const tick=()=>{
    if(mine!==null&&note.textContent!==mine)return;
    const p=A().studioRoute?.progress?.();if(p?.total)note.textContent=mine='نجهّز عرض المجسّم: وصل '+Math.min(p.done,p.total)+' من '+p.total+' ملفًا…';
  };
  tick();const timer=setInterval(tick,250);
  return()=>{clearInterval(timer);if(mine!==null&&note.textContent===mine)note.textContent=said;};
}
function stage(text){
  const note=line();if(!note)return()=>{};
  const said=note.textContent;note.textContent=text;
  return()=>{if(note.textContent===text)note.textContent=said;};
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
  const same=held.view.draft?a.exportModel?.()===held.building:state?.revision_id===key&&state.shown;
  if(!same){held=null;return false;}
  Object.assign(member,{version:held.view.version,draft:held.view.draft});
  show(held.view);
  return true;
}
// An approved version: its 3D file (bytes, checked) and receipt, its own model (building, a
// promise of it), its version; current() false once the member has moved on. True when it is
// shown (or nothing is to be shown any more), false when the account's viewer should show it.
async function approved({bytes,receipt,revisionId,building,version,current=()=>true,retry=null}){
  if(broken)return false;
  const a=A(),before={version:member.version,draft:member.draft},done=stage('نقرأ ملف النسخة المعتمدة ونرسمه في الاستوديو…');
  try{
    if(!receipt||typeof receipt!=='object')throw Object.assign(new Error('receipt'),{code:'APPROVED_RECEIPT_MISSING'});
    const model=await building;
    if(!current())return true;
    if(!model)throw Object.assign(new Error('model'),{code:'APPROVED_BUILDING_MISSING'});
    Object.assign(member,{version,draft:false});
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
// A designer's draft, from the designer's own model (its building.json), labelled a draft.
function draft({building,revisionId,version,retry=null}){
  if(broken||!building||typeof building!=='object')return false;
  const a=A(),before={version:member.version,draft:member.draft};
  Object.assign(member,{version,draft:true});
  try{a.setModel(structuredClone(building));}
  catch(error){Object.assign(member,before);return failed(error,'DRAFT_STUDIO_FAILED');}
  const view={key:'draft:'+revisionId,revisionId,version,draft:true,retry};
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
    if(!landingNow)prefer(false);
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
  // the focus where it was, else on «عرض المجسّم», else on the heading of the step on screen
  const back=[lastFocus,$('cwShow3D'),document.querySelector('#designWorkspace [data-step-panel]:not([hidden]) h2')].find(n=>n?.isConnected&&n.offsetParent&&n!==document.body);
  lastFocus=null;if(back?.tagName==='H2')back.tabIndex=-1;back?.focus?.({preventScroll:false});
  return true;
}
function leave(){
  if(!open)return;
  prefer(true);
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

function labels({version,draft}){
  const name=projectName();
  member.project_name=name;
  const state=draft?'النسخة '+version+' · مسودة — قبل الاعتماد':'النسخة '+version+' المعتمدة · للعرض فقط';
  chrome?.notice?.(name);
  if(chrome?.saveStatus)chrome.saveStatus.textContent=state;
  const sub=document.querySelector('#left header .sub');if(sub)sub.textContent=name+' · '+state;
  const note=$('memberStudioNote');
  if(note)note.textContent=(draft
    ?'هذا مجسّم المصمم لمسودة النسخة '+version+' كما سلّمه، قبل الاعتماد: للعرض والتجوّل فقط، والمرجع هو المخطط بعد مراجعته واعتماده.'
    :'هذا مجسّم النسخة '+version+' المعتمدة من مشروعك، من ملفها نفسه.')
    +' لا يتغيّر شيء في نسختك من هنا ولا يُحفظ شيء على هذا الجهاز: الطبقات والمقاطع والصور على العناصر للعرض فقط. لتغيير التصميم اكتب ملاحظاتك وانقلها إلى «تعديل بالكتابة». المراجعة والنسخ والاعتماد والتعديل والملفات والصورة الواقعية في تبويب «مشروعي».';
  $('memberBack')?.setAttribute('aria-label','الخطوات التفصيلية للمشروع: الوصف والمراجعة والنسخ والاعتماد والملفات');
}

// The studio's bar and panel for the member (ui/guest-workspace.js calls this once, when the
// studio opens on this page): the way back first, then the panel under the project's name.
function attach(ui){
  chrome=ui;
  if(!$('memberBack')){
    const back=document.createElement('button');
    back.id='memberBack';back.type='button';back.textContent='الخطوات التفصيلية';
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

// The workspace opened a project, or a job saved a version (ui/connected-workspace.mjs start,
// handleJob): its version in the studio, as «عرض المجسّم» opens it (workspace.land), when it is
// approved or the designer's own draft and nothing keeps the member on the steps. True when shown.
const stepNow=()=>document.querySelector('#designWorkspace [data-step][aria-current]')?.dataset.step||'';
const settle=(state,why)=>{landing=state;landingWhy=why;return state==='studio';};
async function land(){
  landing='waiting';landingWhy='';
  const w=memberStudio.workspace,v=w?.view?.(),s=v?.state,id=s?.revision_id;
  // in the studio already (an edit sent from «مشروعي»): it stays, the new version in its panel
  if(open)return settle('studio','open');
  if(typeof w?.land!=='function'||!id)return settle('steps','none');
  if(v.pending)return settle('steps','job');
  const approved=!!s.history?.some(r=>r.revision_id===id&&r.state==='APPROVED');
  if(!approved&&!designOrigin(s)?.direct)return settle('steps','draft');
  if(steps.has(projectId()))return settle('steps','left');
  if(broken)return settle('steps','broken');
  // he started on the steps while the studio loaded: he stays where he went
  const at=stepNow();let moved=false;
  const mark=event=>{if(event.isTrusted&&event.target?.closest?.('#designWorkspace'))moved=true;};
  for(const type of ['pointerdown','keydown'])document.addEventListener(type,mark,true);
  try{
    if(!await ready())return settle('steps','broken');
    await new Promise(done=>{const go=()=>w.view()?.busy?setTimeout(go,150):done();go();});
    const now=w.view();
    if(open)return settle('studio','open');
    if(moved||stepNow()!==at||now.pending||now.state?.revision_id!==id)return settle('steps','moved');
    landingNow=true;
    try{await w.land(error=>failed(error,'LANDING_FAILED'));}finally{landingNow=false;}
    return open?settle('studio','opened'):settle('steps',moved?'moved':'failed');
  }finally{for(const type of ['pointerdown','keydown'])document.removeEventListener(type,mark,true);}
}

// What the page and its tests read: open, the model held, why the studio was last not used, the last landing.
function inspect(){return {open:!!open,draft:!!open?.draft,version:open?.version??null,revision:open?.revisionId??null,held:held?.key??null,broken,failure,landing,landingWhy,steps:steps.has(projectId()),panel:panel.inspect()};}
// carry and workspace: set by the workspace (ui/connected-workspace.mjs mount); sync: its approval sync.
export const memberStudio={ready,reopen,approved,draft,close,closeHere,land,inspect,carry:null,workspace:null,sync:()=>{if(open)panel.sync();}};
if(typeof window!=='undefined'){
  // The Back that closes the studio only closes it: the workspace's own step listener (added
  // later, ui/connected-workspace.mjs) would move to the step the entry below last recorded.
  // The project stays on the steps from then on in this visit, as with «الخطوات التفصيلية».
  window.addEventListener('popstate',event=>{if(open&&!history.state?.acsStudio){prefer(true);close();event.stopImmediatePropagation();}});
  A().memberStudioState=inspect;
}
