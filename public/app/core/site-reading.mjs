// What a design writes on its land, read once for every drawing of the page: the member's plan
// (ui/connected-workspace.mjs), the visitor's plan and the 3D (core/site-plan.mjs). The twin of
// acs_site_features, rule for rule, so the page draws what the approved files draw:
// tests/remediation/test_site_features_3d.py runs both on the same sites. Until 25 Dec 2026 the 3D
// had a table of its own: an electrical room was a lawn on the plan and missing from the 3D.

const text=v=>typeof v==='string'?v.slice(0,60):'';
export const rectOf=r=>Array.isArray(r)&&r.length===4&&r.every(Number.isFinite)&&r[2]>0&&r[3]>0?r:null;
const num=v=>typeof v==='number'&&Number.isFinite(v);

// The words of a car park, and those of a parking place that is not a car's.
const PARKING_WORDS=/park|carport|garage|stall|موقف|مواقف|كراج|جراج/,NOT_CAR_WORDS=/شاحن|truck|lorry|رافع|forklift|charg|شحن|انتظار|aisle|drive|lane/;
const GATE=/gate|بوابة/,RAMP=/ramp|منحدر/,STEPS=/step|stair|درج/,POOL=/pool|مسبح|سباح/;
const DECK=/deck|terrace|patio|(?:^|[^م])سطح|تراس/;
const PORCH=/porch|platform|landing|بسطة|مصطبة/;
const PAVING=new RegExp('apron|path|paving|walk|ممر|ممشى|رص[يو]?ف|بلا?ط|(?:^|[^a-z])courts?(?![a-z])|drop[ _-]?off|playground|driveway|'+PORCH.source+'|'+PARKING_WORDS.source);
// «مدخل السيارات» is the paved way in, or the gate itself when it has an edge and no rectangle.
const WAY_IN=/مدخل\s+(?:ال)?سيار/;
const PAVED_ACCESS=/^(?:(?:truck|vehicle|traffic|drive|car|service|fire|loading)[ _-]?lanes?|(?:loading[ _-]?)?docks?|رصيف (?:ال)?تحميل)$/;
const PLANTER=/planter|(?:^|[^s])tree|حوض(?!\s*سباح)|تشجير/;
// acs_site_features.GARDEN_WORDS and the words only a site's own list may use; the test holds the two equal.
export const GARDEN=new RegExp('(?:^|[^r])garden(?!er)|lawn|grass|planting|landscap|softscape|shrub|hedge|greenery|green[ _-]*(?:area|space|zone|belt|strip)|'+
  '(?:^|[^a-z])(?:bush(?:es)?|palms?|trees?)(?![a-z])|(?:^|[^a-z])plants?(?![a-z]|[ _-]*room)|'+
  'حديق|حدائق|عشب|نجيل|زرع|زراع|نبات|شجر|[أا]شجار|شجير|نخي?ل|(?:مسطح|مساح|منا?طق|[أا]رض)\\S*\\s+(?:ال)?[أا]?خضر|green(?!house)|'+PLANTER.source);
const YARD=/yard|ساحة|فناء|حوش/;
// Structures and furniture do not say what lies under them, and a fountain or a tank is not drawn yet.
const STRUCTURE=/canopy|pergola|awning|screen|barrier|seating|مظلة|حاجز|حاجب|جلسة/;
const UNDRAWN=/fountain|tank|cistern|نافور|نوافير|خزان/;
// Only a declared object, never a match against an id or a caption. Preserve
// its footprint in site.features without inventing the surface it stands on.
// "pool door" is a door, whereas "door landing" is still a landing.
const OBJECT=/(?:^|[ _-])(?:door|wall|fence|chair|armchair|sofa|bench(?:es)?|table|counter|sink|shower|grill|lamp|light|light[ _-]?pole|goal|line|slide|swing|fire[ _-]?pit|lounger|umbrella)s?$|^dining$|^(?:ال)?(?:باب|جدار|سور|سياج|كرسي|مقعد|أريكة|كنبة|طاولة|منضدة|مغسلة|دش|شواية|مصباح|إنارة|عمود إنارة|مرمى|زحليقة|أرجوحة)(?:$|[ _-]+(?:ال)?(?:مسبح|حديقة|تراس|مواقف|مدخل)(?:$|[ _-]))/;
// A sign is named after what it stands beside («لوحة رصيف 1»): it is a sign, not a dock.
const SIGN=/(?:^|[^a-z])sign(?:s|age|boards?|posts?)?(?![a-z])|لافت|(?:^|\s)(?:ال)?لوح(?:ة|ات)(?!\s+(?:ال)?(?:كهرب|توزيع|تحكم))/;
// What a design names a place on its land by when no word above names it: acs_site_features._PITCH,
// _HARD_COURT and _PAVED_PLACE, letter for letter.
export const PITCH=/(?:ال)?ملعب|(?:ال)?ملاعب|(?:^|[^a-z])pitch(?:es)?(?![a-z])|football|soccer|sports?[ _-]*(?:field|ground)/;
export const HARD_COURT=/سلة|سله|تنس|طائرة|طائره|بادل|[اأإ]سكواش|[أا]طفال|basket|tennis|volley|padel|squash/;
export const PAVED_PLACE=new RegExp('مدخل|مداخل|entrances?|entry|[أإا]?سفلت|خرسان|[أإا]?نترلوك|(?:^|\\s)(?:ال)?(?:طريق|طرق|شارع)(?!\\S)|[أا]لعاب|تحميل|تنزيل|'+
  'asphalt|concrete|interlock|pav(?:er|ement)|(?:^|[^a-z])(?:roads?|roadway|street)(?![a-z])|(?:^|[^a-z])play(?![a-z])|loading|unloading|forecourt');
