// U8: in upload mode the plot section is hidden and the page says why.
// A plan read from the owner's file is transcribed as drawn; plot rules
// (setbacks, parking) are never applied to it (the engine refuses them too).
import assert from 'node:assert/strict';
import fs from 'node:fs';
const upload = fs.readFileSync(new URL('../../public/app/ui/plan-upload.mjs', import.meta.url), 'utf8');
const plot = fs.readFileSync(new URL('../../public/app/ui/plot-rules.mjs', import.meta.url), 'utf8');
const engine = fs.readFileSync(new URL('../../acs_workspace_service.py', import.meta.url), 'utf8');
assert.match(plot, /section\.hidden = value\('cwType'\) !== 'residential' \|\| value\('cwStartMode'\) === 'upload';/);
assert.match(plot, /'cwBrief','cwStartMode'\]\)/, 'switching start mode refreshes the plot section');
assert.match(upload, /id="cwPlotNote"[^>]*>في وضع رفع المخطط[^<]*أخفينا قسم الأرض والارتدادات والمواقف/);
assert.match(upload, /\$\('cwStartMode'\)\.dispatchEvent\(new Event\('change'\)\)/, 'a restored upload mode hides the plot section too');
assert.match(engine, /بيانات الأرض تُستخدم مع توليد مخطط من الوصف، لا مع قراءة ملف مخطط/);
// Owner journey 2026-11-30: the panel named «العرض × العمق أعلاه» while the designer-first page
// keeps those fields behind «التوليد السريع… (متقدم)». The words follow what the owner can see.
{
  const vm = await import('node:vm');
  const start = upload.indexOf('  function plotWords(){'), end = upload.indexOf('  function sync(){', start);
  assert.ok(start > 0 && end > start, 'plotWords is found');
  const option = {textContent: ''}, note = {textContent: ''};
  const classes = new Set();
  const ctx = vm.createContext({root: {classList: {contains: c => classes.has(c)}},
    $: id => id === 'cwPlotNote' ? note : {querySelector: () => option}});
  vm.runInContext(upload.slice(start, end) + ';globalThis.plotWords=plotWords;', ctx);
  ctx.plotWords();
  assert.match(note.textContent, /أخفينا قسم الأرض والارتدادات والمواقف/);
  assert.match(note.textContent, /الحقلان أعلاه/);
  assert.equal(option.textContent, 'حدود الرسم هي حدود الأرض (العرض × العمق أعلاه)');
  classes.add('cw-designer-first');
  ctx.plotWords();
  assert.doesNotMatch(note.textContent + option.textContent, /أعلاه|يبقيان/, 'no field the owner cannot see is named');
  assert.match(note.textContent, /اكتبهما في وصفك/);
  assert.equal(option.textContent, 'حدود الرسم هي حدود الأرض (العرض × العمق كما في وصفك)');
  classes.add('cw-quick-open');
  ctx.plotWords();
  assert.equal(option.textContent, 'حدود الرسم هي حدود الأرض (العرض × العمق أعلاه)', 'the fields shown under «متقدم»');
  assert.match(upload, /function sync\(\)\{plotWords\(\);/);
  assert.match(upload, /new MutationObserver\(plotWords\)\.observe\(root,\{attributes:true,attributeFilter:\['class'\]\}\)/,
    'the words follow «متقدم» opening and closing the fields');
}
console.log('upload plot mode: 6 checks passed');
