// D4-05 (FB-24): what the page does with a deploy's two answers.
// - A start refused while the server is stopping for a deploy (503 SERVER_RESTART,
//   retryable) is a clean refusal: no row, no count, no AI request, so the page
//   does not say «لم يصل تأكيد الطلب» or follow a job that does not exist
//   (design-status.mjs refusedByServer).
// - A job a deploy cut (error_code SERVER_RESTART): with saved stages the page offers
//   the resume, as for any resumable stop; without them it says to send the same
//   request again, unchanged (failure-words.mjs failureNext).
// - A brief reading so cut says so in Arabic (brief-reader.mjs READ_FAILURES).
// No browser, no network.
//
//   node tests/remediation/test_fb24_restart_page.mjs
import assert from 'node:assert/strict';
import {refusedByServer,transientPoll} from '../../public/app/ui/design-status.mjs';
// The plan-read wording lives in failure-words.mjs (FB-15).
import {PLAN_READ_NEXT,failureNext} from '../../public/app/ui/failure-words.mjs';
import {READ_FAILURES} from '../../public/app/ui/brief-reader.mjs';

const ARABIC=/[؀-ۿ]/;
const refusal=(code,status)=>Object.assign(new Error('يُحدَّث الخادم الآن، فلم يبدأ طلبك.'),{code,status});

// The drain's refusal: clean, like the money ledger's 503; any other 5xx is not.
assert.equal(refusedByServer(refusal('SERVER_RESTART',503)),true);
assert.equal(refusedByServer(refusal('SPEND_LEDGER_UNAVAILABLE',503)),true);
assert.equal(refusedByServer(refusal('STORE_UNAVAILABLE',503)),false,'a 5xx may have left a job: the page follows it');
assert.equal(refusedByServer(refusal('SERVER_RESTART',0)),false,'no answer at all is not a refusal');
// A poll that meets the restart is asked again by itself (the next server answers it).
assert.equal(transientPoll(refusal('SERVER_RESTART',503)),true);

// A cut job: the way on (the server's «again», or the resume when its stages were kept).
const cut=(kind,can_resume=false)=>failureNext({kind,error_code:'SERVER_RESTART',way:can_resume?'resume':'again',can_resume,state:'FAILED'},{});
assert.match(cut('generate',true),/^الخطوة التالية: استأنف المراحل المحفوظة/,'saved stages: the resume is offered as for any resumable stop');
assert.equal(cut('generate'),'الخطوة التالية: أرسل الطلب مرة أخرى بالوصف نفسه؛ لا يلزمك تغيير شيء.');
assert.equal(cut('chat_edit'),'الخطوة التالية: أرسل التعديل مرة أخرى كما هو؛ لا يلزمك تغييره.');
assert.equal(cut('design'),'الخطوة التالية: أرسل الطلب مرة أخرى بالوصف نفسه؛ لا يلزمك تغيير شيء.','a text design a deploy cut');
assert.equal(cut('read_plan'),'الخطوة التالية: أعد قراءة المخطط المحفوظ؛ الملف الأصلي محفوظ ولا يلزمك تغيير وصفك.');
for(const kind of ['generate','design','chat_edit','read_plan']){
  assert.match(cut(kind),ARABIC);
  assert.doesNotMatch(cut(kind),/[A-Za-z]{3,}/,'plain Arabic, no codes');
}

assert.match(READ_FAILURES.SERVER_RESTART,ARABIC);
assert.match(READ_FAILURES.SERVER_RESTART,/أُعيد تشغيله لتحديثه/);
assert.doesNotMatch(READ_FAILURES.SERVER_RESTART,/[A-Za-z]{3,}/);

// Moved here from connected-workspace.mjs (its size warning): the same two lines.
assert.deepEqual(Object.keys(PLAN_READ_NEXT),['PLAN_SOURCE_GEOMETRY_INCOMPLETE','PLAN_SOURCE_READ_MALFORMED']);
for(const text of Object.values(PLAN_READ_NEXT))assert.match(text,/^الخطوة التالية: المشكلة في قراءة الصورة لا في وصفك\./);

console.log('FB-24 restart page: ok');
