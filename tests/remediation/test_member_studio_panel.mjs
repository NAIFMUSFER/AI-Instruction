import assert from 'node:assert/strict';
// «مشروعي» in the member's studio (owner 2026-12-17: «ابغى التصميم كامل سهل زي كذا», one engine).
// The panel's own words and choices, imported from the module the page loads: the six sections
// in their order, the workspace parts each holds (moved, never copied), what each version offers
// in the studio, and the line saying what the studio shows and which version the sections act on.
// The panel in the page, with the workspace's server calls: test_member_studio_panel_browser.cjs.
import {SECTIONS,ADOPT,ACTION_TEXT,versionRows,studioLine} from '../../public/app/ui/member-studio-panel.mjs';

// The six actions, in the member's words, in this order.
assert.deepEqual(SECTIONS,[['review','المراجعة'],['versions','النسخ'],['approve','الاعتماد'],['edit','تعديل بالكتابة'],['files','الملفات'],['photo','صورة واقعية']]);

// The workspace's own parts move in: its review notes, its approval box (confirmation and button),
// its written edit (with its cost confirmation), its downloads; the versions and the photo are the panel's.
assert.deepEqual(Object.keys(ADOPT),['status','review','approve','edit','files','photo']);
const ids=Object.values(ADOPT).flat().map(([key])=>key);
for(const id of ['cwStatus','cwIssues','cwApproveTitle','cwChatForm','cwJobProgress','cwLastFailure','cwChoice','cwGeneratedVersions','cwExportLevelPick','.cw-downloads','cwReceiptDownload'])
  assert.ok(ids.includes(id),id+' moves into the panel');
assert.equal(new Set(ids).size,ids.length,'each part moves once');
// The approval moves as its whole card: the note that says what blocks it, the box and the button,
// under what the design warns of before its approval (audit 25 Dec 2026, page_ui4#0).
assert.deepEqual(ADOPT.approve,[['cwDesignHeed'],['cwApproveTitle','section']]);
// The designer's files card, and the button a refused model names, come in with them.
assert.ok(ADOPT.files.some(([key])=>key==='cwDesignFiles'),'the files card');
assert.ok(ADOPT.status.some(([key])=>key==='cwCompleteOpenings'),'«إكمال قيم المجسّم», beside the line that names it');
assert.ok(ADOPT.photo.some(([key])=>key==='cwRenders'),'«صور تخيلية», which the photo names');
// The written edit moves as its card, with the new-draft box an approved version asks for.
assert.deepEqual(ADOPT.edit.slice(0,2),[['cwEditApprovalNotice'],['cwChatForm','section']]);

// A project's versions as the panel lists them.
const designerNote='تصميم ACS Designer · task:0b9c1f3e-2d4a-4c6b-8e7f-123456789abc';
const history=[
  {revision_id:'r1',version:1,state:'APPROVED',note:''},
  {revision_id:'r2',version:2,state:'DRAFT',note:'',parent_id:'r1'},
  {revision_id:'r3',version:3,state:'DRAFT',note:designerNote},
  {revision_id:'r4',version:4,state:'DRAFT',note:'',parent_id:'r3'},
  {version:5,state:'DRAFT'},          // no revision id: not listed
  null,
];
const action=(rows,id)=>rows.find(r=>r.id===id).action;

