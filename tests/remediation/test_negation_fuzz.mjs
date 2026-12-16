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
// Round 6 (GM 2026-12-15, decisions 8, 9, 10, 14 and 15): the followers of decision 9 (a reason,
// cut off: «لأنه مكلف»؛ a word after «و» that is no item: «وسط البيت»؛ «مع» straight after the item
// and no item after it: «مع الدرج»؛ «بدون/من غير»: «بدون سور»؛ another item joined by «و/ولا/أو»؛
// «ومع/مع/ونبي/وبس نبي/لكن نبي» and an item, which is asked for), a heading line inside a list
// (decision 8: «المطلوب: مسبح»، «الدور الأرضي: مجلس ومسبح»), a room said with «ال» after the item
// (decision 14: «بدون القبو المجلس 6 × 5 م») and the edit path (decision 10: «احذف المسبح لأنه مكلف»
// takes it away; «لا تحط المسبح ورا المجلس» leaves a note, never nothing).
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
  ' على الشارع', ' إطلاقًا', ' بتاتًا', ' لكن نبي مكان له', ' بس نبي مكانه', ' عند المدخل',
  ' فوق الدور الأول', ' مثل بيت أخوي'];
// Round 6 (decision 9): a reason after the item is cut off and never qualifies it: ruled out.
const REASON = [' لأن الأرض صغيرة', ' لأنه مكلف', ' لان الميزانية محدودة', ' عشان الصيانة', ' علشان الأطفال',
  ' بسبب التكلفة', ' كون الأرض صغيرة', ' حيث الأرض صغيرة', ' نهائيًا لأن الأرض صغيرة'];
// Round 6 (decision 9): a word after «و» that is no item, «مع» straight after the item, «بدون/من غير»
// and a negation of no item make it asked about.
const QUALIFIER = [' وسط البيت', ' ورا المجلس', ' واسع', ' واجهة البيت', ' مع الدرج', ' مع سور', ' بدون سور',
  ' من غير تظليل', ' بدون حمام', ' لا يطل على الشارع'];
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

// Round 6 (decision 9): another item joined after it by «و/ولا/أو»: the first stays ruled out and the
// second is ruled out or asked about, never asked for.
const JOINED = [y => ' و' + y, y => ' ولا ' + y, y => ' أو ' + y];
// Round 6 (decision 9): «ومع/مع/ونبي/وبس نبي/لكن نبي/ولكن نبي» and an item end the negation: the
// first is ruled out and the next is asked for.
const ENDS = [y => ' ومع ' + y, y => ' مع ' + y, y => ' ونبي ' + y, y => ' وبس نبي ' + y, y => ' لكن نبي ' + y,
  y => ' ولكن نبي ' + y];
// Round 6 (decision 8): a line that holds «:» with words after it, or that starts with a word of
// wanting or a storey, ends the list above it: its items are not ruled out.
const HEADINGS = [
  ['lines: المطلوب:', (x, o) => 'ما نبي:\n' + o + '\nالمطلوب: ' + x],
  ['lines: مطلوب:', (x, o) => 'ما نبي:\n' + o + '\nمطلوب: ' + x],
  ['lines: الدور الأرضي:', (x, o) => 'بدون:\n' + o + '\nالدور الأرضي: مجلس و' + x],
  ['lines: الأرضي:', (x, o) => 'بدون:\n' + o + '\nالأرضي: مجلس و' + x],
  ['lines: الطابق الأول:', (x, o) => 'ما نبي:\n' + o + '\nالطابق الأول: ' + x],
  ['lines: الدور الأرضي فيه', (x, o) => 'ما نبي:\n' + o + '\nالدور الأرضي فيه مجلس و' + x],
  ['lines: نبي', (x, o) => 'ما نبي:\n' + o + '\nنبي ' + x],
  ['lines: أبي', (x, o) => 'ما نبي:\n' + o + '\nأبي ' + x],
  ['lines: نريد', (x, o) => 'بدون:\n' + o + '\nنريد ' + x],
  ['lines: نبغى', (x, o) => 'بدون:\n' + o + '\nنبغى ' + x],
  ['bullets: المطلوب:', (x, o) => 'ما نبي:\n- ' + o + '\n- المطلوب: ' + x],
  ['inline: المطلوب:', (x, o) => 'بدون: ' + o + '، المطلوب: ' + x],
];

