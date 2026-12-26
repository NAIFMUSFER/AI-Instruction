// Audit TC-06 (re-verification 2026-12-09): the signed-in workspace's pure
// design-status helpers live in public/app/ui/design-status.mjs, imported by the
// page and here, so these checks run the shipped functions themselves instead of
// cutting them out of connected-workspace.mjs's source text. Offline, no browser.
import assert from 'node:assert/strict';
import {DESIGN_NOTE,DOWNLOAD_KEEP_MS,WHEN,callTimeout,dayText,designDoneText,designOrigin,forgetJob,modelRefusal,pollDelay,refusedByServer,scrollMotion,transientPoll} from '../../public/app/ui/design-status.mjs';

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

check('a version that kept the designer\'s plan is still the designer\'s; one that changed it is not', () => {
  const K='22222222-2222-4222-8222-222222222222',design=(revision_id,version,parent_id,plan_version,job)=>({revision_id,version,parent_id,plan_version,state:'DRAFT',note:job?'تصميم ACS Designer · task:'+job:'قفل'});
  const history=[design('R1',1,null,1,J),design('R2',2,'R1',1),design('R3',3,'R2',3),design('R4',4,'R3',4,K),design('R5',5,'R4',1)];
  const at=revision_id=>designOrigin({revision_id,history});
  assert.deepEqual(at('R2'),{job:J,direct:true,version:1},'a saved lock changed nothing in the design');
  assert.deepEqual(at('R3'),{job:J,direct:false,version:1},'a changed plan is after his edits');
  assert.deepEqual(at('R5'),{job:J,direct:true,version:1},'an older design brought back over a later one is that design');
  assert.match(designDoneText({head:'R2',history}),/^اكتمل التصميم الكامل/);assert.equal(designDoneText({head:'R3',history}),null);
  // an answer without plan_version: a later version is said as an edit, as before
  assert.equal(designOrigin({revision_id:'R2',history:history.map(({plan_version,...row})=>row)}).direct,false);
});

check('step ٢ says a finished design only while it is the latest version', () => {
  const history=[{revision_id:'R1',version:1,note:'تصميم ACS Designer · task:'+J,state:'APPROVED'},
    {revision_id:'R2',version:2,parent_id:'R1',note:'تعديل',state:'DRAFT'}];
  assert.equal(designDoneText({head:'R1',history}),'اكتمل التصميم الكامل بالذكاء الاصطناعي وحُفظ في النسخة 1. النسخة معتمدة.');
  assert.equal(designDoneText({head:'R2',history}),null);
  assert.equal(designDoneText({head:null,history}),null);
});

check('a version is named «النسخة n», never «V n» (audit AR-12)', () => {
  const history=[{revision_id:'R1',note:'تصميم ACS Designer · task:'+J,state:'DRAFT'}];
  assert.equal(designDoneText({head:'R1',history}),'اكتمل التصميم الكامل بالذكاء الاصطناعي وحُفظ كنسخة. راجعها واعتمدها في «المراجعة».','no number known: no number said');
});

check('dates in Western digits, whatever the browser\'s default for «ar» (audit AR-07/VB-12)', () => {
  const at='2026-11-27T10:05:00Z';
  assert.equal(dayText(at),new Date(at).toLocaleString('ar-u-nu-latn',{day:'numeric',month:'long'}));
  assert.match(dayText(at),/^27 /);
  assert.match(dayText(at,WHEN),/\d{1,2}:05/);
  for(const text of [dayText(at),dayText(at,WHEN)])assert.doesNotMatch(text,/[٠-٩]/,text);
  for(const odd of [null,undefined,'',42,'not a date'])assert.equal(dayText(odd),'',String(odd));
});

check('a scroll the page asks for honours reduced motion (audit V-05)', () => {
  const saved=globalThis.matchMedia;
  try{
    globalThis.matchMedia=query=>({matches:query==='(prefers-reduced-motion: reduce)'});
    assert.equal(scrollMotion(),'auto');
    globalThis.matchMedia=()=>({matches:false});
    assert.equal(scrollMotion(),'smooth');
    delete globalThis.matchMedia;
    assert.equal(scrollMotion(),'smooth','no matchMedia: as before');
  }finally{if(saved)globalThis.matchMedia=saved;}
});

