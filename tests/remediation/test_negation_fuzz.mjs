// FB-04 round 5 (GM decision 0): a negated item is never silently dropped. Every negated mention
// of an item ends in exactly one of three states: ruled out; asked for, only with an explicit
// positive marker; or asked about. Generated briefs cross the forms of negation (the negation
// before the item and after it, and a list after «بدون:» or «ما نبي:»), every item that is asked
// about when unclear (acs_brief_check.UNCLEAR_KEYS), and the words that may follow it: none, the
// closed list of decision 2 (TAIL_OK: «على الإطلاق»، «حاليًا»، «في التصميم»…), and other words
// («قدام المجلس»، «خاص»، «لكن نبي مكان له»…). Each brief is read by acs_brief_check.py and by
// brief-program.mjs: the item is ruled out exactly when nothing or only closed words follow it,
// asked about otherwise, never asked for; a basement so said never adds a storey and keeps the
// stated count; and both readers agree, mention by mention and row by row.
// No DOM, provider or npm dependency.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {statedRooms, statesExtraLevel, ruledMentions, unclearItems, unclearQuestion, analyzeBrief, ABSENT_METRIC}
  from '../../public/app/core/brief-program.mjs';

const ROOT = new URL('../../', import.meta.url).pathname;
const P = 'فيلا دورين، ';
// [key, the item, the item with its article, its pronoun after «ما نبي»]
const ITEMS = [
  ['elevator', 'مصعد', 'المصعد', 'ه'], ['maid_room', 'غرفة خادمة', 'غرفة الخادمة', 'ها'],
  ['driver_room', 'غرفة سائق', 'غرفة السائق', 'ها'], ['pool', 'مسبح', 'المسبح', 'ه'], ['fire_pit', 'مشب', 'المشب', 'ه'],
  ['outdoor_kitchen', 'مطبخ خارجي', 'المطبخ الخارجي', 'ه'], ['gym', 'نادي رياضي', 'النادي الرياضي', 'ه'],
  ['cinema', 'سينما منزلية', 'السينما المنزلية', 'ها'], ['carport', 'مظلة سيارات', 'مظلة السيارات', 'ها'],
  ['basement', 'قبو', 'القبو', 'ه'], ['annex', 'ملحق', 'الملحق', 'ه'], ['mezzanine', 'ميزانين', 'الميزانين', 'ه'],
];
// Words after the item. Closed: decision 2's list and the whole building. Other: anything else
// in the clause, among them a want after «لكن» and synonyms the closed list does not hold.
const CLOSED = ['', ' على الإطلاق', ' على الاطلاق', ' نهائيًا', ' نهائيا', ' أصلًا', ' اصلا', ' ابدًا', ' أبدا', ' حاليًا',
  ' في الوقت الحالي', ' في هذه المرحلة', ' بالمرة', ' تمامًا', ' خالص', ' في التصميم', ' في المشروع', ' في البيت',
  ' في الفيلا', ' في المبنى', ' تحت الفيلا', ' تحت البيت', ' نهائيًا في التصميم', ' حاليًا لو سمحت'];
const OTHER = [' قدام المجلس', ' كبير', ' خاص', ' بين الأدوار', ' إلا صغير', ' بالواجهة', ' جنب المجلس',
  ' على الشارع', ' لأن الأرض صغيرة', ' إطلاقًا', ' بتاتًا', ' لكن نبي مكان له', ' بس نبي مكانه', ' عند المدخل',
  ' فوق الدور الأول', ' مثل بيت أخوي'];
// The negation forms, before the item and after it, and the list heads; ``other`` is another item
// ruled out beside it in a list.
const FORMS = [
  ['before: بدون', ([, x], t) => 'بدون ' + x + t],
  ['before: ما نبي', ([, x], t) => 'ما نبي ' + x + t],
  ['before: لا نريد', ([, x], t) => 'لا نريد ' + x + t],
  ['before: ممنوع', ([, x], t) => 'ممنوع ' + x + t],
  ['before: مو لازم', ([, x], t) => 'مو لازم ' + x + t],
  ['after: ما نبيه', ([, , d, h], t) => d + ' ما نبي' + h + t],
  ['after: مو لازم', ([, , d], t) => d + ' مو لازم' + t],
  ['after: ممنوع', ([, , d], t) => d + ' ممنوع' + t],
  ['list: بدون:', ([, x], t, other) => 'بدون: ' + other + '، ' + x + t],
  ['list: ما نبي: lines', ([, x], t, other) => 'ما نبي:\n' + other + '\n' + x + t],
  ['list: ما نبي: bullets', ([, x], t, other) => 'ما نبي:\n- ' + other + '\n- ' + x + t],
];
// Positive markers after a list head or a negation: the item after them is asked for.
const ASKED = [
  ['بدون: …، ومع X', (x, other) => 'بدون: ' + other + '، ومع ' + x],
  ['ما نبي: …، نبي X بداله', (x, other) => 'ما نبي: ' + other + '، نبي ' + x + ' بداله'],
  ['بدون:\\n…\\nX مطلوب', (x, other) => 'بدون:\n' + other + '\n' + x + ' مطلوب'],
  ['ما نبي …، لكن نبي X', (x, other) => 'ما نبي ' + other + '، لكن نبي ' + x],
];

const ruledBriefs = [], askedBriefs = [];
for (const item of ITEMS) {
  const other = item[0] === 'pool' ? 'مصعد' : 'مسبح', otherKey = item[0] === 'pool' ? 'elevator' : 'pool';
  for (const [form, make] of FORMS)
    for (const [kind, tails] of [['closed', CLOSED], ['other', OTHER]])
      for (const tail of tails)
        ruledBriefs.push({key: item[0], form, kind, tail, other: form.startsWith('list') ? otherKey : null,
          brief: P + make(item, tail, other)});
  for (const [form, make] of ASKED) askedBriefs.push({key: item[0], form, otherKey, brief: P + make(item[1], other)});
}
const all = [...ruledBriefs, ...askedBriefs];

