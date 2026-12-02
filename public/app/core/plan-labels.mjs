// Human Arabic names for saved plan rooms and floors, read from the review
// packet's own projections. Internal ids are for the engineer view only.
const AR_DIGITS = '٠١٢٣٤٥٦٧٨٩';
export const arabicDigits = value => String(value).replace(/[0-9]/g, d => AR_DIGITS[d]);

const UNITS = ['', 'الأول', 'الثاني', 'الثالث', 'الرابع', 'الخامس', 'السادس', 'السابع', 'الثامن', 'التاسع'];
const TENS = ['', 'العاشر', 'العشرون', 'الثلاثون', 'الأربعون', 'الخمسون', 'الستون', 'السبعون', 'الثمانون', 'التسعون'];
// Arabic ordinal for a storey: الأول، الثاني … العاشر، الحادي عشر … العشرون، الحادي والعشرون …
export function arabicOrdinal(n) {
  if (!Number.isInteger(n) || n < 1 || n > 99) return null;
  if (n < 10) return UNITS[n];
  if (n === 10) return TENS[1];
  if (n < 20) return (n === 11 ? 'الحادي' : UNITS[n - 10]) + ' عشر';
  const unit = n % 10, tens = TENS[Math.floor(n / 10)];
  return unit ? (unit === 1 ? 'الحادي' : UNITS[unit]) + ' و' + tens : tens;
}
// «الدور الأرضي»، «الدور الأول»، «الدور الثاني»…؛ basements «القبو»، «القبو الثاني».
export function floorLabel(index) {
  if (index === 0) return 'الدور الأرضي';
  const ordinal = arabicOrdinal(Math.abs(index));
  if (index < 0) return index === -1 ? 'القبو' : ordinal ? 'القبو ' + ordinal : 'القبو ' + Math.abs(index);
  return ordinal ? 'الدور ' + ordinal : 'الدور ' + index;
}

const ROLE_WORDS = {
  bedroom: 'غرفة نوم', living: 'صالة', kitchen: 'مطبخ', bathroom: 'دورة مياه', corridor: 'ممر',
  majlis: 'مجلس', dining: 'غرفة طعام', balcony: 'شرفة', laundry: 'غرفة غسيل', storage: 'مخزن',
};
const SHARED_WORDS = {
  lobby: 'مدخل العمارة', shared_corridor: 'الممر المشترك', stairs: 'الدرج المشترك', elevator: 'المصعد',
};
const hasArabic = text => /[؀-ۿ]/.test(text);

