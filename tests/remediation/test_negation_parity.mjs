// What the owner rules out reads the same on the page as on the server (FB-04). Every phrase
// of tests/remediation/fixtures/brief_check/negation_phrases.json (the 62 Saudi spellings of
// readiness study A22, the A15 negation and scope cases, the positive forms and the D1-80
// scope cases) is read by brief-program.mjs (statedRooms, roomSizes, statesExtraLevel,
// namesBasement, ruledMentions, ruledOutWords) and by acs_brief_check.py (extract, every_path,
// extra_level, ruled_mentions, ruled_out): the rows are the same, field for field, and both are
// what the product should read (the fixture's expectations; test_negation_requirements.py holds
// the server to them too). plot-rules.mjs basementRuledOut is acs_plot_rules.basement_ruled_out.
// FB-04 round 2 (GM decisions of 15 Dec): the emphatic, exclusive, exception, predicate and
// existential words are one set (ONLY_ASKED, EXCEPT, BE_NOT, BE_THERE; round 5: TAIL_OK, TAIL_NEW,
// LIST_POSITIVE; round 6: REASON, ROOM_NEXT, ROOM_WORD),
// a mention left unclear («بدون قبو ومسبح») is so on both, the storeys a storey ruled out by its
// order caps are read alike (levelCap, stated_level_max), and what the page asks before generation
// (unclearItems, unclearQuestion) is what the review notes (unclear_items, unclear_question).
// FB-04 round 3 (GM decisions of 15 Dec): «بدون دور ثالث» keeps three storeys, named and said as
// ACS's reading (levelMaxShown = level_max_shown), a storey count typed above it is asked before
// any paid call, a storey left unclear is not counted, and a floor list beside a negation in
// another clause («فيلا أرضي وأول، بدون مسبح») is the same count on both readers.
// FB-04 round 5 (GM decisions, «FB-04 round 5»): a list after «بدون:» ends at the first item with a
// positive marker (LIST_POSITIVE), words after a ruled-out item in its clause ask about it unless they
// are all of the closed list (TAIL_OK), a room on a storey is no cap, the unclear question says
// «بما كتبته عنه» for an item with words of its own (how), and the form reader drops invisible marks.
// No DOM, provider or npm dependency: CI job 2 runs it with no node_modules, so it imports no
// module that loads three.js (local-apartment.mjs: test_local_apartment.mjs holds the guest
// draft's round 4 questions).
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {statedRooms, roomSizes, statesExtraLevel, namesBasement, ruledMentions, ruledOutWords, NEGATION, NOT_NEEDED,
  IN_CLAUSE, ABSENT_METRIC, ABSENT_SHOWN, ONLY_ASKED, EXCEPT, BE_NOT, BE_THERE, TAIL_OK, TAIL_NEW, LIST_POSITIVE, LEVEL_MAX_METRIC,
  levelCap, unclearItems, unclearQuestion, qualifiedItems, REASON, ROOM_NEXT, ROOM_WORD, analyzeBrief, levelMaxShown, levelMaxKept, briefLevelCap, buildBriefProgram,
  buildStatedProgram} from '../../public/app/core/brief-program.mjs';
import {basementRuledOut} from '../../public/app/core/plot-rules.mjs';
import {roomWords} from '../../public/app/generated/requirement-metrics.mjs';

const ROOT = new URL('../../', import.meta.url).pathname;
const {cases} = JSON.parse(readFileSync(ROOT + 'tests/remediation/fixtures/brief_check/negation_phrases.json', 'utf8'));
const briefs = cases.map(c => c.brief);

