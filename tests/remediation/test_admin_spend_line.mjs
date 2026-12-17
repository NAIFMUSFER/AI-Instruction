import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

// FB-02: the money ledger section of the owner's page (public/admin/admin.mjs),
// run offline with a minimal document. What is checked:
// - today's ledger: each path's spend, open holds and limit, the public total
//   (with its meter) and the owner/QA bucket, with the alert state of each;
// - the alerts of the day at 50% and 80%, or a line saying there are none;
// - the registration line of the server's key (the SQL only when the server
//   gives one), a missing ledger and a database outage, in plain Arabic;
// - the line of each path (waiting now / places taken today), the designs
//   nobody watches, and one AI request's worst cost, which a job's hold must
//   cover before each request.

const source = readFileSync(new URL('../../public/admin/admin.mjs', import.meta.url), 'utf8');

function fn(name) {
  const start = source.indexOf('\nfunction ' + name + '(');
  assert.ok(start >= 0, name);
  const end = source.indexOf('\n}\n', start);
  return source.slice(start, end + 3);
}

const spendPart = source.slice(source.indexOf('const SPEND_ALERT'), source.indexOf('function renderSettings'));
assert.ok(spendPart.includes('function renderSpend('), 'the spend section is in admin.mjs');
assert.ok(/renderSpend\(data\.spend, data\.database_error\)/.test(source), 'render() draws it from /admin/overview');
const page = readFileSync(new URL('../../public/admin/index.html', import.meta.url), 'utf8');
assert.ok(page.includes('id="spend"') && page.includes('دفتر الإنفاق اليوم'), 'index.html has the section');

class Node {
  constructor(tag) { this.tag = tag; this.children = []; this.textContent = ''; this.className = ''; this.attrs = {}; }
  append(...kids) { this.children.push(...kids); }
  replaceChildren(...kids) { this.children = kids; }
  setAttribute(k, v) { this.attrs[k] = v; }
  get text() { return this.textContent + this.children.map(c => (c instanceof Node ? c.text : String(c))).join(''); }
  find(pred) {
    if (pred(this)) return this;
    for (const c of this.children) { const hit = c instanceof Node && c.find(pred); if (hit) return hit; }
    return null;
  }
  all(pred, out = []) {
    if (pred(this)) out.push(this);
    for (const c of this.children) if (c instanceof Node) c.all(pred, out);
    return out;
  }
}

function render(spend, dbError = null) {
  const box = new Node('div');
  const context = { document: { createElement: tag => new Node(tag) }, $: id => (id === 'spend' ? box : null) };
  vm.createContext(context);
  const code = [fn('usd'), fn('when'), fn('count'), fn('el'), fn('num'), fn('meter'), fn('notice'), fn('table'),
    fn('fill'), fn('sqlBlock'), spendPart, 'globalThis.renderSpend = renderSpend;'].join('\n');
  vm.runInContext(code, context);
  context.renderSpend(spend, dbError);
  return box;
}

const LABELS = {
  total: 'المجموع العام (كل الحسابات عدا المالك والاختبار)', designer: 'المصمم الذكي (التصميم الكامل)',
  quick: 'التوليد السريع', edit: 'التعديلات المكتوبة', retry: 'الاستئناف بعد التوقف',
  reading: 'قراءة الوصف بالذكاء الاصطناعي', photo: 'الصور الواقعية',
  team: 'حسابات المالك والاختبار (حد منفصل لا يُحسب في المجموع العام)',
};
function scope(name, counted, cap, extra = {}) {
  return Object.assign({ scope: name, label: LABELS[name], counted_cents: counted, cap_cents: cap, open: 0, open_cents: 0,
    settled_cents: counted, unknown: 0, percent: cap > 0 ? Math.floor(counted * 100 / cap) : null, alert: null }, extra);
}
const TODAY = {
  day: '2026-12-15', registered: true, writer: { key_set: true, memory: false, message: 'مفتاح الدفتر مضبوط ومسجّل في قاعدة البيانات.' },
  scopes: [scope('total', 8100, 10000, { open: 2, open_cents: 400, settled_cents: 7700, alert: 80 }),
    scope('designer', 3300, 4000, { open: 1, open_cents: 500, settled_cents: 2800, alert: 80 }),
    scope('quick', 1560, 3000, { alert: 50, unknown: 1, waiting_now: 2, waiting_today: 5 }), scope('edit', 0, 1500), scope('retry', 0, 1000),
    scope('reading', 40, 500), scope('photo', 3200, 1000), scope('team', 2000, 6000)],
  alerts: [{ scope: 'total', label: LABELS.total, threshold: 50, noted_at: '2026-12-15T09:10:00Z' },
    { scope: 'total', label: LABELS.total, threshold: 80, noted_at: '2026-12-15T13:40:00Z' },
    { scope: 'designer', label: LABELS.designer, threshold: 80, noted_at: '2026-12-15T12:00:00Z' },
    { scope: 'quick', label: LABELS.quick, threshold: 50, noted_at: '2026-12-15T11:00:00Z' }],
  worst_request_cents: { quick: 36.8, retry: 36.8, edit: 68, reading: 20 }, unwatched: 1, error: null,
};

