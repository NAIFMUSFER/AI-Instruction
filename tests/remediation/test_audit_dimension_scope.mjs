// Synthetic inputs only. Run with Node from the repo root after npm ci.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {analyzeBrief, dimensionMentions, plotConflict, roomSizes, statedRooms} from '../../public/app/core/brief-program.mjs';
import {objectsFromText, warehouseFromText} from '../../public/app/core/viewer.js';

const house = 'بيت ٢٠×٢٥ الشارع شرق، مجلس ومقلط بباب مباشر، بدون سور';
const privatePath = 'أبي الضيوف يروحون للمقلط بممر خاص، ما أبي باب مباشر ولا مرور بالصالة';
const mixed = 'المطبخ صافي ٥٫٧٥ × ٥٫٥٠، المجلس على محاور الجدران 6×5';
const factory = 'مستودع مبناه ٨٠×٦٠، ارتفاع صافٍ ١٠ م، ٣ مكاتب، أرصفة شحن واستلام منفصلة ورافعات';
const yard = 'أرضي ٨٠×٦٠ وأبي مستودع مع ساحة داخل الأرض';
const spoken = '🏡 أرضي عشرين في خمسة وعشرين متر';
const absent = 'أبي بيت بدون مجلس، ٣ غرف نوم';
for (const [text,scope,sides,unit] of [
  [house,'unknown',[20,25],null], [factory,'building',[80,60],null],
  [yard,'site',[80,60],null], [spoken,'site',[20,25],'m'],
  ['أرضي ٢٠×٢٥م','site',[20,25],'m'], ['plot 2000x2500 cm','site',[20,25],'m'],
  ['plot 20x25 m','site',[20,25],'m'], ['أرض 60×80 قدم','site',[18.29,24.38],'ft']
]) {
  const [pair] = dimensionMentions(text);
  assert.deepEqual([pair.scope,pair.sides,pair.unit], [scope,sides,unit]);
  assert.equal(Array.from(text).slice(pair.source_span.start, pair.source_span.end).join(''), pair.quote);
}
for (const text of ['دور أرضي ٢٠×٢٥', 'مطبخ 5×4', 'أرض 600 في 3 أدوار', 'أرضي 25 في 2 دور'])
  assert.deepEqual(dimensionMentions(text), [], text);
assert.deepEqual(analyzeBrief(spoken).candidates.map(c => c.expected), [20,25]);
assert.match(analyzeBrief(factory).questions.join(' '), /وحدة أبعاد المبنى/);
assert.match(plotConflict(yard,80,84,'التوليد'), /تعارض/);
assert.equal(plotConflict(yard,60,80,'التوليد'), null);
assert.deepEqual(roomSizes(mixed).map(c=>[c.basis,c.sides]), [['clear',[5.75,5.5]],['centreline',[6,5]]]);
assert.equal(roomSizes(mixed)[0].expected,31.63);
assert.deepEqual(statedRooms(absent).map(c=>c.key), ['majlis']);
assert.deepEqual(statedRooms('بدون مجلس نساء').map(c=>c.key), ['majlis_women']);
console.log('PASS scope, units, preserved evidence, clear sizes and scoped exclusions');

const draw = text => warehouseFromText(text,80,60,{form:{}}).building;
for (const [phrase,n] of [['٣ مكاتب',3],['أربعة مكاتب',4],['مكتبين',2],['3 offices',3]]) {
  const b = draw(factory.replace('٣ مكاتب',phrase)), rooms=b.floors.ops.rooms;
  const offices=rooms.filter(r=>r.role==='office');
  assert.equal(offices.length,n,phrase);
  assert.equal(new Set(offices.map(r=>r.id)).size,n);
  assert.deepEqual(rooms.find(r=>r.id==='envelope').rect.slice(2),[80,60]);
  for (const [i,r] of offices.entries()) {
    assert.ok(r.stations?.length && r.doors?.length);
    if(i) assert.ok(offices[i-1].rect[1]+offices[i-1].rect[3]<=r.rect[1]+1e-6);
  }
}
assert.ok(!objectsFromText(factory).objects.some(o=>o.kind==='desk'));
assert.throws(()=>draw(factory.replace('٣ مكاتب','٣٠ مكاتب')), /لا يتّسع/);
assert.throws(()=>draw(factory+'، ٤ مكاتب'), /العدد الإجمالي/);
assert.throws(()=>draw(yard), e=>e.question && e.missing.includes('yard'));
assert.throws(()=>draw(factory+'، الأرض ٨٠×٦٠ م'), /لا يترك/);
console.log('PASS warehouse office geometry, capacity, furniture and yard decisions');

