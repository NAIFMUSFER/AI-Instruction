// Everything a visitor writes is shown to him (outside check of 29 Dec 2026, faults 1, 2, 4, 10, 11 and 12):
// each piece under a heading in his words, or in «لم نفهم هذا»; the land is asked for first and the fence last;
// two things that cannot both hold are asked about once; a visitor who has not decided is given starts to press.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { decide, reviewBrief, splitDecisions } from '../../public/app/core/brief-decisions.mjs';
import { apartmentFromBrief } from '../../public/app/core/local-apartment.mjs';
import { nearest, norm, saidParts } from '../../public/app/core/said-parts.mjs';

let passed = 0;
const check = (name, run) => { run(); passed++; console.log('PASS ' + name); };
const ids = text => reviewBrief(text).questions.map(q => q.id);
const shown = text => reviewBrief(text).facts;
const question = (text, id) => reviewBrief(text).questions.find(q => q.id === id);

// The thirty descriptions of that check, each with the details the page has to show or ask about.
const F=/دور|أدوار|ادوار|الأدوار/,A=/ملحق/,L=/أرض|الأرض/,B=/نوم/,M=/مجلس/,S=/صالة/;
const THIRTY=[
['فيلا دورين وملحق',{floors:F,annex:A}],
['فيلا أرضي وأول وملحق',{floors:/دور|أرضي/,annex:A}],
['فيلا دورين وملحق علوي على أرض 20 في 25',{floors:F,annex:A,land:L}],
['عمارة 3 أدوار وملحق',{floors:F,annex:A}],
['أبي فيلا دورين على أرض ٤٠٠ متر',{floors:F,land:L}],
['فيلا على أرض 400م2 خمس غرف نوم',{land:L,beds:B}],
['أرض 15 في 25 أبغى عليها دوبلكس',{land:L,kind:/دوبلكس/}],
['دور أرضي 3 غرف نوم وصالة ومجلس رجال',{floors:/أرضي|دور/,beds:B,sala:S,majlis:M}],
['فيلا دورين مع قبو',{floors:F,basement:/قبو/}],
['فيلا دورين درج داخلي وشقتين في الدور الثاني',{floors:F,flats:/شق/}],
['فيلا درج صالة',{stair:/درج/}],
['فيلا مودرن دورين فيها مسبح وحديقة',{floors:F,pool:/مسبح/,garden:/حديقة/}],
['فيلا دورين، بدون مسبح',{floors:F,nopool:/مسبح/}],
['بيت شعبي دور واحد 4 غرف وحوش',{floors:F,rooms:/غرف/,yard:/حوش/}],
['استراحة على أرض 1000 متر فيها مجلسين ومسبح وملعب',{land:L,majlis:M,pool:/مسبح/,pitch:/ملعب/}],
['شاليه دور أرضي على أرض 20×25',{land:L,floors:/أرضي|دور/}],
['عمارة سكنية تجارية 4 أدوار تحتها محلات',{floors:F,shops:/محل/}],
['شقتين فوق بعض ومحلات تحت',{flats:/شق/,shops:/محل/}],
['عمارة 4 أدوار كل دور شقتين والشقة 3 غرف نوم',{floors:F,flats:/شق/,beds:B}],
['مستودع 40 في 60 مع مكتب',{size:/40|60/,office:/مكتب/}],
['مستودع عرضه 40 متر وطوله 60 متر مع مكتب وأربعة أرصفة تحميل',{size:/40|60/,office:/مكتب/,docks:/رصف|أرصفة/}],
['مدرسة ابتدائية 12 فصل دورين',{classes:/فصل/,floors:F}],
['مسجد يسع 300 مصلي مع سكن إمام',{people:/300|مصل/,home:/سكن/}],
['فيلا واجهتها شمالية شارع 15',{street:/شمال|شارع/}],
['فيلا على شارعين زاوية أرض 20 في 30',{corner:/زاوية|شارعين/,land:L}],
['فيلا دورين المصعد ضروري والوالدة غرفتها تحت',{floors:F,lift:/مصعد/,mother:/والدة|الوالدة/}],
['فيلا فيها غرفة خادمة وغرفة سائق بمدخل خارجي',{maid:/خادمة|عاملة/,driver:/سائق/}],
['أبي ٥ غرف نوم ومقلط وصالتين',{beds:B,maqlat:/مقلط/,sala:/صالت|صالة/}],
['فيلا مساحة البناء 350 متر دورين',{built:/350/,floors:F}],
['فيلا بالرياض دورين بميزانية مليون ونص',{city:/الرياض/,floors:F,budget:/مليون|ميزاني/}]];

check('thirty Saudi descriptions: every detail is shown or asked about', () => {
  for (const [text, wanted] of THIRTY) {
    const r = reviewBrief(text);
    // the whole sentence said back is not understanding it, and the fence question names the land by the way
    const shown = [...r.facts.filter(f => f.replace(/[«»]/g, '').trim() !== text), ...r.questions.filter(q => q.id !== 'boundary').map(q => q.label)];
    for (const [detail, re] of Object.entries(wanted)) assert.ok(shown.some(s => re.test(s)), text + ' lost ' + detail + ': ' + shown.join(' | '));
    assert.deepEqual(r.unread, [], text);
  }
});

const LONG = `السلام عليكم، نبي فيلا دورين وملحق علوي على أرض ٤٥٠ متر، الشارع شمالي عرضه ١٥ متر.
الوالدة على كرسي متحرك وتبي غرفتها بالدور الأرضي مع حمام خاص، عندنا خمسة أولاد.
الدور الأرضي: مجلس رجال ٥×٧، مقلط، مجلس نساء، ومدخل الضيوف مفصول عن مدخل العائلة.
الدور الأول: أربع غرف نوم وصالة، وغرفة غسيل.
بدون مسبح وبدون قبو. موقفين تحت مظلة، حوش صغير للأولاد، وغرفة سائق لها باب من الشارع.
الطابع نجدي، والميزانية مليون ونص`;
// Words that ask for nothing by themselves; every other word he wrote has to be somewhere on the page.
const EMPTY = new Set(['السلام', 'عليكم', 'نبي', 'ابي', 'ابغي', 'فيها', 'عليها', 'علي', 'مع', 'في', 'و', 'لها', 'من', 'الدور', 'تبي', 'عندنا', 'وما', 'وش'].map(norm));
const words = s => norm(s).split(/[^\p{L}\p{N}]+/u).filter(Boolean);
function nowhere(text) {
  const { parts, unread } = saidParts(text);
  const shown = new Set([...parts.flatMap(p => [p.quote, p.where, p.label]), ...unread].flatMap(words));
  return words(text).filter(w => !EMPTY.has(w) && !EMPTY.has(w.replace(/^و/u, '')) && !shown.has(w) && !shown.has(w.replace(/^[وفب]/u, '')));
}

check('no word of a description is dropped without a word', () => {
  for (const [text] of THIRTY) assert.deepEqual(nowhere(text), [], text);
  assert.deepEqual(nowhere(LONG), []);
  for (const text of ['فيلا فيها زحليقة بين الدورين', 'عمارة مع غرفة طرطشة', 'شسيبشسي', 'أبي فيلا، وأهم شي ركن القهوة'])
    assert.deepEqual(nowhere(text), [], text);
});

check('a long family description is an ordered list with every condition, and nothing said is asked again', () => {
  const r = reviewBrief(LONG), facts = r.facts, at = re => { const i = facts.findIndex(f => re.test(f)); assert.ok(i >= 0, re + ' in ' + facts.join(' | ')); return i; };
  assert.ok(at(/^نوع المبنى · فيلا/) < at(/٤٥٠ متر/));
  assert.ok(at(/٤٥٠ متر/) < at(/شمالي/) && at(/شمالي/) < at(/كرسي متحرك/) && at(/كرسي متحرك/) < at(/^الأدوار · دورين/));
  assert.ok(at(/^الأدوار · دورين/) < at(/أربع غرف نوم/) && at(/أربع غرف نوم/) < at(/^الطابع · /));
  for (const re of [/^الملحق · ملحق علوي/, /^القبو · بدون قبو/, /^المسبح · بدون مسبح/, /مقلط/, /غسيل/, /غرفة سائق/, /موقفين تحت مظلة/, /مفصول عن مدخل العائلة/, /مليون ونص/, /خمسة أولاد/]) at(re);
  assert.match(facts[at(/أربع غرف نوم/)], /\(الدور الأول\)/);
  assert.deepEqual(r.unread, []);
  for (const id of ['dimensionScope', 'streetSide', 'villaLevels', 'villaBedrooms', 'annexPlace', 'majlis', 'clash']) assert.ok(!ids(LONG).includes(id), id);
});

check('what the page does not understand is named in his words', () => {
  assert.deepEqual(reviewBrief('شسيبشسي').unread, ['شسيبشسي']);
  assert.deepEqual(reviewBrief('شسيبشسي').facts, []);
  assert.deepEqual(reviewBrief('فيلا دورين، وأبي زحليقة كبيرة').unread, ['زحليقة كبيرة']);
});

check('refusals, scopes, places and answers after a colon stay with their part', () => {
  const line = (text, re) => assert.ok(reviewBrief(text).facts.some(f => re.test(f)), text + ': ' + reviewBrief(text).facts.join(' | '));
  line('فيلا فيها:\n- قبو: لا\n- مصعد: نعم', /^القبو · قبو: لا/);
  line('عمارة ٤ أدوار، كل دور شقتين والشقة ٣ غرف نوم', /^الشقق \(كل دور\) · شقتين/);
  line('عمارة ٤ أدوار، كل دور شقتين والشقة ٣ غرف نوم', /^غرف النوم \(الشقة\) · ٣ غرف نوم/);
  line('مصنع أثاث، معرض على الشارع مساحته ٢٠٠ متر', /^المحلات · معرض على الشارع مساحته ٢٠٠ متر/);
  line('مطعم على أرض 20×30 زاوية', /^موقع الأرض · زاوية/);
  line('فيلا بدون مسبح وملعب', /بدون مسبح وملعب/);
  line('فيلا ٣ نوم', /^غرف النوم · ٣ نوم/);
  assert.equal(saidParts('فيلا لا تقل عن ٤ غرف نوم').parts.some(p => p.negated), false);
});

check('the questions: land, street, storeys, bedrooms, annex, majlis, and the fence last', () => {
  assert.deepEqual(ids('فيلا وملحق'), ['dimensionScope', 'streetSide', 'villaBedrooms', 'annexPlace', 'majlis', 'boundary']);
  assert.deepEqual(ids('فيلا'), ['dimensionScope', 'streetSide', 'villaLevels', 'villaBedrooms', 'majlis', 'boundary']);
  assert.deepEqual(ids('عمارة 3 أدوار كل دور شقتين'), ['dimensionScope', 'streetSide', 'boundary']);
  assert.equal(question('فيلا', 'dimensionScope').label, 'كم مقاس الأرض؟');
  assert.ok(reviewBrief('فيلا وملحق').questions.every(q => !q.required));
  // said already, in the text or in the page's boxes: not asked
  for (const text of ['فيلا على أرض ٤٠٠ متر', 'فيلا على أرض ٢٠ × ٢٥ م', 'فيلا مساحة الأرض ٥٠٠ م²', 'شقة ١٢٠ متر'])
    assert.ok(!ids(text).includes('dimensionScope'), text);
  assert.ok(!reviewBrief('فيلا', { landKnown: true }).questions.some(q => q.id === 'dimensionScope'));
  for (const text of ['فيلا الشارع شرق', 'فيلا واجهتها شمالية', 'فيلا على شارعين']) assert.ok(!ids(text).includes('streetSide'), text);
  for (const text of ['فيلا وملحق علوي', 'فيلا وملحق خارجي', 'فيلا بدون ملحق', 'فيلا وملحق في السطح']) assert.ok(!ids(text).includes('annexPlace'), text);
  for (const text of ['فيلا بدون مجلس', 'فيلا مع ديوانية']) assert.ok(!ids(text).includes('majlis'), text);
  assert.deepEqual(ids('مطبخ وصالة'), []);
  // a question that an answer brings stands right after it: going on never steps over it
  const street = decide(decide('فيلا دورين', 'dimensionScope', '20 × 25'), 'streetSide', 'الشارع شمالي');
  assert.equal(ids(street).indexOf('frontage'), ids(street).indexOf('streetSide') + 1);
});

check('a wall on some sides only brings no further questions; a whole wall groups its own apart', () => {
  const with_ = (text, i) => decide(text, 'boundary', question(text, 'boundary').options[i][1]);
  assert.deepEqual(ids(with_('فيلا', 2)), ids('فيلا'));
  const whole = reviewBrief(with_('فيلا', 0)).questions;
  assert.deepEqual(whole.filter(q => q.group).map(q => q.id), ['height', 'people', 'cars']);
  assert.deepEqual(whole.filter(q => !q.group).map(q => q.id), ids('فيلا'));
});

check('the land as an answer: sides or an area, his words untouched, and stale once he writes another', () => {
  const sides = decide('فيلا دورين', 'dimensionScope', '٢٠ في ٢٥'), area = decide('فيلا دورين', 'dimensionScope', '٤٠٠ متر');
  assert.equal(sides, 'فيلا دورين\nنطاق القياس: الأرض 20 × 25 م.');
  assert.equal(area, 'فيلا دورين\nنطاق القياس: الأرض 400 م².');
  assert.equal(splitDecisions(sides).original, 'فيلا دورين');
  assert.deepEqual(reviewBrief(sides).dimensions, ['مساحة الأرض · 20 × 25 م = 500 م²']);
  assert.match(reviewBrief(area).dimensions[0], /400 م²، أبعادها غير مكتملة/);
  const later = (text, words) => reviewBrief(text.replace('دورين', 'دورين على أرض ' + words)).stale?.id;
  assert.equal(later(sides, '500 متر'), undefined);
  assert.equal(later(sides, '20 في 25 متر'), undefined);
  for (const other of ['600 متر', '30 في 40 متر']) { assert.equal(later(sides, other), 'dimensionScope', other); assert.equal(later(area, other), 'dimensionScope', other); }
  assert.equal(reviewBrief(decide('عمارة', 'dimensionScope', '20 × 25').replace('عمارة', 'عمارة على أرض 20 في 25 متر')).stale, null);
  for (const bad of ['كبيرة', '2 في 3', '9', '20 في 25 في 30']) assert.throws(() => decide('فيلا', 'dimensionScope', bad), /٢٠ × ٢٥/, bad);
  // the answered street is the one whose side is asked for
  assert.ok(ids(decide(sides, 'streetSide', 'الشارع شمالي')).includes('frontage'));
});

check('what he refuses is shown as refused, in his words, and nothing is asked about it', () => {
  const only = (text, row) => assert.deepEqual(shown(text).filter(f => f.startsWith(row.split(' · ')[0] + ' · ') || !f.includes(' · ')), [row], text);
  for (const [text, row] of [
    ['أبي بيت دورين ما يكون فيه مصعد و٤ غرف نوم', 'المصعد · ما يكون فيه مصعد'], ['فيلا دورين ما يكون فيها مسبح والحوش كبير', 'المسبح · ما يكون فيها مسبح'],
    ['فيلا دورين مابغا فيها قبو', 'القبو · مابغا فيها قبو'], ['فيلا دورين مابغا ملحق', 'الملحق · مابغا ملحق'], ['فيلا ما أبي يكون فيها مسبح', 'المسبح · ما أبي يكون فيها مسبح'],
    ['فيلا دورين ماله داعي المصعد', 'المصعد · ماله داعي المصعد'], ['فيلا دورين لا تسوون مسبح', 'المسبح · لا تسوون مسبح'], ['فيلا مستحيل يكون فيها مسبح', 'المسبح · مستحيل يكون فيها مسبح'],
    ['فيلا خالية من المسبح', 'المسبح · خالية من المسبح'], ['فيلا ممنوع القبو', 'القبو · ممنوع القبو'], ['فيلا لا يوجد فيها قبو', 'القبو · لا يوجد فيها قبو'],
    ['فيلا دورين موب لازم قبو', 'القبو · موب لازم قبو'], ['فيلا دورين من غير مصعد', 'المصعد · من غير مصعد'], ['فيلا دورين استغنينا عن المسبح', 'المسبح · استغنينا عن المسبح'],
    ['ما أحب الدرج في الصالة', 'الدرج · ما أحب الدرج في الصالة'], ['بيت دورين. مصعد؟ لا. قبو؟ لا.', 'المصعد · مصعد؟ لا'], ['فيلا دورين ولا فيها مسبح', 'المسبح · لا فيها مسبح'],
    ['بدون: مسبح، قبو، مصعد. فيلا دورين', 'المسبح، القبو، المصعد · بدون: مسبح، قبو، مصعد'], ['فيلا دورين. لا نريد:\n- قبو\n- مسبح\nالأرض ٤٠٠ متر', 'القبو، المسبح · لا نريد: قبو، مسبح'],
  ]) { only(text, row); assert.deepEqual(reviewBrief(text).unread, [], text); }
  assert.ok(!ids('فيلا دورين مابغا ملحق').includes('annexPlace'));
  const list = shown('بدون: مسبح، قبو، مصعد. فيلا دورين');
  assert.ok(!list.includes('القبو · قبو') && !list.includes('المصعد · مصعد'));
  assert.ok(shown('فيلا دورين. لا نريد:\n- قبو\n- مسبح\nالأرض ٤٠٠ متر').includes('الأرض · الأرض ٤٠٠ متر'));
  // «لا» and «ما» that rule nothing out keep their words, and stay wanted: ruled out later, they are asked about
  for (const text of ['فيلا دورين ولا بد من مصعد', 'فيلا دورين لا تنسون المصعد', 'فيلا دورين ما عندي مانع من مصعد', 'فيلا دورين ما نستغني عن المصعد', 'فيلا ما فيها إلا مصعد واحد']) {
    assert.ok(shown(text).some(f => f.startsWith('المصعد · ') && !/· (?:ال)?مصعد$/.test(f)), text);
    assert.ok(ids(text + '، بدون مصعد').includes('clash'), text);
  }
  assert.deepEqual(shown('ما شاء الله عليكم أبي فيلا دورين'), ['نوع المبنى · فيلا', 'الأدوار · دورين']);
});

check('the size he types for the land is that size, or it is asked again', () => {
  const land = v => decide('فيلا', 'dimensionScope', v).split('\n')[1];
  for (const [typed, read] of [['٦٢٥م٢', '625 م²'], ['625 m2', '625 م²'], ['1,200', '1200 م²'], ['١٬٢٠٠ متر مربع', '1200 م²'], ['20 في 25 = 500', '20 × 25 م'], ['الأرض ١٥ في ٣٠', '15 × 30 م'],
    ['٢٠ ونص في ٣٠', '20.5 × 30 م'], ['١٢٫٥ × ٢٥٫٧٥', '12.5 × 25.75 م'], ['عرضها 20 وعمقها 25', '20 × 25 م'], ['٥٠٠ متر تقريبا', '500 م²']]) assert.equal(land(typed), 'نطاق القياس: الأرض ' + read + '.', typed);
  for (const typed of ['600 متر على شارع 15', '٦٠٠ والواجهة ٢٠', 'من ٤٠٠ الى ٥٠٠', '20 في 25 = 700', '20 25']) assert.throws(() => land(typed), /مقاس الأرض وحده/, typed);
  // stated beside another name, or in words: not asked for
  for (const text of ['فيلا أرضها ٦٠٠ متر دورين', 'أبي فيلا أرضها ٦٢٥ وبناها ٣٥٠ متر', 'أرضي على زاوية شارعين مساحتها ٥٢٥ متر مربع، فيلا دورين', 'فيلا على أرض مساحتها ستمية متر', 'فيلا دورين على ٣٧٥ متر'])
    assert.ok(!ids(text).includes('dimensionScope'), text);
  assert.deepEqual(reviewBrief('أبي فيلا أرضها ٦٢٥ وبناها ٣٥٠ متر').ideas, []);
});

check('each thing stands under its own heading', () => {
  for (const [text, rows] of [
    ['عمارة ٣ أدوار وتحت محلات والأرض ٢٥×٣٠ متر', ['المحلات · تحت محلات', 'الأدوار · ٣ أدوار']], ['محل حلاقة ومطعم وفوقهم شقتين', ['المحلات · محل حلاقة', 'ضمن المبنى · مطعم', 'الشقق · فوقهم شقتين']],
    ['قصر فخم ٢٠٠٠ متر', ['المساحة · ٢٠٠٠ متر', 'الطابع · فخم']], ['الأرض عرضها ١٨ وعمقها ٣٠ شارعها جنوبي', ['الأرض · الأرض عرضها ١٨ وعمقها ٣٠', 'الشارع والواجهة · شارعها جنوبي']],
    ['مدرسة ابتدائية بنات ١٢ فصل', ['نوع المبنى · مدرسة ابتدائية بنات']], ['٥ غرف نوم، لا، خليها ٤', ['غرف النوم · ٥ غرف نوم، لا، خليها ٤']],
  ]) for (const row of rows) assert.ok(shown(text).includes(row), text + ' → ' + shown(text).join(' | '));
});

check('two things that cannot both hold: one question, two answers, and his choice corrects the description', () => {
  const both = (text, first, second) => {
    const q = question(text, 'clash');
    // asked first and never forced: his words may hold together in a way no rule sees
    assert.ok(q, text); assert.ok(!q.required, text); assert.equal(q.keep, 'كلاهما صحيح', text);
    assert.ok(!reviewBrief(text, { settled: new Set([q.label]) }).questions.some(x => x.label === q.label), text);
    assert.deepEqual(q.options.map(([, words]) => words), [first, second].filter(Boolean), text);
    for (const [, words] of q.options) assert.ok(!ids(decide(text, 'clash', words)).includes('clash'), words);
  };
  both('فيلا بدون مطبخ والمطبخ كبير', 'فيلا والمطبخ كبير', 'فيلا بدون مطبخ');
  both('فيلا دورين بدون مسبح، حديقة ومسبح كبير', 'فيلا دورين، حديقة ومسبح كبير', 'فيلا دورين بدون مسبح، حديقة');
  both('فيلا دور واحد فيها درج للدور الثاني', 'فيلا دورين فيها درج للدور الثاني', 'فيلا دور واحد');
  // a wanted part named before it is ruled out is neither hidden nor lost, and goes with the word that brought it
  both('فيلا دورين مع مصعد وصالة كبيرة، بدون مصعد', 'فيلا دورين مع مصعد وصالة كبيرة', 'فيلا دورين مع صالة كبيرة، بدون مصعد');
  both('فيلا دورين مع مسبح و٥ غرف نوم. ما أبي مسبح', 'فيلا دورين مع مسبح و٥ غرف نوم', 'فيلا دورين مع ٥ غرف نوم. ما أبي مسبح');
  both('فيلا فيها مجلس، ما نبي مجلس', 'فيلا فيها مجلس', 'فيلا، ما نبي مجلس');
  both('فيلا دورين، ٣ أدوار', 'فيلا دورين', 'فيلا، ٣ أدوار');
  assert.ok(shown('فيلا دورين مع مصعد وصالة كبيرة، بدون مصعد').some(f => f === 'المصعد · مصعد'));
  // a doubt about a number has nothing to choose from: he confirms it or puts it right
  const size = question('بيت صغير جدا مساحته 5000 متر', 'clash');
  assert.deepEqual([size.options, size.keep, size.fix], [[], 'نعم، المساحة صحيحة', 'أصحّح المساحة في الوصف']);
  assert.equal(ids('فيلا بدون مطبخ والمطبخ كبير')[0], 'clash');
  // an answer given before stays on its line
  const answered = decide('فيلا بدون مطبخ والمطبخ كبير', 'streetSide', 'الشارع شمالي');
  assert.equal(decide(answered, 'clash', 'فيلا بدون مطبخ'), 'فيلا بدون مطبخ\nجهة الشارع: الشارع شمالي.');
  // what he added after his answers: only the sentence he rejects goes, every answer stays, and the question does not return
  const added = decide(decide('فيلا دورين و٥ غرف نوم، بدون مسبح', 'dimensionScope', '٢٠ في ٢٥'), 'streetSide', 'الشارع شمالي') + '\nوأبي مسبح كبير للعيال';
  const answers = 'نطاق القياس: الأرض 20 × 25 م.\nجهة الشارع: الشارع شمالي.';
  for (const [i, left] of ['فيلا دورين و٥ غرف نوم\nوأبي مسبح كبير للعيال', 'فيلا دورين و٥ غرف نوم، بدون مسبح'].entries()) {
    const next = decide(added, 'clash', question(added, 'clash').options[i][1]);
    assert.equal(next, left + '\n' + answers);
    assert.ok(!ids(next).includes('clash'));
  }
  // his own words tell the two apart: later, another place, another man's house, the reason, a count without it
  for (const text of ['عمارة ٣ أدوار بدون مصعد، والمصعد نركبه بعدين', 'بيت دور واحد ونبي درج للدور الثاني نبنيه بعدين', 'أبي بيت صغير على أرض مساحة ٢٠٠٠ متر',
    'فيلا بدون درج في الصالة، الدرج يكون عند المدخل', 'مجلس الرجال بدون حمام والحمام يكون برا', 'دور واحد بدون درج، والدرج للسطح فقط', 'بدون مسبح، والمسبح نسويه بعدين',
    'البيت القديم كان بدون مجلس، والجديد أبي فيه مجلس كبير', 'فيلا بدون مسبح لأن المسبح خطر على العيال', 'فيلا بدون قبو. جاري عنده قبو', 'فيلا ما نبي فيها قبو، القبو يكلف كثير',
    'جاري بنى فيلا ثلاث أدوار وقبو كلفه كثير، أنا أبي دورين وبدون قبو', 'فيلا دورين والملحق دور واحد', 'فيلا من دورين، دور واحد لي مع درج للدور الثاني لولدي',
    'ثلاثة أدوار بدون الملحق\nملحق', '١٦ شقة، مو ١٦ بكل دور، اربعة بكل دور']) assert.ok(!ids(text).includes('clash'), text);
  for (const text of ['فيلا بدون مسبح خارجي ومسبح داخلي', 'بدون سور وبوابات', 'لا أريد السور أو البوابات', 'فيلا بدون مجلس نساء ومجلس رجال كبير',
    'الدور الأرضي بدون مجلس، الدور الأول مجلس نساء', 'بدون حوش أمامي وحوش خلفي', 'فيلا بدون مسبح وبدون مسبح', 'فيلا دورين فيها درج للدور الثاني',
    'بيت صغير مساحته 200 متر', 'فيلا دور واحد ودرج للسطح']) assert.ok(!ids(text).includes('clash'), text);
});

