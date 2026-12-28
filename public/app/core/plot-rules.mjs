// Plot rules for the brief form: parsing, a live envelope preview and the
// command block. The server (acs_plot_rules.py) is authoritative and resolves
// the same defaults; this preview only explains them before any paid call.
// Defaults: «اشتراطات إنشاء المباني السكنية», Ministry of Municipalities and
// Housing, July 2024 — always shown as editable assumptions, never as a ruling.
import {IN_CLAUSE, NEGATION, ruledOutWords} from './brief-program.mjs';
export const SIDES = ['N','E','S','W'];
export const SIDE_AR = {N:'الشمال',E:'الشرق',S:'الجنوب',W:'الغرب'};
export const SOURCE_URL = 'https://momah.gov.sa/sites/default/files/2024-07/ashtratat%20a%27nsha%20almbany%20alsknyt%20almnshwrt%20%60ly%20mwq%60%20alwzart%20.pdf';
export const SOURCE_TITLE = 'اشتراطات إنشاء المباني السكنية — وزارة البلديات والإسكان (2024)';
// coverage: the ground floor's ratio; coverageUpper: the storeys above it, as the same
// section gives them (acs_plot_rules DEFAULTS, FB-09 D1-62): 2-4 (1, 2) an apartment
// building's first and typical floors, 1-4 (1, 2) a villa's first floor.
const DEFAULTS = {
  apartments:{frontMin:3,streetMin:2,neighbor:2,neighborTall:3,coverage:.65,coverageUpper:.75,
    coverageWords:'للدور الأرضي و75٪ للدور الأول والأدوار المتكررة (البند 2-4 (1، 2))'},
  villa:{frontMin:3,frontWide:6,streetMin:2,neighbor:1.5,neighborTall:1.5,coverage:.75,coverageUpper:.75,
    coverageWords:'للدور الأرضي و75٪ للدور الأول (البند 1-4 (1، 2))'},
};
// A plot fronts one to four streets (owner 2026-12-08), the entrance street first.
export const MAX_STREETS = 4;
export const ASSUMED_STREET_WIDTH = 15, STALL_W = 2.5, STALL_D = 5.5, PATH_W = 1.5, PILOTIS_M2_PER_STALL = 25, PILOTIS_CORE_M2 = 30;
export const PLACEMENTS = {front_setback:'في الارتداد الأمامي على الشارع',pilotis:'تحت المبنى (بيلوتي)',none:'في قبو أو لاحقًا (لا تُرسم)'};
// The page's default: the front setback when the stalls fit there, else pilotis
// parking when that fits. Resolved in the page before any request (ui/plot-rules.mjs);
// the server only ever receives one of PLACEMENTS.
export const AUTO_PLACEMENT = 'auto';
export const PLACEMENT_CHOICES = {auto:'تلقائي: أمام المبنى أو تحته', ...PLACEMENTS};
// S0-03: «بدون قبو» is a requirement. When the owner's words rule a basement out, «none» is
// named for what it does and no message offers a basement; it says why, in his words
// (acs_plot_rules.NO_BASEMENT_CHOICE and basement_ruled_out say the same).
export const NO_BASEMENT_CHOICE = 'لا تُرسم في هذا المقترح';
/** The owner's words that rule a basement out («بدون قبو»، «مابي قبو»), or null. */
export const basementRuledOut = brief => ruledOutWords(brief, 'basement');
/** «مكان المواقف»'s name for ``key``: «none» is no basement when the brief rules one out. */
export const placementName = (key, noBasement = null) => key === 'none' && noBasement ? NO_BASEMENT_CHOICE : PLACEMENT_CHOICES[key];
/** «؛ لا نقترح القبو لأن وصفك يقول «بدون قبو»», or '' when the brief does not rule one out. */
export const noBasementWhy = noBasement => noBasement ? '؛ لا نقترح القبو لأن وصفك يقول «'+noBasement+'»' : '';

// Arabic-Indic (٠-٩) and Extended (۰-۹) digits, Arabic decimal separator and units.
export function parseNumber(text) {
  if (text == null) return null;
  const s = String(text).normalize('NFKC')
    .replace(/[٠-٩]/g, c => String(c.charCodeAt(0) - 0x660))
    .replace(/[۰-۹]/g, c => String(c.charCodeAt(0) - 0x6f0))
    .replace(/[٫,،]/g, '.').replace(/[٪%]|م²|م|m/gi, '').replace(/\s+/g, '');
  if (!s) return null;
  return /^\d+(?:\.\d+)?$/.test(s) ? Number(s) : NaN;
}

const round2 = v => Math.round(v * 100) / 100;
const fmt = v => String(round2(v));

// ── what the brief states of the land: its setbacks (the visitor's local generator reads them
// too), and the street side and width (acs_plot_rules.brief_streets and _from_brief; live job
// f5637e48: «من الشمال على شارع بعرض 15 م» was assumed). Shared cases:
// tests/remediation/fixtures/brief_check/setback_words.json and plot_rules/brief_plot.json.
const plainText = text => String(text ?? '').toLowerCase().replace(/[٠-٩۰-۹]/g, c => String(c.charCodeAt(0) % 16))
  .replace(/[ً-ٰٟـ]/g, '').replace(/[أإآٱ]/g, 'ا').replace(/ة/g, 'ه').replace(/ى/g, 'ي')
  .replace(/٫/g, '.').replace(/٬/g, ',');
// «واجهتها/واجهته» keep the suffixed ت of واجهة; read them as واجهه + pronoun.
const setbackText = text => plainText(text).replace(/واجهت(?=ها|ه(?![ء-ي]))/g, 'واجهه');
const SETBACK_NUMBER='(\\d+(?:\\.\\d+)?)', SETBACK_METRE='\\s*م(?:تر)?(?![\\p{L}\\p{N}_²2])';
const setbackSideWords=[['امام','front'],['واجهه','front'],['شارع','front'],['خلف','back'],['جانب','sides'],['جوانب','sides'],
  ['شمال','N'],['جنوب','S'],['شرق','E'],['غرب','W']];
const setbackSideFirst={امام:'front',واجه:'front',خلف:'back',جوانب:'sides',جانب:'sides',شمال:'N',جنوب:'S',شرق:'E',غرب:'W'};
const setbackNumberFirst=new RegExp(SETBACK_NUMBER+'\\s*م(?:تر)?\\s+(?:من\\s+جهه|علي|من|في|عند|جهه|لل|ل)\\s*'+
  '((?:(?:ال|و|وال|و\\s*ال|من\\s+ال)?(?:امام|خلف|جانبين|جانب|جوانب|شمال|جنوب|شرق|غرب|واجهه|شارع)\\S*\\s*(?:،|و)?\\s*)+)','g');
