// The furnished show of the visitor's 3D view: what the planner places in a room and what the
// builder draws for it. Pure Node: no browser, no network, a model written here.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import * as THREE from 'three';
import {Plan,footprint,givenNames,STAGING_PLAN_VERSION,stageBuilding,stageRoom,spaceKind,isIndustrial,givenKind,roomsOfModel} from '../../public/app/render/staging-plan.mjs';
import {STAGING_VERSION,createStaging} from '../../public/app/render/staging.mjs';

const door=(edge,offset,width=.9)=>({edge,offset,width});
const win=(edge,offset,width=1.6)=>({edge,offset,width,sill:.9,height:1.4});
const room=(id,name,role,rect,doors=[],windows=[],extra={})=>({id,name,role,rect,doors,windows,...extra});
const HOME={meta:{name:'بيت الاختبار',type:'residential'},floor_height:3.2,wall_h:3,wall_t:.2,
  levels:[{index:0,template:'G'},{index:1,template:'U'},{index:2,template:'R',kind:'roof'}],
  floors:{
    G:{rooms:[
      // `points` is the room's list of point elements (sockets, switches, lights), not an outline
      room('living','الصالة','living',[0,0,5.4,4.6],[door('S',1.2)],[win('N',2.7,2)],{points:[{type:'outlet',x:.3,z:1},{type:'outlet',x:5.1,z:2},
        {type:'switch',x:1.6,z:4.4},{type:'network',x:.3,z:2.4},{id:'ceiling_light',type:'light',x:2.7,z:2.3},{type:'spot',x:1,z:1.1}]}),
      room('majlis','المجلس','majlis',[5.4,0,5.2,4.6],[door('S',1)],[win('N',2.6,2)]),
      room('kitchen','المطبخ','kitchen',[10.6,0,3.8,4.6],[door('S',.9)],[win('N',1.9,1.4)]),
      room('hall','الممر','corridor',[0,4.6,14.4,1.6],[door('N',1.2),door('N',6.4),door('N',11.5),door('S',2),door('S',7),door('S',11.6)]),
      room('dining','غرفة الطعام','dining',[0,6.2,4.6,4.2],[door('N',2)],[win('S',2.3,1.8)]),
      room('bath','دورة مياه','bathroom',[4.6,6.2,2.4,2.8],[door('N',1.6,.8)]),
      room('store','مخزن','storage',[7,6.2,2.2,2.8],[door('N',1.1,.8)]),
      room('given','غرفة جلوس','living',[9.2,6.2,5.2,4.2],[door('N',2.4)],[win('S',2.6,1.8)],
        {objects:[{kind:'sofa',name:'كنبة',x:2.6,z:3.5,w:2.2,d:.9,h:.8,rot:180},{kind:'box',name:'مظلة',x:1,z:1,w:1,d:1,h:.1}]}),
      room('odd','فراغ مائل','living',[0,10.4,5,4],[door('N',1)],[],{polygon:[[0,10.4],[5,10.4],[5,13],[3,14.4],[0,14.4]]}),
    ]},
    U:{rooms:[
      room('master','غرفة نوم ماستر','bedroom',[0,0,5.2,4.8],[door('S',1.2)],[win('N',2.6,1.8)]),
      room('bed2','غرفة نوم 2','bedroom',[5.2,0,4,4.2],[door('S',1)],[win('N',2,1.5)]),
      room('maid','غرفة العاملة','bedroom',[9.2,0,2.6,3],[door('S',.8,.8)],[win('N',1.3,1)]),
      room('balcony','شرفة','balcony',[0,-1.6,5.2,1.6],[door('S',2.6,1.6)],[],{walls:['N','E','W']}),
    ]},
    R:{rooms:[room('roof','السطح','roof',[0,0,14.4,10.4])]},
  },
  site:{features:[{kind:'pool',rect:[16,2,4,8]},{kind:'deck',rect:[20.2,2,3,8]}]}};
const WAREHOUSE={meta:{name:'مستودع تبريد',type:'cold_storage'},floor_height:9,wall_h:8,wall_t:.3,levels:[{index:0,template:'G'}],
  floors:{G:{rooms:[
    room('cold','غرفة تبريد','cold_storage',[0,0,30,20],[door('S',15,3)]),
    room('dock','منطقة الاستلام','receiving',[0,20,30,8],[door('N',15,3)]),
    room('plant','غرفة المعدات','equipment',[30,0,6,6],[door('W',3)]),
    room('office','مكتب المشرف','office',[30,6,5,4],[door('W',2)],[win('E',2,1.4)]),
    room('wc','دورة مياه','bathroom',[30,10,2.4,2.6],[door('W',1.3,.8)]),
  ]}}};

// ------------------------------------------------------------------ the plan ----
assert.equal(STAGING_PLAN_VERSION,'acs-staging-plan/1');
const plan=stageBuilding(HOME),byId=Object.fromEntries(plan.rooms.map(r=>[r.room.roomId,r]));
assert.equal(JSON.stringify(stageBuilding(HOME)),JSON.stringify(plan),'the same model is always dressed the same way');
const kindsOf=id=>new Set((byId[id]?.items||[]).map(i=>i.kind));
for(const[id,wanted]of Object.entries({living:['sofa','coffee','tvunit','rug'],majlis:['majlis','rug'],kitchen:['kitchen_run'],dining:['dining_table','chair','pendant'],
  bath:['wc','vanity'],master:['bed','nightstand','wardrobe'],bed2:['bed','wardrobe'],maid:['bed']})){
  for(const kind of wanted)assert.ok(kindsOf(id).has(kind),`${id} is dressed with a ${kind} (has: ${[...kindsOf(id)].join(' ')})`);
}
assert.ok(byId.master.items.find(i=>i.kind==='bed').master,'a master bedroom is told from its name');
assert.ok(byId.maid.items.find(i=>i.kind==='bed').w<=1.1,'a small bedroom takes a single bed');
assert.equal(kindsOf('kitchen').has('curtain'),false,'no curtains in a kitchen');
assert.equal(byId.odd,undefined,'a room that is not a rectangle keeps the model\'s drawing');
assert.equal(byId.roof,undefined,'the roof is not a room');
// the design's own light points: each is drawn as a fitting in its own place, and told to the
// viewer so the plain marker steps aside; the added downlights keep clear of them
assert.deepEqual(byId.living.lights,[{index:4,type:'light'},{index:5,type:'spot'}],'the design\'s light points are reported by their place in the list');
const lamp=byId.living.items.find(i=>i.kind==='ceiling_lamp'||i.kind==='chandelier'),spot=byId.living.items.find(i=>i.kind==='downlight'&&i.point===5);
assert.ok(lamp&&lamp.point===4&&lamp.given&&Math.abs(lamp.x-2.7)<1e-9&&Math.abs(lamp.z-2.3)<1e-9,'a light point is a ceiling lamp where the design put it');
assert.ok(spot&&spot.given&&Math.abs(spot.x-1)<1e-9&&Math.abs(spot.z-1.1)<1e-9,'a spot point is a downlight where the design put it');
for(const i of byId.living.items)if(i.kind==='downlight'&&!i.given)for(const g of[lamp,spot])
  assert.ok(Math.hypot(i.x-g.x,i.z-g.z)>=.45,'an added downlight keeps clear of the design\'s own fitting');
assert.equal(byId.majlis.lights,undefined,'a room without light points reports none');
assert.equal(byId.balcony.lights,undefined,'an open-air space draws no fitting');
assert.equal((byId.balcony.items||[]).some(i=>i.ceiling||i.kind==='floor'),false,'an open-air space has no ceiling, lights or laid floor');

