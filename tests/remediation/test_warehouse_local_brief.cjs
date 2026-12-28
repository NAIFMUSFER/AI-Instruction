'use strict';
// Local (guest) warehouse generator: what a Saudi operator asked for must be
// what the plan contains — sides, dock counts, enterable rack aisles, real
// personnel/exit doors, a truck yard inside the plot, clear height, city and a
// sorting area. Runs the shipped viewer.js in a Node vm; no DOM, no provider.
//   node tests/remediation/test_warehouse_local_brief.cjs
const assert=require('node:assert/strict'),vm=require('node:vm');
const APP=require('../lib/app_source.js');
const ctx={structuredClone,TextEncoder};vm.createContext(ctx);
vm.runInContext(APP.nodeBundle(['core/stairs.mjs','core/context-details.mjs','core/viewer.js','core/standards.js','core/disciplines.js']),ctx);
const run=src=>vm.runInContext(src,ctx);
ctx.__args=null;
const gen=(text,w,d)=>{ctx.__args=[text,w,d];return JSON.parse(JSON.stringify(run('warehouseFromText(__args[0],__args[1],__args[2],{}).building')));};
const genError=(text,w,d,opt={})=>{ctx.__args=[text,w,d,opt];try{run('warehouseFromText(__args[0],__args[1],__args[2],__args[3])');}catch(e){return e;}return null;};
const genWith=(text,w,d,opt)=>{ctx.__args=[text,w,d,opt];return JSON.parse(JSON.stringify(run('warehouseFromText(__args[0],__args[1],__args[2],__args[3]).building')));};
// ACS_TEST_CONTINUE=1 reports every failing check (used to show the pre-fix state).
const keepGoing=process.env.ACS_TEST_CONTINUE==='1';
let checks=0,failed=0;
const ok=(name,cond,detail)=>{
  if(cond){checks++;console.log('PASS '+name);return;}
  if(!keepGoing) assert.ok(cond,name+(detail?' — '+detail:''));
  failed++;console.log('FAIL '+name+(detail?' — '+String(detail).slice(0,160):''));
};
const section=(name,fn)=>{try{fn();}catch(e){if(!keepGoing)throw e;failed++;console.log('FAIL '+name+' — '+String(e.message).slice(0,160));}};

const distribution=side=>`أبغى مستودع توزيع للمواد الغذائية الجافة في الرياض، الأرض 80×50 متر والارتفاع الصافي 11 متر. البضاعة كراتين على بالتات. الاستلام من الجهة ${side} فيه 4 أرصفة، بعده منطقة فحص الجودة، ثم تخزين بالتات على رفوف عالية، ومنطقة التقاط الطلبات، ومنطقة تغليف، ومنطقة تجهيز الشحن، و4 أرصفة صادر من الجهة الجنوبية، ومكتب إداري يطل على الصالة.`;
const spareParts=side=>`عندي مستودع قطع غيار سيارات في جدة، الأرض 50×35 متر والارتفاع الصافي 8 متر. نستلم البضاعة من الجهة ${side} برصيفين، ونفحص القطع ونسجلها، بعدين نخزنها على أرفف متوسطة للقطع المتوسطة وصناديق للقطع الصغيرة، وفيه منطقة التقاط وتغليف وشحن للعملاء والورش، ومكتب للمبيعات والمخزون.`;
const dammamAs=owner=>side=>`نبي مستودع مبرد للخضار في الدمام ${owner}٦٠×٤٠ م بارتفاع صافي ١٠ م، الاستلام من الجهة ${side} برصيفين، وتخزين بالتات على رفوف، ومنطقة فرز، وشحن من الجهة الشمالية بثلاث أرصفة، ومكتب صغير.`;
const dammam=dammamAs('على أرض '), dammamBuilding=dammamAs('والمبنى '), dammamUnclear=dammamAs('');
const reach='أبغى مستودع توزيع في الرياض، الأرض 80×50 متر والارتفاع الصافي 11 متر. نشتغل برافعات ريتش ترك وعرض الممر بين الرفوف 3 متر. الاستلام من الجهة الشمالية فيه 4 أرصفة، ثم تخزين بالتات، ومنطقة تجهيز الشحن، و4 أرصفة صادر من الجهة الجنوبية.';

const rooms=b=>b.floors[b.levels[0].template].rooms;
const envelope=b=>rooms(b).find(r=>r.id==='envelope');
function docks(b,role){
  return rooms(b).filter(r=>(r.docks||[]).length&&(role==='receiving'?r.id==='inbound_docks':r.id==='outbound_docks'))
    .flatMap(r=>r.docks.map(d=>({room:r,dock:d})));
}
const onEdge=(rect,edge,env)=>Math.abs({N:rect[1]-env[1],S:rect[1]+rect[3]-env[1]-env[3],W:rect[0]-env[0],E:rect[0]+rect[2]-env[0]-env[2]}[edge])<0.02;
// Mirror of the shipped compiler's rack rows (viewer.js buildRacks + pqRackBlock).
const RACK={pallet:[1.1,3.4],shelf:[0.6,1.4],bin:[0.45,1.1],flow:[1.2,1.6],cage:[1.0,1.2]};
function rackRows(room,R){
  const [rx,rz,rw,rd]=room.rect,[dep0,ais0]=RACK[R.kind]||RACK.pallet,depth=+R.depth||dep0,aisle=+R.aisle||ais0;
  const ox=Math.min(Math.max(+R.x||0,0),rw),oz=Math.min(Math.max(+R.z||0,0),rd);
  const w=Math.min(+R.w||rw-ox,rw-ox),d=Math.min(+R.d||rd-oz,rd-oz),dirX=R.dir!=='z';
  const across=dirX?d:w,pitch=depth+aisle,n=Math.max(1,Math.floor((across+aisle)/pitch)),rows=[];
  for(let r=0;r<n;r++){const off=r*pitch;if(off>across-0.05)break;
    rows.push(dirX?[rx+ox,rz+oz+off,w,depth]:[rx+ox+off,rz+oz,depth,d]);}
  return {rows,aisle,dirX};
}
// Free length beyond each end of every aisle between two rack rows, measured
// along the run until another rack row, a walled room or the building wall.
function aisleAccess(b){
  const env=envelope(b).rect, all=[];
  for(const r of rooms(b)) for(const R of r.racks||[]) all.push({room:r,R,...rackRows(r,R)});
  const blockers=all.flatMap(g=>g.rows).concat(rooms(b).filter(r=>r.id!=='envelope'&&r.walls&&r.walls!=='none').map(r=>r.rect));
  const out=[];
  for(const g of all){
    const sw=v=>g.dirX?v:[v[1],v[0],v[3],v[2]], E=sw(env);
    for(let i=0;i+1<g.rows.length;i++){
      const a=sw(g.rows[i]),c0=a[1]+a[3]+0.01,c1=sw(g.rows[i+1])[1]-0.01,s0=a[0],s1=a[0]+a[2];
      let lo=E[0],hi=E[0]+E[2];
      for(const k of blockers.map(sw)){ if(Math.min(c1,k[1]+k[3])-Math.max(c0,k[1])<=1e-6) continue;
        if(k[0]+k[2]<=s0+1e-6) lo=Math.max(lo,k[0]+k[2]); else if(k[0]>=s1-1e-6) hi=Math.min(hi,k[0]); }
      out.push({zone:g.room.id,kind:g.R.kind,aisle:g.aisle,ends:[s0-lo,hi-s1]});
    }
  }
  return out;
}
function bandPassage(b,zoneId){ // widest gap across a pallet band, perpendicular to the runs
  const env=envelope(b).rect,g=rooms(b).filter(r=>r.id===zoneId).flatMap(r=>(r.racks||[]).map(R=>rackRows(r,R)));
  if(!g.length) return null;const dirX=g[0].dirX,sw=v=>dirX?v:[v[1],v[0],v[3],v[2]],E=sw(env);
  const rows=g.flatMap(x=>x.rows).map(sw),c0=Math.min(...rows.map(r=>r[1])),c1=Math.max(...rows.map(r=>r[1]+r[3]));
  const blk=rows.concat(rooms(b).filter(r=>r.id!=='envelope'&&r.walls&&r.walls!=='none').map(r=>sw(r.rect)))
    .filter(k=>Math.min(c1,k[1]+k[3])-Math.max(c0,k[1])>1e-6).map(k=>[k[0],k[0]+k[2]]).sort((p,q)=>p[0]-q[0]);
  let cur=E[0],best=0;for(const [p,q] of blk){best=Math.max(best,p-cur);cur=Math.max(cur,q);}return Math.max(best,E[0]+E[2]-cur);
}
function doorPoint(env,d){const [x,z,w,h]=env;return {N:[x+d.offset,z],S:[x+d.offset,z+h],W:[x,z+d.offset],E:[x+w,z+d.offset]}[d.edge];}

