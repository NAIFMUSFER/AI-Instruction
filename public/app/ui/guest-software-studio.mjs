import {carryGuestBrief} from './guest-brief-transfer.mjs';
import { installDecisions } from './brief-decisions.mjs';
import { closedRequest, closedMessage } from '../core/building-type.mjs';
// Loaded only after the full guest renderer fails to initialize.
import { CHANGE_SCOPE, NO_BUILDING_NAMED, apartmentConfirmation, apartmentFromBrief, apartmentFromRevision, isApartmentChange, namesNoBuilding } from '../core/local-apartment.mjs';
import { carryAutoRoof, roofRemovedByUser, withDefaultRoof } from '../core/roof.mjs';
import { withContextDetails } from '../core/context-details.mjs';
import { openGuestDraft } from '../trust/guest-draft-store.mjs';
import { openGuestFloorPlan } from './guest-floor-plan.mjs';
// Round 5: the visitor's project file is named as every saved file is (not «acs-guest-model.json»).
import { buildingFileName, exportFileName } from './file-names.mjs';
import { compileArchitecture, projectArchitecturalLevel } from '../core/disciplines.js';
import { drawGuestSoftwareView } from '../render/guest-software-view.mjs';
import { journey } from '../core/journey.mjs';
import { flatsWords, floorsWords } from '../core/plot-rules.mjs';

const $ = id => document.getElementById(id);
const scope = () => window.ACS_AUTH.storageScope();

function openGuestModelPlan(model,initialLevel=0) {
  const architecture=compileArchitecture(model);
  return openGuestFloorPlan({
    exportModel:()=>model,
    floorPlan2D:index=>projectArchitecturalLevel(architecture,index)
  },initialLevel);
}

function generated(raw, previous) {
  if (!raw) throw new Error('يدعم العرض المبسّط حالياً العمائر السكنية ذات الشقتين في كل دور. حدّد أبعاد المبنى وعدد الأدوار والشقق.');
  let model;
  if(previous && (previous.meta?.acs_roof || roofRemovedByUser(previous))) model=carryAutoRoof(previous,raw);
  else {
    const [result,,error]=withDefaultRoof(raw);
    if(error) throw new Error(error);
    model=result;
  }
  if(model.meta?.acs_roof?.omitted) throw new Error(model.meta.acs_roof.omitted);
  if(!previous){
    const [result,,error]=withContextDetails(model);
    if(error && error!=='CONTEXT_DETAILS_INPUT_UNSUPPORTED') throw new Error(error);
    model=result;
  }
  return model;
}

