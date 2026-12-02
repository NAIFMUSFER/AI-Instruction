import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {spawnSync} from 'node:child_process';

// Live 2026-11-29 (QA): a hospital design ran 35-40 minutes while its card still
// said «والمعتاد ١٥ إلى ٣٠ دقيقة», and «مضت 2 دقيقة» broke Arabic number
// agreement. The words come from one block of the shipped module, read here as
// the browser runs it.
const source = fs.readFileSync('public/app/ui/connected-workspace.mjs', 'utf8');
const start = source.indexOf('export function minutesText(');
const end = source.indexOf('function progressTick(');
assert.ok(start > 0 && end > start, 'the progress words are found before progressTick');
const context = vm.createContext({});
vm.runInContext(source.slice(start, end).replace(/export (function|const) /g, '$1 ')
  + ';globalThis.minutesText=minutesText;globalThis.designerNote=designerNote;globalThis.USUAL=DESIGN_USUAL_MINUTES;globalThis.designsText=designsText;', context);
const {minutesText, designerNote, USUAL, designsText} = context;

// 1 دقيقة واحدة · 2 دقيقتان · 3-10 دقائق · 11 فأكثر دقيقة.
const words = {0: 'أقل من دقيقة', 1: 'دقيقة واحدة', 2: 'دقيقتان', 3: '3 دقائق', 7: '7 دقائق', 10: '10 دقائق',
  11: '11 دقيقة', 15: '15 دقيقة', 30: '30 دقيقة', 35: '35 دقيقة', 99: '99 دقيقة', 100: '100 دقيقة',
  101: '101 دقيقة', 102: '102 دقيقة', 103: '103 دقائق', 110: '110 دقائق', 111: '111 دقيقة', 180: '180 دقيقة'};
for (const [n, text] of Object.entries(words)) assert.equal(minutesText(Number(n)), text, n + ' minutes');
assert.equal(minutesText(2.9), 'دقيقتان', 'whole minutes, rounded down');
for (const odd of [-4, NaN, undefined, null, 'x']) assert.equal(minutesText(odd), 'أقل من دقيقة', String(odd));
assert.ok(!Object.values(words).some(text => /^(1|2) /.test(text)), 'never «1 دقيقة» or «2 دقيقة»');
console.log('PASS minutes in Arabic counting: دقيقة واحدة، دقيقتان، 3-10 دقائق، 11 فأكثر دقيقة');

// Up to the usual 30 minutes: the working minutes and the usual time.
assert.equal(USUAL, 30);
assert.equal(designerNote(2), ' مضت دقيقتان من عمل المصمم، والمعتاد 15 إلى 30 دقيقة.');
assert.equal(designerNote(15, 15 * 60), ' مضت 15 دقيقة من عمل المصمم، والمعتاد 15 إلى 30 دقيقة.');
assert.equal(designerNote(30, 30 * 60), ' مضت 30 دقيقة من عمل المصمم، والمعتاد 15 إلى 30 دقيقة.', 'at 30 it is still the usual');
// Owner journey 2026-11-30: «مضت 13 دقيقة… ١٥ إلى ٣٠» mixed two digit styles in one line.
for (const m of [0, 1, 2, 13, 29, 30, 35]) assert.doesNotMatch(designerNote(m), /[٠-٩]/, 'one digit style: ' + designerNote(m));
// Past 30 minutes of work, or of waiting since it was sent: longer than usual, still working.
const longer = ' مضت 35 دقيقة من عمل المصمم. يستغرق هذا التصميم أطول من المعتاد؛ ما زال يعمل ويمكنك المغادرة والعودة.';
assert.equal(designerNote(35), longer);
assert.equal(designerNote(28, 31 * 60), ' مضت 28 دقيقة من عمل المصمم. يستغرق هذا التصميم أطول من المعتاد؛ ما زال يعمل ويمكنك المغادرة والعودة.',
  'the time since it was sent counts: the provider\'s working minutes can lag the owner\'s wait');
assert.ok(!designerNote(40).includes('15 إلى 30'), 'no promise of the usual time once past it');
console.log('PASS the designer\'s progress line says the usual 15 to 30 minutes until it is past them, then that it takes longer and is still working');

