// Step 01 villa program: the fields (Arabic, Arabic-Indic digits, defaults),
// the three villa option cards and the confirmed requirement rows they send,
// checked against the server (acs_plan_projection, acs_plan_review._program,
// acs_villa_program) on a minimal DOM. No browser or network.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import {villaProgram,villaSummary,villaRows,villaOptions,readVilla,bathroomsHint,VILLA_ISSUE_NAMES,VILLA_SCOPE_NAMES,VILLA_SOURCE} from '../../public/app/core/residential-program.mjs';
import {briefSays,namesBlock,villaBrief,villaUnits} from '../../public/app/core/plot-rules.mjs';
import {requirementLabel} from '../../public/app/core/brief-program.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
let passed = 0;
const check = async (name, fn) => { await fn(); passed++; console.log('PASS', name); };
const python = (code, input) => {
  const out = spawnSync('python3', ['-c', 'import sys,json;sys.path.insert(0,' + JSON.stringify(ROOT) + ');' + code],
    {input: JSON.stringify(input), encoding: 'utf8', cwd: ROOT});
  assert.equal(out.status, 0, out.stderr);
  return JSON.parse(out.stdout);
};
const STARTER = 'أبغى فيلا عائلية في جدة. عرض الأرض ١٨ متر وعمق الأرض ٢٨ متر. عدد الأدوار ٢ شاملة الأرضي.\n'
  + 'أبغى مجلس الضيوف قريب من المدخل، وصالة الأسرة تطل على الحديقة. خلّ غرف النوم في الدور العلوي والمطبخ قريب من غرفة الطعام.'
  + '\n\nنوع المشروع: سكني / عمارة / فيلا';
const cp = s => Array.from(s).length;

await check('villa program defaults: 4 bedrooms, master suite, bedrooms + 1 bathrooms, no service rooms', () => {
  assert.deepEqual(villaProgram({}), {bedrooms: 4, master: true, ensuite: 1, bathrooms: 5, autoBathrooms: true, maid: false, driver: false});
  assert.deepEqual(villaProgram({bedrooms: '٥', bathrooms: '', maid: 'yes'}),
    {bedrooms: 5, master: true, ensuite: 1, bathrooms: 7, autoBathrooms: true, maid: true, driver: false}, 'one WC per service room');
  assert.equal(villaProgram({bedrooms: '۳', bathrooms: '٤'}).bathrooms, 4, 'a typed count wins');
  assert.throws(() => villaProgram({bedrooms: '٢٫٥'}), /غرف النوم: أدخل عددًا صحيحًا من 1 إلى 10/);
  assert.throws(() => villaProgram({bedrooms: '11'}), /من 1 إلى 10/);
  assert.throws(() => villaProgram({bathrooms: '1'}), /أقل من الحد الأدنى.*حمام خاص لغرفة النوم الرئيسية/);
  assert.equal(villaProgram({master: 'no', bathrooms: '1'}).bathrooms, 1);
  assert.match(villaSummary(villaProgram({})), /^4 غرف نوم، منها غرفة نوم رئيسية بحمام خاص؛ 5 حمامات ودورات مياه منها دورة مياه للضيوف/);
  assert.deepEqual(readVilla('فيلا فيها ٥ غرف نوم وغرفة خادمة وغرفة سائق'), {bedrooms: 5, maid: 'yes', driver: 'yes'});
});

await check('rows the server accepts: room_count per role and ensuite_bedroom_count', () => {
  const rows = villaRows(villaProgram({maid: 'yes', driver: 'yes'}));
  assert.deepEqual(rows.map(r => [r.metric, r.role || null, r.expected]), [
    ['room_count', 'bedroom', 4], ['ensuite_bedroom_count', null, 1], ['room_count', 'bathroom', 7],
    ['room_count', 'maid_room', 1], ['room_count', 'driver_room', 1]]);
  const metrics = python('import acs_requirement_metrics as M;print(json.dumps(sorted(M.METRICS)))', null);
  for (const r of rows) assert.ok(metrics.includes(r.metric), r.metric);
  assert.equal(villaRows(villaProgram({master: 'no'})).some(r => r.metric === 'ensuite_bedroom_count'), false);
  assert.equal(requirementLabel({metric: 'room_count', role: 'maid_room'}), 'غرف الخادمة');
  assert.equal(requirementLabel({metric: 'ensuite_bedroom_count'}), 'غرف نوم بحمام خاص');
});

