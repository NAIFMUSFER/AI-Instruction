// The free reader, the requirements table and step ١ on the launch test's apartment brief
// (owner launch test 2026-12-02, «إطلاق-عمارة»), on a minimal DOM with the shipped modules.
// No browser, network or paid call.
//
// A-1  «صالة 5 × 4 م، مطبخ 3.5 × 3 م، … رئيسية 4.5 × 4 م» are read as room sizes, offered as
//      cards, held in the requirements table (width × depth) and sent as stated_room_size_m
//      rows; this reader and acs_brief_check read the same sizes.
// A-7  a project reopened on another device restores the owner's own rows and words, not the
//      chosen card's counts or his «أقبل غرفة بلا نافذة» decisions, so a new generation starts.
// A-8  «ثلاثة أدوار» is the floor count; a flat's own counts fill the flat fields; each empty
//      field is asked about once, naming the value the brief gives.
// A-2  the shipped step-١ submit asks where the parking goes before any card counts the flats.
// Live QA 2026-12-11: a design read off an uploaded drawing reopens step ١ without the sizes read
//      off the drawing for that version, so «التالي» is not refused as a repeated bedroom size.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import {NEGATION, NOT_NEEDED, analyzeBrief, buildBriefProgram, roomSizes, statesExtraLevel} from '../../public/app/core/brief-program.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
let passed = 0;
const check = async (name, fn) => { await fn(); passed++; console.log('PASS', name); };
const TEXT = 'عمارة سكنية ثلاثة أدوار على أرض 20 × 25 م، شقتان في كل دور، كل شقة: صالة 5 × 4 م، مطبخ 3.5 × 3 م، '
  + 'ثلاث غرف نوم منها رئيسية 4.5 × 4 م بدورة مياه، دورتا مياه أخريان. درج مشترك ومصعد.';

await check('the launch brief: floors in words, the plot, the flats, three room sizes and a flat\'s own counts; nothing to ask', () => {
  const a = analyzeBrief(TEXT);
  assert.deepEqual(a.candidates.map(c => [c.metric, c.role ?? null, c.sides ?? c.expected, c.source, c.evidence]), [
    ['level_count', null, 3, 'requested', 'ثلاثة أدوار'],
    ['site_width_m', null, 20, 'inferred', 'أرض 20 × 25 م'],
    ['site_depth_m', null, 25, 'inferred', 'أرض 20 × 25 م'],
    ['unit_count_per_level', null, 2, 'requested', 'شقتان في كل دور'],
    ['stated_room_size_m', 'living', [5, 4], 'requested', 'صالة 5 × 4'],
    ['stated_room_size_m', 'kitchen', [3.5, 3], 'requested', 'مطبخ 3.5 × 3'],
    ['stated_room_size_m', 'master_bedroom', [4.5, 4], 'requested', 'غرف نوم منها رئيسية 4.5 × 4'],
    ['room_count_per_unit', 'bedroom', 3, 'requested', 'ثلاث غرف نوم'],
    ['room_count_per_unit', 'bathroom', 3, 'inferred', 'بدورة مياه، دورتا مياه']]);
  for (const c of a.candidates) assert.equal(Array.from(TEXT).slice(c.source_span.start, c.source_span.end).join(''), c.evidence);
  const master = a.candidates.find(c => c.role === 'master_bedroom');
  assert.deepEqual([master.family, master.master, master.count, master.basis, master.label, master.shown],
    ['bedroom', true, 1, 'clear', 'مقاس غرفة النوم الرئيسية', '4.5 × 4 م صافٍ بين الوجوه الداخلية للجدران']);
  assert.deepEqual(a.questions, [], 'before: «العدد في «…» لدور أو لشقة…» quoting the whole sentence');
  // A per-floor count is still a question, never a flat's or the building's.
  assert.equal(analyzeBrief('في كل دور ٣ غرف نوم').questions.length, 1);
  for (const [text, n] of [['عمارة من ثلاثة طوابق', 3], ['خمسة أدوار', 5], ['ثلاثة أدوار غير الأرضي', 4]])
    assert.deepEqual(analyzeBrief(text).candidates.map(c => [c.metric, c.expected]), [['level_count', n]], text);
});

await check('the free reader and acs_brief_check read the same room sizes', () => {
  const briefs = [TEXT, readFileSync(path.join(ROOT, 'tests/remediation/fixtures/brief_reader/owner_brief.txt'), 'utf8'),
    'فيلا: مجلس الرجال ٥ × ٦ م، وغرفتا نوم ٤ × ٤ م، بدون صالة ٤ × ٥ م\nالمطبخ محوري ٣ × ٤ م',
    'الدور الأرضي: صالة 4.2 × 5 م\nالدور الأول: غرفة النوم الرئيسية 4 × 5 م وجناح رئيسي 4.5 × 5.5 م',
    // «المقلط» and «السفرة» are dining rooms, «5 في 6» a size (research on reading the owner, 2026-12-08).
    'فيلا دورين فيها مجلس 5×6 م ومقلط 4×5 م ومطبخ 4×4 م\nمقلط رجال 4 في 5، والسفرة ٤ م في ٤، وصالة طعام 4 في 6\nغرف النوم 3 في الدور الأول',
    // Live QA 2026-12-10 (H2): a warehouse's offices, rest room and WCs; the food store's
    // building and office block are no room's size; a room after the building word is read.
    'مكتب استقبال 6 × 5 متر ومكتب مشرف 4 × 4 متر، وغرفة استراحة 5 × 4 متر ودورتا مياه كل واحدة 3 × 2 متر. كل مقاسات الغرف صافية من الداخل.',
    'مستودع مواد غذائية 50 × 36 م بارتفاع صافي 9 م، غرفة تبريد 12 × 10 م داخل المستودع، مكتب إداري من دورين 10 × 7 م ملاصق للمستودع',
    'مستودع فيه مطبخ 3 × 2 م، ومخزن 2 × 1.5، وغرفة ضيوف 4 × 4 م وثلاث دورات مياه 2 × 1.5 م'];
  const out = spawnSync('python3', ['-c', 'import sys,json;sys.path.insert(0,' + JSON.stringify(ROOT) + ');import acs_brief_check as B;'
    + 'print(json.dumps([[[r["family"],bool(r.get("master")),r["sides"],r["count"],r["basis"],r.get("level"),r["evidence"]] '
    + 'for r in B.extract(b) if r["metric"]=="stated_room_size_m"] for b in json.load(sys.stdin)],ensure_ascii=False))'],
    {input: JSON.stringify(briefs), encoding: 'utf8', cwd: ROOT});
  assert.equal(out.status, 0, out.stderr);
  const python = JSON.parse(out.stdout);
  briefs.forEach((brief, i) => assert.deepEqual(roomSizes(brief).map(r => [r.family, !!r.master, r.sides, r.count, r.basis, r.level ?? null, r.evidence]),
    python[i], 'brief ' + i));
  assert.equal(python[2].length, 3, 'a negated size is not read');
  assert.deepEqual(python[2].map(r => r[4]), ['clear', 'clear', 'centreline']);
  assert.deepEqual(python[3].map(r => r[5]), [0, 1, 1], 'a floor heading sets the floor');
  assert.deepEqual(python[4].map(r => [r[0], r[2]]), [['majlis', [5, 6]], ['dining', [4, 5]], ['kitchen', [4, 4]], ['dining', [4, 5]],
    ['dining', [4, 4]], ['dining', [4, 6]]], '«مقلط»، «السفرة» and «4 في 5»; «3 في الدور» is no size');
  assert.deepEqual(python[5].map(r => [r[0], r[2], r[3]]), [['office', [6, 5], 1], ['office', [4, 4], 1], ['rest_room', [5, 4], 1],
    ['bathroom', [3, 2], 2]], 'the QA warehouse rooms');
  assert.deepEqual(python[6].filter(r => ['office', 'store'].includes(r[0])), [], 'the building and the office block');
  assert.deepEqual(python[7].map(r => [r[0], r[2], r[3]]), [['kitchen', [3, 2], 1], ['store', [2, 1.5], 1], ['guest_room', [4, 4], 1],
    ['bathroom', [2, 1.5], 3]], 'a room after the building word, a listed store, a guest room, three WCs');
});

