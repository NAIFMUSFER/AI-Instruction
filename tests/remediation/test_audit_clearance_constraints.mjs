// Offline synthetic witnesses. No provider or authenticated session.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {roomSizes,statedRooms} from '../../public/app/core/brief-program.mjs';
import {warehouseFromText,objectsFromText,attachObjects} from '../../public/app/core/viewer.js';

const dimensions = [
  ['المجلس محوري ٦×٤ والمطبخ صافي ٥٫٧٥×٥٫٥٠',[['centreline',6,4],['clear',5.75,5.5]]],
  ['كل الأبعاد محورية، باستثناء المطبخ ٥×٤، المجلس ٧×٤',[['clear',5,4],['centreline',7,4]]],
  ['كل الأبعاد صافية، إلا المجلس على المحاور ٦×٥ والمطبخ ٣×٤',[['centreline',6,5],['clear',3,4]]],
  ['كل الأبعاد محورية. المطبخ ليس على المحاور ٥×٤، المجلس ٤×٦',[['clear',5,4],['centreline',4,6]]],
  ['Bedroom ٣×٤ م والمطبخ ٣٢٥×٣٥٠ سم',[['clear',3,4],['clear',3.25,3.5]]],
  ['Kitchen clear 4.4x3.2 m and bedroom centerline 5x4 m',[['clear',4.4,3.2],['centreline',5,4]]],
  ['مطبخ 3800×3200 mm',[['clear',3.8,3.2]]],['No kitchen 5x4 m',[]]
];
for(const [text,expected] of dimensions){
  const rows=roomSizes(text);
  assert.deepEqual(rows.map(r=>[r.basis,...r.sides]),expected,text);
  for(const r of rows) assert.equal(Array.from(text).slice(r.source_span.start,r.source_span.end).join(''),r.evidence);
}
assert.equal(roomSizes(dimensions[0][0])[1].expected,31.63);
assert.deepEqual(statedRooms('بدون مجلس ولا مسبح').map(r=>r.key).sort(),['majlis','pool']);
assert.deepEqual(statedRooms('Without a majlis').map(r=>r.key),['majlis']);
assert.deepEqual(statedRooms('ما أبي إلا مجلس رجال').map(r=>[r.key,r.metric]),[['majlis_men','stated_space_present']]);
console.log('PASS local basis overrides, exceptions, bilingual dimensions and metric conversions');

const prefix='مستودع مبناه ٧٢×٤٨ م، أرصفة شحن واستلام، ';
const draw=tail=>{
  const t=prefix+tail;
  const b=warehouseFromText(t,72,48,{form:{}}).building;
  attachObjects(b,objectsFromText(t).objects);
  return b;
};
const count=b=>b.floors.ops.rooms.flatMap(r=>r.objects||[]).filter(o=>o.kind==='forklift')
  .reduce((s,o)=>s+o.count,0);
const heights=[
  ['ارتفاع صافٍ ١١٫٢٥ م',11.25], ['clear height 10.25 m',10.25],
  ['ارتفاع صافي ١٠٥٠ سم',10.5],['ارتفاع صافي ٩١٠٠ مم',9.1]
];
for(const [tail,metres] of heights){
  const b=draw(tail);
  assert.equal(b.wall_h,metres);
  assert.equal(b.meta.acs_warehouse.clear_height_m,metres);
  assert.equal(b.meta.acs_warehouse.clear_height_verified,false);
  assert.ok(b.meta.acs_warehouse.not_verified.includes('clear_height'));
  assert.match(b.meta.added.join('\n'),/تعذّر التحقق من الارتفاع الصافي/);
}
assert.equal(draw('ارتفاع ٩ م').meta.acs_warehouse.clear_height_m,null);
for(const tail of ['ارتفاع صافي ١٩ م','ارتفاع صافي ٢ م','ارتفاع صافي ١٠ م، ارتفاع صافي ٨ م','ارتفاع ٨ م، ارتفاع صافي ٩ م'])
  assert.throws(()=>draw(tail),e=>e.question && e.missing.includes('clear_height'),tail);
for(const [tail,n] of [['رافعات',0],['رافعة شوكية',1],['رافعتين',2],['٣ رافعات، ممر الرافعات ٤ م',3],
  ['رافعات. عدد الرافعات ٤.',4],['4 forklifts',4],['بدون رافعات',0],['بدون رافعات إلا رافعتين',2],
  ['ممرات الرافعات',0],['خمس رافعات',5]]) assert.equal(count(draw(tail)),n,tail);
assert.ok(draw('رافعات').meta.acs_warehouse.not_verified.includes('forklift_count'));
for(const tail of ['٤ رافعات، ٣ رافعات','٢٫٥ رافعات','٢٠١ رافعات'])
  assert.throws(()=>draw(tail),e=>e.question&&e.missing.includes('forklift_count'),tail);
const model=draw('ارتفاع صافٍ ١١٫٢٥ م، ٤ رافعات، ٣ مكاتب');
for(const r of model.floors.ops.rooms){
  const fleet=(r.objects||[]).filter(o=>o.kind==='forklift');
  if(!fleet.length)continue;
  assert.notEqual(r.id,'envelope');
  assert.notEqual(r.role,'expansion');
  const [,,w,d]=r.rect;
  for(const o of fleet){
    assert.ok(o.x>=.6&&o.x+.6<=w&&o.z>=1.1&&o.z+1.55<=d);
    for(const l of r.lanes||[])
      assert.ok(o.x+.6<=l.x||o.x-.6>=l.x+l.w||o.z+1.55<=l.z||o.z-1.1>=l.z+l.d);
  }
}
assert.equal(count(model),4);
const full=structuredClone(model);
for(const r of full.floors.ops.rooms)r.lanes=[{x:0,z:0,w:r.rect[2],d:r.rect[3]}];
assert.throws(()=>attachObjects(full,[{kind:'forklift',count:3}]),e=>e.question&&e.missing.includes('forklift_parking'));
console.log('PASS unverified clearance, contradictions, fleet counts, floor placement and unavailable space');