check('a visitor who has not decided gets three starts; a full description, another building or letters get none', () => {
  for (const text of ['عندي أرض وما أدري وش أبني عليها', 'أبي بيت حلو', 'فيلا', 'بيت عائلي بالرياض']) {
    const { ideas } = reviewBrief(text);
    assert.equal(ideas.length, 3, text);
    for (const [label, words_] of ideas) {
      const next = reviewBrief(text + '\n' + words_);
      assert.ok(label && next.original.startsWith(text)); assert.deepEqual(next.ideas, [], label); assert.deepEqual(next.unread.filter(u => words_.includes(u)), [], label);
      assert.ok(!next.questions.some(q => q.id === 'clash'), label);
    }
  }
  // once he has answered what the villa holds, no start may speak against his answers
  assert.deepEqual(reviewBrief(decide('أبي فيلا', 'villaLevels', '1')).ideas, []);
  assert.equal(reviewBrief(decide('أبي فيلا', 'dimensionScope', '٤٠٠')).ideas.length, 3);
  assert.ok(reviewBrief('عندي أرض وما أدري وش أبني عليها').ideas.some(([label]) => /للإيجار/.test(label)));
  for (const text of ['فيلا دورين', 'أرض ٢٠ في ٢٥', 'مستودع', 'مدرسة', '']) assert.deepEqual(reviewBrief(text).ideas, [], text);
});

check('an unknown thing at a known place is not the place; not knowing yet is not a refusal', () => {
  const slide = saidParts('فيلا دورين مع زحليقة بين الدورين');
  assert.deepEqual(slide.unread, ['زحليقة بين الدورين']);
  assert.ok(slide.parts.some(p => p.quote === 'دورين') && !slide.parts.some(p => /زحليقة/.test(p.quote)));
  assert.deepEqual(saidParts('فيلا دورين، زحليقة للأطفال').unread, ['زحليقة للأطفال']);
  assert.deepEqual(saidParts('فيلا دورين، ملعب للأطفال').unread, []);
  const land = saidParts('عندي أرض وما أدري وش أبني عليها');
  assert.deepEqual(land.unread, []);
  assert.deepEqual(land.parts.map(p => [p.label, p.quote, !!p.negated]), [['الأرض', 'أرض', false]]);
  assert.deepEqual(saidParts('الاستغناء عن مجلس النساء').parts.map(p => p.label), ['المجالس']);
});

check('no description ends without a next step: asked for an idea, or not understood at all, he gets starts to press', () => {
  for (const text of ['وش تقترح لي؟', 'عندي أرض وما أدري وش أبني عليها', 'صمم لي شي فخم', 'ابي شي مرتب لعيالي', 'شسيبشسي', 'أبي بيت حلو'])
    assert.equal(reviewBrief(text).ideas.length, 3, text);
  assert.deepEqual(reviewBrief('وش تقترح لي؟').unread, []);
  for (const text of ['فيلا دورين على أرض ٢٠ في ٢٥', 'مستودع عرضه 40 متر وطوله 60 متر']) assert.equal(reviewBrief(text).ideas.length, 0, text);
});

check('«بناية تلات طوابق كل طابق شقتين» is an apartment building', () => {
  const { facts, unread } = reviewBrief('بناية تلات طوابق كل طابق شقتين');
  assert.deepEqual(facts, ['نوع المبنى · بناية', 'الأدوار · تلات طوابق', 'الشقق (كل طابق) · شقتين']); assert.deepEqual(unread, []);
  const drawn = apartmentFromBrief('بناية تلات طوابق كل طابق شقتين، عرض المبنى 20 م وعمقه 25 م', {}, { fields: false });
  assert.equal(drawn.meta.acs_apartment.occupied_levels, 3);
  for (const other of ['بناية مكاتب ثلاث طوابق وفيها شقة للحارس', 'فيلا فوق مبنى فيه شقتين', 'بناية ثلاث طوابق']) assert.equal(apartmentFromBrief(other, {}, { fields: false }), null, other);
});

check('a mistyped name gets the nearest name to press; a word of its own gets no guess', () => {
  for (const [typed, meant] of [['قبوو', 'قبو'], ['والمطيخ', 'والمطبخ'], ['مجللس', 'مجلس'], ['ادورا', 'أدوار'], ['ملحك', 'ملحق']]) assert.equal(nearest(typed), meant, typed);
  for (const own of ['زحليقة', 'مهبط', 'طائرة', 'هادي', 'شمال', 'ساحة', 'صاله', 'حديقه', 'فناء', 'شسيبشسي', 'لعيالي', 'قبو']) assert.equal(nearest(own), null, own);
  const text = 'فيلا دورين، قبوو للخدمات، زحليقة', { unread, guesses } = reviewBrief(text);
  assert.deepEqual(unread, ['قبوو للخدمات', 'زحليقة']);
  assert.equal(guesses.length, 1);
  const [{ word, instead, start, end }] = guesses;
  assert.deepEqual([word, instead], ['قبوو', 'قبو']);
  const fixed = text.slice(0, start) + instead + text.slice(end);
  assert.equal(fixed, 'فيلا دورين، قبو للخدمات، زحليقة');
  assert.deepEqual(reviewBrief(fixed).guesses, []); assert.deepEqual(reviewBrief(fixed).unread, ['زحليقة']);
});

check('the land and the street are asked first of anyone who will build', () => {
  const ids_ = text => reviewBrief(text).questions.map(q => q.id);
  assert.deepEqual(ids_('شقتين فوق بعض ومحلات تحت').slice(0, 2), ['dimensionScope', 'streetSide']);
  assert.deepEqual(ids_('عندي أرض وما أدري وش أبني عليها').slice(0, 2), ['dimensionScope', 'streetSide']);
  assert.deepEqual(ids_('شسيبشسي'), []);
  for (const text of ['فيلا دورين وملحق على أرض 20 متر في 25 متر، 5 غرف نوم', 'شقتين فوق بعض ومحلات تحت']) {
    const list = ids_(text);
    if (list.includes('boundary')) assert.equal(list.indexOf('boundary'), list.length - 1, text);
  }
});

// The checker's second look, 29 December 2026.
const list = text => saidParts(text).parts.map(p => (p.negated ? '✗' : '✓') + p.quote);
check('the list under «بدون:» ends where he asks for something, names the building or counts its storeys', () => {
  for (const [text, want] of [
    ['بدون:\nمسبح\nقبو\nفيلا دورين', ['✓فيلا', '✓دورين', '✗بدون: مسبح قبو']],
    ['بدون: مسبح، قبو، ونبي مجلس كبير وصالة، فيلا دورين', ['✓فيلا', '✓دورين', '✓مجلس كبير', '✓صالة', '✗بدون: مسبح، قبو']],
    ['مانبي: مسبح، قبو، نبي: مجلس، صالة', ['✓مجلس', '✓صالة', '✗مانبي: مسبح، قبو']],
    ['بدون: مسبح، قبو، مع مجلس كبير', ['✓مجلس كبير', '✗بدون: مسبح، قبو']],
    ['فيلا دورين بدون: مسبح وقبو', ['✓فيلا', '✓دورين', '✗بدون: مسبح وقبو']],
    ['لا نريد:\n- مسبح\n- قبو\nالمطلوب: مجلس وصالة', ['✓مجلس', '✓صالة', '✗لا نريد: مسبح، قبو']],
    ['بدون: مسبح، قبو، مصعد', ['✗بدون: مسبح، قبو، مصعد']]]) assert.deepEqual(list(text), want, text);
});

check('the second thing refused stays refused when what follows says nothing of it', () => {
  for (const text of ['ما نحتاج القبو والمصعد نهائيا', 'بدون المسبح والقبو نهائيا', 'ما نبي القبو والمصعد الله يعافيكم', 'بدون المسبح والقبو بصراحة',
    'بدون الملحق والمسبح الخارجي', 'ما ابي المسبح والملحق حاليا', 'بدون المسبح والقبو في الوقت الحالي', 'كنسل المسبح والقبو'])
    assert.deepEqual(list(text), ['✗' + text], text);
  assert.ok(!reviewBrief('فيلا دورين، ما ابي المسبح والملحق حاليا').questions.some(q => q.id === 'annexPlace'));
  for (const [text, want] of [['ما يكون فيها مسبح والحوش كبير', '✓الحوش كبير'], ['بدون قبو والصالة ٦ في ٨', '✓الصالة ٦ في ٨'], ['ما نحتاج المصعد والقبو ضروري', '✓القبو ضروري'],
    ['بدون قبو والدرج عند المدخل', '✓الدرج عند المدخل'], ['بدون قبو والمسبح في الحوش الخلفي', '✓المسبح'], ['بدون قبو والمطبخ في الملحق', '✓المطبخ في الملحق'], ['بدون مسبح والملحق فيه حمام ومطبخ', '✓الملحق'],
    ['بدون مسبح والحوش ٢٠٠ متر', '✓الحوش ٢٠٠ متر'], ['بدون قبو والمجلس له مدخل خاص', '✓المجلس له مدخل خاص'], ['بدون مسبح وغرف النوم فوق', '✓غرف النوم فوق'], ['لا داعي للمصعد والدرج مهم', '✓الدرج مهم'], ['بدون المسبح والدرج في الوسط', '✓الدرج في الوسط'], ['بدون المسبح والصالة فيها دفاية', '✓الصالة فيها دفاية'], ['بدون مسبح والملحق الخارجي مطلوب', '✓الملحق الخارجي مطلوب']]) assert.ok(list(text).includes(want), text);
});

check('what belongs to the building after the second refused thing is not said of that thing', () => {
  for (const [no, rest] of [['بدون المسبح والملحق', 'في حي الياسمين'], ['بدون المسبح والقبو', 'على ارض ٤٠٠ متر'], ['بدون المسبح والقبو', 'في الرياض'], ['بدون المسبح والقبو', 'في الفيلا'], ['بدون المسبح والقبو', 'مع ٥ غرف نوم'],
    ['بدون المسبح والقبو', 'فيها مصعد'], ['بدون المسبح والقبو', 'ابي ٥ غرف نوم'], ['بدون المسبح والقبو', 'نحتاج ٥ غرف نوم'], ['بدون المسبح والمصعد', 'من دورين'], ['بدون المسبح والمصعد', 'مع حديقة ومواقف'], ['بدون المسبح والملحق', 'على شارع ١٥']]) {
    const text = 'فيلا ' + no + ' ' + rest;
    assert.ok(list(text).includes('✗' + no), text);
    assert.ok(!reviewBrief(text).questions.some(q => q.id === 'annexPlace'), text);
  }
  assert.ok(list('فيلا بدون المسبح والملحق في الياسمين').includes('✗بدون المسبح والملحق في الياسمين'), 'a place nobody knows stays in sight with the refusal');
  assert.deepEqual(list('فيلا لا داعي للمصعد'), ['✓فيلا', '✗لا داعي للمصعد']);
});

check('marks after the names say what marks before them say', () => {
  for (const [text, yes, no] of [['فيلا دورين مسبح ❌ قبو ❌ مصعد ✅ حديقة ✅', ['مصعد', 'حديقة'], ['مسبح', 'قبو']], ['مصعد ✅ مسبح ❌ مجلس كبير وصالة', ['مصعد', 'مجلس كبير', 'صالة'], ['مسبح']],
    ['مسبح ✅ مصعد ✅ قبو ❌ ملحق ❌', ['مسبح', 'مصعد'], ['قبو', 'ملحق']], ['فيلا دورين\nمسبح ❌\nقبو ❌\nمصعد ✅', ['مصعد'], ['مسبح', 'قبو']], ['مسبح ❌، قبو ❌، مصعد ✅', ['مصعد'], ['مسبح', 'قبو']],
    ['❌ مسبح\n❌ قبو\n✅ مصعد', ['مصعد'], ['مسبح', 'قبو']], ['فيلا دورين ❌ مسبح ✅ مصعد', ['مصعد'], ['مسبح']], ['فيلا دورين ✅ مصعد ✅ حديقة ❌ قبو', ['مصعد', 'حديقة'], ['قبو']]]) {
    const said = list(text);
    for (const w of yes) assert.ok(said.includes('✓' + w), text + ' ' + w);
    for (const w of no) assert.ok(said.some(q => q === '✗' + w + ' ❌' || q === '✗❌ ' + w), text + ' ' + w);
  }
});

check('a refused list ends where he says something of a thing, at a storey, and at an empty line', () => {
  for (const [text, yes, no] of [['بدون: مسبح، قبو، المجلس كبير والصالة مفتوحة على المطبخ', ['المجلس كبير', 'الصالة مفتوحة على المطبخ'], 'بدون: مسبح، قبو'], ['فيلا بدون: مسبح، قبو، والمصعد ضروري', ['المصعد ضروري'], 'بدون: مسبح، قبو'],
    ['لا نبي:\nمسبح\nمصعد\n\nالدور الارضي: مجلس وصالة ومطبخ', ['مجلس', 'صالة', 'مطبخ'], 'لا نبي: مسبح مصعد'], ['لا نبي:\nمسبح\nمصعد\nالدور الاول: ٤ غرف نوم', ['٤ غرف نوم'], 'لا نبي: مسبح مصعد'],
    ['بدون: المسبح الخارجي، القبو، الملحق', [], 'بدون: المسبح الخارجي، القبو، الملحق']]) {
    const said = list(text);
    for (const w of yes) assert.ok(said.includes('✓' + w), text + ' ' + w);
    assert.ok(said.includes('✗' + no), text);
  }
});

check('more ways of refusing, with no comma before them, and a refusal said twice is one line', () => {
  for (const no of ['ما عاد ابي قبو', 'منيب محتاج قبو', 'مانيب محتاج قبو', 'لاحاجة لقبو', 'عدم وجود قبو', 'نلغي القبو', 'انسوا القبو', 'تجنبوا القبو', '❌ قبو'])
    assert.deepEqual(list('فيلا دورين ' + no), ['✓فيلا', '✓دورين', '✗' + no], no);
  assert.deepEqual(list('فيلا دورين، ما يكون بالفيلا قبو').filter(q => q.startsWith('✗')).length, 1);
  assert.ok(list('فيلا دورين، ما يكون بالفيلا قبو').some(q => q.startsWith('✗') && q.endsWith('قبو')));
  assert.deepEqual(list('فيلا ❌ مسبح ❌ قبو ✅ مجلس'), ['✓فيلا', '✗❌ قبو', '✓مجلس', '✗❌ مسبح']);
  assert.deepEqual(reviewBrief('فيلا دورين بلا قبو ولا قبو').facts.filter(f => f.startsWith('القبو')), ['القبو · بلا قبو']);
  for (const text of ['فيلا دورين، لا تنسوا القبو', 'فيلا دورين، ماني متأكد من القبو', 'فيلا دورين فيها قبو، الآنسة نورة']) assert.ok(list(text).every(q => q.startsWith('✓')), text);
});

check('a contradiction is asked when a reason or a refusal stands after the name, not when the two are of two places', () => {
  const clash = text => reviewBrief(text).questions.find(q => q.id === 'clash');
  for (const text of ['فيلا دورين مع مصعد لان امي كبيرة، بدون مصعد', 'فيلا مع مسبح بس صغير، بدون مسبح', 'فيلا بمسبح، بدون مسبح', 'فيلا مع مسبح. المسبح ما نبيه']) assert.ok(clash(text), text);
  for (const text of ['فيلا دورين المجلس بدون حمام، وحمام للضيوف جنب المدخل', 'فيلا فيها ملحق، الملحق بدون مطبخ، والبيت فيه مطبخ كبير', 'عمارة ٣ ادوار، دورين سكن ودور مكاتب',
    'العمارة اللي جنبي ٤ ادوار، ابي دورين', 'عمارة 3 أدوار على أرض 20 × 25 م، دورين كل دور شقتين والأرضي شقة واحدة كبيرة', 'مجمع: مبنى دورين، مبنى ٣ ادوار', 'بدون مسبح لان المسبح خطر على العيال', 'ما نبي مسبح لان امي تخاف من المسبح',
    'فيلا دورين، الارضي بدون مطبخ والمطبخ فوق', 'فيلا دورين، الدور الثاني بدون مجلس، المجلس في الارضي', 'فيلا بدون مسبح، المسبح يحتاج صيانة',
    'فيلا مع مسبح، المسبح ما يكون قريب من المجلس']) assert.equal(clash(text), undefined, text);
  // a full professional description is stopped by nothing (tests/fixtures/briefs)
  for (const file of ['riyadh-apartment-ar.txt', 'riyadh-apartment-24x28-ar.txt', 'riyadh-apartment-courtyard-ar.txt', 'saudi-apartment-west-ar.txt'])
    assert.equal(clash(fs.readFileSync(new URL('../fixtures/briefs/' + file, import.meta.url), 'utf8')), undefined, file);
  // what he wrote about the thing goes with it, and the question shows it
  for (const [text, thing, left] of [
    ['فيلا مع مسبح (٤×٨) وحوش، ما ابي مسبح', 'مسبح (٤×٨)', 'فيلا مع حوش، ما ابي مسبح'],
    ['فيلا فيها مسبح، طوله ٨ متر وعرضه ٤، وبدون مسبح', 'مسبح، طوله ٨ متر وعرضه ٤', 'فيلا، وبدون مسبح'],
    // what comes after «و» may be a wish of its own: it is never dropped with the thing
    ['فيلا مع قبو فيه سينما ومستودع، بدون قبو', 'قبو فيه سينما', 'فيلا مع مستودع، بدون قبو'],
    ['فيلا دورين مع مصعد لان الوالدة كبيرة ومجلس رجال وصالة و٥ غرف نوم، بدون مصعد', 'مصعد', 'فيلا دورين لان الوالدة كبيرة ومجلس رجال وصالة و٥ غرف نوم، بدون مصعد'],
    ['فيلا مع قبو فيه مستودع ومجلس كبير وصالة ومقلط و٤ غرف نوم. القبو ما نبيه', 'قبو فيه مستودع', 'فيلا مع مجلس كبير وصالة ومقلط و٤ غرف نوم. القبو ما نبيه'],
    ['فيلا فيها ملحق فيه غرفة ضيوف وحديقة ومواقف سيارتين، بدون ملحق', 'ملحق فيه غرفة ضيوف', 'فيلا فيها حديقة ومواقف سيارتين، بدون ملحق'],
    ['فيلا فيها قبو فيه سينما وفيها مجلس وصالة، بدون قبو', 'قبو فيه سينما', 'فيلا فيها مجلس وصالة، بدون قبو'],
    ['فيلا مع مصعد عشان الوالدة ومجلس، بدون مصعد', 'مصعد', 'فيلا عشان الوالدة ومجلس، بدون مصعد'],
    ['فيلا مع مصعد لان امي كبيرة وما تقدر تصعد الدرج، بدون مصعد', 'مصعد', 'فيلا لان امي كبيرة وما تقدر تصعد الدرج، بدون مصعد'],
    ['فيلا دورين مع مصعد لان امي كبيرة، بدون مصعد', 'مصعد', 'فيلا دورين لان امي كبيرة، بدون مصعد'],
    // the checker's fourth look, 29 December 2026: a digit or a space after «و» begins a wish too
    ['ابي فيلا دورين مع مصعد عشان الوالدة و٥ غرف نوم، بدون مصعد', 'مصعد', 'ابي فيلا دورين عشان الوالدة و٥ غرف نوم، بدون مصعد'],
    ['فيلا دورين مع مسبح لان العيال يحبونه ولا نبي قبو، بدون مسبح', 'مسبح', 'فيلا دورين لان العيال يحبونه ولا نبي قبو، بدون مسبح'],
    ['فيلا دورين مع ملحق فيه مطبخ و٤ غرف نوم، بدون ملحق', 'ملحق فيه مطبخ', 'فيلا دورين مع ٤ غرف نوم، بدون ملحق']]) {
    const q = clash(text);
    assert.ok(q.label.includes('«' + thing + '»'), q.label);
    assert.equal(q.options[1][1], left);
  }
});

check('«٤ غرف نوم والارض ٢٠×٣٠» gives the land its size, not the bedrooms', () => {
  for (const [text, land] of [['فيلا دورين ٤ غرف نوم والارض ٢٠×٣٠ متر', 'الارض ٢٠×٣٠ متر'], ['فيلا دورين مجلس وصالة ومطبخ والارض ٢٠ في ٣٠ متر', 'الارض ٢٠ في ٣٠ متر'],
    ['فيلا فيها صالة كبيرة وارضي ١٥ في ٢٥ متر', 'ارضي ١٥ في ٢٥ متر']]) {
    const { facts } = reviewBrief(text);
    assert.ok(facts.includes('الأرض · ' + land), facts.join(' | '));
    assert.ok(!facts.some(f => f.startsWith('مقاس')), facts.join(' | '));
  }
  assert.ok(reviewBrief('فيلا دورين ٤ غرف نوم ٤×٥ والارض ٢٠×٣٠ متر').facts.some(f => f.startsWith('مقاس غرفة النوم · 4 × 5')));
  assert.ok(reviewBrief('فيلا دورين على ٥٠٠ متر من المسجد').questions.some(q => q.id === 'dimensionScope'));
  assert.ok(!reviewBrief('فيلا دورين على ٥٠٠ متر').questions.some(q => q.id === 'dimensionScope' && q.label.startsWith('كم')));
});

check('a building named in general with another use in it is not drawn as flats; in an apartment building that use is named', () => {
  const size = '، المبنى ٢٠ في ٢٥ متر، الشارع شمالي';
  for (const text of ['مبنى حضانة أطفال دورين وشقة للمديرة', 'مبنى مستوصف ثلاثة أدوار وفوقه شقتين للأطباء', 'مبنى نادي رياضي نسائي دورين وفوقه شقتين', 'بناية ٣ ادوار صيدلية ومختبر تحت وفوقها كل دور شقتين',
    'مبنى كوافير دور ارضي وفوقه شقتين', 'مبنى فيه كوفي تحت وشقتين فوق', 'مبنى بنك دورين وفوقه شقتين', 'مبنى مغسلة سيارات وفوقها شقتين'])
    assert.equal(apartmentFromBrief(text + size, {}, { fields: false }), null, text);
  for (const text of ['بناية ٣ ادوار كل دور شقتين مع مصعد وموقف سيارات', 'مبنى دورين كل دور شقتين'])
    assert.ok(apartmentFromBrief(text + size, {}, { fields: false })?.meta.acs_apartment, text);
  // whatever is under the homes, known or not, a building named in general is not drawn as flats alone; an apartment
  // building is, and what is not drawn is named in his words
  const other = text => apartmentFromBrief(text + size, {}, { fields: false })?.meta.acs_apartment.understanding.not_drawn.filter(i => i.key === 'other_uses').map(i => i.text).join() ?? null;
  for (const use of ['صالون نسائي', 'بقالة', 'مخبز', 'معمل أسنان', 'قاعة أفراح', 'نادي', 'حلاق', 'سكن عمال', 'مغسلة ملابس', 'ديوانية', 'عيادات', 'مخازن', 'مستودع', 'حضانة', 'بنك', 'كوفي', 'مطعم', 'مكاتب', 'ورشة', 'مسجد', 'مدرسة', 'فندق', 'محطة', 'معهد'])
    for (const put of [`٣ أدوار تحت ${use} وفوق كل دور شقتين`, `٣ أدوار، الأرضي ${use} وفوقه كل دور شقتين`, `٣ أدوار، الدور الأرضي ${use} والباقي كل دور شقتين`]) {
      assert.equal(other('مبنى ' + put), null, put);
      assert.ok(other('عمارة ' + put).includes(use), put);
    }
  assert.equal(other('مبنى ٣ أدوار تحت زحليقة وفوق كل دور شقتين'), null);
  assert.match(other('عمارة ٣ أدوار تحت زحليقة وفوق كل دور شقتين'), /زحليقة/);
  assert.equal(other('مبنى زحليقة دورين فيه شقتين'), null);
  // an ordinary building of flats is still drawn, with nothing said about it
  for (const text of ['مبنى جديد ٣ أدوار كل دور شقتين', 'مبنى عائلي ٣ أدوار كل دور شقتين', 'مبنى للاستثمار ٣ أدوار كل دور شقتين', 'مبنى للتأجير ٣ أدوار كل دور شقتين', 'بناية تلات طوابق كل طابق شقتين', 'أنا أبو محمد أبي مبنى ٣ أدوار كل دور شقتين',
    'ياليت ترسمون لي مبنى ٣ أدوار كل دور شقتين', 'مبنى ٣ أدوار كل دور شقتين رقمي 0551234567', 'مبنى ٣ أدوار كل دور شقتين قريب من مدرسة وصيدلية', 'عمارة ٣ أدوار كل دور شقتين، كل شقة فيها مكتب صغير', 'عمارة ٣ أدوار بدون محلات كل دور شقتين',
    'مبنى ٣ أدوار، الدور الأرضي شقتين والأول شقتين والثاني شقتين', 'عمارة ثلاث أدوار مع الأرضي، شقتين في كل دور', 'مبنى ٣ أدوار كل دور شقتين، الدور الأرضي فيه مدخل فخم ومواقف'])
    assert.equal(other(text), '', text);
  const undrawn = apartmentFromBrief('عمارة ٣ ادوار صيدلية تحت وفوقها كل دور شقتين' + size, {}, { fields: false }).meta.acs_apartment.understanding.not_drawn;
  assert.match(undrawn.find(item => item.key === 'other_uses').text, /صيدلية.*شققًا فقط/);
});

// Sentences put together from their pieces: the wishes, the ways of joining them and the refusals of ordinary descriptions.
check('no choice takes out a wish that stands beside the thing, however the two are joined', () => {
  const wishes = ['مجلس كبير', 'صالة', '٤ غرف نوم', 'مقلط', 'مطبخ مفتوح', 'حوش', 'مواقف سيارتين', 'غرفة خادمة', 'مجلس رجال', 'مهبط طائرة', '3 حمامات'];
  const tails = ['', ' عشان الوالدة', ' لان امي كبيرة', ' كبير', ' (٤×٨)', '، طوله ٨ متر وعرضه ٤', ' بس صغير', ' فيه سينما', ' بسبب كبار السن', ' عشان العيال يلعبون', ' من شركة معروفة', ' خلف البيت'];
  const joins = [(a, b) => ` و${a} و${b}`, (a, b) => ` و ${a} و ${b}`, (a, b) => `، ${a}، ${b}`, (a, b) => ` وابي ${a} و${b}`, (a, b) => ` وفيها ${a} و${b}`, (a, b) => `\n${a}\n${b}`, (a, b) => ` ${a} و${b}`, (a, b) => ` ولا نبي درج خارجي و${a} و${b}`];
  const refusals = [t => `، بدون ${t}`, t => `. ما ابي ${t}`, t => `، ال${t} ما نبيه`, t => `\nلا نريد ${t}`];
  let k = 0, asked = 0;
  for (const thing of ['مصعد', 'مسبح', 'قبو', 'ملحق']) for (const tail of tails) for (const join of joins) {
    const no = refusals[++k % refusals.length], a = wishes[k % wishes.length], b = wishes[(k * 7 + 3) % wishes.length];
    if (a === b) continue;
    const text = ['ابي فيلا دورين مع ', 'فيلا دورين فيها ', 'فيلا دورين و'][k % 3] + thing + tail + join(a, b) + no(thing), clash = reviewBrief(text).questions.find(q => q.id === 'clash');
    if (!clash) continue;
    asked++;
    for (const [, left] of clash.options) for (const wish of [a, b, ...(text.includes('درج خارجي') ? ['لا نبي درج خارجي'] : []), ...['الوالدة', 'امي', 'العيال'].filter(w => tail.includes(w))]) assert.ok(left.includes(wish), text + ' ⇒ ' + left);
  }
  assert.ok(asked > 300, String(asked));
});

