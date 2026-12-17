// Readiness FB-01 (issues D1-14, D1-15): clinics and hospitals are closed during the trial
// on every path. The signed-in page offers no healthcare chip, starter or answer, and the
// visitor page reads a closed request as the server does (acs_type_scopes.closed_request)
// and says so in the owner's own words, without inviting him to sign up for it.
// «فيلا فيها عيادة منزلية» and «مدرسة فيها عيادة مدرسية» are a villa and a school.
// Offline: imports the modules as the page does and asks python3 for the server's answers.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { trialClosed, buildingPrograms } from '../../public/app/generated/building-words.mjs';
import { readBuildingType, trialClosedType, closedRequest, closedWords, closedMessage, closedAnswer, closedQuestion, typeName } from '../../public/app/core/building-type.mjs';
import { typeChips, typeToAsk } from '../../public/app/ui/building-type.mjs';
import { briefStarters } from '../../public/app/ui/brief-review.mjs';

let passed = 0;
const check = (name, fn) => { fn(); passed++; console.log('PASS ' + name); };
const python = (code, input) => {
  const out = spawnSync(process.env.PYTHON || 'python3', ['-c', code], {input: JSON.stringify(input), encoding: 'utf8', timeout: 60e3});
  assert.equal(out.status, 0, out.stderr);
  return JSON.parse(out.stdout);
};
const HEALTH = /عياد|مستشف|مستوصف|طبي|صحي|clinic|hospital/i;

const CLOSED = [
  'أبغى عيادة أسنان صغيرة في حي النرجس',
  'نبي مستشفى خاص من ثلاثة أدوار فيه طوارئ',
  'مجمع عيادات من دورين على أرض 25 × 30 م، فيه استقبال وانتظار وست غرف كشف.',
  'أرض 30 × 40 م في الرياض. أبغى فيها عيادة جلدية بثلاث غرف كشف وصيدلية صغيرة وانتظار للنساء وآخر للرجال ومواقف للمراجعين',
  'أرض 30 × 40 م في حي هادئ قريب من الطريق الدائري الشمالي ونبي عليها عيادة أسنان من دورين فيها ست غرف كشف وصيدلية وانتظار',
];
const OPEN = [
  'فيلا فيها عيادة منزلية', 'مدرسة فيها عيادة مدرسية', 'مدرسة ابتدائية فيها عيادة المدرسة وملعب',
  'أبغى فيلا من دورين على أرض 20 × 30 م، فيها مجلس رجال وصالة وأربع غرف نوم.', 'مستودع 100×60', '',
];
// Review B1: a clinic or a hospital in words the type reader does not weigh (written for
// this test the way an owner types them), with the type each resolves to.
const VOCABULARY = [
  ['أبغى مستوصف من دورين فيه استقبال وصيدلية وست غرف كشف.', 'clinic'],
  ['مستشفي صغير من دورين فيه طوارئ', 'hospital'],
  ['عياده اسنان صغيره فيها استقبال وانتظار', 'clinic'],
  ['أبغى عيادتين أسنان صغيرتين', 'clinic'],
  ['مركز صحي أولي من دور واحد فيه استقبال وغرف كشف وصيدلية', 'clinic'],
  ['مركز رعاية صحية أولية', 'clinic'],
  ['مركز غسيل كلى', 'clinic'],
  ['مركز أشعة ومختبر', 'clinic'],
  ['Medical center with 6 consultation rooms', 'clinic'],
  ['Polyclinic of two floors with a pharmacy', 'clinic'],
  ['نبغى مركز طبي من ثلاثة أدوار في حي الملقا', 'clinic'],
  ['مستشفى', 'hospital'],
];
// Review S2: a hospital named as a place is not a hospital request; and the words that
// were right before stay right (the review's «checked and found correct» list).
const PLACES = [
  'سكن للأطباء من ثلاثة أدوار قرب المستشفى', 'مبنى سكن ممرضات من أربعة أدوار تابع لمستشفى',
  'سكن عمال من دورين بجوار المستشفى', 'عمارة صغيرة جنب المستشفى', 'سكن طلاب مقابل مستشفى الجامعة',
  'سكن موظفين تابع لـمستشفى الحرس', 'مدرسة ابتدائية فيها مركز صحي وملعب', 'فندق من ستة أدوار فيه عيادة صغيرة',
  'عمارة سكنية من أربعة أدوار، في الأرضي عيادات', 'مبنى تجاري فيه محلات وعيادات',
  'مستودع أدوية ومستلزمات طبية', 'صيدلية كبيرة', 'دار رعاية مسنين', 'فيلا فيها مستوصف منزلي صغير',
];
// FB-38: «مول» is now read as a shop building, so a mall with a medical centre among its shops
// is a tie like the hotel with a clinic: asked, with the clinic said to be not open yet.
const TIES = ['أبغى فيلا وعيادة على أرض 20 × 30 م', 'فندق من ستة أدوار فيه عيادة صغيرة', 'مجمع عيادات منزلية',
  'مول تجاري من ثلاثة أدوار فيه مركز طبي ضمن المحلات وسوبر ماركت ومطاعم.'];
