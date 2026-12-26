// «عرض سينمائي» (render/cinema.mjs), without a browser: where the shots stand and how they move.
//  - from the street the camera looks level, so walls stay upright, and holds the whole building;
//  - in a room it stands on free floor inside it, clear of the furniture, from start to end;
//  - the lens is longer than the free view's on a wide screen, and never past 74° on a phone;
//  - every building type has its shots: a villa's rooms, an apartment's, a warehouse's yard and aisle;
//  - a touch ends it, the page's own sun comes back, and no timer goes on after it.
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {cinemaShots,createCinema,GOLDEN,lensFor,levelFrame,roomShot,shotAt} from '../../public/app/render/cinema.mjs';
import {shadowOffset} from '../../public/app/render/studio-light.mjs';
import {apartmentSample} from '../../public/app/core/local-apartment.mjs';
import {footprint,stageBuilding} from '../../public/app/render/staging-plan.mjs';

const box=(...n)=>new THREE.Box3(new THREE.Vector3(...n.slice(0,3)),new THREE.Vector3(...n.slice(3)));
const SCREENS={phone:.5,tablet:1,desktop:1.6,wide:2.2};

// ---- the street: level, and whole ----
for(const[name,b]of Object.entries({villa:box(0,0,0,16,7,22),block:box(0,0,0,20,11,25),store:box(0,0,0,120,13,80)}))for(const[screen,aspect]of Object.entries(SCREENS)){
  const f=levelFrame(b,new THREE.Vector3(.7,0,-.7),1.7,30,aspect),camera=new THREE.PerspectiveCamera(30,aspect,.1,9000);
  assert.equal(f.position.y,f.target.y,`${name}/${screen}: the camera looks level`);
  camera.position.copy(f.position);camera.lookAt(f.target);camera.setViewOffset(1000*aspect,1000,0,-f.rise*1000,1000*aspect,1000);
  camera.updateMatrixWorld();camera.updateProjectionMatrix();
  for(const x of[b.min.x,b.max.x])for(const y of[b.min.y,b.max.y])for(const z of[b.min.z,b.max.z]){
    const p=new THREE.Vector3(x,y,z).project(camera);
    assert.ok(Math.abs(p.x)<=1.001&&Math.abs(p.y)<=1.001&&p.z<1,`${name}/${screen}: every corner is in the picture: ${p.toArray()}`);
  }
}

// ---- the lens ----
assert.ok(lensFor('room',1.6)<=46&&lensFor('outside',1.6)<=34);
for(const aspect of Object.values(SCREENS))assert.ok(lensFor('room',aspect)<=74&&lensFor('hall',aspect)<=74);

// ---- the rooms of the apartment sample, as it is furnished ----
const building=apartmentSample(),pieces=[];
// the standing pieces, as staging.mjs lists them for the page
for(const{room,items}of stageBuilding(building).rooms)for(const item of items){
  if(item.soft||item.wall||item.ceiling||!item.w||!item.d)continue;
  const[x0,z0,x1,z1]=footprint(item);
  pieces.push({floor:'F'+room.level,kind:item.kind,rot:item.rot||0,minX:room.x+x0,maxX:room.x+x1,minZ:room.z+z0,maxZ:room.z+z1,minY:room.y,maxY:room.y+(item.h||1)});
}
assert.ok(pieces.length>20,`the sample is furnished: ${pieces.length}`);
const whole=box(0,0,0,20,11,25);
for(const[screen,aspect]of Object.entries(SCREENS)){
  const shots=cinemaShots({building,box:whole,side:'N',pieces,aspect}),rooms=shots.filter(s=>s.name==='room');
  assert.equal(shots[0].name,'street');assert.equal(shots.at(-1).name,'above');
  assert.ok(rooms.length>=3,`${screen}: several rooms are visited: ${rooms.map(s=>s.room)}`);
  assert.equal(new Set(rooms.map(s=>s.floor+s.room)).size,rooms.length,`${screen}: no room twice`);
  for(const s of rooms){
    const level=building.levels.find(l=>'F'+l.index===s.floor),[x,z,w,d]=building.floors[level.template].rooms.find(r=>r.id===s.room).rect;
    for(const part of[0,.25,.5,.75,1]){
      const v=shotAt(s,part),p=v.position;
      assert.ok(p.x>x&&p.x<x+w&&p.z>z&&p.z<z+d,`${screen} ${s.room}: the camera stays in the room`);
      assert.ok(!pieces.some(q=>q.floor===s.floor&&q.maxY-q.minY>.25&&p.x>q.minX&&p.x<q.maxX&&p.z>q.minZ&&p.z<q.maxZ&&p.y>q.minY&&p.y<q.maxY),`${screen} ${s.room}: never inside a piece`);
      assert.equal(v.position.y,v.target.y,`${screen} ${s.room}: walls stay upright`);
      assert.ok(v.lens<=74);
    }
    assert.ok(s.from.position.distanceTo(s.to.position)<=1,`${screen} ${s.room}: a slow move`);
  }
}
assert.equal(roomShot({id:'wc',rect:[0,0,1.5,2]}),null,'no shot of a room too small to stand back in');
assert.equal(roomShot({id:'bad',rect:[0,0,NaN,4]}),null);

// ---- a warehouse: its yard and its aisle ----
const store={meta:{type:'warehouse'},floor_height:12,levels:[{index:0,template:'g',elevation:0}],floors:{g:{rooms:[{id:'office',role:'office',rect:[2,2,8,6]},{id:'hall',role:'storage',rect:[10,0,100,80]}]}}};
assert.deepEqual(cinemaShots({building:store,box:box(0,0,0,120,13,80),side:'S',warehouse:true}).map(s=>s.name),['yard','aisle','room','above']);

