const A='/home/user/wt/r1/public/app/';
const P=await import(A+'core/brief-program.mjs');
const T=await import(A+'core/typed-lines.mjs');
const B=await import(A+'core/building-type.mjs');
const L=await import(A+'core/plot-rules.mjs');
const D=await import(A+'core/brief-decisions.mjs');
const row=r=>({m:r.metric,role:r.role,exp:r.expected??r.sides,src:r.source,id:r.source_id,ev:(r.evidence||'').slice(0,50)});
const show=(t,f)=>{try{const v=f();console.log('\n# '+t+'\n'+JSON.stringify(v));}catch(e){console.log('\n# '+t+'\nTHROWS '+(e.code||'')+' '+e.message);}};
const st=(brief,o={},doubts=[])=>{const r=P.buildStatedProgram({brief,width:'',depth:'',levels:'',...o},doubts);return {rows:r.requirements.map(row),doubts,glued:r.brief===brief?'':r.brief.slice(brief.length)};};
// (a) typed = reading
show('S1 typed 3 floors, words say 3 floors',()=>st('فيلا من 3 أدوار فيها مجلس وصالة ومطبخ',{levels:'3'}));
show('S1b typed 3 floors, words silent',()=>st('فيلا فيها مجلس وصالة ومطبخ وحوش',{levels:'3'}));
// (b) typed against a misreading
for(const b of ['فيلا بدل بيتنا القديم اللي كان من 3 أدوار، فيها مجلس وصالة ومطبخ','نبي فيلا، وبيت جارنا 3 أدوار يكشف علينا، وفيها مجلس وصالة','عندي عمارة قديمة من 4 أدوار ببيعها وأبني مكانها فيلا فيها مجلس وصالة',
 'فيلا أكبر من شقتي الحالية في مبنى من 5 أدوار، فيها مجلس وصالة ومطبخ'])
  {show('S2 typed 2 floors: '+b,()=>st(b,{levels:'2'}));show('S2 none typed',()=>st(b));}
// (c) plot clash drops land rows
for(const b of ['فيلا دورين، أرض أخوي 15 × 20 م جنبنا، وفيها مجلس وصالة','بعت أرض 15 × 20 م واشتريت غيرها، وأبي فيلا دورين فيها مجلس'])
  {show('S3 typed 20x25: '+b,()=>st(b,{width:'20',depth:'25',levels:'2'}));show('S3 none typed',()=>st(b));}
