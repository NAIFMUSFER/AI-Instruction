// Plan B7: the building type's rules (acs_type_review, the review's scope "type_rules")
// are named on the page in plain Arabic. Every code the review shows (acs_type_review.json
// "blocking" and "advisory") has a title in ui/review-words.mjs, which plot-rules.mjs adds to
// the workspace's issue names; a shadow code is never shown and has none. The review side is
// test_type_review.py.
import assert from 'node:assert/strict';
import {TYPE_ISSUE_NAMES, TYPE_SCOPE_NAMES, findingsLine, gateLine} from '../../public/app/ui/review-words.mjs';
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

// Readiness FB-01, review S4: the approval line of a draft the interim gate holds. It stands
// alone only when the escape findings are every blocking finding; any other is counted after
// it, and a default-roof finding keeps its one-press fix. The gate's words are the review's.
{
  const gate = {label_ar: spec.interim_gate.label_ar, line_ar: spec.interim_gate.line_ar, codes: ['EXIT_COUNT']};
  const escape = {code: 'EXIT_COUNT', acceptance_gate: true, message: 'غير قابل للاعتماد: …'};
  const overlap = {code: 'ROOM_OVERLAP', message: 'تتداخل غرفتان.'};
  const roofNote = {code: 'ROOF_PARAPET_MISSING', message: 'السطح الافتراضي بلا دروة.'};
  const roof = issue => issue.code.startsWith('ROOF_');
  const alone = gateLine(gate, [escape], roof);
  assert.deepEqual(alone, {text: 'غير قابل للاعتماد: ' + spec.interim_gate.line_ar});
  assert.equal(gateLine(null, [escape], roof), null);
  assert.equal(gateLine({}, [overlap], roof), null, 'no gate, no gate line');
  const more = gateLine(gate, [escape, overlap], roof);
  assert.equal(more.text, alone.text + ' ويمنع الاعتماد أيضًا غير ملاحظة الهروب: ملاحظة واحدة في «ملاحظات المراجعة».');
  assert.equal(more.fix, undefined, 'no roof finding, no roof fix');
  const withRoof = gateLine(gate, [escape, roofNote, overlap], roof);
  assert.ok(withRoof.text.endsWith('غير ملاحظة الهروب: ملاحظتان في «ملاحظات المراجعة».'), withRoof.text);
  assert.equal(withRoof.fix, 'roof', 'the roof keeps its one-press fix');
  const many = n => gateLine(gate, [escape, ...Array.from({length: n}, () => overlap)], roof).text;
  assert.ok(many(3).endsWith(': 3 ملاحظات في «ملاحظات المراجعة».'));
  assert.ok(many(12).endsWith(': 12 ملاحظة في «ملاحظات المراجعة».'));
  assert.equal(gateLine(gate, [escape, {...escape, code: 'EXIT_SEPARATION'}], roof).text, alone.text,
    'two escape findings: the gate line alone');
  console.log('PASS: the gate line stands alone only when the escape findings are all that block, and keeps the roof fix');
}
{
  // The workspace's approval line (connected-workspace approvalBlocker) is findingsLine over
  // every blocking finding: the gate line first, never in place of the others or the roof fix.
  const gate = {label_ar: spec.interim_gate.label_ar, line_ar: spec.interim_gate.line_ar, codes: ['EXIT_COUNT']};
  const escape = {code: 'EXIT_COUNT', acceptance_gate: true};
  const overlap = {code: 'ROOM_OVERLAP'}, narrow = {code: 'ROOM_TOO_NARROW'}, roofNote = {code: 'ROOF_PARAPET_MISSING'};
  const roof = issue => issue.code.startsWith('ROOF_');
  const names = {ROOM_TOO_NARROW: 'غرفة أضيق من الحد العملي'};
  assert.deepEqual(findingsLine(gate, [escape], roof, names), gateLine(gate, [escape], roof));
  assert.deepEqual(findingsLine(gate, [escape, roofNote, overlap], roof, names), gateLine(gate, [escape, roofNote, overlap], roof));
  assert.equal(findingsLine(gate, [escape, roofNote], roof, names).fix, 'roof', 'the roof fix is not hidden by the gate');
  assert.deepEqual(findingsLine(null, [roofNote], roof, names),
    {text: 'يمنع الاعتماد: ملاحظات على السطح الافتراضي فقط. أزل السطح الافتراضي ثم اعتمد النسخة.', fix: 'roof'});
  assert.deepEqual(findingsLine(null, [narrow, roofNote], roof, names),
    {text: 'يمنع الاعتماد: ملاحظة واحدة — غرفة أضيق من الحد العملي. راجعها في «ملاحظات المراجعة».'});
  assert.equal(findingsLine(null, [overlap], roof, names).text,
    'يمنع الاعتماد: ملاحظة واحدة — ملاحظة تحتاج المراجعة. راجعها في «ملاحظات المراجعة».');
  assert.equal(findingsLine(null, [overlap, narrow, overlap], roof, names).text,
    'يمنع الاعتماد: 3 ملاحظات في «ملاحظات المراجعة». عالجها ثم اعتمد المخطط.');
  assert.equal(findingsLine(null, [], roof, names), null, 'nothing blocks: the scopes say the rest');
  console.log('PASS: the approval line says the gate with every other blocking finding, and the rest as before');
}
