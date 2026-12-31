// A word that rules an item out reaches only along its own clause and line (final live check
// 2026-12-11): «بدون قبو. مجلس رجال 5.75 × 5.50 م» kept no majlis size on the page, so the
// owner's clear size was never checked. The page's readers read the same cases as the server's
// (test_negation_clause.py): brief-program roomSizes, plot-rules briefSays, room-dimensions.
import assert from 'node:assert/strict';
import {roomSizes, analyzeBrief, IN_CLAUSE, ruledOutWords} from '../../public/app/core/brief-program.mjs';
import {briefSays} from '../../public/app/core/plot-rules.mjs';
import {saysCentreline} from '../../public/app/core/room-dimensions.mjs';

const MAJLIS='مجلس رجال 5.75 × 5.50 م قرب المدخل، والمجلس بزاوية دائرية.';
const sizes=brief=>roomSizes(brief).map(r=>[r.label.replace('مقاس ',''),r.sides]);
// The row keeps the owner's own words «مجلس رجال», as the server's does (FB-37).
const kept={
  ['بدون قبو. '+MAJLIS]:[['مجلس رجال',[5.75,5.5]]],
  ['بدون قبو، '+MAJLIS]:[['مجلس رجال',[5.75,5.5]]],
  ['بدون قبو\n'+MAJLIS]:[['مجلس رجال',[5.75,5.5]]],
  ['بدون قبو؛ '+MAJLIS]:[['مجلس رجال',[5.75,5.5]]],
  'بدون قبو. صالة 6 × 5 م.':[['الصالة',[6,5]]],
  'ما نبي ملحق، مطبخ 4 × 3.5 م':[['المطبخ',[4,3.5]]],
};
for(const [brief,want] of Object.entries(kept))assert.deepEqual(sizes(brief),want,brief);
for(const brief of ['بدون مجلس 5 × 4','بلا صالة 6 × 5 م','لا نريد مطبخ 4 × 3','بدون قبو مجلس 5 × 4'])
  assert.deepEqual(sizes(brief),[],brief+' rules the size out');
console.log('PASS a size after a ruled-out clause is kept; a negation still rules out the item after it');

const owner='فيلا دورين على أرض 20 × 30 م، والمدخل من الشمال على شارع بعرض 15 م. الارتداد 6 م من الشارع و2 م من الجوانب والخلف. بدون قبو. '
  +MAJLIS+' صالة 6 × 5 م، والصالة بجدار مائل على الحديقة. مطبخ 4 × 3.5 م ومقلط، وغرفة نوم ماستر بحمامها وثلاث غرف نوم، وثلاثة حمامات، وغرفة سائق. '
  +'مسبح 8 × 4 م في الحديقة الخلفية، ومواقف لسيارتين أمام الفيلا.';
assert.deepEqual(analyzeBrief(owner).candidates.filter(c=>c.metric==='stated_room_size_m').map(c=>[c.role,c.sides]),
  [['majlis',[5.75,5.5]],['living',[6,5]],['kitchen',[4,3.5]]]);
console.log('PASS the owner\'s brief keeps the majlis, living room and kitchen sizes');

assert.equal(briefSays('فيلا بدون قبو. شقة للإيجار في الدور الأرضي'),'villa_with_units');
assert.equal(briefSays('فيلا بدون شقق'),'single_dwelling');
assert.equal(saysCentreline('المقاسات غير صافية. من محور الجدار'),true);
assert.equal(saysCentreline('المقاسات ليست من محور الجدار'),false);
assert.equal(IN_CLAUSE,String.raw`[^\s.،,؛;:!؟?]+[^\S\n]+`,'the same text as acs_brief_check.IN_CLAUSE');
console.log('PASS a rental flat and centreline wording after a ruled-out clause count');
console.log('NEGATION CLAUSE: 3 passed');

for(const b of ['لا تضف مواقف أو حديقة أو مسبحًا','ما أبي حوش أو سكن أو مسبح','بدون شرفة أو مواقف أو مسبح'])
  assert.ok(ruledOutWords(b,'pool'),b);
for(const b of ['بدون حديقة. مسبح','أريد حديقة أو مواقف أو مسبح','لا تضف شرفة، لكن أريد مسبحًا',
                'لا أريد حديقة أو أريد مسبحا','ما يكون بدون حديقة أو مواقف أو مسبح'])
  assert.equal(ruledOutWords(b,'pool'),null,b);