check('marks are read from the side they stand on, or the line is asked about; never turned round', () => {
  let read = 0;
  for (const before of [true, false]) for (const lead of ['', 'فيلا دورين ', 'ابي فيلا دورين ٥ غرف نوم ', 'ابي فيلا دورين ٥ غرف نوم ومجلس وصالة ', 'فيلا دورين فيها مجلس ']) for (const tail of ['', ' ومجلس نساء وغرفة طعام', ' درج رخام'])
    for (const between of [' ', '، ', '\n']) for (const after of ['', '، ', '\n']) {
      const text = (lead && after ? lead.trim() + after : lead) + [['مصعد', 1], ['مسبح', 0], ['ملحق', 1], ['قبو', 0]].map(([w, yes]) => before ? (yes ? '✅ ' : '❌ ') + w : w + (yes ? ' ✅' : ' ❌')).join(between) + tail;
      const { parts, unread } = saidParts(text);
      if (unread.some(u => /[❌✅]/u.test(u))) continue;
      read++;
      for (const [w, yes] of [['مصعد', true], ['ملحق', true], ['مسبح', false], ['قبو', false]]) {
        const said = parts.filter(p => p.quote.includes(w));
        assert.ok(said.length && said.every(p => p.negated === !yes), text + ' ' + w);
      }
    }
  assert.ok(read > 200, String(read));
});

check('whatever stands under the homes, in whatever words, is named or the building is not drawn', () => {
  const size = '، المبنى ٢٠ في ٢٥ متر، الشارع شمالي', flat = s => s.replace(/[أإ]/gu, 'ا').replace(/ة/gu, 'ه');
  for (const use of ['ملحمة', 'حلويات', 'مستودعات', 'قهوة', 'صالون', 'قطع غيار', 'خياط', 'مغسلة', 'مخزن', 'محمصة', 'بصريات', 'مكتب عقار', 'صيدلية']) for (const kind of ['مبنى', 'عمارة'])
    for (const put of [`٣ ادوار، الدور الارضي ${use} والدور الاول والثاني كل دور شقتين`, `٣ ادوار، الارضي ${use} والادوار اللي فوق كل دور شقتين`, `٣ ادوار، الارضي ${use}، والباقي كل دور شقتين`, `٣ ادوار فيه ${use} بالدور الارضي وفوقه كل دور شقتين`,
      `٣ ادوار، ابي ${use} تحت وكل دور شقتين`, `٣ ادوار، الدور الارضي: ${use}. الدور الاول: شقتين. الدور الثاني: شقتين`]) {
      let drawn = null;
      try { drawn = apartmentFromBrief(kind + ' ' + put + size, {}, { fields: false }); } catch { continue; }
      if (drawn) assert.ok(flat(drawn.meta.acs_apartment.understanding.not_drawn.map(i => i.text).join()).includes(flat(use)), kind + ' ' + put);
    }
  // what is no use of the building is not named as one
  for (const text of ['مبنى ٣ ادوار كل دور شقتين يمه بقالة', 'عمارة ٣ ادوار كل دور شقتين عند حضانة', 'عمارة ٣ ادوار كل دور شقتين حولها دكاكين', 'عمارة ٣ ادوار الارضي عوايل والباقي عزاب كل دور شقتين', 'مبنى مؤلف من ٣ ادوار كل دور شقتين', 'مبنى ٣ ادوار كل دور شقتين ومستودع لكل شقة',
    'عمارة ٣ ادوار كل دور شقتين، نبي نسكن تحت ونأجر الباقي', 'عمارة ٣ ادوار كل دور شقتين، الارضي سكن لي', 'عمارة ٣ ادوار كل دور شقتين، الارضي للوالدة والاول لي', 'عمارة ٣ ادوار كل دور شقتين والدرج بالدور الارضي واسع', 'عمارة ٣ ادوار كل دور شقتين، الارضي مؤجر'])
    assert.ok(!apartmentFromBrief(text + size, {}, { fields: false }).meta.acs_apartment.understanding.not_drawn.some(i => i.key === 'other_uses'), text);
});

// The checker's fifth look, 29 December 2026.
const clash = text => reviewBrief(text).questions.find(q => q.id === 'clash');
check('what belongs to the building stays when the thing before it goes', () => {
  const refusals = [t => `، بدون ${t}`, t => `. ما ابي ${t}`, t => `\nلا نبي ${t}`, t => `. ال${t} ما نبيه`, t => `. بعد التفكير ما نبي ${t}`];
  let k = 0;
  for (const thing of ['مصعد', 'مسبح', 'قبو', 'ملحق']) for (const own of ['على ارض ٢٥×٣٠ متر', 'على ارض ٤٠٠ متر', 'على شارعين', 'على شارع ١٥ شمالي', 'في الرياض', 'في حي الياسمين', 'في شمال الرياض', 'من دورين', 'على قطعة ٢٠ في ٣٠', 'ارضي ٢٠ في ٣٠ متر', 'بميزانية مليون', 'واجهتها شمالية', 'مساحتها ٤٠٠ متر'])
    for (const [lead, more] of [['ابي فيلا دورين مع ', ''], ['فيلا دورين و', ' ومجلس كبير'], ['فيلا دورين فيها ', '، ٥ غرف نوم وصالة']]) {
      const text = lead + thing + ' ' + own + more + refusals[++k % 5](thing), left = clash(text).options[1][1];
      assert.ok(left.includes(own) && left.includes(more.replace(/^[ ،]+و?/u, '')), text + ' ⇒ ' + left);
    }
  // its own size, answer and place go with it
  for (const [text, left] of [['فيلا مع مسبح لا يقل عن ٤×٨ وحديقة، بدون مسبح', 'فيلا مع حديقة، بدون مسبح'], ['فيلا مع قبو لا تقل مساحته عن ٢٠٠ متر مربع ومجلس، بدون قبو', 'فيلا مع مجلس، بدون قبو'], ['فيلا مع ملحق خلف البيت و٥ غرف نوم، بدون ملحق', 'فيلا مع ٥ غرف نوم، بدون ملحق'],
    ['فيلا مع حوش عرضه ٥ و٤ غرف نوم، ما نبي حوش', 'فيلا مع ٤ غرف نوم، ما نبي حوش']]) assert.equal(clash(text).options[1][1], left);
});

check('a form filled in line by line loses the one line, and no other answer turns round', () => {
  const lines = [['القبو', 'لا'], ['المصعد', 'نعم'], ['المسبح', 'لا يوجد'], ['الملحق', 'موجود'], ['المجلس', 'كبير'], ['المطبخ', '4 في 5'], ['الحوش', '6 في 8']];
  const read = text => saidParts(text).parts.filter(p => !['type', 'levels'].includes(p.ids[0])).map(p => (p.negated ? '✗' : '✓') + p.quote).sort();
  for (const between of ['\n', '، ', ' - ']) for (const colon of [': ', ' : ', ':']) for (const thing of ['المصعد', 'الملحق', 'الحوش']) for (const no of ['\nبدون ', '. ما ابي ']) {
    const of = rows => ['فيلا دورين', ...rows.map(l => l.join(colon))].join(between), text = of(lines) + no + thing.slice(2), left = clash(text).options[1][1], rest = lines.filter(l => l[0] !== thing);
    for (const l of rest) assert.ok(left.includes(l.join(colon)), text + ' ⇒ ' + left);
    assert.deepEqual(read(left).filter(q => !q.includes(thing.slice(2))), read(of(rest)), text + ' ⇒ ' + left);
  }
});

check('two things refused together stay refused, whatever courtesy or reason follows', () => {
  for (const end of ['توفيرا للميزانية', 'تقليلا للتكلفة', 'يكلفون كثير', 'يزيدون التكلفة', 'تلغونهم', 'يلغى', 'ينحذف', 'تكفون', 'ياخوي', 'يسعدكم الله', 'تحياتي', 'ما لهم داعي', 'لانهم مكلفين', 'نهائي', 'وشكرا'])
    for (const [a, b] of [['مسبح', 'القبو'], ['مصعد', 'المسبح'], ['القبو', 'المسبح']]) for (const no of ['بدون', 'ما نبي']) {
      const text = `فيلا دورين ${no} ${a} و${b} ${end}`, of = saidParts(text).parts.filter(p => p.quote.includes(b.slice(2)));
      assert.ok(of.length && of.every(p => p.negated), text);
    }
});

check('a list under a refusing heading is refused, with or without a colon, and the wished list beside it is not', () => {
  for (const heading of ['غير مطلوب', 'مرفوض', 'الممنوعات', 'ما نبي', 'لا نريد', 'بدون', 'الاشياء اللي ما نبيها', 'ما يلزم', 'مستبعد'])
    for (const colon of [':', ' ❌', '']) for (const bullet of ['', '- ']) for (const first of [true, false]) {
      const list = names => names.map(n => bullet + n).join('\n'), wanted = 'المطلوب' + colon.replace('❌', '✅') + '\n' + list(['مصعد', 'ملحق']), refused = heading + colon + '\n' + list(['مسبح', 'قبو']);
      const text = 'فيلا دورين\n' + (first ? wanted + '\n' + refused : refused + '\n' + wanted), { parts } = saidParts(text);
      for (const [names, no] of [[['مسبح', 'قبو'], true], [['مصعد', 'ملحق'], false]]) for (const name of names) {
        const of = parts.filter(p => p.quote.includes(name));
        assert.ok(of.length && of.every(p => p.negated === no), text);
      }
    }
});

const read = (text, name) => { const of = saidParts(text).parts.filter(p => p.quote.includes(name)); return of.length && of.every(p => p.negated) ? 'no' : of.length && of.every(p => !p.negated) ? 'yes' : 'unsure'; };
check('a refused list is read however its lines are counted, and ends where another list begins', () => {
  const counts = { '1. ': i => `${i + 1}. `, '١. ': i => `${'١٢٣'[i]}. `, '1) ': i => `${i + 1}) `, '١- ': i => `${'١٢٣'[i]}- `, '1• ': i => `${i + 1}• `, '1| ': i => `${i + 1}| `, '(1) ': i => `(${i + 1}) `, '1 ': i => `${i + 1} `, 'أ. ': i => `${'أبج'[i]}. `, '* ': () => '* ', '▪️ ': () => '▪️ ', '– ': () => '– ', '': () => '' };
  for (const count of Object.values(counts)) for (const heading of ['ما نبي', 'غير المطلوب', 'الغير مطلوب', 'الاشياء اللي ما نبيها', 'بدون', 'استبعاد']) for (const wish of ['المطلوب', 'احتياجاتنا', 'نبي']) for (const colon of [':', '']) for (const first of [true, false]) {
    const list = (title, names) => [title + colon, ...names.map((n, i) => count(i) + n)].join('\n');
    const wanted = ['مجلس رجال', 'صالة', 'مصعد'], refused = ['مسبح', 'قبو', 'ملحق'], both = [list(wish, wanted), list(heading, refused)];
    const text = 'فيلا دورين\n' + (first ? both : both.reverse()).join('\n');
    for (const name of wanted) assert.equal(read(text, name), 'yes', name + ' in ' + text);
    for (const name of refused) assert.equal(read(text, name), 'no', name + ' in ' + text);
  }
});

check('a line of talk is no heading: the wishes under it stay wishes', () => {
  for (const talk of ['ما عندي مخطط', 'ما عندي مخطط.', 'لا يوجد مخطط', 'المخطط لا يوجد', 'ما عندي فكرة عن التصميم', 'لا يوجد ملاحظات', 'لا اعرف', 'مو مهم', 'ما ابي غير هذا', 'بدون مبالغة', 'ما ابي شي معقد', 'ما عندي مانع', 'لا تنسون'])
    for (const gap of ['\n', '\n\n']) for (const wishes of [['مصعد', 'ملحق', 'مسبح'], ['٥ غرف نوم', 'مجلس رجال كبير', 'صالة', 'مصعد']]) {
      const text = 'ابي تصميم فيلا دورين على ارض ٢٠×٣٠ متر\n' + talk + gap + wishes.join('\n');
      for (const wish of wishes) assert.equal(read(text, wish), 'yes', wish + ' in ' + text);
    }
  assert.deepEqual(saidParts('فيلا دورين\nما عندي مخطط\nمصعد').unread, []);
  assert.equal(read('فيها مجلس وصالة ومصعد ولا يوجد مخطط', 'مصعد'), 'yes');
});

check('a form whose answers stand under the names is read by name, and an order nobody can tell is shown whole', () => {
  const rows = [['القبو', 'لا يوجد', 'no'], ['المصعد', 'نعم', 'yes'], ['المسبح', 'غير مطلوب', 'no'], ['المجلس', 'كبير', 'yes'], ['الملحق', 'مطلوب', 'yes'], ['المطبخ', '4 في 5', 'yes']];
  rows.forEach((_, k) => { for (const many of [2, 3, 6]) {
    const some = Array.from({ length: many }, (_, i) => rows[(k + i) % rows.length]), text = 'فيلا دورين\n' + some.map(r => r[0] + '\n' + r[1]).join('\n');
    for (const [name, , said] of some) assert.equal(read(text, name), said, name + ' in ' + text);
  } });
  assert.deepEqual(saidParts('فيلا دورين\nمصعد\nغير مطلوب\nمسبح').unread, ['مصعد', 'غير مطلوب', 'مسبح']);
});

check('a refusal over a list is not the answer to the wish above it', () => {
  for (const heading of ['ما نبي', 'غير مطلوب', 'لا نريد', 'ما نحتاج', 'مرفوض', 'لا نحتاج إلى', 'نستغني عن', 'إلغاء', 'مو محتاجين', 'لا تضيفون', 'خالية من', 'تجنبوا'])
    for (const colon of [':', '']) for (const wish of ['مصعد', 'غرفة خادمة', 'حديقة']) for (const list of ['مسبح وقبو', 'مسبح لانه يحتاج صيانة\nقبو لانه مكلف', '- مسبح\n- قبو', '1️⃣ مسبح\n2️⃣ قبو', 'اولا: مسبح\nثانيا: قبو', 'o مسبح\no قبو', '- مسبح\n\n- قبو']) {
      const text = `فيلا دورين على ارض ٢٠×٣٠ متر\n٥ غرف نوم ومجلس رجال وصالة\n${wish}\n${heading}${colon}\n${list}`;
      assert.equal(read(text, wish), 'yes', wish + ' in ' + text);
      for (const name of ['مسبح', 'قبو']) assert.equal(read(text, name), 'no', name + ' in ' + text);
    }
  // a wished list after a refused one, and WhatsApp's stars and arrows
  for (const text of ['فيلا دورين\nما نبي:\nقبو\nمطلوب:\nمصعد وحديقة', 'فيلا دورين\n*ما نبي:*\nقبو\n*المطلوب:*\nمصعد', 'فيلا دورين\nما نبي ⬇️\nقبو\n✅ المطلوب\nمصعد', 'فيلا دورين\n1- المطلوب:\n- مصعد\n2- غير المطلوب:\n- قبو']) {
    assert.equal(read(text, 'مصعد'), 'yes', text); assert.equal(read(text, 'قبو'), 'no', text);
  }
});

check('in a form each answer belongs to the name above or beside it, whatever its words', () => {
  const names = ['المسبح', 'القبو', 'مجلس الرجال', 'غرفة خادمة', 'الملحق', 'حديقة'];
  const yes = ['نعم', 'اكيد', 'نعم فوق السطح', 'نبيه', '✅', 'واحد', 'ok', 'موجود'], no = ['لا', 'لا شكرا', 'ما نحتاج', 'ما نبيه', 'غير مطلوب', '❌', 'بدون', 'صفر', 'ملغي', 'مش لازم'];
  for (const between of [': ', ' - ', ' = ', ' ', ' .. ', '؟ ', ':\n', '؟\n', '\n']) yes.forEach((y, i) => no.forEach((n, j) => {
    const rows = [0, 1, 2, 3].map(k => ({ name: names[(i + j + k) % 6], no: (i + j * k + k) % 2 === 0 })), text = 'فيلا دورين على ارض ٤٠٠ متر\n' + rows.map(r => r.name + between + (r.no ? n : y)).join('\n');
    for (const r of rows) if (!(y === 'نعم فوق السطح' && !between.includes('\n'))) assert.equal(read(text, r.name), r.no ? 'no' : 'yes', r.name + ' in ' + text);
  }));
});

check('a refused list is read however its lines are counted, and ends where his facts begin', () => {
  const arabic = n => String(n).replace(/\d/g, d => '٠١٢٣٤٥٦٧٨٩'[d]);
  const counts = [n => n + '/ ', n => arabic(n) + '/', n => n + '_ ', n => arabic(n) + 'ـ ', n => n + '، ', n => n + '* ', n => '- ' + n + ' ', n => '- ' + n + '. ', n => n + ' / ', n => n + '- ', n => '①②③④⑤'[n - 1] + ' ', () => '- ', () => ''];
  const after = [['المجلس: ٥×٦', 'الصالة: ٦×٧'], ['الارض: ٣١٢ متر', 'الشارع: شمالي'], ['الارض ٣١٢ متر', 'الشارع شمالي'], ['الدور الأول: ٤ غرف نوم', 'الدور الثاني: صالة']];
  for (const count of counts) for (const heading of ['ما نبي:', 'ما نبي', 'بدون:', 'غير المطلوب:', 'لا نريد:']) for (const refused of [['مسبح', 'قبو'], ['نافورة', 'قبة'], ['نافورة']]) for (const facts of after) for (const gap of ['\n', '\n\n']) {
    const text = 'فيلا دورين\nالمطلوب\n' + ['مصعد', 'حديقة'].map((w, i) => count(i + 1) + w).join('\n') + '\n' + heading + '\n' + refused.map((w, i) => count(i + 1) + w).join('\n') + gap + facts.join('\n');
    for (const name of ['مصعد', 'حديقة', ...(facts[0].startsWith('الدور') ? ['غرف نوم', 'صالة'] : facts.map(f => f.split(/:| /)[0]))]) assert.equal(read(text, name), 'yes', name + ' in ' + text);
    for (const name of refused.filter(w => /مسبح|قبو/.test(w))) assert.equal(read(text, name), 'no', name + ' in ' + text);
  }
});

check('a size on its own line proves no form, and a refusal under a lone name is its answer', () => {
  for (const heading of ['ما نبي', 'غير مطلوب', 'لا نحتاج', 'ما ابغى', 'مرفوض']) for (const [first, second] of [['٥×٧', '٦×٨'], ['كبير', 'مفتوحة'], ['واحد', 'وحدة'], ['٢', '١']]) for (const list of ['مسبح\nقبو', '- مسبح\n- قبو', '1/ مسبح\n2/ قبو']) {
    const text = `فيلا دورين\nمجلس رجال\n${first}\nصالة\n${second}\nمصعد\n${heading}\n${list}`;
    for (const name of ['مجلس رجال', 'صالة', 'مصعد']) assert.equal(read(text, name), 'yes', name + ' in ' + text);
    for (const name of ['مسبح', 'قبو']) assert.equal(read(text, name), 'no', name + ' in ' + text);
  }
  for (const no of ['ما نبي', 'لا نحتاج', 'لا', 'غير مطلوب', 'ما ابغاه']) for (const name of ['القبو', 'المسبح', 'الملحق']) for (const after of ['', '\nالأرضي\nمجلس وصالة ومطبخ\nالأول\n٤ غرف نوم', '\nوالحديقة خلف البيت مع جلسة', '\nالميزانية مليون ونص']) {
    const text = `فيلا دورين على ارض ٤٠٠ متر، ٥ غرف نوم ومجلس وصالة\n${name}\n${no}${after}`;
    assert.equal(read(text, name), 'no', name + ' in ' + text);
    assert.ok(!ids(text).includes('annexPlace') && !ids(text).includes('clash'), text);
    if (after.includes('الحديقة')) assert.equal(read(text, 'الحديقة'), 'yes', text);
  }
});

check('a refusal he wrote never disappears: read as his, or shown whole', () => {
  const lines = ['مسبح', 'قبو', 'مصعد', '- حديقة', 'صالة كبيرة', '٥×٦', 'نافورة', '', 'الدور الأول', 'مجلس رجال', '1. ملحق', 'شكرا'];
  for (const no of ['ما نبي', 'غير مطلوب:', 'بدون', 'لا', 'لا نحتاج:', 'مرفوض'])
    for (let i = 0; i < lines.length; i++) for (let j = 0; j < lines.length; j++) for (let k = 0; k < lines.length; k += 3) {
      const text = ['فيلا دورين', lines[i], no, lines[j], lines[k]].join('\n'), { parts, unread } = saidParts(text), word = norm(no.replace(':', ''));
      if (![lines[i], lines[j], lines[k]].some(l => /[\u0600-\u065f\u066a-\u06ff]{3}/.test(l) && l !== 'شكرا')) continue;
      assert.ok(parts.some(p => p.negated && norm(p.quote).includes(word)) || unread.some(u => norm(u).includes(word)), text);
    }
});

check('where a room does not open is no refusal of the room beside it', () => {
  const home = 'فيلا دورين على ارض ٤٠٠ متر الشارع شمالي، ٥ غرف نوم ومجلس وصالة ومطبخ ومسبح وحديقة وحوش';
  for (const said of ['المطبخ: غير مفتوح على الصالة', 'المسبح: خلفي وغير مكشوف للشارع', 'المطبخ: ما يطل على المجلس', 'المجلس: ما يفتح على الصالة', 'الصالة - مو مفتوحة على المطبخ', 'المسبح\nما ينشاف من الشارع'])
    for (const join of ['. ', '\n', '،\n']) {
      const text = home + join + said;
      assert.ok(!ids(text).includes('clash'), text);
      assert.ok(!saidParts(text).parts.some(p => p.negated), text);
    }
  // «ما نبي مسبح في الحوش» still refuses the pool
  assert.equal(read('فيلا دورين. ما نبي مسبح في الحوش', 'مسبح'), 'no');
});

// The ninth independent look (29 December).
const inSight = (text, name) => saidParts(text).unread.some(line => line.includes(name));
const seen = (text, name) => inSight(text, name) || saidParts(text).parts.some(p => p.quote.includes(name));
check('whatever follows the «لا» under a name, the name is refused and what comes next is still wished for', () => {
  const answers = ['لا ما نبي', 'لا مو لازم', 'لا شكرا ما نحتاجه', 'مافي داعي', 'ما له داعي', 'الغوه', 'مستغنين عنه', 'خلاص ما نبيه', 'ما ابغاه', 'ما ودنا فيه', 'اكيد لا', 'لا حاليا', 'ما نحتاجه الحين'];
  for (const name of ['الملحق', 'ملحق', 'القبو', 'مسبح']) for (const answer of answers) for (const gap of ['\n', '\n\n']) {
    const text = 'فيلا دورين ٥ غرف نوم' + gap + name + '\n' + answer + gap + 'حديقة كبيرة\nمجلس نساء\nالمطبخ مفتوح';
    assert.equal(read(text, name), 'no', text);
    for (const wish of ['حديقة', 'مجلس نساء', 'المطبخ']) assert.equal(read(text, wish), 'yes', wish + ' in ' + text);
    assert.ok(!ids(text).includes('annexPlace') && !ids(text).includes('clash'), text);
  }
});

check('one refusal of two names refuses both, and one of a longer phrase is shown whole', () => {
  for (const [a, b] of [['مسبح', 'ملحق'], ['المصعد', 'القبو'], ['قبو', 'مسبح']]) for (const answer of [' ما نبيهم', '\nما نبيهم', ': لا', ' ما نحتاجهم', '\nلا نريدهم']) {
    const text = 'بيت دورين\nصالة\n' + a + ' و' + b + answer + '\nغرفة خادمة\nحديقة';
    for (const name of [a, b]) assert.ok(read(text, name) === 'no' || inSight(text, name), name + ' in ' + text);
    for (const wish of ['غرفة خادمة', 'حديقة', 'صالة']) assert.equal(read(text, wish), 'yes', wish + ' in ' + text);
  }
  for (const [first, name, answer] of [['موضوع القبو', 'القبو', 'ما نبيه'], ['بالنسبة للمسبح', 'مسبح', 'مستغنين عنه'], ['المسبح والملحق والقبو', 'القبو', 'ما نبيهم']]) {
    const text = 'فيلا دورين\n' + first + '\n' + answer + '\nالحديقة كبيرة\nغرفة سائق';
    assert.ok(read(text, name) === 'no' || inSight(text, name), text);
    for (const wish of ['الحديقة', 'غرفة سائق']) assert.equal(read(text, wish), 'yes', wish + ' in ' + text);
  }
});

check('two things on one line keep each its own answer', () => {
  const yes = ['نعم', 'مطلوب', 'ضروري', 'نبيه'], no = ['لا', 'ما نبيه', 'غير مطلوب', 'مو ضروري', 'لا شكرا'];
  const lines = [(a, x, b, y) => `${a} ${x} و${b} ${y}`, (a, x, b, y) => `${a}: ${x} و${b}: ${y}`, (a, x, b, y) => `${a} ${x}، ${b} ${y}`, (a, x, b, y) => `${a} ${x} / ${b} ${y}`, (a, x, b, y) => `${a} ${x} بس ${b} ${y}`, (a, x, b, y) => `${a}: ${x}\n${b}: ${y}`];
  for (const line of lines) for (const [a, b] of [['المصعد', 'الملحق'], ['مسبح', 'قبو'], ['القبو', 'الحديقة']]) for (const x of [...yes, ...no]) for (const y of [...yes, ...no]) {
    const text = 'فيلا دورين\n' + line(a, x, b, y), of = name => saidParts(text).parts.filter(p => p.name.includes(name));
    for (const [name, said] of [[a, x], [b, y]]) { assert.equal(of(name).length, 1, name + ' in ' + text); assert.equal(of(name)[0].negated, no.includes(said), name + ' in ' + text); }
  }
  assert.deepEqual(saidParts('فيلا بدون مسبح ولا قبو').parts.filter(p => p.negated).length > 0 && read('فيلا بدون مسبح ولا قبو', 'قبو'), 'no');
});