// The side before its number: «الارتداد الأمامي 4 م والخلفي 2 م». The street is not a side
// word here: «والشارع 15 م» is its width.
const setbackSideBefore=new RegExp('(?:^|(?<=[\\s،,:؛]))(?:و?ال|و)?(امام|واجه|خلف|جوانب|جانب|شمال|جنوب|شرق|غرب)\\S*'+
  '\\s*[:：]?\\s*'+SETBACK_NUMBER+SETBACK_METRE,'gu');
export function statedSetbacks(text) {
  const low=setbackText(text).replace(/ى/g,'ي').replace(/ٱ/g,'ا'), out=[];
  // Read each sentence once (keep the decimal point in «1.5»). Searching
  // for «ارتداد» inside a greedy match retried every suffix of long briefs
  // with no setbacks, blocking the editor on every keystroke.
  if(!low.includes('ارتداد'))return out;
  for(const [words] of low.matchAll(/(?:[^.\n]|(?<=\d)\.(?=\d))+/g)) {
    if(!words.includes('ارتداد'))continue;
    const found=[];
    for(const m of words.matchAll(setbackNumberFirst)) {
      const sides=[];
      for(const [word,side] of setbackSideWords) if(m[2].includes(word)&&!sides.includes(side)) sides.push(side);
      for(const side of sides) found.push({start:m.index,end:m.index+m[0].length,side,metres:Number(m[1])});
    }
    // «الارتداد 2 م من كل الجهات و5 م من الشارع»: every side, beside the one named.
    for(const m of words.matchAll(new RegExp(SETBACK_NUMBER+'\\s*م(?:تر)?\\s+(?:من\\s+|في\\s+|علي\\s+)?(?:كل|جميع)\\s+(?:ال)?(?:جهات|جهه|اتجاهات|جوانب)','g')))
      found.push({start:m.index,end:m.index+m[0].length,side:'all',metres:Number(m[1])});
    const taken=found.map(({start,end})=>[start,end]);
    for(const m of words.matchAll(setbackSideBefore)) {
      const start=m.index, end=start+m[0].length;
      if(!taken.some(([a,b])=>start<b&&a<end)) found.push({start,end,side:setbackSideFirst[m[1]],metres:Number(m[2])});
    }
    if(found.length) {
      found.sort((a,b)=>a.start-b.start||a.end-b.end||(a.side<b.side?-1:a.side>b.side?1:0)||a.metres-b.metres);
      out.push(...found.map(({side,metres})=>({side,metres})));
      continue;
    }
    // One number for the setback: every side, unless a side follows it.
    const m=new RegExp('ارتداد\\S*\\s*[:：]?\\s*(?:(?<word>\\S+)\\s+){0,1}?'+SETBACK_NUMBER+SETBACK_METRE,'u').exec(words);
    if(!m) continue;
    // «ارتداد الشارع 6 م» is the front's setback, not every side's.
    if(/^[وفبل]{0,2}(?:ال)?شارع$/.test(m.groups.word||'')) { out.push({side:'front',metres:Number(m[2])}); continue; }
    const rest=words.slice(m.index+m[0].length);
    if(/^\s*(?:من\s+)?(?:كل|جميع)\s+(?:ال)?(?:جهات|جهه|اتجاهات|جوانب)/.test(rest)||!/امام|خلف|جانب|شمال|جنوب|شرق|غرب|شارع/.test(rest.slice(0,30)))
      out.push({side:'all',metres:Number(m[2])});
  }
  return out;
}
const SIDE_KEY = {شمال:'N', جنوب:'S', شرق:'E', غرب:'W'};
const SIDE_WORD = '(?<side>شمال|جنوب|شرق|غرب)(?:يه|ي|ا)?(?![ء-ي])';
const STREET_WORD = '(?<![ء-ي])[وفبل]{0,2}(?:ال)?شارع(?![ء-ي])';
const STREET_UNIT = '(?:مترا?|امتار|م(?![ء-ي]))';
const STREET_SAID = '(?:بعرض|عرضه|عرضها|عرض)\\s*[:=]?\\s*';
const STREET_THEN_SIDE = new RegExp(STREET_WORD+'(?:\\s+(?:'+STREET_SAID+'\\d+(?:\\.\\d+)?\\s*'+STREET_UNIT+'?|\\d+(?:\\.\\d+)?\\s*'+STREET_UNIT
  +'))?(?:\\s*[:：]\\s*|\\s+)(?:(?:من|في|علي|على|عند)\\s+)?(?:(?:ال)?(?:جهه|ناحيه)\\s+)?(?:ال)?'+SIDE_WORD, 'g');
const SIDE_THEN_STREET = new RegExp('(?<![ء-ي])[وب]?(?:ال)?'+SIDE_WORD+'\\s+(?:(?:مطل\\S*|يطل|تطل)\\s+)?(?:علي|على)\\s+'+STREET_WORD, 'g');
const BOUNDARY_STREET = new RegExp('(?<![ء-ي])و?(?<side>شمال|جنوب|شرق|غرب)ها\\s+'+STREET_WORD, 'g');
const STREET_WIDTH = new RegExp(STREET_WORD+'(?<where>(?:\\s+(?!(?:ال)?(?:مبني|عماره|بناء|بنايه)(?![ء-ي])|(?:ب|و)?عرض)[ء-ي]+){0,4})\\s+'
  +STREET_SAID+'(?<n>\\d+(?:\\.\\d+)?)\\s*'+STREET_UNIT+'?', 'g');
const STREET_BARE_WIDTH = new RegExp(STREET_WORD+'(?:\\s+(?:ال)?(?:شمال|جنوب|شرق|غرب)ي)?\\s+(?<n>\\d+(?:\\.\\d+)?)\\s*'+STREET_UNIT+'(?![\\d²])', 'g');
const streetToken = (m, last = false) => m.index + (last ? m[0].lastIndexOf('شارع') : m[0].indexOf('شارع'));
/** {sides, widths, loose} the brief states for the land's streets: the sides in the order
 *  first named (the first is the entrance street), {side: metres} said with a side, and the
 *  one width said with no side (or null). A side or width said twice differently is not read. */
