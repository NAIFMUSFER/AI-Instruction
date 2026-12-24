// Local, revision-bound presentation. Geometry and room identities always come from the model.
// AI stills, if individually confirmed, replace only the corresponding presentation photograph.
import {roleName} from '../core/plan-labels.mjs';
import {boardPins,renderGuestFloorSVG} from './guest-floor-plan.mjs';
import {gradeLevel} from '../core/site-plan.mjs';

const roles={
  entrance:'Entrance',lobby:'Lobby',foyer:'Foyer',reception:'Reception',living:'Living Room',living_room:'Living Room',
  family:'Family Room',family_living:'Family Room',majlis:'Majlis',dining:'Dining Room',dining_hall:'Dining Hall',
  bedroom:'Bedroom',master_bedroom:'Primary Bedroom',guest_room:'Guest Room',hotel_room:'Guest Room',
  kitchen:'Kitchen',pantry:'Pantry',bathroom:'Bathroom',toilet:'Bathroom',wc:'Bathroom',bath:'Bathroom',
  office:'Office',open_office:'Open Office',meeting:'Meeting Room',server_room:'Server Room',
  corridor:'Corridor',hallway:'Corridor',stairs:'Stairs',stair:'Stairs',elevator:'Lift',lift:'Lift',
  terrace:'Terrace',balcony:'Balcony',courtyard:'Courtyard',garden:'Garden',porch:'Porch',yard:'Yard',
  laundry:'Laundry',dressing:'Dressing Room',storage:'Storage',store:'Storage',warehouse:'Warehouse',
  driver_room:'Driver Room',maid_room:'Staff Room',prayer_hall:'Prayer Hall',mihrab:'Mihrab',classroom:'Classroom',
  toilet_staff:'Staff WC',toilet_students:'Student WC',library:'Library',plant:'Plant Room',hall:'Hall',
  workshop:'Workshop',showroom:'Showroom',parking:'Parking',garage:'Garage',pool:'Pool',waiting:'Waiting Area',
  electrical:'Electrical Room',staff:'Staff Room',imam_room:'Imam’s Room',shoe_area:'Shoe Storage',
  shared_corridor:'Shared Corridor',kitchenette:'Kitchenette',ablution:'Ablution',washing:'Wash Room',
  bank_hall:'Banking Hall',vault:'Vault',reception_hall:'Reception',service_bay:'Service Bay',
  wudu_male:'Ablution',wudu_female:'Ablution',wash:'Wash Room',washroom:'Wash Room',service:'Service Room'
};
const names=[[/تجميد/,'Freezer'],[/تبريد/,'Cold Room'],[/استلام/,'Receiving'],[/إرسال|شحن/,'Dispatch'],[/استقبال/,'Reception'],
  [/مدخل/,'Entrance'],[/غسيل/,'Wash Room'],[/دور[ةا].*مياه|حمام/,'Bathroom'],[/مصلى/,'Prayer Hall'],[/ميضأة/,'Ablution'],
  [/طعام/,'Dining Room'],[/معيشة/,'Living Room'],[/مجلس/,'Majlis'],[/نوم/,'Bedroom'],[/مطبخ/,'Kitchen'],
  [/مكتب/,'Office'],[/ممر/,'Corridor'],[/فناء/,'Courtyard'],[/شرفة/,'Balcony'],[/تراس/,'Terrace'],[/مخزن/,'Storage']];
const factsMissing='حدّد أسماء الفراغات وأبعادها ومعرّفاتها في المخطط أولًا. لم تُفترض أبعاد بديلة.';
const finite=Number.isFinite;
const valid=r=>Array.isArray(r)&&r.length===4&&r.every(finite)&&r[2]>0&&r[3]>0;
const english=r=>(r.role==='storage'?names.slice(0,4).find(([re])=>re.test(r.name))?.[1]:null)||roles[r.role]||names.find(([re])=>re.test(r.name))?.[1]||String(r.role||'Space').replaceAll('_',' ').replace(/\b[a-z]/g,v=>v.toUpperCase());
const rank=r=>r.en==='Entrance'?-1:/^(Reception|Lobby|Foyer)$/.test(r.en)?0:
  /Bedroom|Guest Room|Dressing/.test(r.en)?2:/Bathroom|WC|Plant|Wash|Kitchen|Storage|Stairs|Lift|Laundry|Cold Room|Freezer/.test(r.en)?3:1;
export function boardFloors(model){
  let id=0;
  const floors=(model?.levels||[]).filter(l=>l.kind!=='roof').sort((a,b)=>a.index-b.index);
  if(!floors.length||new Set(floors.map(l=>l.index)).size!==floors.length)throw new Error(factsMissing);
  return floors.map(level=>{
    const f=model.floors?.[level.template],rows=[...(f?.rooms||[]),...(f?.courtyards||[]).map(c=>({...c,role:'courtyard'}))];
    if(!Number.isInteger(level.index)||!rows.length||new Set(rows.map(r=>String(r.id))).size!==rows.length||
      rows.some(r=>!valid(r.rect)||r.id==null||!String(r.id).trim()||!String(r.name||'').trim()))throw new Error(factsMissing);
    const rooms=rows.map(r=>({...r,en:english(r),centred:model.meta?.acs_item_anchor==='centre',
      name:/[ء-ي]/.test(r.name)?r.name:roleName(r.role)||r.name})).sort((a,b)=>rank(a)-rank(b));
    for(const r of rooms)r.number=String(++id).padStart(2,'0');
    return {level,rooms,name:level.name||('الدور '+level.index)};
  });
}

const eyeHeight=1.5,roomFov=57,roomWidth=1440,roomHeight=960;
const halfView=Math.tan(roomFov*Math.PI/360)*roomWidth/roomHeight;
// A shower's glass enclosure occupies floor area but is not a solid cabinet.
const blocksEye=(kind,base,top,eye)=>kind!=='shower'&&finite(base)&&finite(top)&&base<=eye&&top>=eye;

