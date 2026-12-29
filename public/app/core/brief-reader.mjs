// The structured program from the smart brief reader (acs_brief_reader.py):
// Arabic labels, the live checks shown while the owner edits the card, the
// owner-side preflight and the mapping onto the step-01 fields. The server
// validates the same program again before any generation uses it.
import {dwellings, dwellingFloors, flatHomes} from './floor-program.mjs';
import {roomSizes, plotNotice} from './brief-program.mjs';
export const SCHEMA = 'acs.brief-program/1';
export const SIDE_AR = {N:'الشمال',E:'الشرق',S:'الجنوب',W:'الغرب'};
export const POSITION_AR = {N:'الشمال',NE:'الشمال الشرقي',E:'الشرق',SE:'الجنوب الشرقي',S:'الجنوب',SW:'الجنوب الغربي',W:'الغرب',NW:'الشمال الغربي',center:'الوسط'};
export const ROLE_AR = {bedroom:'غرفة نوم',bathroom:'حمام',living:'صالة',majlis:'مجلس',dining:'سفرة',kitchen:'مطبخ',pantry:'مؤن',laundry:'غسيل',storage:'تخزين',office:'مكتب',dressing:'ملابس',maid_room:'خادمة',driver_room:'سائق',corridor:'ممر',entrance:'مدخل',terrace:'تراس',balcony:'شرفة',other:'آخر'};
export const OUTDOOR_AR = {pool:'مسبح',garden:'حديقة',seating:'جلسة',courtyard:'فناء',yard:'حوش',service_yard:'حوش خدمة',walkway:'ممر خارجي',outdoor_dining:'طعام خارجي',equipment:'غرفة معدات',other:'عنصر خارجي'};
export const STAIR_AR = {u_two_flights:'درج على شكل U بقلبتين وبسطة وسطية',straight:'درج مستقيم',l_shape:'درج على شكل L',spiral:'درج حلزوني'};
export const OUTPUT_AR = {furnished_plans:'مخططات أدوار مؤثثة',site_plan:'مخطط موقع بالأبعاد',outdoor_plan:'مخطط الأحواش والحديقة',section:'قطاع رأسي',views_3d:'مجسّم ثلاثي الأبعاد',floor_isolation:'عزل كل دور في المجسّم'};
// Outputs the signed-in workspace already produces (the 3D viewer has a floor selector).
export const OUTPUT_READY = new Set(['views_3d','floor_isolation']);
export const LIMITS = Object.freeze({side:[2,200],setback:[0,30],room:[0.5,40],count:[1,12],parking:[0,100],stall:[1.8,8],levels:30});

const fmt = v => String(Math.round(Number(v) * 100) / 100);
const num = v => typeof v === 'number' && Number.isFinite(v);
const counted = (unit, role) => unit.rooms.filter(r => r.role === role).reduce((n, r) => n + r.count, 0);
export const bedroomsOf = unit => counted(unit, 'bedroom');
export const bathroomsOf = unit => counted(unit, 'bathroom');

/** The building's own extent: footprint, else land less stated setbacks, else null. */
export function envelope(site) {
  const fp = site.footprint || {};
  if (num(fp.width_m) && num(fp.depth_m)) return [fp.width_m, fp.depth_m];
  if (!num(site.width_m) || !num(site.depth_m)) return null;
  const sb = site.setbacks_m || {};
  return [site.width_m - (sb.W || 0) - (sb.E || 0), site.depth_m - (sb.N || 0) - (sb.S || 0)];
}

