// A room that holds the design's own furniture (owner, 2026-12-24): each piece shows its front,
// a home's rooms get the display pieces that complete them, and the sample apartments place their
// furniture against walls, clear of doors and windows. Pure Node: no browser, no network.
import assert from 'node:assert/strict';
import {stageRoom,stageBuilding,footprint,roomsOfModel,spaceKind} from '../../public/app/render/staging-plan.mjs';
import {createStaging} from '../../public/app/render/staging.mjs';
import {nearStorey,piecesByStorey,modelFor,NEAR_ITEMS} from '../../public/app/render/furniture-models.mjs';
import {apartmentFromBrief,apartmentSample} from '../../public/app/core/local-apartment.mjs';
import {villaSample} from '../../public/app/core/villa-sample.mjs';

const model=(name,role,[w,d],objects,doors=[],windows=[],type='residential')=>({meta:{name:'اختبار',type,acs_item_anchor:'centre'},floor_height:3.2,wall_h:3,wall_t:.2,
  levels:[{index:0,template:'G'}],floors:{G:{rooms:[{id:'r',name,role,rect:[0,0,w,d],doors,windows,objects}]}}});
const staged=m=>{const r=stageBuilding(m).rooms[0];return{...r,of:k=>r.items.filter(i=>i.kind===k),given:r.items.filter(i=>i.given)};};
const front=i=>[Math.sin(i.rot),Math.cos(i.rot)];                       // an item faces its own +z
const faces=(i,[x,z])=>{const[a,b]=front(i),l=Math.hypot(x-i.x,z-i.z)||1;return((x-i.x)*a+(z-i.z)*b)/l;};
const hits=(a,b,e=.01)=>a[0]<b[2]-e&&a[2]>b[0]+e&&a[1]<b[3]-e&&a[3]>b[1]+e;
const stands=i=>!i.soft&&!i.wall&&!i.ceiling&&!i.fitout&&i.w&&i.d;

// ---- 1. Fronts: a cupboard against the wall opens into the room, whatever the design says.
for(const [rot,at] of [[0,[2,3.75,1.4,.5]],[180,[2,.35,1.4,.5]],[0,[.35,2,.5,1.4]],[90,[3.65,2,1.4,.5]]]){
  const[x,z,w,d]=at,m=model('غرفة نوم','bedroom',[4,4.1],[{kind:'wardrobe',name:'خزانة',x,z,w,d,h:2.2,rot}]),[c]=staged(m).of('wardrobe');
  const drawn=footprint({x,z,w,d,rot:-rot*Math.PI/180});
  assert.ok(faces(c,[2,2.05])>.9,`a cupboard at ${at} opens into the room: ${front(c).map(v=>v.toFixed(1))}`);
  footprint(c).forEach((v,k)=>assert.ok(Math.abs(v-drawn[k])<1e-6,'it keeps the place and the outline the design gave it'));
}
// a chair that turned its back to the table sits at it; one that already does is left alone
{
  const table={kind:'dining',name:'طاولة',x:2.5,z:2,w:1.8,d:.9,h:.75},chair=(x,z,rot)=>({kind:'chair',name:'كرسي',x,z,w:.45,d:.45,h:.85,rot});
  const r=staged(model('غرفة الطعام','dining',[5,4],[table,chair(2,1.25,180),chair(3,1.25,0),chair(2,2.75,0),chair(3,2.75,180)],[{edge:'W',offset:2,width:.9}]));
  assert.equal(r.of('chair').length,4);
  for(const c of r.of('chair'))assert.ok(faces(c,[c.x,2])>.99,'a dining chair faces its table: '+[c.x,c.z]);
}
// a bed whose foot stood at the wall has its head there
{
  const r=staged(model('غرفة نوم','bedroom',[4,5],[{kind:'bed',name:'سرير',x:2,z:1.15,w:1.7,d:2,h:.5,rot:180}],[{edge:'S',offset:3,width:.9}]));
  assert.ok(faces(r.of('bed')[0],[2,5])>.99,'the bed looks into the room');
}
console.log('PASS fronts: cupboards, chairs and beds of the design show their front; place and outline kept');

