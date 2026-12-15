// Readiness FB-01 (issues D1-14, D1-15): clinics and hospitals are closed during the trial
// on every path. The signed-in page offers no healthcare chip, starter or answer, and the
// visitor page reads a closed request as the server does (acs_type_scopes.closed_request)
// and says so in the owner's own words, without inviting him to sign up for it.
// «فيلا فيها عيادة منزلية» and «مدرسة فيها عيادة مدرسية» are a villa and a school.
// Offline: imports the modules as the page does and asks python3 for the server's answers.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { trialClosed, buildingPrograms } from '../../public/app/generated/building-words.mjs';
import { readBuildingType, trialClosedType, closedRequest, closedWords, closedMessage, closedAnswer, typeName } from '../../public/app/core/building-type.mjs';
import { typeChips } from '../../public/app/ui/building-type.mjs';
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

check('the page source holds no healthcare chip or starter', () => {
  for (const file of ['../../public/app/ui/building-type.mjs', '../../public/app/ui/brief-review.mjs']) {
    const source = readFileSync(new URL(file, import.meta.url), 'utf8');
    assert.ok(!/id\s*:\s*'(clinic|hospital)'/.test(source), file);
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
  assert.equal(closedAnswer('clinic'), '«' + typeName('clinic') + '» غير متاح في الفترة التجريبية بعد.');
});

check('the visitor page refuses a closed type before it invites a sign-up', () => {
  const source = readFileSync(new URL('../../public/app/ui/guest-workspace.js', import.meta.url), 'utf8');
  const refuse = source.indexOf('closedRequest(brief)'), invite = source.indexOf('designerInvite(brief)); return; }');
  assert.ok(refuse > 0 && invite > refuse, 'closedRequest comes before the designer invite');
});

console.log(passed + ' passed');