await check('three villa cards that differ in program and estimated area', () => {
  const cards = villaOptions(villaProgram({}), {levels: 2, buildable: 275});
  assert.deepEqual(cards.map(c => c.title), ['بيت عائلي مدمج', 'فصل الضيوف عن العائلة', 'جناح رئيسي واسع']);
  assert.equal(new Set(cards.map(c => c.estimatedArea)).size, 3);
  assert.ok(cards.every(c => c.available === 550 && c.feasible));
  assert.ok(cards[0].estimatedArea < cards[2].estimatedArea && cards[2].estimatedArea < cards[1].estimatedArea);
  assert.deepEqual(cards.map(c => c.recommended), [true, false, false]);
  assert.deepEqual(villaOptions(villaProgram({}), {levels: 2, buildable: 275, guests: 'separate'}).map(c => c.recommended), [false, true, false]);
  assert.ok(villaOptions(villaProgram({bedrooms: '10'}), {levels: 1, buildable: 120}).every(c => !c.feasible));
  assert.ok(villaOptions(villaProgram({}), {levels: 2}).every(c => c.available === null && c.feasible), 'unknown plot: no refusal');
});

await check('a villa brief is read as the server reads it (_brief_says)', () => {
  const texts = ['أبغى فيلا عائلية في جدة.', 'فيلتي في الرياض', 'بيت دورين', 'منزل العائلة', 'my house', 'Villa',
    'فلل للبيع', 'فيلتين متلاصقتين', 'بيت الدرج على السطح', 'عمارة سكنية', 'فيلا فيها شقة للإيجار', 'شقتين في كل دور',
    'وحدات سكنية', 'مبيت العمال', 'مبنى من دورين', STARTER, 'عمارة\n\nنوع المشروع: سكني / عمارة / فيلا', 'للبيت حديقة',
    'apartments for rent', 'قصر', 'البيتزا',
    // Study corpus 2026-12-10: a town house is one dwelling, four of them or a duplex of two units several.
    'تاون هاوس على أرض 200 م²', 'تاونهاوس 3 أدوار', '4 تاون هاوس متلاصقة', 'أربعة تاون هاوس', 'دوبلكس وحدتين متعاكستين',
    'فيلا من وحدتين', 'دوبلكس في حي هادئ', 'منتجع فيه شاليهات',
    // B10: a villa with rental flats is a villa with units; a ruled-out flat, a tower, two villas are not.
    'فيلا دورين والدور الأول شقتين للإيجار', 'فيلا مقسومة 4 شقق', 'فيلا دورين وملحق علوي شقة للإيجار', 'بيت شعبي فيه 3 شقق',
    'فيلا ٣ شقق', 'فيلا محولة إلى ست شقق', 'عمارة استثمارية: فيلا للمالك وشقتين للإيجار', 'فيلا بدون شقق',
    'فيلا دورين ما نبي شقة للإيجار', 'برج فيه شقق وفيلا معلقة', 'شقة فيها مكتب منزلي', 'فلل وشقق', 'فيلتين وشقتين',
    'شقة دوبلكس', 'عمارة سكنية بشقتين في كل دور'];
  const server = python(`from acs_residential_access import _brief_says, villa_units, names_block
texts = json.load(sys.stdin)
print(json.dumps([[_brief_says(t), villa_units(t), names_block(t)] for t in texts]))`, texts);
  assert.deepEqual(texts.map(t => [briefSays(t), villaUnits(t), namesBlock(t)]), server);
  assert.equal(briefSays('فيلا دورين والدور الأول شقتين للإيجار'), 'villa_with_units');
  assert.equal(villaBrief('فيلا دورين والدور الأول شقتين للإيجار', null), false, 'the flats keep their fields');
  assert.deepEqual(['تاون هاوس على أرض 200 م²', '4 تاون هاوس متلاصقة', 'دوبلكس وحدتين متعاكستين'].map(briefSays),
    ['single_dwelling', 'apartments', 'apartments']);
  assert.equal(villaBrief(STARTER, null), true);
  assert.equal(villaBrief(STARTER, 2), false);
});

await check('every villa finding code and the scope have Arabic labels', () => {
  const codes = python(`
import re
print(json.dumps(sorted(set(re.findall(r"'(VILLA_[A-Z_]+)'", open('acs_villa_program.py',encoding='utf-8').read())))))`, null);
  assert.ok(codes.length >= 8, codes);
  for (const code of codes) assert.ok(VILLA_ISSUE_NAMES[code], code);
  assert.ok(VILLA_SCOPE_NAMES.dwelling_program);
});

