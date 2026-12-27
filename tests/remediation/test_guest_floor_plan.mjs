import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync,rmSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {apartmentFromBrief,apartmentFromRevision,apartmentSample} from '../../public/app/core/local-apartment.mjs';
import {resolveStairGeometry,stairConnections} from '../../public/app/core/stairs.mjs';
import {guestPlanChoices,renderGuestFloorSVG} from '../../public/app/ui/guest-floor-plan.mjs';
import {withDefaultRoof} from '../../public/app/core/roof.mjs';
import {warehouseModel} from '../../public/app/core/viewer.js';
import {groundRooms,siteBandLayout} from '../../public/app/core/site-plan.mjs';
import {areaParts} from '../../public/app/core/room-shape.mjs';
import {clearRoomSize,thicknesses} from '../../public/app/core/room-dimensions.mjs';

const level={index:2,template:'same',name:'الدور الثاني'};
const model={levels:[level],meta:{north:'-Z',acs_apartment:{street_edge:'N'}}, floors:{same:{rooms:[
  {id:'a',unit_id:'east',name:'مجلس & ضيافة'},
  {id:'b',unit_id:'west',name:'<script><&"\''},
]}}};
const packet={level_index:2,spaces:[
  {id:'id-a@2',space_id:'id-a',name:'a',x:7,z:2,w:3,d:4,area_m2:12,boundary_basis:'rectangle_edges'},
  {id:'id-b@2',space_id:'id-b',name:'b',x:10,z:2,w:5,d:6,area_m2:30,boundary_basis:'rectangle_edges'},
  {id:'unsupported',x:50,z:50,w:50,d:50,boundary_basis:'unsupported_shape'},
],walls:[{id:'e1',x1:7,z1:2,x2:10,z2:2,thickness_m:.16}],openings:[
 {id:'a.glazing',type:'WINDOW',host_wall_id:'e1',x1:8,z1:2,x2:9,z2:2,width_m:1},
 {id:'a.exit',type:'DOOR',host_wall_id:'e1',x1:9,z1:2,x2:9.9,z2:2,width_m:.9},
 {id:'orphan',type:'WINDOW',host_wall_id:'absent',x1:30,z1:31,x2:32,z2:32,width_m:2},
]};
const before=JSON.stringify([packet,model]);
const svg=renderGuestFloorSVG(packet,model);
for(const token of ['data-width-m="8"','data-depth-m="6"','data-level-index="2"','data-room-key="id-a@2" data-unit="east"','data-unit="west"','data-opening-id="a.glazing"','data-opening-id="a.exit"','data-wall-id="e1"','الدور الثاني','الشقة الشرقية','شمال','مجلس &amp; ضيافة','&lt;script&gt;']) assert.ok(svg.includes(token),token);
for(const token of ['<script>','data-opening-id="orphan"','data-room-key="unsupported"','NaN'])assert.ok(!svg.includes(token),token);
const local=renderGuestFloorSVG(packet,{...model,meta:{}},{schedule:false,selected:'id-a@2'});
assert.ok(!local.includes('شمال'),'no invented north for unreferenced imports');
assert.ok(local.includes('fill="#d0ae6d"'));
assert.equal(JSON.stringify([packet,model]),before);
const turned = structuredClone(model);
turned.meta.acs_apartment.street_edge = 'W';
turned.meta.acs_apartment.unit_labels = {east:'الشقة الشمالية',west:'الشقة الجنوبية'};
const turnedSVG = renderGuestFloorSVG(packet,turned);
assert.ok(turnedSVG.includes('الشقة الشمالية') && turnedSVG.includes('الشقة الجنوبية'));
assert.ok(turnedSVG.includes('data-unit="east"') && turnedSVG.includes('data-unit="west"'), 'drawing labels must not rename stable unit identities');
assert.ok(turnedSVG.includes('شمال'), 'declared north remains visible when the entrance moves west');
assert.ok(!turnedSVG.includes('الشقة الشرقية') && !turnedSVG.includes('الشقة الغربية'));
turned.meta.acs_apartment.unit_labels.east = '<script>alert(1)</script>';
assert.ok(renderGuestFloorSVG(packet,turned).includes('&lt;script&gt;alert(1)&lt;/script&gt;'));
assert.ok(!renderGuestFloorSVG(packet,turned).includes('<script>'));
delete turned.meta.north;
assert.ok(!renderGuestFloorSVG(packet,turned).includes('>شمال<'), 'street direction alone does not establish plan north');
assert.throws(()=>renderGuestFloorSVG({...packet,spaces:[]},model), /فراغات/);
// The outer-face dimension must come from the physical wall faces, even if a
// caller changes the description or the site dimensions without moving walls.
const perimeterModel = {...model,meta:{acs_apartment:{wall_reference:'room_wall_centrelines',width_m:20,depth_m:25}}};
const perimeter = {level_index:2,spaces:[{...packet.spaces[0],x:2.09,z:4.09,w:9.82,d:11.82}],walls:[
  {id:'north',x1:2.09,z1:4.09,x2:11.91,z2:4.09,thickness_m:.18},
  {id:'south',x1:2.09,z1:15.91,x2:11.91,z2:15.91,thickness_m:.18},
  {id:'west',x1:2.09,z1:4.09,x2:2.09,z2:15.91,thickness_m:.18},
  {id:'east',x1:11.91,z1:4.09,x2:11.91,z2:15.91,thickness_m:.18},
],openings:[]};
const outside = renderGuestFloorSVG(perimeter,perimeterModel);
assert.ok(outside.includes('data-width-m="10" data-depth-m="12"'), 'exterior dimension endpoints must measure both wall faces');
assert.ok(outside.includes('data-grid-width-m="9.82" data-grid-depth-m="11.82"'));
assert.ok(outside.includes('data-dimension-basis="outer_wall_faces"'));
assert.ok(outside.includes('محاور الجدران'));
console.log('PASS guest physical floor instance, footprint, source names, apertures, unit labels, safe SVG and source preservation');