const script = `
import json, sys
from copy import deepcopy
import acs_brief_check as B
import acs_dwelling_zoning as Z
from test_dwelling_zoning import guest_villa, door
house, private, mixed, spoken, absent, yard = json.load(sys.stdin)
assert B.brief_plot(spoken)["sides"] == [20,25]
assert B.brief_plot(yard)["sides"] == [80,60]
for text in ("أرضي ٢٠×٢٥م", "plot 20x25m", "plot 2000x2500 cm", "أرض ٢٠٠٠٠×٢٥٠٠٠ مم"):
    assert B.brief_plot(text)["sides"] == [20,25], text
    assert B.plot_conflict(text,[{"metric":"site_width_m","expected":6.1},{"metric":"site_depth_m","expected":7.62}])
assert B.brief_plot("أرضي 25 في 2 دور") is None
assert B.brief_plot("دور أرضي ٢٠×٢٥") is None
assert B.plot_conflict(yard,[{"metric":"site_width_m","expected":84}])
assert [r["basis"] for r in B.extract(mixed) if r["metric"]=="stated_room_size_m"] == ["clear","centreline"]
assert next(r["expected"] for r in B.extract(mixed) if r["metric"]=="stated_room_size_m")==31.63

model = guest_villa(majlis_to_living=True)
rooms = model['floors']['ground']['rooms']
rooms[:] = [r for r in rooms if r['role'] != 'bedroom']
by_id = {r['id']:r for r in rooms}
majlis, dining, hall = (by_id[k] for k in ('majlis','muqallat','living'))
hall.update(role='corridor',name='ممر الضيوف')
def blocked(text):
    return any(f['code']=='MAJLIS_DINING_ACCESS' for f in Z.check(model,text)[0])
assert blocked(house) and blocked(private), "one-sided opening"
dining['doors'].append(door('W',2.0))
corridor = 'ممر ضيوف خاص بين المجلس وغرفة الطعام'
assert not blocked(house) and blocked(private) and blocked(corridor)
assert blocked('مجلس ومقلط بدون باب مباشر')
assert blocked('ما أبي باب مباشر بين المجلس والمقلط')
assert not blocked(house+'، المطبخ بدون باب مباشر')
rooms.remove(dining)
assert blocked(house), "missing dining room"
rooms.append(dining)
evidence = Z._matching_door(majlis,dining)
assert evidence['point_m']==(9,2) and abs(evidence['width_m']-.9)<1e-9
for key, value in [('offset', 2.02), ('width', .87)]:
    other = dining['doors'][-1]
    was = other[key]
    other[key] = value
    assert blocked(house), key
    other[key] = was
dining['doors'].pop()
majlis['doors'].pop(0)
assert blocked(house) and blocked(private), "one-sided corridor"
hall['doors'] = [door('N',1),door('N',7.5)]
assert blocked(house) and not blocked(private) and not blocked(corridor)
assert not blocked('مجلس ومقلط بدون باب مباشر')
majlis['doors'].append(door('E',2))
dining['doors'].append(door('W',2))
assert not blocked(corridor) and blocked(private)
majlis['doors'].pop()
dining['doors'].pop()
assert not blocked("مجلس ومقلط. باب مباشر من المطبخ للحوش")
hall.update(role='living',name='الصالة')
assert blocked(private)

rows=B.extract(absent)
before=deepcopy(rows)
assert B.absent_found(model,'majlis') and not B.absent_found(model,'majlis_women')
new_text,after,changed=B.follow_chat_request(model,model,absent,rows,"أضف مجلسًا فقط ولا تغيّر غرف النوم")
assert rows==before and len(changed)==1
assert after[0]==before[0] and after[0]['family']=='bedroom' and after[0]['expected']==3
assert after[1]['id']==before[1]['id'] and after[1]['metric']=='stated_space_present'
assert not any(r['metric']==B.ABSENT_METRIC for r in B.rows_for(after,new_text))
print('PASS server evidence, door pair, private path, retained bedroom count and revision identity')
`;
const result=spawnSync('python3',['-c',script],{
  input:JSON.stringify([house,privatePath,mixed,spoken,absent,yard]),encoding:'utf8',
  cwd:new URL('../../',import.meta.url),env:{...process.env,ACS_ENV:'test',PYTHONPATH:'.:tests/remediation'}
});
assert.equal(result.status,0,result.stderr);
console.log(result.stdout.trim());
