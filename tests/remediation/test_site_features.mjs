import assert from 'node:assert/strict';

// Owner 2026-11-29: «أضف مسبح» added a pool to the site (site.garden) and the
// ground-floor plan drew only rooms, so the edit looked lost. siteFeatures (core/site-reading.mjs)
// reads both shapes the designer writes: site.garden/paths/gates and site.features.
import * as context from '../../public/app/core/site-reading.mjs';
import {drawSiteFeatures} from '../../public/app/ui/site-drawing.mjs';
const kinds = list => list.map(f => [f.kind, f.name]);

// The owner's V2 (garden, paths, gates), as saved by the edit.
const owner = {w: 20, d: 25,
  gates: [{x: 9, id: 'gate_guest', edge: 'N', name: 'بوابة الضيوف', width: 1.2}, {x: 15, id: 'gate_car', edge: 'N', name: 'بوابة السيارات', width: 5.4}],
  paths: [{id: 'path_guest', rect: [8.3, 0, 1.4, 6]}],
  garden: [{id: 'garden_lawn', name: 'الحديقة الخلفية', rect: [0.2, 18.2, 9.2, 6.6]},
           {id: 'play_area', name: 'منطقة لعب الأطفال', rect: [15.4, 18.6, 4.2, 6]},
           {id: 'pool_1', kind: 'pool', name: 'مسبح', rect: [9.6, 21.4, 5, 3], depth_m: 1.4}]};
assert.deepEqual(JSON.parse(JSON.stringify(kinds(context.siteFeatures(owner)))), [
  ['green', 'الحديقة الخلفية'], ['green', 'منطقة لعب الأطفال'], ['pool', 'مسبح'], ['paving', ''],
  ['gate', 'بوابة الضيوف'], ['gate', 'بوابة السيارات']]);
console.log('PASS: the pool, gardens, path and gates of the owner\'s edited villa are read');

// The pilot villa's site.features: the pool deck is a deck, not a second pool.
const pilot = {w: 20, d: 30, features: [
  {id: 'pool', name: 'مسبح', role: 'pool', rect: [6, 23, 8, 4], depth: 1.5},
  {id: 'pool_deck', name: 'سطح المسبح', role: 'deck', rect: [4.5, 22, 11, 6]},
  {id: 'parking', name: 'موقف سيارتين (مظلة)', role: 'parking', rect: [12.6, 0.4, 5.2, 5.3]},
  {id: 'gate_main', name: 'بوابة رئيسية', role: 'gate', edge: 'N', x: 10.2, width: 1.2}]};
assert.deepEqual(JSON.parse(JSON.stringify(context.siteFeatures(pilot).map(f => f.kind))), ['pool', 'deck', 'paving', 'gate']);
console.log('PASS: site.features are read too, and «سطح المسبح» is the deck');