// ---- 2. Companions: a home's bedroom, sitting room and dining room; nowhere else.
{
  const bed=[{kind:'bed',name:'سرير',x:2.4,z:1.1,w:1.7,d:2,h:.5,rot:0}],doors=[{edge:'S',offset:3.8,width:.9}];
  const home=staged(model('غرفة نوم','bedroom',[4.8,4.4],bed,doors)),clinic=staged(model('غرفة مرضى','bedroom',[4.8,4.4],bed,doors,[],'clinic'));
  assert.deepEqual([home.of('nightstand').length,home.of('art').length,home.of('rug').length],[2,1,1],'tables beside the bed, a picture over it, a rug under it');
  assert.equal(clinic.of('nightstand').length,0,'a clinic\'s room is left as designed');
  assert.equal(home.given.length,1,'and the design\'s own pieces are the same ones');
  const windowed=staged(model('غرفة نوم','bedroom',[4.8,4.4],bed,doors,[{edge:'N',offset:2.4,width:1.8,sill:.8,height:1.5}]));
  assert.equal(windowed.of('art').filter(a=>a.edge==='N'||a.z<.3).length,0,'no picture over a window');
}
console.log('PASS companions: added in a home only, off the windows, and marked as display');

// ---- 3. A kitchen's low pieces side by side are one worktop; its stone keeps off the window.
{
  const low=(kind,x,w)=>({kind,name:kind,x,z:.4,w,d:.6,h:.9,rot:0});
  const kitchen=(extra=[],windows=[])=>staged(model('المطبخ','kitchen',[5,4],[low('cabinet',.9,1.2),low('oven',1.8,.6),low('cabinet',2.7,1.2),{kind:'sink',name:'حوض',x:2.7,z:.4,w:.5,d:.46,h:.94},...extra],[{edge:'S',offset:2,width:.9}],windows));
  const plain=kitchen(),[run]=plain.of('kitchen_run');
  assert.equal(plain.of('kitchen_run').length,1,'one run');assert.ok(Math.abs(run.w-3)<.01&&run.given,'as long as its pieces, and still the design\'s own');
  assert.equal(plain.items.filter(i=>['cabinet','oven','sink_unit'].includes(i.kind)).length,0,'nothing is drawn twice');
  assert.ok(Math.abs(run.hob)<.31&&Math.abs(run.sink-.9)<.01,'the hob over the oven, the sink where it was given: '+[run.hob,run.sink]);
  assert.ok(run.upper.length&&run.upper.every(([a,b])=>b-a>=.55),'cupboards above');
  const window={edge:'N',offset:2.7,width:1.2,sill:1.05,height:1.2},[lit]=kitchen([],[window]).of('kitchen_run');
  const at=v=>v+lit.x;
  assert.ok(lit.upper.every(([a,b])=>at(b)<=2.1+.01||at(a)>=3.3-.01),'no cupboard before the window');
  assert.ok(lit.splash.every(([a,b,h])=>at(b)<=2.1+.01||at(a)>=3.3-.01||.92+h<=1.05),'nor stone above its sill');
  const split=kitchen([{kind:'fridge',name:'ثلاجة',x:3.7,z:.4,w:.7,d:.65,h:1.8},low('cabinet',4.5,.8)]);
  assert.equal(split.of('fridge').length,1,'a tall piece stays itself and ends the run');
}
console.log('PASS kitchen: one worktop with its hob, sink, cupboards and stone, clear of the window');

