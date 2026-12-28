import assert from 'node:assert/strict';
import {arabicOrdinal, faultTitle, findingPlace, floorLabel, placedTitles, planRoomName, requirementPlace, roomNameFromId, spaceName} from '../../public/app/core/plan-labels.mjs';
import {readFileSync} from 'node:fs';

// Owner-facing names for saved rooms and floors (UX audit M5/m6): no internal ids,
// ordinal Arabic floors.
assert.deepEqual([0, 1, 2, 3, 10, 11, 12, 20, 21, 25, 30].map(floorLabel), [
  'الدور الأرضي', 'الدور الأول', 'الدور الثاني', 'الدور الثالث', 'الدور العاشر', 'الدور الحادي عشر',
  'الدور الثاني عشر', 'الدور العشرون', 'الدور الحادي والعشرون', 'الدور الخامس والعشرون', 'الدور الثلاثون']);
assert.deepEqual([-1, -2].map(floorLabel), ['القبو', 'القبو الثاني']);
assert.equal(arabicOrdinal(100), null);
assert.equal(floorLabel(120), 'الدور 120');
console.log('PASS ordinal Arabic floor names');

const room = (template, id, label) => ({label, source: {template, room_id: id}});
const projections = [
  {level_index: 0, primitives: [room('residential_2', 'residential_2_apartment_1_bedroom_1', 'غرفة نوم ١ - الشقة ١')]},
  {level_index: 1, primitives: [room('residential_2__stairs_1', 'residential_2_apartment_1_bedroom_1', 'غرفة نوم ١ - الشقة ١')]},
  {level_index: 2, level_kind: 'roof', level_auto: true, primitives: [room('roof', 'roof_residential_2_apartment_1_bedroom_1', 'سطح')]},
];
assert.equal(planRoomName(projections, 'residential_2__stairs_1', 'residential_2_apartment_1_bedroom_1'), 'غرفة نوم ١ - الشقة ١ – الدور الأول');
assert.equal(planRoomName(projections, null, 'residential_2_apartment_1_bedroom_1'), 'غرفة نوم ١ - الشقة ١ – الدور الأرضي');
assert.equal(planRoomName(projections, 'roof', 'roof_residential_2_apartment_1_bedroom_1'), 'السطح فوق غرفة نوم ١ - الشقة ١');
assert.equal(planRoomName([], 'residential_2', 'residential_2_apartment_2_bathroom_1'), 'دورة مياه ١ – الشقة ٢');
assert.equal(roomNameFromId('residential_2_shared_corridor'), 'الممر المشترك');
assert.equal(roomNameFromId('x9_unknown'), 'فراغ', 'an unknown id is never shown raw');
for (const name of [planRoomName(projections, 'residential_2', 'residential_2_apartment_1_bedroom_1'), roomNameFromId('a1_bath1_d_corr1')])
  assert.ok(!/[a-z]_[a-z0-9]/i.test(name), 'no internal id in: ' + name);
console.log('PASS room names from the review packet, roof decks and generated ids');

// QA 2026-11-29: the area table showed «parking», «dressing», «maid_room» … to a homeowner.
{
  const {roleName, ROLE_NAMES} = await import('../../public/app/core/plan-labels.mjs');
  assert.deepEqual(['parking', 'dressing', 'maid_room', 'terrace', 'yard_pool', 'accessible_toilet', 'exam_room'].map(roleName),
    ['موقف', 'غرفة ملابس', 'غرفة خادمة', 'تراس', 'مسبح', 'حمام لذوي الإعاقة', 'غرفة فحص']);
  assert.equal(roleName('Maid Room'), 'غرفة خادمة', 'a spelled-out use reads the same');
  assert.equal(roleName('x_unknown'), null, 'an unknown use is not guessed');
  for (const [role, name] of Object.entries(ROLE_NAMES)) assert.ok(/[؀-ۿ]/.test(name) && !/[a-z]/i.test(name), role + ' has an Arabic name');
  // Every use the engine's typology packs and the villa designer write has a name.
  for (const role of ['bedroom', 'living', 'majlis', 'kitchen', 'bathroom', 'laundry', 'storage', 'stairs', 'elevator', 'corridor',
    'entrance', 'receiving', 'shipping', 'staging', 'classroom', 'prayer_room', 'patient_room', 'guest_room', 'driver_room', 'pool'])
    assert.ok(roleName(role), role);
  console.log('PASS room uses have Arabic names for the area tables');
}

