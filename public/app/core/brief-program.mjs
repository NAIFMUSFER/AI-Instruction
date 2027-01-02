// Local, bounded reading of explicit quantities. It is not a general semantic
// parser. Unsupported and conditional prose remains in the original brief.
// All external source offsets are Unicode code points, matching Python slicing.
import {metricLabels,requirementMetrics,roomWords} from '../generated/requirement-metrics.mjs';
import {unsupportedWords} from '../generated/unsupported-words.mjs';
import {sizeBasis,fold} from './room-dimensions.mjs';
import {roleName} from './plan-labels.mjs';
export {metricLabels};
// Owner launch test 2026-12-02 (A-1): «صالة 5 × 4 م، مطبخ 3.5 × 3 م، ثلاث غرف نوم منها
// رئيسية 4.5 × 4 م» read nothing, and the requirements table held only counts and
// areas, so the quick generator planned the card's sizes instead. A stated room size
// is a requirement row (stated_room_size_m, the row acs_brief_check reads from a
// brief and holds a design to): its room kind, its two sides and their basis, clear
// between the wall faces unless the brief says centreline (room-dimensions.mjs).
// This reader and acs_brief_check._sizes read the same briefs alike (a parity test).
export const SIZE_METRIC = 'stated_room_size_m';
export const SIZE_LABELS = Object.freeze({bedroom:'غرفة النوم', master_bedroom:'غرفة النوم الرئيسية', living:'الصالة', kitchen:'المطبخ',
  majlis:'المجلس', dining:'غرفة الطعام', maid_room:'غرفة الخادمة', driver_room:'غرفة السائق', laundry:'غرفة الغسيل', dressing:'غرفة الملابس',
  office:'المكتب', bathroom:'دورة المياه', rest_room:'غرفة الاستراحة', guest_room:'غرفة الضيوف', store:'المستودع',
  // The everyday rooms of acs_room_words.json (G-33): «مشب 4 × 5» is the fire pit's size.
  ...Object.fromEntries(roomWords.rooms.map(w => [w.key, w.family_label]))});
// FE-5 (2026-12-08): a warehouse's office typed as «6 × 5» stopped «التالي» with
// «اختر نوع الغرفة لمقاسها (غرفة نوم، صالة، مطبخ…)»: only a dwelling's rooms could
// carry a size. A size row names the rooms its building type has; every kind here is
// one acs_brief_check.FAMILIES holds the design to (acs_workspace_service._size_row_valid).
const SIZE_KINDS = Object.freeze({warehouse: Object.freeze(['office', 'bathroom', 'kitchen', 'rest_room'])});
const SIZE_HINT = Object.freeze({warehouse: 'مكتب، دورة مياه، مطبخ', residential: 'غرفة نوم، صالة، مطبخ…'});
/** The room kinds a stated size may name in a building of ``type``. */
export const sizeKinds = type => SIZE_KINDS[type] || Object.keys(SIZE_LABELS);
export const SIZE_BASIS_AR = Object.freeze({clear:'صافٍ بين الوجوه الداخلية للجدران', centreline:'على محاور الجدران'});
const sideText = v => String(Math.round(Number(v) * 100) / 100);
/** «5 × 4 م صافٍ بين الوجوه الداخلية للجدران»، «…، لكل غرفة من 2»: a size as acs_brief_check says it. */
export const sizeShown = (sides, basis = 'clear', count = 1, bound = null) => (bound === 'min' ? 'لا يقل عن ' : '') + sideText(sides[0]) + ' × ' + sideText(sides[1]) + ' م '
  + (SIZE_BASIS_AR[basis] || SIZE_BASIS_AR.clear) + (count > 1 ? '، لكل غرفة من ' + count : '');
/** The two sides a typed size holds: «5 × 4»، «٥ x ٤»، «محوري 5*4»; null when it is not one. */
export function parseSize(text) {
  const s = asciiNumberText(String(text ?? '')).replace(/[\u200E\u200F]/g, '').replace(/([0-9])\s*م(?:تر)?(?![\p{L}])/gu, '$1 ');
  const m = /^\s*(?:محوري\s*)?([0-9]+(?:[.,،][0-9]+)?)\s*[×xX*]\s*([0-9]+(?:[.,،][0-9]+)?)\s*(?:محوري)?\s*$/.exec(s);
  if (!m) return null;
  const sides = [m[1], m[2]].map(v => Number(v.replace(/[,،]/, '.')));
  return sides.every(v => Number.isFinite(v) && v > 0) ? {sides, basis: /محوري/.test(s) ? 'centreline' : 'clear'} : null;
}
export function sizeSides(r) {
  if (Array.isArray(r?.sides) && r.sides.length === 2) return r.sides.map(Number);
  return parseSize(r?.expected)?.sides || [];
}
/** The text a size row shows in the table: «5 × 4»، or «محوري 5 × 4» for a centreline size. */
export const sizeText = r => { const s = sizeSides(r); return s.length ? (r.basis === 'centreline' ? 'محوري ' : '') + sideText(s[0]) + ' × ' + sideText(s[1]) : String(r?.expected ?? ''); };
const roles = {bedroom:'غرف النوم',office:'المكاتب',kitchen:'المطابخ',living:'الصالات',bathroom:'دورات المياه',majlis:'المجالس',stairs:'الدرج',elevator:'المصاعد',maid_room:'غرف الخادمة',driver_room:'غرف السائق'};
// Digits as typed on an Arabic phone keyboard: Arabic-Indic or Persian digits and
// the Arabic decimal separator «٫». Length-preserving, so a caret can be kept.
export const asciiNumberText = text => String(text ?? '')
  .replace(/[\u0660-\u0669]/g, c => String(c.charCodeAt(0) - 0x660))
  .replace(/[\u06F0-\u06F9]/g, c => String(c.charCodeAt(0) - 0x6F0))
  .replace(/\u066B/g, '.');
// Also drops spaces, direction marks and the Arabic thousands separator «٬», and
// reads a single comma as the decimal separator («20,5» or «20،5»).
export function normalizeNumberText(text) {
  let out = asciiNumberText(text).replace(/[\u066C\s\u200E\u200F]/g, '');
  if (!out.includes('.') && /^[0-9]+[,،][0-9]+$/.test(out)) out = out.replace(/[,،]/, '.');
  return out;
}
// Planning limits checked before any paid request; they name the limit in Arabic.
export const PROGRAM_LIMITS = Object.freeze({
  residential: {side_m: 200, levels: 30, units_per_level: 20, units: 100, rooms_per_unit: 8},
  warehouse: {side_m: 1000, levels: 10},
});
// A per-floor row (a confirmed floor program, core/floor-program.mjs) is keyed by its floor too.
// Its labels repeat floor-program's ROLE_LABEL and floor names (a UI test keeps them equal).
// A stated room size is keyed by its two sides too: «غرفة نوم 4 × 4» and «غرفة نوم 3 × 3.5» are two rows.
export const requirementKey = r => JSON.stringify(r.metric === SIZE_METRIC ? [r.metric, r.role || '', ...sizeSides(r)]
  : Number.isInteger(r.level) ? [r.metric, r.role || '', r.level] : [r.metric, r.role || '']);
const floorRoles = {bedroom:'غرف النوم',bathroom:'الحمامات ودورات المياه',living:'الصالات',majlis:'المجالس',dining:'غرف الطعام',kitchen:'المطابخ',pantry:'مستودعات المؤن',laundry:'غرف الغسيل',storage:'المخازن',office:'المكاتب',dressing:'غرف الملابس',maid_room:'غرف الخادمة',driver_room:'غرف السائق',terrace:'التراسات',balcony:'الشرفات',fire_pit:'المشبات',basin_room:'غرف المغاسل',outdoor_kitchen:'المطابخ الخارجية',gym:'الأندية الرياضية',cinema:'غرف السينما',coffee_pantry:'أركان القهوة',light_well:'المناور',carport:'مظلات السيارات'};
const floorNames = ['الدور الأرضي','الدور الأول','الدور الثاني','الدور الثالث','الدور الرابع','الدور الخامس','الدور السادس','الدور السابع','الدور الثامن','الدور التاسع'];
const floorName = i => floorNames[i] ?? 'الدور ' + i;
const floorLabel = r => r.metric === 'ensuite_bedroom_count_by_level' ? 'غرف النوم بحمام خاص' : (floorRoles[r.role] || roles[r.role] || r.role);
export const requirementLabel = r => (r.metric===SIZE_METRIC ? 'مقاس '+(r.title||SIZE_LABELS[r.role]||SIZE_LABELS[r.family]||'غرفة')
  : r.metric==='stated_entrance_side' ? r.label||(r.role==='guest'?'مدخل الضيوف':'المدخل الرئيسي')
  : r.metric==='stated_shape'||r.metric==='stated_unsupported' ? r.label||requirementMetrics[r.metric].label_ar
  : ['stated_space_present','stated_space_absent','stated_room_count','stated_capacity'].includes(r.metric) ? r.label||requirementMetrics[r.metric].label_ar
  : r.metric==='room_count_per_unit' ? (roles[r.role]||r.role)+' في كل شقة'
  : ['room_count_by_level','ensuite_bedroom_count_by_level'].includes(r.metric) && Number.isInteger(r.level) ? floorLabel(r)+' في '+floorName(r.level)
  : r.metric==='room_count' && roles[r.role]) || metricLabels[r.metric] || r.metric;
/** [[role, m²]] of the confirmed «أقل مساحة للاستخدام» rows, the largest per role. */
export function hardRoomMinima(requirements) {
  const minima=new Map();
  for(const r of Array.isArray(requirements)?requirements:[]){
    if(!r||typeof r!=='object'||r.metric!=='min_space_area_by_role_m2'||typeof r.role!=='string'||!r.role.trim())continue;
    const v=r.expected;
    if(typeof v!=='number'||!Number.isFinite(v)||v<0)continue;
    const key=r.role.trim().toLowerCase(),seen=minima.get(key);
    if(!seen||v>=seen[1])minima.set(key,[r.role.trim(),v]);
  }
  return [...minima.values()];
}
const m2Text = v => String(Math.round(v*100)/100)+' م²';
/** The owner's words for rooms whose minima exceed the building (acs_workspace_service.rooms_exceed_message). */
export function roomsExceedMessage(preflight) {
  const named=(preflight.rooms||[]).slice(0,12).map(([role,a])=>(/[\u0600-\u06FF]/.test(role)?role:(roleName(role)||'«'+role.slice(0,40)+'»'))+' '+m2Text(a));
  return 'مجموع أقل مساحات الغرف التي أكدتها في المستودع ('+named.join('، ')+') هو '+m2Text(preflight.hard_indoor_area_m2||0)
    +'، وهو أكبر من مساحة المبنى المستهدفة '+m2Text(preflight.building_target_m2||0)
    +'. قلّل مساحة غرفة أو أكثر، أو كبّر مساحة المبنى، ثم أعد المحاولة؛ لن يصغّر ACS غرفة أكدتها دون موافقتك، ولم يُرسل أي طلب مدفوع.';
}
export function warehouseRequirementsPreflight(requirements) {
  const reqs=Array.isArray(requirements)?requirements:[];
  const confirmed=metric=>{
    const values=reqs.filter(r=>r&&typeof r==='object'&&r.metric===metric).map(r=>r.expected);
    if(values.length!==1)return null;
    const value=values[0];
    return typeof value==='number'&&Number.isFinite(value)?value:null;
  };
  const w=confirmed('site_width_m'),d=confirmed('site_depth_m'),levels=confirmed('level_count'),target=confirmed('building_target_area_m2');
  // FB-07 (D3-16): rooms whose confirmed minima add up to more than the building's area cannot
  // be drawn; said here, before any paid step (warehouse_program_feasibility.hard_room_minima).
  const rooms=hardRoomMinima(reqs),hard=rooms.reduce((sum,[,a])=>sum+a,0);
  if(target!==null&&target>0&&rooms.length&&hard>target+1e-6)return {status:'INFEASIBLE_HARD_PROGRAM',building_target_m2:target,hard_indoor_area_m2:hard,rooms,may_generate_layout:false};
  if([w,d,levels,target].some(v=>v===null))return {status:'NOT_EVALUATED',may_generate_layout:true};
  const site=w*d;
  if(target>site*levels)return {status:'BUILDING_TARGET_EXCEEDS_THEORETICAL_FLOOR_AREA',site_area_m2:site,building_target_m2:target,level_count:levels,may_generate_layout:false};
  if(levels===1&&target>=site)return {status:'BUILDABLE_ENVELOPE_NOT_VERIFIED',site_area_m2:site,building_target_m2:target,level_count:levels,unallocated_site_area_m2:Math.max(0,site-target),may_generate_layout:false};
  return {status:'FEASIBLE_FOR_LAYOUT_PREFLIGHT',site_area_m2:site,building_target_m2:target,level_count:levels,unallocated_site_area_m2:levels?site-target/levels:null,may_generate_layout:true};
}

// FB-04 round 4 (F9): zero-width and direction marks are not read (acs_brief_check.normal drops
// them; here, where a match's place is the text's own, each is a space; plainMap drops them).
export const ZERO_WIDTH = /[\u200b-\u200f\u061c\u2066-\u2069\ufeff]/gu;
const normal = s => s.replace(/[٠-٩۰-۹أإآ]/g,c=>{
  const n=c.charCodeAt(0);
  return n>=0x6f0&&n<=0x6f9?String(n-0x6f0):n>=0x660&&n<=0x669?String(n-0x660):'ا';
}).replace(/٫/g,'.').replace(ZERO_WIDTH,' ');
const cp = s => Array.from(s).length;
const N = '[0-9]+(?:\\.[0-9]+)?';
const U = '(?:millimeters?|centimeters?|metres?|meters?|mm|cm|m|مليمتر|سنتيمتر|امتار|متر(?:ًا|اً?)?|سم|مم|م)';
// «معارض ٨٠×٦٠» ends with the letters for land, but does not state a plot.
const site = '(?<![\\p{L}\\p{N}])(?:و?ب?(?:الموقع|الارض|موقع|ارض)|site|plot)';
const factor = u => /^(?:mm|millimeter|مم|مليمتر)/i.test(u)?0.001:/^(?:cm|centimeter|سم|سنتيمتر)/i.test(u)?0.01:1;
const ambiguous = /(?:\b(?:if|or|not|about|around|approximately|per|each)\b|(?:^|\s)و?(?:لا|ليس|بدون|اذا|ان|او)(?:\s|$)|تقريب|حوالي|نحو\s*[0-9]|تقارب|قراب[ةه]|لكل|كل\s+(?:دور|طابق|شقه|شقة)|[بل]الدور|[بل]الطابق|في\s+(?:الدور|الطابق)|(?:هذا|ذلك)\s+(?:الدور|الطابق)|[-−]\s*[0-9]|[0-9]\s*(?:[-–—/]|الى|to)\s*[0-9]|[0-9][,٬][0-9])/iu;
const bounded = /(?:على\s+(?:الاقل|الاكثر)|حد\s+(?:ادنى|اقصى)|at\s+(?:least|most)|minimum|maximum|less\s+than|more\s+than|[<>])/iu;
// مفردات محدودة لغرف النوم؛ لا نبدّل الكلمات في الوصف حتى تبقى شواهده حرفية.
const bedroomWords = Object.freeze({ثلاث:3,ثلاثة:3,اربع:4,اربعة:4,خمس:5,خمسة:5,ست:6,ستة:6,سبع:7,سبعة:7,ثمان:8,ثماني:8,ثمانية:8,تسع:9,تسعة:9,عشر:10,عشرة:10});
const wordBedroom = `(?<![\\p{L}\\p{N}.])(?:و\\s*)?(?<word>${Object.keys(bedroomWords).join('|')})\\s+غرف\\s+نوم(?![\\p{L}\\p{N}])`;
// «فيلا أرضي فقط»، «دور أرضي بس» (FB-04 round 4, F5): one storey; «في الأرضي فقط» is a floor
// (acs_brief_check._LEVELS_SAID).
// A future upper floor is not a second storey now (acs_brief_check._FUTURE_ABOVE).
const oneLevel = /(?<![\p{L}\p{N}.])(?:(?:و\s*)?(?:دور|طابق)\s+واحد|(?:(?:دور|طابق)\s+)?ارضي\s+(?:فقط|بس)|(?:دور|طابق)\s+ارضي\s+واحد|(?:دور|طابق)\s+ارضي\s+مصمم\s+(?:لتحمل|ليتحمل|يتحمل)\s+(?:اضافه\s+)?(?:دور|طابق)\s+اول\s+(?:مستقبلا?|لاحقا?))(?![\p{L}\p{N}])/gu;
// Owner launch test 2026-12-02 (A-8): «عمارة سكنية ثلاثة أدوار» read no floor count, and
// the form then asked «ما عدد الأدوار؟» about a number the brief states in words.
const wordLevels = `(?<![\\p{L}\\p{N}.])(?:و\\s*)?(?:من\\s+)?(?<word>${Object.keys(bedroomWords).join('|')})\\s+(?:ادوار|طوابق)(?![\\p{L}\\p{N}])`;
// «ألف وأربع» و«أربع عشرة» و«دور واحد ونصف» ليست أعدادًا بسيطة مؤكدة.
const numberWord = `(?:${Object.keys(bedroomWords).join('|')}|واحد|واحدة|احد|احدى|اثنان|اثنين|اثنتان|اثنتين|عشرون|عشرين|ثلاثون|ثلاثين|اربعون|اربعين|خمسون|خمسين|ستون|ستين|سبعون|سبعين|ثمانون|ثمانين|تسعون|تسعين|(?:ثلاث|اربع|خمس|ست|سبع|ثمان|تسع)\\s*م(?:ا)?ئة|مائة|مئة|مئتان|مئتين|مائتان|مائتين|الف|الفان|الفين|الاف|مليون|مليونان|مليونين|ملايين|مليار|مليارات|نصف|ربع|ثلث|${N})`;
const compoundBefore = new RegExp(`(?:^|\\s)${numberWord}\\s*(?:(?:و|الى|حتى)\\s*)?$`,'u');
const compoundAfter = new RegExp(`^\\s+(?:و\\s*)?${numberWord}(?![\\p{L}\\p{N}.])`,'u');
const followingBedroom = new RegExp(`^\\s*${wordBedroom}`,'u');
const wordRange = new RegExp(`(?:^|\\s)(?:الى|حتى)\\s+(?:و\\s*)?${numberWord}\\s+(?:غرف\\s+نوم|bedrooms?)(?![\\p{L}\\p{N}])`,'iu');
const compoundWordCount = (text,match) => {
  const after=text.slice(match.index+match[0].length);
  return compoundBefore.test(text.slice(0,match.index)) || (compoundAfter.test(after)&&!followingBedroom.test(after));
};

// The building's own size, separate from the land («عرض المبنى ٢٠ م وعمقه ٢٥ م»، «والمبنى ٢٠×٢٥ م»).
const building='(?:المبنى|العمار[ةه]|البناء|البناي[ةه])';

// The two numbers of a labelled pair may have been dictated. Keep each match in
// the original words to preserve the exact quote and offsets sent with the brief.
const tens = {عشر: 20, ثلاث: 30, اربع: 40, خمس: 50, ست: 60, سبع: 70, ثمان: 80, تسع: 90};
const tensWord = `(?:${Object.keys(tens).join('|')})(?:ون|ين)`;
// «عشرين في خمسة عشر» is 20 × 15, «خمسطعش» as he says it; never its first word alone (acs_brief_check._TEEN).
const TEENS = [['ا?حد[اى]?|احدي', 11], ['اثن[ايى]|اثنت[ايى]|ا?ثن|اطن', 12], ['[ثت]لا?[ثت]?[ةه]?', 13], ['اربع[ةه]?', 14], ['خمس[ةه]?', 15], ['ست?[ةه]?', 16], ['سبع[ةه]?', 17], ['[ثت]ما?ن(?:ي[ةه]?)?', 18], ['تسع[ةه]?', 19]];
const teenWord = `(?:(?:${TEENS.map(([w]) => w).join('|')})(?:\\s+عشر[ةه]?|[تط]?عشر?))`;
const teenOf = word => TEENS.find(([w]) => new RegExp(`^(?:${w})(?:\\s+عشر[ةه]?|[تط]?عشر?)$`, 'u').test(word))?.[1];
// 11 to 19 in two words, on one line (acs_brief_check._TEEN_TWO): never «خمسطعش», «دور واحد عشرة», «لحد عشر», «ثمن عشرة» or «شارع خمسة عشر».
const TEEN_COUNT = String.raw`(?<!شارع )(?<!عرض )(?<!عرضه )(?!(?<=و)احد)(?!(?:حد|ثلث|[ثت]ل|[ثت]من)\s)(?:${TEENS.map(([w]) => w).join('|')})[ \t]+عشر[ةه]?(?![\p{L}\p{N}_])`;
const digitWord = `(?:واحد[ةه]?|اثنان|اثنين|${Object.keys(bedroomWords).filter(k=>bedroomWords[k]<10).join('|')})`;
const dimensionNumber = `(?:${N}|(?:${digitWord}\\s+و\\s*)?${tensWord}|${teenWord}|عشر[هة]?|${digitWord}(?!\\s+عشر))`;
function dimensionValue(word) {
  if (/^[0-9]/u.test(word)) return Number(word);
  if (teenOf(word)) return teenOf(word);
  const [a,b] = word.split(/\s+و\s*/u);
  return (SIZE_COUNT_WORDS[a] || tens[a.slice(0,-2)]) + (b ? tens[b.slice(0,-2)] : 0);
}
// «أرضي» is the plot, except in «دور أرضي» or «الطابق الأرضي».
const mySite = '(?<![\\p{L}\\p{N}])(?<!(?:دور|طابق)\\s{1,8})و?ارضي';
const siteSaid=`(?:ابعاد\\s+${site}|${site}\\s+dimensions|(?:${site}|${mySite})(?:\\s+مستطيل[ةه])?(?:\\s+(?:ب|ذات\\s+)?(?:ال)?(?:(?:مقاس|ابعاد)(?:ها|ات)?|مساح(?:[ةه]|تها)))?)\\s*[:=]?\\s*`;
const buildingSaid=`(?:ابعاد\\s+${building}|(?<![\\p{L}])و?(?:(?:ال)?مبنى|مبناه|building|footprint)(?:\\s+ب?مساح(?:[ةه]|ته))?|العمار[ةه]\\s+(?:ابعادها|مقاسها))\\s*[:=]?\\s*`;
// In «فيلا مساحة ٢٠ في ٢٥», «مساحة» alone does not identify the plot.
const unknownSaid='(?<![\\p{L}\\p{N}])(?:ال)?(?:بيت|فيل{1,2}ا|فل[ةه]|منزل|house|villa)(?:\\s+(?:ب?مساح(?:[ةه]|ت(?:ها|ه))|مقاس(?:ها|ه)?|ابعاد(?:ها|ه)?))?\\s*[:=]?\\s*';
const siteBy=`(?:\\s*[×x]\\s*|\\s*(?:م(?:ترا?)?)?\\s+في\\s+)`;
// A number of floors, rooms or flats after «في» is no side: «أرض 600 في 3 أدوار».
const notSide=`(?!\\s*(?:%|(?:ال)?(?:دور|ادوار|طابق|طوابق|غرف|غرفه|شقق|شقه|محلات|محل|مكاتب|فصول)(?![\\p{L}])))`;
const paired=`(?<n>${dimensionNumber})${siteBy}(?<d>${dimensionNumber})`;
const measured=`${paired}\\s*(?<u>${U})(?![\\p{L}\\p{N}²])`;
const buildingPair=buildingSaid+measured;
// In «أرض مستطيلة بمساحة 30 متر واجهة × 25 متر عمق», 30 is the frontage, not an area.
// Limit this separator to a plot; units on both sides must agree.
const frontageBy=String.raw`(?:\s*(?:مترا?|م)?\s*(?:واجه[هة]|عرض(?:ا)?)\s*[×x*]\s*(?=[0-9]+(?:\.[0-9]+)?\s*(?:مترا?|م)(?![\p{L}\p{N}²])))`;
const measuredSite=measured.replace(siteBy,'(?:'+siteBy+'|'+frontageBy+')');
const sitePair=siteSaid+measuredSite;
// «أرض 25 في 30» with no unit: asked about (analyzeBrief), never read as metres here.
const unmeasured=`${paired}(?![\\p{L}\\p{N}]|\\.[0-9]|[,،][0-9]|\\s+و\\s*(?:${tensWord}|نصف|نص|ربع)(?![\\p{L}]))${notSide}(?!\\s*${U}(?![\\p{L}\\p{N}²]))`;
const unitlessPair=`(?<![\\p{L}\\p{N}])${siteSaid}${unmeasured}`;
const unitlessBuilding=buildingSaid+unmeasured;

// For review only. «بيت 20×25» says neither land nor building. No unit means
// the numbers as written. Explicit units are converted to metres for the form.
export function dimensionMentions(brief) {
  const raw=String(brief??''), text=normal(raw), mentions=[];
  for (const [scope,label] of [['site',siteSaid],['building',buildingSaid],['unknown',unknownSaid]]) {
    for (const pattern of [scope==='site'?measuredSite:measured,unmeasured]) for (const m of text.matchAll(new RegExp(label+pattern,'giu'))) {
      const end=m.index+m[0].length, feet=!m.groups.u && FEET.exec(text.slice(end));
      const quote=raw.slice(m.index,end+(feet?feet[0].length:0));
      const sides=[m.groups.n,m.groups.d].map(v=>dimensionValue(v));
      const unit=feet?'ft':m.groups.u?'m':null;
      const start=cp(raw.slice(0,m.index));
      if (sides.every(v=>Number.isFinite(v)&&v>0))
        mentions.push({scope,unit,quote,source_span:{start,end:start+cp(quote)},
          sides:sides.map(v=>feet?Math.round(v*FOOT_M*100)/100:v*factor(m.groups.u))});
    }
  }
  return mentions.sort((a,b)=>a.source_span.start-b.source_span.start);
}

// An unlabelled «وعمقها» belongs only to the width that directly precedes
// it, never a different room or the site mentioned earlier in the sentence.
// Keep each side's exact span for editing, even when the depth comes first.
const plotSideSite=`(?:${site}|${mySite}|القطع[ةه])(?:\\s+مستطيل[ةه])?`;
const sideValue=`\\s*[:=]?\\s*(?<n>${N})\\s*(?<u>${U})(?![\\p{L}\\p{N}²]|\\s*مربع)`;
function namedSides(scope,width,depth,suffix) {
  function next(previous,name){
    const token=`(?:و[ \\t]{0,8})?${name}${suffix}`;
    const gap='[ \\t]{0,8}';
    const value=`${gap}(?:[:=]${gap})?${N}${gap}${U}(?:${gap}[،,])?${gap}`;
    return `(?=${token})(?<=${previous}${value})${token}`;
  }
  return [
    [scope+'_width_m',`(?:${width}|${next(depth,'عرض')})${sideValue}`],
    [scope+'_depth_m',`(?:${depth}|${next(width,'عمق')})${sideValue}`],
  ];
}
const envelope=`(?:${building}|مبناه)`;
const buildingSides=namedSides('building',
  `(?:عرض\\s+${envelope}|${envelope}\\s+ب?عرض(?:ها?)?)`,
  `(?:عمق\\s+${envelope}|${envelope}\\s+ب?عمق(?:ها?)?)`,'ها?');
const patterns=[
  ...namedSides('site',
    `(?:عرض\\s+${site}|${plotSideSite}\\s+(?:ب?عرض(?:ها)?|width))`,
    `(?:عمق\\s+${site}|${plotSideSite}\\s+(?:ب?عمق(?:ها)?|depth))`,'ها'),
  ['level_count',`عدد\\s+(?:الادوار|الطوابق)\\s*[:=]?\\s*(?<n>${N})(?!\\.?[0-9])`],
  ['level_count',`(?<![\\p{L}\\p{N}.])(?:و)?(?<n>${N})\\s*(?:ادوار|طوابق|floors?|storeys?|stories)(?![\\p{L}\\p{N}])`],
  // «برج سكني 46 دور»: a count from eleven up takes the singular (acs_brief_check._LEVELS_SAID).
  ['level_count',`(?<![\\p{L}\\p{N}.])(?:و)?(?<n>1[1-9]|[2-9][0-9])\\s+(?:دور|طابق)(?![\\p{L}\\p{N}])`],
  ['room_count',`(?<![\\p{L}\\p{N}.])(?:و\\s*)?(?<n>${N})\\s+(?:غرف(?:ة|ه)?\\s+نوم|bedrooms?)(?![\\p{L}\\p{N}])`,'bedroom'],
  ['room_count',`(?<![\\p{L}\\p{N}.])(?<n>${N})\\s+(?:مكاتب|offices?)(?![\\p{L}\\p{N}])`,'office'],
  ['room_count',`(?<![\\p{L}\\p{N}.])(?<n>${N})\\s+(?:مطابخ|kitchens?)(?![\\p{L}\\p{N}])`,'kitchen'],
  ['dock_count',`عدد\\s+الارصفه?\\s*[:=]?\\s*(?<n>${N})(?!\\.?[0-9])`],
  ['dock_count',`عدد\\s+الارصفة\\s*[:=]?\\s*(?<n>${N})(?!\\.?[0-9])`],
  ['dock_count',`(?<![\\p{L}\\p{N}.])(?:و\\s{0,2})?(?<n>${N})\\s+(?:ارصفه|ارصفة|docks?)(?![\\p{L}\\p{N}])`],
  ['min_rack_group_count',`(?:على\\s+الاقل|at\\s+least)\\s+(?<n>${N})\\s+(?:مجموعات\\s+رفوف|rack\\s+groups?)(?![\\p{L}\\p{N}])`],
];
// A plot's street frontage is its width along that street: «عرض الواجهة الشمالية ٢٠ م على الشارع».
const frontage=`عرض\\s+(?:ال)?واجه[ةه](?:\\s+(?:ال)?(?<side>شمالي|جنوبي|شرقي|غربي)[ةه])?\\s*[:=]?\\s*(?<n>${N})\\s*(?<u>${U})(?![\\p{L}\\p{N}²])(?=[^،.\\n]{0,16}?(?:ال)?شارع)`;
const landFrontage=`(?:عرض\\s+)?(?:ال)?واجه[ةه]\\s+${site}\\s*[:=]?\\s*(?<n>${N})\\s*(?<u>${U})(?![\\p{L}\\p{N}²])`;
// The plot's own area («أرض مستطيلة مساحتها ٥٠٠ م²»): a check on width × depth, never a requirement.
const plotArea=`(?:مساح[ةه]\\s+${site}|(?<![\\p{L}])${site}(?:\\s+[\\p{L}\\u064B-\\u0652]+){0,2}?\\s+مساحت(?:ها|ه))\\s*[:=]?\\s*(?<n>[0-9]+(?:[,٬][0-9]{3})*(?:\\.[0-9]+)?)\\s*(?:م(?:تر)?\\s*(?:مربع|²)|m²|sqm)(?![\\p{L}\\p{N}])`;
// What a qualified sentence would have yielded: only these deserve a question.
// A dock count names its side when a receiving or shipping word sits next to it
// in its clause: «4 أرصفة استلام»، «الاستلام … فيه 4 أرصفة»، «و4 أرصفة صادر».
// «تفريغ» is receiving. «تحميل وتفريغ» / «تحميل/تفريغ» said together name any
// loading dock, not a side; so does «تحميل» alone ('load'), except where the brief
// also gives a receiving count of its own and no shipping count («٣ أرصفة استلام
// و٢ أرصفة تحميل»): there it is the shipping side. warehouse_planning.brief_docks
// and viewer.js (warehouseBriefFacts) read these words the same way
// (tests/remediation/fixtures/brief_check/dock_words.json).
const dockIn=/استلام|نستلم|استقبال|وارد|تفريغ|inbound|receiv/iu, dockOut=/شحن|صادر|outbound|shipping|dispatch/iu,
  dockLoad=/تحميل|(?<!un)loading/iu, dockBoth=/تحميل\s*(?:و|او|\/)\s*(?:لل|ل|ال)?تفريغ|تفريغ\s*(?:و|او|\/)\s*(?:لل|ل|ال)?تحميل/gu;
function dockSide(text,match){
  const kind=part=>{
    const plain=part.replace(dockBoth,' '),i=dockIn.test(plain),o=dockOut.test(plain);
    return i!==o?(i?'in':'out'):i?null:dockLoad.test(plain)?'load':plain!==part?'any':null;
  };
  const after=text.slice(match.index+match[0].length).split(/[،,.؛;:]|[0-9]/u)[0];
  const here=kind(after);
  if(here)return here==='any'?null:here;
  const before=text.slice(0,match.index).split(/[،,.؛;:]/u).pop().replace(dockBoth,' ');
  const last=re=>Math.max(-1,...Array.from(before.matchAll(new RegExp(re.source,'giu')),m=>m.index));
  const i=last(dockIn),o=last(dockOut);
  return i===o?(last(dockLoad)>=0?'load':null):i>o?'in':'out';
}
// A count of rooms or flats without its kind («في كل دور ٣ غرف») is never read, but
// a held-back clause that has one is asked about.
const spaceCount=`(?<![\\p{L}\\p{N}.])${N}\\s*(?:غرف(?:ة|ه)?|حمامات|دورات\\s+مياه|مجالس|صالات|شقق|شق[ةه]|وحدات|rooms?|flats?|apartments?)(?![\\p{L}\\p{N}])`;
const quantityHints=[...patterns.map(p=>p[1]),...buildingSides.map(p=>p[1]),buildingPair,sitePair,frontage,landFrontage,plotArea,spaceCount,
  `(?:ابعاد\\s+${site}|${site}\\s+dimensions|${site})\\s*[:=]?\\s*${N}\\s*[×x]\\s*${N}`].map(p=>new RegExp(p,'iu'));
// «أرضي وأول وثانٍ» lists every floor; «أرضي + ٢» counts the floors above the ground floor.
const ordinals=['اول','ثان','ثالث','رابع','خامس','سادس','سابع','ثامن','تاسع','عاشر'];
const storey='(?:(?:ال)?(?:دور|طابق)\\s+)?(?:ال)?';
const floorList=new RegExp(`(?<![\\p{L}])${storey}ارضي(?:\\s*(?:[،,+]\\s*)?و?\\s*${storey}(?:${ordinals.join('|')})(?:ي|[\\u064B-\\u0652])*(?![\\p{L}]))+`,'gu');
// A sentence that names one floor («الدور الأول — أربع غرف نوم») counts that floor's rooms, not the building's.
const floorNamed=new RegExp(`(?<![\\p{L}])(?:و)?(?:ال)?(?:دور|طابق)\\s+(?:ال)?(?:ارضي|${ordinals.join('|')})(?:ي|[\\u064B-\\u0652])*(?![\\p{L}])`,'u');
// The highest floor the brief names anywhere: «الدور الثاني» means a third floor exists.
// …or «المكاتب من الثاني إلى الرابع» (acs_brief_check._NAMED_FLOOR).
const namedFloor=new RegExp(`(?<![\\p{L}])(?:(?:و)?(?:ال)?(?:دور|طابق)\\s+|(?:من|الى|الي|حتى|حتي)\\s+)(?:ال)?(?<o>${ordinals.join('|')})(?:ي|[\\u064B-\\u0652])*(?![\\p{L}])`,'gu');
// «أرضي ودور ثانٍ»: the ground floor and one more (indefinite, not «الدور الثاني»).
const groundAndOne=/(?<![\p{L}])(?:ال)?ارضي\s+و\s*(?:دور|طابق)\s+ثان(?:ي|[\u064B-\u0652])*(?![\p{L}])(?!\s*و)/gu;
// «صالة بارتفاع دورين» (double height) and «كل ثلاث أدوار» (a step) are not the floor count;
// «دورين عيادات ودور مكاتب» is one floor more (acs_brief_check._NOT_THE_FLOORS, _ONE_MORE).
const notTheFloors=/(?:ارتفاع|كل)\s*$/u;
const oneMore=/^\s+[^\s،,.:؛\d]+\s+و\s*(?:دور|طابق)\s+(?!(?:ال)?(?:واحد|ارضي|اول|ثان|ثالث|رابع|خامس)|ب|ل)[^\s،,.:؛\d]+/u;
const groundPlus=/(?<![\p{L}])(?:ال)?ارضي\s*(?:\+|زائد)\s*(?<n>[0-9]+)(?![0-9]|\.[0-9]|\s*(?:ادوار|طوابق|دور|طابق))/gu;
const listGuard=/(?:^|\s)و?(?:لا|ليس|بدون|اذا|او)(?:\s|$)|تقريب|حوالي|(?:في|على|عن|الى)\s*$/u;
// FB-04 round 4 (F6): «أرضي وأول، الدور الثاني ما نبيه»: a floor he rules out after a list ends it
// (acs_brief_check._list_kept). {stop, past}: the end of the floors before it (null when he rules
// out the first) and of the words that rule it out, in ``text``.
const listItem=new RegExp(`\\s*(?:[،,+]\\s*)?(?<item>و?\\s*${storey}(?:${ordinals.join('|')})(?:ي|[\\u064B-\\u0652])*)`,'gud');
const listKept=(text,match)=>{
  const end=match.index+match[0].length,items=floorItems(text,match.index+match[0].indexOf('ارضي')+4,end);
  const at=items.findIndex(i=>i.ruled);
  if(at<0)return {stop:end,past:end};
  return {stop:at?items[at-1].end:null,past:Math.max(end,items[at].past)};
};
/** [{end, ruled, past}] of each floor of a list in ``text`` whose floors lie in text.slice(from, to): where
 *  it ends, whether the owner rules it out or leaves it asked about (saidState), and where the words that do end. */
function floorItems(text,from,to){
  const {low,where}=plainMap(text),at=i=>{let k=0;while(k<where.length&&where[k]<i)k++;return k;},out=[];
  listItem.lastIndex=from;
  for(let m;(m=listItem.exec(text))&&m.index<to;){
    const [a,b]=m.indices.groups.item,ruled=saidState(low,at(a),at(b));
    out.push({end:b,ruled:Boolean(ruled),past:ruled&&ruled[1]>0?where[ruled[1]-1]+1:b});
  }
  return out;
}
/** How many floors of a list in ``text`` (its floors in text.slice(from, to)) come before the first one the
 *  owner rules out, or null when he rules out the first (local-apartment.mjs listedFloorCount). */
export function floorsKept(text,from,to){
  const items=floorItems(String(text??''),from,to),at=items.findIndex(i=>i.ruled);
  return at<0?items.length:at||null;
}
// Review 95: «شقة على دورين», «يمتد على دورين»، «يمتد على الدورين الأرضي والأول»: the floors one
// dwelling spans (a duplex), not the building's floor count (acs_brief_check._SPANS reads them alike).
const SPANS='(?:شق[ةه]|يمتد|تمتد)\\s+(?:من|عل[ىي])\\s+(?:ال)?';
const spansWord=new RegExp(SPANS+'(?:دورين|دوران|طابقين|طابقان)$','u'),spansList=new RegExp(SPANS+'(?:(?:دورين|طابقين)\\s+)?$','u');
// Sentences inside one line: a full stop that is not a decimal point.
const sentences=chunk=>Array.from(chunk[0].matchAll(/(?:[^.]|\.(?=[0-9٠-٩۰-۹]))+\.?/gu),m=>({0:m[0],index:chunk.index+m.index}));
const scopeWords=/(?:\b(?:per|each)\b|كل\s+(?:دور|طابق|شقه|شقة)|لكل|[بل]الدور|[بل]الطابق|في\s+(?:الدور|الطابق)|(?:هذا|ذلك)\s+(?:الدور|الطابق))/iu;
const scopeAll=new RegExp(scopeWords.source,'giu');
const blank=(text,re)=>text.replace(re,m=>' '.repeat(m.length));
// Clauses inside a held-back sentence: a «،» or «,» that is not a digit group
// («5,000»، «٢٠،٥») and not beside «×» (a pair is never cut).
const clauses=chunk=>{
  const text=normal(chunk[0]),parts=[];let start=0;
  for(const {index:i} of text.matchAll(/[،,]/gu)){
    const before=text.slice(Math.max(0,i-8),i),after=text.slice(i+1,i+9);
    if(/[0-9]$/.test(before)&&/^[0-9]/.test(after)||/[×xX*]\s*$/.test(before)||/^\s*[×xX*]/.test(after))continue;
    parts.push({0:chunk[0].slice(start,i+1),index:chunk.index+start});start=i+1;
  }
  parts.push({0:chunk[0].slice(start),index:chunk.index+start});
  return parts.filter(p=>/[^\s،,.]/u.test(p[0]));
};
// A condition, an alternative or an exception reaches across a comma («إذا…، …»،
// «…، أو …»، «…، عدا الأخير»): that sentence stays held back whole. «٣ أدوار غير
// الأرضي» only counts floors.
const groundExcluded=/(?:ادوار|طوابق|دورين|طابقين|دوران|طابقان)\s+(?:غير|عدا|ماعدا|بخلاف|فوق)\s+(?:(?:ال)?(?:دور|طابق)\s+)?(?:ال)?ارضي(?![\p{L}])/gu;
// FB-04 round 5: «لو سمحت» is a courtesy, no condition: «فيلا دورين، بدون قبو لو سمحت» keeps its count.
// Round 6: «من غير» is «بدون» (without), no exception: «بدون قبو من غير تظليل» keeps it too.
const acrossClauses=/(?:^|[\s،,])و?(?:اذا|ان|لو(?!\s+(?:سمحت|سمحتم|سمحتي|تكرمت|تكرمتم)(?![\p{L}]))|او|ام|الا|سوى|عدا|ماعدا|باستثناء|بخلاف|(?<!من\s)غير)(?![\p{L}])|ما\s+عدا|\b(?:if|or|unless|except)\b/iu;
// FB-04 round 5: an exception said after a ruling-out word in its own clause («…، بدون قبو إلا
// صغير») is about that item, asked about by itself (unclearItems), and reaches no other clause.
const negatedExcept=/(?:^|[\s،,])و?(?:بدون|بلا|لا|ما|مو|مب|مش|ممنوع)\s[^،,.؛;\n]*?(?:الا|سوى|عدا|ماعدا)(?![\p{L}])/gu;
const reachesAcross=text=>acrossClauses.test(text.replace(groundExcluded,' ').replace(negatedExcept,' '));
// FB-46: a ruling-out clause («بدون قبو»، «، ولا يوجد مجلس») runs from its word to the clause's end and
// qualifies only what it names. One that holds no number leaves the sentence's counts as they are
// (acs_brief_check.extract reads them so): «فيلا دورين 5 غرف نوم وبدون قبو» keeps its 5 bedrooms. The
// ruled-out item is read over the whole brief (ruledMentions), not here.
// «لا تشمل القبو»، «بدون احتساب الملحق» say what a count covers: the sentence stays asked about.
const ruledClause=/(?<![\p{L}\p{N}])و?(?:بدون|بلا|لا|ليس)\s[^،,.؛;:\n]*/gu;
const ruledScope=/(?:تشمل|يشمل|شامل|تحسب|يحسب|حساب|احتساب|تتضمن|يتضمن|ضمن|بما\s+في|بما\s+فيه)/u;
const countInRuled=/[0-9]|(?<![\p{L}])(?:واحد|اثن|اثنت|ثنت|ثلاث|اربع|خمس|ست|سبع|ثمان|تسع|عشر)/u;
function ruledOnly(text){
  if(!ambiguous.test(text))return null;
  const spans=Array.from(text.matchAll(ruledClause));
  // «بدون قبو وملحق علوي»: is the annex ruled out too? The sentence stays asked about. A second
  // ruling-out («بدون ملحق وبدون قبو»، «بدون قبو ولا ملحق») leaves no doubt.
  if(!spans.length||spans.some(m=>countInRuled.test(m[0])||ruledScope.test(m[0])||/\sو(?!(?:بدون|بلا|لا|ليس)\s)/u.test(m[0])))return null;
  const rest=blank(text,ruledClause);
  return ambiguous.test(rest)?null:spans;
}
// The flats on every floor: «في كل دور شقتان»، «شقتين لكل طابق»، «لكل دور ٢ شقة»،
// «٤ شقق في كل دور»، «شقة واحدة في كل دور». A floor qualifier («في كل دور علوي»)
// or a range («شقتين إلى ثلاث») is not one count for every floor.
const everyFloor='(?:(?:في|ب)\\s*كل|لكل|كل)\\s+(?:دور|طابق)(?![\\p{L}])';
// «يحتوي كل طابق على شقتين سكنيتين منفصلتين»، «كل دور يضم شقتين» (acs_brief_check._HOLDS_FLATS, _FLATS_ARE).
const holdsFlats='(?:[يت]?حتوي|محتوي|[يت]ضم|[يت]شمل|[يت]تضمن|[يت]تكون|مكون|[يت]نقسم|مقسم|عباره|عبارة|[يت]وجد|[يت]كون)';
const flatsAre='(?:\\s+و?(?:ال)?(?:سكني|مستقل|متماثل|متطابق|متشابه|متساوي|منفصل|متناظر)[\\p{L}]*){0,3}';
const flatCount=`(?:(?<n>[0-9]+)\\s*(?:شقق|شق[ةه]|flats?|apartments?)|(?<w>${Object.keys(bedroomWords).join('|')})\\s+شقق|(?<two>شقتان|شقتين)|(?<one>شق[ةه]\\s+واحد[ةه]))(?![\\p{L}\\p{N}])(?!${flatsAre}\\s*(?:[-–—/−]|(?:الى|حتى|او|to|or)(?![\\p{L}])))`;
const flatsPerFloor=[
  new RegExp(`(?<![\\p{L}\\p{N}.])(?:و\\s*)?ب?${flatCount}${flatsAre}\\s+${everyFloor}(?!\\s+(?:(?:ال)?(?:علوي|سفلي|متكرر|نموذجي|اخير|ارضي|سكني)|من|فوق|تحت)(?![\\p{L}]))`,'giud'),
  new RegExp(`(?<![\\p{L}])(?:و\\s*)?(?:${holdsFlats}\\s+)?${everyFloor}(?:\\s+${holdsFlats})?(?:\\s+(?:فيه|فيها|به|بها|عل[ىي]|من|ال[ىي]|عن))?\\s+${flatCount}`,'giud'),
];
// Read from a clause of a qualified sentence: the plot and the floors, never a count
// the sentence's floor or flat scope may cover.
const plotMetrics=new Set(['site_width_m','site_depth_m','level_count','building_width_m','building_depth_m']);
const approximate=/(?:\b(?:about|around|approximately)\b|تقريب|حوالي|نحو\s*[0-9]|تقارب|قراب[ةه])/iu;
const rangeWords=/[0-9]\s*(?:[-–—/]|الى|to)\s*[0-9]/iu;
// The reason a sentence with a quantity is not read as an exact project total.
function qualifiedQuestion(text,quote){
  const q='«'+quote.trim().slice(0,200)+'»';
  if(rangeWords.test(text))return 'ورد نطاق أرقام في '+q+'. اختر قيمة واحدة مؤكدة وأدخلها في الحقل.';
  if(approximate.test(text))return 'القيمة تقريبية في '+q+'. أدخل القيمة المؤكدة في الحقل إن أردت اعتمادها.';
  if(scopeWords.test(text))return 'العدد في '+q+' لدور أو لشقة، لا للمبنى كله. أدخل الإجمالي المؤكد في الجدول، أو حدّد عدد الشقق ونطاقه في «الشقق واحتياجات الأسرة».';
  return 'راجع الشرط أو نطاق العدد في: '+q+'. أضف القيم الإجمالية المؤكدة في الحقول.';
}

// ── stated room sizes (A-1) ─────────────────────────────────────────────────
// The room names of acs_brief_check._SIZE_NAMES, most specific first: (role, pattern).
// «المقلط» and «السفرة» are dining rooms; «5 في 6» is a size (acs_brief_check._BY).
const TA = '[ةه]';
const SIZE_NAMES = [
  ['kitchen','kitchen\\b'], ['bedroom','bedroom\\b'], ['bathroom','bathroom\\b'],
  ['living','living\\s+room\\b'], ['dining','dining\\s+room\\b'], ['majlis','majlis\\b'],
  ['master_bedroom', `غرف\\S*\\s+(?:ال)?نوم\\s+(?:ال)?(?:ماستر|رئيسي\\S*)|(?:ال)?ماستر|(?:ال)?جناح\\s+(?:ال)?رئيسي\\S*`],
  ['bedroom', `غرفتا\\s+نوم|غرفتي\\s+نوم|غرفتان\\s+نوم|غرفتين\\s+نوم|غرف\\s+(?:ال)?نوم|غرف${TA}\\s+(?:ال)?نوم`],
  ['maid_room', `غرف${TA}\\s+(?:لل|ال)?(?:خادم${TA}|شغال${TA}|عامل${TA})`],
  ['driver_room', `غرف${TA}\\s+(?:لل|ال)?(?:سائق|سواق)`],
  // acs_room_words.json's rooms, before the living room and kitchen their words begin like.
  ['outdoor_kitchen', `(?:ال)?مطبخ\\s+(?:ال)?خارجي`],
  ['gym', `(?:ال)?(?:جيم|نادي\\s+(?:ال)?رياضي|صال${TA}\\s+(?:ال)?(?:رياض${TA}|رياضي${TA}))|غرف${TA}\\s+(?:ال)?رياض${TA}`],
  ['cinema', `(?:غرف${TA}\\s+|صال${TA}\\s+)?(?:ال)?سينما`],
  ['fire_pit', `(?:ال)?مشب`],
  ['basin_room', `(?:ال)?مغاسل`],
  ['coffee_pantry', `(?:ركن|زاوي${TA}|غرف${TA})\\s+(?:ال)?قهو${TA}`],
  ['light_well', `(?:ال)?منور`],
  ['carport', `(?:ال)?مظل${TA}\\s+(?:ال)?سيارات`],
  ['majlis', `(?:ال)?مجلس(?:\\s+(?:ال)?(?:رجال|نساء|ضيوف|كبير|صغير))?|(?:ال)?ديواني${TA}`],
  ['dining', `(?:غرف${TA}\\s+|صال${TA}\\s+)?(?:ال)?(?:طعام|سفر${TA})|(?:ال)?مقلط(?:\\s+(?:ال)?(?:رجال|نساء|ضيوف))?`],
  ['living', `(?:ال)?صال${TA}(?:\\s+(?:ال)?(?:عائلي${TA}|معيش${TA}))?|(?:ال)?معيش${TA}`],
  ['kitchen', `(?:ال)?مطبخ`],
  ['laundry', `(?:غرف${TA}\\s+)?(?:ال)?غسيل`],
  ['dressing', `(?:غرف${TA}\\s+)?(?:ال)?(?:ملابس|دريسنج|دريسينج)`],
  // Live QA 2026-12-10 (H2): «مكتب استقبال 6 × 5»، «غرفة استراحة 5 × 4»، «دورتا مياه كل واحدة 3 × 2»،
  // «غرفة ضيف 4 × 4»، «مستودع 2 × 2» (acs_brief_check._SIZE_NAMES).
  ['office', `(?:غرف${TA}\\s+)?(?:ال)?(?:مكتب(?:ان|ين)?|مكاتب)(?:\\s+(?:ال)?(?:استقبال|مشرف|مدير|ادار${TA}|اداري(?:ان|ين|${TA})?|موظفين|محاسب|مبيعات))?|(?:ال)?اوفيس`],
  ['rest_room', `غرف${TA}\\s+(?:ال)?استراح${TA}(?:\\s+(?:ال)?(?:موظفين|عمال|سائقين))?|(?:ال)?استراح${TA}\\s+(?:ال)?(?:موظفين|عمال|سائقين)`],
  // «حمام عائلي 3.5 × 2.5 م»، «4 حمامات كل حمام 2.5 × 2.5 م»; «حمام سباحة» is a pool (study corpus 2026-12-10).
  ['bathroom', `دور(?:${TA}|تا|تي|تان|تين|ات)\\s+(?:ال)?مياه|(?:ال)?حمام(?:ات|${TA}|ها)?(?!\\s*(?:ال)?سباح)`
    + `(?:\\s+(?:ال)?(?:عائلي|مشترك|ضيوف|خدم${TA}|خادم${TA}|رئيسي|ماستر))?`],
  ['guest_room', `غرف${TA}\\s+(?:ال)?ضي(?:ف|وف)${TA}?`],
  ['store', `(?:غرف${TA}\\s+)?(?:ال)?(?:مستودع|مخزن)`],
];
// «غرفة نوم ماستر وثلاث غرف نوم أخرى 4 × 4»: a gap that joins another room with «و» hands the
// size to that room (acs_brief_check._GAP_JOINS_ROOM); «غير الماستر» is not the master (_NOT_MASTER).
const GAP_JOINS_ROOM = '\\sو\\s*(?:[^\\s0-9]+\\s+)?(?:غرف|مجلس|مجالس|صال|مطبخ|مقلط|جناح|ماستر|مكتب|مستودع|مخزن'
  + '|دور(?:' + TA + '|تا|تي|تان|تين|ات)\\s+(?:ال)?مياه|حمام|درج|ممر|غسيل|مسبح)';   // «ومطبخ ومسبح 5×10»: the pool's (FB-05)
// «صالة معيشة وطعام لـ8 أشخاص 8 × 5 م»: who a room seats is no size (_SEATS); «مسبح (استراحة
// صغيرة) مقاسها 10.4 × 8.3 م» is the building's size, no room's (_BUILDING_SAID).
const SEATS = 'ل[ـ]*\\s*[0-9]{1,3}\\s+(?:اشخاص|شخص|افراد|فرد)(?![\\p{L}\\p{N}_])';
// «غرفتي نوم، كل واحدة نحو 3.5 × 4 م»: the size is each of those rooms' (final audit 2026-12-11,
// M-1: it was read nowhere and the free draft drew them 4.18 × 6.27 m). acs_brief_check._EACH.
const EACH = '(?:[،,]\\s*(?:كل\\s+(?:واحد[هة]?|منها|منهما)(?:\\s+(?:منها|منهما))?|مقاس\\s+كل\\s+غرف[هة]|(?=ب?مقاس))|شبه\\s+مفتوح\\s+عل[ىي]\\s+(?:منطق[هة]\\s+)?الطعام\\s+العائلي[هة])';
// «٤ غرف نوم والارض ٢٠×٣٠», «وابعاد ارضي ٢٠×٣٠» (_JOINED_SAID); «الدور الارضي» names a storey, «مجلس ارضه رخام ٥×٦» a floor.
const BUILDING_SAID = new RegExp(`(?<![\\p{L}\\p{N}_])(?:و?(?:ال)?(?:استراح${TA}|فيلا|مبن[يى]|عمار${TA}|منزل|بيت|ارض|مشروع|بناء)|(?:ال|و|وال)?(?:قطع${TA}|بلك|بلوك)|والموقع`
  + `|و?ارضنا|وارض(?:ه|ها|هم)(?=\\s*$)|وارضي|(?:ال|و)*(?:ابعاد|مساح${TA}|مقاس|مقاسات|حدود|عرض|طول)\\s+ارض(?:ي|ه|ها|هم))(?![\\p{L}\\p{N}_])`, 'u');
// «مكتب إداري من دورين 10 × 7 م» is a block of storeys, not a room (acs_brief_check._STOREYS);
// «مستودع مواد غذائية 50 × 36 م» opening a brief is the building, a store room only in a list (_LISTED).
const STOREY_COUNT = `واحد${TA}?|اثن(?:ان|ين|تان|تين)|ثلاث${TA}?|اربع${TA}?|خمس${TA}?|ست${TA}?|سبع${TA}?|ثمان(?:ي${TA}|ي)?|تسع${TA}?|عشر${TA}?`;
const STOREYS = new RegExp(`(?:^|\\s)(?:من|ب)\\s*(?:${STOREY_COUNT}|[0-9]{1,2})?\\s*(?:دور|طابق)(?:ين|ان)?(?:\\s|$)`
  + `|(?:^|\\s)(?:من|ب)\\s*(?:${STOREY_COUNT}|[0-9]{1,2})\\s+(?:ادوار|طوابق)(?:\\s|$)`, 'u');
const LISTED = /[،,:؛;\n]\s*$|\n\s*[-•*]\s*$/u;   // FB-47: a bulleted line lists too (acs_brief_check._LISTED)
const NOT_MASTER = /(?:غير|عدا|سو[يى]|بخلاف|باستثنا\S*|ليست?)\s+(?:ال)?(?:ماستر|رئيسي|جناح)/u;
const SIZE_COUNT_WORDS = {...bedroomWords, واحد:1, واحدة:1, واحده:1, اثنان:2, اثنين:2, اثنتان:2, اثنتين:2,
  ثلاثه:3, اربعه:4, خمسه:5, سته:6, سبعه:7, ثمانيه:8, تسعه:9, عشره:10};
// A side said in words (G-55): «خمسة ونص في أربعة» is 5.5 × 4 (acs_brief_check.SIDE).
const SPOKEN_SIDE = Object.keys(SIZE_COUNT_WORDS).sort((a, b) => b.length - a.length).join('|');
// FB-05 (D1-06): a side may carry the decimal comma, «٥،٧٥» or «5,75» (one or two digits, no space);
// a thousands comma («1,200») is not one (acs_brief_check.SIDE).
const SIDE_N = '[0-9]+(?:\\.[0-9]+|[،,][0-9]{1,2}(?![0-9]))?';
const SIDE = `(?:${SIDE_N}|(?<![\\p{L}\\p{N}_])(?:${teenWord}|(?:${SPOKEN_SIDE})(?!\\s+(?:عشر|و\\s*${tensWord}(?![\\p{L}]))))(?![\\p{L}\\p{N}_]))(?:\\s+و\\s*(?:نصف|نص|ربع)(?![\\p{L}\\p{N}_]))?`;
const HALF = {نص: 0.5, نصف: 0.5, ربع: 0.25};
const sideOf = v => { const teen = new RegExp(`^${teenWord}(?![\\p{L}])`, 'u').exec(v.trim()), [head, ...rest] = teen ? [teen[0], ...v.trim().slice(teen[0].length).trim().split(/\s+/u)] : v.trim().split(/\s+/u), tail = rest.join(' ').replace(/^و\s*/u, '');
  return (/^[0-9]/u.test(head) ? Number(head.replace(/[،,]/u, '.')) : teen ? teenOf(head) : SIZE_COUNT_WORDS[head]) + (HALF[tail] || 0); };
// «12x14 ft»، «16 × 20 قدم» (G-59): feet, shown converted to metres (acs_brief_check._FEET).
const FOOT_M = 0.3048, FEET = /^\s*(?:ft|feet|foot|قدم|اقدام)(?![\p{L}\p{N}_])/iu;
// FB-05 (D1-06): «مجلس الرجال: 5.75 × 5.50 م» names the room before a colon and its size right after it
// («بأربع غرف نوم: مجلس 3.6 × 4» lists rooms: the size is the majlis's); «٤ على ٥ م» says the size
// with «على», read only when a unit in metres follows the second side (acs_brief_check._BY_ON).
const BY_ON = '\\s+(?:م(?:تر)?\\s+)?عل[ىي]\\s+(?=[0-9]+(?:[.،,][0-9]{1,2})?\\s*(?:م|متر|مترا|امتار)(?![\\p{L}\\p{N}_]))';
// FB-47 (owner villa test 2026-12-17): the words that bring a size in («بمقاس داخلي صافٍ يقارب»،
// «بمساحة تقريبية»، «بأبعاد داخلية صافية لا تقل عن») are one step of the gap, and a size said as a
// minimum is held as one (bound "min"): acs_brief_check._SIZE_SAID, _MIN_SIZE, _MIN_AFTER.
const MIN_SIZE_WORDS = `لا\\s+[يت]قل\\s+عن|عل[ىي]\\s+(?:ال)?اقل|(?:ك)?(?:ال)?حد\\s+(?:ال)?ادن[ىي]`;
const SIZE_WORDS_SAID = `\\s*(?:(?:ب|ب?ال)?(?:مقاس|مقاسات|ابعاد|مساح${TA})(?:\\s+(?:ال)?(?:داخلي|داخلي${TA}|صاف\\p{M}*|صافي|صافي${TA}`
  + `|تقريبي|تقريبي${TA}|فعلي|فعلي${TA}))*(?:\\s+(?:يقارب|تقارب|حوال[يى]|نحو|تقريب\\p{M}*ا\\p{M}*))?(?:\\s+(?:${MIN_SIZE_WORDS}))?`
  + `|(?:${MIN_SIZE_WORDS}))(?![\\p{L}\\p{N}_])\\s*`;
const MIN_SIZE = new RegExp(`(?:^|\\s)(?:${MIN_SIZE_WORDS})(?![\\p{L}\\p{N}_])`, 'u');
const MIN_AFTER = new RegExp(`^\\s*(?:م|متر|مترا|امتار)?\\s*(?:${MIN_SIZE_WORDS}|كحد\\s+(?:ال)?ادن[ىي])(?![\\p{L}\\p{N}_])`, 'u');
const ROOM_SIZE = new RegExp(`(?<![\\p{L}\\p{N}_.])[وف]?(?<name>${SIZE_NAMES.map(([, p]) => '(?:' + p + ')').join('|')}|غرف${TA}(?=[ \\t]+ب?(?:مقاس|ابعاد)))(?:\\s*:(?=\\s*[0-9]))?`
  + `(?<gap>(?:(?!${GAP_JOINS_ROOM})(?:${SIZE_WORDS_SAID}|${SEATS}|${EACH}|[^0-9\\n.،؛:])){0,24}?)(?<a>${SIDE})(?:\\s*(?:م(?:تر)?\\s*)?[×xX*]\\s*|\\s+(?:م(?:تر)?\\s+)?في\\s+|${BY_ON})(?<b>${SIDE})(?!\\.?[0-9])`, 'gu');
const SIZE_COUNT_BEFORE = new RegExp(`(?:^|[^\\p{L}\\p{N}])[وف]?([0-9]{1,3}|${TEEN_COUNT}|${Object.keys(SIZE_COUNT_WORDS).join('|')})\\s*$`, 'u');
// Words that rule an item out, the Saudi forms too («ما أبي/أبغى/نحتاج»، «مافي»، «مو لازم»);
// review 51. FB-04: the joined forms («مابي»، «مانبغى»، «مايحتاج»)، «ماله داعي»، «مش»، «بلاش»،
// «ممنوع»، «غير مطلوب»، «لا تسوي لي»، «استغنينا عن» and the words that take an item away
// («الغ»، «شيل»، «احذف»); «لا بد من»، «لا مانع من» and «ما يكون بدون» ask for it. The same
// text as acs_brief_check.NEGATION and NOT_NEEDED (test_quickgen_brief.mjs pins it), read
// over normal() text; local-apartment.mjs and plot-rules.mjs read it here.
// FB-04 round 2: «لا تنسى المسبح»، «لا تغفل/لا تهمل/لا تفوّت القبو» ask for it
// (acs_brief_check._NOT_FORGET).
const NOT_FORGET = String.raw`(?:تنس|تنسي|تنسوا|تنسون|تنسين|تنساه|تنساها|تغفل|تغفلوا|تغفلون|تهمل|تهملوا|تهملون|تفوت|تفوتوا|تفوتون)`;
const NOT_DOUBLE = ['ما يكون', 'لا يكون', 'ما تكون', 'لا تكون', 'ما يصير', 'لا يصير', 'ما تصير', 'لا تصير',
  'مايكون', 'ماتكون', 'مايصير', 'ماتصير'].map(w => '(?<!' + w + ' )').join('');
export const NEGATION = String.raw`[وف]?(?:` + NOT_DOUBLE + String.raw`(?:بدون|بلاش|بلا|من\s+غير|من\s+دون)`
  + String.raw`|ما\s*(?:فيه|فيها|في|فيش|ا?بي|ا?بيه|ا?بيها|ا?بغ[يىا]|ا?بغاه|نبي|نبيه|نبيها|نبغ[يىا]|نبغاه|ا?بيش|نبيش|ا?بغاش|نبغاش|نريد|اريد`
  + String.raw`|نحتاج|احتاج|يحتاج|تحتاج|ودي|ودنا|بدي|بدنا|طلبت|طلبنا|يلزم)`
  + String.raw`|ما\s*(?:له|لها|فيه|فيها|في)\s+(?:داعي|لزوم)`
  + String.raw`|(?:لا|ما)\s*(?:نحتاج|احتاج|يحتاج|تحتاج)\s+الي`
  + String.raw`|لا\s+(?:تسوي|تسوون|تحط|تحطون|تضيف|تضيفون|تضف|تفترض|تفترضون|تعمل|تعملون|تبني|تبنون)(?:\s+(?:لي|لنا))?`
  + String.raw`|(?:مو|مب|مش|ماني|مانيب|مانا|ما\s*احنا)\s+(?:لازم|ضروري|مطلوب|عايز|عاوز|محتاج(?:ين)?|بحاجه)|مش|ممنوع`
  + String.raw`|غير\s+مطلوب(?:ه)?|(?:لا|ما)\s*(?:يوجد|توجد)`
  + String.raw`|الغ|الغي|الغوا|الغينا|الغاء|شيل|شيلوا|احذف|احذفوا|حذف|ازل|ازاله`
  + String.raw`|(?:استغنينا|استغنيت|نستغني|استغني)\s+عن`
  + String.raw`|لا(?![^\S\n]+(?:بد|مانع|` + NOT_FORGET + String.raw`)(?:[^\S\n]|$))|ليس|ليست|without|no)`;
// «المصعد مو لازم», «غرفة الخادمة غير مطلوبة», «المسبح ماله داعي», «القبو ممنوع», and «مسبح لا»
// at the end of its clause: the item, then the words that rule it out. «مسبح ليش لا» (why not)
// asks for it (FB-04 round 2). Round 4 (F2): «المسبح ما نبيه»، «المصعد ما نحتاجه»، «… ما نبيهم»،
// «المسبح مو محتاجينه»، and «مسبح: لا يوجد» at the end of its clause (acs_brief_check.NOT_NEEDED).
const WHY_NOT = ['ليش', 'ليه', 'لم', 'لما', 'لماذا', 'why'].map(w => '(?<!' + w + ' )').join('');
export const NOT_NEEDED = String.raw`(?:(?:غير|مو|مب|مش|ليس|ليست)\s+(?:مطلوب|ضروري|لازم)(?:ه|ين)?`
  + String.raw`|ما\s*(?:له|لها|فيه|فيها|في)\s+(?:داعي|لزوم)|ممنوع(?:ه)?`
  + String.raw`|ما\s*(?:ا?بي|نبي|ا?بغي|ا?بغا|نبغي|نبغا|نريد|اريد|نحتاج|احتاج|ودنا|ودي|بدنا|بدي|طلبنا|طلبت)(?:ه|ها|هم|هن)`
  + String.raw`|(?:مو|مب|مش|ماني|مانا)\s+محتاج(?:ين)?(?:ه|ها|هم)`
  + String.raw`|(?:لا|ما)\s*(?:يوجد|توجد)(?=[^\S\n]*(?:[.،,؛;:!؟?\n]|$))`
  + '|' + WHY_NOT + String.raw`لا(?=[^\S\n]*(?:[.،,؛;:!؟?\n]|$)))`;
// The one word a negation reaches past stays in its clause and on its line: «بدون قبو. مجلس
// 5.75 × 5.50 م» and «بدون قبو، صالة 6 × 5» ask for those rooms (final live check 2026-12-11:
// their sizes were dropped). acs_brief_check.IN_CLAUSE is the same text.
export const IN_CLAUSE = String.raw`[^\s.،,؛;:!؟?]+[^\S\n]+`;
// Words that begin another request (acs_brief_check.TAIL_NEW). FB-04 round 6 (decision 9): one of them
// right after an item is no word a ruling-out word before that item reaches past («المسبح ما نبيه
// ومع مشب» asks for the fire pit; acs_brief_check._GAP_ENDS).
export const TAIL_NEW = String.raw`(?:مع|ثم|نبي|نبغي|نبغا|ابي|ابغي|ابغا|نريد|اريد|نحتاج|احتاج|ودنا|ودي|بدنا|بدي)`;
const GAP_ENDS = String.raw`(?:و` + TAIL_NEW + String.raw`|و?(?:مع|ثم|لكن|بس))[^\S\n]`;
const SIZE_NEGATED = new RegExp(String.raw`(?:^|\s)(?:` + NEGATION + String.raw`|دون|غير)[^\S\n]+(?<gap>(?!` + GAP_ENDS + ')' + IN_CLAUSE + String.raw`){0,1}$`, 'iu');
// D1-80: «فيلا دورين، بدون قبو ومجلس 6 × 5» rules out the basement and asks for the majlis
// 6 × 5: a sized item that starts with «و» after the word a negation reaches past is a new
// item (acs_brief_check.new_item). «بدون ومجلس» (nothing between) stays ruled out.
// FB-04 round 6 (decision 14): a room said with «ال» after an item said with «ال» the negation rules
// out is a new item too («بدون القبو المجلس 6 × 5 م»).
const newItem = (text, start, said) => {
  const gap = said.groups.gap;
  if (!gap) return false;
  if (text.startsWith('و', start)) return true;
  const item = gap.trim();
  return item.startsWith('ال') && ROOM_NEXT_AT.test(text.slice(start)) && ABSENT_SPECS.some(s => [item, item.slice(2)].some(w => s.whole.test(w)));
};
// «غير مقاس المطبخ إلى 4 × 3.5» (phone QA FA-2): «غيّر» (change) without its shadda. A bare
// «غير» is that verb when a measure word follows it or the size is the room's new one
// («إلى 4 × 3.5»); written with the shadda it never reads «غير» (acs_brief_check._BARE_GHAYR).
const BARE_GHAYR = /(?:^|\s)غير\s+(?<what>\S+\s+)?$/u, MEASURE_WORD = /^(?:ال)?(?:مقاس|ابعاد|حجم|مساح)\S*\s+$/u;
const TO_NEW = /^\s*(?:ال[يى]|ل)\s/u;
const sizeNegated = (before, toNew, sizedNew = () => false) => {
  const said = SIZE_NEGATED.exec(before), verb = said && BARE_GHAYR.exec(before);
  return !!said && !sizedNew(said) && !(verb && verb.index === said.index && (toNew || MEASURE_WORD.test(verb.groups.what || '')));
};
// acs_brief_check._deducted: «قبل خصم الجدران والدرج والمصعد والمناور» lists what an area
// leaves out, not spaces asked for. The list runs on «و», each item at most three words, to
// a mark, a newline or a word that starts a new request («وفيه», «ونبي», «مع»...).
const DEDUCT = /(?:^|\s)(?:[وب]?(?:ال)?(?:خصم|طرح|استثناء)|(?:(?:في)?ما\s+)?عدا|لا\s+[تي]شمل|(?:ب|من\s+)?دون\s+(?:احتساب|حساب)|غير\s+شامل(?:ه|ين)?)(?=\s|$)/gu;
const CLAUSE_END = /[.؛!؟:\n،,;?]/gu;
const NEW_ASK = /^و?(?:فيه|فيها|نبي|نبغي|ابي|ابغي|نريد|اريد|نحتاج|احتاج|يكون|يوجد|مع|ثم|كذلك|ايضا)$/u;
/** Whether the item at ``start`` of plain text ``low`` follows a deduction word in its clause. */
function deducted(low, start) {
  let clause = 0;
  for (const m of low.slice(0, start).matchAll(CLAUSE_END)) clause = m.index + 1;
  const said = [...low.slice(clause, start).matchAll(DEDUCT)].pop();
  if (!said) return false;
  // «كل الأبعاد محورية، باستثناء المطبخ» describes how to measure
  // the kitchen. It is not a deduction from a total floor area.
  if (/(?:باستثناء|ما\s*عدا|عدا)\s*$/u.test(low.slice(clause,start))
      && /(?:ابعاد|مقاسات)[^.\n؛]{0,36}(?:محور|صاف)/u.test(low.slice(Math.max(0,start-100),start))) return false;
  const after = clause + said.index + said[0].length;
  let word = start, run = 0;
  while (word > after && !/\s/u.test(low[word - 1])) word--;
  for (const token of [...low.slice(after, word).split(/\s+/u).filter(Boolean), /^\S*/u.exec(low.slice(word))[0]]) {
    if (NEW_ASK.test(token)) return false;
    run = token.startsWith('و') ? 1 : run + 1;
    if (run > 3) return false;
  }
  return true;
}
const FLOOR_HEADER = /^\s*[-•*]?\s*(?:ال)?(?:دور|طابق)\s+(?:ال)?(ارضي|اول|ثاني|ثالث|رابع|خامس)\S*\s*:/u;
const HEADER_LEVEL = {ارضي:0, اول:1, ثاني:2, ثالث:3, رابع:4, خامس:5};
// FB-37 (D3-15): a size row keeps the room's own words («مقلط»، «مطبخ تحضيري»، «مجلس رجال»)
// when they say more than its family's name (acs_brief_check._size_title).
const QUALIFIER = /^(?:(?:ال)?[^\s\d]{2,}(?:ي|يه)|(?:ال|لل)?(?:رجال|نساء|ضيوف|عائله|كبير|صغير|كبيره|صغيره))$/u;
const NOT_QUALIFIER = new Set(['حوالي', 'تقريبي', 'تقريبيه', 'صافي', 'الصافي', 'اجمالي', 'الاجمالي', 'كلي', 'فعلي', 'حقيقي',
  'داخلي', 'داخليه', 'صافيه', 'فعليه', 'علي', 'الي', 'التي', 'الذي', 'حتي', 'لكي', 'اي']);
const titleWords = s => plainMap(s).low.split(/\s+/u).filter(Boolean).map(w => w.startsWith('ال') && w.length > 3 ? w.slice(2) : w).join(' ');
function sizeTitle(brief, m, start, role, name) {
  if (['bedroom', 'master_bedroom', 'bathroom', 'pool'].includes(role)) return null;
  const nameAt = start + m[0].indexOf(m.groups.name), nameEnd = nameAt + m.groups.name.length;
  let end = nameEnd, n = 0;
  // FB-47: up to two describing words right after the name, whatever follows them
  // («مطبخ رئيسي عائلي بمقاس تقريبي»، «مطبخ تحضيري خلفي»): acs_brief_check._size_title.
  const gapAt = start + m[0].indexOf(m.groups.gap, nameEnd - start);
  for (const word of m.groups.gap.matchAll(/\S+/gu)) {
    const plainWord = plainMap(word[0]).low;
    if (n++ >= 2 || !QUALIFIER.test(plainWord) || NOT_QUALIFIER.has(plainWord)) break;
    end = gapAt + word.index + word[0].length;
  }
  if (end === nameEnd && titleWords(name) === titleWords(SIZE_LABELS[role] ?? '')) return null;
  return brief.slice(nameAt, end).trim();
}
// Same narrow heading and adjacent bed evidence as acs_brief_check._unit_bedroom.
// The unqualified word «غرفة» is otherwise deliberately left unclassified.
const UNIT_HEAD = /^[ \t*•-]*(?:ال)?وحده[ \t]+(الاولي|الثانيه|الثالثه|الرابعه|الخامسه|السادسه|[0-9]{1,2})[ \t]*[:：-][ \t]*(غرفه (?:عائليه|متعدده الاسره|نوم))[ \t]*:?[ \t]*\r?\n[\s*•-]*$(?![\s\S])/mu;
const UNIT_BED = /^[ \t]*(?:م|امتار|مترا|متر)?[.،]?[ \t]*\r?\n[\s*•-]*(?:سرير(?:ان|ين)?|(?:[0-9]{1,2}|ثلاثه?|اربعه?|خمسه?|سته?) اسره)(?![\p{L}\p{N}_])/u;
const UNIT_DROP = /(?<![\p{L}\p{N}_])[وف]?(?:الغ(?:ي|يت|اء|ينا|وا)?|احذف|حذف|شيل|استغن(?:يت|ينا|ي) عن|تراجعت عن|بدون|لا اريد|ما ابي|مابي)[ \t]+(?:مقاس |ابعاد )?(?:ال)?(?:وحده|غرفه)(?:[ \t]+([\p{L}\p{N}_]+))?/gu;
const UNIT_GAP = new RegExp('^(?:' + SIZE_WORDS_SAID + ')$', 'u');
function unitBedroom(low, start, end) {
  const head = UNIT_HEAD.exec(low.slice(Math.max(0, start - 160), start));
  const bed = UNIT_BED.exec(low.slice(end, end + 96));
  if (!head || !bed || /غير مطلوب|ملغ|اختياري|اذا |مستقبلا/u.test(low.slice(end + bed[0].length, end + 96).split('\n')[0])) return false;
  for (const match of low.slice(end).matchAll(UNIT_DROP)) {
    if (!match[1] || [head[1].replace(/^ال/u,''), 'نوم', 'هذه', 'سابقه', head[2].split(' ')[1]].includes(match[1].replace(/^ال/u,''))) return false;
  }
  return true;
}

/** Every room size the brief states, as candidate rows (metric stated_room_size_m). */
export function roomSizes(brief) {
  const text = normal(String(brief ?? '')).replace(/[A-Z]/g,c=>c.toLowerCase()), out = [], plainText = plainMap(String(brief ?? ''));
  const lineAt = i => { const a = text.lastIndexOf('\n', i - 1) + 1, b = text.indexOf('\n', i); return text.slice(a, b < 0 ? text.length : b); };
  const folded = fold(text);
  const plainAt = start => { let k = 0; while (k < plainText.where.length && plainText.where[k] < start) k++; return k; };
  const listedOut = start => deducted(plainText.low, plainAt(start));
  const sizes = new RegExp(ROOM_SIZE.source, ROOM_SIZE.flags);
  for (let m; (m = sizes.exec(text));) {
    const name = m.groups.name.trim(), start = m.index;
    let end = start + m[0].length;
    let role = SIZE_NAMES.find(([, p]) => new RegExp('^(?:' + p + ')$', 'u').test(name))?.[0];
    if (/^غرف[هة]$/u.test(name)) {
      if (!UNIT_GAP.test(m.groups.gap) || !unitBedroom(plainText.low, plainAt(cp(brief.slice(0, start))), plainAt(cp(brief.slice(0, end))))) {
        sizes.lastIndex = start + m.groups.name.length;
        continue;
      }
      role = 'bedroom';
    }
    if (!role || (sizeNegated(text.slice(Math.max(0, start - 18), start), TO_NEW.test(m.groups.gap), said => newItem(text, start, said))
      && !kept(plainText.low, plainAt(start))) || listedOut(start)) {
      // «بدون المسبح المجلس 6 × 5 م»، «بدون السينما المنزلية المجلس 6 × 5 م»: the size is the majlis's
      // (acs_brief_check._sizes, FB-04 round 6, decision 14); words of the item's own name said with «ال» come first.
      const gapAt = start + m[0].indexOf(m.groups.name) + m.groups.name.length;
      for (const word of role ? m.groups.gap.matchAll(/\S+/gu) : []) {
        if (ROOM_NEXT_WORD.test(word[0])) { sizes.lastIndex = gapAt + word.index; break; }
        if (!word[0].startsWith('ال')) break;
      }
      continue;
    }
    // A block of storeys («مكتب إداري من دورين 10 × 7») or the building («مستودع مواد غذائية
    // 50 × 36») is no room's size; a room may still follow its first word («مستودع فيه مطبخ
    // 3 × 2 م»), so the search goes on from there (acs_brief_check._sizes).
    if (STOREYS.test(m.groups.gap) || BUILDING_SAID.test(m.groups.gap) || (role === 'store' && !/^غرف/u.test(name) && m[0].startsWith(m.groups.name)
      && !LISTED.test(text.slice(Math.max(0, start - 6), start)))) {
      sizes.lastIndex = start + m[0].indexOf(m.groups.name) + m.groups.name.length;
      continue;
    }
    if (/^[a-z]/u.test(name) && (!/^\s*(?:clear|internal|net|centreline|centerline|dimensions?|size|of|is|[:=])?\s*$/u.test(m.groups.gap)
        || /\b(?:no|without|except|exclude)\s+(?:a\s+|the\s+)?$/u.test(text.slice(Math.max(0,start-25),start)))) continue;
    let sides = [sideOf(m.groups.a), sideOf(m.groups.b)], conversion = '';
    const feet = FEET.exec(text.slice(end));
    const unit = new RegExp('^\\s*('+U+')(?![\\p{L}\\p{N}_²])','iu').exec(text.slice(end));
    if (feet) {
      conversion = sideText(sides[0]) + ' × ' + sideText(sides[1]) + ' قدم = ';
      sides = sides.map(v => Math.round(v * FOOT_M * 100) / 100); end += feet[0].length;
    } else if(unit && factor(unit[1])!==1) {
      conversion = sides.join(' × ') + ' ' + unit[1] + ' = ';
      sides = sides.map(v=>Math.round(v*factor(unit[1])*1e6)/1e6);
      end += unit[0].length;
    }
    if (!sides.every(v => v >= 0.5 && v <= 60)) continue;
    // «ثلاث غرف نوم منها رئيسية 4.5 × 4 م»: the size is the master bedroom's, one room.
    const master = role === 'master_bedroom' || (role === 'bedroom' && /رئيسي|ماستر/u.test(m.groups.gap) && !NOT_MASTER.test(m.groups.gap));
    if (master) role = 'master_bedroom';
    let count = /^(?:ال)?(?:غرفتا|غرفتي|غرفتان|غرفتين|دورتا|دورتي|دورتان|دورتين|مكتبان|مكتبين)\s/u.test(name + ' ') ? 2 : 1;
    const said = SIZE_COUNT_BEFORE.exec(text.slice(Math.max(0, start - 12), start));
    if (!master && said && /^(?:غرف|دورات)\s|^(?:ال)?(?:حمامات|مكاتب)(?![\p{L}])/u.test(name)) count = Number(said[1]) || SIZE_COUNT_WORDS[said[1]] || teenOf(said[1]) || count;
    const line = lineAt(start), header = FLOOR_HEADER.exec(line);
    const basis = sizeBasis(folded, fold(text.slice(0, start)).length);
    const family = role === 'master_bedroom' ? 'bedroom' : role;
    const title = sizeTitle(String(brief ?? ''), m, start, role, name);
    const after = MIN_AFTER.exec(text.slice(end)), least = MIN_SIZE.test(m.groups.gap) || !!after;
    if (after) end += after[0].length;
    out.push({id: 'text-' + cp(brief.slice(0, start)) + '-' + SIZE_METRIC, metric: SIZE_METRIC, role, family,
      ...(master ? {master: true} : {}), sides, basis, count, ...(header ? {level: HEADER_LEVEL[header[1]]} : {}),
      ...(title ? {title} : {}), ...(least ? {bound: 'min'} : {}),
      expected: Math.round(sides[0] * sides[1] * 100) / 100, label: 'مقاس ' + (title || SIZE_LABELS[role]),
      shown: (least ? 'لا يقل عن ' : '') + conversion + sizeShown(sides, basis, count),
      source: 'requested', source_id: 'brief:text', evidence: brief.slice(start, end),
      source_span: {start: cp(brief.slice(0, start)), end: cp(brief.slice(0, end))}, confirmed: false});
  }
  return out;
}

// ── the entrance side the owner states (GM decision 07) ─────────────────────
// «المدخل من الشمال»، «مدخل العائلة من الشمال»، «المدخل الرئيسي على الشارع الشرقي»، «باب
// البيت جهة الجنوب»: the side of the main (family) entrance, a row (stated_entrance_side,
// role main) the review holds the plan's ground entrance door to. «يدخل ضيف المجلس من
// الشرق»: the guests' (role guest), as acs_plot_rules.guest_entrance_side reads it. The
// same words as acs_brief_check._entrances, over the same plain() text (a parity test).
export const ENTRANCE_METRIC = 'stated_entrance_side';
export const ENTRANCE_LABEL = Object.freeze({main: 'المدخل الرئيسي', guest: 'مدخل الضيوف', service: 'مدخل الخدمة'});
export const SIDE_NAME = Object.freeze({N: 'الشمال', E: 'الشرق', S: 'الجنوب', W: 'الغرب'});
const SIDE_KEY = {شمال: 'N', شرق: 'E', جنوب: 'S', غرب: 'W'};
const WORD = '[\\p{L}\\p{N}_]';
const TO_PLACE = '(?:(?:جهه|واجهه|ناحيه|طرف|شارع|اتجاه|جانب)\\s+(?:ال)?)?';
const SIDE_WORD = `(?<side>شمال|شرق|جنوب|غرب)(?:ي|يه)?(?!${WORD})(?!\\s+(?:ال)?(?:شرق|غرب)(?:ي|يه)?(?!${WORD}))`;
const AT_SIDE = '\\s+(?:(?:من|علي|في|الي|نحو|باتجاه|ناحيه|جهه)\\s+(?:ال)?|لل|بال|ب|ل)' + TO_PLACE + SIDE_WORD;
const MAIN_ENTRANCE = new RegExp(`(?<!${WORD})[وف]?(?<entry>`
  + '(?:ال)?مدخل(?:\\s+(?:ال)?رئيسي(?:ه)?)?'
  + '(?:\\s+(?:لل|ل)?(?:ال)?(?:عائله|اسره|اهل|بيت|منزل|فيلا|فله|عماره|مبني|بنايه|سكن|دار))?(?:\\s+(?:ال)?رئيسي(?:ه)?)?'
  + '|(?:ال)?باب\\s+(?:ال)?(?:رئيسي|بيت|منزل|فيلا|فله|عماره|مبني|بنايه|سكن|دار)(?:\\s+(?:ال)?رئيسي)?'
  + '|[تي]دخل\\s+(?:ال)?(?:عائله|اسره|اهل)'
  + ')(?:\\s+(?:ال)?واحد(?:ه)?)?(?:\\s+(?:يكون|تكون|يطل|تطل|مطل|يفتح|مفتوح|يقع))?' + AT_SIDE, 'gud');
const MAIN_DIRECTION = new RegExp(`(?<!${WORD})[وف]?(?<entry>(?:ال)?مدخل\\s+(?:ال)?رئيسي)\\s+(?:ال)?` + SIDE_WORD, 'gud');
const SERVICE_ENTRANCE = new RegExp(`(?<!${WORD})[وف]?(?<entry>(?:ال)?(?:مدخل|باب|بوابه)\\s+(?:خاص\\s+)?(?:لل|ل|ال)?خدم(?:ه|ات)(?!${WORD}))`
  + '(?:\\s+(?:ال)?مستقل)?\\s+(?:(?:من|علي|في|جهه|ناحيه|الي|باتجاه)\\s+)?(?:ال)?' + SIDE_WORD, 'gud');
// acs_plot_rules.guest_side_reading: a guest word, then its side over words of its own clause.
const GUEST_WORD = /ضيف|ضيوف|مجلس/gu;
const GUEST_SIDE_ROW = /(?:ضيف|ضيوف|مجلس)(?<gap>[^\n.]{0,25}?)من\s+(?:ال)?(?<side>شمال|شرق|جنوب|غرب)/uy;
const GUEST_GAP = new RegExp(`[،,؛;]|عائل|اسر|اهل|رئيسي|تدخل|[يت]طل|مطل|[يت]شرف|(?<!${WORD})و?(?:ال)?(?:مدخل|باب)(?!${WORD})`, 'u');
const ENTRY_NEGATED = new RegExp(String.raw`(?:^|\s)(?:` + NEGATION + String.raw`|دون|غير)[^\S\n]+(?<gap>(?!` + GAP_ENDS + ')' + IN_CLAUSE + String.raw`){0,1}$`, 'u');
// The words after an item stay in its clause: «مع مسبح، مو لازم مصعد» asks for the pool (acs_brief_check._NOT_NEEDED).
const ENTRY_NOT_NEEDED = new RegExp(String.raw`^[^\p{L}\p{N}_.،,؛;!؟?\n]{0,3}(?:` + IN_CLAUSE + String.raw`){0,1}` + NOT_NEEDED + `(?!${WORD})`, 'u');
const ENTRY_LATER = /^[^\p{L}\p{N}_]{0,3}(?:\S+\s+){0,2}(?:مستقبل|لاحق|اختياري|ان\s+امكن)/u;
// acs_plot_rules._normal and its guest words: guests get a door of their own, from a side.
const plotNormal = s => s.replace(/[أإآ]/g, 'ا').replace(/ة/g, 'ه').replace(/[ـً-ْ]/g, '');
const GUEST_ENTRY = [/(?:يدخل|مدخل|باب|بوابه)\s+(?:خاص\s+)?(?:لل|ال)?(?:ضيف|ضيوف|مجلس)/gu,
  /(?:ال)?(?:ضيف|ضيوف)\s+(?:ال)?مجلس\s+(?:من|عبر)/gu];
/** [start, end, side] of the guests' side in normalised ``text``, or null: from the guests'
 *  entry words first, then from the first guest word (acs_plot_rules.guest_side_reading). */
export function guestSideReading(text) {
  const entries = GUEST_ENTRY.flatMap(p => [...text.matchAll(p)]);
  if (!entries.length) return null;
  const at = [...new Set(entries.map(m => m.index + m[0].search(/ضيف|ضيوف|مجلس/u)))].sort((a, b) => a - b);
  for (const start of at.concat([...text.matchAll(GUEST_WORD)].map(w => w.index))) {
    GUEST_SIDE_ROW.lastIndex = start;
    const m = GUEST_SIDE_ROW.exec(text);
    if (m && !GUEST_GAP.test(m.groups.gap)) return [m.index, m.index + m[0].length, SIDE_KEY[m.groups.side]];
  }
  return null;
}
/** The side guests come in from («يدخل ضيف المجلس من الشرق» -> 'E'), as acs_plot_rules.guest_entrance_side. */
export function guestEntranceSide(brief) {
  const found = guestSideReading(plotNormal(String(brief ?? '')));
  return found ? found[2] : null;
}
// acs_brief_check.normal()+lower(): digits in ASCII, plain letters, no marks or tatweel;
// ``where`` is each UTF-16 unit's code point index in the brief.
function plainMap(brief) {
  let out = '';const where = [];let i = 0;
  for (const ch of brief) {
    let c = ch;
    if (/[ً-ْٰـ​-‏؜⁦-⁩﻿]/u.test(c)) { i++; continue; }
    const n = c.codePointAt(0);
    if (n >= 0x660 && n <= 0x669) c = String(n - 0x660);
    else if (n >= 0x6F0 && n <= 0x6F9) c = String(n - 0x6F0);
    else c = {'٫': '.', '٬': ',', 'أ': 'ا', 'إ': 'ا', 'آ': 'ا', 'ٱ': 'ا', 'ة': 'ه', 'ى': 'ي'}[c] ?? c;
    out += c;for (let k = 0; k < c.length; k++) where.push(i);
    i++;
  }
  // «غرف نووم»: a letter typed twice in «نوم» is read as «نوم» (acs_brief_check.normal).
  for (const m of [...out.matchAll(/(?<=نو)و+(?=م)/gu)].reverse()) {
    out = out.slice(0, m.index) + out.slice(m.index + m[0].length);
    where.splice(m.index, m[0].length);
  }
  return {low: out.toLowerCase(), where};
}
/** Rows for the sides the brief states for the main and guests' entrance (metric
 *  stated_entrance_side), as acs_brief_check.extract makes them: none where its words name
 *  two sides for one, or rule it out. */
export function entranceSides(brief) {
  const text = String(brief ?? ''), {low, where} = plainMap(text), chars = Array.from(text), out = [];
  const negated = (start, end) => (ENTRY_NEGATED.test(low.slice(Math.max(0, start - 18), start)) && !kept(low, start, end))
    || ENTRY_LATER.test(low.slice(end, end + 30)) || ENTRY_NOT_NEEDED.test(low.slice(end, end + 30)) || deducted(low, start);
  const add = (role, start, end, side) => {
    const a = where[start], b = where[end - 1] + 1, evidence = chars.slice(a, b).join('');
    if (!evidence.trim()) return;
    out.push({id: 'brief-entrance-side' + (out.length ? '-' + (out.length + 1) : ''), metric: ENTRANCE_METRIC,
      source: 'requested', source_id: 'brief:text', confirmed: true, evidence, source_span: {start: a, end: b},
      expected: side, label: ENTRANCE_LABEL[role], shown: SIDE_NAME[side], role});
  };
  const main = [...low.matchAll(MAIN_ENTRANCE), ...low.matchAll(MAIN_DIRECTION)].filter(m => !negated(m.indices.groups.entry[0], m.index + m[0].length));
  if (main.length && new Set(main.map(m => m.groups.side)).size === 1)
    add('main', main[0].indices.groups.entry[0], main[0].index + main[0][0].length, SIDE_KEY[main[0].groups.side]);
  const service = [...low.matchAll(SERVICE_ENTRANCE)].filter(m => !negated(m.indices.groups.entry[0], m.index + m[0].length));
  if (service.length && new Set(service.map(m => m.groups.side)).size === 1)
    add('service', service[0].indices.groups.entry[0], service[0].index + service[0][0].length, SIDE_KEY[service[0].groups.side]);
  // Read as the guest door's side is (acs_brief_check._entrances).
  const side = guestEntranceSide(text), found = side ? guestSideReading(low) : null;
  if (found && found[2] === side && !negated(found[0], found[1])) add('guest', found[0], found[1], side);
  return out;
}

// ── B11: the deed's side lengths (acs_brief_check.deed_sides, test_reading_slips) ──
// «شمالاً ٢٥ م، جنوباً ٢٤٫٥ م، شرقاً ٣٥ م، غرباً ٣٥ م»، «الشمال والجنوب 35 م، الشرق 11.12 م،
// الغرب 12.5 م»: opposite sides equal within 0.05 m are the plot; otherwise ACS uses the
// shorter north/south side (the width) by the shorter east/west side (the depth), said as
// the assumption it is for the owner to confirm. A street or a setback is no boundary.
const DEED_KEY = {شمال: 'N', جنوب: 'S', شرق: 'E', غرب: 'W'};
const DEED_WORD = String.raw`(?:ال)?(?:(?:حد|ضلع)\s+(?:ال)?)?(?:شمال|جنوب|شرق|غرب)(?:ا|ي|يه)?`;
const DEED_ITEM = new RegExp(`(?<!${WORD})(?<sides>${DEED_WORD}(?:\\s*(?:و|،|,)\\s*${DEED_WORD})*)`
  + String.raw`\s*[:：]?\s*(?:(?:بطول|طوله|طولها)\s*)?(?<n>[0-9]+(?:\.[0-9]+)?)\s*(?:م|متر|مترا|امتار)(?![\p{L}\p{N}_²2])`, 'gu');
const DEED_NOT = /(?:شارع|ارتداد\S*|بارتداد\S*|واجهه|مدخل|باب|عرض|بعرض|عمق|جهه|من|الي|علي|نحو)\s*$/u;
const AREA_N = String.raw`(?<a>[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+(?:\.[0-9]+)?)\s*(?:م\s*(?:2|²)|م²|متر\s*مربع)`;
const DEED_AREA = new RegExp(String.raw`(?:مساحه\s+(?:ال)?(?:ارض|قطعه|صك)|(?<!${WORD})[وب]?(?:ال)?(?:ارض|قطعه|صك)\S*[^.\n؛]{0,40}?مساحت(?:ها|ه))\s*[:=]?\s*` + AREA_N, 'u');
const DEED_AREA_AFTER = new RegExp(String.raw`^\s*[،,]?\s*(?:و|ب)?(?:ال)?مساح(?:ه|تها|ته)(?:\s+(?:ال)?(?:ارض|صك|اجماليه))?\s*[:=]?\s*` + AREA_N, 'u');
export const TRAPEZOID = new RegExp(`(?<!${WORD})[وبفل]?(?:ال|ل)?(?:ارض|قطعه)\\s+(?:[^\\s.،؛:]+\\s+){0,2}?شبه\\s+منحرف(?:ه)?(?!${WORD})`, 'u');
/** «الأرض ليست مستطيلة؛ سنستخدم مستطيلًا داخلها بمساحة … م² من … م². افترضنا الزوايا قائمة.» (acs_brief_check.plot_notice) */
export const plotNotice = (inner, whole = null, said = false) => 'الأرض ليست مستطيلة؛ سنستخدم مستطيلًا داخلها بمساحة ' + sideText(inner) + ' م²'
  + (whole == null ? '' : ' من ' + (said ? '' : 'نحو ') + sideText(whole) + ' م²') + '. افترضنا الزوايا قائمة.';
/** The four boundary lengths ``brief`` states as a deed gives them, or null:
 *  {sides:{N,S,E,W}, rectangle, plot:[width, depth], inner_m2, area_m2, area_said, evidence}. */
export function deedSides(brief) {
  const text = String(brief ?? ''), {low, where} = plainMap(text), chars = Array.from(text), found = {};
  let first = null, last = null;
  for (const m of low.matchAll(DEED_ITEM)) {
    const clause = low.slice(Math.max(...['.', '\n', '؛'].map(c => low.lastIndexOf(c, m.index - 1))) + 1, m.index);
    if (clause.includes('ارتداد') || DEED_NOT.test(clause)) continue;
    for (const w of m.groups.sides.match(/شمال|جنوب|شرق|غرب/gu)) (found[DEED_KEY[w]] ??= new Set()).add(Number(m.groups.n));
    first ??= m.index; last = m.index + m[0].length;
  }
  const keys = ['N', 'S', 'E', 'W'];
  if (!keys.every(k => found[k]?.size === 1) || Object.keys(found).length !== 4) return null;
  const sides = Object.fromEntries(keys.map(k => [k, [...found[k]][0]]));
  if (!keys.every(k => sides[k] >= 2 && sides[k] <= 1000)) return null;
  const rectangle = Math.abs(sides.N - sides.S) <= 0.05 && Math.abs(sides.E - sides.W) <= 0.05;
  const width = Math.min(sides.N, sides.S), depth = Math.min(sides.E, sides.W);
  const area = low.slice(last).match(DEED_AREA_AFTER) || low.match(DEED_AREA);
  const said = area ? Number(area.groups.a.replace(/,/g, '')) : null;
  const whole = said ?? (sides.N + sides.S) / 2 * (sides.E + sides.W) / 2;
  const round = v => Math.round(v * 100) / 100;
  return {sides, rectangle, plot: [width, depth], inner_m2: round(width * depth), area_m2: round(whole), area_said: said != null,
    evidence: chars.slice(where[first], where[last - 1] + 1).join('')};
}

// ── a curved or angled shape the owner states (stage 1: said, not drawn) ─────
// «مجلس بواجهة نصف دائرية»، «جدار مائل»، «درج حلزوني»، «أرض مثلثة»: ACS draws every room
// and wall as a right-angled rectangle, so each such shape is a row in the owner's own
// words (stated_shape) that says it is drawn with straight walls, never dropped silently.
// The same words as acs_brief_check._shapes, over the same plain() text (a parity test,
// test_brief_shape_words): a shape word after a building noun of its own clause, at most
// two words between; a ring road, an arch, a corner plot or a shape ruled out make no row.
export const SHAPE_METRIC = 'stated_shape';
export const SHAPE_SHOWN = 'يُرسم بجدران مستقيمة — الشكل المنحني أو المائل غير مدعوم بعد';
export const PLOT_SHAPE_SHOWN = 'تُرسم الأرض مستطيلة — الأرض غير المستطيلة غير مدعومة بعد';
const MAX_SHAPES = 8;
const SHAPE_KINDS = [
  ['curved', String.raw`نصف\s+(?:ال)?دائر(?:ي|يه|ه|يا)|دائري(?:ه|ا)?|دائره|مدور(?:ه|ا)?|مقوس(?:ه|ا)?|منحني(?:ه|ات|ا)?|بيضاوي(?:ه|ا)?`
    + String.raw`|حلزوني(?:ه|ا)?|semi[\s-]?circular|curved|round(?:ed)?|circular|oval|spiral`],
  ['polygon', String.raw`مثمن(?:ه|ا)?|مسدس(?:ه|ا)?|مثلث(?:ه|ي|يه|ا)?|شبه\s+منحرف(?:ه|ا)?|octagonal|hexagonal|triangular`],
  ['angled', String.raw`ما[ئي]ل(?:ه|ا)?|مشطوف(?:ه|ا)?|بارز(?:ه|ا)?|angled|slanted|diagonal|chamfered|bay`],
].map(([kind, words]) => [kind, new RegExp(String.raw`^و?(?:ال)?(?:` + words + ')$', 'u')]);
const SHAPE_AR = String.raw`نصف\s+(?:ال)?دائر(?:ي|يه|ه|يا)|دائري(?:ه|ا)?|مدور(?:ه|ا)?|مقوس(?:ه|ا)?|منحني(?:ه|ات|ا)?|بيضاوي(?:ه|ا)?|حلزوني(?:ه|ا)?`
  + String.raw`|مثمن(?:ه|ا)?|مسدس(?:ه|ا)?|مثلث(?:ه|ي|يه|ا)?|شبه\s+منحرف(?:ه|ا)?|ما[ئي]ل(?:ه|ا)?|مشطوف(?:ه|ا)?|بارز(?:ه|ا)?`;
const SHAPE_WORD = new RegExp(`(?<!${WORD})(?:و?(?:ال)?(?:${SHAPE_AR})|(?<=شكل\\s)(?:ال)?دائره)(?!${WORD})`, 'gu');
const SHAPE_TOKEN = new RegExp(`^و?(?:ال)?(?:${SHAPE_AR}|دائره)$`, 'u');
const SHAPE_EN_WORDS = String.raw`semi[\s-]?circular|curved|round(?:ed)?|circular|oval|octagonal|hexagonal|triangular|angled|slanted|diagonal|chamfered|spiral|bay`;
const SHAPE_EN = new RegExp(`(?<![\\p{L}\\p{N}_-])(?:${SHAPE_EN_WORDS})(?![\\p{L}\\p{N}_-])`, 'gu');
const SHAPE_EN_TOKEN = new RegExp(`^(?:${SHAPE_EN_WORDS})$`, 'u');
const SHAPE_NOUN = new RegExp(String.raw`^[وبفل]?(?:ال|ل)?(?:واجه(?:ه|ات|ت(?:ه|ها))|جدار(?:ه|ها|ا)?|جدران(?:ه|ها)?|جدر|حائط(?:ا)?|حوائط|مجلس(?:ا)?|مجالس`
  + String.raw`|صال(?:ه|ات|ون|ونا|ونات)|بهو(?:ا)?|رده(?:ه|ات)|غرف(?:ه|ات|تين|تان)?|مدخل(?:ا)?|مداخل|درج(?:ا)?|سلم(?:ا)?|سلالم`
  + String.raw`|شرف(?:ه|ات)|بلكون(?:ه|ات)?|تراس(?:ات|ا)?|شباك(?:ا)?|شبابيك|نافذه|نوافذ|بروز(?:ات|ا)?|سقف(?:ا)?|اسقف|سقوف`
  + String.raw`|زاوي(?:ه|تين|تان)|زوايا(?:ه|ها)?|مبني|مباني|فيلا|فله|فلل|عماره|بيت(?:ا)?|منزل(?:ا)?|مستودع(?:ا)?|مصنع(?:ا)?|مسبح(?:ا)?|حوض(?:ا)?|ارض|قطعه)$`, 'u');
const PLOT_NOUN = /^(?:[وبفل]?(?:ال|ل)?(?:ارض|قطعه)|plots?|land|site|lot)$/u;
// acs_brief_check._SHAPE_WHOLE: «فيلا بدرج حلزوني» gives the stair its shape, not the villa.
const SHAPE_WHOLE = /^[وبفل]?(?:ال|ل)?(?:مبني|مباني|فيلا|فله|فلل|عماره|بيت|منزل|مستودع|مصنع)$/u;
const SHAPE_NOUN_EN = new RegExp(String.raw`^(?:facades?|façades?|fronts?|walls?|majlis|halls?|salons?|lobby|lobbies|foyers?|rooms?`
  + String.raw`|bedrooms?|entrances?|entry|entries|stairs?|staircases?|stairways?|balcony|balconies`
  + String.raw`|terraces?|windows?|projections?|roofs?|ceilings?|corners?|buildings?|villas?|houses?|warehouses?`
  + String.raw`|pools?|plots?|land|site|lot)$`, 'u');
const SHAPE_JOIN = new Set(['او', 'و', 'شكل', 'بشكل', 'الشكل', 'هيئه', 'بهيئه', 'ذو', 'ذات', 'ذا', 'نصف', 'and', 'or', '&']);
const SHAPE_STOP = new Set([
  'من', 'علي', 'الي', 'في', 'عن', 'عند', 'حول', 'قرب', 'بقرب', 'قريب', 'قريبه', 'بجوار', 'بجانب', 'جنب',
  'مع', 'مقابل', 'امام', 'خلف', 'وراء', 'طريق', 'الطريق', 'طريقه', 'شارع', 'الشارع', 'حي', 'الحي', 'مثل',
  'غير', 'مو', 'مب', 'ليس', 'ليست', 'لا', 'ولا', 'بدون', 'بلا', 'دون',
  'قوس', 'بقوس', 'القوس', 'اقواس', 'باقواس', 'الاقواس', 'عقد', 'بعقد', 'عقود',
  'the', 'a', 'an', 'to', 'of', 'in', 'on', 'at', 'by', 'for', 'from', 'with', 'near', 'around', 'into',
  'onto', 'road', 'roads', 'street', 'not', 'no', 'is', 'are', 'was', 'be', 'arch', 'arches', 'arched', 'archway']);
const SHAPE_CLAUSE = /[،,؛;:\n!؟?()]|\.(?![0-9])/gu;
const SHAPE_LIST_NEGATED = new RegExp(String.raw`(?:^|\s)(?:` + NEGATION + String.raw`|دون)\s+(?:\S+\s+){1,3}(?:او|ولا|or|nor)\s+$`, 'u');
// acs_brief_check._SHAPE_WISH_NEGATED: «لا أريد أن تكون الواجهة دائرية» rules the shape out.
const WISH = String.raw`(?:اريد|نريد|ابي|نبي|ابغ[يىا]|نبغ[يىا]|احب|نحب|ودي|ودنا|بغيت|بغينا|ابا|نبا)`;
const SHAPE_WISH_NEGATED = new RegExp(String.raw`(?:^|\s)(?:لا|ما)\s*` + WISH + String.raw`\s+(?:(?!(?:و|ف)?(?:` + WISH
  + String.raw`|لكن|بل|بس)\s)\S+\s+){0,5}$`, 'u');
// acs_brief_check._BAY_WORD: «شباك بارز» is a bay window; «مدخل بارز» only stands out.
const BAY_WORD = /^و?(?:ال)?بارز(?:ه)?$/u;
const WINDOW_NOUN = /^[وبفل]?(?:ال|ل)?(?:شباك|شبابيك|نافذه|نوافذ)$/u;
const SHAPE_EN_NEGATED = /(?:^|[^\p{L}\p{N}_'])(?:no|not|without|never|avoid|nor|don't|dont|doesn't|do\s+not)(?:[^\p{L}\p{N}_]+[\p{L}\p{N}_']+){0,3}[^\p{L}\p{N}_]*$/u;
const MADE_STRAIGHT = /^[^\p{L}\p{N}_]{0,3}(?:\S+\s+){0,2}(?:مستقيم|مستطيل|متعامد|straight|rectangular)/u;
const SHAPE_BARE_GHAYR = /(?:^|\s)غير\s+(?:\S+\s+)?$/u;
const shapeStop = word => SHAPE_STOP.has(word) || (word[0] === 'و' && SHAPE_STOP.has(word.slice(1)));
// acs_brief_check._shape_noun_before: [start, head, said as a change] of the noun before a shape word.
function shapeNounBefore(tokens, shape) {
  let gap = 0, i = tokens.length - 1, toNew = false;
  while (i >= 0) {
    const word = tokens[i][2], after = i + 1 < tokens.length ? tokens[i + 1][2] : shape;
    if (word === 'الي' && (['شكل', 'هيئه', 'نصف'].includes(after) || (i + 1 === tokens.length && !/^و?ال/u.test(shape)))) {
      toNew = true; i--; continue;
    }
    if (SHAPE_TOKEN.test(word) || SHAPE_JOIN.has(word) || (word === 'علي' && ['شكل', 'هيئه'].includes(after))) { i--; continue; }
    if (shapeStop(word)) return null;
    if (SHAPE_NOUN.test(word)) {
      const head = word;
      while (i > 0) {
        const first = tokens[i][2];
        if (first[0] === 'و' && SHAPE_NOUN.test(first.slice(1))) break;
        if (SHAPE_NOUN.test(tokens[i - 1][2]) && !SHAPE_WHOLE.test(tokens[i - 1][2])) i -= 1;
        else if ('بل'.includes(first[0]) && SHAPE_NOUN.test(first.slice(1)) && i > 1
          && /^\p{L}+$/u.test(tokens[i - 1][2]) && !shapeStop(tokens[i - 1][2]) && SHAPE_NOUN.test(tokens[i - 2][2])
          && !SHAPE_WHOLE.test(tokens[i - 2][2])) i -= 2;
        else break;
      }
      let start = tokens[i][0];
      const first = tokens[i][2];
      if ('وبف'.includes(first[0]) && SHAPE_NOUN.test(first.slice(1))) start += 1;
      // «جدار المجلس منحني»: a wall is asked, not a round room.
      if (first !== head && DRAWN_ROOM.test(head) && DRAWN_WALL.test(first)) return [start, first, toNew];
      return [start, head, toNew];
    }
    if (++gap > 2) return null;
    i--;
  }
  return null;
}
// acs_brief_check._shape_noun_after: [end, head] of the noun an English shape word comes before.
function shapeNounAfter(tokens, bay) {
  let gap = 0;
  for (const [, end, word] of tokens) {
    if (SHAPE_EN_TOKEN.test(word) || SHAPE_JOIN.has(word)) continue;
    if (shapeStop(word)) return null;
    if (SHAPE_NOUN_EN.test(word) && (!bay || word === 'window' || word === 'windows')) return [end, word];
    if (bay) return null;
    if (++gap > 2) return null;
  }
  return null;
}
// acs_brief_check._shape_ruled_out: the words that rule a shape or an element out, over its
// own clause; ``original(a, b)`` is the brief's own text of the plain span [a, b).
function shapeRuledOut(low, original, {start, end, cs, toNew, feature = false}) {
  const at = Math.max(cs, start - 18), before = low.slice(at, start), clause = low.slice(cs, start);
  let after = low.slice(end, end + 30);
  let said = ENTRY_NEGATED.exec(before);
  const verb = SHAPE_BARE_GHAYR.exec(before);
  if (said && verb && verb.index === said.index) {
    const ghayr = at + before.indexOf('غير', verb.index);
    if (original(ghayr, ghayr + 3).includes('ّ') || toNew) said = null;
  }
  if (feature) {
    if (EXCEPT_BEFORE.test(clause) || FEATURE_INSTEAD.test(clause)) return true;
    if (ONLY_BEFORE.test(clause) || FEATURE_KEEP.test(clause) || (said && GAP_CHANGE.test(said.groups.gap || ''))) return false;
    if (FEATURE_REMOVED.test(clause) || FEATURE_LIST.test(clause) || RULED_FILLED.test(clause)) return true;
    const cut = after.search(SHAPE_CLAUSE);
    if (cut >= 0) after = after.slice(0, cut);
  }
  return Boolean(said || ENTRY_LATER.test(after) || ENTRY_NOT_NEEDED.test(after) || (!feature && MADE_STRAIGHT.test(after))
    || SHAPE_LIST_NEGATED.test(clause) || SHAPE_EN_NEGATED.test(clause) || SHAPE_WISH_NEGATED.test(clause));
}
// acs_brief_check.shape_drawn (room shapes stage 4, 2026-12-12): what the server draws of a
// shape row: a curved wall as a semicircular bay ("curve"), an angled one as a cut corner
// ("chamfer"), a bay window as a three-sided bay ("window"); a round room only in part.
// This page's own draft still draws every wall straight and says so (row "shown").
const drawnRe = s => new RegExp('^(?:' + s + ')$', 'u');
const DRAWN_ODD = drawnRe(String.raw`و?(?:ال)?(?:بيضاوي(?:ه|ا)?|حلزوني(?:ه|ا)?)|oval|spiral`);
const DRAWN_BAY = drawnRe(String.raw`و?(?:ال)?بارز(?:ه|ا)?|bay`);
const DRAWN_ARCH = drawnRe(String.raw`و?(?:ال)?مقوس(?:ه|ا)?`);
const DRAWN_WINDOW = drawnRe(String.raw`[وبفل]?(?:ال|ل)?(?:شباك(?:ا)?|شبابيك|نافذه|نوافذ)|windows?`);
const DRAWN_PROJECTION = drawnRe(String.raw`[وبفل]?(?:ال|ل)?بروز(?:ات|ا)?|projections?`);
const DRAWN_CORNER = drawnRe(String.raw`[وبفل]?(?:ال|ل)?(?:زاوي(?:ه|تين|تان)|زوايا(?:ه|ها)?)|corners?`);
const DRAWN_WALL = drawnRe(String.raw`[وبفل]?(?:ال|ل)?(?:واجه(?:ه|ات|ت(?:ه|ها))|جدار(?:ه|ها|ا)?|جدران(?:ه|ها)?|جدر|حائط(?:ا)?|حوائط)`
  + '|facades?|façades?|fronts?|walls?');
const DRAWN_ROOM = drawnRe(String.raw`[وبفل]?(?:ال|ل)?(?:مجلس(?:ا)?|مجالس|صال(?:ه|ات|ون|ونا|ونات)|بهو(?:ا)?|رده(?:ه|ات)|غرف(?:ه|ات|تين|تان)?)`
  + '|majlis|halls?|salons?|lobby|lobbies|foyers?|rooms?|bedrooms?');
const DRAWN_ENTRANCE = drawnRe(String.raw`[وبفل]?(?:ال|ل)?(?:مدخل(?:ا)?|مداخل)|entrances?|entry|entries`);
/** [drawn, part] of a shape row whose noun is ``head`` and shape words ``shapes`` (plain
 *  text), as acs_brief_check.shape_drawn reads them. */
export function shapeDrawn(head, shapes, kind) {
  const words = shapes.filter(w => typeof w === 'string'), any = re => words.some(w => re.test(w));
  if ((kind !== 'curved' && kind !== 'angled') || any(DRAWN_ODD)) return [null, false];
  const curved = kind === 'curved';
  if (DRAWN_WINDOW.test(head)) return [!curved && any(DRAWN_BAY) ? 'window' : null, false];
  if (DRAWN_PROJECTION.test(head)) return [curved ? 'curve' : 'window', false];
  if (DRAWN_CORNER.test(head)) return [curved ? null : 'chamfer', false];
  if (DRAWN_ENTRANCE.test(head)) {
    if (curved && any(DRAWN_ARCH)) return [null, false];      // «مدخل مقوس»: an arch
    return [curved ? 'curve' : 'chamfer', curved];
  }
  if (DRAWN_WALL.test(head)) return [curved ? 'curve' : 'chamfer', false];
  if (DRAWN_ROOM.test(head)) return [curved ? 'curve' : 'chamfer', curved];
  return [null, false];
}
// acs_brief_check.PART_SHOWN: a round room on the server's paths.
export const PART_SHOWN = 'يُرسم بجدار خارجي منحني — الغرفة الدائرية بالكامل غير مدعومة بعد';
/** Rows for the curved or angled shapes the brief states (metric stated_shape), as
 *  acs_brief_check.extract makes them: each in the owner's own words, with what the
 *  server draws of it ("drawn", "part"); this page's draft draws it straight. */
export function statedShapes(brief) {
  const text = String(brief ?? ''), {low, where} = plainMap(text), chars = Array.from(text), out = [];
  const cuts = [...low.matchAll(SHAPE_CLAUSE)];
  const clauseStart = at => { let p = 0; for (const c of cuts) if (c.index + c[0].length <= at) p = c.index + c[0].length; return p; };
  const clauseEnd = at => { const c = cuts.find(c => c.index >= at); return c ? c.index : low.length; };
  const words = (a, b) => [...low.slice(a, b).matchAll(/[^\s/]+/gu)].map(m => [a + m.index, a + m.index + m[0].length, m[0]]);
  const original = (start, end) => end > start ? chars.slice(where[start], where[end - 1] + 1).join('') : '';
  // acs_brief_check._Reader.through_marks: the marks that end the last word («دائريّ») are its own.
  const throughMarks = b => { while (b < chars.length && /[ً-ْٰـ]/u.test(chars[b])) b++; return b; };
  const found = new Map();
  for (const m of low.matchAll(SHAPE_WORD)) {
    const cs = clauseStart(m.index), noun = shapeNounBefore(words(cs, m.index), m[0]);
    if (!noun || (BAY_WORD.test(m[0]) && !WINDOW_NOUN.test(noun[1]))) continue;
    const end = m.index + m[0].length;
    if (!found.has(noun[0])) found.set(noun[0], {start: noun[0], end, shapes: [], head: noun[1], cs, toNew: noun[2]});
    const row = found.get(noun[0]);
    row.end = Math.max(row.end, end); row.shapes.push(m[0]);
  }
  for (const m of low.matchAll(SHAPE_EN)) {
    const cs = clauseStart(m.index), end = m.index + m[0].length;
    const noun = shapeNounAfter(words(end, clauseEnd(end)), m[0] === 'bay');
    if (!noun) continue;
    const key = 'en:' + noun[0];
    if (!found.has(key)) found.set(key, {start: m.index, end: noun[0], shapes: [], head: noun[1], cs, toNew: false});
    const row = found.get(key);
    row.start = Math.min(row.start, m.index); row.shapes.push(m[0]);
  }
  const ruledOut = row => shapeRuledOut(low, original, row);
  const seen = new Set();
  for (const row of [...found.values()].sort((a, b) => a.start - b.start || a.end - b.end)) {
    if (ruledOut(row)) continue;
    const a = where[row.start], b = throughMarks(where[row.end - 1] + 1), evidence = chars.slice(a, b).join('');
    const label = evidence.trim(), key = plainMap(label).low;
    if (!label || seen.has(key) || seen.size >= MAX_SHAPES) continue;
    seen.add(key);
    const kind = SHAPE_KINDS.find(([, p]) => p.test(row.shapes[0]))[0], plot = PLOT_NOUN.test(row.head);
    const [drawn, part] = plot ? [null, false] : shapeDrawn(row.head, row.shapes, kind);
    out.push({id: 'brief-shape' + (out.length ? '-' + (out.length + 1) : ''), metric: SHAPE_METRIC,
      source: 'requested', source_id: 'brief:text', confirmed: true, evidence, source_span: {start: a, end: b},
      expected: kind, label, shown: plot ? PLOT_SHAPE_SHOWN : SHAPE_SHOWN, ...(plot ? {kind: 'plot'} : {}),
      ...(drawn ? {drawn} : {}), ...(drawn && part ? {part: true} : {})});
  }
  return out;
}

// ── an element the owner asks for that ACS does not draw yet (B6, 2026-12-10) ─
// «مجلس بقبة»، «سقف جملون»، «صالة دبل هايت»، «مشربيات»، «سكاي لايت»، «درج على شكل L»: ACS drew
// none of them and said nothing. Each is a row in the owner's own words (stated_unsupported),
// one per element (its first mention still requested), in the order he wrote them, as
// acs_brief_check._features reads them: the same list (acs_brief_check.UNSUPPORTED_WORDS,
// written here by tools/build_unsupported_words.py) over the same plain() text (test_brief_not_done).
export const FEATURE_METRIC = 'stated_unsupported';
// What ACS will not do from the owner's request: a shape drawn straight, an element not drawn.
export const NOT_DONE_METRICS = Object.freeze([SHAPE_METRIC, FEATURE_METRIC]);
const FEATURES = unsupportedWords.map(feature => ({feature,
  // «بقبة»، «والقبة»، «للقبة»: the joining letters before it are not his element's words.
  ar: new RegExp(`(?<!${WORD})[وف]?(?:ب|لل)?(?<w>(?:ال)?(?:${feature.ar}))(?!${WORD})`, 'gu'),
  en: new RegExp(`(?<![\\p{L}\\p{N}_-])(?<w>${feature.en})(?![\\p{L}\\p{N}_-])`, 'gu')}));
/** Rows for the elements the brief asks for that ACS does not draw yet (metric
 *  stated_unsupported), as acs_brief_check.extract makes them. */
// «احذف القبة»، «remove the skylight»: the element named to be taken away is not asked for.
const FEATURE_REMOVED = /(?:^|\s)[وف]?(?:احذف|ازل|الغ|الغي|شيل|remove|delete|drop)\s+(?:(?:لي|لنا|the|a|an)\s+)?$/u;
const FEATURE_INSTEAD = /(?:^|\s)(?:بدل(?:ا)?(?:\s+من)?|بدال|عوضا?\s+عن|باستثناء|instead\s+of|rather\s+than|except)\s+(?:(?:the|a|an)\s+)?$/u;
const FEATURE_LIST = new RegExp(String.raw`(?:^|\s)(?:` + NEGATION + String.raw`|دون|never|avoid|nor|do\s+not|don't|dont)\s+`
  + String.raw`(?:\S+\s+){1,10}(?:او|ولا|or|nor)\s+(?:(?:a|an|the)\s+)?$`, 'u');
const FEATURE_KEEP = /(?:^|\s)(?:do\s+not|don't|dont|never)\s+(?:remove|delete|drop)\s+(?:the\s+)?$/u;
const FEATURE_NEW = new RegExp(String.raw`(?:^|\s)(?:و?(?:لكن|بل|بس|اضف|ضيف)|و` + TAIL_NEW + String.raw`|but|however|instead\s+add)\s+`, 'gu');
const FEATURE_CORRECTION = new RegExp(String.raw`(?:^|\s)(?:و?(?:لكن|بل|بس|ثم)|but|however)\s+(?:` + NEGATION
  + String.raw`|دون)\s+(?:(?:اريد|نريد|a|an|the)\s+)?$`, 'u');
const FEATURE_END = /^\s*(?:$|[،,؛;:\n!؟?().])/u;
export function statedFeatures(brief) {
  const text = String(brief ?? ''), {low, where} = plainMap(text), chars = Array.from(text), first = [];
  const heads = listHeads(low);
  const cuts = [...low.matchAll(SHAPE_CLAUSE), ...low.matchAll(FEATURE_NEW)]
    .map(c => c.index + c[0].length).sort((a, b) => a - b);
  const original = (start, end) => end > start ? chars.slice(where[start], where[end - 1] + 1).join('') : '';
  const throughMarks = b => { while (b < chars.length && /[ً-ْٰـ]/u.test(chars[b])) b++; return b; };
  for (const {feature, ar, en} of FEATURES) {
    const found = [...low.matchAll(ar), ...low.matchAll(en)].sort((a, b) => a.index - b.index);
    let selected, nextCut = 0;
    for (const m of found) {
      const end = m.index + m[0].length, start = end - m.groups.w.length;
      while (nextCut < cuts.length && cuts[nextCut] <= m.index) nextCut++;
      const cs = Math.max(nextCut ? cuts[nextCut - 1] : 0, m.index - 128);
      if (selected) {
        if (!FEATURE_END.test(low.slice(end))) continue;
        if (low.slice(start, end).replace(/^ال/u, '') !== low.slice(selected.start, selected.end).replace(/^ال/u, '')) continue;
        if (!FEATURE_REMOVED.test(low.slice(cs, m.index))
          && !FEATURE_CORRECTION.test(low.slice(Math.max(0, m.index - 48), m.index))) continue;
      }
      if (heads.some(([, a, b]) => a <= m.index && m.index < b)) continue;
      if (shapeRuledOut(low, original, {start: m.index, end, cs, toNew: false, feature: true})) {
        selected = undefined;
        continue;
      }
      if (!selected) {
        const a = where[start], b = throughMarks(where[end - 1] + 1), evidence = chars.slice(a, b).join('');
        if (evidence.trim()) selected = {start, end, a, b, evidence, feature};
      }
    }
    if (selected) first.push(selected);
  }
  return first.sort((x, y) => x.start - y.start).map(({a, b, evidence, feature}, i) => ({
    id: 'brief-unsupported' + (i ? '-' + (i + 1) : ''), metric: FEATURE_METRIC, source: 'requested',
    source_id: 'brief:text', confirmed: true, evidence, source_span: {start: a, end: b}, expected: feature.key,
    label: evidence.trim(), shown: feature.shown}));
}
/** What ACS will not do from the owner's request, in his words: [{label, shown}] once per
 *  element, from requirement rows (acs_brief_check.not_done). ``drawing``: the server
 *  draws the plan (stage 4), so a shape it draws is left out and a round room is listed
 *  with what is drawn of it; this page's own draft draws them straight. */
export function notDone(rows, {drawing = false} = {}) {
  const out = [], seen = new Set();
  for (const r of Array.isArray(rows) ? rows : []) {
    if (!r || !NOT_DONE_METRICS.includes(r.metric)) continue;
    if (drawing && r.metric === SHAPE_METRIC && r.drawn && r.kind !== 'plot' && r.part !== true) continue;
    const label = String(r.label ?? '').trim(), key = plainMap(label).low;
    const shown = drawing && r.metric === SHAPE_METRIC && r.drawn && r.kind !== 'plot' ? PART_SHOWN : String(r.shown ?? '').trim();
    if (label && shown && !seen.has(key) && out.length < 16) { seen.add(key); out.push({label: label.slice(0, 120), shown: shown.slice(0, 160)}); }
  }
  return out;
}

// ── the bedrooms and bathrooms a brief asks for, added up (FV-1) ──────────────
// Phone audit 2026-12-08: «الأرضي: … ودورة مياه للضيوف وغرفة سائق بحمام. الأول: غرفة نوم
// رئيسية بحمامها، وثلاث غرف نوم، وحمامين.» was read as 3 bedrooms (and no bathrooms); the
// owner means 4 bedrooms and 5 bathrooms and WCs. The same reading as
// acs_brief_check._totals, over the same plain() text (test_brief_counts.py holds them
// equal): a numbered group and the bedrooms named beside it («ماستر + ٣ غرف» is 4), staff
// rooms never bedrooms, and every bathroom and WC named (an en-suite, a guest WC, a staff
// room's bath) where an unqualified number of them is said. A minimum («على الأقل»), an
// approximate count, or words that leave the total open give a bound ("min" or "about").
const W = '[\\p{L}\\p{N}_]';
const TB = `(?<![\\p{L}\\p{N}_.])`, TE = `(?!${W})`;
// The words for 1–10 the room sizes read (over plain text, so the «ة» forms never match).
const COUNT_WORD = Object.keys(SIZE_COUNT_WORDS).sort((a, b) => b.length - a.length).join('|');
const TCOUNT = `(?<n>[0-9]{1,3}|${TEEN_COUNT}|${COUNT_WORD})`;
const countOf = v => /^[0-9]+$/.test(v) ? Number(v) : SIZE_COUNT_WORDS[v] ?? teenOf(v);
// Check a saved total against an explicit split, such as «واحدة في الأرضي وثلاث في الأول».
// Never turn an ambiguous split into a new client requirement.
export function splitBedroomTotal(text) {
  const clause=text.match(/غرف النوم\s*(?:بواقع|:|،)?\s*([^،؛.\n]{1,150})/u)?.[1];
  if(!clause)return null;
  const parts=clause.trim().split(/\s+و\s*/u);
  if(parts.length<2)return null;
  const floors=new Set();
  let total=0;
  for(const part of parts){
    const m=part.match(/^(\S+)\s+في\s+(?:الدور\s+)?(الارضي|الاول|الثاني|الثالث|الرابع|الخامس)$/u);
    if(!m||floors.has(m[2]))return null;
    const n=countOf(m[1]);
    if(!Number.isSafeInteger(n)||n<1)return null;
    total+=n;floors.add(m[2]);
  }
  return total;
}
const TNUM = '[0-9]+(?:\\.[0-9]+)?', TBY = '(?:\\s*(?:م(?:تر)?\\s*)?[×xX*]\\s*|\\s+(?:م(?:تر)?\\s+)?في\\s+)';
const re = (s, f = 'u') => new RegExp(s, f);
export const STAFF_WORDS = `سائق|سواق|خادم|(?<!${W})(?:ال|لل)?خدم(?!${W})|(?<![مت])عامل|شغال|حارس|ناطور|مربي|\\b(?:maid|driver|guard|nanny|staff|servant)`;
const STAFF = re(STAFF_WORDS);
const SENTENCE = /(?<![0-9])\.|\.(?![0-9])|[\n؛؟!]/gu;
const TOTAL_SAID = re(`(?:مجموع|اجمالي|الاجمالي|بالمجموع|بالاجمال|total)\\S*(?:\\s+(?:عدد\\s+)?(?:ال)?(?:حمامات|دورات\\s+(?:ال)?مياه))?\\s*[:=]?\\s*(?:عدد\\s+)?$`);
// «و6 دورات مياه بالمجموع»، «والمجموع 4 غرف نوم و5 حمامات»; «الأرضي … و3 غرف نوم، والأول 3 غرف نوم»
// (acs_brief_check._TOTAL_AFTER, _TOTAL_HEADS, _INLINE_FLOOR, _MASTER_AFTER).
const TOTAL_AFTER = re(`^\\s*(?:بالمجموع|بالاجمال|اجمالا|في\\s+المجموع|in\\s+total|total)(?!${W})`);
const TOTAL_HEADS = re(`(?:مجموع|اجمالي|الاجمالي|total)\\S*\\s*[:=]?\\s*(?:[0-9]{1,3}|${COUNT_WORD})\\s+غرف\\s+(?:ال)?نوم\\s*[،,]?\\s*و?\\s*$`);
// A line that heads a section: numbered («4. …», «- …») or opening with a floor
// («الدور الأرضي — …») (acs_brief_check._SECTION_HEAD).
const SECTION_HEAD = re(`(?:^|\\n)[ \\t]*(?<mark>[-*•]|\\d{1,2}\\s*[.)\\-])?[ \\t]*(?:(?:ال)?(?:دور|طابق)\\s+(?:ال)?(?<o>ارضي|اول|ثاني|ثالث|رابع|خامس|علوي)(?!${W}))?`, 'gu');
// The floor whose section ``pos`` is in, up to the next numbered line (acs_brief_check._section_floor).
function sectionFloor(low, pos) {
  for (const m of [...low.slice(0, pos).matchAll(SECTION_HEAD)].reverse()) {
    if (m.groups.o) return m.groups.o;
    if (m.groups.mark) return null;
  }
  return null;
}
const INLINE_FLOOR = re(`(?:^|[.،,:؛\\n]\\s*)و?(?:ال)?(?:(?:دور|طابق)\\s+(?:ال)?)?(?<o>ارضي|اول|ثاني|ثالث|رابع|خامس|علوي)(?!${W})`, 'gu');
const MASTER_AFTER = /^(?:[ \t]+(?:ال)?(?:ماستر|رئيسي\S*|master))?/u;
export const AT_LEAST_BEFORE = re(`(?:علي\\s+(?:ال)?اقل|لا\\s+(?:يقل|تقل)\\s+(?:عن\\s+)?|(?:ك)?(?:ال)?حد\\s+(?:ال)?ادني|at\\s+least|minimum(?:\\s+of)?)\\s*[:=]?\\s*$`);
export const AT_LEAST_AFTER = re(`^\\s*(?:علي\\s+(?:ال)?اقل|كحد\\s+(?:ال)?ادني|(?:ف|او\\s+|و)(?:ما\\s+)?(?:اكثر|فوق)(?!${W})|at\\s+least|or\\s+more|minimum)`);
export const ABOUT_BEFORE = /(?:حوالي|تقريبا|نحو|قرابه|تقارب|approximately|about|around)\s*$/u;
export const ABOUT_AFTER = /^\s*(?:تقريبا|approximately)/u;
const INSIDE_AFTER = re(`(?<!${W})(?:منها|منهم|احداها|احدها|احداهما|احدهما|ضمنها|بينها|بما\\s+في(?:ها|هم|ه)?|شامل\\S*|تشمل|يشمل|including)(?!${W})`
  + `|^[^\\S\\n]*(?:[^\\s:(،,.]+[^\\S\\n]*){0,2}[:(]`);
const INSIDE_BEFORE = re(`(?:من\\s+ضمن|ضمن|من\\s+بين|(?<!${W})من|(?<!${W})احدي|(?<!${W})احد)\\s*$`);
const JOINED = re(`(?:\\+|[،,]|(?<!${W})[وف]|(?<!${W})مع|(?<!${W})زائد|اضافه\\s+(?:الي|ل)|(?<!${W})and)\\s*$`);
const OTHER_QUAL = re(`^\\s*(?:[^\\sو]\\S*\\s+)?(?:ال)?(?:اخر|اخري|اخريات|اخريان|اخريين|اخرتان|اخرتين|اضافي\\S*)(?!${W})`);
// FB-05 (D1-09): «كل شاليه غرفتين نوم»، «لكل فيلا 4 غرف» are one unit's rooms (acs_brief_check._PER_FLAT).
const PER_FLAT = /(?:ل|في\s+)?كل\s+(?:شق|شالي|فيلا|فله|استوديو)|لل(?:شق|شالي)|per\s+(?:unit|flat|chalet|villa)/u;
const FLAT_FLOOR = /(?:(?:في|ل|ب)\s*)?كل\s+(?:دور|طابق)|[بل]الدور|[بل]الطابق|في\s+(?:الدور|الطابق)/gu;
const EACH_ROOM = re(`(?<!${W})(?:ل?كل|جميع)\\s+(?:ال)?غرف|كل\\s+(?:واحده|منها|منهم)`);
const BED_GROUP = re(`${TB}(?<p>[وفب])?${TCOUNT}(?:[ \\t]+|(?<=\\d))غرف(?:ه)?\\s+(?:ال)?نوم${TE}`, 'gu');
const BED_PAIR = re(`${TB}(?<p>[وف])?(?:غرفتا|غرفتي|غرفتان|غرفتين)\\s+(?:ال)?نوم${TE}`, 'gu');
const BED_BARE = re(`${TB}(?<p>[وف])?(?:${TCOUNT}[ \\t]+غرف|(?<two>غرفتين|غرفتان|غرفتا|غرفتي))(?!\\s+(?:ال)?نوم)${TE}`, 'gu');
const BARE_AFTER = re(`^(?:\\s*بحمام\\S*(?:\\s+(?:خاص|ملحق|داخلي)\\S*)?)?(?:\\s*(?:\\+|،|,|و|مع|زائد))*\\s*$`);
const BARE_TAIL = re(`^(?:\\s*$|\\s*[.،,؛:)+]|\\s+و|\\s+ب|\\s+(?:لل|ال)?(?:اولاد|ابناء|بنات|اطفال|ضيوف|عاديه|ثانويه|اخري|اضافيه|نوم)(?!${W}))`);
const BED_ONE = re(`(?<!${W})(?<p>[وب])?(?<w>(?:ال)?غرفه\\s+(?:ال)?نوم(?:\\s+(?:ال)?(?:ماستر|رئيسي\\S*))?`
  + `|(?:ال)?غرفه\\s+(?:ال)?(?:ماستر|رئيسي\\S*)|(?:ال)?جناح\\s+(?:ال)?(?:رئيسي\\S*|ماستر|نوم\\S*)`
  + `|(?:ال)?ماستر(?:\\s+(?:بيد\\s*)?روم)?|master(?:\\s+(?:bed)?room)?)(?!${W})`, 'gu');
const BED_PLURAL = re(`(?<!${W})[وب]?غرف\\s+نوم(?!${W})`, 'gu');
const NOT_A_BEDROOM_BEFORE = /(?:حمام|مياه|ملابس|دولاب|خزانه|تواليت|مغسله|ممر|مدخل|باب)\s+$/u;
const BATH_GROUP = re(`${TB}(?<p>[وفب])?${TCOUNT}(?:[ \\t]+|(?<=\\d))(?:حمامات|دورات\\s+(?:ال)?مياه)${TE}`, 'gu');
const BATH_PAIR = re(`${TB}(?<p>[وفب])?(?:حمامين|حمامان|(?:دورتا|دورتي|دورتين|دورتان)\\s+(?:ال)?مياه)${TE}`, 'gu');
// «المجموع غرفة نوم واحدة»، «المجموع 12 حمامًا ودورة مياه» (acs_brief_check._WHOLE_ALONE).
const WHOLE_ALONE = {bedroom: re(`${TB}غرفه\\s+نوم\\s+واحده${TE}`, 'gu'),
  bathroom: re(`${TB}(?:حمام\\s+واحد|دوره\\s+مياه\\s+واحده|${TCOUNT}\\s+حماما(?:\\s+ودوره\\s+مياه)?)${TE}`, 'gu')};
const BATH_ONE = re(`(?<!${W})(?<p>[وب]|لل)?(?<w>(?:ال)?حمام(?:ها|ه|هم|هما)?|(?:ال)?دوره\\s+(?:ال)?مياه|(?:ال)?تواليت|wc|toilet)(?!${W})`, 'gu');
const BATH_PLURAL = re(`(?<!${W})[وب]?(?:حمامات|دورات\\s+(?:ال)?مياه)(?!${W})`, 'gu');
const NOT_A_BATHROOM_AFTER = /^\s+(?:ال)?(?:سباحه|بخار|مغربي|تركي)/u;
const QUALIFIED_BATH = /مشترك|خاص|ضيوف|ماستر|رئيسي/u;
const QUAL_STOP = new Set(['مع', 'في', 'على', 'من', 'الى', 'منها', 'بحيث', 'لكل', 'كل', 'او', 'ثم', 'حول', 'قرب', 'بجوار']);
const COUNT_LABEL = {bedroom: 'عدد غرف النوم', bathroom: 'عدد الحمامات ودورات المياه',
  visitor_wc: 'عدد دورات مياه الزوار', staff_wc: 'عدد دورات مياه الموظفين'};

// acs_brief_check._wc_counts: an expressly qualified count is not a ceiling on all WCs.
const WC_USER = '(?:لل|ال|ل)?(?:(?<visitor_wc>زوار|ضيوف|عملاء|زبائن)|(?<staff_wc>موظفين|موظفات|عاملين|عاملات|عمال|طاقم))' + TE;
const WC_FOR = re('^[ \\t]+' + WC_USER), WC_SHARED = re('^[ \\t]*(?:و|او|/)[ \\t]*' + WC_USER);
const WC_FOR_ACCESS = String.raw`لذوي[ \t]+(?:ال)?(?:اعاقه|احتياجات[ \t]+(?:ال)?خاصه)`;
const WC_ONE = re(String.raw`^[ \t]*[،,]?[ \t]*(?:احداهما|احداها|احدهما|احدها|من(?:[ \t]+ضمن)?ه(?:ا|ما)[ \t]+واحده?|واحده?[ \t]+منه(?:ا|ما))`
  + String.raw`[ \t]+(?:(?:مهياه?|مهيئه?)(?:[ \t]+` + WC_FOR_ACCESS + String.raw`)?|(?:مخصصه?[ \t]+)?` + WC_FOR_ACCESS + ')' + TE);
const WC_NOT_WANTED = re(String.raw`^[ \t]+(?:غير|مو|مب|مش|ليستا|ليسا)[ \t]+(?:مطلوب|ضروري|لازم)ت?(?:ان|ين)` + TE);
const WC_ACCESS_SHOWN = '، مطلوب تحديد واحدة مهيأة. يلزم فحص سهولة الوصول هندسيًا';

function wcUse(low, end) {
  const user = WC_FOR.exec(low.slice(end));
  if (!user) return null;
  const stop = end + user[0].length;
  if (WC_SHARED.test(low.slice(stop))) return null;
  const access = WC_ONE.exec(low.slice(stop));
  return {family: user.groups.visitor_wc ? 'visitor_wc' : 'staff_wc', stop: stop + (access?.[0].length || 0), access: !!access};
}

function wcExcluded(low, start, stop) {
  const after = low.slice(stop, stop + 30).split(/[،,.;؛!؟?\n]|[ \t]+و(?=[\p{L}\p{N}_])/u, 1)[0];
  return ENTRY_NOT_NEEDED.test(after) || ENTRY_LATER.test(after) || WC_NOT_WANTED.test(after)
    || /(?<![\p{L}\p{N}_])لم[ \t]+(?:اطلب|نطلب)[ \t]+$/u.test(low.slice(Math.max(0, start - 16), start));
}

function wcCounts(r, level, groups) {
  const {low} = r, uses = new Map(), out = [];
  const keep = (start, end, n, {family, stop, access}) => {
    const bound = r.bound(start, stop) || r.bound(start, end);
    if (!uses.has(family)) uses.set(family, []);
    uses.get(family).push({start, end: stop, n, bound, access});
  };
  for (const g of groups) if (g.wc) keep(g.start, g.end, g.n, g.wc);
  if (!uses.size) return out;
  const numbered = new Set(uses.keys());
  for (const m of named(r, level, BATH_ONE, m => !r.notTheBuildings(m.index, m.index + m[0].length, false))) {
    const {start, end} = span(m), use = wcUse(low, end);
    if (use && !numbered.has(use.family) && !definite(m.groups.w) && !wcExcluded(low, start, use.stop)) keep(start, end, 1, use);
  }
  for (const [family, items] of uses) {
    if (new Set(items.map(item => item.n)).size > 1) {
      r.conflicts.push([family, level, items.map(item => [item.start, item.end])]);
      continue;
    }
    const item = items.find(item => item.access) || items[0];
    const shown = item.bound === 'about' ? 'نحو ' + item.n : item.bound === 'min' ? item.n + ' على الأقل' : String(item.n);
    out.push({...item, family, level, shown: shown + (item.access ? WC_ACCESS_SHOWN : '')});
  }
  return out;
}

// ``original(a, b)``: the brief's own text of the plain span [a, b); ``flat``: the text is
// one flat's part already (flatCounts), so «كل شقة» in it does not set its counts aside.
function totalsReader(low, original = () => '', flat = false) {
  const levels = [];
  for (let at = 0; at <= low.length;) {
    const nl = low.indexOf('\n', at), end = nl < 0 ? low.length : nl + 1;
    const header = FLOOR_HEADER.exec(low.slice(at, end));
    levels.push([at, end, header ? HEADER_LEVEL[header[1]] : null]);
    if (nl < 0) break;
    at = end;
  }
  const levelAt = pos => {
    for (const [a, b, level] of levels) if ((a <= pos && pos < b) || (pos === b && b === low.length)) return level;
    return null;
  };
  const negated = start => {
    const from = Math.max(0, start - 18), before = low.slice(from, start), said = kept(low, start) ? null : SIZE_NEGATED.exec(before);
    const verb = said && BARE_GHAYR.exec(before);
    if (!said) return deducted(low, start);
    if (!verb || verb.index !== said.index) return true;
    const at = from + before.indexOf('غير', verb.index);
    return !(original(at, at + 3).includes('\u0651') || MEASURE_WORD.test(verb.groups.what || '')) || deducted(low, start);
  };
  const sentenceOf = pos => {
    let start = 0;
    for (const m of low.slice(0, pos).matchAll(SENTENCE)) start = m.index + m[0].length;
    SENTENCE.lastIndex = pos;
    const end = SENTENCE.exec(low);
    SENTENCE.lastIndex = 0;
    return start + ':' + (end ? end.index : low.length);
  };
  const sentenceEnd = pos => Number(sentenceOf(pos).split(':')[1]);
  const inAFlat = (start, end) => {
    if (flat) return false;
    if (PER_FLAT.test(low.slice(Math.max(0, start - 30), end + 30))) return true;
    const from = Number(sentenceOf(start).split(':')[0]), said = low.slice(from, start);
    const last = [...said.matchAll(new RegExp(PER_FLAT.source, 'gu'))].pop();
    if (!last) return false;
    FLAT_FLOOR.lastIndex = last.index + last[0].length;
    const floor = FLAT_FLOOR.test(said);
    FLAT_FLOOR.lastIndex = 0;
    return !floor;
  };
  const notTheBuildings = (start, end, sized = true) => negated(start) || inAFlat(start, end)
    || (sized && COUNT_SIZE_AFTER.test(low.slice(end, end + 60)));
  const qual = end => {
    const words = (/^(?:[ \t]+[^\s0-9،.؛:()]+){0,3}/u.exec(low.slice(end))[0]).split(/\s+/u).filter(Boolean), out = [];
    for (const word of words) { if (QUAL_STOP.has(word) || word.startsWith('و')) break; out.push(word); }
    return out.join(' ');
  };
  const bound = (start, end) => {
    const before = low.slice(Math.max(0, start - 28), start), after = low.slice(end, end + 24);
    if (AT_LEAST_BEFORE.test(before) || AT_LEAST_AFTER.test(after)) return 'min';
    if (ABOUT_BEFORE.test(before) || ABOUT_AFTER.test(after)) return 'about';
    return null;
  };
  // The floor named at the head of the clause ``pos`` is in («الأرضي …، والأول …»), in its sentence.
  const inlineFloor = pos => {
    const from = Math.max(0, Number(sentenceOf(pos).split(':')[0]) - 1);
    return [...low.slice(from, pos).matchAll(INLINE_FLOOR)].pop()?.groups.o ?? null;
  };
  // A bathroom count said as the whole: «المجموع 6 حمامات»، «و6 دورات مياه بالمجموع»، «والمجموع 4 غرف نوم و5 حمامات».
  const totalSaid = g => TOTAL_SAID.test(low.slice(Math.max(0, g.start - 24), g.start))
    || TOTAL_AFTER.test(low.slice(g.end, g.end + 20)) || TOTAL_HEADS.test(low.slice(Math.max(0, g.start - 48), g.start));
  // The owner's own words end at the form's «نوع المشروع:» line (acs_brief_check._FORM_LINE).
  const form = /^[ \t]*نوع المشروع[ \t]*:/mu.exec(low), ownerEnd = form ? form.index : low.length;
  // conflicts: [family, level, [[start, end]]] of two counts for the same rooms (unclearItems, acs_brief_check).
  return {low, levelAt, negated, sentenceOf, sentenceEnd, notTheBuildings, qual, bound, inlineFloor, totalSaid, ownerEnd, conflicts: []};
}

const span = m => ({start: m.index, end: m.index + m[0].length});
const definite = word => word.startsWith('ال') || word.startsWith('غرفه ال');
const oneOf = m => ({...span(m), definite: definite(m.groups.w), joined: m.groups.p === 'و' || m.groups.p === 'ب', word: m.groups.w});

function bedroomNamed(r, m) {
  const {start, end} = span(m);
  return !(STAFF.test(r.low.slice(end, end + 16).split(/[،,.\n]/u)[0])
    || NOT_A_BEDROOM_BEFORE.test(r.low.slice(Math.max(0, start - 12), start))
    || r.notTheBuildings(start, end, false));
}

function countGroups(r, family) {
  const out = [];
  for (const [pattern, two] of family === 'bedroom' ? [[BED_GROUP, null], [BED_PAIR, 2]] : [[BATH_GROUP, null], [BATH_PAIR, 2]]) {
    for (const m of r.low.matchAll(pattern)) {
      const n = two || countOf(m.groups.n), {start, end} = span(m);
      if (n && !r.notTheBuildings(start, end)) {
        const wc = family === 'bathroom' ? wcUse(r.low, end) : null;
        if (!wc || !wcExcluded(r.low, start, wc.stop)) out.push({start, end, n, joined: m.groups.p === 'و', qual: r.qual(end), wc});
      }
    }
  }
  for (const m of r.low.matchAll(WHOLE_ALONE[family])) {
    const group = {...span(m), n: countOf(m.groups?.n || '1'), joined: false, qual: '', wc: null};
    if (r.totalSaid(group) && !r.notTheBuildings(group.start, group.end)) out.push(group);
  }
  if (family === 'bedroom') {
    const named = [...r.low.matchAll(BED_ONE)].filter(m => bedroomNamed(r, m)).map(span);
    for (const m of r.low.matchAll(BED_BARE)) {
      const n = m.groups.two ? 2 : countOf(m.groups.n), {start, end} = span(m);
      const last = named.filter(o => o.end <= start).pop();
      if (n && last && BARE_AFTER.test(r.low.slice(last.end, start) + (m.groups.p ? 'و' : ''))
          && BARE_TAIL.test(r.low.slice(end, end + 14)) && !r.notTheBuildings(start, end))
        out.push({start, end, n, joined: true, qual: r.qual(end), bare: true});
    }
  }
  return out.sort((a, b) => a.start - b.start);
}

function relation(r, group, one, family) {
  const low = r.low;
  if (r.sentenceOf(one.start) !== r.sentenceOf(group.start)) {
    if (one.definite) return 'inside';
    if (family === 'bathroom') return 'added';
    return one.start > group.start ? 'inside' : 'open';
  }
  if (one.end <= group.start) {
    if (INSIDE_BEFORE.test(low.slice(one.end, group.start))) return 'inside';
    return group.joined || JOINED.test(low.slice(one.end, group.start)) ? 'added' : 'open';
  }
  const gap = low.slice(group.end, one.start);
  if (INSIDE_AFTER.test(gap)) return 'inside';
  if (one.definite) return 'open';
  return one.joined || JOINED.test(gap) ? 'added' : 'open';
}

const named = (r, level, pattern, keep) => [...r.low.matchAll(pattern)]
  .filter(m => m.index < r.ownerEnd && r.levelAt(m.index) === level && keep(m));
const within = (groups, pos) => groups.some(g => g.start <= pos && pos < g.end);

function bedroomTotal(r, level, groups) {
  const low = r.low;
  const more = groups.filter(g => OTHER_QUAL.test(low.slice(g.end, g.end + 30)));
  let counts = groups.filter(g => !more.includes(g));
  const inAll = counts.filter(g => r.totalSaid(g));
  if (new Set(inAll.map(g => g.n)).size === 1 && counts.every(g => inAll.includes(g) || (r.bound(g.start, g.end) && g.n <= inAll[0].n)))
    counts = inAll.slice(0, 1);         // «4 غرف نوم على الأقل … المجموع 5 غرف نوم»: five meet both
  // A bedroom named inside a numbered group, even one set aside as a stated size's
  // («و4 غرف نوم ماستر … كل غرفة 5 × 6 م»: four masters), is one of that group.
  const spans = groups.map(g => [g.start, g.end]).concat([BED_GROUP, BED_PAIR].flatMap(p => [...low.matchAll(p)]
    .map(m => [m.index, m.index + m[0].length + MASTER_AFTER.exec(low.slice(m.index + m[0].length))[0].length])));
  const ones = named(r, level, BED_ONE, m => bedroomNamed(r, m) && !spans.some(([a, b]) => a < m.index + m[0].length && m.index < b)).map(oneOf);
  const floors = counts.map(g => r.inlineFloor(g.start));
  const apart = counts.length > 1 && !floors.includes(null) && new Set(floors).size === counts.length;
  let group, relations;
  if (counts.length) {
    if (!apart && new Set(counts.map(g => g.n)).size > 1) {
      // «4 غرف نوم: الأرضي غرفتين والأول غرفتين» adds up; anything else is asked (acs_brief_check._bedrooms).
      const ns = counts.map(g => g.n).sort((a, b) => a - b), rest = ns.slice(0, -1).reduce((a, b) => a + b, 0);
      // Asked only when one count is said as the whole and the others do not add up to it;
      // counts each in its own floor's section are that floor's (acs_brief_check._bedrooms).
      const sections = counts.map((g, i) => floors[i] ?? sectionFloor(low, g.start));
      const split = !sections.includes(null) && new Set(sections).size === counts.length;
      const whole = counts.some(g => r.totalSaid(g));
      if (whole && !split && ns.at(-1) !== rest && ns.at(-1) !== rest + ones.length) r.conflicts.push(['bedroom', level, counts.map(g => [g.start, g.end])]);
      return null;
    }
    group = counts[0];
    relations = ones.map(one => [one, relation(r, group, one, 'bedroom')]);
  } else if (more.length) {
    group = more[0];
    relations = ones.map(one => [one, one.end <= group.start && !one.definite ? 'added' : 'inside']);
    if (!relations.some(([, how]) => how === 'added')) return null;
  } else return null;
  let total = group.n, start = group.start, end = group.end, open = false;
  const said = r.bound(group.start, group.end);
  for (const g of apart ? counts.slice(1) : []) { total += g.n; start = Math.min(start, g.start); end = Math.max(end, g.end); }
  for (const g of more) if (g !== group) { total += g.n; start = Math.min(start, g.start); end = Math.max(end, g.end); }
  for (const [one, how] of relations) {
    if (how === 'added') { total += 1; start = Math.min(start, one.start); end = Math.max(end, one.end); }
    open ||= how === 'open';
  }
  const plain = !more.length && !apart && !group.bare && !relations.some(([, how]) => how === 'added');
  open ||= named(r, level, BED_PLURAL, m => !within(groups, m.index)
    && !re(`(?:[0-9]|${COUNT_WORD})\\s*$`).test(low.slice(Math.max(0, m.index - 12), m.index))
    && !STAFF.test(low.slice(m.index + m[0].length, m.index + m[0].length + 16))
    && !r.notTheBuildings(m.index, m.index + m[0].length)).length > 0;
  return [total, said || (open ? 'min' : null), start, end, {said: !!said, plain}];
}

function bathroomTotal(r, level, groups) {
  const low = r.low;
  let counts = groups.filter(g => !(g.wc || (QUALIFIED_BATH.test(g.qual) && !WC_FOR.test(low.slice(g.end)))
    || OTHER_QUAL.test(low.slice(g.end, g.end + 30))));
  const partial = !counts.length;
  if (partial) {
    if (groups.length !== 1 || !groups[0].wc) return null;
    counts = groups;
  }
  const saidTotal = counts.filter(g => !partial && r.totalSaid(g));
  if (saidTotal.length) {
    if (new Set(saidTotal.map(g => g.n)).size > 1) {
      r.conflicts.push(['bathroom', level, saidTotal.map(g => [g.start, g.end])]);
      return null;
    }
    const g = saidTotal[0], said = r.bound(g.start, g.end);
    return [g.n, said, g.start, g.end, {said: !!said, plain: true}];
  }
  let open = partial || counts.length > 1;
  const group = counts.reduce((a, b) => (b.n > a.n ? b : a));
  const said = counts.map(g => r.bound(g.start, g.end)).find(Boolean) || null;
  const inside = [];
  for (const g of groups) {
    const tailEnd = r.sentenceEnd(g.start), hit = INSIDE_AFTER.exec(low.slice(g.end, tailEnd));
    if (hit) inside.push([g.end + hit.index, tailEnd]);
  }
  const held = pos => inside.some(([a, b]) => a <= pos && pos < b);
  let total = group.n, start = group.start, end = group.end;
  for (const g of groups)
    if (g !== group && !counts.includes(g) && !held(g.start)) { total += g.n; start = Math.min(start, g.start); end = Math.max(end, g.end); }
  for (const m of named(r, level, BATH_ONE, m => !within(groups, m.index)
      && !NOT_A_BATHROOM_AFTER.test(low.slice(m.index + m[0].length, m.index + m[0].length + 12))
      && !r.notTheBuildings(m.index, m.index + m[0].length, false) && !held(m.index))) {
    if (partial && wcUse(low, m.index + m[0].length)) continue;
    const sentenceStart = Number(r.sentenceOf(m.index).split(':')[0]);
    if (EACH_ROOM.test(low.slice(Math.max(sentenceStart, m.index - 28), m.index))) { open = true; continue; }
    const how = relation(r, group, oneOf(m), 'bathroom');
    if (how === 'added') { total += 1; start = Math.min(start, m.index); end = Math.max(end, m.index + m[0].length); }
    open ||= how === 'open';
  }
  if (partial && total === group.n) return null;
  open ||= named(r, level, BATH_PLURAL, m => !within(groups, m.index) && !held(m.index) && !r.negated(m.index)).length > 0;
  return [total, said || (open ? 'min' : null), start, end, {said: !!said, plain: total === group.n}];
}

// Explicit apartment programmes take precedence over a whole-building
// count. Same section boundaries as acs_brief_check._flat_sections.
function namedFlatSections(low) {
  if(!low.includes('الاماميه')||!low.includes('الخلفيه'))return [];
  const titles=[...low.matchAll(/(?:^|[.؛،:])[ \t]*[-•*]?[ \t]*و?الشقه[ \t]+(الاماميه|الخلفيه)(?![\p{L}\p{N}_])/gmu)];
  if(titles.length!==2||titles[0][1]===titles[1][1])return [];
  const intro=low.slice(0,titles[0].index);
  const units=flatsPerFloor.flatMap(pattern=>[...intro.matchAll(pattern)]);
  if(units.length!==1||!units[0].groups.two||ENTRY_NEGATED.test(intro.slice(Math.max(0,units[0].index-18),units[0].index)))return [];
  const next=/^[ \t]*(?:الدور|الطابق|الادوار|الطوابق|الواجهه|المجموع|الاجمالي)(?![\p{L}\p{N}_])/gmu;
  next.lastIndex=titles[1].index+titles[1][0].length;
  const stop=next.exec(low)?.index??low.length;
  return titles.map((m,i)=>({side:m[1]==='الاماميه'?'front':'rear',start:m.index+m[0].length,end:i?stop:titles[1].index}));
}

function rearFlatExclusion(low,mentions) {
  const rear=namedFlatSections(low).find(s=>s.side==='rear');
  if(!rear)return null;
  const items=mentions.filter(m=>m.key==='majlis'&&m.start>=rear.start&&m.start<rear.end);
  if(items.length!==1||items[0].state!=='unclear')return null;
  const item=items[0];
  const exclusion=/^(?:لا\s+(?:احتاج|اريد)|بدون|بلا)\s+(?:ال)?مجلس(?:\s+ضيوف)?(?:\s+منفصلا?)?(\s+(?:في\s+|ل)هذه\s+الشقه)?$/.exec(low.slice(item.from,item.to));
  return exclusion&&(exclusion[1]||!/[.\n؛]/.test(low.slice(rear.start,item.from)))?item:null;
}

function namedFlatBedrooms(r) {
  const low=r.low.slice(0,r.ownerEnd), sections=namedFlatSections(low);
  if(!sections.length)return [];
  const groups=countGroups(r,'bedroom');
  const named=[...low.matchAll(BED_ONE)].filter(m=>bedroomNamed(r,m)).map(oneOf);
  if([...groups,...named].some(g=>!sections.some(s=>g.start>=s.start&&g.start<s.end)))return [];
  const rows=[];
  for(const {side,start,end} of sections) {
    const here=g=>g.start>=start&&g.start<end, counts=groups.filter(here), names=named.filter(here);
    if(counts.length===1) {
      const [g]=counts;
      if(r.totalSaid(g)||r.bound(g.start,g.end))return [];
      const extra=OTHER_QUAL.exec(low.slice(g.end,g.end+30));
      if(!names.length&&!extra)rows.push({side,start:g.start,end:g.end,n:g.n});
      else {
        if(!names.length||names.at(-1).end>g.start||!extra)return [];
        if(names.length>1&&!(names.length===2&&names[0].word.includes('جناح')
          &&/(?:يحتوي|يشتمل)\s+علي\s*$/.test(low.slice(names[0].end,names[1].start))))return [];
        rows.push({side,start:names[0].start,end:g.end+extra[0].length,n:g.n+1});
      }
    } else if(!counts.length&&names.length===2&&/رئيسي|ماستر/.test(names[0].word)) {
      const second=/^\s+(?:ال)?ثانيه(?![\p{L}\p{N}_])/u.exec(low.slice(names[1].end,end));
      if(!second)return [];
      rows.push({side,start:names[0].start,end:names[1].end+second[0].length,n:2});
    } else return [];
  }
  return rows;
}

/** The bedrooms and bathrooms ``brief`` asks for, one row per floor and kind, as
 *  acs_brief_check._totals reads them (metric stated_room_count; ``at`` is the UTF-16
 *  span in the brief, ``source_span`` in code points). ``said``: the bound is in the
 *  brief's words («على الأقل»، «حوالي»); ``plain``: the count is one numbered group's alone.
 *  ``flat``: ``brief`` is one flat's part (flatSpans), read as that flat's counts. */
export function roomTotals(brief, {flat = false} = {}) {
  return totalsOf(brief, flat).out;
}
// roomTotals' rows and the counts it could not read because the brief gives two (unclearItems).
function totalsOf(brief, flat) {
  const text = String(brief ?? ''), {low, where} = plainMap(text), chars = Array.from(text), out = [], scoped = [];
  const r = totalsReader(low, (a, b) => b > a ? chars.slice(where[a], where[b - 1] + 1).join('') : '', flat);
  for (const [family, read] of [['bedroom', bedroomTotal], ['bathroom', bathroomTotal]]) {
    const flats=family==='bedroom'&&!flat?namedFlatBedrooms(r):[];
    if(flats.length) {
      for(const {side,start,end,n} of flats) {
        const a=where[start],b=where[end-1]+1;
        out.push({metric:'stated_room_count',family,flat_scope:side,expected:n,level:null,
          label:'عدد غرف النوم في الشقة '+(side==='front'?'الأمامية':'الخلفية')+' بكل دور',shown:String(n),
          evidence:chars.slice(a,b).join(''),source_span:{start:a,end:b},said:false,plain:false,
          at:{start:chars.slice(0,a).join('').length,end:chars.slice(0,b).join('').length}});
      }
      continue;
    }
    const byLevel = new Map();
    // In the owner's own words: the form's values are requirement rows of their own (acs_brief_check._totals).
    for (const g of countGroups(r, family)) {
      if (g.start >= r.ownerEnd) continue;
      const level = r.levelAt(g.start);
      byLevel.set(level, [...(byLevel.get(level) || []), g]);
    }
    for (const [level, groups] of byLevel) {
      if (family === 'bathroom' && !flat) scoped.push(...wcCounts(r, level, groups));
      const found = read(r, level, groups);
      if (!found) continue;
      const [n, said, start, end, how] = found;
      if (!(n > 0)) continue;
      const a = where[start], b = where[end - 1] + 1, evidence = chars.slice(a, b).join('');
      if (!evidence.trim()) continue;
      out.push({metric: 'stated_room_count', family, expected: n, ...(said ? {bound: said} : {}), level,
        label: COUNT_LABEL[family], shown: said === 'about' ? 'نحو ' + n : said === 'min' ? n + ' على الأقل' : String(n),
        evidence, source_span: {start: a, end: b}, said: how.said, plain: how.plain,
        at: {start: chars.slice(0, a).join('').length, end: chars.slice(0, b).join('').length}});
    }
  }
  const conflicts = r.conflicts.map(([family, level, spans]) => ({family, level,
    quotes: spans.map(([a, b]) => chars.slice(where[a], where[b - 1] + 1).join('').trim())}));
  return {out, conflicts, scoped};
}

// ── a flat's own counts (A-8) ──────────────────────────────────────────────
// «كل شقة: … ثلاث غرف نوم منها رئيسية … بدورة مياه، دورتا مياه أخريان»: the counts after
// «كل شقة» are the flat's, not the building's. Its bedrooms are read; its bathrooms are
// added up (one, two, a number) as an inference the owner confirms. They fill «غرف النوم
// في الشقة» and «دورات المياه في الشقة»; the chosen option card makes them requirements.
const FLAT_SCOPE = /(?:(?:في|ل)\s*)?كل\s+شق[ةه]|للشق[ةه]|في\s+الشق[ةه]/gu;
const FLOOR_SCOPE = /(?:(?:في|ل|ب)\s*)?كل\s+(?:دور|طابق)|[بل]الدور|[بل]الطابق|في\s+(?:الدور|الطابق)/gu;
const BATHS = new RegExp(`(?<![\\p{L}\\p{N}])(?:و|ب)?(?:(?<n>[0-9]{1,2}|${Object.keys(SIZE_COUNT_WORDS).join('|')})\\s+(?:دورات\\s+(?:ال)?مياه|حمامات)`
  + `|(?<two>دورتا\\s+(?:ال)?مياه|دورتي\\s+(?:ال)?مياه|دورتين\\s+(?:ال)?مياه|دورتان\\s+(?:ال)?مياه|حمامان|حمامين)`
  + `|(?<one>دور[ةه]\\s+(?:ال)?مياه|حمام))(?![\\p{L}\\p{N}])`, 'gu');
// A size as the owner writes it, in any digits («3.5 × 4.0 م صافي»، «٤ في ٥ متر»).
const DIGIT = '[0-9٠-٩۰-۹]+(?:[.,٫][0-9٠-٩۰-۹]+)?';
const SIZE_SAID = new RegExp(`${DIGIT}(?:\\s*(?:م(?:تر)?\\s*)?[×xX*]\\s*|\\s+(?:م(?:تر)?\\s+)?في\\s+)${DIGIT}(?:\\s*م(?:تر)?(?![\\p{L}]))?(?:\\s*صاف(?:ي|ٍ)?(?![\\p{L}]))?`, 'gu');
/** {start, end} of each part of the brief that speaks of one flat: from «كل شقة» to the
 *  end of its sentence, or to a floor scope («في كل دور») before that. */
export function flatSpans(brief) {
  const text = normal(String(brief ?? '')), out = [];
  for (const m of text.matchAll(FLAT_SCOPE)) {
    const rest = text.slice(m.index + m[0].length);
    const stop = rest.search(/(?<![0-9])\.|\.(?![0-9])|[\n؟!؛]/u), floor = rest.search(FLOOR_SCOPE);
    const span = [stop, floor].filter(v => v >= 0);
    out.push({start: m.index, end: m.index + m[0].length + (span.length ? Math.min(...span) : rest.length)});
  }
  return out;
}
/** The flat's own bedroom and bathroom counts the brief states (room_count_per_unit rows). */
export const flatRooms = brief => flatCounts(String(brief ?? ''), flatSpans(brief));
function flatCounts(brief, spans) {
  const text = normal(String(brief ?? '')), out = [];
  const piece = (start, end, metric, role, expected, source) => out.push({id: 'text-' + cp(brief.slice(0, start)) + '-' + metric + '-' + role,
    metric, role, expected, source, source_id: 'brief:text', evidence: brief.slice(start, end),
    source_span: {start: cp(brief.slice(0, start)), end: cp(brief.slice(0, end))}, confirmed: false});
  for (const {start, end} of spans) {
    const part = text.slice(start, end);
    // FV-1: the flat's bedrooms and bathrooms added up as the building's are (roomTotals):
    // «كل شقة: غرفة نوم رئيسية بحمامها وثلاث غرف نوم وحمامين» is 4 bedrooms and 3 bathrooms.
    // A count it leaves open or bounds is not offered; with none read, the words as before.
    // FB-43 (live job 0d5f77ae): «غرفة نوم رئيسية 4.0 × 4.5 م … وغرفتا نوم كل واحدة 3.5 × 4.0 م»
    // states three bedrooms, but a count said with its size is left to the size rows
    // (COUNT_SIZE_AFTER), so the flat's count was never read and the option cards offered
    // two. Read once more with the sizes blanked (same length: spans keep their places).
    let totals = roomTotals(brief.slice(start, end), {flat: true}).filter(t => t.level === null);
    if (!totals.some(t => t.family === 'bedroom')) {
      const unsized = roomTotals(brief.slice(start, end).replace(SIZE_SAID, m => ' '.repeat(m.length)), {flat: true})
        .filter(t => t.level === null && t.family === 'bedroom');
      totals = [...totals, ...unsized];
    }
    const sure = family => totals.find(t => t.family === family && !t.bound);
    const bed = sure('bedroom'), bath = sure('bathroom');
    if (bed && bed.expected <= 8) piece(start + bed.at.start, start + bed.at.end, 'room_count_per_unit', 'bedroom', bed.expected, 'requested');
    if (bath && bath.expected <= 8) piece(start + bath.at.start, start + bath.at.end, 'room_count_per_unit', 'bathroom', bath.expected, 'inferred');
    const beds = totals.some(t => t.family === 'bedroom') ? [] : [...part.matchAll(new RegExp(`(?<![\\p{L}\\p{N}.])(?:و\\s*)?(?:(?<n>[0-9]{1,2})|(?<w>${Object.keys(bedroomWords).join('|')}))\\s+غرف(?:[ةه])?\\s+نوم(?![\\p{L}\\p{N}])`, 'gu'))];
    if (beds.length === 1) {
      const b = beds[0], n = b.groups.n ? Number(b.groups.n) : bedroomWords[b.groups.w];
      if (n >= 1 && n <= 8) piece(start + b.index, start + b.index + b[0].length, 'room_count_per_unit', 'bedroom', n, 'requested');
    }
    let total = 0, first = null, last = null;
    for (const b of totals.some(t => t.family === 'bathroom') ? [] : part.matchAll(BATHS)) {
      total += b.groups.two ? 2 : b.groups.one ? 1 : Number(b.groups.n) || SIZE_COUNT_WORDS[b.groups.n] || 0;
      first ??= b.index; last = b.index + b[0].length;
    }
    if (total >= 1 && total <= 8) piece(start + first, start + last, 'room_count_per_unit', 'bathroom', total, 'inferred');
  }
  return out;
}

// ── everyday rooms, counts and capacity the owner states (G-33, G-04, G-65) ──
// «مشب ومغاسل ومطبخ خارجي ونادي وسينما وركن قهوة ومنور ومظلة سيارات»، «مجلس رجال ومجلس
// نساء»، «مقلطين»، «15 فصلاً»، «170 سريرًا و5 غرف عمليات»، «يتسع 500 مصلٍ»، «تأسيس مصعد»: each
// is a row in the owner's words, read from acs_room_words.json as acs_brief_check reads it
// (_counted, _named_rooms, _capacity; test_audit_saudi_words_counts.py holds them equal).
// A default size is shown as the assumption it is; a capacity is «غير مفحوصة بعد».
const jsWords = p => p.replace(/\\W/g, '[^\\p{L}\\p{N}_]').replace(/\\w/g, '[\\p{L}\\p{N}_]');
const wordsRe = (p, f = 'gu') => new RegExp(jsWords(p), f);
export const WHEN_SHOWN = Object.freeze({reserved: 'محجوز لاحقًا', optional: 'اختياري — إن أمكن'});
export const ASSUMED = 'افتراض — عدّله', NOT_CHECKED = 'غير مفحوصة بعد';
const RESERVED = wordsRe(roomWords.later.reserved, 'u'), OPTIONAL = wordsRe(roomWords.later.optional, 'u');
const POOL_PROVISION = String.raw`(?:تاسيس|(?:حجز|ترك|تخصيص|تجهيز)\s+(?:مكان|مساحه|موقع))\s+`;
const POOL_PREP = new RegExp(String.raw`(?<![\p{L}\p{N}_])[وف]?(?:ب|لل)?(?:ال)?` + POOL_PROVISION + String.raw`(?:لل|ل|ال)?$`, 'u');
export function poolProvisionAt(low, start) {
  return POOL_PREP.test(low.slice(Math.max(0, start - 45), start));
}
const POOL_PREP_NEXT = new RegExp(String.raw`^\s+(?:الان\s+)?مع\s+(?:ال)?` + POOL_PROVISION
  + String.raw`(?:لل|ل|ال)?(?:مسبحا?|حمام\s+(?:ال)?سباحه)(?![\p{L}\p{N}_])`, 'u');
const TAASIS_BEFORE = /تاسيس\s+(?:لل|ل|ال)?$/u;
const COMPOUND_BEFORE = re(`(?:^|\\s)(?:${COUNT_WORD}|[وف]?(?:احد[اي]?|حد[اي]|اثن[اي]|اثنت[اي])|[0-9]+)\\s+(?:و\\s*)?$`);
// The count of a stated size only when the size is said with it, not across another room
// («و3 غرف نوم وصالة عائلية ودرج 4.1 × 3.4 م»; acs_brief_check._SIZED_AFTER).
const COUNT_SIZE_AFTER = re(`^(?:(?!${GAP_JOINS_ROOM})[^0-9\\n.،؛]){0,26}${TNUM}${TBY}${TNUM}`);
const COUNT_OTHER = /^\s*(?:\S+\s+)?(?:ال)?(?:اخر|اخري|اخريان|اخريين|اخرتان|اخرتين|اضافي)/u;
const pair = s => sideText(s[0]) + ' × ' + sideText(s[1]) + ' م';
export const assumedShown = sides => pair(sides) + ' (' + ASSUMED + ')';
// ── what the brief rules out: rows the design must not draw (FB-04) ──────────
// «فيلا دورين، مابي مسبح»، «بدون قبو»، «المصعد ماله داعي»: an element, a room, a majlis or a
// storey of acs_room_words.json the brief rules out is a row (stated_space_absent, expected
// 0) the review blocks a design that draws it on. acs_brief_check.ruled_mentions reads the
// same words the same way over the same plain text; test_negation_parity.mjs holds them equal.
export const ABSENT_METRIC = 'stated_space_absent';
export const ABSENT_SHOWN = 'لا يُرسم — كما في وصفك';
const ABSENT_SPECS = [...roomWords.elements.map(e => [e.key, e.label, e.brief, 'element']),
  ...roomWords.rooms.map(r => [r.key, r.label, r.brief, 'room']), ...roomWords.majlis.map(r => [r.key, r.label, r.brief, 'majlis']),
  // Generic exclusion only. Named exclusions keep their own scope (_BARE_MAJLIS).
  ['majlis', 'المجلس', String.raw`(?<!\w)(?:[وبل]?(?:ال)?مجلسا?|majlis)(?!\w)(?!\s+(?:لل|ال)?(?:رجال|نساء|حريم|سيدات)(?!\w))`, 'majlis'],
  ...roomWords.storeys.map(r => [r.key, r.label, r.brief, 'storey'])].map(([key, label, brief, kind]) =>
  ({key, label, kind, words: wordsRe(brief), whole: new RegExp('^(?:' + jsWords(brief) + ')$', 'u')}));
const ABSENT_KIND = Object.fromEntries(ABSENT_SPECS.map(s => [s.key, s.kind]));
const NOT_W = '[^\\p{L}\\p{N}_]', IS_W = /[\p{L}\p{N}_]/u;
const WORD_PREFIX = /^(?:[وبف]?لل|[وبلف]?(?:ال)?)$/u;
const INSTEAD = new RegExp(String.raw`(?:^|\s)(?:بدل|بدلا\s+(?:من|عن)|عوضا\s+عن|عوض\s+عن)[^\S\n]+(?:` + IN_CLAUSE + String.raw`){0,1}$`, 'u');
const RULED_BEFORE = new RegExp(String.raw`(?:^|\s)(?<neg>` + NEGATION + String.raw`|دون)[^\S\n]+(?<gap>(?!` + GAP_ENDS + ')' + IN_CLAUSE + String.raw`){0,1}$`, 'ud');
const RULED_FILLED = new RegExp(`(?:^|${NOT_W})(?<neg>` + NEGATION + String.raw`)(?:[^\S\n]+(?:يوجد|توجد|يكون|تكون|نريد|اريد|نحتاج`
  + String.raw`|احتاج|يلزم|فيه|فيها|بها|به|له|لها|هناك|اي|any|a|an))+[^\S\n]+$`, 'ud');
// «مسبح؟ لا»: the item asked about, and the answer no (acs_brief_check._RULED_AFTER).
const RULED_AFTER = new RegExp(`^(?:[^\\S\\n]*[؟?])?[^\\p{L}\\p{N}_.،,؛;!؟?\\n]{0,3}(?:` + IN_CLAUSE + '){0,1}' + NOT_NEEDED + `(?!${W})`, 'u');
const BARE_NOT = new RegExp(String.raw`(?:^|\s)غير[^\S\n]+(?:` + IN_CLAUSE + String.raw`){0,1}$`, 'u');
// Same restricted list of excluded alternatives as acs_brief_check._SITE_ALTERNATIVES.
const SITE_ALTERNATIVES = /(?:^|[\s،,؛;.؟!])(?<neg>[وف]?(?:لا[ ]+(?:تضف|تضيف|تضع|اريد|احتاج)|ما[ ]*(?:ابي|ابغي|نبي|نبغي)|بدون|بلا))(?<list>(?:[ ]+(?:ال)?(?:حديقه|حدائق|مواقف(?: سيارات)?|موقف|كراج|سكن|جلسات(?: خارجيه)?|فناء|حوش|سطح|غرفه نوم|مطبخ|مظله|شرفه|حوض|مسبح|مصعد|قبو|ملحق)ا?[ ]+او){1,8})[ ]+$/du;
const LISTED_OR = /^[^\S\n]+(?:او|or|nor)[^\S\n]+$/u;
// «بدون تغيير المسبح»، «لا تشيل المصعد»: the word a ruling-out word reaches past is a change
// to the item, so the item is kept (acs_brief_check._GAP_CHANGE).
const GAP_CHANGE = new RegExp(String.raw`^(?:(?:ال)?(?:تغيير|تعديل|نقل|تحريك|حذف|ازاله|الغاء|مساس|تكبير|تصغير|توسيع|تقليل|تحويل|لمس)`
  + String.raw`|تشيل|تشيلون|تحذف|تحذفون|تلغي|تلغون|تزيل|تزيلون|تغير|تغيرون|تنقل|تنقلون|تعدل|تعدلون|تحرك`
  + String.raw`|تحركون|تمس|تقلل|تصغر|تكبر)[^\S\n]+$`, 'u');
const SIZED_NEXT = new RegExp(String.raw`^[^\S\n]*(?:[^\s0-9.،,؛;:!؟?×*]+[^\S\n]+){0,2}` + TNUM + TBY + TNUM, 'u');
const ANNEX_ATTACHED = /(?:حمام|مياه|مطبخ|غرفه)\s+$/u;        // «حمام ملحق»: attached, not an annex
const ANNEX_GROUND = /^\s+(?:ال)?(?:ارضي|ارضيه|خارجي|خارجيه)(?![\p{L}\p{N}_])/u;   // «ملاحق أرضية»: no storey (G-19)
/** ``at`` moved back to the start of its word, so a window never begins inside one. */
const wordStart = (low, at) => { while (at > 0 && !/\s/u.test(low[at - 1])) at--; return at; };
/** The start of «و/ب/ل/ال» before the word at ``start`` («والمصعد»، «للمصلى»), else ``start``. */
const prefixStart = (low, start) => {
  for (let p = Math.max(0, start - 4); p <= start; p++)
    if ((p === 0 || !IS_W.test(low[p - 1])) && WORD_PREFIX.test(low.slice(p, start))) return p;
  return start;
};
// FB-04 round 2 (GM 2026-12-15): the words a ruling-out word is said with may keep the item
// (acs_brief_check.ONLY_ASKED, EXCEPT, BE_NOT, BE_THERE: the same text).
// «ما أبي غير مسبح صغير» asks for it, and only it; «نبي كل شي إلا المسبح» rules it out; «لا يكون
// المسبح قريب من المجلس» asks for it where it goes, while «ما يكون فيه مسبح» and «ما يكون مسبح»
// said alone rule it out, as «ما يكون بالفيلا قبو» does (the whole building before the item).
export const ONLY_ASKED = String.raw`(?:غير|الا|سوي|سوى)`;
export const EXCEPT = String.raw`(?:كل|اي)[^\S\n]+(?:شي|شيء|شيئ|حاجه)[^\S\n]+(?:(?:في)?ما[^\S\n]*عدا|عدا|الا|غير|سوي|باستثناء)`;
export const BE_NOT = String.raw`[وف]?(?:لا|ما)[^\S\n]*(?:يكون|تكون|يصير|تصير)`;
const WHOLE_PLACE = String.raw`(?:ال)?(?:فيلا|بيت|منزل|مبني|عماره|بنايه|تصميم|مشروع|مخطط|ارض|دار|قصر|سكن)`;
export const BE_THERE = String.raw`(?:فيه|فيها|به|بها|هناك|عندنا|عندي|لنا|لي|(?:ب|(?:في|داخل)[^\S\n]+)` + WHOLE_PLACE + ')';
// FB-04 round 4 (F1): a move (acs_brief_check._MOVED: the same text).
const MOVED = new RegExp(String.raw`^(?:(?:[^\S\n]+من[^\S\n]+[^\n.؛;!؟?،,]{1,30}?)?[^\S\n]+و?(?:حط|حطه|حطها|حطوه|حطوها|انقله|انقلها`
  + String.raw`|انقلوه|خله|خلها|خلوه|اجعله|اجعلها|ضعه|ضعها|وده|ودها|رجعه|رجعها|سوه|سوها)(?![\p{L}\p{N}_])`
  + String.raw`|[^\S\n]+من[^\S\n]+[^\n.؛;!؟?،,]{1,30}?[^\S\n]+الي(?![\p{L}\p{N}_]))`, 'u');
const ONLY_BEFORE = new RegExp(String.raw`(?:^|\s)(?:` + NEGATION + String.raw`)[^\S\n]+(?:` + IN_CLAUSE + String.raw`){0,2}` + ONLY_ASKED
  + String.raw`[^\S\n]+$`, 'u');
const EXCEPT_BEFORE = new RegExp(String.raw`(?:^|\s)(?<neg>` + EXCEPT + String.raw`)[^\S\n]+$`, 'ud');
const BE_BEFORE = new RegExp(String.raw`(?:^|\s)(?<neg>` + BE_NOT + String.raw`)(?<there>[^\S\n]+` + BE_THERE + String.raw`)?[^\S\n]+$`, 'ud');
const DEFINITE = new RegExp(String.raw`(?:^|[^\S\n])[وف]?(?:لل|[بلك]?ال)` + W, 'u');
// FB-04 round 5 (GM 2026-12-15, decision 2): an item a ruling-out word is said with, then more words of its
// clause after it, in either word order, is asked about («بدون مسبح خاص»، «المسبح ما نبيه إلا صغير»); only
// TAIL_OK's after it (a closed list) leave it ruled out; the clause ends at a mark, at the next item, or at
// words that begin another (acs_brief_check.TAIL_OK, TAIL_NEW, _tail: the same words).
export const TAIL_OK = String.raw`(?:ابدا|ابد|نهائيا|اصلا|علي الاطلاق|حاليا|في الوقت الحالي|في هذه المرحله|بالمره|تماما|خالص`
  + String.raw`|(?:في |ب)ال(?:تصميم|مشروع|بيت|فيلا|مبني)|تحت ال(?:فيلا|بيت)|من ال(?:تصميم|مخطط|مشروع|رسم|نسخه|ملف)`
  + String.raw`|من (?:ملفي|ملفنا|مخططي|مخططنا)`
  + String.raw`|لو سمحت|لو سمحتم|اذا سمحت|من فضلك|من فضلكم|الله يعافيك|رجاء|الرجاء)`;
const TAIL_OK_ALL = new RegExp('^' + TAIL_OK + '(?: ' + TAIL_OK + ')*$', 'u');
const TAIL_STOP = /[.،,؛;:!؟?\n]/u, TAIL_WORD = /[^\s.،,؛;:!؟?]+/gu;
const TAIL_MARKS = /^[«»"'()[\]{}<>*•…\-–—]+|[«»"'()[\]{}<>*•…\-–—]+$/gu;
const NOT_NAME = new Set(['الا', 'الي', 'اللي', 'الذي', 'التي', 'الذين']);
// acs_brief_check._name_rest: the words of an item's own label after its first («منزليه» of
// «سينما منزلية») finish its name when said after it.
const NAME_REST = new Map();
const nameRest = key => {
  if (!NAME_REST.has(key)) {
    const label = ABSENT_SPECS.find(s => s.key === key)?.label || '';
    NAME_REST.set(key, new Set(plainMap(label).low.split(' ').slice(1).map(w => w.replace(/^ال/u, ''))));
  }
  return NAME_REST.get(key);
};
// FB-04 round 6 (GM 2026-12-15, decision 9): only the end of its clause, TAIL_OK's words, a reason (cut off:
// REASON), another item after «و/ولا/أو», or words that ask for another item («ومع مسبح»، «مع مسبح ٤ × ٨»)
// leave the item ruled out; any other word after «و» («وسط البيت»), «مع» straight after it and no item
// after «مع», «بدون/من غير» or another ruling-out word and no item after them, and words of place or size
// ask about it. Decision 14: a room said with «ال» right after an item said with «ال» begins a new item
// (acs_brief_check.REASON, _ROOM_NEXT, _tail: the same words).
export const REASON = String.raw`(?:و?(?:لان|لانه|لانها|لانهم|لاننا|لاني|عشان|عشانه|عشانها|علشان|بسبب|كون|كونه|كونها|حيث))`;
const REASON_AT = new RegExp(REASON + `(?!${W})`, 'uy');
export const ROOM_NEXT = 'ال(?:غرف|مجلس|مجالس|صال|مطبخ|مقلط|جناح|ماستر|مكتب|مستودع|مخزن|حمام|ممر|ديوانيه|استقبال)';
const ROOM_NEXT_WORD = new RegExp('^' + ROOM_NEXT + `${W}*$`, 'u'), ROOM_NEXT_AT = new RegExp('^' + ROOM_NEXT, 'u');
// A room or a space of the program: after «و» or «أو» it begins an item of its own («بدون قبو ومجلس 6 × 5»)
// (acs_brief_check._ROOM_WORD).
export const ROOM_WORD = '(?:ال)?(?:غرف|مجلس|مجالس|صال|مطبخ|مطابخ|مقلط|جناح|ماستر|مكتب|مستودع|مخزن|حمام|دوره|دورات|درج'
  + '|ممر|غسيل|حديق|حدائق|حوش|فناء|موقف|مواقف|كراج|جراج|مدخل|بهو|ديوانيه|استقبال|سفره|معيشه|شرفه|بلكون|تراس|سطح|ملعب|مصلي|ملحق (?:ال)?خارجي)';
const ROOM_WORD_AT = new RegExp('^' + ROOM_WORD, 'u');
const TAIL_RULING = new RegExp('(?:' + NEGATION + '|' + BE_NOT + `)(?!${W})`, 'uy');
const TAIL_WANT = new RegExp('و?' + TAIL_NEW + `(?!${W})`, 'uy');
const at_ = (re, low, at) => { re.lastIndex = at; return re.test(low); };
/** [state, to, nextAt] of the words of its clause after an item ruled out at ``end`` (acs_brief_check._tail). */
function tail(low, end, definite = false, key = null) {
  if (key === 'pool' && POOL_PREP_NEXT.test(low.slice(end))) return ['ruled', end, null];
  const rest = low.slice(end), stop = TAIL_STOP.exec(rest), limit = end + (stop ? stop.index : rest.length);
  const starts = itemStarts(low).filter(s => end < s && s < limit), words = [];
  const name = w => w.startsWith('لل') || (definite && w.startsWith('ال') && !NOT_NAME.has(w)) || nameRest(key).has(w.replace(/^ال/u, ''));
  let to = end, nextAt = null;
  for (const m of low.slice(end, limit).matchAll(TAIL_WORD)) {
    const at = end + m.index, past = at + m[0].length, word = m[0].replace(TAIL_MARKS, '');
    if (at === end || !word) continue;                // the item's own word goes on («مسبحين»), or a mark
    const straight = !words.length || (words.length === 1 && name(words[0]));
    const later = starts.some(s => s >= past), rightAfter = starts.some(s => s >= past && !low.slice(past, s).trim());
    const roomAfter = ROOM_WORD_AT.test(low.slice(past, limit).replace(/^[^\S\n]*/u, ''));
    if (at_(REASON_AT, low, at)) break;              // «لأنه مكلف»: the reason is cut off
    if (starts.some(s => at <= s && s < past)) { nextAt = word.startsWith('و') ? at : null; break; }
    if (straight && definite && ROOM_NEXT_WORD.test(word)) break;      // «بدون القبو المجلس 6 × 5 م»
    if (word.length > 1 && word.startsWith('و') && ROOM_WORD_AT.test(low.slice(at + 1, past))) { nextAt = at; break; }      // «بدون قبو ومجلس 6 × 5»
    if (['و', 'او', 'or', 'nor', 'ولا'].includes(word)) {
      if (rightAfter || roomAfter || (word === 'ولا' && later)) { nextAt = word === 'و' ? at : null; break; }
    } else if (word === 'مع' && straight) {
      if (rightAfter) break;                          // «بدون قبو مع مسبح ٤ × ٨»
    } else if (['لكن', 'ولكن', 'بس', 'وبس'].includes(word)) {
      if (later) break;
    } else if (at_(TAIL_RULING, low, at)) {
      if (later || (word === 'وبدون' && roomAfter)) break;                  // «بدون قبو بدون ملحق»، «بدون ميزانين وبدون مخزن»
    } else if (at_(TAIL_WANT, low, at)) break;        // «ومع مسبح»، «ونبي مشب»
    words.push(word);
    to = past;
  }
  if (words.length && name(words[0])) words.shift();
  return [words.length && !TAIL_OK_ALL.test(words.join(' ')) ? 'unclear' : 'ruled', to, nextAt];
}
// «لا يكون بالمسبح سلم»، «بدون سلم للمسبح»، «ما نبي للمسبح سور»: the item said with «بـ/لـ» is where
// or whose the thing ruled out is, and is asked for; «ما ودي ببدروم»، «ما نحتاج لمسبح» rule it out
// (acs_brief_check._of_another).
const FILLER = String.raw`ابد|ابدا|اصلا|نهائيا|بتاتا|خالص|حتي|حاليا|مره|اي`;
const GAP_OBJECT = new RegExp(String.raw`^(?:` + FILLER + String.raw`|ا?بي|نبي|ا?بغي|ا?بغا|نبغي|نبغا|نريد|اريد|نحتاج|احتاج|يحتاج|تحتاج`
  + String.raw`|ودي|ودنا|بدي|بدنا|يلزم|يلزمنا|حاجه|داعي|لزوم|ضروره)[^\S\n]+$`, 'u');
const OF_NEXT = new RegExp(String.raw`^[^\S\n]+(?!ال|و)(?!(?:` + FILLER + String.raw`|لا|ما|مو|مب|مش|غير|ليس|ليست|ممنوع|ممنوعه)`
  + String.raw`(?![^\s.،,؛;:!؟?]))[^\s0-9.،,؛;:!؟?]+`, 'u');
const ofAnother = (low, start, end, whole, be, said) => {
  const at = start + (low[start] === 'و' || low[start] === 'ف' ? 1 : 0);
  if (at >= end || (low[at] !== 'ب' && low[at] !== 'ل')) return false;
  const rest = low.slice(at + 1, end);
  if (!['', 'ال', 'ل'].some(cut => rest.startsWith(cut) && whole.test(rest.slice(cut.length)))) return false;
  if (be) return true;
  const gap = said ? said.groups.gap : undefined;
  if (gap && !GAP_OBJECT.test(gap)) return true;
  const definite = rest.startsWith('ال') || (low[at] === 'ل' && rest.startsWith('ل'));
  return definite && OF_NEXT.test(low.slice(end));
};
// «بدون قبو ومسبح»: an item said after «و» with no size is left unread (D1-80); the owner is asked
// about it (unclear) when it is one of these, never an ordinary room (acs_brief_check.UNCLEAR_KEYS).
const UNCLEAR_KEYS = new Set(roomWords.ask_when_unclear);
// FB-04 round 4 (F2): «بدون: مسبح، مصعد»، «ما نبي:» and a line for each rule out every item of the
// list. Round 5 (decision 1): lines with no mark after it are items too, to a blank line, a heading or
// the end; the list ends at the first item that asks for something («بدون: قبو، ومع مسبح ومصعد»)
// (acs_brief_check._list_heads, LIST_POSITIVE).
const LIST_HEAD = new RegExp(`(?:^|${NOT_W})(?<neg>` + NEGATION + String.raw`)[^\S\n]*:[^\S\n]*`, 'gud');
const BULLET = /^[^\S\n]*(?:[-–—•*·▪]|[0-9]{1,2}[.)\-])/u, LIST_STOP = /[.؛;!؟?]/u;
export const LIST_POSITIVE = String.raw`(?:مع|نبي|نبغي|نبغا|ابي|ابغي|ابغا|نريد|اريد|(?:ال)?مطلوب|(?:ال)?مطلوبه|بداله|بدالها|بدلها|لكن`
  + String.raw`|بس[^\S\n]+نبي)`;
const LIST_POSITIVE_AT = new RegExp(`(?<!${W})(?<!ما )(?<!لا )(?<!مو )(?<!مب )(?<!مش )(?<!غير )(?<!ليس )و?` + LIST_POSITIVE
  + `(?!${W})`, 'gu');
const LIST_CUT = /[،,;؛\n]/gu, AND_WORD = /(?<!\S)و\S/gu;
// Round 6: a word that asks for what follows it («مع مشب»، «نبي مشب»، «المطلوب: مسبح») (acs_brief_check._LIST_AFTER).
const LIST_AFTER = /^(?:و?(?:مع|نبي|نبغي|نبغا|ابي|ابغي|ابغا|نريد|اريد|لكن|بس|المطلوب|المطلوبه)(?![\p{L}\p{N}_])|و?مطلوب(?:ه)?[^\S\n]*:)/u;
// FB-04 round 6 (decision 8): a line, or a part of a list said on one line, that holds «:» with words after
// it, or starts with a word of wanting or a storey, is a heading that ends the list above it; a storey named
// by its order alone stays an item of it (acs_brief_check._LIST_HEADING, _heading).
const LIST_HEADING = /^[^\S\n]*(?:و?(?:ال)?(?:مطلوب|مطلوبه|نبي|نبغي|نبغا|ابي|ابغي|ابغا|نريد|اريد|نحتاج|احتاج|ودنا|ودي|بدنا|بدي|دور|طابق|ارضي|اول|ثاني|ثالث|رابع|خامس|علوي|سطح))(?![\p{L}\p{N}_])/u;
function heading(line) {
  const text = line.trim(), colon = text.indexOf(':');
  if (colon >= 0 && colon < text.length - 1 && text.slice(colon + 1).trim()) return true;
  if (!LIST_HEADING.test(text)) return false;
  const storey = new RegExp(CAP_STOREY.source, 'u').exec(text);
  if (!storey || storey.index !== 0) return true;
  const rest = text.slice(storey[0].length).trim();
  return !(!rest || TAIL_OK_ALL.test(rest));
}
/** Where the items of a list in low.slice(a, b) end (acs_brief_check._list_end). */
function listEnd(low, a, b) {
  LIST_POSITIVE_AT.lastIndex = a;
  const m = LIST_POSITIVE_AT.exec(low);
  if (!m || m.index + m[0].length > b) return b;
  let cut = a;
  for (const c of low.slice(a, m.index).matchAll(LIST_CUT)) cut = a + c.index + 1;
  // A word that asks for what follows it, after an item of its own part, ends the list there (acs_brief_check._list_end).
  const part = low.slice(cut, m.index), bullet = BULLET.exec(part);
  if (LIST_AFTER.test(low.slice(m.index)) && part.slice(bullet ? bullet[0].length : 0).replace(/^[ \tو]+|[ \tو]+$/gu, '')) return m.index;
  let joined = null;
  AND_WORD.lastIndex = cut;
  for (let w; (w = AND_WORD.exec(low)) && w.index + w[0].length <= m.index;) joined = w.index;
  return joined ?? cut;
}
/** [[from, start, end]] of each list a ruling-out word heads in ``low``. */
function listHeads(low) {
  const out = [];
  for (const m of low.matchAll(LIST_HEAD)) {
    const neg = m.indices.groups.neg[0], at = m.index + m[0].length;
    let lineEnd = low.indexOf('\n', at);
    if (lineEnd < 0) lineEnd = low.length;
    const rest = low.slice(at, lineEnd);
    if (rest.trim()) {
      const stop = LIST_STOP.exec(rest);
      let to = at + (stop ? stop.index : rest.length);
      const cuts = [...low.slice(at, to).matchAll(LIST_CUT)].map(c => at + c.index);
      for (let i = 0; i < cuts.length; i++)
        if (heading(low.slice(cuts[i] + 1, i + 1 < cuts.length ? cuts[i + 1] : to))) { to = cuts[i]; break; }      // decision 8
      out.push([neg, at, listEnd(low, at, to)]);
      continue;
    }
    let to = lineEnd, marked = null;
    while (to < low.length) {
      let next = low.indexOf('\n', to + 1);
      if (next < 0) next = low.length;
      const line = low.slice(to + 1, next);
      if (marked === null) marked = BULLET.test(line);
      const bullet = BULLET.exec(line);
      if (marked ? !bullet : (!line.trim() || line.trimEnd().endsWith(':'))) break;
      if (heading(bullet ? line.slice(bullet[0].length) : line)) break;      // «المطلوب: مسبح ومصعد» (decision 8)
      to = next;
    }
    if (to > lineEnd) out.push([neg, lineEnd, listEnd(low, lineEnd, to)]);
  }
  return out;
}
const MENTIONS = new Map(), FOUND = new Map();
/** [{key, start, end, whole}] of each word of the absent specs in ``low``, in order of place (acs_brief_check._found). */
function foundItems(low) {
  if (FOUND.has(low)) return FOUND.get(low);
  const found = [];
  for (const spec of ABSENT_SPECS) for (const m of low.matchAll(spec.words)) {
    const start = prefixStart(low, m.index), end = m.index + m[0].length, word = m[0];
    if (spec.key === 'majlis') {
      const before = low.slice(wordStart(low, Math.max(0, start - 40)), start), direct = RULED_BEFORE.exec(before);
      if (!(direct && !direct.groups.gap || RULED_FILLED.test(before)
        || /(?:^|\s)(?:اضف|ضف|مع|ابي|ابغي|اريد)\s+$/u.test(before))) continue;
    }
    if (spec.kind === 'storey' && (word.endsWith('ملحق') || word.endsWith('ملاحق')) && (ANNEX_GROUND.test(low.slice(end))
      || ((word === 'ملحق' || word === 'الملحق') && ANNEX_ATTACHED.test(low.slice(Math.max(0, m.index - 12), m.index))))) continue;
    found.push({key: spec.key, start, end, whole: spec.whole});
  }
  found.sort((a, b) => a.start - b.start || b.end - a.end);
  if (FOUND.size > 256) FOUND.clear();
  FOUND.set(low, found);
  return found;
}
/** Where each item ruledMentions reads, and each storey named by its order, begins in ``low``. */
const itemStarts = low => [...new Set([...foundItems(low).map(f => f.start), ...Array.from(low.matchAll(CAP_STOREY), m => m.index)])]
  .sort((a, b) => a - b);
/** Every word of the absent specs in plain ``low`` (plainMap().low), in order of place:
 *  {key, start, end, state, from, to, kept}; ``state`` is 'ruled', 'neutral', 'unclear' (the owner is
 *  asked: «بدون قبو ومسبح»، «بدون مسبح خاص») or 'asked', and the owner's words that rule a ruled one
 *  out, or leave an unclear one so, are low.slice(from, to); ``kept``: asked though a ruling-out word is
 *  before it («ما أبي غير مسبح») (acs_brief_check.ruled_mentions). */
export function ruledMentions(low) {
  if (MENTIONS.has(low)) return MENTIONS.get(low);
  const found = foundItems(low), out = [], heads = listHeads(low);
  let last = null, lastJoined = false, lastNext = null, lastTo = 0;
  for (const {key, start, end, whole} of found) {
    const window = wordStart(low, Math.max(0, start - 18)), said = RULED_BEFORE.exec(low.slice(window, start));
    const wide = wordStart(low, Math.max(0, start - 40)), before = low.slice(wide, start);
    // «و» right after the item before it, or after the words of its clause, begins an item of its own.
    const nextTo = last !== null && low.startsWith('و', start) && (!low.slice(last.end, start).trim() || lastNext === start);
    // «بدون قبو ومشب 4 × 5» (D1-80), «بدون قبو وملحق علوي»: joined, asked for with a size, else unread;
    // FB-04 round 4 (F3) each item after the first; round 5 after one asked about too.
    const joined = low.startsWith('و', start) && (Boolean(said && said.groups.gap)
      || (nextTo && (last.state === 'ruled' || last.state === 'unclear' || lastJoined)));
    let state = 'asked', from = start, to = end, kept = false, nextAt = null, upto = end, t;
    const definite = DEFINITE.test(low.slice(start, end));
    const exc = EXCEPT_BEFORE.exec(before), be = joined ? null : BE_BEFORE.exec(before);
    const filled = joined ? null : RULED_FILLED.exec(before);
    const head = heads.find(h => h[1] <= start && start < h[2]);
    if (key === 'pool' && poolProvisionAt(low, start)) state = 'neutral';
    else if (head) {
      if (!SIZED_NEXT.test(low.slice(end))) {      // «بدون: مسبح، مصعد»
        [state, upto, nextAt] = tail(low, end, definite, key);
        from = head[0]; to = state === 'ruled' ? end : upto;
      }
    }
    else if (exc) { state = 'ruled'; from = wide + exc.indices.groups.neg[0]; }       // «كل شي إلا المسبح»
    else if (ONLY_BEFORE.test(before) || (nextTo && last.kept)) kept = true;      // «ما أبي غير مسبح»
    else if ((!joined && deducted(low, start)) || INSTEAD.test(low.slice(wordStart(low, Math.max(0, start - 30)), start))
      || (said && said.groups.gap && GAP_CHANGE.test(said.groups.gap))) state = 'neutral';      // «بدون تغيير المسبح»
    else if ((said || filled) && MOVED.test(low.slice(end))) kept = true;      // «شيل المسبح … وحطه ورا البيت»
    else if ((be || (said && !joined) || filled) && ofAnother(low, start, end, whole, be, joined ? null : said))
      kept = true;      // «لا يكون بالمسبح سلم»، «بدون سلم للمسبح»
    else if (be || (said && !joined) || filled) {
      const neg = be ? wide + be.indices.groups.neg[0] : said && !joined ? window + said.indices.groups.neg[0]
        : wide + filled.indices.groups.neg[0];
      [t, upto, nextAt] = tail(low, end, definite, key);
      if (t === 'ruled') { state = 'ruled'; from = neg; }                 // «ما يكون فيه مسبح»، «بدون مسبح أبدًا»
      else if (be && !be.groups.there && definite) kept = true;          // «لا يكون المسبح قريب من المجلس»
      else { state = 'unclear'; from = neg; to = upto; }                  // «بدون مسبح خاص»
    }
    else {
      const after = RULED_AFTER.exec(low.slice(end));
      if (after) {
        [t, upto, nextAt] = tail(low, end + after[0].length, definite, key);
        state = t; to = t === 'ruled' ? end + after[0].length : upto;     // «المسبح ما نبيه إلا صغير»
      }
      else if (joined) {
        if (SIZED_NEXT.test(low.slice(end))) state = 'asked';
        else if (UNCLEAR_KEYS.has(key)) { state = 'unclear'; from = said && said.groups.gap ? window + said.indices.groups.neg[0] : last.from; }
        else state = 'neutral';
      }
      else if (BARE_NOT.test(low.slice(window, start))) state = 'neutral';
      else if (key === 'elevator' && (TAASIS_BEFORE.test(low.slice(Math.max(0, start - 12), start)) || RESERVED.test(low.slice(end, end + 30))))
        state = 'neutral';      // a lift for later: its shaft, reserved
      else if (last && (last.state === 'ruled' || last.state === 'unclear') && lastTo <= start && LISTED_OR.test(low.slice(lastTo, start))) {
        state = last.state; from = last.from;      // «بدون قبو أو ملحق»
      }
    }
    if (state === 'asked' && !kept && low.slice(Math.max(0,start-5),start).trimEnd().endsWith('او')) {
      const left = wordStart(low, Math.max(0,start-160)), items = SITE_ALTERNATIVES.exec(low.slice(left,start));
      if (items && !SIZED_NEXT.test(low.slice(end))) {
        const neg = left + items.indices.groups.neg[0];
        if (!/(?:ما|لا) *(?:يكون|تكون|يصير|تصير) +$/u.test(low.slice(Math.max(0,neg-24),neg))) {
          [state, upto, nextAt] = tail(low, end, definite, key);
          from = neg; to = state === 'ruled' ? end : upto;
        }
      }
    }
    const mention = {key, start, end, state, from, to, kept};
    out.push(mention);
    if (state === 'ruled' || state === 'asked' || state === 'unclear' || (joined && state === 'neutral')) {
      last = mention; lastJoined = joined && (state === 'unclear' || state === 'neutral'); lastNext = nextAt;
      lastTo = Math.max(end, upto, to);
    }
  }
  if (MENTIONS.size > 256) MENTIONS.clear();
  MENTIONS.set(low, out);
  return out;
}
/** Whether the words around the item at low.slice(start, end) ask for it though a ruling-out word
 *  is before it: «ما أبي غير مجلس 5 × 6», or a mention ruledMentions keeps (acs_brief_check.kept). */
export function kept(low, start, end = null) {
  if (ONLY_BEFORE.test(low.slice(wordStart(low, Math.max(0, start - 40)), start))) return true;
  const stop = end === null ? start + 1 : end;
  return ruledMentions(low).some(m => m.kept && m.start < stop && start < m.end);
}
// FB-04 round 5 (decision 4): «بدون مطبخ الدور الثاني»، «شيل غرف الدور الثاني»: a room or element of a
// storey is what the words rule out, not the storey (acs_brief_check._of_storey: the same words).
const STOREY_OBJECT = new RegExp(String.raw`^(?:` + FILLER + String.raw`|ا?بي|نبي|ا?بغي|ا?بغا|نبغي|نبغا|نريد|اريد|نحتاج|احتاج|يحتاج|تحتاج`
  + String.raw`|ودي|ودنا|بدي|بدنا|يلزم|يلزمنا|حاجه|داعي|لزوم|ضروره|اضافه|زياده|بناء|عمل|تسويه`
  + String.raw`|[نت](?:بني|سوي|ضيف|عمل|زيد|زود|رفع)(?:ون)?|يبني|يضاف|يكون)[^\S\n]+$`, 'u');
const CLAUSE_WORDS = /(?:^|[.،,؛;:!؟?\n])(?<words>[^.،,؛;:!؟?\n]*)$/u;
// FB-04 round 6 (decision 11): «صراحة الدور الثالث ما نبيه»، «أكيد الدور الثالث مو لازم» (acs_brief_check._LEADS).
const LEADS = new Set(['و', 'ف', 'ثم', 'لكن', 'بس', 'اما', 'يعني', 'صراحه', 'بصراحه', 'اكيد', 'طبعا', 'اصلا', 'حقيقه',
  'فعلا', 'والله', 'ترى', 'تري', 'عاد', 'حاليا', 'ايضا', 'كذلك', 'برضو', 'انا', 'احنا', 'نحن']);
const ofStorey = (low, start, end, said) => {
  if (!low.slice(start, end).replace(/^و+/u, '').startsWith('ال')) return false;
  if (said) return Boolean(said.groups.gap) && !STOREY_OBJECT.test(said.groups.gap);
  const words = CLAUSE_WORDS.exec(low.slice(0, start)).groups.words.split(/\s+/u).filter(Boolean);
  return words.length > 0 && !LEADS.has(words[words.length - 1]);
};
/** [from, to, state] of the owner's words that rule out the one item at low.slice(start, end) by
 *  themselves ('ruled'), or leave it asked about ('unclear'), or null (acs_brief_check.said_state). */
function saidState(low, start, end) {
  const window = wordStart(low, Math.max(0, start - 18)), wide = wordStart(low, Math.max(0, start - 40)), before = low.slice(wide, start);
  const said = RULED_BEFORE.exec(low.slice(window, start)), exc = EXCEPT_BEFORE.exec(before);
  if (exc) return [wide + exc.indices.groups.neg[0], end, 'ruled'];
  if (ONLY_BEFORE.test(before) || deducted(low, start) || (said && said.groups.gap && GAP_CHANGE.test(said.groups.gap))) return null;
  const definite = DEFINITE.test(low.slice(start, end)), after = RULED_AFTER.exec(low.slice(end));
  if (said && said.groups.gap && low.startsWith('و', start)) {
    if (!after) return null;      // joined: «بدون قبو ودور ثالث» (levelCap)
    const [t, upto] = tail(low, end + after[0].length, definite);
    return t === 'ruled' ? [start, end + after[0].length, 'ruled'] : [start, upto, 'unclear'];
  }
  const be = BE_BEFORE.exec(before), filled = said || be ? null : RULED_FILLED.exec(before);
  if (be || said || filled) {
    if (MOVED.test(low.slice(end)) || (said && !be && ofStorey(low, start, end, said))) return null;
    const neg = be ? wide + be.indices.groups.neg[0] : said ? window + said.indices.groups.neg[0] : wide + filled.indices.groups.neg[0];
    const [t, upto] = tail(low, end, definite);
    if (t === 'ruled') return [neg, end, 'ruled'];
    return be && !be.groups.there && definite ? null : [neg, upto, 'unclear'];
  }
  if (after && !ofStorey(low, start, end, null)) {
    const [t, upto] = tail(low, end + after[0].length, definite);
    return t === 'ruled' ? [start, end + after[0].length, 'ruled'] : [start, upto, 'unclear'];
  }
  return null;
}
// ── the storeys a storey ruled out by its order caps (acs_brief_check.level_cap) ──────────
// «فيلا، بدون دور ثالث»: with no storey count stated, at most the order (GM 2026-12-15, round 3:
// the ground floor is «الأرضي» and the orders count above it), said as ACS's reading of his words.
export const LEVEL_MAX_METRIC = 'stated_level_max';
export const LEVEL_MAX_LABEL = 'عدد الأدوار';
const CAP_STOREY = wordsRe(roomWords.level_cap.storey), CAP_COUNT = wordsRe(roomWords.level_cap.count);
export const storeysSaid = n => n === 1 ? 'دور واحد' : n === 2 ? 'دوران' : n >= 3 && n <= 10 ? n + ' أدوار' : n + ' دورًا';
/** «3 أدوار على الأكثر (الأرضي والأول والثاني)» (acs_brief_check.level_max_kept). */
export const levelMaxKept = n => {
  const floors = roomWords.level_cap.floors, kept = Number.isInteger(n) && n >= 1 && n <= floors.length ? floors.slice(0, n).join(' و') : '';
  return storeysSaid(n) + ' على الأكثر' + (kept ? ' (' + kept + ')' : '');
};
/** «3 أدوار على الأكثر (الأرضي والأول والثاني) — هكذا فهمنا «بدون دور ثالث»» (acs_brief_check.level_max_shown). */
export const levelMaxShown = (n, words = '') => {
  const said = cutWords(words);
  return levelMaxKept(n) + (said ? ' — هكذا فهمنا «' + said + '»' : '');
};
/** ``text`` on one line, cut at a word boundary to at most ``limit`` characters («…» after it), never inside
 *  a word (FB-04 round 5, decision 5: acs_brief_check._cut_words). */
export function cutWords(text, limit = 80) {
  const line = String(text ?? '').split(/\s+/u).filter(Boolean).join(' '), chars = Array.from(line);
  if (chars.length <= limit) return line;
  let head = chars.slice(0, limit + 1).join('');
  head = head.includes(' ') ? head.slice(0, head.lastIndexOf(' ')) : chars.slice(0, limit).join('');
  return head.replace(/[،,.؛;:]+$/u, '') + '…';
}
const countValue = m => m[1] ? (/^[0-9]+$/.test(m[1]) ? Number(m[1]) : roomWords.level_cap.numbers[m[1]]) : m[2] ? 2 : m[3] ? 1
  : m[4] ? Number(m[4]) + 1 : m[6] ? 3 : 2;
/** {caps: [[n, from, to]], unclear: [[from, to, wordFrom, wordTo]], counts: [[n, start, end]]} of plain ``low``. */
export function levelCap(low) {
  const caps = [], unclear = [], counts = [];
  for (const m of low.matchAll(CAP_STOREY)) {
    const start = m.index, end = start + m[0].length, n = roomWords.level_cap.ordinals[m[1]];
    const window = wordStart(low, Math.max(0, start - 18)), said = RULED_BEFORE.exec(low.slice(window, start));
    if (said && said.groups.gap && low.startsWith('و', start) && !SIZED_NEXT.test(low.slice(end)) && !RULED_AFTER.test(low.slice(end))) {
      unclear.push([window + said.indices.groups.neg[0], end, start + 1, end]);
      continue;
    }
    const words = saidState(low, start, end);
    if (words && words[2] === 'ruled') caps.push([n, words[0], words[1]]);
    else if (words) unclear.push([words[0], words[1], start + (low.startsWith('و', start) ? 1 : 0), end]);      // round 5
  }
  for (const m of low.matchAll(CAP_COUNT)) {
    const n = countValue(m);
    if (n && !saidState(low, m.index, m.index + m[0].length)) counts.push([n, m.index, m.index + m[0].length]);
  }
  return {caps, unclear, counts};
}
const minCap = caps => caps.reduce((a, b) => (b[0] < a[0] || (b[0] === a[0] && (b[1] < a[1] || (b[1] === a[1] && b[2] < a[2])))) ? b : a);
/** {n, words} of the storeys ``brief``'s own words cap when they state no storey count (the
 *  row statedRooms reads), or null. A storey count typed in the form above it is asked before
 *  any paid call (buildBriefProgram, buildStatedProgram: GM 2026-12-15, round 3). */
export function briefLevelCap(brief) {
  let text = String(brief ?? '');
  const cut = DECISION_LINE.exec(text);
  if (cut) text = text.slice(0, cut.index);
  const {low, where} = plainMap(text), cap = levelCap(low);
  if (!cap.caps.length || cap.counts.length) return null;
  const [n, a, b] = minCap(cap.caps);
  return {n, words: Array.from(text).slice(where[a], where[b - 1] + 1).join('').trim()};
}
export const levelCapQuestion = (cap, typed, before) => 'كتبتَ «' + cap.words + '»، وفهمنا منه ' + levelMaxKept(cap.n)
  + '، وفي حقل عدد الأدوار ' + typed + ': كم عدد الأدوار المطلوب؟ صحّح الوصف أو الحقل قبل ' + before + '.';
/** The absent specs ``low`` rules out and never asks for: [{key, label, from, to}] (acs_brief_check._absent). */
function absentReadings(low) {
  const mentions = ruledMentions(low), out = [];
  for (const spec of ABSENT_SPECS) {
    const mine = mentions.filter(m => m.key === spec.key), ruled = mine.filter(m => m.state === 'ruled');
    if (ruled.length && !mine.some(m => m.state === 'asked')) out.push({key: spec.key, label: spec.label, from: ruled[0].from, to: ruled[0].to});
  }
  return out;
}
// The owner's own words: an edit request or a decision line added to the brief is not his
// brief (acs_brief_check._own_words).
const DECISION_LINE = /\n(?:طلبك في التعديل بالكتابة|قرار المالك في المراجعة)/u;
/** The words of ``brief`` that rule ``key`` out («مابي قبو»، «البدروم ماله داعي»), or null when it
 *  does not, or asks for it as well (acs_brief_check.ruled_out). */
export function ruledOutWords(brief, key) {
  let text = String(brief ?? '');
  const cut = DECISION_LINE.exec(text);
  if (cut) text = text.slice(0, cut.index);
  const {low, where} = plainMap(text), chars = Array.from(text);
  const found = absentReadings(low).find(r => r.key === key);
  return found ? chars.slice(where[found.from], where[found.to - 1] + 1).join('') : null;
}
// GM 2026-12-15 (FB-04 round 2): an unclear item («بدون قبو ومسبح») and a storey count above a
// storey the brief rules out by its order («فيلا ثلاث أدوار، بدون دور ثالث») are asked about before
// any paid call (analyzeBrief), never decided alone; the review notes them on every path
// (acs_brief_check.unclear_items, unclear_question: the same words).
// acs_brief_check._bare: a noun and its adjective lose both articles («الدور الثالث» → «دور ثالث»).
const bare = word => {
  const words = word.split(' ');
  if (words.length > 1 && words.every(w => w.startsWith('ال') && w.length > 3)) return words.map(w => w.slice(2)).join(' ');
  return word.startsWith('ال') && word.length > 3 ? word.slice(2) : word;
};
const FEMININE = new Set(ABSENT_SPECS.filter(s => s.label.split(' ').some(w => w.endsWith('ة'))).map(s => s.key));
/** [{id, quote, word, bare, feminine, others, how}] of what ``brief``'s own words leave unclear; the items
 *  the same words leave unclear («بدون قبو ومصعد ومسبح») are one, asked about once (FB-04 round 4, F3):
 *  ``others`` [{key, word, bare, feminine}] after the first; ``how`` 'joined' (after «و»), 'said' (words of
 *  its clause after it: «بدون مسبح خاص», round 5) or null (a count) (acs_brief_check.unclear_items). */
export function unclearItems(brief) {
  let text = String(brief ?? '');
  const cut = DECISION_LINE.exec(text);
  if (cut) text = text.slice(0, cut.index);
  if (!text.trim()) return [];
  const {low, where} = plainMap(text), chars = Array.from(text);
  const original = (a, b) => chars.slice(where[a], where[b - 1] + 1).join('').trim();
  const out = [], seen = new Set(), groups = new Map(), mentions = ruledMentions(low);
  const asked = new Set(mentions.filter(m => m.state === 'asked').map(m => m.key));
  const rear=rearFlatExclusion(low,mentions);
  for (const m of mentions) {
    if(m===rear)continue;
    if (m.state !== 'unclear' || seen.has(m.key) || asked.has(m.key)) continue;      // decision 13: qualifiedItems
    seen.add(m.key);
    const word = original(low.startsWith('و', m.start) ? m.start + 1 : m.start, m.end);
    if (groups.has(m.from)) {
      const item = out[groups.get(m.from)];
      item.quote = original(m.from, m.to);
      item.others.push({key: m.key, word, bare: bare(word), feminine: FEMININE.has(m.key)});
      continue;
    }
    groups.set(m.from, out.length);
    out.push({id: 'brief-unclear-' + m.key, quote: original(m.from, m.to), word, bare: bare(word), feminine: FEMININE.has(m.key), others: [],
      how: m.to > m.end ? 'said' : 'joined'});
  }
  const cap = levelCap(low);
  for (const [from, to, a, b] of cap.unclear.slice(0, 1)) {
    const word = original(a, b);
    out.push({id: 'brief-unclear-level', quote: original(from, to), word, bare: bare(word), feminine: false, others: [],
      how: to > b ? 'said' : 'joined'});
  }
  if (cap.caps.length && cap.counts.length) {
    const [n, a, b] = minCap(cap.caps), over = cap.counts.filter(c => c[0] > n);
    if (over.length) out.push({id: 'brief-level-cap', quote: original(over[0][1], over[0][2]) + '» و«' + original(a, b), word: null, bare: null,
      feminine: false, others: [], how: null});
  }
  // FB-37 (D1-38): an item ruled out in one place and asked for in another («بدون قبو» … «غرفة خادمة
  // في القبو»): the review counts it as asked for; he is asked which he means (acs_brief_check.unclear_items).
  const ruled = new Map(), done = new Set();
  for (const m of mentions) if (m.state === 'ruled' && !ruled.has(m.key)) ruled.set(m.key, [m.from, m.to]);
  for (const m of mentions) {
    if (m.state !== 'asked' || !ruled.has(m.key) || done.has(m.key)) continue;
    done.add(m.key);
    const word = original(low.startsWith('و', m.start) ? m.start + 1 : m.start, m.end);
    out.push({id: 'brief-conflict-' + m.key, quote: original(...ruled.get(m.key)) + '» و«' + original(clauseStart(low, m.start), clauseEnd(low, m.end)),
      word, bare: bare(word), feminine: FEMININE.has(m.key), others: [], how: 'both'});
  }
  // Two counts for the same rooms («خمس غرف نوم … المجموع ٤ غرف نوم»): neither is read; he is asked how many.
  const seenCounts = new Set();
  for (const {family, level, quotes} of totalsOf(text, false).conflicts) {
    const said = [...new Set(quotes)], id = 'brief-conflict-count-' + family + (level === null || level === undefined ? '' : '-' + level);
    if (seenCounts.has(id) || said.length < 2) continue;
    seenCounts.add(id);
    const what = COUNT_LABEL[family].slice('عدد '.length);
    out.push({id, quote: said.join('» و«'), word: what, bare: what, feminine: false, others: [], how: 'count'});
  }
  const rooms = unclearRooms(low);
  if (rooms) out.push({id: 'brief-flat-rooms', quote: original(...rooms), word: 'غرف النوم', bare: 'غرف النوم', feminine: false, others: [], how: 'rooms'});
  return out;
}
// «كل شقة مكونة من أربع غرف»: are they bedrooms, or rooms with the majlis and the living room? He is
// asked (acs_brief_check.flat_rooms reads the same words).
const ROOMS_N = '(?:[0-9]{1,3}|ثمانيه|ثلاثه|اثنتين|اثنتان|اربعه|اثنين|اثنان|ثماني|واحده|تسعه|عشره|سبعه|خمسه|ثلاث|واحد|ثمان|اربع|سته|خمس|سبع|تسع|عشر|ست)';
const FLAT_ROOMS = new RegExp('(?<![\\p{L}\\p{N}_])(?:[وفل]?كل\\s+شقه|[وبل]?(?:ال)?(?:شقه|شقق|شقتين|شقتان))(?:\\s+(?:ال)?(?:واحده|سكنيه|منها|منهما))?\\s*:?'
  + '(?:\\s+(?:[يت]تكون|مكونه|[يت]?حتوي|[يت]ضم|[يت]شمل|فيها|بها|عباره|من|علي|عن)){0,3}\\s+' + ROOMS_N
  + '\\s+غرف(?![\\p{L}\\p{N}_])(?!\\s+(?:لل|ال)?(?:نوم|ماستر))', 'u');
const BEDROOMS_SAID = new RegExp('(?<![\\p{L}\\p{N}_])(?:' + ROOMS_N + ')\\s+غرف\\s+(?:لل|ال)?نوم|غرفت(?:ين|ان|ي|ا)\\s+(?:لل|ال)?نوم'
  + '|غرف\\s+(?:ال)?نوم\\s*[:=]?\\s*[0-9]|(?<![\\p{L}\\p{N}_])للنوم(?![\\p{L}\\p{N}_])', 'u');
function unclearRooms(low) {
  const {text, at} = tight(low), m = BEDROOMS_SAID.test(text) ? null : FLAT_ROOMS.exec(text);
  return m ? [at[m.index + (text.startsWith('و', m.index) ? 1 : 0)], at[m.index + m[0].length - 1] + 1] : null;
}
// The clause holding a position: from the last mark before it, at most 40 characters back, to the next
// mark, at most 30 characters on, at word boundaries (acs_brief_check._clause_start, _clause_end).
const CLAUSE_MARK = /[،,.؛;:\n]/gu;
function clauseStart(low, pos) {
  let start = 0;
  for (const m of low.slice(0, pos).matchAll(CLAUSE_MARK)) start = m.index + m[0].length;
  if (pos - start > 40) { const space = low.indexOf(' ', pos - 40); start = space >= 0 && space < pos ? space + 1 : pos - 40; }
  while (start < pos && low[start] === ' ') start++;
  return start;
}
function clauseEnd(low, pos) {
  const mark = /[،,.؛;:\n]/u.exec(low.slice(pos));
  let end = mark ? pos + mark.index : low.length;
  if (end - pos > 30) { const space = low.lastIndexOf(' ', pos + 29); end = space >= pos ? space : pos + 30; }
  while (end > pos && low[end - 1] === ' ') end--;
  return end;
}
/** [{id, quote, word, bare, feminine}] of each item ``brief``'s own words ask for in one place («فيلا دورين مع
 *  مسبح») and leave unclear in another («لا يطل المسبح على الشارع»): FB-04 round 6 (decision 13) it is asked for,
 *  never asked about again; the review notes what he says of where or how (acs_brief_check.qualified_items). */
export function qualifiedItems(brief) {
  let text = String(brief ?? '');
  const cut = DECISION_LINE.exec(text);
  if (cut) text = text.slice(0, cut.index);
  if (!text.trim()) return [];
  const {low, where} = plainMap(text), chars = Array.from(text);
  const original = (a, b) => chars.slice(where[a], where[b - 1] + 1).join('').trim();
  const mentions = ruledMentions(low), asked = new Set(mentions.filter(m => m.state === 'asked').map(m => m.key)), seen = new Set(), out = [];
  for (const m of mentions) {
    if (m.state !== 'unclear' || !asked.has(m.key) || seen.has(m.key)) continue;
    seen.add(m.key);
    const word = original(low.startsWith('و', m.start) ? m.start + 1 : m.start, m.end);
    out.push({id: 'brief-qualified-' + m.key, quote: original(m.from, m.to), word, bare: bare(word), feminine: FEMININE.has(m.key)});
  }
  return out;
}
/** The question the page asks about an unclear item (acs_brief_check.unclear_question). */
export function unclearQuestion({quote, word, bare, feminine, others = [], how = null}) {
  if (word === null) return 'كتبتَ «' + quote + '»: كم عدد الأدوار المطلوب؟ اكتب العدد الذي تريده في الوصف أو في حقل عدد الأدوار.';
  if (how === 'count') return 'كتبتَ «' + quote + '»: كم عدد ' + word + ' المطلوب؟ اكتب العدد الذي تريده مرة واحدة في الوصف.';
  if (how === 'rooms') return 'كتبتَ «' + quote + '»: كم منها غرف نوم؟ اكتب عدد غرف النوم في الوصف، واذكر المجلس والصالة إن كانا من هذه الغرف.';
  if (how === 'both') {
    const ending = feminine ? 'ة' : '';
    return 'كتبتَ «' + quote + '»: هل «' + bare + '» مطلوب' + ending + ' أم مستبعد' + ending + '؟ اكتب «مع ' + bare + '» أو «بدون ' + bare
      + '» مرة واحدة في الوصف.';
  }
  const [also, about] = how === 'said' ? ['', ' بما كتبته عنه'] : [' أيضًا', ''];
  if (others.length) return 'كتبتَ «' + quote + '»: هل كلٌّ من «' + [word, ...others.map(o => o.word)].join('» و«')
    + '» مستبعد' + also + ' أم مطلوب' + about + '؟ اكتب «بدون» أو «مع» قبل كلٍّ منها في الوصف.';
  const ending = feminine ? 'ة' : '';
  return 'كتبتَ «' + quote + '»: هل «' + word + '» مستبعد' + ending + also + ' أم مطلوب' + ending + about + '؟ اكتب «بدون ' + bare
    + '» أو «مع ' + bare + '» في الوصف.';
}
/** Rows for the everyday rooms, counted kinds and capacity ``brief`` states, as
 *  acs_brief_check.extract makes them (ids aside): metric stated_space_present (a room,
 *  a majlis for men or women, a lift shaft reserved for later), stated_room_count
 *  (acs_room_words.json's counted kinds) and stated_capacity. */
export function statedRooms(brief) {
  const text = String(brief ?? ''), {low, where} = plainMap(text), chars = Array.from(text), out = [];
  const throughMarks = b => { while (b < chars.length && /[ً-ْٰـ]/u.test(chars[b])) b++; return b; };
  const lines = [];
  for (let at = 0; at <= low.length;) {
    const nl = low.indexOf('\n', at), end = nl < 0 ? low.length : nl + 1, header = FLOOR_HEADER.exec(low.slice(at, end));
    lines.push([at, end, header ? HEADER_LEVEL[header[1]] : null]);
    if (nl < 0) break;
    at = end;
  }
  const levelAt = pos => (lines.find(([a, b]) => (a <= pos && pos < b) || (pos === b && b === low.length)) || [])[2] ?? null;
  // acs_brief_check._Reader.negated: ``later`` false keeps an item said for later or as optional.
  const negated = (start, end = null) => {
    const at = Math.max(0, start - 18), before = low.slice(at, start), after = end === null ? '' : low.slice(end, end + 30);
    let said = ENTRY_NEGATED.exec(before);
    if (said && kept(low, start, end)) said = null;      // «ما أبي غير مسبح» (FB-04 round 2)
    const verb = BARE_GHAYR.exec(before);
    if (said && verb && verb.index === said.index) {
      const g = at + before.indexOf('غير', verb.index);
      if (chars.slice(where[g], where[g + 2] + 1).join('').includes('ّ') || MEASURE_WORD.test(verb.groups.what || '')) said = null;
    }
    return Boolean(said) || ENTRY_NOT_NEEDED.test(after) || deducted(low, start);
  };
  const when = end => { const after = low.slice(end, end + 30); return RESERVED.test(after) ? 'reserved' : OPTIONAL.test(after) ? 'optional' : null; };
  const ids = new Set();
  const add = (metric, start, end, label, shown, expected, extra = {}, marks = false) => {
    const a = where[start], b = marks ? throughMarks(where[end - 1] + 1) : where[end - 1] + 1, evidence = chars.slice(a, b).join('');
    if (!evidence.trim()) return;
    const base = 'brief-' + metric.replace('stated_', '').replace(/_/g, '-');
    let id = base, n = 1;
    while (ids.has(id)) id = base + '-' + ++n;
    ids.add(id);
    out.push({id, metric, source: 'requested', source_id: 'brief:text', confirmed: true, evidence, source_span: {start: a, end: b},
      expected, label, shown, ...Object.fromEntries(Object.entries(extra).filter(([, v]) => v !== null && v !== undefined))});
  };
  // Keep audience counts outside roomTotals: it supplies whole building and flat totals.
  if (/حمام|دورت|دورات/u.test(low)) {
    for (const {family, start, end, shown, n, level, bound, access} of totalsOf(text, false).scoped)
      add('stated_room_count', start, end, COUNT_LABEL[family] + (level === null ? '' : ' في ' + floorName(level)), shown, n,
        {family, level, bound, accessible_one: access || null}, true);
  }
  // Counted kinds (acs_brief_check._counted, ROOM_WORDS' kinds), one row per kind and floor (_settle_counts).
  const counted = [], sizesSaid = roomSizes(text);
  // A size said after the count holds it only when a size row of that kind holds that count
  // («6 محلات كل محل 5×12» has no shop size row; acs_brief_check._size_holds).
  const sizeHolds = (family, n, a, b) => {
    const s = where[a], e = where[Math.min(b, low.length) - 1] + 1;
    return sizesSaid.some(r => r.family === family && r.count === n && r.source_span.end > s && r.source_span.start < e);
  };
  for (const c of roomWords.counts) {
    const qual = `(?!${W})(?<qual>(?:[ \\t]+[^\\s0-9،.؛:()]+){0,3})`;
    const prefix = c.family === 'bed' ? '[وف]?(?:ب(?=[0-9]))?' : '[وف]?';
    const patterns = [[re(`${TB}${prefix}(?<n>[0-9]{1,4}|${COUNT_WORD})[ \\t]+(?<noun>${jsWords(c.plural + (c.single ? '|' + c.single : ''))})` + qual, 'gud'), false]];
    if (c.dual) patterns.push([re(`${TB}[وف]?(?<noun>${jsWords(c.dual)})` + qual, 'gud'), true]);
    for (const [pattern, dual] of patterns) for (const m of low.matchAll(pattern)) {
      const start = m.index, end = start + m[0].length;
      if (c.family === 'bed' && /^[وف]?ب[0-9]/u.test(m[0])) {
        const at = Math.max(0,start-64);
        const subject = /(?<![\p{L}\p{N}_])[وب]?(?:ال)?مستشفي(?:[ \t]+(?:عام|خاص|اهلي|حكومي|مركزي|جامعي|تخصصي|تعليمي|عسكري|الاطفال)){0,2}[ \t]+$/u.exec(low.slice(at,start));
        const after = low.slice(m.indices.groups.noun[1],m.indices.groups.noun[1]+24);
        if (!subject || negated(at+subject.index) || /^\s+(?:في\s+كل|لكل)\s/u.test(after)) continue;
      }
      if (!dual && COMPOUND_BEFORE.test(low.slice(Math.max(0, start - 14), start))) continue;
      const n = dual ? 2 : countOf(m.groups.n);
      if (!n || negated(start) || PER_FLAT.test(low.slice(Math.max(0, start - 30), end + 30))
        || COUNT_SIZE_AFTER.test(low.slice(end, end + 60)) && sizeHolds(c.family, n, start, end + 60) || COUNT_OTHER.test(m.groups.qual)) continue;
      counted.push({family: c.family, label: c.label, n, start, end: m.indices.groups.noun[1], level: levelAt(start)});
    }
  }
  const groups = new Map();
  for (const r of counted) { const key = r.family + '|' + r.level; groups.set(key, [...(groups.get(key) || []), r]); }
  // Same explicit total and per-courtyard breakdown as acs_brief_check._classroom_breakdown.
  function classroomBreakdown(kin) {
    if (kin.length !== 2 || kin[0].family !== 'classroom') return false;
    const [total,part] = kin;
    const a=where[total.end-1]+1, b=where[part.start];
    if (b <= a || b-a > 192 || total.n <= part.n) return false;
    if (/(?:في\s+كل|لكل)\s+\S+\s*$/u.test(plainMap(chars.slice(Math.max(0,a-56),where[total.start]).join('')).low)) return false;
    const gap = plainMap(chars.slice(a,b).join('')).low;
    if (/[.؛!?؟\n]/u.test(gap)) return false;
    const match = re(String.raw`(?:^|[،,:])\s*([0-9]{1,4}|${COUNT_WORD})\s+افنيه(?:\s+[ء-ي]{2,15}يه)?\s*[،,]\s*(?:في\s+كل|لكل)\s+فناء\s+(?:(?:[0-9]{1,2}|${COUNT_WORD})\s+اضلاع\s+)?(?:(?:فيه|فيها|يضم|تضم)\s+)?$`, 'u').exec(gap);
    return !!match && countOf(match[1]) * part.n === total.n;
  }
  for (const r of counted) {
    const kin = groups.get(r.family + '|' + r.level);
    if (kin[0] !== r || (new Set(kin.map(k => k.n)).size > 1 && !classroomBreakdown(kin))) continue;
    add('stated_room_count', r.start, r.end, r.label, String(r.n), r.n, {family: r.family, level: r.level}, true);
  }
  // Rooms and majlis (acs_brief_check._named_rooms): none where a size row holds the room,
  // nor where the brief rules it out («المشب ماله داعي») or leaves it unclear.
  const sizes = sizesSaid, ruled = ruledMentions(low).filter(m => m.state === 'ruled' || m.state === 'unclear');
  for (const spec of [...roomWords.rooms, ...roomWords.majlis]) {
    const majlis = spec.key.startsWith('majlis_'), family = majlis ? 'majlis' : spec.key;
    if (sizes.some(r => r.family === family && (!majlis || wordsRe(spec.brief, 'u').test(plainMap(r.evidence).low)))) continue;
    for (const m of low.matchAll(wordsRe(spec.brief))) {
      const end = m.index + m[0].length;
      if (negated(m.index, end) || ruled.some(r => r.key === spec.key && r.start <= end - 1 && end - 1 < r.end)) continue;
      const w = when(end), sides = spec.default_m;
      add('stated_space_present', m.index, end, spec.label, WHEN_SHOWN[w] || (sides ? 'موجود — ' + assumedShown(sides) : 'موجود'), 1,
        {key: spec.key, when: w, assumed_m: sides && !w ? [...sides] : null});
      break;
    }
  }
  const lift = roomWords.lift_shaft;
  let found = [...low.matchAll(wordsRe(lift.brief))].find(m => !negated(m.index, m.index + m[0].length));
  found ??= [...low.matchAll(wordsRe(roomWords.elements.find(e => e.key === 'elevator').brief))].find(m => !negated(m.index, m.index + m[0].length) && when(m.index + m[0].length) === 'reserved');
  if (found) add('stated_space_present', found.index, found.index + found[0].length, lift.label, WHEN_SHOWN.reserved, 1, {key: lift.key, when: 'reserved'});
  // Capacity (acs_brief_check._capacity): no area per person is assumed.
  const excludedCapacity = wordsRe(roomWords.capacity.excluded, 'u');
  for (const m of low.matchAll(wordsRe(roomWords.capacity.pattern, 'gud'))) {
    const n = Number(m[1].replace(',', '')), end = m.index + m[0].length;
    if (!n || negated(m.index, end) || excludedCapacity.test(low.slice(Math.max(0, m.index - 60), m.index))) continue;
    const [s2, e2] = m.indices[2], who = chars.slice(where[s2], throughMarks(where[e2 - 1] + 1)).join('');
    add('stated_capacity', m.index, end, roomWords.capacity.label, n + ' ' + who + ' — ' + NOT_CHECKED, n, {unit: 'people'}, true);
  }
  // What the brief rules out (acs_brief_check._absent): the design must not draw it.
  for (const r of absentReadings(low)) add(ABSENT_METRIC, r.from, r.to, r.label, ABSENT_SHOWN, 0, {key: r.key});
  // The storeys a storey ruled out by its order caps, when no count is stated (acs_brief_check._level_cap).
  const cap = levelCap(low);
  if (cap.caps.length && !cap.counts.length) {
    const [n, a, b] = minCap(cap.caps);
    add(LEVEL_MAX_METRIC, a, b, LEVEL_MAX_LABEL, levelMaxShown(n, chars.slice(where[a], where[b - 1] + 1).join('')), n);
  }
  return out;
}

// Owner journey 2026-11-30: «فيلا دور واحد … على أرض تقريبًا ٣٠٫١٠ × ٢٨٫٤٨ م» read
// nothing, not even a question. A plot size that is only «approximately» so is read
// for the owner to confirm (inferred, never requested) with the approximation said;
// any other approximate, conditional or ranged quantity stays held back as before.
const approxAll=/(?:تقريب[\u064B-\u0652ا]*(?![\p{L}])|حوالي|تقارب|قراب[ةه])/gu;
const plotWord=new RegExp(`(?<![\\p{L}])(?:على\\s+)?${site}(?![\\p{L}])`,'iu');
// FB-04 round 5 (decision 7): the form reader drops invisible marks as acs_brief_check.normal
// does, with no space left behind: «دورين» typed with a zero-width non-joiner inside reads
// «دورين», not «دو رين». It reads the brief without them;
// each candidate's span, words and id are then the brief's own, marks included.
const ONE_MARK = new RegExp(ZERO_WIDTH.source, 'u');
// FB-41 (live job b1a6): «فيلا دورين … وغرفة الشغالة بالسطح» filled two storeys and the plan drew
// the roof room as a third. An annex or a roof room the brief names and does not rule out
// (statesExtraLevel(brief,true)) leaves its floor count unread, as acs_brief_check._levels leaves it; the
// count it said is kept apart in ``extra_level`` so buildBriefProgram can ask about it.
export function analyzeBrief(brief) {
  const out=analyzeMarked(brief);
  if(typeof brief!=='string'||!statesExtraLevel(brief,true))return out;
  const said=out.candidates.filter(c=>c.metric==='level_count');
  if(!said.length)return out;
  const words=extraLevelWords(brief);
  return {...out,candidates:out.candidates.filter(c=>c.metric!=='level_count'),
    ...(words?{extra_level:{words,counts:said.map(c=>({expected:c.expected,evidence:c.evidence}))}}:{})};
}
function analyzeMarked(brief) {
  if(typeof brief!=='string'||!ONE_MARK.test(brief))return analyzeOwnText(brief);
  const all=Array.from(brief),kept=[];
  all.forEach((ch,i)=>{if(!ONE_MARK.test(ch))kept.push(i);});
  const own=kept.map(i=>all[i]).join(''),ownAll=Array.from(own);
  const out=analyzeOwnText(own);
  const at=k=>k<kept.length?kept[k]:all.length,after=k=>k>0?kept[k-1]+1:0;
  out.candidates=out.candidates.map(c=>{
    const span=c.source_span;
    if(!span||!Number.isInteger(span.start)||!Number.isInteger(span.end))return c;
    const start=at(span.start),end=Math.max(start,after(span.end)),moved={...c,source_span:{start,end}};
    if(c.evidence===ownAll.slice(span.start,span.end).join(''))moved.evidence=all.slice(start,end).join('');
    if(typeof c.id==='string'&&c.id.startsWith('text-'+span.start+'-'))moved.id='text-'+start+c.id.slice(('text-'+span.start).length);
    return moved;
  });
  return out;
}
function analyzeOwnText(brief) {
  if(typeof brief!=='string'||cp(brief)>60000)throw new Error('الوصف يتجاوز الحد المسموح.');
  const candidates=[],questions=[],seen=new Set(),areas=[],listed=new Set(),docks=[],flats=flatSpans(brief),levelsAt=[];
  const chunks=brief.matchAll(/[^\n؛;!?؟]+/gu);
  // A local decision resolves only the exact labelled pair. A new size,
  // contradictory rows or a different scope must still be clarified.
  const scopeRows=brief.split('\n').filter(line=>line.startsWith('نطاق القياس: '));
  const confirmedPair=(kind,{groups})=>scopeRows.length===1 &&
    scopeRows[0].trimEnd()==='نطاق القياس: '+kind+' '+dimensionValue(groups.n)+' × '+dimensionValue(groups.d)+' م.';
  let approxPlot=false;
  const add=(metric,n,unit,match,base,source='requested',role)=>{
    if(approxPlot)source='inferred';
    const numeric=typeof n==='string'?n.replace(/[,٬]/g,''):n;
    const expected=Number(numeric)*(unit?factor(unit):1);
    if(!Number.isFinite(expected)||expected<0||(['level_count','room_count','dock_count','min_dock_count','min_rack_group_count'].includes(metric)&&!Number.isInteger(expected))){
      questions.push('ورد عدد غير صحيح: «'+match[0]+'». حدّد عددًا صحيحًا.');return;
    }
    if(metric==='level_count')levelsAt.push({expected,start:cp(brief.slice(0,base+match.index))});
    const key=JSON.stringify([metric,role||'',expected]);if(seen.has(key))return;seen.add(key);
    const start=base+match.index,end=start+match[0].length;
    candidates.push({id:'text-'+cp(brief.slice(0,start))+'-'+metric,metric,expected,source,source_id:'brief:text',
      evidence:brief.slice(start,end),source_span:{start:cp(brief.slice(0,start)),end:cp(brief.slice(0,end))},
      confirmed:false,...(role?{role}:{})});
  };
  // An enumerated floor list stays exact even beside a per-floor qualifier
  // («أرضي وأول وثانٍ، وفي كل دور شقة»); a negation, condition or «أو» near it does not.
  const floorLists=(text,chunk)=>{
    const near=(match,past=match.index+match[0].length)=>listGuard.test(text.slice(Math.max(0,match.index-25),match.index))
      ||listGuard.test((match[0]+text.slice(past,past+25)).replace(/\s*$/,' '))
      ||spansList.test(text.slice(Math.max(0,match.index-30),match.index));
    for(const whole of text.matchAll(floorList)){
      const {stop,past}=listKept(text,whole);
      if(stop===null)continue;
      const match={0:text.slice(whole.index,stop),index:whole.index};
      const named=Array.from(match[0].matchAll(new RegExp(ordinals.join('|'),'gu')),m=>m[0]);
      if(near(match,past)||!named.every((name,i)=>name===ordinals[i]))continue;
      const before=candidates.length;add('level_count',1+named.length,null,match,chunk.index);
      if(candidates.length>before)listed.add(candidates[candidates.length-1]);
    }
    for(const match of text.matchAll(groundPlus))if(!near(match))add('level_count',Number(match.groups.n)+1,null,match,chunk.index);
    for(const match of text.matchAll(groundAndOne))if(!near(match))add('level_count',2,null,match,chunk.index);
  };
  // «في كل دور شقتان»: the flats on each floor (unit_count_per_level), read only when
  // nothing else in the clause qualifies it and its sentence has no condition,
  // alternative or exception. The rest of the clause is still read for the plot;
  // its room counts stay questions, since the floor scope may cover them.
  const perFloorFlats=(text,chunk,ctx)=>{
    const found=[];
    for(const re of flatsPerFloor)for(const m of text.matchAll(re)){
      const g=m.groups,start=m.index,end=start+m[0].length;
      if(found.some(f=>start<f.end&&f.start<end))continue;
      if(g.w&&compoundWordCount(text,{index:m.indices.groups.w[0],0:text.slice(m.indices.groups.w[0],end)}))return false;
      const n=g.n?Number(g.n):g.w?bedroomWords[g.w]:g.two?2:1;
      if(!(n>=1))return false;
      found.push({n,start,end,match:m});
    }
    if(!found.length||bounded.test(text)||reachesAcross(ctx.text)||ambiguous.test(blank(text,scopeAll)))return false;
    let rest=chunk[0];
    for(const f of found){add('unit_count_per_level',f.n,null,f.match,chunk.index);rest=rest.slice(0,f.start)+' '.repeat(f.end-f.start)+rest.slice(f.end);}
    scan({0:rest,index:chunk.index},{level:'clause',ctx:{text,cite:chunk[0]},plotOnly:true,cite:chunk[0]});
    return true;
  };
  // Launch test round 3 (L3-14): «كل شقة 3 غرف نوم و3 دورات مياه وصالة 5 × 4 ومطبخ 3.5 × 3» was
  // asked about («العدد في … لدور أو لشقة») though each of its numbers is read: the flat's
  // bedrooms and bathrooms (flatCounts) and its room sizes (roomSizes). A flat's clause with no
  // number left unread is no question.
  const flatClauseRead=chunk=>{
    const flat=flats.find(f=>chunk.index<f.end&&chunk.index+chunk[0].length>f.start);
    if(!flat)return false;
    let rest=chunk[0];
    for(const c of [...flatCounts(brief,[flat]),...roomSizes(brief)]){
      const at=c.evidence?rest.indexOf(c.evidence):-1;
      if(at>=0)rest=rest.slice(0,at)+' '.repeat(c.evidence.length)+rest.slice(at+c.evidence.length);
    }
    const left=normal(rest);
    return !/[0-9]/.test(left)&&left.search(new RegExp(wordBedroom,'u'))<0&&left.search(oneLevel)<0&&left.search(new RegExp(wordLevels,'u'))<0;
  };
  const scan=(chunk,{level='line',ctx=null,plotOnly=false,cite=chunk[0],lists=true}={})=>{
    const text=normal(chunk[0]);
    // A clause of a qualified sentence keeps only plot and floor facts; any other count is asked about.
    let held=false;const heldItems=[];
    const keep=(metric,role)=>{if(!plotOnly||plotMetrics.has(metric))return true;held=true;heldItems.push({metric,role});return false;};
    if(lists)floorLists(text,chunk);
    const wordCounts=[
      ...Array.from(text.matchAll(new RegExp(wordBedroom,'gu')),match=>({metric:'room_count',role:'bedroom',n:bedroomWords[match.groups.word],match})),
      ...Array.from(text.matchAll(oneLevel),match=>({metric:'level_count',n:1,match})),
      ...Array.from(text.matchAll(new RegExp(wordLevels,'gu')),match=>({metric:'level_count',n:bedroomWords[match.groups.word],match,word:true})),
    ];
    // Building target area is a planning budget, not site area. Approximate
    // wording is intentionally reviewable/inferred rather than silently hard.
    const areaPattern=/(?:مساحة\s+(?:المبنى|مبنى(?:\s+المستودع)?)(?:\s+(?:المستهدفة|المغلقة))?|building\s+(?:target\s+)?area)\s*(?:تقارب|قرابة|حوالي|≈|~)?\s*[:=]?\s*(?<n>[0-9]+(?:[,٬][0-9]{3})*(?:\.[0-9]+)?)\s*(?:م(?:تر)?\s*(?:مربع|²)|m²|sqm)(?![\p{L}\p{N}])/giu;
    for(const match of text.matchAll(areaPattern))if(keep('building_target_area_m2'))add('building_target_area_m2',match.groups.n,null,match,chunk.index,'inferred');
    // A comma-grouped measured area such as 5,000 m² is an ordinary
    // thousands separator, not a numeric range/decimal ambiguity. It may stay
    // in the brief without creating a noisy pre-generation question. We do
    // not promote it to a hard requirement unless a supported area phrase
    // matched above; confirmed form values remain the source of truth.
    const groupedMeasuredArea=/[0-9]+(?:[,٬][0-9]{3})+\s*(?:م(?:تر)?\s*(?:مربع|²)|m²|sqm)(?![\p{L}\p{N}])/iu;
    if(!approxPlot&&!plotOnly&&plotWord.test(text)&&approxAll.test(text)&&!ambiguous.test(blank(text,approxAll))&&!wordRange.test(text)){
      approxPlot=true;
      try{scan({0:blank(chunk[0],approxAll),index:chunk.index},{level,ctx,plotOnly:true,cite});}finally{approxPlot=false;}
      questions.push(qualifiedQuestion(text,cite));
      return;
    }
    // FB-46: the sentence is qualified only by ruling-out clauses that hold no number. Said in one
    // clause («فيلا دورين 5 غرف نوم وبدون قبو»), the rest of it is read; its floor list was read above
    // with the clause, so «أرضي وأول بدون مسبح» stays set aside, as on the server. Said in a clause of
    // its own, the other clauses are read whole (below).
    const ruled=wordRange.test(text)?null:ruledOnly(text);
    if(ruled&&clauses(chunk).length===1){
      let kept=chunk[0];for(const m of ruled)kept=kept.slice(0,m.index)+' '.repeat(m[0].length)+kept.slice(m.index+m[0].length);
      scan({0:kept,index:chunk.index},{level,ctx,plotOnly,cite,lists:false});return;
    }
    const ruledIn=piece=>ruled.some(m=>m.index<piece.index-chunk.index+piece[0].length&&piece.index-chunk.index<m.index+m[0].length);
    if((ambiguous.test(text)&&!areaPattern.test(text)&&!groupedMeasuredArea.test(text))||(wordCounts.length&&wordRange.test(text))){
      // Only the qualified sentence is held back; the line's other sentences are still read.
      const parts=level==='line'?sentences(chunk):[];
      if(parts.length>1){for(const part of parts)scan(part,{level:'sentence'});return;}
      // …and in it only the qualified clause: «عمارة من ٣ أدوار على أرض ٢٠×٢٥ متر، في كل دور
      // شقتان» still gives the plot and the floors.
      const pieces=level!=='clause'&&!reachesAcross(text)?clauses(chunk):[];
      if(pieces.length>1){for(const piece of pieces)scan(piece,{level:'clause',ctx:{text,cite:chunk[0]},plotOnly:!ruled||ruledIn(piece)||plotOnly});return;}
      if(perFloorFlats(text,chunk,ctx||{text,cite:chunk[0]}))return;
      if(flatClauseRead(chunk))return;
      if(/[0-9]/.test(text)||wordCounts.length)if(wordCounts.length||quantityHints.some(hint=>hint.test(text)))questions.push(qualifiedQuestion(text,cite));
      return;
    }
    // «٣ أدوار غير الأرضي» and «أرضي + ٣ أدوار» are four floors with the ground floor.
    const groundAfter=/^\s+(?:غير|عدا|ماعدا|بخلاف|فوق)\s+(?:(?:ال)?(?:دور|طابق)\s+)?(?:ال)?ارضي(?![\p{L}\p{N}])/u;
    const groundBefore=/(?:^|[\s،.,])(?:ال)?ارضي\s*(?:\+|و|زائد)\s*$/u;
    const levelCount=(n,match)=>{
      if (match[0].includes('مصمم')) {
        const end = match.index + match[0].length;
        const denied = ENTRY_NEGATED.test(text.slice(Math.max(0, match.index - 18), match.index));
        if ((denied && !kept(text, match.index, end)) || ENTRY_NOT_NEEDED.test(text.slice(end, end + 30))) return;
      }
      if(notTheFloors.test(text.slice(Math.max(0,match.index-12),match.index)))return;
      const after=text.slice(match.index+match[0].length).match(groundAfter);
      // «أرضي و7 أدوار»: the «و» may be read with the count.
      const before=text.slice(0,match.index).match(match[0].startsWith('و')?/(?:^|[\s،.,])و?(?:ال)?ارضي\s*$/u:groundBefore);
      const more=!after&&!before&&text.slice(match.index+match[0].length).match(oneMore);
      if(more)return add('level_count',Number(n)+1,null,{index:match.index,0:text.slice(match.index,match.index+match[0].length+more[0].length)},chunk.index);
      if(!after&&!before)return add('level_count',n,null,match,chunk.index);
      const start=before?match.index-before[0].trimStart().length:match.index;
      const end=match.index+match[0].length+(after?after[0].length:0);
      add('level_count',Number(n)+1,null,{index:start,0:text.slice(start,end)},chunk.index);
    };
    for(const [metric,pattern] of buildingSides)for(const match of text.matchAll(new RegExp(pattern,'gu')))add(metric,match.groups.n,match.groups.u,match,chunk.index);
    for(const match of text.matchAll(new RegExp(buildingPair,'giu'))){
      add('building_width_m',dimensionValue(match.groups.n),match.groups.u,match,chunk.index,'inferred');
      add('building_depth_m',dimensionValue(match.groups.d),match.groups.u,match,chunk.index,'inferred');
    }
    for(const match of text.matchAll(new RegExp(unitlessBuilding,'giu'))){
      if(confirmedPair('المبنى',match))continue;
      const said=chunk[0].slice(match.index,match.index+match[0].length);
      questions.push('أكّد وحدة أبعاد المبنى «'+said+'» وترتيب العرض والعمق، ثم أدخل القيم بالمتر في حقلي المبنى.');
    }
    for(const match of text.matchAll(new RegExp(plotArea,'gu')))
      areas.push({value:Number(match.groups.n.replace(/[,٬]/g,'')),match:{index:match.index,0:match[0]},base:chunk.index});
    for(const [pattern,street] of [[frontage,true],[landFrontage,false]]){
      for(const match of text.matchAll(new RegExp(pattern,'gu'))){
        const quote=chunk[0].substr(match.index,match[0].length);
        if(bounded.test(text)){questions.push('راجع الحد الأدنى أو الأعلى في: «'+chunk[0].trim().slice(0,200)+'». حدّد نوع المتطلب وقيمته قبل التوليد.');continue;}
        // An east or west street runs north–south: that frontage is the plot's depth (z), not its width (x).
        if(/شرقي|غربي/.test(match.groups.side||'')){
          questions.push('الواجهة على الشارع في «'+quote+'» '+(/شرقي/.test(match.groups.side)?'شرقية':'غربية')+'، وطولها يمتد من الشمال إلى الجنوب: أدخله في «عمق الموقع»، والبعد الآخر في «عرض الموقع»، واختر جهة الشارع.');continue;
        }
        add('site_width_m',match.groups.n,match.groups.u,match,chunk.index,street&&!match.groups.side?'inferred':'requested');
      }
    }
    for(const [metric,pattern,role] of patterns){
      for(const match of text.matchAll(new RegExp(pattern,'giu'))){
        if(!keep(metric,role))continue;
        // A minimum dock request must not become an exact count.
        const prefix=text.slice(Math.max(0,match.index-20),match.index);
        const minimum=metric==='dock_count'&&/(?:على\s+الاقل|at\s+least)\s*$/i.test(prefix);
        if(bounded.test(text)&&!minimum&&metric!=='min_rack_group_count'){
          questions.push('راجع الحد الأدنى أو الأعلى في: «'+chunk[0].trim().slice(0,200)+'». حدّد نوع المتطلب وقيمته قبل التوليد.');continue;
        }
        if(metric==='level_count'){levelCount(match.groups.n,match);continue;}
        // Live QA 2026-12-10: «الشارع جنوب الأرض بعرض 15 متر» is the street's width, not the land's.
        if(/^site_(?:width|depth)_m$/.test(metric)&&/شارع(?:\s+[^\s،,.\d]+){0,3}\s+$/u.test(text.slice(Math.max(0,match.index-30),match.index)))continue;
        if(metric==='room_count'&&floorNamed.test(text)){questions.push(qualifiedQuestion('في الدور',chunk[0]));continue;}
        if(metric==='dock_count'&&!minimum)docks.push({n:Number(match.groups.n),side:dockSide(text,match),start:chunk.index+match.index,end:chunk.index+match.index+match[0].length});
        add(minimum?'min_dock_count':metric,match.groups.n,match.groups.u,match,chunk.index,'requested',role);
      }
    }
    for(const {metric,role,n,match,word} of wordCounts){
      if(!keep(metric,role))continue;
      if(floorNamed.test(text)&&metric==='room_count'){questions.push(qualifiedQuestion('في الدور',chunk[0]));continue;}
      if(ambiguous.test(text)||bounded.test(text)||compoundWordCount(text,match)){
        questions.push('راجع العدد المركّب أو الشرط في: «'+chunk[0].trim().slice(0,200)+'». أضف العدد الإجمالي المؤكد في الحقول.');continue;
      }
      if(metric==='level_count'){levelCount(n,match);continue;}
      add(metric,n,null,match,chunk.index,'requested',role);
    }
    // Standalone project-dimension lines, never a room's dimensions or a
    // unitless number. An unlabelled pair still needs explicit order review.
    if(!bounded.test(text)){
      for(const [metric,label] of level==='line'?[['site_width_m','عرض'],['site_depth_m','عمق']]:[]){
        for(const pattern of [
          `^\\s*(?:ال)?${label}\\s*[:=]?\\s*(?<n>${N})\\s*(?<u>${U})\\s*[.،,]?\\s*$`,
          `^\\s*(?<n>${N})\\s*(?<u>${U})\\s+(?:ال)?${label}\\s*[.،,]?\\s*$`,
        ])for(const match of text.matchAll(new RegExp(pattern,'giu')))add(metric,match.groups.n,match.groups.u,match,chunk.index);
      }
      const compact=`^\\s*(?<n>${N})\\s*(?<u>${U})\\s*(?:×|x|في)\\s*(?<d>${N})\\s*(?<du>${U})\\s*[.،,]?\\s*$`;
      for(const match of level==='line'?text.matchAll(new RegExp(compact,'giu')):[]){
        add('site_width_m',match.groups.n,match.groups.u,match,chunk.index,'inferred');
        add('site_depth_m',match.groups.d,match.groups.du,match,chunk.index,'inferred');
      }
      for(const match of text.matchAll(/(?<![\p{L}])و?(?:دورين|دوران|طابقين|طابقان)(?![\p{L}])(?!\s*(?:ال)?(?:مياه|مياة)|\s+(?:علوي|اضافي))/gu))
        if(!spansWord.test(text.slice(Math.max(0,match.index-30),match.index+match[0].length)))levelCount(2,match);
    }
    for(const match of text.matchAll(new RegExp(sitePair,'giu'))){
      add('site_width_m',dimensionValue(match.groups.n),match.groups.u,match,chunk.index,'inferred');
      add('site_depth_m',dimensionValue(match.groups.d),match.groups.u,match,chunk.index,'inferred');
    }
    // لا نفترض المتر لزوج بلا وحدة. تبقى الإجابة المؤكدة إدخالًا مستقلًا من المستخدم.
    for(const match of text.matchAll(new RegExp(unitlessPair,'giu'))){
      if(confirmedPair('الأرض',match))continue;
      const quote=chunk[0].slice(match.index,match.index+match[0].length);
      questions.push('أكّد وحدة أبعاد الموقع «'+quote+'» وترتيب العرض والعمق، ثم أدخل القيم بالمتر في الحقول.');
    }
    // A flat's own bedroom count («كل شقة: … ثلاث غرف نوم») is read for «غرف النوم في الشقة»
    // below (flatCounts), not asked about as a count that may cover the whole building.
    const flatBeds=heldItems.length&&heldItems.every(h=>h.metric==='room_count'&&h.role==='bedroom')
      &&flats.some(f=>chunk.index>=f.start&&chunk.index<f.end);
    // «الأرض ٤٠٠ متر تقريبًا، ٤ غرف نوم»: read again without «تقريبًا», the sentence itself is asked about by its caller.
    if(ctx&&held&&!flatBeds)questions.push(qualifiedQuestion(floorNamed.test(ctx.text)?'في الدور':ctx.text,ctx.cite));
  };
  // The parts of the brief a question was asked about (their counts are not read as sure).
  const asked=[];
  for(const chunk of chunks){const before=questions.length;scan(chunk);if(questions.length>before)asked.push([chunk.index,chunk.index+chunk[0].length]);}
  // The room sizes the brief states, and a flat's own bedroom and bathroom counts (A-1, A-8).
  for(const c of [...roomSizes(brief),...flatCounts(brief,flats)])
    if(!candidates.some(o=>requirementKey(o)===requirementKey(c)))candidates.push(c);
  // FV-1: the building's bedrooms and bathrooms, added up as acs_brief_check._totals adds them
  // («غرفة نوم رئيسية … وثلاث غرف نوم» is 4 bedrooms; «دورة مياه للضيوف … بحمام … بحمامها …
  // وحمامين» 5 bathrooms and WCs). A count that is a minimum, approximate or open is not
  // read as exact: the scan's own reading of it gives way to a question. A floor's own count,
  // a flat's, and a part of the brief already asked about keep what the scan made of them.
  // The scan's own guards (a condition, a bound, a compound number) decide a numbered
  // group read alone; this adds what is named beside it, and the bathrooms.
  for(const t of roomTotals(brief)){
    if(t.flat_scope) {
      // The quick form accepts a building total or one common value per unit.
      // Keep unequal counts in the original brief for the per-flat review.
      for(let i=candidates.length-1;i>=0;i--) {
        const c=candidates[i];
        if(c.metric==='room_count'&&c.role===t.family&&c.source_span?.start>=t.source_span.start
            &&c.source_span.end<=t.source_span.end)candidates.splice(i,1);
      }
      continue;
    }
    if(t.level!==null||t.said||flats.some(f=>f.start<t.at.end&&t.at.start<f.end))continue;
    const role=t.family,own=candidates.filter(c=>c.metric==='room_count'&&c.role===role&&!Number.isInteger(c.level));
    const askedHere=asked.some(([a,b])=>a<t.at.end&&t.at.start<b);
    if(t.bound){
      // Open: a bedroom named elsewhere may be one of the group or one more.
      if(!own.length)continue;
      for(const c of own)candidates.splice(candidates.indexOf(c),1);
      if(!askedHere)questions.push('راجع '+t.label+': يذكر وصفك «'+t.evidence+'»، وغرفًا أخرى قد تكون منها أو زائدة عليها. اكتب العدد الإجمالي المؤكد في الحقول.');
      continue;
    }
    if((role==='bedroom'&&t.plain)||own.some(c=>c.expected===t.expected))continue;
    for(const c of own)candidates.splice(candidates.indexOf(c),1);
    if(askedHere)continue;
    candidates.push({id:'text-'+t.source_span.start+'-room_count',metric:'room_count',role,expected:t.expected,source:'requested',
      source_id:'brief:text',evidence:t.evidence,source_span:{...t.source_span},confirmed:false});
  }
  // «4 أرصفة استلام … و4 أرصفة صادر» are two groups of one building: their sum is
  // the dock total, read as an inference to confirm. A count without a side keeps
  // its own reading (a repeated «عدد الأرصفة ٤؛ ٤ أرصفة» is one fact).
  // «تحميل» alone is the shipping side beside a receiving count and no shipping one.
  const loadSide=docks.some(d=>d.side==='in')&&!docks.some(d=>d.side==='out')?'out':null;
  for(const d of docks)if(d.side==='load')d.side=loadSide;
  const sided=[...new Map(docks.filter(d=>d.side).map(d=>[d.side+':'+d.n,d])).values()];
  if(!docks.some(d=>!d.side)&&new Set(sided.map(d=>d.side)).size===2&&sided.every(d=>Number.isInteger(d.n))){
    const start=Math.min(...sided.map(d=>d.start)),end=Math.max(...sided.map(d=>d.end));
    for(let i=candidates.length-1;i>=0;i--)if(candidates[i].metric==='dock_count')candidates.splice(i,1);
    const span={start:cp(brief.slice(0,start)),end:cp(brief.slice(0,end))};
    candidates.push({id:'text-'+span.start+'-dock_count',metric:'dock_count',expected:sided.reduce((s,d)=>s+d.n,0),
      source:'inferred',source_id:'brief:text',evidence:brief.slice(start,end),source_span:span,confirmed:false});
  }
  // «اجعل الأرضي والأول مسكنًا واحدًا … وخصص الدور الثاني لشقة» lists the floors of
  // one dwelling, not the building: a list below a floor named elsewhere is no count.
  // «بدون دور ثالث» names no floor of the building (FB-04 round 2, acs_brief_check._floor_lists).
  const named=plainMap(brief).low;
  const highest=Math.max(-1,...Array.from(named.matchAll(namedFloor)).filter(m=>!saidState(named,m.index,m.index+m[0].length)).map(m=>ordinals.indexOf(m.groups.o)));
  for(const c of listed)if(c.expected<highest+2)candidates.splice(candidates.indexOf(c),1);
  // The brief's opening names the building («برج سكني 46 دور … وفيلا معلقة من 3 أدوار»): a
  // floor count said there is the building's, over any other in its first sentence (_levels).
  const endOf=re=>{const m=re.exec(brief);return cp(brief.slice(0,m?m.index:brief.length));};
  const leadEnd=endOf(/[،,:؛;\n]|(?<![0-9٠-٩])\.|\.(?![0-9٠-٩])/u),firstEnd=endOf(/[\n؟!?]|(?<![0-9٠-٩])\.|\.(?![0-9٠-٩])/u);
  // A count the opening states but leaves as a question is not replaced by a later one.
  const leadLevels=new Set(levelsAt.filter(c=>c.start<leadEnd).map(c=>c.expected));
  const leadSays=/(?<!(?:ارتفاع|كل)\s*)(?<![\p{L}\p{N}.])(?:[0-9]+\s*(?:ادوار|طوابق|دور|طابق)|و?(?:دورين|طابقين)|(?:دور|طابق)\s+واحد)(?![\p{L}])/u
    .test(normal(Array.from(brief).slice(0,leadEnd).join('')));
  if(leadLevels.size===1||(!leadLevels.size&&leadSays))for(let i=candidates.length-1;i>=0;i--){
    const c=candidates[i];
    if(c.metric==='level_count'&&!leadLevels.has(c.expected)&&c.source_span.start<firstEnd)candidates.splice(i,1);
  }
  // B11: a deed's four sides (deedSides) make the plot when its opposite sides are equal;
  // otherwise the rectangle inside it is read for the owner to confirm, its assumption said.
  const deed=deedSides(brief);
  if(deed&&!candidates.some(c=>c.metric==='site_width_m'||c.metric==='site_depth_m')){
    const at=brief.indexOf(deed.evidence),span={start:cp(brief.slice(0,at)),end:cp(brief.slice(0,at+deed.evidence.length))};
    const exact=deed.rectangle&&!TRAPEZOID.test(plainMap(brief).low);
    for(const [metric,expected] of [['site_width_m',deed.plot[0]],['site_depth_m',deed.plot[1]]])
      candidates.push({id:'text-'+span.start+'-'+metric,metric,expected,source:exact?'requested':'inferred',source_id:'brief:text',
        evidence:deed.evidence,source_span:{...span},confirmed:false});
    if(!exact)questions.push(plotNotice(deed.inner_m2,deed.area_m2,deed.area_said)+' أكّد عرض الأرض وعمقها قبل المتابعة.');
  }
  // The plot's stated area checks width × depth, or supplies the one side not written.
  // landArea reads it with its limit; a land it does not read (an irregular one) is checked as before.
  const stated=[...new Set(areas.map(a=>a.value))],land=landArea(brief);
  let siteArea=null;
  if(land){
    const one=metric=>{const v=[...new Set(candidates.filter(c=>c.metric===metric).map(c=>c.expected))];return v.length===1?v[0]:null;};
    const w=one('site_width_m'),d=one('site_depth_m'),{value,max,bound,evidence}=land;
    if(bound!=='max'&&bound!=='min')siteArea={value,evidence,...(max!==null?{max}:{}),...(bound?{bound}:{})};
    if(w&&d){
      if(landUnlike(land,w*d))questions.push('مساحة الأرض في الوصف ('+landShown(land)+') لا تساوي العرض × العمق ('+w+' × '+d+' = '+landNumber(w*d)+' م²). راجع الأبعاد قبل التأكيد.');
      else if(siteArea&&bound!=='about')siteArea.matches=true;
    }else if((w||d)&&!bound&&max===null){      // up to a limit, the other side is not known
      const other=Math.round(value/(w||d)*100)/100;
      if(other>0&&Math.abs(other*(w||d)-value)<=value*0.005)add(w?'site_depth_m':'site_width_m',other,null,{index:brief.indexOf(evidence),0:evidence},0,'inferred');
    }
  }else if(stated.length>1)questions.push('وردت مساحة الأرض بأكثر من قيمة ('+stated.join(' و')+' م²). وضّح المساحة المقصودة.');
  else if(stated.length===1){
    const area=stated[0],fact=areas[0],one=metric=>{const v=[...new Set(candidates.filter(c=>c.metric===metric).map(c=>c.expected))];return v.length===1?v[0]:null;};
    const w=one('site_width_m'),d=one('site_depth_m'),start=fact.base+fact.match.index;
    siteArea={value:area,evidence:brief.slice(start,start+fact.match[0].length)};
    if(w&&d){
      if(Math.abs(w*d-area)>Math.max(0.5,area*0.01))questions.push('مساحة الأرض في الوصف ('+area+' م²) لا تساوي العرض × العمق ('+w+' × '+d+' = '+Math.round(w*d*100)/100+' م²). راجع الأبعاد قبل التأكيد.');
      else siteArea.matches=true;
    }else if(w||d){
      const other=Math.round(area/(w||d)*100)/100;
      if(other>0&&Math.abs(other*(w||d)-area)<=area*0.005)add(w?'site_depth_m':'site_width_m',other,null,fact.match,fact.base,'inferred');
    }
  }
  if(candidates.length>100)throw new Error('الوصف يحتوي متطلبات أكثر من الحد المسموح. اختصره قبل المتابعة.');
  // FB-04 round 2: what the owner's words leave unclear is asked, free, before any paid call.
  for(const item of unclearItems(brief))questions.push(unclearQuestion(item));
  return {candidates,questions:[...new Set(questions)],...(siteArea?{site_area_m2:siteArea}:{})};
}
/** The flats ``brief`` puts on every floor («يحتوي كل دور على 3 شقق»), {n, evidence}, or null. */
export function flatsEachFloor(brief){
  const said=analyzeBrief(String(brief??'')).candidates.filter(c=>c.metric==='unit_count_per_level');
  return said.length===1?{n:said[0].expected,evidence:said[0].evidence}:null;
}

// One stated room size typed in the table or read from the brief: its kind, its two
// sides (the brief's own basis when they are the brief's size), count and area.
function sizeRow(r, analysis, type) {
  const role = String(r.role || '').trim();
  if (!Object.hasOwn(SIZE_LABELS, role)) throw new Error('اختر نوع الغرفة لمقاسها (' + (SIZE_HINT[type] || SIZE_HINT.residential) + ').');
  const typed = Array.isArray(r.sides) && r.sides.length === 2 ? {sides: r.sides.map(Number), basis: r.basis === 'centreline' ? 'centreline' : 'clear'}
    : parseSize(r.expected);
  if (!typed) throw new Error('اكتب مقاس ' + SIZE_LABELS[role] + ' بالعرض × العمق بالمتر، مثل 5 × 4.');
  if (!typed.sides.every(v => Number.isFinite(v) && v >= 0.5 && v <= 60)) throw new Error('مقاس ' + SIZE_LABELS[role] + ': كل ضلع من 0.5 إلى 60 م.');
  const said = analysis.candidates.find(c => c.metric === SIZE_METRIC && c.role === role
    && c.sides[0] === typed.sides[0] && c.sides[1] === typed.sides[1]);
  Object.assign(r, {role, family: role === 'master_bedroom' ? 'bedroom' : role, master: role === 'master_bedroom',
    sides: typed.sides, basis: said?.basis || typed.basis,
    count: Number.isInteger(r.count) && r.count > 0 ? r.count : said?.count || 1,
    expected: Math.round(typed.sides[0] * typed.sides[1] * 100) / 100});
  if (Number.isInteger(said?.level)) r.level = said.level;
  if (said?.bound === 'min') r.bound = 'min';     // «لا يقل عن 3 × 3» kept as the brief said it (FB-47)
  if (!r.master) delete r.master;
  return r;
}

// ── the land's area (2026-12-24) ────────────────────────────────────────────
// «مساحة الأرض: 300 متر مربع»، «أرض 300 م² قابلة للزيادة إلى 400»: the area said and its limit, read
// as acs_brief_check._land_spans reads them (the patterns' text is the same; "land" of
// tests/remediation/fixtures/brief_check/land_and_flats.json holds both readers to the same cases).
const landRe=(...parts)=>new RegExp(parts.join('').replace(/\[\\w\]|\\w/g,'[\\p{L}\\p{N}_]').replace('[^\\W\\d]','[\\p{L}_]').replace(/\?P</g,'?<'),'gu');
const LAND_N=String.raw`\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?`;
const LAND_M2=String.raw`(?:م\s*[2²]|(?:م|متر|مترا)\s*مربع(?:ا|ه)?|مترمربع|m[2²]|sqm)(?!\w)`;
const LAND_UNIT='(?:'+LAND_M2+String.raw`|(?:متر|مترا|م)(?!\w)(?!\s*(?:[×xX*]|في\s|طول|عرض|واجهه\s*[×xX*])))`;
const LAND_NOUN=String.raw`(?:(?:ال|لل)ارض|ارض(?:ي|نا)?|(?:ال|لل)قطعه(?:\s+الارض)?|ل?قطعه\s+(?:ال)?ارض|(?:ال|لل)موقع)(?!\w)`;
const LAND_KIND='(?:ال)?(?:سكنيه|تجاريه|استثماريه|صناعيه|زراعيه|زاويه|ركنيه|مستطيله|مربعه|منتظمه|مستويه|فضاء|بيضاء|خام|صغيره'
  +'|كبيره|واسعه|متوسطه|مطوره|مبدئيه|اوليه|اجماليه|كليه|كامله|حاليه|تقريبيه|متوقعه|مطلوبه|متاحه|متوفره|مقترحه'
  +'|موجوده|شماليه|جنوبيه|شرقيه|غربيه)';
const LAND_GAP=String.raw`(?:\s+(?:`+LAND_KIND+String.raw`|(?:ال|لل)(?:فيلا|مشروع|عماره|بيت|منزل|مستودع|مصنع|استراحه|مجمع)`
  +String.raw`|راس\s+بلك|(?:(?:حسب|وفق|بحسب|في)\s+|ب)?(?:ال)?صك`
  +String.raw`|(?:في|ب)\s*(?:(?:ال)?(?:رياض|جده|مكه|مدينه|دمام|خبر|طائف|ابها|تبوك|بريده|حائل|جبيل)|(?:حي|مدينه)\s+[^\W\d]+)`
  +String.raw`|علي\s+شارع(?:ين)?(?:\s+(?:واحد|رئيسي|تجاري|داخلي|شمالي|جنوبي|شرقي|غربي))?`
  +String.raw`(?:\s+(?:ب?عرض(?:ه)?\s+)?\d+(?:\.\d+)?\s*(?:م|متر))?)(?!\w)){0,4}`;
const LAND_TOP=String.raw`(?:(?:و?ا?لا|و?ب?ما\s+لا)\s+(?:تزيد|يزيد|تتجاوز|يتجاوز|تتعدي|يتعدي)(?:\s+مساحتها)?\s*(?:عن|علي)?`
  +String.raw`|ب?(?:ال)?حد(?:ها)?\s+(?:ال)?(?:اقصي|اعلي)\s*[:=]?|(?:ال)?قصوي\s*[:=]?|حتي|اقل\s+من)`;
const LAND_LOW=String.raw`(?:(?:و?ا?لا|و?ب?ما\s+لا)\s+(?:تقل|يقل)(?:\s+مساحتها)?\s*(?:عن)?|ب?(?:ال)?حد(?:ها)?\s+(?:ال)?ادني\s*[:=]?`
  +String.raw`|(?:اكثر|اكبر)\s+من|(?:تزيد|يزيد)\s+(?:عن|علي)|تتجاوز)`;
const LAND_NEAR=String.raw`(?:نحو|حوالي|قرابه|تقريبا|(?:في\s+|ب)?حدود|(?:ما\s+)?[يت]قارب|تقدر\s+ب)`;
const LAND_VALUE=String.raw`\s*(?:هي|تكون|تساوي|تبلغ|بلغت|(?P<to>الي|لتصبح|لتكون))?\s*[:=(–—-]?\s*(?:(?P<top>`+LAND_TOP+')|(?P<low>'
  +LAND_LOW+')|(?P<near>'+LAND_NEAR+String.raw`))?\s*(?:ب\s*)?(?:(?:ما\s+)?بين\s+(?P<between>`+LAND_N+String.raw`)\s*(?:`
  +LAND_UNIT+String.raw`\s*)?و\s*|(?:من\s+)?(?P<lo>`+LAND_N+String.raw`)\s*(?:`+LAND_UNIT+String.raw`\s*)?(?:الي|حتي|[-–—]`
  +String.raw`|قابله\s+للزياده\s+(?:الي|حتي)|و?لا\s+(?:تزيد|تتجاوز)\s+(?:عن|علي))\s*)?(?P<n>`+LAND_N+String.raw`)\s*`;
const LAND_SAID=[
  landRe(String.raw`(?<![\w])[وب]?(?:ال)?مساحه\s+(?:`,LAND_KIND,String.raw`\s+){0,2}`,LAND_NOUN,LAND_GAP,LAND_VALUE,LAND_UNIT),
  landRe(String.raw`(?<![\w])(?P<noun>[وب]?`,LAND_NOUN,')',LAND_GAP,String.raw`\s*[:،,(]?\s*(?:و|ب|ذات\s+)?(?:ال)?مساح(?:تها|ه)(?:\s+`,
    LAND_KIND,String.raw`|\s+(?:ال)?صك)?`,LAND_VALUE,LAND_UNIT),
  landRe(String.raw`(?<![\w])(?P<noun>[وب]?`,LAND_NOUN,')',LAND_GAP,LAND_VALUE,LAND_M2),
];
const LAND_TO=String.raw`\s*(?:الي|حتي|لحد|ل)\s*(?:حد\s+(?:اقصي|اعلي)\s*)?(?:نحو\s+|حوالي\s+)?`;
const LAND_LIMIT_N='(?P<n>'+LAND_N+String.raw`)(?:\s*`+LAND_UNIT+String.raw`|(?!\w)(?=\s*(?:$|[\n.،,؛;:)!؟?]|[كب]حد\s|علي\s+الاكثر`
  +'|عند|اذا|حسب)))';
const LAND_MORE='(?:زياده|رفع|توسيع|توسعه|تكبير)';
const LAND_LIMITS=[
  [String.raw`[وب]?(?:`+LAND_MORE+String.raw`|(?:ان\s+)?(?:تزيد|تصل|ترتفع))\s+(?:مساحه\s+)?`+LAND_NOUN+LAND_GAP+LAND_TO,true],
  [String.raw`و?(?:ا?لا|بحيث\s+لا)\s+(?:تزيد|تتجاوز|تتعدي)\s+مساحه\s+`+LAND_NOUN+LAND_GAP+String.raw`\s*(?:عن|علي)?\s*`,true],
  [String.raw`و?(?:ال)?(?:حد\s+(?:ال)?(?:اقصي|اعلي)|اقصي|اكبر|اعلي)\s+(?:ل)?مساحه\s+`+LAND_NOUN+LAND_GAP+String.raw`\s*(?:هو|هي)?\s*[:=]?\s*`,true],
  [String.raw`و?ا?لا\s+تقل\s+مساحه\s+`+LAND_NOUN+LAND_GAP+String.raw`\s*(?:عن)?\s*`,false],
  [String.raw`و?(?:ال)?(?:حد\s+(?:ال)?ادني|اقل)\s+(?:ل)?مساحه\s+`+LAND_NOUN+LAND_GAP+String.raw`\s*(?:هو|هي)?\s*[:=]?\s*`,false],
].map(([p,top])=>[landRe(String.raw`(?<![\w])`,p,LAND_LIMIT_N),top]);
const landAt=(...parts)=>new RegExp(landRe(...parts).source,'yu');
const LAND_THEN=landAt(String.raw`[\s()،,.؛]*(?:(?:و|مع|علي\s+ان|و?لكن)\s*)?(?:(?:يمكن|ممكن|يسمح|نقبل|اقبل|امكانيه|احتمال|قد)\s+)?(?:(?:`,
  '[بل]?(?:زيادتها|رفعها|توسيعها|توسعتها|تكبيرها|الزياده|التوسع)|',LAND_MORE,String.raw`\s+(?:هذه\s+)?المساحه`,
  String.raw`|(?:هي\s+)?(?:ال)?قابله\s+لل?(?:زياده|توسع|توسعه|توسيع|تمديد|رفع)|(?:ان\s+)?(?:تزيد|تزداد|تصل|ترتفع))(?:\s+المساحه)?`,
  LAND_TO,String.raw`|[وب]?(?:ال)?حد(?:ها)?\s+(?:ال)?(?:اقصي|اعلي)\s*(?:هو|لها)?\s*[:=]?\s*`,
  String.raw`|(?:ب?ما\s+)?لا\s+(?:تزيد|يزيد|تتجاوز|يتجاوز)\s*(?:عن|علي)?\s*)`,LAND_LIMIT_N);
const LAND_AFTER=[['top',landAt(String.raw`\s*[(،,]?\s*(?:[كب]?حد\s+(?:اقصي|اعلي)|علي\s+الاكثر|فاقل|او\s+اقل)(?!\w)`)],
  ['low',landAt(String.raw`\s*[(،,]?\s*(?:[كب]?حد\s+ادني|علي\s+الاقل|فاكثر|او\s+اكثر)(?!\w)`)],
  ['near',landAt(String.raw`\s*\(?\s*تقريبا(?!\w)`)]];
const LAND_NOT_AFTER=landAt(String.raw`\s*(?:(?:او|ام|/)\s*(?:نحو\s+|حوالي\s+)?\d|لكل(?!\w)|لل(?:وحده|واحده|قطعه)(?!\w))`);
const landIn=(...parts)=>new RegExp(landRe(...parts).source,'u');
const LAND_NOT_BEFORE=landIn(String.raw`(?<![\w])(?:`,LAND_MORE,'|تقليل|تقليص|انقاص|خصم|نصف|ربع|ثلث|باقي|بقيه|من|جوار|بجوار|بجانب|جنب|بجنب|قرب|خلف',
  String.raw`|امام|مقابل|[يت]جاور|[يت]طل\s+علي|و?(?:ليس|ليست|لا|ما|مو|مب|بدون|بلا)(?:\s+(?!و)[^\s،.؛:]+)?)\s+$`);
const LAND_STEP=landIn(String.raw`(?<![\w])[وف]?(?:زد|زيد|زود|اضف|ضف|كبر|وسع|قلل|انقص|صغر)\s+$`);
const LAND_FLOORS=landAt(String.raw`\s*[،,]?\s*و\s*(?:ال)?(?:(?:دور|طابق)\s+)?(?:ال)?(?:اول|ثاني|علوي)`);
const LAND_UNEVEN=landIn(String.raw`(?<![\w])[وبفل]?(?:ال|ل)?(?:ارض|قطعه)\S*\s+(?:[^\s.،؛:]+\s+){0,2}?(?:شبه\s+منحرف|غير\s+منتظم|علي\s+شكل`,
  '|مشطوف|(?:ال)?مثلث|(?:ال)?(?:دائري|بيضاوي|بيضوي)|حرف)',
  String.raw`|(?<![\w])[وب]?(?:ال)?(?:ارض(?:ين|ان)|قطعت(?:ين|ان|ي)|(?:ارض|قطعه)\s+(?:ال)?(?:اولي|ثانيه|اخري))(?!\w)`);
const LAND_CLAUSE=/[.،,؛;:()\n](?!\d)|(?<!\d)[.,](?=\d)/gu;
const LAND_SIDES=['عرض','(?:عمق|طول)'].map(side=>landIn(String.raw`(?<![\w])[وب]?`,side,
  String.raw`\s+(?:ال)?(?:ارض|قطعه|موقع)\s*[:=]?\s*\d+(?:\.\d+)?\s*(?:م|متر|مترا)(?!\w)`));
// ``low`` with each run of white space as one mark, and the place in it each mark came from (acs_brief_check._tight).
function tight(low){
  const at=[];let text='',last=0;
  for(const m of low.matchAll(/\s{2,}/gu)){
    text+=low.slice(last,m.index)+(m[0].includes('\n')?'\n':' ');
    for(let i=last;i<=m.index;i++)at.push(i);
    last=m.index+m[0].length;
  }
  for(let i=last;i<low.length;i++)at.push(i);
  return {text:text+low.slice(last),at};
}
function landSpans(loose){
  const {text,at}=tight(loose),land=landSaid(text);
  return land&&{...land,start:at[land.start],end:at[land.end-1]+1};
}
function landSaid(low){
  if(LAND_UNEVEN.test(low)||LAND_SIDES.every(side=>side.test(low)))return null;
  const number=text=>Number(text.replaceAll(',',''));
  const clause=at=>{let from=0;for(const m of low.slice(0,at).matchAll(LAND_CLAUSE))from=m.index+m[0].length;return low.slice(from,at);};
  const at=(re,pos)=>{re.lastIndex=pos;return re.exec(low);};
  const free=(a,b,taken)=>!taken.some(([s,e])=>s<b&&a<e);
  const count=(ch,a,b)=>low.slice(a,b).split(ch).length-1;
  const said={exact:new Set(),near:new Set(),top:new Set(),low:new Set()},spans=[],blocked=[];
  let first=null,base=null;
  for(const [pattern,top] of LAND_LIMITS)for(const m of low.matchAll(pattern)){
    const start=m.index,end=start+m[0].length;blocked.push([start,end]);
    if(!free(start,end,spans)||LAND_NOT_BEFORE.test(clause(start)))continue;
    said[top?'top':'low'].add(number(m.groups.n));spans.push([start,end]);first??=[start,end];
  }
  for(const [index,pattern] of LAND_SAID.entries())for(const m of low.matchAll(pattern)){
    const g=m.groups,start=m.index,before=clause(start);let end=start+m[0].length;
    if(!free(start,end,[...spans,...blocked])||LAND_NOT_BEFORE.test(before)||at(LAND_NOT_AFTER,end)||LAND_STEP.test(before)&&!g.to)continue;
    if(index){
      const noun=g.noun.replace(/^[وب]+/u,''),opens=!/[^ \t\-•*]/u.test(before),mine=noun==='ارضي'||noun==='ارضنا';
      if(noun.startsWith('لل')||noun.includes('موقع')||noun.startsWith('ال')&&!opens
        ||mine&&(index===2||!(opens||/(?:علي|عندي|لدي|عندنا|لدينا)\s+$/u.test(before)))
        ||!opens&&/[،,](?!\d)/u.test(m[0].slice(g.noun.length)))continue;
    }else if(/\sارضي\s/u.test(m[0])&&at(LAND_FLOORS,end))continue;
    let how=['top','low','near'].find(k=>g[k]);
    const value=number(g.n),lo=g.lo??g.between;
    let then=at(LAND_THEN,end);
    if(then&&(lo!==undefined||how==='top'||number(then.groups.n)<value))then=null;
    if(!then&&!how&&lo===undefined)for(const [k,re] of LAND_AFTER){const after=at(re,end);if(after){how=k;end+=after[0].length;break;}}
    if(then){said.top.add(number(then.groups.n));end+=then[0].length;}
    if(lo!==undefined){
      if(how&&how!=='low'||number(lo)>=value)return null;
      said.low.add(number(lo));said.top.add(value);
    }else said[how||'exact'].add(value);
    if(low[end]===')'&&count('(',start,end)>count(')',start,end))end++;
    if(!base||start<base[0])base=[start,end];
    spans.push([start,end]);
  }
  const {exact,near}=said,only=exact.size?exact:near;
  if(!spans.length||only.size>1||said.top.size>1||said.low.size>1)return null;
  let [value,max,least]=[only,said.top,said.low].map(s=>s.size?[...s][0]:null),bound=value!==null&&!exact.size?'about':null;
  if(value===null){
    if(least!==null){value=least;bound=max!==null?'range':'min';}else{value=max;bound='max';max=null;}
  }else if(least!==null&&least>value)return null;
  if(max!==null&&max<value||![value,max??value].every(v=>v>=20&&v<=1000000))return null;
  const [start,end]=base||first;
  return {value,max:max===value?null:max,bound,start:start+(low[start]==='و'?1:0),end};
}
const landNumber=v=>String(Math.round(v*100)/100);
// acs_brief_check.land_shown.
function landShown({value,max=null,bound=null}){
  const n=landNumber(value)+' م²';
  if(bound==='range')return 'من '+landNumber(value)+' إلى '+landNumber(max)+' م²';
  if(bound==='max'||bound==='min')return (bound==='max'?'لا تزيد عن ':'لا تقل عن ')+n;
  return (bound==='about'?'نحو ':'')+n+(max===null?'':'، ويمكن زيادتها إلى '+landNumber(max)+' م² كحد أقصى');
}
/** What ``brief``'s own words say of the land's area, or null: {value, max, bound, evidence}
 *  (acs_brief_check.land_area). bound: null, 'about' («نحو 300 م²»), 'range', 'max' or 'min'. */
export function landArea(brief){
  let text=String(brief??'');
  const cut=DECISION_LINE.exec(text);if(cut)text=text.slice(0,cut.index);
  const {low,where}=plainMap(text),form=/^[ \t]*نوع المشروع[ \t]*:/mu.exec(low),land=landSpans(form?low.slice(0,form.index):low);
  if(!land)return null;
  const {start,end,...said}=land;
  return {...said,evidence:Array.from(text).slice(where[start],where[end-1]+1).join('').trim()};
}
// acs_brief_check.land_accepts: 1 % of the area said, at least 0.5 m²; a limit takes 0.5 m² for sides rounded to the centimetre.
export function landAccepts({value,max=null,bound=null},area){
  const slack=Math.max(0.5,value*0.01);
  if(bound==='max')return area>value+0.5?'over':'ok';
  if(area<value-slack)return 'under';
  if(max!==null)return area>max+0.5?'over':'ok';
  return bound!=='min'&&area>value+slack?'over':'ok';
}
// An approximate area («نحو 300 م²») is contradicted only over its limit.
export function landUnlike(land,area){
  const state=landAccepts(land,area);
  return state!=='ok'&&!(land.bound==='about'&&(state==='under'||(land.max??null)===null));
}
// acs_brief_check.land_conflict: both sides typed whose area is not the land's.
function landConflict(brief,width,depth,before){
  const land=landArea(brief);if(!land||!landUnlike(land,width*depth))return null;
  const area=Math.round(width*depth*100)/100;
  const limit=land.max!==null&&!plainMap(land.evidence).low.replaceAll(',','').includes(landNumber(land.max))?' (حتى '+landNumber(land.max)+' م²)':'';
  return 'تعارض بين الوصف والحقول في مساحة الأرض: الوصف يذكر «'+land.evidence+'»'+limit+' والحقول عرض الأرض '+landNumber(width)+' م وعمق الأرض '
    +landNumber(depth)+' م، أي '+landNumber(area)+' م². صحّح أحدهما قبل '+before+'.';
}

// Live 2026-12-11: «على أرض 25 في 30» while the step ١ fields still held 20 × 25 from the
// project's last plan; the confirmation held 20 × 25 and said nothing of the brief's plot.
// The fields must be the plot the brief says, in either order: «أرض 20 × 30 م»
// in its own unit (the designer's path does not hold that pair, since its order is read,
// not said), and a plot said with no unit, which analyzeBrief asks about and the fields
// answer, in metres or in feet. Anything else is refused, naming the brief's words and the
// fields' numbers. acs_brief_check.plot_conflict refuses the same on the server.
const PLOT_TOL=0.05;
function briefPlots(brief){
  const out=[];
  for(const chunk of String(brief??'').matchAll(/[^\n؛;!?؟]+/gu)){
    const text=normal(chunk[0]),quote=m=>chunk[0].slice(m.index,m.index+m[0].length).trim();
    for(const m of text.matchAll(new RegExp(sitePair,'giu'))){
      const sides=[dimensionValue(m.groups.n),dimensionValue(m.groups.d)].map(v=>Math.round(v*factor(m.groups.u)*100)/100);
      if(sides.every(v=>v>=2&&v<=1000))out.push({readings:[sides],quote:quote(m)});
    }
    for(const m of text.matchAll(new RegExp(unitlessPair,'giu'))){
      // «أرض 60 في 80 قدم»: in feet (acs_brief_check._plot reads it so); no unit: metres or feet.
      const sides=[dimensionValue(m.groups.n),dimensionValue(m.groups.d)],inFeet=sides.map(v=>Math.round(v*FOOT_M*100)/100);
      const feet=FEET.exec(text.slice(m.index+m[0].length));
      if(sides.every(v=>v>=2&&v<=1000))out.push({readings:feet?[inFeet]:[sides,inFeet],
        quote:feet?chunk[0].slice(m.index,m.index+m[0].length+feet[0].length).trim():quote(m)});
    }
  }
  return out;
}
// A brief that gives the land by its area alone is met by both sides together (landConflict).
export function plotConflict(brief,width,depth,before){
  const words={site_width_m:'عرض الأرض',site_depth_m:'عمق الأرض'};
  const typed=[['site_width_m',width],['site_depth_m',depth]].filter(([,v])=>typeof v==='number'&&Number.isFinite(v)&&v>0);
  if(!typed.length)return null;
  const values=typed.map(([,v])=>v).sort((a,b)=>a-b);
  const shown=typed.map(([m,v])=>words[m]+' '+v+' م').join(' و');
  const fits=sides=>{
    const s=[...sides].sort((a,b)=>a-b);
    return values.length===2?values.every((v,i)=>Math.abs(v-s[i])<=PLOT_TOL):s.some(x=>Math.abs(x-values[0])<=PLOT_TOL);
  };
  const plots=briefPlots(brief);
  if(typed.length===2&&!plots.length&&!deedSides(brief))return landConflict(brief,width,depth,before);
  for(const plot of plots){
    if(!plot.readings.some(fits))
      return 'تعارض بين الوصف والحقول في أبعاد الأرض: الوصف يذكر «'+plot.quote+'» والحقول '+shown+'. صحّح أحدهما قبل '+before+'.';
    // One side alone leaves the brief's plot read (metres for a pair with no unit): only a
    // side that fits the pair in feet alone asks for both (acs_brief_check.plot_conflict).
    if(values.length===1&&!fits(plot.readings[0]))
      return 'الوصف يذكر أبعاد الأرض «'+plot.quote+'» وفي الحقول '+shown+' وحده. اكتب العرض والعمق كليهما بالمتر قبل '+before+'.';
  }
  return null;
}

const UNHELD='ذكر وصفك ما ليس في الخانات ولا في جدول المتطلبات: ';
const UNHELD_END='. يصل وصفك كاملًا مع الطلب، وقد نسألك عن هذه الأرقام في المراجعة إن اختلف التصميم عنها. ولنلتزم بها من البداية اكتبها هناك.';
export function unheldText(said,told=''){
  const named=new Map();   // «عرض المبنى وعمق المبنى («12 × 12 م»)»: one sentence of his for both
  for(const [label,words] of said){const key=[...words].join('، ');named.set(key,[...(named.get(key)||[]),label.replace(/ \(م²?\)$/,'')]);}
  const list=[...named].map(([words,labels])=>labels.join(' و')+' ('+words+')').join('، ');
  return told.startsWith(UNHELD)?told.replace(UNHELD_END,()=>'، '+list+UNHELD_END):UNHELD+list+UNHELD_END;
}
export const isUnheld=text=>text.startsWith(UNHELD);

// ``doubts`` (a list): what the words seem to say against the boxes and the table is kept there, said
// once in the confirmation, and the boxes win (design-start.mjs quickDoubts); without it, thrown.
// ``unheldText``: the sentence for the numbers no box holds, {name: his words}. Added to ``told`` when he has one already.
// ``home`` (the quick start; residential-options.mjs home): the bedrooms and bathrooms of his villa's or flat's
// boxes, {villa, bedroom, bathroom}, so a count that stands there is not said to be missing.
export function buildBriefProgram(input,doubts=null,home=null) {
  const doubt=(message,code)=>{if(!doubts)throw Object.assign(new Error(message),code?{code}:{});if(!doubts.includes(message))doubts.push(message);};
  const text=input.brief?.trim();
  if(!text)throw new Error('اكتب وصف المشروع أولًا.');
  if(cp(text)>58000)throw new Error('الوصف يتجاوز الحد المسموح.');
  if(!['residential','warehouse'].includes(input.type))throw new Error('اختر نوع المشروع.');
  // siteOptional: an uploaded plan read from its own dimensions (or one known length)
  // needs no plot size; an empty width or depth is then left out, not refused.
  const blank=value=>value===undefined||value===null||String(value).trim()==='';
  const analysis=analyzeBrief(text), values=[
    ...[['site_width_m',input.width],['site_depth_m',input.depth]].filter(([,value])=>!(input.siteOptional===true&&blank(value)))
      .map(([metric,expected])=>({metric,expected})),
    {metric:'level_count',expected:input.levels},
    // Optional: the building's own size. Empty means the building fills the land.
    ...[['building_width_m',input.buildingWidth],['building_depth_m',input.buildingDepth]]
      .filter(([,value])=>value!==undefined&&value!==null&&String(value).trim()!=='').map(([metric,expected])=>({metric,expected})),
    ...(input.rows||[]).map(r=>({...r})),
  ];
  if(values.length>100)throw new Error('عدد المتطلبات يتجاوز الحد المسموح.');
  const known=new Map();
  for(const r of values){
    if(r.metric===SIZE_METRIC){sizeRow(r,analysis,input.type);const key=requirementKey(r);
      if(known.has(key))throw new Error('تكرار في '+requirementLabel(r)+' '+sizeText(r)+'. احذف أحد السطرين.');
      known.set(key,r);continue;}
    if(!Object.hasOwn(metricLabels,r.metric))throw new Error('نوع المتطلب غير مدعوم.');
    if(r.expected===''||r.expected===null||r.expected===undefined||(typeof r.expected==='string'&&!r.expected.trim()))throw Object.assign(new Error('حدّد '+requirementLabel(r)+'؛ القيمة غير محددة.'),{metric:r.metric});
    if(!['number','string'].includes(typeof r.expected))throw new Error('أدخل قيمة رقمية في '+requirementLabel(r)+'.');
    if(typeof r.expected==='string')r.expected=normalizeNumberText(r.expected);
    r.expected=Number(r.expected);
    if(!Number.isFinite(r.expected)||r.expected<0||(['site_width_m','site_depth_m','building_width_m','building_depth_m','level_count'].includes(r.metric)&&r.expected<=0))throw new Error('أدخل أبعادًا وأعداد أدوار موجبة، وقيم متطلبات غير سالبة.');
    if(!['min_space_area_by_role_m2','building_target_area_m2'].includes(r.metric)&&!r.metric.endsWith('_m')&&!Number.isInteger(r.expected))throw new Error('أدخل عددًا صحيحًا في '+requirementLabel(r)+'.');
    if(['room_count','room_count_per_unit','min_space_area_by_role_m2'].includes(r.metric)){
      r.role=r.role?.trim();if(!r.role||r.role.length>80)throw new Error('حدد استخدام الفراغ للمتطلب.');
    }else delete r.role;
    const key=requirementKey(r);
    if(known.has(key))throw new Error('تعارض أو تكرار في '+requirementLabel(r)+'. اجمعه في متطلب واحد.');
    known.set(key,r);
  }
  const limits=PROGRAM_LIMITS[input.type],kind=input.type==='residential'?'للمشاريع السكنية':'للمستودعات';
  for(const r of known.values()){
    if(['site_width_m','site_depth_m','building_width_m','building_depth_m'].includes(r.metric)&&r.expected>limits.side_m)
      throw new Error(requirementLabel(r)+' ('+r.expected+' م) أكبر من الحد المدعوم '+kind+' ('+limits.side_m+' م). راجع القيمة؛ وإن كانت صحيحة فقسّم المشروع إلى مبانٍ أصغر.');
    if(r.metric==='level_count'&&r.expected>limits.levels)
      throw new Error('عدد الأدوار ('+r.expected+') أكبر من الحد المدعوم '+kind+' ('+limits.levels+' دورًا). راجع العدد قبل المتابعة.');
  }
  // A storey count typed above the storeys the brief's words cap is asked, never silent (round 3).
  const capped=briefLevelCap(text),typedLevels=known.get(requirementKey({metric:'level_count'}))?.expected;
  if(capped&&Number.isInteger(typedLevels)&&typedLevels>capped.n)doubt(levelCapQuestion(capped,typedLevels,'التوليد'));
  const extraAsked=extraLevelQuestion(analysis,typedLevels);
  if(extraAsked)doubt(extraAsked,'BRIEF_EXTRA_LEVEL_UNCLEAR');
  for(const [building,land] of [['building_width_m','site_width_m'],['building_depth_m','site_depth_m']]){
    const b=known.get(requirementKey({metric:building})),l=known.get(requirementKey({metric:land}));
    if(b&&l&&b.expected>l.expected+1e-8)throw new Error(requirementLabel(b)+' ('+b.expected+') أكبر من '+requirementLabel(l)+' ('+l.expected+'). المبنى يقع داخل الأرض؛ صحّح أحدهما.');
  }
  if(input.type==='warehouse'){
    const preflight=warehouseRequirementsPreflight(values);
    if(!preflight.may_generate_layout){
      if(preflight.status==='INFEASIBLE_HARD_PROGRAM')throw Object.assign(new Error(roomsExceedMessage(preflight)),{code:'WAREHOUSE_ROOMS_EXCEED_BUILDING'});
      if(preflight.status==='BUILDABLE_ENVELOPE_NOT_VERIFIED')throw new Error('مساحة المبنى المستهدفة تستهلك كامل مساحة الموقع في مشروع من دور واحد. أدخل مساحة مبنى أصغر أو موقعًا أكبر؛ لن يخترع ACS ارتدادات أو أبعادًا تنظيمية.');
      if(preflight.status==='BUILDING_TARGET_EXCEEDS_THEORETICAL_FLOOR_AREA')throw new Error('مساحة المبنى المستهدفة أكبر من المساحة النظرية المتاحة عبر عدد الأدوار المؤكد. عدّل مساحة المبنى أو أبعاد الموقع أو عدد الأدوار قبل الانتقال إلى البدائل.');
    }
  }
  const grouped=new Map(),landDiffers=[],unlisted=[];
  for(const c of analysis.candidates){
    const key=requirementKey(c), previous=grouped.get(key);
    // A size the owner did not add to the table is still his: the server reads every
    // stated room size of the brief into a row (acs_workspace_service.stated_size_rows).
    // A flat's own counts fill «غرف النوم/دورات المياه في الشقة»; the option card confirms them.
    if(!known.has(key)&&(c.metric===SIZE_METRIC||c.metric==='room_count_per_unit')){grouped.set(key,c);continue;}
    const r=known.get(key);
    if(previous&&Math.abs(previous.expected-c.expected)>1e-8){
      if(!r&&doubts&&c.metric!=='unit_count_per_level'){unlisted.push(c);continue;}
      doubt('تعارض في الوصف: '+requirementLabel(c)+' ورد بأكثر من قيمة. وضّح القيمة المطلوبة في الوصف.');
      if(r&&Math.abs(r.expected-c.expected)<=1e-8)grouped.set(key,c);   // the words that say what the box says
      continue;
    }
    grouped.set(key,c);
    // The flats on each floor are entered in «الشقق واحتياجات الأسرة» and the chosen
    // option confirms them; a different count typed there is a conflict.
    if(!r&&c.metric==='unit_count_per_level'){
      const typed=input.type==='residential'&&input.unitsScope==='per_level'?Number(normalizeNumberText(String(input.units??''))):NaN;
      if(String(input.units??'').trim()&&Number.isFinite(typed)&&typed!==c.expected)
        doubt('تعارض بين الوصف وعدد الشقق: الوصف يذكر '+c.expected+' في كل دور («'+c.evidence+'») وفي «الشقق واحتياجات الأسرة» '+typed+'. صحّح أحدهما قبل التوليد.');
      continue;
    }
    if(!r){
      if(!doubts)throw new Error('ورد متطلب '+requirementLabel(c)+' في الوصف. أضفه إلى البرنامج قبل التأكيد.');
      unlisted.push(c);continue;
    }
    if(Math.abs(r.expected-c.expected)>1e-8){
      const differs='تعارض بين الوصف والحقول في '+requirementLabel(c)+': الوصف يذكر «'+c.evidence+'» والحقل '+r.expected+'. صحّح الوصف أو القيمة قبل التوليد.';
      if(!doubts||!/^site_/.test(c.metric))doubt(differs);else landDiffers.push(differs);
      grouped.delete(key);   // the box is his row, on its own line of the brief
    }
  }
  const clash=plotConflict(text,known.get(requirementKey({metric:'site_width_m'}))?.expected,
    known.get(requirementKey({metric:'site_depth_m'}))?.expected,'التوليد');
  if(clash)doubt(clash);
  else landDiffers.forEach(text=>doubt(text));   // the land's two sides are one doubt when that line says them

  // What his words say and no box holds: nothing read by a rule becomes a row (a floor's count, a flat's or a
  // neighbour's was taken for the building's); he is told, and that writing it there makes it hold.
  const said=new Map(),box={bedroom:home?.bedroom,bathroom:home?.bathroom};
  for(const c of unlisted){
    const own=c.metric==='room_count'&&home&&Object.hasOwn(box,c.role)?normalizeNumberText(String(box[c.role]??'')).trim():'';
    // A villa's box is said against the one count of his words on its own line (typed-lines.mjs); of two it says neither.
    if(own&&(Number(own)===c.expected||home.villa&&unlisted.every(o=>o.metric!==c.metric||o.role!==c.role||o.expected===c.expected)))continue;
    const label=requirementLabel(c);said.set(label,(said.get(label)||new Set()).add('«'+c.evidence+'»'));
  }
  if(said.size)doubt(unheldText(said));

  // Requirement ids are provenance identities, not row positions. Preserve an
  // unambiguous stored id when the same requirement/value and exact evidence
  // survive a revision. Older connected-workspace revisions did not store a
  // source_span, so migrate them only when their evidence occurs exactly once.
  const saved=Array.isArray(input.savedRequirements)?input.savedRequirements:[];
  const savedIdCounts=new Map();
  for(const p of saved){
    if(p&&typeof p.id==='string'&&p.id.trim()&&p.id.length<=160)
      savedIdCounts.set(p.id,(savedIdCounts.get(p.id)||0)+1);
  }
  const recoverSource=p=>{
    if(!p||typeof p!=='object'||typeof p.evidence!=='string'||!p.evidence)return null;
    const span=p.source_span;
    if(span&&Number.isInteger(span.start)&&Number.isInteger(span.end)&&span.start>=0&&span.end>span.start&&span.end<=cp(text)
        &&Array.from(text).slice(span.start,span.end).join('')===p.evidence)return {...p,source_span:{start:span.start,end:span.end}};
    const first=text.indexOf(p.evidence);
    if(first<0||text.indexOf(p.evidence,first+p.evidence.length)>=0)return null;
    return {...p,source_span:{start:cp(text.slice(0,first)),end:cp(text.slice(0,first+p.evidence.length))}};
  };
  const reusable=saved.map(recoverSource).filter(p=>p&&typeof p.id==='string'&&p.id.trim()&&p.id.length<=160&&savedIdCounts.get(p.id)===1);
  // Every previously valid provenance id is retired from fresh allocation even
  // when its evidence is edited away. Only `reusable` ids may be preserved.
  const reservedIds=new Set(savedIdCounts.keys()), usedIds=new Set();
  let nextId=0;
  const freshId=()=>{
    let id;
    do{id='brief-'+nextId++;}while(usedIds.has(id)||reservedIds.has(id));
    usedIds.add(id);return id;
  };

  const typeLine='نوع المشروع: '+(input.type==='warehouse'?'مستودع / صناعي':'سكني / عمارة / فيلا');
  let brief=text.split('\n').includes(typeLine)?text:text+'\n\n'+typeLine;
  const requirements=[];
  for(const r of values){
    const matches=reusable.filter(p=>requirementKey(p)===requirementKey(r)&&Number(p.expected)===r.expected);
    const prior=matches.length===1?matches[0]:null;
    const extracted=grouped.get(requirementKey(r));
    let source=prior || extracted;
    if(!source){
      const evidence=r.metric===SIZE_METRIC?requirementLabel(r)+': '+sizeShown(r.sides,r.basis,r.count,r.bound)
        :requirementLabel(r)+(r.role?' ('+r.role+')':'')+': '+r.expected;
      const start=cp(brief)+1;brief+='\n'+evidence;
      source={source:'requested',source_id:'brief:form',evidence,source_span:{start,end:cp(brief)}};
    }
    // A number of step 1 that his words say too: he reviewed and confirmed it («راجعت الوصف والأرقام»),
    // so the plan is held to it (acs_brief_check.CONFIRMED_ID); what is only read in his words is asked.
    if(source.source_id==='brief:text')source={...source,source_id:'brief:confirmed'};
    let id=prior?.id;
    if(!id||usedIds.has(id))id=freshId();else usedIds.add(id);
    requirements.push({id,metric:r.metric,expected:r.expected,...(r.role?{role:r.role}:{}),
      ...(r.metric===SIZE_METRIC?{family:r.family,...(r.master?{master:true}:{}),sides:r.sides,basis:r.basis,count:r.count,
        ...(Number.isInteger(r.level)?{level:r.level}:{}),...(r.bound==='min'?{bound:'min'}:{}),label:requirementLabel(r),
        shown:sizeShown(r.sides,r.basis,r.count,r.bound)}:{}),
      source:source.source,source_id:source.source_id,evidence:source.evidence,source_span:{...source.source_span},confirmed:true});
  }
  // The entrance side the brief states (GM decision 07) is the owner's row as he wrote it;
  // the server reads the same row (acs_workspace_service.stated_rows) and keeps this one.
  if(input.type==='residential')for(const row of entranceSides(text)){
    let id=row.id;while(usedIds.has(id))id='read-'+id;
    usedIds.add(id);requirements.push({...row,id});
  }
  // A curved or angled shape the brief states is a row in the owner's words, for every
  // building type: ACS draws it with straight walls and says so (acs_brief_check._shapes).
  for(const row of statedShapes(text)){
    let id=row.id;while(usedIds.has(id))id='read-'+id;
    usedIds.add(id);requirements.push({...row,id});
  }
  // An element ACS does not draw yet is a row in his words too (B6, acs_brief_check._features).
  for(const row of statedFeatures(text)){
    let id=row.id;while(usedIds.has(id))id='read-'+id;
    usedIds.add(id);requirements.push({...row,id});
  }
  // The everyday rooms, counted kinds and capacity the brief states are rows too, on this
  // path as on the designer's (acs_workspace_service.stated_rows keeps these).
  for(const row of statedRooms(text)){
    let id=row.id;while(usedIds.has(id))id='read-'+id;
    usedIds.add(id);requirements.push({...row,id});
  }
  if(cp(brief)>60000)throw new Error('الوصف مع المتطلبات يتجاوز الحد المسموح.');
  return {brief,requirements};
}

// Review 2026-11-30 (#1): a full design (ACS Designer) was reviewed against the
// plot and floor count the designer wrote itself. What the client stated is sent
// with it instead: the explicit plot width, depth and floor count in his brief,
// and the step ١ fields he filled (only when they are shown). Each becomes a
// requested row whose evidence is in the brief sent; a field the brief does not
// state is written into it, as buildBriefProgram does. Nothing stated: no rows,
// the brief unchanged. A field that disagrees with the brief is refused before
// any paid start.
export const STATED_METRICS=Object.freeze(['site_width_m','site_depth_m','level_count']);
// «دورين وملحق علوي», «ثلاثة أدوار وقبو»: an annex, a roof room, a basement or a mezzanine
// may be a level of the design too, so the brief's floor count is not held (a typed field
// still is). Live 2026-12-07: «عمارة سكنية من ٣ أدوار إجمالًا … بدون قبو» held none, because
// «قبو» was read inside «بدون قبو». One the brief rules out (ruledMentions: «بدون/بلا/لا/من غير/
// ما فيه قبو», «ولا ملحق», «no basement», «مابي قبو», «البدروم ماله داعي») is no extra level,
// nor is «حمام ملحق» (an attached bathroom); and a total it states («٣ أدوار إجمالًا», «إجمالي ٣
// أدوار», «٣ أدوار بما فيها القبو») is the count whatever it includes. acs_brief_check.extra_level
// reads the same words (acs_room_words.json "storeys") the same way, over the same plain text.
const LEVEL_WORD='(?:اثنتان|اثنتين|ثمانيه|واحده|اثنان|اثنين|ثلاثه|اربعه|ثماني|واحد|ثلاث|اربع|خمسه|سبعه|ثمان|تسعه|عشره|خمس|سته|سبع|تسع|عشر|ست)';
const LEVEL_NOUN='(?:ادوار|طوابق|دورين|دوران|طابقين|طابقان|floors|storeys|stories|levels)';
const LEVELS_TOTAL=new RegExp('(?<![\\p{L}\\p{N}_])'+LEVEL_NOUN+'\\s*[،,:]?\\s*(?:اجمالا|اجمالي|بالاجمال|بالمجموع|في\\s+المجموع|بما\\s+(?:فيها|فيه|فيهم)'
  +'|شامل(?:ه|ا|ين)?|in\\s+total|total|altogether|overall|including)(?![\\p{L}\\p{N}_])'
  +'|(?<![\\p{L}\\p{N}_])(?:اجمالي|اجمالا|مجموع|بمجموع|total\\s+of|in\\s+total)\\s+(?:(?:عدد\\s+)?(?:ال)?(?:ادوار|طوابق)\\s*[:=]?\\s*'
  +'(?:[0-9]{1,2}|'+LEVEL_WORD+')|(?:[0-9]{1,2}|'+LEVEL_WORD+')\\s+'+LEVEL_NOUN+'|دورين|طابقين)(?![\\p{L}\\p{N}_])','u');
// B6: a basement the brief names and does not rule out («فيلا بقبو»، «مواقف في القبو»), read as
// statesExtraLevel reads it: a plan read from the owner's file maps its floors from the ground
// floor up (acs_plan_sources), so the upload says so before anything is read.
export function namesBasement(brief){
  return ruledMentions(plainMap(String(brief??'')).low).some(m=>m.key==='basement'&&m.state!=='ruled');
}
// ``above``: only an annex or a roof room (acs_brief_check.ABOVE_KEYS), never a basement or a mezzanine.
const ABOVE_KEYS=new Set(['annex']);
const countedExtra=(m,above)=>ABSENT_KIND[m.key]==='storey'&&m.state!=='ruled'&&m.state!=='unclear'&&(!above||ABOVE_KEYS.has(m.key));
export function statesExtraLevel(brief,above=false){
  const low=plainMap(String(brief??'')).low;
  if(LEVELS_TOTAL.test(low))return false;
  // «بدون قبو وملحق علوي»: an annex left unclear is asked, not counted, until he answers (GM 2026-12-15, round 3).
  return ruledMentions(low).some(m=>countedExtra(m,above));
}
// The owner's words of the first annex or roof room statesExtraLevel(brief,true) counts, with up to two words
// before it and one after in its own item («وغرفة الشغالة بالسطح»، «ملحق علوي»), or null.
// acs_brief_check._phrase takes the same words.
const PHRASE_STOP='،,.؛;:!?؟\n',PHRASE_JOINS=new Set(['مع','من','في','علي','الي','فوق','تحت','و','او']);
export function extraLevelWords(brief){
  const text=String(brief??''),{low,where}=plainMap(text);
  if(LEVELS_TOTAL.test(low))return null;
  const m=ruledMentions(low).find(m=>countedExtra(m,true));
  if(!m)return null;
  const space=ch=>/\s/u.test(ch);
  let a=m.start;
  for(let k=0;k<2;k++){
    let b=a;while(b>0&&(low[b-1]===' '||low[b-1]==='\t'))b--;
    let c=b;while(c>0&&!space(low[c-1])&&!PHRASE_STOP.includes(low[c-1]))c--;
    if(c===b||PHRASE_JOINS.has(low.slice(c,b)))break;
    a=c;if(low[c]==='و')break;
  }
  let z=m.end;
  {let b=z;while(b<low.length&&(low[b]===' '||low[b]==='\t'))b++;
    let c=b;while(c<low.length&&!space(low[c])&&!PHRASE_STOP.includes(low[c]))c++;
    if(c>b)z=c;}
  return Array.from(text).slice(where[a],where[z-1]+1).join('').trim();
}
// acs_brief_check.extra_level_conflict: the same question, before any paid start.
export function extraLevelQuestion(analysis,typed){
  const said=analysis?.extra_level;
  if(!said||!Number.isInteger(typed))return null;
  const counts=[...new Set(said.counts.map(c=>c.expected))];
  if(counts.length!==1||counts[0]!==typed)return null;
  const count=said.counts[0].evidence.trim(),words=said.words;
  return 'ذكرتَ في الوصف «'+count+'» و«'+words+'»، وعدد الأدوار المؤكد '+typed+'. هل «'+words+'» دور إضافي فوق الأدوار؟ '
    +'إن كان كذلك فاجعل عدد الأدوار '+(typed+1)+'، وإن لم يكن فاحذفه من الوصف أو اكتب أنه لا يُبنى. '
    +'لم يبدأ التصميم ولم يُحتسب أي طلب.';
}
// ``doubts`` (a list): a contradiction is kept there and the design may start on the description
// as written (design-start.mjs). Without the list it is thrown. What he typed in a box holds whatever
// was read in his words (release A): it always gives its own row, resting on its own line of the brief.
// Only a value nobody typed is left out by a contradiction. ``input.read``: metrics whose box only
// follows his words, a reading and not his typing; where the words state the value they give the row.
export function buildStatedProgram(input,doubts=null){
  const doubt=(message,code)=>{if(!doubts)throw Object.assign(new Error(message),code?{code}:{});if(!doubts.includes(message))doubts.push(message);return true;};
  const text=String(input?.brief??'').trim();
  if(cp(text)>58000)throw new Error('الوصف يتجاوز الحد المسموح.');
  const blank=value=>value===undefined||value===null||String(value).trim()==='';
  const analysis=text?analyzeBrief(text):{candidates:[]};
  const fields={site_width_m:input?.width,site_depth_m:input?.depth,level_count:input?.levels};
  // An annex or a roof room the brief does not rule out may be a level of the design too
  // (statesExtraLevel(text,true)): the brief's floor count is not held against it. A basement is
  // below the storeys counted: «4 أدوار وقبو» holds four (FB-05, D1-39; acs_brief_check._levels).
  const extraLevel=statesExtraLevel(text,true);
  let brief=text;const requirements=[];
  const write=line=>{const start=cp(brief)+(brief?1:0);brief+=(brief?'\n':'')+line;return {start,end:cp(brief)};};
  for(const metric of STATED_METRICS){
    const label=requirementLabel({metric});
    const said=metric==='level_count'&&extraLevel?[]:[...new Map(analysis.candidates.filter(c=>c.metric===metric&&c.source==='requested').map(c=>[c.expected,c])).values()];
    let open=said.length>1&&doubt('تعارض في الوصف: '+label+' ورد بأكثر من قيمة. وضّح القيمة المطلوبة في الوصف قبل التصميم.');
    let typed=null;
    if(!blank(fields[metric])){
      typed=Number(normalizeNumberText(String(fields[metric])));
      if(!Number.isFinite(typed)||typed<=0||(metric==='level_count'&&!Number.isInteger(typed)))
        throw new Error('أدخل '+(metric==='level_count'?'عددًا صحيحًا موجبًا':'قيمة موجبة بالمتر')+' في '+label+'، أو اتركه فارغًا.');
    }
    let found=said[0];
    // «فيلا دورين وقبو» with 3 typed: the field counts the basement (or mezzanine) the brief
    // states with its storeys, and the typed count is held (the plan review takes either count).
    if(found&&metric==='level_count'&&typed!==null&&typed>found.expected&&statesExtraLevel(text))found=null;
    if(!open&&found&&typed!==null&&Math.abs(found.expected-typed)>1e-8)
      open=doubt('تعارض بين الوصف والحقول في '+label+': الوصف يذكر «'+found.evidence+'» والحقل '+typed+'. صحّح أحدهما قبل التصميم.');
    const extraAsked=metric==='level_count'?extraLevelQuestion(analysis,typed):null;
    if(extraAsked)open=doubt(extraAsked,'BRIEF_EXTRA_LEVEL_UNCLEAR');
    const capped=metric==='level_count'&&typed!==null?briefLevelCap(text):null;
    if(capped&&typed>capped.n)open=doubt(levelCapQuestion(capped,typed,'التصميم'));
    let row;
    const follows=input?.read?.includes(metric)&&(found||open||(metric==='level_count'&&extraLevel));
    if(typed!==null&&!follows){
      const evidence=label+': '+typed;
      row={expected:typed,source_id:'brief:form',evidence,source_span:write(evidence)};
    }else if(found&&!open)row={expected:found.expected,source_id:'brief:text',evidence:found.evidence,source_span:{...found.source_span}};
    else continue;
    requirements.push({id:'stated-'+metric,metric,...row,source:'requested',confirmed:true});
  }
  const typedSide=metric=>blank(fields[metric])?null:Number(normalizeNumberText(String(fields[metric])));
  const clash=plotConflict(text,typedSide('site_width_m'),typedSide('site_depth_m'),'التصميم');
  if(clash&&doubt(clash))return {brief,requirements:requirements.filter(r=>r.metric==='level_count'||r.source_id==='brief:form')};
  return {brief,requirements};
}
// «عرض الأرض 30 م، عمق الأرض 40 م، عدد الأدوار 5»: what a design will be held to, or ''.
export function statedText(requirements){
  const words={site_width_m:'عرض الأرض',site_depth_m:'عمق الأرض',level_count:'عدد الأدوار'};
  return (Array.isArray(requirements)?requirements:[]).filter(r=>Object.hasOwn(words,r?.metric))
    .map(r=>words[r.metric]+' '+r.expected+(r.metric==='level_count'?'':' م')).join('، ');
}
