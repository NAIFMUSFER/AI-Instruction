// Launch test round 3 (2026-12-06), the review in plain words: L3-7 and L3-13.
// The shipped connected-workspace renderer runs here with a minimal DOM on the
// live villa's own review packet (fixtures/launch_r3/villa_v3_model.json, built
// by tools/acs_plan_review_packet.py), in the owner's view and the engineer's.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import fs from 'node:fs';
import vm from 'node:vm';
import * as labels from '../../public/app/core/plan-labels.mjs';
import * as program from '../../public/app/core/brief-program.mjs';
import * as dimensions from '../../public/app/core/room-dimensions.mjs';
import * as words from '../../public/app/ui/review-words.mjs';
import * as designStatus from '../../public/app/ui/design-status.mjs';
import * as typeScopeUI from '../../public/app/ui/type-scope.mjs';
import * as notDoneUI from '../../public/app/ui/not-done.mjs';
// FB-21: the assumptions card's module, imported by connected-workspace.mjs like the others.
import * as assumptionNotes from '../../public/app/ui/assumption-notes.mjs';
// FB-15 and FB-35: the failure card's words and the repair record, imported by the page too.
import * as failureWords from '../../public/app/ui/failure-words.mjs';
import * as repairRecord from '../../public/app/ui/repair-record.mjs';

// Live 2026-12-07: the designer's three-storey building of two flats a floor (its building.json).
const flats=JSON.parse(execFileSync(process.env.PYTHON||'python3',['-c',`
import json, sys
sys.path[:0] = ['.', 'tools']
import acs_agent_designer as D
from acs_plan_bridge import existing_geometry_verifier
from acs_plan_lock_binding import PlanLockWorkspace
from acs_plan_review_packet import build_review_packet
model = D.normalise_building(json.load(open('tests/remediation/fixtures/designer/light_well_flats.building', encoding='utf-8')))
ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
rev = ws.propose(model, brief='عمارة', requirements=[], expected_head=None, note='V1')
print(build_review_packet(ws, rev.id)['payload_json'])
`],{encoding:'utf8',maxBuffer:64*1024*1024}));
const villa=JSON.parse(execFileSync(process.env.PYTHON||'python3',['-c',`
import json, sys
sys.path[:0] = ['.', 'tools']
from acs_plan_bridge import existing_geometry_verifier
from acs_plan_lock_binding import PlanLockWorkspace
from acs_plan_review_packet import build_review_packet
model = json.load(open('tests/remediation/fixtures/launch_r3/villa_v3_model.json', encoding='utf-8'))
ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
rev = ws.propose(model, brief='فيلا', requirements=[], expected_head=None, note='L3-7')
print(build_review_packet(ws, rev.id)['payload_json'])
`],{encoding:'utf8',maxBuffer:64*1024*1024}));

