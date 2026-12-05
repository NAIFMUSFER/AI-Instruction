// Staging plan: which furniture goes where, as plain data (no three.js, no DOM).
//
// Staging is PRESENTATION ONLY. It dresses a space so a visitor reads it as a room; it is
// never written to the model, never exported and never counted. Two rules follow from that:
//   1. Where the model already holds furniture objects in a space, those objects are the
//      layout: they are only drawn better (`given` items keep the model's place and size) and
//      the plan adds soft dressing around them (rug, curtains, plants, lights).
//   2. Operational spaces of industrial buildings (storage zones, cold stores, docks, yards)
//      get nothing: racks, pallets and equipment there are engineering quantities, so the
//      viewer may redraw what the design holds but must not invent any.
//
// A space is furnished by what it IS (its kind), whatever the building: a living room in a
// villa, a flat or a chalet is the same living room. The building type only decides which
// spaces count as dwelling/office spaces and which are operational.
//
// Units: metres. A room's own frame: x from its west edge (0..w), z from its north edge
// (0..d), y up from its floor. An item's `rot` is its turn about y (radians); an item with
// rot 0 has its back to the north wall and faces south (+z).

export const STAGING_PLAN_VERSION='acs-staging-plan/1';

const EDGES=['N','S','W','E'];
const OPPOSITE={N:'S',S:'N',W:'E',E:'W'};
const ROT={N:0,S:Math.PI,W:Math.PI/2,E:-Math.PI/2};
const EPS=1e-6,STEP=.05;

// ------------------------------------------------------------------ kinds ----
// The model's roles first (exact), then words in the room's name (Arabic or English) for
// designs whose roles are free text. Order matters: the first match wins.
const ROLE_KIND={
  living:'living',family:'living',family_room:'living',lounge:'living',rest_area:'living',
  majlis:'majlis',guest_majlis:'majlis',
  dining:'dining',dining_room:'dining',
  bedroom:'bedroom',master_bedroom:'master',master:'master',guest_bedroom:'bedroom',kids_bedroom:'bedroom',
  maid_room:'single_bedroom',driver_room:'single_bedroom',guard_room:'single_bedroom',
  kitchen:'kitchen',pantry:'kitchen',kitchenette:'kitchen',
  bathroom:'bathroom',toilet:'bathroom',wc:'bathroom',toilet_male:'bathroom',toilet_female:'bathroom',powder_room:'bathroom',
  washroom:'washroom',wash:'washroom',
  laundry:'laundry',storage:'storage',store:'storage',dressing:'dressing',closet:'dressing',
  entrance:'entrance',foyer:'entrance',lobby:'lobby',reception:'lobby',
  corridor:'corridor',hall:'corridor',circulation:'corridor',bed_corridor:'corridor',
  office:'office',study:'office',inventory_office:'office',manager_office:'office',
  open_office:'open_office',meeting_room:'meeting',meeting:'meeting',
  balcony:'balcony',terrace:'terrace',porch:'porch',
  exam_room:'exam',treatment_room:'exam',patient_room:'patient',ward:'patient',
  prayer_room:'prayer',prayer:'prayer',
  retail:'retail',shop:'retail',showroom:'retail',sales:'retail',
  stairs:null,stair:null,elevator:null,lift:null,roof_deck:null,garage:null,parking:null,mep:null,shaft:null,
};
const NAME_KIND=[
  [/ماستر|رئيسي[ةه]?\s*نوم|master/i,'master'],
  [/خادم|سائق|حارس|maid|driver|guard/i,'single_bedroom'],
  [/نوم|bed\s?room|bedroom/i,'bedroom'],
  [/مجلس|majlis|ديواني[ةه]/i,'majlis'],
  [/معيش[ةه]|صال[ةه]\s*(عائلي|جلوس|المعيش)|جلوس|living|family|lounge/i,'living'],
  [/طعام|سفر[ةه]|dining/i,'dining'],
  [/مطبخ|kitchen|pantry/i,'kitchen'],
  [/مغاسل|مغسل[ةه]|washroom/i,'washroom'],
  [/حمام|دور[ةه]\s*مياه|toilet|bath|wc/i,'bathroom'],
  [/غسيل|laundry/i,'laundry'],
  [/ملابس|dressing|closet/i,'dressing'],
  [/مخزن|مستودع|store|storage/i,'storage'],
  [/مصل[ىي]|prayer/i,'prayer'],
  [/اجتماع|meeting/i,'meeting'],
  [/مكتب|office|study/i,'office'],
  [/بهو|استقبال|lobby|reception/i,'lobby'],
  [/مدخل|entrance|foyer/i,'entrance'],
  [/ممر|موزع|corridor|hall/i,'corridor'],
  [/شرف[ةه]|بلكون|balcony/i,'balcony'],
  [/تراس|جلس[ةه]\s*خارجي|terrace|patio/i,'terrace'],
  [/صال[ةه]/i,'living'],
];
// In an industrial building only these kinds are dressed; every other space is operational.
const INDUSTRIAL_DRESSED=new Set(['office','open_office','meeting','lobby','bathroom','washroom','kitchen','living','prayer','corridor']);
const INDUSTRIAL_TYPE=/warehouse|industrial|logistic|cold|factory|مستودع|مصنع|تبريد/i;
const OPERATIONAL_ROLE=/storage|cold|receiving|shipping|staging|packing|outbound|inbound|dock|yard|court|expansion|equipment|charging|sorting|picking|production|mep/i;

export function isIndustrial(buildingType){return INDUSTRIAL_TYPE.test(String(buildingType||''));}

// The kind of a space, or null when it must stay as the model drew it.
export function spaceKind(room,buildingType=''){
  const role=String(room?.role||'').trim().toLowerCase(),name=String(room?.name||'');
  const industrial=isIndustrial(buildingType);
  if(industrial&&OPERATIONAL_ROLE.test(role))return null;
  let kind;
  if(Object.hasOwn(ROLE_KIND,role))kind=ROLE_KIND[role];
  else kind=(NAME_KIND.find(([re])=>re.test(name))||[])[1]??null;
  // a role says what a room is, its name which one: «غرفة نوم ماستر» with role bedroom
  if(kind==='bedroom'&&/ماستر|رئيسي|master/i.test(name))kind='master';
  if(kind==='storage'&&industrial)return null;
  if(industrial&&kind&&!INDUSTRIAL_DRESSED.has(kind))return null;
  return kind??null;
}

// ------------------------------------------------------------------ seeds ----
export function seedOf(text){let h=2166136261;for(const ch of String(text)){h^=ch.codePointAt(0);h=Math.imul(h,16777619);}return h>>>0;}
export function seeded(seed){let a=(seed>>>0)||1;return()=>{a=a+0x6D2B79F5|0;let t=Math.imul(a^a>>>15,1|a);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296;};}

