import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

// Launch test 2026-12-06 (L3-16): «المشروع» was a flat list of 47 bare names; six were
// «QA عمارة الزاوية» and two «QA عمارة المالك», and nothing told them apart. Each project
// now reads its name, the state of its latest version and the day it last changed; a
// name shared by several projects adds the time. The option's own text stays the name,
// which the page reads back (the file names, the delete confirmation).
const source=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
const start=source.indexOf('const PROJECT_STATE='),end=source.indexOf('function mount(){',start);
assert.ok(start>0&&end>start,'the project list helpers are in the page');
const options=[],select={replaceChildren(){options.length=0;},value:'',get options(){return options;}};
const context=vm.createContext({
  $:id=>{assert.equal(id,'cwProject');return select;},
  el:(tag,text)=>{const o={tag,textContent:text,value:'',dataset:{},label:undefined};options.push(o);return o;},
  projectId:'b',state:null,
  window:{ACS_AUTH:{freshSession:async()=>({access_token:'t'}),acsFetchJSON:async(url,body)=>{assert.equal(url,'/v1/auth/projects');assert.deepEqual({...body},{action:'list'});return {projects:rows};}}},
});
const rows=[
  {id:'a',name:'قياس-العدة-فيلا-3',state:'APPROVED',created_at:'2026-12-06T08:20:00Z',updated_at:'2026-12-06T09:30:00Z'},
  {id:'b',name:'QA عمارة الزاوية',state:'DRAFT',created_at:'2026-11-29T10:00:00Z',updated_at:'2026-11-29T10:05:00Z'},
  {id:'c',name:'QA عمارة الزاوية',state:'DRAFT',created_at:'2026-11-29T12:00:00Z',updated_at:'2026-11-29T12:40:00Z'},
  {id:'d',name:'إطلاق3-شقق',state:'EMPTY',created_at:'2026-12-06T09:00:00Z',updated_at:'2026-12-06T09:00:00Z'},
  {id:'e',name:'مشروع قديم'},                                      // a gateway without the new fields
];
vm.runInContext(source.slice(start,end)+';this.projectList=projectList;this.projectOptionLabel=projectOptionLabel;this.syncProjectOption=syncProjectOption;',context);
await context.projectList();
assert.deepEqual(options.map(o=>o.textContent),rows.map(r=>r.name),'the option text stays the project\'s name');
assert.deepEqual(options.map(o=>o.dataset.name),rows.map(r=>r.name));
assert.deepEqual(options.map(o=>o.value),['a','b','c','d','e']);
assert.equal(select.value,'b','the open project stays chosen');
const day=iso=>new Date(iso).toLocaleString('ar',{day:'numeric',month:'long'});
assert.equal(options[0].label,'قياس-العدة-فيلا-3 · نسخة معتمدة تخطيطيًا · '+day('2026-12-06T09:30:00Z'),'name, state (approved for planning, audit SLC-10) and the day it last changed');
assert.equal(options[3].label,'إطلاق3-شقق · بلا مخطط بعد · '+day('2026-12-06T09:00:00Z'));
assert.ok(options[1].dataset.full.startsWith('QA عمارة الزاوية · مسودة · '));
assert.notEqual(options[1].dataset.full,options[2].label,'two projects of one name are told apart');
assert.ok(options[1].dataset.full.length>('QA عمارة الزاوية · مسودة · '+day('2026-11-29T10:05:00Z')).length,'by the time as well');
assert.equal(options[4].label,'مشروع قديم','no state or date known: the name alone');
// Final audit 2026-12-11 (UX-7): the closed picker cut the full label mid-word on phones. The
// chosen project shows its name; its state is in the badge above the steps.
assert.equal(options[1].label,'QA عمارة الزاوية','the chosen project shows its name alone when the picker is closed');
assert.deepEqual(options.filter(o=>o.value!=='b').map(o=>o.label),options.filter(o=>o.value!=='b').map(o=>o.dataset.full),'the other projects keep their full label in the open list');
for(const o of options)assert.ok(!/[A-Za-z]/.test(o.label.replace(o.textContent,'')),'plain Arabic around the name: '+o.label);
console.log('PASS: the project list gives each project its state and the day it last changed; twins by the time too');

// Launch test round 4 (L4-8): «إطلاق3-شقق · بلا مخطط بعد» stayed in the picker after V1 was
// saved, until a reload. The open project's entry follows its versions as they are saved.
{
  const today=day(new Date().toISOString());
  context.projectId='d';await context.projectList();
  const open=()=>options.find(o=>o.value==='d');
  context.state={head:null,baseline:null};context.syncProjectOption();
  assert.equal(open().dataset.full,'إطلاق3-شقق · بلا مخطط بعد · '+day('2026-12-06T09:00:00Z'),'opened as listed');
  context.state={head:'plan_v1',baseline:null};context.syncProjectOption();
  assert.equal(open().dataset.full,'إطلاق3-شقق · مسودة · '+today,'V1 saved: a draft, changed today: '+open().dataset.full);
  assert.equal(open().label,'إطلاق3-شقق','the open project, closed picker: its name alone (UX-7)');
  assert.equal(open().textContent,'إطلاق3-شقق','the option text stays the name');
  context.state={head:'plan_v1',baseline:'plan_v1'};context.syncProjectOption();
  assert.ok(open().dataset.full.startsWith('إطلاق3-شقق · نسخة معتمدة تخطيطيًا · '),'approved for planning (audit SLC-10): '+open().dataset.full);
  context.projectId='a';context.state={head:'plan_a',baseline:'plan_a'};context.syncProjectOption();
  assert.equal(options[0].label,'قياس-العدة-فيلا-3 · نسخة معتمدة تخطيطيًا · '+day('2026-12-06T09:30:00Z'),'a project opened as listed keeps its day');
  console.log('PASS: round 4 (L4-8): the open project\'s entry says «مسودة» once V1 is saved, without a reload');
}
