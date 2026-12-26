// Plot inputs in step 01: Arabic-Indic digits, the command block, the preview's
// parity with the server (acs_plot_rules.resolve), the option estimate parity
// and the module wiring on a minimal DOM. No browser or network.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import {PLACEMENT_CHOICES,parseNumber,plotCommand,plotPreflight,preview,overlay,summaryText,PLOT_ISSUE_NAMES,PLOT_SCOPE_NAMES,villaBrief,villaWithUnits,villaUnitsText} from '../../public/app/core/plot-rules.mjs';
import {residentialOptions,APARTMENT_ISSUE_NAMES} from '../../public/app/core/residential-program.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
let passed = 0;
const check = (name, fn) => { fn(); passed++; console.log('PASS', name); };
const python = (code, input) => {
  const out = spawnSync('python3', ['-c', 'import sys,json;sys.path.insert(0,' + JSON.stringify(ROOT) + ');' + code],
    {input: JSON.stringify(input), encoding: 'utf8', cwd: ROOT});
  assert.equal(out.status, 0, out.stderr);
  return JSON.parse(out.stdout);
};

// A closed select shows its chosen option on one line. On the live page (12 Dec) a
// 360-px phone showed about 200 px of the parking select's text: «تحت المبنى في الدور
// الأرضي (بيلوتي)» (35 characters, 216 px) lost its end, and the default «تلقائي: أمام
// المبنى إن اتسع، وإلا تحت المبنى» (44, 253 px) more. 30 characters measured 180 px there.
// «تحت المبنى (بيلوتي)» and «في قبو» are also the names the parking messages quote.
check('every parking choice fits a closed select on a 360-px phone', () => {
  for (const [key, label] of Object.entries(PLACEMENT_CHOICES))
    assert.ok(label.length <= 30, key + ': «' + label + '» is ' + label.length + ' characters');
  assert.equal(PLACEMENT_CHOICES.pilotis, 'تحت المبنى (بيلوتي)');
  assert.ok(PLACEMENT_CHOICES.none.startsWith('في قبو'));
});

check('Arabic-Indic and extended digits, Arabic decimal comma and units', () => {
  assert.equal(parseNumber('٢٫٥'), 2.5);
  assert.equal(parseNumber('۳'), 3);
  assert.equal(parseNumber(' ١٥ م '), 15);
  assert.equal(parseNumber('٦٥٪'), 65);
  assert.equal(parseNumber('2,5'), 2.5);
  assert.equal(parseNumber(''), null);
  assert.ok(Number.isNaN(parseNumber('ثلاثة')));
});

check('a saved apartment brief is not read as a villa from the form category line', () => {
  const line = '\nنوع المشروع: سكني / عمارة / فيلا';
  assert.equal(villaBrief('أبغى عمارة سكنية في الرياض بشقتين في كل دور.' + line, null), false);
  assert.equal(villaBrief('مبنى من ثلاثة أدوار مع بيت الدرج في الخلف.' + line, null), false);
  assert.equal(villaBrief('أبغى فيلا عائلية في جدة.' + line, null), true);
  assert.equal(villaBrief('أبغى فيلا عائلية في جدة.' + line, 6), false);
});

check('a villa with rental flats: villa setbacks, a space for every unit, the frontage told (B10)', () => {
  // Plans study G-10: «فيلا دورين والدور الأول شقتين» is not an apartment building.
  const cases = [
    {brief: 'فيلا دورين والدور الأول شقتين للإيجار', w: 20, d: 25, rows: {level_count: 2}},
    {brief: 'فيلا دورين وملحق علوي شقة للإيجار', w: 11, d: 30, rows: {level_count: 2}},
    {brief: 'فيلا مقسومة 4 شقق', w: 20, d: 20, rows: {}},
    {brief: 'فيلا فيها شقة للإيجار', w: 9, d: 40, rows: {unit_count: 2}, placement: 'none'},
  ];
  const server = python(`import acs_plot_rules as P
out = []
for c in json.load(sys.stdin):
    rows = [{'metric': k, 'expected': v, 'confirmed': True} for k, v in dict(c['rows'], site_width_m=c['w'], site_depth_m=c['d']).items()]
    r = P.resolve({'streets': ['N'], 'parking': {'placement': c.get('placement', 'front_setback')}}, c['brief'], rows)
    out.append([r['dwelling'], r['setbacks_m'], r['max_coverage'], r['parking']['regulatory_default'], r['villa_units']['units'],
                any('أقل من 12 م' in a for a in r['assumptions'])])
print(json.dumps(out))`, cases);
  const page = cases.map(c => {
    const total = c.rows.unit_count ?? null, villaUnits = villaWithUnits(c.brief, total);
    const p = preview({villaUnits, levels: c.rows.level_count || 1, units: total, width: c.w, depth: c.d, streets: ['N'], placement: c.placement || 'front_setback'});
    return [villaUnits ? 'villa_with_units' : 'apartments', p.setbacks, p.coverage, p.regulatory, villaUnits.units,
      p.warnings.some(w => w.includes('أقل من 12 م'))];
  });
  assert.deepEqual(page, server);
  assert.deepEqual(server.map(r => [r[3], r[4], r[5]]), [[4, 3, false], [2, 2, true], [4, 4, false], [3, 3, true]]);
  // The frontage is told, never refused: the municipality decides.
  const narrow = preview({villaUnits: villaWithUnits('فيلا فيها شقة للإيجار', null), width: 9, depth: 40, streets: ['N'], placement: 'none'});
  assert.ok(narrow.ok && narrow.warnings.some(w => w.includes('قد لا تُقبل')), narrow.warnings);
  // The same reading on the paid step's preflight: a villa with flats on a narrow plot is not refused.
  assert.equal(plotPreflight({brief: 'فيلا فيها شقة للإيجار', plot: {streets: ['N'], parking: {placement: 'none'}},
    requirements: [{metric: 'site_width_m', expected: 9}, {metric: 'site_depth_m', expected: 40}]}), null);
  assert.equal(PLOT_ISSUE_NAMES.PLOT_VILLA_UNITS_FRONTAGE.length > 0, true);
});

