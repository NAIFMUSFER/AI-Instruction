import {page,store} from './fake.mjs';
const A='/home/user/wt/r1/public/app/';
const {createBriefEditor}=await import(A+'ui/brief-review.mjs');const {typedLines}=await import(A+'core/typed-lines.mjs');
const rows=p=>[...p.$('cwRequirements').children].map(t=>[t.querySelector('select').value,t.querySelector('[data-role]').value,t.querySelector('[data-value]').value]);
const sent=(ed,words,shown=true)=>{const d=[];const s=ed.stated(words,shown,d);return {rows:s.requirements.map(r=>r.metric+'='+r.expected+' '+r.source_id),left:s.left,doubts:d};};
const start=()=>{store.clear();const p=page();const errors=[];const ed=createBriefEditor(p.root,{storageKey:()=>'k',onError:e=>errors.push(e.message)});return {...p,ed,errors};};
// E1: a reading pressed with «استخدام كل القيم» overwrites what he typed, and is a typed value from then on
{const p=start();p.$('cwLevels').value='2';p.type('نبي فيلا، وبيت جارنا 3 أدوار يكشف علينا، وفيها مجلس وصالة، وبيت أهلي فيه 7 غرف نوم');
 console.log('# E1 before',p.$('cwLevels').value,JSON.stringify(sent(p.ed,p.$('cwBrief').value)));p.$('cwReadBrief').click();
 console.log('  cards:',[...p.$('cwBriefCandidates').walk()].filter(n=>n.className.includes('cw-badge')||n.tagName==='STRONG').map(n=>n.textContent).join(' | '));
 p.$('cwUseAllBrief')?.click();console.log('  after press: levels',p.$('cwLevels').value,'linked',p.ed.linked('cwLevels'),'table',JSON.stringify(rows(p)),p.errors);
 // he then corrects the text: the values stay, now typed
 p.type('نبي فيلا فيها مجلس وصالة');console.log('  words corrected: levels',p.$('cwLevels').value,JSON.stringify(sent(p.ed,p.$('cwBrief').value)),'| glued:',typedLines(p.$('cwBrief').value,{...p.ed.boxes(),dwelling:true},{}).lines);}
// E2: another device: a version whose rows were read by a pattern. Box: linked. Table: as his own.
{const p=start();const brief='فيلا دورين فيها مجلس وصالة، وبيت أهلي فيه 7 غرف نوم وما كفّتنا';
 p.ed.fill({brief,requirements:[{id:'a',metric:'level_count',expected:2,source:'requested',source_id:'brief:text',evidence:'دورين',confirmed:true},{id:'b',metric:'room_count',role:'bedroom',expected:7,source:'requested',source_id:'brief:text',evidence:'7 غرف نوم',confirmed:true}]},'residential');
 console.log('\n# E2 opened: levels',p.$('cwLevels').value,'linked',p.ed.linked('cwLevels'),'| table',JSON.stringify(rows(p)));
 p.type('فيلا دورين فيها مجلس وصالة');console.log('  he removes the sentence: table',JSON.stringify(rows(p)),'| glued to the brief:',JSON.stringify(typedLines(p.$('cwBrief').value,{...p.ed.boxes(),dwelling:true},{}).lines));}
// E3: folded boxes: his typed value gives way to the reading
{const p=start();p.$('cwLevels').value='2';p.$('cwWidth').value='20';p.$('cwDepth').value='25';p.type('نبي فيلا، وبيت جارنا 3 أدوار يكشف علينا، وفيها مجلس وصالة');
 console.log('\n# E3 folded',JSON.stringify(sent(p.ed,p.$('cwBrief').value,false)));}
// E4: a followed box (example or version) keeps its reading as the page's «typed» box
{const p=start();p.ed.fill({brief:'فيلا دورين على أرض 20 × 25 م فيها مجلس',requirements:[{metric:'site_width_m',expected:20,source_id:'brief:text',evidence:'x'},{metric:'site_depth_m',expected:25,source_id:'brief:text',evidence:'x'},{metric:'level_count',expected:2,source_id:'brief:text',evidence:'دورين'}]},'residential');
 console.log('\n# E4 as opened',JSON.stringify(sent(p.ed,p.$('cwBrief').value)));
 for(const t of ['فيلا دورين على أرض 22 × 30 م فيها مجلس','فيلا فيها مجلس، وبيت جارنا 4 أدوار']){p.type(t);console.log('  edited to:',t,'→ boxes',p.$('cwWidth').value,p.$('cwDepth').value,p.$('cwLevels').value,JSON.stringify(sent(p.ed,t)));}}
