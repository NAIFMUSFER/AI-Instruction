/* Canonical U-return stairs. Pure synchronous twin of acs_stairs.py; no DOM,
   renderer, storage, authentication or provider dependencies. Metres; object
   local +X rotates toward +Z. Geometry never certifies safe traversal or codes. */
const STAIR_EPS=1e-6;
const stairDict=v=>v!==null&&typeof v==='object'&&!Array.isArray(v);
const stairNumber=v=>typeof v==='number'&&Number.isFinite(v);
const stairClone=v=>structuredClone(v);
function stairError(code){const error=new Error(code);error.code=code;throw error;}
// The established Python-round and SHA algorithms are private here to keep the
// compiler dependency leaf acyclic. Exact Python/JS parity covers their results.
function stairRound(x){
  if(Math.abs(x)>=1e21)return x;
  const neg=x<0,s=Math.abs(x).toFixed(20),dot=s.indexOf('.'),fp=s.slice(dot+1);
  let n=parseInt(s.slice(0,dot)+fp.slice(0,6),10);const rest=fp.slice(6),first=rest.charCodeAt(0)-48;
  if(first>5||(first===5&&(/[1-9]/.test(rest.slice(1))||n%2===1)))n++;
  return (neg?-n:n)/1e6;
}
function stairId(value){const text=String(value),points=Array.from(text);return points.length<=160?text:points.slice(0,139).join('')+'_'+stairHash(text).slice(0,20);}
function stairShapeValid(model){
  if(!stairDict(model)||!stairDict(model.floors)||!Array.isArray(model.levels)||(Object.hasOwn(model,'meta')&&!stairDict(model.meta)))return false;
  for(const floor of Object.values(model.floors)){
    if(!stairDict(floor)||!Array.isArray(floor.rooms))return false;
    for(const room of floor.rooms)if(!stairDict(room)||(Object.hasOwn(room,'objects')&&(!Array.isArray(room.objects)||room.objects.some(obj=>!stairDict(obj)))))return false;
  }
  return model.levels.every(stairDict);
}
// What a room's role calls a stair or a lift, and an element's words a lift: the twins of
// acs_geometry_contract (stair_room, lift_room, lift_thing), compared in test_plain_facts.py.
function coreWord(room){
  const words=String(room?.role??'').trim().toLowerCase().replace(/[- ]/g,'_').split('_').filter(w=>w&&!/^\d+$/.test(w));
  while(words.length>1&&['core','shaft','room'].includes(words.at(-1)))words.pop();
  return words.at(-1)||'';
}
const stairRoom=room=>['stairs','stair','staircase','stairwell'].includes(coreWord(room));
const liftRoom=room=>['elevator','lift'].includes(coreWord(room));
// The twins of acs_core_align.same_place (PLACE_TOL_M) and of its cores for the U stair: the stair
// rooms of two storeys in one place are one stair, whatever ids are written on them.
const PLACE_TOL_M=.1;
const stairRect=r=>Array.isArray(r)&&r.length===4&&r.every(stairNumber)&&r[2]>0&&r[3]>0;
const samePlace=(a,b)=>a.every((v,i)=>Math.abs(v-b[i])<=PLACE_TOL_M+1e-9);
function stairAbove(model,room,level){
  const found=stairRect(room.rect)?stairCores(model,level).filter(r=>stairRect(r.rect)&&samePlace(room.rect,r.rect)):[];
  return found.length===1?found[0]:null;
}
// How far two rooms of one stair stand apart: its arrival strip may miss the other's wall by that.
const stairApart=(a,b)=>STAIR_EPS+Math.max(...a.rect.map((v,i)=>Math.abs(v-b.rect[i])));
const liftThing=words=>/(?<![a-z])(?:elevator|lift)|مصعد/.test(words);
function stairObject(obj){return stairDict(obj)&&['stair','درج','سلم'].some(word=>String(obj.kind||obj.name||'').toLowerCase().includes(word));}
function validateStairForms(model){
  for(const floor of Object.values(model.floors))for(const room of floor.rooms)for(const obj of room.objects||[])if(stairObject(obj)&&Object.hasOwn(obj,'form')&&obj.form!=='u_return')stairError('STAIR_FORM_UNSUPPORTED');
}
function stairElevation(level,model){
  if(!Number.isInteger(level.index))stairError('STAIR_LEVEL_INVALID');
  const v=Object.hasOwn(level,'elevation')?level.elevation:stairNumber(model.floor_height)?level.index*model.floor_height:null;
  if(!stairNumber(v))stairError('STAIR_ELEVATION_NOT_SPECIFIED');return v;
}
function stairLevels(model){
  const raw=model.levels;if(!Array.isArray(raw)||raw.length>64)stairError('STAIR_LEVEL_INVALID');
  const seen=new Set(),levels=[];
  for(const level of raw){
    if(!stairDict(level)||typeof level.template!=='string'||!Number.isSafeInteger(level.index)||!Object.hasOwn(model.floors||{},level.template)||seen.has(level.index))stairError('STAIR_LEVEL_INVALID');
    seen.add(level.index);if(level.kind!=='roof')levels.push([level,stairElevation(level,model)]);
  }
  levels.sort((a,b)=>a[1]-b[1]||a[0].index-b[0].index);
  for(let i=1;i<levels.length;i++)if(Math.abs(levels[i-1][1]-levels[i][1])<STAIR_EPS)stairError('STAIR_LEVEL_ELEVATION_AMBIGUOUS');
  return levels;
}
function resolveStairGeometry(obj){
  if(!stairDict(obj)||obj.kind!=='stairs'||obj.form!=='u_return')stairError('STAIR_FORM_UNSUPPORTED');
  if(typeof obj.id!=='string'||!obj.id.trim()||Array.from(obj.id).length>160)stairError('STAIR_ID_NOT_SPECIFIED');
  const s=obj.stair;if(!stairDict(s)||s.schema!=='acs.stair/1')stairError('STAIR_GEOMETRY_NOT_SPECIFIED');
  const fields=['flight_width_m','gap_m','tread_m','entry_landing_m','mid_landing_m','landing_thickness_m'];
  if(fields.some(k=>!stairNumber(s[k])||s[k]<=0))stairError('STAIR_GEOMETRY_INVALID');
  if(['x','y','z','w','d','h','rot'].some(k=>!stairNumber(obj[k])))stairError('STAIR_GEOMETRY_NOT_SPECIFIED');
  if(obj.rot%90!==0)stairError('STAIR_ROTATION_UNSUPPORTED');
  const n=s.risers_per_flight;if(!Number.isInteger(n)||n<2||n>32)stairError('STAIR_RISER_COUNT_INVALID');
  if(obj.count!==1||obj.dir!=='x'||obj.pitch!==1)stairError('STAIR_REPETITION_UNSUPPORTED');
  if(['source_level_index','target_level_index'].some(k=>!Number.isInteger(s[k]))||['source_elevation_m','target_elevation_m'].some(k=>!stairNumber(s[k])))stairError('STAIR_CONNECTION_NOT_SPECIFIED');
  const h=s.target_elevation_m-s.source_elevation_m,[fw,gap,tread,entry,mid,thick]=fields.map(k=>s[k]),w=2*fw+gap,d=entry+(n-1)*tread+mid;
  if(h<=0||obj.y!==0||h/2<thick||[[obj.h,h],[obj.w,w],[obj.d,d]].some(([a,b])=>Math.abs(a-b)>STAIR_EPS))stairError('STAIR_DIMENSION_MISMATCH');
  const rise=h/(2*n),start=-d/2+entry,run=(n-1)*tread,components=[];
  for(const flight of [1,2])for(let i=1;i<n;i++){
    const top=flight===1?i*rise:h/2+i*rise,z=flight===1?start+(i-.5)*tread:start+run-(i-.5)*tread;
    components.push({id:'f'+flight+'_t'+String(i).padStart(2,'0'),role:'tread',center:[flight===1?-(fw+gap)/2:(fw+gap)/2,top-rise/2,z].map(stairRound),size:[fw,rise,tread].map(stairRound)});
  }
  components.push({id:'mid_landing',role:'mid_landing',center:[0,stairRound(h/2-thick/2),stairRound(d/2-mid/2)],size:[w,thick,mid].map(stairRound)});
  return {components,opening:[-w/2,start,w,d-entry].map(stairRound),arrival:[-w/2,-d/2,w,entry].map(stairRound)};
}
function stairWorldRect(rect,obj,room){
  const [x,z,w,d]=rect,turns=((obj.rot/90)%4+4)%4;
  const points=[[x,z],[x+w,z],[x+w,z+d],[x,z+d]].map(([a,b])=>[[a,b],[-b,a],[-a,-b],[b,-a]][turns]);
  const xs=points.map(p=>p[0]+room.rect[0]+obj.x),zs=points.map(p=>p[1]+room.rect[1]+obj.z);
  return [Math.min(...xs),Math.min(...zs),Math.max(...xs)-Math.min(...xs),Math.max(...zs)-Math.min(...zs)].map(stairRound);
}
function hasUStairs(model){
  return Object.values(model?.floors||{}).some(floor=>Array.isArray(floor?.rooms)&&floor.rooms.some(room=>Array.isArray(room?.objects)&&room.objects.some(obj=>obj?.form==='u_return')));
}
function hasStairForms(model){
  if(!stairDict(model?.floors))return false;
  return Object.values(model.floors).some(floor=>Array.isArray(floor?.rooms)&&floor.rooms.some(room=>Array.isArray(room?.objects)&&room.objects.some(obj=>stairDict(obj)&&(obj.form==='u_return'||(stairObject(obj)&&Object.hasOwn(obj,'form'))))));
}
function stairEntryMatches(room,arrival,rotation,wall,slack){
  const doors=room.doors||[];if(doors.length!==1||!stairDict(doors[0]))return false;
  const door=doors[0],edge=['N','E','S','W'][((rotation/90)%4+4)%4];
  if(door.edge!==edge||!stairNumber(door.offset)||!stairNumber(door.width)||door.width<=0)return false;
  const [x,z,w,d]=room.rect,[ax,az,aw,ad]=arrival;
  const fixed={N:[az,z+wall/2],S:[az+ad,z+d-wall/2],E:[ax+aw,x+w-wall/2],W:[ax,x+wall/2]}[edge];
  if(Math.abs(fixed[0]-fixed[1])>slack)return false;
  const center=(['N','S'].includes(edge)?x:z)+door.offset,[a0,a1]=['N','S'].includes(edge)?[ax,ax+aw]:[az,az+ad];
  return center-door.width/2>=a0-slack&&center+door.width/2<=a1+slack;
}
function stairConnections(model){
  if(!stairShapeValid(model))stairError('STAIR_MODEL_INVALID');
  validateStairForms(model);
  if(!hasUStairs(model))return [];
  templateScopeAliases(model);
  for(const level of model.levels||[])if(stairDict(level)&&level.kind==='roof'){
    const floor=model.floors?.[level.template]||{};
    if((floor.rooms||[]).some(room=>(room.objects||[]).some(obj=>stairDict(obj)&&obj.form==='u_return')))stairError('STAIR_ROOF_ACCESS_UNSUPPORTED');
  }
  const levels=stairLevels(model),byIndex=new Map(levels.map(row=>[row[0].index,row])),out=[];
  for(const [position,[level,elev]]of levels.entries())for(const room of model.floors[level.template].rooms||[])for(const obj of room.objects||[]){
    if(!stairDict(obj)||obj.form!=='u_return')continue;
    const geometry=resolveStairGeometry(obj),s=obj.stair,target=byIndex.get(s.target_level_index);
    if(s.source_level_index!==level.index||Math.abs(s.source_elevation_m-elev)>STAIR_EPS||!target||Math.abs(target[1]-s.target_elevation_m)>STAIR_EPS||position+1>=levels.length||levels[position+1][0].index!==target[0].index)stairError('STAIR_CONNECTION_STALE');
    const upper=stairAbove(model,room,target[0]);
    if(!upper)stairError('STAIR_CORE_ALIGNMENT_CHANGED');
    const rc=room.rect,wall=model.wall_t;
    if(!Array.isArray(rc)||rc.length!==4||rc.some(v=>!stairNumber(v))||!stairNumber(wall)||wall<=0)stairError('STAIR_CORE_DIMENSION_NOT_SPECIFIED');
    const box=stairWorldRect([-obj.w/2,-obj.d/2,obj.w,obj.d],obj,room);
    if(box[0]<rc[0]+wall/2-STAIR_EPS||box[1]<rc[1]+wall/2-STAIR_EPS||box[0]+box[2]>rc[0]+rc[2]-wall/2+STAIR_EPS||box[1]+box[3]>rc[1]+rc[3]-wall/2+STAIR_EPS)stairError('STAIR_CORE_TOO_SMALL');
    const arrival=stairWorldRect(geometry.arrival,obj,room);
    if(![room,upper].every(r=>stairEntryMatches(r,arrival,obj.rot,wall,stairApart(room,r))))stairError('STAIR_ENTRY_CHANGED');
    out.push({source_level_index:level.index,target_level_index:target[0].index,room_id:room.id??null,target_room_id:upper.id??null,core_id:room.core_id??null,source_object_id:obj.id??null,object:obj,opening:stairWorldRect(geometry.opening,obj,room),arrival});
  }
  return out;
}
function stairCores(model,level){return (model.floors[level.template].rooms||[]).filter(stairRoom);}
function stairRoomMappingsEqual(a,b){
  return Array.isArray(b)&&a.length===b.length&&a.every((row,i)=>stairDict(b[i])&&Object.keys(b[i]).length===2&&Object.hasOwn(b[i],'id')&&Object.hasOwn(b[i],'role')&&row.id===b[i].id&&row.role===b[i].role);
}
function templateScopeAliases(model){
  const result={},levels=model.levels||[],floors=model.floors||{};
  for(const level of levels){
    if(!stairDict(level)||(!Object.hasOwn(level,'stair_source_template')&&!Object.hasOwn(level,'stair_template_instance')))continue;
    const source=level.stair_source_template,template=level.template,record=level.stair_template_instance;
    if(typeof source!=='string'||!source.trim()||Array.from(source).length>160||!Object.hasOwn(floors,source)||typeof template!=='string'||!Object.hasOwn(floors,template)||source===template||!stairDict(record)||record.schema!=='acs.stair-template-instance/1'||record.source_template!==source||record.template!==template||!Number.isInteger(record.level_index)||record.level_index!==level.index||levels.filter(l=>stairDict(l)&&l.template===template).length!==1||!levels.some(l=>stairDict(l)&&l.template===source&&!Object.hasOwn(l,'stair_source_template')))stairError('STAIR_TEMPLATE_SCOPE_INVALID');
    const mapping=key=>(floors[key].rooms||[]).map(room=>({id:room.id??null,role:room.role??null}));
    const original=mapping(source),variant=mapping(template);
    if(!original.length||original.some(row=>typeof row.id!=='string'||!row.id.trim()||Array.from(row.id).length>160)||new Set(original.map(row=>row.id)).size!==original.length||!stairRoomMappingsEqual(original,variant)||!stairRoomMappingsEqual(original,record.room_mapping))stairError('STAIR_TEMPLATE_SCOPE_CHANGED');
    if(!Object.hasOwn(result,template))Object.defineProperty(result,template,{value:new Set(),enumerable:true});result[template].add(source);
  }
  return result;
}
function validateStairReport(model){
  const meta=model?.meta;if(!stairDict(meta)||!Object.hasOwn(meta,'acs_stairs'))return;
  const report=meta.acs_stairs,connections=stairConnections(model);
  if(connections.some(c=>Object.hasOwn(c.object,'stair_provenance')&&!stairDict(c.object.stair_provenance)))stairError('STAIR_PROVENANCE_INVALID');
  const generated=connections.filter(c=>c.object.stair_provenance?.source==='system_default').length;
  if(!stairDict(report)||report.schema!=='acs.stairs/1'||report.source!=='system_default'||report.physical_traversal!=='NOT_VERIFIED'||!Number.isInteger(report.generated_connections)||report.generated_connections!==generated||!Array.isArray(report.unsupported))stairError('STAIR_REPORT_INVALID');
}
// Prospective default-authoring limits, not limits on imported canonical models.
const STAIR_MAX_CONNECTIONS=128,STAIR_MAX_ROOM_INSTANCES=512,STAIR_MAX_BYTES=600000,STAIR_MAX_NODES=30000;
function stairStringBytes(value){
  // Exact UTF8 JSON string cost, without allocating a whole-model JSON string.
  let bytes=2;
  for(let i=0;i<value.length;i++){
    const c=value.charCodeAt(i);
    if(c===34||c===92||[8,9,10,12,13].includes(c))bytes+=2;
    else if(c<32)bytes+=6;
    else if(c<128)bytes++;
    else if(c<2048)bytes+=2;
    else if(c>=0xD800&&c<=0xDBFF){
      const low=value.charCodeAt(++i);if(!(low>=0xDC00&&low<=0xDFFF))throw new Error('STAIR_RESOURCE_LIMIT');bytes+=4;
    }else if(c>=0xDC00&&c<=0xDFFF)throw new Error('STAIR_RESOURCE_LIMIT');
    else bytes+=3;
  }
  return bytes;
}
function stairResourceLimited(model,levels){
  const physicalRooms=levels.reduce((sum,[level])=>sum+model.floors[level.template].rooms.length,0);
  const cores=model.floors[levels[0][0].template].rooms.filter(stairRoom).length;
  const prospective=cores*(levels.length-1);if(prospective===0)return false;
  if(physicalRooms>STAIR_MAX_ROOM_INSTANCES||prospective>STAIR_MAX_CONNECTIONS)return true;
  let nodes=0,textSize=0;const stack=[[model,0]];
  const textFits=text=>{for(const _ of text){textSize++;if(textSize>STAIR_MAX_BYTES)return false;}return true;};
  while(stack.length){
    const [value,depth]=stack.pop();nodes++;
    if(nodes>STAIR_MAX_NODES||depth>32)return true;
    if(stairDict(value)||Array.isArray(value)){
      const values=Object.values(value);if(nodes+stack.length+values.length>STAIR_MAX_NODES)return true;
      if(stairDict(value))for(const key of Object.keys(value))if(!textFits(key))return true;
      for(const child of values)stack.push([child,depth+1]);
    }else if(typeof value==='string'){if(!textFits(value))return true;}
    else if(typeof value==='number'){if(!stairNumber(value)||Math.abs(value)>Number.MAX_SAFE_INTEGER)return true;}
    else if(value!==null&&typeof value!=='boolean')return true;
  }
  const weights=new Map();
  const weight=value=>{
    if(stairDict(value)){
      const entries=Object.entries(value);let size=2+Math.max(0,entries.length-1),count=1;
      for(const [key,child]of entries){const [b,n]=weight(child);size+=stairStringBytes(key)+1+b;count+=n;}
      const result=[size,count];weights.set(value,result);return result;
    }
    if(Array.isArray(value)){
      let size=2+Math.max(0,value.length-1),count=1;for(const child of value){const [b,n]=weight(child);size+=b;count+=n;}
      const result=[size,count];weights.set(value,result);return result;
    }
    if(value===null)return [4,1];if(typeof value==='boolean')return [value?4:5,1];
    if(typeof value==='number')return [32,1];return [stairStringBytes(value),1];
  };
  let size;try{[size,nodes]=weight(model);}catch(error){return true;}
  const counts=new Map();for(const [level]of levels)counts.set(level.template,(counts.get(level.template)||0)+1);
  const preserve=new Set(model.levels.filter(level=>level.kind==='roof').map(level=>level.template));
  for(const [template,count]of counts){
    const extra=Math.max(0,count-(preserve.has(template)?0:1));if(!extra)continue;
    const [bytes,floorNodes]=weights.get(model.floors[template]);size+=extra*(2*bytes+2048);nodes+=extra*(2*floorNodes+32);
  }
  size+=prospective*4096+2048;nodes+=prospective*96+64;
  return size>STAIR_MAX_BYTES||nodes>STAIR_MAX_NODES;
}