check('how a room is to be, or what it must not lie beside, is no refusal of a room', () => {
  const whole = 'فيلا دورين على ارض ٤٠٠ متر، الشارع شمالي، ٥ غرف نوم ومجلس وصالة ومطبخ\n';
  for (const line of ['المجلس: مو جنب الصالة', 'غرف النوم: ما تكون فوق المجلس', 'المطبخ: مو مفتوح على المجلس', 'المجلس\nما يكون مقابل الصالة', 'المطبخ - لا يكون ملاصق للمجلس', 'الصالة ما تكون ضيقة', 'المجلس مو مظلم', 'المطبخ لا يكون صغير', 'الصالة\nما تكون مظلمة', 'المجلس ما ينشاف من الصالة', 'المطبخ ما نبيه مفتوح', 'المطبخ\nما نبيه مفتوح']) {
    const text = whole + line;
    assert.ok(!saidParts(text).parts.some(p => p.negated), text); assert.ok(!ids(text).includes('clash'), text);
  }
  // a reason beside the refusal does not undo it, and a thing not decided is asked about
  for (const line of ['القبو ما نبيه لان فيه مشاكل', 'القبو لا لانه مكلف', 'القبو ما نبيه خلاص شكرا', 'القبو مو ضروري في هالمرحلة', 'القبو ما يستاهل']) assert.equal(read('فيلا دورين\n' + line, 'القبو'), 'no', line);
  for (const line of ['القبو ما قررنا', 'القبو: ما قررنا', 'القبو ما اتفقنا عليه']) assert.ok(inSight('فيلا دورين\n' + line, 'القبو') && read('فيلا دورين\n' + line, 'القبو') === 'unsure', line);
  for (const line of ['المصعد ما فيه شك', 'المصعد ما نستغني عنه', 'المصعد لا تلغونه', 'مصعد ولا يوجد مخطط']) assert.equal(read('فيلا دورين\n' + line, 'مصعد'), 'yes', line);
});

check('a line of talk under a wish does not refuse the wish', () => {
  const wishes = ['مجلس رجال', 'صالة عائلية', '٥ غرف نوم', 'مصعد', 'ملحق علوي'];
  for (const talk of ['ما نبي زحمة', 'ما نبي نتاخر', 'مو مهم الشكل', 'ممنوع الاختلاط', 'ما نحتاج مساعدة', 'ما نبي مخطط قديم', 'ما نبي غيرها', 'ما عندي خرايط', 'ما قررنا اللون', 'ما ندري كم التكلفة'])
    for (let at = 1; at <= wishes.length; at++) {
      const text = ['نبي فيلا دورين في الرياض', ...wishes.slice(0, at), talk, ...wishes.slice(at)].join('\n');
      assert.ok(!wishes.some(wish => read(text, wish) === 'no'), text);
      for (const wish of wishes) assert.ok(read(text, wish) === 'yes' || inSight(text, wish), wish + ' in ' + text);
      assert.ok(!ids(text).includes('clash'), text);
    }
});

check('«رقم 1:» and «بند 1» count lines, a thumb down refuses, and a courtesy ends no list', () => {
  for (const mark of ['رقم ', 'بند ', 'نقطة ']) {
    const text = 'فيلا دورين\nما نبي:\n' + ['مسبح', 'قبو', 'مصعد'].map((x, i) => mark + (i + 1) + ': ' + x).join('\n') + '\n\nالمطلوب:\nحديقة';
    for (const name of ['مسبح', 'قبو', 'مصعد']) assert.equal(read(text, name), 'no', text);
    assert.equal(read(text, 'حديقة'), 'yes', text);
  }
  for (const down of ['👎 مسبح', 'مسبح 👎', '👎🏽 مسبح']) assert.equal(read('فيلا دورين\nمجلس\n' + down, 'مسبح'), 'no', down);
  for (const aside of ['لو سمحتوا', 'اذا يمدي', 'ما يكون كبير']) assert.equal(read('فيلا دورين\nما نبي:\nمسبح\n' + aside + '\nقبو', 'قبو'), 'no', aside);
});

check('«او» after a refusal refuses both', () => {
  for (const no of ['بدون', 'ما نبي', 'لا نريد', 'ما نحتاج', 'لا يوجد', 'ممنوع']) for (const or of ['او', 'أو', 'ولا', 'و']) {
    const text = `فيلا دورين ٥ غرف نوم ومجلس. ${no} قبو ${or}${or === 'و' ? '' : ' '}مسبح ${or}${or === 'و' ? '' : ' '}ملحق.`;
    for (const name of ['قبو', 'مسبح', 'ملحق']) assert.equal(read(text, name), 'no', name + ' in ' + text);
  }
});

check('a building named in general with a word nobody here knows is not taken for flats', () => {
  const size = '، المبنى ٢٠ في ٢٥ متر، الشارع شمالي', draw = text => { try { return apartmentFromBrief(text + size, {}, { fields: false }); } catch { return null; } };
  for (const use of ['ملحمة', 'حلويات', 'بقالة', 'مستودعات', 'مغسلة ملابس', 'محامي', 'ستائر', 'بناشر']) for (const kind of ['مبنى', 'بناية'])
    for (const put of [`٣ ادوار، اول دور ${use} والثاني والثالث كل دور شقتين`, `٣ ادوار، كل دور شقتين الا الارضي ${use}`, `٣ ادوار، الدور الاول ${use} والدورين اللي فوق كل دور شقتين`, `٣ ادوار كل دور شقتين والدور الارضي حق ${use}`, `٣ ادوار، كل دور شقتين، الطابق السفلي ${use}`,
      `٣ ادوار كل دور شقتين ونبي نفتح ${use} في الارضي`, `٣ ادوار كل دور شقتين مع ${use} في الواجهة`, `للسكن و${use} ٣ ادوار كل دور شقتين`]) assert.equal(draw(kind + ' ' + put), null, kind + ' ' + put);
  for (const text of ['مبنى ٣ ادوار كل دور شقتين للايجار الشهري', 'مبنى ٣ ادوار كل دور شقتين لي ولاخوي', 'بناية ٣ ادوار كل دور شقتين متقابلتين والمدخل بالوسط', 'مبنى ٣ ادوار كل دور شقتين نبيه اقتصادي وسريع التنفيذ', 'مبنى ٣ ادوار كل دور شقتين وخزان ماء وعداد كهرباء لكل شقة'])
    assert.ok(draw(text), text);
});

// The tenth independent look (30 December).
const HOME = ['نبي فيلا دورين على ارض ٤٠٠ متر الشارع شمالي وفيها ٥ غرف نوم ومجلس\n', 'فيلا دورين ٥ غرف نوم ومجلس وصالة. ', 'ابغى بيت دورين فيه حديقة ومواقف، '];
check('one answer in the plural is of every name before it; a bare one after two names is shown whole', () => {
  const names = [['الملحق', 'المسبح'], ['القبو', 'الملحق'], ['المصعد', 'القبو'], ['المسبح', 'المصعد', 'الملحق']];
  for (const no of ['ما نبيهم', 'ما نبيهم الحين', 'ما لهم داعي', 'مو لازمين', 'مو ضروريين', 'غير مطلوبين', 'ملغيين', 'لا نحتاجهما', 'كنسلوهم'])
    for (const of of names) for (const join of [' ', ': ', '، ']) for (const home of HOME) {
      const text = home + of.join(' و') + join + no;
      for (const name of of) assert.equal(read(text, name), 'no', name + ' in ' + text);
      for (const kept of ['غرف نوم', 'مجلس', 'حديقة', 'مواقف']) if (home.includes(kept)) assert.equal(read(text, kept), 'yes', kept + ' in ' + text);
      assert.ok(!ids(text).includes('annexPlace') && !ids(text).includes('clash'), text);
    }
  assert.ok(inSight('فيلا دورين\nالمسبح، القبو والملحق ما نبيهم', 'المسبح، القبو والملحق ما نبيهم'));
  for (const text of ['فيلا دورين\nالمسبح، الملحق، القبو ما نبيهم', 'فيلا دورين\nاما الملحق والقبو والمسبح فما نحتاجهم'])
    for (const name of ['المسبح', 'الملحق', 'القبو']) assert.equal(read(text, name), 'no', name + ' in ' + text);
  for (const no of ['لا', 'ما نبي', 'مو ضروري']) assert.ok(inSight('فيلا دورين\nالمسبح والملحق ' + no, 'المسبح والملحق ' + no), no);
  assert.equal(read('فيلا دورين\nنبي المصعد والقبو لا', 'المصعد'), 'yes'); assert.equal(read('فيلا دورين\nنبي المصعد والقبو لا', 'القبو'), 'no');
});

check('in «name: answer» the answer is of the name before the colon, whatever stands between the pairs', () => {
  const pairs = [['القبو', 'لا'], ['المسبح', 'لا'], ['الملحق', 'لا'], ['المصعد', 'نعم'], ['الحديقة', 'نعم'], ['المجلس', 'نعم']];
  for (const between of [' ', ' / ', ' | ', ' • ', '\t', '، ', ' - ', '. ', ' + ']) for (const colon of [': ', ':', ' : ']) for (let turn = 0; turn < pairs.length; turn++) {
    const form = [...pairs.slice(turn), ...pairs.slice(0, turn)], text = 'فيلا دورين' + between + form.map(([name, answer]) => name + colon + answer).join(between) + between + 'غرف النوم' + colon + '٥';
    for (const [name, answer] of pairs) assert.equal(read(text, name), answer === 'لا' ? 'no' : 'yes', name + ' in ' + text);
    assert.equal(read(text, 'غرف النوم'), 'yes', text); assert.ok(!ids(text).includes('annexPlace') && !ids(text).includes('clash'), text);
  }
});

check('a whole refusal stays one when its reason follows, with a comma or none; «ما نبيه مكلف» is shown and asks nothing', () => {
  const why = ['مكلف', 'غالي', 'يكلف كثير', 'يزعجنا', 'يكشف على الجيران', 'يضيق البيت', 'ياخذ مساحة', 'البيت صغير', 'ارضنا صغيرة', 'تكلفته عالية', 'ما عندنا ميزانية', 'عندنا واحد قديم', 'لانه ما يناسبنا'];
  for (const no of ['لا نحتاجه', 'ما نحتاجه', 'غير مطلوب', 'ماله داعي', 'ما اله داعي', 'ما له لزمة', 'مو لازم', 'مو ضروري']) for (const reason of why) for (const name of ['الملحق', 'ملحق'])
    for (const join of [' ', ': ']) for (const comma of [' ', '، ']) {
      const text = HOME[0] + name + join + no + comma + reason + '\nصالة ومطبخ';
      assert.equal(read(text, name), 'no', text); assert.equal(read(text, 'مطبخ'), 'yes', text); assert.ok(!ids(text).includes('annexPlace'), text);
    }
  for (const text of ['الملحق ما نبيه مكلف', 'الملحق\nما نبيه مكلف', 'الملحق ما نبيه يضيق الحوش', 'الملحق: لا ياخذ مساحة', 'الملحق\nلا، غالي', 'ملحق ومسبح\nغير مطلوب\nحديقة\nمواقف سيارتين'])
    assert.ok(!ids(HOME[0] + text).includes('annexPlace') && (read(HOME[0] + text, 'لحق') !== 'yes' || /لا ياخذ|\nغير مطلوب/.test(text)), text);
  // how it is to be is no reason against it
  for (const how of ['المطبخ ما نبيه مفتوح', 'المجلس مو لازم كبير', 'الملحق مو لازم يكون كبير', 'مجلس بدون عمدان', 'مطبخ بدون جزيرة', 'الدرج مو مكلف', 'صالة مو ضيقة', 'الصالة بدون تكلف', 'الصالة\nبدون تكلف', 'المجلس: بلا تكلف'])
    assert.equal(read('فيلا دورين\n' + how, how.split(/[ :\n]/)[0]), 'yes', how);
  // what he cannot do without, and what he does not mind
  for (const wish of ['المصعد ما نقدر بدونه', 'المصعد ما نقدر نستغني عنه', 'المصعد ضروري ما نقدر بدونه', 'ما ينفع بدون مصعد', 'لا اعتراض على مصعد']) assert.equal(read('فيلا دورين\n' + wish, 'مصعد'), 'yes', wish);
  for (const no of ['المسبح انسوه', 'والمسبح انسوه', 'المسبح شيلوه']) assert.equal(read('فيلا دورين\nمجلس\n' + no, 'المسبح'), 'no', no);
});

// The eleventh independent look (30 December).
check('a line that ends in a colon is a heading: the figure under it stays with its room', () => {
  for (const head of ['المطلوب:', 'الدور الاول:', 'المواصفات:', 'المطلوب :']) for (const room of ['٥ غرف نوم', '4 غرف نوم', 'خمس غرف نوم', '٣ حمامات']) for (const said of ['وحدة ماستر', 'رئيسية وثلاث عادية', 'كبيرة']) for (const colon of [': ', ' : ']) {
    const text = 'فيلا دورين على ارض ٤٠٠ متر الشارع شمالي\n' + head + '\n' + room + colon + said, of = saidParts(text).parts.filter(p => p.quote.includes(room.split(' ')[1]));
    assert.ok(of.length && of.every(p => !p.negated && p.quote.startsWith(room)), text);
  }
  assert.ok(!ids('فيلا دورين الشارع شمالي ٥ غرف نوم\nالمواصفات:\n٤٠٠ متر الارض: مستطيلة').includes('dimensionScope'));
});

check('in a one-line form a room’s own «بدون …» ends with its field, whatever parts the fields', () => {
  for (const between of [' / ', ' | ', ' • ', '\t', ' ', ' - ', '، ', '. ', '\n']) for (const [field, no] of [['السطح', 'ملحق'], ['الحوش', 'مسبح'], ['الدور الارضي', 'غرف نوم'], ['غرفة الشغالة', 'حمام'], ['الصالة', 'درج']])
    for (const without of ['بدون', 'ما نبي', 'لا يوجد', 'بلا', 'ما فيه', 'من غير']) for (const [next, answer] of [['المطبخ', 'مغلق'], ['المجلس', 'كبير'], ['الحديقة', 'نعم']]) {
      const text = 'فيلا دورين على ارض ٤٠٠ متر الشارع شمالي' + between + field + ': ' + without + ' ' + no + between + next + ': ' + answer;
      assert.equal(read(text, no), 'no', no + ' in ' + text); assert.equal(read(text, next), 'yes', next + ' in ' + text);
      assert.ok(!ids(text).includes('annexPlace') && !ids(text).includes('clash'), text);
    }
  for (const between of [' / ', ' | ', '\n', '، ']) assert.equal(read('فيلا' + between + 'المجلس: مستقل عن الصالة' + between + 'المصعد: لا', 'الصالة'), 'yes', between);
  for (const text of ['فيلا دورين\nالصالة: بدون درج\nالدرج: رخام', 'فيلا دورين\nالمجلس: بدون مغاسل\nالمغاسل: جنب المقلط']) assert.ok(!ids(text).includes('clash'), text);
  assert.ok(ids('فيلا دورين\nبدون درج\nالدرج: رخام').includes('clash'));
});

check('an answer in the plural takes no wish of a list with it, and asks nothing false', () => {
  for (const no of ['مو مهمين', 'ما نبيهم', 'ما لهم داعي', 'غير مطلوبين']) for (const mark of ['، ', ', ', ' - ']) {
    const text = 'فيلا دورين على ارض ٤٠٠ متر الشارع شمالي\nغرفة نوم رئيسية' + mark + '٣ غرف اطفال' + mark + 'صالة' + mark + 'مسبح وقبو ' + no + '. الصالة كبيرة';
    for (const name of ['غرفة نوم رئيسية', '٣ غرف اطفال', 'الصالة']) assert.equal(read(text, name), 'yes', name + ' in ' + text);
    for (const name of ['مسبح', 'قبو']) assert.equal(read(text, name), 'no', name + ' in ' + text);
    const all = 'فيلا دورين على ارض ٤٠٠ متر الشارع شمالي. المجلس' + mark + 'الصالة' + mark + 'المسبح والقبو ' + no + '. المجلس كبير';
    assert.ok(inSight(all, 'المسبح والقبو ' + no) && !ids(all).includes('clash') && read(all, 'المجلس كبير') === 'yes', all);
  }
  for (const text of ['فيلا دورين. الصالة والمطبخ مفتوحين، المسبح مو مهم', 'فيلا دورين. المجلس والصالة مهمين، المسبح مو مهم', 'فيلا دورين مجلس، صالة، مطبخ، والمسبح مو مهم. المجلس كبير', 'فيلا دورين المجلس والصالة ما ابي بينهم جدار']) {
    assert.ok(!saidParts(text).parts.some(p => p.negated && /صال|مجلس|مطبخ/.test(p.quote)) && !ids(text).includes('clash'), text);
  }
});

check('an answer in the plural in words nobody here is sure of is shown with every name it is of', () => {
  for (const no of ['مش عايزينهم', 'مش عاوزينهم', 'بلاش منهم', 'ما بدنا ياهم', 'ما بدي ياهم', 'نستغني عنهم']) for (const [one, two] of [['المسبح', 'القبو'], ['الملحق', 'القبو']]) {
    const text = 'فيلا دورين ٥ غرف نوم\n' + one + ' و' + two + ' ' + no;
    assert.ok(read(text, one) === 'no' && read(text, two) === 'no' || inSight(text, one + ' و' + two + ' ' + no), text);
    assert.ok(!ids(text).includes('annexPlace'), text); assert.equal(read(text, 'غرف نوم'), 'yes', text);
  }
  for (const no of ['مالهمش لازمة', 'مالهم داعي', 'ماهم مهمين']) for (const name of ['المسبح', 'القبو']) assert.equal(read('فيلا دورين\nالمسبح والقبو ' + no, name), 'no', no);
  for (const text of ['فيلا دورين ارض غير منتظمة ٤٠٠ متر', 'فيلا الشارع غير نافذ', 'فيلا ٣ أدوار غير الأرضي']) assert.ok(saidParts(text).parts.some(p => p.quote === text.replace(/^فيلا (?:دورين )?/, '')), text);
});

// The twelfth independent look (30 December).
check('the whole name before a colon opens its field: its figure, its answer and its refusal stay where he put them', () => {
  const plan = 'فيلا دورين على ارض ٤٠٠ متر الشارع شمالي\n';
  for (const head of ['المطلوب: ', 'الملاحظات: ', 'الدور الاول: ', 'المواصفات : ']) for (const [name, answer] of [['غرف النوم', '٤'], ['غرفة الخادمة', 'لا'], ['صالة الطعام', 'غير مطلوبة'], ['مواقف السيارات', '٢'], ['غرف نوم', '٤']]) {
    const of = saidParts(plan + head + name + ': ' + answer).parts.filter(p => p.quote.includes(name.split(' ')[1]));
    assert.ok(of.length === 1 && of[0].quote === name + ': ' + answer && of[0].negated === (/^(?:لا|غير)/u.test(answer)), head + name + ': ' + answer);
  }
  assert.deepEqual(['المجلس: ٥×٦', 'صالة: ٦×٧'].map(q => saidParts('فيلا المجلس: ٥×٦ صالة: ٦×٧').parts.some(p => p.quote === q)), [true, true]);
  for (const text of ['فيلا دورين على شارع شمالي\nمساحة الارض: ٤٠٠ مواقف: ٢', 'فيلا الشارع: شمالي الارض: ٢٠ في ٢٥ ادوار: دورين']) assert.ok(!ids(text).includes('dimensionScope') && !ids(text).includes('clash') && !ids(text).includes('villaLevels'), text);
  for (const no of ['بدون', 'ما نبي', 'لا يوجد', 'لا نريد', 'ما فيه']) for (const [name, next, answer] of [['الملحق', 'غرف النوم', '٥'], ['المسبح', 'صالة الطعام', '٤×٥'], ['القبو', 'غرفة الخادمة', 'نعم'], ['المصعد', 'غرفة السائق', 'عند البوابة']]) {
    const text = plan + name + ': ' + no + ' ' + next + ': ' + answer + ' الواجهة: حجر';
    assert.equal(read(text, name), 'no', text); assert.equal(read(text, next), 'yes', text); assert.ok(!ids(text).includes('annexPlace'), text);
  }
  for (const between of [' / ', ' | ', ' • ', '\t', ' ', ' - ', '، ']) for (const [name, no] of [['المصعد', 'مو ضروري'], ['المصعد', 'غير مطلوب'], ['المسبح', 'ما نبيه']]) {
    const text = plan + '٤ غرف نوم' + between + name + ' ' + no + between + 'الصالة: واسعة' + between + 'الحمامات: ٥';
    assert.equal(read(text, name), 'no', text); assert.equal(read(text, 'الصالة'), 'yes', text);
  }
});

check('thousands of forms put together at random: no wish is refused, no refusal is wished, no name is cut', () => {
  let seed = 13; const rnd = () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let x = Math.imul(seed ^ seed >>> 15, 1 | seed); x = x + Math.imul(x ^ x >>> 7, 61 | x) ^ x; return ((x ^ x >>> 14) >>> 0) / 4294967296; }, pick = a => a[Math.floor(rnd() * a.length)];
  const NOS = ['لا', 'بدون', 'ما نبي', 'غير مطلوب', 'مو ضروري', 'لا يوجد', 'ما نحتاجه', 'ملغي', 'ما نبيه'], YES = ['نعم', 'ايه', 'مطلوب', 'ضروري', 'موجود'], SIZE = ['٥×٦', '4×5', '٦ في ٧', '٥ × ٦ متر', '30 متر'];
  const pool = [[['المجلس', 'مجلس الرجال', 'مجلس'], [...SIZE, 'كبير', 'مستقل', 'قريب من المدخل', 'فيه مغاسل']], [['الصالة', 'صالة'], [...SIZE, 'واسعة', 'جنب الدرج']], [['صالة الطعام', 'المقلط'], [...SIZE, ...YES, ...NOS]], [['المطبخ', 'مطبخ'], ['مغلق', 'بابه من الحوش', '4×5']],
    [['غرفة الخادمة', 'غرفة السائق'], [...YES, ...NOS]], [['المسبح', 'مسبح'], [...YES, ...NOS, 'صغير']], [['القبو', 'قبو'], [...YES, ...NOS]], [['المصعد', 'مصعد'], [...YES, ...NOS]], [['الملحق', 'ملحق'], [...YES, ...NOS, 'على السطح']], [['غرف النوم', 'عدد غرف النوم', 'غرف نوم'], ['٥', '4', 'خمس']], [['الحمامات', 'حمامات'], ['٤', '3']], [['مواقف السيارات', 'المواقف'], ['٢', 'سيارتين']], [['الواجهة'], ['مودرن', 'حجر']]];
  for (let n = 0; n < 2500; n++) {
    const between = pick([' ', ' / ', ' | ', '، ', '\n', ' - ', '. ', ' • ', '\t', '؛ ']), colon = pick([': ', ':', ' : ']), left = [...pool];
    let text = pick(['فيلا دورين', 'فيلا دورين على ارض ٤٠٠ متر الشارع شمالي']) + pick([between, between, '\nالمطلوب' + colon, '\nالمواصفات:\n']); const fields = [];
    for (let i = 0, many = 3 + Math.floor(rnd() * 5); i < many; i++) { const [names, answers] = left.splice(Math.floor(rnd() * left.length), 1)[0], name = pick(names), answer = pick(answers), from = text.length + (i ? between.length : 0); text += (i ? between : '') + name + colon + answer; fields.push([name, from, NOS.includes(answer)]); }
    const { parts, unread } = saidParts(text);
    for (const [name, from, no] of fields) {
      const of = parts.filter(p => p.start < from + name.length && p.end > from);
      if (!of.length) { assert.ok(unread.some(u => u.includes(name)), name + ' lost in ' + text); continue; }
      assert.ok(of.some(p => p.negated === no) && !of.some(p => p.start > from && p.start < from + name.length && !name.startsWith('عدد')), name + ' in ' + text);
    }
    assert.ok(!ids(text).includes('clash'), text);
  }
});

check('a room without a thing of its own is no clash with the house, and a statement ends the names before a plural answer', () => {
  const plan = 'فيلا دورين على ارض ٤٠٠ متر الشارع شمالي';
  for (const between of ['\n', '، ', ' - ', ' / ', ' | ', '\t']) for (const room of ['غرفة الخادمة', 'مدخل الضيوف', 'المجلس', 'صالة علوية', 'مكتب']) for (const [no, other] of [['حمام', 'الحمامات: لكل غرفة حمام'], ['درج', 'الدرج: رخام'], ['حمام', 'غرفة نوم رئيسية: مع حمام']])
    assert.ok(!ids(plan + between + room + ': بدون ' + no + between + other).includes('clash'), room + ': بدون ' + no + between + other);
  for (const text of ['الصالة: بدون مصعد\nنبي مصعد للوالدة', 'المواقف: بدون قبو\nقبو كامل', 'المرافق: بدون حديقة\nالحديقة كبيرة']) assert.ok(ids(plan + '\n' + text).includes('clash'), text);
  const home = plan + ' ٥ غرف نوم ومجلس وصالة ومطبخ. ';
  for (const said of ['المجلس والصالة كبار', 'المجلس والصالة واسعين', 'المطبخ والصالة مفتوحين', 'المجلس كبير', 'المجلس ضروري']) for (const no of ['ما نبيهم', 'مو ضروريين', 'ما لهم داعي', 'كلهم ما نبيهم', '، الاثنين ما نبيهم']) for (const two of ['المسبح والقبو', 'المسبح والملحق', 'المسبح / القبو']) {
    const text = home + said + (two.includes('/') ? '. ' : ' و') + two + (no.startsWith('،') ? '' : ' ') + no;
    assert.ok(!saidParts(text).parts.some(p => p.negated && /صال|مجلس|مطبخ/u.test(p.quote)) && !ids(text).includes('clash') && !ids(text).includes('annexPlace'), text);
    for (const name of two.split(/ و| \/ /u)) assert.equal(read(text, name), 'no', name + ' in ' + text);
  }
});

check('one refusal after two names parted by a slash is of both, and a longer row is shown whole', () => {
  for (const between of [' / ', '/']) for (const [one, two] of [['المسبح', 'القبو'], ['مسبح', 'قبو'], ['الملحق', 'المصعد'], ['الحديقة', 'المسبح']]) for (const no of ['لا', 'غير مطلوب', 'ما نبي', 'بدون']) for (const head of ['', 'المطلوب: ']) {
    const text = 'فيلا دورين على ارض ٤٠٠ متر الشارع شمالي\n' + head + one + between + two + ': ' + no + '\nالصالة: واسعة';
    for (const name of [one, two]) assert.equal(read(text, name), 'no', name + ' in ' + text);
  }
  for (const text of ['فيلا دورين\nالمسبح / القبو / المصعد: لا', 'فيلا دورين\nالمجلس: ٥×٦ / المسبح / القبو: لا / الصالة: واسعة']) {
    const { parts, unread } = saidParts(text);
    assert.ok(!parts.some(p => /مسبح|قبو|مصعد/u.test(p.quote)) && unread.some(u => /المسبح \/ القبو/u.test(u)), text);
  }
  assert.ok(saidParts('عمارة ٤ ادوار\nالغرف/الدور: 16').parts.some(p => p.quote === 'الغرف/الدور: 16'));
  assert.equal(read('فيلا دورين / مجلس / صالة / مسبح / قبو: لا', 'مسبح'), 'yes');
  for (const range of ['٥-٦', '5-6', '٥–٦']) assert.ok(saidParts('فيلا دورين فيها ' + range + ' غرف نوم ومجلس').parts.some(p => p.quote === range + ' غرف نوم'), range);
});