// One pool, even when nearby features refer to it. Unrendered structures
// stay in the source and never acquire a lawn or a ladder.
{
  const {siteKind,siteBandLayout} = await import('../../public/app/core/site-plan.mjs');
  const {stageSite} = await import('../../public/app/render/staging-plan.mjs');
  const site={w:20,d:25,boundary_wall:false,features:[
    {kind:'pool',id:'pool',name:'مسبح قرب التراس',rect:[1,18,8,4]},
    {kind:'deck',id:'deck',name:'أرضية الجلسة الخارجية',rect:[10,18,5,5]},
    {kind:'canopy',id:'shade',name:'مظلة الجلسة الخشبية',rect:[10,18,5,5]},
    {kind:'seating',id:'seat1',name:'جلسة خارجية مطلة على المسبح',rect:[10.5,19,4,3]},
    {kind:'path',id:'walkN',name:'ممشى المسبح',rect:[2,22,7,1]},
    {role:'path',id:'walkL',name:'ربط التراس بالجلسة',rect:[9,22,1,1]},
    {kind:'garden',id:'garden',name:'حديقة المسبح',rect:[1,23,9,1]},
    {kind:'dropoff',id:'drop',name:'جيب إنزال',rect:[1,1,2,5]},
    {kind:'playground',id:'yard',name:'فناء لعب مكشوف',rect:[4,1,4,4]},
    {kind:'canopy',id:'shade5',name:'مظلة نوافذ دورات المياه',rect:[9,1,4.6,.8]},
    {kind:'screen',id:'wall',name:'حاجب رؤية المسبح',rect:[0,21,.1,4]},
    {type:'path',id:'wg',name:'ممشى البوابة',rect:[14,0,1,4],edge:'N'}
  ]};
  const original=JSON.stringify(site);
  assert.deepEqual(Array.from(context.siteFeatures(site),f=>f.kind),['pool','deck','paving','paving','green','paving','paving','paving']);
  assert.deepEqual(site.features.map(f=>siteKind(f)),['pool','deck',null,null,'paving','paving','garden','paving','paving',null,null,'paving']);
  const layout=siteBandLayout(site);
  assert.deepEqual(layout.drawn,{paving:5,garden:1,deck:1,pool:1});
  assert.deepEqual(layout.skipped,['shade','seat1','shade5','wall']);
  assert.deepEqual(layout.pools.map(p=>p.rect),[[1,18,8,4]]);
  assert.deepEqual(stageSite(site.features).filter(f=>f.kind==='pool_ladder').length,1);
  assert.deepEqual(stageSite(site.features.slice(1)).filter(f=>f.kind==='pool_ladder'),[]);
  assert.equal(JSON.stringify(site),original);
  const warehouse={w:34,d:45,features:[
    {id:'truck_court',kind:'truck_lane',name:'ساحة مناورة الشاحنات',rect:[2,24,30,21]},
    {id:'walk_barrier',kind:'barrier',name:'حاجز فاصل',rect:[1.8,24,.2,21]},
    {id:'cars',role:'vehicle_lane',name:'طريق المواقف',rect:[0,24,1.8,21]},
    {id:'lane',type:'traffic_lane',name:'طريق المسبح',rect:[32,24,2,21]}
  ]};
  assert.deepEqual(Array.from(context.siteFeatures(warehouse),f=>f.kind),['paving','paving','paving']);
  assert.deepEqual(warehouse.features.map(f=>siteKind(f)),['paving',null,'paving','paving']);
  const docks={w:34,d:45,features:[
    {id:'dk1',kind:'dock',rect:[1,24,4,3]},
    {id:'dk2',type:'loading_dock',name:'رصيف بجوار المواقف',rect:[8,24,4,3]},
    {id:'dk3',role:'رصيف التحميل',rect:[15,24,4,3]}
  ]};
  assert.deepEqual(Array.from(context.siteFeatures(docks),f=>f.kind),Array(3).fill('paving'));
  assert.deepEqual(docks.features.map(siteKind),Array(3).fill('paving'));
  assert.deepEqual(siteBandLayout(docks).drawn,{paving:3});
  assert.deepEqual(stageSite(docks.features),[]);
  assert.equal(siteKind({kind:'garden',name:'Garden near loading dock'}),'garden');
  const court=siteBandLayout(warehouse);
  assert.deepEqual(court.drawn,{paving:3});
  assert.deepEqual(court.surfaces[0].rect,[2,24,30,21]);
  assert.deepEqual(court.skipped,['walk_barrier']);
  assert.deepEqual(stageSite(warehouse.features),[]);
  const markers={w:20,d:25,boundary_wall:true,boundary_wall_h:2.4,features:[
    {edge:'W',x:4,width:2}, {kind:'canopy',edge:'N',x:5,width:2},
    {kind:'path',name:'ممشى البوابة',edge:'E',x:6,width:2}
  ]};
  assert.deepEqual(Array.from(context.siteFeatures(markers),g=>g.edge),['W']);
  assert.deepEqual(siteBandLayout(markers).gates.map(g=>g.side),['W']);
}