// ---------------------------------------------------------------- planner ----
const clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
// The turn that makes an item at (x,z) face the point (tx,tz).
const face=(x,z,tx,tz)=>Math.atan2(tx-x,tz-z);
const overlaps=(a,b,pad=0)=>a[0]<b[2]-EPS+pad&&a[2]>b[0]+EPS-pad&&a[1]<b[3]-EPS+pad&&a[3]>b[1]+EPS-pad;

export class Plan{
  constructor(room){
    this.w=room.w;this.d=room.d;this.h=room.h||3;this.m=room.inset??.12;
    this.items=[];this.solid=[];this.keep=[];this.open={N:[],S:[],W:[],E:[]};
    for(const door of room.doors||[]){
      const e=door.edge,c=door.offset,half=(door.width||.9)/2;if(!this.open[e])continue;
      this.open[e].push({a:c-half,b:c+half,door:true});
      // the way through a door stays clear a full step into the room; through a wide opening
      // people walk down its middle
      const way=2*half<=1.3?2*half+.24:Math.max(1.3,2*half*.8);
      this.keep.push(this.box(e,c,.5,way,1));
    }
    for(const win of room.windows||[]){
      const e=win.edge,c=win.offset,half=(win.width||1.2)/2;if(!this.open[e])continue;
      const sill=win.sill??.9;
      this.open[e].push({a:c-half,b:c+half,door:false,sill,top:sill+(win.height||1.4),c,width:2*half});
    }
  }
  len(e){return e==='N'||e==='S'?this.w:this.d;}
  depth(e){return e==='N'||e==='S'?this.d:this.w;}
  at(e,u,q){return e==='N'?[u,q]:e==='S'?[u,this.d-q]:e==='W'?[q,u]:[this.w-q,u];}
  box(e,u,q,len,dep){const[x,z]=this.at(e,u,q),ns=e==='N'||e==='S',hx=(ns?len:dep)/2,hz=(ns?dep:len)/2;return[x-hx,z-hz,x+hx,z+hz];}
  inside(b,m=this.m){return b[0]>=m-EPS&&b[1]>=m-EPS&&b[2]<=this.w-m+EPS&&b[3]<=this.d-m+EPS;}
  free(b){return this.inside(b)&&!this.keep.some(k=>overlaps(b,k))&&!this.solid.some(s=>overlaps(b,s));}
  hasDoor(e){return this.open[e].some(o=>o.door);}
  windows(e){return this.open[e].filter(o=>!o.door);}
  // May something `height` tall stand against wall e between a and b?
  wallClear(e,a,b,{windows='avoid',height=1}={}){
    return !this.open[e].some(o=>{
      if(a>=o.b+(o.door?.1:0)||b<=o.a-(o.door?.1:0))return false;
      if(o.door)return true;
      return windows==='avoid'||(windows==='under'&&o.sill<height-.02);
    });
  }
  // Free stretches of wall e for something `dep` deep. `opt.front` asks for that much more
  // room before it, clear of furniture (a wardrobe's doors, a drawer).
  intervals(e,dep,opt={}){
    const out=[],L=this.len(e),front=opt.front||0;let start=null;
    for(let u=this.m;u<L-this.m-EPS;u+=STEP){
      const b=Math.min(u+STEP,L-this.m),fb=front?this.box(e,(u+b)/2,this.m+dep+front/2,b-u,front):null;
      const ok=this.wallClear(e,u,b,opt)&&this.free(this.box(e,(u+b)/2,this.m+dep/2,b-u,dep))&&!(fb&&this.solid.some(s=>overlaps(fb,s)));
      if(ok&&start===null)start=u;
      if(!ok&&start!==null){out.push([start,u]);start=null;}
    }
    if(start!==null)out.push([start,L-this.m]);
    return out.filter(([a,b])=>b-a>=.3);
  }
  // Where along wall e something `len` long fits, nearest to `prefer` (default: mid wall).
  span(e,len,dep,opt={}){
    const prefer=opt.prefer??this.len(e)/2;let best=null;
    for(const[a,b]of this.intervals(e,dep,opt)){
      if(b-a<len-EPS)continue;
      const c=clamp(prefer,a+len/2,b-len/2),cost=Math.abs(c-prefer);
      if(!best||cost<best.cost)best={c,cost};
    }
    return best?best.c:null;
  }
  // Put an item with its back to wall e, centred at u along it.
  put(kind,e,u,len,dep,extra={}){
    const q=this.m+dep/2+(extra.gap||0),[x,z]=this.at(e,u,q);
    const item={kind,x,z,w:len,d:dep,rot:ROT[e],edge:e,...extra};delete item.gap;
    this.items.push(item);
    if(!extra.soft)this.solid.push([...this.box(e,u,q,len,dep),extra.h??1]);
    return item;
  }
  // Put an item anywhere, if its footprint is free (soft items only need to be inside).
  float(kind,x,z,w,d,rot=0,extra={}){
    const quarter=Math.abs(Math.sin(rot))>.99,square=Math.abs(Math.sin(2*rot))<.02;
    const hx=square?(quarter?d:w)/2:Math.hypot(w,d)/2*.8,hz=square?(quarter?w:d)/2:hx;
    const b=[x-hx,z-hz,x+hx,z+hz];
    if(extra.soft?!this.inside(b,.02):!this.free(b))return null;
    const item={kind,x,z,w,d,rot,...extra};this.items.push(item);
    if(!extra.soft)this.solid.push([...b,extra.h??1]);
    return item;
  }
  // A rug: clipped to the room, never a reason to move anything.
  rug(x,z,w,d,rot=0,extra={}){
    const quarter=Math.abs(Math.sin(rot))>.99;let rw=quarter?d:w,rd=quarter?w:d;
    const x0=Math.max(x-rw/2,this.m+.1),x1=Math.min(x+rw/2,this.w-this.m-.1),z0=Math.max(z-rd/2,this.m+.1),z1=Math.min(z+rd/2,this.d-this.m-.1);
    if(x1-x0<.9||z1-z0<.9)return null;
    const item={kind:'rug',x:(x0+x1)/2,z:(z0+z1)/2,w:x1-x0,d:z1-z0,rot:0,soft:true,...extra};this.items.push(item);return item;
  }
  // Something hung on wall e (no footprint).
  hang(kind,e,u,y,w,h,extra={}){
    if(!this.wallClear(e,u-w/2,u+w/2,{windows:'avoid'}))return null;
    const[x,z]=this.at(e,u,this.m);const item={kind,x,z,y,w,h,rot:ROT[e],edge:e,wall:true,...extra};this.items.push(item);return item;
  }
  // A free corner, the one farthest from the door first.
  corner(size=.5){
    const m=this.m+size/2+.05,k=this.keep[0],from=k?[(k[0]+k[2])/2,(k[1]+k[3])/2]:[this.w/2,this.d/2];
    const all=[[m,m],[this.w-m,m],[m,this.d-m],[this.w-m,this.d-m]].sort((a,b)=>Math.hypot(b[0]-from[0],b[1]-from[1])-Math.hypot(a[0]-from[0],a[1]-from[1]));
    for(const[x,z]of all){const b=[x-size/2,z-size/2,x+size/2,z+size/2];if(this.free(b))return[x,z];}
    return null;
  }
  walls(score){return EDGES.map(e=>({e,s:score(e)})).sort((a,b)=>b.s-a.s).map(x=>x.e);}
}

