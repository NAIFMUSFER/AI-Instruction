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
// A storey of a saved version, by the name its sheet is titled with («الميزانين»: its
// projection's level_name), else by its number.
export const levelName = (index, projections) =>
  (Array.isArray(projections) ? projections : []).find(p => p?.level_index === index)?.level_name || floorLabel(index);
// The Arabic name a design's own file gives a storey, else its number: the twin of
// acs_storey_names.storey_name (tests/remediation/test_plain_facts.py compares the two).
export function storeyTitle(level, levels = []) {
  const said = l => typeof l?.name === 'string' ? l.name.trim().split(/\s+/).join(' ').replace(/^مخطط /, '') : '';
  const name = said(level), words = name.split(' '), byNumber = floorLabel(level?.index);
  const counted = words.length === 2 && ['دور', 'الدور', 'قبو', 'القبو'].includes(words[0]) && /^-*\d+$/.test(words[1])
    || /^(ال)?(دور|طابق)$/.test(name);
  const shared = levels.filter(l => l && l.kind !== 'roof' && said(l) === name).length > 1;
  return /[\u0621-\u064a]/.test(name) && !counted && !shared && ![name, 'الدور ' + name].includes(byNumber) ? name : byNumber;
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
  bathroom: 'دورة مياه', toilet: 'دورة مياه', toilets: 'دورات المياه', wc: 'دورة مياه', ensuite: 'حمام خاص', dressing: 'غرفة ملابس',
  closet: 'خزانة', maid_room: 'غرفة خادمة', driver_room: 'غرفة سائق', guest_room: 'غرفة ضيوف', laundry: 'غرفة غسيل',
  storage: 'مخزن', store: 'مخزن', office: 'مكتب', study: 'غرفة مكتب', prayer_room: 'مصلى', corridor: 'ممر',
  shared_corridor: 'ممر مشترك', circulation: 'الحركة', hall: 'صالة', landing: 'بسطة', mid_landing: 'بسطة الدرج',
  stairs: 'درج', stair: 'درج', elevator: 'مصعد', lift: 'مصعد', service_elevator: 'مصعد الخدمة', service: 'خدمات',
  annex: 'ملحق', roof_deck: 'السطح', terrace: 'تراس', balcony: 'شرفة', courtyard: 'فناء', yard: 'فناء',
  garden: 'حديقة', patio: 'جلسة خارجية', deck: 'سطح خشبي', pool: 'مسبح', yard_pool: 'مسبح', pool_bathroom: 'حمام المسبح',
  parking: 'موقف', garage: 'موقف سيارات', gate: 'بوابة',
  // everyday Saudi rooms (acs_room_words.json, G-33) and a lift shaft reserved for later (G-65)
  fire_pit: 'مشب', basin_room: 'مغاسل', outdoor_kitchen: 'مطبخ خارجي', gym: 'نادي رياضي', cinema: 'سينما منزلية',
  coffee_pantry: 'ركن قهوة', light_well: 'منور', carport: 'مظلة سيارات', lift_shaft: 'بئر مصعد', mep: 'غرفة خدمات فنية', it: 'غرفة الخوادم',
  equipment: 'غرفة معدات', refuse: 'غرفة النفايات', guard_room: 'غرفة الحارس', shop: 'محل تجاري', showroom: 'معرض',
  // warehouses
  receiving: 'الاستلام', shipping: 'الشحن', staging: 'التجهيز', packing: 'التعبئة', outbound: 'الصادر',
  expansion: 'مساحة التوسع', truck_yard: 'ساحة الشاحنات', open_office: 'مكاتب مفتوحة', meeting_room: 'غرفة اجتماعات',
  admin: 'الإدارة', fire_safety: 'غرفة الحريق والسلامة', aisle: 'ممر الرفوف',
  // Live QA 2026-12-02: the version comparison listed «electrical, guard…» raw.
  electrical: 'غرفة الكهرباء', electrical_room: 'غرفة الكهرباء', guard: 'غرفة الحارس', security: 'الأمن',
  warehouse: 'المستودع', loading: 'التحميل', loading_bay: 'منطقة التحميل', dock: 'رصيف', docks: 'الأرصفة',
  cold_store: 'التخزين المبرّد', chiller: 'غرفة التبريد', pump_room: 'غرفة المضخات', generator: 'غرفة المولد',
  workshop: 'ورشة', battery_charging: 'شحن البطاريات', waste: 'النفايات', mezzanine: 'الميزانين', anteroom: 'غرفة عازلة',
  // schools, mosques, hotels
  classroom: 'فصل دراسي', library: 'مكتبة', canteen: 'مقصف', staff_room: 'غرفة المعلمين', reception: 'استقبال',
  restaurant: 'مطعم', suite: 'جناح', chalet: 'شاليه', chalet_unit: 'شاليه', prayer_hall: 'مصلى', women_prayer_hall: 'مصلى النساء', wudu_male: 'ميضأة الرجال',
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
  staff_toilets: 'دورات المياه', open_floor: 'صالة مفتوحة', forklift_parking: 'مواقف الرافعات',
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
  if (owner) return (label(primitive(owner, template, roomId)) || roomNameFromId(roomId)) + ' – ' + levelName(owner.level_index, list);
  return roomNameFromId(roomId);
}

