// Staging plan: which furniture goes where, as plain data (no three.js, no DOM).
//
// Staging is PRESENTATION ONLY. It dresses a space so a visitor reads it as a room; it is
// never written to the model, never exported and never counted. Two rules follow from that:
//   1. Where the model already holds furniture objects in a space, those objects are the
//      layout: they are only drawn better (`given` items keep the model's place and size) and
//      the plan adds soft dressing around them (rug, curtains, plants, lights) and what a stated
//      piece needs to be used: chairs at a table or a desk, a basin by a WC (attend). A mat or a
//      plant alone is no layout.
//   2. Operational zones of industrial buildings (storage, cold stores, docks) are dressed as
//      working halls: high-bay lights, a forklift, pallets waiting at the docks, packing
//      tables. Where the design holds racks, they are the racks (the viewer draws them) and
//      nothing is added among them. Where a storage zone holds none, racking is drawn as an
//      illustration and marked `illustrative`: the page then says that what is shown is not a
//      storage capacity. Yards, courts and plant rooms get nothing.
//
// A space is furnished by what it IS (its kind), whatever the building: a living room in a
// villa, a flat or a chalet is the same living room. The building type only decides which
// spaces count as dwelling/office spaces and which are operational.
//
// Units: metres. A room's own frame: x from its west edge (0..w), z from its north edge
// (0..d), y up from its floor. An item's `rot` is its turn about y (radians); an item with
// rot 0 has its back to the north wall and faces south (+z).

