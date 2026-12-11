// The page reads the everyday Saudi room words, the counts and capacity a brief states,
// and its sizes in feet or spoken words, as the server does (G-33, G-04 part A, B9,
// 2026-12-10): brief-program.mjs (statedRooms, roomSizes, statesExtraLevel) against
// acs_brief_check.py (extract, every_path, extra_level), and the one words file both
// read (acs_room_words.json, through tools/build_requirement_metrics.py).
// No DOM, provider or npm dependency.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {statedRooms, roomSizes, statesExtraLevel, assumedShown, WHEN_SHOWN, ASSUMED, NOT_CHECKED}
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
  'فيلا دورين مع تأسيس مصعد', 'فيلا دورين ومصعد مستقبلي', 'فيلا دورين ومصعد لاحقًا', 'فيلا دورين ومصعد',
  'فيلا دورين وملاحق أرضية', 'فيلا دورين وملحق أرضي', 'فيلا دورين وملحق خارجي', 'فيلا دورين وملحق علوي',
  'مسبح إن أمكن', 'بدون مشب', 'لا نريد سينما', 'بيت قرب النادي', 'خمسة عشر فصلا', 'مكتبة فيها 3 مكتبات',
  'صالة طعام ومطبخ خارجي ومطبخ', 'مسجد ومصلى للنساء',
  // What an area leaves out is no room; a place nearby is none either (2026-12-10).
  'فيلا دورين، مسطحات البناء 380 م² قبل خصم الجدران والدرج والمصعد والمناور',
  'الأرض قريبة من النادي الرياضي، فيلا 5 غرف',
  'بعد خصم المناور والمصاعد', 'قبل خصم الجدران، ونبي منور في الوسط', 'المساحة بعد خصم الجدران وفيها منور ومصعد',
  'المساحة لا تشمل 3 مكاتب، ومبنى إداري 14 مكتبًا', 'المساحة بعد خصم الجدران غرفة نوم 4×5 ومطبخ 3×4',
  'الملحق يتكون من جيم وسينما', 'الأرض مقابل السينما وبجنب الجيم', 'المدخل قرب مظلة السيارات',
  readFileSync(ROOT + 'tests/remediation/fixtures/brief_reader/owner_brief.txt', 'utf8'),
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
});

check('a ground or outside annex is no storey; an upper annex is one', () => {
  briefs.forEach((b, i) => assert.equal(statesExtraLevel(b), py.extra[i], b.slice(0, 60)));
  assert.equal(statesExtraLevel('فيلا دورين وملاحق أرضية'), false);
  assert.equal(statesExtraLevel('فيلا دورين وملحق علوي'), true);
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