const ARABIC = /[؀-ۿ]/;
let passed = 0;
function check(name, fnc) { fnc(); passed += 1; console.log('  ✓ ' + name); }

check('each path, the total and the owner/QA bucket: spend, open holds, limit and alert', () => {
  const box = render(TODAY);
  const rows = box.all(n => n.tag === 'tr').slice(1).map(r => r.children.map(c => c.text));
  const byLabel = Object.fromEntries(rows.filter(r => r.length === 7).map(r => [r[0], r]));
  for (const name of Object.keys(LABELS)) assert.ok(byLabel[LABELS[name]], 'row for ' + name + ': ' + JSON.stringify(rows));
  assert.deepEqual(byLabel[LABELS.total], [LABELS.total, '$77.00', '$4.00 (2)', '$100.00', 'تجاوز 80٪', '81%', '—']);
  assert.deepEqual(byLabel[LABELS.designer], [LABELS.designer, '$28.00', '$5.00 (1)', '$40.00', 'تجاوز 80٪', '82%', '—']);
  assert.deepEqual(byLabel[LABELS.quick], [LABELS.quick, '$15.60', '—', '$30.00', 'تجاوز 50٪', '52%', '2 / 5']);
  assert.deepEqual(byLabel[LABELS.edit], [LABELS.edit, '$0.00', '—', '$15.00', '—', '0%', '—']);
  assert.deepEqual(byLabel[LABELS.team].slice(1), ['$20.00', '—', '$60.00', '—', '33%', '—']);
  const head = box.all(n => n.tag === 'th').map(n => n.text);
  assert.deepEqual(head.slice(0, 7), ['المسار', 'المصروف', 'المحجوز (طلبات جارية)', 'الحد اليومي', 'التنبيه', 'من الحد',
    'في الانتظار الآن / اليوم']);
  const meter = box.find(n => n.tag === 'meter');
  assert.ok(meter, 'the total has a meter');
  assert.equal(meter.max, 10000);
  assert.equal(meter.value, 8100);
  assert.ok(ARABIC.test(meter.attrs['aria-label']));
});

check('the day, the start rule, the unknown costs, the unwatched designs and the worst request are said in Arabic', () => {
  const text = render(TODAY).text;
  assert.ok(text.includes('يوم الدفتر 2026-12-15، ويتجدد الحد يوميًا الساعة 3 فجرًا بتوقيت السعودية.'), text);
  assert.ok(!text.includes('غرينتش'), text);
  assert.ok(text.includes('لا يبدأ طلب مدفوع إذا تجاوز المصروف والمحجوز وسقفه حدَّ مساره أو المجموع'), text);
  assert.ok(text.includes('طلبات لم تُعرف تكلفتها فبقيت محسوبة بسقفها: التوليد السريع 1.'), text);
  assert.ok(text.includes('تصاميم بدأت قبل نظام خطوات التكلفة ولم يتابعها أحد منذ عشر دقائق، فحُسبت بميزانية التصميم كاملة حتى تُتابَع أو تنتهي: 1.'), text);
  assert.ok(text.includes('يُرفع بها حجز المهمة قبل كل طلب إذا لزم: التوليد السريع $0.37، الاستئناف $0.37، التعديل $0.68، قراءة الوصف $0.20.'), text);
  assert.ok(!render(Object.assign({}, TODAY, { unwatched: 0 })).text.includes('لم يتابعها'), 'no line when every design is watched');
  assert.ok(text.includes('مفتاح الدفتر مضبوط ومسجّل في قاعدة البيانات.'), text);
  assert.ok(!/\b(cap|spend|ledger|total|reserve|undefined|null|NaN)\b/i.test(text), text);
});

check('the design watcher says whether it runs, and when it last looked', () => {
  const on = 'يتابع الخادم التصاميم التي لا تتابعها صفحة كل دقيقة، ويرفع حدّ تكلفتها خطوة خطوة ضمن الحد اليومي.';
  const box = render(Object.assign({}, TODAY, { watcher: { running: true, at: '2026-12-15T13:41:00Z', message: on } }));
  const line = box.find(n => n.tag === 'p' && n.text.startsWith(on));
  assert.ok(line, box.text);
  assert.ok(line.text.includes(' آخر جولة: '), line.text);
  assert.ok(!/undefined|null|NaN/.test(line.text), line.text);
  const off = 'لا يتابع الخادم التصاميم حين تُغلق صفحاتها.';
  const idle = render(Object.assign({}, TODAY, { watcher: { running: false, at: null, message: off } }));
  assert.ok(idle.text.includes(off) && !idle.text.includes('آخر جولة'), idle.text);
  assert.ok(!render(TODAY).text.includes('آخر جولة'), 'no line without a watcher state');
});