/** Same arithmetic notes as acs_brief_reader.checks (a parity test keeps them equal). */
export function programChecks(program) {
  const site = program.site, sb = site.setbacks_m, notes = [];
  const {width_m:w, depth_m:d, area_m2:area, footprint:fp} = site;
  // B11: four deed sides whose opposite sides differ: the rectangle inside, its assumption said.
  const deed = site.sides_m || {};
  if (['N','E','S','W'].every(k => num(deed[k])) && (Math.abs(deed.N - deed.S) > 0.05 || Math.abs(deed.E - deed.W) > 0.05)) {
    const whole = num(area) ? area : (deed.N + deed.S) / 2 * (deed.E + deed.W) / 2, round = v => Math.round(v * 100) / 100;
    notes.push({code:'PLOT_NOT_RECTANGLE', message:plotNotice(round(Math.min(deed.N, deed.S) * Math.min(deed.E, deed.W)), round(whole), num(area))});
  } else if (num(w) && num(d) && num(area) && Math.abs(w * d - area) > Math.max(0.5, area * 0.01))
    notes.push({code:'SITE_AREA', message:'مساحة الأرض المذكورة ('+fmt(area)+' م²) لا تساوي العرض × العمق ('+fmt(w)+' × '+fmt(d)+' = '+fmt(w * d)+' م²).'});
  for (const [across, size, [a, b], label] of [[w, fp.width_m, ['W','E'], 'العرض'], [d, fp.depth_m, ['N','S'], 'العمق']]) {
    if ([across, size, sb[a], sb[b]].every(num) && Math.abs(sb[a] + size + sb[b] - across) > 0.05)
      notes.push({code:'STRIPS_' + (a === 'W' ? 'WIDTH' : 'DEPTH'), message:'في '+label+': ارتداد '+SIDE_AR[a]+' '+fmt(sb[a])+' + المبنى '+fmt(size)
        +' + ارتداد '+SIDE_AR[b]+' '+fmt(sb[b])+' = '+fmt(sb[a] + size + sb[b])+' م، والأرض '+fmt(across)+' م.'});
  }
  const env = envelope(site), holder = env && Math.min(...env) > 0 ? env[0] * env[1] : null;
  for (const level of program.levels) {
    const total = level.units.reduce((n, u) => n + u.rooms.reduce((m, r) => m + (num(r.width_m) ? r.width_m * r.depth_m * r.count : 0), 0), 0);
    if (holder != null && total > holder + 0.01)
      notes.push({code:'LEVEL_AREA', message:'مجموع المقاسات المستهدفة في '+level.name+' ('+fmt(total)+' م²) أكبر من مساحة المبنى ('+fmt(holder)+' م²) قبل الجدران والدرج.'});
    for (const unit of level.units) for (const [role, stated, label] of [['bedroom', unit.bedrooms, 'غرف النوم'], ['bathroom', unit.bathrooms, 'الحمامات']])
      if (stated != null && stated !== counted(unit, role))
        notes.push({code:'UNIT_' + role.toUpperCase() + 'S', message:'في '+level.name+': عدد '+label+' في الوصف '+stated+'، والمدرج في البرنامج '+counted(unit, role)+'.'});
  }
  return notes.slice(0, 24);
}

// The reading held to the brief's own words (acs_brief_reader.text_checks, a parity
// test): each room size the text states needs a room of its kind carrying it
// (±0.05 m a side, either order), and each size on the card must be written in the
// brief as a pair («4 × 5»، «4 في 5»). Research on reading the owner without guessing, 2026-12-08.
const PAIR = /(?<![0-9.])([0-9]+(?:\.[0-9]+)?)(?:\s*(?:م(?:تر)?\s*)?[×xX*]\s*|\s+(?:م(?:تر)?\s+)?في\s+)([0-9]+(?:\.[0-9]+)?)(?!\.?[0-9])/gu;
const plainDigits = text => String(text ?? '').replace(/[\u064B-\u0652\u0670\u0640]/gu, '')
  .replace(/[\u0660-\u0669]/g, c => String(c.charCodeAt(0) - 0x660)).replace(/[\u06F0-\u06F9]/g, c => String(c.charCodeAt(0) - 0x6F0))
  .replace(/\u066B/g, '.').replace(/\u066C/g, ',').toLowerCase();