// Imported ACS furniture is centred. Rack and workstation origins, like rooms, start at the corner.
function footprints(r,blockers=null){
  const list=[];
  const add=(a,rect)=>{
    list.push(rect);
    const y=a.y??0;
    if(blockers&&finite(a.h)&&blocksEye(a.kind,y,y+a.h,eyeHeight))blockers.push(rect);
  };
  for(const key of ['furniture','objects','stations','racks']){
    for(const a of r[key]||[]){
      if(valid(a?.rect)){add(a,a.rect);continue;}
      if(!a||a.form||a.stair_provenance||![a.x,a.z,a.w,a.d,a.rot??0].every(finite)||a.w<=0||a.d<=0||a.rot%90)continue;
      const [w,d]=a.rot%180?[a.d,a.w]:[a.w,a.d],middle=r.centred&&(key==='objects'||key==='furniture');
      if(!middle&&a.rot)continue;
      const pitch=key==='stations'&&finite(a.pitch)&&a.pitch>0?a.pitch:0;
      for(let i=0;i<(pitch?Math.min(60,a.count||1):1);i++)
        add(a,[r.rect[0]+a.x-(middle?w/2:0)+(a.dir==='z'?0:i*pitch),r.rect[1]+a.z-(middle?d/2:0)+(a.dir==='z'?i*pitch:0),w,d]);
    }
  }
  return list;
}
export function boardPlan(packet,model,rows){
  const board={numbers:new Map(),items:new Map(),drawn:new Set()};
  for(const r of rows){board.numbers.set(String(r.id),r.number);board.items.set(String(r.id),footprints(r));}
  const svg=renderGuestFloorSVG(packet,model,{schedule:false,board});
  if(board.drawn.size!==rows.length)throw new Error('تعذّرت مطابقة جميع الفراغات بالمخطط. راجع حدود الدور قبل التصدير.');
  return svg;
}

// A source drawing or any recorded furnishing on any floor rules out an
// alternative layout, even if the selected room itself happens to be empty.
const hasDrawing=(model,reported)=>!!(reported||model?.meta?.acs_plan_source||model?.meta?.plan_source||model?.plan_source);
export function canIllustrateBoard(model,fromDrawing){
  if(!model?.floors||hasDrawing(model,fromDrawing)||model.meta?.acs_emptied_rooms)return false;
  const recorded=row=>['furnished','furniture','furnishings','objects','stations','racks','equipment','fixtures']
    .some(key=>Array.isArray(row?.[key])?row[key].length:!!row?.[key]);
  return !recorded(model)&&!model.levels?.some(recorded)&&!Object.values(model.floors).some(f=>recorded(f)||
    [...(f?.rooms||[]),...(f?.courtyards||[])].some(recorded));
}

// A free place to stand can still have a wardrobe filling half the frame.
// Sample the actual level camera's horizontal field over the nearest two
// metres. The intended subject itself is not an obstruction.
function obstruction([x,z],[tx,tz],blockers){
  if(!blockers.length)return 0;
  const dx=tx-x,dz=tz-z,depth=2/Math.hypot(dx,dz);
  let penalty=0;
  for(const offset of [0,-.25,.25,-.5,.5,-.75,.75,-1,1]){
    const u=dx-offset*halfView*dz,v=dz+offset*halfView*dx;
    const hit=blockers.some(([i,j,w,d])=>{
      if(tx>=i&&tx<=i+w&&tz>=j&&tz<=j+d)return false;
      if((!u&&(x<i||x>i+w))||(!v&&(z<j||z>j+d)))return false;
      const x1=u?(i-x)/u:-Infinity,x2=u?(i+w-x)/u:Infinity;
      const z1=v?(j-z)/v:-Infinity,z2=v?(j+d-z)/v:Infinity;
      return Math.max(0,Math.min(x1,x2),Math.min(z1,z2))<=Math.min(depth,Math.max(x1,x2),Math.max(z1,z2));
    });
    if(hit)penalty+=offset===0?30:Math.abs(offset)===1?1:3;
  }
  return penalty;
}

export function roomCamera(room,angle,illustration=null,index=0,elevation=0){
  const [x,z,w,d]=room.rect;
  if(Math.min(w,d)<1.2)return null;
  const blockers=[],items=footprints(room,blockers);
  // Keep the eye out of the pieces visible in this local preview. The
  // printed plan still reads only the source model via footprints().
  for(const c of illustration?.colliders||[]){
    if(c.floor!=='F'+index||c.minX>=x+w||c.minZ>=z+d||c.maxX<=x||c.maxZ<=z)continue;
    const rect=[c.minX,c.minZ,c.maxX-c.minX,c.maxZ-c.minZ];
    items.push(rect);
    if(blocksEye(c.kind,c.minY,c.maxY,elevation+eyeHeight))blockers.push(rect);
  }
  const available=([a,b],gap=.15)=>!items.some(([i,j,u,v])=>a>i-gap&&a<i+u+gap&&b>j-gap&&b<j+v+gap);
  const corners=[[.12,.12],[.88,.88],[.12,.88],[.88,.12]].map(([i,j])=>[x+w*i,z+d*j]);
  const axial=w>d?[[x+.4,z+d/2],[x+w-.4,z+d/2]]:[[x+w/2,z+.4],[x+w/2,z+d-.4]];
  const extra=[];
  for(const i of [.21,.35,.5,.65,.79])for(const j of [.21,.35,.5,.65,.79])extra.push([x+w*i,z+d*j]);
  const focus=items.slice().sort((p,q)=>q[2]*q[3]-p[2]*p[3])[0];
  const target=focus?[focus[0]+focus[2]/2,focus[1]+focus[3]/2]:[x+w/2,z+d/2];
  const distance=([i,j])=>Math.hypot(i-target[0],j-target[1]);
  // Compare both ends before picking an axis. Facing the largest item
  // from its nearest side can leave the lens looking at a blank panel.
  const a=[...axial.sort((p,q)=>distance(q)-distance(p)),...corners.sort((p,q)=>distance(q)-distance(p)),...extra].find(p=>available(p));
  if(!a)return null;
  const length=([i,j])=>Math.hypot(i-a[0],j-a[1]);
  const middle=[x+w/2,z+d/2];
  // Retain the original angle whenever clear. Search from that same side
  // first, including the aisles between beds and full-height storage.
  function pick(pos,center,other=null){
    if(Math.hypot(pos[0]-center[0],pos[1]-center[1])<.2)center=corners[0];
    const separate=([i,j])=>!other||Math.hypot(i-other[0],j-other[1])>.5;
    let best=separate(pos)?{pos,center}:null;
    let penalty=best?obstruction(pos,center,blockers):Infinity;
    if(penalty<=2)return best;
    const candidates=[];
    for(let i=2;i<=10;i++)for(let j=2;j<=10;j++)candidates.push([x+w*i/12,z+d*j/12]);
    const shift=([i,j])=>Math.hypot(i-pos[0],j-pos[1]);
    for(const p of candidates.concat(corners,extra).sort((p,q)=>shift(p)-shift(q))){
      if(!available(p,.2)||!separate(p)||Math.hypot(p[0]-center[0],p[1]-center[1])<.8)continue;
      const score=obstruction(p,center,blockers);
      if(score<penalty){best={pos:p,center};penalty=score;if(!score)break;}
    }
    return best;
  }
  const first=pick(a,focus&&length(target)>.8?target:middle);
  if(angle!=='B')return first;
  const b=[...corners,...extra].filter(p=>available(p)&&length(p)>.5).sort((p,q)=>length(q)-length(p))[0];
  return b?pick(b,middle,first.pos):null;
}