class Element {
  constructor(){this.children=[];this.value='';this.dataset={};this.hidden=false;this.checked=false;this._text='';this.classList={contains:()=>false,toggle(){},add(){},remove(){}};this.style={};}
  set textContent(value){this._text=String(value);this.children=[];}
  get textContent(){return this._text+this.children.map(c=>c.textContent).join('');}
  append(...items){this.children.push(...items);}
  appendChild(item){this.children.push(item);return item;}
  replaceChildren(...items){this._text='';this.children=items;}
  setAttribute(){}
  removeAttribute(){}
  addEventListener(){}
  querySelectorAll(){return [];}
  querySelector(){return null;}
}
function workspace(){
  const elements=new Map();
  const document={body:new Element(),getElementById:id=>{if(!elements.has(id))elements.set(id,new Element());return elements.get(id);},createElement:()=>new Element(),addEventListener(){},querySelectorAll:()=>[]};
  const context={document,window:{addEventListener(){}},console,parseReviewFile:async raw=>JSON.parse(raw),...labels,...program,...dimensions,...words,...designStatus,...typeScopeUI,...notDoneUI,...assumptionNotes,...failureWords,...repairRecord,
    // The ready examples and the open report have their own suites; neither is part of the review.
    createReadyExamples:()=>({sync(){}}),closeReport(){},
    // The repair card has its own suites (test_fb35_self_healing.py, the page's repair checks); here it shows nothing.
    fillRecord:()=>[],
    // The fixture is a review packet without an active studio edit. Fail if that changes.
    studioDrafts:({read})=>({editCard(){assert.ok(!read().state.edit_preview);}})};
  vm.createContext(context);
  const source=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
  vm.runInContext(source.replace(/^import .*;\s*$/gm,'').replace(/^export /gm,'')+`
    draw=()=>{};
    globalThis.renderPacket=async packet=>renderState({review_packet:packet,revision_id:'r1',head:'r1',history:[{revision_id:'r1',version:1,state:'DRAFT',note:'fixture'}]},{keepStep:true});`,context,{filename:'connected-workspace.mjs'});
  const rows=id=>document.getElementById(id).children.map(row=>row.children.map(cell=>cell.textContent));
  return {context,document,rows,engineer:on=>{document.getElementById('cwEngineerIds').checked=on;}};
}
// Round 4: the standalone review page (public/plan-review/review.mjs), opened on the same
// packet. Its file-check rows are <dt>/<dd> pairs in #scopes.
function standalone(){
  const elements=new Map();
  const document={getElementById:id=>{if(!elements.has(id))elements.set(id,new Element());return elements.get(id);},createElement:()=>new Element(),createElementNS:()=>new Element(),querySelectorAll:()=>[]};
  const context={document,console,parseReviewFile:async raw=>JSON.parse(raw),MAX_FILE_BYTES:5*1024*1024,...labels};
  vm.createContext(context);
  const source=fs.readFileSync('public/plan-review/review.mjs','utf8');
  vm.runInContext(source.replace(/^import .*;\s*$/gm,'').replace(/^export /gm,'')+`
    draw=()=>{};
    globalThis.open=packet=>{versions=[packet];$('revision').value='0';showVersion();};`,context,{filename:'review.mjs'});
  const rows=()=>{const c=document.getElementById('scopes').children,out=[];for(let i=0;i<c.length;i+=2)out.push([c[i].textContent,c[i+1].textContent]);return out;};
  return {context,rows};
}
// The review as the villa's owner opened it: its scorecard, checks and storey facts.
const packet={...villa,projections:[],locks:{rooms:[],semantic:[]},requirements:[]};
let passed=0;const failed=[];
async function check(name,body){try{await body();passed++;console.log('PASS: '+name);}catch(error){failed.push(name);console.log('FAIL: '+name+' — '+String(error?.message||error).split('\n')[0].slice(0,400));}}

await check('L3-7: the owner reads the built-up area and the clear room areas, rounded',async()=>{
  const w=workspace();w.engineer(false);await w.context.renderPacket(packet);
  const metrics=w.rows('cwMetrics'),text=metrics.map(r=>r.join(' = ')).join('\n');
  const row=label=>metrics.find(r=>r[0]===label)?.[1];
  assert.equal(row('مسطحات البناء (م²، حتى الوجه الخارجي للجدران)'),'398.8\nالدور الأرضي: 206.2\nالدور الأول: 192.6',text);
  assert.equal(row('مجموع المساحات الصافية للغرف (م²)'),'347.6\nالدور الأرضي: 180\nالدور الأول: 167.6',text);
  const uses=row('المساحة الصافية حسب الاستخدام (م²)')||'';
  assert.match(uses,/^مدخل المبنى: 13\.5$/m,'the entrance by its clear area: '+uses);
  assert.match(uses,/^المجلس: 56\.6$/m,uses);
  for(const word of ['15.105','60.955','مساحة حدود الفراغات','غير متاح','إجمالي مساحة الأرضيات','كفاءة المساحة','غير المصنفة'])
    assert.ok(!text.includes(word),'«'+word+'» is not shown to the owner:\n'+text);
  assert.ok(!/\d\.\d{2,}/.test(text),'no area with more than one decimal:\n'+text);
});