// ── minimal DOM for the step-01 module ──────────────────────────────────────
const registry = new Map();
class Node {
  constructor(tag, attrs = {}) {
    Object.assign(this, {tagName: tag.toUpperCase(), listeners: {}, hidden: false, textContent: '', placeholder: '', value: '',
      checked: false, disabled: false, dataset: {}, children: [], options: []}, attrs);
  }
  addEventListener(kind, fn) { (this.listeners[kind] ||= []).push(fn); }
  fire(kind) { for (const node of [this, this.parent].filter(Boolean)) for (const fn of node.listeners[kind] || []) fn({target: this}); }
  after(node) { node.placed = true; }
  closest(sel) { return sel === 'article' ? this.card : this; }
  append(...nodes) { for (const n of nodes) { this.children.push(n); n.parent ||= this; } }
  insertBefore(node) { this.children.push(node); }
  replaceChildren(...nodes) { this.children = []; this.append(...nodes); }
  remove() { const owner = this.card || this.parent; if (owner) owner.children = owner.children.filter(n => n !== this); }
  querySelector(sel) {
    if (sel === '[data-residential-detail]') return this.children.find(n => 'residentialDetail' in n.dataset) || null;
    return this.children.find(n => n.tagName === sel.toUpperCase()) || null;
  }
  get selectedOptions() { return [this.options.find(o => o.value === this.value) || {textContent: ''}]; }
  set innerHTML(html) {
    for (const m of html.matchAll(/<(\w+)\b([^>]*)>/g)) {
      const id = /id="([^"]+)"/.exec(m[2])?.[1];
      if (!id) continue;
      const node = new Node(m[1], {id, type: /type="([^"]+)"/.exec(m[2])?.[1] || m[1], parent: this, hidden: /\bhidden\b/.test(m[2]),
        placeholder: /placeholder="([^"]*)"/.exec(m[2])?.[1] || ''});
      if (m[1] === 'select') {
        const body = html.slice(m.index, html.indexOf('</select>', m.index));
        node.options = [...body.matchAll(/<option value="([^"]*)">([^<]*)</g)].map(o => ({value: o[1], textContent: o[2]}));
        node.value = node.options[0]?.value ?? '';
      }
      registry.set(id, node);
    }
  }
}
const fields = {cwType: 'residential', cwBrief: STARTER, cwWidth: '١٨', cwDepth: '٢٨', cwLevels: '2', cwBldWidth: '', cwBldDepth: ''};
for (const [id, value] of Object.entries(fields)) registry.set(id, new Node(id === 'cwBrief' ? 'textarea' : 'input', {id, value}));
registry.set('cwConfirmed', new Node('input', {id: 'cwConfirmed', type: 'checkbox', checked: true}));
registry.set('cwReadBrief', new Node('button', {id: 'cwReadBrief'}));
registry.set('cwBuildingFields', new Node('div', {id: 'cwBuildingFields'}));
const panel = new Node('section');
const cards = ['A', 'B', 'C'].map(id => {
  const card = new Node('article'), button = new Node('button', {textContent: 'توليد البديل ' + id, card});
  button.dataset.option = id;
  card.append(new Node('h2', {textContent: 'عنوان ' + id}), new Node('p', {textContent: 'وصف ' + id}), button);
  return {card, button};
});
const store = new Map();
globalThis.localStorage = {getItem: k => store.get(k) ?? null, setItem: (k, v) => store.set(k, String(v))};
globalThis.document = {createElement: tag => { const n = new Node(tag); return n; }};
const root = {
  listeners: {},
  addEventListener(kind, fn) { (this.listeners[kind] ||= []).push(fn); },
  querySelector(sel) {
    if (sel.startsWith('#')) return registry.get(sel.slice(1)) || null;
    if (sel === '[data-step-panel="2"]') return panel;
    const option = /\[data-option="(\w)"\]/.exec(sel);
    return option ? cards.find(c => c.button.dataset.option === option[1]).button : null;
  },
  querySelectorAll: sel => sel === '[data-option]' ? cards.map(c => c.button) : [],
};
// Cards get their detail paragraph through el(...,card) (append) and then insertBefore.
for (const {card} of cards) card.children.forEach(child => { child.card = card; });
const $ = id => registry.get(id);
// The plot preview the cards read (ui/plot-rules.mjs): its footprint and the defaults it assumed.
const plot = {buildable: 275, assumed: '', dropped: 0, drop() { this.dropped++; this.buildable = 200; this.assumed = ''; return true; }};
const {createResidentialOptions} = await import('../../public/app/ui/residential-options.mjs');
const issueNames = {OTHER: 'x'}, scopeNames = {};
let chosen = null;
const options = createResidentialOptions(root, {villaChosen: () => chosen === 'villa', storageKey: () => 'draft:residential', api: async () => ({message: '', sources: []}),
  onError: e => { throw e; }, buildable: () => plot.buildable, assumed: () => plot.assumed, dropAssumed: () => plot.drop(), fromWords: () => plot.words || '', issueNames, scopeNames});
