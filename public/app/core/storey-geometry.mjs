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
const role=room=>String(room?.role??'').trim().toLowerCase();
const rect=room=>{const r=room?.rect;return Array.isArray(r)&&r.length===4&&r.every(num)&&r[2]>0&&r[3]>0?r:null;};
const share=(a,b,margin=.05)=>Math.min(a[0]+a[2],b[0]+b[2])-Math.max(a[0],b[0])>margin&&Math.min(a[1]+a[3],b[1]+b[3])-Math.max(a[1],b[1])>margin;

export const isCourt=room=>COURT_ROLES.includes(role(room));
export const openToSky=room=>isCourt(room)||openAir(room)&&!role(room).replace(/[- ]/g,'_').split('_').some(word=>COVERED.has(word));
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
// An open-air room of a storey; a basement's parking hall is indoors.
const yard=(here,room)=>openAir(room)&&!(here.index<0&&['parking','parking_hall'].includes(role(room).replace(/[- ]/g,'_')));
function reaches(height,under,highest){
  const short=under-height;
  return short>=-EPS&&(short<=SLAB_MAX_M+EPS||height>=COUNTER_M-EPS&&(short<LOWER_ROOM_M-EPS||height>highest-LOWER_ROOM_M+EPS));
}
/** Map(room -> how high its full-height walls stand above its floor): up to the slab over it, never into it. */
export function wallHeights(model,rows,here){
  const clear=clearHeight(model),slab=slabThickness(model),rooms=here.rooms.filter(rect),out=new Map();
  const higher=rows.filter(row=>row.at>here.at+.5).sort((a,b)=>a.at-b.at),floor=higher.find(row=>row.level.kind!=='roof');
  // A court is under the edge its own walls stand on, one storey up (courtWalls).
  const over=higher.filter(row=>row===floor||row.level.kind==='roof').map(row=>[row.at,row.rooms.filter(r=>rect(r)&&!isCourt(r)).map(rect),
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
/** The rooms a storey's plate lies under: a court above the lowest storey is open to the sky. */
export const plated=(rows,here)=>here.level.kind!=='roof'&&here.index===lowest(rows)?here.rooms:here.rooms.filter(r=>!isCourt(r));
const lowest=rows=>Math.min(...rows.filter(row=>row.level.kind!=='roof').map(row=>row.index));
export const plateOutset=model=>(positive(model.wall_t)||.15)/2;
/** {rects, holes} of a storey's plate, out to its walls' outer faces; the caller adds the stairs' and shafts' voids. */
export function plate(model,rows,here){
  const half=plateOutset(model),roof=here.level.kind==='roof',ground=!roof&&here.index===lowest(rows),grow=([x,z,w,d],by)=>[x-by,z-by,w+2*by,d+2*by];
  const rects=plated(rows,here).filter(rect).map(room=>grow(rect(room),ground&&yard(here,room)?0:half));
  return {rects:ground||roof?rects:rects.concat(courtWalls(model,here,rects,half,grow)),holes:standingThrough(model,rows,here,half,grow)};
}
/** The slab's edge under the walls of a court above the lowest storey, where no room beside it carries one. */
function courtWalls(model,here,rects,half,grow){
  const covers=rects.slice(),industrial=['warehouse','industrial','factory','logistics'].includes(String(model.meta?.type??'').trim().toLowerCase());
  for(const room of here.rooms.filter(r=>rect(r)&&isCourt(r))){
    const [x,z,w,d]=rect(room);
    for(const edge of wallEdges(room,industrial))
      covers.push(...less(grow({N:[x,z,w,0],S:[x,z+d,w,0],W:[x,z,0,d],E:[x+w,z,0,d]}[edge],half),covers));
  }
  return covers.slice(rects.length);
}
function standingThrough(model,rows,here,half,grow){
  const covers=plated(rows,here).filter(rect).map(rect),roof=here.level.kind==='roof',out=[];
  for(const row of rows){
    if(row===here||row.level.kind==='roof')continue;
    if(roof&&Math.abs(row.at-here.at)<.3)for(const room of plated(rows,row).filter(rect))out.push(grow(rect(room),half));
    if(row.at<here.at-.3)for(const room of row.rooms.filter(rect))
      if(!openAir(room)&&row.at+roomHeight(room,clearHeight(model))>here.at+.3)out.push(...less(rect(room),covers));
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
