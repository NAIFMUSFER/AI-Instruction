// «في التجول ما يطلع الدرج» (owner 2026-12-02), in Node: the rules a walker climbs a
// stair by (ui/approved-viewer.mjs). A tread is a floor to stand on; a riser above a
// step stops it, as does a flight or landing overhead; a stairwell's edge is a railing;
// a gap narrower than a stride is stepped over; a storey's ceiling opens over a stair
// rising through it and closes over one arriving from below; the approved file's stair
// parts are known by their stair extras or name. The browser walks are in
// test_walk_stairs_browser.cjs.
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {stairClear,footing,rectsMinus,trianglesMinus,approvedStairPart,designerCeilings,groundUnder,stairArrivals,STAIR_STEP,MAX_DROP,WALK_STEP_M,FOOT} from '../../public/app/ui/approved-viewer.mjs';

let checks=0;const ok=(value,message)=>{assert.ok(value,message);checks++;};
const box=(x0,y0,z0,x1,y1,z1)=>new THREE.Box3(new THREE.Vector3(x0,y0,z0),new THREE.Vector3(x1,y1,z1));
// A straight flight of 9 risers of 0.17 m and treads of 0.28 m from z = 1, 1 m wide at x 0..1.
const treads=Array.from({length:9},(_,k)=>box(0,k*.17,1+k*.28,1,(k+1)*.17,1+(k+1)*.28));

// 1. The limits: a riser is stepped, two are not; a stairwell is not walked off; every riser is met.
ok(STAIR_STEP>=.2&&STAIR_STEP<=.3,'a step takes one riser (15 to 19 cm) with room to spare, not a knee-high ledge: '+STAIR_STEP);
ok(MAX_DROP>=.5&&MAX_DROP<1.4,'a plinth or a sunken room is walked down; a landing\'s or stairwell\'s edge (1.4 m or more) is not: '+MAX_DROP);
ok(WALK_STEP_M<=.25-STAIR_STEP/3,'a move is shorter than a tread, so no riser is skipped: '+WALK_STEP_M);