check('thousands of lists put together at random, with any mark between the items: a refusal ends with its item', () => {
  let seed = 9; const rnd = () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let x = Math.imul(seed ^ seed >>> 15, 1 | seed); x = x + Math.imul(x ^ x >>> 7, 61 | x) ^ x; return ((x ^ x >>> 14) >>> 0) / 4294967296; }, pick = a => a[Math.floor(rnd() * a.length)];
  const THINGS = { 'مسبح': 'المسبح', 'قبو': 'القبو', 'مصعد': 'المصعد', 'ملحق': 'الملحق', 'حديقة': 'الحديقة', 'مجلس نساء': 'مجلس النساء', 'غرفة خادمة': 'غرفة الخادمة', 'مكتب': 'المكتب', 'مصلى': 'المصلى', 'سينما': 'السينما' };
  const NOS = [a => 'بدون ' + a, a => 'ما نبي ' + a, (a, b) => b + ' غير مطلوب', (a, b) => b + ' مو ضروري', (a, b) => b + ' ما نبيه', a => 'لا نريد ' + a, a => 'بلا ' + a], YES = [a => a, a => 'مع ' + a, a => 'نبي ' + a, (a, b) => b + ' ضروري', a => a + ' كبير', (a, b) => b + ' جنب الدرج', a => a + ' ٤×٥'];
  const REST = ['مجلس وصالة', 'مجلس رجال ومقلط', 'صالة عائلية', 'المطبخ مغلق', '٥ غرف نوم', '٤ حمامات', 'مواقف سيارتين', 'واجهة مودرن'];
  for (let n = 0; n < 3000; n++) {
    const between = pick([' / ', '/', ' | ', '|', '، ', '،', '\n', ' - ', ' -', ' – ', ' — ', '. ', ' • ', '•', ' * ', '\n• ', '\n- ', ' + ', '؛ ']), keys = Object.keys(THINGS), rest = [...REST], items = [];
    for (let i = 0, many = 3 + Math.floor(rnd() * 6); i < many; i++) {
      if (rnd() < 0.35 && rest.length) { const one = rest.splice(Math.floor(rnd() * rest.length), 1)[0]; items.push([one, one, false]); continue; }
      const a = keys.splice(Math.floor(rnd() * keys.length), 1)[0], b = THINGS[a], no = rnd() < 0.5, said = pick(no ? NOS : YES)(a, b); items.push([said, said.includes(b) ? b : a, no]);
    }
    let text = pick(['فيلا دورين', 'فيلا دورين على ارض ٤٠٠ متر الشارع شمالي']); const at = items.map(([said, name]) => { text += between; const from = text.length + said.indexOf(name); text += said; return from; });
    const { parts, unread } = saidParts(text);
    items.forEach(([said, name, no], i) => {
      const of = parts.filter(p => p.start < at[i] + name.length && p.end > at[i]);
      assert.ok(of.length ? of.every(p => p.negated === no) : unread.some(u => u.includes(name)), said + ' in ' + text);
    });
    assert.ok(!ids(text).includes('clash'), text);
  }
});

check('nothing typed throws, whatever words, marks and figures stand together or first', () => {
  for (const text of ['-5 غرف نوم\n-مجلس رجال\n-صالة', '–٥ غرف نوم ومجلس وصالة', '-1 فيلا دورين\n-2 خمس غرف نوم', '-5', '-٢٠ في ٢٥', ':لو/', '/', '-٦→', 'فيلا دورين\n-5 غرف نوم وبدون ملحق\n-مجلس']) { saidParts(text); reviewBrief(text); }
  let seed = 3; const rnd = () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let x = Math.imul(seed ^ seed >>> 15, 1 | seed); x = x + Math.imul(x ^ x >>> 7, 61 | x) ^ x; return ((x ^ x >>> 14) >>> 0) / 4294967296; }, pick = a => a[Math.floor(rnd() * a.length)];
  const words = 'فيلا,دورين,ارض,٤٠٠,متر,٢٠,5,٥×٦,غرف,نوم,غرفة,السائق,مجلس,النساء,المسبح,قبو,القبو,ملحق,بدون,ما نبي,ما نبيهم,لا,غير,مطلوب,و,او,مع,الشارع,شمالي,كبير,نعم,عدد,دور,❌,المطلوب,مستغنين,عن,بس,لان,البيت,1,2'.split(',');
  const marks = [' ', ' ', ' ', '\n', '، ', '-', ' -', ' - ', '–', '/', ' / ', '|', '•', '\n-', '\n1- ', ': ', ':', '. ', '*', '(', ')', '؟ ', '!', ' + ', '\n\n', ' & ', '→', '"', '…'];
  for (let n = 0; n < 3000; n++) { let text = rnd() < 0.3 ? pick(marks) : ''; for (let i = 0, many = 1 + Math.floor(rnd() * 16); i < many; i++) text += pick(words) + pick(marks); saidParts(text); }
  // and every description cut after each of its words, or begun at each of them
  const texts = ['flats', 'home', 'work'].flatMap(name => fs.readFileSync(new URL('../reading/corpus/' + name + '.jsonl', import.meta.url), 'utf8').split('\n').filter(Boolean).map(line => JSON.parse(line).text)).filter((x, n) => n % 6 === 0);
  assert.ok(texts.length > 40);
  for (const whole of [...texts, 'نبي درج بس من غير زخارف', 'بس مو المجلس ولا القبو', 'نبي مسبح بس مو ضروري الحين', 'المسبح مهم بس ما نبيه كبير ولا على الشارع']) {
    const w = whole.split(/(?<=\s)/u).slice(0, 60);
    for (let i = 1; i < w.length; i++) { saidParts(w.slice(Math.max(0, i - 9), i).join('')); saidParts(w.slice(i, i + 5).join('')); }
  }
});

check('a size typed with a dash or a slash stays with its name, and a range with what it counts', () => {
  const quote = (text, name) => saidParts(text).parts.find(p => p.quote.includes(name))?.quote;
  for (const size of ['20-25', '٢٠-٢٥', '20/25', '20 / 25', '٢٠–٢٥']) {
    assert.equal(quote('نبي فيلا دورين ارض ' + size + ' شارع شمالي 5 غرف نوم ومجلس', 'ارض'), 'ارض ' + size);
    assert.ok(!ids('نبي فيلا دورين ارض ' + size + ' شارع شمالي 5 غرف نوم ومجلس').includes('dimensionScope'), size);
    assert.equal(quote('عندي ارض ' + size + ' وابي فيلا', 'ارض'), 'ارض ' + size);
  }
  assert.equal(quote('فيلا المجلس ٥-٦ الصالة ٦-٧', 'المجلس'), 'المجلس ٥-٦');
  assert.equal(quote('فيلا ارض ٤٠٠ متر ٥-٦ غرف نوم و٣-٤ حمامات', 'غرف'), '٥-٦ غرف نوم');
  for (const [name, value] of [['الادوار', '٢'], ['غرف النوم', '٥'], ['المجلس', '٥×٦'], ['المطبخ', '٤ في ٥ متر']]) for (const between of [' / ', ' | ', ' - ', ' • ', ': '])
    assert.ok(quote('فيلا\n' + name + between + value + '\nالقبو / لا', name).includes(value), name + between + value);
});

check('one refusal over names that a mark joins never leaves one of them a wish', () => {
  let seed = 4; const rnd = () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let x = Math.imul(seed ^ seed >>> 15, 1 | seed); x = x + Math.imul(x ^ x >>> 7, 61 | x) ^ x; return ((x ^ x >>> 14) >>> 0) / 4294967296; }, pick = a => a[Math.floor(rnd() * a.length)];
  const THINGS = { 'مسبح': 'المسبح', 'قبو': 'القبو', 'مصعد': 'المصعد', 'ملحق': 'الملحق', 'غرفة سائق': 'غرفة السائق', 'سينما': 'السينما', 'مجلس نساء': 'مجلس النساء', 'مشب': 'المشب' };
  const FIRST = ['بدون', 'ما نبي', 'لا نريد', 'بلا', 'ما نحتاج', '❌', 'الغوا', 'لا', 'من غير', 'مستغنين عن', 'احذفوا'], LAST = ['غير مطلوبين', 'غير مطلوبة', 'ما نبيهم', 'مو ضروريين', 'غير مطلوب', 'لا', '❌'];
  const REST = ['٥ غرف نوم', 'مجلس رجال', 'صالة عائلية', 'مطبخ مفتوح', '٤ حمامات', 'مواقف سيارتين', 'حديقة صغيرة', 'مكتب ٤×٥'];
  for (let n = 0; n < 3000; n++) {
    const keys = Object.keys(THINGS), all = rnd() < 0.5, front = rnd() < 0.6, names = [1, 2, 3].slice(0, pick([2, 2, 3])).map(() => { const k = keys.splice(Math.floor(rnd() * keys.length), 1)[0]; return all ? THINGS[k] : k; });
    const joined = names.join(pick(['/', ' / ', '|', ' | ', ' • ', '–', ' – ', ' - ', ' -', '*', ' + ', ' و ', ' أو ', ' & '])), said = front ? pick(FIRST) + ' ' + joined : joined + ' ' + pick(LAST);
    const rest = [...REST], wishes = [1, 2, 3].map(() => rest.splice(Math.floor(rnd() * rest.length), 1)[0]), at = Math.floor(rnd() * 4), sep = pick(['، ', '\n', '. ']), own = pick(['، ', '. ', '\n']);
    const text = [[pick(['فيلا دورين على ارض ٤٠٠ متر الشارع شمالي', 'نبي فيلا دورين']), ...wishes.slice(0, at)].join(sep), said, wishes.slice(at).join(sep)].filter(Boolean).join(own), from = text.indexOf(said);
    const { parts, unread } = saidParts(text), over = (a, name) => parts.filter(p => p.start < a + name.length && p.end > a);
    for (const name of names) { const of = over(text.indexOf(name, from), name); assert.ok(of.length ? of.every(p => p.negated) : unread.some(u => u.includes(name)), name + ' in ' + text); }
    for (const wish of wishes) { const of = over(text.indexOf(wish), wish); assert.ok(of.length ? of.every(p => !p.negated) : unread.some(u => u.includes(wish)), wish + ' in ' + text); }
  }
  const { parts } = saidParts('فيلا دورين، ما نبي المسبح و القبو');
  assert.ok(parts.filter(p => /المسبح|القبو/.test(p.quote)).every(p => p.negated));
});

check('a refusal of another thing after names in a row stays that thing\'s own', () => {
  const wish = (text, ...names) => { const { parts, unread } = saidParts(text); for (const name of names) assert.ok(parts.some(p => !p.negated && p.quote.includes(name)), name + ' in ' + text + ' :: ' + unread.join(' ; ')); };
  const no = (text, name) => assert.ok(saidParts(text).parts.some(p => p.negated && p.quote.includes(name)) && !saidParts(text).parts.some(p => !p.negated && p.quote.includes(name)), name + ' in ' + text);
  for (const mark of ['، ', '/', ' / ', ' - ', ' – ', ' | ', ' • ', ' + ', ' او ', ' أو ', ' و ', ' & ']) for (const refusal of ['بدون', 'بلا', 'ما نبي', 'لا نريد', 'ما فيه']) {
    for (const lead of ['فيلا دورين على ارض ٤٠٠ متر الشارع شمالي\n', 'نبي فيلا دورين. ', '']) {
      const text = lead + ['حديقة', 'صالة', 'حوش'].join(mark) + ' ' + refusal + ' مسبح';
      wish(text, 'حديقة', 'صالة', 'حوش'); no(text, 'مسبح');
    }
  }
  for (const mark of ['، ', '/', ' / ', ' أو ', ' و ']) for (const tail of ['مو مفتوح على الصالة', 'غير متصل بالبيت', 'لا يطل على الشارع', 'ما يكون كبير']) {
    const { parts, unread } = saidParts('نبي فيلا دورين\nمكتب' + mark + 'مطبخ ' + tail);
    assert.ok(parts.some(p => p.quote === 'مطبخ ' + tail) || unread.some(u => u.includes('مطبخ ' + tail)), 'مكتب' + mark + 'مطبخ ' + tail + ' :: ' + JSON.stringify(parts.map(p => p.quote)));
  }
  assert.ok(!ids('فيلا دورين ارض ٤٠٠ متر الشارع شمالي ٤ غرف نوم\nمجلس، صالة، مطبخ بدون ملحق').includes('annexPlace'));
});

check('a range counts the noun after it, whatever stands before', () => {
  for (const lead of ['فيلا', 'نبي فيلا بالرياض', 'عمارة سكنية', 'بيت بالدمام', 'فيلا دورين مجلس وصالة', 'فيلا بحي النرجس', 'فيلا مودرن']) for (const count of ['4-5 غرف نوم', '٢-٣ مواقف', '3-4 حمامات', '٤-٥ غرف نوم'])
    for (const tail of ['', ' 3 مجالس', ' ومجلس وصالة', ' ٢ مداخل ومطبخ'])
      assert.ok(saidParts(lead + ' ' + count + tail).parts.some(p => p.quote === count), lead + ' ' + count + tail + ' :: ' + JSON.stringify(saidParts(lead + ' ' + count + tail).parts.map(p => p.quote)));
  assert.ok(saidParts('عمارة سكنية 3-4 ادوار ارض 500 متر').parts.some(p => p.quote === '3-4 ادوار'));
});

check('a description typed on one line with any mark between its items keeps every wish after a refusal', () => {
  for (const mark of ['/', ' / ', ' - ', ' | ', '، ', ' و ', ' & ', '-', '–']) for (const refusal of ['بدون قبو', 'ما نبي قبو', 'قبو غير مطلوب']) {
    const text = ['فيلا دورين ' + refusal, 'مجلس رجال', 'صالة', 'مطبخ', '٥ غرف نوم'].join(mark), { parts } = saidParts(text);
    for (const name of ['مجلس رجال', 'صالة', 'مطبخ', '٥ غرف نوم']) assert.ok(parts.some(p => !p.negated && p.quote.includes(name)), name + ' in ' + text);
    assert.ok(parts.some(p => p.negated && p.quote.includes('قبو')), text);
  }
  for (const [text, quote] of [['صالة & موقف سيارتين', 'موقف سيارتين'], ['مطبخ & غرفة نوم رئيسية', 'غرفة نوم رئيسية'], ['حديقة & حوش كبير', 'حوش كبير'], ['صالة و موقف سيارتين', 'موقف سيارتين'], ['مسبح & القبو', 'القبو']]) assert.ok(saidParts(text).parts.some(p => p.quote === quote), text);
});

check('«أو أي»، «وأي»، «أو حتى» carry a refusal on; «وكذلك» and «وكمان» leave it to him', () => {
  for (const and of [' أو أي ', ' او اي ', ' وأي ', ' أو حتى ', ' ولا أي ', ' ولا حتى ', ' أو أيضا ']) {
    const text = 'فيلا دورين ارض ٤٠٠ متر الشارع شمالي ٤ غرف نوم. بدون قبو' + and + 'ملحق', { parts } = saidParts(text);
    assert.ok(parts.filter(p => /قبو|ملحق/.test(p.quote)).every(p => p.negated) && !ids(text).includes('annexPlace'), text);
  }
  for (const and of [' وكذلك ', ' وكمان ']) assert.ok(!saidParts('فيلا دورين. بدون قبو' + and + 'ملحق').parts.some(p => /ملحق/.test(p.quote) && !p.negated));
  assert.ok(saidParts('لسنا مستغنين عن المصعد').parts.every(p => !p.negated));
});

check('what he asks for beside a name and its refusal is not refused with it', () => {
  const wish = (text, name) => assert.ok(saidParts(text).parts.some(p => !p.negated && p.quote.includes(name)) && !saidParts(text).parts.some(p => p.negated && p.quote.includes(name)), name + ' asked for in ' + text);
  const no = (text, name) => assert.ok(saidParts(text).parts.some(p => p.negated && p.quote.includes(name)) && !saidParts(text).parts.some(p => !p.negated && p.quote.includes(name)), name + ' refused in ' + text);
  const whole = (text, ...names) => { const { parts, unread } = saidParts(text); for (const name of names) assert.ok(!parts.some(p => p.quote.includes(name)) && unread.some(u => u.includes(name)), name + ' asked about in ' + text); };
  // the wish stands first
  for (const want of ['فيها', 'فيه', 'مع', 'نبي', 'ابي', 'وفيها', 'ومع']) for (const one of ['مصعد', 'ملحق', 'مسبح']) for (const [other, answer] of [['القبو', ': لا'], ['الحديقة', ': غير مطلوبة'], ['قبو', ': لا يوجد'], ['الحديقة', ' غير مطلوبة'], ['السور', ' ما نبيه']]) {
    const text = 'فيلا دورين على ارض ٤٠٠ متر الشارع شمالي' + (/^و/.test(want) ? ' ' : '، ') + want + ' ' + one + ' و' + other + answer;
    wish(text, one); no(text, other);
  }
  for (const text of ['فيلا دورين فيها مصعد القبو: لا', 'فيلا دورين نبي مصعد القبو: لا يوجد', 'فيلا دورين، صالة كبيرة وقبو: لا', 'فيلا دورين، مجلس واسع وقبو: لا']) { no(text, 'القبو'.slice(2)); wish(text, /مصعد|صالة|مجلس/.exec(text)[0]); }
  // the refusal stands first, and then a wish
  for (const refused of ['المسبح: لا', 'المسبح لا', 'المسبح: لا يوجد', 'المسبح غير مطلوب', 'المسبح ما نبيه', 'المسبح مو لازم']) for (const then of [' وفيها ملحق', ' ونبي ملحق', ' ومع ملحق', ' مع ملحق', ' وملحق', ' وملحق كبير'])
    for (const lead of ['فيلا دورين، ', 'فيلا دورين على ارض ٤٠٠ متر الشارع شمالي ٤ غرف نوم\n', '']) { const text = lead + refused + then; no(text, 'المسبح'); wish(text, 'ملحق'); }
  for (const text of ['فيلا دورين الملحق: لا يوجد نبي مصعد', 'فيلا دورين مسبح لا مع مصعد']) wish(text, 'مصعد');
  // «المسبح والقبو: لا» is of both; where it may be the one or the other, he is asked
  for (const both of ['فيلا دورين، المسبح والقبو: لا', 'فيلا دورين، المسبح / القبو: لا']) { no(both, 'المسبح'); no(both, 'القبو'); }
  whole('فيلا دورين، سور لا نبي ملحق', 'سور', 'ملحق'); whole('فيلا دورين، حديقة غير مطلوبة ومدخل ومصعد', 'حديقة', 'مصعد'); whole('فيلا دورين الملحق غير مطلوب المصعد', 'الملحق', 'المصعد');
  whole('فيلا دورين، حديقة ومسبح والقبو: لا', 'حديقة', 'القبو'); whole('فيلا دورين، المسبح: لا والقبو', 'المسبح', 'القبو'); whole('فيلا دورين، المسبح غير مطلوب والقبو', 'المسبح', 'القبو');
  // a refusal of what follows it, and marks that part his requests
  for (const text of ['فيلا دورين، حوش ما نبي مسبح', 'فيلا دورين، حوش لا نريد مسبح', 'فيلا دورين، حوش ما فيه مسبح']) { wish(text, 'حوش'); no(text, 'مسبح'); }
  whole('فيلا دورين، مصعد / ملحق: لا يوجد / صالة', 'مصعد', 'ملحق'); wish('فيلا دورين، مصعد / ملحق: لا يوجد / صالة', 'صالة');
});

check('a refusal is of its own thing, in sentences with no marks, with figures, slashes and hyphens beside it', () => {
  const plan = 'فيلا دورين على ارض ٤٠٠ متر الشارع شمالي ٤ غرف نوم', of = (text, name) => saidParts(text).parts.filter(p => p.quote.includes(name)), page = text => reviewBrief(text, {}).facts;
  const wish = (text, name) => assert.ok(of(text, name).some(p => !p.negated) && !of(text, name).some(p => p.negated), name + ' asked for in ' + text), no = (text, name) => assert.ok(of(text, name).some(p => p.negated) && !of(text, name).some(p => !p.negated), name + ' refused in ' + text);
  const never = (text, name, negated) => assert.ok(!of(text, name).some(p => p.negated === negated), name + ' turned round in ' + text);
  // «لا نبي فيه مسبح»: in it, and not a wish
  for (const verb of ['لا نبي', 'ما نبي', 'لا نريد', 'ما ابي', 'لا يوجد', 'لا نحتاج', 'ما نبغى', 'لا ابغى', 'لا تحطون', 'لا تسوون', 'ما نحط']) for (const [place, it, thing] of [['الحوش', 'فيه', 'مسبح'], ['السطح:', 'فيه', 'ملحق'], ['الحديقة', 'فيها', 'مسبح']]) if (!(/تح|تس|نح/.test(verb) && verb !== 'لا نحتاج' && place.endsWith(':'))) no(plan + '، ' + place + ' ' + verb + ' ' + it + ' ' + thing, thing);
  // a wish word first, then rooms, then two names under one answer: nobody can be sure how far it goes
  for (const want of ['نبي', 'فيها', 'مع', 'عندنا']) for (const answer of ['لا', 'لا يوجد', 'غير مطلوبة']) never(plan + '، ' + want + ' مجلس وصالة ومطبخ والمسبح والقبو: ' + answer, 'المسبح', false);
  // a slash between the figures of two things
  for (const [text, ...sizes] of [['ارض 20×25 / 5 غرف نوم / مجلس', '20×25', '5 غرف نوم'], ['فيلا دورين / حمامات ٣ / ٤ غرف نوم / مجلس', 'حمامات ٣', '٤ غرف نوم'], ['فيلا / الارض 25*30 / 3 ادوار / 5 غرف نوم', '25*30', '3 ادوار', '5 غرف نوم'], ['فيلا دورين/مواقف ٢/٥ غرف نوم/مجلس', 'مواقف ٢', '٥ غرف نوم']])
    for (const size of sizes) assert.ok(saidParts(text).parts.some(p => p.quote.endsWith(size) && !p.quote.includes('/')), size + ' in ' + text);
  assert.ok(saidParts('فيلا دورين ٤/٥ غرف نوم').parts.some(p => p.quote === '٤/٥ غرف نوم')); assert.ok(saidParts('ارتدادات 3/2/2').parts.some(p => p.quote.endsWith('3/2/2')));
  // «المسبح-لا القبو-لا»
  no('فيلا دورين المسبح-لا القبو-لا المصعد-نعم', 'المسبح'); no('فيلا دورين المسبح-لا القبو-لا المصعد-نعم', 'القبو'); wish('فيلا دورين المسبح-لا القبو-لا المصعد-نعم', 'المصعد');
  no('فيلا دورين المصعد-لا وغرفة السائق-لا', 'المصعد'); no('فيلا دورين المصعد-لا وغرفة السائق-لا', 'غرفة السائق'); no('فيلا دورين مسبح-لا ملحق-لا', 'مسبح');
  // the page never prints the first of two refused names bare, like a wish, nor the wish of a row as refused
  for (const two of ['المسبح و الملحق غير مطلوبين', 'المسبح والملحق غير مطلوبين', 'المسبح / الملحق: لا', 'مسبح/ملحق: لا / مصعد: نعم']) { const rows = page(plan + '، ' + two).filter(f => /مسبح/.test(f)); assert.ok(rows.length && rows.every(f => /غير مطلوب|لا/.test(f)), two + ' → ' + rows.join(' | ')); }
  assert.ok(!page(plan + '، القبو: لا / مصعد: نعم').some(f => /^لا \/ مصعد/.test(f)));
  // what may be refused beside another
  for (const text of ['بدون قبو و مستودع', 'ما نبي بلكونة و ملحق', 'لا نريد بلكونة و قبو']) for (const name of text.split(' ').filter(w => /قبو|مستودع|بلكونة|ملحق/.test(w))) no(plan + '، ' + text, name);
  // he turns to something else after a whole refusal
  for (const then of ['بس نبي ملحق', 'لكن نبي ملحق', 'ونحتاج ملحق', 'وضروري ملحق', 'وبداله ملحق', 'ولازم ملحق', 'وحطوا ملحق', 'وافضل ملحق']) { no(plan + '، المسبح: لا ' + then, 'المسبح'); wish(plan + '، المسبح: لا ' + then, 'ملحق'); }
  // one sentence without marks: every refusal in it ends with its own thing, however the «و» is written
  for (const and of [' و', ' و ']) for (const answer of ['غير ضروري', 'ما نبيه', 'لا يوجد', 'مو لازم', 'ما نحتاجه', 'لا']) {
    const text = 'فيلا دورين' + and + 'مجلس رجال ' + answer + and + 'مصعد' + and + 'مجلس نساء' + and + 'كراج' + and + 'مكتب ' + answer + and + 'مخزن';
    for (const name of ['مصعد', 'مجلس نساء', 'كراج', 'مخزن']) never(text, name, true);
    for (const name of ['مجلس رجال', 'مكتب']) never(text, name, false);
  }
  wish('فيلا دورين و مكتب مو كبير و صالة', 'صالة'); wish('فيلا دورين والحديقة غير مطلوبة والمجلس لا يطل على الشارع', 'المجلس');
  for (const land of ['ارض ٤٠٠ متر', 'ارض 20-25', 'الارض ٤٠٠', 'الشارع شمالي', 'فيلا دورين']) never('بدون قبو و' + land, land, true);
  // the second reader: a cross between two marks is of what follows it, though the crosses beside it follow their names
  never('مجلس نساء * ❌ مصعد * مشب ❌ * مقلط', 'مجلس نساء', true); never('مجلس نساء * ❌ مصعد * مشب ❌ * مقلط', 'مصعد', false);
  // a finished refusal, and then a wish; a row of marks that are all alike; a plural answer, and a name after it
  wish('فيلا دورين، الملحق: لا يوجد نحتاج مسبح', 'مسبح'); no('فيلا دورين، الملحق: لا يوجد نحتاج مسبح', 'الملحق'); wish('فيلا دورين، المسبح ملغي نبي ملحق', 'ملحق');
  for (const row of ['مسبح / قبو: لا / مجلس', 'مسبح/قبو: لا/مجلس']) never('فيلا دورين\n' + row, 'مسبح', false);
  never('فيلا دورين، المسبح والقبو غير مطلوبين والمصعد', 'المصعد', true); never('فيلا دورين، المسبح غير مطلوب وكذلك قبو', 'قبو', false);
  assert.ok(page('فيلا دورين، الأجنحة: 0').every(f => !f.includes('(غير مطلوب)')));
});