// Explicit objects keep their outlines. A nearby surface in a caption or id
// cannot create a second pool, hole in a wall, garden bed, or car stall.
{
  const {siteBandLayout,siteKind} = await import('../../public/app/core/site-plan.mjs');
  const {stageSite} = await import('../../public/app/render/staging-plan.mjs');
  const objects=['door','wall','fence','bench','pool_chair','sofa','table','garden_light','sink','counter','باب المسبح','سياج','طاولة'];
  const features=objects.map((type,i)=>({type,id:'pool_'+i,name:'بجوار الحديقة والمواقف',rect:[i+1,1,.6,.7]}));
  const site={w:30,d:22,features};
  const before=structuredClone(site);
  const layout=siteBandLayout(site);
  assert.deepEqual(layout.drawn,{area:objects.length});
  assert.deepEqual(layout.surfaces.map(s=>s.rect),features.map(f=>f.rect));
  assert.ok(context.siteFeatures(site).every(f=>f.kind==='area'&&f.named));
  assert.deepEqual(context.siteParking(site),[]);
  assert.deepEqual(stageSite(features),[]);
  assert.equal(siteKind({role:'dining',name:'غرفة طعام'}),null,'a room stays a room');
  assert.equal(context.siteFeatureKind({kind:'door_landing',name:'بسطة المدخل'}),'paving');
  assert.equal(context.siteFeatureKind({kind:'سياج نباتي'}),'green');
  assert.equal(context.siteFeatureKind({kind:'path',role:'light',name:'ممشى المسبح'}),'paving');
  assert.equal(context.siteFeatureKind({kind:'zone',name:'مسبح'}),'pool');
  assert.deepEqual(site,before);
}

{
  const {siteBandLayout} = await import('../../public/app/core/site-plan.mjs');
  const link={kind:'paving',name:'ربط المشاة بجوار المواقف',rect:[1,1,6,1.5]};
  const lot={kind:'parking',name:'مواقف بجانب عبور المشاة',rect:[1,4,5,5.5],bays:2};
  const site={w:20,d:15,features:[link,lot]};
  assert.deepEqual(context.siteParking(site).map(p=>p.rect),[lot.rect]);
  assert.deepEqual(siteBandLayout(site).drawn,{paving:1,parking:1});
  assert.deepEqual(siteBandLayout(site).surfaces.map(f=>f.stalls||0),[0,2]);
  assert.equal(context.carSurface({kind:'paving',id:'parking_footpath',rect:link.rect}),null);
  for(const name of ['طريق السيارات إلى المواقف','مسار الوصول للمواقف','ساحة مناورة المواقف',
    'الرابط المظلل بين المواقف والبهو','رابط بين البهو والمواقف','وصلة بين الساحة والموقفين',
    'Link from parking to reception','Connector between reception and parking',
    'Parking walkway','Parking access path','driveway to parking','Access to garage',
    'Parking pedestrian walkway','walk to parking','Route to garage']){
    const route={kind:'paving',name,rect:[8,1,3,6]};
    const mixed={...site,features:[route,lot]};
    assert.deepEqual(context.siteParking(mixed).map(p=>p.rect),[lot.rect],name);
    assert.deepEqual(siteBandLayout(mixed).drawn,{paving:1,parking:1},name);
  }
  for(const name of ['طريق ومواقف','رابط ومواقف','مواقف جانب الطريق','Parking lot near footpath',
    'Access and parking','Connector and parking'])
    assert.ok(context.carSurface({...link,name}),name);
  for(const fields of [{bays:1},{stall_rects:[link.rect]},{kind:'parking'},{role:'parking'}])
    for(const name of ['مسار الوصول للمواقف','رابط بين البهو والمواقف'])
      assert.ok(context.carSurface({...link,name,...fields}));
  const screen={role:'garden',name:'ساتر المواقف',rect:[3,2,6,.6]};
  for(const name of ['ساتر المواقف','حاجز نباتي للمواقف','Parking lot screen'])
    assert.equal(context.carSurface({...screen,name}),null,name);
  for(const extra of [{bays:1},{use:'parking'},{name:'حديقة ومواقف'}])
    assert.ok(context.carSurface({...screen,...extra}));
  for(const keep of [{...link,kind:'parking'},{...link,role:'parking'},{...link,bays:2},
    {...link,name:'مواقف بجوار ممر المشاة'},{...link,name:'عبور المشاة ومواقف'},{...link,name:'Parking lot near pedestrian entry'}]){
    assert.ok(context.carSurface(keep),'preserve declared parking and combined uses');
  }
}

