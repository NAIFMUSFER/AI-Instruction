// The quick generator's apartment cards and parking, after the regular-user QA of
// 2026-11-29 (R-3, R-6, R-16), on minimal DOMs with the shipped modules and the
// server's own checks. No browser, network or paid call.
//
// R-3  The site's example «عمارة بشقتين في كل دور» needs 9 stalls where the front
//      setback holds 6: «تلقائي» now places them under the building before any card
//      is offered and says so; an owner's own front-setback choice is told in two
//      sentences in step ١, never after a card was picked.
// R-6  Card B «غرف أكثر للأسرة» really has more bedrooms than A, or is not offered;
//      card A «صالة أوسع» plans the larger living room.
// R-16 The step-٢ call ceiling matches the paid dialog; the «متقدم» toggle reads what
//      it shows; «استبدال الوصف بهذا النص» replaces the fields the old text set.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import vm from 'node:vm';
import {readResidential, residentialOptions, APARTMENT_ISSUE_NAMES} from '../../public/app/core/residential-program.mjs';
import {analyzeBrief, buildBriefProgram} from '../../public/app/core/brief-program.mjs';
import {plotPreflight} from '../../public/app/core/plot-rules.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
let passed = 0;
const check = async (name, fn) => { await fn(); passed++; console.log('PASS', name); };
const python = (code, input) => {
  const out = spawnSync('python3', ['-c', 'import sys,json;sys.path.insert(0,' + JSON.stringify(ROOT) + ');sys.path.insert(0,'
    + JSON.stringify(path.join(ROOT, 'tests/remediation')) + ');' + code], {input: JSON.stringify(input), encoding: 'utf8', cwd: ROOT});
  assert.equal(out.status, 0, out.stderr);
  return JSON.parse(out.stdout.trim().split('\n').at(-1));
};
const source = readFileSync(path.join(ROOT, 'public/app/ui/connected-workspace.mjs'), 'utf8');
const STARTER = /\{id:'apartments', type:'residential', label:'عمارة بشقتين في كل دور', text:'([^']+)'\}/.exec(readFileSync(path.join(ROOT, 'public/app/ui/brief-review.mjs'), 'utf8'));
assert.ok(STARTER, 'the site example is found');
const EXAMPLE = STARTER[1].replace(/\\n/g, '\n');

await check('card B has more bedrooms than A, or is not offered; card A plans the larger living room', () => {
  const open = residentialOptions({units: 2, scope: 'per_level', levels: 2, width: 20, depth: 25});
  const [a, b, c] = open;
  assert.ok(open.every(o => o.offered));
  assert.ok(b.bedrooms > a.bedrooms, 'B adds a bedroom');
  assert.ok(a.areas.living > b.areas.living && a.areas.living > c.areas.living, 'A plans the larger living room');
  for (const bedrooms of [3, '2']) {
    const fixed = residentialOptions({units: 2, scope: 'per_level', levels: 2, width: 20, depth: 25, bedrooms});
    assert.deepEqual(fixed.map(o => [o.id, o.offered]), [['A', true], ['B', false], ['C', true]]);
    assert.ok(fixed.every(o => o.bedrooms === Number(bedrooms)));
  }
  const family = residentialOptions({units: 2, scope: 'per_level', levels: 2, width: 20, depth: 25, purpose: 'family'});
  assert.deepEqual(family.map(o => o.recommended), [false, true, false]);
  const familyFixed = residentialOptions({units: 2, scope: 'per_level', levels: 2, width: 20, depth: 25, purpose: 'family', bedrooms: 3});
  assert.deepEqual(familyFixed.map(o => o.recommended), [true, false, false], 'a card not offered is never the suggestion');
});

await check('the cards, the server checks and their Arabic names agree', () => {
  const server = python(`
import acs_apartment_quality as Q
print(json.dumps({'living': Q.LIVING_TARGET_M2, 'titles': Q.OPTION_TITLES, 'codes': list(Q.CODES),
                  'targets': {k: Q.card_targets(k) for k in 'ABC'}}, ensure_ascii=False))`, null);
  const cards = residentialOptions({units: 2, levels: 2, width: 20, depth: 25});
  for (const o of cards) {
    assert.equal(server.living[o.id], o.areas.living, 'living target ' + o.id);
    assert.equal(server.titles[o.id], o.title, 'title ' + o.id);
    const [w, d] = server.targets[o.id].living;
    assert.ok(Math.abs(w * d - o.areas.living) <= 0.5 && Math.max(w, d) <= 2 * Math.min(w, d), 'planner target ' + o.id);
    for (const role of ['bedroom', 'kitchen', 'bathroom', 'majlis']) {
      const [tw, td] = server.targets[o.id][role];
      assert.ok(Math.abs(tw * td - o.areas[role]) <= 0.5, role + ' target area');
    }
  }
  for (const code of server.codes) assert.ok(APARTMENT_ISSUE_NAMES[code], code);
  // Owner journey 2026-11-30: the residential access and room-width notes have their own titles.
  const access = python(`
import re, acs_residential_access as A
src = open(A.__file__, encoding='utf-8').read()
print(json.dumps(sorted(set(re.findall(r"'code':'([A-Z_]+)'", src)))))`, null);
  assert.ok(access.includes('ROOM_TOO_NARROW'), access);
  const pageNames = /const issueNames = (\{[^;]*\});/.exec(source)[1];
  for (const code of access) assert.ok(APARTMENT_ISSUE_NAMES[code] || pageNames.includes(code + ':'), 'a title for ' + code);
  assert.equal(APARTMENT_ISSUE_NAMES.ROOM_TOO_NARROW, 'غرفة أصغر أو أضيق من الحد الأدنى لاستخدامها');
});