const KNOWN_BY_NAME=new RegExp(PITCH.source+'|[أا]لعاب|playground|play[ _-]*area');   // paved by a word above, named all the same
// «منحدر الرصيف» and «درج الممر» are a ramp and steps, whatever they lead to.
const LEAD=/^\s*(?:ال)?(منحدر|درج)/;
const ownWords=f=>[f?.kind,f?.role,f?.type,f?.use].filter(v=>typeof v==='string').map(v=>v.toLowerCase());
// The stalls a parking surface lists (`stalls`, or `stall_rects` beside their number), or their number.
export const stallList=f=>[f.stalls,f.stall_rects].find(v=>Array.isArray(v)&&v.length)||[];
const statesStalls=f=>stallList(f).length>0||[f.bays,f.stalls,f.spaces,f.count].some(n=>num(n)&&n>0);
const tagWords=f=>[f?.id,f?.name].filter(v=>typeof v==='string').join(' ').toLowerCase();

const siteForms=new Map([
  ['canopy','مظلة'].map(k=>[k,'canopy']),
  ['screen','privacy_screen','ساتر','ساتر الخصوصية'].map(k=>[k,'screen']),
  ['fence','pool_fence','playground_fence','play_area_fence','سياج','سياج المسبح','حاجز المسبح'].map(k=>[k,'fence']),
  ['pool_door','playground_door','play_area_door','باب المسبح'].map(k=>[k,'leaf']),
].flat());
// As in acs_site_features, never infer a glass material from the caption.
const CLEAR_GLASS=/^(?:(?:clear|transparent) (?:(?:tempered|toughened|laminated) )?(?:safety )?glass|زجاج (?:(?:[اأ]مان|آمن|مقسى|مصفح) )?شفاف)$/;
function clearGlass(f){
  if(!Object.hasOwn(f,'material')||['opaque','tinted','frosted'].some(k=>Object.hasOwn(f,k)&&f[k]!==false)||
     ['transparent','clear_glass'].some(k=>Object.hasOwn(f,k)&&f[k]!==true)||
     ['opacity','tint','polygon','points'].some(k=>Object.hasOwn(f,k)))return false;
  return ['material','mat'].every(k=>!Object.hasOwn(f,k)||
    (typeof f[k]==='string'&&CLEAR_GLASS.test(f[k].trim().toLowerCase().replace(/\s+/g,' '))));
}
export function measuredSiteForm(f){
  const word=ownWords(f).find(v=>v.trim())?.trim(),site_form=siteForms.get(word);
  if(!site_form||!rectOf(f.rect)||!(f.shape==null||['rect','rectangle'].includes(f.shape)))return null;
  const heights=['h','height','height_m'].filter(k=>Object.hasOwn(f,k)).map(k=>f[k]);
  if(!heights.length||!heights.every(h=>num(h)&&h>0&&h<=6&&h===heights[0]))return null;
  const form={site_form,height_m:heights[0]};
  if((site_form==='fence'||word==='pool_door'||word==='باب المسبح')&&clearGlass(f))form.clear_glass=true;
  return form;
}
/** What an item of the site is: pool, green, deck, paving, ramp, steps, gate or undrawn, or '' when
 *  it has no word we know. A caption can name a destination («ممشى المسبح») without changing the
 *  surface, so what the item says it is (kind, role, type, use) comes before its id and name. */