// what the design already holds stays the design's
assert.equal(givenKind({kind:'sofa'}),'sofa');assert.equal(givenKind({kind:'box'}),null,'a canopy slat is not furniture');
// pieces with no shape of their own in the model (a plain box there) are drawn when their size is
// given; one on a wall stays as the model draws it (owner 2026-12-24)
assert.equal(givenKind({kind:'washing_machine',w:.65,d:.65,h:.9}),'washing_machine');assert.equal(givenKind({kind:'coffee_table'}),null,'a box of no stated size is not guessed at');
// any other word is read as the plan's own list reads it, at the size the design gives
assert.equal(givenKind({kind:'meeting_table',w:3,d:1.2,h:.75}),'table');assert.equal(givenKind({kind:'prayer_mat',w:.7,d:1.2,h:.02}),'rug');
assert.equal(givenKind({kind:'سرير',w:1.6,d:2,h:.5}),'bed');assert.equal(givenKind({kind:'dresser',w:1,d:.5}),null,'not at a guessed size');
for(const kind of['parking','ramp','production_line','stair_flight'])assert.equal(givenKind({kind,w:3,d:5,h:.05}),null,kind+' is no furniture');
assert.equal(givenKind({kind:'cabinet',w:1,d:.35,h:.7,y:1.4}),null,'a wall cupboard stays where it hangs');
{
  const dress=(role,w,d,objects,extra={})=>stageRoom({role,w,d,h:3,doors:[{edge:'S',offset:w/2,width:.9}],windows:[],objects,...extra},{buildingType:'villa'}).items.filter(i=>i.given&&!i.ceiling);
  // the name the model's own drawing gives each piece, and its place: the drawing it stands in for
  const names=givenNames(-1,'laundry',[{kind:'washing_machine',x:.5,z:.5,w:.6,d:.6,h:.9},{kind:'box',x:2,z:1},{kind:'chair',name:'كرسي',x:1,z:2,w:.5,d:.5,h:.9,count:2,pitch:.8},{kind:'sink',x:2.5,z:.5,w:.8,d:.6,h:.9}],3,3);
  assert.deepEqual([...names.keys()],['OBJ|F-1|laundry|washer0','OBJ|F-1|laundry|كرسي2000','OBJ|F-1|laundry|كرسي2001','OBJ|F-1|laundry|sink3000']);
  assert.deepEqual(names.get('OBJ|F-1|laundry|كرسي2001').map(v=>+v.toFixed(2)),[1.55,1.75,2.05,2.25]);
  const bath=dress('bathroom',2.7,2.1,[{kind:'shower',x:.6,z:.6,w:1.1,d:.9,h:2.1},{kind:'sink',x:2.2,z:.4,w:.8,d:.5,h:.85},{kind:'toilet',x:.5,z:1.6,w:.7,d:.42,h:.8}]);
  const shower=bath.find(i=>i.kind==='shower'),basin=bath.find(i=>i.kind==='vanity'),wc=bath.find(i=>i.kind==='wc');
  assert.ok(shower&&shower.w===1.1&&shower.d===.9&&shower.walls.join('')==='NW'&&shower.entry==='W','a shower keeps its size, stands in its corner and opens to the wider floor');
  assert.ok(basin&&basin.edge==='N'&&!basin.bare,'a bathroom\'s sink is a washbasin with its mirror on the wall');
  assert.ok(wc&&wc.edge==='W'&&wc.w===.42&&wc.d===.7,'a WC\'s cistern stands to its wall');
  assert.deepEqual(footprint(wc).map(v=>+v.toFixed(2)),[.15,1.39,.85,1.81],'and its place on the floor does not change');
  assert.ok(dress('bathroom',2.7,2.1,[{kind:'sink',x:2.2,z:.4,w:.8,d:.5,h:.85}],{windows:[{edge:'N',offset:2.2,width:.8,sill:1.2,height:.6}]})[0].bare,'no mirror before a window');
  assert.ok(dress('kitchen',4,3,[{kind:'sink',x:1,z:.4,w:.8,d:.6,h:.9}]).some(i=>i.kind==='sink_unit'),'a kitchen keeps its sink');
}
// A design that states one piece is not a bare room (2026-12-26): the piece gets what it needs to be
// used, and stays the design's; what the design states of that sort itself is not added to.
{
  const dress=(role,w,d,objects,type='office',extra={})=>stageRoom({id:role,role,w,d,h:3,doors:[door('S',1)],windows:[],objects,...extra},{buildingType:type}).items.filter(i=>!i.ceiling&&!i.fitout);
  const piece=(kind,x,z,w,d,h,extra={})=>({kind,x,z,w,d,h,...extra}),of=(items,...kinds)=>items.filter(i=>kinds.includes(i.kind)&&!i.given);
  const apart=(a,b)=>{const m=footprint(a),n=footprint(b);return Math.min(m[2],n[2])-Math.max(m[0],n[0])<.01||Math.min(m[3],n[3])-Math.max(m[1],n[1])<.01;};
  const seated=(items,label)=>{const own=items.filter(i=>i.given),seats=of(items,'chair','office_chair');
    for(const c of seats){assert.ok([...own,...seats].every(o=>o===c||apart(o,c)),label+': no seat stands in another piece');
      const x=c.x+Math.sin(c.rot)*.6,z=c.z+Math.cos(c.rot)*.6;assert.ok(own.some(t=>{const b=footprint(t);return x>b[0]&&x<b[2]&&z>b[1]&&z<b[3];}),label+': a seat looks at its table');
      assert.ok(apart(c,{x:1,z:d0-.5,w:.9,d:1}),label+': the door is clear');}
    return seats;};
  let d0=5;
  const table=piece('meeting_table',3.5,2.4,3.6,1.2,.75),meeting=dress('meeting',7,5,[table]);
  assert.equal(seated(meeting,'meeting').length,12,'five on each side of the table and one at each end');
  assert.equal(of(meeting,'tv').length,1,'its screen is on the wall');assert.equal(of(meeting,'meeting_table').length,0,'and no second table');
  for(const turned of[90,180])assert.ok(seated(dress('meeting',7,5,[{...table,rot:turned}]),'meeting, turned '+turned).length>=8);
  assert.equal(of(dress('meeting',7,5,[table,piece('كرسي',1,1,.5,.5,.9)]),'chair','office_chair').length,0,'a design that places its chairs has placed them all');
  assert.equal(of(dress('meeting',7,5,[table,piece('شاشة عرض',.2,2.5,.1,1.6,1)]),'tv').length,0,'nor a second screen');
  const desks=dress('classroom',8,5,[piece('student_desk',2.2,1.6,1.2,.6,.75,{count:4,pitch:1.5})],'school'),chairs=seated(desks,'classroom');
  assert.ok(chairs.length===4&&chairs.every(c=>Math.abs(c.z-chairs[0].z)<1e-9),'a chair at every desk, all on one side');
  assert.equal(of(desks,'whiteboard').length,1,'and the board they look at');assert.equal(of(desks,'school_desk','desk').length,0,'no desk beside the ones stated');
  assert.equal(seated(dress('office',5,5,[piece('desk',2,2,1.6,.8,.75)]),'office').length,1,'a desk has its chair');
  assert.equal(of(dress('majlis',6,5,[piece('sofa',3,.6,2.4,.9,.8),piece('table',3,1.7,1,.6,.7)],'villa'),'chair').length,0,'a table before a sofa has its seat');
  // A design gives a seat along a side wall as narrow and deep, with no word of its turn (2 Jan 2027: half
  // the sofas of the saved designs). It keeps its place on the floor and is drawn along its long side.
  const own=(items,kind)=>items.find(i=>i.given&&i.kind===kind),front=i=>[Math.sin(i.rot),Math.cos(i.rot)].map(v=>Math.round(v)),place=i=>footprint(i).map(v=>+v.toFixed(2));
  const along=(role,given,kind,type='villa',more=[])=>{const i=own(dress(role,6,5,[given,...more],type),kind);
    assert.deepEqual(place(i),[given.x-given.w/2,given.z-given.d/2,given.x+given.w/2,given.z+given.d/2].map(v=>+v.toFixed(2)),kind+': its place on the floor does not change');
    return i;};
  for(const [x,looks,edge] of [[.6,[1,0],'W'],[5.4,[-1,0],'E']]){
    const sofa=along('lobby',piece('sofa',x,2.6,.8,2.2,.8),'sofa','office');
    assert.ok(sofa.w===2.2&&sofa.d===.8&&sofa.edge===edge,'a sofa along a side wall is as wide as its long side, its back to that wall');
    assert.deepEqual(front(sofa),looks,'and looks into the room');
    const bed=along('bedroom',piece('bed_single',x<3?1.15:4.85,.65,2,1.1,.5),'bed');
    assert.ok(bed.w===1.1&&bed.d===2&&bed.edge===edge,'a single bed lying along a wall has its head to the side wall');
  }
  const facing=along('living',piece('sofa',2,2.5,.9,2.2,.8),'sofa','villa',[piece('coffee_table',.8,2.5,.6,1.1,.4)]);
  assert.deepEqual(front(facing),[-1,0],'a sofa with its table on one side looks at it, whichever wall is nearer');
  const across=along('living',piece('sofa',3,.6,2.2,.9,.8),'sofa');
  assert.ok(across.w===2.2&&across.rot===0,'a sofa given along its long side stays as it is');
  const square=along('bedroom',piece('bed',1.15,2.5,2.1,1.8,.5),'bed');
  assert.equal(square.w,2.1,'a double bed a little wider than it is long is no bed on its side');
  const desk=along('office',piece('desk',1,2.5,.7,1.6,.75),'desk','office'),seat=of(dress('office',6,5,[piece('desk',1,2.5,.7,1.6,.75)]),'office_chair')[0];
  assert.ok(desk.w===1.6&&desk.d===.7&&Math.abs(seat.z-2.5)<.01&&seat.x>1.4,'a desk along a side wall has its panels at its ends and its chair before it');
  const pupils=dress('classroom',8,6,[piece('student_desk',2,1.5,.6,1.2,.75),piece('student_desk',6,1.5,.6,1.2,.75)],'school');
  assert.equal(new Set(of(pupils,'chair').map(c=>front(c).join())).size,1,'desks of one class look one way');
  const bath=dress('bathroom',3,3,[piece('مرحاض',2.5,.5,.4,.7,.8)],'villa'),wc=bath.filter(i=>i.kind==='wc');
  assert.ok(wc.length===1&&wc[0].given&&of(bath,'vanity').length===1&&of(bath,'shower').length===1,'a WC stated alone has its basin and its shower');
  assert.equal(of(dress('bathroom',3,3,[piece('مرحاض',2.5,.5,.4,.7,.8),piece('مغسلة',.4,1.5,.5,.6,.9)],'villa'),'vanity','shower').length,0,'a basin of its own: nothing is added');
  assert.ok(of(dress('bathroom',4,3,[piece('مرحاض',3.5,.5,.4,.7,.8),piece('بانيو',.6,1.2,.8,1.7,.6)],'villa'),'shower','bathtub').length===0,'nor a second bath');
  const store=n=>of(dress('storage',6,5,Array.from({length:n},(_,k)=>piece('رفوف',2+k,.4,.9,.4,2)),'villa'),'shelving').length;
  assert.ok(store(1)>=3&&store(3)===0,'a store that states one shelf is shown with its rows, one laid out is not');
  const shop=dress('shop',7,5,[piece('gondola',3.5,2.5,2,.8,1.6),piece('checkout_counter',5.5,3.5,1.4,.6,1)],'shop');
  assert.ok(shop.some(i=>i.kind==='shelving'&&i.given)&&of(shop,'shelving').length>=4&&of(shop,'counter').length===0,'a shop keeps its one counter');
  const gym=dress('gym',6,4,[piece('yoga mat',3,2,.7,1.8,.02),piece('treadmill',1,1.2,.8,1.8,1.3)],'villa');
  assert.ok(of(gym,'treadmill').length>=2&&of(gym,'rug').length===0,'a mat is no layout: the gym has its machines, and the one mat');
  assert.ok(of(gym,'treadmill','dumbbell_rack').every(i=>apart(i,{x:1,z:1.2,w:.8,d:1.8})),'none of them over the machine the design draws');
  assert.equal(givenKind(piece('دش',1,1,.9,.9,.1)),'shower','a shower in any word');
  assert.equal(dress('bedroom',4,4,[piece('سرير',2,1.2,1.6,2,.5),piece('كومدينة',3.1,.4,.5,.4,.55)],'villa').filter(i=>i.kind==='nightstand'&&i.given).length,1,'a small table beside a bed is a bedside one');
}
// A through-room keeps its screen where a way past it stands open (a sitting room with four doors).
{
  const crossed={N:[],S:[[.55,1.45],[2.55,3.45]],W:[[3.55,4.45]],E:[[4.1,4.9]]};
  const items=stageRoom({id:'hall',role:'living',w:4,d:6,h:3,doors:[door('E',1)],windows:[win('N',2,2)],objects:[],crossed},{buildingType:'villa'}).items;
  for(const kind of['sofa','tvunit','tv'])assert.ok(items.some(i=>i.kind===kind),'a sitting room people walk through keeps its '+kind);
}
assert.ok(byId.given.given,'the furnished room is known as furnished');
assert.equal(byId.given.items.filter(i=>i.kind==='sofa').length,1,'a furnished room keeps its own sofa and gets no second one');
assert.ok(byId.given.items.find(i=>i.kind==='sofa').given);
const older=stageRoom({...roomsOfModel(HOME).find(r=>r.roomId==='living'),furnished:true},{buildingType:'residential'});
assert.ok(older.items.length&&older.items.every(i=>i.soft&&(i.ceiling||i.wall||i.finish)),'a room furnished the older way gets finishes, lights and curtains only');
// a draft's room whose own pieces a written edit took out stays empty, on that storey alone (owner 2026-12-24)
{
  const only=id=>stageRoom(roomsOfModel({...HOME,meta:{...HOME.meta,acs_emptied_rooms:['0|living']}}).find(r=>r.roomId===id),{buildingType:'residential'}).items;
  assert.ok(only('living').length&&only('living').every(i=>i.soft&&(i.ceiling||i.wall||i.finish)),'finishes, lights and curtains, no display furniture');
  assert.ok(only('given').some(i=>i.kind==='sofa'),'the other rooms are as they were');
  assert.equal(roomsOfModel({...HOME,meta:{...HOME.meta,acs_emptied_rooms:['1|living']}}).find(r=>r.roomId==='living').furnished,roomsOfModel(HOME).find(r=>r.roomId==='living').furnished);
}

