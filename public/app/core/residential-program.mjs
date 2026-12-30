import {flatRooms,flatsEachFloor,roomTotals,NEGATION,NOT_NEEDED,IN_CLAUSE,ONLY_ASKED,EXCEPT,ruledOutWords,asciiNumberText} from './brief-program.mjs';
const normalize = text => text.normalize('NFKC').replace(/[٠-٩۰-۹]/g,c=>String(c.charCodeAt(0)>0x6ef?c.charCodeAt(0)-0x6f0:c.charCodeAt(0)-0x660)).replace(/[أإآ]/g,'ا').replace(/ة/g,'ه');
const words = {'واحد':1,'واحده':1,'اثنين':2,'اثنتين':2,'ثلاث':3,'ثلاثه':3,'اربع':4,'اربعه':4,'خمس':5,'خمسه':5,'ست':6,'سته':6};
const quantity = v => words[v] || Number(v);
export function readResidential(text) {
  const s=normalize(text), out={};
  const n='(\\d{1,3}|ثلاثه?|اربعه?|خمسه?|سته?)';
  const unit=s.match(new RegExp(n+'\\s*(?:شقق|شقه|وحدات سكنيه|apartments?|flats?)','i'));
  if(unit){out.units=quantity(unit[1]);out.scope=/في\s*كل\s*(?:دور|طابق)|كل\s*(?:دور|طابق)\s*\d|لكل\s*(?:دور|طابق)|per\s*(?:floor|storey)/i.test(s)?'per_level':'total';out.unitEvidence=unit[0];}
  if(/شقتين|شقتان/.test(s)){out.units=2;out.scope=/كل\s*(?:دور|طابق)/.test(s)?'per_level':'total';}
  // «وفي كل دور شقة» and «شقة واحدة في كل دور»: one flat on every floor.
  const single=out.units?null:s.match(/(?:كل|لكل)\s*(?:دور|طابق)\s*(?:فيه\s+|به\s+)?(?:ال)?شقه(?:\s+واحده)?(?![ء-ي])|(?:^|[\s،.,])(?:ال)?شقه\s+(?:واحده\s+)?(?:في|لكل|بكل)\s*(?:كل\s*)?(?:دور|طابق)(?![ء-ي])/);
  if(single){out.units=1;out.scope='per_level';out.unitEvidence=single[0].trim();}
  // «يحتوي كل دور على 3 شقق»: three on every floor, never three in the whole building.
  const each=flatsEachFloor(text);
  if(each&&(out.units!==each.n||out.scope!=='per_level')){out.units=each.n;out.scope='per_level';out.unitEvidence=each.evidence;}
  const floors=s.match(new RegExp(n+'\\s*(?:ادوار|طوابق|floors?)','i'));
  if(floors)out.levels=quantity(floors[1]);else if(/دورين|دوران|طابقين|طابقان/.test(s))out.levels=2;
  const bedrooms=s.match(new RegExp('(?:كل شقه|لكل شقه|في الشقه)[^؛\\n]{0,35}?'+n+'\\s*غرف(?:ه)?\\s*نوم'));
  // FV-1: «كل شقة: غرفة نوم رئيسية … وثلاث غرف نوم» is 4, as the flat's counts are read (flatRooms).
  const flatBeds=flatRooms(text).find(c=>c.role==='bedroom');
  if(flatBeds)out.bedrooms=flatBeds.expected;else if(bedrooms)out.bedrooms=quantity(bedrooms[1]);
  if(readGuests(text)==='separate')out.guests='separate';
  // FB-43 (live job 0d5f77ae): «كل شقة: … ومجلس 4.0 × 5.0 م صافي قريب من مدخل الشقة» asks for a
  // majlis in every flat; the cards offered «0 مجلس» and the confirmed rows dropped it.
  else if(flatMajlis(s))out.guests='separate';
  // The street side: «الواجهة الشمالية … على الشارع», «الشارع من الشمال», «أرض شمالية».
  const sides=new Set(),side={شمال:'N',جنوب:'S',شرق:'E',غرب:'W'};
  for(const m of s.matchAll(/واجهه\s+(?:ال)?(شمال|جنوب|شرق|غرب)يه[^.\n؛]{0,40}?(?:على|علي|تطل\s+على|مطله\s+على)\s+(?:ال)?شارع(?![ء-ي])/g))sides.add(side[m[1]]);
  for(const m of s.matchAll(/(?:^|[\s،.,])و?(?:ال)?شارع\s+(?:(?:من|في)\s+)?(?:(?:ال)?(?:جهه|ناحيه)\s+)?(?:ال)?(شمال|جنوب|شرق|غرب)(?:ي|يه)?(?![ء-ي])/g))sides.add(side[m[1]]);
  for(const m of s.matchAll(/(?:^|[\s،.,])(?:ال)?(?:ارض|قطعه)\s+(شمال|جنوب|شرق|غرب)يه(?![ء-ي])/g))sides.add(side[m[1]]);
  if(sides.size===1)out.street=[...sides][0];
  // «مواقف في القبو»، «مواقف السيارات بالقبو»، «قبو للمواقف»: «مكان المواقف» «في قبو» (launch test round 3,
  // L3-5: it stayed «تلقائي», and «التالي» asked where the parking goes). The server reads the same words
  // (acs_residential_manifest.BASEMENT_PARKING).
  // FB-04 (S0-03): a basement the brief rules out («بدون قبو للمواقف», «مابي مواقف في القبو», «القبو
  // مو لازم») is never chosen for him.
  const said=BASEMENT_PARKING.exec(s);
  if(said&&!ruledOutWords(text,'basement')&&!parkingNegated(s,said))out.parking='none';
  return out;
}
// The guests' majlis his words ask for on its own («مجلس مستقل»، «مجلس ضيوف مستقل») or rule out
// («بدون مجلس»، «بدون مجلس ضيوف مستقل»): 'separate', 'none' or ''. A plain «مجلس» says neither.
const MAJLIS_WORD=/(?<![ء-ي])(?:[وب]?ال|[وب])?مجلس(?![ء-ي])(?:\s+(?:(?:ال|لل)?(?:ضيوف|رجال|رجالي?))){0,1}(?<own>\s*(?:منفصل|مستقل)(?![ء-ي]))?/g;
// «بدون مجلس نساء»، «بدون مجلس في الدور الأول» rule out another majlis, or one place for it.
const OTHER_MAJLIS=/^\s+(?:(?:ال|لل)?(?:نساء|نسائي|حريم|سيدات|عائل|عوائل|اهل|خارجي|ثاني|ثان|اضافي|اخر|عربي|شعبي|شتوي|صيفي)\S*|(?:في\s+|ب)(?:ال)?(?:دور|طابق|ملحق|سطح|حوش|قبو))(?![ء-ي])/;
export function readGuests(text){
  const s=normalize(String(text??'')).replace(/ى/g,'ي');let said='';
  for(const m of s.matchAll(MAJLIS_WORD)){
    const clause=s.slice(0,m.index).split(/[،,.؛;\n]/).pop();
    if(new RegExp('(?:^|\\s)(?:'+NEGATION+')\\s+$','u').test(clause)){if(!OTHER_MAJLIS.test(s.slice(m.index+m[0].length)))said=said||'none';}
    else if(m.groups.own)return 'separate';
  }
  return said;
}
// Where his words put the cars: 'none' in a basement (as «مكان المواقف» names it), 'pilotis' under
// the building, or ''.
const UNDER_PARKING=/(?:مواقف|موقف)(?:\s+(?:ال)?سيارات)?\s+تحت\s+(?:ال)?(?:مبني|عماره|بيت|فيلا|فله|دور)|(?:ال)?بيلوتي/;
export function readParkingPlace(text){
  const s=normalize(String(text??'')).replace(/ى/g,'ي'),basement=readResidential(String(text??'')).parking;
  if(basement)return basement;
  const under=UNDER_PARKING.exec(s);
  return under&&!parkingNegated(s,under)?'pilotis':'';
}
// A majlis named in the flat's own words («كل شقة: …، ومجلس …»), not ruled out in its clause.
const FLAT_PART=/(?:^|[\s،,:(])(?:في\s+|ل)?كل\s+شقه[\s\S]*?(?=(?<![0-9])\.|\.(?![0-9])|[\n؛]|$)/g;
function flatMajlis(s){
  for(const part of s.match(FLAT_PART)||[])for(const m of part.matchAll(/(?<![ء-ي])(?:[وب]?ال|[وب])?مجلس(?![ء-ي])/g)){
    const clause=part.slice(0,m.index).split(/[،,.؛]/).pop();
    if(!new RegExp('(?:^|\\s)(?:'+NEGATION+')(?:\\s|$)','u').test(clause))return true;
  }
  return false;
}
// The words around «مواقف في القبو» negate it anywhere in its own clause (FB-04 round 2, GM 5):
// a negation before it («ما نبي ابدا ابدا مواقف في القبو»، «لا نبي تكون المواقف في القبو»), or
// «مو لازم» / «ماله داعي» / «ما نبيها» after it. «ما نبي غير مواقف في القبو» asks for it and «كل
// شي الا مواقف في القبو» rules it out, as acs_brief_check reads them (ONLY_ASKED, EXCEPT). Another
// clause's negation («بدون محلات، مواقف السيارات بالقبو») does not reach it.
const CLAUSE_END=/[.،,؛;\n]/;
const PARKING_EXCEPT=new RegExp('(?:^|\\s)'+EXCEPT+'\\s+$','u');
const PARKING_ONLY=new RegExp('(?:^|\\s)(?:'+NEGATION+')\\s+(?:'+IN_CLAUSE+'){0,2}'+ONLY_ASKED+'\\s+$','u');
const PARKING_NOT=new RegExp('(?:^|\\s)(?:'+NEGATION+')\\s','u');
const PARKING_NOT_AFTER=new RegExp('(?:^|\\s)(?:'+NOT_NEEDED+'|[وف]?ما\\s*(?:ا?بي|نبي|ا?بغا|نبغا)(?:ه|ها|هم)(?!\\S))','u');
function parkingNegated(s,said){
  const before=s.slice(0,said.index), from=Math.max(...[...'.،,؛;\n'].map(c=>before.lastIndexOf(c)))+1;
  const after=s.slice(said.index+said[0].length), to=after.search(CLAUSE_END);
  // ى as ي, as acs_brief_check.plain writes it: «لا تنسى» is the negation words' «لا تنسي».
  const head=before.slice(from).replace(/ى/g,'ي'), tail=(to<0?after:after.slice(0,to)).replace(/ى/g,'ي');
  if(PARKING_EXCEPT.test(head))return true;
  if(PARKING_ONLY.test(head))return false;
  return PARKING_NOT.test(head)||PARKING_NOT_AFTER.test(tail);
}
const BASEMENT_PARKING=/(?:مواقف|موقف)(?:\s+(?:ال)?سيارات)?\s+(?:في\s+|ب)(?:ال)?(?:قبو|بدروم|بيسمي?نت)|(?:ال)?(?:قبو|بدروم|بيسمي?نت)\s+(?:لل|ل)?(?:مواقف|سيارات)|basement\s+(?:car\s+)?parking|parking\s+(?:in|at)\s+(?:the\s+)?basement/i;
// The city a description names («في الرياض», «بمدينة جدة»), for «المدينة»; '' when it names none.
const CITY=/(?:^|[\s،.])(?:في|بمدينة|مدينة)\s+(الرياض|جدة|الدمام|مكة المكرمة|مكة|المدينة المنورة|الخبر|الطائف|تبوك|أبها|بريدة|حائل|جازان|نجران|الأحساء|الجبيل|ينبع)(?![\p{L}])/u;
export function readCity(text){return CITY.exec(String(text??''))?.[1]||'';}
export function residentialOptions({units,scope='total',levels,width,depth,bedrooms,bathrooms,guests='suggest',purpose='unknown'}) {
  units=Number(units);levels=Number(levels);
  if(!Number.isInteger(units)||units<1||units>100||!Number.isInteger(levels)||levels<1||levels>30)throw new Error('حدد عدد الشقق والأدوار للمقارنة.');
  const total=scope==='per_level'?units*levels:units;
  if(total<levels)throw new Error('عدد الشقق أقل من الأدوار؛ وضّح توزيع الأدوار غير السكنية في وصفك.');
  const distribution=Array.from({length:levels},(_,i)=>Math.floor(total/levels)+(i<total%levels?1:0));
  const variants=[{id:'A',title:'صالة أوسع',bedrooms:2,majlis:0,why:'يعطي مساحة أكبر لاجتماع الأسرة.',tradeoff:'عدد غرف نوم أقل من خيار الأسرة الكبيرة.'},{id:'B',title:'غرف أكثر للأسرة',bedrooms:3,majlis:0,why:'يوفر غرفًا مستقلة لعدد أكبر من أفراد الأسرة.',tradeoff:'تقل المساحة المتاحة للصالة عند ثبات مساحة الشقة.'},{id:'C',title:'خصوصية الضيوف',bedrooms:2,majlis:1,why:'يفصل استقبال الضيوف عن حركة الأسرة.',tradeoff:'المجلس ومدخله يحتاجان مساحة إضافية.'}];
  // A fixed bedroom count gives every card the same bedrooms: «غرف أكثر للأسرة»
  // would then add none, so it is not offered (owner QA 2026-11-29, R-6).
  const fixedBeds=!(bedrooms===''||bedrooms==null);
  const offered=id=>!(fixedBeds&&id==='B');
  const wanted=guests==='separate'?'C':purpose==='family'&&offered('B')?'B':'A';
  return variants.map(o=>{
    const count=fixedBeds?Number(bedrooms):o.bedrooms, baths=bathrooms===''||bathrooms==null?2:Number(bathrooms);
    if(!Number.isInteger(count)||count<1||count>8||!Number.isInteger(baths)||baths<1||baths>8)throw new Error('راجع عدد غرف النوم ودورات المياه لكل شقة.');
    const majlis=guests==='separate'?1:guests==='none'?0:o.majlis;
    const areas={bedroom:12,living:o.id==='A'?24:18,kitchen:10,bathroom:4.5,majlis:18,circulation:10};
    const estimatedUnitArea=(count*areas.bedroom+areas.living+areas.kitchen+baths*areas.bathroom+majlis*areas.majlis+areas.circulation)*1.15;
    const available=Number(width)*Number(depth),required=estimatedUnitArea*Math.max(...distribution)+25;
    return {...o,bedrooms:count,bathrooms:baths,majlis,total,distribution,scope,units,areas,
      offered:offered(o.id),recommended:o.id===wanted,
      estimatedUnitArea:Math.round(estimatedUnitArea),requiredFloorArea:Math.round(required),
      feasible:Number.isFinite(available)&&available>0&&required<=available,
      feasibilityNote:'تقدير مساحة أولي يشمل حركة داخلية و15٪ للجدران و25 م² للنواة المشتركة؛ لا يشمل الارتدادات والمواقف. يفحص التوزيع والفتحات بعد التوليد.'};
  });
}

// Arabic names of the apartment livability notes (acs_apartment_quality.py).
export const APARTMENT_ISSUE_NAMES = Object.freeze({
  APT_LIVING_SMALLER_THAN_BEDROOM: 'الصالة أصغر من غرفة نوم',
  APT_ROOM_PROPORTION: 'غرفة طويلة ضيقة (أطول من ضعف عرضها)',
  APT_UNITS_UNBALANCED: 'شقق الدور غير متوازنة',
  APT_LIFT_MISSING: 'مبنى من أربعة أدوار فأكثر بلا مصعد',
  APT_OPTION_LIVING_SMALL: 'الصالة أصغر مما يعد به خيار «صالة أوسع»',
  APT_DOOR_NARROW: 'باب أضيق من العرض المعتاد لغرفته',
  APT_FLATS_CONNECTED: 'باب بين شقتين مختلفتين',
  // Owner journey 2026-11-30: the maid room's narrowness note read «ملاحظة تحتاج المراجعة»
  // (acs_residential_access codes had no title). B13: the same code now also covers a
  // room below its minimum area (اشتراطات المباني السكنية، البند 4-1-5).
  ROOM_TOO_NARROW: 'غرفة أصغر أو أضيق من الحد الأدنى لاستخدامها',
  RESIDENTIAL_ACCESS_DISCONNECTED: 'فراغ لا يُوصل إليه من المدخل أو الدرج',
  RESIDENTIAL_OPENING_COLLISION: 'فتحتان متداخلتان في جدار واحد',
  DOOR_TWO_WIDTHS: 'باب واحد مكتوب بعرضين',
  // Review 2026-12-01 #6 (acs_life_safety.stair_advisories): stair notes of any dwelling.
  STAIR_FIT: 'غرفة درج لا تتسع لدرج بالحدود الدنيا',
  STAIR_FLIGHT_FITTED: 'قلبة درج رُسمت أضيق لتتسع في غرفتها',
  // FE-1 2026-12-08 (acs_life_safety.stair_review): blocking stair findings of any building.
  STAIR_ROOM_SHORT: 'غرفة الدرج لا تتسع لدرج بقلبتين وبسطة دور بالمقاسات التي تفحصها مراجعتنا',
  STAIR_DOOR_ON_FLIGHT: 'باب غرفة الدرج يفتح على القلبة',
  // FB-12: a stair whose floor landings are at opposite ends on two storeys (blocks), and
  // the main stair's width and landings against a planning value awaiting confirmation (a note).
  STAIR_FLIGHT_DISCONTINUOUS: 'الدرج لا يتصل بين دورين',
  STAIR_MAIN_WIDTH: 'عرض الدرج أو بسطته أقل من القيمة التخطيطية',
  STAIR_SHUT: 'درج لا باب له على أحد الأدوار',
  LIFT_OPENS_INTO_STAIR: 'المصعد يفتح داخل غرفة الدرج',
  // Audit 25 Dec 2026: every code that can stop an approval has its title here once
  // (test_named_refusals.py); without one the note read «ملاحظة تحتاج المراجعة».
  NO_EXTERIOR_DOOR: 'لا مدخل إلى المبنى من الخارج',
  VERTICAL_CORE_MISMATCH: 'درج أو مصعد لا يتصل بين الأدوار',
  BASEMENT_WITHOUT_STAIR: 'قبو بلا درج يصل إليه',
  OPENING_INCOMPLETE: 'باب أو نافذة بلا مقاس كامل',
  BEDROOM_DOOR_JUNCTION: 'جدار يضيّق فتحة باب غرفة النوم',
  // The same, for the plan's own geometry and the requirement rows (acs_plan_review).
  ROOM_OVERLAP: 'فراغان متداخلان',
  FEATURE_OVERLAP: 'بروز يتداخل مع فراغ آخر',
  OUTSIDE_SITE: 'فراغ خارج حدود الأرض',
  FEATURE_OUTSIDE_SITE: 'بروز خارج حدود الأرض',
  INVALID_RECT: 'فراغ بلا مقاس صالح',
  INVALID_ROOM_FEATURE: 'بروز أو شطف غير صالح',
  UNRESOLVED_SPACE: 'فراغ لم يكتمل تخطيطه',
  SITE_NOT_SPECIFIED: 'أبعاد الأرض غير محددة',
  DIMENSION_NOT_SPECIFIED: 'ارتفاع أو سماكة جدار غير محددة',
  LEVELS_NOT_SPECIFIED: 'الأدوار غير محددة',
  INVALID_LEVEL: 'دور غير مربوط بمخطط',
  INVALID_LEVEL_ELEVATION: 'منسوب دور غير صالح',
  NO_OCCUPIED_LEVEL: 'سطح بلا أدوار تحته',
  UNREFERENCED_TEMPLATE: 'مخطط دور غير مستخدم',
  EMPTY_TEMPLATE: 'دور بلا فراغات',
  EMPTY_MODEL: 'المخطط بلا أدوار',
  NON_FINITE_MEASUREMENT: 'قياس غير صالح',
  ADDITIONAL_ISSUES_OMITTED: 'ملاحظات أخرى غير معروضة',
  INVALID_REQUIREMENT: 'متطلب لا يمكن فحصه كما كُتب',
  INVALID_REQUIREMENT_SELECTOR: 'متطلب لا يمكن فحصه كما كُتب',
  INVALID_EXPECTATION: 'متطلب لا يمكن فحصه كما كُتب',
  REQUIREMENT_METRIC_NOT_SUPPORTED: 'متطلب لا يمكن فحصه كما كُتب',
  REQUIREMENT_METRIC_NOT_APPLICABLE: 'متطلب لا ينطبق على هذا المبنى',
  INVALID_PROVENANCE: 'متطلب لا يظهر مصدره في وصفك',
  MISSING_SOURCE_EVIDENCE: 'متطلب لا يظهر مصدره في وصفك',
  INVALID_SOURCE_SPAN: 'متطلب لا يظهر مصدره في وصفك',
  SOURCE_SPAN_MISMATCH: 'متطلب لا يظهر مصدره في وصفك',
});

// ── One villa or house: the step-01 villa program ───────────────────────────
// The fields become confirmed requirement rows (room_count per role and
// ensuite_bedroom_count) that the server measures; acs_villa_program.py checks
// the livability rules the counts cannot see. Defaults are stated, editable
// planning assumptions.
export const VILLA_SOURCE = 'brief:villa-program';
export const VILLA_DEFAULTS = Object.freeze({bedrooms: 4, master: true, maid: false, driver: false});
export const VILLA_LIMITS = Object.freeze({bedrooms: 10, bathrooms: 14});
const whole = (text, label, lo, hi) => {
  const s = normalize(String(text ?? '')).replace(/[\s‎‏]/g, '');
  if (s === '') return null;
  const n = Number(s);
  if (!/^[0-9]+$/.test(s) || n < lo || n > hi) throw new Error(label + ': أدخل عددًا صحيحًا من ' + lo + ' إلى ' + hi + '.');
  return n;
};
const yes = v => v === true || v === 'yes';
/** Resolve the villa fields (text as typed, Arabic-Indic digits accepted) with
 *  their defaults: 4 bedrooms, a master suite, bathrooms = bedrooms + 1 (the
 *  guest WC) plus one WC per service room, no maid's or driver's room. */
export function villaProgram({bedrooms = '', master = 'yes', bathrooms = '', maid = 'no', driver = 'no', levels = ''} = {}) {
  const beds = whole(bedrooms, 'غرف النوم', 1, VILLA_LIMITS.bedrooms) ?? VILLA_DEFAULTS.bedrooms;
  // FB-45: «كل غرفة بحمامها» (master 'all') is every bedroom with its own bathroom, not the master alone.
  // 'n:4' is «4 غرف بحمام خاص» counted in the brief (readVilla), never more than the bedrooms.
  const some = /^n:([0-9]+)$/.exec(String(master ?? ''));
  const suite = yes(master) || master === 'all' || !!some, hasMaid = yes(maid), hasDriver = yes(driver);
  const ensuite = master === 'all' ? beds : some ? Math.min(beds, Math.max(1, Number(some[1]))) : suite ? 1 : 0;
  const auto = beds + 1 + (hasMaid ? 1 : 0) + (hasDriver ? 1 : 0);
  const typed = whole(bathrooms, 'الحمامات ودورات المياه', 1, VILLA_LIMITS.bathrooms);
  const baths = typed ?? Math.min(auto, VILLA_LIMITS.bathrooms);
  // Live re-verify 2026-12-09 (N8): «ماستر بحمامها وثلاث غرف نوم، وحمامين، وغرفة سائق» on two
  // storeys was read as 3 bathrooms; 3 passed as the least (en-suite, guest WC, driver's WC),
  // so bedrooms 2-4 upstairs had no bathroom and the review refused the paid draft. Over
  // several storeys the guest WC on the ground floor serves no bedroom floor, so bedrooms
  // without their own bath need a shared bathroom of their own (acs_villa_program.bathroom_least).
  const floors = Number(normalize(String(levels ?? '')).replace(/[\s\u200e\u200f]/g, '')) || 1;
  const shared = floors > 1 && beds > ensuite ? 1 : 0;
  const least = ensuite + 1 + shared + (hasMaid ? 1 : 0) + (hasDriver ? 1 : 0);
  if (baths < least) {
    const error = new Error('الحمامات ودورات المياه (' + baths + ') أقل من الحد الأدنى لهذا البرنامج (' + least + '): '
      + (ensuite > 1 ? 'حمام خاص لكل غرفة من ' + ensuite + ' غرف نوم و' : suite ? 'حمام خاص لغرفة النوم الرئيسية و' : '') + 'دورة مياه للضيوف'
      + (shared ? ' وحمام مشترك يُدخل إليه من الممر لغرف النوم الأخرى' : '')
      + (hasMaid || hasDriver ? ' ودورة مياه لكل غرفة خدمة' : '') + '. اجعل العدد ' + least + ' أو أكثر.');
    Object.assign(error, {code: 'VILLA_BATHROOMS_TOO_FEW', count: baths, least});
    throw error;
  }
  return {bedrooms: beds, master: suite, ensuite, bathrooms: baths, autoBathrooms: typed == null, maid: hasMaid, driver: hasDriver};
}
// Arabic counting: 1 مفرد، 2 مثنى، 3–10 جمع، 11+ مفرد.
const counted = (n, one, two, few, many) => n === 1 ? one : n === 2 ? two : n >= 3 && n <= 10 ? n + ' ' + few : n + ' ' + many;
export const bedroomsText = n => counted(n, 'غرفة نوم واحدة', 'غرفتا نوم', 'غرف نوم', 'غرفة نوم');
export const bathroomsText = n => counted(n, 'حمام واحد', 'حمامان', 'حمامات ودورات مياه', 'حمامًا ودورة مياه');
// What the count leaves for the bedrooms without their own bath (N8), said so the owner
// sees who uses which. None left passes only on one storey, where the guest WC serves them.
function sharedText(p) {
  const own = ownBaths(p), family = p.bedrooms - own;
  if (family < 1) return '';
  const rest = p.bathrooms - 1 - own - (p.maid ? 1 : 0) - (p.driver ? 1 : 0);
  return rest < 1 ? '، وتستخدم غرف النوم الأخرى دورة مياه الضيوف'
    : ' و' + counted(rest, 'حمام مشترك', 'حمامان مشتركان', 'حمامات مشتركة', 'حمامًا مشتركًا') + ' لغرف النوم الأخرى';
}
const ownBaths = p => p.ensuite ?? (p.master ? 1 : 0);
const suiteText = p => ownBaths(p) > 1 ? (ownBaths(p) === p.bedrooms ? 'كل غرفة نوم بحمام خاص' : ownBaths(p) + ' منها بحمام خاص')
  : p.master ? 'منها غرفة نوم رئيسية بحمام خاص' : '';
/** One line for the owner: what the program asks for, defaults included. */
export function villaSummary(p) {
  return bedroomsText(p.bedrooms) + (suiteText(p) ? '، ' + suiteText(p) : '') + '؛ '
    + bathroomsText(p.bathrooms) + ' منها دورة مياه للضيوف' + (ownBaths(p) > 1 ? ' والحمامات الخاصة' : p.master ? ' والحمام الخاص' : '')
    + (p.maid || p.driver ? ' ودورة مياه لكل غرفة خدمة' : '') + sharedText(p) + (p.autoBathrooms ? ' (تلقائي)' : '') + '؛ '
    + (p.maid ? 'غرفة خادمة' : 'بدون غرفة خادمة') + '؛ ' + (p.driver ? 'غرفة سائق' : 'بدون غرفة سائق') + '.';
}
/** Confirmed requirement rows for the program: [{metric, role?, expected, label}]. */
export function villaRows(p) {
  const rows = [{metric: 'room_count', role: 'bedroom', expected: p.bedrooms, label: 'غرف النوم في الفيلا'}];
  if (ownBaths(p)) rows.push({metric: 'ensuite_bedroom_count', expected: ownBaths(p), label: 'غرف نوم بحمام خاص'});
  rows.push({metric: 'room_count', role: 'bathroom', expected: p.bathrooms, label: 'الحمامات ودورات المياه في الفيلا'});
  if (p.maid) rows.push({metric: 'room_count', role: 'maid_room', expected: 1, label: 'غرفة الخادمة'});
  if (p.driver) rows.push({metric: 'room_count', role: 'driver_room', expected: 1, label: 'غرفة السائق'});
  return rows;
}
/** Bedrooms, bathrooms and service rooms written in a villa brief («٥ غرف نوم»، «غرفة
 *  خادمة»). The counts are the building's totals as the review reads them (roomTotals):
 *  «غرفة نوم رئيسية بحمامها، وثلاث غرف نوم، وحمامين» is 4 bedrooms and 3 bathrooms, a
 *  driver's room is not a bedroom (FV-1). A total the brief leaves open, or gives only
 *  roughly or floor by floor, fills nothing; a stated minimum fills its least. */
// FB-45 (baseline Q05, Q08): «كل غرفة بحمامها»، «كل وحده بحمامها»، «جميع الغرف بحمامات خاصة».
const EACH_ENSUITE = /(?:^|[\s،,.])(?:[وب]?ل?كل|[وب]?جميع)\s+(?:(?:ال)?غرف[هة]?(?:\s+(?:ال)?نوم)?|واحد[هة]?|وحد[هة]|منها|منهم)\s+(?:لها\s+|فيها\s+|مع\s+)?(?:ب|ب?ال)?حمام(?:ها|ه|ات)?(?:\s|$|[،,.؛])/u;
const EACH_ENSUITE_AFTER = /(?<![ء-ي])حمام(?:ات)?\s+(?:خاص[هة]?\s+)?ل?كل\s+(?:(?:ال)?غرف[هة]?|واحد[هة]?)(?![ء-ي])/u;
const SUITE_WORDS = {اثنتين: 2, اثنين: 2, ثلاث: 3, ثلاثه: 3, اربع: 4, اربعه: 4, خمس: 5, خمسه: 5, ست: 6, سته: 6, سبع: 7, سبعه: 7, ثمان: 8, ثماني: 8, تسع: 9, عشر: 10};
const SUITE_COUNT = new RegExp('(?:^|\\s)(' + Object.keys(SUITE_WORDS).join('|') + '|[0-9٠-٩]+)\\s+غرف(?![ء-ي])(?![\\s\\S]*غرف)', 'u');
// «3 من غرف النوم بحمام خاص»، «بدون حمام خاص لغرفة النوم الرئيسية»: as «جناح رئيسي بحمام خاص» is sent
// with a full design (typed-lines.mjs), so the box is read back from it.
const SOME_ENSUITE = /(?<![0-9])([0-9]{1,2})\s+من\s+غرف\s+(?:ال)?نوم\s+بحمام\s+خاص/u;
const NO_MASTER_ENSUITE = /بدون\s+حمام\s+خاص\s+لغرفه\s+(?:ال)?نوم\s+(?:ال)?رئيسيه/u;
// The master bedroom's own bathroom, in his words («غرفة نوم رئيسية بحمامها»، «ماستر بحمام خاص»).
const MASTER_BATH = /(?:غرف[ةه]\s+(?:ال)?نوم\s+(?:ال)?رئيسي[ةه]|(?:ال)?جناح\s+(?:ال)?رئيسي|(?:ال)?ماستر)(?:\s+(?:مع|لها|له|فيها|فيه))?\s+(?:و?ب|و)?(?:ال)?حمام(?:ها|ه)?(?:\s+(?:ال)?(?:خاص|داخلي|مستقل))?(?![ء-ي])/u;
export const masterBathWords = text => MASTER_BATH.exec(String(text ?? ''))?.[0] || null;
const EACH_ENSUITE_NOT = /(?:بدون|بلا|ما\s+(?:ابي|ابغى|ابغي|نبي))\s+(?:حمام\s+)?(?:خاص\s+)?ل?كل\s+غرف/u;
export function readVilla(text) {
  const s = normalize(String(text || '')), out = {};
  for (const t of roomTotals(String(text || ''))) {
    if (t.flat_scope || t.level !== null || (t.bound && !(t.bound === 'min' && t.said))) continue;
    out[t.family === 'bedroom' ? 'bedrooms' : 'bathrooms'] = t.expected;
  }
  // «بدون غرفة خادمة» names the room and rules it out.
  if (/غرف[هة]?\s*(?:ال)?(?:خادم|عامل|شغال)/.test(s) && !ruledOutWords(text, 'maid_room')) out.maid = 'yes';
  const each = EACH_ENSUITE.exec(s) || EACH_ENSUITE_AFTER.exec(s);
  if (each && !EACH_ENSUITE_NOT.test(s)) {
    // «وفوق اربع غرف كل وحده بحمامها» with a ground-floor bedroom besides: only the rooms counted
    // right before the clause have their own bathroom. With no count, or the villa's own, all do.
    const said = s.slice(0, each.index).split(/[.؛\n]/).pop(), n = SUITE_COUNT.exec(said);
    const count = n ? Number(SUITE_WORDS[n[1]] ?? asciiNumberText(n[1])) : null;
    out.master = count && out.bedrooms !== count ? 'n:' + count : 'all';
  } else if (SOME_ENSUITE.test(s)) out.master = 'n:' + SOME_ENSUITE.exec(s)[1];
  else if (NO_MASTER_ENSUITE.test(s)) out.master = 'no';
  if (/غرف[هة]?\s*(?:ال)?سائق/.test(s) && !ruledOutWords(text, 'driver_room')) out.driver = 'yes';
  return out;
}
/** The villa's boxes as the quick generator stated them in a saved version: {bedrooms, master,
 *  bathrooms, maid, driver}, or null when it did not. Only its own line («برنامج الفيلا: » with
 *  villaSummary of the program its rows give) is read; a full design's sentences are his words
 *  like any other (readVilla), so no second device adds a choice he never made. */
export function villaFields(brief, requirements) {
  const rows = Array.isArray(requirements) ? requirements : [];
  const n = (metric, role) => { const r = rows.find(r => r?.metric === metric && (r.role || '') === role && Number.isInteger(r.expected)); return r ? r.expected : null; };
  const bedrooms = n('room_count', 'bedroom'), bathrooms = n('room_count', 'bathroom'), own = n('ensuite_bedroom_count', '') ?? 0;
  if (!bedrooms || !bathrooms) return null;
  const p = {bedrooms, master: own > 0, ensuite: own, bathrooms, autoBathrooms: false, maid: !!n('room_count', 'maid_room'), driver: !!n('room_count', 'driver_room')};
  const lines = String(brief ?? '').split('\n');
  if (!lines.some(l => [false, true].some(autoBathrooms => l === 'برنامج الفيلا: ' + villaSummary({...p, autoBathrooms})))) return null;
  return {bedrooms, master: !own ? 'no' : own === 1 && bedrooms > 1 ? 'yes' : own === bedrooms ? 'all' : 'n:' + own, bathrooms, maid: p.maid ? 'yes' : 'no', driver: p.driver ? 'yes' : 'no'};
}

/** Where to change a villa's bathroom count that is below its least (N10), or null.
 *  Live re-verify 2026-12-09: «… وحمامين» was read as 3 and refused, the owner set 4 in
 *  the table as told, and «تعارض بين الوصف والحقول» stopped him: the brief and the table
 *  must agree, so a count the brief states is changed in the brief. «وحمامين وحمام»،
 *  «وثلاث حمامات» and «و3 حمامات» all read as 4 there. */
export function bathroomsHint(error, brief) {
  if (error?.code !== 'VILLA_BATHROOMS_TOO_FEW') return null;
  let said = null;
  for (const t of roomTotals(String(brief || '')))
    if (t.family === 'bathroom' && t.level === null && !(t.bound && !(t.bound === 'min' && t.said))) said = t;
  if (!said || said.expected !== error.count) return null;
  return ' هذا العدد مقروء من وصفك («' + said.evidence + '»)، فأضف في الوصف '
    + counted(error.least - error.count, 'حمامًا واحدًا', 'حمامين', 'حمامات', 'حمامًا')
    + ' على ما ذكرته، ثم اضغط «اقرأ الأرقام من وصفي» ثم «استخدام كل القيم».';
}
// Three villa concepts that differ in what they give space to. Areas are
// planning assumptions (m²), not a design: each card's estimate is the sum of
// its rooms plus walls and circulation.
const VILLA_VARIANTS = [
  {id: 'A', title: 'بيت عائلي مدمج', factor: 1.15,
   areas: {bedroom: 13, master: 18, ensuite: 5, bath: 4.5, guestWc: 2.5, majlis: 20, living: 24, dining: 12, kitchen: 12, entrance: 6, service: 9, stairs: 12},
   rooms: 'مجلس بجوار المدخل، صالة أسرة مفتوحة على الطعام، مطبخ',
   why: 'أقل مساحة مبنية لنفس عدد الغرف، فتبقى مساحة أكبر للحديقة والمواقف.',
   tradeoff: 'الضيوف والأسرة يتشاركون المدخل، والغرف بمقاسات اقتصادية.'},
  {id: 'B', title: 'فصل الضيوف عن العائلة', factor: 1.2,
   areas: {bedroom: 14, master: 20, ensuite: 6, bath: 4.5, guestWc: 3, majlis: 28, guestDining: 16, guestEntrance: 6, living: 28, dining: 12, kitchen: 14, entrance: 6, service: 9, stairs: 12},
   rooms: 'مدخل ومجلس ومقلط ودورة مياه للضيوف منفصلة، ومدخل وصالة وطعام للأسرة، مطبخ',
   why: 'يدخل الضيوف إلى المجلس دون المرور بمنطقة الأسرة.',
   tradeoff: 'مدخلان ومقلط يحتاجان مساحة إضافية في الدور الأرضي.'},
  {id: 'C', title: 'جناح رئيسي واسع', factor: 1.2,
   areas: {bedroom: 14, master: 26, ensuite: 9, dressing: 6, bath: 4.5, guestWc: 2.5, majlis: 22, living: 28, dining: 14, kitchen: 14, entrance: 6, service: 9, stairs: 12},
   rooms: 'جناح رئيسي بحمام واسع وغرفة ملابس، مجلس، صالة أسرة، طعام، مطبخ',
   why: 'غرفة نوم رئيسية أوسع مع غرفة ملابس وحمام أكبر.',
   tradeoff: 'تصغر الصالة أو الغرف الأخرى إن ضاقت المساحة المبنية.'},
];
/** Villa option cards: {id, title, roomsText, why, tradeoff, estimatedArea, available, feasible, recommended}.
 *  ``buildable`` is the footprint (m²) left by the setbacks, or null when unknown. */
export function villaOptions(program, {levels = 1, buildable = null, guests = 'suggest'} = {}) {
  const floors = Number.isInteger(Number(levels)) && Number(levels) >= 1 ? Number(levels) : 1;
  const available = Number.isFinite(buildable) && buildable > 0 ? Math.round(buildable * floors) : null;
  return VILLA_VARIANTS.map(v => {
    const a = v.areas, others = program.bedrooms - (program.master ? 1 : 0), own = ownBaths(program);
    const shared = program.bathrooms - 1 - own - (program.maid ? 1 : 0) - (program.driver ? 1 : 0);
    let sum = others * a.bedroom + (program.master ? a.master + a.ensuite + (a.dressing || 0) : a.bedroom) + Math.max(0, own - 1) * a.ensuite
      + Math.max(0, shared) * a.bath + a.guestWc + a.majlis + (a.guestDining || 0) + (a.guestEntrance || 0)
      + a.living + a.dining + a.kitchen + a.entrance + (program.maid ? a.service + 2.5 : 0) + (program.driver ? a.service + 2.5 : 0)
      + (floors > 1 ? a.stairs * floors : 0);
    const estimatedArea = Math.round(sum * v.factor);
    return {...v, villa: true, program, levels: floors, estimatedArea, available,
      feasible: available == null || estimatedArea <= available,
      recommended: guests === 'separate' ? v.id === 'B' : v.id === 'A',
      roomsText: bedroomsText(program.bedrooms) + (own > 1 ? (own === program.bedrooms ? ' كلها بحمام خاص' : '، ' + own + ' منها بحمام خاص') : program.master ? ' منها رئيسية بحمام خاص' : '') + '، ' + bathroomsText(program.bathrooms)
        + '، ' + v.rooms + (program.maid ? '، غرفة خادمة' : '') + (program.driver ? '، غرفة سائق' : '') + '.'};
  });
}
// Arabic names of the villa review findings (acs_villa_program.py) and scope.
export const VILLA_ISSUE_NAMES = Object.freeze({
  VILLA_ELDER_ROOM: 'غرفة الأجداد في دور المدخل',
  VILLA_ELDER_BATH_ROUTE: 'طريق الأجداد إلى الحمام',
  VILLA_ELDER_BATH_FAR: 'الحمام بعيد عن غرفة الأجداد',
  VILLA_ELDER_CORRIDOR: 'عرض الممر إلى حمام الأجداد',
  VILLA_OVERNIGHT_ROOM: 'غرفة مستقلة لمبيت الضيوف',
  VILLA_OVERNIGHT_ENTRY: 'طريق الضيوف إلى غرفة المبيت',
  VILLA_FAMILY_BATH_ROUTE: 'خصوصية مسار غرف النوم إلى الحمام',
  VILLA_BATH_PRIVACY: 'خصوصية باب الحمام',
  VILLA_AGGREGATE_ROOM: 'فراغ واحد يجمع عدة غرف',
  VILLA_BEDROOM_OVERSIZED: 'غرفة نوم أكبر من المعتاد',
  VILLA_BEDROOM_SMALL: 'غرفة نوم أصغر من المعتاد',
  VILLA_MASTER_SMALLER: 'غرفة النوم الرئيسية أصغر من غرفة نوم أخرى',
  VILLA_NO_BATHROOM: 'المسكن بلا حمام',
  VILLA_FLOOR_WITHOUT_BATHROOM: 'دور فيه غرف نوم بلا حمام',
  VILLA_FLOOR_WITHOUT_SHARED_BATHROOM: 'غرف نوم بلا حمام مشترك تصل إليه',
  VILLA_GUEST_WC_MISSING: 'لا دورة مياه للضيوف في دور المدخل',
  VILLA_MAJLIS_FAR: 'المجلس بعيد عن المدخل',
  VILLA_KITCHEN_INTERIOR: 'المطبخ بلا جدار خارجي',
  VILLA_ENSUITE_MISSING: 'غرفة النوم الرئيسية بلا حمام خاص',
  VILLA_UNIT_INCOMPLETE: 'شقة بلا مطبخ أو دورة مياه',
  VILLA_UNIT_ELEMENTS: 'شقة ينقصها غرفة نوم أو صالة',
  VILLA_UNITS_FEWER: 'شقق الفيلا أقل من المطلوب',
  VILLA_OWNER_UNIT_MISSING: 'لا يظهر مسكن المالك في المخطط',
});
export const VILLA_SCOPE_NAMES = Object.freeze({dwelling_program: 'برنامج الفيلا وصلاحية السكن'});
