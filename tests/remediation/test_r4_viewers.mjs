// Launch round 4: the signed-in viewers' rules, without a browser (the browser checks are in
// test_r4_viewers_browser.cjs). Run from the repository root, so that `three` resolves.
//   L4-5  one pace and one Esc for the three walks (ui/walk-rules.mjs);
//   L3-9  the designer's walk keeps its eye back from walls and tall pieces, as the approved one;
//   Room tap: the room under a tap, and the card's lines, the visitor's (roomCardLines);
//   L4-4  an interior view stands in its room, clear of walls and pieces (roomViewpoint).
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {WALK_SPEED,WALK_LATE_MS,eventTime,fingerId,walkEscape,walkFinger,walkTrail} from '../../public/app/ui/walk-rules.mjs';
import {guestRoomFacts} from '../../public/app/ui/guest-floor-plan.mjs';
import {roomCardLines,clearRoomSize} from '../../public/app/core/room-dimensions.mjs';
import {roomAtTap,roomViewpoint,VIEW_CLEAR,SIDE_SPREAD,SIDE_OPEN,keepSight,WALK_SIGHT} from '../../public/app/ui/approved-viewer.mjs';

const source=path=>readFileSync(new URL('../../public/app/'+path,import.meta.url),'utf8');
let passed=0;const pass=label=>{passed++;console.log('PASS '+label);};