// Final QA 2026-12-08 (FM-7): the approved version listed eight «للعلم» notes under three
// titles, «غرفة بلا نافذة خارجية» three times, and no room. Where a finding is: its room
// («غرفة نوم ١ - الشقة ١ – الدور الأول», from room_ref or the message's [template/room]),
// else the storey and what it counts that the message opens with («[F1] الدور الأول: غرف
// النوم في المخطط …»). Display only: the finding's message is not changed.
// The lead the server puts before an advisory's own words (acs_workspace_service).
const ADVISORY_LEAD = /^ملاحظة استشارية لا تمنع الاعتماد:\s*/;
export function findingPlace(issue, roomName = (template, roomId) => roomNameFromId(roomId)) {
  // One layout drawn for several storeys, and the finding is about some of them: the server names those
  // (acs_plot_rules.fall_findings); the layout's own name is its first storey's.
  if (typeof issue?.place === 'string' && issue.place.trim()) return issue.place.trim();
  // Re-verify 2026-12-09 (N5): three advisory «عدد غرف دور يخالف برنامجه المؤكد» read alike,
  // their storey hidden behind the advisory lead.
  const message = typeof issue?.message === 'string' ? issue.message.replace(ADVISORY_LEAD, '') : '';
  const ref = Array.isArray(issue?.room_ref) && issue.room_ref.length === 2 && issue.room_ref.every(v => typeof v === 'string')
    ? issue.room_ref : /\[([^/\]]+)\/([^\]]+)\]/.exec(message)?.slice(1);
  if (ref) return String(roomName(ref[0], ref[1]) || '').trim();
  const storey = /^\[[^\]]+\]\s*([^:[\]]{2,40}):\s*(?:(\S.{0,40}?) في المخطط)?/.exec(message);
  if (storey && hasArabic(storey[1])) return [storey[1], storey[2]].filter(Boolean).map(text => text.trim()).join(' · ');
  return '';
}
// Upload test 2026-12-11: ten notes on sizes written on an uploaded drawing («مكتوب على
// مخططك: غسيل 2.00 × 3.00») all read «المخطط لا يحقق متطلبًا مؤكدًا», no room named: the
// room is the requirement's (room_id), not the finding's. Its name in the plan, else the
// requirement's own words without «مقاس». Display only.
export function requirementPlace(requirement, roomName = (template, roomId) => roomNameFromId(roomId)) {
  const id = typeof requirement?.room_id === 'string' ? requirement.room_id : '';
  const named = id ? String(roomName(null, id) || '').trim() : '';
  if (named && named !== roomNameFromId('')) return named;
  return String(requirement?.label || '').replace(/^مقاس\s+/, '').replace(/[«»]/g, '').trim().slice(0, 80);
}
// The plan validator has one code for every fault it names, so its notes shared one vague title: four
// small shafts read «ملاحظة في الأبعاد أو الفتحات تحتاج المراجعة» (the owner, 28 Dec 2026). Its own first words
// say which fault it is («مساحتها 0.8 م² صغيرة جداً»), as ``say`` reads them to the owner; null where they are
// long or hold words only an engineer reads, and the caller's own title stays. A quoted name is read
// whole («غرفة نوم. ثانية»), and what stands before a colon keeps what it says («البروز رقم 1: نوعه غير معروف»).
const SAID = "(?:«[^»]*»|'[^']*'|(?! — )[^؛:(.]|\\.(?!\\s|$))+";
const FIRST_WORDS = new RegExp('^' + SAID + '(?::' + SAID + ')?');
export function faultTitle(issue, say = text => text) {
  if (issue?.code !== 'ACS_GEOMETRY_FINDING' || typeof issue.message !== 'string') return null;
  const first = (FIRST_WORDS.exec(String(say(issue.message.replace(/^\[[^\]]*\]\s*/, ''))))?.[0] || '').trim();
  return hasArabic(first) && first.length <= 80 && !/[A-Za-z_=[\]{}]/.test(first) && !/(\S+) و \1(?=\s|$)/.test(first) ? first : null;
}
// A title several findings share names each one's place; a title used once stays as it is, unless it
// says nothing without its place (``own``: «مساحتها 0.8 م² صغيرة جداً»).
export function placedTitles(rows) {
  const uses = new Map();
  for (const row of rows) uses.set(row.title, (uses.get(row.title) || 0) + 1);
  return rows.map(row => (row.own || uses.get(row.title) > 1) && row.place ? row.title + ' · ' + row.place : row.title);
}