// Synthetic 26-space floor. The third and sixth spaces in screen order are
// the fourth and tenth source rooms, respectively, as in the mobile review.
// The projection sorts IDs independently. The PDF enumerates template.rooms.
{
  const order=[1,2,4,5,8,10,3,6,7,11,9,...Array.from({length:15},(_,i)=>i+12)];
  const rooms=Array.from({length:26},(_,i)=>{
    const pos=order.indexOf(i+1);
    return {id:'r'+(i+1),name:i===3?'غرفة الأولاد':'غرفة نوم',rect:[.1+pos%6*3.3,2+Math.floor(pos/6)*4.92,3.3,4.92]};
  });
  const floor={levels:[{index:0,template:'g'}],floors:{g:{rooms}},wall_t:.2,
    site:{w:20,d:30,features:[{kind:'garden',id:'yard',rect:[0,0,20,1.9]}]}};
  const spaces=rooms.map(({id,rect:[x,z,w,d]})=>({id:id+'@0',name:id,x,z,w,d,area_m2:w*d,boundary_basis:'rectangle_edges'})).reverse();
  const walls=[[.1,2,19.9,2],[.1,26.6,19.9,26.6],[.1,2,.1,26.6],[19.9,2,19.9,21.68]]
    .map(([x1,z1,x2,z2],i)=>({id:'wall'+i,x1,z1,x2,z2,thickness_m:.2}));
  const plan={level_index:0,spaces,walls,openings:[]},original=structuredClone([plan,floor]);
  const choices=guestPlanChoices(plan,floor).spaces;
  assert.deepEqual(choices.map(r=>r.planCode),order.map(i=>'S'+i));
  assert.equal(choices[2].choiceLabel,'S4. غرفة الأولاد');
  for(const schedule of [false,true]){
    const sheet=renderGuestFloorSVG(plan,floor,{schedule,selected:'r4@0'});
    assert.ok(sheet.includes('data-width-m="19.8" data-depth-m="24.6"'));
    assert.ok(sheet.includes('data-dimension-basis="wall_centrelines"'));
    assert.ok(sheet.includes('امتداد محاور الجدران 19.8 × 24.6 م'));
    assert.ok(!sheet.includes('بين الوجوه الخارجية'));
    for(const [i,r] of rooms.entries()){
      assert.ok(sheet.includes('data-room-key="'+r.id+'@0" data-unit="shared" data-room-code="S'+(i+1)+'"'));
      assert.equal(sheet.split('>S'+(i+1)+'</text>').length-1,schedule?2:1);
    }
  }
  assert.deepEqual([plan,floor],original);
  const incomplete={...plan,spaces:spaces.slice(1)};
  assert.ok(renderGuestFloorSVG(incomplete,floor).includes('data-room-code="S25"'),'missing rooms do not shift source codes');
  const unlinked={...plan,spaces:[{...spaces[0],name:'unknown'}]};
  assert.ok(!renderGuestFloorSVG(unlinked,floor).includes('data-room-code="S'),'no invented sheet code');
  assert.ok(!renderGuestFloorSVG({...plan,walls:walls.slice(1)},floor).includes('امتداد محاور الجدران'),'unconfirmed axes');
  console.log('PASS 26 drawing and schedule codes match source order, picker and explicit wall-axis extents.');
}

