// Plan B7: the building type's rules (acs_type_review, the review's scope "type_rules")
// are named on the page in plain Arabic. Every code the review shows (acs_type_review.json
// "blocking" and "advisory") has a title in ui/review-words.mjs, which plot-rules.mjs adds to
// the workspace's issue names; a shadow code is never shown and has none. The review side is
// test_type_review.py.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {SPATIAL_ISSUE_NAMES, TYPE_ISSUE_NAMES, TYPE_SCOPE_NAMES, WAREHOUSE_ISSUE_NAMES, findingsLine} from '../../public/app/ui/review-words.mjs';
import {APARTMENT_ISSUE_NAMES, VILLA_ISSUE_NAMES} from '../../public/app/core/residential-program.mjs';
import {PLOT_ISSUE_NAMES} from '../../public/app/core/plot-rules.mjs';
import spec from '../../acs_type_review.json' with {type: 'json'};

const shown = [...spec.blocking, ...spec.advisory].sort();
const plain = text => /[؀-ۿ]/.test(text) && !/[A-Za-z0-9٠-٩۰-۹_]/.test(text);

assert.deepEqual(Object.keys(TYPE_ISSUE_NAMES).sort(), shown, 'one title for each code the review shows, no other');
for (const code of Object.keys(spec.shadow_reasons)) assert.equal(TYPE_ISSUE_NAMES[code], undefined, code + ' is never shown');
for (const [code, name] of Object.entries(TYPE_ISSUE_NAMES)) assert.ok(plain(name), code + ': ' + name);
assert.equal(new Set(Object.values(TYPE_ISSUE_NAMES)).size, shown.length, 'no two codes share a title');
console.log('PASS: ' + shown.length + ' type rules named in plain Arabic, none for a shadow code');

assert.deepEqual(TYPE_SCOPE_NAMES, {type_rules: 'قواعد نوع المبنى'});
console.log('PASS: the scope reads «قواعد نوع المبنى»');

// 26 Dec 2026: a warehouse's notes had no title and read «ملاحظة تحتاج المراجعة».
{
  const said = new Set(fs.readFileSync(new URL('../../warehouse_planning.py', import.meta.url), 'utf8').match(/WAREHOUSE_[A-Z_]+/g));
  const titles = Object.entries(WAREHOUSE_ISSUE_NAMES);
  for (const [code, name] of titles) { assert.ok(said.has(code), code + ' is no note of the review'); assert.ok(plain(name), code + ': ' + name); }
  assert.equal(new Set(titles.map(([, name]) => name)).size, titles.length, 'no two notes share a title');
  console.log('PASS: ' + titles.length + ' warehouse notes named in plain Arabic, each its own');
}

// The findings about rooms, doors, furniture and outdoor places: one title for each code the review writes.
{
  const read = name => fs.readFileSync(new URL('../../' + name, import.meta.url), 'utf8');
  const review = read('acs_spatial_review.py');
  const said = [review, read('acs_pool_view.py'), read('acs_service_privacy.py'), read('acs_private_terrace.py')].join('\n')
    .matchAll(/code="([A-Z_]+)"|^(?:LANE_OVERLAP|SWING) = "([A-Z_]+)"/gm);
  const codes = [...new Set([...said].map(m => m[1] || m[2]))].sort();
  assert.deepEqual(Object.keys(SPATIAL_ISSUE_NAMES).sort(), codes, 'one title for each code, no other');
  for (const [code, name] of Object.entries(SPATIAL_ISSUE_NAMES)) assert.ok(plain(name), code + ': ' + name);
  assert.equal(new Set(Object.values(SPATIAL_ISSUE_NAMES)).size, codes.length, 'no two share a title');
  console.log('PASS: ' + codes.length + ' findings about rooms, doors and outdoor places named in plain Arabic');
}

