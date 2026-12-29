// S0-03 (stage 0, brief A03) and FB-04: «بدون قبو» is a requirement. When the owner's words
// rule a basement out, nothing on the page offers one: the parking question and its button,
// «مكان المواقف», the preflight reason, the parking read from the description and the free
// apartment draft. Every other answer stays as it was. No browser or network.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import {NO_BASEMENT_CHOICE, PLACEMENT_CHOICES, basementRuledOut, noBasementWhy, placementName, plotPreflight, preview} from '../../public/app/core/plot-rules.mjs';
import {readResidential} from '../../public/app/core/residential-program.mjs';
import {apartmentFromBrief} from '../../public/app/core/local-apartment.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
let passed = 0, failed = 0;
const check = (name, fn) => {
  try { fn(); passed++; console.log('PASS', name); }
  catch (e) { failed++; console.log('FAIL', name, '\n', e?.stack || e); }
};
const python = (code, input) => {
  const out = spawnSync('python3', ['-c', 'import sys,json;sys.path.insert(0,' + JSON.stringify(ROOT) + ');' + code],
    {input: JSON.stringify(input), encoding: 'utf8', cwd: ROOT, env: {...process.env, ACS_ENV: 'test'}});
  assert.equal(out.status, 0, out.stderr);
  return JSON.parse(out.stdout);
};

// The owner's words, as he wrote them, and the words the page quotes back.
const RULED = [
  ['عمارة سكنية، بدون قبو', 'بدون قبو'],
  ['عمارة سكنية، مابي قبو', 'مابي قبو'],
  ['عمارة سكنية، ما نبي بدروم', 'ما نبي بدروم'],
  ['عمارة سكنية، بدون بيسمنت', 'بدون بيسمنت'],
  ['عمارة سكنية، القبو ماله داعي', 'القبو ماله داعي'],
  ['عمارة سكنية، القبو مو لازم', 'القبو مو لازم'],
  ['عمارة سكنية، بلا قبو', 'بلا قبو'],
  ['عمارة سكنية، قبو لا', 'قبو لا'],
];
const NOT_RULED = ['عمارة سكنية', 'عمارة سكنية مع قبو', 'عمارة سكنية، لا بد من قبو', 'عمارة سكنية، ما يكون بدون قبو', 'عمارة سكنية، مواقف في القبو'];

check('the page and the server read the same ruled-out basement', () => {
  const briefs = [...RULED.map(([b]) => b), ...NOT_RULED];
  const server = python('import acs_plot_rules as P\nprint(json.dumps([P.basement_ruled_out(b) for b in json.load(sys.stdin)], ensure_ascii=False))', briefs);
  assert.deepEqual(briefs.map(basementRuledOut), server);
  for (const [brief, words] of RULED) assert.equal(basementRuledOut(brief), words, brief);
  for (const brief of NOT_RULED) assert.equal(basementRuledOut(brief), null, brief);
});

check('«مكان المواقف» names «none» for what it does when a basement is ruled out', () => {
  assert.equal(placementName('none', 'بدون قبو'), NO_BASEMENT_CHOICE);
  assert.equal(placementName('none', null), PLACEMENT_CHOICES.none);
  for (const key of ['auto', 'front_setback', 'pilotis']) assert.equal(placementName(key, 'بدون قبو'), PLACEMENT_CHOICES[key]);
  assert.equal(noBasementWhy('مابي قبو'), '؛ لا نقترح القبو لأن وصفك يقول «مابي قبو»');
  assert.equal(noBasementWhy(null), '');
  assert.ok(!NO_BASEMENT_CHOICE.includes('قبو'));
});

// 6 flats need 9 stalls; the 20 m front setback holds 6.
const SHORT = {levels: 3, units: 6, width: 20, depth: 25, streets: ['N'], placement: 'front_setback'};
const requirements = [['site_width_m', 20], ['site_depth_m', 25], ['level_count', 3], ['unit_count', 6]]
  .map(([metric, expected]) => ({metric, expected, status: 'confirmed'}));