// Round 5 (owner's words): the visitor's warehouse plan said «القياس العام بين حدود شبكة
// الفراغات», which an owner cannot read. A plan without measured walls says in plain words
// what its overall size is: the drawn spaces' own length and width, edge to edge.
{
  const hall={levels:[{index:0,template:'g',name:'الأرضي'}],meta:{},floors:{g:{rooms:[
    {id:'hall',name:'صالة المستودع'},{id:'dock',name:'أرصفة الاستلام'},{id:'store',name:'تخزين البالتات'}]}}};
  const plan={level_index:0,walls:[],openings:[],spaces:[
    {id:'hall@0',name:'hall',x:0,z:0,w:60,d:40,area_m2:2400,boundary_basis:'rectangle_edges'},
    {id:'dock@0',name:'dock',x:0,z:30,w:20,d:10,area_m2:200,boundary_basis:'rectangle_edges'},
    {id:'store@0',name:'store',x:20,z:0,w:40,d:30,area_m2:1200,boundary_basis:'rectangle_edges'}]};
  const sheet=renderGuestFloorSVG(plan,hall);
  assert.ok(sheet.includes('data-dimension-basis="room_grid"'),'a plan without measured walls');
  assert.ok(sheet.includes('>القياس العام: طول المساحات المرسومة وعرضها من حافة إلى حافة<'),'the overall size, in plain words');
  assert.ok(!sheet.includes('شبكة'),'no «شبكة الفراغات» on the visitor\'s plan');
  const source=readFileSync(new URL('../../public/app/ui/guest-floor-plan.mjs',import.meta.url),'utf8');
  assert.ok(!source.includes('شبكة الفراغات'),'nor in a chosen zone\'s line under the plan');
  assert.ok(source.includes("' بحسب حدودها المرسومة'"),'a zone\'s size and area are «بحسب حدودها المرسومة»');
  console.log('PASS the plan without measured walls says what its overall size measures, in plain words');
}

// Review 03: a warehouse's loading docks are drawn on the visitor's plan, on the wall
// that carries them, as the signed-in plan draws them (a gap, dashed on both wall faces),
// placed as the 3D view places them; a dock with no wall under it is not drawn in the air.
{
  const model={levels:[{index:0,template:'g',name:'الأرضي'}],meta:{type:'warehouse'},floors:{g:{rooms:[
    {id:'hall',name:'صالة',rect:[0,0,40,20],docks:[
      {id:'in',edge:'N',offset:5,width:3.6,count:3,pitch:4.5},
      {id:'side',edge:'E',count:2},
      {id:'gone',edge:'S',count:1}]}]}}};
  const wall=(id,x1,z1,x2,z2)=>({id,x1,z1,x2,z2,thickness_m:.25});
  const plan={level_index:0,openings:[],
    walls:[wall('n',0,0,40,0),wall('e',40,0,40,20),wall('w',0,0,0,20)],
    spaces:[{id:'hall@0',name:'hall',x:0,z:0,w:40,d:20,area_m2:800,boundary_basis:'rectangle_edges'}]};
  const sheet=renderGuestFloorSVG(plan,model);
  const docks=[...sheet.matchAll(/<g data-opening-id="([^"]+)" data-opening-type="DOCK">(.*?)<\/g>/g)];
  assert.deepEqual(docks.map(m=>m[1]),['in_0','in_1','in_2','side_0','side_1'],'every dock leaf on a wall, none in the air');
  for(const [,id,body] of docks){
    assert.equal((body.match(/stroke-dasharray="6 3"/g)||[]).length,2,`${id}: dashed on both wall faces`);
    assert.ok(body.includes('باب رصيف تحميل'),`${id}: named`);
  }
  assert.ok(docks[0][2].includes('3.6 م') && docks[3][2].includes('3 م'),'the dock width, stated or by default');
  assert.ok(sheet.includes('والخطان المتقطعان على وجهي الجدار باب رصيف تحميل.'),'the legend names the dock lines');
  const plain=renderGuestFloorSVG(plan,{...model,floors:{g:{rooms:[{...model.floors.g.rooms[0],docks:undefined}]}}});
  assert.ok(plain.includes('>الخط المتقطع باب، والخط الأزرق نافذة.<') && !plain.includes('رصيف'),'no dock, the legend as before');
  console.log('PASS a warehouse\'s loading docks are drawn on their walls, as the signed-in plan and the 3D view show them');
}

