// Smart brief reading in step 01, without a browser or network: the free
// reader on the owner's real brief, the program checks' parity with the server
// (acs_brief_reader.checks), the field mapping, and the card module wiring on a
// minimal DOM (paid confirmation, one read, poll, editable card, confirm fills
// the existing fields, staleness before generation, fallback to the free reader).
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import {analyzeBrief,buildBriefProgram} from '../../public/app/core/brief-program.mjs';
import {readResidential} from '../../public/app/core/residential-program.mjs';
import {programChecks,programTextChecks,programFields,checkProgram,levelSummary,dwellingLabel} from '../../public/app/core/brief-reader.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const FIX = path.join(ROOT, 'tests/remediation/fixtures/brief_reader');
const BRIEF = readFileSync(path.join(FIX, 'owner_brief.txt'), 'utf8');
const RAW = JSON.parse(readFileSync(path.join(FIX, 'owner_program.json'), 'utf8'));
let passed = 0;
const check = async (name, fn) => { await fn(); passed++; console.log('PASS', name); };
const python = (code, input) => {
  const out = spawnSync('python3', ['-c', 'import sys,json;sys.path.insert(0,' + JSON.stringify(ROOT) + ');' + code],
    {input: JSON.stringify(input), encoding: 'utf8', cwd: ROOT});
  assert.equal(out.status, 0, out.stderr);
  return JSON.parse(out.stdout);
};
// The program as the server returns it (validated, with checks and cannot_do).
const PROGRAM = python('import acs_brief_reader as B;print(json.dumps(B.validate_program(json.load(sys.stdin)),ensure_ascii=False))', RAW);
const copy = v => JSON.parse(JSON.stringify(v));
// One villa over two floors: one unit per floor, a master suite, maid's and driver's rooms.
const room = (role, name, count = 1, extra = {}) => ({role, name, count, width_m: null, depth_m: null, approx: false, ensuite: false, note: null, ...extra});
const VILLA = python('import acs_brief_reader as B;print(json.dumps(B.validate_program(json.load(sys.stdin)),ensure_ascii=False))', {
  ...copy(RAW), building_type: 'villa', city: 'جدة', outdoor: [], other_requests: [],
  site: {width_m: 18, depth_m: 28, area_m2: null, street_sides: ['W'], street_width_m: null, setbacks_m: {N: null, E: null, S: null, W: null},
    footprint: {width_m: null, depth_m: null, position: null}},
  parking: {count: 2, stall_width_m: null, stall_depth_m: null, placement: 'front_setback', note: null},
  levels: [
    {name: 'الدور الأرضي', use: 'residential', note: null, units: [{name: 'الفيلا', bedrooms: null, bathrooms: null, rooms: [
      room('majlis', 'مجلس الرجال'), room('bathroom', 'دورة مياه الضيوف'), room('kitchen', 'المطبخ'), room('maid_room', 'غرفة الخادمة'),
      room('driver_room', 'غرفة السائق'), room('bathroom', 'حمام الخدمة', 2), room('bedroom', 'غرفة نوم الضيوف')]}]},
    {name: 'الدور الأول', use: 'residential', note: null, units: [{name: 'الفيلا', bedrooms: null, bathrooms: null, rooms: [
      room('bedroom', 'غرفة النوم الرئيسية', 1, {ensuite: true}), room('bathroom', 'حمام الرئيسية'), room('bedroom', 'غرف الأبناء', 3),
      room('bathroom', 'حمام مشترك', 2), room('living', 'الصالة العلوية')]}]}]});

await check('free reader: the owner brief now yields plot, depth and floors with exact evidence', () => {
  const a = analyzeBrief(BRIEF);
  // Its room sizes are read as well (owner launch test 2026-12-02, A-1); the plot and floors as before.
  assert.deepEqual(a.candidates.filter(c => c.metric !== 'stated_room_size_m').map(c => [c.metric, c.expected, c.evidence]),
    [['level_count', 3, 'أرضي وأول وثانٍ'], ['site_width_m', 20, 'عرض الواجهة الشمالية ٢٠ م'], ['site_depth_m', 25, 'عمق الأرض ٢٥ م']]);
  // «السفرة ٣ × ٣٫٤» is a dining room's own size since the Saudi dining words (launch batch, 2026-12-08): 13.
  // «ومكتب نحو ٣ × ٣٫٢ م» on the second floor is an office's own size since live QA 2026-12-10 (H2),
  // read like every other «نحو» room size in this brief: 14. «حمام المسبح نحو ١٫٦ × ٢٫٢» is a
  // bathroom's own size since the study corpus (2026-12-10), as «دورة مياه» always was: 15.
  // «- مستودع المؤن ١٫٥ × ١٫٨ م» opens a bulleted line, one room of the list since FB-47: 16.
  assert.equal(a.candidates.filter(c => c.metric === 'stated_room_size_m').length, 16);
  assert.deepEqual(a.candidates.filter(c => c.metric === 'stated_room_size_m' && c.role === 'bathroom').map(c => [c.sides, c.evidence]),
    [[[1.6, 2.2], 'حمام المسبح نحو ١٫٦ × ٢٫٢']]);
  assert.deepEqual(a.candidates.filter(c => c.metric === 'stated_room_size_m' && c.role === 'office').map(c => [c.sides, c.evidence]),
    [[[3, 3.2], 'ومكتب نحو ٣ × ٣٫٢']]);
  for (const c of a.candidates) assert.equal(Array.from(BRIEF).slice(c.source_span.start, c.source_span.end).join(''), c.evidence);
  assert.deepEqual(a.site_area_m2, {value: 500, evidence: 'أرض مستطيلة مساحتها ٥٠٠ م²', matches: true});
  // Two specific questions instead of six generic ones: the approximate block and a per-floor count.
  assert.equal(a.questions.length, 2);
  assert.match(a.questions[0], /^القيمة تقريبية في «- كتلة المبنى: ١٣ × ١٦ م/);
  assert.match(a.questions[1], /لدور أو لشقة، لا للمبنى كله/);
  assert.ok(!a.questions.some(q => q.includes('السفرة') || q.includes('غرفتا الأبناء')), 'room sizes are not requirement questions');
  assert.deepEqual(readResidential(BRIEF), {units: 1, scope: 'per_level', unitEvidence: 'كل دور شقه', street: 'N'});
  const p = buildBriefProgram({brief: BRIEF, type: 'residential', width: '20', depth: '25', levels: '3', rows: []});
  // The Saudi room words (G-33, 2026-12-10): «مع مغاسل» near the majlis is a named space the
  // review now holds on every path. «قبل خصم الجدران والدرج والمصعد والمناور» lists what the
  // block's area leaves out, so its «المناور» asks for no light well.
  assert.deepEqual(p.requirements.map(r => [r.metric, r.expected, r.source_id]),
    [['site_width_m', 20, 'brief:confirmed'], ['site_depth_m', 25, 'brief:confirmed'], ['level_count', 3, 'brief:confirmed'],
     ['stated_space_present', 1, 'brief:text']]);
  assert.deepEqual(p.requirements.filter(r => r.metric === 'stated_space_present').map(r => [r.key, r.label, r.evidence, r.shown]),
    [['basin_room', 'مغاسل', 'مغاسل', 'موجود — 1.5 × 2 م (افتراض — عدّله)']]);
});

