import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

// FB-03: the journey section of the owner's page (public/admin/admin.mjs), run
// offline with a minimal document. What is checked:
// - the line that says what the figures count leaves out the owner's and test
//   accounts only when the server names some (excluded > 0); with none named
//   («*» or an empty ACS_DESIGNER_USER_IDS) it says plainly that they are counted;
// - that line comes after the error check: never above the "function not
//   installed" message or the database notice (it is not shown with them);
// - the "not saved" figure names the unsigned workspace steps inside it.

const source = readFileSync(new URL('../../public/admin/admin.mjs', import.meta.url), 'utf8');

function fn(name) {
  const start = source.indexOf('\nfunction ' + name + '(');
  assert.ok(start >= 0, name);
  const end = source.indexOf('\n}\n', start);
  return source.slice(start, end + 3);
}

const journeyPart = source.slice(source.indexOf('const JOURNEY_STEPS'), source.indexOf('function renderSettings'));

class Node {
  constructor(tag) { this.tag = tag; this.children = []; this.textContent = ''; this.className = ''; }
  append(...kids) { this.children.push(...kids); }
  replaceChildren(...kids) { this.children = kids; }
  get text() { return this.textContent + this.children.map(c => (c instanceof Node ? c.text : String(c))).join(''); }
}

function render(journey, dbError = null) {
  const box = new Node('div');
  const context = {
    document: { createElement: tag => new Node(tag) },
    $: id => (id === 'journey' ? box : null),
  };
  vm.createContext(context);
  const code = [fn('count'), fn('el'), fn('num'), fn('notice'), fn('table'), fn('fill'), journeyPart,
    'globalThis.renderJourney = renderJourney;'].join('\n');
  vm.runInContext(code, context);
  context.renderJourney(journey, dbError);
  return box.children.map(n => n.text);
}

const SINCE = '2026-12-15T00:00:00Z';
const SCOPE = 'الأرقام منذ بداية التجربة 2026-12-15';
const LEFT_OUT = 'ولا تُحسب فيها حسابات المالك والاختبار';
const COUNTED = 'وتُحسب فيها حسابات المالك والاختبار أيضًا';
const windows = [{ days: 7, surfaces: {} }];

let passed = 0;
function check(name, fnc) { fnc(); passed += 1; console.log('  ✓ ' + name); }

check('with accounts named, the line leaves them out and says how many', () => {
  const lines = render({ since: SINCE, excluded: 2, windows, writer: {} });
  const line = lines.find(t => t.startsWith(SCOPE));
  assert.ok(line, lines.join(' | '));
  assert.ok(line.includes(LEFT_OUT + ' (2) ولا هذا المتصفح.'), line);
  assert.ok(!line.includes(COUNTED), line);
});

check('the outside accounts of a window, and none of it when the database does not say', () => {
  const people = { signed_up: 5, started: 2, version: 3, approved: 1 };
  const lines = render({ since: SINCE, excluded: 2, windows: [{ days: 7, accounts: people, surfaces: {} }], writer: {} });
  const at = lines.indexOf('حسابات جديدة من خارج الفريق');
  assert.ok(at > 0, lines.join(' | '));
  assert.ok(/سجّلوا5بدؤوا تصميمًا2عندهم نسخة محفوظة3اعتمدوا مخططًا1$/.test(lines[at + 1]), lines[at + 1]);
  assert.ok(!render({ since: SINCE, excluded: 2, windows, writer: {} }).includes('حسابات جديدة من خارج الفريق'));
});

check('with none named, the line says the owner and test accounts are counted', () => {
  for (const excluded of [0, undefined, null]) {
    const lines = render({ since: SINCE, excluded, windows, writer: {} });
    const line = lines.find(t => t.startsWith(SCOPE));
    assert.ok(line, lines.join(' | '));
    assert.ok(!line.includes(LEFT_OUT), line);
    assert.ok(line.includes(COUNTED) && line.includes('ACS_DESIGNER_USER_IDS'), line);
  }
});

check('the line never sits above the "function not installed" message', () => {
  const missing = 'دالة رحلة المستخدم منذ بداية التجربة غير مثبّتة في قاعدة البيانات';
  const lines = render({ since: SINCE, excluded: 2, writer: {},
    error: { code: 'ADMIN_JOURNEY_TRIAL_MISSING', message: missing, sql: 'select 1;' } });
  const at = lines.indexOf(missing);
  assert.ok(at >= 0, lines.join(' | '));
  assert.equal(lines.findIndex(t => t.startsWith(SCOPE)), -1, 'no scope line with the error');
  const db = render({ since: SINCE, excluded: 0, writer: {} }, { code: 'DB' });
  assert.equal(db.findIndex(t => t.startsWith(SCOPE)), -1, 'nor with the database notice');
  assert.ok(db[0].startsWith('قاعدة البيانات غير متاحة'), db.join(' | '));
});

check('the "not saved" figure names the unsigned workspace steps in it', () => {
  const lines = render({ since: SINCE, excluded: 1, windows,
    writer: { key_set: true, stored: 5, dropped: 3, unsigned: 2 } });
  const line = lines.find(t => t.startsWith('منذ آخر تشغيل للخادم'));
  assert.ok(line && line.includes('ولم تُحفظ 3 (منها 2 من مساحة العمل بلا حساب مُتحقَّق منه).'), line);
  const plain = render({ since: SINCE, excluded: 1, windows, writer: { key_set: true, stored: 5, dropped: 1, unsigned: 0 } })
    .find(t => t.startsWith('منذ آخر تشغيل للخادم'));
  assert.equal(plain, 'منذ آخر تشغيل للخادم: حُفظت 5 خطوة، ولم تُحفظ 1.');
});

check('the retention notice distinguishes the threshold from deletion time', () => {
  const lines = render({ since: SINCE, excluded: 1, windows, writer: {} });
  const note = lines.find(t => t.includes('180 يومًا'));
  assert.ok(note && note.includes('دفعات') && note.includes('قد يتأخر'), note);
});

check('maintenance has its own result and older reports need no such field', () => {
  const lines = state => render({ writer: { cleanup: { state, expired: 3, minutes: 7 } } }).join(' ');
  assert.match(lines('ok'), /قبل 7 د.*السجلات المحذوفة 3/);
  assert.match(lines('limit'), /حد الدفعات.*الدورة التالية/);
  assert.match(lines('error'), /تعذّر إتمام التنظيف الدوري/);
  assert.match(lines('off'), /متوقف/);
  for (const state of ['idle', 'unknown', 'off', 'error', 'limit']) {
    assert.ok(!lines(state).includes('آخر تنظيف دوري'));
  }
  assert.ok(!render({ writer: {} }).join(' ').includes('آخر تنظيف دوري'));
});

console.log(`ADMIN JOURNEY LINE: ${passed} passed, 0 failed`);