// ---------------------------------------------------------------- dressing ----
// The room's finishes: a plastered ceiling (a dropped band with hidden light in the main
// rooms of a home) and, in a home's dry rooms, a warm stone floor.
const TRAY=new Set(['living','majlis','dining','bedroom','master','single_bedroom','entrance','lobby']);
const WET=new Set(['bathroom','washroom','laundry']);
function finishes(p,kind,industrial){
  const w=p.w-2*p.m+.05,d=p.d-2*p.m+.05,side=Math.min(w,d);
  p.tray=!industrial&&TRAY.has(kind)&&side>=2.9&&p.h>=2.7?{band:Math.min(.55,Math.max(.36,side*.13)),drop:.13}:null;
  p.items.push({kind:'ceiling',x:p.w/2,z:p.d/2,y:p.h,w,d,rot:0,ceiling:true,soft:true,finish:true,...(p.tray?{tray:true,...p.tray}:{})});
  if(!industrial&&!WET.has(kind))p.items.push({kind:'floor',x:p.w/2,z:p.d/2,w,d,rot:0,soft:true,finish:true});
}
// The design's own light points, each drawn as a fitting where the design put it: a flush
// lamp for a light, a downlight for a spot. A lamp already hung there (over a dining table)
// stands for the point. The viewer hides the point's plain marker while this is shown.
function ownLights(p,points=[]){
  const t=p.tray,edge=t?p.m+t.band:0,out=[];
  for(const l of points){
    const hung=p.items.find(i=>i.kind==='pendant'&&Math.hypot(i.x-l.x,i.z-l.z)<.8);
    if(hung){if(hung.point===undefined)hung.point=l.index;out.push(l);continue;}
    const under=t&&(l.x<edge||l.x>p.w-edge||l.z<edge||l.z>p.d-edge);
    p.items.push({kind:l.type==='spot'?'downlight':'ceiling_lamp',x:l.x,z:l.z,y:p.h-.012-(under?t.drop:0),ceiling:true,soft:true,given:true,point:l.index});
    out.push(l);
  }
  return out;
}
function lights(p,spacing=2,own=[]){
  const nx=Math.max(1,Math.round(p.w/spacing)),nz=Math.max(1,Math.round(p.d/spacing)),t=p.tray,edge=t?p.m+t.band:0;
  for(let i=0;i<nx;i++)for(let k=0;k<nz;k++){
    const x=(i+.5)*p.w/nx,z=(k+.5)*p.d/nz,under=t&&(x<edge||x>p.w-edge||z<edge||z>p.d-edge);
    if(own.some(l=>Math.hypot(l.x-x,l.z-z)<.5))continue;   // the design's own fitting hangs here
    p.items.push({kind:'downlight',x,z,y:p.h-.012-(under?t.drop:0),ceiling:true,soft:true});
  }
}
function curtains(p){
  for(const e of EDGES)for(const win of p.windows(e)){
    if(win.sill>1.25||win.top-win.sill<.9||win.width<.8)continue;
    const top=Math.min(p.h-(p.tray?.22:.06),win.top+.22),[x,z]=p.at(e,win.c,p.m+.05);
    // a panel hangs to the floor, stops above low furniture standing under it, and is left
    // out where something tall stands in its place
    const drop=side=>{const b=p.box(e,win.c+side*(win.width/2+.16),p.m+.1,.36,.2);let y=.03;for(const s of p.solid)if(overlaps(b,s))y=Math.max(y,(s[4]||1)+.04);return y>win.sill+.2?null:y;};
    const left=drop(-1),right=drop(1);if(left===null&&right===null)continue;
    p.items.push({kind:'curtain',x,z,w:win.width,rot:ROT[e],edge:e,top,left,right,sill:win.sill,soft:true,wall:true});
  }
}
function plant(p,size=.5,extra={}){const c=p.corner(size);if(c)p.float('plant',c[0],c[1],size,size,0,{h:1.5,...extra});}