// geometry of the plan: inside the room, clear of the doors, no two solid pieces in one place
const quarter=i=>Math.abs(Math.sin(i.rot||0))>.7,square=i=>Math.abs(Math.sin(2*(i.rot||0)))<1e-6;
const foot=i=>{const hx=(quarter(i)?i.d:i.w)/2,hz=(quarter(i)?i.w:i.d)/2;return[i.x-hx,i.z-hz,i.x+hx,i.z+hz];};
const cross=(a,b,gap=.01)=>a[0]<b[2]-gap&&b[0]<a[2]-gap&&a[1]<b[3]-gap&&b[1]<a[3]-gap;
// Small homes: test the body of each chair, front access and the first full
// step through the door. Rugs, lights and curtains remain non-blocking.
{
  const solids=items=>items.filter(i=>!i.soft&&!i.wall&&!i.ceiling&&i.w&&i.d);
  const testRoom=(role,w,d,doors,name='')=>{
    const r={role,w,d,doors,name},p=new Plan(r),{items}=stageRoom(r,{buildingType:'villa'});
    const seen=[];
    for(const item of solids(items)){
      const b=footprint(item);
      assert.ok(p.inside(b)&&!p.keep.some(k=>cross(k,b,.0001)),role+': '+item.kind+' stays clear of the entry');
      assert.ok(!seen.some(other=>cross(other,b,.0001)),role+': '+item.kind+' has its own footprint');
      seen.push(b);
    }
    return items;
  };
  for(const role of ['bathroom','powder_room'])for(const [w,d]of [[1.45,1.7],[1.8,2.2],[2.2,2.5],[2.8,3.2]])
    for(const edge of ['N','W','E','S']){
      const items=testRoom(role,w,d,[door(edge,.55,.8)]);
      for(const kind of ['wc','vanity']){
        const fixture=items.find(i=>i.kind===kind);
        assert.ok(fixture,role+' '+w+' × '+d+' includes '+kind);
        const {x,z,w:width,d:depth,rot}=fixture;
        const front=footprint({x:x+Math.sin(rot)*(depth/2+.25),z:z+Math.cos(rot)*(depth/2+.25),w:Math.min(.6,width),d:.5,rot});
        assert.ok(!solids(items).some(i=>cross(front,footprint(i),.0001)),kind+' can be approached');
      }
      if(role==='powder_room')assert.ok(!items.some(i=>['shower','bathtub'].includes(i.kind)));
      else if(w>=2.2)assert.ok(items.some(i=>i.kind==='shower'&&i.walls.includes(i.entry)));
    }
  for(const [w,d]of [[2.4,2.4],[2.4,3.2],[3.2,2.4],[4.6,4.2]]){
    const items=testRoom('dining',w,d,[door('N',.55,.8)]);
    const table=items.find(i=>i.kind==='dining_table'),chairs=items.filter(i=>i.kind==='chair');
    assert.ok(table&&chairs.length>=2&&chairs.every(i=>!i.soft),'a usable set in '+w+' × '+d);
    assert.ok(items.some(i=>i.kind==='pendant'&&i.x===table.x&&i.z===table.z));
  }
  const compact=testRoom('office',2,2.5,[door('N',.55,.8)]);
  assert.ok(solids(compact).some(i=>i.kind==='office_chair'));
  assert.ok(testRoom('office',2,2,[door('N',1,.8)]).some(i=>i.kind==='desk'&&i.standing));
  assert.ok(testRoom('bedroom',2.2,2.6,[door('N',1.1,.8)]).some(i=>i.kind==='bed'&&i.single));
  const boxRoom=testRoom('maid_room',3,3,[door('N',1.5),door('S',1.5,.8)]);
  assert.ok(boxRoom.some(i=>i.kind==='bed'&&i.single&&i.w>=.8&&i.d===2));
  const beds=testRoom('bedroom',4,4.2,[door('S',1)],'غرفة نوم بسريرين').filter(i=>i.kind==='bed');
  assert.ok(beds.length===2&&beds.every(i=>i.single)&&Math.hypot(beds[0].x-beds[1].x,beds[0].z-beds[1].z)>=1.8);
  for(const role of ['guest_room','hotel_room']){
    const hotel=testRoom(role,5,5,[door('S',1)],'غرفة نوم بسريرين');
    assert.equal(hotel.filter(i=>i.kind==='bed'&&i.single).length,2);
  }
  const given={kind:'bed',x:1.4,z:1.8,w:1,d:2,h:.7,rot:45};
  const furnished=stageRoom({role:'bedroom',name:'غرفة نوم بسريرين',w:4,d:4,objects:[given]}).items.filter(i=>i.kind==='bed');
  assert.ok(furnished.length===1&&furnished[0].given&&furnished[0].rot===-Math.PI/4);
  assert.ok(Math.abs(footprint(furnished[0])[0]-(1.4-1.5/Math.sqrt(2)))<1e-6,'rotated bounds');
  // A 56 cm wide visitor must be able to walk from one door to the other.
  for(const role of ['living','dining','bedroom','office','kitchen']){
    const pieces=solids(testRoom(role,3.2,3.8,[door('N',1.6),door('S',1.6)])).map(footprint);
    assert.ok(pieces.length);
    const stack=[[16,5]],seen=new Set();
    while(stack.length){
      const [x,z]=stack.pop(),key=x*100+z;
      if(x<4||z<4||x>28||z>34||seen.has(key))continue;
      if(pieces.some(b=>cross([x/10-.28,z/10-.28,x/10+.28,z/10+.28],b,.0001)))continue;
      seen.add(key);stack.push([x+1,z],[x-1,z],[x,z+1],[x,z-1]);
    }
    assert.ok(seen.has(1633),'unbroken path through '+role);
  }
}
// A majlis with a dining link and two entries needs a usable coffee
// table by the seating even when the centre is reserved for circulation.
{
  const majlis={role:'majlis',w:6.2,d:5.2,doors:[door('S',3.1,1.2),door('N',5.35),door('E',1.2)],
    windows:[win('W',2.6,2),win('S',1.4,1.2),win('S',4.9,1.2)]};
  const {items}=stageRoom(majlis,{buildingType:'villa'});
  const tables=items.filter(i=>i.kind==='coffee');
  assert.equal(tables.length,1);
  const seats=items.filter(i=>i.kind==='majlis').map(i=>footprint(i));
  const top=footprint(tables[0]), clear=new Plan(majlis).keep;
  assert.ok(seats.length>=3&&!seats.some(b=>cross(b,top,.0001)));
  assert.ok(!clear.some(b=>cross(b,top,.0001)),'doorways stay open');
  assert.ok(!cross([2.75,2.25,3.45,4.7],top)&&!cross([2.75,2.25,6.05,2.95],top),'centre passage stays open');
}
// The version's actual interview rows drive the preview. Plural names,
// unnamed rooms or a request from a different revision do not supply counts.
{
  const {confirmedChildBeds,familySize,householdInterview}=await import('../../public/app/core/household.mjs');
  const {decide}=await import('../../public/app/core/brief-decisions.mjs');
  const {approvedStaging,designerStaging}=await import('../../public/app/ui/approved-viewer.mjs');
  const base='فيلا في الرياض على أرض ٢٠×٢٥ م، أنا وزوجتي وولدين وبنت';
  function choices(text,boys,girls,index){
    const household=familySize([2,boys,girls]);
    const options=householdInterview(text,new Map(),0,true).questions({household}).find(q=>q.id==='children').options;
    return decide(decide(text,'household',household),'children',options[index][0]);
  }
  const brief=choices(base,2,1,1),childBeds=confirmedChildBeds(brief);
  assert.deepEqual(childBeds,{mode:'groups',boys:2,girls:1});
  for(const s of [base,brief.replace('5 من أفراد','4 من أفراد'),brief.replace('وولدين وبنت','وبنت'),brief+'\n'+brief,brief.replace('سرير لكل طفل','')])
    assert.equal(confirmedChildBeds(s),null,'a partial, conflicting or duplicate answer is not a bed count');
  assert.deepEqual(confirmedChildBeds(brief.replace(/[0-9]/g,d=>'٠١٢٣٤٥٦٧٨٩'[d])),childBeds);
  const home={meta:{type:'villa'},levels:[{index:0,template:'G'}],floors:{G:{rooms:[
    room('a','غرفة نوم الولدين','bedroom',[0,0,3.6,4.4],[door('W',2.2),door('E',2.2)]),
    room('b','غرفة نوم البنت','bedroom',[0,4.4,4.5,4.5],[door('W',1)]),
    room('c','غرفة نوم الوالدين','bedroom',[4.5,4.4,4.5,4.5],[door('S',1)]),
    room('d','حمام الأولاد','bathroom',[3.6,0,2.3,4.4],[door('W',2.2)])
  ]}}};
  const stored=JSON.stringify(home),find=(s,id)=>s.rooms.find(r=>r.room.roomId===id);
  const beds=(s,id)=>find(s,id)?.items.filter(i=>i.kind==='bed')||[];
  const defaults=stageBuilding(home);
  assert.equal(beds(defaults,'a').length,1);
  for(const render of [stageBuilding,designerStaging,approvedStaging]){
    const model=render(home,{childBeds});
    assert.equal(beds(model,'a').length,2);
    assert.equal(beds(model,'b').length,1);
    assert.ok([...beds(model,'a'),...beds(model,'b')].every(i=>i.single&&i.w===1&&i.d===2));
    assert.ok(!beds(model,'c')[0].single);
    assert.equal(beds(model,'d').length,0);
    const plan=new Plan(find(model,'a').room);
    for(const piece of find(model,'a').items.filter(i=>!i.soft&&!i.wall&&!i.ceiling)){
      const body=footprint(piece);
      assert.ok(plan.free(body),'own footprint and clear of both doors');
      assert.ok(!cross(body,[0,1.85,3.6,2.55]),'70 cm aisle to the bathroom');
      plan.solid.push(body);
    }
    assert.equal(JSON.stringify(home),stored,'no furniture written into the source model');
  }
  const copy=structuredClone(home),[boys,girls]=copy.floors.G.rooms;
  boys.name='غرفة نوم الأولاد';girls.name='غرفة نوم البنات';
  assert.deepEqual(['a','b'].map(id=>beds(stageBuilding(copy,{childBeds}),id).length),[2,1]);
  const switched=confirmedChildBeds(choices('فيلا',1,2,1));
  assert.deepEqual(['a','b'].map(id=>beds(stageBuilding(copy,{childBeds:switched}),id).length),[1,2]);
  assert.equal(beds(stageBuilding(copy,{childBeds,lightsOnly:true}),'a').length,0);
  copy.floors.G.rooms.push({...boys,id:'e',rect:[10,0,4,4]});
  assert.equal(beds(stageBuilding(copy,{childBeds}),'a').length,1,'do not duplicate a shared assignment across two rooms');
  const separate=confirmedChildBeds(choices('فيلا',2,1,0));
  for(const id of ['a','b','e'])assert.ok(beds(stageBuilding(copy,{childBeds:separate}),id)[0].single);
  copy.floors.G.rooms.pop();
  boys.objects=[{kind:'bed',x:1.2,z:1.3,w:1.6,d:2}];
  const source=beds(stageBuilding(copy,{childBeds}),'a');
  assert.equal(source.length,1);assert.ok(source[0].given&&source[0].w===1.6);
  assert.ok(!find(approvedStaging(copy,{childBeds}),'a'),'a supplied room stays part of the approved file only');
  boys.objects=[{kind:'custom_bunk'}];
  assert.equal(beds(stageBuilding(copy,{childBeds}),'a').length,0,'unrecognised supplied furniture is not overwritten');
  delete boys.objects;
  boys.name='غرفة نوم الأطفال';
  const together=confirmedChildBeds(choices('فيلا',1,1,1));
  assert.equal(beds(stageBuilding(copy,{childBeds:together}),'a').length,2);
  boys.name='غرفة نوم الأولاد';boys.rect=[0,0,2.1,3.2];boys.doors=[door('S',1.2)];
  const tight=stageBuilding(copy,{childBeds});
  assert.ok(find(tight,'a').bedShortfall&&beds(tight,'a').every(i=>i.single));
  const preview=createStaging(tight);assert.match(preview.bedNote,/تعذّر عرض/);preview.dispose();
}
const STACKED=new Set(['tv','tv_stand','mirror','art','table']);   // stand on, hang over or tuck under another piece
let solids=0;
for(const{room:r,items}of plan.rooms){
  const solid=[];
  for(const i of items){
    assert.ok(Number.isFinite(i.x)&&Number.isFinite(i.z),`${r.roomId} ${i.kind} has a place`);
    assert.ok(i.x>-.02&&i.x<r.w+.02&&i.z>-.02&&i.z<r.d+.02,`${r.roomId} ${i.kind} stands in its room`);
    if(i.ceiling||i.wall||i.soft||!(i.w&&i.d)||!square(i))continue;
    const b=foot(i);
    assert.ok(b[0]>-.03&&b[1]>-.03&&b[2]<r.w+.03&&b[3]<r.d+.03,`${r.roomId} ${i.kind} fits inside the walls: ${b.map(v=>v.toFixed(2))}`);
    if(i.given)continue;
    for(const d of r.doors){
      const half=(d.width||.9)/2,ns=d.edge==='N'||d.edge==='S',q=d.edge==='N'||d.edge==='W'?0:(ns?r.d:r.w)-.5;
      const way=ns?[d.offset-half,q,d.offset+half,q+.5]:[q,d.offset-half,q+.5,d.offset+half];
      assert.equal(cross(b,way),false,`${r.roomId} ${i.kind} leaves the ${d.edge} door clear`);
    }
    if(!STACKED.has(i.kind))solid.push([i,b]);
  }
  for(let a=0;a<solid.length;a++)for(let b=a+1;b<solid.length;b++)
    assert.equal(cross(solid[a][1],solid[b][1],.02),false,`${r.roomId}: ${solid[a][0].kind} and ${solid[b][0].kind} do not stand in one place`);
  solids+=solid.length;
}
assert.ok(solids>=25,'the home is dressed with solid furniture: '+solids);

