/* What the one text box holds: a change to the building on screen, a building to draw, or neither.
   The one reader of a written change on this device; local-apartment.mjs applies what it reads.
   Every part of the text gets a part to play, and only a request the change cannot meet stops it:
     read      the entrance or the courtyard, and what is said of them
     ask       something else asked for («وكبّر المجلس», «والارتفاع 4 متر»): named, and nothing is changed
     keep      what is to stay («والباقي كما هو», «والدرج يبقى مكانه»)
     manner    a reason, a purpose, a greeting, or what every such plan has («وكل شقة لها بابها»)
     unknown   words not understood: the change is made, and they are named beside it.
   Until 26 December anything not on a list was «ما لا يشمله», and a greeting or «والباقي كما هو» refused the change. */
import { closedHits, namedType, readBuildingType } from './building-type.mjs';
import { NEGATION } from './brief-program.mjs';

const MARKS=/[\u064b-\u065f\u0670\u0640\u200b-\u200f\u061c\u2066-\u2069\ufeff]/g;
export function normalize(text) {
  // «واجهتها/واجهته» keep the suffixed ت of واجهة; read them as واجهه + pronoun.
  return String(text||'').toLowerCase().replace(/[٠-٩۰-۹]/g,c=>String(c.charCodeAt(0)%16))
    .replace(MARKS,'').replace(/[أإآ]/g,'ا').replace(/ة/g,'ه').replace(/٫/g,'.')
    .replace(/واجهت(?=ها|ه(?![ء-ي]))/g,'واجهه');
}
const word=source=>'(?<![ء-ي])(?:'+source+')(?![ء-ي])';

// ── Greetings and thanks: said to a person, and nothing of the building ──────────────────────
const COURTESY=new RegExp(word('(?:و|ف)?(?:'+[
  '(?:و?عليكم\\s+)?السلام(?:\\s+عليكم)?(?:\\s+و?رحمه\\s+الله)?(?:\\s+و?بركاته)?','سلام(?:\\s+عليكم)?(?:\\s+و?رحمه\\s+الله)?(?:\\s+و?بركاته)?',
  'مرحبا|مرحبتين|اهلا(?:\\s+و?سهلا)?|هلا(?:\\s+(?:والله|وغلا))?|هاي|حياك(?:م)?(?:\\s+الله)?','(?:صباح|مساء)\\s+(?:ال)?(?:خير|نور|ورد)','كيف\\s+(?:حالك(?:م)?|الحال)',
  '(?:و?الله\\s+)?(?:يعطيك(?:م)?|يعافيك(?:م)?|يسعدك(?:م)?|يخليك(?:م)?|يحفظك(?:م)?|يوفقك(?:م)?|يسلمك(?:م)?)(?:\\s+(?:ال)?عافيه)?','(?:جزاك(?:م)?\\s+الله|الله\\s+يجزاك(?:م)?)\\s+(?:كل\\s+)?خير(?:ا)?','بارك\\s+الله\\s+فيك(?:م)?',
  '(?:لو|اذا)\\s+(?:سمحت(?:ي|م|وا)?|تكرمت(?:ي|م)?|ممكن|ما\\s+عليك\\s+امر)|ان\\s+امكن|من\\s+فضلك(?:م)?|بعد\\s+اذنك(?:م)?|فضلا|رجاء|ارجو(?:ك|كم)?|تكف(?:ي|ى|ون)|عفوا|بليز',
  '(?:الف\\s+)?(?:ال)?(?:شكرا?|مشكور(?:ين)?|تسلم(?:ون)?)(?:\\s+(?:لك(?:م)?|جزيلا|مقدما|يا\\s+[ء-ي]+))?','يا\\s+(?:مهندس|بشمهندس|باشمهندس|اخي|اخوي|خوي|استاذ|غالي|حبيبي|جماعه)',
  'خلاص|بس\\s+كذا|فقط\\s+لا\\s+غير|تمام|طيب|اوكي|اوك|زين|ماشي|واضح'].join('|')+')')+'|\\b(?:hello|hi|hey|please|thanks|thank\\s+you|ok|okay)\\b','g');
const blank=match=>' '.repeat(match.length);
const plain=text=>normalize(text).replace(COURTESY,blank);

