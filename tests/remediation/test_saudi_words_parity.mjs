// The page reads the everyday Saudi room words, the counts and capacity a brief states,
// and its sizes in feet or spoken words, as the server does (G-33, G-04 part A, B9,
// 2026-12-10): brief-program.mjs (statedRooms, roomSizes, statesExtraLevel) against
// acs_brief_check.py (extract, every_path, extra_level), and the one words file both
// read (acs_room_words.json, through tools/build_requirement_metrics.py).
// The floor count a brief says in other words («46 دور»، «أرضي و7 أدوار»، «دورين عيادات
// ودور مكاتب») is the same number on the page (analyzeBrief) as on the server (extract),
// study corpus 2026-12-10; so is the room a size is said with («حمام عائلي 3.5 × 2.5 م»،
// «صالة عائلية ودرج 4.1 × 3.4 م» is the stair's).
// No DOM, provider or npm dependency.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {statedRooms, roomSizes, statesExtraLevel, analyzeBrief, assumedShown, WHEN_SHOWN, ASSUMED, NOT_CHECKED}
  from '../../public/app/core/brief-program.mjs';
import {roomWords} from '../../public/app/generated/requirement-metrics.mjs';
import {ROLE_NAMES} from '../../public/app/core/plan-labels.mjs';
import {ROLE_LABEL} from '../../public/app/core/floor-program.mjs';

