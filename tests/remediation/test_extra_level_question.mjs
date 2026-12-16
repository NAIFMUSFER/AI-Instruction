// FB-41 (1): the page reads an annex or a roof room as the server does
// (acs_brief_check.extra_level / extra_level_conflict): the brief's storey count beside one is
// not filled into the form, and the same count typed is asked about in the owner's words
// before anything starts. test_extra_level_question.py holds the server's side.
import assert from 'node:assert/strict';
import {analyzeBrief, buildBriefProgram, buildStatedProgram, statesExtraLevel, extraLevelWords} from '../../public/app/core/brief-program.mjs';

let passed = 0;
const check = (name, fn) => { fn(); passed++; console.log('PASS ' + name); };
const MAID = 'السلام عليكم، ابي فيلا دورين على ارض 20 في 25 م. ابي خمس غرف نوم كلها فوق وكل غرفة بحمامها. وغرفة الشغالة بالسطح.';
const ANNEX = 'أرغب في تصميم فيلا من دورين مع ملحق علوي على أرض 20 × 25 م.';
const levels = brief => analyzeBrief(brief).candidates.filter(c => c.metric === 'level_count').map(c => c.expected);

check('roof words are an extra storey; their negation is not', () => {
  for (const [text, extra] of [['فيلا دورين وغرفة الشغالة بالسطح', true], ['فيلا دورين وغرفة سطح', true],
    ['فيلا دورين وغرفة غسيل في السطح', true], ['فيلا دورين مع روف', true], ['فيلا دورين مع ملحق علوي', true],
    ['فيلا دورين بدون ملحق', false], ['فيلا دورين بدون سطح', false], ['فيلا دورين بدون غرفة سطح', false],
    ['فيلا دورين والسطح للخدمات والصيانة', false], ['فيلا دورين وسطح الماء 3 × 7', false],
    ['فيلا دورين وخزان على السطح', false], ['فيلا دورين وخزان بالسطح', false],
    ['فيلا دورين مع ألواح طاقة شمسية فوق السطح', false]])
    assert.equal(statesExtraLevel(text), extra, text);
  assert.equal(statesExtraLevel('عمارة ثلاثة أدوار ومواقف في القبو'), true);
  assert.equal(statesExtraLevel('عمارة ثلاثة أدوار ومواقف في القبو', true), false, 'a basement is not above');
});

check('the brief\'s count beside an annex or roof room is not filled in; beside a basement it still is', () => {
  assert.deepEqual(levels(MAID), []);
  assert.deepEqual(levels(ANNEX), []);
  assert.deepEqual(levels('فيلا دورين والسطح للخدمات على أرض 20 × 25 م'), [2]);
  assert.deepEqual(levels('عمارة سكنية ثلاثة أدوار، مواقف في القبو'), [3]);
  assert.equal(extraLevelWords(MAID), 'وغرفة الشغالة بالسطح');
  assert.equal(extraLevelWords(ANNEX), 'ملحق علوي');
});

check('the same count typed is asked in his words before anything starts; one that takes it in is not', () => {
  const SHORT = 'فيلا دورين على ارض 20 في 25 م. وغرفة الشغالة بالسطح.';
  const form = lv => ({brief: SHORT, type: 'residential', width: 20, depth: 25, levels: lv});
  assert.throws(() => buildBriefProgram(form(2)), e => e.code === 'BRIEF_EXTRA_LEVEL_UNCLEAR'
    && e.message.includes('«دورين»') && e.message.includes('«وغرفة الشغالة بالسطح»') && e.message.includes('عدد الأدوار 3'));
  assert.equal(buildBriefProgram(form(3)).requirements.find(r => r.metric === 'level_count').expected, 3);
  assert.doesNotThrow(() => buildBriefProgram({...form(2), brief: 'فيلا دورين بدون ملحق على ارض 20 في 25 م'}));
  assert.throws(() => buildStatedProgram({brief: ANNEX, levels: 2}), e => e.code === 'BRIEF_EXTRA_LEVEL_UNCLEAR');
  assert.doesNotThrow(() => buildStatedProgram({brief: ANNEX, levels: 3}));
});

console.log('EXTRA LEVEL QUESTION: ' + passed + ' passed');