// ── The parts of a written change ────────────────────────────────────────────────────────────
const SIDES='شمال|جنوب|شرق|غرب';
const REASON_WORDS='لان(?:ه|ها|هم|ي)?|عشان|علشان|بسبب|حيث|حتى|لكي|كي|لاجل|من\\s+اجل|بحكم|نظرا';
const SEPARATOR=new RegExp('[،,؛;!؟?\\n]+|\\.(?!\\d)|\\s+و(?=[ء-ي])(?!احد|اجه|اسع|سط|راء?(?![ء-ي])|ضع|قت|صل|حد)|\\s+(?:ثم|وكذلك|كذلك|ايضا)\\s+|\\s+(?=(?:مع|في(?:ه|ها)|'+REASON_WORDS+')\\s)','g');
const EDIT_READ=/مدخل|دخول|واجه|شارع|شمال|جنوب|شرق|غرب|فناء|افني|حوش|باحه|courtyard|atrium|north|south|east|west|entrance/;
const COURT=/فناء|افني|حوش|باحه|courtyard|atrium/;
// Another entrance than the building's one: «مدخل السيارات من الشرق» is not the side of the main entrance.
const OTHER_USE='سياره|سيارات|مركبات|شاحنات|كراج|جراج|قراج|مواقف|خدمه|خدمات|خدم|سائق|سواق|حارس|عمال|نساء|حريم|ثاني|ثانوي|اضافي|اخر|فرعي|جانبي';
const OTHER_ENTRANCE=new RegExp('(?<![ء-ي])و?(?:ال)?(?:مدخل|دخول)\\s+(?:ال|لل|ل)?(?:'+OTHER_USE+')(?![ء-ي])(?:\\s+(?:يكون\\s+)?(?:من|في|على|الى)?\\s*(?:جهه\\s+)?(?:ال|ب?ال)?(?:'+SIDES+')(?:يه|ي)?(?![ء-ي]))?|(?<![ء-ي])مدخل(?:ين|ان)(?![ء-ي])');
const RULED_OUT=new RegExp('(?<![\\p{L}\\p{N}_])(?:'+NEGATION+'|دون|لا\\s+(?:ابي|نبي|اريد|نريد|يوجد|تضع|تجعل))\\s*(?:اي\\s+)?$','u');
/* The visitor's own words for another entrance he asks for, or ''. */
export function otherEntrance(text) {
  const shown=String(text||'').replace(MARKS,''), t=normalize(shown);
  const at=[...t.matchAll(new RegExp(OTHER_ENTRANCE.source,'g'))].find(m=>!RULED_OUT.test(t.slice(Math.max(0,m.index-30),m.index)));
  return at?shown.slice(at.index,at.index+at[0].length).trim().replace(/^و(?=ال|مدخل|دخول)/,''):'';
}
const STEMS='غير|رجع|ارجع|عدل|بدل|حول|حرك|زود|نقص|قلل|كبر|صغر|وسع|خفض|لف|سكر|خل|خلي|حط|زيد|شيل|دور|وجه';
const VERB='(?:[اتن]?(?:'+STEMS+')(?:ي|وا|و)?|خله|خلها|[اتن]?جعلي?|[تن]?ضعي?|حطي?|[اتن]?نقلي?|[اتن]?ضيفي?|اضفي?|زدي?|زيدي?|[اتن]?حذفي?|ازلي?|[اتن]?زيلي?|الغي?|[تن]لغي|[اتن]?رفعي?|[اتن]?قلبي?|[اتن]?فتحي?)(?:ه|ها|لي|له|لنا)?';
const ACTION='(?:ال)?(?:تعديل|تغيير|تبديل|نقل|تحويل|اضافه|حذف|ازاله|الغاء|تكبير|تصغير|توسيع|توسعه|تحريك|تدوير|قلب)';
const THING='ارتفاع|علو|دور|ادوار|دورين|طابق|طابقين|طوابق|غرف|غرفه|غرفتين|مجلس|مجالس|صاله|صالات|مطبخ|حمام|حمامات|حمامين|دورات|درج|سلم|سلالم|مصعد|مصاعد|سطح|سور|بوابه|بوابات|مسبح|حديقه|اشجار|شجر|موقف|مواقف|كراج|جراج|قبو|بدروم|بيسمي?نت|ملحق|بلكونه|بلكونات|شرفه|شرفات|نافذه|نوافذ|شباك|شبابيك|باب|ابواب|جدار|جدران|حائط|سقف|ارضيات|رخام|لون|الوان|دهان|تكييف|خزان|مظله|شقه|شقق|محل|محلات|ديوانيه|مستودع|مخزن|غسيل|خادمه|سائق|حارس|منور|لوبي|بهو|اثاث|حجر';
// ... of which these may be a building of their own: «جراج», «محل 5 × 8».
const PLACE='محل|محلات|كراج|جراج|مواقف|موقف|مستودع|مخزن|ديوانيه|ملحق|مسبح|حديقه';
// A part whose words are of the rooms or the stair («والمجلس قريب من المدخل», «وغرف النوم بعيدة عن الشارع») asks for them,
// though it names the entrance or the street: this change does not place rooms.
const PLACES_ROOMS=new RegExp(word('(?:و|ب|ل)?(?:ال)?(?:'+THING.split('|').filter(w=>!/^(?:باب|ابواب|بوابه|بوابات|دور|ادوار|دورين|طابق|طابقين|طوابق|شقه|شقق)$/.test(w)).join('|')+')(?:ه|ها)?'));
const COLOUR='ابيض|بيضاء|اسود|رمادي|بيج|بني|احمر|ازرق|اخضر|اصفر|ذهبي|كحلي|سكري';
const ASKS=new RegExp(word('(?:و|ف)?(?:'+VERB+'|'+ACTION+')')+'|'+word('(?:و|ب|ل|لل)?(?:ال)?(?:'+THING+')(?:ه|ها)?')+'|'+word('(?:ال)?(?:'+COLOUR+')')+'|\\d');
const STATES_NUMBER=/\d+(?:\.\d+)?\s*(?:متر|امتار|سم|م(?![ء-ي]))|%/;
const EDIT_MANNER=/^(?:(?:يكون|تكون|خله|خلها|اجعله|اجعلها)(?:\s|$)|(?:حافظ|احتفظ|ابق|المحافظه|مع\s+(?:بقاء|المحافظه|مراعاه)|بقاء|دون\s+تغيير|بدون\s+تغيير|لا\s+(?:تغير|تحرك|تبدل|تمس|تعدل|تغلق|تغط))|(?:مفتوح|مركزي|وسط|في\s+(?:ال)?(?:وسط|منتصف|مركز)|واسع|صغير|كبير|فقط|بس|كما)|(?:ب?(?:عرض|عمق|طول|مقاس|ابعاد|مساح)))/;
const BARE_VERB=new RegExp('^(?:'+VERB+'|ابي|ابغ[يى]|اريد|نبي|ممكن|ياليت|يا\\s+ليت|ودي|المطلوب|مطلوب)$');
// What stays: the rest of the building, or a thing named with «مكانه».
const REST='(?:ال)?باقي(?:ه)?|بقيه|سائر|كل\\s+شي(?:ء)?|كل\\s+(?:ال)?(?:اشياء|حاجه)|(?:ال)?(?:اشياء|امور)\\s+(?:ال)?(?:ثانيه|اخرى|اخري)|ما\\s*عدا(?:ه|\\s+ذلك)|غير\\s*(?:ه|ذلك)|(?:ال)?(?:تصميم|مخطط|توزيع|عماره|مبنى)';
const STAYS='كما\\s+(?:هو|هي|كان|كانت)|(?:زي|مثل)\\s*ما\\s*(?:هو|هي|كان|كانت)|زي\\s*(?:ماهو|ماهي)|على\\s+(?:حال|وضع)(?:ه|ها|هم)|(?:في\\s+)?(?:نفس\\s+)?(?:ال)?مكان(?:ه|ها)?|نفس(?:ه|ها)|نفس\\s+(?:ال)?شي(?:ء)?|[يت]بقي|[يت]بقى|[يت]ظل|ثابت(?:ه)?|(?:لا|ما)\\s+(?:[يت]تغير|تغير(?:ه|ها)?|تعدل(?:ه|ها)?|تلمس(?:ه|ها)?)|(?:ب)?دون\\s+(?:تغيير|تعديل)';
const KEEP=new RegExp('^(?:(?:خلي?|اتركي?|ابقي?|دعي?|(?:مع\\s+)?(?:ال)?(?:ابقاء|بقاء|ترك)(?:\\s+على)?)\\s+)?(?:'+REST+')(?![ء-ي]).*(?:'+STAYS+')|^(?:خلي?|اتركي?|ابقي?|دعي?)\\s+(?:'+REST+')$|^(?:لا|ما)\\s+(?:تغير|تعدل|تبدل)(?:ي)?\\s+(?:اي\\s+)?(?:شي|غير)'
  +'|^(?:ما|لا)\\s+(?:ا?ن?بي|ا?ن?بغ[يى]|ا?ن?ريد)\\s+(?:اي\\s+)?(?:تغيير|تعديل)|^(?:من\\s+غير|من\\s+دون|بدون|دون)\\s+(?:ما\\s+)?(?:[تن]?(?:لمس|مس|غير|عدل|بدل)|تغيير|تعديل)|^keep\\s+(?:the\\s+)?(?:rest|others?|everything)'
  // The counts are never moved by this change: «مع الحفاظ على عدد الشقق», «عدد الأدوار نفسه».
  +'|^(?:(?:مع\\s+)?(?:ال)?(?:حفاظ|محافظه|ابقاء|بقاء)\\s+(?:على\\s+)?|حافظي?\\s+على\\s+|(?:خلي?|اتركي?|ابقي?)\\s+)?(?:نفس\\s+)?(?:ال)?(?:عدد|اعداد)\\s+(?:ال)?(?:شقق|ادوار|طوابق|غرف)(?:\\s+(?:'+STAYS+'))?$'
  +'|^(?:(?:خلي?|اتركي?|ابقي?)\\s+)?(?:ال)?(?:شقق|ادوار|طوابق)\\s+(?:'+STAYS+')$|^نفس\\s+(?:ال)?(?:شقق|ادوار|طوابق)$');
