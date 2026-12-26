// FB-05 (readiness D1-06, D1-07, D1-08, D1-09, D1-11, D1-39): brief-reading slips, one case per
// slip, read by the page (brief-program.mjs, scene.js) and by the server (acs_brief_check,
// acs_programs) the same way.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import {analyzeBrief, buildStatedProgram, roomSizes} from '../../public/app/core/brief-program.mjs';
import {readBuildingType as readType} from '../../public/app/core/building-type.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
let passed = 0;
const check = (name, fn) => { fn(); passed++; console.log('PASS', name); };

const python = (code, input) => {
  const out = spawnSync('python3', ['-I', '-c', 'import sys,json;sys.path.insert(0,' + JSON.stringify(ROOT) + ');' + code],
    {input: JSON.stringify(input), encoding: 'utf8', cwd: ROOT, env: {...process.env, ACS_ENV: 'test'}});
  assert.equal(out.status, 0, out.stderr);
  return JSON.parse(out.stdout);
};
const serverRows = briefs => python('import acs_brief_check as B;print(json.dumps([[[r["metric"],r.get("family") or r.get("role"),'
  + 'r.get("sides"),r.get("expected")] for r in B.extract(b)] for b in json.load(sys.stdin)],ensure_ascii=False))', briefs);
const pageSizes = brief => roomSizes(brief).map(r => [r.family, r.sides]);
const serverSizes = rows => rows.filter(r => r[0] === 'stated_room_size_m').map(r => [r[1], r[2]]);

check('D1-06: a size after a colon, with the decimal comma or with «على» is held by both readers', () => {
  const briefs = ['فيلا دورين. مجلس الرجال: 5.75 × 5.50 م', 'فيلا دورين، مجلس ٥،٧٥ × ٥،٥٠ م',
    'فيلا دورين، مجلس 5,75 × 5,50 م', 'فيلا دورين، مجلس ٤ على ٥ م'];
  const server = serverRows(briefs);
  const want = [[['majlis', [5.75, 5.5]]], [['majlis', [5.75, 5.5]]], [['majlis', [5.75, 5.5]]], [['majlis', [4, 5]]]];
  briefs.forEach((b, i) => {
    assert.deepEqual(pageSizes(b), want[i], 'page: ' + b);
    assert.deepEqual(serverSizes(server[i]), want[i], 'server: ' + b);
  });
  // Unchanged: a colon that lists rooms gives the size to the room after it, «على» with no unit
  // in metres is no size, and a thousands comma is no decimal one.
  const others = ['شقة عائلية بأربع غرف نوم: مجلس أمامي نحو ٣٫٦ × ٤ م', 'مجلس 4 على 5 أشخاص', 'مستودع 1,200 × 30 م'];
  const serverOthers = serverRows(others);
  others.forEach((b, i) => assert.deepEqual(pageSizes(b), serverSizes(serverOthers[i]), b));
  assert.deepEqual(pageSizes(others[0]), [['majlis', [3.6, 4]]]);
  assert.deepEqual(pageSizes(others[1]), []);
  assert.equal(roomSizes(others[0])[0].evidence, 'مجلس أمامي نحو ٣٫٦ × ٤');
});

check('D1-07: «الارتفاع الصافي 11 م» and «ارتفاعه الصافي» are the clear height on the server', () => {
  const server = serverRows(['مستودع على أرض 40 في 60، الارتفاع الصافي 11 م', 'مستودع ارتفاعه الصافي 11 م',
    'مستودع بارتفاع صافي 9 م']);
  for (const rows of server) assert.deepEqual(rows.filter(r => r[0] === 'stated_clear_height_m').map(r => r[3]).length, 1);
  assert.deepEqual(server.map(rows => rows.find(r => r[0] === 'stated_clear_height_m')[3]), [11, 11, 9]);
});

check('D1-08: the size after «ومسبح» is the pool\'s, never the kitchen\'s before it', () => {
  const brief = 'استراحة فيها مجلس ومطبخ ومسبح 5×10';
  assert.deepEqual(pageSizes(brief), []);
  const [rows] = serverRows([brief]);
  assert.deepEqual(serverSizes(rows), []);
  assert.deepEqual(rows.filter(r => r[0] === 'stated_pool_size_m').map(r => r[2]), [[5, 10]]);
  // The kitchen keeps a size said with it.
  assert.deepEqual(pageSizes('مجلس ومطبخ 4×5 ومسبح'), [['kitchen', [4, 5]]]);
});