// The default stair's dimensions: the twin of acs_stairs._default_profiles with
// the values of acs_drafting_standards (STAIR, STAIR_COMFORT, comfortable_stair).
const STAIR_RESIDENTIAL_WORDS=new Set(['residential','residence','residences','villa','villas','apartment','apartments',
  'flat','flats','house','houses','townhouse','townhouses','home','homes','dwelling','dwellings',
  'سكني','سكنية','فيلا','شقة','شقق','عمارة','منزل','بيت']);
const STAIR_DEFAULT={dwelling:{comfortRiser:.17,comfortWidth:1.0,riserMax:.196,treadMin:.254,widthMin:.914},
  general:{comfortRiser:.178,comfortWidth:1.2,riserMax:.178,treadMin:.279,widthMin:1.118}};
const STAIR_CODE_MIN_ENTRY=.85;   // acs_stairs.CODE_MIN_ENTRY_M
// A stair several dwellings share: acs_drafting_standards.APARTMENT_TYPE_WORDS and MAIN_STAIR_WIDTH_MIN_M.
const STAIR_APARTMENT_WORDS=new Set(['apartment','apartments','flat','flats','شقة','شقق','عمارة','عمائر']),STAIR_SHARED_WIDTH=1.2;
const stairTypeNames=(kind,words)=>(String(kind??'').toLowerCase().match(/\p{L}+/gu)||[]).some(word=>words.has(word));
const stairBuildingType=model=>stairDict(model.meta)&&Object.hasOwn(model.meta,'type')?model.meta.type:'residential';
// The twin of acs_stairs.serves_several_dwellings.
function stairServesSeveral(model,room){
  const kind=stairBuildingType(model),unit=r=>stairDict(r)&&typeof r.unit_id==='string'&&r.unit_id;
  if(!stairTypeNames(kind,STAIR_RESIDENTIAL_WORDS)||unit(room))return false;
  const used=new Set(model.levels.filter(l=>l.kind!=='roof').map(l=>l.template));
  const units=new Set(Object.entries(model.floors).filter(([key])=>used.has(key)).flatMap(([,floor])=>floor.rooms.map(unit).filter(Boolean)));
  return units.size>1||stairTypeNames(kind,STAIR_APARTMENT_WORDS);
}
function defaultStairProfiles(h,model,room,shared){
  if(!stairNumber(h)||h<=0)return [];
  const kind=stairTypeNames(stairBuildingType(model),STAIR_RESIDENTIAL_WORDS)?'dwelling':'general',v=STAIR_DEFAULT[kind];
  const comfortable=row=>{
    const flights=Math.max(1,Math.ceil(h/(2*row.comfortRiser)-1e-9)),riser=h/Math.max(2,flights*2);
    const tread=Math.floor((.62-2*riser)*200+.5)/200;
    return [Math.max(2,flights*2)/2|0,Math.max(Math.min(.3,Math.max(.28,tread)),row.treadMin)];
  };
  const n=Math.max(2,Math.ceil(h/(2*v.riserMax)-1e-9));
  const rows=shared&&kind==='dwelling'&&stairServesSeveral(model,room)
    ?[[v,STAIR_SHARED_WIDTH],[STAIR_DEFAULT.general,STAIR_SHARED_WIDTH],[v,v.comfortWidth]]:[[v,v.comfortWidth]];
  return [...rows.map(([row,w])=>[...comfortable(row),w,w,w]),[n,v.treadMin,v.widthMin,STAIR_CODE_MIN_ENTRY,v.widthMin]];
}
function defaultStair(model,core,level,elev,room,target,targetElev,targetRoom,profile){
  const rc=room.rect,wall=model.wall_t;
  if(!Array.isArray(rc)||rc.length!==4||rc.some(v=>!stairNumber(v))||!stairNumber(wall)||wall<=0)return [null,'STAIR_CORE_DIMENSION_NOT_SPECIFIED'];
  const doors=room.doors||[],edges=new Set(doors.filter(stairDict).map(d=>d.edge)),edge=Array.from(edges)[0];
  if(edges.size!==1||doors.length!==1||!['N','E','S','W'].includes(edge))return [null,'STAIR_ENTRY_UNSUPPORTED'];
  const door=doors[0],rot={N:0,E:90,S:180,W:270}[edge],h=targetElev-elev;
  if(h<2.4-STAIR_EPS||h>3.6+STAIR_EPS)return [null,'STAIR_DEFAULT_RISE_UNSUPPORTED'];
  const [n,tread,flight,entry,mid]=profile,gap=.1;
  const w=stairRound(2*flight+gap),d=stairRound(entry+(n-1)*tread+mid),[fw,fd]=rot%180===0?[w,d]:[d,w];
  if(rc[2]<fw+wall-STAIR_EPS||rc[3]<fd+wall-STAIR_EPS)return [null,'STAIR_CORE_TOO_SMALL'];
  const offset=door.offset,width=door.width;
  if(!stairNumber(offset)||!stairNumber(width)||width<=0||width>w)return [null,'STAIR_ENTRY_UNSUPPORTED'];
  const x=['N','S'].includes(edge)?offset:edge==='W'?wall/2+d/2:rc[2]-wall/2-d/2;
  const z=['E','W'].includes(edge)?offset:edge==='N'?wall/2+d/2:rc[3]-wall/2-d/2;
  if(x-fw/2<wall/2-STAIR_EPS||x+fw/2>rc[2]-wall/2+STAIR_EPS||z-fd/2<wall/2-STAIR_EPS||z+fd/2>rc[3]-wall/2+STAIR_EPS)return [null,'STAIR_ENTRY_UNSUPPORTED'];
  const base=stairId('stairs_'+core+'_'+level.index+'_'+target.index),usedIds=new Set(Object.values(room).filter(Array.isArray).flatMap(values=>values.filter(item=>stairDict(item)&&typeof item.id==='string').map(item=>item.id)));
  let objectId=base,k=2;while(usedIds.has(objectId)){const suffix='_'+k;objectId=Array.from(base).slice(0,160-suffix.length).join('')+suffix;k++;}
  const obj={id:objectId,kind:'stairs',form:'u_return',x:stairRound(x),z:stairRound(z),y:0,w,d,h:stairRound(h),rot,count:1,pitch:1,dir:'x',
    stair:{schema:'acs.stair/1',source_level_index:level.index,target_level_index:target.index,source_elevation_m:elev,target_elevation_m:targetElev,flight_width_m:flight,gap_m:gap,tread_m:tread,risers_per_flight:n,entry_landing_m:entry,mid_landing_m:mid,landing_thickness_m:.15},
    stair_provenance:{source:'system_default',source_room_id:room.id??null,core_id:core}};
  const geometry=resolveStairGeometry(obj),arrival=stairWorldRect(geometry.arrival,obj,room);
  if(!stairEntryMatches(targetRoom,arrival,rot,wall,stairApart(room,targetRoom)))return [null,'STAIR_ENTRY_UNSUPPORTED'];
  return [obj,null];
}