const siteRows = () => [['site_width_m', 18, 'عرض الأرض ١٨ متر'], ['site_depth_m', 28, 'عمق الأرض ٢٨ متر'], ['level_count', 2, 'عدد الأدوار ٢']]
  .map(([metric, expected, evidence], i) => {
    const start = cp(STARTER.slice(0, STARTER.indexOf(evidence)));
    return {id: 'brief-' + i, metric, expected, source: 'requested', source_id: 'brief:text', evidence,
      source_span: {start, end: start + cp(evidence)}, confirmed: true};
  });

await check('a villa brief shows the villa program fields instead of the apartment fields', () => {
  assert.equal(issueNames.VILLA_AGGREGATE_ROOM, 'فراغ واحد يجمع عدة غرف');
  assert.equal(issueNames.OTHER, 'x');
  assert.equal(scopeNames.dwelling_program, 'برنامج الفيلا وصلاحية السكن');
  $('cwBrief').fire('input');
  assert.equal($('cwResidentialTitle').textContent, 'برنامج الفيلا');
  assert.equal($('cwVillaFields').hidden, false);
  assert.equal($('cwApartmentFields').hidden, true);
  assert.equal($('cwFlatFields').hidden, true);
  assert.equal($('cwVillaBedrooms').placeholder, 'افتراضي 4');
  assert.deepEqual([$('cwVillaMaster').value, $('cwVillaMaid').value, $('cwVillaDriver').value], ['yes', 'no', 'no']);
  assert.match($('cwVillaSummary').textContent, /^البرنامج: 4 غرف نوم، منها غرفة نوم رئيسية بحمام خاص؛ 5 حمامات/);
  assert.equal($('cwVillaBathrooms').placeholder, 'تلقائي: 5');
  $('cwVillaBedrooms').value = '٥'; $('cwVillaBedrooms').fire('input');
  assert.match($('cwVillaSummary').textContent, /5 غرف نوم.*6 حمامات/);
  assert.equal($('cwConfirmed').checked, false, 'changing the program needs a new confirmation');
  assert.equal(JSON.parse(store.get('draft:residential')).cwVillaBedrooms, '٥');
  $('cwVillaBathrooms').value = '١'; $('cwVillaBathrooms').fire('input');
  assert.throws(() => options.validate(), /أقل من الحد الأدنى/);
  assert.match($('cwVillaSummary').textContent, /أقل من الحد الأدنى/);
  $('cwVillaBedrooms').value = ''; $('cwVillaBathrooms').value = ''; $('cwVillaBathrooms').fire('input');
  options.validate();
});

await check('a box «اقرأ الأرقام من وصفي» filled is a reading of his words until he touches it', () => {
  const words = STARTER.replace('عائلية', 'عائلية فيها ٥ غرف نوم وغرفة سائق');
  $('cwBrief').value = words;
  const read = () => options.boxes().home.read.filter(k => ['bedrooms', 'driver', 'maid'].includes(k)).sort();
  assert.deepEqual(read(), []);
  $('cwVillaMaid').value = 'yes'; $('cwVillaMaid').fire('change');
  $('cwReadBrief').fire('click');
  assert.deepEqual([Number($('cwVillaBedrooms').value), $('cwVillaDriver').value, read()], [5, 'yes', ['bedrooms', 'driver']]);
  assert.deepEqual(JSON.parse(store.get('draft:residential')).filled.filter(id => /Bedrooms|Driver/.test(id)).sort(), ['cwVillaBedrooms', 'cwVillaDriver'], 'kept with the draft');
  $('cwVillaBedrooms').value = '6'; $('cwVillaBedrooms').fire('input');
  assert.deepEqual(read(), ['driver'], 'typed over: his entry');
  for (const [id, v] of [['cwVillaBedrooms', ''], ['cwVillaMaid', 'no'], ['cwVillaDriver', 'no']]) { $(id).value = v; $(id).fire('change'); }
  $('cwCity').value = ''; $('cwBrief').value = STARTER; $('cwBrief').fire('input');
});

