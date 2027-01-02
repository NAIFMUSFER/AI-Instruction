import assert from 'node:assert/strict';
import {designConfirmation,designTerms,fillDesignerFields,resetTrialBalance,freeTrialText,trialNote} from '../../public/app/ui/building-type.mjs';

const snapshot=()=>({revision_id:'R',openings:[],designer_enabled:true,designer_unlimited:false,
  designer_daily_limit:3,designer_limit_scope:'trial',designer_remaining:1,designer_pending:1});
const both=(state,pattern)=>{
  for(const describe of [trialNote,freeTrialText])assert.match(describe(state),pattern);
};
let state=snapshot();
for(const command of ['approve','set_room_lock','edit_geometry','restore']){
  const receipt={revision_id:'R',openings:[],command};
  fillDesignerFields(receipt,state);
  both(receipt,/1 من 3.*حُجزت محاولة/);
  state=receipt;
}
const refreshed={...snapshot(),designer_remaining:2,designer_pending:0};
fillDesignerFields(refreshed,state);
both(refreshed,/2 من 3/);assert.doesNotMatch(trialNote(refreshed),/حُجزت/);
const unavailable={designer_daily_limit:3,designer_remaining:null};
fillDesignerFields(unavailable,state);
both(unavailable,/نتحقق من رصيدك/);assert.ok(!Object.hasOwn(unavailable,'designer_pending'));
const omitted={designer_daily_limit:3};
fillDesignerFields(omitted,state);
assert.ok(!Object.hasOwn(omitted,'designer_remaining'));
console.log('PASS command receipts retain both counts and a fresh state replaces or removes them');

const invalidated=resetTrialBalance(state);
both(invalidated,/نتحقق من رصيدك/);assert.ok(!Object.hasOwn(invalidated,'designer_pending'));
both(state,/1 من 3.*حُجزت محاولة/);
const followUp={revision_id:'R',openings:[]};
fillDesignerFields(followUp,invalidated);
both(followUp,/نتحقق من رصيدك/);
console.log('PASS stale credit disappears before the next confirmation without mutating shared snapshots');

const textState={...snapshot(),designer_text_provider:'openai'};
const byBrief=designConfirmation(textState,'نرسل الوصف.');
const byDrawing=designConfirmation(textState,'نرسل الوصف.','نرسل المخطط.');
for (const note of [byBrief,byDrawing]) {
  assert.match(note,/نرسل الوصف\./);
  assert.match(note,/1 من 3.*حُجزت محاولة/);
  assert.match(note,/النتيجة تصميم مبدئي للدراسة، وليست للتنفيذ أو الترخيص/);
  assert.match(note,/يُحتسب التصميم حين يصلك، حتى لو احتاج إلى تصحيح قبل الاعتماد، ولا يُحتسب إن لم يكتمل/);
  assert.doesNotMatch(note,/openai|anthropic/i);
}
assert.doesNotMatch(byBrief,/نرسل المخطط|37 دقيقة/);
assert.match(byBrief,/نرسل الوصف\. يستغرق عادةً من 3 إلى 16 دقيقة، وهو مجاني/);
assert.match(byDrawing,/نرسل المخطط\. نرسل الوصف\..*37 دقيقة/);
assert.match(designConfirmation(snapshot(),'نرسل الوصف.'),/37 دقيقة/);
console.log('PASS both design confirmations disclose scope and show trial balance');
assert.doesNotMatch(designConfirmation({designer_unlimited:true}, 'الوصف'),/يُحتسب التصميم/);
// Said once more at the head of the list «فهمنا من وصفك», and not to an account with no limit.
for(const state of [{designer_unlimited:true,designer_daily_limit:1},{designer_daily_limit:0},{}])assert.equal(designTerms(state),'');
assert.equal(designTerms({designer_daily_limit:1,designer_limit_scope:'trial'}),'مجاني في الفترة التجريبية: تصميم كامل واحد لكل حساب. يُحتسب التصميم حين يصلك.');
assert.equal(designTerms({designer_daily_limit:2,designer_limit_scope:'day'}),'مجاني في الفترة التجريبية: تصميمان كاملان لكل حساب يوميًا. يُحتسب التصميم حين يصلك.');
assert.match(byBrief,/يمكنك مغادرة الصفحة/);