// Room uses (roles) as the owner reads them in the area tables and findings (QA
// 2026-11-29: «parking», «maid_room», «exam_room» reached a homeowner raw). The
// typology packs' own names (acs_typology_*, acs_healthcare_program ROOMS) in a
// short generic form; one word list for the whole workspace.
export const ROLE_NAMES = {
  // homes
  entrance: 'مدخل', lobby: 'بهو', foyer: 'مدخل', porch: 'رواق', majlis: 'مجلس', living: 'صالة', family_living: 'صالة العائلة',
  dining: 'غرفة طعام', kitchen: 'مطبخ', pantry: 'مستودع مؤن', bedroom: 'غرفة نوم', master_bedroom: 'غرفة النوم الرئيسية',
  bathroom: 'دورة مياه', toilet: 'دورة مياه', wc: 'دورة مياه', ensuite: 'حمام خاص', dressing: 'غرفة ملابس',
  closet: 'خزانة', maid_room: 'غرفة خادمة', driver_room: 'غرفة سائق', guest_room: 'غرفة ضيوف', laundry: 'غرفة غسيل',
  storage: 'مخزن', store: 'مخزن', office: 'مكتب', study: 'غرفة مكتب', prayer_room: 'مصلى', corridor: 'ممر',
  shared_corridor: 'ممر مشترك', circulation: 'الحركة', hall: 'صالة', landing: 'بسطة', mid_landing: 'بسطة الدرج',
  stairs: 'درج', stair: 'درج', elevator: 'مصعد', lift: 'مصعد', service_elevator: 'مصعد الخدمة', service: 'خدمات',
  annex: 'ملحق', roof_deck: 'السطح', terrace: 'تراس', balcony: 'شرفة', courtyard: 'فناء', yard: 'فناء',
  garden: 'حديقة', patio: 'جلسة خارجية', deck: 'سطح خشبي', pool: 'مسبح', yard_pool: 'مسبح', pool_bathroom: 'حمام المسبح',
  parking: 'موقف', garage: 'موقف سيارات', gate: 'بوابة', mep: 'غرفة خدمات فنية', it: 'غرفة الخوادم',
  equipment: 'غرفة معدات', refuse: 'غرفة النفايات', guard_room: 'غرفة الحارس', shop: 'محل تجاري', showroom: 'معرض',
  // warehouses
  receiving: 'الاستلام', shipping: 'الشحن', staging: 'التجهيز', packing: 'التعبئة', outbound: 'الصادر',
  expansion: 'مساحة التوسع', truck_yard: 'ساحة الشاحنات', open_office: 'مكاتب مفتوحة', meeting_room: 'غرفة اجتماعات',
  admin: 'الإدارة', fire_safety: 'غرفة الحريق والسلامة', aisle: 'ممر الرفوف',
  // schools, mosques, hotels
  classroom: 'فصل دراسي', library: 'مكتبة', canteen: 'مقصف', staff_room: 'غرفة المعلمين', reception: 'استقبال',
  restaurant: 'مطعم', suite: 'جناح', prayer_hall: 'مصلى', women_prayer_hall: 'مصلى النساء', wudu_male: 'ميضأة الرجال',
  wudu_female: 'ميضأة النساء', toilet_male: 'دورة مياه الرجال', toilet_female: 'دورة مياه النساء', imam_room: 'غرفة الإمام',
  // clinics and hospitals
  waiting: 'انتظار', waiting_room: 'غرفة انتظار', exam_room: 'غرفة فحص', treatment_room: 'غرفة علاج',
  patient_room: 'غرفة تنويم', isolation_room: 'غرفة عزل', icu_room: 'غرفة عناية مركزة', nurse_station: 'محطة التمريض',
  pharmacy: 'صيدلية', lab: 'مختبر', operating_room: 'غرفة عمليات', recovery: 'إفاقة', bed_corridor: 'ممر الأسرّة',
  accessible_toilet: 'حمام لذوي الإعاقة', public_toilet: 'دورة مياه عامة', staff_toilet: 'دورة مياه الطاقم',
  xray_room: 'غرفة أشعة', procedure_room: 'غرفة إجراءات', medication_room: 'غرفة أدوية',
};
// The Arabic name of a room use, or null when it is not a known use.
export function roleName(role) {
  const key = String(role || '').trim().toLowerCase().replace(/[\s-]+/g, '_');
  return Object.hasOwn(ROLE_NAMES, key) ? ROLE_NAMES[key] : null;
}