// 2. Up the flight, riser by riser: from each tread the next one is clear, the one after the
//    next is not reached within a move, and the floor under the feet is the tread's top.
{
  const surfaces=treads.map(b=>({box:b,water:false})).concat([{box:box(-5,-.15,-5,5,0,0.999),water:false}]);
  let feet=0;
  for(let z=.5;z<=1+9*.28-.01;z+=WALK_STEP_M/2){
    ok(stairClear(.5,z,feet,treads,groundUnder(.5,z,feet,surfaces,-1).y),'a step up the flight at z '+z.toFixed(2)+' (feet '+feet.toFixed(2)+')');
    feet=groundUnder(.5,z,feet,surfaces,-1).y;
  }
  ok(Math.abs(feet-9*.17)<1e-9,'at the top tread: '+feet);
  // And back down, tread by tread.
  for(let z=1+9*.28-.01;z>.5;z-=WALK_STEP_M/2){ok(stairClear(.5,z,feet,treads,groundUnder(.5,z,feet,surfaces,-1).y),'a step down at z '+z.toFixed(2));feet=groundUnder(.5,z,feet,surfaces,-1).y;}
  ok(feet===0,'back on the floor');
}
// 3. The side of a flight stops a walker on the floor beside it; under a flight's high end
//    there is headroom, under its low end (below the head) there is not.
ok(!stairClear(1.05,1+5.5*.28,0,treads,0),'the side of the flight at its sixth tread is a wall to a walker on the floor');
ok(stairClear(1.2,1+5.5*.28,0,treads,0),'a step beside it, the floor is clear');
{
  const overhead=[box(0,1.6,0,1,1.76,.28),box(0,2.4,1,1,2.56,1.28)];
  ok(!stairClear(.5,.1,0,overhead,0),'a tread 1.6 m up is below the head: it stops a walker');
  ok(stairClear(.5,1.1,0,overhead,0),'a tread 2.4 m up is headroom');
}
// 4. A stairwell's edge is a railing: a walker on the landing (1.7 m) does not step off to the floor.
ok(!stairClear(.5,.5,1.7,[],0),'1.7 m down to the floor is not walked off');
ok(stairClear(.5,.5,.45,[],0),'a 45 cm plinth is walked off');
// 5. A gap narrower than a stride (the drawn opening past a flight's top riser) is stepped over.
{
  const at=(x,z)=>z<=0?3.2:z>=.29?3.03:0;   // the upper floor, the gap, the top tread
  ok(footing((x,z)=>at(x,z),0,.145,3.03)===3.2,'over a 29 cm gap the foot finds the floor beyond');
  ok(footing((x,z)=>at(x,z),0,.5,3.03)===3.03,'on the tread, the tread');
  ok(footing((x,z)=>z<0?3.2:0,0,FOOT+.05,3.2)===0,'a wider gap is a drop (stopped by the drop rule)');
  ok(footing(()=>null,0,0,1)===null,'no floor at all: null');
}
// 6. Ceilings: a rectangle less a stair's opening, and plan triangles less it, cover the same area.
{
  const area=rects=>rects.reduce((a,[x0,z0,x1,z1])=>a+(x1-x0)*(z1-z0),0);
  const rest=rectsMinus([[0,0,10,8]],[[3,2,5.4,6.6]]);
  ok(Math.abs(area(rest)-(80-2.4*4.6))<1e-9,'a ceiling less the stair opening: '+area(rest));
  ok(rest.every(([x0,z0,x1,z1])=>x1<=3||x0>=5.4||z1<=2||z0>=6.6),'and nothing over the opening');
  ok(rectsMinus([[0,0,1,1]],[[2,2,3,3]]).length===1,'an opening elsewhere leaves it whole');
  const tris=trianglesMinus([[0,0,0,8,10,8],[0,0,10,8,10,0]],[3,2,5.4,6.6]);
  const triArea=tris.reduce((a,t)=>a+Math.abs((t[2]-t[0])*(t[5]-t[1])-(t[4]-t[0])*(t[3]-t[1]))/2,0);
  ok(Math.abs(triArea-(80-2.4*4.6))<1e-6,'plan triangles less the opening: '+triArea);
  ok(tris.every(t=>{const cx=(t[0]+t[2]+t[4])/3,cz=(t[1]+t[3]+t[5])/3;return !(cx>3&&cx<5.4&&cz>2&&cz<6.6);}),'none over the opening');
}
// 7. A designer model's ceilings: open over the stair rising from the ground floor, closed over
//    it on the first floor (where the slab has its opening).
{
  const {mergeGeometries}=await import('three/addons/utils/BufferGeometryUtils.js');
  const slab=(x0,y0,z0,x1,y1,z1)=>new THREE.BoxGeometry(x1-x0,y1-y0,z1-z0).toNonIndexed().translate((x0+x1)/2,(y0+y1)/2,(z0+z1)/2);
  const ground=new THREE.Mesh(slab(0,-.2,0,10,0,8));ground.updateMatrixWorld();
  const first=new THREE.Mesh(mergeGeometries([slab(0,3,0,10,3.2,2),slab(0,3,6.6,10,3.2,8),slab(0,3,2,3,3.2,6.6),slab(5.4,3,2,10,3.2,6.6)]));first.updateMatrixWorld();
  const levels=[{floor:-.2,box:box(0,-.2,0,10,3.04,8)},{floor:3,box:box(0,3,0,10,6.2,8)}],stair=box(3,-.1,2,5.4,3.04,6.6);
  const [low,high]=designerCeilings([ground,first],levels,box(0,-.2,0,10,6.2,8),[stair]);
  const covers=(c,x,z)=>{for(let i=0;i<c.positions.length;i+=9){const t=[c.positions[i],c.positions[i+2],c.positions[i+6],c.positions[i+8],c.positions[i+3],c.positions[i+5]];
    const d=(ax,az,bx,bz)=>(x-bx)*(az-bz)-(ax-bx)*(z-bz),d1=d(t[0],t[1],t[2],t[3]),d2=d(t[2],t[3],t[4],t[5]),d3=d(t[4],t[5],t[0],t[1]);
    if(!((d1<0||d2<0||d3<0)&&(d1>0||d2>0||d3>0)))return true;}return false;};
  ok(!covers(low,4,4)&&covers(low,8,4)&&covers(low,1,1),'the ground floor\'s ceiling is open over the stair only');
  ok(low.inside(4,4),'and is shown to a walker on the stair');
  ok(covers(high,4,4)&&covers(high,8,4),'the first floor\'s ceiling is closed over the stairwell below');
  const [plain]=designerCeilings([ground,first],levels,box(0,-.2,0,10,6.2,8));
  ok(covers(plain,4,4),'without a stair the ceiling is whole (as before)');
}
// 8. The approved file's stair parts: by the compiler's stair extras, or an object named a stair.
ok(approvedStairPart('OBJ|F0|stair_1_l0|stair_room|flight_a_01',{acs_stair_room:{component_id:'flight_a_01'}}),'a stair room\'s tread');
ok(approvedStairPart('OBJ|F0|stairs_a|stairs_core_a_0_1|f1_t01',{acs_stair:{role:'tread'}}),'a stair object\'s tread');
ok(approvedStairPart('OBJ|F1|hall|درج0',null)&&approvedStairPart('OBJ|F0|hall|stairs1000',undefined),'an object named a stair');
ok(!approvedStairPart('OBJ|F0|level_0_stair_ne|box0',{acs_object_source:{element_id:'flight_1'}}),'a plain box in a stair room is not a tread');
ok(!approvedStairPart('WALL|F0|stair_1_l0|wN_seg0',{})&&!approvedStairPart('FLOOR|F1|slab|4',{}),'walls and slabs are not stair parts');