const preflight = brief => plotPreflight({brief, plot: {streets: ['N'], parking: {placement: 'front_setback'}}, requirements});

check('the shortfall offers no basement when the brief rules one out, and says why', () => {
  for (const [brief, words] of RULED) {
    const warning = preview({...SHORT, noBasement: basementRuledOut(brief)}).warnings.find(w => w.includes('مكان المواقف'));
    assert.ok(warning.endsWith('اختر في «مكان المواقف» «تحت المبنى» أو «' + NO_BASEMENT_CHOICE + '»؛ لا نقترح القبو لأن وصفك يقول «' + words + '».'), warning);
    assert.ok(!warning.includes('«في قبو»'), warning);
    const reason = preflight(brief)?.reason || '';
    assert.ok(reason.includes('«' + NO_BASEMENT_CHOICE + '»') && reason.includes('لأن وصفك يقول «' + words + '»'), reason);
    assert.ok(!reason.includes('«في قبو»'), reason);
  }
});

check('the shortfall is unchanged when the brief does not rule a basement out', () => {
  const plain = preview(SHORT).warnings.find(w => w.includes('مكان المواقف'));
  assert.ok(plain.endsWith('اختر في «مكان المواقف» «تحت المبنى» أو «في قبو».'), plain);
  for (const brief of NOT_RULED) {
    assert.equal(preview({...SHORT, noBasement: basementRuledOut(brief)}).warnings.find(w => w.includes('مكان المواقف')), plain, brief);
    assert.ok(preflight(brief).reason.includes('«تحت المبنى» أو «في قبو».'), brief);
  }
  // Pilotis that cannot hold the stalls: «في قبو» alone, or the no-basement choice alone.
  const under = {...SHORT, units: 12, placement: 'pilotis'};
  assert.ok(preview(under).warnings.some(w => w.endsWith('اختر في «مكان المواقف» «في قبو».')));
  assert.ok(preview({...under, noBasement: 'بدون قبو'}).warnings.some(w => w.endsWith('اختر في «مكان المواقف» «' + NO_BASEMENT_CHOICE + '»؛ لا نقترح القبو لأن وصفك يقول «بدون قبو».')));
});

check('a ruled-out basement changes no number, placement or other warning', () => {
  for (const placement of ['front_setback', 'pilotis', 'none']) {
    const before = preview({...SHORT, placement}), after = preview({...SHORT, placement, noBasement: 'بدون قبو'});
    for (const key of Object.keys(before).filter(k => k !== 'warnings')) assert.deepEqual(after[key], before[key], placement + ': ' + key);
    assert.equal(after.warnings.length, before.warnings.length, placement);
    const others = ws => ws.filter(w => !w.includes('مكان المواقف'));
    assert.deepEqual(others(after.warnings), others(before.warnings), placement);
  }
  const before = preflight('عمارة سكنية'), after = preflight('عمارة سكنية، بدون قبو');
  assert.equal(after.code, before.code);
});

check('the page and the server give the same shortfall tail', () => {
  const briefs = ['عمارة سكنية، بدون قبو', 'عمارة سكنية، مابي قبو', 'عمارة سكنية'];
  const server = python(`import acs_plot_rules as P
from acs_plan_review import PlanError
sys.path.insert(0, 'tests/remediation')
from test_plot_rules import program
out = []
for brief in json.load(sys.stdin):
    try:
        P.resolve({"streets": ["N"], "parking": {"placement": "front_setback"}}, brief, program(), "C"); out.append(None)
    except PlanError as e:
        out.append(str(e))
print(json.dumps(out, ensure_ascii=False))`, briefs);
  const tail = text => text.slice(text.indexOf('«تحت المبنى»')).replace(' (بيلوتي)', '');
  briefs.forEach((brief, i) => {
    const page = preview({...SHORT, noBasement: basementRuledOut(brief)}).warnings.find(w => w.includes('مكان المواقف'));
    assert.ok(server[i], brief);
    assert.equal(tail(page).replace(/ تُحسب.*$/, ''), tail(server[i]), brief);
  });
});