// The word acs_core_align.cores calls one stair by: the first core id written on its rooms that is not
// another stair's and is not written on two rooms of one storey, else a new one.
function stairCoreNames(model){
  const written=room=>String(room.core_id??'').trim(),used=new Set(),taken=new Set(),twice=new Set();
  for(const template of new Set(model.levels.map(level=>level.template))){
    const own=(model.floors[template]?.rooms||[]).filter(stairRoom).map(written);
    for(const [i,id]of own.entries()){taken.add(id);if(own.indexOf(id)<i)twice.add(id);}
  }
  return rooms=>{
    let core=rooms.map(written).find(id=>id&&!twice.has(id)&&!used.has(id)),count=1;
    if(core===undefined){while(taken.has('core_stairs_'+count))count++;core='core_stairs_'+count;taken.add(core);}
    used.add(core);return core;
  };
}

// `shared:false` draws the stair of a plan saved before several dwellings' stair was 1.2 m wide:
// what a written edit compares that plan with.
function withDefaultStairs(model,{shared=true}={}){
  if(!stairShapeValid(model))return [model,null,'STAIR_MODEL_INVALID'];
  try{validateStairForms(model);}catch(error){return [model,null,error.message];}
  if(stairDict(model.meta)&&Object.hasOwn(model.meta,'acs_stairs')){
    try{validateStairReport(model);return [model,model.meta.acs_stairs,null];}
    catch(error){return [model,null,error.message];}
  }
  let levels;try{levels=stairLevels(model);}catch(error){return [model,null,error.message];}
  const report={schema:'acs.stairs/1',source:'system_default',generated_connections:0,unsupported:[],physical_traversal:'NOT_VERIFIED',not_verified:['structure','guards','headroom','accessibility','fire escape','code compliance']};
  if(levels.length<2)return [model,report,'STAIR_NOT_APPLICABLE'];
  if(stairResourceLimited(model,levels)){report.unsupported=[{code:'STAIR_RESOURCE_LIMIT'}];return [model,report,'STAIR_RESOURCE_LIMIT'];}
  const firstCores=stairCores(model,levels[0][0]),coreName=stairCoreNames(model);let plans=[];
  for(const first of firstCores){
    const chain=[];let code=null;
    for(const [level,elev]of levels){
      const room=chain.length?stairAbove(model,chain.at(-1)[2],level):stairRect(first.rect)?first:null;
      if(!room){code=code||'STAIR_CORE_ALIGNMENT_CHANGED';break;}
      chain.push([level,elev,room]);
      if((room.objects||[]).some(o=>stairDict(o)&&(o.form==='u_return'||['stair','درج','سلم'].some(word=>String(o.kind||o.name||'').toLowerCase().includes(word)))))code=code||'STAIR_AUTHORED_GEOMETRY_PRESERVED';
    }
    const proposed=[],core=coreName(chain.map(row=>row[2]));
    if(Array.from(core).length>160)code='STAIR_CORE_ID_NOT_SPECIFIED';
    if(!code)for(let i=0;i<chain.length-1;i++){
      const [level,elev,room]=chain[i],[target,targetElev,targetRoom]=chain[i+1];let obj=null;
      // A comfortable stair (1.2 m wide first when several dwellings share it) when it fits
      // its core, else the code-minimum one (review 2026-12-01 #6).
      for(const profile of defaultStairProfiles(targetElev-elev,model,room,shared)){
        [obj,code]=defaultStair(model,core,level,elev,room,target,targetElev,targetRoom,profile);
        if(obj)break;
      }
      if(!obj)break;
      proposed.push([level.index,room.id??null,obj]);
    }
    if(code)report.unsupported.push({core_id:first.core_id??null,room_id:first.id??null,code});else plans.push(...proposed);
  }
  if(!firstCores.length)report.unsupported.push({code:'STAIR_CORE_NOT_DECLARED'});
  const affectedTemplates=new Set(levels.filter(([level])=>plans.some(p=>p[0]===level.index)).map(([level])=>level.template));
  const preservedTemplates=new Set(model.levels.filter(level=>level.kind==='roof').map(level=>level.template));
  const extra=Array.from(affectedTemplates).reduce((sum,template)=>sum+Math.max(0,levels.filter(([level])=>level.template===template).length-(preservedTemplates.has(template)?0:1))*model.floors[template].rooms.length,0);
  if(Object.values(model.floors).reduce((sum,floor)=>sum+floor.rooms.length,0)+extra>2048){plans=[];report.unsupported.push({code:'STAIR_INSTANCE_LIMIT_EXCEEDED'});}
  if(!plans.length)return [{...model,meta:{...(model.meta||{}),acs_stairs:stairClone(report)}},report,null];
  const out=stairClone(model);
  if(plans.length){
    const used=new Set(out.levels.filter(l=>l.kind==='roof').map(l=>l.template)),sources=stairClone(out.floors),affected=new Set(levels.filter(([level])=>plans.some(p=>p[0]===level.index)).map(([level])=>level.template));
    for(const [level]of levels){
      const template=level.template;if(!affected.has(template))continue;let key;
      if(used.has(template)){
        key=stairId(template+'__stairs_'+level.index);let n=2;
        while(Object.hasOwn(out.floors,key)){key=stairId(template+'__stairs_'+level.index+'_'+n);n++;}
        out.floors[key]=stairClone(sources[template]);const targetLevel=out.levels.find(l=>l.index===level.index);targetLevel.template=key;targetLevel.stair_source_template=template;
        targetLevel.stair_template_instance={schema:'acs.stair-template-instance/1',source_template:template,template:key,level_index:level.index,room_mapping:sources[template].rooms.map(room=>({id:room.id??null,role:room.role??null}))};
      }else{key=template;used.add(template);}
      for(const [index,rid,obj]of plans)if(index===level.index){const room=out.floors[key].rooms.find(r=>r.id===rid);if(!Object.hasOwn(room,'objects'))room.objects=[];room.objects.push(obj);}
    }
    report.generated_connections=plans.length;stairConnections(out);
  }
  if(!Object.hasOwn(out,'meta'))out.meta={};if(!stairDict(out.meta))return [model,null,'STAIR_MODEL_INVALID'];
  out.meta.acs_stairs=stairClone(report);return [out,report,null];
}
export { hasStairForms, hasUStairs, liftRoom, liftThing, resolveStairGeometry, samePlace, stairConnections, stairRoom, templateScopeAliases, validateStairReport, withDefaultStairs };