// 9. Owner 2026-12-10 (IMG_7902): «في الدرج طلعت بالتجول ما اقدر ادخل الدور الاول مافيه مسار».
//    A designer's model saved before the kit's version 2 has its whole stair room open in the
//    slab above: past the top tread, 1.28 m of stairwell before the floor. The viewer lays that
//    floor, one riser above the top tread, across the stairwell to its walls; where the floor
//    already meets the top tread, or a stride's gap is left (stepped over), it lays nothing.
{
  // A U stair of 19 risers of 0.17 m in a stair room 3 × 5 m (clear), climbing north up flight
  // one (x 0..1.5), a landing at the north end, then south up flight two (x 1.5..3).
  const each=.17,tread=.28,upper=19*each,pieces=[];
  for(let i=0;i<9;i++)pieces.push({y:(i+1)*each,rect:[0,4-(i+1)*tread,1.5,4-i*tread]});
  pieces.push({y:10*each,rect:[0,0,3,4-9*tread]});
  const after=4-9*tread;
  for(let j=0;j<8;j++)pieces.push({y:(11+j)*each,rect:[1.5,after+j*tread,3,after+(j+1)*tread]});
  const top=pieces.at(-1),inRoom=(x,z)=>x>0&&x<3&&z>0&&z<5;
  const walls=(x0,z0,x1,z1)=>[[0,'x'],[3,'x'],[0,'z'],[5,'z']].some(([at,axis])=>{const a=axis==='x'?x0:z0,b=axis==='x'?x1:z1;return (a-at)*(b-at)<0;});
  // Saved so: the whole room open; the floor one riser up beyond its walls.
  const opened=(x,z,from)=>from>upper&&!inRoom(x,z)?{y:upper}:{y:0};
  const [plate,...more]=stairArrivals(pieces,opened,walls);
  ok(plate&&!more.length,'one floor laid, at the top of flight two');
  ok(Math.abs(plate.y-top.y-each)<1e-9&&plate.y-top.y<=STAIR_STEP,'one riser above the top tread: '+(plate.y-top.y).toFixed(3));
  ok(Math.abs(plate.rect[1]-top.rect[3])<1e-9&&plate.rect[3]>5-.03&&plate.rect[3]<=5,'from the top tread to the room\'s far wall: '+plate.rect);
  ok(plate.rect[0]<.03&&plate.rect[0]>=0&&plate.rect[2]>3-.03&&plate.rect[2]<=3,'across the stairwell, wall to wall: '+plate.rect);
  for(const q of pieces){const under=q.rect[0]<plate.rect[2]&&q.rect[2]>plate.rect[0]&&q.rect[1]<plate.rect[3]&&q.rect[3]>plate.rect[1];
    if(under)ok(plate.y-.15-q.y>=2,'head room over the tread under it ('+q.y.toFixed(2)+' m)');}
  // As the kit draws it now (acs_designer_draw 2): the slab opens over the flights and the landing.
  const openings=[[0,after,1.5,4],[1.5,after,3,top.rect[3]],[0,0,3,after]];
  const kit2=(x,z,from)=>from>upper&&!openings.some(([a,b,c,d])=>x>a&&x<c&&z>b&&z<d)?{y:upper}:{y:0};
  ok(stairArrivals(pieces,kit2,walls).length===0,'a stair that arrives on its floor gets nothing');
  // ACS's approved opening runs 29 cm past the top riser: a stride's gap, stepped over (footing).
  const gap=(x,z,from)=>from>upper&&!(x>0&&x<3&&z>0&&z<top.rect[3]+.29)?{y:upper}:{y:0};
  ok(stairArrivals(pieces,gap,walls).length===0,'a gap narrower than a stride gets nothing');
}