check('a basement the description rules out is never chosen for the parking', () => {
  assert.equal(readResidential('عمارة سكنية، مواقف في القبو').parking, 'none');
  assert.equal(readResidential('عمارة سكنية، قبو للمواقف').parking, 'none');
  // «بيسمنت» is the same word (26 Dec 2026), here as on the server (acs_residential_manifest).
  assert.equal(readResidential('عمارة سكنية، مواقف في البيسمنت').parking, 'none');
  assert.equal(readResidential('عمارة سكنية، بدون بيسمنت للمواقف').parking, undefined);
  assert.deepEqual(python("import acs_residential_manifest as M\nprint(json.dumps([bool(M.BASEMENT_PARKING.search(b)) for b in json.load(sys.stdin)]))",
    ['مواقف في البيسمنت', 'بيسمنت للمواقف']), [true, true]);
  assert.equal(readResidential('عمارة سكنية بدون محلات، مواقف السيارات بالقبو').parking, 'none', 'another clause\'s negation');
  for (const brief of ['عمارة سكنية، بدون قبو للمواقف', 'عمارة سكنية، مابي مواقف في القبو', 'عمارة سكنية، المواقف في القبو مو لازم',
    'عمارة سكنية، لا نريد قبو للسيارات', 'عمارة سكنية، ما ابي ابدا مواقف في القبو', 'عمارة سكنية، مواقف السيارات بالقبو ماله داعي'])
    assert.equal(readResidential(brief).parking, undefined, brief);
  // FB-04 round 2 (GM 5): the negation reaches the whole clause, not one word; «ما نبي غير …» and
  // «لا تنسى …» ask for it, «كل شي الا …» rules it out.
  for (const brief of ['عمارة سكنية 4 أدوار بدون مواقف في القبو', 'عمارة سكنية، ما نبي ابدا ابدا مواقف في القبو',
    'عمارة سكنية، لا نبي تكون المواقف في القبو', 'عمارة سكنية، المواقف في القبو ما نبيها',
    'عمارة سكنية، مواقف السيارات في القبو برأيي مو لازم', 'عمارة سكنية، كل شي الا مواقف في القبو'])
    assert.equal(readResidential(brief).parking, undefined, brief);
  for (const brief of ['عمارة سكنية، ما نبي غير مواقف في القبو', 'عمارة سكنية، لا تنسى المواقف في القبو',
    'عمارة سكنية، لا بد من مواقف في القبو', 'عمارة سكنية، مواقف في القبو ليش لا'])
    assert.equal(readResidential(brief).parking, 'none', brief);
  // Nothing else read from the description changes.
  const a = readResidential('عمارة سكنية 3 أدوار، شقتين في كل دور، الشارع من الشمال، مواقف في القبو');
  const b = readResidential('عمارة سكنية 3 أدوار، شقتين في كل دور، الشارع من الشمال، مابي مواقف في القبو');
  delete a.parking;
  assert.deepEqual(b, a);
});

// The free apartment draft refused «مابي قبو» as a basement and listed «مابي مسبح» as a pool it
// does not draw: the shared reader's ruled-out words say what «بدون» says.
const FLATS = 'عمارة سكنية 3 أدوار، عرض المبنى 20 م وعمقه 25 م، شقتين في كل دور، ';
const notDrawn = text => (apartmentFromBrief(FLATS + text).meta.acs_apartment.understanding.not_drawn || []).map(item => item.key);
check('the free apartment draft reads a Saudi negation as «بدون»', () => {
  for (const text of ['بدون قبو', 'مابي قبو', 'القبو ماله داعي', 'ما نبي بدروم', 'بدون بيسمنت', 'قبو لا', 'مابي مسبح', 'المسبح ماله داعي',
    'شيل المسبح', 'مابي ملحق', 'مابي غرفة خادمة', 'ما نبي مجلس نساء', 'بلا منور'])
    assert.deepEqual(notDrawn(text), [], text);
  // A lift he rules out is left out of the drawing (visitor check 2026-12-29), so nothing is listed.
  for (const text of ['المصعد مو لازم', 'مصعد لا']) {
    assert.deepEqual(notDrawn(text), [], text);
    assert.ok(!Object.values(apartmentFromBrief(FLATS + text).floors).some(floor => floor.rooms.some(room => room.role === 'elevator')), text);
  }
});