// FB-01 re-review: spellings and names the closure missed (folded ى/ي, ة/ه, أ/إ/آ; typos;
// English names; what owns a building is not its type), written for this test with their type,
// and the reviewer's false refusals, which read as no closed type.
const MISSED = [
  ['عيادت أسنان من دور واحد', 'clinic'], ['أبغى مستشفا خاص من دورين', 'hospital'], ['نبي مسشفى صغير', 'hospital'],
  ['مستشفة أهلية من ثلاثة أدوار', 'hospital'], ['ابي مستشفئ عام', 'hospital'], ['مستوسف من دورين فيه صيدلية', 'clinic'],
  ['مجمع طبى فيه عيادات', 'clinic'], ['مركز صحى من دور واحد', 'clinic'], ['A Hospitl of 40 beds', 'hospital'],
  ['a health center with four exam rooms', 'clinic'], ['Healthcare Center of two floors', 'clinic'],
  ['مركز طب أسنان من دورين', 'clinic'], ['مركز أسنان صغير', 'clinic'], ['أبغى مبنى طبي فيه غرف كشف وأشعة', 'clinic'],
  ['مستوصف تابع لوزارة الصحة', 'clinic'], ['مستشفى تابع للجامعة', 'hospital'], ['مبنى للعيادات الخارجية من دورين', 'clinic'],
];
const NOT_ASKED_FOR = [
  'سكن عمال من ثلاثة أدوار قرب المستشفى.', 'مبنى سكن ممرضات من أربعة أدوار تابع لمستشفى.', 'دار ضيافة قرب مستشفى الولادة.',
  'مكاتب إدارية تابعة لمستشفى خاص.', 'مركز صحي رياضي فيه صالة حديد ومسبح وغرف تبديل.',
  'مبنى إسكان الموظفين التابع للمستشفى.', 'سكن الأطباء المجاور للمستشفى من ثلاثة أدوار.', 'سكن عزاب أمام المستشفى.',
  'مطبخ مركزي يورّد الوجبات للمستشفيات.', 'مغسلة ملابس صناعية تخدم المستشفيات والفنادق.', 'نادي رياضي ومركز لياقة صحي للسيدات.',
  'مسجد بجانب المستشفى العام.', 'مطعم وكوفي بجوار المستشفى.', 'فيلا قريبة من مستشفى الحبيب.', 'مبنى سكني خلف المستشفى.',
  'شقق مفروشة عند المستشفى.', 'فيلا على شارع المستشفى في حي الملز.', 'أبغى عمارة في حي المستشفى من ثلاثة أدوار.',
  'فيلا في حي الملقا، أقرب مستشفى على بعد 2 كم.',
];

