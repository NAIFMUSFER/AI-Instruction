/* Reading step 1, release B (28 December 2026): the quick start's confirmation says once what his words seem to say
   against his boxes, and the boxes win. Node only, no browser, no network.
   Run: node tests/remediation/test_start_doubts.mjs */
import assert from 'node:assert/strict';
import {buildBriefProgram} from '../../public/app/core/brief-program.mjs';
import {plotPreflight} from '../../public/app/core/plot-rules.mjs';
import {quickDoubts} from '../../public/app/ui/design-start.mjs';
import {typeToAsk} from '../../public/app/ui/building-type.mjs';
import {closedRequest} from '../../public/app/core/building-type.mjs';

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
  ['A count his words say and the table does not is taken, not only said', () => {
    const home = (extra = {}) => ({villa: true, bedroom: '', bathroom: '', fits: () => true, ...extra});
    const start = (brief, h) => {
      const doubts = [], program = buildBriefProgram({...form(brief), levels: '2', depth: '30'}, doubts, h);
      return {rows: program.requirements.filter(r => r.metric === 'room_count' || r.metric.startsWith('building_')), said: doubts.join(' | ')};
    };
    const seven = 'فيلا دورين على أرض 20 × 30 م فيها 7 غرف نوم';
    let r = start(seven, home());
    assert.deepEqual(r.rows.map(x => [x.role, x.expected, x.source_id]), [['bedroom', 7, 'brief:text']], 'his 7, asked and never a block');
    assert.match(r.said, /فنأخذ به من وصفك كما كتبته: غرف النوم/);
    r = start(seven, home({bedroom: '4'}));
    assert.deepEqual([r.rows, r.said], [[], ''], 'a box he typed wins; its own line says the difference');
    r = start(seven, home({fits: () => false}));
    assert.deepEqual(r.rows, []);
    assert.match(r.said, /لا يدخل جدول المتطلبات: غرف النوم .*نسألك عنه قبل الاعتماد/, 'what is not taken is not said to be taken');
    assert.match(start('عمارة دورين على أرض 20 × 30 م فيها 12 غرفة نوم', home({villa: false})).said, /لا يدخل جدول المتطلبات/);
    const sized = 'فيلا دورين على أرض 20 × 30 م. عرض المبنى 14 م وعمق المبنى 18 م';
    assert.deepEqual(start(sized, home({holds: () => true})).rows.map(x => x.expected), [14, 18]);
    r = start(sized, home({holds: () => false}));
    assert.deepEqual(r.rows, []);
    assert.match(r.said, /لا تتسع له أرضك بارتداداتها، فلم نأخذ به/);
    assert.deepEqual(start('فيلا دورين على أرض 20 × 30 م. عرض المبنى 24 م وعمق المبنى 18 م', home()).rows, [], 'a side longer than his land');
  }],
  ['The same difference found twice is shown once, and both sentences go with the start', () => {
    const land = 'تعارض بين الوصف والحقول في أبعاد الأرض: الوصف يذكر «أرض 20 × 30» والحقول عرض الأرض 25 م وعمق الأرض 30 م. صحّح أحدهما قبل التوليد.';
    const said = [land.replace('× 30»', '× 30 م»'), land, 'تعارض بين الوصف والحقول في عرض الموقع (م): الوصف يذكر «أرض 20 × 30» والحقل 25. صحّح الوصف أو القيمة قبل التوليد.',
      'قرأنا في وصفك ارتدادات (الشمال 9 م) لا يتسع معها مبناك أو مواقفه في أرضك، فلم نأخذ بها. إن كانت لأرضك فاكتبها في خانات الارتدادات.',
      'الارتدادات التي ذكرتها (الشمالي 9 م) لا تترك مساحة بناء كافية (أقل من 3 م) في أرض 20 × 10 م.',
      'ذكرتَ في الوصف «دورين» و«ملحق»، وعدد الأدوار المؤكد 2. هل «ملحق» دور إضافي فوق الأدوار؟ إن كان كذلك فاجعل عدد الأدوار 3، وإن لم يكن فاحذفه من الوصف أو اكتب أنه لا يُبنى.'];
    const shown = quickDoubts(said);
    assert.equal(shown.doubts.length, 3, shown.doubts.join('\n'));
    assert.deepEqual(shown.said, said);
    assert.ok(shown.doubts.every(text => !/صحّح|فاجعل|فاحذفه/.test(text)), 'a question, never an order');
  }],
  ['A clinic with an office of its own, or a neighbour who has a shop, is a clinic', () => {
    for (const text of ['عيادة أسنان فيها ثلاث غرف كشف ومكتب للمدير', 'عيادة جلدية بدور ارضي، محل ورد جارنا', 'عيادة بدون مكاتب']) {
      assert.equal(closedRequest(text), 'clinic', text);
      assert.notEqual(typeToAsk(text, null)?.runner_up, 'clinic', text);
    }
    for (const text of ['عيادة ومكاتب', 'مجمع مكاتب لشركة تدير عيادات أسنان'])
      assert.deepEqual([closedRequest(text), typeToAsk(text, null)?.type], [null, 'office'], text + ' is asked before the start');
  }],
];
let passed = 0;
for (const [name, run] of cases) { run(); passed += 1; console.log('PASS ' + name); }
console.log(`START DOUBTS: ${passed} passed`);