// Audit 2026-12-25: the 3D and the visitor's plan had a table of their own beside this reading: an
// electrical room was a lawn on the plan and missing from the 3D, stalls stopped at 12, and a walk
// to the parking was a car park.
{
  const {siteKind,siteBandLayout} = await import('../../public/app/core/site-plan.mjs');
  const at=(rect,words)=>({rect,...words});
  assert.equal(siteKind(at([1,1,3,3],{kind:'electrical_room',name:'غرفة كهرباء'})),null);
  // Planting and paving by their other words, and the signs as one word (review 25 Dec 2026).
  for(const [word,want] of Object.entries({'مسطح أخضر':'garden','أشجار':'garden','نخيل':'garden','شجيرات':'garden','نجيلة':'garden','زراعة':'garden',
    'سياج نباتي':'garden',plants:'garden',shrubs:'garden',hedge:'garden',palms:'garden',softscape:'garden','رصيف':'paving','بلاط':'paving',
    'مدخل السيارات':'paving',court:'paving',truck_court:'paving',greenhouse:null,plant_room:null,sign:null,'لوحة رصيف 1':null}))
    for(const item of [{kind:word},{name:word}])assert.equal(siteKind(at([1,1,6,6],item)),want,word);
  const signs=['R01','R02','S01'].map((name,i)=>at([1+i*3,1,1,.2],{kind:'sign',name}));
  assert.deepEqual(siteBandLayout({w:40,d:40,features:[...signs,at([1,9,3,3],{kind:'tank',name:'خزان'})]}).undrawn,['لوحات الموقع','خزان']);
  // One table: what the 3D draws an item as is a finer word of what the plan and the files draw it as.
  const fine={pool:['pool'],deck:['deck'],green:['garden','planter','yard'],paving:['paving','parking','porch'],ramp:[null],steps:[null]};
  for(const word of ['pool','مسبح','deck','تراس','garden','حوض زراعة','tree','yard','فناء','path','ممشى المسبح','موقف سيارتين','carport','porch','بسطة المنحدر','ramp','درجات المدخل'])
    for(const item of [{kind:word},{name:word}]){
      const [drawn]=context.siteFeatures({features:[at([1,1,3,3],item)]});
      assert.ok(fine[drawn.kind].includes(siteKind(at([1,1,3,3],item))),word+': '+drawn.kind+' / '+siteKind(at([1,1,3,3],item)));
    }
  const lot=(rect,words)=>siteBandLayout({w:80,d:80,features:[at(rect,{kind:'parking',...words})]});
  assert.deepEqual([lot([0,0,50,5.5],{bays:20}).surfaces[0].stalls,lot([0,0,50,5.5],{bays:20}).cars.length],[20,20],'twenty stalls are twenty');
  assert.equal(lot([0,0,50,5.5]).surfaces[0].stalls,20,'one row with no number is as long as its surface');
  assert.deepEqual([lot([0,0,30,18]).surfaces[0].stalls,lot([0,0,30,18]).lines.length],[0,0],'a deep car park with no stall stated is not divided by a guess');
  assert.deepEqual([lot([0,0,30,18],{count:40}).surfaces[0].stalls,lot([0,0,30,18],{count:40}).lines.length],[40,0],'more than one row holds: told, not squeezed');
  assert.equal(siteKind(at([1,1,3,9],{kind:'paving',name:'ممشى إلى موقف السيارة'})),'paving','the walk to the parking is no car park');
  console.log('PASS: the 3D and the plan read the plot from one table, count every stall and name what they leave out');
}