check('the units of a villa are named as the server names them (B10)', () => {
  // An annex flat alone is «شقة الملحق», never «شقة واحدة، منها شقة الملحق» (live check, 2026-12-11).
  const units = [{flats: 1, annex: true, split: false}, {flats: 2, annex: true, split: false},
    {flats: 1, annex: false, split: false}, {flats: 2, annex: false, split: false}, {flats: 4, annex: false, split: true}];
  const server = python(`import acs_plot_rules as P
print(json.dumps([P.villa_units_text(u) for u in json.load(sys.stdin)], ensure_ascii=False))`, units);
  assert.deepEqual(units.map(villaUnitsText), server);
  assert.deepEqual(server, ['مسكن المالك وشقة الملحق', 'مسكن المالك وشقتان، منها شقة الملحق',
    'مسكن المالك وشقة واحدة', 'مسكن المالك وشقتان', 'الفيلا مقسومة 4 شقق']);
});

check('command block from form text', () => {
  const plot = plotCommand({streets: ['N', 'E'], streetWidth: '٢٠', setbacks: {N: '', E: '٣', S: '١٫٥', W: '0'},
    coverage: '٦٠', placement: 'pilotis', count: '٨', landing: true});
  assert.deepEqual(plot, {streets: ['N', 'E'], setbacks_m: {E: 3, S: 1.5, W: 0}, parking: {placement: 'pilotis', count: 8},
    landing_entries: true, street_width_m: 20, max_coverage: .6});
  assert.deepEqual(plotCommand({}), {streets: [], setbacks_m: {}, parking: {placement: 'front_setback'}, landing_entries: false});
  assert.throws(() => plotCommand({streets: ['N', 'N']}), /جهة مختلفة/);
  assert.throws(() => plotCommand({setbacks: {N: '٤٠'}}), /ارتداد الشمال/);
  assert.throws(() => plotCommand({count: '٢٫٥'}), /عددًا صحيحًا/);
  assert.throws(() => plotCommand({coverage: 'كثير'}), /نسبة البناء/);
});