// `scope`: a saved design to open when this page has no project of its own (the visitor
// at «/», whose design this browser saved under the default scope; review 13).
export async function openGuestSoftwareStudio({scope:savedScope=null}={}) {
  if ($('guestSoftwareStudio') || !(window.ACS_AUTH.guestProjectId || savedScope)) return;
  const css = document.createElement('link');
  css.rel='stylesheet'; css.href='/app/styles/guest-software-studio.css';
  document.head.append(css);
  // Load the reusable plan dialog before the first user opens it. The full
  // renderer may have stopped before any guest presentation styles loaded.
  if (!$('guestPlanStyle')) {
    const planCss=document.createElement('link');planCss.id='guestPlanStyle';
    planCss.rel='stylesheet';planCss.href=new URL('../styles/guest-floor-plan.css',import.meta.url).href;
    document.head.append(planCss);
  }
  const studio=document.createElement('main');
  studio.id='guestSoftwareStudio';studio.dir='rtl';studio.lang='ar';
  studio.innerHTML=`
    <header><div><b>ACS Cube · استوديو البناء</b><span>عرض مبسّط</span></div><a href="/?guest=1&amp;new=1" target="_blank" rel="noopener" aria-label="مشروع جديد في تبويب آخر">مشروع جديد</a></header>
    <section id="guestSoftwarePrompt"><h1>صف مبناك</h1><form id="guestSoftwareForm" novalidate>
      <label for="descText">وصف المبنى</label><div id="guestSoftwareInput"></div>
      <p id="guestSoftwareError" role="alert" hidden></p>
      <p id="guestSoftwareDesignerWay" class="guest-software-designer" hidden><a id="guestSoftwareDesigner" href="/?signin=1">سجّل مجانًا وصمّم بوصفك</a></p>
      <button id="guestSoftwareSubmit" type="submit" disabled>إنشاء التصميم</button>
    </form>
    <section id="guestConfirm" class="guest-confirm" dir="rtl" role="region" aria-labelledby="guestConfirmTitle" aria-live="polite" hidden>
      <h3 id="guestConfirmTitle">فهمنا:</h3><ul id="guestConfirmRows"></ul>
      <div id="guestConfirmUnsupported" class="guest-confirm-unsupported" hidden><p>لن ترسمه المسودة المجانية:</p><ul></ul></div>
      <div class="guest-confirm-actions"><button id="guestConfirmDraw" type="button">ارسم</button><button id="guestConfirmEdit" type="button">عدّل</button></div>
    </section></section>
    <section id="guestSoftwareResult" hidden>
      <div class="gs-heading"><div><h1 id="guestSoftwareTitle">العمارة السكنية</h1><p id="guestSoftwareFacts"></p></div><button id="guestRevise" type="button">تعديل التصميم</button></div>
      <p id="guestSoftwareViewError" role="alert" hidden></p>
      <div id="guestSoftwareViewport"><canvas id="guestSoftwareCanvas" role="img" aria-label="مجسّم المبنى بحسب وصف المشروع"></canvas></div>
      <div class="gs-tools">
        <label>المشهد <select id="guestSoftwareView"><option value="exterior">الواجهة</option><option value="top">من أعلى</option><option value="cutaway">كشف الدور</option><option value="interior">من الداخل</option><option value="detail">تفاصيل المدخل</option></select></label>
        <label>الدور <select id="guestSoftwareLevel"></select></label>
        <button type="button" id="guestPlan">فتح المخطط</button>
        <button type="button" id="guestExport">تنزيل النموذج</button>
      </div></section>
    <p id="guestSaveStatus" tabindex="-1" role="status">جارٍ فتح المسودة…</p>
    <section id="guestSaveRecovery" hidden>
      <button type="button" id="guestRetrySave">إعادة محاولة الحفظ</button>
      <a id="guestOpenSaved" target="_blank" rel="noopener" hidden>فتح النسخة المحفوظة في تبويب جديد</a>
    </section>
    <dialog id="guestRevisionDialog" aria-labelledby="guestRevisionTitle">
      <form id="guestRevisionForm" novalidate><h2 id="guestRevisionTitle">تعديل التصميم</h2><p id="guestRevisionScope">${CHANGE_SCOPE}</p><label for="guestRevisionText">ماذا تريد أن تغيّر في العمارة؟</label>
      <textarea id="guestRevisionText" required rows="3" aria-describedby="guestRevisionScope" placeholder="مثلاً: خلّ المدخل من الجنوب"></textarea>
      <p id="guestRevisionError" role="alert" hidden></p>
      <div><button id="guestApplyRevision" type="submit">تطبيق التعديل</button> <button id="guestCancelRevision" type="button">الاحتفاظ بالتصميم الحالي</button></div></form>
    </dialog>`;
  // Reuse the actual description field, without leaving duplicate ids in the document.
  const description = $('descText');
  description.disabled=false;
  description.required=true;
  description.rows=4;
  description.placeholder='أبغى عمارة سكنية، عرض المبنى 20 متر وعمقه 25 متر، ثلاثة أدوار شاملة الأرضي، وفي كل دور شقتين';
  studio.querySelector('#guestSoftwareInput').append(description);
  document.body.append(studio);
  $('acsGuestFallback')?.remove();
  document.body.classList.remove('acs-guest-fallback-active');
  document.body.classList.add('acs-guest-software');
  // FM-5: the landing index.html draws on a first visit gives way to the visitor's own
  // design here, as before it was drawn with the page (this studio never showed it).
  window.ACS_LANDING?.adopt?.();
  $('guestIntro')?.remove();
  document.documentElement.classList.remove('acs-landing');
  // Avoid re-showing the classic boot fallback after software recovery.
  window.ACS.guestWorkspaceReady=true;
  window.ACS.guestBootFailure=()=>{};
  let model=null, storage, saveQueue=Promise.resolve();
  const canvas=$('guestSoftwareCanvas'), view=$('guestSoftwareView'), level=$('guestSoftwareLevel');
  const saveStatus=$('guestSaveStatus'), revision=$('guestRevisionDialog');
  function redraw(){
    if(!model || $('guestSoftwareResult').hidden) return;
    const error=$('guestSoftwareViewError');
    try{
      drawGuestSoftwareView(canvas,model,{view:view.value,levelIndex:Number(level.value)});
      canvas.setAttribute('aria-label','مجسّم المبنى بحسب وصف المشروع');
      error.hidden=true;
    }catch{
      // Never leave the previous design visible under the new facts.
      canvas.width=canvas.width;
      canvas.setAttribute('aria-label','تعذّر رسم المجسم. يمكن فتح مخطط الأدوار.');
      error.hidden=false;error.textContent='تعذّر رسم المجسّم. يمكنك فتح المخطط وتنزيل النموذج.';
    }
  }
  function present(next){
    model=next;
    const meta=model.meta?.acs_apartment;
    // A restored project names what it is: a warehouse is not an apartment building.
    $('guestSoftwareTitle').textContent=meta?'العمارة السكنية':model.meta?.type==='warehouse'?'المستودع':'المبنى';
    const facts=$('guestSoftwareFacts');
    if(meta){
      const size=document.createElement('bdi');size.dir='ltr';
      size.textContent=`${meta.width_m} × ${meta.depth_m}`;
      facts.replaceChildren(size,` م · ${floorsWords(meta.occupied_levels)} · ${flatsWords(meta.units_total)}`);
    }else facts.textContent='مشروع محلي محفوظ';
    $('guestRevise').hidden=!meta;
    $('guestSoftwarePrompt').hidden=true;
    $('guestSoftwareResult').hidden=false;
    $('guestSoftwareViewport').before(saveStatus,$('guestSaveRecovery'));
    level.replaceChildren(...model.levels.filter(row=>row.kind!=='roof').map(row=>{
      const option=document.createElement('option');option.value=String(row.index);option.textContent=row.name;return option;
    }));
    view.value='exterior';
    redraw();
  }
  const recovery=$('guestSaveRecovery'),retry=$('guestRetrySave'),openSaved=$('guestOpenSaved');
  const draftScope=savedScope||scope();
  openSaved.href=location.href;
  async function save(next){
    if(model!==next)return;
    recovery.hidden=true;
    saveStatus.textContent='جارٍ الحفظ على هذا الجهاز…';
    try{
      if(!storage){
        const reopened=await openGuestDraft(draftScope);
        // A failed initial read never authorizes replacing an existing record.
        if(reopened.model)throw new Error('DRAFT_CHANGED');
        storage=reopened;
      }
      await storage.save(next);
      if(model===next)saveStatus.textContent='محفوظ على هذا الجهاز';
      journey('saved',{surface:'visitor',kind:'save'});
    }catch(error){
      journey('failed',{surface:'visitor',code:error?.message});
      if(model!==next)return;
      const conflict=error?.message==='DRAFT_CHANGED';
      saveStatus.textContent=conflict?'تغيّرت المسودة في علامة تبويب أخرى. نزّل نموذجك قبل فتح النسخة الأخرى.':'تعذّر الحفظ على الجهاز. أعد المحاولة أو نزّل النموذج للاحتفاظ به.';
      recovery.hidden=false;retry.hidden=conflict;openSaved.hidden=!conflict;
    }
  }
  retry.onclick=()=>{
    const current=model;
    recovery.hidden=true;
    saveQueue=saveQueue.then(()=>save(current));
    saveStatus.focus();
  };
  // «فهمنا: …» before a new brief is drawn; «ارسم» draws exactly this model (owner decision 2).
  const card=$('guestConfirm');
  let pendingDraw=null;
  function confirmBrief(raw,draw){
    const summary=apartmentConfirmation(raw);
    $('guestConfirmTitle').textContent=summary.title;
    $('guestConfirmRows').replaceChildren(...summary.rows.map(row=>{
      const item=document.createElement('li');item.dataset.key=row.key;
      if(row.assumed)item.dataset.assumed='true';
      const label=document.createElement('strong');label.textContent=row.label+': ';
      const value=document.createElement('span');value.textContent=row.value;
      item.append(label,value);
      if(row.assumed){const tag=document.createElement('em');tag.className='guest-confirm-assumed';tag.textContent='افتراض';item.append(' ',tag);}
      if(row.warn){item.dataset.warn='true';const tag=document.createElement('em');tag.className='guest-confirm-warn';tag.textContent='تنبيه';item.append(' ',tag);}
      if(row.note){const note=document.createElement('small');note.textContent=row.note;item.append(note);}
      return item;
    }));
    const unsupported=$('guestConfirmUnsupported');
    unsupported.querySelector('ul').replaceChildren(...(summary.notDrawn||[]).map(text=>{const item=document.createElement('li');item.textContent=text;return item;}));
    // Room sizes asked beside the sizes drawn, as a table (UI review 2026-12-10).
    unsupported.querySelector('.guest-confirm-sizes')?.remove();
    if((summary.sizes||[]).length){
      const table=document.createElement('table');table.className='guest-confirm-sizes';
      const head=table.createTHead().insertRow();
      for(const text of ['الغرفة','طلبت','سيُرسم']){const cell=document.createElement('th');cell.scope='col';cell.textContent=text;head.append(cell);}
      const body=table.createTBody();
      for(const size of summary.sizes){
        const row=body.insertRow();row.insertCell().textContent=size.label;row.insertCell().textContent=size.asked;
        const drawn=row.insertCell();for(const text of [].concat(size.drawn))drawn.append(Object.assign(document.createElement('span'),{textContent:text}));
      }
      unsupported.append(table);
    }
    unsupported.hidden=!(summary.notDrawn||[]).length;
    pendingDraw=draw;card.hidden=false;
    $('guestConfirmDraw').scrollIntoView({block:'nearest'});$('guestConfirmDraw').focus({preventScroll:true});
  }
  $('guestConfirmDraw').onclick=()=>{const draw=pendingDraw;pendingDraw=null;card.hidden=true;draw?.();};
  $('guestConfirmEdit').onclick=()=>{pendingDraw=null;card.hidden=true;description.focus();};
  description.addEventListener('input',()=>{pendingDraw=null;card.hidden=true;description.removeAttribute('aria-invalid');});
  // Review finding 22 (core/journey.mjs): the first character the visitor types in the brief.
  description.addEventListener('input',event=>{if(event.isTrusted&&description.value.trim())journey('brief_started',{surface:'visitor'});});
  const designerWay=$('guestSoftwareDesignerWay');
  description.addEventListener('input',()=>{
    $('guestSoftwareError').hidden=true;designerWay.hidden=true;
  });
  const review=document.createElement('section');
  review.id='guestClarifications';
  $('guestSoftwareSubmit').before(review);
  const decisions=installDecisions(review,description,{guest:true,guestSubmit:$('guestSoftwareSubmit')});
  decisions.render();
  $('guestSoftwareForm').addEventListener('click',event=>carryGuestBrief(event,description,message=>{
    const error=$('guestSoftwareError');
    error.hidden=false;error.textContent=message;error.scrollIntoView({block:'nearest'});
  }),true);
  function submit(text, dialog) {
    const field=$(dialog?'guestRevisionError':'guestSoftwareError'), input=dialog?$('guestRevisionText'):description;
    // A change written in the description box is a change to the drawing, never a new building.
    const editing=dialog||isApartmentChange(text);
    let result,closed;
    designerWay.hidden=true;input.removeAttribute('aria-invalid');
    try {
      // Said in the page's own words: the browser's English «Please fill out this field» never shows (round 4, F).
      if(!text.trim()) {input.setAttribute('aria-invalid','true');input.focus();throw new Error(editing?'اكتب التعديل الذي تريده أولاً.':'اكتب وصف مبناك أولاً.');}
      if(model?._authoring_locks && Object.keys(model._authoring_locks).length) throw new Error('لا يمكن تعديل التصميم مع وجود نطاق مقفول.');
      if(!editing){
        // Match the full guest studio. A closed building type cannot be
        // requested by signing in, even when the 3D renderer is unavailable.
        closed=closedRequest(text);
        if(closed)throw new Error(closedMessage(text,closed));
        decisions.check({quick:true});
      }
      const raw=editing?apartmentFromRevision(text,model):apartmentFromBrief(text,{},{fields:false});
      if(!editing){
        if(!raw&&namesNoBuilding(text))throw new Error(NO_BUILDING_NAMED);
        if(!raw){const error=new Error('يرسم العرض المبسّط على جهازك العمائر السكنية ذات الشقتين في كل دور. لتصميم هذا المبنى سجّل مجانًا، ويقرأ المصمم بالذكاء الاصطناعي وصفك كما كتبته.');error.designer=true;throw error;}
        field.hidden=true;
        confirmBrief(raw,()=>draw(raw,false,field));
        return;
      }
      draw(raw,true,field);
      return;
    } catch(error){
      card.hidden=true;pendingDraw=null;
      field.textContent=error.message;field.hidden=false;field.scrollIntoView({block:'nearest'});
      const designer=!editing&&!closed&&(error.designer===true||/المصمم بالذكاء الاصطناعي/.test(error.message));
      if(designer) designerWay.hidden=false;
      // An empty field is a prompt, not a failure.
      if(text.trim()&&error.question!==true)journey('failed',{surface:'visitor',code:designer?'LOCAL_PROGRAM_UNSUPPORTED':'LOCAL_GENERATION_FAILED'});
      result={ok:false,message:error.message,question:error.question===true};
    }
    window.dispatchEvent(new CustomEvent('acs:local-generation',{detail:result}));
  }
  function draw(raw,editing,field) {
    let result;
    try {
      const next=generated(raw,model);
      present(next); field.hidden=true;
      journey('plan_drawn',{surface:'visitor',kind:'quick'});journey('preview_shown',{surface:'visitor'});
      if(editing) revision.close();
      saveQueue=saveQueue.then(()=>save(next));
      result={ok:true,building:next};
    } catch(error){
      field.textContent=error.message;field.hidden=false;field.scrollIntoView({block:'nearest'});
      journey('failed',{surface:'visitor',code:'LOCAL_GENERATION_FAILED'});
      result={ok:false,message:error.message};
    }
    window.dispatchEvent(new CustomEvent('acs:local-generation',{detail:result}));
  }
  $('guestSoftwareForm').onsubmit=e=>{e.preventDefault();submit(description.value,false);};
  $('guestRevise').onclick=()=>{
    $('guestRevisionError').hidden=true;$('guestRevisionText').value='';
    revision.showModal();$('guestRevisionText').focus();
  };
  $('guestRevisionForm').onsubmit=e=>{e.preventDefault();submit($('guestRevisionText').value,true);};
  $('guestCancelRevision').onclick=()=>revision.close();
  view.onchange=redraw;
  level.onchange=()=>{view.value='cutaway';redraw();};
  $('guestPlan').onclick=()=>openGuestModelPlan(model,Number(level.value));
  $('guestExport').onclick=()=>{
    const url=URL.createObjectURL(new Blob([JSON.stringify(model,null,2)],{type:'application/json'}));
    const link=document.createElement('a');link.href=url;
    link.download=exportFileName({format:'json',project:buildingFileName(model?.meta),what:'project'});link.click();
    setTimeout(()=>URL.revokeObjectURL(url),2000);
  };
  new ResizeObserver(redraw).observe($('guestSoftwareViewport'));
  window.ACS.exportModel=()=>model;
  try {
    storage=await openGuestDraft(draftScope);
    if(storage.model){present(storage.model);journey('preview_shown',{surface:'visitor'});}
    saveStatus.textContent=storage.model?'استُعيد المشروع من هذا الجهاز':'مسودة محلية جديدة';
  } catch{saveStatus.textContent='تعذّرت قراءة التخزين المحلي. يمكنك التصميم وتنزيل النتيجة.';}
  $('guestSoftwareSubmit').disabled=false;
  studio.dataset.recovery='complete';
}