await check('review 51: one negation for both readers, the Saudi dialect too («ما أبي»، «ما نحتاج»، «مو لازم»)', () => {
  const briefs = ['فيلا: ما نحتاج مجلس ٥ × ٦ م، مو لازم صالة ٤ × ٥ م، ما أبغى مطبخ ٣ × ٤ م، وغرفة نوم ٤ × ٤ م',
    'عمارة ٣ أدوار، مو لازم قبو', 'عمارة ٣ أدوار، ما نبغى ملحق', 'عمارة ٣ أدوار، ما نحتاج بدروم', 'عمارة ٣ أدوار وقبو'];
  const out = spawnSync('python3', ['-c', 'import sys,json;sys.path.insert(0,' + JSON.stringify(ROOT) + ');import acs_brief_check as B;'
    + 'b=json.load(sys.stdin);print(json.dumps({"negation":B.NEGATION,"not_needed":B.NOT_NEEDED,'
    + '"sizes":[[[r["family"],r["sides"],r["evidence"]] for r in B.extract(t) if r["metric"]=="stated_room_size_m"] for t in b],'
    + '"extra":[B.extra_level(B.plain(t)) for t in b]},ensure_ascii=False))'],
    {input: JSON.stringify(briefs), encoding: 'utf8', cwd: ROOT});
  assert.equal(out.status, 0, out.stderr);
  const python = JSON.parse(out.stdout);
  assert.equal(NEGATION, python.negation, 'the same pattern text as acs_brief_check.NEGATION');
  assert.equal(NOT_NEEDED, python.not_needed);
  briefs.forEach((brief, i) => {
    assert.deepEqual(roomSizes(brief).map(r => [r.family, r.sides, r.evidence]), python.sizes[i], brief);
    assert.equal(statesExtraLevel(brief), python.extra[i], brief);
  });
  assert.deepEqual(python.sizes[0], [['bedroom', [4, 4], 'وغرفة نوم ٤ × ٤']], 'the three ruled-out sizes are not read');
  assert.deepEqual(python.extra, [false, false, false, false, true]);
});

await check('a size typed in the table is a stated_room_size_m row with its sides; a wrong one is refused in Arabic', () => {
  const form = rows => ({brief: TEXT, type: 'residential', width: '20', depth: '25', levels: '3', rows});
  const p = buildBriefProgram(form([{metric: 'stated_room_size_m', role: 'living', expected: '5 × 4'},
    {metric: 'stated_room_size_m', role: 'master_bedroom', expected: '٤٫٥ x ٤'}, {metric: 'stated_room_size_m', role: 'bedroom', expected: '3.5*3.6'}]));
  const sizes = p.requirements.filter(r => r.metric === 'stated_room_size_m');
  assert.deepEqual(sizes.map(r => [r.role, r.family, r.master ?? false, r.sides, r.basis, r.count, r.expected, r.source_id]), [
    ['living', 'living', false, [5, 4], 'clear', 1, 20, 'brief:confirmed'],
    ['master_bedroom', 'bedroom', true, [4.5, 4], 'clear', 1, 18, 'brief:confirmed'],
    ['bedroom', 'bedroom', false, [3.5, 3.6], 'clear', 1, 12.6, 'brief:form']]);
  assert.equal(sizes[0].evidence, 'صالة 5 × 4', 'the brief\'s own words when the size is the brief\'s');
  assert.equal(sizes[2].evidence, 'مقاس غرفة النوم: 3.5 × 3.6 م صافٍ بين الوجوه الداخلية للجدران');
  assert.ok(p.brief.endsWith('\n' + sizes[2].evidence));
  assert.throws(() => buildBriefProgram(form([{metric: 'stated_room_size_m', role: 'living', expected: '5'}])), /بالعرض × العمق بالمتر، مثل 5 × 4/);
  assert.throws(() => buildBriefProgram(form([{metric: 'stated_room_size_m', role: 'stairs', expected: '5 × 4'}])), /اختر نوع الغرفة/);
  assert.throws(() => buildBriefProgram(form([{metric: 'stated_room_size_m', role: 'living', expected: '70 × 4'}])), /من 0.5 إلى 60 م/);
  const centre = buildBriefProgram(form([{metric: 'stated_room_size_m', role: 'kitchen', expected: 'محوري 3 × 4'}]));
  assert.equal(centre.requirements.find(r => r.metric === 'stated_room_size_m').basis, 'centreline');
  // A size the owner did not add stays out of the rows here; the server reads it (stated_size_rows).
  assert.ok(buildBriefProgram(form([])).requirements.every(r => r.metric !== 'stated_room_size_m'));
});