// ── minimal DOM: the step-١ plot module and the step-٢ residential cards ───
const registry = new Map();
class Node {
  constructor(tag, attrs = {}) {
    Object.assign(this, {tagName: tag.toUpperCase(), listeners: {}, hidden: false, textContent: '', placeholder: '', value: '',
      checked: false, disabled: false, dataset: {}, children: [], options: []}, attrs);
  }
  addEventListener(kind, fn) { (this.listeners[kind] ||= []).push(fn); }
  fire(kind) { for (const node of [this, this.parent].filter(Boolean)) for (const fn of node.listeners[kind] || []) fn({target: this}); }
  dispatchEvent(event) { this.fire(event.type); return true; }
  after(node) { node.placed = true; if (node.id) registry.set(node.id, node); }
  before(node) { if (node.id) registry.set(node.id, node); }
  closest(sel) { return sel === 'article' ? this.card : this; }
  append(...nodes) { for (const n of nodes) { this.children.push(n); n.parent ||= this; } }
  insertBefore(node) { this.children.push(node); }
  replaceChildren(...nodes) { this.children = []; this.append(...nodes); }
  remove() { const holder = this.card || this.parent; if (holder) holder.children = holder.children.filter(n => n !== this); }
  querySelector(sel) {
    if (sel === '[data-residential-detail]') return this.children.find(n => 'residentialDetail' in n.dataset) || null;
    return this.children.find(n => n.tagName === sel.toUpperCase()) || null;
  }
  get selectedOptions() { return [this.options.find(o => o.value === this.value) || {textContent: ''}]; }
  set innerHTML(html) {
    for (const m of html.matchAll(/<(\w+)\b([^>]*)>/g)) {
      const id = /id="([^"]+)"/.exec(m[2])?.[1];
      if (!id) continue;
      const node = new Node(m[1], {id, type: /type="([^"]+)"/.exec(m[2])?.[1] || m[1], parent: this, hidden: /\bhidden\b/.test(m[2])});
      if (m[1] === 'select') {
        const body = html.slice(m.index, html.indexOf('</select>', m.index));
        node.options = [...body.matchAll(/<option value="([^"]*)">([^<]*)</g)].map(o => ({value: o[1], textContent: o[2]}));
        node.value = node.options[0]?.value ?? '';
      }
      registry.set(id, node);
    }
  }
}
const fields = {cwType: 'residential', cwBrief: EXAMPLE, cwWidth: '20', cwDepth: '25', cwLevels: '3', cwBldWidth: '', cwBldDepth: ''};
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
for (const {card} of cards) card.children.forEach(child => { child.card = card; });
const store = new Map();
globalThis.localStorage = {getItem: k => store.get(k) ?? null, setItem: (k, v) => store.set(k, String(v)), removeItem: k => store.delete(k)};
globalThis.document = {createElement: tag => new Node(tag)};
const root = {
  querySelector(sel) {
    if (sel.startsWith('#')) return registry.get(sel.slice(1)) || null;
    if (sel === '[data-step-panel="2"]') return panel;
    const option = /\[data-option="(\w)"\]/.exec(sel);
    return option ? cards.find(c => c.button.dataset.option === option[1]).button : null;
  },
  querySelectorAll: sel => sel === '[data-option]' ? cards.map(c => c.button) : [],
};
const $ = id => registry.get(id);
const {createResidentialOptions} = await import('../../public/app/ui/residential-options.mjs');
const {createPlotRules} = await import('../../public/app/ui/plot-rules.mjs');
let plot = null;
const issueNames = {};
const options = createResidentialOptions(root, {storageKey: () => 'draft:residential', api: async () => ({message: '', sources: []}),
  onError: e => { throw e; }, buildable: () => plot?.buildable() ?? null, issueNames, scopeNames: {}, parking: () => plot?.placement() ?? null});
plot = createPlotRules(root, {storageKey: () => 'draft:plot', issueNames, scopeNames: {}});
// What the example starter fills (brief-review.mjs syncStarterFields).
$('cwUnits').value = '2'; $('cwUnitsScope').value = 'per_level'; $('cwCity').value = 'الرياض';
const base = () => buildBriefProgram({brief: $('cwBrief').value, type: 'residential', width: '20', depth: '25', levels: '3',
  buildingWidth: '', buildingDepth: '', units: $('cwUnits').value, unitsScope: $('cwUnitsScope').value, rows: [], savedRequirements: []});
const titles = () => cards.map(c => c.card.querySelector('h2').textContent.replace(/ · مقترح لك$/, ''));
const requests = {};

