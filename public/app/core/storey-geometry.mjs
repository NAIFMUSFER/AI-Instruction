/* How high things stand and where a floor or roof plate lies: the page's twin of
   acs_storey_geometry.py, which states each rule and its reason and which every file ACS
   gives reads. The draft's 3D (viewer.js) and its roofs (roof.mjs) read this one.

   A storey is a row {level, index, at (its elevation), rooms}. Metres; x east, z south. */
import {openAir,wallEdges} from './room-dimensions.mjs';

export const COURT_ROLES=Object.freeze(['courtyard','light_well']);   // open to the sky on every storey
export const LOWER_ROOM_M=1.5;
export const COUNTER_M=2.1;
const SLAB_M=.15,SLAB_MAX_M=.35,PARAPET_M=.9,EPS=1e-6;
const COVERED=new Set(['covered','porch','veranda','verandah','carport','canopy','shade','pergola','void','atrium','mezzanine']);
const num=v=>typeof v==='number'&&Number.isFinite(v),positive=v=>num(v)&&v>0?v:null;
const q=v=>Math.round(v*1e6)/1e6;
const role=room=>String(room?.role??'').trim().toLowerCase().replace(/[- ]/g,'_'),words=room=>role(room).split('_');
const rect=room=>{const r=room?.rect;return Array.isArray(r)&&r.length===4&&r.every(num)&&r[2]>0&&r[3]>0?r:null;};
const share=(a,b,margin=.05)=>Math.min(a[0]+a[2],b[0]+b[2])-Math.max(a[0],b[0])>margin&&Math.min(a[1]+a[3],b[1]+b[3])-Math.max(a[1],b[1])>margin;

export const isCourt=room=>COURT_ROLES.includes(role(room));
export const openToSky=room=>isCourt(room)||openAir(room)&&!words(room).some(word=>COVERED.has(word));
export const clearHeight=model=>positive(model.wall_h)||3;
export const storeyHeight=model=>positive(model.floor_height)||clearHeight(model)+.2;
export function slabThickness(model){
  const stated=positive(model.slab_t);if(stated&&stated<=1)return stated;
  const left=q(storeyHeight(model)-clearHeight(model));
  return left>=SLAB_M-EPS&&left<=SLAB_MAX_M+EPS?left:SLAB_M;
}
export const parapetHeight=model=>num(model.parapet_h)&&model.parapet_h>=0&&model.parapet_h<=2?model.parapet_h:PARAPET_M;
export const roomHeight=(room,clear)=>num(room.wall_h)&&room.wall_h>=0?room.wall_h:clear;
export function deckRise(height,clear,storey,slab){
  const short=storey-slab-height;
  return short>=-EPS&&(short<=SLAB_MAX_M+EPS||height>=clear-EPS)?storey:height+slab;
}
// An open-air room of a storey; a basement's car park is indoors, and its ramp comes up into the open.
const hall=(here,room)=>here.index<0&&openAir(room)&&!words(room).includes('ramp')&&words(room).some(word=>['parking','carport','driveway'].includes(word));
const yard=(here,room)=>openAir(room)&&!hall(here,room);
function reaches(height,under,highest){
  const short=under-height;
  return short>=-EPS&&(short<=SLAB_MAX_M+EPS||height>=COUNTER_M-EPS&&(short<LOWER_ROOM_M-EPS||height>highest-LOWER_ROOM_M+EPS));
}
/** Map(room -> how high its full-height walls stand above its floor): up to the slab over it, never into it. */
export function wallHeights(model,rows,here){
  const clear=clearHeight(model),slab=slabThickness(model),rooms=here.rooms.filter(rect),out=new Map();
  const higher=rows.filter(row=>row.at>here.at+.5).sort((a,b)=>a.at-b.at),floor=higher.find(row=>row.level.kind!=='roof');
  // A court is under the edge its own walls stand on, one storey up (courtWalls).
  const over=higher.filter(row=>row===floor||row.level.kind==='roof').map(row=>[row.at,plated(model,rows,row).map(([,r])=>r),
    row===floor?row.rooms.filter(r=>rect(r)&&isCourt(r)).map(rect):[]]);
  const storeyTop=Math.max(floor?floor.at:Infinity,here.at+storeyHeight(model));
  // What of a basement lies under the yard is closed level with the floor above it.
  const below=here.index<0,outside=r=>yard(here,r);
  const highest=Math.max(...rooms.filter(r=>!outside(r)).map(r=>roomHeight(r,clear)),-Infinity);
  for(const room of rooms){
    const height=roomHeight(room,clear);out.set(room,height);
    if(here.level.kind==='roof'||outside(room)&&!isCourt(room))continue;
    for(const [at,rects,courts]of below&&floor?over.concat([[floor.at,[rect(room)],[]]]):over){
      const under=at-slab-here.at;
      if(under+slab<height-EPS||!rects.concat(isCourt(room)?courts:[]).some(other=>share(rect(room),other)))continue;
      // Past its own storey a room reaches a roof only from just below it.
      if(under<height||reaches(height,under,at<=storeyTop+EPS?highest:Infinity))out.set(room,q(Math.max(under,.1)));
      break;
    }
  }
  return out;
}
/** True for the storey that stands on the ground (the lowest that is no basement) and the basements in it. */
const onGround=(rows,here)=>here.level.kind!=='roof'&&here.index<=Math.min(...rows.filter(row=>row.level.kind!=='roof'&&row.index>=0).map(row=>row.index));
const under=(rows,here)=>rows.filter(row=>row.level.kind!=='roof'&&row.at<here.at-.5).sort((a,b)=>b.at-a.at)[0];
/** Map(court -> [the parts it has a floor on, the parts open to what is under them]): on the ground open over a
 *  court of the basement, on an upper storey closed over a room, whose roof it is. */
