// Plan B7: the building type's rules (acs_type_review, the review's scope "type_rules")
// are named on the page in plain Arabic. Every code the review shows (acs_type_review.json
// "blocking" and "advisory") has a title in ui/review-words.mjs, which plot-rules.mjs adds to
// the workspace's issue names; a shadow code is never shown and has none. The review side is
// test_type_review.py.
import assert from 'node:assert/strict';
import {TYPE_ISSUE_NAMES, TYPE_SCOPE_NAMES, findingsLine} from '../../public/app/ui/review-words.mjs';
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
