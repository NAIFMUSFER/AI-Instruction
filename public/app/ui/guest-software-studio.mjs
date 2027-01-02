import { changeSteps, copySteps, showSteps, stillThere, undoneIn } from './guest-confirm-card.mjs';
import {carryGuestBrief, returnGuestBrief} from './guest-brief-transfer.mjs';
import { installDecisions } from './brief-decisions.mjs';
import { closedRequest, closedMessage, quickRoute, readBuildingType } from '../core/building-type.mjs';
// Loaded only after the full guest renderer fails to initialize.
import { apartmentFromBrief, apartmentFromRevision, askForCourt, askWarehouseShape, askWarehouseStoreys, askWarehouseZones, storeysNotDrawn } from '../core/local-apartment.mjs';
import { CHANGE_SCOPE, NO_BUILDING_NAMED, changeNote, changeOf, keepsDesigner, leftUndone, namesNoBuilding, overTheDrawn, statesProgram } from '../core/written-change.mjs';
import { carryAutoRoof, roofRemovedByUser, withDefaultRoof } from '../core/roof.mjs';
import { withContextDetails } from '../core/context-details.mjs';
import { openGuestDraft } from '../trust/guest-draft-store.mjs';
import { openGuestFloorPlan } from './guest-floor-plan.mjs';
import { installConfirmCard, westCore, showDraftReview, editDraftBrief } from './guest-confirm-card.mjs';
// Round 5: the visitor's project file is named as every saved file is (not «acs-guest-model.json»).
import { buildingFileName, exportFileName } from './file-names.mjs';
import { compileArchitecture, projectArchitecturalLevel } from '../core/disciplines.js';
import { drawGuestSoftwareView } from '../render/guest-software-view.mjs';
import { journey } from '../core/journey.mjs';
import { flatsWords, floorsWords } from '../core/plot-rules.mjs';
import { statedFeatures, statedShapes } from '../core/brief-program.mjs';
// The planners need no WebGL, and render/guest-software-view.mjs has this module already.
import { attachObjects, normDigits, objCoverage, objectsFromText, requestedFloorsFromText, stampMeta, truthify, warehouseClearHeight, warehouseFromText } from '../core/viewer.js';
// Why a description was not drawn, as the full studio says it (workspace-ui-wiring.js localFailureCode): the refusal's own
// code, never its words.
const refusalCode=error=>/^[A-Z][A-Z0-9_]{1,63}$/.test(error?.code)?error.code:'LOCAL_GENERATION_FAILED';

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

/* The first page says a warehouse can be tried on the device; here too (outside check, December 2026).
   The same planner, in the same order, as the 3D page (ui/workspace-ui-wiring.js buildLocal), with no
   fields: the parts he names, or a question where he names none. null for any other building. */
function warehouseFromBrief(text) {
  if(quickRoute(readBuildingType(text).type)!=='warehouse') return null;
  const objects=objectsFromText(text), clear=warehouseClearHeight(normDigits(text)), shapes=[...statedShapes(text),...statedFeatures(text)];
  askWarehouseShape(shapes);
  const own=warehouseFromText(text,30,25,{clear,strict:false,form:{},shapes});
  if(!own) askWarehouseZones();
  const model=own.building;
  attachObjects(model,objects.objects);
  stampMeta(model,'warehouse',objCoverage(objects.objects),objects.excluded,[]);
  askWarehouseStoreys(storeysNotDrawn(requestedFloorsFromText(text)||0,model));
  return {model,note:own.sizeNote||''};
}
// What was drawn of a warehouse, what the draft assumed, and what he ruled out: the 3D page's report.
function warehouseReport(meta={}) {
  return [
    ['ما رسمناه',(meta.requirements||[]).map(row=>[row.req,row.how].map(truthify).filter(Boolean).join(': '))],
    ['ما أضفناه أو افترضناه، فراجعه',[...(meta.added||[]),...(meta.acs_warehouse?.sample?meta.acs_warehouse.assumptions||[]:[])].map(truthify)],
    ['ما استبعدته فلم نرسمه',meta.excluded||[]],
  ].filter(([,rows])=>rows.length);
}