const STAIR_SHA_K=[0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2];
function stairRotr32(x,n){ return ((x>>>n)|(x<<(32-n)))>>>0; }
function stairUtf8Bytes(str){ const b=[];
  for(let i=0;i<str.length;i++){ const c=str.charCodeAt(i);
    if(c<0x80) b.push(c);
    else if(c<0x800) b.push(0xC0|(c>>6),0x80|(c&63));
    else if(c>=0xD800&&c<=0xDBFF){ const c2=str.charCodeAt(++i);
      const cp=0x10000+((c-0xD800)<<10)+(c2-0xDC00);
      b.push(0xF0|(cp>>18),0x80|((cp>>12)&63),0x80|((cp>>6)&63),0x80|(cp&63)); }
    else b.push(0xE0|(c>>12),0x80|((c>>6)&63),0x80|(c&63)); }
  return b; }
function stairHash(text){
  if(text===null||text===undefined) return null;
  const m=stairUtf8Bytes(String(text)), ml=m.length*8;
  m.push(0x80); while(m.length%64!==56) m.push(0);
  const hi=Math.floor(ml/4294967296), lo=ml>>>0;
  m.push((hi>>>24)&255,(hi>>>16)&255,(hi>>>8)&255,hi&255,
         (lo>>>24)&255,(lo>>>16)&255,(lo>>>8)&255,lo&255);
  let H=[0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19];
  const w=new Array(64);
  for(let i=0;i<m.length;i+=64){
    for(let t=0;t<16;t++) w[t]=((m[i+t*4]<<24)|(m[i+t*4+1]<<16)|(m[i+t*4+2]<<8)|m[i+t*4+3])>>>0;
    for(let t=16;t<64;t++){
      const s0=(stairRotr32(w[t-15],7)^stairRotr32(w[t-15],18)^(w[t-15]>>>3))>>>0;
      const s1=(stairRotr32(w[t-2],17)^stairRotr32(w[t-2],19)^(w[t-2]>>>10))>>>0;
      w[t]=(((w[t-16]+s0)>>>0)+((w[t-7]+s1)>>>0))>>>0; }
    let a=H[0],b=H[1],c=H[2],d=H[3],e=H[4],f=H[5],g=H[6],h=H[7];
    for(let t=0;t<64;t++){
      const S1=(stairRotr32(e,6)^stairRotr32(e,11)^stairRotr32(e,25))>>>0;
      const ch=((e&f)^((~e)&g))>>>0;
      const t1=(((h+S1)>>>0)+((ch+STAIR_SHA_K[t])>>>0)+w[t])>>>0;
      const S0=(stairRotr32(a,2)^stairRotr32(a,13)^stairRotr32(a,22))>>>0;
      const maj=((a&b)^(a&c)^(b&c))>>>0;
      const t2=(S0+maj)>>>0;
      h=g;g=f;f=e;e=(d+t1)>>>0;d=c;c=b;b=a;a=(t1+t2)>>>0; }
    H=[(H[0]+a)>>>0,(H[1]+b)>>>0,(H[2]+c)>>>0,(H[3]+d)>>>0,
       (H[4]+e)>>>0,(H[5]+f)>>>0,(H[6]+g)>>>0,(H[7]+h)>>>0]; }
  return H.map(x=>('0000000'+x.toString(16)).slice(-8)).join(''); }
