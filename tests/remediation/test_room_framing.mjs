// Where a room is looked at from (render/room-framing.mjs), without a browser (owner, 2026-12-24:
// «اختيار موقع زاوية الكاميرا»):
//  - the eye stands on free floor inside the room, and the room's main piece is whole in the picture;
//  - no lamp fills the middle, no chair's back or wall fills the picture;
//  - a bed is seen from its foot or its side, never over its headboard; a sofa from its front;
//  - a room opened by its name takes the same choice; a porch, a rack aisle and an empty room keep theirs.
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {frameRoom,roomPlace,enterRoom} from '../../public/app/render/room-framing.mjs';
import {apartmentSample} from '../../public/app/core/local-apartment.mjs';
import {footprint,stageBuilding} from '../../public/app/render/staging-plan.mjs';

const PHONE={aspect:.56,lens:61},DESK={aspect:1.68,lens:50};
const piece=(kind,x,z,w,d,h,more={})=>({kind,minX:x,maxX:x+w,minZ:z,maxZ:z+d,minY:more.y||0,maxY:(more.y||0)+h,rot:more.rot,hang:more.hang});

// What the picture holds, as a camera sees it: each corner of a box, -1 to 1 across and up.
function seenIn(v,aspect,lens,b){
  const ux=Math.cos(v.heading),uz=Math.sin(v.heading),high=Math.tan(lens*Math.PI/360),out=[];
  for(const x of[b.minX,b.maxX])for(const y of[b.minY,b.maxY])for(const z of[b.minZ,b.maxZ]){
    const rx=x-v.x,rz=z-v.z,far=rx*ux+rz*uz;out.push(far>.05&&Math.abs((rz*ux-rx*uz)/far/(high*aspect))<=1&&Math.abs((y-v.eye)/far/high-2*v.rise)<=1);
  }
  return out.filter(Boolean).length/8;
}
const freeAt=(room,pieces,x,z)=>{const[a,b,w,d]=room.rect;return x>a&&x<a+w&&z>b&&z<b+d&&!pieces.some(p=>!p.hang&&p.maxY-p.minY>.25&&x>p.minX&&x<p.maxX&&z>p.minZ&&z<p.maxZ);};

// ---- a bed: from its foot or side, whole ----
{
  const room={rect:[0,0,4.2,4.6],windows:[{edge:'W',offset:2.3,width:1.6,height:1.4,sill:.9}],doors:[{edge:'S',offset:.7,width:.9}]};
  const bed=piece('bed',1.2,.05,1.8,2.1,.6,{rot:0}),pieces=[bed,piece('nightstand',.5,.05,.5,.45,.5),piece('nightstand',3.1,.05,.5,.45,.5),piece('wardrobe',3.55,2.6,.6,1.8,2.3)];
  for(const[name,screen]of Object.entries({phone:PHONE,desktop:DESK})){
    const v=frameRoom(room,{pieces,...screen});
    assert.ok(v&&v.main===bed,`${name}: the room is photographed for its bed`);
    assert.ok(freeAt(room,pieces,v.x,v.z),`${name}: the eye stands on free floor`);
    assert.ok(v.z>bed.minZ+1,`${name}: not from behind the headboard: ${v.z}`);
    assert.ok(seenIn(v,screen.aspect,v.lens,bed)>=.75,`${name}: the bed is in the picture: ${seenIn(v,screen.aspect,v.lens,bed)}`);
    assert.ok(v.eye>=1&&v.eye<=1.7&&v.lens<=screen.lens&&v.lens>=screen.lens*.8);
  }
}