// The page merges these tables into one: a code in two of them would hide one of its titles.
{
  const seen = new Map();
  for (const [table, names] of Object.entries({APARTMENT_ISSUE_NAMES, VILLA_ISSUE_NAMES, PLOT_ISSUE_NAMES, TYPE_ISSUE_NAMES, WAREHOUSE_ISSUE_NAMES, SPATIAL_ISSUE_NAMES}))
    for (const code of Object.keys(names)) { assert.equal(seen.get(code), undefined, code + ' in ' + table + ' and ' + seen.get(code)); seen.set(code, table); }
  // One storey over the number he wrote can be what he meant: the title says no more than that.
  assert.equal(TYPE_ISSUE_NAMES.UNASKED_STOREY, 'دور زائد على ما كتبته');
  // «لا باب خارجي في الدور الأرضي» stood over a note about «التسوية»: the storey is the note's to name, by the
  // name it has in the plan. The healthcare layout's own rule is about the ground floor itself.
  const storey = /الدور (?:ال)?(?:أرضي|أول|ثاني|ثالث)/;
  const named = [APARTMENT_ISSUE_NAMES, VILLA_ISSUE_NAMES, PLOT_ISSUE_NAMES, TYPE_ISSUE_NAMES, WAREHOUSE_ISSUE_NAMES, SPATIAL_ISSUE_NAMES]
    .flatMap(names => Object.entries(names)).filter(([code, title]) => code !== 'HC_ENTRANCE_NOT_GROUND' && storey.test(title));
  assert.deepEqual(named, [], 'a title names no storey');
  console.log('PASS: ' + seen.size + ' codes, each in one table');
}

// Readiness FB-10: the exit rules block as any other finding. FB-01's interim gate and its
// line «غير قابل للاعتماد» are gone; an exit finding is named like any other, and a
// default-roof finding keeps its one-press fix.
{
  assert.equal(spec.interim_gate, undefined, 'no interim gate in the review spec');
  const escape = {code: 'EXIT_COUNT'};
  const overlap = {code: 'ROOM_OVERLAP'}, narrow = {code: 'ROOM_TOO_NARROW'}, roofNote = {code: 'ROOF_PARAPET_MISSING'};
  const roof = issue => issue.code.startsWith('ROOF_');
  const names = {ROOM_TOO_NARROW: 'غرفة أضيق من الحد العملي', ...TYPE_ISSUE_NAMES};
  assert.match(findingsLine([{code:'EGRESS_EXITS_SHORT'}], roof, names).text, /تعذّر التحقق من كفاية مخارج الدور/);
  assert.match(names.HOTEL_BATHROOM_SHARED, /خصوصية حمّام النزيل/);
  assert.deepEqual(findingsLine([escape], roof, names),
    {text: 'يمنع الاعتماد: ملاحظة واحدة — ' + TYPE_ISSUE_NAMES.EXIT_COUNT + '. راجعها في «ملاحظات المراجعة».'});
  assert.equal(findingsLine([escape, roofNote, overlap], roof, names).text,
    'يمنع الاعتماد: ملاحظتان في «ملاحظات المراجعة». عالجها ثم اعتمد المخطط.');
  assert.deepEqual(findingsLine([roofNote], roof, names),
    {text: 'يمنع الاعتماد: ملاحظات على السطح الافتراضي فقط. أزل السطح الافتراضي ثم اعتمد النسخة.', fix: 'roof'});
  assert.deepEqual(findingsLine([narrow, roofNote], roof, names),
    {text: 'يمنع الاعتماد: ملاحظة واحدة — غرفة أضيق من الحد العملي. راجعها في «ملاحظات المراجعة».'});
  assert.equal(findingsLine([overlap], roof, names).text,
    'يمنع الاعتماد: ملاحظة واحدة — ملاحظة تحتاج المراجعة. راجعها في «ملاحظات المراجعة».');
  assert.equal(findingsLine([overlap, narrow, overlap], roof, names).text,
    'يمنع الاعتماد: 3 ملاحظات في «ملاحظات المراجعة». عالجها ثم اعتمد المخطط.');
  assert.ok(findingsLine(Array.from({length: 12}, () => overlap), roof, names).text.startsWith('يمنع الاعتماد: 12 ملاحظة'));
  assert.equal(findingsLine([], roof, names), null, 'nothing blocks: the scopes say the rest');
  console.log('PASS: the approval line names an exit finding like any other, with no interim gate line');
}

// Arabic number agreement in the shared count helpers (plot-rules.mjs): 1, 2, 3, 10, 11, 100.
{
  const {flatsWords, floorsWords, stallsWords} = await import('../../public/app/core/plot-rules.mjs');
  const row = fn => [1, 2, 3, 10, 11, 100].map(fn);
  assert.deepEqual(row(flatsWords), ['شقة واحدة', 'شقتان', '3 شقق', '10 شقق', '11 شقة', '100 شقة']);
  assert.deepEqual(row(floorsWords), ['دور واحد', 'دوران', '3 أدوار', '10 أدوار', '11 دورًا', '100 دور']);
  assert.deepEqual(row(stallsWords), ['موقف واحد', 'موقفان', '3 مواقف', '10 مواقف', '11 موقفًا', '100 موقف']);
  console.log('PASS: flats, floors and stalls agree with their number');
}
