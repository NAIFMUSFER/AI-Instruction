// The review's card «طلبك بندًا بندًا»: what the AI's reading of his description found in the
// design, missing first, in his own words and plain Arabic (acs_brief_judge.view).
import assert from 'node:assert/strict';
import {REQUEST_MISSING,REQUEST_STALE,REQUEST_UNVERIFIED,REQUEST_STATE,fillRecord,requestLead} from '../../public/app/ui/repair-record.mjs';

const made=[];
const doc={getElementById:id=>made.find(n=>n.id===id)||null,createElement:mk};
function mk(tag){
  return {tag,children:[],textContent:'',hidden:false,className:'',dataset:{},ownerDocument:doc,setAttribute(){},
    append(...c){this.children.push(...c);},replaceChildren(...c){this.children=c;},addEventListener(){},
    querySelector(t){return this.children.find(c=>c.tag===t);},after(n){made.push(n);}};
}
const lines=ul=>ul.children.map(li=>li.children.map(p=>p.textContent));
const DEMANDS=[{words:'مجلس كبير',state:'met'},{words:'غرفة خادمة في العلوي',state:'unmet',why:'لا توجد غرفة خادمة في الدور العلوي.'},
  {words:'واجهة حجر',state:'unseen',why:'لا تظهر مادة الواجهة في المخطط.'},{words:'تسعة مواقف',state:'part',why:'في التصميم ستة.'}];

const anchor=mk('section');
assert.deepEqual(fillRecord(anchor,{repairs:[],brief_judgement:null}),[]);
assert.equal(doc.getElementById('cwRequest'),null,'a design nobody read has no card');

fillRecord(anchor,{repairs:[],brief_judgement:{demands:DEMANDS,stale:false}});
const box=doc.getElementById('cwRequest'),[title,lead,open,fold]=box.children;
assert.equal(title.textContent,'طلبك بندًا بندًا');
assert.equal(lead.textContent,'وجدت المراجعة 1 من 4 من البنود المعروضة في التصميم. '+REQUEST_MISSING+' '+REQUEST_UNVERIFIED);
assert.deepEqual(lines(open),[['ناقص: «غرفة خادمة في العلوي»','لا توجد غرفة خادمة في الدور العلوي.'],
  ['ناقص جزئيًا: «تسعة مواقف»','في التصميم ستة.'],['لم يُتحقَّق منه: «واجهة حجر»','لا تظهر مادة الواجهة في المخطط.']]);
assert.match(lead.textContent,/لا يعني ذلك أنها مفقودة/);
assert.equal(fold.children[0].textContent,'الموجود في التصميم (1)');
assert.deepEqual(lines(fold.children[1]),[['موجود: «مجلس كبير»']]);
assert.equal(box.hidden,false);

// Corrected, and not read again: he is asked to look, nothing is called there.
fillRecord(anchor,{brief_judgement:{demands:[DEMANDS[0],{words:'غرفة خادمة',state:'recheck',why:'تأكد منه بنفسك.'}],stale:true}});
assert.deepEqual(lines(open),[['تأكد منه بنفسك: «غرفة خادمة»','تأكد منه بنفسك.']]);
assert.match(lead.textContent,/1 من 2 من البنود المعروضة في التصميم\. هذه المراجعة سبقت آخر تعديل/);

// Another version: the same card, never a second one; nothing missing, nothing asked of him.
fillRecord(anchor,{brief_judgement:{demands:[DEMANDS[0]],stale:true}});
assert.equal(made.filter(n=>n.id==='cwRequest').length,1);
assert.equal(lead.textContent,'وجدت المراجعة 1 من 1 من البنود المعروضة في التصميم. '+REQUEST_STALE);
fillRecord(anchor,{brief_judgement:{demands:[DEMANDS[1]]}});
assert.equal(fold.hidden,true);
fillRecord(anchor,{});
assert.equal(box.hidden,true,'a version without a reading hides it');
fillRecord(anchor,{brief_judgement:{demands:[{words:'',state:'met'},{words:'x',state:'constructor'},null]}});
assert.equal(box.hidden,true);
for(const said of [...Object.values(REQUEST_STATE),REQUEST_MISSING,REQUEST_STALE,requestLead({demands:DEMANDS})])assert.doesNotMatch(said,/[a-z]/i);
for(const unproved of [true,false]){
  fillRecord(anchor,{brief_judgement:{demands:Array(61).fill(DEMANDS[0]),unproved}});
  assert.match(lead.textContent,/٦٠ بندًا/);
  assert.doesNotMatch(lead.textContent,/وصفك كاملًا/);
  assert.equal(fold.children[1].children.length,60);
  if(unproved)assert.match(lead.textContent,/مسودة/);
}
console.log('PASS: his request is listed item by item, missing first, in plain Arabic');
