// Audit G-02 (plan item B2): one building word list and one reading of the type, on the
// server and on both pages. acs_programs.json holds the programs and building_words;
// tools/build_building_words.py writes public/app/generated/building-words.mjs from it;
// core/building-type.mjs reads a brief as acs_programs.read_type does; the visitor page's
// OTHER_BUILDING is the server's own word list, whole words. The signed-in page's type
// chips (ui/building-type.mjs) say the way each type takes and the trial before the owner
// writes, and a brief whose words do not settle the type is asked about.
// Offline: imports the modules as the page does and asks python3 for the server's answers.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { OTHER_BUILDING, buildingPrograms, quickGenerator } from '../../public/app/generated/building-words.mjs';
import { readBuildingType, typeQuestion, quickRoute, family, typeName, treatedAs } from '../../public/app/core/building-type.mjs';
import { typeChips, SHOWN_TYPES, routeText, typeToAsk, trialNote } from '../../public/app/ui/building-type.mjs';
import { briefStarters } from '../../public/app/ui/brief-review.mjs';

let passed = 0;
const check = (name, fn) => { fn(); passed++; console.log('PASS ' + name); };
const python = (code, input) => {
  const out = spawnSync(process.env.PYTHON || 'python3', ['-c', code], {input: JSON.stringify(input), encoding: 'utf8', timeout: 60e3});
  assert.equal(out.status, 0, out.stderr);
  return JSON.parse(out.stdout);
};

const TEXTS = [
  'مسجد جامع لـ500 مصلٍ', 'قصر أفراح بقسم رجال وقسم نساء', 'استراحة بمجلسين ومسبح', 'فرع بنك مع قسم كبار العملاء',
  'معرض سيارات مع ورشة', 'قصر للعائلة على أرض 40 × 60', 'قصر الأفراح', 'قاعة مناسبات', 'منزل من دورين', 'بيت الدرج في الزاوية',
  'جامعة فيها كليات', 'مصرف مياه الأمطار في فيلا', 'مستودع تبريد للخضار', 'ورشة صيانة سيارات', 'مبنى متعدد الاستخدامات: محلات تجارية ومكاتب وشقق',
  'أبغى تصميم على أرض 20 × 30', 'مدرسة فيها 12 فصل', 'مستشفى فيه طوارئ', 'فندق فيه 40 غرفة نزلاء', 'مبنى مكاتب من 5 أدوار',
  'مطعم فيه صالة طعام ومطبخ', 'فيلا دورين', 'عمارة سكنية 3 أدوار', 'مستودع 100×60', 'مصنع فيه خط إنتاج', 'معرض مع مستودع خلفي',
  'عيادة أسنان في حي سكني', 'مسجد وقاعة مناسبات', '',
  ...typeChips.map(chip => chip.text), ...briefStarters.map(starter => starter.text),
];

check('the page reads every brief as the server reads it, and asks the same question', () => {
  const server = python('import json,sys,acs_programs as P\n'
    + 'texts=json.load(sys.stdin)\n'
    + 'print(json.dumps([[P.read_type(t),P.type_question(P.read_type(t)),P.read_type(t,"mosque")] for t in texts],ensure_ascii=False))', TEXTS);
  TEXTS.forEach((text, i) => {
    const [reading, question, chosen] = server[i];
    assert.deepEqual(readBuildingType(text), reading, text);
    assert.equal(typeQuestion(readBuildingType(text)), question, text);
    assert.deepEqual(readBuildingType(text, 'mosque'), chosen, 'an explicit choice wins: ' + text);
  });
});

check('the registry the page carries is the server registry', () => {
  const server = python('import json,sys,acs_programs as P\n'
    + 'print(json.dumps({"ids":[p["id"] for p in P.REGISTRY["programs"]],"quick":sorted(P.QUICK),'
    + '"route":{p["id"]:P.quick_route(p["id"]) for p in P.REGISTRY["programs"]},'
    + '"family":{p["id"]:P.family(p["id"]) for p in P.REGISTRY["programs"]},'
    + '"treated":{p["id"]:P.treated_as(p["id"]) for p in P.REGISTRY["programs"]}},ensure_ascii=False))', null);
  assert.deepEqual(buildingPrograms.map(p => p.id), server.ids);
  assert.deepEqual([...quickGenerator].sort(), server.quick);
  for (const id of server.ids) {
    assert.equal(quickRoute(id), server.route[id], id);
    assert.equal(family(id), server.family[id], id);
    assert.equal(treatedAs(id), server.treated[id], id);
  }
  for (const id of ['mosque', 'event_hall', 'istiraha', 'bank_branch', 'auto_showroom', 'auto_workshop', 'cold_store'])
    assert.ok(typeName(id) && /[؀-ۿ]/.test(typeName(id)), id);
});

check('the visitor page tells houses and other uses apart with the server word list, whole words', () => {
  const source = python('import json,acs_programs as P\n'
    + 'print(json.dumps(P.words_pattern(P.building_word_stems("visitor"),r"[\\p{L}\\p{N}_]"),ensure_ascii=False))', null);
  assert.equal(OTHER_BUILDING.source, source);
  assert.equal(OTHER_BUILDING.flags, 'iu');
  for (const text of ['فيلتي', 'والمسجد', 'للجامع', 'قصر الأفراح', 'قاعة مناسبات', 'فرع بنك', 'شاليه', 'محل تجاري', 'منزل صغير', 'Villa'])
    assert.ok(OTHER_BUILDING.test(text), text);
  for (const text of ['جامعة الملك سعود', 'مكتبة في الدور الأرضي', 'مستودع مع مكتب صغير', 'مستودع تبريد', 'مصرف مياه', 'عمارة سكنية'])
    assert.ok(!OTHER_BUILDING.test(text), 'the device still draws, or the word is part of another: ' + text);
});

