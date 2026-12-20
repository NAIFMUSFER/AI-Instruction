import assert from 'node:assert/strict';
import {freeTrialText, trialNote} from '../../public/app/ui/building-type.mjs';

const state={designer_daily_limit:3,designer_remaining:1,designer_pending:1};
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