// A saved designer item can be a plain cuboid in the viewer. Detail only
// recognised existing items. Never generate a room layout, move a centre,
// fill a gap or touch the geometry of an approved file.
export function furnitureDetails(level,rows,y,meshes,visibleOnly=true){
  const lookup=new Map();
  for(const mesh of meshes){
    // A duplicate name cannot safely identify a piece to hide.
    lookup.set(mesh.name,lookup.has(mesh.name)?null:mesh);
  }
  const hide=[],rooms=[];
  for(const r of rows){
    if(!r.centred||!valid(r.rect)||!Array.isArray(r.furniture)||!finite(y))continue;
    const [x,z,w,d]=r.rect,items=[];
    const tables=r.furniture.filter(a=>a&&['table','desk','dining_table','counter'].includes(a.kind)&&finite(a.x)&&finite(a.z));
    for(const [i,item] of r.furniture.entries()){
      if(!item||item.rot||item.form||item.rect||![item.x,item.z,item.w,item.d,item.h].every(finite))continue;
      const mesh=lookup.get('FURN|F'+level.index+'|'+r.id+'|'+(item.name||'obj')+i);
      if(!mesh||visibleOnly&&!mesh.visible||mesh.userData?.acs_approved)continue;
      let {w:width,d:depth,h,kind}=item;
      if(Math.min(width,depth,h)<.22||Math.max(width,depth,h)>8)continue;
      if(item.x<width/2-.001||item.z<depth/2-.001||item.x+width/2>w+.001||item.z+depth/2>d+.001)continue;
      const pos=mesh.position,box=mesh.geometry?.parameters;
      if(pos&&Math.max(Math.abs(pos.x-x-item.x),Math.abs(pos.z-z-item.z),Math.abs(pos.y-y-h/2))>.001)continue;
      if(box&&Math.max(Math.abs(box.width-width),Math.abs(box.depth-depth),Math.abs(box.height-h))>.001)continue;
      let rot=0;
      if(kind==='sofa'){
        if(width<depth){[width,depth]=[depth,width];rot=item.x<w/2?Math.PI/2:-Math.PI/2;}
        else if(item.z>d/2)rot=Math.PI;
        if(width<.7||depth<.56||h<.38)continue;
      }else if(['bed','bed_single','single_bed','double_bed'].includes(kind)){
        if(depth<1.6&&width>=1.6){[width,depth]=[depth,width];rot=item.x<w/2?Math.PI/2:-Math.PI/2;}
        else if(item.z>d/2)rot=Math.PI;
        if(depth<1.6||width<.85)continue;
        kind='bed';
      }else if(kind==='chair'){
        // Infer the front only if the source has no orientation. A quarter
        // turn must swap the local dimensions so the world footprint stays put.
        const nearest=tables.reduce((best,t)=>!best||Math.hypot(t.x-item.x,t.z-item.z)<Math.hypot(best.x-item.x,best.z-item.z)?t:best,null);
        if(item.rot==null&&nearest){
          const dx=nearest.x-item.x,dz=nearest.z-item.z;
          if(Math.abs(dx)>Math.abs(dz)){rot=Math.sign(dx)*Math.PI/2;[width,depth]=[depth,width];}
          else if(dz<0)rot=Math.PI;
        }
        kind='measured_chair';
      }else if(['table','coffee_table','dining_table','desk','workbench','prep_table'].includes(kind))kind='table';
      else if(['counter','reception_counter','buffet_counter','prep_counter','cabinet','wardrobe','nightstand'].includes(kind))kind='measured_case';
      else if(kind==='bench'&&h>=.28)kind='bench';
      else continue;
      hide.push(mesh);items.push({kind,x:item.x,z:item.z,w:width,d:depth,h,rot,given:true,measured:true});
      if(hide.length>180)return null;
    }
    if(items.length)rooms.push({room:{id:r.id,level:level.index,x,y,z,w,d},items});
  }
  return hide.length?{rooms,hide}:null;
}
// The guest compiler's bed is three boxes sharing one OBJ name. Its
// default panel is at -Z even when the opposite end is against the wall.
// Detail the existing bed only when all three boxes can be matched and
// the designer did not specify a direction. Keep the same outer envelope.
function boardObjectBeds(level,rows,y,meshes){
  const parts=new Map(),rooms=[],hide=[];
  for(const m of meshes){
    if(!parts.has(m.name))parts.set(m.name,[]);
    parts.get(m.name).push(m);
  }
  for(const r of rows){
    if(!r.centred||!valid(r.rect)||!Array.isArray(r.objects)||!finite(y))continue;
    const [x,z,w,d]=r.rect,items=[];
    for(const [i,o] of r.objects.entries()){
      if(!['bed','bed_single'].includes(o?.kind)||o.rot!=null||o.form||o.rect||(o.count??1)!==1||(o.y??0)!==0)continue;
      if(![o.x,o.z,o.w,o.d].every(finite)||o.w<.85||o.d<1.6||o.d>2.5||o.w>2.5)continue;
      const north=o.z-o.d/2,south=d-o.z-o.d/2;
      if(o.x<o.w/2||o.x+o.w/2>w||Math.min(north,south)<0||Math.min(north,south)>.65||Math.abs(north-south)<.6)continue;
      const pieces=parts.get('OBJ|F'+level.index+'|'+r.id+'|'+(o.name||o.kind)+(i*1000));
      if(pieces?.length!==3||pieces.some(m=>!m.visible||m.userData?.acs_approved||m.rotation?.y))continue;
      const match=(dz,dy,width,height,depth)=>pieces.some(m=>{
        const p=m.position,b=m.geometry?.parameters;
        return p&&b&&Math.max(Math.abs(p.x-x-o.x),Math.abs(p.z-z-o.z-dz),Math.abs(p.y-y-dy),
          Math.abs(b.width-width),Math.abs(b.height-height),Math.abs(b.depth-depth))<.001;
      });
      if(!match(0,.18,o.w,.36,o.d)||!match(0,.44,o.w*.98,.20,o.d*.94)||!match(-o.d*.44,.72,o.w,.85,.10))continue;
      items.push({kind:'bed',x:o.x,z:o.z,w:o.w,d:o.d,h:.72+.85/2,rot:south<north?Math.PI:0,given:true,measured:true});
      hide.push(...pieces);
      if(hide.length>180)return null;
    }
    if(items.length)rooms.push({room:{id:r.id,level:level.index,x,y,z,w,d},items});
  }
  return rooms.length?{rooms,hide}:null;
}
export function boardFurnishings(level,rows,y,meshes,build,objects=[]){
  const details=furnitureDetails(level,rows,y,meshes);
  const beds=objects.length?boardObjectBeds(level,rows,y,objects):null;
  if(!details&&!beds)return null;
  const rooms=[...(details?.rooms||[]),...(beds?.rooms||[])],hide=[...(details?.hide||[]),...(beds?.hide||[])];
  const detail=build({rooms,site:[]},{seed:23,detail:1,scheme:'warm'});
  if(detail.stats.items!==rooms.reduce((n,r)=>n+r.items.length,0)){detail.dispose();return null;}
  for(const m of hide)m.visible=false;
  return detail;
}