check('the free apartment draft still names what it cannot draw', () => {
  assert.throws(() => apartmentFromBrief(FLATS + 'مع قبو'), /يتضمن وصفك قبواً/);
  assert.throws(() => apartmentFromBrief(FLATS + 'لا بد من قبو'), /يتضمن وصفك قبواً/);
  assert.throws(() => apartmentFromBrief(FLATS + 'مع بيسمنت'), /يتضمن وصفك قبواً/);
  assert.deepEqual(notDrawn('مع مسبح'), ['pool']);
  assert.deepEqual(notDrawn('ملحق علوي'), ['annex']);
  assert.deepEqual(notDrawn('غرفة خادمة'), ['staff_room']);
  assert.deepEqual(notDrawn('مجلس نساء'), ['ladies_majlis']);
  assert.deepEqual(notDrawn('مع منور'), ['lightwell']);
  assert.deepEqual(notDrawn('مابي مسبح، مع منور'), ['lightwell'], 'one ruled-out element does not hide another');
});

// ── minimal DOM for the step-01 module (as test_plot_rules_ui.mjs, with select options) ──
class Node {
  constructor(tag, attrs = {}) { Object.assign(this, {tagName: tag.toUpperCase(), listeners: {}, hidden: false, textContent: '', placeholder: '', value: '', checked: false}, attrs); }
  addEventListener(kind, fn) { (this.listeners[kind] ||= []).push(fn); }
  fire(kind) { for (const node of [this, this.parent].filter(Boolean)) for (const fn of node.listeners[kind] || []) fn({target: this}); }
  after(node) { this.next = node; node.placed = true; }
  before(node) { if (node.id) registry.set(node.id, node); }
  closest() { return this; }
  append(node) { this.next = node; node.placed = true; if (node.id) registry.set(node.id, node); }
  setAttribute(k, v) { this[k] = v; }
}
const registry = new Map();
const base = {cwType: 'residential', cwBrief: 'عمارة سكنية', cwWidth: '٢٠', cwDepth: '٢٥', cwLevels: '3', cwUnits: '2', cwUnitsScope: 'per_level', cwStreet: 'S'};
for (const [id, value] of Object.entries(base)) registry.set(id, new Node('input', {id, value}));
registry.set('cwResidential', new Node('section', {id: 'cwResidential'}));
registry.set('cwConfirmed', new Node('input', {id: 'cwConfirmed', type: 'checkbox', checked: true}));
const store = new Map();
globalThis.localStorage = {getItem: k => store.get(k) ?? null, setItem: (k, v) => store.set(k, String(v))};
globalThis.document = {createElement(tag) {
  const node = new Node(tag);
  Object.defineProperty(node, 'innerHTML', {set(html) {
    for (const m of html.matchAll(/<(input|select|a|p|label)\b([^>]*)>/g)) {
      const id = /id="([^"]+)"/.exec(m[2])?.[1];
      if (!id) continue;
      const rest = html.slice(m.index), body = m[1] === 'select' ? rest.slice(0, rest.indexOf('</select>')) : '';
      const options = [...body.matchAll(/<option value="([^"]*)"[^>]*>([^<]*)<\/option>/g)].map(o => ({value: o[1], textContent: o[2]}));
      registry.set(id, new Node(m[1], {id, type: /type="([^"]+)"/.exec(m[2])?.[1] || m[1], value: options[0]?.value ?? '', options, parent: node}));
    }
  }});
  return node;
}};
const root = {querySelector: sel => registry.get(sel.slice(1)) || null};
const {createPlotRules} = await import('../../public/app/ui/plot-rules.mjs');
const $ = id => registry.get(id);
const plot = createPlotRules(root, {storageKey: () => 'draft:plot', issueNames: {}, scopeNames: {}});
const brief = text => { $('cwBrief').value = text; $('cwBrief').fire('input'); };
const noneOption = () => $('cwPlotParking').options.find(o => o.value === 'none').textContent;