check('a land on up to four streets: each its own width, the entrance first', () => {
  // Owner 2026-12-08: «إذا أرض العميل على شارع أو شارعين أو أكثر».
  const four = plotCommand({streets: ['N', 'E', 'S', 'W'], streetWidths: {N: '١٢', E: '٣٠', S: '', W: '٢٠'}, placement: 'none'});
  assert.deepEqual(four, {streets: ['E', 'N', 'S', 'W'], street_width_m: 30, street_widths_m: {N: 12, W: 20},
    setbacks_m: {}, parking: {placement: 'none'}, landing_entries: false}, 'the widest stated street is the entrance');
  const chosen = plotCommand({streets: ['N', 'E', 'S', 'W'], streetWidths: {N: '١٢', E: '٣٠'}, front: 'S', placement: 'none'});
  assert.deepEqual([chosen.streets, chosen.street_width_m, chosen.street_widths_m], [['S', 'N', 'E', 'W'], undefined, {N: 12, E: 30}]);
  // No width stated: the first listed; a front not on a street is not the entrance.
  assert.deepEqual(plotCommand({streets: ['W', 'N'], front: 'E'}).streets, ['W', 'N']);
  assert.deepEqual(plotCommand({streets: ['N', 'E'], streetWidths: {N: '10', E: '10'}}).streets, ['N', 'E'], 'a tie keeps the order');
  assert.throws(() => plotCommand({streets: ['N', 'E', 'S', 'W', 'N']}), /جهة مختلفة/);
  assert.throws(() => plotCommand({streets: ['N', 'up']}), /جهة الشارع/);
  assert.throws(() => plotCommand({streets: ['N', 'E'], streetWidths: {E: '٣'}}), /عرض شارع الشرق: أدخل رقمًا بين 4 و120/);
  assert.throws(() => plotCommand({streets: ['N', 'E'], streetWidths: {E: '121'}}), /عرض شارع الشرق/);
  // The server reads the block the page sends exactly as the page previews it.
  const server = python(`
import acs_plot_rules as P
c=json.load(sys.stdin)
rows=[{'id':m,'metric':m,'expected':v,'confirmed':True,'source':'inferred'} for m,v in
      (('site_width_m',40),('site_depth_m',40),('level_count',3),('unit_count',6))]
r=P.resolve(c,'عمارة',rows,None)
print(json.dumps({'setbacks':r['setbacks_m'],'envelope':r['envelope_faces'],'centres':r['envelope'],'widths':r['street_widths_m'],'streets':r['streets']}))`, four);
  const p = preview({levels: 3, units: 6, width: 40, depth: 40, streets: four.streets, streetWidth: four.street_width_m,
    streetWidths: four.street_widths_m, placement: 'none'});
  assert.deepEqual(p.setbacks, server.setbacks);
  // Live QA 2026-12-10 (H1): the preview is the land less its setbacks, to the walls' outer
  // faces; the rooms' centreline rectangle the planners fill stands half a 0.2 m wall inside it.
  assert.deepEqual(p.envelope, server.envelope);
  assert.deepEqual(server.centres, [p.envelope[0] + .1, p.envelope[1] + .1, p.envelope[2] - .2, p.envelope[3] - .2].map(v => Math.round(v * 1e4) / 1e4));
  assert.deepEqual(server.streets, ['E', 'N', 'S', 'W']);
  assert.deepEqual(server.widths, {E: 30, N: 12, S: 15, W: 20});
});

check('preview matches the server resolution for the same inputs', () => {
  const cases = [
    {plot: {streets: ['N'], parking: {placement: 'none'}}, width: 20, depth: 25, levels: 3, units: 6},
    {plot: {streets: ['S'], street_width_m: 20, parking: {placement: 'none'}}, width: 20, depth: 25, levels: 6, units: 12},
    {plot: {streets: ['N', 'E'], setbacks_m: {W: 0, S: 1.5}, max_coverage: .7, parking: {placement: 'none'}}, width: 20, depth: 25, levels: 3, units: 6},
    {plot: {streets: ['N'], parking: {placement: 'none'}}, width: 30, depth: 40, levels: 3, units: 6},
    {plot: {streets: ['W'], parking: {placement: 'front_setback'}}, width: 25, depth: 20, levels: 2, units: 4},
    {plot: {streets: ['N'], parking: {placement: 'pilotis'}}, width: 20, depth: 25, levels: 3, units: 4},
  ];
  const server = python(`
import acs_plot_rules as P
out=[]
for c in json.load(sys.stdin):
    rows=[{'id':m,'metric':m,'expected':v,'confirmed':True,'source':'inferred'} for m,v in
          (('site_width_m',c['width']),('site_depth_m',c['depth']),('level_count',c['levels']),('unit_count',c['units']))]
    r=P.resolve(c['plot'],'عمارة',rows,None)
    out.append({'setbacks':r['setbacks_m'],'envelope':r['envelope_faces'],'required':r['parking']['required'],
                'capacity':r['parking']['capacity_estimate'],'coverage':r['max_coverage']})
print(json.dumps(out))`, cases);
  cases.forEach((c, i) => {
    const p = preview({levels: c.levels, units: c.units, width: c.width, depth: c.depth, streets: c.plot.streets,
      streetWidth: c.plot.street_width_m ?? null, setbacks: c.plot.setbacks_m || {}, coverage: c.plot.max_coverage ?? null,
      placement: c.plot.parking.placement, count: null});
    assert.deepEqual(p.setbacks, server[i].setbacks, 'setbacks ' + i);
    assert.deepEqual(p.envelope, server[i].envelope, 'envelope ' + i);
    assert.equal(p.required, server[i].required, 'parking ' + i);
    assert.equal(p.capacity, server[i].capacity, 'capacity ' + i);
    assert.equal(p.coverage, server[i].coverage, 'coverage ' + i);
  });
  const tight = preview({levels: 3, units: 6, width: 20, depth: 25, streets: ['N'], placement: 'front_setback'});
  assert.equal(tight.ok, false);
  // Final audit FA-4: the shortfall's sentence is the alert's; the summary keeps the numbers.
  assert.match(summaryText(tight, 'front_setback'), /السعة التقديرية 6 في الارتداد الأمامي، أقل من المطلوب\./);
  assert.ok(!summaryText(tight, 'front_setback').includes('لا يتسع'));
  assert.match(tight.warnings.join(' '), /لا يتسع الارتداد الأمامي إلا لـ6\. قلّل «عدد المواقف» إلى 6،/);
});