// The approved version 1 in the studio, draft 2 chosen in the workspace.
let rows=versionRows({history,revision_id:'r2'},{shown:{revision:'r1',version:1,draft:false}});
assert.deepEqual(rows.map(r=>r.id),['r1','r2','r3','r4'],'every version with an id, as the workspace lists them');
assert.deepEqual(rows.map(r=>r.action),['shown','draft','designer','draft']);
assert.deepEqual(rows.map(r=>r.short),['النسخة 1 · معتمدة تخطيطيًا','النسخة 2 · مسودة','النسخة 3 · مسودة','النسخة 4 · مسودة']);
assert.deepEqual(rows.map(r=>r.selected),[false,true,false,false]);
// A draft edited from a designer's draft is not the designer's: it opens on its own saved plan, and
// the designer's model from before the edit is not taken for it.
assert.equal(rows.find(r=>r.id==='r4').designer,false);
assert.equal(action(versionRows({history,revision_id:'r4'},{shown:{revision:'r4',version:4,draft:true}}),'r4'),'draft');
assert.equal(action(versionRows({history,revision_id:'r4'},{shown:{revision:'r4',version:4,draft:true,own:true}}),'r4'),'shown');
// An approved version not shown opens in the studio.
rows=versionRows({history,revision_id:'r1'},{shown:{revision:'r3',version:3,draft:true}});
assert.equal(action(rows,'r1'),'open');assert.equal(action(rows,'r3'),'shown');
// The designer's model of a version is not the approved model of the same version.
rows=versionRows({history:[{revision_id:'r1',version:1,state:'APPROVED',note:designerNote}],revision_id:'r1'},{shown:{revision:'r1',version:1,draft:true}});
assert.equal(action(rows,'r1'),'open','approved since: its approved model opens');
// Every draft has its model before approval (owner 2026-12-24); a ready design's own is named as such.
const readyNote='مثال جاهز من ACS، فُتح بلا استدعاء للذكاء الاصطناعي · «فيلا»';
const readyHistory=[{revision_id:'e1',version:1,state:'DRAFT',parent_id:null,note:readyNote},{revision_id:'e2',version:2,state:'DRAFT',parent_id:'e1',note:readyNote}];
assert.deepEqual(versionRows({history:readyHistory,revision_id:'e2'}).map(r=>r.action),['ready','draft']);
assert.equal(versionRows({history:readyHistory,revision_id:'e1'},{shown:{revision:'e1',version:1,draft:true,own:true,ready:true}})[0].action,'shown');
assert.equal(versionRows({history:[{...readyHistory[0],state:'APPROVED'}],revision_id:'e1'})[0].action,'open');
{
  const {readyDraft,ownDraft}=await import('../../public/app/ui/design-status.mjs');
  assert.equal(readyDraft({history:readyHistory,revision_id:'e1'}),true);assert.equal(readyDraft({history:readyHistory,revision_id:'e2'}),false);
  for(const data of [null,{},{history:'x',revision_id:'e1'},{history,revision_id:'r3'},{history:[{revision_id:'e1',state:'DRAFT',note:null}],revision_id:'e1'}])assert.equal(readyDraft(data),false);
  for(const [data,own] of [[{history:readyHistory,revision_id:'e1'},true],[{history:readyHistory,revision_id:'e2'},true],[{history,revision_id:'r2'},true],[{history,revision_id:'r4'},true],
    [{history,revision_id:'r3'},false],[{history,revision_id:'r1'},false],[{history,revision_id:'gone'},false],[{edit_preview:{}},false],[null,false]])assert.equal(ownDraft(data),own,JSON.stringify(data?.revision_id));
}
// Nothing in the studio: nothing is «shown».
rows=versionRows({history,revision_id:'r2'});
assert.ok(rows.every(r=>r.action!=='shown'));
// The workspace's own names for its versions, when its list has them.
rows=versionRows({history,revision_id:'r2'},{labels:new Map([['r1',{short:'النسخة 1 · معتمدة تخطيطيًا',text:'17 ديسمبر · البديل A'}]])});
assert.equal(rows[0].more,'17 ديسمبر · البديل A');
assert.deepEqual(versionRows(null),[]);assert.deepEqual(versionRows({history:'x'}),[]);

// What each offers, in plain words.
assert.match(studioLine({revision:'r4',version:4,preview:'مجسّم المصمم من النسخة 3، قبل تعديلاتك.'},{version:4,id:'r4'}),/النسخة 3، قبل تعديلاتك.*للنسخة 4/);
assert.deepEqual(ACTION_TEXT,{draft:'اعرض مجسّمها هنا',open:'اعرضها هنا',designer:'اعرض مجسّم المصمم هنا',ready:'اعرض مجسّمه هنا',shown:'معروضة الآن'});
for(const words of Object.values(ACTION_TEXT))assert.match(words,/^[\u0600-\u06FF ]+$/,'Arabic only: '+words);

