// The street and setbacks a brief states, read on the member page before the paid step
// as the server reads them for the generation (live job f5637e48, 2026-12-11: «والمدخل من
// الشمال على شارع بعرض 15 م. الارتداد 6 م من الشارع و2 م من الجوانب والخلف» was generated
// with an assumed street and 3 m / 1.5 m setbacks). The cases are shared with
// tests/remediation/test_brief_plot.py (acs_plot_rules.brief_streets/_from_brief).
//   node tests/remediation/test_brief_plot.mjs
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {analyzeBrief, dimensionMentions, roomSizes, roomTotals, landArea, plotConflict, unclearItems, unclearQuestion} from '../../public/app/core/brief-program.mjs';
import {reviewBrief} from '../../public/app/core/brief-decisions.mjs';
import {briefPlot, briefStreets, plotPreflight} from '../../public/app/core/plot-rules.mjs';
import {readResidential} from '../../public/app/core/residential-program.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const {streets, plots} = JSON.parse(readFileSync(path.join(ROOT, 'tests/remediation/fixtures/plot_rules/brief_plot.json'), 'utf8'));
const {land, flats, flat_rooms: flatRooms} = JSON.parse(readFileSync(path.join(ROOT, 'tests/remediation/fixtures/brief_check/land_and_flats.json'), 'utf8'));
let passed = 0;
const check = (name, fn) => { fn(); passed++; console.log('PASS', name); };
const python = (code, input) => {
  const out = spawnSync('python3', ['-c', 'import sys,json;sys.path.insert(0,' + JSON.stringify(ROOT) + ');' + code],
    {input: JSON.stringify(input), encoding: 'utf8', cwd: ROOT, env: {...process.env, ACS_ENV: 'test'}});
  assert.equal(out.status, 0, out.stderr);
  return JSON.parse(out.stdout);
};
const LIVE = 'فيلا دورين على أرض 20 × 30 م، والمدخل من الشمال على شارع بعرض 15 م. الارتداد 6 م من الشارع و2 م من الجوانب والخلف. بدون قبو.';
const rows = ({w = 20, d = 30, levels = 2, building = null} = {}) => [
  {metric: 'site_width_m', expected: w}, {metric: 'site_depth_m', expected: d}, {metric: 'level_count', expected: levels},
  {metric: 'unit_count', expected: 1},
  ...(building ? [{metric: 'building_width_m', expected: building[0]}, {metric: 'building_depth_m', expected: building[1]}] : [])];

check('the shared street cases', () => {
  assert.ok(streets.length >= 12);
  for (const c of streets) assert.deepEqual(briefStreets(c.brief), {sides: c.sides, widths: c.widths, loose: c.loose}, c.brief);
});

check('the shared plot cases', () => {
  assert.ok(plots.length >= 9);
  for (const c of plots) {
    const out = briefPlot(c.brief, {streets: c.plot.streets || [], streetWidth: c.plot.street_width_m ?? null,
      streetWidths: c.plot.street_widths_m || {}, setbacks: c.plot.setbacks_m || {}});
    const kept = values => Object.fromEntries(Object.entries(values).filter(([side, v]) => v != null && side !== out.streets[0]));
    assert.deepEqual({streets: out.streets, street_width_m: out.streetWidth, street_widths_m: kept(out.streetWidths),
      setbacks_m: Object.fromEntries(Object.entries(out.setbacks).filter(([, v]) => v != null))}, c.expect, c.brief);
  }
});