const ruledBriefs = [], askedBriefs = [], joinedBriefs = [], endBriefs = [], headingBriefs = [], roomBriefs = [];
const EXPECT = {closed: 'ruled', reason: 'ruled', other: 'unclear', qualifier: 'unclear'};
for (const item of ITEMS) {
  const other = item[0] === 'pool' ? 'مصعد' : 'مسبح', otherKey = item[0] === 'pool' ? 'elevator' : 'pool';
  // the item joined after it, or asked for after it: neither this one nor the list's other one
  const [nextKey, next] = item[0] === 'fire_pit' ? ['outdoor_kitchen', 'مطبخ خارجي'] : ['fire_pit', 'مشب'];
  for (const [form, make] of FORMS) {
    const inList = form.startsWith('list') ? otherKey : null;
    for (const [kind, tails] of [['closed', CLOSED], ['reason', REASON], ['other', OTHER], ['qualifier', QUALIFIER]])
      for (const tail of tails)
        ruledBriefs.push({key: item[0], form, kind, tail, other: inList, brief: P + make(item, tail, other)});
    for (const join of JOINED)
      joinedBriefs.push({key: item[0], form, nextKey, other: inList, brief: P + make(item, join(next), other)});
    for (const end of ENDS)
      endBriefs.push({key: item[0], form, nextKey, other: inList, brief: P + make(item, end(next), other)});
  }
  for (const [form, make] of ASKED) askedBriefs.push({key: item[0], form, otherKey, brief: P + make(item[1], other)});
  for (const [form, make] of HEADINGS) headingBriefs.push({key: item[0], form, otherKey, brief: P + make(item[1], other)});
  // decision 14: a room said with «ال» right after the item said with «ال» ends its words
  for (const [neg, room, size] of [['بدون ', 'المجلس', '6 × 5'], ['ما نبي ', 'المطبخ', '5 × 4']])
    roomBriefs.push({key: item[0], form: 'room after ' + neg.trim(), room: room + ' ' + size,
      brief: P + neg + item[2] + ' ' + room + ' ' + size + ' م'});
}
// The edit path (decision 10): a version of «فيلا دورين، مع X» edited by a request that takes X away
// with a reason (the reason is cut off: X is taken away) or says words of its own about it (asked
// about: a note in the version's review, never nothing); and «فيلا» edited by a storey ruled out.
const editCases = [];
for (const [key, x, d] of ITEMS) {
  for (const text of ['احذف ' + d + ' لأنه مكلف', 'شيل ' + d + ' عشان الصيانة', 'ما نبي ' + d + ' لأن الميزانية محدودة'])
    editCases.push({key, kind: 'taken away', word: d, brief: P + 'مع ' + x, text});
  for (const text of ['لا تحط ' + d + ' ورا المجلس', 'ما نبي ' + d + ' وسط البيت', 'لا تسوي ' + d + ' بدون سور'])
    editCases.push({key, kind: 'asked about', word: d, brief: P + 'مع ' + x, text});
}
for (const text of ['ما نبي دور ثالث لأن الأرض صغيرة', 'ما نبي دور ثالث عشان الميزانية'])
  editCases.push({key: 'level', kind: 'capped', brief: 'فيلا', text});
for (const [text, word] of [['ما نبي دور ثالث كبير', 'دور ثالث'], ['ما نبي الدور الثالث وسط البيت', 'الدور الثالث']])
  editCases.push({key: 'level', kind: 'storey asked about', word, brief: 'فيلا', text});
const all = [...ruledBriefs, ...askedBriefs, ...joinedBriefs, ...endBriefs, ...headingBriefs, ...roomBriefs];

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
                "sizes": [r.get("evidence") for r in rows if r["metric"] == "stated_room_size_m"],
                "mentions": [list(m) for m in BC.ruled_mentions(low)],
                "unclear": [list(i) for i in BC.unclear_items(b)],
                "unclear_keys": sorted(BC.unclear_keys(b)),
                "questions": [BC.unclear_question(i) for i in BC.unclear_items(b)]})
edits = []
for brief, text in json.loads(sys.argv[2]):
    brief2, rows2, changes = BC.follow_chat_request({}, {}, brief, BC.extract(brief), text)
    edits.append({"absent": sorted(r["key"] for r in rows2 if r.get("metric") == BC.ABSENT_METRIC and r.get("expected") == 0),
                  "cap": [r.get("expected") for r in rows2 if r.get("metric") == BC.LEVEL_MAX_METRIC],
                  "notes": getattr(BC, "edit_notes", lambda b: [])(brief2)})