// ---- 4. The sample apartments and other sizes: every piece in its room, clear of doors, of
// windows (the tall ones) and of each other; seats and beds face the room.
const BRIEFS=['عمارة سكنية ثلاثة أدوار في كل دور شقتان، أبعاد المبنى 20 × 25 م، كل شقة 3 غرف نوم وصالة ومجلس ومطبخ','عمارة سكنية دورين في كل دور شقتان، أبعاد المبنى 25 × 30 م، كل شقة 3 غرف نوم وصالة ومجلس ومطبخ',
  'عمارة سكنية ثلاثة أدوار في كل دور شقتان، أبعاد المبنى 18 × 24 م، كل شقة غرفتين نوم وصالة ومجلس ومطبخ'];
const sets=[['sample',apartmentSample()]];
for(const brief of BRIEFS){let m=null;try{m=apartmentFromBrief(brief);}catch(error){console.log('  (not drawn: '+String(error.message).slice(0,60)+')');}if(m)sets.push([brief.slice(0,48),m]);}
assert.ok(sets.length>=3,'other sizes are checked too');
let checked=0;
for(const[label,m]of sets)for(const room of roomsOfModel(m)){
  const source=m.floors[m.levels.find(l=>l.index===room.level)?.template]?.rooms.find(r=>r.id===room.roomId);
  if(!source?.objects?.length||!/(living|majlis|dining|kitchen|master|bed)/.test(source.id))continue;
  const at=label+' '+source.id,[,,w,d]=source.rect,boxes=source.objects.map(o=>({o,b:footprint({...o,rot:-(o.rot||0)*Math.PI/180})}));
  checked++;
  for(const{o,b}of boxes)assert.ok(b[0]>=.1&&b[1]>=.1&&b[2]<=w-.1&&b[3]<=d-.1,`${at}: «${o.name}» stands inside its room ${b.map(v=>v.toFixed(2))} of ${w}×${d}`);
  for(let i=0;i<boxes.length;i++)for(let k=i+1;k<boxes.length;k++)
    if(boxes[i].o.kind!=='sink'&&boxes[k].o.kind!=='sink')assert.ok(!hits(boxes[i].b,boxes[k].b),`${at}: «${boxes[i].o.name}» and «${boxes[k].o.name}» do not overlap`);
  for(const door of source.doors||[]){
    const ns='NS'.includes(door.edge),h=door.width/2,deep=.6,u=door.offset,box=ns?[u-h,door.edge==='N'?0:d-deep,u+h,door.edge==='N'?deep:d]:[door.edge==='W'?0:w-deep,u-h,door.edge==='W'?deep:w,u+h];
    for(const{o,b}of boxes)assert.ok(!hits(b,box),`${at}: «${o.name}» leaves the door on ${door.edge} free`);
  }
  for(const win of source.windows||[])for(const{o,b}of boxes)if((o.h||1)>1.5){
    const ns='NS'.includes(win.edge),near=win.edge==='N'?b[1]<.5:win.edge==='S'?b[3]>d-.5:win.edge==='W'?b[0]<.5:b[2]>w-.5,[lo,hi]=ns?[b[0],b[2]]:[b[1],b[3]];
    if(o.kind!=='fridge')assert.ok(!near||hi<=win.offset-win.width/2+.01||lo>=win.offset+win.width/2-.01,`${at}: «${o.name}» does not stand before a window`);
  }
  const r=stageRoom(room,{buildingType:m.meta.type}),middle=[w/2,d/2];
  // the nearest point of the table: a chair may stand at its long side or at its end
  const board=r.items.find(i=>i.kind==='dining_table'),near=board&&footprint(board),within=(v,a,b)=>Math.min(b,Math.max(a,v));
  for(const i of r.items.filter(i=>i.given&&i.kind==='chair'))assert.ok(faces(i,[within(i.x,near[0],near[2]),within(i.z,near[1],near[3])])>.9,at+': a chair faces the table');
  for(const i of r.items.filter(i=>i.given&&i.kind==='bed'))assert.ok(faces(i,middle)>-.35&&i.edge,at+': a bed has its head at a wall');
  for(const i of r.items.filter(i=>i.given&&i.kind==='sofa'&&/majlis/.test(source.id)))assert.ok(faces(i,middle)>.5,at+': the guests face each other');
  // nothing added stands on a piece of the design, or in a doorway
  for(const extra of r.items.filter(i=>!i.given&&stands(i)))for(const own of r.items.filter(i=>i.given&&stands(i)))assert.ok(!hits(footprint(extra),footprint(own),.03),`${at}: the display ${extra.kind} keeps off the design's ${own.kind}`);
  if(/kitchen/.test(source.id))assert.ok(r.items.some(i=>i.kind==='kitchen_run')&&r.items.some(i=>i.kind==='fridge'),at+': a kitchen has its worktop and fridge');
  if(/majlis/.test(source.id))assert.ok(r.items.filter(i=>i.given&&i.kind==='sofa').length>=1,at+': the majlis has seats');
}
assert.ok(checked>=12,'rooms checked: '+checked);
console.log(`PASS apartments: ${checked} furnished rooms of ${sets.length} buildings, each piece in place and facing the room`);

