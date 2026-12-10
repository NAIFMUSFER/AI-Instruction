// Audit TC-06 (re-verification 2026-12-09): the signed-in workspace's pure
// design-status helpers live in public/app/ui/design-status.mjs, imported by the
// page and here, so these checks run the shipped functions themselves instead of
// cutting them out of connected-workspace.mjs's source text. Offline, no browser.
import assert from 'node:assert/strict';
import {DESIGN_NOTE,designDoneText,designOrigin,refusedByServer,transientPoll} from '../../public/app/ui/design-status.mjs';

let passed=0;
const check=(name,body)=>{body();passed++;console.log('PASS: '+name);};
const err=(status,code)=>Object.assign(new Error('x'),{status,code});
const J='6c8a60d3-71af-47c3-8bb5-fa0f2639d1e0';

check('a 4xx answer with the server\'s code is a refusal; a loss, a timeout or a 5xx is not', () => {
  for (const s of [400,401,403,404,409,413,422,429]) assert.equal(refusedByServer(err(s,'SOME_CODE')),true,String(s));
  for (const e of [err(408,'TIMEOUT'),err(500,'X'),err(502,'X'),err(0,'AUTH_NETWORK'),err(404,''),err(404,undefined),new Error('lost'),null,undefined])
    assert.equal(refusedByServer(e),false,JSON.stringify(e&&{status:e.status,code:e.code}));
});

check('a passing failure is asked again by itself; a refusal stops the follow-up', () => {
  for (const e of [new Error('lost'),err(0),err(408),err(429),err(500),err(503),null]) assert.equal(transientPoll(e),true,String(e?.status));
  for (const s of [400,401,403,404,409]) assert.equal(transientPoll(err(s,'X')),false,String(s));
});

check('the design note is the server\'s own wording only', () => {
  assert.equal(DESIGN_NOTE.exec('تصميم ACS Designer · task:'+J)[1],J);
  assert.equal(DESIGN_NOTE.exec('تصميم ACS Designer · إعادة استيراد · reimport:'+J)[1],J);
  for (const note of ['تصميم ACS Designer · reimport:'+J,'تصميم ACS Designer · task:'+J+' ','توليد سريع','تصميم ACS Designer · task:not-a-job'])
    assert.equal(DESIGN_NOTE.exec(note),null,note);
});

check('a version finds the designer run behind it, through edits and restores, and a loop ends', () => {
  const history=[{revision_id:'R1',version:1,parent_id:null,note:'تصميم ACS Designer · task:'+J},
    {revision_id:'R2',version:2,parent_id:'R1',note:'تعديل'},{revision_id:'Q1',version:1,parent_id:null,note:'توليد سريع'}];
  assert.deepEqual(designOrigin({revision_id:'R1',history}),{job:J,direct:true,version:1});
  assert.deepEqual(designOrigin({revision_id:'R2',history}),{job:J,direct:false,version:1});
  assert.equal(designOrigin({revision_id:'Q1',history}),null);
  assert.equal(designOrigin({revision_id:'A',history:[{revision_id:'A',parent_id:'B'},{revision_id:'B',parent_id:'A'}]}),null);
  assert.equal(designOrigin(null),null);assert.equal(designOrigin({revision_id:'R1',history:'not a list'}),null);
});

check('step ٢ says a finished design only while it is the latest version', () => {
  const history=[{revision_id:'R1',version:1,note:'تصميم ACS Designer · task:'+J,state:'APPROVED'},
    {revision_id:'R2',version:2,parent_id:'R1',note:'تعديل',state:'DRAFT'}];
  assert.equal(designDoneText({head:'R1',history}),'اكتمل التصميم الكامل بالذكاء الاصطناعي وحُفظ كنسخة V1. النسخة معتمدة.');
  assert.equal(designDoneText({head:'R2',history}),null);
  assert.equal(designDoneText({head:null,history}),null);
});

console.log('DESIGN STATUS: '+passed+' passed, 0 failed');