check('an order not to draw a thing refuses it, a list under a nameless refusal is not a list of wishes, and two refusals are asked', () => {
  const page = text => reviewBrief(text, {}).facts;
  // «لا تحط المسبح» after a wish is of the pool, and the wish before it stays as it was written
  for (const verb of ['ترسم', 'تحط', 'تحطون', 'تضيف', 'تسوي', 'تبني']) { const text = 'فيلا دورين، خمس غرف نوم، لا ' + verb + ' المسبح'; assert.equal(read(text, 'المسبح'), 'no', text); assert.equal(read(text, 'خمس غرف نوم'), 'yes', text); assert.ok(page(text).some(f => f.endsWith('خمس غرف نوم')), text); }
  // the building named after the answer, and «ليس مطلوبا»
  for (const said of ['المصعد غير مطلوب للعمارة', 'المصعد مو ضروري للمبنى', 'المصعد: لا للعمارة', 'المصعد ليس مطلوبا', 'المصعد أيضا لا']) { const text = 'عمارة ٣ ادوار، ' + said + '، مسبح'; assert.equal(read(text, 'المصعد'), 'no', text); assert.equal(read(text, 'مسبح'), 'yes', text); }
  // «مرافق غير مطلوبة:» names no room: what stands under it is never a wish
  for (const head of ['مرافق غير مطلوبة:', 'خدمات غير مطلوبة:', 'غرف غير مطلوبة:']) for (const mark of ['', '- ', '• ']) { const text = 'عمارة ٣ ادوار\n' + head + '\n' + mark + 'مسبح\n' + mark + 'مصعد'; for (const name of ['مسبح', 'مصعد']) assert.notEqual(read(text, name), 'yes', text); }
  for (const text of ['عمارة ٣ ادوار، غير مطلوب - مصعد - مسبح', 'عمارة ٣ ادوار، العمارة ما فيها - مصعد - مسبح', 'عمارة ٣ ادوار، القبو غير مطلوب، والمصعد أيضا', 'عمارة ٣ ادوار، بدون قبو - وكذلك المصعد']) assert.notEqual(read(text, 'مصعد'), 'yes', text);
  // «لا نقبل عمارة بدون مصعد» wants one: it is never printed as refused
  for (const said of ['ما نقدر نسكن بدون مصعد', 'لا نقبل عمارة بدون مصعد', 'لا تكون بدون مصعد', 'ما ينفع بدون مصعد']) { const text = 'عمارة ٣ ادوار، ' + said; assert.notEqual(read(text, 'مصعد'), 'no', text); assert.ok(inSight(text, 'بدون مصعد') || read(text, 'مصعد') === 'yes', text); }
  assert.equal(read('فيلا ما فيها بدروم وبدون مصعد', 'مصعد'), 'no');
  // a heading holds words of a kind only: «السور لا» is the fence's own answer
  for (const own of ['السور لا', 'سور مو لازم', 'النافورة غير مطلوبة', 'بيت الشعر لا', 'الدرج الخارجي ما نبيه']) for (const mark of [' - ', ' | ', ' • ', '\n']) { const text = 'عمارة ٣ ادوار' + mark + own + mark + 'مصعد'; assert.equal(read(text, 'مصعد'), 'yes', text); }
  assert.equal(read('فيلا دورين\nمجلس الرجال - لا\nغرفة خادمة - نعم', 'غرفة خادمة'), 'yes');
});

check('a room reached through a place word, or that another verb is said of, is not refused', () => {
  const plan = 'فيلا دورين على ارض ٤٠٠ متر الشارع شمالي\nمجلس وصالة ومطبخ و٥ غرف نوم';
  for (const [name, not] of [['المجلس', 'الصالة'], ['الدرج', 'الصالة'], ['المطبخ', 'المجلس'], ['غرفة السائق', 'المجلس']])
    for (const lies of ['مو مرتبط ب', 'غير مرتبط ب', 'ماله علاقة ب', 'ما ياخذ من ', 'ما يضيق ', 'ما يقطع ', 'مو ضمن ', 'مو بنص ', 'مو ملتصق ب', 'غير مباشر على ', 'ما ينكشف من ', 'لا يطل على ']) for (const join of [': ', ': مستقل، ', '\n', ' ', '، ']) {
      const text = plan + '\n' + name + join + lies + not;
      assert.ok(!ids(text).includes('clash'), text); assert.notEqual(read(text, not), 'no', text);
    }
});

check('a refusal of something else, after a comma, leaves the land, the storeys and the bedrooms alone', () => {
  for (const no of ['بدون ممرات طويلة', 'بدون بيسمنت', 'ما نبي نبني عليها كلها', 'ما نبي ممرات طويلة', 'ما فيها بناء', 'مو مستوية']) for (const mark of ['، ', ' - ', ' ', '\n', '. ']) {
    for (const land of ['على ارض ٤٠٠ متر', 'والارض ٤٥٠ متر', 'ارضي ٣٧٥ متر']) {
      const text = 'نبي فيلا دورين ' + land + mark + no + '\n٥ غرف نوم ومجلس وصالة\nالشارع شمالي';
      assert.ok(!ids(text).includes('dimensionScope'), text); assert.ok(saidParts(text).parts.some(p => p.ids[0] === 'land' && !p.negated && /[٣٤]/.test(p.quote)), text);
    }
  }
  for (const text of ['فيلا دورين ٥ غرف نوم، بدون ممرات طويلة', 'بيت دورين فيه ٥ غرف نوم، ما نبي ممرات طويلة']) { assert.equal(read(text, '٥ غرف نوم'), 'yes', text); assert.ok(inSight(text, 'ممرات طويلة'), text); }
  assert.equal(read('عمارة ٤ ادوار، ما نبي سطح دوار', '٤ ادوار'), 'yes');
});

check('an answer alone on its line, under two names or a long phrase, is shown with them', () => {
  for (const no of ['لا', 'لا شكرا', 'لا ما نبي', 'كلهم لا', 'ما نبيهم', 'غير مطلوب', '❌']) for (const above of ['مسبح وملحق', 'المسبح والملحق', 'ملحق للسائق والخادمة', 'ملحق فيه غرفة وحمام']) for (const after of ['', '\nالشارع شمالي']) {
    const text = 'فيلا دورين على ارض ٤٠٠ متر\n' + above + '\n' + no + after;
    assert.ok(!ids(text).includes('annexPlace'), text); assert.ok(read(text, 'ملحق') === 'no' || read(text, 'الملحق') === 'no' || inSight(text, above), text);
  }
  assert.equal(read('فيلا دورين\nالمسبح والملحق\nلا شكرا\nالحديقة\nنعم', 'الحديقة'), 'yes');
});

check('a refused list under a word of a kind, a list whose last name is refused, and an order not to make a thing keep their sense', () => {
  const lead = 'فيلا دورين ارض 500 متر، ٤ غرف نوم\n';
  // «مرافق غير مطلوبة: قبو، مسبح»: the word over the list is no thing of its own, whatever parts the names
  for (const kind of ['مرافق', 'خدمات', 'فراغات', 'مساحات', 'غرف', 'اشياء', 'المرافق', 'الأشياء']) for (const no of ['غير مطلوبة', 'ما نبيها', 'لا نحتاجها', ...(/^ال/.test(kind) ? ['غير المطلوبة'] : [])])
    for (const tail of [': قبو، مسبح', ': قبو ومسبح', ': قبو - مسبح', ': قبو / مسبح', ':\n- قبو\n- مسبح', ' (قبو، مسبح)', ' (قبو ومسبح)']) {
      const text = lead + kind + ' ' + no + tail;
      for (const name of ['قبو', 'مسبح']) assert.equal(read(text, name), 'no', text);
      assert.equal(read(text, '٤ غرف نوم'), 'yes', text);
    }
  assert.equal(read(lead + 'مرافق مطلوبة: مجلس، صالة، ملحق.\nمرافق غير مطلوبة: قبو، مسبح.', 'ملحق'), 'yes');
  assert.equal(read(lead + 'خدمات ما نبيها: مصعد. ملحق', 'ملحق'), 'yes');
  // «مجلس وصالة ومطبخ ومصعد: لا يوجد»: the lift alone, or nobody can tell: never the rooms of every home
  for (const no of ['لا', 'لا يوجد', 'غير مطلوب', 'مو ضروري', 'ما نبيه']) {
    for (const names of ['مجلس وصالة ومطبخ ومصعد', 'المجلس والصالة والقبو', 'مجلس وقبو', 'حديقة ومسبح ومصعد', 'ملحق، حديقة ومصعد']) {
      const text = lead + names + ': ' + no;
      for (const name of ['مجلس', 'المجلس', 'صالة', 'الصالة', 'مطبخ', 'حديقة']) assert.notEqual(read(text, name), 'no', text);
      assert.ok(inSight(text, names.split('، ').pop()), text);
    }
    const own = lead + 'مجلس وصالة ومطبخ وبدون ملحق والمسبح: ' + no;
    for (const name of ['مجلس', 'صالة', 'مطبخ']) assert.equal(read(own, name), 'yes', own);
    for (const name of ['ملحق', 'المسبح']) assert.equal(read(own, name), 'no', own);
    for (const name of ['القبو', 'المسبح']) assert.equal(read(lead + 'القبو والمسبح: ' + no, name), 'no');
  }
  // «غرفة خادمة بدون شباك و غرفة غسيل»: what a room is without is not said of the next room
  for (const no of ['بدون شباك', 'بدون نوافذ على الجار', 'من غير شباك', 'ما فيها شباك']) for (const next of ['غرفة غسيل', 'صالة مفتوحة على الحوش', 'حوش خلفي', 'ملحق']) {
    const text = lead + 'غرفة خادمة ' + no + ' و ' + next + '، موقفين';
    assert.equal(read(text, next), 'yes', text); assert.equal(read(text, 'غرفة خادمة'), 'yes', text);
  }
  assert.ok(list('فيلا دورين، المجلس لا يقل عن ٥ عرض و ٨ طول').some(row => row.includes('٨ طول') && row.includes('المجلس')));
  // «كل شقة 3/4 غرف نوم»: three bedrooms or four
  for (const of of ['كل شقة', 'شقة', 'شقق', 'كل دور', 'كل وحدة']) for (const n of ['3/4', '٤/٥']) assert.equal(read('عمارة ٣ ادوار ارض 500 متر، ' + of + ' ' + n + ' غرف نوم وصالة', n + ' غرف نوم'), 'yes', of);
  // «المسبح لا تسويه»: do not make it, and no «تسوية» of a building
  for (const name of ['المسبح', 'الملحق', 'القبو']) for (const no of ['لا تسويه', 'لا تسويه الحين', 'ولا تسويه', 'ما تسويه', 'ولا تحطه', 'ولا نبيه']) {
    const text = lead + name + ' ' + no;
    assert.notEqual(read(text, name), 'yes', text); assert.ok(name === 'القبو' || !list(text).some(row => /تسويه$/.test(row)), text);
  }
  assert.ok(!ids(lead + 'تسوية الارض عليكم').includes('basement')); assert.ok(!saidParts(lead + 'تسوية الارض عليكم').parts.some(p => p.ids.includes('basement')));
  assert.ok(saidParts('فيلا دورين مع تسوية').parts.some(p => p.ids.includes('basement') && !p.negated));
});

check('a refused list ends where he turns, whatever words stand over it', () => {
  const lead = 'فيلا دورين ارض 500 متر\n';
  // «كماليات غير مطلوبة»، «المرافق اللي ما نبيها»، «غير مطلوب حاليا»: over names on one line, in brackets or on lines of their own
  for (const title of ['كماليات غير مطلوبة', 'بعض المرافق غير مطلوبة', 'وفيه مرافق غير مطلوبة', 'المرافق اللي ما نبيها', 'الخدمات اللي ما نحتاجها', 'المرافق الغير مطلوبة', 'مرافق غير مطلوبة حاليا', 'غير مطلوب حاليا', 'ما نحتاج حاليا', 'المرافق التالية غير مطلوبة', 'لا نريد المرافق التالية', 'بدون مرافق', 'مرافق مستغنين عنها', 'مرافق ما تلزمنا', 'لن نحتاج'])
    for (const tail of [': قبو، مسبح', ': قبو ومسبح', ':\n- قبو\n- مسبح', ' (قبو، مسبح)']) for (const after of ['', '\nمجلس كبير']) {
      const text = lead + title + tail + after;
      for (const name of ['قبو', 'مسبح']) assert.equal(read(text, name), 'no', text);
      if (after) { assert.notEqual(read(text, 'مجلس كبير'), 'no', text); assert.ok(seen(text, 'مجلس كبير'), text); }
    }
  // «ترفيهيات ما نبيها»، «خارج النطاق»: words not all known here: shown whole, and never wished for
  for (const title of ['ترفيهيات ما نبيها', 'الاضافات اللي مالها فايدة', 'خارج النطاق', 'المؤجل', 'مرافق نستغني عنها', 'استبعاد', 'ازالة', 'ما يهمنا وجود', 'المرافق المرفوضة من العائلة'])
    for (const tail of [': قبو، مسبح', ':\n- قبو\n- مسبح', ' (قبو، مسبح)']) { const text = lead + title + tail; for (const name of ['قبو', 'مسبح']) { assert.notEqual(read(text, name), 'yes', text); assert.ok(seen(text, name), text); } }
  // what he wants, and the facts, after the list on the same line
  for (const list of ['مرافق غير مطلوبة: قبو، مسبح', 'غير مطلوب: قبو ومسبح', 'ما نبي (قبو، مسبح)']) {
    for (const [after, name] of [['، الواجهة مودرن', 'الواجهة'], ['، الميزانية مليون', 'الميزانية مليون'], ['، الارض ٥٠٠ متر شارع شمالي', 'شارع شمالي'], ['، غرف النوم ٥', 'غرف النوم ٥'], ['، مجلس وصالة', 'صالة'], ['، والمطلوب: مصعد وملحق', 'ملحق'], [' لكن نبي مصعد', 'مصعد'], [' بس نبي ملحق', 'ملحق'], ['، ٣ مواقف', 'مواقف']]) {
      const text = 'فيلا دورين، ' + list + after;
      assert.equal(read(text, name), 'yes', text); for (const no of ['قبو', 'مسبح']) assert.equal(read(text, no), 'no', text);
    }
    assert.notEqual(read('فيلا دورين، ' + list + '، مجلس كبير', 'مجلس'), 'no', list);
  }
  for (const store of ['غير مطلوب: مسبح، مستودع', 'بدون: مسبح ومستودع', 'غير مطلوب:\n- مسبح\n- مستودع']) assert.equal(read(lead + store, 'مستودع'), 'no', store);
});

check('a wish after the refusal of a thing the page has no name for is a wish', () => {
  const things = ['نافورة', 'خيمة', 'ديكورات', 'تشجير', 'أثاث', 'ساونا', 'ألواح شمسية', 'النافورة'];
  for (const no of ['بدون', 'ما نبي', 'ما نحتاج', 'لا نريد', 'مو لازم', 'مانبي', 'من غير', 'شيلوا']) for (const thing of things) {
    for (const turn of [' بس نبي ', ' لكن نبي ', ' ونبي ', ' نبي ', ' ولازم ', ' مع ', '، نبي ', '، ']) for (const [wish, name] of [['مصعد', 'مصعد'], ['ملحق', 'ملحق'], ['مجلس كبير', 'مجلس كبير']]) {
      const text = 'فيلا دورين ارض 500 متر، ' + no + ' ' + thing + turn + wish;
      assert.equal(read(text, name), 'yes', text); assert.ok(seen(text, thing), text);
    }
    for (const text of ['فيلا دورين، لازم مصعد، ' + no + ' ' + thing, 'فيلا دورين\nمصعد\n' + no + ' ' + thing]) { assert.notEqual(read(text, 'مصعد'), 'no', text); assert.ok(seen(text, 'مصعد'), text); }
  }
  // «لا نقبل فيلا بدون مصعد»: refused twice, it is what he wants: his words stay whole
  for (const lead of ['لا نقبل', 'ما نقدر نعيش في', 'ما نبي', 'مانبي', 'مستحيل نسكن']) for (const home of ['فيلا', 'عمارة', 'بيت']) for (const without of ['بدون', 'بلا', 'من غير']) for (const name of ['مصعد', 'حوش']) {
    const text = lead + ' ' + home + ' ' + without + ' ' + name;
    assert.notEqual(read(text, name), 'no', text); assert.ok(seen(text, name), text);
  }
  assert.notEqual(read('المستأجرين ما يبون بدون مصعد', 'مصعد'), 'no');
  assert.equal(read('المصعد ما نقدر نستغني عنه ابدا', 'المصعد'), 'yes');
  // a limit is no refusal: «ما نبي أكثر من دورين»
  for (const [text, name] of [['فيلا، ما نبي أكثر من دورين', 'دورين'], ['فيلا، ما نبي أقل من ٥ غرف نوم', '٥ غرف نوم'], ['ما نبي أكثر من مصعد', 'مصعد']]) assert.equal(read(text, name), 'yes', text);
  // «المسبح: لا عشان الأطفال»: the pool is refused, and the children are why
  for (const no of [': لا', ' لا', '، لا', ' غير مطلوب', ' ما نبيه', ' مو لازم']) for (const why of ['عشان', 'علشان', 'بسبب', 'من أجل', 'خوفا على']) for (const [of, name] of [['الأطفال', 'الأطفال'], ['الوالدة كبيرة', 'الوالدة'], ['التكلفة', 'التكلفة']]) {
    const text = 'فيلا دورين، المسبح' + no + ' ' + why + ' ' + of;
    assert.equal(read(text, 'المسبح'), 'no', text); assert.ok(!saidParts(text).parts.some(p => p.negated && !p.ids.includes('pool')), text); assert.ok(seen(text, name), text);
  }
  for (const text of ['عمارة ٣ أدوار، صفر مصاعد', 'عمارة ٣ أدوار، 0 مصاعد', 'عمارة ٣ أدوار، المصاعد: صفر']) assert.equal(read(text, 'مصاعد') === 'no' || read(text, 'المصاعد') === 'no', true, text);
  // the building itself is his reason, and is not refused with the lift
  for (const text of ['فيلا، المصعد مو لازم دورين بس', 'فيلا دورين، المصعد ما ابيه في المبنى', 'فيلا، المصعد مو ضروري البيت دورين']) { assert.equal(read(text, 'المصعد'), 'no', text); assert.equal(read(text, 'دورين'), 'yes', text); }
});

