// The confirmation of a full design (design-start.mjs). Owner 2026-12-24: what a word rule doubts
// in a description is said once, and he may start all the same; the AI reads the whole of it.
import assert from 'node:assert/strict';
import {DOUBT_LEAD,DOUBT_NEXT,DOUBT_SIZES,EDIT_DOUBT,START_AS_WRITTEN,designHeld,fillDoubts,sentBrief,typedLinesSent,typedNote} from '../../public/app/ui/design-start.mjs';
import {buildStatedProgram} from '../../public/app/core/brief-program.mjs';

const VILLA='فيلا دورين على أرض 20 × 30 م';
const refusal=code=>Object.assign(new Error('الارتدادات لا تترك مساحة بناء.'),{code});
const calls=[];
const api=answer=>async body=>{calls.push(body);if(answer instanceof Error)throw answer;return answer;};
const ROWS=[{label:'عدد الأدوار',shown:'2'},{label:'صالة دائرية',shown:'يُرسم بجدار منحنٍ',advisory:true}];

// The page's doubts and the server's, each once, beside the rows the review will hold.
let held=await designHeld(api({rows:ROWS,doubts:['تعارض','مجموع الغرف أكبر من الأرض',7,'']}),'فيلا',[],{},['تعارض']);
assert.equal(calls.at(-1).as_written,true);
assert.deepEqual(held.doubts,['تعارض','مجموع الغرف أكبر من الأرض']);
assert.deepEqual(held.items,['عدد الأدوار: 2']);
assert.deepEqual(held.notDone,[ROWS[1]]);
// Each says what is doubted, not that nothing started: the choice stands under it.
held=await designHeld(api({rows:[],doubts:['مجموع الغرف 228.5 م². عدّل وصفك ثم أعد الطلب.']}),'فيلا',[],{},
  ['الوصف يذكر «دورين» والحقل 3. صحّح أحدهما قبل التصميم.','هل الغرفة دور إضافي؟ لم يبدأ التصميم ولم يُحتسب أي طلب.','راجع المساحة 3.5 قبل التصميم.']);
assert.deepEqual(held.doubts,['الوصف يذكر «دورين» والحقل 3.','هل الغرفة دور إضافي؟','راجع المساحة 3.5 قبل التصميم.','مجموع الغرف 228.5 م².']);
// A start sends them word for word, all of them: his yes covers what he read (acs_designer_workspace.accepted_doubts).
assert.equal(held.said.length,4);assert.equal(held.said[3],'مجموع الغرف 228.5 م². عدّل وصفك ثم أعد الطلب.');
const many=Array.from({length:12},(_,i)=>'شك '+i);
assert.equal((await designHeld(api({rows:[],doubts:many}),'فيلا',[],{},[])).doubts.length,12,'none is hidden');
// No sentence orders a correction beside a button that starts, or promises what the start gives up.
for(const [raw,shown] of [
  ['تغيّر الوصف وبقي قرار سابق عن «نطاق القياس». راجع السطر أو احذفه قبل المتابعة.','تغيّر الوصف وبقي قرار سابق عن «نطاق القياس».'],
  ['تكرر قرار «نطاق العدد». أبقِ إجابة واحدة في الوصف ثم تابع.','تكرر قرار «نطاق العدد».'],
  ['الزيادة 50 م² قبل الارتدادات. عدّل القياسات أو وضّح الوحدة في الوصف. لن نقلّص المبنى تلقائيًا.','الزيادة 50 م² قبل الارتدادات.'],
  ['وصفك «فيلا» لا يذكر ما نصمم عليه: لا أبعاد. أضف إلى وصفك إجابة سؤال واحد على الأقل ثم أعد الطلب: ١) كم عدد الأدوار؟ لم يبدأ التصميم ولم يُحتسب أي طلب.',
    'وصفك «فيلا» لا يذكر ما نصمم عليه: لا أبعاد. أسئلة تفيد التصميم: ١) كم عدد الأدوار؟']])
  assert.deepEqual((await designHeld(api({rows:[],doubts:[raw]}),'فيلا',[],{},[])).doubts,[shown]);