// ---- 5. Detail on a phone: the storey shown first in full, the others lightly; real pieces fit
// each storey's own budget, and the design's own seats and tables may be drawn as such.
{
  const plan=stageBuilding(apartmentSample()),tri={armchair:4000,coffee_long:4000,dining_chair:4000,side_table:2500,pendant:3000};
  assert.equal(nearStorey(plan,.5),0);assert.equal(nearStorey(plan,1),null,'a full device draws every storey alike');
  const by=piecesByStorey(plan,tri,.5);
  assert.equal(by.near,0);assert.ok(by.on(0).has('dining_chair'),'the first storey\'s chairs: '+[...by.on(0)]);assert.ok(by.on(0).size>=by.on(1).size);
  assert.deepEqual([...by.all].sort(),[...new Set([...by.on(0),...by.on(1)])].sort(),'what is fetched is what is drawn');
  const crowd={rooms:[0,1].map(level=>({room:{level},items:Array.from({length:NEAR_ITEMS+1},()=>({kind:'chair',w:.5,d:.5}))}))};
  assert.equal(nearStorey(crowd,.5),null,'a crowded storey is drawn lightly like the others');
  assert.equal(nearStorey({rooms:crowd.rooms.slice(0,1)},.5),null,'and so is a building of one storey');
  for(const kind of['armchair','coffee'])assert.ok(modelFor({kind,w:1,d:.6,given:true}),kind);
  for(const kind of['bed','sofa','wardrobe','nightstand'])assert.equal(modelFor({kind,w:1,d:.6,given:true}),null,'the design\'s own '+kind+' of this size keeps its drawn shape');
}
console.log('PASS detail: the storey shown first is drawn in full on a phone, within its own budget');

// ---- 6. Plants have leaves, and none reaches through the wall behind its pot.
for(let seed=1;seed<=24;seed++){
  const w=.5,h=1.5,set=createStaging({rooms:[{room:{id:'r'+seed,level:0,x:0,y:0,z:0,w:4,d:4,h:3},items:[{kind:'plant',x:2,z:2,w,d:w,h,rot:0}]}]},{seed});
  const leaf=set.group.children[0].children.find(m=>m.userData.surface==='leaf');
  assert.ok(leaf,'a plant has leaves');const b=leaf.geometry.boundingBox;
  for(const[lo,hi]of[[b.min.x,b.max.x],[b.min.z,b.max.z]])assert.ok(2-lo<=w*.8&&hi-2<=w*.8,`seed ${seed}: its leaves stay by the pot: ${(2-lo).toFixed(2)} ${(hi-2).toFixed(2)}`);
  assert.ok(b.max.y<=h*1.12&&b.max.y>=h*.6,`seed ${seed}: as tall as asked (${b.max.y.toFixed(2)} of ${h})`);
  assert.ok(set.stats.triangles<1600,'and light: '+set.stats.triangles);
  set.dispose();
}
console.log('PASS plants: real leaves, inside their place, as tall as asked');