check('what stands in a refused list on one line keeps its refusal, or the whole line is shown', () => {
  const heads = ['غير مطلوب: ', 'ما نبي: ', 'بدون: ', 'لا نريد: ', 'مرافق غير مطلوبة: ', 'المرفوض: ', 'الممنوع: ', 'اشياء ما نحتاجها: '], joins = ['، ', ' و', '، و', ' - ', ' / '];
  const known = ['قبو', 'مسبح', 'مصعد', 'ملحق', 'مستودع', 'غرفة سائق'], rooms = ['مجلس نساء', 'مطبخ خارجي', 'غرفة ضيوف', 'صالة ثانية', 'غرفة غسيل'], odd = ['نافورة', 'جاكوزي', 'ركن قهوة', 'مدفأة', 'واجهة زجاجية'];
  const no = quote => heads.some(h => quote.startsWith(h.trim())), page = text => reviewBrief(text, {}).facts.map(String);
  let n = 0;
  for (const h of heads) for (const j of joins) for (let i = 0; i < 6; i++) for (const list of [[known[i], rooms[i % 5]], [known[i], rooms[i % 5], rooms[(i + 2) % 5]], [known[i], rooms[i % 5], known[(i + 1) % 6]], [odd[i % 4], known[i]], [odd[i % 4], known[i], known[(i + 2) % 6]], [known[i], odd[i % 5]], [known[i], odd[i % 4], known[(i + 3) % 6]], [odd[i % 4], odd[(i + 1) % 4]]]) {
    const line = h + list.join(j), text = 'فيلا دورين ارض ٤٥٠ متر\n٤ غرف نوم\n' + line + '\nالدرج في الوسط', out = saidParts(text); n++;
    for (const name of list) {
      const rows = out.parts.filter(p => p.quote.includes(name)), whole = out.unread.filter(q => q.includes(name));
      assert.ok(rows.length + whole.length, text + ' lost ' + name);
      assert.ok(rows.every(p => p.negated) && whole.every(no), text + ' → ' + name + ' ' + JSON.stringify([rows.map(p => [p.negated, p.quote]), whole]));
    }
    assert.ok(!page(text).some(f => list.some(name => f.includes(name)) && !heads.some(x => f.includes(x.trim()))), text + ' ' + page(text));
  }
  assert.ok(n > 1500);
  // what a home is not drawn without still ends the list
  for (const text of ['غير مطلوب: قبو، مسبح، مجلس وصالة ومطبخ', 'مرافق غير مطلوبة: قبو، مسبح، غرف النوم ٥، مجلس وصالة']) { assert.equal(read(text, 'مجلس'), 'yes', text); assert.equal(read(text, 'صالة'), 'yes', text); assert.equal(read(text, 'قبو'), 'no', text); }
  // and one room that may be either is asked about with the heading over it
  assert.deepEqual(saidParts('بدون: قبو ومسبح، مجلس كبير').unread, ['بدون: قبو ومسبح، مجلس كبير']);
});
check('a refusal belongs to the name it follows, whatever place, reason or look comes after it', () => {
  const names = ['القبو', 'المسبح', 'المصعد', 'المكتب', 'الملحق', 'المستودع'];
  for (const name of names) for (const no of ['ما له داعي', 'غير مطلوب', 'ملغي', 'مو لازم', 'مرفوض', 'لا']) {
    for (const place of no === 'لا' ? [] : ['في البيت', 'في الفيلا', 'في بيتنا']) { const text = 'فيلا دورين، ' + name + ' ' + no + ' ' + place; assert.equal(read(text, name), 'no', text); }
    for (const why of ['لان الميزانية محدودة', 'لان الارض صغيرة', 'لان عيالنا صغار']) { const text = 'فيلا دورين، ' + name + ' ' + no + ' ' + why, rows = saidParts(text).parts; assert.equal(read(text, name), 'no', text); assert.ok(rows.filter(p => p.negated).every(p => p.quote.includes(name)), text); }
  }
  for (const no of ['ما نبي', 'بدون', 'لا نريد']) for (const of of ['واجهة', 'الوان', 'ابواب', 'نوافذ']) for (const look of ['مودرن', 'كلاسيك', 'فخمة']) { const text = 'فيلا دورين، ' + no + ' ' + of + ' ' + look; assert.ok(!saidParts(text).parts.some(p => !p.negated && p.quote.includes(look)), text); }
  assert.equal(read('فيلا، ما نبي واجهة كلاسيك نبي مودرن', 'مودرن'), 'yes');
  assert.equal(read('فيلا، بدون قبو والواجهة مودرن', 'الواجهة'), 'yes');
  // a question he answers himself, and then why
  for (const name of ['مسبح', 'مصعد', 'قبو']) for (const why of ['عندنا عيال صغار', 'بما ان الوالد تحت', 'لان البيت صغير']) { const text = 'فيلا دورين، نبي ' + name + '؟ لا ما يحتاج ' + why; assert.equal(read(text, name), 'no', text); assert.ok(!saidParts(text).parts.some(p => p.negated && /عيال|الوالد/.test(p.quote)), text); }
  assert.equal(read('فيلا، ما نبي الاشياء اللي تزيد التكلفة مثل القبو والمصعد', 'المصعد'), 'no');
});
check('what he wants and what he refuses in one sentence are read apart, whether the page has a name for them or not', () => {
  const known = [['مصعد', 'المصعد'], ['مسبح', 'المسبح'], ['قبو', 'القبو'], ['حديقة', 'الحديقة']], strange = [['نافورة', 'النافورة'], ['خيمة', 'الخيمة'], ['تشجير', 'التشجير'], ['ركن قهوة', 'ركن القهوة']];
  const wants = [a => 'نبي ' + a[0], a => 'لازم ' + a[0], a => 'لا بد من ' + a[0], a => 'لابد من ' + a[0], a => a[1] + ' ضروري', a => 'لا تنسون ' + a[1], a => 'اهم شي ' + a[1], a => 'تأكدوا من ' + a[1], a => 'يهمنا ' + a[1], a => 'ركزوا على ' + a[1]];
  const noes = [b => 'ما نبي ' + b[0], b => 'بدون ' + b[0], b => b[1] + ' غير مطلوب', b => b[1] + ' ما نبيه', b => b[1] + ' مو لازم', b => b[1] + ': لا', b => 'ما فيه داعي ل' + b[0], b => 'لا داعي ل' + b[0], b => 'مابي ' + b[0]];
  const has = (q, x) => norm(q).includes(norm(x[0]));
  let n = 0;
  for (const things of [known, strange]) for (const want of wants) for (const no of noes) for (const join of [' بس ', ' لكن ', '، ', '، بس ', '. ']) for (const first of [0, 1]) {
    const a = known[n % 4], b = things[(n + 1) % 4], said = first ? no(b) + join + want(a) : want(a) + join + no(b), { parts, unread } = saidParts('فيلا دورين ارض ٤٠٠ متر\n' + said + '\n٤ غرف نوم'), of = x => parts.filter(p => has(p.quote, x)); n++;
    assert.ok(of(a).some(p => !p.negated) || (!of(a).some(p => p.negated) && unread.some(q => has(q, a))), said + ' ' + JSON.stringify(parts.map(p => (p.negated ? 'no ' : 'yes ') + p.quote)));
    if (things === known) assert.ok(of(b).some(p => p.negated) || unread.some(q => has(q, b)), said + ' ' + JSON.stringify(parts.map(p => (p.negated ? 'no ' : 'yes ') + p.quote)));
  }
  assert.ok(n > 1700);
  // one refusal of two things, a bracket after a whole answer, and nobody who rents without a lift
  for (const text of ['فيلا، المصعد والنافورة غير مطلوبين', 'محد يستأجر بدون مصعد', 'مستحيل بدون مصعد']) assert.ok(!saidParts(text).parts.some(p => p.ids.includes('lift')) && saidParts(text).unread.length === 1, text);
  assert.equal(read('فيلا، المسبح: لا (المصعد ضروري)', 'المصعد'), 'yes'); assert.equal(read('فيلا، المسبح: لا (المصعد ضروري)', 'المسبح'), 'no');
});
check('a refusal with a place, a reason or a look beside it is still a refusal', () => {
  const pairs = [['القبو', 'المسبح'], ['المصعد', 'الملحق'], ['المسبح', 'المصعد'], ['الملحق', 'القبو']];
  for (const [a, b] of pairs) for (const place of ['في البيت', 'في الفيلا', 'في بيتنا', 'في هالبيت', 'في التصميم']) for (const no of ['ما نبيهم', 'ما نحتاجهم', 'ما لهم داعي', 'غير مطلوبين']) {
    const text = 'فيلا دورين، ' + a + ' و' + b + ' ' + no + ' ' + place; assert.equal(read(text, a), 'no', text); assert.equal(read(text, b), 'no', text);
  }
  for (const head of ['غير مطلوب في البيت:', 'اشياء ما نبيها في البيت:', 'مرافق غير مطلوبة في الفيلا:', 'ما نبي في الفيلا:', 'الممنوع من البلدية:']) for (const [between, item] of [['، ', ' '], ['\n- ', '\n- ']]) {
    const text = 'فيلا دورين\n' + head + item + ['قبو', 'مسبح', 'مصعد'].join(between); for (const name of ['قبو', 'مسبح', 'مصعد']) assert.equal(read(text, name), 'no', text);
  }
  for (const name of ['المصعد', 'القبو', 'المسبح', 'المستودع']) for (const no of ['مكلف ما نبيه', 'مكلف وما نبيه', 'أصلا ما نبيه', 'هنا ما له داعي', 'ياخذ مساحة ما نبيه', 'ممنوع من البلدية', 'زايد']) { const text = 'فيلا دورين، ' + name + ' ' + no; assert.equal(read(text, name), 'no', text); }
  for (const text of ['ما نبي الواجهة تكون مودرن', 'الواجهة ما نبيها تكون مودرن', 'الواجهة مو لازم تكون مودرن', 'ما نبي بيت مودرن']) assert.ok(!saidParts('فيلا دورين، ' + text).parts.some(p => !p.negated && p.quote === 'مودرن'), text);
  for (const text of ['الميزانية محدودة ما نبي زيادات مثل القبو والمسبح', 'ما نبي نضيع الميزانية على اشياء مثل القبو والمسبح', 'ابتعدوا عن الاشياء المكلفة مثل القبو والمسبح']) for (const name of ['القبو', 'المسبح']) assert.equal(read('فيلا، ' + text, name), 'no', text);
  // typed without a mark: what he counts after a whole refusal is his next wish
  for (const no of ['مو ضروري', 'غير مطلوب', 'ما نبيه', 'ما له داعي']) { const text = 'فيلا دورين القبو ' + no + ' ٤ غرف نوم وصالة'; assert.equal(read(text, 'القبو'), 'no', text); assert.equal(read(text, '٤ غرف نوم'), 'yes', text); assert.equal(read(text, 'صالة'), 'yes', text); }
  // a refused list of things with no name here ends where a fact or the rooms of every home begin
  for (const wish of ['مجلس كبير وصالة', 'الميزانية مليون', 'واجهة شمالية']) assert.ok(!saidParts('غير مطلوب: نافورة، ' + wish).parts.some(p => p.negated), wish);
});
check('a refusal typed without a mark after what the building is stands alone, and the rooms of every home are not in it', () => {
  for (const before of ['فيلا دورين', 'فيلا', 'ارض ٤٠٠ متر', 'عمارة ٣ ادوار', 'شقتين في كل دور', 'فيلا مودرن']) for (const no of ['بدون', 'ما نبي', 'ما فيها', 'غير مطلوب', 'مو لازم', 'لا نريد']) for (const strange of ['نافورة', 'تشجير', 'نافورة وتشجير']) for (const name of ['مسبح', 'مصعد', 'قبو', 'حديقة']) {
    const text = before + ' ' + no + ' ' + strange + ' و' + name, rows = saidParts(text).parts; assert.equal(read(text, name), 'no', text); assert.ok(rows.some(r => !r.negated), text); assert.ok(!rows.some(r => r.negated && r.quote.includes(before.split(' ')[0])), text);
  }
  assert.deepEqual(saidParts('فيلا دورين بدون نافورة').unread, ['بدون نافورة']);
  assert.equal(read('مسبح بدون سقف وملحق', 'ملحق'), 'yes');
  for (const first of ['قبو', 'نافورة', 'مسبح وملحق']) for (const no of ['بدون', 'ما نبي', 'لا نريد']) {
    for (const wish of ['مجلس وصالة ومطبخ', 'مجلس وصالة', '٤ غرف نوم ومجلس']) { const text = 'فيلا دورين، ' + no + ' ' + first + ' و' + wish; assert.equal(read(text, wish.split(' ')[0]), 'yes', text); assert.equal(read(text, 'مجلس'), 'yes', text); if (first !== 'نافورة') assert.equal(read(text, first.split(' ')[0]), 'no', text); }
    const one = no + ' ' + first + ' ومجلس كبير'; assert.deepEqual(saidParts('فيلا دورين، ' + one).unread, [one]);
    assert.equal(read('فيلا دورين، ' + no + ' ' + first + ' ومجلس نساء', 'مجلس نساء'), 'no');
  }
  for (const text of ['ما أبغى باركيه وكذلك المصعد', 'الرخام ما نبيه وكذلك المصعد', 'مافي داعي لرخام وكمان المصعد', 'السور مو لازم وكذلك المصعد', 'المواقف ما نبيها وكذلك المصعد', 'بدون ملحق وكذلك المصعد', 'المجلس الثاني ما نبيه وكذلك المصعد']) assert.equal(read('فيلا دورين، ' + text, 'المصعد'), 'no', text);
  // a second sentence on the last line of a refused list
  for (const first of ['قبو', 'نافورة']) for (const more of ['المدخل من الشمال', 'الارض ٤٠٠ متر', 'واجهة مودرن']) { const text = 'فيلا دورين\nغير مطلوب:\n- ' + first + '\n- مصعد. ' + more; assert.equal(read(text, 'مصعد'), 'no', text); assert.ok(saidParts(text).parts.some(r => !r.negated && more.includes(r.quote)), text); }
});
check('a change of mind stays with the thing it speaks of', () => {
  const names = ['مسبح', 'قبو', 'مصعد', 'ملحق', 'مشب'], after = ['بس خلاص ما نبيه', 'بس ما نبيه', 'لكن ما نحتاجه', 'والحين ما نبيه', 'وخلاص ما نبيه', '، بس خلاص ما نبيه', '. الحين ما نبيه'];
  const before = [n => 'كنا نبي ' + n, n => 'زوجتي تبي ' + n, n => 'العيال يبون ' + n, n => 'المخطط القديم فيه ' + n];
  for (const layout of [x => 'فيلا دورين\n' + x + '\n٤ غرف نوم', x => 'فيلا دورين، ٤ غرف نوم، ' + x + '، مجلس وصالة', x => 'فيلا دورين. ' + x + '. ٤ غرف نوم']) for (const name of names) for (const no of after) for (const f of before) {
    if (/^[،.]/.test(no) && f(name).startsWith('المخطط')) continue;
    const said = /^[،.]/.test(no) ? f(name) + no : f(name) + ' ' + no, text = layout(said); assert.equal(read(text, name), 'no', text); assert.equal(read(text, 'غرف نوم'), 'yes', text);
  }
  for (const name of names) for (const no of ['بس ما نبيه', 'لكن مو ضروري', 'بس ما له داعي']) for (const word of ['حلو', 'مفيد', 'زين']) { const text = 'فيلا دورين\nال' + name + ' ' + word + ' ' + no; assert.equal(read(text, name), 'no', text); }
  // the other way round, a wish that is not pressing, and how a thing is to be
  for (const [text, name, quote] of [['كنا ما نبي مسبح بس الحين نبيه', 'مسبح', 'كنا ما نبي مسبح بس الحين نبيه'], ['زوجتي ما تبي مطبخ مفتوح وانا ابيه', 'مطبخ', 'زوجتي ما تبي مطبخ مفتوح وانا ابيه'], ['نبي مصعد بس مو ضروري', 'مصعد', 'مصعد بس مو ضروري'],
    ['مطبخ مفتوح بس ما يكون كبير', 'مطبخ', 'مطبخ مفتوح بس ما يكون كبير'], ['نبي مجلس بس ما نبيه كبير', 'مجلس', 'مجلس بس ما نبيه كبير'], ['نبي الدرج بس ما يكون بوسط الصالة', 'الدرج', 'الدرج بس ما يكون بوسط الصالة'], ['ابي مسبح بس لا يطل على الشارع', 'مسبح', 'مسبح بس لا يطل على الشارع']]) {
    const full = 'فيلا دورين، ' + text; assert.equal(read(full, name), 'yes', text); assert.ok(shown(full).some(q => q.includes(quote)), text + ' :: ' + shown(full)); assert.ok(!saidParts(full).parts.some(r => r.negated), text);
  }
  // what it speaks of has no name here, or he does not say which: whole, and nothing refused
  for (const text of ['زوجتي تبي نافورة وانا ما ابيها', 'كنا نبي نافورة بس ما نبيها', 'كنا نبي مسبح وملحق بس خلاص ما نبيهم', 'كنا نبي مسبح بس الميزانية ما تسمح']) { const r = saidParts('فيلا دورين، ٤ غرف نوم، ' + text); assert.ok(r.unread.includes(text), text + ' :: ' + r.unread); assert.ok(!r.parts.some(x => x.negated), text); }
  assert.equal(read('فيلا دورين بس ما يكون فيها قبو', 'قبو'), 'no'); assert.equal(read('نبي فيلا بس بدون مسبح', 'مسبح'), 'no');
  // two names and a place: where they are to be; in the whole house: neither
  for (const text of ['المطبخ والصالة ما نبيهم في الدور الثاني', 'الدرج والمصعد ما نبيهم في الصالة', 'المجلس والصالة ما نبيهم كبار']) { const r = saidParts('فيلا دورين، ' + text); assert.ok(r.unread.includes(text), text); assert.ok(!r.parts.some(x => x.negated), text); }
  assert.equal(read('القبو والمسبح ما نبيهم في البيت', 'القبو'), 'no');
  assert.equal(read('خلوا المطبخ ابعد عن المجلس', 'المطبخ'), 'yes'); assert.ok(!saidParts('خلوا المطبخ ابعد عن المجلس').parts.some(r => r.negated)); assert.equal(read('ابتعدوا عن المسبح', 'المسبح'), 'no');
  assert.deepEqual(saidParts('تأكدوا من اتجاه القبلة').unread, ['تأكدوا من اتجاه القبلة']);
});
check('what follows «بس» is a change of mind, a condition or another thing, and each is read as what it is', () => {
  const things = ['مسبح', 'قبو', 'مصعد', 'غرفة خادمة', 'حديقة'], opens = [x => 'نبي ' + x, x => 'كنا نبي ' + x, x => 'زوجتي تبي ' + x, x => 'العيال يبون ' + x, x => x], joins = ['بس', 'لكن', 'والحين', 'وبصراحة'];
  const no = ['ما نبيه', 'مابيه', 'ما أبغاه', 'خلاص ما نبيه', 'ما له داعي', 'غيرنا راينا وما نبيه', 'ما نبيها', 'ما نحتاجها'];
  const how = ['ما نبيه كبير', 'ما نبيه يكون كبير', 'ما نبيه يكون قدام', 'ما نبيه بالحوش', 'ما نبيه وسط الصالة', 'ما نبيه في السطح', 'ما أبغاه غالي', 'ما نبيه اكبر من الصالة', 'لا يكون مكشوف', 'ما يطل على الشارع', 'مو على الشارع', 'ما يزيد عن ٣٠ متر', 'ما نبي احد يشوفه', 'بعيد عن المجلس'];
  const layouts = [x => 'فيلا دورين\n' + x + '\n٤ غرف نوم', x => 'فيلا دورين، ٤ غرف نوم، ' + x + '، مجلس وصالة', x => 'فيلا دورين ٤ غرف نوم ' + x];
  for (const layout of layouts) for (const open of opens) for (const thing of things) for (const join of joins) {
    if (layout === layouts[2] && open === opens[4]) continue; // «٤ غرف نوم مسبح بس ما نبيه»: which of them he does not say
    for (const end of no) { if (/ها$/.test(end) !== /ة$/.test(thing)) continue; const text = layout(open(thing) + ' ' + join + ' ' + end); assert.equal(read(text, thing), 'no', text); assert.equal(read(text, 'غرف نوم'), 'yes', text); }
    for (const end of how) { const text = layout(open(thing) + ' ' + join + ' ' + end); const r = saidParts(text); assert.notEqual(read(text, thing), 'no', text); assert.ok(r.parts.some(x => !x.negated && x.quote.includes(thing)) || r.unread.some(u => u.includes(thing) && u.includes(end)), text); }
  }
  for (const text of ['نبي واجهة حجر بس ما نبيها رخام', 'الواجهة حلوة بس ما نبيها كلاسيك']) { const r = saidParts('فيلا دورين، ' + text); assert.ok(!r.parts.some(x => x.negated), text); assert.ok([...r.parts.map(x => x.quote), ...r.unread].some(q => q.includes(text.slice(text.indexOf('بس')))), text); }
  assert.deepEqual(saidParts('فيلا دورين، نبي قبو بس ما نبيه مواقف').unread, ['نبي قبو بس ما نبيه مواقف']);
  assert.equal(read('فيلا دورين، نبي مسبح والحين ما نبي قبو', 'قبو'), 'no'); assert.equal(read('فيلا دورين، نبي مسبح والحين ما نبي قبو', 'مسبح'), 'yes');
  assert.equal(read('المسبح والقبو ما نبيهم بالبيت', 'المسبح'), 'no'); assert.ok(!saidParts('المسبح والقبو ما نبيهم بالحوش').parts.some(r => r.negated));
});
check('a refusal, then «بس» and a wish for another thing: the wish is a wish, wherever he puts it', () => {
  const no = ['ما نبي قبو', 'بدون قبو', 'القبو ما نبيه', 'القبو مو لازم', 'لا يوجد قبو', 'لا نريد قبو'], layouts = [x => 'فيلا دورين\n' + x + '\n٤ غرف نوم', x => 'فيلا دورين، ' + x + '، مجلس وصالة', x => 'فيلا دورين. ' + x + '. تهوية جيدة'];
  const wish = [y => 'يكون فيها ' + y, y => 'يكون فيه ' + y, y => 'نبي ' + y, y => 'لازم ' + y, y => 'في السطح ' + y, y => 'بالحوش ' + y, y => 'على الشارع ' + y, y => 'لا تنسون ' + y, y => y + ' ضروري'];
  for (const layout of layouts) for (const first of no) for (const join of ['بس', 'لكن', 'ولكن']) for (const of of wish) for (const thing of ['مصعد', 'مشب', 'غرفة خادمة', 'مواقف سيارتين']) {
    const text = layout(first + ' ' + join + ' ' + of(thing)); assert.equal(read(text, thing), 'yes', text); assert.equal(read(text, 'قبو'), 'no', text);
  }
  for (const text of ['فيلا دورين بس يكون فيها مصعد', 'نبي قبو بس يكون فيه مصعد']) assert.ok(saidParts(text).parts.some(r => r.ids.includes('lift') && !r.negated), text);
  assert.deepEqual(saidParts('فيلا بس يكون المجلس كبير').parts.map(r => r.quote), ['فيلا', 'المجلس كبير']);
});
check('one or the other is a question, a figure stays with its own name, and «in every room» with the thing it counts', () => {
  const rows = text => saidParts(text).parts.map(r => (r.negated ? '✗' : '✓') + r.quote);
  assert.ok(!saidParts('عندنا ارض ٧٠٠ متر، فيلا ولا عمارة؟').parts.some(r => r.negated));
  for (const [text, said] of [['وش افضل قبو ولا ملحق؟', 'وش افضل قبو ولا ملحق'], ['فيلا دورين، نحتاج مصعد ولا لا؟', 'نحتاج مصعد ولا لا']]) assert.deepEqual(saidParts(text).unread, [said], text);
  assert.equal(read('فيلا دورين، ما نبي مسبح ولا قبو', 'قبو'), 'no'); assert.equal(read('فيلا دورين، المسبح ما نبيه ولا القبو؟', 'القبو'), 'no');
  for (const [text, ...want] of [
    ['بيت مساحة الارض ٤٠٠ الواجهة ٢٠ العمق ٢٠ الشارع ١٥', '✓مساحة الارض ٤٠٠', '✓الواجهة ٢٠ العمق ٢٠', '✓الشارع ١٥'],
    ['بيت الشارع الشمالي ٢٠ والغربي ١٢ المدخل الرئيسي شمال', '✓الشارع الشمالي ٢٠ والغربي ١٢', '✓المدخل الرئيسي شمال'],
    ['ابي بيت العمر ارض ٥٧٠ بحي الياسمين', '✓ارض ٥٧٠', '✓بحي الياسمين'], ['نبي ارض ٦٠٠ دورين وملحق', '✓ارض ٦٠٠', '✓دورين', '✓ملحق'], ['بيت ارض ٥٠٠ ٥ غرف نوم', '✓ارض ٥٠٠', '✓٥ غرف نوم'],
    ['فيلا دورين، ما نبي حمام في كل غرفة نوم', '✗ما نبي حمام في كل غرفة نوم'], ['فيلا دورين، ٤ غرف نوم وحمام بكل غرفة', '✓٤ غرف نوم', '✓حمام بكل غرفة'], ['عمارة ٣ ادوار، مصعد لكل شقة', '✓مصعد لكل شقة'],
    ['فيلا دورين، بدون واجهة زجاج وبدون مسبح', '✗بدون واجهة زجاج', '✗بدون مسبح'], ['فيلا دورين، ما نبي واجهة حجر نبي دهان', '✗ما نبي واجهة حجر', '✓دهان'], ['والسطح مفتوح وبدون اصنصير', '✓السطح مفتوح', '✗بدون اصنصير'],
  ]) for (const row of want) assert.ok(rows(text).includes(row), text + ' :: ' + rows(text).join(' | '));
});
check('what he wants done after a refusal begins at its own verb', () => {
  const rows = text => saidParts(text).parts.map(r => (r.negated ? '✗' : '✓') + r.quote);
  for (const first of ['شيلوا المقلط', 'بدون مقلط', 'المقلط ما نبيه', 'ما نبي مقلط', 'بدون نافورة', 'الغوا الممر']) for (const [verb, thing] of [['كبروا', 'المجلس'], ['نكبر', 'الصالة'], ['نوسع', 'المطبخ'], ['زيدوا', 'غرفة نوم'], ['حطوا', 'غرفة غسيل'], ['نضيف', 'مشب'], ['خلوا', 'السطح فاضي']]) {
    const text = 'فيلا دورين، ' + first + ' و' + verb + ' ' + thing; assert.ok(rows(text).includes('✓' + verb + ' ' + thing), text + ' :: ' + rows(text).join(' | '));
    if (/مقلط/.test(first)) assert.ok(rows(text).includes('✗' + first), text);
  }
  assert.ok(rows('فيلا دورين، ممنوع يطل المجلس على الصالة، وممنوع الحمام مقابل المطبخ').includes('✗ممنوع يطل المجلس على الصالة'));
});
check('a mood, a case or a refusal at the end of a long description without marks refuses nothing else (twenty-second look)', () => {
  const rows = text => saidParts(text).parts.map(r => (r.negated ? '✗' : '✓') + r.quote), none = (text, ...wishes) => {
    const got = rows(text); for (const wish of wishes) assert.ok(got.includes('✓' + wish), text + ' :: ' + wish + ' :: ' + got.join(' | '));
  };
  for (const head of ['فيلا دورين ', 'ابي بيت دورين ', 'عندي ارض ٤٠٠ متر ابي فيلا دورين ']) for (const no of ['ما نبي قبو', 'بدون قبو', 'ما احتاج ملحق'])
    for (const ask of ['ولو زادت المساحة وسعوا الصالة', 'واذا كفت الارض نبي حديقة', 'لو الارض صخرية', 'واذا فيه مجال مسبح صغير']) {
      none(head + '٤ غرف نوم ومجلس ومطبخ ' + no + ' ' + ask, '٤ غرف نوم', 'مجلس', 'مطبخ');
      assert.ok(saidParts(head + '٤ غرف نوم ومجلس ' + no + ' ' + ask).parts.some(r => r.negated) || saidParts(head + '٤ غرف نوم ومجلس ' + no + ' ' + ask).unread.some(u => u.includes(no)), no + ' ' + ask);
    }
  // How he feels rules out no thing: what he lists after it stays asked for.
  for (const mood of ['ما ابي شي مكلف', 'ما عندي فكرة عن التصميم', 'ما عندي مخطط', 'ما نبي شي كبير', 'ما ودنا الجيران يشوفونا', 'ما نحب الزحمة', 'ما نبي نصرف كثير'])
    for (const list of [' ابي ٤ غرف نوم ومجلس وصالة', ' نبي ٤ غرف نوم ومجلس وصالة', ' ٤ غرف نوم ومجلس وصالة', ' و٤ غرف نوم ومجلس وصالة', '، ٤ غرف نوم ومجلس وصالة'])
      for (const head of ['', 'فيلا دورين ', 'فيلا دورين، ']) none(head + mood + list, '٤ غرف نوم', 'مجلس', 'صالة');
  assert.ok(rows('كوفي شوب دور واحد وما نبي شي يحجب الواجهة').includes('✗ما نبي شي يحجب الواجهة'));
  // «الخلفية» names the garden, «كبير» says something of it.
  for (const [first, second] of [['المسبح', 'والحديقة الخلفية'], ['القبو', 'والمدخل الخلفي'], ['المصعد', 'والبلكونة الكبيرة'], ['الملحق', 'والحوش الامامي']]) for (const no of ['ما نبي ', 'لا نريد ', 'بدون '])
    assert.ok(!rows('فيلا دورين، ' + no + first + ' ' + second).some(r => r.startsWith('✓') && r.includes(second.slice(1))), no + first + ' ' + second);
  assert.ok(rows('بدون الملحق والحوش كبير').includes('✓الحوش كبير'));
  // What is on each floor, the exception to a refusal, and a refusal of a removal.
  none('فيلا دورين تحت مجلس وصالة ومطبخ بس فوق ٤ غرف نوم', '٤ غرف نوم', 'تحت مجلس', 'صالة'); none('عمارة تحت محلات وفوق شقق', 'تحت محلات', 'فوق شقق');
  assert.ok(rows('ما نبي بلكونات بس في غرفة النوم الرئيسية وحدة').includes('✗ما نبي بلكونات بس في غرفة النوم الرئيسية وحدة'));
  assert.ok(rows('المواقف مطلوبة بس من غير مسبح').includes('✗من غير مسبح')); none('مجلس وصالة ومطبخ بدون قبو ومواقف سيارتين', 'مواقف سيارتين');
  none('ما نبي نشيل القبو', 'ما نبي نشيل القبو'); none('لا تحذفون غرفة الخادمة ولا المجلس', 'المجلس');
  assert.deepEqual(saidParts('البيت الحالي ضيق علينا فيه ٣ غرف نوم ومجلس صغير والمطلوب بيت جديد ٦ غرف نوم').unread, ['البيت الحالي ضيق علينا فيه ٣ غرف نوم ومجلس صغير']);
});
check('a refusal that opens a clause of its own is of what follows it, and the thing before it stays (twenty-third look)', () => {
  const has = (text, name) => assert.ok(saidParts(text).parts.some(p => !p.negated && p.quote.includes(name)), text + ' :: ' + JSON.stringify(saidParts(text).parts.map(p => p.quote)));
  for (const [first, name] of [['المطبخ مغلق', 'المطبخ'], ['الحوش كبير', 'الحوش'], ['المدخل واسع', 'المدخل'], ['الدرج داخلي', 'الدرج'], ['مشب في الحوش', 'مشب'], ['درج ومصعد', 'مصعد']])
    for (const mark of ['، ', '\n', '. ', ' بس ', ' لكن ']) {
      for (const no of ['ما فيه داعي ل', 'ما له داعي ', 'مو لازم ', 'مو ضروري ', 'ما نبي ', 'بدون ']) for (const thing of ['مجلس نساء', 'صالة ثانية']) {
        const text = 'نبي فيلا دورين، ' + first + mark + no + thing; assert.equal(read(text, thing), 'no', text); has(text, name);
      }
      for (const no of ['ما له داعي نافورة', 'ما نبي ممرات طويلة', 'شيلوا الممر']) { const text = 'نبي فيلا دورين، ' + first + mark + no; has(text, name); assert.notEqual(read(text, name), 'no', text); }
    }
  // a room keeps its row before a refusal of something this page has no name for
  for (const [text, name] of [['نبي فيلا دورين\nمجلس رجال كبير\nما نبي ممرات', 'مجلس رجال كبير'], ['مجلس رجال كبير، الغوا الممر ووسعوا الصالة', 'مجلس رجال كبير'], ['مجلس كبير، لا نافورة', 'مجلس كبير'], ['مجلس كبير، ما عندي خبرة', 'مجلس كبير'], ['يكون فيها مصعد، ما له داعي النافورة', 'مصعد']]) has(text, name);
  // and a refusal that points back is still of the thing before it, or is asked about
  for (const [text, name] of [['القبو مو ضروري ٤ غرف نوم', 'القبو'], ['المسبح، ما له داعي', 'المسبح'], ['المسبح، ما له داعي الحين', 'المسبح'], ['الملحق، ماله لزوم البيت صغير', 'الملحق'], ['مسبح، شيلوا الفكرة', 'مسبح'], ['المسبح حلو بس ما نحتاجه مجلس رجال', 'المسبح'], ['المسبح حلو بس ما له داعي ومجلس رجال', 'المسبح'], ['الحديقة حلوة بس مو لازمة ونبي مجلس', 'الحديقة'], ['مسبح\nلا', 'مسبح']]) assert.equal(read(text, name), 'no', text);
  for (const text of ['المسبح\nما نبي مشاكل', 'مجلس كبير\nما نبي نوسعه']) assert.equal(saidParts(text).parts.length, 0, text);
});
check('a thing he names, praises and takes back is refused, and his next wishes are not (twenty-fourth look)', () => {
  const rooms = [['مجلس رجال وصالة ومطبخ', 'مجلس رجال'], ['٤ غرف نوم ومجلس كبير', 'غرف نوم'], ['نبي مجلس كبير', 'مجلس كبير']];
  for (const thing of ['المسبح', 'القبو', 'الملحق', 'المصعد', 'المقلط']) for (const praise of ['', ' حلو', ' زين', ' فكرة حلوة']) for (const but of [' بس ', ' لكن ', '، بس ']) for (const no of ['مو ضروري', 'مو لازم الحين', 'ما له داعي', 'ما نبيه', 'ما نحتاجه الحين', 'ما يلزمنا'])
    for (const [more, name] of rooms) for (const mark of [' ', '، ']) {
      const text = 'نبي فيلا دورين ' + thing + praise + but + no + mark + more; assert.equal(read(text, thing), 'no', text); assert.equal(read(text, name), 'yes', text);
    }
  for (const text of ['المسبح حلو، مو ضروري، ٤ غرف نوم', 'المسبح حلو، لكن ما نبيه، ٤ غرف نوم', 'المسبح حلو. مو ضروري الحين. نبي حديقة', 'المسبح حلو، مو ضروري مجلس رجال وصالة', 'المسبح حلو بس غالي وما نبيه', 'المسبح حلو بس مكلف، ما نبيه', 'فيلا دورين ٤ غرف نوم المسبح حلو بس ما نبيه الحين مجلس', 'نبي فيلا دورين المسبح بس ما له داعي عايلتنا صغيرة و٤ غرف نوم', 'المسبح بس ما له داعي العيال كبار']) assert.equal(read(text, 'المسبح'), 'no', text);
  // it is not taken back where another thing is refused after it, or where he says how it is to be
  for (const text of ['المسبح مهم بس ما نبي قبو', 'المسبح حلو بس مو لازم مجلس نساء', 'المسبح حلو، بس ما نبي ملحق', 'المسبح حلو، بس ما نبيه بالحوش', 'المسبح حلو، بس يكون صغير', 'المسبح حلو بس ما نبي نافورة', 'المسبح مهم لا تلغونه', 'المسبح مكلف بس نبيه', 'المسبح حلو، ما عندي مانع']) assert.equal(read(text, 'المسبح'), 'yes', text);
  for (const [text, name] of [['المصعد زين بس مو ضروري الدرج يكفي', 'المصعد'], ['المسبح، ما له داعي خسارة فلوس', 'المسبح'], ['مسبح، ما له داعي رفاهية', 'مسبح'], ['المسبح، ما له داعي العيال كبار', 'المسبح'], ['مصعد، ما له داعي وجوده', 'مصعد'], ['المصعد، مو محتاجين له', 'المصعد']]) assert.equal(read(text, name), 'no', text);
  // a refusal of a thing that has no name here, typed with «ة» or «ه», takes away nothing before it (tenth look at the second batch)
  for (const wish of ['فيها مصعد', 'درج ومصعد', 'المصعد', 'مجلس كبير']) for (const mark of ['، ', ' بس ']) for (const no of ['ما له داعي', 'مو محتاجين', 'غير مطلوب', 'لا نرغب في', 'ما نحتاج']) for (const other of ['نافورة', 'نافوره', 'ديكورات', 'خيمة']) {
    const text = 'نبي فيلا دورين، ' + wish + mark + no + ' ' + other; assert.equal(read(text, wish.split(' ').pop().replace(/^و(?=مصعد)/, '').replace('كبير', 'مجلس')), 'yes', text);
  }
});
check('a refusal of a thing without a name here, with no mark before it, parts from the wish before it', () => {
  for (const [wish, name] of [['مسبح', 'مسبح'], ['فيها مصعد', 'مصعد'], ['مجلس كبير', 'مجلس'], ['غرفة سائق', 'سائق']]) for (const no of ['ما نبي', 'مو محتاجين', 'ما له داعي', 'غير مطلوب']) for (const other of ['نافورة', 'ديكورات', 'ممرات طويلة']) {
    const text = 'نبي فيلا دورين ' + wish + ' ' + no + ' ' + other;
    assert.equal(read(text, name), 'yes', text); assert.notEqual(read(text + ' وقبو', 'قبو'), 'yes', text); assert.equal(read(text + ' و٤ غرف نوم', 'غرف نوم'), 'yes', text); assert.equal(read(text + ' وصالة ومطبخ', 'مطبخ'), 'yes', text);
  }
  for (const text of ['مسبح ما نبيه', 'مسبح ما له داعي وجوده', 'المصعد، الصراحة ما له داعي', 'مسبح، بصراحة ما نبيه', 'المسبح حلو، بس الصراحة ما نحتاجه', 'المسبح: لا (المصعد: نعم)']) assert.equal(read(text, text.includes('المصعد،') ? 'المصعد' : 'مسبح'), 'no', text);
  for (const [text, name] of [['المسبح: لا (المصعد: نعم)', 'المصعد'], ['المسبح: لا (الملحق جنب البيت)', 'الملحق'], ['المسبح، بصراحة مو لازم مجلس نساء', 'المسبح']]) assert.equal(read(text, name), 'yes', text);
  const long = 'فيها مصعد ما نبي نافورة وملحق '.repeat(900), at = performance.now(); saidParts(long); assert.ok(performance.now() - at < 6000);
});
check('when, why and for whom he does without a thing is no second thing refused (twenty-fifth look)', () => {
  for (const thing of ['المسبح', 'القبو', 'المصعد', 'المقلط']) for (const open of [' ', ' (', ' - ', '، ']) for (const no of ['غير مطلوب', 'مو ضروري', 'مو لازم']) for (const why of ['بالوقت الحالي', 'هالسنة', 'بهالمرحلة', 'مبدئيا', 'لاننا كبار', 'لعائلتنا', 'للعيال', 'لارتفاع التكلفة', 'لضيق الارض', 'لخصوصية البيت', 'لوجود نادي']) {
    const text = 'نبي فيلا دورين\n' + thing + open + no + ' ' + why + (open === ' (' ? ')' : '') + '\n٤ غرف نوم';
    assert.notEqual(read(text, thing), 'yes', text); assert.equal(read(text, 'غرف نوم'), 'yes', text);
  }
  for (const text of ['نبي فيلا دورين، المسبح (غير مطلوب بالوقت الحالي)، ٤ غرف نوم', 'المسبح غير ضروري لعائلتنا', 'المسبح - غير مطلوب لضيق الأرض', 'المسبح مو ضروري للعيال', 'المسبح مهم بس مو ضروري الحين']) assert.equal(read(text, 'المسبح'), 'no', text);
  assert.equal(read('لازم مسبح، ما فيه داعي لبيت شواء', 'مسبح'), 'yes');
  for (const [text, name] of [['الدرج ما له داعي دام دور واحد', 'الدرج'], ['المصعد مو ضروري مادام البيت دورين', 'المصعد'], ['المسبح حلو بس مو ضروري الحين نخليه بعدين، اهم شي المجلس', 'المسبح'], ['القبو حلو بس مو لازم الحين نسويه بعدين ٤ غرف نوم', 'القبو']]) assert.equal(read(text, name), 'no', text);
  assert.equal(read('القبو حلو بس مو لازم الحين نسويه بعدين ٤ غرف نوم', 'غرف نوم'), 'yes'); assert.equal(read('الدرج ما له داعي دام دور واحد', 'دور واحد'), 'yes'); assert.equal(read('المصعد، ما له داعي النافورة', 'المصعد'), 'yes');
  // «مهم بس مو لازم X» and «… ٥ غرف نوم، ٤ تكفي» can only refuse what follows
  for (const thing of ['المسبح مهم', 'المصعد مهم جدا', 'المسبح حلو']) for (const no of ['بس مو لازم', 'لكن ما له داعي']) for (const [next, name] of [...(thing.includes('مهم') ? [['صالة كبيرة', 'صالة'], ['مجلس وصالة كبار', 'مجلس']] : []), ['٥ غرف نوم، ٤ تكفي', '٥ غرف نوم'], ['٣ حمامات، حمامين تكفي', '٣ حمامات']]) {
    const text = 'نبي فيلا دورين ' + thing + ' ' + no + ' ' + next; assert.equal(read(text, thing.split(' ')[0]), 'yes', text); assert.equal(read(text, name), 'no', text);
  }
  // his next list may open with a yard, parking or a maid's room; and what he takes back may be a room of its own kind
  for (const thing of ['المسبح حلو', 'المصعد زين', 'القبو', 'المطبخ الخارجي حلو', 'مجلس الحريم حلو', 'غرفة السائق حلوة']) for (const no of ['مو ضروري', 'ما له داعي الحين', 'ما نحتاجه الحين']) for (const list of ['حوش كبير ومجلس رجال وصالة ومطبخ', 'مواقف سيارتين ومجلس رجال وصالة كبيرة', 'مجلس رجال وصالة']) {
    const text = 'نبي فيلا دورين ' + thing + ' بس ' + no + ' ' + list + ' و٤ غرف نوم'; assert.equal(read(text, thing.split(' ').slice(0, /^(?:ال)?(?:مسبح|مصعد|قبو)/.test(thing) ? 1 : 2).join(' ')), 'no', text);
    for (const name of ['مجلس رجال', 'صالة', 'غرف نوم']) assert.equal(read(text, name), 'yes', text);
  }
  // the next sentence never changes this one
  for (const next of ['، ما نبي قبو', '\nما نبي قبو', '. الميزانية محدودة', '، المدخل من الشمال']) { assert.equal(read('مجلس كبير بس ما له داعي المسبح' + next, 'مجلس كبير'), 'yes', next); assert.equal(read('مجلس كبير بس ما له داعي المسبح' + next, 'المسبح'), 'no', next); }
});
check('how a thing need not be made, an answer with its reason, and a refusal in a text without marks (twenty-sixth look)', () => {
  // «مو لازم نسويه كبير» is about its size; «نسويه هالسنة», «نخليه لبعدين» leave it for later
  for (const thing of ['المسبح', 'المصعد', 'الملحق']) for (const join of [' مهم بس ', ' حلو لكن ', ' مهم، ', ' حلو. ']) for (const how of ['نسويه كبير', 'نحطه بالنص', 'نبنيه جنب المجلس', 'نخليه مفتوح']) for (const no of ['مو لازم', 'مو ضروري']) {
    const text = 'نبي فيلا دورين ' + thing + join + no + ' ' + how, seen = reviewBrief(text);
    assert.ok([...seen.facts, ...seen.unread].some(row => row.includes(no + ' ' + how)), text);   // his words, never cut before «كبير»
  }
  for (const text of ['المسبح حلو بس مو لازم نسويه', 'المسبح حلو بس مو لازم نسويه هالسنة، ٤ غرف نوم', 'المسبح حلو بس مو ضروري نخليه لبعدين ونبي حديقة']) assert.equal(read(text, 'المسبح'), 'no', text);
  // «… ٤ غرف نوم وصالة تكفينا» is what he lives with; only a second, smaller count refuses the first
  for (const thing of ['المسبح حلو', 'القبو زين', 'الملحق حلو']) for (const no of ['بس مو ضروري', 'بس ما له داعي']) for (const enough of ['تكفي', 'تكفينا']) {
    const text = 'نبي فيلا دورين ' + thing + ' ' + no + ' ٤ غرف نوم ومجلس وصالة ' + enough; assert.equal(read(text, thing.split(' ')[0]), 'no', text);
    for (const name of ['٤ غرف نوم', 'مجلس', 'صالة']) assert.equal(read(text, name), 'yes', text);
  }
  for (const end of ['يكفي', 'يكفينا']) { assert.equal(read('المصعد حلو بس مو ضروري الدرج ' + end, 'المصعد'), 'no'); assert.equal(read('المصعد حلو بس مو ضروري الدرج ' + end, 'الدرج'), 'yes'); }
  // an answer, and its reason in a bracket
  for (const thing of ['المسبح', 'المصعد', 'القبو']) for (const mark of [': ', '؟ ']) for (const no of ['لا', 'ما نحتاجه', 'مو ضروري', 'غير مطلوب']) for (const why of ['ما فيه مساحة', 'الميزانية محدودة', 'البيت دورين', 'التكلفة عالية', 'عندنا عيال']) {
    const text = 'نبي فيلا دورين\n' + thing + mark + no + ' (' + why + ')\n٤ غرف نوم'; assert.notEqual(read(text, thing), 'yes', text); assert.equal(read(text, 'غرف نوم'), 'yes', text);
  }
  assert.equal(read('المسبح: لا (المصعد: نعم)', 'المصعد'), 'yes'); assert.equal(read('المصعد: نعم (مو ضروري زجاج)', 'المصعد'), 'yes');
  // but a list under a refusal is refused, whatever stands before it: only «:» and «؟» ask for an answer
  for (const before of ['نبي فيلا دورين', '٤ غرف نوم', 'مجلس وصالة ومطبخ', 'المجلس كبير', 'المسبح مهم']) for (const mark of ['، ', '. ', '\n']) for (const no of ['غير مطلوب', 'مو ضروري', 'بدون', 'لا نحتاج']) for (const [one, two] of [['سور', 'مصعد'], ['حديقة', 'قبو'], ['محلات', 'مصعد']]) {
    const text = before + mark + no + ' (' + one + '، ' + two + ')'; assert.equal(read(text, one), 'no', text); assert.equal(read(text, two), 'no', text);
    if (before === 'المسبح مهم') assert.equal(read(text, 'المسبح'), 'yes', text);
  }
  // typed or spoken with no mark: the refusal is of the thing before it, and his next room stays
  for (const open of ['نبي فيلا دورين ٤ غرف نوم مجلس وصالة', 'ارض ٤٠٠ متر نبي فيلا دورين مجلس رجال كبير مطبخ مغلق', 'محتاج تصميم بيت دورين الواجهة حجر']) for (const thing of ['المسبح', 'القبو', 'المصعد', 'المشب']) for (const no of ['مو ضروري', 'ما له داعي', 'مو لازم', 'غير مطلوب']) for (const next of ['غرفة خادمة', 'حوش كبير', 'مواقف سيارتين', 'مستودع', 'غرفة غسيل', 'مدخل مستقل', 'مطبخ خارجي']) {
    const text = [open, thing, no, next].join(' '); assert.equal(read(text, thing), 'no', text); assert.equal(read(text, next), 'yes', text);
  }
  // … and what stood before it is not refused with it, though it runs into its name: «٤ غرف نوم المسبح ما نبيه»
  for (const [before, name] of [['٤ غرف نوم', 'غرف نوم'], ['مجلس', 'مجلس'], ['صالتين', 'صالتين'], ['مجلس ومطبخ', 'مطبخ'], ['حوش كبير', 'حوش'], ['مواقف سيارتين', 'مواقف'], ['حمامين', 'حمامين'], ['غرفة خادمة فوق', 'غرفة خادمة'], ['مستودع تحت الدرج', 'مستودع'], ['صالة تطل على الحوش', 'صالة']]) for (const thing of ['المسبح', 'المصعد', 'المشب', 'المقلط']) for (const no of ['ما نبيه', 'ما نحتاجه الحين', 'مو ضروري', 'ما له داعي']) for (const after of ['', ' وغرفة ضيوف', ' المدخل من الشمال', ' لان الميزانية محدودة']) {
    const text = 'نبي فيلا دورين ' + before + ' ' + thing + ' ' + no + after; assert.equal(read(text, thing), 'no', text); assert.equal(read(text, name), 'yes', text);
  }
  // one name of two words stays one: the pool's bathroom, the basement's stair
  for (const [text, name] of [['حمام المسبح ما نبيه', 'حمام المسبح'], ['درج القبو مو ضروري', 'درج القبو'], ['غرفة المصعد ما نبيها', 'غرفة المصعد'], ['ملحق وغرفة الخادمة غير مطلوبة', 'غرفة الخادمة']]) assert.equal(read('نبي فيلا دورين ' + text, name), 'no', text);
  for (const said of ['ارض عشرين في خمسة وعشرين', 'ارض خمسة وعشرين في ثلاثين', 'ارض اربعمية وخمسين متر', 'ارض ثلاثمية وستين']) { const seen = shown('عندي ' + said + ' ابي دورين وملحق'); assert.ok(seen.some(row => row.includes(said)), said); assert.ok(seen.some(row => row.endsWith('· دورين')), said); }
  // but where he asks for the thing, the refusal is of what follows
  for (const wish of ['نبي المسبح', 'اهم شي المصعد', 'لا تنسون المصعد', 'يهمنا المسبح', 'نبي نكبر الملحق', 'المهم المسبح ضروري']) for (const next of ['غرفة خادمة', 'حوش كبير', 'مدخل مستقل']) {
    const text = 'نبي فيلا دورين ٤ غرف نوم ' + wish + ' مو لازم ' + next, thing = wish.match(/ال(?:مسبح|مصعد|ملحق)/u)[0]; assert.notEqual(read(text, thing), 'no', text); assert.notEqual(read(text, next), 'yes', text);
  }
});
check('what a thing need not be like ends there, sides said in words are figures, and «ولا» refuses its own thing (twenty-seventh look)', () => {
  const rooms = [['و٤ غرف نوم ومجلس وصالة', ['غرف نوم', 'مجلس', 'صالة']], ['ثلاث غرف نوم وصالة ومطبخ', ['غرف نوم', 'صالة', 'مطبخ']], ['ومواقف سيارتين وغرفة خادمة', ['مواقف', 'غرفة خادمة']]];
  for (const wish of ['نبي مسبح', 'المسبح مهم', 'فيلا دورين فيها مسبح']) for (const how of ['بس مو كبير', 'بس مو لازم يكون كبير', 'بس مو لازم نسويه الحين', 'لكن مو قدام', 'بس ما أبيه كبير', 'مو كبير', 'بس مو كبير ولا فخم']) for (const [list, names] of rooms) for (const tail of ['', '\nبدون قبو']) {
    const text = wish + ' ' + how + ' ' + list + tail; for (const name of names) assert.equal(read(text, name), 'yes', text + ' :: ' + name);
  }
  for (const [text, name] of [['ابي بيت مو كبير ثلاث غرف نوم وصالة ومطبخ', 'مطبخ'], ['نبي حوش بس مو كبير وملحق ومسبح', 'ملحق'], ['نبي مسبح بس مو قدام ومجلس وصالة', 'مجلس'], ['فيلا دورين فيها مجلس وصالة ومطبخ وحديقة بس مو كبيرة ومواقف سيارتين وغرفة خادمة', 'غرفة خادمة']]) assert.equal(read(text, name), 'yes', text);
  assert.ok(shown('نبي مسبح بس مو كبير و٤ غرف نوم').some(r => r.includes('مسبح بس مو كبير')));
  // «عشرين في خمسة عشر» is 20 × 15, read like the figures
  const sig = text => saidParts(text).parts.map(p => p.ids.join('+') + p.negated).join('|') + saidParts(text).unread.length;
  for (const [said, figures] of [['عشرين في خمسة عشر', '20 في 15'], ['خمسة عشر في عشرين', '15 في 20'], ['خمسة وعشرين في ثلاثين', '25 في 30'], ['عشرة في ثمانية عشر', '10 في 18']]) for (const before of ['ارض ', 'عندي ارض ', 'مجلس ', 'مستودع ', 'نبي فيلا دورين ما نبي قبو ارض ']) for (const after of ['', ' الشارع شمالي', ' متر', ' ابي فيلا دورين', ' خمس غرف نوم', ' ما نبي قبو', '، ٤ غرف نوم']) assert.equal(sig(before + said + after), sig(before + figures + after), before + said + after);
  for (const [text, asked] of [['ارض عشرين في خمسة عشر ابي فيلا دورين', '20 × 15'], ['ارض خمسة عشر في ثلاثين ابي فيلا دورين', '15 × 30'], ['ارض عشرين في خمسة ابي فيلا دورين', '20 × 5']]) assert.ok(reviewBrief(text).questions.some(q => q.label.includes(asked)), text + ' :: ' + reviewBrief(text).questions.map(q => q.label));
  assert.equal(shown('عندي ارض عشرين في ثلاثين الشارع شمالي').filter(r => r.startsWith('الأرض')).length, 1);
  assert.ok(shown('عمارة خمسة عشر شقة').includes('الشقق · خمسة عشر شقة'));
  // each «ولا» refuses its own thing, and what he counts after it he wants
  for (const no of ['ما نبي', 'بدون', 'لا نبي', 'ما نحتاج']) for (const nor of [' ولا ', ' ولا نبي ']) for (const [more, names] of [['ومواقف سيارتين', ['مواقف']], ['ومواقف سيارتين وغرفة خادمة', ['مواقف', 'غرفة خادمة']], ['و٤ غرف نوم', ['غرف نوم']], ['ومجلس وصالة ومطبخ', ['مجلس', 'صالة', 'مطبخ']]]) {
    const text = 'فيلا دورين ' + no + ' ملحق' + nor + 'قبو ' + more; for (const name of names) assert.equal(read(text, name), 'yes', text + ' :: ' + name); for (const name of ['ملحق', 'قبو']) assert.equal(read(text, name), 'no', text + ' :: ' + name);
  }
  assert.equal(read('ما نبي قبو ولا ملحق ومسبح', 'مسبح'), 'no');
});
check('a word more on what a thing need not be like, and «ولا شي … نبي», refuse nothing after them (twenty-eighth look)', () => {
  const rooms = [['ومجلس وصالة ومطبخ', ['مجلس', 'صالة', 'مطبخ']], ['و٤ غرف نوم ومواقف سيارتين', ['غرف نوم', 'مواقف']], ['٤ غرف نوم وغرفة خادمة', ['غرف نوم', 'غرفة خادمة']]];
  for (const wish of ['نبي مسبح', 'ابي فيلا دورين فيها حوش']) for (const how of ['كبير', 'عميق', 'مرتفع', 'ضخم']) for (const more of ['', ' عشان العيال', ' عشان ما نتعب', ' لانه يكلف', ' يعني وسط', ' على قدنا', ' مثل بيوت اليوم', ' وايد', ' قدام الناس']) for (const [list, names] of rooms) {
    const text = wish + ' بس مو ' + how + more + ' ' + list; for (const name of names) assert.equal(read(text, name), 'yes', text + ' :: ' + name);
  }
  // what he refuses after it is refused, and «بس ما نبي مجلس» is no word on the thing before it
  for (const more of ['', ' عشان العيال', ' لانه يكلف', ' يعني وسط']) for (const [next, name] of [['وما نبي قبو', 'قبو'], ['وبدون مصعد', 'مصعد'], ['ومصعد ما نبيه', 'مصعد'], ['ولا نبي ملحق', 'ملحق']]) assert.equal(read('نبي مسبح بس مو كبير' + more + ' ' + next, name), 'no', more + next);
  assert.notEqual(read('نبي مسبح بس ما نبي مجلس نساء وصالة كبيرة', 'مجلس'), 'yes');
  assert.ok(shown('نبي بيت مو كبير ولا صغير شي وسط ثلاث غرف للعيال ومجلس للرجال').includes('المجالس · مجلس للرجال'));
  for (const [text, name] of [['ما نبي مسبح ولا شي يكلف نبي ٤ غرف نوم ومجلس وصالة', 'مجلس'], ['ما نبي ملحق ولا شي زايد ابي مجلس كبير وصالة ومطبخ', 'مطبخ'], ['بدون قبو ولا شي ثاني نبي مواقف سيارتين', 'مواقف']]) assert.equal(read(text, name), 'yes', text);
  assert.equal(read('ما نبي مسبح ولا شي يكلف نبي ٤ غرف نوم', 'مسبح'), 'no');
  // a reason that holds a refusal of its own: what is joined in it stays refused
  for (const lead of ['نبي بيت', 'ابي فيلا دورين']) for (const how of ['كبير', 'ضخم']) for (const why of ['لان', 'عشان']) for (const no of ['ما عندنا', 'ما نبي', 'ما نحتاج', 'بدون']) for (const [things, name] of [['خدم وسواق', 'سواق'], ['عمارة وشقق', 'شقق'], ['فيلا وملحق', 'ملحق']]) {
    const text = lead + ' بس مو ' + how + ' ' + why + ' ' + no + ' ' + things; assert.notEqual(read(text, name), 'yes', text);
  }
  assert.equal(read('نبي حوش بس مو كبير عشان العيال وبدون نوافير ومسبح', 'مسبح'), 'no');
  assert.equal(read('نبي مجلس بس مو كبير لان ما نبي فيلا وملحق', 'ملحق'), 'no');
  assert.equal(read('نبي مجلس بس مو مرتفع عشان ما نتعب و٣ غرف نوم', 'غرف نوم'), 'yes');
});
check('a refusal under a condition, and what another house has, are shown whole and asked about', () => {
  const alone = (text, said) => { const r = saidParts(text); assert.ok(r.unread.includes(said), text + ' :: ' + JSON.stringify(r.unread)); return r; };
  for (const said of ['ولو زادت التكلفة شيلوا المسبح والمصعد', 'اذا زادت التكلفة، شيلوا المسبح', 'اذا الارض ما تكفي ما نبي حديقة', 'لو الميزانية ما تسمح بدون قبو', 'احذفوا المسبح لو زادت التكلفة']) assert.ok(!alone('فيلا دورين ٣٠٠ متر، ' + said, said).parts.some(r => r.negated), said);
  for (const [said, more, name] of [['كان عندنا مسبح في بيتنا القديم وما استفدنا منه', 'نبي حديقة', 'حديقة'], ['بيتنا القديم فيه قبو يغرق كل شتاء', 'نبي ملحق', 'ملحق'], ['بيت جارنا فيه مصعد بس ما يحتاجونه', 'نبي درج واسع', 'درج']]) { const text = 'فيلا دورين، ' + said + '، ' + more; assert.deepEqual(alone(text, said).parts.map(r => r.ids[0]).length, 3, text); assert.equal(read(text, name), 'yes', text); }
  for (const [text, name, want] of [['لو سمحتم نبي فيلا دورين بدون قبو ومع مصعد', 'مصعد', 'yes'], ['لو سمحت ما نبي مسبح', 'مسبح', 'no'], ['فيلا دورين، ما نبي قبو لو سمحت', 'قبو', 'no'], ['فيلا دورين، اذا فيه مجال نبي مسبح', 'مسبح', 'yes'], ['فيلا دورين، ما نبي قبو اذا كان مكلف', 'قبو', 'no'], ['بيت اخوي فيه مسبح ونبي مثله', 'مسبح', 'yes'], ['فيلا دورين، المسبح داخلي لو تكفي المساحة', 'المسبح', 'yes']]) assert.equal(read(text, name), want, text);
  assert.ok(saidParts('فيلا دورين، لو تسمح المساحة مصعد').parts.some(r => r.quote === 'لو تسمح المساحة مصعد'));
});
check('after «بدون» and one thing, what he counts or describes is not refused', () => {
  for (const before of ['فيلا دورين ', 'فيلا دورين، ', 'ارض ٤٠٠ متر\n']) for (const first of ['بدون قبو', 'ما نبي ملحق', 'بدون ممرات ضايعة', 'بدون زخارف', 'بدون نافورة']) {
    for (const [more, name] of [['ومواقف سيارتين', 'مواقف'], ['ومواقف ٣ سيارات', 'مواقف'], ['ومصعد واحد', 'مصعد'], ['والحوش كبير', 'الحوش'], ['و٤ غرف نوم ومجلس', 'غرف نوم'], ['ومجلس وصالة ومطبخ', 'مجلس']]) { const text = before + first + ' ' + more; assert.equal(read(text, name), 'yes', text); }
    for (const more of ['وحوش كبير', 'وحديقة كبيرة ومسبح', 'ومجلس كبير']) { const text = before + first + ' ' + more; assert.ok(saidParts(text).unread.includes(first + ' ' + more), text + ' :: ' + saidParts(text).unread); }
  }
  for (const detail of ['زخارف', 'تكلف', 'اعمدة', 'ممرات ضايعة']) { const text = 'فيلا دورين بدون ' + detail + ' ومسبح'; assert.ok(!saidParts(text).parts.some(r => r.negated), text); assert.ok(saidParts(text).unread.some(u => u.includes('مسبح')), text); }
  assert.equal(read('فيلا دورين بدون قبو ومسبح', 'مسبح'), 'no'); assert.equal(read('فيلا دورين بدون نافورة ومسبح', 'مسبح'), 'no'); assert.equal(read('فيلا دورين، ما نبي مسبح وملعب وحديقة', 'حديقة'), 'no');
});
check('a very long description is read in a moment', () => {
  const text = (LONG + '\n').repeat(60), from = performance.now();
  saidParts(text);
  assert.ok(performance.now() - from < 4000);
  for (const said of ['فيلا دورين وملحق علوي مع مجلس رجال كبير ومطبخ وصالة على أرض 20 في 25 شارع شمالي ', 'ما نبيه مكلف لا نحتاجه ', 'القبو: لا المسبح: لا المصعد: نعم الملحق: غير مطلوب ']) {
    const at = performance.now();
    saidParts(said.repeat(Math.ceil(40000 / said.length)));
    assert.ok(performance.now() - at < 6000, said);
  }
});

console.log(passed + ' checks passed');
