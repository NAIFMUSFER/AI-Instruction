import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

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
  + ';globalThis.minutesText=minutesText;globalThis.designerNote=designerNote;globalThis.USUAL=DESIGN_USUAL_MINUTES;', context);
const {minutesText, designerNote, USUAL} = context;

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