const script=`
import json,sys
import acs_brief_check as B
import acs_dwelling_zoning as Z
from acs_plan_review import _geometry
from acs_plan_scorecard import measure_plan
from copy import deepcopy
from test_dwelling_zoning import guest_villa, door, window
dimensions,heights,warehouse=json.load(sys.stdin)
issues,stats=_geometry(warehouse)
assert not issues,issues
rooms=warehouse['floors']['ops']['rooms']
assert stats['space_instance_count']==len(rooms)-1
assert abs(stats['space_rect_area_m2']-72*48)<1e-5
score=measure_plan(warehouse)
assert abs(score['metrics']['space_rect_area_m2']-72*48)<1e-5
assert score['checks']['expansion_reserve_preservation']['status']=='PASS'
for mutation in ('zone overlap','wrong dimensions','not a shell','different model','outside shell','fake shell'):
    b=deepcopy(warehouse)
    rooms=b['floors']['ops']['rooms']
    shell=next(r for r in rooms if r['id']=='envelope')
    a,c=[r for r in rooms if r.get('role')=='office'][:2]
    if mutation=='zone overlap': c['rect']=a['rect'][:]
    if mutation=='wrong dimensions': b['meta']['acs_warehouse']['building_rect'][2]-=1
    if mutation=='not a shell': shell['role']='office'
    if mutation=='different model': b['meta']['type']='villa'
    if mutation=='outside shell': a['rect'][1]-=0.1
    if mutation=='fake shell': shell['rect'][2]-=1
    assert any(e['code']=='ROOM_OVERLAP' for e in _geometry(b)[0]),mutation
    if mutation=='different model':
        assert measure_plan(b)['metrics']['space_rect_area_m2']>72*48
    elif mutation!='zone overlap':
        assert measure_plan(b)['checks']['expansion_reserve_preservation']['status']=='FAIL',mutation
b=deepcopy(warehouse)
rooms=b['floors']['ops']['rooms']
shell=next(r for r in rooms if r['id']=='envelope')
reserve=next(r for r in rooms if r.get('role')=='expansion')
x,z,w,d=reserve['rect']
shell['lanes']=[dict(id='intruder',x=x-shell['rect'][0],z=z-shell['rect'][1],w=w,d=d,kind='forklift',dir='z')]
result=measure_plan(b)['checks']['expansion_reserve_preservation']
assert result['status']=='FAIL' and len(result['intrusions'])==1
print('PASS only the enclosing shell is excluded, overlapping zones and nested reserve intrusions remain blocked')
assert any(r.get('key')=='majlis' and r['metric']==B.ABSENT_METRIC for r in B.extract('Without a majlis'))
def fleet_block(t):
    return any(f['requirement_id']=='brief-forklift-count' for f in B.check(warehouse,[],t)[0])
for text in ('مستودع أربع رافعات، ممر الرافعات ٥ م','Warehouse with 4 forklifts','مستودع، رافعات. عدد الرافعات: ٤.'):
    assert not fleet_block(text),text
for text in ('مستودع ٣ رافعات','مستودع، بدون رافعات','Warehouse with 6 forklifts','مستودع ٤ رافعات، ٣ رافعات'):
    assert fleet_block(text),text
for text,expected in dimensions:
    rows=[r for r in B.extract(text) if r['metric']=='stated_room_size_m']
    assert [[r["basis"],*r["sides"]] for r in rows]==expected,(text,rows)
for text,expected in heights:
    rows=[r for r in B.extract(text) if r["metric"]=="stated_clear_height_m"]
    assert len(rows)==1 and rows[0]['expected']==expected,(text,rows)
    errors,notes=B.check(warehouse,rows,text,absent=False)
    assert len(errors)==1 and errors[0]["code"]=="BRIEF_NOT_COMPARED" and not notes,(text,errors,notes)
    assert errors[0]["severity"]=="error"
assert not any(r['metric']=='stated_clear_height_m' for r in B.extract("ارتفاع ٩ م"))
shell=next(r for r in warehouse['floors']['ops']['rooms'] if r['id']=='envelope')
shell['wall_h']=8
warehouse['wall_h']=22
text=heights[0][0]
assert B.check(warehouse,B.extract(text),text,absent=False)[0][0]["code"]=="REQUIREMENT_MISMATCH"
villa=guest_villa()
rooms={r['id']:r for r in villa['floors']['ground']['rooms']}
a,b=rooms['majlis'],rooms['muqallat']
phrase='direct door between the majlis and guest dining room'
def blocked():
    return any(f['code']=='MAJLIS_DINING_ACCESS' for f in Z.check(villa,phrase)[0])
assert blocked()
b['doors'].append(dict(door('W',2),id='shared'))
assert not blocked()
proof=Z._matching_door(a,b)
assert proof['door_ids'][1]=='shared' and proof['height_m']==2.1
b['doors'][-1]['height']=1.97
assert blocked()
b['doors'][-1]['height']=2.1
a['windows']=[window('E',2)]
assert blocked()
a['windows'][0]['sill']=2.2
assert not blocked()
print('PASS server extraction, unverified and insufficient height, matching door heights and interfering windows')
`;
const run=spawnSync('python3',['-c',script],{input:JSON.stringify([dimensions,heights,model]),encoding:'utf8',
  cwd:new URL('../../',import.meta.url),env:{...process.env,ACS_ENV:'test',PYTHONPATH:'.:tests/remediation'}});
assert.equal(run.status,0,run.stderr);
console.log(run.stdout.trim());