// 1 — receiving and dispatch sides are honoured, and change the model.
section('1 — receiving and dispatch sides are honoured, and change the model.',()=>{
const sides={N:'الشمالية',E:'الشرقية',W:'الغربية'},bySide={};
for(const [edge,word] of Object.entries(sides)){
  const b=gen(distribution(word),80,50),env=envelope(b).rect;bySide[edge]=JSON.stringify(rooms(b));
  const rec=docks(b,'receiving'),shp=docks(b,'shipping');
  ok('distribution: receiving docks on the requested '+edge+' wall',rec.length&&rec.every(x=>x.dock.edge===edge&&onEdge(x.room.rect,edge,env)),JSON.stringify(rec.map(x=>x.dock.edge)));
  ok('distribution: dispatch docks stay on the requested south wall ('+edge+')',shp.length&&shp.every(x=>x.dock.edge==='S'&&onEdge(x.room.rect,'S',env)));
  ok('distribution: dock counts 4 + 4 as written ('+edge+')',rec.reduce((s,x)=>s+x.dock.count,0)===4&&shp.reduce((s,x)=>s+x.dock.count,0)===4);
  ok('distribution: coverage names the requested receiving side ('+edge+')',b.meta.requirements.some(q=>q.where==='inbound_docks'&&q.req.includes(word)));
}
ok('changing only the receiving side changes the plan',new Set(Object.values(bySide)).size===3);
for(const [edge,word] of [['W','الغربية'],['E','الشرقية']]){
  const b=gen(spareParts(word),50,35),env=envelope(b).rect,rec=docks(b,'receiving'),shp=docks(b,'shipping');
  ok('spare parts: receiving on '+edge+' with 2 docks («برصيفين»)',rec.length===1&&rec[0].dock.edge===edge&&rec[0].dock.count===2&&onEdge(rec[0].room.rect,edge,env));
  ok('spare parts: shipping has a dock on an external wall ('+edge+')',shp.length&&shp.every(x=>onEdge(x.room.rect,x.dock.edge,env)));
  ok('spare parts: an assumed shipping side/count is declared, not attributed to the client',
     b.meta.acs_warehouse.shipping.count_source==='assumption'&&b.meta.added.some(a=>/رصيف شحن واحد/.test(a)));
}
for(const [edge,word] of [['W','الغربية'],['E','الشرقية']]){
  const b=gen(dammam(word),60,40),env=envelope(b).rect,rec=docks(b,'receiving'),shp=docks(b,'shipping');
  ok('Dammam cold store: receiving 2 docks on '+edge,rec.length===1&&rec[0].dock.edge===edge&&rec[0].dock.count===2);
  ok('Dammam cold store: 3 dispatch docks on the north wall ('+edge+')',shp.length===1&&shp[0].dock.edge==='N'&&shp[0].dock.count===3&&onEdge(shp[0].room.rect,'N',env));
  ok('Dammam: coverage claims 2 receiving docks, not 6',b.meta.requirements.some(q=>q.where==='inbound_docks'&&/\(2\)/.test(q.req)));
}

});
// 2 — every rack aisle can be entered; aisle width follows the stated equipment.
section('2 — every rack aisle can be entered; aisle width follows the stated equipment.',()=>{
for(const [label,b] of [['distribution N',gen(distribution('الشمالية'),80,50)],['distribution E',gen(distribution('الشرقية'),80,50)],
                        ['spare parts W',gen(spareParts('الغربية'),50,35)],['Dammam W',gen(dammam('الغربية'),60,40)],
                        ['sample 120×80',JSON.parse(JSON.stringify(run('warehouseModel(120,80,{clear:12})')))]]){
  const acc=aisleAccess(b);
  ok(label+': rack aisles exist',acc.length>0);
  for(const a of acc) ok(label+': '+a.zone+' '+a.kind+' aisle opens at an end at least '+(a.kind==='pallet'?'its width':'1.2 m'),
     Math.max(...a.ends)>=(a.kind==='pallet'?a.aisle:1.2)-1e-6,JSON.stringify(a.ends));
  const pallet=rooms(b).find(r=>(r.racks||[]).some(R=>R.kind==='pallet'));
  if(pallet) ok(label+': a forklift can cross the pallet band (≥ 3.4 m passage)',bandPassage(b,pallet.id)>=3.4-1e-6,String(bandPassage(b,pallet.id)));
}
{
  const b=gen(reach,80,50),pal=rooms(b).flatMap(r=>r.racks||[]).filter(R=>R.kind==='pallet');
  ok('reach truck + «عرض الممر 3 متر»: pallet aisle is 3 m',pal.length&&pal.every(R=>R.aisle===3),JSON.stringify(pal.map(R=>R.aisle)));
  ok('reach truck: the dock count is not taken from «3 متر»',docks(b,'receiving')[0].dock.count===4);
  const d=gen(distribution('الشمالية'),80,50);
  ok('no equipment stated: default aisle is declared as an assumption',d.meta.acs_warehouse.rack_aisle_source==='assumption'&&d.meta.added.some(a=>/نوع الرافعة/.test(a)));
  const r2=gen(reach.replace(' وعرض الممر بين الرفوف 3 متر',''),80,50);
  ok('reach truck without a width: equipment default 2.9 m, declared',r2.meta.acs_warehouse.rack_aisle_m===2.9&&r2.meta.acs_warehouse.equipment==='reach');
}

});
// 3 — personnel doors and emergency exits are openings in the external wall.
section('3 — personnel doors and emergency exits are openings in the external wall.',()=>{
for(const [label,b] of [['distribution',gen(distribution('الشمالية'),80,50)],['spare parts',gen(spareParts('الغربية'),50,35)],
                        ['sample',JSON.parse(JSON.stringify(run('warehouseModel(120,80,{clear:12})')))]]){
  const env=envelope(b),doors=env.doors||[];
  ok(label+': at least two door openings in the external wall',doors.length>=2,String(doors.length));
  const dockCuts=rooms(b).flatMap(r=>(r.docks||[]).flatMap(D=>[...Array(D.count)].map((_,i)=>{
    const c=((D.edge==='N'||D.edge==='S')?r.rect[0]:r.rect[1])+D.offset+D.pitch*i;return {edge:D.edge,a:c-D.width/2,b:c+D.width/2};})));
  for(const d of doors){const p=doorPoint(env.rect,d),u=(d.edge==='N'||d.edge==='S')?p[0]:p[1];
    ok(label+': door '+d.id+' does not collide with a dock door',dockCuts.every(c=>c.edge!==d.edge||u+d.width/2<=c.a||u-d.width/2>=c.b));}
  const signs=(env.points||[]).filter(p=>p.type==='exit');
  ok(label+': every exit sign stands at a real door',signs.length===doors.length&&signs.every(s=>doors.some(d=>{
    const p=doorPoint(env.rect,d);return Math.hypot(env.rect[0]+s.x-p[0],env.rect[1]+s.z-p[1])<1;})));
}
{
  const b=gen(distribution('الشمالية'),80,50),env=envelope(b),office=rooms(b).find(r=>r.id==='inventory_office');
  const door=(env.doors||[]).find(d=>d.id==='personnel_entrance'),p=door&&doorPoint(env.rect,door);
  ok('the office has a staff entrance from outside',p&&p[0]>=office.rect[0]-0.02&&p[0]<=office.rect[0]+office.rect[2]+0.02&&p[1]>=office.rect[1]-0.02&&p[1]<=office.rect[1]+office.rect[3]+0.02);
  ok('the office has no wall of its own on that external edge',Array.isArray(office.walls)&&!office.walls.includes(door.edge));
}

});
// 4 — the building leaves a truck yard in front of every dock wall.
section('4 — the building leaves a truck yard in front of every dock wall.',()=>{
for(const [label,b] of [['distribution N',gen(distribution('الشمالية'),80,50)],['distribution E',gen(distribution('الشرقية'),80,50)],
                        ['spare parts',gen(spareParts('الغربية'),50,35)],['Dammam',gen(dammam('الغربية'),60,40)],
                        ['sample',JSON.parse(JSON.stringify(run('warehouseModel(120,80,{clear:12})')))]]){
  const env=envelope(b).rect,s=b.site,gap={N:env[1],S:s.d-env[1]-env[3],W:env[0],E:s.w-env[0]-env[2]};
  const dockEdges=new Set(rooms(b).flatMap(r=>(r.docks||[]).map(d=>d.edge)));
  ok(label+': building is smaller than the plot',env[2]*env[3]<s.w*s.d-1);
  for(const e of dockEdges) ok(label+': ≥ 12 m truck yard in front of the '+e+' docks',gap[e]>=12-1e-6,String(gap[e]));
}
{
  const e=genError('مستودع توزيع، الأرض 30×30 متر، الاستلام من الجهة الشمالية فيه 4 أرصفة، فحص الجودة، تخزين بالتات، التقاط، تغليف، و4 أرصفة صادر من الجهة الجنوبية، ومكتب.',30,30);
  ok('a plot too small for yards and program says so',e&&e.code==='LOCAL_WAREHOUSE_UNSUPPORTED'&&/الأرض|المبنى/.test(e.message),e&&e.message);
}

});
// 6 — clear height, city and a sorting area.
section('6 — clear height, city and a sorting area.',()=>{
{
  const d=gen(distribution('الشمالية'),80,50),s=gen(spareParts('الغربية'),50,35),m=gen(dammam('الغربية'),60,40);
  ok('«الارتفاع الصافي 11 متر» is the clear height',d.wall_h===11);
  ok('«بارتفاع صافي ١٠ م» is the clear height',m.wall_h===10);
  ok('spare parts clear height 8 m',s.wall_h===8);
  ok('the city is kept: الرياض / جدة / الدمام',d.meta.city==='الرياض'&&s.meta.city==='جدة'&&m.meta.city==='الدمام');
  ok('no invented city when none is written',!('city' in gen('مستودع فيه تخزين بالتات وتغليف',60,40).meta));
  ok('the clear height is not reported as rack levels',!d.meta.requirements.some(q=>/11\s*مستويات/.test(q.req)));
  ok('cold store: no «60 levels» and model levels match the report',!m.meta.requirements.some(q=>/60/.test(q.req))&&
     rooms(m).flatMap(r=>r.racks||[]).every(R=>R.levels<=10));
  ok('«منطقة فرز» is a sorting zone, not an automatic sorter',rooms(m).some(r=>r.id==='manual_sort')&&!rooms(m).some(r=>r.id==='auto_sorter'));
  const auto=gen('مستودع في الرياض فيه استلام وفرز آلي بسيور وتغليف وشحن',80,60);
  ok('«فرز آلي» still builds the automatic sorter',rooms(auto).some(r=>r.id==='auto_sorter'));
}
});
// R3.1 — receiving and shipping dock counts in one sentence, digits or words.
section('R3.1 — dock counts stated together',()=>{
  for(const [label,text] of [
    ['words, «للاستلام / للشحن»','مستودع توزيع في الرياض على أرض 80×50 م، فيه خمسة أرصفة للاستلام وثلاثة أرصفة للشحن، وتخزين بالتات وتغليف.'],
    ['shared noun «أرصفة استلام ٥ وشحن ٣»','مستودع توزيع على أرض ٨٠×٥٠ م، أرصفة استلام ٥ وشحن ٣، وتخزين بالتات.'],
    ['digits «5 أرصفة استلام و3 أرصفة شحن»','مستودع على أرض 80×50 م، 5 أرصفة استلام و3 أرصفة شحن، وتخزين بالتات.'],
    ['role first «الاستلام 5 أرصفة والشحن 3 أرصفة»','مستودع على أرض 80×50 م، الاستلام 5 أرصفة والشحن 3 أرصفة، وتخزين بالتات.'],
    ['words with sides','مستودع على أرض 80×50 م، خمسة أرصفة للاستلام من الجهة الشمالية وثلاثة أرصفة للشحن من الجهة الجنوبية، وتخزين بالتات.']]){
    const e=genError(text,80,50);
    ok(label+': accepted',!e,e&&e.message);
    if(e) continue;
    const b=gen(text,80,50),r=docks(b,'receiving'),sh=docks(b,'shipping');
    ok(label+': 5 receiving and 3 shipping docks',r.reduce((n,x)=>n+x.dock.count,0)===5&&sh.reduce((n,x)=>n+x.dock.count,0)===3,
       JSON.stringify([r.map(x=>x.dock.count),sh.map(x=>x.dock.count)]));
    ok(label+': both counts come from the brief',b.meta.acs_warehouse.receiving.count_source==='brief'&&b.meta.acs_warehouse.shipping.count_source==='brief');
  }
});
// R3.2 — plot or building: build a stated building, explain a plot-derived one, ask when unclear.
section('R3.2 — plot or building',()=>{
  const e=genError(dammamUnclear('الغربية'),60,40);
  ok('«مستودع … ٦٠×٤٠ م» without land/building asks which one',e&&e.question===true&&(e.missing||[]).includes('dimension_owner')&&/الأرض/.test(e.message)&&/المبنى/.test(e.message),e&&e.message);
  const b=gen(dammamBuilding('الغربية'),60,40),env=envelope(b).rect;
  ok('«المبنى ٦٠×٤٠» is built at exactly 60×40',Math.abs(env[2]-60)<1e-6&&Math.abs(env[3]-40)<1e-6,JSON.stringify(env));
  ok('the stated building keeps ≥ 12 m yards in front of its dock walls inside the drawn plot',env[0]>=12-1e-6&&env[1]>=12-1e-6);
  ok('the size line says the building was built as asked',/بأبعاده المطلوبة 60×40/.test(b.meta.acs_warehouse.size_note)&&b.meta.acs_warehouse.size_basis==='building');
  const p=gen(dammam('الغربية'),60,40),pe=envelope(p).rect,note=p.meta.acs_warehouse.size_note;
  ok('«على أرض ٦٠×٤٠» keeps the 60×40 plot and a smaller building',p.site.w===60&&p.site.d===40&&pe[2]<60&&pe[3]<40);
  ok('a plain Arabic line gives the smaller size and the reason',note.includes(pe[2]+'×'+pe[3])&&/أصغر من الأرض 60×40/.test(note)&&/ساحة شاحنات/.test(note),note);
  ok('that line leads the report, ahead of the assumptions',p.meta.added[0]===note);
  const both=gen('مستودع في الدمام على أرض ٩٠×٧٠ م والمبنى ٦٠×٤٠ م، الاستلام من الجهة الغربية برصيفين، وتخزين بالتات، وشحن من الجهة الشمالية بثلاث أرصفة.',90,70);
  const be=envelope(both).rect;
  ok('land and building both stated: 60×40 inside 90×70',both.site.w===90&&both.site.d===70&&be[2]===60&&be[3]===40&&be[0]>=12&&be[1]>=12);
  const tight=genError('مستودع على أرض ٦٥×٤٥ م والمبنى ٦٠×٤٠ م، الاستلام من الجهة الغربية برصيفين، وتخزين بالتات، وشحن من الجهة الشمالية بثلاث أرصفة.',65,45);
  ok('a building that leaves no yard in its land is refused with the reason',tight&&tight.code==='LOCAL_WAREHOUSE_UNSUPPORTED'&&/ساحة شاحنات/.test(tight.message),tight&&tight.message);
  const form=genWith(dammamUnclear('الغربية'),60,40,{form:{width:'60',depth:'40'}});
  ok('a building field equal to the unlabelled size settles it as the building',envelope(form).rect[2]===60&&form.meta.acs_warehouse.building_source==='form');
  const none=genError('مستودع فيه استلام وتخزين بالتات وشحن',60,40,{form:{}});
  ok('no size anywhere asks for it',none&&none.question===true&&(none.missing||[]).includes('building_or_plot_size'));
});
// R4 — receiving and shipping stated on the same wall, plain and colon forms.
section('R4 — receiving and shipping on one wall',()=>{
  const plain='مستودع توزيع في الرياض على أرض 80×45 م، الاستلام والشحن من الجهة الجنوبية، فيها خمسة أرصفة استلام وثلاثة أرصفة شحن، وتخزين بالتات وتغليف ومكتب.';
  const colon='مستودع توزيع في الرياض على أرض 80×45 م، الاستلام والشحن من الجهة الجنوبية: خمسة أرصفة استلام وثلاثة أرصفة شحن، وتخزين بالتات وتغليف ومكتب.';
  for(const [label,text] of [['plain',plain],['colon',colon]]){
    const e=genError(text,80,45);
    ok(label+': accepted',!e,e&&e.message);
    if(e) continue;
    const b=gen(text,80,45),env=envelope(b).rect,wh=b.meta.acs_warehouse,r=docks(b,'receiving'),sh=docks(b,'shipping');
    ok(label+': receiving and shipping docks both on the south wall',r.length&&sh.length&&r.concat(sh).every(x=>x.dock.edge==='S'&&onEdge(x.room.rect,'S',env)));
    ok(label+': 5 receiving and 3 shipping docks',r.reduce((n,x)=>n+x.dock.count,0)===5&&sh.reduce((n,x)=>n+x.dock.count,0)===3);
    ok(label+': stated sides are recorded as the brief, not assumptions',wh.receiving.side_source==='brief'&&wh.shipping.side_source==='brief'
       &&!b.meta.added.some(a=>/جهة الاستلام.*لم تُذكر|الشحن من الجهة.*لم تُذكر/.test(a)));
    ok(label+': one 12 m yard on the south keeps the building 33 m deep',Math.abs(env[3]-33)<1e-6&&env[1]===0&&b.site.d-env[1]-env[3]>=12-1e-6,JSON.stringify(env));
    ok(label+': the size line names the one dock wall and the reason',/أصغر من الأرض 80×45/.test(wh.size_note)&&/الجنوبية لتقف/.test(wh.size_note),wh.size_note);
  }
});
// R5 — one side shared by all docks: after the counts («كلها»، «جميعها») or before them.
section('R5 — a side shared by all docks',()=>{
  const plot='مستودع توزيع في الرياض على أرض 80×45 م، ';
  const tail='، وتخزين بالتات وتغليف ومكتب.';
  for(const [label,docksText] of [
    ['«كلها من الجهة الجنوبية»','خمسة أرصفة للاستلام وثلاثة أرصفة للشحن، كلها من الجهة الجنوبية'],
    ['«جميعها»','خمسة أرصفة للاستلام وثلاثة أرصفة للشحن، جميعها من الجهة الجنوبية'],
    ['«كلها جنوب»','خمسة أرصفة للاستلام وثلاثة أرصفة للشحن، كلها جنوب'],
    ['«الأرصفة كلها في الجنوب»','خمسة أرصفة للاستلام وثلاثة أرصفة للشحن، الأرصفة كلها في الجنوب'],
    ['side before the counts','من الجهة الجنوبية خمسة أرصفة للاستلام وثلاثة أرصفة للشحن']]){
    const text=plot+docksText+tail, e=genError(text,80,45);
    ok(label+': accepted',!e,e&&e.message);
    if(e) continue;
    const b=gen(text,80,45),env=envelope(b).rect,wh=b.meta.acs_warehouse,r=docks(b,'receiving'),sh=docks(b,'shipping');
    ok(label+': all docks on the south wall',r.length&&sh.length&&r.concat(sh).every(x=>x.dock.edge==='S'&&onEdge(x.room.rect,'S',env)));
    ok(label+': 5 receiving and 3 shipping docks',r.reduce((n,x)=>n+x.dock.count,0)===5&&sh.reduce((n,x)=>n+x.dock.count,0)===3);
    ok(label+': sides recorded from the brief',wh.receiving.side_source==='brief'&&wh.shipping.side_source==='brief'&&!b.meta.added.some(a=>/لم تُذكر/.test(a)&&/جهة|الجهة/.test(a)));
    ok(label+': one yard, building 33 m deep',Math.abs(env[3]-33)<1e-6,JSON.stringify(env));
  }
  const clash=genError(plot+'الاستلام من الجهة الشمالية فيه خمسة أرصفة وثلاثة أرصفة للشحن، كلها من الجهة الجنوبية'+tail,80,45);
  ok('a shared side that contradicts a stated side is refused with the reason',clash&&clash.code==='LOCAL_WAREHOUSE_UNSUPPORTED'&&/جهة/.test(clash.message),clash&&clash.message);
});
// Launch round 3, L3-4: «4 أبواب تحميل» was one dock «لأن العدد لم يُذكر», the workers'
// toilets were neither drawn nor listed, and «أرصفة الصادر» covered the whole hall.
section('L3-4 — loading doors, workers\' toilets and a dock band its own depth',()=>{
  const brief='مستودع في الدمام مساحته 60 في 40 متر وارتفاعه 10 متر، فيه 4 أبواب تحميل ومكتب صغير وحمامات للعمال';
  ctx.__args=[brief,60,40,{form:{plotWidth:60,plotDepth:40}}];
  const r=JSON.parse(JSON.stringify(run('warehouseFromText(__args[0],__args[1],__args[2],__args[3])')));
  const b=r.building, all=rooms(b), wh=b.meta.acs_warehouse, env=envelope(b).rect;
  const dockRooms=all.filter(x=>(x.docks||[]).length), dockCount=dockRooms.reduce((n,x)=>n+x.docks.reduce((m,d)=>m+d.count,0),0);
  ok('L3-4: four loading doors are four docks',dockCount===4,JSON.stringify(dockRooms.map(x=>x.docks)));
  ok('L3-4: the count is the brief\'s, not an assumption',(wh.shipping||wh.receiving).count_source==='brief'&&!b.meta.added.some(a=>/لأن العدد لم يُذكر/.test(a)),
    JSON.stringify(b.meta.added.filter(a=>/العدد/.test(a))));
  const wc=all.find(x=>x.id==='staff_toilets');
  ok('L3-4: the workers\' toilets are drawn as a walled room with a door',!!wc&&wc.name==='دورات المياه'&&(wc.doors||[]).length===1&&wc.walls&&wc.walls!=='none',JSON.stringify(wc));
  ok('L3-4: and listed with what was drawn',r.coverage.some(c=>c.where==='staff_toilets'));
  // Furnished as toilets (cubicles and basins), never as a staff room of lockers and tables.
  const STAGE=require('../../public/app/render/staging-plan.mjs');
  const wcRoom=STAGE.roomsOfModel(b).find(x=>x.roomId==='staff_toilets');
  const staged=wcRoom&&STAGE.stageRoom(wcRoom,{buildingType:b.meta.type});
  ok('L3-4: the toilets are staged as toilets, with no lockers',!!staged&&['public_toilet','bathroom','wc_room'].includes(staged.kind)&&
    staged.items.some(i=>i.kind==='cubicles')&&!staged.items.some(i=>/locker|table|desk/.test(i.kind)),
    staged&&(staged.kind+': '+[...new Set(staged.items.map(i=>i.kind))].join(',')));
  const area=x=>x.rect[2]*x.rect[3];
  ok('L3-4: no dock zone is the whole hall',dockRooms.every(x=>area(x)<0.4*env[2]*env[3]),JSON.stringify(dockRooms.map(x=>x.rect)));
  ok('L3-4: the rest of the hall is an open hall, said so',all.some(x=>x.id==='open_floor'&&x.name==='صالة مفتوحة')&&b.meta.added.some(a=>a.startsWith('صالة مفتوحة')));
  ok('L3-4: no receiving, so no side «opposite the receiving»',!b.meta.added.some(a=>/المقابلة للاستلام/.test(a)),JSON.stringify(b.meta.added.filter(a=>/الشحن من/.test(a))));
  ok('L3-20: the storey is the ground floor',b.levels[0].name==='الأرضي');
  const sample=JSON.parse(JSON.stringify(run('warehouseModel(120,80,{clear:12})')));
  ok('L3-20: the shipped sample\'s storey is the ground floor too',sample.levels[0].name==='الأرضي');
  // Doors alone are not docks; dual and singular loading doors are counted.
  for(const [text,count] of [['مستودع على أرض 60×40 م، بابين تحميل ومكتب',2],['مستودع على أرض 60×40 م، بوابة تفريغ واحدة ومكتب',1],
    ['مستودع على أرض 60×40 م، استلام من الشمال بثلاث بوابات تفريغ، وشحن من الجنوب بأربعة أبواب تحميل',7]]){
    const g=genWith(text,60,40,{form:{plotWidth:60,plotDepth:40}});
    const n=rooms(g).flatMap(x=>x.docks||[]).reduce((m,d)=>m+d.count,0);
    ok('L3-4: '+text+' → '+count+' docks',n===count,String(n));
  }
  const plain=genWith('مستودع على أرض 60×40 م، تخزين بالتات وباب للموظفين ومكتب',60,40,{form:{plotWidth:60,plotDepth:40}});
  ok('L3-4: a personnel door is not a dock',!rooms(plain).some(x=>(x.docks||[]).length));
});
// Review 08: the owner's own sentence — receiving and shipping sides in one clause, the
// dual «بابا شحن» and the size said as «عرض مبناه ١٦٠ م وعمقه ١٠٠ م» — is read as written.
section('Review 08 — receiving and shipping in one sentence, the size in words',()=>{
  const facts=text=>{ctx.__args=[text];return JSON.parse(JSON.stringify(run('warehouseBriefFacts(__args[0])')));};
  for(const [phrase,recv,ship] of [['فيه ٤ أبواب استلام شمالًا وبابا شحن جنوبًا',4,2],['فيه ٤ أبواب استلام شمالًا وبابين شحن جنوبًا',4,2],
    ['فيه ٤ أبواب استلام شمالًا وبابان للشحن جنوبًا',4,2],['٤ أرصفة استلام شمالًا ورصيفا شحن جنوبًا',4,2],
    ['٣ أرصفة استلام شمالًا ورصيفًا للشحن جنوبًا',3,1]]){
    const f=facts('مستودع المبنى 160×100 م، '+phrase);
    ok('08: '+phrase,JSON.stringify([f.receiving.side,f.receiving.count,f.shipping.side,f.shipping.count,f.generic])===JSON.stringify(['N',recv,'S',ship,null]),
      JSON.stringify([f.receiving,f.shipping,f.generic]));
  }
  const owner='مستودع عرض مبناه ١٦٠ م وعمقه ١٠٠ م (١٦٬٠٠٠ م²)، فيه ٤ أبواب استلام شمالًا وبابا شحن جنوبًا، فحص بعد الاستلام، ٦ صفوف راكات، ممر رئيسي عرضه ٤ م، منطقة تجهيز وشحن، وموقف لرافعتين';
  const b=genWith(owner,100,60,{form:{width:'',depth:'',plotWidth:'',plotDepth:''}}), wh=b.meta.acs_warehouse;
  ok('08: the size said in words is the building',wh.size_basis==='building'&&wh.building_source==='text'&&wh.building_rect[2]===160&&wh.building_rect[3]===100,JSON.stringify(wh.building_rect));
  ok('08: four receiving docks north, two shipping south',JSON.stringify([wh.receiving.side,wh.receiving.count,wh.shipping.side,wh.shipping.count])==='["N",4,"S",2]',
    JSON.stringify([wh.receiving,wh.shipping]));
  for(const [text,basis,size] of [['مستودع عرضه ١٦٠ م وعمقه ١٠٠ م، فيه ٤ أرصفة استلام شمالًا','building',[160,100]],
    ['مستودع على أرض عرضها ٢٠٠ م وعمقها ١٢٠ م، فيه ٤ أرصفة استلام شمالًا','plot',[200,120]]]){
    const w=genWith(text,100,60,{form:{width:'',depth:'',plotWidth:'',plotDepth:''}}).meta.acs_warehouse;
    ok('08: '+text,w.size_basis===basis&&(basis==='building'?w.building_rect.slice(2):[w.building_rect[2]+w.truck_yard_m.W+w.truck_yard_m.E,w.building_rect[3]+w.truck_yard_m.N+w.truck_yard_m.S]).join()===size.join(),
      JSON.stringify(w));
  }
});
// Review 02: «راكات», «رفوف», «رفوف تخزين» and «أرفف» are pallet racking (owner's decision)
// and «N صفوف» beside them is N rack rows, in the model, the 3D and the sheets; rows the
// building cannot hold are said, never drawn short.
section('Review 02 — rack rows asked for',()=>{
  const brief=rows=>'مستودع المبنى ١٦٠×١٠٠ م، فيه ٤ أبواب استلام شمالًا. وفيه ٢ باب شحن جنوبًا. فحص بعد الاستلام. '+rows+' ممر رئيسي عرضه ٤ م. منطقة تجهيز وشحن.';
  for(const [phrase,n] of [['٦ صفوف راكات.',6],['٨ صفوف راكات.',8],['تخزين بالتات في ٦ صفوف رفوف.',6],['ستة صفوف رفوف تخزين.',6],['الأرفف ٨ صفوف.',8]]){
    const b=genWith(brief(phrase),160,100,{form:{width:'',depth:'',plotWidth:'',plotDepth:''}});
    const store=rooms(b).find(x=>x.id==='pallet_storage');
    ok('02: «'+phrase+'» is pallet racking',!!store&&store.racks.every(R=>R.kind==='pallet'),JSON.stringify(rooms(b).map(x=>x.id)));
    if(!store) continue;
    ok('02: «'+phrase+'» is '+n+' rows in the model',store.racks.length>0&&store.racks.every(R=>R.rows===n),JSON.stringify(store.racks));
    // buildRacks (3D) and staging-plan (sheets) draw R.rows rows while they fit the block.
    ok('02: and the block holds all '+n+' rows, so 3D and the sheets draw them all',store.racks.every(R=>R.d+0.05>=n*1.1+(n-1)*R.aisle),
      JSON.stringify(store.racks.map(R=>[R.d,R.aisle])));
    ok('02: the record says the rows were asked',JSON.stringify(b.meta.acs_warehouse.rack_rows)===JSON.stringify({zone:'pallet_storage',count:n,source:'brief'})&&
      b.meta.requirements.some(c=>c.where==='pallet_storage'&&c.req.includes(n+' صفوف كما طلبت')),JSON.stringify(b.meta.requirements.filter(c=>c.where==='pallet_storage')));
  }
  // Racking of another kind keeps its own zone; words for medium shelving stay shelving.
  const parts=genWith('مستودع المبنى 60×40 م، فيه ٢ أرصفة استلام شمالًا، أرفف متوسطة للقطع.',60,40,{form:{width:'',depth:'',plotWidth:'',plotDepth:''}});
  ok('02: «أرفف متوسطة» stays medium shelving',rooms(parts).some(x=>x.id==='shelf_storage')&&!rooms(parts).some(x=>x.id==='pallet_storage'));
  // Not fitted: said, with the rows named; never fewer rows drawn.
  const small='مستودع المبنى 60×40 م، فيه ٢ أرصفة استلام شمالًا. وفيه ٢ رصيف شحن جنوبًا. ';
  const tooMany=genError(small+'٢٠ صفوف راكات.',60,40,{form:{width:'',depth:'',plotWidth:'',plotDepth:''}});
  ok('02: rows the building cannot hold are said',!!tooMany&&tooMany.code==='LOCAL_WAREHOUSE_UNSUPPORTED'&&/منها 20 صفوف رفوف طلبتها/.test(tooMany.message),tooMany&&tooMany.message);
  const twice=genError(small+'٦ صفوف راكات. والراكات ٨ صفوف.',60,40,{form:{width:'',depth:'',plotWidth:'',plotDepth:''}});
  ok('02: two different row counts are asked about',!!twice&&/ذكرت أعداداً مختلفة لصفوف الرفوف \(6 و8\)/.test(twice.message),twice&&twice.message);
});
// Review 06 (owner's decision): every forklift lane, dock lanes included, takes the brief's stated
// aisle as its clear width (3.4 m when none is stated); the handling zones are reached by one
// connected forklift route, measured on the produced plan; storage and the forklifts' parking
// are zones; «تجهيز» named with shipping is dispatch, only «تجهيز الوارد/الاستلام» is inbound.
section('Review 06 — one handling route, as wide as asked',()=>{
  const FORM={form:{width:'',depth:'',plotWidth:'',plotDepth:''}};
  const sample='مستودع المبنى ١٦٠×١٠٠ م، فيه ٤ أبواب استلام شمالًا. وفيه ٢ باب شحن جنوبًا. فحص بعد الاستلام. ٦ صفوف راكات. ممر رئيسي عرضه ٤ م. منطقة تجهيز وشحن. وموقف لرافعتين';
  const route=(rs,lane)=>{ctx.__args=[rs,lane];return JSON.parse(JSON.stringify(run('whHandlingRoute(__args[0],{lane_m:__args[1],wall_t:0.25})')));};
  const abs=(r,o)=>[r.rect[0]+(+o.x||0),r.rect[1]+(+o.z||0),+o.w,+o.d];
  const over=(a,b)=>Math.min(a[0]+a[2],b[0]+b[2])-Math.max(a[0],b[0])>0.02&&Math.min(a[1]+a[3],b[1]+b[3])-Math.max(a[1],b[1])>0.02;
  const shared=(a,b)=>{const ox=Math.min(a[0]+a[2],b[0]+b[2])-Math.max(a[0],b[0]),oz=Math.min(a[1]+a[3],b[1]+b[3])-Math.max(a[1],b[1]);
    return (Math.abs(a[0]+a[2]-b[0])<0.02||Math.abs(b[0]+b[2]-a[0])<0.02)?Math.max(0,oz):(Math.abs(a[1]+a[3]-b[1])<0.02||Math.abs(b[1]+b[3]-a[1])<0.02)?Math.max(0,ox):0;};
  const forklift=b=>rooms(b).flatMap(r=>(r.lanes||[]).filter(l=>l.kind==='forklift').map(l=>({room:r,lane:l,rect:abs(r,l)})));
  const b=genWith(sample,160,100,FORM), wh=b.meta.acs_warehouse, ids=rooms(b).map(r=>r.id), byId=id=>rooms(b).find(r=>r.id===id);
  // 1 — lane width follows the brief.
  ok('06: the stated 4 m aisle is the forklift lane',wh.forklift_lane_m===4&&wh.forklift_lane_source==='brief',JSON.stringify([wh.forklift_lane_m,wh.forklift_lane_source]));
  for(const id of ['inbound_docks','outbound_docks']){
    const l=(byId(id).lanes||[]).find(x=>x.kind==='forklift');
    ok('06: the dock lane of '+id+' is 4 m wide',!!l&&l.d===4,JSON.stringify(l));
  }
  const W=wh.handling_route;
  ok('06: every forklift lane is 4 m clear between finished faces',W.min_clear_m===4&&forklift(b).every(f=>(f.lane.dir==='x'?f.lane.d:f.lane.w)===4),JSON.stringify(W));
  const store=byId('pallet_storage'), env=envelope(b).rect;
  ok('06: a rack end lane against the hall wall starts at the wall\'s finished face',(store.lanes||[]).some(l=>l.kind==='forklift'&&Math.abs(store.rect[0]+l.x-env[0]-0.125)<1e-6),
    JSON.stringify(store.lanes));
  ok('06: the brief\'s aisle is a requirement row',b.meta.requirements.some(c=>c.req==='ممر الرافعات 4 م'&&/متصل/.test(c.how)));
  // 2 — one continuous route, with no zero contact.
  ok('06: the chain is inbound → inspection → storage → dispatch → outbound',
    JSON.stringify(W.stages)===JSON.stringify([['inbound_docks'],['qc_inspection'],['pallet_storage'],['dispatch'],['outbound_docks']]),JSON.stringify(W.stages));
  ok('06: the route is connected and every link is at least the lane wide',W.connected&&!W.breaks.length&&!W.unreached.length&&W.links.every(k=>k&&k.width_m>=4),JSON.stringify(W.links));
  ok('06: no warning of a broken or narrow route',!b.meta.added.some(a=>/مسار الرافعات/.test(a)));
  // 3 — storage and forklift parking are zones; parking sits beside the route, in no lane.
  ok('06: the storage zone is kept',ids.includes('pallet_storage'));
  const park=byId('forklift_parking');
  ok('06: «موقف لرافعتين» is a parking zone for two',!!park&&JSON.stringify(wh.forklift_parking)==='{"zone":"forklift_parking","count":2,"count_source":"brief"}'
    &&(park.lanes||[]).filter(l=>l.kind==='zone').length===2,JSON.stringify(wh.forklift_parking));
  if(park){
    ok('06: the parking zone is in no forklift lane',forklift(b).every(f=>!over(f.rect,park.rect)));
    ok('06: and beside the route: it shares an edge of the lane width with a route zone',
      W.stages.flat().some(id=>shared(park.rect,byId(id).rect)>=4),JSON.stringify(park.rect));
    ctx.__args=[sample];
    const objs=JSON.parse(JSON.stringify(run('objectsFromText(__args[0]).objects')));
    const scene=JSON.parse(JSON.stringify(b)); ctx.__args=[scene,objs];
    const placed=JSON.parse(JSON.stringify(run('(attachObjects(__args[0],__args[1]),__args[0])')));
    const fl=rooms(placed).flatMap(r=>(r.objects||[]).filter(o=>o.kind==='forklift').map(o=>({room:r.id,n:o.count||1})));
    ok('06: the two forklifts stand in their parking bays',fl.length===2&&fl.every(f=>f.room==='forklift_parking'),JSON.stringify(fl));
  }
  // 4 — «تجهيز» beside «شحن» is outbound preparation.
  ok('06: «منطقة تجهيز وشحن» is dispatch, no inbound staging',ids.includes('dispatch')&&!ids.includes('inbound_staging'),ids.join());
  ok('06: dock counts and sides unchanged',JSON.stringify([wh.receiving.side,wh.receiving.count,wh.shipping.side,wh.shipping.count])==='["N",4,"S",2]');
  const base='مستودع على أرض 100×70 م، الاستلام من الشمال بثلاثة أرصفة، ';
  const zonesOf=text=>rooms(gen(text,100,70)).map(r=>r.id);
  for(const [phrase,want,not] of [['تجهيز الوارد، تخزين بالتات، تجهيز الشحن، أرصفة صادر من الجنوب برصيفين.',['inbound_staging','dispatch'],[]],
    ['تجهيز الاستلام، تخزين بالتات، أرصفة صادر من الجنوب برصيفين.',['inbound_staging'],[]],
    ['تخزين بالتات، تجهيز الطلبات، أرصفة صادر من الجنوب برصيفين.',['dispatch'],['inbound_staging']],
    ['تخزين بالتات، تجهيز الشحنات، أرصفة صادر من الجنوب برصيفين.',['dispatch'],['inbound_staging']]]){
    const z=zonesOf(base+phrase);
    ok('06: «'+phrase.split('،').find(s=>/تجهيز/.test(s)).trim()+'» reads '+want.join('+'),want.every(x=>z.includes(x))&&not.every(x=>!z.includes(x)),z.join());
  }
  // «شحن الرافعات» charges forklifts: a parking zone, no shipping zone or docks of its own.
  const charge=gen(base+'تخزين بالتات، ومنطقة شحن الرافعات.',100,70), cz=rooms(charge).map(r=>r.id);
  ok('06: «شحن الرافعات» is forklift charging, not shipping',cz.includes('forklift_parking')&&!cz.includes('dispatch')&&!cz.includes('outbound_docks')
    &&charge.meta.acs_warehouse.shipping===null&&rooms(charge).find(r=>r.id==='forklift_parking').name==='مواقف الرافعات وشحنها',cz.join());
  ok('06: an unstated number of forklifts is a declared assumption',charge.meta.acs_warehouse.forklift_parking.count_source==='assumption'
    &&charge.meta.added.some(a=>/موقفان للرافعات لأن عددها لم يُذكر/.test(a)));
  const four=gen(base+'تخزين بالتات، أرصفة صادر من الجنوب برصيفين، ومواقف ٤ رافعات.',100,70).meta.acs_warehouse.forklift_parking;
  ok('06: «مواقف ٤ رافعات» parks four',!!four&&four.count===4&&four.count_source==='brief',JSON.stringify(four));
  const none=genWith(base+'تخزين بالتات، أرصفة صادر من الجنوب برصيفين، بدون مواقف للرافعات.',100,70,{});
  ok('06: parking refused is excluded, never drawn',!rooms(none).some(r=>r.id==='forklift_parking')&&none.meta.excluded.includes('مواقف الرافعات'));
  // A brief stating no aisle keeps 3.4 m lanes and no new rows.
  const plain=gen(distribution('الشمالية'),80,50), pw=plain.meta.acs_warehouse;
  ok('06: no stated aisle: lanes stay 3.4 m',pw.forklift_lane_m===3.4&&pw.forklift_lane_source==='assumption'&&docks(plain,'receiving').every(x=>(x.room.lanes||[]).filter(l=>l.kind==='forklift').every(l=>l.d===3.4))
    &&!plain.meta.requirements.some(c=>/^ممر الرافعات/.test(c.req))&&pw.forklift_parking===null);
  // Every layout is one connected route; where zones in a row do not touch, a cross lane links them.
  for(const [label,text,w,d] of [['distribution N',distribution('الشمالية'),80,50],['distribution W',distribution('الغربية'),80,50],
    ['spare parts W',spareParts('الغربية'),50,35],['dammam W',dammam('الغربية'),60,40],['dammam E',dammam('الشرقية'),60,40],['reach',reach,80,50],
    ['one wall','مستودع توزيع في الرياض على أرض 80×45 م، الاستلام والشحن من الجهة الجنوبية، فيها خمسة أرصفة استلام وثلاثة أرصفة شحن، وتخزين بالتات وتغليف ومكتب.',80,45]]){
    const g=gen(text,w,d), r=g.meta.acs_warehouse.handling_route;
    ok('06: '+label+': one connected route',r.connected&&!g.meta.added.some(a=>/مسار الرافعات/.test(a)),JSON.stringify(r.breaks.concat(r.unreached)));
  }
  ok('06: the reach truck\'s 3 m aisle is its dock lanes too',docks(gen(reach,80,50),'receiving').every(x=>x.room.lanes.filter(l=>l.kind==='forklift').every(l=>l.d===3)));
  // The check measures the plan it is given: a deliberately broken layout is reported.
  const cut=JSON.parse(JSON.stringify(rooms(b))); cut.find(r=>r.id==='qc_inspection').rect[3]-=7;
  const broken=route(cut,4);
  ok('06: a gap between inspection and storage is a break',!broken.connected&&JSON.stringify(broken.breaks)==='[{"from":["qc_inspection"],"to":["pallet_storage"]}]',JSON.stringify(broken.breaks));
  const dm=gen(dammam('الغربية'),60,40), dr=dm.meta.acs_warehouse.handling_route;
  const spine=JSON.parse(JSON.stringify(rooms(dm)));
  for(const r of spine) if(!(r.docks||[]).length&&!(r.racks||[]).length) r.lanes=(r.lanes||[]).filter(l=>l.kind!=='forklift');
  const noSpine=route(spine,3.4);
  ok('06: dammam W is linked through a cross lane, and without it the route breaks',dr.links.some(k=>k&&k.via==='lane')&&!noSpine.connected&&noSpine.breaks.length>0,
    JSON.stringify([dr.links,noSpine.breaks]));
  const narrowed=JSON.parse(JSON.stringify(rooms(b))), dl=narrowed.find(r=>r.id==='inbound_docks');
  dl.racks=[{kind:'pallet',x:40,z:dl.lanes.find(l=>l.kind==='forklift').z,w:6,d:1.1,dir:'x'}];
  ok('06: a rack standing in a lane narrows the route',route(narrowed,4).min_clear_m<4);
});
section('Visitor brief versus examples, fields and excluded activities',()=>{
  const five='مستودع 40 × 60 م مع 5 أرصفة تحميل';
  const first=genError(five,30,25,{form:{}});
  ok('five loading docks ask for the activity, never the eight-dock example',
     first?.question&&first.missing.includes('dock_role')&&first.answers.length===2);
  for(const [i,activity,other] of [[0,'receiving','shipping'],[1,'shipping','receiving']]){
    const clarified=five+'. '+first.answers[i]+'.';
    const owner=genError(clarified,30,25,{form:{}});
    ok(activity+' still asks who owns the size',owner?.question&&owner.missing.includes('dimension_owner'));
    const model=genWith(clarified+' '+owner.answers[1]+' م.',30,25,{form:{}}), wh=model.meta.acs_warehouse;
    ok(activity+' keeps five physical docks, no invented opposite side',
      wh[activity]?.count===5&&wh[activity].count_source==='brief'&&wh[other]===null&&
      rooms(model).flatMap(room=>room.docks||[]).reduce((n,door)=>n+door.count,0)===5);
    ok(activity+' keeps the exact building size and is not the sample',
      !wh.sample&&wh.building_rect.slice(2).join('x')==='40x60'&&wh.size_basis==='building');
  }
  const form={width:60,depth:40,plotWidth:100,plotDepth:80};
  const text='مستودع على أرض 90×70 م، المبنى 50×30 م، للتخزين على أرفف';
  const e=genError(text,30,25,{form});
  ok('both mismatched dimensions ask for a choice',e?.question&&e.conflicts.map(c=>c.key).join(',')==='width,plot');
  for(const [width,plot,bld,site] of [['text','form','50x30','100x80'],['form','text','60x40','90x70']]){
    const m=genWith(text,30,25,{form:{...form,prefer:{width,plot}}});
    ok('dimensions respect the choices '+width+' and '+plot,
       m.meta.acs_warehouse.building_rect.slice(2).join('x')===bld&&[m.site.w,m.site.d].join('x')===site);
  }
  for(const sentence of ['تغليف بالتات بدون شحن','تغليف بالتات، ما أبي شحن','تغليف بالتات، ما نبي شحن','أرفف بدون مكاتب، ولا شحن','تخزين بالتات خلف المكتب']){
    const model=gen('مستودع على أرض 80×50 م، '+sentence,80,50);
    ok('no inferred outbound dock for '+sentence,model.meta.acs_warehouse.shipping===null&&!rooms(model).some(r=>r.id==='outbound_docks'));
  }
  const conflict=genError('مستودع على أرض 80×50 م، استلام وشحن، بدون شحن',80,50);
  ok('opposite requests for shipping need clarification',conflict?.question&&conflict.missing.includes('dock_role'));
  const edited=genError('مستودع على أرض 80×50 م، تخزين بالتات ومكاتب، بدون مكاتب',80,50);
  ok('a later office exclusion cannot be overridden by the earlier description',edited?.question&&edited.missing.includes('zones'));
  const competing=genError('مستودع على أرض 80×50 م، 5 أرصفة تحميل، 7 أرصفة تحميل',80,50);
  ok('inconsistent dock totals need clarification',competing?.question&&competing.missing.includes('dock_role'));
  const corrected=gen('مستودع على أرض 80×50 م، ما نبي شحن لكن نبي مكتب وتخزين بالتات',80,50);
  ok('a new positive request survives the negative one',corrected.meta.acs_warehouse.shipping===null&&rooms(corrected).some(x=>x.role==='office'));
  const needs='مستودع على أرض 80×50 مع أرفف و';
  for(const phrase of ['5 أرصفة، 4 أرصفة استلام و4 أرصفة شحن','4 أرصفة استلام و3 أرصفة شحن، الإجمالي 9 أرصفة تحميل',
      '5 أرصفة تحميل منها 2 للاستلام','٥ أرصفة تحميل، منها اثنين للشحن','5 أرصفة تحميل، 2 للاستلام']){
    const question=genError(needs+phrase,80,50);
    ok('inconsistent totals or partial allocations require an explicit split: '+phrase,
      question?.question&&question.missing.includes('dock_role')&&/الاستلام.*الشحن/.test(question.message));
  }
  for(const [phrase,incoming,outgoing] of [['خمسة أرصفة للاستلام، وخمسة للشحن',5,5],['خمسة أرصفة للاستلام وثلاثة للشحن',5,3],
      ['٥ أرصفة تحميل منها ٢ للاستلام و٣ للشحن',2,3],['4 أرصفة استلام و3 أرصفة شحن، الإجمالي 7 أرصفة تحميل',4,3],
      ['5 أرصفة، 2 أرصفة استلام و3 أرصفة شحن',2,3],['5 أرصفة تحميل: 2 للاستلام و3 للشحن',2,3],
      ['التوزيع: 3 أرصفة استلام و2 أرصفة تحميل',3,2]]){
    const m=gen(needs+phrase,80,50), wh=m.meta.acs_warehouse;
    ok('the explicit split is preserved in the drawing: '+phrase,
      wh.receiving?.count_source==='brief'&&wh.shipping?.count_source==='brief'&&
      docks(m,'receiving').reduce((n,x)=>n+x.dock.count,0)===incoming&&docks(m,'shipping').reduce((n,x)=>n+x.dock.count,0)===outgoing);
  }
});
// The shipped sample keeps its site and stays a warehouse.
section('The shipped sample keeps its site and stays a warehouse.',()=>{
{
  const s=JSON.parse(JSON.stringify(run('warehouseModel(120,80,{clear:12})')));
  ok('sample keeps its 120×80 plot',s.site.w===120&&s.site.d===80&&s.meta.type==='warehouse');
}
});
if(failed){console.log('FAILED '+failed+' warehouse local brief checks');process.exitCode=1;}
else console.log('PASS warehouse local brief: '+checks+' checks');
// A size change belongs to this customer's design. An earlier land statement
// cannot be expanded as a side effect of a larger footprint request.
async function checkResize(){
  const {warehouseResize}=await import('../../public/app/core/written-change.mjs');
  const original='حط لي هنجر على أرض 50×70، المبنى 30×40، وفيه مكتب ومنطقة استلام وتخزين وشحن';
  const initial=genWith(original,50,70,{form:{}});
  const edit='كبّر المستودع إلى 60×80';
  const resize=(source,model,text)=>genWith(source,30,25,{form:{},resize:warehouseResize(text,model)});
  const has=(b,id)=>rooms(b).some(r=>r.id===id&&r.rect[2]>0&&r.rect[3]>0);
  assert.throws(()=>warehouseResize(edit,initial),e=>e.question&&e.missing[0]==='warehouse_resize_owner'&&
    e.answers.join('/')==='المقاس للأرض/المقاس للمبنى');
  assert.throws(()=>warehouseResize(edit,initial,false),e=>e.question&&e.missing[0]==='warehouse_program');
  assert.throws(()=>resize(original,initial,edit+'. المقاس للمبنى.'),e=>e.question&&e.missing[0]==='plot');
  const grown=resize(original,initial,edit+'. المقاس للأرض.');
  assert.deepEqual(grown.site,{w:60,d:80});
  assert.deepEqual(envelope(grown).rect,[15,20,30,40]);
  assert.deepEqual(initial.site,{w:50,d:70});
  const revised=resize(original,grown,'كبّر مبنى المستودع إلى ٣٥×٤٥');
  assert.deepEqual(revised.site,grown.site);
  assert.deepEqual(envelope(revised).rect.slice(2),[35,45]);
  const both=resize(original,initial,edit+'. المقاس للمبنى. الأرض 100×120');
  assert.deepEqual(both.site,{w:100,d:120});
  assert.deepEqual(envelope(both).rect.slice(2),[60,80]);
  for(const b of [initial,grown,revised,both]){
    assert.ok(!b.meta.acs_warehouse.sample);
    for(const id of ['general_storage','inventory_office','inbound_docks','outbound_docks'])assert.ok(has(b,id),id);
    assert.ok(!has(b,'pallet_storage')&&!JSON.stringify(b).includes(original));
  }
  assert.equal(warehouseResize('عدّل الأرصفة',grown),null);
  assert.equal(warehouseResize('كبّر المستودع إلى 60×80 وأضف خمسة أرصفة',grown),null);
  assert.equal(warehouseResize('مستودع جديد على أرض 60×80',grown),null);
  assert.equal(warehouseResize(edit,{meta:{acs_warehouse:{sample:true}}}),null);
  const source=distribution('الشمالية'), distributionPlan=genWith(source,80,50,{form:{}});
  const bigger=resize(source,distributionPlan,'كبّر المستودع إلى ٩٠×٦٠');
  assert.deepEqual(bigger.site,{w:90,d:60});
  for(const key of ['receiving','shipping','clear_height_m','rack_aisle_m','equipment'])
    assert.deepEqual(bigger.meta.acs_warehouse[key],distributionPlan.meta.acs_warehouse[key],key);
  for(const side of ['receiving','shipping'])
    assert.equal(docks(bigger,side).reduce((n,d)=>n+d.dock.count,0),distributionPlan.meta.acs_warehouse[side].count);
  assert.ok(has(bigger,'pallet_storage')&&!has(bigger,'general_storage'));
  const cold=dammamBuilding('الغربية'), room=genWith(cold,60,40,{form:{}});
  const coldEdit=resize(cold,room,'كبّر المستودع إلى 70×50');
  assert.deepEqual(envelope(coldEdit).rect.slice(2),[70,50]);
  assert.ok(has(coldEdit,'cold_storage')&&!has(coldEdit,'general_storage'));
  assert.ok(!has(gen('مستودع على أرض 60×80 م للاستلام والشحن بدون تخزين',60,80),'general_storage'));
  console.log('PASS warehouse resize scope, customer dimensions, storage, actual docks, missing source and new programs');
}
checkResize().catch(e=>{console.error(e);process.exitCode=1;});
