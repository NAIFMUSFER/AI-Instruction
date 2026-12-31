import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { FIXED_DRAFT, SECOND_STAIR_FROM, SECOND_STAIR_LINE, apartmentAsDrawn, apartmentConfirmation, apartmentDoorPairs, apartmentFromBrief, apartmentFromRevision, askForCourt, apartmentSample, briefWithChange, designerTakes, doablePart } from '../../public/app/core/local-apartment.mjs';
import { NO_BUILDING_NAMED, NO_FLATS_NAMED, changeNote, changeOf, changeParts, keepsDesigner, leftUndone, namesNoBuilding, overTheDrawn, statesProgram, withChange } from '../../public/app/core/written-change.mjs';
import { unclearItems, unclearQuestion } from '../../public/app/core/brief-program.mjs';
import { decide, reviewBrief } from '../../public/app/core/brief-decisions.mjs';
import { stairConnections, validateStairReport } from '../../public/app/core/stairs.mjs';
import { withDefaultRoof, carryAutoRoof } from '../../public/app/core/roof.mjs';
import { withContextDetails } from '../../public/app/core/context-details.mjs';
import { villaSample } from '../../public/app/core/villa-sample.mjs';
import { auOpeningIdentityIssues } from '../../public/app/generated/authoring.js';
import { pqPlateRect } from '../../public/app/generated/pbr.js';
import { compileArchitecture, projectArchitecturalLevel } from '../../public/app/core/disciplines.js';
import { renderGuestFloorSVG } from '../../public/app/ui/guest-floor-plan.mjs';
import { ACS_TRUST } from '../../public/app/trust/core.js';

const fixture=readFileSync(new URL('../fixtures/briefs/riyadh-apartment-ar.txt',import.meta.url),'utf8');
const sample=apartmentSample();
const original=JSON.stringify(sample);
const exact=apartmentFromBrief(fixture);
const near=(a,b)=>Math.abs(a-b)<0.003;
{
  const request='عمارة سكنية عرض المبنى ٢٠ م وعمقه ٢٥ م، ٣ أدوار، شقتان في كل دور على أرض 30 × 35 م';
  const boundary=reviewBrief(request).questions.find(q=>q.id==='boundary');
  const fenced=decide(request,'boundary',boundary.options[0][1]);
  const positive=decide(decide(decide(fenced,'height','٢٫٤'),'people','2'),'cars','0');
  const open=decide(positive,'boundary',boundary.options[1][1]);
  for(const [brief,requested] of [[positive,'السور والبوابات'],[request+'، أبغى سور','السور'],[request+'، بوابة مشاة','بوابات الأرض']]){
    const made=apartmentFromBrief(brief);
    // Since the stated plot is drawn (2026-12-23) it has this draft's own wall and one gate for people;
    // the visitor's height and gates are still said by name as not applied.
    assert.equal(made.site.boundary_wall,true);
    assert.deepEqual(made.site.features.filter(f=>f.kind==='gate').map(f=>f.id),['pedestrian']);
    assert.equal(made.meta.acs_apartment.brief,brief);
    assert.ok(apartmentConfirmation(made).notDrawn.some(s=>s.startsWith(requested+': رسمنا')&&s.includes('ولم نطبّق ما ذكرته من ارتفاع أو بوابات')),brief);
  }
  for(const brief of [open,request+'، بدون سور',request+'، بدون سور وبدون بوابة سيارات']){
    const made=apartmentFromBrief(brief);
    assert.ok(!apartmentConfirmation(made).notDrawn.some(s=>/السور|بوابة/.test(s)),brief);
    assert.equal(made.site.boundary_wall,false,'«بدون سور» keeps the land open');
    assert.ok(!made.site.features.some(f=>f.kind==='gate'));
  }
  const demo=apartmentSample({withSite:true});
  for(const edit of ['خل المدخل من الشرق واحذف السور','خل المدخل من الشرق وأضف بوابة مشاة'])
    assert.throws(()=>apartmentFromRevision(edit,demo),/السور أو البوابات/);
  assert.equal(demo.site.boundary_wall,true);
  assert.throws(()=>apartmentFromBrief('عمارة ٢٠×٢٥ م، ثلاث أدوار، إجمالي ٨ شقق'),err=>err.designer===true&&/في المجموع/.test(err.message));
  assert.throws(()=>apartmentFromBrief('عمارة ٢٠×٢٥ م، سبعة أدوار، شقتين في كل دور'),err=>err.designer===true);
  assert.throws(()=>apartmentFromBrief('عمارة ٢٠×٢٥ م، ٠ أدوار'),err=>!err.designer);
}
{
  // Rooms declare the ceiling light the approval gate requires, and the
  // largest supported design still fits the context-details resource bound.
  const largest=apartmentFromBrief('عمارة سكنية عرض المبنى ٣٢ متر وعمقه ٣٦ متر، ستة أدوار شاملة الأرضي، شقتين في كل دور');
  for(const level of largest.levels)for(const room of largest.floors[level.template].rooms)
    assert.ok((room.points||[]).some(point=>point.type==='light'&&point.id==='ceiling_light'),'every generated room declares its ceiling light: '+room.id);
  assert.equal(withContextDetails(withDefaultRoof(largest)[0])[2],null,'the largest supported design keeps its context details');
}
{
  // A guest project saved before these conventions still accepts an entrance
  // or courtyard revision: no lights, role 'entry', no object repeat fields,
  // and paired door leaves up to 1 mm apart are not manual edits.
  const legacy=structuredClone(apartmentFromBrief(fixture));
  let shifted=0;
  for(const floor of Object.values(legacy.floors))for(const room of floor.rooms){
    room.points=(room.points||[]).filter(point=>point.id!=='ceiling_light');
    if(!room.points.length)delete room.points;
    if(room.role==='entrance'&&room.unit_id)room.role='entry';
    for(const obj of room.objects||[])if(obj.count===1){delete obj.count;delete obj.pitch;delete obj.dir;}
    for(const door of room.doors||[])if(door.acs_door_pair&&shifted<5){door.offset=Math.round((door.offset+0.001)*1000)/1000;shifted++;}
  }
  const revised=apartmentFromRevision('خل المدخل من الشرق',legacy);
  assert.equal(revised.meta.acs_apartment.street_edge,'E');
  assert.ok(revised.levels.every(level=>revised.floors[level.template].rooms.every(room=>room.points?.some(point=>point.id==='ceiling_light'))));
}
// Re-pinned when the sample became approvable: rooms gained one ceiling light,
// objects state count/pitch/dir, the foyer role is 'entrance' and paired door
// offsets share one rounded centre (each moved <= 1 mm). No room rectangle moved;
// the prebuilt USDZ was refreshed and the schematic drawings are unchanged.
// Re-pinned (review 2026-12-01 #6): the default stair is now comfortable (10 risers of
// 0.17 m a flight at 3.4 m, 0.28 m treads, 1.0 m flights; it was 0.25 m treads and 0.90 m
// flights, under the IRC). No room moved; the USDZ and the floor drawings were rebuilt.
// Re-pinned (final audit 2026-12-11, AE-10): only the second assumption changed, saying the
// lift's size is set with its supplier before the flats' walls are fixed. No room or opening
// moved: the stored USDZ passes tools/build_guest_apartment_usdz.py --check unchanged.
// Re-pinned (night audit 2026-12-23, B and D): the sample is drawn like every other plan of the
// generator, with a guest way from the foyer to the dining room and a shared stair 1.20 m wide.
// A project saved before it is still read in its own layout: that geometry keeps the old pin.
// Check both serializations. The original geometry pin must still match
// after removing exactly the template qualifiers added to upper openings.
// Re-pinned (owner 2026-12-24): only the ground floor flat's furniture moved, each piece to a wall.
// A project saved in the layout before it is redrawn with its own furniture: the second pin.
// Re-pinned (31 December): only that flat's dining table and chairs moved, out of the way between the sitting room and the
// kitchen. A project saved in layout 3 keeps its own drawing to the byte: the pin the sample had before.
assert.equal(createHash('sha256').update(original).digest('hex'),'58b9b254dcb000f88abae70ff079a6bf58f6decb9e80913fe2c71d0b902e736b');
assert.equal(createHash('sha256').update(JSON.stringify(apartmentAsDrawn({...sample.meta.acs_apartment,layout:3},3.4))).digest('hex'),'cbd99bbfbac5ceffafee0d81a2f960e468e14464ce9ff7b323aa07a892e64420');
{
  const rest=model=>JSON.stringify(model,(key,value)=>key==='layout'?undefined:key==='objects'?value.filter(item=>!/dining/.test(item.id)):value);
  assert.equal(rest(apartmentAsDrawn({...sample.meta.acs_apartment,layout:3},3.4)),rest(sample),'nothing but the dining table and its chairs moved');
}
// The same for a building around a court (its plan is drawn by another function), and an edit on it is still an edit.
{
  const now=apartmentFromBrief('عمارة سكنية 24 في 30 متر، ثلاثة أدوار، شقتين في الدور مع فناء داخلي 4 في 5');
  const saved=apartmentAsDrawn({...now.meta.acs_apartment,layout:3},now.floor_height);
  assert.equal(createHash('sha256').update(JSON.stringify(saved)).digest('hex'),'9098b9e1fe4a293d05de80fc8120e03967fdc48bd8098b68d6f1850bca47fd48');
  assert.equal(apartmentFromRevision('خل المدخل من الشرق',saved).meta.acs_apartment.street_edge,'E');
  saved.floors.level_1.rooms[3].rect[2]+=0.1;
  assert.throws(()=>apartmentFromRevision('خل المدخل من الشرق',saved),/تعديلات يدوية/);
  // the example as the page drew it before, saved untouched on a device: known by being equal to this copy
  assert.equal(createHash('sha256').update(JSON.stringify(apartmentSample({withSite:true,before:true}))).digest('hex'),'77a160c356bc191d4e66c610c495de164774353be8452f5597918de8bfad7d2f');
}
// The dining room is the way from the sitting room to the kitchen: 0.90 m straight between their openings stay free,
// each door keeps 0.90 m of its width, and no piece stands in a wall or in another piece.
{
  let rooms=0;
  for(const [w,d] of [[18,22],[18,28],[18,36],[20,25],[22,26],[18,25.5],[24,30],[28,24],[32,22],[32,36]])
    for(const more of ['',' بدون مصعد',' مع فناء داخلي 4 في 4']) for(const side of ['',' والمدخل من الشرق']) {
      let model; try { model=apartmentFromBrief(`عمارة سكنية ${w} في ${d} متر، ثلاثة أدوار، شقتين في الدور${more}${side}`); } catch { continue; }
      const room=Object.values(model.floors).flatMap(floor=>floor.rooms).find(r=>r.id.endsWith('west_dining')&&r.objects?.length), [,,rw,rd]=room.rect, said=[w,d,more,side].join(' ');
      const at=room.objects.map(o=>{ const [a,b]=o.rot%180?[o.d,o.w]:[o.w,o.d]; return [o.x-a/2,o.z-b/2,o.x+a/2,o.z+b/2]; });
      const meet=(a,b)=>a[0]<b[2]-1e-6&&a[2]>b[0]+1e-6&&a[1]<b[3]-1e-6&&a[3]>b[1]+1e-6;
      // the longest part of [from,to] that no span covers
      const open=(from,to,spans)=>{ let on=from,most=0; for(const [a,b] of spans.sort((p,q)=>p[0]-q[0])) { most=Math.max(most,Math.min(a,to)-on); on=Math.max(on,b); } return Math.max(most,to-on); };
      const along=door=>'NS'.includes(door.edge)?0:1, facing=room.doors.filter(door=>/living|kitchen/.test(door.id)), k=along(facing[0]);
      assert.equal(facing.length,2,said);
      const from=Math.max(...facing.map(q=>q.offset-q.width/2)), to=Math.min(...facing.map(q=>q.offset+q.width/2));
      assert.ok(open(from,to,at.map(b=>[b[k],b[k+2]]))>=0.9-1e-6,said+': a straight way to the kitchen');
      for(const q of room.doors) { const a=q.offset-q.width/2,b=q.offset+q.width/2,zone={N:[a,0,b,0.9],S:[a,rd-0.9,b,rd],W:[0,a,0.9,b],E:[rw-0.9,a,rw,b]}[q.edge], j=along(q);
        assert.ok(open(a,b,at.filter(box=>meet(box,zone)).map(box=>[box[j],box[j+2]]))>=0.9-1e-6,said+': '+q.id); }
      assert.ok(at.every(b=>b[0]>=0.1&&b[1]>=0.1&&b[2]<=rw-0.1&&b[3]<=rd-0.1),said+': inside the walls');
      assert.ok(!at.some((a,i)=>at.some((b,j)=>j>i&&meet(a,b))),said+': no two pieces in one place');
      const table=room.objects.find(o=>o.kind==='dining'), chairs=room.objects.filter(o=>o.kind==='chair').length;
      assert.equal(table.name,{5:'طاولة لخمسة',6:'طاولة لستة'}[chairs],said+': the table is named by its chairs');
      rooms++;
    }
  assert.ok(rooms>40,'rooms looked at: '+rooms);
}
assert.equal(createHash('sha256').update(JSON.stringify(apartmentAsDrawn({...sample.meta.acs_apartment,layout:2},3.4))).digest('hex'),'2c9b6b37f4defd4899e344cdabae9bb85bc216637220951fe311ec3ba8e2cfe3');
{
  const bare=model=>JSON.stringify(model,(key,value)=>key==='objects'||key==='layout'?undefined:value);
  assert.equal(bare(apartmentAsDrawn({...sample.meta.acs_apartment,layout:2},3.4)),bare(sample),'no wall, opening or size moved with the furniture');
}
const beforeAudit=(({layout,plot_given,...rest})=>rest)(sample.meta.acs_apartment);
assert.equal(createHash('sha256').update(JSON.stringify(apartmentAsDrawn(beforeAudit,3.4))).digest('hex'),'fe1d2aecc1385735233cdc2e6b0faa8dcbcf6e8ced51b4bbea266e5c0c002f27');
// A plan saved before the shared stair was 1.20 m wide has flights 1.00 m wide. It is compared
// with its own stair, so a written edit on it is not taken for a drawing changed by hand.
{
  const fresh=apartmentFromBrief('عمارة سكنية دورين في كل دور شقتان، أبعاد المبنى 25 × 30 م، كل شقة 3 غرف نوم وصالة ومجلس ومطبخ');
  const flights=model=>Object.values(model.floors).flatMap(floor=>floor.rooms.flatMap(room=>room.objects||[])).map(item=>item.stair?.flight_width_m).filter(Boolean);
  const {layout,plot_given,...before}=fresh.meta.acs_apartment;
  assert.deepEqual([flights(fresh),flights(apartmentAsDrawn(before,fresh.floor_height))],[[1.2],[1]]);
}
{
  const saved=apartmentAsDrawn(beforeAudit,3.4), turned=apartmentFromRevision('خل المدخل من الشرق',saved);
  assert.equal(turned.meta.acs_apartment.street_edge,'E','a project saved in the earlier layout is still revised');
  saved.floors.level_1.rooms[3].rect[2]+=0.1;
  assert.throws(()=>apartmentFromRevision('خل المدخل من الشرق',saved),/تعديلات يدوية/,'and a hand-moved wall in it is still seen');
}
function legacyOpeningNames(model) {
  const copy=structuredClone(model);
  for(const level of copy.levels.filter(l=>l.index>0)){
    const prefix=level.template+'_';
    for(const room of copy.floors[level.template].rooms)
      for(const op of [...room.doors,...room.windows]){
        assert.ok(op.id.startsWith(prefix));
        op.id=op.id.slice(prefix.length);
      }
  }
  return copy;
}
for(const model of [sample,apartmentSample({withSite:true}),exact]){
  assert.deepEqual(auOpeningIdentityIssues(model,'bld_0'),[]);
  const old=legacyOpeningNames(model),saved=JSON.stringify(old);
  assert.ok(auOpeningIdentityIssues(old,'bld_0').some(i=>i.code==='ID_COLLISION'));
  const updated=apartmentFromRevision('خل المدخل من الشرق',old);
  assert.deepEqual(auOpeningIdentityIssues(updated,'bld_0'),[]);
  assert.equal(JSON.stringify(old),saved,'no historical records changed');
  const partial=structuredClone(model);
  const upper=partial.floors.level_1.rooms.find(r=>r.doors.length);
  upper.doors[0].id=upper.doors[0].id.slice('level_1_'.length);
  assert.throws(()=>apartmentFromRevision('خل المدخل من الشرق',partial),/تعديلات يدوية/);
}
assert.equal(createHash('sha256').update(JSON.stringify(legacyOpeningNames(apartmentAsDrawn({...sample.meta.acs_apartment,layout:2},3.4)))).digest('hex'),'47ea2f551a7e6d80b49d8c7346cb0116b2f83028a16ab48e8e443b6b077111ad',
  'the shipped sample and its prebuilt drawings/USDZ must retain their original source geometry');