const pairMatch = (have, want) => {
  const [a, b] = [...have].sort((x, y) => x - y), [x, y] = [...want].sort((p, q) => p - q);
  return Math.abs(a - x) <= 0.05 + 1e-9 && Math.abs(b - y) <= 0.05 + 1e-9;
};
// FB-47: a store room is «storage» or, for food, «pantry» on the card (acs_brief_reader._READER_KIN);
// a size said as a minimum («لا يقل عن 3 × 3») is kept by a larger room (acs_brief_check.keeps).
const READER_KIN = {store: ['storage', 'pantry']};
const keepsSize = (have, row) => {
  if (row.bound === 'min') {
    const h = [...have].sort((x, y) => x - y), w = [...row.sides].sort((x, y) => x - y);
    if (h.every((v, k) => v >= w[k] - 0.05 - 1e-9)) return true;
  }
  return pairMatch(have, row.sides);
};
// The popup asks for a whole-house total. Match the floor planner, which
// counts named rooms and tops them up to any larger per-floor minimum.
export function villaAllocation(program, brief) {
  if (program.building_type !== 'villa' || typeof brief !== 'string' || brief.split('إجمالي غرف النوم:').length !== 2) return null;
  const answer = /^إجمالي غرف النوم: ([1-9][0-9]{0,3}) (?:غرفة|غرف) نوم\.$/m.exec(brief);
  if (!answer) return null;
  const total = Number(answer[1]), count = program.levels.flatMap(l => l.units)
    .reduce((n, u) => n + Math.max(u.bedrooms ?? 0, bedroomsOf(u)), 0);
  const message = 'إجمالي غرف النوم المطلوب للفيلا '+total+'، والموزّع على الأدوار '+count+'. عدّل غرف النوم في الأدوار قبل تأكيد البطاقة.';
  return {total, count, issue:total === count ? null : {code:'VILLA_BEDROOMS_TOTAL', message}};
}
export function programTextChecks(program, brief) {
  if (typeof brief !== 'string' || !brief.trim()) return [];
  const issue = villaAllocation(program, brief)?.issue;
  const levels = program.levels, notes = issue ? [issue] : [], rooms = [];
  levels.forEach((level, i) => level.units.forEach(u => u.rooms.forEach(r => {if (num(r.width_m) && num(r.depth_m)) rooms.push([i, r]);})));
  const sized = roomSizes(brief);
  for (const row of sized) {
    const on = Number.isInteger(row.level) && row.level >= 0 && row.level < levels.length ? row.level : null;
    const kin = [row.family, 'other', ...(READER_KIN[row.family] || [])];
    if (!rooms.some(([i, r]) => kin.includes(r.role) && (on === null || on === i) && keepsSize([r.width_m, r.depth_m], row)))
      notes.push({code:'BRIEF_SIZE_MISSING', message:'يذكر وصفك «' + row.evidence.trim() + '»، ولا تحمل البطاقة هذا المقاس لغرفة من نوعها. صحّحه قبل التأكيد.'});
  }
  // A size said in words or feet is in the brief as its size row reads it (G-55, G-59).
  const pairs = [...Array.from(plainDigits(brief).matchAll(PAIR), m => [Number(m[1]), Number(m[2])]), ...sized.map(r => r.sides)], seen = new Set();
  for (const [, r] of rooms) {
    const key = JSON.stringify([r.name, r.width_m, r.depth_m]);
    if (seen.has(key) || pairs.some(p => pairMatch([r.width_m, r.depth_m], p))) continue;
    seen.add(key);
    notes.push({code:'SIZE_NOT_IN_BRIEF', message:'في البطاقة مقاس ' + fmt(r.width_m) + ' × ' + fmt(r.depth_m) + ' م لـ«' + r.name + '» لا يرد في وصفك. تأكد منه أو احذفه.'});
  }
  return notes;
}