// 28 December 2026: the last steps of a stair are shown with the storey they come up to (core/stair-parts.mjs).
{
  const {ARRIVING_M,STAIR_STONE,arrivingParts}=await import('../../public/app/core/stair-parts.mjs');
  const step=(level,room,top)=>({item:level+room+top,level,room,top}),flight=(level,room,from,to,n=16)=>Array.from({length:n},(_,i)=>step(level,room,from+(to-from)*(i+1)/(n+1)));
  const storeys=[[0,0],[1,3.2],[2,6.4],[3,9.6]];
  const parts=[...flight(0,'stair',0,3.2),...flight(1,'stair',3.2,6.4),...flight(0,'steps',0,.9,5)],rises=arrivingParts(parts,storeys);
  const to=index=>parts.filter(p=>rises.get(p.item)===index);
  ok(to(1).length===6&&to(1).every(p=>p.level===0&&p.room==='stair'&&p.top>=3.2-ARRIVING_M),'the last steps up to the first storey');
  ok(to(2).length===6&&to(2).every(p=>p.level===1),'and to the second');
  ok(!to(0).length&&!to(3).length,'the street storey and the roof no stair reaches have none');
  ok(!parts.some(p=>p.room==='steps'&&rises.has(p.item)),'a few steps inside a storey reach no other');
  ok([...arrivingParts(flight(0,'long',0,6.4,34),storeys).values()].every(v=>v===2),'a stair past a storey counts for the one it reaches');
  ok([...arrivingParts(flight(-1,'down',-3.5,0),[[-1,-3.5],[0,0]]).values()].length===6,'and one out of a basement');
  ok(arrivingParts([],storeys).size===0&&arrivingParts(parts,[]).size===0,'nothing drawn, or no storey known');
  // A part of the stair itself, not a thing named after it (independent check, 28 December 2026).
  const {stairPart}=await import('../../public/app/core/stair-parts.mjs');
  for(const name of ['OBJ|F0|r|stair_room|flight_a_01','OBJ|F0|r|core_a|f1_t01','OBJ|F0|r|core_a|mid_landing','OBJ|F1|hall|درج0','OBJ|F0|hall|stairs1000','OBJ|F0|h|السلم الرئيسي0','OBJ|F0|h|Main Stairs1000','FURN|F0|h|stairs3'])
    ok(stairPart(name),name+' is a stair');
  for(const name of ['OBJ|F0|h|خزانة تحت الدرج0','OBJ|F0|h|عمود بجانب الدرج0','OBJ|F0|h|درابزين الدرج0','OBJ|F0|h|خزانة بثلاثة أدراج ودرج0','OBJ|F0|h|سلمان0','OBJ|F0|h|understair cupboard0','WALL|F0|stair_1|wN_seg0','OBJ|F0|level_0_stair_ne|box0'])
    ok(!stairPart(name),name+' only names one');
  ok(stairPart('OBJ|F0|r|x0',{acs_stair:{role:'tread'}})&&stairPart('OBJ|F0|r|x0',{acs_stair_room:{}}),'or as the file marks it');
  const viewer=await import('node:fs').then(fs=>fs.readFileSync(new URL('../../public/app/core/viewer.js',import.meta.url),'utf8'));
  ok(viewer.includes("const STAIR_STONE='"+STAIR_STONE+"'"),'one stone for the stairs of a model drawn here and of the server\'s file');
}