// finishes: a tray ceiling in the main rooms, a plain one elsewhere, a laid floor only in dry rooms
const finish=(id,kind)=>byId[id].items.find(i=>i.kind===kind);
assert.ok(finish('living','ceiling').tray&&finish('living','ceiling').band>=.36,'the living room has a dropped band with hidden light');
assert.ok(!finish('kitchen','ceiling').tray&&!finish('bath','ceiling').tray,'service rooms have a plain ceiling');
assert.ok(finish('living','floor')&&finish('hall','floor')&&!finish('bath','floor'),'a wet room keeps its tiles');
const under=byId.living.items.filter(i=>i.kind==='downlight');
assert.ok(under.length&&under.every(i=>i.y<=3-.012+1e-9),'downlights sit on the ceiling\'s face, not above it');
assert.ok(plan.site.some(i=>i.kind==='lounger'),'a pool deck gets its loungers');
const lightsOnly=stageBuilding(HOME,{lightsOnly:true});
assert.ok(lightsOnly.rooms.length&&lightsOnly.rooms.every(r=>r.items.every(i=>i.given||i.soft&&(i.ceiling||i.wall||i.finish)))&&!lightsOnly.site.length,'lights only: no furniture anywhere');

// an industrial building: its working zones are halls dressed as working halls, its people's
// rooms as rooms; nothing is put on the design's racks, lanes, workstations or dock approaches
assert.ok(isIndustrial('cold_storage')&&isIndustrial('مستودع تبريد')&&isIndustrial('warehouse')&&!isIndustrial('residential')&&!isIndustrial('chalet'));
assert.equal(spaceKind({role:'cold_storage',name:'غرفة تبريد'},'cold_storage'),'hall_cold');
assert.equal(spaceKind({role:'storage',name:'مخزن'},'warehouse'),'hall_storage');
assert.equal(spaceKind({role:'outbound',name:'الشحن'},'warehouse'),'hall_dock');
assert.equal(spaceKind({role:'yard',name:'ساحة الشاحنات',open:true},'warehouse'),null,'a yard stays as drawn');
assert.equal(spaceKind({role:'storage',name:'مخزن'},'residential'),'storage');
const cold=stageBuilding(WAREHOUSE),coldBy=Object.fromEntries(cold.rooms.map(r=>[r.room.roomId,r])),coldIds=Object.keys(coldBy).sort();
assert.deepEqual(coldIds,['cold','dock','office','wc'],'the cold room, the receiving bay, the office and the washroom are dressed: '+coldIds);
assert.ok(cold.rooms.every(r=>!r.items.some(i=>i.kind==='floor'||i.tray)),'no home finishes in an industrial building');
assert.ok(coldBy.office.items.some(i=>i.kind==='desk'));
const coldKinds=new Set(coldBy.cold.items.map(i=>i.kind));
for(const k of['rack_run','forklift','strip_curtain','highbay'])assert.ok(coldKinds.has(k),'a cold room without racks of its own is shown working: '+k);
assert.ok(coldBy.cold.items.filter(i=>i.kind==='rack_run').every(i=>i.illustrative),'racks the design does not hold are marked illustrative');
assert.equal(cold.illustrative,true,'and the plan says so, for the page to tell the visitor');
for(const i of coldBy.cold.items)if(!i.wall&&!i.ceiling&&!i.soft&&i.w&&i.d&&square(i))
  assert.equal(cross(foot(i),[13,20-6,17,20]),false,`${i.kind} leaves the run in front of the cold room's door clear`);