// Launch test 2026-12-06 (L3-16): a building roofed at several heights (acs_roof: a
// roof level per height) listed «السطح ١ / ٢ / ٣», read as three roof storeys. A roof
// level is named by what it covers, from its deck pieces (each one the rectangle of
// a room below): a whole storey «سطح الدور الأول», one room «سطح غرفة التبريد», or
// the largest of several rooms «سطح منطقة الاستلام والشحن وما يجاورها». A piece is
// matched to the highest storey with a room of its rectangle (to the millimetre);
// null when one is not matched. nameOf: a room's label as the page shows it.
export function roofName(roof, projections, nameOf = text => String(text || '').trim().slice(0, 80)) {
  const storeys = (Array.isArray(projections) ? projections : []).filter(p => p && p.level_kind !== 'roof')
    .sort((a, b) => b.level_index - a.level_index);
  const same = (a, b) => Array.isArray(a) && Array.isArray(b) && a.length === 4 && b.length === 4 && a.every((v, i) => Math.abs(v - b[i]) <= .001);
  const covered = new Map();
  for (const piece of Array.isArray(roof?.primitives) ? roof.primitives : []) {
    let found = null;
    for (const storey of storeys) {
      const room = (storey.primitives || []).find(row => same(row?.rect_xz_m, piece?.rect_xz_m));
      if (room) { found = [storey, room]; break; }
    }
    if (!found) return null;
    covered.set(found[0], [...(covered.get(found[0]) || []), found[1]]);
  }
  if (!covered.size) return null;
  const [[storey, first]] = [...covered];
  if (covered.size === 1 && first.length === storey.primitives.length) return 'سطح ' + levelName(storey.level_index, projections);
  const rooms = [...covered.values()].flat();
  const big = rooms.reduce((a, b) => (Number(b.space_rect_area_m2) > Number(a.space_rect_area_m2) ? b : a));
  const name = nameOf(big.label);
  return name ? 'سطح ' + name + (rooms.length > 1 ? ' وما يجاورها' : '') : null;
}