export function briefStreets(brief) {
  const text = String(brief ?? '');
  if (!text.trim()) return {sides:[], widths:{}, loose:null};
  const low = plainText(text), named = [];
  for (const [pattern, last] of [[STREET_THEN_SIDE, false], [SIDE_THEN_STREET, true], [BOUNDARY_STREET, true]])
    for (const m of low.matchAll(pattern)) named.push([m.index, streetToken(m, last), SIDE_KEY[m.groups.side]]);
  named.sort((a, b) => a[0] - b[0] || a[1] - b[1] || (a[2] < b[2] ? -1 : a[2] > b[2] ? 1 : 0));
  const sides = [], at = new Map(), said = new Map();
  for (const [, token, side] of named) {
    if (!sides.includes(side)) sides.push(side);
    if (!at.has(token)) at.set(token, new Set());
    at.get(token).add(side);
  }
  for (const pattern of [STREET_WIDTH, STREET_BARE_WIDTH]) for (const m of low.matchAll(pattern)) {
    const token = streetToken(m);
    if (said.has(token)) continue;
    // «ارتداد الشارع 6 م» is a setback, not a width.
    if (pattern === STREET_BARE_WIDTH && low.slice(Math.max(0, token - 25), token).split(/[.\n،؛]/).pop().includes('ارتداد')) continue;
    const value = Number(m.groups.n);
    if (!(value >= 4 && value <= 120)) continue;
    const where = at.get(token) || new Set();
    let side = null;
    if (where.size === 1) side = [...where][0];
    else if (!where.size && pattern === STREET_WIDTH) {
      const words = new Set([...m.groups.where.matchAll(/(شمال|جنوب|شرق|غرب)/g)].map(w => SIDE_KEY[w[1]]));
      side = words.size === 1 ? [...words][0] : null;
    }
    said.set(token, [side, value]);
  }
  const widths = {}, clash = new Set(), loose = new Set();
  for (const [side, value] of said.values()) {
    if (side === null) loose.add(value);
    else if ((widths[side] ?? value) !== value) clash.add(side);
    else widths[side] = value;
  }
  for (const side of clash) delete widths[side];
  return {sides, widths, loose:loose.size === 1 ? [...loose][0] : null};
}
const AROUND = {N:['E','W'], S:['E','W'], E:['N','S'], W:['N','S']}, BACK = {N:'S', S:'N', E:'W', W:'E'};
/** The plot inputs with what is still empty filled from the brief's words (acs_plot_rules._from_brief):
 *  the streets it names, their widths, and the setbacks it states, front/back/sides read from the
 *  entrance street or the north assumed when none is known. */
export function briefPlot(brief, {streets=[], streetWidth=null, streetWidths={}, setbacks={}} = {}) {
  const out = {streets:[...streets], streetWidth, streetWidths:{...streetWidths}, setbacks:{...setbacks}};
  if (!String(brief ?? '').trim()) return out;
  const {sides, widths, loose} = briefStreets(brief);
  // None typed, or one of those described: the words name the others.
  if (out.streets.length < sides.length && out.streets.every(s => sides.includes(s)))
    out.streets = [...out.streets, ...sides.filter(s => !out.streets.includes(s))].slice(0, MAX_STREETS);
  const front = out.streets[0] ?? null;
  if (out.streetWidth == null) {
    if (front != null && widths[front] != null) out.streetWidth = widths[front];
    else if (loose != null && out.streets.length <= 1 && sides.length <= 1) out.streetWidth = loose;
  }
  for (const side of out.streets.slice(1)) if (out.streetWidths[side] == null && widths[side] != null) out.streetWidths[side] = widths[side];
  const street = front || 'N', stated = {};
  for (const {side, metres} of statedSetbacks(brief)) {
    const edges = side === 'all' ? SIDES : side === 'front' ? [street] : side === 'back' ? [BACK[street]]
      : side === 'sides' ? AROUND[street] : SIDES.includes(side) ? [side] : [];
    for (const edge of edges) stated[edge] = Math.max(stated[edge] ?? 0, metres);   // a side said twice: the larger
  }
  for (const [edge, value] of Object.entries(stated)) if (out.setbacks[edge] == null && value >= 0 && value <= 30) out.setbacks[edge] = value;
  return out;
}

// Mirrors acs_plot_rules.resolve for the numbers shown before generation.
/** Is this brief one villa/house? Mirrors the server reading: the signed-in form
 *  appends «نوع المشروع: سكني / عمارة / فيلا» to every residential brief, so that
 *  category line is ignored; «بيت الدرج» is a stair core, not a house; apartment
 *  words win; and a confirmed count above one flat is never a villa. */
export function villaBrief(text, total = null) {
  return briefSays(text) === 'single_dwelling' && (!total || total === 1);
}
// The same word lists as acs_residential_access._brief_says: whole words with
// optional Arabic conjunction/preposition/article prefixes and pronoun suffixes.
// Plural or dual houses (فلل، بيوت، فيلتين) are several dwellings; any
// apartment word wins.
const OWNER = '(?:ي|ه|ها|نا|كم|هم)';
const feminine = (stem, dual = false) => stem + '(?:[ةه]|ت' + (dual ? '(?:ين|ان)|ت' : '') + OWNER + ')';
const wholeWords = stems => new RegExp('(?<![\\p{L}\\p{N}_])(?:و|ف)?(?:لل|ب|ل|ك)?(?:ال)?(?:' + stems.join('|') + ')' + OWNER + '?(?![\\p{L}\\p{N}_])', 'iu');
const HOUSE = wholeWords(['فيلا', feminine('فيل'), feminine('فل'), 'بيت', 'منزل', 'قصر', 'دوبلكس', 'دبلكس', 'تاون\\s*هاوس', 'villa', 'house', 'townhouse']);
const APARTMENT = wholeWords([feminine('شق', true), 'شقق', feminine('عمار', true), 'عمائر', 'apartments?', 'flats?', 'condo(?:minium)?s?']);
// «تاون هاوس» is one dwelling; «دوبلكس وحدتين» two, «4 تاون هاوس» four (study corpus 2026-12-10).
const UNITS = /وحدات\s+سكني[ةه]|residential\s+units|(?<![\p{L}\p{N}_])[وب]?وحدت(?:ين|ان)(?![\p{L}\p{N}_])|(?<![\p{L}\p{N}_.])(?:[2-9]|[0-9]{2,}|اثن|ثلاث|اربع|خمس|ست|سبع|ثمان|تسع|عشر)\S*\s+تاون\s*هاوس/iu;
// B10: a villa with units (acs_residential_access.VILLA_WITH_UNITS), one villa or house
// word (never a dual or plural one) and a flat word that is not ruled out; a tower with a
// «فيلا معلقة» and a home office («مكتب منزلي») are not one.
const NOT_WORD = '(?<![\\p{L}\\p{N}_])', END = '(?![\\p{L}\\p{N}_])';
const VILLA_ONE = wholeWords(['فيلا', feminine('فيل'), feminine('فل'), 'بيت', 'منزل', 'villa', 'house']);
const FLAT = wholeWords([feminine('شق', true), 'شقق', 'apartments?', 'flats?']);
const BLOCK = wholeWords([feminine('عمار', true), 'عمائر']);
const HOME_ADJECTIVE = new RegExp(NOT_WORD + '(?:ال)?منزلي[ةه]?' + END, 'gu');
const TOWER = new RegExp(NOT_WORD + '(?:و|ف)?(?:ال)?(?:برج|ابراج)' + END + '|(?:فيلا|فيل[ةه]|فلل|فل[ةه])\\s+(?:ال)?معلق', 'u');
// A word ruled out just before it («فيلا بدون شقق»، «ما نبي شقة للإيجار»): acs_residential_access._ruled_out.
const RULED_OUT = new RegExp(String.raw`(?:^|\s)(?:` + NEGATION + String.raw`|دون)[^\S\n]+(?:` + IN_CLAUSE + String.raw`){0,1}$`, 'iu');
const kept = (re, t) => [...t.matchAll(new RegExp(re.source, re.flags.includes('g') ? re.flags : re.flags + 'g'))]
  .filter(m => !RULED_OUT.test(t.slice(Math.max(0, m.index - 40), m.index)));