const ROOT = new URL('../../', import.meta.url).pathname;
const briefs = [
  'فيلا فيها مشب ومغاسل ومطبخ خارجي وجيم وسينما وركن قهوة ومنور ومظلة سيارات',
  'فيلا فيها نادي رياضي وصالة رياضية، وسينما منزلية في القبو',
  'فيلا فيها مقلطين ومجلس رجال ومجلس نساء',
  'مجلس رجال 5 × 6 ومجلس نساء 4 × 5 ومشب',
  'مدرسة 15 فصلاً', 'فندق 80 غرفة فندقية', 'مستشفى 170 سريرًا و5 غرف عمليات', 'مبنى إداري 14 مكتبًا وغرفتا اجتماعات',
  'مول 218 محلًا', 'مسجد يتسع 500 مصلٍ', 'قاعة بطاقة استيعابية 300 شخص',
  'غرفة نوم 12x14 ft', 'مجلس 16 × 20 قدم', 'صالة خمسة ونص في أربعة', 'مطبخ ثلاثة وربع في أربعة',
  // 11 to 19 as a side, and never the first word of a longer number (30 December)
  'صالة خمسة في خمسة عشر', 'مستودع عشرة في ثمانية عشر', 'صالة اثني عشر ونص في ستة', 'مجلس خمسطعش في اثنعش', 'صالة خمسة في خمسة وعشرين', 'مجلس ستة في سبع عشرة', 'مجلس عشرة في سبعة',
  'فيلا دورين مع تأسيس مصعد', 'فيلا دورين ومصعد مستقبلي', 'فيلا دورين ومصعد لاحقًا', 'فيلا دورين ومصعد',
  'فيلا دورين وملاحق أرضية', 'فيلا دورين وملحق أرضي', 'فيلا دورين وملحق خارجي', 'فيلا دورين وملحق علوي',
  'مسبح إن أمكن', 'بدون مشب', 'لا نريد سينما', 'بيت قرب النادي', 'خمسة عشر فصلا', 'مبنى إداري فيه اثنا عشر مكتبا و3 مصاعد', 'سكن عمال 45 غرفة نوم، في كل دور خمسطعش غرفة نوم', 'فندق 75 غرفة فندقية، في كل دور خمسة عشر غرفة فندقية', 'فيلا فيها خمسة عشر غرف نوم 4 × 4', 'مبنى دور واحد عشرة مكاتب', 'عمارة على شارع خمسة عشر محلات تحت وشقق فوق', 'مبنى أربعة عشر مكتب\nعشرة محلات', 'مكتبة فيها 3 مكتبات',
  'صالة طعام ومطبخ خارجي ومطبخ', 'مسجد ومصلى للنساء',
  // What an area leaves out is no room; a place nearby is none either (2026-12-10).
  'فيلا دورين، مسطحات البناء 380 م² قبل خصم الجدران والدرج والمصعد والمناور',
  'الأرض قريبة من النادي الرياضي، فيلا 5 غرف',
  'بعد خصم المناور والمصاعد', 'قبل خصم الجدران، ونبي منور في الوسط', 'المساحة بعد خصم الجدران وفيها منور ومصعد',
  'المساحة لا تشمل 3 مكاتب، ومبنى إداري 14 مكتبًا', 'المساحة بعد خصم الجدران غرفة نوم 4×5 ومطبخ 3×4',
  'الملحق يتكون من جيم وسينما', 'الأرض مقابل السينما وبجنب الجيم', 'المدخل قرب مظلة السيارات',
  readFileSync(ROOT + 'tests/remediation/fixtures/brief_reader/owner_brief.txt', 'utf8'),
  // The floor count in other words, and what is not the building's floors (2026-12-10).
  'برج سكني 46 دور', 'عمارة 18 دور فيها 4 شقق في كل دور', 'مبنى من 12 طابق', 'عمارة سكنية أرضي و7 أدوار',
  'فيلا أرضي ودور ثاني', 'مجمع طبي دورين عيادات ودور مكاتب', 'المبنى 14.4 × 13.4 م ودورين',
  'مكتب 7.3 × 7.3 م، دور واحد. فيه غرفة', 'مبنى 3 أدوار غير الأرضي', 'فيلا أرضي + دورين',
  'مبنى إداري أرضي وأول وثاني وثالث', 'برج سكني 46 دور، وفيلا معلقة من 3 أدوار في الأعلى',
  'عمارة 4 أدوار فيها شقة تمتد على دورين', 'فيلا دورين فيها صالة بارتفاع دورين',
  'برج مكاتب فيه حديقة معلقة كل ثلاث أدوار', 'مركز تجاري أرضي ودورين علويين', 'فندق 3.5 دور',
  'مدرسة: الفصول من الثاني إلى الرابع، والإدارة في الأرضي', 'مبنى قبو وأرضي و3 أدوار',
  'مكتبة حي 233 م²، أرضي وأول: المكتبة في الأرضي',
  // A size goes to the room said with it; «حمام» is a bathroom, «حمام سباحة» a pool (2026-12-10).
  'استراحة: وحمام عائلي 3.5 × 2.5 م، وغرفة نوم 5 × 3 م', 'غرفة نوم ماستر 5 × 4.5 م وحمامها 2.2 × 2 م',
  'استراحة: و4 حمامات كل حمام 2.5 × 2.5 م', 'استراحة فيها حمام سباحة 8 × 4 م',
  'فيلا: وصالة عائلية ودرج 4.1 × 3.4 م وممر 6.4 × 1.5 م', 'فيلا: ومطبخ وطاولة خدمة وغسيل 2.2 × 1.8 م ومستودع 1.8 × 4.7 م',
  'استراحة: وحمام مشترك فيه ركن غسيل 3.5 × 2.2 م', 'استراحة: وصالة معيشة وطعام لـ8 أشخاص 8 × 5 م، ومطبخ',
  'مجلس بغرفة نوم ومسبح (استراحة صغيرة) مقاسها 10.4 × 8.3 م: ومجلس 5 × 6 م',
  // «كل واحدة» between the rooms and their size names each of them (final audit 2026-12-11, M-1).
  'شقة فيها غرفتي نوم، كل واحدة نحو 3.5 × 4 م، ومطبخ', 'وثلاث غرف نوم، كل منها 4 × 4 م',
  // Counts and capacity of other building types (D1-10, readiness 2026-12-16): exam rooms,
  // guest rooms, chalets, shops said with their size, seats, guests and worshippers.
  'مجمع عيادات: استقبال وانتظار وست غرف كشف', 'مجمع عيادات فيه 6 غرف كشف وغرفتا فحص', 'فندق فيه 60 غرفة نزلاء',
  'منتجع فيه 12 شاليه', 'استراحة فيها شاليهين', '6 محلات كل محل 5×12', '10 مكاتب كل مكتب 3×4', '3 غرف نوم 4×4',
  'مطعم 120 كرسي', 'صالة فيها 4 كراسي', 'قاعة مناسبات 600 ضيف', 'مجلس 20 ضيف', 'مسجد يكفي 200 مصلي',
  'لا أحتاج قاعة تتسع حتى ١٬٥٠٠ شخص', 'لا أريد قاعة لـ1,500 شخص، أحتاج قاعة لـ2,500 شخص',
  'لحوالي 11,400 مصلي', 'جامع يتسع 2,500 مصلي', 'مدرسة لـ١٬٣٠٠ طالب', 'مكتب لـ2500 موظف',
  'رجال لـ3,000 شخص ونساء لـ1,500 شخص', 'قاعة تتسع حتى 1,100 شخص', '٢٬٤٠٠ مقعد', 'يتسع 120,300 مصلي',
  'روضة أطفال 15 فصل لحوالي 450 طفل', 'مستوصف فيه 8 عيادات', 'غرفة طعام لـ 12 شخص',
];