// None: the confirmation is the one it was.
held=await designHeld(api({rows:ROWS}),'فيلا دورين',[],{},[]);
assert.deepEqual(held.doubts,[]);
assert.match((await designHeld(api({rows:[]}),'فيلا هادئة',[],{},[])).more,/لم نقرأ في وصفك رقمًا/);
assert.equal((await designHeld(api({rows:[],doubts:['لا يذكر ما نصمم عليه']}),'فيلا',[],{},[])).more,'','the doubt says it already');
// The whole description is compared with a new design; a design from an uploaded plan is not read again.
const one=api({rows:[{label:'عدد الأدوار',shown:'2'}]});
assert.match((await designHeld(one,'فيلا دورين',[],{},[])).more,/ثم يقارن الذكاء الاصطناعي التصميم بوصفك كله إن تيسّر/);
assert.match((await designHeld(one,'فيلا دورين',[],{source_id:'s1'},[])).more,/ولا يُراجَع التصميم عليه آليًا/);
// His own plan with no description: only his boxes are told, and nothing speaks of «وصفك».
const boxes={lines:['غرفة سائق.'],unused:['8 شقق في المبنى كله.'],unread:['نسبة البناء «400»']},told=typedNote(boxes,false,false);
assert.equal(told,'أضفنا إلى طلبك ما كتبته في خانات الخطوة 1: غرفة سائق. ولم نُدخل خانات لا تخص نوع مبناك: 8 شقق في المبنى كله. اكتبها في خانة الوصف إن أردتها. ولم نأخذ قيمة لا تصح في خانتها: نسبة البناء «400».');
for(const rows of [[],[{label:'غرف النوم',shown:'6'}]]){
  held=await designHeld(api({rows}),'صمّم المبنى كما في مخططي المرفوع.\nغرفة سائق.',[],{source_id:'s1'},[],told,false);
  assert.ok(held.more.endsWith(told),held.more);assert.deepEqual(held.items,rows.map(r=>r.label+': '+r.shown));
  assert.doesNotMatch(held.lead+held.more,/وصفك/);
}
// nothing to send with the plan, a box named as left out: said without asking the server
const asked=calls.length;held=await designHeld(api(new Error('BRIEF')),'',[],{source_id:'s1'},[],'ولم نُدخل',false);
assert.deepEqual([held.more,held.items,held.doubts,calls.length],['ولم نُدخل',[],[],asked]);
// The quick run keeps its own way: no choice asked, a doubt of the server's stops it.
await assert.rejects(designHeld(api(refusal('BRIEF_SETBACKS_LEAVE_NO_ROOM')),'فيلا',[],{quick:1}),/الارتدادات/);
assert.equal('as_written' in calls.at(-1),false);assert.equal(calls.at(-1).quick,true);
// His other boxes travel as whole lines of the brief, and are named as typed (``typed_lines``).
const LINES=['غرفة سائق.','4 مواقف سيارات.'],sentTo=[],takes=known=>async body=>{sentTo.push(body);if(body.typed_lines&&!known)throw refusal('INVALID_PLAN_COMMAND');return {rows:ROWS};};
held=await designHeld(takes(true),'فيلا\n'+LINES.join('\n'),[],{},[],'',true,LINES);
assert.deepEqual([sentTo.at(-1).typed_lines,held.typed,sentTo.length],[LINES,LINES,1]);
// A server of the release before knows no such field: the list is asked for once more without it, and the start sends none.
held=await designHeld(takes(false),'فيلا',[],{},[],'',true,LINES);
assert.deepEqual(['typed_lines' in sentTo.at(-1),held.typed,sentTo.length,held.items],[false,[],3,['عدد الأدوار: 2']]);
held=await designHeld(takes(true),'فيلا',[],{},[]);assert.deepEqual(['typed_lines' in sentTo.at(-1),held.typed],[false,[]]);
assert.deepEqual(typedLinesSent([...LINES,'س'.repeat(301),...Array(80).fill('حوش.')]).length,60);
assert.ok(!typedLinesSent(['س'.repeat(301)]).length);
// The review never promises to stop an approval over what a machine read: each difference is shown to him first.
for(const [words,lead] of [[true,'سنقارن التصميم بما قرأناه في وصفك، ونعرض عليك كل فرق قبل الاعتماد:'],[false,'سنراجع التصميم على ما كتبته في الخانات، ونعرض عليك كل فرق قبل الاعتماد:']]){
  held=await designHeld(api({rows:ROWS}),'فيلا',[],{},[],'',words);assert.equal(held.lead,lead);}
// The server did not answer: the rows the page read are named, and its own doubts are still said.
held=await designHeld(api(new Error('network')),'فيلا',[{metric:'level_count',expected:3}],{},['تعارض']);
assert.deepEqual([held.items,held.doubts,held.notDone],[['عدد الأدوار 3'],['تعارض'],null]);

const doc={createElement:mk};
function mk(){return {children:[],textContent:'',hidden:false,ownerDocument:doc,append(...c){this.children.push(...c);},replaceChildren(...c){this.children=c;}};}
const box=mk(),go=mk(),edit=mk();go.textContent='ابدأ التصميم الكامل';
const read=(...said)=>({said,doubts:said});
fillDoubts(box,read('أ','ب'),go,edit);
assert.equal(box.hidden,false);
assert.deepEqual(box.children.map(c=>c.children.length?c.children.map(li=>li.textContent):c.textContent),[DOUBT_LEAD,['أ','ب'],DOUBT_NEXT]);
assert.deepEqual([go.textContent,edit.textContent],[START_AS_WRITTEN,EDIT_DOUBT]);
fillDoubts(box,read('المجموع 228 م². لن نصغّر غرفة ذكرت مقاسها دون موافقتك.'),go,edit);
assert.equal(box.children.at(-1).textContent,DOUBT_SIZES,'starting is his yes to smaller sizes, and it says so');
go.textContent='أوافق';fillDoubts(box,null,go,edit);
assert.deepEqual([box.hidden,box.children.length,go.textContent,edit.textContent],[true,0,'أوافق','تعديل الطلب'],'the next confirmation is not changed');