check('option estimate on the card equals the server target', () => {
  const combos = [];
  for (const id of ['A', 'B', 'C']) for (const beds of [1, 2, 3, 4]) for (const baths of [1, 2, 3]) for (const guests of ['separate', 'none']) {
    const o = residentialOptions({units: 4, levels: 2, width: 20, depth: 25, bedrooms: beds, bathrooms: baths, guests}).find(x => x.id === id);
    combos.push({id, beds, baths, majlis: o.majlis, card: o.estimatedUnitArea});
  }
  const server = python(`
import acs_plot_rules as P
out=[]
for c in json.load(sys.stdin):
    rows=[{'metric':'room_count_per_unit','role':r,'expected':n} for r,n in (('bedroom',c['beds']),('bathroom',c['baths']),('majlis',c['majlis']),('living',1),('kitchen',1))]
    out.append(P.unit_area_estimate(c['id'],rows,'الخيار المختار'))
print(json.dumps(out))`, combos);
  assert.deepEqual(server, combos.map(c => c.card));
});

check('Arabic labels for every server finding code and the review scope', () => {
  const codes = python(`
import re
print(json.dumps(sorted(set(re.findall(r"'(PLOT_[A-Z_]+)'", open('acs_plot_rules.py',encoding='utf-8').read())))))`, null);
  const shown = codes.filter(c => !['PLOT_SITE_REQUIRED', 'PLOT_PARKING_COUNT_REQUIRED', 'PLOT_ENVELOPE_EMPTY', 'PLOT_BUILDING_EXCEEDS_ENVELOPE',
    'PLOT_PARKING_DOES_NOT_FIT', 'PLOT_PILOTIS_NEEDS_LEVELS', 'PLOT_PILOTIS_PROGRAM_CONFLICT', 'PLOT_ENVELOPE_TOO_SMALL'].includes(c));
  for (const code of shown) assert.ok(PLOT_ISSUE_NAMES[code], code);
  assert.ok(PLOT_SCOPE_NAMES.plot_rules);
});

check('overlay draws the envelope on every floor and stalls on the ground floor', () => {
  const summary = {envelope: [2, 5.5, 16, 17.5], parking: {stalls: [[0, 0, 2.5, 5.5], [2.5, 0, 2.5, 5.5]]}};
  assert.equal(overlay(summary, 0).length, 3);
  assert.equal(overlay(summary, 1).length, 1);
  assert.equal(overlay(summary, 1)[0].attrs['data-plot'], 'envelope');
  assert.deepEqual(overlay(null, 0), []);
});

check('the plan draws the requested stalls at the stated size, not the estimated capacity', () => {
  // The live review: a confirmed program asking for 2 stalls of 2.7 × 5.2 m drew every stall that fits.
  const server = python(`
sys.path.insert(0,'tests/remediation')
import test_floor_program as T, acs_plot_rules as P
from floor_program_fixture import owner_model
m,r=owner_model(),T.rules()
print(json.dumps({'summary':P.summary(m,r),'fit':len(P.stalls(m,r))}))`, null);
  assert.ok(server.fit > 2, 'more stalls fit than were requested');
  const stalls = shapes => shapes.filter(s => s.attrs['data-plot'] === 'stall');
  const drawn = stalls(overlay(server.summary, 0));
  assert.equal(server.summary.parking.required, 2);
  assert.equal(drawn.length, 2);
  for (const s of drawn) { assert.equal(s.attrs.width, 2.7); assert.equal(s.attrs.height, 5.2); }
  assert.equal(server.summary.parking.capacity, server.fit, 'the capacity stays a number');
  assert.equal(stalls(overlay(server.summary, 1)).length, 0, 'stalls only on the ground floor');
  // A summary from an older server listed every stall that fits: still only the requested count.
  const row = Array.from({length: 6}, (_, i) => [i * 2.7, 0, 2.7, 5.2]);
  const legacy = {envelope: [1.5, 5.5, 13, 16], parking: {placement: 'front_setback', required: 2, stalls: row}};
  assert.deepEqual(stalls(overlay(legacy, 0)).map(s => s.attrs.x), [0, 2.7]);
  assert.equal(stalls(overlay({...legacy, parking: {...legacy.parking, required: 0}}, 0)).length, 0);
  assert.equal(stalls(overlay({...legacy, parking: {stalls: row}}, 0)).length, 6, 'no stated count: draw what the server sent');
});