function courtFloors(model,rows,here){
  const courts=here.rooms.filter(r=>rect(r)&&isCourt(r)),out=new Map();
  if(!courts.length||here.level.kind==='roof')return new Map(courts.map(r=>[r,[[],[rect(r)]]]));
  const low=under(rows,here),ground=onGround(rows,here),sky=r=>openToSky(r)&&!hall(low,r);
  const those=(low?.rooms||[]).filter(rect).filter(r=>ground?sky(r):!sky(r)&&!passes(model,low,r,here)).map(rect);
  for(const room of courts){
    const own=rect(room),[x,z,w,d]=own,parts=those.filter(r=>share(own,r)).map(([a,b,c,e])=>
      [Math.max(x,a),Math.max(z,b),q(Math.min(x+w,a+c)-Math.max(x,a)),q(Math.min(z+d,b+e)-Math.max(z,b))]);
    const rest=parts.length?less(own,parts).filter(p=>Math.min(p[2],p[3])>.05):[own];
    out.set(room,ground?[rest,parts]:[parts,rest]);
  }
  return out;
}
/** [[room, rect]]: the rooms, or the parts of them, a storey's plate lies under. */
export function plated(model,rows,here){
  const courts=courtFloors(model,rows,here);
  return here.rooms.filter(rect).flatMap(r=>(courts.get(r)?.[0]||[rect(r)]).map(part=>[r,part]));
}
export const plateOutset=model=>(positive(model.wall_t)||.15)/2;
/** {rects, holes} of a storey's plate, out to its walls' outer faces; the caller adds the stairs' and shafts' voids. */
export function plate(model,rows,here){
  const half=plateOutset(model),low=onGround(rows,here)?(under(rows,here)?.rooms||[]).filter(rect).map(rect):null;
  const rects=plated(model,rows,here).map(([room,part])=>grow(part,low&&yard(here,room)&&!low.some(r=>share(part,r))?0:half));
  return {rects:here.level.kind==='roof'?rects:rects.concat(courtWalls(model,rows,here,rects,half)),holes:standingThrough(model,rows,here,half)};
}
const grow=([x,z,w,d],by)=>[x-by,z-by,w+2*by,d+2*by];
const side=([x,z,w,d],edge)=>({N:[x,z,w,0],S:[x,z+d,w,0],W:[x,z,0,d],E:[x+w,z,0,d]})[edge];
/** The slab's edge under the walls of a court where it is open to what is under it and no room beside it carries one. */
function courtWalls(model,rows,here,rects,half){
  const covers=rects.slice(),industrial=['warehouse','industrial','factory','logistics'].includes(String(model.meta?.type??'').trim().toLowerCase());
  for(const [room,[,open]]of courtFloors(model,rows,here))for(const part of open)for(const edge of wallEdges(room,industrial)){
    const line=side(part,edge),across=line[3]===0?1:0;
    if(Math.abs(line[across]-side(rect(room),edge)[across])<=.0025)covers.push(...less(grow(line,half),covers));
  }
  return covers.slice(rects.length);
}
/** A room that rises past the plate of a storey above it. */
const passes=(model,row,room,here)=>!openAir(room)&&row.at+roomHeight(room,clearHeight(model))>here.at+.3;
function standingThrough(model,rows,here,half){
  const covers=plated(model,rows,here).map(([,r])=>r),roof=here.level.kind==='roof',out=[];
  for(const row of rows){
    if(row===here||row.level.kind==='roof')continue;
    if(roof&&Math.abs(row.at-here.at)<.3)for(const [,r]of plated(model,rows,row))out.push(grow(r,half));
    if(row.at<here.at-.3)for(const room of row.rooms.filter(rect))
      if(passes(model,row,room,here))out.push(...less(rect(room),covers));
  }
  return out;
}
/** The parts of a rectangle that no other lies over. */
function less(whole,covers){
  let parts=[whole];
  for(const [x,z,w,d]of covers)parts=parts.flatMap(([px,pz,pw,pd])=>{
    const a=Math.max(px,x),b=Math.min(px+pw,x+w),c=Math.max(pz,z),e=Math.min(pz+pd,z+d);
    if(b-a<=EPS||e-c<=EPS)return [[px,pz,pw,pd]];
    return [[px,pz,pw,c-pz],[px,e,pw,pz+pd-e],[px,c,a-px,e-c],[b,c,px+pw-b,e-c]].filter(part=>part[2]>EPS&&part[3]>EPS);
  });
  return parts.map(part=>part.map(q));
}
