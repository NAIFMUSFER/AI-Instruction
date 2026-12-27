/* ============================================================
   public/app/core/viewer.js
   مُستخرَج من public/index.html بـ tools/frontend_split.js (F-09).
   لا تحرّره يدوياً إن كان مولَّداً — حرّر المولّد وأعِد التوليد.
   ============================================================ */
import { __ACS_SHARED } from '../shared-state.js';
import { __ACS_LATE } from '../late-bindings.js';
import { apartmentDoorPairs } from './apartment-door-pairs.mjs';
import { hasStairForms, liftThing, resolveStairGeometry, stairConnections } from './stairs.mjs';
import * as RoomShape from './room-shape.mjs';
import { openAir, upperWalls, warehouseEnvelope } from './room-dimensions.mjs';
import * as SG from './storey-geometry.mjs';
import { OBJ_AR, OBJ_LIB, PLAN_KINDS, STALL_PAINT } from '../generated/object-library.mjs';
import { objKind, objMaterial, rampClimb, rampTop, stallLines } from './object-kinds.mjs';

import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { VRButton } from 'three/addons/webxr/VRButton.js';
import { ARButton } from 'three/addons/webxr/ARButton.js';
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js';
import { Sky } from 'three/addons/objects/Sky.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

/* ========================= المواد (palette) ========================= */
const MAT = {
  wall:{c:0xd0ccc4,m:0.0,r:0.9}, floor:{c:0x9a9a9e,m:0.0,r:0.85}, ceiling:{c:0xe6e6ea,m:0,r:0.9},
  door:{c:0x734620,m:0.0,r:0.55}, door_glass:{c:0xb4ccd0,m:0,r:0.1,o:0.28},
  window:{c:0xb4ccd0,m:0.0,r:0.08,o:0.24},
  outlet:{c:0xe01a1a,m:0.2,r:0.5}, switch:{c:0x1ab83d,m:0.2,r:0.5}, network:{c:0x1a5af2,m:0.2,r:0.5},
  tv:{c:0x0d0d0f,m:0.3,r:0.35}, usb:{c:0x9a4de6,m:0.2,r:0.5}, ev:{c:0xf2bf1a,m:0.3,r:0.4},
  light:{c:0xffdb59,m:0,r:0.4,e:0.6}, camera:{c:0x080808,m:0.4,r:0.3},
  ac:{c:0x40d2eb,m:0.1,r:0.4}, safety:{c:0xff7300,m:0.1,r:0.5},
  furn:{c:0x8c8072,m:0,r:0.7}, furn_soft:{c:0x5a6b8c,m:0,r:0.85}, counter:{c:0x34383f,m:0.1,r:0.35},
  /* ---- صناعي / لوجستي ---- */
  steel:{c:0x2f6fd0,m:0.55,r:0.42},        // قوائم الرفوف (أزرق صناعي)
  beam:{c:0xf59e0b,m:0.5,r:0.45},          // عوارض الرفوف (برتقالي)
  deck:{c:0x8f9298,m:0.3,r:0.6},           // ألواح الأرفف
  goods:{c:0xb08a52,m:0,r:0.85},           // كراتين/بضاعة
  pallet:{c:0x9c7b4d,m:0,r:0.9},
  belt:{c:0x2a2d33,m:0.2,r:0.55},          // سير ناقل
  frame:{c:0x9aa0a8,m:0.6,r:0.35},         // هياكل معدنية
  guard:{c:0xfacc15,m:0.3,r:0.5},          // حواجز أمان صفراء
  paint_lane:{c:0xf59e0b,m:0,r:0.95},      // دهان ممر رافعات
  paint_ped:{c:0xfacc15,m:0,r:0.95},       // ممر مشاة
  paint_amr:{c:0x8b5cf6,m:0,r:0.95},       // مسار روبوت
  paint_zone:{c:0x2563eb,m:0,r:0.95},      // ترقيم مناطق
  paint_fire:{c:0xef4444,m:0,r:0.95},      // سلامة
  dockdoor:{c:0x51565e,m:0.5,r:0.45},      // باب رصيف منزلق
  bumper:{c:0x1b1d21,m:0.1,r:0.85},
  screen:{c:0x0b3d2e,m:0.2,r:0.3,e:0.25},  // شاشات محطات
  robot:{c:0x111318,m:0.5,r:0.35},
  /* ---- عناصر عامة (بشر · مركبات · نباتات · خرسانة) ---- */
  skin:{c:0xc8a07a,m:0,r:0.75}, leaf:{c:0x3f7d3a,m:0,r:0.85},
  paint_car:{c:0x2f4f7a,m:0.55,r:0.28}, concrete_m:{c:0x9a9a97,m:0,r:0.9},
  fabric:{c:0x3b5b8c,m:0,r:0.85}, neutral:{c:0xa8abad,m:0,r:0.7}, sanitary:{c:0xededeb,m:0,r:0.25}   // a piece of no known kind; glazed ware
};
/* ترميز لوني صناعي حسب وظيفة المنطقة */
const ROLE_COLOR={
  receiving:'#14b8a6', inbound:'#14b8a6', crossdock:'#0ea5e9', qc:'#f97316', inspection:'#f97316',
  storage:'#2563eb', bulk:'#1d4ed8', bin:'#3b82f6', shelf:'#3b82f6',
  picking:'#22c55e', batch:'#22c55e', wave:'#16a34a', zone_pick:'#4ade80',
  packing:'#f59e0b', labeling:'#fbbf24', consolidation:'#eab308',
  sorting:'#a855f7', conveyor:'#7c3aed', robot:'#8b5cf6',
  outbound:'#8b5cf6', shipping:'#8b5cf6', dispatch:'#a78bfa',
  safety:'#ef4444', fire:'#ef4444', office:'#94a3b8', admin:'#94a3b8',
  it:'#64748b', maintenance:'#78716c', staff:'#a8a29e', circulation:'#facc15', aisle:'#facc15',
  /* دورات مياه الموظفين (ZONE_LIB staff_toilets): لون الأماكن الرطبة في المخططات
     (acs_designer_draw FILLS wet)، لا الأزرق الافتراضي. توأمه acs_compiler.ROLE_COLOR. */
  toilets:'#e6f0f5'
};
const POINT_KINDS = {
  outlet:['ELEC','outlet',0.40,[0.09,0.09,0.03]], switch:['ELEC','switch',1.20,[0.09,0.12,0.03]],
  network:['ELEC','network',0.40,[0.08,0.08,0.03]], usb:['ELEC','usb',0.55,[0.06,0.06,0.03]],
  tv:['ELEC','tv',1.40,[0.9,0.55,0.05]], ev:['ELEC','ev',0.90,[0.15,0.25,0.10]],
  light:['LIGHT','light',null,[0.30,0.30,0.06]], spot:['LIGHT','light',null,[0.12,0.12,0.05]],
  camera:['CAMERA','camera',null,[0.12,0.12,0.12]], ac:['HVAC','ac',null,[0.8,0.2,0.2]],
  vent:['HVAC','ac',null,[0.3,0.3,0.06]], smoke:['SAFETY','safety',null,[0.14,0.14,0.05]],
  sprinkler:['SAFETY','safety',null,[0.1,0.1,0.08]], exit:['SAFETY','safety',2.10,[0.30,0.14,0.05]],
  /* ---- معدات صناعية/لوجستية ---- */
  scanner:['ELEC','frame',1.10,[0.14,0.22,0.10]],       // ماسح باركود
  printer:['ELEC','frame',0.95,[0.32,0.20,0.30]],       // طابعة ملصقات
  scale:['ELEC','frame',0.15,[0.60,0.10,0.60]],         // ميزان
  monitor:['ELEC','screen',1.45,[0.55,0.35,0.05]],      // شاشة تحقّق
  ptl:['LIGHT','light',1.35,[0.10,0.06,0.04]],          // pick-to-light
  charger:['ELEC','ev',0.35,[0.50,0.45,0.40]],          // شاحن روبوت
  robot:['FURN','robot',0.15,[0.75,0.28,0.55]],         // AMR
  forklift:['FURN','guard',0.55,[1.15,1.10,2.10]],
  palletjack:['FURN','frame',0.10,[0.60,0.20,1.50]],
  cage:['FURN','frame',0.55,[1.20,1.10,0.85]],          // قفص طرود
  pallet:['FURN','pallet',0.07,[1.20,0.14,1.00]],
  diverter:['FURN','frame',0.95,[0.80,0.20,0.80]],      // محوّل فرز
  chute:['FURN','frame',0.60,[0.70,1.20,0.70]],         // منزلق فرز
  bin:['FURN','goods',0.30,[0.60,0.60,0.80]],           // صندوق رفض/فرز
  extinguisher:['SAFETY','safety',1.00,[0.16,0.50,0.16]],
  hydrant:['SAFETY','safety',0.60,[0.24,0.80,0.24]],
  eyewash:['SAFETY','safety',1.10,[0.30,0.35,0.30]],
  assembly:['SAFETY','safety',0.02,[2.50,0.03,2.50]],   // نقطة تجمّع
  gate:['SAFETY','frame',1.10,[0.15,2.20,1.20]],        // بوابة أمنية
  estop:['SAFETY','safety',1.05,[0.16,0.16,0.08]],
  server:['ELEC','frame',1.00,[0.60,2.00,0.90]],        // رف سيرفرات
  locker:['FURN','frame',0.95,[0.90,1.90,0.50]],
  sign:['SAFETY','paint_zone',2.60,[1.40,0.45,0.06]]    // لوحة تعريف منطقة
};
const LAYER_NAMES={WALL:'جدران',FLOOR:'أرضيات',DOOR:'أبواب',WINDOW:'نوافذ',ELEC:'كهرباء',
  LIGHT:'إنارة',CAMERA:'كاميرات',HVAC:'تكييف',SAFETY:'سلامة',FURN:'أثاث',OBJ:'عناصر ومجسّمات',
  STRUCT:'إنشائي (عرض هندسي — لا تصميم)',
  MEP_ELECTRICAL:'كهرباء (تمثيل — لا تصميم)', MEP_LIGHTING:'إنارة MEP (تمثيل)',
  MEP_ICT:'تيار خفيف/بيانات (تمثيل)', MEP_PLUMBING:'سباكة (تمثيل)',
  MEP_DRAINAGE:'صرف (تمثيل)', MEP_HVAC:'تكييف (تمثيل)',
  MEP_FIRE:'أنظمة حريق — بيانات فقط (لا محرّك سلامة)', MEP_OTHER:'MEP أخرى',
  MEP_RISER:'مناور MEP (تمثيل)',
  FLS_DETECTION:'كشف حريق (بيانات — لا تغطية)', FLS_ALARM:'إنذار (بيانات — لا تصميم)',
  FLS_SUPPRESSION:'إطفاء (بيانات — لا هيدروليك)', FLS_FIRE_WATER:'مياه حريق (بيانات)',
  FLS_EMERGENCY_LIGHTING:'إنارة طوارئ (بيانات — لا لوكس)',
  FLS_SIGNAGE:'لافتات مخارج (بيانات — لا كفاية)',
  FLS_BARRIER:'حواجز حريق (مصرَّحة فقط)', FLS_FIRE_DOOR:'أبواب حريق (مصرَّحة فقط)',
  FLS_ZONE:'مناطق حريق (مصرَّحة فقط)', FLS_OTHER:'حريق/سلامة أخرى'};
const LAYER_ORDER=['WALL','FLOOR','DOOR','WINDOW','ELEC','LIGHT','CAMERA','HVAC','SAFETY','FURN','OBJ','STRUCT',
  'MEP_ELECTRICAL','MEP_LIGHTING','MEP_ICT','MEP_PLUMBING','MEP_DRAINAGE','MEP_HVAC','MEP_FIRE',
  'MEP_RISER','MEP_OTHER',
  'FLS_DETECTION','FLS_ALARM','FLS_SUPPRESSION','FLS_FIRE_WATER','FLS_EMERGENCY_LIGHTING',
  'FLS_SIGNAGE','FLS_BARRIER','FLS_FIRE_DOOR','FLS_ZONE','FLS_OTHER'];
/* ألوان تمييز نوع العنصر فقط — لا لون هنا يعني آمن أو مخالف أو مطابق */
const FLS_LAYER_COLOR={FLS_DETECTION:'#f472b6',FLS_ALARM:'#fb923c',
  FLS_SUPPRESSION:'#60a5fa',FLS_FIRE_WATER:'#0ea5e9',FLS_EMERGENCY_LIGHTING:'#fbbf24',
  FLS_SIGNAGE:'#34d399',FLS_BARRIER:'#c084fc',FLS_FIRE_DOOR:'#a78bfa',
  FLS_ZONE:'#94a3b8',FLS_OTHER:'#9ca3af'};
/* ألوان تمييز التخصّص فقط — لا ترمز إلى سلامة ولا كفاية ولا مطابقة */
const MEP_DISC_COLOR={ELECTRICAL:'#eab308',LIGHTING:'#fde047',ICT:'#38bdf8',
  PLUMBING:'#2563eb',DRAINAGE:'#78716c',HVAC:'#14b8a6',FIRE:'#dc2626',
  OTHER:'#94a3b8',RISER:'#a855f7'};
/* ألوان تمييز نوع العنصر الإنشائي فقط — لا ترمز إلى سلامة ولا حالة ولا مطابقة */
const STRUCT_KIND_COLOR={COLUMN:'#b45309',BEAM:'#0f766e',STRUCTURAL_SLAB:'#475569',
  STRUCTURAL_WALL:'#7c3aed',STRUCTURAL_CORE:'#a16207',FOUNDATION:'#334155'};
/* KI-26/F-46 — أسماء الأدوار: جدولٌ للترتيب العربي فقط، بلا سقف وبلا كذبة.
   ما كان خطأً قبل هذا السطر: الجدول كان
     {F0:'الأرضي',…,F5:'الخامس',F6:'السطح'}
   وفيه عطلان يظهران معاً في أي مبنى أطول من ستّة أدوار:
     · **F6 مُسمّى «السطح» دائماً.** في برج من اثني عشر دوراً كان الدور
       السادس يُعرَض «السطح» بينما فوقه ستّة أدوار — تسميةٌ كاذبة تُبنى
       عليها قرارات المستخدم (يختار «السطح» فيرى دوراً في وسط المبنى).
       المرتفع ليس صفةَ رقمٍ ثابت: «السطح» صفةُ الأعلى فعلاً لا صفةُ الرقم ٦.
     · **ما فوق F6 بلا اسم إطلاقاً.** `FLOOR_NAMES[f]||f` كان يعرض المفتاح
       الخام «F7»، وفي مواضع أخرى يعرض قيمة فارغة.
   الآن: الجدول ترتيبٌ لغويّ محض (لا «سطح» فيه)، و`acsFloorName` وحدها تقرّر
   متى يكون الدور سطحاً — بمعرفة عدد الأدوار الكلّي — ولأي رقم مهما كبر. */
const FLOOR_NAMES={F0:'الأرضي',F1:'الأول',F2:'الثاني',F3:'الثالث',F4:'الرابع',
  F5:'الخامس',F6:'السادس',F7:'السابع',F8:'الثامن',F9:'التاسع',F10:'العاشر'};
/* رقم الدور من مفتاحه: 'F12' → 12، وما ليس بهذا الشكل → null (لا NaN صامتة) */
function acsFloorIndex(fkey){
  const m=/^F(-?\d+)$/.exec(String(fkey==null?'':fkey).trim());
  if(!m) return null;
  const n=Number(m[1]);
  return Number.isSafeInteger(n)?n:null;
}
/* اسم دورٍ حتميّ لأي رقم. `total` عدد الأدوار الكلّي إن عُرِف — وبه وحده
   يصير الأعلى «السطح». بلا `total` لا يُدّعى سطحٌ أبداً: الادّعاء بلا قياس
   هو ما أنتج «F6 = السطح». لا تعيد هذه الدالّة قيمةً فارغة إطلاقاً. */
function acsFloorName(fkey, total){
  const key=String(fkey==null?'':fkey).trim();
  const i=acsFloorIndex(key);
  if(i===null) return key||'—';                 // مفتاح غير قياسي يُعرَض كما هو
  const t=Number(total);
  const known=(isFinite(t)&&t>=1)?Math.floor(t):null;
  if(known!==null&&known>1&&i===known-1) return 'السطح';
  if(i<0) return i===-1?'القبو':'القبو '+Math.abs(i);
  if(i===0) return 'الأرضي';
  return FLOOR_NAMES['F'+i]||('الدور '+i);
}
/* ترتيب طبيعي للأدوار: F0,F1,…,F9,F10,F11 لا F0,F1,F10,F11,F2.
   ما كان خطأً قبله: ‎[...floorsFound].sort()‎ ترتيبٌ معجميّ على نصوص، فيقفز
   F10 قبل F2 في كل مبنى فيه عشرة أدوار فأكثر — وشريط الأدوار يعرض ترتيباً
   لا يطابق المبنى. المفاتيح غير القياسية تبقى (لا تُحذف) وتُوضَع بعد المرقَّمة
   بترتيبها النصّي، فلا يختفي دورٌ من الشريط لأن اسمه لم يعجب المُقارِن. */
function acsFloorOrder(keys){
  const list=Array.from(keys||[]);
  return list.map((k,i)=>({k:k,i:i,n:acsFloorIndex(k)}))
    .sort((a,b)=>{
      if(a.n!==null&&b.n!==null) return (a.n-b.n)||(a.i-b.i);
      if(a.n!==null) return -1;
      if(b.n!==null) return 1;
      const sa=String(a.k), sb=String(b.k);
      return (sa<sb?-1:sa>sb?1:0)||(a.i-b.i);
    })
    .map(e=>e.k);
}

/* ---------- مولّد خامات إجرائية واقعية (بلا إنترنت، بلا حقوق) ---------- */
const texCache={};
function noiseCanvas(size, fn){
  const c=document.createElement('canvas'); c.width=c.height=size;
  const x=c.getContext('2d'); fn(x,size,c); return c;
}
function rnd(seed){let s=seed;return()=>{s=(s*16807)%2147483647;return s/2147483647;};}
function grain(ctx,size,amount,base){
  const img=ctx.getImageData(0,0,size,size), d=img.data, r=rnd(7);
  for(let i=0;i<d.length;i+=4){ const n=(r()-0.5)*amount;
    d[i]=Math.max(0,Math.min(255,d[i]+n)); d[i+1]=Math.max(0,Math.min(255,d[i+1]+n));
    d[i+2]=Math.max(0,Math.min(255,d[i+2]+n)); }
  ctx.putImageData(img,0,0);
}
const TEX_GEN={
  plaster:(x,s)=>{x.fillStyle='#e9e6e0';x.fillRect(0,0,s,s);
    const r=rnd(3); for(let i=0;i<900;i++){x.fillStyle='rgba(0,0,0,'+(r()*0.03)+')';
      x.beginPath();x.arc(r()*s,r()*s,r()*6+1,0,7);x.fill();} grain(x,s,14);},
  concrete:(x,s)=>{x.fillStyle='#b9b7b2';x.fillRect(0,0,s,s);
    const r=rnd(11); for(let i=0;i<400;i++){x.fillStyle='rgba(0,0,0,'+(r()*0.07)+')';
      x.beginPath();x.arc(r()*s,r()*s,r()*22+3,0,7);x.fill();} grain(x,s,22);},
  tile:(x,s)=>{const n=4,t=s/n; x.fillStyle='#d8d5cf';x.fillRect(0,0,s,s);
    const r=rnd(5);
    for(let i=0;i<n;i++)for(let j=0;j<n;j++){
      const g=228+r()*18; x.fillStyle='rgb('+g+','+(g-3)+','+(g-8)+')';
      x.fillRect(i*t+2,j*t+2,t-4,t-4);
      for(let k=0;k<10;k++){x.strokeStyle='rgba(150,145,138,'+(r()*0.10)+')';x.lineWidth=1;
        x.beginPath();x.moveTo(i*t+r()*t,j*t+r()*t);x.lineTo(i*t+r()*t,j*t+r()*t);x.stroke();}}
    x.strokeStyle='#a9a49c'; x.lineWidth=3;
    for(let i=0;i<=n;i++){x.beginPath();x.moveTo(i*t,0);x.lineTo(i*t,s);x.stroke();
      x.beginPath();x.moveTo(0,i*t);x.lineTo(s,i*t);x.stroke();} grain(x,s,8);},
  wood:(x,s)=>{const g=x.createLinearGradient(0,0,0,s);
    g.addColorStop(0,'#7a4a22');g.addColorStop(1,'#5f381a');x.fillStyle=g;x.fillRect(0,0,s,s);
    const r=rnd(13);
    for(let i=0;i<70;i++){x.strokeStyle='rgba(40,22,8,'+(0.05+r()*0.22)+')';x.lineWidth=r()*3+0.6;
      const y=r()*s; x.beginPath(); x.moveTo(0,y);
      for(let px=0;px<=s;px+=16) x.lineTo(px, y+Math.sin(px/48+i)*4+ (r()-0.5)*2);
      x.stroke();} grain(x,s,12);},
  marble:(x,s)=>{x.fillStyle='#efece6';x.fillRect(0,0,s,s); const r=rnd(23);
    for(let i=0;i<26;i++){x.strokeStyle='rgba(120,120,130,'+(0.05+r()*0.16)+')';x.lineWidth=r()*3+0.5;
      let px=r()*s, py=0; x.beginPath(); x.moveTo(px,py);
      while(py<s){px+=(r()-0.5)*36; py+=14; x.lineTo(px,py);} x.stroke();} grain(x,s,7);},
  asphalt:(x,s)=>{x.fillStyle='#3a3a3d';x.fillRect(0,0,s,s); const r=rnd(31);
    for(let i=0;i<2600;i++){const g=30+r()*70; x.fillStyle='rgba('+g+','+g+','+(g+4)+',0.8)';
      x.fillRect(r()*s,r()*s,r()*3+1,r()*3+1);} grain(x,s,16);},
  metal:(x,s)=>{x.fillStyle='#9aa0a8';x.fillRect(0,0,s,s); const r=rnd(41);
    for(let i=0;i<700;i++){x.strokeStyle='rgba(255,255,255,'+(r()*0.08)+')';x.lineWidth=1;
      const y=r()*s; x.beginPath();x.moveTo(0,y);x.lineTo(s,y+(r()-0.5)*3);x.stroke();} grain(x,s,6);},
  fabric:(x,s)=>{x.fillStyle='#5b6a86';x.fillRect(0,0,s,s); const r=rnd(53);
    for(let i=0;i<s;i+=3){x.strokeStyle='rgba(0,0,0,0.06)';x.beginPath();x.moveTo(i,0);x.lineTo(i,s);x.stroke();
      x.strokeStyle='rgba(255,255,255,0.05)';x.beginPath();x.moveTo(0,i);x.lineTo(s,i);x.stroke();}
    grain(x,s,14);},
};
function getTex(kind){
  if(texCache[kind]) return texCache[kind];
  const gen=TEX_GEN[kind]; if(!gen) return null;
  const t=new THREE.CanvasTexture(noiseCanvas(512,gen));
  t.wrapS=t.wrapT=THREE.RepeatWrapping; t.colorSpace=THREE.SRGBColorSpace;
  t.anisotropy=8; (t.userData??={}).acsSurfacePattern=kind; texCache[kind]=t; return t;
}
// خامة + مقياس بالمتر لكل نوع مادة
const TEXMAP={ wall:['plaster',2.2], ceiling:['plaster',2.5], floor:['tile',1.6],
  door:['wood',1.2], counter:['marble',1.4], furn:['wood',1.4], furn_soft:['fabric',1.0],
  ac:['metal',0.8], camera:['metal',0.4], tv:['metal',1.0] };

__ACS_SHARED.USE_TEX=true;
const matCache={};
/* getMat(name, tint) — tint لون سداسي اختياري ('#22c55e') لصبغ الخامة نفسها.
   كل لون يحصل على مادة مستقلة في الذاكرة، فلا يتلوّن باقي المبنى معه. */
function getMat(name, tint){
  tint = normHex(tint);
  const key=name+(__ACS_SHARED.USE_TEX?'#t':'#p')+(tint?('@'+tint):'');
  if(matCache[key]) return matCache[key];
  const d=MAT[name]||{c:0x999999,m:0,r:0.7};
  const p={color:d.c,metalness:d.m||0,roughness:d.r==null?0.7:d.r};
  if(d.o!=null){p.transparent=true;p.opacity=d.o;}
  if(d.e){p.emissive=d.c;p.emissiveIntensity=d.e;}
  const m=new THREE.MeshStandardMaterial(p);
  if(__ACS_SHARED.USE_TEX&&TEXMAP[name]){
    const [kind,scale]=TEXMAP[name];
    const t=getTex(kind);
    if(t){ m.map=t; m.bumpMap=t; m.bumpScale=0.06; m.color.setHex(0xffffff);
      if(name==='wall'||name==='ceiling') m.color.setHex(d.c);   // صبغة خفيفة للجدران
      m.userData.texScale=scale; }
  }
  if(tint){ m.color.set(tint); if(d.e) m.emissive.set(tint); }
  m.userData.matName=name; m.userData.tint=tint||null;
  matCache[key]=m;
  if(m.map) __ACS_SHARED.surfaceMaterial?.(m);
  return m;
}
function normHex(h){
  if(!h) return null;
  h=String(h).trim();
  if(/^[0-9a-fA-F]{6}$/.test(h)) h='#'+h;
  if(/^#[0-9a-fA-F]{3}$/.test(h)) h='#'+h[1]+h[1]+h[2]+h[2]+h[3]+h[3];
  return /^#[0-9a-fA-F]{6}$/.test(h)? h.toLowerCase() : null;
}
/* تحجيم UV حسب أبعاد الصندوق ليظهر مقياس الخامة صحيحاً على كل الأوجه */
function scaleBoxUV(geo,w,h,d,scale){
  const uv=geo.attributes.uv; const S=scale||2;
  const dims=[[d,h],[d,h],[w,d],[w,d],[w,h],[w,h]];   // +X,-X,+Y,-Y,+Z,-Z
  for(let f=0;f<6;f++){ const [su,sv]=dims[f];
    for(let k=0;k<4;k++){ const i=f*4+k;
      uv.setXY(i, uv.getX(i)*(su/S), uv.getY(i)*(sv/S)); } }
  uv.needsUpdate=true;
}

/* ========================= المترجم الهندسي (JS) ========================= */

/* ════════════ KI-26/F-46 · عقد تعقيد المشهد — حدٌّ واحد مُعلَن ══════════════
   ما كان خطأً قبل هذا الكائن: كل حدّ في المترجم كان رقماً مدفوناً في جسم
   دالّة — ‎Math.min(+o.count||1,200)‎ في buildObjects، و‎Math.min(rows,40)‎ في
   buildRacks، و‎Math.min(Math.floor(len/6),20)‎ في buildLanes… ثمانية عشر رقماً
   في تسعة مواضع، لا يعرف أحدها الآخر ولا يقرأها أحد من خارج الدالّة. ثلاث
   نتائج مباشرة:
     · لا سقف كلّي إطلاقاً. حاصل ضرب الحدود المحلّية يبلغ ملايين الشبكات،
       فسطرٌ واحد في النموذج (غرفة برفوفٍ متطرّفة) يجمّد اللسان قبل أن يصل
       أيّ حارس.
     · مواضع بلا حدّ أصلاً — ‎es=Math.max(1,Math.floor(len/12))‎ في السير
       الناقل — فقاعةُ سيرٍ عبر قاعة ٢ كم تولّد ١٦٦ نقطة إيقاف من عنصرٍ واحد،
       وقاعةٌ بعرضٍ غير معقول تولّد آلافاً.
     · ولمّا كان الحدّ مدفوناً، كان القصّ صامتاً: يُبنى أقلّ ممّا طُلب ولا
       يعلم المستخدم ولا طبقةُ الربط.
   الآن: كل حدّ اسمٌ في هذا الكائن الواحد، وكل قصٍّ يُحصى في سجلّ العيوب،
   وفوقها كلّها سقفٌ كلّي واحد ‎max_total_meshes‎ في addBox نفسه.
   القيم ليست مخترعة: كل ما كان مقصوصاً اليوم بقي على قيمته حرفياً حتى لا
   يتغيّر مبنًى واحد قائم، وما لم يكن له حدّ أُعطي حدّاً مشتقّاً من أكبر ما
   يبنيه مولّدا هذا الملفّ فعلاً (١٨٦٦١ شبكة لمستودع ١٢٠٠×٨٠٠ م).
   ═══════════════════════════════════════════════════════════════════════ */
const SCENE_LIMITS=Object.freeze({
  contract:'acs.scene-limits/1.0.0',
  /* السقف الكلّي: ~٨× أكبر مشهد يبنيه مولّد هذا الملفّ. ليس هدف أداء بل
     ضمانة ألّا يُجمَّد اللسان: ما بعده يُمنَع ويُحصى ولا يُرمى استثناء. */
  max_total_meshes:150000,
  max_levels:64,                 // أطول ما يُعقل + هامش (لم يكن له حدّ)
  max_rooms_per_level:400,       // (لم يكن له حدّ) — مولّد المستودع يبلغ ~٣٠
  /* رفوف — الأربعة الأولى كانت مدفونة في buildRacks بهذه القيم نفسها */
  max_racks_per_room:40,         // (لم يكن له حدّ) طول قائمة racks
  max_rack_rows:40,              // كان Math.min(rows,40)
  max_rack_bays:60,              // كان Math.min(Math.floor(runLen/bay),60)
  max_rack_levels:10,            // كان Math.min(+R.levels||K.levels,10)
  max_rack_segments:20,          // كان DQ(8,2,20)
  max_rack_posts:14,             // كان DQ(6,2,14)
  /* ممرّات وسيور */
  max_lanes_per_room:200,        // (لم يكن له حدّ) طول قائمة lanes
  max_lane_arrows:20,            // كان Math.min(Math.floor(len/6),20)
  max_conveyor_parts:24,         // كان Math.min(Math.floor(len/2.5),24) للأرجل
                                 // ولم يكن لنقاط الإيقاف حدّ إطلاقاً
  /* محطات وأرصفة */
  max_stations_per_room:60,      // كان Math.min(+S.count||1,60)
  max_docks_per_room:24,         // كان Math.min(+D.count||1,24)
  /* عناصر عامّة */
  max_objects_per_room:400,      // (لم يكن له حدّ) طول قائمة objects
  max_object_count:200,          // كان Math.min(+o.count||1,200)
  max_object_parts:64,           // درجات السلّم وقوائم الدرابزين (لم يكن لهما حدّ)
  max_points_per_room:2000,      // (لم يكن له حدّ) طول قائمة points
  /* بلاطة الدور ونواها */
  max_cores_per_level:64,        // (لم يكن له حدّ) وكان زمن slabStrips مكعّباً فيه
  /* حدٌّ خلفيّ لشرائح البلاطة: أسوأ حالة نظرية عند max_cores_per_level هي
     ~2V² = ٨٣٢٠ شريحة، فهذا الرقم ضعفها. لا يُتوقّع أن يُفعَّل إطلاقاً؛
     تفعيلُه يعني أن حدّ النوى نفسه اختُرق. */
  max_slab_strips_per_level:16384,
  /* مولّدا النصّ: امتداد الأرض يُقاد بمُدخَل المستخدم بلا سقف علوي، وحلقات
     الغلاف (كاميرات · طفايات) مشتقّة منه قسمةً. ٢ كم أوسع من أي منشأة. */
  max_generator_span_m:2000,
  max_text_repeats:64,           // تكرار مشتقّ من عدد مذكور في نصّ عربي
  max_text_outlets:10            // كان Math.min(nOut,10) مدفوناً في المحلّل
});

/* ── عدّاد تكرار آمن واحد لكل حلقة يقودها النموذج ────────────────────────────
   يستبدل ثمانية عشر تعبير ‎Math.max(1,Math.min(+v||fb,LIM))‎ متفرّقاً. العقد:
     · حقلٌ غائب (undefined/null/'') ليس عيباً — يُعاد البديل بلا حصر.
     · NaN أو ‎-Infinity‎ أو ما دون الواحد: مُدخَل مرفوض، يُعاد البديل ويُحصى
       في rejected_field. (السلوك العدديّ نفسه الذي كان: ‎||fb‎ ثم ‎Math.max(1,…)‎.)
     · ما فوق الحدّ (ويشمل ‎+Infinity‎): يُقصّ إلى الحدّ ويُحصى في
       capped_expansion — أي «بُني أقلّ ممّا طُلب»، وهو ما تقرؤه طبقة الربط.
     · ما بين الواحد والحدّ: يُعاد كما هو (مقطوعَ الكسر) بلا أي عيب — ولهذا
       لا يتحرّك أي مبنى قائم.
   لا ترمي هذه الدالّة أبداً. */
function acsCount(value, fallback, max, label){
  const lim=Math.max(1,Math.floor(isFinite(max)&&max>=1?max:1));
  const fbRaw=Number(fallback);
  const fb=Math.max(1,Math.min(isFinite(fbRaw)&&fbRaw>=1?Math.floor(fbRaw):1,lim));
  if(value===undefined||value===null||value==='') return fb;
  const raw=Number(value);
  if(!(raw===raw)||raw===-Infinity){            // NaN أو سالب لا نهائي
    acsBuildDefect('rejected_field','COUNT_NOT_FINITE',label);
    return fb;
  }
  if(raw>lim){
    acsBuildDefect('capped_expansion','COUNT_ABOVE_LIMIT',label);
    return lim;
  }
  const n=Math.floor(raw);
  if(n<1){
    acsBuildDefect('rejected_field','COUNT_BELOW_ONE',label);
    return fb;
  }
  return n;
}
/* A place the plan states, 0 (at the wall) included; the usual one only where it states none. */
function acsPlace(v,usual){return v===undefined||v===null||v===''||!isFinite(v)?usual:+v;}
/* أخت acsCount لمقادير **مشتقّة من الهندسة** لا مذكورة في النموذج: «كم
   خليجاً يتّسع له طول الصفّ» أو «كم سهماً في ممرٍّ بهذا الطول». الفارق الوحيد
   أن ما دون الواحد هنا ليس عيباً بل واقعٌ هندسي طبيعي (ممرٌّ أقصر من ستّة
   أمتار يستحقّ سهماً واحداً) — وهو ما كان ‎Math.max(1,…)‎ يفعله أصلاً، ولا
   يسقط به محتوى بل يُبنى أكثر لا أقلّ. غير المنتهي وما فوق الحدّ يُحصيان. */
function acsFit(value, max, label){
  const lim=Math.max(1,Math.floor(isFinite(max)&&max>=1?max:1));
  const raw=Number(value);
  if(!(raw===raw)||raw===-Infinity){
    acsBuildDefect('rejected_field','COUNT_NOT_FINITE',label);
    return 1;
  }
  if(raw>lim){
    acsBuildDefect('capped_expansion','COUNT_ABOVE_LIMIT',label);
    return lim;
  }
  const n=Math.floor(raw);
  return n<1?1:n;
}
/* امتداد أرضٍ يقوده مُدخَل المستخدم. مولّدا هذا الملفّ يشتقّان من ‎W‎ و‎D‎
   أعدادَ حلقات الغلاف قسمةً (كاميرات كل ٢٥ م، طفايات كل ١٢ م…)، ولم يكن
   للامتداد سقف: ‎Math.max(30,+W||120)‎ يمرّر ‎Infinity‎ كما هي فتصير الحلقة
   لا نهائية قبل أن تُبنى شبكة واحدة. الحدّ الأدنى والبديل كما كانا حرفياً. */
function acsSpan(value, fallback, min, label){
  let v=Number(value)||fallback;
  if(v>SCENE_LIMITS.max_generator_span_m){
    acsBuildDefect('capped_expansion','GENERATOR_SPAN_CAPPED',label);
    v=SCENE_LIMITS.max_generator_span_m;
  }
  return Math.max(min,v);
}
/* قصّ طول قائمة قادمة من النموذج. لا تُحذف عناصر بصمت: ما زاد يُحصى بسببه،
   وحقلٌ يُنتظَر قائمةً فجاء عدداً أو كائناً يُرفَض ويُحصى بدل أن يرمي. */
function acsCapList(list, max, reason, label){
  if(!Array.isArray(list)){
    if(list!==undefined&&list!==null&&list!==false)
      acsBuildDefect('rejected_field','FIELD_NOT_A_LIST',label);
    return [];
  }
  if(list.length<=max) return list;
  acsBuildDefect('capped_expansion',reason,label);
  return list.slice(0,max);
}

/* KI-25/F-42 — سجلّ عيوب البناء: ما رُفض وما سقط، بالعدد والسبب.
   لم يكن في المترجم موضعٌ واحد يقول «الذي بنيتُه ليس الذي أُعطيت». كان
   العنصر التالف يُبنى صامتاً بإحداثيّة NaN، أو تُلقى الغرفة كلّها باستثناء
   يهدم المشهد. كلاهما يُحصى هنا الآن، وطبقةُ الربط تقرأ السجلّ قبل أن تعلن
   نجاحاً. لا محتوى مبنى فيه: أعداد ورموز أسباب وأسماء وسوم فقط. */
/* KI-26/F-46 وسّع السجلّ بثلاثة أصناف: تخصّصٌ سقط كاملاً، وتوسّعٌ قُصّ،
   وقرارُ تدهورٍ في التعقيد — مع عدّاد المقبول والمكبوت. لا آليّة ثانية. */
let BUILD_DEFECTS=null;
/* الأصناف التي تعني «المعروض أقلّ ممّا طُلب» — لا مجرّد «مُدخَلٌ رُفض» */
const DEGRADING_KINDS={capped_expansion:1, specialization_failed:1,
                       complexity_degraded:1};
function acsBuildDefectsReset(){
  BUILD_DEFECTS={non_finite_box:0, rejected_room:0, rejected_field:0,
                 derived_level_index:0, unknown_object:0,
                 accepted_box:0, suppressed_box:0,
                 capped_expansion:0, specialization_failed:0,
                 complexity_degraded:0,
                 reasons:{}, degradation_reasons:[], samples:[]};
  return BUILD_DEFECTS;
}
function acsBuildDefect(kind, reason, sample){
  if(!BUILD_DEFECTS) acsBuildDefectsReset();
  BUILD_DEFECTS[kind]=(BUILD_DEFECTS[kind]||0)+1;
  BUILD_DEFECTS.reasons[reason]=(BUILD_DEFECTS.reasons[reason]||0)+1;
  if(DEGRADING_KINDS[kind]&&BUILD_DEFECTS.degradation_reasons.indexOf(reason)<0
     &&BUILD_DEFECTS.degradation_reasons.length<24)
    BUILD_DEFECTS.degradation_reasons.push(reason);
  if(sample&&BUILD_DEFECTS.samples.length<12)
    BUILD_DEFECTS.samples.push(String(sample).slice(0,64));
}
function acsBuildDefects(){ return BUILD_DEFECTS||acsBuildDefectsReset(); }
/* ── KI-26/F-46 · خلاصة المترجم: ما قُبل وما رُفض وما قُصّ وما سقط ──────────
   موضعٌ واحد يجيب «هل المعروض هو المطلوب؟» بالأعداد. تقرؤه طبقة الربط قبل
   أن تعلن نجاحاً، فلا يبقى «تم التوليد ✓» فوق مبنًى ناقص تخصّصاً كاملاً.
   لا محتوى مبنى فيه ولا نصّ مستخدم: أعداد ورموز أسباب فقط. */
function acsCompileSummary(){
  const d=acsBuildDefects();
  const spec=d.specialization_failed||0;
  const cx=d.complexity_degraded||0;
  const cap=d.capped_expansion||0;
  return {
    contract:SCENE_LIMITS.contract,
    accepted_objects:d.accepted_box||0,
    rejected_objects:(d.rejected_room||0)+(d.rejected_field||0),
    rejected_rooms:d.rejected_room||0,
    rejected_fields:d.rejected_field||0,
    rejected_non_finite_geometry:d.non_finite_box||0,
    capped_expansions:cap,
    specialization_failures:spec,
    complexity_degradations:cx,
    suppressed_meshes:d.suppressed_box||0,
    unknown_objects:d.unknown_object||0,
    derived_level_indexes:d.derived_level_index||0,
    degraded:(spec+cx+cap)>0,
    degradation_reasons:(d.degradation_reasons||[]).slice(0,24),
    reasons:Object.assign({},d.reasons||{})
  };
}

function addBox(group, cx,cy,cz, ex,ey,ez, mat, name, shadow, tint, rotY){
  /* KI-25/F-42 — الحارس القديم ‎ex<=0‎ لا يوقف NaN ولا undefined: كلاهما
     يعطي false في المقارنة، فتُبنى شبكة بإحداثيّات غير معرَّفة. العتاد لا
     يرسمها، وعقدُ الحدود يستبعدها، وعدّاد الواجهة يعدّها — فيرى المستخدم
     «تم التوليد ✓ ٢٠٠١ عنصر» ونافذةً فارغة. هذا هو عطل KI-25 بالحرف.
     الآن: ما ليس عدداً منتهياً لا يدخل المشهد، ويُحصى بسببه. */
  if(!(isFinite(ex)&&isFinite(ey)&&isFinite(ez)
       &&isFinite(cx)&&isFinite(cy)&&isFinite(cz))){
    acsBuildDefect('non_finite_box','NON_FINITE_GEOMETRY',name);
    return;
  }
  if(ex<=0||ey<=0||ez<=0) return;
  /* KI-26/F-46 — السقف الكلّي، وهو آخر حارس بعد كل الحدود المحلّية.
     ما كان خطأً قبله: الحدود المحلّية تتضاعف — أربعون رفّاً × أربعون صفّاً ×
     عشرة مستويات × عشرين قطعة = ٣٢٠ ألف شبكة من غرفةٍ واحدة، وكلٌّ منها
     «داخل حدّه». فلم يكن في المترجم موضعٌ واحد يقول «كفى». هنا يقول.
     حتميّ: العدّاد يتقدّم بترتيب البناء نفسه، فنفس المُدخَل يُكبَت عند نفس
     النقطة بالضبط. ولا يرمي: يُحصى المكبوت ويُعلَن قرار التدهور مرّة واحدة. */
  if(!BUILD_DEFECTS) acsBuildDefectsReset();
  if(BUILD_DEFECTS.accepted_box>=SCENE_LIMITS.max_total_meshes){
    BUILD_DEFECTS.suppressed_box++;
    if(BUILD_DEFECTS.suppressed_box===1)
      acsBuildDefect('complexity_degraded','SCENE_COMPLEXITY_LIMIT',name);
    return;
  }
  BUILD_DEFECTS.accepted_box++;
  const g=new THREE.BoxGeometry(ex,ey,ez);
  const m=getMat(mat,tint);
  if(m.map&&m.userData.texScale) scaleBoxUV(g,ex,ey,ez,m.userData.texScale);
  const mesh=new THREE.Mesh(g,m);
  mesh.position.set(cx,cy,cz); mesh.name=name;
  if(rotY) mesh.rotation.y=rotY;
  if(shadow){mesh.castShadow=true;mesh.receiveShadow=true;}
  else if(mat==='floor')mesh.receiveShadow=true;   // a room's own floor: what stands on it shades it
  group.add(mesh);
  return mesh;
}
/* An upright solid over a convex plan polygon [[x,z]], from y0 up to y1: a bay's floor,
   a chamfer's plate or its solid corner (room-shape.mjs platePieces, cornerInfills). Flat
   faces each with its own normal, as a box's. Twin of acs_compiler.prism. */
function prismGeometry(points,y0,y1,scale){
  let pts=points.map(p=>[Number(p[0]),Number(p[1])]),area=0;
  for(let i=0;i<pts.length;i++){const a=pts[i],b=pts[(i+1)%pts.length];area+=a[0]*b[1]-b[0]*a[1];}
  if(area<0)pts=pts.reverse();
  const n=pts.length,xs=pts.map(p=>p[0]),zs=pts.map(p=>p[1]);
  const x0=Math.min(...xs),x1=Math.max(...xs),z0=Math.min(...zs),z1=Math.max(...zs),S=scale||0;
  const uvOf=(x,z)=>S?[(x-x0)/S,(z-z0)/S]:[x1>x0?(x-x0)/(x1-x0):0,z1>z0?(z-z0)/(z1-z0):0];
  const pos=[],nrm=[],uv=[],idx=[],UV=[[0,0],[1,0],[1,1],[0,1]];
  for(const[y,up]of[[y1,1],[y0,-1]]){
    const base=pos.length/3;
    for(const[x,z]of pts){pos.push(x,y,z);nrm.push(0,up,0);uv.push(...uvOf(x,z));}
    // Counterclockwise in (x, z) a fan (0, k, k+1) faces down.
    for(let k=1;k<n-1;k++)idx.push(...(up>0?[base,base+k+1,base+k]:[base,base+k,base+k+1]));
  }
  for(let i=0;i<n;i++){
    const[ax,az]=pts[i],[bx,bz]=pts[(i+1)%n],len=Math.hypot(bx-ax,bz-az);if(len<1e-12)continue;
    const nx=(bz-az)/len,nz=-(bx-ax)/len,base=pos.length/3;
    [[ax,y0,az],[bx,y0,bz],[bx,y1,bz],[ax,y1,az]].forEach((v,k)=>{pos.push(...v);nrm.push(nx,0,nz);
      uv.push(S?UV[k][0]*len/S:UV[k][0],S?UV[k][1]*(y1-y0)/S:UV[k][1]);});
    idx.push(base,base+2,base+1,base,base+3,base+2);
  }
  return {pos,nrm,uv,idx};
}
function addPrism(group,points,y0,y1,mat,name,shadow,tint){
  if(!Array.isArray(points)||points.length<3||!points.every(p=>isFinite(p[0])&&isFinite(p[1]))||!isFinite(y0)||!isFinite(y1)){
    acsBuildDefect('non_finite_box','NON_FINITE_GEOMETRY',name);
    return;
  }
  let area=0;for(let i=0;i<points.length;i++){const a=points[i],b=points[(i+1)%points.length];area+=a[0]*b[1]-b[0]*a[1];}
  if(!(y1>y0)||Math.abs(area/2)<1e-9) return;
  if(!BUILD_DEFECTS) acsBuildDefectsReset();
  if(BUILD_DEFECTS.accepted_box>=SCENE_LIMITS.max_total_meshes){
    BUILD_DEFECTS.suppressed_box++;
    if(BUILD_DEFECTS.suppressed_box===1)
      acsBuildDefect('complexity_degraded','SCENE_COMPLEXITY_LIMIT',name);
    return;
  }
  BUILD_DEFECTS.accepted_box++;
  const m=getMat(mat,tint),p=prismGeometry(points,y0,y1,m.map&&m.userData.texScale?m.userData.texScale:0);
  const g=new THREE.BufferGeometry();
  g.setAttribute('position',new THREE.Float32BufferAttribute(p.pos,3));
  g.setAttribute('normal',new THREE.Float32BufferAttribute(p.nrm,3));
  g.setAttribute('uv',new THREE.Float32BufferAttribute(p.uv,2));
  g.setIndex(p.idx);
  const mesh=new THREE.Mesh(g,m);mesh.name=name;
  if(shadow){mesh.castShadow=true;mesh.receiveShadow=true;}
  else if(mat==='floor')mesh.receiveShadow=true;   // a room's own floor: what stands on it shades it
  group.add(mesh);
  return mesh;
}
function normEdge(e){ const c=String(e==null?'N':e).trim().toUpperCase()[0];
  return (c==='N'||c==='S'||c==='E'||c==='W')?c:'N'; }
function edgeGeom(edge, rect){const[x,z,w,d]=rect; edge=normEdge(edge);
  if(edge==='N')return['x',z,x,x+w]; if(edge==='S')return['x',z+d,x,x+w];
  if(edge==='W')return['z',x,z,z+d]; if(edge==='E')return['z',x+w,z,z+d];}
function openU(edge,rect,off){const[x,z]=rect; edge=normEdge(edge);
  return (edge==='N'||edge==='S')?x+off:z+off;}

/* The solid pieces [a,b,bottom,top] of a wall around its openings, each cut by its
   own sill and head. Openings sharing a stretch of the wall (a window over another,
   a fanlight over a door: review 90) are cut together, so the piece under one never
   fills the other; apart, each gives its own sill and head pieces as before.
   Twin of acs_compiler.wall_solids. */
function wallSolids(u0,u1,H,openings){
  const EPS=1e-6;
  const segs=openings.filter(o=>o[1]>0).map(([uc,w,bottom,top])=>
    [Math.max(u0,uc-w/2),Math.min(u1,uc+w/2),bottom,top]).sort((p,q)=>p[0]-q[0]);
  const groups=[]; let reach=u0;
  for(const s of segs){
    if(groups.length&&s[0]<reach-EPS) groups[groups.length-1].push(s); else groups.push([s]);
    reach=Math.max(reach,s[1]);
  }
  const solids=[]; let cur=u0;
  for(const g of groups){
    if(g.length===1){
      const[a,b,bottom,top]=g[0];
      if(a>cur) solids.push([cur,a,0,H]);
      if(bottom>0) solids.push([a,b,0,bottom]);
      if(top<H) solids.push([a,b,top,H]);
      cur=Math.max(cur,b); continue;
    }
    const start=g[0][0], end=Math.max(...g.map(s=>s[1]));
    if(start>cur) solids.push([cur,start,0,H]);
    const stops=[...new Set(g.flatMap(s=>[s[0],s[1]]).map(v=>Math.min(Math.max(v,start),end)))].sort((p,q)=>p-q);
    const runs=[];
    for(let i=0;i+1<stops.length;i++){
      const p=stops[i],q=stops[i+1]; if(q-p<=EPS) continue;
      const spans=g.filter(s=>s[0]<=p+EPS&&s[1]>=q-EPS)
        .map(s=>[Math.min(H,Math.max(0,s[2])),Math.min(H,s[3])]).sort((m,n)=>m[0]-n[0]||m[1]-n[1]);
      const pieces=[]; let y=0;
      for(const[lo,hi]of spans){ if(lo>y) pieces.push([y,lo]); y=Math.max(y,hi); }
      if(y<H) pieces.push([y,H]);
      const last=runs[runs.length-1];
      if(last&&Math.abs(last[1]-p)<=EPS&&JSON.stringify(last[2])===JSON.stringify(pieces)) last[1]=q;
      else runs.push([p,q,pieces]);
    }
    for(const[p,q,pieces]of runs) for(const[lo,hi]of pieces) solids.push([p,q,lo,hi]);
    cur=Math.max(cur,end);
  }
  if(cur<u1) solids.push([cur,u1,0,H]);
  return solids;
}
function wallOpenings(group,axis,fixed,u0,u1,y0,H,t,openings,fkey,room,tag,tint,glass){
  const solids=wallSolids(u0,u1,H,openings).map(([a,b,yb,yt])=>[a,b,y0+yb,y0+yt]);
  solids.forEach(([a,b,yb,yt],k)=>{
    const w=b-a,h=yt-yb; if(w<=0.002||h<=0.002)return;
    const cu=(a+b)/2,cy=(yb+yt)/2;
    const wm=glass?'window':'wall';
    if(axis==='x') addBox(group,cu,cy,fixed,w,h,t,wm,`WALL|${fkey}|${room}|${tag}s${k}`,!glass,tint);
    else addBox(group,fixed,cy,cu,t,h,w,wm,`WALL|${fkey}|${room}|${tag}s${k}`,!glass,tint);
  });
}
/* KI-25/F-42 — مستطيل صالح أو لا شيء. كان ‎const[x,z,w,d]=room.rect‎ يرمي
   ‎TypeError: rect is not iterable‎ على أوّل غرفة بلا rect، والاستثناء يصعد
   من compile إلى setModel — وقد **حُذف المشهد القديم قبله** — فتبقى النافذة
   فارغة وشريط الحالة على «يقرأ وصفك…» بلا خطأ ولا زرّ إعادة. غرفةٌ واحدة
   تالفة لا يجوز أن تهدم مبنى كاملاً: تُرفَض وتُحصى وتُعلَن. */
function acsRoomRect(room){
  const r=(room||{}).rect;
  if(!Array.isArray(r)||r.length<4) return null;
  const v=[Number(r[0]),Number(r[1]),Number(r[2]),Number(r[3])];
  if(!v.every(isFinite)) return null;
  if(!(v[2]>0&&v[3]>0)) return null;
  return v;
}
/* حقلٌ يُنتظَر مصفوفةً وقد يأتي عدداً أو كائناً من مولّد لغوي. كان
   ‎if(room.racks) (room.racks||[]).forEach‎ يمرّ الحارس ثم يرمي. */
function acsList(room,key){
  const v=(room||{})[key];
  if(v==null||v===false) return [];
  if(Array.isArray(v)) return v;
  acsBuildDefect('rejected_field','FIELD_NOT_A_LIST',
                 String((room||{}).id||'?')+'.'+key);
  return [];
}
/* A room's openings by edge, each [centre along the wall, width, bottom, top] in metres above its
   floor: its doors, windows and dock doors. Twin of acs_compiler.room_openings. */
function roomOpenings(room,rect){
  const per={N:[],S:[],E:[],W:[]};
  acsList(room,'doors').forEach(dr=>{dr.edge=normEdge(dr.edge);
    per[dr.edge].push([openU(dr.edge,rect,dr.offset),dr.width||0.9,0,dr.height||2.1]);});
  acsList(room,'windows').forEach(wn=>{const s=wn.sill==null?0.9:wn.sill,h=wn.height||1.6;
    wn.edge=normEdge(wn.edge);
    per[wn.edge].push([openU(wn.edge,rect,wn.offset),wn.width||1.2,s,s+h]);});
  const dk=dockOpenings(room);
  for(const e of['N','S','E','W']) per[e]=per[e].concat(dk[e]);
  return per;
}
/* Two rooms side by side each build their wall on the one line between them, and a door is written
   in either of them. What one lists there and the other does not is cut in the other's wall too:
   its wall used to stand across the way. A warehouse's shell opens so at the docks and doors of
   its zones, whose sides are rounded to the centimetre (LINE). {room: {edge: openings}}. Twin of
   acs_compiler._neighbour_openings. */
function neighbourOpenings(rooms){
  const TOL=.0025,LINE=.015,own=new Map(),line={x:[],z:[]},out=new Map();
  for(const room of rooms){
    const rect=acsRoomRect(room);if(!rect)continue;
    const per=roomOpenings(room,rect);own.set(room,{rect,per});
    for(const e in per)if(per[e].length){const[axis,fixed]=edgeGeom(e,rect);for(const o of per[e])line[axis].push([fixed,room,o]);}
  }
  const cut=(o,others)=>others.some(q=>Math.abs(o[0]-q[0])<(o[1]+q[1])/2-TOL&&Math.min(o[3],q[3])-Math.max(o[2],q[2])>TOL);
  for(const[room,{rect,per}]of own)for(const e in per){
    const[axis,fixed,u0,u1]=edgeGeom(e,rect),found=[];
    for(const[at,from,o]of line[axis])
      if(from!==room&&Math.abs(at-fixed)<=LINE&&o[0]>u0+TOL&&o[0]<u1-TOL&&!cut(o,per[e])&&!cut(o,found))found.push(o);
    if(found.length)out.set(room,{...out.get(room),[e]:found});
  }
  return out;
}
function buildRoom(group,room,fkey,baseY,def){
  const rect=acsRoomRect(room);
  if(!rect){
    acsBuildDefect('rejected_room','ROOM_RECT_INVALID',(room||{}).id||'?');
    return;
  }
  const [x,z,w,d]=rect;
  // H: the clear height. The walls go on up to the slab over them (storey-geometry.mjs).
  const H=room.wall_h||def.wall_h, top0=def.tops?.get(room)??H, t=def.wall_t, name=room.id||'room';
  /* Bays or chamfers (room-shape.mjs hasShape, kept inline so every sandboxed copy of
     buildRoom carries it): drawn as they are by buildShapedWalls and shapedFinish. */
  const shaped=!!room&&['bays','chamfers'].some(k=>room[k]!=null&&!(Array.isArray(room[k])&&room[k].length===0));
  /* تشطيبات الغرفة: لون خاص بهذه الغرفة وحدها */
  const wcol=normHex(room.wall_color), fcol=normHex(room.floor_color), ccol=normHex(room.ceiling_color);
  const per=roomOpenings(room,rect);

  /* نمط الجدار: مناطق المستودع وحدها مفتوحة (دهان أرضي).
     الغرف السكنية/المكتبية تبقى بجدران كاملة حتى لو حملت role. */
  const wallsMode=room.walls||((def.industrial&&room.role&&!ADMIN_ROLES[room.role])?'none':'full');
  const WH={none:0, line:0, low:1.10, half:1.80, rail:1.10};
  const hW=WH[wallsMode]??top0;
  // the ways through that the room beside lists on this wall line (neighbourOpenings)
  for(const[e,beside]of Object.entries(def.beside?.get(room)||{}))per[e]=per[e].concat(beside.filter(o=>o[2]<(hW||H)-.0025));
  /* ROLE_COLOR is the warehouse zone code: the paint round an open zone's floor. A wall, in
     any building, takes only a colour the owner asked for (wall_color): a villa's «مستودع»
     was walled in the zone blue (project k V3, 2026-12-08), and a factory's stores showed
     it on its street front (2026-12-23). Twin of acs_compiler.build_room (J3-5). */
  const roleTint=def.industrial&&room.role?ROLE_COLOR[room.role]:null;
  if(wallsMode==='none'||wallsMode==='line'){
    /* حدّ المنطقة: شريط دهان أرضي بلون الوظيفة + لوحة اسم المنطقة
       (في المستودع وحده؛ في غيره بلون مطلوب أو بتشطيب الأرضية) */
    // Clip all doors, windows and docks to each run before wallSolids groups coincident cuts.
    def.outline?.forEach(({edge,axis,fixed,start,end,bottom=0,top=top0},k)=>{
      // Above a lower room (upperWalls) an opening counts from the strip's own foot.
      const cuts=per[edge].filter(([u,width,,to])=>u+width/2>start&&u-width/2<end&&(!bottom||to>bottom))
        .map(cut=>bottom?[cut[0],cut[1],Math.max(0,cut[2]-bottom),cut[3]-bottom]:cut);
      wallOpenings(group,axis,fixed,start,end,baseY+bottom,top-bottom,t,cuts,fkey,name,'env'+edge+k,null,false);
    });
    const zc=wcol||(def.industrial?roleTint||'#2563eb':null), zm=zc?'paint_zone':'floor';
    for(const e of['N','S','E','W']){
      const[axis,fixed,u0,u1]=edgeGeom(e,rect);
      if(axis==='x') addBox(group,(u0+u1)/2,baseY+0.006,fixed,u1-u0,0.012,0.15,zm,
            `FLOOR|${fkey}|${name}|zone${e}`,false,zc);
      else addBox(group,fixed,baseY+0.006,(u0+u1)/2,0.15,0.012,u1-u0,zm,
            `FLOOR|${fkey}|${name}|zone${e}`,false,zc);
    }
    addBox(group,x+w/2,baseY+0.01,z+d/2,Math.min(w*0.5,6),0.014,Math.min(d*0.22,2.2),zm,
      `FLOOR|${fkey}|${name}|label`,false,zc);
  }else{
    const edges=['N','S','E','W'].filter(edge=>!Array.isArray(wallsMode)||wallsMode.includes(edge));
    if(shaped)buildShapedWalls(group,room,rect,fkey,name,baseY,hW,t,edges,per,wcol,wallsMode==='glass',def);
    else for(const e of edges){const[axis,fixed,u0,u1]=edgeGeom(e,rect);
      wallOpenings(group,axis,fixed,u0,u1,baseY,hW,t,per[e],fkey,name,'w'+e,
        wcol, wallsMode==='glass');}
    /* A roof parapet over the open stretch of a partly shared edge, as [edge,start,end]
       offsets from the edge's low end. Twin of acs_geometry_contract.parapet_spans and
       acs_compiler; kept inline so every sandboxed copy of buildRoom carries it. */
    const spans=room.parapet_spans;
    if(spans!==undefined&&spans!==null){
      if(!Array.isArray(wallsMode)||!Array.isArray(spans))throw new Error('Invalid parapet spans');
      spans.forEach((span,k)=>{
        const e=span&&span.edge,s0=span&&span.start_m,s1=span&&span.end_m;
        if(!['N','S','E','W'].includes(e)||wallsMode.includes(e)||typeof s0!=='number'||typeof s1!=='number'||
          !Number.isFinite(s0)||!Number.isFinite(s1)||!(0<=s0&&s0<s1)||s1>(['N','S'].includes(e)?w:d)+1e-6)throw new Error('Invalid parapet spans');
        const[axis,fixed,u0]=edgeGeom(e,rect);
        wallOpenings(group,axis,fixed,u0+s0,u0+s1,baseY,hW,t,[],fkey,name,'w'+e+k,
          wcol, wallsMode==='glass');});
    }
  }
  /* أرضية الغرفة: تُبنى فقط عند طلب لون/تشطيب خاص بها (فوق بلاطة الدور) */
  const finishW=Math.max(w-t,0.1),finishD=Math.max(d-t,0.1);
  /* A bay's floor is the room's and a chamfered corner is not in it (inside faces). */
  const finish=shaped&&(fcol||ccol)?shapedFinish(room,t):null;
  if(fcol)slabStrips(x+w/2-finishW/2,z+d/2-finishD/2,finishW,finishD,finish?(def.holes||[]).concat(finish.holes):def.holes||[]).forEach((s,i)=>
    addBox(group,s[0]+s[2]/2,baseY+0.012,s[1]+s[3]/2,s[2],0.024,s[3],
      'floor',`FLOOR|${fkey}|${name}|plate${i||''}`,false,fcol));
  if(fcol&&finish)finish.pieces.forEach((p,i)=>addPrism(group,p,baseY,baseY+0.024,'floor',`FLOOR|${fkey}|${name}|plate_shape_${i}`,false,fcol));
  if(ccol)slabStrips(x+w/2-finishW/2,z+d/2-finishD/2,finishW,finishD,finish?(def.ceilingHoles||[]).concat(finish.holes):def.ceilingHoles||[]).forEach((s,i)=>
    addBox(group,s[0]+s[2]/2,baseY+H-0.03,s[1]+s[3]/2,s[2],0.05,s[3],
      'ceiling',`FLOOR|${fkey}|${name}|ceil${i||''}`,false,ccol));
  if(ccol&&finish)finish.pieces.forEach((p,i)=>addPrism(group,p,baseY+H-0.055,baseY+H-0.005,'ceiling',`FLOOR|${fkey}|${name}|ceil_shape_${i}`,false,ccol));
  acsList(room,'doors').forEach((dr,i)=>{
    // Both hosts always cut their wall above. Only a validated explicit pair
    // shares a physical leaf; anonymous/imported co-planar leaves stay separate.
    const pair=def.doorPairs?.get(dr);
    if(pair&&!pair.primary)return;
    /* An opening without a leaf (owner journey J3-3): only the wall cut above.
       Inline twin of acs_geometry_contract.open_passage. */
    const words=['kind','type','name','label'].map(k=>typeof dr[k]==='string'?dr[k]:'').join(' ').toLowerCase();
    if(dr.leaf===false||(!/garage|overhead|roller|rolling|shutter|slid|folding|bifold|pocket|gate|كراج|جراج|قراج|منزلق|سحاب|جرار|شتر|بوابة/.test(words)
      &&(/opening|passage|archway|\barch\b|فتحة|فتحه|قوس/.test(words)||(dr.material!=='glass'&&!words.includes('glass')
      &&!def.industrial&&Number.isFinite(dr.width)&&dr.width>2.4+1e-9))))return;
    const uc=openU(dr.edge,rect,dr.offset),wd=dr.width||0.9,dh=dr.height||2.1;
    const mat=dr.material==='glass'?'door_glass':'door';const[axis,fixed]=edgeGeom(dr.edge,rect);const cy=baseY+dh/2;
    const dcol=normHex(dr.color),tag=`DOOR|${fkey}|${name}|${i}`;
    const mesh=axis==='x'?addBox(group,uc,cy,fixed,wd,dh,0.06,mat,tag,true,dcol):
      addBox(group,fixed,cy,uc,0.06,dh,wd,mat,tag,true,dcol);
    if(mesh&&pair)mesh.userData.acs_door_pair={pair_id:pair.pair_id,floor_key:fkey,hosts:pair.hosts};
  });
  acsList(room,'windows').forEach((wn,i)=>{const uc=openU(wn.edge,rect,wn.offset),wd=wn.width||1.2,s=wn.sill==null?0.9:wn.sill,h=wn.height||1.6;
    const[axis,fixed]=edgeGeom(wn.edge,rect);const cy=baseY+s+h/2;
    if(axis==='x')addBox(group,uc,cy,fixed,wd,h,0.05,'window',`WINDOW|${fkey}|${name}|${i}`,false);
    else addBox(group,fixed,cy,uc,0.05,h,wd,'window',`WINDOW|${fkey}|${name}|${i}`,false);});
  /* KI-26/F-46 — طول قائمة النقاط يقوده النموذج ولم يكن له حدّ: قائمةٌ فيها
     مليون نقطة كانت تولّد مليون شبكة قبل أن يصل أيّ حارس. ما زاد يُحصى. */
  acsCapList(acsList(room,'points'),SCENE_LIMITS.max_points_per_room,
             'POINTS_CAPPED',name).forEach((pt,j)=>{const kind=pt.type||'outlet';const K=POINT_KINDS[kind]||POINT_KINDS.outlet;
    const[layer,mat,defH,size]=K;const px=x+(pt.x==null?w/2:pt.x),pz=z+(pt.z==null?d/2:pt.z);let py;
    if(defH==null){ if(kind==='camera')py=baseY+H-0.15; else if(kind==='ac')py=baseY+H-0.35; else py=baseY+H-size[1]/2-0.02; }
    else py=baseY+(pt.height==null?defH:pt.height);
    addBox(group,px,py,pz,size[0],size[1],size[2],mat,`${layer}|${fkey}|${name}|${kind}${j}`,false);});
  acsList(room,'furniture').forEach((fu,k)=>{const fx=x+fu.x,fz=z+fu.z,fw=fu.w||0.8,fd=fu.d||0.8,fh=fu.h||0.8;
    addBox(group,fx,baseY+fh/2,fz,fw,fh,fd,objMaterial(fu,objKind(fu)),`FURN|${fkey}|${name}|${fu.name||'obj'}${k}`,true);});
  /* العناصر الصناعية المضغوطة */
  if(room.racks)    buildRacks(group,room,fkey,baseY,def);
  if(room.lanes)    buildLanes(group,room,fkey,baseY,def);
  if(room.stations) buildStations(group,room,fkey,baseY,def);
  if(room.docks)    buildDocks(group,room,fkey,baseY,def);
  if(room.objects)  buildObjects(group,room,fkey,baseY);
}
/* Bays and chamfers (room shapes, stage 3), as the exported model builds them
   (acs_compiler.build_shaped_walls): the host edges in their walled pieces (a gap at each
   bay's mouth and between a chamfer's legs), each facet and each chord of an arc a box
   turned to it, t thick, going on past its joints to close the corner, the doors and
   windows on the facets, and a solid corner filled to the walls' outer faces. The runs
   come from room-shape.mjs wallRuns, the drawings' geometry. */
function runBox(group,run,a,b,y0,y1,depth,mat,name,shadow,tint){
  const[x0,z0]=run.p0,[x1,z1]=run.p1,dx=(x1-x0)/run.length,dz=(z1-z0)/run.length,c=(a+b)/2;
  // three.js turns +X towards -Z about +Y: the canonical turn atan2(dz, dx) is its negative.
  return addBox(group,x0+dx*c,(y0+y1)/2,z0+dz*c,b-a,y1-y0,depth,mat,name,shadow,tint,
    (Math.abs(dz)>1e-12||dx<0)?-Math.atan2(dz,dx):0);
}
function buildShapedWalls(group,room,rect,fkey,name,baseY,H,t,edges,per,tint,glass,def){
  const runs=RoomShape.wallRuns(room,t),wm=glass?'window':'wall';
  const itemOf=(run,cut)=>{const f=(room[run.kind==='bay'?'bays':'chamfers']||[]).filter(v=>v&&typeof v==='object'&&!Array.isArray(v))[run.feature];
    return (f[cut.key]||[]).filter(v=>v&&typeof v==='object'&&!Array.isArray(v))[cut.index];};
  const heights=(key,it)=>key==='doors'?[0,it.height==null?2.1:it.height]
    :[it.sill==null?0.9:it.sill,(it.sill==null?0.9:it.sill)+(it.height==null?1.6:it.height)];
  for(const run of runs){
    if(run.kind==='edge'){
      if(!edges.includes(run.edge))continue;
      const[axis,fixed,base]=edgeGeom(run.edge,rect),u0=base+run.u0-run.ext0,u1=base+run.u1+run.ext1;
      wallOpenings(group,axis,fixed,u0,u1,baseY,H,t,per[run.edge].filter(o=>o[0]-o[1]/2<u1-1e-9&&o[0]+o[1]/2>u0+1e-9),
        fkey,name,'w'+run.edge+'p'+run.piece,tint,glass);
      continue;
    }
    const tag=run.kind==='bay'?`b${run.feature}f${run.facet}p${run.piece}`:`c${run.feature}`;
    const cuts=run.cuts.map(c=>{const[bottom,top]=heights(c.key,itemOf(run,c));return[(c.u0+c.u1)/2,c.u1-c.u0,bottom,top];});
    wallSolids(-run.ext0,run.length+run.ext1,H,cuts).forEach(([a,b,yb,yt],k)=>{
      if(b-a<=0.002||yt-yb<=0.002)return;
      runBox(group,run,a,b,baseY+yb,baseY+yt,t,wm,`WALL|${fkey}|${name}|${tag}s${k}`,!glass,tint);});
    for(const c of run.cuts){
      const it=itemOf(run,c),[bottom,top]=heights(c.key,it);
      if(c.key==='windows'){runBox(group,run,c.u0,c.u1,baseY+bottom,baseY+top,0.05,'window',`WINDOW|${fkey}|${name}|${tag}w${c.index}`,false);continue;}
      /* An opening without a leaf (owner journey J3-3), as buildRoom's own doors. */
      const words=['kind','type','name','label'].map(k=>typeof it[k]==='string'?it[k]:'').join(' ').toLowerCase();
      if(it.leaf===false||(!/garage|overhead|roller|rolling|shutter|slid|folding|bifold|pocket|gate|كراج|جراج|قراج|منزلق|سحاب|جرار|شتر|بوابة/.test(words)
        &&(/opening|passage|archway|\barch\b|فتحة|فتحه|قوس/.test(words)||(it.material!=='glass'&&!words.includes('glass')
        &&!def.industrial&&Number.isFinite(it.width)&&it.width>2.4+1e-9))))continue;
      runBox(group,run,c.u0,c.u1,baseY+bottom,baseY+top,0.06,it.material==='glass'?'door_glass':'door',
        `DOOR|${fkey}|${name}|${tag}d${c.index}`,true,normHex(it.color));
    }
  }
  const solid=RoomShape.solidCorners(room,(def.shapeOthers||[]).filter(o=>o!==room));
  for(const fill of RoomShape.cornerInfills(room,t,solid))
    addPrism(group,fill.points,baseY,baseY+H,'wall',`WALL|${fkey}|${name}|solid_${fill.corner}`,true,tint);
}
/* A room's finish plates with its bays and chamfers, on the walls' inside faces. */
function shapedFinish(room,t){
  const p=RoomShape.platePieces(room,-t/2);
  return {holes:p.holes,pieces:p.bays.concat(p.corners).map(q=>q.points)};
}
/* The level plate with its rooms' bays and chamfers (acs_compiler._shape_plates and
   _bay_caps): a bay's floor added, a chamfer's cut-off corner out unless it is solid, and
   each bay of the storey below that this level covers behind its mouth but not over it
   roofed by this level's plate. null when the level has none. */
function shapePlates(rooms,plated,g,below){
  const inside=rooms.filter(r=>r&&typeof r==='object'&&!openAir(r)),holes=[],pieces=[];
  for(const room of plated){
    if(!RoomShape.hasShape(room))continue;
    const solid=RoomShape.solidCorners(room,inside.filter(o=>o!==room));
    const p=RoomShape.platePieces(room,g,new Set(['NW','NE','SE','SW'].filter(c=>!solid.has(c))));
    holes.push(...p.holes);pieces.push(...p.bays.concat(p.corners).map(q=>q.points));
  }
  for(const room of below||[]){
    if(!RoomShape.hasShape(room))continue;
    for(const bay of RoomShape.platePieces(room,g).bays)
      if(plated.some(r=>RoomShape.covers(r,...bay.inside))&&!plated.some(r=>RoomShape.covers(r,...bay.outside)))pieces.push(bay.points);
  }
  return holes.length||pieces.length?{holes,pieces}:null;
}
/* ==================================================================
   نظام العناصر العام — أي شيء يذكره العميل يُبنى، ولا يُسقَط أبداً.
   بشر · روبوتات · مركبات · أثاث · درج · مصعد · أعمدة · نباتات ·
   وأي كائن مجهول يُبنى بصندوق بأبعاده واسمه بدل أن يُهمَل.
   ================================================================== */
let OBJ_UNKNOWN=[];
const _AL='\u0621-\u064a';
/* يبني كائناً واحداً في موضعه (إحداثيات عالمية) */
function buildObject(g, o, kind, cx, cz, baseY, fkey, room, idx){
  const def=OBJ_LIB[kind]||[0.6,0.6,0.9,'box'];
  const w=+o.w||def[0], d=+o.d||def[1], h=+o.h||def[2], shape=def[3];
  if(shape==='stairs'&&Object.hasOwn(o,'form')&&o.form!=='u_return')throw new Error('STAIR_FORM_UNSUPPORTED');
  const rot=(+o.rot||0)*Math.PI/180;
  const col=normHex(o.color)||null;
  const tag=`OBJ|${fkey}|${room}|${(o.name||kind||'box')}${idx}`;
  const B=(dx,dy,dz,ex,ey,ez,mat,c)=>{
    const s=Math.sin(rot), co=Math.cos(rot);
    addBox(g, cx+dx*co-dz*s, baseY+dy, cz+dx*s+dz*co, ex,ey,ez, mat, tag, true, c||col, -rot);
  };
  const M=objMaterial(o,kind);
  if(shape==='person'){
    const sk=col||'#c8a07a';
    B(0,h*0.22,0, w*0.28,h*0.44,d*0.7,'skin',sk);            // ساقان ككتلة
    B(0,h*0.62,0, w,h*0.34,d,'fabric',col||'#3b5b8c');        // جذع
    B(0,h*0.90,0, w*0.42,h*0.15,d*0.62,'skin',sk);            // رأس
  }else if(shape==='robot'){
    B(0,h*0.5,0, w,h,d,'robot');
    B(0,h+0.16,0, w*0.5,0.30,d*0.5,'frame');
    B(0,h+0.34,0, 0.10,0.14,0.10,'safety','#22c55e');
  }else if(shape==='forklift'){
    B(0,0.55,-d*0.15, w,1.05,d*0.6,'guard');
    B(0,1.55,-d*0.15, w*0.8,0.9,d*0.45,'frame');
    B(0,h*0.5,d*0.42, w*0.75,h,0.12,'frame');
    B(0,0.12,d*0.5, w*0.7,0.10,0.9,'frame');
  }else if(shape==='car'||shape==='truck'){
    const body=col||(shape==='truck'?'#e8e8ea':'#2f4f7a');
    B(0,h*0.33,0, w,h*0.46,d,'paint_car',body);
    B(0,h*0.70,shape==='truck'?-d*0.34:0, w*0.9,h*0.36,shape==='truck'?d*0.24:d*0.55,'window');
    for(const sx of[-1,1]) for(const sz of[-1,1])
      B(sx*w*0.46,0.33,sz*d*0.34, 0.22,0.62,0.62,'bumper');
  }else if(shape==='stairs'&&o.form==='u_return'){
    const geometry=resolveStairGeometry(o),s=Math.sin(rot),co=Math.cos(rot);
    for(const component of geometry.components){
      const [dx,dy,dz]=component.center,[ex,ey,ez]=component.size;
      addBox(g,cx+dx*co-dz*s,baseY+dy,cz+dx*s+dz*co,ex,ey,ez,'concrete_m',
        `OBJ|${fkey}|${room}|${o.id}|${component.id}`,true,col,-rot);
    }
  }else if(shape==='stairs'){
    /* KI-26/F-46: عدد الدرجات مشتقّ من ارتفاعٍ يذكره النموذج وبلا حدّ —
       ‎h=1e9‎ كانت تعني ستّة مليارات درجة، أي تجميد اللسان قبل أي حارس. */
    /* Round 5 (2026-12-07): rounded up, as the compiler and every stair ACS draws. */
    const n=Math.max(4,acsFit(Math.ceil(h/0.17-1e-9),
                              SCENE_LIMITS.max_object_parts,'stairs.steps'));
    const rise=h/n, run=d/n;
    for(let i=0;i<n;i++) B(0,rise*(i+0.5),-d/2+run*(i+0.5), w,rise,run,'concrete_m');
    for(const sx of[-1,1]) B(sx*(w/2+0.03),h*0.55,0, 0.06,0.06,d,'frame');
  }else if(shape==='elevator'){
    B(0,h*0.5,0, w,h,d,'frame');
    B(0,h*0.45,-d/2, w*0.62,h*0.85,0.06,'window');
  }else if(shape==='column'){
    B(0,h*0.5,0, w,h,d,'concrete_m');
  }else if(shape==='railing'){
    B(0,h,0, w,0.06,0.06,'frame');
    /* KI-26/F-46: قوائم الدرابزين مشتقّة من عرضٍ يذكره النموذج وبلا حدّ */
    const n=Math.max(2,acsFit(_pyRound(w/1.1,0),
                              SCENE_LIMITS.max_object_parts,'railing.posts'));
    for(let i=0;i<=n;i++) B(-w/2+w*i/n,h*0.5,0, 0.05,h,0.05,'frame');
  }else if(shape==='tree'||shape==='palm'){
    const th=shape==='palm'?h*0.72:h*0.42;
    B(0,th*0.5,0, w*0.16,th,d*0.16,'pallet','#6b4a2a');
    if(shape==='palm'){ for(let i=0;i<6;i++){ const a=i*Math.PI/3;
        B(Math.cos(a)*w*0.32,th+0.18,Math.sin(a)*d*0.32, w*0.7,0.10,d*0.2,'leaf'); } }
    else { B(0,th+(h-th)*0.45,0, w,(h-th)*0.9,d,'leaf'); }
  }else if(shape==='plant'){
    B(0,0.18,0, w*0.55,0.36,d*0.55,'furn','#8a5a3a');
    B(0,h*0.62,0, w,h*0.7,d,'leaf');
  }else if(shape==='sofa'){
    B(0,0.22,0, w,0.44,d,'fabric',col||'#5a6b8c');
    B(0,0.55,-d*0.36, w,0.62,d*0.28,'fabric',col||'#5a6b8c');
    for(const sx of[-1,1]) B(sx*(w/2-0.09),0.52,0, 0.18,0.5,d,'fabric',col||'#5a6b8c');
  }else if(shape==='bed'){
    B(0,0.18,0, w,0.36,d,'furn','#7a6a54');
    B(0,0.44,0, w*0.98,0.20,d*0.94,'fabric',col||'#e8e4dc');
    B(0,0.72,-d*0.44, w,0.85,0.10,'furn','#6a5a44');
  }else if(shape==='table'){
    B(0,h-0.04,0, w,0.08,d,'furn');
    for(const sx of[-1,1]) for(const sz of[-1,1])
      B(sx*(w/2-0.08),h*0.5,sz*(d/2-0.08), 0.07,h,0.07,'frame');
  }else if(shape==='chair'){
    B(0,0.44,0, w,0.07,d,'furn');
    B(0,0.68,-d*0.42, w,0.46,0.06,'furn');
    for(const sx of[-1,1]) for(const sz of[-1,1])
      B(sx*(w/2-0.05),0.22,sz*(d/2-0.05), 0.05,0.44,0.05,'frame');
  }else if(shape==='shelfobj'){
    for(let i=0;i<4;i++) B(0,0.15+i*(h-0.2)/4,0, w,0.05,d,'deck');
    for(const sx of[-1,1]) B(sx*(w/2-0.03),h*0.5,0, 0.05,h,d,'frame');
  }else if(shape==='pallet'){
    B(0,h*0.5,0, w,h,d,'pallet');
  }else if(shape==='panel'){
    B(0,o.height!=null?+o.height:1.35,0, w,h,Math.max(d,0.04),M,col);
  }else if(shape==='mat'){                        // a carpet or a prayer row lies on its floor
    B(0,o.height!=null?+o.height:h*0.5,0, w,h,d,M,col);
  }else if(shape==='stall'){                      // paint on the floor, never a block a car would stand on
    for(const [x,z,ex,ez] of stallLines(w,d,o.bays))B(x,0.01,z, ex,0.02,ez,'paint_zone',col||STALL_PAINT);
  }else if(shape==='ramp'){                       // a box whose top follows the climb (acs_compiler.wedge)
    const climb=rampClimb(o,h,baseY),{foot,rise}=climb,mesh=addBox(g,cx,foot+rise/2,cz,w,rise,d,M,tag,true,col),at=mesh?.geometry?.attributes?.position;
    if(at&&climb.way){for(let i=0;i<at.count;i++)if(at.getY(i)>0)at.setY(i,rampTop(climb,w,d,at.getX(i),at.getZ(i))-rise/2);
      mesh.geometry.computeVertexNormals();mesh.geometry.computeBoundingBox();mesh.geometry.computeBoundingSphere();}
  }else{
    B(0,h*0.5,0, w,h,d,M,col);                    // مجهول → صندوق محايد بأبعاده
  }
}
/* يبني كل عناصر الغرفة، مع التكرار (count/pitch) */
function buildObjects(group, room, fkey, baseY){
  const [rx,rz,rw,rd]=room.rect, nm=room.id||'room';
  acsCapList(acsList(room,'objects'),SCENE_LIMITS.max_objects_per_room,
             'OBJECTS_CAPPED','room.objects').forEach((o,i)=>{
    const kind=objKind(o);
    /* KI-26/F-46: كان ‎Math.min(+o.count||1,200)‎ — نفس المئتين، والقصّ مُحصى */
    const n=acsCount(o.count,1,SCENE_LIMITS.max_object_count,'object.count');
    const pitch=+o.pitch||1.2, dir=(o.dir==='z')?'z':'x';
    for(let k=0;k<n;k++){
      const ox=(o.form==='u_return'?o.x:(o.x!=null?+o.x:rw/2))+(dir==='x'?pitch*k:0);
      const oz=(o.form==='u_return'?o.z:(o.z!=null?+o.z:rd/2))+(dir==='z'?pitch*k:0);
      if(ox>rw+2||oz>rd+2) break;
      buildObject(group,o,kind,rx+ox,rz+oz,baseY+(+o.y||0),fkey,nm,i*1000+k);
    }
    if(!kind){ OBJ_UNKNOWN.push(o.name||o.kind||'?');
      /* KI-25/F-42: كان هذا السجلّ يُكتَب ولا يُقرأ في أي ملفّ منشور —
         نوعٌ لم يعرفه المترجم يُبنى صندوقاً عامّاً ولا يعلم به أحد. */
      acsBuildDefect('unknown_object','OBJECT_KIND_UNKNOWN',o.name||o.kind); }
  });
}

/* ==================================================================
   عناصر صناعية/لوجستية مضغوطة — سطر JSON واحد يولّد مئات القطع.
   هذا ما يسمح بتنفيذ طلب ضخم كاملاً بلا انقطاع مخرج النموذج.
   ================================================================== */
/* مستوى التفصيل: يوازن بين واقعية المشهد وسلاسة الحركة على الجهاز */
__ACS_SHARED.DETAIL=1.0;
const DQ=(v,min,max)=>Math.max(min,Math.min(Math.round(v*__ACS_SHARED.DETAIL),max));
const RACK_DEF={
  pallet:{depth:1.10, bay:2.70, h:8.0, levels:4, aisle:3.40},
  shelf: {depth:0.60, bay:1.20, h:2.40, levels:5, aisle:1.40},
  bin:   {depth:0.45, bay:0.90, h:2.10, levels:6, aisle:1.10},
  mezz:  {depth:1.20, bay:3.00, h:5.00, levels:2, aisle:2.50},
  flow:  {depth:1.20, bay:1.50, h:2.20, levels:4, aisle:1.60},
  cage:  {depth:1.00, bay:1.20, h:1.80, levels:1, aisle:1.20}
};
/* رفوف: صفوف متكرّرة بممرّات بينها */
function buildRacks(group, room, fkey, baseY, def){
  const [rx,rz,rw,rd]=room.rect, nm=room.id||'room';
  acsCapList(acsList(room,'racks'),SCENE_LIMITS.max_racks_per_room,
             'RACKS_CAPPED','room.racks').forEach((R,ri)=>{
    const K=RACK_DEF[R.kind]||RACK_DEF.pallet;
    const depth=+R.depth||K.depth, bay=+R.bay||K.bay, H=+R.h||K.h;
    /* KI-26/F-46: كان ‎Math.min(+R.levels||K.levels,10)‎ — الرقم ١٠ مدفوناً
       والقصّ صامتاً. القيمة نفسها الآن باسمها، والقصّ مُحصى. */
    const _lvGiven=Number(R.levels);
    if(R.levels!==undefined&&R.levels!==null&&R.levels!==''
       &&!(isFinite(_lvGiven)&&_lvGiven>=1))
      acsBuildDefect('rejected_field','LEVELS_NOT_A_COUNT','rack.levels');
    const lv=acsCount(_lvGiven||K.levels,1,SCENE_LIMITS.max_rack_levels,
                      'rack.levels'), aisle=+R.aisle||K.aisle;
    const dir=(R.dir==='z')?'z':'x';                 // اتجاه امتداد صف الرفّ
    /* عقد المحاذاة: الامتداد المتاح = امتداد الغرفة ناقص الإزاحة. أخذ
       الامتداد كاملاً بعد إزاحة موجبة كان يُخرج الصفّ خارج الغرفة بمقدار
       الإزاحة بالضبط — وهو سبب ظهور الرفوف خارج غلاف المبنى. */
    const _rb=__ACS_LATE.pqRackBlock([rx,rz,rw,rd],R).block;
    const bx=_rb.x, bz=_rb.z;
    const bw=_rb.w, bd=_rb.d;
    const runLen = dir==='x'? bw : bd;               // طول الصف
    const across = dir==='x'? bd : bw;               // العمق المتاح للصفوف
    const pitch  = depth+aisle;
    /* KI-26/F-46 — عدد الصفوف والخلجان: كلاهما قسمةٌ على مقاسٍ يقوده النموذج.
       ‎bay‎ أو ‎pitch‎ متناهيان في الصغر يُخرجان ملايين التكرارات، وسالبهما
       أو ‎NaN‎ يُخرجان مبنًى ناقصاً بلا خبر. القيمة العدديّة كما كانت
       (٤٠ و٦٠)، والفرق أنّ كل قصٍّ يُحصى وكل مُدخَل غير عدديّ يُعلَن. */
    const _rowsGiven=Number(R.rows);
    if(R.rows!==undefined&&R.rows!==null&&R.rows!==''
       &&!(isFinite(_rowsGiven)&&_rowsGiven>=1))
      acsBuildDefect('rejected_field','ROWS_NOT_A_COUNT','rack.rows');
    const rows=_rowsGiven
      ?acsCount(_rowsGiven,1,SCENE_LIMITS.max_rack_rows,'rack.rows')
      :acsFit(Math.floor((across+aisle)/pitch),SCENE_LIMITS.max_rack_rows,'rack.rows');
    const bays=acsFit(Math.floor(runLen/bay),SCENE_LIMITS.max_rack_bays,'rack.bays');
    const segs=Math.min(bays,DQ(8,2,SCENE_LIMITS.max_rack_segments));
    const posts=Math.min(bays+1,DQ(6,2,SCENE_LIMITS.max_rack_posts));
    const tint=normHex(R.color);
    for(let r=0;r<rows;r++){
      const off=r*pitch+depth/2;
      if(off-depth/2>across-0.05) break;
      const cA = dir==='x' ? (bz+off) : (bx+off);    // مركز الصف عبر الاتجاه
      const c0 = dir==='x' ? bx : bz;                // بداية الصف
      // ألواح كل مستوى
      for(let L=0;L<lv;L++){
        const y=baseY+0.12+(H-0.2)*(L/(lv));
        if(dir==='x') addBox(group,c0+runLen/2,y,cA,runLen,0.07,depth,'deck',
              `FURN|${fkey}|${nm}|rack${ri}r${r}L${L}`,false,tint);
        else addBox(group,cA,y,c0+runLen/2,depth,0.07,runLen,'deck',
              `FURN|${fkey}|${nm}|rack${ri}r${r}L${L}`,false,tint);
        // بضاعة/بالتات على المستوى
        const segL=runLen/segs;
        for(let s=0;s<segs;s++){
          if((s+r+L)%4===3) continue;                // فراغات واقعية
          const cu=c0+segL*(s+0.5), gh=Math.min((H-0.2)/lv-0.25,1.15);
          if(gh<0.2) continue;
          if(dir==='x') addBox(group,cu,y+0.05+gh/2,cA,segL*0.86,gh,depth*0.86,'goods',
                `FURN|${fkey}|${nm}|goods${ri}r${r}L${L}s${s}`,false);
          else addBox(group,cA,y+0.05+gh/2,cu,depth*0.86,gh,segL*0.86,'goods',
                `FURN|${fkey}|${nm}|goods${ri}r${r}L${L}s${s}`,false);
        }
      }
      // قوائم رأسية
      for(let p=0;p<posts;p++){
        const cu=c0+runLen*(p/(posts-1||1));
        for(const sgn of [-1,1]){
          const ca=cA+sgn*(depth/2-0.05);
          if(dir==='x') addBox(group,cu,baseY+H/2,ca,0.10,H,0.10,'steel',
                `FURN|${fkey}|${nm}|post${ri}r${r}p${p}`,true);
          else addBox(group,ca,baseY+H/2,cu,0.10,H,0.10,'steel',
                `FURN|${fkey}|${nm}|post${ri}r${r}p${p}`,true);
        }
      }
      // عارضة سفلية برتقالية (تمييز صناعي)
      if(dir==='x') addBox(group,c0+runLen/2,baseY+0.32,cA,runLen,0.10,depth*1.02,'beam',
            `FURN|${fkey}|${nm}|beam${ri}r${r}`,false);
      else addBox(group,cA,baseY+0.32,c0+runLen/2,depth*1.02,0.10,runLen,'beam',
            `FURN|${fkey}|${nm}|beam${ri}r${r}`,false);
    }
  });
}
/* ممرّات ودهانات أرضية + أسهم اتجاه + سيور ناقلة */
const LANE_MAT={forklift:'paint_lane',pedestrian:'paint_ped',amr:'paint_amr',robot:'paint_amr',
  one_way:'paint_lane',zone:'paint_zone',fire:'paint_fire',safety:'paint_fire'};
function buildLanes(group, room, fkey, baseY, def){
  const [rx,rz]=room.rect, nm=room.id||'room';
  acsCapList(acsList(room,'lanes'),SCENE_LIMITS.max_lanes_per_room,
             'LANES_CAPPED','room.lanes').forEach((L,li)=>{
    const kind=L.kind||'forklift';
    const x=rx+(+L.x||0), z=rz+(+L.z||0), w=+L.w||2.5, d=+L.d||2.5;
    const dir=(L.dir==='z')?'z':'x';
    const len=dir==='x'?w:d, wid=dir==='x'?d:w;
    if(kind==='conveyor'){ buildConveyor(group,x,z,w,d,dir,baseY,fkey,nm,li,L); return; }
    const tint=normHex(L.color);
    // بساط الدهان
    addBox(group,x+w/2,baseY+0.008,z+d/2,w,0.016,d,LANE_MAT[kind]||'paint_lane',
      `SAFETY|${fkey}|${nm}|lane${li}`,false,tint);
    // خطّان جانبيان (حدود الممر)
    if(kind==='pedestrian'||kind==='forklift'||kind==='one_way'){
      for(const sgn of [-1,1]){
        if(dir==='x') addBox(group,x+w/2,baseY+0.018,z+d/2+sgn*(d/2-0.06),w,0.012,0.12,'paint_ped',
              `SAFETY|${fkey}|${nm}|lane${li}edge`,false);
        else addBox(group,x+w/2+sgn*(w/2-0.06),baseY+0.018,z+d/2,0.12,0.012,d,'paint_ped',
              `SAFETY|${fkey}|${nm}|lane${li}edge`,false);
      }
    }
    // أسهم اتجاه الحركة
    if(L.arrow!==false&&kind!=='zone'){
      /* KI-26/F-46: كان ‎Math.min(Math.floor(len/6),20)‎ — نفس العشرين، لكن
         القصّ صار مُحصى: ممرٌّ بطول ٥٠٠ م يُطلب له ٨٣ سهماً ويُبنى له ٢٠. */
      const n=acsFit(Math.floor(len/6),SCENE_LIMITS.max_lane_arrows,'lane.arrows');
      const sign=(L.reverse?-1:1);
      for(let i=0;i<n;i++){
        const u=len*((i+0.5)/n);
        const cx=dir==='x'? x+u : x+w/2, cz=dir==='x'? z+d/2 : z+u;
        const a=Math.min(wid*0.28,0.55);
        for(const s of [-1,1]){
          const rot=(dir==='x'? (s*sign*Math.PI/4) : (Math.PI/2 + s*sign*Math.PI/4));
          // the two bars meet at the tip: crossed at their middles they drew an X, not an arrow
          const side=s*a*0.8*Math.SQRT1_2;
          addBox(group,dir==='x'?cx:cx-side,baseY+0.024,dir==='x'?cz+side:cz,a*1.6,0.012,0.13,'paint_ped',
            `SAFETY|${fkey}|${nm}|arrow${li}_${i}`,false,null,rot);
        }
      }
    }
  });
}
function buildConveyor(group,x,z,w,d,dir,baseY,fkey,nm,li,L){
  const h=+L.h||0.85, len=dir==='x'?w:d, wid=dir==='x'?d:w;
  const cx=x+w/2, cz=z+d/2;
  addBox(group,cx,baseY+h,cz,w,0.10,d,'belt',`FURN|${fkey}|${nm}|conv${li}`,true);
  for(const sgn of [-1,1]){                     // حواجز أمان جانبية
    if(dir==='x') addBox(group,cx,baseY+h+0.16,cz+sgn*(d/2-0.03),w,0.22,0.06,'guard',
          `SAFETY|${fkey}|${nm}|convrail${li}`,false);
    else addBox(group,cx+sgn*(w/2-0.03),baseY+h+0.16,cz,0.06,0.22,d,'guard',
          `SAFETY|${fkey}|${nm}|convrail${li}`,false);
  }
  const legs=Math.max(2,acsFit(Math.floor(len/2.5),
                               SCENE_LIMITS.max_conveyor_parts,'conveyor.legs'));
  for(let i=0;i<legs;i++){
    const u=len*(i/(legs-1||1));
    const lx=dir==='x'? x+u : cx, lz=dir==='x'? cz : z+u;
    addBox(group,lx,baseY+h/2,lz,0.09,h,0.09,'frame',`FURN|${fkey}|${nm}|convleg${li}_${i}`,false);
  }
  /* نقاط إيقاف الطوارئ كل ~12م.
     KI-26/F-46 — هذا السطر كان الوحيد في المترجم بلا حدٍّ علويّ إطلاقاً:
       ‎const es=Math.max(1,Math.floor(len/12));‎
     الأرجل فوقه محصورة بأربعة وعشرين، وهو مفتوح. فسيرٌ واحد في قاعة بطول
     ٢٤٠٠ م — أو عنصرُ lane واحد بـ‎w‎ ضخمة قادمة من نموذج مولَّد — يُنتج
     مئتَي نقطة إيقاف من سطر JSON واحد، وكلّها تُعدّ في «عدد العناصر» المعروض.
     الآن: نفس حدّ الأرجل باسمه، وما زاد يُحصى ويُعلَن. */
  const es=acsFit(Math.floor(len/12),SCENE_LIMITS.max_conveyor_parts,
                  'conveyor.estop');
  for(let i=0;i<es;i++){
    const u=len*((i+0.5)/es);
    const ex2=dir==='x'? x+u : cx+wid/2, ez2=dir==='x'? cz+wid/2 : z+u;
    addBox(group,ex2,baseY+1.05,ez2,0.16,0.16,0.08,'safety',`SAFETY|${fkey}|${nm}|estop${li}_${i}`,false);
  }
}
/* محطات عمل متكرّرة (تغليف/فحص/ملصقات/فرز) */
const STA_DEF={pack:{w:1.8,d:0.9,h:0.9,pitch:2.6,screen:true,printer:true},
  inspect:{w:1.6,d:0.9,h:0.9,pitch:2.4,screen:true,printer:false},
  label:{w:1.2,d:0.8,h:0.9,pitch:1.8,screen:true,printer:true},
  qa:{w:1.4,d:0.9,h:0.9,pitch:2.2,screen:true,printer:false},
  sort:{w:2.2,d:1.0,h:0.85,pitch:3.0,screen:false,printer:false},
  void:{w:1.2,d:1.0,h:1.3,pitch:2.0,screen:false,printer:false},
  desk:{w:1.5,d:0.75,h:0.75,pitch:2.0,screen:true,printer:false},
  charger:{w:0.7,d:0.5,h:0.5,pitch:1.2,screen:false,printer:false},
  locker:{w:0.9,d:0.5,h:1.9,pitch:0.95,screen:false,printer:false},
  wrap:{w:1.6,d:1.6,h:2.0,pitch:3.0,screen:false,printer:false}};
function buildStations(group, room, fkey, baseY, def){
  const [rx,rz,rw,rd]=room.rect, nm=room.id||'room';
  acsList(room,'stations').forEach((S,si)=>{
    const K=STA_DEF[S.kind]||STA_DEF.pack;
    const w=+S.w||K.w, d=+S.d||K.d, h=+S.h||K.h, pitch=+S.pitch||K.pitch;
    const dir=(S.dir==='z')?'z':'x';
    /* KI-26/F-46: كان ‎Math.min(+S.count||1,60)‎ — نفس الستّين، والقصّ مُحصى */
    const n=acsCount(S.count,1,SCENE_LIMITS.max_stations_per_room,'station.count');
    const x0=rx+acsPlace(S.x,0.6), z0=rz+acsPlace(S.z,0.6);
    const tint=normHex(S.color);
    for(let i=0;i<n;i++){
      const cx=dir==='x'? x0+pitch*i+w/2 : x0+w/2;
      const cz=dir==='x'? z0+d/2 : z0+pitch*i+d/2;
      if(cx>rx+rw+0.2||cz>rz+rd+0.2) break;
      addBox(group,cx,baseY+h-0.04,cz,w,0.08,d,'counter',`FURN|${fkey}|${nm}|st${si}_${i}`,true,tint);
      for(const sx of [-1,1]) for(const sz of [-1,1])
        addBox(group,cx+sx*(w/2-0.08),baseY+h/2,cz+sz*(d/2-0.08),0.07,h,0.07,'frame',
          `FURN|${fkey}|${nm}|stleg${si}_${i}`,false);
      if(K.screen) addBox(group,cx,baseY+h+0.28,cz-d/2+0.1,0.52,0.34,0.04,'screen',
          `ELEC|${fkey}|${nm}|stscr${si}_${i}`,false);
      if(K.printer) addBox(group,cx+w/2-0.22,baseY+h+0.11,cz,0.3,0.18,0.28,'frame',
          `ELEC|${fkey}|${nm}|stprn${si}_${i}`,false);
      if(S.kind==='void') addBox(group,cx,baseY+h+0.3,cz,w*0.8,0.55,d*0.8,'goods',
          `FURN|${fkey}|${nm}|stvoid${si}_${i}`,false);
      if(S.kind==='charger') addBox(group,cx,baseY+0.1,cz+d/2+0.35,0.55,0.2,0.55,'robot',
          `FURN|${fkey}|${nm}|strobot${si}_${i}`,false);
    }
  });
}
/* أرصفة التحميل: باب منزلق + لوح تسوية + مصدّات */
function buildDocks(group, room, fkey, baseY, def){
  const rect=room.rect, nm=room.id||'room';
  acsList(room,'docks').forEach((D,di)=>{
    /* KI-26/F-46: كان ‎Math.min(+D.count||1,24)‎ هنا وفي dockOpenings معاً —
       ولا بدّ أن يبقيا متطابقين وإلّا بُني جدارٌ مصمت مكان بابِ رصيف. */
    const n=acsCount(D.count,1,SCENE_LIMITS.max_docks_per_room,'dock.count');
    const pitch=+D.pitch||(( +D.width||3.0)+1.8);
    for(let i=0;i<n;i++){
      const off=acsPlace(D.offset,3)+pitch*i, wd=+D.width||3.0, dh=+D.height||4.0;
      const e=normEdge(D.edge);
      const [axis,fixed]=edgeGeom(e,rect);
      const uc=openU(e,rect,off);
      const outw=(e==='N'||e==='W')?-1:1;
      if(axis==='x'){
        addBox(group,uc,baseY+dh/2,fixed,wd,dh,0.10,'dockdoor',`DOOR|${fkey}|${nm}|dock${di}_${i}`,true);
        addBox(group,uc,baseY+0.06,fixed+outw*0.9,wd,0.12,1.7,'frame',`FLOOR|${fkey}|${nm}|leveler${di}_${i}`,false);
        for(const s of [-1,1]) addBox(group,uc+s*(wd/2+0.12),baseY+0.55,fixed+outw*0.12,0.22,0.5,0.3,'bumper',
              `SAFETY|${fkey}|${nm}|bump${di}_${i}`,false);
      }else{
        addBox(group,fixed,baseY+dh/2,uc,0.10,dh,wd,'dockdoor',`DOOR|${fkey}|${nm}|dock${di}_${i}`,true);
        addBox(group,fixed+outw*0.9,baseY+0.06,uc,1.7,0.12,wd,'frame',`FLOOR|${fkey}|${nm}|leveler${di}_${i}`,false);
        for(const s of [-1,1]) addBox(group,fixed+outw*0.12,baseY+0.55,uc+s*(wd/2+0.12),0.3,0.5,0.22,'bumper',
              `SAFETY|${fkey}|${nm}|bump${di}_${i}`,false);
      }
    }
  });
}
/* فتحات الأرصفة تُحسَب ضمن فتحات الجدار حتى لا يُبنى جدار مصمت مكانها */
function dockOpenings(room){
  const out={N:[],S:[],E:[],W:[]};
  acsList(room,'docks').forEach(D=>{
    const n=acsCount(D.count,1,SCENE_LIMITS.max_docks_per_room,'dock.count');
    const wd=+D.width||3.0, dh=+D.height||4.0, pitch=+D.pitch||(wd+1.8), e=normEdge(D.edge);
    for(let i=0;i<n;i++) out[e].push([openU(e,room.rect,acsPlace(D.offset,3)+pitch*i),wd,0,dh]);
  });
  return out;
}

const ADMIN_ROLES={office:1,admin:1,it:1,staff:1,maintenance:1,meeting:1};
/* يقصّ مستطيلات الفراغ من بلاطة مستطيلة بشرائح محاذية للمحاور — لا CSG ولا
   تقريب: كل شريحة صلبة فعلاً، وما تحت النواة يبقى مفتوحاً. */
/* ══════════ KI-26/F-46 · قصّ البلاطة: من المكعّب إلى المربّع ═══════════════
   ما كان خطأً قبل هذه النسخة: الشكل كان صحيحاً وزمنه مكعّباً في عدد النوى V.
   ‎xs‎ و‎zs‎ يحملان ~2V+2 قيمة قصٍّ لكلٍّ، فعدد الخلايا ~4V²، و‎hs.some(…)‎
   داخل الحلقة المزدوجة يمسح النوى كلّها لكل خليّة — أي ~4V³ مقارنة.
   القياس على مستوى ١٢٠×٨٠ م (أفضل خمس محاولات، مللي ثانية):
       V=  1 →  0.009 |  V= 64 →   2.547
       V=  8 →  0.093 |  V=128 →  17.540
       V= 16 →  0.076 |  V=256 → 141.038
       V= 32 →  0.378 |  V=512 → 919.064
   كل مضاعفة لـV تضرب الزمن بثمانية تقريباً: ٢٥٦ نواة تُجمّد اللسان ثُمن ثانية
   **لكل دور**، و٥١٢ تقارب الثانية. ولا حدّ على V أصلاً، فالمُدخَل يقرّر.

   الإصلاح، ولماذا لا يغيّر بكسلاً واحداً:
     ١ · ‎max_cores_per_level‎ يقصّ عدد النوى ويُحصي ما قُصّ (SLAB_CORES_CAPPED)
         بدل أن يُبتلَع في زمنٍ لا ينتهي.
     ٢ · لكل شريط ‎z‎ تُجمَع النوى الفاعلة فيه مرّة واحدة (O(V))، ثم يُعلَّم
         مدى كل نواة على محور ‎x‎ بمصفوفة فروق ومسحٍ ثنائيّ (O(log X) للنواة،
         و O(X) للشريط) بدل مسح النوى لكل خليّة. الزمن يصير ~O(V² log V).
     ٣ · **المقارنات نفسها حرفياً**: ‎cx>h[0] && cx<h[2]‎ و‎cz>h[1] && cz<h[3]‎
         على منتصفاتٍ محسوبةٍ بالتعبير نفسه ‎(a+b)/2‎، وترتيب الحلقتين نفسه،
         وبناء المقاطع نفسه. لا حساب عائم جديد ولا تقريب — فالمخرج مطابق
         بايتاً ببايت لأي مجموعة نوى عند الحدّ أو دونه، وذلك مقفولٌ باختبار
         مقارنة ضدّ الخوارزمية القديمة نفسها (tests/remediation/test_scene_limits.js).
   ═══════════════════════════════════════════════════════════════════════ */
function slabStrips(x0,z0,W,D,holes){
  const cut=(lo,hi,vals)=>{ const s=new Set([lo,hi]);
    vals.forEach(v=>{ if(v>lo+1e-6&&v<hi-1e-6) s.add(v); });
    return Array.from(s).sort((a,b)=>a-b); };
  let src=Array.isArray(holes)?holes:[];
  if(src.length>SCENE_LIMITS.max_cores_per_level){
    acsBuildDefect('complexity_degraded','SLAB_CORES_CAPPED','level.cores');
    src=src.slice(0,SCENE_LIMITS.max_cores_per_level);
  }
  const hs=src.map(h=>[Math.max(x0,h[0]),Math.max(z0,h[1]),
    Math.min(x0+W,h[0]+h[2]),Math.min(z0+D,h[1]+h[3])]).filter(h=>h[2]>h[0]+1e-6&&h[3]>h[1]+1e-6);
  if(!hs.length) return [[x0,z0,W,D]];
  const xs=cut(x0,x0+W,hs.flatMap(h=>[h[0],h[2]]));
  const zs=cut(z0,z0+D,hs.flatMap(h=>[h[1],h[3]]));
  const nx=xs.length-1;                       // عدد خلايا المحور x
  /* منتصفات المحور x مرّة واحدة للبلاطة كلّها — تعبيرها هو تعبير النسخة
     السابقة نفسه، فلا فرق في آخر بتّ من العدد العائم. */
  const mx=new Array(nx);
  for(let j=0;j<nx;j++) mx[j]=(xs[j]+xs[j+1])/2;
  /* أوّل خليّة منتصفها ‎> v‎ (أو ‎>= v‎) — بحث ثنائي على مصفوفة متزايدة تماماً */
  const firstGt=v=>{ let lo=0,hi=nx;
    while(lo<hi){ const m=(lo+hi)>>1; if(mx[m]>v) hi=m; else lo=m+1; } return lo; };
  const firstGe=v=>{ let lo=0,hi=nx;
    while(lo<hi){ const m=(lo+hi)>>1; if(mx[m]>=v) hi=m; else lo=m+1; } return lo; };
  const diff=new Int32Array(nx+1);
  const out=[];
  for(let i=0;i+1<zs.length;i++){
    const cz=(zs[i]+zs[i+1])/2;
    diff.fill(0);
    for(let k=0;k<hs.length;k++){
      const h=hs[k];
      if(!(cz>h[1]&&cz<h[3])) continue;       // نفس شرط النسخة السابقة حرفياً
      const a=firstGt(h[0]), b=firstGe(h[2]); // {j : mx[j]>h[0] && mx[j]<h[2]}
      if(b>a){ diff[a]++; diff[b]--; }
    }
    let cover=0, run=null;
    for(let j=0;j<nx;j++){
      cover+=diff[j];
      const solid=(cover===0);
      if(solid){ if(run) run[1]=xs[j+1]; else run=[xs[j],xs[j+1]]; }
      else if(run){ out.push([run[0],zs[i],run[1]-run[0],zs[i+1]-zs[i]]); run=null; }
    }
    if(run) out.push([run[0],zs[i],run[1]-run[0],zs[i+1]-zs[i]]);
  }
  /* حدٌّ خلفيّ: عند احترام حدّ النوى لا يمكن بلوغه نظرياً — بلوغُه يعني أن
     الحدّ نفسه اختُرق، فيُقصّ المخرج ويُعلَن بدل أن يمرّ آلافُ الشرائح. */
  if(out.length>SCENE_LIMITS.max_slab_strips_per_level){
    acsBuildDefect('complexity_degraded','SLAB_STRIPS_CAPPED','level.slab');
    return out.slice(0,SCENE_LIMITS.max_slab_strips_per_level);
  }
  return out;
}
/* Rendering address only: preserve the compiler's existing fallback and never
   write an inferred index into the authoritative model. Diagnostics uses this
   same resolver so an absent index cannot turn F0/F1 into Fundefined. */
function acsRenderLevel(lvl, position){
  const raw=(lvl&&typeof lvl==='object')?lvl:{};
  const candidate=Number(raw.index);
  const derived=!(typeof raw.index==='number'&&isFinite(candidate)&&candidate===Math.floor(candidate));
  return {raw:raw,index:derived?position:candidate,derived:derived};
}

function compile(data){
  // Explicit flights are validated before allocating/replacing scene geometry.
  // A stale connection must fail closed, not fall into ARCH's legacy fallback.
  const physicalStairs=hasStairForms(data)?stairConnections(data):[];
  OBJ_UNKNOWN=[]; acsBuildDefectsReset();
  const grp=new THREE.Group(); grp.name='BUILDING';
  const site=data.site||{w:30,d:25};
  const bt=String(((data.meta||{}).type)||'residential').toLowerCase();
  const industrial=/warehouse|industrial|factory|logistic/.test(bt);
  const def={site,wall_h:data.wall_h||3.0,wall_t:data.wall_t||0.15,industrial:industrial};
  const fh=data.floor_height||(def.wall_h+0.2);
  /* البلاطة تُقرأ من المصرِّف المعماري: نفس مصدر الحقيقة الذي تقرأه العلاقات
     والمسافات، وفراغات النوى تُقصّ منها فعلاً. */
  let ARCH=null;
  /* KI-26/F-46 — الصمت الأخطر في هذا الملفّ كان هنا:
       try{ ARCH=… }catch(e){ ARCH=null; }
     ‎ARCH‎ هو مصدر فراغات النوى (‎ARCH.voids‎) التي تُقصّ من بلاطة كل دور.
     ‎ARCH=null‎ يجعل ‎holes‎ مصفوفةً فارغة لكل مستوى، فتُبنى البلاطات **صمّاء
     فوق مناور المصاعد والدرج** — يختفي كل فراغ رأسي في المبنى، والمشهد يبدو
     سليماً تماماً، والعدّاد يقول «تم التوليد ✓». عطلٌ صامت كامل من سطر واحد.
     الآن: سقوط التخصّص يُحصى، وضياعُ الفراغات يُحصى معه بسببٍ خاصّ به،
     وطبقةُ الربط لا تعلن عرضاً كاملاً بعده. */
  try{ ARCH=__ACS_LATE.compileArchitecture(data,'bld_0',null,0); }
  catch(e){ ARCH=null;
    acsBuildDefect('specialization_failed','ARCH_COMPILE_FAILED','ARCH');
    acsBuildDefect('complexity_degraded','SLAB_VOIDS_LOST','ARCH'); }
  /* KI-25/F-42 — رقم الدور مشتقّ لا مُفترَض.
     كان: ‎const baseY=lvl.index*fh; const fkey='F'+lvl.index;‎ بلا فحص. عقد
     النموذج يوجب `index` صحيحاً، لكن العارض يقرأ نماذج من مصادر لا يحكمها
     عقد الخادم (استيراد JSON، DXF، نموذج محفوظ من نسخة أقدم) — وقد قرأ فعلاً
     نموذجاً من خادمنا نفسه بعد أن ضاق توجيه البيان في KI-24. النتيجة كانت
     ‎undefined × 4 = NaN‎ لكل دور و‎'Fundefined'‎ مفتاحاً واحداً للأدوار
     كلّها: ألفا شبكة تُبنى عند إحداثيّة غير معرَّفة، والعدّاد يقول «تمّ».
     الآن: رقم صحيح موجود يُحترَم، وغيابه يُشتقّ من ترتيب المصفوفة ويُحصى. */
  /* KI-26/F-46: عدد المستويات يقوده النموذج ولم يكن له حدّ — مصفوفةٌ فيها
     مئة ألف مستوى كانت تُبنى كلّها. ما زاد يُقصّ ويُحصى، ولا يُسقَط بصمت. */
  const _levels=acsCapList(data.levels,
      SCENE_LIMITS.max_levels,'LEVELS_CAPPED','model.levels').map((lvl,i)=>{
    const resolved=acsRenderLevel(lvl,i);
    if(resolved.derived){
      acsBuildDefect('derived_level_index','LEVEL_INDEX_MISSING',
                     String(resolved.raw.id||('#'+i)));
    }
    return resolved;
  });
  /* The storey directly below each level (by elevation), for its bays' cover (shapePlates).
     A room with bays or chamfers (room-shape.mjs hasShape, inline as in buildRoom: a plan
     without them never reaches room-shape.mjs here). */
  const shaped=Object.values(data.floors||{}).some(f=>f&&Array.isArray(f.rooms)&&f.rooms.some(r=>!!r&&typeof r==='object'
    &&['bays','chamfers'].some(k=>r[k]!=null&&!(Array.isArray(r[k])&&r[k].length===0))));
  const rows=_levels.map(({raw,index})=>{const rooms=((data.floors||{})[raw.template]||{}).rooms;
    return {level:raw,index,at:Number.isFinite(raw.elevation)?raw.elevation:index*fh,rooms:Array.isArray(rooms)?rooms:[]};});
  const slabT=SG.slabThickness(data),tops=rows.map(row=>SG.wallHeights(data,rows,row)),belowOf=new Map(),plated=row=>[...new Set(SG.plated(data,rows,row).map(([r])=>r))];
  if(shaped){
    let low=null;   // a lower roof is no storey
    for(const row of rows.slice().sort((a,b)=>a.at-b.at)){if(low)belowOf.set(row,plated(low));if(row.level.kind!=='roof')low=row;}
  }
  _levels.forEach((_lv,n)=>{
    const lvl=_lv.raw, li=_lv.index, row=rows[n], plate=SG.plate(data,rows,row);
    const fdef=(data.floors||{})[lvl.template]||{}; const baseY=Number.isFinite(lvl.elevation)?lvl.elevation:li*fh; const fkey='F'+li;
    const holes=(ARCH?ARCH.voids.filter(v=>v.level_index===li).map(v=>v.rect):[]).concat(plate.holes);
    /* PHASE10_FOOTPRINT_PLATE (KI-3 / F-07) — كان اللوح يُبنى على مستطيل
       الموقع كاملاً (المُدخَل السابق: صفر، صفر، عرض الموقع، عمق الموقع)
       تحت الاصطلاح السابق PHASE1_SITE_WIDE_PLATE المثبَّت بخطّ أساس المرحلة 4،
       فيمتدّ لوح كل دور على الموقع كلّه ويبدو فوق مبنًى أصغر من قطعة الأرض
       صفيحةً طائرة معلَّقة بلا شيء تحت حوافّها. صار الامتداد اتحاد بصمات غرف
       الدور نفسه، محسوباً بعقد الامتداد الوحيد pqPlateRect (توأمه في بايثون
       acs_pbr.plate_rect) — لا حاسب امتداد ثانٍ — والموقع بديلٌ أخير معلَن
       (SITE_FALLBACK) حين لا يصرّح الدور بغرفة. مستوى الموقع العرضي يبقى
       منفصلاً وبمقاس الموقع (ensureGround). التغيير عرضيّ بحت: لا مستطيل غرفة
       ولا مساحة ولا كمية ولا بصمة نموذج يتغيّر به. السياسة وسابقتها وسببها
       معلَنة في acs_pbr.PLATE_POLICY / PQ_PLATE_POLICY. */
    const _pp=__ACS_LATE.pqPlateRect(plate.rects,[0,0,site.w,site.d]);
    const _pr=(_pp&&_pp.valid&&Array.isArray(_pp.rect))?_pp.rect:[0,0,site.w,site.d];
    /* Bays and chamfers: the plate follows the rooms' outlines (none: no change). */
    const _shape=shaped?shapePlates(row.rooms,plated(row),SG.plateOutset(data),belowOf.get(row)):null;
    (_pp.rectangles||[_pr]).flatMap(r=>slabStrips(r[0],r[1],r[2],r[3],_shape?holes.concat(_shape.holes):holes)).forEach((s,k)=>
      addBox(grp,s[0]+s[2]/2,baseY-slabT/2,s[1]+s[3]/2,s[2],slabT,s[3],'floor',
             `FLOOR|${fkey}|slab|${k}`,true));
    if(_shape)_shape.pieces.forEach((p,k)=>addPrism(grp,p,baseY-slabT,baseY,'floor',`FLOOR|${fkey}|slab|shape_${k}`,true));
    const rooms=acsCapList(fdef.rooms,SCENE_LIMITS.max_rooms_per_level,'ROOMS_CAPPED','level.rooms');
    def.beside=neighbourOpenings(rooms);
    const ceilingHoles=physicalStairs.filter(c=>c.source_level_index===li).map(c=>c.opening);
    const doorPairs=data.meta?.acs_apartment?.schema==='acs.local-apartment/1'?apartmentDoorPairs(rooms):null;
    const host=industrial?rooms.find(r=>r?.id==='envelope'):null;
    // The studio reads a saved warehouse as the plan does. Local samples already own their shell.
    const outline=industrial&&!host&&!shaped&&lvl.kind!=='roof'&&globalThis.ACS?.guest?warehouseEnvelope(rooms):null;
    if(outline)for(const [r,runs]of upperWalls(lvl,rows,(r,at)=>tops[rows.indexOf(at)].get(r)))outline.set(r,(outline.get(r)||[]).concat(runs));
    const shapeOthers=shaped?rooms.filter(r=>r&&typeof r==='object'&&!openAir(r)):null;
    rooms.forEach(r=>buildRoom(grp,r,fkey,baseY,{...def,holes,tops:tops[n],ceilingHoles,doorPairs,outline: outline?.get(r),
      ...(shapeOthers?{shapeOthers}:{})}));
  });
  /* طبقة العرض الإنشائي — منفصلة ومخفيّة افتراضياً. أبعادها قد تكون احتياط عرض،
     ولذلك يحمل كل جسم مصدر هندسته صراحةً في userData ولا يُصدَّر كحقيقة إنشائية. */
  try{
    const ST=__ACS_LATE.compileStructure(data,'bld_0',null,0,ARCH);
    __ACS_LATE.structRenderItems(ST).forEach(it=>{
      if(it.kind==='GRID_LINE'||!(it.ex>0&&it.ey>0&&it.ez>0)) return;
      const m=addBox(grp,it.cx,it.cy,it.cz,it.ex,it.ey,it.ez,'frame',it.name,false,
                     STRUCT_KIND_COLOR[it.kind]||'#64748b',it.rot_y||0);
      if(m){ m.visible=false;
        m.userData.struct={id:it.id,kind:it.kind,geometry_source:it.geometry_source,
          element_source:it.element_source,material_ref:it.material_ref}; } });
  }catch(e){
    /* غياب بيانات إنشائية لا يمنع العرض المعماري إطلاقاً — لكنّه لم يعد
       صامتاً: KI-26/F-46 جعل سقوط الطبقة كلّها مُحصى برمز سببه. */
    acsBuildDefect('specialization_failed','STRUCT_COMPILE_FAILED','STRUCT'); }
  /* طبقات عرض MEP — منفصلة لكل تخصّص ومخفيّة افتراضياً. كثير من الأبعاد هنا
     احتياط عرض، ولذلك يحمل كل جسم مصدر هندسته صراحةً ولا يُصدَّر كقيمة هندسية. */
  try{
    const MP=__ACS_LATE.compileMep(data,'bld_0',null,0,ARCH,null,true);
    __ACS_LATE.mepRenderItems(MP).forEach(it=>{
      if(!(it.ex>0&&it.ey>0&&it.ez>0)) return;
      const disc=(it.kind==='RISER')?'RISER':it.discipline;
      const m=addBox(grp,it.cx,it.cy,it.cz,it.ex,it.ey,it.ez,'frame',it.name,false,
                     MEP_DISC_COLOR[disc]||'#94a3b8',it.rot_y||0);
      if(m){ m.visible=false;
        m.userData.mep={id:it.id,kind:it.kind,discipline:it.discipline,
          geometry_source:it.geometry_source,element_source:it.element_source,
          terminal_type:it.terminal_type||null,adapted:it.adapted===true}; } });
  }catch(e){
    /* غياب بيانات MEP لا يمنع العرض المعماري ولا الإنشائي — ويُحصى (KI-26/F-46) */
    acsBuildDefect('specialization_failed','MEP_COMPILE_FAILED','MEP'); }
  /* طبقات عرض الحريق وسلامة الأرواح — مخفيّة افتراضياً. ما رسمته طبقة MEP
     يبقى لها: العنصر المُشار إليه هنا يُوسم referenced ولا يُرسم مرّة ثانية. */
  try{
    const FL=__ACS_LATE.compileFls(data,'bld_0',null,0,ARCH,null,null);
    __ACS_LATE.flsRenderItems(FL).forEach(it=>{
      if(it.render_mode!=='emitted') return;          // لا تكرار لهندسة MEP
      if(!(it.ex>0&&it.ey>0&&it.ez>0)) return;
      const m=addBox(grp,it.cx,it.cy,it.cz,it.ex,it.ey,it.ez,'frame',it.name,false,
                     FLS_LAYER_COLOR[it.layer]||'#9ca3af',0);
      if(m){ m.visible=false;
        m.userData.fls={id:it.id,kind:it.kind,device_type:it.device_type,
          category:it.category,layer:it.layer,render_mode:it.render_mode,
          geometry_source:it.geometry_source,element_source:it.element_source}; } });
  }catch(e){
    /* غياب بيانات الحريق لا يمنع أي عرض آخر — ويُحصى (KI-26/F-46) */
    acsBuildDefect('specialization_failed','FLS_COMPILE_FAILED','FLS'); }
  return grp;
}

/* ========================= محلّل الوصف العربي (best-effort) ========================= */
const AR_NUM={'صفر':0,'واحد':1,'واحدة':1,'اثنين':2,'اثنان':2,'اثنتين':2,'ثلاث':3,'ثلاثة':3,'اربع':4,'أربع':4,'اربعة':4,'أربعة':4,
  'خمس':5,'خمسة':5,'ست':6,'ستة':6,'سبع':7,'سبعة':7,'ثمان':8,'ثمانية':8,'ثماني':8,'تسع':9,'تسعة':9,'عشر':10,'عشرة':10};
function normDigits(s){return s
  .replace(/[٠-٩]/g,d=>String(d.charCodeAt(0)-0x0660))
  .replace(/[۰-۹]/g,d=>String(d.charCodeAt(0)-0x06F0))
  .replace(/٫/g,'.').replace(/٬/g,'');}
const ROOM_KW=['مجلس','صالة','صاله','صالون','مطبخ','نوم','حمام','دورة','مدخل','فوييه','فوية','مالبس','ملابس',
  'خادمة','غسيل','بلكونة','بلكونه','مكتب','مكتبة','غرفة','مخزن','لوبي','استقبال','استوديو','مصلى','حارس','ممر'];
function stripBidi(s){return s.replace(/[‎‏‪-‮⁦-⁩ـ]/g,'');}
function hasRoomKW(s){return ROOM_KW.some(k=>s.includes(k));}
function cleanName(s){return stripBidi(s).replace(/\d+(\.\d+)?\s*م²?/g,' ')
  .replace(/[()\[\]:،؛\/\-–—|]/g,' ').replace(/\s+/g,' ').trim();}
function detectMeta(text){const t=stripBidi(normDigits(text)); let W=null,D=null,nF=null,m;
  if((m=t.match(/واجهة\s*(\d+(?:\.\d+)?)/)))W=parseFloat(m[1]);
  if((m=t.match(/عمق\s*(\d+(?:\.\d+)?)/)))D=parseFloat(m[1]);
  if((m=t.match(/(\d+)[\s+]*أدوار?\s*متكرر/)))nF=parseInt(m[1]);
  return {W,D,nF};}
function countNear(block,kw){
  // يبحث عن رقم (رقم أو كلمة عربية) قبل/بعد الكلمة المفتاحية، وإلا 1
  const re=new RegExp('([\\u0600-\\u06ff]+|\\d+)\\s+'+kw+'|'+kw+'\\s*(\\d+)?','g');
  let m,total=0,found=false;
  while((m=re.exec(block))){found=true;
    let n=1; const pre=m[1],post=m[2];
    if(post&&/\d+/.test(post))n=parseInt(post);
    else if(pre){ if(/\d+/.test(pre))n=parseInt(pre); else if(AR_NUM[pre]!=null)n=AR_NUM[pre]; }
    total+=n;
  }
  return found?Math.max(total,1):0;
}
function parseDescription(text, siteW, siteD, nFloors){
  // With an explicit removal preference the caller may use all 64 occupied levels.
  // Otherwise localGeneratedModel reserves one physical level for the roof.
  if(!Number.isInteger(nFloors)||nFloors<0||nFloors+1>SCENE_LIMITS.max_levels)
    throw new Error('LOCAL_LEVEL_LIMIT_EXCEEDED');
  text=normDigits(text);
  const lines=text.split(/\n|،/).map(s=>s.trim()).filter(Boolean);
  const dim=/(\d+(?:\.\d+)?)\s*[×xX*]\s*(\d+(?:\.\d+)?)/;
  const rooms=[];
  for(const ln of lines){
    const dm=ln.match(dim); if(!dm) continue;
    const w=parseFloat(dm[1]), d=parseFloat(dm[2]);
    if(!(w>=0.8&&w<=15&&d>=0.8&&d<=15)) continue;   // مقاسات غرف بالأمتار فقط (تستبعد سم والأرض)
    const before=cleanName(ln.slice(0,dm.index));
    const after=cleanName(ln.slice(dm.index+dm[0].length));
    let name = hasRoomKW(after)?after : hasRoomKW(before)?before : '';
    if(!name) continue;                             // لازم اسم غرفة معروف (يستبعد الأعمدة/الأبواب/المواقف)
    name=name.split(/\s+/).slice(0,5).join(' ');
    let id=name.replace(/\s+/g,'_').slice(0,22)||('r'+(rooms.length+1));
    if(rooms.some(r=>r.id===id)) continue;          // تفادي التكرار من جدول المساحات
    rooms.push({id,name,w,d,block:stripBidi(ln)});
  }
  const clean=rooms;
  // تخطيط تلقائي (shelf packing) داخل الأرض
  const margin=1, gap=0.4; let cx=margin, rowZ=margin, rowMaxD=0;
  clean.forEach(r=>{
    if(cx+r.w>siteW-margin){ cx=margin; rowZ+=rowMaxD+gap; rowMaxD=0; }
    r.rect=[cx,rowZ,r.w,r.d]; cx+=r.w+gap; rowMaxD=Math.max(rowMaxD,r.d);
    // أبواب/نوافذ/نقاط من النص
    r.doors=[{edge:'N',offset:r.w/2,width:/بلوط|خشب|مصفح/.test(r.block)?1.0:0.9,height:2.1,
              material:/زجاج/.test(r.block)?'glass':'wood'}];
    r.windows=[]; if(/نافذة|نوافذ|شباك/.test(r.block)){const wm=r.block.match(dim);
      r.windows.push({edge:'S',offset:r.d/2>0?r.w/2:1,width:Math.min(r.w-1,/(\d+(?:\.\d+)?)\s*متر/.test(r.block)?parseFloat(RegExp.$1):2),sill:0.9,height:1.6});}
    r.points=[]; r.furniture=[];
    /* KI-26/F-46: ‎n‎ هنا مشتقّ من رقمٍ يذكره نصّ عربي حرّ («٩٩٩٩٩ فيشة»)،
       فيجب أن يبقى محصوراً باسمٍ معلَن لا بأمنية. */
    const put=(type,n,spread)=>{
      n=acsFit(n,SCENE_LIMITS.max_text_repeats,'text.points');
      for(let i=0;i<n;i++){const fx=0.5+((i+1)/(n+1))*(r.w-1);
        r.points.push({type, x:fx, z:spread});}};
    const nOut=countNear(r.block,'(?:أفياش|افياش|فيش|فيشين|مخارج|مخرج)'); if(nOut)put('outlet',Math.min(nOut,SCENE_LIMITS.max_text_outlets),0.3);
    if(/مفتاح/.test(r.block))r.points.push({type:'switch',x:r.w-0.5,z:0.5});
    if(/شبكة|RJ45|إنترنت|انترنت/.test(r.block))r.points.push({type:'network',x:0.3,z:r.d/2});
    if(/شاشة|تلفزيون|تلفاز/.test(r.block))r.points.push({type:'tv',x:r.w-0.3,z:r.d/2});
    const nCam=countNear(r.block,'(?:كاميرات|كاميرا)');
    const nCamB=nCam?acsFit(nCam,SCENE_LIMITS.max_text_repeats,'text.cameras'):0;
    for(let i=0;i<nCamB;i++)r.points.push({type:'camera',x:0.3+i,z:0.3});
    if(/ثريا|إنارة|انارة|سبوت|لمبة|إضاءة/.test(r.block))r.points.push({type:'light',x:r.w/2,z:r.d/2});
    else r.points.push({type:'light',x:r.w/2,z:r.d/2});
    if(/تكييف|مكيف|VRF|سبليت/.test(r.block))r.points.push({type:'ac',x:r.w/2,z:0.2});
    if(/دخان/.test(r.block))r.points.push({type:'smoke',x:r.w/2,z:r.d/2});
    if(/رشاش/.test(r.block))r.points.push({type:'sprinkler',x:r.w/2,z:r.d*0.7});
    delete r.block; delete r._pending; delete r.w; delete r.d; delete r.name;
  });
  // Occupied local geometry only. The local creation boundary adds the canonical roof.
  // Synthetic tanks/solar/parapet scaffolding was removed here, never from imports.
  const levels=[{index:0,name:'الأرضي',template:'ground'}];
  for(let i=1;i<=nFloors;i++)
    levels.push({index:i,name:acsFloorName('F'+i),template:'typical'});
  const ground={rooms:[{id:'lobby',rect:[siteW/2-4,1,8,7],
    doors:[{edge:'N',offset:4,width:2.5,height:2.5,material:'glass'}],
    windows:[{edge:'N',offset:1.5,width:2,sill:1,height:1.6}],
    points:[{type:'light',x:4,z:3.5},{type:'camera',x:0.3,z:0.3},{type:'tv',x:7.7,z:3.5}],
    furniture:[{name:'reception',x:4,z:3.5,w:2.4,d:0.8,h:1.1,mat:'counter'}]}]};
  return {site:{w:siteW,d:siteD},floor_height:3.2,wall_h:3.0,wall_t:0.15,
    levels, floors:{ground, typical:{rooms:clean}}};
}

/* توليد قياسي سريع */
/* ==================================================================
   مولّد مستودع تجارة إلكترونية كامل — محلي، بلا خادم، بأي مقاس أرض.
   يغطّي البنود التسعة: استلام · تخزين · التقاط · تغليف · فرز · شحن ·
   حركة وسلامة · إدارة وخدمات · ترميز لوني وقياسات واقعية.
   ================================================================== */
function warehouseTemplate(W,D,opt){
  opt=opt||{};
  /* KI-26/F-46: كان ‎Math.max(30,+W||120)‎ بلا سقف — انظر acsSpan */
  W=acsSpan(W,120,30,'warehouse.site_w'); D=acsSpan(D,80,25,'warehouse.site_d');
  const H=Math.max(6,Math.min(+opt.clear||12,16));      // ارتفاع صافٍ
  const OPT_DOCK=+opt.docks||0, OPT_PACK=+opt.pack||0, OPT_AISLE=+opt.aisle||0;
  const R=[], P=(t,x,z,h)=>{const o={type:t,x:+x.toFixed(2),z:+z.toFixed(2)};if(h!=null)o.height=h;return o;};
  const Z=(id,rect,role,extra)=>{
    const room={id,rect:rect.map(v=>+v.toFixed(2)),walls:'none'};
    if(role)room.role=role;
    Object.assign(room,extra);
    R.push(room);
    return room;
  };
  const fx=f=>W*f, fz=f=>D*f;
  // حزم أفقية (نِسَب مأخوذة من تخطيط 120×80 المرجعي)
  const b={in0:0, in1:fz(0.1125), un1:fz(0.1875), st1:fz(0.275),
           sto1:fz(0.675), pick1:fz(0.80), pack1:fz(0.9125), out1:D};

  /* غلاف المبنى + سلامة محيطية */
  const shell=[];
  for(let i=0;i<Math.max(5,Math.round(W/25));i++){const x=W*(i+0.5)/Math.max(5,Math.round(W/25));
    shell.push(P('camera',x,1),P('camera',x,D-1));}
  for(let i=0;i<Math.max(8,Math.round(W/12));i++){const x=W*(i+0.5)/Math.max(8,Math.round(W/12));
    shell.push(P('extinguisher',x,0.6),P('extinguisher',x,D-0.6));}
  shell.push(P('exit',2,0.4,2.4),P('exit',W-2,0.4,2.4),P('exit',2,D-0.4,2.4),P('exit',W-2,D-0.4,2.4),
    P('exit',0.4,D/2,2.4),P('exit',W-0.4,D/2,2.4),P('gate',1,D*0.5),P('gate',W-1,D*0.5),
    P('camera',1,D*0.25),P('camera',1,D*0.75),P('camera',W-1,D*0.25),P('camera',W-1,D*0.75),
    P('hydrant',0.6,D*0.15),P('hydrant',0.6,D*0.5),P('hydrant',0.6,D*0.85),
    P('hydrant',W-0.6,D*0.15),P('hydrant',W-0.6,D*0.5),P('hydrant',W-0.6,D*0.85));
  Z('envelope',[0,0,W,D],null,{walls:'full',wall_h:H,points:shell});

  /* ١ — الاستلام والوارد */
  const nDock=OPT_DOCK||Math.max(3,Math.floor(fx(0.43)/6.2));
  Z('inbound_docks',[0,0,fx(0.433),b.in1],'receiving',{
    docks:[{edge:'N',offset:4.5,width:3.6,height:4.2,count:nDock,pitch:6.2}],
    lanes:[{kind:'forklift',x:0.5,z:b.in1-3.8,w:fx(0.433)-1,d:3.4,dir:'x'}],
    points:[...Array(nDock)].map((_,i)=>P('scanner',3+6.2*i,1.2))
      .concat([...Array(nDock)].map((_,i)=>P('sign',4.5+6.2*i,0.6,3.2)))
      .concat([P('camera',fx(0.21),1),P('extinguisher',fx(0.42),b.in1-0.6),P('estop',fx(0.1),b.in1-0.6)])});
  Z('fast_unload',[0,b.in1,fx(0.433),b.un1-b.in1],'receiving',{
    lanes:[{kind:'conveyor',x:2,z:1.4,w:fx(0.38),d:0.9,dir:'x',h:0.85},
           {kind:'pedestrian',x:0.5,z:(b.un1-b.in1)-1.9,w:fx(0.42),d:1.4,dir:'x'}],
    points:[P('palletjack',fx(0.05),2.6),P('palletjack',fx(0.15),2.6),P('palletjack',fx(0.25),2.6),
            P('forklift',fx(0.1),1),P('forklift',fx(0.3),1),P('smoke',fx(0.21),2)]});
  const nLane=Math.max(6,Math.floor(fx(0.65)/6.4));
  Z('inbound_staging',[0,b.un1,fx(0.65),b.st1-b.un1],'receiving',{
    lanes:[...Array(nLane)].map((_,i)=>({kind:'zone',x:6.4*i+0.3,z:0.3,w:6,d:(b.st1-b.un1)-0.6,dir:'z',arrow:false})),
    points:[...Array(nLane)].map((_,i)=>P('sign',6.4*i+3.3,0.5,2.6))
      .concat([P('camera',fx(0.32),0.8),P('smoke',fx(0.32),(b.st1-b.un1)/2)])});
  Z('qc_inspection',[fx(0.433),0,fx(0.217),b.un1],'qc',{
    stations:[{kind:'inspect',x:1.5,z:1.5,count:Math.max(3,Math.floor(fx(0.2)/4)),pitch:4,dir:'x'},
              {kind:'qa',x:1.5,z:b.un1*0.6,count:Math.max(3,Math.floor(fx(0.2)/4.6)),pitch:4.6,dir:'x'}],
    points:[P('scale',fx(0.19),3),P('printer',fx(0.19),7),P('monitor',fx(0.1),0.6),
            P('bin',3,b.un1-1.2),P('bin',9,b.un1-1.2),P('bin',15,b.un1-1.2),
            P('camera',fx(0.1),1),P('smoke',fx(0.1),b.un1/2),P('extinguisher',fx(0.2),b.un1-0.8)]});
  Z('crossdock',[fx(0.65),0,W-fx(0.65),b.un1],'crossdock',{
    docks:[{edge:'N',offset:4,width:3.6,height:4.2,count:Math.max(2,Math.floor((W-fx(0.65))/7.5)),pitch:7.5}],
    lanes:[{kind:'conveyor',x:2,z:b.un1*0.5,w:(W-fx(0.65))-4,d:0.9,dir:'x',h:0.9},
           {kind:'forklift',x:1,z:b.un1-4.2,w:(W-fx(0.65))-2,d:3.6,dir:'x'}],
    points:[P('diverter',10,b.un1*0.55),P('diverter',20,b.un1*0.55),P('diverter',30,b.un1*0.55),
            P('camera',(W-fx(0.65))/2,1),P('smoke',(W-fx(0.65))/2,b.un1/2)]});
  Z('replenishment',[fx(0.65),b.un1,W-fx(0.65)-fx(0.133),b.st1-b.un1],'circulation',{
    lanes:[{kind:'one_way',x:0.4,z:0.6,w:W-fx(0.65)-fx(0.133)-0.8,d:Math.max(3.2,(b.st1-b.un1)-1.2),dir:'x'}],
    points:[P('sign',(W-fx(0.65)-fx(0.133))/2,0.5,2.8)]});
  Z('maintenance',[W-fx(0.133),b.un1,fx(0.133),b.st1-b.un1],'maintenance',{
    walls:'full',wall_h:4,doors:[{edge:'W',offset:(b.st1-b.un1)/2,width:1.2,height:2.4,material:'wood'}],
    stations:[{kind:'desk',x:1,z:1,count:3,pitch:2.4,dir:'x'}],
    points:[P('light',fx(0.066),(b.st1-b.un1)/2),P('smoke',fx(0.066),(b.st1-b.un1)/2),
            P('outlet',2,(b.st1-b.un1)-0.4,0.40),P('switch',fx(0.12),(b.st1-b.un1)-1,1.20),
            P('extinguisher',fx(0.12),1),P('eyewash',1,(b.st1-b.un1)-1)]});

  /* ٢ — التخزين + العمود الإداري */
  const sd=b.sto1-b.st1, adm=fx(0.133), sx=W-adm;
  const cols=[['bulk_pallet_A','storage',0.283,{kind:'pallet',aisle:Math.max(OPT_AISLE||3.4,3.4),levels:4,h:Math.min(H-3,9)}],
              ['medium_shelf_B','shelf',0.217,{kind:'shelf',aisle:1.6,levels:5,h:2.6}],
              ['bin_storage_C','bin',0.167,{kind:'bin',aisle:1.2,levels:6,h:2.2}],
              ['flow_racks_fast','storage',0.15,{kind:'flow',aisle:1.8,levels:4,h:2.4}]];
  let cx=0;
  cols.forEach(([id,role,frac,rk])=>{
    const cw=sx*frac/0.817*0.94;
    Z(id,[cx,b.st1,cw,sd],role,{
      // ممر رافعات رئيسي بعرض ممر البالتات عند طرفي كل كتلة: تدخل الرافعة كل ممر
      racks:[Object.assign({x:3.4,z:0.6,w:cw-6.8,d:sd-1.2,dir:'x'},rk)],
      lanes:[{kind:'forklift',x:0,z:0,w:3.4,d:sd,dir:'z',arrow:false},{kind:'forklift',x:cw-3.4,z:0,w:3.4,d:sd,dir:'z',arrow:false}],
      points:[P('sign',cw/2,0.8,3.6),P('camera',cw/2,0.8),P('extinguisher',1,sd-1),
              P('extinguisher',cw-1,sd-1)]});
    cx+=cw;
  });
  Z('replen_aisle_main',[cx,b.st1,Math.max(4,sx-cx),sd],'circulation',{
    lanes:[{kind:'one_way',x:0.6,z:0.5,w:Math.max(3.2,sx-cx-1.2),d:sd-1,dir:'z'}],
    points:[P('sign',Math.max(2,(sx-cx)/2),1,3)]});
  const off=[['inventory_office','office',0.25,'glass'],['it_server_room','it',0.1875,'full'],
             ['meeting_room','admin',0.1875,'full'],['rest_area','staff',0.21875,'full'],
             ['lockers','staff',0.15625,'full']];
  let oz=b.st1;
  off.forEach(([id,role,frac,wl])=>{
    const oh=sd*frac;
    const ex={walls:wl,wall_h:3.2,
      doors:[{edge:'W',offset:oh/2,width:1.0,height:2.1,material:wl==='glass'?'glass':'wood'}],
      points:[P('light',adm/2,oh/2),P('smoke',adm/2,oh/2),P('ac',adm/2,0.4),
              P('outlet',2,oh-0.4,0.40),P('outlet',adm-2,oh-0.4,0.40),P('switch',adm*0.28,oh-0.5,1.20)]};
    if(id==='inventory_office'){ ex.windows=[{edge:'W',offset:oh*0.8,width:Math.min(4,oh*0.4),sill:0.9,height:1.8}];
      ex.stations=[{kind:'desk',x:1,z:1,count:4,pitch:2.6,dir:'x'}]; ex.points.push(P('monitor',adm/2,0.6)); }
    if(id==='it_server_room') ex.points.push(P('server',3,1),P('server',6,1),P('server',9,1),P('network',1,oh/2,0.40));
    // The meeting room and the rest area are furnished by what they are (the furnished show
    // gives a meeting table with its chairs and a screen, and a staff canteen): the bare table,
    // counter and sofa drawn here the older way stood alone in rooms 16 m long.
    if(id==='lockers') ex.stations=[{kind:'locker',x:0.6,z:0.4,count:Math.floor(adm/0.98),pitch:0.98,dir:'x'}];
    Z(id,[sx,oz,adm,oh],role,ex); oz+=oh;
  });

  /* ٣ — الالتقاط */
  const pd=b.pick1-b.sto1;
  const pk=[['batch_picking','picking',0.20,{kind:'shelf',aisle:1.5,levels:4,h:2.2}],
            ['wave_picking','wave',0.20,{kind:'flow',aisle:1.6,levels:4,h:2.2}],
            ['zone_picking','zone_pick',0.217,{kind:'shelf',aisle:1.5,levels:5,h:2.4}],
            ['amr_field','robot',0.183,null],
            ['human_picking','picking',0.20,{kind:'bin',aisle:1.3,levels:5,h:2.0}]];
  let px=0;
  pk.forEach(([id,role,frac,rk])=>{
    const cw=W*frac, ex={points:[P('sign',cw/2,0.6,3),P('camera',cw/2,0.8),P('smoke',cw/2,pd/2),
      P('extinguisher',cw-1,pd-0.8)]};
    if(rk){ ex.racks=[Object.assign({x:1.5,z:0.6,w:cw-3,d:pd*0.55,dir:'x'},rk)];
      ex.lanes=[{kind:'pedestrian',x:0.4,z:pd*0.66,w:cw-0.8,d:Math.max(1.2,pd*0.16),dir:'x'}];
      ex.stations=[{kind:'desk',x:1,z:pd*0.85,count:Math.max(3,Math.floor(cw/3.6)),pitch:3.6,dir:'x'}]; }
    else { ex.lanes=[{kind:'amr',x:0.5,z:pd*0.1,w:cw-1,d:1.4,dir:'x'},
                     {kind:'amr',x:0.5,z:pd*0.4,w:cw-1,d:1.4,dir:'x',reverse:true},
                     {kind:'amr',x:0.5,z:pd*0.7,w:cw-1,d:1.4,dir:'x'}];
           ex.stations=[{kind:'charger',x:1,z:pd*0.88,count:Math.max(4,Math.floor(cw/2)),pitch:2,dir:'x'}];
           ex.points.push(P('robot',cw*0.2,pd*0.17),P('robot',cw*0.5,pd*0.17),P('robot',cw*0.8,pd*0.47),
                          P('estop',cw-0.6,pd/2)); }
    if(id==='wave_picking') for(let i=0;i<Math.floor(cw/1.6);i++) ex.points.push(P('ptl',1.6*i+1,1.2));
    Z(id,[px,b.sto1,cw,pd],role,ex); px+=cw;
  });

  /* ٤+٥ — التغليف والفرز */
  const kd=b.pack1-b.pick1;
  const nPack=OPT_PACK||Math.max(4,Math.floor(W*0.266/2.7));
  Z('packing',[0,b.pick1,W*0.266,kd],'packing',{
    stations:[{kind:'pack',x:1,z:1,count:nPack,pitch:2.7,dir:'x'},
              {kind:'pack',x:1,z:kd*0.6,count:nPack,pitch:2.7,dir:'x'}],
    points:[...Array(nPack)].map((_,i)=>P('scale',2.4+2.7*i,kd*0.3))
      .concat([...Array(nPack)].map((_,i)=>P('printer',2.4+2.7*i,kd*0.85)))
      .concat([P('sign',W*0.133,0.5,3),P('camera',W*0.133,0.8),P('smoke',W*0.133,kd/2),
               P('extinguisher',W*0.26,kd-0.6)])});
  Z('labeling_qa',[W*0.266,b.pick1,W*0.133,kd],'labeling',{
    stations:[{kind:'label',x:1,z:1,count:Math.max(3,Math.floor(W*0.133/2)),pitch:2,dir:'x'}],
    points:[P('scanner',3,kd*0.3),P('scanner',7,kd*0.3),P('monitor',W*0.066,kd*0.75),
            P('printer',W*0.11,kd*0.75),P('sign',W*0.066,0.5,3),P('smoke',W*0.066,kd/2)]});
  Z('void_fill',[W*0.4,b.pick1,W*0.1,kd],'packing',{
    stations:[{kind:'void',x:1,z:1,count:Math.max(2,Math.floor(W*0.1/2.2)),pitch:2.2,dir:'x'}],
    points:[P('sign',W*0.05,0.5,3),P('smoke',W*0.05,kd/2),P('light',W*0.05,kd/2)]});
  Z('consolidation',[W*0.5,b.pick1,W*0.15,kd],'consolidation',{
    racks:[{kind:'cage',x:0.6,z:0.6,w:W*0.15-1.2,d:kd-1.2,dir:'x',aisle:1.2,levels:2,h:2}],
    points:[P('sign',W*0.075,0.5,2.6),P('camera',W*0.075,0.8),P('smoke',W*0.075,kd/2)]});
  Z('auto_sorter',[W*0.65,b.pick1,W*0.233,kd],'sorting',{
    lanes:[{kind:'conveyor',x:1,z:kd*0.14,w:W*0.233-2,d:1,dir:'x',h:0.95},
           {kind:'conveyor',x:1,z:kd*0.5,w:W*0.233-2,d:1,dir:'x',h:0.85},
           {kind:'pedestrian',x:0.5,z:kd*0.8,w:W*0.233-1,d:1.4,dir:'x'}],
    points:[...Array(Math.max(4,Math.floor(W*0.233/3)))].map((_,i)=>P('diverter',3.5+3*i,kd*0.3))
      .concat([...Array(Math.max(4,Math.floor(W*0.233/3)))].map((_,i)=>P('chute',3.5+3*i,kd*0.68)))
      .concat([P('estop',5,kd*0.12),P('estop',W*0.12,kd*0.12),P('sign',W*0.116,0.4,3.2),
               P('camera',W*0.116,0.8),P('smoke',W*0.116,kd/2),P('extinguisher',W*0.22,kd-0.6)])});
  Z('manual_sort',[W*0.883,b.pick1,W*0.117,kd],'sorting',{
    stations:[{kind:'sort',x:1,z:1,count:Math.max(2,Math.floor(W*0.117/3.1)),pitch:3.1,dir:'x'}],
    points:[P('bin',3,kd*0.7),P('bin',7,kd*0.7),P('sign',W*0.058,0.5,3),P('light',W*0.058,kd/2),
            P('smoke',W*0.058,kd/2)]});

  /* ٦ — الشحن والصادر */
  const od=D-b.pack1;
  [['dispatch_dhl',0,0.167],['dispatch_aramex',0.167,0.167],['dispatch_smsa',0.334,0.15]].forEach(([id,x0,fw])=>{
    const cw=W*fw, n=Math.max(2,Math.floor(cw/4.6));
    Z(id,[W*x0,b.pack1,cw,od],'dispatch',{
      lanes:[...Array(n)].map((_,j)=>({kind:'zone',x:4.6*j+0.3,z:0.3,w:4.2,d:od-0.6,dir:'z',arrow:false})),
      points:[P('sign',cw/2,0.5,2.8),P('camera',cw/2,0.8),P('smoke',cw/2,od/2)]});
  });
  Z('lastmile_lanes',[W*0.484,b.pack1,W*0.183,od],'shipping',{
    racks:[{kind:'cage',x:0.6,z:0.6,w:W*0.183-1.2,d:od-1.2,dir:'x',aisle:1.2,levels:1,h:1.8}],
    points:[P('sign',W*0.09,0.5,2.8),P('camera',W*0.09,0.8),P('smoke',W*0.09,od/2)]});
  Z('pallet_wrapping',[W*0.667,b.pack1,W*0.1,od],'shipping',{
    stations:[{kind:'wrap',x:1,z:Math.max(1,od*0.2),count:Math.max(2,Math.floor(W*0.1/3.4)),pitch:3.4,dir:'x'}],
    points:[P('sign',W*0.05,0.5,2.8),P('smoke',W*0.05,od/2),P('light',W*0.05,od/2)]});
  const nOut=Math.max(3,Math.floor(W*0.233/4.2));
  Z('outbound_docks',[W*0.767,b.pack1,W*0.233,od],'shipping',{
    docks:[{edge:'S',offset:3.5,width:3.6,height:4.2,count:nOut,pitch:4.2}],
    lanes:[{kind:'forklift',x:0.5,z:0.6,w:W*0.233-1,d:3.4,dir:'x'}],
    points:[...Array(nOut)].map((_,i)=>P('scanner',3+4.2*i,od-1))
      .concat([P('camera',W*0.116,od-0.8),P('smoke',W*0.116,od/2),P('assembly',W*0.116,od*0.7),
               P('extinguisher',W*0.22,1)])});

  return {meta:{name:`مستودع تجارة إلكترونية ${Math.round(W)}×${Math.round(D)}`,
                city:'الرياض',north:'-Z',type:'warehouse'},
          site:{w:W,d:D}, floor_height:H+1, wall_h:H, wall_t:0.25,
          // The storey is «الدور الأرضي» on the plan, the tour and the chips alike (L3-20).
          levels:[{index:0,name:'الأرضي',template:'ops'}],
          floors:{ops:{rooms:R}}};
}
/* النموذج التجريبي: نفس القالب داخل الأرض بساحة شاحنات شمالاً وجنوباً أمام
   الأرصفة، وبأبواب أفراد ومخارج حقيقية في الجدار الخارجي بدل اللافتات وحدها. */
function warehouseModel(W,D,opt){
  opt=opt||{};
  W=acsSpan(W,120,30,'warehouse.site_w'); D=acsSpan(D,80,25,'warehouse.site_d');
  const apron=D-2*WH_DEF.apron_m>=25?WH_DEF.apron_m:0;
  const inset=opt.exampleSite===true&&W===120&&D===80?4:0;
  const b=warehouseTemplate(W-inset*2,D-2*apron,opt), rooms=b.floors.ops.rooms;
  b.site={w:W,d:D};
  for(const r of rooms) r.rect=[inset?whQ(r.rect[0]+inset):r.rect[0],whQ(r.rect[1]+apron),r.rect[2],r.rect[3]];
  const entrance=inset?{edge:'N',room:rooms.find(r=>r.id==='qc_inspection')}:null;
  const env=rooms.find(r=>r.id==='envelope'), info=whShellDoors(env,rooms,entrance);
  env.doors=info.doors;
  env.points=(env.points||[]).filter(p=>p.type!=='exit').concat(info.signs);
  b.meta.acs_warehouse={schema:'acs.local-warehouse/2',sample:true,truck_yard_m:{N:apron,E:0,S:apron,W:0},
    building_rect:env.rect.slice(),personnel_and_exit_doors:info.doors.length,
    assumptions:['نموذج تجريبي: ساحة شاحنات '+apron+' م شمالاً وجنوباً، ومواقع الأبواب والمخارج افتراضية يحددها مختص الدفاع المدني.']};
  if(inset)warehouseExampleSite(b,env,rooms);
  return b;
}
// The fixed guest example has a separate wall, loading yards and walkways.
// The raw template and typed requests do not acquire a hypothetical site.
function warehouseExampleSite(model,env,rooms) {
  const {w,d}=model.site,[x,z,width,depth]=env.rect;
  const site=model.site, features=[];
  Object.assign(site,{boundary_wall:true,boundary_wall_h:2.4,streets:['N','S'],features});
  const add=(kind,id,name,rect,details={})=>features.push({kind,id,name,rect:rect.map(whQ),...details});
  function gate(edge,id,name,access,a,b) {
    add('gate',id,name,[a,edge==='N'?0:d-.2,b-a,.2],{edge,span:[whQ(a),whQ(b)],access});
  }
  // Straight reversing movements by light commercial vehicles only. An
  // opening spans at most two dock doors and never the exit between them.
  for(const room of rooms) for(const dock of room.docks||[]) {
    const {edge,count,offset,pitch}=dock;
    const stop=env.doors.filter(o=>o.edge===edge).map(o=>x+o.offset);
    for(let i=0;i<count;) {
      const centre=room.rect[0]+offset+i*pitch;
      const pair=i+1<count&&!stop.some(at=>at>centre&&at<centre+pitch);
      const lo=centre-dock.width/2, hi=centre+dock.width/2+(pair?pitch:0);
      const id=room.id+'_'+i;
      gate(edge,'gate_'+id,'بوابة مركبات التحميل','truck',lo,hi);
      add('paving','apron_'+id,'مسار تحميل',[lo,edge==='N' ? .2 : z+depth,hi-lo,z-.2]);
      i+=pair?2:1;
    }
  }
  for(const door of env.doors) {
    // Side exits walk to the nearer street along the side setback.
    const alongSide=door.edge==='E'||door.edge==='W';
    const north=alongSide?door.offset<depth/2:door.edge==='N';
    const centre=alongSide?(door.edge==='E'?w-x/2:x/2):x+door.offset;
    const half=alongSide||door.id==='personnel_entrance'?1.2:.8;
    const reach=alongSide?z+Math.min(door.offset,depth-door.offset)+half:z;
    gate(north?'N':'S','gate_'+door.id,'بوابة مشاة','pedestrian',centre-half,centre+half);
    add('path','path_'+door.id,'ممر مشاة',[centre-half,north ? .2 : d-reach,2*half,reach-.2]);
    if(alongSide) add('path','link_'+door.id,'مسار الخروج',
      [door.edge==='E'?x+width:centre+half,z+door.offset-half,x/2-half,2*half]);
  }
  // Dedicated employee parking away from dock lanes and emergency exits.
  gate('N','staff_cars','بوابة السيارات','car',52,60.8);
  add('paving','car_lane','مدخل السيارات',[52.2,.2,8.4,5.8]);
  add('parking','staff_parking','مواقف الموظفين',[52.2,6,8.4,5.2],
    {bays:3,stalls:[52.2,55,57.8].map(left=>[left,6,2.8,5.2])});
  add('garden','staff_garden','حديقة المدخل',[68,1.5,8,5.7]);
  add('planter','south_bed','حوض زرع',[14,d-3,69,2]);
  model.meta.acs_warehouse.example_plot='acs.warehouse-example-site/1';
  model.meta.acs_warehouse.assumptions.push('أرض افتراضية للمثال 120 × 80 م، صالة تشغيل 112 × 56 م، وممر جانبي بعرض 4 م على كل جانب. السور بارتفاع 2.4 م. البوابات تقابل أرصفة التحميل لحركة مستقيمة لمركبات خفيفة. دوران الشاحنات ومتطلبات السلامة تحتاج إلى دراسة مختص.');
}
/* ==================================================================
   مولّد صناعي **مقاد بالوصف** — لا قالب محفوظ.
   يبني فقط المناطق التي ذكرها العميل، بأعداده ومقاساته، ولا يُقحم غيرها.
   يعيد {building, coverage} حيث coverage تُظهر لكل بند أين نُفّذ.
   ================================================================== */
const ZONE_LIB=[
  // band = ترتيب تدفّق العمل من الشمال (0) للجنوب (5)
  {id:'inbound_docks',   ar:'أرصفة الاستلام',      role:'receiving',   band:0,
   re:/استلام|نستلم|يستلم|تستلم|استقبال|وارد|تفريغ|inbound|receiv/i, kind:'dock'},
  {id:'unloading',       ar:'التفريغ السريع',       role:'receiving',   band:0,
   re:/تفريغ سريع|unload|رافعة يدوية|pallet ?jack/i, kind:'unload'},
  // «تجهيز الوارد/الاستلام» وحده تجهيز الوارد؛ أي «تجهيز» آخر («تجهيز الطلبات/الشحنات»،
  // «منطقة تجهيز وشحن») تجهيزٌ للصادر يُقرأ في warehouseFromText (المراجعة ٠٦).
  {id:'inbound_staging', ar:'تجهيز الوارد',         role:'receiving',   band:1,
   re:/(?:تجهيز|staging)\s*(?:لل|ال|ل)?(?:وارد|استلام|مستلم)|(?:inbound|receiving)\s+staging|انتظار الوارد|فرز أولي|مرقّم|مرقم/i, kind:'staging'},
  {id:'qc_inspection',   ar:'فحص الجودة',           role:'qc',          band:1,
   re:/فحص|جودة|تفتيش|inspect|quality|qc\b|رفض/i, kind:'inspect'},
  {id:'crossdock',       ar:'كروس دوك',             role:'crossdock',   band:1,
   re:/كروس|cross ?dock|عبور مباشر/i, kind:'cross'},
  // «راكات» «رفوف» «رفوف تخزين» «أرفف» وحدها رفوف بالتات (قرار المالك، المراجعة ٠٢)؛
  // الموصوفة بنوعٍ آخر («أرفف متوسطة»، «رفوف انسيابية»، «رفوف التقاط») لمنطقتها.
  {id:'pallet_storage',  ar:'تخزين بالتات',         role:'storage',     band:2,
   re:/بالت|pallet|رفوف ثقيلة|تخزين ضخم|bulk|رفوف عالية|راكات|(?:أرفف|ارفف|رفوف)(?!\s*(?:ال|لل)?(?:انسياب|متوسط|التقاط|خفيف|صغير|كرتون|صناديق|عرض))/i, kind:'rack', rack:'pallet'},
  {id:'shelf_storage',   ar:'أرفف متوسطة',          role:'shelf',       band:2,
   re:/shelf|shelving|متوسط/i, kind:'rack', rack:'shelf'},
  {id:'bin_storage',     ar:'صناديق صغيرة',         role:'bin',         band:2,
   re:/صناديق|بن\b|bin |قطع صغيرة|كثافة عالية|high ?density/i, kind:'rack', rack:'bin'},
  {id:'flow_racks',      ar:'رفوف انسيابية',        role:'storage',     band:2,
   re:/انسياب|flow ?rack|جاذبية|carton ?flow/i, kind:'rack', rack:'flow'},
  {id:'cold_storage',    ar:'تخزين مبرّد',          role:'storage',     band:2,
   re:/مبرد|مبرّد|تبريد|مجمد|cold|freez|chill/i, kind:'rack', rack:'pallet', color:'#38bdf8'},
  {id:'replenishment',   ar:'ممر التعبئة',          role:'circulation', band:2,
   re:/تعبئة|replenish|إعادة تزويد|اتجاه واحد|one ?way/i, kind:'aisle'},
  {id:'batch_picking',   ar:'التقاط بالدفعات',      role:'picking',     band:3,
   re:/دفعات|batch/i, kind:'pick', rack:'shelf'},
  {id:'wave_picking',    ar:'التقاط بالموجات',      role:'wave',        band:3,
   re:/موجات|wave|pick ?to ?light|بيك تو لايت/i, kind:'pick', rack:'flow', ptl:true},
  {id:'zone_picking',    ar:'التقاط بالمناطق',      role:'zone_pick',   band:3,
   re:/التقاط بالمناطق|zone ?pick|حسب الفئة/i, kind:'pick', rack:'shelf'},
  {id:'amr_field',       ar:'مسارات الروبوت',       role:'robot',       band:3,
   re:/روبوت|robot|amr|agv|آلي ذاتي|شحن روبوت/i, kind:'amr'},
  {id:'picking',         ar:'الالتقاط',             role:'picking',     band:3,
   re:/التقاط|pick|تجميع الطلب|order pick/i, kind:'pick', rack:'bin'},
  {id:'packing',         ar:'التغليف',              role:'packing',     band:4,
   re:/تغليف|تعبئة الطلب|pack(?!et)|كرتون|تغليق/i, kind:'station', sta:'pack'},
  {id:'labeling_qa',     ar:'الملصقات والتحقّق',    role:'labeling',    band:4,
   re:/ملصق|باركود|label|barcode|طباعة/i, kind:'station', sta:'label'},
  {id:'void_fill',       ar:'حشو الفراغ',           role:'packing',     band:4,
   re:/حشو|void|وسائد هواء|ورق حشو/i, kind:'station', sta:'void'},
  {id:'consolidation',   ar:'تجميع الطلبات',        role:'consolidation',band:4,
   re:/تجميع|consolidat|دمج الطلبات/i, kind:'rack', rack:'cage'},
  {id:'auto_sorter',     ar:'الفرز الآلي',          role:'sorting',     band:4,
   re:/فرز\s*(?:آلي|الي|أوتوماتيكي|اوتوماتيكي)|sorter|sortation|سير|سيور|conveyor|منزلق|chute|محوّل|diverter/i, kind:'conveyor'},
  {id:'manual_sort',     ar:'منطقة الفرز',         role:'sorting',     band:4,
   re:/فرز(?!\s*(?:آلي|الي|أوتوماتيكي|اوتوماتيكي|أولي|اولي))|\bsort(?!er|ation)|طرود كبيرة|oversize/i, kind:'station', sta:'sort'},
  {id:'dispatch',        ar:'تجهيز الشحن',          role:'dispatch',    band:5,
   re:/شحن|ناقل|dispatch|dhl|aramex|أرامكس|سمسا|smsa|fedex|ups\b/i, kind:'staging'},
  {id:'lastmile',        ar:'الميل الأخير',         role:'shipping',    band:5,
   re:/ميل أخير|last ?mile|أقفاص|cage|طرود صغيرة/i, kind:'rack', rack:'cage'},
  {id:'wrapping',        ar:'لفّ البالتات',         role:'shipping',    band:5,
   re:/لف|لفّ|stretch|wrap|تغليف بالتات/i, kind:'station', sta:'wrap'},
  {id:'outbound_docks',  ar:'أرصفة الصادر',         role:'shipping',    band:5,
   re:/صادر|outbound|(?:أرصفة|ارصفة|رصيف)\s+(?:ال)?شحن|shipping dock/i, kind:'dock', edge:'S'},
  {id:'inventory_office',ar:'مكتب المخزون',         role:'office',      band:2, adm:true,
   re:/مكتب|مكاتب|office|مراقبة المخزون|إدارة/i, walls:'glass'},
  {id:'it_server_room',  ar:'غرفة السيرفرات',       role:'it',          band:2, adm:true,
   re:/سيرفر|server|wms|شبكة|it\b|داتا/i, walls:'full'},
  {id:'meeting_room',    ar:'غرفة اجتماعات',        role:'admin',       band:2, adm:true,
   re:/اجتماع|meeting|قاعة/i, walls:'glass'},
  {id:'rest_area',       ar:'استراحة الموظفين',     role:'staff',       band:2, adm:true,
   re:/استراحة|رست|break ?room|مطعم|كافي|canteen|صلاة|مصلى/i, walls:'full'},
  {id:'lockers',         ar:'خزائن الملابس',        role:'staff',       band:2, adm:true,
   re:/خزائن|locker|ملابس|تبديل/i, walls:'full'},
  // «حمامات للعمال» لم تُرسم ولم تُذكر (الجولة ٣ للإطلاق، L3-4). دورها «toilets» فتُؤثَّث
  // بالمراحيض والمغاسل (render/staging-plan.mjs)، لا بخزائن غرفة الموظفين وطاولاتها.
  {id:'staff_toilets',   ar:'دورات المياه',          role:'toilets',     band:2, adm:true,
   re:/حم\u0651?ام|دور(?:ة|ه|ات)\s*(?:ال)?مياه|مراحيض|مرحاض|toilets?|restrooms?|\bwc\b/i, walls:'full'},
  {id:'maintenance',     ar:'ورشة الصيانة',         role:'maintenance', band:2, adm:true,
   re:/صيانة|ورشة|maintenance|workshop|إصلاح/i, walls:'full'},
  {id:'returns',         ar:'المرتجعات',            role:'qc',          band:1,
   re:/مرتجع|return|استرجاع|rma/i, kind:'station', sta:'inspect'},
  {id:'hazmat',          ar:'المواد الخطرة',        role:'safety',      band:2,
   re:/خطرة|hazmat|كيماوي|قابل للاشتعال/i, kind:'rack', rack:'shelf', color:'#ef4444'},
  {id:'value_added',     ar:'خدمات مضافة',          role:'packing',     band:4,
   re:/خدمات مضافة|value ?added|vas\b|تجميع منتجات|kitting/i, kind:'station', sta:'desk'}
];

/* يستخرج عدداً مذكوراً قرب كلمة (٨ أرصفة / 12 محطة تغليف / أرصفة 8) */
function numNear(txt, re){
  const m=re.exec(txt); if(!m) return null;
  const i=m.index, win=txt.slice(Math.max(0,i-28), Math.min(txt.length,i+m[0].length+28));
  const d=win.match(/(\d{1,3})/);
  if(d){ const v=+d[1]; if(v>0&&v<=400) return v; }
  for(const k in AR_NUM){ if(win.indexOf(k)>=0) return AR_NUM[k]; }
  return null;
}
/* النفي جزء من احترام الوصف: «بدون فرز» أو «لا أريد روبوت» يعني ألّا نبنيه.
   يسري النفي من موضعه حتى نهاية الجملة، فـ«أريد فرز بدون روبوت» تبني الفرز وتستبعد الروبوت. */
const NEG_RE=/بدون|بلا\s|من\s+غير|لا\s*(?:أريد|اريد|أبغى|ابغى|أبي|ابي|نريد|نحتاج|حاجة|يوجد|تضع|تضف|تحتاج)|ما\s*(?:أريد|اريد|أبغى|ابغى|أبي|ابي|نحتاج|في)|غير\s+مطلوب|ليس\s+هناك|مستثن|ألغِ|احذف|no\s|without|exclude|not\s+needed/i;
const CLAUSE_SEP=/[.\n؟?!؛;،,]/g;
function clauseMap(t){
  /* يقسّم النص لجُمَل قصيرة ويحسب بداية النفي في كل جملة،
     مع استمرار النفي إلى الجملة التالية إن بدأت بـ«ولا» (لا أريد س ولا ص). */
  const cl=[]; let s=0, m; CLAUSE_SEP.lastIndex=0;
  while((m=CLAUSE_SEP.exec(t))!==null){ cl.push([s,m.index]); s=m.index+1; }
  cl.push([s,t.length]);
  let prevNeg=false;
  return cl.map(([a,b])=>{
    const seg=t.slice(a,b);
    let n=seg.search(NEG_RE);
    if(n<0 && prevNeg && /^\s*(?:و\s*)?لا\b/.test(seg)) n=0;   // استمرار النفي
    prevNeg = n>=0;
    return {a:a, b:b, neg: n<0 ? Infinity : a+n};
  });
}
function negatedAt(cmap, idx){
  for(const c of cmap) if(idx>=c.a && idx<=c.b) return idx>=c.neg;
  return false;
}
/* ==================================================================
   مستودع يفهمه المشغّل — قراءة الوصف وتخطيطه (الجولة ٢).
   ما يقرؤه من الوصف: جهة الاستلام وجهة الشحن وعدد أرصفة كلٍّ منهما، نوع
   الرافعة وعرض الممر، الارتفاع الصافي، عمق ساحة الشاحنات، والمدينة. كل ما
   لم يُذكر يُبنى بقيمة افتراضية معلنة في meta.acs_warehouse.assumptions وفي
   تقرير التغطية، ولا يُنسب للعميل. ما لا يتّسع في الأرض يُرفض برسالة صريحة.
   التخطيط يُحسب باتجاه قانوني (الاستلام شمالاً والتدفق جنوباً) ثم يُدار إلى
   الجهة المطلوبة، ويوضع المبنى داخل الأرض بساحة أمام كل ضلع فيه أرصفة.
   القيم الافتراضية هنا افتراضات تخطيطية وليست اشتراطات نظامية.
   ================================================================== */
const WH_EDGES=['N','E','S','W'];
const WH_L='\\u0621-\\u064A\\u0671-\\u06D3';   // حروف عربية فقط — لا الفاصلة «،»
const WH_SIDE_AR={N:'الشمالية',E:'الشرقية',S:'الجنوبية',W:'الغربية'};
const WH_DEF=Object.freeze({apron_m:12,dock_pitch_m:4.5,dock_min_pitch_m:4.2,dock_w_m:3.6,dock_h_m:4.2,
  door_w_m:1.2,door_h_m:2.4,block_max_m:30,clear_h_m:12,
  aisle_m:Object.freeze({counterbalance:3.4,reach:2.9,vna:1.8,manual:2.4})});
const WH_EQUIP_AR={counterbalance:'رافعة شوكية عادية',reach:'رافعة ريتش ترك',vna:'رافعة ممرات ضيقة جداً (VNA)',manual:'رافعة بالتات يدوية'};
/* «تفريغ» استلام؛ «تحميل وتفريغ» و«تحميل/تفريغ» معاً أرصفةٌ بلا جهة؛ و«تحميل» وحده أرصفةٌ
   بلا جهة أيضاً، إلا إذا ذكر الوصف عدداً للاستلام وحده ولم يذكر عدداً للشحن («٣ أرصفة
   استلام و٢ أرصفة تحميل»)، فهو الشحن. نفس قراءة warehouse_planning.brief_docks وقراءة
   brief-program.mjs (الحالات المشتركة: tests/remediation/fixtures/brief_check/dock_words.json). */
const WH_IN_RE=/استلام|نستلم|يستلم|تستلم|نستقبل|استقبال|وارد|تفريغ|inbound|receiv|unload/i;
const WH_OUT_RE=/شحن|نشحن|يشحن|صادر|ارسال|إرسال|تسليم|outbound|dispatch|shipping/i;
const WH_LOAD_RE=/تحميل|(?<!un)loading/i;
const WH_BOTH_RE=/تحميل\s*(?:و|او|أو|\/)\s*(?:لل|ل|ال)?تفريغ|تفريغ\s*(?:و|او|أو|\/)\s*(?:لل|ل|ال)?تحميل/g;
const WH_BOTH='تحميل/تفريغ';
/* «4 أبواب تحميل» و«بوابتين تفريغ» و«loading doors» أرصفة أيضاً (الجولة ٣ للإطلاق، L3-4):
   قُرئت رصيفاً واحداً «لأن العدد لم يُذكر». الباب وحده ليس رصيفاً: يلزمه دور التحميل بعده. */
const WH_DOCK_RE=/(?:ال)?(?:رصيفين|رصيفان|رصيفا|رصيف|أرصفة|ارصفة|أرصفه|ارصفه|docks?)(?![\u0621-\u064A\u0671-\u06D3a-z])|(?:ال)?(?:أبواب|ابواب|بابين|بابان|بابا|باب|بوابات|بوابتين|بوابتان|بوابتا|بوابة|بوابه)(?=\s+(?:لل|ل|ال)?(?:تحميل|تفريغ|شحن|استلام)(?![\u0621-\u064A\u0671-\u06D3]))|(?:loading|dock)\s+doors?(?![a-z])/i;
const WH_CITIES=[['الرياض','الرياض'],['جدة','جدة'],['جده','جدة'],['الدمام','الدمام'],['مكة','مكة المكرمة'],['مكه','مكة المكرمة'],
  ['المدينة المنورة','المدينة المنورة'],['الخبر','الخبر'],['الظهران','الظهران'],['الجبيل','الجبيل'],['الأحساء','الأحساء'],
  ['الاحساء','الأحساء'],['الهفوف','الهفوف'],['بريدة','بريدة'],['عنيزة','عنيزة'],['تبوك','تبوك'],['أبها','أبها'],['ابها','أبها'],
  ['خميس مشيط','خميس مشيط'],['جازان','جازان'],['جيزان','جازان'],['نجران','نجران'],['حائل','حائل'],['الطائف','الطائف'],
  ['ينبع','ينبع'],['الخرج','الخرج'],['القطيف','القطيف'],['عرعر','عرعر'],['سكاكا','سكاكا'],['الباحة','الباحة'],['رابغ','رابغ'],
  ['حفر الباطن','حفر الباطن'],['riyadh','الرياض'],['jeddah','جدة'],['dammam','الدمام'],['makkah','مكة المكرمة'],
  ['mecca','مكة المكرمة'],['medina','المدينة المنورة'],['khobar','الخبر'],['jubail','الجبيل']];

function warehouseUnsupported(message){
  const error=new Error(message); error.code='LOCAL_WAREHOUSE_UNSUPPORTED'; throw error;
}
function whText(txt){ return normDigits(stripBidi(String(txt||''))); }
/* الارتفاع الصافي: «الارتفاع الصافي 11 متر» و«بارتفاع صافي ١٠ م» و«clear height 9 m». */
function whHeights(txt){
  const t=whText(txt).replace(/[ً-ْـ]/g,''), clear=new Set(), wall=new Set();
  const pattern=/(?:(?:ارتفاع(?:ه|ها)?\s*(?:داخلي\s+)?(?:ال)?(?:صاف[يى]?|داخلي|clear)?\s*(?:لل[ء-ي]+)?)|clear\s*height)\s*(?:[:=]|هو|حوالي|تقريبا|of)?\s*(\d+(?:[.،,]\d+)?)(?!\d)\s*(مليمتر|سنتيمتر|مم|سم|متر[ا]?|امتار|أمتار|م|mm|cm|met(?:re|er)s?|m|ft|feet|قدم)?(?![\p{L}\p{N}²])/giu;
  for(const m of t.matchAll(pattern)){
    if(/(?:بدون|بلا|لا أريد|ما أبي|no|without)\s+(?:ال)?$/i.test(t.slice(Math.max(0,m.index-24),m.index))) continue;
    const u=m[2]||'';
    const scale=/^(?:مم|مليمتر|mm)$/i.test(u) ? .001 : /^(?:سم|سنتيمتر|cm)$/i.test(u) ? .01 : /^(?:قدم|ft|feet)$/i.test(u) ? .3048 : 1;
    const metres=Number(m[1].replace(/[،,]/,'.'))*scale;
    (/صاف|clear/i.test(m[0])?clear:wall).add(Number(metres.toFixed(6)));
  }
  return {clear:[...clear],wall:[...wall]};
}
function warehouseClearHeight(txt){
  const {clear,wall}=whHeights(txt);
  return clear[0]??wall[0]??null;
}
function whCity(t){
  let best=null;
  for(const [key,name] of WH_CITIES){
    const re=new RegExp('(?:^|[^'+WH_L+'a-z]|[وبفل])'+key+'(?!['+WH_L+'a-z])','i'), m=re.exec(t);
    if(m&&(!best||m.index<best.index)) best={index:m.index,name};
  }
  return best?best.name:null;
}
function whEquipment(t){
  if(/\bVNA\b|very\s*narrow|ممرات?\s*ضيق[ةه]\s*جد|تيرت|turret/i.test(t)) return 'vna';
  if(/ريتش|ريج\s*ترك|reach\s*truck/i.test(t)) return 'reach';
  if(/رافع(?:ة|ات|ه)\s*شوكي|فورك\s*لفت|فوركلفت|forklift|counter\s*balance|كاونتر\s*بالانس/i.test(t)) return 'counterbalance';
  if(/رافع(?:ة|ه)\s*يدوي|باليت\s*جاك|pallet\s*jack|هاند\s*باليت|عرب(?:ة|ه)\s*بالتات/i.test(t)) return 'manual';
  return null;
}
function whStatedAisle(t){
  for(const m of t.matchAll(/(?:عرض\s+)?(?:ال)?ممر(?:ات)?([^\d،.\n]{0,30}?)(\d(?:\.\d+)?)\s*(?:م|متر|m)(?![\u0621-\u064A\u0671-\u06D3a-z])/gi)){
    if(/مشا[ةه]|pedestrian|طوارئ|حريق/.test(m[0])) continue;
    const v=+m[2]; if(v>=1&&v<=6) return v;
  }
  return null;
}
function whStatedApron(t){
  const m=t.match(/(?:ساح[ةه]|مناور[ةه]|apron|truck\s*yard)[^\d،.\n]{0,30}?(\d{1,3}(?:\.\d+)?)\s*(?:م|متر|m)(?![\u0621-\u064A\u0671-\u06D3a-z])/i);
  return m?+m[1]:null;
}
function whSides(c){
  const s=c.replace(/(?:ال)?منطق[ةه]\s+(?:ال)?(?:شرقي|غربي|شمالي|جنوبي)[ةه]?|(?:ال)?حدود\s+(?:ال)?شمالي[ةه]/g,' ');
  const out=new Set(), map={'شمال':'N','جنوب':'S','شرق':'E','غرب':'W',north:'N',south:'S',east:'E',west:'W'};
  for(const m of s.matchAll(/(?<![\u0621-\u064A\u0671-\u06D3])(?:من|على|في|ب|لل|ل)?(?:ال)?(شمال|جنوب|شرق|غرب)(?:ي[ةه]|ي|ى|اً|ا)?(?![\u0621-\u064A\u0671-\u06D3])/g)) out.add(map[m[1]]);
  for(const m of s.matchAll(/\b(north|south|east|west)(?:ern)?\b/gi)) out.add(map[m[1].toLowerCase()]);
  return out;
}
/* عدد ملاصق لاسمٍ داخل جملة واحدة: «4 أرصفة» «بثلاث أرصفة» «برصيفين» «أرصفة 6».
   لا يُؤخذ رقمٌ متبوعٌ بوحدة قياس (11 متر) ولا رقمٌ من جملة أخرى. */
function whNounCount(seg,re){
  const m=re.exec(seg); if(!m) return null;
  const word=m[0], before=seg.slice(0,m.index), after=seg.slice(m.index+word.length);
  if(/(?:ين|ان)$/.test(word)&&/رصيف|مسار|خط|محط|باب|بوابت/.test(word)) return 2;
  // «بابا شحن» «رصيفا تفريغ»: المثنى مضافاً إلى اسم الدور، اثنان؛ و«رصيفًا للشحن» واحد
  // (المراجعة ٠٨؛ warehouse_planning.brief_docks يقرأ «رصيفا» كذلك).
  if(/^(?:رصيفا|بابا|بوابتا)$/.test(word)) return /^\s+(?:ال)?(?:استلام|وارد|تفريغ|شحن|صادر|تحميل)/.test(after)?2:1;
  let g=before.match(/(\d{1,3})\s*$/); if(g) return +g[1];
  g=before.match(/(?:^|\s)(?:و|ب|بـ|ل)?([؀-ۿ]+)\s*$/); if(g&&AR_NUM[g[1]]!=null) return AR_NUM[g[1]];
  const roleGap='(?:(?:لل|ل|ال)?(?:استلام|وارد|تفريغ|شحن|صادر|تحميل)\\s*)?';
  g=after.match(new RegExp('^\\s*'+roleGap+'(?:[:=])?\\s*(\\d{1,3})(?![\\d.])(?!\\s*(?:م|متر|m|%)(?!['+WH_L+'a-z]))','i')); if(g) return +g[1];
  g=after.match(new RegExp('^\\s*'+roleGap+'(['+WH_L+']+)')); if(g&&AR_NUM[g[1]]!=null) return AR_NUM[g[1]];
  if(/^(?:ال)?(?:رصيف|باب|بوابة|بوابه)$/.test(word)) return 1;
  return null;
}
/* «٦ صفوف راكات»، «تخزين بالتات في ٦ صفوف رفوف»، «الراكات ٦ صفوف»: عدد صفوف رفوف
   البالتات كما قاله العميل، أو null (المراجعة ٠٢). */
function whRackRows(t,cmap){
  const words=Object.keys(AR_NUM).sort((a,b)=>b.length-a.length).join('|'), N='(\\d{1,3}|'+words+')(?![\\d.'+WH_L+'])';
  const rack='(?:ال)?(?:راكات|رفوف|أرفف|ارفف|بالتات|بالتة)(?!['+WH_L+'])';
  const found=new Set();
  for(const re of [new RegExp('(?<![\\d.'+WH_L+'])'+N+'\\s+صفوف\\s+(?:من\\s+)?'+rack,'g'),
                   new RegExp(rack+'\\s+(?:(?:في|على)\\s+)?ب?'+N+'\\s+صفوف(?!['+WH_L+'])','g')])
    for(const m of t.matchAll(re)) if(!negatedAt(cmap,m.index)) found.add(/^\d/.test(m[1])?+m[1]:AR_NUM[m[1]]);
  if(found.size>1) warehouseUnsupported('ذكرت أعداداً مختلفة لصفوف الرفوف ('+[...found].join(' و')+'). حدّد عدداً واحداً.');
  const n=found.size?[...found][0]:null;
  if(n!=null&&(n<1||n>SCENE_LIMITS.max_rack_rows))
    warehouseUnsupported('عدد صفوف الرفوف ('+n+') خارج المدى المدعوم 1–'+SCENE_LIMITS.max_rack_rows+'.');
  return n;
}
function whRowsDepth(f,A){ const s=whRackSpec(f.rack,A); return f.rows*s.depth+(f.rows-1)*s.aisle; }
function whClauses(t){ return whSegments(t).map(x=>x.s); }
/* جملٌ صغيرة مع رقم جملتها الأصلية: «خمسة أرصفة للاستلام وثلاثة أرصفة للشحن» تصير
   «خمسة أرصفة للاستلام» و«وثلاثة أرصفة للشحن»، و«أرصفة استلام ٥ وشحن ٣» تصير
   «أرصفة استلام ٥» و«وشحن ٣» التي ترث اسم الأرصفة من الجملة نفسها. */
function whSegments(t){
  const words=Object.keys(AR_NUM).sort((a,b)=>b.length-a.length).join('|');
  // «٤ أبواب استلام شمالًا وبابا شحن جنوبًا»: «و» قبل باب بدوره يبدأ بنداً جديداً (المراجعة ٠٨).
  const split=new RegExp('\\s(?=و\\s*(?:\\d|(?:'+words+')(?!['+WH_L+'])|(?:ال|لل|ل)?(?:شحن|استلام|تحميل|صادر|وارد|تفريغ|ارسال|إرسال|نستلم|نشحن)|(?:ال)?(?:أرصفة|ارصفة|أرصفه|ارصفه|رصيف)'
    +'|(?:ال)?(?:أبواب|ابواب|باب|بواب)['+WH_L+']*\\s+(?:لل|ل|ال)?(?:تحميل|تفريغ|شحن|استلام)))');
  // «الاستلام والشحن من الجهة الجنوبية»: جزءٌ فيه دورٌ وحده بلا جهة ولا عدد ولا أرصفة
  // يشارك ما بعده جهته، فلا يُفصل عنه.
  const bare=x=>!/\d/.test(x)&&!WH_DOCK_RE.test(x)&&!whSides(x).size&&!new RegExp('(?:'+words+')(?!['+WH_L+'])').test(x);
  return t.split(/[.\n؟?!؛;،,]+/).flatMap((c,g)=>{
    const parts=c.split(split), out=[];
    for(let i=0;i<parts.length;i++){ if(i+1<parts.length&&bare(parts[i])){parts[i+1]=parts[i]+' '+parts[i+1];continue;} out.push({s:parts[i].trim(),g}); }
    return out;
  }).filter(x=>x.s);
}
/* الدور الملاصق لاسم الأرصفة: «خمسة أرصفة استلام» «أرصفة للشحن» — يحسم العدد في
   جملة ذُكر فيها الاستلام والشحن معاً («الاستلام والشحن من الجنوب: خمسة أرصفة استلام»). */
function whDockRole(seg){
  const m=WH_DOCK_RE.exec(seg); if(!m) return null;
  const after=seg.slice(m.index+m[0].length);
  if(after.trimStart().replace(/^(?:لل|ل|ال)/,'').startsWith(WH_BOTH)) return null;
  if(/^\s*(?:لل|ل|ال)?(?:استلام|وارد|تفريغ)/.test(after)) return 'receiving';
  if(/^\s*(?:لل|ل|ال)?(?:شحن|صادر)/.test(after)) return 'shipping';
  if(/^\s*(?:لل|ل|ال)?تحميل/.test(after)) return 'load';
  return null;
}
function whRoleCount(seg){
  const words=Object.keys(AR_NUM).sort((a,b)=>b.length-a.length).join('|');
  const m=seg.match(new RegExp('(?:استلام|وارد|تفريغ|شحن|صادر|تحميل)\\s*(?:[:=])?\\s*(?:(\\d{1,3})(?![\\d.])(?!\\s*(?:م|متر|m|%)(?!['+WH_L+'a-z]))|('+words+')(?!['+WH_L+']))','i'));
  return m?(m[1]!=null?+m[1]:AR_NUM[m[2]]):null;
}
function whClauseAt(t,idx){
  let a=0,b=t.length; const re=/[.\n؟?!؛;،,]/g; let m;
  while((m=re.exec(t))!==null){ if(m.index<idx) a=m.index+1; else { b=m.index; break; } }
  return t.slice(a,b);
}
/* حقائق الأرصفة والتشغيل من الوصف — كل حقل يحمل مصدره (العميل أو افتراض). */
function warehouseBriefFacts(txt){
  const t=whText(txt).replace(WH_BOTH_RE,WH_BOTH), first=whFacts(t,null);
  // «تحميل» وحده هو الشحن إذا ذكر الوصف عدداً لأرصفة الاستلام وحدها ولم يذكر عدداً للشحن.
  return first.loading&&first.receivingCounted&&first.shipping.count==null?whFacts(t,'shipping'):first;
}
function whFacts(t,loadRole){
  const cmap=clauseMap(t);
  const role=()=>({side:null,count:null,mentioned:false,dockMentioned:false});
  const f={receiving:role(),shipping:role(),generic:null,clear:warehouseClearHeight(t),city:whCity(t),
           equipment:whEquipment(t),aisle:whStatedAisle(t),apron:whStatedApron(t),loading:false};
  let dockGroup=-1; const leadSide={};
  for(const {s:c,g} of whSegments(t)){
    const at=t.indexOf(c);
    if(at>=0&&negatedAt(cmap,at)) continue;
    const plain=c.split(WH_BOTH).join(' ');
    const roles=[]; if(WH_IN_RE.test(plain)) roles.push('receiving'); if(WH_OUT_RE.test(plain)) roles.push('shipping');
    if(!roles.length&&WH_LOAD_RE.test(plain)){ f.loading=true; if(loadRole) roles.push(loadRole); }
    const own=WH_DOCK_RE.test(c), inherited=!own&&dockGroup===g&&roles.length===1&&whRoleCount(c)!=null;
    const sides=whSides(c), dock=own||inherited;
    let count=own?whNounCount(c,WH_DOCK_RE):inherited?whRoleCount(c):null;
    if(own) dockGroup=g;
    // «4 أرصفة تحميل منها 2 للاستلام»: العدد الملاصق لـ«تحميل» عددُ أرصفة التحميل نفسها.
    let loadBound=false;
    if(dock&&count!=null&&roles.length&&whDockRole(c)==='load'){
      f.loading=true;
      if(loadRole){ if(!roles.includes(loadRole)) roles.push(loadRole); loadBound=true; }
      else { f.generic=count; count=null; }
    }
    for(const r of roles) f[r].mentioned=true;
    // «…، كلها من الجهة الجنوبية» و«الأرصفة كلها في الجنوب»: جهةٌ واحدة لكل الأرصفة المذكورة
    if(!roles.length){
      if(sides.size===1&&(/(?:^|\s|و)(?:كل(?:ّ)?(?:ها|هم)|جميع(?:ها|هم)|الكل|كلاهما|all|both)(?![ء-ي])/i.test(c)||(own&&count==null))){
        const sd=[...sides][0];
        if(f.sharedSide&&f.sharedSide!==sd) warehouseUnsupported('ذكرت جهتين مختلفتين للأرصفة كلها. حدّد جهة واحدة.');
        f.sharedSide=sd;
      }
      if(dock&&count!=null) f.generic=count; continue; }
    // جهةٌ تسبق الأدوار والأرصفة في جملتها («من الجهة الجنوبية خمسة أرصفة للاستلام وثلاثة للشحن») تعمّ الجملة
    const sideAt=c.search(/شمال|جنوب|شرق|غرب|north|south|east|west/i), roleAt=Math.min(...[WH_IN_RE,WH_OUT_RE,WH_LOAD_RE,WH_DOCK_RE].map(re=>{const i=c.search(re);return i<0?Infinity:i;}));
    if(sides.size===1&&sideAt>=0&&sideAt<roleAt&&leadSide[g]===undefined) leadSide[g]=[...sides][0];
    if(!sides.size&&leadSide[g]) sides.add(leadSide[g]);
    if(sides.size>1) warehouseUnsupported('ذكرت أكثر من جهة في: «'+c.slice(0,120)+'». حدّد جهة واحدة لكل من الاستلام والشحن.');
    const side=sides.size?[...sides][0]:null;
    const bound=loadBound?loadRole:dock&&count!=null&&roles.length>1?whDockRole(c):null;
    if(dock&&count!=null&&roles.length>1&&!bound) warehouseUnsupported('حدّد عدد أرصفة الاستلام وعدد أرصفة الشحن كلاً على حدة في: «'+c.slice(0,120)+'».');
    for(const r of roles){
      const label=r==='receiving'?'الاستلام':'الشحن';
      if(side){ if(f[r].side&&f[r].side!==side) warehouseUnsupported('ذكرت جهتين مختلفتين لـ'+label+'. حدّد جهة واحدة.'); f[r].side=side; }
      if(dock&&(!bound||bound===r)){ f[r].dockMentioned=true;
        if(count!=null){ if(f[r].count!=null&&f[r].count!==count) warehouseUnsupported('ذكرت عددين مختلفين لأرصفة '+label+'. حدّد عدداً واحداً.'); f[r].count=count; } }
    }
  }
  if(f.sharedSide) for(const [r,label] of [['receiving','الاستلام'],['shipping','الشحن']]){
    if(!(f[r].mentioned||f[r].dockMentioned)) continue;
    if(f[r].side&&f[r].side!==f.sharedSide) warehouseUnsupported('جهة '+label+' في وصفك تخالف الجهة المذكورة للأرصفة كلها. حدّد جهة واحدة.');
    f[r].side=f.sharedSide;
  }
  f.receivingCounted=f.receiving.count!=null;
  if(f.generic!=null&&f.receiving.count==null&&!f.shipping.dockMentioned){ f.receiving.count=f.generic; f.receiving.mentioned=true; f.receiving.dockMentioned=true; }
  return f;
}
// answers: sentences that answer the question; the card offers each as a button and adds it to the brief.
function warehouseAsk(message,missing,answers=null){
  const error=new Error(message); error.code='LOCAL_WAREHOUSE_UNSUPPORTED'; error.question=true; error.missing=missing; error.answers=answers; throw error;
}
/* الأرض أم المبنى؟ «الأرض 80×50» أرضٌ تُترك منها ساحة الشاحنات، و«المبنى 60×40» يُبنى
   بأبعاده نفسها، و«مستودع 60×40» بلا تحديد يُسأل عنه (نفس قرار السكني). الحقول
   تُستعمل حين يخلو الوصف، وأي اختلاف بينها وبين الوصف يُذكر صراحةً. */
const WH_BLDG_TERM=/(?:ال)?مبنى|مبناه|(?<!لل)(?:ال)?بناء|مسطح|بصم[ةه]|building|footprint|(?:ال)?مستودع\s+(?:نفسه\s+)?(?:أبعاده|ابعاده|مقاسه|مقاساته|عرضه)|(?:أبعاد|ابعاد|مقاس|عرض)\s+(?:ال)?مستودع/gi;
const WH_PLOT_TERM=/(?:ال)?(?:أرض|ارض)|قطع[ةه]|(?:ال)?صك|(?:ال)?موقع|plot|land|\bsite\b/gi;
/* «عرضه ١٦٠ م وعمقه ١٠٠ م»، «عرض مبناه ١٦٠ م وعمقه ١٠٠ م»، «أرض عرضها ٢٠٠ م وعمقها ١٢٠ م»:
   العرض ثم العمق بالكلمات يُقرأ كـ«١٦٠×١٠٠» في موضعه، ولمن هو بما قبله (المراجعة ٠٨). */
const WH_WIDTH_DEPTH=new RegExp('(?<![\\u0621-\\u064A\\u0671-\\u06D3])(ب?عرض(?:ه|ها)?(?:\\s+(?:ال)?(?:مبنى|مبناه|مستودع|أرض|ارض|قطعة|قطعه|موقع))?)'
  +'\\s*(\\d{1,4}(?:\\.\\d+)?)\\s*(?:م|متر|مترا|m)?\\s*[،,]?\\s*و\\s*ب?عمق(?:ه|ها)?\\s*(\\d{1,4}(?:\\.\\d+)?)(?!\\.?\\d)','g');
/* `store`: مقاس «مستودع» نفسه («وأبغى عليها مستودع 40×60»)، لا ساحته ولا غرفة فيه («مستودع مع ساحة 60×30»). */
const WH_STORE_SIZE=new RegExp('(?<!(?:أرض|ارض|موقع|قطع[ةه])\\s+(?:ال)?)(?:مستودع|هنجر|هنقر|مخزن)(?!ين|ات)[ء-ي]*(?:\\s+(?!و(?!احد)|في|له|عند|داخل|جو|قدام|ي(?!كون)|مع(?![دز])'
  +'|ب(?!مقاس|مساح|[أا]بعاد|عرض|طول|ضائع|ارد|ناء)|(?:ال|لل?)?(?:[أا]مام|خلف|جنب|حول|ساح|حوش|فنا|غرف|مك[تا]|مظل|[أا]رصف|رصيف|منحدر|منا?طق|موا?قف|ملحق|سكن|مصل|صال|دورا|[أا]?قس))[ء-ي]+){0,3}\\s*$');
function warehousePairs(t){
  return [...t.matchAll(/(\d{1,4}(?:\.\d+)?)\s*(?:م|متر|مترا|m)?\s*(?:[×xX*]|في)\s*(\d{1,4}(?:\.\d+)?)/g)].map(m=>({w:+m[1],d:+m[2],at:m.index,lead:''}))
    .concat([...t.matchAll(WH_WIDTH_DEPTH)].map(m=>({w:+m[2],d:+m[3],at:m.index,lead:m[1]})))
    .map(({w,d,at,lead})=>{
      const before=(t.slice(Math.max(0,at-40),at)+lead).replace(/[:：]\s*\n/g,' ').split(/[.\n؟?!؛;،,]/).pop();
      let owner=null,last=-1;
      for(const [re,role] of [[WH_BLDG_TERM,'building'],[WH_PLOT_TERM,'plot']]) for(const x of before.matchAll(re)) if(x.index>last){last=x.index;owner=role;}
      return {w,d,at,owner,store:owner!=='building'&&Math.min(w,d)>=8&&WH_STORE_SIZE.exec(before)?.index>last};
    });
}
/* مقاس الوصف يغلب مقاس الحقل، ما لم يختر الزائر الحقل، ويُقال أيّهما اعتُمد. */
const whPick=(form,notes)=>(text,field,key,label)=>{
  if(text&&field&&(text.w!==field.w||text.d!==field.d)){
    if(form?.prefer?.[key]==='form') return field;
    notes.push('وصفك يذكر '+label+' '+text.w+'×'+text.d+' م والحقل '+field.w+'×'+field.d+' م؛ اعتمدنا الوصف.');
  }
  return text||field;};
function warehouseDimensions(txt,form,W,D){
  const t=whText(txt), found={building:[],plot:[]}, unclear=[], out={building:null,plot:null,notes:[]};
  const pairs=warehousePairs(t), own=pairs.filter(v=>v.store);
  for(const {w,d,owner,store} of pairs)
    if(owner) found[owner].push({w,d,store}); else if(Math.min(w,d)>=15) unclear.push({w,d});
  // «أرض 60×100 وأبغى عليها مستودع 40×60»: مقاسان لاثنين، لا مقاسان للأرض. و«باب 5×6» ليس مقاس أرض ولا مبنى.
  const kinds=list=>[...new Set(list.map(v=>v.w+'×'+v.d))], ground=found.plot.filter(v=>!v.store);
  if(ground.length&&!found.building.length&&kinds([...ground,...own]).length>1){found.building=own;found.plot=ground;}
  const one=(all,label)=>{const large=all.filter(v=>Math.min(v.w,v.d)>=8), list=large.length?large:all, u=kinds(list);
    if(u.length>1) warehouseUnsupported('ذكرت أكثر من مقاس لـ'+label+' ('+u.join(' و')+' م). اذكر مقاساً واحداً.');
    return list.length?{w:list[0].w,d:list[0].d,source:'text'}:null;};
  const num=v=>{const n=+v;return Number.isFinite(n)&&n>0?n:undefined;};
  const fb=form&&num(form.width)&&num(form.depth)?{w:num(form.width),d:num(form.depth),source:'form'}:null;
  const fp=form&&num(form.plotWidth)&&num(form.plotDepth)?{w:num(form.plotWidth),d:num(form.plotDepth),source:'form'}:null;
  let b=one(found.building,'المبنى'), p=one(found.plot,'الأرض');
  const same=(x,y)=>Boolean(x&&y&&x.w===y.w&&x.d===y.d);
  for(const u of unclear){
    if(same(u,b)||same(u,p)) continue;
    if(!b&&same(u,fb)){b=fb;continue;} if(!p&&same(u,fp)){p=fp;continue;}
    warehouseAsk('هل '+u.w+'×'+u.d+' م أبعاد الأرض أم أبعاد المبنى نفسه؟ إن كانت الأرض نترك منها ساحة للشاحنات أمام الأرصفة، وإن كانت المبنى نبنيه بهذا المقاس.',['dimension_owner'],
      ['الأرض '+u.w+'×'+u.d,'المبنى '+u.w+'×'+u.d]);
  }
  const pick=whPick(form,out.notes);
  out.building=pick(b,fb,'width','المبنى'); out.plot=pick(p,fp,'plot','الأرض');
  if(!out.building&&!out.plot){
    if(form) warehouseAsk('اذكر أبعاد المبنى أو الأرض بالمتر، مثل «الأرض 80×50» أو «المبنى 60×40».',['building_or_plot_size']);
    out.plot={w:W,d:D,source:'argument'};
  }
  if(out.building&&out.plot&&(out.building.w>out.plot.w||out.building.d>out.plot.d))
    warehouseUnsupported('المبنى '+out.building.w+'×'+out.building.d+' م أكبر من الأرض '+out.plot.w+'×'+out.plot.d+' م. صحّح أحد المقاسين.');
  return out;
}
/* وصفٌ لا يسمّي قسماً يُعرض له النموذج الجاهز: على أرضه، أو بمقاس مبناه إن لم يذكر أرضاً. ومقاسٌ وحيد بلا «الأرض»
   أو «المبنى» يُعدّ أرضاً. ولا يوقفه مقاس ثانٍ: يُحفظ ما ذكره ليُقال ما لم يُستعمل منه (core/local-apartment.mjs sampleDrawn). */
function warehouseSample(txt,form,W,D,opt){
  const box=(w,d)=>+w>0&&+d>0?{w:+w,d:+d,source:'form'}:null, same=(a,b)=>Boolean(a&&b)&&a.w===b.w&&a.d===b.d;
  const fits=(a,b)=>a.w<=b.w&&a.d<=b.d||a.w<=b.d&&a.d<=b.w, notes=[], pick=whPick(form,notes);
  const said=warehousePairs(whText(txt)).filter(p=>Math.min(p.w,p.d)>=(p.owner||p.store?8:15)).sort((a,b)=>a.at-b.at);
  let land=pick(said.find(p=>p.owner==='plot'&&!p.store)||null,box(form?.plotWidth,form?.plotDepth),'plot','الأرض');
  let own=pick(said.find(p=>p.owner==='building')||null,box(form?.width,form?.depth),'width','المبنى');
  const store=!own&&said.find(p=>p.store&&!same(p,land)), bare=said.find(p=>!p.owner&&!p.store);
  const assumed=!land&&!own&&(store&&bare&&fits(store,bare)?bare:said.find(p=>p.store||!p.owner))||null;
  if(store&&(land||assumed===bare)) own=store;
  if(assumed) land=assumed;
  if(own&&land&&!fits(own,land)) warehouseUnsupported('المبنى '+own.w+'×'+own.d+' م أكبر من الأرض '+land.w+'×'+land.d+' م. صحّح أحد المقاسين.');
  const ground=land||(own?{w:own.w,d:own.d<25?own.d:own.d+2*WH_DEF.apron_m}:{w:W,d:D});
  const model=warehouseModel(ground.w,ground.d,opt), used=land&&model.site.w===land.w&&model.site.d===land.d;
  const others=said.filter((p,i)=>!same(p,land)&&!same(p,own)&&said.findIndex(q=>same(p,q))===i).map(p=>[p.w,p.d]);
  Object.assign(model.meta.acs_warehouse,{plot_source:used?land.source||'text':'sample',
    said:{building:own?[own.w,own.d]:null,plot:land?[land.w,land.d]:null,assumed:Boolean(assumed),others,notes}});
  return model;
}
/* تحويل غرفة من الإطار القانوني (الاستلام شمالاً) إلى الإطار الفعلي بعدد أرباع دورة
   مع عقارب الساعة. نفس اصطلاح orientedPoint في المخطط السكني المحلي. */
function whPt(x,z,t,Wc,Dc){ return [[x,z],[Dc-z,x],[Wc-x,Dc-z],[z,Wc-x]][t]; }
function whRect(r,t,Wc,Dc){
  const p=whPt(r[0],r[1],t,Wc,Dc), q=whPt(r[0]+r[2],r[1]+r[3],t,Wc,Dc);
  return [Math.min(p[0],q[0]),Math.min(p[1],q[1]),Math.abs(q[0]-p[0]),Math.abs(q[1]-p[1])];
}
const whEdge=(e,t)=>WH_EDGES[(WH_EDGES.indexOf(e)+t)%4];
const whQ=v=>+(+v).toFixed(3);
const arN=(n,one,two,few,many)=>n===1?one:n===2?two:n<=10?n+' '+few:n+' '+many;
function whOrientRoom(room,t,Wc,Dc){
  if(!t) return room;
  const [rx,rz,rw,rd]=room.rect, nr=whRect(room.rect,t,Wc,Dc), odd=t%2===1;
  const onEdge=(e,off)=>{const p=e==='N'?[rx+off,rz]:e==='S'?[rx+off,rz+rd]:e==='W'?[rx,rz+off]:[rx+rw,rz+off];return whPt(p[0],p[1],t,Wc,Dc);};
  const along=(e,p)=>(e==='N'||e==='S')?p[0]-nr[0]:p[1]-nr[1];
  const vec=v=>[[v[0],v[1]],[-v[1],v[0]],[-v[0],-v[1]],[v[1],-v[0]]][t];
  const out={...room,rect:nr.map(whQ)};
  for(const key of ['doors','windows']) if(Array.isArray(room[key]))
    out[key]=room[key].map(o=>{const ne=whEdge(o.edge,t);return {...o,edge:ne,offset:whQ(along(ne,onEdge(o.edge,o.offset)))};});
  if(Array.isArray(room.docks)) out.docks=room.docks.map(o=>{const ne=whEdge(o.edge,t),n=o.count||1;
    const offs=[...Array(n)].map((_,i)=>along(ne,onEdge(o.edge,o.offset+o.pitch*i)));return {...o,edge:ne,offset:whQ(Math.min(...offs))};});
  const rectItem=(o,lane)=>{const r=whRect([rx+o.x,rz+o.z,o.w,o.d],t,Wc,Dc);
    const it={...o,x:whQ(r[0]-nr[0]),z:whQ(r[1]-nr[1]),w:whQ(r[2]),d:whQ(r[3])};
    if(o.dir&&odd) it.dir=o.dir==='x'?'z':'x';
    if(lane&&o.dir){const v=vec(o.dir==='z'?[0,1]:[1,0]); if(v[0]<0||v[1]<0) it.reverse=!o.reverse;}
    return it;};
  if(Array.isArray(room.racks)) out.racks=room.racks.map(o=>rectItem(o,false));
  if(Array.isArray(room.lanes)) out.lanes=room.lanes.map(o=>rectItem(o,true));
  if(Array.isArray(room.stations)) out.stations=room.stations.map(S=>{
    const K=STA_DEF[S.kind]||STA_DEF.pack, w=+S.w||K.w, d=+S.d||K.d, p=+S.pitch||K.pitch, n=S.count||1, dz=S.dir==='z';
    const bb=dz?[rx+S.x,rz+S.z,w,p*(n-1)+d]:[rx+S.x,rz+S.z,p*(n-1)+w,d], r=whRect(bb,t,Wc,Dc);
    return {...S,x:whQ(Math.max(0.05,r[0]-nr[0])),z:whQ(Math.max(0.05,r[1]-nr[1])),dir:odd?(dz?'x':'z'):(dz?'z':'x'),
      w:odd?d:w,d:odd?w:d};});
  if(Array.isArray(room.points)) out.points=room.points.map(o=>{const p=whPt(rx+o.x,rz+o.z,t,Wc,Dc);return {...o,x:whQ(p[0]-nr[0]),z:whQ(p[1]-nr[1])};});
  if(Array.isArray(room.furniture)) out.furniture=room.furniture.map(o=>{const p=whPt(rx+o.x,rz+o.z,t,Wc,Dc);
    return {...o,x:whQ(p[0]-nr[0]),z:whQ(p[1]-nr[1]),w:odd?o.d:o.w,d:odd?o.w:o.d};});
  if(Array.isArray(room.walls)) out.walls=room.walls.map(e=>whEdge(e,t));
  return out;
}
/* أبواب الأفراد ومخارج الطوارئ فتحاتٌ حقيقية في الجدار الخارجي — لا لافتات.
   العدد والمواقع افتراض أوّلي يحدّده مختص الدفاع المدني. */
function whShellDoors(env,rooms,entrance){
  const [ex,ez,ew,ed]=env.rect, doors=[], signs=[];
  const span=e=>(e==='N'||e==='S')?[ex,ex+ew]:[ez,ez+ed];
  const line=e=>({N:ez,S:ez+ed,W:ex,E:ex+ew})[e];
  const blocked={N:[],S:[],E:[],W:[]};
  for(const room of rooms){
    if(room===env||!Array.isArray(room.docks)) continue;
    const [rx,rz,rw,rd]=room.rect;
    for(const D of room.docks){
      const e=D.edge, fixed={N:rz,S:rz+rd,W:rx,E:rx+rw}[e];
      if(Math.abs(fixed-line(e))>0.02) continue;
      for(let i=0;i<(D.count||1);i++){const c=((e==='N'||e==='S')?rx:rz)+D.offset+D.pitch*i,w=(D.width||3)/2+0.6;blocked[e].push([c-w,c+w]);}
    }
  }
  const inside=(e,u)=>{const p=e==='N'?[u,ez+0.5]:e==='S'?[u,ez+ed-0.5]:e==='W'?[ex+0.5,u]:[ex+ew-0.5,u];
    return rooms.find(r=>r!==env&&p[0]>r.rect[0]&&p[0]<r.rect[0]+r.rect[2]&&p[1]>r.rect[1]&&p[1]<r.rect[1]+r.rect[3]);};
  const free=(e,u,w)=>{const [s0,s1]=span(e);return u-w/2>=s0+0.3&&u+w/2<=s1-0.3&&
    blocked[e].every(([a,b])=>u+w/2<=a||u-w/2>=b);};
  const add=(id,e,u,name)=>{const w=WH_DEF.door_w_m;doors.push({id,name,edge:e,offset:whQ(u-span(e)[0]),width:w,height:WH_DEF.door_h_m,material:'door'});
    blocked[e].push([u-w/2-2,u+w/2+2]);
    const p=e==='N'?[u-ex,0.4]:e==='S'?[u-ex,ed-0.4]:e==='W'?[0.4,u-ez]:[ew-0.4,u-ez];
    signs.push({type:'exit',x:whQ(p[0]),z:whQ(p[1]),height:WH_DEF.door_h_m+0.15});};
  if(entrance){
    const [rx,rz,rw,rd]=entrance.room.rect, e=entrance.edge;
    const u=(e==='N'||e==='S')?rx+rw/2:rz+rd/2;
    if(free(e,u,WH_DEF.door_w_m)) add('personnel_entrance',e,u,'مدخل الموظفين');
  }
  for(const e of WH_EDGES){
    const [s0,s1]=span(e);
    for(const target of [s0+3,s1-3]){
      for(let k=0;k<=40;k++){
        const u=target+(target<(s0+s1)/2?1:-1)*k*0.5, room=inside(e,u);
        if(!free(e,u,WH_DEF.door_w_m)||!room||(room.walls&&room.walls!=='none')||room.id==='forklift_parking') continue;
        add('exit_'+e+'_'+(doors.length+1),e,u,doors.length?'مخرج طوارئ':'مدخل الموظفين'); break;
      }
    }
  }
  return {doors,signs};
}
/* الحدّ الأدنى للعمق والعرض ووزن التوزيع لكل نوع منطقة (افتراض تخطيطي معلن). */
function whRackSpec(kind,A){
  const K={pallet:[1.1,A,4],shelf:[0.6,1.6,5],bin:[0.45,1.2,6],flow:[1.2,1.8,4],cage:[1.0,1.2,2]}[kind]||[0.6,1.6,4];
  return {depth:K[0],aisle:K[1],levels:K[2]};
}
function whZoneNeed(f,C,LW){
  if(f.kind==='dock') return {d:Math.max(7,(LW||3.4)+3.6),w:Math.max(6,(f.dockCount-1)*WH_DEF.dock_min_pitch_m+WH_DEF.dock_w_m+2),wt:1};
  if(f.kind==='rack'){const s=whRackSpec(f.rack,C);
    if(f.rows) return {d:whRowsDepth(f,C)+1.2,w:2*C+5.4,wt:1};    // الصفوف المطلوبة كلها، لا أقل
    return {d:2*s.depth+s.aisle+1.2,w:2*C+5.4,wt:f.rack==='pallet'?3:2};}
  if(f.kind==='pick') return {d:5,w:2*C+5.4,wt:1.5};
  return {d:4,w:6,wt:1};
}
/* صفوف رفوف مقسومة إلى كتل بممرات عرضية، وممرٌّ رئيسي بعرض ممر الرافعة عند طرفي
   صالة التشغيل في كل شريط، فتدخل الرافعة كل ممر بين صفّين. */
function whRackBlocks(w,depthAvail,cl0,cl1,cross,base,laneKind,laneDepth){
  const usable=w-cl0-cl1, racks=[], lanes=[];
  if(usable<2.7) return {racks,lanes};
  const n=Math.max(1,Math.ceil((usable+cross)/(WH_DEF.block_max_m+cross))), bl=(usable-(n-1)*cross)/n;
  for(let i=0;i<n;i++) racks.push(Object.assign({x:whQ(cl0+i*(bl+cross)),z:0.6,w:whQ(bl),d:whQ(depthAvail),dir:'x'},base));
  for(let i=1;i<n;i++) lanes.push({kind:laneKind,x:whQ(cl0+i*bl+(i-1)*cross),z:0,w:whQ(cross),d:whQ(laneDepth),dir:'z',arrow:false});
  return {racks,lanes};
}
/* المراجعة ٠٦: «تجهيز» قرب «شحن» تجهيزٌ للصادر، و«تجهيز الوارد/الاستلام» وحده تجهيز الوارد.
   و«شحن الرافعات/البطاريات» شحنُ بطارياتها لا شحنُ البضاعة: يُخفى «شحن» فيها عن قراءة الشحن
   والأرصفة، وتصير مواقفَ للرافعات. ومواقف الرافعات منطقةٌ صغيرة بجانب المسار لا داخل ممر. */
const WH_IN_PREP_RE=/(?:تجهيز|staging)\s*(?:لل|ال|ل)?(?:وارد|استلام|مستلم)|(?:inbound|receiving)\s+staging/iy;
const WH_CHARGE_RE=/(?:شحن|شواحن|شاحن)(?=\s*(?:لل|ل|ال)?(?:رافع|بطاري|فورك))/g;
// «مواقف الرافعات»، «موقف لرافعتين»، «مواقف ٤ رافعات»، «شحن الرافعات/البطاريات»، «forklift parking/charging»
const WH_PARK_RE=new RegExp('(?:مواقف|موقف|ركن)\\s*(?:(?:\\d{1,2}|'+Object.keys(AR_NUM).sort((a,b)=>b.length-a.length).join('|')+')\\s+)?(?:لل|ل|ال)?(?:رافع|فورك)'
  +'|(?:شحن|شواحن|شاحن)\\s*(?:لل|ل|ال)?(?:رافع|بطاري|فورك)|forklifts?\\s+(?:parking|charging)|(?:parking|charging)\\s+(?:for\\s+)?(?:the\\s+)?forklifts?|battery\\s+charging','i');
function whMaskCharging(t){ return t.replace(WH_CHARGE_RE,m=>' '.repeat(m.length)); }
// Equipment count belongs to the noun. «ممر الرافعات ٤ م» measures an aisle.
// An answer appended to the original brief resolves the plural once.
function whFleet(t,cmap){
  const counts=new Set(), words=Object.keys(AR_NUM).join('|');
  const number=new RegExp('(?<![\\p{L}\\p{N}.×])(?:و|ب|ل)?(\\d+(?:\\.\\d+)?|'+words+')\\s*$','u');
  const names=/(?<![\p{L}\p{N}])(?:و|ب|ل)?(?:ال|ل)?(رافع(?:ة|ه|ات|تان|تين)|forklifts?)(?![\p{L}\p{N}])/giu;
  let plural=false, excluded=false;
  for(const m of t.matchAll(names)){
    const head=t.slice(Math.max(0,m.index-48),m.index), tail=t.slice(m.index+m[0].length,m.index+m[0].length+42);
    const noun=m[1].toLowerCase(), count=number.exec(head);
    const except=/(?:إلا|الا|باستثناء|except)\s*(?:\d+\s*)?$/iu.test(head);
    if (!count && (/(?:ممر(?:ات)?|شحن|شواحن|مسار(?:ات)?|حرك[ةه]|لشحن|aisles? for|charging)\s*$/i.test(head)
        || /^\s+(?:parking|aisles?|lanes?|charging|routes?)\b/i.test(tail))) continue;
    if(negatedAt(cmap,m.index)&&!except){ excluded=true; continue; }
    if(except) excluded=false;
    const following=/^\s*(?:عددها|بعدد|[:=])?\s*(\d+(?:\.\d+)?)(?!\d|\.\d|\s*(?:طن|متر|م(?![ء-ي])|tons?\b|m\b|[×x]))/iu.exec(tail);
    if(count) counts.add(AR_NUM[count[1]]??Number(count[1]));
    else if(following && /(?:عدد|count)\s*$/i.test(head)) counts.add(Number(following[1]));
    else if(/(?:تين|تان)$/.test(noun)) counts.add(2);
    else if(noun==='رافعات'||noun==='forklifts') plural=true;
    else counts.add(1);
  }
  const count=counts.size?[...counts][0]:null;
  const conflict=counts.size>1 || (count!==null&&(excluded||!Number.isInteger(count)||count<1||count>SCENE_LIMITS.max_object_count));
  return {count,conflict,unknown:plural&&count===null,excluded};
}
/* مواقف الرافعات إن طُلبت: عددها الملاصق لها («موقف لرافعتين»، «مواقف ٣ رافعات») أو عدد
   الرافعات المذكور في الوصف، وإلا اثنان افتراضاً معلناً. */
function whParking(t,cmap){
  const re=new RegExp(WH_PARK_RE.source,'ig'); let m, sawNeg=false, at=-1;
  while((m=re.exec(t))!==null){ if(negatedAt(cmap,m.index)) sawNeg=true; else { at=m.index; break; } }
  if(at<0) return sawNeg?{excluded:true}:null;
  const clause=whClauseAt(t,at), charging=/شحن|شواحن|شاحن|بطاري|charg/i.test(clause);
  const words=Object.keys(AR_NUM).sort((a,b)=>b.length-a.length).join('|');
  const count=c=>{
    if(/(?:رافعت|موقف)(?:ين|ان)(?![ء-يٱ-ۓ])/.test(c)) return 2;
    const g=c.match(new RegExp('(?:^|[^\\d.])(\\d{1,2})\\s*(?:مواقف|موقف|رافعات|رافعة|رافعه|forklifts?)|(?:^|\\s)(?:و|ب|ل)?('+words+')\\s+(?:مواقف|رافعات)','i'));
    if(g) return g[1]!=null?+g[1]:AR_NUM[g[2]];
    return null;};
  let n=count(clause), source='brief';
  if(n==null) for(const s of whClauses(t)){ if(!/رافع|forklift/i.test(s)||negatedAt(cmap,t.indexOf(s))) continue; n=count(s); if(n!=null) break; }
  if(n==null||n<1){ n=2; source='assumption'; }
  if(n>20) warehouseAsk('يتّسع التوزيع المحلي لعشرين موقف رافعة كحد أقصى. راجع عدد المواقف أو اطلب توزيعًا خاصًا.',['forklift_parking']);
  return {count:n, count_source:source, charging, clause};
}
/* مسار المناولة (المراجعة ٠٦): أرصفة الاستلام ← الفحص ← التخزين ← الالتقاط وتجهيز الشحن ←
   أرصفة الصادر، ما في المخطط منها بهذا الترتيب. مرحلتان متتاليتان متصلتان إذا تشاركت منطقتان
   منهما حافةً مفتوحة لا تقل عن عرض الممر، أو وصل بينهما ممر رافعات؛ وكل منطقة مناولة على هذا
   المسار الواحد. وأضيق عرض صافٍ يُقاس بين ما يحدّ كل ممر رافعات: الجدران (نصف سماكتها)
   والرفوف والمحطات والسيور. توأمه warehouse_planning.handling_route. */
const WH_ROUTE_EPS=0.02;
function whRouteStage(r){
  const role=String(r.role||'').trim().toLowerCase(), docked=Array.isArray(r.docks)&&r.docks.length>0;
  if(docked) return role==='receiving'||role==='inbound'?0:role==='shipping'||role==='dispatch'||role==='outbound'?4:-1;
  if(role==='qc') return r.id==='returns'?-1:1;
  if(role==='storage'||role==='shelf'||role==='bin') return 2;
  if(role==='picking'||role==='wave'||role==='zone_pick'||role==='dispatch') return 3;
  return -1;
}
// ضلعٌ مفتوح كما يرسمه العارض (buildRoom): بلا جدران محدّدة تُفتح منطقة المستودع وتُغلق الغرف الإدارية
function whOpenEdge(r,e){ const w=r.walls==null?(r.role&&!ADMIN_ROLES[r.role]?'none':'full'):r.walls;
  return w==='none'||w==='line'||(Array.isArray(w)&&!w.includes(e)); }
// طول الحدّ المشترك بين مستطيلين متلاصقين، مع ضلع كلٍّ منهما عليه
function whContact(a,b){
  const e=WH_ROUTE_EPS, ox=Math.min(a[0]+a[2],b[0]+b[2])-Math.max(a[0],b[0]), oz=Math.min(a[1]+a[3],b[1]+b[3])-Math.max(a[1],b[1]);
  if(Math.abs(a[0]+a[2]-b[0])<e&&oz>e) return [oz,'E','W'];
  if(Math.abs(b[0]+b[2]-a[0])<e&&oz>e) return [oz,'W','E'];
  if(Math.abs(a[1]+a[3]-b[1])<e&&ox>e) return [ox,'S','N'];
  if(Math.abs(b[1]+b[3]-a[1])<e&&ox>e) return [ox,'N','S'];
  return [0,null,null];
}
function whOverlaps(a,b){
  return Math.min(a[0]+a[2],b[0]+b[2])-Math.max(a[0],b[0])>WH_ROUTE_EPS&&Math.min(a[1]+a[3],b[1]+b[3])-Math.max(a[1],b[1])>WH_ROUTE_EPS;
}
function whHandlingRoute(rooms,opt){
  opt=opt||{}; const L=+opt.lane_m||3.4, t=+opt.wall_t||0, e=WH_ROUTE_EPS;
  const list=(Array.isArray(rooms)?rooms:[]).filter(r=>r&&Array.isArray(r.rect)&&r.rect.length===4&&r.rect.every(Number.isFinite));
  const items=(r,k)=>Array.isArray(r[k])?r[k].filter(o=>o&&typeof o==='object'):[];
  // المواضع كما يرسمها العارض (buildLanes/buildStations): ممرٌّ بلا نوع ممرُّ رافعات
  const at=(r,o,w,d,o0)=>[r.rect[0]+acsPlace(o.x,o0||0),r.rect[1]+acsPlace(o.z,o0||0),w,d];
  const lanes=[], blocks=[];
  for(const r of list){
    for(const o of items(r,'lanes')){
      const k=o.kind||'forklift', rect=at(r,o,+o.w||2.5,+o.d||2.5);
      if(k==='forklift') lanes.push({room:r.id,rect,dir:o.dir==='z'?'z':'x'});
      else if(k==='conveyor') blocks.push({rect});
    }
    for(const o of items(r,'racks')) blocks.push({rect:at(r,o,+o.w||0,+o.d||0)});
    for(const S of items(r,'stations')){
      const K=STA_DEF[S.kind]||STA_DEF.pack, w=+S.w||K.w, d=+S.d||K.d, p=+S.pitch||K.pitch,
            n=Math.max(1,Math.min(SCENE_LIMITS.max_stations_per_room,Math.floor(+S.count||1)));
      blocks.push({rect:S.dir==='z'?at(r,S,w,p*(n-1)+d,0.6):at(r,S,p*(n-1)+w,d,0.6)});
    }
    // جدارٌ موازٍ لممر يضيّقه بنصف سماكته؛ والجدار عند طرف الممر نهايته لا تضييق له
    if(t>0) for(const E of WH_EDGES) if(!whOpenEdge(r,E)){
      const [x,z,w,d]=r.rect;
      blocks.push({wall:E==='N'||E==='S'?'x':'z',rect:E==='N'?[x,z-t/2,w,t]:E==='S'?[x,z+d-t/2,w,t]:E==='W'?[x-t/2,z,t,d]:[x+w-t/2,z,t,d]});
    }
  }
  // العرض الصافي لممر: أعرض فسحة عبره بعد طرح ما يدخل فيه
  const clear=ln=>{
    const [x,z,w,d]=ln.rect, acrossZ=ln.dir==='x';
    let segs=[acrossZ?[z,z+d]:[x,x+w]];
    for(const {rect:b,wall} of blocks){
      if((wall&&wall!==ln.dir)||!whOverlaps(ln.rect,b)) continue;
      const c0=acrossZ?b[1]:b[0], c1=acrossZ?b[1]+b[3]:b[0]+b[2];
      segs=segs.flatMap(([s0,s1])=>{
        if(c1<=s0||c0>=s1) return [[s0,s1]];
        const out=[]; if(c0>s0) out.push([s0,c0]); if(c1<s1) out.push([c1,s1]); return out;});
    }
    return segs.reduce((m,[s0,s1])=>Math.max(m,s1-s0),0);
  };
  const side=r=>Math.min(r[2],r[3]);
  const zones=list.filter(r=>whRouteStage(r)>=0);
  const reach=(ln,z)=>{ if(whOverlaps(ln.rect,z.rect)) return true;
    const [c,,ez]=whContact(ln.rect,z.rect); return c>=side(ln.rect)-e&&whOpenEdge(z,ez); };
  // ممرات الرافعات المتلامسة مكوّنٌ واحد
  const comp=lanes.map((_,i)=>i), find=i=>comp[i]===i?i:(comp[i]=find(comp[i]));
  for(let i=0;i<lanes.length;i++) for(let j=i+1;j<lanes.length;j++){
    const a=lanes[i].rect, b=lanes[j].rect;
    if(whOverlaps(a,b)||whContact(a,b)[0]>=Math.min(side(a),side(b))-e) comp[find(i)]=find(j);
  }
  const widths=lanes.map(clear);
  const groups=new Map();
  lanes.forEach((ln,i)=>{const g=find(i); if(!groups.has(g)) groups.set(g,{lanes:[],zones:new Set()}); groups.get(g).lanes.push(i);
    for(const z of zones) if(reach(ln,z)) groups.get(g).zones.add(z.id);});
  const link=(a,b)=>{
    let best=null;
    const [c,ea,eb]=whContact(a.rect,b.rect);
    if(c>=L-e&&whOpenEdge(a,ea)&&whOpenEdge(b,eb)) best={from:a.id,to:b.id,via:'edge',width_m:whQ(c)};
    if(!best) for(const g of groups.values()) if(g.zones.has(a.id)&&g.zones.has(b.id)){
      const w=whQ(Math.min(...g.lanes.map(i=>widths[i])));
      if(!best||w>best.width_m) best={from:a.id,to:b.id,via:'lane',width_m:w,lanes:g.lanes};
    }
    return best;
  };
  const stages=[0,1,2,3,4].map(s=>zones.filter(z=>whRouteStage(z)===s)).filter(s=>s.length);
  const links=[], breaks=[], used=new Set();
  for(let i=0;i+1<stages.length;i++){
    let best=null;
    for(const a of stages[i]) for(const b of stages[i+1]){ const k=link(a,b); if(k&&(!best||k.width_m>best.width_m)) best=k; }
    if(best){ (best.lanes||[]).forEach(j=>used.add(j)); delete best.lanes; links.push(best); }
    else { links.push(null); breaks.push({from:stages[i].map(z=>z.id),to:stages[i+1].map(z=>z.id)}); }
  }
  // كل منطقة مناولة على المسار نفسه
  const zc=zones.map((_,i)=>i), zf=i=>zc[i]===i?i:(zc[i]=zf(zc[i]));
  for(let i=0;i<zones.length;i++) for(let j=i+1;j<zones.length;j++){
    if(link(zones[i],zones[j])) zc[zf(i)]=zf(j);
  }
  const root=zones.length?zf(zones.indexOf(stages[0][0])):-1;
  const unreached=zones.filter((z,i)=>zf(i)!==root).map(z=>z.id);
  const inZone=new Set(zones.map(z=>z.id));
  const ws=links.filter(Boolean).map(k=>k.width_m).concat(lanes.map((ln,i)=>inZone.has(ln.room)||used.has(i)?widths[i]:Infinity));
  const narrow=ws.length?Math.min(...ws):Infinity;
  return {connected:!breaks.length&&!unreached.length,lane_m:whQ(L),
    min_clear_m:Number.isFinite(narrow)?whQ(narrow):null,
    stages:stages.map(s=>s.map(z=>z.id)),links,breaks,unreached};
}
function warehouseFromText(txt, W, D, opt){
  opt=opt||{}; const t=whText(txt);
  W=acsSpan(W,100,20,'text.site_w'); D=acsSpan(D,60,15,'text.site_d');
  const found=[], excluded=[], cmap=clauseMap(t);
  const fleet=whFleet(t,cmap);
  if(fleet.conflict)
    warehouseAsk('ما العدد الإجمالي للرافعات؟ اكتب عددًا صحيحًا واحدًا أو اكتب «بدون رافعات».',['forklift_count']);
  // «شحن الرافعات» شحن بطارياتها: لا يُقرأ تجهيزاً للشحن ولا جهةً أو أرصفةً للشحن (المراجعة ٠٦)
  const tz=whMaskCharging(t);
  for(const Zd of ZONE_LIB){
    const re=new RegExp(Zd.re.source,'ig');
    let m, positive=null, sawNeg=false;
    while((m=re.exec(tz))!==null){
      if(negatedAt(cmap,m.index)) sawNeg=true; else { positive=m.index; break; }
    }
    if(positive===null){ if(sawNeg) excluded.push(Zd.ar); continue; }
    found.push(Object.assign({}, Zd, {clause:whClauseAt(t,positive)}));
  }
  // «تجهيز» غير الموصوف بالوارد («تجهيز الطلبات»، «منطقة تجهيز وشحن») تجهيزٌ للصادر. بلا كلمة
  // شحن في الوصف لا يُخترع له رصيف صادر (prepOnly).
  if(!found.some(f=>f.id==='dispatch')) for(const m of tz.matchAll(/تجهيز|staging/gi)){
    WH_IN_PREP_RE.lastIndex=m.index;
    if(negatedAt(cmap,m.index)||WH_IN_PREP_RE.test(tz)) continue;
    const Zd=ZONE_LIB.find(z=>z.id==='dispatch'), order=z=>ZONE_LIB.findIndex(x=>x.id===z.id);
    const at=found.findIndex(f=>order(f)>order(Zd));
    found.splice(at<0?found.length:at,0,Object.assign({},Zd,{clause:whClauseAt(t,m.index),prepOnly:true}));
    break;
  }
  // A yard requested inside a stated lot cannot silently become an extra
  // strip outside the lot, or disappear in the caller's example fallback.
  const insideYard=/ساح[ةه]\s+داخل\s+(?:ال)?[أا]رض|yard\s+inside\s+(?:the\s+)?plot/i.test(t);
  if(!found.length && insideYard)
    warehouseAsk('طلبت ساحة داخل الأرض. حدّد عمق الساحة وجهتها وأرصفة الاستلام أو الشحن المطلوبة، حتى نحسب المساحة المتاحة للمبنى داخل الأرض.',['yard']);
  if(!found.length && (fleet.unknown||fleet.count||warehouseClearHeight(t)!=null))
    warehouseAsk('ما مناطق التشغيل المطلوبة داخل المستودع؟ حدّدها حتى نراجع مساحة المعدات والارتفاع دون الرجوع إلى المثال.',['zones']);
  if(!found.length) return null;
  const cold=found.find(f=>f.id==='cold_storage'), pal=found.find(f=>f.id==='pallet_storage');
  if(cold&&pal&&/مستودع|warehouse/i.test(cold.clause)){ found.splice(found.indexOf(pal),1); cold.ar='تخزين بالتات مبرّد'; }
  const rackRows=whRackRows(t,cmap), rowsZone=rackRows==null?null:found.find(f=>f.kind==='rack'&&f.rack==='pallet')||found.find(f=>f.kind==='rack');
  if(rowsZone) rowsZone.rows=rackRows;
  const facts=warehouseBriefFacts(tz), assumptions=[], cov=[], dims=warehouseDimensions(t,opt.form,W,D);
  const assume=s=>{if(!assumptions.includes(s)) assumptions.push(s);};
  const hasZone=id=>found.some(f=>f.id===id&&!f.prepOnly);
  const hasRecv=hasZone('inbound_docks')||facts.receiving.dockMentioned||facts.receiving.side!=null;
  const hasShip=hasZone('outbound_docks')||hasZone('dispatch')||hasZone('lastmile')||hasZone('wrapping')||facts.shipping.mentioned;
  if(hasRecv&&!hasZone('inbound_docks')) found.push(Object.assign({},ZONE_LIB.find(z=>z.id==='inbound_docks'),{clause:''}));
  if(hasShip&&!hasZone('outbound_docks')) found.push(Object.assign({},ZONE_LIB.find(z=>z.id==='outbound_docks'),{clause:''}));
  // جهات وأعداد الأرصفة: ما قاله العميل، وإلا افتراض معلن.
  const recv={...facts.receiving}, ship={...facts.shipping};
  if(hasRecv){
    if(!recv.side){ recv.side=ship.side?WH_EDGES[(WH_EDGES.indexOf(ship.side)+2)%4]:'N';
      assume('افتراض: جهة الاستلام '+WH_SIDE_AR[recv.side]+' لأنها لم تُذكر — حدّدها في الوصف.'); recv.sideAssumed=true; }
    if(recv.count==null){ recv.count=1; recv.countAssumed=true; assume('افتراض: رصيف استلام واحد لأن العدد لم يُذكر — اذكر عدد أرصفة الاستلام.'); }
  }
  if(hasShip){
    if(!ship.side) ship.sideAssumed=true;
    if(ship.count==null){ ship.count=1; ship.countAssumed=true; assume('افتراض: رصيف شحن واحد لأن العدد لم يُذكر — اذكر عدد أرصفة الشحن.'); }
  }
  const lim=SCENE_LIMITS.max_docks_per_room;
  for(const [r,l] of [[recv,'الاستلام'],[ship,'الشحن']]) if(r.count!=null&&(r.count<1||r.count>lim))
    warehouseUnsupported('عدد أرصفة '+l+' ('+r.count+') خارج المدى المدعوم 1–'+lim+'.');
  // المعدات والممرات والارتفاع والساحة
  const equipment=facts.equipment||'counterbalance';
  if(!facts.equipment) assume('افتراض: '+WH_EQUIP_AR.counterbalance+' لأن نوع الرافعة لم يُذكر؛ عرض الممر يتغيّر بنوعها — حدّد الموديل.');
  let A=facts.aisle||WH_DEF.aisle_m[equipment];
  if(!facts.aisle) assume('افتراض: ممر رفوف البالتات '+A+' م لـ'+WH_EQUIP_AR[equipment]+' — يؤكَّد من بيانات مصنّع الرافعة.');
  else if(A<WH_DEF.aisle_m[equipment]) assume('تنبيه: الممر المطلوب '+A+' م أضيق من الافتراض المعتاد لـ'+WH_EQUIP_AR[equipment]+' ('+WH_DEF.aisle_m[equipment]+' م) — تأكد من المصنّع.');
  const C=A;
  // ممرات الرافعات كلها (ممرات الأرصفة منها) بعرض الممر المذكور صافياً، وإلا 3.4 م كما كانت
  // (المراجعة ٠٦). والعرض الصافي بين الوجوه المشطّبة: عند جدار يُزاد نصف سماكته (0.25 م).
  const LW=facts.aisle||3.4, face=facts.aisle?0.125:0;
  const parking=whParking(t,cmap);
  if(fleet.unknown) assume('لم يُحدّد عدد الرافعات. لم نرسم رافعات افتراضية. اكتب عدد الرافعات المطلوب للمسودة.');
  if(fleet.count) assume('تمثيل الرافعات توضيحي. راجع أبعاد كل رافعة ومناورتها ومسافة الأمان من بيانات المصنّع.');
  if(parking&&parking.excluded) excluded.push('مواقف الرافعات');
  const park=parking&&!parking.excluded?{id:'forklift_parking',ar:parking.charging?'مواقف الرافعات وشحنها':'مواقف الرافعات',
    role:'charging',kind:'park',color:'#84cc16',count:parking.count,clause:parking.clause}:null;
  if(park&&parking.count_source==='assumption') assume('افتراض: موقفان للرافعات لأن عددها لم يُذكر — اذكر عدد الرافعات.');
  const heights=whHeights(t);
  if(heights.clear.length>1||heights.wall.length>1||(+opt.clear&&facts.clear!=null&&+opt.clear!==facts.clear))
    warehouseAsk('ورد أكثر من ارتفاع. ما الارتفاع الصافي المطلوب لصالة المستودع بالمتر؟',['clear_height']);
  const requestedClear=heights.clear[0]??(heights.wall.length?null:(+opt.clear||null));
  const H=heights.wall[0]??requestedClear??WH_DEF.clear_h_m;
  if(H<4||H>18||requestedClear!=null&&(requestedClear<4||requestedClear>18))
    warehouseAsk('يدعم هذا التوزيع ارتفاعًا من ٤ إلى ١٨ م. راجع الارتفاع المطلوب أو اطلب مراجعة متخصصة. لن نغيّر الارتفاع تلقائيًا.',['clear_height']);
  if(requestedClear!=null&&H<requestedClear)
    warehouseAsk('ارتفاع الجدار أقل من الارتفاع الصافي المطلوب. راجع القياسين قبل رسم المستودع.',['clear_height']);
  if(requestedClear!=null)
    assume('تعذّر التحقق من الارتفاع الصافي المطلوب '+requestedClear+' م. ارتفاع الجدار في المسودة '+H+' م. يلزم قياس الخلوص من الأرضية إلى أدنى عائق من السقف والإنشاء والخدمات.');
  else if(!heights.wall.length) assume('افتراض: ارتفاع الجدار '+H+' م. الارتفاع الصافي غير متحقق.');
  else assume('ارتفاع الجدار '+H+' م. حدّد الارتفاع الصافي المطلوب إذا كان يؤثر على التخزين.');
  const apron=facts.apron!=null?facts.apron:WH_DEF.apron_m;
  if(facts.apron==null&&(hasRecv||hasShip))
    assume('افتراض: ساحة شاحنات بعمق '+apron+' م أمام كل ضلع فيه أرصفة — يحددها مهندس المرور حسب نوع الشاحنة ومناورتها.');
  assume('الارتدادات النظامية غير مطبّقة: يحددها اشتراط البلدية للموقع.');
  // الاتجاه: يُحسب التخطيط والاستلام شمالاً ثم يُدار إلى جهته الفعلية.
  // The side asked for the offices («والمكاتب في الجهة الشرقية»), read from their own clause
  // (round 4, A: «المكاتب» was not read, and the side was dropped without a word).
  // A label in ZONE_LIB describes one kind, not one instance. Keep the
  // count next to its noun, never take a building dimension as that count.
  const officeCounts=new Set();
  const officePattern=new RegExp('(?<![\\p{L}\\p{N}.×])و?(?:(\\d+(?:\\.\\d+)?|'+Object.keys(AR_NUM).join('|')+')\\s+(?:مكاتب|offices?)|مكتبين|مكتبان)(?![\\p{L}\\p{N}])','giu');
  for(const m of t.matchAll(officePattern)){
    if(negatedAt(cmap,m.index)) continue;
    officeCounts.add(!m[1]?2:AR_NUM[m[1]]??Number(m[1]));
  }
  const officeCount=officeCounts.size?[...officeCounts][0]:1;
  if(officeCounts.size>1 || !Number.isInteger(officeCount) || officeCount<1)
    warehouseAsk('ما العدد الإجمالي للمكاتب؟ اكتب عددًا صحيحًا واحدًا، أو اكتب «بدون مكاتب».',['offices']);
  if(!officeCounts.size && hasZone('inventory_office') && /مكاتب|offices/i.test(t))
    assume('افتراض: رسمنا مكتبًا واحدًا لأن عدد المكاتب غير محدد. اكتب العدد في الوصف لتغييره.');
  let officeSide=null;
  for(const m of t.matchAll(/(?:ال)?(?:مكاتب|مكتب|إدار[ةه]|ادار[ةه]|offices?)(?![\u0621-\u064A\u0671-\u06D3a-z])/gi)){
    if(negatedAt(cmap,m.index)) continue;
    const c=whClauseAt(tz,m.index);
    if(WH_IN_RE.test(c)||WH_OUT_RE.test(c)||WH_LOAD_RE.test(c)) continue;
    const sides=whSides(c); if(sides.size===1){ officeSide=[...sides][0]; break; }
  }
  const P=(k,x,z,h)=>{const o={type:k,x:whQ(x),z:whQ(z)};if(h!=null)o.height=h;return o;};
  const plan=shipSide=>{
  cov.length=0; const notes=[]; if(hasShip) ship.side=shipSide;
  const turns=WH_EDGES.indexOf(hasRecv?recv.side:'N');
  const shipCanon=hasShip?WH_EDGES[(WH_EDGES.indexOf(ship.side)-turns+4)%4]:null;
  const yard={N:0,E:0,S:0,W:0};
  if(hasRecv) yard[recv.side]=apron; if(hasShip) yard[ship.side]=apron;
  let SW,SD,bx0,bz0,Wb,Db;
  if(dims.building){ Wb=dims.building.w; Db=dims.building.d;
    if(dims.plot){ SW=dims.plot.w; SD=dims.plot.d;
      const fx=SW-yard.W-yard.E-Wb, fz=SD-yard.N-yard.S-Db;
      if(fx<-1e-6||fz<-1e-6) warehouseUnsupported('المبنى '+Wb+'×'+Db+' م لا يترك في الأرض '+SW+'×'+SD+' م ساحة شاحنات بعمق '+apron
        +' م أمام الأرصفة. كبّر الأرض أو صغّر المبنى أو اجعل الاستلام والشحن على جهة واحدة أو اذكر عمق الساحة.');
      bx0=yard.W+fx/2; bz0=yard.N+fz/2;
    } else { SW=Wb+yard.W+yard.E; SD=Db+yard.N+yard.S; bx0=yard.W; bz0=yard.N; }
  } else { SW=dims.plot.w; SD=dims.plot.d; bx0=yard.W; bz0=yard.N; Wb=SW-yard.W-yard.E; Db=SD-yard.N-yard.S; }
  if(Wb<15||Db<15) warehouseUnsupported('الأرض '+SW+'×'+SD+' م لا تتّسع لساحة شاحنات بعمق '+apron+' م أمام الأرصفة ومبنى صالح؛ يتبقّى للمبنى '+Math.max(0,whQ(Wb))+'×'+Math.max(0,whQ(Db))+' م. كبّر الأرض أو اجعل الاستلام والشحن على جهة واحدة أو اذكر عمق الساحة.');
  const odd=turns%2===1, Wc=odd?Db:Wb, Dc=odd?Wb:Db;
  const R=[];
  if(insideYard && !hasShip && !hasRecv && !dims.building)
    warehouseAsk('ما أبعاد المبنى داخل الأرض؟ اكتب عرض المبنى وعمقه بحيث تبقى مساحة للساحة.',['building_size']);
  const adminKinds=found.filter(f=>f.adm);
  // 4 m is needed by this template: the centred 1 m door must not overlap
  // the window at 0.8 of the wall (its width is 0.35 of the wall).
  if(officeCount>1 && hasZone('inventory_office') && (adminKinds.length-1+officeCount)*4>Dc)
    warehouseUnsupported('لا يتّسع الشريط الإداري في هذا التوزيع لـ'+officeCount+' مكاتب مع فتحاتها. عدّل توزيع المكاتب أو أبعاد المبنى.');
  const adm=adminKinds.flatMap(f=>f.id!=='inventory_office'||officeCount===1?[f]:
    Array.from({length:officeCount},(_,i)=>({...f,id:f.id+(i?'_'+(i+1):''),ar:'مكتب '+(i+1)})));
  let ops=found.filter(f=>!f.adm);
  const sideCol=(shipCanon==='E'||shipCanon==='W')?shipCanon:null;
  const admSide=sideCol==='E'?'W':'E';
  const admW=adm.length?Math.min(Wc*0.16,18):0, colW=sideCol?9:0;
  const opsX0=(admSide==='W'?admW:0)+(sideCol==='W'?colW:0), opsX1=Wc-(admSide==='E'?admW:0)-(sideCol==='E'?colW:0), opsW=opsX1-opsX0;
  // تجميع الأشرطة حسب نوع التدفق
  for(const f of ops){
    if(f.id==='inbound_docks'){ f.dockCount=recv.count; f.edge='N'; f.band=0; }
    if(f.id==='outbound_docks'){ f.dockCount=ship.count; f.edge=shipCanon; f.band=shipCanon==='N'?0:shipCanon==='S'?5:-1; }
    if(shipCanon==='N'&&f.band===5&&f.id!=='outbound_docks') f.band=1;
  }
  const colZone=ops.find(f=>f.band===-1); ops=ops.filter(f=>f.band!==-1);
  const bands=[...new Set(ops.map(f=>f.band))].sort((a,b)=>a-b);
  const mk=list=>{const n=list.map(f=>whZoneNeed(f,C,LW));
    return {list,n,d:Math.max(...n.map(x=>x.d)),w:n.reduce((s,x)=>s+x.w,0),wt:Math.max(...n.map(x=>x.wt))};};
  let needs=[];
  // شريط أعرض من صالة التشغيل يُقسم إلى شريطين بالترتيب نفسه
  for(const b of bands){ let cur=[];
    for(const f of ops.filter(z=>z.band===b)){ if(cur.length&&mk(cur.concat([f])).w>opsW+1e-6){needs.push(mk(cur));cur=[];} cur.push(f); }
    if(cur.length) needs.push(mk(cur)); }
  // وإذا لم يتّسع العمق تُدمج أشرطة متجاورة غير رفوف جنباً إلى جنب بترتيب التدفق
  const isRack=B=>B.list.some(f=>f.kind==='rack');
  while(needs.reduce((s,b)=>s+b.d,0)>Dc+1e-6){
    let best=-1,save=0;
    for(let i=0;i+1<needs.length;i++){ const a=needs[i],b=needs[i+1];
      if(isRack(a)||isRack(b)||a.w+b.w>opsW+1e-6) continue;
      const g=Math.min(a.d,b.d); if(g>save){save=g;best=i;} }
    if(best<0) break;
    needs.splice(best,2,mk(needs[best].list.concat(needs[best+1].list)));
  }
  const needD=needs.reduce((s,b)=>s+b.d,0), needW=Math.max(...needs.map(b=>b.w))+admW+colW;
  const flowSpan=odd?'العرض':'العمق';
  const rowsAsked=rowsZone&&ops.includes(rowsZone)?' — منها '+rowsZone.rows+' صفوف رفوف طلبتها تحتاج '+whQ(whRowsDepth(rowsZone,C)+1.2)+' م':'';
  if(Dc+1e-6<needD||Wc+1e-6<needW)
    warehouseUnsupported((dims.building?'المبنى المطلوب ':'المبنى المتبقي بعد ساحات الشاحنات ')+whQ(Wb)+'×'+whQ(Db)+' م أصغر من الحد الأدنى لهذا البرنامج ('
      +whQ(odd?needD:needW)+'×'+whQ(odd?needW:needD)+' م تقريباً، '+flowSpan+' باتجاه التدفق '+whQ(needD)+' م'+rowsAsked+'). كبّر الأرض أو قلّل المناطق أو اذكر عمق ساحة أصغر'+(rowsAsked?' أو عدداً أقل من الصفوف':'')+'.');
  if(colZone){const need=(colZone.dockCount-1)*WH_DEF.dock_min_pitch_m+WH_DEF.dock_w_m+2;
    if(Dc<need) warehouseUnsupported('ضلع الشحن لا يتّسع لـ'+colZone.dockCount+' أرصفة.');}
  // برنامجٌ أرصفته وحدها: لا يمتد شريط الأرصفة على الصالة كلها فيُسمّى بها (الجولة ٣
  // للإطلاق، L3-4: «أرصفة الصادر» 50×28 م). يبقى للأرصفة عمقها، وما بقي صالة مفتوحة
  // بين الاستلام والشحن لم يُذكر لها استخدام، ويُقال ذلك.
  if(needs.length&&needs.every(B=>B.list.every(f=>f.kind==='dock'))&&Dc-needD>=4){
    const open={id:'open_floor',ar:'صالة مفتوحة',role:'expansion',kind:'open',band:2};
    const at=needs.findIndex(B=>B.list.some(f=>f.band>2));
    needs.splice(at<0?needs.length:at,0,{list:[open],n:[{d:0,w:opsW,wt:1}],d:0,w:opsW,wt:1});
    for(const B of needs) if(B.list[0]!==open) B.wt=0;
    const [ow,od]=odd?[Dc-needD,opsW]:[opsW,Dc-needD];
    notes.push('صالة مفتوحة '+whQ(ow)+'×'+whQ(od)+' م بجانب الأرصفة: لم تذكر لها استخداماً (تخزين أو تجهيز)، فتُركت مفتوحة.');
  }
  // مواقف الرافعات منطقةٌ صغيرة في أول شريط يتّسع لها، عند طرفه البعيد عن المكاتب: بجانب
  // المسار ولا يمرّ فيها ممر (المراجعة ٠٦).
  const parkEnd=admSide==='E'?0:1;
  if(park){
    const pw=whQ(park.count*3+1.2), r=needs.findIndex(B=>B.w+pw<=opsW+1e-6);
    if(r<0) warehouseUnsupported('لا يتّسع المبنى لمواقف '+park.count+' رافعات ('+pw+' م) بجانب مسار الرافعات. كبّر المبنى أو قلّل المناطق أو عدد الرافعات.');
    const B=needs[r], k=parkEnd?B.list.length:0;
    B.list.splice(k,0,park); B.n.splice(k,0,{d:5.8,w:pw,wt:0,fixed:true}); B.w+=pw;
  }
  const extra=Dc-needD, sumWt=needs.reduce((s,b)=>s+b.wt,0);
  // طرفا صالة التشغيل: جدار المبنى أو المكاتب، إلا عمود أرصفة الشحن المفتوح
  const F0=sideCol==='W'?0:face, F1=sideCol==='E'?0:face;
  const rackH=k=>({pallet:Math.max(2.4,Math.min(H-3,9)),shelf:2.6,bin:2.2,flow:2.4,cage:2.0}[k]||2.4);
  const zoneRoom=(f,rect,cl0,cl1,side)=>{
    const [,,w,hz]=rect, ex={points:[]}, half=[w/2,hz/2], laneK=C>=2.4?'forklift':'pedestrian';
    // ممر رافعات عرضي (عمود فقري) عند طرف الصالة يصل منطقتين من المسار لا تتلاصقان
    const sp=side&&side.sp||[false,false], f0=side?side.f0:0, f1=side?side.f1:0;
    if(sp[0]) cl0=Math.max(cl0,f0+LW); if(sp[1]) cl1=Math.max(cl1,f1+LW);
    const x0=sp[0]?cl0:0, xw=(sp[1]?w-cl1:w)-x0;
    if(f.color) ex.wall_color=f.color;
    const nounCount=re=>f.clause?whNounCount(f.clause,re):null;
    if(f.kind==='dock'){
      const n=f.dockCount, e=f.edge, len=(e==='N'||e==='S')?w:hz;
      let pitch=WH_DEF.dock_pitch_m;
      if(n>1&&(n-1)*pitch+WH_DEF.dock_w_m+2>len) pitch=Math.max(WH_DEF.dock_min_pitch_m,(len-WH_DEF.dock_w_m-2)/(n-1));
      if((n-1)*pitch+WH_DEF.dock_w_m+2>len+1e-6)
        warehouseUnsupported('جهة '+(f.id==='inbound_docks'?'الاستلام':'الشحن')+' بطول '+whQ(len)+' م لا تتّسع لـ'+n+' أرصفة بعرض '+WH_DEF.dock_w_m+' م.');
      ex.docks=[{id:f.id+'_group',edge:e,offset:whQ((len-(n-1)*pitch)/2),width:WH_DEF.dock_w_m,height:WH_DEF.dock_h_m,count:n,pitch:whQ(pitch)}];
      ex.lanes=(e==='N'||e==='S')?[{kind:'forklift',x:0.5,z:e==='N'?whQ(Math.max(0.3,hz-LW-0.5)):0.5,w:whQ(Math.max(3,w-1)),d:LW,dir:'x'}]
                                 :[{kind:'forklift',x:e==='W'?whQ(Math.max(0.3,w-LW-0.5)):0.5,z:0.5,w:LW,d:whQ(Math.max(3,hz-1)),dir:'z'}];
      for(let i=0;i<Math.min(n,10);i++){const c=(len-(n-1)*pitch)/2+pitch*i;
        ex.points.push(e==='N'?P('scanner',c,1.2):e==='S'?P('scanner',c,hz-1.2):e==='E'?P('scanner',w-1.2,c):P('scanner',1.2,c));}
      const r=f.id==='inbound_docks'?recv:ship;
      cov.push({req:f.ar+' ('+n+') — الجهة '+WH_SIDE_AR[f.id==='inbound_docks'?recv.side:ship.side],where:f.id,
        how:n+' رصيف بمسويات ومصدّات، تباعد '+whQ(pitch)+' م، وممر رافعات'+(r.countAssumed||r.sideAssumed?' — فيه افتراض معلن':'')});
    }else if(f.kind==='rack'){
      const s=whRackSpec(f.rack,A), lv=nounCount(/مستويات|مستوى|levels?/i);
      const levels=lv&&lv<=SCENE_LIMITS.max_rack_levels?lv:s.levels;
      const base={kind:f.rack,aisle:s.aisle,levels,h:rackH(f.rack)};
      if(f.rows) base.rows=f.rows;
      const cross=f.rack==='pallet'?C:Math.max(s.aisle,1.5);
      const rowsD=f.rows?whRowsDepth(f,A):null;
      const b=whRackBlocks(w,rowsD!=null?rowsD:Math.max(1,hz-1.2),cl0,cl1,cross,base,f.rack==='pallet'?laneK:'pedestrian',hz);
      ex.racks=b.racks; ex.lanes=b.lanes;
      for(const [lx,ww] of [[f0,cl0-f0],[w-cl1,cl1-f1]]) if(ww>=C-1e-6) ex.lanes.push({kind:laneK,x:whQ(lx),z:0,w:whQ(ww),d:whQ(hz),dir:'z',arrow:false});
      ex.points.push(P('sign',half[0],0.8,3.2));
      if(f.rows){
        const more=Math.floor((hz-1.2-rowsD)/(s.depth+s.aisle));
        cov.push({req:f.ar+' — '+arN(f.rows,'صفّ واحد','صفّان','صفوف','صفًّا')+' كما طلبت، '+arN(levels,'مستوى واحد','مستويان','مستويات','مستوى')+(lv?'':' (افتراض)'),where:f.id,
          how:arN(f.rows,'صفّ رفوف واحد','صفّا رفوف','صفوف رفوف','صفًّا من الرفوف')+' '+f.rack+' بممر '+s.aisle+' م'+(b.racks.length>1?'، يقطعها '+arN(b.racks.length-1,'ممر عرضي واحد','ممران عرضيان','ممرات عرضية','ممرًّا عرضيًا')+' '+whQ(cross)+' م إلى '+arN(b.racks.length,'كتلة واحدة','كتلتين','كتل','كتلة'):'')});
        if(more>=1) notes.push('في «'+f.ar+'» '+arN(f.rows,'صفّ رفوف واحد','صفّا رفوف','صفوف رفوف','صفًّا من الرفوف')+' كما طلبت، وبقي فيها عمق '+whQ(hz-1.2-rowsD)+' م بلا رفوف يتّسع '+(more===1?'لصفٍّ آخر':more===2?'لصفّين آخرين':'لـ'+arN(more,'','','صفوف أخرى','صفًّا آخر'))+'؛ اذكر عدداً أكبر إن أردت.');
      }else cov.push({req:f.ar+' — '+arN(levels,'مستوى واحد','مستويان','مستويات','مستوى')+(lv?'':' (افتراض)'),where:f.id,
        how:arN(b.racks.length,'كتلة رفوف واحدة','كتلتا رفوف','كتل رفوف','كتلة رفوف')+' '+f.rack+' بممر '+s.aisle+' م وممرات عرضية '+whQ(cross)+' م'});
    }else if(f.kind==='pick'){
      const b=whRackBlocks(w,Math.max(1,hz*0.55),cl0,cl1,1.5,{kind:f.rack||'shelf',aisle:1.5,levels:4,h:2.3},'pedestrian',hz*0.62);
      ex.racks=b.racks; ex.lanes=b.lanes.concat([{kind:'pedestrian',x:whQ(x0+0.4),z:whQ(hz*0.68),w:whQ(Math.max(2,xw-0.8)),d:whQ(Math.max(1.2,hz*0.16)),dir:'x'}]);
      if(f.ptl) for(let i=0;i<Math.min(Math.floor((w-cl0-cl1)/1.6),24);i++) ex.points.push(P('ptl',cl0+1.6*i+1,1.2));
      ex.points.push(P('sign',half[0],0.6,3));
      cov.push({req:f.ar,where:f.id,how:'رفوف التقاط مقسومة بممرات عرضية + ممر مشاة'+(f.ptl?' + pick-to-light':'')});
    }else if(f.kind==='amr'){
      const c=nounCount(/مسارات|مسار|روبوتات|روبوت|robots?/i), n=Math.max(2,Math.min(c||3,6));
      ex.lanes=[]; for(let i=0;i<n;i++) ex.lanes.push({kind:'amr',x:whQ(x0+0.5),z:whQ(hz*(i+0.5)/(n+0.6)),w:whQ(Math.max(2,xw-1)),d:1.4,dir:'x',reverse:i%2===1});
      ex.stations=[{kind:'charger',x:whQ(cl0),z:whQ(hz-1.2),count:Math.max(2,Math.floor((w-cl0-cl1)/2)),pitch:2,dir:'x'}];
      ex.points.push(P('robot',w*0.3,hz*0.3),P('estop',Math.max(0.6,w-0.6),hz/2));
      cov.push({req:f.ar+(c?(' — '+c+' مسارات'):''),where:f.id,how:n+' مسارات AMR + محطات شحن'});
    }else if(f.kind==='conveyor'){
      const c=nounCount(/مخارج|مخرج|منزلقات|منزلق|chutes?/i), cw=Math.max(2,w-cl0-cl1);
      ex.lanes=[{kind:'conveyor',x:whQ(cl0),z:whQ(hz*0.2),w:whQ(cw),d:1,dir:'x',h:0.95},
                {kind:'conveyor',x:whQ(cl0),z:whQ(hz*0.55),w:whQ(cw),d:1,dir:'x',h:0.85},
                {kind:'pedestrian',x:whQ(x0+0.5),z:whQ(hz*0.85),w:whQ(Math.max(2,xw-1)),d:1.4,dir:'x'}];
      const nd=Math.max(2,Math.min(c||Math.floor(cw/3),16));
      for(let i=0;i<nd;i++){ ex.points.push(P('diverter',Math.min(cl0+2+3*i,w-cl1),hz*0.35)); ex.points.push(P('chute',Math.min(cl0+2+3*i,w-cl1),hz*0.72)); }
      cov.push({req:f.ar+(c?(' — '+c+' مخارج'):''),where:f.id,how:'سيور آلية بحواجز وإيقاف طوارئ + محوّلات ومنزلقات'});
    }else if(f.kind==='station'){
      const c=nounCount(/محطات|محطة|طاولات|طاولة|stations?/i), K=STA_DEF[f.sta]||STA_DEF.pack;
      const room=Math.max(1,Math.floor((w-cl0-cl1-K.w)/Math.max(K.pitch,1))+1), n=Math.min(c||Math.max(2,room),room);
      ex.stations=[{kind:f.sta,x:whQ(cl0),z:1,count:n,pitch:K.pitch,dir:'x'}];
      if(f.sta==='pack') for(let i=0;i<Math.min(n,14);i++) ex.points.push(P('scale',cl0+K.pitch*i+K.w/2,hz*0.45));
      if(f.sta==='label') for(let i=0;i<Math.min(n,14);i++) ex.points.push(P('scanner',cl0+K.pitch*i+K.w/2,hz*0.45));
      ex.points.push(P('sign',half[0],0.5,3));
      cov.push({req:f.ar+(c?(' — '+c+' محطة'):''),where:f.id,how:n+' محطة '+f.sta+(c&&n<c?' (لم يتّسع غير '+n+')':'')});
    }else if(f.kind==='aisle'){
      ex.lanes=[{kind:'one_way',x:whQ(x0+0.4),z:whQ(Math.max(0.4,hz*0.25)),w:whQ(Math.max(3,xw-0.8)),d:whQ(Math.max(3.2,hz*0.5)),dir:'x'}];
      cov.push({req:f.ar,where:f.id,how:'ممر باتجاه واحد بأسهم أرضية'});
    }else if(f.kind==='staging'){
      const c=nounCount(/مسارات|مسار|lanes?/i), n=Math.min(c||Math.max(3,Math.floor(xw/5)),20);
      ex.lanes=[]; for(let i=0;i<n;i++) ex.lanes.push({kind:'zone',x:whQ(x0+(xw/n)*i+0.3),z:0.3,w:whQ(Math.max(1,xw/n-0.6)),d:whQ(Math.max(1,hz-0.6)),dir:'z',arrow:false});
      ex.points.push(P('sign',half[0],0.5,2.8));
      cov.push({req:f.ar+(c?(' — '+c+' مسار'):''),where:f.id,how:'مسارات مرقّمة بدهان أرضي'});
    }else if(f.kind==='inspect'||f.kind==='unload'){
      ex.stations=[{kind:'inspect',x:whQ(cl0),z:1,count:Math.max(1,Math.floor((w-cl0-cl1)/4)),pitch:4,dir:'x'}];
      ex.points.push(P('scale',half[0],hz*0.5),P('sign',half[0],0.5,3));
      cov.push({req:f.ar,where:f.id,how:'محطات فحص بموازين وماسحات'});
    }else if(f.kind==='cross'){
      ex.lanes=[{kind:'conveyor',x:whQ(cl0),z:whQ(hz*0.45),w:whQ(Math.max(2,w-cl0-cl1)),d:0.9,dir:'x',h:0.9},
                {kind:'forklift',x:0.5,z:whQ(Math.max(0.3,hz-LW-0.5)),w:whQ(Math.max(3,w-1)),d:LW,dir:'x'}];
      cov.push({req:f.ar,where:f.id,how:'سير عبور مباشر + ممر رافعات'});
    }else if(f.kind==='park'){
      // مواقف مدهونة على ضلع الشريط الخارجي، لكل رافعة نقطة شحن؛ يدخلها السائق من المسار المجاور
      const n=f.count, bd=whQ(Math.max(2,Math.min(4.6,hz-1.2)));
      ex.lanes=[]; for(let i=0;i<n;i++){ ex.lanes.push({kind:'zone',x:whQ(0.6+3*i),z:0.6,w:2.6,d:bd,dir:'z',arrow:false}); ex.points.push(P('ev',0.6+3*i+1.3,0.3)); }
      ex.points.push(P('sign',half[0],0.5,2.8));
      cov.push({req:f.ar+' ('+n+')',where:f.id,how:n+' موقف مدهون بنقطة شحن لكل رافعة، منطقة مستقلة بجانب ممر الرافعات لا داخله'});
    }
    if(f.kind!=='rack'){
      if(sp[0]) (ex.lanes=ex.lanes||[]).push({kind:'forklift',x:whQ(f0),z:0,w:whQ(LW),d:whQ(hz),dir:'z',arrow:false});
      if(sp[1]) (ex.lanes=ex.lanes||[]).push({kind:'forklift',x:whQ(w-f1-LW),z:0,w:whQ(LW),d:whQ(hz),dir:'z',arrow:false});
    }
    return Object.assign({id:f.id,name:f.ar,rect:rect.map(whQ),role:f.role,walls:'none'},ex);
  };
  const spines=new Map(), covAt=cov.length, notesAt=notes.length;
  const rows=()=>{
    cov.length=covAt; notes.length=notesAt; const out=[]; let z0=0;
    needs.forEach(B=>{
      const hz=B.d+extra*B.wt/sumWt;
      const ws=B.n.map(x=>x.w), share=(opsW-ws.reduce((s,v)=>s+v,0))/(B.n.filter(x=>!x.fixed).length||1);
      let x=opsX0;
      B.list.forEach((f,fi)=>{
        const w=ws[fi]+(B.n[fi].fixed?0:share), rect=[x,z0,w,hz];
        const front=Math.abs(x-opsX0)<1e-6, back=Math.abs(x+w-opsX1)<1e-6;
        const cl0=front?C+F0:0.6, cl1=back?C+F1:0.6;
        out.push(zoneRoom(f,rect,cl0,cl1,{f0:front?F0:0,f1:back?F1:0,sp:spines.get(f)})); x+=w;
      });
      z0+=hz;
    });
    if(colZone) out.push(zoneRoom(colZone,[sideCol==='E'?Wc-colW:0,0,colW,Dc],0.6,0.6));
    return out;
  };
  // المسار متصل في المخطط نفسه لا في التقرير وحده: ما انقطع يُصلح بنقل منطقة إلى جوار سابقتها
  // في شريطها أو إلى طرف الشريط، وبممر رافعات عرضي عند طرف الصالة عبر الأشرطة بينهما.
  const locate=id=>{ for(let i=0;i<needs.length;i++){ const k=needs[i].list.findIndex(f=>f.id===id); if(k>=0) return {i,k}; } return null; };
  const place=(i,k,to)=>{ const B=needs[i]; if(k===to) return false;
    const [f]=B.list.splice(k,1), [n]=B.n.splice(k,1); B.list.splice(to,0,f); B.n.splice(to,0,n); return true; };
  const endAt=(i,e)=>{ const B=needs[i], p=B.list.indexOf(park); return e?(p>=0&&parkEnd===1?B.list.length-2:B.list.length-1):(p>=0&&parkEnd===0?1:0); };
  const toEnd=(p,e)=>place(p.i,p.k,endAt(p.i,e));
  const mend=route=>{
    const pairs=route.breaks.map(b=>[b.from,b.to]);
    if(!pairs.length&&route.unreached.length){ const u=route.unreached[0], s=route.stages.findIndex(g=>g.includes(u));
      const other=route.stages[s>0?s-1:s+1]; if(other) pairs.push([[u],other]); }
    let changed=false;
    for(const [A,Z] of pairs){
      let best=null;
      for(const a of A) for(const b of Z){
        const ca=colZone&&colZone.id===a, cb=colZone&&colZone.id===b, pa=locate(a), pb=locate(b);
        if(!(pa||ca)||!(pb||cb)) continue;
        const gap=ca||cb?0:Math.abs(pa.i-pb.i);
        if(!best||gap<best.gap) best={pa,pb,ca,cb,gap};
      }
      if(!best) continue;
      const {pa,pb,ca,cb}=best;
      if(ca||cb){ changed=toEnd(ca?pb:pa,sideCol==='E'?1:0)||changed; continue; }
      if(pa.i===pb.i){ if(Math.abs(pa.k-pb.k)>1) changed=place(pa.i,pb.k,pb.k<pa.k?pa.k-1:pa.k+1)||changed; continue; }
      const [top,bot]=pa.i<pb.i?[pa,pb]:[pb,pa];
      const cost=e=>(endAt(top.i,e)===top.k?0:1)+(endAt(bot.i,e)===bot.k?0:1);
      const e=park&&bot.i-top.i>1?1-parkEnd:cost(1)<cost(0)?1:0;
      changed=toEnd(top,e)||changed; changed=toEnd(bot,e)||changed;
      for(let i=top.i+1;i<bot.i;i++){ const f=needs[i].list[endAt(i,e)], sp=(spines.get(f)||[false,false]).slice();
        if(!sp[e]){ sp[e]=true; spines.set(f,sp); changed=true; } }
    }
    return changed;
  };
  let ops0=rows(), route0=whHandlingRoute(ops0,{lane_m:LW});
  for(let pass=0;pass<8&&!route0.connected&&mend(route0);pass++){ ops0=rows(); route0=whHandlingRoute(ops0,{lane_m:LW}); }
  R.push(...ops0);
  // العمود الإداري: على الضلع الخالي من الأرصفة، وجداره الخارجي هو جدار المبنى
  let entrance=null;
  if(adm.length){
    const hz=Math.min(Dc/adm.length,8), inner=admSide==='E'?'W':'E', ax=admSide==='E'?Wc-admW:0;
    const rest=Dc-hz*adm.length;
    if(rest>=4){ R.push({id:'unassigned_reserve',name:'مساحة غير مخصصة (توسعة)',rect:[ax,hz*adm.length,admW,rest].map(whQ),role:'expansion',walls:'none',points:[]});
      notes.push('مساحة غير مخصصة '+whQ(admW)+'×'+whQ(rest)+' م بجانب المكاتب: لم يُطلب لها استخدام، فتُركت للتوسعة.'); }
    adm.forEach((f,i)=>{
      const walls=opt.strict?(f.walls||'full'):['N','S','E','W'].filter(e=>e!==admSide);
      const ex={walls,wall_h:Math.min(3.2,H),
        doors:[{edge:inner,offset:whQ(hz/2),width:1.0,height:2.1,material:f.walls==='glass'?'glass':'wood'}],
        points:[P('light',admW/2,hz/2),P('smoke',admW/2,hz/2),P('ac',admW/2,0.4),
                P('outlet',1.5,hz-0.4,0.40),P('switch',admW*0.3,hz-0.6,1.20)]};
      if(f.id==='it_server_room') ex.points.push(P('server',2,1),P('server',4,1),P('network',1,hz/2,0.40));
      if(f.id==='lockers') ex.stations=[{kind:'locker',x:0.6,z:0.4,count:Math.max(3,Math.floor(admW/0.98)),pitch:0.98,dir:'x'}];
      if(f.role==='office'){ ex.stations=[{kind:'desk',x:1,z:1,count:Math.max(1,Math.floor(admW/2.6)),pitch:2.6,dir:'x'}];
        ex.windows=[{edge:inner,offset:whQ(hz*0.8),width:whQ(Math.min(3,hz*0.35)),sill:0.9,height:1.6}]; }
      const room=Object.assign({id:f.id,name:f.ar,rect:[ax,i*hz,admW,hz].map(whQ),role:f.role},ex);
      R.push(room);
      if(!entrance||f.id==='inventory_office') entrance={room,edge:admSide};
      cov.push({req:f.ar,where:f.id,how:'غرفة مغلقة بإنارة وتكييف وأفياش، بابها على صالة التشغيل'});
    });
  }
  // من الإطار القانوني إلى الجهة الفعلية، ثم إلى موضع المبنى داخل الأرض
  const placed=R.map(r=>{const o=whOrientRoom(r,turns,Wc,Dc);o.rect=[whQ(o.rect[0]+bx0),whQ(o.rect[1]+bz0),o.rect[2],o.rect[3]];return o;});
  const entranceActual=entrance?{room:placed[R.indexOf(entrance.room)],edge:whEdge(entrance.edge,turns)}:null;
  return {placed,entranceActual,turns,shipCanon,yard,bx0,bz0,Wb,Db,SW,SD,notes};
  };
  let L=null;
  if(hasShip&&ship.sideAssumed){
    const opposite=WH_EDGES[(WH_EDGES.indexOf(hasRecv?recv.side:'N')+2)%4], same=hasRecv?recv.side:'S';
    try{ L=plan(opposite); }catch(e){ if(e.code!=='LOCAL_WAREHOUSE_UNSUPPORTED'||!hasRecv) throw e; L=plan(same); }
    // بلا استلام لا جهة «مقابلة للاستلام» (L3-4).
    assume('افتراض: الشحن من الجهة '+WH_SIDE_AR[ship.side]+(!hasRecv?'':ship.side===opposite?' المقابلة للاستلام':' نفسها مع الاستلام لأن الأرض لا تتّسع لساحتين')+' لأن جهة الشحن لم تُذكر — حدّدها في الوصف.');
  }else L=plan(hasShip?ship.side:null);
  const {placed,entranceActual,turns,shipCanon,yard,bx0,bz0,Wb,Db,SW,SD}=L; L.notes.forEach(assume);
  // The offices stand in one column on the side free of docks: the side asked for is said,
  // applied or not, and never dropped in silence (round 4, A).
  if(officeSide&&entranceActual){
    const drawn=entranceActual.edge;
    assume(drawn===officeSide?'المكاتب في الجهة '+WH_SIDE_AR[drawn]+'، كما طلبت.'
      :'موقع المكاتب: طلبت الجهة '+WH_SIDE_AR[officeSide]+'، وتضعها المسودة المجانية في الجهة '+WH_SIDE_AR[drawn]+' على الضلع الخالي من الأرصفة. لنقلها صمّم مع المصمم بالذكاء الاصطناعي.');
  }
  // سطر صريح عن مقاس المبنى وسببه — لا يكفي أن يكون افتراضاً بين الافتراضات
  const dockSides=WH_EDGES.filter(e=>yard[e]>0).map(e=>WH_SIDE_AR[e]).join(' و'), q=whQ;
  let sizeNote=dims.building
    ?(dims.plot?'بنينا المبنى بأبعاده المطلوبة '+q(Wb)+'×'+q(Db)+' م داخل الأرض '+q(SW)+'×'+q(SD)+' م'+(dockSides?'، وأمام الأرصفة '+dockSides+' ساحة شاحنات '+apron+' م على الأقل.':'.')
               :'بنينا المبنى بأبعاده المطلوبة '+q(Wb)+'×'+q(Db)+' م. لم تذكر أبعاد الأرض'+(dockSides?'، فرسمنا ساحة شاحنات '+apron+' م أمام الأرصفة '+dockSides+' فقط؛ حدود الأرض الفعلية من صكها.':'.'))
    :(dockSides?'المبنى '+q(Wb)+'×'+q(Db)+' م أصغر من الأرض '+q(SW)+'×'+q(SD)+' م لأننا تركنا ساحة شاحنات بعمق '+apron+' م أمام الأرصفة '+dockSides+' لتقف الشاحنات وتناور خارج المبنى.'
               :'المبنى يملأ الأرض '+q(SW)+'×'+q(SD)+' م لأنه لا أرصفة فيه.');
  if(dims.notes.length) sizeNote+=' '+dims.notes.join(' ');
  const added=[]; let doorsInfo={doors:[],signs:[]};
  if(!opt.strict){
    const env={id:'envelope',rect:[bx0,bz0,Wb,Db].map(whQ),walls:'full',wall_h:H};
    doorsInfo=whShellDoors(env,placed,entranceActual);
    const shell=[]; const auto=p=>Object.assign({},p,{auto:true});
    const nc=Math.max(4,Math.round(Wb/28));
    for(let i=0;i<nc;i++){const x=Wb*(i+0.5)/nc; shell.push(auto(P('camera',x,1)),auto(P('camera',x,Db-1)));}
    const ne=Math.max(6,Math.round(Wb/14));
    for(let i=0;i<ne;i++){const x=Wb*(i+0.5)/ne; shell.push(auto(P('extinguisher',x,0.6)),auto(P('extinguisher',x,Db-0.6)));}
    shell.push(auto(P('hydrant',0.6,Db*0.5)),auto(P('hydrant',Wb-0.6,Db*0.5)));
    for(const s of doorsInfo.signs) shell.push(auto(s));
    env.doors=doorsInfo.doors; env.points=shell;
    placed.unshift(env);
    added.push('غلاف المبنى وجدرانه الخارجية',
      doorsInfo.doors.length+' باب أفراد ومخرج طوارئ في الجدار الخارجي (مواقع وعدد افتراضيان يحددهما مختص الدفاع المدني)',
      'طفايات وحنفيات وكاميرات محيطية (إعداد افتراضي للنظام)');
  }
  // مسار المناولة يُقاس على المخطط المنتَج؛ انقطاعه أو ضيقه عن الممر المطلوب تنبيهٌ ظاهر (المراجعة ٠٦)
  const route=whHandlingRoute(placed,{lane_m:LW,wall_t:0.25});
  const zname=id=>{const r=placed.find(x=>x.id===id); return r&&r.name||id;}, names=ids=>ids.map(zname).join('» أو «');
  for(const b of route.breaks) assume('تنبيه: مسار الرافعات منقطع بين «'+names(b.from)+'» و«'+names(b.to)+'»: لا حافة مشتركة بعرض الممر ('+LW
    +' م) ولا ممر رافعات يصل بينهما. راجع ترتيب المناطق.');
  if(!route.breaks.length&&route.unreached.length) assume('تنبيه: «'+names(route.unreached)+'» خارج مسار الرافعات المتصل من الاستلام إلى الشحن. راجع ترتيب المناطق.');
  if(facts.aisle){
    const narrow=route.min_clear_m!=null&&route.min_clear_m<LW-1e-3;
    if(narrow) assume('تنبيه: أضيق عرض صافٍ في مسار الرافعات '+route.min_clear_m+' م، أقل من الممر المطلوب '+LW+' م.');
    cov.push({req:'ممر الرافعات '+LW+' م',where:'',how:'كل ممرات الرافعات، ممرات الأرصفة منها، بعرض صافٍ '+LW+' م بين الوجوه المشطّبة'
      +(route.connected?'، والمسار من الاستلام إلى الشحن متصل':'، والمسار منقطع (انظر التنبيه)')});
  }
  // شكل منحنٍ أو مائل ذكره الوصف («مستودع بسقف مائل»): يُرسم بجدران مستقيمة، ويُقال بكلمات العميل.
  // يقرؤه المستدعي بـ statedShapes من brief-program.mjs (كما يقرؤه acs_brief_check._shapes) ويمرّره في opt.shapes،
  // ومعه ما لا يرسمه ACS بعد («قبة»، «سقف جملون»: statedFeatures)، بالشكل نفسه {label, shown}.
  for(const shape of Array.isArray(opt.shapes)?opt.shapes:[]) assume('«'+shape.label+'»: '+shape.shown+'.');
  added.unshift(sizeNote);
  for(const a of assumptions) added.push(a);
  const meta={name:'منشأة حسب وصف العميل', north:'-Z', type:'warehouse',
    requirements:cov, added:added, excluded:excluded, strict:!!opt.strict, source:'local-from-text',
    acs_warehouse:{schema:'acs.local-warehouse/2',
      receiving:hasRecv?{side:recv.side,count:recv.count,side_source:recv.sideAssumed?'assumption':'brief',count_source:recv.countAssumed?'assumption':'brief'}:null,
      shipping:hasShip?{side:ship.side,count:ship.count,side_source:ship.sideAssumed?'assumption':'brief',count_source:ship.countAssumed?'assumption':'brief'}:null,
      flow:!hasRecv||!hasShip?null:shipCanon==='S'?'I':shipCanon==='N'?'U':'L',
      truck_yard_m:yard, truck_yard_source:facts.apron!=null?'brief':'assumption', building_rect:[bx0,bz0,Wb,Db].map(whQ),
      size_basis:dims.building?'building':'plot', building_source:dims.building?dims.building.source:'derived_from_plot',
      plot_source:dims.plot?dims.plot.source:'derived_from_building', size_note:sizeNote,
      equipment, equipment_source:facts.equipment?'brief':'assumption', rack_aisle_m:A, rack_aisle_source:facts.aisle?'brief':'assumption',
      main_aisle_m:C, forklift_lane_m:LW, forklift_lane_source:facts.aisle?'brief':'assumption', handling_route:route,
      forklift_parking:park?{zone:park.id,count:park.count,count_source:parking.count_source}:null, rack_block_max_m:WH_DEF.block_max_m, rack_rows:rowsZone?{zone:rowsZone.id,count:rowsZone.rows,source:'brief'}:null,
      clear_height_m:requestedClear, clear_height_source:requestedClear!=null?'brief':'unstated', clear_height_verified:false,
      personnel_and_exit_doors:doorsInfo.doors.length, assumptions:assumptions.slice(),
      not_verified:['clear_height',...(fleet.unknown?['forklift_count']:[]),'fire_protection','civil_defense_exits','structural','traffic','setbacks']}};
  if(facts.city) meta.city=facts.city;
  return {building:{meta, site:{w:whQ(SW),d:whQ(SD)}, floor_height:H+1, wall_h:H, wall_t:0.25,
    levels:[{index:0,name:'الأرضي',template:'ops'}], floors:{ops:{rooms:placed}}},
    coverage:cov, added:added, excluded:excluded, sizeNote};
}

/* ==================================================================
   استخراج العناصر المطلوبة من نص العميل — للمسار المحلي (بلا خادم).
   يملأ room.objects بنفس صيغة مسار الذكاء تماماً، فلا يُسقَط بشر أو
   روبوتات أو رافعات صامتةً حين يكون محرّك الفهم غير متاح. يحترم النفي
   (لا/بدون)، ويعدّ الأرقام (١٢٣) وكلمات العدد (ستة) والمثنّى (روبوتين=٢).
   ملاحظة: هذا ليس «إضافة كائنات وهمية» — بل قراءة طلب العميل الفعلي
   وتحويله إلى بيانات العناصر التي يرسمها buildObjects أصلاً.
   ================================================================== */
const OBJ_KIND_AR = {  // kind -> تسمية عربية للتقرير
  person:'أشخاص', worker:'عمّال', visitor:'زوّار', engineer:'مهندسون', child:'أطفال',
  robot:'روبوتات', amr:'روبوتات AMR', cobot:'كوبوت', forklift:'رافعات شوكية',
  reachtruck:'رافعات', car:'سيارات', van:'فان', truck:'شاحنات', trailer:'مقطورات',
  stairs:'درج', elevator:'مصاعد', column:'أعمدة', railing:'درابزين', tree:'أشجار',
  palm:'نخيل', plant:'نباتات', sofa:'كنب', bed:'أسِرّة', table:'طاولات', desk:'مكاتب',
  chair:'كراسي', wardrobe:'خزائن', fridge:'ثلاجات', oven:'أفران', washer:'غسّالات',
  sink:'مغاسل', toilet:'مراحيض', bath:'أحواض', tv:'شاشات', shelf:'رفوف', pallet:'بالتات' };
/* المثنّى العربي: عاملين/روبوتين/سيارتين → ٢ */
function _dualCount(w){ return /(?:ين|ان|تين)$/.test(w) ? 2 : 1; }
/* التخصّص: النوع الخاص «يبتلع» الأب العامّ المجاور (روبوتين AMR → ٢ AMR لا ٢+١) */
const OBJ_PARENT = {amr:'robot', cobot:'robot', reachtruck:'forklift',
  trailer:'truck', van:'car', bed_single:'bed', dining:'table', desk:'table', armchair:'sofa'};
/* جموع تكسير وصيغ شائعة لا يلتقطها اشتقاق المفرد+لاحقة */
const OBJ_SYN_EXTRA = {
  'عمال':'worker','عمّال':'worker','عمالة':'worker','موظفون':'worker','موظفين':'worker',
  'مصاعد':'elevator','رافعات':'forklift','روبوتات':'robot','ربوتات':'robot',
  'شاحنات':'truck','مهندسون':'engineer','مهندسين':'engineer','زوار':'visitor','زوّار':'visitor',
  'كراسي':'chair','طاولات':'table','مكاتب':'desk','خزائن':'wardrobe','ثلاجات':'fridge',
  'شاشات':'tv','أسرّة':'bed','أسرة':'bed','مغاسل':'sink','مراحيض':'toilet','رفوف':'shelf'};
const _OBJ_ALL_KEYS = [
  ...Object.keys(OBJ_AR).map(k=>({key:k, kind:OBJ_AR[k]})),
  ...Object.keys(OBJ_SYN_EXTRA).map(k=>({key:k, kind:OBJ_SYN_EXTRA[k]})),
  ...Object.keys(OBJ_LIB).filter(k=>!PLAN_KINDS.includes(k)).map(k=>({key:k, kind:k}))
].sort((a,b)=>b.key.length-a.key.length);
function objectsFromText(txt){
  const t = normDigits(stripBidi(txt||''));
  const tl = t.toLowerCase();                 // مطابقة حروف لاتينية بلا حساسية لحالة الأحرف (AMR)
  const cmap = clauseMap(t);
  const fleet=/مستودع|warehouse/i.test(t)?whFleet(t,cmap):null;
  const matches = [], excluded = [], covered = [];
  for(const ent of _OBJ_ALL_KEYS){
    if(fleet&&ent.kind==='forklift') continue;
    // المؤنّث المنتهي بـ«ة»: الجمع/المثنّى يبدّل الـة تاءً (سيارة→سيارتان/سيارات، رافعة→رافعتان)
    const fem = /ة$/.test(ent.key);
    const stem = fem ? ent.key.slice(0,-1) : ent.key;
    const esc = stem.toLowerCase().replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
    const suf = fem ? '(?:ة|ه|ات|تان|تين|تي)?' : '(?:ة|ه|ات|ين|ان|تين|ي)?';
    const re = new RegExp('(^|[^'+_AL+'\\w])((?:ال|بال|لل|وال|و|ب|ل)?'+esc+suf+
                          ')([^'+_AL+'\\w]|$)','g');
    let m;
    while((m=re.exec(tl))!==null){
      const at = m.index + m[1].length, word = m[2];
      // «٣ مكاتب» in a warehouse names rooms, already furnished by
      // the office strip. Do not put three more desks in the loading hall.
      if(ent.kind==='desk' && /مكاتب|مكتبين|مكتبان/.test(word) && /مستودع|warehouse/i.test(t)
          && !/^(?:\s+(?:عمل|موظفين|خشب|ادراج|للعمل|للموظفين))/.test(t.slice(at+word.length))) continue;
      if(covered.some(c=> at < c[1] && at+word.length > c[0])) continue;  // موضع مُستهلَك
      covered.push([at, at+word.length]);
      if(negatedAt(cmap, at)){ if(!excluded.includes(ent.key)) excluded.push(ent.key); continue; }
      /* العدّ بالمجاورة: رقم/كلمة عدد ملاصقة قبل الاسم (ستة عمال)، أو رقم بعده،
         أو المثنّى (روبوتين=٢)، وإلا ١ — بلا التقاط رقم يخصّ عنصراً آخر. */
      const before = t.slice(Math.max(0,at-12), at);
      const after  = t.slice(at+word.length, at+word.length+12);
      let n=null, mb=before.match(/(\d{1,3})\s*$/);
      if(mb){ const v=+mb[1]; if(v>0&&v<=200) n=v; }
      if(n==null){ const bw=(before.trim().split(/\s+/).pop()||'');
        const bw2=bw.replace(/^(?:و|ف|ب|ل)/,'');
        if(AR_NUM[bw]!=null) n=AR_NUM[bw]; else if(AR_NUM[bw2]!=null) n=AR_NUM[bw2]; }
      if(n==null){ const ma=after.match(/^\s*(\d{1,3})/); if(ma){ const v=+ma[1]; if(v>0&&v<=200) n=v; } }
      if(n==null) n=_dualCount(word);
      matches.push({kind:ent.kind, at:at, count:n});
    }
  }
  if(fleet?.count&&!fleet.conflict) matches.push({kind:'forklift',at:t.search(/رافع|forklift/i),count:fleet.count});
  if(fleet?.excluded) excluded.push('رافعات');
  // دمج النوع الخاص مع أبيه العامّ المجاور (≤14 حرفاً)
  for(const sp of matches){
    const par = OBJ_PARENT[sp.kind]; if(!par) continue;
    for(const g of matches){
      if(g!==sp && g.kind===par && Math.abs(g.at-sp.at)<=14){
        sp.count = Math.max(sp.count, g.count); g._drop = true;
      }
    }
  }
  const acc = {};
  for(const mm of matches){ if(mm._drop) continue;
    if(!acc[mm.kind]) acc[mm.kind]={kind:mm.kind, count:0};
    acc[mm.kind].count += mm.count; }
  const objects = Object.values(acc).map(o=>({kind:o.kind, count:o.count, dir:'x',
    pitch:(OBJ_LIB[o.kind]?OBJ_LIB[o.kind][0]:0.6)+1.2}));
  return {objects, excluded};
}
/* يثبّت تقرير التغطية داخل building.meta ليحمله تصدير JSON (لا يقتصر على مسار المستودع).
   يحافظ على تمايز الفئات: requirements(طُلب ونُفِّذ) · excluded(مُستبعَد) · added(أُضيف تلقائياً) ·
   extras(مُثِّل بطريقة بديلة — من مسار الذكاء). */
function stampMeta(building, type, requirements, excluded, added){
  if(!building) return building;
  const M = building.meta = building.meta || {};
  if(!M.type) M.type = type || 'unknown';
  if(!M.source) M.source = 'local';
  M.requirements = (M.requirements||[]).concat(requirements||[]);
  M.excluded     = (M.excluded||[]).concat(excluded||[]);
  M.added        = (M.added||[]).concat(added||[]);
  if(!('extras' in M)) M.extras = M.extras || [];
  return building;
}
/* ==================================================================
   طبقة المصدر (Provenance) لتقرير التغطية — لا يدّعي التقرير أكثر مما تُثبته
   البيانات. يفصل: طلب المستخدم · استنتاج · إضافة تلقائية من النظام · مطلوب
   بقاعدة موثّقة (بدليل فقط) · تمثيل بديل · غير مدعوم · مستبعَد.
   لا يغيّر النموذج الداخلي ولا الهندسة — يصحّح دلالات التقرير فقط.
   عام لكل أنواع المشاريع (سكني/فندقي/صحي/تعليمي/مكتبي/صناعي…).
   ================================================================== */
const PROV = {USER:'user', AI:'ai_inference', SYSTEM:'system_default',
              AUTO:'autofix', RULE:'rule'};
__ACS_SHARED.LAST_REQUEST_TEXT = '';        // نص طلب المستخدم الأخير (للتحقّق من الادّعاءات)

/* CODE_REQUIRED لا يُسمح به إلا بدليل قاعدة نُفِّذت فعلاً، ولا يكفي وجود الحقول:
   يجب أن تكون القاعدة محمّلة في سجلّ القواعد، تنظيمية، مصدرها موثّق، وتعريفها صالح.
   القواعد الاصطناعية (TEST_ONLY) لا تُنتج CODE_REQUIRED إطلاقاً. */
__ACS_SHARED.ACS_EXTRA_RULESETS = [];
/* مخزن الاستيراد وسياق أكواد المشروع — يبدآن بالتجهيزات الاصطناعية وبلا أي تفعيل */
__ACS_SHARED.ACS_INGEST_STORE = {documents:[],fragments:[],candidates:[],rulepacks:[]};
let ACS_PROJECT_CODE_CONTEXT = {jurisdiction:null, rulepacks:[],
  code_context:{standard:null, edition:null, rulepacks:[], classification_packs:[]},
  occupancy:{status:'UNCLASSIFIED', classifications:[]}};
__ACS_SHARED.ACS_OCCUPANCY_STORE = {classifications:[], packs:[]};
function hasRuleEvidence(it){
  if(!(it && it.rule_id && it.standard && it.condition && it.result)) return false;
  if(typeof __ACS_LATE.codeRequiredAllowed!=='function') return false;
  return __ACS_LATE.codeRequiredAllowed(it.rule_id, __ACS_SHARED.ACS_EXTRA_RULESETS);
}
/* عبارات تدّعي مطابقة كود أو تحقّقاً هندسياً لم يحدث */
const CLAIM_RE = /\(?\s*(?:متطلّب|متطلب|مطلوب)\s*(?:نظام\s*\/?\s*)?كود\s*\)?|وفق\s+الكود|حسب\s+الكود|مطابق\s+للكود|متوافق\s+مع\s+الكود|مطلوب\s+نظامي(?:اً|ا)?|code[- ]?compliant|code[- ]?required|تم\s+التحقق\s+هندسي(?:اً|ا)?|إصلاح\s*:/gi;
/* وجود مجسّم درج/مصعد لا يُثبت ربطاً رأسياً مُتحقَّقاً منه */
const CONNECT_RE = /يربط\s+(?:بين\s+)?(?:الطوابق|الأدوار|الادوار)|يصل\s+بين\s+(?:الأدوار|الادوار|الطوابق)|vertical\s+connectivity/gi;
function truthify(s){
  return String(s==null?'':s)
    .replace(CLAIM_RE,'')
    .replace(CONNECT_RE,'مُمثَّل بصرياً على المستويات المعنيّة (لم يُتحقَّق من الربط الرأسي)')
    .replace(/\s{2,}/g,' ').replace(/^[\s،:—-]+/,'').trim();
}
/* الأعداد التي ذكرها العميل فعلاً (أرقام + كلمات عدد + مثنّى) */
function statedNumbers(t){
  const s=new Set(), x=normDigits(stripBidi(t||''));
  (x.match(/\d{1,4}/g)||[]).forEach(n=>s.add(+n));
  for(const k in AR_NUM) if(x.indexOf(k)>=0) s.add(AR_NUM[k]);
  if(/(?:ين|ان|تين)(?:[^ء-ي\w]|$)/.test(x)) s.add(2);
  return s;
}
/* عدد الأدوار الذي ذكره العميل صراحةً — عامّ لكل أنواع المباني */
function requestedFloorsFromText(t){
  // «رفوف 5 طوابق»: مستويات الأرفف لا أدوار المبنى
  const x=normDigits(stripBidi(t||'')).replace(/(?:رفوف|[أا]رفف|راكات)(?:(?! و)[^،,.؛\n]){0,30}?(?:أدوار|ادوار|طوابق|دورين|طابقين)/g,'');
  let m=x.match(/(\d{1,3})\s*(?:أدوار|ادوار|طوابق|دور|طابق)/);
  if(m) return +m[1];
  m=x.match(/([ء-ي]+)\s+(?:أدوار|ادوار|طوابق)/);
  if(m&&AR_NUM[m[1]]!=null) return AR_NUM[m[1]];
  if(/دورين|طابقين|دوران|طابقان/.test(x)) return 2;
  if(/دور\s*واحد|طابق\s*واحد/.test(x)) return 1;
  return null;
}
/* يصنّف بنود التقرير حسب مصدرها الفعلي — لا يرفع شيئاً إلى «طلب المستخدم» بلا إثبات */
function classifyReport(rep, userText){
  const out={user:[],ai:[],system:[],rule:[],alt:[],unsupported:[],excluded:[],floors:null};
  const nums=statedNumbers(userText), uf=requestedFloorsFromText(userText);
  out.floors={requested:uf};
  ((rep&&rep.requirements)||[]).forEach(r=>{
    const it={req:truthify(r.req), where:r.where||'', how:truthify(r.how||''),
              source:r.source||null, rule_id:r.rule_id, standard:r.standard,
              condition:r.condition, result:r.result};
    if(hasRuleEvidence(it)){ it.source=PROV.RULE; out.rule.push(it); return; }
    // ادّعاء عدد الأدوار يُقارَن بما ذكره العميل (المستويات التقنية ليست طلباً)
    const fm=String(it.req).match(/(?:عدد\s*)?(?:الأدوار|الادوار|الطوابق|floors?)\D{0,8}(\d{1,3})/i);
    if(fm && uf!=null && +fm[1]!==uf){
      it.req='عدد المستويات في النموذج: '+fm[1]+' — طلب المستخدم: '+uf
            +' (المستويات الإضافية أضافها النظام)';
      it.source=PROV.SYSTEM; out.system.push(it); return;
    }
    if(it.source===PROV.SYSTEM||it.source===PROV.AUTO){ out.system.push(it); return; }
    if(it.source===PROV.AI){ out.ai.push(it); return; }
    // كل رقم في البند يجب أن يكون مذكوراً في نص العميل، وإلا فهو استنتاج لا طلب
    const claimed=(String(it.req).match(/\d{1,4}/g)||[]).map(Number);
    if(it.source===PROV.USER || claimed.every(n=>nums.has(n))){ it.source=PROV.USER; out.user.push(it); }
    else { it.source=PROV.AI; out.ai.push(it); }
  });
  ((rep&&rep.extras)||[]).forEach(t=>out.alt.push(truthify(t)));
  ((rep&&rep.unsupported)||[]).forEach(t=>out.unsupported.push(truthify(t)));
  ((rep&&rep.excluded)||[]).forEach(t=>out.excluded.push(String(t)));
  ((rep&&rep.added)||[]).forEach(t=>{
    if(t && typeof t==='object'){ const o=Object.assign({},t,{req:truthify(t.req||t.item||'')});
      if(hasRuleEvidence(o)){ o.source=PROV.RULE; out.rule.push(o); } else { o.source=o.source||PROV.SYSTEM; out.system.push(o); }
      return; }
    out.system.push({req:truthify(t), source:PROV.SYSTEM});
  });
  return out;
}
/* بنود التقرير للعناصر المُمثَّلة */
function objCoverage(objects){
  // مصدرها نص العميل مباشرةً ⇒ source=user (إثبات مصدر، لا ادّعاء مطابقة كود)
  return (objects||[]).map(o=>({
    req:(o.count>1?o.count+' ':'')+(OBJ_KIND_AR[o.kind]||o.kind),
    where:'المشهد', how:'تمثيل توضيحي. تُراجع الأبعاد والعدد والمواضع في النموذج.', source:PROV.USER}));
}
// Unparked demonstrators use empty cells on the open floor, never the
// envelope's origin (often a dock). The cell covers the front forks, which
// project 0.45 m past the nominal depth in buildObject. No turning radius
// or manufacturer's safety clearance is inferred from this placement.
function whFleetPositions(rooms,objects){
  const pending=objects.filter(o=>['forklift','reachtruck'].includes(objKind(o)));
  if(!pending.length) return objects;
  const count=pending.reduce((s,o)=>s+(o.count||1),0);
  const openings=[];
  for(const room of rooms){
    if(!room.rect) continue;
    const [x,z,w,d]=room.rect;
    for(const door of [...(room.doors||[]),...(room.docks||[])]){
      const horizontal=door.edge==='N'||door.edge==='S';
      const fixed=horizontal?z+(door.edge==='S'?d:0):x+(door.edge==='E'?w:0);
      for(let i=0;i<(door.count||1);i++){
        const pos=(horizontal?x:z)+door.offset+i*(door.pitch||0), half=door.width/2;
        openings.push(horizontal?[pos-half,fixed-4,2*half,8]:[fixed-4,pos-half,8,2*half]);
      }
    }
  }
  const candidates=rooms.filter(r=>r.rect&&r.walls==='none'&&r.role!=='expansion'&&r.id!=='unassigned_reserve'
    &&!r.racks?.length&&!r.stations?.length
    &&!r.conveyors?.length&&!r.objects?.length&&r.id!=='forklift_parking')
    .sort((a,b)=>Number(!!a.docks?.length)-Number(!!b.docks?.length));
  const cells=[];
  for(const r of candidates){
    const [rx,rz,w,d]=r.rect;
    const busy=openings.concat((r.lanes||[]).map(l=>[rx+l.x,rz+l.z,l.w,l.d]));
    let attempts=0,used=0;
    for(let z=1;z+4<=d-1&&cells.length<count&&attempts<2000;z+=4){
      for(let x=1;x+2.4<=w-1&&cells.length<count&&used<SCENE_LIMITS.max_objects_per_room&&attempts++<2000;x+=2.4){
        const cx=rx+x,cz=rz+z;
        if(busy.some(([a,b,c,e])=>cx<a+c&&a<cx+2.4&&cz<b+e&&b<cz+4)) continue;
        cells.push({room:r,x:whQ(x+1.2),z:whQ(z+2)});
        used++;
      }
    }
    if(cells.length===count) break;
  }
  if(cells.length<count)
    warehouseAsk('تعذّر وضع العدد المطلوب من الرافعات بعيدًا عن الفتحات والممرات في هذا التوزيع. حدّد منطقة مواقف لها أو راجع التوزيع.',['forklift_parking']);
  let index=0;
  for(const o of pending) for(let i=0;i<(o.count||1);i++){
    const {room,x,z}=cells[index++];
    (room.objects??=[]).push({...o,count:1,x,z});
  }
  return objects.filter(o=>!pending.includes(o));
}
/* يُرفق العناصر بأكبر غرفة في أوّل مستوى يحوي غرفاً (تُرسَم عبر buildObjects) */
function attachObjects(building, objects){
  if(!objects || !objects.length || !building) return;
  const floors = building.floors||{};
  let host=null, hostArea=-1;
  for(const lv of (building.levels||[])){
    const rooms=(floors[lv.template]||{}).rooms||[];
    for(const r of rooms){ if(!r.rect) continue;
      const a=r.rect[2]*r.rect[3]; if(a>hostArea){ hostArea=a; host=r; } }
    if(host) break;                       // أوّل مستوى فيه غرف
  }
  if(!host){ return; }
  host.objects = host.objects || [];
  // مراجعة 06: إن طلب الوصف مواقف للرافعات فالرافعات تقف في مواقفها المدهونة، لا داخل ممرّ
  let park=null;
  for(const lv of (building.levels||[])){
    park=((floors[lv.template]||{}).rooms||[]).find(r=>r&&r.id==='forklift_parking'&&r.rect)||null;
    if(park) break;
  }
  const bays=park?(park.lanes||[]).filter(l=>l&&l.kind==='zone'):[];
  if(bays.length){
    park.objects=park.objects||[];
    const rest=[];
    objects.forEach(o=>{
      const kind=objKind(o);
      if(kind!=='forklift'&&kind!=='reachtruck'){ rest.push(o); return; }
      let n=Math.max(1,Math.round(+o.count||1));
      while(n>0&&bays.length){ const b=bays.shift(), along=b.d>=b.w;
        park.objects.push(Object.assign({}, o, {count:1, x:+(b.x+b.w/2).toFixed(2), z:+(b.z+b.d/2).toFixed(2), rot:along?0:90}));
        n--; }
      if(n>0) rest.push(Object.assign({}, o, {count:n}));
    });
    objects=rest;
  }
  if(building.meta?.source==='local-from-text'&&building.meta?.type==='warehouse')
    objects=whFleetPositions(floors.ops?.rooms||[],objects);
  const rd = host.rect[3]; let z = Math.min(2, rd*0.2);
  objects.forEach(o=>{
    host.objects.push(Object.assign({}, o, {x:1.5, z:+Math.min(z, Math.max(1,rd-1)).toFixed(2)}));
    z += 2.4; if(z > rd-1) z = Math.min(2, rd*0.2);
  });
}

/* ==================================================================
   المرحلة 2 — أساس: طبقة المشروع PROJECT → SITE → BUILDINGS → FLOORS → SPACES.
   مُحوِّل إضافي بالكامل: نموذج المرحلة 1 (site/levels/floors) يبقى كما هو
   ويصبح عقدة مبنى داخل المشروع — بلا كسر ولا فقدان بيانات.
   الإحداثيات (كما هي منذ المرحلة 1): X عرض شرق-غرب · Z عمق شمال-جنوب (z=0 شمال)
   · Y ارتفاع لأعلى · متر · منسوب الدور = index × floor_height
   · موضع المبنى داخل الموقع: position{x,z,rotation°}
   ================================================================== */
const ACS_PROJECT_SCHEMA='acs.project/1';
function isProjectModel(o){ return !!(o && typeof o==='object' && o.project && typeof o.project==='object'); }
function isBuildingModel(o){ return !!(o && typeof o==='object' && !isProjectModel(o) && o.floors && typeof o.floors==='object'); }
function ensureElementIds(b, bid){
  const fh=+(b.floor_height||((+b.wall_h||3)+0.2));
  (b.levels||[]).forEach(l=>{ const i=+(l.index||0);
    if(l.id==null) l.id=bid+'.flr_'+i;
    if(l.elevation==null) l.elevation=+(i*fh).toFixed(3); });
  Object.keys(b.floors||{}).forEach(tm=>{
    ((b.floors[tm]||{}).rooms||[]).forEach((r,i)=>{
      if(r.space_id==null) r.space_id=bid+'.'+tm+'.'+(r.id||('sp_'+i)); }); });
  return b;
}
/* يلفّ مبنى المرحلة 1 في مشروع (أو يعيد المشروع كما هو) */
function toProject(data, name){
  if(isProjectModel(data)) return data;
  if(!isBuildingModel(data)) return null;
  const meta=data.meta||{}, bt=String(meta.type||'residential').toLowerCase(), bid='bld_0';
  ensureElementIds(data,bid);
  const site=Object.assign({}, data.site||{w:30,d:25});
  if(site.id==null) site.id='site_0';
  if(site.units==null) site.units='m';
  if(site.north==null) site.north=meta.north||'-Z';
  if(site.origin==null) site.origin={x:0,y:0,z:0};
  return {schema:ACS_PROJECT_SCHEMA, project:{
    id:'prj_0', name:name||meta.name||'مشروع', site:site,
    buildings:[{id:bid, name:meta.name||'مبنى 1', building_type:bt, programs:[bt],
      position:{x:0,z:0,rotation:0}, active:true, building:data}],
    meta:{created_from:'phase1_building'}}};
}
/* يعيد عقدة المبنى بصيغة المرحلة 1 (يستهلكها العارض/المصدّر بلا تغيير) */
function activeBuilding(data){
  if(isBuildingModel(data)) return data;
  if(!isProjectModel(data)) return null;
  const bs=(data.project.buildings)||[];
  const a=bs.find(b=>b.active&&b.building)||bs[0];
  return a?a.building:null;
}
/* غلاف تصدير: هرمية المشروع + حقول المرحلة 1 في مكانها (توافق كامل للخلف) */
function projectEnvelope(selected){
  if(!isBuildingModel(selected)&&!isProjectModel(selected))return selected;
  // toProject fills legacy identifiers in place. Enrich the download's copy.
  const b=typeof structuredClone==='function'?structuredClone(selected):JSON.parse(JSON.stringify(selected));
  const pr=toProject(b);
  const bt=String((b.meta||{}).type||'residential').toLowerCase();
  const env=Object.assign({}, b);                       // كل حقول المرحلة 1 كما هي
  env.schema=ACS_PROJECT_SCHEMA;
  env.project={ id:pr.project.id, name:pr.project.name, site:pr.project.site,
    buildings:[{ id:'bld_0', name:(b.meta||{}).name||'مبنى 1', building_type:bt,
      programs:[bt], space_categories:__ACS_LATE.spaceCategories(bt),
      position:{x:0,z:0,rotation:0}, active:true, self:true }],
    meta:{created_from:'phase1_building',
          note:'حقول المبنى النشط في جذر الملف نفسه (توافق مع مستهلكي المرحلة 1)'}};
  // طبقة العلاقات (إضافية بالكامل) — قد تكون فارغة إن لم تُثبِتها البيانات
  try{
    env.relationships = buildRelationships(b,'bld_0');
    env.project.relationships = buildProjectRelationships(pr);
  }catch(e){ env.relationships=[]; env.project.relationships=[];
    /* KI-26/F-46: طبقةُ علاقاتٍ كاملة كانت تسقط إلى مصفوفتين فارغتين بلا
       أثر — الملفّ المصدَّر يبدو سليماً وهو بلا حافّة واحدة. تُحصى الآن. */
    acsBuildDefect('specialization_failed','RELATIONSHIPS_COMPILE_FAILED','REL'); }
  /* النموذج الإنشائي المصرَّف يُصدَّر إضافةً ولا يستبدل أي تمثيل معماري.
     احتياطات العرض لا تُصدَّر كبيانات إنشائية: كل عنصر يحمل مصدره. */
  try{
    if(b.structural){ env.structural = b.structural;            // كما ورد، بلا تعديل
      env.structural_compiled = __ACS_LATE.compileStructure(b,'bld_0'); }
  }catch(e){   /* KI-26/F-46: كان ‎catch(e){ }‎ فارغاً حرفياً */
    acsBuildDefect('specialization_failed','EXPORT_STRUCT_COMPILE_FAILED','STRUCT'); }
  /* نموذج MEP المصرَّف يُصدَّر إضافةً ولا يستبدل أي تمثيل معماري أو إنشائي.
     احتياطات العرض لا تُصدَّر كبيانات هندسية: كل عنصر يحمل مصدره. */
  try{
    if(b.mep){ env.mep = b.mep;                                 // كما ورد، بلا تعديل
      env.mep_compiled = __ACS_LATE.compileMep(b,'bld_0'); }
  }catch(e){   /* KI-26/F-46: كان ‎catch(e){ }‎ فارغاً حرفياً */
    acsBuildDefect('specialization_failed','EXPORT_MEP_COMPILE_FAILED','MEP'); }
  /* نموذج الحريق وسلامة الأرواح يُصدَّر إضافةً ولا يستبدل أي تمثيل آخر،
     ولا يُصدَّر احتياط عرض كبيانات هندسية. */
  try{
    if(b.fire_life_safety){ env.fire_life_safety = b.fire_life_safety;
      env.fire_life_safety_compiled = __ACS_LATE.compileFls(b,'bld_0'); }
  }catch(e){   /* KI-26/F-46: كان ‎catch(e){ }‎ فارغاً حرفياً */
    acsBuildDefect('specialization_failed','EXPORT_FLS_COMPILE_FAILED','FLS'); }
  return env;
}
/* ==================================================================
   المرحلة 2 — طبقة العلاقات العامة (Relationships Graph).
   رسم بياني عام يمثّل ارتباط الفراغات والمستويات — لكل أنواع المباني.
   لا إخلاء · لا حريق · لا MEP · لا إنشائي · لا إتاحة · لا مطابقة أكواد ·
   لا إيجاد مسارات. حواف بيانات فقط.
   مبدأ حاكم: وجود مجسّم لا يُثبت اتصالاً — الباب المجهول مقابله يبقى
   "unresolved"، والدرج على مستوى واحد لا يُنشئ حافة رأسية. ولا نُصدر أرقام ثقة.
   (نسخة مطابقة لـ acs_relations.py — يفرض التطابقَ اختبارُ التكافؤ.)
   ================================================================== */
const REL_TOUCH_EPS=0.02, REL_ADJ_TOL=0.20, REL_DOOR_PROBE=0.15, REL_CORE_TOL=1.50;
const REL_TYPES=['SPACE_ADJACENT','SPACE_CONNECTED','DOOR_CONNECTS','VERTICAL_CONNECTS','LEVEL_CONNECTS','BUILDING_ON_SITE'];
const REL_SOURCES=['user','ai_inference','system_generated','geometry_inference','rule'];
const REL_STATUSES=['confirmed','inferred','unresolved'];
function _relKind(o){
  const raw=String(o.kind||o.name||'').trim().toLowerCase();
  if(liftThing(raw)) return 'elevator';
  if(['stairs','stair','درج','سلم','staircase'].some(w=>raw.indexOf(w)>=0)) return 'stairs';
  return null;
}
function _relRect(r){ const a=(r.rect||[]).slice(0,4).map(Number);
  return (a.length===4&&a.every(v=>isFinite(v)))?a:null; }
function _relContains(a,b){ return (a[0]-0.01<=b[0] && a[1]-0.01<=b[1] &&
  a[0]+a[2]+0.01>=b[0]+b[2] && a[1]+a[3]+0.01>=b[1]+b[3] && (a[2]*a[3])>(b[2]*b[3])); }
function _relSpaceId(bid,tmpl,room,i){ return room.space_id||(bid+'.'+tmpl+'.'+(room.id||('sp_'+i))); }
function _relGapOverlap(a,b){
  const ox=Math.min(a[0]+a[2],b[0]+b[2])-Math.max(a[0],b[0]);
  const oz=Math.min(a[1]+a[3],b[1]+b[3])-Math.max(a[1],b[1]);
  let bestGap=null,bestOv=0;
  if(oz>REL_TOUCH_EPS) for(const g of [Math.abs(b[0]-(a[0]+a[2])),Math.abs(a[0]-(b[0]+b[2]))])
    if(bestGap===null||g<bestGap){bestGap=g;bestOv=oz;}
  if(ox>REL_TOUCH_EPS) for(const g of [Math.abs(b[1]-(a[1]+a[3])),Math.abs(a[1]-(b[1]+b[3]))])
    if(bestGap===null||g<bestGap){bestGap=g;bestOv=ox;}
  return [bestGap,bestOv];
}
function _relLevelsFor(b,tmpl){ return (b.levels||[]).filter(l=>l.template===tmpl)
  .map(l=>+(l.index||0)).sort((x,y)=>x-y); }
function _relLevelId(b,bid,idx){ const l=(b.levels||[]).find(l=>+(l.index||0)===idx);
  return (l&&l.id)||(bid+'.flr_'+idx); }
/* يبني حواف العلاقات لمبنى واحد — لا يعدّل الهندسة ولا يضيف عنصراً */
function buildRelationships(building,bid){
  bid=bid||'bld_0'; const rels=[]; let seq=0;
  const add=(t,frm,to,source,status,via,meta)=>{ seq++;
    const e={id:bid+'.rel_'+seq,type:t,from:frm,to:to,source:source,status:status};
    if(via!==undefined&&via!==null) e.via=via;
    if(meta) e.meta=meta; rels.push(e); return e; };
  const floors=building.floors||{};
  /* دليل معماري اختياري: إن أمكن تصريف الهندسة، فالباب المستضاف على جدار يفصل
     فراغين بالضبط يرفع الحافة من inferred إلى confirmed. غيابه لا يخفض شيئاً
     ولا يحذف حافة — الاستنتاج الهندسي القديم يبقى كما هو. */
  let _arch=null;
  /* KI-26/F-46: سقوط الدليل المعماري لا يحذف حافّة، لكنّه يُنزل كل حافّة
     من confirmed إلى inferred بلا خبر — يُحصى الآن. */
  try{ _arch=__ACS_LATE.compileArchitecture(building,bid); }
  catch(e){ _arch=null;
    acsBuildDefect('specialization_failed','REL_ARCH_EVIDENCE_UNAVAILABLE','ARCH'); }
  const _doorEvidence=(via,sid,other)=>{
    if(!_arch) return null;
    const ev=__ACS_LATE.archDoorConnectsConfirmed(_arch,via);
    if(!ev) return null;
    const s=ev.spaces.slice().sort();
    const want=[sid,other].sort();
    return (s.length===want.length&&s[0]===want[0]&&s[1]===want[1])?ev:null; };
  Object.keys(floors).forEach(tmpl=>{
    const rooms=((floors[tmpl]||{}).rooms||[]).filter(r=>_relRect(r));
    const recs=rooms.map((r,i)=>[_relSpaceId(bid,tmpl,r,i),_relRect(r),r]);
    for(let i=0;i<recs.length;i++) for(let j=i+1;j<recs.length;j++){
      const ra=recs[i][1], rb=recs[j][1];
      if(_relContains(ra,rb)||_relContains(rb,ra)) continue;
      const go=_relGapOverlap(ra,rb), gap=go[0], ov=go[1];
      if(gap===null||gap>REL_ADJ_TOL||ov<=REL_TOUCH_EPS) continue;
      add('SPACE_ADJACENT',recs[i][0],recs[j][0],'geometry_inference',
          gap<=REL_TOUCH_EPS?'confirmed':'inferred',null,
          {gap:+gap.toFixed(3),overlap:+ov.toFixed(2),template:tmpl});
    }
    recs.forEach(rec=>{
      const sid=rec[0], rc=rec[1], room=rec[2];
      const x=rc[0],z=rc[1],w=rc[2],d=rc[3];
      (room.doors||[]).forEach((dr,di)=>{
        const e=String(dr.edge||'N').toUpperCase().slice(0,1);
        const off=+(dr.offset||0); let px,pz;
        if(e==='N'){px=x+off; pz=z-REL_DOOR_PROBE;}
        else if(e==='S'){px=x+off; pz=z+d+REL_DOOR_PROBE;}
        else if(e==='W'){px=x-REL_DOOR_PROBE; pz=z+off;}
        else {px=x+w+REL_DOOR_PROBE; pz=z+off;}
        const via=dr.id||sid+'.door_'+di, cands=[];
        recs.forEach(r2=>{ if(r2[0]===sid||_relContains(r2[1],rc)) return;
          const b=r2[1];
          if(b[0]-0.01<=px&&px<=b[0]+b[2]+0.01&&b[1]-0.01<=pz&&pz<=b[1]+b[3]+0.01) cands.push(r2[0]); });
        if(cands.length===1){
          const ev=_doorEvidence(via,sid,cands[0]);
          const meta={edge:e,template:tmpl};
          if(ev){ meta.wall_id=ev.wall_id; meta.evidence_basis=ev.basis; }
          add('DOOR_CONNECTS',sid,cands[0],'geometry_inference',ev?'confirmed':'inferred',via,meta);
        }
        else add('DOOR_CONNECTS',sid,null,'geometry_inference','unresolved',via,
          {edge:e,template:tmpl,reason:cands.length?'ambiguous':'no_adjacent_space',candidates:cands.length});
      });
    });
  });
  // الاتصال الرأسي: تجميع "نوى رأسية" بالموضع عبر المستويات (مطابق لبايثون)
  const inst=[];
  Object.keys(floors).forEach(tmpl=>{
    const lv=_relLevelsFor(building,tmpl);
    ((floors[tmpl]||{}).rooms||[]).forEach((room,i)=>{
      const rc=_relRect(room); if(!rc) return;
      const sid=_relSpaceId(bid,tmpl,room,i);
      (room.objects||[]).forEach((o,oi)=>{
        const k=_relKind(o); if(!k) return;
        const ox=(o.x!==undefined&&o.x!==null)?+o.x:rc[2]/2;
        const oz=(o.z!==undefined&&o.z!==null)?+o.z:rc[3]/2;
        const via=sid+'.'+k+'_'+oi;
        (lv.length?lv:[null]).forEach(li=>inst.push({level:li,kind:k,x:rc[0]+ox,z:rc[1]+oz,via:via,space:sid}));
      });
    });
  });
  const cores=[];
  inst.forEach(it=>{
    let hit=null;
    for(const c of cores) if(c.kind===it.kind&&Math.abs(c.x-it.x)<=REL_CORE_TOL&&Math.abs(c.z-it.z)<=REL_CORE_TOL){hit=c;break;}
    if(hit) hit.items.push(it); else cores.push({kind:it.kind,x:it.x,z:it.z,items:[it]});
  });
  const pairs={};
  cores.forEach(c=>{
    const lvls=Array.from(new Set(c.items.filter(i=>i.level!==null).map(i=>i.level))).sort((a,b)=>a-b);
    const via=Array.from(new Set(c.items.map(i=>i.via))).sort()[0];
    if(lvls.length<2){
      add('VERTICAL_CONNECTS', lvls.length?_relLevelId(building,bid,lvls[0]):null, null,
          'geometry_inference','unresolved',via,
          {kind:c.kind,serviced_levels:lvls,reason:'single_level_instance'});
      return; }
    const ep={};
    c.items.forEach(i=>{ if(i.level!==null&&ep[String(i.level)]===undefined) ep[String(i.level)]=i.space; });
    for(let n=0;n<lvls.length-1;n++){
      const fa=_relLevelId(building,bid,lvls[n]), fb=_relLevelId(building,bid,lvls[n+1]);
      add('VERTICAL_CONNECTS',fa,fb,'geometry_inference','inferred',via,
          {kind:c.kind,serviced_levels:lvls,from_space:ep[String(lvls[n])],to_space:ep[String(lvls[n+1])],
           from_level:lvls[n],to_level:lvls[n+1]});
      const key=fa+'||'+fb; (pairs[key]=pairs[key]||new Set()).add(c.kind);
    }
  });
  Object.keys(pairs).sort().forEach(key=>{ const p=key.split('||');
    add('LEVEL_CONNECTS',p[0],p[1],'system_generated','inferred',null,
        {kinds:Array.from(pairs[key]).sort()}); });
  return rels;
}
/* علاقات مستوى المشروع: BUILDING_ON_SITE */
function buildProjectRelationships(project){
  const pr=(project||{}).project||{}, siteId=(pr.site||{}).id||'site_0';
  return (pr.buildings||[]).map((b,i)=>({
    id:(pr.id||'prj_0')+'.rel_'+(i+1), type:'BUILDING_ON_SITE',
    from:b.id, to:siteId, source:'system_generated', status:'confirmed',
    meta:{position:b.position||{x:0,z:0,rotation:0}, building_type:b.building_type}}));
}
/* فحوص بنيوية فقط — لا قواعد هندسية */
function validateRelationships(rels,building,bid,allowCross){
  bid=bid||'bld_0'; const issues=[], spaces=new Set(), levels=new Set();
  if(building){
    Object.keys(building.floors||{}).forEach(tmpl=>
      ((building.floors[tmpl]||{}).rooms||[]).forEach((r,i)=>spaces.add(_relSpaceId(bid,tmpl,r,i))));
    (building.levels||[]).forEach(l=>levels.add(l.id||(bid+'.flr_'+(+(l.index||0)))));
  }
  const seen=new Set(), ids=new Set();
  (rels||[]).forEach(e=>{
    if(ids.has(e.id)) issues.push('duplicate relationship id: '+e.id); ids.add(e.id);
    if(REL_TYPES.indexOf(e.type)<0) issues.push('unknown relationship type: '+e.type);
    if(REL_SOURCES.indexOf(e.source)<0) issues.push('['+e.id+'] invalid source: '+e.source);
    if(REL_STATUSES.indexOf(e.status)<0) issues.push('['+e.id+'] invalid status: '+e.status);
    if(e.source==='rule') issues.push('['+e.id+'] source=rule requires real rule evidence (none in this phase)');
    if(e.from&&e.to&&e.from===e.to) issues.push('['+e.id+'] self-link: '+e.from);
    if(e.status!=='unresolved'&&(e.from==null||e.to==null)) issues.push('['+e.id+'] resolved edge missing endpoint');
    if(e.type==='DOOR_CONNECTS'&&!e.via) issues.push('['+e.id+"] DOOR_CONNECTS requires 'via'");
    const key=[e.type,e.from,e.to,e.via].join('|');
    if(seen.has(key)) issues.push('['+e.id+'] duplicate edge '+key); seen.add(key);
    if(building) [e.from,e.to].forEach(ep=>{ if(!ep) return;
      if(e.type==='VERTICAL_CONNECTS'||e.type==='LEVEL_CONNECTS'){
        if(!levels.has(ep)) issues.push('['+e.id+'] dangling level ref: '+ep);
      }else if(['SPACE_ADJACENT','SPACE_CONNECTED','DOOR_CONNECTS'].indexOf(e.type)>=0){
        if(!spaces.has(ep)) issues.push('['+e.id+'] dangling space ref: '+ep);
      }
      if(!allowCross && String(ep).indexOf(bid+'.')!==0)
        issues.push('['+e.id+'] cross-building reference without permission: '+ep);
    });
  });
  return issues;
}
function relationshipSummary(rels){
  const out={}; (rels||[]).forEach(e=>{ out[e.type]=(out[e.type]||0)+1; });
  out.unresolved=(rels||[]).filter(e=>e.status==='unresolved').length;
  out.total=(rels||[]).length; return out;
}
/* ==================================================================
   المرحلة 2 — أساس التنقّل والمسارات (Circulation / Pathfinding).
   يشتقّ رسم تنقّل من رسم العلاقات ويجيب فقط: هل يوجد مسار اتصال؟
   لا إخلاء · لا حريق · لا إتاحة · لا مطابقة كود · لا مسافات ملفّقة · لا ثقة رقمية.
   SPACE_ADJACENT ليس عبوراً · unresolved لا يدخل المسار · BUILDING_ON_SITE ليست مشياً.
   عقدة = فراغ على مستوى: "<space_id>@<level>"  (نسخة مطابقة لـ acs_navigation.py)
   ================================================================== */
const NAV_TRAVERSABLE=['confirmed','inferred'];
function navNodeId(sp,lv){ return sp+'@'+lv; }
function _navLevelsForTemplate(b,tmpl){ return (b.levels||[]).filter(l=>l.template===tmpl)
  .map(l=>+(l.index||0)).sort((x,y)=>x-y); }
function _navCentroids(b,bid){ const out={};
  Object.keys(b.floors||{}).forEach(tmpl=>((b.floors[tmpl]||{}).rooms||[]).forEach((r,i)=>{
    const rc=r.rect; if(!rc||rc.length<4) return;
    const sid=r.space_id||(bid+'.'+tmpl+'.'+(r.id||('sp_'+i)));
    out[sid]=[+rc[0]+ +rc[2]/2, +rc[1]+ +rc[3]/2]; })); return out; }
function knownSpaces(b,bid){ const out=new Set();
  Object.keys(b.floors||{}).forEach(tmpl=>((b.floors[tmpl]||{}).rooms||[]).forEach((r,i)=>
    out.add(r.space_id||(bid+'.'+tmpl+'.'+(r.id||('sp_'+i)))))); return out; }
function buildNavGraph(building,rels,bid,includeUnresolved){
  bid=bid||'bld_0'; const nodes={},adj={},edges=[],cent=_navCentroids(building,bid);
  const ensure=(nid,sp,lv)=>{ if(!nodes[nid]){nodes[nid]={id:nid,space:sp,level:lv,centroid:cent[sp]||null};adj[nid]=[];} };
  const link=(a,b,e)=>{ edges.push(e); adj[a].push({to:b,edge:e}); adj[b].push({to:a,edge:e}); };
  const ok=NAV_TRAVERSABLE.concat(includeUnresolved?['unresolved']:[]);
  (rels||[]).forEach(rel=>{ const t=rel.type, st=rel.status, meta=rel.meta||{};
    if(t==='DOOR_CONNECTS'){
      if(ok.indexOf(st)<0||!rel.from||!rel.to) return;
      _navLevelsForTemplate(building,meta.template).forEach(lv=>{
        const a=navNodeId(rel.from,lv), b=navNodeId(rel.to,lv);
        ensure(a,rel.from,lv); ensure(b,rel.to,lv);
        link(a,b,{type:'door',via:rel.via,rel_id:rel.id,source:rel.source,status:st,level:lv}); });
    }else if(t==='VERTICAL_CONNECTS'){
      if(ok.indexOf(st)<0) return;
      const fs=meta.from_space, ts=meta.to_space, fl=meta.from_level, tl=meta.to_level;
      if(fs==null||ts==null||fl==null||tl==null) return;
      const a=navNodeId(fs,fl), b=navNodeId(ts,tl);
      ensure(a,fs,fl); ensure(b,ts,tl);
      link(a,b,{type:'vertical',kind:meta.kind,via:rel.via,rel_id:rel.id,source:rel.source,
                status:st,from_level:fl,to_level:tl});
    } /* غير ذلك: ليست حواف مشي */ });
  return {nodes:nodes,adj:adj,edges:edges,building_id:bid};
}
function _navResolve(nav,ref,spaces){
  if(!ref) return [null,'empty_reference','invalid'];
  ref=String(ref); const base=ref.split('@')[0];
  if(ref.indexOf('@')>=0){
    if(nav.nodes[ref]) return [ref,null,'ok'];
    return spaces.has(base)?[null,'space_has_no_eligible_edges','no_edges']:[null,'unknown_space','invalid']; }
  const c=Object.keys(nav.nodes).filter(n=>nav.nodes[n].space===ref);
  if(!c.length) return spaces.has(ref)?[null,'space_has_no_eligible_edges','no_edges']:[null,'unknown_space','invalid'];
  if(c.length>1) return [null,'ambiguous_level:specify space@level ('+c.sort().join(',')+')','invalid'];
  return [c[0],null,'ok'];
}
function findPath(building,rels,frm,to,bid,includeUnresolved){
  bid=bid||'bld_0';
  const res={status:null,from:frm,to:to,nodes:[],edges:[],transitions:[],hops:null,
             resolution:null,distance:null,distance_status:'NOT_MEASURED',metrics:{},reason:null};
  const bof=x=>x?String(x).split('.')[0]:null;
  if(bof(frm)&&bof(to)&&bof(frm)!==bof(to)){
    res.status='NOT_SUPPORTED_INTER_BUILDING';
    res.reason='physical inter-building circulation is not implemented'; return res; }
  const nav=buildNavGraph(building,rels,bid,includeUnresolved), spaces=knownSpaces(building,bid);
  /* كل NO_PATH صارم يقول إن كان مسار عبر علاقات غير محسومة موجوداً، ومنه فراغ طرفه
     بلا حافة مؤهَّلة — مراجعة 39 (acs_navigation.find_path) */
  const noPath=reason=>{ res.status='NO_PATH'; res.reason=reason;
    if(!includeUnresolved){ const alt=findPath(building,rels,frm,to,bid,true);
      res.unresolved_alternative_exists=(alt.status==='FOUND'); }
    return res; };
  const A=_navResolve(nav,frm,spaces); if(A[0]===null){ if(A[2]==='no_edges') return noPath(A[1]); res.status='INVALID_SOURCE'; res.reason=A[1]; return res; }
  const B=_navResolve(nav,to,spaces);  if(B[0]===null){ if(B[2]==='no_edges') return noPath(B[1]); res.status='INVALID_TARGET'; res.reason=B[1]; return res; }
  const a=A[0], b=B[0];
  if(a===b){ res.status='FOUND'; res.from=a; res.to=b; res.nodes=[a]; res.hops=0;
    res.resolution='confirmed';
    res.metrics={horizontal_centroid_m:0,vertical_transitions:0,measured_segments:'0/0'}; return res; }
  const prev={}, seen=new Set([a]); prev[a]=null; const q=[a];
  while(q.length){ const cur=q.shift(); if(cur===b) break;
    (nav.adj[cur]||[]).slice().sort((x,y)=>(x.to<y.to?-1:x.to>y.to?1:
        (String(x.edge.rel_id)<String(y.edge.rel_id)?-1:1))).forEach(nb=>{
      if(seen.has(nb.to)) return; seen.add(nb.to); prev[nb.to]=[cur,nb.edge]; q.push(nb.to); }); }
  if(prev[b]===undefined)
    return noPath('no eligible edge chain (unresolved edges are never traversed)');
  const chain=[]; let cur=b;
  while(prev[cur]!==null){ const pe=prev[cur]; chain.push([pe[0],pe[1],cur]); cur=pe[0]; }
  chain.reverse();
  const nodes=[a].concat(chain.map(c=>c[2])), edges=chain.map(c=>c[1]);
  let horiz=0,measured=0,verticals=0; const transitions=[];
  chain.forEach(c=>{ const p=c[0],e=c[1],n=c[2];
    if(e.type==='door'){
      transitions.push({type:'door',via:e.via,from:nav.nodes[p].space,to:nav.nodes[n].space,
        level:e.level,source:e.source,status:e.status});
      const ca=nav.nodes[p].centroid, cb=nav.nodes[n].centroid;
      if(ca&&cb){ horiz+=Math.sqrt(Math.pow(ca[0]-cb[0],2)+Math.pow(ca[1]-cb[1],2)); measured++; }
    }else{ verticals++;
      transitions.push({type:'vertical',kind:e.kind,via:e.via,
        from_level:nav.nodes[p].level,to_level:nav.nodes[n].level,
        from:nav.nodes[p].space,to:nav.nodes[n].space,source:e.source,status:e.status,
        distance_measurable:false}); } });
  const sts=new Set(edges.map(e=>e.status));
  res.status='FOUND'; res.from=a; res.to=b; res.nodes=nodes; res.edges=edges;
  res.transitions=transitions; res.hops=edges.length;
  res.resolution = sts.has('unresolved')?'unresolved'
                 : (sts.size===1&&sts.has('confirmed'))?'confirmed':'contains_inferred_edges';
  res.distance=null; res.distance_status=measured?'PARTIAL':'NOT_MEASURED';
  res.metrics={horizontal_centroid_m:+horiz.toFixed(2),vertical_transitions:verticals,
    measured_segments:measured+'/'+edges.length,
    note:'مسافة بين مراكز الفراغات — ليست مسافة مشي، والانتقال الرأسي غير مقيس'};
  return res;
}
function validatePath(building,rels,result,bid){
  bid=bid||'bld_0'; const issues=[]; if(result.status!=='FOUND') return issues;
  const nav=buildNavGraph(building,rels,bid,false), nodes=result.nodes||[];
  if(!nodes.length){ issues.push('empty path'); return issues; }
  if(nodes[0]!==result.from) issues.push('first node != requested source');
  if(nodes[nodes.length-1]!==result.to) issues.push('last node != requested target');
  nodes.forEach(n=>{ if(!nav.nodes[n]) issues.push('unknown node in path: '+n); });
  for(let i=0;i<nodes.length-1;i++)
    if(!(nav.adj[nodes[i]]||[]).some(x=>x.to===nodes[i+1]))
      issues.push('no eligible edge between '+nodes[i]+' and '+nodes[i+1]);
  (result.edges||[]).forEach(e=>{ if(e.status==='unresolved') issues.push('path traverses an unresolved edge (forbidden)'); });
  (result.transitions||[]).forEach(t=>{ if(t.type==='vertical'&&(t.from_level==null||t.to_level==null))
    issues.push('vertical transition without valid levels'); });
  if(new Set(nodes.map(n=>String(n).split('.')[0])).size>1) issues.push('path crosses buildings');
  return issues;
}
function navIssues(building,rels,bid){ bid=bid||'bld_0';
  const nav=buildNavGraph(building,rels,bid,false);
  return {isolated_nodes:Object.keys(nav.nodes).filter(n=>!(nav.adj[n]||[]).length).sort(),
          node_count:Object.keys(nav.nodes).length, edge_count:nav.edges.length}; }
function pathSummary(r){
  if(r.status!=='FOUND') return 'لا يوجد مسار اتصال: '+r.status+' ('+(r.reason||'')+')';
  const parts=[String(r.nodes[0]).split('@')[0]];
  (r.transitions||[]).forEach(t=>{
    if(t.type==='door'){ parts.push('باب '+(t.via||'')); parts.push(t.to); }
    else { parts.push((t.kind==='stairs'?'درج ':'مصعد ')+(t.via||'')+' (مستوى '+t.from_level+' ← '+t.to_level+')'); parts.push(t.to); } });
  return 'مسار تنقّل حسب العلاقات الحالية ('+(r.hops||0)+' انتقال، '+r.resolution+'): '+parts.join(' → ');
}
/* ==================================================================
   المرحلة 2 — أساس المخارج والإخلاء (طوبولوجيا فقط).
   يجيب: ما المخارج المُمثَّلة؟ وأي الفراغات تصل إليها عبر رسم الاتصال؟
   لا يجيب: آمن؟ مطابق؟ نظامي؟ مسافة ضمن الحد؟ عدد المخارج كافٍ؟ درج محمي؟
   مصعد يجوز؟ — كلها تحتاج محرّك قواعد غير موجود. compliance = NOT_EVALUATED.
   يعيد استخدام رسم التنقّل بلا تكرار. (نسخة مطابقة لـ acs_egress.py)
   ================================================================== */
const EG_DESTINATIONS=['exterior','site','protected_area','unknown'];
const EG_SOURCES=['user','ai_inference','system_generated','geometry_inference','rule'];
const EG_STATUSES=['confirmed','inferred','unresolved'];
const EG_USABLE=['confirmed','inferred'];
const EG_PEOPLE=['person','worker','visitor','engineer','child'];
const EG_PROBE=0.15, EG_MARGIN=0.05;
function _egRect(r){ const rc=r.rect; return (rc&&rc.length>=4)?rc.slice(0,4).map(Number):null; }
function _egSid(bid,tmpl,room,i){ return room.space_id||(bid+'.'+tmpl+'.'+(room.id||('sp_'+i))); }
function _egFootprint(rooms){ let xs=[],zs=[],xe=[],ze=[];
  rooms.forEach(r=>{ const rc=_egRect(r); if(rc){xs.push(rc[0]);zs.push(rc[1]);xe.push(rc[0]+rc[2]);ze.push(rc[1]+rc[3]);} });
  return xs.length?[Math.min(...xs),Math.min(...zs),Math.max(...xe),Math.max(...ze)]:null; }
function _egProbe(rc,edge,off){ const x=rc[0],z=rc[1],w=rc[2],d=rc[3];
  const e=String(edge||'N').toUpperCase().slice(0,1);
  if(e==='N') return [x+off,z-EG_PROBE]; if(e==='S') return [x+off,z+d+EG_PROBE];
  if(e==='W') return [x-EG_PROBE,z+off]; return [x+w+EG_PROBE,z+off]; }
function extractExits(building,rels,bid){
  bid=bid||'bld_0'; const exits=[]; let seq=0;
  const resolvedVia=new Set((rels||[]).filter(r=>r.type==='DOOR_CONNECTS'&&r.to).map(r=>r.via));
  const add=(lv,sp,via,dest,src,st,meta)=>{ seq++;
    const e={id:bid+'.exit_'+seq,type:'exit',building_id:bid,
      level_id:(lv!=null?bid+'.flr_'+lv:null),level:lv,space_id:sp,via:via,
      destination:dest,source:src,status:st}; if(meta) e.meta=meta; exits.push(e); };
  Object.keys(building.floors||{}).forEach(tmpl=>{
    const rooms=(building.floors[tmpl]||{}).rooms||[], fp=_egFootprint(rooms);
    const levels=(building.levels||[]).filter(l=>l.template===tmpl).map(l=>+(l.index||0)).sort((a,b)=>a-b);
    rooms.forEach((room,i)=>{ const rc=_egRect(room); if(!rc) return;
      const sid=_egSid(bid,tmpl,room,i); let hasExt=false;
      (room.doors||[]).forEach((dr,di)=>{ const via=dr.id||sid+'.door_'+di;
        if(dr.exit===true||dr.destination){
          const d=dr.destination||'exterior';
          levels.forEach(lv=>add(lv,sid,via,EG_DESTINATIONS.indexOf(d)>=0?d:'unknown',
            dr.source||'user','confirmed',{basis:'explicit_door_flag'}));
          hasExt=true; return; }
        if(resolvedVia.has(via)||!fp) return;
        const p=_egProbe(rc,dr.edge,+(dr.offset||0));
        const outside=(p[0]<fp[0]-EG_MARGIN||p[0]>fp[2]+EG_MARGIN||p[1]<fp[1]-EG_MARGIN||p[1]>fp[3]+EG_MARGIN);
        if(outside){ levels.forEach(lv=>add(lv,sid,via,'exterior','geometry_inference','inferred',
            {basis:'door_probe_outside_level_footprint'})); hasExt=true; } });
      if(!hasExt) (room.points||[]).forEach((pt,pi)=>{ if(String(pt.type)!=='exit') return;
        const src=pt.auto?'system_generated':'user';
        levels.forEach(lv=>add(lv,sid,sid+'.exitpoint_'+pi,'unknown',src,'unresolved',
          {basis:'exit_marker_without_proven_exterior_door'})); });
    });
  });
  return exits;
}
function usableExits(ex){ return (ex||[]).filter(e=>EG_USABLE.indexOf(e.status)>=0); }
function _egPeople(building,spaceId,bid){ bid=bid||'bld_0'; let n=0;
  Object.keys(building.floors||{}).forEach(tmpl=>((building.floors[tmpl]||{}).rooms||[]).forEach((r,i)=>{
    if(_egSid(bid,tmpl,r,i)!==spaceId) return;
    (r.objects||[]).forEach(o=>{ if(EG_PEOPLE.indexOf(String(o.kind||'').toLowerCase())>=0) n+=Math.max(1,+(o.count||1)); }); }));
  return n; }
function _egChars(route){ const tr=route.transitions||[], v=tr.filter(t=>t.type==='vertical');
  const lv=new Set(); v.forEach(t=>{lv.add(t.from_level);lv.add(t.to_level);});
  return {door_count:tr.filter(t=>t.type==='door').length, vertical_transition_count:v.length,
    uses_stairs:v.some(t=>t.kind==='stairs'), uses_elevator:v.some(t=>t.kind==='elevator'),
    levels_crossed:lv.size?Math.max(0,lv.size-1):0,
    contains_inferred_edges:route.resolution==='contains_inferred_edges',
    contains_unresolved_edges:false}; }
function findEgress(building,rels,origin,bid){
  bid=bid||'bld_0';
  const out={status:null,origin:origin,exit:null,route:null,alternative_exits:[],
    unreachable_exits:[],resolution:null,distance:null,distance_status:'NOT_MEASURED',
    compliance:'NOT_EVALUATED',selection_basis:'minimum_hops',selection_basis_reason:null,
    distance_measurement:null,characteristics:null,represented_people_count:0,reason:null};
  if(origin&&String(origin).indexOf(bid+'.')!==0){
    out.status='NOT_SUPPORTED_INTER_BUILDING';
    out.reason='egress is evaluated within one building only'; return out; }
  const exits=extractExits(building,rels,bid);
  if(!exits.length){ out.status='NO_EXIT_DEFINED';
    out.reason='no exit is represented in the model (none was invented)'; return out; }
  const ok=usableExits(exits);
  if(!ok.length){ out.status='UNRESOLVED_EXIT';
    out.reason='exit markers exist but their destination is not proven';
    out.unreachable_exits=exits.map(e=>e.id); return out; }
  const probe=findPath(building,rels,origin,origin,bid);
  if(probe.status==='INVALID_SOURCE'||probe.status==='INVALID_TARGET'){
    out.status=/ambiguous_level/.test(String(probe.reason))?'AMBIGUOUS_ORIGIN':'INVALID_ORIGIN';
    out.reason=probe.reason; return out; }
  /* مخرج في غرفة المنشأ نفسها: مسار صفر انتقالات وإن لم تكن للغرفة حافة داخلية
     مؤهَّلة — مراجعة 45 (acs_egress.find_egress) */
  const oBase=String(origin).split('@')[0];
  const oLevel=String(origin).indexOf('@')>=0?String(origin).slice(String(origin).indexOf('@')+1):null;
  const ownLevels=Array.from(new Set(ok.filter(e=>e.space_id===oBase&&e.level!=null)
    .map(e=>String(e.level)))).sort();
  const inRoom=e=>{ if(e.space_id!==oBase||e.level==null) return null;
    const lv=String(e.level);
    if(!(oLevel===lv||(oLevel===null&&ownLevels.length===1&&ownLevels[0]===lv))) return null;
    const node=navNodeId(e.space_id,e.level);
    return {status:'FOUND',from:node,to:node,nodes:[node],edges:[],transitions:[],hops:0,
      resolution:'confirmed',distance:null,distance_status:'NOT_MEASURED',
      metrics:{horizontal_centroid_m:0,vertical_transitions:0,measured_segments:'0/0'},reason:null}; };
  const cands=[], unreach=[];
  ok.forEach(e=>{ const target=(e.level!=null)?navNodeId(e.space_id,e.level):e.space_id;
    let r=findPath(building,rels,origin,target,bid);
    if(r.status==='NO_PATH') r=inRoom(e)||r;
    if(r.status==='FOUND') cands.push({exit:e,route:r,hops:r.hops});
    else unreach.push({exit_id:e.id,status:r.status,reason:r.reason}); });
  out.unreachable_exits=unreach;
  if(!cands.length){ out.status='NO_PATH'; out.reason='NO_PATH_TO_REPRESENTED_EXIT'; return out; }
  /* قياس هندسي إضافي (لا يُنشئ اتصالاً ولا يغيّر الطوبولوجيا).
     نقطة الوجهة هي مرساة باب المخرج نفسه من هندسة النموذج، لا مركز الفراغ. */
  const roomsIdx=_dsRooms(building,bid);
  const _egArch=architectureOf(building,bid);      /* مرّة واحدة لكل المرشّحين */
  cands.forEach(c=>{ const vd=_viaDoor(c.exit.via,roomsIdx), sp=vd[0], di=vd[1];
    const destPt=(sp!==null&&Object.prototype.hasOwnProperty.call(roomsIdx,sp))
      ?doorAnchor(roomsIdx[sp],di,_egArch,sp):null;
    c.measurement=measurePath(building,c.route,bid,null,destPt,_egArch); });
  const allComplete=cands.every(c=>c.measurement.distance_status==='COMPLETE');
  let selBasis,selReason;
  if(allComplete){
    // مسموح فقط لأن كل المرشّحين مقيسون بالكامل من هندسة النموذج
    cands.sort((a,b)=>a.measurement.walking_distance_m-b.measurement.walking_distance_m||
                      (a.exit.id<b.exit.id?-1:(a.exit.id>b.exit.id?1:0)));
    selBasis='minimum_measured_walking_distance';
    selReason='all candidate routes measured COMPLETE from model geometry';
  } else {
    cands.sort((a,b)=>a.hops-b.hops||(a.exit.id<b.exit.id?-1:(a.exit.id>b.exit.id?1:0)));
    selBasis='minimum_hops';
    const by={}; cands.forEach(c=>{ const st=c.measurement.distance_status;
      if(st!=='COMPLETE') by[st]=(by[st]||0)+1; });
    selReason='geometric shortest route not claimed: '+
      Object.keys(by).sort().map(k=>by[k]+' '+k).join(', '); }
  const best=cands[0], m=best.measurement;
  out.status='FOUND'; out.exit=best.exit; out.route=best.route; out.resolution=best.route.resolution;
  out.distance=(m.walking_distance_m===undefined?null:m.walking_distance_m);
  out.distance_status=m.distance_status;
  out.distance_measurement=m;
  out.selection_basis=selBasis; out.selection_basis_reason=selReason;
  out.characteristics=_egChars(best.route);
  out.represented_people_count=_egPeople(building,String(origin).split('@')[0],bid);
  out.metrics=best.route.metrics;
  out.alternative_exits=cands.slice(1).map(c=>({exit_id:c.exit.id,hops:c.hops,
    characteristics:_egChars(c.route),distance_status:c.measurement.distance_status,
    walking_distance_m:(c.measurement.walking_distance_m===undefined?null:c.measurement.walking_distance_m)}));
  return out;
}
function auditEgress(building,rels,bid){
  bid=bid||'bld_0';
  const exits=extractExits(building,rels,bid), ok=usableExits(exits);
  const nav=buildNavGraph(building,rels,bid,false);
  const starts=ok.map(e=>navNodeId(e.space_id,e.level)).filter(n=>nav.nodes[n]);
  const seen=new Set(starts); const q=starts.slice();
  while(q.length){ const cur=q.shift();
    (nav.adj[cur]||[]).forEach(nb=>{ if(!seen.has(nb.to)){seen.add(nb.to);q.push(nb.to);} }); }
  const nodes=Object.keys(nav.nodes), total=knownSpaces(building,bid).size;
  const covered=new Set(nodes.map(n=>nav.nodes[n].space));
  return {spaces:total,nav_nodes:nodes.length,exits_total:exits.length,
    confirmed_exits:exits.filter(e=>e.status==='confirmed').length,
    inferred_exits:exits.filter(e=>e.status==='inferred').length,
    unresolved_exits:exits.filter(e=>e.status==='unresolved').length,
    nodes_with_reachable_exit:nodes.filter(n=>seen.has(n)).length,
    nodes_without_reachable_exit:nodes.filter(n=>!seen.has(n)).length,
    spaces_without_nav_edges:Math.max(0,total-covered.size),
    compliance:'NOT_EVALUATED'}; }
function validateExits(building,exits,bid){
  bid=bid||'bld_0'; const issues=[],ids=new Set(),seen=new Set();
  const spaces=knownSpaces(building,bid);
  const levels=new Set((building.levels||[]).map(l=>+(l.index||0)));
  (exits||[]).forEach(e=>{
    if(ids.has(e.id)) issues.push('duplicate exit id: '+e.id); ids.add(e.id);
    if(EG_SOURCES.indexOf(e.source)<0) issues.push('['+e.id+'] invalid source: '+e.source);
    if(e.source==='rule') issues.push('['+e.id+'] source=rule requires real rule evidence (none in this phase)');
    if(EG_STATUSES.indexOf(e.status)<0) issues.push('['+e.id+'] invalid status: '+e.status);
    if(EG_DESTINATIONS.indexOf(e.destination)<0) issues.push('['+e.id+'] invalid destination: '+e.destination);
    if(!spaces.has(e.space_id)) issues.push('['+e.id+'] dangling space: '+e.space_id);
    if(e.level!=null&&!levels.has(e.level)) issues.push('['+e.id+'] invalid level: '+e.level);
    if(!e.via) issues.push('['+e.id+'] exit without via element');
    if(e.building_id!==bid||String(e.space_id).indexOf(bid+'.')!==0) issues.push('['+e.id+'] exit points to another building');
    const key=[e.space_id,e.via,e.level].join('|');
    if(seen.has(key)) issues.push('['+e.id+'] duplicate exit definition '+key); seen.add(key);
  });
  return issues; }
function egressSummary(r){
  if(r.status==='FOUND'){ const c=r.characteristics||{};
    const head='مسار مرشّح إلى مخرج ممثّل في النموذج ('+((r.route||{}).hops||0)+' انتقال، أبواب '+
      (c.door_count||0)+'، انتقالات رأسية '+(c.vertical_transition_count||0)+
      (c.uses_stairs?'، يستخدم درجاً':(c.uses_elevator?'، يستخدم مصعداً':''))+') — ';
    if(r.distance_status==='COMPLETE'&&r.distance!==null&&r.distance!==undefined)
      return head+'المسافة الهندسية المقاسة '+_fx2(r.distance)+' م من هندسة النموذج، ولم تُقيَّم أي مطابقة.';
    return head+'المسافة الفعلية للمشي لم تُحسب، ولم تُقيَّم أي مطابقة.'; }
  if(r.status==='NO_EXIT_DEFINED') return 'لا يوجد مخرج ممثّل في النموذج (لم يُختلق أي مخرج).';
  if(r.status==='NO_PATH') return 'لا يوجد مسار اتصال معروف إلى أي مخرج ممثّل.';
  if(r.status==='UNRESOLVED_EXIT') return 'توجد علامات مخارج لكن وجهتها غير مُثبتة — لا تُعتمد مقصداً.';
  return 'تعذّر التقييم الطوبولوجي: '+r.status+' ('+(r.reason||'')+')'; }
/* ==================================================================
   المرحلة 2 — أساس قياس المسافة الهندسية الحقيقية (نسخة مطابقة لـ acs_distance.py).
   يقيس فقط: كم متراً يمكن قياسه فعلياً من هندسة النموذج على مسار موجود أصلاً.
   لا يجيب إطلاقاً: هل المسافة نظامية/ضمن الحد/آمنة/مطابقة؟ — لا محرّك أكواد هنا.
   مبادئ: الهندسة تَقيس مساراً موجوداً ولا تُنشئ اتصالاً • ممنوع تحويل مسافة
   مراكز الفراغات إلى مسافة مشي • ممنوع اختراع هندسة درج • رحلة المصعد ليست
   مشياً • COMPLETE لا تُستعمل إن كان أي مقطع مطلوب غير مقيس • الأشكال غير
   المستطيلة ⇒ GEOMETRY_NOT_SUPPORTED (لا خط مستقيم عبر الجدران).
   ================================================================== */
const DIST_STATUSES=['COMPLETE','PARTIAL','NOT_MEASURED','GEOMETRY_NOT_SUPPORTED','INVALID_PATH'];
const DIST_BASES=['door_geometry','straight_line_inside_rect','corridor_centerline',
                  'stair_geometry','centroid_fallback','unmeasured'];
const CORRIDOR_ASPECT=3.0;   // نسبة طول/عرض تُعامل بها المساحة كممر (هندسي، لا اسمي)
/* تقريب مطابق لسلوك round() في بايثون (نصف إلى الزوجي على القيم المتعادلة تماماً) */
function _pyRound(x,nd){
  if(x===null||x===undefined||typeof x!=='number'||!isFinite(x)) return x;
  /* toFixed تنتج صيغة أسّية عند 1e21 فما فوق، فيتحوّل التحليل إلى قيمة خاطئة
     تماماً (1e308 كانت تصير 0.000001). عند هذا الحجم لا يبقى للتقريب العشري
     أثر رياضي، فتُعاد القيمة كما هي — وهو ما تفعله round في بايثون بالضبط. */
  if(Math.abs(x)>=1e21) return x;
  const neg=x<0, v=Math.abs(x), s=v.toFixed(20), dot=s.indexOf('.');
  const ip=s.slice(0,dot), fp=s.slice(dot+1);
  const keep=fp.slice(0,nd), rest=fp.slice(nd);
  let n=parseInt(ip+keep,10); const first=rest.charCodeAt(0)-48;
  if(first>5) n+=1;
  else if(first===5){ if(/[1-9]/.test(rest.slice(1))) n+=1; else if(n%2===1) n+=1; }
  const r=n/Math.pow(10,nd); return neg?-r:r;
}
const _r3=x=>_pyRound(x,3);
const _fx2=x=>_pyRound(x,2).toFixed(2);
function _dsRect(r){ const rc=r.rect; return (rc&&rc.length>=4)?rc.slice(0,4).map(Number):null; }
function _dsIsRect(r){ if(r.polygon||r.shape||r.vertices) return false; return _dsRect(r)!==null; }
function _dsCentroid(rc){ return [rc[0]+rc[2]/2.0, rc[1]+rc[3]/2.0]; }
function _dsRooms(building,bid){ bid=bid||'bld_0'; const idx={};
  Object.keys(building.floors||{}).forEach(tmpl=>{
    (((building.floors||{})[tmpl]||{}).rooms||[]).forEach((r,i)=>{
      const sid=r.space_id||(bid+'.'+tmpl+'.'+(r.id||('sp_'+i))); idx[sid]=r; }); });
  return idx; }
/* يصرّف الهندسة المعمارية إن أمكن. غيابها لا يمنع القياس ولا يغيّر نتيجة */
function architectureOf(building,bid){
  try{ return __ACS_LATE.compileArchitecture(building,bid||'bld_0'); }
  catch(e){   /* KI-26/F-46: كان يعيد null صامتاً */
    acsBuildDefect('specialization_failed','ARCH_QUERY_FAILED','ARCH');
    return null; } }
/* نقطة عبور الباب من هندسته الفعلية (الحافة + الإزاحة)، لا من مركز الغرفة.
   حين تتوفّر هندسة الفتحة المصرَّفة نقرأ المرساة منها: هي المصدر المفضّل لأنها
   نفس المصدر الذي يرسم الجدار. للمستطيلات المحاذية للمحاور القيمتان متطابقتان
   رياضياً — والاختبار يثبت التطابق على كل النماذج، ولا يُفترض. */
function doorAnchor(room,doorIndex,arch,spaceId,levelIndex){
  if(!room||typeof room!=='object') return null;
  const rc=_dsRect(room), doors=room.doors||[];
  if(rc===null||doorIndex===null||doorIndex===undefined||doorIndex<0||doorIndex>=doors.length) return null;
  const d=doors[doorIndex];
  // لا نختلق موضع باب: الحافة والإزاحة يجب أن تكونا مصرَّحتين في النموذج
  if(d.edge===null||d.edge===undefined||d.offset===null||d.offset===undefined) return null;
  if(arch&&spaceId!==null&&spaceId!==undefined){
    const pt=__ACS_LATE.archOpeningAnchor(arch,d.id||spaceId+'.door_'+doorIndex,levelIndex);
    if(pt!==null&&pt!==undefined) return [Number(pt[0]),Number(pt[1])]; }
  const x=rc[0], z=rc[1], w=rc[2], dep=rc[3];
  const off=Number(d.offset||0), e=String(d.edge||'N').toUpperCase().slice(0,1);
  if(e==='N') return [x+off,z];
  if(e==='S') return [x+off,z+dep];
  if(e==='W') return [x,z+off];
  return [x+w,z+off]; }
function _viaDoor(via,rooms){
  if(typeof via!=='string'||!via) return [null,null];
  if(rooms){
    const matches=[];
    Object.keys(rooms).forEach(sid=>(rooms[sid].doors||[]).forEach((door,i)=>{
      if(door.id===via) matches.push([sid,i]);
    }));
    if(matches.length===1) return matches[0];
    if(matches.length) return [null,null];
  }
  if(!via) return [null,null];
  const s=String(via), p=s.lastIndexOf('.door_');
  if(p<0) return [null,null];
  const tail=s.slice(p+6); if(!/^-?\d+$/.test(tail)) return [null,null];
  const sid=s.slice(0,p),idx=parseInt(tail,10);
  if(rooms){const doors=(rooms[sid]||{}).doors||[];
    if(idx<0||idx>=doors.length||Object.prototype.hasOwnProperty.call(doors[idx],'id')) return [null,null];}
  return [sid,idx]; }
function _dsDist(a,b){ const dx=a[0]-b[0], dz=a[1]-b[1]; return Math.sqrt(dx*dx+dz*dz); }
function _inSpaceLength(room,a,b){
  const rc=_dsRect(room); if(rc===null) return [null,'unmeasured'];
  const w=rc[2], d=rc[3];
  const longSide=(w>=d)?w:d, shortSide=(w>=d)?d:w;
  if(shortSide>0 && (longSide/shortSide)>=CORRIDOR_ASPECT){
    if(w>=d){ const mid=rc[1]+d/2.0;
      return [Math.abs(a[0]-b[0])+Math.abs(a[1]-mid)+Math.abs(b[1]-mid),'corridor_centerline']; }
    const mid=rc[0]+w/2.0;
    return [Math.abs(a[1]-b[1])+Math.abs(a[0]-mid)+Math.abs(b[0]-mid),'corridor_centerline']; }
  return [_dsDist(a,b),'straight_line_inside_rect']; }
/* طول سير الدرج من قيم موجودة فعلاً في النموذج فقط — لا اختراع هندسة درج */
function _stairGeometry(obj){
  if(!obj||typeof obj!=='object') return null;
  let run=(obj.run_m===undefined?null:obj.run_m), rise=(obj.rise_m===undefined?null:obj.rise_m);
  if(run===null && obj.risers && obj.tread_m){
    run=Number(obj.risers)*Number(obj.tread_m);
    if(obj.riser_m) rise=Number(obj.risers)*Number(obj.riser_m); }
  if(run===null) return null;
  run=Number(run); if(rise===null) return run;
  rise=Number(rise); return Math.sqrt(run*run+rise*rise); }
function _dsFindObject(room,kind){
  const objs=(room&&room.objects)||[];
  for(let i=0;i<objs.length;i++){ const k=String(objs[i].kind||objs[i].name||'').toLowerCase();
    if(kind==='stairs'&&(k.indexOf('stair')>=0||k.indexOf('درج')>=0||k.indexOf('سلم')>=0)) return objs[i];
    if(kind==='elevator'&&liftThing(k)) return objs[i]; }
  return null; }
/* موضع عنصر (درج/مصعد) بالإحداثيات العامة — فقط إن كان مصرَّحاً في النموذج.
   إحداثيات العناصر نسبية لركن الفراغ. الغياب لا يُعوَّض بمركز الفراغ. */
function _objPoint(room,obj){
  if(!room||typeof room!=='object'||!obj||typeof obj!=='object') return null;
  const rc=_dsRect(room);
  if(rc===null||obj.x===null||obj.x===undefined||obj.z===null||obj.z===undefined) return null;
  return [rc[0]+Number(obj.x), rc[1]+Number(obj.z)]; }
function _levelElevation(building,levelIndex){
  const lv=building.levels||[];
  for(let i=0;i<lv.length;i++){
    if(Number(lv[i].index===undefined?0:lv[i].index)===Number(levelIndex)){
      if(lv[i].elevation!==undefined&&lv[i].elevation!==null) return Number(lv[i].elevation); } }
  const fh=building.floor_height;
  return (fh!==undefined&&fh!==null)?Number(levelIndex)*Number(fh):null; }
/* يقيس هندسة مسار ناتج عن محرّك التنقّل. مشتقّ بالكامل — لا يُحفظ كبيانات مبنى */
function measurePath(building,pathResult,bid,originPoint,destinationPoint,arch){
  bid=bid||'bld_0';
  const out={status:null,segments:[],horizontal_m:0.0,stair_walking_m:0.0,
    walking_distance_m:null,walking_distance_exact_m:null,
    vertical_transport:[],vertical_elevation_change_m:null,
    distance_status:'NOT_MEASURED',measurement_basis:[],unmeasured_segments:[],
    origin_basis:null,units:'m',compliance:'NOT_EVALUATED'};
  if(!pathResult||pathResult.status!=='FOUND'){
    out.status='INVALID_PATH'; out.distance_status='INVALID_PATH';
    out.reason='distance is measured only for a FOUND topological path'; return out; }
  const roomsIdx=_dsRooms(building,bid);
  const RG=s=>Object.prototype.hasOwnProperty.call(roomsIdx,s)?roomsIdx[s]:null;
  const transitions=pathResult.transitions||[], nodes=pathResult.nodes||[];
  if(!nodes.length){ out.status='INVALID_PATH'; out.distance_status='INVALID_PATH'; return out; }
  const spaceOf=n=>String(n).split('@')[0];
  let unsupported=false, curSpace=spaceOf(nodes[0]);
  const room0=RG(curSpace);
  if(room0===null||!_dsIsRect(room0)) unsupported=unsupported||(room0!==null);
  let curPt;
  if(originPoint&&originPoint.length){ curPt=originPoint.slice(); out.origin_basis='explicit_origin_point'; }
  else if(room0!==null&&_dsRect(room0)){ curPt=_dsCentroid(_dsRect(room0)); out.origin_basis='space_centroid_fallback'; }
  else { curPt=null; out.origin_basis='unmeasured'; }
  let curPtReason=(curPt!==null)?null:'origin_anchor_unavailable';
  const wallT=Number(building.wall_t||0.0);
  transitions.forEach(t=>{
    if(t.type==='door'){
      const vd=_viaDoor(t.via,roomsIdx), sp=vd[0], di=vd[1];
      const room=(sp===null)?null:RG(sp);
      if(arch===undefined||arch===null) arch=architectureOf(building,bid);  /* مرّة واحدة لكل قياس */
      const anchor=(room!==null)?doorAnchor(room,di,arch,sp):null;
      const fromRoom=RG(curSpace);
      if(anchor===null||fromRoom===null||curPt===null){
        const r_=(anchor===null)?'door_anchor_not_derivable_from_model':
                 ((fromRoom===null)?'space_geometry_missing':(curPtReason||'origin_anchor_unavailable'));
        out.unmeasured_segments.push({type:'in_space',space:curSpace,reason:r_});
        out.segments.push({type:'in_space',space:curSpace,length_m:null,basis:'unmeasured'});
        curPt=null; curPtReason='previous_anchor_unavailable';
      } else if(!_dsIsRect(fromRoom)){
        unsupported=true;
        out.unmeasured_segments.push({type:'in_space',space:curSpace,reason:'non_rectangular_geometry_not_supported'});
        out.segments.push({type:'in_space',space:curSpace,length_m:null,basis:'unmeasured'});
        curPt=anchor; curPtReason=null;
      } else {
        const res=_inSpaceLength(fromRoom,curPt,anchor), ln=res[0], basis=res[1];
        if(ln===null){
          out.segments.push({type:'in_space',space:curSpace,length_m:null,basis:'unmeasured'});
          out.unmeasured_segments.push({type:'in_space',space:curSpace,reason:'geometry_missing'});
        } else {
          out.segments.push({type:'in_space',space:curSpace,from:curPt,to:anchor,
                             length_m:_r3(ln),basis:basis});
          out.horizontal_m+=ln; out.measurement_basis.push(basis); }
        curPt=anchor; curPtReason=null; }
      if(wallT>0){
        out.segments.push({type:'door_transition',via:t.via,length_m:_r3(wallT),basis:'door_geometry'});
        out.horizontal_m+=wallT; out.measurement_basis.push('door_geometry');
      } else {
        out.segments.push({type:'door_transition',via:t.via,length_m:null,basis:'unmeasured'});
        out.unmeasured_segments.push({type:'door_transition',via:t.via,reason:'wall_thickness_unknown'}); }
      curSpace=t.to||curSpace;
    } else {                                   // انتقال رأسي
      const kind=t.kind, room=RG(curSpace);
      const obj=(room!==null)?_dsFindObject(room,kind):null;
      const ap=_objPoint(room,obj);
      // المشي داخل الفراغ حتى العنصر الرأسي جزء حقيقي من المسار — لا يُسقَط بصمت
      if(room!==null&&!_dsIsRect(room)){
        unsupported=true;
        out.segments.push({type:'in_space',space:curSpace,length_m:null,basis:'unmeasured'});
        out.unmeasured_segments.push({type:'in_space',space:curSpace,reason:'non_rectangular_geometry_not_supported'});
      } else if(ap!==null&&curPt!==null&&room!==null){
        const rs=_inSpaceLength(room,curPt,ap), ln=rs[0], basis=rs[1];
        if(ln===null){
          out.segments.push({type:'in_space',space:curSpace,length_m:null,basis:'unmeasured'});
          out.unmeasured_segments.push({type:'in_space',space:curSpace,reason:'geometry_missing'});
        } else {
          out.segments.push({type:'in_space',space:curSpace,from:curPt,to:ap,
                             length_m:_r3(ln),basis:basis});
          out.horizontal_m+=ln; out.measurement_basis.push(basis); }
      } else {
        const r_=(ap===null)?'vertical_element_position_not_stated':
                 ((room===null)?'space_geometry_missing':(curPtReason||'origin_anchor_unavailable'));
        out.segments.push({type:'in_space',space:curSpace,length_m:null,basis:'unmeasured'});
        out.unmeasured_segments.push({type:'in_space',space:curSpace,reason:r_}); }
      let dz=null;
      const ea=_levelElevation(building,t.from_level), eb=_levelElevation(building,t.to_level);
      if(ea!==null&&eb!==null) dz=Math.abs(eb-ea);
      if(kind==='stairs'){
        const sl=_stairGeometry(obj);
        if(sl===null){
          out.segments.push({type:'stair',via:t.via,length_m:null,basis:'unmeasured'});
          out.unmeasured_segments.push({type:'stair',via:t.via,
            reason:'stair_geometry_absent (no risers/tread/run in model)'});
        } else {
          out.segments.push({type:'stair',via:t.via,length_m:_r3(sl),basis:'stair_geometry'});
          out.stair_walking_m+=sl; out.measurement_basis.push('stair_geometry'); }
      } else {                                 // مصعد: نقل رأسي، ليس مشياً
        out.segments.push({type:'vertical_transport',via:t.via,kind:kind,length_m:null,
                           basis:'not_walking_distance'});
        out.vertical_transport.push({kind:kind,via:t.via,from_level:t.from_level,
          to_level:t.to_level,elevation_change_m:dz}); }
      if(dz!==null) out.vertical_elevation_change_m=(out.vertical_elevation_change_m||0.0)+dz;
      curSpace=t.to||curSpace;
      const r2=RG(curSpace);
      // نقطة الوصول هي موضع العنصر الرأسي في الفراغ الجديد — لا مركز الفراغ
      const p2=_objPoint(r2,(r2!==null)?_dsFindObject(r2,kind):null);
      if(p2!==null){ curPt=p2; curPtReason=null; }
      else { curPt=null; curPtReason='vertical_element_arrival_position_not_stated'; } }
  });
  const lastRoom=RG(curSpace);
  let destPt;
  if(destinationPoint&&destinationPoint.length) destPt=destinationPoint.slice();
  else if(lastRoom!==null&&_dsRect(lastRoom)) destPt=_dsCentroid(_dsRect(lastRoom));
  else destPt=null;
  if(curPt!==null&&destPt!==null&&lastRoom!==null){
    if(!_dsIsRect(lastRoom)){
      unsupported=true;
      out.segments.push({type:'in_space',space:curSpace,length_m:null,basis:'unmeasured'});
      out.unmeasured_segments.push({type:'in_space',space:curSpace,reason:'non_rectangular_geometry_not_supported'});
    } else {
      const res=_inSpaceLength(lastRoom,curPt,destPt), ln=res[0], basis=res[1];
      out.segments.push({type:'in_space',space:curSpace,from:curPt,to:destPt,
                         length_m:_r3(ln),basis:basis});
      out.horizontal_m+=ln; out.measurement_basis.push(basis); }
  } else if(curPt===null||destPt===null){
    const r_=(curPt===null)?(curPtReason||'origin_anchor_unavailable'):'destination_anchor_unavailable';
    out.segments.push({type:'in_space',space:curSpace,length_m:null,basis:'unmeasured'});
    out.unmeasured_segments.push({type:'in_space',space:curSpace,reason:r_}); }
  // قيم التقييم بدقّة كاملة تُحفظ منفصلة عن قيم العرض المقرَّبة (§دقّة)
  out.horizontal_exact_m=out.horizontal_m;
  out.stair_walking_exact_m=out.stair_walking_m;
  out.horizontal_m=_r3(out.horizontal_m);
  out.stair_walking_m=_r3(out.stair_walking_m);
  out.measurement_basis=Array.from(new Set(out.measurement_basis)).sort();
  if(unsupported){
    out.status='GEOMETRY_NOT_SUPPORTED'; out.distance_status='GEOMETRY_NOT_SUPPORTED';
    out.measured_horizontal_m=out.horizontal_m;
  } else if(out.unmeasured_segments.length){
    out.status='PARTIAL'; out.distance_status='PARTIAL';
    out.measured_horizontal_m=out.horizontal_m;
  } else if(!out.segments.length){
    out.status='NOT_MEASURED'; out.distance_status='NOT_MEASURED';
  } else {
    out.status='MEASURED'; out.distance_status='COMPLETE';
    // walking_distance_m = مقاطع المشي الأفقية + سير الدرج المقيس فقط،
    // واستبعاد رحلة المصعد والقيم التشخيصية والمقاطع غير المقيسة.
    out.walking_distance_m=_r3(out.horizontal_m+out.stair_walking_m);
    out.walking_distance_exact_m=out.horizontal_exact_m+out.stair_walking_exact_m; }
  if(out.origin_basis==='space_centroid_fallback'&&out.distance_status==='COMPLETE')
    out.note='نقطة البداية/النهاية افتراضها مركز الفراغ — المسافة مقاسة من هندسة النموذج بهذا الافتراض المعلَن.';
  return out; }
function validateMeasurement(m){
  const issues=[]; if(!m||!Object.keys(m).length) return ['empty measurement'];
  if(m.units!=='m') issues.push('units must be metres');
  let total=0.0;
  (m.segments||[]).forEach(s=>{
    const ln=s.length_m; if(ln===null||ln===undefined) return;
    if(typeof ln!=='number'||ln!==ln){ issues.push('NaN length in segment '+s.type); return; }
    if(ln<0) issues.push('negative length in segment '+s.type);
    if(DIST_BASES.indexOf(s.basis)<0&&s.basis!=='not_walking_distance')
      issues.push('unknown measurement basis: '+s.basis);
    if(s.type==='in_space'||s.type==='door_transition') total+=ln; });
  if(Math.abs(total-Number(m.horizontal_m||0.0))>0.01)
    issues.push('segment sum '+total.toFixed(3)+' != horizontal_m '+Number(m.horizontal_m||0).toFixed(3));
  if(m.distance_status==='COMPLETE'&&(m.unmeasured_segments||[]).length)
    issues.push('COMPLETE with unmeasured segments');
  if(m.distance_status!=='COMPLETE'&&m.walking_distance_m!==null&&m.walking_distance_m!==undefined)
    issues.push('walking_distance_m must be null unless COMPLETE');
  (m.vertical_transport||[]).forEach(v=>{
    if(v.kind==='elevator'&&v.length_m) issues.push('elevator travel must not carry walking length'); });
  return issues; }
function distanceSummary(m){
  if(m.distance_status==='COMPLETE')
    return 'المسافة الهندسية المقاسة للمسار الحالي: '+_fx2(m.walking_distance_m)+' م (من هندسة النموذج).';
  if(m.distance_status==='PARTIAL')
    return 'تم قياس '+_fx2(m.measured_horizontal_m||0.0)+' م أفقياً من هندسة النموذج؛ بعض مقاطع المسار غير قابلة للقياس حالياً ('+
           arN((m.unmeasured_segments||[]).length,'مقطع واحد','مقطعان','مقاطع','مقطعًا')+').';
  if(m.distance_status==='GEOMETRY_NOT_SUPPORTED')
    return 'هندسة أحد الفراغات غير مستطيلة — لا يُقاس المسار عبرها بخط مستقيم.';
  return 'لم تُقَس مسافة المسار.'; }
/* ==================================================================
   المرحلة 2 — أساس محرّك قواعد الكود (بنية فقط، بلا أي محتوى تنظيمي).
   نسخة مطابقة لـ acs_rules.py، والسجلّ منسوخ حرفياً من acs_rules.json
   (يفرض التطابقَ اختبارُ الانحراف، فالمصدر يبقى واحداً).
   القواعد بيانات لا شيفرة: لا eval ولا تنفيذ تعابير ديناميكية إطلاقاً.
   لا قاعدة تنظيمية بلا دليل كامل. نقص البيانات لا يصير PASS ولا FAIL.
   المحرّك للقراءة فقط: لا يعدّل النموذج ولا يصلح شيئاً.
   ================================================================== */


export { acsRenderLevel, ACS_PROJECT_CODE_CONTEXT, ACS_PROJECT_SCHEMA, ADMIN_ROLES, SCENE_LIMITS, DEGRADING_KINDS, acsCount, acsFit, acsCapList, acsSpan, acsCompileSummary, acsFloorIndex, acsFloorName, acsFloorOrder, ARButton, AR_NUM, CLAIM_RE, CLAUSE_SEP, CONNECT_RE, CORRIDOR_ASPECT, DIST_BASES, DIST_STATUSES, DQ, EG_DESTINATIONS, EG_MARGIN, EG_PEOPLE, EG_PROBE, EG_SOURCES, EG_STATUSES, EG_USABLE, FLOOR_NAMES, FLS_LAYER_COLOR, GLTFExporter, LANE_MAT, LAYER_NAMES, LAYER_ORDER, MAT, MEP_DISC_COLOR, NAV_TRAVERSABLE, NEG_RE, OBJ_KIND_AR, OBJ_PARENT, OBJ_SYN_EXTRA, OBJ_UNKNOWN, OrbitControls, POINT_KINDS, PROV, RACK_DEF, REL_ADJ_TOL, REL_CORE_TOL, REL_DOOR_PROBE, REL_SOURCES, REL_STATUSES, REL_TOUCH_EPS, REL_TYPES, ROLE_COLOR, ROOM_KW, RoomEnvironment, STA_DEF, STRUCT_KIND_COLOR, Sky, TEXMAP, TEX_GEN, THREE, VRButton, ZONE_LIB, _OBJ_ALL_KEYS, _dsCentroid, _dsDist, _dsFindObject, _dsIsRect, _dsRect, _dsRooms, _dualCount, _egChars, _egFootprint, _egPeople, _egProbe, _egRect, _egSid, _fx2, _inSpaceLength, _levelElevation, _navCentroids, _navLevelsForTemplate, _navResolve, _objPoint, _pyRound, _r3, _relContains, _relGapOverlap, _relKind, _relLevelId, _relLevelsFor, _relRect, _relSpaceId, _stairGeometry, _viaDoor, activeBuilding, addBox, architectureOf, attachObjects, auditEgress, buildConveyor, buildDocks, buildLanes, buildNavGraph, buildObject, buildObjects, buildProjectRelationships, buildRacks, buildRelationships, buildRoom, buildStations, classifyReport, clauseMap, cleanName, compile, countNear, detectMeta, distanceSummary, dockOpenings, doorAnchor, edgeGeom, egressSummary, ensureElementIds, extractExits, findEgress, findPath, getMat, getTex, grain, hasRoomKW, hasRuleEvidence, isBuildingModel, isProjectModel, knownSpaces, acsBuildDefect, acsBuildDefects, acsBuildDefectsReset, acsList, acsRoomRect, matCache, measurePath, navIssues, navNodeId, negatedAt, noiseCanvas, normDigits, normEdge, normHex, numNear, objCoverage, objectsFromText, openU, parseDescription, pathSummary, projectEnvelope, relationshipSummary, requestedFloorsFromText, rnd, scaleBoxUV, slabStrips, stampMeta, statedNumbers, stripBidi, texCache, toProject, truthify, usableExits, validateExits, validateMeasurement, validatePath, validateRelationships, wallOpenings, warehouseClearHeight, warehouseFromText, warehouseModel, warehouseSample, warehouseBriefFacts, whHandlingRoute };