// Second check of 25 Dec 2026: a school's pitch, its entrance and its play area were on neither plan and not in
// the 3D. Each is drawn and named; a place ACS knows no form for is a line round it with its name.
{
  const {siteBandLayout} = await import('../../public/app/core/site-plan.mjs');
  const {placesLine,undrawnLine} = await import('../../public/app/ui/guest-floor-plan.mjs');
  const site={w:50,d:45,features:[{id:'pitch',kind:'ملعب كرة قدم',name:'ملعب كرة قدم',rect:[3,20,30,20]},{id:'way',kind:'مدخل',name:'مدخل الطلاب',rect:[20,.5,6,4]},
    {id:'court',kind:'sport',name:'ملعب كرة سلة',rect:[34,20,12,20]},{id:'pond',kind:'بركة ماء',rect:[2,2,6,5]},{id:'road',kind:'road',name:'طريق الخدمة',rect:[40,1,5,15]}]};
  const layout=siteBandLayout(site);
  assert.deepEqual(layout.surfaces.map(s=>[s.kind,s.name]),[['paving','مدخل الطلاب'],['paving','ملعب كرة سلة'],['paving','طريق الخدمة'],['lawn','ملعب كرة قدم'],['area','بركة ماء']]);
  assert.deepEqual([layout.undrawn,layout.trees,layout.shrubs],[[],[],[]],'no palm stands on a pitch');
  assert.equal(undrawnLine(layout),'');
  assert.equal(placesLine(layout),'على الأرض أيضًا: «مدخل الطلاب» و«ملعب كرة سلة» و«طريق الخدمة» و«ملعب كرة قدم» و«بركة ماء».');
}

// Clear glass is an explicit material on measured fencing and closed pool leaves.
{
  const {siteBandLayout,createSiteBand}=await import('../../public/app/render/site-band.mjs');
  const fence={kind:'pool_fence',rect:[3,3,.12,5],h:1.5,material:'زجاج أمان شفاف'};
  const door={kind:'pool_door',rect:[3,8,.12,1],h:1.5,material:'transparent safety glass'};
  const site={w:14,d:16,features:[fence,door,{...fence,kind:'screen',rect:[6,2,2,.2]}]};
  const before=structuredClone(site);
  assert.equal(context.measuredSiteForm({...fence,material:' CLEAR   glass '}).clear_glass,true);
  for(const fields of [{material:'not clear glass'},{material:'زجاج غير شفاف'},{material:'clear tinted glass'},
    {material:'opaque glass'},{material:'glass'},{material:null,name:'clear glass',clear_glass:true},
    {tinted:true},{transparent:false},{opaque:true},{mat:'stone'},{kind:'canopy'},{kind:'screen'},
    {kind:'playground_door'},{kind:'unknown'},{shape:'circle'},{h:undefined},{height:2}])
    assert.equal(context.measuredSiteForm({...fence,...fields})?.clear_glass,undefined,JSON.stringify(fields));
  const layout=siteBandLayout(site), band=createSiteBand(layout);
  assert.deepEqual(layout.surfaces.map(f=>f.clear_glass),[true,true,undefined]);
  const glass=band.group.getObjectByName('PQ_SITE_CLEAR_GLASS'),wall=band.group.getObjectByName('PQ_SITE_WALL');
  assert.equal(glass.count,2);
  assert.ok(glass.material.transparent&&glass.material.opacity>0&&glass.material.opacity<1);
  assert.equal(glass.material.depthWrite,false);
  assert.equal(glass.castShadow,false);
  assert.equal(wall.material.transparent,false);
  const plain=createSiteBand(siteBandLayout({...site,features:site.features.map(f=>({...f,material:'steel'}))}));
  const matrices=['PQ_SITE_WALL','PQ_SITE_GATE'].flatMap(k=>[...plain.group.getObjectByName(k).instanceMatrix.array.slice(0,16)]);
  assert.deepEqual([...glass.instanceMatrix.array],matrices);
  assert.equal(plain.triangles,band.triangles);
  const {renderGuestFloorSVG}=await import('../../public/app/ui/guest-floor-plan.mjs');
  const packet={level_index:0,walls:[],openings:[],spaces:[{id:'a@0',x:7,z:8,w:4,d:4,area_m2:16,boundary_basis:'rectangle_edges'}]};
  const model={site,levels:[{index:0,template:'g'}],floors:{g:{rooms:[{id:'a',rect:[7,8,4,4]}]}}};
  const svg=renderGuestFloorSVG(packet,model);
  assert.equal(svg.split('fill="#8abac6"').length-1,2);
  assert.ok(svg.includes('fill="#625951"'));
  plain.dispose();band.dispose();
  assert.deepEqual(site,before);
}