assert.ok(coldBy.cold.items.filter(i=>i.kind==='highbay').every(i=>i.cool&&i.y>=2.6),'a cold room is lit cool from high up');
// a lamp's rod (it starts 25 cm above the lamp) ends at the ceiling: longer, it stood out of the roof seen from above
for(const r of cold.rooms)for(const i of r.items)if(i.kind==='highbay')assert.ok(i.y+.25+i.rod<=Math.max(r.room.h,2.87)+1e-9,`${r.room.roomId}: the lamp's rod ends at the ceiling`);
assert.ok(coldBy.dock.items.some(i=>i.kind==='pallet_load'),'a receiving bay holds pallets');
const DEPOT={meta:{name:'مستودع توزيع',type:'warehouse'},floor_height:11,wall_h:10.5,wall_t:.3,levels:[{index:0,template:'G'}],
  floors:{G:{rooms:[
    room('store','التخزين','storage',[0,0,40,30],[door('E',27,3)],[],{walls:['N','S','W'],
      racks:[{kind:'pallet',x:2,z:2,w:30,d:20,dir:'x',rows:4,h:9}],lanes:[{kind:'forklift',x:0,z:24,w:40,d:3}]}),
    room('dispatch','الشحن','outbound',[40,0,16,30],[],[],{walls:['N','S','E'],docks:[{edge:'E',offset:5,width:3.6,height:4.2,count:4,pitch:6}]}),
    room('pack','التغليف','packing',[0,30,20,10],[],[],{walls:'none',stations:[{kind:'pack',x:1,z:1,count:4}]}),
    room('yard','ساحة الشاحنات','yard',[56,0,20,30],[],[],{walls:'none'}),
    room('office','مكتب المستودع','office',[20,30,6,5],[door('W',2.5)],[win('E',2.5,1.4)],{walls:['N','S','E','W']}),
  ]}}};
const depot=stageBuilding(DEPOT),depotBy=Object.fromEntries(depot.rooms.map(r=>[r.room.roomId,r]));
assert.equal(depotBy.yard,undefined,'an open yard is left as drawn');
assert.equal(depot.illustrative,false,'a store with its own racks gets none added');
assert.ok(!depotBy.store.items.some(i=>i.kind==='rack_run'||i.kind==='shelf_run'),'the design\'s racks are the racks');
assert.ok(depotBy.store.items.some(i=>i.kind==='forklift'),'a forklift works the design\'s aisles');
assert.ok(depotBy.office.items.some(i=>i.kind==='desk'),'the warehouse office is an office');
const rackRows=[0,1,2,3].map(r=>[2,2+r*4.5,32,2+r*4.5+1.1]),lane=[0,24,40,27],stationBlock=[1,1,1+2.6*3+1.8,1+.9];
const vehicle=new Set(['forklift','pallet_jack','pick_cart']);
for(const r of depot.rooms)for(const i of r.items){
  if(i.ceiling||i.wall||i.soft||!(i.w&&i.d)||!square(i))continue;const b=foot(i);
  assert.ok(b[0]>-.03&&b[1]>-.03&&b[2]<r.room.w+.03&&b[3]<r.room.d+.03,`${r.room.roomId} ${i.kind} stands inside its hall`);
  if(r.room.roomId==='store'){for(const row of rackRows)assert.equal(cross(b,row),false,`${i.kind} is not put on the design's racks`);assert.equal(cross(b,lane),false,`${i.kind} is not put on a lane`);}
  if(r.room.roomId==='pack')assert.equal(cross(b,stationBlock),false,`${i.kind} is not put on the design's packing benches`);
  if(r.room.roomId==='dispatch'&&!vehicle.has(i.kind))for(let k=0;k<4;k++){const u=5+6*k;
    assert.equal(cross(b,[16-4.5,u-2.1,16,u+2.1]),false,`${i.kind} leaves dock ${k+1}'s approach clear`);}
}
assert.ok(depotBy.dispatch.items.filter(i=>i.kind==='pallet_load').length>=4,'pallets wait behind the dock doors');
// review 06: a charging zone is shown charging forklifts; one the design laid out as painted
// parking bays, each with its charge point and its forklift, keeps exactly what it drew
const CHARGE=bays=>stageBuilding({meta:{name:'مستودع',type:'warehouse'},floor_height:11,wall_h:10.5,wall_t:.3,levels:[{index:0,template:'G'}],
  floors:{G:{rooms:[room('forklift_parking','مواقف الرافعات','charging',[0,0,7.2,20],[],[],{walls:'none',
    lanes:bays?[{kind:'zone',x:.6,z:.6,w:2.6,d:4.6,dir:'z',arrow:false},{kind:'zone',x:3.6,z:.6,w:2.6,d:4.6,dir:'z',arrow:false}]:[],
    objects:bays?[{kind:'forklift',count:1,x:1.9,z:2.9},{kind:'forklift',count:1,x:4.9,z:2.9}]:[]})]}}}).rooms[0];
const charging=CHARGE(false),parked=CHARGE(true);
assert.equal(charging.kind,'hall_charge');
assert.ok(charging.items.some(i=>i.kind==='charger')&&charging.items.some(i=>i.kind==='forklift'),'a charging zone is shown with chargers and forklifts');
assert.equal(parked.kind,'hall_charge');
assert.ok(!parked.items.some(i=>i.kind==='charger'||i.kind==='forklift'),'painted parking bays are not doubled by staged chargers or forklifts');
console.log(`PASS staging plan: ${plan.rooms.length} rooms dressed, ${solids} solid pieces; cold store ${coldIds.join('+')}; depot ${Object.keys(depotBy).sort().join('+')}`);

// other kinds of building: each room is told by its role or its name and dressed for its use
const one=(type,rooms)=>stageBuilding({meta:{name:'نموذج',type},floor_height:3.6,wall_h:3.3,wall_t:.2,levels:[{index:0,template:'G'}],floors:{G:{rooms}}});
const kindsIn=b=>Object.fromEntries(b.rooms.map(r=>[r.room.roomId,{kind:r.kind,has:new Set(r.items.map(i=>i.kind))}]));
const TYPES={
  hotel:[room('r101','غرفة 101','guest_room',[0,0,4.2,5],[door('S',.9)],[win('N',2.1,1.6)]),room('front','الاستقبال','reception',[4.2,0,8,6],[door('S',4,1.8)],[win('N',4,3)]),
    room('dine','المطعم','restaurant',[12.2,0,10,8],[door('S',5,1.6)],[win('N',5,3)])],
  school:[room('c1','فصل 1','classroom',[0,0,7,7],[door('S',1)],[win('N',3.5,3)]),room('lab','مختبر العلوم','science_lab',[7,0,8,7],[door('S',1)],[win('N',4,3)]),
    room('lib','مصادر التعلم','library',[15,0,8,7],[door('S',1)],[win('N',4,3)]),room('wcs','دورات مياه الطلاب','toilet_students',[23,0,5,4],[door('S',1)])],
  mosque:[room('hall','مصلى الرجال','prayer_hall',[0,0,14,12],[door('S',7,1.8)],[win('E',6,1.6)]),room('wudu','ميضأة الرجال','wudu_male',[14,0,4,6],[door('W',3)]),
    room('shoe','خلع الأحذية','shoe_area',[14,6,4,4],[door('W',2)])],
  office:[room('open','مكاتب مفتوحة','open_office',[0,0,14,10],[door('S',7,1.6)],[win('N',7,4)]),room('srv','غرفة الخوادم','it',[14,0,4,4],[door('W',2)]),
    room('meet','غرفة اجتماعات','meeting_room',[14,4,6,6],[door('W',2)],[win('E',3,2)])],
};
const WANT={hotel:{r101:['bed','desk','tv'],front:['reception_desk'],dine:['table_set','counter']},
  school:{c1:['whiteboard','school_desk','desk'],lab:['lab_bench'],lib:['bookshelf','table_set'],wcs:['cubicles','vanity']},
  mosque:{hall:['rug'],wudu:['wudu_row'],shoe:['shoe_rack']},
  office:{open:['desk_island'],srv:['server_rack'],meet:['meeting_table']}};
const typed={};
for(const[type,rooms]of Object.entries(TYPES)){
  const b=one(type,rooms);typed[type]=b;const got=kindsIn(b);
  for(const[id,kinds]of Object.entries(WANT[type]))for(const k of kinds)
    assert.ok(got[id]?.has.has(k),`${type}: ${id} (${got[id]?.kind}) is dressed with a ${k} (has: ${[...(got[id]?.has||[])].join(' ')})`);
}
console.log('PASS staging types: hotel, school, mosque and office rooms dressed for their use');

// A warehouse's staff rest room is its canteen, a counter and tables; the locker room keeps its
// lockers. The visitor's warehouse example draws neither its meeting room nor its rest area the
// older way any more (a bare table, a counter and a sofa stood alone in rooms 16 m long), so both
// are dressed for their use.
const restDepot=one('warehouse',[room('rest','استراحة الموظفين','staff',[0,0,16,4.9],[door('W',2.45)]),
  room('lock','خزائن الملابس','staff',[0,4.9,16,3.5],[door('W',1.75)]),room('meet','غرفة اجتماعات','admin',[0,8.4,16,4.2],[door('W',2.1)])]);
const depotKinds=kindsIn(restDepot);
assert.equal(depotKinds.rest.kind,'restaurant','the rest area is a canteen');
assert.ok(depotKinds.rest.has.has('counter')&&depotKinds.rest.has.has('table_set')&&!depotKinds.rest.has.has('locker'),'a counter and tables, no lockers: '+[...depotKinds.rest.has]);
assert.equal(depotKinds.lock.kind,'staff');assert.ok(depotKinds.lock.has.has('locker'),'the locker room keeps its lockers');
assert.ok(depotKinds.meet.has.has('meeting_table'),'the meeting room has its table and chairs');
// The warehouse example draws these rooms without names: each is read by its id.
const exampleDepot=kindsIn(one('warehouse',[room('rest_area','','staff',[0,0,16,4.9],[door('W',2.45)]),
  room('lockers','','staff',[0,4.9,16,3.5],[door('W',1.75)]),room('meeting_room','','admin',[0,8.4,16,4.2],[door('W',2.1)])]));