// `scope`: a saved design to open when this page has no project of its own (the visitor
// at «/», whose design this browser saved under the default scope; review 13).
// `lost`: the 3D's files did not all arrive, so the visitor can ask for them again.
export async function openGuestSoftwareStudio({scope:savedScope=null,lost=false}={}) {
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
    ${lost?'<p id="guestSoftwareLost" role="status">لم تصل كل ملفات العرض ثلاثي الأبعاد، والسبب غالبًا من الاتصال بالإنترنت. <button type="button" id="guestSoftwareAgain">إعادة المحاولة</button></p>':''}
    <section id="guestSoftwarePrompt"><h1>صف مبناك</h1><p id="guestSoftwareScope">ارسم عمارة أو مستودعًا على جهازك. لتصميم فيلا، اكتب وصفك ثم سجّل مجانًا.</p><form id="guestSoftwareForm" novalidate>
      <label for="descText">وصف المبنى</label><div id="guestSoftwareInput"></div>
      <p id="guestSoftwareError" role="alert" hidden></p>
      <div id="guestSoftwareNext" class="guest-steps" hidden></div>
      <p id="guestSoftwareDesignerWay" class="guest-software-designer" hidden><a id="guestSoftwareDesigner" href="/?signin=1">سجّل مجانًا وصمّم بوصفك</a></p>
      <button id="guestSoftwareSubmit" type="submit" disabled>معاينة مسودة على جهازي</button>
      <button id="guestReturnDraft" type="button" hidden>العودة للمسودة دون تعديل</button>
    </form>
    </section>
    <section id="guestSoftwareResult" hidden>
      <div class="gs-heading"><div><h1 id="guestSoftwareTitle">العمارة السكنية</h1><p id="guestSoftwareFacts"></p></div><button id="guestRevise" type="button">تعديل التصميم</button><button id="guestRewrite" type="button" hidden>تغيير الوصف</button></div>
      <p id="guestChangeNote" role="status" hidden></p>
      <div id="guestChangeNext" class="guest-steps" hidden></div>
      <p id="guestSoftwareViewError" role="alert" hidden></p>
      <div id="guestSoftwareViewport"><canvas id="guestSoftwareCanvas" role="img" aria-label="مجسّم المبنى بحسب وصف المشروع"></canvas></div>
      <div class="gs-tools">
        <label>المشهد <select id="guestSoftwareView"><option value="exterior">الواجهة</option><option value="top">من أعلى</option><option value="cutaway">كشف الدور</option><option value="interior">من الداخل</option><option value="detail">تفاصيل المدخل</option></select></label>
        <label>الدور <select id="guestSoftwareLevel"></select></label>
        <button type="button" id="guestPlan">فتح المخطط</button>
        <button type="button" id="guestExport">تنزيل النموذج</button>
      </div>
      <details id="guestSoftwareReport" hidden><summary>ما رسمناه وما افترضناه</summary><div></div></details></section>
    <p id="guestSaveStatus" tabindex="-1" role="status">جارٍ فتح المسودة…</p>
    <section id="guestSaveRecovery" hidden>
      <button type="button" id="guestRetrySave">إعادة محاولة الحفظ</button>
      <a id="guestOpenSaved" target="_blank" rel="noopener" hidden>فتح النسخة المحفوظة في تبويب جديد</a>
    </section>
    <dialog id="guestRevisionDialog" aria-labelledby="guestRevisionTitle">
      <form id="guestRevisionForm" novalidate><h2 id="guestRevisionTitle">تعديل التصميم</h2><p id="guestRevisionScope">${CHANGE_SCOPE}</p><label for="guestRevisionText">ماذا تريد أن تغيّر في العمارة؟</label>
      <textarea id="guestRevisionText" required rows="3" aria-describedby="guestRevisionScope" placeholder="مثلاً: خلّ المدخل من الجنوب"></textarea>
      <p id="guestRevisionError" role="alert" hidden></p>
      <div id="guestRevisionNext" class="guest-steps" hidden></div>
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
  if(lost){
    $('guestSoftwareAgain').onclick=()=>location.reload();
    // once he writes, a reload would lose his words
    studio.addEventListener('input',event=>{if(event.target.tagName==='TEXTAREA')$('guestSoftwareLost')?.remove();});
  }
  document.body.classList.remove('acs-guest-fallback-active');
  document.body.classList.add('acs-guest-software');
  // FM-5: the landing index.html draws on a first visit gives way to the visitor's own
  // design here, as before it was drawn with the page (this studio never showed it).
  // What he wrote on it goes to the description's box here.
  const landing=window.ACS_LANDING, written=(!landing?.old&&landing?.words)||$('guestIntroBrief')?.value.trim()||'';
  landing?.adopt?.();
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
    const meta=model.meta?.acs_apartment, store=model.meta?.acs_warehouse;
    // A restored project names what it is: a warehouse is not an apartment building.
    $('guestSoftwareTitle').textContent=westCore(meta)?'مسودة عمارة سكنية':meta?'العمارة السكنية':model.meta?.type==='warehouse'?'المستودع':'المبنى';
    const facts=$('guestSoftwareFacts');
    if(meta){
      const size=document.createElement('bdi');size.dir='ltr';
      size.textContent=`${meta.width_m} × ${meta.depth_m}`;
      facts.replaceChildren(size,` م · ${floorsWords(meta.occupied_levels)} · ${flatsWords(meta.units_total)}`);
    }else if(store?.building_rect) facts.textContent='المبنى '+store.building_rect.slice(2).join(' × ')+' م · '+floorsWords(1);
    else facts.textContent='مشروع محلي محفوظ';
    $('guestRevise').hidden=!meta;
    $('guestRevise').textContent=westCore(meta)?'تعديل الوصف':'تعديل التصميم';
    $('guestReturnDraft').hidden=true;
    showDraftReview(model, facts.closest('.gs-heading'));
    // A written change moves an apartment building only; a warehouse is described again.
    $('guestRewrite').hidden=!store;
    const report=store?warehouseReport(model.meta):[], box=$('guestSoftwareReport');
    box.hidden=!report.length;
    box.lastElementChild.replaceChildren(...report.flatMap(([title,rows])=>{
      const head=document.createElement('h2'),list=document.createElement('ul');
      head.textContent=title;
      list.append(...rows.map(text=>{const item=document.createElement('li');item.textContent=text;return item;}));
      return [head,list];
    }));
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
  // «فهمنا: …» before a new brief is drawn; «ارسم» draws exactly this model (ui/guest-confirm-card.mjs).
  const card=installConfirmCard({place:node=>$('guestSoftwarePrompt').append(node),description,again:()=>$('guestSoftwareForm').requestSubmit()});
  description.addEventListener('input',()=>{card.hide();description.removeAttribute('aria-invalid');});
  // Review finding 22 (core/journey.mjs): the first character the visitor types in the brief.
  description.addEventListener('input',event=>{if(event.isTrusted&&description.value.trim())journey('brief_started',{surface:'visitor'});});
  const designerWay=$('guestSoftwareDesignerWay');
  // After a refused change the box holds the change alone: his description goes with it (changeSteps).
  let refusedText='';
  description.addEventListener('input',()=>{
    $('guestSoftwareError').hidden=true;designerWay.hidden=true;showSteps($('guestSoftwareNext'));refusedText='';
  });
  const review=document.createElement('section');
  review.id='guestClarifications';
  $('guestSoftwareSubmit').before(review);
  const decisions=installDecisions(review,description,{guest:true,guestSubmit:$('guestSoftwareSubmit')});
  if(written){
    description.value=written;description.dispatchEvent(new Event('input',{bubbles:true}));
    if(landing){landing.words='';landing.used?.();}
  }
  if(written||returnGuestBrief(description))journey('brief_started',{surface:'visitor'});
  decisions.render();
  studio.addEventListener('click',event=>carryGuestBrief(event,refusedText?{value:refusedText}:description,message=>{
    const error=$(revision.open?'guestRevisionError':'guestSoftwareError');
    error.hidden=false;error.textContent=message;error.scrollIntoView({block:'nearest'});
    showSteps($(revision.open?'guestRevisionNext':'guestSoftwareNext'),copySteps(refusedText||description.value,writeAgain));
  }),true);
  const say=note=>{const said=$('guestChangeNote');said.textContent=note;said.hidden=false;};
  // The description box, open and ready to edit; with a text, that text is in it.
  const writeAgain=(text,changes)=>{
    if(revision.open)revision.close();
    $('guestSoftwarePrompt').hidden=false;
    // his unsent words are the lines neither he sent nor this page put there
    const known=(sent+'\n'+putBack+'\n'+(text||'')).split('\n').map(line=>line.trim());
    const unsent=description.value.trim()===sent?'':description.value.split('\n').map(line=>line.trim()).filter(line=>line&&!known.includes(line)).join('\n');
    if(changes)putChanges=changes;
    if(text){putBack=text;description.value=text+(unsent&&!text.includes(unsent)?'\n'+unsent:'');description.dispatchEvent(new Event('input',{bubbles:true}));}
    $('guestSoftwarePrompt').scrollIntoView({block:'start'});
    description.focus();description.setSelectionRange(description.value.length,description.value.length);
  };
  const editStep={id:'guestEditBrief',text:'عدّل الوصف',press:()=>writeAgain()}, reviseStep={id:'guestReviseAgain',text:'اكتب تعديلًا آخر',press:()=>$('guestRevise').click()};
  $('guestRevise').addEventListener('click',()=>showSteps($('guestRevisionNext')));
  let putBack='', putChanges=[];   // the last description this page put in the box itself, and the refused changes in it
  let sent='';   // the last words he sent from the box: what is typed after them is kept when the box is filled again
  function submit(text, dialog, left='') {
    if(!dialog)sent=text.trim();
    const field=$(dialog?'guestRevisionError':'guestSoftwareError'), input=dialog?$('guestRevisionText'):description;
    // A change written in the description box is a change to the drawing, never a new building.
    const change=dialog?'sure':changeOf(text,model);
    let editing=dialog||(change==='sure'&&!!model), result,closed;
    const way=!dialog&&!!change&&keepsDesigner(text,change==='sure');
    const next=$(dialog?'guestRevisionNext':'guestSoftwareNext');
    designerWay.hidden=true;showSteps(next);refusedText='';input.removeAttribute('aria-invalid');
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
      let raw=editing?null:apartmentFromBrief(text,{},{fields:false});
      const store=editing||raw?null:warehouseFromBrief(text);
      if(store){
        // What this page did not check of his words is shown before the drawing, as on the 3D page.
        field.hidden=true;
        card.confirmWarehouse(store.model,()=>{card.hide();if(draw(store.model,false,field)&&store.note) say(store.note);});
        return;
      }
      if(!raw&&change&&(model||!statesProgram(text))){editing=true;raw=apartmentFromRevision(text,model);}
      if(!editing){
        if(!raw&&namesNoBuilding(text)){const none=new Error(overTheDrawn(text,model)||NO_BUILDING_NAMED);none.designer=!!model&&keepsDesigner(text);throw none;}
        if(!raw){const error=new Error('يرسم العرض المبسّط على جهازك العمائر السكنية والمستودعات فقط. لتصميم هذا المبنى سجّل مجانًا، ويقرأ المصمم بالذكاء الاصطناعي وصفك كما كتبته.');error.designer=true;throw error;}
        field.hidden=true;
        card.confirm(raw,()=>draw(raw,false,field));
        return;
      }
      // `left`: what he asked beside the part he pressed for, said as not done.
      const note=[changeNote(text,model,raw,his=>askForCourt(raw,his)),left&&'لم ننفّذ: «'+left+'».'].filter(Boolean).join(' ');
      // Said beside the drawing: the box the change was written in closes with it.
      if(draw(raw,true,field)&&note){
        const undone=left||(undoneIn(note)?leftUndone(text):'');say(note);
        if(undone){const ways=changeSteps(undone,model,{write:writeAgain,earlier:stillThere(description.value,putChanges),apply:part=>{putChanges=putChanges.filter(one=>one!==undone);submit(part,true);}});refusedText=ways.text;showSteps($('guestChangeNext'),ways.steps);}
        else if(/لم نفهم من كلامك|بقي الفناء/.test(note))showSteps($('guestChangeNext'),[reviseStep]);
      }
      return;
    } catch(error){
      card.hide();
      // A question with known answers (the land's size or the building's?) is asked in the card, with a button for each.
      if(!dialog&&(error.answers?.length||error.question&&error.code==='LOCAL_WAREHOUSE_UNSUPPORTED'&&!error.conflicts)){
        field.hidden=true;card.ask(error.message,error.missing,{answers:error.answers,designer:error.designer===true});
        window.dispatchEvent(new CustomEvent('acs:local-generation',{detail:{ok:false,message:error.message,question:true}}));
        return;
      }
      field.textContent=error.message;field.hidden=false;field.scrollIntoView({block:'nearest'});
      const designer=!dialog&&!closed&&(error.designer===true||editing&&way||!editing&&/المصمم بالذكاء الاصطناعي/.test(error.message));
      if(designer&&!decisions.showPreviewRoute()) designerWay.hidden=false;
      // An empty field is a prompt, not a failure.
      if(text.trim()&&error.question!==true)journey('failed',{surface:'visitor',code:designer?'LOCAL_PROGRAM_UNSUPPORTED':refusalCode(error)});
      // No refusal without something to press (visitor check 2026-12-29). A change is given its ways on (changeSteps),
      // and one with nothing to do the box to write another in; the dialog is that box, still open.
      const nothing=/لم يتغيّر شيء/.test(error.message);
      if(editing&&text.trim()&&!nothing){
        const ways=changeSteps(text.trim(),model,{write:writeAgain,earlier:stillThere(description.value,putChanges),apply:(part,left)=>{putChanges=putChanges.filter(one=>one!==text.trim());submit(part,true,left);}});
        refusedText=ways.text;showSteps(next,ways.steps);designerWay.hidden=true;
      }else if(!dialog&&designerWay.hidden) showSteps(next,[nothing?reviseStep:text.trim()?editStep:{...editStep,text:'اكتب الوصف'}]);
      if(!next.hidden)next.scrollIntoView({block:'nearest'});
      result={ok:false,message:error.message,question:error.question===true};
    }
    window.dispatchEvent(new CustomEvent('acs:local-generation',{detail:result}));
  }
  function draw(raw,editing,field) {
    let result;
    try {
      const next=generated(raw,model);
      present(next); field.hidden=true;$('guestChangeNote').hidden=true;showSteps($('guestChangeNext'));
      journey('plan_drawn',{surface:'visitor',kind:'quick'});journey('preview_shown',{surface:'visitor'});
      if(editing) revision.close();
      saveQueue=saveQueue.then(()=>save(next));
      result={ok:true,building:next};
    } catch(error){
      field.textContent=error.message;field.hidden=false;field.scrollIntoView({block:'nearest'});
      if(!editing)showSteps($('guestSoftwareNext'),[editStep]);
      journey('failed',{surface:'visitor',code:refusalCode(error)});
      result={ok:false,message:error.message};
    }
    window.dispatchEvent(new CustomEvent('acs:local-generation',{detail:result}));
    return result.ok;
  }
  $('guestSoftwareForm').onsubmit=e=>{e.preventDefault();submit(description.value,false);};
  $('guestReturnDraft').onclick=()=>{
    card.hide();
    present(model);
    $('guestRevise').focus();
  };
  $('guestRevise').onclick=()=>{
    const a=model?.meta?.acs_apartment;
    if(westCore(a)){
      $('guestSoftwarePrompt').hidden=false;
      $('guestSoftwareResult').hidden=true;
      $('guestReturnDraft').hidden=false;
      editDraftBrief(a,description);
      return;
    }
    $('guestRevisionError').hidden=true;$('guestRevisionText').value='';
    revision.showModal();$('guestRevisionText').focus();
  };
  $('guestRewrite').onclick=()=>{$('guestSoftwarePrompt').hidden=false;description.focus();};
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
    // What he wrote on the first page is another building: the saved one stays as it is, and his words
    // open a project of their own, where he sees them.
    if(storage.model&&written&&landing?.carry?.(description.value.trim())){location.assign('/?guest=1&new=1');return;}
    if(storage.model){present(storage.model);journey('preview_shown',{surface:'visitor'});}
    saveStatus.textContent=storage.model?'استُعيد المشروع من هذا الجهاز':'مسودة محلية جديدة';
  } catch{saveStatus.textContent='تعذّرت قراءة التخزين المحلي. يمكنك التصميم وتنزيل النتيجة.';}
  $('guestSoftwareSubmit').disabled=false;
  studio.dataset.recovery='complete';
}