const script = `
import json, sys
sys.path.insert(0, ${JSON.stringify(ROOT)})
import acs_brief_check as BC
import acs_plot_rules as P
briefs, QUALIFIED = json.loads(sys.stdin.read())
keys = [s[0] for s in BC.ABSENT_SPECS]
strip = lambda r: {k: v for k, v in r.items() if k != "id"}
out = {"rows": [[strip(r) for r in BC.extract(b) if BC.every_path(r)] for b in briefs],
       "sizes": [[[r["evidence"], r["sides"], r["shown"]] for r in BC.extract(b) if r["metric"] == "stated_room_size_m"]
                 for b in briefs],
       "extra": [BC.extra_level(BC.plain(b)) for b in briefs],
       "low": [BC.plain(b) for b in briefs],
       "mentions": [[list(m) for m in BC.ruled_mentions(BC.plain(b))] for b in briefs],
       "caps": [{k: [list(x) for x in v] for k, v in BC.level_cap(BC.plain(b)).items()} for b in briefs],
       "unclear": [[list(i) for i in BC.unclear_items(b)] for b in briefs],
       "qualified": [[list(i) for i in BC.qualified_items(b)] for b in briefs + QUALIFIED],
       "questions": [[BC.unclear_question(i) for i in BC.unclear_items(b)] for b in briefs],
       "ruled": [{k: BC.ruled_out(b, k) for k in keys} for b in briefs],
       "parking": [P.basement_ruled_out(b) for b in briefs],
       "keys": keys,
       "words": [BC.NEGATION, BC.NOT_NEEDED, BC.IN_CLAUSE, BC.ABSENT_METRIC, BC.ABSENT_SHOWN],
       "words2": [BC.ONLY_ASKED, BC.EXCEPT, BC.BE_NOT, BC.BE_THERE, BC.TAIL_OK, BC.TAIL_NEW, BC.LIST_POSITIVE, BC.LEVEL_MAX_METRIC],
       "words3": [BC.REASON, BC._ROOM_NEXT.pattern[:-3], BC._ROOM_WORD.pattern],
       "levels": [[r["expected"] for r in BC.extract(b) if r["metric"] == "level_count"] for b in briefs],
       "shown": [[BC.level_max_kept(n), BC.level_max_shown(n, " بدون  دور ثالث "), BC.level_max_shown(n)] for n in range(1, 12)]}
print(json.dumps(out, ensure_ascii=False))`;
// Round 6 (decision 13): an item asked for in one place and qualified unclearly in another.
const QUALIFIED = ['فيلا دورين مع مسبح، لا يطل المسبح على الشارع', 'فيلا دورين مع مصعد، ما نبي المصعد وسط الصالة',
  'فيلا دورين، نبي مسبح\nلا تحط المسبح ورا المجلس'];
const run = spawnSync('python3', ['-c', script], {input: JSON.stringify([briefs, QUALIFIED]), encoding: 'utf8',
  env: {...process.env, ACS_ENV: 'test'}, maxBuffer: 64 * 1024 * 1024});
assert.equal(run.status, 0, run.stderr);
const py = JSON.parse(run.stdout);

let passed = 0;
function check(name, fn) { fn(); passed += 1; console.log('PASS ' + name); }
const strip = r => Object.fromEntries(Object.entries(r).filter(([k]) => k !== 'id'));
const label = c => c.id + ' «' + c.brief.slice(0, 50) + '»';
const PAGE_KEYS = new Set([...roomWords.rooms, ...roomWords.majlis, roomWords.lift_shaft].map(s => s.key));

check('one negation pattern: the page holds the same words as the server', () => {
  assert.deepEqual([NEGATION, NOT_NEEDED, IN_CLAUSE, ABSENT_METRIC, ABSENT_SHOWN], py.words);
  assert.equal(cases.filter(c => c.group.startsWith('A22')).length, 62);
  assert.deepEqual([ONLY_ASKED, EXCEPT, BE_NOT, BE_THERE, TAIL_OK, TAIL_NEW, LIST_POSITIVE, LEVEL_MAX_METRIC], py.words2);
  assert.deepEqual([REASON, ROOM_NEXT, ROOM_WORD], py.words3);
  assert.equal(cases.filter(c => c.group.startsWith('R2 ')).length, 104);
  assert.equal(cases.filter(c => c.group.startsWith('R3 ')).length, 14);
  assert.equal(cases.filter(c => c.group.startsWith('R4 ')).length, 38);
  assert.equal(cases.filter(c => c.group.startsWith('R5 ')).length, 31);
  assert.equal(cases.filter(c => c.group.startsWith('R6 ')).length, 31);
});

check('every phrase gives the same rows on the page as on the server', () => {
  cases.forEach((c, i) => assert.deepEqual(statedRooms(c.brief).map(strip), py.rows[i], label(c)));
});

check('the page reads each phrase as the owner meant it', () => {
  for (const c of cases) {
    const rows = statedRooms(c.brief);
    const absent = rows.filter(r => r.metric === ABSENT_METRIC);
    const present = new Set(rows.filter(r => r.metric === 'stated_space_present').map(r => r.key));
    assert.deepEqual(absent.map(r => r.key).sort(), c.absent, label(c));
    // The page lists the everyday rooms and a lift shaft (every_path); a pool or a lift asked
    // for is the server's row (test_negation_requirements.py), as before.
    for (const key of c.present) if (PAGE_KEYS.has(key)) assert.ok(present.has(key), label(c) + ' asks for ' + key);
    for (const key of c.absent) assert.ok(!present.has(key), label(c) + ' does not ask for ' + key);
    for (const r of absent) {
      assert.ok(c.brief.includes(r.evidence), label(c));
      assert.deepEqual([r.expected, r.shown, r.source], [0, ABSENT_SHOWN, 'requested'], label(c));
    }
    if ('extra_level' in c) assert.equal(statesExtraLevel(c.brief), c.extra_level, label(c));
    if ('asks_basement' in c) assert.equal(namesBasement(c.brief), c.asks_basement, label(c));
    for (const [family, w, d] of c.sizes || []) {
      assert.ok(roomSizes(c.brief).some(r => r.family === family && r.sides[0] === w && r.sides[1] === d), label(c));
    }
  }
});