// Room names on the 2D plan (live review: doubled/smeared text, small rooms overflowing).
// The owner's ground floor: one flat, 19+ rooms, from tests/remediation/floor_program_fixture.py.
{
  const {roomLabelLayout, textEm} = await import('../../public/app/core/plan-labels.mjs');
  const rooms = [['الدرج', 2.6, 5], ['المصعد', 2, 2.2], ['بهو مدخل العمارة', 2, 2.8], ['ردهة مدخل الضيوف', 1.2, 2.8],
    ['ممر الشقة', 1.2, 13.2], ['مجلس الضيوف', 4, 4.5], ['مغاسل ودورة مياه الضيوف', 3.2, 3.3], ['حمام المسبح', 3.2, 1.2],
    ['الصالة العائلية', 4, 5], ['السفرة', 3.2, 3.4], ['المطبخ الرئيسي', 4.6, 2.8], ['مستودع المؤن', 1.4, 1.8],
    ['الغسيل والتخزين', 1.8, 1.8], ['ممر الخدمة', 1.4, 1.8], ['غرفة نوم للأبناء 1', 4.6, 2.45], ['الحمام العائلي', 4.6, 1.5],
    ['غرفة نوم للأبناء 2', 4.6, 2.45], ['غرفة النوم الرئيسية', 4, 3.8], ['حمام غرفة النوم الرئيسية', 3.2, 3.8], ['ممر', 3.2, .9]];
  const extent = 26.75, opts = {min: extent * .009, max: extent * .026};      // as connected-workspace draws a 20 × 25 m site
  for (const [name, w, d] of rooms) {
    const layout = roomLabelLayout(name, w, d, opts);
    assert.ok(layout, 'every room of the flat is named: ' + name);
    const along = layout.vertical ? d : w, across = layout.vertical ? w : d;
    assert.ok(layout.along <= along * .861);
    for (const item of layout.items) {
      assert.ok(textEm(item.text) * item.size <= layout.along + 1e-6, name + ': «' + item.text + '» fits along the room');
      assert.ok(item.size >= opts.min * (item.kind === 'name' ? 1 : .6) - 1e-3 && item.size <= opts.max + 1e-3, name + ' size within the drawing scale');
      assert.ok(Math.abs(item.offset) + item.size * .6 <= across / 2 + 1e-6, name + ': the stack fits across the room');
    }
    const names = layout.items.filter(item => item.kind === 'name');
    assert.equal(names.map(item => item.text).join(' ').replace('…', ''), name, 'the whole name, at most on two lines');
    assert.ok(names.length <= 2 && new Set(names.map(item => item.size)).size === 1);
    const size = layout.items.find(item => item.kind === 'size');
    if (size) assert.ok(size.size < names[0].size, 'the size line is smaller than the name');
  }
  // The previous fixed formula overflowed small rooms: name size max(.16, min(w, d) × .105) on one line.
  const old = (name, w, d) => textEm(name) * Math.max(.16, Math.min(w, d) * .105) > w;
  assert.ok(old('ردهة مدخل الضيوف', 1.2, 2.8) && old('حمام غرفة النوم الرئيسية', 3.2, 3.8) && old('مغاسل ودورة مياه الضيوف', 3.2, 3.3));
  // Small rooms: the size line shortens to the area or is left out; a tall corridor is named along its length.
  const pantry = roomLabelLayout('مستودع المؤن', 1.4, 1.8, opts);
  assert.ok(!pantry.items.some(item => item.text === '1.4 × 1.8 م'), 'no full size line that would overflow');
  assert.equal(roomLabelLayout('ممر الشقة', 1.2, 13.2, opts).vertical, true);
  assert.equal(roomLabelLayout('مجلس الضيوف', 4, 4.5, opts).items.at(-1).text, '4 × 4.5 م');
  // A long name in a tiny room is cut (full name stays in the room list); a sliver gets no text.
  const cut = roomLabelLayout('غرفة الملابس والتخزين الإضافية للجناح', .9, .9, opts);
  assert.ok(cut.items.length === 1 && cut.items[0].text.endsWith('…') && textEm(cut.items[0].text) * cut.items[0].size <= cut.along + 1e-6);
  // Live 2026-12-23: a dressing room and a family WC of 2 × 3 m on a 20 × 30 m plot had no name on
  // the plan, too long for two lines at the smallest size. Three lines hold them whole.
  const villa = {min: 32.1 * .009, max: 32.1 * .026};
  for (const name of ['غرفة ملابس الجناح الرئيسي', 'دورة مياه عائلية مقترحة']) {
    const three = roomLabelLayout(name, 2, 3, {...villa, size: [1.8, 2.8]}), lines = three.items.filter(item => item.kind === 'name');
    assert.equal(lines.length, 3);
    assert.equal(lines.map(item => item.text).join(' '), name);
    for (const item of three.items) {
      assert.ok(textEm(item.text) * item.size <= 2 * .86 + 1e-6 && Math.abs(item.offset) + item.size * .6 <= 3 / 2, name + ' stays inside its room');
      assert.ok(item.kind === 'size' || item.size >= villa.min - 1e-3);
    }
  }
  assert.equal(roomLabelLayout('غرفة النوم الرئيسية', 5.2, 4.7, villa).items.filter(item => item.kind === 'name').length <= 2, true, 'a room that fits two lines keeps them');
  assert.equal(roomLabelLayout('ممر', .1, .4, opts), null);
  assert.equal(roomLabelLayout('', 3, 3, opts), null);
  console.log('PASS plan room names fit their rooms: one or two lines, vertical in corridors, shortened size line');
}
// The plan draws them crisp: the room group's outline and fill-opacity do not reach the text.
{
  const {readFileSync} = await import('node:fs');
  const css = readFileSync(new URL('../../public/app/styles/connected-workspace.css', import.meta.url), 'utf8');
  const rule = /#designWorkspace :is\(#cwPlan,\.cw-viewer-fallback\) text \{([^}]*)\}/.exec(css)?.[1] || '';
  for (const part of ['fill-opacity:1', 'paint-order:stroke fill', 'stroke:#', 'font-weight:400'])
    assert.ok(rule.includes(part), 'plan text rule sets ' + part);
  assert.ok(!/stroke-width/.test(rule), 'the halo width comes from each text (proportional), not a CSS length');
  const source = readFileSync(new URL('../../public/app/ui/connected-workspace.mjs', import.meta.url), 'utf8');
  assert.match(source, /'stroke-width':Math\.round\(line\.size\*140\)\/1000/);
  assert.doesNotMatch(source, /Math\.max\(\.16,Math\.min\(w,d\)\*\.105\)/, 'the old fixed label formula is gone');
  console.log('PASS plan text keeps a thin proportional halo and no inherited room outline');
}