// Check real downloadable sheets against independently authored physical instances.
const apartment = apartmentSample();
for(const floor of apartment.levels) {
  const sheet=readFileSync(new URL(`../../public/guest-plans/apartment-floor-${floor.index}.svg`,import.meta.url),'utf8');
  assert.ok(sheet.includes('data-width-m="20" data-depth-m="25"'));
  assert.equal(sheet.includes('data-plot-width-m="30" data-plot-depth-m="35"'),floor.index===0,
    'the static ground sheet distinguishes the demo plot from the building');
  assert.ok(sheet.includes('data-grid-width-m="19.82" data-grid-depth-m="24.82"'));
  assert.ok(sheet.includes('data-dimension-basis="outer_wall_faces"'));
  assert.ok(sheet.includes('المستطيل المحيط بالجدران 500 م²'));
  assert.ok(sheet.includes(`data-level-index="${floor.index}"`));
  const preview=readFileSync(new URL(`../../public/guest-plans/apartment-floor-${floor.index}-preview.svg`,import.meta.url),'utf8');
  const attrValues=(svg,key)=>[...svg.matchAll(new RegExp(` ${key}="([^"]*)"`,'g'))].map(match=>match[1]);
  for (const attr of ['data-room-key','data-wall-id','data-opening-id','data-stair-object','data-stair-part']) {
    assert.deepEqual(attrValues(preview,attr),attrValues(sheet,attr));
  }
  const viewBoxHeights=[preview,sheet].map(svg=>Number(attrValues(svg,'viewBox')[0].split(' ')[3]));
  assert.ok(viewBoxHeights[0]<viewBoxHeights[1]/2,'inline drawing must omit the extra height of the room schedule');
  assert.ok(!preview.includes('الشقة الشرقية') && sheet.includes('الشقة الشرقية'));
  const rooms=apartment.floors[floor.template].rooms;
  assert.equal((sheet.match(/data-room-key=/g)||[]).length,rooms.length);
  for (const unit of ['east','west']) {
    assert.equal((sheet.match(new RegExp(`data-unit="${unit}"`,'g'))||[]).length,rooms.filter(r=>r.unit_id===unit).length);
  }
  for(const stair of stairConnections(apartment)) {
    if(stair.source_level_index===floor.index){
      assert.ok(sheet.includes(`data-stair-object="${stair.object.id}"`));
      assert.equal((sheet.match(/data-stair-part=/g)||[]).length,resolveStairGeometry(stair.object).components.length);
    }
    if(stair.target_level_index===floor.index) assert.ok(sheet.includes(`data-stair-opening="${stair.object.id}"`));
  }
}
// Owner 2026-12-01: room sizes are clear, between the wall faces, and the sheet says so
// (it once listed clear sizes under a note that they were on the wall centrelines).
{
  const sheet=readFileSync(new URL('../../public/guest-plans/apartment-floor-0.svg',import.meta.url),'utf8');
  const preview=readFileSync(new URL('../../public/guest-plans/apartment-floor-0-preview.svg',import.meta.url),'utf8');
  assert.ok(sheet.includes('أبعاد الغرف ومساحاتها صافية بين أوجه الجدران، بعد خصم سماكاتها.'));
  assert.ok(!sheet.includes('قبل خصم سماكاتها'),'no centreline note over clear sizes');
  for(const svg of [sheet,preview]) assert.ok(svg.includes('مقاسات الغرف صافية بين أوجه الجدران'));
  // The family hall carries its clear size; the narrow rooms are marked for the key.
  const hall=apartment.floors[apartment.levels[0].template].rooms.find(r=>r.name==='صالة عائلية'&&r.unit_id==='west');
  const {clearRoomSize}=await import('../../public/app/core/room-dimensions.mjs');
  const [cw,cd]=clearRoomSize(hall,apartment.floors[apartment.levels[0].template].rooms,apartment);
  const metric=new Intl.NumberFormat('ar-SA-u-nu-latn',{maximumFractionDigits:2});
  assert.ok(preview.includes(`>${metric.format(cw)} × ${metric.format(cd)}<`),'clear size drawn in the room');
  assert.ok((preview.match(/data-name-hidden="true"/g)||[]).length>0,'rooms too small for their name are marked for the key');
}
console.log('PASS named apartment fallback, physical level/room/unit counts and source stair components');

