import {bindGuestBrief} from './guest-brief-transfer.mjs';
import {parseReviewFile} from '../core/plan-review-packet.mjs';
// The delivered files' checks, shared with the studio's approved model (owner 2026-12-17).
import {approvedModel,decodeBase64 as bytes64,verifyArtifactDelivery} from '../core/approved-files.mjs';
import {PLAN_BRIEF,briefLength,createBriefEditor,fromList,overLimitText,typedText as ownerWords} from './brief-review.mjs';
import {DESIGN_MINUTES,createBuildingType,designConfirmation,fillDesignerFields,resetTrialBalance,takeTrialBalance,trialLimit,trialUsedUp,usualMinutes} from './building-type.mjs';
import {createPlotRules} from './plot-rules.mjs';
import {createPlanUpload,TRANSCRIPTION} from './plan-upload.mjs';
import {createResidentialOptions} from './residential-options.mjs';
import {createBriefReader} from './brief-reader.mjs';
import {attachPhotoreal,createRenderGallery} from './photoreal.mjs';
import {designerFileName,exportFileName,fileWord,projectName,savedFileName} from './file-names.mjs';
import {EXIT_WORDS,PLAN_MIN_VIEW_M,STAIR_ROW,STAIR_WALK_DRAWN,arabicDigits,clearLabelSpot,designImageName,exitLabelAt,faultTitle,findingPlace,imageRank,isEngineerFile,levelName,paintOrder,panView,planFitView,placedTitles,planRoomName,roleName,roofName,roomLabelLayout,stairLinks,stairText,requirementPlace,stairWalkReason,stairsDrawn,storeyFacts,wholePlotView,zoomView} from '../core/plan-labels.mjs';
import {requirementLabel} from '../core/brief-program.mjs';
import {withUnheld,boxClashes,designDoubt,designHeld,fillDoubts,landClashes,quickDoubts,sentBrief,startReading,typedNote} from './design-start.mjs';
import {typedLines} from '../core/typed-lines.mjs';
import {sizeLabel} from '../core/room-dimensions.mjs';
import {siteFeatures,siteParking} from '../core/site-reading.mjs';
import {svgPath} from '../core/room-shape.mjs';
import {ambiguousTarget,answerIn} from '../core/chat-target.mjs';
import {journey} from '../core/journey.mjs';
import {attachVoiceInput} from './voice-input.mjs';
import {findingsLine,metricNames,notesCount,unavailableReasons} from './review-words.mjs';
import {typeScope} from './type-scope.mjs';
import {closeDialogsIn} from './dialogs.mjs';
import {closeReport,ownerReport,showReport} from './design-report.mjs';
import {CHANGED_AFTER,OTHER_WORDS,createRunWords,draftParts,dropDraft,hasDraft} from './step-one.mjs';
import {createReadyExamples,leftRunning,showLeftRunning} from './ready-examples.mjs';
import {NOT_DONE_LEAD,fillNotDone,notDoneLead,notDoneRows,unverifiedLead,pendingLead} from './not-done.mjs';
import {linkedAccountLine} from './link-account.mjs';
import {createReferenceConsent} from './reference-consent.mjs';
import {memberStudio,studioDrafts,fitoutText} from './member-studio.mjs';
import {fillAssumptions,syncMore} from './assumption-notes.mjs';
import {ARRIVED,DESIGN_NOTE,DESIGN_WAIT,START_TOLD,DOWNLOAD_KEEP_MS,UNSENT,WHEN,arrivedStart,callTimeout,dayText,designDoneText,designOrigin,dropLost,ownDraft,forgetJob,inLine,keepLost,lostStarts,lostWords,modelRefusal,pollDelay,refusedByServer,scrollMotion,startFate,transientPoll} from './design-status.mjs';
import {designsAgain,failureNext,failureReason,failureTitle,isNotice,proposedEdit,repairCard,repairRecord,retryLabel,retryStatus} from './failure-words.mjs';
import {REPAIR_ASK,REPAIR_DONE,REPAIR_KEPT,REPAIR_STALE,fillRecord} from './repair-record.mjs';
import {NOTHING_TO_FIX,READ_FIRST,REFUSED_SHOWN,askedNotes,attachDifferences,differenceLine,editSaved,noteOf,savedWithDifferences,waitingInApproval} from './approval-differences.mjs';
// The 3D viewer, its realism layer, album views and three.js load only when 3D is
// opened (review 2026-11-30, #22): imported with the page, one failed load of three
// stopped the whole signed-in workspace. 2D review, approval and every download
// never wait on it; a failed load says so in the viewer and can be tried again.
// Request the full route together, once. ESM dependencies order evaluation.
// The final entry in tools/frontend_viewer.txt exports both viewer functions.
export const VIEWER_UNAVAILABLE='تعذّر تحميل المجسّم الآن. تحقق من الاتصال ثم اضغط «عرض المجسّم» مرة أخرى؛ المراجعة ثنائية الأبعاد والاعتماد وتنزيل الملفات تعمل كما هي.';
let viewerModule=null;
async function viewerRoute(){
  viewerModule=viewerModule||Promise.all([
    import('../render/frame-bounds.mjs'),import('../render/north-marker.mjs'),import('../render/realism.mjs'),
    import('../generated/object-library.mjs'),import('../core/object-kinds.mjs'),
    import('../render/surface-patterns.mjs'),import('../render/interior-fitout.mjs'),import('../render/staging-plan.mjs'),import('../render/furniture-models.mjs'),import('../render/staging.mjs'),
    import('../render/street-band.mjs'),import('./tap-gesture.mjs'),import('./walk-rules.mjs'),import('./finish-palette.mjs'),
    import('./album-views.mjs'),import('./model-tools.mjs'),import('../core/approved-gltf.mjs'),import('../core/stair-parts.mjs'),
    import('./approved-viewer.mjs')
  ]).then(modules=>modules[modules.length-1]);
  try{return await viewerModule;}
  catch(error){
    viewerModule=null;   // a later press tries again
    throw Object.assign(new Error(VIEWER_UNAVAILABLE),{code:'VIEWER_UNAVAILABLE'});
  }
}
async function showApprovedGLTF(...args){return (await viewerRoute()).showApprovedGLTF(...args);}
async function showDesignerModel(...args){return (await viewerRoute()).showDesignerModel(...args);}
// What leaves for the provider when the design starts from the owner's drawing (review
// 2026-11-30, #3): acs_designer_workspace.read_plan cuts a PDF to the chosen page, and
// purge_now deletes the files when the run ends; public/privacy.html says the same.
export const PLAN_TO_PROVIDER='نرسل المخطط إلى خدمة خارجية للتصميم. نرسل من ملف PDF الصفحة المختارة وحدها لكل دور، والصورة كما هي، وملف DXF كاملًا مع صورة الجزء المختار. نحذف الملفات المرفوعة من هذه الخدمة بعد انتهاء التصميم.';
// Audit PDPL-05: a design from the description alone said nothing of where it goes.
// public/privacy.html (section 2) says the same: the session stays at the provider.
export const BRIEF_TO_PROVIDER='نرسل وصفك إلى خدمة ذكاء اصطناعي خارجية. عند إرفاق مخطط أو تعذّر بدء الطلب، نستخدم خدمة بديلة تحتفظ بجلسة التصميم.';

const $ = id => document.getElementById(id);
// Live QA 2026-12-10: the project a tab opens stays that tab's on refresh (sessionStorage),
// and is the one a new tab opens (localStorage), as engine-guard.js bootstrapProject reads them.
const keepProject=project=>{for(const store of ['localStorage','sessionStorage']){try{project?globalThis[store].setItem('acs_project_v1',JSON.stringify(project)):globalThis[store].removeItem('acs_project_v1');}catch(e){}}};
const scopeNames = {rectangular_geometry:'الأبعاد والتداخلات',program:'المتطلبات المقاسة',topology:'الترابط والفتحات',vertical_circulation:'محاذاة النوى بين الأدوار',warehouse_expansion_reserve:'حماية مساحة التوسّع المعلنة',regulatory_compliance:'الامتثال التنظيمي',structural_safety:'السلامة الإنشائية'};
const ROOM_SIZE_ACCEPT={proposed:'أوافق على المقاس المقترح',short:'أوافق على المقاس المنفّذ'};
// Owner 2026-12-01: a room's size is clear between the wall faces (the server measures it, acs_room_dimensions).
const clearOf=item=>state?.room_sizes?.clear?.[item.source.template+'/'+item.source.room_id]||null;
const issueNames = {ROOM_FEATURE_OUTPUT_PENDING:'بروز أو شطف من مراجعة سابقة، أعد المراجعة',ROOM_NO_EXTERIOR_WINDOW:'غرفة بلا نافذة خارجية',ROOM_TOO_NARROW:'غرفة أضيق من الحد العملي',BRIEF_NOT_COMPARED:'رقم من وصفك لم يُقارن بالتصميم',BRIEF_UNCLEAR:'عبارة في وصفك تحتاج توضيحك',STATED_SHAPE_DRAWN_STRAIGHT:'شكل طلبته لم يُرسم كاملًا',STATED_FEATURE_NOT_DRAWN:'عنصر طلبته لا يرسمه ACS بعد',UNSUPPORTED_NON_RECTANGULAR_SPACE:'غرفة مرسومة بشكل غير مستطيل',PROGRAM_NOT_CONFIRMED:'لم يؤكد برنامج المتطلبات',REQUIREMENT_MISMATCH:'المخطط لا يحقق متطلبًا مؤكدًا',REQUIREMENT_NOT_MEASURABLE:'متطلب مؤكد لم يُقس في التصميم',SPACE_SHAPE_UNRESOLVED:'فراغ شكله في المخطط الأصلي غير مستطيل يحتاج قرارك',REQUIREMENT_NOT_SPECIFIED:'يوجد متطلب لم تحدد قيمته',INFERENCE_NOT_CONFIRMED:'متطلب مقترح يحتاج التأكيد',PLAN_ZONE_UNRESOLVED:'منطقة تحتاج استكمال هندستها',VERIFICATION_UNAVAILABLE:'تعذّر إكمال التحقق',ACS_GEOMETRY_FINDING:'ملاحظة في الأبعاد أو الفتحات تحتاج المراجعة',WAREHOUSE_EXPANSION_RESERVE_INTRUSION:'التخطيط يشغل جزءًا من مساحة التوسّع المعلنة',WAREHOUSE_EXPANSION_RESERVE_NOT_VERIFIED:'تحتاج مساحة التوسّع المعلنة إلى هندسة قابلة للتحقق',PLAN_INTERIOR_VOID:'فراغ داخل المبنى لا تغطيه أي غرفة',EDIT_LEFT_GAP:'التعديل ترك فراغًا داخل المبنى',EDIT_VEHICLE_DOOR_NARROWED:'باب مرور الرافعات ضاق عن الحد الأدنى',DOOR_OPENS_ONTO_GAP:'باب يفتح على فجوة بين غرفتين'};
// A mapping keyed by room use (the area tables): Arabic uses, as the room list names them.
const ROLE_METRIC=/_by_role(?:_m2)?$/;
const value = (v, roles=false) => v == null ? 'غير متحقق' : typeof v === 'object'
  ? (Array.isArray(v) ? v.map(item=>value(item)) : mapRows(v,roles).map(([k,n])=>k+': '+value(n))).join('\n') || 'لا توجد بيانات'
  : typeof v === 'number' && Number.isFinite(v) ? String(Number(v.toPrecision(12))) : String(v);
// An area as the room list shows it: one decimal (live QA 2026-11-30, N-8: «20.384 م²»).
const areaText=v=>typeof v==='number'&&Number.isFinite(v)?String(Math.round(v*10)/10):value(v);
const EDGE_NAMES={N:'الواجهة الشمالية',S:'الواجهة الجنوبية',E:'الواجهة الشرقية',W:'الواجهة الغربية'};
// QA 2026-11-29: «parking», «maid_room», «exam_room» reached a homeowner raw. A use
// with no Arabic name reads «استخدامات أخرى» outside the engineer view, its numbers added.
// Live 2026-12-07: «دورة المياه: 48.4» and «دورة مياه: 21.1» were one use under two
// spellings (bathroom, toilet), and six flats' entrances read «مدخل المبنى: 51.8». The
// owner's rows group a use by its role, under one name; a flat's own entrance is
// «مدخل الشقة» (the packet keys it flat_entrance: tools/acs_plan_review_packet.py).
const USE_GROUPS={toilet:'bathroom',toilets:'bathroom',wc:'bathroom',ensuite:'bathroom',powder_room:'bathroom',guest_wc:'bathroom',guest_toilet:'bathroom',half_bath:'bathroom',master_bathroom:'bathroom'};
const useKey=k=>USE_GROUPS[String(k).trim().toLowerCase()]||k;
function mapRows(map,roles){
  const rows=[],at=new Map();
  for(let [k,n] of Object.entries(map)){
    if(roles&&!engineerIds())k=useKey(k);
    let label=metricNames[k]||EDGE_NAMES[k]||(engineerIds()?null:slotLabel(k))||roomLabel(k);
    if(roles&&!engineerIds()&&!hasArabic(String(label)))label='استخدامات أخرى';
    const i=at.get(label);
    if(i!==undefined&&typeof rows[i][1]==='number'&&typeof n==='number'){rows[i][1]+=n;continue;}
    at.set(label,rows.length);rows.push([label,n]);
  }
  return rows;
}
const metricValue = (key, v) => {
  if(v != null)return value(v,ROLE_METRIC.test(key));
  const reason=packet?.scorecard?.unavailable?.[key];
  if(typeof reason!=='string'||!reason.trim())return value(v);
  const arabic=hasArabic(reason)?reason:key==='rack_declared_height_max_m'&&/^No declared rack groups/.test(reason)?'لا توجد مجموعات رفوف معلنة، فلا يوجد أقصى ارتفاع.':unavailableReasons[key]||'لا توجد طريقة قياس معتمدة لهذا المقياس في النموذج الحالي.';
  return 'غير متاح / غير قابل للقياس — '+arabic;
};
// Launch test L3-7: the villa's review gave no built-up area, raw centreline areas
// («مدخل المبنى: 15.105») and «مساحة حدود الفراغات». The packet carries each storey's
// areas as the delivered sheets print them (acs_plan_review_packet._storey_facts):
// the owner reads those, rounded; the engineer view keeps every scorecard row.
// storeyFacts: core/plan-labels.mjs, shared with the standalone review page.
const finite=v=>typeof v==='number'&&Number.isFinite(v);
// Centreline and placeholder rows the storey areas replace for the owner.
const OWNER_REPLACED_METRICS=new Set(['space_rect_area_m2','space_area_by_role_m2','gross_floor_area_m2','net_floor_area_m2','efficiency']);
// The storeys' own counts by use (flat entrances apart) replace the scorecard's, when the packet has them.
const storeyCounts=storeys=>{const out={};let any=false;for(const s of storeys){const c=s.space_count_by_role;if(!c||typeof c!=='object'||Array.isArray(c))continue;any=true;for(const [role,n] of Object.entries(c))if(Number.isInteger(n))out[role]=(out[role]||0)+n;}return any?out:null;};
function storeyAreaText(storeys,key,shown){
  const rows=storeys.filter(s=>finite(s[key]));
  if(!rows.length)return null;
  const total=rows.reduce((sum,s)=>sum+s[key],0);
  return rows.length>1?[areaText(total),...rows.map(s=>levelName(s.level_index,shown)+': '+areaText(s[key]))].join('\n'):areaText(total);
}
// An area table in the owner's view: Arabic uses, one decimal.
const ownerMetricValue=(k,v)=>!/_m2$/.test(k)||v==null?metricValue(k,v):finite(v)?areaText(v)
  :typeof v==='object'&&!Array.isArray(v)?mapRows(v,ROLE_METRIC.test(k)).map(([a,n])=>a+': '+(finite(n)?areaText(n):value(n))).join('\n')||'لا توجد بيانات':metricValue(k,v);
function metricRows(p){
  const metrics=Object.entries(p?.scorecard?.metrics||{}),storeys=storeyFacts(p),engineer=engineerIds(),rows=[];
  const built=storeyAreaText(storeys,'gross_area_outer_faces_m2',p?.projections),net=storeyAreaText(storeys,'net_area_total_m2',p?.projections);
  if(built)rows.push(['مسطحات البناء (م²، حتى الوجه الخارجي للجدران)',built]);
  if(net)rows.push(['مجموع المساحات الصافية للغرف (م²)',net]);
  if(engineer)return rows.concat(metrics.map(([k,v])=>[metricNames[k]||k,metricValue(k,v)]));
  const byRole={};
  for(const s of storeys)for(const [role,area] of Object.entries(s.net_area_by_role_m2&&typeof s.net_area_by_role_m2==='object'?s.net_area_by_role_m2:{}))if(finite(area))byRole[role]=(byRole[role]||0)+area;
  if(Object.keys(byRole).length)rows.push(['المساحة الصافية حسب الاستخدام (م²)',ownerMetricValue('net_by_role_m2',byRole)]);
  const counts=storeyCounts(storeys);
  for(const [k,v] of metrics){
    if(storeys.length&&(OWNER_REPLACED_METRICS.has(k)||(/^unclassified_/.test(k)&&v===0)))continue;
    rows.push([metricNames[k]||k,ownerMetricValue(k,k==='space_count_by_role'&&counts?counts:v)]);
  }
  return rows;
}
// The stairs the sheets and the model draw between storeys (stairsDrawn, stairText,
// STAIR_WALK_DRAWN, stairWalkReason): core/plan-labels.mjs, one source with the standalone review page.
// Canonical level kind is explicit; room names never determine roof authority.
const isRoofProjection = p => p?.level_kind === 'roof';
// A building roofed at two heights (launch test W-4: the office's roof and the taller
// hall's) has a roof level per height, lowest first, as the levels are numbered.
// Launch test 2026-12-06 (L3-16): the warehouse listed them as «السطح ١ / ٢ / ٣», read as
// three roof storeys. Each roof is named by what it covers (roofName), and a roof that
// cannot be matched keeps its number.
const roofNumber = p => {const roofs=(packet?.projections||[]).filter(isRoofProjection);return roofs.length>1?(roofName(p,packet.projections,roomLabel)||'السطح '+arabicDigits(roofs.indexOf(p)+1)):'السطح';};
const levelLabel = p => isRoofProjection(p) ? roofNumber(p)+(p.level_auto===true?' · افتراضي غير مشغول':' · غير مشغول') : levelName(p.level_index,[p]);
function issueRoomRef(issue){
  if(Array.isArray(issue?.room_ref)&&issue.room_ref.length===2&&issue.room_ref.every(v=>typeof v==='string'))return issue.room_ref;
  const match=typeof issue?.message==='string'?issue.message.match(/\[([^/\]]+)\/([^\]]+)\]/):null;
  return match?[match[1],match[2]]:null;
}
// A finding on the system's automatic roof deck (template roof/roof_N, rooms
// roof_*, role roof_deck). The loaded packet decides when it knows the template.
function autoRoofFinding(issue){
  const ref=issueRoomRef(issue);
  if(!ref)return /\broof_deck\b/.test(typeof issue?.message==='string'?issue.message:'');
  const owner=(packet?.projections||[]).find(p=>p.primitives?.some(r=>r.source?.template===ref[0]));
  if(owner)return isRoofProjection(owner)&&owner.level_auto===true;
  return /^roof(?:_\d+)?$/.test(ref[0])||ref[1].startsWith('roof_');
}
function roomLabel(label) {
  const names={entrance:'مدخل المبنى',flat_entrance:'مدخل الشقة',stairs:'الدرج',stair:'الدرج',elevator:'المصعد',living:'الصالة',kitchen:'المطبخ',bedroom:'غرفة النوم',bathroom:'دورة المياه',corridor:'الممر',majlis:'المجلس',lobby:'البهو',porch:'الرواق',balcony:'الشرفة',courtyard:'الفناء',dining:'غرفة الطعام',laundry:'الغسيل',office:'المكتب',storage:'التخزين',staging:'التجهيز',receiving:'الاستلام',shipping:'الشحن',expansion:'مساحة التوسع',roof_deck:'السطح',circulation:'الحركة',service:'الخدمات'};
  return names[label] || roleName(label) || (/^flat_\d+$/.test(label) ? 'شقة '+label.slice(5) : label);
}
// Internal ids (room/element ids, Python reprs) appear only in the engineer view.
const engineerIds=()=>$('cwEngineerIds')?.checked===true;
const roomName=(template,roomId)=>planRoomName(packet?.projections,template,roomId);
// Nested lock targets (connected-semantic-locks.mjs writes the note in English).
const LOCK_TARGETS={racks:'مجموعة رفوف',docks:'رصيف',lanes:'ممر',stations:'محطة عمل',doors:'باب',windows:'نافذة',objects:'عنصر',points:'نقطة',furniture:'قطعة أثاث'};
// Live 2026-12-07: the owner read «V1 · مسودة · تصميم ACS Designer». The stored note keeps
// the server's marker (DESIGN_NOTE finds the job by it); the owner reads it in Arabic.
const DESIGNER_NAME='المصمّم الذكي';
function revisionNote(note){
  // A chat edit's note ends «معرّف متابعة التعديل: task:<id>», a re-imported design's
  // «reimport:<id>»; neither is for the owner.
  let raw=String(note||'').replace(/\s*[·،]?\s*(?:معرّف متابعة التعديل:\s*)?(?:task|reimport):[0-9a-f-]+$/,'').trim();
  if(engineerIds())return raw;
  raw=raw.replace(/^تصميم ACS Designer(?= · |$)/,'تصميم '+DESIGNER_NAME);
  const lock=/^(UN)?LOCK \('([^']*)', '([^']*)'\)$/.exec(raw);
  if(lock)return (lock[1]?'إلغاء قفل ':'قفل ')+roomName(lock[2],lock[3]);
  const edit=/^تعديل أبعاد وموضع ([^\s\u0600-\u06FF]+)$/.exec(raw);
  if(edit)return 'تعديل أبعاد وموضع '+roomName(null,edit[1]);
  const nested=/^(lock|unlock) (?:whole element|properties \S+) ([A-Za-z_]+)\/\S+ from connected design review$/i.exec(raw);
  if(nested)return (nested[1].toLowerCase()==='unlock'?'إلغاء قفل ':'قفل ')+(LOCK_TARGETS[nested[2]]||'عنصر')+' في التصميم';
  const removed=/^إزالة العنصر \S+ من ([^/\s]+)\/(\S+)$/.exec(raw);
  if(removed)return 'إزالة عنصر من '+roomName(removed[1],removed[2]);
  return raw&&!hasArabic(raw)?'تعديل محفوظ':ownerText(raw);
}
const WALL_NAMES={N:'الشمالي',S:'الجنوبي',E:'الشرقي',W:'الغربي'};
// «إكمال قيم المجسّم» says what this completion did, from the counts it returned
// (live QA 2026-11-30, A4-3: it said «وأُزيلت العناصر الناقصة…» when nothing was removed).
function completedStatus(done){
  const some=counts=>Object.values(counts||{}).some(n=>Number(n)>0);
  const parts=[];
  if(some(done?.filled))parts.push('أُكملت فيها قيم الأبواب والنوافذ والأثاث والعناصر الناقصة بقيم افتراضية معلنة');
  if(Number(done?.placed)>0)parts.push('وُضعت فيها العناصر في مواضعها المرسومة');
  if(Number(done?.walled)>0)parts.push('أُحيطت فيها الفراغات المغلقة بجدرانها');
  if(some(done?.removed))parts.push('أُزيلت منها العناصر الناقصة التي لا أبعاد لها');
  const said=parts.length?parts.slice(0,-1).join('، ')+(parts.length>1?'، و':'')+parts.at(-1):'أُكملت فيها قيم المجسّم';
  return 'حُفظت نسخة جديدة '+said+'، وكل ذلك مذكور في الافتراضات. راجعها واعتمدها ثم اعرض المجسّم.';
}
// An element of a room (a door, a lane, a light point…) by its kind, from the
// packet's own source map (live QA 2026-11-30, A4-2: «وأُزيحت نقاط الإضاءة
// وفراغ وفراغ»: every id that was not a room read «فراغ»).
const ELEMENT_WORDS={doors:'باب',windows:'نافذة',docks:'رصيف',lanes:'ممر',racks:'رفوف',stations:'محطة عمل',furniture:'قطعة أثاث',points:'نقطة',objects:'عنصر'};
// The designer's own keys and ids that name no room or element of the plan.
const ID_WORDS={label_at:'موضع اسم الفراغ',label:'اسم الفراغ',rect:'حدود الفراغ',cross_aisle:'الممر العرضي',main_aisle:'الممر الرئيسي',
  side_aisle:'الممر الجانبي',fire_lane:'ممر الإطفاء',site_works:'أعمال الموقع',site:'الموقع',lights:'نقاط الإضاءة',light_points:'نقاط الإضاءة',
  sprinklers:'رشاشات الحريق',floor_level:'منسوب الأرضية',wall_h:'ارتفاع الجدار',wall_t:'سماكة الجدار',floor_height:'ارتفاع الدور',walls:'الجدران'};
// An id the plan does not hold, by the kind its prefix says.
const ID_KINDS=[[/^(?:st|stair|stairs|steps?|ramp)(?:_|\d|$)/,'درج'],[/^(?:d|door)(?:_|\d|$)/,'باب'],[/^(?:w|win|window)(?:_|\d|$)/,'نافذة'],
  [/^(?:lt|light|lights|lamp)(?:_|\d|$)/,'نقطة إضاءة'],[/^(?:dk|dock)(?:_|-|\d|$)/,'رصيف'],[/^(?:rk|rack)(?:_|\d|$)/,'رفوف'],
  [/^(?:ln|lane|aisle)(?:_|\d|$)/,'ممر'],[/^(?:x|exit)(?:_|\d|$)/,'مخرج'],[/^(?:conn|link|connection)(?:_|\d|$)/,'اتصال']];
const AXIS_WORDS={x:'من الطرف الغربي للمخطط',z:'من الطرف الشمالي للمخطط',y:'فوق الأرضية'};
function idKnowledge(){
  const rooms=new Map(),elements=new Map(),templates=new Set();
  for(const p of packet?.projections||[]){
    for(const r of p.primitives||[])if(r?.source?.room_id){rooms.set(r.source.room_id,r.source.template);templates.add(r.source.template);}
    for(const e of p.source_map||[]){const s=e?.source;if(s?.kind==='element'&&s.element_id&&!elements.has(s.element_id))elements.set(s.element_id,s);}
  }
  return {rooms,elements,templates};
}
// A room of the plan by its id, or by the id without its level prefix
// («cold_store» for «l0_cold_store»).
function planRoomId(id,k){
  if(k.rooms.has(id))return id;
  const ends=[...k.rooms.keys()].filter(r=>r.endsWith('_'+id));
  return ends.length===1?ends[0]:null;
}
// What an id names, in Arabic, or null.
function idWord(id,k){
  const room=planRoomId(id,k);
  if(room)return roomName(null,room);
  const role=roleName(id);
  if(role)return role;
  if(Object.hasOwn(ID_WORDS,id))return ID_WORDS[id];
  const element=k.elements.get(id);
  if(element)return ELEMENT_WORDS[element.collection]||'عنصر';
  const kind=ID_KINDS.find(([re])=>re.test(id));
  return kind?kind[1]:null;
}
const plainNumber=v=>String(Math.round(Number(v)*100)/100);
// Text the engine or a model wrote, as a homeowner reads it (QA 2026-11-29):
// «[template/room]» and bare ids become room names, «apartment_1» «الشقة 1»,
// «see program.json» goes, and «باب S» says which wall. «room/element» reads as
// the element of its room, «room-room» as the two rooms, any other id by its
// kind (never the bare «فراغ»), and «z=30.0» in words. The engineer view
// («إظهار المعرّفات الهندسية») keeps the text as written.
// ACS's own checks and tables a text may name (live QA 2026-12-02: «(قيمة acs_plot_rules
// الافتراضية)» read «(قيمة عنصر في التصميم الافتراضية)», and the designer report
// «acs_validate»), a block of the plan file, a wall's letter and an English gloss, as
// acs_plan_bridge.owner_words says them.
const MODULE_WORDS={acs_plot_rules:'جدول اشتراطات الأرض',acs_validate:'فحص التصميم',acs_brief_check:'فحص المتطلبات',acs_life_safety:'فحص السلامة',
  acs_fls:'فحص السلامة من الحريق',acs_egress:'فحص مخارج الطوارئ',acs_room_dimensions:'حساب المقاسات الصافية',acs_stairs:'قواعد الدرج',
  acs_apartment_quality:'فحص جودة الشقق',acs_residential_access:'فحص الوصول والحركة',acs_dwelling_zoning:'فحص تقسيم المسكن',acs_site_features:'عناصر الموقع',acs_programs:'برامج المباني',
  acs_drafting_standards:'معايير الرسم',acs_drawing_text:'فحص النص في الرسومات',acs_report_facts:'مطابقة التقرير للتصميم',
  acs_healthcare_program:'برنامج المنشأة الصحية',warehouse_planning:'فحص تخطيط المستودع',acs_storey_geometry:'مناسيب المبنى وفتحات الأبواب',
  // A function named apart from its module's check (round 5, 2026-12-07: the stall count read «فحص السلامة» twice).
  'acs_life_safety.apartment_parking':'حساب المواقف المطلوبة'};
const MODULE_CALL=/(?<![A-Za-z0-9_])(acs_[a-z0-9_]+|warehouse_planning)((?:\.[A-Za-z_+]+)*(?:\((?:[^()]|\([^()]*\))*\))?)/g;
const PATH_WORDS={'site.features':'عناصر الموقع','site.garden':'حدائق الموقع','site.paths':'ممرات الموقع','site.gates':'بوابات الموقع',
  'site.streets':'شوارع الموقع','meta.assumptions':'افتراضات التصميم','meta.room_sizes':'مقاسات الغرف'};
const SIDE_WORDS={N:'الشمالي',S:'الجنوبي',E:'الشرقي',W:'الغربي'};
const LATIN_WORDS={'موقف carport':'موقف مظلل',carport:'مظلة سيارات',canopy:'مظلة',stalls:'مواقف',stall:'موقف',driveway:'ممر السيارات'};
const moduleWord=(name,call='')=>{const base=name.replace(/\.py$/,''),fn=/^\.([A-Za-z_]+)/.exec(call||'');
  return (fn&&MODULE_WORDS[base+'.'+fn[1]])||MODULE_WORDS[base]||'أدوات الفحص في ACS';};
// A slot of an element in a measured table («level_0_warehouse_1/dock-s#1»): its kind and number, of its room.
function slotLabel(key){
  const m=/^([A-Za-z][\w-]*)\/([A-Za-z][\w-]*)#(\d+)$/.exec(String(key));if(!m)return null;
  const k=idKnowledge(),room=planRoomId(m[1],k),word=idWord(m[2],k)||'عنصر';
  return word+' '+m[3]+(room?' – '+roomName(null,room):'');
}
function ownerText(message){
  const text=String(message??'');
  if(engineerIds())return text;
  const k=idKnowledge();
  const isId=v=>/[\d_]/.test(v)||idWord(v,k)!==null;
  return text
    .replace(MODULE_CALL,(all,name,call)=>moduleWord(name,call))
    .replace(/(?<![A-Za-z0-9_.])((?:site|meta)(?:\.[A-Za-z_][A-Za-z0-9_]*)+)(?![A-Za-z0-9_])/g,(all,path)=>PATH_WORDS[path]||(path.startsWith('site.')?'الموقع':''))
    .replace(/\(\s*([NSEW](?:\s*(?:,|،|\/|و|and)\s*[NSEW])*)\s*\)/g,(all,sides)=>'('+sides.match(/[NSEW]/g).map(x=>SIDE_WORDS[x]).join(' و')+')')
    .replace(/(?<=[\u0600-\u06FF»])\s*\(\s*[A-Za-z][A-Za-z.\/_-]*\s*\)/g,'')
    .replace(/(?<![A-Za-z])(موقف carport|carport|canopy|stalls|stall|driveway)(?![A-Za-z])/gi,w=>LATIN_WORDS[w.toLowerCase()])
    .replace(/([A-Za-z][\w-]*\/[A-Za-z][\w-]*)#(\d+)/g,all=>slotLabel(all)||all)
    .replace(/\[([^/\]\s]+)\/([^\]\s]+)\]\s*/g,(all,template,roomId)=>roomName(template,roomId)+': ')
    .replace(/\[[A-Za-z0-9_.-]+\]\s*/g,'')
    .replace(/\b([A-Za-z][\w-]*)\/([A-Za-z][\w-]*)\b/g,(all,a,b)=>{
      if(!isId(a)&&!isId(b))return all;
      const room=planRoomId(a,k);
      if(k.templates.has(a)&&k.rooms.has(b))return roomName(a,b);
      const element=k.elements.get(b);
      if(room&&element&&element.room_id===room)return (ELEMENT_WORDS[element.collection]||'عنصر')+' '+roomName(element.template,room);
      const inner=idWord(b,k),outer=idWord(a,k);
      return inner&&outer?inner+' '+outer:inner||outer||'عنصر في التصميم';
    })
    .replace(/\b([a-z][a-z0-9_]*)-([a-z][a-z0-9_]*)\b/g,(all,a,b)=>{
      const ra=planRoomId(a,k),rb=planRoomId(b,k);
      return ra&&rb?roomName(null,ra)+' و'+roomName(null,rb):all;
    })
    .replace(/^([A-Za-z][\w-]*[\d_-][\w-]*):\s*/,(all,id)=>{const word=idWord(id,k);return word?word+': ':'';})
    .replace(/(?:الشقة\s+)?\bapartment_(\d+)\b/g,(all,n)=>'الشقة '+n)
    .replace(/\s*\(?\s*\b(?:see|راجع)\s+[\w./-]+\.(?:json|md|txt|py)\b\s*\)?/gi,'')
    .replace(/(باب|نافذة|شباك)\s+([NSEW])(?![A-Za-z])/g,(all,what,edge)=>what+' في الجدار '+WALL_NAMES[edge])
    // Final audit FA-17: «نافذة على الحافة E خارج حدود الجدار (offset=0.90 عرض=2.40, الطول=4.20)»
    // (acs_validate): the wall by its name, the opening's numbers in words and metres.
    .replace(/على الحافة\s+([NSEW])(?![A-Za-z])/g,(all,edge)=>'في الجدار '+WALL_NAMES[edge])
    .replace(/\(\s*offset\s*=\s*([-+]?\d+(?:\.\d+)?)\s*،?\s*عرض\s*=\s*(\d+(?:\.\d+)?)\s*[,،]\s*الطول\s*=\s*(\d+(?:\.\d+)?)\s*\)/g,
      (all,offset,width,span)=>'(عرض الفتحة '+plainNumber(width)+' م ومركزها على '+plainNumber(offset)+' م من طرف الجدار، وطول الجدار '+plainNumber(span)+' م)')
    // A coordinate is the engineer's: an aside that only states one goes, any other reads in metres.
    .replace(/\s*\([^()]*\b[xyz]\s*=\s*[-+]?\d+(?:\.\d+)?[^()]*\)/g,'')
    // Launch test L3-13: «(x من 16.2 إلى 16.8 م، وz من 3 إلى 9 م)» after a gap the finding already
    // names by its rooms goes; the buildable area keeps only its size («14 × 17 م = 238 م²»).
    .replace(/:\s*x\s+من\s+[-+]?[\d.]+\s+إلى\s+[-+]?[\d.]+\s*م?\s*،?\s*وz\s+من\s+[-+]?[\d.]+\s+إلى\s+[-+]?[\d.]+\s*م?\s*\(([^()]*)\)/g,(all,size)=>': '+size)
    .replace(/\s*\(\s*[xz]\s+من\s[^()]*\)/g,'')
    .replace(/\s*،?\s*و?\b[xz]\s+من\s+[-+]?[\d.]+\s+إلى\s+[-+]?[\d.]+(?:\s*م(?![\u0600-\u06FF]))?/g,'')
    .replace(/(?<![A-Za-z])([xyz])\s*=\s*([-+]?\d+(?:\.\d+)?)/g,(all,axis,v)=>plainNumber(v)+' م '+AXIS_WORDS[axis])
    .replace(/(\s?)\b([a-z][a-z0-9]*(?:_[a-z0-9]+)+)\b/g,(all,space,id,at,whole)=>{
      const word=idWord(id,k)||'عنصر في التصميم';
      return whole.slice(0,at).endsWith(word)?'':space+word;   // «نقطة lt_1» is «نقطة», not «نقطة نقطة»
    });
}
// «[template/room] نص» becomes «اسم الفراغ – الدور: نص»; the bracket breaks RTL.
function findingMessage(message){
  return ownerText(message);
}
function renderVersions(data){
  $('cwRevision').replaceChildren();$('cwCompareRevision').replaceChildren();
  for(const revision of data?.history||[]){
    const when=dayText(revision.created_at,WHEN),label='النسخة '+revision.version+' · '+(revision.state==='APPROVED'?'معتمدة تخطيطيًا':'مسودة')+(when?' · '+when:'')+' · '+revisionNote(revision.note);
    const o=el('option',label,$('cwRevision'));o.value=revision.revision_id;o.dataset.short='النسخة '+revision.version+' · '+(revision.state==='APPROVED'?'معتمدة تخطيطيًا':'مسودة');
    const ref=el('option',label,$('cwCompareRevision'));ref.value=revision.revision_id;
  }
}
function projectCopy() {
  const residential=$('cwType').value==='residential';
  // Typology-specific guidance lives in the examples, not in a side box.
  $('cwBrief').placeholder=residential?'مثال: فيلا من دورين على أرض 20 × 30 م، أربع غرف نوم ومجلس قريب من المدخل…':'مثال للمستودعات: مستودع توزيع على أرض 60 × 80 م، رصيف استلام شرقي وشحن غربي، ورفوف بارتفاع 8 م…';
  $('cwChat').placeholder=residential?'مثال: افصل مجلس الضيوف عن الصالة، وأكمل اتصال الدرج بالدور العلوي.':'مثال: انقل منطقة التجهيز بجوار الشحن، مع الحفاظ على الأقفال الحالية.';
}
let root, briefEditor, runWords = null, typePick, planUpload, residentialOptions, projectId, state = null, packet = null, selected = null, busy = false, pendingJob = null, pollTimer = null, revisionEpoch = 0, viewerEpoch = 0, activeStep = 1, viewerDispose = null;
let progressState=null,progressTimer=null,starting=false,objectSelection=null,failedJob=null,failedCalls=0;
const draftKey = () => 'acs_brief_draft:' + window.ACS_AUTH.storageScope();
// The description's limits, as the server counts them: the designer's from the
// workspace state (acs_agent_designer.BRIEF_MAX_CHARS), the quick generator's the
// textarea's own (58000; the server allows 60000 for the note the page adds).
const DESIGNER_BRIEF_MAX=20000,QUICK_BRIEF_MAX=58000;
const designerBriefMax=()=>Number.isInteger(state?.designer_brief_max_chars)&&state.designer_brief_max_chars>0?state.designer_brief_max_chars:DESIGNER_BRIEF_MAX;
const jobKey = () => 'acs_plan_job:' + window.ACS_AUTH.storageScope();
let plotRules=null,briefReader=null;
// «صور تخيلية»: AI photoreal stills of the 3D view (ui/photoreal.mjs), apart from the engineering files.
let renders=null,photorealBar=null;
const photoreal=(host,source,revisionId)=>(photorealBar=attachPhotoreal(host,{projectId:()=>projectId,revisionId,source,gallery:renders,switchSource:captureSource(revisionId)}));
// Prefer approved geometry for photos. The interactive walk still opens
// on the designer model. Respect an explicit camera source per revision.
const captureChoice=new Map(),approvedMissing=new Set();
function captureSource(revisionId){
  const origin=designOrigin(state);
  if(!origin?.job||!revisionId||state?.revision_id!==revisionId||!state?.history?.some(v=>v.revision_id===revisionId&&v.state==='APPROVED'))return null;
  return {preferred:captureChoice.get(revisionId)||(approvedMissing.has(revisionId)?'designer':'approved'),
    choose:source=>captureChoice.set(revisionId,source),open:source=>openForCapture(source,origin,revisionId)};
}
// The model the owner captures from, shown in the viewer; resolves with its photoreal
// bar, or null. An approved 3D that cannot be built yet leaves the designer's model,
// as «عرض المجسّم» does.
async function openForCapture(source,origin,revisionId){
  if(busy||state?.revision_id!==revisionId||activeStep!==4)return null;
  setBusy(true);
  try{
    if(source==='designer')await showDesignerModel3D(origin.job,origin);
    else try{await exportFile('gltf',true);}
    catch(error){
      if(!/^DOWNSTREAM_/.test(String(error?.code||'')))throw error;
      approvedMissing.add(revisionId);await showDesignerModel3D(origin.job,origin);
    }
    return state?.revision_id===revisionId&&photorealBar?.bar?.isConnected?photorealBar:null;
  }catch(error){safeError(error);return null;}
  finally{setBusy(false);}
}
// The album's third view is named from the model (ui/photoreal.mjs viewLabel): the
// site of the version on screen; another version's album keeps its stored name.
const poolOf=revisionId=>revisionId&&revisionId===state?.revision_id&&Array.isArray(packet?.projections)
  ?packet.projections.some(p=>siteFeatures(p?.site).some(f=>f.kind==='pool')):null;
function el(tag, text, parent, cls) { const n=document.createElement(tag);if(text!==null)n.textContent=text;if(cls)n.className=cls;if(parent)parent.append(n);return n; }
// On phones #cwStatus may be offscreen. Keep errors until dismissed,
// reserve room below the controls and suppress toast repeats on polls.
let toastTimer=0,toastReturn=null;
function status(text, bad=false, {toast=null,submitter}={}) {
  const line=$('cwStatus');line.textContent=text;line.classList.toggle('bad',bad);line.setAttribute('role',bad?'alert':'status');
  notify(text,bad,toast,submitter);
}
// Whether any of it shows on the screen. In the 3D studio the page's panels scroll on their own: a line
// scrolled out of one still lies within the screen, and «سجّلنا جوابك» was said where nobody saw it (26 Dec 2026).
function inView(node){
  const r=node?.getBoundingClientRect?.();if(!r?.height)return false;
  let top=Math.max(r.top,0),bottom=Math.min(r.bottom,innerHeight);
  for(let box=node.parentElement;box;box=box.parentElement){
    if(/^(?:visible)?$/.test(getComputedStyle(box).overflowY))continue;
    const b=box.getBoundingClientRect();top=Math.max(top,b.top);bottom=Math.min(bottom,b.bottom);
  }
  return bottom>top;
}
function notify(text,bad,force,submitter){
  const box=$('cwToast');if(!box)return;
  if(force===false){if(!bad)hideToast(false);return;}   // a repeated error leaves its banner as it is
  clearTimeout(toastTimer);
  if(!text||!(bad||force===true||!inView($('cwStatus')))){hideToast(false);return;}
  if(box.hidden)toastReturn=document.activeElement;
  $('cwToastText').textContent=text;box.classList.toggle('bad',bad);
  const go=$('cwToastGo'),named=['cwCompleteOpenings','cwRecoverJob'].map($).find(b=>b&&!b.hidden&&text.includes('«'+b.textContent.trim()+'»'));
  if(go){go.hidden=!named;go.textContent=named?.textContent.trim()||'';go.onclick=named?()=>{if(named.disabled)return;hideToast(false);if(!named.hidden)named.click();}:null;}
  // One announcement: the banner speaks for an error, the status line for the rest.
  box.setAttribute('role',bad?'alert':'status');box.setAttribute('aria-live',bad?'assertive':'off');
  $('cwStatus').setAttribute('aria-live',bad?'off':'polite');
  box.hidden=false;root.classList.add('cw-toast-open');
  const top=box.offsetTop;   // where it settles: its entry animation moves it, the layout box does not
  root.style.setProperty('--cw-toast-space',Math.ceil(innerHeight-top)+'px');
  // A control showing at the screen's foot (the one just pressed is often half in view)
  // goes whole above the banner; a large one (a plan room, a long text box) stays.
  // A wrapping status line can push the submitter entirely below the viewport.
  // Keep it in the calculation even on touch browsers that do not focus taps.
  let over=0;
  for(const node of root.querySelectorAll('button,a[href],input,select,textarea,summary,[role=button]')){
    if(box.contains(node))continue;
    const r=node.getBoundingClientRect();
    if(r.width&&r.height&&r.height<=120&&r.bottom>top-8&&(r.top<innerHeight||node===submitter))over=Math.max(over,r.bottom-top+8);
  }
  // A validation alert persists. Clear the tapped button before the first
  // paint, even if focus or a layout update interrupts a smooth scroll.
  if(over>0)root.scrollBy?.({top:Math.ceil(over),behavior:bad?'instant':scrollMotion()});
  if(!bad&&!named)toastTimer=setTimeout(()=>hideToast(false),7000);
}
function hideToast(returnFocus){
  const box=$('cwToast');if(!box||box.hidden)return;
  clearTimeout(toastTimer);
  const inside=box.contains(document.activeElement);
  box.hidden=true;root.classList.remove('cw-toast-open');root.style.removeProperty('--cw-toast-space');
  $('cwStatus').setAttribute('aria-live','polite');
  if((returnFocus||inside)&&toastReturn?.isConnected)toastReturn.focus?.({preventScroll:true});
  toastReturn=null;
}
// Minutes in Arabic counting (live 2026-11-29: «مضت 2 دقيقة»): دقيقة واحدة،
// دقيقتان، 3 إلى 10 دقائق، 11 فأكثر دقيقة (beyond 100 by the last two digits:
// 103 دقائق، 115 دقيقة). test_designer_progress_words.mjs reads this block.
export function minutesText(n){
  const m=Math.max(0,Math.floor(Number(n)||0)),last=m%100;
  if(m===0)return 'أقل من دقيقة';
  if(m===1)return 'دقيقة واحدة';
  if(m===2)return 'دقيقتان';
  return m+(last>=3&&last<=10?' دقائق':' دقيقة');
}
// Only the managed designer reports elapsed working minutes (audit V-03), so the usual time is
// its own. «لهذا التصميم»: the time said above the brief can be that of the other way
// (audit 25 Dec 2026, arabic#1: both were on the page at once, with no word between them).
export function designerNote(minutes,waitedSeconds=0){
  const m=Math.max(0,Math.floor(Number(minutes)||0));
  const end=DESIGN_MINUTES.session[1],long=m>end||Number(waitedSeconds)>end*60;
  return ' مضت '+minutesText(m)+' من عمل المصمم'+(long?'. يستغرق هذا التصميم أطول من المعتاد؛ ما زال يعمل ويمكنك المغادرة والعودة.':'، والمعتاد لهذا التصميم '+usualMinutes('session')+'.');   // one digit style in the line (journey 2026-11-30)
}
// How long ago the server last answered (launch test 2026-12-02: «قبل 0 ثانية»,
// «قبل 3 ثانية»): «الآن» for a few seconds, then counted as Arabic counts them.
export function secondsAgoText(n){
  const s=Math.max(0,Math.floor(Number(n)||0));
  if(s<5)return 'الآن';
  if(s<60)return 'قبل '+s+(s<=10?' ثوانٍ':' ثانية');
  const m=Math.floor(s/60);
  return 'قبل '+(m===2?'دقيقتين':minutesText(m));   // after «قبل»: دقيقتين
}
// What a long design is doing under its one phase line (launch test 2026-12-02: one
// line for 34 minutes), from what the job's progress holds: the independent grader's
// rounds, once it has finished one, and whether it sent the design back to improve.
// Said only where the server reports the rounds (progress.reviews); nothing is guessed.
export function designStepText(phase,progress){
  if(progress?.spend_wait===true)return DESIGN_WAIT;
  if(!Number.isInteger(progress?.reviews)||progress.reviews<0)return '';
  const reviews=progress.reviews,rounds=Number.isInteger(progress.rounds)&&progress.rounds>0?progress.rounds:3;
  if(phase==='REVIEW')return 'المراجعة المستقلة: الجولة '+Math.min(rounds,reviews+1)+' من '+rounds+'.';
  if(phase!=='LAYOUT')return '';
  if(!reviews)return 'المصمم يعمل على تصميمه الأول؛ لم تبدأ المراجعة المستقلة بعد.';
  return progress.revising===true?'أعاد المقيّم المستقل التصميم للتحسين بعد الجولة '+reviews+' من '+rounds+'، والمصمم يحسّنه الآن.'
    :'أنهى المقيّم المستقل '+(reviews===1?'جولة واحدة':reviews===2?'جولتين':reviews+' جولات')+' من '+rounds+'.';
}
function progressTick(){
  if(!progressState)return;
  const seconds=Math.max(0,Math.floor((Date.now()-progressState.startedAt)/1000));
  const clock=[Math.floor(seconds/3600),Math.floor(seconds/60)%60,seconds%60].map(n=>String(n).padStart(2,'0')).join(':');
  $('cwJobElapsed').textContent=(progressState.fromSubmission?'الوقت منذ إرسال الطلب: ':'الوقت في هذه المتابعة: ')+clock;
  $('cwJobElapsed').dataset.seconds=String(seconds);
  // The job's own progress (the designer's minutes, the groups placed) is kept with
  // the clock: written once per poll, it was wiped by the next one-second tick.
  const note=Number.isInteger(progressState.designMinutes)?designerNote(progressState.designMinutes,seconds):(progressState.note||'');
  $('cwJobHeartbeat').textContent=(progressState.lastSeenAt?'آخر تحديث من الخادم '+secondsAgoText((Date.now()-progressState.lastSeenAt)/1000)+'.':'في انتظار تأكيد الحالة من الخادم.')+note;
}
function progressPhase(phase,confirmed=false){
  if(!progressState)return;
  const labels={SUBMITTING:'جارٍ إرسال الطلب…',ADMITTING:'وصل طلبك إلى الخادم…',CHECKING:'جارٍ التحقق من حالة المهمة…',QUEUED:'المهمة في قائمة الانتظار',RUNNING:'الخادم يعالج المخطط',UNDERSTANDING:progressState.kind==='chat_edit'?'الذكاء الاصطناعي يطبّق تعديلك على المخطط (عادةً من دقيقتين إلى خمس دقائق)':'فهم برنامج المشروع',LAYOUT:progressState.design?'تصميمك يتشكّل الآن… نوزّع الغرف ونحدّد مواقع الأبواب والنوافذ.':progressState.read?'قراءة المخطط':'توزيع الغرف على الأدوار',ROOM_DETAILS:'تفصيل الأبواب والنوافذ',REVIEW:progressState.design?'مقيّم مستقل يراجع التصميم وقد يعيده للتحسين':'مراجعة المخطط',SAVING:'حفظ النسخة',START_UNCONFIRMED:'بدء غير مؤكد: لم يصل رد مزوّد الذكاء الاصطناعي على طلب بدء التصميم. نبحث عن جلسة التصميم لدى المزوّد، ولن يُفتح تصميم ثانٍ لهذه المهمة.',RECONNECTING:'جارٍ إعادة الاتصال بالخادم… مغادرة الصفحة لا توقف المهمة.',OFFLINE:'لا نصل إلى الخادم الآن. نعيد المحاولة تلقائيًا؛ مغادرة الصفحة لا توقف المهمة.',UNKNOWN:'تعذّر التحقق من الحالة. اضغط متابعة المهمة عند عودة الاتصال.'};
  if(progressState.provider==='openai')Object.assign(labels,{
    REVIEW:'نراجع تفاصيل تصميمك ونتحقّق من مطابقتها لوصفك.',
    SAVING:'نجهّز مخططاتك ومجسّمك للعرض والتنزيل.'
  });
  const text=labels[phase]||labels.CHECKING;
  if($('cwJobPhase').textContent!==text)$('cwJobPhase').textContent=text;
  $('cwJobProgress').dataset.phase=phase;
  $('cwJobActivity').hidden=['UNKNOWN','RECONNECTING','OFFLINE'].includes(phase);   // no claim of activity without an answer
  if(confirmed)progressState.lastSeenAt=Date.now();
  progressTick();
}
function beginJob(id,saved=null,read=!!saved?.read,design=!!saved?.design,kind=JOB_KINDS.includes(saved?.kind)?saved.kind:design?'design':read?'read_plan':'generate',resumed=false){
  clearInterval(progressTimer);pendingJob=id;failedJob=null;if($('cwResumeJob'))$('cwResumeJob').hidden=true;if($('cwToDesigner'))$('cwToDesigner').hidden=true;
  const failure=lastFailure,key=jobKey();dropLost(key,id);resumed=!!(saved?saved.resumed:resumed);
  renderLastFailure(null);   // a new attempt is the newest news; its own outcome follows
  const valid=typeof saved?.startedAt==='number'&&Number.isFinite(saved.startedAt)&&saved.startedAt>0&&saved.startedAt<=Date.now();
  progressState={startedAt:valid?saved.startedAt:Date.now(),fromSubmission:saved===null||(valid&&saved.fromSubmission!==false),lastSeenAt:0,read,design,kind,unseen:saved===null||saved.seen===false,failure,resumed,unsent:saved?.unsent===true};
  const words=saved?runWords?.begin(kind,saved.words):resumed?runWords?.resume(kind):runWords?.start(kind);   // what step 1 held at the start
  try{localStorage.setItem(key,JSON.stringify({jobId:id,startedAt:progressState.startedAt,fromSubmission:progressState.fromSubmission,read,design,kind,words,resumed,seen:!progressState.unseen}));}catch(e){}
  $('cwJobProgress').hidden=false;$('cwJobProgress').dataset.startedAt=String(progressState.startedAt);
  if($('cwJobStep')){$('cwJobStep').textContent='';$('cwJobStep').hidden=true;}
  revealProgress();
  progressPhase(saved?'CHECKING':'SUBMITTING');progressTimer=setInterval(progressTick,1000);
  syncRunning();
}
// Reposition after the toast moves the page, without a competing smooth scroll.
function revealProgress(){
  const card=$('cwJobProgress');if(!card||card.hidden)return;
  const r=card.getBoundingClientRect();
  if(r.height&&(r.top<0||r.bottom>innerHeight))card.scrollIntoView?.({block:r.height>innerHeight*.8?'start':'center',behavior:'auto'});
}
function stopProgress(){runWords?.end(false);clearInterval(progressTimer);progressTimer=null;progressState=null;if($('cwJobProgress'))$('cwJobProgress').hidden=true;syncRunning();}
// Reopening a running design must not offer a second paid start.
function syncRunning(){
  if(!root)return;
  const running=!!progressState,design=progressState?.design===true||progressState?.kind==='design';
  root.classList.toggle('cw-job-running',running);
  const note=$('cwRunningNoteText');if(!note)return;
  note.textContent=!running?'':design?'يجري الآن تصميم كامل لهذا المشروع. لا تُعرض البدائل السريعة حتى ينتهي، وتابع تقدّمه في البطاقة أعلاه.'
    :'تجري الآن مهمة لهذا المشروع. لا تُعرض البدائل السريعة حتى تنتهي، وتابع تقدّمها في البطاقة أعلاه.';
  $('cwReviewRunningTitle').textContent=design?'التصميم الكامل جارٍ':'جارٍ إعداد المخطط';
  $('cwReviewRunningText').textContent=design?'تظهر هنا مراجعة التصميم عند اكتماله.':'تظهر هنا مراجعة المخطط عند اكتمال المهمة.';
}
// Audit BE-03: the reference the server logged a refusal or failure under is shown
// with it, so a member can quote it and the operator finds that exact line.
const withReference=(text,e)=>typeof e?.requestId==='string'&&/^[A-Za-z0-9_-]{4,64}$/.test(e.requestId)?text+' (رقم المرجع: '+e.requestId+')':text;
function safeError(e,submitter) {
  const friendly={APPROVAL_REQUIRED:'اعتمد النسخة المختارة قبل التحويل والتصدير.',STALE_REVISION:'وصل تعديل أحدث لهذا المشروع. افتح آخر نسخة ثم أعد العملية.',LOCK_VIOLATION:'هذا التعديل يمس عنصرًا مقفلًا. عدّل الطلب أو ألغِ قفله أولًا.'};
  // Owner 2026-11-29: the way out of that refusal is one press, not a chat request.
  if(/^DOWNSTREAM_GEOMETRY_/.test(e?.code||'')&&$('cwCompleteOpenings'))$('cwCompleteOpenings').hidden=false;
  status(withReference(friendly[e?.code]||modelRefusal(e?.code,e?.format)||ownerMessage(e?.code,e?.message,'تعذّر إكمال العملية. حاول مجددًا.'),e),true,{submitter});
  if(e?.asks)showAsked(e.asks);
}
// An edit of an approved version asks for the new-draft box first. It stands at the top of the
// review, off the screen of the button that was refused (member_journey#5): the refusal takes him
// to it, with a ring the browser would not draw after a mouse press, until he ticks it.
function confirmDraft(){
  const box=$('cwEditApprovalConfirm');if($('cwEditApprovalNotice').hidden||box.checked)return;
  throw Object.assign(new Error('أكد إنشاء مسودة جديدة قبل تعديل النسخة المعتمدة: ضع علامة في المربع المحدد أمامك ثم أعد المحاولة.'),{asks:box});
}
function showAsked(box){
  const row=box.closest('label')||box;row.classList.add('cw-asked');
  box.addEventListener('change',()=>row.classList.remove('cw-asked'),{once:true});
  row.scrollIntoView?.({block:'center',behavior:scrollMotion()});box.focus?.({preventScroll:true});
}
// Server messages without Arabic text (engine diagnostics) never reach the owner raw.
const hasArabic=text=>/[\u0600-\u06FF]/.test(text);
const englishServerMessages={
  INVALID_GEOMETRY:'تعذّر رسم المخطط: في غرفه أو أدواره خلل لم نتعرف عليه. نسختك المحفوظة كما هي.',
  OPTION_TYPOLOGY_UNKNOWN:'مقارنة مؤشرات النسخ غير متاحة لهذا المشروع لأن نوع المبنى غير مسجّل في نسخه المحفوظة.',
  OPTION_TYPOLOGY_MISMATCH:'لا يمكن مقارنة نسختين لنوعي مبنى مختلفين.',
  ROOM_NOT_FOUND:'الفراغ المحدد غير موجود في هذه النسخة. افتح آخر نسخة ثم أعد الاختيار.',
  LOCK_CONTEXT_CHANGED:'هذا التعديل يمس غرفة أو دورًا فيه عنصر مقفل. فكّ القفل أولًا ثم أعد المحاولة.',
};
function ownerMessage(code,message,fallback){
  if(typeof message==='string'&&message.trim()&&hasArabic(message))return message;
  return englishServerMessages[code]||fallback;
}
// Why a design's files did not open, as the back end says it (audit 25 Dec 2026, integration#3).
function fileReason(e,fallback){const why=(e?.unsaid?fallback:ownerMessage(e?.code,e?.message,fallback)).trim();return /[.!؟]$/.test(why)?why:why+'.';}
function setBusy(on) { busy=on;root.setAttribute('aria-busy',String(on));$('cwRevision').disabled=on;(root.ownerDocument||root).querySelectorAll('[data-mutate]').forEach(b=>{b.disabled=on||!!pendingJob||b.dataset.unavailable==='true';});syncNewProjectWhy();syncApproval();examples.sync(); }
// Round 5 (2026-12-07): «إنشاء المشروع» stood greyed out while a design ran, and nothing said
// why. The reason stands beside it while this project's job runs.
const NEW_PROJECT_WAIT='يتاح إنشاء مشروع جديد بعد انتهاء العمل الجاري في هذا المشروع. يكمل العمل وإن غادرت الصفحة، ويمكنك الآن فتح مشروع آخر من قائمة «المشروع».';
function syncNewProjectWhy(){const why=$('cwNewProjectWhy');if(!why)return;why.textContent=pendingJob?NEW_PROJECT_WAIT:'';why.hidden=!pendingJob;}
// Share pending reads until they settle, then reuse a result for 3 s.
// A busy response may be retried once by the shared reader, never by a writer.
const STATE_TTL_MS=3000,stateReads=new Map();let stateGeneration=0;
function sharedState(body){
  const now=Date.now();
  for(const [key,entry] of stateReads)if(now-entry.at>STATE_TTL_MS)stateReads.delete(key);
  const scope=()=>[window.ACS?.authSession?.user?.id,projectId,window.ACS?.projectId].join('|')+'|';
  const owner=scope(),key=owner+(body.revision_id||'head'),hit=stateReads.get(key);
  if(hit)return hit.promise;
  const generation=stateGeneration;
  const current=()=>generation===stateGeneration&&scope()===owner;
  const promise=fetchApi(body,false).catch(async e=>{
    if(e?.code!=='STATE_BUSY'||!current())throw e;
    await new Promise(resolve=>setTimeout(resolve,600+Math.random()*1400));
    if(!current())throw e;
    return fetchApi(body,false);
  }).then(data=>{
    if(owner!==scope())throw new Error('تغيّر المشروع أو الحساب. افتح المشروع من جديد.');
    if(current()){
      const kept={at:Date.now(),promise:Promise.resolve(data)},rid=data?.revision_id;
      stateReads.set(key,kept);
      if(typeof rid==='string'&&rid){
        stateReads.set(owner+rid,kept);
        if(data.head===rid)stateReads.set(owner+'head',kept);
      }
    }
    return data;
  });
  stateReads.set(key,{at:Infinity,promise});
  promise.catch(()=>{if(stateReads.get(key)?.promise===promise)stateReads.delete(key);});
  return promise;
}
async function api(body, commands=false) {
  if(!commands&&body?.action==='state'&&Object.keys(body).every(k=>k==='action'||k==='revision_id'))return sharedState(body);
  dropSharedState();
  let data;
  try{
    const lost=!commands&&JOB_STARTS.has(body?.action)&&body.action!=='read_brief'&&await arrivedAfterAll();
    if(lost)throw Object.assign(new Error(ARRIVED),{code:'EARLIER_START',status:409,lost});
    data=await fetchApi(body,commands);
  }catch(e){journeyOf(body,e);throw e;}
  journeyOf(body,null);
  return data;
}
// Journey events (core/journey.mjs): a version saved by a command, a version approved,
// and a save or a job start the server refused, by its error code; nothing of the body.
const SAVE_ACTIONS=new Set(['accept_design_value','accept_room_finding','adopt_generated','adopt_proposed_size','clear_sizes_version',
  'close_voids','complete_openings','edit_geometry','add_boundary','ensuite_version','remove_object','restore','set_roof','set_room_lock','reimport_design',
  'stair_door_version','accept_repair','street_answer']);
function journeyOf(body,error){
  const action=body?.action;
  const saves=SAVE_ACTIONS.has(action)&&(action!=='reimport_design'||body.confirmed===true);
  if(!saves&&action!=='approve'&&!JOB_STARTS.has(action))return;
  if(error)journey('failed',{surface:'workspace',code:error?.code,project:projectId});
  else if(action!=='approve'&&!saves)return;
  else journey('saved',{surface:'workspace',kind:action==='approve'?'approve':'save',project:projectId});
}
function dropSharedState(){stateReads.clear();stateGeneration++;}
// The locks panel reads the same shared state instead of its own request, and
// drops it around its own commands, which do not pass through api().
if(typeof window!=='undefined'){
  window.ACS_WORKSPACE_STATE=body=>projectId&&projectId===window.ACS?.projectId
    ?sharedState({action:'state',...(body?.revision_id?{revision_id:body.revision_id}:{})}):null;
  window.ACS_WORKSPACE_STATE_DROP=dropSharedState;
}
// Workers have no service key and may run 30 min. Renew before launch,
// and once more if the server explicitly refuses an expiring token.
const JOB_STARTS=new Set(['generate','chat_edit','read_brief','resume','design']);
const JOB_TOKEN_MIN_S=35*60;
async function fetchApi(body, commands=false, renewed=false) {
  const starts=!commands&&JOB_STARTS.has(body?.action);
  const session=await window.ACS_AUTH.freshSession(renewed?Infinity:starts?JOB_TOKEN_MIN_S:0);
  if(!session)throw Object.assign(new Error('انتهت جلسة الدخول. أعد تحميل الصفحة لتسجيل الدخول؛ نسخك محفوظة.'),{code:'AUTH_REQUIRED',status:401}); // nothing was sent
  const path='/v1/projects/'+projectId+(commands?'/plan/commands':'/workspace');
  let response;
  try{response=await window.ACS_AUTH.acsFetchJSON(path,body,session.access_token,callTimeout(body.action));}
  catch(e){
    if(starts&&!renewed&&e?.code==='SESSION_REFRESH_REQUIRED')return fetchApi(body,commands,true);
    if(starts&&!body.facts&&e?.code==='SPEND_DAILY_CAP_REACHED'&&await inLine(e,status))return fetchApi(body,commands);
    throw e;
  }
  if(commands){
    if(!response.result||typeof response.result!=='object')throw new Error('لم يصل تأكيد مكتمل من خدمة المراجعة. افتح آخر نسخة محفوظة.');
    return response.result;
  }
  return response;
}
async function run(fn) { if(busy)return;setBusy(true);try{await fn();}catch(e){safeError(e);}finally{setBusy(false);} }
// run(fn) once the action under way has ended (the studio losing its WebGL as it opens)
const runFree=fn=>{const go=()=>busy?setTimeout(go,150):run(fn);go();};
function clearViewer() {
  viewerEpoch++;
  selectApprovedObject(null);
  if(viewerDispose){viewerDispose();viewerDispose=null;}
  const host=$('cwViewer');if(host){host.replaceChildren();host.hidden=true;delete host.dataset.revision;delete host.dataset.designerModel;}
  if($('cwShow3D'))$('cwShow3D').hidden=false;
  if($('cwShowApproved3D'))$('cwShowApproved3D').hidden=true;
}
// Final UI/UX audit FU-08: a step is ticked when it is done, not because it comes before the
// one on screen. ١ has a description sent (a design or a running job), ٢ has a design, ٣ the
// design on screen approved; ٤ is where the work is used, never "done".
function stepsDone(){
  const head=!!state?.revision_id;
  const approved=head&&!!state?.history?.some(row=>row.revision_id===state.revision_id&&row.state==='APPROVED');
  return {1:head||!!pendingJob,2:head,3:approved,4:false};
}
function syncStepsDone(){
  const done=stepsDone();
  root?.querySelectorAll('[data-step]').forEach(b=>{b.dataset.done=String(!!done[Number(b.dataset.step)]);});
}
// Steps the owner opens are browser-history entries, so Back returns to the previous step.
function step(n,{record=false}={}) {
  if(record&&activeStep!==n){try{history.pushState({...(history.state||{}),acsStep:n},'');}catch(e){}}
  const moved=activeStep!==n;
  activeStep=n;
  if(n===2)callsHint();
  if(n===2)syncOptions();
  if(n===2&&$('cwGenerateSource')){
    const uploaded=$('cwStartMode').value==='upload';root.querySelector('.cw-options').hidden=uploaded;$('cwGenerateSource').hidden=!uploaded;
    planUpload.step2(uploaded);syncDesignerHint();
    syncDesignDone(uploaded);
  }
  root.querySelectorAll('[data-step-panel]').forEach(p=>{const off=Number(p.dataset.stepPanel)!==n;if(off)closeDialogsIn(p);p.hidden=off;});
  root.querySelectorAll('[data-step]').forEach(b=>{if(Number(b.dataset.step)===n)b.setAttribute('aria-current','step');else b.removeAttribute('aria-current');});
  syncStepsDone();
  if(n!==4)clearViewer();else renders?.refresh();
  if(moved&&!root.classList.contains('cw-loading')){root.scrollTo?.(0,0);if(record)stepHeading(n);}
}
// Audit A11Y-08/A11Y-09: a step the owner opens, or the skip link, takes the focus to the
// step's first shown heading, so a screen reader says where it is.
function stepHeading(n,scroll=false){const h=[...root.querySelectorAll('[data-step-panel="'+n+'"] h2')].find(h=>h.offsetParent);if(h){h.tabIndex=-1;h.focus({preventScroll:!scroll});}}
// The project on the page is left (sign-out here or in another tab, another project, a deletion): nothing of it stays shown, open or running.
function leaveWorkspace(){stopProgress();clearTimeout(pollTimer);revisionEpoch++;clearViewer();state=null;packet=null;closeDialogsIn(document.body);root.hidden=true;}
// Audit UXAD-15: a step the owner opens drops the last step's note (an error stays).
const leaveStep=n=>{if(n!==activeStep&&!$('cwStatus').classList.contains('bad'))status('');};
function briefProgram(doubts=null) { return briefEditor.program(doubts,doubts&&$('cwType').value==='residential'&&residentialOptions?residentialOptions.home():null); }
// Launch test round 3 (L3-14): the project opened again after a failure showed step ٢'s
// generic «استثمار المساحة / وضوح الحركة / المرونة والفصل» where the flat cards had been,
// since «التالي» alone made them. Step ٢ opened directly shows the cards of step ١'s
// values when they make a program; «التالي» still checks and asks as before.
function syncOptions(){
  if(!residentialOptions||pendingJob||$('cwStartMode')?.value==='upload'||$('cwType').value!=='residential')return;
  let base;try{base=briefProgram([]);}catch(e){return;}
  if(!residentialOptions.current(base))try{residentialOptions.prepare(base);}catch(e){}
}
function fillBrief(data,typology=packet?.scorecard?.typology) {
  runWords?.clear();briefEditor.fill(data,typology);typePick?.fill(typology);residentialOptions?.fill();plotRules?.fill();residentialOptions?.refresh();briefReader?.fill(data);projectCopy();
}
// A selected option is not authoritative until its matching revision is loaded.
function loadedRevisionSelected() { return !!state?.revision_id&&$('cwRevision')?.value===state.revision_id; }
function headRevisionSelected() { return loadedRevisionSelected()&&state.revision_id===state.head; }
function contextDefaultsText(summary,revision){
  if(!summary||!revision?.id||!revision.model_hash||summary.revision_id!==revision.id||summary.model_hash!==revision.model_hash||!Array.isArray(summary.items))return '';
  const seen=new Set(),counts={column:0,railing:0,plant:0,planter:0};
  for(const row of summary.items.slice(0,256)){
    if(!row)continue;
    const p=row.context_detail_provenance,key=JSON.stringify([row.template,row.level_index,row.room_id,row.object_id]);
    if(seen.has(key)||!Object.hasOwn(counts,row.kind)||row.count!==1||p?.schema!=='acs.context-detail/1'||p.source!=='system_default'||p.conceptual_only!==true||!['porch','balcony','courtyard'].includes(p.context))continue;
    seen.add(key);counts[row.kind]++;
  }
  const count=Object.values(counts).reduce((sum,n)=>sum+n,0);if(!count)return '';
  const labels={column:'أعمدة',railing:'درابزين',plant:'نباتات',planter:'أحواض نباتات'};
  return 'عناصر افتراضية ضمن هندسة النسخة: '+Object.entries(counts).filter(([,n])=>n).map(([kind,n])=>n+' '+labels[kind]).join('،')+'. '+(summary.truncated?'القائمة جزئية؛ العدد ليس إجمالي المشروع. ':'')+'افتراضات تخطيطية؛ لا تثبت كفاية إنشائية أو حماية من السقوط أو خلوصًا آمنًا. الإزالة تنشئ مسودة جديدة وتخضع للأقفال.';
}
function objectRemovalTarget(){
  const selection=objectSelection,summary=state?.object_actions,source=selection?.source;
  if(!selection||selection.epoch!==revisionEpoch||selection.viewer_epoch!==viewerEpoch||!headRevisionSelected()||!packet)return null;
  if(packet.revision.id!==state.revision_id||selection.revision_id!==state.revision_id||selection.model_hash!==packet.revision.model_hash||summary?.revision_id!==state.revision_id||summary.model_hash!==selection.model_hash)return null;
  if(!selection.source_id||source?.kind!=='element'||source.collection!=='objects'||selection.repeat_index!==0||!Array.isArray(summary.items))return null;
  const rows=summary.items.filter(row=>row.template===source.template&&row.room_id===source.room_id&&row.object_id===source.element_id&&row.level_index===source.level_index);
  if(rows.length!==1)return null;
  const row=rows[0];if(!row.supported||row.count!==1||!['column','railing','plant','planter'].includes(row.kind))return null;
  return row;
}
function selectApprovedObject(selection){
  objectSelection=selection?{...selection,source:{...selection.source},epoch:revisionEpoch,viewer_epoch:viewerEpoch}:null;
  if($('cwObjectConfirm'))$('cwObjectConfirm').checked=false;
  syncObjectSelection();
}
function syncObjectSelection(){
  const panel=$('cwObjectSelection');if(!panel)return;
  panel.hidden=!objectSelection;
  const target=objectRemovalTarget(),requiresDraft=state?.object_actions?.requires_new_draft===true;
  const names={column:'عمود',railing:'درابزين',plant:'نبات',planter:'حوض نباتات'};
  $('cwObjectDescription').textContent=target?(names[target.kind]+($('cwEngineerIds')?.checked===true?' · '+target.object_id:'')+' · إزالة العنصر من هندسة النسخة، وليست إخفاءً للعرض. يُعاد فحص الأقفال والصلاحيات في الخادم.'):'العنصر المحدد غير متاح للإزالة هنا؛ اختر عنصرًا مدعومًا من آخر نسخة وبمصدر موثّق. العناصر المكررة أو القوالب المشتركة تُعدّل من مخططها.';
  $('cwObjectConfirmation').hidden=!target||!requiresDraft;
  $('cwObjectRemove').hidden=!target;
  $('cwObjectRemove').disabled=busy||!!pendingJob||!target||(requiresDraft&&!$('cwObjectConfirm').checked);
}
async function removeSelectedObject(){
  const target=objectRemovalTarget();
  if(!target||pendingJob)throw new Error('اختر عنصرًا موثّقًا ومدعومًا من آخر نسخة قبل إزالته.');
  const confirm=state.object_actions.requires_new_draft===true;
  if(confirm&&!$('cwObjectConfirm').checked)throw new Error('أكد إزالة العنصر وإنشاء مسودة جديدة؛ الاعتماد السابق يبقى محفوظًا.');
  const data=await api({action:'remove_object',expected_head:state.head,room_ref:[target.template,target.room_id],object_id:target.object_id,confirm_new_draft:confirm},true);
  await renderState(data);step(3);
  const comparisonNote=data.revision_comparison_unavailable?.reason==='OPTION_TYPOLOGY_UNKNOWN'?' مقارنة مؤشرات البدائل غير متاحة لأن نوع المبنى غير محدد؛ فرق حذف العنصر محفوظ.':'';
  status('أُزيل العنصر وحُفظت مسودة جديدة تحتاج المراجعة والاعتماد. النسخة المعتمدة السابقة محفوظة؛ لم يُستدعَ مزود ذكاء اصطناعي.'+comparisonNote);
}
// Not proved to match his whole description, or changed since it was (acs_designer_workspace.approval_verdict): he may approve it, with his own acknowledgement.
const unproved=(data=state)=>['brief_review','brief_changed'].includes(data?.authority?.grader?.why);
// One plain line naming what blocks approval, with a deterministic fix when one exists.
function approvalBlocker(){
  if(!packet||!state)return {text:''};
  if(pendingJob)return {text:'انتظر انتهاء المهمة الحالية قبل الاعتماد.'};
  if(!headRevisionSelected())return {text:'هذه نسخة سابقة للقراءة فقط. الاعتماد يكون لآخر نسخة؛ استعد هذه النسخة كمسودة جديدة إن أردت اعتمادها.'};
  const grader=state.authority?.grader;
  if(state.authority?.can_approve_concept===true&&grader)return {text:'الفحوصات التخطيطية جاهزة، لكن '+(unproved()?'مطابقة وصفك كاملًا لم تثبت':'المراجع الآلي المستقل '+(grader.verdict==='rejected'?'رفض هذا التصميم':'لم يكمل التحقق من هذا التصميم'))+'. اقرأ السبب أدناه، ولا يُعتمد إلا بإقرارك.'+(differences?.missing()?' '+READ_FIRST:'')};
  if(state.authority?.can_approve_concept===true)return {text:differences?.missing()?READ_FIRST:state.authority.source_transcription===true?TRANSCRIPTION.ready:'الفحوصات التخطيطية جاهزة للمراجعة والاعتماد المبدئي.'};
  const findings=(Array.isArray(state.review_findings)?state.review_findings:packet.review?.issues||[]).filter(issue=>issue.severity!=='advisory'&&issue.asked!==true);
  const line=findingsLine(findings,autoRoofFinding,issueNames);if(line)return line;
  const scope=['rectangular_geometry','program','topology','vertical_circulation'].find(key=>packet.review?.scopes?.[key]!=='PASS');
  return {text:scope?'يمنع الاعتماد: لم يكتمل فحص '+scopeNames[scope]+'. حدّث المشروع، وإن بقي اطلب المعالجة في المحادثة.':'يمنع الاعتماد: لم تكتمل الفحوصات بعد. حدّث المشروع ثم حاول مجددًا.'};
}
// Owner journey J3-2: an approved version offered «اعتماد المخطط» again with an
// unticked box. The version on screen that is approved says so, with its date.
// Review 24: an approved version that is not the latest one says so, and that it is read
// only, with the newer version's number; the latest keeps its line as before.
function approvedNote(row,head=true){
  const at=row?.approved_at?new Date(row.approved_at):null;let date='';
  if(at&&!Number.isNaN(at.getTime()))try{date=at.toLocaleDateString('ar-u-nu-latn',{day:'numeric',month:'long',year:'numeric'});}catch(e){date=at.toISOString().slice(0,10);}
  const approved='هذه النسخة معتمدة'+(date?' بتاريخ '+date:'');
  if(head)return approved+'، اعتمادًا تخطيطيًا فقط. أي تعديل عليها يُنشئ مسودة جديدة تُعتمد وحدها.';
  const history=Array.isArray(state?.history)?state.history:[],index=history.indexOf(row);
  const later=r=>Number.isInteger(r.version)&&Number.isInteger(row.version)?r.version>row.version:history.indexOf(r)>index;
  const named=r=>Number.isInteger(r?.version)?' (النسخة '+r.version+')':'';
  const newer=history.filter(r=>r!==row&&r.state==='APPROVED'&&later(r)).pop();
  return approved+(newer?'، لكنها ليست أحدث نسخة معتمدة'+(named(newer)?' (أحدثها النسخة '+newer.version+')':'')
    :'، وبعدها مسودة أحدث'+named(history.find(r=>r.revision_id===state?.head))+' لم تُعتمد')
    +'. هذه نسخة سابقة للقراءة فقط؛ استعدها كمسودة جديدة إن أردت العمل عليها.';
}
// Final audit FA-6/FV-3: a project whose latest version is a draft opened step ٤ on that
// draft, every button locked behind «اعتمد المخطط أولًا», while the approved version's
// model and files sat one select away in step ٣. Step ٤ names the approved version and
// opens it with one press; that version on screen says a newer draft exists.
function approvedOffer(){
  const history=Array.isArray(state?.history)?state.history:[];
  const name=r=>Number.isInteger(r?.version)?' '+r.version:'';
  const loaded=loadedRevisionSelected()?history.find(r=>r.revision_id===state.revision_id):null;
  const approved=history.filter(r=>r.state==='APPROVED');
  const latest=approved.find(r=>r.revision_id===state?.baseline)||approved[approved.length-1]||null;
  if(!loaded)return {note:packet?'اعتمد المخطط أولًا لتنزيل الملفات.':'صف مشروعك وراجع المخطط أولًا.'};
  if(loaded.state==='APPROVED'){
    const head=history.find(r=>r.revision_id===state.head);
    const newer=head&&head!==loaded&&head.state!=='APPROVED'?' بعدها مسودة أحدث'+(name(head)&&' (النسخة'+name(head)+')')+' لم تُعتمد بعد؛ ملفاتها بعد اعتمادها.':'';
    // The badge above the steps already says «معتمدة تخطيطيًا»; this line says what to do (owner 2026-12-10).
    return {note:'اعرض مجسّم النسخة'+name(loaded)+' وأدواته، أو نزّل ملفاتها.'+newer};
  }
  const view=$('cwViewer')?.dataset,preview=view?.revision===state?.revision_id&&view?.designerModel;
  if(preview==='shown'||preview==='failed')return {row:latest,note:(preview==='shown'?'مجسّم المصمم معروض أدناه للعرض والتجوّل. ':'أعد محاولة عرض مجسّم المصمم أدناه دون اعتماد. ')+'مجسّم ACS لهذه المسودة'+(name(loaded)&&' (النسخة'+name(loaded)+')')+' وملفاتها يُتاحان بعد اعتمادها'+
    (latest?'، والنسخة'+name(latest)+' المعتمدة جاهزة بمجسّمها وملفاتها.':'.'),button:latest?'افتح النسخة'+name(latest)+' المعتمدة':''};
  if(!latest)return {note:'اعتمد المخطط أولًا لتنزيل الملفات.'};
  return {row:latest,note:'النسخة'+name(loaded)+' المعروضة مسودة لم تُعتمد بعد، فملفاتها مقفلة. النسخة'+name(latest)+' المعتمدة محفوظة وجاهزة: افتحها لعرض مجسّمها وتنزيل ملفاتها'+(loaded.revision_id===state.head?'، أو اعتمد المسودة أولًا.':'.'),
    button:'افتح النسخة'+name(latest)+' المعتمدة'};
}
function graderVerdict(){
  const g=state?.authority?.grader;
  if(!g||!['rejected','unfinished'].includes(g.verdict))return null;
  return {verdict:g.verdict,reasons:(Array.isArray(g.reasons)?g.reasons:[]).filter(r=>typeof r==='string'&&r.length<=600).slice(0,6)};
}
// The owner's consent to an approved version helping design for others (owner 2026-12-10, «أ»).
// Made when the page mounts, like the plan upload and the plot rules.
let consent=null;
// What was read in his words and is not in the plan, asked once in the approval card (ui/approval-differences.mjs).
let differences=null;
function syncApproval() {
  if(!root)return;
  const loaded=loadedRevisionSelected(),head=headRevisionSelected();
  const approvedRow=loaded?state?.history?.find(v=>v.revision_id===state.revision_id&&v.state==='APPROVED'):null;
  const blocker=approvedRow?{text:approvedNote(approvedRow,head)}:approvalBlocker();
  $('cwApprovalNote').textContent=blocker.text;
  $('cwApproveTitle').textContent=approvedRow?(head?'النسخة المعتمدة':'نسخة معتمدة سابقة'):'اعتماد المخطط';
  $('cwApproveConfirmRow').hidden=$('cwApprove').hidden=!!approvedRow;
  const approveText=$('cwApproveConfirm').nextSibling;if(approveText)approveText.textContent=state?.authority?.source_transcription===true?TRANSCRIPTION.confirm:TRANSCRIPTION.concept;
  const roofFix=$('cwApprovalFix');
  if(roofFix){roofFix.hidden=blocker.fix!=='roof'||$('cwRoof')?.dataset.enabled!=='true'||$('cwRoof')?.dataset.userAuthored==='true';roofFix.disabled=busy||!!pendingJob||!head;}
  // Review 2026-12-01 (#2): a design the independent grader rejected or did not finish
  // is approved only with the owner's own acknowledgement (the server checks it too).
  const grader=!approvedRow&&head?graderVerdict():null,ackRow=$('cwGraderAckRow');
  ackRow.hidden=!grader;
  if(grader){
    const rejected=grader.verdict==='rejected';
    $('cwGraderWhy').textContent=unproved()?'لم تثبت مطابقة هذه النسخة لوصفك كاملًا:':rejected?'رفض المراجع الآلي المستقل هذا التصميم:':'لم يكمل المراجع الآلي المستقل التحقق من هذا التصميم:';
    $('cwGraderReasons').replaceChildren();for(const reason of grader.reasons)el('li',reason,$('cwGraderReasons'));
    $('cwGraderAckText').textContent=rejected?'أعتمد رغم رفض المراجع الآلي':'لم يكتمل التحقق الآلي';
  }
  const unread=head&&!approvedRow?differences?.missing()||0:0;differences?.sync(unread);
  $('cwApprove').disabled=busy||!!pendingJob||!head||!!approvedRow||state?.authority?.can_approve_concept!==true||!$('cwApproveConfirm').checked||(!!grader&&!$('cwGraderAck').checked)||unread>0;
  const approved=!!approvedRow;
  // document: the studio's panel holds the downloads while it is open (ui/member-studio-panel.mjs)
  (root.ownerDocument||root).querySelectorAll('[data-format]:not([data-format=review]),#cwShow3D').forEach(b=>{b.disabled=busy||!approved&&!(b.id==='cwShow3D'&&loaded&&ownDraft(state));});
  (root.ownerDocument||root).querySelector('[data-format=review]').disabled=busy||!loaded||!packet;
  $('cwChatSubmit').disabled=busy||!!pendingJob||!head;
  const chatHint=$('cwChatHint');
  if(chatHint){chatHint.textContent=pendingJob?'التعديل بالمحادثة متاح بعد انتهاء المهمة الحالية.':loaded&&!head?'التعديل بالمحادثة يكون على آخر نسخة فقط، حتى لا يضيع ما بعدها. اختر آخر نسخة، أو استعد هذه النسخة كمسودة جديدة ثم عدّلها.':'';chatHint.hidden=!chatHint.textContent;}
  $('cwRestore').disabled=busy||!!pendingJob||!loaded||head;
  $('cwCompare').disabled=busy||!loaded||!packet||!$('cwCompareRevision').value||$('cwCompareRevision').value===state?.revision_id;
  $('cwResumeReview').hidden=!packet||approved;
  const offer=approvedOffer(),openApproved=$('cwOpenApproved');
  $('cwExportNote').textContent=offer.note;
  if(openApproved){openApproved.hidden=!offer.row;openApproved.textContent=offer.button||'';openApproved.dataset.revision=offer.row?.revision_id||'';openApproved.disabled=busy||!offer.row;}
  const roomLocked=!!selected&&packet?.locks.rooms.some(r=>r[0]===selected.source.template&&r[1]===selected.source.room_id);
  $('cwSaveGeometry').disabled=busy||!!pendingJob||!selected||!head||roomLocked;
  $('cwLock').disabled=busy||!!pendingJob||!selected||!head;
  if($('cwRoof'))$('cwRoof').disabled=busy||!!pendingJob||!head||!packet||$('cwRoof').dataset.userAuthored==='true';
  syncObjectSelection();
  consent?.sync();
  planUpload?.sync();
  memberStudio.sync();
}
// QA 2026-12-08 (FE-7): a command's answer (a resize, a lock, an approval, a restore)
// carries the version and its review packet but not what the state read adds to
// it (acs_workspace_service.view): the doors and dock lines, the clear room sizes,
// the findings and assumptions. The plan was redrawn on axis sizes and without its
// dock doors until a reload. The state of that same version fills what the answer
// leaves out; what the answer carries (its comparison, its edit notes) stays.
const VIEW_KEYS=['edit_preview','brief','openings','planning_assumptions','requirements','review_findings','plot_rules','plan_source','room_sizes','plot_input','brief_program','not_done','type_scope','repairs','assumptions_other_language','differences','accepted_differences'];
let designerScope=null;
function currentDesignerScope(){
  const user=window.ACS?.authSession?.user?.id;
  return user&&projectId&&window.ACS.projectId===projectId?user+'|'+projectId:null;
}
function invalidateTrialBalance(){
  if(!state||!Object.hasOwn(state,'designer_remaining'))return;
  state=resetTrialBalance(state);
  dropSharedState();typePick?.update(state);
}
// The account's designs left, asked again: after a design that failed, and before a new one is
// confirmed when none was left at the last answer.
async function freshTrialBalance(){
  const project=projectId;if(!trialLimit(state)||!Object.hasOwn(state,'designer_remaining'))return;
  try{const next=await api({action:'state'});if(project===projectId&&state){state=takeTrialBalance(state,next);typePick?.update(state);}}catch(e){}
}
async function withView(data){
  if(!data?.revision_id||!data.review_packet||Object.hasOwn(data,'openings'))return data;
  let view;
  try{view=await api({action:'state',revision_id:data.revision_id});}catch(e){return data;}
  if(!view||view.revision_id!==data.revision_id)return data;
  const out={...data};
  for(const key of VIEW_KEYS)if(!Object.hasOwn(out,key)&&Object.hasOwn(view,key))out[key]=view[key];
  fillDesignerFields(out,view);
  return out;
}
async function renderState(data, {keepStep=false}={}) {
  if($('cwCompleteOpenings'))$('cwCompleteOpenings').hidden=true;
  const epoch=++revisionEpoch;
  // QA 2026-11-29: a saved room resize sent the plan back to «الدور الأرضي». The
  // floor on screen stays on screen when the new version has it.
  const keptLevel=packet?.projections?.[Number($('cwLevel')?.value)||0]?.level_index;
  clearViewer(); // Never show geometry belonging to the previous selection.
  data=await withView(data);
  if(epoch!==revisionEpoch)return;
  const parsed=data.review_packet?await parseReviewFile(JSON.stringify(data.review_packet)):null;
  if(epoch!==revisionEpoch)return;
  // A command's answer (approve, lock, a resize) carries no account flags: they stay
  // as the last state read said, so the designer card does not leave and come back.
  const scope=currentDesignerScope();
  if(scope&&scope===designerScope&&state)fillDesignerFields(data,state);
  designerScope=scope;
  state=data;packet=parsed;selected=null;syncProjectOption();examples.sync();
  // The workspace state carries the last failed job; any other answer that moved
  // the head (an edit, an approval) is a newer revision, so the failure is past.
  if(Object.hasOwn(data,'last_failed_job'))renderLastFailure(data.last_failed_job);
  else if(lastFailure&&(data.head??null)!==(lastFailure.reference_revision_id??null))renderLastFailure(null);
  if($('cwDesigner'))$('cwDesigner').hidden=data.designer_enabled!==true;
  designerFirst(data.designer_enabled===true);briefEditor?.setDesigner(data.designer_enabled===true);
  syncDesignerHint();typePick?.update(data);
  renderDesignFiles(data).catch(()=>{});
  renderVersions(data);
  $('cwRevision').value=data.revision_id||'';compactChosen($('cwRevision'));
  const position=(data.history||[]).findIndex(v=>v.revision_id===data.revision_id);
  const reference=data.history?.[Math.max(0,position-1)];
  $('cwCompareRevision').value=(reference?.revision_id!==data.revision_id?reference:data.history?.find(v=>v.revision_id!==data.revision_id))?.revision_id||'';
  // The measured comparison needs the building type recorded in the version.
  const comparable=!!packet&&packet.scorecard?.typology!=='unknown';
  $('cwCompareControls').hidden=(data.history||[]).length<2||!comparable;
  $('cwCompareUnavailable').hidden=(data.history||[]).length<2||comparable;
  $('cwComparison').hidden=true;
  $('cwVersionBadge').hidden=!data.revision_id;
  $('cwVersionBadge').textContent=data.revision_id?'النسخة '+packet.revision.version+' · '+(data.history.find(v=>v.revision_id===data.revision_id)?.state==='APPROVED'?'معتمدة تخطيطيًا':'مسودة'):'لا يوجد مخطط بعد';
  $('cwReviewEmpty').hidden=!!packet;$('cwReviewContent').hidden=!packet;
  // Launch test 2026-12-06 (L3-15): a designer version had two sets of files, step ٣'s
  // «plans.pdf» (A3, with site plan and sections) and these, and nothing said which
  // one counts. These are drawn from the approved version itself: they are the reference.
  // (.cw-in-steps: a step's number, not said in the studio, where the parts stand in its panel.)
  $('cwDownloadsRef').textContent=REFERENCE_SET+(designJobOf(data)?' '+DESIGNER_SET[0]:'');
  if(designJobOf(data)){el('span',DESIGNER_SET[1],$('cwDownloadsRef'),'cw-in-steps');$('cwDownloadsRef').append(DESIGNER_SET[2]);}
  $('cwApproveConfirm').checked=false;$('cwGraderAck').checked=false;$('cwShareRef').checked=false;
  $('cwEditApprovalConfirm').checked=false;$('cwEditApprovalNotice').classList.remove('cw-asked');
  $('cwEditApprovalNotice').hidden=!data.history?.some(v=>v.revision_id===data.revision_id&&v.state==='APPROVED');
  $('cwAssumptionsCard').hidden=!fillAssumptions($('cwAssumptions'),data,ownerText);
  fillNotDone($('cwNotDone'),$('cwNotDoneLead'),$('cwNotDoneList'),data.not_done,unproved(data)?pendingLead:NOT_DONE_LEAD);
  fillRecord($('cwNotDone'),data,row=>run(()=>acceptRepair(row)));
  planUpload?.review(data);
  const details=contextDefaultsText(data.object_actions,packet?.revision);
  if(details){el('li',details,$('cwAssumptions'));$('cwAssumptionsCard').hidden=false;}
  if(packet){
    $('cwLevel').replaceChildren();packet.projections.forEach((p,i)=>{const o=el('option',levelLabel(p),$('cwLevel'));o.value=String(i);});
    const kept=packet.projections.findIndex(p=>p.level_index===keptLevel);
    if(kept>0){$('cwLevel').value=String(kept);planUpload?.review(data,keptLevel);}
    {const pick=$('cwExportLevel');pick.replaceChildren();packet.projections.forEach((p,i)=>{const o=el('option',levelLabel(p),pick);o.value=String(i);});pick.value=$('cwLevel').value;$('cwExportLevelPick').hidden=packet.projections.length<2;}
    {const roof=$('cwRoof');if(roof){const roofs=packet.projections.filter(isRoofProjection),has=roofs.length>0,userAuthored=roofs.some(p=>p.level_auto!==true);roof.dataset.enabled=String(has);roof.dataset.userAuthored=String(userAuthored);roof.textContent=userAuthored?'سطح من النموذج · يُعدّل من مخططه':has?'إزالة السطح الافتراضي':'إضافة سطح افتراضي';}}
    for(const projection of packet.projections.filter(isRoofProjection)){
      for(const gap of projection.roof_disclosure?.parapet_gaps||[]){
        el('li','حاجز السطح غير مكتمل عند '+(engineerIds()?gap.room_id+' · الحافة '+gap.edge:roomName(null,gap.room_id)+(WALL_NAMES[gap.edge]?' · الضلع '+WALL_NAMES[gap.edge]:''))+' · طول مفتوح '+value(gap.open_length_m)+' م. هذه الفتحة لم تُملأ بافتراض هندسي.', $('cwAssumptions'));$('cwAssumptionsCard').hidden=false;
      }
    }
    draw();table($('cwMetrics'),metricRows(packet));
    const checks=Object.entries(packet.review.scopes).map(([k,v])=>[scopeNames[k]||k,{PASS:'اجتاز ضمن نطاق الفحص',FAIL:'يحتاج معالجة',NOT_VERIFIED:'غير متحقق',NOT_APPLICABLE:'لا ينطبق على هذا المشروع'}[v]||v]);
    // محاذاة النوى ووجود عناصر درج أو مصعد لا يثبتان الانتقال الفعلي، حتى في ملف قديم بلا تغطية معلنة.
    const drawn=stairsDrawn(packet);if(drawn)checks.push([STAIR_ROW,stairLinks(packet).map(l=>stairText(l,packet.projections)).join('\n')]);
    const traversal=drawn?STAIR_WALK_DRAWN:'غير متحقق — '+stairWalkReason(packet.review.coverage?.vertical_circulation?.geometry==='MISSING');
    checks.push(['المشي/الانتقال الفعلي بين الأدوار',traversal]);
    table($('cwChecks'),checks);typeScope($('cwTypeScope'),data.type_scope);
    const findings=data.review_findings||packet.review.issues;
    // What the approval card asks is not said here again: its note's presses are made here and stand beside its line there.
    const uploaded=data.authority?.source_transcription===true,waiting=data.revision_id===data.head?(data.differences||[]).length:0;
    const asked=waiting?askedNotes(data.differences,findings,uploaded):data.accepted_differences?.length?findings.filter(f=>f.asked===true):[];
    const notes=[...findings.filter(f=>!asked.includes(f)),...asked],presses=new Map();
    // A short list: severity, a plain title, and the details folded under it.
    let fixCount=0,infoCount=0,offered=false,storesOffered=false,ensuiteOffered=false;
    // FM-7: a title several findings share names each one's room or storey (display only).
    const titleOf=issue=>(issue.asked===true&&issue.code==='REQUIREMENT_MISMATCH'?'لا يطابق ما قرأناه في وصفك':faultTitle(issue,findingMessage)||issueNames[issue.code])||(engineerIds()?issue.code:'ملاحظة تحتاج المراجعة');
    // A size written on an uploaded drawing names its room through its requirement (room_id).
    const requirementOf=issue=>issue.requirement_id?data.requirements?.find(r=>r.id===issue.requirement_id):undefined;
    const placed=placedTitles(findings.map(issue=>({title:titleOf(issue),own:!!faultTitle(issue,findingMessage),place:findingPlace(issue,roomName)||requirementPlace(requirementOf(issue),roomName)})));
    $('cwIssues').replaceChildren();for(const issue of notes){const at=findings.indexOf(issue);
      const requirement=requirementOf(issue);
      const title=titleOf(issue);
      const evidence=issue.requirement_id?(requirement?.evidence||(engineerIds()?issue.requirement_id:'')):'';
      const detail=[evidence,issue.message?findingMessage(issue.message):''].filter(Boolean).join(' — ');
      const text=title+(evidence?' · '+evidence:'')+(issue.message?' — '+findingMessage(issue.message):'');
      // A version whose card asks nothing (an older one) says here what differs from his words.
      const card=asked.includes(issue),info=issue.severity==='advisory'||issue.asked===true;if(!card){if(info)infoCount++;else fixCount++;}
      const li=el('li',null,card?null:$('cwIssues'));li.dataset.severity=info?'info':'fix';
      el('span',issue.asked===true?'فرق عن وصفك':info?'للعلم':'يحتاج إصلاحًا',li,'cw-sev');el('strong',placed[at],li,'cw-issue-title');
      // The automatic roof is rebuilt from the top storey after every edit, so
      // an AI request cannot act on it. Its deterministic fix is offered once,
      // in the approval line below.
      const roof=autoRoofFinding(issue);
      if(roof){li.dataset.roof='true';el('span',' (على السطح الافتراضي)',li,'cw-muted');}
      if(!detail&&roof)continue;
      const more=el('details',null,li,'cw-issue-more');el('summary','التفاصيل',more);if(detail)el('p',detail,more);
      if(roof)continue;
      if(card)presses.set(issue,more);
      // Review #1: a stated plot size or floor count the design misses; the owner may take the design's value.
      if(issue.code==='REQUIREMENT_MISMATCH'&&issue.accept_design_value===true&&requirement){
        // Owner 2026-12-01: a room size not kept is his to approve («مقاس مقترح»), never reduced silently.
        const take=el('button',ROOM_SIZE_ACCEPT[issue.room_size]||'غيّر طلبي إلى ما في التصميم',more);take.type='button';take.dataset.acceptDesign=requirement.id;
        take.addEventListener('click',()=>run(()=>acceptDesignValue(requirement,issue)));
      }
      if(issue.room_size&&!offered){
        offered=true;const grow=el('button','أنشئ نسخة بالمقاسات الصافية المطلوبة',more);grow.type='button';grow.dataset.clearSizes='true';
        grow.addEventListener('click',()=>run(()=>clearSizesVersion()));
      }
      // Launch test round 4 (L4-1): a draft saved with interior floor no room covers gets
      // the free fix a new generation applies (acs_plan_voids), once, on its first void.
      if(issue.code==='PLAN_INTERIOR_VOID'&&issue.severity!=='advisory'&&!storesOffered){
        storesOffered=true;const close=el('button',CLOSE_VOIDS_LABEL,more);close.type='button';close.dataset.closeVoids='true';
        close.addEventListener('click',()=>run(()=>closeVoidsVersion()));
      }
      // Owner 2026-12-08: an en-suite count the draft misses gets the free fix a new
      // generation applies (acs_ensuite_repair), once.
      if(issue.code==='REQUIREMENT_MISMATCH'&&requirement?.metric==='ensuite_bedroom_count'&&issue.severity!=='advisory'&&!ensuiteOffered){
        ensuiteOffered=true;const own=el('button',OWN_BATH_LABEL,more);own.type='button';own.dataset.ensuite='true';
        own.addEventListener('click',()=>run(()=>ensuiteVersion()));
      }
      // FE-1 (2026-12-08): a stair door that opens onto the flights ACS draws gets the free
      // step a new generation applies (acs_residential_generation.land_stair_doors), on every
      // such note; one version moves every door it can.
      if(issue.code==='STAIR_DOOR_ON_FLIGHT'&&issue.severity!=='advisory'){
        const land=el('button',STAIR_DOOR_LABEL,more);land.type='button';land.dataset.stairDoor='true';
        land.addEventListener('click',()=>run(()=>stairDoorVersion()));
      }
      // Review 2026-12-01 (#7): a room without an exterior window, or too narrow, waits for the owner's own decision.
      // Launch test round 4: a void note has a room_ref and no decision; it drew an empty button.
      if(issue.accept_room&&ROOM_ACCEPT[issue.code]===issue.accept_room&&Array.isArray(issue.room_ref)){
        const keep=el('button',issue.accept_room,more);keep.type='button';keep.dataset.acceptRoom=issue.room_ref.join('/');
        keep.addEventListener('click',()=>run(()=>acceptRoomFinding(issue)));
      }
      // 26 Dec 2026: a question only he can answer (is this storey on a street?) carries its answer:
      // one press keeps it, free. So does «no», where the door it is about may go.
      for(const answer of [issue.answer,issue.answer?.no])if(answer?.label){
        const say=el('button',answer.label,more);say.type='button';say.dataset.streetAnswer=answer.question;
        say.addEventListener('click',()=>run(()=>streetAnswerVersion(answer)));
      }
      const fix=el('button','اطلب إصلاحها بالكتابة',more);fix.type='button';
      fix.addEventListener('click',()=>{const match=issue.message?.match(/\[([^/\]]+)\/([^\]]+)\]/);const ref=Array.isArray(issue.room_ref)?issue.room_ref:match?.slice(1);if(ref){const index=packet.projections.findIndex(p=>p.primitives.some(r=>r.source.template===ref[0]&&r.source.room_id===ref[1]));if(index>=0){$('cwLevel').value=String(index);draw();selectRoom(packet.projections[index].primitives.find(r=>r.source.template===ref[0]&&r.source.room_id===ref[1]));}}
        // After what is in the box, as carryNotes writes: it used to take the place of his words and notes.
        const box=$('cwChat'),own=box.value.trim(),ask='عالج الملاحظة التالية مع الحفاظ على المتطلبات المؤكدة والأقفال وعدم حذف الغرف: '+(issue.answer?.change||issue.change||text);
        if(!own.includes(ask))box.value=own?own+'\n'+ask:ask;box.focus();$('cwChatForm').scrollIntoView({block:'center',behavior:scrollMotion()});});
    }
    if(!findings.length)el('li','لا توجد ملاحظات في الفحوصات المنفذة.', $('cwIssues')).dataset.severity='ok';
    $('cwIssuesSummary').textContent=!findings.length?'✓ لا ملاحظات في فحوص ACS التخطيطية.':!fixCount&&!infoCount?NOTHING_TO_FIX+(waiting?' و'+waitingInApproval(waiting):''):[fixCount?(fixCount===1?'ملاحظة واحدة تحتاج إصلاحًا':fixCount===2?'ملاحظتان تحتاجان إصلاحًا':notesCount(fixCount)+' تحتاج إصلاحًا'):'',infoCount?(infoCount===1?'ملاحظة واحدة للعلم':notesCount(infoCount)+' للعلم'):''].filter(Boolean).join(' · ')
      // Final UI/UX audit FU-07: «معتمدة» beside notes to fix read as a contradiction.
      +(fixCount&&data.history?.some(row=>row.revision_id===data.revision_id&&row.state==='APPROVED')?'. اعتمدتَ هذه النسخة تخطيطيًا مع هذه الملاحظات؛ عالجها مع مهندسك قبل التنفيذ، أو اطلب إصلاحها هنا فتُحفظ نسخة جديدة.':'')+(waiting&&fixCount+infoCount?'. و'+waitingInApproval(waiting):'');
    differences?.fill({revisionId:data.revision_id,differences:data.differences,accepted:data.accepted_differences,uploaded,show:data.revision_id===data.head,ready:data.authority?.can_approve_concept===true,
      // Beside a line: what is free, then in writing, then his request changed to what is drawn.
      buttons:row=>[...(row.room_size?[{label:'أنشئ نسخة بالمقاسات الصافية المطلوبة',key:'clearSizes',value:'true',all:true,go:()=>run(()=>clearSizesVersion())}]:[]),
        ...[...presses.get(noteOf(row,asked))?.querySelectorAll('button')||[]].filter(b=>!b.dataset.acceptDesign&&!b.dataset.clearSizes),
        ...(row.accept_design_value===true&&row.requirement_id?[{label:'غيّر طلبي إلى ما في '+(uploaded?'مخططي':'التصميم'),key:'acceptDesign',value:row.requirement_id,go:()=>run(()=>acceptDesignValue({id:row.requirement_id},{message:differenceLine(row,uploaded)}))}]:[])]});
    evidenceText('cwRequirementEvidence',requirementsText(data.requirements||packet.requirements,data.brief));
    evidenceText('cwDiff',data.semantic_diff?diffText(data.semantic_diff):'اختر نسخة مرجعية للمقارنة.');
  }
  editCard();
  syncAssumptions();
  syncApproval();if(!keepStep)step(packet?3:1);else syncStepsDone();
  consent?.load(data.revision_id);
}
// Review 2026-11-30 (#1): the owner explicitly changes one stated plot size or floor
// count to the design's; a new version of the same design records his decision.
async function acceptDesignValue(requirement,issue){
  if(pendingJob||!headRevisionSelected())throw new Error('غيّر طلبك على آخر نسخة، بعد انتهاء المهمة الحالية.');
  const why=issue?.message?findingMessage(issue.message)+' ':'';
  if(!await confirmPaid(why+'سيصبح طلبك ما في التصميم، وتُحفظ نسخة جديدة بالتصميم نفسه فيها قرارك. لا يُستدعى الذكاء الاصطناعي، فهو بلا تكلفة.','غيّر طلبي','تغيير طلبك إلى ما في التصميم؟')){status('لم يتغيّر طلبك.');return;}
  const data=await api({action:'accept_design_value',expected_head:state.head,requirement_id:requirement.id,confirmed:true});
  await refresh(data.head,true);
  status('تغيّر طلبك إلى ما في التصميم وحُفظت نسخة جديدة. لم يُستدعَ مزود ذكاء اصطناعي.');
}
// FB-35: his yes to a repair held for him: what he stated, or his own drawing (repair-record.mjs).
async function acceptRepair(row){
  if(pendingJob||!headRevisionSelected())throw new Error(REPAIR_STALE);
  if(!await confirmPaid([row.text,row.why,REPAIR_ASK].filter(Boolean).join(' '),'أوافق','الموافقة على التصحيح؟')){status(REPAIR_KEPT);return;}
  const data=await api({action:'accept_repair',expected_head:state.head,repair_id:row.id,confirmed:true});
  await refresh(data.head,true);status(REPAIR_DONE);
}
// The decision the owner takes per room (acs_residential_access.ACCEPT_AR).
const ROOM_ACCEPT={ROOM_NO_EXTERIOR_WINDOW:'أقبل غرفة بلا نافذة',ROOM_TOO_NARROW:'أقبل غرفة ضيقة'};
// Owner 2026-12-01: a version grown to the room sizes he stated, as clear sizes, where
// they fit; what does not fit is proposed for his approval. No AI call, no credit.
async function clearSizesVersion(){
  if(pendingJob||!headRevisionSelected())throw new Error('أنشئ النسخة من آخر نسخة، بعد انتهاء المهمة الحالية.');
  if(!await confirmPaid('تُحفظ نسخة جديدة تكبر فيها الغرف التي ذكرت مقاساتها إلى مقاسها الصافي بين أوجه الجدران حيث يتسع المبنى داخل الارتدادات، وما لا يتسع يظهر مقاسًا مقترحًا ينتظر موافقتك. النسخة الحالية تبقى كما هي. لا يُستدعى الذكاء الاصطناعي، فهو بلا تكلفة.','أنشئ النسخة','نسخة بالمقاسات الصافية؟')){status('لم تُنشأ نسخة.');return;}
  const data=await api({action:'clear_sizes_version',expected_head:state.head,confirmed:true});
  await refresh(data.head,true);
  status('حُفظت نسخة بالمقاسات الصافية المطلوبة'+(data.edit_notes?.length?': '+data.edit_notes.join(' '):'.')+' لم يُستدعَ مزود ذكاء اصطناعي.');
}
// Launch test round 4 (L4-1): each interior void no room covers joins a neighbour whose
// size the owner did not state, or becomes a store («مخزن المطبخ» beside a kitchen), in a
// new version that is checked again. No AI call, no credit; no stated size changes.
// Live 2026-12-07: a void a window or door opens onto is named «منور», open to the sky,
// never a store (acs_plan_voids), so those windows and doors stay open.
export const CLOSE_VOIDS_LABEL='حوّل الفراغات إلى مخازن';
// What a free edit saved: its notes, and what it adds to the review (a stop, or a difference to read).
function sayEdit(data,before,saved='حُفظت نسخة جديدة',tail=' لم يُستدعَ مزود ذكاء اصطناعي.'){
  const said=editSaved(saved,data,before,state,findingMessage);status(said.text+tail,said.stops);
}
async function closeVoidsVersion(){
  if(pendingJob||!headRevisionSelected())throw new Error('حوّل الفراغات على آخر نسخة، بعد انتهاء المهمة الحالية.');
  if(!await confirmPaid('تُحفظ نسخة جديدة يُضم فيها كل فراغ داخلي لا تغطيه غرفة إلى غرفة مجاورة لم تذكر مقاسها، أو يصبح مخزنًا صغيرًا بباب («مخزن المطبخ» بجوار المطبخ). الفراغ الذي تطل عليه نافذة أو يفتح عليه باب يُسمّى «منورًا» مفتوحًا للسماء ولا يُسد. لا يتغير مقاس أي غرفة ذكرته، والنسخة الحالية تبقى كما هي، وتُفحص النسخة الجديدة من جديد. لا يُستدعى الذكاء الاصطناعي، فهو بلا تكلفة.',CLOSE_VOIDS_LABEL,CLOSE_VOIDS_LABEL+'؟')){status('لم تُنشأ نسخة.');return;}
  const data=await api({action:'close_voids',expected_head:state.head});
  const before=state;await refresh(data.head,true);
  if(data.edit_warnings?.length||state.differences?.length)sayEdit(data,before);
  else status('حُفظت نسخة جديدة'+(data.edit_notes?.length?': '+data.edit_notes.join(' '):'.')+' لم يُستدعَ مزود ذكاء اصطناعي.');
}
async function acceptRoomFinding(issue){
  if(pendingJob||!headRevisionSelected())throw new Error('اقبل الغرفة على آخر نسخة، بعد انتهاء المهمة الحالية.');
  const why=issue?.message?findingMessage(issue.message)+' ':'';
  if(!await confirmPaid(why+'ستبقى هذه الغرفة كما هي في التصميم، ويُحفظ قرارك «'+issue.accept_room+'» في نسخة جديدة بالتصميم نفسه. لا يُستدعى الذكاء الاصطناعي، فهو بلا تكلفة.',issue.accept_room,issue.accept_room+'؟')){status('لم يتغيّر شيء.');return;}
  const data=await api({action:'accept_room_finding',expected_head:state.head,room_ref:issue.room_ref,code:issue.code,confirmed:true});
  await refresh(data.head,true);
  status('حُفظ قرارك «'+issue.accept_room+'» في نسخة جديدة. لم يُستدعَ مزود ذكاء اصطناعي.');
}
// His answer to a question of the review («نعم، الدور الأول على شارع»): a new version of the same
// plan in which only the answer is kept, or the door taken away («لا»), checked again. No AI call, no credit.
async function streetAnswerVersion(answer){
  if(pendingJob||!headRevisionSelected())throw new Error('أجب عن السؤال على آخر نسخة، بعد انتهاء المهمة الحالية.');
  if(!await confirmPaid('جوابك: «'+answer.label+'». تُحفظ نسخة جديدة بالتصميم نفسه '+(answer.removes?'بعد '+answer.removes+'، فلا يتغير فراغ ولا مقاس':'يُسجَّل فيها جوابك وحده في أسماء الأدوار، فلا يتغير فراغ ولا باب ولا مقاس')+'. النسخة الحالية تبقى كما هي، وتُفحص النسخة الجديدة من جديد. لا يُستدعى الذكاء الاصطناعي، فهو بلا تكلفة.','احفظ جوابي','حفظ جوابك؟')){status('لم يُحفظ جوابك، ولم يتغيّر شيء.');return false;}
  const data=await api({action:'street_answer',expected_head:state.head,question:answer.question,level_index:answer.level_index});
  const before=state;await refresh(data.head,true);
  if(data.edit_warnings?.length||state.differences?.length)sayEdit(data,before);
  else status('حُفظت نسخة جديدة'+(data.edit_notes?.length?': '+data.edit_notes.join(' '):'.')+' لم يُستدعَ مزود ذكاء اصطناعي.');
  return true;
}
// FE-1 (2026-12-08): a stair door that opens onto the flights slides along its own wall onto
// the floor landing, with the door of the room across, in a new version that is checked
// again; a move that would add a note is not made. No AI call, no credit.
export const STAIR_DOOR_LABEL='انقل باب الدرج إلى البسطة';
async function stairDoorVersion(){
  if(pendingJob||!headRevisionSelected())throw new Error('عدّل آخر نسخة، بعد انتهاء المهمة الحالية.');
  if(!await confirmPaid('تُحفظ نسخة جديدة ينتقل فيها باب الدرج الذي يفتح على درجات القلبة على جداره نفسه إلى بسطة الدور، ومعه باب الغرفة المقابلة له. لا يتغير مقاس أي غرفة ولا غرفة مقفلة، والنسخة الحالية تبقى كما هي، وتُفحص النسخة الجديدة من جديد. لا يُستدعى الذكاء الاصطناعي، فهو بلا تكلفة.',STAIR_DOOR_LABEL,STAIR_DOOR_LABEL+'؟')){status('لم تُنشأ نسخة.');return;}
  const data=await api({action:'stair_door_version',expected_head:state.head});
  const before=state;await refresh(data.head,true);
  if(data.edit_warnings?.length||state.differences?.length)sayEdit(data,before);
  else status('حُفظت نسخة جديدة'+(data.edit_notes?.length?': '+data.edit_notes.join(' '):'.')+' لم يُستدعَ مزود ذكاء اصطناعي.');
}
// Owner 2026-12-08: a bedroom facing a bathroom across the end of a corridor gets it as
// its own in a new version that is checked again: the bathroom grows over the corridor's
// end to the bedroom's wall and opens from the bedroom. No AI call, no credit.
export const OWN_BATH_LABEL='اجعل للغرفة حمامًا خاصًّا';
async function ensuiteVersion(){
  if(pendingJob||!headRevisionSelected())throw new Error('عدّل آخر نسخة، بعد انتهاء المهمة الحالية.');
  if(!await confirmPaid('تُحفظ نسخة جديدة يصبح فيها الحمام المقابل لغرفة النوم عبر نهاية الممر خاصًّا بها: يمتد الحمام فوق نهاية الممر حتى جدار الغرفة ويُفتح بابه من الغرفة، وينتقل باب الغرفة إلى ما بقي من الممر. لا يتغير مقاس غرفة ذكرته ولا غرفة مقفلة، والنسخة الحالية تبقى كما هي، وتُفحص النسخة الجديدة من جديد. لا يُستدعى الذكاء الاصطناعي، فهو بلا تكلفة.',OWN_BATH_LABEL,OWN_BATH_LABEL+'؟')){status('لم تُنشأ نسخة.');return;}
  const data=await api({action:'ensuite_version',expected_head:state.head});
  const before=state;await refresh(data.head,true);
  if(data.edit_warnings?.length||state.differences?.length)sayEdit(data,before);
  else status('حُفظت نسخة جديدة'+(data.edit_notes?.length?': '+data.edit_notes.join(' '):'.')+' لم يُستدعَ مزود ذكاء اصطناعي.');
}
function syncAssumptions(){syncMore($('cwAssumptionsCard'),$('cwAssumptionsMore'),$('cwAssumptions'));}
// Live QA 2026-11-30 (N-8): the requirement rows and the version diff reached a homeowner
// as raw JSON (site_width_m, source_id …). The JSON is the engineer view's; the owner
// reads each requirement by its Arabic name, its value and the words it came from.
function requirementsText(rows,brief=''){
  if(engineerIds())return JSON.stringify(rows,null,2);
  const list=Array.isArray(rows)?rows.filter(r=>r&&typeof r==='object'):[];
  if(!list.length)return 'لا توجد متطلبات محفوظة لهذه النسخة.';
  return list.map(r=>{
    // A number read from the brief (acs_brief_check) carries its own Arabic label and value.
    const own=k=>typeof r[k]==='string'&&r[k].length<=200&&hasArabic(r[k])?r[k]:'';
    const label=own('label')||requirementLabel(r),named=hasArabic(String(label))?label:'متطلب آخر';
    const unit=/\(م²?\)/.test(named)?'':/_m2$/.test(r.metric||'')?' م²':/_m$/.test(r.metric||'')?' م':'';
    const shown=own('shown')||(r.expected==null||r.expected===''?'غير محدد':value(r.expected)+unit);
    return '• '+named+': '+shown+(r.confirmed===false?' (غير مؤكد)':'')+requirementSource(r,brief);
  }).join('\n');
}
// Live QA 2026-11-30 (A4-4): a designer's requirement showed its source as
// «site_width_m: 40.0». The source is the owner's own words: the requirement's
// evidence when it is words, else the clause of the brief that states its number
// (in Western or Arabic-Indic digits), else who set it; never a metric key.
const CLAUSE_WORDS={site_width_m:/أرض|موقع|قطعة|واجهة|عرض/,site_depth_m:/أرض|موقع|قطعة|عمق/,stated_plot_area_m2:/أرض|موقع|قطعة|مساحة/,
  level_count:/دور|أدوار|طابق|طوابق/};
const westernDigits=text=>String(text).replace(/[٠-٩]/g,d=>'٠١٢٣٤٥٦٧٨٩'.indexOf(d)).replace(/[۰-۹]/g,d=>'۰۱۲۳۴۵۶۷۸۹'.indexOf(d)).replace(/٫/g,'.').replace(/٬/g,',');
function briefClause(r,brief){
  const words=CLAUSE_WORDS[r?.metric],want=Number(r?.expected);
  if(!words||!Number.isFinite(want)||typeof brief!=='string')return '';
  for(const clause of brief.split(/[،؛\n]|\.(?=\s|$)/)){
    const plain=westernDigits(clause);
    const numbers=[...plain.matchAll(/(?<![\d.+\-−])\d+(?:\.\d+)?(?![\d.]|\s*°)/g)].map(m=>Number(m[0]));
    if(words.test(clause)&&numbers.some(n=>Math.abs(n-want)<1e-6))return clause.replace(/^[\s\-–•]+/,'').trim().slice(0,160);
  }
  return '';
}
function requirementSource(r,brief){
  const evidence=typeof r.evidence==='string'?r.evidence.trim():'';
  if(evidence&&hasArabic(evidence)&&!/[a-z]_[a-z]/i.test(evidence))return ' — من: «'+evidence.slice(0,160)+'»';
  const clause=briefClause(r,brief);
  if(clause)return ' — من وصفك: «'+clause+'»';
  return /^designer:/.test(String(r.source_id||''))?' — حدّده المصمم من وصفك':'';
}
// Outside the engineer view these boxes are Arabic sentences: right to left in the
// page's own lettering, not a left-to-right fixed-width code box (A4-4).
function evidenceText(id,text){
  const box=$(id);box.textContent=text;
  const plain=!engineerIds();box.classList.toggle('cw-owner-text',plain);box.dir=plain?'rtl':'ltr';
}
// QA 2026-12-08 (FE-12): a resize also redraws the system's automatic roof over the
// storey (acs_roof.carry_auto_roof), so «غرف عُدّلت» counted its roof decks as rooms
// («5» after two resizes and a lock). A change on the automatic roof's template is
// said once, apart from the rooms. The loaded packet decides when it knows the
// template; otherwise the roof's reserved template name (roof, roof_N) does.
function autoRoofTemplate(template){
  if(typeof template!=='string')return false;
  const owner=(packet?.projections||[]).find(p=>p.primitives?.some(r=>r.source?.template===template));
  if(owner)return owner.level_kind==='roof'&&owner.level_auto===true;
  return /^roof(?:_\d+)?$/.test(template);
}
function diffText(diff){
  if(engineerIds())return JSON.stringify(diff,null,2);
  const all=Array.isArray(diff?.changes)?diff.changes:[];
  const changes=all.filter(c=>!autoRoofTemplate(c?.template)),roof=all.length>changes.length?'\nالسطح الافتراضي أُعيد رسمه تبعًا لذلك، ولا يُعدّ ضمن الغرف.':'';
  if(!changes.length)return 'لا فرق في الغرف والعناصر بين النسختين.'+(roof?' تغيّر السطح الافتراضي فقط.':'');
  const rooms=kind=>changes.filter(c=>c.kind==='room'&&c.change===kind).length,other=changes.filter(c=>c.kind!=='room').length;
  return ['تغييرات عن النسخة المرجعية: '+changes.length,'غرف أضيفت: '+rooms('added'),'غرف حُذفت: '+rooms('removed'),
    'غرف عُدّلت أبعادها أو بياناتها: '+rooms('modified'),'تغييرات في الأبواب والنوافذ والعناصر الأخرى: '+other].join('\n')
    +roof+'\nالتفاصيل الكاملة في عرض المهندس («إظهار المعرّفات الهندسية»).';
}
function table(parent,rows) { parent.replaceChildren();for(const row of rows){const tr=el('tr',null,parent);row.forEach((v,i)=>el(i?'td':'th',value(v),tr));} }
function showComparison(data) {
  const comparison=data.comparison, options=comparison.measured.options;
  const reference=options.find(o=>o.option_id==='reference'), target=options.find(o=>o.option_id==='target');
  if(!reference||!target)throw new Error('لم تكتمل بيانات المقارنة.');
  const a=reference.scorecard.metrics,b=target.scorecard.metrics;
  // Live QA 2026-12-02: the room uses were listed raw («electrical, guard…»): each
  // table reads as the metrics table does (Arabic uses, «استخدامات أخرى» otherwise).
  const named=k=>metricNames[k]||(engineerIds()?k:'مؤشر آخر');
  table($('cwComparisonRows'),[...new Set([...Object.keys(a),...Object.keys(b)])].map(k=>[named(k),value(a[k],ROLE_METRIC.test(k)),value(b[k],ROLE_METRIC.test(k)),
    value(target.delta_from_reference.scalar[k]??target.delta_from_reference.mapping[k],ROLE_METRIC.test(k))]));
  $('cwComparisonNote').textContent=comparison.same_program_content?'النسختان تستخدمان برنامج المتطلبات المحفوظ نفسه. القيم غير المقاسة تظهر «غير متحقق».':'برنامج المتطلبات تغيّر بين النسختين؛ اقرأ الفرق في سياقه قبل الاختيار.';
  $('cwComparison').hidden=false;$('cwComparison').scrollIntoView({block:'start',behavior:scrollMotion()});
  evidenceText('cwDiff',diffText(data.semantic_diff));
}
function svg(tag,attrs,parent,text){const e=document.createElementNS('http://www.w3.org/2000/svg',tag);Object.entries(attrs).forEach(([k,v])=>e.setAttribute(k,String(v)));if(text!==undefined)e.textContent=text;parent.append(e);return e;}
// Launch test 2026-12-02 (W-5): the plan's view per floor of a version (zoomed and
// panned by the owner); without one, the plan opens on planFitView.
const planViews=new Map();
const planKey=p=>(p?.revision_id||'')+'|'+p?.level_index;
function planViewOf(p){
  const whole=wholePlotView(p.site),fit=planFitView(p.site,p.primitives.map(item=>item.rect_xz_m));
  return {whole,fit,view:planViews.get(planKey(p))||fit};
}
function draw({keep=false}={}) {
  if(!packet)return;
  const p=packet.projections[Number($('cwLevel').value)||0];$('cwPlan').replaceChildren();$('cwSpaces').replaceChildren();
  const {whole,view}=planViewOf(p);$('cwPlan').setAttribute('viewBox',view.join(' '));
  // One finger pans a zoomed plan; the whole plot leaves the page to scroll.
  const zoomed=view[2]*view[3]<whole[2]*whole[3]*.98;$('cwPlan').style.touchAction=zoomed?'none':'';$('cwPlan').dataset.zoomed=String(zoomed);
  svg('title',{},$('cwPlan'),'مخطط '+levelLabel(p));
  svg('rect',{x:0,y:0,width:p.site.w,height:p.site.d,fill:'#f7f9fb',stroke:'#668194','stroke-width':.06},$('cwPlan'));
  plotRules?.draw(p,state?.plot_rules,(tag,attrs)=>svg(tag,attrs,$('cwPlan')));
  // Label sizes follow the scale of the part in view; a room's name and size stay inside it.
  const extent=Math.max(view[2],view[3]),texts=[];
  const canZoom=extent>PLAN_MIN_VIEW_M*1.05;let hiddenNames=0;
  const outside=p.level_index===0?drawSiteFeatures(p.site,extent,p.primitives.map(item=>item.rect_xz_m),p.site_access,p.industrial):[];
  const deck=roofDeck(p);
  for(const item of p.primitives){
    const [x,z,w,d]=item.rect_xz_m;
    const label=roomLabel(item.label);
    const g=svg('g',{class:'cw-room',role:'button',tabindex:0,'aria-label':label,'aria-pressed':false,'data-room':item.source_id},$('cwPlan'));
    const piece=deck.get(item.label);
    // A piece of the roof deck has no outline of its own: the deck's is drawn once below.
    // A room with bays or chamfers is drawn on its own outline (the sheets' A-AREA path, y up).
    const outline=item.cad_path_xyb_m,shape=state?.room_sizes?.shape?.[item.source.template+'/'+item.source.room_id];
    svg(outline?'path':'rect',{...(outline?{d:svgPath(outline.map(([a,b,c])=>[a,-b,-c]))}:{x,y:z,width:w,height:d}),...(piece?{stroke:'none','data-roof-piece':'true'}:{})},g);
    const clear=clearOf(item);
    let layout=piece&&piece.head!==item?null:roomLabelLayout(label,w,d,{min:extent*.009,max:extent*.026,size:clear?clear.slice(0,2):null}),cx=x+w/2,cy=z+d/2;
    // A name cut short («دورة…») while the plan can still zoom in is not shown: zoomed in, it fits whole (W-5).
    if(canZoom&&layout?.items?.some(line=>line.kind==='name'&&line.text.endsWith('…'))){layout=null;hiddenNames++;g.dataset.nameHidden='true';}
    for(const line of (layout?.items||[]).filter(line=>!piece||line.kind==='name')){
      // The thin halo is proportional to the text, so names stay crisp over lines at any size.
      const attrs={x:cx,y:cy+line.offset,'font-size':line.size,'stroke-width':Math.round(line.size*140)/1000,class:line.kind==='name'?'cw-room-name':'cw-room-size'};
      if(layout.vertical)attrs.transform='rotate(-90 '+cx+' '+cy+')';
      texts.push({text:svg('text',attrs,g,line.text),along:layout.along,size:line.size,offset:line.offset,cy,room:g});
    }
    g.addEventListener('click',()=>selectRoom(item));g.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();selectRoom(item);}});
    if(piece&&piece.head!==item)continue;          // the roof deck is listed once
    const b=el('button',piece?label+' · '+areaText(piece.area)+' م²':label+' · '+(clear?sizeLabel(clear[0],clear[1])+' م · '+areaText(shape?shape.total:clear[2])+' م² صافية':areaText(item.space_rect_area_m2)+' م²'),$('cwSpaces'));b.type='button';b.addEventListener('click',()=>selectRoom(item));
  }
  // Launch test 2026-12-06 (L3-16): the villa's roof showed the first floor's rooms,
  // unnamed, because the deck is drawn in pieces over them (acs_roof). The deck is one
  // outline: each piece's edges less where another piece of it lies against them.
  for(const group of deck.values()){
    const d=deckOutline(group.items.map(item=>item.rect_xz_m)).map(([x1,y1,x2,y2])=>'M'+x1+' '+y1+'L'+x2+' '+y2).join('');
    if(d)svg('path',{d,class:'cw-roof-edge','data-roof-edge':'true'},$('cwPlan'));
  }
  // The layout estimates glyph widths; where the page measures a wider line, the
  // room's whole label shrinks to fit (all reads first, then the writes).
  const scale=new Map();
  for(const line of texts){
    let length=0;try{length=line.text.getComputedTextLength?.()||0;}catch(error){}
    if(length>line.along)scale.set(line.room,Math.min(scale.get(line.room)??1,line.along/length));
  }
  for(const line of texts){
    const ratio=scale.get(line.room);if(!ratio)continue;
    const size=Math.round(line.size*ratio*1000)/1000;
    line.text.setAttribute('font-size',size);line.text.setAttribute('stroke-width',Math.round(size*140)/1000);line.text.setAttribute('y',line.cy+line.offset*ratio);
  }
  // Doors, windows and (launch test W-1) the loading doors of a dock row, wide and
  // purple; an outside emergency exit is named beside its door (C-3).
  let docks=0,exits=0;
  for(const opening of state?.openings||[]){
    if(opening.level_index!==p.level_index||!Array.isArray(opening.line)||opening.line.length!==4||!opening.line.every(Number.isFinite))continue;
    const [x1,y1,x2,y2]=opening.line,dock=opening.kind==='docks';
    svg('line',{x1,y1,x2,y2,stroke:dock?'#6a3d9a':opening.kind==='doors'?'#b75f12':'#117bc0','stroke-width':dock?.34:.14,'data-opening':dock?'dock':opening.kind==='doors'?'door':'window'},$('cwPlan'));
    if(dock)docks++;
    if(opening.kind==='doors'&&opening.exit===true&&(opening.outward===1||opening.outward===-1)){
      const size=Math.max(extent*.012,Math.min(extent*.018,1.2)),at=exitLabelAt(opening.line,opening.outward,size);
      svg('text',{x:at.x,y:at.y,'font-size':size,'stroke-width':Math.round(size*140)/1000,class:'cw-exit-label','data-exit':'true',
        ...(at.vertical?{transform:'rotate(-90 '+at.x+' '+at.y+')'}:{})},$('cwPlan'),EXIT_WORDS);exits++;
    }
  }
  const legend=siteLegend(outside);
  $('cwExtent').textContent='الأبواب بالبرتقالي والنوافذ بالأزرق عند وجودها في النسخة.'
    +(docks?' أبواب التحميل بالبنفسجي العريض.':'')+(exits?' مخارج الطوارئ مكتوبة عند أبوابها.':'')
    +(legend?' '+legend:'')
    +(hiddenNames?' كبّر المخطط لقراءة أسماء الغرف الصغيرة.':'')
    +' الموقع '+lengthText(p.site.w)+' × '+lengthText(p.site.d)+' م · '+(isRoofProjection(p)?'السطح':levelName(p.level_index,[p]));
  journey('preview_shown',{surface:'workspace',project:projectId});   // the first drawing of this load
  if(!keep){$('cwSelection').hidden=true;return;}
  const chosen=selected?.source_id;
  if(chosen)$('cwPlan').querySelectorAll('[data-room]').forEach(n=>n.setAttribute('aria-pressed',String(n.dataset.room===chosen)));
}
// Zoom the plan by `factor` about the plan point `at`; from the buttons, about the
// chosen room (kept in the middle) when one is chosen on this floor, else the view's centre.
function zoomPlan(factor,at=null){
  if(!packet)return;
  const p=packet.projections[Number($('cwLevel').value)||0],{whole,view}=planViewOf(p);
  const room=!at&&selected&&p.primitives.includes(selected)?selected.rect_xz_m:null;
  let next=zoomView(view,factor,room?[room[0]+room[2]/2,room[1]+room[3]/2]:at,whole);
  if(room)next=panView(next,room[0]+room[2]/2-(next[0]+next[2]/2),room[1]+room[3]/2-(next[1]+next[3]/2),whole);
  planViews.set(planKey(p),next);draw({keep:true});
}
function showPlanView(kind){
  if(!packet)return;
  const p=packet.projections[Number($('cwLevel').value)||0],{whole}=planViewOf(p);
  planViews.set(planKey(p),kind==='whole'?whole:planFitView(p.site,p.primitives.map(item=>item.rect_xz_m),{force:true}));draw({keep:true});
}
// The plan point under a client position (the SVG keeps its aspect, centred).
function planPoint(clientX,clientY){
  const plan=$('cwPlan'),box=plan.getBoundingClientRect(),v=plan.viewBox.baseVal,k=Math.min(box.width/v.width,box.height/v.height)||1;
  return [v.x+(clientX-box.left-(box.width-v.width*k)/2)/k,v.y+(clientY-box.top-(box.height-v.height*k)/2)/k];
}
function wirePlanZoom(){
  const plan=$('cwPlan');if(!plan||plan.dataset.zoomWired)return;plan.dataset.zoomWired='true';
  $('cwZoomIn')?.addEventListener('click',()=>zoomPlan(1.6));$('cwZoomOut')?.addEventListener('click',()=>zoomPlan(1/1.6));
  $('cwZoomFit')?.addEventListener('click',()=>showPlanView('fit'));$('cwZoomAll')?.addEventListener('click',()=>showPlanView('whole'));
  // Drag pans a zoomed plan; two fingers (or ctrl + wheel, a trackpad pinch) zoom it.
  const pointers=new Map();let drag=null,moved=false,frame=0;
  const current=()=>{const p=packet.projections[Number($('cwLevel').value)||0];return {p,...planViewOf(p)};};
  plan.addEventListener('pointerdown',e=>{
    if(!packet||plan.dataset.zoomed!=='true'&&e.pointerType!=='touch')return;
    pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});moved=false;
    const {view}=current();drag={view,at:planPoint(e.clientX,e.clientY),pinch:pointers.size===2?[...pointers.values()]:null};
  });
  plan.addEventListener('pointermove',e=>{
    if(!drag||!pointers.has(e.pointerId))return;
    const was=pointers.get(e.pointerId);if(Math.hypot(e.clientX-was.x,e.clientY-was.y)>5)moved=true;
    pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});
    const {p,whole}=current();
    if(drag.pinch&&pointers.size===2){
      const [a,b]=[...pointers.values()],[a0,b0]=drag.pinch,ratio=Math.hypot(a.x-b.x,a.y-b.y)/(Math.hypot(a0.x-b0.x,a0.y-b0.y)||1);
      planViews.set(planKey(p),zoomView(drag.view,ratio,drag.at,whole));
    }else if(plan.dataset.zoomed==='true'&&pointers.size===1){
      const box=plan.getBoundingClientRect(),k=Math.min(box.width/drag.view[2],box.height/drag.view[3])||1,start=drag.start||(drag.start={x:e.clientX,y:e.clientY});
      planViews.set(planKey(p),panView(drag.view,-(e.clientX-start.x)/k,-(e.clientY-start.y)/k,whole));
    }else return;
    plan.setAttribute('viewBox',planViews.get(planKey(p)).join(' '));
  });
  const end=e=>{
    if(!pointers.delete(e.pointerId))return;
    if(drag?.pinch&&!pointers.size){drag=null;draw({keep:true});return;}
    if(!pointers.size)drag=null;
  };
  plan.addEventListener('pointerup',end);plan.addEventListener('pointercancel',end);
  // A drag is not a tap on the room under it.
  plan.addEventListener('click',e=>{if(moved){e.stopPropagation();e.preventDefault();moved=false;}},true);
  plan.addEventListener('wheel',e=>{
    if(!packet||!e.ctrlKey)return;e.preventDefault();
    const at=planPoint(e.clientX,e.clientY),factor=Math.exp(-e.deltaY*.01);
    const {p,whole,view}=current();planViews.set(planKey(p),zoomView(view,factor,at,whole));
    plan.setAttribute('viewBox',planViews.get(planKey(p)).join(' '));
    cancelAnimationFrame(frame);frame=requestAnimationFrame(()=>draw({keep:true}));
  },{passive:false});
}
// The outline of a deck drawn in pieces, as [x1,z1,x2,z2] segments: every edge of every
// piece except the stretches where another piece lies against it (within 5 mm).
function deckOutline(rects,tol=.005){
  const out=[];
  for(const r of rects){
    const [x,z,w,d]=r;
    for(const [axis,fixed,a0,a1,low] of [['x',z,x,x+w,true],['x',z+d,x,x+w,false],['z',x,z,z+d,true],['z',x+w,z,z+d,false]]){
      const cover=[];
      for(const o of rects){
        if(o===r)continue;
        const [ox,oz,ow,od]=o,facing=axis==='x'?(low?oz+od:oz):(low?ox+ow:ox);
        if(Math.abs(facing-fixed)>tol)continue;
        const b0=axis==='x'?ox:oz,b1=axis==='x'?ox+ow:oz+od;
        if(Math.min(a1,b1)-Math.max(a0,b0)>tol)cover.push([Math.max(a0,b0),Math.min(a1,b1)]);
      }
      cover.sort((a,b)=>a[0]-b[0]);
      let at=a0;
      const edge=(u0,u1)=>out.push(axis==='x'?[u0,fixed,u1,fixed]:[fixed,u0,fixed,u1]);
      for(const [c0,c1] of cover){if(c0-at>tol)edge(at,c0);at=Math.max(at,c1);}
      if(a1-at>tol)edge(at,a1);
    }
  }
  return out;
}
// Live QA 2026-11-30 (A4-6): the roof read as five rooms all named «سطح» and the
// site as «14.258 × 13.18 م». A roof's pieces of one name (one over each room
// below) are one deck: named once on the plan and listed once with its whole area.
function roofDeck(p){
  const groups=new Map();
  if(!isRoofProjection(p))return groups;
  for(const item of p.primitives||[]){
    const group=groups.get(item.label)||{items:[],area:0};
    group.items.push(item);group.area+=Number(item.space_rect_area_m2)||0;groups.set(item.label,group);
  }
  for(const [label,group] of groups){
    if(group.items.length<2){groups.delete(label);continue;}
    group.head=group.items.reduce((a,b)=>(b.rect_xz_m[2]*b.rect_xz_m[3]>a.rect_xz_m[2]*a.rect_xz_m[3]?b:a));
  }
  return groups;
}
const lengthText=v=>typeof v==='number'&&Number.isFinite(v)?String(Math.round(v*100)/100):value(v);
// Owner 2026-11-29: «أضف مسبح» saved a pool in the site (site.garden) and the plan
// drew only rooms, so the edit looked lost. The ground floor now shows what the
// site holds outside the building: pools, gardens, decks, paving and gates.
// Designers write them as site.garden/paths/gates or as site.features.
const SITE_STYLE={pool:['#cfe6f5','#2b7bb9'],green:['#e2eed6','#8db27a'],deck:['#efe6d6','#b8a27e'],paving:['#ecebe6','#b5b2a8'],parking:['#d9d7cf','#8f8b80'],ramp:['#efe2c8','#8a6a3c'],steps:['#e9dfcf','#6e5a3e'],area:['none','#6f6a60']};
// What each colour of the ground-floor plan is, for the kinds drawn on it.
function siteLegend(kinds){
  const words={pool:'المسبح بالأزرق الفاتح.',green:'الحديقة بالأخضر.',deck:'سطح المسبح والتراس بالبيج.',
    parking:'المواقف بالرمادي الداكن، وكل موقف سيارة بإطار متقطع.',paving:'الممرات والأرضيات المرصوفة بالرمادي الفاتح.',
    access:'المنحدرات والدرجات بالبيج، والسهم إلى أعلاها.',area:'ما لا يعرف ACS شكله بخط متقطع حول حدوده مع اسمه.'};
  const drawn=kinds.includes('ramp')||kinds.includes('steps')?[...kinds,'access']:kinds;
  return ['pool','green','deck','parking','paving','access','area'].filter(k=>drawn.includes(k)).map(k=>words[k]).join(' ');
}
// The way up a ramp or steps climbs, from the site item it was read from (its rect is
// the same array siteFeatures passes on): an arrow to the high end, and for steps a
// line at each tread (launch test C-2: the clinic's ramp and steps were drawn as garden).
function accessMarks(f,site,g){
  const source=(Array.isArray(site?.features)?site.features:[]).find(s=>s&&s.rect===f.rect)||{};
  const dir=typeof source.direction==='string'?source.direction.toUpperCase():'';
  if(!['N','S','E','W'].includes(dir))return;
  const [x,z,w,d]=f.rect,alongZ=dir==='N'||dir==='S',length=alongZ?d:w,sign=dir==='S'||dir==='E'?1:-1;
  const stroke=SITE_STYLE[f.kind][1],cx=x+w/2,cz=z+d/2,end=length/2-Math.min(.15,length/6);
  const risers=Number.isInteger(source.risers)&&source.risers>1&&source.risers<=40?source.risers:0;
  if(f.kind==='steps')for(let k=1;k<risers;k++){const t=(alongZ?z:x)+length*k/risers;
    svg('line',{...(alongZ?{x1:x,y1:t,x2:x+w,y2:t}:{x1:t,y1:z,x2:t,y2:z+d}),stroke,'stroke-width':.04,'data-tread':k},g);}
  const [ax,ay,bx,by]=alongZ?[cx,cz-sign*end,cx,cz+sign*end]:[cx-sign*end,cz,cx+sign*end,cz];
  const head=Math.min(.45,length/3),ux=alongZ?0:sign,uy=alongZ?sign:0;
  const arrow=svg('path',{d:'M'+ax+' '+ay+'L'+bx+' '+by+'M'+(bx-head*(ux-uy*.6))+' '+(by-head*(uy+ux*.6))+'L'+bx+' '+by+'L'+(bx-head*(ux+uy*.6))+' '+(by-head*(uy-ux*.6)),
    fill:'none',stroke,'stroke-width':.06,'data-way-up':dir},g);
  return arrow;
}
function drawSiteFeatures(site,extent,rooms=[],layout=null,industrial){
  const plan=$('cwPlan'),kinds=[],order={paving:0,deck:1,green:2,pool:3,ramp:4,steps:4,area:5};
  const onPlot=r=>r[0]>=-.01&&r[1]>=-.01&&r[0]+r[2]<=site.w+.01&&r[1]+r[3]<=site.d+.01;
  const items=siteFeatures(site,industrial).filter(f=>f.kind==='gate'||onPlot(f.rect));
  // Parking is named on the plan, its stalls outlined, and its grey said in the legend (V-1).
  const parking=siteParking(site),key=(name,r)=>name+'|'+r.join(',');
  const parked=new Set(parking.filter(p=>p.rect).map(p=>key(p.name,p.rect)));
  // A ramp's, steps', yard's or car park's name (access) runs along a long narrow one and stays within it.
  // A name is written where nothing drawn after it covers it: a pool on a garden, the rooms
  // on a yard (launch QA round 2, V-102: «الحديقة الخلفية» was half behind the villa's pool).
  const label=(g,text,x,z,w,d,fill,access=false,covers=[])=>{let size=Math.min(extent*.022,Math.max(extent*.009,Math.min(w,d)*.28));
    const vertical=access&&d>w*1.5;
    if(access)size=Math.min(size,(vertical?d:w)*.9/Math.max(1,[...String(text||'')].length*.55));
    const at=clearLabelSpot(text,[x,z,w,d],covers,{size,min:Math.min(size,extent*.009),vertical});
    svg('text',{x:at.x,y:at.y,'text-anchor':'middle','font-size':at.size,fill,stroke:'#ffffff','stroke-width':at.size*.12,'paint-order':'stroke',
      ...(at.moved?{'data-label-moved':'true'}:{}),...(vertical?{transform:'rotate(-90 '+at.x+' '+at.y+')'}:{})},g,text);};
  // Painted by kind, and what lies within another after it (V-102: the villa's pool deck was
  // under its garden and its carport under the front yard, so neither was seen).
  const surfaces=items.filter(f=>f.rect&&f.kind!=='gate'),drawn=paintOrder(surfaces.map(f=>f.rect),surfaces.map(f=>order[f.kind])).map(i=>surfaces[i]);
  for(const [index,f] of drawn.entries()){
    const [x,z,w,d]=f.rect,car=f.kind==='paving'&&parked.has(key(f.name,f.rect)),[fill,stroke]=SITE_STYLE[car?'parking':f.kind]||SITE_STYLE.green;
    const g=svg('g',{class:'cw-site-feature','data-site-feature':car?'parking':f.kind},plan);
    const paint=f.clear_glass?'#8abac6':f.site_form?({leaf:'#a26029',canopy:'#eeeeee'}[f.site_form]||'#625951'):fill;
    svg('rect',{x,y:z,width:w,height:d,fill:paint,stroke,'stroke-width':.05,'stroke-dasharray':f.site_form||['paving','pool','ramp','steps'].includes(f.kind)?'none':'.25 .15'},g);
    const access=f.kind==='ramp'||f.kind==='steps';
    if(access)accessMarks(f,site,g);
    const name=f.kind==='pool'?(f.name||'مسبح')+' '+w+' × '+d+' م':car?(f.name||'مواقف السيارات'):f.name;
    // A paved yard is named too, its name kept within it (launch QA round 2, W-101: a warehouse's
    // «مواقف الشاحنات» and «ساحة الشاحنات والمناورة» were grey boxes with no name); a path is not.
    const yard=f.named||f.kind==='paving'&&!car&&Math.min(w,d)>=4&&w*d>=40;
    if(name&&w*d>=1.5&&(f.kind!=='paving'||car||yard))label(g,name,x,z,w,d,f.kind==='pool'?'#14507a':car||yard?'#3d3b35':access?'#4a3a22':'#35512a',access||yard||car,
      [...drawn.slice(index+1).map(later=>later.rect),...rooms]);
    const kind=car?'parking':f.kind;if(!kinds.includes(kind))kinds.push(kind);
  }
  for(const p of layout?.stalls?.length?[{stalls:layout.stalls,rect:parking.find(p=>p.rect)?.rect}]:parking){
    const stalls=p.stalls.filter(onPlot);if(!stalls.length)continue;
    const g=svg('g',{class:'cw-site-feature','data-site-feature':'parking-stalls'},plan);
    for(const [x,z,w,d] of stalls)svg('rect',{x,y:z,width:w,height:d,fill:'none',stroke:'#7d7a70','stroke-width':.05,'stroke-dasharray':'.3 .2'},g);
    if(p.rect&&onPlot(p.rect))continue;           // named on its surface above
    const x0=Math.min(...stalls.map(r=>r[0])),z0=Math.min(...stalls.map(r=>r[1])),x1=Math.max(...stalls.map(r=>r[0]+r[2])),z1=Math.max(...stalls.map(r=>r[1]+r[3]));
    label(g,p.name||'مواقف السيارات',x0,z0,x1-x0,z1-z0,'#3d3b35');
    if(!kinds.includes('parking'))kinds.push('parking');
  }
  for(const {rect:[x,y,width,height]} of layout?.walls||[])
    svg('rect',{x,y,width,height,fill:'#394855','data-site-feature':'boundary_wall'},plan);
  for(const f of layout?.gates??items.filter(f=>f.kind==='gate')){
    const half=(Number(f.width)||1)/2,at=Number(f.x);if(!Number.isFinite(at))continue;
    const line={N:[at-half,0,at+half,0],S:[at-half,site.d,at+half,site.d],W:[0,at-half,0,at+half],E:[site.w,at-half,site.w,at+half]}[f.edge];
    if(line)svg('line',{x1:line[0],y1:line[1],x2:line[2],y2:line[3],stroke:'#33463c','stroke-width':.3,'stroke-linecap':'round','data-site-feature':'gate'},plan);
  }
  return kinds;
}
// The rectangle on the wall centrelines for the clear size typed: the room's own walls added back.
function editedRect(){
  const [x,z]=['cwX','cwZ'].map(id=>Number($(id).value)),[w,d]=['cwW','cwD'].map(id=>Number($(id).value));
  const clear=selected&&clearOf(selected),rect=selected?.rect_xz_m;
  if(!clear||!rect)return [x,z,w,d];
  return [x,z,Math.round((w+rect[2]-clear[0])*1000)/1000,Math.round((d+rect[3]-clear[1])*1000)/1000];
}
function selectRoom(item) {
  selected=item;$('cwSelection').hidden=false;$('cwSelectedName').textContent=roomLabel(item.label);
  // Width and depth are clear (between the wall faces); X/Z stay the rectangle's corner.
  const clear=clearOf(item);
  ['cwX','cwZ','cwW','cwD'].forEach((id,i)=>{$(id).value=i>1&&clear?Math.round(clear[i-2]*1000)/1000:item.rect_xz_m[i];});
  const locked=packet.locks.rooms.some(r=>r[0]===item.source.template&&r[1]===item.source.room_id);
  $('cwLock').textContent=locked?'إلغاء قفل الغرفة':'قفل الغرفة';$('cwLock').dataset.locked=String(locked);
  syncApproval();
  // A room chosen from the list but outside the zoomed plan comes into view (W-5).
  const p=packet.projections[Number($('cwLevel').value)||0];
  if(p?.primitives?.includes(item)){
    const {whole,view}=planViewOf(p),[x,z,w,d]=item.rect_xz_m;
    if(x<view[0]||z<view[1]||x+w>view[0]+view[2]||z+d>view[1]+view[3]){
      planViews.set(planKey(p),panView(view,x+w/2-(view[0]+view[2]/2),z+d/2-(view[1]+view[3]/2),whole));draw({keep:true});
    }
  }
  root.querySelectorAll('[data-room]').forEach(n=>n.setAttribute('aria-pressed',String(n.dataset.room===item.source_id)));
}
async function refresh(rid, keepStep=false) {
  const epoch=++revisionEpoch;clearViewer();
  const next=await api({action:'state',...(rid?{revision_id:rid}:{})});
  if(epoch!==revisionEpoch)return;
  await renderState(next,{keepStep});
}
// ``held`` (a full design's start only): {lead, items, more}, what the review will
// hold the design to, one line each; notDone (B6): what ACS will not do, with «تعديل الطلب».
function confirmPaid(text,go,title='بدء توليد بالذكاء الاصطناعي؟',held=null,notDone=held?.notDone||[],kind='',strict=false){
  text=kind+text;
  const dialog=$('cwPaidConfirm');$('cwPaidConfirmTitle').textContent=title;
  // With no description it is the drawing and the boxes that are sent, not «وصفك».
  $('cwPaidConfirmText').textContent=$('cwBrief').value.trim()?text:text.replace('نرسل وصفك','نرسل طلبك');$('cwConfirmGenerate').textContent=go;
  if(text.includes(BRIEF_TO_PROVIDER)){
    const link=el('a','سياسة الخصوصية', $('cwPaidConfirmText'));
    link.href='/privacy.html';link.target='_blank';link.rel='noopener';
    link.before(' ');
  }
  const box=$('cwPaidConfirmHeld'),list=$('cwPaidConfirmList');box.hidden=!held?.lead&&!held?.more;list.replaceChildren();
  $('cwPaidConfirmHeldLead').textContent=held?.lead||'';$('cwPaidConfirmHeldLead').hidden=!held?.lead;
  for(const item of held?.items||[])el('li',item,list);
  list.hidden=!list.children.length;$('cwPaidConfirmMore').textContent=held?.more||'';
  const explain=strict?unverifiedLead:notDoneLead;
  const fill=rows=>fillNotDone($('cwPaidConfirmNotDone'),$('cwPaidConfirmNotDoneLead'),$('cwPaidConfirmNotDoneList'),rows,explain),lines=fill(notDone),doubts=held?.doubts||[];
  fillDoubts($('cwPaidConfirmDoubts'),held,$('cwConfirmGenerate'),$('cwEditRequest'));$('cwEditRequest').hidden=!lines.length&&!doubts.length;
  if(typeof dialog.showModal!=='function')return Promise.resolve(window.confirm(doubts.length?[...doubts,text].join('\n'):lines.length?text+'\n'+explain(lines.length,notDone.some(i=>i?.unread))+'\n'+lines.join('\n'):text));
  return new Promise(resolve=>{dialog.returnValue='';dialog.addEventListener('close',()=>{if(dialog.returnValue==='edit')editRequest();else if(dialog.returnValue==='type'){step(1,{record:true});typePick.show();}resolve(dialog.returnValue==='go');},{once:true});dialog.showModal();$('cwCancelGenerate').focus({preventScroll:true});dialog.scrollTop=0;held?.read?.open(dialog,listed=>fill(listed?notDone.filter(i=>!i?.unread):notDone));});
}
// «تعديل الطلب»: back to his description, nothing started.
function editRequest(){step(1,{record:true});$('cwBrief')?.focus();}
// The default limit is 12, the highest the server allows (live jobs 4-12 Dec 2026:
// three runs stopped at a limit of 8 with no version, and of the eleven that
// succeeded, three used 9 to 11). A limit is a ceiling: a job spends only the
// requests it needs.
function generationCalls(program,requirements){
  return Number($('cwBudget').value);
}
// The ceiling the request sends, in Arabic counting: «حتى 10 طلبات»، «حتى 12 طلبًا».
const requestsText=n=>n===1?'طلبًا واحدًا':n===2?'طلبين':n>=3&&n<=10?n+' طلبات':n+' طلبًا';
// Rule 5 (live QA 2026-12-02): one way to say what an AI action costs the owner,
// on every confirmation and outcome: the AI requests it uses, free in the trial
// (never «الرصيد», never explained; the photoreal images say their value too).
const FREE_TRIAL='مجانًا في الفترة التجريبية';
// The written edit's confirmation: what it does, what it may take and what it costs.
const CHAT_CALLS=3;
function chatConfirmText(){
  return 'سيُرسل طلبك إلى الذكاء الاصطناعي ليعدّل المخطط في نسخة جديدة (مسودة)، وتبقى نسختك الحالية كما هي. يستغرق عادةً من دقيقتين إلى خمس دقائق. '
    +'التكلفة: حتى '+requestsText(CHAT_CALLS)+' للذكاء الاصطناعي، '+FREE_TRIAL+'. إن لم يتغيّر المخطط أو تعذّر التعديل نخبرك بالسبب، وإن لم يتسع مقاس طلبته نعرض عليك أقرب مقاس مقترح.';
}
// Audit UXD-02: a start refused because this project already runs a job (begun in
// another tab or on another device) follows that job here instead of only saying so.
const RUNNING_REFUSALS=new Set(['GENERATION_IN_PROGRESS','DESIGNER_IN_PROGRESS']);
// Audit FA-10: a refused start forgets the shared job key only while it still holds this
// tab's job: another tab may have written its own job there since (UXD-02 follows it).
function forgetOwnJob(id){try{forgetJob(localStorage,jobKey(),id);}catch(err){}}
async function refusedGeneration(e,what='التوليد',outcome=' لم يبدأ '+what+'، ولم يُرسل أي طلب إلى الذكاء الاصطناعي، ومدخلاتك كما هي.'){
  if(e.code==='DESIGNER_ACCOUNT_DAILY_LIMIT')invalidateTrialBalance();
  stopProgress();clearTimeout(pollTimer);forgetOwnJob(pendingJob);pendingJob=null;
  $('cwRecoverJob').hidden=true;$('cwDismissJob').hidden=true;
  if(e.code==='EARLIER_START')return followLost(e.lost,true);
  if(RUNNING_REFUSALS.has(e.code)){
    try{
      dropSharedState();await refresh(null,true);
      if(followRunning()){
        status((state?.running_job?.design===true?'يجري الآن تصميم كامل لهذا المشروع':'تجري الآن مهمة لهذا المشروع')
          +' بدأت من صفحة أو جهاز آخر، فلم يُرسل طلبك ولم يُحتسب عليك شيء. نتابعها هنا الآن، وتظهر نتيجتها في هذه الصفحة.');
        schedulePoll(0);return;
      }
      if(state?.reading_facts===true&&state.running_job?.kind==='read_brief'){status('ما زلنا نقرأ وصفك من ضغطة سابقة، فلم يبدأ هذا الطلب ولم يُحتسب عليك. أعد المحاولة بعد قليل.');return;}
    }catch(err){}
  }
  if(e.code.startsWith('PLOT_'))backToPlot();
  // Audit AR-03: a server message that already says nothing was sent is not told twice.
  const said=ownerMessage(e.code,e.message,'رفض الخادم الطلب.');
  status(withReference(/لم يُرسل|لم يبدأ/.test(said)?said:said+outcome,e),true);
}
// The refusals of a quick start that are a question about his words (acs_workspace_service.quick_doubts and
// plot_rules), each asked once.
const ASKS_FIRST=/^BRIEF_(?:FIELDS_CONFLICT|EXTRA_LEVEL_UNCLEAR|SETBACKS_LEFT|SETBACKS_LEAVE_NO_ROOM|ROOMS_EXCEED_PLOT)$/;
const asksFirst=(e,said)=>ASKS_FIRST.test(e?.code)&&typeof e.message==='string'&&e.message.length<=2000&&!said.includes(e.message)&&said.length<20;
async function generation(option) {
  if(pendingJob)throw new Error('توجد مهمة معلّقة. استعد حالتها أولًا.');
  // Audit UXAD-03/FA-04: with the designer first, the confirmation box sits behind
  // «متقدم»; an option pressed then opens it in step ١ instead of naming a hidden box.
  if(!$('cwConfirmed').checked){if(root.classList.contains('cw-designer-first')&&!root.classList.contains('cw-quick-open')){quickOpen(true);step(1,{record:true});$('cwConfirmed').focus();}
    throw new Error('راجع برنامج المشروع وأكد المتطلبات أولًا: علّم «راجعت الوصف والأرقام» في خطوة الوصف، ثم اختر البديل.');}
  const source=planUpload.command(); // FB-01: an uploaded plan's type is chosen first, in step ١
  if(source.source_id&&!typePick.chosen()){step(1,{record:true});throw new Error(typePick.forUpload());}
  const plot=source.source_id?{}:plotRules.command(); // validated before any paid call
  // A box that says otherwise than his words is asked about in the confirmation, never a stop. The boxes
  // off the page (another type, a plan) are said there; those of the land go with a building's description.
  const home=$('cwType').value==='residential',off=!home||!!source.source_id,typed=await typedBoxes($('cwBrief').value,false,'البدء',off);
  const doubts=[],program=!source.source_id&&home?residentialOptions.program(briefProgram(doubts),option):briefProgram(doubts);
  if(!source.source_id)doubts.push(...typed.clashes);
  if(!source.source_id&&!home)program.brief=[program.brief,...typed.lines].join('\n');
  const reading=source.source_id?{}:briefReader.command(); // the confirmed smart-reading card, checked before any paid call
  // The server's deterministic plot refusals (parking that does not fit, no buildable
  // area) are checked on this exact request here, before the paid confirmation.
  const refused=plotRules.preflight({...plot,brief:program.brief,requirements:program.requirements,program:reading.program,chosen:typePick.chosen()});
  if(refused?.doubt)doubts.push(refused.doubt);
  else if(refused){backToPlot();throw new Error(refused.message);}
  const body={action:'generate',job_id:crypto.randomUUID(),...program,...source,...reading,...(typePick.chosen()?{building_type:typePick.chosen()}:{}),option,confirmed:true,expected_head:state?.head||null,max_provider_calls:(source.source_id&&planUpload.calls())||generationCalls(reading.program,program.requirements)};
  // A generation is a paid, multi-minute run: the owner confirms it first, told the call ceiling sent.
  const name=source.source_id?'قراءة المخطط المرفوع':'«'+(root.querySelector('[data-option="'+option+'"]')?.closest('article')?.querySelector('h2')?.textContent.replace(/\s*·\s*مقترح لك$/,'')||'البديل '+option)+'»';
  const read=source.source_id?planUpload.confirm(source):null;
  // B6: he reads first what ACS will not do.
  // What the boxes hold is named as his own entry (a home's go as rows of their own).
  const {missing,named,said}=source.source_id?{missing:[],named:[],said:doubts}:await quickNotDone(program,home?[]:[...typed.lines,...typed.same],doubts);
  if(named.length)body.typed_lines=named;
  const asked=quickDoubts(said,typedNote(off?typed:{...typed,lines:[]},!!source.source_id));
  if(said.length)body.as_written=said;
  if(!await confirmPaid(read?read.text:'يفحص التوليد السريع البنود المقيسة، وقد تبقى تفاصيل في وصفك دون تحقق. لتصميم مخصص اختر التصميم الكامل إن كان متاحًا. سيبدأ إعداد '+name+'. يستغرق عادةً من ثلاث إلى عشر دقائق، ونحو ربع ساعة لمبنى من ثلاثة أدوار. التكلفة: حتى '+requestsText(body.max_provider_calls)+' للذكاء الاصطناعي، '+FREE_TRIAL+'؛ هذا حد أعلى ولا يُستخدم منه إلا ما يلزم. يمكنك مغادرة الصفحة والعودة لمتابعته.',read?read.go:'ابدأ التوليد',read?.title,asked,missing)){status(read?'لم تبدأ القراءة، ولم يُستخدم أي طلب للذكاء الاصطناعي.':'لم يبدأ التوليد، ولم يُستخدم أي طلب للذكاء الاصطناعي.');return;}
  Object.assign(body,plot);
  // A difference the server finds and he was not shown (the free listing did not answer) is asked the same
  // way, and his yes sends the start again: after a yes he is never sent back to rewrite his words.
  let found=null;
  do{
  if(found){
    if(!await confirmPaid('وجدنا هذا عند إرسال طلبك، ولم يبدأ شيء بعد.','ابدأ التوليد',read?.title,quickDoubts([found]),[])){status('لم يبدأ التوليد، ولم يُستخدم أي طلب للذكاء الاصطناعي.');return;}
    said.push(found);body.as_written=said;body.job_id=crypto.randomUUID();found=null;
  }
  beginJob(body.job_id,null,!!read);
  setBusy(true);$('cwRecoverJob').hidden=false;status(read?read.sent:'جارٍ إرسال البديل '+option+' وحفظ رقم المهمة…');
  try{
    let result;
    try{result=await api(body);}catch(e){
      if(!refusedByServer(e))throw e;
      await refusedGeneration(e);
      if(asksFirst(e,said))found=e.message;
      else return;
    }
    if(!found)await handleJob(result.job);
  }
  catch(e){progressPhase('UNKNOWN');status('لم يصل تأكيد الطلب. استخدم متابعة المهمة للتحقق قبل أي طلب جديد. '+ownerMessage(e?.code,e?.message,''),true);if(pendingJob&&transientPoll(e))schedulePoll(1500);}
  finally{setBusy(false);}
  }while(found);
}
// ACS Designer (beta): one Managed Agents run understands the brief as written,
// designs, checks with ACS's rules, draws and models; its result is saved as a
// normal revision, so review, approval and 3D work as for any plan. Its revision
// note is DESIGN_NOTE (design-status.mjs).
// An uploaded plan with no description: PLAN_BRIEF (brief-review.mjs) stands for it on every way in.
// «اقتراح تعديلات حسب وصفي» has nothing to follow without the owner's words (owner 2026-12-11:
// «جرب بدون كتابة الوصف ارفع مخططات جاهزه»; «التالي» answered «اكتب وصف المشروع أولًا.» to a saved plan).
const REVISE_NEEDS_BRIEF='اكتب في الوصف التعديلات التي تريدها على مخططك، أو اختر «قراءة التوزيع الحالي للمراجعة» في «ماذا نفعل بالمخطط؟».';
// The plan comes first: with nothing saved, command() asks for it before the description is.
function planBrief(){if(!planUpload?.isRead())return '';if($('cwSourceMode').value==='revise'){planUpload.command();throw new Error(REVISE_NEEDS_BRIEF);}return PLAN_BRIEF;}
// Which set of files counts (L3-15): said in step ٤ beside the downloads.
const REFERENCE_SET='هذه ملفات المرجع: تُرسم من النسخة المعتمدة نفسها، بالمقاسات التي راجعتها.';
const DESIGNER_SET=['أما «ملفات التصميم»',' في الخطوة 3',' فهي ما سلّمه المصمم كما هو، للاطلاع.'];
const DESIGN_FILES={'plans.pdf':'المخططات PDF','plans.dxf':'ملف AutoCAD ‏DXF','model.glb':'المجسم GLB','report.md':'تقرير التصميم'};
// Round 5 (2026-12-07): the report names «برنامج الطلب» and «ملف الفحوص» (program.json and
// checks.json), and the card offered neither. The designer's data files sit under
// «ملفات للمهندس» in every view, named as the report names them (REPORT_FILES).
const ENGINEER_FILES={'program.json':'برنامج الطلب','building.json':'ملف المبنى','checks.json':'ملف الفحوص'};
// FB-06 (D1-12): the quick run lists what the server reads (design_rows), else the page's rows.
// said: the page's doubts and the server's, each once: his start's yes covers them (``as_written``).
async function quickNotDone(p,named,doubts){let s=null;try{s=briefEditor.stated(p.brief,true,[]);}catch(e){}
  const read=s&&await designHeld(api,s.requirements.length?s.brief:p.brief,s.requirements,{quick:1},doubts,'',true,named);
  return {missing:read?.notDone||notDoneRows(p.requirements,{drawing:true}),named:read?.typed||[],said:read?withUnheld(read.said,read.counts,p.requirements):doubts};}
// ACS's own notes on a saved design (acs_designer_workspace.notices): plain Arabic, bounded.
const designNotices=v=>Array.isArray(v)?v.filter(n=>typeof n==='string'&&n.length<=600&&/[\u0600-\u06FF]/.test(n)).slice(0,8):[];
// Final audit FV-4: «ليس الآن» told the owner the description was saved as it was, and a new
// session showed it empty. Before a design starts the description is kept only in this browser (the
// brief editor's draft); the server has no brief store until a design or a reading runs.
const BRIEF_KEPT_HERE='وصفك محفوظ في هذا المتصفح فقط، ولا يُحفظ في حسابك قبل أن يبدأ التصميم.';
// Said only when there is a description to keep.
const keptHere=brief=>brief?'، و'+BRIEF_KEPT_HERE:'.';
// Everything step 1 holds beyond the description, the land's size and the floors: the building's own
// boxes, the table, the rooms, the land. Beside an uploaded plan, and for a building that is no home,
// the rooms and the land are off the page.
function designBoxes(){
  const dwelling=$('cwType').value==='residential';
  return {...briefEditor.boxes(),...residentialOptions.boxes(briefEditor.linked),...plotRules.boxes(),dwelling,away:!dwelling||planUpload.isRead()};
}
// What those boxes add to the words, and where they say otherwise (core/typed-lines.mjs; the land's
// boxes are compared by the server). Both ways in ask through here before anything is started.
// off: those off the page alone (the quick generator sends the others as rows of its own).
async function typedBoxes(words,hidden,before,off=false){
  const boxes={...designBoxes(),...(off?{building:[],rows:[]}:{})};
  return {...typedLines(words,boxes,{hidden,before,land:await landClashes(api,words,boxes)}),unread:boxes.unread||[]};
}
async function designFull(){
  if(pendingJob)throw new Error('توجد مهمة معلّقة. استعد حالتها أولًا.');
  const current=()=>JSON.stringify([projectId,revisionEpoch,state?.head,$('cwBrief').value,typePick.chosen(),designBoxes(),
    ...['cwWidth','cwDepth','cwLevels'].map(id=>$(id)?.value)]);
  let atStart;try{atStart=current();}catch(e){backToPlot();throw e;}   // a box of the land that holds no number
  const doubts=briefEditor.doubts();
  const brief=typePick.forDesigner($('cwBrief').value.trim());
  // «عندي مخطط جاهز أرفعه»: the saved drawing goes with the brief (owner 2026-11-29:
  // it was left behind, and a generic villa came out instead of his plan).
  const source=planUpload.command({whole:true}),uploaded=!!source.source_id;
  if(!brief&&!uploaded)throw new Error('اكتب وصف مشروعك أولًا.');
  // Over the designer's limit nothing is sent; the numbers are said (owner 2026-11-30).
  if(briefLength(brief)>designerBriefMax())throw new Error(overLimitText(briefLength(brief),designerBriefMax()));
  // Where ACS reads his words first, the type is the reading's: the word rule asks only where there is no list.
  const listed=state?.reading_facts===true&&!uploaded;
  if(!listed&&typePick.ask())return;
  if(uploaded&&!typePick.chosen())throw new Error(typePick.forUpload());
  if(state&&!(state.designer_remaining>0))await freshTrialBalance();
  if(trialUsedUp(state))throw new Error(trialUsedUp(state)+' لم يُرسل شيء.');
  // Review 2026-11-30 (#1): the plot and floors the client stated travel with the design,
  // and the review holds the design to them. The step ١ fields count only when shown.
  const shown=!root.classList.contains('cw-designer-first')||root.classList.contains('cw-quick-open');
  const words=brief||(uploaded?PLAN_BRIEF:''),own=[],stated=briefEditor.stated(words,shown,own),typed=await typedBoxes(words,!shown);
  // Every box he filled goes with the brief, or is asked about, or is named as left out (field_links#1).
  doubts.push(...own.filter(d=>!doubts.includes(d)),...typed.clashes);typed.left.unshift(...stated.left);
  const sent=sentBrief(stated,words,brief,typed.lines);
  if(briefLength(sent)>designerBriefMax())throw new Error('مع ما كتبته في الخانات يصير '+overLimitText(briefLength(sent),designerBriefMax()));
  // A drawing sent without a description: the drawing is the request, and only his boxes are told.
  const note=typedNote(typed,false,!!brief);
  const holds=brief||stated.requirements.length||note?await designHeld(api,sent,stated.requirements,source,doubts,note,!!brief,[...typed.lines,...typed.same]):null;
  // Where ACS reads his words first, the same dialog says back what it understood (ui/brief-list.mjs).
  const kind=typePick.line(),read=uploaded||!brief?null:await startReading(state,{api,project:projectId,text:sent,type:typePick.chosen(),clashes:boxClashes(own,stated.requirements,typed.clashes),note,kind});
  if(listed&&!read&&typePick.ask())return;
  const go=uploaded?confirmPaid(planUpload.named(source)+' '+designConfirmation(state,BRIEF_TO_PROVIDER,PLAN_TO_PROVIDER),'ابدأ التصميم من مخططي','تصميم كامل من مخططك المرفوع؟',holds,undefined,kind)
    :confirmPaid(designConfirmation(state,BRIEF_TO_PROVIDER),'ابدأ التصميم الكامل','بدء التصميم الكامل؟',read?{...holds,read}:holds,undefined,kind,true);
  const notStarted=()=>read?status(read.left($('cwPaidConfirm').returnValue)):status('لم يبدأ التصميم. '+(uploaded?'مخططك المرفوع محفوظ في مشروعك'+keptHere(brief):BRIEF_KEPT_HERE));
  if(!await go){
    if(read?.refused){await refusedGeneration(read.refused,'التصميم',' لم يبدأ التصميم.');return;}
    // «أعدّل وصفي»: the open question comes up beside the description, or the doubt is said there.
    // A box that says otherwise than the words is shown with them.
    if((read?.command()?read.clashes():typed.clashes).length&&$('cwPaidConfirm').returnValue==='edit'&&root.classList.contains('cw-designer-first'))quickOpen(true);
    if(holds?.doubts.length&&!read?.command()&&$('cwPaidConfirm').returnValue==='edit'){briefEditor.checkDesign();throw new Error(holds.doubts[0]);}
    notStarted();return;
  }
  if(current()!==atStart||pendingJob)throw new Error('تغيّر المشروع أو الوصف. لم يبدأ التصميم. راجع آخر نسخة ثم أكّد من جديد.');
  if(read&&!read.command()&&typePick.ask())return;      // the reading failed, and he starts from his words alone
  // As a quick start (ASKS_FIRST): what only the server found is asked once, and his yes sends the design again.
  // With the reading, its lines stand for what the page's own rules read in his words: only his boxes go beside it.
  const reading=read?.command(),said=reading?read.clashes():holds?.said||[],rows=reading?stated.requirements.filter(r=>r.source_id==='brief:form'):stated.requirements;
  const body={action:'design',job_id:crypto.randomUUID(),brief:sent,expected_head:state?.head||null,confirmed:true,...source,...(reading?{reading}:{}),
    ...(typePick.chosen()?{building_type:typePick.chosen()}:{}),...(said.length?{as_written:said}:{}),
    ...(rows.length?{requirements:rows}:{}),...(holds?.typed?.length?{typed_lines:holds.typed}:{})};
  let found=null;
  do{
  if(found){
    if(!await confirmPaid('وجدنا هذا عند إرسال طلبك، ولم يبدأ شيء بعد.','ابدأ التصميم الكامل','بدء التصميم الكامل؟',designDoubt(found),undefined,kind,!uploaded)){notStarted();return;}
    body.as_written=[...(body.as_written||[]),found];body.job_id=crypto.randomUUID();found=null;
  }
  beginJob(body.job_id,null,false,true);
  setBusy(true);$('cwRecoverJob').hidden=false;status('جارٍ بدء التصميم الكامل وحفظ رقم المهمة…');revealProgress();
  try{
    let result;
    try{result=await api(body);}catch(e){
      if(!refusedByServer(e))throw e;
      await refusedGeneration(e,'التصميم',read?' لم يبدأ التصميم ولم يُحتسب عليك.':' لم يبدأ التصميم ولم يُحتسب عليك شيء'+keptHere(brief));
      if(read?.stale(e)){status(e.message);return designFull();}   // read again, and shown again
      if(asksFirst(e,body.as_written||[]))found=e.message;
      else return;
    }
    if(!found)await handleJob(result.job);
  }
  catch(e){progressPhase('UNKNOWN');
    // Audit UXD-13: the server writes the job before it opens the designer's session (a slow
    // start can outlast the wait), so a lost answer is followed on that job by itself.
    if(pendingJob&&transientPoll(e)){status('لم يصل تأكيد الطلب بعد. نتحقق من حالة التصميم تلقائيًا؛ لا ترسل طلبًا جديدًا قبل أن يظهر الجواب.');schedulePoll(1500);}
    else status('لم يصل تأكيد الطلب. استخدم متابعة المهمة للتحقق قبل أي طلب جديد. '+ownerMessage(e?.code,e?.message,''),true);}
  finally{setBusy(false);}
  }while(found);
}
// Designer accounts start from the brief and one action: the designer card moves
// under the brief and the quick generator's controls wait behind «متقدم»
// (connected-workspace.css hides them while .cw-quick-open is off).
function designerFirst(on){
  const card=$('cwDesigner'),quick=$('cwQuickToggle'),brief=$('cwBrief');
  if(!card||!quick||!brief||!root?.classList)return;   // not mounted (yet)
  root.classList.toggle('cw-designer-first',on);
  const under=$('cwBriefVoiceNote')||$('cwBriefCount')||brief;
  if(on&&card.previousElementSibling!==under){under.after(card);card.after(quick);}
  if(!on&&card.parentElement===brief.parentElement){$('cwBriefForm').after(card);card.after(quick);root.classList.remove('cw-quick-open');}
  quick.hidden=!on;quickOpen(root.classList.contains('cw-quick-open'));
}
// The «متقدم» toggle's text follows whether the quick generator's fields are shown
// (owner QA 2026-11-29, R-16: back in step ١ it read «إخفاء» over hidden fields).
function quickOpen(open){
  const quick=$('cwQuickToggle');if(!root?.classList)return;
  root.classList.toggle('cw-quick-open',open);if(!quick)return;
  quick.setAttribute('aria-expanded',String(open));quick.textContent=open?'إخفاء التوليد السريع':'التوليد السريع وتعديل الأرقام بنفسك (متقدم)';
  briefEditor?.syncCount();   // the limit of the way on now shown
}
// A designer-only example (a clinic, offices, a showroom…) is not one the quick
// generator makes: «التالي» takes the owner to «صمّم المشروع بالكامل» instead, as
// a project too large for it is (cwToDesigner). An uploaded plan («عندي مخطط جاهز
// أرفعه») is read as before.
function exampleToDesigner(){
  const example=briefEditor?.designerExample()||typePick?.designerType();
  if(!example||state?.designer_enabled!==true||planUpload?.isRead())return false;
  quickOpen(false);$('cwDesigner').scrollIntoView?.({block:'center'});$('cwDesignFull').focus();
  status('«'+example.label+'» يصمّمه «صمّم بالذكاء الاصطناعي»؛ التوليد السريع للسكني والمستودعات فقط. وصفك محفوظ في خانة الوصف. راجعه ثم اضغط «صمّم المشروع بالكامل».');
  return true;
}
// Back to step ١ at the plot inputs (parking, setbacks), with the quick generator's
// fields shown when the designer comes first.
function backToPlot(){
  step(1,{record:true});
  if(root?.classList?.contains('cw-designer-first'))quickOpen(true);
  plotRules.show();
}
// The parking refusal this brief would meet, in step ١'s words, or ''. Checked
// on the request the first offered card would send; cards the page cannot build
// yet (their own message says why) and the other plot checks stay with the paid
// step's preflight, as before.
const UPFRONT_CODES=new Set(['PLOT_PARKING_DOES_NOT_FIT','PLOT_PILOTIS_NEEDS_LEVELS']);
// Final audit FA-4: «التالي» repeated the parking shortfall the alert above the confirmation
// already says (with the summary and the banner, four copies). The status and the banner say
// only why the step did not move and where the ways out are.
const PARKING_SEE_ALERT='لم ننتقل إلى التصاميم لأن المواقف لا تتسع. غيّر «عدد المواقف» أو «مكان المواقف» كما في التنبيه فوق مربع التأكيد.';
function refusalLine(refused){
  const alert=$('cwPlotAlert');
  return alert&&!alert.hidden&&alert.textContent===refused?PARKING_SEE_ALERT:refused;
}
function upfrontRefusal(base){
  if($('cwType').value!=='residential')return '';
  let plot,program,reading={};
  try{plot=plotRules.command();}catch(e){return '';}   // a field error shows on generation
  if(!plot.plot)return '';
  const offered=['A','B','C'].find(id=>{const b=root.querySelector('[data-option="'+id+'"]');return b&&b.dataset.unavailable!=='true'&&!b.closest('article')?.hidden;});
  try{program=residentialOptions.program(base,offered||'A');}catch(e){return '';}
  try{reading=briefReader.command();}catch(e){}
  const refused=plotRules.preflight({...plot,brief:program.brief,requirements:program.requirements,program:reading.program,chosen:typePick?.chosen()});
  return refused&&UPFRONT_CODES.has(refused.code)?(refused.reason||refused.message):'';
}
// Step ٢'s note on the call ceiling uses the number the paid dialog will state.
function callsHint(){
  const hint=$('cwDesignerHint');if(!hint)return;
  let reading={},requirements=null;try{reading=briefReader.command();}catch(e){}
  try{requirements=briefProgram([]).requirements;}catch(e){}
  hint.textContent='هذه البدائل توزّع الغرف بحد أعلى '+requestsText(generationCalls(reading.program,requirements))+'. الطلب رسالة واحدة يرسلها ACS إلى الذكاء الاصطناعي، ويحتاج كل دور نحو طلبين؛ لا يُستخدم إلا ما يلزم. للمستودعات والمشاريع الكبيرة، أو إذا أردت مخطط موقع ومقاطع ومجسمًا بالتجهيزات، اضغط «صمّم المشروع بالكامل» في خطوة الوصف.';
}
// «هذه البدائل توزّع الغرف…» speaks of the alternatives, which an uploaded plan does not have.
function syncDesignerHint(){const hint=$('cwDesignerHint');if(hint)hint.hidden=state?.designer_enabled!==true||$('cwStartMode')?.value==='upload';}
function designJobOf(data){return designOrigin(data)?.job||null;}
// Audit UXD-12/UXF-06: a designer account with nothing designed yet opened step ٢ on the
// quick generator's A/B/C cards. It is told the design has not started and where it
// starts; the cards wait behind «التوليد السريع» (opened, they show as before).
function syncDesignDone(uploaded){
  const card=$('cwDesignDone'),options=root.querySelector('.cw-options'),text=designDoneText(state),intro=root.querySelector('[data-step-panel="2"] .cw-step-intro');
  if(!card||!options)return;
  const idle=!text&&!uploaded&&!state?.head&&!pendingJob&&root.classList.contains('cw-designer-first')&&!root.classList.contains('cw-quick-open');
  $('cwDesignStart').hidden=!idle;$('cwGenerationSettings').hidden=idle;
  card.hidden=!text;
  if(!text){intro.hidden=idle;if(idle)options.hidden=true;return;}
  $('cwDesignDoneText').textContent=text;
  const open=$('cwQuickOptions').getAttribute('aria-expanded')==='true';
  options.hidden=uploaded||!open;
  intro.hidden=!open&&!uploaded;
}
// Owner journey 2026-11-30: the designer's model said «المخطط المعتمد هو المرجع» on a
// draft nothing had approved. It says which version it shows and what the reference is.
function designerModelNote(data,revisionId){
  const row=(data?.history||[]).find(r=>r.revision_id===revisionId);
  return row?.state==='APPROVED'
    ?'هذا مجسّم المصمم كما سلّمه، للعرض والتجوّل. المخطط المعتمد هو المرجع.'
    :'هذا مجسّم المصمم كما سلّمه لهذه المسودة، للعرض والتجوّل. لم تُعتمد بعد؛ المرجع هو المخطط بعد مراجعته واعتماده.';
}
const beforeEdits=origin=>origin&&!origin.direct?(origin.version?'من النسخة '+origin.version+'، ':'من نسخة المصمم الأصلية، ')+'قبل تعديلاتك، فلا تعكسها.':'';
// The designer's own model.glb in the viewer, as it delivered it (presentation
// only). Used for a designer version whose approved ACS 3D cannot be built yet.
async function showDesignerModel3D(job,origin=null){
  const revisionId=state?.revision_id,epoch=revisionEpoch,inStep=activeStep===4,host=$('cwViewer');
  clearViewer();
  const viewEpoch=viewerEpoch;
  const current=()=>revisionEpoch===epoch&&state?.revision_id===revisionId&&viewerEpoch===viewEpoch&&(!inStep||activeStep===4);
  const row=state?.history?.find(r=>r.revision_id===revisionId),sealed=row?.state==='APPROVED';
  const label=origin&&!origin.direct?'مجسّم المصمم '+beforeEdits(origin):sealed
    ?'مجسّم المصمم · للعرض فقط؛ المرجع هو المخطط المعتمد.'
    :'مجسّم المصمم · مسودة النسخة '+row?.version+' للعرض فقط، لم تُعتمد بعد.';
  // Keep recovery on the same designer job. The approved artifact route cannot serve drafts.
  const recover=message=>{
    if(!current())return;
    host.hidden=false;host.dataset.revision=revisionId||'';host.dataset.designerModel='failed';
    if(!sealed)$('cwShow3D').hidden=true;
    showViewerFallback(host,message,()=>current()&&showDesignerModel3D(job,origin),label);
    syncApproval();host.scrollIntoView?.({block:'start',behavior:scrollMotion()});
  };
  let glb,dispose;
  try{
    await viewerRoute();
    if(!current())return;
    const files=(await api({action:'designer_files',job_id:job})).files||[];
    if(!current())return;
    glb=files.find(f=>/\.glb$/i.test(f.filename||''));
    if(!glb)throw new Error('لا يوجد مجسّم من المصمم لهذه النسخة.');
    status('جارٍ تحميل مجسّم المصمم'+(glb.size_bytes>1048576?' ('+Math.round(glb.size_bytes/1048576)+' ميغابايت)':'')+'…');
    const [d,building]=await Promise.all([designerFile(job,glb.file_id),designerBuilding(job,files)]);
    if(!current())return;
    host.hidden=false;
    const stillName=designerFileName({name:fileWord('snapshot')+'.png',version:origin?.version??null,project:fileProject()});
    let bytes;
    try{bytes=bytes64(d.data_base64);}
    catch(cause){throw Object.assign(new Error('تعذّرت قراءة ملف مجسّم المصمم. أعد تحميله بزر إعادة المحاولة.'),{code:'DESIGNER_MODEL_UNREADABLE',cause});}
    dispose=await showDesignerModel(host,bytes,{isCurrent:current,building,stillName,
      revisionBrief:origin?.direct?state?.brief:null,
      tools:{key:revisionId,city:state?.brief_program?.city,notes:text=>carryNotes(text),download:sealed?()=>run(()=>exportFile('model')):null},
      onFailure:message=>{if(current())status(message,true);},
      onContextLost:message=>{if(current()){status(message,true);recover(message);}}});
  }catch(error){
    if(!current())return;
    if(glb&&error?.code==='DESIGNER_MODEL_UNREADABLE')designerFiles.delete(job+'/'+glb.file_id);
    recover(ownerMessage(error?.code,error?.message,'تعذّر فتح مجسّم المصمم. حاول مجددًا.'));
    throw error;
  }
  if(!current()){dispose?.();return;}
  viewerDispose=dispose;host.dataset.revision=revisionId||'';$('cwShow3D').hidden=true;photoreal(host,'designer',revisionId);
  if(origin){const caption=el('p',label,null,(origin.direct?'cw-muted':'cw-warning')+' cw-model-origin');
    caption.dataset.modelOrigin='designer';caption.setAttribute('role','note');host.prepend(caption);}
  const approved=$('cwShowApproved3D');if(approved)approved.hidden=!sealed;
  host.dataset.designerModel='shown';syncApproval();
  host.scrollIntoView?.({block:'start',behavior:scrollMotion()});
  status(designerModelNote(state,revisionId)+(origin&&!origin.direct?' المجسّم '+beforeEdits(origin):''));
}
// The designer's building.json (the last one it delivered), read; null when there is none or it cannot be read.
async function designerBuilding(job,files){
  const file=files.filter(f=>/(?:^|\/)building\.json$/i.test(f.filename||'')).pop();
  if(!file)return null;
  try{const d=await designerFile(job,file.file_id);const value=JSON.parse(new TextDecoder('utf-8').decode(bytes64(d.data_base64)));return value&&typeof value==='object'?value:null;}
  catch(error){return null;}
}
const {editCard,showDraft,designerInStudio}=studioDrafts({fileReason,
  read:()=>({state,packet,revisionEpoch,activeStep,projectId}),
  el,run,runFree,status,step,api,designerBuilding,beforeEdits,showDesignerModel3D
});

// Final audit 2026-12-11 (P2-4): the designer card promises a section, and step 4 said without
// condition that sections were not available. The checked files of step 4 hold none; where
// the designer drew sections or elevations, step 4 says where they are.
function sectionsNote(designed){
  const note=$('cwSectionsNote');if(!note)return;
  note.textContent='المقاطع والواجهات: لا تشملها هذه الملفات بعد'+(designed?'؛ مقاطع المصمم وواجهاته (لم نراجعها) في «ملفات التصميم»':'')+'.';
}
async function renderDesignFiles(data){
  const host=$('cwDesignFiles');if(!host)return;
  const origin=designOrigin(data),job=origin?.job||null;
  if(host.dataset.job!==(job||'')||host.dataset.revision!==data.revision_id)closeReport($('cwReportViewer'));
  host.dataset.revision=data.revision_id||'';
  const current=()=>host.dataset.job===job&&host.dataset.revision===(data.revision_id||'');
  host.hidden=!job;host.dataset.job=job||'';
  const list=$('cwDesignFileList'),heed=$('cwDesignHeed');list.replaceChildren();heed?.replaceChildren();
  sectionsNote(false);
  if(!job)return;
  // Review 2026-12-09: on an edited version (V2 with its pool changed) the card said «ما سلّمه
  // المصمم لهذه النسخة» above V1's files. The heading and the first line name the version they
  // came from; the note under them says they do not show the edits.
  const earlier=!origin.direct,from=origin.version?'النسخة '+origin.version:'';
  $('cwDesignFilesTitle').textContent=earlier?'مخرجات المصمم السابقة'+(from?' · '+from:''):'ملفات التصميم';
  $('cwDesignFilesWhat').textContent=earlier?'ما سلّمه المصمم '+(from?'للنسخة '+origin.version:'لنسخته الأصلية')+' كما هو، قبل تعديلاتك':'ما سلّمه المصمم لهذه النسخة كما هو';
  if(earlier)el('p','هذه ملفات المصمم '+beforeEdits(origin),list,'cw-muted cw-design-files-origin');
  const again=$('cwDesignReimport');again.replaceChildren();again.hidden=true;
  let files=[],notes=[],reimport=false;try{const d=await api({action:'designer_files',job_id:job});files=d.files||[];notes=designNotices(d.notices);reimport=d.reimport===true;}catch(e){if(!current())return;const gone=e?.code==='REVISION_NOT_FOUND';el('p',fileReason(e,'تعذّر جلب ملفات التصميم الآن.')+(gone?'':' ملفاتك محفوظة؛ اضغط «إعادة المحاولة».'),list,'cw-muted');if(gone)return;const again=el('button','إعادة المحاولة',list,'cw-secondary');again.type='button';again.dataset.retry='design-files';again.onclick=()=>{again.disabled=true;renderDesignFiles(data).catch(()=>{});};return;}
  if(!current())return;
  if(reimport){again.replaceChildren();reimportButton(again,job);}
  // Live QA 2026-11-29 (E-6/E-7/E-12): what ACS found in these files, above them, never only in the assumptions.
  if(notes.length){const box=el('div',null,heed||list,'cw-warning cw-design-notices');box.id='cwDesignNotices';box.setAttribute('role','note');el('p','قبل الاعتماد، انتبه:',box);const ul=el('ul',null,box);for(const n of notes)el('li',n,ul);}
  fileButtons(list,job,files,origin);
  sectionsNote(files.some(f=>/^مقطع|^الواجهة/.test(designImageName(f.filename)||'')));
  if(!list.querySelector('button'))el('p','لا توجد ملفات لهذا التصميم.',list,'cw-muted');
  memberStudio.sync();   // the studio's «الاعتماد» counts these warnings
}
// Owner 2026-12-01: «بيتي» was approved while the importer of the time dropped its
// loading docks. A saved design whose building.json we keep is imported again
// with today's importer into a new version for review: no AI call, no credit.
// The versions saved since its import are listed first; they are not carried in.
function reimportButton(host,job){
  el('p','أعد قراءة ملف المبنى الذي سلّمه المصمم بالمستورد الحالي في نسخة جديدة تراجعها، مثل عناصر لم تكن تُقرأ عند حفظه. لا يُستدعى الذكاء الاصطناعي.',host,'cw-muted');
  const b=el('button','أعد استيراد التصميم',host);b.type='button';b.id='cwReimportDesign';b.dataset.mutate='';
  b.addEventListener('click',()=>run(()=>reimportDesign(job)));host.hidden=false;
}
async function reimportDesign(job){
  if(pendingJob)throw new Error('أعد استيراد التصميم بعد انتهاء المهمة الحالية.');
  const plan=(await api({action:'reimport_design',job_id:job,preview:true})).reimport||{};
  const later=Array.isArray(plan.later_edits)?plan.later_edits:[];
  const lost=later.map(e=>e.label).join('، ');
  const text='يُقرأ ملف المبنى الذي سلّمه المصمم'+(Number.isInteger(plan.version)?' للنسخة '+plan.version:'')+' من ملفاتنا المحفوظة ويُستورد من جديد بالمستورد الحالي، وتُحفظ النتيجة نسخة جديدة فوق النسخة الحالية تراجعها قبل الاعتماد. لا يُستدعى الذكاء الاصطناعي، فهو بلا تكلفة.'
    +(later.length?' ستُفقد هذه التعديلات اللاحقة من النسخة الجديدة: '+lost+'. تبقى في سجل النسخ، وتستطيع إعادتها بالتعديل بالكتابة.':'');
  if(!await confirmPaid(text,later.length?'أعد الاستيراد دون هذه التعديلات':'أعد استيراد التصميم','إعادة استيراد التصميم؟')){status('لم يُعد استيراد التصميم، ولم يتغيّر شيء.');return;}
  const data=await api({action:'reimport_design',job_id:job,expected_head:plan.head,confirmed:true,later_edits:later.map(e=>e.revision_id)});
  if(data.unchanged){status(data.message||'لا تغيير.');return;}
  await refresh(data.head);
  status('أُعيد استيراد التصميم وحُفظ نسخة جديدة؛ راجعها قبل الاعتماد.'+(later.length?' لم تُنقل إليها تعديلاتك اللاحقة ('+lost+')؛ أعد ما تريده منها بالتعديل بالكتابة.':'')+' لم يُستدعَ مزود ذكاء اصطناعي.');
}
// The booklet and model viewer are the two owner actions. Keep the designer's
// original files together under one disclosure. A failed run has no version
// for a booklet: keep its recovery downloads directly available.
// Audit SLC-03: the designer's files are a concept for study. The first download of
// a design's files in this tab asks the member to say so, as approval does.
const conceptSaid=new Set();
const CONCEPT_FILES='ملفات هذا التصميم مبدئية للدراسة، وليست مخططات تنفيذ ولا ترخيص. قبل البناء أو التقديم لأي جهة يراجعها مهندس مرخّص ويعتمدها.';
async function conceptFiles(job){
  if(!conceptSaid.has(job)&&await confirmPaid(CONCEPT_FILES,'أفهم، نزّل الملف','ملفات تصميم مبدئي'))conceptSaid.add(job);
  return conceptSaid.has(job);
}
async function saveBooklet(button,more,job,origin){
  const scope=designerScope,epoch=revisionEpoch;
  const current=()=>scope&&scope===currentDesignerScope()&&$('cwProject')?.value===projectId&&
    button.isConnected&&epoch===revisionEpoch&&loadedRevisionSelected()&&designOrigin(state)?.job===job;
  if(!current()){status('اختر النسخة المطلوبة من جديد لتنزيل كتيّبها.',true);return;}
  if(!await conceptFiles(job)){status('لم يُنزَّل الملف.');return;}
  if(!current())return;
  const label=button.textContent;
  button.disabled=true;button.textContent='جارٍ إعداد الكتيّب…';button.setAttribute('aria-busy','true');
  try{
    // Photos may have finished since the last download. Never reuse a prior PDF.
    const d=await api({action:'designer_booklet',job_id:job});
    if(!current())return;
    const bytes=bytes64(d.data_base64);
    if(!d.ok||d.name!=='booklet.pdf'||(d.job_id&&d.job_id!==job)||
       new TextDecoder().decode(bytes.subarray(0,5))!=='%PDF-'||
       !new TextDecoder().decode(bytes.subarray(-1024)).includes('%%EOF'))throw new Error('Invalid booklet');
    const name=designerFileName({name:d.name,version:origin.version,project:fileProject()});
    download(bytes,name,'application/pdf');
    status(origin.direct?'نُزّل كتيّب البناء.':'نُزّل كتيّب البناء '+beforeEdits(origin));
  }catch(e){
    if(!current())return;
    more.open=true;
    status(fileReason(e,'تعذّر إعداد الكتيّب الآن.')+' أعد المحاولة أو نزّل المخططات من «ملفات للمهندس».',true);
  }finally{
    button.textContent=label;button.disabled=false;button.removeAttribute('aria-busy');
  }
}
function fileButtons(list,job,files,origin=null){
  const engineer=engineerIds();
  const named=files.filter(f=>DESIGN_FILES[f.filename]&&(engineer||!isEngineerFile(f.filename))).sort((a,b)=>Object.keys(DESIGN_FILES).indexOf(a.filename)-Object.keys(DESIGN_FILES).indexOf(b.filename));
  const images=files.filter(f=>/\.png$/i.test(f.filename||'')).sort((a,b)=>imageRank(a.filename)-imageRank(b.filename)||String(a.filename).localeCompare(String(b.filename)));
  let other=0;
  const fetchFile=f=>designerFile(job,f.file_id);
  // Saved as «ACS-<project>-V1-designer-plans.pdf» (L3-15): the project, the designer's
  // version, and «designer», apart from the approved set of step ٤.
  const save=async f=>{if(!await conceptFiles(job)){status('لم يُنزَّل الملف.');return;}const d=await fetchFile(f);const type=/\.pdf$/i.test(d.name)?'application/pdf':/\.png$/i.test(d.name)?'image/png':/\.json$/i.test(d.name)?'application/json':'application/octet-stream';
    const name=designerFileName({name:d.name,version:origin?.version??null,project:fileProject()});download(bytes64(d.data_base64),name,type);status('نُزّل الملف '+name+'.');};
  const data=files.filter(f=>ENGINEER_FILES[f.filename]).sort((a,b)=>Object.keys(ENGINEER_FILES).indexOf(a.filename)-Object.keys(ENGINEER_FILES).indexOf(b.filename));
  if(!named.length&&!images.length&&!data.length)return;
  let more;
  if(origin&&named.some(f=>f.filename==='plans.pdf')){
    const note=el('span','يجمع الكتيّب المخططات والصور المتاحة وتقرير التصميم إن وُجد.',list,'cw-muted');
    note.id='cwBookletIncludes';
    const b=el('button',origin.direct?'تنزيل كتيّب البناء PDF':'تنزيل كتيّب البناء PDF قبل التعديلات',list,'cw-primary');
    b.type='button';b.id='cwDesignerBooklet';b.setAttribute('aria-describedby','cwBookletIncludes cwDesignFilesWhat cwDesignFilesRef');
    b.addEventListener('click',()=>run(()=>saveBooklet(b,more,job,origin)));
  }
  if(origin&&named.some(f=>f.filename==='model.glb')){
    const v=el('button',origin.direct?'عرض المجسّم هنا':'عرض مجسّم المصمّم قبل التعديلات',list);
    v.type='button';v.addEventListener('click',()=>run(async()=>{if(await designerInStudio(job,origin))return;step(4);await showDesignerModel3D(job,origin);}));
  }
  if(origin||data.length){
    more=el('details',null,list,'cw-more cw-design-data');more.open=engineer&&!origin;
    el('summary','ملفات للمهندس',more);
    if(origin)el('p','رسومات المصمّم الأصلية غير مفحوصة. راجعها مع مهندس مرخّص.',more,'cw-muted');
  }
  const originals=origin?el('div',null,more,'cw-actions'):list;
  for(const f of [...named,...images]){
    const image=/\.png$/i.test(f.filename||'');
    const label=image?(designImageName(f.filename)||'صورة من التصميم '+(++other)):DESIGN_FILES[f.filename];
    const b=el('button',label+(engineer&&image?' · '+f.filename:''),originals);b.type='button';b.dataset.designFile=f.filename;
    if(origin&&f.filename==='report.md'){
      b.setAttribute('aria-controls','cwReportViewer');
      b.addEventListener('click',()=>run(async()=>{const d=await fetchFile(f);if($('cwDesignFiles')?.dataset.job===job)openReport(new TextDecoder('utf-8').decode(bytes64(d.data_base64)),b,origin.version??null);}));
      if(engineer){const raw=el('button','report.md (الملف كما كتبه المصمم)',originals);raw.type='button';raw.addEventListener('click',()=>run(()=>save(f)));}
      continue;
    }
    b.addEventListener('click',()=>run(()=>save(f)));
  }
  if(data.length){
    el('p','ملفات بيانات التصميم يقرؤها المهندس أو برامج التصميم، بالأسماء التي يذكرها تقرير التصميم.',more,'cw-muted');
    const row=el('div',null,more,'cw-actions');
    for(const f of data){const b=el('button',ENGINEER_FILES[f.filename]+(engineer?' · '+f.filename:''),row);b.type='button';b.dataset.designFile=f.filename;b.addEventListener('click',()=>run(()=>save(f)));}
  }
}
// The project's last failed job, from the server's state (live 2026-11-29: a
// paid hospital design failed, the page forgot its job id once it saw the
// failure, and the reopened project showed an empty brief, «مشروعك جاهز» and «لا
// يوجد مخطط بعد»): what failed, the plain reason, that nothing was saved and the
// earlier versions are intact, and the way on. A design's files stay downloadable.
const JOB_KINDS=['design','generate','read_plan','chat_edit'];
let lastFailure=null;
function failureWhen(at){
  const when=new Date(typeof at==='string'?at:NaN);
  if(Number.isNaN(when.getTime()))return '';
  return ' · '+dayText(at,WHEN);
}
function renderLastFailure(job){
  const card=$('cwLastFailure');if(!card)return;
  lastFailure=job&&typeof job.id==='string'&&JOB_KINDS.includes(job.kind)?job:null;
  card.hidden=!lastFailure||!!pendingJob;
  $('cwLastFailureFiles').replaceChildren();$('cwLastFailureFiles').hidden=true;
  if(card.hidden){delete card.dataset.job;delete card.dataset.code;return;}
  card.dataset.job=lastFailure.id;card.dataset.code=lastFailure.error_code||'';
  card.classList.toggle('cw-last-notice',isNotice(lastFailure));
  // FB-15: a draft saved for repair has its own card (failure-words.mjs).
  if(lastFailure.outcome==='needs_repair'&&repairCard(lastFailure,$,el,failureWhen(lastFailure.finished_at),issueNames)){syncFailureBrief();return;}
  $('cwLastFailureTitle').textContent=failureTitle(lastFailure)+failureWhen(lastFailure.finished_at);
  if($('cwLastFailureAdopt'))$('cwLastFailureAdopt').hidden=!proposedEdit(lastFailure);
  $('cwLastFailureReason').textContent=failureReason(lastFailure);
  $('cwLastFailureKept').textContent=state?.head?'لم تُحفظ نسخة جديدة، ونسخك السابقة كما هي.':'لم تُحفظ نسخة، ولم يتغير شيء في مشروعك.';
  $('cwLastFailureNext').textContent=failureNext(lastFailure,state);
  $('cwLastFailureRetry').textContent=retryLabel(lastFailure,state);
  syncFailureBrief();
  if(lastFailure.kind==='design'&&lastFailure.files===true)failureFiles(lastFailure.id).catch(()=>{});
}
// The brief the failed job was given, offered when the field holds another text: the
// owner's own words, without the lines the page added to the request (launch test
// round 3, L3-6: sixteen such lines came back in the box on another device).
function failureWords(){return typeof lastFailure?.brief==='string'?ownerWords(lastFailure.brief,fromList(lastFailure.requirements)).trim():'';}
function syncFailureBrief(){
  const button=$('cwLastFailureBrief');if(!button)return;
  const brief=failureWords();
  button.hidden=!brief||$('cwBrief').value.trim()===brief;
}
function restoreFailureBrief(){
  const brief=failureWords();
  if(!brief)return false;
  $('cwBrief').value=brief;$('cwBrief').dispatchEvent(new Event('input',{bubbles:true}));   // saved as the draft too
  syncFailureBrief();return true;
}
// Launch test round 3 (L3-6): a project whose first attempt failed opened on another
// device with every value the owner had confirmed empty (plot, storeys, flats, rooms,
// street, parking). With no saved version to open, the attempt's own words, rows and
// plot block fill step ١ as a version's do; a draft this browser kept still wins.
function failedAttempt(data){
  const job=lastFailure;
  if(!data||typeof data!=='object'||data.brief||job?.kind==='chat_edit'||!failureWords())return null;
  return {...data,brief:job.brief,requirements:Array.isArray(job.requirements)?job.requirements:[],
    plot_input:job.plot&&typeof job.plot==='object'&&!Array.isArray(job.plot)?job.plot:null};
}
async function failureFiles(job){
  const host=$('cwLastFailureFiles');
  let files,keep=false;try{const d=await api({action:'designer_files',job_id:job});files=d.files||[];keep=d.reimport===true;}
  catch(e){if(lastFailure?.id===job){host.replaceChildren();el('p','تعذّر جلب ملفات هذا التصميم الآن. حاول لاحقًا.',host,'cw-muted');host.hidden=false;}return;}
  if(lastFailure?.id!==job)return;
  host.replaceChildren();
  if(keep)recoverOffer(host,job);
  // Said from the files listed, never promised by the reason (live QA 2026-11-30: «والتقرير» with no report).
  const list=el('div',null,null,'cw-actions');list.setAttribute('role','group');list.setAttribute('aria-label','ملفات المحاولة الأخيرة');
  fileButtons(list,job,files);
  if(list.childElementCount){el('p','ملفات المصمم من هذه المحاولة محفوظة ومتاحة للتنزيل:',host,'cw-muted cw-last-failure-files-title');host.append(list);}
  host.hidden=!list.childElementCount&&!keep;
}
// Launch QA 2026-12-03: a villa the designer finished after 37 minutes was refused
// when ACS saved it (a door id written twice), and the card said «راجع وصفك ثم حاول
// مرة أخرى»: another paid design for one already drawn. A finished design whose
// building file we keep is saved as a version from that file with today's importer,
// checked like any version: no AI call. Offered first, above its files.
const RECOVER_NEXT='الخطوة التالية: احفظ التصميم كنسخة من ملف المصمم المحفوظ؛ لا يلزمك تغيير وصفك ولا تصميم جديد.';
function recoverOffer(host,job){
  const box=el('div',null,host,'cw-design-reimport cw-last-failure-recover');box.id='cwRecoverOffer';
  el('p','اكتمل هذا التصميم عند المصمم وملف المبنى محفوظ لدينا، وتعذّر حفظه نسخةً عند انتهائه. احفظه الآن نسخة تراجعها قبل الاعتماد. لا يُستدعى الذكاء الاصطناعي.',box,'cw-muted');
  const b=el('button','احفظ التصميم كنسخة',box,'cw-primary');b.type='button';b.id='cwRecoverDesign';b.dataset.mutate='';
  b.addEventListener('click',()=>run(()=>recoverDesign(job)));
  $('cwLastFailureNext').textContent=RECOVER_NEXT;
}
async function recoverDesign(job){
  if(pendingJob)throw new Error('احفظ التصميم بعد انتهاء المهمة الحالية.');
  const plan=(await api({action:'reimport_design',job_id:job,preview:true})).reimport||{};
  const later=Array.isArray(plan.later_edits)?plan.later_edits:[];
  const lost=later.map(e=>e.label).join('، ');
  const text='يُقرأ ملف المبنى الذي سلّمه المصمم في هذه المحاولة من ملفاتنا المحفوظة، ويُحفظ '+(plan.head?'نسخة جديدة فوق النسخة الحالية':'نسخة أولى لمشروعك')+' تراجعها قبل الاعتماد. لا يُستدعى الذكاء الاصطناعي.'
    +(later.length?' النسخة الجديدة من ملف المصمم وحده، فلا تحمل هذه التعديلات: '+lost+'. تبقى في سجل النسخ، وتستطيع إعادتها بالتعديل بالكتابة.':'');
  if(!await confirmPaid(text,'احفظ التصميم كنسخة','حفظ التصميم من ملفه المحفوظ؟')){status('لم يُحفظ التصميم، ولم يتغيّر شيء.');return;}
  const data=await api({action:'reimport_design',job_id:job,expected_head:plan.head??null,confirmed:true,later_edits:later.map(e=>e.revision_id)});
  if(data.unchanged){status(data.message||'لا تغيير.');return;}
  await refresh(data.head);
  status('حُفظ التصميم نسخة من ملف المصمم المحفوظ؛ راجعها قبل الاعتماد.'+(later.length?' لم تُنقل إليها تعديلاتك ('+lost+')؛ أعد ما تريده منها بالتعديل بالكتابة.':'')+' لم يُستدعَ مزود ذكاء اصطناعي.');
}
// On opening the project, the failed quick generation's own ways on: resuming its
// saved stages (paid, confirmed first), or the designer for a project too large.
function offerFailureActions(){
  const job=lastFailure;if(!job||pendingJob||job.kind==='design')return;
  if(job.can_resume===true){failedJob=job.id;failedCalls=Number.isInteger(job.provider_calls)?job.provider_calls:0;$('cwResumeJob').hidden=false;}
  if($('cwToDesigner'))$('cwToDesigner').hidden=!(job.beyond_quick===true&&state?.designer_enabled===true);
}
// «اعتمد المقاس المقترح»: the kept proposal saved as a new draft, no AI request.
async function adoptProposedSize(){
  const job=lastFailure;if(!proposedEdit(job))return;
  if(!state?.head)throw new Error('افتح آخر نسخة أولًا.');
  const ref=job.decision?.revision_id||state.head;
  if(state.head!==ref){await refresh();throw new Error('تغيّرت النسخة. راجع آخر مقاس قبل الاختيار.');}
  let data;
  try{
    data=await api({action:'adopt_proposed_size',job_id:job.id,expected_head:ref,confirmed:true,
      ...(job.decision?.id?{question_id:job.decision.id}:{})});
  }catch(e){if(e?.code==='STALE_REVISION')await refresh();throw e;}
  renderLastFailure(null);await refresh(data.revision_id);editMade(job.id,job.error_message);
  status('حُفظ المقاس المقترح نسخة جديدة دون طلب جديد للذكاء الاصطناعي. راجعه ثم اعتمده.');
}
function retryAfterFailure(){
  const job=lastFailure;if(!job)return;
  if(job.kind==='chat_edit'){step(3,{record:true});$('cwChat')?.focus();$('cwChatForm')?.scrollIntoView?.({block:'center',behavior:scrollMotion()});return;}
  step(1,{record:true});
  if(!$('cwBrief').value.trim())restoreFailureBrief();
  if(job.kind==='read_plan'){quickOpen(true);status(planUpload.reread());return;}
  if(designsAgain(job,state)&&$('cwDesigner')&&!$('cwDesigner').hidden){$('cwDesigner').scrollIntoView?.({block:'center'});$('cwDesignFull').focus();}
  else $('cwBrief').focus();
  status(retryStatus(job,state,{button:$('cwDesignFull')?.textContent,words:!!$('cwBrief').value.trim()}));
}
// The report on the page (ui/design-report.mjs), in this version's own words.
function openReport(source,opener,version=null){
  showReport($('cwReportViewer'),{text:ownerReport(source,{engineer:engineerIds(),ownerText,moduleWord,moduleCall:MODULE_CALL}),findings:state?.review_findings,opener,el,
    save:text=>{download(new TextEncoder().encode('\uFEFF'+text),designerFileName({name:'report.txt',version,project:fileProject()}),'text/plain;charset=utf-8');status('نُزّل التقرير نصًا.');}});
}
async function handleJob(job) {
  if(!job||job.id!==pendingJob)throw new Error('لم تصل حالة المهمة المطلوبة.');
  if(progressState?.unseen){progressState.unseen=false;try{const kept=JSON.parse(localStorage.getItem(jobKey()));if(kept?.jobId===job.id)localStorage.setItem(jobKey(),JSON.stringify({...kept,seen:true}));}catch(e){}}
  if(job.state==='SUCCEEDED'){
    tabNotice('✓ اكتملت المهمة');
    let used=Number.isInteger(job.provider_calls)&&job.provider_calls>0?(progressState?.read?' القراءات المستخدمة: ':' طلبات الذكاء الاصطناعي المستخدمة: ')+job.provider_calls+'.':'';
    const words=runWords?.end(true);let later=words==='changed'?CHANGED_AFTER:'';used+=later;
    stopProgress();
    const referenceRevision=typeof job.reference_revision_id==='string'&&job.reference_revision_id?job.reference_revision_id:null;
    // The measured comparison needs one recorded building type on both versions;
    // without it the server refuses it (R-20: a 400 after every job), so it is not asked.
    const referenceType=state?.revision_id===referenceRevision?packet?.scorecard?.typology:null;
    clearTimeout(pollTimer);pendingJob=null;try{localStorage.removeItem(jobKey());}catch(e){}
    $('cwRecoverJob').hidden=true;$('cwDismissJob').hidden=true;
    if(job.kind==='generate'||job.kind==='design')journey('plan_drawn',{surface:'workspace',kind:job.kind==='design'?'designer':'quick',project:projectId});
    else if(job.kind==='chat_edit')journey('saved',{surface:'workspace',kind:'save',project:projectId});
    await refresh(job.revision_id);editMade(job.id);
    // Live QA 2026-12-02 (P-7): this browser kept the id of a job that ended long
    // ago; on reopening it followed that job and opened its version (V2), not the
    // project's latest, and the written edit stayed locked («اختر آخر نسخة»). A
    // version that is no longer the latest is not opened in its place.
    // Started on another device: step 1 shows the words of the version it made, not an older draft of this one.
    if(words==='other'&&job.kind!=='chat_edit'&&state?.head===job.revision_id){
      const box=$('cwBrief').value.trim(),kept=hasDraft(draftKey());dropDraft(draftKey());fillBrief(state);
      if(kept&&box&&box!==$('cwBrief').value.trim()){later=OTHER_WORDS;used+=later;}
    }
    // The studio opens on the version left on screen.
    const stale=state?.head&&state.head!==job.revision_id;if(stale)await refresh();
    if(job.kind==='design')memberStudio.land();
    if(stale){
      status('فتحنا آخر نسخة من مشروعك'+(state?.history?.length?' (النسخة '+state.history.length+')':'')+'. المهمة السابقة انتهت وحُفظت نسختها في قائمة النسخ.');setBusy(false);return;
    }
    if(job.kind==='chat_edit'&&state?.revision_id===job.revision_id&&memberStudio.inspect().open){
      await showDraft(job.revision_id,true);
    }
    let comparisonShown=false;
    const comparable=!!referenceType&&referenceType!=='unknown'&&packet?.scorecard?.typology===referenceType;
    if(referenceRevision&&referenceRevision!==job.revision_id&&comparable){
      try{
        const data=await api({action:'compare',reference_revision_id:referenceRevision,target_revision_id:job.revision_id},true);
        showComparison(data);
        if([...$('cwCompareRevision').options].some(o=>o.value===referenceRevision))$('cwCompareRevision').value=referenceRevision;
        comparisonShown=true;
      }catch(e){}
    }
    const notes=job.kind==='design'?designNotices(job.notices):[];
    const hold=unproved()?' هذه نسخة مسودة. '+(graderVerdict()?.reasons[0]||''):'';
    // A plan read kept as a draft to correct (live 2026-11-30): said, not only in the assumptions.
    const draft=job.kind!=='design'&&(state?.planning_assumptions||[]).some(t=>typeof t==='string'&&t.includes('مسودة تحتاج تصحيحك'));
    if(draft){status('حُفظت قراءة مخططك كمسودة تحتاج تصحيحك: بعض الغرف قُصّت حيث تداخلت قراءتها، وأسماؤها في «افتراضات التصميم». صحّحها من محرر الغرف مقابل الأصل قبل الاعتماد.'+used);setBusy(false);return;}
    // Phone QA 2026-12-08 (FA-2): an edit that did only part of what was asked says
    // which rooms it left, and why (the version's first note, written by the server).
    const partial=job.kind==='chat_edit'?undonePart():null;
    if(partial){status('تم حفظ المخطط سحابيًا، لكن '+partial+' راجعه قبل الاعتماد.'+used);setBusy(false);return;}
    // An answer to a question of the review, written («نعم»): no request was made, and the version's last note says what was kept.
    const kept=job.kind==='chat_edit'&&job.provider_calls===0?(state?.planning_assumptions||[]).filter(t=>typeof t==='string'&&t.startsWith('سجّلنا جوابك')).pop():null;
    if(kept){status('حُفظت نسخة جديدة: '+kept+' لم يُستخدم أي طلب للذكاء الاصطناعي. راجعها قبل الاعتماد.'+used);setBusy(false);return;}
    if(job.kind==='chat_edit'&&state?.edit_preview&&state.revision_id===job.revision_id){
      status('تم حفظ المخطط كمسودة للنسخة '+packet.revision.version+'. '+fitoutText(state.edit_preview)+' راجعها قبل الاعتماد.'+used);
      setBusy(false);return;
    }
    // Show the actual approval decision alongside the reported differences.
    const unread=(state?.differences||[]).length;
    if(unread&&job.kind!=='chat_edit'){
      status(savedWithDifferences(unread,state.authority?.can_approve_concept!==true)+(notes.length?' وانتبه: '+notes.join(' '):'')+(job.kind==='design'?' وملفات التصميم (PDF وAutoCAD والمجسم والتقرير) في «ملفات التصميم».'+later:used)+hold);setBusy(false);return;
    }
    if(unread)used=' و'+waitingInApproval(unread)+used;
    if(hold&&job.kind==='design'){
      status('اكتمل التصميم الكامل وحُفظ كنسخة جديدة'+(notes.length?'، وقبل اعتماده انتبه: '+notes.join(' '):'.')+hold+' الملفات في «ملفات التصميم».'+later);
      setBusy(false);return;
    }
    status(job.kind==='design'?(notes.length?'اكتمل التصميم الكامل وحُفظ كنسخة جديدة، وقبل اعتماده انتبه: '+notes.join(' ')+' التفاصيل وملفاته في «ملفات التصميم».':'اكتمل التصميم الكامل وحُفظ كنسخة جديدة. راجعه واعتمده، وملفاته (PDF وAutoCAD والمجسم والتقرير) في «ملفات التصميم».')+later:(comparisonShown?'تم حفظ المخطط سحابيًا وعرض أثره المقاس من نسخة المصدر الدقيقة. راجعه قبل الاعتماد.':'تم حفظ المخطط سحابيًا. راجعه قبل الاعتماد.')+used);setBusy(false);return;
  }
  if(job.choice&&job.choice.kind==='generated_version'){
    // A newer revision landed while this paid job ran. Its result is kept apart:
    // never discarded, never written over the newer revision. The owner chooses.
    runWords?.end(true);stopProgress();clearTimeout(pollTimer);pendingJob=null;try{localStorage.removeItem(jobKey());}catch(e){}
    $('cwRecoverJob').hidden=true;$('cwDismissJob').hidden=true;$('cwResumeJob').hidden=true;
    if(job.choice.adopted_revision_id){hideChoice();await refresh(job.choice.adopted_revision_id);editMade(job.id);status(job.error_message);return;}
    await refresh();showChoice(job.id);
    status(job.error_message,true);return;
  }
  if(['FAILED','INTERRUPTED'].includes(job.state)){
    // A finished job holds nothing open: release the workspace at once instead
    // of asking the owner to find «إنهاء المتابعة». Only a resumable failure
    // keeps its id, for the paid «استئناف» action. The failure stays on the page
    // (and on any reopening: the server's state carries it, not this browser).
    // The job's own kind first (live QA 2026-12-02, A-3: an edit followed from
    // another device ended as «لم يكتمل التوليد السريع» with «راجع وصفك»).
    const kind=['design','generate','read_plan','chat_edit'].includes(job.kind)?job.kind:progressState?.kind||'generate';
    // A withheld result may consume the request and a refused start may
    // release it. Never show the pre-job balance as currently available.
    if(kind==='design'&&state?.designer_remaining!==undefined)invalidateTrialBalance();
    // FB-15: a quick generation whose draft its own review blocks (PLAN_NEEDS_REPAIR):
    // the draft is saved and opened, the card lists what blocks it; never «تم الحفظ».
    const repair=job.outcome==='needs_repair';
    if(job.decision?.state==='WAITING_FOR_DECISION')tabNotice('بانتظار اختيار المقاس');
    else{journey('failed',{surface:'workspace',code:job.error_code||job.state,project:projectId});tabNotice('! لم تكتمل المهمة');}
    stopProgress();clearTimeout(pollTimer);pendingJob=null;try{localStorage.removeItem(jobKey());}catch(e){}
    // The card's record, as last_failed_job gives it on reopening.
    const failed={id:job.id,kind,error_code:job.error_code,error_message:job.error_message,way:job.way,counted:job.counted,finished_at:new Date().toISOString(),
      can_resume:job.can_resume===true,beyond_quick:job.beyond_quick===true,files:job.files===true,brief:null,
      reference_revision_id:typeof job.reference_revision_id==='string'?job.reference_revision_id:null,provider_calls:job.provider_calls,
      outcome:typeof job.outcome==='string'?job.outcome:null,decision:job.decision,proposal:job.proposal&&typeof job.proposal==='object'?job.proposal:null,...(repair&&repairRecord(job))};
    if(job.state==='FAILED')renderLastFailure(failed);
    failedJob=job.can_resume===true?job.id:null;failedCalls=Number.isInteger(job.provider_calls)?job.provider_calls:0;
    $('cwRecoverJob').hidden=true;$('cwDismissJob').hidden=true;$('cwResumeJob').hidden=!failedJob;
    // Too large for the quick generator: a resume could never finish it.
    const toDesigner=job.beyond_quick===true&&state?.designer_enabled===true;$('cwToDesigner').hidden=!toDesigner;
    const reason=failureReason(failed),notice=isNotice(failed);
    // Said once (live QA 2026-11-30: «لم تُحفظ نسخة جديدة» twice in one line).
    const kept=/لم تُحفظ/.test(reason)?' نسخك السابقة كما هي.':' لم تُحفظ نسخة جديدة، ونسخك السابقة كما هي.';
    // Launch test round 4 (L3-14, 393 × 852 phone): a fresh edit's failure was said three
    // times, in the status line, the card and a banner over the plan. The card says it
    // with its way on; the line points to it, no banner opens, and the card is shown.
    // A full design keeps its own line and banner (the designer journey).
    const card=job.state==='FAILED'&&kind!=='design'&&!$('cwLastFailure').hidden;
    if(card){
      hideToast(false);
      status((proposedEdit(failed)?'لديك ':'')+failureTitle(failed)+'؛ السبب والخطوة التالية في البطاقة أدناه.',!notice,{toast:false});
      ($('cwStatus').closest('.cw-statusbar')||$('cwLastFailure')).scrollIntoView?.({block:'start',behavior:scrollMotion()});
    }
    else status(job.state==='INTERRUPTED'?'توقف الخادم أثناء المهمة. راجع قائمة النسخ؛ يمكنك إرسال الطلب مرة أخرى إن لم تظهر نسخة جديدة.':reason+kept+(kind==='design'?'':failureNext(failed,state).replace(/^الخطوة التالية:/,'')),!notice);
    if(kind==='design')freshTrialBalance().then(()=>{if(lastFailure?.id===job.id&&trialUsedUp(state))renderLastFailure(lastFailure);});
    if(repair)await refresh(job.revision_id).catch(()=>{}); // the draft, opened
    setBusy(false);return;
  }
  if(progressState){
    // The clock counts from the job's own start (launch test 2026-12-02: it restarted
    // on reopening): the server's created_at, never later than now.
    const created=Date.parse(job.created_at);
    if(Number.isFinite(created)&&(created<progressState.startedAt||!progressState.fromSubmission)){
      progressState.startedAt=Math.min(created,Date.now());progressState.fromSubmission=true;
      $('cwJobProgress').dataset.startedAt=String(progressState.startedAt);
      try{const stored=JSON.parse(localStorage.getItem(jobKey())||'null');if(stored?.jobId===job.id)localStorage.setItem(jobKey(),JSON.stringify({...stored,startedAt:progressState.startedAt,fromSubmission:true}));}catch(e){}
    }
    progressState.provider=job.provider;
    const sub=job.kind==='design'?designStepText(job.phase,job.progress):'';
    if($('cwJobStep')){$('cwJobStep').textContent=sub;$('cwJobStep').hidden=!sub;}
    const done=job.progress?.total&&Number.isInteger(job.progress.completed)?job.progress.completed:null;
    // The designer's minutes are worded on each tick (designerNote); other jobs count their groups.
    progressState.designMinutes=job.kind==='design'&&done!==null?done:null;
    progressState.note=done===null||job.kind==='design'?'':' اكتملت '+done+' من '+job.progress.total+' مجموعات في هذه المرحلة.';
  }
  progressPhase(job.phase||job.state,true);status('جارٍ إعداد المخطط. يمكنك مغادرة الصفحة والعودة لمتابعة المهمة نفسها.',false,{toast:false});
  schedulePoll(pollDelay(job,document.hidden));   // audit SC-08
}
// Audit UXD-07: a job that ends while this tab is in the background says so in the
// tab's title until the page is seen again (a design takes minutes; people switch tabs).
let tabTitle=null;
function tabNotice(text){
  const doc=globalThis.document;if(!doc?.hidden)return;
  if(tabTitle===null){tabTitle=doc.title;doc.addEventListener('visibilitychange',function seen(){if(doc.hidden)return;doc.title=tabTitle;tabTitle=null;doc.removeEventListener('visibilitychange',seen);});}
  doc.title=text+' — '+tabTitle;
}
// Launch test round 4 (L4-2): «وسّع المطبخ في الدور الأول إلى 4 × 3» spent a request
// on a storey of two flats' kitchens, and the reply asked which one. The page asks
// first, from the rooms the plan shows (core/chat-target.mjs), and sends nothing.
let chatAskSkip=false;
// The text of each written edit sent from this page, by its job: a note written on the model is in
// the version an edit made only when its words were really in that text (ui/shown-design.mjs).
// chatNamed: his text with a room's name completed below, and the text as he had it (asked).
// The box is emptied of a text that is now in a version: what he asks next is written after what
// is there (26 Dec 2026), and it would be sent, and paid for, again. What he typed meanwhile stays.
// An edit that did only part of it leaves the box and the notes as they are: he asks again for the part
// left. It is said in the first note of the version on screen, so this is called once that version is
// open, or, for a size he accepted, in what the card that offered it said.
const sentEdits=new Map(),UNDONE='لم يُنفَّذ كل طلبك: ';let chatNamed=null;
const undonePart=()=>(state?.planning_assumptions||[]).find(t=>typeof t==='string'&&t.startsWith(UNDONE));
function editMade(jobId,offer=''){
  const sent=sentEdits.get(jobId);if(!sent)return;
  sentEdits.delete(jobId);if(undonePart()||String(offer).includes(UNDONE))return;
  if($('cwChat').value.trim()===sent.text)$('cwChat').value='';
  window.ACS?.engineerNotesCarried?.(sent.asked);
}
function chatRooms(){
  return (packet?.projections||[]).filter(p=>!isRoofProjection(p)).flatMap(p=>(p.primitives||[]).map(item=>({level:p.level_index,name:roomLabel(item.label),rect:item.rect_xz_m})));
}
function hideChatAsk(){const box=$('cwChatAsk');if(box&&!box.hidden){box.hidden=true;$('cwChatAskOptions').replaceChildren();}}
function showChatAsk(ask,asked){
  $('cwChatAskText').textContent='«'+ask.phrase+'» '+ask.where+' أكثر من غرفة واحدة. أيها تقصد؟ اختر لنكتب اسمها في طلبك كما في المخطط، ثم أرسله. لم يُرسل شيء، ولم يُستخدم أي طلب للذكاء الاصطناعي.';
  const host=$('cwChatAskOptions');host.replaceChildren();
  for(const option of ask.options){
    const b=el('button',option.name,host);b.type='button';b.dataset.chatTarget='';
    b.addEventListener('click',()=>{$('cwChat').value=option.text;chatNamed={text:option.text.trim(),asked};hideChatAsk();$('cwChat').focus();});
  }
  const as=el('button','أرسله كما كتبته',host);as.type='button';
  as.addEventListener('click',()=>{chatAskSkip=true;hideChatAsk();$('cwChatForm').requestSubmit();});
  $('cwChatAsk').hidden=false;$('cwChatAsk').scrollIntoView?.({block:'nearest'});
}
function showChoice(jobId){const box=$('cwChoice');box.dataset.job=jobId;box.hidden=false;memberStudio.sync();}
function hideChoice(){const box=$('cwChoice');if(box){box.hidden=true;delete box.dataset.job;}}
function keepEdit(){hideChoice();status('أبقينا النسخة الحالية كما هي. نتيجة طلبك محفوظة، وتجدها في «نتائج محفوظة لم تُستخدم بعد».');return listGenerated();}
async function useGenerated(jobId){
  if(!jobId)throw new Error('اختر النتيجة المحفوظة من جديد.');
  if(!state)throw new Error('افتح المشروع أولًا.');
  const data=await api({action:'adopt_generated',job_id:jobId,expected_head:state.head??null,confirmed:true});   // null: his first version
  hideChoice();await refresh(data.revision_id);editMade(jobId);status(data.job.error_message);await listGenerated();
}
async function listGenerated(){
  const host=$('cwGeneratedVersions');if(!host)return;
  let data;try{data=await api({action:'generated_versions'});}catch(e){return;}
  const open=(Array.isArray(data?.versions)?data.versions:[]).filter(v=>typeof v?.job_id==='string'&&!v.adopted_revision_id);
  host.replaceChildren();host.hidden=!open.length;
  if(open.length)el('p','نتائج محفوظة لم تُستخدم بعد. استخدام إحداها يحفظها كنسخة جديدة دون طلب جديد للذكاء الاصطناعي، وتبقى النسخة الحالية في السجل.',host,'cw-muted');
  for(const v of open){const b=el('button','استخدام النتيجة المحفوظة',host);b.type='button';b.dataset.mutate='';b.addEventListener('click',()=>run(()=>useGenerated(v.job_id)));}
  memberStudio.sync();                 // the studio's panel says one waits
}
async function poll(){if(!pendingJob)return;const held=progressState?.unsent;try{
  await handleJob((await api({action:'job',job_id:pendingJob})).job);
  if(held&&!pendingJob)status($('cwStatus').textContent+UNSENT,$('cwStatus').classList.contains('bad'));   // whichever way it ended
}catch(e){if(progressState?.unseen&&START_TOLD.has(e.code))return unseenStart(e);progressPhase('UNKNOWN');if(e.code==='REVISION_NOT_FOUND')$('cwDismissJob').hidden=false;throw e;}}
// A start whose answer was lost, before the server has shown its job (startFate).
async function unseenStart(e){
  const p=progressState,id=pendingJob,edit=p.kind==='chat_edit',fate=startFate(p,e,Date.now());
  if(fate==='refused'){
    const what=edit?'التعديل':p.design?'التصميم':'التوليد';
    await refusedGeneration(e,what,' لم يبدأ '+what+' ولم يُحتسب عليك شيء.');offerAgain(p);return setBusy(busy);
  }
  if(fate!=='lost'){progressPhase(p.missing?'CHECKING':'ADMITTING');status(fate,false,p.told===fate?{toast:false}:{});p.told=fate;return schedulePoll(5000);}
  let saved=null;try{saved=JSON.parse(localStorage.getItem(jobKey()));}catch(err){}
  keepLost(jobKey(),{...p,failure:null,...(saved?.jobId===id?saved:{}),jobId:id,seen:false});
  stopProgress();clearTimeout(pollTimer);forgetOwnJob(id);pendingJob=null;$('cwRecoverJob').hidden=true;$('cwDismissJob').hidden=true;
  offerAgain(p);setBusy(busy);status(lostWords($(edit?'cwChat':'cwBrief').value.trim(),p.resumed&&!$('cwResumeJob').hidden),true);askAgain(1);
}
// The last failure and its ways on, the resume among them, after a start that came to nothing.
function offerAgain(p){if(!lastFailure)renderLastFailure(p.failure);offerFailureActions();}
// Asked about again, quietly for some minutes and before the next paid start: one request never becomes two.
async function arrivedAfterAll(){
  const key=jobKey(),lost=await arrivedStart(key,id=>fetchApi({action:'job',job_id:id}),
    job=>(lastFailure||progressState?.failure)?.id===job.id||!!state?.history?.some(v=>v.revision_id===job.revision_id));
  return key===jobKey()?lost:null;   // the session or the project may have ended meanwhile
}
function askAgain(n){setTimeout(async()=>{
  if(!lostStarts(jobKey()).length)return;
  try{const lost=!pendingJob&&!busy&&await arrivedAfterAll();if(lost&&!pendingJob&&!busy)return followLost(lost);}catch(e){}
  if(n<4)askAgain(n+1);
},n*15000);}
function followLost(lost,unsent=false){beginJob(lost.jobId,{...lost,unsent});$('cwRecoverJob').hidden=false;setBusy(busy);status(ARRIVED);schedulePoll(0);}
// Live 2026-11-29: the owner left Safari for a moment, online, and came back to
// «انقطع الاتصال»: iOS suspends a page in the background, cuts its request and
// fires its timeout late, and one failed check stopped the follow-up until a press.
// A passing failure (no answer, a timeout, 429, a 5xx) is now asked again by
// itself, soon and then less often; the page also asks at once when it is shown
// again, comes back from the cache or goes online. A refusal (401, 404…) still stops.
let pollFailures=0,polling=false;
function schedulePoll(delay){clearTimeout(pollTimer);pollTimer=setTimeout(autoPoll,delay);}
async function autoPoll(){
  if(!pendingJob||polling)return;
  polling=true;
  try{await poll();pollFailures=0;}
  catch(e){
    if(!pendingJob)return;
    if(!transientPoll(e)){status(ownerMessage(e?.code,e?.message,'تعذّر التحقق من حالة المهمة. اضغط متابعة المهمة.'),true);return;}
    pollFailures++;
    const lost=pollFailures>=6;progressPhase(lost?'OFFLINE':'RECONNECTING');
    if(lost||!progressState?.unseen)status(lost?'لا نصل إلى الخادم منذ دقائق. نعيد المحاولة تلقائيًا، ويمكنك الضغط على متابعة المهمة.':'جارٍ إعادة الاتصال بالخادم…',lost,{toast:pollFailures===6?null:false});
    schedulePoll(pollFailures===1?1500:Math.min(30000,4000*2**Math.min(pollFailures-1,3)));
  }
  finally{polling=false;}
}
function pollNow(){if(pendingJob&&progressState&&!busy){pollFailures=0;schedulePoll(0);}}
// The project's running job (started on another device, or before this page's
// storage was cleared) is followed on open and on «تحديث».
function followRunning(){
  const running=state?.running_job;
  if(pendingJob||typeof running?.id!=='string'||!running.id)return false;
  if(running.kind==='read_brief'&&state.reading_facts===true)return false;   // «فهمنا من وصفك» follows its own reading
  const at=Date.parse(running.created_at),known=Number.isFinite(at)&&at<=Date.now();
  // The description it was given comes back to an empty box (launch test 2026-12-02).
  const box=$('cwBrief');
  if(typeof running.brief==='string'&&running.brief&&box&&typeof box.value==='string'&&!box.value.trim()&&running.kind!=='chat_edit'){
    box.value=ownerWords(running.brief,state.reading_facts===true);box.dispatchEvent(new Event('input',{bubbles:true}));
  }
  // Counted from when the job started, on any device (launch test 2026-12-02).
  beginJob(running.id,{startedAt:known?at:Date.now(),fromSubmission:known,design:running.design===true,
    ...(['design','generate','read_plan','chat_edit'].includes(running.kind)?{kind:running.kind}:{})});
  $('cwRecoverJob').hidden=false;return true;
}
// A control the page shows at once (a failure card's button) moved whole above
// the open banner, at once: the page keeps room for it (cw-toast-open).
function clearOfBanner(node){
  const box=$('cwToast');if(!box||box.hidden!==false||typeof node?.getBoundingClientRect!=='function')return;
  let r=node.getBoundingClientRect();if(!r.height)return;
  if(r.top<0||r.top>=innerHeight){node.scrollIntoView?.({block:'center',behavior:'auto'});r=node.getBoundingClientRect();}
  const top=box.getBoundingClientRect().top;
  if(r.bottom>top-8)root.scrollBy?.({top:Math.ceil(r.bottom-top+8),behavior:'auto'});
}
// Live 2026-11-30: an Arabic name came out as «download», no extension (ui/file-names.mjs).
// The project's name in every saved file (L3-15): «ACS-qyas-alada-fila-3-V1-…».
// Round 5: the project's own Arabic name where the browser keeps it, else in Latin letters (ui/file-names.mjs).
function fileProject(){const o=$('cwProject')?.selectedOptions?.[0];return projectName(o?.dataset?.name??o?.textContent??'',projectId);}
function download(bytes,name,type){const url=URL.createObjectURL(new Blob([bytes],{type}));const a=el('a',null,document.body);a.href=url;a.download=savedFileName(name);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),DOWNLOAD_KEEP_MS);}
// Audit FA-06/PERF-05: a delivered design file never changes, so the page keeps the ones it
// fetched (by job and file, the same request shared) and the next open or download of the model
// needs no new transfer. The latest only, up to 64 MB; forgotten on «خروج».
const designerFiles=new Map(),DESIGNER_KEEP=64*1048576;
function designerFile(job,fileId){
  const key=job+'/'+fileId,kept=designerFiles.get(key)||{size:0};
  designerFiles.delete(key);designerFiles.set(key,kept);
  kept.p||=api({action:'designer_file',job_id:job,file_id:fileId}).then(d=>{
    kept.size=String(d?.data_base64||'').length;let total=0;
    for(const [k,v] of [...designerFiles].reverse())if(v.size&&total+v.size>DESIGNER_KEEP)designerFiles.delete(k);else total+=v.size;
    return d;},e=>{if(designerFiles.get(key)===kept)designerFiles.delete(key);throw e;});
  return kept.p;
}
// Launch audit (the approved model furnished): the approved version's own model (building JSON,
// the «model» file: the version's canonical model, checked against its receipt as every file is),
// which the 3D viewer furnishes its rooms from. Asked for by the viewer only after its first
// frames (options.loadBuilding), so the model never waits on it; null when it does not come, is
// not this version's, cannot be read, or the member has moved on meanwhile: no furniture then.
async function approvedBuilding(revisionId,revision,current){
  try{
    const data=await api({action:'artifact',format:'model',revision_id:revisionId});
    if(!current())return null;
    const bytes=bytes64(data.data_base64);
    await verifyArtifactDelivery(data,bytes,'model',revision,null);
    if(!current())return null;
    return approvedModel(bytes);
  }catch(error){return null;}
}
// QA E-4 (2026-11-29): SVG and DXF also come with every floor in one file
// («كل الأدوار»): the SVG stacks the sheets, the DXF puts each floor on its own
// L0-/L1- layers. The single-floor file of the floor on screen stays as it was.
// Approved versions whose compact 3D file the viewer could not read here and whose
// legacy file it could: this page asks for the legacy file of those from then on, so a
// reopening does not compile and fetch both again.
const legacyLayoutRead=new Set();
async function exportFile(format, display=false, allLevels=false){
  const revisionId=state?.revision_id, epoch=revisionEpoch;
  if(!revisionId)return;
  // A one-level SVG or DXF is the level chosen beside the downloads, not the one last
  // viewed in the hidden review step (owner's phone, 2026-12-08: every one came out L0).
  const picked=['svg','dxf'].includes(format)&&$('cwExportLevel')?.options?.length?$('cwExportLevel').value:$('cwLevel').value;
  const levelIndex=allLevels&&['svg','dxf'].includes(format)?'all':packet.projections[Number(picked)||0].level_index;
  if(display)clearViewer();
  const viewEpoch=viewerEpoch;
  const current=()=>revisionEpoch===epoch&&state?.revision_id===revisionId&&(!display||(viewerEpoch===viewEpoch&&activeStep===4));
  // «عرض المجسّم» (owner 2026-12-17, one engine): the approved version in the studio on this page,
  // from this same checked file; the viewer below is its fallback. One held already shows again.
  const studio=display==='studio';
  if(studio&&memberStudio.reopen(revisionId))return;
  const building=studio?approvedBuilding(revisionId,packet.revision,current):null;
  // The file and its receipt, checked against the chosen version; null when the member
  // has moved on meanwhile. Only the 3D view ever names a layout, and only "legacy".
  const fetchFile=async layout=>{
    const data=await api({action:'artifact',format,revision_id:revisionId,level_index:levelIndex,...(layout?{layout}:{})}).catch(e=>{if(e&&typeof e==='object')e.format=format;throw e;});
    if(!current())return null;
    const bytes=bytes64(data.data_base64);
    await verifyArtifactDelivery(data, bytes, format, packet.revision, levelIndex);
    return current()?{data,bytes,layout}:null;
  };
  let file=await fetchFile(display&&legacyLayoutRead.has(revisionId)?'legacy':null);
  if(!file)return;
  const {data,bytes}=file;
  if(studio&&await memberStudio.approved({bytes,receipt:data.receipt,revisionId,building,revisionBrief:state?.brief,version:packet.revision.version,current,retry:()=>runFree(()=>exportFile('gltf',true))}))return;
  if(display){
    const host=$('cwViewer');host.hidden=false;
    // planNorthDeg: the sheets' north (round 5), for the marker in the views from above;
    // stillName: its picture «ACS-<project>-V7-لقطة.png» (ui/file-names.mjs), not «acs-لقطة.png».
    const stillName=exportFileName({format:'png',version:packet.revision.version,project:fileProject()});
    const revision=packet.revision;
    const show=file=>showApprovedGLTF(host,file.bytes,revisionId,{isCurrent:current,projections:packet.projections,planNorthDeg:packet.plan_north_deg,stillName,receipt:file.data.receipt,assumptions:state?.planning_assumptions,streets:state?.plot_rules?.streets,roomSizes:state?.room_sizes?.clear,roomShapes:state?.room_sizes?.shape,
      // the plot rules of this revision (current() holds it): the street is drawn only where they state one
      revisionBrief:state?.brief,plotRules:state?.plot_rules,
      // the model's tools under it (ui/model-tools.mjs, owner 2026-12-10), view only: notes go to
      // «تعديل بالكتابة» unsent (carryNotes), and the version's model file downloads as any file
      tools:{key:revisionId,city:state?.brief_program?.city,notes:text=>carryNotes(text),download:()=>run(()=>exportFile('model'))},
      // the version's own model, for its rooms' furniture (presentation only), when the viewer asks
      loadBuilding:()=>building||approvedBuilding(revisionId,revision,current),
      onSelectObject:selection=>{if(current())selectApprovedObject(selection);},
      onFailure:message=>{if(current()){status(message,true);host.hidden=false;showViewerFallback(host,message);}}});
    try{
      let dispose;
      try{dispose=await show(file);}
      catch(error){
        // The compact 3D file the viewer could not read: once, the same approved version
        // in the legacy file layout. No new design, no new version. When that file does
        // not arrive (the delivery limit, the network, a server that predates the
        // layouts) the member is told what the reading said, with the plan beside it.
        if(!current()||error?.code!=='MODEL_UNREADABLE'||file.layout==='legacy')throw error;
        file=await fetchFile('legacy').catch(()=>{throw error;});
        if(!file)return;
        dispose=await show(file);
        legacyLayoutRead.add(revisionId);
      }
      if(!current()){dispose?.();return;}
      viewerDispose=dispose;host.dataset.revision=revisionId;$('cwShow3D').hidden=true;photoreal(host,'approved',revisionId);
      status('هذا مجسّم النسخة المعتمدة نفسها. الإضاءة والخامات للعرض فقط ولا تغيّر المخطط.');
    }catch(error){
      if(current()){showViewerFallback(host,ownerMessage(error?.code,error?.message,'تعذّر عرض المجسّم على هذا الجهاز.'));throw error;}
    }
  }else{
    // One file per tap, named in ASCII with its extension: «ACS-V7-L0.svg»,
    // «ACS-V7-plan-all-floors.pdf» (live 2026-11-30: «مخطط-الدور-الأرضي-V7.svg» was
    // saved as «download», no extension; ui/file-names.mjs). The receipt manifest is
    // an engineer file (engineer view on).
    const ext=(String(data.filename||'').match(/\.[A-Za-z0-9]{1,8}$/)||['.'+format])[0];
    // Round 5: Arabic words where the name is Arabic («…-V7-مخطط-الدور-الأرضي.svg»); a roof deck's sheet is «مخطط-السطح».
    const roof=levelIndex!=='all'&&packet.projections.some(p=>p.level_index===levelIndex&&isRoofProjection(p));
    const name=exportFileName({format,version:packet.revision.version,level:levelIndex,ext,roof,project:fileProject(),floor:Number.isInteger(levelIndex)?levelName(levelIndex,packet.projections):''});
    download(bytes,name,data.mime);
    // Owner 2026-11-29: the receipt was downloaded right after the file, so a phone
    // showed this JSON instead of the PDF, its Arabic garbled. It is now asked for
    // on its own, from «ملفات للمهندس», in UTF-8.
    const receipt=$('cwReceiptDownload');
    if(receipt){receipt.hidden=!data.receipt;receipt.onclick=()=>download(JSON.stringify(data.receipt,null,2),name.slice(0,-ext.length)+'-'+fileWord('manifest')+'.json','application/json;charset=utf-8');}
    // Review #11: what the IFC does not carry of the site, in the receipt's Arabic lines; the OBJ's too.
    const left=(format==='ifc'||format==='obj')&&Array.isArray(data.receipt?.losses)?data.receipt.losses.map(l=>l?.message_ar).filter(t=>typeof t==='string'&&t.length<=300).slice(0,6):[];
    status('تم تنزيل الملف: '+name+(left.length?' — '+left.join(' '):''));
  }
}
// Engineer notes arrive as text in «تعديل بالكتابة» (step ٣): nothing is sent until the owner
// presses send and confirms its cost, as for any written edit. What he wrote there stays, with the
// notes after it (they used to take its place). whole: the studio's list, carried whole each time,
// takes the place of the list it carried before.
let carriedNotes='';
function carryNotes(text,whole=false){
  const version=packet?.revision?.version,box=$('cwChat'),notes=String(text).trim();
  step(3);
  const own=(whole&&carriedNotes?box.value.replace(carriedNotes,()=>''):box.value).trim();
  box.value=own?own+'\n'+notes:notes;if(whole)carriedNotes=notes;
  $('cwChatForm').scrollIntoView({block:'center'});box.focus({preventScroll:true});
  const long=box.maxLength>0&&box.value.length>box.maxLength?' النص '+box.value.length+' حرف والحد '+box.maxLength+'، فاختصره قبل الإرسال.':'';
  status((headRevisionSelected()?'النسخة '+version+' كما هي. ملاحظاتك من أدوات المجسّم مكتوبة في «تعديل بالكتابة»: راجعها ثم أرسلها إن أردت؛ لم يُرسل شيء بعد.':'النسخة '+version+' كما هي. ملاحظاتك مكتوبة في «تعديل بالكتابة»، والتعديل يكون على آخر نسخة: اخترها ثم أرسل.')+long,false,{toast:true});
}
function showViewerFallback(host,message,retryView=()=>exportFile('gltf',true),source=''){
  host.replaceChildren();const panel=el('div',null,host,'cw-viewer-fallback');
  el('h3','المخطط محفوظ — عرض المجسّم غير متاح',panel);if(source)el('p',source,panel);el('p',message,panel);
  if($('cwPlan')){const plan=$('cwPlan').cloneNode(true);plan.removeAttribute('id');plan.querySelectorAll('[tabindex]').forEach(n=>n.removeAttribute('tabindex'));panel.append(plan);}
  const back=el('button','متابعة المخطط ثنائي الأبعاد',panel);back.type='button';back.addEventListener('click',()=>step(3));
  const retry=el('button','إعادة محاولة عرض المجسّم',panel);retry.type='button';retry.addEventListener('click',()=>run(retryView));
}
// Launch test 2026-12-06 (L3-16): 47 bare names, six the same, no date or state. Each
// project shows the state of its latest version and the day it last changed; where two
// share a name, the time too. That is the option's label: its text stays the name,
// which the rest of the page reads (deletion, the model tools, saved file names).
const PROJECT_STATE={APPROVED:'نسخة معتمدة تخطيطيًا',DRAFT:'مسودة',EMPTY:'بلا مخطط بعد'};
// Final audit 2026-12-11 (UX-7): a closed picker showed the whole label and cut it mid-word,
// a time too («… 11 ديسمبر في 39»). The chosen entry shows its short label (the project's
// name; «النسخة N» and its state), which the badge above the steps repeats; the others keep
// their full label in the open list.
function compactChosen(select){
  for(const o of select?.options||[]){const full=o.dataset.full??o.textContent;o.label=o.value===select.value&&o.dataset.short?o.dataset.short:full;}
}
function projectOptionLabel(p,twin=false){
  const parts=[String(p?.name??'')],word=PROJECT_STATE[p?.state];if(word)parts.push(word);
  if(p?.shared)parts.push('مشارك معك');   // owner's phone 2026-12-08: another account's project
  const at=new Date(typeof p?.updated_at==='string'?p.updated_at:typeof p?.created_at==='string'?p.created_at:NaN);
  if(!Number.isNaN(at.getTime()))try{parts.push(at.toLocaleString('ar-u-nu-latn',twin?{day:'numeric',month:'long',hour:'2-digit',minute:'2-digit'}:{day:'numeric',month:'long'}));}catch(e){}
  return parts.join(' · ');
}
// Launch test round 4 (L4-8): the picker said «… · بلا مخطط بعد» after V1 was saved,
// until a reload. The open project's entry follows its versions as they are saved.
function syncProjectOption(){
  const o=[...($('cwProject')?.options||[])].find(option=>option.value===projectId);
  if(!o||!state||typeof o.dataset.name!=='string')return;
  const now=!state.head?'EMPTY':state.head===state.baseline?'APPROVED':'DRAFT',head=state.head||'';
  if(o.dataset.head===undefined){o.dataset.head=head;if(o.dataset.state===now)return;}   // the list's own word on it
  if(o.dataset.state===now&&o.dataset.head===head)return;
  const changed=o.dataset.head!==head;o.dataset.head=head;
  o.dataset.state=now;if(changed)o.dataset.updatedAt=new Date().toISOString();
  o.dataset.full=projectOptionLabel({name:o.dataset.name,state:now,updated_at:o.dataset.updatedAt,shared:o.dataset.shared==='true'},o.dataset.twin==='true');
  compactChosen($('cwProject'));
}
async function projectList(){
  const s=await window.ACS_AUTH.freshSession();if(!s)return;
  const data=await window.ACS_AUTH.acsFetchJSON('/v1/auth/projects',{action:'list'},s.access_token);
  const named=new Map();for(const p of data.projects)named.set(p.name,(named.get(p.name)||0)+1);
  $('cwProject').replaceChildren();
  for(const p of data.projects){const o=el('option',p.name,$('cwProject'));o.value=p.id;o.dataset.name=p.name;o.dataset.short=p.name;o.dataset.full=projectOptionLabel(p,named.get(p.name)>1);
    o.dataset.state=String(p.state||'');o.dataset.twin=String(named.get(p.name)>1);o.dataset.shared=String(p.shared===true);if(typeof p.updated_at==='string')o.dataset.updatedAt=p.updated_at;}
  $('cwProject').value=projectId;compactChosen($('cwProject'));syncProjectOption();
}
function mount(){
  Object.assign(issueNames,TRANSCRIPTION.issues); // names of the upload transcription findings
  if(root)return;
  root=el('main',null,document.body);root.id='designWorkspace';root.setAttribute('aria-label','مساحة تصميم المشروع');
  root.innerHTML=`
  <a id="cwSkip" class="acs-skip" href="#designWorkspace">تخطّي إلى الخطوة الحالية</a>
  <header class="cw-top"><div><span class="cw-brand" lang="en">ACS Cube</span><div class="cw-muted">استوديو البناء</div></div><div class="cw-toolbar"><label for="cwProject">المشروع</label><select id="cwProject" aria-label="المشروع الحالي"></select><button id="cwNewProject" type="button">مشروع جديد</button><button id="cwLogout" type="button">خروج</button><button id="cwSettingsToggle" type="button" aria-expanded="false" aria-controls="cwSettings" aria-label="بياناتك: نسخة منها أو حذفها" title="بياناتك: نسخة منها أو حذفها">⋯</button></div></header>
  <p id="cwLoading" class="cw-loading-note" role="status">جارٍ فتح مشروعك ونسخه المحفوظة…</p>
  <form id="cwNewProjectForm" hidden class="cw-card"><label for="cwProjectName">اسم المشروع الجديد</label><input id="cwProjectName" maxlength="200" required><div class="cw-actions"><button type="submit" data-mutate class="cw-primary" aria-describedby="cwNewProjectWhy">إنشاء المشروع</button><button id="cwCancelProject" type="button">إلغاء</button></div><p id="cwNewProjectWhy" class="cw-muted" role="status" hidden></p></form>
  <section id="cwSettings" hidden class="cw-card cw-settings" aria-labelledby="cwSettingsTitle"><h2 id="cwSettingsTitle">بياناتك: نسخة منها أو حذفها</h2><div><h3>نسخة من بياناتك</h3><p class="cw-muted">ملف واحد بحسابك ومشاريعك ونسخها واعتماداتها. الملفات المرفوعة والرسومات والصور تُنزَّل من صفحة كل مشروع.</p><button id="cwExportData" type="button">نزّل نسخة من بياناتي</button></div><p class="cw-muted">لا شيء يُحذف إلا بعد تأكيدك في الخانة الخاصة به.</p>
  <div id="cwRenameZone"><h3>اسم المشروع</h3><label for="cwRenameName">الاسم الجديد</label><input id="cwRenameName" maxlength="200" autocomplete="off"><button id="cwRenameProject" type="button">احفظ الاسم</button></div>
  <p id="cwSharedProject" class="cw-muted" hidden>هذا المشروع شاركه معك مالكه، فلا يحذفه إلا هو.</p>
  <div class="cw-danger-zone" id="cwDeleteProjectZone"><h3>حذف هذا المشروع</h3><p class="cw-muted">يُحذف المشروع <strong id="cwDeleteProjectName"></strong> بكل نسخه واعتماداته وملفاته المرفوعة نهائيًا، ولا يمكن استرجاعه.</p>
  <label class="cw-check"><input type="checkbox" id="cwDeleteProjectConfirm"> أفهم أن حذف المشروع نهائي</label><button id="cwDeleteProject" type="button" class="cw-danger" disabled>احذف المشروع نهائيًا</button></div>
  <div class="cw-danger-zone"><h3>حذف حسابي</h3><p class="cw-muted">يُحذف حسابك وكل مشاريعك وملفاتها نهائيًا، ولن تستطيع الدخول به مجددًا.</p>
  <label for="cwDeleteAccountWord">للتأكيد اكتب كلمة: حذف</label><input id="cwDeleteAccountWord" autocomplete="off" maxlength="10"><button id="cwDeleteAccount" type="button" class="cw-danger" disabled>احذف حسابي وكل مشاريعي</button></div>
  <div class="cw-actions"><button id="cwCloseSettings" type="button">إغلاق</button></div></section>
  <h1 class="cw-sr">خطوات مشروعك</h1>
  <nav class="cw-steps" aria-label="خطوات المشروع"><ol><li><button type="button" data-step="1" aria-current="step"><span class="cw-step-n" aria-hidden="true">1</span><span class="cw-step-t">الوصف</span></button></li><li><button type="button" data-step="2"><span class="cw-step-n" aria-hidden="true">2</span><span class="cw-step-t">التصميم</span></button></li><li><button type="button" data-step="3"><span class="cw-step-n" aria-hidden="true">3</span><span class="cw-step-t">المراجعة</span></button></li><li><button type="button" data-step="4"><span class="cw-step-n" aria-hidden="true">4</span><span class="cw-step-t">ثلاثي الأبعاد</span></button></li></ol><span id="cwVersionBadge" class="cw-badge">جارٍ فتح المشروع</span></nav>
  <div id="cwLeftRunning" class="cw-left-running" role="note" hidden></div>
  <div class="cw-statusbar"><div id="cwStatus" class="cw-status" role="status" aria-live="polite"></div><div class="cw-status-actions"><button id="cwRetryOpen" type="button" hidden>أعد فتح المشروع</button><button id="cwRecoverJob" type="button" hidden>متابعة المهمة</button><button id="cwDismissJob" type="button" hidden>إنهاء المتابعة والسماح بطلب جديد</button><button id="cwReload" type="button" class="cw-quiet" title="تحديث المشروع" aria-label="تحديث المشروع"><span aria-hidden="true">↻</span> تحديث</button></div></div>
  <section id="cwLastFailure" class="cw-card cw-last-failure" role="group" aria-labelledby="cwLastFailureTitle" hidden><h2 id="cwLastFailureTitle"></h2><p id="cwLastFailureReason"></p><p id="cwLastFailureKept"></p><p id="cwLastFailureNext" class="cw-last-failure-next"></p><div id="cwLastFailureFiles" hidden></div><div class="cw-actions"><button id="cwLastFailureAdopt" type="button" class="cw-primary" hidden>اعتمد المقاس المقترح</button><button id="cwLastFailureRetry" type="button" class="cw-primary">العودة إلى الوصف</button><button id="cwLastFailureBrief" type="button" hidden>ضع وصف المحاولة في خانة الوصف</button></div></section>
  <div id="cwToast" class="cw-toast" hidden><p id="cwToastText"></p><button id="cwToastClose" type="button" aria-label="إغلاق التنبيه" title="إغلاق"><span aria-hidden="true">×</span></button><button id="cwToastGo" type="button" hidden></button></div>
  <section id="cwChoice" class="cw-card" role="group" aria-labelledby="cwChoiceTitle" hidden><h2 id="cwChoiceTitle">أي نسخة تريد اعتمادها؟</h2><p class="cw-muted">النسخة الأحدث هي الحالية الآن. نتيجة طلبك بُنيت على النسخة التي قبلها، فليس فيها ما حُفظ بعدها. ما لا تختاره يبقى محفوظًا، ولن يُحسب طلب جديد.</p><div class="cw-actions"><button id="cwKeepEdit" type="button">الإبقاء على النسخة الحالية</button><button id="cwUseGenerated" type="button" class="cw-primary">استخدام نتيجة طلبي</button></div></section>
  <div id="cwGeneratedVersions" class="cw-card" hidden></div>
  <section id="cwJobProgress" class="cw-card cw-job-progress" aria-label="متابعة إعداد المخطط" hidden><strong id="cwJobPhase" role="status" aria-live="polite"></strong><p id="cwJobStep" class="cw-job-step" aria-live="polite" hidden></p><progress id="cwJobActivity" aria-label="جارٍ تنفيذ المهمة"></progress><output id="cwJobElapsed" aria-live="off"></output><p id="cwJobHeartbeat" class="cw-muted" aria-live="off"></p><p class="cw-muted">يمكنك إغلاق الصفحة والعودة؛ نتابع المهمة نفسها ويظهر المخطط عند اكتماله.</p></section>
  <section data-step-panel="1"><form id="cwBriefForm" class="cw-card cw-form" novalidate><h2>صف مشروعك</h2><label for="cwType">نوع المبنى</label><select id="cwType"><option value="residential">سكني / عمارة / فيلا</option><option value="warehouse">مستودع / صناعي</option></select><label for="cwBrief">الوصف</label><p id="cwBriefRunning" class="cw-brief-running" role="status" hidden></p><textarea id="cwBrief" rows="6" maxlength="58000" placeholder="مثال: فيلا من دورين على أرض 20 × 30 م، أربع غرف نوم ومجلس قريب من المدخل…"></textarea><div class="cw-fields"><div><label for="cwWidth">عرض الأرض (م)</label><input id="cwWidth" type="text" inputmode="decimal" autocomplete="off" placeholder="غير محدد"></div><div><label for="cwDepth">عمق الأرض (م)</label><input id="cwDepth" type="text" inputmode="decimal" autocomplete="off" placeholder="غير محدد"></div><div><label for="cwLevels">عدد الأدوار</label><input id="cwLevels" type="text" inputmode="numeric" autocomplete="off" placeholder="غير محدد"></div></div><details id="cwBriefMore" class="cw-more"><summary>تفاصيل إضافية (اختياري)</summary><div id="cwBriefMoreBody"><h3>متطلبات تريد التحقق منها</h3><p class="cw-muted">أعداد أو مساحات أو مقاسات غرف صافية (العرض × العمق). اكتب بقية القيود في الوصف.</p><div class="cw-table-wrap"><table class="cw-req-table"><thead><tr><th>المتطلب</th><th>الاستخدام</th><th>القيمة</th><th></th></tr></thead><tbody id="cwRequirements"></tbody></table></div><button id="cwAddRequirement" type="button">+ إضافة متطلب</button></div></details><label class="cw-check"><input id="cwConfirmed" type="checkbox">راجعت الوصف والأرقام، وأؤكد استخدامها في التصميم.</label><button type="submit" class="cw-primary cw-next">التالي: اختيار التصميم <span aria-hidden="true">←</span></button></form></section>
  <section data-step-panel="2" hidden><div class="cw-card cw-step-intro"><h2>اختر بديلًا</h2><p class="cw-muted">كل بديل يرتّب غرفك بطريقة مختلفة. اختر واحدًا لنصمّمه لك.</p><p class="cw-muted cw-paid-note">يبدأ البديل بعد تأكيدك، ويستغرق من دقيقتين لمبنى صغير إلى نحو ربع ساعة لمبنى من ثلاثة أدوار، مجانًا في الفترة التجريبية. يشمل التصميم الكامل المخططات والمجسّم.</p><p id="cwDesignerHint" class="cw-muted" hidden>هذه البدائل توزّع الغرف بعدد محدود من طلبات الذكاء الاصطناعي تراه قبل البدء. للمستودعات والمشاريع الكبيرة، أو إذا أردت مخطط موقع ومقاطع ومجسمًا بالتجهيزات، اضغط «صمّم المشروع بالكامل» في خطوة الوصف.</p></div><div id="cwDesignStart" class="cw-card cw-notice" hidden><h2>لم يبدأ التصميم بعد</h2><p>اكتب وصف مشروعك في «الوصف» ثم اضغط «صمّم المشروع بالكامل». يصمّمه الذكاء الاصطناعي ويحفظه كنسخة تراجعها وتعتمدها في «المراجعة».</p><div class="cw-actions"><button id="cwDesignStartBrief" type="button" class="cw-primary">ارجع إلى الوصف</button><button id="cwDesignStartQuick" type="button" class="cw-quiet">بدائل سريعة للسكني والمستودعات (متقدم)</button></div></div><div id="cwDesignDone" class="cw-card cw-notice" role="status" hidden><h2>التصميم الكامل جاهز</h2><p id="cwDesignDoneText"></p><div class="cw-actions"><button id="cwDesignDoneReview" type="button" class="cw-primary">مراجعة التصميم</button><button id="cwQuickOptions" type="button" class="cw-quiet" aria-expanded="false">بدائل سريعة أخرى (نسخة جديدة)</button></div></div><div class="cw-options"><article class="cw-card cw-option"><span class="cw-option-code">A</span><h2>استثمار المساحة</h2><p>تركيز على توزيع البرنامج المطلوب ضمن الأبعاد والقيود.</p><button data-option="A" data-mutate>توليد البديل A</button></article><article class="cw-card cw-option"><span class="cw-option-code">B</span><h2>وضوح الحركة</h2><p>تركيز على العلاقات بين الفراغات وقرب الأنشطة المرتبطة.</p><button data-option="B" data-mutate>توليد البديل B</button></article><article class="cw-card cw-option"><span class="cw-option-code">C</span><h2>المرونة والفصل</h2><p>تركيز على فصل الاستخدامات ومرونة التوسع المطلوبة.</p><button data-option="C" data-mutate>توليد البديل C</button></article></div><details id="cwGenerationSettings" class="cw-more"><summary>خيارات متقدمة</summary><label for="cwBudget">أقصى عدد لطلبات الذكاء الاصطناعي</label><select id="cwBudget"><option value="3">حتى 3 طلبات</option><option value="6">حتى 6 طلبات</option><option value="10">حتى 10 طلبات</option><option value="12" selected>حتى 12 طلبًا</option></select><p class="cw-muted">يحتاج كل دور نحو طلبين، وقد تلزم طلبات للإصلاح؛ الحد يمنع تجاوز العدد المختار، ولا يُستخدم منه إلا ما يلزم.</p></details><div id="cwRunningNote" class="cw-card cw-notice cw-running-note" role="status"><h2>مهمة جارية لهذا المشروع</h2><p id="cwRunningNoteText"></p></div></section>
  <section data-step-panel="3" hidden><div id="cwReviewEmpty" class="cw-card"><div class="cw-review-idle"><h2>لا يوجد مخطط بعد</h2><p>صف مشروعك واختر بديلًا لتبدأ المراجعة.</p><button id="cwReviewToDesign" type="button" class="cw-primary">ابدأ من الوصف</button></div><div class="cw-review-running" role="status"><h2 id="cwReviewRunningTitle"></h2><p id="cwReviewRunningText"></p></div></div><div id="cwReviewContent" hidden><div class="cw-review-bar"><div class="cw-pick"><label for="cwLevel">الدور</label><select id="cwLevel"></select></div><div class="cw-pick"><label for="cwRevision">النسخة</label><select id="cwRevision"></select></div></div><label id="cwEditApprovalNotice" class="cw-check cw-card cw-notice" hidden><input id="cwEditApprovalConfirm" type="checkbox">أفهم أن أي تعديل ينشئ مسودة جديدة تحتاج اعتمادًا، وأن النسخة المعتمدة تبقى محفوظة.</label><div class="cw-review"><div class="cw-card cw-plan-card"><div class="cw-drawing"><div class="cw-plan-zoom" role="group" aria-label="تكبير المخطط"><button id="cwZoomIn" type="button" aria-label="تكبير المخطط">+</button><button id="cwZoomOut" type="button" aria-label="تصغير المخطط">−</button><button id="cwZoomFit" type="button">المبنى</button><button id="cwZoomAll" type="button">الأرض كاملة</button></div><svg id="cwPlan" role="group" aria-label="المخطط القابل للاختيار"></svg><p id="cwExtent"></p></div></div><aside class="cw-card cw-rooms"><form id="cwSelection" hidden><h3 id="cwSelectedName"></h3><div class="cw-fields cw-fields-2"><div><label for="cwW">العرض الصافي (م)</label><input id="cwW" type="number" step="any" min=".01"></div><div><label for="cwD">العمق الصافي (م)</label><input id="cwD" type="number" step="any" min=".01"></div></div><details class="cw-position-details"><summary>موضع الغرفة على الأرض (إلى محور جدارها)</summary><div class="cw-fields cw-fields-2"><div><label for="cwX">البعد عن الحد الغربي للأرض (م)</label><input id="cwX" type="number" step="any"></div><div><label for="cwZ">البعد عن الحد الشمالي للأرض (م)</label><input id="cwZ" type="number" step="any"></div></div></details><div class="cw-actions"><button id="cwSaveGeometry" type="submit" class="cw-primary" data-mutate>حفظ التعديل</button><button id="cwLock" type="button" data-mutate>قفل الغرفة</button></div></form><details id="cwSpacesBox" class="cw-spaces-box"><summary>الغرف والمساحات</summary><div id="cwSpaces" class="cw-space-list"></div></details><p class="cw-hint">اضغط غرفة في المخطط لتعديل مقاسها.</p></aside></div><section id="cwNotDone" class="cw-card cw-not-done" aria-labelledby="cwNotDoneTitle" hidden><h2 id="cwNotDoneTitle">ما لم ننفّذه من طلبك بعد</h2><p id="cwNotDoneLead"></p><ul id="cwNotDoneList"></ul></section><section class="cw-card cw-findings" aria-labelledby="cwIssuesTitle"><h2 id="cwIssuesTitle">ملاحظات المراجعة</h2><p id="cwIssuesSummary" class="cw-findings-summary" role="status"></p><ul id="cwIssues" class="cw-issues"></ul><div id="cwTypeScope" hidden></div><details class="cw-more"><summary>تفاصيل الفحوصات والقياسات</summary><div class="cw-table-wrap"><table><tbody id="cwChecks"></tbody></table></div><div class="cw-table-wrap"><table><tbody id="cwMetrics"></tbody></table></div><p class="cw-muted">الفحوصات تخص نطاقها فقط؛ المتطلبات غير المقاسة تحتاج مراجعة مختص.</p></details></section><section id="cwAssumptionsCard" class="cw-card cw-assumptions-card" hidden><h2>افتراضات التصميم</h2><ul id="cwAssumptions"></ul><button id="cwAssumptionsMore" type="button" class="cw-link" aria-expanded="false" hidden></button></section><section class="cw-card cw-approve-card" aria-labelledby="cwApproveTitle"><h2 id="cwApproveTitle">اعتماد المخطط</h2><p id="cwApprovalNote" role="status"></p><button id="cwApprovalFix" type="button" hidden>إزالة السطح الافتراضي</button><label id="cwApproveConfirmRow" class="cw-check"><input id="cwApproveConfirm" type="checkbox">راجعت هذه النسخة وأعتمدها تخطيطيًا فقط. هذا لا يُعد اعتمادًا إنشائيًا أو تصريحًا للتنفيذ.</label><div id="cwGraderAckRow" class="cw-grader-ack" hidden><p id="cwGraderWhy"></p><ul id="cwGraderReasons"></ul><label class="cw-check"><input id="cwGraderAck" type="checkbox"><span id="cwGraderAckText"></span></label></div><label id="cwShareRefRow" class="cw-check" hidden><input id="cwShareRef" type="checkbox">أسمح لـ ACS باستخدام هذا التصميم المعتمد مرجعًا لتحسين تصاميم المستخدمين الآخرين، بلا اسمي ولا اسم المشروع ولا موقعه؛ تُحفظ هندسته وبرنامج غرفه فقط، ويمكن لحسابات ACS المسجّلة قراءتها.</label><button id="cwApprove" class="cw-primary" data-mutate disabled>اعتماد المخطط</button><div id="cwRefBox" hidden><p id="cwRefNote" class="cw-muted"></p><button id="cwRefToggle" type="button" data-mutate></button></div></section><section class="cw-card cw-chat-card"><h2>تعديل بالكتابة</h2><form id="cwChatForm"><label for="cwChat">ما الذي تريد تغييره؟</label><textarea id="cwChat" rows="3" maxlength="6000" placeholder="مثال: انقل منطقة التجهيز بجوار الشحن، مع الحفاظ على الأقفال الحالية."></textarea><p class="cw-muted">يستخدم حتى 3 طلبات للذكاء الاصطناعي، مجانًا في الفترة التجريبية، وتؤكده قبل إرساله. كل تعديل يصبح مسودة جديدة، والأقفال محفوظة.</p><div id="cwChatAsk" class="cw-chat-ask" role="group" aria-labelledby="cwChatAskText" hidden><p id="cwChatAskText"></p><div id="cwChatAskOptions" class="cw-actions"></div></div><button id="cwChatSubmit" type="submit" data-mutate>إرسال التعديل</button><p id="cwChatHint" class="cw-muted" hidden></p></form></section><details id="cwMore" class="cw-card cw-more cw-advanced-tools"><summary>أدوات متقدمة</summary><div id="cwMoreBody"><div class="cw-actions"><button id="cwRestore" data-mutate>استعادة كمسودة جديدة</button></div><button id="cwCompare">عرض المقارنة</button><label class="cw-check"><input id="cwEngineerIds" type="checkbox">إظهار المعرّفات الهندسية (للمهندس)</label><details><summary>مصادر المتطلبات وفرق النسخ</summary><pre id="cwRequirementEvidence"></pre><pre id="cwDiff"></pre></details></div></details></div></section>
  <section data-step-panel="4" hidden class="cw-card cw-final"><h2>ثلاثي الأبعاد والملفات</h2><p id="cwExportNote"></p><button id="cwCompleteOpenings" type="button" class="cw-primary" data-mutate hidden>إكمال قيم المجسّم</button><button id="cwShow3D" class="cw-primary" disabled>عرض المجسّم ثلاثي الأبعاد</button><p id="cwViewerLoading" class="cw-muted cw-viewer-loading" role="status" hidden>نجهّز المجسّم… قد يستغرق نحو 15 ثانية.</p><div id="cwViewer" hidden aria-label="عارض النسخة المعتمدة"></div><h3 class="cw-downloads-title">مخططات نسختك</h3><p id="cwDownloadsRef" class="cw-muted cw-downloads-ref"></p><p class="cw-muted"><span id="cwSectionsNote">المقاطع والواجهات: لا تشملها هذه الملفات بعد.</span><br>الأثاث والرفوف تظهر في المجسّم فقط.</p><div id="cwExportLevelPick" class="cw-pick cw-export-level" hidden><label for="cwExportLevel">الدور في «صورة الدور» وملف DXF</label><select id="cwExportLevel"></select></div><div class="cw-actions cw-downloads" role="group" aria-label="تنزيل ملفات النسخة"><button data-format="pdf" disabled>المخطط PDF</button><button data-format="svg" disabled>صورة الدور SVG</button><button data-format="svg" data-levels="all" disabled>كل الأدوار SVG</button></div><details class="cw-more"><summary>ملفات للمهندس</summary><div class="cw-actions" role="group" aria-label="ملفات للمهندس"><button id="cwReceiptDownload" type="button" hidden>بيان آخر ملف (JSON)</button><button data-format="dxf" disabled>DXF</button><button data-format="dxf" data-levels="all" disabled>DXF كل الأدوار</button><button data-format="ifc" disabled>IFC4</button><button data-format="gltf" disabled>3D (glTF)</button><button data-format="obj" disabled>3D (OBJ)</button><button data-format="review">ملف مراجعة</button></div><p class="cw-muted">ملفات PDF وSVG وDXF لوحات بمقياس رسم قياسي: جدران بسماكتها في النموذج، وأبواب ونوافذ وفتحات بلا أبواب ودرج، وأبعاد بالمتر وأبعاد الأرض، والغرف بمقاساتها كما في التصميم ومساحاتها الصافية في جدول المساحات. اتجاه فتح الأبواب افتراض رسم. «كل الأدوار» يضع أدوار النسخة كلها في ملف واحد، وفي DXF كل دور على طبقاته (<bdi dir="ltr">L0-</bdi> و<bdi dir="ltr">L1-</bdi>). IFC4 يصدّر الجدران والأبواب والنوافذ والبلاطات والدرج والفراغات بمساحاتها الصافية والإجمالية، وبلاطة السطح وسوره، وما لا يصدّره مذكور في بيانه؛ يفتحه Revit وArchiCAD. OBJ ملف مضغوط فيه المجسّم وألوانه، يفتحه 3ds Max وBlender وأغلب برامج النمذجة والإظهار، بالمتر والمحور الرأسي Y. ليست مخططات تنفيذية أو نموذجًا إنشائيًا.</p></details></section>
  <dialog id="cwPaidConfirm" class="cw-dialog" aria-labelledby="cwPaidConfirmTitle" aria-describedby="cwPaidConfirmText"><form method="dialog"><h2 id="cwPaidConfirmTitle">بدء توليد بالذكاء الاصطناعي؟</h2><div id="cwPaidConfirmDoubts" class="cw-held cw-doubts" hidden></div><p id="cwPaidConfirmText"></p><div id="cwPaidConfirmHeld" class="cw-held" hidden><p id="cwPaidConfirmHeldLead"></p><ul id="cwPaidConfirmList"></ul><p id="cwPaidConfirmMore"></p></div><div id="cwPaidConfirmNotDone" class="cw-held cw-not-done" hidden><p id="cwPaidConfirmNotDoneLead"></p><ul id="cwPaidConfirmNotDoneList"></ul></div><div class="cw-actions"><button id="cwConfirmGenerate" value="go" class="cw-primary">ابدأ التوليد</button><button id="cwEditRequest" value="edit" hidden>تعديل الطلب</button><button id="cwCancelGenerate" value="cancel">ليس الآن</button></div></form></dialog>
  <footer><a href="/terms.html" target="_blank" rel="noopener">شروط الاستخدام</a> · <a href="/privacy.html" target="_blank" rel="noopener">الخصوصية وحفظ البيانات</a> · <a href="/privacy.html#contact" target="_blank" rel="noopener">تواصل معنا</a></footer>`;
  root.querySelectorAll('[data-step]').forEach(b=>b.addEventListener('click',()=>{const n=Number(b.dataset.step);leaveStep(n);step(n,{record:true});}));
  $('cwSkip').addEventListener('click',event=>{event.preventDefault();stepHeading(activeStep,true);});
  $('cwToastClose').addEventListener('click',()=>hideToast(true));
  $('cwToast').addEventListener('keydown',event=>{if(event.key==='Escape')hideToast(true);});
  window.addEventListener('popstate',event=>{const n=Number(event.state?.acsStep);if(!root.hidden&&n>=1&&n<=4&&n!==activeStep){leaveStep(n);step(n);}});
  const objectPanel=el('section',null,null,'cw-card');objectPanel.id='cwObjectSelection';objectPanel.hidden=true;
  el('p',null,objectPanel).id='cwObjectDescription';
  const objectConfirmation=el('label',null,objectPanel,'cw-check');objectConfirmation.id='cwObjectConfirmation';
  const objectConfirm=el('input',null,objectConfirmation);objectConfirm.type='checkbox';objectConfirm.id='cwObjectConfirm';
  el('span','أؤكد إزالة العنصر وإنشاء مسودة جديدة تحتاج اعتمادًا جديدًا؛ النسخة المعتمدة السابقة محفوظة.',objectConfirmation);
  const objectRemove=el('button','إزالة العنصر وحفظ مسودة',objectPanel);objectRemove.type='button';objectRemove.id='cwObjectRemove';objectRemove.dataset.mutate='';
  objectConfirm.addEventListener('change',syncObjectSelection);objectRemove.addEventListener('click',()=>run(removeSelectedObject));$('cwViewer').after(objectPanel);
  const compareLabel=el('label','قارن مع نسخة محفوظة');compareLabel.htmlFor='cwCompareRevision';
  const compareSelect=el('select',null);compareSelect.id='cwCompareRevision';
  const compareControls=el('div',null,null,'cw-toolbar');compareControls.id='cwCompareControls';
  $('cwCompare').before(compareControls);compareControls.append(compareLabel,compareSelect,$('cwCompare'));
  const compareUnavailable=el('p',englishServerMessages.OPTION_TYPOLOGY_UNKNOWN+' فرق كل تعديل محفوظ في سجل النسخ.',null,'cw-muted');compareUnavailable.id='cwCompareUnavailable';compareUnavailable.hidden=true;compareControls.after(compareUnavailable);
  compareSelect.addEventListener('change',syncApproval);
  const resumeReview=el('button','العودة إلى مراجعة النواقص');resumeReview.id='cwResumeReview';resumeReview.type='button';resumeReview.hidden=true;
  $('cwExportNote').after(resumeReview);
  const openApproved=el('button','',null,'cw-primary');openApproved.id='cwOpenApproved';openApproved.type='button';openApproved.hidden=true;
  $('cwExportNote').after(openApproved);
  openApproved.addEventListener('click',()=>run(async()=>{
    const id=openApproved.dataset.revision;if(!id)return;
    await refresh(id,true);step(4);
    const head=state?.history?.find(r=>r.revision_id===state.head);
    status('فُتحت النسخة المعتمدة.'+(head&&head.revision_id!==state.revision_id?' المسودة'+(Number.isInteger(head.version)?' (النسخة '+head.version+')':'')+' محفوظة كما هي؛ تعود إليها من «النسخة» في المراجعة.':''));
  }));
  resumeReview.addEventListener('click',()=>{step(3,{record:true});$('cwIssues').closest('section').scrollIntoView({block:'start'});status('راجع الملاحظات التالية، ثم اكتب التعديل المطلوب في المحادثة.');});
  const comparison=el('section',null,null,'cw-card');comparison.id='cwComparison';comparison.hidden=true;
  comparison.innerHTML='<h2>مقارنة النسخ</h2><p id="cwComparisonNote"></p><div class="cw-table-wrap"><table><thead><tr><th>المقياس</th><th>النسخة المرجعية</th><th>النسخة المختارة</th><th>الفرق</th></tr></thead><tbody id="cwComparisonRows"></tbody></table></div>';
  $('cwChatForm').closest('section').before(comparison);
  root.querySelectorAll('[data-option]').forEach(b=>b.addEventListener('click',()=>run(()=>generation(b.dataset.option))));
  root.querySelectorAll('[data-format]').forEach(b=>b.addEventListener('click',()=>run(()=>exportFile(b.dataset.format,false,b.dataset.levels==='all'))));
  // «أدوات المجسّم» (owner 2026-12-10, «يفتح دايركت بالأدوات»): one press on «عرض المجسّم» shows
  // the model with its tools under it (ui/model-tools.mjs); no second page, no second model.
  // Final a11y audit FX-08: the pressed button hides once the model shows, and the focus fell to
  // the page's top; it goes on to the model (its canvas says which keys move it).
  const focusViewer=pressed=>{
    if(!pressed?.hidden||(document.activeElement!==pressed&&document.activeElement!==document.body))return;
    const host=$('cwViewer');if(!host||host.hidden)return;
    (host.querySelector('canvas')||host.querySelector('button'))?.focus?.();
  };
  // Final UI/UX audit FU-09: the model takes ~15 s to open and the page showed only a pale button.
  $('cwShow3D').addEventListener('click',()=>run(async()=>{
    if(!stepsDone()[3]){await showDraft(state?.revision_id);return;}
    // Final UI/UX audit FU-09: the model takes a while on a phone; say so until it shows.
    const note=$('cwViewerLoading');if(note)note.hidden=false;
    try{
    // Owner 2026-12-17 (one engine): the approved version opens in the studio on this page
    // (ui/member-studio.mjs). Where the studio cannot run, a designer version opens the
    // designer's own model first, as before (audit UX3D-01), the approved one a press away.
    const origin=designOrigin(state),studio=await memberStudio.ready();
    if(origin?.direct&&!studio){await showDesignerModel3D(origin.job,origin);return;}
    try{await exportFile('gltf',studio?'studio':true);}
    catch(error){
      // An edited designer version whose approved ACS 3D cannot be built yet:
      // the designer's model, marked as from before the edits.
      if(origin?.job&&/^DOWNSTREAM_/.test(String(error?.code||''))){
        if(!studio||!await designerInStudio(origin.job,origin))await showDesignerModel3D(origin.job,origin);
        // Owner 2026-11-29: say why the edits (his pool) are not in it, and the one-press way out.
        if(/^DOWNSTREAM_GEOMETRY_/.test(error.code)&&$('cwCompleteOpenings')){
          $('cwCompleteOpenings').hidden=false;
          status((origin.direct?'هذا مجسّم المصمم. ':'هذا مجسّم المصمم من قبل تعديلاتك، فلا تظهر فيه. ')+'مجسّم نسختك نفسها تنقصه قيم أو فيه ما لا يسعه مكانه: اضغط «إكمال قيم المجسّم» لنحفظ نسخة جديدة تُكمَل فيها قيم الأبواب والنوافذ والأثاث والرفوف ومحطات العمل وبقية العناصر بقيم افتراضية معلنة، وتُرسم الرفوف بما يسعه مكانها، وتُزال العناصر الناقصة التي لا أبعاد لها، ثم اعتمدها واعرض المجسّم.');
        }
        return;
      }
      throw error;
    }
    }finally{if(note)note.hidden=true;focusViewer($('cwShow3D'));}
  }));
  memberStudio.carry=text=>carryNotes(text,true);
  // The studio's panel (ui/member-studio-panel.mjs): this state, a file, and a version opened as
  // «عرض المجسّم» and «عرض المجسّم هنا» open it; a draft with no model before approval is chosen only.
  memberStudio.workspace={boundary:f=>run(()=>f(api,renderState,showDraft,status)),view:()=>({state,busy,pending:!!pendingJob,projectId,renders}),download:f=>run(()=>exportFile(f)),
    open:async id=>{await run(async()=>{if(id!==state?.revision_id)await refresh(id,true);
      if(state?.revision_id!==id)return;
      if(!stepsDone()[3]&&ownDraft(state)){await showDraft(id);return;}
      const o=designOrigin(state),ok=stepsDone()[3];if(ok)step(4);
      if(o?.job&&!ok&&!await designerInStudio(o.job,o)){memberStudio.close();step(4);await showDesignerModel3D(o.job,o);}});
      if(stepsDone()[3])$('cwShow3D').click();}};
  renders=createRenderGallery(root.querySelector('[data-step-panel="4"]'),{projectId:()=>projectId,poolOf});renders.onError=text=>status(text,true);
  const showApproved=el('button','عرض النسخة المعتمدة (للتحقق)',null,'cw-quiet');showApproved.id='cwShowApproved3D';showApproved.type='button';showApproved.hidden=true;
  $('cwShow3D').after(showApproved);
  showApproved.addEventListener('click',()=>run(async()=>{showApproved.hidden=true;await exportFile('gltf',await memberStudio.ready()?'studio':true);focusViewer(showApproved);}));
  runWords=createRunWords($('cwBriefForm'),$('cwBriefRunning'));
  briefEditor=createBriefEditor(root,{storageKey:draftKey,onError:safeError,siteOptional:()=>planUpload?.plotOptional()===true,planBrief,
    // A designer-only example (a clinic, offices…): the quick generator folds away,
    // so «صمّم المشروع بالكامل» under the description is the way on.
    onDesignerExample:()=>{if(root.classList.contains('cw-quick-open'))quickOpen(false);},
    onReadyExample:starter=>examples.open(starter),
    // An example put in place of his description takes what was typed for it with it: the rooms' and
    // the land's boxes, and the card of the smart reading.
    otherBoxes:()=>[...residentialOptions?.typed()??[],...plotRules?.typed()??[]],
    onReplace:()=>{dropDraft(draftKey());residentialOptions?.fill();plotRules?.fill();residentialOptions?.refresh();},
    // The designer's limit while it is the way on; the quick generator's otherwise.
    briefLimit:()=>root.classList.contains('cw-designer-first')&&!root.classList.contains('cw-quick-open')?designerBriefMax():QUICK_BRIEF_MAX});
  typePick=createBuildingType(root,{storageKey:draftKey,onAsk:text=>status(text)});
  residentialOptions=createResidentialOptions(root,{storageKey:()=>draftKey()+':residential',api,onError:safeError,buildable:()=>plotRules?.buildable()??null,assumed:()=>plotRules?.assumed()??'',dropAssumed:()=>plotRules?.dropAssumed()??false,fromWords:()=>plotRules?.fromWords()??'',issueNames,scopeNames,
    confirmedProgram:()=>briefReader?.current()??null,parking:()=>plotRules?.placement()??null,villaChosen:()=>typePick.chosen()==='villa'});
  const resumeButton=el('button','استئناف المراحل المحفوظة',$('cwRecoverJob').parentElement);resumeButton.id='cwResumeJob';resumeButton.type='button';resumeButton.hidden=true;
  const toDesigner=el('button','صمّم المشروع بالكامل بالذكاء',$('cwRecoverJob').parentElement,'cw-primary');toDesigner.id='cwToDesigner';toDesigner.type='button';toDesigner.hidden=true;
  toDesigner.addEventListener('click',()=>{toDesigner.hidden=true;step(1);$('cwDesigner').scrollIntoView({block:'center'});$('cwDesignFull').focus();status('وصفك محفوظ في خانة الوصف، وما كتبته في الخانات يذهب معه. راجعه ثم اضغط «صمّم المشروع بالكامل».');});
  resumeButton.addEventListener('click',()=>run(async()=>{
    const oldId=failedJob;if(!oldId||pendingJob)return;
    const extra=Math.max(1,Math.min(Number($('cwBudget').value),12-failedCalls));
    if(!await confirmPaid('استئناف المراحل المحفوظة يرسل طلبات جديدة إلى الذكاء الاصطناعي ويستهلك حتى '+(extra===1?'طلبًا إضافيًا واحدًا':extra===2?'طلبين إضافيين':extra<=10?extra+' طلبات إضافية':extra+' طلبًا إضافيًا')+' للذكاء الاصطناعي، '+FREE_TRIAL+'، وقد يستغرق بضع دقائق. المراحل المكتملة لا تُعاد.','استئناف المراحل')){status('لم يبدأ الاستئناف، ولم يُستخدم أي طلب للذكاء الاصطناعي.');return;}
    const nextId=crypto.randomUUID();beginJob(nextId,null,false,false,'generate',true);failedJob=null;resumeButton.hidden=true;$('cwRecoverJob').hidden=false;
    try{await handleJob((await api({action:'resume',job_id:nextId,resume_job_id:oldId,confirmed:true,max_provider_calls:extra})).job);}
    catch(e){
      // The service answered with a refusal: no job started, so nothing stays open.
      if(e?.status>0){stopProgress();forgetOwnJob(nextId);pendingJob=null;$('cwRecoverJob').hidden=true;if(e.lost)return followLost(e.lost,true);failedJob=oldId;resumeButton.hidden=false;throw e;}
      progressPhase('UNKNOWN');status('لم يصل تأكيد طلب الاستئناف. اضغط «متابعة المهمة» للتحقق قبل أي طلب جديد. '+ownerMessage(e?.code,e?.message,''),true);if(pendingJob&&transientPoll(e))schedulePoll(1500);
    }
  }));
  planUpload=createPlanUpload(root,{storageKey:()=> 'acs_plan_source:'+window.ACS_AUTH.storageScope(),onError:safeError,onOk:()=>{if($('cwStatus').classList.contains('bad'))status('');},ownerText});
  plotRules=createPlotRules(root,{storageKey:()=>draftKey()+':plot',issueNames,scopeNames});
  consent=createReferenceConsent({$,read:body=>fetchApi(body),write:body=>api(body),view:()=>{const rid=state?.revision_id;
    return {rid,approved:loadedRevisionSelected()&&!!state?.history?.some(v=>v.revision_id===rid&&v.state==='APPROVED'),head:headRevisionSelected(),busy:busy||!!pendingJob};}});
  briefReader=createBriefReader(root,{api,confirmPaid,briefEditor,onError:safeError,chosenType:()=>typePick.chosen(),storageKey:()=>draftKey()+':program',
    jobKey:()=>'acs_brief_read_job:'+window.ACS_AUTH.storageScope(),localDraftKeys:()=>draftParts(draftKey())});
  // Optional sizes (building block, setbacks, parking, extra requirements) sit
  // under one «تفاصيل إضافية» so the description and the land stay in view.
  $('cwBriefMoreBody').prepend(...[$('cwBuildingFields'),$('cwPlot')].filter(Boolean));
  // A wide screen has room for the room list beside the plan; a phone keeps it folded.
  if(window.matchMedia?.('(min-width: 821px)').matches)$('cwSpacesBox').open=true;
  $('cwAssumptionsMore').addEventListener('click',()=>{$('cwAssumptionsCard').classList.toggle('cw-open');syncAssumptions();});
  const sourceGenerate=el('button','قراءة المخطط وحفظ مسودة',null,'cw-primary');sourceGenerate.id='cwGenerateSource';sourceGenerate.type='button';sourceGenerate.dataset.mutate='';sourceGenerate.hidden=true;
  root.querySelector('[data-step-panel="2"] .cw-step-intro').append(sourceGenerate);
  sourceGenerate.addEventListener('click',()=>run(()=>generation('A')));
  $('cwBriefForm').addEventListener('submit',e=>{e.preventDefault();try{if(exampleToDesigner()||typePick.ask(true))return;const confirmedProgram=briefProgram([]);const source=planUpload.command(),uploaded=!!source.source_id;if(!$('cwConfirmed').checked)throw new Error('أكد المتطلبات قبل المتابعة.');if(uploaded&&!typePick.chosen())throw new Error(typePick.forUpload());let note='';if(!uploaded){
    // Owner launch test 2026-12-02 (A-2): parking under the building that would take the ground floor's
    // flats is asked here, with both answers, before any card counts the flats.
    const asked=plotRules?.question?.();if(asked){backToPlot();status(asked,true);return;}
    residentialOptions.validate();note=residentialOptions.prepare(confirmedProgram)||'';
    // Owner QA 2026-11-29 (R-3): parking the server would refuse is said here, in step ١,
    // before any option card is offered, never after one is picked.
    const refused=upfrontRefusal(confirmedProgram);if(refused){backToPlot();status(refusalLine(refused),true);return;}}
    root.querySelector('.cw-options').hidden=uploaded;sourceGenerate.hidden=!uploaded;planUpload.step2(uploaded);step(2,{record:true});status(uploaded?planUpload.named(source)+' ابدأ قراءة المخطط عندما تكون جاهزًا.':'اختر بديلًا لنبدأ؛ ستراجعه قبل الاعتماد.'+(note?' '+note:''),false,{toast:false});}catch(err){safeError(err,e.submitter);}});
  const designer=el('section',null,null,'cw-card cw-designer');designer.id='cwDesigner';designer.hidden=true;designer.setAttribute('aria-labelledby','cwDesignerTitle');
  designer.innerHTML='<details><summary id="cwDesignerTitle">صمّم بالذكاء الاصطناعي · ماذا ستحصل عليه؟</summary><ul class="cw-designer-points"><li>يبدأ من وصفك ويستعين بما يطابقه من المراجع السعودية المتاحة. راجع أي فروق قبل اعتماد التصميم.</li><li>يرسم المخططات ومقطعًا رأسيًا للمبنى على الأقل والمجسّم ثلاثي الأبعاد وملف AutoCAD.</li><li>يراجع التصميم ويوضّح افتراضاته في تقرير.</li></ul></details><p class="cw-muted cw-designer-concept">النتيجة تصميم مبدئي للدراسة، وليست للتنفيذ أو الترخيص؛ يلزم اعتمادها من مكتب هندسي مرخّص.</p>';
  const designButton=el('button','صمّم المشروع بالكامل',designer,'cw-primary');designButton.id='cwDesignFull';designButton.type='button';designButton.dataset.mutate='';
  designButton.addEventListener('click',()=>run(designFull));
  const designLabel=()=>{designButton.textContent=$('cwStartMode')?.value==='upload'?'صمّم المشروع من مخططي المرفوع':'صمّم المشروع بالكامل';};
  $('cwStartMode')?.addEventListener('change',()=>{designLabel();syncDesignerHint();});designLabel();
  $('cwBriefForm').after(designer);
  // With the designer, step 1 is the brief and one action; the quick generator
  // (reading the numbers, fields, alternatives) waits behind «متقدم».
  const quick=el('button','التوليد السريع وتعديل الأرقام بنفسك (متقدم)',null,'cw-quiet cw-quick-toggle');quick.id='cwQuickToggle';quick.type='button';quick.hidden=true;quick.setAttribute('aria-expanded','false');
  quick.addEventListener('click',()=>{
    const opening=!root.classList.contains('cw-quick-open');
    // Chips and examples already explain the route. A free-text brief needs that guidance before entering numbers.
    if(opening&&!typePick.chosen()&&!briefEditor.designerExample()&&exampleToDesigner())return;
    quickOpen(opening);
  });
  designer.after(quick);
  const designFiles=el('section',null,null,'cw-card');designFiles.id='cwDesignFiles';designFiles.hidden=true;designFiles.setAttribute('aria-labelledby','cwDesignFilesTitle');
  designFiles.innerHTML='<h2 id="cwDesignFilesTitle">ملفات التصميم</h2><p class="cw-muted"><span id="cwDesignFilesWhat">ما سلّمه المصمم لهذه النسخة كما هو</span>. <strong id="cwDesignFilesRef">المرجع بعد الاعتماد هو «مخططات نسختك»<span class="cw-in-steps"> في الخطوة 4</span>، لأنها تُرسم من النسخة التي راجعتها واعتمدتها نفسها.</strong> هذه الملفات هي تصميم مبدئي للدراسة، وليست للتنفيذ أو الترخيص؛ يلزم اعتمادها من مكتب هندسي مرخّص.</p><div id="cwDesignHeed"></div><div id="cwDesignFileList" class="cw-actions" role="group" aria-label="ملفات التصميم"></div><div id="cwDesignReimport" class="cw-design-reimport" hidden></div><section id="cwReportViewer" class="cw-report" hidden aria-labelledby="cwReportTitle"></section>';
  const previewCard=el('section',null,null,'cw-card');previewCard.id='cwEditPreview';previewCard.hidden=true;
  $('cwReviewContent').prepend(previewCard,designFiles);
  $('cwReload').addEventListener('click',()=>run(async()=>{dropSharedState();await refresh();   // «تحديث» asks for the newest copy, never the shared one
  if(followRunning()){status('فتحنا آخر نسخة محفوظة، ونتابع التصميم الجاري.');schedulePoll(0);}else status('فتحنا آخر نسخة محفوظة.');}));
  let hiddenAt=0;
  document.addEventListener('visibilitychange',()=>{if(document.visibilityState!=='visible'){hiddenAt=Date.now();return;}pollNow();
    if(hiddenAt&&Date.now()-hiddenAt>3e5&&state&&!busy&&!pendingJob&&headRevisionSelected())api({action:'state'}).then(async next=>{if(!next?.head||next.head===state?.head||busy)return;await refresh(null,true);status('تم تحديث المشروع: فتحنا أحدث نسخة'+(Number.isInteger(packet?.revision?.version)?' (النسخة '+packet.revision.version+')':'')+'، حُفظت أثناء غيابك.');}).catch(()=>{});});
  window.addEventListener('pageshow',event=>{if(event.persisted)pollNow();});
  window.addEventListener('online',pollNow);
  $('cwRecoverJob').addEventListener('click',()=>run(poll));
  $('cwLastFailureRetry').addEventListener('click',retryAfterFailure);
  $('cwLastFailureAdopt').addEventListener('click',()=>run(adoptProposedSize));
  $('cwLastFailureBrief').addEventListener('click',()=>{if(restoreFailureBrief()){step(1,{record:true});$('cwBrief').focus();status('وضعنا وصف المحاولة الأخيرة في خانة الوصف. راجعه قبل أي تصميم جديد.');}});
  $('cwBrief').addEventListener('input',syncFailureBrief);
  $('cwBrief').addEventListener('input',e=>{if(e.isTrusted&&$('cwBrief').value.trim())journey('brief_started',{surface:'workspace',project:projectId});});
  $('cwKeepEdit').addEventListener('click',()=>run(keepEdit));
  $('cwUseGenerated').addEventListener('click',()=>run(()=>useGenerated($('cwChoice').dataset.job)));
  $('cwDismissJob').addEventListener('click',()=>{stopProgress();pendingJob=null;failedJob=null;$('cwResumeJob').hidden=true;clearTimeout(pollTimer);try{localStorage.removeItem(jobKey());}catch(e){}$('cwRecoverJob').hidden=true;$('cwDismissJob').hidden=true;setBusy(false);status('انتهت المتابعة. تحقق من آخر نسخة قبل طلب بديل جديد.');});
  $('cwRevision').addEventListener('change',()=>{compactChosen($('cwRevision'));syncApproval();run(()=>refresh($('cwRevision').value,true));});
  $('cwLevel').addEventListener('change',()=>{$('cwExportLevel').value=$('cwLevel').value;draw();planUpload.review(state,packet?.projections?.[Number($('cwLevel').value)]?.level_index??0);});
  wirePlanZoom();
  try{$('cwEngineerIds').checked=localStorage.getItem('acs_engineer_ids')==='1';}catch(e){}
  $('cwEngineerIds').addEventListener('change',()=>{
    try{localStorage.setItem('acs_engineer_ids',$('cwEngineerIds').checked?'1':'0');}catch(e){}
    if(!state||busy)return;const revision=$('cwRevision').value,reference=$('cwCompareRevision').value;
    renderVersions(state);$('cwRevision').value=revision;compactChosen($('cwRevision'));$('cwCompareRevision').value=reference;
    if(packet)renderState(state,{keepStep:true}).catch(safeError);
  });
  $('cwType').addEventListener('change',projectCopy);
  $('cwBudget')?.addEventListener('change',callsHint);
  $('cwApproveConfirm').addEventListener('change',syncApproval);
  differences=attachDifferences($('cwApproveConfirmRow'),$('cwApprove'),syncApproval);
  $('cwGraderAck').addEventListener('change',syncApproval);
  $('cwApprovalFix').addEventListener('click',()=>{$('cwRoof')?.click();});
  $('cwApprove').addEventListener('click',()=>run(async()=>{const transcribed=state.authority?.source_transcription===true;const grader=graderVerdict(),acked=!!grader&&$('cwGraderAck').checked;
    // The owner's consent is read before the answer redraws the card (the box is off again after).
    const share=consent.asked(),approvedId=state.head;
    // The differences he ticked, by their keys. A line this page did not show is refused: it is brought and shown.
    const read=differences.keys();let data;
    try{data=await api({action:'approve',expected_head:state.head,confirmed:true,acknowledge_concept_only:true,...(transcribed?{acknowledge_transcription:true}:{}),
      ...(acked?{[grader.verdict==='rejected'?'acknowledge_grader_rejected':'acknowledge_grader_unfinished']:true}:{}),...(read.length?{acknowledge_unmet:read}:{})},true);}
    catch(e){if(e?.code!=='UNMET_ACKNOWLEDGEMENT_REQUIRED')throw e;await refresh(approvedId,true);
      // The banner of an error keeps the pressed button in view, so the lines are gone to after it.
      status(state.differences?.length?REFUSED_SHOWN:ownerMessage(e.code,e.message,''),true);differences.show(scrollMotion());return;}
    await renderState(data);step(4,{record:true});
    const done=transcribed?TRANSCRIPTION.approved:'اعتُمد المخطط. اعرض المجسّم أو نزّل ملفاته.';
    if(!share){status(done);return;}
    const {text,failed}=await consent.share(approvedId);
    status(done+' '+text+(failed?' '+ownerMessage(failed.code,failed.message,''):''),!!failed);}));
  $('cwRefToggle').addEventListener('click',()=>run(async()=>status(await consent.toggle())));
  $('cwLock').addEventListener('click',()=>run(async()=>{const data=await api({action:'set_room_lock',expected_head:state.head,room_ref:[selected.source.template,selected.source.room_id],locked:$('cwLock').dataset.locked!=='true'},true);await renderState(data);status('حُفظ القفل في نسخة جديدة.');}));
  // Launch goal «الكلام» (2026-12-09): speak instead of typing, in the description (under its
  // length) and in the written edit. The browser writes the words into the box; nothing is sent
  // until the owner presses send.
  attachVoiceInput($('cwBrief'),{after:$('cwBriefCount')});attachVoiceInput($('cwChat'));
  $('cwChat').addEventListener('input',()=>{chatAskSkip=false;hideChatAsk();});
  $('cwChatForm').addEventListener('submit',e=>{e.preventDefault();run(async()=>{
    if(pendingJob)throw new Error('تابع المهمة الحالية أولًا.');
    if(!state?.head||state.revision_id!==state.head)throw new Error('اختر آخر نسخة قبل التعديل.');
    confirmDraft();
    const text=$('cwChat').value.trim();if(!text)throw new Error('اكتب طلب التعديل.');
    // Launch test round 4 (L4-2): a room the plan shows several of on that storey is
    // asked about here, before any request is spent.
    const skip=chatAskSkip;chatAskSkip=false;hideChatAsk();
    // 26 Dec 2026: the very words the review gave him as his answer are kept as its button keeps them, free.
    const answer=answerIn(text,state.review_findings);
    if(answer){if(await streetAnswerVersion(answer))$('cwChat').value='';return;}
    const ask=skip?null:ambiguousTarget(text,chatRooms());
    if(ask){showChatAsk(ask,chatNamed?.text===text?chatNamed.asked:text);return;}
    // Rule 5 (live QA 2026-12-02): an edit is a paid AI request; it starts only
    // after the owner confirms it with its cost (it sent confirmed:true at once).
    if(!await confirmPaid(chatConfirmText(),'أرسل التعديل','إرسال التعديل إلى الذكاء الاصطناعي؟')){status('لم يُرسل التعديل، ولم يُستخدم أي طلب للذكاء الاصطناعي. طلبك باقٍ في الخانة.');return;}
    const body={action:'chat_edit',job_id:crypto.randomUUID(),expected_head:state.head,notes:[{text}],confirmed:true,max_provider_calls:CHAT_CALLS};
    beginJob(body.job_id,null,false,false,'chat_edit');sentEdits.set(body.job_id,{text,asked:chatNamed?.text===text?chatNamed.asked:text});
    $('cwRecoverJob').hidden=false;setBusy(true);status('جارٍ إرسال طلب التعديل…');
    try{let result;try{result=await api(body);}catch(err){if(refusedByServer(err)){await refusedGeneration(err,'التعديل');return;}throw err;}await handleJob(result.job);}
    catch(err){progressPhase('UNKNOWN');status('لم يصل تأكيد طلب التعديل. تابع المهمة قبل إرسال طلب آخر. '+ownerMessage(err?.code,err?.message,''),true);if(pendingJob&&transientPoll(err))schedulePoll(1500);}
  });});
  $('cwSelection').addEventListener('submit',e=>{e.preventDefault();run(async()=>{confirmDraft();const before=state,data=await api({action:'edit_geometry',expected_head:state.head,room_ref:[selected.source.template,selected.source.room_id],rect:editedRect()});await renderState(data);
    // Nothing broken is saved silently (live QA E-9): a moved window and any new blocking note are said here.
    sayEdit(data,before,'حُفظ التعديل كنسخة جديدة','');});});
  {const roof=el('button','إضافة سطح افتراضي',$('cwRestore').parentNode);roof.type='button';roof.id='cwRoof';roof.setAttribute('data-mutate','');roof.title='سطح مسطح بحاجز 0.9 م يتبع الدور الأخير. افتراض معلن وليس دورًا مشغولًا.';
  $('cwCompleteOpenings').addEventListener('click',()=>run(async()=>{
    if(!headRevisionSelected())throw new Error('اختر آخر نسخة قبل إكمال قيم المجسّم.');
    const data=await api({action:'complete_openings',expected_head:state.head});
    await renderState(data);step(3,{record:true});
    status(completedStatus(data?.completed_3d));
  }));
  roof.addEventListener('click',()=>run(async()=>{if(!headRevisionSelected())throw new Error('اختر آخر نسخة قبل تعديل السطح.');confirmDraft();const enabled=roof.dataset.enabled!=='true';const data=await api({action:'set_roof',expected_head:state.head,enabled});await renderState(data);status(enabled?'أُضيف السطح الافتراضي كنسخة جديدة.':'أُزيل السطح الافتراضي كنسخة جديدة. لن يُضاف تلقائيًا في التوليد القادم.');}));}
  $('cwRestore').addEventListener('click',()=>run(async()=>{await renderState(await api({action:'restore',expected_head:state.head,source_revision_id:state.revision_id,note:'استعادة النسخة '+packet.revision.version},true));status('تمت الاستعادة كمسودة جديدة؛ النسخ المعتمدة السابقة محفوظة.');}));
  $('cwDesignDoneReview').addEventListener('click',()=>step(packet?3:2,{record:true}));
  $('cwDesignStartBrief').addEventListener('click',()=>{step(1,{record:true});$('cwBrief').focus();});
  // The quick cards ask for step ١'s numbers and confirmation first (UXAD-03): opened there.
  $('cwDesignStartQuick').addEventListener('click',()=>{quickOpen(true);step(1,{record:true});$('cwConfirmed').focus();});
  // Final UI/UX audit FU-12: step ٣ with no design yet had no way on.
  $('cwReviewToDesign').addEventListener('click',()=>{step(1,{record:true});$('cwBrief')?.focus?.();});
  $('cwQuickOptions').addEventListener('click',()=>{const b=$('cwQuickOptions');b.setAttribute('aria-expanded',String(b.getAttribute('aria-expanded')!=='true'));syncDesignDone($('cwStartMode').value==='upload');});
  $('cwCompare').addEventListener('click',()=>run(async()=>{const reference=$('cwCompareRevision').value;if(!reference||reference===state.revision_id)throw new Error('اختر نسخة مرجعية مختلفة للمقارنة.');const data=await api({action:'compare',reference_revision_id:reference,target_revision_id:state.revision_id},true);showComparison(data);status('المقارنة من النسختين المحفوظتين.');}));
  $('cwLogout').addEventListener('click',()=>{designerFiles.clear();leaveWorkspace();document.body.classList.remove('acs-connected');$('acsLogout')?.click();});
  $('cwNewProject').addEventListener('click',()=>{$('cwNewProjectForm').hidden=false;syncNewProjectWhy();$('cwProjectName').focus();});
  $('cwCancelProject').addEventListener('click',()=>{$('cwNewProjectForm').hidden=true;});
  // Audit 2026-11-29 (DB-01): a project, or the whole account, can be deleted.
  // The server deletes the stored plan files first and refuses while a job runs.
  const openSettings=on=>{$('cwSettings').hidden=!on;$('cwSettingsToggle').setAttribute('aria-expanded',String(on));
    if(!on)return;$('cwDeleteProjectName').textContent='«'+($('cwProject').selectedOptions[0]?.textContent||'')+'»';
    // Owner's phone 2026-12-08: a project shared with this account is deleted by its owner alone.
    const shared=$('cwProject').selectedOptions[0]?.dataset?.shared==='true';$('cwDeleteProjectZone').hidden=shared;$('cwRenameZone').hidden=shared;$('cwRenameName').value=$('cwProject').selectedOptions[0]?.dataset?.name||'';$('cwSharedProject').hidden=!shared;
    $('cwDeleteProjectConfirm').checked=false;$('cwDeleteProject').disabled=true;$('cwDeleteAccountWord').value='';$('cwDeleteAccount').disabled=true;
    $('cwSettings').scrollIntoView?.({block:'nearest'});};
  $('cwSettingsToggle').addEventListener('click',()=>openSettings($('cwSettings').hidden));
  $('cwCloseSettings').addEventListener('click',()=>openSettings(false));
  $('cwDeleteProjectConfirm').addEventListener('change',e=>{$('cwDeleteProject').disabled=!e.target.checked;});
  // Audit UXAD-09: the owner renames the open project (the database lets an owner change the name only).
  $('cwRenameProject').addEventListener('click',()=>run(async()=>{
    const name=$('cwRenameName').value.trim();if(!name){$('cwRenameName').focus();throw new Error('اكتب اسمًا للمشروع.');}
    const s=await window.ACS_AUTH.freshSession();if(!s)throw new Error('انتهت جلسة الدخول. سجّل الدخول ثم أعد المحاولة؛ بقي الاسم كما هو.');
    await window.ACS_AUTH.acsFetchJSON('/v1/auth/projects',{action:'rename',project_id:projectId,name},s.access_token);
    await projectList();$('cwDeleteProjectName').textContent='«'+name+'»';
    keepProject({id:projectId,name});
    status('تغيّر اسم المشروع إلى «'+name+'».');}));
  $('cwDeleteAccountWord').addEventListener('input',e=>{$('cwDeleteAccount').disabled=e.target.value.trim()!=='حذف';});
  $('cwDeleteProject').addEventListener('click',()=>run(async()=>{
    if(!$('cwDeleteProjectConfirm').checked)return;
    const s=await window.ACS_AUTH.freshSession();if(!s)throw new Error('انتهت جلسة الدخول. سجّل الدخول ثم أعد المحاولة؛ لم يُحذف شيء.');
    status('جارٍ حذف المشروع وملفاته…');
    const name=$('cwProject').selectedOptions[0]?.textContent||'';
    const data=await window.ACS_AUTH.acsFetchJSON('/v1/auth/projects',{action:'delete',project_id:projectId},s.access_token);
    leaveWorkspace();
    {const next=data.projects?.[0];keepProject(next||null);try{sessionStorage.setItem('acs_project_deleted',name||'1');}catch(e){}}
    location.reload();}));
  $('cwDeleteAccount').addEventListener('click',()=>run(async()=>{
    if($('cwDeleteAccountWord').value.trim()!=='حذف')return;
    const s=await window.ACS_AUTH.freshSession();if(!s)throw new Error('انتهت جلسة الدخول. سجّل الدخول ثم أعد المحاولة؛ لم يُحذف شيء.');
    status('جارٍ حذف حسابك ومشاريعك وملفاتها…');
    await window.ACS_AUTH.acsFetchJSON('/v1/auth/projects',{action:'delete_account',confirm:'delete-my-account'},s.access_token);
    leaveWorkspace();window.ACS_AUTH.clearSession?.();
    location.replace('/?signin=1&account_deleted=1');}));
  // Audit PDPL-04: a copy of the member's data, the account and then each owned
  // project a few versions at a time (acs_auth_gateway._export_project), in one file.
  $('cwExportData').addEventListener('click',()=>run(async()=>{
    const ask=async body=>{const s=await window.ACS_AUTH.freshSession();if(!s)throw new Error('انتهت جلسة الدخول. سجّل الدخول ثم أعد المحاولة.');
      return window.ACS_AUTH.acsFetchJSON('/v1/auth/projects',{action:'export',...body},s.access_token,60000);};
    status('جارٍ تجهيز نسخة بياناتك…');
    const copy=await ask({});delete copy.ok;copy.exported_at=new Date().toISOString();
    for(const [i,p] of copy.projects.entries()){
      status('جارٍ تجهيز نسخة بياناتك: المشروع '+(i+1)+' من '+copy.projects.length+'…');p.versions=[];
      for(let offset=0;offset!=null;){const part=await ask({project_id:p.id,offset});
        if(!offset)for(const k of ['project','approvals','uploads','jobs','pictures','members'])p[k==='project'?'details':k]=part[k];
        p.versions.push(...part.versions);offset=part.next_offset;}
    }
    download(JSON.stringify(copy,null,1),'ACS-نسخة-بياناتي-'+copy.exported_at.slice(0,10)+'.json','application/json');
    status('نُزّلت نسخة بياناتك: '+copy.projects.length+' مشروع.');}));
  $('cwProject').addEventListener('change',()=>goToProject({id:$('cwProject').value}));
  $('cwNewProjectForm').addEventListener('submit',e=>{e.preventDefault();run(async()=>goToProject(await createProject($('cwProjectName').value)));});
}
// The open project's name, whatever the list has just been moved to.
const openName=()=>[...$('cwProject').options].find(o=>o.value===projectId)?.dataset?.name||'';
const openProject=()=>({id:projectId,name:openName()});
// Leaving for another project while a design runs: the page he goes to leads back (ui/ready-examples.mjs).
function goToProject(project){if(pendingJob)leftRunning(openProject());leaveWorkspace();keepProject(project);location.reload();}
async function createProject(name){
  const s=await window.ACS_AUTH.freshSession();
  return (await window.ACS_AUTH.acsFetchJSON('/v1/auth/projects',{action:'create',name},s.access_token)).projects[0];
}
// «ابدأ بمثال» examples with a ready design (ui/ready-examples.mjs).
const examples=createReadyExamples({project:openProject,state:()=>state,running:()=>!!pendingJob,editor:()=>briefEditor,run,status,confirm:confirmPaid,
  // Read beside the shared state, not through api(): the state read once stays shared.
  fetchExamples:()=>fetchApi({action:'ready_examples'}),
  openHere:async id=>{const data=await api({action:'open_example',example_id:id});dropDraft(draftKey());await refresh(data.head);fillBrief(state);},
  create:async name=>{const project=await createProject(name);keepProject(project);return project;},
  land:()=>memberStudio.land()});
// Audit V-03: a first read of the project that fails leaves a way to try again, and says
// the saved versions are safe, instead of a page that only says why.
function openFailed(){
  const again=$('cwRetryOpen');again.hidden=false;again.onclick=()=>{again.hidden=true;start();};
  hideToast(false);status('تعذّر فتح مشروعك الآن، ونسخك المحفوظة كما هي. '+$('cwStatus').textContent+' اضغط «أعد فتح المشروع».',true,{toast:false});
}
async function start(){
  if(starting||!window.ACS?.projectId||!window.ACS?.authSession)return;
  starting=true;projectId=window.ACS.projectId;const offerGuest=bindGuestBrief(projectId);mount();root.classList.add('cw-loading');root.hidden=false;document.body.classList.add('acs-connected');
  status('جارٍ فتح مشروعك ونسخه المحفوظة…');
  try{const data=await api({action:'state'});await renderState(data);
    const attempt=failedAttempt(data);
    if(attempt)fillBrief(attempt,/\nنوع المشروع: مستودع \/ صناعي(?:\n|$)/.test(attempt.brief)?'warehouse':undefined);else fillBrief(data);
    // The brief the failed job was given comes back to an empty field (the
    // designer job keeps it; this browser may not: another device, cleared storage).
    if(lastFailure&&!$('cwBrief').value.trim())restoreFailureBrief();
    syncFailureBrief();offerFailureActions();
    await projectList();
    showLeftRunning($('cwLeftRunning'),projectId,goToProject);
    await examples.load();
    offerGuest?.(briefEditor,()=>{
      if(state?.designer_enabled===true)quickOpen(false);
      editRequest();
    });
    // QA 2026-11-29: after a deletion the next project opened with no word of it.
    // The banner names the project deleted and the one now open.
    let deleted=null;try{deleted=sessionStorage.getItem('acs_project_deleted');sessionStorage.removeItem('acs_project_deleted');}catch(e){}
    const current=$('cwProject').selectedOptions?.[0]?.textContent||'';
    if(deleted)status('حُذف المشروع '+(deleted!=='1'?'«'+deleted.slice(0,120)+'» ':'')+'نهائيًا بكل نسخه وملفاته.'+(current?' أنت الآن في مشروع «'+current+'».':''),false,{toast:true});
    else if(isNotice(lastFailure))status('فتحنا مشروعك. '+failureTitle(lastFailure)+'؛ السبب والخطوة التالية في البطاقة أدناه.');
    // Launch test round 3 (L3-14): the status line, the card and a red banner over the form
    // on a phone said the same failure three times. The card says it; the line points to it.
    else if(lastFailure){hideToast(false);status('فتحنا مشروعك. '+failureTitle(lastFailure)+' في آخر محاولة؛ السبب والخطوة التالية في البطاقة أدناه.',true,{toast:false});}
    else status(state?.head?'مشروعك جاهز.':'مشروعك جاهز. ابدأ بوصف مبناك.');
    const linked=linkedAccountLine(window.ACS.authSession?.user,$('cwStatus').textContent);if(linked)status(linked,false,{toast:true});}
  catch(e){safeError(e);fillBrief(null);openFailed();}
  finally{root.classList.remove('cw-loading');starting=false;try{history.replaceState({...(history.state||{}),acsStep:activeStep},'');}catch(e){}}
  try{await planUpload.restore();}catch(e){safeError(e);}
  stopProgress();pendingJob=null;
  try{const saved=JSON.parse(localStorage.getItem(jobKey())||'null');if(typeof saved?.jobId==='string'&&saved.jobId)beginJob(saved.jobId,saved);}catch(e){}
  // A job started on another device (or this one before its storage was cleared)
  // is the project's running job: follow it here too.
  followRunning();
  if(pendingJob){$('cwRecoverJob').hidden=false;setBusy(false);autoPoll();}else askAgain(0);
  listGenerated();
  await examples.pending();memberStudio.land();
}
// Audit UXD-02: another tab of this browser started this project's job (its key is
// this account and project); this tab follows it, so its edits wait too. When that
// tab clears the key at the end, this one asks for the outcome at once.
window.addEventListener('storage',event=>{
  if(!root||root.hidden||!state||starting||event.key!==jobKey())return;
  let saved=null;try{saved=JSON.parse(event.newValue||'null');}catch(error){}
  if(typeof saved?.jobId==='string'&&saved.jobId){
    if(pendingJob)return;
    beginJob(saved.jobId,saved);$('cwRecoverJob').hidden=false;setBusy(false);
    status('بدأت مهمة لهذا المشروع من صفحة أخرى؛ نتابعها هنا أيضًا.');schedulePoll(0);
  }else if(pendingJob)pollNow();
});
// Signed out, expired, or another person signed in on another tab (boot/engine-guard.js).
document.addEventListener('acs:session-over',()=>{if(root)leaveWorkspace();});
document.addEventListener('acs:authenticated',()=>{start().catch(e=>{if(root)safeError(e);});});
if(document.body.classList.contains('acs-entered'))start().catch(e=>{if(root)safeError(e);});

export {drawSiteFeatures};