await check('free reader: common owner phrasings', () => {
  const read = t => analyzeBrief(t).candidates.map(c => [c.metric, c.expected]);
  assert.deepEqual(read('عمارة أرضي + ٢'), [['level_count', 3]]);
  assert.deepEqual(read('دور أرضي ودور أول ودور ثانٍ'), [['level_count', 3]]);
  assert.deepEqual(read('أرضي وأول أو ثاني'), [], 'an alternative is not a list');
  assert.deepEqual(read('الشقق في الأرضي والأول'), [], 'a reference to floors is not a count');
  assert.deepEqual(read('عرض الأرض ٢٠ م وعمق الأرض ٢٥ م'), [['site_width_m', 20], ['site_depth_m', 25]]);
  assert.deepEqual(read('الأرض عرضها ٢٠ مترًا وعمقها ٢٥ مترا'), [['site_width_m', 20], ['site_depth_m', 25]]);
  assert.deepEqual(read('عرض الأرض ٢٠٫٥ م'), [['site_width_m', 20.5]]);
  assert.deepEqual(read('أرض مساحتها ٥٠٠ م² وعرض الأرض ٢٠ م'), [['site_width_m', 20], ['site_depth_m', 25]], 'area supplies the missing side');
  assert.match(analyzeBrief('أرض مساحتها ٦٠٠ م²؛ عرض الأرض ٢٠ م؛ عمق الأرض ٢٥ م').questions[0], /لا تساوي العرض × العمق/);
  assert.deepEqual(read('عرض الواجهة الشرقية ٢٠ م على الشارع'), [], 'an east frontage is the depth: asked, not guessed');
  assert.match(analyzeBrief('عرض الواجهة الشرقية ٢٠ م على الشارع').questions[0], /عمق الموقع/);
  assert.deepEqual(read('نحو ٣ غرف نوم'), [], 'approximate is not exact');
  assert.equal(readResidential('شقة واحدة في كل دور').units, 1);
  assert.equal(readResidential('الشارع من جهة الغرب').street, 'W');
  assert.equal(readResidential('أرض شمالية').street, 'N');
  assert.equal(readResidential('على شارعين: الشارع الشمالي والشارع الشرقي').street, undefined, 'two streets: the owner picks the primary');
});

await check('program checks match the server for the same programs', () => {
  const variants = [copy(RAW)];
  const a = copy(RAW); a.site.area_m2 = 600; a.site.setbacks_m.E = 4; variants.push(a);
  const b = copy(RAW); b.levels[0].units[0].rooms[0].width_m = 12; b.levels[0].units[0].rooms[0].depth_m = 12; b.levels[2].units[0].bedrooms = 5; variants.push(b);
  const c = copy(RAW); c.site.footprint = {width_m: null, depth_m: null, position: null}; c.site.setbacks_m.S = 10; variants.push(c);
  // B11: a deed's four sides, opposite sides differing (with and without its area), and equal.
  const deed = sides => { const v = copy(RAW); v.site.sides_m = sides; v.site.width_m = Math.min(sides.N, sides.S); v.site.depth_m = Math.min(sides.E, sides.W); return v; };
  const e = deed({N: 18, E: 28, S: 17.5, W: 28.4}); e.site.area_m2 = null; variants.push(e);
  const f = deed({N: 18, E: 28, S: 17.5, W: 28.4}); f.site.area_m2 = 495; variants.push(f);
  variants.push(deed({N: 18, E: 28, S: 18.02, W: 28}));
  const h = deed({N: 20, E: 30, S: 20.5, W: 31}); h.site.area_m2 = null; variants.push(h);   // 20.25 × 30.5 = 617.625: a half
  const server = python('import acs_brief_reader as B\nprint(json.dumps([B.validate_program(p)["checks"] for p in json.load(sys.stdin)],ensure_ascii=False))', variants);
  variants.forEach((v, i) => assert.deepEqual(programChecks(v), server[i], 'variant ' + i));
  assert.equal(server[0].length, 1);
  assert.ok(server[2].some(n => n.code === 'LEVEL_AREA'));
  assert.ok(server[4].some(n => n.code === 'PLOT_NOT_RECTANGLE' && n.message.includes('بمساحة 490 م² من نحو 500.55 م²')), JSON.stringify(server[4]));
  assert.ok(server[5].some(n => n.code === 'PLOT_NOT_RECTANGLE' && n.message.includes('من 495 م²') && n.message.includes('افترضنا الزوايا قائمة')));
  assert.ok(!server[6].some(n => n.code === 'PLOT_NOT_RECTANGLE'), 'opposite sides within 0.05 m are a rectangle');
  assert.ok(server[7].some(n => n.message.includes('من نحو 617.63 م²')), 'a half goes up on both');
});