check('the page gives the verdict the generation gives, with the brief\'s own setbacks', () => {
  const parking = {parking: {placement: 'none'}};
  const cases = [
    {brief: LIVE, requirements: rows(), plot: {}},
    {brief: LIVE, requirements: rows(), plot: {streets: ['S'], setbacks_m: {N: 4}}},
    // 4 m all round leave 12 × 22 m, too little for a 14 × 20 m building. Only read in his words, they give
    // way to what he confirmed and he is told so before the start; typed in the boxes, they stop it.
    {brief: 'فيلا على أرض 20 × 30 م. الارتداد 4 م من كل الجهات.', requirements: rows({building: [14, 20]}), plot: parking},
    {brief: 'فيلا على أرض 20 × 30 م. الارتداد 4 م من كل الجهات.', requirements: rows({building: [14, 20]}), plot: {...parking, setbacks_m: {N: 4, S: 4, E: 4, W: 4}}},
    {brief: 'فيلا على أرض 20 × 30 م.', requirements: rows({building: [14, 20]}), plot: parking},
    {brief: 'فيلا على أرض 20 × 30 م. الارتداد 3 م من كل الجهات.', requirements: rows({building: [14, 20]}), plot: parking},
    // The confirmed program's street and setback, the brief's words for the rest: 13 × 26 m left.
    {brief: LIVE, requirements: rows({building: [12, 20]}), plot: parking,
      program: {site: {street_sides: ['E'], street_width_m: 20, setbacks_m: {E: 5}}}},
    {brief: LIVE, requirements: rows({building: [17, 20]}), plot: parking},
  ];
  const server = python(`
import acs_plot_rules as P
from acs_plan_review import PlanError
out=[]
for c in json.load(sys.stdin):
    try:
        rules = P.resolve(c['plot'], c['brief'], c['requirements'], None, program=c.get('program'), brief_words=True)
        out.append(next((a for a in rules['assumptions'] if a.startswith('قرأنا في وصفك ارتدادات')), None))
    except PlanError as e:
        out.append(e.code)
print(json.dumps(out))`, cases);
  assert.deepEqual(cases.map(c => { const said = plotPreflight(c); return said?.code ?? said?.doubt ?? null; }), server);
  assert.deepEqual(server.map(s => s && (s.startsWith('PLOT_') ? s : 'told')), [null, null, 'told', 'PLOT_BUILDING_EXCEEDS_ENVELOPE', null, null, null, 'told']);
  assert.match(server[2], /شمال 4 م.*لا يتسع معها مبناك أو مواقفه في أرضك، فلم نأخذ بها\. إن كانت لأرضك فاكتبها في خانات الارتدادات\.$/);
});

// 2026-12-24: «مساحة الأرض: 300 متر مربع … يمكن توسيع الأرض إلى 400»، «يحتوي كل دور على شقتين»
// and «كل شقة مكونة من أربع غرف», read by the page and the server alike.
const FLATS = 'عمارة سكنية. مساحة الأرض الإجمالية: 300 متر مربع. يحتوي كل طابق على شقتين سكنيتين منفصلتين. كل شقة مكونة من أربع غرف. يمكن توسيع الأرض إلى 400 متر مربع كحد أقصى.';

check('the shared land cases', () => {
  assert.ok(land.length >= 80);
  for (const c of land) {
    const said = landArea(c.brief);
    assert.deepEqual(said && {value: said.value, max: said.max, bound: said.bound, evidence: said.evidence}, c.read, c.brief);
  }
});

check('typed sides that contradict the land are refused in the server\'s words', () => {
  const cases = [FLATS, ...land.filter(c => c.read).map(c => c.brief), 'مساحة البناء 300 م²']
    .flatMap(brief => [[15, 20], [20, 20], [20, 25], [10, 20], [17.32, 17.32]].map(([w, d]) => ({brief, w, d})));
  const server = python(`
import acs_brief_check as B
print(json.dumps([B.plot_conflict(c['brief'],[{'metric':'site_width_m','expected':c['w']},{'metric':'site_depth_m','expected':c['d']}]) for c in json.load(sys.stdin)]))`, cases);
  assert.deepEqual(cases.map(c => plotConflict(c.brief, c.w, c.d, 'البدء') ?? null), server);
  assert.deepEqual(server.slice(0, 5).map(Boolean), [false, false, true, true, false]);
  assert.match(server[2], /«مساحة الأرض الإجمالية: 300 متر مربع» \(حتى 400 م²\).*أي 500 م²/u);
  assert.equal(plotConflict(FLATS, 20, null, 'التوليد') ?? null, null);
});

