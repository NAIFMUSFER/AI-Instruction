/* Canonical flat roofs. Pure synchronous twin of acs_roof.py; no scene/storage writes. */
import {sha256Hex} from './standards.js';
import {_pyRound} from './viewer.js';
import {openAir} from './room-dimensions.mjs';
import * as SG from './storey-geometry.mjs';

export const EDGES=Object.freeze(['N','S','W','E']);
export const ROOF_ROOM_PREFIX='roof_';
const EPS=1e-6;
// Launch round 4 (L3-16): roof heights less than ROOF_JOIN_M apart are one roof storey (twin of acs_roof.py).
export const ROOF_JOIN_M=.3;
const ROOF_PIECE_M=.15,LEDGE_M=.6;
const dict=value=>value!==null&&typeof value==='object'&&!Array.isArray(value);
const own=(value,key)=>Object.prototype.hasOwnProperty.call(value,key);
const clone=value=>structuredClone(value);
const error=code=>{const failure=new Error(code);failure.code=code;throw failure;};
const round=value=>_pyRound(value,6);
// A cut's place without its float noise, never moved (acs_roof._line).
const line=value=>{const near=round(value);return Math.abs(near-value)<1e-9?near:value;};
const str=value=>value===null||value===undefined?'None':value===true?'True':value===false?'False':String(value);
function number(value){
  if(typeof value==='number')return value;
  if(typeof value==='boolean')return Number(value);
  if(typeof value!=='string')throw new TypeError('not a number');
  // Python float accepts Unicode decimal digits and underscores between digits.
  // This mirrors the pure helper only; canonical geometry admission stays strict.
  const text=value.trim().replace(/\p{Decimal_Number}/gu,character=>{
    const point=character.codePointAt(0);let start=point;
    while(start>0&&/\p{Decimal_Number}/u.test(String.fromCodePoint(start-1)))start--;
    return String((point-start)%10);
  });
  if(!/^[+-]?(?:(?:\d(?:_?\d)*(?:\.(?:\d(?:_?\d)*)?)?|\.\d(?:_?\d)*)(?:[eE][+-]?\d(?:_?\d)*)?|inf(?:inity)?|nan)$/i.test(text))throw new TypeError('not a number');
  return /^[+-]?inf(?:inity)?$/i.test(text)?(text.startsWith('-')?-Infinity:Infinity):Number(text.replaceAll('_',''));
}
function rect(room){
  const r=room?.rect;if(!Array.isArray(r)||r.length!==4)return null;
  try{const values=r.map(number);return values.every(Number.isFinite)&&values[2]>0&&values[3]>0?values:null;}catch(e){return null;}
}
function positiveHeight(value){
  if(value===null||value===undefined)error('ROOF_HEIGHT_NOT_SPECIFIED');
  if(typeof value!=='number'||!Number.isFinite(value)||value<=0)error('ROOF_HEIGHT_INVALID');
  return value;
}
function levelIndex(level){
  const index=level.index;
  if(index===null||index===undefined)error('ROOF_LEVEL_ELEVATION_NOT_SPECIFIED');
  if(!Number.isInteger(index))error('ROOF_LEVEL_ELEVATION_INVALID');
  return index;
}
function elevation(level,floorHeight){
  const index=levelIndex(level),value=own(level,'elevation')?level.elevation:index*floorHeight;
  if(value===null||value===undefined)error('ROOF_LEVEL_ELEVATION_NOT_SPECIFIED');
  if(typeof value!=='number'||!Number.isFinite(value))error('ROOF_LEVEL_ELEVATION_INVALID');
  return value;
}
function edgeSpan(edge,[x,z,w,d]){
  if(edge==='N')return ['x',z,x,x+w];if(edge==='S')return ['x',z+d,x,x+w];
  if(edge==='W')return ['z',x,z,z+d];return ['z',x+w,z,z+d];
}
// Open stretches of an edge, as [start,end] offsets from its start: where no other deck lies beyond
// it. Decks less than ROOF_JOIN_M apart are one roof (a warehouse's zones stand centimetres apart),
// and an edge inside a larger deck has roof on both sides. A courtyard opening or a re-entrant
// corner leaves a stretch with a drop; it gets the facade parapet as a span, so the deck itself is
// never cut into slivers (twin of acs_roof._open_spans).
function openSpans(edge,r,others){
  const [axis,fixed,a0,a1]=edgeSpan(edge,r),along=axis==='x'?0:1,across=1-along,out=edge==='S'||edge==='E'?1:-1,cover=[];
  for(const other of others){
    const [near,far]=[out*(other[across]-fixed),out*(other[across]+other[across+2]-fixed)].sort((p,q)=>p-q),b0=other[along],b1=b0+other[along+2];
    if(near<ROOF_JOIN_M-EPS&&far>EPS&&Math.min(a1,b1)-Math.max(a0,b0)>EPS)cover.push([Math.max(a0,b0),Math.min(a1,b1)]);
  }
  cover.sort((p,q)=>p[0]-q[0]||p[1]-q[1]);
  const spans=[];let at=a0;   // the end of a joint between two decks is no opening
  for(const [c0,c1]of cover){if(c0-at>(at===a0?EPS:ROOF_JOIN_M-EPS))spans.push([round(at-a0),round(c0-a0)]);at=Math.max(at,c1);}
  if(a1-at>EPS)spans.push([round(at-a0),round(a1-a0)]);
  return spans;
}
function sharedLength(edge,r,others){
  const [,,a0,a1]=edgeSpan(edge,r);return a1-a0-openSpans(edge,r,others).reduce((sum,[start,end])=>sum+(end-start),0);
}
// The rooms whose deck adds roof: one that lies in a larger one's, out to a wall's own thickness,
// is roofed by it (acs_roof._one_deck).
function oneDeck(rooms){
  const t=ROOF_PIECE_M+EPS,within=(a,b)=>a[0]>=b[0]-t&&a[1]>=b[1]-t&&a[0]+a[2]<=b[0]+b[2]+t&&a[1]+a[3]<=b[1]+b[3]+t;
  return rooms.filter(([,r],i)=>!rooms.some(([,o],j)=>j!==i&&within(r,o)&&(j<i||!within(o,r))));
}
function compareText(a,b){const aa=Array.from(a),bb=Array.from(b);for(let i=0;i<Math.min(aa.length,bb.length);i++){const delta=aa[i].codePointAt(0)-bb[i].codePointAt(0);if(delta)return delta;}return aa.length-bb.length;}
const caveats=()=>['structure','drainage','waterproofing','roof access','code compliance'];
const disclosure=height=>({schema:'acs.roof/1',source:'system_default',form:'flat',parapet_height_m:height,occupied_floor:false});
export function isRoofLevel(level){return dict(level)&&level.kind==='roof';}
export function hasRoofLevel(model){return (model?.levels||[]).some(isRoofLevel);}
export function autoRoofLevels(model){return (model?.levels||[]).filter(level=>isRoofLevel(level)&&level.auto===true);}
export function addFlatRoofLevel(model,parapetH){
  parapetH??=dict(model)?SG.parapetHeight(model):0;
  try{parapetH=number(parapetH);}catch(e){error('ROOF_PARAPET_HEIGHT_INVALID');}
  if(!(parapetH>=0&&parapetH<=2))error('ROOF_PARAPET_HEIGHT_INVALID');
  if(!dict(model))error('ROOF_MODEL_INVALID');if(hasRoofLevel(model))error('ROOF_LEVEL_EXISTS');
  const out=clone(model),levels=out.levels||[],floors=out.floors||{};
  const occupied=levels.filter(level=>dict(level)&&own(floors,level.template));
  if(!occupied.length)error('ROOF_NO_OCCUPIED_LEVEL');
  const wallH=positiveHeight(out.wall_h),floorHeight=positiveHeight(out.floor_height);
  for(const level of occupied)elevation(level,floorHeight);
  // A court, a light well, a terrace, a balcony or a parking bay is open to the sky; the decks
  // around it carry the parapet on their edges over it. The main roof is the highest storey's
  // that has a room to cover (acs_roof.py).
  const placed=new Map(occupied.map(level=>[level,(floors[level.template].rooms||[]).map(room=>[room,rect(room)]).filter(([,r])=>r!==null)]));
  const indoor=occupied.filter(level=>placed.get(level).some(([room])=>!SG.openToSky(room)));
  if(!indoor.length)error('ROOF_TOP_LEVEL_HAS_NO_ROOMS');
  const top=indoor.reduce((a,b)=>{
    const order=elevation(a,floorHeight)-elevation(b,floorHeight)||levelIndex(a)-levelIndex(b)||compareText(str(a.template??''),str(b.template??''));return order>=0?a:b;
  });
  const roofIndex=Math.max(...levels.filter(dict).map(levelIndex))+1;
  const over=occupied.filter(level=>elevation(level,floorHeight)>elevation(top,floorHeight)+EPS).flatMap(level=>placed.get(level).map(([,r])=>r));
  let topRooms=placed.get(top).filter(([room])=>!SG.openToSky(room)).flatMap(([room,r])=>openPieces(r,over).map(piece=>[room,piece]));
  if(!topRooms.length)error('ROOF_TOP_LEVEL_HAS_NO_ROOMS');
  const slab=SG.slabThickness(out);
  const topWall=Math.max(...topRooms.map(([room])=>positiveHeight(own(room,'wall_h')?room.wall_h:wallH)));
  const lowRooms=wellBelow(topRooms,wallH,topWall);topRooms=topRooms.filter(([room])=>!lowRooms.has(room));
  const roofElevation=round(elevation(top,floorHeight)+SG.deckRise(topWall,wallH,floorHeight,slab));
  let template='roof',n=2;while(own(floors,template))template='roof_'+n++;
  // Launch test 2026-12-02 (W-4): a room of a lower storey that no room above covers gets its
  // own deck on its own walls, under the top storey's floor too (a guard house, a one-storey
  // wing), one roof level per height, numbered in height order after every storey (twin of acs_roof.py);
  // heights less than ROOF_JOIN_M apart are one roof level, at the highest (roofGroups).
  const lower=uncovered(occupied,floors,top,wallH,floorHeight,slab);
  // One storey: the guard house and the offices at their own height, not under the hall's roof.
  for(const [room,r]of lowRooms){
    const at=round(elevation(top,floorHeight)+heightOf(room,wallH)+slab);
    if(!lower.has(at))lower.set(at,[]);lower.get(at).push([room,r]);
  }
  const groups=roofGroups(roofElevation,lower),mainAt=groups.findIndex(group=>group[2]);
  const roofElevationJoined=groups[mainAt][0];
  const deckRooms=oneDeck(topRooms.concat(groups[mainAt][1]));
  const rects=deckRooms.map(([,r])=>r),used=new Set();
  let [roofRooms,gaps,parapetM]=decks(deckRooms,parapetH,used,standing(occupied,floors,roofElevationJoined,wallH,floorHeight));
  const first=roofIndex,mainIndex=first+mainAt;
  floors[template]={rooms:roofRooms};
  const roofLevels=[{index:mainIndex,template,kind:'roof',auto:true,name:'السطح',elevation:roofElevationJoined}],extra=[];
  groups.forEach(([height,under,main],position)=>{
    if(main)return;const rows=oneDeck(under);
    let k=2;while(own(floors,'roof_'+k))k++;const name='roof_'+k,index=first+position;
    const [rooms,moreGaps,moreM]=decks(rows,parapetH,used,standing(occupied,floors,height,wallH,floorHeight));
    floors[name]={rooms};roofLevels.push({index,template:name,kind:'roof',auto:true,name:'السطح',elevation:height});gaps=gaps.concat(moreGaps);
    extra.push({level_index:index,template:name,elevation_m:height,deck_area_m2:round(rows.reduce((sum,[,r])=>sum+r[2]*r[3],0)),parapet_length_m:round(parapetH>0?moreM:0)});
  });
  levels.push(...roofLevels.sort((a,b)=>a.index-b.index));out.levels=levels;out.floors=floors;
  const report={schema:'acs.roof/1',form:'flat',source:'system_default',level_index:mainIndex,template,elevation_m:roofElevationJoined,parapet_height_m:parapetH,parapet_length_m:round(parapetH>0?parapetM:0),deck_area_m2:round(rects.reduce((sum,r)=>sum+r[2]*r[3],0)),parapet_gaps:gaps,occupied_floor:false,not_verified:caveats()};
  if(extra.length)report.lower_roofs=extra;
  return [out,report];
}
const overlaps=(a,b)=>Math.min(a[0]+a[2],b[0]+b[2])-Math.max(a[0],b[0])>EPS&&Math.min(a[1]+a[3],b[1]+b[3])-Math.max(a[1],b[1])>EPS;
const heightOf=(room,wallH)=>positiveHeight(own(room,'wall_h')?room.wall_h:wallH);
// Within a taller room of its own storey, whose roof is over it (acs_roof._under_taller).
const underTaller=(room,r,rooms,wallH)=>rooms.some(([other,o])=>other!==room&&o!==null&&overlaps(r,o)&&heightOf(other,wallH)>heightOf(room,wallH)+ROOF_JOIN_M);
// The top storey's indoor rooms whose walls end far below its highest ones (acs_roof._well_below).
function wellBelow(rooms,wallH,topWall){
  return new Map(rooms.filter(([room,r])=>{
    const height=heightOf(room,wallH);
    return height>=SG.COUNTER_M&&height<=topWall-SG.LOWER_ROOM_M+EPS&&!openAir(room)&&!underTaller(room,r,rooms,wallH);
  }));
}
function uncovered(occupied,floors,top,wallH,floorHeight,slab){
  const rows=occupied.map(level=>[level,elevation(level,floorHeight),(floors[level.template].rooms||[]).map(room=>[room,rect(room)])]);
  rows.sort((a,b)=>a[1]-b[1]||levelIndex(a[0])-levelIndex(b[0])||compareText(str(a[0].template??''),str(b[0].template??'')));
  const out=new Map(),topHeight=elevation(top,floorHeight);
  for(const [level,height,rooms]of rows){
    if(level===top||height>=topHeight-EPS)continue;
    const above=rows.filter(row=>row[1]>height+EPS).flatMap(row=>row[2].map(([,r])=>r)).filter(r=>r!==null);
    const storey=Math.min(floorHeight,...rows.filter(row=>row[1]>height+EPS).map(row=>row[1]-height));
    for(const [room,r]of rooms){
      if(r===null||SG.isCourt(room)||underTaller(room,r,rooms,wallH))continue;
      const pieces=openPieces(r,above);if(!pieces.length||(pieces[0]!==r&&openAir(room)))continue;
      // The next storey's floor, or on its own walls (SG.deckRise). A hall that rises past that
      // floor is as high as the building's own storey, with the reserve over its clear height.
      const tall=heightOf(room,wallH),at=round(height+SG.deckRise(tall,wallH,tall>storey?floorHeight:storey,slab));
      // Under the top storey's floor: an indoor room above ground only (acs_roof.py).
      if(at<=topHeight+EPS&&(openAir(room)||height<-EPS||levelIndex(level)<0))continue;
      if(!out.has(at))out.set(at,[]);out.get(at).push(...pieces.map(piece=>[room,piece]));
    }
  }
  return out;
}
// The rectangles of a room that no room above covers: itself when none does (twin of
// acs_roof._open_pieces). Cut in rows and in columns, and the better cut kept.
function openPieces(r,above){
  const x0=r[0],z0=r[1],x1=r[0]+r[2],z1=r[1]+r[3];
  const cover=above.filter(o=>overlaps(r,o)).map(o=>[Math.max(x0,o[0]),Math.max(z0,o[1]),Math.min(x1,o[0]+o[2]),Math.min(z1,o[1]+o[3])]);
  if(!cover.length)return [r];
  const cuts=values=>[...new Set(values.map(line))].sort((a,b)=>a-b);
  const xs=cuts([x0,x1].concat(cover.flatMap(c=>[c[0],c[2]]))),zs=cuts([z0,z1].concat(cover.flatMap(c=>[c[1],c[3]])));
  const covered=(x,z)=>cover.some(c=>c[0]<x&&x<c[2]&&c[1]<z&&z<c[3]);let best=null;
  for(const swap of [false,true]){
    const [us,vs]=swap?[zs,xs]:[xs,zs],strips=[];
    for(let j=0;j<vs.length-1;j++){
      const v=(vs[j]+vs[j+1])/2;let i=0;
      while(i<us.length-1){
        const start=i;
        while(i<us.length-1){const u=(us[i]+us[i+1])/2;if(swap?covered(v,u):covered(u,v))break;i++;}
        if(i===start){i++;continue;}
        const same=strips.find(s=>s[0]===start&&s[1]===i&&s[3]===j);
        if(same)same[3]=j+1;else strips.push([start,i,j,j+1]);
      }
    }
    const kept=[];let lost=0;
    for(const [a,b,c,d]of strips){
      const u=us[a],v=vs[c],w=line(us[b]-us[a]),h=line(vs[d]-vs[c]);
      if(Math.min(w,h)<ROOF_PIECE_M-EPS)lost+=w*h;else kept.push(swap?[v,u,h,w]:[u,v,w,h]);
    }
    lost=round(lost);
    if(!best||lost<best.lost||(lost===best.lost&&kept.length<best.kept.length))best={lost,kept};
  }
  return best.kept;
}
// [[elevation, [[room, rect]], holds the main roof]] in height order: the main roof's height and
// the lower rooms' deck heights, joined where two are less than ROOF_JOIN_M apart, each at the
// highest of its heights (twin of acs_roof._roof_groups).
function roofGroups(roofElevation,lower){
  const groups=[];
  for(const height of [...new Set([...lower.keys(),roofElevation])].sort((a,b)=>a-b)){
    const last=groups.at(-1);
    if(last&&height-last.at(-1)<ROOF_JOIN_M-EPS)last.push(height);else groups.push([height]);
  }
  return groups.map(group=>[round(Math.max(...group)),group.flatMap(height=>lower.get(height)||[]),group.includes(roofElevation)]);
}
// The indoor rooms whose walls pass a low roof: its edge along them carries no parapet (acs_roof._standing).
function standing(occupied,floors,at,wallH,floorHeight){
  const out=[];
  for(const level of occupied){
    const base=elevation(level,floorHeight);
    for(const room of floors[level.template].rooms||[]){
      const r=dict(room)?rect(room):null;if(r===null||openAir(room)||base>at+ROOF_JOIN_M)continue;
      if(base+positiveHeight(own(room,'wall_h')?room.wall_h:wallH)>at+ROOF_JOIN_M)out.push(r);
    }
  }
  return out;
}
function decks(rooms,parapetH,used,beside=[]){
  const rects=rooms.map(([,r])=>r),roofRooms=[],gaps=[];let parapetM=0;
  const wide=rects.filter(r=>Math.min(r[2],r[3])>=LEDGE_M-EPS);
  for(const [room,r]of rooms){
    const others=rects.filter(other=>other!==r).concat(beside),walls=[],roomGaps=[],spans=[];
    // A narrow strip on its own is a ledge along the wall above: no parapet (acs_roof.LEDGE_M).
    const ledge=Math.min(r[2],r[3])<LEDGE_M-EPS&&!EDGES.some(edge=>sharedLength(edge,r,wide)>EPS);
    for(const edge of ledge?[]:EDGES){const [,,a0,a1]=edgeSpan(edge,r),length=a1-a0;
      const shared=sharedLength(edge,r,others);
      if(shared<=EPS){walls.push(edge);parapetM+=length;}
      else if(shared<length-EPS){
        // Only the open stretches carry the parapet, as spans; an open deck still discloses the gap.
        if(parapetH>0)for(const [start,end]of openSpans(edge,r,others)){spans.push({edge,start_m:start,end_m:end});parapetM+=end-start;}
        else gaps.push({room_id:room.id??null,edge,open_length_m:round(length-shared)});
      }
    }
    let base=ROOF_ROOM_PREFIX+str(room.id||'deck');
    if(Array.from(base).length>160)base=Array.from(base).slice(0,139).join('')+'_'+sha256Hex(base).slice(0,20);
    let id=base,k=2;while(used.has(id)){const suffix='_'+k++;id=Array.from(base).slice(0,160-suffix.length).join('')+suffix;}used.add(id);
    const roofRoom={id,name:'سطح',role:'roof_deck',auto:true,rect:r.slice(),walls:parapetH>0&&!ledge?walls:'none',doors:[],windows:[],points:[],roof_provenance:{source:'system_default',source_room_id:room.id??null,parapet_gaps:parapetH>0?roomGaps:[]}};
    if(parapetH>0)roofRoom.wall_h=parapetH;
    if(parapetH>0&&spans.length)roofRoom.parapet_spans=spans;
    roofRooms.push(roofRoom);
  }
  return [roofRooms,gaps,parapetM];
}
export function withDefaultRoof(model,parapetH){
  if(!dict(model))return [model,null,'ROOF_MODEL_INVALID'];if(hasRoofLevel(model))return [model,null,'ROOF_LEVEL_EXISTS'];
  let out,report;try{[out,report]=addFlatRoofLevel(model,parapetH);}catch(e){if(e.code?.startsWith('ROOF_'))return [model,null,e.code];throw e;}
  out.meta={...(dict(out.meta)?out.meta:{}),acs_roof:disclosure(report.parapet_height_m)};return [out,report,null];
}
function parapetOf(model){
  for(const level of autoRoofLevels(model))for(const room of model.floors?.[level.template]?.rooms||[]){
    if(dict(room)&&room.wall_h!==null&&room.wall_h!==undefined){try{return number(room.wall_h);}catch(e){break;}}
    if(dict(room)&&room.walls==='none')return 0;
  }return SG.parapetHeight(model);
}
export function isAutoRoofTemplate(model,template){return autoRoofLevels(model).some(level=>level.template===template);}
export function roofRemovedByUser(model){return dict(model?.meta)&&dict(model.meta.acs_roof)&&model.meta.acs_roof.removed_by_user===true;}
export function markRoofRemoved(model){const out=clone(model);out.meta={...(dict(out.meta)?out.meta:{}),acs_roof:{schema:'acs.roof/1',source:'user',removed_by_user:true}};return out;}
function stripAutoLevels(out,previous){
  const templates=new Set(previous.map(level=>level.template));out.levels=(out.levels||[]).filter(level=>!(isRoofLevel(level)&&level.auto===true));
  const floors=dict(out.floors)?out.floors:{},stillUsed=new Set(out.levels.filter(dict).map(level=>level.template));
  for(const template of templates)if(!stillUsed.has(template))delete floors[template];out.floors=floors;
}
export function carryAutoRoof(beforeModel,candidate){
  if(roofRemovedByUser(beforeModel)&&dict(candidate)){if(hasRoofLevel(candidate))error('ROOF_PREFERENCE_CONFLICT');return markRoofRemoved(candidate);}
  const previous=autoRoofLevels(beforeModel);if(!previous.length||!dict(candidate))return candidate;
  const height=parapetOf(beforeModel);let out=clone(candidate);
  // An edit in steps carries the roof after each one: the candidate's own automatic roofs go too.
  stripAutoLevels(out,[...previous,...autoRoofLevels(candidate)]);
  const meta={...(dict(out.meta)?out.meta:{})};delete meta.acs_roof;
  if(!hasRoofLevel(out)){
    try{[out]=addFlatRoofLevel(out,height);meta.acs_roof=disclosure(height);}
    catch(e){if(!e.code?.startsWith('ROOF_'))throw e;meta.acs_roof={schema:'acs.roof/1',source:'system_default',omitted:e.code};}
  }
  if(Object.keys(meta).length||dict(candidate.meta))out.meta=meta;return out;
}
export function removeAutoRoof(model){const previous=autoRoofLevels(model);if(!previous.length)error('ROOF_NOT_AUTOMATIC');const out=clone(model);stripAutoLevels(out,previous);return markRoofRemoved(out);}
export function restoreDefaultRoof(model,parapetH){
  if(hasRoofLevel(model))error('ROOF_LEVEL_EXISTS');const base=clone(model);if(dict(base.meta))delete base.meta.acs_roof;
  const [out,,reason]=withDefaultRoof(base,parapetH);if(reason)error(reason);return out;
}
export function roofDisclosure(model,level){
  if(!isRoofLevel(level))return null;const rooms=model?.floors?.[level.template]?.rooms||[],gaps=[];let complete=!!rooms.length;
  for(const room of rooms){const provenance=dict(room)?room.roof_provenance:null;if(!dict(provenance)||provenance.source!=='system_default'){complete=false;continue;}
    const declared=provenance.parapet_gaps;if(!Array.isArray(declared)){complete=false;continue;}
    for(const gap of declared){const length=dict(gap)?gap.open_length_m:null;if(!dict(gap)||!EDGES.includes(gap.edge)||typeof length!=='number'||!Number.isFinite(length)||length<=0){complete=false;continue;}
      gaps.push({room_id:room.id??null,source_room_id:provenance.source_room_id??null,edge:gap.edge,open_length_m:length});}
  }
  return {source:level.auto===true?'system_default':'declared',parapet_gaps:gaps,gap_coverage:complete?'DECLARED_AUTO_ROOF_EDGES':'NOT_VERIFIED',not_verified:caveats()};
}