// ---- L4-5: one pace, one Esc.
{
  assert.equal(WALK_SPEED,1.6);
  const doc=open=>({querySelector:selector=>open&&selector.includes(open)?{}:null});
  const key=(extra={})=>({key:'Escape',defaultPrevented:false,target:{closest:()=>null},...extra});
  assert.equal(walkEscape(key(),doc(null)),true,'Esc leaves a walk');
  assert.equal(walkEscape({...key(),key:'w'},doc(null)),false);
  assert.equal(walkEscape(key({defaultPrevented:true}),doc(null)),false,'an Esc already taken does not');
  assert.equal(walkEscape(key({target:{closest:selector=>selector.includes('input')?{}:null}}),doc(null)),false,'nor one typed in a field');
  for(const open of ['dialog[open]','#guestRoomCard','.cw-room-card'])assert.equal(walkEscape(key(),doc(open)),false,'Esc closes '+open+' first');
  const viewer=source('ui/approved-viewer.mjs'),visitor=source('ui/workspace-ui-wiring.js');
  // The approved model's walk and the designer's: the walker's pace, and Esc by the shared rule.
  assert.match(viewer,/function createWalker\(\{[^)]*speed=WALK_SPEED,/);
  assert.match(viewer,/if\(exit&&walkEscape\(event\)\)\{event\.preventDefault\(\);exit\(\);return;\}/);
  assert.match(viewer,/walker=createWalker\(\{camera,stage,canvas,start,yaw,speed:WALK_SPEED,/,'the approved walk walks at WALK_SPEED');
  assert.match(viewer,/eyeHeight=1\.6,speed=WALK_SPEED;/,'the designer\'s walk walks at WALK_SPEED, not 2 m/s');
  assert.match(viewer,/sight:eyeSight,exit:\(\)=>stopWalk\(\)/,'the designer\'s walk keeps its eye back (L3-9) and leaves on Esc');
  assert.ok(!/extent\/25,1\.6,4|Math\.max\(2,Math\.min\(8,extent\/60\)\)/.test(viewer),'no walk pace grows with the model');
  // The visitor's tour.
  assert.match(visitor,/import \{ WALK_SPEED, walkEscape(?:, \w+)* \} from '\.\/walk-rules\.mjs';/);
  assert.match(visitor,/speed:WALK_SPEED/);
  assert.match(visitor,/if\(!walkState\.active\|\|!walkEscape\(e\)\)return;/);
  // Each control of the phone's walk follows its own finger; the mouse is one more.
  const one={identifier:0,clientX:1},two={identifier:7,clientX:2},mouse={clientX:3};
  assert.equal(walkFinger({changedTouches:[one,two]}),one);assert.equal(walkFinger({changedTouches:[one,two]},7),two);
  assert.equal(walkFinger({changedTouches:[one]},7),null,'an event about another finger is not this one\'s');
  assert.equal(walkFinger(mouse),mouse);assert.equal(walkFinger(mouse,fingerId(mouse)),mouse);assert.equal(walkFinger(mouse,fingerId(one)),null);
  assert.deepEqual([one,two,mouse].map(fingerId),[0,7,-1]);assert.equal(walkFinger(null),null);
  pass('L4-5: the three walks walk at 1.6 m/s and leave on Esc by one rule; a dialog or a room card takes Esc first');
}

// ---- L3-9: the designer's eye stops WALK_SIGHT short of a wall straight ahead.
{
  // A wall across z = 0, the walker walking towards it (-z) from z = 3; what is ahead at eye height.
  const ahead=(feet,dx,dz,far)=>dz<0?Math.min(far,feet.z/-dz):far;
  let feet={x:0,y:0,z:3};
  for(let k=0;k<80;k++){const to={x:feet.x,z:feet.z-.05},kept=keepSight(feet,to,0,ahead);feet={x:kept.x,y:0,z:kept.z};}
  assert.ok(Math.abs(feet.z-WALK_SIGHT)<1e-9&&WALK_SIGHT>=.6,'stopped '+feet.z+' m from the wall');
  pass('L3-9: walking into a wall, the eye stops WALK_SIGHT (0.6 m) from it');
}

// ---- Room tap: the room under a tap, the card's lines.
{
  // Two rooms side by side, the wall line at x = 4.
  const rooms=[{x:0,z:0,w:4,d:3,id:'a'},{x:4,z:0,w:3,d:3,id:'b'}];
  assert.equal(roomAtTap(rooms,{x:2,z:1},[0,0]).id,'a','a tap on the floor of a');
  assert.equal(roomAtTap(rooms,{x:4,z:1},[-1,0]).id,'a','a tap on the shared wall from a: a');
  assert.equal(roomAtTap(rooms,{x:4,z:1},[1,0]).id,'b','from b: b');
  assert.equal(roomAtTap(rooms,{x:7.1,z:1},[1,0]).id,'b','an outside wall from the street: the room behind it');
  assert.equal(roomAtTap(rooms,{x:12,z:1},[1,0]),null,'the garden: no room');
  assert.equal(roomAtTap([{x:0,z:0,w:10,d:10,id:'hall'},{x:2,z:2,w:2,d:2,id:'office'}],{x:3,z:3},[0,0]).id,'office','the smaller room inside a hall');
  // The visitor's lines: the clear size between the wall faces, its basis, the area (two decimals at most).
  assert.deepEqual(roomCardLines(5.95,5.7,[5.75,5.5]),{area:'31.63 م²',size:'5.75 × 5.5 م',basis:'صافية بين أوجه الجدران؛ على محاور الجدران 5.95 × 5.7 م.'});
  assert.deepEqual(roomCardLines(3,4,null),{area:'12 م²',size:'3 × 4 م',basis:'مقاسة على مستطيل الفراغ.'});
  // The designer's model has no server sizes: the visitor's own clear size of its building.json.
  const building={wall_t:.2,floors:{f:{rooms:[{id:'a',rect:[0,0,4,3],walls:['N','S','E','W']},{id:'b',rect:[4,0,3,3],walls:['N','S','E','W']}]}}};
  const clear=clearRoomSize(building.floors.f.rooms[0],building.floors.f.rooms,building);
  assert.deepEqual(clear.map(v=>+v.toFixed(3)),[3.8,2.8]);
  const card=guestRoomFacts({exportModel:()=>({...building,levels:[{index:0,template:'f'}]})},0,'a');
  assert.deepEqual({area:card.area,size:card.size,basis:card.basis},roomCardLines(4,3,clear));
  assert.deepEqual(card.rectangle,roomCardLines(4,3),'the inspector also retains the centreline rectangle');
  pass('room tap: the room under a tap (the tapper\'s side of a wall, the room behind an outside wall), and the visitor\'s card lines');
}

// ---- L4-4: an interior view stands in its room.
{
  const room={x:9.1,z:9.5,w:6.2,d:5.2},floor=3.2;
  // What is ahead at eye height: the room's walls (their faces 0.1 m inside the plan lines) and the pieces.
  const pieceAhead=(pieces,x,z,dx,dz)=>{let best=Infinity;for(const c of pieces){let near=0,far=Infinity;for(const [p,d,lo,hi]of [[x,dx,c.minX,c.maxX],[z,dz,c.minZ,c.maxZ]]){if(Math.abs(d)<1e-12){if(p<lo||p>hi)near=Infinity;continue;}const a=(lo-p)/d,b=(hi-p)/d;near=Math.max(near,Math.min(a,b));far=Math.min(far,Math.max(a,b));}if(near<=far&&near>=0)best=Math.min(best,near);}return best;};
  const walls=(x,z,dx,dz)=>Math.min(dx>0?(room.x+room.w-.1-x)/dx:dx<0?(room.x+.1-x)/dx:Infinity,dz>0?(room.z+room.d-.1-z)/dz:dz<0?(room.z+.1-z)/dz:Infinity);
  const ahead=pieces=>(x,z,dx,dz,far)=>Math.min(far,walls(x,z,dx,dz),pieceAhead(pieces,x,z,dx,dz));
  const within=(view,inset)=>view.eye.x>=room.x+inset-1e-9&&view.eye.x<=room.x+room.w-inset+1e-9&&view.eye.z>=room.z+inset-1e-9&&view.eye.z<=room.z+room.d-inset+1e-9;
  // «الصالة» of the fixture: 0.25 m inside the north wall line, facing it.
  let view=roomViewpoint(room,{x:12.2,y:4.8,z:9.75},{x:0,y:0,z:-1},{ahead:ahead([]),floor});
  assert.equal(view.moved,true);assert.ok(within(view,VIEW_CLEAR),'in the room, 0.6 m from its walls: '+JSON.stringify(view.eye));
  assert.ok(Math.abs(view.eye.y-(floor+1.6))<1e-9,'at eye height');
  const flat=Math.hypot(view.look.x,view.look.z);
  assert.ok(walls(view.eye.x,view.eye.z,view.look.x/flat,view.look.z/flat)>4,'looking across the room');
  assert.ok(view.look.y<0&&view.look.y>-.2,'a little down, to 1.2 m at the far corner');
  // A camera that stands well: kept as the designer put it, height and heading.
  view=roomViewpoint(room,{x:10,y:4.9,z:14},{x:.8,y:-.1,z:-.6},{ahead:ahead([]),floor});
  assert.deepEqual(view,{eye:{x:10,y:4.9,z:14},look:{x:.8,y:-.1,z:-.6},moved:false});
  // A camera in a wardrobe (a piece at eye height): out of it, 0.6 m clear of it.
  const wardrobe={minX:9.2,maxX:11.2,minZ:13.9,maxZ:14.6};
  view=roomViewpoint(room,{x:10,y:4.8,z:14.2},{x:1,y:0,z:0},{ahead:ahead([wardrobe]),pieces:[wardrobe],floor});
  const gap=Math.hypot(Math.max(wardrobe.minX-view.eye.x,0,view.eye.x-wardrobe.maxX),Math.max(wardrobe.minZ-view.eye.z,0,view.eye.z-wardrobe.maxZ));
  assert.ok(view.moved&&within(view,VIEW_CLEAR)&&gap>=VIEW_CLEAR-1e-9,'clear of the wardrobe: '+JSON.stringify(view.eye)+' '+gap);
  // A camera with a shelf a step ahead: moved to where the room is open ahead.
  const shelf={minX:11.8,maxX:12.6,minZ:11.4,maxZ:11.8};
  view=roomViewpoint(room,{x:12.2,y:4.8,z:12.3},{x:0,y:0,z:-1},{ahead:ahead([shelf]),pieces:[shelf],floor});
  const f2=Math.hypot(view.look.x,view.look.z);
  assert.ok(view.moved&&ahead([shelf])(view.eye.x,view.eye.z,view.look.x/f2,view.look.z/f2,9)>=2,'the room open ahead');
  // A small room (a bathroom 2 x 1.8): the clearance shrinks to fit, the eye stays inside.
  const bath={x:0,z:0,w:2,d:1.8};
  view=roomViewpoint(bath,{x:-.1,y:1.6,z:.9},{x:-1,y:0,z:0},{ahead:(x,z,dx,dz,far)=>far,floor:0});
  assert.ok(view.eye.x>0&&view.eye.x<2&&view.eye.z>0&&view.eye.z<1.8,'inside the bathroom: '+JSON.stringify(view.eye));
  // Final UI/UX audit FU-02: open straight ahead, but a wall end runs beside the eye (x = 11.9,
  // from the north wall to z = 12.6), 0.3 m to its side: half the lens was that wall. Moved.
  const fin=(x,z,dx,dz)=>{if(x<=11.9||dx>=0)return Infinity;const t=(11.9-x)/dx,hz=z+dz*t;return hz>=room.z&&hz<=12.6?t:Infinity;};
  const finAhead=(x,z,dx,dz,far)=>Math.min(far,walls(x,z,dx,dz),fin(x,z,dx,dz));
  view=roomViewpoint(room,{x:12.2,y:4.8,z:12.3},{x:0,y:0,z:-1},{ahead:finAhead,floor});
  assert.equal(view.moved,true,'a wall end beside the eye moves the view');
  const f3=Math.hypot(view.look.x,view.look.z),d3={x:view.look.x/f3,z:view.look.z/f3};
  for(const t of [0,SIDE_SPREAD,-SIDE_SPREAD]){const c=Math.cos(t),n=Math.sin(t);
    assert.ok(finAhead(view.eye.x,view.eye.z,d3.x*c-d3.z*n,d3.x*n+d3.z*c,9)>=SIDE_OPEN,'open across the lens at '+t+': '+JSON.stringify(view));}
  // The same camera with nothing beside it is kept.
  assert.equal(roomViewpoint(room,{x:12.2,y:4.8,z:12.3},{x:0,y:0,z:-1},{ahead:ahead([]),floor}).moved,false);
  pass('L4-4: an interior view in a wall, a piece or facing one stands in its room, clear of walls and pieces, the room ahead; a good one is kept');
}
{
  // CI 2026-12-24: a key let go at 0.7 s reached the page after a frame that had walked 2.4 s.
  let x=0;const trail=walkTrail(()=>x,(was,id)=>{x=was;assert.equal(id,'KeyW');}),walk=(from,to)=>{for(let at=from;at<to;at+=20){trail.mark(at);x+=.02;}};
  walk(1000,3400);
  const clock=trail.back(1700,3400,'KeyW');
  assert.equal(clock,1700,'the clock is back at the step the key went up in');
  assert.ok(Math.abs(x-.7)<1e-9,'and so is the walker: '+x);
  assert.equal(trail.back(1700,1700+WALK_LATE_MS,'KeyW'),1700+WALK_LATE_MS,'a release a frame behind changes nothing');
  assert.ok(Math.abs(x-.7)<1e-9);
  walk(1700,9000);assert.equal(trail.back(1800,9000,'KeyW'),9000,'nor one older than the steps kept');
  trail.clear();assert.equal(trail.back(100,9000,'KeyW'),9000,'nor one after the walk was stopped');
  // A frame that comes 11 s later walks its last 2 s only: the step before it is still known.
  x=0;walk(20000,20400);trail.mark(20400);x+=.02;walk(29400,31400);
  assert.equal(trail.back(20700,31400,'KeyW'),20400,'the clock is back before the long frame');
  assert.ok(Math.abs(x-.4)<1e-9,'and so is the walker: '+x);
  // The time a release happened is its own, also when the page read it 11 s later (CI 2026-12-24).
  const real=performance.now;performance.now=()=>41000;
  try{assert.equal(eventTime({timeStamp:29700}),29700);assert.equal(eventTime({timeStamp:40990}),40990);
    for(const event of [{timeStamp:1.8e12},{timeStamp:0},{},null])assert.equal(eventTime(event),41000,'a clock that is not the page\'s counts as now');}
  finally{performance.now=real;}
  pass('a release that comes late takes the walker back to the moment the key went up');
}
console.log('R4 VIEWER RULES: '+passed+' passed, 0 failed');