const KEPT_THING=new RegExp('^(?:(?:خلي?|اتركي?|ابقي?|دعي?)\\s+)?((?:ال)?(?:درج|سلم|مصعد|لوبي|بهو))\\s+(?:'+STAYS+')');
// What this plan always has: its lobby opens on the entrance, and each flat has its own door on the shared lobby.
const ALREADY=/^(?:(?:كل|لكل)\s+شقه\s+(?:يكون\s+)?(?:لها\s+)?باب(?:ها)?(?:\s+(?:ال)?(?:خاص|مستقل))?|(?:ال)?(?:لوبي|بهو|ردهه)\s+[يت]?(?:فتح|كون|طل)\s*(?:مباشره\s+)?(?:عليه|عليها|على\s+(?:ال)?(?:مدخل|شارع)|قدامه|امامه)?)$/;
const BENEFIT='تهويه|هواء|هوا|اضاءه|انارته?|ضوء|نور|شمس|خصوصيه|راحه|برود|بروده|حراره|حر|منظر|اطلاله|جمال|ازدحام|ضوضاء|ازعاج|جيران|جار';
const PURPOSE=new RegExp('^(?:'+REASON_WORDS+')(?![ء-ي])|(?<![ء-ي])لل(?!'+SIDES+')[ء-ي]{3,}|(?<![ء-ي])[يت](?:دخل|جيب|عطي|حسن|زيد|جدد|وفر)(?![ء-ي])|^(?:مع\\s+مراعاه\\s+)?(?:ال)?(?:'+BENEFIT+')(?:\\s+(?:و?(?:ال)?(?:'+BENEFIT+')))*$');