// 28 December 2026 («الدرج عند المشي في المجسم غير موجود»): where the walk's «الدرج» puts the walker.
{
  const {stairStand,walkedStair}=await import('../../public/app/core/stair-parts.mjs');
  // the components of a stair whose id names none (its treads were walls to the walker), and a table's leg
  ok(walkedStair('OBJ|F0|core|st_reply|f1_t01')&&walkedStair('OBJ|F0|core|st_reply|mid_landing')&&!walkedStair('OBJ|F0|hall|table|leg'),'a stair is walked by its parts');
  const box=(x0,z0,x1,z1,top)=>({min:{x:x0,y:top-.17,z:z0},max:{x:x1,y:top,z:z1}}),near=(a,b)=>Math.abs(a-b)<1e-9;
  // a flight 1.2 m wide of ten 28 cm treads that rises toward +z, a half landing and its thin rail
  const south=[...Array.from({length:10},(_,i)=>box(4,2+i*.28,5.2,2+(i+1)*.28,.17*(i+1))),box(4,4.8,7,6,1.87),box(5.2,2,5.26,4.8,2.8)];
  const turned=(b,k)=>k===0?b:turned({min:{x:-b.max.z,y:b.min.y,z:b.min.x},max:{x:-b.min.z,y:b.max.y,z:b.max.x}},k-1);
  for(const [k,yaw,[x,z]] of [[0,Math.PI,[4.6,1.1]],[1,Math.PI/2,[-1.1,4.6]],[2,0,[-4.6,-1.1]],[3,-Math.PI/2,[1.1,-4.6]]]){
    const at=stairStand(south.map(b=>turned(b,k)),()=>true);
    ok(near(at.x,x)&&near(at.z,z),'90 cm before the first tread, on its middle: '+JSON.stringify(at));
    ok(Math.abs(Math.sin(at.yaw-yaw))<1e-9&&Math.cos(at.yaw-yaw)>0,'looking up the flight: '+at.yaw);
  }
  // a door 65 cm before the flight: as near as a person fits; a flight that starts on a wall: nowhere
  ok(near(stairStand(south,(x,z)=>z>1.35).z,1.4),'closer where a wall stands before the flight');
  // a wall between him and the first tread, with room behind it: never behind the wall
  ok(near(stairStand(south,(x,z)=>Math.abs(z-1.3)>.12).z,1.5),'on the stair\'s own side of a wall');
  ok(stairStand(south,(x,z)=>Math.abs(z-1.75)>.12)===null,'a wall on the first tread: nowhere, not behind it');
  ok(stairStand(south,()=>false)===null,'no room for a person: nowhere');
  // the floor stops 15 cm short of the step but for a strip along one side of it (29 Dec 2026: the button
  // left a storey whose stair is climbed from there): beside the middle, still looking up the flight
  for(const [k,side] of [[0,4.15],[2,-4.15]]){const strip=(x,z)=>Math.abs(x-side)<.04||Math.abs(z)<1.85,at=stairStand(south.map(b=>turned(b,k)),()=>true,false,strip);
    ok(near(at.x,side)&&near(Math.abs(at.z),1.1)&&Math.abs(Math.sin(at.yaw-(k?0:Math.PI)))<1e-9,'on the strip before the step: '+JSON.stringify(at));}
  ok(stairStand([box(0,0,1,.28,.17)],()=>true)===null&&stairStand([],()=>true)===null,'one tread is no stair');
  // its last steps, seen from the storey they come up to: past the top one, looking back down
  // a gap in the floor before the first step stops the walk, so he is not put behind it
  ok(near(stairStand(south.slice(6,10),()=>true,true,(x,z)=>Math.abs(z-5.55)>.05).z,4.8+.6),'on the stair\'s own side of a gap');
  const last=south.slice(6,10),head=stairStand(last,()=>true,true);
  ok(near(head.x,4.6)&&near(head.z,4.8+.9)&&near(head.yaw,0),'at the head, looking down the flight: '+JSON.stringify(head));
  ok(stairStand(last,()=>true,true,()=>true,(x,z)=>!(near(x,4.6)&&near(z,4.38)))===null,'a floor over the next step down (a basement\'s stair under the plot\'s ground): not there');
}