// Owner 2026-11-30: the free trial's designs a day are said with the server's own
// number (designer_daily_limit), counted as the server's refusal counts them.
const designs = {1: 'تصميم كامل واحد', 2: 'تصميمان كاملان', 3: '٣ تصاميم كاملة', 10: '١٠ تصاميم كاملة',
  11: '١١ تصميمًا كاملًا', 99: '٩٩ تصميمًا كاملًا', 100: '١٠٠ تصميم كامل', 105: '١٠٥ تصاميم كاملة'};
for (const [n, text] of Object.entries(designs)) assert.equal(designsText(Number(n)), text, n + ' designs');
// The page and the server's refusal (acs_designer_workspace.designs_text) say it alike.
const counts = [1, 2, 3, 5, 10, 11, 12, 99, 100, 101, 103, 111, 1000];
const server = spawnSync('python3', ['-c', 'import json,sys;import acs_designer_workspace as D;print(json.dumps([D.designs_text(n) for n in json.load(sys.stdin)]))'],
  {input: JSON.stringify(counts), encoding: 'utf8', env: {...process.env, PYTHONPATH: '.'}});
assert.equal(server.status, 0, server.stderr);
assert.deepEqual(counts.map(n => designsText(n)), JSON.parse(server.stdout));
console.log('PASS the free trial\'s designs a day in Arabic counting, as the server words its refusal');

// Launch test 2026-12-02: «آخر تحديث من الخادم قبل 0 ثانية» and «قبل 3 ثانية».
// A fresh answer is «الآن»; after that the seconds and minutes are counted in Arabic.
const {secondsAgoText, designStepText} = vm.runInContext('({secondsAgoText,designStepText})', context);
const ago = {0: 'الآن', 3: 'الآن', 4.9: 'الآن', 5: 'قبل 5 ثوانٍ', 10: 'قبل 10 ثوانٍ', 11: 'قبل 11 ثانية', 59: 'قبل 59 ثانية',
  60: 'قبل دقيقة واحدة', 130: 'قبل دقيقتين', 300: 'قبل 5 دقائق', 900: 'قبل 15 دقيقة'};
for (const [n, text] of Object.entries(ago)) assert.equal(secondsAgoText(Number(n)), text, n + ' seconds');
for (const odd of [-3, NaN, undefined, null]) assert.equal(secondsAgoText(odd), 'الآن', String(odd));
for (const n of [0, 1, 2, 3, 4, 6, 9, 10]) assert.doesNotMatch(secondsAgoText(n), /قبل \d+ ثانية/, 'never «قبل ' + n + ' ثانية»');
console.log('PASS the last answer from the server: «الآن», then seconds and minutes in Arabic counting');

// Launch test 2026-12-02: one phase line for all 34 minutes. Under it, the independent
// grader's rounds, only as the server reports them (progress.reviews); nothing is guessed.
assert.equal(designStepText('LAYOUT', {completed: 10, total: 30}), '', 'a server that reports no rounds: nothing said');
assert.equal(designStepText('LAYOUT', null), '');
assert.equal(designStepText('LAYOUT', {completed: 3, total: 30, reviews: 0, revising: false, rounds: 3}),
  'المصمم يعمل على تصميمه الأول؛ لم تبدأ المراجعة المستقلة بعد.');
assert.equal(designStepText('REVIEW', {completed: 15, total: 30, reviews: 0, revising: false, rounds: 3}), 'المراجعة المستقلة: الجولة 1 من 3.');
assert.equal(designStepText('LAYOUT', {completed: 25, total: 30, reviews: 1, revising: true, rounds: 3}),
  'أعاد المقيّم المستقل التصميم للتحسين بعد الجولة 1 من 3، والمصمم يحسّنه الآن.');
assert.equal(designStepText('REVIEW', {completed: 31, total: 30, reviews: 2, revising: false, rounds: 3}), 'المراجعة المستقلة: الجولة 3 من 3.');
assert.equal(designStepText('REVIEW', {completed: 40, total: 30, reviews: 5, rounds: 3}), 'المراجعة المستقلة: الجولة 3 من 3.', 'never past the last round');
assert.equal(designStepText('SAVING', {reviews: 1, rounds: 3}), '');
for (const progress of [{reviews: 0, rounds: 3}, {reviews: 1, revising: true, rounds: 3}])
  assert.doesNotMatch(designStepText('LAYOUT', progress), /[A-Za-z٠-٩]/, 'plain Arabic, one digit style');
console.log('PASS under a long design\'s phase line: the grader\'s rounds as the server reports them, and nothing when it does not');