// «أضف منور للتهوية» asks for the light well, whatever it is for.
const PURPOSE_WORDS=new RegExp('(?<![ء-ي])(?:لل[ء-ي]{3,}|[يت](?:دخل|جيب|عطي|حسن|زيد|جدد|وفر)|(?:ال)?(?:'+BENEFIT+'))(?![ء-ي])','g');

/* [{part, said, start, end}] of a written change, in order; `said` is the visitor's own words. */
export function changeParts(text) {
  const shown=String(text||'').replace(MARKS,''), t=plain(shown), out=[];
  let start=0;
  const push=end=>{
    const raw=t.slice(start,end), lead=raw.length-raw.trimStart().length, body=raw.trim();
    if(/[\p{L}\d]/u.test(body)) out.push({t:body,start:start+lead,end:start+lead+body.length,said:shown.slice(start+lead,start+lead+body.length)});
  };
  for(const cut of t.matchAll(SEPARATOR)) { push(cut.index); start=cut.index+cut[0].length; }
  push(t.length);
  let purpose=false;
  for(const p of out) {
    const reads=EDIT_READ.test(p.t);
    p.part=OTHER_ENTRANCE.test(p.t)?'ask':ALREADY.test(p.t)?'manner':KEEP.test(p.t)||KEPT_THING.test(p.t)?'keep':
      new RegExp('^(?:'+REASON_WORDS+')(?![ء-ي])').test(p.t)?'manner':
      reads?(new RegExp(word('(?:ال)?(?:'+COLOUR+')')).test(p.t)||(STATES_NUMBER.test(p.t)&&!COURT.test(p.t)&&!/شارع/.test(p.t))||PLACES_ROOMS.test(p.t)?'ask':'read'):
      BARE_VERB.test(p.t)||EDIT_MANNER.test(p.t)?'manner':/^[\d\s×x*.متر]+$/.test(p.t)?'read':
      PURPOSE.test(p.t)&&!ASKS.test(p.t.replace(PURPOSE_WORDS,' '))?'manner':ASKS.test(p.t)?'ask':purpose?'manner':'unknown';
    if(p.part==='keep') p.thing=p.t.match(KEPT_THING)?.[1];
    purpose=p.part==='manner'||p.part==='unknown'?purpose||PURPOSE.test(p.t):PURPOSE.test(p.t);
  }
  return out;
}
/* The normalized text with the greetings, the reasons and what is to stay left out, so that no reader
   takes «لأن الشارع الغربي مزدحم» for a side asked for. */
export function changeWords(text) {
  let t=plain(String(text||'').replace(MARKS,''));
  for(const p of changeParts(text)) if(!['read','ask'].includes(p.part)&&!EDIT_MANNER.test(p.t)) t=t.slice(0,p.start)+' '.repeat(p.end-p.start)+t.slice(p.end);
  return t;
}
const quote=parts=>parts.map(p=>'«'+p.said+'»').join(' و');
export const asksBeyond=text=>quote(changeParts(text).filter(p=>p.part==='ask'));

