import {installDecisions} from './brief-decisions.mjs';
import {analyzeBrief,asciiNumberText,buildBriefProgram,buildStatedProgram,ENTRANCE_METRIC,metricLabels,normalizeNumberText,plotConflict,requirementKey,requirementLabel,SHAPE_METRIC,SIZE_METRIC,SIZE_LABELS,sizeKinds,sizeText} from '../core/brief-program.mjs';
import {requirementMetrics} from '../generated/requirement-metrics.mjs';

// What a requirement row may name, by building type (launch test round 4, L4-6).
const USES={bedroom:'غرفة نوم',master_bedroom:'غرفة نوم رئيسية',living:'صالة',kitchen:'مطبخ',bathroom:'دورة مياه',majlis:'مجلس',dining:'غرفة طعام',corridor:'ممر',stairs:'درج',elevator:'مصعد',maid_room:'غرفة خادمة',driver_room:'غرفة سائق',laundry:'غرفة غسيل',dressing:'غرفة ملابس',office:'مكتب',rest_room:'غرفة استراحة',guest_room:'غرفة ضيوف',store:'مستودع',storage:'تخزين',staging:'تجهيز',receiving:'استلام',shipping:'شحن'};
const ONLY={
  warehouse:{metrics:new Set(['dock_count','min_dock_count','min_rack_group_count']),uses:new Set(['staging','receiving','shipping'])},
  residential:{metrics:new Set(['ensuite_bedroom_count','room_count_per_unit','unit_count','unit_count_per_level']),
    uses:new Set(['bedroom','master_bedroom','living','majlis','dining','maid_room','driver_room','laundry','dressing','guest_room'])}};
export const fitsType=(metric,type)=>!Object.entries(ONLY).some(([kind,only])=>kind!==type&&only.metrics.has(metric));
export const fitsUse=(use,type)=>!Object.entries(ONLY).some(([kind,only])=>kind!==type&&only.uses.has(use));
// The uses a row offers: a room size names only a room the type has (FE-5: a warehouse's
// office, WCs and kitchen), with the type's own room first when the use given is none of them.
export function rowUses(metric,type,use){
  const sized=metric===SIZE_METRIC;
  const uses=sized?sizeKinds(type).filter(id=>Object.hasOwn(USES,id)&&fitsUse(id,type)).map(id=>[id,USES[id]])
    :Object.entries(USES).filter(([id])=>fitsUse(id,type));
  const first=sized&&!uses.some(([id])=>id===use)&&!Object.hasOwn(SIZE_LABELS,use)?uses[0]?.[0]:null;
  return {uses,use:first||use};
}
// A saved row's metric by its plain name, never its id: «مقاس غرفة كما في الوصف».
export function savedLabel(metric){
  const label=metricLabels[metric]||requirementMetrics[metric]?.label_ar;
  return typeof label==='string'&&/[\u0600-\u06FF]/.test(label)?label:'متطلب محفوظ';
}
import {readResidential,readCity} from '../core/residential-program.mjs';
import {restoreFields} from './step-one.mjs';