// ---- 7. «مغاسل» is an open bay before the door of the WC (seen on a phone, 24 December: a WC in
// full view of the hall). It gets basins and a mirror; the WC stays behind its own door.
{
  const kind=(role,name)=>spaceKind({role,name,w:3,d:3},'villa');
  for(const[role,name]of[['bathroom','مغاسل'],['bathroom','مغاسل الضيوف'],['bathroom','مغسلة'],['basin_room','مغاسل المجلس'],['wash','مغاسل'],
    ['','مغاسل المجلس'],['corridor','ركن مغسلة'],['lobby','مغاسل الرجال'],['bathroom','Guest basin']])assert.equal(kind(role,name),'washroom',`${role} «${name}»`);
  // a name that also says a bathroom, a WC or the way through keeps what it says
  for(const[role,name,want]of[['bathroom','حمام (مغاسل ومرحاض)','bathroom'],['bathroom','مغاسل ودورة مياه الضيوف','wc_room'],['bathroom','حمام رئيسي','bathroom'],
    ['bathroom','الحمام الرئيسي (مغسلتان ودش)','bathroom'],['corridor','ممر المغاسل','corridor'],['lobby','مدخل المجلس والمغاسل','lobby'],['bathroom','مغسلة الملابس','laundry']])assert.equal(kind(role,name),want,`${role} «${name}»`);
  // a loose role gives way to a name that says which room it is
  for(const[role,name,want]of[['storage','غرفة ملابس رئيسية','dressing'],['storage','مخزن ملابس','storage'],['storage','غرفة غسيل','laundry'],['storage','خزانة المدخل','storage'],
    ['storage','خزان المياه والمضخات',null],['staff','دورة مياه 2','wc_room'],['staff','المصلى','prayer'],['living','غرفة الطعام','dining'],['living','مجلس','majlis'],
    ['living','مجلس العائلة','living'],['bedroom','غرفة الخادمة','single_bedroom'],['bedroom','غرفة نوم 2','bedroom'],['garage','منحدر السيارات',null],['garage','مواقف السيارات','parking']])
    assert.equal(kind(role,name),want,`${role} «${name}»`);
  const m=villaSample(),seen={washroom:0,wc_room:0};
  for(const room of roomsOfModel(m)){
    const r=stageRoom(room,{buildingType:m.meta.type}),has=k=>r.items.filter(i=>i.kind===k).length;
    if(!(r.kind in seen))continue;seen[r.kind]++;
    assert.equal(has('wc'),r.kind==='wc_room'?1:0,room.roomId+': '+r.items.map(i=>i.kind));
    assert.equal(has('vanity'),1,room.roomId+' has its basin');
  }
  assert.deepEqual(seen,{washroom:3,wc_room:4},'the sample villa\'s bays and its WCs');
  // from a small bay to a mosque's row, with a door to the WC and an opening to the hall
  for(const w of[1.4,1.8,2.4,3.5])for(const d of[1.35,1.8,2.6,4]){
    const doors=[{edge:'W',offset:d/2,width:1,type:'opening'},{edge:'E',offset:d-.6,width:.8}],room={id:'b',role:'basin_room',name:'مغاسل',w,d,h:3,doors,windows:[]};
    for(const type of['villa','mosque']){const items=stageRoom(room,{buildingType:type}).items;
      assert.equal(items.filter(i=>i.kind==='wc').length,0,`${type} ${w}×${d}`);
      // from the size the designer is told to draw (about 1.4 x 1.8 m) there is a place for the basin
      if(type==='villa'&&d>=1.8)assert.equal(items.filter(i=>i.kind==='vanity').length,1,`${type} ${w}×${d}: a basin`);}
  }
}
console.log('PASS washrooms: basins and a mirror in the open bay, the WC behind its door');