const clean = text => String(text || '').replace(/^\s*نوع المشروع\s*:.*$/gm, ' ').replace(/[أإآ]/g, 'ا')
  .replace(/بيت\s+(?:ال)?(?:درج|سلم|مصعد)/g, ' ');
/** 'single_dwelling', 'villa_with_units', 'apartments' or null, as the server reads a brief. */
export function briefSays(text) {
  const t = clean(text);
  if (kept(FLAT, t).length && VILLA_ONE.test(t.replace(HOME_ADJECTIVE, ' ')) && !TOWER.test(t)) return 'villa_with_units';
  if (kept(APARTMENT, t).length || UNITS.test(t)) return 'apartments';
  return HOUSE.test(t) ? 'single_dwelling' : null;
}
/** «عمارة» named: a villa with units so described keeps an apartment building's rules. */
export const namesBlock = text => kept(BLOCK, clean(text)).length > 0;
// The flats a villa with units writes (acs_residential_access.villa_units).
const COUNT = '([0-9]{1,2}|اثن(?:ين|تين|ان|تان)|ثنتين|ثلاث[ةه]?|اربع[ةه]?|خمس[ةه]?|ست[ةه]?|سبع[ةه]?|ثمان(?:ي[ةه]?)?|تسع[ةه]?|عشر[ةه]?)';
const COUNT_WORDS = [['اثن',2],['ثنت',2],['ثلاث',3],['اربع',4],['خمس',5],['ست',6],['سبع',7],['ثمان',8],['تسع',9],['عشر',10]];
const FLATS_N = new RegExp('(?<![\\p{L}\\p{N}_.])[وب]?' + COUNT + '\\s+شقق' + END, 'gu');
const FLATS_TWO = new RegExp(NOT_WORD + '(?:و|ف)?(?:لل|ب|ل)?(?:ال)?شقت(?:ين|ان)' + END, 'gu');
const FLAT_ONE = new RegExp(NOT_WORD + '(?:و|ف)?(?:لل|ب|ل)?(?:ال)?شق[ةه]' + END, 'gu');
const ANNEX_FLAT = new RegExp('ملحق[^،.؛:\\n]{0,30}?شق[ةه]' + END, 'gu');
const SPLIT = new RegExp(NOT_WORD + '(?:مقسوم|مقسم|محول)[ةه]\\s+(?:(?:الى|ل)\\s*)?(?:' + COUNT
  + '\\s+(?:شقق|وحدات)|(?:ال)?شقت(?:ين|ان))' + END, 'gu');
const countOf = word => word == null ? 2 : /^[0-9]+$/.test(word) ? Number(word)
  : (COUNT_WORDS.find(([stem]) => word.startsWith(stem)) || [null, 1])[1];
/** {flats, annex, split} for a villa with units, else null (acs_residential_access.villa_units). */
export function villaUnits(text) {
  if (briefSays(text) !== 'villa_with_units') return null;
  const t = clean(text).replace(/[٠-٩]/g, c => String(c.charCodeAt(0) - 0x660)).replace(/[۰-۹]/g, c => String(c.charCodeAt(0) - 0x6f0));
  const split = kept(SPLIT, t);
  if (split.length) return {flats:Math.max(countOf(split[0][1]), 2), annex:false, split:true};
  const annex = kept(ANNEX_FLAT, t).length > 0, rest = t.replace(ANNEX_FLAT, ' ');
  const counts = [...kept(FLATS_N, rest).map(m => countOf(m[1])), ...kept(FLATS_TWO, rest).map(() => 2), ...kept(FLAT_ONE, rest).map(() => 1)];
  return {flats:Math.max((counts.length ? Math.max(...counts) : 0) + (annex ? 1 : 0), 1), annex, split:false};
}
/** The units the plot counts for a villa with units, or null (acs_plot_rules.villa_units):
 *  the flats count of step ١ («عدد الشقق») wins over the brief's. */
export function villaWithUnits(text, total = null) {
  const found = namesBlock(text) ? null : villaUnits(text);
  if (!found) return null;
  const given = Number.isInteger(total) && total >= 1;
  const flats = given ? total : found.flats;
  return {...found, flats, source:given ? 'user' : 'brief', units:flats + (found.split ? 0 : 1)};
}
// Arabic number agreement: شقة واحدة، شقتان، 3 شقق، 11 شقة; دور واحد، دوران، 3 أدوار، 11 دورًا.
const agree = (n, one, two, few, many, single) => n === 1 ? one : n === 2 ? two
  : (n % 100 >= 3 && n % 100 <= 10) ? n+' '+few : n % 100 >= 11 ? n+' '+many : n+' '+single;
// `after === true` (never a map index): the count follows a verb or a preposition («ذكرت شقتين»، «في دورين»).
export const flatsWords = (n, after = false) => agree(n, 'شقة واحدة', after === true ? 'شقتين' : 'شقتان', 'شقق', 'شقة', 'شقة');
export const floorsWords = (n, after = false) => agree(n, 'دور واحد', after === true ? 'دورين' : 'دوران', 'أدوار', 'دورًا', 'دور');
export const stallsWords = n => agree(n, 'موقف واحد', 'موقفان', 'مواقف', 'موقفًا', 'موقف');
/** «مسكن المالك وشقتان» / «الفيلا مقسومة 4 شقق» (acs_plot_rules.villa_units_text). */
export const villaUnitsText = u => u.split ? 'الفيلا مقسومة '+flatsWords(u.flats)
  : u.annex && u.flats === 1 ? 'مسكن المالك وشقة الملحق'
  : 'مسكن المالك و'+flatsWords(u.flats)+(u.annex ? '، منها شقة الملحق' : '');
export const VILLA_UNITS_FRONTAGE = 12, VILLA_UNITS_FRONTAGE_ATTACHED = 10;
/** The frontage told against clause 1-4 (11), or '' (acs_plot_rules.villa_units_frontage_note). */
export function villaUnitsFrontageNote(frontage) {
  if (frontage >= VILLA_UNITS_FRONTAGE - 0.01) return '';
  return 'عرض الأرض على الشارع '+fmt(frontage)+' م، أقل من 12 م التي يشترطها البند لفصل الفيلا المنفصلة إلى وحدات سكنية (10 م للفلل المتصلة وشبه المتصلة)'
    +(frontage >= VILLA_UNITS_FRONTAGE_ATTACHED - 0.01 ? '. هل الفيلا متصلة أو شبه متصلة؟ إن لم تكن فتحقق من الأمانة أو البلدية قبل اعتماد الشقق.'
      : '، وأقل من 10 م للمتصلة؛ قد لا تُقبل الوحدات المستقلة على هذه الأرض، فتحقق من الأمانة أو البلدية قبل اعتماد الشقق.')
    +' — البند 1-4 (11) من اشتراطات المباني السكنية.';
}