// Launch test 2026-12-06 (L3-16): the warehouse «إطلاق2-مستودع» V1 (plan_1f8fb7373699411380518ab05c9d8408,
// read-only SQL) is roofed at three heights (acs_roof: the cold room at +7.15, the office
// storey at +7.20, the hall at +10.65), and the review listed «السطح ١ / ٢ / ٣», read as three
// roof storeys. Each roof is named by what it covers.
{
  const {roofName} = await import('../../public/app/core/plan-labels.mjs');
  const level = (index, rooms, kind = null) => ({level_index: index, level_kind: kind, level_auto: kind === 'roof',
    primitives: rooms.map(([label, rect], i) => ({label, rect_xz_m: rect, space_rect_area_m2: rect[2] * rect[3], source: {room_id: 'r' + index + '_' + i}}))});
  const deck = rects => rects.map(rect => ['سطح', rect]);
  const ground = level(0, [['منطقة الاستلام والشحن', [16.3, 36, 50.2, 16]], ['منطقة التخزين الجاف', [16.3, 52, 38, 20.2]], ['غرفة التبريد', [54.3, 52, 12.2, 10.2]],
    ['منطقة المرتجعات والحجز', [54.3, 62.2, 12.2, 10]], ['الدرج', [6.1, 36, 3.4, 5.4]], ['دورة مياه الموظفات', [6.1, 41.4, 3.4, 1.8]], ['الاستقبال', [9.5, 36, 3.6, 7.2]],
    ['مكتب مشرف المستودع', [13.1, 36, 3.2, 3.8]], ['ممر إلى المستودع', [13.1, 39.8, 3.2, 1.4]], ['مطبخ صغير', [13.1, 41.2, 3.2, 2]], ['مصلى العمال', [6.1, 43.2, 3.4, 8.4]],
    ['غرفة تبديل ملابس العمال', [6.1, 51.6, 3.4, 4.4]], ['ممر خدمات العمال', [9.5, 43.2, 1.8, 12.8]], ['مدخل العمال إلى المستودع', [11.3, 43.2, 5, 1.6]],
    ['مكان الوضوء', [11.3, 44.8, 5, 3.2]], ['دورات مياه العمال', [11.3, 48, 5, 5]], ['غرفة الكهرباء', [11.3, 53, 5, 3]], ['غرفة مضخات الحريق', [11.3, 56, 5, 5]],
    ['غرفة الحارس', [28.6, 1, 3.4, 3.4]], ['دورة مياه الحارس', [26.8, 1, 1.8, 2.4]]]);
  const office = [[6.1, 36, 3.4, 5.4], [6.1, 41.4, 3.4, 1.8], [9.5, 36, 1.8, 7.2], [11.3, 36, 5, 3.4], [11.3, 39.4, 5, 3.8]];
  const first = level(1, [['الدرج', office[0]], ['دورة مياه الموظفين', office[1]], ['ردهة الدور الأول', office[2]], ['مكتب المدير', office[3]], ['مكتب الموظفين', office[4]]]);
  const cold = level(2, deck([[54.3, 52, 12.2, 10.2]]), 'roof'), top = level(3, deck(office), 'roof');
  const hall = level(4, deck([[16.3, 36, 50.2, 16], [16.3, 52, 38, 20.2], [54.3, 62.2, 12.2, 10]]), 'roof');
  const all = [ground, first, cold, top, hall];
  assert.deepEqual([cold, top, hall].map(roof => roofName(roof, all)),
    ['سطح غرفة التبريد', 'سطح الدور الأول', 'سطح منطقة الاستلام والشحن وما يجاورها']);
  // The stair has the same rectangle on both storeys: its deck is the upper one's.
  assert.equal(roofName(level(3, deck([office[0]]), 'roof'), all), 'سطح الدرج');
  assert.equal(roofName(level(3, deck([office[0]]), 'roof'), all, () => 'بيت الدرج'), 'سطح بيت الدرج', 'named as the page names the room');
  assert.equal(roofName(level(5, deck([[0, 0, 4, 4]]), 'roof'), all), null, 'a piece over no room: not guessed');
  assert.equal(roofName(level(5, [], 'roof'), all), null);
  console.log('PASS a building roofed at several heights names each roof by what it covers');
}