assert.equal(exampleDepot.rest_area.kind,'restaurant','the unnamed rest area is a canteen');
assert.ok(!exampleDepot.rest_area.has.has('locker'),'no lockers in the unnamed rest area');
assert.equal(exampleDepot.lockers.kind,'staff');assert.ok(exampleDepot.lockers.has.has('locker'));
assert.equal(exampleDepot.meeting_room.kind,'meeting','the unnamed meeting room is read by its id');
assert.ok(exampleDepot.meeting_room.has.has('meeting_table'));
const viewerSrc=fs.readFileSync(new URL('../../public/app/core/viewer.js',import.meta.url),'utf8');
assert.ok(!/id===['"]meeting_room['"]\)\s*ex\.furniture/.test(viewerSrc)&&!/id===['"]rest_area['"]\)\s*ex\.furniture/.test(viewerSrc)&&!/f\.id===['"]meeting_room['"]\)\s*ex\.furniture/.test(viewerSrc),
  'the warehouse example draws no older-way furniture in its meeting room or rest area');
console.log('PASS staging warehouse rooms: the rest area a canteen, the locker room its lockers, the meeting room its table');

// --------------------------------------------------------------- the meshes ----
assert.equal(STAGING_VERSION,'acs-staging/1');
const staging=createStaging(plan,{seed:7,name:'PQ_GUEST_STAGING'});
assert.equal(staging.scheme,'warm','one warm scheme is the house style');
assert.deepEqual(staging.stats.skipped,{},'every planned kind has a builder');
assert.deepEqual(staging.floors().sort(),['F0','F1','SITE']);
assert.ok(staging.stats.triangles>5000&&staging.stats.meshes>=10&&staging.stats.meshes<=60,'batched into few meshes: '+JSON.stringify(staging.stats));
const disposed=new Set();let meshes=0,ceilings=0;
staging.group.traverse(o=>{
  assert.ok(o.name.startsWith('PQ_'),'presentation names carry the PQ_ prefix: '+o.name);
  assert.ok(o.userData.presentationOnly===true&&o.userData.presentation_context===true,'marked as presentation only: '+o.name);
  if(!o.isMesh)return;meshes++;if(o.userData.ceiling)ceilings++;
  assert.ok(o.material.name.startsWith('PQ_STAGING_'),'its own materials: '+o.material.name);
  const p=o.geometry.getAttribute('position').array;for(let k=0;k<p.length;k++)assert.ok(Number.isFinite(p[k]),'finite geometry in '+o.name);
  const box=o.geometry.boundingBox;
  assert.ok(box.min.x>-2&&box.max.x<24&&box.min.z>-3&&box.max.z<16&&box.min.y>-1&&box.max.y<6.5,`${o.name} stays within the building and its site`);
  o.geometry.addEventListener('dispose',()=>disposed.add(o.name));
});
assert.equal(meshes,staging.stats.meshes);assert.ok(ceilings>=2,'ceiling pieces are told apart so an opened storey can drop them');
for(const level of staging.group.children)assert.ok(/^(F\d+|SITE)$/.test(level.userData.floor),'one group per storey');
const pool=[];staging.group.traverse(o=>{if(o.isMesh&&o.userData.surface==='pool')pool.push(o);});
assert.ok(pool.length&&pool.every(o=>o.visible===false),'pools of lamp light stay off by day');
assert.equal(staging.setNight(1),1);assert.ok(pool.every(o=>o.visible===true)&&staging.materials.pool.opacity>.2&&staging.materials.pool.opacity<.5&&staging.materials.wash.opacity>.9,'by night the lamps light the floor, and do not burn it white');
assert.equal(staging.setNight(0),0);assert.ok(pool.every(o=>o.visible===false));
for(const c of staging.colliders){
  const r=plan.rooms.find(x=>'F'+x.room.level===c.floor&&c.minX>=x.room.x-.05&&c.maxX<=x.room.x+x.room.w+.05&&c.minZ>=x.room.z-.05&&c.maxZ<=x.room.z+x.room.d+.05);
  assert.ok(r,'a walker is stopped only by furniture inside a room: '+JSON.stringify(c));
  assert.ok(!['rug','curtain','downlight','ceiling','floor','art'].includes(c.kind),'soft things do not stop a walker: '+c.kind);
}
assert.ok(staging.colliders.length>=20);
const again=createStaging(plan,{seed:7}),coarse=createStaging(plan,{seed:7,detail:.5});
assert.equal(again.stats.triangles,staging.stats.triangles,'the same seed draws the same furniture');
// On a phone a building of several storeys is drawn lightly, but for the storey shown first.
const onStorey=(set,key)=>set.group.children.filter(g=>g.userData.floor===key).flatMap(g=>g.children).reduce((n,m)=>n+m.userData.triangles,0);
const storeys=[...new Set(staging.group.children.map(g=>g.userData.floor))].filter(k=>/^F\d/.test(k)),upper=storeys.filter(k=>k!=='F0').reduce((n,k)=>[n[0]+onStorey(coarse,k),n[1]+onStorey(staging,k)],[0,0]);
assert.ok(storeys.length>1&&upper[0]<upper[1]*.6,'a coarse set is much lighter: '+upper);
assert.equal(onStorey(coarse,'F0'),onStorey(staging,'F0'),'the storey shown first is drawn in full on every device');
// Audit 2026-12-25: a curtain and its rail end at the side wall of a window near a corner; the rail
// was always the window and 90 cm, through the wall and out of the next room's side of it.
for(const edge of 'NSEW'){
  const L=edge==='N'||edge==='S'?4:3.6,home={meta:{type:'villa'},wall_h:3,wall_t:.2,floor_height:3.2,levels:[{index:0,template:'G'}],floors:{G:{rooms:[
    room('low','غرفة نوم','bedroom',[0,0,4,3.6],[],[win(edge,.95)]),room('high','غرفة نوم','bedroom',[10,0,4,3.6],[],[win(edge,L-.95)]),
    room('mid','غرفة نوم','bedroom',[20,0,4,3.6],[],[win(edge,L/2)])]}}};
  for(const entry of stageBuilding(home).rooms){
    const hung=createStaging({rooms:[{...entry,items:entry.items.filter(i=>i.kind==='curtain')}],site:[]},{seed:1}),box=new THREE.Box3().setFromObject(hung.group);
    const r=entry.room,[lo,hi]=L===4?[box.min.x-r.x,box.max.x-r.x]:[box.min.z-r.z,box.max.z-r.z];
    assert.ok(lo>=.1-1e-6&&hi<=L-.1+1e-6,`${edge} ${r.roomId}: the rail ends inside the room's faces (${lo.toFixed(2)} to ${hi.toFixed(2)} of ${L})`);
    if(r.roomId==='mid')assert.ok(Math.abs(hi-lo-(1.6+.9))<.01,'in the open the rail is the window and 45 cm each side');
    hung.dispose();
  }
}
// Audit 2026-12-25: a door is written in one of the two rooms it joins. Furniture stood across it, and a
// mirror hung on it, in the other one. Both rooms keep the same ways through, whoever writes them.
{
  const doorsOf={living:door('S',1.2),majlis:door('S',1),dining:door('N',2),given:door('N',2.4),bed:door('N',3,1)};
  const plan=(side)=>{   // side: the doors are written in the rooms, or in the corridor between them
    const rooms=[room('living','الصالة','living',[0,0,5.4,4.6]),room('majlis','المجلس','majlis',[5.4,0,5.2,4.6]),room('dining','غرفة الطعام','dining',[0,6.2,4.6,4.2]),
      room('given','غرفة جلوس','living',[9.2,6.2,5.2,4.2]),room('bed','غرفة نوم','bedroom',[4.6,6.2,4.6,4.2])],hall=room('hall','الردهة','lobby',[0,4.6,14.4,1.6]);
    for(const r of rooms){const d=doorsOf[r.id];if(side==='rooms')r.doors.push(d);else hall.doors.push({...d,edge:d.edge==='S'?'N':'S',offset:r.rect[0]+d.offset});}
    return stageBuilding({meta:{type:'villa'},wall_h:3,wall_t:.2,floor_height:3.2,levels:[{index:0,template:'G'}],floors:{G:{rooms:[hall,...rooms]}}});
  };
  const blocked=built=>built.rooms.flatMap(({room:r,items})=>items.filter(i=>!i.ceiling&&!i.finish&&i.kind!=='rug'&&i.kind!=='mat').flatMap(i=>{
    const[a,b,c,d]=footprint({...i,d:i.d||.1}).map((v,k)=>v+(k%2?r.z:r.x));
    return[...Object.entries(doorsOf)].filter(([id,o])=>{const R={living:[0,0],majlis:[5.4,0],dining:[0,6.2],given:[9.2,6.2],bed:[4.6,6.2]}[id],u=R[0]+o.offset,z=o.edge==='S'?4.6:6.2,h=(o.width||.9)/2;
      return Math.min(c,u+h)-Math.max(a,u-h)>.02&&Math.min(d,z+.6)-Math.max(b,z-.6)>.005;}).map(([id])=>r.roomId+' '+i.kind+' at the door of '+id);}));
  const inRooms=plan('rooms'),inHall=plan('hall');
  assert.deepEqual(blocked(inRooms),[],'nothing stands or hangs in a doorway the room beside it wrote');
  assert.deepEqual(blocked(inHall),[],'nor in one the room itself did not write');
  for(const built of[inRooms,inHall])assert.ok(built.rooms.every(r=>r.items.some(i=>!i.soft&&!i.ceiling)||r.room.roomId==='hall'),'and every room is still furnished');
  // a door both rooms list is one door, not two
  const both=plan('rooms');assert.equal(new Plan({w:4,d:4,doors:[door('N',2)],crossed:{N:[[1.55,2.45]],S:[],E:[],W:[]}}).doorways.length,1);
  assert.equal(new Plan({w:4,d:4,doors:[],crossed:{N:[[1.55,2.45]],S:[[-1,.5]],E:[[4.5,5.4]],W:[]}}).doorways.length,2,'cut to the room\'s own stretch of wall');
  assert.ok(both);
}
// 28 December 2026 («الدرج عند المشي في المجسم غير موجود»): in the owner's block of flats a console stood in
// the way from the street door to the lobby the stair opens on. Between two doors that face each other an
// entrance, a corridor and a lobby keep the straight way free; a person needs 56 cm and walks on the middle.
{
  const show=(role,rect,doors,extra)=>stageBuilding({meta:{type:'apartment'},wall_h:3,wall_t:.2,floor_height:3.2,levels:[{index:0,template:'G'}],floors:{G:{rooms:[room('r','غرفة',role,rect,doors,[],extra)]}}}).rooms[0]?.items||[];
  const stands=items=>items.filter(i=>!i.soft&&!i.ceiling&&!i.finish&&!i.wall&&!i.hang&&(i.h||1)>.25&&!['mirror','picture','art','rug','mat'].includes(i.kind)),
    inWay=(items,way)=>stands(items).filter(i=>{const f=footprint(i);return f[0]<way[2]-1e-6&&f[2]>way[0]+1e-6&&f[1]<way[3]-1e-6&&f[3]>way[1]+1e-6;}).map(i=>i.kind);
  for(const role of['entrance','lobby','corridor'])for(const [w,d,at] of[[1.4,5,.7],[1.8,6,.9],[2.4,5,1.2],[3,6,1],[5.6,7,2.8],[8,6,4],[9,9,3]]){
    const ns=show(role,[0,0,w,d],[door('N',at,1),door('S',at,1)]);
    assert.deepEqual(inWay(ns,[at-.28,0,at+.28,d]),[],`${role} ${w} x ${d}: nothing in the way from the north door to the south one`);
    const we=show(role,[0,0,d,w],[door('W',at,1),door('E',at,1)]);
    assert.deepEqual(inWay(we,[0,at-.28,d,at+.28]),[],`${role} ${d} x ${w}: nor from the west door to the east one`);
  }
  // Its seats are not lost: they stand whole beside the way, in the middle where nobody walks through.
  const sofaOf=items=>items.find(i=>i.kind==='sofa'),whole=items=>['sofa','coffee','armchair'].every(k=>items.some(i=>i.kind===k));
  const quiet=show('lobby',[0,0,9,9],[door('N',1.2,1)]),busy=show('lobby',[0,0,9,9],[door('N',4.5,1.2),door('S',4.5,1.2)]);
  assert.ok(whole(quiet)&&whole(busy),'a big lobby is seated in both');
  assert.ok(Math.hypot(sofaOf(quiet).x-4.5,sofaOf(quiet).z-4.5)<1,'in the middle of one nobody walks through');
  assert.ok(Math.abs(sofaOf(busy).x-4.5)>.9,'beside the way of the other: '+sofaOf(busy).x);
  // Where the whole group does not fit beside the way, a sofa stands against a wall, off the way.
  const narrow=show('lobby',[0,0,6,5],[door('N',3,1.2),door('S',3,1.2)]);
  assert.ok(sofaOf(narrow)?.edge,'a smaller lobby keeps a sofa, on a wall: '+JSON.stringify(narrow.map(i=>i.kind)));
  assert.deepEqual(inWay(narrow,[3-.28,0,3+.28,5]),[],'and its way stays free');
  // Beside the way they shut no door off from another (29 Dec 2026: in a lobby of 5.2 x 6.1 m the group left
  // 11 cm on one side and 50 on the other, and nobody came from the street door to the stair).
  const reached=(kind,w,d,doors,type)=>{const p=new Plan({w,d,doors,inset:.1});p.items=stageRoom({role:kind,name:'',w,d,h:3,inset:.1,doors,windows:[],objects:[]},{buildingType:type}).items;return{open:p.through(),items:p.items};};
  const five=[door('N',3.6,1),door('N',1,.9),door('S',2.6,1.4),door('E',.8,1),door('W',.8,1)];
  for(const type of['apartment','mixed_use','office']){const lobby=reached('lobby',5.2,6.1,five,type);
    assert.ok(lobby.open&&sofaOf(lobby.items),`${type}: seats in the lobby, and every door is reached: `+JSON.stringify(lobby.items.map(i=>i.kind)));}
  let shut=0,seated=0;
  for(const type of['apartment','office'])for(const kind of['lobby','entrance','corridor','waiting','reception'])for(let k=0;k<160;k++){
    const u=n=>((k*n)%97)/97,big=!['entrance','corridor'].includes(kind),w=(big?4.4:1.5)+u(31)*4,d=(big?4.4:1.5)+u(53)*4;
    const doors=[door('S',w/2,1.2),door('NEW'[k%3],k%3?d*(.25+u(17)*.4):w*(.3+u(17)*.4),1),door('WNE'[k%3],k%3===1?w*(.3+u(71)*.4):d*(.25+u(71)*.4),1)];
    const p=new Plan({w,d,doors,inset:.1});if(!p.through())continue;
    const got=reached(kind,w,d,doors,type);shut+=!got.open;seated+=stands(got.items).length>0;}
  assert.equal(shut,0,'nothing put for show shuts a door off');assert.ok(seated>900,'and the rooms are furnished: '+seated);
  // through() itself: a table across a corridor, with less and with more than a person's width beside it
  for(const [wide,open] of[[1.3,false],[1.05,true]]){const p=new Plan({w:2,d:6,doors:[door('N',1),door('S',1)],inset:.1});p.items=[{kind:'table',x:.1+wide/2,z:3,w:wide,d:.6,h:.75}];
    assert.equal(p.through(),open,`a ${wide} m table in a corridor of 1.8 m clear`);}
  // Doors that do not face each other change nothing, and a living room keeps its furniture.
  assert.equal(JSON.stringify(show('living',[0,0,6,5],[door('N',3),door('S',3)]).map(i=>i.kind).filter(k=>['sofa','coffee','tvunit'].includes(k)).sort()),JSON.stringify(['coffee','sofa','tvunit']),'a living room is walked round');
}
// The lamps of a hall are hung once: where the design has a lamp, the show adds none beside it.
{
  const lamps=points=>stageBuilding({...WAREHOUSE,floors:{G:{rooms:[room('hall','صالة الإنتاج','production',[0,0,32,24],[door('S',15,3)],[],{points})]}}}).rooms[0].items.filter(i=>i.kind==='highbay');
  const near=list=>list.flatMap((a,i)=>list.slice(0,i).filter(b=>Math.hypot(a.x-b.x,a.z-b.z)<4)).length;
  assert.equal(lamps([]).length,12,'a hall with no lamp of its own is lit by a grid');
  const full=[];for(let x=5;x<32;x+=7)for(let z=4;z<24;z+=8)full.push({type:'light',x,z});
  assert.deepEqual([lamps(full).length,lamps(full).filter(i=>i.given).length],[full.length,full.length],'its own grid is its lighting');
  const one=lamps([{type:'light',x:6.5,z:6.5}]);assert.deepEqual([near(one),one.filter(i=>i.given).length,one.length>8],[0,1,true],'one lamp of its own, and the grid where it does not reach');
}
// A truck drawn for show stands in an aisle, on no rack, bench or doorway of the design.
{
  const lift=extra=>stageBuilding({...WAREHOUSE,floors:{G:{rooms:[room('store','مخزن منصات','pallet_storage',[0,0,30,20],[door('W',10,3)],[],extra)]}}}).rooms[0].items.filter(i=>i.kind==='forklift');
  const racks=[{kind:'pallet',x:2,z:2,w:26,d:15,dir:'x',rows:4,depth:1.1,aisle:3.4}],rows=[0,1,2,3].map(k=>[2,2+k*4.5,28,3.1+k*4.5]);
  const hits=(b,list)=>list.some(o=>Math.min(b[2],o[2])-Math.max(b[0],o[0])>.01&&Math.min(b[3],o[3])-Math.max(b[1],o[1])>.01);
  const [free]=lift({racks});assert.ok(free&&!hits(footprint(free),rows),'it works in an aisle between the rows');
  const bench=[{kind:'pack',x:free.x-2,z:free.z-.6,w:4,d:1.2,count:1}],[moved]=lift({racks,stations:bench});
  assert.ok(moved&&!hits(footprint(moved),[...rows,[free.x-2,free.z-.6,free.x+2,free.z+.6]]),'and where a bench stands it works beside it');
  assert.equal(lift({racks:[{...racks[0],aisle:1.9}],stations:[0,1,2].map(k=>({kind:'pack',x:2,z:3.2+k*3,w:26,d:1.7,count:1}))}).length,0,'no room for it: none is drawn');
}
assert.ok(!stageRoom({id:'p',name:'مصلى',role:'prayer_room',w:7,d:6,h:3,doors:[door('S',3)],windows:[],objects:[{kind:'rug',x:3.5,z:3,w:5,d:.8,h:.02}]},{buildingType:'office'}).items.some(i=>i.kind==='plant'),
  'a prayer room holds its rows alone');