// stall: [width, depth] (a confirmed program may state its own); building: the
// confirmed building [width, depth], whose ground floor holds pilotis parking.
// streetWidths: {side: width} of the side streets (the front's is streetWidth).
// villaUnits: acs_plot_rules.villa_units (villaWithUnits) for a villa with units: the
// villa's setbacks and coverage, its parking and one space for every other unit.
export function preview({villa=false, villaUnits=null, levels=1, units=null, width, depth, streets=[], streetWidth=null, streetWidths={},
                         setbacks={}, coverage=null, placement='front_setback', count=null, stall=[STALL_W, STALL_D], building=null,
                         noBasement=null}) {
  const villaRules = villa || !!villaUnits;
  const d = villaRules ? DEFAULTS.villa : DEFAULTS.apartments, warnings = [];
  const W = Number(width), D = Number(depth);
  if (!(W > 0 && D > 0)) return {ready:false, warnings:['أدخل عرض الأرض وعمقها لحساب المساحة القابلة للبناء.']};
  const street = streets.length ? streets : ['N'], primary = street[0];
  const sw = streetWidth ?? ASSUMED_STREET_WIDTH;
  const neighbor = levels > 5 ? d.neighborTall : d.neighbor;
  const out = {}, sources = {};
  for (const side of SIDES) {
    if (setbacks[side] != null) { out[side] = setbacks[side]; sources[side] = 'user'; continue; }
    out[side] = round2(side === primary ? (villaRules && sw >= 30 ? d.frontWide : Math.max(d.frontMin, sw / 5))
      : street.includes(side) ? Math.max(d.streetMin, (streetWidths[side] ?? ASSUMED_STREET_WIDTH) / 5) : neighbor);
    sources[side] = 'default';
  }
  const cov = coverage ?? d.coverage;
  const regulatory = villaRules ? (W * D <= 400 ? 1 : 2) + (villaUnits ? villaUnits.units - 1 : 0)
    : (units ? Math.ceil(1.5 * units - 1e-9) : null);
  const required = placement === 'none' ? 0 : (count ?? regulatory);
  const [stallW, stallD] = stall;
  let x0 = out.W, x1 = W - out.E, z0 = out.N, z1 = D - out.S;
  if (placement === 'front_setback' && required > 0 && out[primary] < stallD) {
    if (primary === 'N') z0 = stallD; else if (primary === 'S') z1 = D - stallD;
    else if (primary === 'W') x0 = stallD; else x1 = W - stallD;
  }
  if (x1 - x0 < 3 || z1 - z0 < 3) return {ready:false, setbacks:out, sources, coverage:cov, required,
    warnings:['الارتدادات لا تترك مساحة بناء كافية (أقل من 3 م). راجع الارتدادات أو مكان المواقف.']};
  const cap = cov * W * D;
  if ((x1 - x0) * (z1 - z0) > cap + 1e-6) {
    if (primary === 'N' || primary === 'S') { const depthCap = Math.floor(cap / (x1 - x0) * 100) / 100; if (primary === 'N') z1 = z0 + depthCap; else z0 = z1 - depthCap; }
    else { const widthCap = Math.floor(cap / (z1 - z0) * 100) / 100; if (primary === 'W') x1 = x0 + widthCap; else x0 = x1 - widthCap; }
  }
  // The land less its setbacks, to the walls' outer faces: acs_plot_rules envelope_faces, and the
  // 'envelope' of acs_plot_rules.summary that the plan draws (live QA 2026-12-10, H1).
  const envelope = [round2(x0), round2(z0), round2(x1 - x0), round2(z1 - z0)], area = envelope[2] * envelope[3];
  const frontage = primary === 'N' || primary === 'S' ? W : D;
  const parkingArea = building ? building[0] * building[1] : area;
  let capacity = null;
  if (placement === 'front_setback' && required > 0) capacity = Math.max(0, Math.floor((frontage - PATH_W) / stallW + 1e-9) - 1);
  else if (placement === 'pilotis') capacity = Math.floor((parkingArea - PILOTIS_CORE_M2) / PILOTIS_M2_PER_STALL + 1e-9);
  // The required count is the owner's, or the stated regulatory default: an assumption they can lower.
  const requiredSource = count != null ? 'user' : 'default';
  const basis = requiredSource === 'user' ? 'من إدخالك'
    : villaUnits ? 'افتراض نظامي: '+(W * D <= 400 ? 'موقف' : 'موقفان')+' للفيلا وموقف لكل وحدة غيرها ('+villaUnitsText(villaUnits)+')'
    : villa ? 'افتراض نظامي لفيلا على أرض '+fmt(W * D)+' م²'
    : 'افتراض نظامي: 1.5 موقف لكل شقة × '+flatsWords(units)+' مقربة للأعلى';
  if (required == null && placement !== 'none') warnings.push('حدّد عدد الشقق أو عدد المواقف حتى تُحجز المواقف.');
  // A shortfall in two plain sentences (owner QA 2026-11-29, R-3): what is short,
  // then the ways out. Final audit FA-4: the regulatory default offered no lower count,
  // though it is an assumption the owner can lower (the server then notes it is below
  // the default); every way out is offered: fewer stalls, under the building, a basement.
  // The stalls are counted on the primary street's frontage alone (acs_plot_rules does the
  // same, and draws them there); a corner plot is told so rather than counted twice.
  if (capacity != null && required != null && capacity < required) {
    const fit = Math.max(capacity, 0), under = placement === 'pilotis', flats = under && requiredSource !== 'user';
    const head = (requiredSource === 'user' ? 'عدد المواقف الذي أدخلته '+required
      : 'المواقف المطلوبة '+required+' ('+(villaUnits ? 'للفيلا وموقف لكل وحدة غيرها' : villa ? 'لفيلا على أرض '+fmt(W * D)+' م²' : '1.5 لكل شقة × '+flatsWords(units))+')')
      +' ولا يتسع '+(under ? 'الدور الأرضي تحت المبنى' : 'الارتداد الأمامي')+' إلا لـ'+fit+'.';
    const lower = fit > 0 ? 'قلّل «عدد المواقف» إلى '+fit+(flats ? ' أو عدد الشقق' : '')+'، أو ' : flats ? 'قلّل عدد الشقق، أو ' : '';
    const none = '«'+(noBasement ? NO_BASEMENT_CHOICE : 'في قبو')+'»';
    warnings.push(head+' '+lower+'اختر في «مكان المواقف» '+(under ? none : '«تحت المبنى» أو '+none)+noBasementWhy(noBasement)+'.'
      +(!under && street.length > 1 ? ' تُحسب المواقف على واجهة الشارع الرئيسي وحدها.' : ''));
  }
  if (placement === 'pilotis' && levels < 2) warnings.push('المواقف تحت المبنى تحتاج دورين على الأقل.');
  // Told, never refused: the municipality decides (acs_plot_rules: PLOT_VILLA_UNITS_FRONTAGE).
  if (villaUnits && villaUnitsFrontageNote(frontage)) warnings.push(villaUnitsFrontageNote(frontage));
  if (placement === 'none' && regulatory) warnings.push('اخترت عدم تخصيص مواقف؛ الاشتراط الافتراضي '+stallsWords(regulatory)+' وستظهر ملاحظة في المراجعة.');
  // The default ratios name the upper storeys' ratio too; a ratio the user gave is theirs.
  const coverageWords = coverage == null ? d.coverageWords : '';
  return {ready:true, setbacks:out, sources, coverage:cov, coverageUpper:coverage == null ? d.coverageUpper : null, coverageWords, envelope, area, share:area / (W * D), required, requiredSource, basis, regulatory, capacity,
    frontage, warnings, ok:!warnings.some(w => /لا يتسع|تحتاج دورين|لا تترك/.test(w))};
}