check('the page keeps the limit beside the area', () => {
  assert.deepEqual(analyzeBrief(FLATS).site_area_m2, {value: 300, evidence: 'مساحة الأرض الإجمالية: 300 متر مربع', max: 400});
  const area = 'مساحة الأرض 300 م² قابلة للزيادة إلى 400';
  const asked = sides => analyzeBrief('أرض ' + sides + ' م، ' + area).questions.filter(q => /لا تساوي العرض × العمق/u.test(q)).length;
  assert.deepEqual([asked('15 × 20'), asked('20 × 20'), asked('20 × 25')], [0, 0, 1]);
  // Up to a limit, the other side is not known; from an exact area it is offered as before.
  const depth = text => analyzeBrief(text).candidates.find(c => c.metric === 'site_depth_m')?.expected ?? null;
  assert.equal(depth('عرض الأرض 15 م، ومساحة الأرض 300 م²'), 20);
  assert.equal(depth('عرض الأرض 15 م، و' + area), null);
  const warned = text => reviewBrief(text).warnings.some(w => w.startsWith('مساحة الأرض'));
  assert.deepEqual(['18 × 20', '20 × 25'].map(size => warned('مستودع على أرض 300 م² قابلة للزيادة إلى 400، المبنى ' + size + ' م')), [false, true]);
  assert.equal(warned('مستودع على أرض 300 م²، المبنى 18 × 20 م'), true);
});

check('the flats of every floor', () => {
  for (const c of flats) {
    assert.deepEqual(analyzeBrief(c.brief).candidates.filter(x => x.metric === 'unit_count_per_level').map(x => x.expected),
      c.per_floor ? [c.per_floor] : [], c.brief);
    if (c.per_floor) assert.deepEqual([readResidential(c.brief).units, readResidential(c.brief).scope], [c.per_floor, 'per_level'], c.brief);
  }
});

check('a flat\'s rooms with no word of the bedrooms are asked about', () => {
  for (const c of flatRooms) {
    const items = unclearItems(c.brief).filter(i => i.id === 'brief-flat-rooms');
    assert.deepEqual(items.map(i => i.quote), c.quote ? [c.quote] : [], c.brief);
    assert.equal(readResidential(c.brief).bedrooms !== undefined && !!c.quote, false, c.brief);
  }
  const server = python(`
import acs_brief_check as B
print(json.dumps([[B.unclear_question(i) for i in B.unclear_items(b)] for b in json.load(sys.stdin)]))`, flatRooms.map(c => c.brief));
  assert.deepEqual(flatRooms.map(c => unclearItems(c.brief).map(unclearQuestion)), server);
});

check('frontage and depth are lengths, even when introduced by مساحة', () => {
  const t=readFileSync(path.join(ROOT,'tests/fixtures/briefs/west-core-apartment-ar.txt'),'utf8');
  assert.equal(landArea(t),null);
  assert.deepEqual(dimensionMentions(t).filter(m=>m.scope==='site').map(m=>m.sides),[[30,25]]);
  for(const brief of [t,t.replace('في كل دور شقتان','شقتان في كل دور')]){
    assert.deepEqual(roomTotals(brief).filter(r=>r.family==='bedroom').map(r=>[r.flat_scope,r.expected]),[['front',3],['rear',2]]);
    const a=analyzeBrief(brief);
    assert.deepEqual(a.questions,[]);
    assert.ok(!a.candidates.some(c=>c.metric==='room_count'&&c.role==='bedroom'));
  }
  assert.ok(unclearItems(t.replace('في هذه الشقة','في العمارة')).some(r=>r.bare==='مجلس'));
  assert.ok(!roomTotals(t.replace('شقتان','ثلاث شقق')).some(r=>r.flat_scope));
  const sizes=roomSizes(t);
  assert.deepEqual(sizes.map(r=>[r.role,r.count,r.sides]),[
    ['majlis',1,[5,4.5]],['living',1,[5,5]],['kitchen',1,[4,4]],['bedroom',2,[4,3.5]]]);
  for(const r of sizes)assert.equal(t.slice(r.source_span.start,r.source_span.end),r.evidence);
  assert.equal(landArea('أرض مستطيلة بمساحة 750 متر مربع').value,750);
  assert.deepEqual(roomSizes('مطبخ وفي الممر، صالة بمقاس 6 × 5 م').map(r=>r.role),['living']);
});

check('a long run of spaces costs nothing', () => {
  const started = performance.now();
  assert.equal(landArea('أرض' + ' '.repeat(3000) + '300 م²' + ' '.repeat(3000) + 'كذا').value, 300);
  assert.ok(performance.now() - started < 1000);
});

console.log('BRIEF PLOT: ' + passed + ' passed');