// Capture on a separate camera. The caller restores the live viewer synchronously.
export function boardShot(T,scene,renderer,model,level,room,angle,rows,illustration){
  const y=finite(level.elevation)?level.elevation:level.index===0?0:level.index*model.floor_height;
  const h=model.wall_h||model.floor_height;
  if(!finite(y)||!finite(h)||h<1.6)throw new Error('راجع منسوب الدور وارتفاع الجدران في النموذج.');
  const w=room?roomWidth:1920,d=room?roomHeight:1250;
  let camera;
  if(room){
    const view=roomCamera(room,angle,illustration,level.index,y);
    if(!view)throw new Error('لم يتوفر موضع كاميرا واضح في هذا الفراغ. اختر فراغًا أكبر.');
    // Keep a little more depth precision at room scale. With a 4 cm
    // near plane the distant boundary cap could bleed through closed
    // walls and doors in a first-floor still on software WebGL.
    camera=new T.PerspectiveCamera(roomFov,w/d,.06,2000);
    camera.setViewOffset(w,d,0,Math.round(d*.07),w,d); // less ceiling, verticals stay parallel
    camera.position.set(view.pos[0],y+eyeHeight,view.pos[1]);
    camera.lookAt(view.center[0],y+eyeHeight,view.center[1]);
  }else{
    const box=new T.Box3();
    for(const {rect:[x,z,b,c]} of rows){
      box.expandByPoint(new T.Vector3(x,y,z));box.expandByPoint(new T.Vector3(x+b,y+h,z+c));
    }
    const site=model.site;
    if(level.index===gradeLevel(model)?.index&&finite(site?.w)&&finite(site.d)&&site.w>0&&site.d>0&&
        (site.boundary_wall||site.boundary_wall_h||site.features?.length||site.gates?.length||site.garden?.length||site.paths?.length)){
      const wall=site.boundary_wall!==false&&finite(site.boundary_wall_h)&&site.boundary_wall_h<=6?site.boundary_wall_h:0;
      box.expandByPoint(new T.Vector3(0,y,0));box.expandByPoint(new T.Vector3(site.w,y+Math.max(h,wall),site.d));
    }
    const center=box.getCenter(new T.Vector3()),size=box.getSize(new T.Vector3());
    const width=(size.x+size.z)/Math.SQRT2,height=(size.x+size.z+2*size.y)/Math.sqrt(6);
    const half=Math.max(width*d/w,height)*.55,span=half*w/d;
    camera=new T.OrthographicCamera(-span,span,half,-half,.01,half*30);
    camera.position.copy(center).addScalar(half*3);camera.lookAt(center);
  }
  camera.updateMatrixWorld();
  renderer.setPixelRatio(1);renderer.setSize(w,d,false);renderer.render(scene,camera);
  if(renderer.getContext().isContextLost())throw new Error('توقّف عرض المجسّم مؤقتًا. أعد المحاولة بعد استعادته.');
  const out=document.createElement('canvas');out.width=w;out.height=d;
  const ctx=out.getContext('2d');
  if(!ctx)throw new Error('لا توجد ذاكرة كافية لتجهيز اللوحة. أغلق الصفحات الأخرى وأعد المحاولة.');
  ctx.drawImage(renderer.domElement,0,0,w,d);
  if(room)return out;
  const pins=boardPins(rows.map(r=>{
    const [x,z,a,b]=r.rect;
    const p=new T.Vector3(x+a/2,y+h*.46,z+b/2).project(camera);
    return {x:(1+p.x)*w/2,y:(1-p.y)*d/2,number:r.number,radius:Math.max(20,Math.min(36,Math.min(a,b)*w*.27/(camera.right-camera.left)))};
  }),[5,5,w-5,d-5],19);
  for(const pin of pins)if(pin.leader){
    ctx.beginPath();ctx.moveTo(pin.x,pin.y);ctx.lineTo(pin.cx,pin.cy);
    ctx.lineWidth=6;ctx.strokeStyle='white';ctx.stroke();
    ctx.lineWidth=3;ctx.strokeStyle='#174e42';ctx.stroke();
  }
  for(const pin of pins){
    const {cx,cy,number,radius}=pin;
    ctx.fillStyle='#174e42';ctx.strokeStyle='white';ctx.lineWidth=3;
    ctx.beginPath();ctx.arc(cx,cy,radius,0,2*Math.PI);ctx.fill();ctx.stroke();
    ctx.fillStyle='white';ctx.font='bold '+radius+'px sans-serif';ctx.textAlign='center';ctx.fillText(number,cx,cy+radius*.34,radius*1.6);
  }
  return out;
}