await check('the site example with every default: the page asks where the parking goes; answered, the cards follow', () => {
  plot.fill();
  assert.equal($('cwPlotParking').value, 'auto');
  // Owner launch test 2026-12-02 (A-2): parking under the building takes the ground floor's two
  // flats, so it is asked with both answers, never assumed (it was placed there with a note).
  assert.equal(plot.placement(), null);
  assert.match(plot.question(), /^أين المواقف؟ 6 شقق تحتاج 9 مواقف، والارتداد الأمامي يتسع لـ6 مواقف فقط\. اختر: «تحت المبنى \(بيلوتي\)»: الدور الأرضي للمواقف والمدخل، فتصبح 4 شقق/);
  assert.equal($('cwParkingAsk').hidden, false);
  options.refresh();
  assert.equal($('cwResidentialSummary').textContent, 'شقتان في كل دور؛ الإجمالي 6 شقق.', 'nothing assumed yet: every flat asked for');
  const [, under, basement] = $('cwParkingAsk').children;
  assert.equal(basement.textContent, 'المواقف في قبو (6 شقق)');
  under.fire('click');
  assert.equal(plot.placement(), 'pilotis');
  assert.equal($('cwParkingAsk').hidden, true);
  assert.equal($('cwParkingNote').hidden, true, 'the owner\'s answer, not an assumption');
  assert.equal($('cwPlotAlert').hidden, true);
  // Live QA 2026-11-30 (N-7): «الإجمالي 6 شقق» stood right above «4 شقق في الأدوار فوقه».
  options.refresh();
  assert.equal($('cwResidentialSummary').textContent, 'شقتان في كل دور؛ الإجمالي 4 شقق في الأدوار فوق دور المواقف.');
  const note = options.prepare(base());
  assert.equal(note, '', 'every card is offered');
  assert.deepEqual(titles(), ['صالة أوسع', 'غرف أكثر للأسرة', 'خصوصية الضيوف']);
  for (const c of cards) {
    assert.equal(c.card.hidden, false); assert.equal(c.button.disabled, false);
    assert.match(c.card.querySelector('[data-residential-detail]').textContent, /^4 شقق؛ توزيعها على الأدوار: 2، 2 فوق دور أرضي للمواقف والمدخل\./);
  }
  for (const id of ['A', 'B', 'C']) {
    const sent = {...plot.command(), ...options.program(base(), id)};
    assert.equal(sent.plot.parking.placement, 'pilotis');
    assert.equal(plotPreflight(sent), null, 'card ' + id + ' passes the server preflight');
    requests[id] = sent;
  }
  const beds = id => requests[id].requirements.find(r => r.metric === 'room_count_per_unit' && r.role === 'bedroom').expected;
  assert.ok(beds('B') > beds('A'), 'B sends more bedrooms per flat than A');
});

await check('the server admits every card of the example; card A, laid out, is approvable with no livability note', () => {
  const out = python(`
import copy
import acs_workspace_service as S, acs_plot_layout as L, acs_apartment_quality as Q
from test_connected_workspace import WorkspaceLifecycle, Runner, PROJECT, ACTOR
requests = json.load(sys.stdin)
placements = {}
for option, c in requests.items():
    cmd = S.generation_command({'action':'generate','job_id':'00000000-0000-4000-8000-00000000000'+str(len(placements)+1),
        'brief':c['brief'],'requirements':c['requirements'],'option':option,'confirmed':True,'max_provider_calls':8,
        'expected_head':None,'plot':c['plot']})
    placements[option] = S.plot_rules(cmd)['parking']
a = requests['A']
rules = S.plot_rules({'plot': a['plot'], 'brief': a['brief'], 'requirements': a['requirements'], 'option': 'A'})
building = L.propose(a['brief'], a['requirements'], rules)
fixture = WorkspaceLifecycle(); fixture.setUp()
try:
    rid = S.generate_and_save(fixture.store, PROJECT, ACTOR, {'action':'generate','job_id':'00000000-0000-4000-8000-000000000009',
        'brief':a['brief'],'requirements':a['requirements'],'option':'A','confirmed':True,'max_provider_calls':8,
        'expected_head':None,'plot':a['plot']}, runner=Runner(building))
    view = S.view(fixture.store, PROJECT, ACTOR)
    print(json.dumps({'placements': placements, 'can_approve': view['authority']['can_approve_concept'],
                      'apt': [f['code'] for f in view['review_findings'] if str(f.get('code')).startswith('APT_')],
                      'blocking': [f['code'] for f in view['review_findings'] if f.get('severity') != 'advisory']}))
finally:
    fixture.tearDown()`, requests);
  for (const id of ['A', 'B', 'C']) assert.deepEqual([out.placements[id].placement, out.placements[id].required, out.placements[id].capacity_estimate], ['pilotis', 6, 11]);
  assert.deepEqual(out.blocking, []);
  assert.deepEqual(out.apt, []);
  assert.equal(out.can_approve, true);
});

await check('a fixed bedroom count: «غرف أكثر للأسرة» is not offered and cannot be sent', () => {
  $('cwBedrooms').value = '3';
  const note = options.prepare(base());
  assert.equal(note, 'لا نعرض «غرف أكثر للأسرة» لأنك حددت عدد غرف النوم في الشقة؛ امسح الرقم لعرضه.');
  assert.deepEqual(cards.map(c => c.card.hidden), [false, true, false]);
  assert.deepEqual(cards.map(c => c.button.disabled), [false, true, false]);
  assert.throws(() => options.program(base(), 'B'), /غير معروض/);
  assert.equal(options.program(base(), 'A').requirements.find(r => r.metric === 'room_count_per_unit' && r.role === 'bedroom').expected, 3);
  $('cwBedrooms').value = '';
  options.prepare(base());
  assert.deepEqual(cards.map(c => c.card.hidden), [false, false, false], 'cleared: all three again');
});