// «ابدأ بمثال وعدّله»: examples that show the range the AI designer takes (owner
// 2026-11-30: «موجود بس أمثلة لعمائر — أضف مستودعات ووش ممكن للموقع يسوي»). Each
// is one building the designer can deliver in one design, on a realistic Saudi plot.
// type: the quick generator's project type the example sets (residential or
// warehouse); null: a building the quick generator does not make, offered only to
// accounts with the AI designer and routed to it (as a project too large for the
// quick generator is: «صمّم المشروع بالكامل»). The first SHOWN_STARTERS show the
// range; «المزيد من الأمثلة» opens the rest. Their numbers are in Western digits, as the
// rest of the page writes them (audit AR-07: «٧٣ متر» stood beside «8 سيارات»).
export const briefStarters = Object.freeze([
  {id:'apartments', type:'residential', label:'عمارة بشقتين في كل دور', text:'أبغى عمارة سكنية في الرياض. عرض الأرض 20 متر وعمق الأرض 25 متر. عدد الأدوار 3 شاملة الأرضي.\nأبغى شقتين في كل دور، ومدخل كل شقة من بسطة الدرج المشترك. خلّ غرف النوم بعيدة عن مدخل الضيوف.'},
  {id:'poolvilla', type:'residential', label:'فيلا بمسبح وحديقة', text:'أبغى فيلا بمسبح وحديقة في الرياض. عرض الأرض 25 متر وعمق الأرض 30 متر. عدد الأدوار 2 شاملة الأرضي.\nالارتداد 4 م من الشارع و2 م من الجوانب والخلف. أبغى المسبح في الحديقة الخلفية مع جلسة خارجية مظللة، وصالة الأسرة تطل على المسبح. مجلس الرجال قريب من المدخل ومعه دورة مياه، وغرف النوم في الدور الأول.'},
  {id:'foodstore', type:'warehouse', label:'مستودع أغذية بأرصفة تحميل', text:'مستودع مواد غذائية 50 × 36 م بارتفاع صافي 9 م، الشارع من الشمال، خمسة أبواب تحميل على الواجهة الشمالية مع منصات تحميل، غرفة تبريد 12 × 10 م داخل المستودع، مكتب إداري من دورين 10 × 7 م ملاصق للمستودع، غرفة مضخات حريق، دورات مياه ومصلى للعمال، غرفة حارس عند البوابة، مواقف 8 سيارات و3 شاحنات، مخارج طوارئ.\nعرض الأرض 73 متر وعمق الأرض 80 متر.'},
  {id:'offices', type:null, label:'مبنى مكاتب', text:'أبغى مبنى مكاتب إدارية في الرياض. عرض الأرض 25 متر وعمق الأرض 35 متر. عدد الأدوار 4 شاملة الأرضي.\nالارتداد 6 م من الشارع للمواقف و2 م من الجوانب والخلف. في الأرضي مدخل واستقبال وقاعة اجتماعات كبيرة، والأدوار العلوية مكاتب مفتوحة قابلة للتقسيم، في كل منها غرفة اجتماعات ومطبخ تحضيري ودورات مياه. أبغى الدرج والمصعدين في نواة واحدة.'},
  {id:'showroom', type:null, label:'معرض مع مستودع خلفي', text:'أبغى معرضًا للأثاث في الرياض على أرض بين شارعين: تجاري من الأمام وخدمة من الخلف. عرض الأرض 20 متر وعمق الأرض 40 متر. عدد الأدوار 2 شاملة الأرضي.\nالارتداد 6 م من الشارع التجاري لمواقف الزبائن و2 م من الخلف. في الأرضي صالة عرض بواجهة زجاجية على الشارع، وخلفها مستودع ببابي تحميل على شارع الخدمة. في الدور الأول امتداد لصالة العرض ومكاتب الإدارة. أبغى درجًا للزبائن داخل صالة العرض، ومدخلًا منفصلًا للموظفين.'},
  {id:'villa', type:'residential', label:'فيلا عائلية', text:'أبغى فيلا عائلية في جدة. عرض الأرض 18 متر وعمق الأرض 28 متر. عدد الأدوار 2 شاملة الأرضي.\nأبغى مجلس الضيوف قريب من المدخل، وصالة الأسرة تطل على الحديقة. خلّ غرف النوم في الدور العلوي والمطبخ قريب من غرفة الطعام.'},
  {id:'courtyard', type:'residential', label:'عمارة بفناء داخلي', text:'أبغى عمارة سكنية حول فناء مفتوح للسماء في الرياض. عرض الأرض 24 متر وعمق الأرض 28 متر. عدد الأدوار 4 شاملة الأرضي.\nفي كل دور شقتان. أبغى المدخل من الشمال، وممر يربط الدرج بأبواب الشقق حول الفناء.'},
  {id:'coldstore', type:'warehouse', label:'مستودع تبريد صغير', text:'أبغى مستودع تبريد صغيرًا في جدة لتوزيع الخضار والفواكه. عرض الأرض 30 متر وعمق الأرض 40 متر. المستودع من دور واحد.\nالارتداد 6 م من الشارع و2 م من الجوانب والخلف. أبغى غرفتي تبريد وغرفة تجميد بأبواب عازلة، يفتح عليها ممر مبرّد يوصل إلى رصيفي تحميل. وأبغى غرفة لضواغط التبريد، ومكتبًا صغيرًا ودورة مياه.'},
  {id:'istiraha', type:null, label:'استراحة بمسبح وجلسات', text:'أبغى استراحة للعائلة والضيوف في الرياض. عرض الأرض 30 متر وعمق الأرض 50 متر. المبنى من دور واحد.\nالارتداد 2 م من كل الجهات. أبغى مجلسًا كبيرًا للرجال بمدخل مستقل، وقسمًا للعائلة فيه صالة وغرفتا نوم ومطبخ. في الحوش مسبح تحيط به جلسات خارجية مظللة، ومنطقة شواء، وملعب صغير للأطفال، ومواقف عند المدخل.'},
  {id:'workshop', type:null, label:'ورشة صيانة سيارات', text:'أبغى ورشة صيانة سيارات في الدمام. عرض الأرض 30 متر وعمق الأرض 40 متر. المبنى من دور واحد بارتفاع صافٍ 6 م.\nالارتداد 6 م من الشارع لانتظار السيارات و2 م من الجوانب والخلف. أبغى ستة مواقع صيانة منها موقعان برافعات، وغرفة لتغيير الزيوت، ومستودعًا لقطع الغيار، واستقبالًا مع استراحة للعملاء. وأبغى مكتبًا للمشرف يطل على الصالة، وغرف تبديل ودورات مياه للفنيين.'},
  {id:'distribution', type:'warehouse', label:'مستودع توزيع', text:'أبغى مستودع توزيع في الدمام. عرض الأرض 60 متر وعمق الأرض 80 متر. المستودع من دور واحد.\nخلّ الاستلام في الواجهة الشرقية والشحن في الغربية، ومنطقة التجهيز قريبة من الشحن. أبغى مسار مشاة منفصل عن حركة الرافعات.'},
  {id:'storage', type:'warehouse', label:'مستودع قطع غيار', text:'أبغى مستودع قطع غيار في الرياض. عرض الأرض 40 متر وعمق الأرض 60 متر. المستودع من دور واحد.\nأحتاج رصيف استلام، ورفوفًا للقطع الصغيرة، ومنطقة فحص للمواد المرتجعة. خلّ مكتب الصرف قريب من مدخل العملاء.'},
]);
// The ready designs shown by a picture of their own model, as the 3D view draws it
// (public/assets/ready/README.txt says how they are made).
export const readyPictures = Object.freeze({apartments:'/assets/ready/apartments.jpg',
  poolvilla:'/assets/ready/poolvilla.jpg', foodstore:'/assets/ready/foodstore.jpg'});