check('the closed types are the server\'s, and each is a known program', () => {
  const server = python('import json,acs_type_scopes as TS\nprint(json.dumps(sorted(TS.closed_types())))', null);
  assert.deepEqual([...trialClosed.types].sort(), server);
  assert.deepEqual(server, ['clinic', 'hospital']);
  for (const id of trialClosed.types) {
    assert.ok(buildingPrograms.some(p => p.id === id), id);
    assert.ok(trialClosedType(id) && trialClosedType(id.toUpperCase()), id);
  }
  for (const id of ['villa', 'school', 'apartment', 'warehouse', null, '']) assert.equal(trialClosedType(id), false, String(id));
});

check('the signed-in chip list offers no healthcare type', () => {
  assert.ok(typeChips.length > 0);
  for (const chip of typeChips) {
    assert.equal(trialClosedType(chip.id), false, chip.id);
    assert.ok(!HEALTH.test(chip.text), chip.id + ': ' + chip.text);
    const reading = readBuildingType(chip.text);
    assert.ok(!trialClosedType(reading.type) && !trialClosedType(reading.runner_up), chip.id);
    assert.equal(closedRequest(chip.text), null, chip.id);
  }
});

check('no example starter is a healthcare building', () => {
  for (const starter of briefStarters) {
    assert.ok(!HEALTH.test(starter.label + ' ' + starter.text), starter.id);
    assert.equal(closedRequest(starter.text), null, starter.id);
  }
});

check('a closed request is read as the server reads it, and a home or school clinic is not', () => {
  const texts = [...CLOSED, ...OPEN];
  const server = python('import json,sys,acs_type_scopes as TS\n'
    + 'texts=json.load(sys.stdin)\n'
    + 'print(json.dumps([[TS.closed_request(t),TS.closed_request(t,"villa"),TS.closed_request(t,"clinic")] for t in texts],ensure_ascii=False))', texts);
  texts.forEach((text, i) => {
    const [found, villa, clinic] = server[i];
    assert.equal(closedRequest(text), found ? found.type : null, text);
    assert.equal(closedRequest(text, 'villa'), villa ? villa.type : null, 'an open type chosen wins: ' + text);
    assert.equal(closedRequest(text, 'clinic'), clinic ? clinic.type : null, 'a closed type chosen is closed: ' + text);
    if (found) assert.equal(closedWords(text, found.type), found.words, text);
  });
  assert.deepEqual(CLOSED.map(t => closedRequest(t)), ['clinic', 'hospital', 'clinic', 'clinic', 'clinic']);
  for (const text of OPEN) assert.equal(closedRequest(text), null, text);
});

check('the closed vocabulary is read as the server reads it, and a hospital named as a place is not', () => {
  const texts = [...VOCABULARY.map(([t]) => t), ...PLACES];
  const server = python('import json,sys,acs_type_scopes as TS\n'
    + 'texts=json.load(sys.stdin)\n'
    + 'print(json.dumps([[TS.closed_request(t),TS.closed_request(t,"apartment")] for t in texts],ensure_ascii=False))', texts);
  texts.forEach((text, i) => {
    const [found, apartment] = server[i];
    assert.equal(closedRequest(text), found ? found.type : null, text);
    assert.equal(apartment, null, 'an open type chosen wins: ' + text);
    assert.equal(closedRequest(text, 'apartment'), null, text);
    if (found) assert.equal(closedWords(text, found.type), found.words, text);
  });
  assert.deepEqual(VOCABULARY.map(([t]) => closedRequest(t)), VOCABULARY.map(([, id]) => id));
  for (const text of PLACES) assert.equal(closedRequest(text), null, text);
  assert.equal(closedWords('مستشفى', 'hospital'), '', 'the type word alone is not said twice');
  assert.ok(closedMessage('مستشفى', 'hospital').startsWith('طلبت تصميم مستشفى، وهذا النوع'));
});