// ── the shipped step-١ submit check, run on stubs ───────────────────────────
const slice = (from, to) => { const i = source.indexOf(from); assert.ok(i > 0, from); return source.slice(i, source.indexOf(to, i)); };
const upfront = slice("const UPFRONT_CODES=", '// Step ٢\'s note on the call ceiling');
await check('an owner\'s own front-setback choice that cannot hold the stalls is said in step ١, before the cards', () => {
  const submit = slice("$('cwBriefForm').addEventListener('submit'", '\n  const designer=');
  assert.ok(submit.indexOf('upfrontRefusal(') > 0 && submit.indexOf('upfrontRefusal(') < submit.indexOf('step(2'), 'checked before step ٢');
  assert.match(submit, /if\(refused\)\{backToPlot\(\);status\(refusalLine\(refused\),true\);return;\}/);
  const context = vm.createContext({$, root, plotRules: plot, residentialOptions: options, briefReader: {command: () => ({})}, typePick: {chosen: () => ''}});
  vm.runInContext(upfront, context);
  assert.equal(context.upfrontRefusal(base()), '', '«تلقائي» holds the stalls: nothing to say');
  $('cwPlotParking').value = 'front_setback'; $('cwPlotParking').fire('change');
  options.prepare(base());
  assert.equal($('cwResidentialSummary').textContent, 'شقتان في كل دور؛ الإجمالي 6 شقق.', 'flats on every floor: 3 × 2');
  assert.equal(context.upfrontRefusal(base()), 'المواقف المطلوبة 9 (1.5 لكل شقة × 6 شقق) ولا يتسع الارتداد الأمامي إلا لـ6. قلّل «عدد المواقف» إلى 6، أو اختر في «مكان المواقف» «تحت المبنى» أو «في قبو».');
  assert.equal($('cwPlotAlert').textContent, context.upfrontRefusal(base()), 'the same words above the confirmation');
  // Final audit FA-4: «التالي» does not repeat what the alert says; it says where the ways out are.
  assert.equal($('cwPlotAlert').hidden, false);
  assert.equal(context.refusalLine(context.upfrontRefusal(base())), 'لم ننتقل إلى التصاميم لأن المواقف لا تتسع. غيّر «عدد المواقف» أو «مكان المواقف» كما في التنبيه فوق مربع التأكيد.');
  assert.ok(!$('cwPlotSummary').textContent.includes('ولا يتسع'), 'nor does the plot summary: '+$('cwPlotSummary').textContent);
  assert.match($('cwPlotSummary').textContent, /المواقف المطلوبة 9 \(افتراض نظامي: 1\.5 موقف لكل شقة × 6 شقق مقربة للأعلى\)؛ السعة التقديرية 6 في الارتداد الأمامي، أقل من المطلوب\./);
  assert.equal(context.refusalLine('المواقف تحت المبنى تحتاج دورين على الأقل.'), 'المواقف تحت المبنى تحتاج دورين على الأقل.', 'a refusal the alert does not show is said in full');
  $('cwPlotParking').value = 'none'; $('cwPlotParking').fire('change');
  options.prepare(base());
  assert.equal(context.upfrontRefusal(base()), '', 'a basement: nothing short');
  $('cwPlotParking').value = 'auto'; $('cwPlotParking').fire('change');
});

await check('step ٢ states the call ceiling the paid dialog will send', () => {
  assert.ok(!source.includes('بحد أعلى 12 طلبًا'), 'no fixed number in the markup');
  const nodes = {cwBudget: {value: '12'}, cwDesignerHint: {textContent: ''}};
  const code = slice('function generationCalls(program,requirements){', '// Audit UXD-02: a start refused') + slice('function callsHint(){', '\nfunction syncDesignerHint(');
  // The default is 12 (live 2026-12-12); a limit chosen lower is sent as chosen, whatever the storeys.
  for (const [budget, reading, words] of [['12', {}, 'بحد أعلى 12 طلبًا'], ['12', {program: {levels: [{}, {}, {}]}}, 'بحد أعلى 12 طلبًا'], ['10', {program: {levels: [{}, {}, {}]}}, 'بحد أعلى 10 طلبات'], ['6', {program: {levels: [{}, {}, {}]}}, 'بحد أعلى 6 طلبات'], ['3', {}, 'بحد أعلى 3 طلبات']]) {
    nodes.cwBudget.value = budget;
    const context = vm.createContext({$: id => nodes[id], briefReader: {command: () => reading}});
    vm.runInContext(code, context);
    context.callsHint();
    assert.ok(nodes.cwDesignerHint.textContent.startsWith('هذه البدائل توزّع الغرف ' + words + '.'), nodes.cwDesignerHint.textContent);
  }
  assert.match(source, /if\(n===2\)callsHint\(\);/, 'refreshed whenever step ٢ opens');
});

await check('the «متقدم» toggle reads what it shows, also back in step ١', () => {
  const code = slice('function designerFirst(on){', '// The parking refusal this brief');
  const classes = new Set(['cw-quick-open']);
  const brief = {parentElement: 'form'}, card = {parentElement: 'form', previousElementSibling: brief, after() {}}, form = {after() {}};
  const quick = {hidden: false, textContent: 'إخفاء التوليد السريع', attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }};
  const shown = [];
  let counted = 0;   // the counter under the description follows the way on shown (its limit)
  const context = vm.createContext({
    $: id => ({cwDesigner: card, cwQuickToggle: quick, cwBrief: brief, cwBriefForm: form})[id],
    root: {classList: {toggle: (c, on) => on ? classes.add(c) : classes.delete(c), contains: c => classes.has(c), remove: c => classes.delete(c)}},
    step: n => shown.push('step' + n), plotRules: {show: () => shown.push('plot')},
    briefEditor: {syncCount: () => counted++},
  });
  vm.runInContext(code, context);
  context.designerFirst(false);   // the designer card leaves: the quick fields close
  assert.equal(classes.has('cw-quick-open'), false);
  assert.equal(quick.textContent, 'التوليد السريع وتعديل الأرقام بنفسك (متقدم)');
  assert.equal(quick.attrs['aria-expanded'], 'false');
  context.designerFirst(true);    // back: still closed, and saying so
  assert.equal(quick.textContent, 'التوليد السريع وتعديل الأرقام بنفسك (متقدم)');
  const before = counted;
  context.backToPlot();           // a parking refusal opens the fields it points to
  assert.equal(classes.has('cw-quick-open'), true);
  assert.equal(quick.textContent, 'إخفاء التوليد السريع');
  assert.ok(counted > before, 'the description counter takes the quick generator\'s limit');
  assert.deepEqual(shown, ['step1', 'plot']);
});