// 29 December 2026: the ground under the building is open over a stair up from the basement, and only there.
{
  const {closeGround,groundOpenings,openGround,stairwells}=await import('../../public/app/core/stair-parts.mjs');
  const box=(x0,z0,x1,z1,y0,y1)=>({min:{x:x0,y:y0,z:z0},max:{x:x1,y:y1,z:z1}});
  const stair=(level,room,x,z,from)=>Array.from({length:18},(_,i)=>({level,room,box:box(x,z+i*.28,x+1.2,z+(i+1)*.28,from+i*.18,from+(i+1)*.18)}));
  const open=groundOpenings([...stair(-1,'b_stair',10,4,-3.4),...stair(0,'g_stair',10,4,0),...stair(-2,'low',20,4,-6.8)],-.135);
  ok(open.length===1&&open[0].every((v,i)=>Math.abs(v-[10,4,11.2,9.04][i])<1e-9),'the basement\'s stair opens it; the one over it and a lower basement\'s do not: '+JSON.stringify(open));
  const area=g=>{const p=g.attributes.position.array,ix=g.index.array;let sum=0;for(let i=0;i<Math.min(ix.length,g.drawRange.count);i+=3){const [a,b,c]=[0,1,2].map(k=>[p[ix[i+k]*3],p[ix[i+k]*3+1]]),v=((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))/2;ok(v>-1e-9,'no triangle is turned over');sum+=v;}return sum;};
  const rects=[[10,4,11.2,9.04],[13,6,16,7],[11,8,14,12]];   // the third laps over both
  const lapped=.2*1.04+0,union=1.2*5.04+3+12-lapped;
  for(const [size,cells] of [[90,1],[600,15]]){
    const ground=new THREE.PlaneGeometry(size,size,cells,cells);
    ok(openGround(ground,[],20.3,7.7)===ground&&ground.index.count===cells*cells*6,'nothing to open: the same ground');
    openGround(ground,rects,20.3,7.7);
    ok(Math.abs(size*size-area(ground)-union)<.02,'what is open is the rectangles, no more: '+(size*size-area(ground))+' of '+union);
    // laid flat at (20.3, 7.7) as the page lays it, a ray from above meets the ground beside a stair and not over it
    const laid=new THREE.Mesh(ground,new THREE.MeshBasicMaterial());laid.rotation.x=-Math.PI/2;laid.position.set(20.3,-.135,7.7);laid.updateMatrixWorld(true);
    const hits=(x,z)=>new THREE.Raycaster(new THREE.Vector3(x,2,z),new THREE.Vector3(0,-1,0)).intersectObject(laid).length;
    for(const [x,z] of [[10.6,4.1],[11.1,8.9],[15.9,6.5],[12.5,11.9]])ok(hits(x,z)===0,'open at '+[x,z]);
    for(const [x,z] of [[9.95,6],[11.25,5],[16.05,6.5],[12.5,12.05],[-12,-9]])ok(hits(x,z)>0,'whole at '+[x,z]);
    const p=ground.attributes.position.array,uv=ground.attributes.uv.array;
    ok(p.every((_,i)=>i%3||Math.abs(uv[i/3*2]-(p[i]/size+.5))<1e-6),'the paving lies on it as before');
    closeGround(ground,true);ok(Math.abs(size*size-area(ground))<.02&&hits(10.6,4.1)>0,'closed again, it is whole: '+area(ground));
    closeGround(ground,false);ok(hits(10.6,4.1)===0,'and open again');
  }
  // One storey shown alone hides the basement: over the ground the page's ground and the file's plot are closed
  // again (they showed the sky beside the building), and the ground storey sees a floor under the last steps.
  const scene=new THREE.Scene(),plot=new THREE.BoxGeometry(8,.05,30),plain=new THREE.MeshBasicMaterial(),other=new THREE.MeshBasicMaterial();
  plot.translate(4,-.125,15);const plane=new THREE.Mesh(plot,plain),hole=[10,4,11.2,9.04];scene.add(plane);
  const page=new THREE.Mesh(new THREE.PlaneGeometry(90,90),plain);page.rotation.x=-Math.PI/2;page.position.set(20.3,-.185,7.7);scene.add(page);
  const wells=stairwells(THREE,{scene,ground:page,rects:[hole],plane});scene.updateMatrixWorld(true);
  const under=(x,z)=>new THREE.Raycaster(new THREE.Vector3(x,2,z),new THREE.Vector3(0,-1,0)).intersectObjects(scene.children,true).filter(h=>{for(let o=h.object;o;o=o.parent)if(!o.visible)return false;return true;})[0]?.point.y;
  const at=[[10.05,4.05],[10.6,6.5],[11.15,9]],is=y=>at.every(([x,z])=>{const h=under(x,z);return y===null?h===undefined:Math.abs(h-y)<1e-6;});
  ok(page.userData.open.length===1&&is(null),'every storey shown: open');
  wells.show(1);ok(is(-.1),'the first storey alone: closed at the plot\'s height: '+under(10.6,6.5));
  wells.show(0);ok(is(-.1-1.4),'the ground storey alone: a floor under the stair\'s last steps: '+under(10.6,6.5));
  wells.show(-1);ok(is(-.185),'the basement alone: the page\'s ground, which lies under it then, is whole');wells.show(3);ok(is(-.1),'the third storey alone: closed');
  const near=(a,b)=>Math.abs(a-b)<1e-5,lid=scene.getObjectByName('STAIRWELLS').children[0];plane.material=other;ok(lid.material===other,'the plot\'s surface, a changed one too');
  const p=lid.geometry.attributes.position,uv=lid.geometry.attributes.uv,n=lid.geometry.attributes.normal;
  for(let i=0;i<4;i++)ok(near(n.getY(i),1)&&near(uv.getX(i),p.getX(i)/8)&&near(uv.getY(i),1-p.getZ(i)/30),'its pattern carried on: '+[p.getX(i),p.getZ(i),uv.getX(i),uv.getY(i)]);
  wells.dispose();ok(!scene.getObjectByName('STAIRWELLS'),'gone with its model');
  stairwells(THREE,{scene,ground:new THREE.Mesh(new THREE.PlaneGeometry(9,9),plain),rects:[],plane}).show(1);   // a building with no basement
  ok(scene.getObjectByName('STAIRWELLS').children.length===0,'nothing to cover');
  // The second look of 29 December: a section, a page's ground far below, a basement counted as 0, a hidden plot.
  const lay=(y,storeys,planes=null)=>{
    const s=new THREE.Scene(),m=new THREE.MeshBasicMaterial({clippingPlanes:planes}),plot=new THREE.Mesh(new THREE.BoxGeometry(8,.05,30).translate(4,-.125,15),m),g=new THREE.Mesh(new THREE.PlaneGeometry(90,90),new THREE.MeshBasicMaterial());
    g.rotation.x=-Math.PI/2;g.position.set(20.3,y,7.7);s.add(plot,g);const w=stairwells(THREE,{scene:s,ground:g,rects:[hole],plane:plot,storeys});s.updateMatrixWorld(true);
    return {s,w,g,plot,whole:()=>new THREE.Raycaster(new THREE.Vector3(10.6,y+.01,6.5),new THREE.Vector3(0,-1,0)).intersectObject(g).length>0,seen:()=>s.getObjectByName('STAIRWELLS').children.map(o=>o.visible)};
  };
  const cutOpen=lay(-.185,[[-1,-3.5],[0,0],[1,3.4]]);
  for(const storey of [null,0]){cutOpen.w.show(storey);ok(!cutOpen.whole(),'open over the stair');cutOpen.w.show(storey,true);ok(cutOpen.whole(),'the building cut open: the page\'s ground is whole, for the basement under it is cut away');}
  const deep=lay(-3.835,[[-1,-3.8],[0,0],[1,3.4]]);
  for(const storey of [null,0,1,-1]){deep.w.show(storey);ok(deep.whole(),'a ground under the basement has no stair through it: '+storey);}
  ok(deep.g.userData.open.length===0,'and says so');deep.w.show(0);ok(String(deep.seen())==='false,true','the plot keeps its floor under the last steps');
  const lowered=lay(-.185,[[-1,-3.5],[0,0]]);lowered.g.userData.level=-.185;lowered.g.position.y=-3.7;
  ok(stairwells(THREE,{scene:lowered.s,ground:lowered.g,rects:[hole],plane:lowered.plot,storeys:[[0,0]]})&&lowered.g.userData.open.length===1,'one lowered under a basement being seen is still the ground beside the plot');
  const zero=lay(-.185,[[0,-3.5],[1,0],[2,3.4]]);ok(zero.w.street===1,'a basement counted as 0: the ground storey is 1');
  for(const [storey,want] of [[0,'false,false'],[1,'false,true'],[2,'true,false'],[null,'false,false']]){zero.w.show(storey);ok(String(zero.seen())===want,'storey '+storey+' of it: '+zero.seen());}
  const planes=[new THREE.Plane(new THREE.Vector3(-1,0,0),1e6)],dressed=lay(-.185,[[0,0]],planes),[cover,pit]=dressed.s.getObjectByName('STAIRWELLS').children;
  ok(cover.material.clippingPlanes===planes&&pit.material.clippingPlanes===planes,'a section cuts both with the plot, planes added later too');
  dressed.plot.layers.set(3);ok(cover.layers.mask===8&&pit.layers.mask===8,'the plot\'s layer hidden: they go with it');
}

console.log('PASS: '+checks+' checks — a walker climbs a stair riser by riser, its sides and overhead flights stop it, its edges are railings, ceilings open over it.');