/** Owner-side preflight in Arabic; the server repeats it (acs_brief_reader.validate_program). */
export function checkProgram(program, brief) {
  const range = (v, [lo, hi], label) => {
    if (v == null) return;
    if (!num(v) || v < lo || v > hi) throw new Error(label + ': أدخل رقمًا من ' + lo + ' إلى ' + hi + '.');
  };
  const site = program.site;
  range(site.width_m, LIMITS.side, 'عرض الأرض'); range(site.depth_m, LIMITS.side, 'عمق الأرض');
  for (const s of ['N','E','S','W']) range(site.setbacks_m[s], LIMITS.setback, 'ارتداد ' + SIDE_AR[s]);
  for (const s of ['N','E','S','W']) range(site.sides_m?.[s], LIMITS.side, 'طول حد ' + SIDE_AR[s]);
  range(site.footprint.width_m, LIMITS.side, 'عرض كتلة المبنى'); range(site.footprint.depth_m, LIMITS.side, 'عمق كتلة المبنى');
  if ((site.footprint.width_m == null) !== (site.footprint.depth_m == null)) throw new Error('أدخل عرض كتلة المبنى وعمقها معًا، أو اتركهما فارغين.');
  if (num(site.footprint.width_m) && ((num(site.width_m) && site.footprint.width_m > site.width_m + 0.01) || (num(site.depth_m) && site.footprint.depth_m > site.depth_m + 0.01)))
    throw new Error('كتلة المبنى أكبر من الأرض. صحّح أحدهما.');
  for (const [across, [a, b]] of [[site.width_m, ['W','E']], [site.depth_m, ['N','S']]])
    if (num(across) && (site.setbacks_m[a] || 0) + (site.setbacks_m[b] || 0) >= across) throw new Error('ارتدادا '+SIDE_AR[a]+' و'+SIDE_AR[b]+' لا يتركان أرضًا للبناء.');
  if (!program.levels.length || program.levels.length > LIMITS.levels) throw new Error('عدد الأدوار يجب أن يكون من 1 إلى 30.');
  const env = envelope(site), holder = env && Math.min(...env) > 0 ? env[0] * env[1] : null;
  for (const level of program.levels) for (const unit of level.units) for (const room of unit.rooms) {
    const label = (room.name || 'فراغ') + ' في ' + level.name;
    if (!String(room.name || '').trim()) throw new Error('اكتب اسم كل فراغ في ' + level.name + '.');
    if (!Number.isInteger(room.count) || room.count < LIMITS.count[0] || room.count > LIMITS.count[1]) throw new Error(label + ': العدد من 1 إلى 12.');
    range(room.width_m, LIMITS.room, label + ' (العرض)'); range(room.depth_m, LIMITS.room, label + ' (العمق)');
    if ((room.width_m == null) !== (room.depth_m == null)) throw new Error(label + ': أدخل العرض والعمق معًا، أو اتركهما فارغين.');
    if (holder != null && num(room.width_m) && room.width_m * room.depth_m > holder + 0.01) throw new Error(label + ' أكبر من مساحة المبنى.');
  }
  const issue = villaAllocation(program, brief)?.issue;
  if (issue) throw new Error(issue.message);
  const parking = program.parking;
  if (parking.count != null && (!Number.isInteger(parking.count) || parking.count < 0 || parking.count > 100)) throw new Error('عدد المواقف: عدد صحيح من 0 إلى 100.');
  range(parking.stall_width_m, LIMITS.stall, 'عرض الموقف'); range(parking.stall_depth_m, LIMITS.stall, 'عمق الموقف');
  return program;
}

const placementOf = {front_setback:'front_setback', pilotis:'pilotis', basement:'none', street:'none'};