// ---------------------------------------------------------------- stagers ----
const STAGERS={
  bedroom(p,o){
    const area=p.w*p.d,master=o.kind==='master',single=o.kind==='single_bedroom'||area<9.5||Math.min(p.w,p.d)<2.75;
    const bw=single?1.0:master||area>=17?1.9:1.6,bl=single?1.92:2.1,dep=bl+.08;
    const order=p.walls(e=>(p.hasDoor(e)?-2:0)+(p.windows(e).length?-1.2:0)+(p.depth(e)>=dep+.8?3:-6)+(p.hasDoor(OPPOSITE[e])?.4:0)+Math.min(p.len(e),5)*.1);
    let bed=null;
    for(const e of order){
      // a table each side of the bed where the wall allows, one where it does not, none last
      for(const tables of single?[1,0]:[2,1,0]){
        const u=p.span(e,bw+tables*.56,dep,{windows:'ok'});if(u===null)continue;
        const centre=tables===1?u-.28:u;
        bed=p.put('bed',e,centre,bw,dep,{h:.6,single,master});
        if(tables>=1)p.put('nightstand',e,centre+bw/2+.3,.5,.42,{h:.5,lamp:true});
        if(tables===2)p.put('nightstand',e,centre-bw/2-.3,.5,.42,{h:.5,lamp:true});
        break;
      }
      if(bed)break;
    }
    if(bed){
      const e=bed.edge,ns=e==='N'||e==='S',u=ns?bed.x:bed.z,[rx,rz]=p.at(e,u,p.m+dep*.68);
      p.rug(rx,rz,bw+1.3,bl*.8,bed.rot,{tone:'accent'});
      if(!p.windows(e).length)p.hang('art',e,u,1.62,Math.min(1.2,bw*.7),.5);
      if(master){const q=p.m+dep+.32,[x,z]=p.at(e,u,q);p.float('bench',x,z,bw*.75,.42,bed.rot,{h:.45});}
    }
    const head=bed?.edge;
    for(const e of p.walls(x=>(x===head?-3:0)+(p.windows(x).length?-2:0)+p.len(x)*.1)){
      let done=false;
      for(const len of single?[1.4,1.0]:[2.4,2.0,1.6,1.2]){const u=p.span(e,len,.6,{windows:'avoid',front:.5});if(u!==null){p.put('wardrobe',e,u,len,.6,{h:2.4});done=true;break;}}
      if(done)break;
    }
    if(!single&&area>=14){for(const e of p.walls(x=>(x===head?-3:0)+p.len(x)*.1)){const u=p.span(e,1.2,.45,{windows:'under',height:.8,front:.4});if(u!==null){p.put('dresser',e,u,1.2,.45,{h:.8});break;}}}
    // a reading corner where a large room would otherwise stand empty
    if(!single&&area>=22){const c=p.corner(.9);if(c){const chair=p.float('armchair',c[0],c[1],.84,.84,face(c[0],c[1],p.w/2,p.d/2),{h:.8});
      if(chair){const lx=c[0]+(c[0]<p.w/2?-.05:.05),lz=c[1]+(c[1]<p.d/2?.75:-.75);p.float('floorlamp',lx,lz,.36,.36,0,{h:1.6});}}}
    if(area>=11)plant(p);
  },
  living(p){
    const tvWalls=p.walls(e=>(p.hasDoor(e)?-1.5:0)+(p.windows(e).length?-2.5:0)+(p.depth(e)>=2.7?1:-4)+Math.min(p.len(e),6)*.15);
    for(const e of tvWalls){
      const L=p.len(e),D=p.depth(e),unit=clamp(L-.8,1.4,2.0),u=p.span(e,unit,.42,{windows:'avoid'});
      if(u===null||D<2.6)continue;
      // the sofa against the far wall of a room of ordinary depth, floating in a deep one
      const sofaW=clamp(L-1.3,1.7,2.6),sd=.94,back=D-p.m<=4.6?D-p.m:3.9,qs=back-sd/2,facing=ROT[OPPOSITE[e]];
      let su=null;
      for(const du of[0,.3,-.3,.6,-.6,.9,-.9]){const c=clamp(u+du,p.m+sofaW/2,L-p.m-sofaW/2);if(p.free(p.box(e,c,qs,sofaW,sd))){su=c;break;}}
      if(su===null)continue;
      p.put('tvunit',e,u,unit,.42,{h:.5});p.hang('tv',e,u,1.22,Math.min(1.35,unit*.72),.74);
      {const[x,z]=p.at(e,su,qs);p.float('sofa',x,z,sofaW,sd,facing,{h:.82});}
      const qt=qs-sd/2-.52,[tx,tz]=p.at(e,su,qt);
      p.float('coffee',tx,tz,Math.min(1.15,sofaW*.5),.6,facing,{h:.4});
      {const[x,z]=p.at(e,su,(qs+p.m+.42)/2+.1);p.rug(x,z,sofaW+.9,Math.min(2.6,back-.7),facing,{tone:'main'});}
      // an armchair at each end of the table, turned to it
      for(const side of[-1,1]){const[x,z]=p.at(e,su+side*(sofaW/2+.72),qt+.1);p.float('armchair',x,z,.84,.84,face(x,z,tx,tz),{h:.8});}
      {const[x,z]=p.at(e,su+(sofaW/2+.3),qs+.1);p.float('floorlamp',x,z,.36,.36,0,{h:1.6});}
      if(!p.windows(OPPOSITE[e]).length&&back>=D-p.m-.01)p.hang('art',OPPOSITE[e],su,1.62,Math.min(1.5,sofaW*.6),.6);
      plant(p,.55);return;
    }
    // no wall for a screen: a sofa on the longest free wall, a table and a rug before it
    for(const e of p.walls(x=>p.len(x)-(p.hasDoor(x)?2:0))){
      const w=clamp(p.len(e)-1,1.6,2.4),u=p.span(e,w,.94,{windows:'under',height:.82});if(u===null)continue;
      p.put('sofa',e,u,w,.94,{h:.82});const[x,z]=p.at(e,u,p.m+.94+.5);p.float('coffee',x,z,1,.55,ROT[e],{h:.4});p.rug(x,z,w+.6,2,ROT[e],{tone:'main'});break;
    }
    plant(p,.55);
  },
  majlis(p){
    // seating round the walls, tables in the middle
    const walls=p.walls(e=>p.len(e)-(p.hasDoor(e)?1.5:0)).slice(0,3);let runs=0;
    for(const e of walls)for(const[a,b]of p.intervals(e,.86,{windows:'under',height:.8})){
      if(b-a<1.3)continue;p.put('majlis',e,(a+b)/2,b-a,.86,{h:.8});runs++;
    }
    const cx=p.w/2,cz=p.d/2;
    p.rug(cx,cz,Math.max(1.6,p.w-2.4),Math.max(1.6,p.d-2.4),0,{tone:'accent'});
    const long=p.w>=p.d;
    for(const s of runs&&Math.max(p.w,p.d)>=4.4?[-.55,.55]:[0])p.float('coffee',cx+(long?s:0),cz+(long?0:s),.7,.7,0,{h:.36,square:true});
    plant(p,.5);
  },
  dining(p){
    const area=p.w*p.d,seats=area>=16&&Math.max(p.w,p.d)>=4.4?8:area>=9.5?6:4,[tl,tw]={8:[2.3,1.05],6:[1.8,.95],4:[1.25,.85]}[seats];
    const along=p.w>=p.d,rot=along?0:Math.PI/2;let c=null;
    for(const[dx,dz]of[[0,0],[.3,0],[-.3,0],[0,.3],[0,-.3],[.5,.5],[-.5,-.5]]){
      // the table clear of the ways through the room; its chairs only clear of furniture
      const x=p.w/2+dx,z=p.d/2+dz,tx=(along?tl:tw)/2,tz=(along?tw:tl)/2,seat=[x-tx-.55,z-tz-.55,x+tx+.55,z+tz+.55];
      if(p.free([x-tx-.08,z-tz-.08,x+tx+.08,z+tz+.08])&&p.inside(seat)&&!p.solid.some(s=>overlaps(seat,s))){c=[x,z];break;}
    }
    if(!c)return;
    const[x,z]=c;p.rug(x,z,(along?tl:tw)+1.5,(along?tw:tl)+1.5,0,{tone:'main'});
    p.float('dining_table',x,z,tl,tw,rot,{h:.76});
    // chairs: in the table's own frame (lx along it, lz across), each turned to the table
    const per=(seats-2)/2,pitch=(tl-.5)/per,co=Math.cos(rot),si=Math.sin(rot);
    const place=(lx,lz)=>{const cx=x+lx*co+lz*si,cz=z-lx*si+lz*co;p.float('chair',cx,cz,.46,.5,face(cx,cz,x+lx*co*(lz?1:0),z-lx*si*(lz?1:0)),{h:.9,soft:true});};
    for(let i=0;i<per;i++){const lx=(i-(per-1)/2)*pitch;place(lx,-(tw/2+.14));place(lx,tw/2+.14);}
    place(-(tl/2+.14),0);place(tl/2+.14,0);
    p.items.push({kind:'pendant',x,z,y:p.h,w:Math.min(1.2,tl*.55),rot,ceiling:true,soft:true});
    for(const e of p.walls(q=>p.len(q)-(p.hasDoor(q)?1:0))){const u=p.span(e,1.6,.45,{windows:'under',height:.85});if(u!==null){p.put('sideboard',e,u,1.6,.45,{h:.82});if(!p.windows(e).length)p.hang('art',e,u,1.6,.9,.6);break;}}
  },
  kitchen(p){
    const opt={windows:'under',height:.92},longest=e=>p.intervals(e,.62,opt).sort((a,b)=>(b[1]-b[0])-(a[1]-a[0]))[0];
    const first=EDGES.map(e=>({e,iv:longest(e)})).filter(r=>r.iv&&r.iv[1]-r.iv[0]>=1.2).sort((a,b)=>(b.iv[1]-b.iv[0])-(a.iv[1]-a.iv[0]))[0];
    if(!first)return;
    const run=(e,[a,b],fridge)=>{
      const len=Math.min(b-a,5.4),c=a+len/2,wins=p.windows(e).filter(w=>w.b>a&&w.a<a+len);
      const sink=wins.length?clamp(wins[0].c,a+.45,a+len-.45)-c:null;
      // wall cupboards only where there is wall: between the windows
      const upper=[];let s=a+(fridge==='start'?.8:0);const end=a+len-(fridge==='end'?.8:0);
      for(const w of[...wins].sort((m,n)=>m.a-n.a)){if(w.a-.08-s>=.55)upper.push([s-c,w.a-.08-c]);s=Math.max(s,w.b+.08);}
      if(end-s>=.55)upper.push([s-c,end-c]);
      return p.put('kitchen_run',e,c,len,.62,{h:.92,fridge,sink,upper});
    };
    const main=run(first.e,first.iv,first.iv[1]-first.iv[0]>=2.6?'end':null);
    // a second run on a wall beside the first makes the L
    const side=EDGES.filter(e=>e!==first.e&&e!==OPPOSITE[first.e]).map(e=>({e,iv:longest(e)})).filter(r=>r.iv&&r.iv[1]-r.iv[0]>=1.2).sort((a,b)=>(b.iv[1]-b.iv[0])-(a.iv[1]-a.iv[0]))[0];
    const second=side?run(side.e,side.iv,null):null;
    // the sink under a window where there is one, else on the second run, else beside the hob;
    // the hob on the main run, clear of the sink and of the fridge
    const lo=-main.w/2+.4,hi=main.w/2-(main.fridge?1.2:.4);
    if(main.sink!==null&&second)second.sink=null;
    if(main.sink===null&&second&&second.sink===null)second.sink=0;
    if(main.sink===null&&!second&&hi-lo>=1.5)main.sink=lo+.05;
    main.hob=main.sink===null?clamp(0,lo,hi):(main.sink>(lo+hi)/2?lo:hi);
    if(main.sink!==null&&Math.abs(main.hob-main.sink)<.85)main.hob=null;
    if(second)second.hob=null;
    if(Math.min(p.w,p.d)>=3.7){const along=p.w>=p.d,x=p.w/2,z=p.d/2,iw=1.8,id=.9,hx=(along?iw:id)/2+.75,hz=(along?id:iw)/2+.75;
      if(p.free([x-hx,z-hz,x+hx,z+hz]))p.float('island',x,z,iw,id,along?0:Math.PI/2,{h:.92,stools:3});}
  },
  bathroom(p){
    const area=p.w*p.d,door=p.keep[0],dc=door?[(door[0]+door[2])/2,(door[1]+door[3])/2]:[p.w/2,p.d/2];
    if(area>=3){
      const s=Math.min(.95,Math.min(p.w,p.d)-2*p.m-.75>=.95?.95:.85),m=p.m+s/2;
      const corners=[[m,m,'N','W'],[p.w-m,m,'N','E'],[m,p.d-m,'S','W'],[p.w-m,p.d-m,'S','E']].sort((a,b)=>Math.hypot(b[0]-dc[0],b[1]-dc[1])-Math.hypot(a[0]-dc[0],a[1]-dc[1]));
      if(area>=7){for(const e of p.walls(x=>-Math.abs(p.len(x)-2.2))){const u=p.span(e,1.72,.78,{windows:'under',height:.6});if(u!==null){p.put('bathtub',e,u,1.72,.78,{h:.58});break;}}}
      // a shower in the corner farthest from the door, where neither wall has a door in it
      for(const[x,z,a,b]of corners){
        if(!p.wallClear(a,x-s/2,x+s/2,{windows:'ok'})||!p.wallClear(b,z-s/2,z+s/2,{windows:'ok'}))continue;
        if(p.float('shower',x,z,s,s,0,{h:2,walls:[a,b]}))break;
      }
    }
    const vw=area<3?.55:clamp(Math.max(p.w,p.d)*.42,.7,1.3);
    for(const e of p.walls(x=>(p.windows(x).length?-2:0)+p.len(x)*.2-(p.hasDoor(x)?.5:0))){const u=p.span(e,vw,.5,{windows:'avoid'});if(u!==null){const v=p.put('vanity',e,u,vw,.5,{h:.86});const[x,z]=p.at(e,u,p.m+.5+.36);p.float('mat',x,z,Math.min(.8,vw),.5,v.rot,{soft:true});break;}}
    for(const e of p.walls(x=>(p.hasDoor(OPPOSITE[x])?-.6:0)+(p.hasDoor(x)?-1:0)+p.len(x)*.1)){const u=p.span(e,.78,.7,{windows:'under',height:.85});if(u!==null){p.put('wc',e,u,.78,.7,{h:.8});break;}}
  },
  laundry(p){
    for(const e of p.walls(x=>p.len(x)-(p.hasDoor(x)?1:0))){
      const iv=p.intervals(e,.62,{windows:'under',height:.92}).sort((a,b)=>(b[1]-b[0])-(a[1]-a[0]))[0];
      if(!iv||iv[1]-iv[0]<.6)continue;const len=Math.min(iv[1]-iv[0],2.6);p.put('laundry_run',e,iv[0]+len/2,len,.62,{h:.92});break;
    }
  },
  storage(p){
    let n=0;
    for(const e of p.walls(x=>p.len(x)-(p.hasDoor(x)?1:0)))for(const[a,b]of p.intervals(e,.45,{windows:'avoid'})){
      for(let u=a+.5;u+.5<=b+EPS&&n<6;u+=1.0){p.put('shelving',e,u,.96,.45,{h:1.9});n++;}
    }
  },
  dressing(p){
    let n=0;
    for(const e of p.walls(x=>p.len(x)-(p.hasDoor(x)?1.2:0)).slice(0,2))for(const[a,b]of p.intervals(e,.6,{windows:'avoid'})){if(b-a<.9)continue;const len=Math.min(b-a,3.2);p.put('wardrobe',e,a+len/2,len,.6,{h:2.4,open:true});n++;}
    if(Math.min(p.w,p.d)>=2.6)p.float('bench',p.w/2,p.d/2,.9,.45,p.w>=p.d?0:Math.PI/2,{h:.45});
  },
  entrance(p,o){
    for(const e of p.walls(x=>(p.hasDoor(x)?-1:0)+p.len(x)*.2)){
      const u=p.span(e,1.1,.34,{windows:'avoid'});if(u===null)continue;
      p.put('console',e,u,1.1,.34,{h:.82});p.hang('mirror',e,u,1.5,.7,.9,{round:true});break;
    }
    if(o.kind==='lobby'&&p.w*p.d>=12){for(const e of p.walls(x=>p.len(x)-(p.hasDoor(x)?1:0))){const u=p.span(e,1.5,.5,{windows:'under',height:.5});if(u!==null){p.put('bench',e,u,1.5,.5,{h:.45});break;}}}
    if(Math.min(p.w,p.d)>=1.5)p.rug(p.w/2,p.d/2,Math.min(p.w-1,2.2),Math.min(p.d-1,1.5),0,{tone:'accent'});
    plant(p,.45);
  },
  corridor(p){
    const along=p.w>=p.d,L=Math.max(p.w,p.d),W=Math.min(p.w,p.d);
    if(W>=1.2&&L>=3)p.rug(p.w/2,p.d/2,along?L-1.2:Math.min(.9,W-.5),along?Math.min(.9,W-.5):L-1.2,0,{tone:'runner'});
  },
  office(p){
    for(const e of p.walls(x=>(p.windows(x).length?1:0)+p.len(x)*.1-(p.hasDoor(x)?1:0))){
      const u=p.span(e,1.5,.72,{windows:'under',height:.76,gap:0});if(u===null)continue;
      const desk=p.put('desk',e,u,1.5,.72,{h:.76,monitor:true});const[x,z]=p.at(e,u,p.m+.72+.42);p.float('office_chair',x,z,.6,.6,desk.rot+Math.PI,{h:1,soft:true});break;
    }
    for(const e of p.walls(x=>p.len(x)-(p.windows(x).length?3:0))){const u=p.span(e,.96,.36,{windows:'avoid'});if(u!==null){p.put('bookshelf',e,u,.96,.36,{h:2});break;}}
    plant(p);
  },
  open_office(p){
    // islands of four desks with aisles between
    const cw=3.2,cd=1.5,ax=1.5,nx=Math.max(0,Math.floor((p.w-2*p.m-ax)/(cw+ax))),nz=Math.max(0,Math.floor((p.d-2*p.m-ax)/(cd+ax+.9)));
    for(let i=0;i<nx;i++)for(let k=0;k<nz;k++){
      const x=p.w/2+(i-(nx-1)/2)*(cw+ax),z=p.d/2+(k-(nz-1)/2)*(cd+ax+.9);
      if(!p.free([x-cw/2,z-cd/2-.6,x+cw/2,z+cd/2+.6]))continue;
      p.float('desk_island',x,z,cw,cd,0,{h:1.1});
    }
    plant(p,.6);
  },
  meeting(p){
    const along=p.w>=p.d,L=Math.max(p.w,p.d),W=Math.min(p.w,p.d),tl=clamp(L-2.6,1.6,4.2),tw=clamp(W-2.4,.9,1.4),x=p.w/2,z=p.d/2,rot=along?0:Math.PI/2;
    if(!p.float('meeting_table',x,z,tl,tw,rot,{h:.76,chairs:Math.max(2,Math.floor(tl/.7))}))return;
    for(const e of along?['W','E']:['N','S']){if(p.hang('tv',e,p.len(e)/2,1.4,1.4,.8))break;}
  },
  balcony(p){
    if(Math.min(p.w,p.d)<1.25||p.w*p.d<3)return 'none';
    const along=p.w>=p.d,L=along?p.w:p.d,mid=along?p.d/2:p.w/2,at=u=>along?[u,mid]:[mid,u];
    // a table with a chair each side of it, in the middle or at either end
    let set=false;
    for(const u of[L/2,p.m+1.2,L-p.m-1.2]){
      const[x,z]=at(u),b=along?[x-1.1,z-.33,x+1.1,z+.33]:[x-.33,z-1.1,x+.33,z+1.1];if(!p.free(b))continue;
      p.float('outdoor_table',x,z,.6,.6,0,{h:.5});
      for(const k of[-1,1]){const[cx,cz]=at(u+k*.78);p.float('outdoor_chair',cx,cz,.62,.62,face(cx,cz,x,z),{h:.75,soft:true});}
      set=true;break;
    }
    // no room for the set beside the door: a chair at each end, turned to the middle
    if(!set)for(const u of[p.m+.36,L-p.m-.36]){const[x,z]=at(u);p.float('outdoor_chair',x,z,.62,.62,face(x,z,p.w/2,p.d/2),{h:.75});}
    const c=p.corner(.45);if(c)p.float('planter',c[0],c[1],.45,.45,0,{h:.9});
    return 'none';
  },
  // an entrance porch: a planter each side of the door, nothing in the way
  porch(p){
    for(let i=0;i<2;i++){const c=p.corner(.5);if(c)p.float('planter',c[0],c[1],.5,.5,0,{h:1});}
    return 'none';
  },
  washroom(p){
    let n=0;
    for(const e of p.walls(x=>p.len(x)-(p.hasDoor(x)?1.5:0)-(p.windows(x).length?1:0))){
      for(const[a,b]of p.intervals(e,.5,{windows:'avoid'})){
        const count=Math.min(3-n,Math.floor((b-a)/.95));
        for(let i=0;i<count;i++){p.put('vanity',e,(a+b)/2+(i-(count-1)/2)*.95,.85,.5,{h:.86});n++;}
        if(n)break;
      }
      if(n)break;
    }
  },
  terrace(p){
    if(Math.min(p.w,p.d)<2.6){return STAGERS.balcony(p);}
    const along=p.w>=p.d,x=p.w/2,z=p.d/2;
    p.float('outdoor_sofa',x,z-(along?.9:0)+(along?0:0),2.1,.9,0,{h:.75});
    p.float('outdoor_table',x,z+(along?.35:0),.9,.9,0,{h:.4});
    for(const k of[-1,1])p.float('outdoor_chair',x+k*1.6,z+.3,.75,.75,-k*Math.PI/2,{h:.75});
    for(let i=0;i<2;i++){const c=p.corner(.5);if(c)p.float('planter',c[0],c[1],.5,.5,0,{h:1});}
    return 'none';
  },
  exam(p){
    for(const e of p.walls(x=>p.len(x)-(p.hasDoor(x)?1:0))){const u=p.span(e,1.95,.75,{windows:'under',height:.7});if(u!==null){p.put('exam_couch',e,u,1.95,.75,{h:.7});break;}}
    STAGERS.office(p);
  },
  patient(p){
    for(const e of p.walls(x=>(p.hasDoor(x)?-2:0)+(p.depth(x)>=3?2:-3))){const u=p.span(e,1.05+.56,2.2,{windows:'ok'});if(u!==null){p.put('bed',e,u-.28,1.05,2.2,{h:.6,single:true,clinical:true});p.put('nightstand',e,u+1.05/2+.02,.5,.42,{h:.5});break;}}
    const c=p.corner(.85);if(c)p.float('armchair',c[0],c[1],.84,.84,Math.atan2(p.w/2-c[0],p.d/2-c[1]),{h:.8});
  },
  prayer(p){p.rug(p.w/2,p.d/2,p.w-.6,p.d-.6,0,{tone:'prayer',rows:Math.max(1,Math.floor((p.d-.6)/1.2))});},
  retail(p){
    let n=0;
    for(const e of p.walls(x=>p.len(x)-(p.hasDoor(x)?2:0)))for(const[a,b]of p.intervals(e,.45,{windows:'avoid'})){for(let u=a+.6;u+.6<=b+EPS&&n<14;u+=1.2){p.put('shelving',e,u,1.16,.45,{h:2,retail:true});n++;}}
    const door=p.keep[0];if(door){const x=clamp((door[0]+door[2])/2+1.6,p.m+.9,p.w-p.m-.9),z=clamp((door[1]+door[3])/2,p.m+.5,p.d-p.m-.5);p.float('counter',x,z,1.6,.6,0,{h:1});}
  },
};
STAGERS.master=STAGERS.bedroom;STAGERS.single_bedroom=STAGERS.bedroom;STAGERS.lobby=STAGERS.entrance;