// The server's deterministic plot refusals (acs_plot_rules.resolve), checked on the
// request about to be sent and before the paid confirmation: a plot the server would
// refuse never reaches the paid dialog. Same inputs as the server: the confirmed
// requirements, the brief, the plot block and a confirmed program card, which fills
// what the plot block leaves empty. Returns null, or {code, message} in Arabic.
// The checks the server makes later from the chosen option (flat area, the pilotis
// flat count) are not repeated here; the server still refuses them before any call.
// ``chosen``: the building type he picked (acs_plot_rules.dwelling). Setbacks only read in his words
// that leave no room for what is confirmed are no refusal: {doubt}, said before the start, which
// then goes without them (acs_plot_rules.resolve).
export function plotPreflight({brief='', requirements=[], plot={}, program=null, chosen=null}) {
  const confirmed = metric => {
    const values = new Set((requirements || []).filter(r => r && r.metric === metric && r.expected != null).map(r => r.expected));
    return values.size === 1 ? [...values][0] : null;
  };
  const num = v => typeof v === 'number' && Number.isFinite(v);
  const W = confirmed('site_width_m'), D = confirmed('site_depth_m');
  if (!(num(W) && num(D) && W > 0 && D > 0))
    return {code:'PLOT_SITE_REQUIRED', message:'أدخل عرض الأرض وعمقها حتى تُحسب المساحة القابلة للبناء بعد الارتدادات.'};
  const said = briefSays(brief), count = confirmed('unit_count');
  const villaUnits = villaWithUnits(brief, Number.isInteger(count) ? count : null);
  const picked = !villaUnits && (chosen === 'villa' || chosen === 'apartment');
  const villa = picked ? chosen === 'villa' && (count == null || count === 1)
    : (said === 'single_dwelling' && (count == null || count === 1)) || (said === null && count === 1);
  const lv = confirmed('level_count'), levels = Number.isInteger(lv) && lv > 0 ? lv : 1;
  const units = villaUnits ? villaUnits.units : Number.isInteger(count) && count > 0 ? count : (villa ? 1 : null);
  const card = program && typeof program === 'object' ? program : null;
  const site = card?.site || {}, parking = card?.parking || {};
  const streets = plot.streets?.length ? plot.streets : (site.street_sides || []).filter(s => SIDES.includes(s)).slice(0, MAX_STREETS);
  // Each side street's width: the plot block's, else the confirmed program's (acs_plot_rules._from_program).
  const streetWidths = {};
  for (const side of streets.slice(1)) {
    const given = plot.street_widths_m?.[side], stated = site.street_widths_m?.[side];
    if (num(given)) streetWidths[side] = given; else if (num(stated)) streetWidths[side] = stated;
  }
  const frontWidth = num(plot.street_width_m) ? plot.street_width_m : num(plot.street_widths_m?.[streets[0]]) ? plot.street_widths_m[streets[0]]
    : num(site.street_width_m) ? site.street_width_m : num(site.street_widths_m?.[streets[0]]) ? site.street_widths_m[streets[0]] : null;
  const setbacks = {};
  for (const side of SIDES) {
    const given = plot.setbacks_m?.[side], stated = site.setbacks_m?.[side];
    if (num(given)) setbacks[side] = given; else if (num(stated)) setbacks[side] = stated;
  }
  // What is still empty, from the brief's own words (acs_plot_rules.resolve(brief_words=True)).
  const filled = briefPlot(brief, {streets, streetWidth:frontWidth, streetWidths, setbacks});
  let placement = plot.parking?.placement || 'front_setback';
  const ground = Array.isArray(card?.levels) && card.levels.length ? card.levels[0] : null;
  if (placement === 'front_setback' && ground && !ground.units?.length && (ground.use === 'parking' || parking.placement === 'pilotis')) placement = 'pilotis';
  const sw = parking.stall_width_m, sd = parking.stall_depth_m;
  const stall = num(sw) && num(sd) && sw >= 1.8 && sw <= 8 && sd >= 1.8 && sd <= 8 ? [sw, sd] : [STALL_W, STALL_D];
  let bw = confirmed('building_width_m'), bd = confirmed('building_depth_m');
  if (!(num(bw) && num(bd)) && num(site.footprint?.width_m) && num(site.footprint?.depth_m)) [bw, bd] = [site.footprint.width_m, site.footprint.depth_m];
  const building = num(bw) && num(bd) ? [bw, bd] : null;
  const count0 = Number.isInteger(plot.parking?.count) ? plot.parking.count : Number.isInteger(parking.count) ? parking.count : null;
  const read = Object.fromEntries(SIDES.filter(s => num(filled.setbacks[s]) && !num(setbacks[s])).map(s => [s, filled.setbacks[s]]));
  const judge = lines => {
    const p = preview({villa, villaUnits, levels, units, width:W, depth:D, streets:filled.streets, streetWidth:filled.streetWidth,
      streetWidths:filled.streetWidths, setbacks:lines, coverage:num(plot.max_coverage) ? plot.max_coverage : null, placement, count:count0, stall, building,
      noBasement:basementRuledOut(brief)});
    // ``reason`` alone is what step ١ shows before the option cards; ``message`` adds
    // what a refusal at the paid step also has to say.
    const refuse = (code, reason) => ({code, reason, message:reason+' لم يُرسل أي طلب إلى الذكاء الاصطناعي؛ عدّل «الأرض والارتدادات والمواقف» في الخطوة 1.'});
    if (p.required == null && placement !== 'none') return refuse('PLOT_PARKING_COUNT_REQUIRED', 'حدّد عدد الشقق أو عدد المواقف المطلوبة حتى تُحجز المواقف.');
    if (!p.ready) return refuse('PLOT_ENVELOPE_EMPTY', p.warnings.join(' '));
    if (building && (building[0] > p.envelope[2] + 0.01 || building[1] > p.envelope[3] + 0.01))
      return refuse('PLOT_BUILDING_EXCEEDS_ENVELOPE', 'أبعاد المبنى المؤكدة '+fmt(building[0])+' × '+fmt(building[1])+' م أكبر من المساحة القابلة للبناء بعد الارتدادات '
        +fmt(p.envelope[2])+' × '+fmt(p.envelope[3])+' م. صغّر المبنى أو راجع الارتدادات.');
    if (placement === 'front_setback' && p.capacity != null && p.capacity < p.required)
      return refuse('PLOT_PARKING_DOES_NOT_FIT', p.warnings.find(w => w.includes('لا يتسع')));
    if (placement === 'pilotis' && levels < 2) return refuse('PLOT_PILOTIS_NEEDS_LEVELS', 'المواقف تحت المبنى تحتاج دورين على الأقل: دور أرضي للمواقف وفوقه الشقق.');
    if (placement === 'pilotis' && p.capacity < p.required) return refuse('PLOT_PARKING_DOES_NOT_FIT', p.warnings.find(w => w.includes('لا يتسع')));
    return null;
  };
  const refused = judge(filled.setbacks);
  return refused && Object.keys(read).length && SETBACK_REFUSALS.has(refused.code) && !judge(setbacks) ? {doubt:setbacksLeft(read)} : refused;
}
const SETBACK_REFUSALS = new Set(['PLOT_ENVELOPE_EMPTY','PLOT_BUILDING_EXCEEDS_ENVELOPE','PLOT_PARKING_DOES_NOT_FIT']);
// The sentence of acs_plot_rules.setbacks_left.
export const setbacksLeft = read => 'قرأنا في وصفك ارتدادات ('+SIDES.filter(s => s in read).map(s => SIDE_AR[s]+' '+fmt(read[s])+' م').join('، ')
  +') لا يتسع معها مبناك أو مواقفه في أرضك، فلم نأخذ بها. إن كانت لأرضك فاكتبها في خانات الارتدادات.';