// Review 06: the local warehouse's forklift parking zone, read by its id, has its Arabic name.
assert.equal(spaceName('', 'forklift_parking', 'charging'), 'مواقف الرافعات');
console.log('PASS the forklift parking zone is named in Arabic');

// Final QA 2026-12-08 (FM-7): the approved version listed «غرفة بلا نافذة خارجية» three times,
// «غرفة درج لا تتسع…» twice and «عدد غرف دور يخالف برنامجه المؤكد» three times, with no room.
{
  const name = (template, roomId) => planRoomName(projections, template, roomId);
  const findings = [
    {code: 'ROOM_NO_EXTERIOR_WINDOW', room_ref: ['residential_2', 'residential_2_apartment_1_bedroom_1'], message: 'غرفة بلا نافذة'},
    {code: 'ROOM_NO_EXTERIOR_WINDOW', message: '[residential_2__stairs_1/residential_2_apartment_1_bedroom_1] غرفة بلا نافذة'},
    {code: 'STAIR_FIT', room_ref: ['residential_2', 'residential_2_apartment_2_bathroom_1'], message: 'تنبيه درج: …'},
    {code: 'PROGRAM_LEVEL_ROOMS', message: '[F1] الدور الأول: غرف النوم في المخطط 2 والبرنامج المؤكد 3. أضف الناقص بأسمائه من البرنامج.'},
    {code: 'PROGRAM_LEVEL_ROOMS', message: '[F1] الدور الأول: الحمامات ودورات المياه في المخطط 3 والبرنامج المؤكد 2. احذف الزائد أو أكّد برنامجًا جديدًا.'},
    {code: 'BRIEF_NOT_COMPARED', message: 'رقم لم يُقارن'},
  ];
  assert.deepEqual(findings.map(issue => findingPlace(issue, name)), [
    'غرفة نوم ١ - الشقة ١ – الدور الأرضي', 'غرفة نوم ١ - الشقة ١ – الدور الأول', 'دورة مياه ١ – الشقة ٢',
    'الدور الأول · غرف النوم', 'الدور الأول · الحمامات ودورات المياه', '']);
  // One layout drawn for two storeys and a finding about the second alone (26 December 2026): the server names it.
  assert.equal(findingPlace({...findings[0], place: 'الموزع – الدور الثاني'}, name), 'الموزع – الدور الثاني');
  const titles = {ROOM_NO_EXTERIOR_WINDOW: 'غرفة بلا نافذة خارجية', STAIR_FIT: 'غرفة درج لا تتسع لدرج بالحدود الدنيا',
    PROGRAM_LEVEL_ROOMS: 'عدد غرف دور يخالف برنامجه المؤكد', BRIEF_NOT_COMPARED: 'رقم من وصفك لم يُقارن بالتصميم'};
  const shown = placedTitles(findings.map(issue => ({title: titles[issue.code], place: findingPlace(issue, name)})));
  assert.deepEqual(shown, [
    'غرفة بلا نافذة خارجية · غرفة نوم ١ - الشقة ١ – الدور الأرضي',
    'غرفة بلا نافذة خارجية · غرفة نوم ١ - الشقة ١ – الدور الأول',
    'غرفة درج لا تتسع لدرج بالحدود الدنيا',
    'عدد غرف دور يخالف برنامجه المؤكد · الدور الأول · غرف النوم',
    'عدد غرف دور يخالف برنامجه المؤكد · الدور الأول · الحمامات ودورات المياه',
    'رقم من وصفك لم يُقارن بالتصميم']);
  assert.equal(new Set(shown).size, shown.length, 'no two titles in the list read the same');
  // The review list shows these titles; each finding's message is left as it is.
  const workspace = readFileSync(new URL('../../public/app/ui/connected-workspace.mjs', import.meta.url), 'utf8');
  assert.ok(workspace.includes("placedTitles(findings.map(issue=>({title:titleOf(issue),own:!!faultTitle(issue,findingMessage),place:findingPlace(issue,roomName)||requirementPlace(requirementOf(issue),roomName)})))"));
  assert.ok(workspace.includes("el('strong',placed[at],li,'cw-issue-title')"));
  console.log('PASS a review title several findings share names each one\'s room or storey');
  // 28 December 2026: the validator's notes shared one vague title; each now says its own fault, always with its place.
  const fault = (message, code = 'ACS_GEOMETRY_FINDING') => faultTitle({code, message});
  assert.equal(fault('[residential_2/residential_2_apartment_1_bedroom_1] مساحتها 0.8 م² صغيرة جداً.'), 'مساحتها 0.8 م² صغيرة جداً');
  assert.equal(fault('[u/bed] خارج مسطح البناء (10.0×12.0): rect=[1, 2, 3, 4] — أعِد وضعها بالداخل.'), 'خارج مسطح البناء');
  assert.equal(fault('[u/bed] بلا باب — أضِف باباً على حافة مناسبة.'), 'بلا باب');
  for (const message of ['[a/b] rect غير صالح.', "[g] تداخل بين 'bed_1' و'hall' — أزِح إحداهما.", 'x'.repeat(200), 'نص '.repeat(60), undefined])
    assert.equal(fault(message), null, 'an engineer\'s words, or a long line, leave the general title');
  assert.equal(faultTitle({code: 'ACS_GEOMETRY_FINDING', message: "[g] تداخل بين 'bed_1' و'hall' — أزِح إحداهما."}, text => text.replace("'bed_1'", '«غرفة النوم»').replace("'hall'", '«الصالة»')),
    'تداخل بين «غرفة النوم» و«الصالة»', 'in the owner\'s words for its rooms');
  // Independent check, 28 December 2026: titles that lost the fault, or half a room's name.
  assert.equal(fault('[u/bed] البروز رقم 1: نوعه غير معروف — اختر نصف دائري.'), 'البروز رقم 1: نوعه غير معروف');
  assert.equal(fault('[u/bed] معلّق: 0% فقط من مسقطه يقع فوق حيّز في الدور الذي تحته — أعِد وضعه.'), 'معلّق: 0% فقط من مسقطه يقع فوق حيّز في الدور الذي تحته');
  assert.equal(fault('[u/wc] نافذة تفصله عن «غرفة نوم. ثانية» — حوّلها.'), 'نافذة تفصله عن «غرفة نوم. ثانية»');
  assert.equal(fault("[u] تداخل بين 'الصالة' و'غرفة (النوم): الرئيسية' — أزِح إحداهما."), "تداخل بين 'الصالة' و'غرفة (النوم): الرئيسية'");
  assert.equal(fault('الموقع و الموقع يجب أن يكونا أكبر من صفر.'), null, 'a sentence that lost its words is no title');
  assert.equal(fault('[u/bed] بلا باب — أضِف باباً.', 'ROOM_NO_EXTERIOR_WINDOW'), null, 'a code with a title of its own keeps it');
  assert.deepEqual(placedTitles([{title: 'بلا باب', own: true, place: 'المكتب'}, {title: 'بلا باب', own: true, place: ''}, {title: 'رقم', place: 'المكتب'}]),
    ['بلا باب · المكتب', 'بلا باب', 'رقم'], 'a fault says where, even alone');
  // Re-verify 2026-12-09 (N5): an advisory carries the server's lead before its storey.
  const advisory = findings.slice(3, 5).map(issue => ({...issue, severity: 'advisory',
    message: 'ملاحظة استشارية لا تمنع الاعتماد: ' + issue.message}));
  assert.deepEqual(advisory.map(issue => findingPlace(issue, name)),
    ['الدور الأول · غرف النوم', 'الدور الأول · الحمامات ودورات المياه']);
  console.log('PASS an advisory note names its storey too');
}