// Run the JSON download and floor projection on the same live model reference,
// using the shipped compiler and export functions from the headless test bundle.
const root=fileURLToPath(new URL('../../',import.meta.url));
const work=mkdtempSync(join(tmpdir(),'acs-guest-export-'));
try {
  const bundleFile=join(work,'browser-bundle.js');
  execFileSync(process.execPath,['tests/phase3/lib/extract_browser_bundle.js'],{
    cwd:root,env:{...process.env,ACS_BUNDLE:bundleFile},stdio:'pipe'
  });
  const api=new Function(readFileSync(bundleFile,'utf8')+
    '\nreturn {projectEnvelope,compileArchitecture,visFloorPlan};')();
  const brief=readFileSync(new URL('../fixtures/briefs/riyadh-apartment-ar.txt',import.meta.url),'utf8');
  const selected=apartmentFromBrief(brief);
  function sheetFor(building){
    const arch=api.compileArchitecture(building,'bld_0',null,0);
    return renderGuestFloorSVG(api.visFloorPlan(arch,1,'TECHNICAL','bld_0'),building);
  }
  // The interactive demos alone acquire an illustrative plot. Verify real exported
  // geometry and SVG via the same compiler as the browser, including each physical
  // opening in the boundary. No site is added to a typed brief or an old model.
  assert.deepEqual(apartment.site,{w:20,d:25});
  assert.deepEqual(selected.site,{w:20,d:25});
  assert.deepEqual(warehouseModel(120,80,{clear:12}).site,{w:120,d:80});
  const demo=apartmentSample({withSite:true});
  const warehouse=warehouseModel(120,80,{clear:12,exampleSite:true});
  const inside=(g,a,b)=>g.a<=a+1e-6&&g.b>=b-1e-6;
  const near=(a,b)=>Math.abs(a-b)<1e-6;
  const layoutOf=building=>siteBandLayout(building.site,groundRooms(building));
  for(const [building,width,depth,gates,bays] of [[demo,20,25,3,6],[warehouse,112,56,19,3]]){
    const {site}=building, before=JSON.stringify(building);
    const layout=layoutOf(building);
    assert.equal(layout.wallHeight,2.4);
    assert.deepEqual(layout.skipped,[]);
    assert.equal(layout.gates.length,gates);
    assert.equal(layout.cars.length,bays);
    for(const edge of ['N','E','S','W']){
      const spans=[...layout.wall,...layout.gates].filter(x=>x.side===edge).sort((a,b)=>a.a-b.a);
      // The north and south runs own each 20 cm corner (acs_site_features).
      // Count the solid corners exactly once, as in the approved model.
      const [start,end]='NS'.includes(edge)?[0,site.w]:[.2,site.d-.2];
      assert.ok(near(spans[0].a,start)&&near(spans.at(-1).b,end),edge+' spans its measured length');
      spans.forEach((s,i)=>assert.ok(s.a<s.b&&(!i||near(spans[i-1].b,s.a)),'continuous wall except at gates'));
    }
    for(const f of site.features) {
      const [x,z,w,d]=f.rect;
      assert.ok(x>=0&&z>=0&&x+w<=site.w+1e-6&&z+d<=site.d+1e-6,f.id);
      if(f.kind==='gate'){
        const gate=layout.gates.find(g=>g.id===f.id);
        assert.ok(gate.side===f.edge&&near(gate.a,f.span[0])&&near(gate.b,f.span[1]),f.id);
      }
    }
    const exportCopy=JSON.parse(JSON.stringify(api.projectEnvelope(building)));
    assert.deepEqual(exportCopy.site,site,'project JSON retains each feature and gate');
    const plan=api.visFloorPlan(api.compileArchitecture(exportCopy,'bld_0',null,0),0,'TECHNICAL','bld_0');
    const sheet=renderGuestFloorSVG(plan,exportCopy);
    assert.ok(sheet.includes(`data-width-m="${width}" data-depth-m="${depth}"`));
    assert.ok(sheet.includes(`data-plot-width-m="${site.w}" data-plot-depth-m="${site.d}"`));
    for(const [kind,n] of [['boundary_wall',layout.wall.length],['gate',gates],['car',bays]])
      assert.equal(sheet.split('data-site-kind="'+kind+'"').length-1,n,kind);
    assert.equal(JSON.stringify(building),before,'drawing or exporting does not mutate a demo');
  }
  // Room-relative equipment and stair geometry are retained on all storeys.
  for(const [floor,source] of Object.entries(apartment.floors)){
    const recentered=structuredClone(demo.floors[floor]);
    for(const r of recentered.rooms) {
      r.rect[0]=+(r.rect[0]-5).toFixed(3);
      r.rect[1]=+(r.rect[1]-7.5).toFixed(3);
    }
    assert.deepEqual(recentered,source);
  }
  const changed=structuredClone(demo);
  changed.site.features[0].name='بوابتي';
  assert.throws(()=>apartmentFromRevision('ضع المدخل غرباً',changed),/تعديلات يدوية/);
  for(const direction of ['شمالاً','شرقاً','جنوباً','غرباً']){
    // The side it already has is answered in words (27 December): the drawing itself is what is measured there.
    const same=direction==='شمالاً';
    if(same) assert.throws(()=>apartmentFromRevision('ضع المدخل '+direction,demo),/لم يتغيّر شيء: المدخل من الشمال الآن/);
    const revised=same?demo:apartmentFromRevision('ضع المدخل '+direction,demo);
    const layout=layoutOf(revised), edge=revised.meta.acs_apartment.street_edge;
    const porch=revised.floors.level_0.rooms.find(r=>r.role==='porch');
    const i='NS'.includes(edge)?0:1;
    const centre=porch.rect[i]+porch.rect[i+2]/2;
    assert.deepEqual(revised.site.streets,[edge]);
    assert.ok(layout.gates.some(g=>g.id==='pedestrian'&&g.side===edge&&inside(g,centre-.95,centre+.95)));
    for(const car of layout.cars){
      const u=i?car.z:car.x;
      assert.ok(layout.gates.some(g=>g.id.startsWith('cars_')&&g.side===edge&&inside(g,u-1.1,u+1.1)));
    }
  }
  const courtyard=apartmentFromRevision('أضف فناء داخلي',demo);
  assert.deepEqual(courtyard.meta.acs_apartment.courtyard.rect_m,courtyard.floors.level_0.courtyards[0].clear_rect);
  // A straight approach only, not a turning-radius or road approval check.
  const ops=warehouse.floors.ops.rooms, shell=ops.find(r=>r.id==='envelope');
  assert.deepEqual(shell.rect,[4,12,112,56]);
  const truckPlot=layoutOf(warehouse);
  const gatesFor=(access,edge)=>truckPlot.gates.filter(g=>g.side===edge&&warehouse.site.features.some(f=>f.id===g.id&&f.access===access));
  for(const room of ops)for(const dock of room.docks||[])for(let n=0;n<dock.count;n++){
    const axis=room.rect[0]+dock.offset+n*dock.pitch;
    assert.ok(gatesFor('truck',dock.edge).some(g=>inside(g,axis-dock.width/2,axis+dock.width/2)),room.id);
    for(const f of warehouse.site.features.filter(f=>['garden','parking','planter','path'].includes(f.kind))){
      const [x,z,w,d]=f.rect;
      if(dock.edge==='N'?z<12:z+d>68)assert.ok(axis+1.3<=x||axis-1.3>=x+w,'clear 2.6 m path from gate to dock');
    }
  }
  for(const door of shell.doors){
    const side='EW'.includes(door.edge);
    const edge=side?(door.offset<28?'N':'S'):door.edge;
    const axis=side?(door.edge==='E'?118:2):shell.rect[0]+door.offset;
    assert.ok(gatesFor('pedestrian',edge).some(g=>g.id==='gate_'+door.id&&inside(g,axis-.6,axis+.6)),door.id);
    if(side)assert.ok(warehouse.site.features.some(f=>f.id==='link_'+door.id&&near(f.rect[1]+f.rect[3]/2,12+door.offset)));
  }
  console.log('PASS sample plots, safe revision, doors and docks aligned with 3D and exported plans');
  for(const authored of [false,true]){
    if(authored)selected.floors.level_1.rooms[0].space_id='authored-lobby';
    const serialized=JSON.stringify(selected);
    const initialSheet=sheetFor(selected);
    assert.equal(JSON.stringify(selected),serialized,'drawing a floor changed the selected model');
    const envelope=JSON.parse(JSON.stringify(api.projectEnvelope(selected)));
    assert.ok(JSON.stringify(selected)===serialized,'downloading JSON added export identifiers to the selected apartment');
    assert.ok(envelope.levels.every(l=>l.id));
    const room=envelope.floors.level_1.rooms[0];
    assert.equal(room.space_id,authored?'authored-lobby':'bld_0.level_1.'+room.id);
    assert.ok(envelope.relationships.length>0,'the exported model retains its relationship identifiers');
    assert.equal(sheetFor(envelope),initialSheet,'exported room, opening and stair identifiers differ from the live drawing');
    assert.equal(sheetFor(selected),initialSheet);
  }
  const initial=apartmentFromBrief('عمارة سكنية عرض المبنى ٢٤ متر وعمقه ٢٨ متر، أربعة أدوار شاملة الأرضي، شقتين في كل دور');
  const withCourt=apartmentFromRevision('خل وسط العمارة فناء مفتوح للسماء وحافظ على عدد الشقق',initial);
  const turnedCourt=apartmentFromRevision('خل المدخل شرقي',withCourt);
  for(const building of [withCourt,turnedCourt]){
    const serialized=JSON.stringify(building);
    for(const level of building.levels){
      const arch=api.compileArchitecture(building,'bld_0',null,0);
      const actual=api.visFloorPlan(arch,level.index,'TECHNICAL','bld_0');
      const drawing=renderGuestFloorSVG(actual,building);
      const court=building.floors[level.template].courtyards[0];
      const [,,cw,cd]=court.clear_rect;
      assert.ok(drawing.includes('data-courtyard-id="central_courtyard"'));
      assert.ok(drawing.includes(`data-courtyard-width-m="${cw}" data-courtyard-depth-m="${cd}"`));
      assert.ok(drawing.includes('مفتوح للسماء') && drawing.includes('بين وجوه الجدران'));
      assert.ok(drawing.includes('>شمال<'), 'orientation uses the fixed coordinate system after a facade change');
      const forged=structuredClone(building);
      const sourceFloor=forged.floors[level.template];
      sourceFloor.courtyards[0].rect=[...sourceFloor.rooms[0].rect];
      sourceFloor.courtyards[0].clear_rect=[...sourceFloor.rooms[0].rect];
      assert.ok(!renderGuestFloorSVG(actual,forged).includes('data-courtyard-id='), 'an occupied room cannot acquire a courtyard label from metadata');
    }
    assert.equal(JSON.stringify(building),serialized, 'every-floor courtyard drawing must preserve source geometry');
  }
  assert.ok(initial.levels.every(level=>!initial.floors[level.template].courtyards), 'a courtyard revision preserves the prior project');
  // The roof plan shows the courtyard opening too, labelled as open and guarded.
  const [roofed]=withDefaultRoof(withCourt), roofLevel=roofed.levels.find(level=>level.kind==='roof');
  const roofSheet=renderGuestFloorSVG(api.visFloorPlan(api.compileArchitecture(roofed,'bld_0',null,0),roofLevel.index,'TECHNICAL','bld_0'),roofed);
  const [,,rcw,rcd]=roofed.meta.acs_apartment.courtyard.rect_m;
  assert.ok(roofSheet.includes('data-courtyard-id="central_courtyard"')&&roofSheet.includes(`data-courtyard-width-m="${rcw}" data-courtyard-depth-m="${rcd}"`),'roof plan draws the opening');
  assert.ok(roofSheet.includes('فناء مفتوح'),'roof plan labels the opening «فناء مفتوح»');
  assert.ok(!renderGuestFloorSVG(api.visFloorPlan(api.compileArchitecture(withDefaultRoof(initial)[0],'bld_0',null,0),4,'TECHNICAL','bld_0'),withDefaultRoof(initial)[0]).includes('data-courtyard-id='),'no opening on a roof without a courtyard');
} finally { rmSync(work,{recursive:true,force:true}); }
console.log('PASS apartment JSON and every-floor courtyard plans preserve source, authored IDs, measured clear openings and actual orientation');