export function siteItemKind(f,industrial=false,feature=false){
  if(feature&&measuredSiteForm(f))return 'area';
  const own=ownWords(f),wayIn=f.edge&&!f.rect?'':'paving';
  for(const word of own){
    if(OBJECT.test(word.trim()))return feature?'area':'undrawn';
    if(GATE.test(word)&&(f.edge||rectOf(f.rect)))return 'gate';
    if(RAMP.test(word))return 'ramp';
    if(STEPS.test(word))return 'steps';
    if(UNDRAWN.test(word)||SIGN.test(word)||STRUCTURE.test(word)&&!statesStalls(f))return 'undrawn';
    if(DECK.test(word))return 'deck';
    if(PAVING.test(word)||PAVED_ACCESS.test(word.trim()))return 'paving';
    if(WAY_IN.test(word))return wayIn;
    if(GARDEN.test(word))return 'green';
    if(industrial&&YARD.test(word))return 'paving';
    if(POOL.test(word))return 'pool';
  }
  const tag=tagWords(f);
  if(GATE.test(tag)&&f.edge)return 'gate';
  if(DECK.test(tag))return 'deck';
  if(SIGN.test(tag)||STRUCTURE.test(tag)&&!statesStalls(f))return 'undrawn';
  const lead=LEAD.exec(typeof f.name==='string'?f.name:'');
  if(lead)return lead[1]==='منحدر'?'ramp':'steps';
  if(PAVING.test(tag))return 'paving';
  if(WAY_IN.test(tag))return wayIn;
  if(POOL.test(tag))return 'pool';
  if(RAMP.test(tag))return 'ramp';
  if(STEPS.test(tag))return 'steps';
  if(UNDRAWN.test(tag))return 'undrawn';
  if(GARDEN.test(tag))return 'green';
  if(YARD.test(tag))return industrial?'paving':'green';
  return own.some(word=>YARD.test(word))?'green':'';
}
/** A signboard of the site, by any of its words. */
export const isSign=f=>[...ownWords(f),f?.id,f?.name].some(v=>typeof v==='string'&&SIGN.test(v.toLowerCase()));
const ARABIC=/[\u0600-\u06ff]/;
/** What an item is when none of the words of siteItemKind names it: the twin of acs_site_features._place.
 *  A pitch is grass, a court, an entrance, a road or a play area is paved; anything else that says what
 *  it is is an `area`, drawn as its outline and its own name and told in the review, never a lawn and
 *  never left out; one with no word at all is the ground beside the building. */
function place(f){
  const said=[f?.kind,f?.role,f?.type,f?.use,f?.name,f?.id].filter(v=>typeof v==='string'&&v.trim()).map(v=>v.toLowerCase());
  for(const all of said){
    const words=all.split(/[ _-](?:of|to|for|near|beside|at)[ _-]/)[0];   // «entrance of the pitch» is the entrance
    const found=[['green',PITCH],['paving',PAVED_PLACE]].flatMap(([kind,re])=>[...words.matchAll(new RegExp(re.source,'g'))].map(m=>[m.index,kind]));
    if(found.length){
      const [,kind]=found.reduce((a,b)=>(ARABIC.test(words)?b[0]<a[0]||b[0]===a[0]&&b[1]<a[1]:b[0]>a[0]||b[0]===a[0]&&b[1]>a[1])?b:a);
      return said.some(other=>HARD_COURT.test(other))?'paving':kind;
    }
  }
  return [f?.kind,f?.role,f?.type,f?.use,f?.name].some(v=>typeof v==='string'&&v.trim())?'area':'green';
}
/** What the design calls a site item: its name, else its own kind when that is an Arabic word, else ''. */
export const saidName=f=>text(f?.name).trim()||[f?.kind,f?.role,f?.type,f?.use].filter(v=>typeof v==='string'&&ARABIC.test(v)).map(v=>text(v).trim())[0]||'';
/** The same for an item of site.features, all of them read: an edge with no rectangle marks a gate. */
export function siteFeatureKind(f,industrial=false){
  return siteItemKind(f,industrial,true)||(!f?.rect&&f?.edge?'gate':place(f));
}
/** True for a surface known by its name, an entrance, a court or an outline, whose name is written on it. */
export const namedPlace=(f,industrial=false)=>{
  const kind=siteItemKind(f,industrial,true);
  return kind?kind==='area'||kind==='paving'&&KNOWN_BY_NAME.test(text(f?.name).toLowerCase()):['paving','area'].includes(place(f));
};