// The model's own furniture objects, drawn by this layer at the model's place and size.
const GIVEN_KIND={sofa:'sofa',armchair:'armchair',bed:'bed',bed_single:'bed',table:'table',dining:'dining_table',desk:'desk',chair:'chair',
  wardrobe:'wardrobe',cabinet:'cabinet',fridge:'fridge',oven:'oven',washer:'washer',sink:'sink_unit',toilet:'wc',bath:'bathtub',counter:'counter',
  tv:'tv_stand',rug:'rug',shelf:'shelving',plant:'plant',planter:'planter'};
const GIVEN_DEFAULT={sofa:[2.2,.9,.8],armchair:[.9,.85,.8],bed:[1.9,2.1,.55],bed_single:[1.05,2.05,.5],table:[1.6,.9,.75],dining:[2.2,1.1,.76],desk:[1.5,.75,.75],
  chair:[.48,.5,.9],wardrobe:[2,.6,2.3],cabinet:[1.2,.55,.9],fridge:[.75,.7,1.85],oven:[.6,.6,.9],washer:[.6,.6,.85],sink:[.6,.5,.9],toilet:[.4,.7,.8],
  bath:[1.7,.75,.55],counter:[2.4,.65,.9],tv:[1.3,.08,.75],rug:[2.4,1.6,.02],shelf:[1,.4,2],plant:[.6,.6,1.2],planter:[1.6,.6,.55]};