check('each chip is a known type, its example reads as that type, and the first six show', () => {
  assert.deepEqual(typeChips.slice(0, SHOWN_TYPES).map(chip => chip.id), ['apartment', 'villa', 'warehouse', 'mosque', 'event_hall', 'istiraha']);
  assert.equal(new Set(typeChips.map(chip => chip.id)).size, typeChips.length);
  for (const chip of typeChips) {
    assert.ok(typeName(chip.id), chip.id);
    const reading = readBuildingType(chip.text);
    assert.equal(reading.type, chip.id, chip.text);
    assert.ok(reading.confident, chip.text);
    assert.equal(typeToAsk(chip.text, null), null, 'an example is never asked about: ' + chip.id);
  }
});

check('each chip says the way its type takes', () => {
  assert.equal(routeText('mosque', true), '«مسجد» يصمّمه «صمّم بالذكاء الاصطناعي» أدناه؛ التوليد السريع للسكني والمستودعات فقط.');
  assert.equal(routeText('mosque', false), '«مسجد» يحتاج المصمم بالذكاء الاصطناعي، وهو غير متاح لحسابك الآن؛ التوليد السريع للسكني والمستودعات فقط.');
  assert.equal(routeText('villa', true), '«فيلا»: يصمّمه «صمّم بالذكاء الاصطناعي» أدناه، أو التوليد السريع في «متقدم».');
  assert.equal(routeText('cold_store', false), '«' + typeName('cold_store') + '» يرسمه التوليد السريع.');
});

check('a brief whose words do not settle the type is asked about, never read as a house', () => {
  const tie = typeToAsk('مبنى متعدد الاستخدامات: محلات تجارية ومكاتب وشقق', null);
  assert.equal(typeQuestion(tie), 'هل تقصد «متعدد الاستخدامات» أم «عمارة سكنية»؟');
  const low = typeToAsk('أبغى تصميم على أرض 20 × 30 م بواجهة شمالية', null);
  assert.equal(typeQuestion(low), 'لم نعرف نوع المبنى من وصفك. هل تقصد «سكني» أم نوعًا آخر؟');
  assert.equal(typeToAsk('مبنى متعدد الاستخدامات: محلات تجارية ومكاتب وشقق', 'mixed_use'), null, 'a chosen type is not asked');
  assert.equal(typeToAsk('أبغى تصميم', null), null, 'too short to ask about yet');
  assert.equal(typeToAsk('مسجد جامع لـ500 مصلٍ على أرض 30 × 40', null), null, 'a clear brief is not asked');
  // An example as written is asked about only before the quick generator, which is sent the type.
  const showroom = briefStarters.find(starter => starter.id === 'showroom').text;
  assert.equal(typeToAsk(showroom, null), null, 'the designer reads the example\'s words');
  assert.equal(typeQuestion(typeToAsk(showroom, null, true)), 'هل تقصد «' + typeName('retail') + '» أم «مستودع»؟');
  for (const starter of briefStarters.filter(starter => starter.id !== 'showroom'))
    assert.equal(typeToAsk(starter.text, null, true), null, 'every other example reads clearly: ' + starter.id);
  // The form's «نوع المشروع:» line is the form's, not the owner's words.
  assert.notEqual(typeToAsk('أبغى تصميم على أرض 20 × 30 م بواجهة شمالية\n\nنوع المشروع: سكني / عمارة / فيلا', null), null);
});

check('the trial is said above the brief before the owner writes', () => {
  const textTrial=trialNote({designer_daily_limit:2,designer_text_provider:'openai'});
  assert.match(textTrial,/يستغرق عادةً من 3 إلى 11 دقيقة، ويستمر إذا غادرت الصفحة\. يمكنك متابعة تقدّمه/);
  assert.doesNotMatch(textTrial,/37 دقيقة/);
  assert.equal(trialNote({designer_daily_limit: 2}), 'مجاني في الفترة التجريبية: تصميمان كاملان لكل حساب. بعد انتهاء الفترة التجريبية يصبح كل تصميم مدفوعًا بسعر نعلنه قبلها. يستغرق عادةً من 20 إلى 37 دقيقة ويستمر إن غادرت الصفحة: إن بقي التبويب مفتوحًا صار عنوانه «✓ اكتملت المهمة» عند الانتهاء، وإلا تجد التصميم في مشروعك عند عودتك.');
  assert.equal(trialNote({designer_unlimited: true}), 'مجاني في الفترة التجريبية. يستغرق عادةً من 20 إلى 37 دقيقة ويستمر إن غادرت الصفحة: إن بقي التبويب مفتوحًا صار عنوانه «✓ اكتملت المهمة» عند الانتهاء، وإلا تجد التصميم في مشروعك عند عودتك.');
  assert.match(trialNote({designer_daily_limit: 3, designer_limit_scope: 'day'}), /^مجاني في الفترة التجريبية: 3 تصاميم كاملة لكل حساب يوميًا\./);
});

check('the generated module is what its script writes', () => {
  const out = spawnSync(process.env.PYTHON || 'python3', ['tools/build_building_words.py', '--check'], {encoding: 'utf8', timeout: 60e3});
  assert.equal(out.status, 0, out.stdout + out.stderr);
});

console.log(`BUILDING WORDS: ${passed} passed`);