// Beside a doubt about a box, the page says that what he typed is what the design is held to.
held=await designHeld(api({rows:ROWS}),VILLA,buildStatedProgram({brief:VILLA,levels:'3'},[]).requirements,{},['تعارض بين الوصف والحقول في عدد الأدوار: الوصف يذكر «دورين» والحقل 3. صحّح أحدهما قبل التصميم.']);
fillDoubts(box,held,go,edit);
assert.equal(box.children.at(-1).textContent,'أما ما كتبته في الخانات فنأخذ به ونراجع التصميم عليه: عدد الأدوار 3.');
fillDoubts(box,{...held,said:['مجموع الغرف كبير'],doubts:['مجموع الغرف كبير']},go,edit);
assert.equal(box.children.at(-1).textContent,DOUBT_NEXT,'a doubt about the words alone says nothing of the boxes');
// What he typed in a box holds, whatever a machine read in his words (release A, 27 Dec 2026): its row
// rests on its own written line, and what contradicts it is still said.
const typedRow=(out,metric)=>{const r=out.requirements.find(r=>r.metric===metric);assert.equal(r.source_id,'brief:form',metric);
  assert.equal([...out.brief].slice(r.source_span.start,r.source_span.end).join(''),r.evidence);return r.expected;};
const cases=[[{brief:VILLA,levels:'3'},/عدد الأدوار/,'عدد الأدوار: 3',{level_count:3}],
  [{brief:VILLA,width:'15',depth:'25'},/أبعاد الأرض/,'عرض الموقع (م): 15',{site_width_m:15,site_depth_m:25}],
  [{brief:'فيلا دورين وغرفة شغالة بالسطح',levels:'2'},/شغالة/,'عدد الأدوار: 2',{level_count:2}],
  [{brief:'فيلا، بدون دور ثالث',levels:'4'},/بدون دور ثالث/,'عدد الأدوار: 4',{level_count:4}],
  [{brief:'عمارة من 3 أدوار على أرض 20 × 30 م. نريدها من 4 أدوار.',levels:'3'},/بأكثر من قيمة/,'عدد الأدوار: 3',{level_count:3}]];
for(const [input,said,kept,typed] of cases){
  assert.throws(()=>buildStatedProgram(input),said,'thrown without the list, as before');
  const doubts=[],out=buildStatedProgram(input,doubts);
  assert.equal(doubts.length,1,input.brief);assert.match(doubts[0],said);
  assert.ok(out.brief.startsWith(input.brief)&&out.brief.includes(kept),out.brief);
  for(const [metric,value] of Object.entries(typed))assert.equal(typedRow(out,metric),value,input.brief);
  assert.ok(sentBrief(out,input.brief,input.brief).includes(kept),'sent with the design');
}
// The words' own land gives way beside a typed one; the storeys nobody typed are still theirs.
assert.deepEqual(buildStatedProgram({brief:VILLA,width:'15',depth:'25'},[]).requirements.map(r=>[r.metric,r.source_id]),
  [['site_width_m','brief:form'],['site_depth_m','brief:form'],['level_count','brief:text']]);
// The same number in the words and in the box: his box is the row, so no later reading of the words moves it.
assert.equal(typedRow(buildStatedProgram({brief:'فيلا، عدد الأدوار 2',levels:'2'}),'level_count'),2);
const doubts=[];buildStatedProgram({brief:VILLA,width:'20',depth:'30'},doubts);assert.deepEqual(doubts,[],'the same land in other words is no doubt');
assert.equal(sentBrief(buildStatedProgram({brief:'فيلا هادئة'}),'فيلا هادئة','فيلا هادئة'),'فيلا هادئة');
assert.equal(sentBrief({brief:'كما في مخططي',requirements:[]},'كما في مخططي',''),'','a drawing with no description stays without one');
assert.throws(()=>buildStatedProgram({brief:VILLA,levels:'2.5'},[]),/عددًا صحيحًا/,'a field that is no number is still his to correct');
for(const said of [DOUBT_LEAD,DOUBT_NEXT,DOUBT_SIZES,EDIT_DOUBT,START_AS_WRITTEN])assert.doesNotMatch(said,/[a-z٠-٩]/i);
console.log('PASS: a doubt is said once, and the design may start on the description as written');