// ── The storeys and the stairs between them, as the review says them ───────
// Launch round 3 (L3-7): the review packet carries each storey's facts and the stairs
// the delivered sheets draw between storeys (acs_plan_review_packet._storey_facts). A
// stair drawn on both floors is said with its risers, tread and width, and the walk row
// says walking on it is the engineering office's check, not «هندسة الدرج غير مكتملة».
// Round 4: one source for the signed-in review (ui/connected-workspace.mjs) and the
// standalone review page (public/plan-review/review.mjs), which still said the old words.
const finiteNumber = v => typeof v === 'number' && Number.isFinite(v);
export const storeyFacts = p => (Array.isArray(p?.storeys) ? p.storeys : [])
  .filter(s => s && typeof s === 'object' && Number.isInteger(s.level_index) && s.level_kind !== 'roof');
export const stairLinks = p => (Array.isArray(p?.stair_links) ? p.stair_links : [])
  .filter(l => l && Number.isInteger(l.from_level_index) && Number.isInteger(l.to_level_index));
// Every storey reaches the next one up by a drawn stair.
export function stairsDrawn(p) {
  const levels = storeyFacts(p).map(s => s.level_index).sort((a, b) => a - b), links = stairLinks(p);
  return levels.length > 1 && levels.slice(1).every((to, i) => links.some(l => l.from_level_index === levels[i] && l.to_level_index === to));
}
export const STAIR_ROW = 'الدرج بين الأدوار';
const cm = v => String(Math.round(v * 1000) / 10);
export function stairText(l, projections = []) {
  const sizes = [finiteNumber(l.risers) ? l.risers + ' درجة' : null, finiteNumber(l.riser_m) ? 'ارتفاع الدرجة ' + cm(l.riser_m) + ' سم' : null,
    finiteNumber(l.tread_m) ? 'عمقها ' + cm(l.tread_m) + ' سم' : null,
    finiteNumber(l.flight_width_m) ? 'عرض الدرج ' + String(Math.round(l.flight_width_m * 100) / 100) + ' م' : null].filter(Boolean);
  return 'يصل ' + levelName(l.from_level_index, projections) + ' ب' + levelName(l.to_level_index, projections) + (sizes.length ? ': ' + sizes.join('، ') : '') + '.'
    + (l.from_drafting_standards === true ? ' قياساته من معايير الرسم لأن التصميم لم يحددها.' : '')
    + (l.fitted === true ? ' عُدّل عرضه أو عمق درجاته ليتّسع في غرفته.' : '');
}
// The walk row of a stair drawn between every pair of storeys (round 5): it said
// «غير متحقق — الدرج مرسوم…», which read as if nothing had been checked. It says first what
// was checked (the stair drawn on the plans and the 3D model, joining the storeys, with the
// sizes in the stair row above it), then what was not (walking on it: the headroom above it
// and the handrail), which stays the engineering office's.
export const STAIR_WALK_DRAWN = 'ما فُحص: الدرج مرسوم في المخططات والمجسّم ويصل بين الأدوار بالقياسات المذكورة أعلاه. ما لم يُفحص: المشي الفعلي عليه (ارتفاع السقف فوقه والدرابزين)، ويراجعه المكتب الهندسي.';
// Why walking between the storeys is not verified when no stair is drawn between them
// (the row then reads «غير متحقق — » and this).
export function stairWalkReason(geometryMissing) {
  if (geometryMissing) return 'هندسة الدرج أو المصعد بين الأدوار غير مكتملة في النموذج.';
  return 'لم يُنفّذ فحص يثبت الانتقال الفعلي عبر الدرج أو المصعد بين الأدوار.';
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
// A small room with a long name («غرفة ملابس الجناح الرئيسي» in 1.8 × 2.8 m, live 2026-12-23) had
// no name on the plan: three lines, only where one or two do not fit.
function threeLines(text) {
  const words = text.split(/\s+/);
  let best = null;
  for (let i = 1; i < words.length - 1; i++) {
    const first = words.slice(0, i).join(' '), rest = twoLines(words.slice(i).join(' ')), wide = Math.max(textEm(first), ...rest.map(textEm));
    if (!best || wide < best.wide) best = {lines: [first, ...rest], wide};
  }
  return best && best.lines;
}
/** The order to paint rectangles [x, z, w, d] that may lie within one another: the
 *  indexes of `rects`, what lies within another after it (a deck within a garden, a
 *  carport on a paved yard), and otherwise by `rank` (lower first), then as given.
 *  «Within» is nine tenths of its area inside a larger one. */
export function paintOrder(rects, rank = []) {
  const area = r => r[2] * r[3];
  const shared = (a, b) => Math.max(0, Math.min(a[0] + a[2], b[0] + b[2]) - Math.max(a[0], b[0])) * Math.max(0, Math.min(a[1] + a[3], b[1] + b[3]) - Math.max(a[1], b[1]));
  const depth = rects.map((a, i) => rects.filter((b, j) => j !== i && area(b) > area(a) + 1e-9 && shared(a, b) >= area(a) * .9).length);
  return rects.map((_, i) => i).sort((a, b) => depth[a] - depth[b] || (rank[a] ?? 0) - (rank[b] ?? 0) || a - b);
}
/** Where a one-line name goes inside the rectangle [x, z, w, d] it names when other
 *  things are drawn over part of it (a pool on a garden, the building on a yard).
 *  The middle, when the whole name is clear there; otherwise the nearest place within
 *  the rectangle where it is clear of every `covers` rectangle, at a smaller size
 *  (not below `min`) only when no place holds it at its own. With no clear place the
 *  name stays in the middle. `vertical` is a name written along the depth.
 *  Returns {x, y, size, moved}: the middle of the text. */
export function clearLabelSpot(text, rect, covers, {size, min = size, vertical = false} = {}) {
  const [x, z, w, d] = rect, cx = x + w / 2, cz = z + d / 2, centre = {x: cx, y: cz, size, moved: false};
  const over = (Array.isArray(covers) ? covers : []).filter(c => Array.isArray(c) && c.length === 4 && c.every(Number.isFinite))
    .map(([ox, oz, ow, od]) => [Math.max(x, ox), Math.max(z, oz), Math.min(x + w, ox + ow), Math.min(z + d, oz + od)])
    .filter(o => o[2] - o[0] > .01 && o[3] - o[1] > .01).slice(0, 40);
  if (!over.length || !(size > 0) || !(w > 0 && d > 0)) return centre;
  const em = textEm(text), eps = 1e-6;
  const hit = (px, pz, bw, bh) => over.some(o => px - bw / 2 < o[2] - eps && px + bw / 2 > o[0] + eps && pz - bh / 2 < o[3] - eps && pz + bh / 2 > o[1] + eps);
  for (const scale of [1, .85, .7, .6]) {
    const s = size * scale;
    if (scale < 1 && s < min - eps) break;
    // The name with a little air around it, as wide as the generous estimate of its letters.
    const along = em * s + s * .6, across = s * 1.5, bw = vertical ? across : along, bh = vertical ? along : across;
    if (bw > w + eps || bh > d + eps) continue;
    if (scale === 1 && !hit(cx, cz, bw, bh)) return centre;
    // The nearest clear place has each coordinate in the middle, against an edge of the
    // rectangle, or against an edge of something drawn over it.
    const xs = [cx, x + bw / 2, x + w - bw / 2, ...over.flatMap(o => [o[0] - bw / 2, o[2] + bw / 2])].filter(v => v - bw / 2 >= x - eps && v + bw / 2 <= x + w + eps);
    const zs = [cz, z + bh / 2, z + d - bh / 2, ...over.flatMap(o => [o[1] - bh / 2, o[3] + bh / 2])].filter(v => v - bh / 2 >= z - eps && v + bh / 2 <= z + d + eps);
    let best = null;
    for (const px of xs) for (const pz of zs) {
      const far = Math.hypot(px - cx, pz - cz);
      if ((!best || far < best.far - eps) && !hit(px, pz, bw, bh)) best = {far, x: px, y: pz};
    }
    if (best) return {x: Math.round(best.x * 1000) / 1000, y: Math.round(best.y * 1000) / 1000, size: s, moved: best.far > eps || scale < 1};
  }
  return centre;
}
/** Where a room's name and size go inside its w × d rectangle (plan metres).
 *  Picks the largest legible name: one line or two (three where those do not fit),
 *  across the room or along a tall narrow one; the size line is «w × d م», shortened to the area, or left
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
  for (const splits of [[[text], twoLines(text)], [threeLines(text)]]) for (const vertical of best ? [] : d > w * 1.6 ? [false, true] : [false]) {
    const along = (vertical ? d : w) * .86, across = (vertical ? w : d) * .86;
    for (const lines of splits) {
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

// ---------------------------------------------------------------- plan view ----
// Launch test 2026-12-02 (W-5): the warehouse's 90 × 84 m plot filled the review
// plan, so its 12 × 8 m office read as specks with names cut off, and the plan had
// no zoom. A plot larger than PLAN_FIT_SITE_M opens on the floor's own rooms; the
// plan zooms (in steps, or a pinch) and pans, and names are laid out for the part
// in view, so a name that does not fit yet fits once zoomed in.
export const PLAN_FIT_SITE_M = 40;
export const PLAN_MIN_VIEW_M = 4;          // the closest zoom: 4 m across
const viewPad = (w, d) => Math.max(w, d) * .035;
// The whole plot with its usual margin: [x, y, w, h] in plan metres (y = z).
export function wholePlotView(site) {
  const w = Number(site?.w) || 0, d = Number(site?.d) || 0, pad = viewPad(w, d);
  return [-pad, -pad, w + 2 * pad, d + 2 * pad];
}
// The plan's opening view: the whole plot, or on a large plot the rooms of the floor
// shown (their bounding box and a margin), when that is a real zoom. force: the rooms
// whatever the plot's size («المبنى»).
export function planFitView(site, rects, {force = false} = {}) {
  const whole = wholePlotView(site);
  const rows = (rects || []).filter(r => Array.isArray(r) && r.length === 4 && r.every(Number.isFinite) && r[2] > 0 && r[3] > 0);
  if ((!force && Math.max(Number(site?.w) || 0, Number(site?.d) || 0) <= PLAN_FIT_SITE_M) || !rows.length) return whole;
  const x0 = Math.min(...rows.map(r => r[0])), z0 = Math.min(...rows.map(r => r[1]));
  const x1 = Math.max(...rows.map(r => r[0] + r[2])), z1 = Math.max(...rows.map(r => r[1] + r[3]));
  const margin = Math.max(2, Math.max(x1 - x0, z1 - z0) * .06);
  const box = [x0 - margin, z0 - margin, x1 - x0 + 2 * margin, z1 - z0 + 2 * margin];
  return force || box[2] * box[3] < whole[2] * whole[3] * .85 ? box : whole;
}
// Zoom a view by `factor` (> 1 closer) about the point `at` [x, y], which stays put,
// kept between PLAN_MIN_VIEW_M across and the whole plot.
export function zoomView(view, factor, at, whole) {
  const [x, y, w, h] = view, limit = Math.max(whole[2], whole[3]);
  let k = 1 / factor;
  if (Math.max(w, h) * k < PLAN_MIN_VIEW_M) k = PLAN_MIN_VIEW_M / Math.max(w, h);
  if (Math.max(w, h) * k > limit) k = limit / Math.max(w, h);
  const [ax, ay] = at || [x + w / 2, y + h / 2];
  return panView([ax - (ax - x) * k, ay - (ay - y) * k, w * k, h * k], 0, 0, whole);
}
// Move a view by (dx, dy) metres, never wholly off the plot.
export function panView(view, dx, dy, whole) {
  const [x, y, w, h] = view;
  const clamp = (v, lo, hi) => lo > hi ? (lo + hi) / 2 : Math.min(hi, Math.max(lo, v));
  return [clamp(x + dx, whole[0] - w / 2, whole[0] + whole[2] - w / 2), clamp(y + dy, whole[1] - h / 2, whole[1] + whole[3] - h / 2), w, h];
}
// Launch test 2026-12-02 (C-3): an outside door named as an emergency exit is
// labelled on the plan, outside its wall, along it. line: [x1, y1, x2, y2] of the
// door; outward: the side away from the building (+1 larger x or y, −1 smaller).
export const EXIT_WORDS = 'مخرج طوارئ';
export function exitLabelAt(line, outward, size) {
  const [x1, y1, x2, y2] = line, along = Math.abs(x2 - x1) >= Math.abs(y2 - y1), gap = size * .9;
  const cx = (x1 + x2) / 2, cy = (y1 + y2) / 2;
  return along ? {x: cx, y: cy + outward * (gap + size / 2), vertical: false}
    : {x: cx + outward * (gap + size / 2), y: cy, vertical: true};
}

// QA 2026-11-29: the list showed «صورة plan_L0», «برنامج المشروع JSON». The renders
// are named by what they show, the JSON files are for the engineer view, and the
// report opens as text on the page.
export const isEngineerFile=name=>/\.json$/i.test(name||'');
export function designImageName(filename){
  const stem=String(filename||'').replace(/^.*\//,'').replace(/\.png$/i,'').toLowerCase();
  const variant=/^(?:variant|alt|alternative|option)[_-]?(.*)$/.exec(stem);
  if(variant){
    const inner=variant[1]?designImageWhat(variant[1]):null;
    return 'بديل'+(inner?': '+inner:/^[a-z]?\d+$/.test(variant[1])?' '+variant[1].replace(/\D/g,''):'');
  }
  return designImageWhat(stem);
}
function designImageWhat(stem){
  let m;
  if((m=/^(?:floor_?)?plan[_-]?(?:l|level|floor)?[_-]?(\d+)$/.exec(stem)))return 'مخطط '+floorLabel(Number(m[1]))+' (صورة)';
  if((m=/^plan[_-]?b(\d+)$/.exec(stem)))return 'مخطط '+floorLabel(-Number(m[1]))+' (صورة)';
  if(/^plan[_-]?(?:roof|r)$/.test(stem))return 'مخطط السطح (صورة)';
  if(/^(?:plan[_-]?)?site(?:[_-]?plan)?$/.test(stem))return 'مخطط الموقع (صورة)';
  if((m=/^(?:view|render|perspective|3d)[_-]?(\d+)$/.exec(stem)))return 'منظور '+m[1];
  if((m=/^section[_-]?([a-z]|\d+)$/.exec(stem)))return 'مقطع '+m[1].toUpperCase();
  if((m=/^elevation[_-]?(n|s|e|w|north|south|east|west)$/.exec(stem)))return 'الواجهة '+{n:'الشمالية',s:'الجنوبية',e:'الشرقية',w:'الغربية'}[m[1][0]];
  return null;
}
export const imageRank=name=>{const what=designImageName(name)||'';return /^مخطط/.test(what)?0:/^مقطع|^الواجهة/.test(what)?1:/^منظور/.test(what)?2:/^بديل/.test(what)?3:4;};