/* What is said beside a change that was made: words not understood, and what moved though it was to stay. */
// The rooms of the storeys both drawings have: a roof added after the change is not a change to the rooms.
const roomsIn=(model,other)=>Object.entries(model?.floors||{}).filter(([key])=>other?.floors?.[key]).flatMap(([,floor])=>floor.rooms||[]);
const samePlace=(before,after,thing)=>{
  const at=(model,other)=>JSON.stringify(roomsIn(model,other).filter(room=>normalize(room.name).includes(thing)).map(room=>room.rect));
  return at(before,after)===at(after,before);
};
export function changeNote(text,before,after) {
  const parts=changeParts(text), unknown=parts.filter(p=>p.part==='unknown'), kept=parts.filter(p=>p.part==='keep');
  const turned=before?.meta?.acs_apartment?.street_edge!==after?.meta?.acs_apartment?.street_edge, why=turned?'جهة المدخل':'الفناء';
  const moved=kept.filter(p=>p.thing&&!samePlace(before,after,p.thing.replace(/^ال/,'').replace(/سلم/,'درج').replace(/لوبي/,'بهو')));
  const rooms=(model,other)=>JSON.stringify(roomsIn(model,other).map(room=>[room.id,room.rect]));
  return [moved.length?'تغيّر موضع '+moved.map(p=>p.thing).join(' و')+' مع '+why+'، فلا يبقى في مكانه في هذا التوزيع.':'',
    kept.some(p=>!p.thing)&&rooms(before,after)!==rooms(after,before)?'بقيت مقاسات المبنى وأدواره وشققه كما هي، وتغيّر توزيع الغرف مع '+why+'.':'',
    unknown.length?'لم نفهم من كلامك: '+quote(unknown)+'، فلم نغيّر بسببه شيئًا.':''].filter(Boolean).join(' ');
}

// ── What the one box asks for ────────────────────────────────────────────────────────────────
// A change written where a building is described is a change to the building on screen (audit 2026-12-25):
// «خلّ المدخل من الجنوب» was read as a new building and refused as one this device does not draw.
const WANT='(?:(?:و|ف)?(?:ممكن|يمكن|يا\\s*ليت(?:ك)?|ليت(?:ك)?|لو|هل|اقدر|تقدر|تستطيع|بس|الحين|الان|المطلوب|مطلوب|المفروض|احتاج|محتاج|حاب|احب|ابي(?:ك|كم)?|ابغ[يىا](?:ك|كم)?|اريد(?:ك|كم)?|نبي(?:ك|كم)?|نبغ[يى]|نريد|ودي|ودنا|بغيت)[\\s،,:]+(?:ان(?:ك)?\\s+|من(?:ك|كم)\\s+)?){0,4}(?:و|ف)?';
const PART='(?:ال)?(?:مدخل|فناء|حوش|باحه|واجهه)';
const EDIT_OPENS=new RegExp('^'+WANT+'(?:(?:'+VERB+'|'+ACTION+')[\\s:،,]|(?:لا|ما)\\s+(?:تجعلي?|تخلي?|تحطي?|تضعي?)\\s)');
const PART_OPENS=new RegExp('^'+WANT+'(?:(?:بدون|بلا|من\\s+غير|من\\s+دون)\\s+(?:ال)?[ء-ي]|(?:(?:لا|ما)\\s+)?(?:(?:ابي|ابغ[يى]|اريد|نبي|نريد|ودي)\\s+(?:يكون\\s+)?'+PART+'|(?:يكون\\s+)?(?:ال(?:فناء|حوش|باحه)|(?:ال)?(?:مدخل|واجهه)))(?![ء-ي]))');
// A description of a whole building may open like a change («حط لي هنجر على أرض 50×70», «ابي احول ارضي الى عمارة»,
// «كبر المستودع إلى 60×80»): it was refused as one, and he was told to write what he had just written.
const STORE='مستودع(?:ا|ات|ين)?|هنجر(?:ا|ين)?|هناجر|هنقر(?:ا|ين)?|هناقر|مصنع(?:ا|ين)?|مصانع|warehouse';
const BUILDING=STORE+'|عمار(?:ه|ات|تين)|عمائر|عماير|بناي(?:ه|ات)|مبنى|مبني|مباني|برج|ابراج|شقق\\s+(?:سكنيه|مفروشه|تمليك)|فيلا|فلل|فله|فيلتين|فلتين|بيت(?:ين)?(?!\\s+(?:ال)?(?:درج|سلم|شعر|نار|خلاء?))|بيوت|منزل|قصر|دوبلكس|شاليه(?:ات)?|مسجد|جامع|مدرسه|روضه|محطه|استراحه|فندق|مستشفى|مستوصف|عياده|مجمع|مول';
const HIS_OWN='(?:عمارت|بنايت|فيلت|فلت|بيت|منزل|مبنا|مبن)(?:ي|نا)', HIS_STORE='(?:مستودع|هنجر|هنقر|مصنع)(?:ي|نا)', HIS_LAND='(?:ارض|قطعت)(?:ي|نا)';
// The parts of a building and of its land: a size or a verb is said of one of these where it stands nearer.
const PIECE=THING.split('|').filter(w=>w!=='مستودع').join('|')
  +'|مخازن|مدخل|مداخل|مخرج|فناء|حوش|باحه|واجهه|شارع|مكتب|مكاتب|معرض|ورشه|ساحه|ساحات|رصيف|ارصفه|منطقه|مناطق|ممر|ممرات|ميزانين|سكن|مصلى|استقبال|استلام|تخزين|شحن|فرز|تحضير|تجهيز|تغليف|تبريد|تجميد|ثلاجه|ثلاجات|رفوف|ارفف|راكات|بركه|ملعب|جلسه|كافتيريا|فتحه';