// How often a drawing names or holds a lift, his own sentence set aside: 0 where he ruled it out.
function liftWords(model) {
  const {brief,last_revision,...own}=model.meta.acs_apartment;
  return (JSON.stringify({...model,meta:{...model.meta,acs_apartment:own}}).match(/مصعد|مصاعد|elevator|"lift/g)||[]).length;
}
function outside(room,opening,step) {
  const [x,z,w,d]=room.rect, o=opening.offset;
  return {N:[x+o,z-step], S:[x+o,z+d+step], E:[x+w+step,z+o], W:[x-step,z+o]}[opening.edge];
}
function contains(room,[x,z]) {
  const [u,v,w,d]=room.rect;
  return x>u && x<u+w && z>v && z<v+d;
}
function overlaps(a,b) {
  return Math.min(a[0]+a[2],b[0]+b[2])-Math.max(a[0],b[0])>0.003 &&
    Math.min(a[1]+a[3],b[1]+b[3])-Math.max(a[1],b[1])>0.003;
}

// A building standing on the visitor's plot, moved back to its own corner: every check below then
// measures it as it measures a building drawn alone (2026-12-23; the plot has its own checks).
function offPlot(model) {
  const on=model.meta.acs_apartment.on_plot;
  if(!on) return model;
  assert.deepEqual([model.site.w,model.site.d,model.site.streets],[on.w,on.d,[model.meta.acs_apartment.street_edge]]);
  const alone=structuredClone(model), r3=v=>Math.round(v*1000)/1000, step=[on.strips_m.W,on.strips_m.N];
  const back=r=>[r3(r[0]-step[0]),r3(r[1]-step[1]),r[2],r[3]];
  for(const floor of Object.values(alone.floors)) {
    for(const room of floor.rooms) room.rect=back(room.rect);
    for(const c of floor.courtyards||[]) { c.rect=back(c.rect); c.clear_rect=back(c.clear_rect); }
  }
  const court=alone.meta.acs_apartment.courtyard;
  if(court) { court.rect_m=back(court.rect_m); court.footprint_void_m=back(court.footprint_void_m); }
  alone.site={w:alone.meta.acs_apartment.width_m,d:alone.meta.acs_apartment.depth_m};
  return alone;
}
function validate(drawn,w,d,n) {
  const model=offPlot(drawn);
  assert.equal(model.meta.acs_apartment.units_total,n*2);
  assert.equal(model.meta.acs_apartment.units_per_floor,2);
  assert.deepEqual(model.site,{w,d});
  assert.equal(model.levels.length,n);
  const court=model.meta.acs_apartment.courtyard;
  for(const level of model.levels) {
    const rooms=model.floors[level.template].rooms;
    assert.equal(new Set(rooms.map(r=>r.id)).size,rooms.length);
    const half=model.wall_t/2;
    const opaque=rooms.filter(r=>r.walls===undefined || r.walls==='full');
    const outsideFaces=[
      Math.min(...opaque.map(r=>r.rect[0]))-half,
      Math.min(...opaque.map(r=>r.rect[1]))-half,
      Math.max(...opaque.map(r=>r.rect[0]+r.rect[2]))+half,
      Math.max(...opaque.map(r=>r.rect[1]+r.rect[3]))+half
    ];
    assert.ok(outsideFaces.every((v,i)=>near(v,[0,0,w,d][i])),'exterior wall faces must meet the brief: '+outsideFaces);
    assert.equal(model.meta.acs_apartment.wall_reference,'room_wall_centrelines');
    assert.equal(model.meta.acs_apartment.outer_face_offset_m,half);
    const voidArea=court?court.footprint_void_m[2]*court.footprint_void_m[3]:0;
    assert.ok(near(rooms.reduce((a,r)=>a+r.rect[2]*r.rect[3],0),(w-2*half)*(d-2*half)-voidArea),
      'room axes tile the footprint except for the declared courtyard');
    for(const r of rooms) {
      const [x,z,rw,rd]=r.rect;
      assert.ok(x>=0&&z>=0&&rw>0&&rd>0&&x+rw<=w+.002&&z+rd<=d+.002);
      for(const other of rooms.filter(o=>o!==r)){
        const [u,v,ow,od]=other.rect;
        assert.ok(Math.min(x+rw,u+ow)-Math.max(x,u)<0.003 || Math.min(z+rd,v+od)-Math.max(z,v)<0.003,'overlap '+r.id+' and '+other.id);
      }
      for(const door of r.doors){
        const q=outside(r,door,.025);
        const target=rooms.find(other=>other!==r&&contains(other,q));
        if(!target) {
          assert.ok(court && level.index===0 && r.role==='corridor' && r.id==='courtyard_gallery_north' && door.id==='court_ground_door',
            'only the named ground door may open onto the site inside the court: '+r.id+'/'+door.id);
          assert.ok(contains({rect:court.rect_m},outside(r,door,model.wall_t/2+.05)), 'garden access must actually enter the clear courtyard');
          continue;
        }
        assert.ok(target.doors.some(other=>{
          const b=outside(target,other,0), a=outside(r,door,0);
          return near(a[0],b[0])&&near(a[1],b[1])&&near(other.width,door.width);
        }),'missing reciprocal aperture '+r.id+'/'+door.id);
      }
      for(const win of r.windows){
        const p=outside(r,win,.025);
        assert.ok(!rooms.some(other=>contains(other,p))||r.id==='lobby'&&level.index===0,'blocked daylight '+r.id);
        assert.ok(win.offset-win.width/2>=0.07);
        assert.ok(win.offset+win.width/2<=r.rect[['N','S'].includes(win.edge)?2:3]-.07);
        assert.ok(win.sill+win.height<=model.wall_h);
      }
    }
    const leafClaims=apartmentDoorPairs(rooms);
    const allDoors=rooms.flatMap(r=>r.doors);
    const interiorDoors=allDoors.filter(door=>door.id!=='court_ground_door');
    assert.equal(allDoors.length-interiorDoors.length,court&&level.index===0?1:0,'upper courtyard access is glazed, not a door into air');
    assert.equal(leafClaims.size,interiorDoors.length,'every interior physical door retains both host references');
    assert.equal([...leafClaims.values()].filter(v=>v.primary).length*2,interiorDoors.length);
    for(const door of interiorDoors){
      const pair=leafClaims.get(door);
      assert.ok(pair.hosts.some(s=>s.door_id===door.id));
      assert.equal(pair.hosts.length,2);
    }
    const shared=rooms.filter(r=>!r.unit_id);
    assert.ok(shared.some(r=>r.id==='lobby')&&shared.some(r=>r.role==='stairs'));
    assert.equal(rooms.filter(r=>r.role==='elevator').length,model.meta.acs_apartment.no_lift?0:1,'one lift, or none where he ruled it out');
    const start=rooms.find(r=>r.id===(level.index?'lobby':'entrance_porch'));
    assert.ok(start);
    const queue=[start],seen=new Set();
    while(queue.length) {
      const room=queue.shift(); if(seen.has(room)) continue;
      seen.add(room);
      for(const door of room.doors) {
        const target=rooms.find(other=>other!==room&&contains(other,outside(room,door,.025)));
        if(target) queue.push(target);
      }
    }
    assert.equal(seen.size,rooms.length,'disconnected from common entry');
    if(court) {
      assert.equal(court.open_to_sky,true); assert.equal(court.occupied_floor,false);
      assert.ok(near(court.rect_m[0]+court.rect_m[2]/2,w/2) && near(court.rect_m[1]+court.rect_m[3]/2,d/2),'court is central');
      assert.ok(rooms.every(r=>!overlaps(r.rect,court.footprint_void_m)),'no occupied rectangle is hidden inside a declared void');
      assert.deepEqual(model.floors[level.template].courtyards[0].clear_rect,court.rect_m);
      const pending=[start], common=new Set();
      while(pending.length) {
        const room=pending.shift(); if(common.has(room)) continue; common.add(room);
        for(const door of room.doors) {
          const target=shared.find(other=>other!==room&&contains(other,outside(room,door,.025)));
          if(target)pending.push(target);
        }
      }
      assert.ok(shared.every(r=>common.has(r)),'all four courtyard galleries, stair and lift connect without crossing a private unit');
      const galleries=shared.filter(r=>r.id.startsWith('courtyard_gallery_'));
      assert.equal(galleries.length,4);
      for(const room of galleries) assert.equal(room.doors.filter(door=>galleries.some(other=>other!==room&&contains(other,outside(room,door,.025)))).length,2,
        'gallery circulation forms a complete ring');
    }
    for(const unit of ['west','east']) {
      const wing=rooms.filter(r=>r.unit_id===unit);
      assert.equal(wing.filter(r=>r.role==='bedroom').length,3);
      assert.ok(wing.filter(r=>r.role==='bedroom').every(r=>r.windows.length));
      assert.equal(wing.filter(r=>r.role==='kitchen').length,1);
      assert.equal(wing.filter(r=>r.role==='bathroom').length,3);
      const foyer=wing.find(r=>r.id.endsWith('_foyer')),majlis=wing.find(r=>r.role==='majlis');
      assert.ok(foyer.doors.some(dr=>contains(majlis,outside(foyer,dr,.025))),'direct guest path into majlis');
      const b=wing.find(r=>r.role==='balcony');
      if(level.index){
        assert.ok(b.objects.some(o=>o.kind==='railing'));
        assert.equal(b.doors.length,1); assert.equal(b.doors[0].material,'glass');
      }else assert.equal(b,undefined);
    }
  }
  const ground=model.floors[model.levels[0].template].rooms;
  const porch=ground.find(r=>r.id==='entrance_porch'), lobby=ground.find(r=>r.id==='lobby');
  const entrance=model.meta.acs_apartment.street_edge;
  const distances={N:porch.rect[1],E:w-porch.rect[0]-porch.rect[2],S:d-porch.rect[1]-porch.rect[3],W:porch.rect[0]};
  assert.ok(near(distances[entrance],model.wall_t/2),'porch physically reaches the requested facade');
  assert.equal(lobby.doors.find(door=>door.id.endsWith('_to_entrance_porch')).edge,entrance);
  if(n>1) {
    validateStairReport(model);
    const links=stairConnections(model);
    assert.equal(links.length,n-1);
    assert.deepEqual(links.map(s=>[s.room_id,s.source_level_index,s.target_level_index]),
      Array.from({length:n-1},(_,i)=>['stair',i,i+1]));
  }
}

assert.equal(exact.meta.acs_apartment.source,'local_brief');
assert.equal(sample.meta.acs_apartment.source,'synthetic_sample');
// The ready sample is the plan a brief of the same size is drawn (night audit 2026-12-23, B): the
// guest way from the foyer to the dining room is in both, on every floor and in both flats.
for(const [key,floor] of Object.entries(exact.floors)){
  assert.deepEqual(floor.rooms,sample.floors[key].rooms);
  for(const side of ['west','east']){
    const passage=floor.rooms.find(r=>r.id===side+'_guest_link');
    assert.deepEqual(passage.doors.map(d=>d.acs_door_pair.peer_room_id).sort(),
      ['dining','foyer','hall'].map(id=>side+'_'+id));
  }
}
assert.deepEqual(exact.levels.map(l=>l.elevation),[0,3.4,6.8]);
for(const m of [sample,exact]) validate(m,20,25,3);
const variants=[
  ['عماره سكنيه من ٣ ادوار ٢٠ في ٢٥',20,25,3],
  ['عمارة سكنية بعرض ٢٠ م وعمق ٢٥ م، أرضي وأول وثانٍ.',20,25,3],
  ['أبغى عمارة سكنية، عرض المبنى ٢٠ متر وعمقه ٢٥ متر، ثلاثة أدوار شاملة الأرضي، وفي كل دور شقتين',20,25,3],
  ['أبغى عمارة عرض المبنى ٢٤ متر وعمقه ٢٨ متر، أربعة أدوار شاملة الأرضي، شقتين في كل دور',24,28,4],
  ['عمارة سكنية على شارع غربي',30,30,4,{width:30,depth:30,levels:4}],
  ['عمارة سكنية طول المبنى ٢٩ متراً وعرض المبنى ٢٣ متراً، دورين',23,29,2],
  ['عمارة ٢٤×٢٨ م، أرضي وثلاثة أدوار فوقه. في كل دور شقتين',24,28,4],
  ['عمارة ٢٤×٢٨ م، أربعة أدوار شاملة الأرضي. المجموع ثماني شقق',24,28,4],
  ['مبنى سكني على قطعة أرض 26×30 م. أبعاد المبنى 18×22 م. دورين، شقتان في كل دور',18,22,2],
  ['عمارة سكنية ٣٢×٣٦ م، ستة أدوار، شقتين في كل دور',32,36,6],
  ['عمارة سكنية 23×27.5 م، دور واحد',23,27.5,1]
];
for(const [txt,w,d,n,form] of variants) validate(apartmentFromBrief(txt,form),w,d,n);
const explicitDimensions = [
  'عمارة سكنية من ٤ أدوار، عرض المبنى ٢٤ مترًا وعمقه ٢٨ مترًا، شقتان في كل دور',
  'عمارة سكنية بطول ٢٨ مترًا وعرض ٢٤ مترًا، ٤ طوابق بإجمالي ٨ شقق',
  'عمارة سكنية. عرض العمارة ٢٤ م، وطولها ٢٨ م. ٤ أدوار. في كل دور شقتان.',
  'عمارة سكنية من ٤ أدوار من دون فناء، ٢٤ مترًا عرضًا و٢٨ مترًا طولًا، على شارع شمالي',
  'عمارة سكنية من ٤ أدوار. أبعاد المبنى ٢٤ متراً في ٢٨ متراً، لا يوجد بها قبو.',
  'عمارة سكنية من ٤ أدوار، عرض المبنى ٢٤ م وعمقه ٢٨ م، على قطعة أرض ٢٦×٣٢ م',
  'عمارة سكنية من ٤ أدوار، الأرض ٢٦×٣٢ م، واجهة المبنى ٢٤ م وعمق المبنى ٢٨ م'
];
for(const txt of explicitDimensions) {
  const result=apartmentFromBrief(txt);
  assert.deepEqual(offPlot(result).site,{w:24,d:28},txt);
  assert.deepEqual([result.levels.length,result.meta.acs_apartment.units_total],[4,8],txt);
}
for(const [txt,reason] of [
  ['عمارة سكنية فيها شقق دوبلكس','دوبلكس'],
  ['عمارة سكنية بفناء جانبي','فناء'],
  ['عمارة سكنية بفناء مسقوف','فناء'],
  ['عمارة سكنية ومدخل المبنى في يمين الواجهة الشمالية','منتصف'],
  ['عمارة سكنية ومدخل المبنى في يسار الواجهة الشمالية','منتصف'],
  ['عمارة سكنية ومدخل المبنى شمالي أو غربي','جهة'],
  ['عمارة سكنية من ثلاثة أدوار، في الأرضي شقة واحدة وفي الأول ثلاث شقق','شقتين'],
  ['عمارة سكنية من ٣ أدوار، شقتان في كل دور عدا الدور الأخير فيه ٣ شقق','شقتين'],
  ['عمارة سكنية من أربعة طوابق، شقتان بالأرضي و٣ شقق في الدور الأول','شقتين'],
  ['عمارة سكنية من ٣ أدوار، في كل دور شقتان وفي كل دور علوي ثلاث وحدات سكنية','شقتين'],
  ['عمارة سكنية عرض المبنى أربعة وعشرون مترًا وعمقه ٢٨ م','بالأرقام'],
  ['عمارة سكنية عرض المبنى ٢٤ قدم وعمقه ٢٨ م','بالمتر'],
  ['عمارة سكنية ٢٠×٢٥ م، عرض المبنى ٢٤ وعمقه ٢٨','متعارضة']
]) assert.throws(()=>apartmentFromBrief(txt),
  error=>error.code==='LOCAL_APARTMENT_UNSUPPORTED'&&error.message.includes(reason),txt);
// Re-verify 2026-12-09 (N6): one flat on every floor is the same count on each floor; the
// refusal names the count asked and the way to a design that has it (never «when it differs»).
for(const [txt,asked] of [
  ['عمارة سكنية على أرض 25 × 30 متر، دوران، في كل دور شقة واحدة، فيها 3 غرف نوم','ذكرت شقة واحدة في الدور'],
  ['عمارة سكنية 3 شقق في كل دور','ذكرت 3 شقق في الدور'],
  ['عمارة سكنية من ثلاثة أدوار، في الأرضي شقة واحدة وفي الأول ثلاث شقق','ذكرت أعداداً مختلفة من الشقق بين الأدوار']
]) assert.throws(()=>apartmentFromBrief(txt),error=>error.code==='LOCAL_APARTMENT_UNSUPPORTED'&&error.designer===true
  &&error.message.startsWith(asked+'، ويرسم المولّد على جهازك شقتين في كل دور بما فيه الأرضي.')
  &&error.message.includes('المصمم بالذكاء الاصطناعي')&&!error.message.includes('اختلاف'),txt);
for(const txt of [
  'عمارة سكنية على أرض ٢٠×٢٥ م','عمارة سكنية 10×16','عمارة سكنية ثمانية أدوار','عمارة سكنية 3 شقق في كل دور',
  'عمارة سكنية لها قبو','عمارة سكنية لكل شقة أربع غرف نوم','عمارة سكنية ٣ أدوار بإجمالي ١٠ شقق',
  'عمارة سكنية 3 أدوار، منسوب الأول +3.20 م والثاني +7.50 م',
  'عمارة على شارع غربي والمدخل من الشمال',
  'عمارة ثلاثة أدوار، في كل دور شقتين، وبإجمالي أربعة أدوار شاملة الأرضي',
  'عمارة أرضي وثلاثة أدوار شاملة الأرضي',
  'عمارة عرض المبنى ٢٤ متر وعمقه ٢٨. عرض المبنى ٢٦ متر',
  'عمارة أبعاد المبنى ٢٤ × ٢٨. عمق المبنى ٣٢ متر',
  'عمارة٢٤×٢٨ م، ٤ أدوار.\n\nغرفة نوم.\n\nعرض المبنى ٢٦ م',
]) assert.throws(()=>apartmentFromBrief(txt),e=>e.code==='LOCAL_APARTMENT_UNSUPPORTED'&&/[ء-ي]/.test(e.message),txt);
for(const txt of ['مستودع 120×80','فيلا من دورين','مدرسة من 3 أدوار']) assert.equal(apartmentFromBrief(txt),null);

const cases=[
  ['riyadh-apartment-ar.txt',20,25,3,'N'],
  ['riyadh-apartment-24x28-ar.txt',24,28,4,'N'],
  ['riyadh-apartment-courtyard-ar.txt',20,25,3,'N'],
  ['saudi-apartment-west-ar.txt',24,28,3,'W']
];
for(const [file,w,d,n,entrance] of cases) {
  const text=readFileSync(new URL('../fixtures/briefs/'+file,import.meta.url),'utf8');
  const model=apartmentFromBrief(text);
  validate(model,w,d,n); assert.equal(model.meta.acs_apartment.street_edge,entrance);
  assert.equal(model.meta.acs_apartment.brief,text,'source brief remains distinguishable from the authored geometry');
}
const revisionBase=apartmentFromBrief('عمارة سكنية ٢٤×٢٨ م من ٤ أدوار، شقتان في كل دور بإجمالي ٨ شقق');
const revisionSource=JSON.stringify(revisionBase);
for(const [direction,edge] of Object.entries({الشمال:'N',الشرق:'E',الجنوب:'S',الغرب:'W'})) {
  for(const court of [false,true]) {
    const request='خل المدخل من '+direction+(court?' وأضف فناء مركزي مفتوح للسماء بأبعاد صافية ٤×٥ م':'');
    const changed=apartmentFromRevision(request,revisionBase);
    validate(changed,24,28,4); assert.equal(changed.meta.acs_apartment.street_edge,edge);
    assert.equal(changed.meta.acs_apartment.last_revision,request);
    if(court) {
      assert.deepEqual(changed.meta.acs_apartment.courtyard.rect_m,[10,11.5,4,5]);
      const [roofed,,reason]=withDefaultRoof(changed); assert.equal(reason,null);
      assert.equal(changed.meta.acs_apartment.courtyard.size_source,'client_stated');
      // Every roof edge stretch with no deck beyond it (the courtyard opening and the
      // facade alike) carries the 0.9 m parapet, as a whole-edge wall or a span; none
      // crosses a neighbouring deck, and every deck keeps its source rectangle.
      const decks=roofed.floors[roofed.levels.at(-1).template].rooms;
      const top=changed.floors[changed.levels.at(-1).template].rooms;
      assert.deepEqual(decks.map(deck=>deck.rect),top.filter(room=>room.role!=='balcony').map(room=>room.rect),'one deck per indoor top-floor room, no slivers; a balcony is open to the sky');
      for(const deck of decks) {
        assert.deepEqual(deck.roof_provenance.parapet_gaps,[],'no unguarded roof edge: '+deck.id);
        assert.equal(deck.wall_h,0.9);
        const [x,z,w,d]=deck.rect;
        for(const edge of ['N','S','W','E']) {
          const length=['N','S'].includes(edge)?w:d;
          for(const f of [.031,.061,.293,.517,.739,.947,.969]) {
            const point={N:[x+w*f,z-.02],S:[x+w*f,z+d+.02],W:[x-.02,z+d*f],E:[x+w+.02,z+d*f]}[edge];
            const open=!decks.some(other=>other!==deck&&contains(other,point));
            const guarded=deck.walls.includes(edge)||(deck.parapet_spans||[]).some(span=>span.edge===edge&&span.start_m<=f*length&&f*length<=span.end_m);
            assert.equal(guarded,open,'parapet follows the open roof edge: '+deck.id+'/'+edge+'@'+f);
          }
        }
      }
      // The architectural compiler declares the opening and pierces every slab and the roof.
      const arch=compileArchitecture(roofed), clearCourt=changed.meta.acs_apartment.courtyard.rect_m;
      const courtVoids=arch.voids.filter(v=>v.void_type==='COURTYARD');
      assert.deepEqual(courtVoids.map(v=>[v.level_index,v.rect,v.size_source,v.open_to_sky]),
        roofed.levels.map(l=>[l.index,clearCourt,'client_stated',true]));
      for(const element of [...arch.slabs,...arch.roofs]) {
        assert.equal(element.outline_basis,'bounding_box_minus_declared_voids');
        assert.ok(element.pieces.every(piece=>!overlaps(piece,clearCourt)),'slab or roof piece over the courtyard: '+element.id);
        assert.ok(near(element.pieces.reduce((a,p)=>a+p[2]*p[3],0),element.outline[2]*element.outline[3]-clearCourt[2]*clearCourt[3]));
      }
      const [detailed,,detailReason]=withContextDetails(roofed); assert.equal(detailReason,null);
      for(const level of detailed.levels) {
        const rooms=detailed.floors[level.template].rooms, clear=changed.meta.acs_apartment.courtyard.rect_m;
        assert.ok(rooms.every(room=>!overlaps(room.rect,clear)),'the actual generated roof/context must leave the courtyard open');
        const plate=pqPlateRect(rooms.map(room=>room.rect),[0,0,24,28]);
        assert.ok(plate.valid && plate.rectangles.length>1);
        assert.ok(plate.rectangles.every(rect=>!overlaps(rect,clear)),'the shipped slab union may not bridge the courtyard');
        for(const fx of [.05,.5,.95])for(const fz of [.05,.5,.95]) {
          const point=[clear[0]+clear[2]*fx,clear[1]+clear[3]*fz];
          assert.ok(!plate.rectangles.some(rect=>contains({rect},point)),'clear sky above each point in the courtyard');
        }
      }
      for(const connection of stairConnections(detailed)) {
        assert.ok(!overlaps(connection.opening,changed.meta.acs_apartment.courtyard.rect_m));
        assert.ok(!overlaps(connection.arrival,changed.meta.acs_apartment.courtyard.rect_m));
      }
      const noCourt=apartmentFromRevision('شيل الفناء',changed);
      const originalDirection=apartmentFromRevision('خل المدخل من '+direction,revisionBase);
      assert.deepEqual(noCourt.floors,originalDirection.floors,'removing a court restores the selected orientation without losing the source');
    }
  }
}
validate(apartmentFromBrief('عمارة سكنية ٢٠×٢٥ م من٣ أدوار، مدخل المبنى من الغرب'),20,25,3);
const lowCourt=apartmentFromBrief('عمارة سكنية٢٠×٢٥ م من٣ أدوار بارتفاع الدور٢٫٨ م، فناء مركزي مفتوح');
validate(lowCourt,20,25,3);
for(const request of [
  'خل المدخل من الجنوب واحذف غرفة نوم', 'خل المدخل من الجنوب وأضف دوراً خامساً',
  'خل المدخل من الجنوب وحافظ على جهة غرف النوم', 'خل المدخل من الجنوب مع بقاء الغرف في مواقعها',
  'خل وسط العمارة فناء مفتوح للسماء، مع المحافظة على جميع الجدران الحالية',
  'فناء وحافظ على أبعاد جميع الغرف', 'فناء وأبغى خمسة أدوار', 'خل المدخل في يمين الواجهة الشمالية', 'انقل السلم'
]) assert.throws(()=>apartmentFromRevision(request,revisionBase),error=>error.code==='LOCAL_APARTMENT_UNSUPPORTED',request);
const roofedBase=withDefaultRoof(revisionBase)[0];
const roofRevision=apartmentFromRevision('خل المدخل من الجنوب',roofedBase);
assert.ok(carryAutoRoof(roofedBase,roofRevision).levels.some(level=>level.kind==='roof'),'normal automatic roof preference remains usable');
const editedRoof=structuredClone(roofedBase), roofLevel=editedRoof.levels.find(level=>level.kind==='roof');
editedRoof.floors[roofLevel.template].rooms[0].objects=[{id:'owner_roof_bench',kind:'box',x:1,z:1,w:1,d:.4,h:.4,rot:0}];
const editedSource=JSON.stringify(editedRoof);
assert.throws(()=>apartmentFromRevision('خل المدخل من الجنوب',editedRoof),error=>error.code==='LOCAL_APARTMENT_UNSUPPORTED','manual roof descendants must not be discarded behind level.auto');
assert.equal(JSON.stringify(editedRoof),editedSource);
for(const [field,value] of Object.entries({
  mep:{systems:[{id:'owner_hvac',type:'HVAC',source:'engineer'}],equipment:[{id:'owner_ahu',type:'air_handling_unit',system_id:'owner_hvac',level:0,position:{x:2,y:0,z:2},dimensions:{w:1,d:1,h:1},source:'engineer'}]},
  structural:{columns:[{id:'owner_column',level:0,rect:[1,1,.4,.4],source:'engineer'}]},
  fire_life_safety:{routes:[{id:'owner_exit_route',level:0,points:[[1,1],[1,3]]}]},
  slab_t:.24
})) {
  const authored=structuredClone(roofedBase);authored[field]=value;
  const before=JSON.stringify(authored);
  assert.throws(()=>apartmentFromRevision('خل المدخل من الجنوب',authored),error=>error.code==='LOCAL_APARTMENT_UNSUPPORTED',
    'regeneration must reject and preserve authored '+field);
  assert.equal(JSON.stringify(authored),before);
}
const annotated=structuredClone(revisionBase);annotated.meta.owner_note='مراجعة توزيع المدخل';
assert.equal(apartmentFromRevision('خل المدخل من الجنوب',annotated).meta.owner_note,annotated.meta.owner_note,
  'unrelated user metadata survives a supported revision');
assert.equal(JSON.stringify(revisionBase),revisionSource,'revision or failed requests may not mutate the source');

// Physical object placement follows the same rigid turn as the walls. Generate
// the matching pre-turn dimensions independently; inspect world centres and
// orientations rather than trusting the requested street_edge label.
const northModel=apartmentFromBrief('عمارة سكنية٢٨×٢٤ م من٣ أدوار، المدخل شمالي');
const westModel=apartmentFromBrief('عمارة سكنية٢٤×٢٨ م من٣ أدوار، المدخل غربي');
for(const level of northModel.levels) {
  const actual=westModel.floors[level.template].rooms;
  for(const room of northModel.floors[level.template].rooms) for(const obj of room.objects||[]) {
    const rotatedRoom=actual.find(item=>item.id===room.id), rotated=rotatedRoom.objects.find(item=>item.id===obj.id);
    assert.deepEqual([rotated.w,rotated.d,rotated.h],[obj.w,obj.d,obj.h]);
    assert.ok(near(rotatedRoom.rect[0]+rotated.x,room.rect[1]+obj.z));
    assert.ok(near(rotatedRoom.rect[1]+rotated.z,28-room.rect[0]-obj.x));
    assert.equal(rotated.rot,((obj.rot||0)+270)%360);
  }
}
const exampleClaims=[
  {id:'left',rect:[0,0,4,4],doors:[{id:'left-door',edge:'E',offset:2.0,width:.9,height:2.1,material:'wood',acs_door_pair:{id:'pair',peer_room_id:'right'}}]},
  {id:'right',rect:[4,0,4,4],doors:[{id:'right-door',edge:'W',offset:2.001,width:.9,height:2.1,material:'wood',acs_door_pair:{id:'pair',peer_room_id:'left'}}]}
];
assert.equal(apartmentDoorPairs(exampleClaims).get(exampleClaims[0].doors[0]).primary,true);
for(const mutate of [r=>r[1].doors[0].offset=2.01,r=>r[1].doors[0].acs_door_pair.peer_room_id='other',
  r=>r[1].doors[0].height=2.3,r=>r[1].doors[0].swing='out',r=>r[1].rect[0]=4.05,
  r=>r[0].doors.push({...r[0].doors[0],id:'third'}),r=>delete r[1].doors[0].acs_door_pair]){
  const edited=structuredClone(exampleClaims);mutate(edited);
  assert.equal(apartmentDoorPairs(edited).size,0,'invalid imported claim cannot suppress a leaf');
}

// Saudi phrasing: floor counts that add the ground floor, listed floors, plot
// versus building, street width, number words and ambiguous decimals. Each was
// read silently as a different building before (agent 03-09 phrase set).
for(const [txt,w,d,n] of [
  ['عمارة سكنية ٢٤×٢٨ م، ثلاثة أدوار غير الأرضي، شقتين في كل دور',24,28,4],
  ['عمارة سكنية ٢٤×٢٨ م، ثلاث أدوار بدون الأرضي',24,28,4],
  ['عمارة سكنية ٢٤×٢٨ م، أرضي + دورين، شقتين بكل دور',24,28,3],
  ['عمارة سكنية ٢٤×٢٨ م، أرضي + ٣ أدوار',24,28,4],
  ['عمارة سكنية ٢٤×٢٨ م، أرضي وأول، شقتين بكل دور',24,28,2],
  ['عمارة سكنية ٢٤×٢٨ م، أرضي وأول وثاني وثالث، شقتين بكل دور',24,28,4],
  ['عمارة سكنية ٢٤×٢٨ م، عدد الأدوار أربعة، شقتين في كل دور',24,28,4],
  ['عمارة سكنية ٢٤×٢٨ م، ثلاث أدوار والأرضي، شقتين بكل دور',24,28,4],
  ['عمارة سكنية واجهتها ٢٢ متر وطولها ٢٦ متر، ثلاث أدوار، شقتين بكل دور',22,26,3],
  ['عمارة سكنية ٢٤×٢٨ على شارع عرضه ١٥ متر من الشمال، ثلاث أدوار',24,28,3],
  ['عمارة سكنية ٢٤×٢٨، أربع أدوار، كل دور فيه شقتين، والمجموع ثمان شقق',24,28,4]
]) validate(apartmentFromBrief(txt),w,d,n);
assert.equal(apartmentFromBrief('عمارة سكنية ٢٤×٢٨، ٣ أدوار، شقتين بكل دور، واجهتها جنوبية').meta.acs_apartment.street_edge,'S');
assert.equal(apartmentFromBrief('عمارة سكنية ٢٤×٢٨ على شارع عرضه ١٥ متر من الجنوب، ثلاث أدوار').meta.acs_apartment.street_edge,'S');
for(const txt of ['عمارة سكنية ٢٤×٢٨، ٣ أدوار، كل دور فيها شقتين','عمارة سكنية ٢٤×٢٨، أرضي وأول وثاني شقق، ومواقف أمامية','عمارة سكنية ٢٤×٢٨، عدد الأدوار ٣ شاملة الأرضي'])
  validate(apartmentFromBrief(txt),24,28,3);
for(const [txt,reason] of [
  ['عمارة سكنية على قطعة ٢٠×٣٠، ثلاث أدوار، شقتين في كل دور','الأرض'],
  ['أبغى عمارة سكنية في أرض صكها ٢٠ في ٣٠ متر، ثلاث أدوار','الأرض'],
  ['أبغى عمارة سكنية مقاسها عشرين في خمسة وعشرين متر، ثلاث أدوار، شقتين بكل دور','بالأرقام'],
  ['عمارة سكنية عرض المبنى 22,5 م وعمقه 26 م، 3 أدوار','بفاصلة'],
  ['عمارة سكنية ٢٤×٢٨ م، ثلاث أدوار فيها تسع شقق','9 شقق'],
  ['عمارة سكنية ٢٤×٢٨، ثلاث أدوار، شقتين في كل دور، والمجموع عشر شقق','10 شقق'],
  ['عمارة سكنية ٢٤×٢٨ م فيها ٤ شقق','4 شقق'],
  ['عمارة تجارية سكنية ٢٤×٢٨، الأرضي محلات وفوقه دورين شقق','تجاري'],
  ['عمارة سكنية ٢٤×٢٨، ٣ أدوار، الأرضي مواقف سيارات والشقق فوق','مواقف'],
  ['عمارة سكنية ٢٤×٢٨ م فيها ٤ شقق، ثلاث أدوار','4 شقق']
]) assert.throws(()=>apartmentFromBrief(txt),
  error=>error.code==='LOCAL_APARTMENT_UNSUPPORTED'&&error.message.includes(reason),txt);
for(const txt of ['عمارة سكنية ٢٤×٢٨، ٣ أدوار، بدون ملحق ولا منور','عمارة سكنية ٢٠×٢٥، أرضي ودورين وسطح، شقتين بكل دور'])
  assert.ok(apartmentFromBrief(txt),'an excluded or default-roof feature does not block the plan: '+txt);
// Missing building size or floors is asked, never filled from a prefilled default (owner decision 1).
for(const [txt,missing,phrase] of [
  ['أبغى عمارة سكنية',['width','depth','levels'],'كم عرض المبنى وعمقه بالمتر، وكم عدد أدواره شاملة الأرضي؟'],
  ['أبغى عمارة سكنية ٣ أدوار، شقتين بكل دور',['width','depth'],'كم عرض المبنى وعمقه'],
  ['أبغى عمارة سكنية عرضها ٢٤ متر، ٣ أدوار',['depth'],'كم عمق المبنى'],
  ['عمارة سكنية عمقها ٢٨ متر، أربعة أدوار',['width'],'كم عرض المبنى'],
  ['عمارة سكنية على قطعة ٢٠×٣٠، ثلاث أدوار، شقتين في كل دور',['width','depth'],'بعد الارتدادات'],
  ['عمارة سكنية ٢٤×٢٨ م فيها ٤ شقق',['levels'],'كم عدد الأدوار شاملة الأرضي']
]) assert.throws(()=>apartmentFromBrief(txt),error=>error.code==='LOCAL_APARTMENT_UNSUPPORTED'&&error.question===true&&
  JSON.stringify(error.missing)===JSON.stringify(missing)&&error.message.includes(phrase),txt);
// A refusal still comes before a question.
assert.throws(()=>apartmentFromBrief('عمارة سكنية لها قبو'),error=>!error.question&&error.message.includes('قبو'));
assert.throws(()=>apartmentFromBrief('عمارة سكنية ثمانية أدوار'),error=>!error.question&&error.message.includes('ستة أدوار'));
// Form values are the visitor's own: they complete a brief, a disagreement is asked.
validate(apartmentFromBrief('عمارة سكنية، شقتين في كل دور',{width:'20',depth:'25',levels:'3'}),20,25,3);
for(const blank of [{},{width:'',depth:'',levels:''},{width:0,depth:null,levels:undefined}])
  assert.throws(()=>apartmentFromBrief('عمارة سكنية',blank),error=>error.question===true,'empty fields are not values');
// Text and field disagree: never settled silently. Every disagreement is offered; the visitor's pick is used.
assert.throws(()=>apartmentFromBrief('عمارة سكنية ٢٠×٢٥ م، ٣ أدوار',{width:30,levels:4}),error=>error.question===true&&
  JSON.stringify(error.conflicts.map(c=>[c.key,c.text,c.form]))===JSON.stringify([['width',20,30],['levels',3,4]])&&error.message.includes('في الوصف 20 م، وفي الحقل 30 م'));
let picked=apartmentFromBrief('عمارة سكنية ٢٤×٢٨ م، ٣ أدوار',{levels:4,prefer:{levels:'form'}});
validate(picked,24,28,4);
assert.match(apartmentConfirmation(picked).rows.find(row=>row.key==='levels').note,/اخترتَه حين اختلف الوصف عن الحقل/);
validate(apartmentFromBrief('عمارة سكنية ٢٤×٢٨ م، ٣ أدوار',{levels:4,prefer:{levels:'text'}}),24,28,3);
assert.throws(()=>apartmentFromBrief('عمارة سكنية ٢٤×٢٨ م، ٣ أدوار',{levels:4,prefer:{levels:'other'}}),error=>error.conflicts?.length===1,'only text or form is a pick');
assert.throws(()=>apartmentFromBrief('عمارة سكنية على أرض ٢٥×٣٠ م، والمبنى ٢٠×٢٥ م، ثلاث أدوار',{plotWidth:26,plotDepth:30}),
  error=>JSON.stringify(error.conflicts.map(c=>[c.key,c.text,c.form]))===JSON.stringify([['plot','25 × 30','26 × 30']]));
assert.deepEqual(apartmentFromBrief('عمارة سكنية على أرض ٢٥×٣٠ م، والمبنى ٢٠×٢٥ م، ثلاث أدوار',{plotWidth:26,plotDepth:30,prefer:{plot:'form'}})
  .meta.acs_apartment.understanding.plot,{w:26,d:30,source:'form'});
// Round 2 phrasing (independent check): ground floor added, and the deed is the plot.
for(const txt of ['عمارة سكنية ٢٤×٢٨ م، ثلاثة أدوار بالإضافة للأرضي، شقتين في كل دور','عمارة سكنية ٢٤×٢٨ م مكونة من ٣ أدوار والأرضي، شقتين في كل دور',
  'عمارة سكنية ٢٤×٢٨ م، ثلاثة أدوار علاوة على الدور الأرضي'])
  validate(apartmentFromBrief(txt),24,28,4);
// After a verb or a preposition two are «شقتين» and «دورين», not «شقتان» and «دوران».
assert.throws(()=>apartmentFromBrief('عمارة سكنية ٢٠×٢٥ م، دورين، بإجمالي شقتين'),error=>error.message.startsWith('ذكرت شقتين في المجموع')&&error.message.includes('(4 شقق في دورين)'));
assert.throws(()=>apartmentFromBrief('عمارة سكنية ٢٠×٢٥ م، بإجمالي شقتين'),error=>error.message.includes(' ذكرت شقتين، والمسودة'));
assert.throws(()=>apartmentFromBrief('عمارة سكنية، الصك ٢٠×٣٠ م، ثلاث أدوار'),error=>error.question===true&&error.message.includes('ذكرت الأرض فقط'));
validate(apartmentFromBrief('عمارة سكنية، الصك ٢٥×٣٠ م، ثلاث أدوار',{width:20,depth:25}),20,25,3);
// Requests the local generator cannot honour are listed before drawing, never dropped (owner, round 2).
const listed=apartmentFromBrief('عمارة سكنية ٢٤×٢٨، ٣ أدوار، شقتين في كل دور، كل شقة فيها أربع غرف نوم ومجلس حريم، مع منور وملحق علوي وغرفة خادمة');
validate(listed,24,28,3);
assert.deepEqual(listed.meta.acs_apartment.understanding.not_drawn.map(item=>item.key),['bedrooms','lightwell','annex','ladies_majlis','staff_room']);
const listedCard=apartmentConfirmation(listed);
assert.equal(listedCard.notDrawn.length,5);assert.match(listedCard.notDrawn[0],/طلبت 4، وترسم المسودة المجانية 3/);
assert.ok(listed.meta.acs_apartment.assumptions.some(line=>line.startsWith('لم ترسمه المسودة المجانية بعد: ')));
for(const txt of ['عمارة سكنية ٢٤×٢٨، ٣ أدوار، شقتين بكل دور، كل شقة غرفتين نوم','عمارة سكنية ٢٤×٢٨، ٣ أدوار، أربع غرف نوم'])
  assert.deepEqual(apartmentFromBrief(txt).meta.acs_apartment.understanding.not_drawn.map(item=>item.key),['bedrooms'],txt);
for(const txt of ['عمارة سكنية ٢٤×٢٨، ٣ أدوار، بدون ملحق ولا منور ولا مجلس حريم','عمارة سكنية ٢٤×٢٨، ٣ أدوار، كل شقة ثلاث غرف نوم'])
  assert.deepEqual(apartmentFromBrief(txt).meta.acs_apartment.understanding.not_drawn,[],txt);
// Live QA 2026-12-10: the land and the building in one brief, with the street's width after
// where it runs, is read as the land, the building and a street, not as two building widths.
const landAndBuilding=apartmentFromBrief('عمارة سكنية على أرض 24 × 30 متر. عرض المبنى 20 م وعمقه 24 م. ثلاثة أدوار، شقتان في كل دور. الشارع جنوب الأرض بعرض 15 متر. الارتداد الأمامي 4 متر والخلفي 2 متر والجانبي 2 متر.');
validate(landAndBuilding,20,24,3);
assert.equal(landAndBuilding.meta.acs_apartment.street_edge,'S');
assert.equal(apartmentConfirmation(landAndBuilding).rows.find(row=>row.key==='plot').value,'24 × 30 م');
validate(apartmentFromBrief('عمارة سكنية، الشارع الرئيسي بعرض 20 م وعرض المبنى 18 م وعمقه 22 م، ثلاثة أدوار'),18,22,3);
assert.throws(()=>apartmentFromBrief('عمارة سكنية عرض المبنى 20 م وعرض المبنى 18 م، ثلاثة أدوار'),/متعارضة/);
// Live QA 2026-12-10: a flat's bathroom count other than the three drawn is named before drawing.
const qaFlat=apartmentFromBrief('عمارة سكنية عرض المبنى 20 م وعمقه 24 م، من 3 أدوار، شقتان في كل دور. كل شقة فيها مجلس وصالة ومطبخ و3 غرف نوم وحمامان، مع درج ومصعد مشتركين. المقاسات صافية من الداخل.');
assert.deepEqual(apartmentConfirmation(qaFlat).notDrawn,['دورات المياه: طلبت 2 في كل شقة، وترسم المسودة المجانية 3: دورة مياه الضيوف وحمام مشترك وحمام الجناح']);
assert.equal(qaFlat.floors.level_1.rooms.filter(r=>r.role==='bathroom').length,6,'three in each of the two flats, as said');
assert.deepEqual(apartmentFromBrief('عمارة سكنية ٢٤×٢٨، ٣ أدوار، كل شقة فيها ثلاث غرف نوم و4 حمامات').meta.acs_apartment.understanding.not_drawn.map(item=>item.key),['bathrooms']);
for(const txt of ['عمارة سكنية ٢٤×٢٨، ٣ أدوار، كل شقة فيها ثلاث غرف نوم وثلاث دورات مياه','عمارة سكنية ٢٤×٢٨، ٣ أدوار، كل شقة: غرفة نوم رئيسية بحمامها وغرفتا نوم وحمامان'])
  assert.ok(!apartmentFromBrief(txt).meta.acs_apartment.understanding.not_drawn.some(item=>item.key==='bathrooms'),txt);
// Round 3: elevator, usable roof and separate entrances are listed, and any recognised
// requirement word the local plan does not represent is reported as not applied.
for(const [txt,keys] of [
  // Since the draft draws a building with no lift (visitor check 2026-12-29) nothing of it is left to list.
  ['عمارة سكنية ٢٤×٢٨، ٣ أدوار، بدون مصعد',[]],
  ['عمارة سكنية ٢٤×٢٨، ٣ أدوار، مصعدين',['two_elevators']],
  ['عمارة سكنية ٢٤×٢٨، ٣ أدوار، سطح مستخدم',['usable_roof']],
  ['عمارة سكنية ٢٤×٢٨، ٣ أدوار، مدخل منفصل لكل شقة',['separate_entrances']],
  ['عمارة سكنية ٢٤×٢٨، ٣ أدوار، ومواقف أمامية وارتداد ٣ م',['unmapped']],
  ['عمارة سكنية ٢٤×٢٨، ٣ أدوار، بدون مواقف',[]]
]) assert.deepEqual(apartmentFromBrief(txt).meta.acs_apartment.understanding.not_drawn.map(item=>item.key),keys,txt);
assert.match(apartmentConfirmation(apartmentFromBrief('عمارة سكنية ٢٤×٢٨، ٣ أدوار، ومواقف أمامية وارتداد ٣ م')).notDrawn[0],/لم يُطبَّق: مواقف السيارات، الارتدادات/);
// Review 51: the Saudi forms rule the lift out as «بدون مصعد» does, and none is drawn (visitor check 2026-12-29).
for(const said of ['ما أبي مصعد','ما أبغى مصعد','ما نبغى مصعد','مانبي مصعد','ما نحتاج مصعد','مافي مصعد','مو لازم مصعد','المصعد مو لازم','المصعد غير مطلوب','لا مصعد'])
  assert.equal(liftWords(apartmentFromBrief('عمارة سكنية ٢٤×٢٨، ٣ أدوار، '+said)),0,said);
for(const said of ['مع مصعد','والفيلا مع مصعد'])
  assert.deepEqual(apartmentFromBrief('عمارة سكنية ٢٤×٢٨، ٣ أدوار، '+said).meta.acs_apartment.understanding.not_drawn,[],said);
assert.throws(()=>apartmentFromRevision('خل المدخل من الجنوب والمواقف قدام',apartmentFromBrief('عمارة سكنية ٢٤×٢٨، ٣ أدوار')),
  error=>error.message.includes('مواقف السيارات'),'a revision cannot drop an unmapped request');
// Round 4 (Buraidah brief): roof rooms and structures are listed, and a land size in the text is shown.
const buraidah=apartmentFromBrief('عمارة سكنية في بريدة ٢٤×٢٨، ثلاث أدوار مع الأرضي، شقتين في كل دور، وغرفة غسيل على السطح وغرفة سائق على السطح وخزان علوي ومظلة');
assert.deepEqual(buraidah.meta.acs_apartment.understanding.not_drawn.map(item=>item.key),['roof_structures']);
assert.match(apartmentConfirmation(buraidah).notDrawn[0],/^على السطح: غرفة غسيل، غرفة سائق، خزان علوي، مظلة/);
assert.deepEqual(apartmentFromBrief('عمارة سكنية ٢٤×٢٨، ثلاث أدوار، غرفة سائق وخزان أرضي').meta.acs_apartment.understanding.not_drawn.map(item=>item.key),
  ['staff_room','unmapped'],'rooms and tanks elsewhere keep their own rows');
assert.throws(()=>apartmentFromRevision('خل المدخل من الجنوب وغرفة غسيل على السطح',apartmentFromBrief('عمارة سكنية ٢٤×٢٨، ٣ أدوار')),error=>error.message.includes('غرفة غسيل'));
for(const [txt,form,value] of [
  ['عمارة سكنية عرض الأرض ٢٥ م وعمق الأرض ٣٠ م، والمبنى ٢٠×٢٥، ثلاث أدوار',{},'25 × 30 م'],
  ['عمارة سكنية، الأرض عرضها ٢٥ وطولها ٣٠، عرض المبنى ٢٠ م وعمقه ٢٥ م، ثلاث أدوار',{},'25 × 30 م'],
  ['عمارة سكنية مساحة الأرض ٧٥٠ م²، عرض المبنى ٢٠ م وعمقه ٢٥ م، ثلاث أدوار',{},'مساحتها 750 م²'],
  ['عمارة سكنية مساحة الأرض ٧٥٠ م²، ثلاث أدوار',{width:20,depth:25,plotWidth:25,plotDepth:30},'25 × 30 م']
]) {
  const model=apartmentFromBrief(txt,form);validate(model,20,25,3);
  assert.equal(apartmentConfirmation(model).rows.find(row=>row.key==='plot')?.value,value,txt);
}
// «ثلاث أدوار مع الأرضي» states the ground floor: not an assumption.
const withGround=Object.fromEntries(apartmentConfirmation(apartmentFromBrief('عمارة سكنية ٢٤×٢٨، ثلاث أدوار مع الأرضي، شقتين في كل دور')).rows.map(row=>[row.key,row]));
assert.equal(withGround.levels.note,'شاملة الأرضي كما ذكرت');assert.equal(withGround.levels.assumed,false);assert.equal(withGround.levels.value,'3 أدوار: الأرضي ودوران فوقه');
assert.equal(apartmentFromBrief('عمارة سكنية ٢٤×٢٨، ثلاثة أدوار شاملة للأرضي').meta.acs_apartment.understanding.levels.ground,'stated_inclusive');
assert.throws(()=>apartmentFromRevision('خل المدخل من الجنوب ومنور في النص',apartmentFromBrief('عمارة سكنية ٢٤×٢٨، ٣ أدوار')),
  error=>error.message.includes('منور'),'a revision has no card, so it still refuses');
// Plot and building are separate (owner decision 3): plot 25×30 with building 20×25 draws 20×25.
for(const [txt,form] of [
  ['عمارة سكنية على أرض ٢٥×٣٠ م، والمبنى ٢٠×٢٥ م، ثلاث أدوار',{}],
  ['عندي قطعة أرض ٢٥×٣٠ م، أبغى عليها عمارة سكنية أبعادها ٢٠×٢٥، ثلاث أدوار',{}],
  ['عمارة سكنية على قطعة ٢٥×٣٠، ثلاث أدوار',{width:20,depth:25}],
  ['عمارة سكنية، ثلاث أدوار',{width:20,depth:25,plotWidth:25,plotDepth:30}]
]) {
  const model=apartmentFromBrief(txt,form);validate(model,20,25,3);
  assert.deepEqual(model.meta.acs_apartment.understanding.plot,{w:25,d:30,source:form.plotWidth?'form':'text'},txt);
  assert.deepEqual(apartmentConfirmation(model).rows.find(row=>row.key==='plot').value,'25 × 30 م',txt);
}
assert.throws(()=>apartmentFromBrief('عمارة سكنية، ثلاث أدوار',{width:26,depth:25,plotWidth:25,plotDepth:30}),error=>error.message.includes('أكبر من الأرض'));
// The confirmation card says how the ground floor was counted and marks every assumption.
const cardOf=(txt,form)=>Object.fromEntries(apartmentConfirmation(apartmentFromBrief(txt,form)).rows.map(row=>[row.key,row]));
let card=cardOf('عمارة سكنية ٢٤×٢٨ م، ثلاثة أدوار غير الأرضي، شقتين في كل دور');
assert.equal(card.levels.value,'4 أدوار: الأرضي و3 أدوار فوقه');assert.equal(card.levels.note,'أضفنا الأرضي إلى العدد الذي ذكرته');assert.equal(card.levels.assumed,false);
assert.equal(card.building.value,'عرض 24 م × عمق 28 م');assert.equal(card.plot,undefined);
assert.equal(card.units.assumed,false);assert.equal(card.entrance.assumed,true);assert.equal(card.entrance.value,'من الشمال');assert.equal(card.courtyard.value,'لا يوجد');
card=cardOf('أبغى عمارة سكنية، عرض المبنى ٢٠ متر وعمقه ٢٥ متر، ثلاثة أدوار، والمدخل جنوبي، وبوسطها فناء مفتوح');
assert.equal(card.levels.assumed,true,'a count that does not mention the ground floor is read as including it, and says so');
assert.equal(card.entrance.assumed,false);assert.equal(card.entrance.value,'من الجنوب');
assert.equal(card.units.assumed,true);assert.equal(card.courtyard.assumed,true);assert.equal(card.courtyard.value,'فناء مفتوح للسماء 4 × 5 م');
card=cardOf('عمارة سكنية، شقتين في كل دور',{width:20,depth:25,levels:2});
assert.equal(card.levels.note,'من حقل عدد الأدوار (شاملة الأرضي)');assert.equal(card.building.note,'من الحقول');assert.equal(card.levels.value,'دوران: الأرضي ودور واحد فوقه');
assert.equal(apartmentConfirmation(apartmentSample()),null,'the shipped sample is not a confirmed brief');
// Reference case 4 wording, and Saudi imperatives that must not be dropped from a revision.
const saudiBase=apartmentFromBrief('عمارة سكنية مقاس المبنى ٢٢ في ٢٦ متر، أرضي ودورين، كل دور فيه شقتين');
const east=apartmentFromRevision('غيّر المدخل وخله من الشرق',saudiBase);
validate(east,22,26,3);assert.equal(east.meta.acs_apartment.street_edge,'E');
assert.ok(!east.meta.acs_apartment.assumptions.some(line=>line.startsWith('لم تحدد جهة المدخل')),'a chosen entrance is no longer an assumption');
for(const request of ['خل المدخل من الجنوب وزيد دور','خل المدخل جنوبي وضيف دور ثالث فوق','خل المدخل من الجنوب ونقص شقة'])
  assert.throws(()=>apartmentFromRevision(request,saudiBase),error=>error.code==='LOCAL_APARTMENT_UNSUPPORTED'&&error.message.includes('افصل'),request);
// Launch round 3, L3-3: a 20 × 25 m plot. The question's example was the plot itself, a
// building that fits the default setbacks (16 × 20) was refused with a template range, and
// a building equal to the plot was drawn with no word about setbacks.
{
  const brief='أبغى عمارة سكنية في الرياض على أرض 20 في 25 متر، ثلاثة أدوار، في كل دور شقتين، كل شقة فيها 3 غرف نوم وصالة ومطبخ و3 حمامات، والشارع من الجنوب';
  const latin=/[A-Za-z]/;
  // Review 2026-12-09: the smaller-setbacks way on carries the smallest size this layout
  // draws inside the land, to approve in one tap; «فهمنا» then flags the setbacks.
  assert.throws(()=>apartmentFromBrief(brief),error=>error.question===true&&error.designer===true&&
    JSON.stringify(error.proposal)===JSON.stringify({width:18,depth:22,smaller_setbacks:true})&&
    error.message.includes('اعتمد مبنى 18 × 22 م، أصغر ما يرسمه المولّد على جهازك بما طلبت')&&
    JSON.stringify(error.missing)===JSON.stringify(['width','depth'])&&
    !/٢٠ م وعمقه ٢٥ م|20 م وعمقه 25 م/.test(error.message)&&error.message.includes('16 × 20 م')&&
    error.message.includes('3 م من جهة الشارع')&&error.message.includes('المصمم بالذكاء الاصطناعي')&&!latin.test(error.message),
    'the plot is not offered as the building; what the setbacks leave is said, and the way on');
  assert.throws(()=>apartmentFromBrief(brief,{width:16,depth:20}),error=>error.code==='LOCAL_APARTMENT_UNSUPPORTED'&&!error.question&&
    error.designer===true&&error.message.includes('16 × 20 م')&&error.message.includes('المصمم بالذكاء الاصطناعي')&&
    !error.message.includes('أدخل أبعاد المبنى الخارجية')&&!latin.test(error.message),'a size this layout cannot draw is said plainly, not as a field error');
  const whole=apartmentFromBrief(brief,{width:20,depth:25});
  const row=apartmentConfirmation(whole).rows.find(item=>item.key==='setbacks');
  assert.ok(row&&row.warn===true&&row.value.includes('يغطي الأرض كلها')&&row.note.includes('16 × 20 م'),'a building equal to the plot is flagged on «فهمنا»');
  assert.equal(apartmentConfirmation(whole).warned,1);
  assert.ok(whole.meta.acs_apartment.assumptions.some(line=>line.startsWith('الارتدادات: ')),'and kept with the drawing');
  // Review 2026-12-08 (FM-6): a 20 × 30 m plot was refused with no way on that fits. The
  // refusal says what the land leaves, what this layout needs and what is short, then the
  // nearest ways on: the smallest larger land, smaller setbacks, the AI designer (a villa too).
  const plot2030='عمارة سكنية على قطعة ٢٠×٣٠، ثلاث أدوار، شقتين في كل دور';
  assert.throws(()=>apartmentFromBrief(plot2030),error=>error.question===true&&error.designer===true&&error.proposal?.smaller_setbacks===true&&
    error.message.includes('مساحة بناء نحو 16 × 24.37 م')&&error.message.includes('لا يقل مقاسها عن 18 × 22 م، فينقص العرض 2 م.')&&
    error.message.includes('أقرب الحلول: أرض 22 × 30 م أو أكبر؛')&&error.message.includes('ارتدادات أصغر إن سمحت بها البلدية')&&
    error.message.includes('أو فيلا على هذه الأرض')&&!latin.test(error.message),'the 20 × 30 refusal says what is short and the nearest ways on');
  assert.throws(()=>apartmentFromBrief(plot2030.replace('٢٠×٣٠','٢٢×٣٠')),error=>error.question===true&&!error.designer&&error.proposal?.width===18,
    'and the land it names is one this layout draws on');
  assert.throws(()=>apartmentFromBrief(plot2030.replace('٢٠×٣٠','٢١.٥×٣٠')),error=>error.designer===true,'the land it names is the smallest');
  assert.throws(()=>apartmentFromBrief(brief),error=>error.message.includes('فينقص العرض 2 م والعمق 2 م.')&&error.message.includes('أرض 22 × 28 م أو أكبر'));
  // The approved smaller-setbacks size is drawn and flagged on «فهمنا» before drawing.
  const tapped=apartmentConfirmation(apartmentFromBrief(brief,{width:18,depth:22})).rows.find(item=>item.key==='setbacks');
  assert.ok(tapped.warn&&tapped.value.includes('أكبر مما تتركه الارتدادات'),'the smaller setbacks are said before drawing');
  // A land too small even for the smallest building has no size to approve.
  assert.throws(()=>apartmentFromBrief('عمارة سكنية على أرض ١٦×٢٠ م، ثلاث أدوار'),error=>error.question===true&&error.designer===true&&!error.proposal);
  // Review 2026-12-09: a courtyard that does not fit the building asked for was refused on the
  // status line with no size and nothing about the rest. It is a question with the smallest
  // building that holds it inside the land, and what the draft cannot apply (the stair) is named.
  {
    const courtBrief='عمارة سكنية ثلاثة أدوار، شقتين بكل دور، حوش في الوسط، والدرج في جهة الشرق';
    const form={width:18,depth:22,levels:3,plotWidth:22,plotDepth:28};
    let asked;
    assert.throws(()=>apartmentFromBrief(courtBrief,form),error=>{asked=error;return error.question===true&&!error.designer&&
      error.message.includes('لا يتسعان مع غرف الشقتين في مبنى 18 × 22 م')&&error.message.includes('(مقاس افتراضي لأنك لم تحدده)')&&
      error.message.includes('وهو داخل أرضك: اعتمده، أو احذف الفناء من الوصف لنرسم 18 × 22 م بلا فناء.')&&
      error.message.includes('موقع الدرج: طلبت الجهة الشرقية')&&!latin.test(error.message);});
    assert.deepEqual(asked.proposal,{width:18,depth:23.5});
    const drawn=apartmentFromBrief(courtBrief,{...form,...asked.proposal});validate(drawn,18,23.5,3);
    assert.ok(drawn.meta.acs_apartment.courtyard,'the approved size draws the courtyard');
    assert.equal(apartmentConfirmation(drawn).notDrawn.length,1,'and still lists the stair it cannot move');
    // Too large for the land: the way on is the building without it, or the AI designer.
    assert.throws(()=>apartmentFromBrief(courtBrief,{...form,plotWidth:18,plotDepth:22}),error=>error.question===true&&error.designer===true&&
      !error.proposal&&error.message.includes('ولا يتسع له مبنى داخل أرضك'));
    // A size written in the description: the approved size in the fields wins without a second question.
    const textCourt='عمارة سكنية ١٨×٢٢ م ثلاثة أدوار، شقتين بكل دور، فناء في الوسط ٥×٦ م';
    assert.throws(()=>apartmentFromBrief(textCourt),error=>JSON.stringify(error.proposal)===JSON.stringify({width:19,depth:24.5})&&
      error.message.startsWith('الفناء المفتوح للسماء 5 × 6 م وممره'));
    validate(apartmentFromBrief(textCourt,{width:19,depth:24.5,prefer:{width:'form',depth:'form'}}),19,24.5,3);
    // The description-only studio is told what to write, never pointed to a field.
    assert.throws(()=>apartmentFromBrief(textCourt,{},{fields:false}),error=>error.message.includes('اكتب في الوصف «عرض المبنى 19 م وعمقه 24.5 م»'));
  }
  // A plot that leaves room: a size to approve in one tap, inside the setbacks and coverage.
  const land='عمارة سكنية على أرض ٢٥×٣٠ م، ثلاث أدوار';
  let proposal;
  assert.throws(()=>apartmentFromBrief(land),error=>{proposal=error.proposal;return error.question===true&&!error.designer&&
    error.message.includes('نقترح مبنى '+proposal.width+' × '+proposal.depth+' م')&&error.message.includes('نسبة بناء 65٪')&&!latin.test(error.message);});
  assert.deepEqual(proposal,{width:21,depth:23});
  const approved=apartmentFromBrief(land,proposal);validate(approved,21,23,3);
  const fits=apartmentConfirmation(approved).rows.find(item=>item.key==='setbacks');
  assert.ok(fits&&fits.warn===false&&fits.value.includes('ضمن المساحة'),'the approved size sits inside the default setbacks');
  assert.ok(!approved.meta.acs_apartment.assumptions.some(line=>line.startsWith('الارتدادات: ')));
  // A large plot: the largest size this layout draws, said as such.
  assert.throws(()=>apartmentFromBrief('عمارة سكنية على أرض ٤٠×٥٠ م، ثلاث أدوار'),error=>error.question===true&&
    JSON.stringify(error.proposal)===JSON.stringify({width:32,depth:36})&&error.message.includes('أكبر ما يرسمه'));
  // A building larger than what the setbacks leave, but inside the plot: drawn as asked, flagged.
  const tight=apartmentConfirmation(apartmentFromBrief('عمارة سكنية على أرض ٢٥×٣٠ م، ثلاث أدوار',{width:24,depth:28})).rows.find(item=>item.key==='setbacks');
  assert.ok(tight.warn&&tight.value.includes('أكبر مما تتركه الارتدادات'));
  // The street side moves the front setback, and an entrance revision measures it again.
  const turned=apartmentFromRevision('خل المدخل من الشمال',whole);
  assert.ok(turned.meta.acs_apartment.assumptions.filter(line=>line.startsWith('الارتدادات: ')).length===1,'one current setback line after a revision');
}
{
  // FB-04 round 4 (F7), moved here from test_negation_parity.mjs, which runs with no node_modules
  // (CI job 2) and so cannot load this module: the guest draft asks what the quick generator asks
  // before it draws. A form count above the cap is asked about, never drawn; a floor ruled out
  // after a floor list is not drawn; what the brief leaves unclear is asked in the same words.
  const asks=(brief,form)=>{try{apartmentFromBrief(brief,form);}catch(e){if(e.question)return e.message;throw e;}return null;};
  const draws=(brief,form)=>apartmentFromBrief(brief,form).levels.length;
  const B='عمارة سكنية مبنى 24 × 28 م، ';
  assert.equal(asks(B+'بدون دور رابع',{levels:5}),'كتبتَ «بدون دور رابع»، وفهمنا منه 4 أدوار على الأكثر (الأرضي والأول '
    +'والثاني والثالث)، وفي حقل عدد الأدوار 5: كم عدد الأدوار المطلوب؟ صحّح الوصف أو الحقل قبل الرسم.');
  assert.equal(draws(B+'بدون دور رابع',{levels:4}),4);
  assert.equal(asks(B+'3 أدوار، بدون قبو ومصعد',{}),unclearQuestion(unclearItems(B+'3 أدوار، بدون قبو ومصعد')[0]));
  assert.equal(draws(B+'أرضي وأول وثاني، الدور الثالث مو لازم',{}),3);
  assert.equal(draws(B+'أرضي وأول، والثاني لا',{}),2);
  assert.equal(draws(B+'أرضي فقط',{}),1);
  assert.equal(draws(B+'دور واحد فقط',{}),1);
  // FB-04 round 5: an item with words of its own after it is asked about, in the same words.
  assert.equal(asks(B+'3 أدوار، بدون مسبح خاص',{}),unclearQuestion(unclearItems(B+'3 أدوار، بدون مسبح خاص')[0]));
}
{
  // Readiness FB-10: flats of four storeys or more (the ground counted) need a second, separate
  // stair, and the free draft draws one. «فهمنا» says so before drawing, with a warning tag;
  // three storeys need no second stair and show no such row.
  const escapeRow=txt=>apartmentConfirmation(apartmentFromBrief(txt)).rows.find(row=>row.key==='escape');
  // Night audit 2026-12-23 (D, F): a stair the building keeps under 1.20 m, and a building with no plot,
  // are said once each; a building that carries the stair, or a brief with a plot, says nothing of them.
  const said=(txt,key)=>apartmentConfirmation(apartmentFromBrief(txt)).rows.filter(row=>row.key===key).map(row=>row.value);
  const deep='عمارة سكنية عرض المبنى 20 م وعمقه 25 م ثلاثة أدوار', shallow='عمارة سكنية عرض المبنى 18 م وعمقه 22 م ثلاثة أدوار المدخل غربي';
  assert.deepEqual(said(deep,'narrow_stair'),[]);
  assert.match(said(shallow,'narrow_stair').join('|'),/^الدرج المشترك: رُسم بعرض 0\.91 م لكل قلبة، لأن أبعاد المبنى لا تتسع لدرج بعرض 1\.20 م[^|]*$/);
  assert.match(said(deep,'plot_not_given').join('|'),/^لم تذكر أبعاد الأرض[^|]*$/);
  assert.deepEqual(said(deep+' على أرض 30 × 35 م','plot_not_given'),[]);
  const turned=apartmentFromRevision('خل المدخل من الشرق',apartmentFromBrief(deep)).meta.acs_apartment;
  assert.equal(turned.plot_given,false);
  assert.equal(turned.assumptions.filter(line=>line.startsWith('لم تذكر أبعاد الأرض')).length,1,'kept once by a revision');
  const four=apartmentConfirmation(apartmentFromBrief('عمارة سكنية مبنى 24 × 28 م، 4 أدوار'));
  const row=four.rows.find(item=>item.key==='escape');
  assert.ok(row&&row.warn===true&&row.value===SECOND_STAIR_LINE,'four storeys: the second stair is warned');
  assert.ok(four.warned>=1);
  assert.equal(SECOND_STAIR_FROM,4);
  assert.match(SECOND_STAIR_LINE,/درجان منفصلان/);
  assert.ok(/[؀-ۿ]/.test(SECOND_STAIR_LINE)&&!/[A-Za-z]/.test(SECOND_STAIR_LINE),'plain Arabic');
  assert.ok(escapeRow('عمارة سكنية مبنى 24 × 28 م، 6 أدوار'),'six storeys too');
  assert.equal(escapeRow('عمارة سكنية مبنى 24 × 28 م، 3 أدوار'),undefined,'three storeys: no second-stair row');
}
{
  // 2026-12-23: a brief «عمارة ٣ أدوار على أرض 25 × 30» was drawn as a building alone on bare ground,
  // and its plot appeared nowhere in the model. The building now stands on the stated plot at the
  // setbacks «فهمنا» names, and nothing of the building itself changes.
  const text=(w,d,plot,more='')=>`عمارة سكنية ثلاثة أدوار، عرض المبنى ${w} م وعمقه ${d} م${plot?' على أرض '+plot+' م':''}${more}`;
  const words={N:' المدخل شمالي',E:' المدخل شرقي',S:' المدخل جنوبي',W:' المدخل غربي'}, back={N:'S',S:'N',E:'W',W:'E'};
  const strips=(model,w,d)=>{   // what each edge keeps, from the drawn rooms' outer faces
    const rects=model.floors.level_0.rooms.map(r=>r.rect), t=model.wall_t/2, r3=v=>Math.round(v*1000)/1000;
    return {N:r3(Math.min(...rects.map(r=>r[1]))-t),W:r3(Math.min(...rects.map(r=>r[0]))-t),
      S:r3(d-Math.max(...rects.map(r=>r[1]+r[3]))-t),E:r3(w-Math.max(...rects.map(r=>r[0]+r[2]))-t)};
  };
  const meets=(a,b)=>a[0]<b[0]+b[2]-1e-6&&b[0]<a[0]+a[2]-1e-6&&a[1]<b[1]+b[3]-1e-6&&b[1]<a[1]+a[3]-1e-6;
  const onlyMoved=(made,bare)=>{   // every floor is the bare building's, moved by one step
    const step=[0,1].map(i=>made.floors.level_0.rooms[0].rect[i]-bare.floors.level_0.rooms[0].rect[i]);
    for(const [key,floor] of Object.entries(bare.floors)) {
      assert.equal(made.floors[key].rooms.length,floor.rooms.length);
      for(const [i,room] of floor.rooms.entries()) {
        const {rect,...rest}=made.floors[key].rooms[i], {rect:old,...was}=room;
        assert.deepEqual(rest,was); assert.deepEqual(rect.slice(2),old.slice(2),'no room changes by a millimetre');
        assert.ok(near(rect[0]-old[0],step[0])&&near(rect[1]-old[1],step[1]),room.id);
      }
    }
    return step;
  };
  for(const [edge,w,d,plot] of [['N',21,23,[25,30]],['S',21,23,[25,30]],['E',23,23,[30,27]],['W',23,23,[30,27]]]) {
    const made=apartmentFromBrief(text(w,d,plot.join(' × '),words[edge])), bare=apartmentFromBrief(text(w,d,null,words[edge]));
    const {site}=made, a=made.meta.acs_apartment;
    assert.deepEqual([site.w,site.d,site.streets,site.boundary_wall],[...plot,[edge],true]);
    assert.deepEqual([a.width_m,a.depth_m],[w,d],'the building keeps its own size');
    onlyMoved(made,bare);
    const kept=strips(made,...plot), sides=['N','E','S','W'].filter(e=>e!==edge&&e!==back[edge]);
    assert.equal(kept[edge],3,'at the street setback'); assert.equal(kept[back[edge]],4);
    assert.deepEqual(sides.map(e=>kept[e]),[2,2]); assert.deepEqual(a.on_plot.strips_m,kept);
    // One gate on the street, in front of the porch, and the walk between them.
    const gates=site.features.filter(f=>f.kind==='gate'), walk=site.features.find(f=>f.kind==='path').rect, porch=made.floors.level_0.rooms.find(r=>r.id==='entrance_porch').rect;
    assert.deepEqual(gates.map(g=>[g.id,g.edge]),[['pedestrian',edge]]);
    const across=edge==='N'||edge==='S'?0:1, middle=r=>r[across]+r[across+2]/2;
    assert.ok(near(middle(gates[0].rect),middle(porch))&&near(middle(walk),middle(porch)),'gate, walk and entrance are in line');
    assert.ok(near(walk[1-across+2],3-.2),'the walk runs from the wall to the porch');
    assert.ok(!site.features.some(f=>f.kind==='parking'),'no parking the brief did not ask for');
    const beds=site.features.filter(f=>f.kind==='planter'||f.kind==='garden'); assert.ok(beds.length>=3);
    for(const f of site.features) {
      const [x,z,u,v]=f.rect; assert.ok(x>=0&&z>=0&&x+u<=plot[0]+1e-6&&z+v<=plot[1]+1e-6,f.id);
      assert.ok(made.floors.level_0.rooms.every(r=>!meets(f.rect,r.rect)),f.id+' lies outside the building');
      assert.ok(site.features.every(o=>o===f||!meets(o.rect,f.rect)),f.id+' overlaps nothing');
    }
    const line=a.assumptions.filter(l=>l.startsWith('المبنى على أرضك '));
    assert.equal(line.length,1); assert.match(line[0],/افتراضات منا للعرض\. ولم نرسم مواقف للسيارات\.$/);
    assert.equal(apartmentConfirmation(made).rows.find(row=>row.key==='on_plot').value+'.',line[0]);
    // A written edit keeps the plot, sets the building on it from its new street, and still sees hand edits.
    const turned=apartmentFromRevision('خل المدخل من '+(edge==='S'?'الشمال':'الجنوب'),made), again=apartmentFromRevision('خل المدخل من '+{N:'الشمال',E:'الشرق',S:'الجنوب',W:'الغرب'}[edge],turned);
    assert.deepEqual([turned.site.w,turned.site.d,turned.site.streets],[...plot,[edge==='S'?'N':'S']]);
    assert.deepEqual([turned.meta.acs_apartment.width_m,turned.meta.acs_apartment.depth_m],[w,d]);
    assert.deepEqual(again.site,site,'back to the first street: the same plot, wall and planting');
    assert.deepEqual(again.floors,made.floors);
    for(const spoil of [m=>{m.site.features[0].rect[0]+=.5;},m=>{m.site.w+=1;},m=>{m.floors.level_0.rooms[2].rect[0]+=.1;}]) {
      const hand=structuredClone(made); spoil(hand);
      assert.throws(()=>apartmentFromRevision('خل المدخل من الشرق',hand),/تعديلات يدوية/);
    }
  }
  // The setbacks the brief states are the ones the building stands at.
  const stated=apartmentFromBrief(text(21,23,'30 × 36',' ارتداد أمامي 6 م وارتداد خلفي 3 م'));
  assert.deepEqual(strips(stated,30,36),{N:6,W:4.5,S:7,E:4.5});
  assert.equal(strips(apartmentFromRevision('خل المدخل من الجنوب',stated),30,36).S,6,'and stay so after an edit');
  // Yards keep the depth «فهمنا» gives each, one or two of them, and no lawn fills them.
  for(const [more,edges] of [[' وحوش خلفي',{rear:'S'}],[' وحوش أمامي',{front:'N'}],[' وحوش أمامي وحوش خلفي',{front:'N',rear:'S'}],[' وحوش خلفي وحوش جانبي',{rear:'S',side:'E'}]]) {
    const made=apartmentFromBrief(text(20,25,'28 × 34',more)), kept=strips(made,28,34);
    assert.deepEqual(made.meta.acs_apartment.yards.map(y=>[y.kind,y.depth_m]).sort(),Object.entries(edges).map(([kind,edge])=>[kind,kept[edge]]).sort(),more);
    assert.ok(!made.site.features.some(f=>f.kind==='garden'),more);
  }
  // «بدون …» is a requirement, and a wall on one side is never drawn as one round the land.
  const drawn=more=>{ const made=apartmentFromBrief(text(21,23,'28 × 36',more)), has=kind=>made.site.features.some(f=>f.kind===kind);
    return {wall:made.site.boundary_wall,gate:has('gate'),planting:has('planter')||has('garden'),said:apartmentConfirmation(made).notDrawn.join(' '),
      edited:apartmentFromRevision('خل المدخل من الجنوب',made).site}; };
  for(const [more,wall,planting] of [['',true,true],[' بدون حديقة',true,false],[' بدون أشجار',true,false],[' بدون سور وأشجار',false,false],
    [' بدون سور ولا حديقة',false,false],[' بدون سور',false,true],[' مع سور أمامي',false,true],[' وسور من الأمام فقط',false,true],[' مع سور وأشجار',true,true]]) {
    const got=drawn(more);
    assert.deepEqual([got.wall,got.gate,got.planting],[wall,wall,planting],more);
    assert.deepEqual([got.edited.boundary_wall,got.edited.features.some(f=>f.kind==='planter'||f.kind==='garden')],[wall,planting],'an edit keeps it:'+more);
    assert.equal(got.said.includes('الحديقة'),false,more); assert.equal(got.said.includes('السور'),/مع سور|من الأمام/.test(more),more);
  }
  // The courtyard moves with its rooms.
  const court=(plot)=>apartmentFromBrief(text(24,30,plot,' المدخل غربي بفناء داخلي 4 × 5 م')), sited=court('30 × 40'), open=court(null);
  const [dx,dz]=onlyMoved(sited,open), moved=r=>[r[0]+dx,r[1]+dz,r[2],r[3]].map(v=>Math.round(v*1000)/1000);
  assert.deepEqual(sited.meta.acs_apartment.courtyard.rect_m,moved(open.meta.acs_apartment.courtyard.rect_m));
  for(const [key,floor] of Object.entries(open.floors)) assert.deepEqual(sited.floors[key].courtyards.map(c=>[c.rect,c.clear_rect]),floor.courtyards.map(c=>[moved(c.rect),moved(c.clear_rect)]));
  assert.deepEqual([apartmentFromBrief('عمارة سكنية ثلاثة أدوار عرض المبنى 24 م وعمقه 30 م بفناء داخلي 4 × 5 م على أرض 30 × 40 م').site.w,sited.site.w],[30,30],'a plot named after the courtyard is read too');
  // Too tight for a wall and a walk, the plot is still the site; no plot, or its area alone, changes nothing.
  const tight=apartmentFromBrief(text(21,23,'22 × 24'));
  assert.deepEqual([tight.site.w,tight.site.d,tight.site.boundary_wall,tight.site.features],[22,24,false,[]]);
  assert.match(tight.meta.acs_apartment.assumptions.join(' '),/ولم نرسم سوراً لأن ما يبقى حول المبنى لا يتسع له/);
  for(const more of ['',' على أرض مساحتها 900 م²']) {
    const made=apartmentFromBrief(text(21,23,null,more));
    assert.deepEqual(made.site,{w:21,d:23}); assert.equal(made.meta.acs_apartment.on_plot,undefined);
    assert.deepEqual(apartmentFromRevision('خل المدخل من الشرق',made).site,{w:21,d:23});
  }
}
// 2026-12-24: «يحتوي كل دور على …» is the flats of every floor (two are drawn as asked, three are not
// drawn as two), and «كل شقة مكونة من أربع غرف» is said beside the bedrooms the draft assumes.
{
  const card=more=>apartmentConfirmation(apartmentFromBrief('عمارة سكنية دورين، مبنى 20 × 25 م، '+more)).rows;
  assert.equal(card('يحتوي كل طابق على شقتين سكنيتين منفصلتين').find(r=>r.key==='units').assumed,false);
  for(const [more,asked] of [['يحتوي كل دور على 3 شقق',/ذكرت 3 شقق في الدور/],['كل دور عبارة عن شقة واحدة',/ذكرت شقة واحدة في الدور/]])
    assert.throws(()=>card(more),err=>err.designer===true&&asked.test(err.message),more);
  const rooms=card('في كل دور شقتين، كل شقة مكونة من أربع غرف').find(r=>r.key==='bedrooms');
  assert.deepEqual([rooms.assumed,rooms.note],[true,'كتبتَ «كل شقة مكونة من أربع غرف»، ولم يتضح كم منها غرف نوم']);
  assert.equal(card('في كل دور شقتين').find(r=>r.key==='bedrooms').note,'لم تحدد عددها');
}
assert.equal(JSON.stringify(sample),original,'other local creations leave existing drafts untouched');
{
  // Audit 2026-12-25: after one edit the drawing no longer said what it does not draw, and knew
  // neither the side the visitor named nor his setbacks.
  const brief='عمارة سكنية ثلاثة أدوار على أرض 40 × 40 م، عرض المبنى 28 م وعمقه 28 م، المدخل من الشمال، ارتداد أمامي 6 م وارتداد خلفي 3 م، وغرفة خادمة ومجلس 5 × 6 م ومسبح وحوش خلفي';
  const made=apartmentFromBrief(brief), card=model=>apartmentConfirmation(model), keys=model=>model.meta.acs_apartment.understanding.not_drawn.map(item=>item.key);
  assert.deepEqual(keys(made).sort(),['pool','room_sizes','staff_room']);
  const turned=apartmentFromRevision('اجعل المدخل من الشرق',made), again=apartmentFromRevision('أضف فناء 4 في 5',turned), back=apartmentFromRevision('بدون فناء',again);
  for(const [name,model,side] of [['turned',turned,'E'],['with a courtyard',again,'E'],['without it',back,'E']]) {
    const a=model.meta.acs_apartment, u=a.understanding;
    assert.deepEqual(keys(model).sort(),['pool','room_sizes','staff_room'],name);
    assert.ok(a.assumptions.some(line=>line.startsWith('لم ترسمه المسودة المجانية بعد: ')&&line.includes('مسبح')&&line.includes('خادمة')),name+': said with the drawing');
    assert.equal(a.assumptions.filter(line=>line.startsWith('لم ترسمه المسودة المجانية بعد: ')).length,1,name+': once');
    assert.deepEqual(u.entrance,{value:side,source:'text'},name);
    assert.equal(u.setbacks.front,6,name+': the setback stated'); assert.equal(u.setbacks.street,side,name+': measured from the new street');
    assert.deepEqual(u.width,made.meta.acs_apartment.understanding.width,name+': the size stays the brief\'s own');
    assert.equal(a.yards[0].kind,'rear',name); assert.deepEqual(a.yards[0].edges,['W'],name+': behind the new street side');
    assert.ok(a.assumptions.some(line=>line.startsWith('حوش خلفي')||line.startsWith('الحوش الخلفي')),name+': the yard is still said: '+a.assumptions.join(' | '));
    // The sizes said to be drawn are the ones drawn after the edit.
    assert.deepEqual(card(model).sizes.map(s=>s.asked),card(made).sizes.map(s=>s.asked),name);
    assert.ok(card(model).rows.find(row=>row.key==='entrance').value.includes('الشرق'),name);
  }
  assert.equal(again.meta.acs_apartment.understanding.courtyard.source,'text');
  assert.equal(back.meta.acs_apartment.understanding.courtyard.value,null);
  // A side the visitor never named is still an assumption after an edit that does not name one.
  const court=apartmentFromRevision('أضف فناء 4 في 5',apartmentFromBrief(brief.replace('المدخل من الشمال، ',''))).meta.acs_apartment;
  assert.equal(court.understanding.entrance.source,'assumed'); assert.equal(court.assumptions.filter(line=>line.startsWith('لم تحدد جهة المدخل')).length,1);
  // A drawing kept from before the brief was: what was said of it stays said.
  const old=structuredClone(made); delete old.meta.acs_apartment.brief;
  const oldTurned=apartmentFromRevision('اجعل المدخل من الشرق',old);
  assert.deepEqual(keys(oldTurned),keys(made)); assert.ok(oldTurned.meta.acs_apartment.assumptions.some(line=>line.includes('خادمة')));
}
const isChange=(text,on=null)=>changeOf(text,on)!=='';
{
  // Audit 2026-12-25: a change written where a building is described was read as a new building,
  // and refused as one this device does not draw, with an invitation to sign up.
  for(const change of ['خلّ المدخل من الجنوب','غيّر المدخل للجنوب في العمارة','أضف فناء 4 في 5','بدون فناء','أضف دور رابع','كبّر المجلس'])
    assert.equal(isChange(change),true,change);
  for(const building of ['عمارة','أبي عمارة مدخلها من الجنوب','عمارة سكنية ثلاثة أدوار على أرض 25 × 30 متر','أرض 20 في 30','مبنى من أربعة أدوار على أرض ٢٠×٣٠',
    '3 غرف نوم ومجلس وصالة','فيلا دورين','مبنى إداري','مستوصف','العمارة مدخلها جنوب وفيها 5 أدوار','محطة وقود مدخلها من الغرب','صالة أفراح بمدخل من الشمال',
    // They open like a change and describe a building.
    'بدون قبو، فيلا دورين','بدون مسبح، فيلا على أرض 20 في 30','المدخل من الجنوب، ثلاثة أدوار، شقتين في كل دور','بدون قبو عمارة ثلاثة أدوار 22 × 26','اجعلها فيلا دورين','غيّر التصميم إلى فيلا'])
    assert.equal(isChange(building),false,building);
  for(const nothing of ['مرحبا','أبي أعرف كم تكلفة بناء 400 متر','مبنى من أربعة أدوار على أرض ٢٠×٣٠']) assert.equal(namesNoBuilding(nothing),true,nothing);
  for(const named of ['فيلا دورين','مبنى إداري','مستودع 20 في 30','3 غرف نوم وصالة','عمارة','مستوصف']) assert.equal(namesNoBuilding(named),false,named);
}
{
  // One change after another, on two briefs: no line about what is not drawn is lost, added or said twice.
  for(const brief of ['عمارة سكنية ثلاثة أدوار على أرض 40 × 40 م، عرض المبنى 28 م وعمقه 28 م، المدخل من الشمال، شقتين في كل دور، مع مسبح وغرفة خادمة',
    'عمارة سكنية دورين، مبنى 28 × 28 م، في كل دور شقتين، كل شقة ثلاث غرف نوم ومجلس وصالة ومطبخ، مع مصعد وحديقة ومواقف']) {
    const undrawn=model=>model.meta.acs_apartment.assumptions.filter(line=>/لم ترسمه|لم يُطبَّق/.test(line));
    let model=apartmentFromBrief(brief); const said=undrawn(model); assert.ok(said.length,brief);
    for(const [edit,side] of [['اجعل المدخل من الشرق','E'],['اجعل المدخل من الجنوب','S'],['أضف فناء داخلي','S'],['بدون فناء','S'],['اجعل المدخل من الغرب','W']]) {
      model=apartmentFromRevision(edit,model);
      assert.deepEqual(undrawn(model),said,edit); assert.equal(model.meta.acs_apartment.street_edge,side,edit);
    }
  }
  // What a change does not cover never leaves undone what it can do: it is made, and the rest named beside it. A side ruled out is not taken for one asked for.
  const drawn=apartmentFromBrief('عمارة سكنية ثلاثة أدوار 28 × 28 م، المدخل من الشمال');
  assert.throws(()=>apartmentFromRevision('خل المدخل من الشرق وكبر المجلس',drawn),/لا يشمل تغيير الغرف/);
  assert.throws(()=>apartmentFromRevision('لا تجعل المدخل من الشمال',drawn),/جهة/);
  assert.equal(apartmentFromRevision('لا أريد المدخل من الشمال بل من الجنوب',drawn).meta.acs_apartment.street_edge,'S');
}
{
  // The checker's sentences (26 December): a greeting, a reason, «والباقي كما هو» or what every such plan has
  // refused the change, or had it answered «لم تذكر نوع المبنى» with his building on the screen.
  const drawn=apartmentFromBrief('عمارة سكنية 28 × 28 م، ثلاثة أدوار، شقتين في كل دور، المدخل من الشمال');
  const side={شرق:'E',جنوب:'S',غرب:'W'};
  for(const [text,edge,note] of [['المدخل من الشرق والباقي كما هو','شرق',/^بقيت مقاسات المبنى وأدواره وشققه كما هي، وتغيّر توزيع الغرف مع جهة المدخل\.$/],['خلي المدخل شرق والباقي زي ما هو','شرق',/^بقيت/],
    ['المدخل من الغرب والباقي كما هو','غرب',/^بقيت/],['المدخل من الشرق وخل كل شي على حاله','شرق',/^بقيت/],['المدخل من الشرق مع إبقاء كل شيء كما هو','شرق',/^بقيت/],['المدخل من الشرق ولا تغير شي ثاني','شرق',/^بقيت/],
    ['السلام عليكم، ابي المدخل من الشرق','شرق'],['السلام عليكم ورحمة الله وبركاته ابي المدخل من الشرق','شرق'],['مرحبا، المدخل من الغرب','غرب'],['المدخل من الشرق والله يعطيك العافية','شرق'],['المدخل من الشرق وشكرا لكم','شرق'],
    ['السلام عليكم خل المدخل من الشرق','شرق'],['خلي المدخل شرق، تمام؟','شرق'],['بعد إذنك خل المدخل من الشرق','شرق'],['انقل المدخل الى الشرق يا مهندس','شرق'],
    ['المدخل من الشرق لأن الشارع الغربي مزدحم والجيران يشتكون','شرق'],['المدخل من الشرق عشان الشارع الرئيسي شرقي','شرق'],
    ['خل المدخل من الجنوب واللوبي يفتح عليه','جنوب'],['مدخل العمارة من الشرق وكل شقة لها بابها','شرق'],
    // The stair turns with the entrance: said, not promised.
    ['أبي المدخل شرقي والدرج يبقى مكانه','شرق',/^تغيّر موضع الدرج مع جهة المدخل، فلا يبقى في مكانه/],['المدخل من الشرق والدرج في نفس مكانه','شرق',/^تغيّر موضع الدرج/],
    ['عدّل المدخل: الغرب','غرب'],['عدّل المدخل إلى الغرب','غرب'],['عدل المدخل وخله من الغرب','غرب'],['عدل جهة المدخل للشرق','شرق'],['أريد تعديل المدخل إلى الشرق','شرق'],['تعديل: المدخل من الشرق','شرق'],['عدّل المدخل من الشمال إلى الجنوب','جنوب'],
    ['ممكن تخلي المدخل من الشرق؟','شرق'],['ياليت المدخل يكون شرق','شرق'],['ابي اغير المدخل للشرق','شرق'],['خليها على الشارع الشرقي','شرق'],['الشارع عندي من الجنوب مو من الشمال','جنوب'],['لف المبنى على الجنوب','جنوب'],
    ['حط المدخل بالجنوب','جنوب'],['المدخل المفروض يكون من الجنوب','جنوب'],['المدخل غلط، المفروض من الجنوب','جنوب'],['أبغى أغير مكان المدخل ويصير من الشرق','شرق'],['المدخل مو من الشمال، من الجنوب','جنوب'],
    ['لا أريد المدخل من الشمال ولا من الشرق، من الجنوب','جنوب'],
    // What he wants kept, and the side alone: the entrance is the one thing here that has a side.
    ['المدخل على الشارع الشرقي والباقي نفس الشي','شرق',/^بقيت/],['المدخل من الشرق وما أبي تغيير ثاني','شرق',/^بقيت/],['المدخل من الشرق ومن غير ما تلمس الباقي','شرق',/^بقيت/],['المدخل من الشرق وابقي الشقق كما هي','شرق',/^بقيت/],
    ['المدخل من الشرق مع الحفاظ على عدد الشقق','شرق',/^بقيت/],['المدخل من الشرق وعدد الأدوار نفسه','شرق',/^بقيت/],['المدخل من الشرق ونفس عدد الأدوار','شرق',/^بقيت/],['please move the entrance to the east, keep the rest as is','شرق',/^بقيت/],
    ['المدخل من الشرق وخلاص','شرق'],['المدخل من الشرق وألف شكر','شرق'],['خله من الشرق','شرق'],['أبيه من الشرق','شرق'],['من الشرق أفضل','شرق'],['الشرق','شرق'],
    // Words that are not understood do not stop the change, and are named beside it.
    ['خل المدخل من الشرق وابغى الموضوع يخلص بسرعة','شرق',/^لم نفهم من كلامك: «ابغى الموضوع يخلص بسرعة»، فلم نغيّر بسببه شيئًا\.$/]]) {
    assert.equal(isChange(text,drawn),true,text);
    const changed=apartmentFromRevision(text,drawn);
    assert.equal(changed.meta.acs_apartment.street_edge,side[edge],text);
    if(note) assert.match(changeNote(text,drawn,changed),note,text); else assert.equal(changeNote(text,drawn,changed),'',text);
  }
  for(const [text,note] of [['أضف فناء داخلي للتهوية والإضاءة',''],['أضف فناء داخلي يدخل الشمس والهواء',''],['أضف فناء داخلي عشان الهواء',''],['أضف فناء 4 في 5 وابغى الموضوع يخلص بسرعة','لم نفهم من كلامك: «ابغى الموضوع يخلص بسرعة»، فلم نغيّر بسببه شيئًا.']]) {
    const changed=apartmentFromRevision(text,drawn);
    assert.deepEqual(changed.meta.acs_apartment.courtyard.rect_m.slice(2),[4,5],text); assert.equal(changeNote(text,drawn,changed),note,text);
    assert.equal(isChange(text,drawn),true,text);
  }
  // A negation is a requirement: these drew a courtyard for the customer who refused one.
  const withCourt=apartmentFromRevision('أضف فناء 4 في 5',drawn);
  for(const text of ['ما نبي فناء','ما أبغى فناء','ما نبغى فناء','لا نريد فناء','لا تحط فناء','لا تضع فناء','بلاش فناء','من غير فناء','مو لازم فناء','ما له داعي الفناء','الفناء ما أبيه','الفناء ما نبيه','الفناء ما له داعي','الفناء غير مطلوب','إلغاء الفناء','ابي تحذف الفناء','شيلوا الفناء','without a courtyard','remove the courtyard']) {
    assert.equal(apartmentFromRevision(text,withCourt).meta.acs_apartment.courtyard,undefined,text);
    assert.equal(apartmentFromBrief('عمارة سكنية 28 × 28 م، ثلاثة أدوار، شقتين في كل دور، '+text).meta.acs_apartment.courtyard,undefined,text);
  }
  const both=apartmentFromRevision('الفناء ما أبيه والمدخل من الشرق',withCourt).meta.acs_apartment; assert.deepEqual([both.courtyard,both.street_edge],[undefined,'E']);
  for(const text of ['فناء غير مسقوف','أبي فناء لا تغطيه','أبي فناء ما أبيه مسقوف']) assert.deepEqual(apartmentFromRevision(text,drawn).meta.acs_apartment.courtyard.rect_m.slice(2),[4,5],text+' asks for an open one');
  // What the change cannot do is still named in his words: beside the drawing where the rest could be made, and alone where nothing could.
  for(const [text,named] of [['السلام عليكم، المدخل من الشرق واللون أبيض','لا يشمل هذا التعديل: «اللون أبيض»'],['المدخل من الشرق والدرج قدامه','لا يشمل هذا التعديل: «الدرج قدامه»'],
    ['خل المدخل من الشرق وغرف النوم بعيدة عن الشارع','لا يشمل هذا التعديل: «غرف النوم بعيدة عن الشارع»'],['المدخل من الشرق والمجلس قريب من المدخل','لا يشمل هذا التعديل: «المجلس قريب من المدخل»'],['المدخل من الشرق والباقي كما هو وضيف بلكونة','لا يشمل هذا التعديل: «ضيف بلكونة»'],['المدخل من الشرق وخلي الأدوار أربعة','لا يشمل هذا التعديل: «خلي الأدوار أربعة»'],['المدخل من الشرق ومدخل السيارات من الغرب','لا يشمل هذا التعديل: «مدخل السيارات من الغرب»']]) {
    assert.equal(isChange(text,drawn),true,text);
    const after=apartmentFromRevision(text,drawn); assert.equal(after.meta.acs_apartment.street_edge,'E',text); assert.ok(changeNote(text,drawn,after).includes(named),text+': '+changeNote(text,drawn,after));
  }
  // A height or the entrance's own width with the side is refused as before: the building would be another one.
  for(const [text,named] of [['المدخل من الشرق وارتفاع الدور 3.5','«ارتفاع الدور 3.5»'],['المدخل من الشرق بعرض 3 متر','«المدخل من الشرق بعرض 3 متر»'],['أضف منور للتهوية','«أضف منور للتهوية»'],['عدل السور','«عدل السور»'],['المطبخ أكبر','«المطبخ أكبر»'],['أبغى المطبخ يكون أكبر','«أبغى المطبخ يكون أكبر»'],['المجلس أكبر','«المجلس أكبر»'],['الدرج قدام','«الدرج قدام»'],['الشقق صغيرة','«الشقق صغيرة»']]) {
    assert.equal(isChange(text,drawn),true,text);
    assert.throws(()=>apartmentFromRevision(text,drawn),error=>error.message.includes(named)&&!/نوع المبنى/.test(error.message),text);
  }
  // A change that leaves everything as it was says so, and a wish about the court with no size in it is asked for one: both
  // were shown as done. What he is told to write is then drawn, on each side of the entrance.
  const court45=apartmentFromRevision('أضف فناء 4 في 5',drawn), same=(a,b)=>JSON.stringify([a.floors,a.site])===JSON.stringify([b.floors,b.site]), rectOf=model=>model.meta.acs_apartment.courtyard?.rect_m.slice(2);
  for(const text of ['كبّر الفناء','كبّر الفناء شوي','ابغى الفناء أكبر شوي','الفناء صغير','ابغى فناء أكبر','خلّي الفناء أصغر','الفناء كبير مرة','اجعل الفناء أوسع من كذا','كبّر الفناء الداخلي أكثر','وسّع الحوش','زد مساحة الفناء','الفناء يكون أكبر لو سمحت','أضف فناء داخلي','خلي الفناء مفتوح للسماء'])
    assert.throws(()=>apartmentFromRevision(text,court45),/^Error: لم يتغيّر شيء\. الفناء الآن 4 × 5 م\. اكتب ما تريده للفناء الداخلي بمقاسه الصافي، مثل «فناء 5 × 6 م»/,text);
  assert.throws(()=>apartmentFromRevision('احذف الفناء',drawn),/لا يوجد فناء في هذا المبنى/); assert.throws(()=>apartmentFromRevision('المدخل من الشمال',drawn),/المدخل من الشمال الآن\. لنقله اكتب الجهة الجديدة وحدها، مثل «المدخل من الجنوب»/);
  for(const [size,side] of [['24×28','الشرق'],['28×28','الغرب'],['28×24','الشمال'],['30×24','الجنوب'],['22×26','الشمال']]) {
    const with_=apartmentFromBrief('عمارة سكنية '+size+' ثلاثة أدوار، شقتين في كل دور، مع فناء داخلي، المدخل من '+side), now=rectOf(with_).join(' × ')+' م';
    let told; try { apartmentFromRevision('كبّر الفناء شوي',with_); } catch(error) { told=error.message; }
    const sizes=[...told.matchAll(/[\d.]+ × [\d.]+ م/g)].map(m=>m[0]); assert.equal(sizes[0],now,told); assert.equal(sizes.length,4,told); assert.notEqual(sizes[1],now,told);
    for(const other of sizes.slice(1)) assert.equal(rectOf(apartmentFromRevision('فناء '+other,with_)).join(' × ')+' م',other,size+' '+side+': '+told);
  }
  // The side is moved whatever is said of the court beside it, and the court that stayed is named.
  for(const text of ['المدخل من الشرق وكبّر الفناء شوي','المدخل من الشرق ولا تصغر الفناء','المدخل من الشرق، الفناء كبير كفاية','المدخل من الشرق عشان يكون الفناء واسع','المدخل من الشرق وكبّر الفناء']) {
    const moved=apartmentFromRevision(text,court45); assert.deepEqual([moved.meta.acs_apartment.street_edge,rectOf(moved)],['E',[4,5]],text); assert.match(changeNote(text,court45,moved),/بقي الفناء 4 × 5 م\. لتغييره اكتب مقاسه الصافي وحده\./,text);
  }
  assert.equal(changeNote('المدخل من الشرق',court45,apartmentFromRevision('المدخل من الشرق',court45)),'');
  // The side this page had assumed, named by him, is no reason to drop what he said of the court.
  const guessed=apartmentFromBrief('عمارة سكنية 24×28 م، ثلاثة أدوار، كل دور شقتين، مع فناء داخلي');
  assert.deepEqual([guessed.meta.acs_apartment.street_edge,guessed.meta.acs_apartment.understanding.entrance.source],['N','assumed']);
  for(const text of ['المدخل من الشمال وكبّر الفناء شوي','صغّر الفناء والمدخل من الشمال','المدخل من الشمال والفناء أوسع']) {
    const named=apartmentFromRevision(text,guessed); assert.deepEqual([named.meta.acs_apartment.understanding.entrance.source,rectOf(named)],['text',[4,5]],text); assert.match(changeNote(text,guessed,named),/بقي الفناء 4 × 5 م/,text);
  }
  assert.equal(changeNote('المدخل من الشمال',guessed,apartmentFromRevision('المدخل من الشمال',guessed)),'');
  // The size the court has, asked for again, changes nothing; one this page had chosen for him becomes his.
  for(const text of ['رجّع الفناء 4×5','خلّ الفناء 4 × 5 م']) assert.throws(()=>apartmentFromRevision(text,court45),/^Error: لم يتغيّر شيء: الفناء 4 × 5 م الآن\.$/,text);
  assert.equal(apartmentFromRevision('خلّ الفناء 4 × 5 م',guessed).meta.acs_apartment.courtyard.size_source,'client_stated');
  // The largest court he is told of is the largest there is, to 0.1 m, and the opposite side always takes the same building.
  for(const size of ['24×24','18×30','21×23']) for(const side of ['الشمال','الشرق']) {
    let on,told; try { on=apartmentFromBrief('عمارة سكنية '+size+' ثلاثة أدوار، شقتين في كل دور، المدخل من '+side); apartmentFromRevision('كبّر الفناء',on); } catch(error) { told=error.message; }
    if(!on||/لا يتسع/.test(told)) continue;
    const [w,d]=told.match(/في هذا المبنى ([\d.]+) × ([\d.]+)/).slice(1).map(Number), fits=(a,b)=>{ try { apartmentFromRevision('فناء '+a.toFixed(1)+' × '+b.toFixed(1)+' م',on); return true; } catch { return false; } };
    assert.equal(fits(w,d),true,size+side+told); assert.equal(fits(w+.1,d),false,size+side+told); assert.equal(fits(w,d+.1),false,size+side+told);
    let same_; try { apartmentFromRevision('المدخل من '+side,on); } catch(error) { same_=error.message.match(/مثل «([^»]+)»/)[1]; }
    assert.ok(apartmentFromRevision(same_,apartmentFromRevision(told.match(/مثل «([^»]+)»/)[1],on)),size+' '+same_);
  }
  // A removal or a move ruled out is never carried out, and one asked for always is (two checkers, 27 December).
  for(const court of ['الفناء','الحوش','الفناء الداخلي']) for(const lead of ['','المدخل من الجنوب و','المدخل من الجنوب، ']) {
    for(const verb of ['لا تحذف','لا تحذفوا','لا تشيل','لا تلغي','لا تزيل','ما تحذف','ما ابيك تحذف','ما نبي نحذف','ما ابغاك تشيل','لا نريد حذف','لا اريد ان احذف','ما ابي احذف','ما ودي احذف','بدون حذف','بدون إلغاء','بدون ما تشيل','من غير ما تحذف','من دون حذف','رجاء عدم إزالة','مو قصدي احذف','ليش تحذف','ممنوع حذف']) {
      const text=lead+verb+' '+court; let after; try { after=apartmentFromRevision(text,court45); } catch(error) { assert.match(error.message,/^لم يتغيّر شيء\. الفناء الآن 4 × 5 م/,text); }
      if(lead) assert.deepEqual([after.meta.acs_apartment.street_edge,rectOf(after)],['S',[4,5]],text); else assert.equal(after,undefined,text);
    }
    for(const verb of ['احذف','شيل','الغ','أزل','ابي احذف','ابغى تشيل','لا تنسى تحذف','اريد حذف','ممكن تحذف','بدون','ما ابي','ما نحتاج','بلاش','لا، احذف'])
      assert.equal(apartmentFromRevision(lead+verb+' '+court,court45).meta.acs_apartment.courtyard,undefined,lead+verb+' '+court);
  }
  assert.deepEqual(rectOf(apartmentFromRevision('كبّر الفناء إلى 5×6 ولا تحذف الفناء',court45)),[5,6]);
  assert.deepEqual(rectOf(apartmentFromBrief('عمارة سكنية 28×28 ثلاثة أدوار شقتين في كل دور فيها فناء داخلي ولا تلغي الفناء')),[4,5]);
  assert.throws(()=>apartmentFromRevision('do not remove the courtyard',court45),/لم يتغيّر شيء/); assert.equal(apartmentFromRevision('remove the courtyard',court45).meta.acs_apartment.courtyard,undefined);
  for(const [name,to] of [['جنوب','S'],['شرق','E'],['غرب','W']]) {
    for(const verb of ['لا تنقل المدخل إلى ال','لا تنقل المدخل ل','لا تغيّر المدخل لل','لا تحوّل المدخل لل','لا يصير المدخل من ال','لا تخلون المدخل من ال','لا تجعل المدخل من ال','ما ابيك تنقل المدخل لل','بدون نقل المدخل لل','لا اريد نقل المدخل إلى ال','المدخل لا ينتقل لل'])
      for(const tail of ['','، والفناء كما هو']) { let after; try { after=apartmentFromRevision(verb+name+tail,court45); } catch { continue; } assert.notEqual(after.meta.acs_apartment.street_edge,to,verb+name+tail); }
    for(const verb of ['انقل المدخل إلى ال','انقل المدخل لل','غيّر المدخل لل','حوّل المدخل لل','المدخل يصير من ال','ابيك تنقل المدخل لل','لا تنسى تنقل المدخل لل']) assert.equal(apartmentFromRevision(verb+name,drawn).meta.acs_apartment.street_edge,to,verb+name);
  }
  // «ليش ما …؟» asks for it, and a move ruled out leaves the entrance where it is beside a change that is asked for.
  for(const text of ['ليش ما تخلي المدخل من الجنوب؟','ليش ما ننقل المدخل للجنوب؟']) assert.equal(apartmentFromRevision(text,court45).meta.acs_apartment.street_edge,'S',text);
  assert.equal(apartmentFromRevision('ليش ما نشيل الفناء؟',court45).meta.acs_apartment.courtyard,undefined);
  for(const [text,court] of [['احذف الفناء ولا تنقل المدخل للجنوب',undefined],['فناء 5×6 ولا تنقل المدخل للجنوب',[5,6]]]) { const after=apartmentFromRevision(text,court45); assert.deepEqual([after.meta.acs_apartment.street_edge,rectOf(after)],['N',court],text); }
  // What he rules out of a removal is no request: nothing of the draft is removed by the change beside it.
  for(const tail of ['وخل الفناء ولا تحذفه','، الفناء خله ولا تشيله','ولا تحذف شيء','ولا تحذف أي غرفة','ولا تحذف الدرج','ولا تلمس شي غيره','بدون حذف أي شيء']) {
    const after=apartmentFromRevision('المدخل من الجنوب '+tail,court45); assert.deepEqual([after.meta.acs_apartment.street_edge,rectOf(after)],['S',[4,5]],tail); }
  assert.throws(()=>apartmentFromRevision('المدخل من الجنوب واحذف الدرج',court45),/لا يشمل/); assert.throws(()=>apartmentFromRevision('المدخل من الجنوب ولا تحذف الدرج، كبّر المجلس',court45),/لا يشمل/);
  // The court goes only where that is asked for. Any other word before «تحذف» or «حذف» keeps it: no list holds every way to forbid
  // or to ask (eleventh look, 27 December: 42 of 72 such sentences deleted it).
  for(const ban of ['إياك تحذف','إياك وحذف','وأوعى تشيل','انتبه تحذف','احذر من حذف','حذاري تلغي','بلاش تحذف','لا داعي تحذف','لا داعي لحذف','ما في داعي تحذف','ما يحتاج نحذف','لا حاجة لحذف','مو شرط تحذف','مو معناه تحذف','مو ضروري حذف','ليس ضروري حذف','أرفض حذف','ما أوافق على حذف','لست موافق على حذف','لا أفضل حذف','لا أرغب في حذف','لا أحبذ إزالة','لا تحاول تحذف','لا تقوم بحذف','لا تفكر تشيل','ما طلبت حذف','ما قلت لك احذف','لا يصير تحذف','لا يجوز حذف','مستحيل نحذف','ما نقدر نشيل','خايف تحذف','يهمني عدم حذف',
    'هل تنصح نحذف','كيف تحذف','كم تكلفة حذف','هل يمكن حذف','وش رأيك نحذف','ليش بتحذف','قبل ما تحذف','وش يصير لو نحذف']) {
    assert.throws(()=>apartmentFromRevision(ban+' الفناء',court45),/^Error: لم يتغيّر شيء\. الفناء الآن 4 × 5 م/,ban);
    for(const join of [' و','، ']) { const text='المدخل من الجنوب'+join+ban.replace(/^و/,'')+' الفناء', after=apartmentFromRevision(text,court45); assert.deepEqual([after.meta.acs_apartment.street_edge,rectOf(after)],['S',[4,5]],text); }
  }
  for(const order of ['نبي نشيل الفناء','أبيك تشيل الفناء','أبغاك تحذف الفناء','ممكن نلغي الفناء؟','ياليت تشيلون الفناء','لازم نحذف الفناء','لا بد من حذف الفناء','لا مانع من حذف الفناء','مو مشكلة احذف الفناء','حذف الفناء','إلغاء الفناء الداخلي','إزالة الحوش','أريد إزالة الفناء','المطلوب حذف الفناء','الرجاء حذف الفناء','قررنا نشيل الفناء','خلنا نحذف الفناء','لو سمحت احذف لي الفناء','please remove the courtyard'])
    for(const [lead,edge] of [['','N'],['المدخل من الجنوب، ','S']]) { const after=apartmentFromRevision(lead+order,court45); assert.deepEqual([after.meta.acs_apartment.street_edge,rectOf(after)],[edge,undefined],lead+order); }
  for(const [tail,court] of [['إياك تحذف الفناء',true],['مع فناء داخلي وما نبي نشيل الفناء',true],['مع فناء داخلي ولا داعي لحذف الفناء',true],['شيل الفناء',false],['بدون فناء',false],['نبي نحذف الفناء',false]])
    assert.equal(!!apartmentFromBrief('عمارة سكنية 28×28 م، ثلاثة أدوار، شقتين في كل دور، '+tail).meta.acs_apartment.courtyard,court,tail);
  // A court he keeps where there is none is not drawn.
  for(const text of ['لا تحذف الفناء','إياك تشيل الفناء']) assert.throws(()=>apartmentFromRevision(text,drawn),/يمكنك تعديل الفناء أو تحديد جهة المدخل/,text);
  assert.equal(apartmentFromRevision('المدخل من الجنوب ولا تحذف الفناء',drawn).meta.acs_apartment.courtyard,undefined);
  // So is the entrance: «إياك تنقل المدخل للجنوب» moved it there.
  for(const ban of ['إياك تنقل المدخل للجنوب','ما يحتاج ننقل المدخل للجنوب','لا داعي لنقل المدخل إلى الجنوب','ممنوع المدخل من الجنوب','أرفض المدخل من الجنوب','المدخل من الجنوب ما أبيه','المدخل من الجنوب مرفوض']) assert.throws(()=>apartmentFromRevision(ban,drawn),/لا تريد المدخل من الجنوب/,ban);
  for(const text of ['ليش المدخل مو من الجنوب؟','ليش المدخل ما يصير من الجنوب؟']) assert.throws(()=>apartmentFromRevision(text,drawn),error=>!/لا تريد/.test(error.message),text);
  // A court's size said by pronoun after the court is the court's, and a word that begins with «و» is quoted whole.
  for(const text of ['الفناء صغير، كبّره إلى 5 × 6 م','الفناء ضيق، وسّعه إلى 5 × 6 م','الفناء صغير، أبغاه 5×6','الفناء صغير، ودي يكون 5×6','كبّر الفناء شوي، يعني 5 × 6','لا تحذف الفناء، كبّره إلى 5 × 6 م','لا تحذف الفناء، خل مقاسه 5 × 6']) assert.deepEqual(rectOf(apartmentFromRevision(text,court45)),[5,6],text);
  assert.throws(()=>apartmentFromRevision('الفناء حلو، ودي المجلس أكبر',court45),/«ودي المجلس أكبر»/); assert.throws(()=>apartmentFromRevision('الفناء صغير، كبّر المجلس إلى 5 × 6',court45),/لا يشمل|المجلس/);
  // ... and so is a resize with no size in it, and the reason it goes (page checker, 27 December: the entrance beside it was refused with it).
  for(const text of ['الفناء صغير، كبّره شوي','الفناء ضيق، وسّعه شوي','الفناء صغير، أبيه أكبر','الفناء كبير، صغّره متر','الفناء صغير، كبّره 2 متر','الفناء كبير، نبيه أصغر']) {
    assert.throws(()=>apartmentFromRevision(text,court45),/^Error: لم يتغيّر شيء\. الفناء الآن 4 × 5 م\. .*أكبر فناء/,text);
    const both='انقل المدخل للشرق، و'+text, after=apartmentFromRevision(both,court45); assert.deepEqual([after.meta.acs_apartment.street_edge,rectOf(after),changeNote(both,court45,after)],['E',[4,5],'بقي الفناء 4 × 5 م. لتغييره اكتب مقاسه الصافي وحده.'],both); }
  for(const why of ['ما نحتاجه','ماله داعي','ما ينفعنا','ياخذ مساحة','لأنه ياخذ مساحة']) { const text='شيل الفناء، '+why, after=apartmentFromRevision(text,court45); assert.deepEqual([rectOf(after),changeNote(text,court45,after)],[undefined,'حذفنا الفناء الداخلي. لإعادته اكتب «أضف فناء 4 × 5 م».'],text); }
  { const text='المدخل من الشرق، أبغاه أوسع'; assert.match(changeNote(text,court45,apartmentFromRevision(text,court45)),/^لا يشمل هذا التعديل: «أبغاه أوسع»/); }
  // A refusal takes the court away only where it is said of the court and of nothing else (words checker, 27 December): «تغطية الفناء غير مطلوبة»,
  // «ما نبي الفناء يتغير» and «ما أستغني عن الفناء» drew the building without it, and a description with one of them was refused.
  const whole=tail=>apartmentFromBrief('عمارة سكنية 28×28 م، ثلاثة أدوار، شقتين في كل دور، المدخل من الجنوب، مع فناء داخلي، '+tail);
  for(const stays of ['حذف الفناء ممنوع','حذف الفناء غير مطلوب','حذف الفناء ما نبيه','حذف الفناء ماله داعي','إلغاء الفناء ممنوع','شيل الفناء ممنوع','تغيير الفناء غير مطلوب','تغطية الفناء غير مطلوبة','سقف الفناء ما نبيه','نافورة الفناء غير مطلوبة','البناء في الفناء ممنوع','باب على الفناء ما نبيه',
    'ما نبي الفناء يتغير','ما نبي الفناء ينحذف','ممنوع الفناء ينلمس','لا أريد الفناء يتأثر','مو لازم الفناء كبير','ما نبي الفناء ضيق','ما نبي الفناء كذا','لا أريد الفناء بهذا الحجم','ما أستغني عن الفناء','لا نستغني عن الفناء الداخلي','ما نقدر نستغني عن الفناء']) {
    const text='المدخل من الجنوب، و'+stays, after=apartmentFromRevision(text,court45);
    assert.deepEqual([after.meta.acs_apartment.street_edge,rectOf(after),changeNote(text,court45,after)],['S',[4,5],'بقي الفناء 4 × 5 م. لتغييره اكتب مقاسه الصافي وحده.'],text);
    assert.throws(()=>apartmentFromRevision(stays,court45),/^Error: (?:لا يشمل هذا التعديل: .*\. )?لم يتغيّر شيء\. الفناء الآن 4 × 5 م/,stays);
    assert.deepEqual([whole(stays).meta.acs_apartment.street_edge,rectOf(whole(stays))],['S',[4,5]],stays); }
  for(const goes of ['الفناء غير مطلوب','الفناء ما نبيه','الفناء الداخلي ماله داعي','ما نبي الفناء','ما نبي فناء أبدا','ما نبي الفناء خلاص','ما نبي الفناء لأنه ياخذ مساحة','ما نبي الفناء وسط المبنى','ما نبي الفناء احذفه','ما نحتاج الفناء احذف الفناء','لا نحتاج إلى الفناء','نستغني عن الفناء','بدون الفناء الداخلي','شيل الفناء لا هنت','شيل الفناء ما نبيه','مو لازم الفناء، احذفوه','خلاص ما نبي فناء، امسحوه','ما نبي الفناء، احذفوه من المخطط','ما فيه مشكلة احذفوا الفناء']) {
    const after=apartmentFromRevision(goes,court45); assert.deepEqual([after.meta.acs_apartment.street_edge,rectOf(after),changeNote(goes,court45,after)],['N',undefined,'حذفنا الفناء الداخلي. لإعادته اكتب «أضف فناء 4 × 5 م».'],goes); }
  // What the page always took for a refusal is one whatever word follows (both checkers, 27 December): «بدون فناء تتكون من ثلاثة أدوار» drew a
  // court, or took the building's 20×25 for its size, and «احذف الفناء يعطيك العافية» left it. Never a court added by words that refuse one.
  for(const none of ['بدون فناء تتكون من ثلاثة أدوار','بدون فناء تصميم حديث','بدون فناء تشطيب فاخر','بدون فناء يكون الدرج في الوسط','بدون فناء تكون الشقق واسعة','بدون فناء داخلي تتوزع الشقق حول الدرج','بدون فناء يعني استغلال كامل المساحة','بدون فناء مسقوف','بلا فناء تضم مصعدًا','لا يوجد بها فناء يوجد بها مصعد','من غير فناء يكون المدخل واسع','لا أريد فناء تكون الشقق واسعة','ما أبي فناء كبير'])
    { const a=apartmentFromBrief('عمارة سكنية 28×28 م، ثلاثة أدوار، شقتين في كل دور، المدخل من الجنوب، '+none).meta.acs_apartment; assert.deepEqual([a.street_edge,a.courtyard],['S',undefined],none); }
  { const a=apartmentFromBrief('أبي عمارة سكنية بدون فناء تكون 20×25 وثلاثة أدوار').meta.acs_apartment; assert.deepEqual([a.width_m,a.depth_m,a.courtyard],[20,25,undefined]); }
  for(const goes of ['احذف الفناء يعطيك العافية','احذف الفناء تسلم','احذف الفناء الكبير','شيل الفناء ياخذ مساحة كبيرة','شيل الفناء مو ضروري','نبي نشيل الفناء\nتسلم','خلونا نشيل الفناء','بدون فناء يعطيك العافية','بدون فناء تكون الشقق أوسع','بدون فناء كبير','ما أبي فناء كبير','ما أبي الفناء كبير وما له فايدة']) {
    assert.equal(rectOf(apartmentFromRevision(goes,court45)),undefined,goes);
    for(const plan of [court45,drawn]) { const a=apartmentFromRevision('المدخل من الجنوب و'+goes,plan).meta.acs_apartment; assert.deepEqual([a.street_edge,a.courtyard],['S',undefined],goes); } }
  // A courtesy or another's wish before the verb is no doubt about it; a negation on it still is.
  for(const lead of ['لو سمحت تشيل','ما عليك أمر تشيل','لا هنت نشيل','يا مهندس نحذف','تكفى تحذف','المالك يبي نشيل','خلاص نحذف']) assert.equal(rectOf(apartmentFromRevision(lead+' الفناء',court45)),undefined,lead);
  for(const lead of ['لو سمحت لا تشيل','المالك ما يبي نشيل','ليش تبي تشيل','يا مهندس لا تحذف','خلاص ما نبي نشيل','ما عليك أمر لا تشيل','لا يا أخي تشيل','يا خوفي تشيل']) assert.throws(()=>apartmentFromRevision(lead+' الفناء',court45),/^Error: لم يتغيّر شيء\. الفناء الآن 4 × 5 م/,lead);
  // «ما أبي الفناء مسقوف» says only what it is not to be: the court stays at its own size, and is never answered as one asked for with a roof.
  { const court46=apartmentFromBrief('عمارة سكنية 28×28 م، ثلاثة أدوار، شقتين في كل دور، المدخل من الشمال، مع فناء داخلي 4 × 6 م');
    for(const kept of ['ما أبي الفناء مسقوف','ما نبي الفناء مسقوف','ما أبي الفناء يتغير','لا أريد الفناء ضيقًا','ما أبي الفناء بهذا الشكل']) {
      assert.deepEqual(rectOf(apartmentFromRevision('المدخل من الجنوب و'+kept,court46)),[4,6],kept);
      assert.throws(()=>apartmentFromRevision(kept,court46),/^Error: لم يتغيّر شيء\. الفناء الآن 4 × 6 م/,kept);
      assert.deepEqual(rectOf(whole(kept)),[4,5],kept); } }
  // The size said after it is the one he wants, and a whole description in the dialog asks for its court.
  for(const text of ['ما أبي الفناء صغير، خله 5×6','ما أبي الفناء صغير خله 5×6','ما نبي الفناء بهالصغر خله 5×6']) assert.deepEqual(rectOf(apartmentFromRevision(text,court45)),[5,6],text);
  assert.deepEqual(rectOf(apartmentFromRevision('عمارة سكنية 28×28 م، ثلاثة أدوار، شقتين في كل دور، المدخل من الجنوب، مع فناء داخلي، ما يحتاج الفناء سقف',drawn)),[4,5]);
  assert.equal(rectOf(apartmentFromRevision('ما أبي الفناء 4×4',court45)),undefined);
  for(const text of ['ما نبي الفناء يتغير','لا نريد الفناء يصغر','ما نبي فناء ياخذ مساحة']) assert.equal(rectOf(apartmentFromRevision('المدخل من الجنوب و'+text,drawn)),undefined,text);
  { const text='أضف فناء 4×5 بدون سقف زجاجي', after=apartmentFromRevision(text,drawn); assert.deepEqual([rectOf(after),changeNote(text,drawn,after)],[[4,5],''],text); }
  // A second thing after «ولا» is refused only where the first is (words checker, 27 December): «لا تحذف الدرج ولا الفناء» took the court away.
  for(const keeps of ['لا تحذف الدرج ولا الفناء','لا تلمس الدرج ولا الفناء','ولا تلمس المصعد ولا الفناء','بدون ما يتأثر الدرج ولا الفناء','لا الفناء']) {
    const text='انقل المدخل للجنوب '+keeps, after=apartmentFromRevision(text,court45); assert.deepEqual([after.meta.acs_apartment.street_edge,rectOf(after)],['S',[4,5]],text); }
  for(const keeps of ['لا تنسون المصعد ولا الفناء','ما نبي المطبخ على الشارع ولا الفناء']) assert.deepEqual(rectOf(whole(keeps)),[4,5],keeps);
  assert.throws(()=>apartmentFromRevision('لا تحذف الدرج ولا الفناء',court45),/^Error: لم يتغيّر شيء\. الفناء الآن 4 × 5 م/);
  for(const goes of ['ما نبي قبو ولا فناء','ما نبي المسبح ولا الفناء','لا نريد ملحق ولا مسبح ولا فناء','بدون قبو ولا فناء']) {
    assert.equal(rectOf(apartmentFromRevision('المدخل من الجنوب، '+goes,drawn)),undefined,goes);
    assert.equal(rectOf(apartmentFromBrief('عمارة سكنية 28×28 م، ثلاثة أدوار، شقتين في كل دور، المدخل من الجنوب، '+goes)),undefined,goes); }
  for(const goes of ['ما نبي قبو ولا فناء','ما نبي المسبح ولا الفناء']) assert.equal(rectOf(apartmentFromRevision(goes,court45)),undefined,goes);
  // The street's width is taken out before the court's size is read, and what is said of its roof stays: a court with a roof was drawn open with no word.
  for(const text of ['الشارع عرضه 20 م، أبي الفناء مسقوف','أبي فناء مسقوف، الشارع عرضه 20 م','المدخل على الشارع الجنوبي عرض 20 وخل الفناء مسقوف']) for(const read of [()=>apartmentFromRevision(text,court45),()=>apartmentFromRevision(text,drawn),()=>apartmentFromBrief('عمارة سكنية 28×28 م، ثلاثة أدوار، شقتين في كل دور، '+text)]) assert.throws(read,/طلبت فناءً مسقوفاً/,text);
  assert.deepEqual(rectOf(apartmentFromRevision('الشارع من الجنوب وأبي فناء عرض 5 وطول 6',court45)),[5,6]);
  { const a=apartmentFromRevision('المدخل من الجنوب مع فناء داخلي، على شارع 15\nعمارة سكنية 28×28 م',drawn).meta.acs_apartment; assert.deepEqual([a.street_edge,rectOf({meta:{acs_apartment:a}})],['S',[4,5]]); }
  // «ما فيه فناء» with a request after it says what is missing, and is no refusal.
  for(const asks of ['ما فيه فناء، أضف فناء','ما فيه فناء أضفه','مخططي القديم ما فيه فناء وأبي فناء','المبنى بدون فناء، أضف فناء','لا يوجد فناء، أضف فناء']) assert.deepEqual(rectOf(apartmentFromRevision(asks,drawn)),[4,5],asks);
  assert.deepEqual(rectOf(apartmentFromRevision('ما فيه فناء، أضف فناء 5×6',drawn)),[5,6]);
  // The size after a refusal ends in a full stop too, a refusal never runs over a line, and a removal kept for later is none.
  assert.deepEqual(rectOf(apartmentFromRevision('ما أبي الفناء صغير، خله 5×6. شكرا',court45)),[5,6]);
  assert.equal(rectOf(apartmentFromRevision('ابيك تشيل الفناء\nلا تغير المدخل',court45)),undefined);
  assert.equal(apartmentFromBrief('عمارة سكنية 22×25 م، ثلاثة أدوار، شقتين في كل دور\nالمدخل من الشرق\nغير مطلوب: قبو').meta.acs_apartment.street_edge,'E');
  { const form=court=>apartmentFromBrief('النوع: عمارة سكنية\nالمقاس: 28×28 م\nعدد الأدوار: 3\nالشقق: شقتين في كل دور\nالمدخل: الجنوب\nقبو: لا\nفناء: '+court).meta.acs_apartment; assert.deepEqual([form('نعم').street_edge,rectOf({meta:{acs_apartment:form('نعم')}})],['S',[4,5]]); }
  for(const later of ['يمكن نحذف الفناء بعدين','ممكن نحذف الفناء لو احتجنا','أنت تبي تحذف الفناء؟']) assert.throws(()=>apartmentFromRevision(later,court45),/^Error: لم يتغيّر شيء\. الفناء الآن 4 × 5 م/,later);
  // «إذا ممكن» before an order is a courtesy; «إذا» alone still asks.
  for(const text of ['المدخل من الجنوب إذا ممكن احذف الفناء','المدخل من الجنوب، إذا سمحت احذف الفناء']) { const a=apartmentFromRevision(text,court45).meta.acs_apartment; assert.deepEqual([a.street_edge,a.courtyard],['S',undefined],text); }
  assert.throws(()=>apartmentFromRevision('إذا احذف الفناء وش يصير',court45),/^Error: لم يتغيّر شيء/);
  // What the building does not have («المبنى ما فيه قبو») asks for nothing, before the change or after it; what it is to have still stops it.
  for(const thing of ['قبو','مسبح','ملحق']) for(const none of ['ما فيه '+thing,'المبنى ما فيه '+thing,'العمارة ما فيها '+thing]) for(const text of [none+'، المدخل من الجنوب','المدخل من الجنوب. '+none])
    assert.equal(apartmentFromRevision(text,court45).meta.acs_apartment.street_edge,'S',text);
  for(const text of ['المدخل من الجنوب، نبي قبو','المدخل من الجنوب، الدور فيه قبو']) assert.throws(()=>apartmentFromRevision(text,court45),/يتضمن وصفك قبواً/,text);
  // «المدخل وليس الفناء» names what is not to be touched (sixteenth look, 27 December): it took the court away without a word.
  for(const contrast of ['وليس الفناء','وليس من الفناء','ليس الفناء','وليست الباحة الداخلية']) {
    const text='انقل المدخل للجنوب '+contrast, after=apartmentFromRevision(text,court45); assert.deepEqual([after.meta.acs_apartment.street_edge,rectOf(after)],['S',[4,5]],text); }
  for(const contrast of ['غيّر المدخل وليس الفناء','أقصد المدخل وليس الفناء','احذف الحديقة وليس الفناء','كبّر الصالة وليس الفناء']) assert.throws(()=>apartmentFromRevision(contrast,court45),/لم يتغيّر شيء\. الفناء الآن 4 × 5 م/,contrast);
  for(const none of ['ليس فيها فناء','وليس فيها فناء','الفناء ليس مطلوبًا','بدون فناء']) assert.equal(rectOf(apartmentFromBrief('عمارة سكنية 28×28 م، ثلاثة أدوار، '+none)),undefined,none);
  // «ما فيه فناء» over a building without one is what he misses, unless he says that it suits him.
  for(const missed of ['ما فيه فناء','ما فيه فناء، ممكن تضيفونه؟','ما فيه فناء، نحتاجه للتهوية','ما فيه فناء، حطوا واحد','ما فيه فناء، نسيتوه','التصميم حلو بس ما فيه فناء','المخطط ما فيه فناء مع إنه مكتوب في الوصف','ما فيه فناء. أضفه']) assert.deepEqual(rectOf(apartmentFromRevision(missed,drawn)),[4,5],missed);
  for(const suits of ['ما فيه فناء وما نبيه','ما فيه فناء، تمام كذا','ما فيه فناء ولا نحتاجه','احذف الفناء']) assert.throws(()=>apartmentFromRevision(suits,drawn),/لا يوجد فناء في هذا المبنى\. لإضافته اكتب «أضف فناء داخلي»\./,suits);
  for(const [text,court] of [['المدخل من الجنوب، ما فيه فناء، ممكن تضيفه',[4,5]],['المدخل من الجنوب، ما فيه فناء',undefined],['ما فيه فناء والمدخل أبيه من الجنوب',undefined]]) { const after=apartmentFromRevision(text,drawn); assert.deepEqual([after.meta.acs_apartment.street_edge,rectOf(after)],['S',court],text); }
  assert.equal(changeNote('المدخل من الجنوب، ما فيه فناء',drawn,apartmentFromRevision('المدخل من الجنوب، ما فيه فناء',drawn)),'لا يوجد فناء في هذا المبنى. لإضافته اكتب «أضف فناء داخلي».');
  assert.deepEqual(rectOf(apartmentFromRevision('أضف فناء داخلي',drawn)),[4,5]);
  // A second entrance after a dash, a bracket, a number or no mark at all does not take the main one with it.
  for(const second of ['المدخل من الجنوب - مدخل السيارات من الشرق','المدخل من الجنوب / مدخل السيارات من الشرق','المدخل الرئيسي جنوب (مدخل السيارات شرق)','المدخل الرئيسي من الجنوب مدخل الخدمة من الشمال','انقل المدخل للجنوب + مدخل الخدمة من الشرق','1- المدخل من الجنوب 2- مدخل السيارات من الشرق']) {
    const after=apartmentFromRevision(second,court45); assert.deepEqual([after.meta.acs_apartment.street_edge,rectOf(after)],['S',[4,5]],second); assert.match(changeNote(second,court45,after),/^لا يشمل هذا التعديل: «مدخل (?:السيارات|الخدمة) [^()»]+»، فلم نغيّر بسببه شيئًا\./,second); }
  // «نحذف الفناء» is an order only where the sentence is that order (seventeenth look, 27 December): a question, a doubt or somebody else's words
  // took the court away. What is not sure is told, with the words that would do it.
  for(const doubt of ['نحذف الفناء ولا نخليه','نحذف الفناء ولا لا','نلغي الفناء ولا نصغره','نزيل الفناء أم نبقيه','نحذف الفناء أم لا','نحذف الفناء إذا ما يناسب','نحذف الفناء وش يصير للتهوية','نحذف الفناء يأثر على التهوية','نحذف الفناء مستحيل','نحذف الفناء بكرة','نحذف الفناء بعد التجربة','نحذف الفناء. وش رايكم؟','المهندس قال: نحذف الفناء. أنا أبيه يبقى','يقولون: نحذف الفناء، وأنا رافض','نحذف الفناء الداخلي والا نخليه للتهوية وضوء الشقق اللي بالوسط؟',
    'حذف الفناء: لا','حذف الفناء؟ لا','حذف الفناء = لا','إلغاء الفناء: غير مطلوب','حذف الفناء؟ مستحيل','حذف الفناء فكرة سيئة','إلغاء الفناء، ما أوافق','الاقتراح: حذف الفناء، ما وافقت','الفناء: لا، خلوه','الفناء: لا، اتركوه كما هو','الفناء: لا، لا تحذفوه']) {
    assert.throws(()=>apartmentFromRevision(doubt,court45),/لم يتغيّر شيء\. الفناء الآن 4 × 5 م/,doubt);
    const both='انقل المدخل للجنوب، '+doubt, after=apartmentFromRevision(both,court45); assert.deepEqual([after.meta.acs_apartment.street_edge,rectOf(after)],['S',[4,5]],both); assert.match(changeNote(both,court45,after),/بقي الفناء 4 × 5 م\. (?:لحذفه اكتب «احذف الفناء»|لتغييره اكتب مقاسه الصافي وحده)\./,both); }
  for(const order of ['نحذف الفناء','نحذف الفناء عشان المساحة','نحذف الفناء لو سمحتم','نلغي الفناء وننقل المدخل للجنوب','حذف الفناء: نعم','المدخل من الجنوب، ونشيل الفناء','الفناء: لا','الفناء: لا، شكرا']) {
    const after=apartmentFromRevision(order,court45); assert.equal(rectOf(after),undefined,order); assert.match(changeNote(order,court45,after),/^حذفنا الفناء الداخلي\. لإعادته اكتب «أضف فناء 4 × 5 م»\./,order); }
  assert.match(changeNote('المدخل من الجنوب، نحذف الفناء بكرة',court45,apartmentFromRevision('المدخل من الجنوب، نحذف الفناء بكرة',court45)),/بقي الفناء 4 × 5 م\. لحذفه اكتب «احذف الفناء»\./);
  // «الفناء: لا يوجد، ضيفوه» asks for one; where it is drawn, the page does not say that those words changed nothing.
  for(const wish of ['الفناء: لا يوجد، ضيفوه','الفناء: لا يوجد. أضيفوه لو سمحتم','فناء: ما فيه، نبيه','فناء: لا يوجد، نبي واحد','ما فيه فناء، حطوا واحد','ما فيه فناء، نبي واحد','ما فيه فناء، أريد واحدًا','ما فيه فناء، نسيتوه','ما فيها فناء، سوّ لنا واحد في الوسط']) {
    const after=apartmentFromRevision(wish,drawn); assert.deepEqual([rectOf(after),changeNote(wish,drawn,after)],[[4,5],''],wish); }
  // The side he names is there already, and the court is only to stay: he is answered about the entrance.
  for(const same of ['انقل المدخل للشمال وليس الفناء','المدخل من الشمال ولا تغيّر الفناء','المدخل من الشمال والفناء زي ما هو']) assert.throws(()=>apartmentFromRevision(same,court45),/لم يتغيّر شيء: المدخل من الشمال الآن/,same);
  assert.throws(()=>apartmentFromRevision('المدخل من الشمال وكبّر الفناء شوي',court45),/لم يتغيّر شيء\. الفناء الآن 4 × 5 م\. اكتب ما تريده/);
  // Whatever joins them, a remark of what stands beside the entrance leaves the side, and is named.
  for(const [text,named] of [['المدخل من الجنوب - نبي مظلة على المدخل','نبي مظلة على المدخل'],['المدخل من الجنوب / المصعد عند المدخل','المصعد عند المدخل'],['المدخل من الجنوب (نبي مظلة على المدخل)','نبي مظلة على المدخل'],['انقل المدخل للجنوب + البلكونات على الشارع','البلكونات على الشارع'],['1- المدخل من الجنوب 2- نبي مظلة على المدخل','نبي مظلة على المدخل'],['المجلس جنب المدخل - المدخل من الجنوب','المجلس جنب المدخل'],['انقل المدخل للجنوب بحيث يكون الدرج قدام المدخل','بحيث يكون الدرج قدام المدخل'],
    ['المدخل من الجنوب ومدخل من الغرب للخدمة','مدخل من الغرب للخدمة'],['المدخل الرئيسي من الجنوب، ومدخل من الشرق للسيارات','مدخل من الشرق للسيارات']]) {
    const after=apartmentFromRevision(text,court45); assert.deepEqual([after.meta.acs_apartment.street_edge,rectOf(after)],['S',[4,5]],text); assert.match(changeNote(text,court45,after),/^لا يشمل هذا التعديل: /,text); assert.ok(changeNote(text,court45,after).includes('«'+named+'»'),text+': '+changeNote(text,court45,after)); }
  for(const text of ['المدخل من الجنوب والشرق','المدخل من الجنوب أو الشرق']) assert.throws(()=>apartmentFromRevision(text,court45),/أكثر من جهة/,text);
  assert.equal(apartmentFromBrief('عمارة سكنية 24×26 ثلاثة أدوار، المدخل الرئيسي من الشرق ومدخل من الغرب للخدمة').meta.acs_apartment.street_edge,'E');
  // The way back is one this building takes: none is offered where none fits.
  const small=apartmentFromBrief('عمارة سكنية 22×22 م، ثلاثة أدوار، شقتين في كل دور، المدخل من الشمال');
  { const text='المدخل من الجنوب، ما فيه فناء', after=apartmentFromRevision(text,small); assert.equal(changeNote(text,small,after,his=>askForCourt(after,his)),'لا يوجد فناء في هذا المبنى.'); assert.equal(askForCourt(after),''); }
  for(const size of [undefined,[4,5],[5,6],[5,4]]) { const words=askForCourt(drawn,size); assert.ok(rectOf(apartmentFromRevision(words,drawn)),words); }
  // One line of a form answers for itself: «ملحق: بدون», then the entrance or the court on the next line.
  for(const no of ['بدون','بلا','من دون','ما نبي','لا أريد','لا يوجد','غير مطلوب']) for(const thing of ['ملحق','مسبح','قبو','- القبو','3- قبو']) {
    const site=apartmentFromBrief('عمارة سكنية\nمقاس المبنى: 28×28 م\nعدد الأدوار: 3\n'+thing+': '+no+'\nالمدخل من الجنوب'); assert.equal(site.meta.acs_apartment.street_edge,'S',thing+' '+no);
    const court=apartmentFromBrief('عمارة سكنية\nمقاس المبنى: 28×28 م\nعدد الأدوار: 3\n'+thing+': '+no+'\nفناء داخلي 4×5'); assert.deepEqual(rectOf(court),[4,5],thing+' '+no); }
  assert.equal(apartmentFromRevision('الفناء بدون\nالمدخل من الشرق',court45).meta.acs_apartment.street_edge,'E');
  for(const line of ['فناء: لا','الفناء: لا يوجد','الفناء: بدون','- فناء: غير مطلوب','الفناء: ما نبيه','2- فناء داخلي: لا يوجد','الفناء الداخلي - ما نبيه','قبو: بدون\nفناء - لا']) assert.equal(rectOf(apartmentFromBrief('عمارة سكنية\nمقاس المبنى: 28×28 م\nعدد الأدوار: 3\n'+line+'\nالمدخل: جنوب')),undefined,line);
  for(const line of ['فناء: نعم','الفناء: 4×5']) assert.deepEqual(rectOf(apartmentFromBrief('عمارة سكنية\nمقاس المبنى: 28×28 م\nعدد الأدوار: 3\n'+line+'\nالمدخل: جنوب')),[4,5],line);
  // «بعدين» between two orders is "then"; at the end, or after «يمكن», it puts the removal off.
  assert.equal(rectOf(apartmentFromRevision('أبيك تحذف الفناء بعدين تنقل المدخل للجنوب',court45)),undefined);
  for(const later of ['المدخل من الجنوب، يمكن نحذف الفناء بعدين','المدخل من الجنوب ويمكن نحذف الفناء بعدين ونشوف']) assert.deepEqual(rectOf(apartmentFromRevision(later,court45)),[4,5],later);
  // «خلف العمارة من الشمال» is where the parking or the neighbour is: «لف العمارة» was read inside it, as the side of the entrance.
  for(const behind of ['والمواقف خلف العمارة من الشمال','خلف المبنى من الشمال جار','والمسجد خلف العمارة شمال','مواقف خلف المبنى من الجهة الشمالية'])
    for(const [front,side,source] of [['المدخل من الجنوب، ','S','text'],['الشارع جنوبي، ','S','text'],['','N','assumed']]) {
      const a=apartmentFromBrief('عمارة سكنية 22×25 م، ثلاثة أدوار، شقتين في كل دور، '+front+behind).meta.acs_apartment; assert.deepEqual([a.street_edge,a.understanding.entrance.source],[side,source],front+behind); }
  for(const text of ['احذف الفناء، وفيه جار خلف العمارة من الجنوب']) { const after=apartmentFromRevision(text,court45); assert.deepEqual([after.meta.acs_apartment.street_edge,rectOf(after)],['N',undefined],text); }
  for(const [text,side] of [['لف المبنى للشرق','E'],['وجه العمارة للجنوب','S'],['لو سمحت لف العمارة على الغرب','W'],['خلاص دور المبنى للشرق','E']]) assert.equal(apartmentFromRevision(text,drawn).meta.acs_apartment.street_edge,side,text);
  // What asks for nothing new does not stop the change: what he keeps, how he opens, what he likes.
  for(const keep of ['ولا تلمس الشقق','ولا يتغير شي غيره','ولا تنقص عدد الشقق','ولا تزيد عدد الأدوار','ولا تنسى المصعد','وبدون قبو','وبدون مسبح','وبدون ما تتأثر الشقق','بس لا تلمس المطبخ','والشقق خلها','والغرف خلها زي ما هي','والدرج خله مكانه','والدرج لا تلمسه','والغرف ما تتأثر'])
    for(const [change,edge,court] of [['المدخل من الجنوب','S',[4,5]],['احذف الفناء','N',undefined],['خل الفناء 5×6','N',[5,6]]]) {
      const text=change+' '+keep, after=apartmentFromRevision(text,court45); assert.deepEqual([after.meta.acs_apartment.street_edge,rectOf(after)],[edge,court],text); assert.doesNotMatch(changeNote(text,court45,after),/لا يشمل|لم نفهم/,text); }
  for(const text of ['عندي تعديل، المدخل من الجنوب','تعديل بسيط، المدخل من الجنوب','أبغى تعديل بسيط، المدخل من الجنوب','التعديل المطلوب، المدخل من الجنوب','أرجو التعديل، المدخل من الجنوب','الشقق حلوة، بس المدخل من الجنوب','الغرف ممتازة بس المدخل من الجنوب','توزيع الغرف ممتاز، المدخل من الجنوب','الأدوار تمام، المدخل من الجنوب']) {
    const after=apartmentFromRevision(text,court45); assert.deepEqual([after.meta.acs_apartment.street_edge,changeNote(text,court45,after)],['S',''],text); }
  // What is only spoken of does not stop it either, and is named beside it. What is asked for still does.
  for(const [text,named] of [['المدخل من الجنوب وتأكد من الدرج','«تأكد من الدرج»'],['المدخل من الجنوب، عجبتني الشقق','«عجبتني الشقق»']]) {
    const after=apartmentFromRevision(text,court45); assert.equal(after.meta.acs_apartment.street_edge,'S',text); assert.ok(changeNote(text,court45,after).startsWith('لا يشمل هذا التعديل: '+named+'، فلم نغيّر بسببه شيئًا.'),changeNote(text,court45,after)); }
  for(const text of ['المدخل من الجنوب، كبّر المجلس','المدخل من الجنوب ومسبح','المدخل من الجنوب والقبو','المدخل من الجنوب ولا تنقص الشقق وأضف مصعد']) assert.throws(()=>apartmentFromRevision(text,court45),/لا يشمل تغيير|لا ترسم المسودة المجانية مسبحاً|يتضمن وصفك قبواً/,text);
  // What is asked for besides it is named in his words, with what this change is for: the entrance moves (checker, 27 December: 24 of 48 ordinary
  // sentences the live page had made were refused whole for a part it did not know).
  const beyond='، فلم نغيّر بسببه شيئًا. هذا التعديل للفناء الداخلي وجهة المدخل والمصعد فقط، ولغيرها اكتب وصفًا جديدًا.';
  for(const [text,named] of [['المدخل من الجنوب ونبي الدرج أوسع','«نبي الدرج أوسع»'],['المدخل من الجنوب والغرف أكبر','«الغرف أكبر»'],['المدخل من الجنوب والدرج قدامه','«الدرج قدامه»'],['المدخل من الجنوب وخل المطبخ حلو','«خل المطبخ حلو»'],
    ['المدخل من الجنوب والارتفاع 4 متر واللون أبيض','«الارتفاع 4 متر» و«اللون أبيض»'],['المدخل من الجنوب والمجلس في الوسط','«المجلس في الوسط»'],['المدخل من الجنوب والدرج عند المدخل','«الدرج عند المدخل»'],['المدخل من الجنوب والمجلس يطل على الفناء','«المجلس يطل على الفناء»']]) {
    const after=apartmentFromRevision(text,court45); assert.deepEqual([after.meta.acs_apartment.street_edge,rectOf(after)],['S',[4,5]],text); assert.equal(changeNote(text,court45,after),'لا يشمل هذا التعديل: '+named+beyond,text); }
  { const text='المدخل من الجنوب أبيض', after=apartmentFromRevision(text,court45); assert.equal(after.meta.acs_apartment.street_edge,'S'); assert.match(changeNote(text,court45,after),/^نفّذنا من «المدخل من الجنوب أبيض» ما يخص جهة المدخل أو الفناء فقط\. هذا التعديل للفناء/); }
  // Where nothing moves the rest is named too, and what is placed beside the entrance, the street or the court says nothing of theirs.
  for(const [text,told] of [['المدخل من الشمال والمجلس أوسع',/^لا يشمل هذا التعديل: «المجلس أوسع»\. لم يتغيّر شيء: المدخل من الشمال الآن/],['خل المجلس على الشارع الشرقي',/^لا يشمل هذا التعديل: «خل المجلس على الشارع الشرقي»\. يمكنك تعديل الفناء/],['حط شجرة في الفناء',/^لا يشمل هذا التعديل: «حط شجرة في الفناء»\. يمكنك تعديل الفناء/],
    ['مدخل السيارات من الشرق',/^لا يشمل هذا التعديل: «مدخل السيارات من الشرق»/],['كبّر الصالة جنب الفناء إلى 5×6',/^لا يشمل هذا التعديل: «كبر الصالة جنب الفناء/]]) assert.throws(()=>apartmentFromRevision(text,court45),error=>told.test(error.message),text);
  // What he wants kept, in any of the ways to say it: made, and what moved with the entrance said.
  for(const kept of ['مع الحفاظ على الغرف','مع الحفاظ على توزيع الغرف','بدون تغيير الغرف','بدون المساس بالغرف','وخل الغرف زي ما هي','وخل المجلس مكانه','والغرف على حالها','والغرف كما هي','بس المجلس خله مكانه','والباقي خله','وما أبي المجلس يتحرك']) {
    const text='المدخل من الجنوب '+kept, after=apartmentFromRevision(text,court45); assert.deepEqual([after.meta.acs_apartment.street_edge,changeNote(text,court45,after)],['S','بقيت مقاسات المبنى وأدواره وشققه كما هي، وتغيّر توزيع الغرف مع جهة المدخل.'],text); }
  for(const kept of ['مع الحفاظ على الدرج والمصعد','ولا تلمس الدرج والمصعد','والدرج والمصعد مكانهم']) { const text='المدخل من الجنوب '+kept; assert.match(changeNote(text,court45,apartmentFromRevision(text,court45)),/^تغيّر موضع الدرج والمصعد مع جهة المدخل/,text); }
  // A negation counts where it stands on the verb itself, and not where it is a courtesy or said of something else.
  for(const text of ['لا هنت ممكن تنقل المدخل للجنوب','ما عليك أمر تنقل المدخل للجنوب','المدخل مو مناسب أبيك تنقل المدخل للجنوب','المدخل الحالي ما يصلح نبي نقل المدخل للجنوب','لا أبي الشمال أبي تنقل المدخل للجنوب','لا يوجد مانع من نقل المدخل للجنوب','ما عندي تعديل غير نقل المدخل للجنوب','لا تغير شي غير نقل المدخل للجنوب','مافي مشكلة تنقل المدخل للجنوب'])
    assert.equal(apartmentFromRevision(text,court45).meta.acs_apartment.street_edge,'S',text);
  for(const text of ['ما عليك أمر احذف الفناء','لا هنت احذف الفناء','يا مهندس لا هنت شيل الفناء','المساحة ما تكفي احذف الفناء','ما له فايدة احذف الفناء','الجو حار وما نستخدمه احذف الفناء','ما عجبني الشكل احذف الفناء','مو محتاج له احذف الفناء','بدون زعل احذف الفناء','الشقق مو كبيرة احذف الفناء','ما نبيه احذف الفناء','لا مانع عندي تشيل الفناء'])
    assert.equal(apartmentFromRevision(text,court45).meta.acs_apartment.courtyard,undefined,text);
  for(const text of ['إياك تنقل المدخل للجنوب','لا داعي لنقل المدخل للجنوب','ما له داعي تنقل المدخل للجنوب','ما يحتاج ننقل المدخل للجنوب','ما أبيك تنقل المدخل للجنوب','من غير نقل المدخل للجنوب','أرفض فكرة نقل المدخل للجنوب','لا تفكر تنقل المدخل للجنوب']) assert.throws(()=>apartmentFromRevision(text,court45),/لا تريد المدخل من الجنوب/,text);
  for(const text of ['ما أبي أحذف الفناء','ما أقدر أحذف الفناء','هل أقدر أحذف الفناء؟','كيف أحذف الفناء؟','ما قررنا نشيل الفناء','ما أحتاج تحذف الفناء','لا تحاول تحذف الفناء','لا تقوم بحذف الفناء']) assert.throws(()=>apartmentFromRevision(text,court45),/^Error: لم يتغيّر شيء\. الفناء الآن 4 × 5 م/,text);
  // «شيل» is an order and a noun.
  for(const text of ['كم سعر شيل الفناء','ما رأيك في شيل الفناء','هل يمكن شيل الفناء؟','أرفض شيل الفناء','لا أنصح بشيل الفناء']) assert.throws(()=>apartmentFromRevision(text,court45),/^Error: لم يتغيّر شيء\. الفناء الآن 4 × 5 م/,text);
  for(const text of ['ما نستخدمه شيل الفناء','مو محتاجين له شيل الفناء','مو مشكلة شيل الفناء','المدخل من الجنوب وليش ما نحذف الفناء؟']) assert.equal(rectOf(apartmentFromRevision(text,court45)),undefined,text);
  // «ما أبيه ضيق» is of its width, and rules no side out.
  for(const text of ['المدخل من الجنوب ما أبيه ضيق','المدخل من الجنوب ما نبيه يكشف الصالة','المدخل من الجنوب ما أبغاه بعيد عن الدرج']) assert.equal(apartmentFromRevision(text,court45).meta.acs_apartment.street_edge,'S',text);
  assert.equal(apartmentFromBrief('عمارة سكنية 28 × 28 م، ثلاثة أدوار، المدخل من الشرق ما أبيه ضيق').meta.acs_apartment.street_edge,'E');
  for(const text of ['المدخل من الجنوب ما أبيه','المدخل من الجنوب ما أبيه أبدا','المدخل من الجنوب مرفوض']) assert.throws(()=>apartmentFromRevision(text,court45),/لا تريد المدخل من الجنوب/,text);
  // The stair and the lift stand in the middle of every draft: saying so with the side is no request this change refuses.
  for(const text of ['المدخل من الشرق والدرج في الوسط','المدخل من الشرق والدرج والمصعد في الوسط','المدخل من الشرق وخل الدرج بالوسط','المدخل من الشرق، المصعد والدرج في وسط العمارة','المدخل من الشرق والدرج في النص','المدخل من الشرق والدرج وسط العمارة']) {
    const moved=apartmentFromRevision(text,drawn), stair=moved.floors.level_0.rooms.find(room=>/درج/.test(room.name)).rect;
    assert.deepEqual([moved.meta.acs_apartment.street_edge,changeNote(text,drawn,moved)],['E',''],text);
    for(const [at,size,whole] of [[stair[0],stair[2],moved.site.w],[stair[1],stair[3],moved.site.d]]) assert.ok(Math.abs(at+size/2-whole/2)<whole/4,'the stair is in the middle');
  }
  assert.match(changeNote('المدخل من الشرق والدرج والمصعد مكانهم',drawn,apartmentFromRevision('المدخل من الشرق والدرج والمصعد مكانهم',drawn)),/تغيّر موضع الدرج والمصعد مع جهة المدخل/);
  assert.deepEqual(apartmentFromRevision('كبّر الفناء إلى 5×6',court45).meta.acs_apartment.courtyard.rect_m.slice(2),[5,6]);
  assert.equal(same(apartmentFromRevision('احذف الفناء',court45),drawn),true); assert.throws(()=>apartmentFromRevision('كبّر المجلس جنب الفناء',court45),/^Error: لا يشمل هذا التعديل: «كبر المجلس جنب الفناء»\./);
  // Words that name no building, with his own on the screen: what can be changed.
  for(const text of ['مرحبا','السلام عليكم','كم تكلفة البناء؟','ممكن مساعدة؟']) { assert.equal(isChange(text,drawn),true,text); assert.throws(()=>apartmentFromRevision(text,drawn),/يمكنك تعديل الفناء أو تحديد جهة المدخل/,text); }
  const store={meta:{acs_warehouse:{}}};
  assert.equal(isChange('عدّل الأرصفة',store),true); assert.throws(()=>apartmentFromRevision('عدّل الأرصفة',store),/على الشاشة مستودع.*اكتب وصفه كاملًا من جديد/);
  // The example villa, or a file he opened, is not an apartment building: «كبّر المسبح» was answered «هذا تعديل على
  // عمارة سكنية … ارسم عمارتك أولاً», and doing so led to a second refusal (checker, 26 December).
  const refused=(text,shown)=>{ try{ apartmentFromRevision(text,shown); }catch(error){ return error; } assert.fail(text); };
  const file={levels:[{index:0,name:'الأرضي'}],floors:{ground:{rooms:[]}},site:{w:12,d:12},meta:{project:'بيت الملف'}};
  for(const [shown,named] of [[villaSample(),/^على الشاشة الفيلا التجريبية\. /],[file,/^على الشاشة مخطط فتحته من ملف\. /],[null,/^لا يوجد مبنى على الشاشة\. /]]) {
    for(const text of ['كبّر المسبح','أضف غرفة نوم','خلّ المدخل من الجنوب','كبّر المجلس','خلها 6 أبواب تحميل']) {
      assert.equal(isChange(text,shown),true,text); const error=refused(text,shown);
      assert.match(error.message,named,text); assert.doesNotMatch(error.message,/هذا تعديل على عمارة سكنية|ارسم عمارتك أولاً/,text);
      assert.match(error.message,/يعمل فقط على عمارة رسمها هذا الجهاز\. اكتب وصف عمارة أو مستودع كاملًا .*أو سجّل مجانًا ليقرأ المصمم بالذكاء الاصطناعي كلامك كما كتبته/,text);
      assert.deepEqual([error.code,error.designer],['LOCAL_APARTMENT_UNSUPPORTED',true],'and the page gives the way in with it');
    }
    // Words that are about an apartment building are still answered as such.
    for(const text of ['غيّر المدخل للجنوب في العمارة','كبّر الشقق']) { const error=refused(text,shown);
      assert.match(error.message,/^هذا تعديل على عمارة سكنية، ولا توجد على الشاشة عمارة رسمها هذا الجهاز\./,text); assert.equal(error.designer,true,'the way on stays: '+text); }
    // A type closed during the trial is said to be closed, with no way in to a design he cannot get (FB-01).
    { const error=refused('وسّع غرف المستشفى',shown); assert.doesNotMatch(error.message,/سجّل مجانًا/); assert.match(error.message,/مستشفى/); assert.equal(error.designer,undefined); }
  }
  // A new description is still one, with a drawing on the screen or without.
  const shops=['سوبر ماركت 15 × 20','سوبرماركت 20 × 30 مع مستودع خلفي','السلام عليكم، ابي سوبر ماركت 15 في 20','كوفي 8 × 12','كوفي شوب','صالون حلاقة 6 × 10','بقالة 6 × 8 م','تموينات','مشغل نسائي','جيم','بوفية','مطبعة','محمصة','بنشر','مدينة ملاهي','جراج','معارض تجارية على شارع','حديقة حيوان','حوش غنم',
    'مبنى إداري','محطة وقود مدخلها من الغرب','مستودع 20 في 30','فيلا دورين','عمارة سكنية 22 × 26 م من ثلاثة أدوار','تاون هاوس'];
  for(const text of shops) { assert.equal(isChange(text,drawn),false,text); assert.equal(isChange(text),false,text); assert.equal(namesNoBuilding(text),false,text+' names a building'); }
  // No word list holds every name: any word that is not general is taken for one.
  for(const text of ['خمبقة 10 × 12','abcd 10x12']) assert.equal(namesNoBuilding(text),false,text);
  for(const text of ['مرحبا','السلام عليكم ورحمة الله وبركاته','20 × 30','أبي تصميم حلو','عندي أرض 20 في 30 وأبي أبني','مبنى من ٣ أدوار ٢٠ × ٢٥','صمم لي مبنى حديث','كم تكلفة المتر؟','hello']) assert.equal(namesNoBuilding(text),true,text);
  assert.deepEqual(changeParts('السلام عليكم، المدخل من الشرق وكبّر المجلس والباقي كما هو').map(p=>[p.part,p.said]),[['read','المدخل من الشرق'],['ask','كبر المجلس'],['keep','الباقي كما هو']]);

  // «بيسمنت» is a basement here too (26 Dec 2026): what he asks for it is named, as «القبو» is.
  for(const low of ['القبو','البيسمنت']) assert.deepEqual(changeParts('خل المدخل من الشرق و'+low+' للمواقف').map(p=>p.part),['read','ask'],low);

  // Past «فقط», «بس» or «عندنا» a side said of the neighbour is his, with no comma before it too (eleventh look, 27 December).
  for(const [tail,edge,source] of [['على شارع واحد فقط الشرق جار والغرب جار','N','assumed'],['على شارع 15 متر بس الجنوب جار','N','assumed'],['على شارع واحد فقط من الغرب مسجد','N','assumed'],['على شارع واحد عندنا الغرب حديقة','N','assumed'],['بمدخل واحد فقط من الغرب جار','N','assumed'],
    ['المدخل من الجنوب على شارع واحد فقط الشرق جار','S','text'],['المدخل من الجنوب على شارع واحد بس الشرقي جار والغربي جار','S','text'],['مدخلها جنوبي على شارع 20 عندنا من الشرق جار','S','text'],['على شارع واحد فقط من الجنوب','S','text'],['على شارع واحد بس جنوبي','S','text'],['بمدخل واحد فقط جهة الشرق','E','text'],['على شارع واحد فقط، شرقي','E','text']]) {
    const made=apartmentFromBrief('عمارة سكنية 22×25 ثلاثة أدوار '+tail).meta.acs_apartment; assert.deepEqual([made.street_edge,made.understanding.entrance.source],[edge,source],tail); }
  assert.equal(apartmentFromBrief('apartment building 22x25, 3 floors, south facing entrance, east street is a side road').meta.acs_apartment.street_edge,'S');

  // The same words in a description: the side is read, and another entrance is said, not dropped.
  const read=tail=>apartmentFromBrief('عمارة سكنية 24 × 28 م، ثلاثة أدوار، شقتين في كل دور، '+tail).meta.acs_apartment;
  for(const tail of ['حط المدخل بالجنوب','المدخل المفروض يكون من الجنوب','المدخل: الجنوب','المدخل مو من الشمال، من الجنوب']) assert.deepEqual([read(tail).street_edge,read(tail).understanding.entrance.source,read(tail).understanding.not_drawn],['S','text',[]],tail);
  for(const [tail,asked] of [['المدخل من الجنوب ومدخل السيارات من الشرق','مدخل السيارات من الشرق'],['مدخل خدمة من الشمال والمدخل الرئيسي من الجنوب','مدخل خدمة من الشمال'],['مدخلين، والمدخل الرئيسي من الجنوب','مدخلين']])
    assert.deepEqual([read(tail).street_edge,read(tail).understanding.not_drawn.map(item=>item.text)],['S',['«'+asked+'»: ترسم المسودة المجانية مدخلًا واحدًا للمبنى']],tail);
  assert.deepEqual(read('بدون مدخل سيارات').understanding.not_drawn,[]);
  // The street's width is not the court's: «فناء داخلي، على شارع عرضه 15 م» was refused as a court 15 m wide.
  assert.deepEqual(read('مع فناء داخلي، على شارع عرضه 15 م').courtyard.rect_m.slice(2),[4,5]);
  // The neighbour's side and a city's are not the entrance's (narrow look, 27 December): a comma after «شارع» carried it on.
  const edge=tail=>{ const a=read(tail); return a.understanding.entrance.source==='text'?a.street_edge:a.understanding.entrance.source; };
  for(const borders of ['شمال شارع 15، جنوب جار، شرق جار، غرب جار','الحدود: شمالًا شارع 15 م، جنوبًا جار، شرقًا جار','على شارع 25، غرب الرياض','على شارع 20 - شمال الرياض','على شارع 30، جنوبها مسجد','على شارع تجاري، الجنوب جار',
    'مدخل واحد، الشرق حديقة','المدخل من الشارع، الجهة الغربية جار','على شارع، جنوب، شرق، غرب جار','الحدود:\nشمال: شارع 15\nجنوب: جار\nشرق: جار','الحدود\nشمالا شارع 15\nجنوبا قطعة 13\nشرقا قطعة 14\nغربا ممر']) {
    assert.equal(edge(borders),'assumed',borders);
    for(const said of [borders+'، والمدخل من الشمال','المدخل من الشمال، '+borders]) assert.equal(edge(said),'N',said);
  }
  for(const [tail,side] of [['الشارع: جنوبي','S'],['الشارع - شرق','E'],['المدخل، الغرب','W'],['المدخل غلط، المفروض من الجنوب','S'],['المدخل من الجنوب جار المسجد','S'],['الشارع الجنوبي أرض فاضية قدامه','S'],['المدخل من جهة الغرب، جار من الشرق','W'],['المدخل من الغرب والجنوب جار','W'],['الشارع جنوب الأرض','S'],['المدخل\nمن الجنوب','S'],['الواجهة جنوب\nالجار شمال','S'],['على الشارع الشرقي','E']])
    assert.equal(edge(tail),side,tail);
  // What the live page reads is read as before, whatever stands on the next line or after it (two checkers, 27 December).
  for(const said of ['المدخل من الشرق','المدخل من جهة الشرق','الواجهة شرقية','الشارع شرق','شارع شرقي عرضه 20']) for(const next of ['\nجار من الغرب','\nجيران من باقي الجهات','\nالمدينة: الرياض','\nالرياض، حي النرجس',' الرياض حي الملقا',' جار من الغرب','، والجنوب جار','، غرب الرياض','\nالغرب جار'])
    assert.equal(edge(said+next),'E',said+next);
  // «شارع واحد فقط» then the city's side: the city's, on the same line or the next.
  for(const said of ['مدخل واحد فقط','بمدخل واحد بس','على شارع واحد فقط','الشارع: 20 م']) for(const city of ['شمال الرياض','غرب الدمام','جنوب جدة','شرق مدينة الرياض']) for(const gap of [' ','\n'])
    assert.equal(edge(said+gap+city),'assumed',said+gap+city);
  for(const said of ['مدخل واحد فقط من الجنوب','مدخل واحد فقط جنوب','شارع واحد فقط جنوبي','المدخل فقط الجنوب\nالرياض']) assert.equal(edge(said),'S',said);
  assert.throws(()=>apartmentFromRevision('المدخل على الشارع، الجنوب جار',drawn),/جهة المدخل/,'the neighbour is not where the entrance goes');
  // One reader of a written change: a copy in another module would answer the same words another way.
  for(const file of ['core/local-apartment.mjs','ui/workspace-ui-wiring.js','ui/guest-software-studio.mjs','ui/guest-workspace.js']) {
    const source=readFileSync(new URL('../../public/app/'+file,import.meta.url),'utf8');
    assert.doesNotMatch(source,/(?:function|const|let)\s+(?:changeOf|namesNoBuilding|changeParts|unreadParts|EDIT_MANNER|OTHER_PLACE)\b/,file); assert.match(source,/from '\.\.?\/(?:core\/)?written-change\.mjs'/,file);
  }
}
{
  // A description of a whole building may open like a change (checkers, 27 December): «حط لي هنجر على أرض 50×70…» was
  // refused as one, and he was told to write what he had just written. Now the page draws what it can, or asks, and only
  // words that are surely of the building on screen ('sure') are answered as a change before that is tried.
  const flats=apartmentFromBrief('عمارة سكنية 28 × 28 م، ثلاثة أدوار، شقتين في كل دور، المدخل من الشمال'), store={meta:{acs_warehouse:{}}}, screens=[null,villaSample(),flats,store];
  const opens=['حط لي','ضع لي','ابي احط','نبي نحط','ابي اضيف','إضافة','ابي احول ارضي الى','تحويل الأرض إلى','ابي ارفع','ابي اسوي','توسعة','نقل المصنع إلى','أريد أن أضع','ممكن تحط لي','نريد إضافة','ابغى اكبر','حط على أرضي','السلام عليكم، حط لي','بدون قبو، حط لي','بدون قبو، ابي','المدخل من الجنوب،','غيّر المبنى إلى','ابي احول ارض 50×70 الى'];
  let whole=0, changes=0;
  const described=(text,on)=>{ assert.notEqual(changeOf(text,on),'sure',text); whole++; };
  for(const on of screens) {
    for(const [nouns,tails] of [
      [['مستودع','مستودعاً','المستودع','هنجر','هنقرًا','مستودعات','مصنع','مبنى مستودع','مستودع تبريد'],[' على أرض 50×70، المبنى 30×40، وفيه استلام وتخزين وشحن ومكتب',' 40×60',' على أرض 60×80','، المبنى 40×50، استلام وتخزين وشحن']],
      [['مستودع','هنجر','هنقر','عمارة','عمارة سكنية','بناية','مبنى سكني'],['',' فيه استلام وتخزين وشحن',' ثلاثة أدوار']],
      [['عمارة','عمارة سكنية','العمارة','بناية','مبنى سكني'],[' ثلاثة أدوار على أرض 25×30، المبنى 20×22',' دورين 20×25، شقتين في كل دور']],
      [['فيلا','بيت','مدرسة','فندق','مطعم','مركز تجاري','سوبر ماركت'],['',' دورين',' دورين على أرض 20×25']]])
      for(const open of opens) for(const noun of nouns) for(const tail of tails) {
        if(noun==='سوبر ماركت'&&/المصنع|المبنى|قبو|المدخل/.test(open)) continue; // a kind no list holds, beside a part of a building
        described(open+' '+noun+tail,on); if(!/^ا?ل/.test(noun)) described(open+'\n'+noun+tail,on); }
    // «ل» written on, the way in or a negation first, a land that becomes something, width and depth in words, a store with
    // a word before its size: each was refused as a change (checker, 27 December).
    for(const text of ['ابي احول ارضي لعمارة سكنية','ابي احول ارضي لعمارة ثلاث ادوار','ابي احول ارضي لمستودع فيه استلام وشحن','ابي احول ارضي لهنجر','حول الارض لعمارة','بدون قبو، ابي عمارة سكنية','المدخل من الجنوب، عمارة سكنية','حط لي\nمستودع\nفيه استلام وشحن وتخزين',
      'ابي احول ارضي\nالى عمارة سكنية\nثلاث ادوار\nشقتين كل دور','ابي احول ارضي الى مطعم','حول الارض الى مركز تجاري 40×60','حط لي سوبر ماركت 20×30','حط لي مطعم دورين','توسيع مطعم دورين','خل عرض العمارة 20 وعمقها 25 ثلاث ادوار','خل العمارة عرضها 20 وعمقها 25 ثلاث ادوار','كبر المستودع عرضه 60 وطوله 80',
      'حط لي مخزن كبير 20×40','حط لي مخزن مواد غذائية 30×40','حط لي ورشة نجارة 20×30','حط لي ورشة','اجعل لي ورشة','ابي احط ورشة','حط لي المستودع','حط لي المستودع فيه استلام وتخزين وشحن','حط لي مخزن فيه استلام وتخزين وشحن',
      'كبّر المستودع إلى 60×80','خل المستودع على أرض 50×80','حط لي ورشة 40×60','حط لي مخزن على أرض 50×70','كبّر العمارة إلى 25×30','كبّر العمارة إلى 25×30 وخلها أربعة أدوار','وسّع المبنى إلى 30×30','غير الأرض إلى 60×80',
      'ابي احول ارض 50×70 الى ورشة','غيّر المبنى إلى مخزن 40×60','خلها مخزن 40×60','اجعل لي مخزن 40×60','حط لي بالأرض مخزن 40×60',
      // What a store of a building's size, or a kind of its own, is said to hold is in it (checker, 27 December).
      'حط لي مخزن ٤٠×٦٠ فيه تخزين بالتات واستلام وشحن ومكاتب','حط لي مخزن 30×40 مع مكتب وحمام','أضف مخزن 20×30 مع رصيف تحميل','ممكن تضيف مخزن 20×40 فيه مكاتب للموظفين','خل لي مخزن 25×40 للمواد الغذائية مع ثلاجات','حط لي ورشة سيارات 20×30 مع مكتب وحمام','ضع مخزن مبرد 30×40 مع غرفة تبريد',
      'غيّر المبنى إلى مخزن 40×60 فيه استلام وشحن','غيّر المبنى إلى نادي رياضي','حوّل الأرض إلى مطعم فيه مطبخ وصالة','ابي احول المبنى لورشة سيارات','حط سوبر ماركت ٢٠×٣٠ مع مواقف','خل لي قاعة افراح ٣٠×٥٠ مع مواقف وغرفة عروس','حط مركز توزيع ٦٠×٨٠ فيه استلام وفرز وشحن']) described(text,on);
  }
  const change=(text,on)=>{ assert.equal(changeOf(text,on),'sure',text); changes++; };
  for(const verb of ['خل','غيّر','أضف','زد','احذف','كبّر','ابي اضيف','إضافة','توسيع','ممكن تغير','حط لي'])
    for(const part of ['المدخل','فناء','الحوش','المجلس','غرفة نوم','الدرج','مصعد','المواقف','دورين','المكتب','مكاتب','5 أرصفة','الساحة','غرفة تبريد','ميزانين','مخزن','بيت الدرج','مظلة'])
      for(const [on,places] of [[flats,['',' في العمارة',' للعمارة',' العمارة',' في عمارتي',' للمبنى',' على أرض العمارة']],[store,['',' في المستودع',' للمستودع',' المستودع',' للمبنى',' بجانب المستودع']]])
        for(const place of places) for(const size of ['',' 4×5',' 10×12',' إلى 5×6']) for(const text of [`${verb} ${part}${size}${place}`,`${verb} ${part}${place}${size}`]) {
          // Storeys alone are not a room, and «حط لي مخزن» may be a building of its own: the page tries to draw them first.
          if((part==='دورين'&&(!place||size===' 10×12'))||/^(?:حط لي|خل) (?:مخزن|مكاتب)\s*(?:على أرض العمارة)?\s*$/.test(text)) assert.ok(changeOf(text,on)!=='sure'||place,text); else change(text,on); }
  for(const on of screens)
    for(const text of ['كبّر العمارة','وسّع المستودع','عدّل المستودع وخله أكبر','أضف دور رابع للعمارة','خل عمارتي مدخلها شرق','زد أرصفة المستودع إلى 10','ابي المدخل على الشارع الشرقي في ارضي','كبّر المجلس في العمارة إلى 10×12','أضف مكتب','أضف ورشة','حذف محل','حط ورشة في العمارة','حط مخزن تحت الدرج','حط مخزن بعرض 3 م',
      'حول المجلس إلى مخزن','حول الدور الأرضي إلى مخزن','حول الشقة إلى مخزن 20×30','خل المخزن 20×30','اجعل لي مخزن 4×5','أضف مخزن 10×12','حط مخزن 20×30 في العمارة','أضف مخزن 20×30 جنب المطبخ','أضف مخزن 20×30 في الدور الأرضي','غيّر المبنى إلى اللون الأبيض','غيّر المبنى إلى الشمال','حوّل المجلس إلى مكتب',
      // The parts of a warehouse are as large as a building.
      'كبّر المكاتب إلى 20×30','وسّع الساحة إلى 20×30','حط ساحة 20×30','أضف رصيف 20×30','كبّر منطقة التخزين إلى 20×30','ممكن تغير الاستلام 20×30','أضف ميزانين 15×20','خل مواقف 20×30']) change(text,on);
  assert.ok(whole>15000&&changes>20000,`${whole} descriptions, ${changes} changes`);
  // A refused change keeps the way to the designer where the words may be a building after all; a colour or a room has none,
  // and a kind that is closed during the trial is never sold.
  for(const text of ['حط لي مطعم دورين فيه مطبخ وصالة طعام','افتح لي نادي رياضي دورين مع مسبح','حط لي شقق ثلاث أدوار ٢٠×٢٥','خل العمارة ٣ أدوار كل دور ٣ شقق ٢٤×٢٨','حط لي ورشة حدادة 10×20 مع مكتب','غير الفيلا الى شقق','ابي احط سوبر ماركت مع قبو','اجعل قاعة أفراح مع قبو']) assert.equal(keepsDesigner(text,true),true,text);
  for(const text of ['كبّر المجلس','غيّر لون الواجهة للأبيض','المدخل من الجنوب','أضف غرفة سائق 3×4','حول المبنى إلى مستشفى','أضف عيادة أسنان دورين']) assert.equal(keepsDesigner(text,true),false,text);
  assert.equal(keepsDesigner('أضف سوبر ماركت'),true);
  // Storeys and flats in the singular and with «ال» too (narrow look, 27 December): the live page kept its button there.
  for(const text of ['أضف قبو','حط بدروم مواقف','أضف ملحق على السطح','حوّل الأرضي إلى محلات تجارية','زد ارتفاع الدور إلى 4 م','أضف غرفة خادمة في كل شقة','أضف ميزانين','كبّر المبنى','أضف دور رابع','زد دور','زوّد الأدوار إلى خمسة','خل الأدوار أربعة','خل الشقق ثمانية','زيد شقة في كل دور','شيل الدور الثالث']) assert.equal(keepsDesigner(text,true),true,text);
  // On a first visit storeys, flats or a size of his own are a description, whatever verb opens it.
  for(const text of ['حط لي شقق ثلاث أدوار ٢٠×٢٥','السلام عليكم حط لي شقق دورين','حول الارض لشقق ثلاث ادوار ٢٥×٣٠','خل المبنى 20×25']) assert.equal(statesProgram(text),true,text);
  for(const text of ['كبّر المسبح','خلّ المدخل من الجنوب','كبّر الشقق','أضف دور رابع','أضف غرفة 4×5']) assert.equal(statesProgram(text),false,text);
  // Storeys asked over his own drawn building (live, 27 December) were answered «لم تذكر نوع المبنى».
  const own={meta:{acs_apartment:{width_m:28,depth_m:30}}};
  for(const text of ['نبي أربعة أدوار','المبنى يكون أربعة أدوار','28×32']) assert.match(overTheDrawn(text,own),/^على الشاشة عمارتك 28 × 30 م\. .*عمارة سكنية 28 × 30 م من أربعة أدوار».$/,text);
  for(const text of ['مساء الخير','مدرسة من دورين','مستودع دورين']) assert.equal(overTheDrawn(text,own),null,text);
  assert.equal(overTheDrawn('نبي أربعة أدوار',null),null);
  // The simplified studio draws no warehouse, and asks for none.
  assert.match(NO_BUILDING_NAMED,/مستودع على أرض 40 × 60 م بأرفف تخزين».$/); assert.equal(NO_FLATS_NAMED,NO_BUILDING_NAMED.replace(' أو «مستودع على أرض 40 × 60 م بأرفف تخزين»',''));
  assert.throws(()=>apartmentFromRevision('كبّر المسبح',null,{draws:'عمارة سكنية'}),error=>error.designer===true&&/اكتب وصف عمارة سكنية كاملًا/.test(error.message)&&!/مستودع/.test(error.message));
}
// Visitor check 2026-12-29: «بدون مصعد» still drew «حيّز المصعد المقترح» beside the stair, and only the card said so.
{
  const said='عمارة 18 في 22 متر، أربعة أدوار، شقتين في الدور، بدون مصعد', made=apartmentFromBrief(said), a=made.meta.acs_apartment;
  assert.equal(liftWords(made),0,'no room, door, assumption or note of the draft names a lift');
  validate(made,18,22,4);
  // «فهمنا» says it is done as he asked, with the one thing ACS holds about a building of four storeys and more.
  const card=apartmentConfirmation(made), row=key=>card.rows.find(item=>item.key===key);
  assert.deepEqual([row('lift').value,card.notDrawn],['بدون مصعد، كما طلبت',[]]);
  assert.match(row('lift').note,/أربعة أدوار فأكثر/); assert.doesNotMatch(row('fixed').value,/مصعد/);
  assert.equal(apartmentConfirmation(apartmentFromBrief(said.replace('أربعة','ثلاثة'))).rows.find(item=>item.key==='lift').note,null,'ACS holds no rule for three storeys');
  assert.equal(apartmentConfirmation(apartmentFromBrief(said.replace('، بدون مصعد',''))).rows.some(item=>item.key==='lift'),false);
  assert.equal(FIXED_DRAFT,'درج ومصعد مشتركان في الوسط بين الشقتين، شقتان في كل دور، ثلاث غرف نوم لكل شقة، وتوزيع الغرف نفسه في كل شقة');
  // Every way the page reads as ruling the lift out, a form's line included.
  for(const none of ['بلا مصعد','من دون مصعد','المصعد: لا','مصعد: لا يوجد','المصعد: غير مطلوب','ما أبي مصعد','المصعد ماله داعي','لا نحتاج إلى مصعد','ما ودي بمصعد','بدون أصنصير','المصعد مو ضروري','بدون قبو ولا مصعد','لا قبو ولا مصعد','ما في مصعد','العمارة ما فيها مصعد','المصعد ما نبيه','no elevator',
    'لا يوجد في العمارة مصعد','بدون لفت','خالية من المصاعد','عدم وجود مصعد','المصعد؟ لا','بدون قبو او مصعد','مصعد: لا\nمجلس: نعم','المصعد: لا، القبو: لا','مصعد غير مطلوب','المصعد: لا نحتاجه','مصعد: ما نبي','مصعد: بدون','مو لازم مصعد','المصعد حاليا مو ضروري'])
    assert.equal(liftWords(apartmentFromBrief(said.replace('بدون مصعد',none))),0,none);
  // What rules out something else keeps the lift: a second one, one for goods, its removal itself, or nothing at all.
  for(const kept of ['','، مع مصعد','، المصعد: نعم','، بدون مصعدين','، ما نبي مصعدين','، مصعد واحد بدون مصعد خدمة','، ومصعد الخدمة غير مطلوب','، ما نستغني عن المصعد','، ما نبي نشيل المصعد','، لا تنسى المصعد','، لا تلمس المصعد','، المصعد مو كبير','، ما عندي مانع من مصعد','، بدون قبو ومع مصعد','، لا تحذف المصعد','، بدون درج قدام المصعد',
    // A refusal ends with its clause, as the server reads it: the lift after it is asked for (second visitor check, 2026-12-29).
    '، بدون قبو، مصعد واحد','، بدون قبو. مصعد واحد','\nبدون قبو\nمصعد واحد','، بدون قبو، المصعد جنب الدرج','، بدون مسبح، مصعد','، ما نبي قبو، مصعد واحد','، لا يوجد قبو، مصعد واحد','، بدون فناء، مصعد واحد','، بدون قبو؛ مصعد مشترك',
    // A list, a line for each: the «لا» of the basement is not the lift's, nor is what is not needed after it (third visitor check, 2026-12-30).
    '\nقبو: لا\nمصعد: نعم','\nقبو: لا\nمصعد: واحد','\nقبو: لا يوجد\nمصعد واحد','\nالقبو: بدون\nالمصعد: واحد','\nمسبح: غير مطلوب\nمصعد: مطلوب','\nالقبو غير مطلوب\nمصعد واحد','\nقبو: لا\nالمصعد ضروري','، قبو: لا، مصعد: نعم','، مسبح: لا - مصعد: نعم','، مصعد: نعم، قبو: لا',
    '، مصعد واحد، مو لازم قبو','، مصعد واحد مو ضروري قبو','، مصعد واحد غير مطلوب قبو','\nمصعد واحد\nمو لازم ملحق','، المصعد ضروري، غير مطلوب قبو','\nبدون فناء\nمصعد'])
    assert.equal(apartmentFromBrief(said.replace('، بدون مصعد',kept)).floors.level_1.rooms.filter(r=>r.role==='elevator').length,1,kept);
}
{
  // The lift is read by the reader that shows the visitor his own words (core/said-parts.mjs), so the drawing and the page say one thing (fourth
  // look, 2026-12-30): a thing refused beside it takes no lift away, a lift refused with it is not drawn, and where nobody can be sure he is asked.
  const home='عمارة سكنية 20 × 25 م، ثلاثة أدوار، شقتين في كل دور', lifts=tail=>{ try { return apartmentFromBrief(home+tail).floors.level_1.rooms.filter(r=>r.role==='elevator').length; } catch(error) { return error.code; } };
  const kept=['، فيها مصعد والحديقة غير مطلوبة','، ابي مصعد والسور غير مطلوب','، بمصعد والسور غير مطلوب','، المسبح لا وفيها مصعد','، بدون سور - درج ومصعد','، بدون بلكونات - مدخل ومصعد','، بدون قبو لكن درج ومصعد',' - مصعد - السور غير مطلوب - 3 غرف نوم',
    '، المسبح: لا المصعد: نعم واحد فقط','، فيها مصعد والقبو: لا','، مع مصعد والملحق: غير مطلوب','، المسبح: لا ومع مصعد'];
  for(const mark of [' - ',' / ',' | ',' • ',' – ','، ','\n','\n- ']) {
    for(const no of ['غير مطلوب','لا','لا يوجد','مو لازم','ما نبيه']) kept.push(mark+'مصعد'+mark+'المسبح '+no);
    for(const other of ['المسبح','السور','غرفة السائق']) for(const no of ['لا','غير مطلوب']) for(const yes of ['يوجد','نعم','مطلوب']) kept.push(mark+other+': '+no+mark+'المصعد: '+yes);
  }
  for(const tail of kept) assert.equal(lifts(tail),1,'the lift stays: '+tail);
  for(const tail of ['، أشياء غير مطلوبة - مصعد - مسبح','، الأشياء اللي ما نبيها - مصعد - مسبح','، المسبح والمصعد غير مطلوبين','، بدون: مسبح - مصعد','، بدون مسبح أو مصعد',' - المصعد - لا',' - المصعد: لا - المسبح: يوجد',' / المصعد: غير مطلوب / الحديقة: نعم',' - بدون سور - بدون مصعد','، no elevator','، without lift']) assert.equal(lifts(tail),0,'no lift: '+tail);
  for(const tail of [' - القبو غير مطلوب - والمصعد أيضا','، المسبح: لا - المصعد كذلك','، المسبح لا يوجد / والمصعد نفس الشي','، بدون قبو ومصعد']) assert.equal(typeof lifts(tail),'string','he is asked: '+tail);
}
{
  // Both layouts, every side of the entrance, from the smallest building to the largest: the lift's space goes half to each flat and
  // the flats stay equal. A room may be a little narrower than beside the lift (18 and 20 m wide, whose living column no longer gives the
  // core its width), never under its least clear size here, nor under what it had where that was less.
  const least={bathroom:[1.4,2.8],laundry:[1.4,3],storage:[1.4,2],corridor:[1.3,0],bedroom:[2.8,9],majlis:[2.9,9],dining:[2.8,11.2],kitchen:[2.8,9],living:[3.5,14],stairs:[2.2,8],balcony:[1.2,4]};
  let seen=0;
  for(const [w,d,n,court] of [[18,22,4],[18,22,1],[18,28,2],[20,25,3],[22,22,3],[22,22,6],[24,28,4],[32,36,6],[24,30,3,'4 × 5'],[26,28,4,'3.6 × 4'],[32,36,2,'5 × 6'],[28,28,6,'4 × 5']])
    for(const side of ['الشمال','الشرق','الجنوب','الغرب']) {
      const base='عمارة سكنية عرض المبنى '+w+' م وعمقه '+d+' م، عدد الأدوار '+n+'، المدخل من '+side+(court?'، فناء داخلي '+court+' م':''), what=base+'، بدون مصعد';
      let lifted; try { lifted=apartmentFromBrief(base); } catch(error) { continue; }
      const made=apartmentFromBrief(what), a=made.meta.acs_apartment; seen++;
      validate(made,w,d,n); assert.equal(liftWords(made),0,what); assert.ok(a.no_lift,what);
      assert.equal(Boolean(a.narrow_stair)&&!lifted.meta.acs_apartment.narrow_stair,false,what+': the stair is no narrower without a lift');
      const court0=a.courtyard?.rect_m; assert.deepEqual(court0,lifted.meta.acs_apartment.courtyard?.rect_m,what);
      for(const [key,floor] of Object.entries(made.floors)) {
        const area=(rooms,test)=>rooms.filter(test).reduce((sum,r)=>sum+r.rect[2]*r.rect[3],0), was=lifted.floors[key].rooms;
        const flat=side=>r=>r.unit_id===side, [west,east]=['west','east'].map(u=>area(floor.rooms,flat(u)));
        assert.ok(Math.abs(west-east)<.05,what+': the flats stay equal'); assert.ok(west>area(was,flat('west'))+1,what+': each flat has more floor than beside a lift');
        const clear=({rect})=>{ const [w,d]=[rect[2]-.18,rect[3]-.18]; return [Math.min(w,d),w*d]; };
        for(const r of floor.rooms) { const now=clear(r), then=clear(was.find(item=>item.id===r.id)), want=least[r.role]??[0,0];
          assert.ok(now.every((n,i)=>n>=Math.min(want[i],then[i])-.003),what+': '+key+' '+r.id+' '+then.map(n=>n.toFixed(2))+' -> '+now.map(n=>n.toFixed(2))); }
        assert.deepEqual(floor.rooms.map(r=>[r.id,r.windows.length]),was.filter(r=>r.role!=='elevator').map(r=>[r.id,r.windows.length]),what+': every room and window is still there');
        assert.deepEqual(floor.rooms.map(r=>r.doors.length),was.filter(r=>r.role!=='elevator').map(r=>r.doors.filter(door=>!/lift/.test(door.id)).length),what+': only the lift\'s door is gone');
      }
    }
  assert.ok(seen>=40,'the sizes are drawn: '+seen);
}
{
  // «احذف المصعد» on a drawing is made, «أضف مصعد» puts it back, and each says so. A building he changes is the one he would have been drawn.
  const text='عمارة سكنية عرض المبنى 20 م وعمقه 25 م، ثلاثة أدوار، شقتين في كل دور، المدخل من الجنوب', none=text+'، بدون مصعد';
  const shape=model=>JSON.stringify(model.floors), lifted=apartmentFromBrief(text), bare=apartmentFromBrief(none);
  for(const off of ['احذف المصعد','شيل المصعد','ألغِ المصعد لو سمحت','أبيك تحذف المصعد','نبي نشيل المصعد','ما نبي المصعد','بدون مصعد','خلها بدون مصعد','المصعد ماله داعي','المصعد ما نبيه','المصعد: لا','ممكن تحذف المصعد؟','احذف المصعد نهائيا','احذف حيّز المصعد',
    'ابغى بدون مصعد','أبيها بدون مصعد','أبغاها بدون مصعد','ابيها من غير مصعد','نبيها بلا مصعد','خلوها بدون مصعد','المصعد احذفه','المصعد شيله','الرجاء حذف المصعد','مو لازم مصعد','ما يحتاج مصعد','بلاش مصعد']) {
    assert.equal(changeOf(off,lifted),'sure',off);
    const after=apartmentFromRevision(off,lifted), own=after.meta.acs_apartment;
    assert.equal(shape(after),shape(bare),off); assert.equal(liftWords(after),0,off); assert.deepEqual([own.no_lift,own.brief,own.last_revision],[true,text,off]);
    assert.equal(changeNote(off,lifted,after),'حذفنا المصعد من كل الأدوار، وذهبت مساحته إلى الشقتين. لإعادته اكتب «أضف مصعد».',off);
    assert.equal(apartmentConfirmation(after).rows.find(row=>row.key==='lift').value,'بدون مصعد، كما طلبت');
    for(const on of ['أضف مصعد','رجّع المصعد','نبي مصعد','حط مصعد بجانب الدرج','أعد المصعد','ركّب مصعد لو سمحت','لا تنسى المصعد']) {
      const back=apartmentFromRevision(on,after); assert.equal(shape(back),shape(lifted),on); assert.equal('no_lift' in back.meta.acs_apartment,false);
      assert.equal(changeNote(on,after,back),'أضفنا المصعد بجانب الدرج في كل الأدوار. لحذفه اكتب «احذف المصعد».',on);
    }
  }
  // The court goes and the lift he counts or places in the next clause stays; «احذف الفناء والمصعد» takes both.
  const court=apartmentFromBrief('عمارة سكنية 24 × 28 م، ثلاثة أدوار، شقتين في كل دور، فناء 4×5');
  const lifts=model=>model.floors.level_1.rooms.filter(r=>r.role==='elevator').length, openCourt=model=>Boolean(model.meta.acs_apartment.courtyard?.rect_m);
  assert.deepEqual([openCourt(court),lifts(court)],[true,1]);
  for(const [change,left] of [['احذف الفناء. المصعد جنب الدرج',1],['بدون فناء، مصعد واحد',1],['احذف الفناء والمصعد',0],['احذف الفناء، المصعد',0],['بدون فناء ولا مصعد',0],['بدون فناء ومصعد',0]]) {
    const after=apartmentFromRevision(change,court); assert.deepEqual([openCourt(after),lifts(after)],[false,left],change);
  }
  // One wish over the building he sees is a change to it, answered with its reason; a building of its own is a description.
  for(const wish of ['ابي مسبح على السطح','نبي غرفة سواق','ابغى غرفتين نوم بدل ثلاث','ابي ملحق فوق','نبي مواقف أكثر','غيّر الأرضي إلى محلات','أضف مطعم في الدور الأرضي','ما نحتاج مصعد']) assert.equal(changeOf(wish,lifted),'sure',wish);
  for(const whole of ['ابي فيلا دورين','ابي عمارة 20 في 30','ابي مستودع','ابي مطعم','حط لي مطعم دورين','ابي غرفتين وصالة ومطبخ','ابي محلات وفوقها شقق','ابي صالة أفراح','ابي 3 أدوار كل دور شقتين','ابي مبنى بدون مصعد 3 أدوار كل دور شقة','عندي أرض وما أدري وش أبني عليها','وش تقترح لي؟','ابي عيادات في الدور الأرضي وشقق فوق']) assert.equal(changeOf(whole,lifted),'',whole);
  // A building he asks for with one storey is his own building, over the sample and over the one he drew; over a sample, only an order is a change to it.
  const sample=apartmentSample();
  for(const own of ['ابي مطعم دور أرضي','ابي مكتب هندسي دور أرضي','نبي مكتب دور أرضي','ابي مغسلة سيارات','ابي مطعم طابق أرضي','مطعم دور أرضي','ابي بيت دور أرضي']) for(const over of [sample,lifted]) assert.equal(changeOf(own,over),'',own);
  for(const wish of ['ابي مطعم في الدور الأرضي','نبي محلات بالدور الأرضي','ابي مسبح على السطح']) assert.deepEqual([changeOf(wish,lifted),changeOf(wish,sample)],['sure',''],wish);
  for(const order of ['أضف مطعم في الدور الأرضي','غيّر الأرضي إلى محلات','احذف المصعد','بلاش مصعد','المدخل من الجنوب']) assert.equal(changeOf(order,sample),'sure',order);
  // Moving the lift is not taking it out: the draft cannot move it, and says so; the lift stays.
  for(const move of ['شيل المصعد وحطه عند المدخل','شيل المصعد من جنب الدرج وحطه عند المدخل','المصعد شيله من جنب الدرج وحطه عند المدخل','شيل المصعد، حطه بالزاوية','شيل المصعد وخله جنب الدرج','انقل المصعد عند المدخل',
    // Spoken of again after its removal: its place, another one, a wish for it, put back; a reason between the two parts them not (fourth look, 2026-12-30).
    'شيل المصعد لأن مكانه غلط وحطه عند المدخل','شيل المصعد وغير مكانه','شيل المصعد وركب واحد عند المدخل','احذف المصعد وأعد إضافته عند المدخل','احذف المصعد، الأفضل يكون عند المدخل','شيل المصعد وابغاه قدام','شيل المصعد وابغاه في مكان ثاني','شيل المصعد وحط واحد أكبر','شيل المصعد وانقله','احذف المصعد وسو واحد للشقق','شيل المصعد، مكانه غلط، حطه جنب الدرج','احذف المصعد ورجعه','احذف المصعد وكبره','احذف المصعد وخله أكبر','احذف المصعد واجعله أصغر','احذف المصعد وابغاه برا العمارة','احذف المصعد وحط مصعد زجاجي','احذف المصعد، المفروض عند المدخل','احذف المصعد واعكسه','احذف المصعد وبدله بمصعد زجاجي','احذف المصعد واستبدله بواحد أصغر']) assert.throws(()=>apartmentFromRevision(move,lifted),/^Error: لا يشمل هذا التعديل: /,move);
  for(const gone of ['شيل المصعد وحط مكانه غرفة','شيل المصعد وخلها درج بس','احذف المصعد وخله مخزن','احذف المصعد لأنه عند المدخل','احذف المصعد، مكانه عند المدخل ضيق','احذف المصعد والمدخل من الشرق','شيل المصعد وشيله من المخطط','احذف المصعد، ما له داعي','احذف المصعد وركب درج واحد','شيل المصعد وحط بداله مخزن','احذف المصعد، مكانه غلط','احذف المصعد وحول مكانه مخزن','احذف المصعد ووزع مساحته على الشقق','احذف المصعد وكبر الصالة','احذف المصعد، ما نحتاجه','احذف المصعد، يأخذ مساحة','احذف المصعد خلاص، الدرج يكفي']) assert.equal(liftWords(apartmentFromRevision(gone,lifted)),0,gone);
  // Written after the description as his change, a move takes no lift away either; and what was not done beside the removal is named.
  for(const move of ['شيل المصعد وحطه عند المدخل','شيل المصعد وانقله','احذف المصعد وضعه في الزاوية']) assert.equal(apartmentFromBrief(withChange('عمارة سكنية 20 × 25 م، ثلاثة أدوار، شقتين في كل دور',move)).floors.level_1.rooms.filter(r=>r.role==='elevator').length,1,move);
  assert.throws(()=>apartmentFromBrief(withChange('عمارة سكنية 20 × 25 م، ثلاثة أدوار، شقتين في كل دور','احذف المصعد وأعد إضافته عند المدخل')),/مستبعد أم مطلوب/);
  for(const left of ['كبر المدخل','كبر الفناء','وسع الحوش']) assert.equal(leftUndone('احذف المصعد و'+left),left);
  assert.equal(leftUndone('احذف المصعد وكبر الفناء 5×6'),'');
  // Nothing of it was done, and the answer does not say that a part of it was.
  { const court=apartmentFromBrief('عمارة سكنية 24 × 28 م، ثلاثة أدوار، شقتين في كل دور، فناء 4×5'), note=(text,on)=>changeNote(text,on,apartmentFromRevision(text,on));
    assert.match(note('احذف المصعد وكبر المدخل',court),/لا يشمل هذا التعديل: «كبر المدخل»/); assert.doesNotMatch(note('احذف المصعد وكبر المدخل',court),/نفّذنا من/);
    assert.match(note('احذف المصعد وكبر الفناء',court),/بقي الفناء 4 × 5 م\. لتغييره اكتب مقاسه/); assert.doesNotMatch(note('احذف المصعد وكبر الفناء',court),/لا يشمل/);
    assert.match(note('احذف المصعد وكبر الفناء',lifted),/لا يشمل هذا التعديل: «كبر الفناء»/); }
  // A brief that said «بدون مصعد» and was given one by a later change is not told that none is drawn.
  const given=apartmentFromRevision('أضف مصعد',bare); assert.equal(shape(given),shape(lifted)); assert.equal(apartmentConfirmation(given).rows.some(row=>row.key==='lift'),false);
  assert.match(given.meta.acs_apartment.assumptions[1],/المصعد حيّز مقترح/);
  // With the side or the court, and through a side change: the choice stays.
  const both=apartmentFromRevision('المدخل من الشمال واحذف المصعد',lifted);
  assert.deepEqual([both.meta.acs_apartment.street_edge,both.meta.acs_apartment.no_lift,liftWords(both)],['N',true,0]); validate(both,20,25,3);
  assert.equal(apartmentFromRevision('المدخل من الغرب',both).meta.acs_apartment.no_lift,true);
  const wide=apartmentFromBrief('عمارة سكنية 28×28 م، ثلاثة أدوار، شقتين في كل دور، مع فناء داخلي 4 × 5'), open=apartmentFromRevision('احذف المصعد',wide);
  assert.deepEqual([open.meta.acs_apartment.courtyard.rect_m.slice(2),liftWords(open)],[[4,5],0]); validate(open,28,28,3);
  assert.equal(liftWords(apartmentFromRevision('احذف الفناء والمصعد غير مطلوب',wide)),0); assert.equal(apartmentFromRevision('احذف الفناء',wide).meta.acs_apartment.no_lift,undefined);
  // Nothing to do is said, with the words that do the other; nothing is drawn.
  assert.throws(()=>apartmentFromRevision('احذف المصعد',bare),/^Error: لم يتغيّر شيء: لا يوجد مصعد في هذا المبنى\. لإضافته اكتب «أضف مصعد»\.$/);
  assert.throws(()=>apartmentFromRevision('أضف مصعد',lifted),/^Error: لم يتغيّر شيء: في المبنى مصعد واحد بجانب الدرج، ولا ترسم المسودة المجانية مصعدًا ثانيًا\.$/);
  assert.throws(()=>apartmentFromRevision('احذف المصعد وأضف مصعد',lifted),/احذف المصعد.*أضف مصعد|حذف المصعد وإضافته/);
  // What forbids it, asks about it or is said of a part of it takes nothing away.
  for(const keep of ['لا تحذف المصعد','ما نبي نشيل المصعد','إياك تحذف المصعد','ما نستغني عن المصعد','لا تلمس المصعد','كم تكلفة حذف المصعد؟','ليش ما فيه مصعد؟','احذف باب المصعد','كبّر المصعد','انقل المصعد','ما نبي المصعد وسط الصالة','احذف مصعد الخدمة','وين المصعد؟']) {
    let after=null; try { after=apartmentFromRevision(keep,lifted); } catch(error) { assert.equal(error.code,'LOCAL_APARTMENT_UNSUPPORTED',keep); } assert.equal(after,null,keep);
    const turned=(()=>{ try { return apartmentFromRevision('المدخل من الشمال، '+keep,lifted); } catch { return null; } })(); if(turned) assert.equal(turned.meta.acs_apartment.no_lift,undefined,keep);
  }
  // A drawing saved while every draft had a lift keeps it through another change, and still says that its brief ruled it out.
  const old=structuredClone(lifted), said=old.meta.acs_apartment; said.brief=none; said.understanding.not_drawn=[{key:'no_elevator',text:'بدون مصعد: تحجز المسودة المجانية حيّزاً لمصعد واحد بجانب الدرج'}];
  let later=old; for(const side of ['الشمال','الغرب']) {
    later=apartmentFromRevision('المدخل من '+side,later);
    assert.equal(later.floors.level_1.rooms.filter(r=>r.role==='elevator').length,1); assert.deepEqual(apartmentConfirmation(later).notDrawn,['بدون مصعد: في هذه المسودة حيّز لمصعد واحد بجانب الدرج. لحذفه اكتب «احذف المصعد»']);
  }
  later=apartmentFromRevision('احذف المصعد',later); assert.deepEqual([liftWords(later),apartmentConfirmation(later).notDrawn],[0,[]]);
  // The stair's place is said of the stair alone.
  const east=apartmentConfirmation(apartmentFromBrief(none+'، ونواة الدرج في الطرف الشرقي')).notDrawn; assert.ok(east.length); for(const line of east) { assert.match(line,/في وسط المبنى/); assert.doesNotMatch(line,/مصعد/); }
  // A drawing changed by hand is still seen in a building without a lift, and the ready example takes the change too.
  const hand=structuredClone(bare); hand.floors.level_1.rooms[3].rect[2]+=.1; assert.throws(()=>apartmentFromRevision('المدخل من الشرق',hand),/تعديلات يدوية/);
  assert.equal(liftWords(apartmentFromRevision('احذف المصعد',apartmentSample({withSite:true}))),0);
  assert.equal(JSON.stringify(apartmentFromRevision('المدخل من الشمال',lifted)).includes('no_lift'),false,'a building with a lift carries no new mark');
}
{
  // A change this draft does not make has ways on (visitor check 2026-12-29): the part of it that it can make, and his description with the
  // change after it. The description holds what he wrote and what the drawing took from him since, and it draws that same building.
  const brief='عمارة 18 في 22 متر، ثلاثة أدوار، شقتين في الدور', first=apartmentFromBrief(brief), line='\nالتعديل المطلوب: ';
  const refused='احذف المصعد وكبّر المجلس';
  assert.throws(()=>apartmentFromRevision(refused,first),/^Error: لم نطبّق التعديل، لأن فيه ما لا يشمله: «كبر المجلس»\. .*اكتب تعديل المصعد وحده ليُطبَّق\.$/);
  assert.deepEqual(doablePart(refused,first),{does:'احذف المصعد',left:'كبر المجلس'});
  assert.equal(liftWords(apartmentFromRevision(doablePart(refused,first).does,first)),0,'the part offered is one the draft makes');
  assert.deepEqual(doablePart('كبّر المجلس والمدخل من الشرق',first),{does:'المدخل من الشرق',left:'كبر المجلس'});
  assert.deepEqual(doablePart('كبّر المجلس',first),{does:'',left:'كبر المجلس'});
  assert.equal(doablePart('أضف مصعد وكبّر المجلس',first).does,'','a lift that is there is not offered again');
  assert.equal(doablePart('المدخل من الشرق والمدخل من الغرب',first).does,'','one side of two is not chosen for him');

  assert.equal(briefWithChange(first,refused),brief+line+'احذف المصعد، وكبّر المجلس','his words, with a comma after what he says of the lift');
  assert.equal(briefWithChange(first,'كبّر المجلس'),brief+line+'كبّر المجلس');
  assert.equal(briefWithChange(null,'كبّر المجلس'),'كبّر المجلس','nothing drawn: his own words');
  assert.equal(briefWithChange(apartmentSample({withSite:true}),'كبّر المجلس'),'عمارة سكنية 20 × 25 م، 3 أدوار، شقتان في كل دور'+line+'كبّر المجلس','an example has no description: its size and storeys are said');

  const wide='عمارة 26 في 30 متر، ثلاثة أدوار، شقتين في الدور';
  for(const [from,edits,change,text] of [
    [brief,['المدخل من الغرب','احذف المصعد'],'كبّر المجلس','المدخل من الغرب، بدون مصعد، كبّر المجلس'],
    [brief,['المدخل من الغرب'],'كبّر المجلس والمدخل من الشرق','كبّر المجلس والمدخل من الشرق'],
    [brief+'، المدخل من الشمال',['المدخل من الغرب'],'كبّر المجلس','المدخل من الغرب، كبّر المجلس'],
    [brief+'، بدون مصعد',['أضف مصعد'],'كبّر المجلس','مع مصعد، كبّر المجلس'],
    [wide+'، مع فناء 4 × 5 م',['احذف الفناء'],'غيّر لون الواجهة','بدون فناء، غيّر لون الواجهة'],
    [wide+'، مع فناء 4 × 5 م',['فناء 5 × 6 م'],'أضف دور رابع','فناء داخلي 5 × 6 م، أضف دور رابع'],
    [wide+'، بدون فناء',['فناء 4 × 5 م'],'كبّر المجلس','فناء داخلي 4 × 5 م، كبّر المجلس']]) {
    let model=apartmentFromBrief(from); for(const edit of edits) model=apartmentFromRevision(edit,model);
    const whole=briefWithChange(model,change), what=from+' / '+edits.join(' / ')+' / '+change;
    assert.equal(whole,from+line+text,what);
    // Pressed «ارسم», it draws the building he had, the change's own side being the later word, and names what it leaves out.
    const again=apartmentFromBrief(whole), [a,b]=[again,model].map(m=>m.meta.acs_apartment), side=/الشرق/.test(change)?'E':b.street_edge;
    assert.deepEqual([a.width_m,a.depth_m,a.occupied_levels,a.street_edge,a.courtyard?.rect_m,a.no_lift],[b.width_m,b.depth_m,b.occupied_levels,side,b.courtyard?.rect_m,b.no_lift],what);
    const named=apartmentConfirmation(again).notDrawn; assert.equal(named.length,1,what+': '+named);
    assert.match(named[0],/^التعديل المطلوب «(?:كبر المجلس|غير لون الواجهة|أضف دور رابع)»: لا تنفّذه المسودة المجانية$/,what);
    // A second refused change goes after the first.
    assert.equal(briefWithChange(again,'أضف مسبح'),whole+'، أضف مسبح',what);
  }
  // Two sides, or a court and none, in one description are still asked about: only the change's own line is the later word.
  assert.throws(()=>apartmentFromBrief(brief+'، المدخل من الشمال، المدخل من الغرب'),/أكثر من جهة/);
  assert.equal(apartmentFromBrief(brief+'، المدخل من الشمال'+line+'المدخل من الغرب').meta.acs_apartment.street_edge,'W');

  // A change of several lines stands on one; what is written under it, as an answer of the questions panel is, is of the description.
  assert.equal(briefWithChange(first,'احذف المصعد\nكبّر المجلس،\nوالمدخل من الغرب'),brief+line+'احذف المصعد، كبّر المجلس، والمدخل من الغرب');
  assert.deepEqual(apartmentConfirmation(apartmentFromBrief(brief+line+'كبّر المجلس\nأريد حدود الأرض مفتوحة بدون سور')).notDrawn,['التعديل المطلوب «كبر المجلس»: لا تنفّذه المسودة المجانية']);
  assert.equal(briefWithChange(apartmentFromBrief(brief+line+'كبّر المجلس\nبدون سور'),'أضف مسبح'),brief+line+'كبّر المجلس، أضف مسبح\nبدون سور');

  // The designer is offered for what it can take: a type closed for now, or a shape ACS does not draw, is not sold.
  for(const text of ['كبّر المجلس','أضف دور رابع',refused]) assert.equal(designerTakes(text),true,text);
  for(const text of ['حوّلها إلى عيادة أسنان','خلّ المجلس دائري']) assert.equal(designerTakes(text),false,text);
}
{
  // The third independent look (30 December). A yes to the lift is its whole answer: what else stands after a colon is of something else.
  const lifts=text=>apartmentFromBrief(text).floors.level_1.rooms.filter(r=>r.role==='elevator').length, plan='عمارة سكنية 20 × 25 م، ثلاثة أدوار، شقتين في كل دور';
  for(const no of ['بدون مصعد','بلا مصعد','ما نبي مصعد','المصعد غير مطلوب','لا يوجد مصعد']) {
    for(const rest of ['3 أدوار، شقتين في كل دور، 20 × 25 م','20 × 25 م، ثلاثة أدوار، شقتين في كل دور','مطلوب ثلاثة أدوار، شقتين في كل دور، 20 × 25 م','لازم المدخل من الجنوب، 3 أدوار، شقتين في كل دور، 20 × 25 م'])
      for(const mark of [': ',' : ','، ']) assert.equal(lifts('عمارة سكنية '+no+mark+rest),0,no+mark+rest);
    // A dash ends the clause: nothing is left to ask about.
    assert.equal(lifts('عمارة سكنية '+no+' - 3 أدوار - شقتين في كل دور - 20 × 25 م'),0,no);
  }
  for(const other of ['المسبح','مسبح','البلكونات','السور','غرفة السائق']) for(const no of ['لا','لا يوجد','غير مطلوب']) for(const between of [' - ',' / ',' | ',' – ','، ','\n',' ']) for(const yes of ['يوجد','نعم','فيه','نبي','مطلوب'])
    assert.equal(lifts(plan+between+other+': '+no+between+'المصعد: '+yes),1,other+': '+no+between+'المصعد: '+yes);
  for(const kept of [' - القبو غير مطلوب - مصعد',' - مسبح لا - مصعد',' / المسبح غير مطلوب / المصعد جنب الدرج']) assert.equal(lifts(plan+kept),1,kept);
  for(const gone of [' - المصعد - لا',' - المصعد – غير مطلوب',' - المصعد: لا - المسبح: يوجد',' / المصعد: غير مطلوب / الحديقة: نعم',' - بدون سور - بدون مصعد']) assert.equal(lifts(plan+gone),0,gone);

  // Taken from its place to another, whatever the verb: no lift is taken away, and he is told that no move is drawn.
  const mine=apartmentFromBrief(plan);
  for(const move of ['شيل المصعد وابغاه عند المدخل','شيل المصعد وابيه جنب الباب','شيل المصعد ورجعه عند المدخل','شيل المصعد وسوه جنب الدرج','شيل المصعد وقربه من المدخل','ما نبي المصعد جنب الدرج، نبيه عند المدخل','احذف المصعد وركبه في الزاوية','شيل المصعد، يكون عند المدخل احسن'])
    assert.throws(()=>apartmentFromRevision(move,mine),/لا يشمل هذا التعديل: «(?:شيل|احذف|ما نبي) المصعد/,move);
  for(const gone of ['احذف المصعد وخله مخزن','احذف المصعد لأنه عند المدخل','احذف المصعد، مكانه عند المدخل ضيق','احذف المصعد والمدخل من الشرق','شيل المصعد وشيله من المخطط','احذف المصعد، ما له داعي']) assert.equal(liftWords(apartmentFromRevision(gone,mine)),0,gone);

  // «بدور أرضي» counts the storeys of a place of his own; «بالدور الأرضي» is a place in the building drawn.
  const sample=apartmentSample({withSite:true});
  for(const own of ['ابي مطعم بدور أرضي','نبي مكتب بطابق أرضي','ابي كوفي على دور أرضي','حط لي مطعم بدور أرضي','ودي افتح مطعم بدور أرضي']) for(const on of [mine,sample]) assert.notEqual(changeOf(own,on),'sure',own);
  for(const part of ['أضف مطعم بالدور الأرضي','أضف مطعم في الدور الأرضي','ابي محل في الدور الأرضي']) assert.equal(changeOf(part,mine),'sure',part);
}
{
  // The fifth independent look (30 December). What the page shows under «لم نفهم هذا» of the lift is neither drawn nor left out in silence.
  const draw=text=>apartmentFromBrief(text,{}), lifts=text=>draw(text).floors.level_1.rooms.filter(r=>r.role==='elevator').length, plan='عمارة سكنية 20 × 25 م، ثلاثة أدوار، شقتين في كل دور';
  for(const gone of ['، بدون مصعد - مسبح','، بدون مصعد - روف','، بدون مصعد • مسبح','، ما نبي مصعد - مصلى',' - المخزن - المصعد غير مطلوب','، سطح - مصعد غير مطلوب','، الديوانية - المصعد لا','، المصعد غير مطلوب للعمارة','، المصعد مو ضروري للمبنى','، المصعد: لا للعمارة','، المصعد ليس مطلوبا','، لا ترسم المصعد','، القبو غير مطلوب - المصعد أيضا لا','، عدم وجود مصعد','\nمرافق غير مطلوبة:\n- مسبح\n- مصعد','\nغرف غير مطلوبة:\n- مسبح\n- مصعد','، غير مطلوب - مصعد - مسبح','، العمارة ما فيها - مصعد - مسبح','، المسبح والمصعد - غير مطلوب','، القبو غير مطلوب، والمصعد أيضا'])
    assert.equal(lifts(plan+gone),0,gone);
  for(const kept of ['، المسبح لا بس المصعد في الوسط','، المستودع غير مطلوب بس المصعد مطلوب','، المحلات لا بس ضروري مصعد','، المخزن لا يوجد لكن المصعد: نعم','، النافورة: لا - المصعد: نعم','، النافورة غير مطلوبة - مصعد','، مع مصعد وبدون مسبح'])
    assert.equal(lifts(plan+kept),1,kept);
  for(const doubt of ['، بدون قبو - وكذلك المصعد','، القبو غير مطلوب - والمصعد','، مصعد واحد والممر الخلفي: لا','، ما نقدر نسكن بدون مصعد','، لا نقبل عمارة بدون مصعد','، لا تكون بدون مصعد','، مصعد، لا تحطه قدام المدخل'])
    assert.throws(()=>draw(plan+doubt),error=>/^كتبتَ «[^»]+»: هل /.test(error.message)&&/مع مصعد|«مع»|بدون/.test(error.message),doubt);

  // A place given to the lift after its removal, in whatever words, makes a move of it.
  const mine=draw(plan), courted=draw(plan.replace('20 × 25','24 × 28')+'، فناء 4×5'), bare=draw(plan.replace('20 × 25','24 × 28')), courtOf=m=>m.meta.acs_apartment.courtyard?.rect_m?.slice(2).join('×')??'';
  for(const move of ['شيل المصعد، ما عجبني مكانه، حطه عند المدخل','شيل المصعد لأن موقعه غلط والصح عند المدخل','شيل المصعد وخل مكانه عند المدخل','شيل المصعد عشان ننقله عند المدخل','شيل المصعد لأنه لازم يكون عند المدخل','شيل المصعد وخل بابه على المدخل','احذف المصعد وأعد مكانه','شيل المصعد وحط المصعد عند المدخل','شيل المصعد ونبي مصعد عند المدخل','شيل المصعد. الأفضل يكون جنب الدرج'])
    assert.throws(()=>apartmentFromRevision(move,mine),/لا يشمل هذا التعديل: «(?:شيل|احذف) المصعد/,move);
  for(const gone of ['احذف المصعد لأن مكانه عند المدخل مزعج','احذف المصعد، ما أبغاه عند المدخل','احذف المصعد لأنه يكون غالي على المستأجرين','احذف المصعد كليا','احذف المصعد للتوفير','احذف المصعد وضم مكانه للصالة','احذف المصعد وضيف مخزن وحطه عند المدخل']) assert.equal(liftWords(apartmentFromRevision(gone,mine)),0,gone);
  assert.match(leftUndone('احذف المصعد وعدل المدخل'),/عدل المدخل/); assert.match(leftUndone('احذف المصعد وضيف مخزن وحطه عند المدخل'),/مخزن.*حطه عند المدخل/);
  // A court that is not there is not widened into being, and one named with the lift goes with it.
  for(const wider of ['احذف المصعد ووسع الحوش','احذف المصعد وكبر الفناء']) { assert.equal(courtOf(apartmentFromRevision(wider,bare)),'',wider); assert.equal(courtOf(apartmentFromRevision(wider,courted)),'4×5',wider); assert.notEqual(leftUndone(wider),'',wider); }
  for(const both of ['احذف المصعد والفناء','احذف المصعد، والفناء','شيل المصعد والحوش الداخلي','المصعد والفناء غير مطلوبين','الفناء والمصعد ما نبيهم','احذف المصعد وكذلك الفناء','ما نبي المصعد والفناء']) for(const on of [bare,courted]) { const after=apartmentFromRevision(both,on); assert.equal(courtOf(after),'',both); assert.equal(liftWords(after),0,both); }
  for(const asks of ['بدون مصعد وفناء','المصعد غير مطلوب والفناء']) assert.throws(()=>apartmentFromRevision(asks,courted),/هل تريد حذف الفناء مع المصعد/,asks);
  assert.equal(courtOf(apartmentFromRevision('احذف المصعد وضيف فناء',bare)),'4×5'); assert.equal(courtOf(apartmentFromRevision('احذف المصعد وفناء 5×6',courted)),'5×6');
}
{
  // The sixth independent look (30 December).
  const draw=text=>apartmentFromBrief(text,{}), lifts=text=>draw(text).floors.level_1.rooms.filter(r=>r.role==='elevator').length, plan='عمارة سكنية 20 × 25 م، ثلاثة أدوار، شقتين في كل دور';
  // «بدون مسبح⏎المصعد»: «لا تمس المصعد» is a whole word, and never crosses a line.
  for(const gone of ['\nبدون مسبح\nالمصعد غير مطلوب','\nما نبي مسبح\nالمصعد: لا','\nما نبي مستودع\nالمصعد ما نبيه','\nلا نريد مسبحا\nالمصعد غير مطلوب','\nمرافق غير مطلوبة: مسبح، مصعد','\nخدمات غير مطلوبة: مصعد','\nمرافق ما نبيها: مسبح، مصعد','، المصعد ما ابيه في المبنى','، المصعد: لا عشان التكلفة','، صفر مصاعد'])
    assert.equal(lifts(plan+gone),0,gone);
  for(const thing of ['نافورة','خيمة','ديكورات','تشجير','أثاث','حضانة']) for(const [no,turn] of [['بدون',' بس نبي '],['ما نبي',' لكن نبي '],['بدون',' مع '],['ما نبي',' ونبي ']]) assert.equal(lifts(plan+'، '+no+' '+thing+turn+'مصعد'),1,no+' '+thing+turn);
  for(const kept of ['، ما نبي أكثر من مصعد','، لا تمس المصعد','، لا تغير مكان المصعد','، الدرج ما يكفي لازم مصعد']) assert.equal(lifts(plan+kept),1,kept);
  for(const doubt of ['، ما نبي عمارة بدون مصعد','، المستأجرين ما يبون بدون مصعد']) assert.throws(()=>draw(plan+doubt),error=>/^كتبتَ «[^»]+»: هل /.test(error.message),doubt);
  // Beside a removed lift a court is added, or taken away, only where he plainly asks for it; anything else said of it is named.
  const wide=plan.replace('20 × 25','24 × 28'), bare=draw(wide), courted=draw(wide+'، فناء 4×5'), lift=m=>m.floors.level_1.rooms.some(r=>r.role==='elevator'), courtOf=m=>m.meta.acs_apartment.courtyard?.rect_m?.slice(2).join('×')??'';
  for(const [change,named] of [['احذف المصعد عشان نوسع الحوش',false],['احذف المصعد لأن الحوش ضيق',false],['احذف المصعد ووسع الحوش شوي',true],['احذف المصعد ورتب الفناء',true],['احذف المصعد وخل الحوش أكبر',true],['احذف المصعد وبلط الحوش',true],['احذف المصعد وخل الفناء مثل ما هو',false]]) {
    for(const [now,court] of [[bare,''],[courted,'4×5']]) { const made=apartmentFromRevision(change,now); assert.equal(lift(made),false,change); assert.equal(courtOf(made),court,change); }
    assert.equal(leftUndone(change)!=='',named,change);
  }
  for(const both of ['احذف المصعد مع الفناء','احذف المصعد وشيل معه الفناء','احذف المصعد وبدون فناء']) for(const now of [bare,courted]) { const made=apartmentFromRevision(both,now); assert.equal(lift(made),false,both); assert.equal(courtOf(made),'',both); }
  for(const adds of ['احذف المصعد وأضف فناء','احذف المصعد مع فناء','احذف المصعد ونبي حوش','احذف المصعد وخل مكانه فناء','احذف المصعد ونبي فناء داخلي كبير في منتصف المبنى','نبي فناء بدون مصعد','المصعد: لا، الفناء: نعم']) { const made=apartmentFromRevision(adds,bare); assert.equal(lift(made),false,adds); assert.equal(courtOf(made),'4×5',adds); }
  // «ووزّع مكانه على الشقق» is of the place it leaves; «شوف له مكان ثاني» is of the lift.
  for(const [change,named] of [['احذف المصعد ووزع مكانه على الشقق','وزع مكانه'],['احذف المصعد وقسم مكانه بين الشقتين','قسم مكانه'],['احذف المصعد وافتح مكانه على الصالة','افتح مكانه'],['احذف المصعد وخل المدخل أوسع','خل المدخل'],['احذف المصعد ما نبيه',''],['احذف المصعد من العمارة كلها','']]) { assert.equal(lift(apartmentFromRevision(change,bare)),false,change); assert.ok(named?leftUndone(change).includes(named):leftUndone(change)==='',change); }
  for(const move of ['شيل المصعد عشان ننقله لمكان ثاني','شيل المصعد لأني أبيه في مكان ثاني','شيل المصعد، المفروض يكون ناحية المدخل','شيل المصعد لأن مكانه مو مناسب، شوف له مكان ثاني','شيل المصعد وخله يفتح جهة المدخل']) assert.throws(()=>apartmentFromRevision(move,bare),/لا يشمل هذا التعديل: «شيل المصعد/,move);
}
{
  // The seventh independent look (30 December). A wish for the lift and a refusal of something else, in one sentence, whatever the other thing is called.
  const draw=text=>apartmentFromBrief(text,{}), lifts=text=>draw(text).floors.level_1.rooms.filter(r=>r.role==='elevator').length, plan='عمارة سكنية 20 × 25 م، ثلاثة أدوار، شقتين في كل دور';
  for(const kept of ['، ما نبي حديقة بس لا بد من مصعد','، بدون مسبح لكن لابد من مصعد','، ما نبي مسبح بس تأكد من المصعد','، نبي مصعد، مافي داعي لنافورة','، لازم مصعد، لا داعي لتشجير','، النافورة غير مطلوبة بس نبي مصعد','، نبي مصعد بس التشجير: لا',
    '\nفيها:\n- مسبح\n- مصعد\nما له داعي:\n- نافورة']) assert.equal(lifts(plan+kept),1,kept);
  for(const gone of ['\nبدون:\n- نافورة\n- مصعد. المدخل من الشمال','\nما نبي: مسبح، مجلس نساء، غرفة غسيل، مصعد','. السور مو لازم وكذلك المصعد','. ما أبغى باركيه وكذلك المصعد','، المصعد حلو بس ما نبيه']) assert.equal(lifts(plan+gone),0,gone);
  for(const doubt of ['، أهم شي المصعد والمسبح مو لازم','، ضروري المصعد وغرفة الخادمة ما نبيها','، محد يستأجر بدون مصعد','، مستحيل بدون مصعد','، كنا ما نبي مصعد بس الحين نبيه','، كنا نبي مصعد بس خلاص ما نبيه']) assert.throws(()=>draw(plan+doubt),error=>/^كتبتَ «[^»]+»: هل /.test(error.message),doubt);

  // The lift refused only in some case is asked about; a courtesy is no condition; a lift he asks for after refusing something else is drawn.
  for(const doubt of ['. لو زادت التكلفة شيلوا المصعد','. اذا ما كفت المساحة بدون مصعد','، احذفوا المصعد لو زادت التكلفة','، بيتنا القديم فيه مصعد']) assert.throws(()=>draw(plan+doubt),error=>error.code==='APARTMENT_DETAIL_UNCLEAR'||/مطلوب أم مستبعد|مستبعد أم مطلوب/.test(error.message),doubt);
  for(const gone of ['. لو سمحتم بدون مصعد','. اذا امكن بدون مصعد']) assert.equal(lifts(plan+gone),0,gone);
  for(const kept of ['. لو سمحتم نبي مصعد','. ما ابي قبو بس يكون فيها مصعد','، بدون بلكونات لكن يكون فيها مصعد']) assert.equal(lifts(plan+kept),1,kept);

  // A change with a sign, a list mark or quotes beside it, and two changes joined by a mark of his own.
  const mine=draw(plan), court=draw(plan+'، فناء 4×5'), read=(change,on)=>{ const m=apartmentFromRevision(change,on), a=m.meta.acs_apartment; return [m.floors.level_1.rooms.some(r=>r.role==='elevator')?'lift':'none',a.courtyard?.rect_m?'court':'-',a.street_edge].join(' '); };
  for(const change of ['احذف المصعد 🙏','👍 احذف المصعد','احذف المصعد ❌','- احذف المصعد','• احذف المصعد','1- احذف المصعد','«احذف المصعد»','"احذف المصعد"']) { assert.equal(read(change,mine),'none - N',change); assert.equal(read(change,court),'none court N',change); }
  for(const between of [' و ',' + ',' - ',' / ','\n- ']) { assert.equal(read('احذف المصعد'+between+'اضف فناء',mine),'none court N',between); assert.equal(read('احذف المصعد'+between+'المدخل من الجنوب',mine),'none - S',between); }
  for(const change of ['1- احذف المصعد 2- المدخل من الجنوب','المدخل من الجنوب وكمان بدون مصعد','المدخل من الجنوب، كمان بدون مصعد']) assert.equal(read(change,mine),'none - S',change);
  assert.equal(leftUndone('احذف المصعد وكمان أضف بلكونات'),'أضف بلكونات');
  for(const change of ['المصعد: لا، الفناء: لا','المصعد غير مطلوب، الفناء غير مطلوب']) for(const on of [mine,court]) assert.equal(read(change,on),'none - N',change);
  assert.equal(read('المصعد: نعم، الفناء: لا',court),'lift - N'); assert.equal(read('احذف المصعد، الفناء: نعم',mine),'none court N');
}
{
  // The eighth independent look (30 December): the lift is drawn or left out only where his words are plain, and asked about in every other case.
  const draw=text=>apartmentFromBrief(text,{}), lifts=text=>draw(text).floors.level_1.rooms.filter(r=>r.role==='elevator').length, plan='عمارة سكنية 20 × 25 م، ثلاثة أدوار، شقتين في كل دور';
  for(const gone of ['، غرفة الخادمة مطلوبة بس من غير مصعد','، المواقف مطلوبة لكن من غير مصعد، المدخل من الشمال','، المواقف مطلوبة بس من دون مصعد','، نبي كل شي بس المصعد ما نبيه','، مشب بس المصعد ملغي','، المصعد (ملغي)','، نبي حديقة بدون مصعد','، ما نبي تشجير وكذلك المصعد'])
    assert.equal(lifts(plan+gone),0,gone);
  // His wish in a part of its own, and a refusal of something else after the mark.
  for(const wish of ['نبي مصعد','أبغى مصعد','لازم مصعد','أهم شيء المصعد']) for(const other of ['ما له داعي النافورة','غير مطلوب نافورة','مو محتاجين نافورة','مو لازم مسبح','النافورة ما نبيها'])
    assert.equal(lifts(plan+'، '+wish+'، '+other),1,wish+'، '+other);
  const asked=['أهم شيء المصعد والمسبح ما نبيه','المهم المصعد والمسبح مو لازم','النافورة غير مطلوبة بس مصعد','ما نبي إضافات غير المصعد','ما نبي شي زيادة بس مصعد','بدون إضافات فقط مصعد','نبي مصعد النافورة: لا','النافورة ما نبيها مصعد',
    'المصعد ملغي غرفة سائق ومواقف','محنا محتاجين مصعد','نكتفي بالدرج','نبي مصعد، مو لازم'];
  for(const doubt of asked) {
    assert.throws(()=>draw(plan+'، '+doubt),error=>/^كتبتَ «[^»]+»: هل «مصعد» مطلوب أم مستبعد؟/.test(error.message),doubt);
    // The words he is told to write settle it.
    assert.equal(lifts(plan+'، '+doubt+'\nمع مصعد'),1,doubt+' + مع مصعد');
  }
  assert.equal(lifts(plan+'، نكتفي بالدرج\nبدون مصعد'),0); assert.throws(()=>draw(plan+'\nبدون مصعد\nمع مصعد'),/مطلوب أم مستبعد/);
  // What he only praises is not taken away with the thing before it.
  const wide=plan.replace('20 × 25','24 × 28')+'، فناء 4×5', on=draw(wide), read=change=>{ const m=apartmentFromRevision(change,on); return [m.floors.level_1.rooms.some(r=>r.role==='elevator')?'lift':'none',m.meta.acs_apartment.courtyard?.rect_m?'court':'-'].join(' '); };
  for(const fine of ['تمام','زين','حلو','طيب','ممتاز']) { assert.equal(read('احذف الفناء والمصعد '+fine),'lift -',fine); assert.equal(read('احذف المصعد والفناء '+fine),'none court',fine); }
  assert.equal(read('احذف المصعد والفناء'),'none -'); assert.equal(read('احذف المصعد تمام'),'none court');
}
{
  // The ninth independent look (30 December): his answer settles the question however he adds it, a refusal of something else takes no lift away, and what he praises stays.
  const draw=text=>apartmentFromBrief(text,{}), lifts=text=>draw(text).floors.level_1.rooms.filter(r=>r.role==='elevator').length, plan='عمارة سكنية 20 × 25 م، ثلاثة أدوار، شقتين في كل دور';
  for(const doubt of ['أهم شيء المصعد والمسبح ما نبيه','نكتفي بالدرج','محد يستأجر بدون مصعد']) {
    assert.throws(()=>draw(plan+'، '+doubt),/مطلوب أم مستبعد/,doubt);
    for(const join of [' ','، ',' - ','. ','\n','\n- ']) for(const [answer,want] of [['مع مصعد',1],['بدون مصعد',0],['مع أسانسير',1],['بدون أسانسير',0]]) assert.equal(lifts(plan+'، '+doubt+join+answer),want,doubt+join+answer);
    assert.equal(lifts(plan+'، '+doubt+' ومع مصعد'),1,doubt);
    assert.throws(()=>draw(plan+'، '+doubt+'\nبدون مصعد\nمع مصعد'),/مطلوب أم مستبعد/,doubt);
  }
  for(const kept of ['درج ومصعد، ماله داعي ديكورات','يكون فيها مصعد، ما له داعي النافورة','مصعد، ما له داعي النافورة']) assert.equal(lifts(plan+'، '+kept),1,kept);
  // A change: praise after a comma, a dash or «+», with a sign or another change after it.
  const wide=plan.replace('20 × 25','24 × 28')+'، فناء 4×5', on=draw(wide), read=change=>{ const m=apartmentFromRevision(change,on), a=m.meta.acs_apartment; return [m.floors.level_1.rooms.some(r=>r.role==='elevator')?'lift':'none',a.courtyard?.rect_m?.slice(2).join('×')??'-',a.street_edge].join(' '); };
  for(const join of ['، ',' - ',' + ','، و',' و']) for(const fine of ['تمام','زين','حلو','طيب','ممتاز','اوكي','ماشي','جميل']) for(const after of ['',' 👍','، شكرا']) {
    assert.equal(read('احذف الفناء'+join+'المصعد '+fine+after),'lift - N',join+fine+after); assert.equal(read('احذف المصعد'+join+'الفناء '+fine+after),'none 4×5 N',join+fine+after);
    assert.equal(leftUndone('احذف المصعد'+join+'الفناء '+fine+after),'',join+fine+after);
  }
  assert.equal(read('احذف الفناء والمصعد تمام والمدخل من الجنوب'),'lift - S'); assert.equal(read('المصعد تمام، احذف الفناء'),'lift - N'); assert.equal(read('احذف الفناء، المصعد'),'none - N'); assert.equal(read('احذف الفناء والمصعد 👍'),'none - N');
  // Praised or found small, and then changed: a size is drawn, and without one the note tells that the court stayed.
  for(const change of ['احذف المصعد، الفناء تمام، خله 5×5','احذف المصعد، الفناء صغير، خله 5×5','احذف المصعد والفناء جميل، كبّره إلى 5 × 5']) { assert.equal(read(change),'none 5×5 N',change); assert.equal(leftUndone(change),'',change); }
  assert.equal(read('المدخل من الجنوب، الفناء جميل، كبره 5×5'),'lift 5×5 S');
  for(const [change,plain] of [['احذف المصعد والفناء جميل، وسعه','none 4×5 N'],['المدخل من الجنوب، الفناء جميل، وسعه','lift 4×5 S']]) { assert.equal(read(change),plain,change); assert.match(changeNote(change,on,apartmentFromRevision(change,on)),/بقي الفناء 4 × 5 م/,change); }
}
{
  // The tenth independent look (30 December): a refusal of a thing the page has no name for takes no lift away, however he writes it.
  const lifts=text=>apartmentFromBrief(text,{}).floors.level_1.rooms.filter(r=>r.role==='elevator').length, plan='عمارة سكنية 20 × 25 م، ثلاثة أدوار، شقتين في كل دور، ';
  for(const wish of ['فيها مصعد','صالة ومطبخ ومصعد','مصعد كبير']) for(const no of ['ما له داعي','مو محتاجين','غير مطلوب','لا نرغب في','ممنوع']) for(const other of ['نافورة','نافوره','ديكورات','أعمدة','تشجير']) assert.equal(lifts(plan+wish+'، '+no+' '+other),1,wish+' '+no+' '+other);
  for(const kept of ['المصعد ضروري بس ما له داعي المسبح','فيها مصعد بس ما له داعي المسبح','فيها مصعد، لكن ما له داعي القبو','فيها مصعد مو محتاجين نافورة','مع مصعد (مو محتاجين خيمة)','الشلال: لا (المصعد جنب الدرج)','المظلات: لا (المصعد: نعم)','فيها مصعد، مافي داعي لجدار خارجي']) assert.equal(lifts(plan+kept),1,kept);
  for(const gone of ['مصعد، مو محتاجينه','المصعد، مو محتاجين له','مصعد، ما له داعي لانه غالي','المصعد، بصراحة ما نحتاجه','المصعد حلو بس مو ضروري','فيها مصعد، ما له داعي']) assert.equal(lifts(plan+gone),0,gone);
}
{
  // Said with no marks, and how it need not be made (30 December)
  const lifts=text=>apartmentFromBrief(text,{}).floors.level_1.rooms.filter(r=>r.role==='elevator').length, plan='عمارة سكنية 20 × 25 م، ثلاثة أدوار، شقتين في كل دور، ';
  for(const kept of ['المصعد حلو، مو لازم نسويه كبير','المصعد مهم بس مو لازم نحطه بالنص','المصعد مهم، مو لازم نبنيه جنب المجلس','المصعد: نعم (مو ضروري زجاج)','المصعد ضروري المسبح مو لازم']) assert.equal(lifts(plan+kept),1,kept);
  for(const gone of ['صالة كبيرة المصعد مو لازم غرفة خادمة','ثلاث غرف نوم المصعد ما نبيه','المصعد: لا (الدرج يكفي)','المصعد حلو بس مو ضروري الدرج يكفينا','المصعد حلو بس مو لازم الحين نسويه بعدين']) assert.equal(lifts(plan+gone),0,gone);
}
{
  // The eleventh independent look (30 December): what stands after «بس» is read as without it. It was let be as a manner of speaking, so the lift stayed and nothing was said.
  const plan='عمارة سكنية 24 × 28 م، ثلاثة أدوار، شقتين في كل دور، ', on=apartmentFromBrief(plan+'فناء 4×5',{}), off=apartmentFromBrief(plan+'بدون مصعد',{});
  const read=(change,from=on)=>{ const m=apartmentFromRevision(change,from), a=m.meta.acs_apartment; return [m.floors.level_1.rooms.some(r=>r.role==='elevator')?'lift':'none',a.courtyard?.rect_m?.slice(2).join('×')??'-',a.street_edge].join(' '); };
  for(const but of [' بس ','، بس ',' لكن ','، لكن ','\nبس ']) {
    for(const gone of ['ما نبي المصعد','المصعد ما له داعي','بدون مصعد','ما له داعي للمصعد','المصعد شيله']) {
      assert.equal(read('أبغى فناء 5×5'+but+gone),'none 5×5 N',but+gone); assert.equal(read('المدخل من الجنوب'+but+gone),'none 4×5 S',but+gone);
      for(const fine of ['كل شي تمام','التصميم حلو']) { assert.equal(read(fine+but+gone),'none 4×5 N',fine+but+gone); assert.equal(leftUndone(fine+but+gone),'',fine+but+gone); }
    }
    for(const wanted of ['أبغى مصعد','المصعد ضروري','رجع المصعد']) assert.equal(read('المدخل من الجنوب'+but+wanted,off),'lift - S',but+wanted);
    // The court he praises stays, and so does the lift: it was taken away with the thing refused before «بس» (twelfth look).
    for(const praise of ['تمام','زين','طيب','ماشي','أوكي']) {
      for(const no of ['احذف المصعد','ما نبي المصعد','المصعد ما نحتاجه']) assert.equal(read(no+but+'الفناء '+praise),'none 4×5 N',no+but+praise);
      assert.equal(read('احذف الفناء'+but+'المصعد '+praise),'lift - N',but+praise);
    }
    for(const kept of ['المصعد خله','المصعد مكانه','لا تحذف المصعد']) assert.equal(read('احذف الفناء'+but+kept),'lift - N',but+kept);
    assert.match(leftUndone('المدخل من الجنوب'+but+'المجلس يكون أكبر'),/المجلس يكون أكبر/,but);
  }
  assert.equal(read('احذف المصعد بس خل المدخل من الجنوب'),'none 4×5 S'); assert.equal(read('غير المدخل بس للجنوب'),'lift 4×5 S'); assert.equal(read('احذف المصعد بس'),'none 4×5 N'); assert.equal(read('احذف المصعد بس الفناء'),'none - N');
}
console.log('PASS local apartment: four Arabic briefs, physical cardinal entries, open courtyard and roof, shared circulation, paired apertures, stairs, immutable default source and guarded revisions');

// The two flats have distinct programmes. A route via the other flat is not independent access.
{
  const brief=readFileSync(new URL('../fixtures/briefs/west-core-apartment-ar.txt',import.meta.url),'utf8');
  const model=apartmentFromBrief(brief);
  const a=model.meta.acs_apartment;
  const short='عمارة على أرض 30×25 م، الشارع شمالي، أرضي وثلاثة أدوار، في كل دور شقتان، شقة أمامية وشقة خلفية، المدخل في الركن الشمالي الغربي، الدرج والمصعد في الجهة الغربية';
  const shorter=apartmentFromBrief(short+'، صالة عائلية وسط الشقة، بمقاس تقريبي 5 × 5 م، غرفتا نوم إضافيتان، مقاس كل غرفة تقريبًا 4 × 3.5 متر');
  assert.equal(apartmentFromBrief(short).meta.acs_apartment.variant,'west_core');
  assert.deepEqual(shorter.floors,model.floors,'room sizes or Arabic digits must not replace plot or storey counts');
  assert.throws(()=>apartmentFromBrief(short.replace('شمالي،','جنوبي،')),e=>e.code==='LOCAL_APARTMENT_UNSUPPORTED');
  assert.deepEqual([a.entry_corner,a.core_edge,a.width_m,a.depth_m],['NW','W',26,18]);
  assert.equal(a.understanding.sizes.length,4,'majlis, living room, kitchen and secondary bedroom sizes');
  assert.throws(()=>apartmentFromBrief(brief.replace('الأمامية أكبر','الأمامية أصغر')));
  assert.throws(()=>apartmentFromBrief(brief.replace('الشارع شمالي','الشارع شمالي بعرض 35 م')));
  assert.throws(()=>apartmentFromBrief(brief.replace('في كل دور شقتان','في كل دور ثلاث شقق')));
  assert.throws(()=>apartmentFromBrief(brief,{plotWidth:31,plotDepth:25}),e=>e.conflicts?.some(c=>c.key==='plot'));
  const revised=apartmentFromBrief(brief.replace('٥ × ٤٫٥','٦ × ٤٫٥'));
  const mismatch=apartmentConfirmation(revised);
  assert.ok(mismatch.reviewRequired&&mismatch.sizes.some(r=>r.asked.startsWith('6.00')&&r.drawn[0].startsWith('5.00')));
  assert.equal(revised.meta.acs_apartment.brief,brief.replace('٥ × ٤٫٥','٦ × ٤٫٥'));
  for(const levels of [5,6]){
    const larger=apartmentFromBrief(brief.replace('٣٠ متر واجهة × ٢٥','٣٤ متر واجهة × ٣٠'),{levels,prefer:{levels:'form'}});
    assert.equal(larger.levels.length,levels);
    assert.equal(withContextDetails(withDefaultRoof(larger)[0])[2],null);
  }
  assert.equal(apartmentFromBrief(brief.replace('الركن الشمالي الغربي','الزاوية الشمالية الغربية')).meta.acs_apartment.variant,'west_core');
  assert.throws(()=>apartmentFromBrief(brief.replace('لا أحتاج مجلس','أريد مجلس')),e=>e.question&&/مجلس/.test(e.message));
  const fourth=apartmentFromBrief(brief.replace('غرفتا نوم إضافيتان','ثلاث غرف نوم إضافية'));
  assert.ok(apartmentConfirmation(fourth).notDrawn.some(t=>/طلبت 4/.test(t)));
  const confirm=apartmentConfirmation(model);
  assert.ok(confirm.rows.some(r=>r.key==='parking'&&r.warn),'the spaces drawn are fewer than the estimate');
  const parks=model.site.features.filter(f=>f.kind==='parking');
  const walk=model.site.features.find(f=>f.kind==='path'&&f.id==='walk');
  assert.ok(parks.length&&walk&&parks.every(p=>!overlaps(p.rect,walk.rect)));
  assert.ok(model.site.features.some(f=>f.kind==='garden'));
  assert.deepEqual([a.layout,a.variant,a.street_edge],[4,'west_core','N']);
  assert.deepEqual([model.site.w,model.site.d,model.levels.length,a.units_per_floor,a.units_total],[30,25,4,2,8]);
  assert.deepEqual(a.bedrooms_by_unit,{west:3,east:2});
  assert.match(a.unit_labels.west,/الأمامية/);assert.match(a.unit_labels.east,/الخلفية/);
  assert.ok(confirm.rows.some(r=>r.key==='escape'&&r.warn),'four occupied storeys need a second stair');
  assert.deepEqual(auOpeningIdentityIssues(model,'bld_0'),[]);
  validateStairReport(model);
  assert.deepEqual(stairConnections(model).map(s=>[s.source_level_index,s.target_level_index]),[[0,1],[1,2],[2,3]]);

  function reachable(rooms,start){
    const byId=new Map(rooms.map(r=>[r.id,r])),seen=new Set(),queue=[start];
    while(queue.length){
      const id=queue.pop();
      if(seen.has(id)||!byId.has(id))continue;
      seen.add(id);
      for(const door of byId.get(id).doors)queue.push(door.acs_door_pair?.peer_room_id);
    }
    return seen;
  }
  const area=rooms=>rooms.reduce((v,r)=>v+r.rect[2]*r.rect[3],0);
  const firstCore=new Map();
  for(const level of model.levels){
    const rooms=model.floors[level.template].rooms;
    const common=rooms.filter(r=>!r.unit_id),front=rooms.filter(r=>r.unit_id==='west'),rear=rooms.filter(r=>r.unit_id==='east');
    assert.ok(rooms.every(r=>r.name?.trim()&&r.rect.every(Number.isFinite)),level.template);
    assert.equal(common.length+front.length+rear.length,rooms.length);
    assert.ok(area(front)>area(rear),'front home must be larger');
    const minX=Math.min(...rooms.map(r=>r.rect[0])),minZ=Math.min(...rooms.map(r=>r.rect[1]));
    const maxX=Math.max(...rooms.map(r=>r.rect[0]+r.rect[2]));
    const maxZ=Math.max(...rooms.map(r=>r.rect[1]+r.rect[3]));
    assert.ok(near(maxX-minX+model.wall_t,a.width_m)&&near(maxZ-minZ+model.wall_t,a.depth_m));
    for(const [i,left] of rooms.entries())for(const right of rooms.slice(i+1))
      assert.ok(!overlaps(left.rect,right.rect),level.template+' overlap '+left.id+' / '+right.id);
    assert.equal(apartmentDoorPairs(rooms).size,rooms.flatMap(r=>r.doors).length,'every physical door is paired');
    for(const room of rooms)for(const door of room.doors) {
      const neighbour=rooms.find(r=>r!==room&&contains(r,outside(room,door,.025)));
      assert.ok(neighbour&&neighbour.id===door.acs_door_pair.peer_room_id,'pair metadata must match the actual doorway');
    }
    const lobby=common.find(r=>r.role==='lobby');
    const throughCommon=reachable(common,lobby.id);
    for(const role of ['stairs','elevator']){
      const core=common.find(r=>r.role===role);
      assert.ok(core.core_id&&throughCommon.has(core.id)&&core.rect[0]+core.rect[2]<(minX+maxX)/2);
      if(!level.index)firstCore.set(role,[core.core_id,core.rect]);
      else assert.deepEqual([core.core_id,core.rect],firstCore.get(role),'vertically aligned '+role);
    }
    if(!level.index){
      const porch=common.find(r=>r.role==='porch');
      assert.ok(near(walk.rect[1]+walk.rect[3]+model.wall_t/2,minZ)&&contains(porch,[walk.rect[0]+walk.rect[2]/2,minZ+.1]));
      assert.ok(near(porch.rect[0],minX)&&near(porch.rect[1],minZ)&&throughCommon.has(porch.id),'north-west entrance');
    }
    for(const [unit,own,count] of [['west',front,3],['east',rear,2]]){
      const ownIds=new Set(own.map(r=>r.id)),sharedIds=new Set(common.map(r=>r.id));
      const entry=[];
      for(const room of own)for(const door of room.doors){
        const peer=door.acs_door_pair?.peer_room_id;
        if(!peer)continue;
        if(sharedIds.has(peer))entry.push([room,peer]);
        else assert.ok(ownIds.has(peer),'a door must not open into the other apartment');
      }
      assert.equal(entry.length,1,unit+' has exactly one independent apartment door');
      assert.ok(throughCommon.has(entry[0][1])&&!['living','bedroom'].includes(entry[0][0].role));
      const accessible=reachable(own,entry[0][0].id);
      assert.ok(own.every(r=>accessible.has(r.id)),unit+' independent access from its own entrance');
      assert.equal(own.filter(r=>r.role==='bedroom').length,count);
      assert.ok(own.some(r=>r.role==='kitchen')&&own.some(r=>r.role==='living'));
      if(level.index)assert.ok(own.some(r=>r.role==='balcony'&&r.objects?.some(o=>o.kind==='railing')));
    }
    const guest=front.find(r=>r.role==='majlis');
    assert.ok(near(guest.rect[0]+guest.rect[2],maxX)&&near(guest.rect[1],minZ)&&guest.windows.some(w=>w.edge==='N'));
    assert.ok(!rear.some(r=>r.role==='majlis')&&rear.some(r=>r.role==='office'));
    for(const [id,w,d] of [['majlis',5,4.5],['living',5,5],['kitchen',4,4],['bed1',3.5,4],['bed2',3.5,4]]){
      const rect=front.find(r=>r.id==='west_'+id).rect;
      assert.ok(near(rect[2]-model.wall_t,w)&&near(rect[3]-model.wall_t,d),'clear dimensions of '+id);
    }
  }
  const [roofed,,issue]=withDefaultRoof(model);
  assert.ok(!issue&&roofed.levels.some(l=>l.kind==='roof'));
  assert.equal(withContextDetails(roofed)[2],null,'furnished block fits the guest studio object budget');
  const arch=compileArchitecture(roofed,'bld_0',null,0);
  assert.ok(arch.walls.length&&arch.slabs.length&&arch.roofs.length&&arch.openings.length);
  for(const level of model.levels){
    const packet=projectArchitecturalLevel(arch,level.index);
    const svg=renderGuestFloorSVG(packet,roofed);
    assert.ok(!/NaN|Infinity/.test(svg)&&svg.includes(a.unit_labels.west)&&svg.includes(a.unit_labels.east));
    assert.equal(packet.spaces.length,model.floors[level.template].rooms.length);
  }
  const persistence=ACS_TRUST.persistence;
  const stored=persistence.encode({contract:'acs-local-project-payload/1',model:roofed,project_id:'default',notes:[],request_text:brief},
    {origin:'MANUAL',now:Date.now(),project_id:'default'});
  assert.equal(stored.ok,true);
  const back=persistence.decode(JSON.parse(JSON.stringify(stored.record))).project;
  assert.equal(back.request_text,brief);assert.deepEqual(back.model,JSON.parse(JSON.stringify(roofed)));
  assert.deepEqual(apartmentAsDrawn(a,model.floor_height).floors,model.floors,'rebuilding a draft must preserve this layout');
  const prior=JSON.stringify(model);
  assert.throws(()=>apartmentFromRevision('خل المدخل من الشرق',model),e=>e.code==='LOCAL_APARTMENT_UNSUPPORTED');
  assert.equal(JSON.stringify(model),prior);
}
console.log('PASS local apartment: Arabic briefs including two different flats, physical cardinal entries, open courtyard and roof, shared circulation, paired apertures, stairs, immutable default source and guarded revisions');

// Before the drawing the visitor reviews the phrases this page did not check. What he ruled out, and the drawing holds
// none of, is done: it is not among them. A refusal that says more than the thing itself stays (30 December 2026).
{
  const {unverifiedRequirements}=await import('../../public/app/ui/guest-confirm-card.mjs');
  const left=said=>unverifiedRequirements(said,apartmentFromBrief(said)).map(item=>item.text), size='عمارة 18 في 22 متر ثلاثة أدوار';
  for(const said of [size+' بدون مصعد',size+'، ما نبي مسبح ولا قبو',size+'، القبو: لا',size+'، لا نريد مصعد','بناية ثلاث طوابق كل طابق شقتين عرض المبنى 18 وعمقه 22'])
    assert.deepEqual(left(said),[],said);
  assert.deepEqual(left(size+'، بدون ملحق ومطبخ مفتوح'),['بدون ملحق ومطبخ مفتوح']);
  assert.deepEqual(left(size+'، ما نبي حديقة'),['ما نبي حديقة'],'a garden is on the land, which this drawing does not show');
}