export const SHOWN_STARTERS = 6;
// The description's length as the server counts it (Python len of the trimmed text:
// code points), and the words for one over its limit (acs_designer_workspace
// brief_length_message says the same).
export const briefLength = text => Array.from(String(text ?? '').trim()).length;
export const overLimitText = (length, limit) => 'الوصف \u200e' + length + ' حرف، والحد \u200e' + limit + ' حرف. اختصره ثم أرسله.';
// Rows a later step or a review decision derives from the owner's: the chosen option's flats
// and rooms, the villa program, a confirmed floor program, a decision on one version, and the
// sizes the designer read off his uploaded drawing (acs_room_dimensions.DRAWN_SOURCE). Those
// belong to the version they were read for; the next design reads the drawing again. Loaded
// into the table they had no use, so each became «مقاس غرفة النوم» and two equal sizes
// (غسيل 2 × 3، منور 2 × 3) refused «التالي» as a repeat (live QA 2026-12-11).
const DERIVED_SOURCES = new Set(['brief:program', 'brief:selected-option', 'brief:villa-program', 'review:owner', 'designer:drawing']);
// The owner's own words of a saved brief: buildBriefProgram appends «نوع المشروع: …», and the
// form values, the chosen option and every review decision come after it.
// acs_designer_workspace.PLAN_BRIEF: an uploaded plan with no description is «transcribe my plan».
// Every way in sends it in place of the empty description (the designer, and the read of
// the plan behind «التالي»); it is never put back in the description box.
export const PLAN_BRIEF = 'صمّم المبنى كما في مخططي المرفوع.';
// His own words of a saved brief: nothing, when all he gave was the drawing.
export const typedText = (brief, listed) => { const own = ownerText(brief, listed); return own.trim() === PLAN_BRIEF ? '' : own; };
// listed: the design started from the list «فهمنا من وصفك» (fromList of its rows).
export function ownerText(brief, listed = false) {
  const text = String(brief ?? '');
  const at = text.search(/\n+نوع المشروع: (?:سكني \/ عمارة \/ فيلا|مستودع \/ صناعي)(?:\n|$)/u);
  const own = at > 0 ? text.slice(0, at) : text;
  return listed ? wordsBeforeList(own) : own;
}
export const fromList = rows => Array.isArray(rows) && rows.some(r => r?.source_id === 'brief:read' || r?.read_by === 'brief:read');
// What he changed on the list «فهمنا من وصفك» is saved after his words, each on a line of its own
// (acs_facts.FIXED, MEANT, NOT_MEANT), then his decisions in the review. In the box they would be read
// as his words, beside the old ones they correct. Of any other version such a line is his own and stays.
const FROM_LIST = /^(?:تصحيح مني|توضيح مني|لا أقصد): /u, FROM_REVIEW = /^قرار المالك في المراجعة \(بدل /u;
function wordsBeforeList(text) {
  const lines = text.split('\n'); let cut = lines.length;
  for (let i = lines.length - 1; i > 0 && (FROM_LIST.test(lines[i]) || FROM_REVIEW.test(lines[i])); i--) if (FROM_LIST.test(lines[i])) cut = i;
  return cut < lines.length ? lines.slice(0, cut).join('\n') : text;
}

// Owns the existing requirements form only. No network, model or approval access.
// siteOptional(): true when the plot's width and depth may stay empty (an uploaded plan read
// from its own dimensions, plan-upload.mjs plotOptional()).
// planBrief(): what stands for an empty description: PLAN_BRIEF with a saved plan to read,
// else '' (it throws when the chosen use of the plan needs the owner's words).
// onDesignerExample(starter): an example the quick generator does not make was chosen
// (the workspace folds the quick generator so «صمّم المشروع بالكامل» is the way on).
// briefLimit(): the characters the description may have for the way on shown (the
// designer's or the quick generator's), for the counter under it.
// onReadyExample(starter): «افتح التصميم الجاهز» was pressed for an example whose
// ready design ACS keeps (setReadyExamples); the workspace opens it free.
// otherBoxes(): the ids of the rooms' and the land's boxes that are filled (their own modules hold them).
// onReplace(): an example takes the place of his description, so those boxes are emptied.
export function createBriefEditor(root,{storageKey,onError,siteOptional=()=>false,planBrief=()=>'',onDesignerExample=()=>{},briefLimit=()=>null,onReadyExample=()=>{},otherBoxes=()=>[],onReplace=()=>{}}) {
  const $=id=>root.querySelector('#'+id);
  // The land (site) and the building are separate sizes (owner decision 3).
  const fields={site_width_m:'cwWidth',site_depth_m:'cwDepth',level_count:'cwLevels',building_width_m:'cwBldWidth',building_depth_m:'cwBldDepth'};
  const optional=new Set(['building_width_m','building_depth_m']);
  const flatField={bedroom:'cwBedrooms',bathroom:'cwBathrooms'};
  // Building width and depth sit beside the land fields; created here so the
  // workspace shell markup stays unchanged.
  const buildingRow=document.createElement('div');
  buildingRow.className='cw-fields';buildingRow.id='cwBuildingFields';
  for(const [id,label] of [['cwBldWidth','عرض المبنى (م)'],['cwBldDepth','عمق المبنى (م)']]){
    const cell=document.createElement('div'),caption=document.createElement('label'),field=document.createElement('input');
    caption.htmlFor=id;caption.textContent=label;
    Object.assign(field,{id,type:'text',inputMode:'decimal',autocomplete:'off',placeholder:'بحجم الأرض'});
    cell.append(caption,field);buildingRow.append(cell);
  }
  $('cwLevels').closest('.cw-fields').after(buildingRow);
  let analysis=null,savedRequirements=[],guestCopy=null;
  function el(tag,text,parent,cls){const node=document.createElement(tag);if(text!=null)node.textContent=text;if(cls)node.className=cls;if(parent)parent.append(node);return node;}
  const brief=$('cwBrief');
  const starterGroup=el('fieldset',null,null,'cw-brief-starters');
  starterGroup.id='cwBriefStarters';
  el('legend','ابدأ بمثال وعدّله',starterGroup);
  const starterButtons=el('div',null,starterGroup,'cw-starter-buttons');
  // Final audit 524 (X-5, A11Y-5): the green dot said what it means only in a hover title,
  // which a phone never shows; the key under the chips says it, and each ready chip names it.
  const readyKey=el('p','له تصميم جاهز يُفتح فورًا ومجانًا',starterGroup,'cw-muted cw-ready-key');
  readyKey.id='cwReadyKey';readyKey.hidden=true;
  // Said while the description is a designer-only example, under the chips.
  const routeNote=el('p','',starterGroup,'cw-muted cw-starter-route');
  routeNote.id='cwStarterRoute';routeNote.setAttribute('role','status');routeNote.hidden=true;
  // Owner 2026-12-09: an example with a ready design opens it free, made once by ACS,
  // checked and approved; shown while the description is that example's own text.
  const readyNote=el('div',null,starterGroup,'cw-starter-ready');
  readyNote.id='cwStarterReady';readyNote.hidden=true;
  const readyText=el('p','',readyNote,'cw-muted');readyText.id='cwStarterReadyText';readyText.setAttribute('role','status');
  const openReady=el('button','افتح التصميم الجاهز',readyNote,'cw-primary');
  openReady.type='button';openReady.id='cwOpenReady';
  const replacement=el('div',null,starterGroup,'cw-starter-preview');
  replacement.hidden=true;
  el('p','يحلّ المثال محلّ وصفك وما كتبته في خانات الأرض والمبنى والغرف وجدول المتطلبات:',replacement,'cw-muted');
  const previewText=el('p',null,replacement);
  const replace=el('button','استبدال الوصف بهذا النص',replacement);
  const keep=el('button','الاحتفاظ بوصفي',replacement);
  replace.type=keep.type='button';
  replace.id='cwReplaceBrief';keep.id='cwKeepBrief';
  root.querySelector('label[for="cwBrief"]').before(starterGroup);

  // The first thing an empty project shows (2026-12-23: two of the first three people to sign in
  // from outside left this form without a word typed; its ready designs sat under the fold): the
  // designs ACS keeps ready, each a picture of its own model and one press to open it, and the way
  // to write instead. Hidden once the project has a design, or opens with a description in it.
  const first=el('section',null,null,'cw-first');
  first.id='cwFirst';first.hidden=true;first.setAttribute('aria-labelledby','cwFirstTitle');
  el('h2','شاهد تصميمًا كاملًا الآن',first).id='cwFirstTitle';
  el('p','مخططات ومجسم تتجول فيه. يُفتح فورًا ومجانًا، وتعدّله كما تريد.',first,'cw-muted');
  const firstCards=el('div',null,first,'cw-first-cards');
  const firstWrite=el('button','أو صف مبناك بكلماتك',first,'cw-first-write');
  firstWrite.type='button';firstWrite.id='cwFirstWrite';
  firstWrite.addEventListener('click',()=>{brief.scrollIntoView({block:'center'});brief.focus({preventScroll:true});});
  $('cwBriefForm').prepend(first);
  function syncFirst(hasDesign){
    const offered=briefStarters.filter(starter=>ready.has(starter.id)).slice(0,3);
    if(hasDesign||!offered.length||(first.hidden&&brief.value.trim())){first.hidden=true;return;}
    if(firstCards.childElementCount!==offered.length)firstCards.replaceChildren(...offered.map(starter=>{
      const card=el('button',null,null,'cw-first-card');card.type='button';card.dataset.firstReady=starter.id;
      if(readyPictures[starter.id])Object.assign(el('img',null,card),{alt:'',width:480,height:320,decoding:'async',src:readyPictures[starter.id]});
      el('span',starter.label,card);
      card.addEventListener('click',()=>onReadyExample(starter));
      return card;
    }));
    first.hidden=false;
  }

  const starterFieldIds=[...Object.values(fields),'cwUnits','cwUnitsScope','cwCity'];
  // A starter that names its city fills «المدينة» too, while that field is blank or starter-filled (readCity).
  let linkedFields=new Set(), pendingStarter=null;
  // designer: this account has the AI designer (the workspace says so from its state).
  // Appended details keep the designer-only example. A replacement brief is read on its own,
  // even if the visitor pasted it directly over the example without emptying the box first.
  const follows=(starter,text)=>Boolean(starter&&typeof text==='string'&&text.trim().startsWith(starter.text.trim()));
  let designer=false, expanded=false, routed=null, ready=new Set(), readyOpened=new Set(), designed=false, readyElsewhere=false;
  function closeStarterPreview(){
    replacement.hidden=true;pendingStarter=null;
  }
  function syncRoute(){
    const on=!!routed&&designer;routeNote.hidden=!on;
    routeNote.textContent=on?'«'+routed.label+'» يصمّمه «صمّم بالذكاء الاصطناعي» أدناه؛ التوليد السريع للسكني والمستودعات فقط. عدّل الوصف كما تريد، ثم اضغط «صمّم المشروع بالكامل».':'';
  }
  // The ready example the description is, word for word (an edit makes it the owner's own).
  // Not offered again in the project it was opened in.
  function readyStarter(){return briefStarters.find(starter=>ready.has(starter.id)&&!readyOpened.has(starter.label)&&brief.value===starter.text)||null;}
  function syncReady(){
    const starter=readyStarter();readyNote.hidden=!starter;
    if(!starter){readyText.textContent='';return;}
    const own=hasOwn(starter),separate=readyElsewhere||own;
    readyText.textContent='لـ«'+starter.label+'» تصميم جاهز صمّمته ACS وراجعته: يُفتح مجانًا دون استدعاء الذكاء الاصطناعي، ولا يُحسب من تصاميمك'
      +(separate?'. يُفتح في مشروع جديد باسم «مثال: '+starter.label+'»، ومشروعك الحالي لا يتغيّر.':'.')
      +(own?' المثال الأصلي لا يشمل تعديلاتك في الحقول. لتطبيقها تابع تصميم مشروعك الحالي.':' أو عدّل الوصف ثم صمّمه من جديد.');
    openReady.textContent=separate?'افتح التصميم الجاهز في مشروع جديد':'افتح التصميم الجاهز';
  }
  openReady.addEventListener('click',()=>{const starter=readyStarter();if(starter)onReadyExample(starter);});
  function applyStarter(starter,replace=false){
    closeStarterPreview();
    // The quick generator's type follows the example, as if chosen in «نوع المبنى»;
    // an example it does not make leaves the type and goes to the designer.
    if(starter.type&&$('cwType').value!==starter.type){
      $('cwType').value=starter.type;
      for(const kind of ['input','change'])$('cwType').dispatchEvent(new Event(kind,{bubbles:true}));
    }
    routed=starter.type?null:starter;syncRoute();
    // Only follow blank fields and fields already supplied by a starter.
    // Values typed by the user keep their authority during a template switch,
    // unless the owner pressed «استبدال الوصف بهذا النص» (owner QA 2026-11-29,
    // R-16: the old land, floors and flats stayed beside the new text): then every
    // box and row typed for the description that goes is emptied (audit 25 Dec 2026,
    // field_links#4: the plot rules and the villa's rooms stayed), and the example
    // sets the fields it states.
    if(replace){
      onReplace();$('cwRequirements').replaceChildren();restoreFields($,Object.values(fields),null);
      for(const id of starterFieldIds)if($(id))linkedFields.add(id);
    }
    for(const id of Object.values(fields))if(!$(id).value)linkedFields.add(id);
    if($('cwType').value==='residential'&&!$('cwUnits').value){
      linkedFields.add('cwUnits');linkedFields.add('cwUnitsScope');
    }
    if($('cwCity')&&!$('cwCity').value)linkedFields.add('cwCity');
    brief.dispatchEvent(new Event('cw:starter'));
    brief.value=starter.text;
    brief.dispatchEvent(new Event('input',{bubbles:true}));
    brief.focus();
    if(routed&&designer)onDesignerExample(starter);
  }
  // Every example, whatever «نوع المبنى» says (it is folded away for designer
  // accounts); the designer-only ones with the designer. A phone at 393 px shows the
  // first SHOWN_STARTERS and «المزيد من الأمثلة (n)», which opens the rest in place.
  function showStarters(){
    closeStarterPreview();
    starterButtons.replaceChildren();
    const offered=briefStarters.filter(starter=>starter.type||designer),extra=[];
    offered.forEach((starter,index)=>{
      const button=el('button',starter.label,starterButtons);
      button.type='button';button.dataset.briefStarter=starter.id;
      if(ready.has(starter.id)){button.dataset.ready='';button.title='له تصميم جاهز يُفتح مجانًا';}
      if(index>=SHOWN_STARTERS){button.dataset.more='';button.hidden=!expanded;extra.push(button);}
      button.addEventListener('click',()=>{
        if(!brief.value.trim()||brief.value===starter.text){applyStarter(starter);return;}
        pendingStarter=starter;previewText.textContent=starter.text;
        replacement.hidden=false;replace.focus();
      });
    });
    if(extra.length){
      const more=el('button',null,starterButtons,'cw-starter-more');
      more.type='button';more.id='cwMoreStarters';
      const label=()=>{more.textContent=expanded?'أمثلة أقل':'المزيد من الأمثلة ('+extra.length+')';more.setAttribute('aria-expanded',String(expanded));};
      label();
      more.addEventListener('click',()=>{
        expanded=!expanded;label();
        for(const button of extra)button.hidden=!expanded;
        if(expanded)extra[0].focus();
      });
    }
    const custom=el('button','اكتب وصفك بنفسك',starterButtons);
    custom.type='button';custom.dataset.briefStarter='custom';
    custom.addEventListener('click',()=>{closeStarterPreview();if(routed){routed=null;syncRoute();draft();}brief.focus();});
  }
  replace.addEventListener('click',()=>{if(pendingStarter)applyStarter(pendingStarter,true);});
  keep.addEventListener('click',()=>{closeStarterPreview();brief.focus();});
  showStarters();

  // The one value the words state, or none. «أرض 20 × 25 م» does not say which side is the width
  // (an inferred candidate): the box keeps the side it holds while the words still give it.
  function followWords(metric,id,candidates){
    const said=candidates.filter(c=>c.metric===metric),values=said.filter(c=>c.source==='requested');
    if(values.length===1)$(id).value=values[0].expected;
    else if(values.length||$(id).value===''||!said.some(c=>c.expected===Number($(id).value)))$(id).value='';
  }
  function syncStarterFields(){
    if(!linkedFields.size)return;
    const {candidates}=analyzeBrief(brief.value);
    for(const [metric,id] of Object.entries(fields)){
      if(linkedFields.has(id))followWords(metric,id,candidates);
    }
    if($('cwType').value==='residential'){
      const parsed=readResidential(brief.value);
      if(linkedFields.has('cwUnits'))$('cwUnits').value=parsed.units??'';
      if(linkedFields.has('cwUnitsScope'))$('cwUnitsScope').value=parsed.scope||'total';
      if(linkedFields.has('cwCity')&&$('cwCity'))$('cwCity').value=readCity(brief.value);
      // The residential editor owns its draft and the live unit-count summary.
      $('cwUnits').dispatchEvent(new Event('change',{bubbles:true}));
    }
  }
  const read=el('button','اقرأ الأرقام من وصفي');read.type='button';read.id='cwReadBrief';
  const panel=el('section',null,null,'cw-brief-review');panel.id='cwBriefReview';
  el('h3','ما قرأناه من وصفك',panel);
  const notice=el('p','',panel,'cw-muted');
  notice.id='cwBriefNotice';notice.setAttribute('role','status');notice.setAttribute('aria-live','polite');
  const cards=el('div',null,panel,'cw-brief-candidates');cards.id='cwBriefCandidates';
  const questionTitle=el('h3','أسئلة قبل التصميم',panel);
  const questions=el('ul',null,panel);questions.id='cwBriefQuestions';
  const preview=el('details',null,panel);el('summary','القيم التي سنستخدمها ومصادرها',preview);
  const sources=el('div',null,preview);sources.id='cwBriefSources';
  $('cwBrief').after(read,panel);
  // Owner 2026-11-30: a long description was refused with no numbers. The counter
  // under it says its length and the limit, turns red from 90% of it, and over it
  // says both numbers (the workspace refuses to send it then, with the same words).
  const count=el('p','',null,'cw-muted cw-brief-count');count.id='cwBriefCount';
  $('cwBrief').after(count);$('cwBrief').setAttribute('aria-describedby','cwBriefCount');
  // Keep decisions in the visible owner text shared by both generators and saved drafts.
  const choices=el('section',null,null,'cw-brief-review');choices.id='cwClarifications';
  read.before(choices);choices.hidden=true;
  const decisions=installDecisions(choices,brief,{
    context:()=>({units:$('cwUnits')?.value,unitsScope:$('cwUnitsScope')?.value,levels:$('cwLevels')?.value,
      landKnown:Number($('cwWidth')?.value)>0&&Number($('cwDepth')?.value)>0}),
    onScope(n,scope){
      if(!$('cwUnits')||!$('cwUnitsScope'))return;
      $('cwUnits').value=String(n);$('cwUnitsScope').value=scope;
      $('cwUnits').dispatchEvent(new Event('change',{bubbles:true}));
    },
    validate(next){
      const limit=briefLimit();
      if(Number.isInteger(limit)&&briefLength(next)>limit)throw new Error(overLimitText(briefLength(next),limit));
    }
  });
  const clarify=decisions.render;
  // The boxes of the land and the storeys answer questions of the description too: their count follows them.
  for(const id of ['cwWidth','cwDepth','cwLevels'])$(id)?.addEventListener('change',()=>clarify());
  function syncCount(){
    const length=briefLength(brief.value),limit=briefLimit();
    const near=Number.isInteger(limit)&&length>=limit*0.9,over=Number.isInteger(limit)&&length>limit;
    count.hidden=!length;
    count.textContent=!length?'':over?overLimitText(length,limit):Number.isInteger(limit)?'\u200e'+length+' من \u200e'+limit+' حرف':'\u200e'+length+' حرف';
    count.className='cw-muted cw-brief-count'+(over?' cw-over':near?' cw-near':'');
  }
  syncCount();

  // A metric the table can hold: the brief's supported metrics and a stated room size.
  function tableMetric(metric){return metric===SIZE_METRIC||Object.hasOwn(metricLabels,metric);}
  function ownRow(r){
    return !!r&&typeof r==='object'&&tableMetric(r.metric)&&!DERIVED_SOURCES.has(r.source_id)&&!r.program_room;
  }
  // A box filled from a version's words («عرض الأرض ٢٠ متر» in a ready design's description) holds
  // those words, not something typed: it follows the description, like a box an example filled.
  // A customer opened a ready design, wrote a description of a 300 to 400 m² plot in its place, and
  // the ready design's 20 × 25 m went to the designer as «إدخال منك» (24 Dec 2026).
  function readFromWords(r){return ['brief:text','brief:confirmed','brief:read'].includes(r.source_id);}   // brief:read: read by an AI
  function dropVersionSizes(saved,data){
    if(!Array.isArray(data?.requirements)||typeof saved.brief!=='string'||saved.brief.trim()===ownerText(data.brief||'',fromList(data.requirements)).trim())return;
    for(const r of data.requirements){
      const id=fields[r?.metric];
      if(!id||!readFromWords(r)||linkedFields.has(id)||$(id).value===''||Number($(id).value)!==Number(r.expected))continue;
      if(typeof r.evidence==='string'&&saved.brief.includes(r.evidence))continue;
      linkedFields.add(id);followWords(r.metric,id,analyzeBrief(saved.brief).candidates);
    }
  }
  // Only the selected starter's unchanged words and linked boxes belong to that example.
  // With no selection (a pending open on reload), preserve any text restored in the meantime.
  function hasOwn(starter=null){
    if(brief.value.trim()&&(brief.value!==starter?.text||(starter?.type&&$('cwType').value!==starter.type)))return true;
    if($('cwRequirements').children.length||$('cwStartMode')?.value==='upload')return true;
    return [...Object.values(fields).filter(id=>$(id).value!==''),...otherBoxes()].some(id=>!linkedFields.has(id));
  }
  function rows(){return [...$('cwRequirements').children].map(row=>({metric:row.querySelector('select').value,role:row.querySelector('[data-role]').value,expected:row.querySelector('[data-value]').value,...(row.dataset?.read?{read:true}:{})}));}
  function input(){return {brief:$('cwBrief').value,type:$('cwType').value,width:$('cwWidth').value,depth:$('cwDepth').value,levels:$('cwLevels').value,
    buildingWidth:$('cwBldWidth').value,buildingDepth:$('cwBldDepth').value,units:$('cwUnits')?.value??'',unitsScope:$('cwUnitsScope')?.value??'',rows:rows(),savedRequirements,siteOptional:siteOptional()===true};}
  function draft(){
    const data=input();
    syncReady();
    try{localStorage.setItem(storageKey(),JSON.stringify({v:2,brief:data.brief,decisions:decisions.snapshot(),type:data.type,w:data.width,d:data.depth,levels:data.levels,bw:$('cwBldWidth').value,bd:$('cwBldDepth').value,rows:data.rows,savedRequirements,starterFields:[...linkedFields],designerExample:routed?.id||null}));}catch(e){}
    $('cwConfirmed').checked=false;
  }
  function add(data={}){
    const row=el('tr',null,$('cwRequirements'));
    const cell=label=>{const td=el('td',null,row);td.dataset.label=label;return td;};
    const select=el('select',null,cell('المتطلب'));select.setAttribute('aria-label','نوع المتطلب');
    const role=el('select',null,cell('الاستخدام'));role.dataset.role='';role.setAttribute('aria-label','استخدام الفراغ');
    fitRow(select,role,data.metric||'room_count',data.role);
    const expected=el('input',null,cell('القيمة'));expected.dataset.value='';expected.type='text';expected.inputMode='decimal';expected.autocomplete='off';expected.setAttribute('aria-label','القيمة المطلوبة');expected.value=data.metric===SIZE_METRIC?sizeText(data):data.expected??'';
    const sized=()=>{expected.placeholder=select.value===SIZE_METRIC?'مثل 5 × 4':'';expected.inputMode=select.value===SIZE_METRIC?'text':'decimal';};sized();select.addEventListener('change',sized);
    select.addEventListener('change',()=>fitUses(role,select.value,role.value));
    const remove=el('button','حذف',cell(''));remove.type='button';remove.setAttribute('aria-label','حذف المتطلب');
    remove.addEventListener('click',()=>{row.remove();draft();showQuestions();});
    return row;
  }
  // A row the page put in the table from a version's words is a reading, not his entry, until he touches it.
  function addRead(data,read){const row=add(data);if(read===true&&row?.dataset)row.dataset.read='1';}
  // Launch test round 4 (L4-6): the list offered a raw «stated_room_size_m · متطلب محفوظ»
  // beside «مقاس غرفة صافٍ», and docks and rack groups in an apartment project. Each row
  // lists plain names only, and only what fits the building type chosen above; a row's
  // own saved value stays listed (by its plain name) so nothing he saved is lost.
  function fitRow(select,role,metric,use){
    const type=$('cwType').value;use=use||(type==='warehouse'?'storage':'bedroom');
    const metrics=Object.entries(metricLabels).filter(([key])=>!fields[key]&&fitsType(key,type));
    // A room's clear size, width × depth (owner launch test 2026-12-02, A-1): the table held only counts and areas.
    metrics.push([SIZE_METRIC,'مقاس غرفة صافٍ (العرض × العمق م)']);
    if(metric&&!metrics.some(([key])=>key===metric))metrics.push([metric,savedLabel(metric)]);
    select.replaceChildren();for(const [key,label] of metrics){const o=el('option',label,select);o.value=key;}
    select.value=metric;
    fitUses(role,metric,use);
  }
  function fitUses(role,metric,use){
    const type=$('cwType').value,fit=rowUses(metric,type,use),uses=fit.uses;use=fit.use;
    if(use&&!uses.some(([id])=>id===use))uses.push([use,USES[use]||'استخدام محفوظ']);
    role.replaceChildren();for(const [id,label] of uses){const o=el('option',label,role);o.value=id;}
    role.value=use;
  }
  function refitRows(){
    for(const row of [...$('cwRequirements').children]){
      const [select,role]=[row.children[0].children[0],row.children[1].children[0]];
      fitRow(select,role,select.value,role.value);
    }
  }
  $('cwType').addEventListener('change',refitRows);
  function showQuestions(){
    const items=[...(analysis?.questions||[])];
    const residential=$('cwType').value==='residential';
    // Explicit building sizes are distinct from the land for warehouses too.
    $('cwBuildingFields').hidden=false;
    // An empty new project shows no questions until the owner starts describing it.
    const started=!!$('cwBrief').value.trim()||Object.values(fields).some(id=>$(id).value!=='');
    // Owner launch test 2026-12-02 (A-8): «ما عرض الموقع (م)؟ القيمة غير محددة.» beside a card that
    // had read 20, then «حدّد عرض الموقع (م)؛ القيمة غير محددة.» again: one question per field,
    // naming the value the brief gives when it gives one.
    const asked=new Set();
    for(const [metric,id] of Object.entries(fields)){
      if(!started)break;
      if($(id).value!=='')continue;
      const read=[...new Set((analysis?.candidates||[]).filter(c=>c.metric===metric).map(c=>c.expected))];
      if(!optional.has(metric)&&!(siteOptional()===true&&/^site_/.test(metric))){
        asked.add(metric);
        items.push(read.length===1?metricLabels[metric]+': في وصفك '+read[0]+'. اضغط «استخدام '+read[0]+'» أو اكتب القيمة في الحقل.'
          :'ما '+metricLabels[metric]+'؟ اكتبه في الحقل.');
      }
      else if(residential&&metric==='building_width_m')items.push('عرض المبنى وعمقه اختياريان: إن تركتهما فارغين فسيُرسم المبنى داخل حدود الارتدادات.');
    }
    sources.replaceChildren();
    try{
      const p=buildBriefProgram(input());
      for(const r of p.requirements){
        const card=el('div',null,sources,'cw-brief-source');
        el('strong',requirementLabel(r)+' · '+(r.metric===SIZE_METRIC?(r.bound==='min'?'لا يقل عن ':'')+sizeText(r)+' م'+(r.basis==='centreline'?'':' صافيًا'):r.metric===ENTRANCE_METRIC||r.metric===SHAPE_METRIC||r.shown?r.shown:r.expected),card);
        el('p',(r.source_id==='brief:form'?'إدخال منك':r.source==='inferred'?'تفسير للأبعاد يحتاج تأكيدك':'مذكور في الوصف')+' — «'+r.evidence+'»',card);
      }
    }catch(e){if($('cwBrief').value.trim()&&!asked.has(e.metric))items.push(e.message);}
    questions.replaceChildren();for(const item of new Set(items))el('li',item,questions);
    questionTitle.hidden=questions.hidden=!items.length;
    syncPanel();
  }
  function syncPanel(){panel.hidden=!cards.children.length&&questions.hidden&&!notice.textContent;}
  function apply(candidate){
    const id=fields[candidate.metric];
    if(id)$(id).value=candidate.expected;
    // «في كل دور شقتان» fills the flat count of «الشقق واحتياجات الأسرة», as a confirmed smart reading does.
    else if(candidate.metric==='unit_count_per_level'&&$('cwUnits')&&$('cwUnitsScope')){
      $('cwUnits').value=String(candidate.expected);$('cwUnitsScope').value='per_level';
      $('cwUnits').dispatchEvent(new Event('change',{bubbles:true}));
    // «كل شقة: … ثلاث غرف نوم» fills «غرف النوم في الشقة» (and its bathrooms «دورات المياه في الشقة»).
    }else if(candidate.metric==='room_count_per_unit'&&flatField[candidate.role]&&$(flatField[candidate.role])){
      const field=$(flatField[candidate.role]);field.value=String(candidate.expected);
      field.dispatchEvent(new Event('input',{bubbles:true}));field.dispatchEvent(new Event('change',{bubbles:true}));
    }else{
      let row=[...$('cwRequirements').children].find(node=>requirementKey({metric:node.querySelector('select').value,role:node.querySelector('[data-role]').value,expected:node.querySelector('[data-value]').value})===requirementKey(candidate));
      if(!row)row=add(candidate);else{row.querySelector('[data-value]').value=candidate.metric===SIZE_METRIC?sizeText(candidate):candidate.expected;if(row.dataset)delete row.dataset.read;}
    }
    draft();showQuestions();notice.textContent='أضفنا القيمة. راجع البقية ثم أكّد.';
  }
  function readBrief(){
    clarify();
    try{
      analysis=analyzeBrief($('cwBrief').value.trim());cards.replaceChildren();
      for(const c of analysis.candidates){
        const card=el('article',null,cards,'cw-brief-candidate');
        const shown=c.metric===SIZE_METRIC?(c.bound==='min'?'لا يقل عن ':'')+sizeText(c)+' م'+(c.basis==='centreline'?'':' صافيًا')+(c.count>1?' لكل غرفة من '+c.count:''):c.expected;
        el('strong',requirementLabel(c)+' · '+shown,card);
        el('span',c.source!=='inferred'?'مذكور في الوصف':c.metric==='room_count_per_unit'?'جمعناه من وصفك — يحتاج تأكيدك':'ترتيب مقترح للأبعاد — يحتاج تأكيدك',card,'cw-badge');
        el('blockquote',c.evidence,card);
        const value=c.metric===SIZE_METRIC?sizeText(c):c.expected;
        const use=el('button','استخدام '+value,card);use.type='button';use.dataset.briefMetric=c.metric;use.dataset.briefRole=c.role||'';
        use.setAttribute('aria-label','استخدام '+requirementLabel(c)+' '+value);use.addEventListener('click',()=>apply(c));
      }
      if(analysis.candidates.length>1){
        const all=el('button','استخدام كل القيم ('+analysis.candidates.length+')',cards,'cw-use-all cw-primary');all.type='button';all.id='cwUseAllBrief';
        all.addEventListener('click',()=>{for(const c of analysis.candidates)apply(c);notice.textContent='أضفنا كل القيم المقروءة. راجعها ثم أكّد.';});
      }
      const area=analysis.site_area_m2;
      notice.textContent=(analysis.candidates.length?'اضغط القيم التي تريد استخدامها.':'لم نجد أبعادًا أو أعدادًا صريحة. أدخلها في الحقول، أو جرّب القراءة الذكية.')
        +(area?' مساحة الأرض في الوصف '+area.value+' م²'+(area.max?'، وحتى '+area.max+' م²':'')+(area.matches?' وتطابق العرض × العمق.':'.'):'');
      $('cwConfirmed').checked=false;showQuestions();
    }catch(e){onError(e);}
  }
  read.addEventListener('click',readBrief);
  // Number fields are text fields with a numeric keyboard, so Arabic digits and
  // «٫» are accepted: typed digits become ASCII at once (caret kept), and the
  // value is tidied when the field is left. Capture phase: before other readers.
  const numeric=target=>target?.matches?.('input[inputmode="decimal"],input[inputmode="numeric"]');
  $('cwBriefForm').addEventListener('input',e=>{
    if(!numeric(e.target))return;const before=e.target.value,after=asciiNumberText(before);if(after===before)return;
    const start=e.target.selectionStart,end=e.target.selectionEnd;e.target.value=after;try{e.target.setSelectionRange(start,end);}catch(err){}
  },true);
  $('cwBriefForm').addEventListener('change',e=>{if(numeric(e.target)){const tidy=normalizeNumberText(e.target.value);if(tidy!==e.target.value)e.target.value=tidy;}},true);
  $('cwAddRequirement').addEventListener('click',()=>{add();draft();showQuestions();});
  $('cwBriefForm').addEventListener('input',e=>{
    if(e.target.id==='cwConfirmed')return;
    if(e.target.id==='cwBrief'){
      syncCount();
      if(routed&&!follows(routed,brief.value)){routed=null;syncRoute();}
      closeStarterPreview();syncStarterFields();
      analysis=null;savedRequirements=[];cards.replaceChildren();sources.replaceChildren();questions.replaceChildren();
      notice.textContent='';
      questionTitle.hidden=questions.hidden=true;syncPanel();
    }else{
      linkedFields.delete(e.target.id);const row=e.target.closest?.('tr');if(row?.dataset)delete row.dataset.read;
      showQuestions();
    }
    draft();
  });
  return {
    // A visitor's own words put in the empty box, or taken out of it again, as if typed; the
    // ready designs give way to them (ui/guest-brief-transfer.mjs).
    setGuestBrief(text){
      first.hidden=true;brief.value=text;
      brief.dispatchEvent(new Event('input',{bubbles:true}));
      syncFirst(designed);
    },
    offerGuestCopy(text){
      const box=guestCopy=el('details',null,starterGroup);
      el('summary','وصف الزائر متاح للنسخ. احتفظنا بوصف مشروعك الحالي.',box);
      const copy=el('textarea',null,box);
      copy.readOnly=true;copy.value=text;copy.setAttribute('aria-label','وصف الزائر للنسخ');
      const close=el('button','إغلاق وحذف هذه النسخة',box);close.type='button';
      close.addEventListener('click',()=>box.remove());
    },
    hasOwn,
    checkDesign:decisions.check,doubts:decisions.doubts,
    // doubts (a list): what the words seem to say against the boxes and the table, kept there and not thrown.
    program(doubts=null,home=null){try{decisions.check({quick:true,doubts});const data=input();if(!data.brief.trim())data.brief=planBrief()||'';return buildBriefProgram(data,doubts,home);}catch(e){showQuestions();throw e;}},
    // The plot and floors the client stated, for a full design (review #1): the brief's
    // explicit numbers, and the step ١ fields when they are ``shown``. Folded away, a box his
    // words do not speak of is still his; one they overrule gives way to them and is named (``left``).
    stated(brief,shown,doubts){
      const typed={width:$('cwWidth').value,depth:$('cwDepth').value,levels:$('cwLevels').value},left=[];
      if(!shown){
        const said=analyzeBrief(String(brief||'').trim()).candidates,num=v=>Number(normalizeNumberText(v));
        for(const [key,metric,sides] of [['width','site_width_m',1],['depth','site_depth_m',1],['levels','level_count',0]]){
          const value=typed[key];if(!String(value).trim())continue;
          const of=said.filter(c=>c.metric===metric||sides&&/^site_/.test(c.metric)&&c.source==='inferred').map(c=>c.expected);
          const area=sides&&!of.length&&plotConflict(brief,key==='width'?num(value):null,key==='depth'?num(value):null,'التصميم');
          if(!of.length&&!area)continue;
          if(!of.includes(num(value))&&!linkedFields.has(fields[metric]))left.push(metricLabels[metric]);
          typed[key]='';
        }
      }
      return {...buildStatedProgram({brief,...typed,read:Object.keys(fields).filter(metric=>linkedFields.has(fields[metric]))},doubts),left};
    },
    // What the building's own boxes and the table hold beyond the land and the floors, for a full
    // design (core/typed-lines.mjs). linked(id): a box that only follows an example's words.
    boxes(){const own=id=>linkedFields.has(id)?'':$(id).value;return {building:[own('cwBldWidth'),own('cwBldDepth')],rows:rows()};},
    linked:id=>linkedFields.has(id),
    // Confirmed values from another reader (the smart-reading card): fields or requirement rows.
    useValues(values){for(const value of values)apply(value);},
    fill(data,typology){
      guestCopy?.remove();guestCopy=null;
      let saved=null;try{saved=JSON.parse(localStorage.getItem(storageKey())||'null');}catch(e){}
      linkedFields=new Set(starterFieldIds.filter(id=>Array.isArray(saved?.starterFields)&&saved.starterFields.includes(id)));
      routed=briefStarters.find(starter=>!starter.type&&starter.id===saved?.designerExample&&follows(starter,saved.brief))||null;
      // Emptied first: a box the project says nothing of holds nothing from the one before.
      $('cwRequirements').replaceChildren();savedRequirements=[];restoreFields($,['cwBrief','cwType',...Object.values(fields)],null);
      if(saved&&typeof saved==='object'&&!Array.isArray(saved)){
        $('cwBrief').value=typeof saved.brief==='string'?saved.brief:'';$('cwType').value=saved.type||'residential';
        $('cwWidth').value=saved.w??'';$('cwDepth').value=saved.d??'';$('cwLevels').value=saved.levels??'';
        $('cwBldWidth').value=saved.bw??'';$('cwBldDepth').value=saved.bd??'';
        savedRequirements=Array.isArray(saved.savedRequirements)?saved.savedRequirements:[];
        // A draft kept before the boxes followed the words of the version they were filled from.
        if(!(saved.v>=2))dropVersionSizes(saved,data);
        for(const r of (Array.isArray(saved.rows)?saved.rows:[]).slice(0,97))if(r&&typeof r==='object'&&tableMetric(r.metric))addRead(r,r.read);
      }else if(data?.brief){
        $('cwBrief').value=typedText(data.brief,fromList(data.requirements));savedRequirements=data.requirements||[];
        // The table holds the owner's own rows. Per-floor rows come from the confirmed program card, the
        // flats and rooms of a chosen option and the villa program from step 02 (each adds them again),
        // and his review decisions belong to the version he decided on (owner launch test 2026-12-02,
        // A-7: «أقبل غرفة بلا نافذة» rows and the design's own flat count refused a new generation).
        for(const r of savedRequirements){if(!ownRow(r))continue;const id=fields[r.metric];if(id){$(id).value=r.expected??'';if(readFromWords(r))linkedFields.add(id);}else addRead(r,readFromWords(r));}
        if(typology==='warehouse')$('cwType').value='warehouse';
      }
      // Restoring a local draft or cloud revision is not a fresh confirmation.
      showStarters();syncRoute();syncReady();syncCount();decisions.restore(saved?.decisions);$('cwConfirmed').checked=false;showQuestions();
      // The box now holds this project's own text; the one before it may have hidden the ready designs.
      first.hidden=true;syncFirst(designed);
    },
    // The examples ACS keeps a ready design for (ids, from the workspace's ``ready_examples``);
    // ``opened``: the labels of those already saved in this project; ``hasDesign``: this
    // project has a version, so an example opens in a new project; ``running``: so does a design under way.
    setReadyExamples(ids,{opened=[],hasDesign=false,running=false}={}){
      ready=new Set(Array.isArray(ids)?ids.filter(id=>typeof id==='string'):[]);
      readyOpened=new Set(opened);designed=!!hasDesign;readyElsewhere=!!hasDesign||!!running;
      let anyReady=false;
      for(const button of starterButtons.querySelectorAll('[data-brief-starter]')){
        const on=ready.has(button.dataset.briefStarter);button.toggleAttribute('data-ready',on);anyReady||=on;
        if(on){button.title='له تصميم جاهز يُفتح مجانًا';button.setAttribute('aria-describedby','cwReadyKey');}
        else{button.removeAttribute('title');button.removeAttribute('aria-describedby');}
      }
      readyKey.hidden=!anyReady;
      syncReady();syncFirst(!!hasDesign);
    },
    // The way on changed (the designer, or the quick generator opened): its limit.
    syncCount,
    // The AI designer on or off for this account (workspace state): designer-only
    // examples are offered with it alone.
    setDesigner(on){if(designer===(on===true))return;designer=on===true;
      // Put decisions above the paid action without separating the microphone from the input.
      const submit=$('cwDesignFull');
      if(designer&&submit)submit.before(choices);else read.before(choices);
      showStarters();syncRoute();},
    // The designer-only example the description came from ({id,label}), or null.
    designerExample(){return routed&&designer?{id:routed.id,label:routed.label}:null;},
  };
}