// Bays and chamfers (core/room-shape.mjs, PR2): the visitor's plan draws a room's own
// outline, cuts its wall across the bay's mouth where nothing lies beyond, draws the
// bay's wall on its centreline with an arc as an arc, shows the bay's window, measures
// the plan to the bay's outer face and gives the room's area with the bay in it.
{
  const kitchen={id:'k',name:'مطبخ',role:'kitchen',rect:[0,0,5,4],windows:[],doors:[],
    bays:[{id:'kb',edge:'N',kind:'semicircle',offset:2.5,width:2.4,depth:0.8,
      windows:[{id:'kbw',facet:0,offset:1.529,width:1.0,height:1.4,sill:0.9}]}]};
  const hall={id:'h',name:'صالة',role:'living',rect:[5,0,4,4],windows:[],doors:[]};
  const shaped={wall_t:0.2,levels:[{index:0,template:'g',name:'الأرضي'}],
    meta:{acs_apartment:{wall_reference:'room_wall_centrelines'}},floors:{g:{rooms:[kitchen,hall]}}};
  const wall=(id,x1,z1,x2,z2)=>({id,x1,z1,x2,z2,thickness_m:0.2});
  const plan={level_index:0,openings:[],spaces:[
    {id:'k@0',space_id:'k',name:'k',x:0,z:0,w:5,d:4,area_m2:20,boundary_basis:'rectangle_edges'},
    {id:'h@0',space_id:'h',name:'h',x:5,z:0,w:4,d:4,area_m2:16,boundary_basis:'rectangle_edges'}],
    walls:[wall('kn',0,0,5,0),wall('ks',0,4,5,4),wall('kw',0,0,0,4),wall('mid',5,0,5,4),
      wall('hn',5,0,9,0),wall('hs',5,4,9,4),wall('he',9,0,9,4)]};
  const before=JSON.stringify([plan,shaped]);
  const drawn=renderGuestFloorSVG(plan,shaped);
  assert.equal(JSON.stringify([plan,shaped]),before,'drawing a bay changes neither the packet nor the model');
  const room=drawn.match(/<g data-room-key="k@0"[^]*?<\/g>/)[0];
  assert.match(room,/<path d="M[^"]*A[^"]*Z"/,'the room is filled to its outline, the bay\'s arc included');
  assert.ok(!/<rect /.test(room),'not to its rectangle');
  assert.ok(/<g data-room-key="h@0"[^>]*><title>[^<]*<\/title><rect /.test(drawn),'a rectangle keeps its rect');
  const walls=[...drawn.matchAll(/<path d="([^"]*)"[^>]*data-feature-wall="k@0"/g)].map(m=>m[1]);
  assert.equal(walls.length,1,'the bay\'s wall');
  const scale=Number(drawn.match(/<g data-room-key="h@0"[^>]*><title>[^<]*<\/title><rect [^>]*width="([\d.]+)"/)[1])/4;
  const outline=Number(room.match(/A([\d.]+) /)[1]), radius=Number(walls[0].match(/A([\d.]+) /)[1]);
  assert.ok(Math.abs(outline/scale-1.3)<1e-3,'the outline\'s arc: 1.3 m, on the centreline');
  assert.ok(Math.abs(radius-outline)<1e-3,'the bay\'s wall is drawn on that centreline');
  assert.equal((drawn.match(/data-wall-id="kn"/g)||[]).length,2,'the north wall is cut across the bay\'s mouth');
  assert.equal((drawn.match(/data-wall-id="hn"/g)||[]).length,1,'a wall without a bay is whole');
  assert.ok(drawn.includes('data-opening-id="k@0:kb:windows:0" data-opening-type="WINDOW"'),'the bay\'s window');
  assert.ok(drawn.includes('data-width-m="9.2" data-depth-m="5"'),'measured to the bay\'s outer face: 4 + 0.8 + two half walls');
  const clear=clearRoomSize(kitchen,shaped.floors.g.rooms,shaped);
  const area=areaParts(kitchen,thicknesses(shaped,kitchen).exterior,clear[0]*clear[1]).total;
  assert.ok(area>clear[0]*clear[1]+1);
  assert.ok(drawn.includes(`${clear[0].toFixed(1)} × ${clear[1].toFixed(1)} م  ·  ${area.toFixed(2)} م²`),'the schedule gives the area with the bay');
  const flat=structuredClone(shaped);
  delete flat.floors.g.rooms[0].bays;
  const plain=renderGuestFloorSVG(plan,flat);
  assert.ok(!plain.includes('data-feature-wall') && !plain.includes(':kb:'),'without the bay, none of it');
  assert.equal((plain.match(/data-wall-id="kn"/g)||[]).length,1);
  assert.ok(plain.includes('data-width-m="9.2" data-depth-m="4.2"'));
}
console.log('PASS a bay on the visitor plan: outline, cut wall, arc on its centreline, window, overall size and area');