// ── «استبدال الوصف بهذا النص» on the brief editor ───────────────────────────
await check('replacing the description with an example replaces the fields the old text set', async () => {
  const ids = new Map();
  class El {
    constructor(tag) { Object.assign(this, {tagName: tag.toUpperCase(), listeners: {}, children: [], dataset: {}, hidden: false, value: '', textContent: '', checked: false}); }
    set id(v) { this._id = v; ids.set(v, this); }
    get id() { return this._id; }
    addEventListener(kind, fn, capture) { (this.listeners[kind] ||= []).push(fn); }
    dispatchEvent(ev) { let node = this; const e = {type: ev.type, target: this}; while (node) { for (const fn of node.listeners[ev.type] || []) fn(e); node = ev.bubbles ? node.parent : null; } return true; }
    click() { this.dispatchEvent({type: 'click', bubbles: false}); }
    append(...nodes) { for (const n of nodes) { this.children.push(n); n.parent = this; } }
    replaceChildren(...nodes) { this.children = []; this.append(...nodes); }
    prepend(node) { this.children.unshift(node); node.parent = this; }
    after(...nodes) { for (const n of nodes) n.parent = this.parent; }
    before(node) { node.parent = this.parent; }
    closest() { return this; }
    focus() {}
    remove() {}
    setAttribute() {}
    setSelectionRange() {}
    matches() { return false; }
  }
  globalThis.document = {createElement: tag => new El(tag)};
  globalThis.localStorage = {getItem: () => null, setItem() {}, removeItem() {}};
  const form = new El('form'); form.id = 'cwBriefForm';
  const make = (id, tag = 'input', value = '') => { const n = new El(tag); n.id = id; n.value = value; n.parent = form; return n; };
  make('cwType', 'select', 'residential'); make('cwBrief', 'textarea', 'عمارة على أرض ٣٠ × ٤٠ م من ٥ أدوار، ٤ شقق في كل دور.');
  make('cwWidth', 'input', '30'); make('cwDepth', 'input', '40'); make('cwLevels', 'input', '5');
  make('cwUnits', 'input', '4'); make('cwUnitsScope', 'select', 'per_level'); make('cwCity', 'input', 'جدة');
  make('cwBedrooms', 'input', '4'); make('cwBathrooms', 'input', '3'); make('cwConfirmed', 'input');
  make('cwRequirements', 'tbody'); make('cwAddRequirement', 'button');
  const label = new El('label');
  const page = {querySelector: sel => sel === 'label[for="cwBrief"]' ? label : ids.get(sel.slice(1)) || null};
  const {createBriefEditor} = await import('../../public/app/ui/brief-review.mjs?replace');
  // The rooms' and the land's boxes are their own modules' (the workspace empties them: ui/step-one.mjs).
  const {restoreFields} = await import('../../public/app/ui/step-one.mjs');
  createBriefEditor(page, {storageKey: () => 'draft', onError: e => { throw e; },
    onReplace: () => restoreFields(id => ids.get(id), ['cwBedrooms', 'cwBathrooms'], null)});
  const starters = [];
  const walk = n => { if (n.dataset?.briefStarter) starters.push(n); n.children.forEach(walk); };
  walk(ids.get('cwBriefStarters'));
  const apartments = starters.find(b => b.dataset.briefStarter === 'apartments');
  apartments.click();                                     // the description is not empty: a preview opens
  assert.equal(ids.get('cwBrief').value.startsWith('عمارة على أرض ٣٠'), true, 'nothing replaced yet');
  ids.get('cwReplaceBrief').click();
  assert.equal(ids.get('cwBrief').value, EXAMPLE);
  assert.deepEqual(['cwWidth', 'cwDepth', 'cwLevels', 'cwUnits', 'cwUnitsScope', 'cwCity', 'cwBedrooms', 'cwBathrooms'].map(id => String(ids.get(id).value)),
    ['20', '25', '3', '2', 'per_level', 'الرياض', '', '']);
});