export function summaryText(p, placement) {
  if (!p.ready) return p.warnings.join(' ');
  const [, , w, d] = p.envelope;
  let text = 'المساحة القابلة للبناء ≈ '+fmt(w)+' × '+fmt(d)+' م = '+fmt(p.area)+' م² ('+Math.round(p.share*100)+'٪ من الأرض) بعد الارتدادات'
    +(p.sources && Object.values(p.sources).includes('default') ? ' (بعضها افتراضي)' : '')+' ونسبة بناء '+Math.round(p.coverage*100)+'٪'+(p.coverageWords ? ' '+p.coverageWords : '')+'.';
  if (placement === 'pilotis') text += ' الدور الأرضي للمواقف والمدخل، والشقق في الأدوار فوقه.';
  // The parking requirement against the capacity, before any paid request. Final audit
  // FA-4: a shortfall's sentence is said once, in the alert above the confirmation
  // (ui/plot-rules.mjs); the summary keeps the numbers.
  const short = p.capacity != null && p.required != null && p.capacity < p.required;
  if (p.required) text += ' المواقف المطلوبة '+p.required+(p.basis ? ' ('+p.basis+')' : '')
    +(p.capacity != null ? '؛ السعة التقديرية '+p.capacity+(placement === 'pilotis' ? ' في الدور الأرضي' : ' في الارتداد الأمامي')+(short ? '، أقل من المطلوب' : '') : '')+'.';
  return [text, ...p.warnings.filter(w => !(short && w.includes('لا يتسع')))].join(' ');
}

// The entrance (front) street of a plot on several streets: the one chosen, else the
// widest stated, else the first listed. {front, why}: why is 'chosen', 'widest' or 'first'.
export function frontStreet(sides, widths = {}, chosen = '') {
  if (sides.includes(chosen)) return {front:chosen, why:'chosen'};
  let front = '', best = -1;
  for (const side of sides) if (widths[side] != null && widths[side] > best) { front = side; best = widths[side]; }
  return front ? {front, why:'widest'} : {front:sides[0] || '', why:'first'};
}

// The `plot` command block. Throws Arabic errors for unreadable input.
// streets: the sides with a street; streetWidths: {side: text} each street's own width;
// front: the entrance street chosen ('' = the widest stated, else the first listed);
// streetWidth: the front street's width (the field before a plot could have several).
export function plotCommand({streets=[], streetWidth='', streetWidths={}, front='', setbacks={}, coverage='', placement='front_setback', count='', landing=false}) {
  const number = (text, label, lo, hi) => {
    const v = parseNumber(text);
    if (v == null) return null;
    if (!Number.isFinite(v) || v < lo || v > hi) throw new Error('راجع '+label+': أدخل رقمًا بين '+lo+' و'+hi+'.');
    return v;
  };
  const given = streets.filter(Boolean);
  if (given.some(s => !SIDES.includes(s))) throw new Error('اختر جهة الشارع: الشمال أو الشرق أو الجنوب أو الغرب.');
  if (new Set(given).size !== given.length) throw new Error('كل شارع يجب أن يكون على جهة مختلفة.');
  if (given.length > MAX_STREETS) throw new Error('اختر من شارع واحد إلى أربعة شوارع.');
  const widths = {};
  for (const side of given) { const v = number(streetWidths[side], 'عرض شارع '+SIDE_AR[side], 4, 120); if (v != null) widths[side] = v; }
  const {front:first} = frontStreet(given, widths, front);
  const sides = first ? [first, ...given.filter(s => s !== first)] : [];
  const plot = {streets:sides, setbacks_m:{}, parking:{placement}, landing_entries:!!landing};
  const width = widths[first] ?? number(streetWidth, 'عرض الشارع', 4, 120);
  if (width != null) plot.street_width_m = width;
  const others = Object.fromEntries(sides.slice(1).filter(s => widths[s] != null).map(s => [s, widths[s]]));
  if (Object.keys(others).length) plot.street_widths_m = others;
  for (const side of SIDES) { const v = number(setbacks[side], 'ارتداد '+SIDE_AR[side], 0, 30); if (v != null) plot.setbacks_m[side] = v; }
  const cov = number(coverage, 'نسبة البناء', 20, 100);
  if (cov != null) plot.max_coverage = round2(cov / 100);
  const n = number(count, 'عدد المواقف', 0, 500);
  if (n != null) { if (!Number.isInteger(n)) throw new Error('عدد المواقف يجب أن يكون عددًا صحيحًا.'); plot.parking.count = n; }
  if (!PLACEMENTS[placement]) throw new Error('اختر مكان المواقف.');
  return plot;
}