/** The step-01 values a confirmed program fills, and what stays for the owner. */
export function programFields(program) {
  const site = program.site, levels = program.levels, fp = site.footprint;
  const occupied = levels.filter(l => l.units.length), all = occupied.flatMap(l => l.units);
  const pilotisGround = program.parking.placement === 'pilotis' && !levels[0]?.units.length;
  const perLevel = [...new Set(occupied.map(l => l.units.length))];
  const notes = [], rows = [];
  let units = null;
  // One villa or house: its whole program fills the villa fields (residential-options.mjs).
  if (program.building_type === 'villa') {
    const rooms = all.flatMap(u => u.rooms), total = role => rooms.filter(r => r.role === role).reduce((n, r) => n + r.count, 0);
    // Each floor's part counts what it states or what it lists, whichever is more, as the
    // floor program draws it (floor-program.mjs unitRooms): a stated «وحمامين» beside a
    // listed master bath and guest WC is not the floor's only bathrooms (FV-1).
    const most = role => all.reduce((n, u) => n + Math.max(u[role + 's'] ?? 0, counted(u, role)), 0);
    return {...base(program), units:null, bedrooms:null, bathrooms:null, guests:null, rows:[], notes,
      villa:{bedrooms:most('bedroom') || null, master:rooms.some(r => r.role === 'bedroom' && r.ensuite) ? 'yes' : null,
        bathrooms:most('bathroom') || null, maid:total('maid_room') ? 'yes' : null, driver:total('driver_room') ? 'yes' : null}};
  }
  // Review 95: a dwelling over several floors (a duplex) is one flat; its parts'
  // rooms add up to that flat's rooms. Without one, every unit is a flat as before.
  // B10: a villa with rental flats counts its flats; the owner's own dwelling is none of them.
  const homes = flatHomes(program).map(parts => parts.map(([i, u]) => levels[i].units[u]));
  if (all.length) {
    if (homes.length < all.length) units = {units:homes.length, scope:'total'};
    else if (perLevel.length === 1 && (occupied.length === levels.length || (pilotisGround && occupied.length === levels.length - 1)))
      units = {units:perLevel[0], scope:'per_level'};
    else units = {units:all.length, scope:'total'};
  }
  const same = values => values.length && values.every(v => v === values[0]) ? values[0] : null;
  const sum = (parts, f) => parts.reduce((n, u) => n + f(u), 0);
  const beds = homes.map(parts => sum(parts, bedroomsOf)), baths = homes.map(parts => sum(parts, u => u.bathrooms ?? bathroomsOf(u)));
  const bedrooms = same(beds), bathrooms = same(baths);
  // A uniform per-flat count goes to the flat fields; an uneven program keeps its
  // building total as a requirement when it divides evenly across the flats.
  for (const [role, list, uniform, label] of [['bedroom', beds, bedrooms, 'غرف النوم'], ['bathroom', baths, bathrooms, 'الحمامات']]) {
    if (uniform != null || !list.length) continue;
    const total = list.reduce((n, v) => n + v, 0);
    if (total % homes.length === 0) rows.push({metric:'room_count', role, expected:total});
    else notes.push('مجموع '+label+' ('+total+') لا يتوزع بالتساوي على '+(homes.length===2?'شقتين':homes.length<=10?homes.length+' شقق':homes.length+' شقة')+'؛ أدخل العدد المطلوب يدويًا.');
  }
  if (bedrooms == null && beds.length) notes.push('برنامج كل دور مختلف: يُرسم كل دور ببرنامجه، وتُفحص أعداد غرفه ومقاساتها الصافية المستهدفة بعد التوليد.');
  const majlis = homes.map(parts => parts.some(u => counted(u, 'majlis') > 0));
  return {
    ...base(program), units,
    bedrooms:bedrooms != null && bedrooms >= 1 && bedrooms <= 8 ? bedrooms : null,
    bathrooms:bathrooms != null && bathrooms >= 1 && bathrooms <= 8 ? bathrooms : null,
    guests:!majlis.length ? null : majlis.every(Boolean) ? 'separate' : majlis.every(v => !v) ? 'none' : 'suggest',
    rows, notes, villa:null,
  };
}
// Land, building, street, plot and core values shared by buildings and villas.
function base(program) {
  const site = program.site, fp = site.footprint;
  return {width:site.width_m, depth:site.depth_m, levels:program.levels.length,
    buildingWidth:fp.width_m, buildingDepth:fp.depth_m,
    // Every street (one to four, the entrance street first) and each one's stated width.
    street:site.street_sides[0] || null, streets:[...site.street_sides], streetWidth:site.street_width_m,
    streetWidths:Object.fromEntries(site.street_sides.map((s, i) => [s, i ? site.street_widths_m?.[s] : site.street_width_m]).filter(([, w]) => w != null)),
    setbacks:{...site.setbacks_m}, city:program.city || null,
    parking:{placement:placementOf[program.parking.placement] || null, count:program.parking.count},
    landing:program.core.landing_entries === true};
}