check('sizes, extra storeys and the basement are read alike', () => {
  cases.forEach((c, i) => {
    assert.deepEqual(roomSizes(c.brief).map(r => [r.evidence, r.sides, r.shown]), py.sizes[i], label(c));
    assert.equal(statesExtraLevel(c.brief), py.extra[i], label(c));
    assert.equal(namesBasement(c.brief), py.mentions[i].some(([key, , , state]) => key === 'basement' && state !== 'ruled'),
      label(c));
  });
});

check('each mention is ruled out, asked for or left alone alike', () => {
  cases.forEach((c, i) => {
    const mine = ruledMentions(py.low[i]).map(m => [m.key, m.start, m.end, m.state, m.from, m.to]);
    assert.deepEqual(mine, py.mentions[i], label(c));
  });
});

check('the storeys a storey ruled out by its order caps are read alike, in his words', () => {
  cases.forEach((c, i) => {
    assert.deepEqual(levelCap(py.low[i]), py.caps[i], label(c));
    const cap = statedRooms(c.brief).filter(r => r.metric === LEVEL_MAX_METRIC).map(r => r.expected);
    assert.deepEqual(cap, 'level_max' in c ? [c.level_max] : [], label(c));
  });
});

check('round 3: the storeys kept are named and said as ACS reading his words, alike', () => {
  for (let n = 1; n <= 11; n += 1)
    assert.deepEqual([levelMaxKept(n), levelMaxShown(n, ' بدون  دور ثالث '), levelMaxShown(n)], py.shown[n - 1], String(n));
  assert.equal(levelMaxShown(3, 'بدون دور ثالث'), '3 أدوار على الأكثر (الأرضي والأول والثاني) — هكذا فهمنا «بدون دور ثالث»');
});

check('round 3: the floor count a phrase states is the same on the page as on the server', () => {
  // A22/A15 phrases said in one clause with the negation («فيلا دورين بدون قبو»): the server reads
  // the count, the page sets it aside for its form (KNOWN-ISSUES.md, FB-04 round 3).
  const KNOWN = new Set(['A15-N01', 'A15-NX08', 'A15-NX11']);
  cases.forEach((c, i) => {
    if (!('level_count' in c)) return;
    assert.deepEqual(py.levels[i], [c.level_count], label(c));
    const page = statesExtraLevel(c.brief) ? [] : analyzeBrief(c.brief).candidates.filter(x => x.metric === 'level_count').map(x => x.expected);
    if (!KNOWN.has(c.id)) assert.deepEqual(page, [c.level_count], label(c));
  });
  for (const brief of ['فيلا أرضي وأول بدون مسبح', 'فيلا أرضي، وأول، بدون قبو'])
    assert.deepEqual(analyzeBrief(brief).candidates.filter(x => x.metric === 'level_count'), [], brief);
});

check('round 5: the form reader drops invisible marks as the server does, and quotes the brief itself', () => {
  // Decision 7: «دو‌رين» (a zero-width non-joiner inside) reads «دورين», not «دو رين»; the span,
  // words and id of each candidate are the brief's own, marks included.
  const ZWNJ = String.fromCodePoint(0x200c), BOM = String.fromCodePoint(0xfeff);
  for (const brief of ['فيلا دو' + ZWNJ + 'رين، بدون قبو', 'فيلا 3 أد' + ZWNJ + 'وار' + BOM + '، بدون مسبح',
    BOM + 'ما' + ZWNJ + 'بي مسبح، فيلا دورين على أرض 20 × 3' + ZWNJ + '0 م']) {
    const found = analyzeBrief(brief).candidates;
    assert.ok(found.some(c => c.metric === 'level_count'), brief);
    for (const c of found) {
      assert.equal(Array.from(brief).slice(c.source_span.start, c.source_span.end).join(''), c.evidence, brief);
      assert.ok(!c.id.startsWith('text-') || c.id.startsWith('text-' + c.source_span.start + '-'), brief);
    }
  }
  assert.deepEqual(analyzeBrief('فيلا دو' + ZWNJ + 'رين').candidates.map(c => [c.metric, c.expected]), [['level_count', 2]]);
  assert.deepEqual(analyzeBrief('فيلا 20 × 3' + ZWNJ + '0 م').candidates.map(c => c.expected),
    analyzeBrief('فيلا 20 × 30 م').candidates.map(c => c.expected));
});