/** The finer kind the 3D and the visitor's plan draw a surface as: its parking, porch, planter or yard. */
export function siteSurface(f,kind,key=''){
  const fine={paving:[['porch',PORCH],['paving',PAVING]],green:[['planter',PLANTER],['garden',GARDEN],['yard',YARD],['pitch',PITCH]]}[kind];
  if(!fine)return kind;
  if(kind==='green'&&f?.kind==='shrub')return 'planter';
  if(kind==='paving'&&carSurface(f,key))return 'parking';
  for(const word of [...ownWords(f),tagWords(f)])for(const [name,re] of fine)if(re.test(word))return name;
  return kind==='paving'?'paving':'garden';
}

/** Where a gate opens the plot's edge: {rect, side, axis, fixed, a, b}, or null when its measurements
 *  contradict each other or leave the plot. The twin of acs_site_features._gate_measure. `measured`
 *  false: an older drawing, whose gate may stand off the edge ({rect} alone) or touch a corner. */
export function gateCut(f,[w,d],measured=true){
  let side=String(f.edge||'').toUpperCase();
  side=({NORTH:'N',SOUTH:'S',EAST:'E',WEST:'W'})[side]||side;
  const r=rectOf(f.rect);
  if(r){
    const [x,z,u,v]=r;
    const touch=[['N',z],['S',z+v-d],['W',x],['E',x+u-w]].filter(([,gap])=>Math.abs(gap)<=.35).map(([s])=>s);
    if(!side&&(touch.length===1||!measured))side=touch[0];
    if(!measured&&!side)return {rect:r};
    if(!touch.includes(side))return null;
  }
  if(!/^[NSEW]$/.test(side))return null;
  const horizontal=side==='N'||side==='S',limit=horizontal?w:d;
  const centers=[f.x,f.z,f.offset,f.center,f.centre].filter(num),center=centers[0],width=f.width??f.width_m;
  if(Math.max(...centers)-Math.min(...centers)>.001||width!=null&&(!num(width)||width<=0)||
      num(f.width_m)&&Math.abs(width-f.width_m)>.001)return null;
  const span=r&&(horizontal?[r[0],r[0]+r[2]]:[r[1],r[1]+r[3]]);
  let a,b;
  if(f.span!=null){
    if(!Array.isArray(f.span)||f.span.length!==2||!f.span.every(num))return null;
    a=Math.min(...f.span);b=Math.max(...f.span);
  }else if(span)[a,b]=span;
  else if(num(center)&&num(width)){a=center-width/2;b=center+width/2;}
  else return null;
  if(span&&Math.max(Math.abs(a-span[0]),Math.abs(b-span[1]))>.001||
      num(width)&&Math.abs(b-a-width)>.001||num(center)&&Math.abs((a+b)/2-center)>.001||
      a<-.000001||b>limit+.000001||b-a<.001)return null;
  const fixed=side==='S'?d:side==='E'?w:0;
  const rect=horizontal?[a,side==='N'?0:d-.2,b-a,.2]:[side==='W'?0:w-.2,a,.2,b-a];
  return {rect,side,axis:horizontal?'x':'z',fixed,a,b};
}
const micro=v=>Math.round(v*1e6)/1e6;
// A gate as the plan draws it: its side, the centre along it and its width, stated or read from its
// rectangle or span.
function gateRecord(g,site){
  const out={kind:'gate',name:text(g.name),edge:g.edge,x:g.x,width:g.width};
  const plot=[Number(site.w),Number(site.d)],cut=!num(g.x)&&plot.every(v=>v>0)?gateCut(g,plot):null;
  return cut?{...out,edge:cut.side,x:micro((cut.a+cut.b)/2),width:micro(cut.b-cut.a)}:out;
}

/** The site's items in drawing order: {kind, name, rect} or a gate {kind, name, edge, x, width}. The
 *  twin of acs_site_features.site_features. */
export function siteFeatures(site,industrial){
  const out=[],list=key=>(Array.isArray(site?.[key])?site[key]:[]).filter(f=>f&&typeof f==='object');
  const surface=(f,kind)=>{if(rectOf(f.rect)&&kind!=='undrawn')out.push({kind,name:text(f.name),rect:f.rect});};
  for(const f of list('garden'))surface(f,siteItemKind(f,industrial)||'green');
  for(const f of list('paths'))surface({rect:f.rect},'paving');
  for(const f of list('features')){
    const kind=siteFeatureKind(f,industrial);
    if(kind==='gate')out.push(gateRecord(f,site));
    else if(rectOf(f.rect)&&namedPlace(f,industrial))out.push({kind,name:saidName(f),rect:f.rect,named:true,...measuredSiteForm(f)});
    else surface(f,kind);
  }
  for(const g of list('gates'))out.push(gateRecord(g,site));
  return out;
}