// Owner 2026-11-30: «موجود بس أمثلة لعمائر — أضف مستودعات ووش ممكن للموقع يسوي».
// «ابدأ بمثال وعدّله» shows the range the designer takes: each example fills the
// description, the land and the floors; a residential or warehouse example sets the
// quick generator's type; any other is offered with the AI designer only and is
// routed to it. A phone sees six and «المزيد من الأمثلة».
await check('the examples show the range, set their type, and route the others to the designer', async () => {
  const ids = new Map(), stored = new Map();
  class El {
    constructor(tag) { Object.assign(this, {tagName: tag.toUpperCase(), listeners: {}, children: [], dataset: {}, attributes: {}, hidden: false, value: '', textContent: '', checked: false}); }
    set id(v) { this._id = v; ids.set(v, this); }
    get id() { return this._id; }
    addEventListener(kind, fn) { (this.listeners[kind] ||= []).push(fn); }
    dispatchEvent(ev) { let node = this; const e = {type: ev.type, target: this}; while (node) { for (const fn of node.listeners[ev.type] || []) fn(e); node = ev.bubbles ? node.parent : null; } return true; }
    click() { this.dispatchEvent({type: 'click', bubbles: false}); }
    append(...nodes) { for (const n of nodes) { this.children.push(n); n.parent = this; } }
    replaceChildren(...nodes) { this.children = []; this.append(...nodes); }
    prepend(node) { this.children.unshift(node); node.parent = this; }
    after(...nodes) { for (const n of nodes) n.parent = this.parent; }
    before(node) { node.parent = this.parent; }
    closest() { return this; }
    focus() { focused = this; }
    remove() {}
    setAttribute(k, v) { this.attributes[k] = String(v); }
    getAttribute(k) { return this.attributes[k] ?? null; }
    setSelectionRange() {}
    matches() { return false; }
  }
  let focused = null;
  globalThis.document = {createElement: tag => new El(tag)};
  globalThis.localStorage = {getItem: k => stored.get(k) ?? null, setItem: (k, v) => stored.set(k, v), removeItem: k => stored.delete(k)};
  const form = new El('form'); form.id = 'cwBriefForm';
  const make = (id, tag = 'input', value = '') => { const n = new El(tag); n.id = id; n.value = value; n.parent = form; return n; };
  make('cwType', 'select', 'residential'); make('cwBrief', 'textarea', '');
  for (const id of ['cwWidth', 'cwDepth', 'cwLevels', 'cwUnits', 'cwCity', 'cwBedrooms', 'cwBathrooms', 'cwConfirmed']) make(id);
  make('cwUnitsScope', 'select', 'total'); make('cwRequirements', 'tbody'); make('cwAddRequirement', 'button');
  const typeChanges = []; ids.get('cwType').addEventListener('change', () => typeChanges.push(ids.get('cwType').value));
  const label = new El('label');
  const page = {querySelector: sel => sel === 'label[for="cwBrief"]' ? label : ids.get(sel.slice(1)) || null};
  const {createBriefEditor, briefStarters, readyPictures, SHOWN_STARTERS, briefLength, overLimitText} = await import('../../public/app/ui/brief-review.mjs?examples');
  const routedTo = [];
  let limit = 20000;
  const editor = createBriefEditor(page, {storageKey: () => 'draft', onError: e => { throw e; }, onDesignerExample: s => routedTo.push(s.id), briefLimit: () => limit});
  const group = ids.get('cwBriefStarters'), buttons = () => group.children.find(n => n.className === 'cw-starter-buttons').children;
  const shown = () => buttons().filter(b => !b.hidden).map(b => b.dataset.briefStarter || b.id);
  const chip = id => buttons().find(b => b.dataset.briefStarter === id);

  // Every example is one building the designer can deliver, on a stated plot with its floors.
  // No clinic: healthcare is closed during the trial (readiness FB-01, test_trial_type_chips).
  const required = ['مستودع أغذية بأرصفة تحميل', 'مستودع تبريد صغير', 'مبنى مكاتب', 'فيلا بمسبح وحديقة',
    'استراحة بمسبح وجلسات', 'معرض مع مستودع خلفي', 'ورشة صيانة سيارات', 'عمارة بشقتين في كل دور', 'فيلا عائلية', 'عمارة بفناء داخلي'];
  for (const name of required) assert.ok(briefStarters.some(s => s.label === name), name);
  assert.equal(new Set(briefStarters.map(s => s.id)).size, briefStarters.length, 'one id each');
  // The first screen shows a ready design by a picture of its own model: the file is there, a JPEG and light.
  assert.ok(Object.keys(readyPictures).every(id => briefStarters.some(s => s.id === id)), 'each names an example');
  for (const picture of Object.values(readyPictures)) {
    const file = readFileSync(path.join(ROOT, 'public', picture));
    assert.ok(file[0] === 0xff && file[1] === 0xd8 && file.length < 60000, picture + ' ' + file.length);
  }
  assert.ok(briefStarters.every(s => [null, 'residential', 'warehouse'].includes(s.type)));
  assert.ok(!briefStarters.some(s => /مستشفى|عياد/.test(s.text)), 'no hospital or clinic');
  for (const s of briefStarters) {
    const asked = analyzeBrief(s.text).candidates.filter(c => c.source === 'requested');
    const one = metric => { const found = asked.filter(c => c.metric === metric); assert.equal(found.length, 1, s.id + ' states ' + metric + ' once'); return found[0].expected; };
    const [width, depth, levels] = ['site_width_m', 'site_depth_m', 'level_count'].map(one);
    // A warehouse's plot also holds its truck yard: the ready food warehouse (2026-12-09)
    // was delivered in one design on 73 × 80 m.
    assert.ok(width * depth >= 300 && width * depth <= (s.type === 'warehouse' ? 6000 : 5000), s.id + ': a realistic plot, ' + width * depth + ' m²');
    assert.ok(levels <= 4, s.id + ': one design, at most four floors');
    if (s.type === null) assert.ok(/الارتداد/.test(s.text), s.id + ': its setbacks are stated');
    // The quick generator's program reads (a counted dock is confirmed from «اقرأ الأرقام من وصفي»).
    if (s.type) buildBriefProgram({brief: s.text, type: s.type, width, depth, levels, savedRequirements: [],
      rows: asked.filter(c => !['site_width_m', 'site_depth_m', 'level_count'].includes(c.metric)).map(c => ({metric: c.metric, role: c.role, expected: c.expected}))});
  }
  // The server's quick generator reads each typed example as its own type.
  const detected = python('import acs_programs as P;from acs_understand import _is_residential as R;d=json.load(sys.stdin);'
    + 'print(json.dumps([("residential" if R(P.detect_type(t)) else P.detect_type(t)) for t in d]))', briefStarters.filter(s => s.type).map(s => s.text));
  assert.deepEqual(detected, briefStarters.filter(s => s.type).map(s => s.type), 'the quick generator detects the type each example sets');

  // Without the designer: the examples the quick generator makes, six and «المزيد».
  const quick = briefStarters.filter(s => s.type);
  assert.deepEqual(shown(), [...quick.slice(0, SHOWN_STARTERS).map(s => s.id), 'cwMoreStarters', 'custom']);
  assert.equal(SHOWN_STARTERS, 6);
  // With the designer (the workspace's state): the range, the designer-only ones among the first six.
  editor.setDesigner(true);
  assert.deepEqual(shown(), ['apartments', 'poolvilla', 'foodstore', 'offices', 'showroom', 'villa', 'cwMoreStarters', 'custom']);
  const more = ids.get('cwMoreStarters');
  assert.deepEqual([more.textContent, more.getAttribute('aria-expanded')], ['المزيد من الأمثلة (6)', 'false']);
  more.click();
  assert.deepEqual(shown(), [...briefStarters.map(s => s.id), 'cwMoreStarters', 'custom'], 'all twelve, in place');
  assert.deepEqual([more.textContent, more.getAttribute('aria-expanded'), focused], ['أمثلة أقل', 'true', chip('courtyard')]);
  more.click(); more.click();

  // A warehouse example sets the type as «نوع المبنى» would, and fills the land and floors.
  chip('foodstore').click();
  assert.equal(ids.get('cwBrief').value, briefStarters.find(s => s.id === 'foodstore').text);
  assert.deepEqual(typeChanges, ['warehouse']);
  assert.deepEqual(['cwType', 'cwWidth', 'cwDepth', 'cwLevels'].map(id => String(ids.get(id).value)), ['warehouse', '73', '80', '2']);
  assert.equal(ids.get('cwStarterRoute').hidden, true);
  assert.equal(editor.designerExample(), null);
  // A showroom is not the quick generator's: the type stays, the note says where it goes.
  chip('showroom').click(); ids.get('cwReplaceBrief').click();
  assert.equal(ids.get('cwBrief').value, briefStarters.find(s => s.id === 'showroom').text);
  assert.deepEqual(typeChanges, ['warehouse'], 'no type is set for it');
  assert.deepEqual(['cwWidth', 'cwDepth', 'cwLevels'].map(id => String(ids.get(id).value)), ['20', '40', '2']);
  assert.deepEqual(routedTo, ['showroom']);
  assert.deepEqual(editor.designerExample(), {id: 'showroom', label: 'معرض مع مستودع خلفي'});
  assert.equal(ids.get('cwStarterRoute').hidden, false);
  assert.equal(ids.get('cwStarterRoute').textContent,
    '«معرض مع مستودع خلفي» يصمّمه «صمّم بالذكاء الاصطناعي» أدناه؛ التوليد السريع للسكني والمستودعات فقط. عدّل الوصف كما تريد، ثم اضغط «صمّم المشروع بالكامل».');
  assert.equal(JSON.parse(stored.get('draft')).designerExample, 'showroom', 'the draft keeps where it goes');
  // Editing keeps it; a residential example sets the type back; the draft restores it.
  ids.get('cwBrief').value += '\nأبغى مدخلًا للشاحنات.'; ids.get('cwBrief').dispatchEvent({type: 'input', bubbles: true});
  assert.equal(editor.designerExample()?.id, 'showroom');
  editor.fill(null, null);
  assert.equal(editor.designerExample()?.id, 'showroom', 'restored from the draft');
  assert.equal(ids.get('cwStarterRoute').hidden, false);
  // Pasting a new project over an example clears its route, even when the text never passes through empty.
  const another = 'عمارة سكنية على أرض 30 × 45 م، ثلاث شقق في كل دور، خمسة أدوار.';
  ids.get('cwBrief').value = another; ids.get('cwBrief').dispatchEvent({type:'input',bubbles:true});
  assert.equal(editor.designerExample(), null);
  assert.equal(ids.get('cwStarterRoute').hidden, true);
  editor.fill(null,null);
  assert.equal(ids.get('cwBrief').value,another);
  assert.equal(editor.designerExample(),null,'the replaced example cannot reassert its route on reload');
  chip('poolvilla').click(); ids.get('cwReplaceBrief').click();
  assert.deepEqual(typeChanges, ['warehouse', 'residential']);
  assert.equal(editor.designerExample(), null); assert.equal(ids.get('cwStarterRoute').hidden, true);
  // «اكتب وصفك بنفسك» ends it, and so does an emptied description; without the designer nothing is routed.
  chip('offices').click(); ids.get('cwReplaceBrief').click();
  assert.equal(editor.designerExample()?.id, 'offices');
  chip('custom').click();
  assert.equal(editor.designerExample(), null);
  chip('workshop').click(); ids.get('cwReplaceBrief').click();
  assert.equal(editor.designerExample()?.id, 'workshop');
  ids.get('cwBrief').value = ''; ids.get('cwBrief').dispatchEvent({type: 'input', bubbles: true});
  assert.equal(editor.designerExample(), null);
  chip('istiraha').click();
  editor.setDesigner(false);
  assert.equal(editor.designerExample(), null, 'no designer, nothing routed to it');
  assert.ok(!shown().includes('istiraha') && !buttons().some(b => b.dataset.briefStarter === 'istiraha'), 'nor offered');

  // The counter under the description (owner 2026-11-30): counted as the server
  // counts (code points of the trimmed text), red from 90%, both numbers over it.
  const count = ids.get('cwBriefCount'), type = text => { ids.get('cwBrief').value = text; ids.get('cwBrief').dispatchEvent({type: 'input', bubbles: true}); };
  assert.equal(ids.get('cwBrief').getAttribute('aria-describedby'), 'cwBriefCount');
  assert.equal(briefLength('  أبغى 😀 \n'), 6, 'trimmed, and a character outside the BMP is one');
  type('');
  assert.deepEqual([count.hidden, count.textContent], [true, '']);
  type('ب'.repeat(17999));
  assert.deepEqual([count.textContent, count.className], ['\u200e17999 من \u200e20000 حرف', 'cw-muted cw-brief-count']);
  type('ب'.repeat(18000));
  assert.equal(count.className, 'cw-muted cw-brief-count cw-near', '90% of the limit');
  type('ب'.repeat(20000));
  assert.deepEqual([count.textContent, count.className], ['\u200e20000 من \u200e20000 حرف', 'cw-muted cw-brief-count cw-near'], 'the limit itself is allowed');
  type(' ' + 'ب'.repeat(20001) + ' ');
  assert.deepEqual([count.textContent, count.className], [overLimitText(20001, 20000), 'cw-muted cw-brief-count cw-over']);
  assert.equal(overLimitText(20001, 20000), 'الوصف \u200e20001 حرف، والحد \u200e20000 حرف. اختصره ثم أرسله.');
  limit = 58000; editor.syncCount();
  assert.deepEqual([count.textContent, count.className], ['\u200e20001 من \u200e58000 حرف', 'cw-muted cw-brief-count'], 'another way on, its own limit');
  // The page and the server word an over-long description alike.
  assert.equal(overLimitText(23456, 20000), python('import acs_designer_workspace as D;print(json.dumps(D.brief_length_message(23456)))', null));
});

