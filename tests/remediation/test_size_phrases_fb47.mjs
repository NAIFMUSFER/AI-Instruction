// FB-47 (owner villa test, 2026-12-17): room sizes said with «بمقاس داخلي صافٍ يقارب»، «بمقاس
// تقريبي» or with the room's describing words before them were listed as unread; two kitchens
// shared one label; a size said as a minimum («لا يقل عن») had no reading of its own. One case
// per slip, read by the page (brief-program.mjs roomSizes) and the server (acs_brief_check) alike.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import {roomSizes, sizeShown, sizeSides} from '../../public/app/core/brief-program.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
let passed = 0;
const check = (name, fn) => { fn(); passed++; console.log('PASS', name); };

const python = (code, input) => {
  const out = spawnSync('python3', ['-I', '-c', 'import sys,json;sys.path.insert(0,' + JSON.stringify(ROOT) + ');' + code],
    {input: JSON.stringify(input), encoding: 'utf8', cwd: ROOT, env: {...process.env, ACS_ENV: 'test'}});
  assert.equal(out.status, 0, out.stderr);
  return JSON.parse(out.stdout);
};
// [family, sides, count, label, shown, bound, evidence] of every room size, as each reader holds it.
const serverSizes = briefs => python('import acs_brief_check as B;print(json.dumps([[[r.get("family"),r["sides"],r["count"],'
  + 'r["label"],r["shown"],r.get("bound"),r["evidence"]] for r in B.extract(b) if r["metric"]=="stated_room_size_m"] '
  + 'for b in json.load(sys.stdin)],ensure_ascii=False))', briefs);
const pageSizes = brief => roomSizes(brief).map(r => [r.family, r.sides, r.count, r.label, r.shown, r.bound ?? null, r.evidence]);
const same = briefs => {
  const server = serverSizes(briefs);
  briefs.forEach((brief, i) => assert.deepEqual(pageSizes(brief), server[i], brief));
  return server;
};
const unread = brief => python('import acs_brief_check as B;b=json.load(sys.stdin);'
  + 'print(json.dumps([u["label"] for u in B.unread_items(b,B.extract(b))],ensure_ascii=False))', brief);

check('the words that bring a size in do not cut it off from its room', () => {
  const briefs = ['فيلا دورين.\n- مجلس رجال داخل الكتلة المنحنية بمقاس داخلي صافٍ يقارب 7 × 8 أمتار.',
    'فيلا دورين.\n- صالة عائلية رئيسية بمقاس داخلي صافٍ يقارب 8 × 9 أمتار.',
    'فيلا دورين.\n- مكتب منزلي بمقاس تقريبي 5 × 6 أمتار.',
    'فيلا دورين.\n- غرفة رياضة بمساحة تقريبية 6 × 7 أمتار.'];
  const server = same(briefs);
  assert.deepEqual(server.map(rows => rows.map(r => [r[0], r[1], r[3]])), [
    [['majlis', [7, 8], 'مقاس مجلس رجال']], [['living', [8, 9], 'مقاس صالة عائلية رئيسية']],
    [['office', [5, 6], 'مقاس مكتب منزلي']], [['gym', [6, 7], 'مقاس غرفة رياضة']]]);
  assert.deepEqual(unread(briefs[0]), [], 'nothing of the majlis line is left unread');
});

check('two kitchens and two living rooms keep their own words: no two rows share a label', () => {
  const brief = 'فيلا دورين.\n- مطبخ رئيسي عائلي بمقاس تقريبي 6 × 7 أمتار.\n- مطبخ تحضيري خلفي بمقاس 4 × 5 أمتار.\n'
    + '- صالة عائلية رئيسية بمقاس داخلي صافٍ يقارب 8 × 9 أمتار.\n- صالة عائلية علوية بمقاس تقريبي 6 × 8 أمتار.';
  const [rows] = same([brief]);
  assert.deepEqual(rows.map(r => r[3]), ['مقاس مطبخ رئيسي عائلي', 'مقاس مطبخ تحضيري خلفي',
    'مقاس صالة عائلية رئيسية', 'مقاس صالة عائلية علوية']);
  // A word that is no describing word stops the name: «داخل الكتلة» is where the majlis is.
  const [majlis] = same(['فيلا.\n- مجلس رجال داخل الكتلة المنحنية بمقاس 7 × 8 م']);
  assert.equal(majlis[0][3], 'مقاس مجلس رجال');
});