const ink='#193c36',accent='#9c673b',paper='#faf8f2';
const swatches=[
  ['#ECE7DD','دهان مطفي','Plaster'],['#CEC4B3','حجر طبيعي','Stone'],['#997257','خشب جوز','Walnut'],
  ['#C0B2A3','نسيج كتاني','Linen'],['#40594C','أخضر زيتوني','Olive'],['#393D3B','معدن داكن','Metal']
];
function label(c,v,x,y,size,width,align='right',color=ink,bold=false){
  c.font=(bold?'bold ':'')+size+'px "Noto Sans Arabic", Arial, sans-serif';
  c.textAlign=align;c.direction=/[ء-ي]/.test(v)?'rtl':'ltr';c.fillStyle=color;c.fillText(String(v),x,y,width);
}
function fit(c,img,x,y,w,h){
  const iw=img.naturalWidth||img.width,ih=img.naturalHeight||img.height,s=Math.min(w/iw,h/ih);
  c.drawImage(img,x+(w-s*iw)/2,y+(h-s*ih)/2,iw*s,ih*s);
}
function paint(canvas,title,floor,plan,iso,stills,illustrated){
  const c=canvas.getContext('2d');c.setTransform(2,0,0,2,0,0);
  c.fillStyle=paper;c.fillRect(0,0,1080,1920);
  const rule=y=>{c.fillStyle='#cdc9be';c.fillRect(52,y,976,1);};
  label(c,'ACS Cube    /    ARCHITECTURAL STUDY',52,58,17,435,'left',accent,true);
  label(c,'دراسة تصوّرية     /     '+floor.name,1028,58,21,475);
  rule(84);label(c,title,1028,151,47,765,'right',ink,true);
  label(c,'01    PLAN',52,149,24,185,'left',ink,true);
  c.fillStyle='#fffdf8';c.fillRect(52,190,545,725);fit(c,plan,55,195,539,715);
  label(c,'دليل الفراغات',1024,213,24,215,'right',ink,true);
  label(c,'ROOM INDEX',623,210,17,140,'left',accent);
  const dense=floor.rooms.length>32;
  const across=dense?Math.ceil(floor.rooms.length/2):floor.rooms.length;
  const row=Math.min(49,674/across);
  floor.rooms.forEach((r,i)=>{
    const cy=233+row*(i%across+.67),sz=Math.min(18,row*.58);
    if(dense){
      const x=i<across?1027:816,fs=Math.min(15,row*.39);
      c.fillStyle='#ddd8cf';c.fillRect(x-193,cy+row*.29,193,1);
      label(c,r.number,x,cy,fs,32,'right',accent,true);
      label(c,r.name,x-37,cy-row*.26,fs,156);
      label(c,r.en,x-193,cy+row*.16,fs*.92,156,'left');
      return;
    }
    c.fillStyle='#ddd8cf';c.fillRect(623,cy+row*.29,405,1);
    label(c,r.number,1023,cy,sz,40,'right',accent,true);
    label(c,r.name,977,cy,sz,193);label(c,r.en,623,cy,sz*.92,147,'left');
  });
  rule(947);
  label(c,'02    ISOMETRIC',52,990,21,220,'left',ink,true);
  label(c,'المناظير الداخلية',1028,992,23,260,'right',ink,true);
  if(illustrated){
    c.fillStyle='#f1e3cc';c.fillRect(285,959,465,41);
    label(c,'الأثاث مقترح للعرض فقط',517,988,21,430,'center','#684220',true);
  }
  fit(c,iso,52,1010,636,520);
  label(c,'مجسّم مكشوف   /   الأرقام تطابق دليل الفراغات',370,1556,18,590,'center');
  label(c,'A  ·  مستوى العين     /     B  ·  من الزاوية',370,1585,16,590,'center',accent);
  const height=570/Math.max(1,stills.length);
  if(!stills.length)label(c,'تعذّر تحديد موضع كاميرا آمن',1028,1090,17,310);
  stills.forEach(({source,room,angle,photo},i)=>{
    const y=1010+i*height;
    c.fillStyle='#ede9df';c.fillRect(706,y,322,height-43);
    fit(c,source,706,y,322,height-43);
    label(c,room.number+'  '+angle,710,y+height-14,17,59,'left',accent,true);
    label(c,room.name,1028,y+height-14,17,148);
    label(c,photo?'تخيلية':illustrated?'مقترح':'المجسّم',861,y+height-14,14,78,'right',accent);
  });
  rule(1602);label(c,'03    FINISHES',52,1642,20,250,'left',ink,true);
  label(c,'مقترح خامات وألوان معاصرة',1028,1643,22,510,'right',ink,true);
  swatches.forEach(([hex,ar,en],i)=>{
    const x=52+i*164;
    c.fillStyle=hex;c.fillRect(x,1669,152,60);
    label(c,ar,x+76,1759,17,148,'center');label(c,en+'  '+hex,x,1788,14,151,'left');
  });
  rule(1816);
  label(c,illustrated?'الأثاث تصوّر اختياري. المرجع هو المخطط الأصلي.':stills.some(s=>s.photo)?
    'الصور التخيلية للعرض فقط. المرجع هو المخطط الأصلي.':'للعرض فقط. الأبعاد والفتحات تُراجع في المخطط الأصلي.',52,1874,17,685,'left');
  label(c,'توقيع المصمّم  ___________',1028,1874,17,290);
}

const button=(p,text,action)=>{
  const b=document.createElement('button');b.type='button';
  Object.assign(b.style,{minHeight:'44px',padding:'6px 10px',borderRadius:'10px',border:'1px solid #b7c8c1',background:'white',color:ink,cursor:'pointer',
    fontSize:'14px',minWidth:0,overflowWrap:'anywhere',lineHeight:1.45});b.textContent=text;b.onclick=action;p.append(b);return b;
};
function element(tag,p,text){
  const n=document.createElement(tag);if(text)n.textContent=text;p.append(n);return n;
}
const toBlob=canvas=>new Promise((resolve,reject)=>canvas.toBlob(b=>b?resolve(b):reject(new Error('تعذّر حفظ الصورة.')),'image/png'));
async function decode(blob){
  const url=URL.createObjectURL(blob),img=new Image();
  try{img.src=url;await img.decode();return img;}finally{URL.revokeObjectURL(url);}
}
function download(blob,name,root){
  const a=element('a',root);a.href=URL.createObjectURL(blob);a.download=name;a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(a.href),30000);
}
// Let the browser announce progress between synchronous WebGL captures.
const frame=()=>new Promise(resolve=>requestAnimationFrame(()=>setTimeout(resolve,0)));
function release(source){
  // iOS reserves canvas backing memory beyond the lifetime of a DOM node.
  if(source?.tagName==='CANVAS'){source.width=1;source.height=1;}
}

