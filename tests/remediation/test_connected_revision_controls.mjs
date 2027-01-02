import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {ownDraft,designOrigin} from '../../public/app/ui/design-status.mjs';
import {deckOutline} from '../../public/app/ui/site-drawing.mjs';

// Execute the shipped control guards and roof event handler. In CI the actual
// browser witnessed a historical selection being ignored during a comparison,
// followed by the previous loaded head enabling the roof mutation button.
const source=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
const between=(start,end)=>source.slice(source.indexOf(start),source.indexOf(end,source.indexOf(start)));
const controlSource=between('function setBusy(', 'async function api(')
  +between('async function run(', 'function clearViewer(')
  +between('function briefProgram(', 'async function renderState(')
  +between("function confirmDraft(){", "function showAsked(")
  +between("{const roof=el('button'", "  $('cwRestore').addEventListener");
const defer=()=>{let resolve;const promise=new Promise(r=>{resolve=r;});return {promise,resolve};};
function setup(){
  const nodes=new Map(),requests=[],errors=[];
  const $=id=>{
    if(!nodes.has(id))nodes.set(id,{id,disabled:false,checked:false,hidden:false,value:'',dataset:{},parentNode:{},setAttribute(){},addEventListener(name,fn){this[name]=fn;}});
    return nodes.get(id);
  };
  const mutationIds=['cwApprove','cwChatSubmit','cwRestore','cwSaveGeometry','cwLock','cwRoof'];
  $('cwRevision').value='R2';$('cwApproveConfirm').checked=true;$('cwEditApprovalNotice').hidden=true;$('cwCompareRevision').value='R1';
  const context=vm.createContext({$,root:{setAttribute(){},querySelectorAll(selector){return selector==='[data-mutate]'?mutationIds.map($):[$('exportGLTF'),$('exportIFC'),$('exportDXF')];},querySelector(){return $('exportReview');}},
    state:{head:'R2',revision_id:'R2',authority:{can_approve_concept:true},history:[{revision_id:'R1',state:'APPROVED'},{revision_id:'R2',state:'DRAFT'}]},
    packet:{locks:{rooms:[]}},selected:{source:{template:'floor',room_id:'room'}},objectSelection:null,busy:false,pendingJob:null,planUpload:{sync(){}},memberStudio:{sync(){}},examples:{sync(){}},ownDraft,designOrigin,
    el:()=>$('cwRoof'),safeError:e=>errors.push(e.message),status(){},api:async body=>{requests.push(body);return {};},renderState:async()=>{}});
  vm.runInContext(controlSource,context);
  return {context,$,requests,errors};
}