await check('«اقرأ الأرقام من وصفي» fills an empty «المدينة» from the description and keeps a typed one', () => {
  // Launch test round 2 (A-101): «عمارة … في الرياض» left «المدينة» empty; only an example filled it.
  $('cwBrief').value = 'عمارة سكنية في جدة على أرض 20 × 25 م.';
  $('cwCity').value = '';
  $('cwReadBrief').fire('click');
  assert.equal($('cwCity').value, 'جدة');
  $('cwCity').value = 'الدمام';
  $('cwReadBrief').fire('click');
  assert.equal($('cwCity').value, 'الدمام', 'the city he typed stays');
  $('cwBrief').value = 'عمارة سكنية من ثلاثة أدوار.'; $('cwCity').value = '';
  $('cwReadBrief').fire('click');
  assert.equal($('cwCity').value, '', 'no city named: the field stays empty');
});

await check('«مواقف في القبو» read from the description sets «مكان المواقف» «في قبو»; a placement he chose stays', () => {
  // Launch test round 3 (L3-5): it stayed «تلقائي», and «التالي» asked «أين المواقف؟».
  const LIVE = 'عمارة سكنية في الرياض على أرض 20 × 25 م، الشارع جنوب، ثلاثة أدوار، شقتان في كل دور، كل شقة 3 غرف نوم و3 دورات مياه وصالة 5 × 4 ومطبخ 3.5 × 3، مواقف في القبو';
  assert.equal(readResidential(LIVE).parking, 'none');
  for (const words of ['مواقف السيارات بالقبو', 'قبو للمواقف', 'موقف سيارات في البدروم', 'parking in the basement'])
    assert.equal(readResidential('عمارة من ثلاثة أدوار، ' + words).parking, 'none', words);
  for (const words of ['قبو للمخازن', 'مواقف أمام المبنى', 'عمارة من ثلاثة أدوار'])
    assert.equal(readResidential(words).parking, undefined, words);
  $('cwBrief').value = LIVE; $('cwUnits').value = '2'; $('cwUnitsScope').value = 'per_level'; $('cwLevels').value = '3';
  $('cwPlotParking').value = 'auto'; $('cwPlotParking').fire('change');
  assert.match(plot.question(), /^أين المواقف؟/, 'before: the page would ask');
  $('cwConfirmed').checked = true;
  $('cwReadBrief').fire('click');
  assert.equal($('cwPlotParking').value, 'none');
  assert.equal(plot.placement(), 'none');
  assert.equal(plot.question(), '', 'no «أين المواقف؟» after «التالي»');
  assert.equal($('cwParkingAsk').hidden, true);
  assert.equal($('cwConfirmed').checked, false, 'a changed plot is confirmed again');
  assert.equal(JSON.parse(localStorage.getItem('draft:plot')).cwPlotParking, 'none', 'kept in the draft');
  assert.equal($('cwStreet').value, 'S', '«الشارع جنوب»');
  $('cwPlotParking').value = 'pilotis'; $('cwPlotParking').fire('change');
  $('cwReadBrief').fire('click');
  assert.equal($('cwPlotParking').value, 'pilotis', 'his own choice stays');
  $('cwPlotParking').value = 'auto'; $('cwPlotParking').fire('change');
});

console.log('APARTMENT OPTIONS UI: ' + passed + ' passed, 0 failed');