// What the studio shows, and the version the sections act on.
assert.equal(studioLine(null,null),'');
assert.equal(studioLine({revision:'r1',version:1,draft:false},{id:'r1',version:1,approved:true}),'في الاستوديو: النسخة 1 المعتمدة. الأقسام أدناه لهذه النسخة.');
assert.equal(studioLine({revision:'r1',version:1,draft:false},{id:'r2',version:2,approved:false}),'في الاستوديو: النسخة 1 المعتمدة. الأقسام أدناه للنسخة 2 المختارة في مشروعك (مسودة).');
assert.equal(studioLine({revision:'r3',version:3,draft:true},{id:'r3',version:3,approved:false}),'في الاستوديو: مجسّم المصمم لمسودة النسخة 3، قبل الاعتماد. الأقسام أدناه لهذه النسخة.');
assert.equal(studioLine({revision:'r3',version:3,draft:true},{id:'r1',version:1,approved:true}),'في الاستوديو: مجسّم المصمم لمسودة النسخة 3، قبل الاعتماد. الأقسام أدناه للنسخة 1 المختارة في مشروعك (معتمدة تخطيطيًا).');
assert.match(studioLine({revision:'e1',version:1,draft:true,own:true,ready:true},{id:'e1',version:1,approved:false}),/^في الاستوديو: مجسّم التصميم الجاهز، مسودة النسخة 1، قبل الاعتماد\. الأقسام أدناه لهذه النسخة\.$/);
assert.equal(studioLine({revision:'r2',version:2,draft:true,own:true},{id:'r2',version:2,approved:false}),'في الاستوديو: مجسّم مسودة النسخة 2، قبل الاعتماد. الأقسام أدناه لهذه النسخة.');
assert.equal(studioLine({revision:'r1',version:1,draft:false},null),'في الاستوديو: النسخة 1 المعتمدة. الأقسام أدناه لهذه النسخة.');

console.log('PASS member studio panel words and versions');