await check('the reading is held to the brief\'s own sizes as the server holds it (G2)', () => {
  const room = (role, name, w, d) => ({role, name, count: 1, width_m: w, depth_m: d, approx: false, ensuite: false, note: null});
  const changed = copy(PROGRAM); changed.levels[0].units[0].rooms[0].width_m = 5;
  const invented = copy(PROGRAM); invented.levels[2].units[0].rooms.push(room('storage', 'مخزن', 2.5, 2.5));
  const floors = copy(PROGRAM); floors.levels = floors.levels.slice(0, 2);
  floors.levels[0].units[0].rooms = [room('majlis', 'مجلس', 6, 5), room('bedroom', 'غرفة نوم', 4, 4)];
  floors.levels[1].units[0].rooms = [room('living', 'صالة', 4, 4)];
  const FLOORS = 'فيلا\nالدور الأرضي: مجلس 5 في 6 م\nالدور الأول: غرفة نوم 4 × 4 م';
  const cases = [[copy(PROGRAM), BRIEF], [changed, BRIEF], [invented, BRIEF], [floors, FLOORS], [copy(PROGRAM), '']];
  const server = python('import acs_brief_reader as B\nprint(json.dumps([B.text_checks(p, b) for p, b in json.load(sys.stdin)],ensure_ascii=False))', cases);
  cases.forEach(([p, b], i) => assert.deepEqual(programTextChecks(p, b), server[i], 'case ' + i));
  assert.deepEqual(server.map(n => n.map(c => c.code)), [[], ['BRIEF_SIZE_MISSING', 'SIZE_NOT_IN_BRIEF'], ['SIZE_NOT_IN_BRIEF'], ['BRIEF_SIZE_MISSING'], []]);
});

await check('confirmed program maps onto the existing step-01 fields', () => {
  const f = programFields(PROGRAM);
  assert.deepEqual({...f, notes: f.notes.length}, {
    // street2 became streets + streetWidths when a land could front up to four streets (2026-12-08).
    width: 20, depth: 25, levels: 3, buildingWidth: 13, buildingDepth: 16, street: 'N', streets: ['N'], streetWidth: null, streetWidths: {},
    setbacks: {N: 5.5, E: 5.5, S: 3.5, W: 1.5}, units: {units: 1, scope: 'per_level'}, bedrooms: null, bathrooms: null,
    guests: 'suggest', city: 'الرياض', parking: {placement: 'front_setback', count: 2}, landing: true,
    rows: [{metric: 'room_count', role: 'bedroom', expected: 9}, {metric: 'room_count', role: 'bathroom', expected: 9}], notes: 1, villa: null});
  const uniform = copy(PROGRAM); uniform.levels = [uniform.levels[1], copy(uniform.levels[1])];
  const u = programFields(uniform);
  assert.equal(u.bedrooms, 4); assert.equal(u.bathrooms, 3); assert.deepEqual(u.rows, []); assert.equal(u.guests, 'separate');
  const v = programFields(VILLA);
  assert.equal(v.units, null, 'a villa is one dwelling, not a flat count');
  assert.deepEqual(v.rows, [], 'the villa fields carry its program');
  assert.deepEqual(v.villa, {bedrooms: 5, master: 'yes', bathrooms: 6, maid: 'yes', driver: 'yes'});
  assert.deepEqual([v.width, v.depth, v.levels, v.street], [18, 28, 2, 'W']);
  assert.equal(levelSummary(PROGRAM.levels[0]), 'شقة واحدة · 3 غرف نوم · 4 حمامات · 13 بندًا');
  // Final audit FA-17 (apartment p4): a floor of eight items read «8 بندًا»; one bedroom «1 غرف نوم».
  const room = role => ({name: 'x', role, count: 1});
  const floor = (beds, baths, items) => ({units: [{name: 'شقة', rooms: [...Array(beds)].map(() => room('bedroom')).concat([...Array(baths)].map(() => room('bathroom')),
    [...Array(Math.max(0, items - beds - baths))].map(() => room('kitchen')))}]});
  assert.equal(levelSummary(floor(3, 2, 8)), 'شقة واحدة · 3 غرف نوم · حمامان · 8 بنود');
  assert.equal(levelSummary(floor(1, 1, 2)), 'شقة واحدة · غرفة نوم واحدة · حمام واحد · بندان');
  assert.equal(levelSummary(floor(2, 11, 13)), 'شقة واحدة · غرفتا نوم · 11 حمامًا · 13 بندًا');
  assert.equal(levelSummary(floor(0, 0, 1)), 'شقة واحدة · 0 غرف نوم · 0 حمامات · بند واحد');
  const bad = copy(PROGRAM); bad.levels[0].units[0].rooms[0].count = 0;
  assert.throws(() => checkProgram(bad), /العدد من 1 إلى 12/);
  const wide = copy(PROGRAM); wide.site.footprint.width_m = 25;
  assert.throws(() => checkProgram(wide), /كتلة المبنى أكبر من الأرض/);
});

