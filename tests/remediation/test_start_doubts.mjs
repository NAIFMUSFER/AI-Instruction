/* Reading step 1, release B (28 December 2026): the quick start's confirmation says once what his words seem to say
   against his boxes, and the boxes win. Node only, no browser, no network.
   Run: node tests/remediation/test_start_doubts.mjs */
import assert from 'node:assert/strict';
import {buildBriefProgram} from '../../public/app/core/brief-program.mjs';
import {plotPreflight} from '../../public/app/core/plot-rules.mjs';
import {quickDoubts, withUnheld} from '../../public/app/ui/design-start.mjs';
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
  // The checker's second look (28 December 2026): one floor's count was ordered for the whole house, a flat's or a
  // neighbour's size for the building. A rule reads the number; only he knows what it counts.
  ['A number his words say and no box holds is named to him, and never becomes a requirement', () => {
    const start = (brief, h, type = 'residential') => {
      const doubts = [], program = buildBriefProgram({...form(brief), type, levels: '2', depth: '30'}, doubts, h);
      return {rows: program.requirements.filter(r => !/^(?:site_|level_count)/.test(r.metric)).map(r => r.metric), said: doubts.join(' | ')};
    };
    const villa = {villa: true, bedroom: '', bathroom: ''}, WAY = 'يصل وصفك كاملًا مع الطلب، وقد نسألك عن هذه الأرقام في المراجعة إن اختلف التصميم عنها. ولنلتزم بها من البداية اكتبها هناك.';
    for (const [brief, home, names, type] of [
      ['فيلا دورين على أرض 20 × 30 م فيها 7 غرف نوم', villa, ['غرف النوم («7 غرف نوم»)']],
      ['فيلا دورين على أرض 20 × 30 م فيها غرفتين نوم تحت و4 غرف نوم فوق', villa, ['4 غرف نوم']],
      ['عمارة دورين على أرض 20 × 30 م، المبنى 12 × 12 م', {villa: false, bedroom: '2', bathroom: '2'}, ['عرض المبنى وعمق المبنى («']],
      ['عمارة دورين على أرض 20 × 30 م. عمارة الجار عرض المبنى 12 م', {villa: false, bedroom: '2', bathroom: '2'}, ['«عرض المبنى 12 م»']],
      ['مستودع على أرض 20 × 30 م، مساحة المبنى 4000 م²', null, ['«مساحة المبنى 4000 م²»'], 'warehouse'],
    ]) {
      const {rows, said} = start(brief, home, type);
      assert.deepEqual(rows, [], brief);
      for (const name of names) assert.ok(said.includes(name), name + ' in ' + said);
      assert.ok(said.endsWith(WAY), said);
      assert.equal(said.match(/ذكر وصفك/g).length, 1, 'one sentence for all of them');
      assert.doesNotMatch(said, /فنأخذ به|ونسألك عنه/, 'nothing is promised');
      assert.deepEqual(quickDoubts([said]).doubts, [said], 'and he sees all of it before he starts');
    }
    const seven = 'فيلا دورين على أرض 20 × 30 م فيها 7 غرف نوم';
    assert.equal(start(seven, {...villa, bedroom: '4'}).said, '', 'his box, whose own line says the difference (typed-lines.mjs)');
    const flat = 'عمارة دورين على أرض 20 × 30 م، الشقة 3 غرف نوم';
    assert.equal(start(flat, {villa: false, bedroom: '3', bathroom: '2'}).said, '', 'the box says the same');
    assert.match(start(flat, {villa: false, bedroom: '2', bathroom: '2'}).said, /غرف النوم \(«[^»]*3 غرف نوم»\)/);
    const two = start('فيلا دورين على أرض 20 × 30 م: 3 غرف نوم بحماماتها و2 غرف نوم بحمام مشترك', villa).said;
    assert.match(two, /«3 غرف نوم»، «و?2 غرف نوم»/, 'both numbers, under one name');
    // The third look: a filled box and two counts in his words; the box's own line says neither (typed-lines.mjs).
    for (const beds of ['4', '6']) {
      const {said} = start('فيلا دورين على أرض 20 × 30 م فيها 5 غرف نوم وملحق فيه 2 غرف نوم', {...villa, bedroom: beds});
      assert.match(said, /«5 غرف نوم»، «2 غرف نوم»/, 'box ' + beds + ': ' + said);
    }
  }],
  ['A room count only the server reads, unlike the option he presses, is named with the others', () => {
    const roles = ['bedroom', 'master_bedroom'], five = {roles, count: 5, words: 'خمسه غرف نوم'};
    const option = [{metric: 'room_count', role: 'bedroom', expected: 4}], flats = [{metric: 'room_count_per_unit', role: 'bedroom', expected: 2}, {metric: 'room_count', role: 'bedroom', expected: 12}];
    const [said] = withUnheld([], [five], option);
    assert.match(said, /غرف النوم \(«خمسه غرف نوم»\)\. يصل وصفك/); assert.deepEqual(quickDoubts([said]).doubts, [said]);
    for (const [counts, rows, why] of [[[five], [{...option[0], expected: 5}], 'the option holds it'], [[{...five, count: 3, min: true}], option, '«على الأقل» is met'],
      [[five], [], 'no option to differ from'], [[{...five, count: 2}], flats, 'the flat\'s own count'], [[{...five, count: 12}], flats, 'the building\'s'], [undefined, option, 'an older server']])
      assert.deepEqual(withUnheld([], counts, rows), [], why);
    assert.equal(withUnheld([], [{...five, count: 3}], flats).length, 1, 'neither the flat\'s nor the building\'s');
    const clash = 'تعارض بين الوصف والحقول في غرف النوم: الوصف يذكر 5 والحقل 4. صحّح أحدهما قبل التوليد.';
    assert.deepEqual(withUnheld([clash], [five], option), [clash], 'he is asked about it already');
    const doubts = []; buildBriefProgram({...form('عمارة على أرض 20 × 25 م، عرض المبنى 12 م')}, doubts, {villa: true, bedroom: '', bathroom: ''});
    const [one, ...more] = withUnheld(doubts, [five], option);
    assert.deepEqual(more, []); assert.equal(one.match(/ذكر وصفك/g).length, 1, 'one sentence'); assert.ok(one.includes('«عرض المبنى 12 م»') && one.includes('«خمسه غرف نوم»'), one);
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