{
  const test=setup(),pending=defer();let selectedReads=0;
  const compare=test.context.run(()=>pending.promise);
  // Force the exact old failure independently of browser actionability: a
  // historical option differs from the loaded head while work is in flight.
  test.$('cwRevision').value='R1';
  await test.context.run(async()=>{selectedReads++;});
  assert.equal(selectedReads,0,'the current serialized runner rejects a second concurrent action');
  pending.resolve();await compare;
  for(const id of ['cwRoof','cwApprove','cwChatSubmit','cwSaveGeometry','cwLock'])assert.equal(test.$(id).disabled,true,id+' must fail closed when visible selection differs from loaded head');
  const history=JSON.stringify(test.context.state);
  await test.$('cwRoof').click();
  assert.equal(test.requests.length,0,'even a programmatic stale roof click must make zero mutation requests');
  assert.equal(JSON.stringify(test.context.state),history,'refusal cannot mutate selected state/history');
  assert.ok(test.errors.some(message=>message.includes('آخر نسخة')),'a stale click explains how to recover');
  console.log('PASS: ignored in-flight historical selection cannot enable or issue a head mutation');
}
{
  const test=setup();test.context.setBusy(true);
  assert.equal(test.$('cwRevision').disabled,true,'visible revision selection cannot be silently dropped during serialized work');
  test.context.setBusy(false);
  assert.equal(test.$('cwRevision').disabled,false,'revision selection returns when work completes');
  assert.equal(test.$('cwRoof').disabled,false,'a loaded current head permits the supported roof action');
  await test.$('cwRoof').click();assert.equal(test.requests.length,1);assert.equal(test.requests[0].expected_head,'R2');
  console.log('PASS: busy selection is disabled, then the loaded head remains usable');
}
{
  const test=setup();test.$('cwRevision').value='R1';test.context.state.revision_id='R1';test.context.setBusy(false);
  assert.equal(test.$('cwRoof').disabled,true);assert.equal(test.$('cwRestore').disabled,false,'loaded history can be explicitly restored as a new draft');
  assert.equal(test.$('cwShow3D').disabled,false,'approved loaded history remains readable/exportable');
  await test.$('cwRoof').click();assert.equal(test.requests.length,0);
  test.$('cwRevision').value='R2';test.context.setBusy(false);
  assert.equal(test.$('cwRestore').disabled,true,'a not-yet-loaded selection cannot restore a different revision');
  assert.equal(test.$('cwShow3D').disabled,true,'a not-yet-loaded selection cannot export a different revision');
  console.log('PASS: history stays readable and restorable only for the loaded selection');
}
{
  // Review 24: an older approved version on screen read «هذه النسخة معتمدة … أي تعديل عليها
  // يُنشئ مسودة جديدة», as the latest one does. It says it is not the latest, names the
  // newer version, and that it is read only; the latest approved keeps its line.
  const test=setup(),history=test.context.state.history;history[0].version=1;history[1].version=2;
  test.$('cwRevision').value='R1';test.context.state.revision_id='R1';test.context.setBusy(false);
  assert.equal(test.$('cwApproveTitle').textContent,'نسخة معتمدة سابقة');
  assert.equal(test.$('cwApprovalNote').textContent,'هذه النسخة معتمدة، وبعدها مسودة أحدث (النسخة 2) لم تُعتمد. هذه نسخة سابقة للقراءة فقط؛ استعدها كمسودة جديدة إن أردت العمل عليها.');
  history.push({revision_id:'R3',state:'APPROVED',version:3});test.context.state.head='R3';test.context.setBusy(false);
  assert.equal(test.$('cwApprovalNote').textContent,'هذه النسخة معتمدة، لكنها ليست أحدث نسخة معتمدة (أحدثها النسخة 3). هذه نسخة سابقة للقراءة فقط؛ استعدها كمسودة جديدة إن أردت العمل عليها.');
  for(const row of history)delete row.version;test.context.setBusy(false);
  assert.equal(test.$('cwApprovalNote').textContent,'هذه النسخة معتمدة، لكنها ليست أحدث نسخة معتمدة. هذه نسخة سابقة للقراءة فقط؛ استعدها كمسودة جديدة إن أردت العمل عليها.','without numbers, by place in the history');
  test.$('cwRevision').value='R3';test.context.state.revision_id='R3';test.context.setBusy(false);
  assert.equal(test.$('cwApproveTitle').textContent,'النسخة المعتمدة');
  assert.equal(test.$('cwApprovalNote').textContent,'هذه النسخة معتمدة، اعتمادًا تخطيطيًا فقط. أي تعديل عليها يُنشئ مسودة جديدة تُعتمد وحدها.');
  console.log('PASS: an older approved version says it is not the latest and is read only; the latest keeps its line');
}
{
  // Final audit FA-6/FV-3 (desktop V2 approved under a V3 draft; phone V3 under V4): step ٤
  // on the draft said only «اعتمد المخطط أولًا…», every button locked, with nothing naming
  // the approved version. It names it and offers it in one button; that version, once open,
  // says a newer draft exists.
  const test=setup(),history=test.context.state.history,offer=test.$('cwOpenApproved');history[0].version=1;history[1].version=2;
  test.context.state.baseline='R1';test.context.setBusy(false);
  assert.equal(offer.hidden,false,'a draft with an approved version offers it');
  assert.equal(offer.textContent,'افتح النسخة 1 المعتمدة');
  assert.equal(offer.dataset.revision,'R1');
  assert.equal(offer.disabled,false);
  assert.equal(test.$('cwExportNote').textContent,'النسخة 2 المعروضة مسودة لم تُعتمد بعد. يمكنك معاينة مجسّم المسودة دون اعتماد. ملفات ACS المرجعية (ومنها DXF وIFC4) مقفلة حتى اعتمادها. النسخة 1 المعتمدة محفوظة وجاهزة: افتحها لعرض مجسّمها وتنزيل ملفاتها.');
  assert.equal(test.$('cwShow3D').disabled,false,'a draft is seen in 3D from its own saved plan; its files stay locked');
  test.context.setBusy(true);assert.equal(offer.disabled,true,'not while work runs');
  // Several approved versions: the latest approved (the workspace baseline) is offered.
  history.splice(1,0,{revision_id:'R1b',state:'APPROVED',version:2});history[2].version=3;test.context.state.baseline='R1b';test.context.setBusy(false);
  assert.equal(offer.textContent,'افتح النسخة 2 المعتمدة');assert.equal(offer.dataset.revision,'R1b');
  // The approved version on screen: no offer, and it says the newer draft exists.
  test.$('cwRevision').value='R1b';test.context.state.revision_id='R1b';test.context.setBusy(false);
  assert.equal(offer.hidden,true);
  assert.equal(test.$('cwExportNote').textContent,'اعرض مجسّم النسخة 2 وأدواته، أو نزّل ملفاتها. بعدها مسودة أحدث (النسخة 3) لم تُعتمد بعد؛ ملفاتها بعد اعتمادها.');
  assert.equal(test.$('cwShow3D').disabled,false);
  // An older draft on screen offers the approved version but not «اعتمد المسودة».
  history.splice(0,0,{revision_id:'R0',state:'DRAFT',version:0});
  test.$('cwRevision').value='R0';test.context.state.revision_id='R0';test.context.setBusy(false);
  assert.equal(offer.hidden,false);assert.ok(test.$('cwExportNote').textContent.endsWith('افتحها لعرض مجسّمها وتنزيل ملفاتها.'));
  // A selection not yet loaded, and a project with no approved version, keep the lines they had.
  test.$('cwRevision').value='R2';test.context.setBusy(false);
  assert.equal(offer.hidden,true);assert.equal(test.$('cwExportNote').textContent,'اعتمد المخطط أولًا لتنزيل الملفات.');
  const bare=setup();bare.context.state.history[0].state='DRAFT';bare.context.setBusy(false);
  assert.equal(bare.$('cwOpenApproved').hidden,true);assert.match(bare.$('cwExportNote').textContent,/معاينة مجسّم المسودة دون اعتماد/);
  // Direct designer draft, unlike ownDraft: the preview is still offered, and CAD
  // exports stay locked until real concept approval.
  bare.context.state.history[1].note='تصميم ACS Designer · task:01234567-0123-aaaa-bbbb-0123456789ab';
  bare.context.setBusy(false);
  assert.equal(ownDraft(bare.context.state),false);
  assert.equal(bare.$('cwShow3D').disabled,false);
  assert.match(bare.$('cwShow3D').textContent,/المسودة/);
  for(const fmt of ['exportGLTF','exportIFC','exportDXF'])assert.equal(bare.$(fmt).disabled,true,fmt+' locked');
  assert.equal(bare.$('exportReview').disabled,false);
  bare.context.setBusy(true);assert.equal(bare.$('cwShow3D').disabled,true);
  bare.context.setBusy(false);
  bare.context.state.history[1].state='APPROVED';bare.context.setBusy(false);
  assert.equal(bare.$('cwExportNote').textContent,'اعرض مجسّم النسخة وأدواته، أو نزّل ملفاتها.','the approved head keeps its line');
  const click=between("openApproved.addEventListener('click'","resumeReview.addEventListener");
  assert.ok(click.includes('await refresh(id,true);step(4);'),'the button loads that version and stays on step ٤');
  console.log('PASS: step ٤ on a draft names the approved version and opens it in one press; the approved one says a newer draft exists');
}
{
  const test=setup();test.$('cwRoof').dataset.userAuthored='true';test.context.setBusy(false);assert.equal(test.$('cwRoof').disabled,true);
  test.$('cwRoof').dataset.userAuthored='false';test.context.pendingJob='job';test.context.setBusy(false);assert.equal(test.$('cwRoof').disabled,true);
  console.log('PASS: authored roofs and pending jobs keep existing mutation restrictions');
}
{
  // Live QA 2026-11-30 (N-8): «أدوات متقدمة › مصادر المتطلبات وفرق النسخ» showed raw JSON
  // (site_width_m, source_id …) with the engineer view off, and the room list «20.384 م²».
  const {requirementLabel}=await import('../../public/app/core/brief-program.mjs');
  let engineer=false;
  const owner=vm.createContext({engineerIds:()=>engineer,hasArabic:text=>/[؀-ۿ]/.test(text),requirementLabel,mapRows:()=>[],packet:null});
  vm.runInContext(between('const value = ','const EDGE_NAMES')+between('function requirementsText(','function table('),owner);
  const rows=[{id:'brief-0',metric:'site_width_m',expected:20,source:'requested',source_id:'brief:form',evidence:'عرض الأرض ٢٠ متر',source_span:{start:0,end:4},confirmed:true},
    {id:'brief-1',metric:'level_count',expected:3,source:'inferred',source_id:'brief:form',evidence:'عدد الأدوار ٣',confirmed:false},
    {id:'x',metric:'mystery_metric',expected:1,source:'inferred',source_id:'brief:form'}];
  const text=owner.requirementsText(rows);
  assert.equal(text,['• عرض الموقع (م): 20 — من: «عرض الأرض ٢٠ متر»','• عدد الأدوار: 3 (غير مؤكد) — من: «عدد الأدوار ٣»','• متطلب آخر: 1'].join('\n'));
  assert.ok(!/site_width_m|source_id|source_span|brief-0|\{/.test(text),'no key or JSON outside the engineer view: '+text);
  const diff={schema:'x',change_count:3,changes:[{kind:'room',change:'added'},{kind:'room',change:'modified'},{kind:'door',change:'removed'}]};
  assert.ok(owner.diffText(diff).startsWith('تغييرات عن النسخة المرجعية: 3\nغرف أضيفت: 1\nغرف حُذفت: 0\nغرف عُدّلت أبعادها أو بياناتها: 1\nتغييرات في الأبواب والنوافذ والعناصر الأخرى: 1'));
  assert.equal(owner.diffText({changes:[]}),'لا فرق في الغرف والعناصر بين النسختين.');
  // QA 2026-12-08 (FE-12): two resizes and a lock read «غرف عُدّلت: 5», the automatic
  // roof's decks counted with the rooms they follow.
  const resized={changes:[{kind:'room',change:'modified',template:'ground',room_id:'hall'},{kind:'room',change:'modified',template:'ground',room_id:'office'},
    {kind:'room',change:'modified',template:'ground',room_id:'cold'},{kind:'room',change:'modified',template:'roof',room_id:'roof_hall'},{kind:'room',change:'modified',template:'roof_2',room_id:'roof_office'}]};
  const said=owner.diffText(resized);
  assert.ok(said.startsWith('تغييرات عن النسخة المرجعية: 3\nغرف أضيفت: 0\nغرف حُذفت: 0\nغرف عُدّلت أبعادها أو بياناتها: 3\n'),said);
  assert.ok(said.includes('السطح الافتراضي أُعيد رسمه تبعًا لذلك'),'the roof is said once, apart from the rooms: '+said);
  assert.equal(owner.diffText({changes:[{kind:'template',change:'added',template:'roof'}]}),'لا فرق في الغرف والعناصر بين النسختين. تغيّر السطح الافتراضي فقط.');
  // A roof the owner drew (not automatic) is his, and counted: the loaded packet says which.
  owner.packet={projections:[{level_kind:'roof',level_auto:false,primitives:[{source:{template:'roof'}}]},{level_kind:'roof',level_auto:true,primitives:[{source:{template:'roof_2'}}]}]};
  assert.ok(owner.diffText(resized).includes('غرف عُدّلت أبعادها أو بياناتها: 4\n'),'a drawn roof deck is counted as a change');
  owner.packet=null;
  engineer=true;
  assert.deepEqual(JSON.parse(owner.requirementsText(rows)),rows,'the engineer view keeps the rows as stored');
  assert.deepEqual(JSON.parse(owner.diffText(diff)),diff);
  for(const [area,shown] of [[20.384,'20.4'],[14.4,'14.4'],[30,'30'],[17.28,'17.3'],[null,'غير متحقق']])assert.equal(vm.runInContext('areaText',owner)(area),shown);
  // Owner 2026-12-01: the room list gives the clear size and net area (one decimal), the
  // rectangle's area only when the server sent no clear size (this pinned the rectangle's before).
  // Room shapes (2026-12-10): a shaped room shows its shape's own clear area, not the box's.
  assert.ok(source.includes("sizeLabel(clear[0],clear[1])+' م · '+areaText(shape?shape.total:clear[2])+' م² صافية':areaText(item.space_rect_area_m2)+' م²'"),
    'the room list shows clear sizes and areas with one decimal');
  console.log('PASS: requirements and the version diff read in Arabic outside the engineer view; areas with one decimal');
}
{
  // Live QA 2026-11-30 (A4-4): with the engineer view off «مصادر المتطلبات وفرق النسخ» was a
  // left-to-right code box («• من — 40 :(م) عرض الموقع») whose sources were raw keys
  // («site_width_m: 40.0», «level_count: 2»). Its sources are the owner's own words, and the
  // box reads right to left in the page's lettering.
  const {requirementLabel}=await import('../../public/app/core/brief-program.mjs');
  let engineer=false;
  const nodes={};
  const owner=vm.createContext({engineerIds:()=>engineer,hasArabic:text=>/[؀-ۿ]/.test(text),requirementLabel,mapRows:()=>[],
    $:id=>nodes[id]||(nodes[id]={textContent:'',dir:'',classList:{set:new Set(),toggle(name,on){on?this.set.add(name):this.set.delete(name);}}})});
  vm.runInContext(between('const value = ','const EDGE_NAMES')+between('function requirementsText(','function table('),owner);
  const brief='مستودع تبريد ولوجستيات على أرض مساحتها 40 × 60 م، الواجهة 40 م على شارع بعرض 20 م من جهة الشمال.\n'
    +'المبنى دور أرضي واحد لمنطقة التخزين، مع كتلة إدارية من دورين (أرضي + أول).\n- منطقة تخزين مبرّد (+2 إلى +8 درجة).';
  const rows=[{confirmed:true,evidence:'site_width_m: 40.0',expected:40,id:'site_width_m',metric:'site_width_m',source:'inferred',source_id:'designer:building'},
    {confirmed:true,evidence:'site_depth_m: 60.0',expected:60,id:'site_depth_m',metric:'site_depth_m',source:'inferred',source_id:'designer:building'},
    {confirmed:true,evidence:'level_count: 2',expected:2,id:'level_count',metric:'level_count',source:'inferred',source_id:'designer:building'}];
  const text=owner.requirementsText(rows,brief);
  assert.equal(text,['• عرض الموقع (م): 40 — من وصفك: «مستودع تبريد ولوجستيات على أرض مساحتها 40 × 60 م»',
    '• عمق الموقع (م): 60 — من وصفك: «مستودع تبريد ولوجستيات على أرض مساحتها 40 × 60 م»',
    '• عدد الأدوار: 2 — حدّده المصمم من وصفك'].join('\n'));
  assert.ok(!/[a-z]_[a-z]|:\s*\d+\.\d/.test(text),'no metric key outside the engineer view: '+text);
  // Arabic-Indic digits and decimal separators in the owner's words are read too.
  assert.equal(owner.requirementsText([{metric:'site_width_m',expected:30.1,evidence:'site_width_m: 30.1',source_id:'designer:building'}],
    'فيلا دور واحد على أرض تقريبًا ٣٠٫١٠ × ٢٨٫٤٨ م، والمدخل من الأسفل.'),'• عرض الموقع (م): 30.1 — من وصفك: «فيلا دور واحد على أرض تقريبًا ٣٠٫١٠ × ٢٨٫٤٨ م»');
  owner.evidenceText('cwRequirementEvidence',text);
  assert.equal(nodes.cwRequirementEvidence.dir,'rtl');
  assert.ok(nodes.cwRequirementEvidence.classList.set.has('cw-owner-text'),'the owner box is styled as text');
  engineer=true;
  owner.evidenceText('cwRequirementEvidence',owner.requirementsText(rows,brief));
  assert.equal(nodes.cwRequirementEvidence.dir,'ltr');
  assert.ok(!nodes.cwRequirementEvidence.classList.set.has('cw-owner-text'),'the engineer box stays code');
  assert.deepEqual(JSON.parse(nodes.cwRequirementEvidence.textContent),rows);
  const css=fs.readFileSync('public/app/styles/connected-workspace.css','utf8');
  assert.match(css,/#designWorkspace pre\.cw-owner-text \{ direction:rtl; text-align:start; unicode-bidi:plaintext; font:inherit;/);
  assert.equal((source.match(/evidenceText\('cw(?:RequirementEvidence|Diff)'/g)||[]).length,3,'every write to the two boxes styles them');
  assert.ok(!/\$\('cw(?:RequirementEvidence|Diff)'\)\.textContent=/.test(source));
  console.log('PASS: requirement sources are the owner\'s words, right to left in the page\'s lettering');
}
{
  // Live QA 2026-11-30 (A4-6): the read roof was five rooms all named «سطح» in «الغرف والمساحات»,
  // and the footnote said «الموقع 14.258 × 13.18 م · الدور الثاني» on the roof.
  const ctx=vm.createContext({value:v=>String(v)});
  vm.runInContext("const isRoofProjection = p => p?.level_kind === 'roof';"+between('function roofDeck(','// The rectangle on the wall centrelines'),ctx);
  const piece=(id,w,d)=>({label:'سطح',source:{room_id:id},rect_xz_m:[0,0,w,d],space_rect_area_m2:w*d});
  const roof={level_kind:'roof',primitives:[piece('a',4,5),piece('b',3,5),piece('c',5,5),piece('d',6,5),piece('e',6,5)]};
  const deck=vm.runInContext('roofDeck',ctx)(roof);
  assert.equal(deck.size,1);
  const group=deck.get('سطح');
  assert.equal(group.area,120,'the whole deck: 20 + 15 + 25 + 30 + 30 m²');
  assert.equal(group.head,roof.primitives[3],'named on its largest piece');
  assert.equal(vm.runInContext('roofDeck',ctx)({level_kind:null,primitives:roof.primitives}).size,0,'rooms of a floor stay rooms');
  assert.equal(vm.runInContext('lengthText',ctx)(14.258),'14.26');
  assert.equal(vm.runInContext('lengthText',ctx)(13.18),'13.18');
  assert.equal(vm.runInContext('lengthText',ctx)(12),'12');
  assert.ok(source.includes("' الموقع '+lengthText(p.site.w)+' × '+lengthText(p.site.d)+' م · '+(isRoofProjection(p)?'السطح':levelName(p.level_index,[p]))"));
  assert.ok(source.includes("if(piece&&piece.head!==item)continue;"),'the deck is listed once');
  console.log('PASS: a read roof is one deck in the room list, and the site reads to the centimetre');
}
{
  // Launch test 2026-12-06 (L3-16): the approved villa «قياس-العدة-فيلا-3» V1
  // (plan_45bf5b7da6f44deea4c413ccb3b4fb05, read-only SQL): its roof plan in «المراجعة» showed
  // the first floor's twelve rooms as outlines without names, as the automatic deck is drawn
  // in pieces over them. The deck is one outline, named once.
  const villa=[[1.5,9.5,4.7,5.2],[6.2,9.5,2.9,2.6],[6.2,12.1,2.9,2.6],[9.1,9.5,6.2,5.2],[15.3,9.5,3.2,5.2],[1.5,14.7,17,1.6],
    [1.5,16.3,4.2,4.2],[5.7,16.3,2.2,2.1],[5.7,18.4,2.2,2.1],[7.9,16.3,4.2,4.2],[12.1,16.3,2.2,4.2],[14.3,16.3,4.2,4.2]];
  const segments=deckOutline(villa);
  const length=segments.reduce((sum,[x1,z1,x2,z2])=>sum+Math.hypot(x2-x1,z2-z1),0);
  assert.ok(Math.abs(length-2*(17+11))<1e-6,'the outline is the deck\'s edge, 17 × 11 m: '+length);
  const onEdge=([x1,z1,x2,z2])=>(x1===x2&&[1.5,18.5].some(v=>Math.abs(x1-v)<1e-6))||(z1===z2&&[9.5,20.5].some(v=>Math.abs(z1-v)<1e-6));
  assert.equal(segments.filter(row=>!onEdge(row)).length,0,'no first-floor room outline inside the deck');
  // An L-shaped deck keeps its re-entrant corner (4 + 2 + 2 + 2 + 2 + 4 m); two pieces apart keep both outlines.
  const l=deckOutline([[0,0,4,2],[0,2,2,2]]);
  assert.ok(Math.abs(l.reduce((sum,[x1,z1,x2,z2])=>sum+Math.hypot(x2-x1,z2-z1),0)-16)<1e-9,'the L outline is 16 m round');
  assert.equal(l.filter(([x1,z1,x2,z2])=>z1===2&&z2===2&&Math.min(x1,x2)<2).length,0,'not the seam between the two pieces');
  assert.equal(deckOutline([[0,0,2,2],[5,0,2,2]]).length,8);
  const draw=between('function draw({keep=false}={}) {','  // The layout estimates glyph widths;');
  // Room shapes (2026-12-10): a shaped room is drawn as its outline path; a deck piece still has no stroke.
  assert.ok(draw.includes("svg(outline?'path':'rect',{...(outline?{d:svgPath(outline.map(([a,b,c])=>[a,-b,-c]))}:{x,y:z,width:w,height:d}),...(piece?{stroke:'none','data-roof-piece':'true'}:{})},g);"),'a deck piece has no outline of its own');
  assert.ok(draw.includes("svg('path',{d,class:'cw-roof-edge','data-roof-edge':'true'},$('cwPlan'));"),'the deck\'s outline is drawn once');
  assert.match(fs.readFileSync('public/app/styles/connected-workspace.css','utf8'),/#cwPlan \.cw-roof-edge \{ fill:none; stroke:#446a7e; stroke-width:\.08; pointer-events:none; \}/);
  // The warehouse «إطلاق2-مستودع» V1 listed its three roofs as «السطح ١ / ٢ / ٣»: each is
  // named by what it covers (roofName, tested in test_plan_labels.mjs).
  const labels=vm.createContext({arabicDigits:v=>String(v).replace(/[0-9]/g,d=>'٠١٢٣٤٥٦٧٨٩'[d]),levelName:(i,all)=>all.find(p=>p.level_index===i)?.level_name||'الدور '+i,roomLabel:v=>v,
    roofName:(p,all,nameOf)=>p.cover?'سطح '+nameOf(p.cover):null,packet:null});
  vm.runInContext(between('const isRoofProjection = p','function issueRoomRef(')+';this.levelLabel=levelLabel;',labels);
  const roof=(index,cover)=>({level_index:index,level_kind:'roof',level_auto:true,cover});
  labels.packet={projections:[{level_index:0,level_kind:null},roof(1,'غرفة التبريد'),roof(2,null),roof(3,'منطقة الاستلام')]};
  assert.deepEqual(labels.packet.projections.map(labels.levelLabel),['الدور 0','سطح غرفة التبريد · افتراضي غير مشغول','السطح ٢ · افتراضي غير مشغول','سطح منطقة الاستلام · افتراضي غير مشغول']);
  assert.equal(labels.levelLabel({level_index:1,level_kind:null,level_name:'الميزانين'}),'الميزانين','a storey is listed by the name its sheet carries');
  labels.packet={projections:[{level_index:0,level_kind:null},roof(1,'غرفة التبريد')]};
  assert.equal(labels.levelLabel(labels.packet.projections[1]),'السطح · افتراضي غير مشغول','one roof is «السطح»');
  console.log('PASS the roof plan is one deck with one outline, and several roofs are named by what they cover');
}