check('a tie with an open type asks about the open one and says the closed one, as the server does', () => {
  const server = python('import json,sys,acs_programs as P,acs_type_scopes as TS\n'
    + 'texts=json.load(sys.stdin)\n'
    + 'print(json.dumps([[P.read_type(P.owner_words(t)),TS.closed_tie(t)] for t in texts],ensure_ascii=False))', TIES);
  TIES.forEach((text, i) => {
    const [reading, question] = server[i];
    assert.deepEqual(readBuildingType(text), reading, text);
    assert.equal(closedQuestion(reading), question, text);
    assert.match(question, /^هل تقصد «[^»]+» أم نوعًا آخر؟ نوع «عيادة» غير متاح في الفترة التجريبية بعد\.$/, question);
    assert.ok(!question.includes('أم «عيادة»'), 'the closed type is not offered: ' + question);
  });
});

check('the visitor is told in his own words that the type is not open yet', () => {
  for (const text of CLOSED) {
    const id = closedRequest(text), words = closedWords(text, id), message = closedMessage(text, id);
    assert.ok(words.length > 0 && words.length <= trialClosed.words_max + 2, words);
    assert.ok(message.startsWith('طلبت تصميم ' + typeName(id) + ' («' + words + '»)'), message);
    assert.ok(message.includes('غير متاح في الفترة التجريبية بعد'), message);
    assert.ok(!/%s|[A-Za-z]{3,}/.test(message), message);
  }
  assert.equal(closedWords('أبغى عيادة أسنان صغيرة في حي النرجس', 'clinic'), 'أبغى عيادة أسنان صغيرة في حي النرجس');
  assert.ok(closedWords(CLOSED[3], 'clinic').endsWith('…'), 'a long clause is cut at a word');
  assert.ok(closedWords(CLOSED[4], 'clinic').startsWith('…') && closedWords(CLOSED[4], 'clinic').includes('عيادة'), 'a far word keeps its own clause');
  assert.equal(closedAnswer('clinic'), 'نوع «' + typeName('clinic') + '» غير متاح في الفترة التجريبية بعد.');
  for (const text of CLOSED) assert.ok(closedMessage(text, closedRequest(text)).endsWith('وإن كنت تقصد نوعًا آخر فاذكر نوع المبنى في وصفك.'));
});

// The visitor page says the closure before it would invite a sign-up, and draws nothing:
// driven in Chromium by test_guest_workspace.cjs (FB-01), not read from the page's source.

check('the re-review\'s words are read as the server reads them, folded, and a place or a client is no request', () => {
  const texts = [...MISSED.map(([t]) => t), ...NOT_ASKED_FOR];
  const server = python('import json,sys,acs_programs as P,acs_type_scopes as TS\n'
    + 'texts=json.load(sys.stdin)\n'
    + 'print(json.dumps([[TS.closed_request(t),TS.tie_reading(t)] for t in texts],ensure_ascii=False))', texts);
  texts.forEach((text, i) => {
    const [found] = server[i];
    assert.equal(closedRequest(text), found ? found.type : null, text);
    if (found) assert.equal(closedWords(text, found.type), found.words, text);
  });
  assert.deepEqual(MISSED.map(([t]) => closedRequest(t)), MISSED.map(([, id]) => id));
  for (const text of NOT_ASKED_FOR) assert.equal(closedRequest(text), null, text);
  assert.equal(closedWords('أبغى مجمع طبى من ثلاثة أدوار، فيه صيدلية', 'clinic'), 'أبغى مجمع طبى من ثلاثة أدوار', 'quoted as written');
});

check('the page asks about the text the closure reads: a hospital named as a place asks nothing', () => {
  const places = NOT_ASKED_FOR.slice(11);
  const server = python('import json,sys,acs_type_scopes as TS\n'
    + 'texts=json.load(sys.stdin)\n'
    + 'print(json.dumps([[TS.tie_reading(t),TS.closed_tie(t)] for t in texts],ensure_ascii=False))', places);
  places.forEach((text, i) => {
    const [reading, question] = server[i];
    assert.equal(question, '', text);
    assert.equal(typeToAsk(text, null), reading.confident ? null : reading, text);
    assert.equal(typeToAsk(text, null), null, 'not asked: ' + text);
  });
  assert.ok(typeToAsk('أبغى فيلا وعيادة على أرض 20 × 30 م', null), 'a real tie is still asked');
});

console.log(passed + ' passed');