// What an edit changed is said of the matching draft only.
{
  const {fitoutText,draftSummary}=await import('../../public/app/ui/member-studio.mjs');
  const data={revision_id:'v2',history:[{revision_id:'v2',parent_id:'v1',state:'DRAFT'}],
    edit_preview:{revision_id:'v2',parent_id:'v1',model_hash:'hash2',read_only:true,
      additions:2,added:[['طاولة',2]]}};
  const packet={revision:{id:'v2',version:2,model_hash:'hash2'},projections:[
    {revision_id:'v2',model_hash:'hash2',level_index:0,site:{w:20,d:20},
      primitives:[{source:{room_id:'cafe',level_index:0},rect_xz_m:[4,3,12,9],label:'مقهى'}]}]};
  assert.match(fitoutText(data.edit_preview),/طاولة × 2/);
  assert.match(fitoutText({additions:0,removals:0}),/لم نرصد/);
  assert.equal(fitoutText({additions:0,removals:0,changes:['تغيّر اسم «أ» إلى «ب»','أُزيل «ج»'],more:0}),'ما تغيّر: تغيّر اسم «أ» إلى «ب»، أُزيل «ج».');
  assert.match(fitoutText({additions:1,added:[['كرسي',1]],removals:0,changes:['أُزيل «ج»'],more:3}),/كرسي · ما تغيّر: أُزيل «ج»، وتغييرات أخرى عددها 3\.$/);
  assert.match(fitoutText({...data.edit_preview,seating_overlap:true}),/تتداخل حدود/);
  // «خل غرف النوم ٤» on a plan that has four: his request changed, and that is said first.
  assert.equal(fitoutText({additions:0,removals:0,asked:'غيّر تعديلك بالكتابة طلبك: غرف النوم من 5 إلى 4. تُراجع هذه النسخة على طلبك الجديد.'}),
    'غيّر تعديلك بالكتابة طلبك: غرف النوم من 5 إلى 4. تُراجع هذه النسخة على طلبك الجديد. · لم نرصد فرقًا في الغرف وفتحاتها ولا في الأثاث مقارنةً بالنسخة السابقة.');
  assert.equal(draftSummary(data,packet),fitoutText(data.edit_preview));
  const [wall,plan]=structuredClone([data,packet]);
  const note='إضافة سور بارتفاع 2.4 م وعدد فتحات 1';
  wall.history[0].note=note;
  Object.assign(wall.edit_preview,{additions:0,removals:0,added:[]});
  Object.assign(plan.projections[0].site,{boundary_wall:true,boundary_wall_h:2.4});
  plan.projections[0].site_access={height_m:2.4,walls:[{edge:'S',rect:[0,19.8,20,.2]}],
    gates:[{edge:'N',x:4,width:2}],problems:[]};
  assert.equal(draftSummary(wall,plan),'أُضيف سور بارتفاع 2.4 م. إجمالي الفتحات 1. راجع المداخل قبل الاعتماد.');
  for(const change of [
    d=>d.history[0].note='تعديل آخر',d=>d.history[0].note=note+' من الوصف',
    d=>d.history[0].state='APPROVED',d=>d.edit_preview.parent_id='other',
    (_,g)=>g.model_hash='other',(_,g)=>g.revision_id='v1',(_,g)=>g.site.boundary_wall=false,
    (_,g)=>g.site.boundary_wall_h=3,(_,g)=>delete g.site_access,(_,g)=>g.site_access.walls=[],
    (_,g)=>g.site_access.problems.push('GATE_OVERLAP'),(_,g)=>g.site_access.gates.push({edge:'W',x:2,width:2})
  ]){
    const [d,p]=structuredClone([wall,plan]);
    change(d,p.projections[0]);
    assert.equal(draftSummary(d,p),fitoutText(d.edit_preview),String(change));
  }
  wall.history[0].note='إضافة سور بارتفاع 2.4 م وعدد فتحات 2';
  plan.projections[0].site_access.gates.push({edge:'W',x:4,width:1.5});
  assert.match(draftSummary(wall,plan),/إجمالي الفتحات 2/);
  console.log('PASS perimeter summaries use the measured gates of the matching draft only');

  // The studio shows the version asked for, from its saved plan, or the member is left on its review.
  const {studioDrafts,memberStudio}=await import('../../public/app/ui/member-studio.mjs');
  const real={...memberStudio};
  Object.assign(globalThis,{window:{ACS:{}},document:{getElementById:()=>null}});
  const run=async({answer,change=()=>{},ready=true,open=true,automatic=false,id='v2',state=data}={})=>{
    const seen={asked:[],shown:[],steps:[],views:[],said:[]};
    const view={state,packet,revisionEpoch:1,projectId:'p'};
    window.ACS.guestView=(...a)=>seen.views.push(a);
    Object.assign(memberStudio,{ready:async()=>ready,reopen:()=>false,inspect:()=>({open}),closeHere:()=>{},designer:o=>{seen.shown.push(o);return !!o.building;}});
    const {showDraft}=studioDrafts({fileReason:(e,text)=>/[\u0600-\u06FF]/.test(e.message)?e.message:text,read:()=>view,step:n=>seen.steps.push(n),status:t=>seen.said.push(t),
      api:async body=>{seen.asked.push(body);change(view);if(answer instanceof Error)throw answer;return answer;}});
    await showDraft(id,automatic);return seen;
  };
  const building={levels:[],floors:{}},good={revision_id:'v2',building,changed_level:1};
  let seen=await run({answer:good});
  assert.deepEqual(seen.asked,[{action:'draft_model',revision_id:'v2'}]);
  assert.equal(seen.shown[0].file,good,"with the server's own drawing of it, when it came");
  assert.equal(seen.shown[0].building,building);assert.equal(seen.shown[0].own,true);assert.equal(seen.shown[0].draft,true);assert.equal(seen.shown[0].ready,false);
  assert.deepEqual([seen.steps,seen.views],[[],[['cutaway','F1']]],'an edit inside one storey opens on it');
  assert.deepEqual((await run({answer:{...good,changed_level:null}})).views,[]);
  for(const bad of [{answer:{...good,revision_id:'v1'}},{answer:{revision_id:'v2'}},{answer:new Error('no')},{ready:false}]){
    seen=await run(bad);assert.deepEqual([seen.steps,seen.said.length],[[3],1],'its review, and why: '+JSON.stringify(bad));
  }
  assert.deepEqual((await run({answer:new Error('no')})).said,['تعذّر عرض مجسّم المسودة. المسودة محفوظة، وفتحنا مخططها للمراجعة.']);
  assert.deepEqual((await run({answer:new Error('أكمل قيم الأبواب أولًا.')})).said,['أكمل قيم الأبواب أولًا. المسودة محفوظة، وفتحنا مخططها للمراجعة.'],'the reason of the back end comes first');
  // moved on meanwhile, the studio closed under an edit sent from it, another version, an approved one
  for(const none of [{answer:good,change:v=>v.revisionEpoch++},{answer:good,automatic:true,open:false},{answer:good,id:'v1'},
    {answer:good,state:{...data,history:[{...data.history[0],state:'APPROVED'}]}}]){
    seen=await run(none);assert.deepEqual([seen.shown,seen.steps,seen.said],[[],[],[]],JSON.stringify(none));
  }
  Object.assign(memberStudio,real);
  // A renderer may return without throwing, yet have drawn nothing. Do not claim
  // that it opened: the approved route can use its other viewer, and a draft's
  // saved-plan renderer can try the building before returning to the review.
  const noRender={shown:false,reason:'SUPERSEDED'};
  let fallbackCalls=0;
  window.ACS={
    setApprovedGLTF:async()=>noRender,
    setDraftGLTF:async()=>noRender,
    setModel:()=>{fallbackCalls++;throw Object.assign(new Error('cannot draw test building'),{code:'TEST_FALLBACK_REACHED'});}
  };
  const view={building,revisionId:'v2',version:2,key:'v2',file:{gltf:{},model_hash:'hash2'},receipt:{},bytes:new Uint8Array(1)};
  assert.equal(await memberStudio.approved(view),false,'not shown means the approved fallback must run');
  assert.equal(memberStudio.inspect().failure.code,'APPROVED_STUDIO_NOT_SHOWN');
  assert.equal(await memberStudio.designer({...view,draft:true}),false,'if both renderers fail, the draft must return to review');
  assert.equal(fallbackCalls,1,'the saved building renderer was attempted after the file was not drawn');
  let selectionCurrent=true;
  window.ACS.setDraftGLTF=async()=>{selectionCurrent=false;return noRender;};
  assert.equal(await memberStudio.designer({...view,draft:true,current:()=>selectionCurrent}),true,'a moved-away view is cancelled, not replaced');
  assert.equal(fallbackCalls,1,'never draw stale geometry after navigation');
  delete globalThis.window;delete globalThis.document;
  console.log('PASS: a draft is shown from its own saved plan only, or its review is, and unsuccessful renders do not report success');
}

