import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

// The exam of the reading on the owner's page (public/admin/admin.mjs), run offline with a minimal document:
// it is hidden without texts, says how far it is and what it cost, starts only on a press, and asks again by
// itself while it runs.

const read = path => readFileSync(new URL('../../public/admin/' + path, import.meta.url), 'utf8');
const source = read('admin.mjs'), page = read('index.html');
const fn = name => source.match(new RegExp('\\nfunction ' + name + '\\([\\s\\S]*?\\n}\\n'))[0];
const part = source.slice(source.indexOf('let examTimer'), source.indexOf('/* ── the page'));
const ids = ['exam', 'examNow', 'examStart', 'examStop', 'examStatus'];
for (const id of ids) assert.ok(page.includes('id="' + id + '"'), id);
assert.match(page, /<section id="exam"[^>]* hidden>/);

class Node {
  constructor() { Object.assign(this, { kids: [], own: '', hidden: true, disabled: false }); }
  set textContent(t) { this.own = t; this.kids = []; }
  get textContent() { return this.own + this.kids.map(k => (k instanceof Node ? k.textContent : k)).join(''); }
  append(...kids) { this.kids.push(...kids); }
  replaceChildren(...kids) { this.own = ''; this.kids = kids; }
  setAttribute() {}
}

function open(answers) {
  const box = Object.fromEntries(ids.map(id => [id, new Node()])), asked = [], timers = [], lasting = [];
  const context = vm.createContext({
    document: { createElement: () => new Node() }, $: id => box[id], session: async least => { lasting.push(least); return { access_token: 't' }; },
    call: async (path, more) => { asked.push([path, more.method || 'GET', more.body && more.body.action]); const a = answers.shift(); if (a instanceof Error) throw a; return a; },
    setTimeout: (f, ms) => timers.push([f, ms]), clearTimeout: () => { timers.length = 0; },
  });
  vm.runInContext([...['usd', 'count', 'el', 'num', 'stats', 'meter', 'fill'].map(fn), part, 'globalThis.exam = exam;'].join('\n'), context);
  const later = async () => { timers.shift()[0](); await new Promise(r => setImmediate(r)); };
  return { ...box, asked, timers, lasting, later, exam: context.exam };
}
const ok = more => ({ status: 200, data: { texts: 114, read: 0, waiting: 114, spent_cents: 0, ceiling_cents: 900, running: false, stopping: false, message: null, ...more } });

let v = open([ok({ texts: 0, waiting: 0 })]);
await v.exam();
assert.deepEqual([v.examStart.hidden, v.examStop.hidden], [true, true]);

v = open([ok(), ok({ running: true }), ok({ running: true, read: 40, waiting: 74, spent_cents: 152 }),
  ok({ running: true, stopping: true, read: 41, waiting: 73, spent_cents: 155 }), ok({ read: 41, waiting: 73, spent_cents: 155, message: 'أوقفتَ القياس.' })]);
await v.exam();
assert.deepEqual(v.asked, [['/admin/reading-exam', 'GET', undefined]], 'opening the page starts nothing');
assert.equal(v.examStart.textContent, 'ابدأ القياس (بحد أقصى $9.00)');
assert.deepEqual([v.examStart.hidden, v.examStart.disabled, v.examStop.hidden, v.timers.length], [false, false, true, 0]);
await v.exam('start');
assert.deepEqual(v.asked.at(-1), ['/admin/reading-exam', 'POST', 'start']);
assert.deepEqual([v.examStart.hidden, v.examStop.hidden, v.timers.length], [true, false, 1]);
assert.deepEqual(v.lasting, [undefined, 2700], 'it starts on a session renewed for it');
assert.match(v.examStatus.textContent, /يمكنك إغلاق الصفحة/);
await v.later();
assert.match(v.examNow.textContent, /40 من 114/);
assert.match(v.examNow.textContent, /\$1\.52 من \$9\.00/);
await v.exam('stop');
assert.deepEqual([v.examStop.disabled, v.examStatus.textContent], [true, 'يتوقف بعد الوصف الحالي…']);
await v.exam();
assert.deepEqual([v.examStart.textContent, v.examStatus.textContent, v.timers.length], ['أكمل القياس (السقف الكلي $9.00)', 'أوقفتَ القياس.', 0]);

v = open([ok(), { status: 503, data: { error: { message: 'القياس غير متاح الآن.' } } }, new Error('offline'), ok({ running: true }), new Error('offline')]);
await v.exam();
await v.exam('start');
assert.deepEqual([v.examStatus.textContent, v.examStart.disabled], ['القياس غير متاح الآن.', false]);
await v.exam('start');
assert.match(v.examStatus.textContent, /تعذّر الاتصال/);
assert.deepEqual([v.examStart.disabled, v.timers.length], [false, 1], 'it looks again by itself, once');
await v.exam();
await v.later();
assert.equal(v.timers.length, 1, 'a lost connection does not end the watching');

v = open([ok({ running: true }), { status: 503, data: null }, { status: 401, data: null }, ok({ running: true }), ok({ running: true, stopping: true })]);
await v.exam();
for (const ms of [5000, 15000, 15000, 5000]) {
  assert.deepEqual([v.timers.length, v.timers[0][1]], [1, ms], 'nor does a bad answer');
  assert.equal(v.examStop.disabled, false, 'the stop button stays his while the page looks');
  if (ms !== 5000 || v.asked.length < 3) await v.later();
}
await v.exam('stop');
assert.equal(v.examStop.disabled, true);

v = open([ok({ read: 100, waiting: 14, spent_cents: 893, full: true, message: 'توقف القياس عند السقف الكلي.' })]);
await v.exam();
assert.deepEqual([v.examStart.hidden, v.examStatus.textContent], [true, 'توقف القياس عند السقف الكلي.'], 'at the ceiling there is nothing to press');
console.log('the exam of the reading on the owner page: PASS');