const script = `
import json, sys
sys.path.insert(0, ${JSON.stringify(ROOT)})
import acs_brief_check as BC
import acs_floor_program as FP
briefs = json.loads(sys.stdin.read())
strip = lambda r: {k: v for k, v in r.items() if k != "id"}
out = {"rooms": [[strip(r) for r in BC.extract(b) if BC.every_path(r)] for b in briefs],
       "sizes": [[[r["evidence"], r["sides"], r["shown"]] for r in BC.extract(b) if r["metric"] == "stated_room_size_m"]
                 for b in briefs],
       "extra": [BC.extra_level(BC.plain(b)) for b in briefs],
       "levels": [[[r["expected"], r["evidence"]] for r in BC.extract(b) if r["metric"] == "level_count"] for b in briefs],
       "words": {k: v for k, v in BC.ROOM_WORDS.items() if not k.startswith("_")},
       "shown": [BC.WHEN_SHOWN, BC.ASSUMED, BC.NOT_CHECKED, BC.assumed_shown([4, 5]), BC.assumed_shown([2.5, 3])],
       "labels": FP.ROLE_LABEL}
print(json.dumps(out, ensure_ascii=False))`;
const run = spawnSync('python3', ['-c', script], {input: JSON.stringify(briefs), encoding: 'utf8',
  env: {...process.env, ACS_ENV: 'test'}});
assert.equal(run.status, 0, run.stderr);
const py = JSON.parse(run.stdout);

let passed = 0;
function check(name, fn) { fn(); passed += 1; console.log('PASS ' + name); }
const strip = r => Object.fromEntries(Object.entries(r).filter(([k]) => k !== 'id'));

check('one words file: the page reads what the server reads', () => {
  assert.deepEqual(JSON.parse(JSON.stringify(roomWords)), py.words);
  assert.deepEqual([WHEN_SHOWN, ASSUMED, NOT_CHECKED, assumedShown([4, 5]), assumedShown([2.5, 3])], py.shown);
});

check('the rooms, counts and capacity a brief states are the same rows on the page', () => {
  briefs.forEach((b, i) => assert.deepEqual(statedRooms(b).map(strip), py.rooms[i], b.slice(0, 60)));
  // and the corpus says something: each kind is read at least once
  const keys = new Set(py.rooms.flat().map(r => r.key || r.family || r.metric));
  for (const k of ['fire_pit', 'basin_room', 'outdoor_kitchen', 'gym', 'cinema', 'coffee_pantry', 'light_well', 'carport',
    'majlis_men', 'majlis_women', 'lift_shaft', 'dining', 'classroom', 'hotel_room', 'bed', 'office', 'meeting_room',
    'shop', 'operating_room', 'stated_capacity']) assert.ok(keys.has(k), k);
});

