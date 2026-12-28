/* Reading step 1, release B (28 December 2026): the quick start's confirmation says once what his words seem to say
   against his boxes, and the boxes win. Node only, no browser, no network.
   Run: node tests/remediation/test_start_doubts.mjs */
import assert from 'node:assert/strict';
import {buildBriefProgram} from '../../public/app/core/brief-program.mjs';
import {plotPreflight} from '../../public/app/core/plot-rules.mjs';

const form = (brief, extra = {}) => ({brief, type: 'residential', width: '20', depth: '25', levels: '3', rows: [], ...extra});
const rowOf = (program, metric) => program.requirements.find(r => r.metric === metric);

const cases = [
  ['A box that differs from the words is one doubt, and the box is his row on its own line', () => {
    const input = form('فيلا على أرض 41 × 52 م من دورين');
    assert.throws(() => buildBriefProgram(input), /تعارض بين الوصف والحقول/);
    const doubts = [], program = buildBriefProgram(input, doubts);
    assert.ok(doubts.length && doubts.every(text => /تعارض/.test(text)), doubts.join(' | '));
    assert.equal(doubts.filter(text => /الأرض/.test(text)).length, 1, 'the two sides of the land are said once: ' + doubts.join(' | '));
    for (const [metric, value] of [['site_width_m', 20], ['site_depth_m', 25], ['level_count', 3]]) {
      const row = rowOf(program, metric);
      assert.deepEqual([row.expected, row.source_id], [value, 'brief:form'], metric);
      assert.equal(Array.from(program.brief).slice(row.source_span.start, row.source_span.end).join(''), row.evidence);
    }
  }],
  ['Words that say what the boxes say raise none, and keep his words as the evidence', () => {
    const doubts = [], program = buildBriefProgram(form('فيلا على أرض 20 × 25 م من ثلاثة أدوار'), doubts);
    assert.deepEqual(doubts, []);
    assert.notEqual(rowOf(program, 'site_width_m').source_id, 'brief:form');
  }],
  ['A value the table lacks and a value said twice stop nothing', () => {
    const doubts = [], brief = 'فيلا على أرض 20 × 25 م من ثلاثة أدوار فيها 4 غرف نوم و3 حمامات. المطبخ 4 × 5 م. المطبخ 3 × 3 م';
    assert.doesNotThrow(() => buildBriefProgram(form(brief), doubts));
    const plain = []; buildBriefProgram(form('عمارة على أرض 20 × 25 م من ثلاثة أدوار ومن خمسة أدوار'), plain);
    assert.equal(rowOf(buildBriefProgram(form('عمارة على أرض 20 × 25 م من ثلاثة أدوار ومن خمسة أدوار'), []), 'level_count').expected, 3, 'the box decides');
  }],
  ['Setbacks only read in his words give way; the same lines typed still refuse', () => {
    const brief = 'فيلا دورين. ارتداد 9 م من كل الجهات';
    const requirements = [['site_width_m', 20], ['site_depth_m', 30], ['building_width_m', 14], ['building_depth_m', 22], ['level_count', 2]]
      .map(([metric, expected]) => ({metric, expected}));
    const plot = {streets: ['N'], setbacks_m: {}, parking: {placement: 'none'}};
    const read = plotPreflight({brief, requirements, plot, chosen: 'villa'});
    assert.match(read.doubt, /^قرأنا في وصفك ارتدادات \(.*9 م.*فلم نأخذ بها/);
    assert.equal(read.code, undefined, 'a doubt is no refusal');
    const typed = plotPreflight({brief, requirements, plot: {...plot, setbacks_m: {N: 9, S: 9, E: 9, W: 9}}, chosen: 'villa'});
    assert.ok(typed.code && typed.message && !typed.doubt, JSON.stringify(typed));
  }],
];
let passed = 0;
for (const [name, run] of cases) { run(); passed += 1; console.log('PASS ' + name); }
console.log(`START DOUBTS: ${passed} passed`);