import { OBJ_LIB } from '../generated/object-library.mjs';
import { objKind } from '../core/object-kinds.mjs';
import { rectOf, siteFeatureKind } from '../core/site-reading.mjs';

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
  bathroom:'bathroom',toilet:'bathroom',wc:'bathroom',toilet_male:'bathroom',toilet_female:'bathroom',powder_room:'wc_room',
  toilet_students:'bathroom',toilet_staff:'bathroom',toilets:'bathroom',restroom:'bathroom',imam_wc:'bathroom',
  washroom:'washroom',wash:'washroom',basin_room:'washroom',
  laundry:'laundry',storage:'storage',store:'storage',dressing:'dressing',closet:'dressing',
  luggage_room:'storage',linen_room:'storage',shop_storage:'storage',
  entrance:'entrance',foyer:'entrance',lobby:'lobby',residential_lobby:'lobby',
  reception:'reception',front_desk:'reception',waiting:'waiting',waiting_area:'waiting',waiting_room:'waiting',
  corridor:'corridor',hall:'corridor',circulation:'corridor',bed_corridor:'corridor',
  office:'office',study:'office',inventory_office:'office',manager_office:'office',imam_room:'office',
  open_office:'open_office',meeting_room:'meeting',meeting:'meeting',staff_room:'meeting',teachers_room:'meeting',
  balcony:'balcony',terrace:'terrace',porch:'porch',
  exam_room:'exam',treatment_room:'exam',patient_room:'patient',ward:'patient',health_room:'exam',clinic:'exam',consultation:'exam',
  prayer_room:'prayer',prayer:'prayer',prayer_hall:'prayer',women_prayer_hall:'prayer',musalla:'prayer',
  wudu:'wudu',wudu_male:'wudu',wudu_female:'wudu',ablution:'wudu',shoe_area:'shoes',shoes:'shoes',
  retail:'retail',shop:'retail',showroom:'retail',sales:'retail',pharmacy:'retail',
  guest_room:'guest_room',hotel_room:'guest_room',suite:'guest_room',
  classroom:'classroom',class:'classroom',library:'library',science_lab:'lab',lab:'lab',laboratory:'lab',computer_lab:'computer_lab',
  restaurant:'restaurant',canteen:'restaurant',cafe:'restaurant',cafeteria:'restaurant',dining_hall:'restaurant',food_court:'restaurant',
  gym:'gym',fitness:'gym',play_area:'play',playroom:'play',kids_area:'play',
  it:'server',server_room:'server',staff:'staff',locker_room:'staff',
  garage:'parking',parking:'parking',car_park:'parking',
  public_toilet:'bathroom',accessible_toilet:'wc_room',staff_toilet:'bathroom',ensuite:'bathroom',staff_change:'staff',nurse_station:'reception',
  procedure_room:'exam',ed_treatment:'exam',resuscitation:'exam',xray_room:'exam',ultrasound:'exam',sample_collection:'exam',
  isolation_room:'patient',icu_room:'patient',recovery:'patient',equipment_store:'storage',sterile_store:'storage',
  stairs:null,stair:null,elevator:null,lift:null,service_elevator:null,roof_deck:null,mep:null,shaft:null,mihrab:null,
};
const NAME_KIND=[
  [/مكتب[ةه]|مصادر\s*(ال)?تعلم|library/i,'library'],
  [/معمل\s*(ال)?حاسب|حاسب\s*آلي|computer\s*lab/i,'computer_lab'],
  [/مختبر|معمل|\blab\b|laborator/i,'lab'],
  [/^\s*(ال)?فصل|صف\s*دراسي|classroom/i,'classroom'],
  [/مطعم|مقصف|كافتيريا|كافيه|مقهى|restaurant|cafe|canteen/i,'restaurant'],
  [/انتظار|waiting/i,'waiting'],
  [/ميضأ[ةه]|ميضا[ةه]|مواضئ|وضوء|wudu|ablution/i,'wudu'],
  [/أحذي[ةه]|احذي[ةه]|shoe/i,'shoes'],
  [/خوادم|سيرفر|server/i,'server'],
  [/كراج|جراج|موقف|مواقف|garage|parking/i,'parking'],
  [/نادي\s*رياضي|جيم|gym|fitness/i,'gym'],
  [/ألعاب|العاب|playroom|play\s*area/i,'play'],
  [/ماستر|رئيسي[ةه]?\s*نوم|master/i,'master'],
  [/خادم|سائق|حارس|maid|driver|guard/i,'single_bedroom'],
  [/نوم|bed\s?room|bedroom/i,'bedroom'],
  [/مجلس|majlis|ديواني[ةه]/i,'majlis'],
  [/معيش[ةه]|صال[ةه]\s*(عائلي|جلوس|المعيش)|جلوس|living|family|lounge/i,'living'],
  [/طعام|سفر[ةه]|dining/i,'dining'],
  [/مطبخ|kitchen|pantry/i,'kitchen'],
  [/مغسل[ةه]\s*(ال)?ملابس/,'laundry'],
  [/حمام|دور[ةه]\s*مياه|toilet|bath|wc/i,'bathroom'],
  [/مغاسل|مغسل[ةه]|washroom/i,'washroom'],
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
// In an industrial building these kinds are dressed as rooms; its operational zones are halls.
const INDUSTRIAL_DRESSED=new Set(['office','open_office','meeting','lobby','entrance','reception','waiting','bathroom','wc_room','public_toilet','washroom',
  'kitchen','living','prayer','wudu','shoes','corridor','server','staff','restaurant']);
const INDUSTRIAL_TYPE=/warehouse|industrial|logistic|cold|factory|مستودع|مصنع|تبريد/i;
const OPERATIONAL_ROLE=/storage|cold|receiving|shipping|staging|packing|outbound|inbound|dock|yard|court|expansion|equipment|charging|sorting|picking|production|mep/i;
// Homes and hotels: a runner in a corridor, a bath in a bathroom, a reception room is a majlis.
const HOMELIKE=/villa|house|home|residential|apartment|flat|chalet|resort|hotel|duplex|townhouse|منزل|فيلا|فل[ةه]|شاليه|شقق|شق[ةه]|سكني|فندق|منتجع|استراح/i;
const DWELLING=/villa|house|home|residential|apartment|flat|chalet|duplex|townhouse|منزل|فيلا|فل[ةه]|شاليه|شقق|شق[ةه]|سكني|استراح/i;
const MOSQUE=/mosque|مسجد|جامع/i;

export function isIndustrial(buildingType){return INDUSTRIAL_TYPE.test(String(buildingType||''));}
export function isHomelike(buildingType){const t=String(buildingType||'').trim();return !t||HOMELIKE.test(t);}

// The zones of a working hall, by role or name (English or Arabic); the first match wins.
const HALL_ZONE=[
  [/charg|بطاري/i,'hall_charge'],
  [/cold|freez|chill|تبريد|تجميد|مبرد|مجمد/i,'hall_cold'],
  [/receiv|inbound|استلام|وارد/i,'hall_dock'],
  [/ship|outbound|dispatch|cross_?dock|staging|dock|شحن|صادر|تحميل|رصيف/i,'hall_dock'],
  [/pick|التقاط/i,'hall_pick'],
  [/pack|تغليف|تعبئ/i,'hall_pack'],
  [/sort|فرز/i,'hall_sort'],
  [/\bqc\b|quality|inspect|return|فحص|جود[ةه]|مرتجع/i,'hall_qc'],
  [/mainten|workshop|صيان[ةه]|ورش[ةه]/i,'hall_maint'],
  [/production|manufactur|assembly|factory|process|إنتاج|انتاج|تصنيع|تجميع|مصنع/i,'hall_production'],
  [/yard|court|expansion|parking|ساح[ةه]|توسع[ةه]?|موقف|مواقف/i,null],
  [/mep|electric|generator|plant_room|كهرب|مولد|ميكانيك/i,null],
  [/storage|store|reserve|bulk|تخزين|مخزن|مستودع/i,'hall_storage'],
];
export function hallKind(room){
  const text=`${room?.role||''} ${room?.name||''}`;
  for(const[re,k]of HALL_ZONE)if(re.test(text))return k;
  return 'hall_open';
}
// A toilet for the public (a school's, an office's, a mosque's): a row of cubicles and basins.
const PUBLIC_TOILET=/toilet_(male|female|students|staff|men|women)|^toilets$|^public_toilet$|^restroom$/;
const PUBLIC_NAME=/دورات\s*مياه|دور[ةه]\s*مياه\s*(ال)?(رجال|نساء|طلاب|طالبات|معلم|موظف|عام)/;

// «مغاسل» is the open bay with the washbasins, before the door of the WC: basins and a mirror,
// never a WC in view of the hall. Designs give it the role of a bathroom, or of the lobby it opens
// off. A name that also says a bathroom or a WC («مغاسل ودورة مياه») keeps both.
const BASINS=/مغاسل|مغسل[ةه]|\b(wash\s?basins?|basins?|hand\s?wash)\b/i,BASINS_FIRST=/^\s*(ركن\s+)?(ال)?(مغاسل|مغسل[ةه])/;
const WITH_WC=/حمام|دور(ة|ه|ات)\s*(ال)?مياه|مرحاض|مراحيض|\b(bath|toilet|wc|shower)/i,CLOTHES=/مغسل[ةه]\s*(ال)?ملابس/;

// A loose role with a name that says which room it is (the names of the site's own designs,
// 24 December): a dressing room kept as «storage», the maid's room as «bedroom», a ramp as
// «garage». null: left as the model drew it, a tank and its pumps have no shelves.
const SAID={
  storage:[[/غسيل|laundry/i,'laundry'],[/^(?!.*(مخزن|مستودع)).*(ملابس|dressing)/i,'dressing'],[/خزان(?![ةه\u0627])|مضخ|كهرباء|عدادات|اتصالات|نفايات|\b(tank|pumps?|electrical|meters?|waste)\b/i,null]],
  staff:[[/دور[ةه]\s*مياه|دورات\s*مياه|\b(wc|toilets?)\b/i,'wc_room'],[/مصل[ىي]|prayer/i,'prayer']],
  living:[[/^\s*(غرف[ةه]\s+)?(ال)?(طعام|سفر[ةه]|مقلط)|^\s*dining/i,'dining'],[/^\s*(ال)?مجلس(?!\s*(ال)?عائل)|^\s*majlis/i,'majlis']],
  bedroom:[[/خادم|سائق|حارس|عامل[ةه]|مربي[ةه]|maid|driver|guard|nanny/i,'single_bedroom']],
  parking:[[/ممر|منحدر|\b(ramp|aisle|walkway)\b/i,null]],
};

// The kind of a space, or null when it must stay as the model drew it.
export function spaceKind(room,buildingType=''){
  // a room drawn without a name (the warehouse example's offices) is read by its id: «meeting_room»
  const role=String(room?.role||'').trim().toLowerCase(),name=String(room?.name||room?.roomId||''),type=String(buildingType||'');
  const industrial=isIndustrial(type);
  if(industrial&&(OPERATIONAL_ROLE.test(role)||room?.open))return hallKind(room);
  let kind;
  if(Object.hasOwn(ROLE_KIND,role))kind=ROLE_KIND[role];
  else kind=(NAME_KIND.find(([re])=>re.test(name))||[])[1]??null;
  // a role says what a room is, its name which one: «غرفة نوم ماستر» with role bedroom
  if(kind==='bedroom'&&/ماستر|رئيسي|master/i.test(name))kind='master';
  if(kind==='storage'&&industrial)return hallKind({role:'storage',name});
  if(kind==='reception'&&DWELLING.test(type))kind='majlis';
  if(!WITH_WC.test(name)&&!PUBLIC_TOILET.test(role)&&(kind==='bathroom'?BASINS:BASINS_FIRST).test(name)
    &&(['bathroom','corridor','lobby','entrance'].includes(kind)||!Object.hasOwn(ROLE_KIND,role)))kind=CLOTHES.test(name)?'laundry':'washroom';
  const said=(SAID[kind]||[]).find(([re])=>re.test(name));if(said){if(!said[1])return null;kind=said[1];}
  if(kind==='bathroom'){
    const area=(+room?.w||0)*(+room?.d||0);
    if((PUBLIC_TOILET.test(role)||PUBLIC_NAME.test(name))&&area>=7.5)kind='public_toilet';
    else if(/دور[ةه]\s*مياه|\btoilet|\bwc\b|powder|restroom/i.test(`${role} ${name}`)&&!/حمام|bath/i.test(name))kind='wc_room';
  }
  if(kind==='entrance'&&MOSQUE.test(type))kind='shoes';
  // a staff room that is the staff's rest room is their canteen: a counter and tables to sit at,
  // not a second row of lockers beside the locker room
  if(kind==='staff'&&/استراح|rest[\s_-]*area|break[\s_-]*room|canteen|كافتيري|كافيتري|مقصف/i.test(name))kind='restaurant';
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

// Keep the plan, camera and walk colliders on the same rotated footprint.
export function footprint({x,z,w,d,rot=0}){
  const c=Math.abs(Math.cos(rot)),s=Math.abs(Math.sin(rot)),hx=(w*c+d*s)/2,hz=(d*c+w*s)/2;
  return [x-hx,z-hz,x+hx,z+hz];
}

// Every way through the room's walls: the doors it lists, and those the room beside it lists on
// their common line (crossings), each cut to this room's own stretch of wall. One list for all that
// keeps clear of a door, whichever of the two rooms wrote it.
function waysOf(room){
  const own=(room.doors||[]).map(o=>({edge:o.edge,offset:o.offset,width:o.width||.9}));
  for(const e of EDGES)for(const [from,to]of room.crossed?.[e]||[]){
    const a=Math.max(from,0),b=Math.min(to,e==='N'||e==='S'?room.w:room.d),c=(a+b)/2;
    if(b-a>.02&&!own.some(o=>o.edge===e&&Math.abs(o.offset-c)<(o.width+b-a)/2))own.push({edge:e,offset:c,width:b-a});
  }
  return own;
}
// The way straight on between two doors that face each other: people walk it without a turn, so in a
// passage, an entrance or a lobby nothing put there for show stands in it (KEPT_STRAIGHT). The owner
// walked his block of flats and never saw its stair (28 Dec 2026): a console stood 4 cm into the way
// from the street door of a 1.4 m passage to the lobby the stair opens on, and stopped the walk.
const KEPT_STRAIGHT=new Set(['entrance','lobby','corridor','waiting','reception']),WAY_HALF=.4;
function straightWays(room){
  const ways=waysOf(room),out=[];
  for(const a of ways)for(const b of ways){
    if(!(a.edge==='N'&&b.edge==='S'||a.edge==='W'&&b.edge==='E'))continue;
    const low=Math.max(a.offset-a.width/2,b.offset-b.width/2),high=Math.min(a.offset+a.width/2,b.offset+b.width/2);
    if(high-low<.6)continue;
    const from=Math.max(low,Math.min(a.offset,b.offset)-WAY_HALF),to=Math.min(high,Math.max(a.offset,b.offset)+WAY_HALF);
    if(to-from>=.6)out.push(a.edge==='N'?[from,0,to,room.d]:[0,from,room.w,to]);
  }
  return out;
}

// Room for a person between two things that stand (the walk's body is 56 cm wide).
const PASS_HALF=.3;

export class Plan{
  constructor(room){
    this.w=room.w;this.d=room.d;this.h=room.h||3;this.m=room.inset??.12;
    this.items=[];this.solid=[];this.keep=[];this.straight=[];this.open={N:[],S:[],W:[],E:[]};
    for(const door of waysOf(room)){
      const e=door.edge,c=door.offset,half=door.width/2;if(!this.open[e])continue;
      this.open[e].push({a:c-half,b:c+half,door:true});
      // the way through a door stays clear a full step into the room; through a wide opening
      // people walk down its middle. In a room too shallow for that and a WC opposite (a small
      // toilet), the step is what is left in front of the WC.
      const way=2*half<=1.3?2*half+.24:Math.max(1.3,2*half*.8),across=e==='N'||e==='S'?this.d:this.w;
      const step=Math.min(1,Math.max(.55,across-.8-this.m));
      this.keep.push(this.box(e,c,step/2,way,step));
    }
    this.doorways=this.keep.slice();this.ways=waysOf(room);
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
  free(b){return this.inside(b)&&!this.keep.some(k=>overlaps(b,k))&&!this.straight.some(k=>overlaps(b,k))&&!this.solid.some(s=>overlaps(b,s));}
  // Can a person walk from every door to every other, round all that stands? Exact: the floor is cut
  // along the edges of each piece widened by half a person, and followed from the first door.
  through(){
    const h=PASS_HALF,near=this.m+h,ways=this.ways.filter(w=>w.width>2*h+.02);if(ways.length<2)return true;
    const strips=ways.map(w=>this.box(w.edge,w.offset,near/2,w.width-2*h,near)),floor=[[near,near,this.w-near,this.d-near],...strips];
    const stands=this.items.filter(i=>!i.soft&&!i.wall&&!i.ceiling&&i.w&&i.d&&(i.h??1)>.25).map(i=>{const b=footprint(i);return[b[0]-h,b[1]-h,b[2]+h,b[3]+h];});
    const lines=k=>[...new Set([...floor,...stands].flatMap(b=>[b[k],b[k+2]]))].sort((a,b)=>a-b).filter((v,i,all)=>!i||v-all[i-1]>1e-6);
    const xs=lines(0),zs=lines(1),n=xs.length-1,holds=(b,x,z)=>x>b[0]&&x<b[2]&&z>b[1]&&z<b[3],seen=new Set();
    const open=(i,j)=>{if(i<0||j<0||i>=n||j>=zs.length-1)return false;const x=(xs[i]+xs[i+1])/2,z=(zs[j]+zs[j+1])/2;return floor.some(b=>holds(b,x,z))&&!stands.some(b=>holds(b,x,z));};
    const cells=strips.map(b=>{const out=[];for(let i=0;i<n;i++)for(let j=0;j<zs.length-1;j++)if(holds(b,(xs[i]+xs[i+1])/2,(zs[j]+zs[j+1])/2)&&open(i,j))out.push(j*n+i);return out;});
    const next=cells[0].slice(0,1);next.forEach(c=>seen.add(c));
    while(next.length){const c=next.pop(),i=c%n,j=(c-i)/n;for(const[a,b]of[[i+1,j],[i-1,j],[i,j+1],[i,j-1]])if(!seen.has(b*n+a)&&open(a,b)){seen.add(b*n+a);next.push(b*n+a);}}
    return cells.every(list=>list.some(c=>seen.has(c)));
  }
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
    const b=footprint({x,z,w,d,rot});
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

// ------------------------------------------------------- fixed finishing ----
// Skirtings, cornices, window surrounds, wall panels and a hung lamp. Every piece keeps to the
// finished faces of the room's own walls, off the doors (written in this room or in the one
// beside it) and off the windows; no size of a room is read from them.
// Which kinds of room take which finishing. A dwelling's sitting rooms are dressed most.
const PLAIN=new Set(['parking','server','balcony','terrace','porch']);
const WET=new Set(['bathroom','washroom','laundry','wc_room','public_toilet','wudu']);
const PANELLED=new Set(['living','majlis','dining','master','lobby','entrance','guest_room','reception','meeting']);
const TIMBER=new Set(['majlis','dining','lobby']);
const HUNG=new Set(['majlis','living','lobby','reception']);

// The face of the wall: the plan keeps furniture 2 cm off it.
const faceOf=p=>p.m-.02;
function standing(p,room,e){return !room.shaped&&!room.glazed&&!room.open&&(!room.sides||room.sides.includes(e));}
// The stretches of wall e that `cuts` leave free, at least `least` long.
function between(p,e,cuts,least){
  const f=faceOf(p),L=p.len(e),out=[];let u=f;
  for(const[a,b]of cuts.filter(c=>c[1]>f&&c[0]<L-f).sort((m,n)=>m[0]-n[0])){if(a-u>=least)out.push([u,a]);u=Math.max(u,b);}
  if(L-f-u>=least)out.push([u,L-f]);
  return out;
}
const doorsOn=(p,e,pad)=>p.open[e].filter(o=>o.door).map(o=>[o.a-pad,o.b+pad]);
function wallItem(p,kind,e,a,b,extra){const[x,z]=p.at(e,(a+b)/2,faceOf(p));p.items.push({kind,x,z,w:b-a,rot:ROT[e],edge:e,wall:true,soft:true,fitout:true,...extra});}

// A lamp hung over the middle of a sitting room high enough for it, unless the design's own
// light points are elsewhere (then those are the room's lamps).
function centrepiece(p,kind,{homelike}={}){
  if(!HUNG.has(kind)||kind!=='lobby'&&kind!=='reception'&&!homelike)return;
  const w=p.w-2*p.m,d=p.d-2*p.m;if(Math.min(w,d)<3||w*d<13||p.h<2.75)return;
  p.hung={x:p.w/2,z:p.d/2};
  p.items.push({kind:'chandelier',x:p.w/2,z:p.d/2,y:p.h,w:Math.min(1.25,Math.max(.7,Math.min(w,d)*.2)),rot:0,ceiling:true,soft:true,fitout:true});
}

function fitout(p,room,kind,{homelike=false,type='',had=false}={}){
  if(PLAIN.has(kind)||room.open||room.shaped)return;
  const wet=WET.has(kind),top=p.h-.012-(p.tray?p.tray.drop:0);
  for(const e of EDGES){
    if(!standing(p,room,e))continue;
    if(!wet)for(const[a,b]of between(p,e,doorsOn(p,e,.075),.12))wallItem(p,'skirting',e,a,b);
    wallItem(p,'cornice',e,faceOf(p),p.len(e)-faceOf(p),{y:top,ceiling:true,rich:!!p.tray});
    for(const win of p.windows(e)){if(win.width<.5||win.top>p.h-.1)continue;const[x,z]=p.at(e,win.c,faceOf(p));p.items.push({kind:'surround',x,z,w:win.width,rot:ROT[e],edge:e,sill:win.sill,top:win.top,wall:true,soft:true,fitout:true});}
  }
  if(p.tray&&TIMBER.has(kind)&&(homelike||kind==='lobby')){
    const w=p.w-2*(p.m+p.tray.band)+.04,d=p.d-2*(p.m+p.tray.band)+.04;
    if(Math.min(w,d)>1.4)p.items.push({kind:'timber_ceiling',x:p.w/2,z:p.d/2,y:p.h-.012,w,d,rot:0,ceiling:true,soft:true,fitout:true});
  }
  if(!PANELLED.has(kind))return;
  // what already hangs or stands high on each wall is kept clear
  const busy=e=>[...doorsOn(p,e,.16),...p.windows(e).map(o=>[o.a-.44,o.b+.44]),
    ...p.items.filter(i=>i.edge===e&&!i.fitout&&i.kind!=='curtain'&&(i.wall||(i.h||0)>1.15)).map(i=>{const u=e==='N'||e==='S'?i.x:i.z;return[u-i.w/2-.1,u+i.w/2+.1];})];
  const spans=EDGES.filter(e=>standing(p,room,e)).flatMap(e=>between(p,e,busy(e),.55).map(([a,b])=>({e,a,b}))).sort((m,n)=>(n.b-n.a)-(m.b-m.a));
  // a majlis has one carved screen on its longest free wall, at the middle of it
  if(kind==='majlis'&&homelike&&spans[0]&&spans[0].b-spans[0].a>=1.5&&p.h>=2.6){
    const s=spans.shift(),w=Math.min(2.2,s.b-s.a-.5),c=(s.a+s.b)/2;
    wallItem(p,'carved_screen',s.e,c-w/2,c+w/2,{y0:1.02,h:Math.min(1.35,top-.32-1.02)});
    for(const[a,b]of[[s.a,c-w/2-.12],[c+w/2+.12,s.b]])if(b-a>=.55)spans.push({e:s.e,a,b});
  }
  for(const s of spans){
    const n=Math.max(1,Math.round((s.b-s.a)/1.05)),gap=.12,w=(s.b-s.a-gap*(n+1))/n;if(w<.34)continue;
    for(let k=0;k<n;k++){const a=s.a+gap+k*(w+gap);wallItem(p,'wall_panel',s.e,a,a+w,{top:top-.2});}
  }
}

// ---------------------------------------------------------------- dressing ----
// The room's finishes: a plastered ceiling (a dropped band with hidden light in the main
// rooms of a home) and, in a home's dry rooms, a warm stone floor.
const TRAY=new Set(['living','majlis','dining','bedroom','master','single_bedroom','entrance','lobby','guest_room','reception']);
const BARE_FLOOR=new Set(['parking','server']);
function finishes(p,kind,industrial){
  const w=p.w-2*p.m+.05,d=p.d-2*p.m+.05,side=Math.min(w,d);
  p.tray=!industrial&&TRAY.has(kind)&&side>=2.9&&p.h>=2.7?{band:Math.min(.55,Math.max(.36,side*.13)),drop:.13}:null;
  p.items.push({kind:'ceiling',x:p.w/2,z:p.d/2,y:p.h,w,d,rot:0,ceiling:true,soft:true,finish:true,...(p.tray?{tray:true,...p.tray}:{})});
  if(!industrial&&!WET.has(kind)&&!BARE_FLOOR.has(kind))p.items.push({kind:'floor',x:p.w/2,z:p.d/2,w,d,rot:0,soft:true,finish:true});
}
// The design's own light points, each drawn as a fitting where the design put it: a flush
// lamp for a light, a downlight for a spot. A lamp already hung there (over a dining table)
// stands for the point. The viewer hides the point's plain marker while this is shown.
function ownLights(p,points=[]){
  const t=p.tray,edge=t?p.m+t.band:0,out=[];
  for(const l of points){
    const hung=p.items.find(i=>i.kind==='pendant'&&Math.hypot(i.x-l.x,i.z-l.z)<.8);
    if(hung){if(hung.point===undefined)hung.point=l.index;out.push(l);continue;}
    // a lamp hung in the middle of the room is the design's own light there: it hangs in its place
    const middle=l.type!=='spot'&&p.items.find(i=>i.kind==='chandelier'&&i.point===undefined&&Math.hypot(i.x-l.x,i.z-l.z)<.8);
    if(middle){Object.assign(middle,{x:l.x,z:l.z,point:l.index,given:true});p.hung={x:l.x,z:l.z};out.push(l);continue;}
    const under=t&&(l.x<edge||l.x>p.w-edge||l.z<edge||l.z>p.d-edge);
    p.items.push({kind:l.type==='spot'?'downlight':'ceiling_lamp',x:l.x,z:l.z,y:p.h-.012-(under?t.drop:0),ceiling:true,soft:true,given:true,point:l.index});
    out.push(l);
  }
  return out;
}
function lights(p,spacing=2,own=[]){
  spacing=Math.max(spacing,Math.sqrt(p.w*p.d/60));   // a large room is lit, not studded: 60 fittings at most
  const nx=Math.max(1,Math.round(p.w/spacing)),nz=Math.max(1,Math.round(p.d/spacing)),t=p.tray,edge=t?p.m+t.band:0;
  for(let i=0;i<nx;i++)for(let k=0;k<nz;k++){
    const x=(i+.5)*p.w/nx,z=(k+.5)*p.d/nz,under=t&&(x<edge||x>p.w-edge||z<edge||z>p.d-edge);
    if(p.hung&&Math.hypot(p.hung.x-x,p.hung.z-z)<.75)continue;
    if(own.some(l=>Math.hypot(l.x-x,l.z-z)<.5))continue;   // the design's own fitting hangs here
    p.items.push({kind:'downlight',x,z,y:p.h-.012-(under?t.drop:0),ceiling:true,soft:true});
  }
}
function curtains(p){
  for(const e of EDGES)for(const win of p.windows(e)){
    if(win.sill>1.25||win.top-win.sill<.9||win.width<.8)continue;
    const top=Math.min(p.h-(p.tray?.22:.06),win.top+.22),[x,z]=p.at(e,win.c,p.m+.05);
    // the rail passes the window by 45 cm on each side, and ends at the side wall or at a door
    // that is nearer; the panels hang at its ends or beside the window
    const doors=p.open[e].filter(o=>o.door),rail=[Math.max(win.a-.45,faceOf(p),...doors.filter(o=>o.b<=win.a+.02).map(o=>o.b+.05)),
      Math.min(win.b+.45,p.len(e)-faceOf(p),...doors.filter(o=>o.a>=win.b-.02).map(o=>o.a-.05))].map(u=>u-win.c);
    const hung=[Math.max(-win.width/2-.16,rail[0]+.18),Math.min(win.width/2+.16,rail[1]-.18)];
    // a panel hangs to the floor, stops above low furniture standing under it, and is left
    // out where something tall stands in its place
    const drop=side=>{const b=p.box(e,win.c+hung[side<0?0:1],p.m+.1,.36,.2);let y=.03;for(const s of p.solid)if(overlaps(b,s))y=Math.max(y,(s[4]||1)+.04);return y>win.sill+.2?null:y;};
    const left=drop(-1),right=drop(1);if(left===null&&right===null)continue;
    p.items.push({kind:'curtain',x,z,w:win.width,rot:ROT[e],edge:e,top,left,right,rail,hung,sill:win.sill,soft:true,wall:true});
  }
}
// An armchair and its lamp in a free corner, turned to the middle of the room.
function readingCorner(p){
  const c=p.corner(1.2);if(!c)return;
  const chair=p.float('armchair',c[0],c[1],.84,.84,face(c[0],c[1],p.w/2,p.d/2),{h:.8});
  if(chair)p.float('floorlamp',c[0]+(c[0]<p.w/2?-.05:.05),c[1]+(c[1]<p.d/2?.75:-.75),.36,.36,0,{h:1.6});
}
function plant(p,size=.5,extra={}){const c=p.corner(size);if(c)p.float('plant',c[0],c[1],size,size,0,{h:1.5,...extra});}

// Sample each free span at its centre and either end. A front approach may
// share walking space with another approach or an entrance, never a fixture.
function wallOptions(p,edges,w,d,wall,reach=.6){
  const out=[];
  for(const e of edges){
    if(p.depth(e)<2*p.m+d+reach-EPS)continue;
    for(const[a,b]of p.intervals(e,d,wall)){
      if(b-a<w-EPS)continue;
      for(const u of new Set([(a+b)/2,a+w/2,b-w/2])){
        const front=p.box(e,u,p.m+d+reach/2,Math.min(w,.62),reach);
        if(p.solid.some(s=>overlaps(front,s)))continue;
        out.push({e,u,w,d,box:p.box(e,u,p.m+d/2,w,d),front});
      }
    }
  }
  return out;
}
const compatible=(a,b)=>!overlaps(a.box,b.box)&&!overlaps(a.front,b.box)&&!overlaps(b.front,a.box);

function showerOptions(p){
  const k=p.keep[0],cx=k?(k[0]+k[2])/2:p.w/2,cz=k?(k[1]+k[3])/2:p.d/2,out=[];
  for(const s of [.95,.85]){
    const m=p.m+s/2;
    for(const a of ['N','S'])for(const b of ['W','E']){
      const x=b==='W'?m:p.w-m,z=a==='N'?m:p.d-m,box=footprint({x,z,w:s,d:s});
      if(!p.free(box)||!p.wallClear(a,x-s/2,x+s/2,{windows:'ok'})||!p.wallClear(b,z-s/2,z+s/2,{windows:'ok'}))continue;
      // The renderer leaves a 60 cm opening at the outer corner. Try
      // access from either side before giving up on this corner.
      for(const e of [a,b]){
        const u=e===a?(b==='W'?p.m+s-.3:p.w-p.m-s+.3):(a==='N'?p.m+s-.3:p.d-p.m-s+.3);
        const front=p.box(e,u,p.m+s+.3,.6,.6);
        if(p.inside(front))out.push({x,z,s,walls:[a,b],entry:e,box,front,rank:Math.hypot(x-cx,z-cz)+s*2});
      }
    }
  }
  return out.sort((a,b)=>b.rank-a.rank);
}

function bathroomSet(p,bath){
  const area=p.w*p.d,own=p.items.find(i=>i.given&&i.kind==='wc'),bathed=p.items.some(i=>i.given&&(i.kind==='shower'||i.kind==='bathtub'));
  // the design's own WC stays where it is, with room before it; the rest is placed round it
  const toilets=own?[{own:true,box:footprint(own),front:footprint({x:own.x+Math.sin(own.rot)*(own.d/2+.25),z:own.z+Math.cos(own.rot)*(own.d/2+.25),w:.5,d:.5})}]:wallOptions(p,p.walls(e=>(p.hasDoor(OPPOSITE[e])?-.6:0)+(p.hasDoor(e)?-1:0)+p.len(e)*.1),
    .78,.7,{windows:'under',height:.85},clamp(Math.min(p.w,p.d)-2*p.m-.7,.5,.6));
  const edges=p.walls(e=>(p.windows(e).length?-2:0)+p.len(e)*.2-(p.hasDoor(e)?.5:0));
  const wide=bath?clamp(Math.max(p.w,p.d)*.42,.7,1.3):.7;
  const basins=[...new Set([wide,.7,.55])].flatMap(w=>wallOptions(p,edges,w,.5,{windows:'avoid'}));
  if(Math.min(p.w,p.d)<1.6)basins.push(...wallOptions(p,edges,.42,.42,{windows:'avoid'}),...wallOptions(p,edges,.42,.4,{windows:'avoid'}));
  const showers=bath&&!bathed&&area>=3?showerOptions(p):[];
  // Find a working WC and basin together. Prefer a smaller basin over
  // losing the shower. Only look for a bathtub after the essentials fit.
  let pair=null,shower=null;
  search:for(const v of basins)for(const wc of toilets){
    if(!compatible(v,wc))continue;
    pair??={wc,v};
    if(!showers.length)break search;
    shower=showers.find(s=>compatible(v,s)&&compatible(wc,s));
    if(shower){pair={wc,v};break search;}
  }
  const {wc,v}=pair||{wc:toilets[0],v:toilets.length?null:basins[0]};
  if(wc&&!own)p.put('wc',wc.e,wc.u,wc.w,wc.d,{h:.8});
  if(v){
    const basin=p.put('vanity',v.e,v.u,v.w,v.d,{h:.96});
    if(bath){
      const [x,z]=p.at(v.e,v.u,p.m+v.d+.3);
      p.float('mat',x,z,Math.min(.62,v.w),.5,basin.rot,{soft:true});
    }
  }
  if(shower){
    const {x,z,s,walls,entry}=shower;
    p.float('shower',x,z,s,s,0,{h:2,walls,entry});
  }
  if(bath&&!bathed&&pair&&area>=7){
    const tub=wallOptions(p,p.walls(e=>-Math.abs(p.len(e)-2.2)),1.72,.78,{windows:'under',height:.6})
      .find(t=>compatible(t,wc)&&compatible(t,v)&&(!shower||compatible(t,shower)));
    if(tub)p.put('bathtub',tub.e,tub.u,tub.w,tub.d,{h:.58});
  }
}

// Chair centres are measured in the table's own frame. Reserve 80 cm from
// a seated edge of the table to the wall (70 cm for a two-person set).
// Reduce seating before compromising an entrance.
function diningSet(p){
  const area=p.w*p.d,limit=area>=16&&Math.max(p.w,p.d)>=4.4?8:area>=9.5?6:4;
  const sets=[[8,2.3,1.05,true],[6,1.8,.95,true],[6,1.9,.9,false],[4,1.25,.85,true],[4,1.25,.8,false],[2,.8,.75,false]];
  for(const [n,w,d,ends]of sets){
    if(n>limit)continue;
    const per=(n-(ends?2:0))/2,positions=[];
    for(let k=0;k<per;k++){
      const lx=(k-(per-1)/2)*(w-(ends?.5:0))/per;
      positions.push([lx,-d/2-.28,0],[lx,d/2+.28,Math.PI]);
    }
    if(ends)positions.push([-w/2-.28,0,Math.PI/2],[w/2+.28,0,-Math.PI/2]);
    for(const along of [p.w>=p.d,p.w<p.d]){
      const rot=along?0:Math.PI/2,rx=w/2+(ends?.8:.15),rz=d/2+(n===2?.7:.8);
      const dx=p.w/2-p.m-(along?rx:rz),dz=p.d/2-p.m-(along?rz:rx);
      if(dx<-EPS||dz<-EPS)continue;
      // Search the middle first, then shift toward each available edge.
      for(const [sx,sz]of [[0,0],[1,0],[-1,0],[0,1],[0,-1],[1,1],[-1,1],[1,-1],[-1,-1]]){
        const x=p.w/2+sx*dx,z=p.d/2+sz*dz;
        const table={x,z,w,d,rot};
        if(!p.free(footprint(table)))continue;
        const chairs=positions.map(([lx,lz,r])=>({x:x+(along?lx:lz),z:z+(along?lz:-lx),w:.46,d:.52,rot:r+rot}));
        if(chairs.every(seat=>p.free(footprint(seat))))return {table,chairs};
      }
    }
  }
  return null;
}

function deskSet(p,edges,widths,depth,monitor){
  for(const w of widths){
    const desks=wallOptions(p,edges,w,depth,{windows:'under',height:.76},.86);
    for(const {e,u}of desks){
      const [x,z]=p.at(e,u,p.m+depth+.37);
      if(!p.free(footprint({x,z,w:.62,d:.62})))continue;
      const desk=p.put('desk',e,u,w,depth,{h:.76,monitor});
      p.float('office_chair',x,z,.62,.62,desk.rot+Math.PI,{h:1.06});
      return;
    }
  }
}

// A door clearance alone can still leave two entrances on opposite sides
// of a sofa. For a through-room, try a straight, L or U-shaped 70 cm aisle
// between all entrance pads. Prefer the route that keeps the main pieces.
// Only re-stage a blocked layout. Never move the model's own items.
const THROUGH_ROOMS=new Set(['living','majlis','entrance','lobby','bedroom','single_bedroom','master','dining','kitchen','dressing','office']);
function* aisleOptions(p){
  const r=.35,low=p.m+r,x1=p.w-low,z1=p.d-low;
  const pads=p.keep.map(([a,b,c,d])=>[clamp((a+c)/2,low,x1),clamp((b+d)/2,low,z1)]);
  for(const along of [true,false]){
    const points=along?pads:pads.map(([x,z])=>[z,x]);
    const hi=along?z1:x1,locations=points.map(([u])=>u);
    const left=Math.min(...locations),right=Math.max(...locations);
    const rect=(a,b,c,d)=>along?[a-r,b-r,c+r,d+r]:[b-r,a-r,d+r,c+r];
    for(const t of new Set([points[0][1],points[1][1],low,hi,(low+hi)/2])){
      yield [rect(left,t,right,t),...points.map(([u,v])=>rect(u,Math.min(t,v),u,Math.max(t,v)))];
    }
  }
}
const MAIN=['bed','sofa','majlis','dining_table','kitchen_run','desk'];
// The aisles to try, the one past the least furniture first and of two equal ones the shorter;
// none when the room as it stands already has one.
function throughAisles(p){
  if(p.keep.length<2||!p.solid.length)return [];
  const furniture=p.items.filter(i=>!i.soft&&!i.wall&&!i.ceiling&&i.w&&i.d).map(i=>({
    box:footprint(i),cost:MAIN.includes(i.kind)?10:1
  })),out=[];
  for(const aisle of aisleOptions(p)){
    let cost=0;
    for(const f of furniture)if(aisle.some(b=>overlaps(b,f.box)))cost+=f.cost;
    if(!cost)return [];
    out.push({cost:cost+aisle.reduce((sum,[a,b,c,d])=>sum+c-a+d-b,0)/1000,aisle});
  }
  return out.sort((a,b)=>a.cost-b.cost).map(o=>o.aisle);
}
// The room staged again with the aisle that costs it the fewest main pieces, and of those the one
// that leaves it the fullest: a through-room keeps its screen and armchairs where a way past them
// stands open.
function restage(room,kind,o,before,aisles){
  const count=p=>[...MAIN,'wardrobe'].map(k=>p.items.filter(i=>i.kind===k).length),had=count(before);let best=null;
  for(const aisle of aisles){
    const p=new Plan(room);p.keep.push(...aisle);p.straight=before.straight;given(p,room);
    const mode=STAGERS[kind](p,{...o,reserved:true}),lost=count(p).reduce((sum,n,k)=>sum+Math.max(0,had[k]-n),0),full=p.items.length;
    if(!best||lost<best.lost||lost===best.lost&&full>best.full)best={p,mode,lost,full};
  }
  return best;
}

// A bathroom doorway can interrupt a common headboard. Try two distinct
// positions before falling back to a single. Each needs a usable side and
// neither the mattress nor the other furniture may obstruct that side.
function separateBeds(p,order,routes){
  const positions=[];
  for(const bed of wallOptions(p,order,1,2,{windows:'ok'},.55)){
    for(const side of [-1,1]){
      const aisle=p.box(bed.e,bed.u+side*.85,p.m+1.2,.7,1.5);
      if(p.inside(aisle))positions.push({...bed,front:aisle});
    }
  }
  for(const a of positions)for(const b of positions){
    if(!compatible(a,b))continue;
    const path=routes.find(route=>route.every(k=>!overlaps(k,a.box)&&!overlaps(k,b.box)));
    if(!path)continue;
    p.keep.push(...path,a.front,b.front);
    p.put('bed',a.e,a.u,1,2,{h:.6,single:true});
    return p.put('bed',b.e,b.u,1,2,{h:.6,single:true});
  }
  return null;
}

// ---------------------------------------------------------------- stagers ----
const STAGERS={
  bedroom(p,o){
    const area=p.w*p.d,master=o.kind==='master';
    const twin=!master&&(o.singles===2||/(?:^|[^a-z])(?:twin(?:[ _-]+beds?)?|two[ _-]+(?:single[ _-]+)?beds?)(?:$|[^a-z])|سرير(?:ين|ان)|(?:^|[^0-9٠-٩])[2٢]\s*(?:سرير|أسرة)/i.test(o.room?.name||''));
    const single=twin||o.singles===1||o.kind==='single_bedroom'||area<9.5||Math.min(p.w,p.d)<2.75;
    const bw=single?1.0:master||area>=17?1.9:1.6,bl=single?1.92:2.1,dep=bl+.08;
    const order=p.walls(e=>(p.hasDoor(e)?-2:0)+(p.windows(e).length?-1.2:0)+(p.depth(e)>=dep+.8?3:-6)+(p.hasDoor(OPPOSITE[e])?.4:0)+Math.min(p.len(e),5)*.1);
    const entryCount=p.keep.length;
    let bed=null;
    if(twin){
      // During a re-plan the through route is already in p.keep.
      const routes=entryCount>=2&&!o.reserved?[...aisleOptions(p)]:[[]];
      // A shared lamp between two full singles. In a narrower room
      // reduce the central aisle to 72 cm before giving up a bed.
      pair:for(const gap of [.85,.72])for(const e of order){
        if(p.depth(e)<2*p.m+2.65)continue;
        const u=p.span(e,2+gap,2,{windows:'ok'});if(u===null)continue;
        const unit=p.box(e,u,p.m+1,2+gap,2);
        const path=routes.find(route=>route.every(k=>!overlaps(k,unit)));
        if(!path)continue;
        p.keep.push(...path);
        for(const side of [-1,1])bed=p.put('bed',e,u+side*(1+gap)/2,1,2,{h:.6,single:true});
        p.put('nightstand',e,u,.5,.42,{h:.5,lamp:true});
        const [x,z]=p.at(e,u,p.m+1.55);
        p.rug(x,z,2.65,1.4,ROT[e],{tone:'accent'});
        p.keep.push(p.box(e,u,p.m+1.55,gap,2.2));
        break pair;
      }
      if(!bed)bed=separateBeds(p,order,routes);
    }
    const paired=Boolean(bed);
    if(!paired)for(const e of order){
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
    if(!bed){
      // A shorter single can turn across a box room. An 80 cm single
      // also fits between a wall and two aligned central doors.
      const sizes=o.kind==='single_bedroom'?[[.96,1.95],[.8,2]]:[[.96,1.95]];
      compact:for(const [width,length]of sizes)for(const e of order){
        const u=p.span(e,width,length,{windows:'ok'});if(u===null)continue;
        bed=p.put('bed',e,u,width,length,{h:.6,single:true});
        break compact;
      }
    }
    if(bed&&!paired){
      const bw=bed.w,dep=bed.d,bl=dep-.08;
      const e=bed.edge,ns=e==='N'||e==='S',u=ns?bed.x:bed.z,[rx,rz]=p.at(e,u,p.m+dep*.68);
      p.rug(rx,rz,bw+1.3,bl*.8,bed.rot,{tone:'accent'});
      if(!p.windows(e).length)p.hang('art',e,u,1.62,Math.min(1.2,bw*.7),.5);
      if(bed.master&&p.depth(e)-2*p.m-dep>=1.25){const q=p.m+dep+.32,[x,z]=p.at(e,u,q);p.float('bench',x,z,bw*.75,.42,bed.rot,{h:.45});}
    }
    const head=bed?.edge;
    for(const e of p.walls(x=>(x===head?-3:0)+(p.windows(x).length?-2:0)+p.len(x)*.1)){
      let done=false;
      for(const len of single?[1.4,1.0]:[2.4,2.0,1.6,1.2]){const u=p.span(e,len,.6,{windows:'avoid',front:.5});if(u!==null){p.put('wardrobe',e,u,len,.6,{h:2.4});done=true;break;}}
      if(done)break;
    }
    if(!single&&area>=14){for(const e of p.walls(x=>(x===head?-3:0)+p.len(x)*.1)){const u=p.span(e,1.2,.45,{windows:'under',height:.8,front:.4});if(u!==null){p.put('dresser',e,u,1.2,.45,{h:.8});break;}}}
    // a reading corner where a large room would otherwise stand empty
    if(!single&&area>=22)readingCorner(p);
    if(area>=11)plant(p);
    p.keep.length=entryCount;  // throughAisle connects only real doors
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
      const qt=qs-sd/2-.72,[tx,tz]=p.at(e,su,qt);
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
      const span=p.intervals(e,.82,{windows:'under',height:.82}).sort(([a,b],[c,d])=>(d-c)-(b-a))[0];
      if(!span||span[1]-span[0]<1.4)continue;
      const w=Math.min(2.4,span[1]-span[0]),u=(span[1]+span[0])/2;
      p.put('sofa',e,u,w,.82,{h:.82});
      const[x,z]=p.at(e,u,p.m+.82+.7);
      p.float('coffee',x,z,1,.55,ROT[e],{h:.4});
      p.rug(x,z,w+.6,2,ROT[e],{tone:'main'});
      break;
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
    const table=(x,z)=>p.float('coffee',x,z,.7,.7,0,{h:.36,square:true});
    let served=false;
    for(const s of runs&&Math.max(p.w,p.d)>=4.4?[-.55,.55]:[0]){
      if(table(cx+(long?s:0),cz+(long?0:s)))served=true;
    }
    // A passage across the centre can displace both tables. Try one by
    // the longest seating run, preserving a half metre of legroom. float
    // still checks the reserved route, every doorway and all other pieces.
    if(runs&&!served){
      const seats=p.items.filter(i=>i.kind==='majlis').sort((a,b)=>b.w-a.w);
      for(const seat of seats){
        const u=seat.edge==='N'||seat.edge==='S'?seat.x:seat.z;
        const [x,z]=p.at(seat.edge,u,p.m+seat.d+.5+.35);
        if(table(x,z))break;
      }
    }
    plant(p,.5);
  },
  dining(p){
    const set=diningSet(p);if(!set)return;
    const {x,z,w,d,rot}=set.table;
    p.rug(x,z,w+1.5,d+1.5,rot,{tone:'main'});
    p.float('dining_table',x,z,w,d,rot,{h:.76});
    for(const seat of set.chairs)p.float('chair',seat.x,seat.z,seat.w,seat.d,seat.rot,{h:.92});
    p.items.push({kind:'pendant',x,z,y:p.h,w:Math.min(1.2,w*.55),rot,ceiling:true,soft:true});
    for(const e of p.walls(q=>p.len(q)-(p.hasDoor(q)?1:0))){
      const u=p.span(e,1.6,.45,{windows:'under',height:.85,front:.6});
      if(u===null)continue;
      p.put('sideboard',e,u,1.6,.45,{h:.82});
      if(!p.windows(e).length)p.hang('art',e,u,1.6,.9,.6);
      break;
    }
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
  bathroom(p){bathroomSet(p,true);},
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
  corridor(p,o){
    if(o.homelike===false)return;   // a school's or an office's corridor stays clear
    const along=p.w>=p.d,L=Math.max(p.w,p.d),W=Math.min(p.w,p.d);
    if(W>=1.2&&L>=3)p.rug(p.w/2,p.d/2,along?L-1.2:Math.min(.9,W-.5),along?Math.min(.9,W-.5):L-1.2,0,{tone:'runner'});
  },
  office(p){
    const walls=p.walls(x=>(p.windows(x).length?1:0)+p.len(x)*.1-(p.hasDoor(x)?1:0));
    deskSet(p,walls,[1.5,1.2],.72,true);
    if(!p.items.some(i=>i.kind==='desk'))deskSet(p,walls,[1.05],.55,true);
    // A standing workstation in a tiny office where a chair blocks the door.
    if(!p.items.some(i=>i.kind==='desk')){
      const desk=wallOptions(p,walls,1.05,.55,{windows:'under',height:1.05})[0];
      if(desk)p.put('desk',desk.e,desk.u,desk.w,desk.d,{h:1.05,monitor:true,standing:true});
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
      for(const k of[-1,1]){const[cx,cz]=at(u+k*.78);p.float('outdoor_chair',cx,cz,.62,.62,face(cx,cz,x,z),{h:.75});}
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
  washroom(p,o){
    // a home's: one stone counter with its mirror, two bowls where there is room, a plant
    if(o?.homelike!==false){
      const edges=p.walls(e=>(p.windows(e).length?-2:0)+p.len(e)*.2-(p.hasDoor(e)?.5:0));
      const at=[1.6,1.3,1,.8,.6,.42].flatMap(w=>wallOptions(p,edges,w,w<.5?.42:.5,{windows:'avoid'}))[0];
      if(at)p.put('vanity',at.e,at.u,at.w,at.d,{h:.96,bowls:at.w>=1.5?2:1,towels:at.w>=.8});
      if(p.w*p.d>=3.2)plant(p,.4);
      return;
    }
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
    const c=p.corner(1.2);if(c)p.float('armchair',c[0],c[1],.84,.84,Math.atan2(p.w/2-c[0],p.d/2-c[1]),{h:.8});
  },
  prayer(p){p.rug(p.w/2,p.d/2,p.w-.6,p.d-.6,0,{tone:'prayer',rows:Math.max(1,Math.floor((p.d-.6)/1.2))});},
  retail(p){
    let n=0;
    for(const e of p.walls(x=>p.len(x)-(p.hasDoor(x)?2:0)))for(const[a,b]of p.intervals(e,.45,{windows:'avoid'})){for(let u=a+.6;u+.6<=b+EPS&&n<14;u+=1.2){p.put('shelving',e,u,1.16,.45,{h:2,retail:true});n++;}}
    const door=p.keep[0];if(door&&!p.items.some(i=>i.given&&i.kind==='counter')){const x=clamp((door[0]+door[2])/2+1.6,p.m+.9,p.w-p.m-.9),z=clamp((door[1]+door[3])/2,p.m+.5,p.d-p.m-.5);p.float('counter',x,z,1.6,.6,0,{h:1});}
  },
  // a basin and a WC, nothing to bathe in
  wc_room(p){bathroomSet(p,false);},
  // a row of cubicles along the longest wall, basins facing them
  public_toilet(p){
    const longest=(e,dep,opt)=>p.intervals(e,dep,opt).sort((a,b)=>(b[1]-b[0])-(a[1]-a[0]))[0];
    for(const e of p.walls(x=>p.len(x)-(p.hasDoor(x)?2.5:0)-(p.windows(x).length?1:0))){
      if(p.depth(e)-2*p.m<1.45+1.05)continue;
      const iv=longest(e,1.45,{windows:'under',height:2.05});if(!iv)continue;
      const n=Math.min(8,Math.floor((iv[1]-iv[0])/.95));if(n<1)continue;
      const len=n*.95,u=iv[0]+len/2;p.put('cubicles',e,u,len,1.45,{h:2.05,n});
      p.keep.push(p.box(e,u,p.m+1.45+.52,len,1.04));   // the way along the doors
      for(const v of[OPPOSITE[e],...EDGES.filter(x=>x!==e&&x!==OPPOSITE[e])]){
        const vi=longest(v,.5,{windows:'avoid'});if(!vi)continue;const k=Math.min(4,Math.floor((vi[1]-vi[0])/.9));if(k<1)continue;
        for(let i=0;i<k;i++)p.put('vanity',v,vi[0]+.45+i*.9,.8,.5,{h:.86});break;
      }
      return;
    }
    STAGERS.wc_room(p);
  },
  // a hotel room: the bed, a desk with a chair, a screen facing the bed
  guest_room(p,o){
    STAGERS.bedroom(p,{kind:'bedroom',room:o.room});
    const bed=p.items.find(i=>i.kind==='bed');
    deskSet(p,p.walls(x=>(x===bed?.edge?-4:0)+(p.windows(x).length?.5:0)-(p.hasDoor(x)?1:0)),[1.1],.55,false);
    if(bed){const e=OPPOSITE[bed.edge],u=bed.edge==='N'||bed.edge==='S'?bed.x:bed.z;p.hang('tv',e,u,1.25,1.1,.64);}
  },
  // a front desk with the staff behind it, facing whoever comes in; seats to wait on
  reception(p,o){
    for(const e of p.walls(x=>(p.hasDoor(x)?-3:0)+(p.windows(x).length?-.5:0)+Math.min(p.len(x),6)*.2)){
      const L=p.len(e),len=clamp(L-1.6,1.4,3.2),q=p.m+.95+.35;
      if(p.depth(e)-q-.35<1.1)continue;
      for(const du of[0,.4,-.4,.8,-.8]){
        const u=clamp(L/2+du,p.m+len/2+.1,L-p.m-len/2-.1),b=p.box(e,u,q,len,.7),staff=p.box(e,u,p.m+.48,len,.9);
        if(!p.free(b)||!p.free(staff))continue;
        const[x,z]=p.at(e,u,q);p.items.push({kind:'reception_desk',x,z,w:len,d:.7,h:1.1,rot:ROT[e]});p.solid.push([...b,1.1],[...staff,1]);
        for(const s of len>=2.2?[-.5,.5]:[0]){const[cx,cz]=p.at(e,u+s*len*.45,p.m+.5);p.items.push({kind:'office_chair',x:cx,z:cz,w:.6,d:.6,rot:ROT[e],soft:true});}
        if(o.kind==='reception'&&p.w*p.d>=16){const v=OPPOSITE[e],su=p.span(v,1.8,.85,{windows:'under',height:.82});
          if(su!==null){p.put('sofa',v,su,1.8,.85,{h:.82});const[tx,tz]=p.at(v,su,p.m+.85+.45);p.float('coffee',tx,tz,.9,.5,ROT[v],{h:.4});}}
        plant(p,.5);return;
      }
    }
    STAGERS.entrance(p,o);
  },
  // a large lobby: a seating group on a rug in the middle, a console, plants; else an entrance
  lobby(p,o){
    if(p.w*p.d<20||Math.min(p.w,p.d)<3.6)return STAGERS.entrance(p,o);
    for(const e of p.walls(x=>(p.hasDoor(x)?-1:0)+p.len(x)*.2)){const u=p.span(e,1.3,.38,{windows:'avoid'});if(u===null)continue;
      p.put('console',e,u,1.3,.38,{h:.82});p.hang('mirror',e,u,1.5,.75,.95,{round:true});break;}
    // the group's own frame: a along the sofa, c from the sofa's back toward the table
    const seats=(cx,cz,along)=>{
      const at=(a,c)=>along?[cx+a,cz+c]:[cx+c,cz+a],rot=along?0:Math.PI/2,[sx,sz]=at(0,-.85),[rx,rz]=at(0,-.1),[tx,tz]=at(0,.3);
      if(!p.free(along?[sx-1.2,sz-.5,sx+1.2,sz+.5]:[sx-.5,sz-1.2,sx+.5,sz+1.2]))return;
      p.rug(rx,rz,along?4:3,along?3:4,0,{tone:'main'});
      p.float('sofa',sx,sz,2.3,.92,rot,{h:.82});
      p.float('coffee',tx,tz,1.1,.6,rot,{h:.4});
      for(const s of[-1,1]){const[ax,az]=at(s*1.55,.45);p.float('armchair',ax,az,.84,.84,face(ax,az,tx,tz),{h:.8});}
    };
    // In the middle, unless people walk straight through it: then whole, the nearest place beside the way.
    // Wherever it stands, a person still walks from every door to every other (29 Dec 2026: beside the
    // way, a group left 11 cm on one side and 50 on the other, and shut the street door off from the stair).
    const cx=p.w/2,cz=p.d/2,along=p.w>=p.d,whole=(x,z,a)=>p.free(a?[x-2.01,z-1.35,x+2.01,z+.91]:[x-1.35,z-2.01,x+.91,z+2.01]);
    let shut=false;
    const was=p.through(),tried=lay=>{const n=p.items.length,k=p.solid.length;lay();if(was&&!p.through()){shut=true;p.items.length=n;p.solid.length=k;}return p.items.length>n;};
    let laid=(!p.straight.length||whole(cx,cz,along))&&tried(()=>seats(cx,cz,along));
    if(!laid&&(p.straight.length||shut)){
      const spots=[];
      for(const a of[along,!along])for(let x=p.m+1;x<p.w-p.m-1;x+=.25)for(let z=p.m+1;z<p.d-p.m-1;z+=.25)if(whole(x,z,a))spots.push([Math.hypot(x-cx,z-cz)+(a===along?0:.5),x,z,a]);
      laid=spots.sort((a,b)=>a[0]-b[0]).some(([,...spot])=>tried(()=>seats(...spot)));
    }
    if(!laid&&(p.straight.length||shut)){
      // no room for all of it beside the way: a sofa and its table with their back to a wall
      for(const e of p.walls(x=>p.len(x)-(p.hasDoor(x)?1:0))){
        const u=p.span(e,1.8,.85,{windows:'under',height:.82,front:.9});if(u===null)continue;
        if(tried(()=>{p.put('sofa',e,u,1.8,.85,{h:.82});const[x,z]=p.at(e,u,p.m+.85+.45);p.float('coffee',x,z,.9,.5,ROT[e],{h:.4});}))break;}
    }
    for(let i=0;i<2;i++)plant(p,.6);
  },
  waiting(p){
    let n=0;
    for(const e of p.walls(x=>p.len(x)-(p.hasDoor(x)?2:0)-(p.windows(x).length?.5:0))){
      for(const[a,b]of p.intervals(e,.62,{windows:'under',height:.85,front:.8})){
        const seats=Math.min(5,Math.floor((b-a)/.58));if(seats<2||n>=3)continue;
        p.put('seat_row',e,a+seats*.58/2+.02,seats*.58,.62,{h:.85,seats});n++;
      }
      if(n>=3)break;
    }
    plant(p,.5);
  },
  // the pupils' desks in rows facing the board, the teacher's desk before it
  classroom(p){
    const front=p.walls(e=>(p.hasDoor(e)?-3:0)+(p.windows(e).length?-1.5:0)+Math.min(p.len(e),9)*.2)[0];
    const L=p.len(front),D=p.depth(front),toBoard=ROT[OPPOSITE[front]];
    p.hang('whiteboard',front,L/2,1.45,Math.min(3.6,L-1.4),1.15);
    {const u=L/2>2.8?L*.28:L/2,[x,z]=p.at(front,u,1.55);if(p.float('desk',x,z,1.3,.65,toBoard,{h:.76})){const[cx,cz]=p.at(front,u,.85);p.items.push({kind:'office_chair',x:cx,z:cz,w:.6,d:.6,rot:ROT[front],soft:true});}}
    const q0=2.75,q1=D-p.m-.75,cols=Math.max(0,Math.floor((L-2*p.m-1.1+.5)/1.2)),rows=Math.max(0,Math.floor((q1-q0-.95)/1.25)+1);
    let n=0;
    for(let r=0;r<rows;r++)for(let c=0;c<cols&&n<36;c++){
      const u=L/2+(c-(cols-1)/2)*1.2,q=q0+.475+r*1.25,b=p.box(front,u,q,.7,.95);if(!p.free(b))continue;
      const[x,z]=p.at(front,u,q);p.items.push({kind:'school_desk',x,z,w:.7,d:.95,h:.76,rot:toBoard});p.solid.push([...b,.76]);n++;
    }
    const back=OPPOSITE[front],u=p.span(back,1.8,.45,{windows:'under',height:.9});if(u!==null)p.put('cabinet',back,u,1.8,.45,{h:.9});
  },
  library(p){
    along(p,p.walls(x=>-(p.windows(x).length?2:0)-(p.hasDoor(x)?1:0)+p.len(x)*.1),'bookshelf',.96,.36,{max:18,opt:{windows:'avoid',front:.7},extra:{h:2}});
    grid(p,'table_set',[1.6,.9],{foot:[1.6,1.9],px:3.2,pz:3,inset:.7,max:6,extra:{h:.76,seats:4}});
    plant(p,.55);
  },
  lab(p){
    const front=p.walls(e=>(p.hasDoor(e)?-3:0)+(p.windows(e).length?-1:0)+p.len(e)*.1)[0];
    p.hang('whiteboard',front,p.len(front)/2,1.45,Math.min(3,p.len(front)-1.4),1.1);
    let runs=0;
    for(const e of p.walls(x=>(x===front?-9:0)+(p.hasDoor(x)?-2:0)+p.len(x)*.1)){
      const iv=p.intervals(e,.7,{windows:'under',height:.92,front:.9}).sort((a,b)=>(b[1]-b[0])-(a[1]-a[0]))[0];
      if(!iv||iv[1]-iv[0]<1.5||runs>=2)continue;const len=Math.min(iv[1]-iv[0],5.4);p.put('lab_bench',e,iv[0]+len/2,len,.7,{h:.92,sink:runs===0});runs++;
    }
    const along=p.len(front)>=3.8&&(front==='N'||front==='S')?0:Math.PI/2;
    grid(p,'lab_island',[2.4,1.2],{foot:along?[2.4,2.6]:[2.6,2.4],px:along?3.4:3.5,pz:along?3.5:3.4,inset:1,max:6,rot:along,extra:{h:.92}});
  },
  computer_lab(p){
    const front=p.walls(e=>(p.hasDoor(e)?-3:0)+(p.windows(e).length?-1:0)+p.len(e)*.1)[0];
    p.hang('whiteboard',front,p.len(front)/2,1.45,Math.min(3,p.len(front)-1.4),1.1);
    along(p,p.walls(x=>(x===front?-9:0)+(p.hasDoor(x)?-2:0)+p.len(x)*.1).slice(0,3),'desk',1.2,.7,{max:14,gap:.05,opt:{windows:'under',height:.76,front:.9},extra:{h:.76,monitor:true,chair:true}});
    grid(p,'desk_island',[3.2,1.5],{foot:[3.2,2.8],px:4.4,pz:4,inset:1.3,max:4,extra:{h:1.1}});
  },
  restaurant(p,o){
    for(const e of p.walls(x=>(p.hasDoor(x)?-3:0)+(p.windows(x).length?-1:0)+p.len(x)*.1)){
      const len=clamp(p.len(e)*.45,1.6,4.2),u=p.span(e,len,.7,{windows:'under',height:1,front:1.2});
      if(u!==null){p.put('counter',e,u,len,.7,{h:1});break;}
    }
    grid(p,'table_set',[.8,.8],{foot:[1.75,1.75],px:2.3,pz:2.3,inset:.4,max:24,extra:{h:.75,seats:4,square:true}});
    for(let i=0;i<2;i++)plant(p,.55);
  },
  wudu(p){
    let rows=0;
    for(const e of p.walls(x=>p.len(x)-(p.hasDoor(x)?3:0)-(p.windows(x).length?1:0))){
      const iv=p.intervals(e,.8,{windows:'under',height:.9}).sort((a,b)=>(b[1]-b[0])-(a[1]-a[0]))[0];
      if(!iv||iv[1]-iv[0]<1.6)continue;const len=Math.min(iv[1]-iv[0],8);
      p.put('wudu_row',e,iv[0]+len/2,len,.8,{h:.9,taps:Math.max(2,Math.floor(len/.8))});if(++rows>=2)break;
    }
  },
  shoes(p){
    along(p,p.walls(x=>p.len(x)-(p.hasDoor(x)?1:0)),'shoe_rack',.9,.35,{max:10,opt:{windows:'avoid',front:.5},extra:{h:1.2}});
    if(p.w*p.d>=10&&Math.min(p.w,p.d)>=2.4)p.float('bench',p.w/2,p.d/2,1.4,.45,p.w>=p.d?0:Math.PI/2,{h:.45});
  },
  // one or two cars, never a count of bays
  parking(p,o){
    const garage=!o.room?.open,max=garage?2:3,R=seeded(seedOf(o.room?.id||`${p.w}x${p.d}`));let n=0;
    for(const e of p.walls(x=>p.len(x)-(p.hasDoor(x)?3:0))){
      if(p.depth(e)<5.4)continue;
      for(const[a,b]of p.intervals(e,4.8,{windows:'under',height:1.5}))
        for(let u=a+1.2;u+1.2<=b+EPS&&n<max;u+=garage?2.9:5.6){p.put('car',e,u,2,4.8,{h:1.5,gap:.3,tone:Math.floor(R()*5)});n++;}
      if(n)break;
    }
  },
  gym(p){
    let n=0;
    for(const e of p.walls(x=>(p.windows(x).length?3:0)-(p.hasDoor(x)?3:0)+p.len(x)*.1)){
      for(const[a,b]of p.intervals(e,2,{windows:'under',height:1.5}))for(let u=a+.5;u+.5<=b+EPS&&n<4;u+=1.1){p.put('treadmill',e,u,.85,2,{h:1.4});n++;}
      if(n)break;
    }
    for(const e of p.walls(x=>p.len(x)-(p.hasDoor(x)?2:0))){const u=p.span(e,1.4,.5,{windows:'under',height:.8,front:.8});if(u!==null){p.put('dumbbell_rack',e,u,1.4,.5,{h:.8});break;}}
    const c=p.corner(1.6);if(c)p.rug(c[0],c[1],2,1.6,0,{tone:'mat'});
  },
  play(p){
    p.rug(p.w/2,p.d/2,p.w-1.2,p.d-1.2,0,{tone:'play'});
    if(Math.min(p.w,p.d)>=3.4)p.float('play_set',p.w/2,p.d/2,1.6,1.6,0,{h:1.3});
    for(const e of p.walls(x=>p.len(x)-(p.hasDoor(x)?2:0))){const u=p.span(e,1.6,.4,{windows:'under',height:.9});if(u!==null){p.put('cabinet',e,u,1.6,.4,{h:.9});break;}}
  },
  // a run of racks along one wall with a metre to work in front of them
  server(p){
    const walls=p.walls(x=>p.len(x)-(p.hasDoor(x)?2:0)).filter(x=>p.depth(x)-2*p.m>=1.05+1.1);
    along(p,walls.slice(0,1),'server_rack',.6,1.05,{max:8,gap:0,opt:{windows:'avoid',front:1.1},extra:{h:2.1}});
  },
  staff(p){
    along(p,p.walls(x=>p.len(x)-(p.hasDoor(x)?2:0)-(p.windows(x).length?1:0)).slice(0,1),'locker',.9,.5,{max:8,gap:0,opt:{windows:'avoid',front:.9},extra:{h:1.9}});
    grid(p,'table_set',[1.6,.9],{foot:[1.6,1.9],px:3,pz:3,inset:.6,max:2,extra:{h:.76,seats:4}});
  },
};
STAGERS.master=STAGERS.bedroom;STAGERS.single_bedroom=STAGERS.bedroom;

// Pieces of one kind side by side along walls, in the walls' order, as many as fit.
function along(p,walls,kind,len,dep,{max=8,gap=.04,opt={windows:'avoid'},extra={}}={}){
  let n=0;
  for(const e of walls){for(const[a,b]of p.intervals(e,dep,opt))for(let u=a+len/2;u+len/2<=b+EPS&&n<max;u+=len+gap){p.put(kind,e,u,len,dep,extra);n++;}if(n>=max)break;}
  return n;
}
// Pieces of one kind on a grid centred in the room, each where its footprint (with its chairs) is free.
function grid(p,kind,[w,d],{foot=[w,d],px,pz,inset=.8,max=12,rot=0,extra={}}){
  const W=p.w-2*(p.m+inset),D=p.d-2*(p.m+inset),nx=Math.max(0,Math.floor((W-foot[0])/px)+1),nz=Math.max(0,Math.floor((D-foot[1])/pz)+1);let n=0;
  for(let i=0;i<nx;i++)for(let k=0;k<nz;k++){
    if(n>=max)return n;
    const x=p.w/2+(i-(nx-1)/2)*px,z=p.d/2+(k-(nz-1)/2)*pz,b=[x-foot[0]/2,z-foot[1]/2,x+foot[0]/2,z+foot[1]/2];
    if(!p.free(b))continue;
    p.items.push({kind,x,z,w,d,rot,...extra});p.solid.push([...b,extra.h??1]);n++;
  }
  return n;
}

// ------------------------------------------------------------------ halls ----
// A working hall is dressed around what the design holds: its racks, lanes, workstations and
// dock doors are read first (in the room's frame) and nothing is put on them.
const RACK_SIZE={pallet:[1.1,2.7,8,3.4],shelf:[.6,1.2,2.4,1.4],bin:[.45,.9,2.1,1.1],mezz:[1.2,3,5,2.5]};   // depth, bay, height, aisle
const STATION_SIZE={pack:[1.8,.9,2.6],inspect:[1.6,.9,2.4],label:[1.2,.8,1.8],qa:[1.4,.9,2.2],sort:[2.2,1,3],void:[1.2,1,2],desk:[1.5,.75,2],
  charger:[.7,.5,1.2],locker:[.9,.5,.95],wrap:[1.6,1.6,3]};   // w, d, pitch
const num=(v,dflt)=>v!==null&&v!==''&&v!==undefined&&Number.isFinite(+v)?+v:dflt;
const pos=(v,dflt)=>num(v,0)>0?+v:dflt;
const list=v=>Array.isArray(v)?v.filter(x=>x&&typeof x==='object'):[];
const edgeOf=e=>{const c=String(e??'N').trim().toUpperCase()[0];return c==='N'||c==='S'||c==='E'||c==='W'?c:'N';};
function hallObstacles(p,room){
  p.racks=[];p.docks=[];p.lanes=[];p.rows=[];p.blocks=[];
  for(const R of list(room.racks).slice(0,200)){
    const K=RACK_SIZE[R.kind]||RACK_SIZE.pallet,depth=pos(R.depth,K[0]),aisle=pos(R.aisle,K[3]),h=pos(R.h,K[2]);
    const ox=clamp(num(R.x,0),0,p.w),oz=clamp(num(R.z,0),0,p.d),bw=Math.min(pos(R.w,p.w-ox),p.w-ox),bd=Math.min(pos(R.d,p.d-oz),p.d-oz);
    if(!(bw>0&&bd>0))continue;
    const dir=R.dir==='z'?'z':'x',across=dir==='x'?bd:bw,pitch=depth+aisle;
    const rows=clamp(num(R.rows,0)>=1?Math.floor(+R.rows):Math.floor((across+aisle)/pitch),1,60),used=Math.min(across,rows*pitch-aisle);
    const b=dir==='x'?[ox,oz,ox+bw,oz+used]:[ox,oz,ox+used,oz+bd];
    p.solid.push([...b,h]);p.racks.push({b,dir,depth,aisle,rows});p.blocks.push(p.solid.at(-1));
    for(let k=0;k<rows;k++){const q=k*pitch,end=Math.min(q+depth,used);if(end>q)p.rows.push(dir==='x'?[b[0],b[1]+q,b[2],b[1]+end]:[b[0]+q,b[1],b[0]+end,b[3]]);}
  }
  for(const L of list(room.lanes).slice(0,60)){
    const x=num(L.x,0),z=num(L.z,0),b=[x,z,x+pos(L.w,2.5),z+pos(L.d,2.5)],kind=String(L.kind||'forklift');
    if(kind==='conveyor')p.solid.push([...b,1.1]);else p.keep.push(b);
    p.lanes.push({kind,b,dir:L.dir==='z'?'z':'x'});
  }
  for(const S of list(room.stations).slice(0,60)){
    const K=STATION_SIZE[S.kind]||STATION_SIZE.pack,w=pos(S.w,K[0]),d=pos(S.d,K[1]),pitch=pos(S.pitch,K[2]),n=clamp(Math.floor(num(S.count,1)),1,60);
    const x0=num(S.x,.6),z0=num(S.z,.6),b=S.dir==='z'?[x0,z0,x0+w,z0+pitch*(n-1)+d]:[x0,z0,x0+pitch*(n-1)+w,z0+d];
    p.solid.push([...b,1]);p.keep.push(S.dir==='z'?[b[2],b[1],b[2]+1,b[3]]:[b[0],b[3],b[2],b[3]+1]);
  }
  for(const D of list(room.docks).slice(0,24)){
    const n=clamp(Math.floor(num(D.count,1)),1,24),wd=pos(D.width,3),pitch=pos(D.pitch,wd+1.8),e=edgeOf(D.edge);
    for(let i=0;i<n;i++){const u=num(D.offset,3)+pitch*i;if(u<wd/2||u>p.len(e)-wd/2)continue;
      p.docks.push({e,u,wd,h:pos(D.height,4)});p.keep.push(p.box(e,u,2.25,wd+.6,4.5));}   // the doors' approach stays clear
  }
  // a hall's doors are reached: a forklift's run in front of a wide door, a walkway at a narrow one
  for(const e of EDGES)for(const{a,b}of p.open[e].filter(o=>o.door)){
    const wd=b-a,wide=wd>=1.8,dep=Math.min(p.depth(e)-2*p.m,wide?6:2.5);
    if(dep>0)p.keep.push(p.box(e,(a+b)/2,p.m+dep/2,wd+(wide?1:.6),dep));
  }
}
// May a truck drawn for show stand here: on no piece of the design or of the show (a rack block is
// its rows, the aisles between them are free), and in no doorway.
function standsFree(p,x,z,rot,w=1.2,d=2.6){
  const b=footprint({x,z,w,d,rot});
  return p.inside(b)&&![...p.rows,...p.solid.filter(s=>!p.blocks.includes(s)),...p.doorways].some(s=>overlaps(b,s));
}
// Rows of racking across a zone, a single row along each side and double rows between,
// aisles between them and a cross aisle at each end. Returns the rows' layout.
function rackRows(p,{depth,double,aisle,bay,h,levels,kind,end=3.5,maxBays=240}){
  const along=p.w>=p.d?'x':'z',e0=along==='x'?'N':'W',L=along==='x'?p.w:p.d,A=along==='x'?p.d:p.w;
  const groups=[];let q=p.m+.25;const limit=A-p.m-.25;
  if(limit-q<depth)return null;
  groups.push([q,depth]);q+=depth+aisle;
  while(q+double+aisle+depth<=limit+EPS){groups.push([q,double]);q+=double+aisle;}
  if(q+depth<=limit+EPS)groups.push([q,depth]);
  const u0=p.m+end,u1=L-p.m-end;if(u1-u0<bay*2)return null;
  let bays=0;const segs=[];
  for(const[gq,dep]of groups){
    let start=null,n=0;const flush=()=>{if(start!==null&&n>=2)segs.push({q:gq,dep,u:start,n});start=null;n=0;};
    for(let u=u0;u+bay<=u1+EPS;u+=bay){
      if(bays>=maxBays){break;}
      if(p.free(p.box(e0,u+bay/2,gq+dep/2,bay,dep))){if(start===null)start=u;n++;bays++;}else flush();
    }
    flush();
  }
  for(const s of segs){
    const len=s.n*bay,uc=s.u+len/2,qc=s.q+s.dep/2,[x,z]=p.at(e0,uc,qc);
    p.items.push({kind,x,z,w:len,d:s.dep,h,rot:along==='x'?0:Math.PI/2,levels,bay,double:s.dep>depth+EPS,illustrative:true});
    p.solid.push([...p.box(e0,uc,qc,len,s.dep),h]);
  }
  return segs.length?{groups,e0,along,u0,u1,aisle}:null;
}
// A forklift parked in an aisle (`q` across the zone from wall e0, `u` along it), facing along it.
function liftAt(p,e0,u,q,{check=true}={}){
  const[x,z]=p.at(e0,u,q),rot=e0==='N'?Math.PI/2:0,ns=e0==='N';
  const b=ns?[x-1.35,z-.65,x+1.35,z+.65]:[x-.65,z-1.35,x+.65,z+1.35];
  if(!p.inside(b)||(check?!p.free(b):!standsFree(p,x,z,rot)))return null;
  const item={kind:'forklift',x,z,w:1.2,d:2.6,h:2.2,rot};p.items.push(item);p.solid.push([...b,2.2]);return item;
}
// Pallets with goods in a block of `nu` along by `nq` deep, from (u,q) on wall e.
function palletBlock(p,e,u,q,nu,nq,R,max){
  let n=0;
  for(let i=0;i<nu;i++)for(let k=0;k<nq&&n<max;k++){
    if(R()<.22)continue;
    const uu=u+(i-(nu-1)/2)*1.12,qq=q+k*1.32,b=p.box(e,uu,qq,1,1.2);if(!p.free(b))continue;
    const[x,z]=p.at(e,uu,qq),h=.9+R()*.7;p.items.push({kind:'pallet_load',x,z,w:1,d:1.2,h,rot:ROT[e],load:Math.floor(R()*4)});p.solid.push([...b,h]);n++;
  }
  return n;
}
function hallLights(p,points,kind){
  const cool=kind==='hall_cold',y=Math.max(2.6,p.h-.55),rod=Math.max(.02,p.h-y-.25),own=[];
  for(const l of points||[]){p.items.push({kind:'highbay',x:l.x,z:l.z,y,rod,ceiling:true,soft:true,given:true,point:l.index,cool});own.push(l);}
  const nx=Math.max(1,Math.round(p.w/8)),nz=Math.max(1,Math.round(p.d/8));let n=0;
  for(let i=0;i<nx;i++)for(let k=0;k<nz&&n<160;k++){
    // where the design hangs its own lamp, none is added: one row of lamps, not two beside each other
    const x=(i+.5)*p.w/nx,z=(k+.5)*p.d/nz;if(own.some(l=>Math.hypot(l.x-x,l.z-z)<6))continue;
    p.items.push({kind:'highbay',x,z,y,rod,ceiling:true,soft:true,cool});n++;
  }
  return own;
}
// PVC strips in the doorways of a cold store.
function stripCurtains(p,room){
  for(const door of room.doors||[]){const e=door.edge;if(!p.open[e])continue;const[x,z]=p.at(e,door.offset,p.m+.06);
    p.items.push({kind:'strip_curtain',x,z,w:door.width||.9,h:door.height||2.1,rot:ROT[e],soft:true,wall:true});}
  for(const dk of p.docks){const[x,z]=p.at(dk.e,dk.u,p.m+.06);p.items.push({kind:'strip_curtain',x,z,w:dk.wd,h:dk.h,rot:ROT[dk.e],soft:true,wall:true});}
}
const HALLS={
  hall_storage(p,o){
    const R=seeded(seedOf(o.room?.id||'hall'));
    if(p.racks.length){
      // the design's racking: a forklift working in an aisle of the first blocks
      for(const r of p.racks.slice(0,3)){
        if(r.rows<2||r.aisle<1.8)continue;
        // part-way down the aisle, working there, not standing at its mouth where a visitor enters
        const L=r.dir==='x'?r.b[2]-r.b[0]:r.b[3]-r.b[1],rot=r.dir==='x'?Math.PI/2:0;
        const spots=Array.from({length:Math.min(r.rows-1,8)},(_,k)=>[.38,.62].map(part=>[Math.max(2.2,L*part),r.depth+r.aisle/2+k*(r.depth+r.aisle)])).flat()
          .map(([along,off])=>r.dir==='x'?[r.b[0]+along,r.b[1]+off]:[r.b[0]+off,r.b[1]+along]);
        const at=spots.find(([x,z])=>standsFree(p,x,z,rot));if(!at)continue;
        p.items.push({kind:'forklift',x:at[0],z:at[1],w:1.2,d:2.6,h:2.2,rot});p.solid.push([...footprint({x:at[0],z:at[1],w:1.2,d:2.6,rot}),2.2]);
      }
    }else{
      const H=clamp(p.h-1.4,3,11),lv=clamp(Math.floor(H/1.75),2,6);
      const r=rackRows(p,{depth:1.1,double:2.4,aisle:3.4,bay:2.7,h:H,levels:lv,kind:'rack_run'});
      if(r){const g=r.groups[0];liftAt(p,r.e0,r.u0+2.4,g[0]+g[1]+r.aisle/2,{check:false});
        if(r.groups.length>2){const g2=r.groups[Math.floor(r.groups.length/2)];liftAt(p,r.e0,r.u1-3,g2[0]+g2[1]+r.aisle/2,{check:false});}}
    }
    if(o.kind==='hall_cold')stripCurtains(p,o.room);
    void R;
  },
  hall_dock(p,o){
    const R=seeded(seedOf(o.room?.id||'dock'));let n=0;
    for(const dk of p.docks.slice(0,16))n+=palletBlock(p,dk.e,dk.u,4.75+.6,2,4,R,Math.max(0,48-n));
    const mid=p.docks[Math.floor(p.docks.length/2)];
    if(mid){
      const[x,z]=p.at(mid.e,mid.u,3.1),rot=ROT[OPPOSITE[mid.e]];
      if(standsFree(p,x,z,rot)){p.items.push({kind:'forklift',x,z,w:1.2,d:2.6,h:2.2,rot});p.solid.push([...footprint({x,z,w:1.2,d:2.6,rot}),2.2]);}
      const first=p.docks[0],ju=first.u+first.wd/2+1.1,jb=p.box(first.e,ju,1.9,.6,1.6);
      if(p.free(jb)){const[jx,jz]=p.at(first.e,ju,1.9);p.items.push({kind:'pallet_jack',x:jx,z:jz,w:.6,d:1.6,h:1.2,rot:ROT[OPPOSITE[first.e]]});p.solid.push([...jb,1.2]);}
    }else{
      // no dock doors in this zone: pallets waiting in blocks across it
      const e=p.w>=p.d?'N':'W',L=p.len(e),D=p.depth(e);
      for(let u=p.m+3;u+2<=L-p.m-1&&n<36;u+=6)for(let q=p.m+2;q+3<=D-p.m-1&&n<36;q+=6.5)n+=palletBlock(p,e,u,q,2,2,R,36-n);
      const[x,z]=[p.w/2,p.d/2];if(p.free([x-1.35,z-1.35,x+1.35,z+1.35]))p.items.push({kind:'forklift',x,z,w:1.2,d:2.6,h:2.2,rot:R()*Math.PI*2}),p.solid.push([x-.8,z-1.4,x+.8,z+1.4,2.2]);
    }
    if(o.kind==='hall_cold')stripCurtains(p,o.room);
  },
  hall_pick(p,o){
    if(p.racks.length)return HALLS.hall_storage(p,o);
    const r=rackRows(p,{depth:.6,double:1.3,aisle:1.6,bay:1.2,h:2.4,levels:5,kind:'shelf_run',end:2.5,maxBays:300});
    if(r){let n=0;for(let gi=0;gi+1<r.groups.length&&n<4;gi+=2){const g=r.groups[gi],[x,z]=p.at(r.e0,r.u0+2+gi*1.7,g[0]+g[1]+r.aisle/2),rot=r.e0==='N'?Math.PI/2:0;
      if(standsFree(p,x,z,rot,.6,1.1)){p.items.push({kind:'pick_cart',x,z,w:.6,d:1.1,h:1.1,rot});n++;}}}
  },
  hall_pack(p,o){
    if(!list(o.room?.stations).length)grid(p,'packing_table',[1.8,.9],{foot:[1.8,2],px:3,pz:3.2,inset:1.4,max:12,extra:{h:.9}});
    palletBlock(p,p.w>=p.d?'S':'E',p.len(p.w>=p.d?'S':'E')/2,p.m+.7,3,1,seeded(seedOf(o.room?.id||'pack')),3);
  },
  hall_sort(p,o){
    if(!list(o.room?.stations).length)grid(p,'sort_table',[2.2,1],{foot:[2.2,2.2],px:3.4,pz:3.4,inset:1.4,max:8,extra:{h:.85}});
    along(p,p.walls(x=>p.len(x)-(p.hasDoor(x)?2:0)).slice(0,1),'roll_cage',.8,.7,{max:5,gap:.2,opt:{windows:'avoid',front:.8},extra:{h:1.7}});
  },
  hall_qc(p,o){
    if(!list(o.room?.stations).length)grid(p,'packing_table',[1.6,.9],{foot:[1.6,2],px:3,pz:3.2,inset:1.4,max:6,extra:{h:.9,inspect:true}});
    along(p,p.walls(x=>p.len(x)-(p.hasDoor(x)?2:0)).slice(0,1),'roll_cage',.8,.7,{max:4,gap:.2,opt:{windows:'avoid',front:.8},extra:{h:1.7}});
  },
  hall_charge(p,o){
    // the design's own painted bays, each with its charge point (the local warehouse's forklift
    // parking, review 06), are its layout: no other charger or forklift is added beside them
    if(list(o.room?.lanes).some(L=>L?.kind==='zone'))return;
    let n=0;
    for(const e of p.walls(x=>p.len(x)-(p.hasDoor(x)?3:0))){
      for(const[a,b]of p.intervals(e,3.1,{windows:'avoid'}))for(let u=a+1;u+1<=b+EPS&&n<4;u+=2.2){
        p.put('charger',e,u,.7,.35,{h:1.2});const[x,z]=p.at(e,u,p.m+.35+.25+1.3);p.items.push({kind:'forklift',x,z,w:1.2,d:2.6,h:2.2,rot:ROT[OPPOSITE[e]]});
        p.solid.push([...p.box(e,u,p.m+.6+1.3,1.3,2.6),2.2]);n++;}
      if(n)break;
    }
  },
  hall_maint(p){
    along(p,p.walls(x=>p.len(x)-(p.hasDoor(x)?2:0)).slice(0,2),'workbench',2,.75,{max:3,gap:.3,opt:{windows:'under',height:.95,front:1},extra:{h:.95}});
    along(p,p.walls(x=>p.len(x)-(p.hasDoor(x)?2:0)).slice(2,3),'cabinet',1,.5,{max:2,opt:{windows:'avoid'},extra:{h:1.9}});
    const c=p.corner(2.8);if(c)liftAt(p,'W',c[1],c[0]);
  },
  hall_production(p,o){
    grid(p,'workbench',[2.4,.9],{foot:[2.4,2.2],px:3.8,pz:3.6,inset:1.5,max:10,extra:{h:.95}});
    palletBlock(p,p.w>=p.d?'S':'E',p.len(p.w>=p.d?'S':'E')/2,p.m+.7,4,1,seeded(seedOf(o.room?.id||'prod')),4);
  },
  hall_open(){},
};
STAGERS.hall_cold=HALLS.hall_storage;for(const k of Object.keys(HALLS))STAGERS[k]??=HALLS[k];

// The model's own furniture objects, drawn by this layer at the model's place and size.
const GIVEN_KIND={sofa:'sofa',armchair:'armchair',bed:'bed',bed_single:'bed',table:'table',dining:'dining_table',desk:'desk',chair:'chair',
  wardrobe:'wardrobe',cabinet:'cabinet',fridge:'fridge',oven:'oven',washer:'washer',sink:'sink_unit',toilet:'wc',bath:'bathtub',counter:'counter',
  tv:'tv_stand',rug:'rug',shelf:'shelving',plant:'plant',planter:'planter'};
// Pieces this layer has a drawing of its own for, which the model draws as a plain one. Drawn here
// only when the design gives all three sizes.
const BOXED_KIND={coffee_table:'coffee',game_table:'table',side_table:'nightstand',bedside:'nightstand',nightstand:'nightstand',sideboard:'sideboard',console:'console',
  washing_machine:'washer',dryer:'washer',refrigerator:'fridge',stove:'oven',cooker:'oven',shower:'shower'};
/* The piece this layer draws for one of the model's own: its word as written, or the furniture the
   plan's own list reads in any other word (core/object-kinds.mjs), at the size the design gives. */
export function givenKind(object){
  const k=String(object?.kind||'').trim().toLowerCase();
  if(+object?.y>.05)return null;   // a piece on a wall or a shelf stays as the model draws it
  if(Object.hasOwn(GIVEN_KIND,k))return k;
  if(![object?.w,object?.d,object?.h].every(v=>+v>0))return null;
  if(Object.hasOwn(BOXED_KIND,k))return k;
  const read=objKind(object);
  return read&&(Object.hasOwn(GIVEN_KIND,read)||Object.hasOwn(BOXED_KIND,read))?read:null;
}
// A shower of the design's own: glass round it in its nearest corner, open on the side with more
// floor before it (the same walls and entry as showerOptions gives the ones placed here).
function showerIn(room,x,z,w,d,rot){
  if(Math.abs(Math.sin(rot))>.7)[w,d]=[d,w];
  const walls=[z<room.d/2?'N':'S',x<room.w/2?'W':'E'];
  return{w,d,h:2,rot:0,walls,entry:walls[room.d-d>room.w-w?0:1]};
}
// The model's own pieces that are drawn here, each once for every copy: its kind, place and size.
// With `others`, those this layer does not draw instead.
function*piecesOf(objects,w0,d0,others=false){
  for(const [at,o] of (objects||[]).entries()){
    const key=givenKind(o);if(!key!==others)continue;
    const def=OBJ_LIB[key||objKind(o)]||OBJ_LIB.box,w=+o.w||def[0],d=+o.d||def[1],h=+o.h||def[2],rot=-(+o.rot||0)*Math.PI/180,count=Math.min(Math.max(1,Math.floor(+o.count||1)),40),pitch=+o.pitch||1.2;
    for(let i=0;i<count;i++)yield{key,o,n:at*1000+i,x:(o.x!=null?+o.x:w0/2)+(o.dir==='z'?0:pitch*i),z:(o.z!=null?+o.z:d0/2)+(o.dir==='z'?pitch*i:0),w,d,h,rot};
  }
}
// The same pieces as the model's own drawing holds them, which they stand in for: the name it gives
// each (core/viewer.js buildObject, acs_compiler.py build_object) and its place in the room.
export function givenNames(level,roomId,objects,w=0,d=0){
  return new Map([...piecesOf(objects,w,d)].map(i=>[`OBJ|F${level}|${roomId||'room'}|${i.o.name||objKind(i.o)||'box'}${i.n}`,footprint(i)]));
}
function given(p,room){
  let n=0;
  for(const {key,x,z,w,d,h,rot} of piecesOf(room.objects,room.w,room.d)){
    if(![x,z,w,d,h].every(Number.isFinite))continue;
    // a low table is one before a sofa, a small one stands beside a bed or a seat
    const kind=key==='table'&&h<.7&&Math.max(w,d)<=.65?'nightstand':key==='table'&&h<.56?'coffee':GIVEN_KIND[key]||BOXED_KIND[key];
    p.items.push({kind,x,z,w,d,h,rot,given:true,single:key==='bed_single',soft:key==='rug',...(kind==='shower'?showerIn(room,x,z,w,d,rot):{})});
    if(key!=='rug')p.solid.push([...footprint({x,z,w,d,rot}),h]);n++;
  }
  // what the model draws itself (a machine, a column, a pallet) stands there: nothing goes over it
  for(const {o,x,z,w,d,h,rot} of piecesOf(room.objects,room.w,room.d,true))
    if([x,z,w,d,h].every(Number.isFinite)&&h>.05&&!(+o?.y>.05))p.solid.push([...footprint({x,z,w,d,rot}),h]);
  return n;
}
// Has the design laid the room out? A mat, a rug or a plant alone is no layout, but for the rows of
// a prayer room.
const LAID=(p,kind)=>p.items.some(i=>i.given&&(kind==='prayer'||!['rug','plant','planter'].includes(i.kind)));
const states=(room,kinds,words)=>(room.objects||[]).some(o=>kinds.includes(objKind(o))||words.test([o?.kind,o?.name].filter(v=>typeof v==='string').join(' ')));

/* What a stated piece needs to be used, where the design states nothing of the sort: the chairs of
   its table or its desk, the screen of a meeting, the board of a class, the basin and the shower
   beside its WC, the shelves of a store or a shop that states one. The design's own pieces stay as
   they are; what is added is for show, as in a room it says nothing about, and it stands clear of
   the doors and of every piece. */
const SEATED=new Set(['living','majlis','dining','kitchen','office','open_office','meeting','classroom','library','computer_lab','restaurant','reception','lobby','staff','guest_room','bedroom','master','single_bedroom']);
const EDGE_TO=(dx,dz)=>Math.abs(dx)>Math.abs(dz)?dx>0?'E':'W':dz>0?'S':'N';
function attend(p,room,kind){
  const own=kinds=>p.items.filter(i=>i.given&&kinds.includes(i.kind));
  if((kind==='bathroom'||kind==='wc_room')&&own(['wc']).length&&!states(room,['sink'],/basin|vanity/i))bathroomSet(p,kind==='bathroom');
  if((kind==='storage'||kind==='retail')&&own(['shelving','cabinet','wardrobe']).length<2&&own(Object.values(GIVEN_KIND)).length<4)STAGERS[kind](p,{});
  if(!SEATED.has(kind)||states(room,['chair'],/stool|seat|bench|مقعد|مقاعد|كرسي|كراسي/i))return;
  const at=(t,u,v)=>[t.x+u*Math.cos(t.rot)+v*Math.sin(t.rot),t.z-u*Math.sin(t.rot)+v*Math.cos(t.rot)];
  const sat=[],sets=new Map();
  // a table before a sofa has its seat
  const served=t=>t.kind==='table'&&own(['sofa','armchair']).some(s=>{const n=nearestOf(t,s),m=nearestOf(s,n);return Math.hypot(n.x-m.x,n.z-m.z)<1;});
  for(const t of own(['table','dining_table','desk']))if(quarterOf(t.rot)&&t.h>=.6&&t.h<=(t.kind==='desk'?1.2:.85)&&Math.min(t.w,t.d)>=.4&&Math.max(t.w,t.d)>=.7&&!served(t)){
    const alike=[t.kind,t.w,t.d,t.rot].join();sets.set(alike,[...sets.get(alike)||[],t]);}
  for(const alike of sets.values()){
    const {w,d,kind:what}=alike[0],across=w>=d,L=Math.max(w,d),D=Math.min(w,d),desk=what==='desk';
    const [seat,sw,sd,out]=desk&&kind!=='classroom'||kind==='meeting'?['office_chair',.62,.62,.33]:['chair',.46,.52,.28];
    // a place at the table: along its long side `u` from the middle, on side `s`; or at an end
    const place=(t,u,s,end)=>{const v=s*((end?L:D)/2+out),[x,z]=(across!==!!end)?at(t,u,v):at(t,v,u);return{x,z,w:sw,d:sd,rot:Math.atan2(t.x-x+(end?0:(across?u*Math.cos(t.rot):u*Math.sin(t.rot))),t.z-z+(end?0:(across?-u*Math.sin(t.rot):u*Math.cos(t.rot))))};};
    const n=desk?L>=1.9?2:1:clamp(Math.floor(L/.65),1,8),row=(t,s)=>Array.from({length:n},(_,k)=>place(t,(k-(n-1)/2)*L/n,s));
    let sides=[1,-1];
    if(desk){   // one side of a desk, the same for all alike: where the chairs fit, then where there is more room
      const room=s=>alike.reduce((sum,t)=>{const c=place(t,0,s);return sum+(p.free(footprint(c))?100:0)+Math.min(...EDGES.map(e=>gapsOf(p,c)[e]));},0);
      sides=[room(1)>=room(-1)?1:-1];
    }
    for(const t of alike)for(const c of[...sides.flatMap(s=>row(t,s)),...(desk||D<.75?[]:[place(t,0,1,true),place(t,0,-1,true)])])
      if(sat.length<80&&p.float(seat,c.x,c.z,c.w,c.d,c.rot,{h:seat==='chair'?.92:1.06}))sat.push({...c,t});
  }
  if(!sat.length)return;
  const {t,rot}=sat[0],bare=(e,u,w)=>!p.solid.some(s=>s[4]>1.1&&overlaps(s,p.box(e,u,p.m+.15,w,.3)));
  if(kind==='meeting'&&!states(room,['tv'],/screen|board|شاش|سبور/i)){
    const [x,z]=at(t,...(t.w>=t.d?[1,0]:[0,1])),e=EDGE_TO(x-t.x,z-t.z);
    for(const wall of[OPPOSITE[e],e]){const u=wall==='N'||wall==='S'?t.x:t.z;if(bare(wall,u,1.4)&&p.hang('tv',wall,u,1.4,1.4,.8))break;}
  }
  if(kind==='classroom'&&!states(room,['tv'],/board|سبور|شاش/i)){
    const e=EDGE_TO(Math.sin(rot),Math.cos(rot)),u=p.len(e)/2,w=Math.min(3.6,p.len(e)-1.4);
    if(w>1&&bare(e,u,w))p.hang('whiteboard',e,u,1.45,w,1.15);
  }
}

// Curtains hang where people sit or sleep; a kitchen, a bathroom or a store keeps a bare window.
const CURTAINED=new Set(['living','majlis','dining','bedroom','master','single_bedroom','office','meeting','patient','exam','guest_room']);
const LIGHT_SPACING={corridor:2.4,dining:2.6,parking:5,prayer:3,restaurant:2.6,classroom:2.4,library:2.6,lab:2.4,computer_lab:2.4};
// ------------------------------------------------------ the design's own pieces ----
// A design gives a piece its place and size and seldom says which way it faces: its cupboards came
// out with their doors to the wall, its chairs with their backs to the table (owner, 2026-12-24).
// Each piece keeps its place and its outline; only its front is turned to where it is used from.
const CASES=new Set(['cabinet','counter','wardrobe','fridge','oven','washer','sink_unit','shelving','tv_stand','sideboard','console','nightstand']);
const quarterOf=rot=>Math.abs(Math.sin(2*rot))<.02;
const bothWays=(i,rot)=>{const q=Math.abs(Math.sin(rot-i.rot))>.5;if(q)[i.w,i.d]=[i.d,i.w];i.rot=rot;};
// How far each side of a piece stands from the wall beyond it.
function gapsOf(p,i){const[a,b,c,d]=footprint(i),f=faceOf(p);return{N:b-f,S:p.d-f-d,W:a-f,E:p.w-f-c};}
const EDGE_OF=rot=>EDGES.find(e=>Math.cos(ROT[e]-rot)>.9);
// A sofa given 0.8 m across and 2.2 m deep seats along its long side, and a single bed given 2 m across
// and 1 m deep lies along it: turned a quarter, its back or its head to the nearer wall that way. They were
// drawn stretched and facing another way, half the sofas of the saved designs (2 Jan 2027).
const alongSide=(i,gap)=>{const back=EDGE_OF(i.rot),[a,b]=back==='N'||back==='S'?['W','E']:['N','S'];bothWays(i,ROT[!gap||gap[a]<=gap[b]?a:b]);};
function settle(p){
  const mine=p.items.filter(i=>i.given&&quarterOf(i.rot||0)),away=(i,to)=>{const dx=to.x-i.x,dz=to.z-i.z,l=Math.hypot(dx,dz)||1;return(dx*Math.sin(i.rot)+dz*Math.cos(i.rot))/l<-.3;};
  for(const i of mine){
    const gap=gapsOf(p,i);
    if(CASES.has(i.kind)){
      // its back to the nearest wall, its doors along its long side, and room before them
      const box=footprint(i),wide={N:box[2]-box[0],W:box[3]-box[1]};wide.S=wide.N;wide.E=wide.W;
      const now=EDGE_OF(i.rot),cost=e=>Math.min(Math.max(gap[e],0),1.5)+(wide[e]<(e==='N'||e==='S'?wide.W:wide.N)*.85?.9:0)+(gap[OPPOSITE[e]]<.45?3:0)-(e===now?.06:0);
      bothWays(i,ROT[EDGES.slice().sort((a,b)=>cost(a)-cost(b))[0]]);
    }else if(i.kind==='wc'){
      // its cistern to the wall it stands against, its length out from it
      const box=footprint(i),out={N:box[3]-box[1],W:box[2]-box[0]};out.S=out.N;out.E=out.W;
      const now=EDGE_OF(i.rot),cost=e=>Math.max(gap[e],0)+(out[e]<(e==='N'||e==='S'?out.W:out.N)*.85?.9:0)-(e===now?.06:0);
      bothWays(i,ROT[EDGES.slice().sort((a,b)=>cost(a)-cost(b))[0]]);
    }else if(i.kind==='bed'){
      // the head to the wall when it is the foot that stands against one
      if(i.w>i.d*1.25)alongSide(i,gap);
      const head=EDGE_OF(i.rot);if(gap[OPPOSITE[head]]<.35&&gap[head]>.8)i.rot=ROT[OPPOSITE[head]];
    }else if(i.kind==='desk'){
      // its panels at its two ends, not before the chair (attend puts that on a long side, alike for a whole row)
      if(i.d>i.w*1.25)alongSide(i);
    }else if(i.kind==='chair'||i.kind==='armchair'||i.kind==='sofa'){
      if(i.kind==='sofa'&&i.d>i.w*1.25)alongSide(i,gap);
      const reach=i.kind==='chair'?1.1:2.4,table=mine.filter(t=>(i.kind==='chair'?/table|desk/:/coffee|_table/).test(t.kind)&&Math.hypot(t.x-i.x,t.z-i.z)<reach+Math.max(t.w,t.d)/2)
        .sort((m,n)=>Math.hypot(m.x-i.x,m.z-i.z)-Math.hypot(n.x-i.x,n.z-i.z))[0],back=EDGE_OF(i.rot);
      if(table?away(i,nearestOf(table,i)):i.kind!=='chair'&&gap[OPPOSITE[back]]<.45&&gap[back]>gap[OPPOSITE[back]]+.5)i.rot=ROT[OPPOSITE[back]];
    }
    const e=EDGE_OF(i.rot);if(gapsOf(p,i)[e]<.4)i.edge=e;   // it stands against this wall
  }
}
// A bathroom's own sink is a washbasin, not a kitchen's; its mirror hangs on the wall behind it, and
// is left out before a window or where no wall is near.
function basinsOf(p){
  for(const i of p.items)if(i.given&&i.kind==='sink_unit'){
    const e=i.edge,u=e==='N'||e==='S'?i.x:i.z;
    Object.assign(i,{kind:'vanity',h:.96,bowls:i.w>=1.5?2:1,towels:i.w>=.8,back:e?Math.max(0,gapsOf(p,i)[e]):0,
      bare:!e||p.windows(e).some(o=>o.b>u-i.w/2&&o.a<u+i.w/2)});
  }
}
// The point of a table a seat looks at: straight across its edge, not its middle.
function nearestOf(t,i){const[a,b,c,d]=footprint(t);return{x:clamp(i.x,a,c),z:clamp(i.z,b,d)};}

/* What a room that holds the design's own pieces still lacks to look lived in: the tables beside
   its bed, a picture, the cupboards above its worktop. The design's pieces stay as they are, and
   nothing is put where a door opens, before a window or on another piece. */
function complete(p,kind){
  const of=k=>p.items.filter(i=>i.given&&i.kind===k),alongOf=i=>i.edge==='N'||i.edge==='S'?i.x:i.z;
  if(kind==='kitchen')worktops(p);
  for(const bed of of('bed')){
    if(!quarterOf(bed.rot))continue;
    const s=Math.sin(bed.rot),c=Math.cos(bed.rot),at=(lx,lz)=>[bed.x+lx*c+lz*s,bed.z-lx*s+lz*c],double=bed.w>=1.35;
    for(const side of[1,-1]){const[x,z]=at(side*(bed.w/2+.3),-bed.d/2+.22),[a,b,q,r]=footprint({x,z,w:.5,d:.42,rot:bed.rot}),m=p.m,shift=(lo,hi,L)=>clamp(Math.max(0,m-lo)-Math.max(0,hi-L+m),-.15,.15);
      p.float('nightstand',x+shift(a,q,p.w),z+shift(b,r,p.d),.5,.42,bed.rot,{h:.5,lamp:true});}
    {const[x,z]=at(0,bed.d*.18);p.rug(x,z,bed.w+1.3,bed.d*.78,bed.rot,{tone:'accent'});}
    if(bed.edge&&!p.windows(bed.edge).length)p.hang('art',bed.edge,alongOf(bed),1.62,double?1.2:.8,.5);
    if(p.w*p.d>=14)for(const e of p.walls(x=>(x===bed.edge?-3:0)+p.len(x)*.1)){const u=p.span(e,1.2,.45,{windows:'under',height:.8,front:.6});if(u!==null){p.put('dresser',e,u,1.2,.45,{h:.8});break;}}
    if(p.w*p.d>=20)readingCorner(p);
  }
  const sofa=of('sofa')[0];
  if(sofa&&(kind==='living'||kind==='majlis')&&quarterOf(sofa.rot)){
    const s=Math.sin(sofa.rot),c=Math.cos(sofa.rot),at=(lx,lz)=>[sofa.x+lx*c+lz*s,sofa.z-lx*s+lz*c];
    if(!p.items.some(i=>i.kind==='coffee')){const[x,z]=at(0,sofa.d/2+.75);p.float('coffee',x,z,Math.min(1.1,sofa.w*.45),.55,sofa.rot,{h:.4});}
    for(const side of[1,-1]){const[x,z]=at(side*(sofa.w/2+.28),-.08);if(p.float('floorlamp',x,z,.36,.36,0,{h:1.6}))break;}
    if(sofa.edge&&!p.windows(sofa.edge).length)p.hang('art',sofa.edge,alongOf(sofa),1.62,Math.min(1.5,sofa.w*.6),.6);
    const over=OPPOSITE[EDGE_OF(sofa.rot)];
    if(kind==='living'&&!of('tv_stand').length)for(const unit of[1.8,1.4]){const u=p.span(over,unit,.42,{windows:'avoid',front:.5,prefer:over==='N'||over==='S'?sofa.x:sofa.z});
      if(u!==null){p.put('tvunit',over,u,unit,.42,{h:.5});p.hang('tv',over,u,1.22,Math.min(1.35,unit*.72),.74);break;}}
  }
  if(kind==='dining'&&of('dining_table').length)for(const e of p.walls(q=>p.len(q)-(p.hasDoor(q)?1:0))){
    const u=p.span(e,1.6,.45,{windows:'under',height:.85,front:.6});if(u===null)continue;
    p.put('sideboard',e,u,1.6,.45,{h:.82});if(!p.windows(e).length)p.hang('art',e,u,1.6,.9,.6);break;
  }
}
// The design's low kitchen pieces standing side by side along a wall are one worktop: the sink given
// with them is set into it, the hob over the oven, it reaches the wall behind, and cupboards hang
// above it where there is no window. A tall piece between them (a fridge) ends the run.
function worktops(p){
  for(const e of EDGES){
    const ns=e==='N'||e==='S',ends=i=>{const b=footprint(i);return ns?[b[0],b[2]]:[b[1],b[3]];};
    const low=p.items.filter(i=>i.given&&i.edge===e&&['cabinet','counter','oven','sink_unit'].includes(i.kind)&&i.d<=.85&&(i.h||.9)<=1.1)
      .map(i=>({i,a:ends(i)[0],b:ends(i)[1]})).sort((m,n)=>m.a-n.a),runs=[];
    for(const o of low){const last=runs.at(-1);if(last&&o.a-last.b<=.3){last.parts.push(o.i);last.b=Math.max(last.b,o.b);}else runs.push({parts:[o.i],a:o.a,b:o.b});}
    for(const{parts,a,b}of runs){
      if(b-a<1.1||!parts.some(i=>i.kind==='cabinet'||i.kind==='counter'))continue;
      const c=(a+b)/2,mid=kind=>{const i=parts.find(i=>i.kind===kind);return i?(ends(i)[0]+ends(i)[1])/2-c:null;};
      const f=faceOf(p),front=Math.max(...parts.map(i=>gapsOf(p,i)[e]+i.d)),upper=[];let s=a;
      // never over a window, a door or something as tall as the cupboards themselves
      const tall=p.solid.filter(o=>o[4]>1.4&&overlaps(o,p.box(e,c,f+.2,b-a,.4))).map(o=>ns?{a:o[0],b:o[2]}:{a:o[1],b:o[3]});
      for(const o of[...p.open[e].map(o=>({a:o.a-.08,b:o.b+.08})),...tall].filter(o=>o.b>a&&o.a<b).sort((m,n)=>m.a-n.a)){if(o.a-s>=.55)upper.push([s-c,o.a-c]);s=Math.max(s,o.b);}
      if(b-s>=.55)upper.push([s-c,b-c]);
      const sink=mid('sink_unit'),spare=!p.items.some(i=>i.given&&i.kind==='oven')&&b-a>=1.9?((sink??1)>0?-1:1)*((b-a)/2-.5):null,hob=mid('oven')??spare;
      const[x,z]=p.at(e,c,f+front/2),run={kind:'kitchen_run',x,z,w:b-a,d:front,h:.92,rot:ROT[e],edge:e,given:true,fridge:null,sink,upper,
        hob:hob!==null&&(sink===null||Math.abs(hob-sink)>=.6)?hob:null};
      p.items=p.items.filter(i=>!parts.includes(i));p.items.push(run);p.solid.push([...footprint(run),run.h]);
    }
  }
}
// The stone behind a worktop: half a metre of it where there is wall, and up to the sill below a window.
function splashes(p){
  for(const run of p.items.filter(i=>i.kind==='kitchen_run'&&i.edge)){
    const c=run.edge==='N'||run.edge==='S'?run.x:run.z,lo=c-run.w/2,hi=c+run.w/2;let s=lo;run.splash=[];
    for(const w of p.windows(run.edge).filter(w=>w.b+.07>lo&&w.a-.07<hi).sort((m,n)=>m.a-n.a)){
      const a=Math.max(lo,w.a-.07),b=Math.min(hi,w.b+.07);if(a-s>.05)run.splash.push([s-c,a-c,.5]);
      const h=Math.min(.5,w.sill-.92-.07);if(h>.03)run.splash.push([a-c,b-c,h]);s=Math.max(s,b);
    }
    if(hi-s>.05)run.splash.push([s-c,hi-c,.5]);
  }
}

// Where people pass through, nothing put there for show shuts one door off from another: the piece that
// does is left out, the last one first.
function unblock(p){
  const shown=()=>p.items.filter(i=>!i.given&&!i.soft&&!i.wall&&!i.ceiling&&i.w&&i.d).reverse();
  while(!p.through()){
    const all=p.items,pieces=shown();if(!pieces.length)return;
    const one=pieces.find(i=>{p.items=all.filter(x=>x!==i);const free=p.through();p.items=all;return free;})||pieces[0];
    p.items=all.filter(x=>x!==one);
  }
}

// The staging of one room: `{kind, items}`; items in the room's own frame.
// room: {id,name,role,w,d,h,doors,windows,objects,inset,open,racks,lanes,docks,stations}
export function stageRoom(room,{buildingType='',lightsOnly=false,singles=null}={}){
  let kind=spaceKind(room,buildingType);
  // a zone of a hall too small to work in is a store room, or stays as drawn
  if(kind?.startsWith('hall_')&&room.w*room.d<40)kind=kind==='hall_storage'||kind==='hall_cold'?'storage':null;
  // a room that is not a rectangle keeps the model's drawing: its rect is only its bounds
  if(!kind||room.irregular||!(room.w>=1.1&&room.d>=1.1))return{kind:kind||null,items:[]};
  let p=new Plan(room);
  if(KEPT_STRAIGHT.has(kind))p.straight=straightWays(room);
  const hall=kind.startsWith('hall_');
  if(hall)hallObstacles(p,room);
  const had=given(p,room),laid=LAID(p,kind);if(had&&!hall)settle(p);
  if(had&&['bathroom','wc_room','washroom'].includes(kind))basinsOf(p);
  const o={kind,room,singles,type:buildingType,homelike:isHomelike(buildingType)};
  let mode;
  if(had&&lightsOnly){
    // the model's own pieces stand as drawn; nothing is added to them
  }else if(had&&hall){
    // a hall holding the design's own pieces: they are its layout, nothing is added
  }else if(laid){
    // the model's layout stands, with what its pieces need; a rug under a seating group, if there is none
    attend(p,room,kind);
    const seat=p.items.find(i=>i.kind==='sofa'),table=p.items.find(i=>i.kind==='coffee'||i.kind==='dining_table');
    if(!p.items.some(i=>i.kind==='rug')&&(seat||table)){const a=table||seat;p.rug(seat&&table?(seat.x+table.x)/2:a.x,seat&&table?(seat.z+table.z)/2:a.z,Math.max(a.w,seat?.w||0)+1.1,2.2,a.rot,{tone:'main'});}
    if(kind==='dining'&&table)p.items.push({kind:'pendant',x:table.x,z:table.z,y:p.h,w:Math.min(1.2,table.w*.55),rot:table.rot,ceiling:true,soft:true});
    if(o.homelike)complete(p,kind);
    if(p.w*p.d>=10&&kind!=='prayer')plant(p);   // a prayer hall holds its rows alone, laid by the design or for show
  }else if(!lightsOnly&&!room.furnished&&!(kind==='bedroom'&&room.objects?.length)){
    const passed=KEPT_STRAIGHT.has(kind)&&p.through();
    mode=STAGERS[kind]?.(p,o);
    if(p.items.some(i=>i.given&&i.kind==='rug'))p.items=p.items.filter(i=>i.given||i.kind!=='rug');
    const aisles=o.homelike&&THROUGH_ROOMS.has(kind)?throughAisles(p):[];
    if(aisles.length)({p,mode}=restage(room,kind,o,p,aisles));
    if(passed)unblock(p);
  }
  // a hall is lit from its roof and has no ceiling of its own; open-air spaces have no
  // ceiling to light and no windows to curtain
  let own=[];
  if(hall)own=hallLights(p,room.lightPoints,kind);
  else if(mode!=='none'){if(kind==='kitchen')splashes(p);finishes(p,kind,isIndustrial(buildingType));centrepiece(p,kind,o);own=ownLights(p,room.lightPoints);lights(p,LIGHT_SPACING[kind]||2,own);if(CURTAINED.has(kind))curtains(p);fitout(p,room,kind,{...o,had});}
  const shortfall=singles&&!lightsOnly&&!had&&p.items.filter(i=>i.kind==='bed'&&i.single).length<singles;
  return{kind,items:p.items,given:had,...(shortfall?{bedShortfall:true}:{}),...(own.length?{lights:own.map(l=>({index:l.index,type:l.type}))}:{})};
}

// ------------------------------------------------------------------- site ----
// Outdoor dressing from the site's features: loungers on a deck beside a pool, a seating
// group on a free deck. Items are in SITE coordinates (x east, z south, y from the ground).
export function stageSite(features=[]){
  const items=[],drawnAs=kind=>features.filter(f=>rectOf(f?.rect)&&siteFeatureKind(f)===kind),pools=drawnAs('pool'),decks=drawnAs('deck');
  const used=new Set();
  // a raised deck (its own height, as a design gives one) carries its pieces on its top
  const deckTop=deck=>Number.isFinite(deck?.h)&&deck.h>.06&&deck.h<=1.2?{y:deck.h}:{};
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
      // a deck laid all round the pool (a pool in a court): its widest margin takes the loungers,
      // end on to the water where the margin is deep enough, else along the edge
      const around=x<=px&&z<=pz&&x+w>=px+pw&&z+d>=pz+pd;
      if(!sides.length&&around){
        const m=[{room:pz-z,a:px,b:px+pw,edge:pz,sign:-1,axis:'x',rot:0},{room:z+d-pz-pd,a:px,b:px+pw,edge:pz+pd,sign:1,axis:'x',rot:Math.PI},
          {room:px-x,a:pz,b:pz+pd,edge:px,sign:-1,axis:'z',rot:Math.PI/2},{room:x+w-px-pw,a:pz,b:pz+pd,edge:px+pw,sign:1,axis:'z',rot:-Math.PI/2}]
          .filter(m=>m.room>=1&&m.b-m.a>=2.3).sort((p,q)=>q.room-p.room)[0];
        if(m)sides.push(m.room>=2.3?{...m,line:m.edge+m.sign*1.25}:{...m,line:m.edge+m.sign*m.room/2,rot:m.rot+Math.PI/2,edgeRot:m.rot,along:true});
      }
      if(!sides.length)continue;
      const s=sides.sort((m,n)=>(n.b-n.a)-(m.b-m.a))[0],y=deckTop(deck),n=s.along?Math.min(3,Math.floor((s.b-s.a)/2.3)):Math.min(4,Math.floor((s.b-s.a)/1.5));used.add(deck);
      for(let i=0;i<n;i++){const u=s.a+(s.b-s.a)*(i+.5)/n;items.push({kind:'lounger',x:s.axis==='x'?u:s.line,z:s.axis==='x'?s.line:u,w:.7,d:1.95,h:.4,rot:s.rot,...y});
        if(!s.along&&i%2===0&&i+1<n){const v=s.a+(s.b-s.a)*(i+1)/n;items.push({kind:'umbrella',x:s.axis==='x'?v:s.line,z:s.axis==='x'?s.line:v,w:2.2,d:2.2,h:2.4,rot:0,...y});}}
      const r=s.edgeRot??s.rot;
      ladder=s.axis==='x'?[s.a+.6,r===0?pz+.02:pz+pd-.02,r]:[r>0?px+.02:px+pw-.02,s.a+.6,r];
      break;
    }
    items.push({kind:'pool_ladder',x:ladder[0],z:ladder[1],w:.55,d:.5,h:.9,rot:ladder[2]});
  }
  for(const deck of decks){
    if(used.has(deck))continue;const[x,z,w,d]=deck.rect;if(Math.min(w,d)<3)continue;
    const cx=x+w/2,cz=z+d/2,y=deckTop(deck);
    // never on the water: a deck a pool stands on is dressed by the pool above, or not at all
    if(pools.some(p=>cx>p.rect[0]-1.8&&cx<p.rect[0]+p.rect[2]+1.8&&cz>p.rect[1]-1.8&&cz<p.rect[1]+p.rect[3]+1.8))continue;
    items.push({kind:'outdoor_sofa',x:cx,z:cz-.8,w:2.1,d:.9,h:.75,rot:0,...y},{kind:'outdoor_table',x:cx,z:cz+.35,w:.9,d:.9,h:.4,rot:0,...y},
      {kind:'outdoor_chair',x:cx-1.6,z:cz+.3,w:.75,d:.75,h:.75,rot:Math.PI/2,...y},{kind:'outdoor_chair',x:cx+1.6,z:cz+.3,w:.75,d:.75,h:.75,rot:-Math.PI/2,...y});
    if(Math.min(w,d)>=4.2)items.push({kind:'umbrella',x:cx,z:cz+.35,w:2.6,d:2.6,h:2.5,rot:0,...y});
  }
  return items;
}

// ------------------------------------------------------------------ model ----
// The rooms of a building model in the staging's room form, storey by storey.
// World frame: the model's own (x east, z south), y = the storey's floor.
export function roomsOfModel(building){
  const out=[],fh=+building?.floor_height||3.2,wallH=+building?.wall_h||3,t=+building?.wall_t||.2;
  const industrial=isIndustrial(building?.meta?.type||building?.meta?.building_type);
  // rooms whose own pieces an edit took away (the server's draft_model): none is put back for show
  const emptied=new Set(building?.meta?.acs_emptied_rooms);
  (building?.levels||[]).forEach((level,li)=>{
    if(level?.kind==='roof')return;
    // the viewer's own storey number: the level's index where it has one, else its place
    if(Number.isInteger(level?.index))li=level.index;
    const floor=(building.floors||{})[level.template]||{},y=Number.isFinite(level.elevation)?level.elevation:li*fh;
    for(const room of floor.rooms||[]){
      const r=room?.rect;if(!Array.isArray(r)||r.length!==4||!r.every(Number.isFinite)||r[2]<=0||r[3]<=0)continue;
      // walls as a list of sides are walls; a zone marked on the floor ('none', 'line', a low
      // or half wall) is a room only in a working hall, under a building as its car park, or
      // as an open-air space
      const open=typeof room.walls==='string'&&room.walls!=='full'&&room.walls!=='glass';
      if(open&&!industrial&&!/balcony|terrace|porch|parking|garage|car_park/.test(String(room.role||'')))continue;
      // a room drawn as a polygon keeps the model's drawing. (`points` is the room's list of
      // point elements, sockets and lights: it says nothing about the outline.)
      const irregular=!!(room.polygon||room.shape||room.vertices);
      // the design's own light points, by their place in that list (the viewer names them so)
      const lightPoints=(Array.isArray(room.points)?room.points:[]).map((pt,index)=>({pt,index}))
        .filter(({pt})=>pt&&typeof pt==='object'&&(pt.type==='light'||pt.type==='spot'))
        .map(({pt,index})=>({index,type:pt.type,x:pt.x==null?r[2]/2:+pt.x,z:pt.z==null?r[3]/2:+pt.z}))
        .filter(l=>l.x>=0&&l.x<=r[2]&&l.z>=0&&l.z<=r[3]);
      // furniture written the older way (`furniture`) is the model's layout too: lights only
      const furnished=Array.isArray(room.furniture)&&room.furniture.length>0||emptied.has(li+'|'+room.id);
      out.push({id:`${li}:${room.id||out.length}`,roomId:room.id||null,name:room.name||'',role:room.role||'',level:li,x:r[0],z:r[1],y,w:r[2],d:r[3],irregular,furnished,open,
        h:+room.wall_h||wallH,inset:t/2+.02,sides:Array.isArray(room.walls)?room.walls.map(edgeOf):null,glazed:room.walls==='glass',shaped:!!(room.bays?.length||room.chamfers?.length),doors:(room.doors||[]).filter(o=>Number.isFinite(o?.offset)),windows:(room.windows||[]).filter(o=>Number.isFinite(o?.offset)),objects:room.objects||[],lightPoints,
        // a working hall's own equipment, read so that nothing is put on it
        racks:room.racks||[],lanes:room.lanes||[],docks:room.docks||[],stations:room.stations||[]});
    }
  });
  return out;
}

// A plural room name identifies a group, never the number of beds. Use
// the confirmed split only where this model uniquely identifies the room.
// A furnished room remains part of the count but keeps its own layout.
function childBedAssignments(rooms,type,hint){
  const result=new Map();
  if(!hint||type&&!DWELLING.test(type)||isIndustrial(type))return result;
  const groups={boys:[],girls:[],children:[]};
  for(const room of rooms){
    if(spaceKind(room,type)!=='bedroom')continue;
    const title=[room.name,room.roomId].join(' ').replace(/[أإآ]/g,'ا').replace(/[ً-ْـ]/g,'');
    if(/حمام|مياه|ممر|ملابس|ضيوف|اجداد|والدين|رئيسي|bath|toilet|corridor|dressing|guest|parent|master/i.test(title))continue;
    const boys=/(?:^|[^a-zء-ي])(?:(?:ال|لل|ل)?(?:ولد(?:ين|ان)?|اولاد|بنين)|boys?|sons?)(?![a-zء-ي])/i.test(title);
    const girls=/(?:^|[^a-zء-ي])(?:(?:ال|لل|ل)?(?:بنت(?:ين|ان)?|بنات)|girls?|daughters?)(?![a-zء-ي])/i.test(title);
    if(boys!==girls)groups[boys?'boys':'girls'].push(room);
    else if(boys||room.role==='kids_bedroom'||/اطفال|ابناء|طفلين|kids?|children/i.test(title))groups.children.push(room);
  }
  const assign=(group,count)=>{
    if(!count||!group.length)return;
    const separate=hint.mode==='separate';
    if(group.length!==(separate?count:1))return;
    for(const r of group){
      if(r.furnished||r.irregular||r.objects?.length||r.racks?.length||r.stations?.length)continue;
      result.set(r,separate?1:count);
    }
  };
  if(hint.mode==='groups'||hint.mode==='separate'){
    assign(groups.boys,hint.boys);
    assign(groups.girls,hint.girls);
    if(hint.mode==='separate'&&!groups.boys.length&&!groups.girls.length)assign(groups.children,hint.boys+hint.girls);
  }else if(hint.mode==='together'){
    const matching=[...groups.children,...(!hint.girls?groups.boys:[]),...(!hint.boys?groups.girls:[])];
    assign(matching,2);
  }
  return result;
}

// A door is written in one of the two rooms it joins. The other is told where it opens, so
// nothing fixed to a wall (a skirting, a panel) is drawn across the way through.
function crossings(rooms){
  const levels=new Map();for(const r of rooms){r.crossed={N:[],S:[],W:[],E:[]};if(!levels.has(r.level))levels.set(r.level,[]);levels.get(r.level).push(r);}
  for(const list of levels.values())for(const from of list)for(const door of from.doors){
    const e=door.edge,half=(door.width||.9)/2;if(!OPPOSITE[e])continue;
    const across=e==='N'||e==='S',line=e==='N'?from.z:e==='S'?from.z+from.d:e==='W'?from.x:from.x+from.w,c=(across?from.x:from.z)+door.offset;
    for(const to of list){
      if(to===from)continue;
      for(const side of across?['N','S']:['W','E']){
        const at=side==='N'?to.z:side==='S'?to.z+to.d:side==='W'?to.x:to.x+to.w,a=across?to.x:to.z,b=a+(across?to.w:to.d);
        if(Math.abs(at-line)<.3&&c+half>a&&c-half<b)to.crossed[side].push([c-half-a,c+half-a]);
      }
    }
  }
}

// The whole plan of a building: per room `{room, kind, items}` plus the site's items.
export function stageBuilding(building,{lightsOnly=false,childBeds=null}={}){
  const buildingType=String(building?.meta?.type||building?.meta?.building_type||'');
  const all=roomsOfModel(building);crossings(all);
  const beds=childBedAssignments(all,buildingType,childBeds);
  const rooms=all.map(room=>({room,...stageRoom(room,{buildingType,lightsOnly,singles:beds.get(room)})})).filter(r=>r.items.length);
  // racking drawn where the design holds none: the page says it is no storage capacity
  const illustrative=rooms.some(r=>r.items.some(i=>i.illustrative));
  return{version:STAGING_PLAN_VERSION,buildingType,rooms,illustrative,site:lightsOnly?[]:stageSite(building?.site?.features||[])};
}

// A pool in some villas is a source space, not a second site feature.
// Match the spelling in acs_plan_drafting. Names often describe the view
// from the lounge, and roof_deck is a storey, not poolside timber.

export const surfaceColours = {pool:'#bfe3ee',deck:'#e3cfae'};

export function roomSurface(room){
  const walls=room?.walls;
  if(!(walls==='none'||Array.isArray(walls)&&!walls.length)||room.bays?.length||room.chamfers?.length)return null;
  const role=String(room.role??'').trim().toLowerCase().replace(/[ -]/g,'_');
  if(role==='pool'||role==='swimming_pool')return 'pool';
  if(role==='deck'||role==='pool_deck')return 'deck';
  return null;
}

export function surfaceOverlap([x,z,w,d],[a,b,u,v]){
  return Math.max(x,a)<Math.min(x+w,a+u)-.0025&&Math.max(z,b)<Math.min(z+d,b+v)-.0025;
}
const measuredSurface=r=>Array.isArray(r)&&r.length===4&&r.every(Number.isFinite)&&r[2]>0&&r[3]>0;
export function openSurfaces(model,{includeCustom=false,siteKind=f=>f.kind||f.role}={}){
  const ground=model?.levels?.find?.(l=>l?.index===0&&l.kind!=='roof');
  const rooms=model?.floors?.[ground?.template]?.rooms;
  if(!ground||!Array.isArray(rooms))return [];
  const items=[];
  for(const r of rooms){
    const kind=roomSurface(r);
    if(!kind||!measuredSurface(r.rect)||r.id==null)continue;
    const custom=Boolean(r.floor_color||r.floor_finish||r.floor_material);
    if(custom&&!includeCustom)continue;
    // The site's own basin or deck already has a finish at this location.
    if(['features','garden'].some(key=>Array.isArray(model.site?.[key])&&model.site[key].some(f=>
      measuredSurface(f?.rect)&&siteKind(f)===kind&&surfaceOverlap(f.rect,r.rect))))continue;
    if(!items.some(other=>other.kind===kind&&surfaceOverlap(other.rect,r.rect)))
      items.push({id:String(r.id),kind,rect:r.rect.slice(),custom});
  }
  return items;
}