check('sizes in feet and in spoken words are read alike', () => {
  briefs.forEach((b, i) => assert.deepEqual(roomSizes(b).map(r => [r.evidence, r.sides, r.shown]), py.sizes[i], b.slice(0, 60)));
  assert.deepEqual(roomSizes('غرفة نوم 12x14 ft').map(r => [r.sides, r.shown]),
    [[[3.66, 4.27], '12 × 14 قدم = 3.66 × 4.27 م صافٍ بين الوجوه الداخلية للجدران']]);
  assert.deepEqual(roomSizes('صالة خمسة ونص في أربعة').map(r => r.sides), [[5.5, 4]]);
  for (const [said, sides] of [['صالة خمسة في خمسة عشر', [[5, 15]]], ['صالة اثني عشر ونص في ستة', [[12.5, 6]]], ['مجلس خمسطعش في اثنعش', [[15, 12]]], ['صالة خمسة في خمسة وعشرين', []], ['مجلس ستة في ستة عشر', [[6, 16]]]])
    assert.deepEqual(roomSizes(said).map(r => r.sides), sides, said);
  assert.deepEqual(roomSizes('استراحة: و4 حمامات كل حمام 2.5 × 2.5 م').map(r => [r.role, r.sides, r.count]), [['bathroom', [2.5, 2.5], 4]]);
  assert.deepEqual(roomSizes('فيلا: وصالة عائلية ودرج 4.1 × 3.4 م وممر 6.4 × 1.5 م'), []);
  assert.deepEqual(roomSizes('استراحة: وصالة معيشة وطعام لـ8 أشخاص 8 × 5 م، ومطبخ').map(r => [r.role, r.sides]), [['living', [8, 5]]]);
  assert.deepEqual(roomSizes('شقة فيها غرفتي نوم، كل واحدة نحو 3.5 × 4 م، ومطبخ').map(r => [r.role, r.sides, r.count]), [['bedroom', [3.5, 4], 2]]);
});

check('a ground or outside annex is no storey; an upper annex is one', () => {
  briefs.forEach((b, i) => assert.equal(statesExtraLevel(b), py.extra[i], b.slice(0, 60)));
  assert.equal(statesExtraLevel('فيلا دورين وملاحق أرضية'), false);
  assert.equal(statesExtraLevel('فيلا دورين وملحق علوي'), true);
});

check('the floor count a brief states is the same number on the page', () => {
  // The page lists the count and drops it with the program when an annex or a roof room is
  // named (buildStatedProgram); the server holds none then (extract). A basement is below the
  // storeys counted, so both hold the count beside it (FB-05, D1-39).
  const pageLevels = b => statesExtraLevel(b, true) ? []
    : analyzeBrief(b).candidates.filter(c => c.metric === 'level_count').map(c => [c.expected, c.evidence]);
  // (from the first of these briefs on: the page also reads a list of floors past the
  // first sentence, which the server leaves to the AI reader, as before)
  const from = briefs.indexOf('برج سكني 46 دور');
  briefs.forEach((b, i) => { if (i >= from) assert.deepEqual(pageLevels(b), py.levels[i], b.slice(0, 60)); });
  assert.deepEqual(pageLevels('برج سكني 46 دور'), [[46, '46 دور']]);
  assert.deepEqual(pageLevels('عمارة سكنية أرضي و7 أدوار'), [[8, 'أرضي و7 أدوار']]);
  assert.deepEqual(pageLevels('مجمع طبي دورين عيادات ودور مكاتب'), [[3, 'دورين عيادات ودور مكاتب']]);
  assert.deepEqual(pageLevels('برج مكاتب فيه حديقة معلقة كل ثلاث أدوار'), []);
});

check('every everyday room has its Arabic name on the plan and in the floor program', () => {
  for (const spec of roomWords.rooms) {
    assert.equal(typeof ROLE_NAMES[spec.key], 'string', spec.key);
    assert.equal(ROLE_LABEL[spec.key], py.labels[spec.key], spec.key);
    assert.equal(ROLE_LABEL[spec.key], spec.plural_label, spec.key);
  }
  assert.equal(ROLE_NAMES.lift_shaft, 'بئر مصعد');
});

console.log(`SAUDI WORDS PARITY: ${passed} passed, 0 failed`);