// ── step ١ on a minimal DOM ─────────────────────────────────────────────────
globalThis.Event = class { constructor(type, o = {}) { this.type = type; this.bubbles = !!o.bubbles; } };
class El {
  constructor(tag) { Object.assign(this, {tagName: tag.toUpperCase(), children: [], parent: null, listeners: {}, attrs: {}, dataset: {}, hidden: false, _text: '', value: '', checked: false, className: '', id: '', type: '', placeholder: ''}); }
  get textContent() { return this._text + this.children.map(c => c.textContent).join(''); }
  set textContent(t) { this._text = String(t); this.children = []; }
  append(...nodes) { for (const n of nodes) { n.parent?.children.splice(n.parent.children.indexOf(n), 1); n.parent = this; this.children.push(n); } }
  after(...nodes) { const list = this.parent.children; let i = list.indexOf(this); for (const n of nodes) { n.parent = this.parent; list.splice(++i, 0, n); } }
  before(...nodes) { const list = this.parent.children; for (const n of nodes) { n.parent = this.parent; list.splice(list.indexOf(this), 0, n); } }
  remove() { this.parent?.children.splice(this.parent.children.indexOf(this), 1); this.parent = null; }
  replaceChildren(...nodes) { this.children = []; this._text = ''; this.append(...nodes); }
  prepend(node) { this.children.unshift(node); node.parent = this; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  removeAttribute(k) { delete this.attrs[k]; }
  addEventListener(kind, fn) { (this.listeners[kind] ||= []).push(fn); }
  dispatchEvent(event) { event.target ??= this; for (let n = this; n; n = n.parent) { for (const fn of n.listeners[event.type] || []) fn(event); if (!event.bubbles) break; } }
  click() { this.dispatchEvent(new Event('click', {bubbles: true})); }
  focus() {}
  showModal() { this.open=true; }
  close() { this.open=false; }
  matches(sel) {
    const m = /^([a-z]+)?(?:#([\w-]+))?(?:\.([\w-]+))?(?:\[([\w-]+)(?:="([^"]*)")?\])?$/.exec(sel);
    if (!m) return false;
    const attr = m[4] && (m[4].startsWith('data-') ? this.dataset[m[4].slice(5).replace(/-(\w)/g, (_, c) => c.toUpperCase())] : this.attrs[m[4]] ?? this[m[4] === 'for' ? 'htmlFor' : m[4]]);
    return (!m[1] || this.tagName === m[1].toUpperCase()) && (!m[2] || this.id === m[2]) && (!m[3] || this.className.split(' ').includes(m[3]))
      && (!m[4] || (m[5] === undefined ? attr !== undefined : attr === m[5]));
  }
  closest(sel) { for (let n = this; n; n = n.parent) if (n.matches(sel)) return n; return null; }
  *walk() { for (const c of this.children) { yield c; yield* c.walk(); } }
  querySelector(sel) { return [...this.walk()].find(n => n.matches(sel)) || null; }
}
globalThis.document = {createElement: tag => new El(tag)};
const store = new Map();
globalThis.localStorage = {getItem: k => store.get(k) ?? null, setItem: (k, v) => store.set(k, String(v)), removeItem: k => store.delete(k)};
const root = new El('section'), formEl = new El('form'); formEl.id = 'cwBriefForm'; root.append(formEl);
const node = (tag, id, parent = formEl) => { const n = new El(tag); n.id = id; parent.append(n); return n; };
const label = new El('label'); label.htmlFor = 'cwBrief'; formEl.append(label);
for (const id of ['cwType', 'cwBrief']) node(id === 'cwBrief' ? 'textarea' : 'select', id);
const fieldRow = new El('div'); fieldRow.className = 'cw-fields'; formEl.append(fieldRow);
for (const id of ['cwWidth', 'cwDepth', 'cwLevels']) node('input', id, fieldRow);
for (const id of ['cwUnits', 'cwUnitsScope', 'cwCity', 'cwConfirmed', 'cwAddRequirement', 'cwBedrooms', 'cwBathrooms']) node('input', id);
node('tbody', 'cwRequirements');
const $ = id => root.querySelector('#' + id);
$('cwType').value = 'residential'; $('cwUnitsScope').value = 'total';
const flat = [];
for (const id of ['cwBedrooms', 'cwBathrooms']) $(id).addEventListener('change', () => flat.push([id, $(id).value]));
const errors = [];
const {createBriefEditor} = await import('../../public/app/ui/brief-review.mjs');
const editor = createBriefEditor(root, {storageKey: () => 'draft:brief', onError: e => errors.push(e)});
const table = () => [...$('cwRequirements').children].map(tr => [tr.querySelector('select').value, tr.querySelector('[data-role]').value,
  tr.querySelector('[data-value]').value]);
const asked = () => [...$('cwBriefQuestions').children].map(n => n.textContent);

await check('«اقرأ الأرقام من وصفي»: one clear question per empty field, naming what the brief gives', () => {
  $('cwBrief').value = TEXT;
  $('cwReadBrief').click();
  assert.deepEqual(asked(), [
    'عرض الموقع (م): في وصفك 20. اضغط «استخدام 20» أو اكتب القيمة في الحقل.',
    'عمق الموقع (م): في وصفك 25. اضغط «استخدام 25» أو اكتب القيمة في الحقل.',
    'عدد الأدوار: في وصفك 3. اضغط «استخدام 3» أو اكتب القيمة في الحقل.',
    'عرض المبنى وعمقه اختياريان: إن تركتهما فارغين فسيُرسم المبنى داخل حدود الارتدادات.'],
    'before: «ما عدد الأدوار؟ القيمة غير محددة.», «حدّد عرض الموقع (م)؛ القيمة غير محددة.» beside «ما عرض الموقع (م)؟…»');
  const cards = [...$('cwBriefCandidates').walk()].filter(n => n.tagName === 'STRONG').map(n => n.textContent);
  assert.ok(cards.includes('مقاس الصالة · 5 × 4 م صافيًا'), cards.join(' | '));
  assert.ok(cards.includes('مقاس غرفة النوم الرئيسية · 4.5 × 4 م صافيًا'));
  assert.ok(cards.includes('دورات المياه في كل شقة · 3'));
  const use = [...$('cwBriefCandidates').walk()].filter(n => n.dataset.briefMetric === 'stated_room_size_m').map(n => n.textContent);
  assert.deepEqual(use, ['استخدام 5 × 4', 'استخدام 3.5 × 3', 'استخدام 4.5 × 4']);
});

await check('«استخدام كل القيم»: the fields, the flat fields and three size rows; the program sends them', () => {
  $('cwUseAllBrief').click();
  assert.deepEqual(['cwWidth', 'cwDepth', 'cwLevels', 'cwUnits', 'cwUnitsScope', 'cwBedrooms', 'cwBathrooms'].map(id => String($(id).value)),
    ['20', '25', '3', '2', 'per_level', '3', '3']);
  assert.deepEqual(flat, [['cwBedrooms', '3'], ['cwBathrooms', '3']], 'the residential editor hears the flat counts');
  assert.deepEqual(table(), [['stated_room_size_m', 'living', '5 × 4'], ['stated_room_size_m', 'kitchen', '3.5 × 3'],
    ['stated_room_size_m', 'master_bedroom', '4.5 × 4']]);
  assert.deepEqual(asked(), ['عرض المبنى وعمقه اختياريان: إن تركتهما فارغين فسيُرسم المبنى داخل حدود الارتدادات.']);
  const sources = [...$('cwBriefSources').walk()].filter(n => n.tagName === 'STRONG').map(n => n.textContent);
  assert.ok(sources.includes('مقاس الصالة · 5 × 4 م صافيًا'), sources.join(' | '));
  const p = editor.program();
  assert.deepEqual(p.requirements.filter(r => r.metric === 'stated_room_size_m').map(r => [r.role, r.sides, r.evidence]),
    [['living', [5, 4], 'صالة 5 × 4'], ['kitchen', [3.5, 3], 'مطبخ 3.5 × 3'], ['master_bedroom', [4.5, 4], 'غرف نوم منها رئيسية 4.5 × 4']]);
  // The server admits the rows as they are sent (no paid call: preflight only).
  const out = spawnSync('python3', ['-c', 'import sys,json;sys.path.insert(0,' + JSON.stringify(ROOT) + ');import acs_workspace_service as S;'
    + 'p=json.load(sys.stdin);c=S.generation_command({"action":"generate","job_id":"77777777-7777-4777-8777-777777777777","brief":p["brief"],'
    + '"requirements":p["requirements"],"option":"A","confirmed":True,"max_provider_calls":8,"expected_head":None});'
    + 'print(json.dumps([r["id"] for r in S.stated_size_rows(c) if r["metric"]=="stated_room_size_m"]))'],
    {input: JSON.stringify(p), encoding: 'utf8', cwd: ROOT});
  assert.equal(out.status, 0, out.stderr);
  assert.deepEqual(JSON.parse(out.stdout), p.requirements.filter(r => r.metric === 'stated_room_size_m').map(r => r.id),
    'no size read twice');
  assert.deepEqual(errors, []);
});

await check('a project reopened on another device restores the owner\'s rows and words only (A-7)', () => {
  // V6 of «إطلاق-عمارة»: the owner's text, the form lines, card A and four review decisions.
  const brief = TEXT + '\n\nنوع المشروع: سكني / عمارة / فيلا\nعدد الأدوار: 3\nإجمالي الشقق: 4\nعدد الشقق في كل دور: 2\n'
    + 'الخيار المختار: صالة أوسع؛ لكل شقة 3 غرف نوم وصالة ومطبخ و3 دورات مياه و0 مجلس مستقل.\nتوزيع الشقق من الأرضي إلى الأعلى: 2، 2.\n'
    + 'قرار المالك في المراجعة: أقبل غرفة بلا نافذة: «غرفة نوم رئيسية 1»';
  const option = (metric, expected, role) => ({id: 'option-A-' + metric + '-' + (role || 'all'), metric, expected, ...(role ? {role} : {}),
    source: 'inferred', source_id: 'brief:selected-option', evidence: 'x', confirmed: true});
  const requirements = [
    {id: 'brief-0', metric: 'site_width_m', expected: 20, source: 'inferred', source_id: 'brief:text', evidence: 'أرض 20 × 25 م', confirmed: true},
    {id: 'brief-1', metric: 'site_depth_m', expected: 25, source: 'inferred', source_id: 'brief:text', evidence: 'أرض 20 × 25 م', confirmed: true},
    {id: 'brief-2', metric: 'level_count', expected: 3, source: 'requested', source_id: 'brief:form', evidence: 'عدد الأدوار: 3', confirmed: true},
    option('unit_count', 4), option('unit_count_per_level', 2), option('room_count', 12, 'bedroom'), option('room_count_per_unit', 3, 'bedroom'),
    {id: 'read-size', metric: 'stated_room_size_m', role: 'living', family: 'living', sides: [5, 4], basis: 'clear', count: 4, per_unit: 1,
     expected: 20, proposed: [4.64, 3.63], source: 'requested', source_id: 'brief:text', evidence: 'صالة 5 × 4', confirmed: true},
    {id: 'accept-window-x', metric: 'accepted_room_finding', code: 'ROOM_NO_EXTERIOR_WINDOW', room: ['residential_2', 'b1'], expected: 1,
     source: 'requested', source_id: 'review:owner', evidence: 'أقبل', confirmed: true}];
  store.clear();
  editor.fill({brief, requirements});
  assert.equal($('cwBrief').value, TEXT, 'his own words, not the card and the decisions after them');
  assert.deepEqual(table(), [['stated_room_size_m', 'living', '5 × 4']], 'before: unit_count 4, room_count 12, «accepted_room_finding · متطلب محفوظ»');
  assert.equal(String($('cwWidth').value), '20');
  const p = editor.program();
  assert.ok(!p.requirements.some(r => r.source_id === 'brief:selected-option' || r.metric === 'accepted_room_finding'));
  // A draft saved by an older page with a decision row in its table restores without it.
  store.set('draft:brief', JSON.stringify({brief: TEXT, type: 'residential', w: '20', d: '25', levels: '3',
    rows: [{metric: 'accepted_room_finding', role: 'bedroom', expected: '1'}, {metric: 'stated_room_size_m', role: 'kitchen', expected: '3.5 × 3'}]}));
  editor.fill(null);
  assert.deepEqual(table(), [['stated_room_size_m', 'kitchen', '3.5 × 3']]);
  assert.doesNotThrow(() => editor.program(), 'before: «نوع المتطلب غير مدعوم.»');
});

await check('a design read off an uploaded drawing reopens with the owner\'s rows only, not the sizes read for that version', () => {
  // Live QA 2026-12-11, project «رفع-مخطط-صورة»: the version's ten sizes read off the drawing
  // (acs_room_dimensions.drawn_row: no role) filled the table as «مقاس غرفة النوم», and
  // «غرفة الغسيل 2 × 3» beside «منور 2 × 3» refused «التالي»: «تكرار في مقاس غرفة النوم 2 × 3. احذف أحد السطرين.»
  const drawnSource = readFileSync(path.join(ROOT, 'acs_room_dimensions.py'), 'utf8').match(/^DRAWN_SOURCE = "([^"]+)"/m)[1];
  const drawn = (id, name, label) => ({id, metric: 'stated_room_size_m', source: 'inferred', source_id: drawnSource, confirmed: true,
    evidence: 'مكتوب على مخططك: ' + name + ' 2 × 3', expected: 6, label, shown: '2 × 3 م صافيًا', room_id: id, sides: [2, 3],
    count: 1, basis: 'clear', proposed: [1.8, 3]});
  const requirements = [
    {id: 'brief-0', metric: 'site_width_m', expected: 20, source: 'inferred', source_id: 'brief:text', evidence: 'أرض 20 × 25 م', confirmed: true},
    {id: 'brief-1', metric: 'site_depth_m', expected: 25, source: 'inferred', source_id: 'brief:text', evidence: 'أرض 20 × 25 م', confirmed: true},
    {id: 'brief-2', metric: 'level_count', expected: 3, source: 'requested', source_id: 'brief:form', evidence: 'عدد الأدوار: 3', confirmed: true},
    {id: 'read-size', metric: 'stated_room_size_m', role: 'kitchen', family: 'kitchen', sides: [3.5, 3], basis: 'clear', count: 1,
     expected: 10.5, source: 'requested', source_id: 'brief:text', evidence: 'مطبخ 3.5 × 3', confirmed: true},
    drawn('drawn-room-size-m', 'غسيل', 'مقاس غرفة الغسيل'), drawn('drawn-room-size-m-2', 'منور', 'مقاس «منور»')];
  store.clear();
  editor.fill({brief: TEXT, requirements});
  assert.deepEqual(table(), [['stated_room_size_m', 'kitchen', '3.5 × 3']], 'before: two more rows «bedroom 2 × 3»');
  assert.equal(String($('cwLevels').value), '3');
  const p = editor.program();
  assert.ok(!p.requirements.some(r => r.source_id === drawnSource), 'the next design reads the drawing again');
  assert.deepEqual(p.requirements.filter(r => r.metric === 'stated_room_size_m').map(r => [r.role, r.sides]), [['kitchen', [3.5, 3]]]);
  assert.deepEqual(errors, []);
});

await check('the shipped step-١ submit asks where the parking goes before any card counts the flats (A-2)', () => {
  const source = readFileSync(path.join(ROOT, 'public/app/ui/connected-workspace.mjs'), 'utf8');
  const start = source.indexOf("$('cwBriefForm').addEventListener('submit'");
  const submit = source.slice(start, source.indexOf('\n  const designer=', start));
  const ask = submit.indexOf('plotRules?.question?.()');
  assert.ok(ask > 0, 'the question is asked');
  assert.ok(ask < submit.indexOf('residentialOptions.prepare(') && ask < submit.indexOf('step(2'), 'before the cards and step ٢');
  assert.match(submit, /if\(asked\)\{backToPlot\(\);status\(asked,true\);return;\}/);
});

await check('round 3 (L3-14): a flat\'s clause whose every number is read is not asked about, before or after its values are used', () => {
  // «أسئلة قبل التصميم» kept «العدد في «كل شقة 3 غرف نوم و3 دورات مياه…» لدور أو لشقة، لا للمبنى كله…»
  // beside «شقتان في كل دور؛ الإجمالي 6 شقق», with the flat's bedrooms and bathrooms filled from it.
  const LIVE = 'عمارة سكنية في الرياض على أرض 20 × 25 م، الشارع جنوب، ثلاثة أدوار، شقتان في كل دور، '
    + 'كل شقة 3 غرف نوم و3 دورات مياه وصالة 5 × 4 ومطبخ 3.5 × 3، مواقف في القبو';
  const read = analyzeBrief(LIVE);
  assert.deepEqual(read.questions, []);
  assert.deepEqual(read.candidates.filter(c => c.metric === 'room_count_per_unit').map(c => [c.role, c.expected]), [['bedroom', 3], ['bathroom', 3]]);
  store.clear(); editor.fill(null);
  for (const id of ['cwWidth', 'cwDepth', 'cwLevels', 'cwUnits', 'cwBedrooms', 'cwBathrooms']) $(id).value = '';
  $('cwBrief').value = LIVE;
  $('cwReadBrief').click();
  $('cwUseAllBrief').click();
  assert.deepEqual(['cwWidth', 'cwDepth', 'cwLevels', 'cwUnits', 'cwUnitsScope', 'cwBedrooms', 'cwBathrooms'].map(id => String($(id).value)),
    ['20', '25', '3', '2', 'per_level', '3', '3']);
  assert.deepEqual(asked(), ['عرض المبنى وعمقه اختياريان: إن تركتهما فارغين فسيُرسم المبنى داخل حدود الارتدادات.']);
  // A number of the flat's clause that is not read is still asked about.
  assert.equal(analyzeBrief('كل شقة 3 غرف نوم و3 دورات مياه ومخزن 2').questions.length, 1);
  assert.equal(analyzeBrief('في كل دور ٣ غرف نوم').questions.length, 1);
});

await check('round 4 (L4-6): the requirement list names each type plainly and offers what fits the building type', () => {
  // files/d1-desktop-in.out: «stated_room_size_m · متطلب محفوظ» beside «مقاس غرفة صافٍ», and «عدد الأرصفة»,
  // «أقل عدد أرصفة», «أقل عدد مجموعات رفوف», «تجهيز/استلام/شحن» in the apartment project «إطلاق4-شقق».
  store.clear(); $('cwType').value = 'residential';
  editor.fill({brief: TEXT, requirements: [
    {id: 'brief-3', metric: 'stated_room_size_m', role: 'living', family: 'living', sides: [5, 4], basis: 'clear', count: 6, per_unit: 1,
     expected: 20, source: 'requested', source_id: 'brief:text', evidence: 'وصالة 5 × 4', confirmed: true},
    {id: 'brief-4', metric: 'stated_room_size_m', role: 'kitchen', family: 'kitchen', sides: [3.5, 3], basis: 'clear', count: 6, per_unit: 1,
     expected: 10.5, source: 'requested', source_id: 'brief:text', evidence: 'ومطبخ 3.5 × 3', confirmed: true}]});
  const rows = [...$('cwRequirements').children];
  assert.equal(rows.length, 2);
  const options = select => select.children.map(o => [o.value, o.textContent]);
  for (const row of rows) {
    const [metric, use] = [row.children[0].children[0], row.children[1].children[0]];
    const listed = options(metric);
    assert.equal(listed.filter(([value]) => value === 'stated_room_size_m').length, 1, JSON.stringify(listed));
    assert.ok(listed.every(([value, text]) => /[\u0600-\u06FF]/.test(text) && !text.includes(value)), 'plain names only: ' + JSON.stringify(listed));
    assert.ok(!listed.some(([value]) => ['dock_count', 'min_dock_count', 'min_rack_group_count'].includes(value)), 'no warehouse items: ' + JSON.stringify(listed));
    assert.ok(listed.some(([value]) => value === 'unit_count_per_level'));
    assert.ok(!options(use).some(([value]) => ['staging', 'receiving', 'shipping'].includes(value)), JSON.stringify(options(use)));
    assert.equal(metric.value, 'stated_room_size_m');
  }
  assert.deepEqual(table(), [['stated_room_size_m', 'living', '5 × 4'], ['stated_room_size_m', 'kitchen', '3.5 × 3']]);
  // A warehouse lists docks and racks, not flats; a row keeps its own saved value.
  $('cwType').value = 'warehouse'; $('cwType').dispatchEvent(new Event('change', {bubbles: true}));
  const [metric, use] = [rows[0].children[0].children[0], rows[0].children[1].children[0]];
  assert.ok(options(metric).some(([value]) => value === 'min_rack_group_count'));
  assert.ok(!options(metric).some(([value]) => ['unit_count', 'unit_count_per_level', 'room_count_per_unit'].includes(value)));
  // FE-5 (2026-12-08): a size row names a room a warehouse has; its zones stay on a count row.
  // Before, this size row offered «تجهيز/استلام/شحن…», which no size can name.
  // Live QA 2026-12-10 (H2): a warehouse's staff rest room has a stated size too («غرفة استراحة 5 × 4 م»).
  assert.deepEqual(options(use).map(([value]) => value), ['office', 'bathroom', 'kitchen', 'rest_room', 'living']);
  assert.deepEqual([metric.value, use.value], ['stated_room_size_m', 'living'], 'his saved row is kept');
  metric.value = 'room_count'; metric.dispatchEvent(new Event('change', {bubbles: true}));
  assert.ok(options(use).some(([value]) => value === 'staging'));
  metric.value = 'stated_room_size_m'; metric.dispatchEvent(new Event('change', {bubbles: true}));
  assert.deepEqual([metric.value, use.value], ['stated_room_size_m', 'living'], 'still his saved row');
  $('cwType').value = 'residential'; $('cwType').dispatchEvent(new Event('change', {bubbles: true}));
  assert.ok(!options(metric).some(([value]) => value === 'dock_count'));
});

await check('FE-5: a warehouse office typed as «6 × 5» is a size row; «التالي» is not stopped by a house\'s words', () => {
  // Engineer review 2026-12-08: «6 × 5» for the warehouse office stopped «التالي» with
  // «اختر نوع الغرفة لمقاسها (غرفة نوم، صالة، مطبخ…)».
  const options = select => select.children.map(o => [o.value, o.textContent]);
  store.clear(); editor.fill(null);
  $('cwType').value = 'warehouse'; $('cwType').dispatchEvent(new Event('change', {bubbles: true}));
  $('cwRequirements').replaceChildren();
  $('cwBrief').value = 'مستودع تخزين على أرض 60 × 70 م، دور واحد، فيه مكتب ودورتا مياه';
  $('cwWidth').value = '60'; $('cwDepth').value = '70'; $('cwLevels').value = '1';
  $('cwAddRequirement').click();
  const row = $('cwRequirements').children[0];
  const [metric, use, value] = [row.children[0].children[0], row.children[1].children[0], row.querySelector('[data-value]')];
  assert.equal(use.value, 'storage', 'a new warehouse row counts its storage');
  metric.value = 'stated_room_size_m'; metric.dispatchEvent(new Event('change', {bubbles: true}));
  // Live QA 2026-12-10 (H2): the staff rest room is a warehouse room with a size of its own.
  assert.deepEqual(options(use), [['office', 'مكتب'], ['bathroom', 'دورة مياه'], ['kitchen', 'مطبخ'], ['rest_room', 'غرفة استراحة']]);
  assert.equal(use.value, 'office', 'the warehouse\'s own room first');
  value.value = '6 × 5';
  // FV-1: «دورتا مياه» are two WCs the brief states. «التالي» names them, not a house's rooms;
  // once the owner adds their row, the office's size is a size row.
  assert.throws(() => editor.program(), /^Error: ورد متطلب دورات المياه في الوصف\. أضفه إلى البرنامج قبل التأكيد\.$/);
  $('cwAddRequirement').click();
  const wc = $('cwRequirements').children[1];
  const [wcMetric, wcUse, wcValue] = [wc.children[0].children[0], wc.children[1].children[0], wc.querySelector('[data-value]')];
  wcMetric.value = 'room_count'; wcMetric.dispatchEvent(new Event('change', {bubbles: true}));
  assert.ok(options(wcUse).some(([role]) => role === 'bathroom'), 'a warehouse counts its WCs');
  wcUse.value = 'bathroom'; wcUse.dispatchEvent(new Event('change', {bubbles: true}));
  wcValue.value = '2';
  assert.deepEqual(editor.program().requirements.filter(r => r.metric === 'room_count').map(r => [r.role, r.expected]), [['bathroom', 2]]);
  const sized = editor.program().requirements.filter(r => r.metric === 'stated_room_size_m');
  assert.deepEqual(sized.map(r => [r.role, r.family, r.sides, r.basis]), [['office', 'office', [6, 5], 'clear']]);
  assert.match(sized[0].evidence, /^مقاس المكتب/);
  // A WC's size too; a kind the type has no size for is refused in the type's own words.
  const wcs = {metric: 'room_count', role: 'bathroom', expected: '2'};
  const form = rows => ({brief: $('cwBrief').value, type: 'warehouse', width: '60', depth: '70', levels: '1', rows: [wcs, ...rows]});
  assert.equal(buildBriefProgram(form([{metric: 'stated_room_size_m', role: 'bathroom', expected: '2 × 3'}]))
    .requirements.find(r => r.metric === 'stated_room_size_m').family, 'bathroom');
  assert.throws(() => buildBriefProgram(form([{metric: 'stated_room_size_m', role: 'storage', expected: '6 × 5'}])),
    /^Error: اختر نوع الغرفة لمقاسها \(مكتب، دورة مياه، مطبخ\)\.$/);
  assert.throws(() => buildBriefProgram({...form([{metric: 'stated_room_size_m', role: 'stairs', expected: '5 × 4'}]), type: 'residential'}),
    /\(غرفة نوم، صالة، مطبخ…\)/);
  // The server admits the row and holds the design to it (acs_brief_check: the office family).
  const out = spawnSync('python3', ['-c', 'import sys,json;sys.path.insert(0,' + JSON.stringify(ROOT) + ');import acs_workspace_service as S;'
    + 'import acs_brief_check as B;r=json.load(sys.stdin);'
    + 'm={"site":{"w":60,"d":70},"wall_t":0.2,"levels":[{"id":"L0","index":0,"template":"g","elevation":0}],'
    + '"floors":{"g":{"rooms":[{"id":"o","role":"office","name":"مكتب","rect":[0,0,6.2,5.2]}]}}};'
    + 'print(json.dumps([S._size_row_valid(r),B._measure(m,dict(r,family="office"),set(),"")[0]]))'],
    {input: JSON.stringify(sized[0]), encoding: 'utf8', cwd: ROOT});
  assert.equal(out.status, 0, out.stderr);
  assert.deepEqual(JSON.parse(out.stdout), [true, 'ok']);
  $('cwRequirements').replaceChildren();
  $('cwType').value = 'residential'; $('cwType').dispatchEvent(new Event('change', {bubbles: true}));
  assert.deepEqual(errors, []);
});

await check('QA17 C: a warehouse keeps its own footprint as well as the lot after use-all and restore', () => {
  store.clear(); editor.fill(null);
  $('cwType').value = 'warehouse'; $('cwType').dispatchEvent(new Event('change', {bubbles:true}));
  $('cwBrief').value = 'مستودع قطع غيار في الرياض على أرض 60 × 80 م، عرض المبنى 40 م وعمقه 54 م، دور واحد بارتفاع صاف 9 م.';
  $('cwBrief').dispatchEvent(new Event('input', {bubbles:true}));
  $('cwReadBrief').click();
  $('cwUseAllBrief').click();
  for(const restore of [false,true]){
    if(restore)editor.fill(null);
    assert.equal($('cwBuildingFields').hidden,false);
    const metrics=Object.fromEntries(editor.program().requirements.map(r=>[r.metric,r.expected]));
    assert.deepEqual([metrics.site_width_m,metrics.site_depth_m,metrics.building_width_m,metrics.building_depth_m,metrics.level_count],[60,80,40,54,1]);
  }
  assert.deepEqual(errors, []);
});


await check('Clarify a new free-text brief without changing it until a choice is made',()=>{
  const field=$('cwBrief'), panel=$('cwClarifications');
  function type(text){field.value=text;field.dispatchEvent(new Event('input',{bubbles:true}));$('cwReadBrief').click();}
  const card=id=>panel.querySelector('[data-question="'+id+'"]');
  const dialog=panel.querySelector('dialog');
  function open(){ panel.querySelector('.cw-ask-start').click();assert.ok(dialog.open); }
  function pick(label){
    const b=[...dialog.walk()].find(n=>n.tagName==='BUTTON' && n._text===label);
    assert.ok(b,label+' in '+dialog.textContent);b.click();
    assert.ok([...dialog.walk()].filter(n=>n.dataset.question).length<=1);
  }
  // skips what is still open, up to the question named (or to the summary)
  function skipTo(id){
    while(!(id&&card(id))){
      const skip=[...dialog.walk()].find(n=>n.tagName==='BUTTON'&&n._text==='تخطّي');
      if(!skip)break;
      skip.click();
    }
  }
  const words='فيلا بمجلس وغرفة طعام ومطبخ';
  type(words);
  assert.equal(field.value,words);
  assert.equal(panel.hidden,false);assert.ok(!dialog.open);
  // The land, the street, the storeys and the bedrooms come first; each may be skipped.
  $('cwWidth').value='20';$('cwDepth').value='25';$('cwLevels').value='';
  type(words+' ');open();assert.ok(card('streetSide'),'the land in the boxes is not asked for again');pick('×');
  $('cwWidth').value=$('cwDepth').value='';
  type(words);open();
  for(const id of ['dimensionScope','streetSide','villaLevels','villaBedrooms']){assert.ok(card(id),id);pick('تخطّي');}
  assert.ok(card('dining'));
  pick('الضيوف');
  assert.ok(field.value.startsWith(words)&&!field.value.includes('باب مباشر'));
  pick('باب مباشر');
  assert.match(field.value,/باب مباشر/);
  pick('السابق');pick('السابق');pick('العائلة فقط');
  assert.doesNotMatch(field.value,/باب مباشر|للضيوف/);
  assert.equal(card('route'),null);assert.ok(card('boundary'));
  pick('سور وبوابات');
  assert.match(field.value,/سورًا/);
  pick('تخطّي');pick('تخطّي');pick('واحدة');
  assert.match(field.value,/بوابة سيارات واحدة/);
  pick('السابق');pick('السابق');pick('السابق');pick('السابق');pick('بدون سور');
  assert.doesNotMatch(field.value,/بوابة|سورًا/);
  assert.equal(card('cars'),null);
  assert.ok(dialog.textContent.includes('موجز التصميم'));pick('تم');
  const saved=JSON.parse(store.get('draft:brief'));
  assert.equal(saved.brief,field.value);
  assert.equal(saved.decisions.original,words);
  assert.match(saved.decisions.history.at(-1).previous,/سورًا/);
  editor.fill(null);open();skipTo();assert.ok(dialog.textContent.includes('بدون سور'));pick('تم');
  type('مجلس وغرفة طعام للعائلة فقط');open();assert.equal(card('dining'),null);pick('تم');
  type('مستودع للاستلام والشحن');open();skipTo('docks');pick('مشتركان');
  assert.ok(field.value.includes('ساحة مشتركة'));
  pick('بدون سور');assert.match(field.value,/بدون سور/);pick('تم');
  type('فيلا بسور خارجي');open();skipTo('height');assert.equal(card('boundary'),null);assert.ok(card('height'));pick('×');
  $('cwUnits').value='';type('عمارة ٣ أدوار فيها ٦ شقق');
  // A full design says the open question and may start all the same: listed, nothing opened.
  assert.deepEqual(editor.doubts(),['6 شقق للمبنى كله أو لكل دور؟']);assert.ok(!dialog.open);
  assert.throws(()=>editor.checkDesign(),/نطاق العدد/);
  assert.ok(dialog.open);assert.ok(!dialog.textContent.includes('تخطّي'));
  assert.match(card('scope').textContent,/18 شقة/);
  pick('كل دور');assert.equal($('cwUnits').value,'6');assert.equal($('cwUnitsScope').value,'per_level');
  pick('السابق');assert.match(card('scope').textContent,/6 شقق/);pick('المبنى كله');
  assert.equal($('cwUnitsScope').value,'total');
  assert.doesNotMatch(field.value,/لكل دور/);skipTo();pick('تم');editor.checkDesign();assert.deepEqual(editor.doubts(),[]);
  $('cwLevels').value='';
  type('أرض ٢٠ في ٢٥ أبي عليها فيلا');open();
  assert.ok(card('dimensionScope'));pick('نعم، بالمتر');
  skipTo('villaLevels');pick('دوران');pick('٤ غرف نوم');assert.ok(card('majlis'));skipTo('boundary');pick('تخطّي');pick('تم');
  open();assert.match(dialog.textContent,/موجز التصميم/);pick('تم');
  assert.doesNotMatch(field.value,/حدود الأرض:/);
  type(field.value+'\nوأبي مطبخ صافي ٥ × ٤ م');
  open();skipTo('boundary');assert.ok(card('boundary'));pick('تخطّي');pick('تم');
  type(field.value.replace('٢٠ في ٢٥','٣٠ في ٢٥'));
  assert.throws(()=>editor.checkDesign(),/قرار سابق/);
  assert.match(editor.doubts().join(),/قرار سابق/);
  const clear=[...panel.walk()].find(n=>n.tagName==='BUTTON' && n._text==='حذف القرار السابق');
  clear.click();
  assert.doesNotMatch(field.value,/نطاق القياس:/);assert.match(field.value,/مطبخ صافي/);
  open();pick('نعم، بالمتر');assert.match(field.value,/الأرض 30 × 25 م/);pick('×');
});

await check('Household handoff asks only remaining questions and requires consent for updated totals',async()=>{
  const {installDecisions}=await import('../../public/app/ui/brief-decisions.mjs');
  const {splitDecisions}=await import('../../public/app/core/brief-decisions.mjs');
  const brief='فيلا على أرض ٢٠×٢٥ م، الشارع شرق، دوران، أنا وزوجتي وولدين وبنت';
  function mount(text,guest){
    const panel=new El('section'),field=new El('textarea');
    field.value=text;
    const decisions=installDecisions(panel,field,{guest});
    decisions.render();
    const dialog=panel.querySelector('dialog');
    function press(label){
      const button=[...dialog.walk()].find(n=>n.tagName==='BUTTON'&&n._text===label);
      assert.ok(button,label+' in '+dialog.textContent);
      button.click();
    }
    function survey(overnight){
      panel.querySelector('.cw-family-start').click();
      press('متابعة');
      press('غرفة مشتركة للبالغين');
      press('غرفة للأولاد وأخرى للبنات، سرير لكل طفل');
      press('غرفة في الدور الأرضي قرب حمام مهيأ مع وصول دون درجات');
      press(overnight?'غرفة مستقلة قريبة من المدخل':'زيارات نهارية فقط بلا مبيت');
      press('ممر خاص يربط غرف الأسرة بحمام قريب بعيدًا عن مسار الضيوف');
    }
    return {dialog,press,survey,field,launch:panel.querySelector('.cw-ask-start'),check:decisions.check};
  }
  const prior=globalThis.window;
  globalThis.window={history:{state:null,replaceState(){}},addEventListener(){}};
  try{
    const guest=mount(brief,true);
    guest.survey(true);
    assert.equal(guest.field.value,brief);
    guest.press('اعتمد التوزيع والإجمالي');
    assert.match(guest.launch.textContent,/٣$/);
    assert.match(guest.dialog.textContent,/السؤال ١ من ٣/);
    guest.press('20 م');
    assert.notEqual(guest.dialog.querySelector('[data-question="majlis"]'),null);
    guest.press('بدون مجلس');
    assert.match(guest.dialog.textContent,/السؤال ٣ من ٣/);
    assert.notEqual(guest.dialog.querySelector('[data-question="boundary"]'),null);
    guest.press('السابق');guest.press('التالي');
    guest.press('بدون سور');
    assert.match(guest.dialog.textContent,/موجز التصميم/);
    guest.press('مراجعة الأسئلة من البداية');guest.press('التالي');
    assert.ok(guest.dialog.querySelector('[data-question="villaBedrooms"]'));
    assert.match(guest.dialog.textContent,/السؤال ٢ من ٤/);
    guest.press('×');

    // Handoff and draft recovery carry plain text, never the in-memory history.
    const member=mount(guest.field.value,false);
    member.survey(false);
    assert.match(member.dialog.textContent,/من ٥ إلى ٤/);
    member.press('×');
    assert.equal(member.field.value,guest.field.value);
    member.survey(false);member.press('حدّث الإجمالي إلى ٤');
    assert.match(member.field.value,/إجمالي غرف النوم: 4 غرف نوم\./);
    member.press('تم');
    member.survey(true);member.press('حدّث الإجمالي إلى ٥');
    assert.match(member.field.value,/إجمالي غرف النوم: 5 غرف نوم\./);
    assert.equal(splitDecisions(member.field.value).original,brief);
    assert.equal(splitDecisions(member.field.value).repeated.size,0);
    member.press('تم');member.check();

    // Explicit selection in the full review pins even the same number.
    member.launch.click();member.press('مراجعة الأسئلة من البداية');member.press('التالي');
    member.press('٥ غرف نوم');member.press('×');
    assert.equal(splitDecisions(member.field.value).answers.has('bedroomBasis'),false);
    member.survey(false);
    assert.doesNotMatch(member.dialog.textContent,/حدّث الإجمالي/);
    member.press('اعتمد التفضيلات');
    assert.match(member.field.value,/إجمالي غرف النوم: 5 غرف نوم\./);
    const pinned=mount(brief+'، ٤ غرف نوم',false);
    pinned.survey(true);
    assert.match(pinned.dialog.textContent,/العدد المحدد ٤/);
    assert.doesNotMatch(pinned.dialog.textContent,/حدّث الإجمالي/);
    assert.equal(pinned.field.value,brief+'، ٤ غرف نوم');
    const edited=mount(guest.field.value.replace('5 غرف نوم','٣ غرف نوم'),false);
    assert.throws(()=>edited.check(),/العدد المحدد ٣/);
  }finally{
    if(prior===undefined)delete globalThis.window;else globalThis.window=prior;
  }
});
await check('a new description after a ready design takes none of the ready design\'s sizes (24 Dec 2026)', () => {
  // A customer opened a ready design (20 × 25 m, three storeys), wrote another description in its
  // place, and the designer got «عرض الموقع (م): 20»، «عمق الموقع (م): 25»، «عدد الأدوار: 3» as typed.
  const READY = 'أبغى عمارة سكنية. عرض الأرض ٢٠ متر وعمق الأرض ٢٥ متر. عدد الأدوار ٣ شاملة الأرضي.';
  const row = (metric, expected, evidence, source_id = 'brief:text') => ({id: 'stated-' + metric, metric, expected, source: 'requested', source_id, evidence, confirmed: true});
  const requirements = [row('site_width_m', 20, 'عرض الأرض ٢٠ متر'), row('site_depth_m', 25, 'عمق الأرض ٢٥ متر'), row('level_count', 3, 'عدد الأدوار ٣')];
  const boxes = () => ['cwWidth', 'cwDepth', 'cwLevels'].map(id => String($(id).value));
  const write = text => { $('cwBrief').value = text; $('cwBriefForm').dispatchEvent({type: 'input', target: $('cwBrief')}); };
  const OWN = 'أريد مبنى سكني استثماري. مساحة الأرض 300 متر مربع، وأربعة أدوار.';
  store.clear();
  editor.fill({brief: READY, requirements});
  assert.deepEqual(boxes(), ['20', '25', '3'], 'the ready design\'s own words fill the boxes');
  write(OWN);
  assert.deepEqual(boxes(), ['', '', '4'], 'before: 20, 25, 3');
  assert.deepEqual(editor.stated(OWN, true).requirements.map(r => [r.metric, r.expected, r.source_id]), [['level_count', 4, 'brief:text']]);
  // The same after the page is opened again, and a number typed since then is his.
  editor.fill({brief: READY, requirements});
  assert.deepEqual(boxes(), ['', '', '4']);
  $('cwWidth').value = '20'; $('cwBriefForm').dispatchEvent({type: 'input', target: $('cwWidth')});
  editor.fill({brief: READY, requirements});
  write(OWN + ' واجهة عصرية.');
  assert.deepEqual(boxes(), ['20', '', '4']);
  // Checker, 25 Dec: typed and then folded away, a box his words overrule is named, not only dropped;
  // one they do not speak of is sent, and one that says the same has nothing to say.
  for (const [id, value] of [['cwLevels', '٣'], ['cwWidth', '22'], ['cwDepth', '30']]) {
    $(id).value = value; $('cwBriefForm').dispatchEvent({type: 'input', target: $(id)});
  }
  const folded = editor.stated('فيلا دورين على أرض عرضها 20 م وعمقها 30 م.', false);
  assert.deepEqual(folded.left, ['عرض الموقع (م)', 'عدد الأدوار']);
  assert.deepEqual(folded.requirements.map(r => r.expected), [20, 30, 2]);
  assert.deepEqual([editor.stated('فيلا دورين.', false).left, editor.stated('فيلا دورين.', false).requirements.map(r => r.expected)], [['عدد الأدوار'], [22, 30, 2]]);
  assert.deepEqual(editor.stated(OWN, true, []).left, []);
  // A small edit that keeps the plot's words keeps the boxes; so does «أرض 20 × 25 م».
  store.clear(); editor.fill({brief: READY, requirements}); write(READY + ' مع مصعد.');
  assert.deepEqual(boxes(), ['20', '25', '3']);
  store.clear();
  const crossed = [{...row('site_width_m', 20, 'أرض 20 × 25 م'), source: 'inferred'}, {...row('site_depth_m', 25, 'أرض 20 × 25 م'), source: 'inferred'}];
  $('cwLevels').value = '';
  editor.fill({brief: 'عمارة على أرض 20 × 25 م', requirements: crossed}); write('عمارة حديثة على أرض 20 × 25 م');
  assert.deepEqual(boxes(), ['20', '25', '']);
  write('عمارة حديثة على أرض 15 × 30 م');
  assert.deepEqual(boxes(), ['', '', '']);
  // What was typed in the boxes for an earlier version stays typed.
  store.clear(); editor.fill({brief: 'عمارة سكنية', requirements: [row('site_width_m', 20, 'عرض الموقع (م): 20', 'brief:form')]}); write(OWN);
  assert.equal(boxes()[0], '20');
  // A draft kept by the page before this fix: the ready design's sizes beside his own description.
  store.set('draft:brief', JSON.stringify({brief: OWN, type: 'residential', w: '20', d: '25', levels: '3', starterFields: [], rows: []}));
  editor.fill({brief: READY, requirements});
  assert.deepEqual(boxes(), ['', '', '4']);
  store.clear();
});

// «فهمنا من وصفك»: the version is saved with the sentences of what he changed on the list after his words, and
// with rows read from them by an AI. Brief and rows are what the server's read_start gives.
await check('a version designed from the list gives back his own words, and boxes that follow them', async () => {
  const {ownerText} = await import('../../public/app/ui/brief-review.mjs');
  const HIS = 'فيلا دورين على ارض ٢٠ في ٢٥\nابي تنور، وما نبي قبو. بيتنا الحالي فيه مسبح';
  const saved = HIS + '\nتصحيح مني: بلا تنور\nتوضيح مني: 4 غرف نوم\nلا أقصد: بلا قبو';
  const level = {id: 'read-1', metric: 'level_count', expected: 2, source: 'requested', source_id: 'brief:read', read_by: 'brief:read', evidence: 'دورين', confirmed: true};
  const write = text => { $('cwBrief').value = text; $('cwBriefForm').dispatchEvent({type: 'input', target: $('cwBrief')}); };
  store.clear();
  editor.fill({brief: saved, requirements: [level]});
  assert.equal($('cwBrief').value, HIS, 'the old numbers would be read beside the corrections, and the corrections as his words');
  assert.equal(String($('cwLevels').value), '2');
  write('فيلا ثلاثة أدوار على أرض أخرى');
  assert.equal(String($('cwLevels').value), '3', 'a number read from the words of the version before is not one he typed');
  // what he settled on the list is his: it stays, as a number typed in the box does
  store.clear();
  editor.fill({brief: HIS + '\nتصحيح مني: 3 أدوار', requirements: [{...level, expected: 3, source_id: 'brief:form', evidence: 'تصحيح مني: 3 أدوار'}]});
  assert.deepEqual([$('cwBrief').value, String($('cwLevels').value)], [HIS, '3']);
  write(HIS + ' ومصعد');
  assert.equal(String($('cwLevels').value), '3');
  // a version without the list: a line of his that reads like one of them is his own, and comes back as he wrote it
  const own = {...level, source_id: 'brief:text'}; delete own.read_by;
  store.clear();
  editor.fill({brief: saved, requirements: [own]});
  assert.equal($('cwBrief').value, saved);
  assert.equal(ownerText(saved), saved);
  // a decision of his in the review is written after them; on a version without the list it stays as it is today
  const decided = '\nقرار المالك في المراجعة (بدل دوران): عدد الأدوار: 3';
  assert.equal(ownerText(saved + decided, true), HIS);
  assert.equal(ownerText(HIS + decided, true), HIS + decided);
  // only the lines at the end, only as ACS writes them, and never the whole text
  for (const text of ['تصحيح مني: بلا تنور', 'لا أقصد: القبو\nأقصد الملحق', 'فيلا\nلا أقصد قبوًا كاملًا', HIS + '\n', HIS]) assert.equal(ownerText(text, true), text);
  assert.equal(ownerText('\n'.repeat(20000) + 'فيلا\nلا أقصد: قبو', true), '\n'.repeat(20000) + 'فيلا');
  store.clear();
});

await check('two things that may not hold together are brought up once at a start, with «كلاهما صحيح», and never stop him',async()=>{
  const {installDecisions}=await import('../../public/app/ui/brief-decisions.mjs');
  const prior=globalThis.window;
  globalThis.window={history:{state:null,replaceState(){}},addEventListener(){}};
  try{
    // the member's quick generation gives a list to keep doubts in, the visitor's page does not
    for(const guest of [true,false]){
      const mount=text=>{
        const panel=new El('section'),field=new El('textarea');field.value=text;
        const decisions=installDecisions(panel,field,{guest});decisions.render();
        const dialog=panel.querySelector('dialog');
        return {field,dialog,decisions,press:label=>[...dialog.walk()].find(n=>n.tagName==='BUTTON'&&n._text===label).click(),
          start:()=>{const doubts=guest?null:[];decisions.check({quick:true,doubts});return doubts;}};
      };
      const said='عمارة سكنية ٣ أدوار على أرض ٣٠ في ٣٥ متر، شقتان في كل دور، مع مسبح ومصعد. ما أبي مسبح',label='كتبت «ما أبي مسبح» و«مسبح». أيهما تريد؟';
      const left=mount(said);
      assert.throws(left.start,/ما أبي مسبح/);
      assert.ok(left.dialog.open&&left.dialog.querySelector('[data-question="clash"]'));
      left.dialog.close();
      assert.deepEqual(left.start(),guest?null:[label],'he left it open: the next press goes on, and the confirmation says it');
      const kept=mount(said);
      assert.throws(kept.start,/ما أبي مسبح/);
      kept.press('كلاهما صحيح');
      assert.deepEqual([kept.field.value,kept.start(),kept.decisions.doubts()],[said,guest?null:[],[]]);
      const chosen=mount(said);
      assert.throws(chosen.start,/ما أبي مسبح/);
      chosen.press('بدون مسبح');
      assert.equal(chosen.field.value,'عمارة سكنية ٣ أدوار على أرض ٣٠ في ٣٥ متر، شقتان في كل دور، مع مصعد. ما أبي مسبح');
      assert.deepEqual(chosen.start(),guest?null:[]);
      // the outside checker's two: his words tell the two apart, and nothing is asked
      if(!guest)for(const text of ['فيلا دورين على أرض ٢٠ في ٢٥ متر، ٥ غرف نوم، بدون درج في الصالة، الدرج يكون عند المدخل','بيت دور واحد على أرض ٢٠ في ٢٥ متر، ٣ غرف نوم، ونبي درج للدور الثاني نبنيه بعدين'])
        assert.deepEqual(mount(text).start(),guest?null:[],text);
    }
  }finally{globalThis.window=prior;}
});

console.log('QUICKGEN BRIEF: ' + passed + ' passed');