const anyOf=source=>'(?<![ء-ي])(?:و|ف)?(?:ب|ل|ك)?(?:ال|لل)?(?:'+source+')(?:ه|ها|هم)?(?![ء-ي])';
const HAS_PIECE=new RegExp(anyOf(PIECE)), STOREYS=/^(?:دور|ادوار|دورين|طابق|طابقين|طوابق)$/;
const PIECE_WITH_SIZE=new RegExp(anyOf(PIECE.split('|').filter(w=>!STOREYS.test(w)).join('|')));
const the=source=>'(?<![ء-ي])(?:و|ف)?(?:ب|ل)?(?:ال|لل)(?:'+source+')(?![ء-ي])';
const A_BUILDING=new RegExp('(?<![ء-ي])(?:و|ف)?(?:ب|ل|ك)?(?:'+BUILDING+')(?![ء-ي])');
const THE_BUILDING=new RegExp(the(BUILDING)+'|(?<![ء-ي])(?:و|ف)?(?:ب|ل)?(?:'+HIS_OWN+'|'+HIS_STORE+')(?![ء-ي])');
const THE_STORE=new RegExp(the(STORE)+'|(?<![ء-ي])(?:و|ف)?(?:ب|ل)?'+HIS_STORE+'(?![ء-ي])');
// The verb is said of a building that is not there yet: «ضع فيلا», «حط لي بالأرض هنجر», «ابي احول عمارتي الى فيلا».
const OF_BUILDING=new RegExp('^'+WANT+'(?:'+VERB+'|'+ACTION+')[\\s:،,]+([^.؛\\n]*?)((?:الى|الي)\\s+|(?<![ء-ي])ل\\s*)?(?<![ء-ي])(?:'+BUILDING+')(?![ء-ي])');
// A size of a building or of its land: both sides 8 m or more, and said of the last of them named before it.
// «كبر المجلس في العمارة إلى 10×12» is the room's: a part stands before «العمارة», or between it and the size.
const SIDES_SAID=/(\d+(?:\.\d+)?)\s*(?:متر|مترا|م|m)?\s*(?:[x×*]|في)\s*(\d+(?:\.\d+)?)|(?<![ء-ي])ب?(?:عرض|طول)(?:ه|ها)?(?:\s+(?:ال)?[ء-ي]+)?\s*(\d+(?:\.\d+)?)\s*(?:متر|مترا|م)?\s*[،,]?\s*و\s*ب?(?:عمق|عرض)(?:ه|ها)?\s*(\d+(?:\.\d+)?)/g;
const OWNER=new RegExp('(?<the>'+the(BUILDING+'|ارض|قطعه')+'|(?<![ء-ي])(?:و|ف)?(?:ب|ل)?(?:'+HIS_OWN+'|'+HIS_STORE+'|'+HIS_LAND+')(?![ء-ي]))|(?<![ء-ي])(?:و|ف)?(?:ب|ل|ك)?(?:'+BUILDING+'|ارض|قطعه)(?![ء-ي])','g');
const sizeOfWhole=t=>[...t.matchAll(SIDES_SAID)].some(m=>{
  const before=t.slice(0,m.index), owner=[...before.matchAll(OWNER)].pop();
  if(!owner||Math.min(+(m[1]??m[3]),+(m[2]??m[4]))<8||PIECE_WITH_SIZE.test(before.slice(owner.index+owner[0].length))) return false;
  return !owner.groups.the||!HAS_PIECE.test(before.slice(0,owner.index).split(/[،,؛;\n]|\.(?!\d)/).pop());});