export function givenKind(object){const k=String(object?.kind||'').trim().toLowerCase();return Object.hasOwn(GIVEN_KIND,k)?k:null;}
function given(p,room){
  let n=0;
  for(const o of room.objects||[]){
    const key=givenKind(o);if(!key)continue;
    const def=GIVEN_DEFAULT[key],w=+o.w||def[0],d=+o.d||def[1],h=+o.h||def[2],rot=-(+o.rot||0)*Math.PI/180,count=Math.min(Math.max(1,Math.floor(+o.count||1)),40),pitch=+o.pitch||1.2;
    for(let i=0;i<count;i++){
      const x=(o.x!=null?+o.x:room.w/2)+(o.dir==='z'?0:pitch*i),z=(o.z!=null?+o.z:room.d/2)+(o.dir==='z'?pitch*i:0);
      if(![x,z,w,d,h].every(Number.isFinite))continue;
      const kind=key==='table'&&h<.56?'coffee':GIVEN_KIND[key];
      const quarter=Math.abs(Math.sin(rot))>.7,hx=(quarter?d:w)/2,hz=(quarter?w:d)/2;
      p.items.push({kind,x,z,w,d,h,rot,given:true,single:key==='bed_single',soft:key==='rug'});
      if(key!=='rug')p.solid.push([x-hx,z-hz,x+hx,z+hz,h]);n++;
    }
  }
  return n;
}