export const PLOT_SCOPE_NAMES = {plot_rules:'اشتراطات الأرض والمواقف (مدخلات وافتراضات معلنة)'};
export const PLOT_ISSUE_NAMES = {
  PLOT_OUTSIDE_ENVELOPE:'فراغات خارج المساحة القابلة للبناء',
  PLOT_COVERAGE_EXCEEDED:'نسبة البناء أكبر من الحد',
  PLOT_OPENING_ON_BOUNDARY:'فتحة على حد أرض الجار',
  PLOT_WINDOW_TOO_CLOSE:'نافذة قريبة من حد الجار',
  PLOT_WINDOW_BELOW_DEFAULT:'نافذة على ارتداد أقل من الافتراض النظامي',
  PLOT_PARKING_SHORTFALL:'المواقف أقل من المطلوب',
  PLOT_PARKING_NOT_PROVIDED:'لا مواقف في هذا المقترح',
  PLOT_NOT_GIVEN:'لم تُذكر أبعاد الأرض، فلم تُفحص الارتدادات',   // acs_plot_rules.plot_not_given
  PLOT_UPPER_EXTERIOR_DOOR:'باب خارجي في دور علوي',
  PLOT_UPPER_TERRACE_DOOR:'باب علوي على سطح الدور الأسفل',
  PLOT_UPPER_STREET_DOOR:'مدخل من شارع عند دور علوي',
  PLOT_UPPER_OPEN_EDGE:'جانب مفتوح بلا حاجز في دور علوي',
  PLOT_UPPER_ENTRANCE_LOBBY:'بهو المدخل يتكرر في دور علوي',
  PLOT_ENTRANCE_NOT_ON_STREET:'المدخل لا يطل على الشارع',
  PLOT_VILLA_UNITS_FRONTAGE:'عرض الأرض على الشارع أقل مما يشترطه فصل الفيلا إلى وحدات',   // B10, clause 1-4 (11)
  PLOT_BACK_YARD_NO_DOOR:'حوش خلفي بلا باب من المبنى',   // acs_plot_rules.back_yard_note (round 6)
  SITE_RAMP_SLOPE_MISMATCH:'ميل المنحدر المكتوب لا يطابق أبعاده',   // acs_site_features.slope_notes (review 52)
  SITE_ITEM_NOT_DRAWN:'عنصر في الموقع لم يُرسم بعد',   // acs_site_features.undrawn_notes (G-65)
  SITE_ITEM_OUTLINE_ONLY:'عنصر في الموقع مرسوم بحدوده واسمه فقط',   // the same
  // The collapsed review and the approval line show only this title.
  SITE_PLOT_SIZE_MISSING:'أبعاد الأرض مطلوبة لفحص السور',
  SITE_BOUNDARY_MISSING:'السور المطلوب غائب عن المخطط',
  SITE_BOUNDARY_UNWANTED:'رُسم سور رغم طلب أرض مفتوحة',
  SITE_BOUNDARY_PARTIAL_FULL:'السور يحيط بالأرض رغم طلب سور جزئي',
  SITE_BOUNDARY_PARTIAL_PENDING:'السور الجزئي بانتظار رسم تفصيلي',
  SITE_BOUNDARY_ASSUMPTION:'سماكة السور المفترضة وفتحات البوابات',
  SITE_BOUNDARY_MISMATCH:'ارتفاع السور يختلف عن المطلوب',
  SITE_BOUNDARY_HEIGHT:'ارتفاع السور يحتاج تحديدًا',
  SITE_BOUNDARY_TOO_SMALL:'مساحة الأرض لا تتسع للسور',
  SITE_BOUNDARY_NO_GATE:'السور بلا فتحة دخول محددة',
  SITE_BOUNDARY_ROOM:'السور يتقاطع مع المبنى',
  SITE_GATE_NOT_MEASURED:'قياسات البوابة تحتاج مراجعة',
  SITE_GATE_OUTSIDE:'عرض البوابة لا يناسب حد الأرض',
  SITE_GATE_OVERLAP:'تلامس أو تداخل بين بوابتين',
  SITE_GATE_CORNER:'البوابة تتقاطع مع ركن السور',
  SITE_GATE_PROXIMITY:'المسافة إلى البوابة تحتاج مراجعة',
  SITE_GATES_PEDESTRIAN:'عدد بوابات المشاة يختلف عن المطلوب',
  SITE_GATES_CAR:'عدد بوابات السيارات يختلف عن المطلوب',
  SITE_STALL_COUNT:'عدد المواقف يختلف عن المطلوب',
  SITE_STALL_NOT_MEASURED:'أبعاد المواقف غير مكتملة',
  SITE_STALL_OUTSIDE:'موقف يتجاوز المساحة المخصصة له',
  SITE_STALL_OVERLAP:'موقف يتداخل مع السور أو موقف آخر',
  SITE_STALL_ROOM:'موقف يتداخل مع المبنى',
  SITE_STALL_LIMIT:'عدد المواقف يتجاوز حد الرسم',
  PLOT_ENTRY_NOT_ON_LANDING:'مدخل الشقة ليس على بسطة الدرج',
  PLOT_UNIT_AREA_OFF_TARGET:'مساحة الشقة بعيدة عن التقدير',
  PLOT_ZONING_MAJLIS_FAR:'المجلس بعيد عن المدخل',
  PLOT_ZONING_BEDROOM_AT_ENTRY:'غرفة نوم عند باب المدخل',
  PLOT_RULES_INVALID:'بيانات الأرض في النسخة غير صالحة',
  PLOT_SETBACK_VIOLATED:'فراغات داخل ارتداد ذكرته في وصفك',   // acs_plot_rules.default_check (review 2026-12-01 #8)
};

// Drawing data for the plan: the dashed buildable envelope and, on the ground
// floor, the stalls the server derived. No authority: display only.
// The drawing shows the requested stalls, never the estimated capacity; a
// summary from an older server listed every stall that fits, so cap it here.
export function drawnStalls(parking) {
  const stalls = Array.isArray(parking?.stalls) ? parking.stalls : [];
  return Number.isInteger(parking?.required) && parking.required >= 0 ? stalls.slice(0, parking.required) : stalls;
}
export function overlay(summary, levelIndex) {
  if (!summary || !Array.isArray(summary.envelope)) return [];
  const [x, z, w, d] = summary.envelope;
  const shapes = [{tag:'rect', attrs:{x, y:z, width:w, height:d, fill:'none', stroke:'#2a9d8f', 'stroke-width':.08, 'stroke-dasharray':'.45 .3', 'data-plot':'envelope'}}];
  if (levelIndex === 0) for (const [sx, sz, sw, sd] of drawnStalls(summary.parking))
    shapes.push({tag:'rect', attrs:{x:sx, y:sz, width:sw, height:sd, fill:'rgba(233,196,106,.25)', stroke:'#b08a2e', 'stroke-width':.04, 'data-plot':'stall'}});
  return shapes;
}