// «العمارة ثلاثة أدوار على أرض 25×30», «مخزن على أرض 50×70»: its storeys, or its kind and its land, with a size are a whole description.
// «حط لي ورشة 40×60»: a store or a workshop put there with 15 m and more on both sides is no room of the building there is.
const PROGRAM_SAID=/(?<![ء-ي])(?:و|ب)?(?:ادوار|دورين|طوابق|طابقين)(?![ء-ي])|(?<![ء-ي])(?:مخزن|مخازن|ورشه|معرض|محلات|مطعم)(?![ء-ي])[^]*(?<![ء-ي])(?:(?:ال)?ارض|المبنى)(?![ء-ي])/;
const PUT='(?:(?:خل|[اتن]?جعل)(?:ه|ها)|[اتن]?جعلي?\\s+ل(?:ي|نا)|[اتن]?حطي?|حطوا|[اتن]?ضعي?|ضعوا|[اتن]?ضيفي?|ضيفوا|اضفي?|(?:ال)?(?:اضافه|تحويل)|[اتن]?حول(?:ي|وا)?|(?:ا|ن|ت)?(?:سوي|سو))(?:ه|ها|لي|له|لنا)?';
// «ابي احول ارض 50×70 الى ورشة»: what the whole becomes. «حول المجلس إلى مخزن» is a part of it.
const BECOMES=new RegExp('^'+WANT+'(?:'+VERB+'|'+ACTION+')[\\s:،,]+([^.؛\\n]*?)(?:(?:الى|الي)\\s+|(?<![ء-ي])ل\\s*)(?:مخزن|مخازن|ورشه)(?![ء-ي])');
const BIG_STORE=new RegExp('^'+WANT+PUT+'[\\s:،,]+([^.؛\\n]*?)(?<![ء-ي])(?:مخزن|مخازن|ورشه)(?:\\s+(?:ب?(?:مقاس|ابعاد)))?\\s+(\\d+(?:\\.\\d+)?)\\s*(?:متر|م)?\\s*(?:[x×*]|في)\\s*(\\d+(?:\\.\\d+)?)');
/* Does the text (normalized) ask for a building of its own? A size said of «العمارة» or «المبنى» is of the one there is;
   one said of «المستودع» asks for a warehouse drawn anew, for this device changes nothing in a warehouse. */
function wholeBuilding(t) {
  const said=t.match(OF_BUILDING);
  if(said&&!HAS_PIECE.test(said[1])&&(said[2]||!THE_BUILDING.test(said[1]))) return true;
  const becomes=t.match(BECOMES);
  if(becomes&&(/(?<![ء-ي])(?:ارض|ارضي)(?![ء-ي])/.test(becomes[1])||THE_BUILDING.test(becomes[1]))&&!HAS_PIECE.test(becomes[1])) return true;
  const big=t.match(BIG_STORE);
  if(big&&Math.min(+big[2],+big[3])>=15&&!HAS_PIECE.test(big[1])&&!THE_BUILDING.test(t)) return true;
  return (A_BUILDING.test(t)||THE_STORE.test(t)||PROGRAM_SAID.test(t))&&sizeOfWhole(t);
}
const OWN_PROGRAM=/(?<![ء-ي])(?:و|ب|ل)?(?:ال)?(?:ادوار|دورين|طوابق|طابقين|شقق|شقتين|شقه)(?![ء-ي])|(?<![ء-ي])ارض(?![ء-ي])|عماره(?![ء-ي])[^،.]*?\d+\s*(?:x|×|في|\*)\s*\d/;
const COUNTED=new RegExp('\\d|'+word('واحده?|غرفتين|ثلاث|ثلاثه|اربع|اربعه|خمس|خمسه|ست|سته|سبع|سبعه'));
const OF_THIS=new RegExp('^(?:(?:و|ف)?(?:'+VERB+'|'+ACTION+')|(?:و|ب|ل|لل|ف)?(?:ال(?:'+THING+')|(?!(?:'+PLACE+')$)(?:'+THING+')|(?:ال)?(?:مدخل|فناء|حوش|باحه|واجهه|نوم|'+COLOUR+'))(?:ه|ها)?|'+STAYS+'|(?:خلي?|اجعلي?|حطي?|ابي|ابغ[يى]|اريد|نبي)(?:ه|ها)|courtyard|atrium|entrance|change|make|move|add|remove|north|south|east|west)$');
/* `building` is the one on screen. When this device drew it, words that name no other building are about it:
   answered with what can be changed, never with «لم تذكر نوع المبنى». */
export function isApartmentChange(text,building=null) {
  const t=plain(text).trim().replace(/^[\s،,.:؛!؟?-]+/,'');
  if(EDIT_OPENS.test(t+' ')) return !wholeBuilding(t);
  // «بدون قبو، حط لي عمارة على أرض 20 × 30»: what follows is the building he asks for.
  if(changeParts(text).some(p=>EDIT_OPENS.test(p.t+' ')&&wholeBuilding(p.t))) return false;
  // «بدون قبو، فيلا دورين» and «المدخل من الجنوب، ثلاثة أدوار» open like a change and describe a building.
  // What is to stay is not one («مع الحفاظ على عدد الشقق»), nor is a verb said of this building's («وخلي الأدوار ثلاثة»).
  const own=changeParts(text).filter(p=>!['keep','manner'].includes(p.part)&&!EDIT_OPENS.test(p.t+' ')).map(p=>p.t).join(' ، ');
  const program=OWN_PROGRAM.test(own);
  if(PART_OPENS.test(t)) return ['apartment',null].includes(namedType(text))&&!program;
  if(!(building?.meta?.acs_apartment||building?.meta?.acs_warehouse)) return false;
  // Rooms name no building («المطبخ أكبر»), and «الشقق صغيرة» with no count is said of the flats on screen.
  const ownFlats=!COUNTED.test(t)&&!OWN_PROGRAM.test(own.replace(/(?<![ء-ي])ال(?:ادوار|طوابق|شقق|شقه)(?![ء-ي])/g,' '));
  if((program&&!ownFlats)||!['apartment',null].includes(namedType(text))||closedHits(String(text||'').toLowerCase()).length) return false;
  // «المطبخ أكبر», «الشارع جنوبي والجيران كثير»: its first words are all of this building. «معارض على شارع» are not.
  const first=changeParts(text)[0];
  return !first||!(first.part==='ask'&&COUNTED.test(first.t))&&unnamedWords(first.t).every(w=>OF_THIS.test(w));
}

