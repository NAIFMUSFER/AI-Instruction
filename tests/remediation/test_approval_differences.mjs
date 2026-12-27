// The differences a machine's reading of his words leaves, as the approval card says them
// (public/app/ui/approval-differences.mjs). The box itself is tried in a browser
// (test_approval_differences_browser.cjs).
import assert from 'node:assert/strict';
import {READ_FIRST,differenceLine,differenceTicks,differencesCount,differencesLead,differencesOf,differencesTitle,askedNotes,editSaved,noteOf,
  savedWithDifferences,waitingInApproval} from '../../public/app/ui/approval-differences.mjs';
import {REPAIR_ASKED,REPAIR_LIST,repairCard} from '../../public/app/ui/failure-words.mjs';

let passed=0;const check=(name,run)=>{run();passed++;console.log('PASS: '+name);};
const row=(key,more={})=>({key,code:'REQUIREMENT_MISMATCH',requirement_id:'r-'+key,room_ref:null,said:null,understood:'5 غرف نوم',drawn:'4',group:'common',tick:null,why:null,
  judged:null,edit:false,accept_design_value:false,room_size:null,change:null,...more});

check('the count agrees with its noun',()=>{
  assert.deepEqual([1,2,3,10,11,26,100,103].map(n=>differencesCount(n)),['فرق واحد','فرقان','3 فروق','10 فروق','11 فرقًا','26 فرقًا','100 فرق','103 فروق']);
  assert.deepEqual([1,2,3,11].map(n=>differencesCount(n,true)),['فرق جديد','فرقان جديدان','3 فروق جديدة','11 فرقًا جديدًا']);
  assert.deepEqual([1,2,3].map(n=>differencesTitle(n)),['فرق واحد بين وصفك والتصميم','فرقان بين وصفك والتصميم','3 فروق بين وصفك والتصميم']);
  assert.equal(savedWithDifferences(3),'حُفظ المخطط نسخةً جديدة. فيه 3 فروق عن وصفك كما قرأناه: اقرأها في «اعتماد المخطط»، ثم اعتمده كما هو أو اطلب إصلاحها.');
  assert.match(savedWithDifferences(1),/فيه فرق واحد .*: اقرأه في .* أو اطلب إصلاحه\.$/);
  assert.equal('لا ملاحظات تحتاج إصلاحًا. و'+waitingInApproval(3),'لا ملاحظات تحتاج إصلاحًا. وفي «اعتماد المخطط» 3 فروق عن وصفك تنتظر نظرتك.');
});
check('a line says his words, what was understood and what is drawn, by where it came from',()=>{
  assert.equal(differenceLine(row('a',{said:'خمس غرف نوم'})),'كتبتَ: «خمس غرف نوم». فهمنا: 5 غرف نوم. في التصميم: 4.');
  assert.equal(differenceLine(row('a',{said:'«خمس غرف نوم»',understood:'5 غرف نوم.',drawn:'4.'})),'كتبتَ: «خمس غرف نوم». فهمنا: 5 غرف نوم. في التصميم: 4.','quoted and stopped once');
  assert.equal(differenceLine(row('a',{understood:'سور حول الأرض',drawn:'لا سور'})),'فهمنا من وصفك أنك تريد: سور حول الأرض. في التصميم: لا سور.');
  assert.equal(differenceLine(row('a',{edit:true,said:'خلها خمس'})),'طلبتَ في تعديلك: 5 غرف نوم. في التصميم: 4.','an edit is said without quotation marks');
  assert.equal(differenceLine(row('a',{said:'خمس غرف نوم'}),true),'كتبتَ: «خمس غرف نوم». فهمنا: 5 غرف نوم. في مخططك: 4.');
  assert.match(differencesTitle(1,true)+differencesLead(true),/وصفك ومخططك.*بمخططك/);
  assert.match(differenceLine(row('a',{understood:'',drawn:''})),/فرق عن وصفك/,'a line with no words still shows');
});
check('one tick for each line of his own words, one for the sizes, one for the common ones',()=>{
  const own=row('o1',{group:'own',tick:'أقبل 4 بدل 5'}),pool=row('o2',{group:'own',tick:'وجود المسبح يناسبني'}),s1=row('s1',{group:'sizes'}),s2=row('s2',{group:'sizes'}),c1=row('c1'),c2=row('c2',{group:'later kind'});
  assert.deepEqual(differenceTicks([own,pool,s1,s2,c1,c2]).map(t=>[t.text,t.keys]),[['أقبل 4 بدل 5',['o1']],['وجود المسبح يناسبني',['o2']],
    ['هذه المقاسات تناسبني.',['s1','s2']],['قرأت ما سبق، والتصميم كما هو يناسبني.',['c1','c2']]]);
  for(const one of [own,s1,c1])assert.equal(differenceTicks([one]).length,1);
  assert.equal(differenceTicks([row('x',{group:'own'})])[0].text,'التصميم كما هو يناسبني.','a line with no words of its own for the tick');
  assert.deepEqual(differencesOf([null,{},{key:''},own,own,'x']).map(r=>r.key),['o1']);assert.deepEqual(differencesOf(undefined),[]);
  assert.match(READ_FIRST,/^بقي قبل الاعتماد أن تقرأ الفروق/);
});
check('a line finds the note of the review behind it',()=>{
  const d=row('a'),notes=[{code:d.code,requirement_id:d.requirement_id,room_ref:null,message:'لم تُطلب قراءته'},{code:d.code,requirement_id:d.requirement_id,room_ref:null,asked:true,message:'م'}];
  assert.equal(noteOf(d,notes).message,'م');assert.equal(noteOf(row('b'),notes),null);assert.equal(noteOf(d,undefined),null);
  // A line whose note did not come is still one he can ask for in writing.
  assert.deepEqual(askedNotes([d,row('b',{change:'أضف غرفة.'})],notes).map(n=>[n.message,n.change]),[['م',undefined],['فهمنا من وصفك أنك تريد: 5 غرف نوم. في التصميم: 4.','أضف غرفة.']]);
});
check('a free edit never says that a difference stops the approval',()=>{
  const stop={code:'ROOM_UNREACHABLE',requirement_id:null,room_ref:['g','kitchen'],severity:'error',message:'لا باب للمطبخ'},asked={code:'REQUIREMENT_MISMATCH',requirement_id:'r-a',room_ref:null,severity:'error',asked:true,message:'طلبت 5'};
  const before={review_findings:[]},line='كتبتَ: «خمس غرف نوم». فهمنا: 5 غرف نوم. في التصميم: 4.',d=row('a',{said:'خمس غرف نوم'});
  // The words of ``edit_warnings`` are the review's raw ones: the state's own rows say which is asked.
  let out=editSaved('حُفظت نسخة جديدة',{edit_warnings:['نص خام']},before,{review_findings:[asked],differences:[d]});
  assert.deepEqual([out.text,out.stops],['حُفظت نسخة جديدة، وفيها فرق جديد عن وصفك: '+line,false]);
  out=editSaved('حُفظت نسخة جديدة',{edit_notes:['انتقل الباب'],edit_warnings:['نص خام']},before,{review_findings:[asked],differences:[d]});
  assert.equal(out.text,'حُفظت نسخة جديدة: انتقل الباب. وفيها فرق جديد عن وصفك: '+line);
  out=editSaved('حُفظت نسخة جديدة',{edit_warnings:['نص خام','لا باب للمطبخ']},before,{review_findings:[asked,stop],differences:[d]});
  assert.deepEqual([out.text,out.stops],['حُفظت نسخة جديدة. لكنها أضافت ملاحظات تمنع الاعتماد: لا باب للمطبخ. وفيها فرق جديد عن وصفك: '+line,true]);
  // A difference that was there before the edit is not said again.
  out=editSaved('حُفظت نسخة جديدة',{edit_warnings:['لا باب للمطبخ']},{review_findings:[asked]},{review_findings:[asked,stop],differences:[d]});
  assert.equal(out.text,'حُفظت نسخة جديدة. لكنها أضافت ملاحظات تمنع الاعتماد: لا باب للمطبخ.');
  // A server that marks nothing as asked: as it was.
  out=editSaved('حُفظت نسخة جديدة',{edit_notes:['انتقل الباب.'],edit_warnings:['أ','ب']},before,{review_findings:[stop]},t=>t+'!');
  assert.deepEqual([out.text,out.stops],['حُفظت نسخة جديدة: انتقل الباب. لكنها أضافت ملاحظات تمنع الاعتماد: أ! · ب!',true]);
  // The server may leave a difference out of ``edit_warnings``: it is said all the same.
  out=editSaved('حُفظت نسخة جديدة',{},before,{review_findings:[asked],differences:[d]});
  assert.deepEqual([out.text,out.stops],['حُفظت نسخة جديدة، وفيها فرق جديد عن وصفك: '+line,false]);
  assert.deepEqual(editSaved('حُفظت نسخة جديدة',{},before,{}),{text:'حُفظت نسخة جديدة.',stops:false,fresh:0});
});
check('the needs-repair card lists the differences apart from what stops the approval',()=>{
  const card=job=>{const nodes={},make=()=>({textContent:'',hidden:false,children:[],replaceChildren(){this.children=[];}}),$=id=>nodes[id]??=make();
    const el=(tag,text,parent)=>{const n={tag,textContent:text??'',children:[]};parent.children.push(n);return n;};
    assert.equal(repairCard({outcome:'needs_repair',revision_id:'v',...job},$,el),true);
    return [nodes.cwLastFailureFiles.children.map(c=>c.tag==='ul'?c.children.map(li=>li.textContent):c.textContent),nodes.cwLastFailureNext.textContent];};
  const stop={code:'ROOM_UNREACHABLE',message:'لا باب للمطبخ.'},asked={code:'REQUIREMENT_MISMATCH',message:'عدد غرف النوم: كتبت 5، وفي التصميم 4.',decision:true,asked:true},held={...asked,asked:undefined,message:'عدد الأدوار: 2، وفي التصميم 1.'};
  let [list,next]=card({blocking:[stop,asked],blocking_total:2});
  assert.deepEqual(list,[REPAIR_LIST,['لا باب للمطبخ.'],REPAIR_ASKED,['عدد غرف النوم: كتبت 5، وفي التصميم 4.']],'and its total counts the first list only');
  const alone=next;assert.equal(card({blocking:[stop,held],blocking_total:2})[1].length>alone.length,true,'only a held line waits for his decision');
  [list]=card({blocking:[stop,asked],blocking_total:5});assert.equal(list[1].length,2);assert.match(list[1][1],/3 /,'what is not listed is still counted');
  // Twelve of each kind: what he only reads, sent first, never takes the place of what stops him.
  [list]=card({blocking:[...Array.from({length:12},()=>asked),stop],blocking_total:13});assert.deepEqual([list[0],list[1],list[3].length],[REPAIR_LIST,['لا باب للمطبخ.'],12]);
  [list]=card({blocking:[stop,held],blocking_total:2});assert.deepEqual(list,[REPAIR_LIST,['لا باب للمطبخ.','عدد الأدوار: 2، وفي التصميم 1.']],'an older server marks none: as it was');
});
console.log('APPROVAL DIFFERENCES: '+passed+' passed');