/** The car parking an item is ({name, rect, stalls, bays}), or null: its words, or its list's name, say
 *  car parking, not trucks, a driveway, a canopy over the cars or the walk to them. The twin of
 *  acs_site_features.parking (launch QA 2026-12-02, V-1). */
export function carSurface(f,key=''){
  const tag=[f.kind,f.type,f.role,f.use,f.name,f.id,key].filter(v=>typeof v==='string').join(' ').toLowerCase().replace(/[أإآٱ]/g,'ا').replace(/ـ/g,'');
  if(!PARKING_WORDS.test(tag)||NOT_CAR_WORDS.test(tag))return null;
  if(key.toLowerCase()==='gates'||['area','gate'].includes(siteItemKind(f,false,true)))return null;  // a gate or parking light is not a bay
  const kind=(ownWords(f).find(v=>v.trim())||'').trim();
  if(PAVED_ACCESS.test(kind))return null;
  const declared=statesStalls(f)||ownWords(f).some(w=>PARKING_WORDS.test(w));
  // A planted parking screen is not an extra bay. Preserve mixed uses.
  if(!declared&&GARDEN.test(kind)&&typeof f.name==='string'&&
     /^(?:(?:ال)?(?:حاجز|ساتر|سياج|سور|جدار)(?: (?:ال)?(?:نباتي|بصري))?\s+(?:ال|لل)?(?:موقف(?:ين)?|مواقف|كراج|جراج)|parking(?: lot)? (?:privacy )?(?:barrier|screen|fence|hedge|wall))$/.test(f.name.trim().toLowerCase()))return null;
  // A paved pedestrian connection can refer to parking. Do not divide it
  // into bays. Keep explicit lots, combined uses and measured stalls.
  if(kind==='paving'&&!declared){
    // A road to parking and a parking walkway are routes, not stalls.
    const route=((typeof f.name==='string'&&f.name.trim())||text(f.id)).toLowerCase().replace(/[أإآٱ]/g,'ا').replace(/ـ/g,'');
    if(/^(?:(?:ال)?(?:طريق|مسار|وصلة|رابط|ربط)|(?:ال)?ساحة (?:ال)?مناورة)(?:\s|$)|^(?:(?:parking|garage)(?:[ _-]+lot)?[ _-]+)?(?:(?:access|pedestrian)[ _-]+)?(?:roads?|routes?|paths?|footpaths?|walk(?:way)?s?|links?|connectors?|access|approach)(?:[ _-]|$)/.test(route)){
      // "Between the entrance and parking" names endpoints, unlike "access and parking".
      if(!/و(?:ال)?(?:موقف|مواقف|كراج|جراج)|and\s+(?:parking|garage)/.test(route)||
         /(?:^|\s)بين\s+[^،,؛.]{1,48}\s+وال(?:موقف(?:ين)?|مواقف|كراج|جراج)$|\bbetween\s+[^,;.]{1,48}\s+and\s+(?:parking|garage)$/.test(route))return null;
    }
    if(/مشا[ةه]|(?:^|[^a-z])(?:footpaths?|walkways?|pedestrians?|paths?)(?![a-z])/.test(tagWords(f))&&
      !/^\s*(?:(?:ال)?(?:موقف|مواقف|جراج|كراج)|parking|carport|garage|stall)|و(?:ال)?(?:موقف|مواقف)|and\s+parking/i.test(f.name))return null;
  }
  if(!statesStalls(f)&&(STRUCTURE.test(kind)||/path|walk|pedestrian|ممر|ممشى/.test(kind)||/^\s*(?:ال)?(?:ممر|ممشى|مدخل)(?!.*و(?:موقف|مواقف))/.test(f.name)))return null;
  const own=rectOf(f.rect),stalls=stallList(f).map(s=>rectOf(s&&typeof s==='object'&&!Array.isArray(s)?s.rect:s)).filter(Boolean).map(r=>[...r]);
  if(!own&&!stalls.length)return null;
  return {name:text(f.name),rect:own?[...own]:null,stalls,bays:statedBays(f)};
}
/** The number of stalls an item states, or null. */
export const statedBays=f=>[f.bays,f.stalls,f.spaces,f.count].find(v=>Number.isInteger(v)&&v>0)??null;
/** Every car parking surface of the site, in any of its lists. */
export function siteParking(site){
  if(!site||typeof site!=='object'||Array.isArray(site))return [];
  return Object.entries(site).flatMap(([key,list])=>Array.isArray(list)
    ?list.filter(f=>f&&typeof f==='object'&&!Array.isArray(f)).map(f=>carSurface(f,key)).filter(Boolean):[]);
}
