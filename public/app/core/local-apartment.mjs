// Authored local residential scheme. Coordinates are metres, x east and z south.
// Classic wings are mirrored; the western core connects unequal flats. All floor/room
// instances, apertures, furniture and stairs are part of the exported model.
import { withDefaultStairs } from './stairs.mjs';
import { withContextDetails } from './context-details.mjs';
import { withDefaultRoof } from './roof.mjs';
import { apartmentDoorPairs } from './apartment-door-pairs.mjs';
import { confirmedFlats, localAccessRequest } from './brief-decisions.mjs';
import { preview as plotPreview, briefStreets, statedSetbacks, flatsWords, floorsWords } from './plot-rules.mjs';
import { dimensionMentions, NEGATION, NOT_NEEDED, flatRooms, flatsEachFloor, roomTotals, roomSizes, statedShapes, statedFeatures, ruledOutWords, floorsKept, briefLevelCap,
  levelCapQuestion, unclearItems, unclearQuestion, poolProvisionAt } from './brief-program.mjs';
import { CENTRELINE, clearRoomSize, fmt } from './room-dimensions.mjs';
import { roomMinimums } from '../generated/requirement-metrics.mjs';
import { A_LIFT, THING, asksBeyond, liftAsked, changeParts, changeWords, normalize, otherEntrance, splitChange, withChange, ITS_OWN, SIDE_THEN_USE, TAKES_IT, withoutElsewhere } from './written-change.mjs';
import { closedMessage, closedRequest, namedType } from './building-type.mjs';
import { besidesHomes, certain, saidParts } from './said-parts.mjs';
import { sampleKind } from './villa-sample.mjs';
export { apartmentDoorPairs };
// The setbacks a brief states: read in plot-rules.mjs, which the member page's plot rules share.
export { statedSetbacks };

const round = value => Math.round(value * 1000) / 1000;
const wallThickness=0.18;
const levelsAr = ['الأرضي', 'الأول', 'الثاني', 'الثالث', 'الرابع', 'الخامس'];
const opposite = { N: 'S', S: 'N', E: 'W', W: 'E' };

function unsupported(message,designer=false) {
  const error = new Error(message);
  error.code = 'LOCAL_APARTMENT_UNSUPPORTED';
  if(designer)error.designer=true;
  throw error;
}

function rectangle(id, name, role, rect, unit) {
  const room = {id, name, role, rect, wall_color: '#deccb0', floor_color: '#d6c3a7', doors: [], windows: []};
  if (unit) room.unit_id = unit;
  return room;
}

function sharedWall(a, b) {
  const [x,z,w,d] = a.rect, [bx,bz,bw,bd] = b.rect;
  const eq = (m,n) => Math.abs(m - n) < 0.002;
  if (eq(x+w,bx) || eq(x,bx+bw)) return [eq(x+w,bx) ? 'E':'W', Math.max(z,bz), Math.min(z+d,bz+bd), z, bz];
  if (eq(z+d,bz) || eq(z,bz+bd)) return [eq(z+d,bz) ? 'S':'N', Math.max(x,bx), Math.min(x+w,bx+bw), x, bx];
  throw new Error('LOCAL_APARTMENT_ROOMS_NOT_ADJACENT');
}

// Emit corresponding real cuts in both room shells at the same world position.
function connect(a,b,desired = 0.95, material = 'wood') {
  const [edge,start,end,fromA,fromB] = sharedWall(a,b);
  const width = round(Math.min(desired, end-start-0.24));
  if (width < 0.75) throw new Error('LOCAL_APARTMENT_DOOR_TOO_NARROW');
  // Round the shared centre once: rounding each room's offset separately left
  // the two leaves of one door up to 1 mm apart, which the access check rejects.
  const center = round((start+end)/2);
  const door = (room, other, side, origin) => ({
    id: room.id+'_to_'+other.id, edge: side, offset: round(center-origin), width, height: 2.18, material,
    acs_door_pair:{id:'door|'+[room.id,other.id].sort().join('|'),peer_room_id:other.id}
  });
  a.doors.push(door(a,b,edge,fromA));
  b.doors.push(door(b,a,opposite[edge],fromB));
}

function windowAt(room,edge,fraction,width,sill=0.76,height=1.78) {
  const span = room.rect[['N','S'].includes(edge) ? 2 : 3];
  const offset = fraction*span;
  room.windows.push({id:room.id+'_window_'+room.windows.length,edge,offset:round(offset),
    width:round(Math.min(width,2*Math.min(offset,span-offset)-0.28)),sill,height});
}

function object(room,kind,name,x,z,w,d,h,rot=0,y=0) {
  (room.objects ||= []).push({id:room.id+'_'+kind+'_'+room.objects.length,
    kind,name,x:round(x),z:round(z),w:round(w),d:round(d),h:round(h),rot,y:round(y),
    // A single instance, stated explicitly with the compiler's repeat defaults
    // so approved 3D does not have to assume them.
    count:1,pitch:1.2,dir:'x'});
}

function furnishBefore3(r) {
  function place(room,kind,name,fx,fz,w,d,h,rot=0) {
    object(room,kind,name,room.rect[2]*fx,room.rect[3]*fz,w,d,h,rot);
  }
  place(r.living,'sofa','كنبة المعيشة',0.38,0.34,2.35,0.92,0.82);
  place(r.living,'armchair','كرسي',0.27,0.59,0.85,0.86,0.8,90);
  place(r.living,'table','طاولة القهوة',0.56,0.53,1.05,0.55,0.42);
  place(r.majlis,'sofa','كنبة الضيوف',0.49,0.26,2.3,0.82,0.78);
  place(r.majlis,'armchair','كرسي ضيافة',0.25,0.56,0.78,0.8,0.78,90);
  place(r.dining,'dining','طاولة لستة',0.43,0.5,1.76,0.85,0.76);
  for(const side of [-1,1]) for(const dx of [-0.60,0,0.60]) {
    object(r.dining,'chair','كرسي طعام',r.dining.rect[2]*0.43+dx,r.dining.rect[3]/2+side*0.7,0.42,0.43,0.84,side<0?180:0);
  }
  place(r.kitchen,'cabinet','سطح تحضير',0.13,0.40,0.55,1.95,0.9);
  place(r.kitchen,'fridge','ثلاجة',0.16,0.84,0.72,0.66,1.8);
  place(r.kitchen,'oven','فرن',0.40,0.85,0.60,0.65,0.90);
  place(r.kitchen,'sink','حوض المطبخ',0.15,0.21,0.50,0.46,0.94);
  for(const room of [r.master,r.bed1,r.bed2]) {
    place(room,'bed','سرير',0.43,0.48,room===r.master?1.70:1.14,1.95,0.55);
    place(room,'wardrobe','خزانة',0.24,0.87,1.38,0.54,2.15);
  }
}

// The stair two flats or more share: 1.20 m clear a flight (acs_drafting_standards
// MAIN_STAIR_WIDTH_MIN_M «shared»). The bay it needs, wall line to wall line, is the default
// stair of stairs.mjs (its comfortable riser and tread) with flights and landings of that width.
export const SHARED_FLIGHT_M=1.2;
function sharedStairBay(storeyHeight) {
  const risers=Math.max(1,Math.ceil(storeyHeight/(2*.17)-1e-9)), riser=storeyHeight/(2*risers);
  const tread=Math.min(.3,Math.max(.28,Math.floor((.62-2*riser)*200+.5)/200));
  // 2 cm more each way: the stair stands on the lobby door's centre line, rounded to the millimetre.
  return {width:round(2*SHARED_FLIGHT_M+.1+.02+wallThickness),depth:round(2*SHARED_FLIGHT_M+(risers-1)*tread+.02+wallThickness)};
}
// `amount` metres given up by rows that can spare [slack, …], each by its share; null when they cannot.
function giveUp(amount,slack) {
  const spare=slack.map(value=>Math.max(0,value)), total=spare.reduce((sum,value)=>sum+value,0);
  return amount<=1e-9?spare.map(()=>0):total<amount-1e-9?null:spare.map(value=>value*amount/total);
}
// Night audit 2026-12-23 (C, D): the lines of today's plan that move, in the plan's own units. The
// scaled stair bay of an 18 × 28 m building held flights of 0.91 m, and in a building 18 m wide the
// dining room was 11.08 m² clear, under its 11.2 m². The bay takes what the shared stair
// needs, half from each flat, so the flats stay equal: from the living column and the bedroom
// passage, and in depth from the rooms behind the stair. No room goes below its least clear size
// (roomMinimums); where the rooms cannot spare it, every line stays and `stair` says it is narrow.
// With no lift the stair stands in the middle of the core (lines 8.8 and 11.2), which holds its bay from 18 m of width,
// and what the lift took goes half to each flat: the wet rooms beside the stair reach its wall.
function movedLines(axisX,axisZ,width,storeyHeight,noLift=false) {
  const clear=value=>value+wallThickness, bay=sharedStairBay(storeyHeight), x={}, z={};
  const living=axisX(4.4)-axisX(0), passage=axisX(6.2)-axisX(4.4), wet=axisX(8)-axisX(6.2);
  const own=axisX(10.4)-axisX(8), widen=Math.max(0,bay.width-(noLift?axisX(12)-axisX(8):own)), deepen=Math.max(0,bay.depth-(axisZ(12)-axisZ(7.2)));
  // Living column 3.45 m, passage 1.2 m, and the majlis (passage and wet column together) 2.8 m clear.
  const across=giveUp(widen/2,[living-clear(3.45),Math.min(passage-clear(1.2),passage+wet-clear(roomMinimums.majlis.min_width_m+.02))]);
  // Store 1.1 m, shared bath and master's bath 1.6 m, master bedroom 3.2 m clear.
  const behind=[[12,14,1.1],[14,17,1.6],[17,20,1.6],[20,25,3.2]];
  const down=giveUp(deepen,behind.map(([from,to,least])=>axisZ(to)-axisZ(from)-clear(least)));
  const wide=Boolean(across&&down);
  if(wide&&noLift) { x[8.8]=round((width-Math.max(bay.width,own))/2); x[11.2]=round(width-x[8.8]); }
  if(wide&&(widen||deepen)) {
    const west={4.4:axisX(4.4)-across[0],6.2:axisX(6.2)-across[0]-across[1],8:axisX(8)-widen/2};
    for(const [line,at] of Object.entries(west)) { x[line]=round(at); x[round(20-line)]=round(width-at); }
    x[10.4]=round(west[8]+Math.max(bay.width,axisX(10.4)-axisX(8)));
    x[8.1]=round((west[6.2]+width/2)/2); x[11.9]=round(width-x[8.1]); x[10]=round(width/2);
    z[9.5]=round(axisZ(9.5)+deepen*2.3/4.8);
    z[12]=round(axisZ(12)+deepen);
    behind.slice(0,-1).reduce((moved,[,to],i)=>{ z[to]=round(axisZ(to)+moved-down[i]); return moved-down[i]; },deepen);
  }
  const column=(x[4.4]??axisX(4.4))-axisX(0)-wallThickness;
  const dining=round(axisZ(7.2)+Math.max(roomMinimums.dining.min_width_m,(roomMinimums.dining.min_area_m2+.03)/column)+wallThickness);
  if(dining>axisZ(10.8)) z[10.8]=dining;
  return {x,z,stair:{wide,bay}};
}

// The furniture of the ground floor's first flat, each piece with its back to a wall: a bed's head,
// a cupboard's back, the majlis seats along its two long walls. `rot` says which wall, as the 2D
// plan and the 3D read it. Doors keep a clear step, and nothing tall stands before a window.
const BACK={N:0,E:90,S:180,W:270}, ACROSS={N:'S',S:'N',E:'W',W:'E'};
// The dining room lies between the sitting room (N) and the kitchen (S): their openings face each other,
// and the table stands lengthwise along the window's wall (W) with 0.90 m straight between them beside it.
// Six seats, three a side or four and one at each end, where the room holds them; else five.
function tableByWindow(room,put,gap) {
  const [,,,deep]=room.rect, SEAT=0.49, WAY=0.9, mid=deep/2;
  const doors=room.doors.filter(door=>'NS'.includes(door.edge)), far=Math.min(...doors.map(door=>door.offset+door.width/2));
  const near=Math.max(...doors.map(door=>door.offset-door.width/2)), both=gap+2*SEAT+0.85;
  const six=far-both>=WAY&&(near>=both||mid-0.81>=WAY), left=deep-2*(gap+SEAT);
  const long=six?1.76:left>=2.35?2.35:Math.min(1.76,round(left)), wide=six?0.85:0.75, x=gap+(six?SEAT:0)+wide/2;
  const row=long>2?4:3, pitch=long>2?0.58:0.6*long/1.76, chair=(cx,cz,edge)=>put(room,'chair','كرسي طعام',cx,cz,0.42,0.43,0.84,BACK[edge]);
  put(room,'dining',six||row===4?'طاولة لستة':'طاولة لخمسة',x,mid,long,wide,0.76,90);
  for(const edge of six?['W','E']:['E']) for(let i=0;i<row;i++) chair(x+(edge==='E'?1:-1)*(wide/2+0.275),mid+(i-(row-1)/2)*pitch,edge);
  if(!six) for(const edge of ['N','S']) chair(x,mid+(edge==='S'?1:-1)*(long/2+0.275),edge);
}
// The table in the middle of the room, as the drafts of layout 3 were saved with.
function tableInTheWay(room,put) {
  const [,,dw,dd]=room.rect;
  put(room,'dining','طاولة لستة',dw*0.43,dd/2,1.76,0.85,0.76);
  for(const side of [-1,1]) for(const dx of [-0.60,0,0.60]) put(room,'chair','كرسي طعام',dw*0.43+dx,dd/2+side*0.7,0.42,0.43,0.84,side<0?0:180);
}
function furnish(r,dine=tableByWindow) {
  const gap=0.15, taken=new Map();
  const size=(room,edge)=>'NS'.includes(edge)?[room.rect[2],room.rect[3]]:[room.rect[3],room.rect[2]];
  // [x0,z0,x1,z1] of a piece `w` along wall `edge` and `d` deep, its middle at `u` along it
  const box=(room,edge,u,w,d,from=gap)=>{ const [,deep]=size(room,edge), q=[from,from+d], n='NW'.includes(edge)?q:[deep-q[1],deep-q[0]];
    return 'NS'.includes(edge)?[u-w/2,n[0],u+w/2,n[1]]:[n[0],u-w/2,n[1],u+w/2]; };
  const hits=(a,b)=>a[0]<b[2]-1e-6&&a[2]>b[0]+1e-6&&a[1]<b[3]-1e-6&&a[3]>b[1]+1e-6;
  const clear=(room,edge,u,w,d,tall)=>{ const own=box(room,edge,u,w,d);
    return u-w/2>=gap-1e-6&&u+w/2<=size(room,edge)[0]-gap+1e-6&&d+gap<=size(room,edge)[1]-gap
      &&!(room.doors||[]).some(door=>hits(own,box(room,door.edge,door.offset,door.width+0.1,0.9,0)))
      &&!(tall&&(room.windows||[]).some(win=>win.edge===edge&&Math.abs(win.offset-u)<(win.width+w)/2))
      &&!(taken.get(room)||[]).some(other=>hits(own,other)); };
  const stand=(room,kind,name,edge,u,w,d,h)=>{ const [x0,z0,x1,z1]=box(room,edge,u,w,d);
    (taken.get(room)||taken.set(room,[]).get(room)).push([x0,z0,x1,z1]); object(room,kind,name,(x0+x1)/2,(z0+z1)/2,w,d,h,BACK[edge]); return true; };
  // the first wall of `edges` with room for the piece, as near `aim` of its length as the doors allow
  const against=(room,kind,name,edges,w,d,h,{tall=false,aim=0.5}={})=>edges.some(edge=>{ const [long]=size(room,edge);
    for(let k=0;k*0.05<long;k++)for(const side of k?[1,-1]:[1]){ const u=long*aim+side*k*0.05; if(clear(room,edge,u,w,d,tall)) return stand(room,kind,name,edge,u,w,d,h); }
    return false; });
  const middle=(room,kind,name,x,z,w,d,h,rot=0)=>object(room,kind,name,x,z,w,d,h,rot);

  const [,,lw,ld]=r.living.rect;
  middle(r.living,'sofa','كنبة المعيشة',lw*0.42,ld*0.34,2.35,0.92,0.82);
  middle(r.living,'armchair','كرسي',Math.max(gap+0.43,lw*0.42-1.55>0.6?lw*0.42-1.3:lw*0.42-1.1),ld*0.34+1.55,0.85,0.86,0.8,270);
  middle(r.living,'table','طاولة القهوة',lw*0.42+0.25,ld*0.34+1.35,1.05,0.55,0.42);

  // the majlis seats its guests along its two long walls, facing each other over the table
  const [,,mw,md]=r.majlis.rect, long=mw<=md?['W','E']:['N','S'], across=Math.min(mw,md), run=round(Math.min(2.6,Math.max(mw,md)-1.9));
  // away from the end the door is at
  const ends=mw<=md?['N','S']:['W','E'], shut=ends.map(edge=>(r.majlis.doors||[]).some(door=>door.edge===edge)), aim=shut[0]===shut[1]?0.5:shut[1]?0.4:0.6;
  for(const edge of long) against(r.majlis,'sofa','كنبة الضيوف',[edge],run,0.8,0.78,{aim});
  if(across-2*(gap+0.8)>=1.35) middle(r.majlis,'table','طاولة الضيافة',mw<=md?mw/2:mw*aim,mw<=md?md*aim:md/2,1.05,0.5,0.42,mw<=md?90:0);

  dine(r.dining,middle,gap);

  // worktops along the window's wall and the wall beside it, the fridge in the corner between them
  const k=r.kitchen, under=(k.windows||[])[0]?.edge||'W', beside=['S','N'].find(edge=>edge!==under&&!(k.doors||[]).some(door=>door.edge===edge))||'S';
  const [kw]=size(k,beside), [ks]=size(k,under), low=under==='W', corner=low?gap+0.36:kw-gap-0.36;
  stand(k,'fridge','ثلاجة',beside,corner,0.72,0.66,1.8);
  const reach=ks-2*gap-0.66-0.05, first=beside==='S'?gap+reach/2:ks-gap-reach/2;
  if(clear(k,under,first,reach,0.6,false)) {
    stand(k,'cabinet','سطح تحضير',under,first,round(reach),0.6,0.9);
    const win=(k.windows||[]).find(w=>w.edge===under), u=win?Math.min(first+reach/2-0.4,Math.max(first-reach/2+0.4,win.offset)):first, [x0,z0,x1,z1]=box(k,under,u,0.5,0.46,gap+0.07);
    object(k,'sink','حوض المطبخ',(x0+x1)/2,(z0+z1)/2,0.5,0.46,0.94,BACK[under]);
  }
  let from=low?gap+0.72+0.03:kw-gap-0.72-0.03; const step=low?1:-1;
  for(const [kind,name,w,h] of [['cabinet','خزائن المطبخ',1.2,0.9],['oven','فرن',0.6,0.9],['cabinet','خزائن المطبخ',1.2,0.9]]) {
    if(!clear(k,beside,from+step*w/2,w,0.6,false)) continue;
    stand(k,kind,name,beside,from+step*w/2,w,0.6,h); from+=step*w;
  }

  for(const room of [r.master,r.bed1,r.bed2]) {
    // the head on a whole wall: first one without a window, then across from the door
    const doors=new Set((room.doors||[]).map(door=>door.edge)), wins=new Set((room.windows||[]).map(win=>win.edge));
    const walls=['N','W','E','S'].sort((a,b)=>(wins.has(a)*2+doors.has(a)-doors.has(ACROSS[a])*0.5)-(wins.has(b)*2+doors.has(b)-doors.has(ACROSS[b])*0.5));
    against(room,'bed','سرير',walls,room===r.master?1.70:1.14,1.95,0.55);
    const head=['N','E','S','W'].find(edge=>BACK[edge]===room.objects?.at(-1)?.rot);
    against(room,'wardrobe','خزانة',[...walls.filter(edge=>edge!==head),head],1.38,0.54,2.15,{tall:true,aim:0.8});
  }
}

function floorPlan(width,depth,index,storeyHeight,{legacy=false,prebuilt=false,furniture=furnish,noLift=false}={}) {
  // The compiler centres walls on room boundaries. Specify the external
  // envelope first, then locate the wall axes one half-thickness inside it.
  const scaledX=x=>round(wallThickness/2+x*(width-wallThickness)/20);
  // Side-facing variants can have less front-to-back depth. Keep the physical
  // stair bay at least 4 m long, distributing that difference across the wings.
  // For the original sample, retain the original coordinates byte for byte.
  const clearDepth=depth-wallThickness, needsStairSpace=4.8*clearDepth/25<4;
  const wingScale=(clearDepth-4)/(25-4.8);
  const scaledZ=z=>{
    if(!needsStairSpace) return round(wallThickness/2+z*clearDepth/25);
    const inCore=Math.max(0,Math.min(z-7.2,4.8));
    return round(wallThickness/2+(z-inCore)*wingScale+inCore*4/4.8);
  };
  const moved=legacy?{x:{},z:{}}:movedLines(scaledX,scaledZ,width,storeyHeight,noLift);
  const axisX=x=>moved.x[round(x)]??scaledX(x), axisZ=z=>moved.z[round(z)]??scaledZ(z);
  const rect=(x,z,w,d)=>[axisX(x),axisZ(z),round(axisX(x+w)-axisX(x)),round(axisZ(z+d)-axisZ(z))];
  const entranceDepth=index?0:1.35;
  const lobby=rectangle('lobby',index?'بسطة وبهو مشترك':'بهو المدخل','lobby',rect(8,entranceDepth,4,7.2-entranceDepth));
  const stair=rectangle('stair','الدرج المشترك','stairs',rect(noLift?8.8:8,7.2,2.4,4.8));
  const lift=noLift?null:rectangle('lift','حيّز المصعد المقترح','elevator',rect(10.4,7.2,1.6,4.8));
  const wet=noLift?2.6:1.8;
  stair.core_id='central'; if(lift) lift.core_id='lift';
  lobby.wall_color='#bfab90'; lobby.floor_color='#b6a286';
  const rooms=[lobby,stair,...(lift?[lift]:[])];
  connect(lobby,stair,1.0); if(lift) connect(lobby,lift,0.90,'metal');
  if(index===0) {
    const porch=rectangle('entrance_porch','رواق المدخل','porch',rect(8,0,4,entranceDepth));
    porch.walls=[]; porch.floor_color='#9c8265'; rooms.push(porch);
    connect(lobby,porch,1.90,'glass');
    const [,,pw,pd]=porch.rect;
    const canopyHeight=Math.min(2.67,storeyHeight-0.32);
    object(porch,'box','مظلة المدخل',pw/2,pd/2,pw-0.06,pd-0.04,0.15,0,canopyHeight);
    porch.objects.at(-1).color='#795c42';
    for(const px of [0.20,pw-0.20]) {
      object(porch,'column','دعامة الرواق',px,0.22,0.20,0.24,canopyHeight);
      porch.objects.at(-1).color='#b6a186';
    }
    windowAt(lobby,'N',0.105,0.50,0.30,2.15);
    windowAt(lobby,'N',0.895,0.50,0.30,2.15);
  } else windowAt(lobby,'N',0.5,3.0,0.28,2.15);

  for(const unit of ['west','east']) {
    const r={}, side=unit==='west'?'W':'E';
    const add=(id,name,role,x,z,w,d) => {
      const pos=rect(unit==='west'?x:20-x-w,z,w,d);
      const room=rectangle(unit+'_'+id,name,role,pos,unit);
      r[id]=room; rooms.push(room);
      return room;
    };
    const balconyDepth=index ? 1.6 : 0;
    if(index) {
      const balcony=add('balcony','شرفة غائرة','balcony',0,0,4.4,balconyDepth);
      balcony.walls=[]; balcony.floor_color='#aa8460';
      const [,,bw,bd]=balcony.rect, exteriorX=unit==='west'?0.09:bw-0.09;
      object(balcony,'railing','حاجز الشرفة الأمامي',bw/2,0.09,bw-0.12,0.08,1.10);
      object(balcony,'railing','حاجز الشرفة الجانبي',exteriorX,bd/2,bd-0.12,0.08,1.10,90);
      // A permeable screen shades only the end bay, keeping the sliding door and view clear.
      const screenWidth=bw*0.31;
      const slats=Math.ceil(screenWidth/0.17);
      for(let i=0;i<slats;i++) {
        const x=0.16+(i+0.5)*(screenWidth-0.16)/slats;
        object(balcony,'box','ريشة تظليل',unit==='west'?x:bw-x,0.22,0.065,0.15,storeyHeight-0.25,15);
        balcony.objects.at(-1).color='#865d3b';
      }
    }
    add('living','صالة عائلية','living',0,balconyDepth,4.4,7.2-balconyDepth);
    add('majlis','مجلس الضيوف','majlis',4.4,0,3.6,5);
    add('foyer','مدخل الشقة','entrance',4.4,5,3.6,2.2);
    add('dining','صالة الطعام','dining',0,7.2,4.4,3.6);
    add('kitchen','مطبخ','kitchen',0,10.8,4.4,4);
    // The ready sample had no guest way to the dining room until the night audit 2026-12-23 (B):
    // only a sample saved before it is read with the old passage.
    if(legacy&&prebuilt) add('hall','ممر النوم','corridor',4.4,7.2,1.8,12.8);
    else {
      add('guest_link','بهو الضيوف','corridor',4.4,7.2,1.8,1.6);
      add('hall','ممر النوم','corridor',4.4,8.8,1.8,11.2);
    }
    add('guest_wc','دورة مياه الضيوف','bathroom',6.2,7.2,wet,2.3);
    add('laundry','غرفة غسيل','laundry',6.2,9.5,wet,2.5);
    add('store','مخزن','storage',6.2,12,3.8,2);
    add('bath','حمام مشترك','bathroom',6.2,14,3.8,3);
    add('wardrobe','غرفة ملابس','closet',6.2,17,1.9,3);
    add('ensuite','حمام الجناح','bathroom',8.1,17,1.9,3);
    add('bed1','غرفة نوم ١','bedroom',0,14.8,4.4,3.7);
    add('bed2','غرفة نوم ٢','bedroom',0,18.5,4.4,6.5);
    add('master','غرفة النوم الرئيسية','bedroom',4.4,20,5.6,5);
    connect(lobby,r.foyer,1.05);
    connect(r.foyer,r.majlis); connect(r.foyer,r.guest_wc,0.8);
    connect(r.foyer,r.living,1.15);
    if(legacy&&prebuilt) connect(r.foyer,r.hall);
    else {
      connect(r.foyer,r.guest_link);
      connect(r.guest_link,r.dining); connect(r.guest_link,r.hall);
    }
    connect(r.living,r.dining,1.65); connect(r.dining,r.kitchen,1.08);
    for (const id of ['kitchen','laundry','store','bath','bed1','bed2','master']) connect(r.hall,r[id]);
    connect(r.master,r.wardrobe,0.85); connect(r.master,r.ensuite,0.85);
    if(index) connect(r.living,r.balcony,2.45,'glass');
    else windowAt(r.living,'N',0.5,3.05,0.52,2.04);
    windowAt(r.majlis,'N',0.5,2.53,0.61,1.96);
    for(const id of ['living','dining','kitchen','bed1','bed2']) windowAt(r[id],side,0.5,id==='living'?3.15:2.1,id==='kitchen'?1.08:0.78,id==='kitchen'?1.28:1.77);
    windowAt(r.bed2,'S',0.5,2.6); windowAt(r.master,'S',0.53,3.12);
    if(!index && unit==='west') furniture(r);
  }
  return {rooms,stair:moved.stair};
}

// The courtyard is absent from every room footprint. Floor plates and the
// canonical roof use those footprints, so they cannot fill this reservation.
// A common enclosed gallery goes all the way around the opening; the stair
// and lift are reached through that gallery, without crossing either unit.
function courtyardPlan(width,depth,index,storeyHeight,courtyard,{legacy=false,furniture=furnish,noLift=false}={}) {
  const half=wallThickness/2, left=half, top=half, bottom=round(depth-half);
  const voidW=round(courtyard.width+wallThickness), voidD=round(courtyard.depth+wallThickness);
  const vx=round((width-voidW)/2), vz=round((depth-voidD)/2), farZ=round(vz+voidD);
  const gallery=1.5, hallWidth=1.6;
  const galleryX=round(vx-gallery), galleryZ=round(vz-gallery), galleryBack=round(farZ+gallery);
  // The shared stair's bay (sharedStairBay), where the lift beside it keeps 1.3 m and the rooms
  // behind it 3.4 m of depth; else the earlier 2.4 × 4.2 m, and `stair` says it is narrow.
  const bay=sharedStairBay(storeyHeight);
  // With no lift the stair stands in the middle, and the rooms on both sides of it reach its walls.
  const beside=noLift?0:1.3;
  const wide=!legacy&&voidW-bay.width>=beside&&bottom-galleryBack-bay.depth>=3.4;
  const coreDepth=wide?bay.depth:4.2, stairWidth=wide?bay.width:2.4;
  const hallX=round(galleryX-hallWidth), coreBack=round(galleryBack+coreDepth);
  // B13: the majlis keeps its minimum clear area (roomMinimums, «اشتراطات المباني السكنية،
  // البند 4-1-5»); the foyer gives it the depth it lacks, down to 1.6 m.
  const majlisDepth=roomMinimums.majlis.min_area_m2/(gallery+hallWidth-wallThickness)+wallThickness;
  const foyerEnd=round(galleryZ-2.2);
  const foyerStart=round(Math.max(foyerEnd-2.2,Math.min(Math.ceil((top+majlisDepth)*100)/100,foyerEnd-1.6)));
  const masterDepth=round(bottom-coreBack), rearBathSplit=round((coreBack+bottom)/2);
  if(hallX-left<3.5 || voidW-stairWidth<beside || foyerStart-top<2.8 || masterDepth<3.2)
    unsupported('لا تتسع الأبعاد المحددة للفناء وممره المشترك وغرف الشقتين. زِد عرض المبنى أو عمقه، أو صغّر الفناء.');
  const bounds=(x0,z0,x1,z1)=>[round(x0),round(z0),round(x1-x0),round(z1-z0)];
  const make=(id,name,role,x0,z0,x1,z1,unit)=>rectangle(id,name,role,bounds(x0,z0,x1,z1),unit);
  const porchEnd=round(top+1.35);
  const lobby=make('lobby',index?'بهو مشترك':'بهو المدخل','lobby',vx,index?top:porchEnd,vx+voidW,galleryZ);
  const north=make('courtyard_gallery_north','رواق الفناء الأمامي','corridor',galleryX,galleryZ,width-galleryX,vz);
  const west=make('courtyard_gallery_west','رواق الفناء الغربي','corridor',galleryX,vz,vx,farZ);
  const east=make('courtyard_gallery_east','رواق الفناء الشرقي','corridor',vx+voidW,vz,width-galleryX,farZ);
  const south=make('courtyard_gallery_south','رواق الفناء الخلفي','corridor',galleryX,farZ,width-galleryX,galleryBack);
  const coreX=noLift?round((width-stairWidth)/2):vx;
  const stair=make('stair','الدرج المشترك','stairs',coreX,galleryBack,noLift?width-coreX:vx+stairWidth,coreBack);
  const lift=noLift?null:make('lift','حيّز المصعد المقترح','elevator',vx+stairWidth,galleryBack,vx+voidW,coreBack);
  stair.core_id='central'; if(lift) lift.core_id='lift';
  const rooms=[lobby,north,west,east,south,stair,...(lift?[lift]:[])];
  connect(lobby,north,1.65); connect(north,west,1.05); connect(north,east,1.05);
  connect(west,south,1.05); connect(east,south,1.05);
  connect(south,stair,1.0); if(lift) connect(south,lift,0.90,'metal');
  for(const [room,edge] of [[north,'S'],[west,'E'],[east,'W'],[south,'N']]) {
    if(index===0 && room===north)
      room.doors.push({id:'court_ground_door',edge,offset:round(room.rect[2]/2),width:1.05,height:2.18,material:'glass'});
    else windowAt(room,edge,0.5,Math.min(courtyard.width,courtyard.depth)-0.5,0.85,Math.min(1.8,storeyHeight-1.05));
  }
  if(index===0) {
    const porch=make('entrance_porch','رواق المدخل','porch',vx,top,vx+voidW,porchEnd);
    porch.walls=[]; porch.floor_color='#9c8265'; rooms.push(porch);
    connect(lobby,porch,1.90,'glass');
    const [,,pw,pd]=porch.rect, canopyHeight=Math.min(2.67,storeyHeight-0.32);
    object(porch,'box','مظلة المدخل',pw/2,pd/2,pw-0.06,pd-0.04,0.15,0,canopyHeight);
    porch.objects.at(-1).color='#795c42';
    for(const px of [0.20,pw-0.20]) {
      object(porch,'column','دعامة الرواق',px,0.22,0.20,0.24,canopyHeight);
      porch.objects.at(-1).color='#b6a186';
    }
  } else windowAt(lobby,'N',0.5,Math.min(3.0,voidW-0.4),0.28,2.15);
  const outerRun=coreBack-foyerEnd;
  const diningEnd=round(foyerEnd+outerRun*0.22), kitchenEnd=round(foyerEnd+outerRun*0.46);
  const bed1End=round(foyerEnd+outerRun*0.72), branchStart=round(coreBack-1.25);
  const utilitySplit=round((galleryBack+branchStart)/2);
  for(const unit of ['west','east']) {
    const r={}, side=unit==='west'?'W':'E';
    const add=(id,name,role,x0,z0,x1,z1)=>{
      const room=make(unit+'_'+id,name,role,unit==='west'?x0:width-x1,z0,unit==='west'?x1:width-x0,z1,unit);
      r[id]=room; rooms.push(room); return room;
    };
    const balconyEnd=index?round(top+1.6):top;
    if(index) {
      const balcony=add('balcony','شرفة غائرة','balcony',left,top,hallX,balconyEnd);
      balcony.walls=[]; balcony.floor_color='#aa8460';
      const [,,bw,bd]=balcony.rect;
      object(balcony,'railing','حاجز الشرفة الأمامي',bw/2,0.09,bw-0.12,0.08,1.10);
      object(balcony,'railing','حاجز الشرفة الجانبي',unit==='west'?0.09:bw-0.09,bd/2,bd-0.12,0.08,1.10,90);
    }
    add('living','صالة عائلية','living',left,balconyEnd,hallX,foyerEnd);
    add('majlis','مجلس الضيوف','majlis',hallX,top,vx,foyerStart);
    add('foyer','مدخل الشقة','entrance',hallX,foyerStart,vx,foyerEnd);
    const linkEnd=round(foyerEnd+Math.min(1.6,diningEnd-foyerEnd));
    add('guest_link','بهو الضيوف','corridor',hallX,foyerEnd,galleryX,linkEnd);
    add('hall','ممر النوم','corridor',hallX,linkEnd,galleryX,coreBack);
    add('guest_wc','دورة مياه الضيوف','bathroom',galleryX,foyerEnd,vx,galleryZ);
    add('dining','صالة الطعام','dining',left,foyerEnd,hallX,diningEnd);
    add('kitchen','مطبخ','kitchen',left,diningEnd,hallX,kitchenEnd);
    add('bed1','غرفة نوم ١','bedroom',left,kitchenEnd,hallX,bed1End);
    add('bed2','غرفة نوم ٢','bedroom',left,bed1End,hallX,coreBack);
    add('laundry','غرفة غسيل','laundry',galleryX,galleryBack,coreX,utilitySplit);
    add('store','مخزن','storage',galleryX,utilitySplit,coreX,branchStart);
    add('rear_hall','بهو الحمام العائلي','corridor',galleryX,branchStart,coreX,coreBack);
    add('bath','حمام مشترك','bathroom',galleryX,coreBack,width/2,rearBathSplit);
    add('ensuite','حمام الجناح','bathroom',galleryX,rearBathSplit,width/2,bottom);
    add('master','غرفة النوم الرئيسية','bedroom',left,coreBack,galleryX,bottom);
    connect(lobby,r.foyer,1.05); connect(r.foyer,r.majlis); connect(r.foyer,r.guest_wc,0.8);
    connect(r.foyer,r.living,1.15); connect(r.foyer,r.guest_link);
    connect(r.guest_link,r.dining); connect(r.guest_link,r.hall);
    connect(r.living,r.dining,1.65); connect(r.dining,r.kitchen,1.08);
    for(const id of ['kitchen','bed1','bed2','laundry','store','rear_hall','master']) connect(r.hall,r[id]);
    connect(r.rear_hall,r.bath,0.85); connect(r.master,r.ensuite,0.85);
    if(index) connect(r.living,r.balcony,2.45,'glass');
    else windowAt(r.living,'N',0.5,3.05,0.52,2.04);
    windowAt(r.majlis,'N',0.5,2.53,0.61,1.96);
    for(const id of ['living','dining','kitchen','bed1','bed2','master'])
      windowAt(r[id],side,0.5,id==='living'?3.15:2.1,id==='kitchen'?1.08:0.78,id==='kitchen'?1.28:1.77);
    windowAt(r.master,'S',0.53,3.12); windowAt(r.ensuite,'S',0.5,1.0,1.2,1.0);
    if(!index && unit==='west') furniture(r);
  }
  return {rooms,stair:{wide,bay},courtyards:[{id:'central_courtyard',name:'فناء مفتوح للسماء',rect:[vx,vz,voidW,voidD],
    clear_rect:[round(vx+half),round(vz+half),courtyard.width,courtyard.depth],open_to_sky:true}]};
}

const cardinalEdges=['N','E','S','W'];
function orientedPoint(x,z,turns,width,depth) {
  return [[x,z],[depth-z,x],[width-x,depth-z],[z,width-x]][turns].map(round);
}
function orientedRect([x,z,w,d],turns,width,depth) {
  const p=orientedPoint(x,z,turns,width,depth), q=orientedPoint(x+w,z+d,turns,width,depth);
  return [Math.min(p[0],q[0]),Math.min(p[1],q[1]),round(Math.abs(q[0]-p[0])),round(Math.abs(q[1]-p[1]))];
}
// Every room declares the ceiling light the approval gate requires; the
// fixture sits at the room centre and is a conceptual default, not a design.
function withCeilingLights(floor) {
  for(const room of floor.rooms)
    (room.points ||= []).push({id:'ceiling_light',type:'light',x:round(room.rect[2]/2),z:round(room.rect[3]/2)});
  return floor;
}

// Projects saved before generated lights, the 'entrance' role and exact
// paired-door centres differ from today's baseline only by those conventions.
function withLegacyConventions(current,baseline) {
  const copy=structuredClone(current);
  // Older local apartments reused opening IDs on every level. Only compare
  // against that convention if *all* upper storeys match the old names.
  // A single changed ID must still trip the manual-edit guard. Never rewrite
  // the saved version or change door pairs, which are local to each template.
  const legacy=[];
  for(const [key,floor] of Object.entries(baseline.floors||{})) {
    if(!/^level_[1-9]\d*$/.test(key)) continue;
    const rooms=copy.floors?.[key]?.rooms;
    for(const [i,room] of floor.rooms.entries())for(const group of ['doors','windows']){
      for(const [j,op] of (room[group]||[]).entries()){
        legacy.push([rooms?.[i]?.[group]?.[j],key+'_',op.id]);
      }
    }
  }
  if(legacy.every(([op,prefix,id])=>typeof op?.id==='string'&&prefix+op.id===id))
    for(const [op,,id] of legacy) op.id=id;
  for(const [key,floor] of Object.entries(copy.floors||{})) {
    const reference=new Map((baseline.floors?.[key]?.rooms||[]).map(room=>[room.id,room]));
    for(const room of floor.rooms||[]) {
      const ref=reference.get(room.id);
      if(!ref) continue;
      if(room.role==='entry'&&ref.role==='entrance') room.role='entrance';
      const light=(ref.points||[]).find(point=>point.id==='ceiling_light');
      if(light&&!(room.points||[]).some(point=>point.type==='light')) room.points=[...(room.points||[]),light];
      for(const door of room.doors||[]) {
        const twin=(ref.doors||[]).find(item=>item.id===door.id);
        if(twin&&Math.abs(twin.offset-door.offset)<=0.0015) door.offset=twin.offset;
      }
      for(const obj of room.objects||[]) {
        const twin=(ref.objects||[]).find(item=>item.id===obj.id);
        if(twin&&twin.count===1&&!('count' in obj)&&!('pitch' in obj)&&!('dir' in obj))
          Object.assign(obj,{count:twin.count,pitch:twin.pitch,dir:twin.dir});
      }
    }
  }
  return copy;
}

function orientFloor(floor,turns,width,depth) {
  if(!turns) return floor;
  const edge=e=>cardinalEdges[(cardinalEdges.indexOf(e)+turns)%4];
  for(const room of floor.rooms) {
    const previous=room.rect, next=orientedRect(previous,turns,width,depth);
    for(const aperture of [...room.doors,...room.windows]) {
      const [x,z,w,d]=previous, side=aperture.edge;
      const point=['N','S'].includes(side)?[x+aperture.offset,z+(side==='S'?d:0)]:[x+(side==='E'?w:0),z+aperture.offset];
      const rotated=orientedPoint(...point,turns,width,depth);
      aperture.edge=edge(side);
      aperture.offset=round(['N','S'].includes(aperture.edge)?rotated[0]-next[0]:rotated[1]-next[1]);
    }
    for(const obj of room.objects||[]) {
      const point=orientedPoint(previous[0]+obj.x,previous[1]+obj.z,turns,width,depth);
      obj.x=round(point[0]-next[0]); obj.z=round(point[1]-next[1]);
      obj.rot=((obj.rot||0)+turns*90)%360;
    }
    if(Array.isArray(room.walls)) room.walls=room.walls.map(edge);
    room.rect=next;
  }
  for(const court of floor.courtyards||[]) {
    court.rect=orientedRect(court.rect,turns,width,depth);
    court.clear_rect=orientedRect(court.clear_rect,turns,width,depth);
  }
  return floor;
}

const assumptions = [
  'مخطط محلي مفاهيمي بشقتين وثلاث غرف نوم لكل شقة. أبعاد الغرف الفعلية مشتقة من المخطط وقد تختلف عن الأهداف النصية.',
  'الدرجات والبسطات وفتحات البلاطات ممثلة بين الأدوار السكنية. المصعد حيّز مقترح يُحدَّد مقاسه مع مورّد المصعد قبل تثبيت جدران الشقق، والوصول إلى سطح الخدمات يحتاج إلى تصميم.',
  'الأثاث والتشطيبات اقتراحات للمقياس. مجاري الخدمات والمواقف والارتدادات والتحقق الإنشائي والتنظيمي تحتاج إلى مراجعة مستقلة.'
];
// A building with no lift: no line of the drawing names one.
const NO_LIFT_LINE=assumptions[1].replace(/ المصعد حيّز مقترح[^،]*،/,'');

// The building sizes this one apartment layout can draw (its stair needs 18 m of width).
const SIZE_RANGE={width:[18,32],depth:[22,36]};
const DESIGNER_WAY='صمّمه مع المصمم بالذكاء الاصطناعي بعد تسجيل مجاني، فهو يقرأ وصفك كما كتبته.';
// A size outside that range is said plainly, with the way to a design that can have it
// (launch round 3, L3-3): never the bare range of a template.
function sizeOutOfRange(width,depth) {
  const known=value=>value!==undefined;
  const asked=known(width)&&known(depth)?metresAr(width)+' × '+metresAr(depth)+' م':known(width)?'بعرض '+metresAr(width)+' م':'بعمق '+metresAr(depth)+' م';
  unsupported('يرسم المولّد على جهازك عمارة بشقتين في كل دور، عرضها بين 18 و32 م وعمقها بين 22 و36 م، فلا يرسم مبنى '+asked+'. '+DESIGNER_WAY,true);
}
// Each stated value is checked against the supported range; undefined values are left for a question.
function supportedEnvelope(width,depth,levels,height) {
  const known=value=>value!==undefined;
  if((known(width)&&!Number.isFinite(width))||(known(depth)&&!Number.isFinite(depth)))
    unsupported('أدخل أبعاد المبنى الخارجية. يدعم هذا التوزيع عرضاً بين 18 و32 م وعمقاً بين 22 و36 م.');
  if((known(width)&&(width<SIZE_RANGE.width[0]||width>SIZE_RANGE.width[1]))||(known(depth)&&(depth<SIZE_RANGE.depth[0]||depth>SIZE_RANGE.depth[1])))
    sizeOutOfRange(width,depth);
  if(known(levels)&&(!Number.isInteger(levels)||levels<1||levels>6))
    unsupported('يدعم مخطط الشقق المحلي من دور سكني واحد إلى ستة أدوار شاملة الأرضي.',Number.isInteger(levels)&&levels>6);
  if(known(height)&&(!Number.isFinite(height)||height<2.8||height>3.6))
    unsupported('يدعم الدرج المحلي ارتفاع دور موحّداً بين 2.8 و3.6 م.');
}

// The plan lines this generator draws with: 2 since the night audit 2026-12-23. A project saved
// before it has no number, and its manual-edit check rebuilds it with `legacy`.
// 3 (2026-12-24): the furniture stands against the walls; no room or opening moved.
// 5 (2026-12-31): the dining table stands clear of the way to the kitchen; nothing else moved. (4 is WEST_LAYOUT.)
const PLAN_LAYOUT=5;
// Store identical, equally spaced components as native instances. The
// renderer expands these at their original positions, along the room axes.
function westInstances(rooms,light) {
  // For 5–6 levels, furnish the two example floors fully and use basic
  // furniture on repeated upper storeys. Keep the same rails and screens.
  const essentials=new Set(['railing','box','bed','toilet','desk','dining','sofa','washer']);
  for(const room of rooms) {
    if(!room.objects)continue;
    const packed=[];
    for(const obj of room.objects) {
      if(light&&!essentials.has(obj.kind))continue;
      const prev=packed.at(-1);
      if(prev&&['box','chair','cabinet'].includes(obj.kind)&&
          ['kind','name','color','y','w','d','h','rot'].every(k=>prev[k]===obj[k])) {
        const axis=prev.x===obj.x?'z':prev.z===obj.z?'x':null;
        const pitch=axis?round((obj[axis]-prev[axis])/prev.count):0;
        if(pitch>0&&(prev.count===1||(prev.dir===axis&&prev.pitch===pitch))) {
          Object.assign(prev,{count:prev.count+1,dir:axis,pitch});
          continue;
        }
      }
      packed.push(obj);
    }
    room.objects=packed;
  }
}

// North-facing flats with a western shared core. The persisted unit keys
// west/east identify the front/rear apartments respectively in this layout.
function westPlan(width,depth,index,storeyHeight,levels) {
  if (!(width>=26 && width<=28 && depth>=18 && depth<=20 && storeyHeight>=2.8 && storeyHeight<=3.6))
    unsupported('يتطلب هذا التوزيع عرضًا من 26 إلى 28 م وعمقًا من 18 إلى 20 م، وارتفاع دور من 2.8 إلى 3.6 م.');
  const rooms=[], bay=sharedStairBay(storeyHeight), t=wallThickness/2;
  // Allocate extra frontage between the main suite and family room. Keep
  // the two secondary bedrooms, majlis and kitchen at their clear sizes.
  const X=x=>round(t+x+(width-26)*(x>=20.64?1:x>=8.1?.38:0));
  const Z=z=>round(t+z+(depth-18)*(z>=16.22?1:z>=14.7?.28:0));
  const add=(unit,id,name,role,x0,z0,x1,z1)=>{
    const r=rectangle(unit?unit+'_'+id:id,name,role,[X(x0),Z(z0),round(X(x1)-X(x0)),round(Z(z1)-Z(z0))],unit);
    rooms.push(r);
    return r;
  };
  const common=(...args)=>add(null,...args), front=(...args)=>add('west',...args), rear=(...args)=>add('east',...args);
  const lobby=common('lobby',index?'بهو الدور':'بهو الاستقبال','lobby',0,index?0:1.1,4.15,2.65);
  const lift=common('lift','المصعد المشترك','elevator',0,2.65,2.35,4.8);
  const liftHall=common('lift_hall','بهو المصعد','lobby',2.35,2.65,4.15,4.8);
  const landing=common('landing','بسطة الدرج','lobby',0,4.8,4.15,6.65);
  const stair=common('stair','الدرج المشترك','stairs',0,6.65,2.72,12.5);
  const passage=common('passage','موزع الشقتين','corridor',2.72,6.65,4.15,12.5);
  stair.core_id='central'; lift.core_id='lift';
  if(stair.rect[2]<bay.width || stair.rect[3]<bay.depth) unsupported('حيز الدرج لا يكفي لهذا الارتفاع.');
  for(const r of [lobby,liftHall,landing,passage]){ r.wall_color='#ead9bf'; r.floor_color='#cbb89c'; }
  connect(lobby,liftHall,1.4); connect(liftHall,lift,1,'metal'); connect(liftHall,landing,1.4);
  connect(landing,stair,1.2); connect(landing,passage,1.1);
  windowAt(landing,'W',.5,1,1.12,1.2);
  if(index) windowAt(lobby,'N',.5,2.9,.7,1.75);
  else {
    const porch=common('entrance_porch','رواق المدخل الشمالي الغربي','porch',0,0,4.15,1.1);
    porch.walls=[]; porch.floor_color='#bcaa91'; connect(lobby,porch,1.85,'glass');
    const [,,w,d]=porch.rect;
    object(porch,'box','مظلة المدخل',w/2,d/2,w-.08,d-.06,.12,0,Math.min(2.6,storeyHeight-.36));
    porch.objects.at(-1).color='#805538';
    windowAt(lobby,'N',.105,.5,.4,1.9); windowAt(lobby,'N',.895,.5,.4,1.9);
  }
  // Recesses remain within the footprint. A private rear porch opens
  // directly to the planted sitting area only at grade.
  function outdoor(r,owner,side,screen=false) {
    r.walls=[]; r.floor_color='#bda081';
    const [,,w,d]=r.rect, z=side==='N'?.12:d-.12;
    const opening=screen?1.45:2.35;
    connect(owner,r,opening,'glass');
    const jamb=(w-opening)/2;
    for(const sideOffset of [jamb/2,w-jamb/2]) windowAt(owner,side,sideOffset/w,jamb-.36,.62,1.8);
    if(index||side==='N') {
      object(r,'railing','درابزين الخصوصية',w/2,z,w-.12,.09,1.15);
      for(let i=0;i<Math.floor(w/.18);i++){
        const u=.16+i*.18;
        if(!screen && u>w*.24 && u<w*.76) continue;
        object(r,'box','شريحة تظليل خشبية',u,side==='N'?.25:d-.25,.055,.13,storeyHeight-.35,22);
        r.objects.at(-1).color='#71472e';
      }
    }
  }
  const master=front('master','غرفة النوم الرئيسية','bedroom',4.15,1.6,8.1,5.63);
  const wardrobe=front('wardrobe','غرفة الملابس','closet',4.15,5.63,6.12,7.85);
  const ensuite=front('ensuite','حمام الجناح','bathroom',6.12,5.63,8.1,7.85);
  const bed1=front('bed1','غرفة نوم ١','bedroom',8.1,0,11.78,4.18);
  const bed2=front('bed2','غرفة نوم ٢','bedroom',11.78,0,15.46,4.18);
  const hall=front('hall','موزع النوم الخاص','corridor',8.1,4.18,15.46,5.88);
  const bath=front('bath','حمام مشترك','bathroom',8.1,5.88,10.2,7.85);
  const family=front('family_link','بهو العائلة','corridor',10.2,5.88,15.46,10.25);
  const foyer=front('foyer','مدخل الشقة الأمامية','entrance',4.15,7.85,8.1,10.25);
  const gallery=front('gallery','رواق الاستقبال','corridor',8.1,7.85,10.2,10.25);
  const living=front('living','الصالة العائلية','living',15.46,1.6,20.64,6.78);
  const guest=front('guest_link','بهو الضيوف','corridor',15.46,6.78,20.64,8.86);
  const majlis=front('majlis','مجلس الضيوف','majlis',20.64,0,25.82,4.68);
  const dining=front('dining','غرفة طعام الضيوف','dining',20.64,4.68,23.92,8.86);
  const basin=front('basin','مغاسل الضيوف','basin_room',23.92,4.68,25.82,6.77);
  const guestWC=front('guest_wc','دورة مياه الضيوف','bathroom',23.92,6.77,25.82,8.86);
  const kitchen=front('kitchen','المطبخ شبه المفتوح','kitchen',21.64,8.86,25.82,13.04);
  const familyDining=front('family_dining','الطعام العائلي','dining',17.46,8.86,21.64,13.04);
  const laundry=front('laundry','غرفة الغسيل','laundry',15.46,8.86,17.46,10.95);
  const store=front('store','المخزن','storage',15.46,10.95,17.46,13.04);
  connect(passage,foyer,1.05); connect(foyer,gallery,1.2); connect(gallery,family,1.2);
  connect(family,hall); connect(hall,bed1); connect(hall,bed2); connect(hall,bath,.85);
  connect(hall,master); connect(master,wardrobe,.85); connect(master,ensuite,.85);
  connect(family,guest,1.14); connect(guest,living,1.25); connect(guest,dining,1.05);
  connect(guest,familyDining,1.15); connect(dining,majlis,1.1); connect(majlis,basin,.9);
  connect(basin,guestWC,.85); connect(dining,kitchen,1.05); connect(familyDining,kitchen,2.45);
  connect(familyDining,laundry,.9); connect(familyDining,store,.9);
  for(const bed of [bed1,bed2]) windowAt(bed,'N',.5,2.15);
  windowAt(majlis,'N',.5,3.2,.64,1.88); windowAt(majlis,'E',.56,2.2,.9,1.6);
  windowAt(kitchen,'E',.5,2.15,1.08,1.32);
  for(const r of [basin,guestWC])windowAt(r,'E',.5,.83,1.55,.75);
  outdoor(front('screen','شرفة الجناح المحجوبة','balcony',4.15,0,8.1,1.6),master,'N',true);
  outdoor(front('balcony','شرفة الصالة الأمامية','balcony',15.46,0,20.64,1.6),living,'N');
  const entry=rear('foyer','مدخل الشقة الخلفية','entrance',4.15,10.25,6.75,12.5);
  const rearKitchen=rear('kitchen','المطبخ شبه المفتوح','kitchen',0,12.5,3.15,17.82);
  const rearDining=rear('dining','الطعام المفتوح','dining',3.15,12.5,6.75,17.82);
  const rearLiving=rear('living','صالة المعيشة والاستقبال','living',6.75,10.25,12.9,16.22);
  const sharedBath=rear('bath','حمام مستقل','bathroom',12.9,10.25,15.46,12.5);
  const turn=rear('turn','موزع الغرف','corridor',12.9,12.5,15.46,14.7);
  const rearHall=rear('hall','ممر الجناح','corridor',15.46,13.04,21.64,14.7);
  const study=rear('study','غرفة متعددة الاستخدامات ومكتب','office',12.9,14.7,15.9,17.82);
  const second=rear('bed1','غرفة النوم الثانية','bedroom',15.9,14.7,19.56,17.82);
  const rearBath=rear('ensuite','حمام الجناح','bathroom',19.56,14.7,21.64,17.82);
  const rearMaster=rear('master','غرفة النوم الرئيسية','bedroom',21.64,13.04,25.82,17.82);
  connect(passage,entry,1.05); connect(entry,rearDining,1.15);
  connect(rearDining,rearLiving,2.55); connect(rearDining,rearKitchen,2.25);
  connect(rearLiving,turn,1.05); connect(turn,sharedBath,.85); connect(turn,study);
  connect(turn,rearHall); connect(rearHall,second); connect(rearHall,rearMaster);
  connect(rearMaster,rearBath,.85);
  windowAt(rearKitchen,'W',.48,2.1,1.08,1.3); windowAt(rearDining,'S',.5,2.25);
  windowAt(study,'S',.5,1.7); windowAt(second,'S',.5,2.1); windowAt(rearMaster,'S',.5,2.35);
  windowAt(rearBath,'S',.5,.8,1.55,.75);
  outdoor(rear('balcony',index?'الشرفة الخلفية':'الجلسة الخاصة',index?'balcony':'porch',6.75,16.22,12.9,17.82),rearLiving,'S');
  // All furniture coordinates are local to the room. Keep the opening
  // zone on each side of a doorway free, including the balcony sliders.
  const W=r=>r.rect[2], D=r=>r.rect[3];
  const sofa=(r,x,z,run,rot)=>object(r,'sofa','كنبة',x,z,run,.82,.8,rot);
  for(const r of [bed1,bed2,second]) {
    const mid=r===second?D(r)*.55:1.62;
    object(r,'bed','سرير',1.14,mid,1.14,1.95,.55,270);
    object(r,'wardrobe','خزانة ملابس',W(r)-.45,mid,1.35,.55,2.1,90);
  }
  object(master,'bed','سرير مزدوج',1.14,2.02,1.68,1.95,.55,270);
  object(wardrobe,'wardrobe','خزائن الملابس',W(wardrobe)/2,D(wardrobe)-.46,W(wardrobe)-.42,.55,2.1,180);
  object(rearMaster,'bed','سرير مزدوج',W(rearMaster)-1.14,D(rearMaster)/2,1.68,1.95,.55,90);
  object(rearMaster,'wardrobe','خزانة ملابس',1.95,.46,1.65,.55,2.1);
  object(entry,'wardrobe','خزانة الأحذية والمعاطف',W(entry)-.40,1.08,1.64,.46,2.04,90);
  object(study,'desk','مكتب',W(study)-.51,1.62,1.34,.64,.75,90);
  object(study,'chair','كرسي المكتب',W(study)-1.29,1.62,.48,.46,.89,270);
  for(const [r,z] of [[majlis,1.86],[living,D(living)/2]]) {
    sofa(r,.58,z,2.6,270); sofa(r,W(r)-.58,z,2.6,90);
    object(r,'table','طاولة قهوة',W(r)/2,z,1.25,.62,.43,90);
  }
  sofa(rearLiving,W(rearLiving)/2,.61,2.55,0);
  object(rearLiving,'armchair','كرسي استضافة',1.28,2.05,.86,.85,.81,270);
  object(rearLiving,'table','طاولة قهوة',W(rearLiving)/2,2.05,1.2,.64,.43);
  object(rearLiving,'washer','ركن الغسالة',W(rearLiving)-.51,.62,.68,.68,.9,90);
  object(rearLiving,'cabinet','خزانة الغسيل والتخزين',W(rearLiving)-.48,1.63,1.06,.6,2.05,90);
  for(const [r,x,z] of [[dining,1.84,2.09],[familyDining,2.09,2.09],[rearDining,1.9,D(rearDining)-1.47]]) {
    object(r,'dining','طاولة الطعام',x,z,1.5,.82,.76,90);
    for(const sign of [-1,1]) for(const dz of [-.4,.4])
      object(r,'chair','كرسي طعام',x+sign*.72,z+dz,.43,.44,.85,sign<0?270:90);
  }
  for(const [r,side] of [[kitchen,90],[rearKitchen,270]]) {
    const x=r===kitchen?W(r)-.47:.47, z=D(r)/2;
    object(r,'sink','حوض المطبخ',x,z,.86,.6,.92,side);
    for(const dz of [-1,1]) object(r,'cabinet','سطح تحضير',x,z+dz,1.08,.6,.91,side);
    const row=r===kitchen?D(r)-.52:.52, rot=r===kitchen?180:0;
    object(r,'fridge','ثلاجة',r===kitchen?1.34:W(r)-.62,row,.73,.68,1.84,rot);
    object(r,'oven','فرن',r===kitchen?2.13:1.53,row,.66,.62,.91,rot);
  }
  object(laundry,'washer','غسالة',.56,.62,.68,.68,.91,270);
  object(store,'shelf','رفوف التخزين',.43,.96,1.42,.46,1.98,270);
  object(basin,'sink','مغاسل الضيوف',.27,1.03,1.2,.32,.88,270);
  for(const r of [ensuite,guestWC,bath]) {
    object(r,'toilet','مرحاض',.57,D(r)-.51,.42,.68,.45,180);
    if(r!==guestWC) object(r,'sink','مغسلة',W(r)-.6,D(r)-.43,.55,.46,.88,180);
  }
  object(sharedBath,'toilet','مرحاض',.62,.51,.42,.68,.45);
  object(sharedBath,'sink','مغسلة',W(sharedBath)-.65,.43,.55,.46,.88);
  object(rearBath,'toilet','مرحاض',.52,.6,.42,.68,.45,270);
  object(rearBath,'sink','مغسلة',.44,D(rearBath)-.72,.58,.48,.88,270);
  westInstances(rooms,levels>4&&index>1);
  return {rooms,stair:{wide:true,bay}};
}

// A different topology, not a rotation of the mirrored plan. Never infer a
// corner from a room (e.g. the guest room), nor turn a rejected option into a choice.
const WEST_LAYOUT=4;
const WEST_ESCAPE='تُظهر المسودة درجًا مشتركًا واحدًا. يوقف فحص المشروع الاعتماد إلى حين إضافة درج هروب مستقل ومراجعة المخارج مع مكتب هندسي.';
// A comparison such as «أبسط من الشقة الأمامية» is not a section heading.
function flatSections(t) {
  return [...t.matchAll(/(?:ال)?شقه\s+(?:ال)?(اماميه|خلفيه)/g)]
    .filter(m=>!/(?:من|عن|مثل|مقارنه ب|مقابل)\s*$/.test(t.slice(Math.max(0,m.index-16),m.index)));
}

// Do not turn a rear-flat exclusion into a building-wide contradiction.
// A named flat must precede «هذه الشقة» in the same programme.
function rearMajlisExclusion(t,quote) {
  const q=normalize(quote), pos=t.indexOf(q);
  if(pos<0||!/(?:بدون|بلا|لا\s+(?:اريد|احتاج))\s+(?:ال)?مجلس/.test(q))return false;
  if(/(?:للشقه|الشقه)\s+الخلفيه/.test(q))return true;
  const prior=flatSections(t.slice(0,pos)).at(-1);
  return prior?.[1]==='خلفيه'&&(/هذه\s+الشقه/.test(q)||!/[.\n؛]/.test(t.slice(prior.index,pos)));
}

function wantsWestCore(t) {
  const entry=/(?:^|[^ء-ي])(?:و|ب)?(?:ال)?مدخل(?:\s+(?:الرئيسي|العماره|المبنى|للمبنى|للعماره|السكان|المشاه)){0,3}\s+(?:(?:في|عند|من)\s+)?(?:ب?(?:ال)?(?:ركن|زاويه|جهه)\s+)?(?:ال)?(?:شمال(?:يه?)?\s+(?:ال)?غرب(?:يه?)?|غرب(?:يه?)?\s+(?:ال)?شمال(?:يه?)?)(?![ء-ي])/u.exec(t);
  if(!entry||negatedBefore(t.slice(Math.max(0,entry.index-36),entry.index+1)))return false;
  const front=/(?:ال)?شقه\s+(?:ال)?اماميه/, rear=/(?:ال)?شقه\s+(?:ال)?خلفيه/;
  if(!(front.test(t)&&rear.test(t))&&!/شقت(?:ان|ين)[^.\n،]{0,20}اماميه\s+وخلفيه/.test(t))return false;
  const core=corePlaces(t);
  if(!core.some(place=>place.side==='W'))
    ask('هل تريد الدرج والمصعد غرب المبنى؟ اقتران المدخل الشمالي الغربي بالشقتين الأمامية والخلفية متاح حاليًا مع درج ومصعد في الجهة الغربية. وضّح مكانهما في الوصف قبل الرسم.',[]);
  if(core.some(place=>place.side!=='W')||briefStreets(t).sides.some(edge=>edge!=='N'))
    ask('راجع جهة الشارع ومكان الدرج والمصعد. يتطلب هذا المقترح شارعًا شماليًا ونواة حركة غربية.',[]);
  if(/(?:لا\s+(?:اريد|احتاج)|بدون|بلا)\s+(?:ال)?(?:مصعد|درج|شقه\s+(?:ال)?(?:اماميه|خلفيه))|(?:ال)?خلفيه\s+(?:هي\s+|تكون\s+)?(?:ال)?اكبر|(?:ال)?اماميه\s+(?:هي\s+|تكون\s+)?(?:ال)?اصغر|دوبلكس|دبلكس|دوبليكس/.test(t))
    ask('تحتاج هذه الشروط إلى توزيع آخر. المقترح المتاح يضع درجًا ومصعدًا غربًا وشقة أمامية أكبر وشقة خلفية أصغر في كل دور.',[]);
  // A front majlis must not stand in for one specifically requested in the
  // rear. Leave contradictory requests for the visitor to resolve.
  const sections=flatSections(t);
  for(const mention of t.matchAll(/(?:^|[^ء-ي])[وفلب]?(?:ال)?مجلس(?![ء-ي])/g)) {
    const at=mention.index, before=t.slice(Math.max(0,at-55),at+1);
    const after=t.slice(at,at+90).split(/[.،؛\n]/,1)[0];
    const rear=/(?:للشقه|في\s+الشقه)\s+(?:ال)?خلفيه/.test(after)||
      sections.filter(m=>m.index<at).at(-1)?.[1]==='خلفيه';
    if(rear&&!negatedBefore(before)&&!/(?:لا\s+(?:اريد|احتاج)|بلا|بدون)\s*(?:ال)?\s*$/.test(before))
      ask('ذكرت مجلسًا للشقة الخلفية. المقترح يضع المجلس في الأمامية فقط، ويخصّص الصالة للاستضافة في الخلفية. راجع هذا الشرط أو اطلب توزيعًا آخر.',[]);
  }
  return true;
}

function checkWestBounds(width,depth,levels,height) {
  supportedEnvelope(undefined,undefined,levels,height);
  if(!(width>=26&&width<=28&&depth>=18&&depth<=20&&height>=2.8))
    unsupported('للمدخل الشمالي الغربي والشقتين الأمامية والخلفية، يدعم هذا المقترح مبنى بعرض 26 إلى 28 م وعمق 18 إلى 20 م وارتفاع دور من 2.8 إلى 3.6 م. لم نغيّر أبعادك.',true);
}

// Position the pedestrian gate on the actual external door, with a footpath
// behind the parallel bays. Retain all user-stated minimum clearances.
function placeWest(model,plot,s,{wall=true,planting=true,parking=true,stated=[]}={}) {
  const a=model.meta.acs_apartment, {w,d}=plot;
  const spare=round(d-a.depth_m-s.S);
  const front=round(parking?Math.max(s.N,Math.min(4.6,spare)):s.N);
  const left=round(s.W+(w-a.width_m-s.W-s.E)/2);
  const strips={N:front,W:left,S:round(d-front-a.depth_m),E:round(w-left-a.width_m)};
  if(cardinalEdges.some(e=>!Number.isFinite(strips[e])||strips[e]<s[e]-1e-6))
    unsupported('لا تتسع الأرض للمقترح بعد ترك الارتدادات. لم نغيّر حدود الأرض.');
  moveBuilding(model,left,front);
  const line=frontage(w,d,'N'), features=line.features;
  const entry=model.floors.level_0.rooms.find(r=>!r.unit_id&&r.doors.some(o=>o.edge==='N'&&o.acs_door_pair?.peer_room_id==='entrance_porch'));
  if(!entry) unsupported('لم يُحدَّد باب المبنى الشمالي. توقّف الرسم قبل وضع الممر.');
  const center=round(entry.rect[0]+entry.doors.find(o=>o.edge==='N'&&o.acs_door_pair?.peer_room_id==='entrance_porch').offset);
  const walled=wall&&Math.min(...Object.values(strips))>=WALL_STRIP_M;
  if(walled)line.gate('pedestrian','بوابة المشاة',round(center-1.2),2.4);
  if(front>=WALL_STRIP_M)line.walk(center,front);
  const count=parking&&front>=4.6?Math.min(3,Math.floor((w-center-2.4)/6.6)):0;
  if(count>0) {
    const start=round(w-1-count*6.6);
    for(let i=0;i<count;i++) {
      const x=round(start+i*6.6), rect=[x,.4,6,2.5];
      if(walled)line.gate('vehicles_'+i,'مدخل سيارات '+(i+1),round(x-.1),6.2);
      features.push({kind:'parking',name:'موقف موازٍ '+(i+1),id:'parallel_'+i,rect,bays:1,stalls:[[...rect]]});
    }
    features.push({kind:'path',name:'مسار من المواقف إلى المدخل',id:'to_lobby',rect:[round(center+1.2),3,round(w-center-2.6),1.5]});
  }
  if(planting&&strips.S>=1.8)
    features.push({kind:'garden',id:'rear_garden',name:'حديقة خلفية مشتركة',rect:[.5,round(d-strips.S+.4),round(w-1),round(strips.S-.8)]});
  model.site={w,d,streets:['N'],boundary_wall:walled,...(walled?{boundary_wall_h:PLOT_WALL_M}:{}),features};
  Object.assign(a,{plot_given:true,on_plot:{schema:PLOT_PLACEMENT,w,d,setbacks_m:s,stated,wall,planting,parking,strips_m:strips}});
  a.assumptions.push(onPlotLine(model)+'.');
  return model;
}

// Attribute a dimension to its own flat. The side keys are historic stable
// identifiers, so that existing extraction, door and floor tools can read both units.
function westSizes(model,t) {
  const sides=flatSections(t);
  const rows=[];
  let from=0;
  for(const size of roomSizes(t)) {
    const pos=t.indexOf(size.evidence,from);
    if(pos>=0)from=pos+size.evidence.length;
    const scope=sides.filter(m=>m.index<=pos).at(-1)?.[1];
    const label=sizedRooms[size.role], ids=label?.ids||[];
    const asked=sizeSaid(...size.sides,size.basis);
    for(const key of scope?[scope==='اماميه'?'west':'east']:['west','east']) {
      const units=model.meta.acs_apartment.unit_labels;
      const values=new Set();
      for(const floor of Object.values(model.floors))for(const r of floor.rooms) {
        if(r.unit_id!==key||!ids.some(id=>r.id===r.unit_id+'_'+id))continue;
        const [w,d]=size.basis===CENTRELINE?r.rect.slice(2):clearRoomSize(r,floor.rooms,model);
        const rotated=w!==d&&round(w)===size.sides[1]&&round(d)===size.sides[0];
        values.add(sizeSaid(w,d,size.basis)+(rotated?' (الاتجاه معكوس)':''));
      }
      rows.push({label:(label?.label||size.title)+(size.count===2?' (لكل غرفة)':'')+' · '+units[key],asked,
        drawn:values.size?[...values]:['لم نتحقق من هذا المقاس']});
    }
  }
  return rows;
}

function westDraft(t,{size,plot,width,depth,levels,height,ground,chosen,setbacksStated,options,notDrawn}) {
  if(!landKnown(plot))ask('ما عرض الأرض وعمقها؟ اكتب المقاسين معًا في الوصف حتى نفحص مساحة الشقتين بعد الارتدادات.',[]);
  if(levels===undefined)ask('كم عدد الأدوار السكنية شاملًا الأرضي ومن دون سطح الخدمات؟',['levels']);
  const streets=briefStreets(t);
  const sizesGiven=dimensionMentions(t).filter(m=>m.scope==='site');
  if(sizesGiven.some(m=>m.sides.some((n,i)=>Math.abs(n-sizesGiven[0].sides[i])>1e-6)))
    ask('ورد أكثر من مقاس للأرض. حدّد عرض الواجهة والعمق المقصودين قبل اقتراح المسطح.',[]);
  const allowance=plotAllowance(plot,'N',levels,setbacksStated,streets.widths.N??streets.loose);
  if(!allowance||allowance.free.w<26||allowance.free.d<18||allowance.cap<26*18)
    ask('بعد الارتدادات ونسبة البناء لا يتسع الموقع لأصغر مسطح لهذا التوزيع، وهو 26 × 18 م. نحتاج إلى إعادة توزيع الغرف. أبقينا حدود أرضك كما كتبتها.',[],{designer:true});
  const requestedWidth=width,requestedDepth=depth;
  // Reserve a rear strip, and a continuous pedestrian route on the street
  // side. Never shrink a building dimension the visitor explicitly specified.
  const half=n=>Math.floor(n*2+1e-8)/2;
  width??=Math.min(28,half(allowance.free.w),half(allowance.cap/(depth??18)));
  depth??=Math.min(20,half(allowance.cap/width),half(allowance.free.d),
    Math.max(18,half(plot.d-Math.max(allowance.front,4.6)-Math.max(allowance.back,2.4))));
  checkWestBounds(width,depth,levels,height);
  if(width>allowance.free.w||depth>allowance.free.d||width*depth>allowance.cap+1e-6)
    ask('مسطح المبنى المطلوب يتجاوز الارتدادات أو نسبة البناء المقترحة. راجع الأبعاد، ويمكن تجربة مسطح 26 × 18 م دون تغيير الأرض.',['width','depth']);
  const model=design(width,depth,levels,height,'local_brief',{layout:WEST_LAYOUT,entrance:'N'});
  const access=localAccessRequest(t);
  const parking=!/(?:بدون|بلا|لا\s+(?:اريد|احتاج))\s+(?:ال)?مواقف/.test(t);
  placeWest(model,plot,allowance.setbacks,{wall:!access.partial&&(access.wall||!access.excludedWall),
    planting:!plantingRuledOut(t),parking,stated:allowance.stated});
  const a=model.meta.acs_apartment;
  const drawn=model.site.features.filter(f=>f.kind==='parking').length;
  const required=plotPreview({villa:false,levels,units:2*levels,width:plot.w,depth:plot.d,streets:['N'],placement:'front_setback'}).required;
  const sizes=westSizes(model,t);
  const note=(key,text)=>notDrawn.push({key,text});
  if(/(?:قبو|بدروم|ملحق|مسبح|ميزانين|مواقف\s+تحت)/.test(t))note('extras','لا يتضمن المقترح قبوًا أو ملحقًا أو ميزانين أو مسبحًا أو مواقف تحت المبنى.');
  if(/(?:غرف(?:ه|تين|تان)?\s+|غرف\s+)(?:خادمه|سائق|حارس)/.test(t))note('staff','لا يشمل المقترح غرفًا مستقلة للعمالة أو للحراسة.');
  if(/بجانب\s+(?:ال)?مطبخ|(?:المطبخ|الغسيل)[^\n.]{0,60}مخزن/.test(t))note('service','تقع غرفة الغسيل والمخزن بجوار منطقة الطعام العائلية. الوصول إليهما من المطبخ يمر بها.');
  if(/(?:متطابقتان|متماثلتان|متساويتا|متساويتان)/.test(t))note('difference','لا تتساوى مساحة الشقتين أو غرفهما في هذا التوزيع.');
  const scoped=roomTotals(options.said).filter(r=>r.family==='bedroom'&&r.flat_scope);
  for(const item of scoped) {
    const target=item.flat_scope==='front'?'west':'east';
    const drawnCount=a.bedrooms_by_unit[target];
    if(item.expected!==drawnCount)
      note('bedrooms_'+target,a.unit_labels[target]+'، طلبت '+item.expected+' لغرف النوم والمقترح يرسم '+drawnCount+'. يلزم تعديل التوزيع لمطابقة الطلب.');
  }
  if(levels>4)note('furniture','التأثيث التفصيلي في الأرضي والأول. يظهر الأثاث الأساسي في الأدوار المتكررة لتخفيف حجم العرض.');
  if(/سطح|خزانات|تكييف/.test(t))note('roof','الجلسة المظلّلة والزراعة وفصل خدمات السطح وبابها والوصول إليها تحتاج تصميمًا مستقلًا. السطح غير محسوب شقة أو دورًا سكنيًا.');
  if(/نفايات|قمامه/.test(t))note('waste','تحتاج غرفة النفايات إلى موقع مستقل قرب مدخل السيارات بعيدًا عن المشاة.');
  if(/واجهه|تظليل|خصوصيه/.test(t))note('facade','الخامات وألوان الواجهة وحجب الرؤية عند الأبواب والشرفات مقترحات تحتاج مراجعة تفصيلية.');
  if(/الجناح|جناح\s+رئيسي/.test(t))note('suite','وضعنا الجناح الأمامي على واجهة بفتحة خارجية. نقترح مراجعة موقعه إن كانت الأولوية لعزله في عمق الشقة.');
  if(/جلسه\s+خارجيه|حديقه|فناء/.test(t))note('garden','فصل الجلسة الخاصة عن الحديقة المشتركة يحتاج تفصيلًا قبل الاعتماد.');
  note('light','منطقتا الطعام في الشقة الأمامية داخليتان. راجع الإنارة والتهوية مع المختص.');
  if(/(?:غرف|صاله|مجلس|مطبخ|مخزن|حمام)/.test(t))
    note('details','راجع توزيع الغرف والخزائن وفتحات المطابخ ومسارات الحركة. لم نتحقق من كل متطلب وصفي أو من مطابقة كل مقاس.');
  const source=(v,k)=>v===undefined?'assumed':size[k]!==undefined&&chosen[k]!=='form'?'text':'form';
  Object.assign(options.understanding,{
    width:{value:width,source:source(requestedWidth,'width')},depth:{value:depth,source:source(requestedDepth,'depth')},
    plot,street_assumed:!streets.sides.includes('N'),levels:{value:levels,ground},units:{per_floor:2,total:levels*2,source:'text'},
    bedrooms:{by_unit:{...a.bedrooms_by_unit},source:'proposal'},sizes,not_drawn:notDrawn,
    setbacks:{value:setbackWords(allowance,{coverage:true}),note:'مسطح مقترح '+metresAr(round2(width*depth))+' م² من حد افتراضي '+metresAr(allowance.cap)+' م². راجع اشتراطات موقعك.'},
    parking:{drawn,required}
  });
  if(notDrawn.length)a.assumptions.push(NOT_DRAWN_LINE+notDrawn.map(x=>x.text).join(' '));
  if(levels>=SECOND_STAIR_FROM)a.assumptions.push(WEST_ESCAPE);
  return model;
}

function westConfirmation(model) {
  const a=model.meta.acs_apartment,u=a.understanding,{drawn,required}=u.parking;
  const rows=[];
  const row=(key,label,value,note=null,assumed=false,warn=false)=>rows.push({key,label,value,note,assumed,warn});
  row('plot','الأرض',sizeAr(u.plot.w,u.plot.d)+' · الشارع شمالًا',u.street_assumed?'افترضنا جهة الشارع من المدخل.':null,u.street_assumed);
  row('building','مسطح المبنى',sizeAr(a.width_m,a.depth_m),'راجع أبعاد المبنى قبل الرسم. لا تتغيّر أبعاد الأرض.',[u.width,u.depth].some(d=>d.source==='assumed'));
  row('setbacks','الارتدادات',u.setbacks.value,u.setbacks.note,true);
  row('levels','الأدوار',floorsAr(a.occupied_levels)+' شاملة الأرضي · '+flatsAr(a.units_total)+' في المجموع','شقتان مختلفتان في كل دور.');
  row('entrance','المدخل والحركة','مدخل شمالي غربي ودرج ومصعد غربًا','يفتح لكل شقة باب مستقل من الجزء المشترك.');
  row('front','الشقة الأمامية','الأكبر · ثلاث غرف نوم ومجلس شمالي شرقي','راجع المقاسات الصافية قبل الرسم.',true);
  row('rear','الشقة الخلفية','غرفتا نوم وغرفة مرنة وصالة معيشة وطعام','من دون مجلس منفصل.',true);
  row('on_plot','حول المبنى',onPlotLine(model),null,true);
  row('parking','المواقف','المرسوم '+drawn+' · تقدير البرنامج '+required,
    'تحقّق من المناورة والمداخل. عند وجود نقص نوصي بدراسة مواقف إضافية أو قبو قبل الاعتماد.',true,drawn<required);
  if(a.occupied_levels>=SECOND_STAIR_FROM)row('escape','درج الهروب',WEST_ESCAPE,null,false,true);
  return {title:'راجع التوزيع المقترح',reviewRequired:true,rows,notDrawn:u.not_drawn.map(x=>x.text),sizes:u.sizes,
    assumed:rows.filter(r=>r.assumed).length,warned:rows.filter(r=>r.warn).length};
}


function design(width,depth,levels,height,source,{entrance='N',courtyard=null,layout=PLAN_LAYOUT,noLift=false}={}) {
  const legacy=layout===1,furniture=layout<3?furnishBefore3:layout<PLAN_LAYOUT?r=>furnish(r,tableInTheWay):r=>furnish(r);
  const turns=cardinalEdges.indexOf(entrance), side=turns%2===1;
  const planWidth=side?depth:width, planDepth=side?width:depth;
  if(!Number.isFinite(width)||!Number.isFinite(depth))
    unsupported('أدخل أبعاد المبنى الخارجية. يدعم هذا التوزيع عرضاً بين 18 و32 م وعمقاً بين 22 و36 م.');
  const west=layout===WEST_LAYOUT;
  if(west) {
    if(entrance!=='N'||courtyard) unsupported('يلزم توزيع آخر لتغيير جهة المدخل أو إضافة فناء مركزي.');
    checkWestBounds(width,depth,levels,height);
  } else supportedEnvelope(width,depth,levels,height);
  const title='عمارة سكنية '+width+' × '+depth+' م';
  const model={
    meta:{name:title,type:'residential',north:'-Z',acs_apartment:{schema:'acs.local-apartment/1',source,width_m:width,depth_m:depth,
      occupied_levels:levels,...(legacy?{}:{layout,plot_given:false}),...(noLift?{no_lift:true}:{}),units_per_floor:2,units_total:2*levels,bedrooms_per_unit:3,street_edge:entrance,
      wall_reference:'room_wall_centrelines',outer_face_offset_m:wallThickness/2,assumptions:noLift?[assumptions[0],NO_LIFT_LINE,assumptions[2]]:[...assumptions]}},
    site:{w:width,d:depth},floor_height:height,wall_h:round(height-0.18),wall_t:wallThickness,levels:[],floors:{}
  };
  if(west) {
    const a=model.meta.acs_apartment;
    delete a.bedrooms_per_unit;
    Object.assign(a,{variant:'west_core',entry_corner:'NW',core_edge:'W',unit_edges:{west:'N',east:'S'},
      unit_labels:{west:'الشقة الأمامية',east:'الشقة الخلفية'},bedrooms_by_unit:{west:3,east:2}});
    a.assumptions[0]='مسودة أولية بمدخل شمالي غربي ودرج ومصعد غربًا. الأمامية بثلاث غرف نوم والخلفية بغرفتين وغرفة مرنة.';
  }
  const planCourtyard=courtyard?{width:side?courtyard.depth:courtyard.width,depth:side?courtyard.width:courtyard.depth}:null;
  if(planCourtyard && (planCourtyard.width<3.6||planCourtyard.width>5||planCourtyard.depth<4||planCourtyard.depth>6))
    unsupported('يدعم هذا التوزيع فناءً صافياً بين 3.6 و5 م موازياً لواجهة المدخل، وبين 4 و6 م عمودياً عليها.');
  if(turns) {
    const labels=[{west:'الشقة الغربية',east:'الشقة الشرقية'},{west:'الشقة الشمالية',east:'الشقة الجنوبية'},
      {west:'الشقة الشرقية',east:'الشقة الغربية'},{west:'الشقة الجنوبية',east:'الشقة الشمالية'}];
    model.meta.acs_apartment.unit_labels=labels[turns];
    model.meta.acs_apartment.unit_edges={west:cardinalEdges[(3+turns)%4],east:cardinalEdges[(1+turns)%4]};
    model.meta.acs_apartment.assumptions.push('اتجاه المدخل '+({E:'شرقي',S:'جنوبي',W:'غربي'}[entrance])+'. أبعاد المخطط تقاس شرقاً وغرباً ثم شمالاً وجنوباً، ويعاد توزيع الغرف والفتحات والدرج باتجاه المدخل ضمن هذا المحيط.');
  }
  if(planCourtyard) {
    const cw=planCourtyard.width, cd=planCourtyard.depth;
    const clear=[round((planWidth-cw)/2),round((planDepth-cd)/2),cw,cd];
    const reserve=[round(clear[0]-wallThickness/2),round(clear[1]-wallThickness/2),round(cw+wallThickness),round(cd+wallThickness)];
    model.meta.acs_apartment.courtyard={schema:'acs.courtyard/1',open_to_sky:true,occupied_floor:false,
      rect_m:orientedRect(clear,turns,planWidth,planDepth),footprint_void_m:orientedRect(reserve,turns,planWidth,planDepth),
      circulation:'enclosed_gallery_ring',size_source:courtyard.size_source??'not_recorded'};
    const sizeNote={default_assumption:' افتراضاً لأنك لم تحدد أبعاده',partly_default_assumption:'، وأحد البعدين افتراضي لأنك لم تحدده'}[courtyard.size_source]??'';
    model.meta.acs_apartment.assumptions.push('فناء مركزي مفتوح للسماء بأبعاد صافية '+courtyard.width+' × '+courtyard.depth+' م'+sizeNote+'، تحيط به أروقة مشتركة تصل المدخل بالدرج'+(noLift?'':' والمصعد')+'. لا توجد غرفة أو بلاطة أو سطح فوق الفناء، وحول فتحته على السطح حاجز مثل حاجز الواجهة.');
  }
  let stair=null;
  for(let i=0;i<levels;i++) {
    const template='level_'+i;
    model.levels.push({index:i,name:levelsAr[i],elevation:round(i*height),template});
    const floor=west?westPlan(width,depth,i,height,levels):planCourtyard?courtyardPlan(planWidth,planDepth,i,height,planCourtyard,{legacy,furniture,noLift}):floorPlan(planWidth,planDepth,i,height,{legacy,furniture,noLift,prebuilt:source==='synthetic_sample'});
    stair=floor.stair; delete floor.stair;
    // Each floor has a distinct template. Opening identity is global, even
    // when a room has the same name and dimensions on two different floors.
    if(i>0)for(const room of floor.rooms)
      for(const op of [...room.doors,...room.windows]) op.id=template+'_'+op.id;
    model.floors[template]=withCeilingLights(orientFloor(floor,turns,planWidth,planDepth));
  }
  if(levels===1) return model;
  const [result,report,reason]=withDefaultStairs(model,{shared:!legacy});
  if(reason || report.generated_connections!==levels-1) unsupported('تعذّر وصل الدرج ضمن الأبعاد المحددة. راجع عرض المبنى وعمقه وارتفاع الدور.');
  if(!legacy) {
    const flight=Math.min(...Object.values(result.floors).flatMap(floor=>floor.rooms.flatMap(room=>room.objects||[]))
      .map(item=>item.stair?.flight_width_m).filter(Number.isFinite));
    if(stair&&!stair.wide&&flight<SHARED_FLIGHT_M-1e-9) {
      result.meta.acs_apartment.narrow_stair={flight_m:flight,shared_flight_m:SHARED_FLIGHT_M};
      result.meta.acs_apartment.assumptions.push(narrowStairLine(result.meta.acs_apartment.narrow_stair)+'.');
    }
  }
  return result;
}

// Only the interactive sample has this hypothetical lot. The bare 20 × 25 m
// shell remains available for existing projects and building-only previews.
// All positions on the lot are absolute. Openings, lights, stairs and furniture
// already use local room coordinates and must move exactly once with the room.
const samplePlotVersion='acs.apartment-example-site/1';
function moveBuilding(model,dx,dz) {
  const a=model.meta.acs_apartment;
  const move=r=>[round(r[0]+dx),round(r[1]+dz),r[2],r[3]];
  for(const floor of Object.values(model.floors)) {
    for(const room of floor.rooms) room.rect=move(room.rect);
    for(const c of floor.courtyards||[]) {
      c.rect=move(c.rect);
      c.clear_rect=move(c.clear_rect);
    }
  }
  if(a.courtyard) {
    a.courtyard.rect_m=move(a.courtyard.rect_m);
    a.courtyard.footprint_void_m=move(a.courtyard.footprint_void_m);
  }
}
// The land beside `edge` as a visitor sees it from the street: x along the street, z into the
// plot. `rect` turns such a rectangle to the plot's own axes; `gate` and `walk` add features.
function frontage(w,d,edge) {
  const turns=cardinalEdges.indexOf(edge), horizontal=turns%2===0;
  const [width,depth]=horizontal?[w,d]:[d,w], features=[];
  const rect=(x,z,u,v)=>orientedRect([x,z,u,v],turns,width,depth);
  const gate=(id,name,x,length)=>{
    const opening=rect(x,0,length,.2);
    const i=horizontal?0:1, start=opening[i];
    features.push({kind:'gate',id,name,rect:opening,edge,span:[start,round(start+length)]});
  };
  const walk=(mid,front)=>features.push({kind:'path',id:'walk',name:'ممشى المدخل',rect:rect(mid-1.2,.2,2.4,front-.2)});
  return {width,depth,features,rect,gate,walk,left:cardinalEdges[(3+turns)%4],right:cardinalEdges[(1+turns)%4]};
}
function placeApartmentSample(model) {
  const a=model.meta.acs_apartment;
  const w=30,d=35,front=7.5,back=2.5,side=5,edge=a.street_edge;
  moveBuilding(model,...{N:[side,front],E:[back,side],S:[side,back],W:[front,side]}[edge]);
  // Frontage follows the example's entrance on revision, leaving the lot's
  // cardinal width/depth unchanged. Each three-bay bank has straight access.
  const {width,depth,features,rect,gate,walk}=frontage(w,d,edge), mid=width/2;
  gate('pedestrian','بوابة المشاة',mid-1.2,2.4);
  walk(mid,front);
  for(const [i,x] of [mid-10.65,mid+2.25].entries()) {
    gate('cars_'+i,'بوابة سيارات',x-.2,8.8);
    features.push({kind:'parking',id:'parking_'+i,name:'مواقف السكان',rect:rect(x,.9,8.4,5.1),
      bays:3,stalls:[0,1,2].map(n=>rect(x+2.8*n,.9,2.8,5.1))});
    features.push({kind:'planter',id:'bed_'+i,name:'تشجير',
      rect:rect(i?width-2.6:.6,1,2,depth-2)});
  }
  features.push({kind:'garden',id:'garden',name:'حديقة',rect:rect(3.5,depth-2.25,width-7,1.9)});
  model.site={w,d,streets:[edge],boundary_wall:true,boundary_wall_h:2.4,features};
  a.example_plot=samplePlotVersion;
  if('plot_given' in a) a.plot_given=true;
  a.assumptions.push('أرض افتراضية للمثال 30 × 35 م، عليها عمارة 20 × 25 م وسور بارتفاع 2.4 م وستة مواقف. الأبعاد للتوضيح وتخضع لمراجعة مختص.');
  return model;
}

// The plot the visitor stated, round the building (2026-12-23): a brief «على أرض 25 × 30 م» was
// drawn as a building alone on bare ground, and its plot appeared nowhere in the model. The
// building stands at the street setback and between the side ones (plotAllowance: the stated
// setbacks, else the stated defaults); a yard asked for keeps the side it was read on (yardReading).
// The building's own sizes do not change. The wall, its gate, the walk to the entrance and the
// planting are this draft's, said as assumptions; parking is not drawn.
const PLOT_PLACEMENT='acs.apartment-plot/1', PLOT_WALL_M=2.4, WALL_STRIP_M=.9;
function placeOnPlot(model,plot,setbacks,{wall=true,planting=true,yards=[],stated=[]}={}) {
  const a=model.meta.acs_apartment, edge=a.street_edge, back=opposite[edge], s=setbacks;
  const free={x:round(plot.w-a.width_m),z:round(plot.d-a.depth_m)};
  if(!(free.x>=0&&free.z>=0)) return model;
  // The strip each edge keeps. Setbacks that do not fit share what is left in their proportion.
  const strip={};
  const share=(near,far,room,stands)=>{
    const least=s[near]+s[far];
    strip[near]=round(stands===near?Math.min(s[near],room):stands===far?room-Math.min(s[far],room):
      least>room?room*s[near]/least:s[near]+(room-least)/2);
    strip[far]=round(room-strip[near]);
  };
  const along=edge==='N'||edge==='S', [left,right]=along?['W','E']:['N','S'];
  const [streetRoom,sideRoom]=along?[free.z,free.x]:[free.x,free.z];
  const has=kind=>yards.includes(kind), wider=s[left]>=s[right]?right:left;
  const stands=has('front')&&!has('rear')?back:has('rear')||s[edge]+s[back]<=streetRoom?edge:null;
  share(...(edge==='N'||edge==='W'?[edge,back]:[back,edge]),streetRoom,stands);
  share(left,right,sideRoom,has('side')?opposite[wider]:null);
  moveBuilding(model,strip.W,strip.N);
  const line=frontage(plot.w,plot.d,edge), {width,depth,features,rect}=line;
  const front=strip[edge], behind=strip[back], [l,r]=[strip[line.left],strip[line.right]];
  const mid=l+(width-l-r)/2, walled=wall&&Math.min(...Object.values(strip))>=WALL_STRIP_M;
  if(walled) line.gate('pedestrian','بوابة المشاة',mid-1.2,2.4);
  if(front>=WALL_STRIP_M) line.walk(mid,front);
  // Planting along the boundary, a metre clear of the building: a garden where the land is wide,
  // else a bed (short beds where it is narrow, so that nothing hangs over the neighbour).
  let beds=0;
  const yardOn=[...(has('rear')?[back]:[]),...(has('front')?[edge]:[]),...(has('side')?[wider]:[])];
  const plant=(edgeOf,from,to,at)=>{
    const deep=round(strip[edgeOf]-1-.3), long=round(to-from), name='تشجير';
    if(!planting||deep<.6||long<2) return;
    if(deep>=3.8&&long>=4.5&&!yardOn.includes(edgeOf)) { features.push({kind:'garden',id:'garden_'+beds++,name,rect:rect(...at(from,long,Math.min(deep,6)))}); return; }
    const wide=Math.min(deep,2), n=wide<1.6?Math.ceil(long/7.9):1, each=(long-(n-1)*.6)/n;
    for(let i=0;i<n;i++) features.push({kind:'planter',id:'bed_'+beds++,name,rect:rect(...at(from+i*(each+.6),each,wide))});
  };
  const atFront=(u,long,wide)=>[u,.3,long,wide];
  plant(edge,.3,mid-1.8,atFront);
  plant(edge,mid+1.8,width-.3,atFront);
  plant(line.left,front,depth-behind,(u,long,wide)=>[.3,u,wide,long]);
  plant(line.right,front,depth-behind,(u,long,wide)=>[width-.3-wide,u,wide,long]);
  plant(back,.3,width-.3,(u,long,wide)=>[u,depth-.3-wide,long,wide]);
  model.site={w:plot.w,d:plot.d,streets:[edge],boundary_wall:walled,...(walled?{boundary_wall_h:PLOT_WALL_M}:{}),features};
  Object.assign(a,{plot_given:true,on_plot:{schema:PLOT_PLACEMENT,w:plot.w,d:plot.d,
    setbacks_m:Object.fromEntries(cardinalEdges.map(e=>[e,s[e]])),stated,wall,planting,yards,strips_m:Object.fromEntries(cardinalEdges.map(e=>[e,strip[e]]))}});
  a.assumptions.push(onPlotLine(model)+'.');
  return model;
}
// Where the building stands on the stated plot and what this draft drew round it.
function onPlotLine(model) {
  const {w,d,strips_m:strip,wall}=model.meta.acs_apartment.on_plot, drawn=kind=>model.site.features.some(f=>f.kind===kind);
  const added=[...(model.site.boundary_wall?['سوراً بارتفاع '+metresAr(PLOT_WALL_M)+' م','بوابة للمشاة']:[]),...(drawn('path')?['ممشى إلى المدخل']:[]),
    ...(drawn('planter')||drawn('garden')?['تشجيراً']:[])].join(' و');
  const left=cardinalEdges.filter(edge=>strip[edge]>0).map(edge=>metresAr(strip[edge])+' م من '+sideAr[edge]).join('، و');
  return 'المبنى على أرضك '+sizeAr(w,d)+(left?': يبقى حوله '+left:' يغطيها كلها')+
    (added?'. وأضفنا إلى الرسم '+added+'، وهذه افتراضات منا للعرض':'')+
    (wall&&!model.site.boundary_wall?'. ولم نرسم سوراً لأن ما يبقى حول المبنى لا يتسع له':'')+(drawn('parking')?'، مع مواقف موازية للشارع':'. ولم نرسم مواقف للسيارات');
}

// `before`: the example as it was drawn before its last change, saved on a device untouched (guest-workspace.js).
export function apartmentSample({withSite=false,before=false}={}) {
  const model=design(20,25,3,3.4,'synthetic_sample',before?{layout:3}:{});
  return withSite?placeApartmentSample(model):model;
}

const numberWord={'واحد':1,'واحده':1,'اثنان':2,'اثنين':2,'ثلاث':3,'ثلاثه':3,'اربع':4,'اربعه':4,'خمس':5,'خمسه':5,'ست':6,'سته':6,'سبع':7,'سبعه':7,'ثمانيه':8,'ثماني':8,'ثمان':8,'تسعه':9,'تسع':9,'عشره':10,'عشر':10};
// Number words that can only be read reliably as digits in a dimension.
const dimensionWord='(?:(?:احد|احدى|اثنا|اثني|اثنتا|ثلاث|اربع|خمس|ست|سبع|ثمان|تسع)\\s*عشر|عشر(?:ه|ين|ون)?|(?:ثلاث|اربع|خمس|ست)(?:ين|ون)|ثلاثه|اربعه|خمسه|سته|سبعه|ثمانيه|تسعه)(?![ء-ي])';
const count='(\\d+|'+Object.keys(numberWord).sort((a,b)=>b.length-a.length).join('|')+')';
const asCount = value=>Number.isNaN(Number(value))?numberWord[value]:Number(value);
const decimal='(\\d+(?:\\.\\d+)?)';
function singleRequestedValue(values,label) {
  const unique=[...new Set(values.filter(value=>value!==undefined))];
  if(unique.length>1) unsupported('وردت قيم متعارضة تحدد '+label+' ('+unique.join(' و')+'). اختر رقماً واحداً لهذا الشرط ثم أعد التوليد.');
  return unique[0];
}

// A street's width («شارع عرضه ١٥ م») is neither the building's width nor part of its side.
// Live QA 2026-12-10: «الشارع جنوب الأرض بعرض 15 متر» beside «عرض المبنى 20 م» was refused as
// two building widths: a few words of where the street runs may come before its width.
const streetWhere='(?:\\s+(?!(?:ال)?(?:مبنى|عماره|بناء|بنايه)(?![ء-ي])|(?:ب|و)?عرض)[ء-ي]+){0,4}';
const withoutStreetWidth=text=>text
  .replace(new RegExp('(شوارع|شارعين|شارع)('+streetWhere+')\\s+(?:عرضه|عرضها|بعرض|عرض)\\s*[:=]?\\s*\\d+(?:\\.\\d+)?\\s*(?:مترا?|امتار|م(?![ء-ي]))?','g'),'$1$2')
  .replace(/(شوارع|شارعين|شارع)\s+(?:(?:عرضه|عرضها|بعرض|عرض)\s*[:=]?\s*)?\d+(?:\.\d+)?\s*(?:مترا?|امتار|م(?![ء-ي]))?/g,'$1');

function dimensions(text) {
  // Only the building introduction supplies exterior dimensions. Room goals
  // and numbered programme headings in subsequent paragraphs are unrelated.
  // A room's own size («الصالة 5 × 5 م», review 26) is never the building's.
  for(const size of roomSizes(text)) if(!notARoomSize.test(size.evidence)) text=text.replace(size.evidence,' '.repeat(size.evidence.length));
  text=text.replace(/(?:من\s+دون\s+|بدون\s+|بلا\s*|لا\s+(?:يوجد|توجد|اريد)\s+)(?:اي\s*)?(?:ال)?(?:فناء|حوش|باحه|courtyard|atrium)/g,'');
  text=withoutStreetWidth(text);
  const owner='(?:المبنى|العماره|البناء|البنايه)';
  // «والمبنى ٢٠×٢٥» and «عمارة سكنية أبعادها ٢٠×٢٥» also name the building's own size.
  const sizeOfBuilding=new RegExp('(?:ابعاد|مقاس|مسطح|بصمه|واجهه|عرض|طول|عمق)\\s+'+owner+
    '|(?:^|[\\s،.,])و?(?:ال)?(?:مبنى|عماره|بنايه)(?:\\s+سكني(?:ه)?)?\\s+(?:(?:ابعادها|ابعاده|مقاسها|مقاسه|بمقاس|بابعاد)\\s*)?(?=\\d)');
  // «قطعة ٢٠×٣٠» and deed («صك») dimensions describe the plot, not the building.
  const lotTerms=/(?:قطعه\s+(?:ال)?ارض|(?:^|[\s،.,])(?:ال)?قطعه(?:\s+(?:ال)?ارض)?(?![ء-ي])|(?:^|[\s،.,])(?:ال)?صك(?:ها|ه)?(?![ء-ي])|(?:على|ابعاد|مساحه)\s+(?:ال)?ارض|(?:^|[\s،.,])(?:ال)?ارض\s+(?=\d|بمقاس|بابعاد|مساحتها|مقاسها|عرضها|طولها|عمقها|واجههها))/;
  const opening=s=>s.split(/\n\s*\n|(?:مجلس|غرفه نوم|صاله عائليه|مطبخ|فناء|حوش|باحه|courtyard|atrium)/,1)[0].slice(0,650);
  const intro=opening(text), lot=lotTerms.exec(intro), building=sizeOfBuilding.exec(text);
  // The plot is context for the building, never its envelope.
  const plotPair=lot&&intro.slice(lot.index+lot[0].length).slice(0,30).match(new RegExp('^\\s*'+decimal+'\\s*(?:مترا?|امتار|م)?\\s*(?:[×x*]|في|بـ?)\\s*'+decimal));
  let plot=plotPair?{w:+plotPair[1],d:+plotPair[2]}:null;
  if(!plot&&lot) {
    const lots=dimensionMentions(intro).filter(m=>m.scope==='site'&&m.unit==='m');
    if(lots.length) plot={w:singleRequestedValue(lots.map(m=>m.sides[0]),'عرض الأرض'),
      d:singleRequestedValue(lots.map(m=>m.sides[1]),'عمق الأرض')};
  }
  if(!plot) {
    const land='(?:ال)?(?:ارض|قطعه)';
    const named=axis=>{
      const m=text.match(new RegExp('(?:'+axis+')\\s+'+land+'\\s*[:=]?\\s*'+decimal))||
        text.match(new RegExp(land+'\\s+(?:ب?(?:'+axis+')|(?:'+axis+')ها)\\s*[:=]?\\s*'+decimal))||
        text.match(new RegExp(land+'[^،.\\n]{0,25}?(?:'+axis+')ها\\s*[:=]?\\s*'+decimal));
      return m?+m[1]:undefined;
    };
    const plotWidth=named('عرض|واجهه'), plotDepth=named('عمق|طول');
    const area=text.match(new RegExp('(?:مساحه\\s+'+land+'|'+land+'\\s+مساحتها)\\s*[:=]?\\s*'+decimal));
    // A plot stated after the programme («بفناء داخلي 4 × 5 م على أرض 30 × 40 م») is past the introduction.
    const later=text.match(new RegExp('(?:^|[\\s،.,])(?:قطعه\\s+)?'+land+'\\s+(?:(?:بمقاس|بابعاد|مقاسها|ابعادها)\\s+)?'+decimal+'\\s*(?:مترا?|امتار|م)?\\s*(?:[×x*]|في)\\s*'+decimal));
    if(plotWidth!==undefined&&plotDepth!==undefined) plot={w:plotWidth,d:plotDepth};
    else if(later) plot={w:+later[1],d:+later[2]};
    else if(area) plot={area:+area[1]};
  }
  let scope=lot?intro.slice(0,lot.index):intro;
  // Later named building dimensions are admissible even if a separate lot or
  // room programme came first. Stop again at any following lot description.
  if(building&&building.index>=scope.length) scope+='، '+opening(text.slice(building.index)).split(lotTerms,1)[0];
  const metres='(?:مترا?|امتار|م)?';
  if(/\d\s*(?:قدم|اقدام|يارد|سم|سنتيمتر|مم|ملم|feet|foot|ft|cm|mm)/.test(scope))
    unsupported('أدخل أبعاد المبنى بالمتر لاستخدام التوزيع المحلي.');
  // «22,5» would otherwise be read as 22. Ask instead of truncating a dimension.
  if(/\d,\d{1,2}(?!\d)/.test(scope))
    unsupported('في الأبعاد رقم بفاصلة قد يكون كسراً عشرياً أو رقمين. اكتب الكسر بنقطة، مثل 22.5 م أو ٢٢٫٥ م، وافصل العرض عن العمق بـ ×.');
  const pair=scope.match(new RegExp(decimal+'\\s*'+metres+'\\s*(?:[×x*]|في|بـ?)\\s*'+decimal));
  // Dimensions written in words («مقاسها عشرين في خمسة وعشرين») must not fall back to defaults.
  if(!pair && !new RegExp('(?:عرض|واجهه|عمق|طول)(?:ها|ه)?(?:\\s+'+owner+')?\\s*[:=]?\\s*\\d').test(scope) &&
    (new RegExp(dimensionWord+'\\s*(?:مترا?\\s*)?(?:في|[×x*])\\s*'+dimensionWord).test(scope) ||
     new RegExp('(?:ابعاد|مقاس|مسطح|بصمه|عرض|عمق|طول|واجهه)(?:ها|ه)?(?:\\s+'+owner+')?\\s+'+dimensionWord).test(scope)))
    unsupported('اكتب عرض المبنى وعمقه بالأرقام وبالمتر، مثل عرض المبنى 24 م وعمقه 28 م.');
  function namedDimension(label,postfix,explicit){
    const before=new RegExp(label+'(?:ها|ه)?(?:\\s+'+owner+')?\\s*[:=]?\\s*'+decimal);
    const after=new RegExp(decimal+'\\s*'+metres+'\\s*(?:على\\s+)?(?:'+postfix+')');
    const values=[...scope.matchAll(new RegExp(before,'g')),...scope.matchAll(new RegExp(after,'g'))].map(m=>Number(m[1]));
    if(new Set(values).size>1) unsupported('وردت أبعاد متعارضة للمبنى. حدّد عرضاً وعمقاً واحدين بالمتر.');
    if(!values.length&&explicit.test(scope))
      unsupported('اكتب عرض المبنى وعمقه بالأرقام وبالمتر، مثل عرض المبنى 24 م وعمقه 28 م.');
    return values[0];
  }
  const w=namedDimension('(?:عرض|واجهه)','عرضا?|واجهه',/عرض\s+(?:المبنى|العماره)|(?:عرضه|عرضها)\s/);
  const d=namedDimension('(?:عمق|طول)','عمقا?|طولا?',/(?:طول|عمق)\s+(?:المبنى|العماره)|(?:طوله|طولها|عمقه|عمقها)\s/);
  if(pair&&((w!==undefined&&w!==+pair[1])||(d!==undefined&&d!==+pair[2])))
    unsupported('وردت أبعاد متعارضة للمبنى. حدّد عرضاً وعمقاً واحدين بالمتر.');
  // Repeated, explicitly named building dimensions remain binding after the
  // introduction, while room and courtyard sizes cannot become the envelope.
  const buildingQualifier='\\s+'+owner+'(?:\\s+الخارجيه?)?\\s*[:=]?\\s*';
  const namedValues=axis=>[...text.matchAll(new RegExp(axis+buildingQualifier+decimal,'g'))].map(m=>Number(m[1]));
  const namedSizes=[...text.matchAll(new RegExp('(?:ابعاد|مقاس|بصمه)'+buildingQualifier+decimal+'\\s*'+metres+'\\s*(?:[×x*]|في)\\s*'+decimal,'g'))];
  return {
    width:singleRequestedValue([w,pair?+pair[1]:undefined,...namedValues('(?:عرض|واجهه)'),...namedSizes.map(m=>+m[1])],'عرض المبنى'),
    depth:singleRequestedValue([d,pair?+pair[2]:undefined,...namedValues('(?:عمق|طول)'),...namedSizes.map(m=>+m[2])],'عمق المبنى'),
    plot,plotMentioned:Boolean(lot)
  };
}

// «أرضي وأول وثاني وثالث» lists every occupied floor: count them instead of assuming three.
const floorOrdinals=['اول','ثان','ثالث','رابع','خامس'];
function listedFloorCount(text) {
  const item='(?:(?:ال)?(?:دور|طابق)\\s+)?(?:ال)?';
  const list=text.match(new RegExp('(?:^|[\\s،.,:])'+item+'ارضي((?:\\s*(?:[،,+]\\s*)?و?\\s*'+item+'(?:اول|ثان(?:ي)?|ثالث|رابع|خامس)(?![ء-ي]))+)','d'));
  if(!list) return undefined;
  // «أرضي وأول وثاني، الدور الثالث مو لازم»: a floor he rules out after the list is none of it (FB-04 round 4, F6).
  const kept=floorsKept(text,list.indices[1][0],list.indices[1][1]);
  if(!kept) return undefined;
  const named=[...list[1].matchAll(/(اول|ثان|ثالث|رابع|خامس)/g)].map(m=>m[1]).slice(0,kept);
  return named.every((name,i)=>name===floorOrdinals[i]) ? 1+named.length : undefined;
}

function occupiedFloorCount(text) {
  const counts=[],intro=text.split(/\n\s*\n/)[0];
  const numberPhrase=new RegExp(count+'\\s*(?:ادوار|طوابق|floors|storeys)|(?:دورين|دوران|طابقين|طابقان)(?![ء-ي])|(?:دور|طابق)\\s+واحد|(?<![ء-ي])(?:(?:دور|طابق)\\s+)?ارضي\\s+(?:فقط|بس)(?![ء-ي])|(?<![ء-ي])(?:دور|طابق)\\s+ارضي\\s+واحد|عدد\\s+(?:ال)?(?:ادوار|طوابق)\\s*[:=]?\\s*'+count+'(?![ء-ي\\d])','g');
  for(const match of text.matchAll(numberPhrase)) {
    const before=text.slice(0,match.index),after=text.slice(match.index+match[0].length);
    // "في الدورين الأول والثاني" describes access, not an occupied count.
    if(!(match[1]??match[2])&&(match.index>=intro.length || /(?:ال|(?:كل|مخطط|توزيع|عزل|اختيار)\s+)$/.test(before))) continue;
    const stated=match[1]??match[2];
    // «فيلا أرضي فقط»، «دور أرضي واحد»: one storey, as the brief check reads it (FB-04 round 4, F5).
    const countValue=stated?asCount(stated):match[0].endsWith('واحد')||/ارضي/.test(match[0])?1:2;
    // «أرضي + دورين», «ثلاثة أدوار غير/بدون/عدا الأرضي» add the ground floor to the count.
    const addsGround=/(?:^|[\s،.,])(?:ال)?ارضي\s*[,،]?\s*(?:و\s*(?:(?:فوقه|فوقها)\s*)?|زائد\s*|\+\s*|بالاضافه\s+الى\s*)$/.test(before) ||
      /^(?:\s+(?:علويه?|اضافيه?))?\s+فوق(?:ه|ها|(?:\s+(?:(?:الدور|الطابق)\s+)?الارضي))/.test(after) ||
      /^\s+(?:غير|بدون|دون|عدا|ماعدا|ما\s+عدا|بخلاف|من\s+غير|من\s+دون|علاوه\s+على|بالاضافه\s+الى|زائد|\+)\s*(?:(?:ال)?(?:دور|طابق)\s+)?(?:ال)?ارضي/.test(after) ||
      // «ثلاث أدوار والأرضي»: the ground floor is named in addition to the count.
      /^\s+و\s*(?:(?:ال)?(?:دور|طابق)\s+)?الارضي(?![ء-ي])/.test(after) ||
      // «بالإضافة للأرضي», «علاوة على الدور الأرضي».
      /^\s+(?:بالاضافه|اضافه|علاوه)\s+(?:(?:الى|على)\s+(?:ال)?|لل)(?:(?:دور|طابق)\s+(?:ال)?)?ارضي(?![ء-ي])/.test(after);
    const inclusive=/^\s+(?:تشمل|تتضمن|شامله?|بما\s+فيها?|مع)(?:\s+(?:الدور|الطابق))?\s+(?:ال|لل)ارضي/.test(after);
    if(addsGround&&inclusive) unsupported('ذكرت الأرضي منفصلاً ثم شملته في العدد. حدّد إجمالي الأدوار شاملاً الأرضي، أو اذكر الأدوار التي تعلوه.');
    counts.push({value:countValue+(addsGround?1:0),ground:addsGround?'added':inclusive?'stated_inclusive':'read_inclusive'});
  }
  const value=singleRequestedValue(counts.map(c=>c.value),'إجمالي الأدوار شاملة الأرضي');
  if(value===undefined) return undefined;
  const ground=['added','stated_inclusive','read_inclusive'].find(rule=>counts.some(c=>c.ground===rule));
  return {value,ground};
}

const directions={شمال:'N',شرق:'E',جنوب:'S',غرب:'W'};
const directionWord='(شمال|شرق|جنوب|غرب)(?:ي(?:ه)?|ا)?';
// «غيّر المدخل وخله من الشرق»: an imperative with the entrance as its pronoun may sit before the side.
// So may what is said of the wish itself: «المدخل المفروض يكون من الجنوب», «المدخل: الغرب», «أغير مكان المدخل ويصير من الشرق».
const orientationPrefix='(?:(?:ال|لل|ب)?(?:مبنى|عماره|بنايه|شارع|رئيسي|واحد|مدخل|واجهه|جهه|ناحيه|طرف|منتصف|وسط|اتجاه)|و?[يت](?:كون|صير|فتح|طل|نقل|تحول)|من|في|على|الي|الى|نحو|باتجاه|بالاتجاه|علي|و?(?:خلي|خل|اجعل|حط|ابي|ابغي|ابغى|ابغا|اريد|نبي)(?:ه|ها)'
  +'|و?(?:المفروض|لازم|لابد|يفضل|الافضل|الاحسن|عندي|عندنا|بس|فقط|مكان|موقع|الجديد|غلط|خطا)|[:=])\\s*';
// A comma or a dash goes on to the next clause only where no side is read without it, and only where that clause is the wish
// («المدخل غلط، المفروض من الجنوب») or the side alone («الشارع - شرق»): «على شارع 25، غرب الرياض» states no side.
const SIDE_WORD=directionWord.replace('(','(?:');
const pastMark=orientationPrefix.replace(/\)\\s\*$/,'|[،,–—-](?=\\s*(?:و?(?:المفروض|لازم|لابد|يفضل|الافضل|الاحسن|(?:خلي|خل|اجعل|حط|ابي|ابغي|ابغى|ابغا|اريد|نبي)(?:ه|ها))(?![ء-ي])|(?:(?:من|على|في|الى)\\s+)?(?:(?:ال)?(?:جهه|ناحيه)\\s+)?(?:ب?ال)?'
  +SIDE_WORD+'\\s*(?:[.؛;!؟?\\n]|$|[،,](?!\\s*و?(?:من\\s+)?(?:ال)?'+SIDE_WORD+')))))\\s*');
// «على شارع واحد فقط شمال الرياض»: past a word this reader did not look past before, a bare side with a city after it is the city's.
const LONG_READ=/^(?:مدخل|دخول|واجهه|شارع)(?:ها|ه)?\s*(?:(?:(?:ال|لل|ب)?(?:مبنى|عماره|بنايه|شارع|رئيسي|واحد|مدخل|واجهه|جهه|ناحيه|طرف|منتصف|وسط)|يكون|تكون|من|في|على|الي|الى|نحو|باتجاه|بالاتجاه|علي|و?(?:خلي|خل|اجعل|حط)(?:ه|ها))\s*){0,10}[ء-ي]+$/;
const OF_A_CITY=/^[^\S\n]+(?:مدينه\s+)?(?:الرياض|جده|مكه|المدينه|الدمام|الخبر|الظهران|الطائف|تبوك|ابها|حائل|بريده|القصيم|جازان|نجران|الجبيل|ينبع|الاحساء|الهفوف|عرعر|سكاكا|الباحه|الخرج|القطيف)(?![ء-ي])/;
// So is the neighbour's or the garden's: «على شارع واحد فقط، الشرق جار» with no comma. Past those words a side is the entrance's only
// where its clause ends there, or goes on with what may be said of an entrance.
const LOOSE=/(?:^|[\sء-ي])(?:فقط|بس|عندي|عندنا)\s|[^\s]\s+[^\s]+\s*[:=]/, ENDS_THERE=new RegExp('^\\s*(?:$|[،,.؛;:!؟?()\\[\\]\\n«»"/–—-]|\\d|و(?!\\s*(?:من\\s+)?(?:(?:ال)?(?:جهه|ناحيه)\\s+)?(?:ال)?'+SIDE_WORD+')|(?:ب?عرض(?:ه|ها)?|مع|بس|فقط|لو|اذا|عشان|علشان|لان(?:ه|ها)?|حسب|على|في|شارع|الشارع|طريق|مباشره|لو|من\\s+(?:فضلك|الوسط|المنتصف|وسط|منتصف)|بدل|بدلا|وليس|مو|مب|مش|لا|او)(?![ء-ي]))');
const NEIGHBOUR=/^[^\S\n]+(?:جار|جارنا|جيران|مسجد|حديقه|قطعه|مبنى|مدرسه|عماره|ارض|ملك|بيت|فيلا)(?![ء-ي])/;
const notItsSide=(said,after)=>!LONG_READ.test(said)&&(/\s(?:شمال|شرق|جنوب|غرب)$/.test(said)&&OF_A_CITY.test(after)||/[:=]/.test(said)&&NEIGHBOUR.test(after)&&!/^\s+[ء-ي]+\s+من\s/.test(after)||LOOSE.test(said)&&(NEIGHBOUR.test(after)||/(?:شمال|شرق|جنوب|غرب)$/.test(said)&&!ENDS_THERE.test(after)));
// A deed's borders are pasted a line each: «شمالا شارع 15», then «جنوبا قطعة 13». The street stays on its own line.
const BORDER_LINE=new RegExp('\\n(?=[^\\S\\n]*(?:من\\s+)?(?:(?:ال)?(?:جهه|ناحيه)\\s+)?(?:ال)?'+SIDE_WORD+'[ء-ي]*[^\\S\\n]*:?[^\\S\\n]*(?:(?:عليه|عليها|فيه|فيها|يحده|يحدها)\\s+)?(?:جار|جارنا|جيران|قطعه|ارض|ملك|مسجد|مدرسه|حديقه|ممر|مواقف)(?![ء-ي]))','g');
// «لا تجعل المدخل من الشمال» rules a side out (a negation is a requirement); it was read as asking for it.
const SIDE_REFUSED=/(?:^|[\s،.,])(?<!(?:ليش|ليه|لماذا)\s+)و?(?:لا\s+(?:تجعل|تخلي?|تحط|تضع|تكون?|يكون|اريد|ابي|نبي|ابغ[يى])|ما\s+(?:ابي|ابغ[يى]|اريد|نبي|ودي)|ليست?|مو|مب|مش|بدون|بلا|من\s+(?:دون|غير))(?:\s+(?:ان\s+)?(?:يكون|تكون))?\s+(?:ال)?$/;
// What rules a thing out, and a wish between it and the verb: «لا», «بدون», «ما ابيك …», «لا اريد ان …».
// «ليش ما تخلي المدخل من الجنوب؟» asks for it; «ليش تحذف الفناء؟» does not.
const NO_WISH='|(?:لا|ما)\\s+(?:ا?ن?حب|ا?ن?فضل|ا?ن?رغب|ا?وافق|نوافق|احبذ|نحبذ)|ا?ن?رفض|ممنوع|مرفوض';
const WHY='(?:ليش|ليه|لماذا)', NOT_THIS='(?!'+WHY+'\\s+(?:ما|لا)\\s)(?<!'+WHY+'\\s+)(?:لا|ما|مو|مب|مش|ليس|'+WHY+'|عدم|ممنوع|يمنع|تجنبي?|بدون|بلا|دون|من\\s+(?:غير|دون))\\s+', WISH='(?:ا?ن?ريد|ا?ن?بي|ا?ن?بغ[يىا]|ودي|ودنا|حاب|حابين|لازم|ضروري|مطلوب|المطلوب|قصدي|قصدنا)(?:كم|ك)?\\s+(?:ان(?:كم|ك|ي|نا)?\\s+)?';
// «لا تنقل المدخل للجنوب», «لا يصير المدخل من الغرب»: ruled out too. «لا تنقل المدخل من الشمال» keeps it where it is.
const MOVES='[تني]?(?:نقل|غير|حول|بدل|حرك|لف|دور|وجه)(?:ي|وا|و|ون)?|تغيير|تحويل|تحريك';
const MOVE_REFUSED=new RegExp('(?<![ء-ي])(?:و|ف)?'+NOT_THIS+'(?:'+WISH+')?(?:(?:ما|احد|حد|يتم)\\s+)?(?:'+MOVES+')\\s+(?:(?:مكان|موقع|جهه|اتجاه)\\s+)?(?:ال)?$');
const BECOMES_REFUSED=new RegExp('(?<![ء-ي])(?<!'+WHY+'\\s+)(?:و|ف)?(?:لا|ما)\\s+(?:'+WISH+')?(?:[تي](?:صير|كون)|[تن](?:خلي|خلو|خلون|حط|حطو|حطون|جعل|جعلو|جعلون|ضع|ضعون|سوي|سوون|فتح|فتحون|رسم))\\s+(?:(?:مكان|موقع|جهه|اتجاه)\\s+)?(?:ال)?$');
const UNWELCOME=new RegExp('(?<![ء-ي])(?:و|ف)?(?:'+NO_WISH.slice(1)+')\\s+(?:(?:ان|ب|في)\\s+)?(?:(?:يكون|يصير)\\s+)?(?:ال)?$');
// «اياك تنقل المدخل للجنوب», «ما يحتاج ننقل …», «لا داعي لنقل …»: ruled out as the court's removal is (ruledOut).
const MOVE_VERB=new RegExp('(?<![ء-ي])(?:ل|ب)?(?:[تني](?:نقل|غير|حول|بدل|حرك|لف|دور|وجه)(?:ي|وا|و|ون)?|نقل|تغيير|تحويل|تحريك)\\s+(?:(?:مكان|موقع|جهه|اتجاه)\\s+)?(?:ال)?$');
function moveRuledOut(target,index) {
  const verb=target.slice(0,index).match(MOVE_VERB);
  return !!verb&&ruledOut(clauseBefore(target,verb.index)).from!==undefined;
}
const SIDE_RULED_OUT=new RegExp('(?:مدخل|دخول)(?:ها|ه)?\\s+(?:الرئيسي\\s+)?(?:(?:لا|ما)\\s+(?:يكون|تكون|يفتح|يصير|ينتقل|ينقل|تنقله|تغيره|تحوله|نبيه|ابيه|اريده)|ليس|مو|مب|مش)\\s+(?:'+orientationPrefix+'){0,4}(?:ب?ال|لل)?'+directionWord,'g');
// «المدخل من الجنوب ما ابيه», «... مرفوض»: said after the side, where the clause ends or another wish follows. «ما ابيه ضيق» is of its width.
const SIDE_UNWANTED=new RegExp('(?:مدخل|دخول)(?:ها|ه)?\\s+(?:'+orientationPrefix+'){0,4}(?:ب?ال|لل)?'+directionWord+'(?=[^\\S\\n]+(?:ما\\s+(?:ا?ن?بيه|ا?ن?بغ[ياى]ه|ا?ن?ريده)|(?:مرفوض|ممنوع)(?!\\s+غيره)|(?:غير|مو|مب|مش)\\s+مطلوب)(?:\\s+(?:ابدا?|نهائيا|اصلا|هناك))?\\s*(?:[،,.؛;!؟?\\n]|$|و[ء-ي]|(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|خلي?|حطي?|اجعل|انقل|غير|حول)(?:ه)?\\s))','g');
const SIDE_INSTEAD=new RegExp('^\\s*[،,.]?\\s*(?:(?:بل|و?انما|و?لكن|و?(?:خله|خليه|اجعله|حطه|ابيه|ابغاه|ابغيه|اريده))\\s+(?:'+orientationPrefix+'){0,4}|(?:من|في|الى)\\s+(?:'+orientationPrefix+'){0,3})(?:ب?ال|لل)?'+directionWord);
const SIDE_NEITHER=new RegExp('^\\s*[،,]?\\s*ولا\\s+(?:من\\s+)?(?:ال)?'+directionWord);
const HEAD_OF_CLAUSE=/(?:^|[.،,؛;:!؟?\n()«»"–—-]|(?<![ء-ي])(?:(?:و|ف)?(?:ممكن|ياليت|ليت|لو\s+سمحت|من\s+فضلك|بس|لكن|ثم|خلاص|الان|الحين|ا?ن?بي(?:ك|كم)?|ا?ن?بغ[يىا](?:ك|كم)?|ا?ن?ريد(?:ك|كم)?|ودي|ودنا|لازم|المفروض)))\s*(?:(?<![ء-ي])(?:و|ف))?$/;
function entranceDirection(text,now) {
  // A side offset is a different plan, not a cardinal rotation. Do not silently
  // return a centred entrance for a request to move it along the same facade.
  if(/(?:مدخل(?:\s+(?:المبنى|العماره|الرئيسي))?|المدخل)[^،.!؟\n]{0,80}(?:يمين|يسار|(?:في|عند)\s+(?:ال)?(?:زاويه|ركن))/.test(text))
    unsupported('يدعم هذا التوزيع مدخلاً في منتصف الواجهة المختارة. نقل المدخل إلى يمين الواجهة أو يسارها يحتاج إلى توزيع آخر.');
  const edges=new Set(), refused=new Set();
  // «المدخل من الشرق ومدخل من الغرب للخدمة»: the second is another entrance, where the first has a side of its own.
  const second=text.replace(new RegExp(SIDE_THEN_USE,'g'),match=>' '.repeat(match.length)), main=new RegExp('(?:مدخل|دخول)[^\\n]{0,40}'+SIDE_WORD).test(second)?second:text;
  const target=withoutStreetWidth(main.replace(BORDER_LINE,' ؛ ')).replace(new RegExp('من\\s+(?:جهه\\s+)?(?:ال)?'+directionWord+'\\s+(?:الي|الى|ل(?=ل?(?:شمال|شرق|جنوب|غرب)))\\s*','g'),'الى ');
  const stated=(between,what='مدخل|دخول|واجهه|شارع')=>new RegExp('(?:'+what+')(?:ها|ه)?\\s*(?:'+between+'){0,10}(?:ب?ال|لل|ب|ل)?'+directionWord,'g');
  // «لا أريد المدخل من الشمال ولا من الشرق، من الجنوب»: two sides ruled out, and the one asked for.
  const ruleOut=match=>{
    refused.add(directions[match[1]]);
    let rest=target.slice(match.index+match[0].length), neither;
    while((neither=rest.match(SIDE_NEITHER))) { refused.add(directions[neither[1]]); rest=rest.slice(neither[0].length); }
    const instead=rest.match(SIDE_INSTEAD);
    if(instead) edges.add(directions[instead[1]]);
  };
  // «لف العمارة للشرق», «وجه المبنى شرقي» at the head of its clause or after a wish; never inside «خلف العمارة من الشمال».
  const sides=between=>[...target.matchAll(stated(between)),...[...target.matchAll(stated(between,'(?:لف|لفي|وجه|وجهي|دور)[^\\S\\n]+(?:ال)?(?:مبنى|عماره|بنايه)'))].filter(match=>HEAD_OF_CLAUSE.test(target.slice(0,match.index)))];
  const plainly=sides(orientationPrefix);
  for(const match of plainly.length?plainly:sides(pastMark)) {
    // A refusal is said on the same line: «ملحق: بدون», then «المدخل من الجنوب», asks for the south.
    const before=target.slice(Math.max(0,match.index-40),match.index).split('\n').pop();
    if(SIDE_REFUSED.test(before)||BECOMES_REFUSED.test(before)||UNWELCOME.test(before)||((MOVE_REFUSED.test(before)||moveRuledOut(target,match.index))&&/\s(?:الي|الى|ل)\s*(?:(?:ال|لل)?(?:جهه|ناحيه)\s+)?(?:ال|لل|ل)?[ء-ي]+$|\sلل?[ء-ي]+$/.test(match[0]))) {
      ruleOut(match);
      continue;
    }
    const after=target.slice(match.index+match[0].length);
    if(notItsSide(match[0],after)) continue;
    edges.add(directions[match[1]]);
    const alternative=after.match(new RegExp('^\\s*(?:او|و|/)\\s*(?:ال)?'+directionWord+'(?!\\s+(?:جار|جيران)(?![ء-ي]))'));
    if(alternative) edges.add(directions[alternative[1]]);
  }
  // «ليش المدخل مو من الجنوب؟» asks for it: no side is ruled out there.
  for(const match of target.matchAll(SIDE_RULED_OUT)) if(!new RegExp(WHY+'\\s+(?:ال)?$').test(target.slice(0,match.index))) ruleOut(match);
  for(const match of target.matchAll(SIDE_UNWANTED)) ruleOut(match);
  const english=[...target.matchAll(/\b(north|east|south|west)(?:[- ]facing|ern)?\s+(?:street|facade|entrance)\b|\b(?:entrance|main door|facade|street)\s+(?:(?:to|on|from|facing|at|is|be|should|in|the|side)\s+){0,5}(north|east|south|west)\b/g)], ofEntrance=english.filter(match=>/entrance|main door/.test(match[0]));
  // «south facing entrance, east street is a side road»: the entrance's own side goes first.
  for(const match of ofEntrance.length?ofEntrance:english)
    (/(?:do\s+not|don'?t|never|without)\s+[a-z]+\s+(?:the\s+)?(?:main\s+)?$/.test(target.slice(Math.max(0,match.index-40),match.index))?refused:edges).add({north:'N',east:'E',south:'S',west:'W'}[match[1]??match[2]]);
  // «فناء 5×6 ولا تنقل المدخل للجنوب»: it stays where it is, beside a change that is asked for.
  if(now&&refused.size&&!edges.size&&!refused.has(now)) return undefined;
  if(refused.size&&(!edges.size||[...edges].some(edge=>refused.has(edge))))
    unsupported('لا تريد المدخل من '+[...refused].map(edge=>sideAr[edge]).join(' ولا من ')+'. اكتب الجهة التي تريده منها: '+
      cardinalEdges.filter(edge=>!refused.has(edge)).map(edge=>sideAr[edge]).join(' أو ')+'.');
  if(edges.size>1) unsupported('ذكرت أكثر من جهة للمدخل أو واجهة الشارع. حدّد جهة واحدة للمدخل الرئيسي.');
  if(edges.size && /(?:شمال|جنوب)(?:ي(?:ه)?)?\s*(?:ال)?(?:شرق|غرب)/.test(target))
    unsupported('يدعم هذا المخطط مدخلاً على إحدى الواجهات الأربع. اختر الشمال أو الشرق أو الجنوب أو الغرب.');
  return [...edges][0];
}

// «حوش خلفي/أمامي/جانبي» is, in Saudi usage, the open yard on the plot beside the building,
// not a courtyard inside it (outside test team, launch round 4: «بدرج مركزي وحوش خلفي» was
// refused with a message about a side or covered courtyard). «فناء خلفي/أمامي» reads the
// same way; «فناء جانبي» only when the brief puts it outside the building. Internal
// courtyards («فناء داخلي/وسطي/مفتوح للسماء») keep their own path.
const yardSides={خلفي:'rear',خلف:'rear',وراء:'rear',ورا:'rear',امامي:'front',امام:'front',قدام:'front',جانبي:'side',جانب:'side',جنب:'side',خارجي:'outside'};
const yardPattern=new RegExp('(?<![ء-ي])(?:و|ب|ل|ف)?(?:ال)?(حوش|فناء|باحه)\\s+(?:(?:في|من|على)\\s+)?(?:ال)?('+
  Object.keys(yardSides).sort((a,b)=>b.length-a.length).join('|')+')(?:ه)?(?![ء-ي])','g');
const outsideCue=/^[^،.\n]{0,30}?(?:خارج\s+(?:ال)?(?:مبنى|عماره|بنايه)|(?:في|من|على)\s+(?:ال)?ارض|للارض|(?:خلف|امام|قدام|بجانب|جنب|جانب)\s+(?:ال)?(?:مبنى|عماره|بنايه))/;
const yardNegated=/(?:لا\s+(?:يوجد|توجد|اريد|ابي|نبي|يتضمن|يشمل)\s+|بدون\s+|بلا\s*|من دون\s+|دون\s+|احذف\s+|ازل\s+|شيل\s+|ما ابي\s+|(?:no|without)\s+)(?:اي\s*)?$/;
function yardMatches(text) {
  const found=[];
  for(const match of String(text).matchAll(yardPattern)) {
    const [whole,noun,word]=match, kind=yardSides[word];
    // «فناء جانبي» may be a light court beside the stair: a yard only when said to be outside.
    if(noun!=='حوش'&&kind==='side'&&!outsideCue.test(text.slice(match.index+whole.length))) continue;
    found.push({index:match.index,length:whole.length,kind,noun,negated:yardNegated.test(text.slice(Math.max(0,match.index-24),match.index))});
  }
  return found;
}
// The yards the visitor asked for, in the order first asked; a removed yard is not one.
function yardChoice(text) {
  const kinds=[];
  for(const item of yardMatches(text)) if(!item.negated&&!kinds.includes(item.kind)) kinds.push(item.kind);
  return kinds;
}
// The text without its yard phrases, so that the courtyard reading never sees them.
function withoutYards(text) {
  let out=String(text);
  for(const item of yardMatches(text).reverse()) out=out.slice(0,item.index)+' '+out.slice(item.index+item.length);
  return out;
}
const yardLabel={rear:'الحوش الخلفي',front:'الحوش الأمامي',side:'الحوش الجانبي',outside:'الحوش'};
const yardWhere={rear:'خلفه',front:'أمامه',side:'بجانبه',outside:'حوله'};

// The court is taken away only where that is asked for: an order («احذف الفناء»), a wish before the verb («ابيك تحذف», «ممكن
// نلغي»), or the removal said alone («حذف الفناء»). Ruled out («لا تحذف», «اياك تحذف», «ما يحتاج نحذف»), asked about («هل تنصح
// نحذف», «كم تكلفه حذف») or in doubt, it stays (two checkers, 27 December).
const COURT_NOUN='(?:فناء|افنيه|حوش|باحه|courtyard|atrium)', BETWEEN='(?:(?:لي|لنا|منه|منها|من|هذا|كل|كامل|اي|ابدا|نهائيا|فيها|فيه|بها|به|the|a|any|my)\\s+){0,2}';
const TAKES_AWAY=new RegExp('(?<![\\p{L}\\p{N}_])(?:و|ف|ب|ل|ال)?(?<verb>[اتني]?(?:ن|ت)?(?:حذف|شيل|لغي|زيل)(?:ي|وا|و|ون)?|الغ(?:ي|وا|و)?|ازل|الغاء|ازاله|تخلص|remov(?:e|ing)|delet(?:e|ing))\\s+'+BETWEEN+'(?=(?:ال)?'+COURT_NOUN+')','gu');
const TOLD=/^(?:احذف|شيل|الغ|ازل|ازيل|remove|delete)(?:ي|وا|و)?$/, SAID_ALONE=/^(?:حذف|شيل|الغاء|ازاله)$/, WE_DO=/^[تن](?:حذف|شيل|لغي|زيل)(?:وا|ون|ي)?$/;
const AGAINST=/^[وف]*(?:لا|ما|لم|لن|ضد|ماله|مالها|مافي|مافيه|مو|مب|مش|مهو|ماهو|ليس|ليست|لست|عدم|بدون|بلا|بلاش|دون|ممنوع|يمنع|مستحيل|تجنبي?|احذر(?:ي|وا)?|اياك(?:م|ن)?|حذاري?|اوع[ىي]|انتبه(?:ي|وا)?|ا?ن?رفض|مرفوض|خايف|no|never|not|don['’]?t|without)$/;
const NOT_AGAINST=/(?:^|\s)(?:[وف]?(?:لا|ما|مو|مب|مش|ماهو|مهو)\s+(?:مانع|المانع|بد|مشكله|باس|يخالف|يضر|غلط|(?:عندي|عندنا|عندك|في|فيه|يوجد)\s+(?:مانع|مشكله)|يمنع|تنس(?:ى|ي|وا|ون|ين)?)|(?:مافي|مافيه)\s+(?:مانع|مشكله)|[وف]?(?:ليش|ليه|لماذا)\s+(?:ما|لا))$/;
/* A negation rules a verb out only where it stands on that verb: directly before it, or with one wish or one need between them
   («لا تحذف», «ما ابيك تحذف», «لا داعي لنقل»). «ما عليك امر تنقل المدخل», «المساحة ما تكفي احذف الفناء» and «ما عندي تعديل غير نقل المدخل»
   say it of something else (checker, 27 December: a search through the clause refused what he had asked for). */
const FILLER=/^(?:ان|انك|انكم|اني|اننا|انه|من|منك|منكم|لك|لكم|على|الى|في|بس|الان|الحين|احد|حد|يتم|تتم|ابدا|عاد|اصلا|ابد|مره|لو|سمحت|سمحتم|فضلك|كذلك|ايضا|عندي|عندنا|لدي|فكره|موضوع|مساله|قرار|to|ever|the|you)$/;
const A_NEED=/^(?:داعي|حاجه|ضروره|سبب|معنى|يحتاج|تحتاج|نحتاج|يستاهل|يستحق|شرط|معناه|موافق|موافقين|يصير|يجوز|[تن]?(?:قوم|فكر|حاول)(?:ي|وا|و|ون)?|ا?ن?نصح(?:ك|كم)?|need|want|wish|plan)$/, OF_THE_NEED=/^(?:له|لها|فيه|فيها|به|في|اي|عندي|عندنا|انا|احنا|ارى|اشوف|يوجد|هناك|عاد|ابدا|اصلا|any|is|there)$/;
const A_WISH=/^[وف]?(?:[يت](?:بي|بغ[ىي]|ريد|بون|بغون|ريدون)|ا?ن?ريد|ا?ن?بي|ا?ن?بغ[يىا]|ودي|ودنا|بغيت|ممكن|يمكن|[اتن]قدر|لازم|ضروري|مطلوب|المطلوب|محتاج|محتاجين|حاب|حابين|ا?ن?حب|ا?ن?فضل|ا?ن?رغب|ا?ن?طلب|ا?ن?حتاج|ا?ن?رجو|ا?ن?تمنى|ا?ن?قترح|قررت|قررنا|قصدي|قصدنا|هدفي|نيتي|قلت|قلنا|طلبت|طلبنا|ا?ن?توقع|ا?ن?ظن|ا?وافق|نوافق|احبذ|نحبذ|ا?ن?[ؤو]يد|ناوي|ناوين|راح)(?:ك|كم)?$/;
// «ما ابي احذف الفناء», «هل اقدر احذف الفناء؟»: his own act, and no order.
const HIS_ACT=/^(?:ان|اني|انا|ا?ن?ريد|ا?ن?بي|ا?ن?بغ[يىا]|اقدر|ودي|ناوي|راح|ممكن|رايك|رايكم|لو|قصدي|هدفي|نيتي|كنت|اعرف|اتوقع|اظن|افكر|احاول|احب|افضل|احتاج|قلت|قلنا|طلبت|طلبنا|لك|لكم|منك|منكم)$/;
const ASKED_ABOUT=/(?:^|\s)(?:و|ف)?(?:هل|كيف|كم|متى|وش|ايش|شو|ليش|ليه|لماذا|اذا|ما\s+(?:راي(?:ك|كم)|(?:ال)?(?:فائده|فايده|جدوى|تكلفه|سعر)))(?=\s)/, A_QUESTION=/^(?:و|ف)?(?:هل|كيف|كم|متى|وش|ايش|شو|ليش|ليه|لماذا|اذا)$/;
const WISHED=/(?:^|\s)(?:و|ف)?(?:ا?ن?ريد|ا?ن?بي|ا?ن?بغ[يىا]|ودي|ودنا|ودك|بغيت|ممكن|يمكن|[اتن]قدر|تقدرون|تستطيع|ياليت|يا\s+ليت|ليت|لازم|لابد|المفروض|مطلوب|المطلوب|ا?ن?رجو|الرجاء|رجاء|يرجى|ا?ن?حتاج|محتاج|محتاجين|حاب|حابين|ا?ن?حب|ا?ن?فضل|الافضل|الاحسن|ا?ن?طلب|ا?ن?رغب|طلبي|ا?ن?تمنى|ا?ن?قترح|قررت|قررنا|خلنا|خلينا|خلونا|[يت](?:بي|بغ[ىي]|ريد|بون|بغون|ريدون)|لو\s+سمحت(?:م|ي|وا)?|لا\s+هنتو?ا?|عليك(?:م)?\s+امر|تكفى|تكفون|فضلا|بالله|الله\s+ي[ء-ي]+(?:ك|كم)|(?<!(?:لا|ما)\s)يا\s*(?:اخ(?:ي|وي|وان|واني)?|مهندس|بشمهندس|استاذ|شباب|جماعه|غالي|طيب)|طيب|خلاص|مع|ثم|بعدين|بعدها|تعديل|التعديل|ضروري|please)(?:ك|كم)?(?:\s+(?:ان|انك|انكم|اني|اننا|من|منك|منكم|على|الى|في|بس|الان|الحين|لو|سمحت|سمحتم|فضلك|كذلك|ايضا|تعديل))*\s*$/;
const NOT_AFTER=/^(?:ال)?[a-zء-ي]+(?:[^\S\n]+(?:ال)?داخلي)?[^\S\n]+(?:غير|ما|ماله|مالها|مو|مب|مش|لا|ليس|مرفوض|ممنوع|مستحيل|افضل|احسن|يحتاج|يكلف|صعب|خطا|غلط)(?![ء-ي])/;
/* «نحذف الفناء» and «حذف الفناء» are an order only where nothing after them is a choice, a doubt or a no: «نحذف الفناء ولا نخليه», «نحذف
   الفناء بكرة», «حذف الفناء: لا» keep it (checker, 27 December: whatever followed, the court went). */
const THE_COURT='^(?:ال)?[a-zء-ي]+(?:[^\\S\\n]+(?:ال)?داخلي(?:ه)?)?';
const OR_NOT=new RegExp(THE_COURT+'[^.!\\n]{0,60}?\\s(?:ولا\\s+(?:لا|كيف|وش|ايش|شلون|[نت]?(?:خل|ترك|بق|صغر|كبر|وسع|غط|سقف)[ء-ي]*ه)|والا|او\\s+(?:لا|[نت]?(?:خل|ترك|بق|صغر|كبر|غط|سقف)[ء-ي]*)|ام(?:\\s+[ء-ي]+)?)(?![ء-ي])');
const ANSWERED_NO=new RegExp(THE_COURT+'\\s*(?:[:=؟?،,–—-]\\s*)?(?:(?:لا|كلا)(?=\\s*(?:$|[.،,؛!؟?\\n]|(?:طبعا|شكرا|ابدا|داعي|حاجه|يلزم|نبي|ابي|اريد|نريد|ما)(?![ء-ي])))|(?:غير|مو|مب|مش|ليس)\\s+(?:مطلوب|مقبول|ضروري|لازم|مناسب|وارد)|ما\\s+(?:له\\s+داعي|ا?وافق[ء-ي]*|نوافق|ينفع|يصلح|يصير)|مرفوض|ممنوع|مستحيل|(?:فكره\\s+)?(?:سيئه?|غلط|خطا|خساره)(?![ء-ي])|فكره\\s+(?:غير|مو|مب|مش|ما)\\s)');
const ASKED_OR_LISTED=new RegExp(THE_COURT+'\\s*[:=؟?](?!\\s*(?:نعم|اي(?![ء-ي])|ايه|ايوه|اجل|تم(?![ء-ي])|موافق|مطلوب|ضروري|لازم|يا\\s*ليت|لو\\s+سمحت))');
const WE_DO_IT=new RegExp(THE_COURT+'(?:\\s+(?:تماما|نهائيا|خلاص|كله|كامل|بالكامل|فقط|بس|الان|الحين|هذا|طيب|من\\s+(?:ال)?(?:مخطط|تصميم|مبنى|عماره|رسم|اساسه|وسط)|لو\\s+سمحت[ء-ي]*|من\\s+فضلك[ء-ي]*|ان\\s+شاء\\s+الله|لا\\s+هنت[ء-ي]*|شكرا|مشكور[ء-ي]*|تكف[ء-ي]+|رجاء|بليز|(?:الله\\s+)?يعطي[ء-ي]+\\s+العافيه|الله\\s+ي[ء-ي]+))*\\s*(?:$|[.،,؛;!()\\n]|[–—-]\\s|(?:عشان|علشان|لان(?:ه|ها|نا)?|بسبب|ثم|بعدين(?=\\s+[تن][ء-ي]{2})|(?:ال)?مدخل)[:\\s]|و(?=[نت](?!(?:خرب|شوه|شوف|فكر|سال|ستشير|نتظر|ستني|جرب|رجع|تاكد|قرر|دري|عرف))[ء-ي]{2,}|لا\\s+ت(?:نقل|غير|حرك|لمس|عدل)|(?:ال)?(?:مدخل|باقي|مساحه|دخول)|خل|حط|سو[يو]|اجعل|كبر|صغر|وسع|انقل|احذف|شيل|بدل))');
const IN_DOUBT=/[؟?]|راي(?:ك|كم|كن)|(?<![ء-ي])(?:رافض(?:ين)?|ضد|معارض(?:ين)?|مستحيل|غلط|خساره|حرام|يبقى|يبقي|نبقيه|اتركوه|اتركه|اتركيه|خلوه|خليه|خله|اذا|تنصح(?:ون)?|محتار(?:ين)?|متردد(?:ين)?|ما\s+(?:ا?ن?وافق|يصلح|ينفع|يصير|قررنا|قررت|ادري|ندري)|(?:لا|ما)\s+(?:ا?ن?بي|ا?ن?بغ[ىيا]|ا?ن?ريد)?\s*[اتن]ا?(?:حذف|شيل|لغي|زيل)[ء-ي]*)(?![ء-ي])/, REPORTED=/(?<![ء-ي])(?:قال(?:ت|وا|لي|لنا)?|[يت]قول(?:ون|ين)?|اقترح(?:ت|وا)?|الاقتراح|اقتراح(?:ه|هم)?|راي(?:ه|هم|ها)|شور(?:ه|هم))(?![ء-ي])[^\n]{0,24}$/;
const AT_A_SIDE=/^(?:ب?ال|لل|ل)?(?:شمال|شرق|جنوب|غرب)(?:يه|ي)?$/;
const doubted=(verb,next,before,alone)=>OR_NOT.test(next)||(SAID_ALONE.test(verb)&&(ANSWERED_NO.test(next)||alone&&(ASKED_OR_LISTED.test(next)||REPORTED.test(before)&&IN_DOUBT.test(next))))||(alone&&WE_DO.test(verb)&&!(WE_DO_IT.test(next)&&!IN_DOUBT.test(next)&&!REPORTED.test(before)));
// «شيل» is mostly the order: «شيل الفناء ما نبيه», «شيل الفناء لا هنت». Only what rules the removal itself out makes it the noun.
const REMOVAL_UNWANTED=/^(?:ال)?[a-zء-ي]+(?:[^\S\n]+(?:ال)?داخلي)?[^\S\n]+(?:(?:غير|مو|مب|مش|ليس)\s+(?:مطلوب|مقبول)|مرفوض|ممنوع)(?![ء-ي])/;
// «ممكن نحذف الفناء بعدين», «تبي تحذف الفناء؟»: no order.
// «احذف الفناء بعدين» puts it off; «ابيك تحذف الفناء بعدين تنقل المدخل» asks for one thing, then the other.
const later=(next,lead)=>{ const put=next.match(NOT_NOW); return !!put&&!(put.groups.then&&!/(?:^|\s)[وف]?(?:يمكن|ربما|احتمال|قد)(?:\s|$)/.test(lead)); };
const NOT_NOW=/^(?:ال)?[a-zء-ي]+(?:[^\S\n]+(?:ال)?داخلي)?[^\S\n]+(?:لاحقا|مستقبلا|بعدين(?<then>[^\S\n]+[تن][ء-ي]{2,})?|(?:لو|اذا)\s+احتج[ء-ي]+)(?![ء-ي])/, YOU_WISH=/(?:^|\s)[وف]?ت(?:بي|بغ[ىي]|ريد|بون|بغون|ريدون)$/;
// Words that begin with «و» and are no «and».
const NO_AND=/^و(?:دي|دنا|دك|ش|احد|احده|قت|ضع|سط|ين|صل|اضح|الله)$/;
// The words before a verb in its own clause: after the last mark, or from the last «و».
function clauseBefore(text,index) {
  const from=text.slice(0,index).replace(/\s[–—-](?=\s)/g,' ؛').search(/[^،,.؛;:!؟?\n]*$/), out=[];
  for(const match of text.slice(from,index).matchAll(/[^\s"«»()\[\]*–—-]+/g)) {
    if(/^و[ء-ي]/.test(match[0])&&!NO_AND.test(match[0])||/^(?:بس|لكن)$/.test(match[0])) out.length=0;
    out.push({word:match[0],at:from+match.index});
  }
  return out.slice(-6);
}
// What stands on a verb: ruled out (and from which word on), allowed («لا مانع»), or asked about. `told`: the verb is an imperative.
function ruledOut(words,told=false) {
  const at=i=>words[i]?.word??'', idiom=i=>NOT_AGAINST.test(words.slice(0,i+1).map(item=>item.word).join(' '));
  let i=words.length-1;
  const skip=kind=>{ while(i>=0&&kind.test(at(i))&&!idiom(i)) i--; };
  if(told) skip(HIS_ACT);
  else {
    skip(FILLER);
    if(A_WISH.test(at(i))) { i--; skip(FILLER); }
    else if(A_NEED.test(at(i))&&!idiom(i)) { i--; skip(OF_THE_NEED); }
  }
  if(i<0) return {};
  if(idiom(i)) return {allowed:true};
  // «من غير نقل المدخل», and not «ما عندي تعديل غير نقل المدخل».
  const against=k=>AGAINST.test(at(k))||at(k)==='غير'&&/^[وف]?(?:من|ب)$/.test(at(k-1));
  if(!against(i)) return {asked:A_QUESTION.test(at(i))&&!(/^[وف]?اذا$/.test(at(i))&&/^(?:ممكن|يمكن|سمحت|سمحتم|تكرمت|تكرمتم|امكن)$/.test(at(i+1)))};
  while(i>0&&(against(i-1)||/^(?:[وف]?من|ثم)$/.test(at(i-1)))) i--;
  return {from:words[i].at};
}
function withoutRefusedRemovals(text,whole) {
  let out=text;
  for(const match of [...text.matchAll(TAKES_AWAY)].reverse()) {
    const verb=match.groups.verb, at=match.index+match[0].indexOf(verb), words=clauseBefore(text,match.index);
    // The conjunction is a part of the verb's own word: «وحذف الفناء», «والغ الفناء». «اياك وحذف الفناء» is a warning.
    if(/^[وف]/.test(match[0])&&!/^[وف]/.test(verb)&&!/^(?:و|ف)?(?:اياك(?:م|ن)?|احذر(?:ي|وا)?|حذاري?)$/.test(words.at(-1)?.word??'')) words.length=0;
    const lead=words.map(item=>item.word).join(' ');
    // «شيل» is an order and a noun: «شيل الفناء», «كم سعر شيل الفناء», «ارفض شيل الفناء».
    const told=TOLD.test(verb)&&!(verb==='شيل'&&(ASKED_ABOUT.test(lead+' ')||ruledOut(words).from!==undefined||REMOVAL_UNWANTED.test(text.slice(match.index+match[0].length))));
    // «المدخل من الجنوب نشيل الفناء», with no mark: the order begins after the side.
    const alone=!words.length||AT_A_SIDE.test(words.at(-1).word);
    const {allowed,from,asked:question}=ruledOut(words,told), next=text.slice(match.index+match[0].length);
    const asked=from===undefined&&(told?!question:(/^[اتني][نت]?(?:حذف|شيل|لغي|زيل)/.test(verb)||!NOT_AFTER.test(next))&&!later(next,lead)&&!doubted(verb,next,text.slice(0,match.index),alone)&&!(YOU_WISH.test(lead)&&/^[^.!\n]{0,40}[؟?]/.test(next))&&(allowed||!ASKED_ABOUT.test(lead+' ')&&(WISHED.test(lead)||alone&&(SAID_ALONE.test(verb)||WE_DO.test(verb)))));
    if(asked) continue;
    const end=match.index+match[0].length+(whole?next.match(/^[^\s،,.؛;:!؟?]+(?:\s+(?:ال)?داخلي(?:ه)?)?/)[0].length:0), start=from??words.find(item=>AGAINST.test(item.word))?.at??at;
    out=out.slice(0,start)+(whole?' '.repeat(end-start):'x'.repeat(Math.max(0,end-start-1))+' ')+out.slice(end);
  }
  return out;
}
// A negation is a requirement: «بلاش فناء», «ما نبغى فناء» and «الفناء ما نبيه» drew a court. The words are the shared ones
// (brief-program.mjs NEGATION, NOT_NEEDED). But they say it of the court only where nothing else is said of it: «ما نبي الفناء كبير»,
// «ما نبي الفناء يتغير», «تغطيه الفناء غير مطلوبه» and «حذف الفناء ممنوع» keep it (checker, 27 December). So a clause takes the court
// away where it holds the refusal and the court alone; whatever follows in other words, the court stays, as it always did.
// What the page has always taken for a removal still is one, whatever word follows: «بدون فناء تتكون من ثلاثة أدوار», «احذف الفناء يعطيك العافية».
const NOT_WANTED_AT_ALL='(?:لا\\s+(?:يوجد|توجد|يتضمن|يشمل)(?:\\s+(?:بها|فيها|به|فيه))?|بدون|من\\s+(?:دون|غير)|no|without|(?<![ء-ي])(?:و|ف|ب|ل)?(?:[اتني]?(?:حذف|شيل|لغي|زيل)(?:ي|وا|و|ون)?|الغ(?:ي|وا|و)?|ازل)|remove|delete)\\s+|بلا\\s*';
// So is «ما أبي الفناء», with «ما أبي الفناء يكبر المجلس» and «ما أبي فناء كبير». One thing alone is not: a clause that says of the court on
// screen, or of one asked for elsewhere, only what it is not to be, «ما أبي الفناء يتغير» or «لا أريد الفناء ضيقًا», asks for nothing.
const NOT_LIKED='(?<![ء-ي])(?:و|ف)?(?:لا\\s+اريد|ما\\s+ابي)\\s+';
const HOW_IT_IS_NOT_TO_BE='(?<![ء-ي])(?:و|ف)?(?:لا|ما|مو|مب|مش)\\s*(?:[ان]?(?:ريد|بي|بغ[يىا])|ودي|ودنا)\\s+ال'+COURT_NOUN+'(?:[^\\S\\n]+(?:ال)?داخلي(?:ه)?)?[^\\S\\n]+(?:كذا|ب(?:هذا|هذه|هال)[ء-ي]*(?:[^\\S\\n]+(?:ال)?(?:حجم|مقاس|شكل|موقع|مكان|مساحه))?|[يت]ت?(?:غير|عدل|بدل|اثر|حذف|نحذف|نشال|صغر|كبر|نقص|ضيق|تحرك|حرك|نقل|سكر|لمس|نلمس|لغى|نلغي)|كبير|صغير|ضيق|واسع|طويل|عريض|مسقوف|مغط[ىي]|مقفول|مغلق|اكبر|اصغر|اوسع|اضيق)ا?(?:[^\\S\\n]+(?:جدا|مره|كثير|ابدا|نهائيا))?(?=\\s*(?:[.،,؛;:!؟?\\n]|$)|\\s+و(?!ما\\s+(?:ل|في))[ء-ي])';
const CLAUSE_ENDS='(?=\\s*(?:[.،,؛;:!؟?\\n()«»"]|$)|\\s+و(?!اسع|سط|احد|راء?(?![ء-ي])|اضح)[ء-ي\\d]|\\s+(?:الان|الحين|حاليا|خلاص|ابدا|نهائيا|تماما|اصلا|بالمره|هنا|هذا|بصراحه|صراحه|اطلاقا|كليا|من\\s+(?:ال)?اساس(?:ه)?|(?:ب|في\\s+)?(?:ال)?وسط(?:\\s+(?:ال)?(?:مبنى|عماره|بنايه|دور|شقق))?|فيه|فيها|لو|اذا|عشان|علشان|لان(?:ه|ها)?|بسبب|لكن|ثم|من\\s+فضلك|لو\\s+سمحت|لا\\s+هنتو?ا?'
  +'|(?:(?:احذف|شيل|الغ|ازل|امسح)(?:ي|وا|و)?|خلاص|يا|الله|شكرا|مشكور(?:ين)?|تكفى|تكفون|بليز)(?:ه)?|(?:في|داخل|ب)\\s*(?:ال)?(?:مبنى|عماره|بنايه|تصميم|مخطط|مشروع)|(?:ال)?(?:مدخل|واجهه|شارع)|المبنى|العماره|الارض|على\\s+ارض|شقت(?:ين|ان)|شقه|شقق|دورين|(?:ثلاث|اربع|خمس|ست|سبع)(?:ه)?|كل|انقل|حول|خلي?|حطي?|اجعل|كبر|صغر|(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد))(?![ء-ي]))';
// What may stand before the court in a clause that is of the court itself: «المدخل من الجنوب الفناء غير مطلوب», «لكن الفناء ما نبيه».
const BEFORE_IT=/(?:^|[.،,؛;:!؟?\n()«»"])\s*$|(?<![ء-ي])(?:و|ف)?(?:ال)?(?:(?:شمال|جنوب|شرق|غرب)(?:ي(?:ه)?|ا)?|بس|لكن|هذا|حاليا|الان|الحين|خلاص|كمان|ايضا|كذلك|اصلا|بصراحه|صراحه|طيب|ترى|تراه)\s+$/;
const DO_NOT=/(?<![ء-ي])[وف]?لا\s+ت(?!(?:سو|حط|ضيف|عمل|بن|ضع|رسم|جعل))[ء-ي]+/;
// A line of a form that answers no: «فناء: لا», «2- قبو - غير مطلوب».
const FORM_LINE='(?<=^|\\n)[^\\S\\n]*(?:(?:[-–—*•▪]|\\d{1,2}[^\\S\\n]*[-–.)])[^\\S\\n]*)?', FORM_NO='[^\\S\\n]*[:=–—-][^\\S\\n]*(?:لا(?:[^\\S\\n]+يوجد)?|بدون|بلا|من[^\\S\\n]+(?:دون|غير)|(?:لا|ما)[^\\S\\n]+(?:ا?ن?بي|ا?ن?بغ[ياى]|ا?ن?ريد|ا?ن?حتاج)(?:ه|ها)?|ما[^\\S\\n]*(?:فيه|له[^\\S\\n]+(?:داعي|لزوم))|(?:غير|مو|مب|مش)[^\\S\\n]+(?:مطلوبه?|لازمه?|ضروريه?|مرغوبه?))(?=[^\\S\\n]*[.،,]?[^\\S\\n]*(?:\\n|$)|[^\\S\\n]*[،,.][^\\S\\n]*(?:شكرا|خلاص|و?(?:ال)?[ء-ي]+(?:[^\\S\\n]+[ء-ي]+){0,2}[^\\S\\n]*[:=]|و?(?:(?:[اتن]?(?:نقل|غير|حول|جعل|كبر|صغر|وسع|بي|بغى|ريد)(?:ي|وا|و|ون)?|(?:خل|حط)(?:ي|وا)?|لا[^\\S\\n]+ت(?:نقل|غير|حرك|لمس|عدل)(?:ي|وا|و|ون)?)[^\\S\\n]+)?(?:ال)?(?:مدخل|واجهه|شارع|قبو|بدروم|مسبح|ملحق|موقف|مواقف|مصعد|درج|غرف|غرفه|شقق|شقه|ادوار|دور|حديقه|سطح|محل|محلات|مقاس|مساحه|عدد|باقي|بقيه)(?![ء-ي])|(?:لا|ما)[^\\S\\n]+(?:ا?ن?حتاج|ا?ن?بي|ا?ن?بغ[ياى]|ا?ن?ريد|يلزم|له[^\\S\\n]+داعي)))';
const SAYS_NONE=/^[وف]?(?:ما\s*في(?:ه|ها|ش)?|ليس(?:ت)?\s+في(?:ه|ها))(?![ء-ي])/;
// A whole description written over a building already drawn: what it does not have is said of the building he wants.
const DESCRIBED=/(?<![ء-ي])(?:ادوار|دورين|طوابق|طابقين)(?![ء-ي])|\d\s*(?:مترا?|م)?\s*[×x*]\s*\d{2}/;
// «كبّر الفناء شوي», «الفناء ضيق»: another size is asked for.
const RESIZES=/(?<![ء-ي])[وف]?(?:ال)?(?:[اتني]?(?:ن|ت)?(?:كبر|صغر|وسع|ضيق|طول|قصر|مدد)[ء-ي]*|ا(?:كبر|صغر|وسع|ضيق|طول|عرض|قصر)|كبير|صغير|واسع|مقاس[ء-ي]*|مساح[ء-ي]*)(?![ء-ي])/;
const ASKED_THERE=new RegExp('^(?:(?:(?!(?:ال|لل)?(?:مدخل|واجه|شارع|درج|مصعد|قبو|مسبح|ملحق))[^\\n.]){0,40}?|\\s*[.!]\\s*)'+ITS_OWN);
// «ما فيه فناء» over a building without one: missed, unless he says that it suits him, or only names it beside the side he asks for.
const SUITS_HIM=/^[^\n]{0,40}?(?<![ء-ي])(?:[وف]?(?:لا|ما|مو|مب|مش)\s*(?:[اتن]?ا?(?:بي|بغ|ريد|حتاج|ضيف|حط|سو|طلب|يلزم)[ء-ي]*|ل(?:ه|ها)\s+(?:داعي|لزوم)|لازم|ضروري|محتاج[ء-ي]*)|تمام|ممتاز|زين|حلو|احسن|افضل|كذا|عادي)(?![ء-ي])|^\s*[،,]?\s*ولا\s/;
function missed(text,from,to) {
  if(ASKED_THERE.test(text.slice(to))) return true;
  if(SUITS_HIM.test(text.slice(to))) return false;
  const rest=(text.slice(0,from)+'،'+text.slice(to)).split(/[.،,؛;:!؟?\n]|\s+و(?=[ء-ي])/).map(part=>part.replace(/(?<![ء-ي])[وف]?(?:ال)?(?:عماره|مبنى|بنايه|مخطط|تصميم|بيت|عمارتي|حاليا|الان|الحين|ان|انه|انها|اشوف|شايف|هذا|هذي|هذه|السلام|عليكم|شكرا|لو|سمحت|فضلك|من)(?![ء-ي])/g,' ').trim()).filter(Boolean);
  const beside=rest.filter(part=>/(?<![ء-ي])[وفبل]?(?:ال|لل)?(?:مدخل|دخول|واجهه|شارع)/.test(part)&&new RegExp(directionWord).test(part));
  return !beside.length||rest.length>beside.length;
}
const COURT_ADDED=new RegExp('(?<!(?:لا|ما|بدون)\\s+)(?<![ء-ي])(?:و|ف)?(?:اضف|ا?ضيف|حط|سو|زود|ادخل|add)(?:ي|وا|و)?\\s+(?:(?:لي|لنا|له|لها|فيه|فيها|a)\\s+)?(?:ال)?'+COURT_NOUN);
const A_COURT_SIZE='(?<![\\d.])\\d(?:\\.\\d+)?\\s*(?:مترا?|م)?\\s*(?:[×x*]|في)\\s*\\d(?:\\.\\d+)?(?!\\.?\\d)';
const SIZE_ASKED=new RegExp('^[^\\n]{0,40}?(?<![ء-ي])(?:و|ف|بس\\s+)?(?:خل|اجعل|سو|[انت]?ا?بي|[انت]?ا?بغ|[انت]?ريد|وسع|كبر|صغر|[يت]كون|[يت]صير|غير)[ء-ي]*\\s+(?:(?:مقاسه|الى|ب|يكون|يصير)\\s*){0,2}'+A_COURT_SIZE);
// «لا» before the court refuses it in «لا فناء ولا حوش» and at the end of a list of refused things: «ما نبي قبو ولا فناء». In «لا تحذف الدرج ولا
// الفناء», «لا تنسى المصعد ولا الفناء» and «انقل المدخل لا الفناء» it leaves the court alone (checker, 27 December).
const A_THING='(?:ال)?(?:قبو|بدروم|سرداب|(?:ملحق|ملاحق|مصعد|مصاعد|اسانسير|درج|سلم|مسبح|مسابح|حوش|حديقه|حدا[ئي]ق|جلسه|جلسات|سور|اسوار|موقف|مواقف|كراج|قراج|محل|محلات|معرض|معارض|مكتب|مكاتب|روف|سطح|بلكون(?:ه|ات)?|شرف(?:ه|ات)|برنده|نافوره|مستودع|مخزن|بهو|لوبي|مجلس|مجالس|صاله|صالات|مطبخ|مطابخ|غرفه|غرف|مشب|ديوانيه|مصلى|مسجد|نادي|دور|ادوار|ميزانين|منور|مناور|باحه)(?:\\s+(?:لل|ال)?(?:تجاري|خارجي|داخلي|ارضي|علوي|سفلي|خلفي|امامي|جانبي|خاص|سيارات|سائق|سواق|حارس|خادم|شغاله|غسيل|طعام|نوم|ضيوف|اضافي)(?:ه)?)?)';
const REFUSED_LIST=new RegExp('(?<![\\p{L}\\p{N}_])[وف]?(?<refusal>'+NEGATION+'|دون|لا\\s+(?:ا?ن?ريد|ا?ن?بي|ا?ن?بغ[يىا]|تضع|تجعل|ترسم))\\s+(?:اي\\s+)?'+A_THING+'(?:\\s*[،,]?\\s+(?:ولا|و|او)\\s*'+A_THING+')*\\s*[،,]?\\s*$','u');
// `there`: a court on screen, or false where the building has none. Each removal says whether the page has always read it (`own`).
function courtRemovals(text,there=null) {
  const court='(?:ال)?'+COURT_NOUN, inner='(?:\\s+(?:ال)?داخلي(?:ه)?)?', out=[], nouns=[...text.matchAll(new RegExp(COURT_NOUN,'gu'))];
  const take=(pattern,when=()=>true,own=false)=>{ for(const match of text.matchAll(new RegExp(pattern,'gu'))) if(when(match)) out.push([match.index,match.index+match[0].length,own]); };
  const covered=list=>nouns.every(noun=>list.some(([from,to])=>noun.index>=from&&noun.index<to));
  // «قبو: لا يوجد», then «فناء: نعم»: the answer of one line of a form is not the next line's.
  const wraps=match=>!/\n/.test(match[0])||!/غير\s*\n/.test(match[0])&&!/\S[^\S\n]*(?::|[^\S\n][–—-][^\S\n])[^\n]*$/.test(text.slice(0,match.index+match[0].indexOf('\n')));
  take('(?:'+NOT_WANTED_AT_ALL+')(?:اي\\s*|'+BETWEEN+')'+court,wraps,true);
  // In a change, a size asked for after it is the one he wants: «ما أبي الفناء صغير خله 5×6».
  take(NOT_LIKED+'(?:اي\\s*|'+BETWEEN+')'+court,match=>wraps(match)&&!(there!==null&&SIZE_ASKED.test(text.slice(match.index+match[0].length))),true);
  // «ليش ما فيه فناء؟» asks for one, and «ما نستغني عن الفناء» keeps it.
  const refused=(ends,loose=false)=>take('(?<![\\p{L}\\p{N}_])[وف]?(?:'+NEGATION+'|(?:لا|ما)\\s+[اني]?حتاج(?:ين)?(?:\\s+(?:الى|الي|ل))?|دون|لا\\s+(?:ا?ن?ريد|ا?ن?بي|ا?ن?بغ[يىا]|تضع|تجعل|ترسم))\\s+(?:اي\\s*|'+BETWEEN+')'+court+inner+ends,match=>{
    const before=text.slice(0,match.index), said=match[0].replace(/^[وف]/,''), named=new RegExp('ال'+COURT_NOUN).test(said);
    if(/\n/.test(match[0])||ASKED_ABOUT.test(clauseBefore(text,match.index).map(item=>item.word).join(' ')+' ')||/ستغن/.test(said)&&/(?<![ء-ي])(?:و|ف)?(?:لا|ما)\s+(?:(?:ا?ن?قدر|يمكن|ممكن)\s+)?$/.test(before)) return false;
    // «ما فيه فناء، ليش؟», «ما فيه فناء أضفه»: what is there now, and a court he asks for.
    // In a change that is a remark: of his neighbour's building, or of what he misses in this one.
    if(SAYS_NONE.test(said)) return there===null||DESCRIBED.test(text)?!ASKED_THERE.test(text.slice(match.index+match[0].length)):there===false&&!missed(text,match.index,match.index+match[0].length);
    if(loose) return true;
    if(named&&there!==null&&/^ما\s*طلب/.test(said)) return false;
    if(!new RegExp('^(?:لا|مش|دون|ليس|ليست)\\s+(?:اي\\s*|'+BETWEEN+')'+court).test(said)) return true;
    const list=/^و/.test(match[0])?before.match(REFUSED_LIST)?.groups.refusal:undefined;
    if(!list) return !named&&!(/^و/.test(match[0])&&DO_NOT.test(before));
    return !/^(?:الغ|شيل|احذف|حذف|ازل|ازاله|استغن|نستغن)/.test(list)&&!(there!==null&&SAYS_NONE.test(list)&&!DESCRIBED.test(text))&&!(named&&(/^(?:لا|مش|دون|ليس|ليست)$/.test(list)||there!==null&&/^(?:بدون|بلا|من)/.test(list)));
  });
  refused(CLAUSE_ENDS);
  take('(?<![ء-ي])(?:و|ف)?'+court+inner+'[^\\S\\n]+'+NOT_NEEDED+'ا?(?=\\s*(?:[.،,؛;!؟?\\n]|$)|\\s+و)',match=>!(there&&/(?:\s|^)لا$/.test(match[0]))&&(/^[وف]/.test(match[0])||BEFORE_IT.test(text.slice(0,match.index))));
  // A line of a form: «فناء: لا».
  // «الفناء: لا يوجد، ضيفوه» and «الفناء: لا، خلوه» say more than no.
  take(FORM_LINE+court+inner+FORM_NO,match=>!new RegExp('^[\\s.،,!]*'+ITS_OWN).test(text.slice(match.index+match[0].length)));
  // Where there is no court, words that only refuse one never add it: «ما نبي الفناء يتغير»; and «المبنى بدون فناء، أضف فناء» asks for one.
  if(there===false) {
    if(COURT_ADDED.test(text)) return [];
    if(!new RegExp(A_COURT_SIZE).test(text)&&!covered(out)) { const strict=out.length; refused('(?![ء-ي])',true); if(!covered(out)) out.length=strict; }
  }
  // The newer readings say it of every court in the text or not at all: «مخططي القديم ما فيه فناء وأبي فناء» asks for one.
  return covered(out)?out:out.filter(([,,own])=>own);
}
const BESIDE_A_STREET=new RegExp('((?:شوارع|شارعين|شارع)(?:(?:[^\\S\\n]+(?!(?:ال)?(?:مبنى|عماره|بناء|بنايه)(?![ء-ي])|(?:ب|و)?عرض|[وفبل]?(?:ال)?'+COURT_NOUN+')[ء-ي]+){0,4}[^\\S\\n]+(?:عرضه|عرضها|بعرض|عرض)[^\\S\\n]*[:=]?)?)[^\\S\\n]*(?<![\\d.])\\d+(?:\\.\\d+)?(?:[^\\S\\n]*(?:مترا?|امتار|م(?![ء-ي])))?','g');
// `previous`: the court of the building that is changed, false where it has none (a court he keeps is then none to draw).
function courtyardChoice(text,previous=null) {
  const noun=COURT_NOUN;
  text=withoutRefusedRemovals(withoutYards(text),previous===false);
  if(!new RegExp(noun).test(text)) return undefined;
  const said=text.replace(new RegExp(HOW_IT_IS_NOT_TO_BE,'gu'),match=>'¤'+' '.repeat(match.length-1));
  const only=text!==said&&!previous&&!new RegExp(noun).test(said);
  if(!only) text=said;
  const removals=courtRemovals(text,previous);
  if(removals.length) {
    let rest=text; for(const [from,to] of removals) rest=rest.slice(0,from)+' '.repeat(to-from)+rest.slice(to);
    if(new RegExp(noun).test(rest))
      unsupported('ورد طلب بإزالة الفناء والإبقاء عليه في الوصف نفسه. اختر إضافة الفناء أو حذفه.');
    return false;
  }
  // «فناء داخلي، على شارع عرضه 15 م»: the street's width is not the court's. «الشارع من الجنوب وأبي فناء عرض 5» gives the court's own.
  text=text.replace(BESIDE_A_STREET,'$1');
  const named=text.search(new RegExp(noun)), start=named<0?text.indexOf('¤'):named;
  const scope=text.slice(start,start+240).split(/\n/)[0];
  const positive=(only?scope.replace(new RegExp('(?:مسقوف|مغط[ىي])ا?','g'),''):scope).replace(/(?:غير\s+(?:مسقوف|مغط[ىي])|(?:بلا|بدون|دون)\s+سقف|لا\s+(?:تغلقه|تغطه|تضع)[^،.!\n]{0,50}|(?:مو|مب|مش|(?:ما|لا)\s+[ان]?(?:بي|بغ[يىا]|ريد)ه?)\s+(?:مسقوف|مغط[ىي]))/g,'');
  // A refusal names what was asked, never a different request (outside test team, round 4).
  const kind=positive.match(/مسقوف|مغط[ىي]|سقف\s+زجاجي|covered\s+(?:court|atrium)|جانبي|امامي|خلفي/)?.[0];
  if(kind) {
    const used=scope.match(/فناء|افنيه|حوش|باحه|courtyard|atrium/)?.[0];
    const asked=({حوش:'حوشاً',باحه:'باحةً'}[used]??'فناءً')+' '+
      ({جانبي:'جانبياً',امامي:'أمامياً',خلفي:'خلفياً'}[kind]??(/سقف\s+زجاجي/.test(kind)?'بسقف زجاجي':'مسقوفاً'));
    unsupported('طلبت '+asked+'، ويرسم هذا التوزيع فناءً واحداً داخل المبنى، في وسطه ومفتوحاً للسماء. '+
      (/جانبي|امامي|خلفي/.test(kind)?'إن كان مقصودك ساحة مفتوحة في أرضك '+{جانبي:'بجانب المبنى فاكتب «حوش جانبي»',امامي:'أمام المبنى فاكتب «حوش أمامي»',خلفي:'خلف المبنى فاكتب «حوش خلفي»'}[kind]+'، وإن كان فناءً داخلياً فاكتب «فناء داخلي».':'الفناء المسقوف يحتاج إلى توزيع آخر: صمّمه مع المصمم بالذكاء الاصطناعي بعد تسجيل مجاني.'));
  }
  if(/(?:حافظ|احتفظ|نفس|دون تغيير|بدون تغيير)[^،.!\n]{0,16}(?:مساحات|ابعاد|مساحه)\s+(?:(?:جميع|كل)\s+)?(?:الغرف|غرف|الشقتين|الشقق)/.test(text))
    unsupported('إضافة الفناء تعيد توزيع الغرف داخل محيط المبنى. لا يمكن تثبيت أبعاد جميع الغرف مع هذا التعديل.');
  const pair=scope.match(new RegExp(decimal+'\\s*(?:مترا?|م)?\\s*(?:[×x*]|في)\\s*'+decimal));
  const namedWidth=scope.match(new RegExp('عرض(?:\\s+(?:ال)?فناء|ه)?\\s*[:=]?\\s*'+decimal));
  const namedDepth=scope.match(new RegExp('(?:عمق|طول)(?:\\s+(?:ال)?فناء|ه)?\\s*[:=]?\\s*'+decimal));
  if((pair&&namedWidth&&+pair[1]!==+namedWidth[1])||(pair&&namedDepth&&+pair[2]!==+namedDepth[1]))
    unsupported('وردت أبعاد متعارضة للفناء. حدّد عرضاً وعمقاً صافيين بالمتر.');
  const sizeClaim=new RegExp('(?:ب?(?:ابعاد|مقاس)|(?:ب?(?:عرض|عمق|طول))(?:ه|\\s+الفناء)?|مساح(?:ته|ه))\\s+(?:صافيه\\s+)?(?:\\d|'+Object.keys(numberWord).join('|')+')');
  if(sizeClaim.test(scope) && !pair && !namedWidth && !namedDepth)
    unsupported('اكتب أبعاد الفناء الصافية بالأرقام وبالمتر، مثل فناء 4 × 5 م.');
  if(/\d\s*(?:قدم|اقدام|سم|سنتيمتر|مم|ملم|ft|cm|mm)/.test(scope))
    unsupported('أدخل أبعاد الفناء الصافية بالمتر.');
  const old=previous?.rect_m;
  // Record whether each clear dimension is the customer's or the 4 × 5 m default;
  // a dimension carried from the current design keeps that design's provenance.
  const carried={client_stated:'client',default_assumption:'default'}[previous?.size_source]??'unknown';
  const origin=(named,prior)=>named||pair?'client':prior!==undefined?carried:'default';
  const origins=[origin(namedWidth,old?.[2]),origin(namedDepth,old?.[3])];
  const size_source=origins.includes('unknown')?'not_recorded':origins.every(o=>o==='client')?'client_stated':
    origins.every(o=>o==='default')?'default_assumption':'partly_default_assumption';
  return {width:Number(namedWidth?.[1]??pair?.[1]??old?.[2]??4),depth:Number(namedDepth?.[1]??pair?.[2]??old?.[3]??5),size_source,
    sized:Boolean(namedWidth||namedDepth||pair)};
}

// Where the visitor asked for the stair, the lift, the core or a room the plan fixes
// (outside test team, launch round 4: «والدرج في الطرف الشرقي» and «في الجهة الغربية» were
// drawn at the centre with no word). The free draft always puts the shared stair and lift
// in the middle, between the two flats, and repeats one room layout, mirrored, in each
// flat: a position that matches is shown as applied, any other as not applied.
const placeAdjM={N:'الشمالي',E:'الشرقي',S:'الجنوبي',W:'الغربي'}, placeAdjF={N:'الشمالية',E:'الشرقية',S:'الجنوبية',W:'الغربية'};
// «بجانب الدرج», «خلف الصالة»: a place beside another part of the plan, not in the building.
const relativeTo='(?!\\s+(?:ال)?(?:درج|سلم|مصعد|مدخل|بهو|شقه|شقق|مجلس|مطبخ|صاله|غرف|غرفه|حمام|ممر))';
const placeWords=[
  ['central','(?:بال|في\\s+ال|ب|ال)?(?:مركزي|وسطي|وسط|منتصف)(?:ه)?(?![ء-ي])|(?:بال|في\\s+ال)نص(?![ء-ي])|\\b(?:central|centre|center|middle)\\b'],
  ['cardinal','(?:ال)?(شمال|شرق|جنوب|غرب)(?:ي(?:ه)?|ا)?(?![ء-ي])|\\b(north|east|south|west)(?:ern)?\\b'],
  ['street','(?:على|ع|جهه|ناحيه|يطل\\s+على|تطل\\s+على|مطل(?:ه)?\\s+على)\\s*(?:ال)?شارع(?![ء-ي])|(?:على\\s+)?(?:ال)?واجهه(?![ء-ي])|(?:قريب(?:ه)?\\s+من|عند|قرب|جنب|بجانب|جانب)\\s+(?:ال)?مدخل(?![ء-ي])'],
  ['away','بعيد(?:ه|ا)?\\s+عن\\s+(?:ال)?(?:شارع|مدخل|واجهه)(?![ء-ي])'],
  ['end','(?:ال)?(?:طرف|نهايه|اقصى|اخر)(?![ء-ي])'],
  ['back','(?:ال)?(?:خلفي(?:ه)?|خلف|ورا|وراء)(?![ء-ي])'+relativeTo],
  ['front','(?:ال)?(?:امامي(?:ه)?|امام|قدام)(?![ء-ي])'+relativeTo],
  ['corner','(?:ال)?(?:زاويه|ركن)(?![ء-ي])'],
  ['side','(?:ال)?(?:جانبي(?:ه)?|جانب)(?![ء-ي])'+relativeTo],
  ['right','(?:ال)?يمين(?![ء-ي])'],['left','(?:ال)?يسار(?![ء-ي])'],
  ['outside','(?:ال)?(?:خارجي(?:ه)?|خارج)(?![ء-ي])']
];
const placeAr={end:'طرف المبنى',back:'خلف المبنى',front:'أمام المبنى',corner:'زاوية المبنى',side:'جانب المبنى',
  right:'يمين المبنى',left:'يسار المبنى',outside:'خارج المبنى',street:'جهة الشارع',away:'مكاناً بعيداً عن الشارع'};
// The first position said after a noun, inside its own clause.
function placeIn(scope,{rooms=false}={}) {
  const seen=[];
  for(const [kind,source] of placeWords) {
    // A room is placed against the street or a side of the building; «نافذة خارجية» or
    // «في طرف الشقة» says nothing the plan could be measured against.
    if(rooms?!['cardinal','street','away','back','front','central'].includes(kind):(kind==='street'||kind==='away')) continue;
    const match=new RegExp(source).exec(scope);
    if(match) seen.push({kind,index:match.index,side:kind==='cardinal'?directions[match[1]]??{north:'N',east:'E',south:'S',west:'W'}[match[2]]:null});
  }
  if(!seen.length) return null;
  // «في الطرف الشرقي»: the side is the request, «الطرف» only names it.
  const cardinal=seen.find(item=>item.kind==='cardinal');
  if(cardinal) {
    const frame=/(?:ال)?طرف(?![ء-ي])/.test(scope)?'الطرف '+placeAdjM[cardinal.side]:'الجهة '+placeAdjF[cardinal.side];
    return {kind:'cardinal',side:cardinal.side,asked:frame};
  }
  const first=seen.filter(item=>item.kind!=='central').sort((a,b)=>a.index-b.index)[0];
  if(first) return {kind:first.kind,asked:placeAr[first.kind]};
  return {kind:'central',asked:'الوسط'};
}
const coreNoun='(?<![ء-ي])(?:و|ب|ل|ف)?(?:ال)?(?:(بيت\\s+(?:ال)?(?:درج|سلم))|(درج|سلم|مصعد|نواه)(?:ين|ان)?)(?![ء-ي])';
const clauseEnd=/[،,.؛;!؟?\n:]|\sو(?=[ء-ي])|\s(?:مع|ثم)\s/;
// The words that rule an item out are brief-program's NEGATION, the Saudi forms too (review 51).
const NEGATED_BEFORE=new RegExp('(?<![\\p{L}\\p{N}_])(?:'+NEGATION+'|دون|لا\\s+(?:ابي|نبي|اريد|نريد|يوجد|نحتاج|احتاج))\\s*(?:اي\\s+)?$','u');
const negatedBefore=before=>NEGATED_BEFORE.test(before);
// «بدون حديقة», «بدون سور وأشجار»: no planting is drawn round the building (a negation is a requirement).
const plantingRuledOut=t=>[...t.matchAll(/(?<![ء-ي])(و)?(?:ب|لل|ل)?(?:ال)?(?:حديقه|حدائق|حدايق|تشجير|اشجار|شجر|نباتات|مزروعات)(?![ء-ي])/g)]
  .some(m=>{ const before=t.slice(Math.max(0,m.index-24),m.index); return negatedBefore(before)||Boolean(m[1])&&negatedBefore(before.replace(/\s(?:ال)?(?:سور|سياج)\s*$/,' ')); });
function corePlaces(t) {
  const nouns=[...t.matchAll(new RegExp(coreNoun,'g'))].filter(m=>!negatedBefore(t.slice(Math.max(0,m.index-24),m.index)))
    // «درج المدخل» is the entrance's steps, not the building's stair.
    .filter(m=>!/^\s*(?:ال)?مدخل/.test(t.slice(m.index+m[0].length)));
  const found=[];
  for(let i=0;i<nouns.length;i++) {
    // «الدرج والمصعد في الوسط»: nouns joined by «و» share the position said after the last.
    let last=i;
    while(last+1<nouns.length&&/^\s*$/.test(t.slice(nouns[last].index+nouns[last][0].length,nouns[last+1].index))&&/^و/.test(nouns[last+1][0])) last++;
    const after=t.slice(nouns[last].index+nouns[last][0].length).slice(0,60);
    const place=placeIn(after.split(clauseEnd,1)[0]);
    for(let k=i;k<=last;k++) {
      const word=nouns[k][2]??'درج';
      const key=word==='مصعد'?'lift':word==='نواه'?'core':'stair';
      if(place&&!found.some(item=>item.key===key)) found.push({key,...place});
    }
    i=last;
  }
  return found;
}
const coreLabel={stair:'الدرج',lift:'المصعد',core:'نواة الدرج والمصعد'};
// A brief that rules the lift out, and is drawn without one (visitor check 2026-12-29). «ما أبي مصعد», «مو لازم مصعد», «المصعد مو لازم»
// say it as «بدون مصعد» does (review 51). A second lift or one for goods, and words that keep it («لا تلمس المصعد», «ما نستغني عن المصعد»), do not.
const ANOTHER_LIFT=new RegExp('(?:ال)?'+A_LIFT+'\\s+(?:ال|لل|ل)?(?:خدمه|خدمات|بضاعه|بضائع|عفش|اثاث|شحن|سيارات|طعام|ثاني|اخر|اضافي)(?![ء-ي])|(?<![ء-ي])(?:ال)?مصعد(?:ين|ان)(?![ء-ي])','g');
const KEPT_LIFT=new RegExp('(?<![ء-ي])[وف]?(?:لا|ما|لن|بدون|اياك|ممنوع)[^\\S\\n]+(?:(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|ا?ن?قدر|يمكن|ممكن|ودي)[^\\S\\n]+)?[اتني]?ت?(?:حذف|شيل|لغي|زيل|لمس|مس|غير|تغير|تغيير|تعديل|عدل|نقل|حرك|نس[ىي]?|ستغن[ىي]?|الغاء|ازاله)(?:ي|و|وا|ون|ين|ى)?(?:ه|ها)?[^\\S\\n]+(?:عن[^\\S\\n]+)?(?:ال)?'+A_LIFT,'g');
// Read by the reader whose rows he sees under «هذا اللي فهمناه من وصفك»: what is drawn is what the page said it understood (fourth look, 2026-12-30).
// `sure`: his words on it are a row of their own between marks («القبو غير مطلوب - مصعد»), not «والمصعد أيضا» nor an item under a refusal that names nothing.
const NO_IN_ENGLISH=new RegExp('(?<![a-z])(?:no|without)\\s+(?:an?\\s+)?'+A_LIFT+'(?![a-z])'), AS_WELL=/(?<![ء-ي])(?:ايضا|كذلك|كمان|برضو|برضه|بعد|زيه|مثله|نفس\s+الشي)\s*$/, A_REFUSAL=new RegExp('(?<![\\p{L}\\p{N}_])(?:'+NEGATION+'|'+NOT_NEEDED+'|غير|(?:لا|ما)\\s*(?:ابي|نبي|اريد|نريد|يوجد|نحتاج|احتاج)[ء-ي]*)(?![ء-ي])','u');
// A refusal that names nothing («غير مطلوب» alone), a yes of its own, and a refusal that stands against the name itself up to the next mark.
const ONLY_REFUSED=new RegExp('^\\s*(?:(?:'+NEGATION+'|'+NOT_NEEDED+'|لا|غير|مطلوب(?:ه|ين)?|يوجد)\\s*)+$','u'), SAID_YES=/(?<![ء-ي])(?:نعم|اكيد|(?<!(?:غير|مو|مب|موب|مش|ليس|ما\s*هو)\s+)(?:مطلوب|ضروري|لازم|مهم|موجود)ا?)(?![ء-ي])|✅/u;
const NO_BEING='(?:عدم|بدون|بلا|من\\s+(?:غير|دون))\\s+(?:وجود|اضافه|عمل|تركيب)';
const TO_A_MARK='(?=\\s*(?:$|[\\n،,.؛;!|/•·–—-]))', A_NO='(?:'+NO_BEING+'|'+NEGATION+'|دون|(?:لا|ما)\\s*(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|يوجد|ا?ن?حتاج))';
const NO_LIFT=new RegExp('(?<![\\p{L}\\p{N}_])'+A_NO+'\\s*(?:اي\\s+)?(?:ال)?'+A_LIFT+TO_A_MARK+'|(?<![\\p{L}\\p{N}_])[وف]?(?:ال)?'+A_LIFT+'\\s*:?\\s*(?:'+NOT_NEEDED+'|لا(?:\\s+(?:يوجد|شكرا))?|(?:لا|ما)\\s*(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|ا?ن?حتاج)ه?)'+TO_A_MARK,'gu');
// «بمصعد والسور غير مطلوب»: with a lift, and another thing refused by its own name.
const WITH_ONE=new RegExp('^\\s*[وف]?(?:ب|مع\\s+|فيها?\\s+)'+A_LIFT+'\\s+و\\s*ال(?!مصعد)[ء-ي]+(?:\\s+ال[ء-ي]+)?\\s*:?\\s*(?:لا|'+NOT_NEEDED+')\\s*$','u');
const refusedOutright=said=>[...said.matchAll(NO_LIFT)].some(m=>!/(?<![ء-ي])[وف]?(?:ما|لا|لن|مو|مب|موب|مش)\s/.test(said.slice(0,m.index).split(/[\n،,.؛;!|/•·–—-]/).pop()));
// «ما نبي عمارة بدون مصعد», «ما يبون بدون مصعد»: refused twice, so it may well be what he wants.
// «لو زادت التكلفة شيلوا المصعد»: only in that case, so he is asked; «لو سمحتم بدون مصعد» is a courtesy
const IN_CASE=/(?<![ء-ي])[وف]?(?:لو|اذا)\s+(?!سمحت|تكرمت|ممكن|امكن|بالامكان|تقدر|يمكن|تسمحون)[ء-ي]/;
const TWICE=new RegExp('(?<![ء-ي])[وف]?(?:(?:ما|لا|لن|مو|مب|موب|مش)\\s+[ء-ي]+|ما[نا]?(?:بي|بغ[يىا])|مستحيل|صعب|محد|ماحد)(?:\\s+[ء-ي]+){0,6}\\s+(?:بدون|بلا|من\\s+(?:غير|دون))\\s+(?:ال)?'+A_LIFT);
/* `doubt`: words of his on it that nobody can be sure of. They are neither drawn nor left out in silence: he is asked (fifth look, 2026-12-30). */
// «لا تحط المصعد قدام المدخل»: its place, not the lift.
const NOT_THERE=new RegExp('(?<![ء-ي])[وف]?(?:لا\\s+ت[ء-ي]+|(?:ما|لا)\\s*(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد)(?:\\s+ان)?(?:\\s+[يت]كون)?)\\s+(?:ال)?'+A_LIFT+'\\s+(?:قدام|امام|مقابل|جنب|بجنب|بجانب|جوار|بجوار|عند|قرب|قريب|خلف|ورا|وراء|يمين|يسار|بين|وسط|داخل|خارج|على|في\\s+(?!(?:ال)?(?:عماره|مبنى|بنايه|تصميم|مخطط|رسم|مشروع)))');
// «أهم شي المصعد والمسبح مو لازم»: he asks for it there, and what he refuses in the same words is another thing.
const WISHED_LIFT=new RegExp('(?<!(?<![ء-ي])[وف]?(?:ما|لا|لن|مو|مب|موب|مش|غير|هو)\\s+)(?<![ء-ي])[وف]?(?:اهم\\s+شي|الاهم|ضروري|لازم|نبي|ابي|ابغ[ىيا]|نبغ[ىيا]|نريد|اريد|يهمنا|يهمني|مطلوب|لا\\s*بد(?:\\s+من)?|لا\\s+تنس[ء-ي]*|تاكد[ء-ي]*\\s+من|ركز[ء-ي]*\\s+على)\\s+(?:ال)?'+A_LIFT);
// The last word on the lift is sure, or it is asked (eighth look, 2026-12-30). What the reader calls refused stands only where every other word of his
// on the lift says the same: «نبي مصعد، ما له داعي النافورة», «أهم شيء المصعد والمسبح ما نبيه», «ما نبي إضافات غير المصعد». And a lift is drawn only where
// no refusal stands against its name: «المواقف مطلوبة بس من غير مصعد», «ما نبي تشجير وكذلك المصعد», «نكتفي بالدرج».
const NOT_BEFORE='(?<!(?<![ء-ي])[وف]?(?:ما|لا|لن|مو|مب|موب|مش|غير|هو|بدون|بلا|دون|عدم|ماله|مالها)\\s+(?:له\\s+|لها\\s+)?)', LIFT_WORD='[وف]?(?:ال|لل|بال)?'+A_LIFT+'(?![ء-ي])';
const LIFT_WANTED=[
  NOT_BEFORE+'(?<![ء-ي])[وف]?(?:ال)?(?:اهم|مهم|ضروري|لازم|مطلوب|اساس|اساسي|اكيد|اولويه|نبي|ابي|ابغ[ىيا]|نبغ[ىيا]|نريد|اريد|نحتاج|احتاج|يهمنا|يهمني|ودي|ودنا|لا\\s*بد|لا\\s+تنس[ء-ي]*|تاكد[ء-ي]*|ركز[ء-ي]*)\\s+(?:(?:شي|شيء|حاجه|جدا|مره|من|على|ان|يكون|فيه|فيها|ب|في)\\s+){0,3}'+LIFT_WORD,
  LIFT_WORD+'\\s+(?:(?:شي|جدا|عندنا|عندي|هو|يكون)\\s+)?(?:ضروري|لازم|مهم|مطلوب|اساسي|اكيد|اهم)(?!\\s+(?:ما|لا)\\s)'].join('|'), LIFT_ASKED=new RegExp([LIFT_WANTED,
  '(?<![ء-ي])(?:و?بس|و?لكن|و?فقط|و?الا|و?سو[ىي]|(?:ما\\s+)?عدا|باستثناء|(?<!(?<![ء-ي])[وف]?من\\s+)غير)\\s+'+LIFT_WORD,
  '(?<![ء-ي])(?:(?:ما|لا)\\s*(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|ا?ن?حتاج)(?:ه|ها|هم))\\s+'+LIFT_WORD,
  '(?<![ء-ي])[وب]{0,2}'+A_LIFT+'\\s+ال[ء-ي]+\\s+(?:'+NOT_NEEDED+'|(?:ما|لا)\\s*(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|ا?ن?حتاج)(?:ه|ها))(?![ء-ي])'].join('|'),'gu');
const LIFT_REFUSED=new RegExp([
  '(?<![\\p{L}\\p{N}_])'+A_NO+'\\s*(?:اي\\s+)?'+LIFT_WORD, LIFT_WORD+'\\s*:?\\s*(?:'+NOT_NEEDED+'|لا(?![ء-ي])|ملغي|(?:لا|ما)\\s*(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|ا?ن?حتاج)(?:ه|ها)?(?![ء-ي]))',
  '(?<![ء-ي])(?:محنا|ماحنا|ماني|مانا|احنا\\s+مو|مو|مب|مش)\\s+(?:محتاج[ء-ي]*|بحاجه)\\s+(?:الى\\s+|ل)?'+LIFT_WORD, '(?<![ء-ي])[وف]?(?:[نا]?كتفي|يكفي(?:نا|ني)?|كافي)\\s+(?:ب)?(?:ال)?(?:درج|سلم)(?![ء-ي])',
  '(?<![\\p{L}\\p{N}_])(?:'+NEGATION+'|'+NOT_NEEDED+'|(?:لا|ما)\\s*(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|يوجد|ا?ن?حتاج))(?:\\s+(?!(?:بس|لكن|ولكن|و?نبي|و?ابي)(?![ء-ي]))[ء-ي]+){1,4}\\s+(?:وكذلك|كذلك|وايضا|وكمان|وبرضو|وحتى|ولا)\\s+'+LIFT_WORD].join('|'),'u');
const LIFT_OUT=new RegExp(NO_LIFT.source+'|'+LIFT_WORD+'\\s*:?\\s*(?:ملغي|محذوف|مشطوب|مرفوض|مستبعد)(?![ء-ي])','gu'), plainNo=(text,at)=>[...text.matchAll(LIFT_OUT)].some(m=>m.index<=at&&at<m.index+m[0].length);
// Where the two do not agree: his words there, and `on` where the part he asks for it in refuses nothing and what follows refuses something else by name
// («نبي مصعد، ما له داعي النافورة»). `told`: the words the question asks him to write settle it, unless the opposite is just as plain.
const LIFT_TOLD=new RegExp('^\\s*(مع|بدون)\\s+'+A_LIFT+'\\s*$');
function liftUnsure(text,off) {
  const out={ask:'',on:false,told:''}, blank=one=>' '.repeat(one.length), own=text.replace(ANOTHER_LIFT,blank).replace(BY_THE_LIFT,blank), parts=own.split(/[\n،,.؛;!]/);
  const told=[...new Set(parts.map(part=>LIFT_TOLD.exec(part)?.[1]).filter(Boolean))];
  if(told.length===1&&!parts.some(part=>!LIFT_TOLD.test(part)&&(told[0]==='مع'?refusedOutright(part)&&!new RegExp('(?:بي|بغ[يىا]|ريد|حتاج)(?:ه|ها|هم)\\s+'+LIFT_WORD).test(part):new RegExp(LIFT_ASKED).test(part)&&!A_REFUSAL.test(part)))) { out.told=told[0]==='مع'?'on':'off'; return out; }
  for(const line of own.split('\n')) {
    if(off?![...line.matchAll(LIFT_ASKED)].some(m=>/(?:ه|ها|هم)\s+(?:ال)?[ء-ي]+$|\sال[ء-ي]+\s/.test(m[0])||!plainNo(line,m.index+m[0].length-1)):![...line.matchAll(new RegExp(LIFT_REFUSED,'gu'))].some(m=>!/:\s*$/.test(line.slice(0,m.index)))) continue;
    const between=line.split(/[،,.؛;!]/), at=between.findIndex(part=>OWN_LIFT.test(part)||!off&&LIFT_REFUSED.test(part)), his=between[at]??line;
    out.ask=(his.trim().split(/\s+/).length>1?his:line).trim();
    out.on=off&&between.filter(part=>OWN_LIFT.test(part)).every(part=>new RegExp(LIFT_WANTED,'u').test(part)&&!A_REFUSAL.test(part)&&!LIFT_REFUSED.test(part))&&!(between[at+1]!==undefined&&ONLY_REFUSED.test(between[at+1]));
    break;
  }
  return out;
}
// The shared reader tells «نافورة» from «وجوده» by the «ة», which the normalized words have lost: it is given his own.
const ownTa=(text,own)=>{ const his=new Set((String(own||'').match(/[ء-ي\u064B-\u0652]+ة(?![ء-ي])/g)||[]).map(normalize)); return his.size?text.replace(/[ء-ي]+ه(?![ء-ي])/g,word=>his.has(word)?word.slice(0,-1)+'ة':word):text; };
function readerSays(text,names,own) {
  const read=saidParts(ownTa(text,own)), plain=words=>words.replace(/ة/g,'ه'), parts=read.parts.map(row=>({...row,quote:plain(row.quote)})), unread=read.unread.map(plain), rows=parts.filter(row=>names(row.quote)), [no,yes]=[true,false].map(off=>rows.some(row=>Boolean(row.negated)===off));
  const line=at=>text.slice(text.lastIndexOf('\n',at-1)+1,(text+'\n').indexOf('\n',at));
  const said=row=>!row.negated&&SAID_YES.test(row.quote), its=rows.find(row=>!row.negated&&!said(row));
  // «غير مطلوب - مصعد»: a refusal over the line. «النافورة: لا - المصعد»: that one is the fountain's.
  const nameless=its&&unread.some((left,i)=>ONLY_REFUSED.test(left)&&line(its.start).includes(left)&&!(unread[i-1]&&new RegExp('[ء-ي]').test(unread[i-1])&&line(its.start).includes(unread[i-1])));
  // «القبو غير مطلوب - والمصعد»: is it refused with the one before it?
  const joined=its&&/^\s*$/.test(its.quote.replace(OWN_LIFT,''))&&parts.some(row=>row.negated&&row.end<=its.start&&/^\s*[/|•·–—-]\s*و\s*(?:ال)?[ء-ي]+$/.test(text.slice(row.end,its.end)));
  // «مصعد واحد والممر الخلفي: لا»: another thing stands between it and the refusal.
  const across=rows.find(row=>row.negated&&row.ids.length===1&&/\sو(?!لا\s|ال?مصعد)(?:ال)?[ء-ي]{3,}/.test(row.quote)&&!refusedOutright(row.quote)||row.negated&&(NOT_THERE.test(row.quote)||names===ownLift&&WISHED_LIFT.test(row.quote)));
  // «ولا يوجد حديقة ودرج ومصعد»: a refusal over several is sure only where the shared reader of negations divides it the same way.
  const shared=no&&!yes&&names===ownLift&&rows.every(row=>row.ids.length>1&&!refusedOutright(row.quote))&&!ruledOutWords(text,'elevator');
  const left=!rows.length&&unread.find(piece=>names(piece)), known=left?certain(text).filter(one=>names(text.slice(one.at,one.end))):[], outright=Boolean(left)&&!TWICE.test(left)&&!WISHED_LIFT.test(left)&&!IN_CASE.test(left)&&(refusedOutright(left)||known.length>0&&known.every(one=>one.no===true)), withOne=Boolean(left)&&!outright&&names===ownLift&&WITH_ONE.test(left);
  const parted=row=>row.negated?/^\s*(?:$|[\n،,.؛;!/|•·–—-])/.test(text.slice(row.end)):/[/|•·–—-]\s*$/.test(text.slice(0,row.start))&&!/^و/.test(row.quote)&&!AS_WELL.test(text.slice(row.start).split(/[\n،,.؛;!/|•·–—-]/,1)[0]);
  const doubt=no&&yes?rows.find(row=>row.negated).quote:left&&!outright&&!withOne?left:nameless||joined?line(its.start).trim():shared?rows[0].quote:across?.quote??'';
  let says=no&&yes?'both':no||outright?'off':yes||withOne?'on':'', unsure=doubt, told=false;
  if(names===ownLift) {
    const his=liftUnsure(text,says==='off');
    if(his.told) { says=his.told; unsure=''; told=true; }
    else if(says!=='both'&&!doubt) { if(his.on) says='on'; else unsure=his.ask; }
  }
  return {says,told,doubt:unsure,sure:no!==yes&&!unsure&&rows.every(row=>row.ids.length===1&&parted(row))};
}
// «بدون درج قدام المصعد», «بدون غرفة مصعد»: a place or a part said by it is not the lift.
const BY_THE_LIFT=new RegExp('(?<![ء-ي])[وفبل]?(?:ال)?(?:قدام|امام|مقابل|جنب|بجنب|بجانب|جوار|بجوار|عند|قرب|حول|خلف|ورا|وراء|يمين|يسار|تحت|فوق|غرفه|باب|ماكينه|بئر|بير|ضوضاء|صوت|ازعاج|انتظار)\\s+(?:ال)?'+A_LIFT+'(?![ء-ي])','g');
const OWN_LIFT=new RegExp('(?<![ء-ي])[وفبل]{0,2}(?:ال|لل)?'+A_LIFT+'(?![ء-ي])'), ownLift=words=>OWN_LIFT.test(words.replace(ANOTHER_LIFT,' ').replace(BY_THE_LIFT,' '));
// The same words as he wrote them: `piece` is of the normalized text.
const hisOwn=(text,piece)=>{ const want=piece.replace(/\s+/g,' ').trim(); for(const cut of [/\n/,/[\n،,.؛;!؟?]/]) { const his=text.split(cut).map(one=>one.trim()).filter(one=>normalize(one).replace(/\s+/g,' ').includes(want)).sort((a,b)=>a.length-b.length)[0]; if(his&&his.length<want.length+40) return his; } return piece; };
// «عمارة سكنية المصعد غير مطلوب: 20 × 25 م»: a whole refusal, whatever the colon after it opens.
const REFUSED_WHOLE=new RegExp('((?<![ء-ي])(?:ال)?'+A_LIFT+'[^\\S\\n]+'+NOT_NEEDED+')[^\\S\\n]*[:=]','g'), liftFirst=(said,own)=>readerSays(said.replace(KEPT_LIFT,' ').replace(REFUSED_WHOLE,'$1.'),ownLift,own);
// «… مع مصعد», «… - بدون ملحق» at the end of a description that is asked about that very thing without them: the words the question told him to
// write, however he joined them. «الناس ما تستأجر بدون مصعد» answers nothing: nothing was asked before it.
const thingOf=item=>{ const word=normalize(item.bare||item.word||'').replace(/^ال/,'').trim(); return new RegExp('^'+A_LIFT+'$').test(word)?'مصعد':word; };
const LAST_WORDS=/(?<![ء-ي])و?\s*(مع|بدون)[^\S\n]+((?!(?:مع|بدون)(?![ء-ي]))[ء-ي]+(?:[^\S\n]+(?!و|(?:مع|بدون)(?![ء-ي]))[ء-ي]+){0,2})[^ء-ي\d]*$/, NOT_HIS=/(?<![ء-ي])(?:ما|لا|مو|مب|موب|مش)\s*[ينت][ء-ي]+(?<!ه|ها|هم)(?:\s+[ء-ي]+)?\s*$/;
function answers(said,own) {
  const tail=[]; let rest=said, last;
  while(tail.length<6&&(last=LAST_WORDS.exec(rest))&&last.index) {
    rest=rest.slice(0,last.index); if(last[1]==='بدون'&&NOT_HIS.test(rest)) break;
    tail.unshift({at:last.index,how:last[1],thing:thingOf({word:last[2]})});
  }
  // One answer after another: the last one settles a question, and an answer against the one before it asks again.
  const found=new Map(), asked=(text,thing)=>unclearItems(text).some(item=>[item,...item.others||[]].some(one=>thingOf(one)===thing))||thing==='مصعد'&&Boolean(liftFirst(text,own).doubt);
  for(const {at,how,thing} of tail) {
    const before=found.get(thing);
    if(before===undefined?asked(said.slice(0,at),thing):before==='') found.set(thing,how);
    else if(before&&before!==how) found.set(thing,'');
  }
  for(const [thing,how] of found) if(!how) found.delete(thing);
  return found;
}
function liftRead(said,own) {
  const his=liftFirst(said,own), how=his.told?'':answers(said,own).get('مصعد');
  return how?{says:how==='مع'?'on':'off',told:true,doubt:'',sure:true}:his;
}
// A change written after the description is read as a change (briefChoices): «شيل المصعد وحطه عند المدخل» takes none away here either.
function liftRuledOut(brief,own) {
  const said=splitChange(brief)[0], {says}=liftRead(said,own);
  return says==='off'||!says&&NO_IN_ENGLISH.test(said);
}
// Rooms whose place the plan fixes, and where it puts them relative to the street.
const roomPlaces=[
  {key:'majlis',label:'المجلس',noun:'مجلس(?!\\s+(?:لل)?(?:حريم|نساء|النساء|السيدات))(?:\\s+(?:ال)?(?:رجال|ضيوف))?',plan:'front',drawn:'على واجهة الشارع قرب مدخل الشقة'},
  {key:'living',label:'الصالة',noun:'(?:صاله(?:\\s+(?:ال)?(?:معيشه|عائليه|جلوس))?|(?:غرفه\\s+)?(?:ال)?معيشه)(?!\\s+(?:ال)?طعام)',plan:'front',drawn:'على واجهة الشارع في طرف الشقة'},
  {key:'bedrooms',label:'غرف النوم',noun:'غرف(?:ه)?\\s+(?:ال)?نوم(?:\\s+(?:ال)?(?:رئيسيه|ماستر))?',plan:'back',drawn:'في الخلف بعيداً عن الشارع'},
  {key:'kitchen',label:'المطبخ',noun:'مطبخ',plan:null},
  {key:'dining',label:'صالة الطعام',noun:'(?:صاله|غرفه)\\s+(?:ال)?طعام|مقلط',plan:null}
];
function roomPlacesIn(t,street) {
  const found=[];
  for(const room of roomPlaces) {
    for(const match of t.matchAll(new RegExp('(?<![ء-ي])(?:و|ب|ل|ف)?(?:ال)?(?:'+room.noun+')(?![ء-ي])','g'))) {
      if(negatedBefore(t.slice(Math.max(0,match.index-24),match.index))) continue;
      const scope=t.slice(match.index+match[0].length).slice(0,60).split(clauseEnd,1)[0];
      const place=placeIn(scope,{rooms:true});
      if(!place||place.kind==='central') continue;
      // Relative to the street: the side the plan puts this room on, if any.
      const toStreet=place.kind==='cardinal'?(place.side===street?'front':place.side===opposite[street]?'back':'other'):
        place.kind==='street'||place.kind==='front'?'front':place.kind==='away'||place.kind==='back'?'back':'other';
      found.push({...room,asked:place.asked,applied:Boolean(room.plan)&&toStreet===room.plan});
      break;
    }
  }
  return found;
}
// Review 26 (owner's rule: a room size is clear between the finished faces of the walls,
// on the centrelines only when he says so): «مطبخ 5.75 × 5.50 م» was read nowhere and the
// kitchen was drawn 5.61 × 4.78 m clear without a word. The free draft keeps its rooms'
// sizes, so a stated size is read as the signed-in page reads it (brief-program roomSizes)
// and named in «فهمنا» beside the size that will be drawn, measured the way it was asked.
const sizedRooms={kitchen:{ids:['kitchen'],label:'المطبخ',he:true},majlis:{ids:['majlis'],label:'المجلس',he:true},
  living:{ids:['living'],label:'الصالة'},dining:{ids:['dining'],label:'صالة الطعام'},
  master_bedroom:{ids:['master'],label:'غرفة النوم الرئيسية'},bedroom:{ids:['bed1','bed2'],label:'غرفة النوم'},
  laundry:{ids:['laundry'],label:'غرفة الغسيل'},dressing:{ids:['wardrobe'],label:'غرفة الملابس'}};
// A size said with the building, the land, a yard or the street is not a room's.
const notARoomSize=/مبنى|مباني|عماره|بنايه|قطعه|فناء|افنيه|حوش|باحه|شارع|منور|(?<![ء-ي])(?:ال)?(?:ارض|صك|سور)(?![ء-ي])/;
const sizeSaid=(w,d,basis)=>basis===CENTRELINE?'محوري '+fmt(w)+' × '+fmt(d)+' م':fmt(w)+' × '+fmt(d)+' م صافيًا';
function statedRoomSizes(t) {
  return roomSizes(t).filter(r=>sizedRooms[r.role]&&!notARoomSize.test(r.evidence)).map(r=>{
    const room=sizedRooms[r.role], every=r.role==='bedroom'&&r.count>=3;
    return {role:r.role,he:Boolean(room.he),ids:every?['bed1','bed2','master']:room.ids,
      label:r.role==='bedroom'&&r.count>1?'غرف النوم':room.label,sides:r.sides,basis:r.basis,asked:sizeSaid(...r.sides,r.basis)};
  });
}
// The sizes the model draws for those rooms in every flat and floor, the longer side first
// when the visitor wrote it first.
// Two sizes say where each is drawn: the room's name («غرفة نوم ١»), else its storeys
// («الأرضي» against «الأول والثاني», the living room a balcony shortens), else its flat
// (final audit 2026-12-11: «الصالة 6.97 × 4.18 / 5.38 × 4.18» said neither).
function drawnRoomSizes(model,size) {
  const seen=new Map();
  for(const [template,floor] of Object.entries(model.floors)) for(const room of floor.rooms) {
    if(!room.unit_id||!size.ids.some(id=>room.id===room.unit_id+'_'+id)) continue;
    const [w,d]=size.basis===CENTRELINE?room.rect.slice(2):clearRoomSize(room,floor.rooms,model);
    const [long,short]=[Math.max(w,d),Math.min(w,d)];
    const text=size.sides[0]>=size.sides[1]?sizeSaid(long,short,size.basis):sizeSaid(short,long,size.basis);
    const where=seen.get(text)||{rooms:new Set(),levels:new Set(),units:new Set()};
    where.rooms.add(room.name);where.units.add(room.unit_id.split('_').pop());
    for(const level of model.levels||[]) if(level.template===template) where.levels.add(level.index);
    seen.set(text,where);
  }
  const all=[...seen];
  if(all.length<2) return all.map(([text])=>text);
  const apart=key=>new Set(all.map(([,where])=>[...where[key]].sort().join('|'))).size===all.length&&all.every(([,where])=>where[key].size);
  const by=apart('rooms')&&all.every(([,where])=>where.rooms.size===1)?'rooms':apart('levels')?'levels':apart('units')?'units':null;
  const unitWord={east:'الشقة الشرقية',west:'الشقة الغربية'};
  const say=where=>by==='rooms'?[...where.rooms][0]
    :by==='levels'?[...where.levels].sort((a,b)=>a-b).map(i=>levelsAr[i]||String(i)).join(' و')
    :[...where.units].map(u=>unitWord[u]||u).join(' و');
  return all.map(([text,where])=>by?text+' ('+say(where)+')':text);
}

// Values the visitor typed in the form: a positive number, or nothing. Never a prefilled default.
function formValues(form) {
  const value=key=>{const n=Number(form?.[key]);return form?.[key]!==''&&form?.[key]!=null&&Number.isFinite(n)&&n>0?n:undefined;};
  // The visitor's choice between a text value and a field value that disagreed.
  const prefer=Object.fromEntries(['width','depth','levels','plot'].filter(key=>['text','form'].includes(form?.prefer?.[key])).map(key=>[key,form.prefer[key]]));
  return {width:value('width'),depth:value('depth'),levels:value('levels'),plotWidth:value('plotWidth'),plotDepth:value('plotDepth'),prefer};
}

// A question, not a refusal: the brief is supported once the missing value is given.
// extra: {proposal:{width,depth}} a building size the visitor can approve in one tap,
// or {designer:true} when the way on is the AI designer.
function ask(message,missing,extra={}) {
  const error=new Error(message);
  error.code='LOCAL_APARTMENT_UNSUPPORTED';error.question=true;error.missing=missing;
  Object.assign(error,extra);
  throw error;
}

// The setbacks a brief states, read as the server's brief check reads them
// (acs_brief_check.setback_words; the cases are shared in
// tests/remediation/fixtures/brief_check/setback_words.json). Live QA 2026-12-10: «الارتداد
// الأمامي 4 متر والخلفي 2 متر والجانبي 2 متر» on a stated land was answered with the default
// setbacks for apartment buildings, as if the brief had said none.
// [{side, metres}] in order; side: front, back, sides (read from the street), N, E, S, W or all.
const setbackAround={N:['E','W'],S:['E','W'],E:['N','S'],W:['N','S']};
// {edge: metres} of stated setbacks, front / back / sides read from the street side; a side
// stated twice keeps the largest (acs_brief_check.stated_setbacks).
function setbackEdges(rows,street) {
  const out={};
  for(const {side,metres} of rows||[]) {
    const edges=side==='all'?cardinalEdges:cardinalEdges.includes(side)?[side]:
      side==='front'?[street]:side==='back'?[opposite[street]]:side==='sides'?setbackAround[street]:[];
    for(const edge of edges) if(metres>=0) out[edge]=Math.max(out[edge]??0,metres);
  }
  return out;
}

// What the land leaves for an apartment building under the setbacks the brief states and,
// for the other sides, the stated default setbacks and coverage (core/plot-rules.mjs: the
// same defaults the signed-in page and the server state). Launch round 3, L3-3: a 20 × 25 m
// plot was answered with «مثل: عرض المبنى ٢٠ م وعمقه ٢٥ م بعد الارتدادات», the plot itself,
// and a building equal to the plot was drawn without a word about setbacks.
const round2=value=>Math.round(value*100)/100;
function plotAllowance(plot,entrance,levels,stated=[],streetWidth=null) {
  const street=entrance??'N';
  if(!(plot?.w>0&&plot?.d>0)) return null;
  const given=setbackEdges(stated,street);
  const p=plotPreview({villa:false,levels:levels??1,units:levels?2*levels:null,width:plot.w,depth:plot.d,streets:[street],streetWidth,
    setbacks:given,placement:'none'});
  if(!p.setbacks) return null;
  const s=p.setbacks, back=opposite[street];
  const free={w:round2(Math.max(0,plot.w-s.E-s.W)),d:round2(Math.max(0,plot.d-s.N-s.S))};
  const envelope=p.ready?{w:p.envelope[2],d:p.envelope[3]}:null;
  const told=cardinalEdges.filter(edge=>p.sources[edge]==='user');
  return {front:s[street],other:Math.max(...cardinalEdges.filter(e=>e!==street).map(e=>s[e])),
    back:s[back],side:Math.max(...setbackAround[street].map(e=>s[e])),setbacks:s,told,
    stated:told.length?(stated||[]).map(({side,metres})=>({side,metres})):[],coverage:p.coverage,
    cap:round2(p.coverage*plot.w*plot.d),free,envelope,capped:Boolean(envelope&&(envelope.w<free.w-1e-6||envelope.d<free.d-1e-6)),
    street,streetAssumed:entrance===undefined};
}
// Which setbacks these are: the defaults, the visitor's, or the visitor's with defaults on the other sides.
const setbacksOf=a=>!a.told.length?' الافتراضية':a.told.length===4?' التي ذكرتها':'';
function setbackWords(a,{coverage=false}={}) {
  const streetSide=a.streetAssumed?' م من الشارع في الشمال افتراضاً':' م من جهة الشارع';
  if(!a.told.length)
    return 'الارتدادات الافتراضية للعمائر ('+metresAr(a.front)+streetSide+
      ' و'+metresAr(a.other)+' م من الجهات الأخرى'+(coverage?'، ونسبة بناء '+Math.round(a.coverage*100)+'٪':'')+')';
  const back=opposite[a.street], sides=setbackAround[a.street], told=[], assumed=[];
  const put=(edges,where)=>(a.told.includes(edges[0])?told:assumed).push(metresAr(a.setbacks[edges[0]])+where);
  put([a.street],streetSide);
  put([back],' م من الخلف');
  if(a.setbacks[sides[0]]===a.setbacks[sides[1]]&&a.told.includes(sides[0])===a.told.includes(sides[1])) put(sides,' م من الجانبين');
  else for(const edge of sides) put([edge],' م من '+sideAr[edge]);
  return 'الارتدادات التي ذكرتها ('+told.join('، و')+')'+
    (assumed.length?' والافتراضية للعمائر في بقية الجهات ('+assumed.join('، و')+')':'')+
    (coverage?'، ونسبة بناء افتراضية '+Math.round(a.coverage*100)+'٪':'');
}
const sizeAr=(w,d)=>metresAr(w)+' × '+metresAr(d)+' م';
// The largest building, in half metres, inside what the land leaves that this layout
// can actually draw; null when none can.
function proposedBuilding(a,levels,height,options) {
  if(!a.envelope) return null;
  const half=value=>Math.floor(value*2+1e-9)/2;
  const width=Math.min(half(a.envelope.w),SIZE_RANGE.width[1]), depth=Math.min(half(a.envelope.d),SIZE_RANGE.depth[1]);
  if(width<SIZE_RANGE.width[0]||depth<SIZE_RANGE.depth[0]) return null;
  try { design(width,depth,levels??2,height,'local_brief',{entrance:options.entrance??'N',courtyard:options.courtyard||null,noLift:options.noLift}); }
  catch { return null; }
  return {width,depth,largest:width<half(a.envelope.w)||depth<half(a.envelope.d)};
}
// The smallest building, in half metres from `from`, that this layout draws with what was
// asked (a courtyard needs more room), no larger than `max` or the supported range; null
// when none. The width and depth limits are separate, so each is found on its own.
function smallestBuilding(levels,height,options,from,max) {
  const half=value=>Math.ceil(value*2-1e-9)/2;
  const draws=(w,d)=>{
    try { design(w,d,levels??2,height,'local_brief',{entrance:options.entrance??'N',courtyard:options.courtyard||null,noLift:options.noLift}); return true; }
    catch { return false; }
  };
  const top={w:Math.min(max.w,SIZE_RANGE.width[1]),d:Math.min(max.d,SIZE_RANGE.depth[1])};
  let width=Math.max(half(from.w),SIZE_RANGE.width[0]);
  while(width<=top.w+1e-9&&!draws(width,top.d)) width+=0.5;
  if(width>top.w+1e-9) return null;
  let depth=Math.max(half(from.d),SIZE_RANGE.depth[0]);
  while(depth<=top.d+1e-9&&!draws(width,depth)) depth+=0.5;
  return depth>top.d+1e-9?null:{width,depth};
}
// Only the land was given: say what it leaves, then propose a size to approve, or say
// plainly that this free layout cannot draw it and where it can be designed.
function askFromPlot(plot,a,levels,height,options) {
  const floors=levels===undefined;
  const left=a.envelope??a.free;
  const head='ذكرت الأرض فقط. على أرض '+sizeAr(plot.w,plot.d)+' تبقى بعد '+setbackWords(a,{coverage:a.capped})+
    (a.envelope?' مساحة بناء نحو '+sizeAr(left.w,left.d)+'.':' مساحة بناء لا تكفي لمبنى.');
  const proposal=proposedBuilding(a,levels,height,options);
  // The simplified studio shows the description alone: no field is named there.
  const where=options.fields===false?' في الوصف':' في الوصف أو في الحقول';
  if(proposal)
    ask(head+' نقترح مبنى '+sizeAr(proposal.width,proposal.depth)+(proposal.largest?'، وهو أكبر ما يرسمه المولّد على جهازك':'')+
      (options.fields===false?': اكتب في الوصف «عرض المبنى '+metresAr(proposal.width)+' م وعمقه '+metresAr(proposal.depth)+' م»، أو مقاساً آخر.':
        ': اعتمده، أو اكتب مقاساً آخر'+where+'.')+(floors?' وكم عدد أدواره شاملة الأرضي؟':''),
      ['width','depth',...(floors?['levels']:[])],{proposal:{width:proposal.width,depth:proposal.depth}});
  const fits=a.envelope&&a.envelope.w>=SIZE_RANGE.width[0]&&a.envelope.d>=SIZE_RANGE.depth[0];
  const size=' اكتب عرض المبنى وعمقه'+(floors?' وعدد أدواره شاملة الأرضي':'')+where+'.';
  const designer='صمّم عمارتك، أو فيلا على هذه الأرض، مع المصمم بالذكاء الاصطناعي بعد تسجيل مجاني، فهو يقرأ وصفك كما كتبته.';
  if(fits) ask(head+' ولا يتسع هذا المقاس لتوزيع المولّد على جهازك بما طلبت. '+designer+' أو جرّب مقاساً آخر:'+size,
    ['width','depth',...(floors?['levels']:[])],{designer:true});
  // Review 2026-12-08 (FM-6): a 20 × 30 m plot was refused with the numbers but no way on
  // that fits. Said in order: what the land leaves, what this layout needs and what is
  // short, then the nearest ways on: the smallest larger land it would fit, smaller
  // setbacks where the municipality allows them, or the AI designer (a villa too).
  const short=[left.w<SIZE_RANGE.width[0]?'العرض '+metresAr(SIZE_RANGE.width[0]-left.w)+' م':'',
    left.d<SIZE_RANGE.depth[0]?'العمق '+metresAr(SIZE_RANGE.depth[0]-left.d)+' م':''].filter(Boolean);
  const land=a.envelope?landThatFits(plot,a.streetAssumed?undefined:a.street,levels,a.stated):null;
  // Review 2026-12-09: the way on through smaller setbacks had no size to approve. The
  // smallest building this layout draws, when the land itself holds it, is offered in one
  // tap; «فهمنا» then says it is larger than the default setbacks leave, before drawing.
  const tight=smallestBuilding(levels,height,options,{w:SIZE_RANGE.width[0],d:SIZE_RANGE.depth[0]},{w:plot.w,d:plot.d});
  const smaller=tight?'ارتدادات أصغر إن سمحت بها البلدية: '+(options.fields===false?
      'اكتب في الوصف «عرض المبنى '+metresAr(tight.width)+' م وعمقه '+metresAr(tight.depth)+' م»، أصغر ما يرسمه المولّد على جهازك بما طلبت، أو مقاساً آخر.':
      'اعتمد مبنى '+sizeAr(tight.width,tight.depth)+'، أصغر ما يرسمه المولّد على جهازك بما طلبت، ونبيّن لك قبل الرسم أنه أكبر مما تتركه الارتدادات'+setbacksOf(a)+'؛ أو اكتب مقاساً آخر'+where+'.')+
      (floors?' وكم عدد أدواره شاملة الأرضي؟':''):
    'ارتدادات أصغر إن سمحت بها البلدية:'+size;
  ask(head+' والعمارة التي يرسمها المولّد على جهازك (شقتان في كل دور) لا يقل مقاسها عن '+
      sizeAr(SIZE_RANGE.width[0],SIZE_RANGE.depth[0])+(short.length?'، فينقص '+short.join(' و'):'')+'.'+
      ' أقرب الحلول: '+(land?'أرض '+sizeAr(land.w,land.d)+' أو أكبر؛ أو ':'')+smaller+' أو '+designer,
    ['width','depth',...(floors?['levels']:[])],
    {designer:true,...(tight?{proposal:{width:tight.width,depth:tight.depth,smaller_setbacks:true}}:{})});
}
// The smallest land, from the one given, in half metres, whose default setbacks and
// coverage leave room for this layout's smallest building; null within 20 m more each way.
function landThatFits(plot,entrance,levels,stated) {
  const fits=(w,d)=>{const a=plotAllowance({w,d},entrance,levels,stated);
    return Boolean(a?.envelope&&a.envelope.w>=SIZE_RANGE.width[0]-1e-9&&a.envelope.d>=SIZE_RANGE.depth[0]-1e-9);};
  let best=null;
  for(let w=plot.w;w<=plot.w+20+1e-9;w+=0.5) {
    if(best&&w*plot.d>=best.w*best.d-1e-9) break;
    for(let d=plot.d;d<=plot.d+20+1e-9;d+=0.5) {
      if(best&&w*d>=best.w*best.d-1e-9) break;
      if(fits(w,d)) { best={w,d}; break; }
    }
  }
  return best;
}
// The yard the visitor asked for, on the land: the building is kept at the setback of the
// opposite side so that the open land is on the side asked for (placeOnPlot stands it there).
// The free draft leaves that land open, and says so with the yard's approximate depth.
function yardReading(kind,plot,a,width,depth,kinds=[kind]) {
  const street=a.street, back=opposite[street], northSouth=street==='N'||street==='S';
  const along=northSouth?plot.d-depth:plot.w-width, across=northSouth?plot.w-width:plot.d-depth;
  const sides=cardinalEdges.filter(e=>e!==street&&e!==back);
  const reading={
    rear:{edges:[back],depth:along-a.front,placement:'building_at_street_setback',
      note:'هو ما تتركه الارتدادات من أرضك خلف المبنى: نضع المبنى عند ارتداد الشارع ('+metresAr(a.front)+' م) ليبقى الحوش خلفه'},
    // With a rear yard asked for too, the building stands at the street setback for both.
    front:kinds.includes('rear')?{edges:[street],depth:Math.min(a.front,along),placement:'building_at_street_setback',
      note:'هو ارتداد الشارع أمام المبنى، لأنك طلبت حوشاً خلفياً أيضاً'}:{edges:[street],depth:along-a.back,placement:'building_at_rear_setback',
      note:'هو ما تتركه الارتدادات من أرضك أمام المبنى: نضع المبنى عند الارتداد الخلفي ('+metresAr(a.back)+' م) ليبقى الحوش أمامه'},
    side:{edges:sides,depth:across-a.side,placement:'building_at_other_side_setback',
      note:'هو ما تتركه الارتدادات من أرضك على أحد جانبي المبنى: نضع المبنى عند ارتداد الجانب الآخر ('+metresAr(a.side)+' م) ليبقى الحوش بجانبه'},
    outside:{edges:[...cardinalEdges],depth:null,placement:'setbacks_around_building',
      note:'هو ما يبقى من أرضك حول المبنى بعد الارتدادات'}
  }[kind];
  const where={rear:'خلف المبنى',front:'أمام المبنى',side:'بجانب المبنى',outside:'حول المبنى'}[kind];
  const area=round2(plot.w*plot.d-width*depth), metres=reading.depth===null?null:round2(Math.max(0,reading.depth));
  const none=metres===null?area<1:metres<0.5;
  const value=none?'لا يترك المبنى أرضاً مفتوحة '+where+' على هذه الأرض':
    metres===null?'أرض مفتوحة '+where+'، نحو '+metresAr(area)+' م² في مجموعها':
    'أرض مفتوحة '+where+(kind==='side'?' بعرض':' بعمق')+' نحو '+metresAr(metres)+' م';
  return {kind,label:yardLabel[kind],edges:reading.edges,depth_m:metres,area_m2:area,placement:reading.placement,
    value,note:reading.note+'. ترسمه المسودة أرضاً مفتوحة.',warn:none};
}
// A drawn building measured against what the land leaves: shown on «فهمنا» and kept
// with the model's assumptions, never left unsaid.
function setbackReading(plot,a,width,depth) {
  const covers=width>=plot.w-1e-9&&depth>=plot.d-1e-9;
  const outside=width>a.free.w+1e-9||depth>a.free.d+1e-9;
  const over=!outside&&width*depth>a.cap+1e-6;
  const status=covers?'covers_plot':outside?'outside':over?'coverage':'within';
  const rule=setbackWords(a,{coverage:true});
  const check='نرسم المبنى كما طلبت؛ راجع اشتراطات البلدية قبل اعتماد مقاسه.';
  const text={
    within:{value:'ضمن المساحة التي تتركها الارتدادات'+setbacksOf(a),note:rule+'. تُراجع مع اشتراطات البلدية.'},
    covers_plot:{value:'لا يترك المبنى أي ارتداد، فهو يغطي الأرض كلها',note:rule+' تترك نحو '+sizeAr(a.free.w,a.free.d)+'. '+check},
    outside:{value:'المبنى أكبر مما تتركه الارتدادات'+setbacksOf(a)+' (نحو '+sizeAr(a.free.w,a.free.d)+')',note:rule+'. '+check},
    coverage:{value:'مساحة المبنى '+metresAr(width*depth)+' م² أكبر من نسبة البناء الافتراضية '+Math.round(a.coverage*100)+'٪ ('+metresAr(a.cap)+' م²)',note:rule+'. '+check}
  }[status];
  return {status,front:a.front,other:a.other,coverage:a.coverage,free:a.free,street:a.street,street_assumed:a.streetAssumed,
    ...(a.stated.length?{setbacks_m:{...a.setbacks},stated:a.stated}:{}),
    value:text.value,note:text.note,warn:status!=='within'};
}

// The side, the court and the lift of a description. A change written after it (withChange) is the later word on each.
// The western layout has its entrance on the north and no court: only the lift is read of it.
function briefChoices(text,west=false) {
  const [first,later]=splitChange(text), t=normalize(first), asked=later&&liftAsked(later);
  const of=words=>withoutElsewhere(words,later), next=later&&of(changeWords(later));
  const noLift=asked&&asked!=='both'?asked==='off':undefined;
  if(west) return {entrance:'N',noLift,courtyard:undefined};
  return {entrance:(later?entranceDirection(next):undefined)??entranceDirection(t), noLift,
    courtyard:later?courtyardChoice(of(normalize(later)),courtyardChoice(t)||false)??courtyardChoice(t):courtyardChoice(t)};
}
// «بناية ثلاث طوابق كل طابق شقتين»: a building named in general, with flats on its storeys, is an apartment
// building whatever he calls it (owner's list, 29 Dec 2026), when nothing else is in it: «مبنى حضانة … وشقة
// للمديرة» and «مبنى ٣ ادوار تحت عيادات» are not (visitor check, 29 Dec 2026), nor is one with a word nobody here
// knows: «مبنى ٣ أدوار، أول دور ملحمة والباقي شقق».
const FLATS_BUILDING=new RegExp('^[^]{0,60}?(?<![ء-ي])(?:ال)?(?:بنايه|مبنى|مبني)(?![ء-ي])[^]{0,200}?(?<![ء-ي])(?:و|ف|ب|ل)?(?:ال)?(?:شقه|شقق|شقتين|شقتان)(?![ء-ي])');
const flatsOnly=text=>{const {uses,kind,doubt}=besidesHomes(text);return !uses.length&&!kind&&!doubt;};

// fields:false is the simplified studio's description alone: its questions never point
// to size fields it does not show (outside test team, round 4).
export function apartmentFromBrief(text,form={},{fields=true}={}) {
  const t=normalize(text);
  const apartment=/(?<![\p{L}\p{N}])[وبفل]?(?:ال)?(?:عماره|مبنى\s+سكني|بنايه\s+سكنيه|apartment\s+building|residential\s+building)(?!\p{L})/u.exec(t.slice(0,260));
  // «بناية ثلاث طوابق كل طابق شقتين» is one too, when nothing else is in it.
  if(!apartment&&!(FLATS_BUILDING.test(t)&&flatsOnly(text))) return null;
  const before=apartment?t.slice(0,apartment.index):'';
  // A rejected alternative or a neighbouring building is not the requested project.
  if(negatedBefore(before)||/(?:بجوار|بجانب|جنب|بالقرب\s+من|مثل|بدل|مقابل)\s*$/.test(before)) return null;
  if(/^(?:(?:ابي|ابغ[يىا]|اريد|نبي|نبغ[يىا]|نحتاج|تصميم|صمم|انشئ|ابن|لي)\s+)*(?:ال)?(?:مستودع|مصنع|فيلا|فله|مدرسه)(?![ء-ي])/.test(before.trim())) return null;
  if(/^(?:صمم\s+|انشئ\s+|ابن\s+)?(?:مستودع|مصنع|فيلا|مدرسه)/.test(t.trim())) return null;
  const west=wantsWestCore(t);
  const understanding={}, {entrance,courtyard,noLift}=briefChoices(text,west), yards=yardChoice(t);
  const model=buildRequestedApartment(t,formValues(form),{west,entrance,courtyard,noLift,yards,understanding,fields,shapes:statedShapes(text),features:statedFeatures(text),other:otherEntrance(text),said:String(text)});
  const meta=model.meta.acs_apartment;
  understanding.entrance={value:meta.street_edge,source:entrance===undefined?'assumed':'text'};
  understanding.courtyard=courtyardRead(courtyard);
  // The entrance side is the one value still assumed; say so.
  if(entrance===undefined)
    meta.assumptions.push('لم تحدد جهة المدخل؛ وُضع المدخل في الواجهة الشمالية افتراضاً قابلاً للتعديل.');
  meta.understanding=understanding;
  meta.brief=String(text);
  return model;
}

const sideAr={N:'الشمال',E:'الشرق',S:'الجنوب',W:'الغرب'};
const courtyardRead=courtyard=>courtyard?{value:{w:courtyard.width,d:courtyard.depth},source:courtyard.sized?'text':'assumed_size'}:
  {value:null,source:courtyard===false?'text':'none'};
// The brief drawn with this side and this courtyard: the ones the visitor chose after he wrote it. What it says
// of the drawing (what the draft does not draw, the sizes asked and drawn, the yard) is then true of the edited plan.
// null for a drawing kept from before its brief was, or whose brief cannot be drawn with the edit.
function briefAfterEdit(prior,existing,choice) {
  if(!prior.brief||!prior.understanding) return null;
  const t=normalize(prior.brief), understanding={}, land=prior.understanding.plot;
  const form={...existing,...(landKnown(land)?{plotWidth:land.w,plotDepth:land.d}:{}),prefer:{width:'form',depth:'form',levels:'form',plot:'form'}};
  try {
    const drawn=buildRequestedApartment(t,form,{...choice,yards:yardChoice(t),understanding,fields:true,
      shapes:statedShapes(prior.brief),features:statedFeatures(prior.brief),other:otherEntrance(prior.brief),said:prior.brief}).meta.acs_apartment;
    return {understanding,assumptions:drawn.assumptions,yards:drawn.yards};
  } catch { return null; }
}
export const FIXED_DRAFT='درج ومصعد مشتركان في الوسط بين الشقتين، شقتان في كل دور، ثلاث غرف نوم لكل شقة، وتوزيع الغرف نفسه في كل شقة';
const floorsAr=floorsWords;
const flatsAr=flatsWords;
const metresAr=n=>String(Number(n.toFixed(2)));
// Four storeys of flats and more need a second, separate stair (acs_life_safety EXIT_COUNT,
// readiness FB-10); the free draft draws one, so its review blocks approval until one is added.
export const SECOND_STAIR_FROM=4;
// From this many storeys ACS assumes a lift (acs_apartment_quality LIFT_MIN_STOREYS).
const LIFT_ASSUMED_FROM=4;
export const SECOND_STAIR_LINE='من أربعة أدوار فأكثر يلزم درجان منفصلان للهروب، والمسودة المجانية ترسم درجًا واحدًا؛ فلا تُعتمد حتى يُضاف الدرج الثاني بالتصميم مع المصمم بالذكاء الاصطناعي';
// The shared stair drawn narrower than 1.20 m because the building does not hold a wider one.
const narrowStairLine=({flight_m:flight,shared_flight_m:shared})=>'الدرج المشترك: رُسم بعرض '+flight.toFixed(2)+' م لكل قلبة، '+
  'لأن أبعاد المبنى لا تتسع لدرج بعرض '+shared.toFixed(2)+' م الذي يعتمده ACS لدرج تشترك فيه عدة شقق. زِد عمق المبنى من جهة المدخل، أو '+
  'صمّمه مع المصمم بالذكاء الاصطناعي';
// No plot in the brief, or its area alone: said once on «فهمنا», and once in the saved drawing's review (acs_plot_rules).
const NOT_DRAWN_LINE='لم ترسمه المسودة المجانية بعد: ';
const landKnown=plot=>plot?.w>0&&plot?.d>0;
export const NO_PLOT_LINE='لم تذكر أبعاد الأرض، فرُسم المبنى وحده ولم تُفحص الارتدادات ولا نسبة البناء';
// The line «فهمنا» shows above the table of room sizes asked and drawn.
export const SIZES_LINE='مقاسات الغرف: تثبّت المسودة المجانية مقاسات الغرف في كل شقة، فتُرسم كما في الجدول أدناه؛ لتغييرها صمّم مع المصمم بالذكاء الاصطناعي';
// The guest confirmation card «فهمنا: …», derived from the model that «ارسم» will draw.
// Each row is plain Arabic; assumed rows are flagged for the visitor.
export function apartmentConfirmation(model) {
  const a=model?.meta?.acs_apartment, u=a?.understanding;
  if(!u) return null;
  if(a.layout===WEST_LAYOUT)return westConfirmation(model);
  const levels=a.occupied_levels, rows=[];
  const groundNote={added:'أضفنا الأرضي إلى العدد الذي ذكرته',stated_inclusive:'شاملة الأرضي كما ذكرت',
    listed:'حسب الأدوار التي عددتها',form:'من حقل عدد الأدوار (شاملة الأرضي)',
    read_inclusive:'حسبنا الأرضي ضمن العدد لأنك لم تذكره'}[u.levels.ground];
  rows.push({key:'levels',label:'الأدوار',
    value:levels===1?'دور واحد (الأرضي فقط)':floorsAr(levels)+': الأرضي و'+floorsAr(levels-1)+' فوقه',
    note:groundNote+(u.levels.chosen?' — اخترتَه حين اختلف الوصف عن الحقل':''),assumed:u.levels.ground==='read_inclusive'&&levels>1});
  const from=source=>source==='form'?'من الحقول':'من وصفك';
  rows.push({key:'building',label:'المبنى',value:'عرض '+metresAr(a.width_m)+' م × عمق '+metresAr(a.depth_m)+' م',
    note:(u.width.source===u.depth.source?from(u.width.source):'العرض '+from(u.width.source)+' والعمق '+from(u.depth.source))+
      (u.width.chosen||u.depth.chosen?' — اخترتَه حين اختلف الوصف عن الحقل':''),assumed:false});
  if(u.plot) rows.push({key:'plot',label:'الأرض',value:u.plot.area!==undefined?'مساحتها '+metresAr(u.plot.area)+' م²':metresAr(u.plot.w)+' × '+metresAr(u.plot.d)+' م',note:from(u.plot.source),assumed:false});
  if(a.on_plot) rows.push({key:'on_plot',label:'حول المبنى',value:onPlotLine(model),note:null,assumed:true});
  if(!landKnown(u.plot)) rows.push({key:'plot_not_given',label:'الأرض',value:NO_PLOT_LINE,note:'اكتب عرض الأرض وعمقها في وصفك لنفحصها',assumed:false});
  // The building against the land's default setbacks; a building that does not fit them is flagged.
  if(u.setbacks) rows.push({key:'setbacks',label:'الارتدادات',value:u.setbacks.value,note:u.setbacks.note,assumed:false,warn:u.setbacks.warn});
  rows.push({key:'units',label:'الشقق',value:'شقتان في كل دور، '+flatsAr(a.units_total)+' في المجموع',
    note:u.units.source==='assumed'?'ترسم المسودة المجانية شقتين في كل دور':null,assumed:u.units.source==='assumed'});
  rows.push({key:'bedrooms',label:'غرف النوم',value:'3 في كل شقة',note:u.bedrooms.source!=='assumed'?null:u.bedrooms.unclear?'كتبتَ «'+u.bedrooms.unclear+'»، ولم يتضح كم منها غرف نوم':'لم تحدد عددها',assumed:u.bedrooms.source==='assumed'});
  rows.push({key:'entrance',label:'المدخل',value:'من '+sideAr[a.street_edge],
    note:u.entrance.source==='assumed'?'لم تحدد الجهة؛ يمكنك تغييرها بعد الرسم':null,assumed:u.entrance.source==='assumed'});
  // A position the visitor asked for that the plan already has (round 4, A).
  for(const place of u.places||[]) rows.push({key:place.key,label:place.label,value:place.value,note:null,assumed:false});
  const court=u.courtyard;
  rows.push({key:'courtyard',label:'الفناء',
    value:court.value?'فناء مفتوح للسماء '+metresAr(court.value.w)+' × '+metresAr(court.value.d)+' م':'لا يوجد',
    note:court.source==='assumed_size'?'لم تحدد مقاسه':null,assumed:court.source==='assumed_size'});
  // A yard on the land (round 4, B): its approximate depth, never drawn.
  for(const yard of u.yards||[]) rows.push({key:'yard_'+yard.kind,label:yard.label,value:yard.value,note:yard.note,assumed:false,warn:yard.warn});
  // Said as done, with what ACS itself assumes of such a building (acs_apartment_quality LIFT_NOTE): no rule of a regulation.
  if(a.no_lift) rows.push({key:'lift',label:'المصعد',value:'بدون مصعد، كما طلبت',
    note:levels>=LIFT_ASSUMED_FROM?'يفترض ACS في تخطيطه مصعدًا للمبنى من أربعة أدوار فأكثر، وهذا افتراض منه لا اشتراط':null,assumed:false});
  // What the free draft always draws, so that a request the reading misses is no surprise.
  rows.push({key:'fixed',label:'ثابت في المسودة المجانية',value:a.no_lift?FIXED_DRAFT.replace('درج ومصعد مشتركان','درج مشترك'):FIXED_DRAFT,note:null,assumed:false});
  if(a.narrow_stair) rows.push({key:'narrow_stair',label:'عرض الدرج',value:narrowStairLine(a.narrow_stair),note:null,assumed:false});
  if(levels>=SECOND_STAIR_FROM) rows.push({key:'escape',label:'درج الهروب',value:SECOND_STAIR_LINE,note:null,assumed:false,warn:true});
  // Requests the free draft cannot honour yet: the visitor sees them before drawing. Room
  // sizes asked and drawn come as a table (sizes); a draft saved before it keeps its sentence.
  const items=u.not_drawn||[];
  const sizes=items.find(item=>item.key==='room_sizes'&&Array.isArray(item.sizes))?.sizes||[];
  const notDrawn=items.map(item=>item.key==='room_sizes'&&Array.isArray(item.sizes)?SIZES_LINE:item.text);
  return {title:'فهمنا:',rows,notDrawn,sizes,assumed:rows.filter(row=>row.assumed).length,warned:rows.filter(row=>row.warn).length};
}

// Elements the free draft refuses or lists as not drawn when the brief asks for them.
const RULED_HERE=['basement','annex','pool','maid_room','driver_room','majlis_women','light_well'];
// A room that the plan always draws can itself be what the visitor rules out.
// Keep the scope narrow: «بدون مطبخ خارجي» still allows the ordinary kitchen.
const fixedSpaces=[
  ['majlis','مجلس الضيوف',String.raw`مجلس(?!\s+(?:لل|ال)?(?:نساء|حريم|سيدات|خارجي|اضافي|ثان))|majlis`],
  ['kitchen','المطبخ',String.raw`مطبخ(?!\s+(?:ال)?(?:خارجي|صيفي|اضافي|ثان|تحضيري))|kitchen`],
  ['living','الصالة العائلية',String.raw`صاله(?!\s+(?:ال)?(?:طعام|سفره|رياضيه|اضافيه))|معيشه|living\s+room`],
  ['dining','صالة الطعام',String.raw`مقلط|(?:صاله\s+|غرفه\s+)?(?:ال)?(?:طعام|سفره)|dining\s+room`],
  ['laundry','غرفة الغسيل',String.raw`(?:غرفه\s+)?(?:ال)?غسيل|laundry`],
  ['store','المخزن',String.raw`مخزن|مستودع(?!\s+خارجي)|غرفه\s+(?:ال)?تخزين|storeroom`],
  ['bathroom','دورات المياه',String.raw`حمام(?:ات)?(?!\s+(?:ال)?سباحه)|دور(?:ه|ات)\s+(?:ال)?مياه|bathrooms?`],
  ['stair','الدرج المشترك',String.raw`(?:درج|سلم)(?!\s+(?:ال)?(?:خارجي|داخلي|طوارئ|هروب|ثان|اضافي))|stairs?`]
].map(([key,label,word])=>({key,label,re:new RegExp('(?<![\\p{L}\\p{N}])[وف]?(?:ال)?(?:'+word+')(?![\\p{L}\\p{N}])','gu')}));
const refusedAfter=new RegExp('^\\s*(?:[:=]\\s*)?'+NOT_NEEDED+'(?![ء-ي])','u');
function fixedExclusions(t){
  return fixedSpaces.filter(({re})=>[...t.matchAll(re)].some(m=>{
    const after=t.slice(m.index+m[0].length);
    return negatedBefore(t.slice(Math.max(0,m.index-64),m.index))||refusedAfter.test(after);
  }));
}
function buildRequestedApartment(t,form,options) {
  // `noLift` is given by a change of a building already drawn, whose choice is newer than its brief.
  options={...options,noLift:options.noLift??liftRuledOut(t,options.said)};
  const brief=options.understanding, size=dimensions(t), stated=occupiedFloorCount(t), listedFloors=listedFloorCount(t);
  // Text and form both stated must agree. A disagreement is never settled silently:
  // it is offered to the visitor, whose choice comes back in form.prefer.
  // (A revision passes the current model instead of a form.)
  const conflicts=[], chosen={};
  const choose=(key,fromText,fromForm,label,unit)=>{
    if(brief&&fromText!==undefined&&fromForm!==undefined&&Math.abs(fromText-fromForm)>1e-9) {
      const pick=form.prefer?.[key];
      if(pick==='form'||pick==='text') { chosen[key]=pick; return pick==='form'?fromForm:fromText; }
      conflicts.push({key,label,unit,text:fromText,form:fromForm});
    }
    return fromText??fromForm;
  };
  let width=choose('width',size.width,form.width,'عرض المبنى',' م'), depth=choose('depth',size.depth,form.depth,'عمق المبنى',' م');
  let levels, ground, height=form.height??3.4;
  if(stated) ({value:levels,ground}=stated);
  else if(listedFloors!==undefined) {levels=listedFloors;ground='listed';}
  else if(/(?:دور\s+|طابق\s+)?ارضي[^.\n]{0,70}(?:اول)[^.\n]{0,40}(?:ثان)/.test(t)) {levels=3;ground='listed';}
  levels=choose('levels',levels,form.levels,'عدد الأدوار','');
  if(levels!==undefined&&(ground===undefined||chosen.levels==='form')) ground='form';
  let plot=size.plot;
  if(brief&&form.plotWidth!==undefined&&form.plotDepth!==undefined) {
    if(plot&&plot.area===undefined&&(plot.w!==form.plotWidth||plot.d!==form.plotDepth)&&form.prefer?.plot!=='text') {
      if(form.prefer?.plot==='form') plot={w:form.plotWidth,d:form.plotDepth,source:'form'};
      else conflicts.push({key:'plot',label:'أبعاد الأرض',unit:' م',text:plot.w+' × '+plot.d,form:form.plotWidth+' × '+form.plotDepth});
    } else if(!plot||form.prefer?.plot!=='text') plot={w:form.plotWidth,d:form.plotDepth,source:plot?'text':'form'};
    else plot={...plot,source:'text'};
  } else if(plot) plot={...plot,source:'text'};
  // The setbacks the brief states: measured with the land; without the land they are not applied.
  const setbacksStated=brief&&plot?.w>0&&plot?.d>0?statedSetbacks(t):[];
  const unitAmount='(?:'+count+'\\s*(?:شقق|شقه|وحدات\\s+سكنيه)|شقتان|شقتين|شقه(?:\\s+واحده)?|وحد(?:تان|تين|ه)\\s+سكني(?:تان|تين|ه))';
  const ordinal='(?:ال)?(?:ارضي|اول|ثان(?:ي)?|ثالث|رابع|خامس|اخير|علوي)';
  const floor='(?:(?:كل\\s+)?(?:ال)?(?:دور|طابق)(?:\\s+'+ordinal+')?|'+ordinal+')';
  const numberOfUnits=phrase=>{
    if(/^(?:شقتان|شقتين|وحدتان|وحدتين)/.test(phrase))return 2;
    return asCount(phrase.match(new RegExp('^'+count))?.[1]??1);
  };
  const distributions=[
    new RegExp('('+unitAmount+')\\s*(?:في|ب|ل)\\s*'+floor,'g'),
    new RegExp(floor+'(?:\\s+(?:فيه|له|يضم|يحوي|يحتوي(?:\\s+على)?|فيها))?\\s*[:،,]?\\s*('+unitAmount+')','g')
  ];
  const totals=new RegExp('(?:ب?اجمالي|مجموع(?:ها)?|المبنى يضم|العماره تضم|(?<![ء-ي])(?<!(?:دور|طابق)(?:\\s+[ء-ي]+)?\\s+)(?:فيها|تضم))\\s*[:=]?\\s*('+unitAmount+')','g');
  // Re-verify 2026-12-09 (N6): «في كل دور شقة واحدة» was told «when the count differs between
  // floors», which it does not; the count asked is named, with the way to a design that has it.
  const choice=confirmedFlats(options.said);
  if(choice?.invalid)unsupported('راجع عدد الشقق ونطاقه في الوصف. يلزم اختيار واحد للمبنى كله أو لكل دور.');
  const perFloor=distributions.flatMap(re=>[...t.matchAll(re)].map(m=>numberOfUnits(m[1])));
  if(choice?.scope==='per_level')perFloor.push(choice.n);
  // «يحتوي كل طابق على شقتين سكنيتين منفصلتين»، «كل دور عبارة عن شقة واحدة».
  const each=flatsEachFloor(options.said??t);
  if(each&&!perFloor.includes(each.n))perFloor.push(each.n);
  if(perFloor.some(n=>n!==2)) {
    const counts=[...new Set(perFloor)];
    const asked=counts.length>1?'أعداداً مختلفة من الشقق بين الأدوار':(counts[0]===1?'شقة واحدة':counts[0]+(counts[0]<=10?' شقق':' شقة'))+' في الدور';
    unsupported('ذكرت '+asked+'، ويرسم المولّد على جهازك شقتين في كل دور بما فيه الأرضي. '+DESIGNER_WAY,true);
  }
  // «فيها ٢ شقق» is ambiguous until answered. Do not count it again as
  // a building total after the owner explicitly chose «كل دور».
  const totalsStated=choice?(choice.scope==='total'?[choice.n]:[]):[...t.matchAll(totals)].map(m=>numberOfUnits(m[1]));
  const unitsStated=totalsStated.length>0||perFloor.length>0;
  const total=levels===undefined?undefined:totalsStated.find(n=>n!==2*levels);
  if(total!==undefined)
    unsupported('ذكرت '+flatsWords(total,true)+' في المجموع، وتضع هذه المسودة المجانية شقتين في كل دور ('+flatsWords(2*levels)+' في '+floorsWords(levels,true)+'). حدّد عدد الأدوار أو العدد الإجمالي الصحيح، أو اطلب توزيعاً آخر.',true);
  // Any stated bedroom count («أربع غرف نوم», «كل شقة فيها ٤ غرف نوم») is compared with the plan's three.
  const bedroomCounts=[...t.matchAll(new RegExp('(?<![ء-ي\\d])و?'+count+'\\s*غرف(?:ه)?\\s*(?:ال)?نوم','g'))].map(m=>asCount(m[1]));
  // «غرفة نوم رئيسية … وأضف غرفتي نوم» states three bedrooms, as the plan draws them: «فهمنا» said
  // «لم تحدد عددها» (final audit 2026-12-11, M-1).
  if(!bedroomCounts.length&&/غرف[هة]\s+(?:ال)?نوم\s+(?:ال)?(?:رئيسي[هة]|ماستر)|(?<![ء-ي])(?:ال)?ماستر(?![ء-ي])/.test(t)
    &&/(?<![ء-ي])[وف]?(?:غرفتي|غرفتين|غرفتان)\s+(?:ال)?نوم/.test(t)) bedroomCounts.push(3);
  const bedroomsStated=bedroomCounts.length>0;
  const later=splitChange(options.said)[1], notDrawn=[];
  // In a brief the visitor sees these in «فهمنا» before drawing; a revision has no card, so it still refuses.
  const cannotDraw=(key,text,refusal)=>{ if(brief) { if(!notDrawn.some(item=>item.key===key)) notDrawn.push({key,text}); } else unsupported(refusal); };
  for(const {key,label} of fixedExclusions(t)){
    if(options.west&&key==='majlis'&&t.split(/[.؛\\n]/).some(q=>rearMajlisExclusion(t,q)))continue;
    const reason='طلبت استبعاد '+label+'. لا تدعم المسودة المجانية حذف هذا الجزء.';
    cannotDraw('no_'+key,reason,reason);
  }
  // A curved or angled shape the brief states, in the visitor's own words (brief-program
  // statedShapes, as acs_brief_check reads it): every wall here is straight, and it says so.
  for(const [i,shape] of (options.shapes||[]).entries())
    cannotDraw('shape_'+i,'«'+shape.label+'»: يرسم ACS حاليًا الجدران مستقيمة ومتعامدة فقط',shapeRefusal([shape]));
  // «التعديل المطلوب: كبّر المجلس» after a description: what this draft does not do of it is said on the card, never dropped.
  const beyond=later&&asksBeyond(later,true);
  if(beyond) cannotDraw('change','التعديل المطلوب '+beyond+': لا تنفّذه المسودة المجانية',beyond);
  // An element ACS does not draw yet («قبة»، «سقف جملون»، statedFeatures), in his words too.
  for(const [i,feature] of (options.features||[]).entries())
    if(!options.west||feature.expected!=='sun_breaker')
      cannotDraw('feature_'+i,'«'+feature.label+'»: '+feature.shown,featureRefusal([feature]));
  // Heights, the form against the words, and what the brief leaves unclear: read before the western layout is drawn,
  // and for the others after everything they cannot draw is named.
  let flatRoomsSaid=null;
  const settle=()=>{
    const storey=t.match(new RegExp('ارتفاع\\s+(?:(?:كل|بين)\\s+)?(?:ال)?(?:دور|طابق)(?:\\s+الواحد)?\\s*[:=]?\\s*'+decimal));
    if(storey) height=+storey[1];
    // Respect the declared first-floor datum and flag inconsistent level series.
    const datum=(name)=>t.match(new RegExp('(?:منسوب\\s+|و)?'+name+'\\s*[:=]?\\s*([+-]?\\d+(?:\\.\\d+)?)\\s*م'));
    const first=datum('الاول'), second=datum('الثاني'), roof=datum('(?:بلاطه\\s+)?السطح'), groundDatum=datum('الارضي');
    if(first && !storey) height=+first[1];
    if((groundDatum&&+groundDatum[1]!==0)||(first&&Math.abs(+first[1]-height)>0.01)||(second&&Math.abs(+second[1]-2*height)>0.01)||(roof&&levels!==undefined&&Math.abs(+roof[1]-levels*height)>0.01))
      unsupported('المناسيب المحددة غير منتظمة. يدعم مخطط الشقق المحلي ارتفاعاً موحّداً يبدأ من منسوب أرضي 0.00 م.');
    if(conflicts.length) {
      const error=new Error('الوصف والحقول مختلفان في: '+conflicts.map(c=>c.label+' (في الوصف '+c.text+c.unit+'، وفي الحقل '+c.form+c.unit+')').join('، ')+'. أيهما المقصود؟');
      error.code='LOCAL_APARTMENT_UNSUPPORTED';error.question=true;error.conflicts=conflicts;error.missing=[];
      throw error;
    }
    // FB-04 round 4 (F7): what the brief leaves unclear, and a storey count above the storeys its
    // words keep («بدون دور رابع» with 5 in the form), are asked before anything is drawn, in the
    // words the quick generator and the review use (brief-program.mjs).
    // «كل شقة مكونة من أربع غرف» is said beside the bedrooms this draft assumes, in his words, and stops nothing.
    if(options.said!==undefined) {
      // «بدون مصعد - 3 أدوار», «المسبح: غير مطلوب / المصعد: يوجد»: the mark ends the clause, and no doubt is left.
      const ofLift=item=>thingOf(item)==='مصعد', said=normalize(options.said), answered=answers(normalize(splitChange(options.said)[0]),options.said);
      const plain=item=>{ const word=normalize(item.bare||item.word||'').replace(/^ال/,''); return !item.others?.length&&word&&/\s[/|•·–—-](?:\s|$)/.test(item.quote)&&(ofLift(item)?liftRead(said,options.said):readerSays(said,words=>words.includes(word),options.said)).sure; };
      // «مع مصعد» written as he was told to: settled.
      const {doubt,told}=liftRead(normalize(splitChange(options.said)[0]),options.said);
      const items=unclearItems(options.said).filter(item=>!(ofLift(item)&&(told||later&&liftAsked(later))||[item,...item.others||[]].every(one=>answered.has(thingOf(one)))||plain(item))),unclear=items.filter(item=>item.how!=='rooms'&&
        !(options.west&&item.id==='brief-unclear-majlis'&&rearMajlisExclusion(t,item.quote)));
      // Shown under «لم نفهم هذا», or refused and wished: asked in his own words, with the two answers.
      if(doubt&&!(later&&liftAsked(later))&&!unclear.some(item=>ofLift(item)||item.others?.some(ofLift))) unclear.push({quote:hisOwn(options.said,doubt),word:'المصعد',bare:'مصعد',feminine:false,others:[],how:'both'});
      flatRoomsSaid=items.find(item=>item.how==='rooms')?.quote??null;
      if(unclear.length) ask(unclear.map(unclearQuestion).join(' '),[]);
      const cap=briefLevelCap(options.said);
      if(cap&&levels!==undefined&&levels>cap.n) ask(levelCapQuestion(cap,levels,'الرسم'),['levels']);
    }
  };
  if(options.west) {
    settle();
    if(options.noLift)ask('يعتمد هذا التوزيع على مصعد ودرج في غرب المبنى، ووصفك يستبعد المصعد. اطلب توزيعًا آخر، أو اكتب «مع مصعد» في الوصف.',[]);
    if(/(?:فناء|حوش)\s+(?:داخلي|مركزي|وسطي)/.test(t))ask('الحديقة خلفية. وجود فناء داخلي في هذا التوزيع يحتاج مراجعة جديدة.',[]);
    return westDraft(t,{size,plot,width,depth,levels,height,ground,chosen,setbacksStated,options,notDrawn});
  }
  // A position for the stair, lift or core, or for a room the plan fixes: shown as applied
  // when the plan already has it there, listed as not applied otherwise (round 4, A).
  const placesApplied=[], street=options.entrance??'N';
  for(const place of corePlaces(t)) {
    // With no lift the words are of the stair alone.
    const noLift=options.noLift, core=noLift?'الدرج':'الدرج والمصعد', label=noLift&&place.key==='core'?'نواة الدرج':coreLabel[place.key];
    if(noLift&&place.key==='lift') continue;
    if(place.kind==='central') placesApplied.push({key:'place_'+place.key,label:'موقع '+label,value:'في الوسط بين الشقتين، كما طلبت'});
    else cannotDraw('place_'+place.key,'موقع '+label+': طلبت '+place.asked+'، وتضع المسودة المجانية '+core+' في وسط المبنى دائماً. '+
      (place.key==='core'?'لنقلها':'لنقله')+' صمّم مع المصمم بالذكاء الاصطناعي',
      'تضع المسودة المجانية '+core+' في وسط المبنى دائماً؛ نقل '+label+' إلى '+place.asked+' يحتاج إلى المصمم بالذكاء الاصطناعي.');
  }
  for(const room of roomPlacesIn(t,street)) {
    if(room.applied) placesApplied.push({key:'place_'+room.key,label:'موقع '+room.label,value:room.drawn+'، كما طلبت'});
    else cannotDraw('place_'+room.key,'موقع '+room.label+': طلبت '+room.asked+'، وتثبّت المسودة المجانية مواقع الغرف في كل شقة وتعكسها بين الشقتين. '+
      (room.key==='bedrooms'?'لتحديد موقعها':'لتحديد موقعه')+' صمّم مع المصمم بالذكاء الاصطناعي',
      'تثبّت المسودة المجانية مواقع الغرف في كل شقة؛ وضع '+room.label+' حيث طلبت ('+room.asked+') يحتاج إلى المصمم بالذكاء الاصطناعي.');
  }
  // A room size: named before drawing beside the size drawn (below, once the plan is laid out), refused in a revision.
  const sizesAsked=statedRoomSizes(t);
  const sizeRefusal='تثبّت المسودة المجانية مقاسات الغرف في كل شقة؛ تحديد مقاس '+sizesAsked.map(s=>s.label+' ('+s.asked+')').join(' و')+
    ' يحتاج إلى المصمم بالذكاء الاصطناعي.';
  if(sizesAsked.length&&!brief) unsupported(sizeRefusal);
  const otherBedrooms=bedroomCounts.find(n=>n!==3);
  if(otherBedrooms!==undefined)
    cannotDraw('bedrooms','غرف النوم: طلبت '+otherBedrooms+'، وترسم المسودة المجانية 3 غرف نوم في كل شقة','يدعم هذا التوزيع ثلاث غرف نوم في كل شقة. يلزم توزيع آخر لعدد غرف النوم المطلوب.');
  // Live QA 2026-12-10: «كل شقة فيها … و3 غرف نوم وحمامان» drew three (the guests' WC, the
  // shared bath and the master's own) and «فهمنا» said nothing. The flat's count the brief
  // review reads (flatRooms) is named before drawing when it is not the plan's three.
  const otherBaths=flatRooms(t).filter(row=>row.role==='bathroom').map(row=>row.expected).find(n=>n!==3);
  if(otherBaths!==undefined)
    cannotDraw('bathrooms','دورات المياه: طلبت '+otherBaths+' في كل شقة، وترسم المسودة المجانية 3: دورة مياه الضيوف وحمام مشترك وحمام الجناح',
      'يرسم هذا التوزيع ثلاث دورات مياه في كل شقة: دورة مياه الضيوف وحمام مشترك وحمام الجناح. يلزم توزيع آخر لعدد دورات المياه المطلوب.');
  // A restriction explicitly excluded in the brief should not prevent a supported plan.
  // The shared reader's ruled-out words go first (FB-04): «مابي قبو», «المسبح ماله داعي»,
  // «ما نبي مجلس نساء» say what «بدون» says, so they neither refuse the draft nor list an
  // element as not drawn.
  const ruledWords=RULED_HERE.map(key=>ruledOutWords(t,key)).filter(Boolean);
  const positive=ruledWords.reduce((s,w)=>s.split(w).join(' '),t.replace(new RegExp(FORM_LINE+'(?:ال)?(?:قبو|بدروم|بيسمي?نت|دوبلكس|دوبليكس|منور|مناور|ملحق|محلات|مواقف|مسبح|غرفه\\s+(?:خادمه|سائق|الخادمه|السائق))'+FORM_NO,'g'),' ')).replace(/(?:لا\s+(?:يوجد|توجد|اريد|ابي|يتضمن|يشمل)(?:\s+(?:بها|فيها|به|فيه))?\s+|(?<![ء-ي])و?لا\s+|بلا\s*|(?:ب|من\s+)?دون\s+)(?:اي\s*)?(?:ال)?(?:قبو|بدروم|بيسمي?نت|افنيه|فناء|حوش|دوبلكس|دوبليكس|منور|مناور|ملحق|محلات|مواقف|مجلس|مسبح|غرفه\s+(?:خادمه|سائق))/g,'');
  if(/قبو|بدروم|بيسمي?نت/.test(positive)) unsupported('يتضمن وصفك قبواً. يدعم مخطط الشقق المحلي الأدوار فوق الأرض فقط.');
  // Requests the local plan cannot draw are never dropped silently: listed before drawing, or refused.
  if(/(?<![ء-ي])(?:و|ب|ل)?(?:ال)?(?:منور|مناور)(?![ء-ي])/.test(positive))
    cannotDraw('lightwell','منور للتهوية: ترسم المسودة المجانية فناءً مركزياً مفتوحاً للسماء فقط (اكتب «فناء» بأبعاده إن كان هذا مقصودك)',
      'يتضمن وصفك منوراً. ترسم المسودة المجانية فناءً مركزياً مفتوحاً للسماء فقط (بين 3.6 و5 م × بين 4 و6 م)؛ اكتب «فناء» بأبعاده إن كان هذا مقصودك، أو احذف المنور.');
  if(/(?<![ء-ي])(?:و|ب|ل)?(?:ال)?ملحق(?![ء-ي])/.test(positive))
    cannotDraw('annex','ملحق علوي: تضيف المسودة المجانية سطحاً بلا غرف فقط',
      'يتضمن وصفك ملحقاً. تضيف المسودة المجانية سطحاً بلا غرف فقط؛ الملحق العلوي يحتاج إلى توزيع آخر.');
  if(/مجلس\s+(?:لل)?(?:حريم|نساء|السيدات|النساء)|مجلس(?:ين|ان)(?![ء-ي])/.test(positive))
    cannotDraw('ladies_majlis','مجلس حريم منفصل: ترسم المسودة المجانية مجلس ضيوف واحداً في كل شقة','ترسم المسودة المجانية مجلس ضيوف واحداً في كل شقة؛ مجلس الحريم المنفصل يحتاج إلى توزيع آخر.');
  // Roof rooms and structures: the local plan adds an unoccupied roof with nothing on it.
  const roofWords={غسيل:'غرفة غسيل',سائق:'غرفة سائق',سواق:'غرفة سائق',خادمه:'غرفة خادمة',حارس:'غرفة حارس',تخزين:'غرفة تخزين'};
  const onRoof='(?:على|فوق|في|ب)\\s*(?:ال)?سطح';
  const roofItems=[];
  let offRoof=positive.replace(new RegExp('غرف(?:ه|ة)?\\s+(?:لل)?([ء-ي]+)\\s+'+onRoof,'g'),(_,kind)=>{roofItems.push(roofWords[kind]||'غرفة '+kind);return ' ';});
  offRoof=offRoof.replace(new RegExp('خزان(?:ات)?\\s+(?:(?:ال)?(?:مياه|ماء)\\s+)?(?:علوي(?:ه)?|'+onRoof+')','g'),()=>{roofItems.push('خزان علوي');return ' ';});
  if(new RegExp('مظل(?:ه|ات)\\s+'+onRoof+'|'+onRoof+'[^،.\\n]{0,40}?مظل(?:ه|ات)').test(positive)) {
    roofItems.push('مظلة');offRoof=offRoof.replace(/مظل(?:ه|ات)/g,' ');
  }
  if(roofItems.length)
    cannotDraw('roof_structures','على السطح: '+[...new Set(roofItems)].join('، ')+' — تضيف المسودة المجانية سطحاً غير مشغول بلا غرف أو منشآت',
      'تضيف المسودة المجانية سطحاً غير مشغول بلا غرف أو منشآت؛ '+[...new Set(roofItems)].join('، ')+' تحتاج إلى توزيع آخر.');
  if(/غرف(?:ه|ة)?\s+(?:لل)?(?:خادمه|خدامه|عامله|سائق|سواق)/.test(offRoof))
    cannotDraw('staff_room','غرفة خادمة أو سائق: لا ترسمها المسودة المجانية','ترسم المسودة المجانية غرف الشقة المعتادة فقط؛ غرفة الخادمة أو السائق تحتاج إلى توزيع آخر.');
  if([...positive.matchAll(/(?<![ء-ي])(?:و|ب)?(?:ال)?مسبح(?![ء-ي])/g)].some(m=>!poolProvisionAt(positive,m.index)))
    cannotDraw('pool','مسبح: لا ترسمه المسودة المجانية','لا ترسم المسودة المجانية مسبحاً.');
  // A building saved while every draft had a lift keeps it until he asks: its own «بدون مصعد» stays said, with the words that take it away.
  if(options.liftStays) cannotDraw('no_elevator','بدون مصعد: في هذه المسودة حيّز لمصعد واحد بجانب الدرج. لحذفه اكتب «احذف المصعد»','في هذه المسودة حيّز لمصعد واحد بجانب الدرج.');
  if(/(?<![ء-ي])(?:ال)?مصعد(?:ين|ان)(?![ء-ي])|(?:2|اثنين|اثنان)\s+مصاعد/.test(positive))
    cannotDraw('two_elevators','مصعدان: ترسم المسودة المجانية حيّزاً لمصعد واحد','ترسم المسودة المجانية حيّزاً لمصعد واحد.');
  if(/(?<![ء-ي])(?:ال)?سطح\s+(?:مستخدم|مستغل|للاستخدام|للجلسات|بجلس(?:ه|ات)|فيه\s+جلس(?:ه|ات))|رووف|روف\s*توب|roof\s*top/.test(positive))
    cannotDraw('usable_roof','سطح مستخدم: تضيف المسودة المجانية سطحاً غير مشغول بلا جلسات أو غرف','تضيف المسودة المجانية سطحاً غير مشغول بلا جلسات أو غرف.');
  if(/مدخل\s+(?:منفصل|مستقل|خاص|خارجي)\s+(?:لكل|ل)\s*(?:شقه|الشقق|شقه)|(?:لكل|كل)\s+شقه\s+(?:لها\s+)?مدخل\s+(?:منفصل|مستقل|خارجي)|مداخل\s+(?:منفصله|مستقله)\s+للشقق/.test(positive))
    cannotDraw('separate_entrances','مدخل منفصل لكل شقة: تجعل المسودة المجانية باب كل شقة على بهو ودرج مشتركين، لا على مدخل خارجي مستقل',
      'تجعل المسودة المجانية باب كل شقة على بهو ودرج مشتركين؛ المدخل الخارجي المستقل لكل شقة يحتاج إلى توزيع آخر.');
  // «ومدخل السيارات من الشرق» was neither drawn nor said (checker, 26 December).
  if(options.other)
    cannotDraw('other_entrance','«'+options.other+'»: ترسم المسودة المجانية مدخلًا واحدًا للمبنى','ترسم المسودة المجانية مدخلًا واحدًا للمبنى؛ «'+options.other+'» يحتاج إلى توزيع آخر.');
  // The editable sample has its own plot. Never regenerate it unchanged and
  // claim that an entrance edit also added or removed a wall or gate.
  const access=localAccessRequest(options.said??t);
  if(!brief&&access.mentioned)
    unsupported('تعديل المدخل والفناء لا يغيّر السور أو البوابات. افصل طلب تعديل الحدود عن تعديل المبنى.');
  if(brief&&access.label)notDrawn.push({key:'site_access',text:access.label+' خارج نطاق مسودة المبنى على جهازك.'});
  // Catch-all: a recognised requirement word that maps to no field of the local plan is reported, not dropped.
  const unmapped=[[/(?<![ء-ي])(?:و|ب|ل)?(?:ال)?(?:مواقف|باركنج|كراج|جراج)(?![ء-ي])/,'مواقف السيارات'],[setbacksStated.length?/(?!)/:/ارتداد/,'الارتدادات'],
    [/(?<![ء-ي])(?:و|ب|ل)?(?:ال)?حديق[هة](?![ء-ي])/,'الحديقة',plantingRuledOut(t)?'':undefined],[/(?<![ء-ي])(?:و|ب|ل)?(?:ال)?مصلى(?![ء-ي])/,'المصلى'],
    [/(?<![ء-ي])(?:و|ب|ل)?(?:ال)?(?:حارس|غرفه\s+(?:ال)?حارس)(?![ء-ي])/,'غرفة الحارس'],
    [/تشطيب|رخام|بورسلان|جرانيت|حجر\s+(?:محلي\s+)?(?:فاتح|طبيعي|رياض|محلي)|كسو[هة]\s+حجري[هة]|برونزي/,'التشطيبات والمواد'],[/تكييف|مكيفات|سبليت/,'التكييف'],
    [/(?:الواح|طاقه)\s+شمسيه/,'الطاقة الشمسية'],[/(?<![ء-ي])(?:و|ب|ل)?(?:ال)?خزان(?:ات)?(?![ء-ي])/,'الخزانات'],
    // The entrance canopy is drawn on the ground floor: only another canopy is not applied (AE-6).
    [/كاميرات|كاميرا/,'الكاميرات'],[/(?<![ء-ي])(?:و|ب|ل)?(?:ال)?مظل(?:ه|ات)(?![ء-ي])/,'المظلات',
      offRoof.replace(/مدخل[^،.\n]{0,60}?مظل(?:ه|ة)|مظل(?:ه|ة)\s+(?:(?:فوق|على|علي|عند|امام|أمام|ل)\s*)?(?:ال)?مدخل/g,' ')],
    // Final audit 2026-12-11 (M-1): review items the free draft never draws, named, not dropped.
    [/اتجاه\s+(?:فتح\s+)?(?:ال)?(?:ابواب|باب)/,'اتجاه فتح الأبواب'],
    [/اتجاه\s+(?:ال)?(?:صعود|طلوع)|(?:صعود|طلوع)\s+(?:ال)?درج/,'اتجاه صعود الدرج'],
    // The free draft centres the flat door and the living-room door on the foyer's two walls (AE-4).
    [/(?:تحجب|يحجب|تمنع|يمنع|تستر|يستر)\s+(?:ال)?(?:رؤي[هة]|كشف|نظر)[^.\n]{0,30}صال|زاوي[هة][^.\n]{0,30}(?:تحجب|يحجب)/,'باب الشقة الذي يحجب رؤية الصالة (يقابل باب الشقة باب الصالة في المسودة المجانية)'],
    [/(?<![ء-ي])(?:ال)?مسارات?\s+(?:فعلي|حرك|ال?حرك)|تتب[عّ]+\s[^.\n]{0,30}مسار/,'المسارات على المخطط'],
    [/(?:صافي|اجمالي)\s+(?:ال)?(?:مساح[هة]|مسطح)[^.\n]{0,12}(?:شق[هة]|دور)|(?:ال)?مسطح\s+(?:ال)?مبني/,'جدول صافي مساحة كل شقة والمسطح المبني لكل دور'],
    [/مجاري\s+(?:ال)?خدمات|(?<![ء-ي])(?:ال)?(?:شفتات|داكت)(?![ء-ي])/,'مجاري الخدمات'],
    [/شاشات\s+(?:ال)?تظليل|(?<![ء-ي])(?:ال)?مشربي(?:ه|ات)(?![ء-ي])/,'شاشات التظليل'],
    [/غرف(?:ه|ة)?\s+مكتب|(?<![ء-ي])(?:و|ب|ل)?(?:ال)?مكتب(?![ء-ي])/,'غرفة المكتب']]
    .filter(([pattern,,text])=>pattern.test(text??offRoof)).map(([,label])=>label);
  if(unmapped.length)
    cannotDraw('unmapped','لم يُطبَّق: '+unmapped.join('، ')+' (ذُكر في وصفك، ولا تمثله المسودة المجانية بعد)',
      'تعديل المدخل والفناء لا يشمل: '+unmapped.join('، ')+'. افصل هذا الطلب في وصف جديد حتى لا نفقد جزءاً منه.');
  // «عمارة ٣ ادوار، صيدلية ومختبر تحت»: said before drawing, in his words.
  const beside=brief?besidesHomes(options.said??t):{uses:[],strange:[]}, uses=[...beside.uses,...beside.strange];
  if(uses.length) cannotDraw('other_uses','«'+uses.join('»، «')+'»: ترسم المسودة المجانية شققًا فقط في كل دور');
  if(/(?:^|[\s،.,])و?(?:الدور\s+)?(?:ال)?ارضي\s*(?:[:=]|كله|كامل|يكون|عباره\s+عن|فيه|فيها)?\s*(?:محلات|محل\s+تجاري|تجاري|معارض|مواقف|مظلات\s+سيارات)|(?:محلات|مواقف)[^.\n]{0,12}(?:في|ب)\s*(?:الدور\s+)?(?:ال)?ارضي|عماره\s+(?:سكنيه\s+)?تجاريه|تجاريه\s+سكنيه/.test(positive))
    unsupported('يتضمن وصفك أرضياً تجارياً أو مواقف. تضع المسودة المجانية شقتين في كل دور بما فيه الأرضي؛ الاستخدام المختلط يحتاج إلى توزيع آخر.');
  // «كل شقة غرفتين نوم» states two bedrooms per apartment («أضف غرفتي نوم» beside a master room does not).
  if(/(?:(?:في\s+|ل)?كل\s+شقه|لكل\s+شقه)\s*(?:فيها\s+|بها\s+|تتكون\s+من\s+)?(?:غرفتين|غرفتان|غرفتي)\s+نوم(?!\s+(?:اضافيه|اضافيتين|اخري|اخريين))|(?:غرفتين|غرفتان|غرفتي)\s+نوم\s+(?:في|ب|ل)\s*(?:كل\s+)?شقه/.test(positive))
    cannotDraw('bedrooms','غرف النوم: طلبت 2، وترسم المسودة المجانية 3 غرف نوم في كل شقة','يدعم هذا التوزيع ثلاث غرف نوم في كل شقة. يلزم توزيع آخر لعدد غرف النوم المطلوب.');
  if(/د[وي]بلي?كس|duplex|شقه\s+(?:من|على)\s+(?:طابقين|دورين)/.test(positive))
    unsupported('تتوزع كل شقة محلية على دور واحد. شقق الدوبلكس تحتاج إلى درج وتوزيع خاصين بكل وحدة.');
  settle();
  // Refuse what cannot be drawn before asking for what is missing.
  supportedEnvelope(width,depth,levels,height);
  const missing=[...(width===undefined?['width']:[]),...(depth===undefined?['depth']:[]),...(levels===undefined?['levels']:[])];
  if(missing.length) {
    // Only the land was given: what it leaves after the default setbacks, then a size to
    // approve or the plain answer that this layout cannot draw it (L3-3).
    const allowance=plot?.w>0&&plot?.d>0?plotAllowance(plot,options.entrance,levels,setbacksStated):null;
    if(allowance&&width===undefined&&depth===undefined) askFromPlot(plot,allowance,levels,height,options);
    const sizeAsked=width===undefined&&depth===undefined?'كم عرض المبنى وعمقه بالمتر':width===undefined?'كم عرض المبنى بالمتر':depth===undefined?'كم عمق المبنى بالمتر':'';
    const floorsAsked=levels===undefined?(sizeAsked?'، وكم عدد أدواره شاملة الأرضي':'كم عدد الأدوار شاملة الأرضي'):'';
    // The example is never the land itself.
    const left=allowance&&(allowance.envelope??allowance.free);
    const example=!sizeAsked?'':allowance?' تبقى على الأرض بعد '+setbackWords(allowance,{coverage:allowance.capped})+' مساحة نحو '+sizeAr(left.w,left.d)+'.':
      plot?' اكتب مقاس المبنى بعد الارتدادات؛ يرسم المولّد على جهازك من 18 × 22 م إلى 32 × 36 م.':' مثل: عرض المبنى 20 م وعمقه 25 م.';
    const unitsHint=levels===undefined&&totalsStated.length?' ذكرت '+flatsWords(totalsStated[0],true)+'، والمسودة المجانية تضع شقتين في كل دور.':'';
    const write=options.fields===false?' اكتب ذلك في الوصف.':'';
    ask(((plot||size.plotMentioned)&&sizeAsked?'ذكرت الأرض فقط. '+sizeAsked+floorsAsked+'؟'+example+unitsHint:sizeAsked+floorsAsked+'؟'+example+unitsHint)+write,missing);
  }
  if(plot&&(width>plot.w+1e-9||depth>plot.d+1e-9))
    unsupported('المبنى ('+width+' × '+depth+' م) أكبر من الأرض ('+plot.w+' × '+plot.d+' م). صحّح أبعاد المبنى أو الأرض.');
  // A yard on the plot (round 4, B): the open land the setbacks leave on that side,
  // with its depth when the land is known; listed as not drawn when it is not.
  const yards=[];
  const land=options.yards?.length&&plot?.w>0&&plot?.d>0?plotAllowance(plot,options.entrance,levels,setbacksStated):null;
  for(const kind of options.yards||[]) {
    if(land) yards.push(yardReading(kind,plot,land,width,depth,options.yards));
    else cannotDraw('yard_'+kind,yardLabel[kind]+': ترسم المسودة المبنى وحده؛ يبقى الحوش في أرضك '+yardWhere[kind],
      yardLabel[kind]+': ترسم المسودة المبنى وحده، ويبقى الحوش في أرضك '+yardWhere[kind]+'.');
  }
  let model;
  try { model=design(width,depth,levels,height,'local_brief',options); }
  catch(error) {
    // Review 2026-12-09: a courtyard that does not fit the building asked for was refused on
    // the status line with «زِد عرض المبنى أو عمقه», no size, and nothing said about the rest
    // of the brief (a stair asked on the east). In a brief it is a question: the smallest
    // building that holds the courtyard inside the land, to approve in one tap, or the
    // building as asked without the courtyard; what the draft cannot apply is named too.
    if(!brief||!options.courtyard||!/للفناء/.test(error.message)) throw error;
    const court=options.courtyard;
    const room=plot?.w>0&&plot?.d>0?{w:plot.w,d:plot.d}:{w:Infinity,d:Infinity};
    const fit=smallestBuilding(levels,height,options,{w:width,d:depth},room);
    const write=options.fields===false;
    const head='الفناء المفتوح للسماء '+sizeAr(court.width,court.depth)+(court.sized?'':' (مقاس افتراضي لأنك لم تحدده)')+
      ' وممره المشترك لا يتسعان مع غرف الشقتين في مبنى '+sizeAr(width,depth)+'.';
    const way=fit?' أصغر مبنى يتسع له في المسودة المجانية '+sizeAr(fit.width,fit.depth)+(Number.isFinite(room.w)?'، وهو داخل أرضك':'')+': '+
        (write?'اكتب في الوصف «عرض المبنى '+metresAr(fit.width)+' م وعمقه '+metresAr(fit.depth)+' م»':'اعتمده')+
        '، أو احذف الفناء من الوصف لنرسم '+sizeAr(width,depth)+' بلا فناء.':
      ' ولا يتسع له مبنى '+(Number.isFinite(room.w)?'داخل أرضك':'تدعمه المسودة المجانية (حتى 32 × 36 م)')+
        '. احذف الفناء من الوصف لنرسم '+sizeAr(width,depth)+' بلا فناء، أو '+DESIGNER_WAY;
    const also=notDrawn.length?' ولن تطبّق المسودة المجانية أيضاً: '+notDrawn.map(item=>item.text).join('؛ ')+'.':'';
    ask(head+way+also,['width','depth'],fit?{proposal:{width:fit.width,depth:fit.depth}}:{designer:true});
  }
  if(yards.length) {
    model.meta.acs_apartment.yards=yards.map(({kind,edges,depth_m,area_m2,placement})=>({kind,edges,depth_m,area_m2,placement}));
    for(const yard of yards) model.meta.acs_apartment.assumptions.push(yard.label+': '+yard.value+'. '+yard.note);
  }
  const allowance=brief&&plot?.w>0&&plot?.d>0?plotAllowance(plot,options.entrance,levels,setbacksStated):null;
  if(allowance) {
    // «بدون سور» keeps the land open, and a wall on some sides only is not drawn as a whole one.
    placeOnPlot(model,plot,allowance.setbacks,{wall:!access.partial&&(access.wall||!access.excludedWall),
      planting:!plantingRuledOut(t),yards:yards.map(({kind})=>kind),stated:allowance.stated});
    const asked=notDrawn.find(item=>item.key==='site_access');
    if(asked&&model.site.boundary_wall) asked.text=access.label+': رسمنا على حدود الأرض سوراً بارتفاع '+metresAr(PLOT_WALL_M)+
      ' م وبوابة مشاة واحدة افتراضاً، ولم نطبّق ما ذكرته من ارتفاع أو بوابات';
  }
  const sizesDrawn=sizesAsked.map(size=>({...size,drawn:drawnRoomSizes(model,size)}));
  const sizeKept=size=>size.drawn.length===1&&size.drawn[0]===size.asked;
  for(const size of sizesDrawn.filter(sizeKept))
    placesApplied.push({key:'size_'+size.role,label:'مقاس '+size.label,value:size.asked+'، كما طلبت'});
  const sizesChanged=sizesDrawn.filter(size=>!sizeKept(size));
  if(sizesChanged.length) {
    cannotDraw('room_sizes','مقاسات الغرف: '+sizesChanged.map(size=>'طلبت '+size.label+' '+size.asked+' و'+
      (size.drawn.length?(size.he?'يُرسم ':'تُرسم ')+size.drawn.join(' و'):'لا ترسمها المسودة المجانية')).join('، و')+
      '. تثبّت المسودة المجانية مقاسات الغرف في كل شقة؛ لتغييرها صمّم مع المصمم بالذكاء الاصطناعي',sizeRefusal);
    // «فهمنا» shows these as a table, room by room, before «ارسم» (UI review 2026-12-10:
    // one run-on sentence hid what was asked and what will be drawn).
    const sizesItem=notDrawn.find(item=>item.key==='room_sizes');
    if(sizesItem) sizesItem.sizes=sizesChanged.map(size=>({label:size.label,asked:size.asked,
      drawn:size.drawn.length?size.drawn:['لا ترسمها المسودة المجانية']}));
  }
  if(notDrawn.length) model.meta.acs_apartment.assumptions.push(NOT_DRAWN_LINE+notDrawn.map(item=>item.text).join('؛ ')+'.');
  // The building against what the land leaves after the stated setbacks, else the default
  // ones: said on «فهمنا», and kept with the drawing's assumptions when it does not fit them.
  const setbacks=allowance?setbackReading(plot,allowance,width,depth):null;
  if(setbacks?.warn) model.meta.acs_apartment.assumptions.push('الارتدادات: '+setbacks.value+'. '+setbacks.note);
  // The review measures setbacks only against a land the brief states (acs_plot_rules.default_check).
  // An area alone («أرض مساحتها 600 م²») gives no boundary to measure from.
  if(landKnown(plot)) model.meta.acs_apartment.plot_given=true;
  else if(brief) model.meta.acs_apartment.assumptions.push(NO_PLOT_LINE+'.');
  if(brief) Object.assign(brief,{
    width:{value:width,source:size.width!==undefined&&chosen.width!=='form'?'text':'form',...(chosen.width?{chosen:true}:{})},
    depth:{value:depth,source:size.depth!==undefined&&chosen.depth!=='form'?'text':'form',...(chosen.depth?{chosen:true}:{})},
    not_drawn:notDrawn,
    levels:{value:levels,ground,...(chosen.levels?{chosen:true}:{})},
    plot:plot?{...(plot.area!==undefined&&plot.w===undefined?{area:plot.area}:{w:plot.w,d:plot.d}),source:plot.source}:null,
    setbacks,
    places:placesApplied,
    yards:yards.map(({kind,label,value,note,warn})=>({kind,label,value,note,warn})),
    units:{per_floor:2,total:2*levels,source:unitsStated?'text':'assumed'},
    bedrooms:{per_unit:3,source:bedroomsStated?'text':'assumed',...(flatRoomsSaid&&!bedroomsStated?{unclear:flatRoomsSaid}:{})}
  });
  return model;
}

// «اجعل المجلس دائري»: the same notice as the server's review (acs_brief_check.shape_note).
const shapeRefusal=shapes=>'طلبتَ '+shapes.map(shape=>'«'+shape.label+'»').join(' و')+
  '، ويرسم ACS حاليًا الجدران مستقيمة ومتعامدة فقط، فلا يُرسم هذا الشكل في المسودة المجانية.';
const featureRefusal=features=>'طلبتَ '+features.map(feature=>'«'+feature.label+'»').join(' و')+
  '، وهذا لا يرسمه ACS بعد، فلا يُرسم في المسودة المجانية.';
// The drawing a saved project started from, in the layout it was drawn with (PLAN_LAYOUT): what the
// manual-edit check compares with. `a` is the project's own meta.acs_apartment.
export function apartmentAsDrawn(a,height) {
  if(a.layout===WEST_LAYOUT&&a.variant==='west_core') {
    const base=design(a.width_m,a.depth_m,a.occupied_levels,height,a.source,{layout:WEST_LAYOUT});
    return placeWest(base,a.on_plot,a.on_plot.setbacks_m,a.on_plot);
  }
  const courtyard=a.courtyard?{width:a.courtyard.rect_m?.[2]??4,depth:a.courtyard.rect_m?.[3]??5,size_source:a.courtyard.size_source}:null;
  const model=design(a.width_m,a.depth_m,a.occupied_levels,height,a.source,
    {courtyard,entrance:a.street_edge,noLift:a.no_lift,layout:[2,3,PLAN_LAYOUT].includes(a.layout)?a.layout:1});
  const on=a.on_plot;
  return onExampleLot(a)?placeApartmentSample(model):on?.schema===PLOT_PLACEMENT?placeOnPlot(model,on,on.setbacks_m,on):model;
}
const onExampleLot=a=>a.example_plot===samplePlotVersion&&a.width_m===20&&a.depth_m===25;

// «خله من الشرق», «من الشرق أفضل»: with the building on screen the one thing with a side is its entrance.
const ONLY_SIDE=new RegExp('^(?:(?:خلي?|اجعلي?|حطي?|ابي|ابغ[يى]|اريد|نبي)(?:ه|ها)?\\s+)?(?:(?:من|على|الى)\\s+)?(?:(?:ال)?(?:جهه|ناحيه)\\s+)?(?:ال|ب?ال|لل)?'+directionWord+'(?:\\s+(?:افضل|احسن))?[\\s.!؟?،]*$');
const courtOnly=t=>/^(?:\S+\s+){0,3}?(?:كبر|صغر|وسع|عدل|غير|بدل|زد|قلل|زود|تعديل|تغيير|تكبير|تصغير|توسيع|توسعه)(?:ي|وا)?\s+(?:(?:مساحه|مقاس|حجم|ابعاد)\s+)?(?:ال)?(?:فناء|حوش|باحه)(?:\s+(?:ال)?داخلي)?[\s.!؟?،]*$/.test(t.trim());
// The smallest and the largest court this very building takes with its entrance on that side, to 0.1 m: what he is told to write is
// drawn. A court that fits leaves room for every smaller one, so the largest are walked along, one try a step.
const courtDrawn=(a,height,side,[width,depth])=>{ try { design(a.width_m,a.depth_m,a.occupied_levels,height,a.source,{courtyard:{width,depth},entrance:side,noLift:a.no_lift}); return true; } catch { return false; } };
/* The words that ask this building for a courtyard, where he is told how to ask: his own size, the usual one, or the largest it takes.
   Empty where it takes none: no advice that would then be refused. */
export function askForCourt(model,his) {
  const a=model?.meta?.acs_apartment;
  if(!a) return '';
  if(his&&courtDrawn(a,model.floor_height,a.street_edge,his)) return 'أضف فناء '+inMetres(his);
  if(courtDrawn(a,model.floor_height,a.street_edge,[4,5])) return 'أضف فناء داخلي';
  const most=courtsThatFit(a,model.floor_height,a.street_edge)[1];
  return most?'أضف فناء '+inMetres(most):'';
}
function courtsThatFit(a,height,side) {
  const size=(along,across)=>(['E','W'].includes(side)?[across,along]:[along,across]).map(n=>n/10);
  const fits=(along,across)=>courtDrawn(a,height,side,size(along,across));
  if(!fits(36,40)) return [];
  let best=[36,40];
  for(let along=36,across=60;along<=50&&across>=40;) {
    if(!fits(along,across)) { across--; continue; }
    if(along*across>best[0]*best[1]) best=[along,across];
    along++;
  }
  return [size(36,40),size(...best)];
}
const inMetres=([width,depth])=>width+' × '+depth+' م';
export function apartmentFromRevision(text,currentModel,{draws='عمارة أو مستودع'}={}) {
  const prior=currentModel?.meta?.acs_apartment;
  if(prior?.layout===WEST_LAYOUT)
    unsupported('هذا المقترح بمدخل شمالي غربي وشقتين مختلفتين. اختر «تعديل الوصف» وراجع المسودة الجديدة حتى لا تفقد توزيعك.');
  if(prior?.schema!=='acs.local-apartment/1') {
    if(currentModel?.meta?.acs_warehouse) unsupported('على الشاشة مستودع، والتعديل المكتوب على جهازك يغيّر الفناء الداخلي أو جهة المدخل في العمارة السكنية فقط. لتغيير المستودع اكتب وصفه كاملًا من جديد، مثل «مستودع 40 × 60 م».');
    if(namedType(text)==='apartment') unsupported('هذا تعديل على عمارة سكنية، ولا توجد على الشاشة عمارة رسمها هذا الجهاز. ارسم عمارتك أولاً، ثم اكتب التعديل.',true);
    // A clinic or a hospital is closed during the trial on every path (FB-01): said, never sold.
    const closed=closedRequest(text);
    if(closed) unsupported(closedMessage(text,closed));
    // «كبّر المسبح» with the example villa on screen, or with a file he opened, is not about an apartment building.
    unsupported((!currentModel?'لا يوجد مبنى على الشاشة':sampleKind(currentModel)==='villa'?'على الشاشة الفيلا التجريبية':'على الشاشة مخطط فتحته من ملف')+
      '. التعديل المكتوب هنا يعمل فقط على عمارة رسمها هذا الجهاز. اكتب وصف '+draws+' كاملًا لنرسمه، أو سجّل مجانًا ليقرأ المصمم بالذكاء الاصطناعي كلامك كما كتبته.',true);
  }
  const shapes=statedShapes(text);
  if(shapes.length) unsupported(shapeRefusal(shapes)+' يمكنك في هذا التعديل تغيير الفناء الداخلي أو جهة المدخل.');
  const features=statedFeatures(text);
  if(features.length) unsupported(featureRefusal(features)+' يمكنك في هذا التعديل تغيير الفناء الداخلي أو جهة المدخل.');
  // Greetings, reasons and what is to stay are not requests: read without them, unless the side is only there.
  const whole=normalize(text), t=changeWords(text), asks=asksBeyond(text), of=words=>withoutElsewhere(words,text);
  // «احذف المصعد ووسع الحوش» where no court is drawn: there is none to widen, and none is added. It is named as not done (fifth look, 2026-12-30).
  // «احذف المصعد والفناء», «المصعد والفناء غير مطلوبين»: the court goes with the lift. «بدون مصعد وفناء» may ask for one, so he is asked.
  const said=changeParts(text), withLift=said.some(part=>part.goes);
  if(!withLift&&said.some(part=>part.unsure)) unsupported('كتبتَ «'+text.trim().slice(0,120)+'»: هل تريد حذف الفناء مع المصعد؟ اكتب «احذف المصعد واحذف الفناء»، أو «احذف المصعد مع فناء» إن أردت الفناء.');
  const court=withLift?false:said.some(part=>part.lift==='off')&&!said.some(part=>part.court&&!part.lift)?undefined:courtyardChoice(of(whole),prior.courtyard||false), widens=court&&!court.sized&&!prior.courtyard&&said.some(part=>part.part==='ask'&&courtOnly(part.t));
  const courtyard=widens?undefined:court, stay=courtyard===false||courtyard?.sized?prior.street_edge:undefined, entrance=entranceDirection(of(t),stay)??entranceDirection(of(whole),stay)??directions[t.trim().match(ONLY_SIDE)?.[1]];
  // A yard is the land beside the building, which a written edit does not move: said by name.
  const asked=liftAsked(text), bare=Boolean(prior.no_lift), swaps=asked===(bare?'on':'off'), noLift=asked?asked==='off':bare;
  if(asked==='both') unsupported('ورد حذف المصعد وإضافته في الكلام نفسه. اكتب «احذف المصعد» أو «أضف مصعد» وحده.');
  const yard=yardChoice(t)[0];
  if(yard) unsupported(yardLabel[yard]+(prior.on_plot?': لا يغيّر هذا التعديل موضع المبنى على أرضك':': ترسم المسودة المبنى وحده، ويبقى الحوش في أرضك '+yardWhere[yard])+'. يمكنك في هذا التعديل تغيير الفناء الداخلي أو جهة المدخل.');
  if(courtyard===undefined && entrance===undefined && !asked)
    unsupported((asksBeyond(text,true)?'لا يشمل هذا التعديل: '+asksBeyond(text,true)+'. ':'')+'يمكنك تعديل الفناء أو تحديد جهة المدخل الرئيسي أو '+(bare?'إضافة مصعد':'حذف المصعد')+'. اختر التعديل المطلوب أو اكتب وصفاً جديداً للمبنى.');
  // Nothing moves: the side is the one there is, and the court is as it was. Said, never shown as done. «كبّر الفناء شوي» names no
  // size, so it is asked for one, with the sizes this building takes.
  const courtNow=prior.courtyard?.rect_m?.slice(2), sideNow=prior.street_edge, stays=!swaps&&(entrance===undefined||entrance===sideNow&&prior.understanding?.entrance?.source!=='assumed');
  // What this change does not cover is named beside what is said, or beside the drawing (changeNote): never a reason to leave undone what it can do.
  const also=asks?'لا يشمل هذا التعديل: '+asks+'. ':'';
  const askSize=()=>{
    const [least,most]=courtsThatFit(prior,currentModel.floor_height,sideNow);
    if(!least) return courtNow?'الفناء الآن '+inMetres(courtNow)+'، ولا يتسع هذا المبنى لمقاس غيره.':'لا يتسع هذا المبنى لفناء داخلي.';
    return (courtNow?'الفناء الآن '+inMetres(courtNow)+'. ':'')+'اكتب ما تريده للفناء الداخلي بمقاسه الصافي، مثل «فناء '+inMetres(courtNow&&String(most)===String(courtNow)?least:most)+'»'+
      (courtNow?'، أو اكتب «احذف الفناء»':'')+'. أكبر فناء ترسمه المسودة المجانية في هذا المبنى '+inMetres(most)+'، وأصغره '+inMetres(least)+'.';
  };
  if(courtyard&&!courtyard.sized&&stays&&!courtNow&&changeParts(text).some(part=>courtOnly(part.t))) unsupported(also+askSize());
  const existing={width:prior.width_m,depth:prior.depth_m,levels:prior.occupied_levels,height:currentModel.floor_height};
  const beyond=()=>asks&&unsupported('لم نطبّق التعديل، لأن فيه ما لا يشمله: '+asks+
    '. تعديل العمارة على جهازك يغيّر الفناء الداخلي أو جهة المدخل الرئيسي أو المصعد. اكتب '+(entrance!==undefined?'جهة المدخل وحدها':courtyard!==undefined?'تعديل الفناء وحده':'تعديل المصعد وحده')+' ليُطبَّق.');
  if(/(?:احذف|ازل|الغ|شيل|اضف|ضيف|زد|زيد|زود|نقص|انقل|حرك|غير|بدل|وسع|كبر|صغر|قلل|ارفع|خفض)\s+(?:لي\s+)?(?:ال)?(?:غرف|غرفه|مجلس|مطبخ|درج|سلم|مصعد|دورا?|طابقا?|ادوار|طوابق|شقه|شقق|حمام|نافذه|نوافذ)/.test(asked?changeParts(text).filter(part=>!part.lift).map(part=>part.t).join(' ، '):whole))
    asked&&beyond()||unsupported('تعديل الفناء وجهة المدخل لا يشمل تغيير الغرف أو الأدوار أو الدرج. افصل هذا الطلب في وصف جديد حتى لا نفقد جزءاً منه.');
  if(/(?:حافظ|احتفظ|ابق|بقاء|المحافظه|ثبت|دون تغيير|بدون تغيير|لا\s+(?:تغير|تحرك|تبدل|تمس|تعدل))[^،.!\n]{0,80}(?:مواقع|موقع|مواضع|جهه|جهات|اتجاه|جدران|حوائط|ابعاد\s+(?:(?:جميع|كل)\s+)?الغرف)/.test(whole))
    unsupported('تغيير الفناء أو جهة المدخل يعيد توزيع الغرف والجدران. لا يمكن في هذا التعديل تثبيت مواقعها أو اتجاهاتها أو أبعادها الحالية.');
  const oldCourt=prior.courtyard?{width:prior.courtyard.rect_m?.[2]??4,depth:prior.courtyard.rect_m?.[3]??5,size_source:prior.courtyard.size_source}:null;
  const options={courtyard:courtyard===undefined?oldCourt:courtyard,entrance:entrance??prior.street_edge,noLift};
  let model;
  // «المدخل بعرض 3 متر» is the entrance's width: never answered as a building 3 m wide.
  // Where his words without the greetings and the reasons are refused, they are read once more as he wrote them.
  try{ model=buildRequestedApartment(t,existing,options); }catch(error){
    try{ model=buildRequestedApartment(whole,existing,options); }catch{ if(error.designer) beyond(); throw error; }
  }
  if(model.site.w!==existing.width || model.site.d!==existing.depth || model.levels.length!==existing.levels || model.floor_height!==existing.height)
    beyond()||unsupported('تعديل المدخل والفناء يحافظ على أبعاد المبنى والأدوار والشقق. أنشئ وصفاً جديداً للمقاسات أو العدد المختلف.');
  // Regeneration must not erase manual rooms, objects, stairs, engineering
  // layers, or edits on an automatically created roof. Compare all authored
  // root fields and actual roof contents; level.auto alone cannot prove that
  // every descendant is still generated. User metadata is carried below.
  // Both sides of the manual-edit guard stand on the same authored lot. A hand-edited
  // wall or gate still fails the strict comparison below.
  let baseline=apartmentAsDrawn(prior,existing.height);
  if(onExampleLot(prior)) placeApartmentSample(model);
  // The stated plot stays the visitor's: the building is set on it again from its street side,
  // with the setbacks that side takes.
  const land=landKnown(prior.on_plot)?prior.on_plot:landKnown(prior.understanding?.plot)?prior.understanding.plot:null;
  const streetSide=entrance===undefined&&prior.understanding?.entrance?.source==='assumed'?undefined:model.meta.acs_apartment.street_edge;
  const stated=prior.on_plot?.stated??prior.understanding?.setbacks?.stated;
  const allowance=land?plotAllowance(land,streetSide,existing.levels,stated):null;
  if(allowance) placeOnPlot(model,land,allowance.setbacks,{wall:prior.on_plot?.wall??true,planting:prior.on_plot?.planting??true,yards:prior.on_plot?.yards??[],stated:allowance.stated});
  const roofLevels=currentModel.levels.filter(level=>level.kind==='roof');
  if(roofLevels.length) {
    if(roofLevels.some(level=>!level.auto)) unsupported('يتضمن المشروع سطحاً مؤلفاً يدوياً. احتفظ به أو ابدأ وصفاً جديداً للتوزيع.');
    baseline=withDefaultRoof(baseline)[0];
  }
  if(currentModel.meta.acs_context_details) {
    baseline=withContextDetails(baseline)[0];
    model=withContextDetails(model)[0];
  }
  // Key order is not authored content; compare canonically ordered JSON.
  const ordered=value=>JSON.stringify(value,(key,item)=>item&&typeof item==='object'&&!Array.isArray(item)?
    Object.fromEntries(Object.entries(item).sort(([a],[b])=>a<b?-1:a>b?1:0)):item);
  const matches=(a,b)=>ordered(a)===ordered(b);
  const current=withLegacyConventions(currentModel,baseline);
  const sourceKeys=new Set([...Object.keys(current),...Object.keys(baseline)]);
  if([...sourceKeys].some(key=>key!=='meta' &&
    (Object.hasOwn(current,key)!==Object.hasOwn(baseline,key) || !matches(current[key],baseline[key]))))
    unsupported('يتضمن مشروعك تعديلات يدوية على الهندسة أو السطح أو بيانات هندسية إضافية. احتفظ بها في المشروع الحالي، أو نزّل نسخته ثم ابدأ وصفاً جديداً للتوزيع المطلوب.');
  // A building changed by hand was answered above: none of these words can change it.
  const sideIsThere=()=>unsupported(also+'لم يتغيّر شيء: المدخل من '+sideAr[sideNow]+' الآن. لنقله اكتب الجهة الجديدة وحدها، مثل «المدخل من '+sideAr[{N:'S',S:'N',E:'W',W:'E'}[sideNow]]+'».');
  if(stays&&courtyard===undefined&&entrance===undefined) unsupported(also+'لم يتغيّر شيء: '+(bare?'لا يوجد مصعد في هذا المبنى. لإضافته اكتب «أضف مصعد».':'في المبنى مصعد واحد بجانب الدرج، ولا ترسم المسودة المجانية مصعدًا ثانيًا.'));
  if(stays&&courtyard===undefined) sideIsThere();
  if(stays&&courtyard===false&&!courtNow) {
    unsupported(also+'لم يتغيّر شيء: لا يوجد فناء في هذا المبنى.'+(askForCourt(currentModel)?' لإضافته اكتب «'+askForCourt(currentModel)+'».':''));
  }
  if(stays&&entrance!==undefined&&courtNow&&courtyard&&!courtyard.sized&&!RESIZES.test(whole)&&!TAKES_IT.test(whole.replace(/(?<![ء-ي])[وف]?(?:لا|ما|بلاش|ليس)\s+[ء-ي]+/g,' '))) sideIsThere();
  if(stays&&courtNow&&courtyard&&!courtyard.sized) unsupported(also+'لم يتغيّر شيء. '+askSize());
  if(stays&&courtNow&&courtyard&&prior.courtyard.size_source==='client_stated'&&String([courtyard.width,courtyard.depth])===String(courtNow)) unsupported(also+'لم يتغيّر شيء: الفناء '+inMetres(courtNow)+' الآن.');
  model.meta={...currentModel.meta,...model.meta};
  // The UI reapplies the actual roof preference to this newly built shell.
  delete model.meta.acs_roof;
  if(prior.brief) model.meta.acs_apartment.brief=prior.brief;
  // What the free draft did not draw stays said after every edit (25 Dec audit: one edit removed those lines,
  // and with them the side and the setbacks the visitor stated).
  const made=model.meta.acs_apartment, assumedSide=streetSide===undefined;
  const choice={entrance:assumedSide?undefined:made.street_edge,noLift,
    liftStays:!asked&&!bare&&(prior.understanding?.not_drawn||[]).some(item=>item.key==='no_elevator'),
    courtyard:options.courtyard&&{...options.courtyard,sized:options.courtyard.size_source==='client_stated'}};
  const read=briefAfterEdit(prior,existing,choice);
  // The setback check is measured again from the new street side, never carried stale.
  const reading=allowance&&setbackReading(land,allowance,existing.width,existing.depth);
  if(read) {
    made.assumptions=read.assumptions;
    if(read.yards) made.yards=read.yards;
  } else {
    made.assumptions.push(...(prior.assumptions||[]).filter(line=>
      line.startsWith('لم تذكر ')||line.startsWith(NOT_DRAWN_LINE)||/^الحوش/.test(line)));
    if(reading?.warn) made.assumptions.push('الارتدادات: '+reading.value+'. '+reading.note);
  }
  if(assumedSide) made.assumptions.push(...(prior.assumptions||[]).filter(line=>line.startsWith('لم تحدد جهة المدخل')));
  if(prior.understanding) made.understanding={...prior.understanding,
    ...(read?{not_drawn:read.understanding.not_drawn,places:read.understanding.places,yards:read.understanding.yards}:{}),
    entrance:{value:made.street_edge,source:assumedSide?'assumed':'text'},
    courtyard:courtyardRead(choice.courtyard),...(allowance?{setbacks:reading}:{})};
  // The land is what the brief said of it: a revision neither gives one nor takes it away.
  if(prior.plot_given===true||land) model.meta.acs_apartment.plot_given=true;
  model.meta.acs_apartment.last_revision=String(text);
  return model;
}

// ── What is typed in the fields is used, asked about or said ─────────────────────────────────
// One side typed without its pair was left out in silence (audit 2026-12-25): a warehouse 60 m wide was drawn
// 80, and an apartment building's land was «not given» though its width was typed. The empty side is asked,
// unless the side typed is the one the drawing already has.
export function askHalfSize(form,building) {
  const v=formValues(form), flats=building?.meta?.acs_apartment, store=building?.meta?.acs_warehouse;
  const land=flats?(landKnown(flats.understanding?.plot)?flats.understanding.plot:null):store&&building.site;
  const rect=store?.building_rect, built=rect?{w:rect[2],d:rect[3]}:null;
  const half=(wide,deep,drawn,noun,its,keys)=>{
    if((wide===undefined)===(deep===undefined)) return;
    const across=wide!==undefined, typed=across?wide:deep;
    if(drawn&&Math.abs((across?drawn.w:drawn.d)-typed)<1e-9) return;
    const name=across?['عرض','عمق']:['عمق','عرض'];
    const error=new Error('كتبت '+name[0]+' '+noun+' '+String(round(typed))+' م دون '+name[1]+its+'. نرسم بالضلعين معًا، فاكتب الآخر أو امسح ما كتبت لنأخذ بوصفك. كم '+name[1]+' '+noun+' بالمتر؟');
    error.code='LOCAL_APARTMENT_UNSUPPORTED'; error.question=true; error.missing=[keys[across?1:0]];
    throw error;
  };
  half(v.plotWidth,v.plotDepth,land,'الأرض','ها',['plotWidth','plotDepth']);
  if(store) half(v.width,v.depth,built,'المبنى','ه',['width','depth']);
}
// The free warehouse has one storey: more asked in the field or in the words is said, never dropped.
export function storeysNotDrawn(n,building) {
  const asked=Number(n);
  if(!building?.meta?.acs_warehouse||!Number.isInteger(asked)||asked<2) return '';
  return 'طلبت '+floorsWords(asked,true)+'، وترسم المسودة المجانية المستودع بدور واحد. ما فوق الدور الأرضي لم يُرسم.';
}
// A warehouse the device cannot draw as he wrote it is asked about, on the 3D page and on the simplified one:
// a ready example belongs to its own button, and never stands in for his words (owner, December 2026).
const askWarehouse=(message,missing)=>{throw Object.assign(new Error(message),{code:'LOCAL_WAREHOUSE_UNSUPPORTED',question:true,missing:[missing],designer:true});};
export const askWarehouseShape=shapes=>{if(shapes.length)askWarehouse(shapes.map(item=>'«'+item.label+'» '+item.shown+'.').join(' ')+' هل تريد تعديل الوصف أو متابعة الطلب مع المصمم؟','shape');};
export const askWarehouseZones=()=>askWarehouse('ما أقسام المستودع المطلوبة؟ اذكر مثلًا أرفف التخزين أو مكاتب الإدارة أو أرصفة الاستلام والشحن وأعدادها.','zones');
export const askWarehouseStoreys=said=>{if(said)askWarehouse(said+' هل تريد تعديل الوصف والحقول لدور واحد، أم متابعة طلبك مع المصمم؟','levels');};
// Words that name no part of a warehouse draw the ready sample: its docks and parts are not the ones he wrote
// («مستودع 40 × 60 م مع 5 أرصفة تحميل» drew 8), and that was said only in the panel. What it takes of his is his
// land or his building's size (core/viewer.js warehouseSample); a size it could not take is named.
export function sampleDrawn(building) {
  const store=building?.meta?.acs_warehouse;
  if(store?.sample!==true) return '';
  const size=([w,d])=>[w,d].map(v=>+(+v).toFixed(2)).join(' × ')+' م', same=(a,b)=>Boolean(a)&&size(a)===size(b);
  const {building:own,plot,assumed,others=[],notes=[]}=store.said||{}, drawn=store.building_rect.slice(2), ground=[building.site.w,building.site.d];
  const mine=same(own,drawn), land=same(plot,ground);
  return ['لم نجد في وصفك أقسامًا تكفي لرسم مستودعك، فعرضنا مستودعًا نموذجيًا '
      +(land?'على أرض '+size(ground)+'، '+(mine?'بمقاس مبناك '+size(drawn):'مبناه '+size(drawn)):mine?'بمقاس مبناك '+size(drawn):'مبناه '+size(drawn))+'.',
    (mine?'أقسامه':'مقاس مبناه وأقسامه')+' وأعداد أرصفته من النموذج، لا من وصفك.',
    land&&assumed?'عددنا '+size(plot)+' مقاس الأرض. إن كان مقاس المبنى فأضف إلى وصفك «المبنى '+size(plot)+'».':'',
    own&&!mine?'مقاس المبنى الذي ذكرته ('+size(own)+') لم يُستعمل في النموذج.':'',
    plot&&!land?(assumed?'المقاس':'مقاس الأرض')+' الذي ذكرته ('+size(plot)+') لم يُستعمل، '+(Math.max(...plot)>2000?'فأكبر أرض للنموذج 2000 × 2000 م.':'فأصغر أرض للنموذج 30 × 25 م.'):'',
    others.length===1?'المقاس '+size(others[0])+' الذي ذكرته لم يُستعمل.':others.length?'المقاسات '+others.map(size).join(' و')+' التي ذكرتها لم تُستعمل.':'',
    ...notes,'اكتب ما تريده فيه، مثل: استلام من 5 أرصفة، تخزين بالتات، شحن، مكاتب.'].filter(Boolean).join(' ');
}

// ── The ways on from a change this draft does not make ───────────────────────────────────────
/* The description of the drawing on screen with the change written after it: what he wrote, what the drawing took from his changes since
   (its side, its court, its lift), then the words refused now. A drawing with no description of his is described by its size and storeys. */
export function briefWithChange(model,change='') {
  const a=model?.meta?.acs_apartment;
  if(!a) return String(change).trim();
  let brief=String(a.brief||'').trim(), read={}, now={};
  if(!brief) brief='عمارة سكنية '+a.width_m+' × '+a.depth_m+' م، '+floorsWords(a.occupied_levels)+'، شقتان في كل دور';
  try { read=briefChoices(brief); } catch { /* two sides in his own words: the one drawn is written after them */ }
  // What the change itself says of the side, the court or the lift is not said before it.
  try { now=briefChoices(withChange('عمارة',change)); } catch { /* said as he wrote it */ }
  const court=a.courtyard?.rect_m?.slice(2), was=read.courtyard&&[read.courtyard.width,read.courtyard.depth], since=[];
  const bare=read.noLift??liftRuledOut(normalize(brief),brief), stays=(a.understanding?.not_drawn||[]).some(item=>item.key==='no_elevator');
  if(a.last_revision||!a.brief) {
    if(!now.entrance&&a.understanding?.entrance?.source!=='assumed'&&a.street_edge!==(read.entrance??(a.brief?undefined:'N'))) since.push('المدخل من '+sideAr[a.street_edge]);
    if(now.courtyard===undefined&&String(court||'')!==String(was||'')) since.push(court?'فناء داخلي '+inMetres(court):'بدون فناء');
    if(now.noLift===undefined&&Boolean(a.no_lift)!==bare&&!stays) since.push(a.no_lift?'بدون مصعد':'مع مصعد');
  }
  return withChange(since.length?withChange(brief,since.join('، ')):brief,change);
}
/* The part of a refused change the drawing can take alone, in his words, and the rest of them: «احذف المصعد» of «احذف المصعد وكبّر المجلس».
   It is offered as a button, never made unasked. */
export function doablePart(text,model) {
  const works=words=>{ try { return Boolean(apartmentFromRevision(words,model)); } catch { return false; } };
  const parts=changeParts(text).filter(part=>!['keep','manner'].includes(part.part)), can=parts.filter(part=>part.part==='read'&&works(part.said));
  const words=list=>list.map(part=>part.said).join('، ');
  return can.length&&works(words(can))?{does:words(can),left:words(parts.filter(part=>!can.includes(part)))}:{does:'',left:words(parts)};
}
// The AI designer is offered for what it can take: a type closed for now, a round wall or a part ACS does not draw is not one.
export const designerTakes=text=>!closedRequest(text)&&!statedShapes(text).length&&!statedFeatures(text).length;
