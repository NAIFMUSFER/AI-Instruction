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

// Imported ACS furniture is centred. Rack and workstation origins, like rooms, start at the corner.
function footprints(r){
  const list=[];
  for(const key of ['furniture','objects','stations','racks']){
    for(const a of r[key]||[]){
      if(valid(a?.rect)){list.push(a.rect);continue;}
      if(!a||a.form||a.stair_provenance||![a.x,a.z,a.w,a.d,a.rot??0].every(finite)||a.w<=0||a.d<=0||a.rot%90)continue;
      const [w,d]=a.rot%180?[a.d,a.w]:[a.w,a.d],middle=r.centred&&(key==='objects'||key==='furniture');
      if(!middle&&a.rot)continue;
      const pitch=key==='stations'&&finite(a.pitch)&&a.pitch>0?a.pitch:0;
      for(let i=0;i<(pitch?Math.min(60,a.count||1):1);i++)
        list.push([r.rect[0]+a.x-(middle?w/2:0)+(a.dir==='z'?0:i*pitch),r.rect[1]+a.z-(middle?d/2:0)+(a.dir==='z'?i*pitch:0),w,d]);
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

export function roomCamera(room,angle){
  const [x,z,w,d]=room.rect;
  if(Math.min(w,d)<1.2)return null;
  const items=footprints(room);
  const available=([a,b])=>!items.some(([i,j,u,v])=>a>i-.15&&a<i+u+.15&&b>j-.15&&b<j+v+.15);
  const corners=[[.12,.12],[.88,.88],[.12,.88],[.88,.12]].map(([i,j])=>[x+w*i,z+d*j]);
  const axial=w>d?[[x+.4,z+d/2],[x+w-.4,z+d/2]]:[[x+w/2,z+.4],[x+w/2,z+d-.4]];
  const extra=[];
  for(const i of [.21,.35,.5,.65,.79])for(const j of [.21,.35,.5,.65,.79])extra.push([x+w*i,z+d*j]);
  const focus=items.slice().sort((p,q)=>q[2]*q[3]-p[2]*p[3])[0];
  const target=focus?[focus[0]+focus[2]/2,focus[1]+focus[3]/2]:[x+w/2,z+d/2];
  const distance=([i,j])=>Math.hypot(i-target[0],j-target[1]);
  // Compare both ends before picking an axis. Facing the largest item
  // from its nearest side can leave the lens looking at a blank panel.
  const a=[...axial.sort((p,q)=>distance(q)-distance(p)),...corners.sort((p,q)=>distance(q)-distance(p)),...extra].find(available);
  if(!a)return null;
  const length=([i,j])=>Math.hypot(i-a[0],j-a[1]);
  const pos=angle==='B'?[...corners,...extra].filter(p=>available(p)&&length(p)>.5).sort((p,q)=>length(q)-length(p))[0]:a;
  if(!pos)return null;
  let center=[x+w/2,z+d/2];
  if(angle==='A'&&focus&&length(target)>.8)center=target;
  if(Math.hypot(pos[0]-center[0],pos[1]-center[1])<.2)center=corners[0];
  return {pos,center};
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
export function boardFurnishings(level,rows,y,meshes,build){
  const details=furnitureDetails(level,rows,y,meshes);
  if(!details)return null;
  const {rooms,hide}=details;
  const detail=build({rooms,site:[]},{seed:23,detail:1,scheme:'warm'});
  if(detail.stats.items!==hide.length){detail.dispose();return null;}
  for(const m of hide)m.visible=false;
  return detail;
}

// Capture on a separate camera. The caller restores the live viewer synchronously.
export function boardShot(T,scene,renderer,model,level,room,angle,rows){
  const y=finite(level.elevation)?level.elevation:level.index===0?0:level.index*model.floor_height;
  const h=model.wall_h||model.floor_height;
  if(!finite(y)||!finite(h)||h<1.6)throw new Error('راجع منسوب الدور وارتفاع الجدران في النموذج.');
  const w=room?1440:1920,d=room?960:1250;
  let camera;
  if(room){
    const view=roomCamera(room,angle);
    if(!view)throw new Error('لم يتوفر موضع كاميرا واضح في هذا الفراغ. اختر فراغًا أكبر.');
    camera=new T.PerspectiveCamera(57,w/d,.04,2000);
    camera.setViewOffset(w,d,0,Math.round(d*.07),w,d); // less ceiling, verticals stay parallel
    camera.position.set(view.pos[0],y+1.5,view.pos[1]);
    camera.lookAt(view.center[0],y+1.5,view.center[1]);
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
  const out=document.createElement('canvas');out.width=w;out.height=d;
  const ctx=out.getContext('2d');ctx.drawImage(renderer.domElement,0,0,w,d);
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
  c.textAlign=align;c.direction=align==='left'?'ltr':'rtl';c.fillStyle=color;c.fillText(String(v),x,y,width);
}
function fit(c,img,x,y,w,h){
  const s=Math.min(w/img.width,h/img.height);
  c.drawImage(img,x+(w-s*img.width)/2,y+(h-s*img.height)/2,img.width*s,img.height*s);
}
function paint(canvas,title,floor,plan,iso,stills){
  const c=canvas.getContext('2d');c.setTransform(2,0,0,2,0,0);
  c.fillStyle=paper;c.fillRect(0,0,1080,1920);
  const rule=y=>{c.fillStyle='#cdc9be';c.fillRect(52,y,976,1);};
  label(c,'A C S    /    ARCHITECTURAL STUDY',52,58,17,420,'left',accent,true);
  label(c,'دراسة تصوّرية     /     '+floor.name,1028,58,21,475);
  rule(84);label(c,title,1028,151,47,765,'right',ink,true);
  label(c,'01    PLAN',52,149,24,185,'left',ink,true);
  c.fillStyle='#fffdf8';c.fillRect(52,190,545,725);fit(c,plan,55,195,539,715);
  label(c,'دليل الفراغات',1024,213,24,215,'right',ink,true);
  label(c,'ROOM INDEX',623,210,17,140,'left',accent);
  const row=Math.min(49,674/floor.rooms.length);
  floor.rooms.forEach((r,i)=>{
    const cy=233+row*(i+.67),sz=Math.min(18,row*.58);
    c.fillStyle='#ddd8cf';c.fillRect(623,cy+row*.29,405,1);
    label(c,r.number,1023,cy,sz,40,'right',accent,true);
    label(c,r.name,977,cy,sz,193);label(c,r.en,623,cy,sz*.92,147,'left');
  });
  rule(947);
  label(c,'02    ISOMETRIC',52,990,21,220,'left',ink,true);
  label(c,'المناظير الداخلية',1028,992,23,260,'right',ink,true);
  fit(c,iso,52,1010,636,520);
  label(c,'مجسّم مكشوف   /   الأرقام تطابق دليل الفراغات',370,1560,18,590,'center');
  const height=570/stills.length;
  stills.forEach(({source,room,angle,photo},i)=>{
    const y=1010+i*height;
    fit(c,source,706,y,322,height-43);
    label(c,room.number+'  '+angle,710,y+height-14,17,59,'left',accent,true);
    label(c,room.name,1028,y+height-14,17,148);
    label(c,photo?'تخيلية':'المجسّم',861,y+height-14,14,78,'right',accent);
  });
  rule(1602);label(c,'03    FINISHES',52,1642,20,250,'left',ink,true);
  label(c,'مقترح خامات وألوان معاصرة',1028,1643,22,510,'right',ink,true);
  swatches.forEach(([hex,ar,en],i)=>{
    const x=52+i*164;
    c.fillStyle=hex;c.fillRect(x,1669,152,60);
    label(c,ar,x+76,1759,17,148,'center');label(c,en+'  '+hex,x,1788,14,151,'left');
  });
  rule(1816);
  label(c,'للعرض فقط. الأبعاد والفتحات تُراجع في المخطط الأصلي.',52,1874,17,685,'left');
  label(c,'توقيع المصمّم  ___________',1028,1874,17,290);
}

const button=(p,text,action)=>{
  const b=document.createElement('button');b.type='button';
  Object.assign(b.style,{minHeight:'44px',padding:'6px 12px',borderRadius:'10px',border:'1px solid #b7c8c1',background:'white',color:ink,cursor:'pointer'});b.textContent=text;b.onclick=action;p.append(b);return b;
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
function select(parent,label){
  const node=element('select',parent);node.setAttribute('aria-label',label);
  node.style.maxWidth='100%';node.style.minHeight='44px';return node;
}
export async function openPresentationBoard(acs,options,shot){
  const model=acs.exportModel(),floors=boardFloors(model);
  const dialog=element('dialog',document.body);dialog.dir='rtl';dialog.id='acsPresentationBoard';
  dialog.setAttribute('aria-label','لوحة عرض معمارية');
  Object.assign(dialog.style,{background:paper,color:ink,width:'min(700px,96vw)',maxWidth:'96vw',padding:'14px',
    maxHeight:'94dvh',overflow:'auto',border:'1px solid #c7d0ca',borderRadius:'18px',margin:'auto'});
  const line=()=>{
    const l=element('div',dialog);
    Object.assign(l.style,{display:'flex',flexWrap:'wrap',gap:'8px',alignItems:'center',justifyContent:'space-between',marginBottom:'10px'});
    return l;
  };
  const header=line();element('strong',header,'لوحة عرض معمارية');const close=button(header,'إغلاق',()=>dialog.close());
  const info=element('p',dialog,'إعداد اللوحة وحفظها مجانًا. تفاصيل الأثاث والخامات تصوّرية. اختر الدور والفراغ وزاوية التصوير. احفظ اللوحة قبل إغلاقها. الصور التخيلية اختيارية وقد تختلف عن المخطط.');
  const reference=model.meta?.acs_plan_source||options.fromDrawing;
  const confirm=reference?element('label',dialog):null;
  const compared=confirm?element('input',confirm):null;
  if(compared){
    compared.type='checkbox';
    confirm.append(' راجعت الفراغات والأبعاد والفتحات والأثاث مقابل الأصل. إذا نقص قياس أو عنصر، صحّح المسودة قبل حفظ اللوحة أو طلب الصور.');
    const questions=(Array.isArray(model.meta?.assumptions)?model.meta.assumptions:[]).filter(t=>typeof t==='string'&&/[؟?]/.test(t));
    for(const q of questions)element('p',dialog,q);
  }
  const setup=line(),title=element('input',setup);title.setAttribute('aria-label','اسم المشروع');
  title.value=options.project||model.meta?.name||'دراسة معمارية';title.maxLength=72;title.style.maxWidth='100%';
  const floorBox=select(setup,'الدور');floors.forEach((f,i)=>floorBox.add(new window.Option(f.name,i)));
  const initial=floors.findIndex(f=>'F'+f.level.index===acs.guestViewState?.()?.floorKey);
  floorBox.selectedIndex=Math.max(0,initial);
  const bar=line(),roomBox=select(bar,'الفراغ'),angleBox=select(bar,'زاوية التصوير');
  angleBox.add(new window.Option('A · مستوى العين','A'));angleBox.add(new window.Option('B · من الزاوية','B'));
  const msg=element('p',dialog);msg.setAttribute('role','status');
  const screen=element('div',dialog);screen.style.textAlign='center';
  const actions=line(),price=line();element('small',dialog,'حدّد مكان اللقطة الحالية في اللوحة');const shots=line();
  shots.style.justifyContent='flex-start';let pending=false,current,slots=[],view,chosen,stamp=0;
  const board=element('canvas',dialog);board.width=2160;board.height=3840;board.style.width='100%';board.style.height='auto';
  board.setAttribute('aria-label','مخطط الدور والمجسّم المرقّم والخامات والصور');board.setAttribute('role','img');
  const photos=new Map(),cache=new Map();
  const cleared=()=>!compared||compared.checked;
  const validNow=()=>dialog.open&&acs.exportModel()===model&&options.current();
  const error=e=>{msg.textContent=e?.message||'تعذّر تجهيز اللوحة. راجع تفاصيل المخطط.';};
  const id=()=>roomBox.value+'-'+angleBox.value;
  const redraw=()=>{
    if(!validNow()||!current)return;
    const stills=slots.map(key=>({...cache.get(key),source:photos.get(key)||cache.get(key).source,photo:photos.has(key)}));
    paint(board,title.value,current.floor,current.plan,current.iso,stills);
    shots.replaceChildren();
    slots.forEach((key,i)=>button(shots,'مكان '+(i+1)+' · '+key,()=>{
      if(!cache.has(id()))return;
      const before=slots.indexOf(id());
      if(before>=0)slots[before]=slots[i];slots[i]=id();redraw();
    }));
  };
  const capture=(room,angle)=>{
    const key=room.number+'-'+angle;
    if(!cache.has(key)){
      const img=shot(current.floor.level,room,angle,current.floor.rooms);
      cache.set(key,{source:img,room,angle});
    }
    return cache.get(key).source;
  };
  const switchView=()=>{
    if(!current||pending||!validNow())return;
    price.replaceChildren();screen.replaceChildren();view=null;msg.textContent='';
    chosen=current.floor.rooms.find(r=>r.number===roomBox.value);
    try{
      view=capture(chosen,angleBox.value);
      const live=photos.get(id())||view;
      Object.assign(live.style,{width:'100%',maxWidth:'458px',height:'auto'});
      screen.append(live);msg.textContent=chosen.number+'  '+angleBox.value+'  ·  '+chosen.name+'  /  '+chosen.en+(photos.has(id())?'  ·  صورة تخيلية':'  ·  لقطة المجسّم');
      if(photos.has(id()))button(price,'استرجع لقطة المجسّم',()=>{photos.delete(id());switchView();redraw();});
    }catch(e){error(e);}
    enhance.disabled=!cleared()||!view||!options.price()||photos.has(id());
    saveView.disabled=!cleared()||!view;
    for(const key of cache.keys())if(!slots.includes(key)&&key!==id()&&!photos.has(key))cache.delete(key);
  };
  const saveView=button(actions,'حفظ المنظور',async()=>{
    if(!cleared()||!view||!validNow())return;
    const key=id(),photo=photos.get(key);
    const img=photo||view,out=document.createElement('canvas');
    out.width=img.naturalWidth||img.width;out.height=(img.naturalHeight||img.height)+88;
    const ctx=out.getContext('2d');
    ctx.fillStyle=paper;ctx.fillRect(0,0,out.width,out.height);ctx.drawImage(img,0,0);
    label(ctx,key+'   /   '+chosen.en,24,out.height-33,25,out.width*.44,'left',ink,true);
    label(ctx,chosen.name+(photo?' · صورة تخيلية':' · المجسّم'),out.width-24,out.height-32,26,out.width*.46);
    download(await toBlob(out),'ACS-'+key+(photo?'-AI':'')+'.png',dialog);
  });
  const saveBoard=button(actions,'حفظ اللوحة PNG',async()=>{
    if(current&&cleared()&&validNow())download(await toBlob(board),'ACS-Board-'+current.floor.level.index+'.png',dialog);
  });
  const enhance=button(actions,'صورة تخيلية للمنظور',()=>{
    if(!cleared()||!view||pending||!validNow()||!options.price())return;
    const key=id(),cost=options.price(),preview=view;
    price.replaceChildren();
    element('p',price,'سيُرسل هذا المنظور وحده ('+key+') إلى خدمة خارجية. إضاءة '+options.lighting+'، والتكلفة التقريبية '+cost+' للصورة. مجانًا في الفترة التجريبية. قد تختلف الصورة عن المجسّم.');
    button(price,'إلغاء',()=>price.replaceChildren());
    button(price,'تأكيد صورة واحدة',async()=>{
      if(!cleared()||!validNow()||pending||key!==id()||preview!==view||cost!==options.price())return;
      price.replaceChildren();pending=true;msg.textContent='جارٍ إعداد الصورة لهذه اللقطة…';
      const controls=[roomBox,angleBox,floorBox,enhance,compared].filter(Boolean);
      controls.forEach(n=>n.disabled=true);
      try{
        const input=await toBlob(preview);
        if(!validNow())return;
        const result=await options.enhance(input);
        if(!validNow())return;
        const img=await decode(result);
        if(!validNow())return;
        photos.set(key,img);
        if(!slots.includes(key))slots[slots.length-1]=key;
        redraw();
      }catch(e){error(e);}
      finally{pending=false;controls.forEach(n=>n.disabled=false);if(photos.has(key))switchView();}
    });
  });
  async function showFloor(){
    const run=++stamp;
    const floor=floors[floorBox.selectedIndex];
    current=null;view=null;price.replaceChildren();shots.replaceChildren();screen.replaceChildren();roomBox.replaceChildren();
    board.hidden=true;saveBoard.disabled=saveView.disabled=enhance.disabled=true;cache.clear();
    msg.textContent='جارٍ إعداد اللوحة من بيانات الدور…';
    try{
      const svg=boardPlan(acs.floorPlan2D(floor.level.index,'TECHNICAL'),model,floor.rooms);
      const plan=await decode(new Blob([svg],{type:'image/svg+xml'}));
      if(!validNow()||run!==stamp)return;
      const iso=shot(floor.level,null,null,floor.rooms);
      current={floor,plan,iso};slots=[];
      floor.rooms.forEach(r=>roomBox.add(new window.Option(r.number+' · '+r.name+' / '+r.en,r.number)));
      const secondary=r=>Number(/Courtyard|Terrace|Garden|Bathroom|WC|Stairs|Lift|Corridor|Lobby|Plant|Wash|Storage|Yard|Parking|Balcony/.test(r.en));
      const largest=floor.rooms.filter(r=>roomCamera(r,'A')).sort((a,b)=>secondary(a)-secondary(b)||b.rect[2]*b.rect[3]-a.rect[2]*a.rect[3]);
      for(const r of largest.slice(0,3)){
        capture(r,'A');slots.push(r.number+'-A');
      }
      if(!slots.length)throw new Error('تعذّر اختيار زاوية داخلية آمنة لهذا الدور.');
      roomBox.value=largest[0].number;angleBox.value='A';
      switchView();redraw();board.hidden=false;saveBoard.disabled=!cleared();
    }catch(e){current=null;error(e);}
  }
  if(compared)compared.onchange=()=>{saveBoard.disabled=!current||!cleared();switchView();};
  info.style.fontSize='14px';
  for(const n of dialog.querySelectorAll('input:not([type=checkbox]),select'))Object.assign(n.style,{minHeight:'44px',padding:'6px 12px',borderRadius:'10px',border:'1px solid #b7c8c1',background:'white',color:ink});
  Object.assign(saveBoard.style,{background:ink,color:'white'});
  roomBox.onchange=angleBox.onchange=switchView;title.oninput=redraw;floorBox.onchange=showFloor;
  dialog.addEventListener('close',()=>{cache.clear();photos.clear();dialog.remove();},{once:true});
  dialog.showModal();close.focus();await showFloor();
}