// Architect's audit 2026-12-23: a factory's loading apron and rear yard were drawn as
// planting. An apron is paved anywhere; a yard is paved in an industrial building only.
{
  const plant={features:[{role:'apron',name:'ساحة أمام باب التحميل',rect:[0,0,7,6]},{role:'yard',name:'ساحة خلفية للتوسعة',rect:[0,8,9,9]},
    {name:'ساحة مناورة',rect:[10,8,9,9]},{kind:'garden',name:'حديقة الفناء',rect:[20,8,9,9]}]};
  assert.deepEqual(Array.from(context.siteFeatures(plant,true),f=>f.kind),['paving','paving','paving','green']);
  assert.deepEqual(Array.from(context.siteFeatures(plant),f=>f.kind),['paving','green','green','green']);
  console.log('PASS: an industrial yard and any apron are paving, another yard stays as it was');
}

// Nothing is invented from a malformed site.
assert.deepEqual(JSON.parse(JSON.stringify(context.siteFeatures({garden: [{name: 'x', rect: [0, 0, -1, 2]}, null, 'pool'], features: 'no'}))), []);
assert.deepEqual(JSON.parse(JSON.stringify(context.siteFeatures(undefined))), []);
console.log('PASS: a malformed site draws nothing');

// Launch QA round 2 (V-102, the recovered villa «إطلاق2-فيلا»): its pool deck lies within
// the back garden and its carport on the front yard. Painted by kind alone, the deck was
// under the garden and the carport under the yard, and «الحديقة الخلفية» was written half
// behind the pool. drawSiteFeatures is run here on that site, with a document that records what it draws.
{
  const {clearLabelSpot, paintOrder, textEm} = await import('../../public/app/core/plan-labels.mjs');
  const made = [];
  const node = tag => ({tag, attrs: {}, parent: null, text: null, setAttribute(k, v) { this.attrs[k] = v === '' || isNaN(v) ? v : Number(v); },
    set textContent(text) { this.text = text; }, append(child) { child.parent = this; made.push(child); }});
  const plan = node('svg');
  globalThis.document = {createElementNS: (_, tag) => node(tag), getElementById: id => id === 'cwPlan' ? plan : null};
  const villa = {w: 18, d: 28, streets: ['S'], features: [
    {id: 'garden_back', kind: 'green', name: 'الحديقة الخلفية', rect: [0, 0, 18, 9.6]},
    {id: 'pool_1', kind: 'pool', name: 'المسبح', rect: [9.5, 2.5, 6, 3], depth: 1.4},
    {id: 'pool_deck', kind: 'deck', name: 'سطح المسبح', rect: [8.5, 1.5, 8, 5]},
    {id: 'carport_1', kind: 'paving', name: 'موقف مظلل لسيارتين', rect: [12, 22.5, 5.5, 5.5], stalls: 2, canopy_h: 2.6},
    {id: 'front_yard', kind: 'paving', name: 'الفناء الأمامي', rect: [0, 22.2, 18, 5.8]},
    {id: 'gate_car', kind: 'gate', name: 'بوابة السيارات', edge: 'S', width: 5, x: 14.75}]};
  // The villa's rooms stand between the garden and the front yard.
  const rooms = [[1.5, 9.6, 15, 12.6]];
  const kinds = drawSiteFeatures(villa, 30, rooms);
  const groups = made.filter(n => n.tag === 'g'), name = g => made.find(n => n.tag === 'text' && n.parent === g);
  const painted = groups.map(g => name(g)?.text || g.attrs['data-site-feature']);
  assert.deepEqual(painted, ['الفناء الأمامي', 'الحديقة الخلفية', 'موقف مظلل لسيارتين', 'سطح المسبح', 'المسبح 6 × 3 م'],
    'the yard and the garden first, then what lies on them: the carport, the deck, and the pool on its deck');
  assert.deepEqual(groups.map(g => g.attrs['data-site-feature']), ['paving', 'green', 'parking', 'deck', 'pool']);
  assert.deepEqual(JSON.parse(JSON.stringify(kinds)), ['paving', 'green', 'parking', 'deck', 'pool']);
  // Each name is clear of everything painted after its own surface, and stays within that surface.
  const rects = groups.map(g => { const r = made.find(n => n.tag === 'rect' && n.parent === g).attrs; return [r.x, r.y, r.width, r.height]; });
  for (const [i, g] of groups.entries()) {
    const t = name(g), size = t.attrs['font-size'], half = textEm(t.text) * size / 2, [x, z, w, d] = rects[i];
    const box = [t.attrs.x - half, t.attrs.y - size / 2, t.attrs.x + half, t.attrs.y + size / 2];
    assert.ok(box[0] >= x && box[2] <= x + w && box[1] >= z && box[3] <= z + d, t.text + ' is written within its own surface');
    for (const [ox, oz, ow, od] of [...rects.slice(i + 1), ...rooms])
      assert.ok(box[2] <= ox || box[0] >= ox + ow || box[3] <= oz || box[1] >= oz + od, t.text + ' is not behind what is painted over it');
  }
  const garden = name(groups[1]), deck = name(groups[3]), yard = name(groups[0]);
  assert.equal(garden.attrs['data-label-moved'], 'true');
  assert.ok(garden.attrs.y > 6.5 && garden.attrs.x === 9, 'the garden is named just below the deck, the nearest clear place: ' + JSON.stringify(garden.attrs));
  assert.ok(deck.attrs.y < 2.5 && deck.attrs['data-label-moved'] === 'true', 'the deck is named on its strip above the pool');
  assert.ok(yard.attrs.x === 9 && Math.abs(yard.attrs.y - 25.1) < 1e-9 && !('data-label-moved' in yard.attrs), 'a name nothing covers stays in the middle');
  const panel={kind:'pool_fence',h:1.5,material:'clear glass',rect:[3,3,.12,5]};
  made.length=0;
  drawSiteFeatures({w:14,d:16,features:[panel,{...panel,kind:'screen',rect:[5,3,.12,5]}]},16,[]);
  assert.deepEqual(made.filter(n=>n.tag==='rect').map(n=>n.attrs.fill),['#8abac6','#625951']);
  // The arrow on a ramp or steps points to its high end, whichever way it climbs, and a step has a line at each riser.
  for (const [direction, axis, sign] of [['N', 1, -1], ['S', 1, 1], ['E', 0, 1], ['W', 0, -1]]) for (const kind of ['ramp', 'steps']) {
    made.length = 0;
    const rect = axis ? [2, 3, 1.5, 4] : [2, 3, 4, 1.5];
    drawSiteFeatures({w: 14, d: 16, features: [{kind, name: 'مدخل', rect, direction, risers: 5}]}, 16, []);
    const arrows = made.filter(n => n.attrs['data-way-up']);
    assert.deepEqual(arrows.map(n => n.attrs['data-way-up']), [direction], kind);
    const [tail, tip] = [...arrows[0].attrs.d.matchAll(/[ML](-?[0-9.]+) (-?[0-9.]+)/g)].map(m => [Number(m[1]), Number(m[2])]);
    assert.ok((tip[axis] - tail[axis]) * sign > 3 && tip[1 - axis] === tail[1 - axis], kind + ' climbs ' + direction + ': ' + arrows[0].attrs.d);
    assert.equal(made.filter(n => n.attrs['data-tread']).length, kind === 'steps' ? 4 : 0);
  }
  made.length = 0;
  drawSiteFeatures({w: 14, d: 16, features: [{kind: 'ramp', name: 'مدخل', rect: [2, 3, 1.5, 4]}]}, 16, []);
  assert.equal(made.filter(n => n.attrs['data-way-up']).length, 0, 'no arrow where the plan does not say which way it climbs');
  console.log('PASS: the villa\'s deck and carport are painted on the garden and the yard, and every name is in the clear');

  // The helpers by themselves.
  assert.deepEqual(paintOrder([[0, 0, 2, 2], [5, 5, 2, 2], [9, 9, 1, 1]], [3, 0, 2]), [1, 2, 0], 'apart: by kind, as before');
  assert.deepEqual(paintOrder([[0, 0, 4, 4], [0, 0, 4, 4]], [3, 1]), [1, 0], 'the same rectangle: by kind');
  assert.deepEqual(paintOrder([[1, 1, 2, 2], [0, 0, 10, 10], [1.5, 1.5, 1, 1]], [0, 3, 0]), [1, 0, 2], 'nested twice: outermost first whatever its kind');
  const middle = clearLabelSpot('فناء', [0, 0, 10, 6], [], {size: .5});
  assert.deepEqual([middle.x, middle.y, middle.size, middle.moved], [5, 3, .5, false]);
  // Covered whole: nothing better than the middle. Too little room at full size: a smaller name, never below the least.
  assert.equal(clearLabelSpot('فناء', [0, 0, 4, 4], [[0, 0, 4, 4]], {size: .5, min: .2}).moved, false);
  const tight = clearLabelSpot('سطح المسبح', [0, 0, 8, 5], [[0.4, .8, 7.2, 4.2]], {size: .66, min: .27});
  assert.ok(tight.moved && tight.size < .66 && tight.size >= .27 && tight.y < .8, JSON.stringify(tight));
  assert.equal(clearLabelSpot('سطح المسبح', [0, 0, 8, 5], [[0.4, .3, 7.2, 4.4]], {size: .66, min: .5}).moved, false, 'no clear place at a readable size: the middle');
  // A name written along the depth moves along the width.
  const upright = clearLabelSpot('منحدر', [0, 0, 6, 8], [[2, 0, 4, 8]], {size: .5, vertical: true});
  assert.ok(upright.moved && upright.x < 2 && upright.y === 4, JSON.stringify(upright));
  console.log('PASS: paint order and clear name places');
}

// Small planted strips and wide shrub beds both keep their own footprints.
{
  const {siteBandLayout} = await import('../../public/app/core/site-plan.mjs');
  for(const [w,d] of [[.45,.6],[.7,10],[9,3]]){
    const f={kind:'shrub',name:'شجيرات',rect:[2,1,w,d]};
    const drawn=siteBandLayout({w:15,d:15,features:[f]});
    assert.equal(drawn.trees.length,0);
    assert.ok(drawn.shrubs.length);
    assert.ok(drawn.shrubs.every(({x,z,r})=>r>0 && x-r>=2 && x+r<=2+w && z-r>=1 && z+r<=1+d));
  }
}