check('step 1 asks with the basement when the brief does not rule one out', () => {
  brief('عمارة سكنية');
  const question = 'أين المواقف؟ 6 شقق تحتاج 9 مواقف، والارتداد الأمامي يتسع لـ6 مواقف فقط. اختر: «تحت المبنى (بيلوتي)»: '
    + 'الدور الأرضي للمواقف والمدخل، فتصبح 4 شقق في الأدوار فوقه تحتاج 6 مواقف؛ أو «في قبو»: تبقى 6 شقق على 3 أدوار، والقبو لا يُرسم في هذا المقترح.';
  assert.equal(plot.question(), question);
  assert.equal($('cwParkingAskBasement').textContent, 'المواقف في قبو (6 شقق)');
  assert.equal(noneOption(), PLACEMENT_CHOICES.none);
});

check('step 1 offers no basement when the brief says «بدون قبو»', () => {
  for (const [text, words] of [['عمارة سكنية، بدون قبو', 'بدون قبو'], ['عمارة سكنية، مابي قبو', 'مابي قبو'], ['عمارة سكنية، القبو ماله داعي', 'القبو ماله داعي']]) {
    brief(text);
    const question = 'أين المواقف؟ 6 شقق تحتاج 9 مواقف، والارتداد الأمامي يتسع لـ6 مواقف فقط. اختر: «تحت المبنى (بيلوتي)»: '
      + 'الدور الأرضي للمواقف والمدخل، فتصبح 4 شقق في الأدوار فوقه تحتاج 6 مواقف؛ أو «' + NO_BASEMENT_CHOICE + '»: تبقى 6 شقق على 3 أدوار'
      + ' ولا تُرسم المواقف، وتظهر ملاحظة في المراجعة؛ لا نقترح القبو لأن وصفك يقول «' + words + '».';
    assert.equal(plot.question(), question, text);
    assert.equal($('cwParkingAskText').textContent, question);
    assert.ok(!plot.question().includes('«في قبو»'));
    assert.equal($('cwParkingAskBasement').textContent, 'المواقف لا تُرسم (6 شقق)');
    assert.equal($('cwParkingAskPilotis').textContent, 'المواقف تحت المبنى (4 شقق)', 'the other answer is unchanged');
    assert.equal(noneOption(), NO_BASEMENT_CHOICE);
    assert.equal(plot.placement(), null, 'still asked, never assumed');
  }
});

check('the owner\'s answers send the same command with or without «بدون قبو»', () => {
  const commands = text => {
    brief(text);
    return ['pilotis', 'none'].map(id => {
      $(id === 'pilotis' ? 'cwParkingAskPilotis' : 'cwParkingAskBasement').fire('click');
      const out = [plot.placement(), JSON.stringify(plot.command())];
      $('cwPlotParking').value = 'auto';
      return out;
    });
  };
  assert.deepEqual(commands('عمارة سكنية، بدون قبو'), commands('عمارة سكنية'));
  brief('عمارة سكنية');
  assert.equal(noneOption(), PLACEMENT_CHOICES.none, 'the name comes back when the brief changes');
});

console.log(`NO BASEMENT PARKING: ${passed} passed, ${failed} failed`);
if (failed) process.exit(1);
