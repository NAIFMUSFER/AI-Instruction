// Composes the body designFull() sends (connected-workspace.mjs 1700-1740) from the same modules.
import {writeFileSync} from 'node:fs';
const A='/home/user/wt/r1/public/app/';
const P=await import(A+'core/brief-program.mjs');const T=await import(A+'core/typed-lines.mjs');const S=await import(A+'ui/design-start.mjs');
const cases=[
 ['S1 typed=read',        'فيلا من 3 أدوار فيها مجلس وصالة ومطبخ',{levels:'3'},{}],
 ['S1b typed alone',      'فيلا فيها مجلس وصالة ومطبخ وحوش',{levels:'3'},{}],
 ['S2 typed 2, neighbour 3','نبي فيلا، وبيت جارنا 3 أدوار يكشف علينا، وفيها مجلس وصالة',{levels:'2'},{}],
 ['S2n nothing typed',    'نبي فيلا، وبيت جارنا 3 أدوار يكشف علينا، وفيها مجلس وصالة',{},{}],
 ['S3 typed land, sold land','بعت أرض 15 × 20 م واشتريت غيرها، وأبي فيلا دورين فيها مجلس',{width:'20',depth:'25',levels:'2'},{}],
 ['S4 table: 6 bedrooms', 'فيلا دورين فيها مجلس وصالة ومطبخ',{levels:'2'},{rows:[{metric:'room_count',role:'bedroom',expected:'6'}]}],
 ['S5 table size',        'فيلا دورين فيها مجلس وصالة ومطبخ',{levels:'2'},{rows:[{metric:'stated_room_size_m',role:'majlis',expected:'6 × 5'}]}],
];
const out=[];
for(const [name,words,typed,boxes] of cases){
  const doubts=[];const stated=P.buildStatedProgram({brief:words,width:'',depth:'',levels:'',...typed},doubts);
  const t=T.typedLines(words,{...boxes,dwelling:true},{hidden:false,land:[]});doubts.push(...t.clashes);
  const sent=S.sentBrief(stated,words,words,t.lines);
  out.push({name,sent,requirements:stated.requirements,doubts,glued:sent.slice(words.length)});
}
writeFileSync('/home/user/wt/tmp/map_bodies.json',JSON.stringify(out));
for(const o of out)console.log(o.name,'|',JSON.stringify(o.glued),'|',o.requirements.map(r=>r.metric+'='+r.expected+' '+r.source_id).join('; '),'| doubts',o.doubts.length);