print(json.dumps({"out": out, "edits": edits, "unclear_keys": sorted(BC.UNCLEAR_KEYS),
                  "with": {k: sorted(r["key"] for r in BC.extract("${P}مع " + w) if r["metric"] == "stated_space_present")
                           for k, w in json.loads(sys.argv[1])}}, ensure_ascii=False))`;
const run = spawnSync('python3', ['-c', script, JSON.stringify(ITEMS.map(([k, x]) => [k, x])),
  JSON.stringify(editCases.map(c => [c.brief, c.text]))],
  {input: JSON.stringify(all.map(c => c.brief)), encoding: 'utf8', env: {...process.env, ACS_ENV: 'test'},
    maxBuffer: 256 * 1024 * 1024});
assert.equal(run.status, 0, run.stderr);
const py = JSON.parse(run.stdout);
all.forEach((c, i) => { c.py = py.out[i]; });
editCases.forEach((c, i) => { c.py = py.edits[i]; });

let passed = 0;
function check(name, fn) { fn(); passed += 1; console.log('PASS ' + name); }
const label = c => c.form + ' «' + c.brief.slice(P.length) + '»';
const strip = r => Object.fromEntries(Object.entries(r).filter(([k]) => k !== 'id'));

check('the generator crosses every form, item and closing word', () => {
  assert.deepEqual(ITEMS.map(i => i[0]).sort(), py.unclear_keys);
  assert.equal(ruledBriefs.length, ITEMS.length * FORMS.length * (CLOSED.length + REASON.length + OTHER.length + QUALIFIER.length));
  assert.ok(ruledBriefs.length > 7000, String(ruledBriefs.length));
  assert.equal(joinedBriefs.length + endBriefs.length, ITEMS.length * FORMS.length * (JOINED.length + ENDS.length));
  assert.equal(headingBriefs.length, ITEMS.length * HEADINGS.length);
  assert.equal(editCases.length, ITEMS.length * 6 + 4);
});

check('a negated item is ruled out or asked about, never asked for and never dropped', () => {
  for (const c of ruledBriefs) {
    const ruled = c.py.absent.includes(c.key), asked = c.py.unclear_keys.includes(c.key);
    assert.ok(ruled !== asked, label(c) + ': exactly one of ruled out and asked about');
    assert.ok(!c.py.present.includes(c.key), label(c) + ': never asked for');
    assert.equal(ruled, EXPECT[c.kind] === 'ruled', label(c) + (ruled ? ': words of his own ask about it' : ': closed words or a reason rule it out'));
    if (c.other) assert.ok(c.py.absent.includes(c.other), label(c) + ': the item before it in the list stays ruled out');
    assert.equal(c.py.extra, false, label(c) + ': no storey is added');
  }
});

check('an item joined after a ruled-out one leaves it ruled out, and is never asked for itself', () => {
  for (const c of joinedBriefs) {
    assert.ok(c.py.absent.includes(c.key) && !c.py.unclear_keys.includes(c.key), label(c) + ': the first stays ruled out');
    assert.ok(!c.py.present.includes(c.nextKey), label(c) + ': the joined item is not asked for');
    assert.ok(c.py.absent.includes(c.nextKey) || c.py.unclear_keys.includes(c.nextKey), label(c) + ': the joined item is not dropped');
    if (c.other) assert.ok(c.py.absent.includes(c.other), label(c) + ': the list stays ruled out');
  }
});

check('«ومع/مع/ونبي/وبس نبي/لكن نبي» and an item end the negation: the next item is asked for', () => {
  for (const c of endBriefs) {
    assert.ok(c.py.absent.includes(c.key) && !c.py.unclear_keys.includes(c.key), label(c) + ': the first stays ruled out');
    assert.ok(!c.py.absent.includes(c.nextKey) && !c.py.unclear_keys.includes(c.nextKey), label(c) + ': the next is not ruled out');
    assert.ok(c.py.present.includes(c.nextKey), label(c) + ': the next is asked for');
    if (c.other) assert.ok(c.py.absent.includes(c.other), label(c) + ': the list stays ruled out');
  }
});

check('a heading line ends the list above it (decision 8)', () => {
  for (const c of headingBriefs) {
    assert.ok(!c.py.absent.includes(c.key) && !c.py.unclear_keys.includes(c.key), label(c) + ': the item under the heading is not ruled out');
    if (py.with[c.key].includes(c.key)) assert.ok(c.py.present.includes(c.key), label(c) + ': it is asked for');
    assert.ok(c.py.absent.includes(c.otherKey), label(c) + ': the list item stays ruled out');
  }
});

check('a room said with «ال» right after the item ends its words, and its size is read (decision 14)', () => {
  for (const c of roomBriefs) {
    assert.ok(c.py.absent.includes(c.key) && !c.py.unclear_keys.includes(c.key), label(c) + ': ruled out');
    assert.ok(c.py.sizes.some(e => e.includes(c.room)), label(c) + ': the room size is read: ' + JSON.stringify(c.py.sizes));
  }
});

check('an edit takes an item away with its reason cut off, and an unclear one leaves a note (decision 10)', () => {
  for (const c of editCases) {
    const said = c.brief + ' + «' + c.text + '»';
    if (c.kind === 'taken away') {
      assert.ok(c.py.absent.includes(c.key), said + ': taken away');
      assert.deepEqual(c.py.notes, [], said);
    } else if (c.kind === 'asked about') {
      assert.ok(!c.py.absent.includes(c.key), said + ': not taken away');
      assert.ok(c.py.notes.some(n => n.includes(c.word) && n.includes('تعديلك')), said + ': a note names it: ' + JSON.stringify(c.py.notes));
    } else if (c.kind === 'capped') {
      assert.deepEqual(c.py.cap, [3], said + ': capped at 3');
    } else {
      assert.deepEqual(c.py.cap, [], said + ': no cap');
      assert.ok(c.py.notes.some(n => n.includes(c.word) && n.includes('تعديلك')), said + ': a note names it: ' + JSON.stringify(c.py.notes));
    }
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

console.log(`NEGATION FUZZ: ${passed} passed, 0 failed (${all.length} briefs, ${editCases.length} edits)`);