// ── Words that name no building ──────────────────────────────────────────────────────────────
// What a written change on this device can do, said before it is written.
export const CHANGE_SCOPE='يغيّر هذا التعديل الفناء الداخلي أو جهة المدخل الرئيسي. للأدوار أو الغرف أو المقاسات اكتب وصفًا جديدًا.';
export const NO_BUILDING_NAMED='لم تذكر نوع المبنى. اكتبه مع مقاسه وعدد أدواره، مثل «عمارة سكنية 20 × 25 م من ثلاثة أدوار» أو «مستودع 40 × 60 م».';
/* Words said of any building, its land, its cost or the wish for one. A word that is not here may be the name of
   his building («سوبر ماركت», «صالون حلاقة», «بنشر»): no list holds every name, so it is never told he named none. */
const GENERAL=new Set(('مبنى مبني مباني بناء بنا البنا ابني نبني تبني يبني ارض ارضي ارضيه قطعه دور ادوار دورين طابق طوابق طابقين اول ثاني ثالث رابع خامس متر مترا امتار م سم مربع مربعه عرض عرضه عرضها طول طوله طولها عمق عمقه عمقها '
  +'مساحه مساحته مساحتها مقاس مقاسه مقاسات ابعاد ابعاده حجم ارتفاع شارع شوارع شارعين شمال شمالي جنوب جنوبي شرق شرقي غرب غربي شماليه جنوبيه شرقيه غربيه مدخل واجهه جهه وسط '
  +'تصميم تصاميم تصميمي صمم صممي صمموا اصمم مخطط مخططات مخططي رسم رسمه ارسم ارسمي ارسموا خريطه خارطه مشروع مشروعي مشاريع نموذج شكل فكره افكار مثال تجربه تجريب اجرب جرب اختبار اي شي شيء حاجه '
  +'عندي لدي لدينا عندنا لي لنا ابي ابغي ابغى ابغا اريد نبي نبغى نبغي نريد ودي احتاج محتاج بغيت احب حاب ممكن يمكن هل كم كيف متى متي وين اين ايش وش شو ليش لماذا ما ماذا هو هي هذا هذه ذا هنا انا انت انتم نحن '
  +'اعرف نعرف ادري اسال سؤال استفسار تكلفه كلفه تكلف تكاليف سعر اسعار ميزانيه ميزانيتي ريال الف مليون حدود تقريبا حوالي مساعده ساعدني تساعدني ساعدوني تساعدوني '
  +'على علي في من الى الي عن مع او ام ان انه اذا لو كل بعض فيه فيها به بها له لها عليه عليها لا نعم بدون غير بس فقط جدا كثير يكون تكون يصير عباره مكون مكونه يتكون بعدد عدد كذا '
  +'قدام امام خلف ورا وراء فوق تحت جنب بجانب يمين يسار داخل خارج '
  +'اكبر اصغر اوسع اضيق اطول اقصر اعلى مو مب مش ليس ليست مثل مثلا '
  +'كبير كبيره صغير صغيره متوسط متوسطه جميل جميله حلو حلوه حديث حديثه مودرن عصري عصريه جديد جديده راقي فخم فخمه بسيط بسيطه واسع رخيص مناسب ممتاز كامل كامله خاص خاصه سريع افضل احسن '
  +'واحد واحده اثنان اثنين ثلاث ثلاثه اربع اربعه خمس خمسه ست سته سبع سبعه ثمان ثماني ثمانيه تسع تسعه عشر عشره عشرين ثلاثين اربعين خمسين ستين سبعين ثمانين تسعين ميه مئه مائه ميتين '
  +'from to at as same side front back '
  +'a an the my i we want need to of with on in for and or is it m x by building buildings floor floors storey storeys story land plot design plan meter meters metre metres how much cost').split(' '));
const isGeneral=w=>/^[\d×x*.]+م?$/.test(w)||[w,w.replace(/^[وف]/,''),w.replace(/^[وف]?[بلك]/,''),w.replace(/^[وف]?[بك]?ال/,''),w.replace(/^[وف]?لل/,'')].some(x=>GENERAL.has(x));
const unnamedWords=text=>plain(text).split(/[^\p{L}\d.×*]+/u).filter(w=>w&&w!=='.'&&!isGeneral(w));
const namesBuilding=text=>readBuildingType(text).score>0||closedHits(String(text||'').toLowerCase()).length>0;
export const namesNoBuilding=text=>!namesBuilding(text)&&unnamedWords(text).length===0;
