// The quick generator sends the limit chosen in step ٢. The default is 12, the
// highest the server allows. Live jobs from 4 to 12 Dec 2026: 32b72080, 44a7bc7f
// and 2405e7c4 stopped at a limit of 8 with no version; of the eleven that
// succeeded, three used 9 to 11 (9df172ca 10, bc243b06 9, 79bfa1db 11).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const src = readFileSync(new URL('../../public/app/ui/connected-workspace.mjs', import.meta.url), 'utf8');
const body = src.match(/function generationCalls\([^)]*\)\{[\s\S]*?\n\}/);
assert.ok(body, 'generationCalls is defined');
const make = value => new Function('$', body[0] + '\nreturn generationCalls;')(() => ({ value: String(value) }));
const levels = n => ({ levels: Array.from({ length: n }, (_, i) => ({ name: 'L' + i })) });
assert.ok(/<select id="cwBudget"[^>]*>[\s\S]*?<option value="12" selected>حتى 12 طلبًا<\/option>/.test(src),
  'the default limit is 12');
assert.ok(!/<option value="8"/.test(src), 'the old default of 8 is gone');
assert.equal(make(12)(levels(3)), 12, 'three storeys at the default get 12');
assert.equal(make(12)(levels(2)), 12, 'two storeys at the default get 12');
assert.equal(make(12)(undefined), 12, 'no confirmed program gets the default');
assert.equal(make(10)(levels(3)), 10, 'a limit the owner picked is kept');
assert.equal(make(6)(levels(5)), 6);
assert.equal(make(3)(levels(4)), 3);
// Launch test round 3 (L3-1): job 32b72080 had no program card; its confirmed
// «عدد الأدوار» row said 3, and it was sent 8. The default 12 now covers it.
const row = (n, more = {}) => [{metric: 'site_width_m', expected: 20, confirmed: true},
  {metric: 'level_count', expected: n, confirmed: true, ...more}];
assert.equal(make(12)(undefined, row(3)), 12, 'a confirmed level_count of three gets 12');
assert.equal(make(12)({}, row(4)), 12);
assert.equal(make(6)(undefined, row(3)), 6, 'a limit the owner picked is kept');
assert.ok(src.includes('max_provider_calls:(source.source_id&&planUpload.calls())||generationCalls(reading.program,program.requirements)'),
  'the generate request uses it, with the rows it sends');
assert.ok(/function callsHint\(\)\{[\s\S]*?requirements=briefProgram\(\[\]\)\.requirements[\s\S]*?generationCalls\(reading\.program,requirements\)/.test(src),
  'step ٢ states the same ceiling, whatever the words and the boxes differ in');
console.log('GENERATION CALLS: 13 passed');