check('a size after «والارض» or «والمبنى» is the land\'s or the building\'s, never the room\'s before it', () => {
  const none = same(['فيلا دورين ٤ غرف نوم والارض ٢٠×٣٠ متر', 'فيلا دورين مجلس وصالة ومطبخ والارض ٢٠ في ٣٠ متر', 'فيلا فيها صالة كبيرة وارضي ١٥ في ٢٥ متر',
    'فيلا مجلس وصالة والقطعة ٢٠×٣٠', 'فيلا ٥ غرف نوم والموقع ٢٠ في ٢٥', 'فيلا مجلس وصالة والمبنى ١٥ في ٢٠', 'فيلا صالة وارضنا ٢٠ في ٣٠',
    'فيلا ٥ غرف نوم وابعاد ارضي ٢٠×٣٠ متر', 'فيلا ٥ غرف نوم قطعة ٢٠×٣٠ متر', 'فيلا ٥ غرف نوم والبلك ٢٠×٣٠ متر']);
  assert.deepEqual(none, none.map(() => []));
  const kept = same(['فيلا ٤ غرف نوم ٤×٥ والارض ٢٠×٣٠ متر', 'فيلا غرفة نوم بالدور الارضي ٤×٥', 'فيلا غرفة نوم في الدور الأرضي مقاسها ٤ × ٥ م', 'فيلا مجلس أرضيته رخام ٥ × ٦ م',
    'فيلا دورين مجلس ارضه رخام ٥×٦ متر', 'فيلا فيها صالة ارضها بورسلان ٥×٦ متر', 'فيلا مجلس وابعاده ٥×٦ متر', 'فيلا مجلس ٥×٦ متر والموقع ٢٠×٣٠ متر']);
  assert.deepEqual(kept.map(rows => rows.map(r => r[1])), [[[4, 5]], [[4, 5]], [[4, 5]], ...Array(5).fill([[5, 6]])]);
});

check('«غرفة ضيفة» is the guest room, and a bulleted store is one room of the list', () => {
  const briefs = ['فيلا دورين.\n- غرفة ضيفة أو غرفة لكبار السن بمقاس 5 × 5.5 متر.',
    'فيلا دورين.\n- مخزن مؤن مستقل بمقاس 3 × 3 أمتار.'];
  const server = same(briefs);
  assert.deepEqual(server.map(rows => rows.map(r => [r[0], r[1]])), [[['guest_room', [5, 5.5]]], [['store', [3, 3]]]]);
  // A bullet opening the brief has no line before it: «مستودع مواد غذائية 50 × 36 م» is the building.
  assert.deepEqual(same(['- مستودع مواد غذائية 50 × 36 م', 'مستودع مواد غذائية 50 × 36 م']), [[], []]);
});

check('a size said as a minimum is held as one, before or after the size', () => {
  const briefs = ['فيلا دورين.\n- مخزن مؤن مستقل بمقاس لا يقل عن 3 × 3 أمتار.', 'فيلا دورين، مجلس 5 × 6 م على الأقل.',
    'فيلا دورين، مجلس 5 × 6 م.'];
  const server = same(briefs);
  assert.deepEqual(server.map(rows => rows.map(r => [r[0], r[1], r[5]])), [[['store', [3, 3], 'min']],
    [['majlis', [5, 6], 'min']], [['majlis', [5, 6], null]]]);
  assert.match(server[0][0][4], /^لا يقل عن 3 × 3 م صاف/u, 'the owner reads «لا يقل عن» in the row');
  assert.equal(sizeShown([3, 3], 'clear', 1, 'min'), 'لا يقل عن ' + sizeShown([3, 3]));
});

check('a minimum is kept by a larger room, never by a smaller one; an exact size stays exact', () => {
  const kept = python('import acs_brief_check as B;rows=json.load(sys.stdin);'
    + 'print(json.dumps([B.keeps(s,r) for r,s in rows]))', [
    [{sides: [3, 3], bound: 'min'}, [3.5, 4.2]], [{sides: [3, 3], bound: 'min'}, [3.02, 2.96]],
    [{sides: [3, 3], bound: 'min'}, [2.8, 4]], [{sides: [4.5, 5], bound: 'min'}, [5.2, 4.4]],
    [{sides: [5, 6]}, [6, 5]], [{sides: [5, 6]}, [6.5, 5]]]);
  assert.deepEqual(kept, [true, true, false, false, true, false]);
});

check('a size at the end of a sentence is read, with or without its unit', () => {
  for (const end of ['.', '. ما ابي قبو', '. المسبح كبير', '.\nو٤ غرف نوم', '؛ بدون قبو', '، بدون قبو', ' م. بدون قبو']) for (const size of ['٥×٦', '5 × 6', '٥ في ٦', '5.5 × 6.25'])
    assert.equal(roomSizes('فيلا دورين المجلس ' + size + end).filter(r => r.role === 'majlis').length, 1, size + end);
  // a decimal is not cut in two
  assert.deepEqual(sizeSides(roomSizes('فيلا دورين المجلس 5.5 × 6.25. المطبخ 4 × 4')[0]), [5.5, 6.25]);
});

check('what has no room of its own to hold it stays listed as unread, never guessed', () => {
  const brief = 'فيلا دورين.\n- بهو استقبال مزدوج الارتفاع بمقاس تقريبي 5 × 7 أمتار.\n'
    + '- فناء مفتوح للسماء بمساحة تقريبية 10 × 12 مترًا.\n- خمس غرف نوم للأبناء.\n- كل غرفة بأبعاد داخلية صافية لا تقل عن 4.5 × 5 أمتار.';
  assert.deepEqual(same([brief]), [[]]);
  assert.equal(unread(brief).length, 3, 'the lobby, the court and «كل غرفة» are each said');
});

console.log(`${passed} passed, 0 failed`);