// Room numbers span physical storeys even when a template repeats. A missing
// or ambiguous reference cannot become a plausible-looking presentation.
{
  const {boardFloors,boardPlan,roomCamera}=await import('../../public/app/ui/presentation-board.mjs');
  const source={...model,meta:{acs_item_anchor:'centre'},levels:[level,{...level,index:3},{index:4,kind:'roof'}],
    floors:{same:{rooms:[
      {id:'a',name:'غرفة نوم',role:'bedroom',rect:[7,2,3,4],furniture:[{x:1.5,z:2,w:2,d:1,rot:90}]},
      {id:'b',name:'مدخل',role:'entrance',rect:[10,2,5,6]}
    ]}}};
  const original=structuredClone(source),floors=boardFloors(source);
  assert.deepEqual(floors.map(f=>f.rooms.map(r=>[r.number,r.en])),[
    [['01','Entrance'],['02','Bedroom']],[['03','Entrance'],['04','Bedroom']]]);
  const sheet=boardPlan(packet,source,floors[0].rooms);
  assert.doesNotMatch(sheet,/data-room-code=|>S[0-9]+<\/text>/,'the presentation board has an independent numbered legend');
  for(const word of ['>01<','>02<','data-opening-id="a.exit"','data-opening-id="a.glazing"','#d1bc9e'])assert.ok(sheet.includes(word));
  const room=floors[0].rooms[1];
  const a=roomCamera(room,'A'),b=roomCamera(room,'B');
  assert.notDeepEqual(a.pos,b.pos);
  for(const [x,z] of [a.pos,b.pos]){
    assert.ok(7<x&&x<10&&2<z&&z<6);
    assert.ok(x<=8||x>=9||z<=3||z>=5,'camera clears the rotated bed');
  }
  assert.deepEqual(source,original);
  assert.throws(()=>boardPlan({...packet,spaces:packet.spaces.slice(1)},source,floors[0].rooms),/مطابقة/);
  source.floors.same.rooms[1].rect[2]=NaN;
  assert.throws(()=>boardFloors(source),/أبعاد/);
  source.floors.same.rooms[1].rect[2]=5;
  source.floors.same.rooms[1].id='a';
  assert.throws(()=>boardFloors(source),/معرّفات/);
  console.log('PASS distinct storeys, stable bilingual pins, camera clearance, source preservation and missing geometry');
}
{
  const {boardFurnishings}=await import('../../public/app/ui/presentation-board.mjs');
  const sofa={name:'seat',kind:'sofa',x:1,z:2,w:.8,d:3,h:.9};
  const rows=[{id:'l',centred:true,rect:[3,4,5,6],furniture:[sofa]}];
  const target={name:'FURN|F0|l|seat0',visible:true,userData:{}};
  let made=0;
  const build=plan=>{
    made++;
    assert.equal(plan.rooms.length,1);
    const [item]=plan.rooms[0].items;
    assert.deepEqual([item.kind,item.x,item.z,item.d,item.w,item.rot],['sofa',1,2,.8,3,Math.PI/2]);
    return {stats:{items:1}};
  };
  assert.equal(boardFurnishings(level,rows,0,[target],build),null);
  assert.equal(boardFurnishings({index:0},rows,0,[{...target,userData:{acs_approved:{}}}],build),null);
  assert.equal(boardFurnishings({index:0},[{...rows[0],furniture:[]}],0,[target],build),null);
  assert.equal(made,0);
  assert.ok(boardFurnishings({index:0},rows,0,[target],build));
  assert.equal(made,1);assert.equal(target.visible,false);
  assert.equal(sofa.w,.8);
  console.log('PASS approved files, empty rooms and unmatched floors have no replacement furniture');
}