{
 const {arrivalOpenings}=await import('../../public/app/ui/member-studio-panel.mjs');
 const site={w:24,d:29,streets:[{side:'E'}],features:[
  {kind:'parking',rect:[18.5,2,5.5,2.6]},{kind:'parking',rect:[18.5,4.6,5.5,2.6]},
  {kind:'path',rect:[19,10.5,5,1.5]},{kind:'path',rect:[.3,3,5,2]},
  {kind:'parking',rect:[3,0,2.7,5.5]},{kind:'path',rect:[23.5,0,.5,1.5]}]};
 const orig=structuredClone(site);
 assert.deepEqual(arrivalOpenings(site),[{edge:'E',start:2,width:5.2,use:'vehicle'},{edge:'E',start:10.5,width:1.5,use:'person'}]);
 assert.deepEqual(arrivalOpenings({...site,streets:[]}),[]);
 assert.deepEqual(arrivalOpenings({w:28,d:38,streets:['N'],features:[
   {kind:'truck_court',rect:[8.5,0,12,9]},{kind:'path',rect:[26.2,0,1.6,35]}]}),
   [{edge:'N',start:8.5,width:12,use:'service'},{edge:'N',start:26.2,width:1.6,use:'person'}]);
 assert.deepEqual(site,orig);
 console.log('PASS perimeter suggestions follow the stated street and measured approach widths');
}