// The example warehouse's zones (core/viewer.js warehouseTemplate) carry their ids
// only. The visitor's plan and room card named them «qc_inspection»,
// «bulk_pallet_A»… (launch test 2026-12-02, A-11); these are their Arabic names.
export const ZONE_NAMES = {
  envelope: 'صالة المستودع', inbound_docks: 'أرصفة الاستلام', fast_unload: 'التفريغ السريع', unloading: 'التفريغ السريع',
  inbound_staging: 'تجهيز الوارد', qc_inspection: 'فحص الجودة', crossdock: 'العبور المباشر', replenishment: 'ممر التعبئة',
  maintenance: 'ورشة الصيانة', bulk_pallet_A: 'تخزين البالتات', pallet_storage: 'تخزين البالتات', medium_shelf_B: 'أرفف متوسطة',
  shelf_storage: 'أرفف متوسطة', bin_storage_C: 'صناديق القطع الصغيرة', bin_storage: 'صناديق القطع الصغيرة',
  flow_racks_fast: 'رفوف انسيابية', flow_racks: 'رفوف انسيابية', cold_storage: 'تخزين مبرّد', replen_aisle_main: 'ممر التعبئة الرئيسي',
  inventory_office: 'مكتب المخزون', it_server_room: 'غرفة الخوادم', meeting_room: 'غرفة اجتماعات', rest_area: 'استراحة الموظفين',
  lockers: 'خزائن الملابس', batch_picking: 'التقاط بالدفعات', wave_picking: 'التقاط بالموجات', zone_picking: 'التقاط بالمناطق',
  amr_field: 'مسارات الروبوت', human_picking: 'التقاط يدوي', picking: 'الالتقاط', packing: 'التغليف', labeling_qa: 'الملصقات والتحقق',
  void_fill: 'حشو الفراغات', consolidation: 'تجميع الطلبات', auto_sorter: 'الفرز الآلي', manual_sort: 'منطقة الفرز',
  dispatch: 'تجهيز الشحن', dispatch_dhl: 'تجهيز شحن دي إتش إل', dispatch_aramex: 'تجهيز شحن أرامكس', dispatch_smsa: 'تجهيز شحن سمسا',
  lastmile: 'الميل الأخير', lastmile_lanes: 'مسارات الميل الأخير', wrapping: 'لفّ البالتات', pallet_wrapping: 'لفّ البالتات',
  outbound_docks: 'أرصفة الصادر', returns: 'المرتجعات', hazmat: 'المواد الخطرة', value_added: 'خدمات مضافة', expansion: 'مساحة التوسع',
};
// A space's name for the owner: its own when it is a name, never an id
// («bulk_pallet_A»); else its zone's or its use's Arabic name; else «فراغ».
const ID_LIKE = /^[A-Za-z0-9_.#:@-]+$/;
export function spaceName(name, id, role) {
  const own = typeof name === 'string' ? name.trim() : '';
  if (own && !ID_LIKE.test(own)) return own.slice(0, 80);
  for (const key of [id, own]) {
    const text = String(key || '');
    if (Object.hasOwn(ZONE_NAMES, text)) return ZONE_NAMES[text];
  }
  return roleName(role) || 'فراغ';
}

// A readable name from a generated room id, when the loaded version lacks the room.
export function roomNameFromId(roomId) {
  const id = String(roomId || '');
  const unit = /apartment_(\d+)_([a-z]+)_(\d+)$/.exec(id);
  if (unit && ROLE_WORDS[unit[2]]) return ROLE_WORDS[unit[2]] + ' ' + arabicDigits(unit[3]) + ' – الشقة ' + arabicDigits(unit[1]);
  const shared = Object.keys(SHARED_WORDS).find(key => id === key || id.endsWith('_' + key));
  if (shared) return SHARED_WORDS[shared];
  return hasArabic(id) ? id.slice(0, 80) : 'فراغ';
}

const primitive = (projection, template, roomId) => (Array.isArray(projection?.primitives) ? projection.primitives : [])
  .find(row => row?.source?.room_id === roomId && (template == null || row.source.template === template));
const label = row => String(row?.label || '').trim().slice(0, 80);

// «غرفة نوم ١ - الشقة ١ – الدور الأول», or «السطح فوق …» for the automatic roof deck.
export function planRoomName(projections, template, roomId) {
  const list = Array.isArray(projections) ? projections : [];
  const owner = list.find(projection => primitive(projection, template, roomId));
  if (owner?.level_kind === 'roof' || (!owner && /^roof_/.test(String(roomId || '')))) {
    const below = String(roomId || '').replace(/^roof_/, '');
    const under = [...list].reverse().find(projection => projection?.level_kind !== 'roof' && primitive(projection, null, below));
    if (under) return 'السطح فوق ' + label(primitive(under, null, below));
    return below !== roomId ? 'السطح فوق ' + roomNameFromId(below) : 'السطح';
  }
  if (owner) return (label(primitive(owner, template, roomId)) || roomNameFromId(roomId)) + ' – ' + floorLabel(owner.level_index);
  return roomNameFromId(roomId);
}

// ── Room names on the 2D plan ──────────────────────────────────────────────
// Advance widths in em, on the generous side so an estimated label stays
// inside its room; the page measures the drawn text and shrinks it further.
const ARABIC_MARK = /[ً-ٰٟ]/u, ARABIC_LETTER = /[؀-ۿݐ-ݿ]/u;
export function textEm(text) {
  let em = 0;
  for (const ch of String(text)) em += ch === ' ' ? .3 : ARABIC_MARK.test(ch) ? 0 : /[0-9.,]/.test(ch) ? .58
    : ARABIC_LETTER.test(ch) ? .55 : /[A-Z]/.test(ch) ? .7 : .6;
  return em;
}
const metres = value => String(Math.round(value * 100) / 100);
// Two lines split at the word boundary that balances them best.
function twoLines(text) {
  const words = text.split(/\s+/);
  if (words.length < 2) return null;
  let best = null;
  for (let i = 1; i < words.length; i++) {
    const lines = [words.slice(0, i).join(' '), words.slice(i).join(' ')], wide = Math.max(...lines.map(textEm));
    if (!best || wide < best.wide) best = {lines, wide};
  }
  return best.lines;
}
/** Where a room's name and size go inside its w × d rectangle (plan metres).
 *  Picks the largest legible name: one line or two, across the room or along a
 *  tall narrow one; the size line is «w × d م», shortened to the area, or left
 *  out when it does not fit. A name too long even at the smallest size is cut
 *  with «…» (the full name stays in the room list and the accessible name).
 *  Returns null when no readable text fits. Items are offset across the text
 *  from the room centre; `along` is the length each line may take. */
export function roomLabelLayout(name, w, d, {min = .18, max = .62, size = null} = {}) {
  const text = String(name || '').trim().slice(0, 40);
  if (!text || !(w > 0 && d > 0)) return null;
  // The size written is the room's clear size when the caller has it (owner 2026-12-01).
  const [sw, sd] = Array.isArray(size) && size.length === 2 && size.every(v => v > 0) ? size : [w, d];
  const sizes = [metres(sw) + ' × ' + metres(sd) + ' م', metres(sw * sd) + ' م²', null];
  let best = null;
  for (const vertical of d > w * 1.6 ? [false, true] : [false]) {
    const along = (vertical ? d : w) * .86, across = (vertical ? w : d) * .86;
    for (const lines of [[text], twoLines(text)]) {
      if (!lines) continue;
      for (const [rank, dims] of sizes.entries()) {
        let size = Math.min(max, along / Math.max(...lines.map(textEm)));
        let small = dims ? Math.min(size * .8, along / textEm(dims)) : 0;
        if (dims && small < size * .6) continue;
        const tall = lines.length * size * 1.2 + small * 1.3;
        if (tall > across) { size *= across / tall; small *= across / tall; }
        if (size < min) continue;
        const score = size * [1, .97, .8][rank] * (lines.length > 1 ? .94 : 1) * (vertical ? .85 : 1);
        if (!best || score > best.score) best = {score, lines, size, dims, small, vertical, along};
      }
    }
  }
  if (!best) {
    // Cut the name to what fits on one line at the smallest size, along the longer side.
    const vertical = d > w, along = (vertical ? d : w) * .86, size = Math.min(min, (vertical ? w : d) * .86 / 1.2);
    let cut = '';
    for (const ch of text) { if (textEm(cut + ch + '…') * size > along) break; cut += ch; }
    if ([...cut.trim()].length < 2 || size < min * .6) return null;
    best = {lines: [cut.trim() + '…'], size, dims: null, small: 0, vertical, along};
  }
  // Sizes round down, so a line sized to the room never rounds past it.
  const round = value => Math.round(value * 1000) / 1000, floor = value => Math.floor(value * 1000) / 1000;
  const tall = best.lines.length * best.size * 1.2 + best.small * 1.3, top = -tall / 2;
  const items = best.lines.map((line, i) => ({kind: 'name', text: line, size: floor(best.size), offset: round(top + best.size * 1.2 * (i + .5))}));
  if (best.dims) items.push({kind: 'size', text: best.dims, size: floor(best.small), offset: round(top + best.lines.length * best.size * 1.2 + best.small * .65)});
  return {vertical: best.vertical, along: round(best.along), items};
}
