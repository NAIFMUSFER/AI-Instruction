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
import {briefPlot, briefStreets, plotPreflight} from '../../public/app/core/plot-rules.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const {streets, plots} = JSON.parse(readFileSync(path.join(ROOT, 'tests/remediation/fixtures/plot_rules/brief_plot.json'), 'utf8'));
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
  assert.ok(plots.length >= 7);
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
    // 4 m all round leave 12 × 22 m: a 14 × 20 m building is refused before paying,
    // where the default setbacks would have let it through.
    {brief: 'فيلا على أرض 20 × 30 م. الارتداد 4 م من كل الجهات.', requirements: rows({building: [14, 20]}), plot: parking},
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
        P.resolve(c['plot'], c['brief'], c['requirements'], None, program=c.get('program'), brief_words=True)
        out.append(None)
    except PlanError as e:
        out.append(e.code)
print(json.dumps(out))`, cases);
  assert.deepEqual(cases.map(c => plotPreflight(c)?.code ?? null), server);
  assert.deepEqual(server, [null, null, 'PLOT_BUILDING_EXCEEDS_ENVELOPE', null, null, null, 'PLOT_BUILDING_EXCEEDS_ENVELOPE']);
});

console.log('BRIEF PLOT: ' + passed + ' passed');