// ── minimal DOM for the step-01 module ──────────────────────────────────────
class Node {
  constructor(tag, attrs = {}) { Object.assign(this, {tagName: tag.toUpperCase(), listeners: {}, hidden: false, textContent: '', placeholder: '', value: '', checked: false}, attrs); }
  addEventListener(kind, fn) { (this.listeners[kind] ||= []).push(fn); }
  fire(kind) { for (const node of [this, this.parent].filter(Boolean)) for (const fn of node.listeners[kind] || []) fn({target: this}); }
  after(node) { this.next = node; node.placed = true; }
  before(node) { if (node.id) registry.set(node.id, node); }   // the alert and the note above the confirmation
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
    for (const m of html.matchAll(/<(input|select|a|p|label)\b([^>]*)>/g)) {   // a street's width box is a label
      const id = /id="([^"]+)"/.exec(m[2])?.[1];
      if (!id) continue;
      const first = m[1] === 'select' ? /<option value="([^"]*)"/.exec(html.slice(m.index))?.[1] ?? '' : '';
      registry.set(id, new Node(m[1], {id, type: /type="([^"]+)"/.exec(m[2])?.[1] || m[1], value: first, parent: node}));
    }
  }});
  return node;
}};
const root = {querySelector: sel => registry.get(sel.slice(1)) || null};
const {createPlotRules} = await import('../../public/app/ui/plot-rules.mjs');
const $ = id => registry.get(id);