// ── minimal DOM for the step-01 card module ─────────────────────────────────
globalThis.Event = class { constructor(type, o = {}) { this.type = type; this.bubbles = !!o.bubbles; this.stopped = false; } stopPropagation() { this.stopped = true; } };
class El {
  constructor(tag) {
    Object.assign(this, {tagName: tag.toUpperCase(), children: [], parent: null, listeners: {}, attrs: {}, dataset: {}, hidden: false, _text: '',
      value: '', checked: false, className: '', id: '', disabled: false, open: false, type: '', inputMode: ''});
    this.classList = {toggle: (c, on) => { const s = new Set(this.className.split(' ').filter(Boolean)); (on ?? !s.has(c)) ? s.add(c) : s.delete(c); this.className = [...s].join(' '); },
      contains: c => this.className.split(' ').includes(c)};
  }
  get textContent() { return this._text + this.children.map(c => typeof c === 'string' ? c : c.textContent).join(''); }
  set textContent(t) { this._text = String(t); this.children = []; }
  get lastChild() { return this.children[this.children.length - 1]; }
  append(...nodes) { for (const n of nodes) { if (typeof n !== 'string') { n.detach(); n.parent = this; } this.children.push(n); } }
  after(...nodes) { const list = this.parent.children; let i = list.indexOf(this); for (const n of nodes) { n.detach(); n.parent = this.parent; list.splice(++i, 0, n); } }
  detach() { if (this.parent) { this.parent.children.splice(this.parent.children.indexOf(this), 1); this.parent = null; } }
  replaceChildren(...nodes) { this.children = []; this._text = ''; this.append(...nodes); }
  addEventListener(kind, fn) { (this.listeners[kind] ||= []).push(fn); }
  dispatchEvent(event) {
    if (!event.target) event.target = this;
    for (let n = this; n; n = n.parent) { for (const fn of n.listeners[event.type] || []) fn(event); if (!event.bubbles || event.stopped) break; }
  }
  click() { if (!this.disabled) this.dispatchEvent(new Event('click', {bubbles: true})); }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k] ?? null; }
  *walk() { for (const c of this.children) if (typeof c !== 'string') { yield c; yield* c.walk(); } }
  matches(sel) {
    const m = /^([a-z]+)?(?:#([\w-]+))?(?:\.([\w-]+))?(?:\[data-([\w-]+)\])?$/.exec(sel);
    return !!m && (!m[1] || this.tagName === m[1].toUpperCase()) && (!m[2] || this.id === m[2])
      && (!m[3] || this.className.split(' ').includes(m[3])) && (!m[4] || this.dataset[m[4]] !== undefined);
  }
  querySelectorAll(sel) {
    const [first, ...rest] = sel.split(' ');
    let found = [...this.walk()].filter(n => n.matches(first));
    for (const part of rest) found = found.flatMap(n => [...n.walk()].filter(c => c.matches(part)));
    return found;
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  scrollIntoView() {}
}
globalThis.document = {createElement: tag => new El(tag)};
const storage = new Map();
globalThis.localStorage = {getItem: k => storage.get(k) ?? null, setItem: (k, v) => storage.set(k, String(v)), removeItem: k => storage.delete(k)};
const root = new El('section'), form = new El('form'); form.id = 'cwBriefForm'; root.append(form);
const ids = ['cwType', 'cwBrief', 'cwReadBrief', 'cwBriefReview', 'cwWidth', 'cwDepth', 'cwLevels', 'cwBldWidth', 'cwBldDepth', 'cwUnits', 'cwUnitsScope',
  // One «شارع» toggle and width a side and the entrance street (cwPlotStreet2/cwPlotStreetWidth before 2026-12-08).
  'cwBedrooms', 'cwBathrooms', 'cwGuests', 'cwCity', 'cwStreet', ...['N', 'E', 'S', 'W'].flatMap(s => ['cwPlotStreet' + s, 'cwPlotStreetWidth' + s]),
  'cwPlotFront', 'cwPlotSetbackN', 'cwPlotSetbackE',
  'cwPlotSetbackS', 'cwPlotSetbackW', 'cwPlotParking', 'cwPlotParkingCount', 'cwPlotLanding',
  'cwVillaBedrooms', 'cwVillaMaster', 'cwVillaBathrooms', 'cwVillaMaid', 'cwVillaDriver'];
for (const id of ids) { const n = new El(id === 'cwReadBrief' ? 'button' : 'input'); n.id = id; form.append(n); }
const $ = id => root.querySelector('#' + id);
const reset = () => { for (const id of ids) $(id).value = ''; for (const s of ['N', 'E', 'S', 'W']) $('cwPlotStreet' + s).checked = false; $('cwType').value = 'residential'; $('cwStreet').value = 'unknown'; $('cwPlotLanding').checked = false; $('cwBrief').value = BRIEF;
  for (const id of ['cwVillaMaster']) $(id).value = 'yes'; for (const id of ['cwVillaMaid', 'cwVillaDriver']) $(id).value = 'no'; };
reset();
const formEvents = [];
form.addEventListener('input', e => formEvents.push(e.target.id));
let freeReads = 0; $('cwReadBrief').addEventListener('click', () => freeReads++);
const calls = [], confirms = [], used = [];
let answers = [], approve = true;
const api = async body => { calls.push(body); const next = answers.shift(); if (next instanceof Error) throw next; return next; };
const confirmPaid = async (text, go, title) => { confirms.push({text, go, title}); return approve; };
const {createBriefReader} = await import('../../public/app/ui/brief-reader.mjs');
let chosenType = null;   // the type picker's choice (connected-workspace typePick.chosen)
const reader = createBriefReader(root, {api, confirmPaid, briefEditor: {useValues: rows => used.push(...rows)},
  storageKey: () => 'draft:program', jobKey: () => 'job:read', localDraftKeys: () => ['draft:brief'], chosenType: () => chosenType});
const settle = () => new Promise(r => setTimeout(r, 0));
const card = $('cwProgramCard');

await check('the paid read starts only after an explicit confirmation', async () => {
  // Audit AR-01/UXF-05: an AI request, free in the trial, never «مدفوع» while nothing is charged.
  assert.equal($('cwSmartRead').textContent, 'قراءة ذكية بالذكاء الاصطناعي', 'the button says the read is an AI request');
  assert.match($('cwSmartReadNote').textContent, /طلب واحد للذكاء الاصطناعي، مجانًا في الفترة التجريبية، من دقيقة إلى ثلاث دقائق/);
  approve = false; $('cwSmartRead').click(); await settle();
  assert.equal(confirms[0].title, 'قراءة الوصف بالذكاء الاصطناعي؟');
  assert.match(confirms[0].text, /طلب واحد/);
  assert.match(confirms[0].text, /لن تتغير حقولك قبل أن تراجع البطاقة/);
  assert.deepEqual(calls, [], 'cancelled: nothing sent');
  assert.match($('cwProgramStatus').textContent, /لم يُستخدم أي طلب للذكاء الاصطناعي/);
});

await check('one read, polled to a validated program shown in an editable card', async () => {
  approve = true;
  const realTimeout = globalThis.setTimeout;
  let sent;
  // The submission's reply is lost (status 0): the same job is followed, never resent.
  answers = [Object.assign(new Error('network'), {code: 'AUTH_NETWORK', status: 0})];
  globalThis.setTimeout = fn => realTimeout(fn, 1000);   // hold the poll until the reload below
  try {
    $('cwSmartRead').click(); await settle();
    sent = calls[0];
    assert.deepEqual({...sent, job_id: typeof sent.job_id}, {action: 'read_brief', job_id: 'string', brief: BRIEF.trim(), confirmed: true, max_provider_calls: 1});
    assert.equal(JSON.parse(storage.get('job:read')).jobId, sent.job_id, 'the job id survives a reload');
    assert.match($('cwProgramStatus').textContent, /دون إرسال طلب جديد/);
    calls.length = 0;
    answers = [{job: null}, {job: {id: sent.job_id, state: 'RUNNING', phase: 'UNDERSTANDING'}}, {job: {id: sent.job_id, state: 'SUCCEEDED', program: PROGRAM}}];
    globalThis.setTimeout = fn => realTimeout(fn, 0);   // poll at once
    reader.fill(null);   // reload: the pending job resumes
    for (let i = 0; i < 20 && card.hidden; i++) await new Promise(r => realTimeout(r, 5));
  } finally { globalThis.setTimeout = realTimeout; }
  assert.deepEqual(calls.map(c => [c.action, c.job_id]), [['job', sent.job_id], ['job', sent.job_id], ['job', sent.job_id]]);
  assert.equal(card.hidden, false);
  assert.equal(storage.has('job:read'), false);
  assert.equal($('cwProgramTitle').textContent, 'فهمنا من وصفك:');
  assert.equal($('cwProgramWidth').value, '20');
  assert.equal($('cwProgramSetbackW').value, '1.5');
  assert.match(card.textContent, /من وصفك/);
  // A pool asked for is drawn; the card marked it «سيُرسم لاحقًا» above the server's line that says so.
  assert.match(card.textContent, /المسبح/);
  assert.ok(!/سيُرسم لاحقًا/.test(card.textContent), 'no outdoor item is said to come later');
  assert.match($('cwProgramUnsupported').textContent, /المسبح والحديقة .*تُرسم في الموقع/);
  assert.match(card.textContent, /الدور الأول/);
  assert.match($('cwProgramChecks').textContent, /عدد الحمامات في الوصف 3، والمدرج في البرنامج 2/);
  assert.match($('cwProgramUnsupported').textContent, /القطاع الرأسي غير متاح بعد/);
  assert.equal($('cwWidth').value, '', 'nothing is filled before confirmation');
  // The owner first reads a short summary; the editable form is folded under «تعديل التفاصيل».
  assert.match($('cwProgramSummary').textContent, /الأرض 20 × 25 م/);
  assert.equal($('cwProgramEdit').tagName, 'DETAILS');
});

await check('editing the card stays in the card until confirmation', async () => {
  formEvents.length = 0;
  $('cwProgramSetbackE').value = '٥٫٥'; $('cwProgramSetbackE').dispatchEvent(new Event('input', {bubbles: true}));
  assert.deepEqual(formEvents, [], 'card edits do not reach the requirements form');
  $('cwProgramSetbackS').value = ''; $('cwProgramSetbackS').dispatchEvent(new Event('input', {bubbles: true}));
  assert.match(card.textContent, /افتراض: يحسبه ACS من الاشتراطات/);
  $('cwProgramSetbackS').value = '3.5'; $('cwProgramSetbackS').dispatchEvent(new Event('input', {bubbles: true}));
  assert.equal($('cwWidth').value, '');
});

await check('a size edited away from the brief is named on the card, and the note goes when it is put back (G2)', async () => {
  const first = card.querySelector('li.cw-program-room');
  const [, width] = first.querySelectorAll('input').filter(n => n.parent?.tagName === 'LABEL');
  assert.equal(first.querySelector('input').value, 'مجلس الضيوف');
  assert.doesNotMatch($('cwProgramChecks').textContent, /يذكر وصفك/);
  width.value = '5'; width.dispatchEvent(new Event('input', {bubbles: true}));
  assert.match($('cwProgramChecks').textContent, /يذكر وصفك «مجلس الضيوف ٤ × ٤٫٥»/);
  assert.match($('cwProgramChecks').textContent, /في البطاقة مقاس 5 × 4\.5 م لـ«مجلس الضيوف» لا يرد في وصفك/);
  width.value = '٤'; width.dispatchEvent(new Event('input', {bubbles: true}));
  assert.doesNotMatch($('cwProgramChecks').textContent, /يذكر وصفك|لا يرد في وصفك/);
});

await check('confirm fills the existing step-01 fields and requirement rows', async () => {
  $('cwProgramConfirm').click();
  const values = Object.fromEntries(['cwWidth', 'cwDepth', 'cwLevels', 'cwBldWidth', 'cwBldDepth', 'cwUnits', 'cwUnitsScope', 'cwCity', 'cwStreet',
    'cwPlotSetbackN', 'cwPlotSetbackE', 'cwPlotSetbackS', 'cwPlotSetbackW', 'cwPlotParking', 'cwPlotParkingCount', 'cwBedrooms'].map(id => [id, $(id).value]));
  assert.deepEqual(values, {cwWidth: '20', cwDepth: '25', cwLevels: '3', cwBldWidth: '13', cwBldDepth: '16', cwUnits: '1', cwUnitsScope: 'per_level',
    cwCity: 'الرياض', cwStreet: 'N', cwPlotSetbackN: '5.5', cwPlotSetbackE: '5.5', cwPlotSetbackS: '3.5', cwPlotSetbackW: '1.5',
    cwPlotParking: 'front_setback', cwPlotParkingCount: '2', cwBedrooms: ''});
  assert.equal($('cwPlotLanding').checked, true);
  assert.deepEqual(used, [{metric: 'room_count', role: 'bedroom', expected: 9}, {metric: 'room_count', role: 'bathroom', expected: 9}]);
  assert.ok(formEvents.includes('cwWidth') && formEvents.includes('cwPlotSetbackN'), 'filled fields announce themselves like typed input');
  assert.match($('cwProgramStatus').textContent, /عبّأنا من البرنامج المؤكد/);
  const sent = reader.command();
  assert.equal(sent.program.schema, 'acs.brief-program/1');
  assert.equal(sent.program.checks, undefined); assert.equal(sent.program.cannot_do, undefined);
  assert.equal(JSON.parse(storage.get('draft:program')).confirmed, true);
  $('cwWidth').value = '22';
  assert.throws(() => reader.command(), /أكّد البطاقة من جديد/);
  $('cwWidth').value = '20';
  assert.doesNotThrow(() => reader.command());
});

await check('whole-villa total is allocated once, edited and checked without another read', () => {
  reset();
  const brief = 'فيلا مساحة ٢٠ في ٢٥\nإجمالي غرف النوم: 4 غرف نوم.';
  $('cwBrief').value = brief;
  const villa = copy(VILLA);
  villa.levels.forEach(level => {level.units[0].rooms = [];});
  villa.levels[1].units = [];
  const prev = calls.length;
  storage.set('draft:program', JSON.stringify({program:villa, confirmed:false, source:'ai', brief}));
  reader.fill(null);
  const set = (index, value) => {
    const field = $('cwBedroomsOnLevel'+index);
    field.value = value; field.dispatchEvent(new Event('input', {bubbles:true}));
  };
  assert.match($('cwProgramSummary').textContent, /0 من 4/);
  assert.doesNotMatch($('cwProgramSummary').textContent, /إجمالي الشقق|0 حمامات|0 بنود/);
  $('cwSuggestBedrooms').click();
  assert.equal(reader.current().confirmed, false);
  assert.deepEqual([0,1].map(i=>$('cwBedroomsOnLevel'+i).value), ['2','2']);
  assert.match($('cwProgramSummary').textContent, /4 من 4/);
  set(0,'٤'); set(1,'٤');
  assert.match($('cwProgramSummary').textContent, /8 من 4/);
  $('cwProgramConfirm').click();
  assert.equal(reader.current().confirmed, false);
  assert.match($('cwProgramStatus').textContent, /الموزّع على الأدوار 8/);
  set(0,'١'); set(1,'٣');
  assert.match($('cwProgramSummary').textContent, /4 من 4/);
  $('cwProgramConfirm').click();
  assert.equal(reader.current().confirmed, true);
  assert.equal($('cwVillaBedrooms').value, '4');
  assert.deepEqual(reader.command().program.levels.map(l=>l.units[0].rooms[0].count), [1,3]);
  $('cwVillaBedrooms').value = '8';
  assert.throws(()=>reader.command(), /تغيّر إجمالي غرف النوم/);
  assert.equal(calls.length, prev);
  $('cwProgramDismiss').click();
});

await check('a single-dwelling program fills the villa fields, not a flat count', async () => {
  reset(); used.length = 0;
  reader.fill({head: 'plan_villa', brief: 'فيلا', requirements: [], brief_program: null, plot_input: null});
  storage.set('draft:program', JSON.stringify({program: VILLA, confirmed: false, key: null, source: 'ai', brief: null}));
  reader.fill(null);
  assert.equal(card.querySelectorAll('input[data-continues]').length, 0, 'a villa is one dwelling already: not asked (review 95)');
  $('cwProgramConfirm').click();
  assert.deepEqual(['cwVillaBedrooms', 'cwVillaMaster', 'cwVillaBathrooms', 'cwVillaMaid', 'cwVillaDriver', 'cwUnits', 'cwWidth', 'cwStreet', 'cwCity'].map(id => $(id).value),
    ['5', 'yes', '6', 'yes', 'yes', '', '18', 'W', 'جدة']);
  assert.deepEqual(used, [], 'no flat-count rows for a villa');
  assert.match($('cwProgramStatus').textContent, /برنامج الفيلا/);
  $('cwProgramDismiss').click(); reset();
  storage.set('draft:program', JSON.stringify({program: PROGRAM, confirmed: true, key: JSON.stringify([20, 25, 3, 13, 16]), source: 'ai', brief: null}));
});

await check('a saved program and a cloud program are restored; dismissing sends nothing', async () => {
  reader.fill(null);
  assert.equal(card.hidden, false);
  assert.equal(reader.current().confirmed, true);
  $('cwProgramDismiss').click();
  assert.deepEqual(reader.command(), {});
  assert.equal(storage.has('draft:program'), false);
  reset();
  reader.fill({head: 'plan_1', brief: BRIEF, requirements: [], brief_program: PROGRAM, plot_input: null});
  assert.equal(reader.current().source, 'cloud');
  assert.equal($('cwPlotSetbackW').value, '1.5', 'another device restores plot inputs from the revision');
  assert.equal($('cwUnits').value, '1');
  assert.equal($('cwWidth').value, '', 'width/depth/levels come back through the requirements, not twice');
  // Final audit FA-5 (apartment, p6 state): in a new browser the card came back, but the plot
  // block the version was made with (a second street, street width 20, 6 stalls) read empty:
  // only the card's own values were filled. The version's plot input is filled over them.
  storage.delete('draft:program'); reset();
  reader.fill({head: 'plan_1', brief: BRIEF, requirements: [], brief_program: PROGRAM,
    plot_input: {streets: ['S', 'E'], setbacks_m: {W: 2}, parking: {placement: 'front_setback', count: 6}, landing_entries: false, street_width_m: 20}});
  assert.equal(reader.current().source, 'cloud');
  // The street toggles and widths a side since 2026-12-08 (cwPlotStreet2/cwPlotStreetWidth before).
  assert.deepEqual(['N', 'E', 'S', 'W'].map(s => $('cwPlotStreet' + s).checked), [false, true, true, false], 'both streets of the version');
  assert.deepEqual(['cwStreet', 'cwPlotFront', 'cwPlotStreetWidthS', 'cwPlotSetbackW', 'cwPlotSetbackN', 'cwPlotParking', 'cwPlotParkingCount', 'cwUnits'].map(id => $(id).value),
    ['S', 'S', '20', '2', '5.5', 'auto', '6', '1'], 'the plot input as sent, over the card; the card fills what it left empty');
  storage.delete('draft:program'); reset();
  reader.fill({head: 'plan_2', brief: 'عمارة\nالمدينة: جدة؛ جهة الشارع: شمال.', brief_program: null,
    requirements: [{metric: 'unit_count_per_level', expected: 2}, {metric: 'room_count_per_unit', role: 'bedroom', expected: 3}],
    plot_input: {streets: ['S'], setbacks_m: {N: 2}, parking: {placement: 'pilotis', count: 6}, landing_entries: true}});
  assert.deepEqual(['cwStreet', 'cwPlotSetbackN', 'cwPlotParking', 'cwPlotParkingCount', 'cwUnits', 'cwUnitsScope', 'cwBedrooms', 'cwCity'].map(id => $(id).value),
    ['S', '2', 'pilotis', '6', '2', 'per_level', '3', 'جدة'], 'older revisions still restore plot and flat inputs');
  // A land on three streets, each with its own width, comes back street by street (2026-12-08).
  reset();
  reader.fill({head: 'plan_3', brief: 'عمارة', brief_program: null, requirements: [],
    plot_input: {streets: ['E', 'N', 'S'], street_width_m: 30, street_widths_m: {N: 12}, setbacks_m: {}, parking: {placement: 'none'}, landing_entries: false}});
  assert.deepEqual(['N', 'E', 'S', 'W'].map(s => $('cwPlotStreet' + s).checked), [true, true, true, false]);
  assert.deepEqual(['N', 'E', 'S', 'W'].map(s => $('cwPlotStreetWidth' + s).value), ['12', '30', '', '']);
  assert.deepEqual([$('cwStreet').value, $('cwPlotFront').value], ['E', 'E'], 'the first street is the entrance');
  assert.equal(card.hidden, true);
});

// page_ui1#4 (audit 25 Dec 2026): a card that came with a saved version was never out of date.
await check('a card from a saved version is out of date once its description is rewritten, and only then', async () => {
  const form = '\n\nنوع المشروع: سكني / عمارة / فيلا\nعرض الموقع: 20\nالمدينة: جدة؛ جهة الشارع: شمال.';
  const version = {head: 'plan_9', brief: BRIEF + form, requirements: [], brief_program: PROGRAM, plot_input: null};
  storage.delete('draft:program'); reset();
  for (const [id, v] of [['cwWidth', '20'], ['cwDepth', '25'], ['cwLevels', '3'], ['cwBldWidth', '13'], ['cwBldDepth', '16']]) $(id).value = v;
  $('cwBrief').value = BRIEF; reader.fill(version);
  assert.ok(reader.command().program, 'the version as it was saved goes on');
  $('cwBrief').value = '  ' + BRIEF.replace(/ /g, '  ') + '\n'; assert.ok(reader.command().program, 'spacing is no change');
  $('cwBrief').value = 'فيلا بدون مسبح، ومجلس 6 × 7 م'; $('cwBrief').dispatchEvent(new globalThis.Event('input'));
  assert.match(card.querySelector('.cw-program-warning').textContent, /تغيّر وصفك/);
  assert.throws(() => reader.command(), /قراءة ذكية بالذكاء الاصطناعي.*إلغاء البطاقة/, 'and the refusal names the two buttons');
  // stored by an earlier page without its words: the version gives them back
  storage.set('draft:program', JSON.stringify({program: PROGRAM, confirmed: true, key: JSON.stringify([20, 25, 3, 13, 16]), source: 'cloud', brief: null}));
  reader.fill(version);
  assert.throws(() => reader.command(), /إلغاء البطاقة/);
  storage.delete('draft:program'); reset(); $('cwBrief').value = BRIEF; reader.fill(null);
});

// Review 95: «الدوبلكس» on the ground and first floors and «الشقة العلوية» above are two
// dwellings, not three; the card names the duplex once with its floors.
await check('a duplex is one dwelling on the card: named with its floors, two flats in the total', async () => {
  const corner = JSON.parse(readFileSync(path.join(ROOT, 'tests/remediation/fixtures/floor_program/corner_duplex_live5.program'), 'utf8'));
  const CORNER = python('import acs_brief_reader as B;print(json.dumps(B.validate_program(json.load(sys.stdin)),ensure_ascii=False))', corner.program);
  const flagged = copy(CORNER); flagged.levels[1].units[0].continues_below = true;
  assert.equal(levelSummary(flagged.levels[0], 0, flagged), 'الدوبلكس (الأرضي والأول) · غرفة نوم واحدة · 4 حمامات · 14 بندًا');
  assert.equal(dwellingLabel(flagged, 1, 0), 'تكملة الدوبلكس');
  assert.equal(dwellingLabel(flagged, 2, 0), null, 'a flat on one floor keeps its usual line');
  assert.equal(levelSummary(flagged.levels[2], 2, flagged), 'شقة واحدة · 3 غرف نوم · 3 حمامات · 12 بندًا');
  assert.equal(levelSummary(CORNER.levels[0], 0, CORNER), levelSummary(CORNER.levels[0]), 'without the flag: as before');
  reset(); used.length = 0;
  storage.set('draft:program', JSON.stringify({program: CORNER, confirmed: false, key: null, source: 'ai', brief: 'عمارة من ثلاثة أدوار'}));
  reader.fill(null);
  assert.ok([...card.walk()].some(n => n.tagName === 'H5' && n.textContent === 'الدوبلكس'), 'the card is drawn');
  assert.equal(card.querySelectorAll('input[data-continues]').length, 0,
    'flats that share a name with the floor below are not asked when the brief speaks of no duplex');
  reset(); used.length = 0;
  $('cwProgramConfirm').click();
  assert.equal($('cwUnits').value,'','an out-of-date card cannot apply its fields');
  $('cwBrief').value=corner.brief;
  storage.set('draft:program', JSON.stringify({program: CORNER, confirmed: false, key: null, source: 'ai', brief: corner.brief}));
  reader.fill(null);
  assert.doesNotMatch($('cwProgramSummary').textContent, /إجمالي الشقق|الدوبلكس \(/, 'the stored program predates the flag');
  const joined = card.querySelectorAll('input[data-continues]');
  assert.deepEqual(joined.map(n => [n.dataset.continues, n.checked]), [['1:0', false]], 'only «الدوبلكس» has a namesake below');
  assert.match(joined[0].parent.textContent, /يكمل «الدوبلكس» في .*: شقة واحدة على أكثر من دور/);
  joined[0].checked = true; joined[0].dispatchEvent(new Event('change'));
  const summary = $('cwProgramSummary').textContent;
  assert.match(summary, /الدوبلكس \(الأرضي والأول\) · /);
  assert.match(summary, /تكملة الدوبلكس · /);
  assert.match(summary, /إجمالي الشقق: 2/);
  assert.deepEqual([...card.walk()].filter(n => n.tagName === 'H5').map(n => n.textContent), ['الدوبلكس (الأرضي والأول)', 'تكملة الدوبلكس', 'الشقة العلوية']);
  joined[0].checked = false; joined[0].dispatchEvent(new Event('change'));
  assert.doesNotMatch($('cwProgramSummary').textContent, /إجمالي الشقق/, 'undone: three flats again');
  joined[0].checked = true; joined[0].dispatchEvent(new Event('change'));
  $('cwProgramConfirm').click();
  assert.deepEqual(['cwUnits', 'cwUnitsScope'].map(id => $(id).value), ['2', 'total']);
  assert.equal(reader.command().program.levels[1].units[0].continues_below, true, 'the flag reaches the generation command');
  $('cwProgramDismiss').click(); reset();
});

await check('a failed or refused read falls back to the free reader with an Arabic reason', async () => {
  reset(); const before = freeReads; calls.length = 0;
  const realTimeout = globalThis.setTimeout;
  globalThis.setTimeout = fn => realTimeout(fn, 0);
  try {
    answers = [{job: {id: 'another-job', state: 'RUNNING'}}];
    $('cwSmartRead').click(); await settle();
    // The answer named another job, so the next poll asks for this one.
    answers.push({job: {id: calls[0].job_id, state: 'FAILED', error_code: 'BRIEF_READ_INVALID_JSON', error_message: null}});
    for (let i = 0; i < 20 && freeReads === before; i++) await new Promise(r => realTimeout(r, 5));
  } finally { globalThis.setTimeout = realTimeout; }
  assert.deepEqual(calls.map(c => c.action), ['read_brief', 'job']);
  assert.equal(freeReads, before + 1, 'the free local reader ran');
  assert.match($('cwProgramStatus').textContent, /لم يرجع الذكاء الاصطناعي برنامجًا مقروءًا.*القارئ المحلي المجاني/);
  const refused = Object.assign(new Error('تجاوزت حد التوليد. حاول لاحقًا.'), {code: 'ACS_RATE_LIMITED', status: 429});
  answers = [refused]; calls.length = 0;
  $('cwSmartRead').click(); await settle();
  assert.equal(calls.length, 1);
  assert.equal(freeReads, before + 2);
  assert.match($('cwProgramStatus').textContent, /^تجاوزت حد التوليد/);
  assert.equal(storage.has('job:read'), false, 'a refusal leaves no job to follow');
});

await check('the type the owner chose goes with the read, as with a generation (FB-01)', async () => {
  reset(); calls.length = 0; chosenType = 'villa';
  const refused = Object.assign(new Error('تجاوزت حد التوليد. حاول لاحقًا.'), {code: 'ACS_RATE_LIMITED', status: 429});
  answers = [refused];
  try { $('cwSmartRead').click(); await settle(); } finally { chosenType = null; }
  assert.equal(calls.length, 1);
  assert.equal(calls[0].action, 'read_brief');
  assert.equal(calls[0].building_type, 'villa', 'the chosen type is sent');
  assert.equal(storage.has('job:read'), false);
});

// Review 37: the card was tied to the brief as it read when the answer came, not to the
// brief that was sent, so an edit made while the read ran hid the stale-card warning.
await check('a brief edited while the read runs: the card belongs to the text that was sent', async () => {
  const NEW = 'أبغى عمارة عرض أرضها ٣٤ م وعمقها ٣٠ م وأربعة أدوار، في كل دور شقتان.';
  const realTimeout = globalThis.setTimeout;
  for (const reload of [false, true]) {
    reset(); storage.delete('draft:program'); reader.fill(null); calls.length = 0;
    try {
      // The read runs (its first answer names no job) while the owner keeps typing.
      globalThis.setTimeout = fn => realTimeout(fn, reload ? 1000 : 0);
      answers = [{job: null}];
      $('cwSmartRead').click(); await settle();
      const sent = calls[0];
      assert.equal(sent.brief, BRIEF.trim());
      assert.equal(JSON.parse(storage.get('job:read')).brief, BRIEF.trim(), 'the job keeps the text it sent');
      $('cwBrief').value = NEW; $('cwBrief').dispatchEvent(new Event('input', {bubbles: true}));
      globalThis.setTimeout = fn => realTimeout(fn, 0);
      answers = [{job: {id: sent.job_id, state: 'SUCCEEDED', program: PROGRAM}}];
      if (reload) reader.fill(null);   // a reload follows the same job from this device's record
      for (let i = 0; i < 40 && storage.has('job:read'); i++) await new Promise(r => realTimeout(r, 5));
    } finally { globalThis.setTimeout = realTimeout; }
    assert.equal(storage.has('job:read'),false);
    assert.equal(card.hidden,true,'no stale result, including after reload');
    assert.equal(storage.has('draft:program'),false);
    assert.equal($('cwBrief').value,NEW);
    assert.match($('cwProgramStatus').textContent,/وصف سابق/);
    assert.equal(calls.filter(c=>c.action==='read_brief').length,1);
  }
});

console.log('BRIEF READER UI: ' + passed + ' passed, 0 failed');