// Curtains hang where people sit or sleep; a kitchen, a bathroom or a store keeps a bare window.
const CURTAINED=new Set(['living','majlis','dining','bedroom','master','single_bedroom','office','meeting','patient','exam']);
// The staging of one room: `{kind, items}`; items in the room's own frame.
// room: {id,name,role,w,d,h,doors,windows,objects,inset}
export function stageRoom(room,{buildingType='',lightsOnly=false}={}){
  const kind=spaceKind(room,buildingType);
  // a room that is not a rectangle keeps the model's drawing: its rect is only its bounds
  if(!kind||room.irregular||!(room.w>=1.1&&room.d>=1.1))return{kind:kind||null,items:[]};
  const p=new Plan(room),had=given(p,room);
  let mode;
  if(had&&lightsOnly){
    // the model's own pieces stand as drawn; nothing is added to them
  }else if(had){
    // the model's layout stands; only a rug under a seating group, if there is none
    const seat=p.items.find(i=>i.kind==='sofa'),table=p.items.find(i=>i.kind==='coffee'||i.kind==='dining_table');
    if(!p.items.some(i=>i.kind==='rug')&&(seat||table)){const a=table||seat;p.rug(seat&&table?(seat.x+table.x)/2:a.x,seat&&table?(seat.z+table.z)/2:a.z,Math.max(a.w,seat?.w||0)+1.1,2.2,a.rot,{tone:'main'});}
    if(kind==='dining'&&table)p.items.push({kind:'pendant',x:table.x,z:table.z,y:p.h,w:Math.min(1.2,table.w*.55),rot:table.rot,ceiling:true,soft:true});
    if(p.w*p.d>=10)plant(p);
  }else if(!lightsOnly&&!room.furnished){mode=STAGERS[kind]?.(p,{kind});}
  // open-air spaces have no ceiling to light and no windows to curtain
  let own=[];
  if(mode!=='none'){finishes(p,kind,isIndustrial(buildingType));own=ownLights(p,room.lightPoints);lights(p,kind==='corridor'?2.4:kind==='dining'?2.6:2,own);if(CURTAINED.has(kind))curtains(p);}
  return{kind,items:p.items,given:had,...(own.length?{lights:own.map(l=>({index:l.index,type:l.type}))}:{})};
}