check('a PDF, DXF or floor picture refused for the model\'s values names that file (audit UXAD-13)', () => {
  const codes=['DOWNSTREAM_GEOMETRY_NOT_SPECIFIED','DOWNSTREAM_PROVENANCE_NOT_SPECIFIED','DOWNSTREAM_GEOMETRY_INVALID'];
  for(const [format,words] of [['pdf','ملف PDF'],['dxf','ملف DXF'],['svg','صورة الدور'],['ifc','ملف IFC']])
    for(const code of codes){
      const text=modelRefusal(code,format);
      assert.ok(text.includes(words),format+' '+code+': '+text);
      assert.ok(!/3D|يحتاجها المجسّم|إعداد المجسّم|يُبنى منها/.test(text),format+' '+code+' does not speak of the 3D model: '+text);
    }
  assert.ok(modelRefusal('DOWNSTREAM_GEOMETRY_NOT_SPECIFIED','pdf').endsWith('ثم اعتمدها ونزّل ملف PDF.'));
  for(const format of ['gltf',undefined]){
    for(const code of codes)assert.ok(modelRefusal(code,format).includes('المجسّم'),String(format)+' '+code);
    assert.ok(modelRefusal('DOWNSTREAM_GEOMETRY_NOT_SPECIFIED',format).endsWith('ثم اعتمدها واعرض المجسّم.'));
  }
  assert.ok(!modelRefusal('DOWNSTREAM_GEOMETRY_INVALID').includes('3D'),'the 3D view in Arabic too');
  // Third release's check, 26 Dec 2026: a rack or a station that does not fit had no way on, and was not named.
  for(const code of ['DOWNSTREAM_GEOMETRY_NOT_SPECIFIED','DOWNSTREAM_GEOMETRY_INVALID'])
    for(const words of ['«إكمال قيم المجسّم»','الرفوف','محطة'])assert.ok(modelRefusal(code).includes(words),code+': '+words);
  assert.equal(modelRefusal('STALE_REVISION','pdf'),null,'other refusals keep their own words');
});

check('a design is asked about every 15 s after its first minute; a hidden tab once a minute (audit SC-08)', () => {
  const now=Date.parse('2026-12-10T12:00:00Z'),ago=s=>new Date(now-s*1000).toISOString();
  assert.equal(pollDelay({kind:'design',created_at:ago(300)},false,now),15000,'the server moves a design on at most every 15 s');
  assert.equal(pollDelay({kind:'design',created_at:ago(20)},false,now),4000,'its first minute, watched as it starts, stays at 4 s');
  assert.equal(pollDelay({kind:'design'},false,now),15000,'no start time: 15 s');
  assert.equal(pollDelay({kind:'design',created_at:'not a date'},false,now),15000);
  for(const kind of ['generate','read_plan','chat_edit',undefined])assert.equal(pollDelay({kind,created_at:ago(300)},false,now),4000,String(kind));
  for(const job of [{kind:'design',created_at:ago(20)},{kind:'generate'},null])assert.equal(pollDelay(job,true,now),60000,'hidden: once a minute');
});

check('a design\'s start may take 60 s; a file 90 s; any other call 20 s (audit UXD-13)', () => {
  assert.equal(callTimeout('design'),60000);
  assert.equal(callTimeout('artifact'),90000);assert.equal(callTimeout('designer_file'),90000);
  assert.equal(callTimeout('designer_booklet'),90000);
  for(const action of ['state','job','generate','chat_edit','resume',undefined])assert.equal(callTimeout(action),20000,String(action));
});

check('a refused start clears the shared job key only while it names this tab\'s job (audit FA-10)', () => {
  const store=new Map(),storage={getItem:k=>store.has(k)?store.get(k):null,removeItem:k=>store.delete(k)};
  store.set('job:P1',JSON.stringify({jobId:'MINE'}));forgetJob(storage,'job:P1','MINE');
  assert.equal(store.has('job:P1'),false,'this tab\'s refused job is forgotten');
  store.set('job:P1',JSON.stringify({jobId:'OTHER'}));forgetJob(storage,'job:P1','MINE');
  assert.equal(JSON.parse(store.get('job:P1')).jobId,'OTHER','another tab\'s job, written since, stays for that tab');
  store.set('job:P1','{not json');forgetJob(storage,'job:P1','MINE');
  assert.equal(store.get('job:P1'),'{not json','an unreadable key is left alone');
  forgetJob({getItem:()=>{throw new Error('blocked');}},'job:P1','MINE');   // storage refused: nothing thrown
});

check('a downloaded file stays saveable for a minute (audit FA-12)', () => {
  assert.equal(DOWNLOAD_KEEP_MS,60000);
});

console.log('DESIGN STATUS: '+passed+' passed, 0 failed');