const single=createStaging({...plan,rooms:plan.rooms.filter(r=>r.room.level!==0)},{seed:7,detail:.5});
assert.ok(single.stats.triangles>0);single.dispose();
assert.equal(createStaging(cold,{seed:1}).floors().join(),'F0');
// every kind the halls and the other buildings use has a builder, and a hall stays light
for(const[name,b]of[['cold store',cold],['depot',depot],...Object.entries(typed)]){
  const s=createStaging(b,{seed:3});
  assert.deepEqual(s.stats.skipped,{},name+': every planned kind has a builder');
  assert.ok(s.stats.triangles>500&&s.stats.triangles<400000&&s.stats.meshes<=60,name+': '+JSON.stringify(s.stats));
  s.group.traverse(o=>{if(!o.isMesh)return;const q=o.geometry.getAttribute('position').array;for(let k=0;k<q.length;k++)assert.ok(Number.isFinite(q[k]),'finite geometry in '+name);});
  s.dispose();
}
again.dispose();coarse.dispose();
staging.dispose();
assert.equal(disposed.size,meshes,'every geometry is released');assert.equal(staging.group.children.length,0);assert.equal(staging.colliders.length,0);
console.log(`PASS staging meshes: ${staging.stats.items} items, ${staging.stats.triangles} triangles in ${meshes} meshes (${coarse.stats.triangles} coarse)`);