// Upload test 2026-12-11: a villa designed from an uploaded drawing with no description had
// ten «المخطط لا يحقق متطلبًا مؤكدًا» notes, one per size written on the drawing, none naming
// its room. The room is the requirement's room_id; two rows share the label «مقاس المغاسل».
{
  const drawn = [
    {level_index: 0, primitives: [room('level_0', 'level_0_laundry_1', 'غسيل'), room('level_0', 'level_0_basin_men_1', 'مغاسل رجال'),
      room('level_0', 'level_0_basin_women_1', 'مغاسل نساء'), room('level_0', 'lift_1', 'مصعد')]},
    {level_index: 1, primitives: [room('level_1', 'lift_1', 'مصعد'), room('level_1', 'level_1_dressing_1', 'غرفة ملابس')]},
  ];
  const name = (template, roomId) => planRoomName(drawn, template, roomId);
  const rows = [
    {id: 'drawn-room-size-m', room_id: 'level_0_laundry_1', label: 'مقاس غرفة الغسيل'},
    {id: 'drawn-room-size-m-2', room_id: 'lift_1', label: 'مقاس «مصعد»'},
    {id: 'drawn-room-size-m-5', room_id: 'level_0_basin_men_1', label: 'مقاس المغاسل'},
    {id: 'drawn-room-size-m-6', room_id: 'level_0_basin_women_1', label: 'مقاس المغاسل'},
    {id: 'drawn-room-size-m-9', room_id: 'level_1_dressing_1', label: 'مقاس غرفة الملابس'},
    {id: 'gone', room_id: 'level_0_store_9', label: 'مقاس «مخزن»'},
    {id: 'said', label: 'مقاس المجلس'},
  ];
  assert.deepEqual(rows.map(row => requirementPlace(row, name)), [
    'غسيل – الدور الأرضي', 'مصعد – الدور الأرضي', 'مغاسل رجال – الدور الأرضي', 'مغاسل نساء – الدور الأرضي',
    'غرفة ملابس – الدور الأول', 'مخزن', 'المجلس']);
  assert.equal(requirementPlace(undefined, name), '');
  assert.equal(requirementPlace({room_id: 'level_0_laundry_1'}), '', 'no name in the plan and no label: no place, never «فراغ»');
  const title = 'المخطط لا يحقق متطلبًا مؤكدًا';
  const findings = rows.map(row => ({code: 'REQUIREMENT_MISMATCH', requirement_id: row.id, message: 'مقاس الغرفة الصافي أصغر من المطلوب'}));
  const shown = placedTitles(findings.map((issue, at) => ({title, place: findingPlace(issue, name) || requirementPlace(rows[at], name)})));
  assert.equal(new Set(shown).size, shown.length, 'no two size notes read the same');
  assert.ok(shown.every(text => text.startsWith(title + ' · ')), 'each names its room');
  console.log('PASS a size written on an uploaded drawing names its room in the review title');
}