await check('L3-7: the stair drawn on both floors is said, and walking on it stays the office\'s check',async()=>{
  const w=workspace();w.engineer(false);await w.context.renderPacket(packet);
  const checks=w.rows('cwChecks'),row=label=>checks.find(r=>r[0]===label)?.[1];
  assert.equal(row('الدرج بين الأدوار'),'يصل الدور الأرضي بالدور الأول: 19 درجة، ارتفاع الدرجة 16.8 سم، عمقها 28.5 سم، عرض الدرج 1.21 م. قياساته من معايير الرسم لأن التصميم لم يحددها.');
  const walk=row('المشي/الانتقال الفعلي بين الأدوار');
  // Round 5: the row leads with what was checked, then says what was not (walking on it).
  assert.equal(walk,labels.STAIR_WALK_DRAWN,walk);
  assert.match(walk,/^ما فُحص: الدرج مرسوم في المخططات والمجسّم ويصل بين الأدوار/,walk);
  assert.match(walk,/ما لم يُفحص: المشي الفعلي عليه \(ارتفاع السقف فوقه والدرابزين\)، ويراجعه المكتب الهندسي\.$/,walk);
  assert.doesNotMatch(walk,/^غير متحقق/,'a drawn stair does not lead with «غير متحقق»');
  assert.doesNotMatch(walk,/غير مكتملة/,'a drawn stair is not incomplete geometry');
});

await check('round 4: the standalone review page says the drawn stair in the in-app review\'s words',async()=>{
  const w=workspace();w.engineer(false);await w.context.renderPacket(packet);
  const inApp=w.rows('cwChecks'),app=label=>inApp.find(r=>r[0]===label)?.[1];
  const page=standalone();page.context.open(packet);
  const rows=page.rows(),row=label=>rows.find(r=>r[0]===label)?.[1];
  assert.equal(row('الدرج بين الأدوار'),app('الدرج بين الأدوار'),'the stair row: '+JSON.stringify(rows));
  assert.ok(row('الدرج بين الأدوار')?.startsWith('يصل الدور الأرضي بالدور الأول: 19 درجة'),row('الدرج بين الأدوار'));
  const walk=row('المشي/الانتقال الفعلي بين الأدوار');
  assert.equal(walk,app('المشي/الانتقال الفعلي بين الأدوار'),'the walk row says what the in-app review says');
  assert.match(walk,/^ما فُحص: الدرج مرسوم في المخططات والمجسّم/,walk);
  assert.doesNotMatch(walk,/غير مكتملة|لم يُنفّذ فحص/,'a drawn stair is neither incomplete nor unexamined');
  const {storeys,stair_links,...old}=packet;page.context.open(old);
  const before=page.rows().find(r=>r[0]==='المشي/الانتقال الفعلي بين الأدوار')[1];
  assert.ok(!page.rows().some(r=>r[0]==='الدرج بين الأدوار')&&/^غير متحقق — /.test(before),'an older file without the storey facts: '+before);
});

await check('L3-7: a packet without the storey facts reads as before',async()=>{
  const w=workspace();w.engineer(false);
  const {storeys,stair_links,...old}=packet;await w.context.renderPacket(old);
  const checks=w.rows('cwChecks');
  assert.ok(!checks.some(r=>r[0]==='الدرج بين الأدوار'));
  assert.match(checks.find(r=>r[0]==='المشي/الانتقال الفعلي بين الأدوار')[1],/هندسة الدرج أو المصعد.*غير مكتملة/);
  assert.ok(w.rows('cwMetrics').some(r=>r[0]==='مساحة حدود الفراغات (م²)'));
});

await check('L3-7: the engineer view adds the storey areas and keeps every scorecard row as measured',async()=>{
  const w=workspace();w.engineer(true);await w.context.renderPacket(packet);
  const metrics=w.rows('cwMetrics');
  assert.deepEqual(metrics.slice(0,2).map(r=>r[0]),['مسطحات البناء (م²، حتى الوجه الخارجي للجدران)','مجموع المساحات الصافية للغرف (م²)']);
  assert.equal(metrics.length,2+Object.keys(packet.scorecard.metrics).length,'then one row per scorecard metric');
  assert.ok(metrics.some(r=>r[0]==='مساحة حدود الفراغات (م²)'&&r[1]==='387.2'));
  assert.ok(metrics.some(r=>r[0]==='المساحة حسب الاستخدام (م²)'&&r[1].includes('مدخل المبنى: 15.105')),JSON.stringify(metrics));
});