// ---- the tour: starts, is ended by a touch, and puts the page's sun back ----
{
  const views=[],suns=[],heard={},timers=new Set(),real=[globalThis.setTimeout,globalThis.clearTimeout];
  const node=()=>({classList:{on:new Set(),toggle(n,f){f?this.on.add(n):this.on.delete(n);}},setAttribute(){},append(){}});
  globalThis.document={createElement:node,getElementById:node,body:node()};
  globalThis.setTimeout=fn=>{const t={fn};timers.add(t);return t;};globalThis.clearTimeout=t=>timers.delete(t);
  try{
    const camera=new THREE.PerspectiveCamera(52,1.6,.1,5000),sunPosition={value:new THREE.Vector3(.4,.77,-.5).normalize()};let done=0;
    const tour=createCinema({camera,orbit:{target:new THREE.Vector3(),addEventListener:(n,f)=>{heard[n]=f;}},su:{sunPosition},setSun:(...a)=>suns.push(a),frame(){},done(){done++;},
      view:(...a)=>{views.push(a);return a[2]!==views.refused;},
      stage:()=>({building,box:whole,viewport:{width:1440,height:900,right:360,top:70,bottom:0},side:'N',pieces})});
    assert.equal(tour.start(),true);assert.ok(tour.active()&&tour.moving());assert.equal(GOLDEN.value,1);assert.equal(suns.length,1);
    tour.step(1000);const from=camera.position.clone();tour.step(4000);
    assert.ok(camera.position.distanceTo(from)>.1,'the camera moves');
    tour.step(99999);assert.equal(tour.inspect().phase,'hold');assert.equal(tour.moving(),false,'it rests, so the soft light can be drawn');
    const next=()=>{const[t]=timers;timers.delete(t);t.fn();};
    views.refused=tour.inspect().shots[1].room;   // a room the page cannot show is passed over
    next();assert.equal(tour.inspect().phase,'fade');next();
    assert.equal(tour.inspect().at,2,'on to the next shot that can be shown');assert.equal(views.at(-1)[0],'interior');
    heard.start();
    assert.ok(!tour.active()&&done===1&&timers.size===0,'a touch ends it, and nothing goes on');
    assert.equal(GOLDEN.value,0);
    const[elev,azi]=suns.at(-1),v=new THREE.Vector3().setFromSphericalCoords(1,(90-elev)*Math.PI/180,azi*Math.PI/180);
    assert.ok(v.distanceTo(sunPosition.value)<1e-6,"the page's own sun is back");
    assert.equal(camera.userData.guestBaseFov,52,'the free lens is remembered for the next view');

    // Audit 2026-12-25: a phone turned during the aisle shot left the 3D blank. That shot starts from
    // the page's own view, so the shots measured for the turned screen do not know its places.
    const lens=new THREE.PerspectiveCamera(52,.5,.1,5000),target=new THREE.Vector3(),drawn=[];let port={width:393,height:852,right:0,top:70,bottom:90};
    const walk=createCinema({camera:lens,orbit:{target,addEventListener(){}},su:{sunPosition},setSun(){},frame(){},done(){},
      view:(name,floor,room)=>{drawn.push(room);if(name==='interior'&&!room){lens.position.set(12,1.7,40);target.set(60,1.7,40);}},
      stage:()=>({building:store,box:box(0,0,0,120,13,80),viewport:port,side:'S',pieces:[],warehouse:true})});
    assert.ok(walk.start());
    for(let shot=0;shot<walk.inspect().shots.length;shot++){
      port={width:393,height:852,right:0,top:70,bottom:90};assert.ok(walk.show(shot,.4));
      const {name,room}=walk.inspect().shots[walk.inspect().at],shown=drawn.at(-1);
      for(const turned of [{width:852,height:393,right:0,top:60,bottom:0},{width:852,height:330,right:0,top:60,bottom:0}]){
        port=turned;walk.refit();const now=walk.inspect();
        assert.deepEqual([now.shots[now.at].name,now.shots[now.at].room],[name,room],'the tour goes on with the same shot: '+name);assert.equal(drawn.at(-1),shown);
        assert.ok([...lens.position.toArray(),...target.toArray(),lens.fov].every(Number.isFinite),name+' is still a picture');
        if(name==='aisle')assert.ok(lens.position.z===40&&lens.position.x>12,'the walk down the aisle keeps its line');
      }
    }
    walk.stop();
  }finally{[globalThis.setTimeout,globalThis.clearTimeout]=real;delete globalThis.document;}
}
// ---- a large roof under the low sun (night review 2026-12-24) ----
// Its shadow is read farther off the surface, by one and a half points of the shadow map, or the
// roof shades itself in rings; a villa's stays within a few centimetres, and never past 15 cm.
{
  const seen=(half,size)=>shadowOffset({camera:{left:-half,right:half},mapSize:{x:size}});
  assert.ok(seen(18,2048)>.02&&seen(18,2048)<.04,'a villa');
  assert.ok(seen(58,2048)>=58*2/2048*1.5&&seen(58,1024)===.15,'a factory');
  assert.equal(shadowOffset(null),0);assert.equal(shadowOffset({camera:{},mapSize:{x:1024}}),0);
}
console.log('PASS cinema: level, whole and slow; inside rooms on free floor; ended by a touch');