export async function openPresentationBoard(acs,options,shot,localStaging=()=>null){
  const model=acs.exportModel(),floors=boardFloors(model);
  const dialog=element('dialog',document.body);dialog.dir='rtl';dialog.id='acsPresentationBoard';
  dialog.setAttribute('aria-label','لوحة عرض معمارية');
  const style=(node,values)=>Object.assign(node.style,values);
  style(dialog,{background:paper,color:ink,width:'min(720px,96vw)',maxWidth:'96vw',padding:'0 14px 14px',boxSizing:'border-box',
    maxHeight:'94dvh',overflow:'auto',overscrollBehavior:'contain',border:'1px solid #c7d0ca',borderRadius:'18px',margin:'auto'});
  const row=columns=>{
    const div=element('div',dialog);
    style(div,{display:'grid',gap:'8px',gridTemplateColumns:columns,alignItems:'center',marginBlock:'10px'});
    return div;
  };
  const field=(parent,text,tag='select')=>{
    const label=element('label',parent,text);
    style(label,{display:'grid',gap:'3px',fontSize:'13px',minWidth:0,fontWeight:600});
    const node=element(tag,label);node.setAttribute('aria-label',text);
    style(node,{width:'100%',boxSizing:'border-box',minHeight:'44px',fontSize:'16px',minWidth:0,padding:'6px 8px',
      borderRadius:'10px',border:'1px solid #b7c8c1',background:'white',color:ink,textOverflow:'ellipsis'});
    return node;
  };
  const header=row('minmax(0,1fr) auto');
  style(header,{position:'sticky',top:0,zIndex:2,background:paper,padding:'8px 0',borderBottom:'1px solid #d8ded6',marginTop:0});
  element('strong',header,'لوحة عرض معمارية');
  const close=button(header,'إغلاق',()=>dialog.close());
  const info=element('p',dialog,'اختر لقطات الدور واحفظ لوحتك مجانًا قبل الإغلاق. تفاصيل الأثاث والخامات تصوّرية.');
  style(info,{fontSize:'14px',margin:'6px 0',lineHeight:'1.6'});
  const reference=hasDrawing(model,options.fromDrawing);
  const offer=canIllustrateBoard(model,reference)&&localStaging()?.colliders?.length;
  const choice=offer?element('label',dialog):null;
  const stage=choice?element('input',choice):null;
  if(stage){
    stage.type='checkbox';stage.checked=false;
    stage.setAttribute('aria-label','إظهار أثاث مقترح');
    style(stage,{width:'20px',height:'20px',verticalAlign:'middle',accentColor:ink});
    style(choice,{display:'block',padding:'10px',background:'#eeeade',borderRadius:'10px',fontSize:'14px'});
    choice.append(' إظهار أثاث مقترح في المجسّم والمناظير. معاينة محلية مجانية، ويبقى المخطط كما هو.');
  }
  const confirm=reference?element('label',dialog):null;
  const compared=confirm?element('input',confirm):null;
  if(compared){
    compared.type='checkbox';
    style(compared,{width:'20px',height:'20px',verticalAlign:'middle',accentColor:ink});
    style(confirm,{display:'block',background:'#f1e8d7',padding:'10px',borderRadius:'10px',fontSize:'14px'});
    confirm.append(' راجعت الفراغات والأبعاد والفتحات والأثاث مقابل الأصل. إذا نقص قياس أو عنصر، صحّح المسودة قبل حفظ اللوحة أو طلب الصور.');
    const questions=(Array.isArray(model.meta?.assumptions)?model.meta.assumptions:[]).filter(t=>typeof t==='string'&&/[؟?]/.test(t));
    for(const q of questions)element('p',dialog,q);
  }
  const split='minmax(0,1.35fr) minmax(0,1fr)',pair='repeat(2,minmax(0,1fr))';
  const setup=row(split),title=field(setup,'اسم المشروع','input');
  title.value=options.project||model.meta?.name||'دراسة معمارية';title.maxLength=72;
  const floorBox=field(setup,'الدور');floors.forEach((f,i)=>floorBox.add(new window.Option(f.name,i)));
  const initial=floors.findIndex(f=>'F'+f.level.index===acs.guestViewState?.()?.floorKey);
  floorBox.selectedIndex=Math.max(0,initial);
  // Keep the two angle names legible on a phone, even with native select arrows.
  const bar=row('repeat(auto-fit,minmax(min(158px,100%),1fr))');
  const roomBox=field(bar,'الفراغ'),angleBox=field(bar,'زاوية التصوير');
  angleBox.add(new window.Option('A · مستوى العين','A'));angleBox.add(new window.Option('B · من الزاوية','B'));
  const msg=element('p',dialog);msg.setAttribute('role','status');
  style(msg,{margin:'8px 0',lineHeight:'1.5',fontSize:'14px',overflowWrap:'anywhere'});
  const progress=element('progress',dialog);progress.setAttribute('aria-label','تقدم إعداد اللوحة');style(progress,{width:'100%',accentColor:ink});
  const screen=element('div',dialog);
  style(screen,{textAlign:'center',background:'#ebe7df',overflow:'hidden',borderRadius:'10px'});
  const actions=row(pair),price=row(pair);
  const placement=element('small',dialog,'اختر مكان اللقطة الحالية في اللوحة');
  const shots=row('repeat(3,minmax(0,1fr))');
  const saves=row(pair);
  const board=element('canvas',dialog);board.width=2160;board.height=3840;
  style(board,{width:'100%',height:'auto',border:'1px solid #d8ded6',boxSizing:'border-box'});
  board.setAttribute('aria-label','مخطط الدور والمجسّم المرقّم والخامات والصور');board.setAttribute('role','img');
  const dimensions=element('small',dialog,'PNG  ·  2160 × 3840  ·  9:16');
  style(dimensions,{textAlign:'center',direction:'ltr',display:'block',marginTop:'6px'});
  const cache=new Map(),photos=new Map(),originals=new Set(),layouts=new Map();
  let pending=false,ready=false,current,slots=[],view,chosen,stamp=0;
  const id=()=>roomBox.value+'-'+angleBox.value;
  const cleared=()=>!compared||compared.checked;
  const photoFor=key=>current?.illustration||originals.has(key)?null:photos.get(key);
  const message=(text,problem=false)=>{
    msg.style.color=problem?'#8f3e20':ink;msg.textContent=text;
  };
  const error=e=>message(/[ء-ي]/.test(e?.message)?e.message:'تعذّر تجهيز اللوحة. راجع تفاصيل المخطط أو أعد المحاولة.',true);
  const validNow=()=>{
    if(!dialog.open)return false;
    if(acs.exportModel()===model&&options.current())return true;
    message('تغيّرت النسخة. أعد فتح اللوحة من المشروع الحالي.',true);
    for(const n of dialog.querySelectorAll('button,select,input'))if(n!==close)n.disabled=true;
    board.hidden=true;screen.replaceChildren();progress.hidden=true;
    return false;
  };
  const update=()=>{
    if(!validNow())return;
    const blocked=pending||!cleared()||!ready;
    roomBox.disabled=angleBox.disabled=pending||!ready;
    floorBox.disabled=pending;
    if(compared)compared.disabled=pending;
    if(stage)stage.disabled=pending;
    enhance.hidden=!!current?.illustration||!options.price()||photos.has(id());
    enhance.disabled=blocked||!view||enhance.hidden;
    saveView.disabled=blocked||!view;
    saveBoard.disabled=blocked;
    preview.disabled=!ready;
    for(const b of shots.children)b.disabled=!view||pending;
  };
  const redraw=()=>{
    if(!ready||!validNow())return;
    const stills=slots.map(key=>({...cache.get(key),source:photoFor(key)||cache.get(key).source,photo:!!photoFor(key)}));
    paint(board,title.value.trim()||'دراسة معمارية',current.floor,current.plan,current.iso,stills,!!current.illustration);
    drawSlots();
  };
  function drawSlots(){
    shots.replaceChildren();
    placement.hidden=!slots.length;
    slots.forEach((key,i)=>{
      const active=key===id();
      const b=button(shots,'مكان '+(i+1)+' · ',()=>{
        if(!validNow()||!view||pending||!cache.has(id()))return;
        const before=slots.indexOf(id());
        if(before>=0)slots[before]=slots[i];
        slots[i]=id();redraw();
        shots.children[i]?.focus({preventScroll:true});
      });
      const ref=element('bdi',b,key);ref.dir='ltr';
      b.title=cache.get(key).room.name;
      b.setAttribute('aria-pressed',String(active));
      b.disabled=!view||pending;
      style(b,{background:active?'#daece5':'white',padding:'5px',fontWeight:active?700:400,borderColor:active?ink:'#b7c8c1'});
    });
  }
  const capture=(room,angle)=>{
    const key=room.number+'-'+angle;
    if(!cache.has(key)){
      const img=shot(current.floor.level,room,angle,current.floor.rooms,current.illustration);
      cache.set(key,{source:img,room,angle});
    }
    return cache.get(key).source;
  };
  const switchView=()=>{
    if(!ready||pending||!validNow())return;
    price.replaceChildren();screen.replaceChildren();view=null;message('');
    const key=id(),photo=photoFor(key);
    chosen=current.floor.rooms.find(r=>r.number===roomBox.value);
    try{
      view=capture(chosen,angleBox.value);
      const live=photo||view;
      style(live,{width:'100%',maxWidth:'490px',height:'auto',display:'block',margin:'auto'});
      live.setAttribute('aria-label',chosen.name+' · '+angleBox.selectedOptions[0].textContent);
      screen.append(live);
      message(chosen.number+'  '+angleBox.value+'  ·  '+chosen.name+'  /  '+chosen.en+
        (current.illustration?'  ·  أثاث مقترح للعرض فقط':photo?'  ·  صورة تخيلية':'  ·  لقطة المجسّم'));
      // Restoring the model is a display choice, never a second paid request.
      if(!current.illustration&&photos.has(key)){
        const swap=button(price,photo?'استرجع لقطة المجسّم':'عرض الصورة التخيلية المحفوظة',()=>{
          if(photo)originals.add(key);else originals.delete(key);
          switchView();redraw();
        });
        swap.style.gridColumn='1 / -1';
      }
    }catch(e){error(e);}
    drawSlots();update();
    for(const [k,item] of cache)if(!slots.includes(k)&&k!==key){release(item.source);cache.delete(k);}
  };
  async function save(canvas,name){
    const run=stamp;
    try{
      const data=await toBlob(canvas);
      if(run===stamp&&validNow()&&cleared())download(data,name,dialog);
    }catch(e){if(run===stamp&&validNow())error(e);}
  }
  const saveView=button(actions,'حفظ المنظور',async()=>{
    if(!cleared()||!view||pending||!validNow())return;
    const key=id(),photo=photoFor(key),img=photo||view,out=document.createElement('canvas');
    const badge=current.illustration?52:0;
    out.width=img.naturalWidth||img.width;out.height=(img.naturalHeight||img.height)+88+badge;
    const ctx=out.getContext('2d');
    if(!ctx){error(new Error('تعذّر حفظ المنظور. أعد فتح اللوحة لتوفير الذاكرة.'));return;}
    ctx.fillStyle=paper;ctx.fillRect(0,0,out.width,out.height);ctx.drawImage(img,0,0);
    const base=out.height-badge;
    label(ctx,key+'   /   '+chosen.en,24,base-33,25,out.width*.44,'left',ink,true);
    label(ctx,chosen.name+(current.illustration?'':photo?' · صورة تخيلية للعرض':' · المجسّم'),out.width-24,base-32,26,out.width*.46);
    if(badge){
      ctx.fillStyle='#f1e3cc';ctx.fillRect(0,base,out.width,badge);
      label(ctx,'أثاث مقترح للعرض فقط',out.width/2,base+35,25,out.width-48,'center','#684220',true);
    }
    await save(out,'ACS-'+key+(current.illustration?'-Illustration':photo?'-AI':'')+'.png');release(out);
  });
  const preview=button(saves,'معاينة اللوحة',()=>board.scrollIntoView({block:'center'}));
  const saveBoard=button(saves,'حفظ اللوحة PNG',()=>{
    if(ready&&current&&cleared()&&!pending&&validNow())return save(board,'ACS-Board-'+current.floor.level.index+
      (current.illustration?'-Illustration':'')+'.png');
  });
  const enhance=button(actions,'صورة تخيلية للمنظور',()=>{
    if(current?.illustration||!cleared()||!view||pending||!validNow()||!options.price()||photos.has(id()))return;
    const key=id(),cost=options.price(),source=view;
    price.replaceChildren();
    const note=element('p',price,'سيُرسل هذا المنظور وحده ('+key+') إلى خدمة خارجية. إضاءة '+options.lighting+'، والتكلفة التقريبية '+cost+' للصورة. مجانًا في الفترة التجريبية. قد تختلف الصورة عن المجسّم.');
    style(note,{gridColumn:'1 / -1',fontSize:'14px',margin:0,padding:'10px',background:'#f1e8d7',borderRadius:'10px'});
    const cancel=button(price,'إلغاء',()=>{price.replaceChildren();enhance.focus();});
    button(price,'تأكيد صورة واحدة',async()=>{
      if(current?.illustration||!cleared()||!validNow()||pending||key!==id()||source!==view||photos.has(key))return;
      if(cost!==options.price()){
        price.replaceChildren();update();message('تغيّرت التكلفة أو الإتاحة. راجع العرض قبل التأكيد.',true);return;
      }
      price.replaceChildren();pending=true;update();progress.removeAttribute('value');progress.hidden=false;
      message('جارٍ إعداد الصورة. تجدها في صور المشروع بعد اكتمالها إذا أغلقت اللوحة.');
      try{
        const input=await toBlob(source);
        if(!validNow())return;
        const result=await options.enhance(input);
        if(!validNow())return;
        const img=await decode(result);
        if(!validNow())return;
        photos.set(key,img);
        if(!slots.includes(key))slots[Math.max(0,slots.length-1)]=key;
        redraw();
      }catch(e){if(validNow())error(e);}
      finally{
        pending=false;progress.hidden=true;
        if(validNow()){if(photos.has(key))switchView();else update();}
      }
    });
    cancel.focus({preventScroll:true});price.scrollIntoView({block:'nearest'});
  });
  function clearFloor(){
    for(const item of cache.values())release(item.source);
    release(current?.iso);cache.clear();ready=false;current=null;view=null;
  }
  async function showFloor(){
    const run=++stamp;
    if(ready)layouts.set(current.layout,{slots:slots.slice(),room:roomBox.value,angle:angleBox.value});
    clearFloor();
    const floor=floors[floorBox.selectedIndex],index=floor.level.index;
    const preview=stage&&localStaging();
    const available=preview?.colliders?.some(c=>c.floor==='F'+index);
    if(choice)choice.style.display=available?'block':'none';
    const illustration=stage?.checked&&available?preview:null;
    const layout=index+(illustration?'-suggested':'-source'),saved=layouts.get(layout);
    const active=()=>run===stamp&&validNow();
    price.replaceChildren();shots.replaceChildren();screen.replaceChildren();roomBox.replaceChildren();
    board.hidden=placement.hidden=true;slots=[];update();
    progress.hidden=false;progress.value=0;progress.max=5;
    message('جارٍ إعداد مخطط '+floor.name+'…');
    try{
      const svg=boardPlan(acs.floorPlan2D(floor.level.index,'TECHNICAL'),model,floor.rooms);
      const plan=await decode(new Blob([svg],{type:'image/svg+xml'}));
      if(!active())return;
      message('جارٍ التقاط المجسّم المرقّم…');progress.value=1;await frame();
      if(!active())return;
      const iso=shot(floor.level,null,null,floor.rooms,illustration);
      current={floor,plan,iso,illustration,layout};progress.value=2;
      floor.rooms.forEach(r=>roomBox.add(new window.Option(r.number+' · '+r.name,r.number)));
      const secondary=r=>Number(/Courtyard|Terrace|Garden|Pool|Deck|Bathroom|WC|Stairs|Lift|Corridor|Lobby|Plant|Wash|Storage|Yard|Parking|Balcony/.test(r.en));
      const largest=floor.rooms.filter(r=>roomCamera(r,'A',illustration,index)).sort((a,b)=>secondary(a)-secondary(b)||b.rect[2]*b.rect[3]-a.rect[2]*a.rect[3]);
      const targets=saved?.slots||largest.slice(0,3).map(r=>r.number+'-A');
      if(!saved&&targets.length<3&&largest.length&&roomCamera(largest[0],'B',illustration,index))targets.push(largest[0].number+'-B');
      progress.max=targets.length+2;
      for(const key of targets){
        const [number,angle]=key.split('-'),room=floor.rooms.find(r=>r.number===number);
        message('جارٍ التقاط '+room.name+' · '+(slots.length+1)+' من '+targets.length+'…');
        await frame();if(!active())return;
        capture(room,angle);slots.push(key);progress.value++;
      }
      roomBox.value=saved?.room||largest[0]?.number||floor.rooms[0].number;
      angleBox.value=saved?.angle||'A';
      ready=true;switchView();redraw();board.hidden=false;
    }catch(e){
      if(!active())return;
      clearFloor();error(e);update();
      button(price,'إعادة المحاولة',showFloor);
    }finally{if(run===stamp)progress.hidden=true;}
  }
  if(compared)compared.onchange=()=>{price.replaceChildren();update();};
  if(stage)stage.onchange=()=>{if(!pending&&validNow())showFloor();};
  style(saveBoard,{background:ink,color:'white',fontWeight:700});
  roomBox.onchange=angleBox.onchange=switchView;title.onchange=redraw;floorBox.onchange=showFloor;
  dialog.addEventListener('close',()=>{stamp++;clearFloor();release(board);photos.clear();dialog.remove();},{once:true});
  dialog.showModal();close.focus();await showFloor();
}