check('step-01 module wiring: placement, defaults shown, Arabic digits, re-confirmation', () => {
  const issueNames = {OTHER: 'x'}, scopeNames = {};
  const plot = createPlotRules(root, {storageKey: () => 'draft:plot', issueNames, scopeNames});
  assert.equal(issueNames.PLOT_UPPER_EXTERIOR_DOOR, 'باب خارجي في دور علوي');
  assert.equal(issueNames.WAREHOUSE_NO_PERSONNEL_EXIT, 'لا باب للأفراد يخرجون منه إلى الخارج', 'the warehouse table is merged too');
  const siteCodes = python(`
from acs_site_features import access_findings, _ACCESS_NOTES
site = dict(w=26,d=34,boundary_wall=True,boundary_wall_h=2.4,
            features=[dict(kind="gate",edge="W",span=[11.8,15.4]),dict(kind="gate",edge="W",span=[15.4,20])])
seen = {"SITE_"+c for c in _ACCESS_NOTES}
for brief in ("بوابة مشاة وبوابة سيارات", "بدون سور", "موقفين", "سور جزئي"):
    seen.update(f["code"] for f in access_findings(site, brief))
print(json.dumps(sorted(seen)))`, null);
  for (const code of siteCodes) assert.match(issueNames[code], /[ء-ي]/u, code);
  assert.match(issueNames.SITE_GATE_OVERLAP, /تلامس أو تداخل بين بوابتين/);
  assert.match(issueNames.SITE_BOUNDARY_ASSUMPTION, /المفترضة/);
  // One title for one code: the second one here hid the first, which says what is wrong.
  assert.equal(PLOT_ISSUE_NAMES.RESIDENTIAL_ACCESS_DISCONNECTED, undefined);
  assert.match(APARTMENT_ISSUE_NAMES.RESIDENTIAL_ACCESS_DISCONNECTED, /لا يُوصل إليه من المدخل/);
  assert.equal(issueNames.OTHER, 'x');
  assert.ok(scopeNames.plot_rules);
  assert.equal($('cwResidential').next.id, 'cwPlot');
  assert.equal($('cwPlotStreet'), undefined, 'reuses the residential street select');
  assert.equal($('cwPlotSetbackS').placeholder, 'افتراضي 3');
  assert.equal($('cwPlotSetbackE').placeholder, 'افتراضي 2');
  assert.equal($('cwPlotCoverage').placeholder, 'افتراضي 65');
  // «تلقائي»: 6 flats need 9 stalls and the 20 m front setback holds 6. Parking under the
  // building would leave 4 flats over the ground floor: owner launch test 2026-12-02 (A-2),
  // that is asked, with one set of numbers, never assumed (it used to be placed under the
  // building with a note).
  assert.equal($('cwPlotParking').value, 'auto');
  assert.equal(plot.placement(), null, 'no placement until the owner answers');
  const question = 'أين المواقف؟ 6 شقق تحتاج 9 مواقف، والارتداد الأمامي يتسع لـ6 مواقف فقط. اختر: «تحت المبنى (بيلوتي)»: '
    + 'الدور الأرضي للمواقف والمدخل، فتصبح 4 شقق في الأدوار فوقه تحتاج 6 مواقف؛ أو «في قبو»: تبقى 6 شقق على 3 أدوار، والقبو لا يُرسم في هذا المقترح.';
  assert.equal(plot.question(), question);
  assert.throws(() => plot.command(), e => e.message === question, 'nothing is sent unanswered');
  assert.equal($('cwParkingAsk').hidden, false);
  assert.equal($('cwParkingAskText').textContent, question);
  assert.equal($('cwParkingAskPilotis').textContent, 'المواقف تحت المبنى (4 شقق)');
  assert.equal($('cwParkingAskBasement').textContent, 'المواقف في قبو (6 شقق)');
  assert.equal($('cwParkingNote').hidden, true, 'no assumption is stated: nothing was assumed');
  assert.equal($('cwPlotAlert').hidden, true, 'a question, not a shortfall');
  assert.equal($('cwPlotSummary').textContent, question);
  // Answered «تحت المبنى»: the owner's choice, four flats over the parking, six stalls.
  $('cwParkingAskPilotis').fire('click');
  assert.equal($('cwPlotParking').value, 'pilotis');
  assert.equal(plot.placement(), 'pilotis');
  assert.equal(plot.question(), '');
  assert.equal(plot.command().plot.parking.placement, 'pilotis');
  assert.equal($('cwParkingAsk').hidden, true);
  assert.equal($('cwPlotParkingCount').placeholder, 'افتراضي 6');
  assert.match($('cwPlotSummary').textContent, /المساحة القابلة للبناء/);
  // Answered «في قبو»: every flat kept, nothing drawn for the basement.
  $('cwParkingAskBasement').fire('click');
  assert.equal(plot.placement(), 'none');
  assert.equal(plot.command().plot.parking.placement, 'none');
  assert.equal($('cwPlotParkingCount').placeholder, 'افتراضي 9');
  $('cwPlotParking').value = 'auto'; $('cwPlotParking').fire('change');
  // A total for the building is not reduced by parking under it: no question, the assumption stated.
  $('cwUnits').value = '6'; $('cwUnitsScope').value = 'total'; $('cwUnits').fire('input');
  assert.equal(plot.question(), '');
  assert.equal(plot.placement(), 'pilotis');
  assert.match($('cwParkingNote').textContent, /^افتراض: المواقف تحت المبنى \(بيلوتي\)، لأن الارتداد الأمامي يتسع لـ6 مواقف من 9 مطلوبة؛ فالدور الأرضي للمواقف والمدخل، و6 شقق في الأدوار فوقه\./);
  $('cwUnits').value = '2'; $('cwUnitsScope').value = 'per_level'; $('cwUnits').fire('input');
  // The owner's own choice of the front setback is kept, and its shortfall said in two sentences.
  $('cwPlotParking').value = 'front_setback'; $('cwPlotParking').fire('change');
  assert.equal(plot.placement(), 'front_setback');
  assert.equal($('cwParkingNote').hidden, true);
  assert.equal($('cwPlotAlert').textContent, 'المواقف المطلوبة 9 (1.5 لكل شقة × 6 شقق) ولا يتسع الارتداد الأمامي إلا لـ6. قلّل «عدد المواقف» إلى 6، أو اختر في «مكان المواقف» «تحت المبنى» أو «في قبو».');
  assert.equal($('cwPlotSummary').textContent.split('ولا يتسع').length, 1, 'said once, in the alert: '+$('cwPlotSummary').textContent);
  assert.equal($('cwPlotAlert').hidden, false);
  // A draft saved before «تلقائي» existed held the old default; it reads as «تلقائي».
  store.set('draft:plot', JSON.stringify({cwPlotParking: 'front_setback', cwPlotSetbackW: ''}));
  plot.fill();
  assert.equal($('cwPlotParking').value, 'auto');
  $('cwPlotParking').fire('change');
  // Drafts are v 3 since a land can front up to four streets (2026-12-08; v 2 before):
  // a v 2 draft's parking choice is still the owner's.
  assert.equal(JSON.parse(store.get('draft:plot')).v, 3);
  store.set('draft:plot', JSON.stringify({cwPlotParking: 'front_setback', v: 2}));
  plot.fill();
  assert.equal($('cwPlotParking').value, 'front_setback', 'a choice saved since then is the owner\'s');
  $('cwPlotParking').value = 'auto'; $('cwPlotParking').fire('change');
  $('cwPlotSetbackW').value = '٠'; $('cwPlotSetbackW').fire('input');
  assert.equal($('cwConfirmed').checked, false);
  $('cwPlotParking').value = 'none'; $('cwPlotParking').fire('change');
  assert.deepEqual(plot.command(), {plot: {streets: ['S'], setbacks_m: {W: 0}, parking: {placement: 'none'}, landing_entries: false}});
  // The second street was a «شارع ثانٍ» select (a repeated side was refused); since 2026-12-08 each
  // side has its own «شارع» toggle and width, so a side cannot be given twice (core test above).
  assert.equal($('cwPlotStreetS').checked, true, 'the residential street side is a street here too');
  assert.equal($('cwPlotStreetWidthBoxS').hidden, false);
  assert.equal($('cwPlotStreetWidthBoxE').hidden, true, 'no width asked for a side without a street');
  $('cwPlotStreetE').checked = true; $('cwPlotStreetE').fire('change');
  assert.equal($('cwPlotStreetWidthBoxE').hidden, false);
  $('cwPlotStreetWidthE').value = 'عريض'; $('cwPlotStreetWidthE').fire('input');
  assert.throws(() => plot.command(), /عرض شارع الشرق/);
  assert.match($('cwPlotSummary').textContent, /عرض شارع الشرق/);
  $('cwPlotStreetWidthE').value = '٣٠'; $('cwPlotStreetWidthE').fire('input');
  // «جهة الشارع: جنوب» is the entrance the owner chose: the wider east street stays a side street.
  assert.deepEqual(plot.command().plot.streets, ['S', 'E']);
  assert.deepEqual(plot.command().plot.street_widths_m, {E: 30});
  assert.equal($('cwPlotFront').value, 'S', 'the older draft read above carried «جهة الشارع» over as the entrance');
  assert.match($('cwPlotSummary').textContent, /المدخل على شارع الجنوب\./);
  const saved = JSON.parse(store.get('draft:plot'));
  assert.equal(saved.cwPlotSetbackW, '٠');
  $('cwPlotSetbackW').value = ''; plot.fill();
  assert.equal($('cwPlotSetbackW').value, '٠');
  // The entrance chosen here is the residential «جهة الشارع», and the other way round.
  $('cwPlotFront').value = 'E'; $('cwPlotFront').fire('change');
  assert.equal($('cwStreet').value, 'E');
  assert.deepEqual(plot.command().plot, {streets: ['E', 'S'], street_width_m: 30, setbacks_m: {W: 0}, parking: {placement: 'none'},
    landing_entries: false});
  $('cwStreet').value = 'W'; $('cwStreet').fire('change');
  assert.equal($('cwPlotFront').value, 'W');
  assert.equal($('cwPlotStreetW').checked, true);
  assert.deepEqual(plot.command().plot.streets, ['W', 'E', 'S']);
  // A street switched off is no longer the entrance; with none chosen the widest stated one is.
  $('cwPlotStreetW').checked = false; $('cwPlotStreetW').fire('change');
  assert.equal($('cwStreet').value, 'unknown');
  assert.equal($('cwPlotFront').value, '');
  assert.deepEqual(plot.command().plot.streets, ['E', 'S']);
  assert.match($('cwPlotSummary').textContent, /المدخل على شارع الشرق \(الأعرض\)\./);
  // A v 2 draft (one street select, «شارع ثانٍ», one width) comes back as toggles and widths.
  $('cwStreet').value = 'N';
  store.set('draft:plot', JSON.stringify({cwPlotStreet2: 'W', cwPlotStreetWidth: '٢٠', cwPlotSetbackW: '٠', cwPlotParking: 'none', v: 2}));
  $('cwPlotCoverage').value = '55';
  for (const side of ['N', 'E', 'S', 'W']) { $('cwPlotStreet' + side).checked = false; $('cwPlotStreetWidth' + side).value = ''; }
  plot.fill();
  assert.deepEqual(plot.command().plot, {streets: ['N', 'W'], street_width_m: 20, setbacks_m: {W: 0}, parking: {placement: 'none'},
    landing_entries: false});
  assert.equal($('cwPlotCoverage').value, '', 'a box the draft says nothing of keeps nothing typed for another project (field_links#4)');
  assert.ok(plot.typed().includes('cwPlotSetbackW') && !plot.typed().includes('cwPlotCoverage'), 'the filled boxes, by id');
  assert.equal($('cwPlotFront').value, 'N');
  // Live job f5637e48: the setbacks the brief states are what the empty boxes show, measured
  // from the entrance street, and the generation is measured with them (test_brief_plot.*).
  $('cwBrief').value = 'عمارة سكنية. الارتداد 6 م من الشارع و2 م من الجوانب والخلف.'; $('cwBrief').fire('input');
  assert.deepEqual(['N', 'E', 'S'].map(s => $('cwPlotSetback' + s).placeholder), ['من وصفك 6', 'من وصفك 2', 'من وصفك 2']);
  assert.equal($('cwPlotSetbackW').value, '٠', 'a value the owner typed is his');
  assert.deepEqual(plot.command().plot.setbacks_m, {W: 0}, 'the brief is sent as it is, and read on the server');
  $('cwBrief').value = 'عمارة سكنية'; $('cwBrief').fire('input');
  assert.match($('cwPlotSetbackN').placeholder, /^افتراضي \d/, 'without the words, the default again');
  $('cwType').value = 'warehouse'; $('cwType').fire('change');
  assert.equal(registry.get('cwPlotSummary').parent.hidden, true);
  assert.deepEqual(plot.command(), {});
  // The land is the same land for every building: what its boxes hold is still told (second check,
  // 26 Dec 2026: typed, then «مستودع» pressed, and dropped without a word). A value no box takes is
  // named, for there is no box on the page to lead him to; on the page it is an error at the box.
  $('cwPlotStreetWidthW').value = '400'; $('cwPlotCoverage').value = '٥٠'; $('cwPlotParkingCount').value = '3.5';
  assert.deepEqual(plot.boxes(), {plot: {streets: ['N', 'W'], street_width_m: 20, setbacks_m: {W: 0}, max_coverage: 0.5, parking: {placement: 'none'}, landing_entries: false},
    front: 'N', place: 'none', unread: ['عرض شارع الغرب «400»', 'عدد المواقف «3.5»']});
  $('cwType').value = 'residential'; $('cwType').fire('change');
  assert.throws(() => plot.boxes(), /راجع عرض شارع الغرب/);
  $('cwPlotStreetWidthW').value = ''; $('cwPlotCoverage').value = ''; $('cwPlotParkingCount').value = '';
  assert.deepEqual(plot.boxes().unread, []);
  const drawn = [];
  plot.draw({level_index: 0}, {envelope: [2, 3, 16, 20], parking: {stalls: [[0, 0, 2.5, 5.5]]}}, (tag, attrs) => drawn.push([tag, attrs['data-plot']]));
  assert.deepEqual(drawn, [['rect', 'envelope'], ['rect', 'stall']]);
});