check('the finisher of designs says whether it runs, and when it last looked (FB-23)', () => {
  const on = 'يحفظ الخادم كل 90 ثانية تقريبًا التصميم الذي انتهت جلسته ولو لم تكن صفحته مفتوحة.';
  const watch = 'يتابع الخادم التصاميم التي لا تتابعها صفحة كل دقيقة.';
  const box = render(Object.assign({}, TODAY, { watcher: { running: true, at: null, message: watch },
    finisher: { running: true, at: '2026-12-17T08:41:00Z', message: on } }));
  const line = box.find(n => n.tag === 'p' && n.text.startsWith(on));
  assert.ok(line && line.text.includes(' آخر جولة: '), box.text);
  assert.ok(!/undefined|null|NaN/.test(line.text), line.text);
  const lines = box.all(n => n.tag === 'p').map(n => n.text);
  assert.ok(lines.indexOf(watch) >= 0 && lines.indexOf(watch) < lines.indexOf(line.text), 'the watcher first, then the finisher');
});

check('the alerts of the day, or a line saying there are none', () => {
  const box = render(TODAY);
  const alertTable = box.all(n => n.tag === 'table')[1];
  assert.ok(alertTable, 'an alert table');
  const rows = alertTable.all(n => n.tag === 'tr').slice(1).map(r => r.children.map(c => c.text));
  assert.equal(rows.length, 4);
  assert.deepEqual(rows.map(r => r.slice(0, 2)), [['تجاوز 50٪', LABELS.total], ['تجاوز 80٪', LABELS.total],
    ['تجاوز 80٪', LABELS.designer], ['تجاوز 50٪', LABELS.quick]]);
  const none = render(Object.assign({}, TODAY, { alerts: [] })).text;
  assert.ok(none.includes('لا تنبيهات إنفاق اليوم.'), none);
});

check('an unregistered key shows the SQL line, a registered one does not', () => {
  const sql = "insert into acs_private.acs_spend_writer(id, key_sha256) values (true, 'ab') on conflict (id) do update set key_sha256 = excluded.key_sha256, updated_at = now();";
  const box = render(Object.assign({}, TODAY, { registered: false, writer: { key_set: true, memory: false, sql,
    message: 'مفتاح الدفتر على الخادم غير مسجّل في قاعدة البيانات، فلا يبدأ أي طلب مدفوع. شغّل السطر التالي في محرر SQL في Supabase:' } }));
  const warn = box.find(n => n.tag === 'p' && n.className === 'notice warn');
  assert.ok(warn && warn.text.startsWith('مفتاح الدفتر على الخادم غير مسجّل'), box.text);
  const pre = box.find(n => n.tag === 'pre');
  assert.ok(pre && pre.text === sql && pre.dir === 'ltr');
  assert.equal(render(TODAY).find(n => n.tag === 'pre'), null);
  const unset = render({ writer: { key_set: false, memory: false, message: 'لم يُضبط ACS_SPEND_LEDGER_KEY (من 32 إلى 256 حرفًا) على الخادم، فلا يبدأ أي طلب مدفوع.' },
    scopes: [], alerts: [], error: { code: 'SPEND_LEDGER_UNAVAILABLE', message: 'x' } });
  assert.ok(unset.find(n => n.className === 'notice warn' && n.text.includes('لم يُضبط ACS_SPEND_LEDGER_KEY')), unset.text);
});

check('a missing ledger and a database outage are said plainly, with no table', () => {
  const missing = 'دفتر الإنفاق غير مثبّت في قاعدة البيانات: طبّق supabase/migrations/20261216120000_acs_spend_ledger.sql. إلى أن يُطبَّق لا يبدأ أي طلب مدفوع.';
  const box = render({ writer: { key_set: true, message: 'مفتاح الدفتر مضبوط على الخادم.' }, scopes: [], alerts: [],
    error: { code: 'SPEND_LEDGER_MISSING', message: missing } });
  assert.ok(box.text.includes(missing));
  assert.equal(box.find(n => n.tag === 'meter'), null);
  const down = render({ writer: {}, scopes: [], alerts: [], error: { code: 'STORE_UNAVAILABLE', message: 'تعذّر' } }, { code: 'DB' });
  assert.ok(down.text.includes('قاعدة البيانات غير متاحة الآن (انظر قسم الاستخدام).'), down.text);
  assert.ok(!down.text.includes('تعذّر'), 'one database message, not two');
  const empty = render(undefined);
  assert.ok(empty.text.includes('لا تنبيهات إنفاق اليوم.'));
});

console.log(`ADMIN SPEND LINE: ${passed} passed, 0 failed`);