check('D1-09: rooms counted «لكل شاليه» or «كل فيلا» are one unit\'s, not the building\'s', () => {
  const briefs = ['منتجع فيه 4 شاليهات كل شاليه غرفتين نوم وصالة', 'مجمع 5 فلل، لكل فيلا 4 غرف نوم'];
  const server = serverRows(briefs);
  briefs.forEach((b, i) => {
    assert.deepEqual(server[i].filter(r => r[0] === 'stated_room_count' && r[1] === 'bedroom'), [], 'server: ' + b);
    assert.deepEqual(analyzeBrief(b).candidates.filter(c => c.metric === 'stated_room_count' && c.family === 'bedroom'), [], 'page: ' + b);
  });
  // Unchanged: the building's own count is still read.
  const [villa] = serverRows(['فيلا دورين فيها 4 غرف نوم']);
  assert.equal(villa.some(r => r[0] === 'stated_room_count' || r[0] === 'room_count'), true);
});

check('D1-11: a lab or a store in a school or a health brief is no factory or warehouse', () => {
  // A health centre's lab and drug store were read as a factory; a school's computer lab left the
  // school unsure. «معمل بلاستيك» and «مخزن مواد بناء» are still a factory and a warehouse.
  const briefs = ['مستوصف فيه معمل تحاليل وصيدلية ومخزن أدوية', 'مركز صحي فيه معمل تحاليل ومخزن أدوية',
    'مدرسة ثانوية بمعملين حاسب ومعمل كيمياء', 'معهد تدريب فيه معمل حاسب ومخزن كتب', 'عيادة أسنان فيها معمل أسنان ومخزن',
    'معمل بلاستيك على أرض 40×60', 'مخزن مواد بناء 30×50'];
  const server = python('import acs_programs as P;print(json.dumps([[P.read_type(b)["treated_as"],P.read_type(b)["confident"]] for b in json.load(sys.stdin)]))', briefs);
  assert.deepEqual(server.slice(0, 2).map(([t]) => ['factory', 'warehouse'].includes(t)), [false, false]);
  assert.deepEqual(server.slice(2), [['school', true], ['school', true], ['clinic', true], ['factory', true], ['warehouse', true]]);
  briefs.forEach((b, i) => {
    const page = readType(b);
    assert.deepEqual([page.treated_as, page.confident], server[i], 'page: ' + b);
  });
});

check('a count over a storey named apart is one more, on the page and on the server', () => {
  const cases = JSON.parse(fs.readFileSync(new URL('./fixtures/brief_check/storeys_over.json', import.meta.url), 'utf8'));
  for (const [brief, n] of [...cases.over, ...cases.own]) {
    const page = analyzeBrief(brief);
    assert.deepEqual(page.candidates.filter(c => c.metric === 'level_count').map(c => c.expected), [n], brief);
    // «في الدور الأرضي» names the storey under the count: nothing left to ask about.
    assert.deepEqual(page.questions.filter(q => q.includes('لا للمبنى كله')), [], brief);
  }
  // Unclear words: the page offers the count as he said it, or asks.
  for (const [brief, n] of cases.unclear) if (n)
    assert.deepEqual(analyzeBrief(brief).candidates.filter(c => c.metric === 'level_count').map(c => c.expected), [n], brief);
});

check('D1-39: «4 أدوار وقبو» holds four storeys on the page, in the program and on the server', () => {
  const brief = 'مبنى مكاتب 4 أدوار وقبو على أرض 30×40';
  const [rows] = serverRows([brief]);
  assert.deepEqual(rows.filter(r => r[0] === 'level_count').map(r => r[3]), [4]);
  assert.deepEqual(analyzeBrief(brief).candidates.filter(c => c.metric === 'level_count').map(c => c.expected), [4]);
  assert.deepEqual(buildStatedProgram({brief}).requirements.filter(r => r.metric === 'level_count').map(r => r.expected), [4]);
  // An annex or a roof room still leaves the count to be asked about (FB-41).
  assert.deepEqual(buildStatedProgram({brief: 'فيلا دورين وملحق علوي'}).requirements.filter(r => r.metric === 'level_count'), []);
});

console.log('READING SLIPS: ' + passed + ' passed');
