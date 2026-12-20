import assert from 'node:assert/strict';
import {freeTrialText, trialNote, trialSummary} from '../../public/app/ui/building-type.mjs';

const state={designer_daily_limit:3,designer_remaining:1,designer_pending:1};
assert.match(trialSummary(state),/آخر تحديث.*1 من 3 خلال التجربة/);
assert.match(trialSummary({...state,designer_remaining:0,designer_limit_scope:'day'}),/0 من 3 اليوم/);
assert.match(trialSummary({...state,designer_daily_limit:0}),/غير متاح/);
assert.doesNotMatch(trialSummary({...state,designer_daily_limit:0}),/مجاني/);
assert.doesNotMatch(trialSummary({...state,designer_unlimited:true}),/آخر تحديث|غير متاح/);
for(const left of [undefined,null,-1,4,true,'x'])
  assert.doesNotMatch(trialSummary({...state,designer_remaining:left}),/آخر تحديث/);
for(const note of [freeTrialText,trialNote]){
  assert.match(note(state),/رصيدك المتاح عند آخر تحديث 1 من 3/);
  assert.match(note(state),/حُجزت محاولة مؤقتًا/);
  assert.match(note({...state,designer_remaining:0,designer_pending:2}),/0 من 3.*محاولات محجوزة/);
  assert.doesNotMatch(note({...state,designer_unlimited:true}),/رصيدك|حُجزت/);
  assert.doesNotMatch(note({designer_daily_limit:3}),/رصيدك|حُجزت/);
  assert.match(note({designer_daily_limit:0}),/غير متاح/);
  for(const left of [null,-1,4,true,'x']){
    const text=note({...state,designer_remaining:left});
    assert.match(text,/نتحقق من رصيدك/);
    assert.doesNotMatch(text,/رصيدك المتاح|حُجزت/);
  }
}
console.log('PASS allowance shown before the brief and in the confirmation without false balances');