/** Review 95: the card's name for unit ``u`` of level ``i`` when it is a part of a
 *  dwelling over several floors: «الدوبلكس (الأرضي والأول)» at its lowest floor,
 *  «تكملة الدوبلكس» above it; null for a unit that is a dwelling on its own. */
export function dwellingLabel(program, i, u) {
  const parts = dwellings(program).find(p => p.some(([l, v]) => l === i && v === u));
  if (!parts || parts.length < 2) return null;
  const name = program.levels[i].units[u].name;
  return parts[0][0] === i && parts[0][1] === u ? name + ' (' + dwellingFloors(parts) + ')' : 'تكملة ' + name;
}

/** A short summary line per level for the card. With the program and the level's
 *  index, the parts of a dwelling over several floors are named (dwellingLabel). */
export function levelSummary(level, index, program) {
  const villa = program?.building_type === 'villa';
  if (!level.units.length) return villa ? 'لم تُوزّع الفراغات بعد' : 'بلا شقق';
  if (villa) {
    const rooms = level.units.flatMap(u => u.rooms);
    const parts = [];
    for (const [role, words] of [['bedroom', BEDROOMS], ['bathroom', BATHROOMS]]) {
      const n = level.units.reduce((sum, u) => sum + Math.max(u[role+'s'] ?? 0, counted(u, role)), 0);
      if (n) parts.push(countWords(n, words));
    }
    const other = rooms.filter(r => r.role !== 'bedroom' && r.role !== 'bathroom');
    parts.push(...other.slice(0, 3).map(r => r.name + (r.count > 1 ? ' × '+r.count : '')));
    if (other.length > 3) parts.push('…');
    return parts.join(' · ') || 'لم تُوزّع الفراغات بعد';
  }
  const spans = program && Number.isInteger(index) ? level.units.map((_, u) => dwellingLabel(program, index, u)) : [];
  const parts = spans.some(Boolean) ? [spans.map((label, u) => label || level.units[u].name || 'شقة').join('، ')]
    : level.units.length === 1 ? ['شقة واحدة'] : [level.units.length === 2 ? 'شقتان' : level.units.length + ' شقق'];
  const beds = level.units.reduce((n, u) => n + bedroomsOf(u), 0), baths = level.units.reduce((n, u) => n + bathroomsOf(u), 0);
  parts.push(countWords(beds, BEDROOMS), countWords(baths, BATHROOMS), countWords(level.units.reduce((n, u) => n + u.rooms.length, 0), ITEMS));
  return parts.join(' · ');
}
// Final audit FA-17: the card read «8 بندًا» and «1 غرف نوم». Arabic counts: one and two
// have their own words, 3 to 10 (and none) the plural, 11 and above the singular.
const BEDROOMS = ['غرفة نوم واحدة', 'غرفتا نوم', 'غرف نوم', 'غرفة نوم'], BATHROOMS = ['حمام واحد', 'حمامان', 'حمامات', 'حمامًا'],
  ITEMS = ['بند واحد', 'بندان', 'بنود', 'بندًا'];
const countWords = (n, [one, two, few, many]) => n === 1 ? one : n === 2 ? two : n <= 10 ? n + ' ' + few : n + ' ' + many;

/** Values the program fixed in the confirmed fields, to notice later edits. */
export function programKey(program) {
  const s = program.site;
  return JSON.stringify([s.width_m, s.depth_m, program.levels.length, s.footprint.width_m, s.footprint.depth_m]);
}

export const clone = value => JSON.parse(JSON.stringify(value));