// FB-42 (baseline Q10, brief V01): a 10 × 20 villa plot whose brief states no setbacks. The
// footprint rests on default setbacks and coverage that nobody stated; they are named as an
// assumption, and one press makes them the owner's own: 0 m setbacks and 100 % coverage.
check('FB-42: the assumed setbacks and coverage are named and can be dropped in one press', () => {
  const plot = createPlotRules(root, {storageKey: () => 'draft:plot-fb42', issueNames: {}, scopeNames: {}});
  $('cwType').value = 'residential';
  $('cwBrief').value = 'أبغى فيلا عائلية دورين بدون قبو.';
  $('cwWidth').value = '١٠'; $('cwDepth').value = '٢٠'; $('cwLevels').value = '2';
  for (const side of ['N', 'E', 'S', 'W']) { $('cwPlotSetback' + side).value = ''; $('cwPlotStreet' + side).checked = false; $('cwPlotStreetWidth' + side).value = ''; }
  $('cwStreet').value = 'N'; $('cwPlotFront').value = ''; $('cwUnits').value = '';
  $('cwPlotCoverage').value = ''; $('cwPlotParking').value = 'auto';
  $('cwBrief').fire('input');
  const before = plot.buildable();
  const assumed = plot.assumed();
  assert.ok(before > 0 && before < 100, 'the default envelope: ' + before);
  assert.equal(assumed.split('ارتداد ').length - 1, 4, assumed);
  assert.match(assumed, /^ارتداد الشمال \d/, assumed);
  assert.match(assumed, /نسبة بناء 75٪$/);
  assert.equal(plot.dropAssumed(), true);
  assert.deepEqual(['N', 'E', 'S', 'W'].map(s => $('cwPlotSetback' + s).value), ['0', '0', '0', '0']);
  assert.equal($('cwPlotCoverage').value, '100');
  assert.equal(plot.assumed(), '');
  assert.ok(plot.buildable() > before, plot.buildable() + ' > ' + before);
  assert.equal(plot.dropAssumed(), false, 'nothing left to drop');
  assert.deepEqual(plot.command().plot.setbacks_m, {N: 0, E: 0, S: 0, W: 0});
  assert.equal(plot.command().plot.max_coverage, 1);
  // A value the owner typed, or a setback the brief states, is not an assumption and stays.
  for (const side of ['N', 'E', 'S', 'W']) $('cwPlotSetback' + side).value = '';
  $('cwPlotCoverage').value = '٦٠';
  $('cwBrief').value = 'أبغى فيلا عائلية دورين. الارتداد 4 م من الشارع و2 م من الجوانب والخلف.'; $('cwBrief').fire('input');
  assert.equal(plot.assumed(), '');
  assert.equal(plot.dropAssumed(), false);
  assert.equal($('cwPlotSetbackN').value, '');
  assert.equal($('cwPlotCoverage').value, '٦٠');
  $('cwType').value = 'warehouse'; $('cwType').fire('change');
  assert.equal(plot.assumed(), '', 'other building types: no residential plot defaults');
});

console.log('PLOT RULES UI: ' + passed + ' passed, 0 failed');