let command;
await check('villa cards replace the generic A/B/C text, each with its own estimate', () => {
  const base = {brief: STARTER, requirements: siteRows()};
  options.prepare(base);
  assert.deepEqual(cards.map(c => c.card.querySelector('h2').textContent),
    ['بيت عائلي مدمج · مقترح لك', 'فصل الضيوف عن العائلة', 'جناح رئيسي واسع']);
  const details = cards.map(c => c.card.querySelector('[data-residential-detail]').textContent);
  assert.ok(details.every(t => /تقدير المساحة المبنية ≈ \d+ م² على دورين من نحو 550 م²/.test(t)), details.join('\n'));
  assert.equal(new Set(details).size, 3);
  assert.ok(cards.every(c => !/وصف|عنوان/.test(c.card.querySelector('p').textContent + c.card.querySelector('h2').textContent)));
  assert.equal(cards[1].button.textContent, 'اختيار «فصل الضيوف عن العائلة» والتوليد');
  command = options.program(base, 'B');
  const villaRowsSent = command.requirements.filter(r => r.source_id === VILLA_SOURCE);
  assert.deepEqual(villaRowsSent.map(r => [r.metric, r.role || null, r.expected]),
    [['room_count', 'bedroom', 4], ['ensuite_bedroom_count', null, 1], ['room_count', 'bathroom', 5]]);
  for (const r of command.requirements) assert.equal(Array.from(command.brief).slice(r.source_span.start, r.source_span.end).join(''), r.evidence);
  assert.ok(villaRowsSent.every(r => r.confirmed === true && r.source === 'inferred'));
  assert.match(command.brief, /\nبرنامج الفيلا: 4 غرف نوم/);
  assert.match(command.brief, /\nتصور الفيلا المختار: فصل الضيوف عن العائلة/);
  assert.throws(() => options.program({brief: STARTER + ' ', requirements: siteRows()}, 'B'), /تغيّرت المدخلات/);
});