// ---- a dining room: the table whole, the lamps over it out of the middle ----
{
  const room={rect:[0,0,5,4.6],windows:[{edge:'N',offset:2.5,width:2,height:1.5,sill:.8}],doors:[{edge:'W',offset:3.8,width:1}]};
  const table=piece('dining',1.6,1.7,1.9,1,.75,{rot:0}),lamps=[1.95,2.55,3.15].map(x=>piece('pendant',x-.17,2.03,.34,.34,.34,{y:1.62,hang:true}));
  const chairs=[1.75,2.4,3.05].flatMap(x=>[piece('chair',x-.2,1.2,.42,.45,.9,{rot:0}),piece('chair',x-.2,2.75,.42,.45,.9,{rot:Math.PI})]);
  const v=frameRoom(room,{pieces:[table,...chairs,...lamps],...PHONE});
  assert.equal(v.main,table);const topOnly={...table,minY:table.maxY};assert.ok(seenIn(v,PHONE.aspect,v.lens,topOnly)>=.75,`the table's top is in the picture of an upright phone: ${seenIn(v,PHONE.aspect,v.lens,topOnly)}`);
  const centre=lamps.filter(p=>{const x=(p.minX+p.maxX)/2-v.x,z=(p.minZ+p.maxZ)/2-v.z,ux=Math.cos(v.heading),uz=Math.sin(v.heading),far=x*ux+z*uz,t=Math.tan(v.lens*Math.PI/360);
    return far>0&&Math.abs((z*ux-x*uz)/far/t/PHONE.aspect)<.5&&Math.abs((1.79-v.eye)/far/t-2*v.rise)<.3;});
  assert.ok(centre.length<3,`three lamps do not fill the middle: ${centre.length}`);
}

// ---- every furnished room of the sample, on a phone and on a desktop ----
const building=apartmentSample(),pieces=[];
for(const{room,items}of stageBuilding(building).rooms)for(const item of items){
  if(item.soft||item.wall||item.ceiling||!item.w||!item.d)continue;
  const[x0,z0,x1,z1]=footprint(item);
  pieces.push({floor:'F'+room.level,kind:item.kind,rot:item.rot||0,minX:room.x+x0,maxX:room.x+x1,minZ:room.z+z0,maxZ:room.z+z1,minY:room.y,maxY:room.y+(item.h||1)});
}
const rooms=building.floors[building.levels[0].template].rooms,blocked=(x,z,floor)=>pieces.some(c=>c.floor===floor&&x>c.minX-.3&&x<c.maxX+.3&&z>c.minZ-.3&&z<c.maxZ+.3);
let placed=0;
for(const id of['west_majlis','west_living','west_dining','west_bed2','west_kitchen'])for(const screen of[PHONE,DESK]){
  const room=rooms.find(r=>r.id===id),own=pieces.filter(p=>p.floor==='F0');
  const focus={source:'F0|'+id,position:new THREE.Vector3(1,2,3),target:new THREE.Vector3(4,5,6),seen:9};
  assert.equal(enterRoom(focus,building,{pieces,blocked,...screen}),focus);
  assert.ok(freeAt(room,own,focus.position.x,focus.position.z),`${id}: it is entered on free floor`);
  const way=focus.target.clone().sub(focus.position),flat=Math.hypot(way.x,way.z);
  assert.ok(flat>=1.6&&way.y<0&&-way.y/flat<.35,`${id}: the eye looks a little downward: ${way.toArray()}`);
  assert.ok(focus.seen>=.6,`${id}: nothing stands close before the lens: ${focus.seen}`);placed++;
}
assert.equal(placed,10);

// ---- the places that keep the choice they had ----
const kept=(focus,b=building,more={})=>{const f={position:new THREE.Vector3(1,2,3),target:new THREE.Vector3(4,5,6),seen:9,...focus};enterRoom(f,b,{pieces,blocked,...PHONE,...more});assert.deepEqual([f.position.toArray(),f.target.toArray(),f.seen],[[1,2,3],[4,5,6],9]);};
kept({source:'F0|west_living',approach:true});             // before an entrance
kept({source:'F0|no_such_room'});kept({source:'F7|west_living'});kept({source:'aisle'});
kept({source:'F0|west_living'},building,{pieces:[]});       // an empty room
kept({source:'F0|west_living'},null);
kept({source:'F0|west_living'},building,{blocked:()=>true}); // where the page says nobody can stand
assert.equal(roomPlace({rect:[0,0,1.5,3]},{pieces:[piece('sofa',.1,.1,1,.8,.8)]}),null,'a room too small to stand back in');
assert.equal(roomPlace({rect:[0,0,NaN,3]}),null);assert.equal(roomPlace(null),null);
console.log('PASS room framing: beds, tables, every room of the sample, and the places that keep theirs');