check('round 3: a storey count typed above the cap is asked before any paid call', () => {
  const brief = 'فيلا، بدون دور ثالث';
  assert.deepEqual(briefLevelCap(brief), {n: 3, words: 'بدون دور ثالث'});
  assert.equal(briefLevelCap('فيلا 3 أدوار، بدون دور ثالث'), null);
  const quick = levels => buildBriefProgram({brief, type: 'residential', width: 20, depth: 30, levels});
  assert.deepEqual(quick(3).requirements.filter(r => /level/.test(r.metric)).map(r => [r.metric, r.expected]),
    [['level_count', 3], [LEVEL_MAX_METRIC, 3]]);
  assert.throws(() => quick(4), {message: 'كتبتَ «بدون دور ثالث»، وفهمنا منه 3 أدوار على الأكثر (الأرضي والأول والثاني)، '
    + 'وفي حقل عدد الأدوار 4: كم عدد الأدوار المطلوب؟ صحّح الوصف أو الحقل قبل التوليد.'});
  assert.deepEqual(buildStatedProgram({brief, levels: '3'}).requirements.map(r => [r.metric, r.expected]), [['level_count', 3]]);
  assert.throws(() => buildStatedProgram({brief, levels: '4'}), /وفي حقل عدد الأدوار 4: كم عدد الأدوار المطلوب؟ صحّح الوصف أو الحقل قبل التصميم\./);
});

check('what is unclear is asked before generation in the words the review notes it in', () => {
  cases.forEach((c, i) => {
    const items = unclearItems(c.brief);
    assert.deepEqual(items.map(x => [x.id, x.quote, x.word, x.bare, x.feminine,
      x.others.map(o => [o.key, o.word, o.bare, o.feminine]), x.how]), py.unclear[i], label(c));
    assert.deepEqual(items.map(x => x.id), c.unclear || [], label(c));
    assert.deepEqual(items.map(unclearQuestion), py.questions[i], label(c));
    const asked = analyzeBrief(c.brief).questions;
    for (const q of py.questions[i]) assert.ok(asked.includes(q), label(c) + ' asks ' + q);
  });
  // Round 6 (decision 13): an item he asked for is never asked about again; what he says of it is noted.
  [...briefs, ...QUALIFIED].forEach((b, i) => assert.deepEqual(qualifiedItems(b).map(x => [x.id, x.quote, x.word, x.bare, x.feminine]),
    py.qualified[i], b.slice(0, 60)));
  for (const b of QUALIFIED) {
    assert.deepEqual(unclearItems(b), [], b);
    assert.equal(qualifiedItems(b).length, 1, b);
    assert.ok(!analyzeBrief(b).questions.some(q => q.includes('«مع ')), b);
  }
  // Ordinary rooms after «و» are not asked about; neither is a thing said clearly.
  for (const brief of ['فيلا دورين، بدون قبو ومطبخ مفتوح', 'فيلا دورين، بدون قبو وصالة', 'فيلا دورين، بدون مسبح'])
    assert.deepEqual(unclearItems(brief), [], brief);
});

check('the owner\'s own words are quoted alike, for the parking question too', () => {
  cases.forEach((c, i) => {
    for (const key of py.keys) assert.equal(ruledOutWords(c.brief, key), py.ruled[i][key], label(c) + ' ' + key);
    assert.equal(basementRuledOut(c.brief), py.parking[i], label(c));
  });
  assert.equal(ruledOutWords('فيلا دورين، مابي قبو', 'basement'), 'مابي قبو');
  assert.equal(ruledOutWords('فيلا دورين مع قبو', 'basement'), null);
});

check('D1-80: the negation ends at «و» and a new noun with a size', () => {
  const brief = 'فيلا دورين، بدون قبو ومجلس 6 × 5';
  assert.deepEqual(statedRooms(brief).filter(r => r.metric === ABSENT_METRIC).map(r => [r.key, r.evidence]),
    [['basement', 'بدون قبو']]);
  assert.deepEqual(roomSizes(brief).map(r => [r.family, r.sides]), [['majlis', [6, 5]]]);
});

console.log(`NEGATION PARITY: ${passed} passed, 0 failed`);