await check('L3-13: review notes give the owner rooms, not coordinates',async()=>{
  const w=workspace();w.engineer(false);
  const gap='فراغ داخل المبنى مساحته 3.6 م² (نحو 0.6 × 6 م) لا تغطيه أي غرفة بين «المطبخ» و«الصالة» (x من 16.2 إلى 16.8 م، وz من 3 إلى 9 م)';
  const envelope='المساحة القابلة للبناء: x من 3 إلى 17 م وz من 4 إلى 21 م (14 × 17 م = 238 م²، 59.5٪ من الأرض).';
  const outside='2 من الفراغات خارج المساحة القابلة للبناء (x من 3 إلى 17، z من 4 إلى 21) — داخل الارتدادات.';
  assert.equal(w.context.ownerText(gap),'فراغ داخل المبنى مساحته 3.6 م² (نحو 0.6 × 6 م) لا تغطيه أي غرفة بين «المطبخ» و«الصالة»');
  assert.equal(w.context.ownerText(envelope),'المساحة القابلة للبناء: 14 × 17 م = 238 م²، 59.5٪ من الأرض.');
  assert.equal(w.context.ownerText(outside),'2 من الفراغات خارج المساحة القابلة للبناء — داخل الارتدادات.');
  // Final audit FA-17: a window past its wall read «على الحافة E … (offset=0.90 عرض=2.40, الطول=4.20)».
  const opening='[ground/hall] نافذة على الحافة E خارج حدود الجدار (offset=0.90 عرض=2.40, الطول=4.20).';
  const said=w.context.ownerText(opening);
  assert.ok(said.endsWith('نافذة في الجدار الشرقي خارج حدود الجدار (عرض الفتحة 2.4 م ومركزها على 0.9 م من طرف الجدار، وطول الجدار 4.2 م).'),said);
  assert.doesNotMatch(said,/offset|الحافة|[NSEW]\b|=/,said);
  w.engineer(true);
  assert.equal(w.context.ownerText(gap),gap,'the engineer keeps the coordinates');
  assert.equal(w.context.ownerText(opening),opening,'and the validator\'s numbers');
});

await check('live 2026-12-07: a use is one row whatever its spelling, and a flat\'s entrance is «مدخل الشقة»',async()=>{
  const w=workspace();w.engineer(false);await w.context.renderPacket({...flats,projections:[],locks:{rooms:[],semantic:[]},requirements:[]});
  const metrics=w.rows('cwMetrics'),row=label=>metrics.find(r=>r[0]===label)?.[1]||'';
  const uses=row('المساحة الصافية حسب الاستخدام (م²)'),counts=row('عدد الفراغات حسب الاستخدام');
  // bathrooms 48.4 and guest toilets 21.1 (live: two rows), six flats' entrances 51.8
  assert.match(uses,/^دورة المياه: 69\.5$/m,uses);
  assert.match(uses,/^مدخل الشقة: 51\.8$/m,uses);
  assert.match(counts,/^دورة المياه: 18$/m,counts);
  assert.match(counts,/^مدخل الشقة: 6$/m,counts);
  for(const text of [uses,counts]){
    assert.doesNotMatch(text,/^دورة مياه:/m,'no second spelling: '+text);
    assert.doesNotMatch(text,/مدخل المبنى/,'the flats\' entrances are not the building\'s: '+text);
    assert.equal(text.split('\n').length,new Set(text.split('\n').map(line=>line.split(':')[0])).size,'one row a use: '+text);
  }
  assert.match(uses,/^البهو: 30\.2$/m,'the building\'s own entrance hall keeps its name: '+uses);
  w.engineer(true);await w.context.renderPacket({...flats,projections:[],locks:{rooms:[],semantic:[]},requirements:[]});
  assert.ok(w.rows('cwMetrics').some(r=>r[0]==='عدد الفراغات حسب الاستخدام'&&/toilet|دورة مياه/.test(r[1])),'the engineer keeps the scorecard as measured');
});

await check('the record says so when a short AI request corrected the design',()=>{
  const free=repairRecord.repairsLead([{status:'applied'}]),asked=repairRecord.repairsLead([{status:'applied'},{status:'applied',asked:true}]);
  assert.ok(free.startsWith('بلا ذكاء اصطناعي ولا تكلفة. ما صُحّح'),free);
  assert.ok(asked.startsWith('بلا تكلفة عليك. منها ما صُحّح بطلب قصير للذكاء الاصطناعي قبل حفظ التصميم. ما صُحّح'),asked);
  assert.ok(!asked.includes('بلا ذكاء اصطناعي'),asked);
});

console.log(`REVIEW PLAIN WORDS: ${passed} passed, ${failed.length} failed`);
if(failed.length){console.log('FAILED: '+failed.join(' | '));process.exitCode=1;}