// ------------------------------------------------------------------- site ----
// Outdoor dressing from the site's features: loungers on a deck beside a pool, a seating
// group on a free deck. Items are in SITE coordinates (x east, z south, y from the ground).
export function stageSite(features=[]){
  const items=[],rect=f=>Array.isArray(f?.rect)&&f.rect.length===4&&f.rect.every(Number.isFinite)?f.rect:null;
  const pools=features.filter(f=>/pool|مسبح/i.test(String(f.kind||'')+' '+String(f.name||''))&&rect(f));
  const decks=features.filter(f=>/deck|terrace|patio/i.test(String(f.kind||''))&&rect(f));
  const used=new Set();
  for(const pool of pools){
    const[px,pz,pw,pd]=pool.rect;
    // steps into the water at the corner nearest the pool's first neighbouring deck
    let ladder=[px+.5,pz+.02,0];
    for(const deck of decks){
      const[x,z,w,d]=deck.rect,gap=.9;
      const sides=[
        {ok:Math.abs(z+d-pz)<gap,a:Math.max(x,px),b:Math.min(x+w,px+pw),line:pz-1.25,axis:'x',rot:0,room:d},              // deck north of the pool
        {ok:Math.abs(z-(pz+pd))<gap,a:Math.max(x,px),b:Math.min(x+w,px+pw),line:pz+pd+1.25,axis:'x',rot:Math.PI,room:d},     // south
        {ok:Math.abs(x+w-px)<gap,a:Math.max(z,pz),b:Math.min(z+d,pz+pd),line:px-1.25,axis:'z',rot:Math.PI/2,room:w},          // west
        {ok:Math.abs(x-(px+pw))<gap,a:Math.max(z,pz),b:Math.min(z+d,pz+pd),line:px+pw+1.25,axis:'z',rot:-Math.PI/2,room:w},   // east
      ].filter(s=>s.ok&&s.b-s.a>=1.6&&s.room>=2.3);
      if(!sides.length)continue;
      const s=sides.sort((m,n)=>(n.b-n.a)-(m.b-m.a))[0],n=Math.min(4,Math.floor((s.b-s.a)/1.5));used.add(deck);
      for(let i=0;i<n;i++){const u=s.a+(s.b-s.a)*(i+.5)/n;items.push({kind:'lounger',x:s.axis==='x'?u:s.line,z:s.axis==='x'?s.line:u,w:.7,d:1.95,h:.4,rot:s.rot});
        if(i%2===0&&i+1<n){const v=s.a+(s.b-s.a)*(i+1)/n;items.push({kind:'umbrella',x:s.axis==='x'?v:s.line,z:s.axis==='x'?s.line:v,w:2.2,d:2.2,h:2.4,rot:0});}}
      ladder=s.axis==='x'?[s.a+.6,s.rot===0?pz+.02:pz+pd-.02,s.rot]:[s.rot>0?px+.02:px+pw-.02,s.a+.6,s.rot];
      break;
    }
    items.push({kind:'pool_ladder',x:ladder[0],z:ladder[1],w:.55,d:.5,h:.9,rot:ladder[2]});
  }
  for(const deck of decks){
    if(used.has(deck))continue;const[x,z,w,d]=deck.rect;if(Math.min(w,d)<3)continue;
    const cx=x+w/2,cz=z+d/2;
    items.push({kind:'outdoor_sofa',x:cx,z:cz-.8,w:2.1,d:.9,h:.75,rot:0},{kind:'outdoor_table',x:cx,z:cz+.35,w:.9,d:.9,h:.4,rot:0},
      {kind:'outdoor_chair',x:cx-1.6,z:cz+.3,w:.75,d:.75,h:.75,rot:Math.PI/2},{kind:'outdoor_chair',x:cx+1.6,z:cz+.3,w:.75,d:.75,h:.75,rot:-Math.PI/2});
    if(Math.min(w,d)>=4.2)items.push({kind:'umbrella',x:cx,z:cz+.35,w:2.6,d:2.6,h:2.5,rot:0});
  }
  return items;
}

// ------------------------------------------------------------------ model ----
// The rooms of a building model in the staging's room form, storey by storey.
// World frame: the model's own (x east, z south), y = the storey's floor.
export function roomsOfModel(building){
  const out=[],fh=+building?.floor_height||3.2,wallH=+building?.wall_h||3,t=+building?.wall_t||.2;
  (building?.levels||[]).forEach((level,li)=>{
    if(level?.kind==='roof')return;
    // the viewer's own storey number: the level's index where it has one, else its place
    if(Number.isInteger(level?.index))li=level.index;
    const floor=(building.floors||{})[level.template]||{},y=Number.isFinite(level.elevation)?level.elevation:li*fh;
    for(const room of floor.rooms||[]){
      const r=room?.rect;if(!Array.isArray(r)||r.length!==4||!r.every(Number.isFinite)||r[2]<=0||r[3]<=0)continue;
      if(room.walls&&room.walls!=='full'&&room.walls!=='glass'&&!/balcony|terrace|porch/.test(String(room.role||'')))continue;
      // a room drawn as a polygon keeps the model's drawing. (`points` is the room's list of
      // point elements, sockets and lights: it says nothing about the outline.)
      const irregular=!!(room.polygon||room.shape||room.vertices);
      // the design's own light points, by their place in that list (the viewer names them so)
      const lightPoints=(Array.isArray(room.points)?room.points:[]).map((pt,index)=>({pt,index}))
        .filter(({pt})=>pt&&typeof pt==='object'&&(pt.type==='light'||pt.type==='spot'))
        .map(({pt,index})=>({index,type:pt.type,x:pt.x==null?r[2]/2:+pt.x,z:pt.z==null?r[3]/2:+pt.z}))
        .filter(l=>l.x>=0&&l.x<=r[2]&&l.z>=0&&l.z<=r[3]);
      // furniture written the older way (`furniture`) is the model's layout too: lights only
      const furnished=Array.isArray(room.furniture)&&room.furniture.length>0;
      out.push({id:`${li}:${room.id||out.length}`,roomId:room.id||null,name:room.name||'',role:room.role||'',level:li,x:r[0],z:r[1],y,w:r[2],d:r[3],irregular,furnished,
        h:+room.wall_h||wallH,inset:t/2+.02,doors:(room.doors||[]).filter(o=>Number.isFinite(o?.offset)),windows:(room.windows||[]).filter(o=>Number.isFinite(o?.offset)),objects:room.objects||[],lightPoints});
    }
  });
  return out;
}

// The whole plan of a building: per room `{room, kind, items}` plus the site's items.
export function stageBuilding(building,{lightsOnly=false}={}){
  const buildingType=String(building?.meta?.type||building?.meta?.building_type||'');
  const rooms=roomsOfModel(building).map(room=>({room,...stageRoom(room,{buildingType,lightsOnly})})).filter(r=>r.items.length);
  return{version:STAGING_PLAN_VERSION,buildingType,rooms,site:lightsOnly?[]:stageSite(building?.site?.features||[])};
}