// ------------------------------------------------------------------- wiring ----
const read=p=>fs.readFileSync(p,'utf8');
const wiring=read('public/app/ui/workspace-ui-wiring.js'),panel=read('public/app/ui/guest-workspace.js'),entry=read('public/app/ui/local-studio-entry.mjs');
const manifest=read('tools/frontend_local.txt').split('\n').map(l=>l.trim()).filter(Boolean);
for(const name of['render/staging-plan.mjs','render/staging.mjs']){
  assert.ok(manifest.includes(name)&&manifest.indexOf(name)<manifest.indexOf('ui/workspace-ui-wiring.js'),name+' is loaded before the viewer that uses it');
  assert.ok(entry.includes(`await import('../${name}')`),name+' is fetched by the visitor\'s entry');
}
// Launch round 3 (L3-8, deliberate): the 3D viewer route carries the staging too, as
// presentation, so the designer's model is furnished as the visitor's tour is. It is
// fetched by the workspace's route loader before the viewer, never statically by an
// account module (test_module_graph). Launch audit (deliberate): the approved model's viewer
// furnishes its rooms too, from the version's own model, which it asks for only after its first
// frames (options.loadBuilding): beside the approved meshes, never among them.
const viewerRoute=read('tools/frontend_viewer.txt').split('\n').map(l=>l.trim()).filter(l=>l&&!l.startsWith('#'));
const workspace=read('public/app/ui/connected-workspace.mjs'),viewerSource=read('public/app/ui/approved-viewer.mjs');
const lazyViewerImports=workspace.match(/viewerModule=viewerModule\|\|Promise\.all\(\[([\s\S]*?)\]\)/)?.[1];
assert.ok(lazyViewerImports,'loading the viewer starts the imports in parallel');
for(const name of['render/staging-plan.mjs','render/staging.mjs']){
  assert.ok(viewerRoute.includes(name)&&viewerRoute.indexOf(name)<viewerRoute.indexOf('ui/approved-viewer.mjs'),name+' is in the 3D viewer route, before the viewer');
  assert.ok(lazyViewerImports.includes(`import('../${name}')`),name+' is fetched by the workspace\'s 3D route loader');
  assert.ok(!new RegExp(`from '\\.\\./${name.replace('.','\\.')}'`).test(workspace),name+' is never imported statically by the workspace');
}
const approvedAt=viewerSource.indexOf('export async function showApprovedGLTF'),approvedViewer=viewerSource.slice(approvedAt,viewerSource.indexOf('\n}\n',approvedAt)+2);
assert.ok(approvedViewer.length>20000&&/\n  container\.acsViewer=telemetry;/.test(approvedViewer),'the approved model\'s viewer is read whole');
assert.ok(!/stageBuilding|designerStaging\(|PQ_DESIGNER_STAGING/.test(approvedViewer),'the approved model\'s viewer stages by its own rule (approvedStaging), under its own name');
assert.match(approvedViewer,/set=approvedStaging\(building,\{floorAt,ceilingAt,childBeds:confirmedChildBeds\(options\.revisionBrief\),built:\[built\.min\.x,built\.min\.z,built\.max\.x,built\.max\.z\]\}\);/,'its rooms only, each on the file\'s floor and under its ceiling');
assert.match(approvedViewer,/made=createStaging\(set,\{seed:seedOf\(building\?\.meta\?\.name\|\|''\),detail,clippingPlanes:clipPlanes,name:'PQ_APPROVED_STAGING',models\}\);/,'cut with the approved model\'s own clipping plane');
assert.match(approvedViewer,/if\(typeof options\.loadBuilding==='function'\)requestAnimationFrame\(\(\)=>requestAnimationFrame\(\(\)=>\{\n\s*if\(disposed\|\|lost\|\|!current\(\)\)return;\n\s*Promise\.resolve\(\)\.then\(\(\)=>options\.loadBuilding\(\)\)/,'the version\'s model is asked for only after the first frames: the model never waits on it');
assert.equal((approvedViewer.match(/options\.loadBuilding\(/g)||[]).length,1,'and called nowhere else');
assert.match(approvedViewer,/globalThis\.requestIdleCallback\(\(\)=>furnishRooms\(building\),\{timeout:1200\}\);else setTimeout\(\(\)=>furnishRooms\(building\),160\)/,'built when the browser is idle');
assert.match(approvedViewer,/if\(disposed\|\|lost\|\|!current\(\)\|\|\(staging&&!models\)\|\|\(models&&!stagingSet\)\)return;/,'another version chosen meanwhile: no furniture');
assert.match(approvedViewer,/if\(disposed\|\|lost\|\|!current\(\)\|\|\(models&&!staging\)\)\{made\.dispose\(\);return;\}/,'nor when it comes after the version has gone');
assert.match(approvedViewer,/catch\(error\)\{made\?\.dispose\(\);console\.warn\('ACS staging skipped:'/,'a staging fault leaves the rooms as the file draws them');
assert.match(approvedViewer,/scene\.add\(staging\.group\);/,'added to the scene beside the model');
assert.ok(!/meshes\.push\([^)]*stag|groups\.set\([^)]*stag|obstacles\.push\([^)]*stag/.test(approvedViewer),'never to the approved meshes (selected, counted, hashed, exported)');
assert.match(approvedViewer,/function tapAt\(event\)\{[\s\S]{0,300}const hit=ray\.intersectObjects\(meshes\.filter\(mesh=>mesh\.visible\),false\)/,'a tap chooses rooms and parts of the file only: the furniture never takes a tap');
assert.match(approvedViewer,/function dispose\(\)\{\n[^\n]*staging\?\.dispose\(\);staging=null;[\s\S]{0,900}releaseObject\(scene\)/,'released before the scene (the real pieces\' geometry is shared)');
assert.match(approvedViewer,/const furnitureButton=element\('button','أثاث \(للعرض\)',moreBody\);[^\n]*furnitureButton\.hidden=true;/,'«أثاث (للعرض)» beside «نباتات (للعرض)», offered once the rooms are furnished');
assert.match(approvedViewer,/'الأثاث المعروض للتوضيح فقط: ليس من النسخة المعتمدة ولا يدخل في ملفاتها ولا في التصدير\.'/,'and said to be no part of the approved version');
// (building: the same model, already asked for when the studio on the page was to show the version)
assert.match(workspace,/loadBuilding:\(\)=>(?:building\|\|)?approvedBuilding\(revisionId,revision,current\),/,'the workspace hands the viewer a way to the version\'s model');
assert.match(workspace,/await verifyArtifactDelivery\(data,bytes,'model',revision,null\);\n\s*if\(!current\(\)\)return null;/,'checked against its receipt, and dropped when the member has moved on');
assert.match(wiring,/scene\.add\(guestStaging\.group\)/,'staging is added to the scene, never to the model');
assert.match(wiring,/catch\(error\)\{console\.warn\('ACS staging skipped:'/,'a staging fault leaves the view as it was');
assert.match(wiring,/requestAnimationFrame\(\(\)=>requestAnimationFrame\(\(\)=>setTimeout\(idle,0\)\)\)/,'staging is built after the first frames, not before them');
assert.match(wiring,/dataset\.recovery==='pending'&&waited<6000/,'and not in the page\'s own opening work (with a bound, so it is never held for good)');
assert.match(wiring,/typeof window\.requestIdleCallback==='function'\)window\.requestIdleCallback\(run,\{timeout:1200\}\);else setTimeout\(run,160\)/,'it waits for an idle browser, with a fallback where that is not offered');
assert.match(wiring,/renderer\.compileAsync\(built\.staging\.group,camera,scene\)/,'its shaders are prepared before the frame that first draws it');
assert.match(wiring,/renderer\.extensions\?\.has\?\.\('KHR_parallel_shader_compile'\)\)ready=renderer\.compileAsync[^\n]*\n\s*else if\(typeof renderer\.compile==='function'\)renderer\.compile\(built\.staging\.group,camera,scene\)/,'without parallel compile they are prepared in place, with no warning logged');
assert.match(wiring,/if\(job!==stagingJob\)\{built\.staging\.dispose\(\);return;\}/,'a set prepared for a model that has gone is released, not shown');
assert.match(panel,/id="guestStaging"[^>]*aria-pressed="true"[^>]*hidden>إخفاء الأثاث</,'the visitor can hide the furniture');
assert.match(panel,/الأثاث والتشطيبات المعروضة للتوضيح فقط: ليست من التصميم ولا تدخل في ملفاته\./,'and is told it is not part of the design');
assert.match(panel,/state\?\.illustrative[\s\S]{0,40}'الأثاث والمعدات والرفوف المعروضة للتوضيح فقط: ليست من التصميم ولا تدخل في ملفاته، ولا تمثل سعة تخزين\.'/,'racks the design does not hold are said to be no measure of capacity');
assert.match(wiring,/illustrative:!!plan\.illustrative/,'the page is told when racks were added for show');
const plain=read('public/app/render/staging-plan.mjs');
assert.deepEqual([...plain.matchAll(/^import .* from '(.*)';$/gm)].map(m=>m[1]),['../generated/object-library.mjs','../core/object-kinds.mjs','../core/site-reading.mjs'],
  'it reads the one list of a plan\'s pieces, the one reading of its site, and nothing else');
assert.ok(!/\bdocument\.\w|\bwindow\.\w|\bTHREE\./m.test(plain),'the planner is plain data: no three.js, no page');
assert.ok(!/^(const|let|var) [^\n]*new THREE\./m.test(read('public/app/render/staging.mjs')),'loading the staging module builds no three.js object (pages with a stub three still load)');
console.log('PASS staging wiring: loaded for the visitor and by the 3D route (the approved model from its own model, after its first frames), added to the scene, hideable, disclosed');