const script = `
import json, sys
sys.path.insert(0, ${JSON.stringify(ROOT)})
import acs_brief_check as BC
briefs = json.loads(sys.stdin.read())
strip = lambda r: {k: v for k, v in r.items() if k != "id"}
out = []
for b in briefs:
    rows = BC.extract(b)
    low = BC.plain(b)
    out.append({"rows": [strip(r) for r in rows if BC.every_path(r)],
                "absent": sorted(r["key"] for r in rows if r["metric"] == BC.ABSENT_METRIC),
                "present": sorted(r["key"] for r in rows if r["metric"] == "stated_space_present"),
                "levels": [r["expected"] for r in rows if r["metric"] == "level_count"],
                "extra": BC.extra_level(low), "low": low,
                "mentions": [list(m) for m in BC.ruled_mentions(low)],
                "unclear": [list(i) for i in BC.unclear_items(b)],
                "unclear_keys": sorted(BC.unclear_keys(b)),
                "questions": [BC.unclear_question(i) for i in BC.unclear_items(b)]})
print(json.dumps({"out": out, "unclear_keys": sorted(BC.UNCLEAR_KEYS),
                  "with": {k: sorted(r["key"] for r in BC.extract("${P}مع " + w) if r["metric"] == "stated_space_present")
                           for k, w in json.loads(sys.argv[1])}}, ensure_ascii=False))`;
const run = spawnSync('python3', ['-c', script, JSON.stringify(ITEMS.map(([k, x]) => [k, x]))],
  {input: JSON.stringify(all.map(c => c.brief)), encoding: 'utf8', env: {...process.env, ACS_ENV: 'test'},
    maxBuffer: 256 * 1024 * 1024});
assert.equal(run.status, 0, run.stderr);
const py = JSON.parse(run.stdout);
all.forEach((c, i) => { c.py = py.out[i]; });

let passed = 0;
function check(name, fn) { fn(); passed += 1; console.log('PASS ' + name); }
const label = c => c.form + ' «' + c.brief.slice(P.length) + '»';
const strip = r => Object.fromEntries(Object.entries(r).filter(([k]) => k !== 'id'));

check('the generator crosses every form, item and closing word', () => {
  assert.deepEqual(ITEMS.map(i => i[0]).sort(), py.unclear_keys);
  assert.equal(ruledBriefs.length, ITEMS.length * FORMS.length * (CLOSED.length + OTHER.length));
  assert.ok(ruledBriefs.length > 5000, String(ruledBriefs.length));
});

check('a negated item is ruled out or asked about, never asked for and never dropped', () => {
  for (const c of ruledBriefs) {
    const ruled = c.py.absent.includes(c.key), asked = c.py.unclear_keys.includes(c.key);
    assert.ok(ruled !== asked, label(c) + ': exactly one of ruled out and asked about');
    assert.ok(!c.py.present.includes(c.key), label(c) + ': never asked for');
    assert.equal(ruled, c.kind === 'closed', label(c) + (ruled ? ': words of his own ask about it' : ': closed words rule it out'));
    if (c.other) assert.ok(c.py.absent.includes(c.other), label(c) + ': the item before it in the list stays ruled out');
    assert.equal(c.py.extra, false, label(c) + ': no storey is added');
  }
});

check('a negated basement never adds a storey and never drops the stated count', () => {
  for (const c of ruledBriefs.filter(c => c.key === 'basement')) {
    assert.equal(c.py.extra, false, label(c));
    assert.deepEqual(c.py.levels, [2], label(c));
    assert.equal(statesExtraLevel(c.brief), false, label(c));
    assert.deepEqual(analyzeBrief(c.brief).candidates.filter(x => x.metric === 'level_count').map(x => x.expected), [2], label(c));
  }
});

check('after a positive marker the item is asked for, not ruled out and not asked about', () => {
  for (const c of askedBriefs) {
    assert.ok(!c.py.absent.includes(c.key), label(c));
    assert.ok(!c.py.unclear_keys.includes(c.key), label(c));
    for (const key of py.with[c.key]) if (key === c.key) assert.ok(c.py.present.includes(c.key), label(c) + ' is asked for');
    assert.ok(c.py.absent.includes(c.otherKey), label(c) + ': what the list rules out stays ruled out');
  }
});

check('the page reads every generated brief as the server does', () => {
  for (const c of all) {
    const mine = ruledMentions(c.py.low).map(m => [m.key, m.start, m.end, m.state, m.from, m.to]);
    assert.deepEqual(mine, c.py.mentions, label(c));
    assert.deepEqual(statedRooms(c.brief).map(strip), c.py.rows, label(c));
    assert.equal(statesExtraLevel(c.brief), c.py.extra, label(c));
    const items = unclearItems(c.brief);
    assert.deepEqual(items.map(x => [x.id, x.quote, x.word, x.bare, x.feminine,
      x.others.map(o => [o.key, o.word, o.bare, o.feminine]), x.how]), c.py.unclear, label(c));
    assert.deepEqual(items.map(unclearQuestion), c.py.questions, label(c));
    const absent = statedRooms(c.brief).filter(r => r.metric === ABSENT_METRIC).map(r => r.key).sort();
    assert.deepEqual(absent, c.py.absent, label(c));
  }
});

console.log(`NEGATION FUZZ: ${passed} passed, 0 failed (${all.length} briefs)`);