// FB-42 (baseline Q10, brief V01): a 10 × 20 plot whose brief states no setbacks refused all three
// villa cards on the default setbacks and coverage, shown as the land's rules, with «قلّل غرف النوم» as
// the only way on. An unstated rule is named as an assumption and can be dropped in one press.
await check('FB-42: cards that do not fit only under assumed setbacks name them and offer to drop them', () => {
  const base = {brief: STARTER, requirements: siteRows()};
  Object.assign(plot, {buildable: 45.5, assumed: 'ارتداد الشمال 3 م، ارتداد الشرق 1.5 م، ارتداد الجنوب 1.5 م، ارتداد الغرب 1.5 م، نسبة بناء 75٪', dropped: 0});
  options.prepare(base);
  const detail = c => c.card.querySelector('[data-residential-detail]');
  for (const c of cards) {
    const text = detail(c).textContent;
    assert.match(text, /تسمح بها الارتدادات ونسبة البناء المفترضة \(ارتداد الشمال 3 م، .*نسبة بناء 75٪؛ لم تذكرها أنت ولا اشتراطات الأرض\)/, text);
    assert.match(text, /أدخل ارتدادات أرضك ونسبة البناء في «الأرض والارتدادات والمواقف»، أو اضغط «بلا ارتدادات مفترضة»/);
    assert.doesNotMatch(text, /المساحة المسموح ببنائها لا تكفي/, 'an assumption is not the land\'s rule');
    assert.equal(c.button.disabled, true, 'the server would enforce the same envelope: no paid start on it');
    assert.equal(detail(c).children.filter(n => n.tagName === 'BUTTON' && 'dropAssumed' in n.dataset).length, 1);
  }
  // Setbacks read in his words close a card: it says so, and that his boxes win; the button stays.
  plot.words = 'الشرق 8 م'; options.prepare(base);
  for (const c of cards) {
    assert.match(detail(c).textContent, /أخذنا الارتدادات من وصفك \(الشرق 8 م\)\. إن لم تكن لأرضك فاكتب ارتداداتها في خانات/);
    assert.equal(detail(c).children.filter(n => 'dropAssumed' in n.dataset).length, 1);
  }
  plot.words = ''; options.prepare(base);
  assert.doesNotMatch(detail(cards[0]).textContent, /من وصفك/);
  const drop = detail(cards[0]).children.find(n => 'dropAssumed' in n.dataset);
  assert.equal(drop.textContent, 'بلا ارتدادات مفترضة');
  assert.equal(drop.type, 'button');
  drop.fire('click');
  assert.equal(plot.dropped, 1);
  for (const c of cards) {
    const text = detail(c).textContent;
    assert.match(text, /من نحو 400 م² تسمح بها الارتدادات ونسبة البناء\. /, text);
    assert.doesNotMatch(text, /المفترضة|بلا ارتدادات/);
    assert.equal(c.button.disabled, false);
    assert.equal(detail(c).children.some(n => 'dropAssumed' in n.dataset), false);
  }
  // Defaults that still leave room are named too, and the card stays open.
  Object.assign(plot, {buildable: 275, assumed: 'نسبة بناء 75٪'});
  options.prepare(base);
  for (const c of cards) {
    assert.match(detail(c).textContent, /من نحو 550 م² تسمح بها الارتدادات ونسبة البناء المفترضة \(نسبة بناء 75٪؛/);
    assert.equal(c.button.disabled, false);
    assert.equal(detail(c).children.some(n => 'dropAssumed' in n.dataset), false);
  }
  // Setbacks the owner or the brief gave are the land's rules: the old wording, no drop button.
  Object.assign(plot, {buildable: 45.5, assumed: ''});
  options.prepare(base);
  for (const c of cards) {
    assert.match(detail(c).textContent, /المساحة المسموح ببنائها لا تكفي هذا البديل/);
    assert.equal(detail(c).children.some(n => 'dropAssumed' in n.dataset), false);
  }
  Object.assign(plot, {buildable: 275, assumed: ''});
  options.prepare(base);
});

await check('the server admits the rows and the livable villa fixture meets them', () => {
  const out = python(`
from types import SimpleNamespace
from acs_plan_projection import _requirements
from acs_plan_review import _program, canonical
from acs_villa_program import confirmed_program
import acs_workspace_service as S
c = json.load(sys.stdin)
_requirements(SimpleNamespace(requirements_json=canonical(c['requirements']), brief=c['brief']))
S.generation_command({'action':'generate','job_id':'00000000-0000-4000-8000-000000000001','brief':c['brief'],
    'requirements':c['requirements'],'option':'B','confirmed':True,'max_provider_calls':8,'expected_head':None})
model = json.load(open('tests/remediation/fixtures/villa_program/villa_livable.json'))['model']
print(json.dumps({'program': confirmed_program(c['requirements']), 'issues': _program(model, c['brief'], c['requirements'])}))`, command);
  assert.deepEqual(out.program, {bedroom: 4, bathroom: 5, maid_room: 0, driver_room: 0, ensuite: 1});
  assert.deepEqual(out.issues, []);
});

await check('a confirmed count in the requirements table is used, a different field value is refused', () => {
  const rows = siteRows();
  rows.push({id: 'brief-9', metric: 'room_count', role: 'bedroom', expected: 3, source: 'requested', source_id: 'brief:form',
    evidence: 'غرف النوم (bedroom): 3', source_span: {start: 0, end: 1}, confirmed: true});
  options.prepare({brief: STARTER, requirements: rows});
  assert.match(cards[0].card.querySelector('p').textContent, /^3 غرف نوم/);
  $('cwVillaBedrooms').value = '٤';
  assert.throws(() => options.prepare({brief: STARTER, requirements: rows}), /يختلف عن المتطلب المؤكد \(3\)/);
  $('cwVillaBedrooms').value = '';
});

// Live re-verify 2026-12-09 (N8): «ماستر بحمامها وثلاث غرف نوم، وحمامين، وغرفة سائق» on two storeys
// was confirmed as 3 bathrooms (en-suite, guest WC, driver's WC), and the review refused the paid
// draft: bedrooms 2-4 upstairs had no bathroom. acs_villa_program.bathroom_least asks the same.
await check('two storeys: the least bathroom count has a shared one for the other bedrooms (N8)', () => {
  const fv1 = {bedrooms: '4', bathrooms: '3', driver: 'yes'};
  assert.throws(() => villaProgram({...fv1, levels: '٢'}),
    /\(3\) أقل من الحد الأدنى لهذا البرنامج \(4\): .*وحمام مشترك يُدخل إليه من الممر لغرف النوم الأخرى.*اجعل العدد 4 أو أكثر/);
  assert.match(villaSummary(villaProgram({...fv1, levels: '1'})), /وتستخدم غرف النوم الأخرى دورة مياه الضيوف/,
    'one storey: the guest WC serves them, as the review accepts');
  assert.match(villaSummary(villaProgram({...fv1, bathrooms: '5', levels: '2'})), /وحمامان مشتركان لغرف النوم الأخرى/);
  assert.equal(villaProgram({bedrooms: '1', bathrooms: '2', levels: '2'}).bathrooms, 2, 'only the master: no shared bath needed');
  const rows = siteRows();
  rows.push({id: 'brief-9', metric: 'room_count', role: 'bathroom', expected: 3, source: 'requested', source_id: 'brief:text',
    evidence: 'الحمامات: 3', source_span: {start: 0, end: 1}, confirmed: true});
  $('cwVillaDriver').value = 'yes';
  assert.throws(() => options.prepare({brief: STARTER, requirements: rows}),
    /أقل من الحد الأدنى لهذا البرنامج \(4\).*عدّل عدد الحمامات في جدول المتطلبات ثم أكّده/);
  $('cwVillaDriver').value = 'no';
});

// Live re-verify 2026-12-09 (N10): the same brief was refused with 3 bathrooms as N8 asks; the owner set 4
// in the table as the message said, and «تعارض بين الوصف والحقول في دورات المياه» stopped him: the brief
// still said «وحمامين». A count the brief states is changed in the brief. And «استخدام كل القيم» set the
// storeys after the villa fields, so the program line kept the one-storey reading until «التالي».
await check('a bathroom count the brief states is changed in the brief; the program line follows the storeys (N10)', () => {
  const FV1 = 'فيلا دورين على أرض 20 × 30 م، غرفة نوم ماستر بحمامها وثلاث غرف نوم، وحمامين، وغرفة سائق، ومطبخ 4 × 3.5 م، وصالة 6 × 5 م.';
  let error = null;
  try { villaProgram({bedrooms: '4', bathrooms: '3', driver: 'yes', levels: '2'}); } catch (e) { error = e; }
  assert.deepEqual([error?.code, error?.count, error?.least], ['VILLA_BATHROOMS_TOO_FEW', 3, 4]);
  const HINT = ' هذا العدد مقروء من وصفك («بحمامها وثلاث غرف نوم، وحمامين»)، فأضف في الوصف حمامًا واحدًا على ما ذكرته، ثم اضغط «اقرأ الأرقام من وصفي» ثم «استخدام كل القيم».';
  assert.equal(bathroomsHint(error, FV1), HINT);
  for (const more of ['وحمامين وحمام مشترك', 'وثلاث حمامات', 'و3 حمامات'])
    assert.equal(readVilla(FV1.replace('وحمامين', more)).bathrooms, 4, 'one bathroom more, as the hint says: ' + more);
  assert.equal(bathroomsHint(error, STARTER), null, 'no count in the brief: the table or the field holds it');
  assert.equal(bathroomsHint(error, FV1.replace('وحمامين', 'وثلاث حمامات')), null, 'the brief says another count');
  assert.equal(bathroomsHint(new Error('x'), FV1), null);
  const before = Object.fromEntries(['cwBrief', 'cwLevels', 'cwVillaBedrooms', 'cwVillaBathrooms', 'cwVillaDriver'].map(id => [id, $(id).value]));
  // The brief read into the villa fields while the storeys were still one: the guest WC serves the bedrooms.
  Object.assign($('cwBrief'), {value: FV1}); $('cwLevels').value = '1';
  $('cwVillaBedrooms').value = '4'; $('cwVillaDriver').value = 'yes'; $('cwVillaBathrooms').value = '3'; $('cwVillaBathrooms').fire('input');
  assert.match($('cwVillaSummary').textContent, /وتستخدم غرف النوم الأخرى دورة مياه الضيوف/);
  $('cwLevels').value = '2';   // «استخدام كل القيم» sets it without an event
  const useAll = {closest: sel => sel.split(',').includes('#cwUseAllBrief') ? useAll : null};
  for (const fn of root.listeners.click || []) fn({target: useAll});
  assert.equal($('cwVillaSummary').textContent, error.message + HINT);
  assert.throws(() => options.validate(), e => e.message === error.message + HINT);
  // A confirmed row the brief gave: the brief is changed, not the table alone.
  const rows = siteRows();
  rows.push({id: 'brief-9', metric: 'room_count', role: 'bathroom', expected: 3, source: 'requested', source_id: 'brief:text',
    evidence: 'بحمامها وثلاث غرف نوم، وحمامين', source_span: {start: 0, end: 1}, confirmed: true});
  $('cwVillaBathrooms').value = '';
  assert.throws(() => options.prepare({brief: FV1, requirements: rows}), e => e.message === error.message + HINT);
  $('cwVillaBathrooms').value = '4'; $('cwVillaBathrooms').fire('input');
  assert.match($('cwVillaSummary').textContent, /4 حمامات ودورات مياه .*وحمام مشترك لغرف النوم الأخرى/);
  for (const [id, value] of Object.entries(before)) $(id).value = value;
  $('cwVillaBathrooms').fire('input');
});

await check('an apartment brief keeps the apartment fields and cards', () => {
  $('cwBrief').value = 'أبغى عمارة سكنية في الرياض.'; $('cwBrief').fire('input');
  assert.equal($('cwVillaFields').hidden, true);
  assert.equal($('cwApartmentFields').hidden, false);
  assert.equal($('cwResidentialTitle').textContent, 'الشقق واحتياجات الأسرة');
  $('cwUnits').value = '4';
  options.prepare({brief: 'عمارة', requirements: []});
  assert.deepEqual(cards.map(c => c.card.querySelector('h2').textContent.replace(/ · مقترح لك$/, '')), ['صالة أوسع', 'غرف أكثر للأسرة', 'خصوصية الضيوف']);
  $('cwUnits').value = '';
  options.prepare({brief: 'عمارة', requirements: []});
  assert.deepEqual(cards.map(c => c.card.querySelector('h2').textContent), ['عنوان A', 'عنوان B', 'عنوان C'], 'generic text restored');
});

// Second check (26 Dec 2026): boxes typed for one kind of building, then another kind chosen, were
// dropped without a word. Those off the page are told apart from those on it, never forgotten.
await check('the boxes of another kind of building are told, and an example\'s are not his', () => {
  $('cwBrief').value = 'أبغى عمارة سكنية في الرياض.'; $('cwUnits').value = '8'; $('cwVillaDriver').value = 'yes'; $('cwCity').value = 'الدمام'; $('cwUnits').fire('input');
  const flat = options.boxes();
  assert.deepEqual([flat.home.villa, flat.home.units, flat.homes.length, flat.homes[0].driver], [false, '8', 1, 'yes']);
  $('cwUnits').value = '1'; $('cwBrief').value = 'أبغى فيلا في الرياض.'; $('cwBrief').fire('input');
  const house = options.boxes();
  assert.deepEqual([house.home.villa, house.home.driver, house.homes.length, house.homes[0].units], [true, 'yes', 1, '1']);
  $('cwType').value = 'warehouse'; $('cwType').fire('change');
  const store = options.boxes();
  assert.deepEqual(store.home, {city: 'الدمام'});
  assert.deepEqual([store.homes.length, store.homes[0].units, store.homes[1].driver], [2, '1', 'yes']);
  assert.equal(options.boxes(id => id === 'cwUnits').homes[0].units, '', 'a box that only follows an example');
  $('cwType').value = 'residential'; $('cwType').fire('change');
});

// Third release's check (26 Dec 2026): his own plan with no description and «فيلا» chosen: the villa's
// boxes were named as «لا تخص نوع مبناك» beside «نوع المبنى: فيلا، كما اخترته», and never sent.
await check('with no words that name the building, the type he chose decides whose boxes they are', () => {
  const at = (brief, type) => { $('cwBrief').value = brief; chosen = type; const {home, homes} = options.boxes(); return [home.villa, home.driver, homes.length]; };
  $('cwUnits').value = ''; $('cwVillaDriver').value = 'yes';
  assert.deepEqual(at('', 'villa'), [true, 'yes', 1]);
  assert.deepEqual(at('كما في مخططي المرفق.', 'villa'), [true, 'yes', 1], 'words that name no building');
  $('cwUnits').value = '8';
  assert.deepEqual(at('', 'villa'), [true, 'yes', 1], 'the flats typed before belong to another kind');
  $('cwUnits').value = '';
  assert.equal(at('', null)[0], false); assert.equal(at('', 'apartment')[0], false);
  assert.equal(at('عمارة من ثلاث شقق.', 'villa')[0], false, 'his words win');
  chosen = null; $('cwVillaDriver').value = 'no';
});

console.log('VILLA PROGRAM UI: ' + passed + ' passed, 0 failed');
