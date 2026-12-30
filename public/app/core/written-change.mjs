/* What the one text box holds: a change to the building on screen, a building to draw, or neither.
   The one reader of a written change on this device; local-apartment.mjs applies what it reads.
   Every part of the text gets a part to play, and none of them stops a change that can be made:
     read      the entrance or the courtyard, and what is said of them
     ask       something else asked for («والمجلس أوسع», «والارتفاع 4 متر»): not done, and named beside the change
     left      a thing only spoken of («وتأكد من الدرج»): named beside it too
     keep      what is to stay («والباقي كما هو», «والدرج يبقى مكانه»)
     manner    a reason, a purpose, a greeting, or what every such plan has («وكل شقة لها بابها»)
     unknown   words not understood: named beside the change.
   Until 27 December an 'ask' refused the whole change. Each list of what asks for nothing then missed someone's words, and
   the page left undone what it could do; now the lists only choose the words of the note. */
import { closedHits, namedType, readBuildingType } from './building-type.mjs';
import { NEGATION,NOT_NEEDED } from './brief-program.mjs';

const MARKS=/[\u064b-\u065f\u0670\u0640\u200b-\u200f\u061c\u2066-\u2069\ufeff]/g;
export function normalize(text) {
  // «واجهتها/واجهته» keep the suffixed ت of واجهة; read them as واجهه + pronoun.
  return String(text||'').toLowerCase().replace(/[٠-٩۰-۹]/g,c=>String(c.charCodeAt(0)%16))
    .replace(MARKS,'').replace(/[أإآ]/g,'ا').replace(/ة/g,'ه').replace(/٫/g,'.')
    // «تلات طوابق»: the number as it is said, in as many letters
    .replace(/(?<![ء-ي])([وب]{0,2})تلات(?=ه?(?![ء-ي]))/g,'$1ثلاث').replace(/(?<![ء-ي])([وب]{0,2})تمان(?=(?:يه|ي)?(?![ء-ي]))/g,'$1ثمان')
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
// «احذف المصعد 🙏»: a sign he adds says nothing of its own; a cross does only where no order is written («المصعد ❌»).
const SIGNS=/[\p{Extended_Pictographic}\u{1F3FB}-\u{1F3FF}\u{FE0F}]/gu, CROSSES=/[❌✖🚫⛔]/u, ANY_ORDER=/(?<![ء-ي])[وف]?(?:[اتن]?(?:حذف|شيل|لغي|زيل|ضيف|ضف|حط|نقل|غير|كبر|صغر|وسع)|الغ|بدون|ازل|ضع|خل|اجعل)/;
// «احذف الفناء والمصعد تمام»: the lift is praised, not taken away with the court. Said of a thing joined on, the word is his opinion of it and no courtesy.
let FINE; const praised=t=>t.replace(FINE??=new RegExp('((?:(?<![ء-ي])(?:و|[وف]?(?:بس|لكن)\\s+)|(?<=[ء-ي\\d]\\s*(?:[،,؛;+]|\\s[-–—•])\\s*))(?:ال)?(?:'+THING+'|فناء|حوش|باحه)[^\\S\\n]+)(تمام|طيب|اوكي|اوك|زين|ماشي|واضح)(?=\\s*(?:$|[\\n،,.؛;!؟?+]|[-–—•]\\s|\\p{Extended_Pictographic}|(?:و|مشكور|شكر|تسلم|بس|لكن|خل)))','gu'),(all,thing,word)=>thing+(word.length===4?'جميل':'حلو'));
const plain=text=>{ const t=praised(normalize(text)).replace(COURTESY,blank); return t.replace(SIGNS,sign=>CROSSES.test(sign)&&!ANY_ORDER.test(t)?sign:blank(sign)); };

// ── The parts of a written change ────────────────────────────────────────────────────────────
const SIDES='شمال|جنوب|شرق|غرب';
const REASON_WORDS='لان(?:ه|ها|هم|ي)?|عشان|علشان|بسبب|حيث|حتى|لكي|كي|لاجل|من\\s+اجل|بحكم|نظرا';
// «احذف المصعد و اضف فناء», «… + اضف فناء», «1- احذف المصعد 2- المدخل من الجنوب»: a new order begins there, whatever mark stands before it.
const NEW_ORDER='(?:و\\s*)?(?:[اتن]?(?:حذف|شيل|لغي|زيل|ضيف|ضف|نقل|غير|كبر|صغر|وسع|حول|عدل)(?:ي|و|وا)?|الغ(?:ي|و|وا)?|ازل|ضع|حط(?:ي|و|وا)?|خل(?:ي|و|وا)?|اجعل|بدون|(?:ال)?(?:مدخل|فناء|حوش|مصعد))(?![ء-ي])';
const SEPARATOR=new RegExp('[،,؛;!؟?\\n]+|\\.(?!\\d)|\\s+و\\s+(?=[ء-ي])|\\s*[+/]\\s*(?='+NEW_ORDER+')|\\s+[-–—•]\\s+(?='+NEW_ORDER+')|\\s+\\d{1,2}\\s*[-.)]\\s*(?='+NEW_ORDER+')|\\s+و(?=[ء-ي])(?!احد|اجه|اسع|سط|راء?(?![ء-ي])|ضع|قت|صل|حد|رش(?:ه|ات)?(?![ء-ي])|رد(?![ء-ي])|سع(?:ي|وا|ه|ها|يه|لي)?(?![ء-ي])|زع(?:ي|وا|ه|ها)?(?![ء-ي])|دي(?![ء-ي])|دنا(?![ء-ي])|د(?:ه|ها)(?![ء-ي]))|\\s+(?:ثم|وكذلك|كذلك|ايضا)\\s+|(?<!(?<![ء-ي])[وف]?(?:ما|لا|ليس|ليست))\\s+(?=(?:مع|في(?:ه|ها)|'+REASON_WORDS+')\\s)|(?<=(?:فناء|حوش|باحه)(?:\\s+(?:ال)?داخلي(?:ه)?)?(?:\\s+\\d+\\s*[×x*]\\s*\\d+)?)\\s+(?=(?:بدون|بلا|من\\s+(?:غير|دون))\\s+(?:ال)?(?:مصعد|اسانسير|اصنصير|لفت)(?![ء-ي]))'
  // «... من دون ما يتأثر الدرج», «... بدون تغيير الغرف», «الغرف ممتازة بس المدخل من الجنوب».
  +'|\\s+(?=(?:(?:بس|لكن|بشرط)\\s+)?(?:بدون|بلا|من\\s+(?:غير|دون))\\s+(?:(?:ما|لا)\\s|(?:اي\\s+)?(?:تغيير|تعديل|نقل|تحريك|(?:ال)?مساس|تاثير|لمس)(?![ء-ي]))|(?:بس|لكن|بشرط)\\s+(?:لا|ما|ال(?!شمال|جنوب|شرق|غرب|جهه|ناحيه)[ء-ي]+|(?:ال)?(?:مدخل|فناء|حوش|باحه|واجهه)|(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|ودي|ودنا|لازم|ضروري|مطلوب)|(?:[اتن]?(?:حط|ركب|رجع)|ضع)(?:ي|وا|و)?|'+NEW_ORDER.replace(/^\(\?:و\\s\*\)\?/,'')+')(?![ء-ي]))'
  // «المدخل من الجنوب - مدخل السيارات من الشرق», «… (مدخل الخدمة من الغرب)», or with no mark: a side, then another entrance.
  +'|(?<=(?<![ء-ي])(?:ال|لل|ل|بال)?(?:'+SIDES+')(?:يه|ي)?)[^ء-يa-z\\n]+(?=(?:ال)?(?:مدخل|دخول)(?![ء-ي]))','g');
const EDIT_READ=/مدخل|دخول|واجه|شارع|شمال|جنوب|شرق|غرب|فناء|افني|حوش|باحه|courtyard|atrium|north|south|east|west|entrance/;
const COURT=/فناء|افني|حوش|باحه|courtyard|atrium/;
// Another entrance than the building's one: «مدخل السيارات من الشرق» is not the side of the main entrance.
const OTHER_USE='سياره|سيارات|مركبات|شاحنات|كراج|جراج|قراج|مواقف|خدمه|خدمات|خدم|سائق|سواق|حارس|عمال|نساء|حريم|ثاني|ثانوي|اضافي|اخر|فرعي|جانبي';
// «ومدخل من الغرب للخدمة»: its use comes after its side.
export const SIDE_THEN_USE='(?<![ء-ي])و?مدخل\\s+(?:(?:من|في|على)\\s+)?(?:(?:ال)?(?:جهه|ناحيه)\\s+)?(?:ال|لل|ل)?(?:'+SIDES+')(?:يه|ي)?\\s+(?:(?:حق|خاص|مخصص)\\s+)?(?:لل|ل|بال|ال)(?:'+OTHER_USE+'|شغالات|شغاله|رجال|ضيوف|عوائل|موظفين)(?![ء-ي])';
const OTHER_ENTRANCE=new RegExp('(?<![ء-ي])و?(?:ال)?(?:مدخل|دخول)\\s+(?:ال|لل|ل)?(?:'+OTHER_USE+')(?![ء-ي])(?:\\s+(?:يكون\\s+)?(?:من|في|على|الى)?\\s*(?:جهه\\s+)?(?:ال|ب?ال)?(?:'+SIDES+')(?:يه|ي)?(?![ء-ي]))?|(?<![ء-ي])مدخل(?:ين|ان)(?![ء-ي])|'+SIDE_THEN_USE);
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
export const THING='ارتفاع|علو|دور|ادوار|دورين|طابق|طابقين|طوابق|غرف|غرفه|غرفتين|مجلس|مجالس|صاله|صالات|مطبخ|حمام|حمامات|حمامين|دورات|درج|سلم|سلالم|مصعد|مصاعد|سطح|سور|بوابه|بوابات|مسبح|حديقه|اشجار|شجر|موقف|مواقف|كراج|جراج|قبو|بدروم|بيسمي?نت|ملحق|بلكونه|بلكونات|شرفه|شرفات|نافذه|نوافذ|شباك|شبابيك|باب|ابواب|جدار|جدران|حائط|سقف|ارضيات|رخام|لون|الوان|دهان|تكييف|خزان|مظله|شقه|شقق|محل|محلات|ديوانيه|مستودع|مخزن|غسيل|خادمه|سائق|حارس|منور|لوبي|بهو|اثاث|حجر';
// ... of which these may be a building of their own: «جراج», «محل 5 × 8».
const PLACE='محل|محلات|كراج|جراج|مواقف|موقف|مستودع|مخزن|ديوانيه|ملحق|مسبح|حديقه';
// A part whose words are of the rooms or the stair («والمجلس قريب من المدخل», «وغرف النوم بعيدة عن الشارع») asks for them,
// though it names the entrance or the street: this change does not place rooms.
const PLACES_ROOMS=new RegExp(word('(?:و|ب|ل)?(?:ال)?(?:'+THING.split('|').filter(w=>!/^(?:باب|ابواب|بوابه|بوابات|دور|ادوار|دورين|طابق|طابقين|طوابق|شقه|شقق)$/.test(w)).join('|')+')(?:ه|ها)?'));
// ... and one placed beside the entrance, the street or the court («خل المجلس على الشارع الشرقي») says nothing of theirs.
const BESIDE_THEM=new RegExp(PLACES_ROOMS.source+'[^]*?(?<![ء-ي])(?:(?:على|عند|من|عن|مع|جهه|ناحيه|اتجاه|باتجاه|قدام|امام|جنب|بجنب|بجانب|خلف|ورا|وراء|مقابل|[يت]قابل|[يت]واجه|حول|بين|في|داخل|وسط)\\s+(?:ال)?|لل)(?:مدخل|شارع|واجهه|فناء|حوش|باحه)(?![ء-ي])');
const COLOUR='ابيض|بيضاء|اسود|رمادي|بيج|بني|احمر|ازرق|اخضر|اصفر|ذهبي|كحلي|سكري';
const ASKS=new RegExp(word('(?:و|ف)?(?:'+VERB+'|'+ACTION+')')+'|'+word('(?:و|ب|ل|لل)?(?:ال)?(?:'+THING+')(?:ه|ها)?')+'|'+word('(?:ال)?(?:'+COLOUR+')')+'|\\d');
const STATES_NUMBER=/\d+(?:\.\d+)?\s*(?:متر|امتار|سم|م(?![ء-ي]))|%/;
const EDIT_MANNER=/^(?:(?:يكون|تكون|خله|خلها|اجعله|اجعلها)(?:\s|$)|(?:حافظ|احتفظ|ابق|المحافظه|مع\s+(?:بقاء|المحافظه|مراعاه)|بقاء|دون\s+تغيير|بدون\s+تغيير|لا\s+(?:تغير|تحرك|تبدل|تمس|تعدل|تغلق|تغط))|(?:مفتوح|مركزي|وسط|في\s+(?:ال)?(?:وسط|منتصف|مركز)|واسع|صغير|كبير|(?:فقط|بس|بسيط(?:ه)?)$|كما)|(?:ب?(?:عرض|عمق|طول|مقاس|ابعاد|مساح)))/;
const BARE_VERB=new RegExp('^(?:'+VERB+'|ابي|ابغ[يى]|اريد|نبي|ممكن|ياليت|يا\\s+ليت|ودي|المطلوب|مطلوب)$');
// What stays: the rest of the building, or a thing named with «مكانه».
const REST='(?:ال)?باقي(?:ه)?|بقيه|سائر|كل\\s+شي(?:ء)?|كل\\s+(?:ال)?(?:اشياء|حاجه)|(?:ال)?(?:اشياء|امور)\\s+(?:ال)?(?:ثانيه|اخرى|اخري)|ما\\s*عدا(?:ه|\\s+ذلك)|غير\\s*(?:ه|ذلك)|(?:ال)?(?:تصميم|مخطط|توزيع|عماره|مبنى)';
const STAYS='كما\\s+(?:هو|هي|كان|كانت)|(?:زي|مثل)\\s*ما\\s*(?:هو|هي|كان|كانت)|زي\\s*(?:ماهو|ماهي)|على\\s+(?:حال|وضع)(?:ه|ها|هم)|(?:في\\s+)?(?:نفس\\s+)?(?:ال)?مكان(?:هما?|ها|ه)?|نفس(?:ه|ها)|نفس\\s+(?:ال)?شي(?:ء)?|[يت]بقي|[يت]بقى|[يت]ظل|ثابت(?:ه)?|(?:لا|ما)\\s+(?:[يت]تغير|تغير(?:ه|ها)?|تعدل(?:ه|ها)?|تلمس(?:ه|ها)?)|(?:ب)?دون\\s+(?:تغيير|تعديل)';
const KEEP=new RegExp('^(?:(?:خلي?|اتركي?|ابقي?|دعي?|(?:مع\\s+)?(?:ال)?(?:ابقاء|بقاء|ترك)(?:\\s+على)?)\\s+)?(?:'+REST+')(?![ء-ي]).*(?:'+STAYS+')|^(?:خلي?|اتركي?|ابقي?|دعي?)\\s+(?:'+REST+')$|^(?:لا|ما)\\s+(?:تغير|تعدل|تبدل|تلمس|تمس|تحرك)(?:ي)?\\s+(?:اي\\s+)?(?:شي|غير)'
  +'|^(?:ما|لا)\\s+(?:ا?ن?بي|ا?ن?بغ[يى]|ا?ن?ريد)\\s+(?:اي\\s+)?(?:تغيير|تعديل)|^(?:من\\s+غير|من\\s+دون|بدون|دون)\\s+(?:ما\\s+)?(?:[تن]?(?:لمس|مس|غير|عدل|بدل)|تغيير|تعديل)|^keep\\s+(?:the\\s+)?(?:rest|others?|everything)'
  // The counts are never moved by this change: «مع الحفاظ على عدد الشقق», «عدد الأدوار نفسه».
  +'|^(?:(?:مع\\s+)?(?:ال)?(?:حفاظ|محافظه|ابقاء|بقاء)\\s+(?:على\\s+)?|حافظي?\\s+على\\s+|(?:خلي?|اتركي?|ابقي?)\\s+)?(?:نفس\\s+)?(?:ال)?(?:عدد|اعداد)\\s+(?:ال)?(?:شقق|ادوار|طوابق|غرف)(?:\\s+(?:'+STAYS+'))?$'
  +'|^(?:(?:خلي?|اتركي?|ابقي?)\\s+)?(?:ال)?(?:شقق|ادوار|طوابق)\\s+(?:'+STAYS+')$|^نفس\\s+(?:ال)?(?:شقق|ادوار|طوابق)$');
const KEPT_THING=new RegExp('^(?:(?:خلي?|اتركي?|ابقي?|دعي?)\\s+)?((?:ال)?(?:درج|سلم|مصعد|لوبي|بهو))\\s+(?:'+STAYS+')');
// What this plan always has: its lobby opens on the entrance, each flat has its own door on the shared lobby, and the stair and
// the lift stand in the middle of the building.
// What he keeps, or rules out, of the rest of the building asks for nothing: «ولا تحذف أي غرفة», «ولا تنقص عدد الشقق», «بدون ما تتأثر الغرف»,
// «والدرج لا تلمسه», «والشقق خلها». Where the rooms move with the entrance, that is said beside the drawing.
const NOT_DONE='(?:بشرط\\s+|بس\\s+|لكن\\s+)?(?:(?:لا|ما|اياك|انتبه)\\s+|(?:بدون|بلا|دون|من\\s+(?:غير|دون))\\s+(?:ما\\s+|لا\\s+)?)(?:(?:ا?ن?بي|ا?ن?بغ[يى]|ا?ن?ريد)(?:ك)?\\s+)?'
  +'(?:[تنيا]?ت?(?:لمس|مس|غير|تغير|تاثر|تحرك|نقص|قلل|زود|زيد|نقل|حرك|عدل|بدل|خرب|حذف|شيل|لغي|زيل)(?:ي|وا|و|ون)?|الغاء|ازاله|تاثير|التاثير|تغيير|تعديل|نقل|نقص|انقاص|زياده)', OF_IT='(?:\\s+(?:على|في|اي|من|عدد|مكان|موقع|توزيع))*';
const LEFT_ALONE=new RegExp('^'+NOT_DONE+'(?:ه|ها|هم)?(?:'+OF_IT+'\\s+(?:ال)?[ء-ي]+(?:\\s+(?:ال[ء-ي]+|ثاني(?:ه)?|اخر(?:ى)?|غيره?))?)?$|^(?:ال)?(?:شقق|ادوار|طوابق|غرف|مجلس|مطبخ|صاله|حمامات|درج|سلم|مصعد|توزيع|تصميم)\\s+(?:(?:خل|اترك|ابق|دع)(?:ي|و)?(?:ه|ها|هم)(?:\\s+.*)?|(?:لا|ما)\\s+[تني]?ت?(?:لمس|مس|غير|تغير|تاثر|تحرك|نقل|حرك|عدل|حذف|شيل|لغي)(?:ه|ها|هم)?)$');
// Said of anything, in any of the ways to say it: «مع الحفاظ على الغرف», «وخل المجلس مكانه», «والغرف على حالها», «بدون تغيير الدرج», «والباقي خله».
const SAID_TO_STAY=new RegExp('^(?:(?:مع|بشرط|بس|لكن)\\s+)*(?:(?:ال)?(?:حفاظ|محافظه|ابقاء|بقاء|احتفاظ)\\s.+|(?:حافظ|احتفظ)(?:ي|وا)?\\s.+|.+?\\s(?:'+STAYS+')|.+?\\s(?:خل|اترك|ابق|دع)(?:ي|وا)?(?:ه|ها|هم)(?:\\s+(?:'+STAYS+'))?'
  +'|(?:بدون|بلا|دون|من\\s+(?:غير|دون))\\s+(?:اي\\s+)?(?:تغيير|تعديل|نقل|تحريك|(?:ال)?مساس|تاثير|لمس)(?:\\s.*)?|.+?\\s(?:لا|ما)\\s+[تني]?ت?(?:غير|لمس|حرك|نقل|عدل|مس)(?:ه|ها|هم)?'
  +'|(?:ما|لا)\\s+(?:ا?ن?بي|ا?ن?بغ[يى]|ا?ن?ريد|ودي|ودنا)\\s.+?\\s[يت]ت?(?:حرك|غير|نقل|تاثر))$');
// The stair and the lift are in every draft, and a basement, an annex, a mezzanine or a pool in none.
const IN_EVERY=/^(?:لا|ما)\s+تنس(?:ى|ي|وا|ون|ين)?\s+(?:ال)?(?:درج|سلم|مصعد)$/, IN_NONE=new RegExp('^(?:'+NEGATION+'|دون)\\s*(?:اي\\s+)?(?:قبو|بدروم|بيسمنت|سرداب|تسويه|ملحق|ميزانين|مسبح)$','u');
// «عندي تعديل بسيط», «الشقق حلوة», «الأدوار تمام» (a courtesy word elsewhere): said before the wish, and no part of it.
const OPENING=/^(?:(?:عندي|عندنا|لدي|هذا|هذي|فيه|في|محتاج|محتاجين|محتاجه|نحتاج|ا?ن?بي|ا?ن?بغ[يى]|ا?ن?ريد|ا?ن?حتاج|ارجو|نرجو|ا?ن?طلب|مطلوب|المطلوب)\s+)?(?:ال)?(?:تعديل|تعديلات|تغيير|ملاحظه|ملاحظات|طلب|طلبي|تعديلي)(?:\s+(?:ال)?(?:بسيط|واحد|مطلوب|صغير|اخير|جديد|سريع|خفيف|ثاني|عليه|عليها|على\s+(?:ال)?(?:تصميم|مخطط|مبنى|عماره|رسم)))?(?:ه)?(?:\s+(?:فقط|بس))?$/;
const PRAISE=/^(?:كل\s+)?(?:ال)?[ء-ي]+(?:\s+(?:ال)[ء-ي]+)?\s+(?:حلو|ممتاز|تمام|زين|جميل|كويس|مناسب|مضبوط|رائع|عجبتني|عجبني|اعجبتني|اعجبني|ما\s+شاء\s+الله)(?:ه|ين)?(?:\s+(?:مره|جدا|كثير|بس|لكن|كذا))*$/;
const ALREADY=/^(?:(?:كل|لكل)\s+شقه\s+(?:يكون\s+)?(?:لها\s+)?باب(?:ها)?(?:\s+(?:ال)?(?:خاص|مستقل))?|(?:ال)?(?:لوبي|بهو|ردهه)\s+[يت]?(?:فتح|كون|طل)\s*(?:مباشره\s+)?(?:عليه|عليها|على\s+(?:ال)?(?:مدخل|شارع)|قدامه|امامه)?|(?:خلي?|اجعلي?|حطي?)?\s*(?:ال)?(?:درج|سلم|مصعد)\s+(?:[يت]كون(?:ون)?\s+)?(?:في|ب)?\s*(?:ال)?(?:وسط|منتصف|مركز|نص)(?:\s+(?:ال)?(?:مبنى|مبني|عماره|بنايه))?)$/, CORE_THING=/^(?:ال)?(?:درج|سلم|مصعد)$/;
// «ولا تنقل الدرج», «والمصعد لا تلمسه»: told where it moves with the entrance.
const CORE_KEPT=/(?<![ء-ي])((?:ال)(?:درج|سلم|مصعد|لوبي|بهو))(?![ء-ي])/;
const BENEFIT='تهويه|هواء|هوا|اضاءه|انارته?|ضوء|نور|شمس|خصوصيه|راحه|برود|بروده|حراره|حر|منظر|اطلاله|جمال|ازدحام|ضوضاء|ازعاج|جيران|جار';
const PURPOSE=new RegExp('^(?:'+REASON_WORDS+')(?![ء-ي])|(?<![ء-ي])لل(?!'+SIDES+')[ء-ي]{3,}|(?<![ء-ي])[يت](?:دخل|جيب|عطي|حسن|زيد|جدد|وفر)(?![ء-ي])|^(?:مع\\s+مراعاه\\s+)?(?:ال)?(?:'+BENEFIT+')(?:\\s+(?:و?(?:ال)?(?:'+BENEFIT+')))*$');

// «أضف منور للتهوية» asks for the light well, whatever it is for.
const PURPOSE_WORDS=new RegExp('(?<![ء-ي])(?:لل[ء-ي]{3,}|[يت](?:دخل|جيب|عطي|حسن|زيد|جدد|وفر)|(?:ال)?(?:'+BENEFIT+'))(?![ء-ي])','g');

// Asked for, or only spoken of: «كبّر المجلس», «ومسبح» and «الغرف أوسع» are requests, «عجبتني الشقق» and «وتأكد من الدرج» name what is there and
// ask for no change this page could make. The change is made, and those words are named beside it (`left`).
const ORDERS=new RegExp(word('(?:و|ف)?(?:'+VERB+'|'+ACTION+'|(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد)(?:ك|كم|ه|ها)?|ودي|ودنا|لازم|لابد|ضروري|المفروض|ممكن|ياليت|ليت|مطلوب|المطلوب|ي?ت?حتاج|احتاج|نحتاج|محتاج|تحتاج|(?:ال)?(?:اكبر|اصغر|اوسع|اضيق|اعلى|اطول|اقصر|اكثر|اقل|اعرض|اعمق|اقرب|ابعد|زياده)|بدل|بدون|بلا|بداله?|مكان|يكون|تكون|يصير|تصير|في|(?:جنب|بجنب|بجانب|عند|قدام|امام|خلف|ورا|وراء|مقابل|فوق|تحت|حول|بين|داخل|خارج)(?:ه|ها)?|يمين|يسار|[يت]قابل(?:ه|ها)?|[يت]واجه(?:ه|ها)?|قريبه?|بعيده?|على|عليه?ا?|كلها?|مفتوحه?|مغلقه?|منفصله?|مستقله?|خاصه?)')+'|\\d|'+word('(?:ال)?(?:'+COLOUR+')'));
const THERE=new RegExp(word('(?:و|ب|ل|ف)?ال(?:'+THING+')|(?:و|ب|ل|ف)?لل(?:'+THING+')|(?:و|ب|ل|ف)?(?:'+THING+')(?:ه|ها|نا)')+'|'+word('(?:و|ب|ل)?(?:'+THING+')(?=\\s+ال[ء-ي])')), NEW_THING=new RegExp(word('(?:و|ب|ل)?(?:'+THING+')(?!\\s+ال[ء-ي])'));
const COURT_SIZE=/\d\s*(?:متر|م)?\s*(?:[×x*]|في)\s*\d/, ANY_THING=new RegExp(word('(?:و|ب|ل|لل|ف)?(?:ال)?(?:'+THING+'|مدخل|واجهه|مبنى|عماره|ارض)(?:ه|ها|نا)?'));
// Said of the court just named, by pronoun and with no size: «الفناء صغير، كبّره شوي», «أبغاه أوسع», and why it goes: «شيل الفناء، ما نحتاجه».
const RESIZED=new RegExp(word('(?:و|ف)?[اتن]?(?:كبر|صغر|وسع|ضيق|زيد|زود|زد|نقص|قلل|طول|قصر|عرض|عمق)(?:ي|و)?(?:ه|وه|يه|لي\\s*(?:ا?ياه)?)|(?:ال)?(?:اكبر|اصغر|اوسع|اضيق|اطول|اقصر|اعرض|اعمق)')), WHY_IT_GOES=/^(?:(?:لا|ما|مو|مب|ماله|مهو|ليس|مالنا)\s|[يت]اخذ\s)/;
// «ما نبي الفناء، احذفوه من المخطط»: the removal just made, said again. And the lone «ما» left of «ما فيه مشكلة».
const REMOVED_AGAIN=/^(?:(?:و|ف)?(?:خلاص|يعني|لو\s+سمحت)\s+)?(?:و|ف)?(?:احذف|حذف|شيل|شل|الغ|ازل|ازيل|امسح|انزع)(?:ي|و)?(?:ه|وه|يه|ها|وها)(?:\s+(?:(?:من|في|ب|عن)\s*(?:ال)?[ء-ي]+|خلاص|نهائيا|تماما|كله|بالكامل|لو\s+سمحت(?:وا|ون)?))*$/, NO_WORD=/^(?:ما|لا|من|في|على|ان|يا|او)$/;
// «فناء 4×5 بدون سقف زجاجي»: open to the sky, as this court always is.
const NO_ROOF=/(?:بدون|بلا|دون|من\s+(?:غير|دون)|غير|مو|مب|مش|ليس)\s+(?:(?:ال)?سقف(?:\s+(?:ال)?زجاج(?:ي)?)?|مسقوف|مغط[ىي])(?![ء-ي])/g;
// «سقف الفناء ما نبيه», «باب على الفناء غير مطلوب»: something of the court he does not want, and no request.
const UNWANTED_THERE=new RegExp('^(?:[ء-ي]+\\s+){0,3}(?:ال)?(?:فناء|حوش|باحه)(?:\\s+(?:ال)?داخلي)?\\s+'+NOT_NEEDED+'$','u');
// A thing named with no other word («والقبو») is asked for.
const onlySpokenOf=t=>THERE.test(t)&&!NEW_THING.test(t)&&!ORDERS.test(t)&&/[ء-ي]/.test(t.replace(new RegExp(ANY_THING.source,'g'),' '));
/* «المدخل من الجنوب - نبي مظلة على المدخل», «انقل المدخل للجنوب بحيث يكون الدرج قدام المدخل»: whatever joins them, the entrance's own side is a
   part, and what stands beside the entrance is another. «المجلس جنب المدخل الجنوبي» says no side. */
const ITS_SIDE=new RegExp('(?<!(?<![ء-ي])(?:على|عند|من|عن|مع|جهه|ناحيه|قدام|امام|جنب|بجنب|بجانب|خلف|ورا|وراء|مقابل|[يت]قابل|[يت]واجه|حول|بين|في|داخل|وسط|باب|درج|فوق|تحت)\\s+(?:ال)?)(?<![ء-ي])(?:(?:و|ف)?(?:'+VERB+'|(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد)(?:ك|كم)?|ودي|ممكن|لازم)\\s+){0,2}(?:(?:مكان|موقع|جهه|اتجاه)\\s+)?(?:ال(?:مدخل|دخول|واجهه)(?:\\s+(?:ال)?رئيسي)?|(?:مدخل|واجهه)\\s+(?:(?:ال)?رئيسي|المبنى|العماره|البنايه))\\s*[:=]?\\s*(?:(?:يكون|تكون|يصير|خله|خلوه|خليه|من|على|في|الى|جهه|ناحيه|ال(?:جهه|ناحيه))\\s+){0,4}(?:ب?ال|لل|ل)?(?:'+SIDES+')(?:يه|ي|ا)?(?![ء-ي])(?!\\s*(?:و|او|[–—/-])?\\s*(?:ال)?(?:'+SIDES+'))');
// So is the court's own: «بدون فناء - مواقف قدام المدخل», «مع فناء - شجرة وسط الفناء».
const ITS_COURT=new RegExp('(?<![ء-ي])(?:و|ف)?(?:(?:بدون|بلا|بلاش|مع|من\\s+(?:غير|دون)|'+VERB+'|(?:(?:ما|لا)\\s+)?(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد))\\s+)(?:ال)?(?:فناء|حوش|باحه)(?:\\s+(?:ال)?داخلي(?:ه)?)?(?:\\s+\\d+(?:\\.\\d+)?\\s*(?:متر|م)?\\s*(?:[×x*]|في)\\s*\\d+(?:\\.\\d+)?(?:\\s*(?:متر|م)(?![ء-ي]))?)?(?=\\s*(?:$|[–—/+(\\[-]|\\d{1,2}\\s*[-–.)]|(?:بس|لكن|بحيث|و?(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|ما|بدون|مع|(?:ال)?(?:'+THING+')))(?![ء-ي])))');
// ── The lift ─────────────────────────────────────────────────────────────────────────────────
/* «احذف المصعد», «ما نبي المصعد», «أضف مصعد» (visitor check 2026-12-29). A lift is really taken away or put back, so the whole part must say so:
   «احذف باب المصعد», «ما نبي المصعد وسط الصالة», «كم تكلفة حذف المصعد؟», «احذف مصعد الخدمة» and «لا تحذف المصعد» do not. */
export const A_LIFT='(?:مصعدا?|مصاعد|اسانسير|اصنصير|لفت|elevator|lift)';
const LIFT_SAID='(?:(?:ال)?(?:حيز|مساحه|مكان)\\s+)?(?:ال|the\\s+|an?\\s+)?'+A_LIFT+'(?![ء-ي])', OF_THE_LIFT='(?:ل)?(?:ال)?'+A_LIFT+'(?![ء-ي])|(?:ل)لمصعد(?![ء-ي])';
const LIFT_LEAD='^(?:و|ف)?(?:(?:(?:ال)?رجاءا?|ارجو(?:ك|كم)?|لو\\s+سمحت(?:ي|وا|م)?|من\\s+فضلك(?:م)?|ممكن|يمكن|ليت(?:ك|كم)?|ياليت(?:ك|كم)?|يا\\s*ليت(?:ك|كم)?|لو|بس|الحين|الان|كذلك|ايضا|كمان|ودي|ودنا|(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|احتاج|نحتاج|محتاج|المطلوب|مطلوب|تقدر(?:ون)?|please)(?:ك|كم)?)\\s+(?:ان(?:ك|كم)?\\s+)?){0,3}(?:و|ف)?';
const LIFT_TAIL='(?:\\s+(?:(?:من|في|عن|ل|ب)?\\s*(?:ال|لل)?(?:مبنى|عماره|بنايه|مخطط|تصميم|رسم|رسمه|مشروع|ادوار)|كل\\s+(?:ال)?ادوار|كله|كلها|كليا|كليه|نهائيا|تماما|بالكامل|للتوفير|توفيرا|خلاص|ابدا|اصلا|الان|الحين|حاليا|فقط|بس|مره|ثانيه|جديد|من|كما\\s+كان|(?:زي|مثل)\\s+(?:ما\\s+كان|اول)|مكانه|واحد|مشترك|(?:جنب|بجنب|بجانب|عند|قرب)\\s+(?:ال)?(?:درج|سلم)))*\\s*$';
const NO_LIFT_WISH='(?:(?:مو|مهو|مهوب|موب|مب|مش|ما\\s*هو|غير)\\s+(?:لازم|ضروري|مطلوب|محتاجين?)(?:\\s+ل)?|(?:ما|لا)\\s*(?:يحتاج|يلزم)(?:\\s+(?:الى|ل))?|(?:لا|ما)\\s*(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|ا?ن?حتاج(?:\\s+(?:الى|ل))?|ودي\\s+ب|ودنا\\s+ب)|(?:لا|ما\\s*(?:له|في(?:ه)?))\\s+(?:داعي|لزوم|حاجه)\\s+(?:ل|الى\\s+)?|بدون|بلا|بلاش|من\\s+(?:غير|دون)|no|without)\\s*(?:اي\\s+)?';
const LIFT_GOES=[LIFT_LEAD+'(?:[اتن]?(?:حذف|شيل|شل|لغي|زيل)(?:ي|وا|و|ون)?|الغ(?:ي|وا|و)?|ازل|امسح(?:ي)?|حذف|الغاء|ازاله|[تن]?(?:ا)?ستغن(?:ي|وا|ى)?\\s+عن|remove|delete)\\s+(?:لي\\s+|لنا\\s+)?'+LIFT_SAID+'(?:\\s+(?:ما|لا)\\s*(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|ا?ن?حتاج)ه)?'+LIFT_TAIL,
  '^(?:و|ف)?(?:(?:(?:ال)?رجاءا?|لو\\s+سمحت(?:ي|وا|م)?|خل(?:ي|و|وا)?(?:ه|ها)?|اجعل(?:ي|و|وا)?(?:ه|ها)?|(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد)(?:ه|ها|ك|كم)?|ودي|ودنا|يكون|تكون|يصير|تصير|(?:ال)?(?:مبنى|عماره|بنايه|تصميم|مخطط))\\s+){0,3}'+NO_LIFT_WISH+'(?:'+LIFT_SAID+'|'+OF_THE_LIFT+')'+LIFT_TAIL,
  '^(?:و|ف)?'+LIFT_SAID+'\\s+(?:'+NOT_NEEDED+'|(?:لا|ما)\\s*(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|ا?ن?حتاج)(?:ه)?)'+LIFT_TAIL,
  '^(?:و|ف)?'+LIFT_SAID+'\\s+(?:[اتني]?(?:ن)?(?:حذف|شيل|شال|لغي|زيل|مسح)(?:ي|و)?(?:ه)?|الغ(?:ي|و)?ه|ازل(?:ي|و)?ه)'+LIFT_TAIL,
  '^(?:\\d{1,2}\\s*[-.)]\\s*)?'+LIFT_SAID+'\\s*[:=–—-]\\s*(?:لا(?:\\s+يوجد)?|بدون|'+NOT_NEEDED+'|(?:لا|ما)\\s*(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|ا?ن?حتاج)(?:ه)?|no)$'].map(source=>new RegExp(source,'u'));
const LIFT_COMES=[LIFT_LEAD+'(?:[اتن]?(?:ضيف|ضف|حط|ركب|رجع|ارجع|عيد|عد|زود|دخل|رد)(?:ي|وا|و|ون)?|اضافه|اعاده|ارجاع|ضع|add|restore)\\s+(?:(?:لي|لنا|له|لها|فيه|فيها|لل(?:عماره|مبنى))\\s+)?'+LIFT_SAID+LIFT_TAIL,
  '^(?:و|ف)?(?:(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|احتاج|نحتاج|محتاج(?:ين)?|لازم|ضروري|مطلوب|المطلوب|ودي\\s+ب|مع|(?:خل|اجعل)(?:ي|وا)?\\s*(?:ه|ها)?\\s*(?:فيه|فيها|مع|ب))\\s*)'+LIFT_SAID+LIFT_TAIL,
  '^(?:و|ف)?(?:لا|ما)\\s+تنس(?:ى|ي|وا|ون|ين)?\\s+'+LIFT_SAID+'$','^(?:و|ف)?'+LIFT_SAID+'\\s*(?:[:=]\\s*(?:نعم|yes|مطلوب)|\\s(?:مطلوب|ضروري|لازم|مهم))$'].map(source=>new RegExp(source,'u'));
const LIFT_ALONE=new RegExp('^(?:و|ف)?(?<none>لا\\s+)?'+LIFT_SAID+LIFT_TAIL,'u'), TAKES_ONE=/^(?:و|ف)?(?:[اتن]?(?:حذف|شيل|لغي|زيل)(?:ي|وا|و)?|الغ(?:ي|وا|و)?|ازل|بدون|بلا|بلاش|من\s+(?:غير|دون)|لا\s+(?!ت)|ما\s*(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|ا?ن?حتاج))\s*/, GIVES_ONE=/^(?:و|ف)?(?:[اتن]?(?:ضيف|ضف|حط|رجع)(?:ي|وا|و)?|مع)\s/;
// 'off', 'on' or undefined, of one part; `before` is the part it is joined to: «احذف الفناء والمصعد», «ما نبي فناء ولا مصعد».
// `joiner` is what stands between the two in his text. «بدون قبو، مصعد واحد», «ما نبي مسبح. المصعد جنب الدرج» (second visitor check,
// 2026-12-29): a refusal ends with its clause, as the server reads it, and a lift he counts or places is one he wants.
const WANTED_ONE=/(?:واحد|مشترك|(?:جنب|بجنب|بجانب|عند|قرب)\s+(?:ال)?(?:درج|سلم))\s*$/, AN_ORDER=/^(?:و|ف)?(?:[اتن]?(?:حذف|شيل|لغي|زيل)(?:ي|وا|و)?|الغ(?:ي|وا|و)?|ازل)\s/;
function liftOrder(t,before,joiner='') {
  if(LIFT_GOES.some(one=>one.test(t))) return 'off';
  if(LIFT_COMES.some(one=>one.test(t))) return 'on';
  const alone=t.match(LIFT_ALONE);
  // «احذف الفناء بس المصعد مكانه», «احذف الفناء بس المصعد»: «بس» ends the order before it.
  if(!alone||before?.part==='keep'||KEPT_THING.test(t)||/(?<![ء-ي])(?:بس|لكن)(?![ء-ي])/.test(joiner)) return undefined;
  const same=AN_ORDER.test(before?.t??'')?!/[.;؛!؟?\n]/.test(joiner):!/[،,.;؛!؟?\n]/.test(joiner);
  const taken=same&&!WANTED_ONE.test(t)&&(before?.lift==='off'||TAKES_ONE.test(before?.t??'')&&!LEFT_ALONE.test(before.t));
  if(alone.groups.none) return taken||!/ال/.test(t)&&!DO_NOT_DO.test(before?.t??'')?'off':undefined;
  return taken?'off':GIVES_ONE.test(before?.t??'')?'on':undefined;
}
// «وحطه عند المدخل», «وانقله للزاوية», «خله جنب الدرج»: the thing just named goes to another place.
const TO_A_PLACE='(?:[اتن]?حطو?(?:ي|ا)?ه|[اتن]?ضعو?ه|[اتن]?نقلو?(?:ي)?ه|[اتن]?ركبو?ه|(?:خل(?:ي|و|وا)?ه|اجعلو?ه)(?=\\s+(?:عند|جنب|بجنب|بجانب|في|ب(?:ال|زاوي)|قدام|امام|قريب|ورا|وراء|خلف|يمين|يسار|بين|على|الى|لل|داخل|برا|خارج|اقرب)))(?![ء-ي])';
const MOVES_IT=new RegExp('^(?:و|ف)?(?:بعدين\\s+)?'+TO_A_PLACE), MOVED=new RegExp('(?<![ء-ي])(?:و|ف)'+TO_A_PLACE);
// Whatever the verb («وابغاه عند المدخل», «ورجعه جنب الدرج», «يكون قريب من الباب»): what is said next names a place for it and no other thing (third look, 2026-12-30).
const AT_A_PLACE='(?:(?:في|ل|ب|الى|على)\\s*(?:مكان|موقع|محل|جهه|زاويه|طرف)\\s+(?:ثاني|اخر|اخرى|افضل|احسن|انسب|غير)[ء-ي]*|(?:(?:قريبا?|اقرب|بالقرب)\\s+(?:من|ل)\\s*|(?:جنب|بجنب|بجانب|بجوار|جوار|عند|قدام|امام|خلف|ورا|وراء|قرب|بين|يمين|يسار|على|الى|في|برا|خارج|داخل|فوق|تحت|وسط)\\s+|(?:من|عن)\\s+(?:جهه|ناحيه)\\s+|(?<=(?:قرب|بعد)[ء-ي]*\\s+)(?:من|عن)\\s+|(?:جهه|ناحيه|صوب|باتجاه)\\s+|(?=(?:لل|بال)))(?:ال|لل|بال)[ء-ي]+(?:\\s+(?:و?ال[ء-ي]+|[0-9]+)){0,2})';
const GOES_THERE=new RegExp('^(?:و|ف)?(?:(?:بعدين|بس|لكن|خلي?ه|خلوه)\\s+)?(?!(?:'+REASON_WORDS+')(?![ء-ي])|(?:ال|مكان|موقع|مساح|وجود|شكل|صوت|حجم|باب|عرض|طول)|[اتن]?(?:ا?ن?)?(?:حذف|شيل|شل|لغ|زيل|زل|مسح|نزع))(?:[ء-ي]+ه|[يت]كون|[يت]صير|(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد)\\s+(?:واحد|غيره))\\s+(?:[يت]كون\\s+|[يت]صير\\s+|هو\\s+)?(?:احسن\\s+|افضل\\s+)?'+AT_A_PLACE+'(?:\\s+(?:احسن|افضل|لو\\s+سمحت|بدال\\s+هنا|بدل\\s+هنا))?$');
// The lift spoken of again after its removal: another one («وركب واحد عند المدخل»), its place («وغير مكانه»), or it wished for or put back
// («وابغاه قدام», «وأعد إضافته», «الأفضل يكون عند المدخل»). What names another thing («وركب درج واحد») is not of the lift (fourth look, 2026-12-30).
const PUT_VERB='[اتن]?(?:ضيف|ضف|حط|ركب|رجع|ارجع|عيد|سو|ضع|عمل|بن)(?:ي|وا|و|ون)?', TREATS='رجع|رد|عيد|كبر|صغر|وسع|ضيق|طول|قصر|عرض|عمق|زود|بدل|ستبدل|غير|عدل|حول|حرك|قرب|بعد|زحزح|قلب|عكس|لف|دور|سو|صلح|جدد|حسن', BY_CHOICE='(?:(?:(?:ال)?(?:افضل|احسن|انسب|اولى)|بعدين|بس|لكن|المفروض|يا\\s*ليت|ياليت|اقترح|اتمنى|ودي|ثم)\\s+(?:ان(?:ه)?\\s+)?){0,3}';
const AGAIN=new RegExp('^(?:و|ف)?'+BY_CHOICE+'(?:'+PUT_VERB+'\\s+(?:لي\\s+|لنا\\s+)?(?:مصعد|واحدا?|غيره|ثاني|بداله|بدله|اخر|جديد)(?![ء-ي])|(?:[اتن]?(?:'+TREATS+')(?:ي|و|وا)?|خل(?:ي|و|وا)?|اجعل(?:ي|و|وا)?)ه(?![ء-ي])|(?:غير|بدل|عدل|حول|نقل|انقل|اختر|شوف)(?:ي|وا|و)?\\s+(?:لي\\s+)?(?:مكان|موقع|محل)ه(?![ء-ي])|'+
  '(?:(?:ال)?(?:افضل|احسن|انسب|مفروض)\\s+'+AT_A_PLACE+'$)|(?:[اتن]?(?:عد|عيد)(?:ي|وا|و)?|ارجع)\\s+(?:اضاف|تركيب|وضع|بنا|رسم)[ء-ي]{0,2}ه(?![ء-ي])|(?:ا?ن?بغ[يىا]|ا?ن?بي|ا?ن?ريد)ه(?![ء-ي])|(?:يكون|نقله|وضعه|مكانه|موقعه|محله)\\s+'+AT_A_PLACE+'$)');
const spokenAgain=t=>AGAIN.test(t)&&!ANY_THING.test(t.replace(new RegExp(AT_A_PLACE,'g'),' ').replace(/مصعد/g,' '));
const A_REASON=new RegExp('^(?:'+REASON_WORDS+')(?![ء-ي])');
// Its words without the places in them and without the lift, and whether they give the lift a place. «لأنه عند المدخل» says why it goes; «ما أبغاه عند المدخل» too.
const noPlace=t=>t.replace(new RegExp(AT_A_PLACE,'g'),place=>/^لل/.test(place)?' ~ ':' @ ').replace(new RegExp('(?:ال)?'+A_LIFT,'g'),' ');
const GIVEN_A_PLACE=t=>{
  if(TAKES_ONE.test(t)||/(?<![ء-ي])[وف]?(?:ما|لا|مو|مب|مش|ليس)\s/.test(t)) return false;
  const lift=new RegExp('(?:ال)?'+A_LIFT+'\\s+(?:\\S+\\s+){0,2}?'+AT_A_PLACE).test(t), bare=noPlace(t), why=A_REASON.test(t);
  if(/(?<![ء-ي])(?:[اتن]?(?:عد|عيد)|غير|بدل|عدل|حول|اختر|شوف)(?:ي|وا|و)?\s+(?:لي\s+|لنا\s+)?(?:مكان|موقع|محل)ه(?![ء-ي])\s*(?:[@~]|$)/.test(bare)) return true;
  // «شوف له مكان ثاني»
  if(/(?<![ء-ي])[وف]?(?:شوف|اختر|اختار|دور|حدد|لاق|لق|ابحث)(?:ي|وا|و)?\s+(?:له|عن)\s+(?:مكان|موقع|محل)(?![ء-ي])/.test(t)) return true;
  if(!/[@~]/.test(bare)||ANY_THING.test(bare.replace(/(?<![ء-ي])[وف]?(?:باب|مدخل)ه(?![ء-ي])/g,' '))) return false;
  return lift&&/^(?:و|ف)?(?:(?:[اتن]?(?:حط|ضع|ركب|ضيف|ضف|سو|عمل|رجع|نقل|خل)|انقل)(?:ي|وا|و|ون)?|ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|ودي|ودنا|لازم|يكون|خل|اجعل|(?:ال)?مصعد)(?![ء-ي])/.test(t)
    ||/(?<![ء-ي])[وف]?[اتني]?(?:ا?ن)?(?:(?:حطو?|ضعو?|ركبو?|عيدو?|خلي?و?|اجعلو?|سوو?)ه\s+(?:\S+\s+){0,2}?@|(?:نقلو?|رجعو?|حركو?|حولو?|قربو?)ه\s+(?:\S+\s+){0,2}?[@~])/.test(bare)
    ||!why&&/^(?:[وف]?(?:خل(?:ي|و|وا)?|اجعل(?:ي|و|وا)?|لازم|(?:ال)?(?:مفروض|صح|صحيح|افضل|احسن|انسب))\s+)*[وف]?(?:مكان|موقع|محل|باب|مدخل)ه\s+(?:(?:يكون|يصير)\s+)?@\s*(?:احسن|افضل|انسب|اولى)?\s*$/.test(bare)
    ||/(?<![ء-ي])[وف]?(?:يكون|يصير|لازم|(?:ال)?(?:مفروض|صح|صحيح|افضل|احسن|انسب|اولى|مناسب)|(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد)ه)\s+(?:(?:يكون|يصير|انه|ان)\s+)*@/.test(bare)
    ||/@\s*(?:احسن|افضل|انسب|اولى)(?![ء-ي])/.test(bare);
};
const ONLY_COURT=/^(?:و|ف)?(?:(?:كذلك|ايضا|كمان|حتى)\s+)?(?:ال)?(?:فناء|حوش|باحه)(?:\s+(?:ال)?داخلي(?:ه)?)?(?:\s+(?:كذلك|ايضا|كمان|برضو|برضه|معه|كله))?$/;
const BOTH_GO=/^(.+?)\s+(?:(?:غير|مو|مب|موب|مش)\s+(?:مطلوبين|ضروريين|لازمين|مهمين)|(?:ما|لا)\s*(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|ا?ن?حتاج)(?:هم|هما)|(?:احذف|شيل|الغ)(?:هم|هما|وهم))$/;
const THE_COURT='(?:فناء|حوش|باحه)(?:\\s+(?:ال)?داخلي(?:ه)?)?', PLAIN_LEAD='^(?:و|ف)?(?:(?:بس|لكن|بعدين|كذلك|ايضا|كمان|ممكن|لو\\s+سمحت|مكانه|بداله|بدله)\\s+)*';
const GOES_WITH_IT=new RegExp('^(?:و|ف)?(?:مع|ومع)\\s+ال'+THE_COURT+'(?:\\s+(?:كذلك|ايضا|كمان|كله|برضو|برضه))?$|^(?:و|ف)?(?:[اتن]?(?:حذف|شيل|لغي|زيل)(?:ي|وا|و)?|الغ(?:ي|وا|و)?|ازل)\\s+(?:معه|وياه|كذلك|ايضا|كمان)\\s+(?:ال)?'+THE_COURT+'$');
const WITH_COURT=/^(?:و|ف)?(?:ال)?(?:فناء|حوش|باحه)(?:\s+(?:ال)?داخلي(?:ه)?)?\s*:?\s*(?:نعم|مطلوب|ضروري|لازم|مهم|موجود|yes)$/;
const ADDS_COURT=new RegExp(PLAIN_LEAD+'(?:(?:[اتن]?(?:ضيف|ضف|حط|سو|عمل|ركب|زود|زد|بن|رسم|صمم)(?:ي|وا|و)?|ضع|اضافه|(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|ا?ن?حتاج)(?:ك|كم)?|ودي\\s+ب|ودنا\\s+ب|لازم|مع|فيه|فيها|[يت]كون\\s+(?:فيه|فيها|عندنا))\\s*)(?:(?:لي|لنا|له|لها|فيه|فيها|مكانه|بداله|بدله|في\\s+مكانه|عندنا)\\s+)*'+THE_COURT+'(?!\\s+(?:ال)?(?:عماره|مبنى|بنايه|بيت))(?=\\s|$)|'+PLAIN_LEAD+'(?:(?:[اتن]?(?:ضيف|ضف|حط|سو|عمل|ركب|زود|زد|رجع|بن|رسم|صمم)(?:ي|وا|و)?|ضع|اضافه|(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|ا?ن?حتاج)(?:ك|كم)?|ودي\\s+ب|ودنا\\s+ب|لازم|مطلوب|مع|فيه|فيها|(?:خل|اجعل)(?:ي|وا|و)?|[يت]كون)\\s*)(?:(?:لي|لنا|له|لها|فيه|فيها|مكانه|بداله|بدله|بدال\\s+(?:ال)?مصعد|بدل\\s+(?:ال)?مصعد|في\\s+مكانه|عندنا)\\s+)*'+THE_COURT+'(?:\\s+(?:صغير|كبير|واسع|وسطي|مفتوح|خاص|مشترك|جميل|حلو|مكانه|بداله|بدله|في\\s+(?:الوسط|النص|مكانه)|بالوسط|بالنص|لل(?:تهويه|اضاءه|عماره|شقق|سكان|انور|نور)[ء-ي ]*))*$|^(?:و|ف)?[اتن]?(?:ضيف|ضف|حط|رجع)(?:ي|وا|و)?\\s+(?:لي\\s+)?ال'+THE_COURT+'$');
const TAKES_COURT=new RegExp('^(?:و|ف)?(?:(?:[اتن]?(?:حذف|شيل|لغي|زيل)(?:ي|وا|و)?|الغ(?:ي|وا|و)?|ازل|حذف|الغاء|ازاله|بدون|بلا|بلاش|من\\s+(?:غير|دون)|(?:ما|لا|ولا)\\s*(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|ا?ن?حتاج|يوجد)?|مو\\s+لازم)\\s+(?:لي\\s+|اي\\s+)?(?:ال)?'+THE_COURT+'|(?:ال)?'+THE_COURT+'\\s*:?\\s*(?:'+NOT_NEEDED+'|لا(?![ء-ي])|(?:ما|لا)\\s*(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|ا?ن?حتاج)ه))','u'), AS_IT_IS=/(?:مثل|زي)\s+ما|كما\s+(?:هو|كان)|على\s+(?:حاله|وضعه)|مكانه$|(?<![ء-ي])زي\s+اول/;
const COURT_NO=new RegExp('^(?:و|ف)?(?:ال)?'+THE_COURT+'\\s*:?\\s*(?:'+NOT_NEEDED+'|لا)$');
const DO_NOT_DO=/^(?:و|ف)?(?:لا\s+ت|اياك|ممنوع)/;
/* What a written change says of the lift: 'off', 'on', 'both' or undefined. */
export function liftAsked(text) {
  const said=new Set(changeParts(text).map(p=>p.lift).filter(Boolean));
  return said.size>1?'both':[...said][0];
}
const NO_SIZE_SAID=/^(?:و|ف)?خل(?:ي|و|وا)?\s+(?:ال)?(?:مدخل|فناء|حوش|باحه|واجهه)\s+ا[ء-ي]{3,4}(?:\s+[ء-ي]+)?$|^(?:و|ف)?[اتن]?(?:كبر|صغر|وسع|ضيق|زود|طول|قصر|عرض|عدل|حسن|رتب|غير|بدل)(?:ي|وا|و)?\s+(?:لي\s+|لنا\s+)?(?:(?:مكان|موقع|شكل|مقاس|حجم)\s+)?(?:ال)?(?:مدخل|فناء|حوش|باحه|واجهه)(?!\S)[^\d]*$/;
// «ما له داعي للمصعد»: what is said of the lift is never only what something else is for.
const LIFT_NAMED=new RegExp('(?<![ء-ي])(?:و|ف|ب)?(?:ال|لل|ل)?'+A_LIFT+'(?![ء-ي])');
/* [{part, said, start, end}] of a written change, in order; `said` is the visitor's own words. */
export function changeParts(text) {
  const shown=String(text||'').replace(MARKS,''), t=plain(shown), out=[];
  let start=0;
  // `upto`: a courtesy word before the join is blank here («كل شي تمام بس …»), and is still part of what he said.
  const push=(end,upto=end)=>{
    const here=t.slice(start,end), its=(BESIDE_THEM.test(here)||OTHER_ENTRANCE.test(here))&&[ITS_SIDE,ITS_COURT].map(own=>here.match(own)).filter(found=>found&&!OTHER_ENTRANCE.test(found[0])&&/[ء-ي]/.test(here.replace(found[0],''))).sort((one,two)=>one.index-two.index)[0];
    if(its) {
      const from=start+its.index, to=from+its[0].length;
      for(const [a,b] of [[start,from],[from,to],[to,end]]) { start=a+t.slice(a,b).match(/^(?:[^ء-يa-z\d]|\d{1,2}\s*[-–.)]|(?:بس|لكن)\s)*/)[0].length; if(start<b) push(b); }
      return;
    }
    const raw=t.slice(start,end).replace(/(?:\s*[–—/+(\[-]|\s\d{1,2}-)+\s*$/,''), lead=raw.match(/^[\s"'«»“”•*–—-]*(?:\d{1,2}\s*[-.)]\s*(?=[ء-ي]))?(?:(?:كذلك|كمان|ايضا|برضو|برضه|(?:و|ف)?(?:بس|لكن|فقط))\s+(?=[ء-ي]))?/)[0].length, body=raw.slice(lead).replace(/["'«»“”\s]+$/,'');
    if(/[\p{L}\d]/u.test(body)) out.push({t:body,full:normalize(shown.slice(start,upto)).trim(),start:start+lead,end:start+lead+body.length,said:shown.slice(start+lead,start+lead+body.length)});
  };
  for(const cut of t.matchAll(SEPARATOR)) { push(cut.index,cut.index+cut[0].match(/^\s*/)[0].length); start=cut.index+cut[0].length; }
  push(t.length);
  let purpose=false;
  // «الفناء جميل، كبّره إلى 5 × 5»: praised, and then changed.
  const changed=next=>Boolean(next)&&!ANY_THING.test(next.t)&&(RESIZED.test(next.t)||COURT_SIZE.test(next.t));
  for(const p of out) {
    // «احذف المصعد والفناء حلو»: what he only praises is no wish, and no part of the order before it.
    const ahead=out[out.indexOf(p)-1], fine=Boolean(ahead)&&/^\s*(?:و|[،,؛;+•–—-]\s*(?:و\s*)?)$/.test(t.slice(ahead.end,p.start))&&PRAISE.test(p.t)&&!ORDERS.test(p.t), reads=!fine&&EDIT_READ.test(p.t);
    p.reads=reads; p.elsewhere=OTHER_ENTRANCE.test(p.t)||BESIDE_THEM.test(p.t);
    p.part=OTHER_ENTRANCE.test(p.t)?'ask':ALREADY.test(p.t)||IN_EVERY.test(p.t)||IN_NONE.test(p.t)||!reads&&(OPENING.test(p.t)||(PRAISE.test(p.full)||PRAISE.test(p.t))&&!ORDERS.test(p.full))?'manner':KEEP.test(p.t)||KEPT_THING.test(p.t)||!reads&&!/\d/.test(p.t)&&SAID_TO_STAY.test(p.t)?'keep':!reads&&LEFT_ALONE.test(p.t)?(/حذف|شيل|لغي|زيل|الغاء|ازاله/.test(p.t)?'manner':'keep'):
      A_REASON.test(p.t)?'manner':
      reads?(new RegExp(word('(?:ال)?(?:'+COLOUR+')')).test(p.t)||(STATES_NUMBER.test(p.t)&&!COURT.test(p.t)&&!/شارع/.test(p.t))||PLACES_ROOMS.test(p.t.replace(NO_ROOF,' '))&&!UNWANTED_THERE.test(p.t)?'ask':'read'):
      BARE_VERB.test(p.t)||EDIT_MANNER.test(p.t)?'manner':/^[\d\s×x*.متر]+$/.test(p.t)?'read':
      PURPOSE.test(p.t)&&!LIFT_NAMED.test(p.t)&&!ASKS.test(p.t.replace(PURPOSE_WORDS,' '))?'manner':ASKS.test(p.t)?'ask':purpose?'manner':'unknown';
    if(p.part==='ask'&&!reads&&onlySpokenOf(p.t)) p.part='left';
    p.lift=liftOrder(p.t,out[out.indexOf(p)-1],t.slice(out[out.indexOf(p)-1]?.end??0,p.start));
    // «شيل المصعد وحطه عند المدخل»: taken from its place to another, not taken away. No move is drawn here, and he is told so.
    // A reason between the two does not part them: «شيل المصعد لأن مكانه غلط وحطه عند المدخل».
    let at=out.indexOf(p)-1; while(at>0&&['manner','unknown'].includes(out[at].part)&&!out[at].lift&&!out[at].court) at--;
    const from=out[at];
    if(p.lift==='off'&&MOVED.test(p.t)) { p.lift=undefined; p.part='ask'; }
    else if(from?.lift==='off'&&!A_REASON.test(p.t)&&(MOVES_IT.test(p.t)||GOES_THERE.test(p.t)||spokenAgain(p.t))) { from.lift=undefined; from.part='ask'; from.court=undefined; p.lift=undefined; p.part='ask'; }
    if(p.lift&&['ask','left','unknown'].includes(p.part)) p.part='read';
    // «ولا تلمس الدرج والمصعد», «مع الحفاظ على الغرف والممرات»: the second is kept with the first.
    const kept=out[out.indexOf(p)-1];
    if(!reads&&kept?.part==='keep'&&/^ال[ء-ي]+$/.test(p.t)&&/\sال[ء-ي]+$/.test(kept.t)&&!new RegExp('\\s(?:'+STAYS+')$').test(kept.t)) p.part='keep';
    if(p.part==='keep') p.thing=p.t.match(KEPT_THING)?.[1]??p.t.match(CORE_KEPT)?.[1];
    // «الفناء صغير، كبّره إلى 5 × 5 م», «كبّر الفناء، أبغاه 5×6»: the size said of the court just named is the court's.
    const last=out[out.indexOf(p)-1];
    if(['ask','unknown'].includes(p.part)&&!reads&&last?.court&&!ANY_THING.test(p.t)) {
      if(p.part==='ask'&&COURT_SIZE.test(p.t)) { p.part='read'; p.court=true; }
      else if(RESIZED.test(p.t)||p.part==='unknown'&&WHY_IT_GOES.test(p.t)) { p.part='manner'; p.court=true; }
    }
    if(COURT.test(p.t)&&(!fine||changed(out[out.indexOf(p)+1]))&&!p.elsewhere&&['read','manner','keep'].includes(p.part)) p.court=true;
    // «والدرج والمصعد مكانهم», «والدرج والمصعد في الوسط»: the first is said with the second.
    const first=out[out.indexOf(p)-1];
    if(['ask','left'].includes(first?.part)&&CORE_THING.test(first.t)&&(p.thing||(p.part==='manner'&&ALREADY.test(p.t)))) { first.part=p.part; if(p.thing) first.thing=first.t; }
    purpose=p.part==='manner'||p.part==='unknown'?purpose||PURPOSE.test(p.t):PURPOSE.test(p.t);
  }
  // «المصعد والفناء غير مطلوبين», «الفناء والمصعد ما نبيهم»: a plural answer is of both.
  for(let i=0;i+1<out.length;i++) {
    const [a,b]=[out[i],out[i+1]], both=b.t.match(BOTH_GO);
    if(!both||a.lift||a.start>=b.start||/[^\sو]/.test(t.slice(a.end,b.start))) continue;
    if(LIFT_ALONE.test(a.t)&&ONLY_COURT.test(both[1])) { a.lift='off'; a.part='read'; b.court=true; b.part='read'; }
    else if(ONLY_COURT.test(a.t)&&LIFT_ALONE.test(both[1])) { b.lift='off'; b.part='read'; a.court=true; a.part='read'; a.goes=true; }
  }
  // «احذف المصعد والفناء»: the court goes with it. «بدون مصعد وفناء» may ask for one: `unsure`.
  for(let i=0;i+1<out.length;i++) if(out[i].lift==='off'&&ONLY_COURT.test(out[i+1].t)&&!out[i+1].goes&&!/[.;؛!؟?\n]/.test(t.slice(out[i].end,out[i+1].start))) {
    const his=out[i+1]; his.part='read'; his.court=true;
    if(/(?<![ء-ي])ال/.test(his.t)&&(AN_ORDER.test(out[i].t)||TAKES_ONE.test(out[i].t))) his.goes=true; else his.unsure=true;
  }
  /* «شيل المصعد، ما عجبني مكانه، حطه عند المدخل», «شيل المصعد عشان ننقله للزاوية», «شيل المصعد ونبي مصعد عند المدخل»: a place given to the lift
     anywhere after its removal makes the whole a move, which is not drawn here. It is never carried out as a removal in silence (fifth look, 2026-12-30). */
  for(const from of out) if(from.lift==='off') {
    const next=out.slice(out.indexOf(from)+1), at=next.findIndex(p=>GIVEN_A_PLACE(p.t));
    if(at<0) continue;
    // «وضيف مخزن وحطه عند المدخل»: the place is the store's.
    if(next.slice(0,at).some(p=>ANY_THING.test(noPlace(p.t)))) { if(next[at].part==='read'&&!next[at].lift) next[at].part='ask'; continue; }
    from.lift=undefined; from.part='ask'; from.court=undefined; next[at].lift=undefined; next[at].part='ask'; next[at].court=undefined;
  }
  /* Beside the lift a court is added or taken away only where he plainly asks for it: «وأضف فناء», «مع فناء», «وفناء 4×5», «مع الفناء», «وشيل معه الفناء».
     «عشان نوسع الحوش», «وبلّط الحوش», «ورتّب الفناء» add none: a reason is let be, and a wish that is not carried out is named (sixth look, 2026-12-30). */
  // «المصعد: لا، الفناء: لا»: an answer for each.
  if(out.some(p=>p.lift)) for(const p of out) if(COURT_NO.test(p.t)&&!p.elsewhere) { p.goes=true; p.court=true; p.part='read'; }
  if(out.some(p=>p.lift==='off')) for(const p of out) if(COURT.test(p.t)&&!p.lift&&!p.goes&&!p.unsure&&!p.elsewhere&&!/\d/.test(p.t)&&['read','manner','keep','ask'].includes(p.part)) {
    if(GOES_WITH_IT.test(p.t)&&out.some(other=>other.lift==='off'&&other.start<p.start)) { p.goes=true; p.court=true; p.part='read'; }
    else if(p.part==='manner'||p.part==='keep') p.court=undefined;
    else if(AS_IT_IS.test(p.t)) { p.part='keep'; p.court=undefined; p.thing='الفناء'; }
    else if(!ONLY_COURT.test(p.t)&&!ADDS_COURT.test(p.t)&&!TAKES_COURT.test(p.t)&&!WITH_COURT.test(p.t)) { p.part='ask'; p.court=undefined; p.reads=false; }
  }
  // «احذف المصعد، الفناء تمام، خله 5×5»: the size is the court's. «… الفناء صغير، وسعه» gives none, and the note tells that the court stayed.
  if(out.some(p=>p.part==='read'&&!COURT.test(p.t))) out.forEach((p,i)=>{
    const its=out[i-1]; if(p.part!=='manner'||p.lift||!its||its.goes||its.elsewhere||!COURT.test(its.t)||!COURT_SIZE.test(p.t)||ANY_THING.test(p.t)) return;
    p.part='read'; p.court=true; if(its.part==='ask') its.part='manner';
  });
  // «وقسّم مكانه بين الشقتين»: what is to come in its place is not drawn, and is named.
  if(out.some(p=>p.lift==='off')) for(const p of out) if(['unknown','manner'].includes(p.part)&&!p.lift&&!A_REASON.test(p.t)&&/^(?:و|ف)?[ء-ي]+\s+(?:لي\s+|لنا\s+)?(?:مكان|مساحت|محل|حيز|موقع)ه(?![ء-ي])/.test(p.t)) p.part='ask';
  // «احذف المصعد وكبّر المدخل»: the lift goes, and what size the other takes he does not say. It is not done, so it is named as not done.
  if(out.some(p=>p.lift)&&!out.some(p=>p.court&&/\d/.test(p.t))) for(const p of out) if(p.part==='read'&&!p.lift&&NO_SIZE_SAID.test(p.t)&&!new RegExp(SIDES).test(p.t)) { p.part='ask'; p.court=undefined; p.reads=false; }
  return out;
}
/* The normalized text with the greetings, the reasons and what is to stay left out, so that no reader
   takes «لأن الشارع الغربي مزدحم» for a side asked for. */
export function changeWords(text) {
  let t=plain(String(text||'').replace(MARKS,''));
  for(const p of changeParts(text)) if(!['read','ask'].includes(p.part)&&!EDIT_MANNER.test(p.t)) t=t.slice(0,p.start)+' '.repeat(p.end-p.start)+t.slice(p.end);
  return t;
}
const quote=parts=>parts.map(p=>'«'+(/[([]/.test(p.said)?p.said:p.said.replace(/[)\]]\s*$/,''))+'»').join(' و');
// `spoken`: what was only spoken of too, for the answer where nothing at all can be changed.
export const asksBeyond=(text,spoken=false)=>quote(changeParts(text).filter(p=>p.part==='ask'||(spoken&&p.part==='left')));

/* A description with a change written after it, on a line of its own: his words, not one lost. The change is the later word, and the description's
   reader takes it so (local-apartment.mjs); a line under it is of the description again. A comma parts what he says of the lift from what follows:
   «احذف المصعد وكبّر المجلس» in a description was asked about as one thing said of the lift. */
const CHANGE_LINE='التعديل المطلوب: ';
export function withChange(brief,change) {
  const his=String(change||'').trim().replace(/[،,؛;]?\s*\n\s*/g,'، '), at=[...his].length===his.length?[...his].flatMap((c,i)=>c.replace(MARKS,'')?[i]:[]):null;
  let said=his;
  if(at) for(const p of changeParts(his).slice(0,-1).reverse()) if(p.lift&&!/^\s*[،,؛;.!؟?]/.test(his.slice(at[p.end]))) said=said.slice(0,at[p.end-1]+1)+'،'+said.slice(at[p.end-1]+1);
  if(!brief||!said) return brief||said;
  const lines=brief.split('\n'), line=lines.findIndex(line=>line.startsWith(CHANGE_LINE));
  if(line<0) lines.push(CHANGE_LINE+said); else lines[line]+='، '+said;
  return lines.join('\n');
}
// What a change that was made did not do, in his words: said beside the drawing (changeNote), and offered again.
export const leftUndone=text=>changeParts(text).filter(p=>['ask','left'].includes(p.part)).map(p=>p.said).join('، ');
// [the description, the change written after it or ''].
export function splitChange(brief) {
  const lines=String(brief||'').split('\n'), of=line=>line.startsWith(CHANGE_LINE);
  return [lines.filter(line=>!of(line)).join('\n'),lines.filter(of).map(line=>line.slice(CHANGE_LINE.length)).join('، ')];
}

/* What is said beside a change that was made: words not understood, and what moved though it was to stay. */
// The rooms of the storeys both drawings have: a roof added after the change is not a change to the rooms.
const roomsIn=(model,other)=>Object.entries(model?.floors||{}).filter(([key])=>other?.floors?.[key]).flatMap(([,floor])=>floor.rooms||[]);
const samePlace=(before,after,thing)=>{
  const at=(model,other)=>JSON.stringify(roomsIn(model,other).filter(room=>normalize(room.name).includes(thing)).map(room=>room.rect));
  return at(before,after)===at(after,before);
};
/* The normalized text without the parts that place something else beside the entrance, the street or the court, or that speak of
   another entrance: no side and no court is read from them. */
export function withoutElsewhere(words,text) {
  let t=words;
  for(const p of changeParts(text)) if(p.part==='ask'&&p.elsewhere) t=t.slice(0,p.start)+' '.repeat(p.end-p.start)+t.slice(p.end);
  return t;
}
// «المدخل من الجنوب، ما فيه فناء»: the side is made, and he is told how a court is asked for.
const NONE_HERE=/(?<![ء-ي])[وف]?(?:ما\s*في(?:ه|ها|ش)?|ليست?\s+في(?:ه|ها))\s+(?:اي\s+)?(?:ال)?(?:فناء|حوش|باحه)/;
// A removal that was not sure enough to be carried out («نحذف الفناء بكرة»), and one he refuses («شيل الفناء ممنوع»).
const NOT_TAKEN=/(?<![ء-ي])[وف]?(?:لا|ما|مو|مب|مش|ليس|بلاش|ممنوع|مرفوض|غير|لازم\s+ما|اياك|لن|لم)(?![ء-ي])(?=[^\n]*(?:حذف|شيل|لغي|زيل))|(?:حذف|شيل|لغي|زيل)[^\n]*(?:ممنوع|مرفوض|غير\s+مطلوب|ما\s*(?:نبي|ابي|له|ودي)|لا\s*(?:داعي|حاجه))/;
export const TAKES_IT=/(?<![ء-ي])[وف]?(?:[اتني](?:ن|ت)?(?:حذف|شيل|لغي|زيل)[ء-ي]*|شيل[ء-ي]*|الغ(?:ي|وا|و)?|ازل)(?![ء-ي])/;
// «ما فيه فناء، حطوا واحد»: the court asked for by «واحد» or by its pronoun.
export const ITS_OWN='(?<!(?<![ء-ي])[وف]?(?:ما|لا|مو|مب|مش)\\s*)(?<![ء-ي])(?:و|ف)?(?:انا\\s+)?(?:[اتن]?ا?(?:ضيف|ضف|حط|سو|زود|دخل|عمل|رسم)(?:ي|وا|و|ون|ين)?(?:ه|(?:\\s+(?:لنا|لي))?\\s+واحدا?)|طلبته|طلبناه|نسيت(?:وا?|م)?ه|ليش|ليه|لماذا|ناقص|(?:طالب|[ان]?بي|[ان]?بغ[يىا]|[ان]?ريد|ودي\\s+ب|[ان]?حتاج|محتاج(?:ين)?)ه|(?:[ان]?بي|[ان]?بغ[يىا]|[ان]?ريد)\\s+واحدا?)(?![ء-ي])';
const ASKS_IT=new RegExp('^(?:(?:و|ف)?(?:لو\\s+سمحت(?:وا|م)?|ممكن|ليتكم|بس|ياليت)\\s+)*'+ITS_OWN);
export function changeNote(text,before,after,ask=his=>'أضف فناء '+(his?his.join(' × ')+' م':'داخلي')) {
  // Drawn where there was none: the words that asked for it are done, not left out.
  const drawnNow=!before?.meta?.acs_apartment?.courtyard&&!!after?.meta?.acs_apartment?.courtyard;
  const parts=changeParts(text).filter(p=>!(drawnNow&&(p.part==='unknown'||p.part==='left'||p.part==='ask')&&!p.elsewhere&&ASKS_IT.test(p.t.trim())&&!new RegExp('(?<![ء-ي])(?:و|ف|ب|ل)?(?:ال|لل)?(?:'+THING+')(?![ء-ي])').test(p.t))), asked=parts.filter(p=>p.part==='ask'), partly=asked.filter(p=>p.reads&&!p.elsewhere), beyond=parts.filter(p=>p.part==='left'||p.part==='ask'&&!partly.includes(p)), unknown=parts.filter(p=>p.part==='unknown'&&!NO_WORD.test(p.t)&&!(before?.meta?.acs_apartment?.courtyard&&!after?.meta?.acs_apartment?.courtyard&&REMOVED_AGAIN.test(p.t))), kept=parts.filter(p=>p.part==='keep');
  const turned=before?.meta?.acs_apartment?.street_edge!==after?.meta?.acs_apartment?.street_edge;
  // A lift taken away is always told, with the way back, as a court is; and one asked for where it stands is said to be there.
  const bare=model=>Boolean(model?.meta?.acs_apartment?.no_lift), lift=parts.some(p=>p.lift&&p.part!=='manner'), swapped=bare(before)!==bare(after);
  const courtKept=JSON.stringify(before?.meta?.acs_apartment?.courtyard?.rect_m)===JSON.stringify(after?.meta?.acs_apartment?.courtyard?.rect_m);
  const why=turned?'جهة المدخل':swapped&&courtKept?'المصعد':'الفناء';
  const moved=kept.filter(p=>p.thing&&!samePlace(before,after,p.thing.replace(/^ال/,'').replace(/سلم/,'درج').replace(/لوبي/,'بهو')));
  // «المدخل من الشرق وكبّر الفناء شوي»: what was said of the court with no size in it is not dropped, whether the side moves or he
  // names the one this page had assumed.
  const courtOf=model=>model?.meta?.acs_apartment?.courtyard?.rect_m?.slice(2), court=courtOf(after);
  const courtLeft=court&&String(court)===String(courtOf(before))&&parts.some(p=>p.part!=='keep'&&!(p.part==='ask'&&p.elsewhere)&&COURT.test(p.t)&&!/\d\s*(?:متر|م)?\s*(?:[×x*]|في)\s*\d/.test(p.t));
  const ofCourt=p=>courtLeft&&p.part==='ask'&&!p.elsewhere&&NO_SIZE_SAID.test(p.t)&&COURT.test(p.t), notDone=beyond.filter(p=>!ofCourt(p));   // told with the court's own size
  const rooms=(model,other)=>JSON.stringify(roomsIn(model,other).map(room=>[room.id,room.rect]));
  const gone=!court&&courtOf(before);
  // What is taken away is always told, with the way back: a sentence read wrongly costs him one line.
  const liftLine=!lift&&!swapped?'':bare(after)?(swapped?'حذفنا المصعد من كل الأدوار، وذهبت مساحته إلى الشقتين.':'لا يوجد مصعد في هذا المبنى.')+' لإعادته اكتب «أضف مصعد».':
    (swapped?'أضفنا المصعد بجانب الدرج في كل الأدوار.':'في المبنى مصعد واحد بجانب الدرج.')+' لحذفه اكتب «احذف المصعد».';
  return [liftLine,gone?'حذفنا الفناء الداخلي.'+(ask(gone)?' لإعادته اكتب «'+ask(gone)+'».':''):'',
    moved.length?'تغيّر موضع '+moved.map(p=>p.thing).join(' و')+' مع '+why+'، فلا يبقى في مكانه في هذا التوزيع.':'',
    kept.some(p=>!p.thing)&&rooms(before,after)!==rooms(after,before)?'بقيت مقاسات المبنى وأدواره وشققه كما هي، وتغيّر توزيع الغرف مع '+why+'.':'',
    courtLeft?'بقي الفناء '+court.join(' × ')+' م. '+(parts.some(p=>COURT.test(p.t)&&TAKES_IT.test(p.t)&&!NOT_TAKEN.test(p.t))?'لحذفه اكتب «احذف الفناء».':'لتغييره اكتب مقاسه الصافي وحده.'):'',
    !court&&!courtOf(before)&&parts.some(p=>NONE_HERE.test(p.t))?'لا يوجد فناء في هذا المبنى.'+(ask()?' لإضافته اكتب «'+ask()+'».':''):'',
    notDone.length?'لا يشمل هذا التعديل: '+quote(notDone)+'، فلم نغيّر بسببه شيئًا.':'',
    partly.length?'نفّذنا من '+quote(partly)+' ما يخص جهة المدخل أو الفناء فقط.':'',
    asked.some(p=>!ofCourt(p))?'هذا التعديل للفناء الداخلي وجهة المدخل والمصعد فقط، ولغيرها اكتب وصفًا جديدًا.':'',
    unknown.length?'لم نفهم من كلامك: '+quote(unknown)+'، فلم نغيّر بسببه شيئًا.':''].filter(Boolean).join(' ');
}

// ── What the one box asks for ────────────────────────────────────────────────────────────────
// A change written where a building is described is a change to the building on screen (audit 2026-12-25):
// «خلّ المدخل من الجنوب» was read as a new building and refused as one this device does not draw.
const WANT='(?:(?:و|ف)?(?:ممكن|يمكن|يا\\s*ليت(?:ك)?|ليت(?:ك)?|لو|هل|اقدر|تقدر|تستطيع|بس|الحين|الان|المطلوب|مطلوب|المفروض|احتاج|محتاج|حاب|احب|ابي(?:ك|كم)?|ابغ[يىا](?:ك|كم)?|اريد(?:ك|كم)?|نبي(?:ك|كم)?|نبغ[يى]|نريد|ودي|ودنا|بغيت)[\\s،,:]+(?:ان(?:ك)?\\s+|من(?:ك|كم)\\s+)?){0,4}(?:و|ف)?';
const PART='(?:ال)?(?:مدخل|فناء|حوش|باحه|واجهه)';
const EDIT_OPENS=new RegExp('^'+WANT+'(?:(?:'+VERB+'|'+ACTION+')[\\s:،,]|(?:لا|ما)\\s+(?:تجعلي?|تخلي?|تحطي?|تضعي?)\\s)');
const PART_OPENS=new RegExp('^'+WANT+'(?:(?:بدون|بلا|من\\s+غير|من\\s+دون)\\s+(?:ال)?[ء-ي]|(?:(?:لا|ما)\\s+)?(?:(?:ابي|ابغ[يى]|اريد|نبي|نريد|ودي)\\s+(?:يكون\\s+)?'+PART+'|(?:يكون\\s+)?(?:ال(?:فناء|حوش|باحه)|(?:ال)?(?:مدخل|واجهه)))(?![ء-ي]))');
/* What this page draws from his words, or asks about, is never refused as a change (checkers, 27 December): «حط لي هنجر
   على أرض 50×70» and «ابي احول ارضي لعمارة» open like a change and are whole descriptions. No list of openings holds them
   all, so the words are a change only where they are surely of the building on screen: they name a part of it, or itself. */
const STORE='مستودع(?:ا|ات|ين)?|هنجر(?:ا|ين)?|هناجر|هنقر(?:ا|ين)?|هناقر|مصنع(?:ا|ين)?|مصانع|warehouse';
const BUILDING=STORE+'|عمار(?:ه|ات|تين)|عمائر|عماير|بناي(?:ه|ات)|مبنى|مبني|مباني|برج|ابراج|شقق\\s+(?:سكنيه|مفروشه|تمليك)|فيلا|فلل|فله|فيلتين|فلتين|بيت(?:ين)?(?!\\s+(?:ال)?(?:درج|سلم|شعر|نار|خلاء?))|بيوت|منزل|قصر|دوبلكس|شاليه(?:ات)?|مسجد|جامع|مدرسه|روضه|محطه|استراحه|فندق|مستشفى|مستوصف|عياده|مجمع|مول';
const HIS_OWN='(?:عمارت|بنايت|فيلت|فلت|بيت|منزل|مبنا|مبن)(?:ي|نا)', HIS_STORE='(?:مستودع|هنجر|هنقر|مصنع)(?:ي|نا)', HIS_LAND='(?:ارض|قطعت)(?:ي|نا)';
// The parts of a building and of its land.
const PIECE=THING.split('|').filter(w=>w!=='مستودع').join('|')
  +'|مخازن|مدخل|مداخل|مخرج|فناء|حوش|باحه|واجهه|شارع|مكتب|مكاتب|معرض|ورشه|ساحه|ساحات|رصيف|ارصفه|منطقه|مناطق|ممر|ممرات|ميزانين|سكن|مصلى|استقبال|استلام|تخزين|شحن|فرز|تحضير|تجهيز|تغليف|تبريد|تجميد|ثلاجه|ثلاجات|رفوف|ارفف|راكات|بركه|ملعب|جلسه|كافتيريا|فتحه';
const anyOf=source=>new RegExp('(?<![ء-ي])(?:و|ف)?(?:ب|ل|ك)?(?:ال|لل)?(?:'+source+')(?:ه|ها|هم)?(?![ء-ي])');
const without=(...left)=>PIECE.split('|').filter(w=>!left.includes(w)).join('|');
const STOREYS=['دور','ادوار','دورين','طابق','طابقين','طوابق'];
// These may be a building of their own: «حط لي مخزن 20×40», «ورشة نجارة 20×30», of 15 m and more on both sides.
const ALONE=['مخزن','مخازن','ورشه','معرض','محل','محلات','مكتب','مكاتب','سكن'];
const HAS_PIECE=anyOf(PIECE), ROOM=anyOf(without(...STOREYS)), ROOM_OF_IT=anyOf(without(...STOREYS,...ALONE)+'|ال(?:'+ALONE.join('|')+')');
const LONE=new RegExp('(?<![ء-ي])(?:و|ف)?(?:ب|ل)?(?:ال)?(?:'+ALONE.join('|')+')(?![ء-ي])','g');
const the=source=>'(?<![ء-ي])(?:و|ف)?(?:ب|ل|ع)?(?:ال|لل)(?:'+source+')(?![ء-ي])';
// «عمارة», «لعمارة», «بمستودع»: a building of his own words. «العمارة» and «عمارتي» are the one there is.
const A_BUILDING=new RegExp('(?<![ء-ي])(?:و|ف)?(?:ب|ل|ك)?(?:'+BUILDING+')(?![ء-ي])');
const THE_BUILDING=new RegExp(the(BUILDING)+'|(?<![ء-ي])(?:و|ف)?(?:ب|ل)?(?:'+HIS_OWN+'|'+HIS_STORE+')(?![ء-ي])');
// «ارضي» after «دور» is the ground floor.
const A_LAND=/(?<!(?:دور|طابق)\s+)(?<![ء-ي])(?:و|ف)?(?:ب|ل|ع)?(?:ارضي|ارضنا|قطعتي|قطعتنا|(?:ارض|قطعه)(?!\s+(?:ال(?!ى)[ء-ي]|عمارت|بنايت|مستودع[ين])))(?![ء-ي])/;
const A_STORE_IN_IT=new RegExp('(?<![ء-ي])(?:'+ALONE.join('|')+')(?![ء-ي])[^،,؛;\\n]*(?:'+THE_BUILDING.source+')');
const WAY_IN=anyOf('مدخل|فناء|حوش|باحه|واجهه');
// «حط لي ورشة» may be a room of this building or a building of its own; «كبّر الورشة» is a room there is.
const PUT='^[\\s،,.:؛!؟?-]*'+WANT+'(?:[اتن]?حط(?:ي|وا)?|[اتن]?ضع|[اتن]?سو(?:ي|وا)?|[اتن]عمل|ارسم|اجعل|خل(?:ي|وا)?)\\s+';
const PUTS_ONE=new RegExp(PUT+'(?:(?:لي|لنا)\\s+)?(?:(?:ب|في\\s+|على\\s+)(?:ال)?ارض(?:ي|نا)?\\s+)?(?:'+ALONE.join('|')+')(?![ء-ي])|'+PUT+'(?:لي|لنا)\\s+(?<the>ال(?:'+BUILDING+')(?![ء-ي]))');
const NUMBER='\\s*(\\d+(?:\\.\\d+)?)\\s*(?:متر|مترا|م|m)?\\s*';
const SIDES_SAID=new RegExp('(\\d+(?:\\.\\d+)?)\\s*(?:متر|مترا|م|m)?\\s*(?:[x×*]|في)\\s*(\\d+(?:\\.\\d+)?)|(?<![ء-ي])ب?(?:عرض|طول|عمق)(?:ه|ها)?(?:\\s+(?:ال)?[ء-ي]+)?'+NUMBER+'[،,]?\\s*و\\s*ب?(?:عمق|عرض|طول)(?:ه|ها)?'+NUMBER,'g');
const OWNER=new RegExp('(?<the>'+the(BUILDING+'|ارض|قطعه')+'|(?<![ء-ي])(?:و|ف)?(?:ب|ل)?(?:'+HIS_OWN+'|'+HIS_STORE+'|'+HIS_LAND+')(?![ء-ي]))|(?<![ء-ي])(?:و|ف)?(?:ب|ل|ك)?(?:'+BUILDING+'|ارض|قطعه)(?![ء-ي])','g');
// A size of the whole: both sides 8 m or more, and said of the building or the land named last before it.
// «كبر المجلس في العمارة إلى 10×12» is the room's: a part stands before «العمارة», or between it and the size.
const sides=t=>[...t.matchAll(SIDES_SAID)].map(m=>({m,least:Math.min(+(m[1]??m[3]),+(m[2]??m[4]))}));
const sizeOfWhole=t=>sides(t).some(({m,least})=>{
  const before=t.slice(0,m.index), owner=[...before.matchAll(OWNER)].pop()||[...m[0].matchAll(OWNER)].map(o=>Object.assign(o,{index:m.index+o.index})).pop();
  if(!owner||least<8||ROOM.test(t.slice(owner.index+owner[0].length,Math.max(m.index,owner.index+owner[0].length)))) return false;
  return !owner.groups.the||!HAS_PIECE.test(t.slice(0,owner.index).split(/[،,؛;\n]|\.(?!\d)/).pop());});
/* 'sure'  surely of the building on screen: a part of it, or the building itself
   'maybe' of the building there is or its land, with a size of the whole («كبّر العمارة إلى 25×30»): drawn or asked about
           where this page can, and answered as a change only where it cannot
   ''      a description: his words name a building, a land or a kind of their own
   `building` is the one on screen: when this device drew it, words that name no other building are about it, and are
   answered with what can be changed, never with «لم تذكر نوع المبنى». */
const isClosed=text=>closedHits(String(text||'').toLowerCase()).length>0;
// A kind of building of his own words: «حط لي مطعم دورين»; «أضف مكتبًا» is a room of the building there is.
const namesKind=t=>!['apartment',null].includes(namedType(t.replace(LONE,' ').replace(new RegExp(THE_BUILDING,'g'),' ')));
// «حط لي مخزن 40×60 فيه استلام وشحن»: a store of 15 m and more on both sides, with what is in it. Beside or inside a
// room there is («جنب المطبخ», «في الدور الأرضي») it is a part of this building.
const PUT_IN='^[\\s،,.:؛!؟?-]*'+WANT+'(?:'+VERB+'|'+ACTION+'|[اتن]?حط(?:ي|وا)?|ضع|سو(?:ي|وا)?|اعمل|ارسم|اجعل|خل(?:ي|وا)?)\\s+(?:(?:لي|لنا)\\s+)?', A_STORE=new RegExp(PUT_IN+'(?:'+ALONE.join('|')+')(?![ء-ي])'), PUTS=new RegExp(PUT_IN+'(?<what>[ء-ي]+)');
const PLACED=new RegExp('(?<![ء-ي])(?:جنب|بجنب|بجانب|بجوار|جوار|عند|قدام|امام|خلف|ورا|وراء|تحت|فوق|قرب|بين|داخل|في|يمين|يسار)\\s+(?:ال|لل)?(?:'+PIECE+')(?![ء-ي])');
// «غيّر المبنى إلى مخزن 40×60 فيه استلام», «حوّل الأرض إلى نادي رياضي»: another building in the place of this one, not a
// part, a colour or a side of it.
const TURNS=new RegExp('^[\\s،,.:؛!؟?-]*'+WANT+'(?:[اتن]?(?:غير|حول|بدل|قلب)(?:ي|وا)?|تغيير|تحويل|تبديل)\\s+(?:(?:نشاط|استخدام)\\s+)?(?:ال(?:'+BUILDING+'|ارض|قطعه|تصميم|مشروع|مخطط)|'+HIS_OWN+'|'+HIS_STORE+'|'+HIS_LAND
  +')\\s+(?:الى\\s+|ل(?=[ء-ي]))(?!(?:ال|ل)?(?:'+without(...ALONE)+'|'+COLOUR+'|لون|شكل|طراز|نمط|ستايل|مقاس|مساحه|حجم|جهه|ناحيه|شمال|جنوب|شرق|غرب)(?:ي|يه|ه|ها)?(?![ء-ي]))[ء-ي]');
/* One thing wished for or ruled out over an apartment building this device drew, with no building, land, count of storeys or flats in it:
   «ابي مسبح على السطح», «نبي غرفة سواق», «بلاش مصعد», «أضف مطعم في الدور الأرضي» (second visitor check, 2026-12-29). «ابي غرفتين وصالة
   ومطبخ» is a home of its own. */
const A_WISH=/^(?:و|ف)?(?:ا?ن?بي|ا?ن?بغ[يىا]|ا?ن?ريد|ا?ن?حتاج|ودي|ودنا|مطلوب|محتاج(?:ين)?)\s/, ON_IT=/(?<![ء-ي])(?:(?:(?:ب|ل)?ال|لل)(?:دور|طابق)\s+(?:ال)?(?:ارضي|اول|ثاني|ثالث|رابع|خامس|اخير|علوي)|(?:ب|ل|لل)?الارضي|(?:ال)?سطح|فوق|تحت)(?![ء-ي])(?!\s+(?:فقط|بس)(?![ء-ي]))/;
const PART_OF_ONE=new RegExp(word('مسبح|مسابح|غرف[هة]?|غرفتين|غرف|ملحق|مواقف|موقف|كراج|كراجات|حديقه|بلكونه|بلكونات|شرفه|شرفات|تراس|جلسه|مظله|مخزن|مستودع|مطبخ|مطابخ|حمام|حمامات|صاله|صالات|مجلس|مجالس|درج|سلم|مصلى|بدروم|قبو|سرداب|مغسله|روف|غسيل|ديوانيه|مدخل|مداخل|لوبي|استقبال|نافوره|شباك|شبابيك|نوافذ|ابواب'));
function oneThing(text,building) {
  if(!building?.meta?.acs_apartment) return false;
  const t=plain(text).trim(), lift=liftAsked(text), kind=namedType(text);
  if(OWN_PROGRAM.test(t)||A_BUILDING.test(t)||A_LAND.test(t)||sizeOfWhole(t)||isClosed(text)) return false;
  if(changeParts(text).length>1) return false;
  if(lift) return ['apartment',null].includes(kind);
  // «ابي مطعم دور أرضي» over the ready sample is his own building, not a change to the sample; «أضف …» and «احذف المصعد» are of what is drawn.
  if(building.meta.acs_apartment.source==='synthetic_sample'&&!EDIT_OPENS.test(t+' ')) return false;
  if(/(?<![ء-ي])(?:ال)?مغسل(?:ه|ات|تي)\s+(?:ال)?(?:سيارات|ملابس|سجاد)/.test(t)) return false;
  if(/(?<![ء-ي])(?:ال)?(?:صال(?:ه|ات)|قاع(?:ه|ات))\s+(?:ال)?(?:افراح|مناسبات|احتفالات|رياض\S*|العاب|بلياردو|عرض|معارض)/.test(t)) return false;
  if(ON_IT.test(t)&&(EDIT_OPENS.test(t+' ')||A_WISH.test(t))) return true;
  return A_WISH.test(t)&&['apartment',null].includes(kind)&&PART_OF_ONE.test(t);
}
export function changeOf(text,building=null) {
  if(oneThing(text,building)) return 'sure';
  if(!opensAsChange(text,building)) return '';
  const t=plain(text), least=Math.max(0,...sides(t).map(s=>s.least)), put=t.match(PUTS_ONE);
  const other=namesKind(t)||isClosed(text);
  if(put?.groups.the||A_BUILDING.test(t)||(A_LAND.test(t)&&(other||least>=8||!WAY_IN.test(t)))) return '';
  if(TURNS.test(t)) return 'maybe';
  if(least>=15&&!THE_BUILDING.test(t)) {
    if(A_STORE.test(t)) return PLACED.test(t)?'sure':'maybe';
    // «سوبر ماركت 20×30 مع مواقف»: a kind of its own, on a list or on none, at a building's size, whatever it says is in it.
    if(other||putsStrange(t)) return '';
  }
  if(sizeOfWhole(t)) return other&&!THE_BUILDING.test(t)?'':'maybe';
  // «حط لي مخزن فيه استلام وشحن»: what follows «فيه» is in it, not beside it.
  if(put&&!/\d/.test(t)&&!ROOM_OF_IT.test(t.split(/(?<![ء-ي])فيه(?:ا)?(?![ء-ي])/)[0])&&!THE_BUILDING.test(t)) return other?'':'maybe';
  if((other&&!THE_BUILDING.test(t)||least>=15?ROOM_OF_IT:ROOM).test(t)) return 'sure';
  // «غيّر المبنى إلى مخزن 40×60» is the whole; «مخزن 20×30 في العمارة» is a part of it.
  if(THE_BUILDING.test(t)) return other||(least>=8&&!(least>=15&&A_STORE_IN_IT.test(t)))?'maybe':'sure';
  // No room is named: «حط لي سوبر ماركت دورين» is of a kind no list holds, «أضف دورًا» and «عدّل التشطيب» are of this one.
  return other||least>=8?'':'maybe';
}
const OWN_PROGRAM=/(?<![ء-ي])(?:و|ب|ل)?(?:ال)?(?:ادوار|دورين|طوابق|طابقين|شقق|شقتين|شقه)(?![ء-ي])|(?<![ء-ي])ارض(?![ء-ي])|عماره(?![ء-ي])[^،.]*?\d+\s*(?:x|×|في|\*)\s*\d/;
const COUNTED=new RegExp('\\d|'+word('واحده?|غرفتين|ثلاث|ثلاثه|اربع|اربعه|خمس|خمسه|ست|سته|سبع|سبعه'));
const OF_THIS=new RegExp('^(?:(?:و|ف)?(?:'+VERB+'|'+ACTION+')|(?:و|ب|ل|لل|ف)?(?:ال(?:'+THING+')|(?!(?:'+PLACE+')$)(?:'+THING+')|(?:ال)?(?:مدخل|فناء|حوش|باحه|واجهه|نوم|'+COLOUR+'))(?:ه|ها)?|'+STAYS+'|(?:خلي?|اجعلي?|حطي?|ابي|ابغ[يى]|اريد|نبي)(?:ه|ها)|courtyard|atrium|entrance|change|make|move|add|remove|north|south|east|west)$');
function opensAsChange(text,building) {
  const t=plain(text).trim().replace(/^[\s،,.:؛!؟?-]+/,'');
  if(EDIT_OPENS.test(t+' ')) return true;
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
export const CHANGE_SCOPE='يغيّر هذا التعديل الفناء الداخلي أو جهة المدخل الرئيسي، أو يحذف المصعد أو يعيده. للأدوار أو الغرف أو المقاسات اكتب وصفًا جديدًا.';
// The simplified studio draws apartment buildings alone: it never asks for a warehouse it would then refuse.
export const NO_FLATS_NAMED='لم تذكر نوع المبنى. اكتبه مع مقاسه وعدد أدواره، مثل «عمارة سكنية 20 × 25 م من ثلاثة أدوار».';
// Words the page itself draws: a warehouse with no land and no use named is asked about.
export const NO_BUILDING_NAMED=NO_FLATS_NAMED.replace(/\.$/,' أو «مستودع على أرض 40 × 60 م بأرفف تخزين».');
// Over an apartment building this device drew, storeys, flats or a size with no kind («نبي أربعة أدوار») are about
// that building: he is told what changes here, never that he named no building.
export const overTheDrawn=(text,model)=>{
  const drawn=model?.meta?.acs_apartment;
  return drawn&&namesNoBuilding(text)&&statesProgram(text)?'على الشاشة عمارتك '+drawn.width_m+' × '+drawn.depth_m+' م. '+CHANGE_SCOPE.replace(/اكتب وصفًا جديدًا\.$/,
    'اكتب وصف العمارة كاملًا، مثل «عمارة سكنية '+drawn.width_m+' × '+drawn.depth_m+' م من أربعة أدوار».'):null;
};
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
const namesStrange=text=>unnamedWords(text).some(w=>!OF_THIS.test(w));
// The thing he puts in is on no list and is no part of a building: «حط سوبر ماركت», not «كبّر المكاتب» or «حط ساحة».
const putsStrange=t=>{const what=t.match(PUTS)?.groups.what||'';return !HAS_PIECE.test(what)&&namesStrange(what);};
const namesBuilding=text=>readBuildingType(text).score>0||closedHits(String(text||'').toLowerCase()).length>0;
// Storeys, flats or a size of his own: with no drawing of his on screen this is a description, whatever verb opens it.
const A_PROGRAM=/(?<![ء-ي])(?:و|ب|ل)?(?:ادوار|دورين|طوابق|طابقين|شقق|شقتين)(?![ء-ي])/;
export const statesProgram=text=>A_PROGRAM.test(plain(text))||sides(plain(text)).some(s=>s.least>=8);
/* The refusal of a change keeps the way to the designer where the words may be a building after all: a kind of its own
   («حط لي مطعم فيه مطبخ وصالة»), storeys or flats, a building's size, «حط لي …», or, when it is not surely a change, a
   word no list holds («أضف سوبر ماركت»). A kind that is closed during the trial is never sold. */
const FOR_HIM=new RegExp(PUT+'(?:لي|لنا)(?![ء-ي])');
// A storey, a flat or the building itself, wherever it is said: «أضف دور رابع», «حوّل الأرضي إلى محلات», «غرفة في كل شقة».
const STOREYS_OR_FLATS=new RegExp('(?<![ء-ي])(?:و|ف)?(?:ب|ل|ك)?(?:ال|لل)?(?:دورا?|ادوار|دورين|طابقا?|طوابق|طابقين|شقه|شقق|شقتين|ارضي|قبو|بدروم|بيسمنت|تسويه|ملحق|ميزانين|سطح|روف)(?:ه|ها)?(?![ء-ي])');
// «أضف محلات تحت», «حوّلها مكاتب», «كبّر مساحة البناء»: a use of the building, or the building, in other words.
const SHOPS=/(?<![ء-ي])(?:و|ف)?(?:ب|ل)?(?:ال|لل)?(?:محل|محلات|مكاتب|معارض)(?![ء-ي])|(?<![ء-ي])(?:و|ف)?(?:ب|ل|ع)?(?:ال|لل)بناء(?![ء-ي])/;
export const keepsDesigner=(text,sure=false)=>{
  const t=plain(text);
  return !isClosed(text)&&(namesKind(t)||SHOPS.test(t)||A_PROGRAM.test(t)||STOREYS_OR_FLATS.test(t)||THE_BUILDING.test(t)||FOR_HIM.test(t)||sides(t).some(s=>s.least>=15)||(sure?putsStrange(t):namesStrange(text)));
};
export const namesNoBuilding=text=>!namesBuilding(text)&&unnamedWords(text).length===0;

// Only a size-only edit can reuse the program of the warehouse on screen.
// Do not treat a new warehouse, a component, an import or an example as that program.
export function warehouseResize(text,building,hasProgram=true) {
  const wh=building?.meta?.acs_warehouse;
  if(!wh||wh.sample||building.meta.source!=='local-from-text')return null;
  const line=plain(text).trim().replace(/[.،,؛!؟]+$/,'');
  const edit=line.match(/^(?:كبر|وسع|صغر|عدل|غير|خل|خلي)\s+(?:ابعاد\s+|مقاس\s+)?(المستودع|مستودعي|الهنجر|الهنقر|المخزن|الارض|المبنى|ارض المستودع|مبنى المستودع)\s*(?:الى|الي|ل|:)?\s*(\d{1,4}(?:\.\d+)?)\s*(?:متر|م)?\s*(?:[×x*]|في)\s*(\d{1,4}(?:\.\d+)?)\s*(?:متر|م)?(?:[.،,؛]\s*المقاس (للارض|للمبنى))?(?:[.،,؛]\s*و?الارض\s*(\d{1,4}(?:\.\d+)?)\s*[×x*]\s*(\d{1,4}(?:\.\d+)?)\s*(?:متر|م)?)?$/);
  if(!edit)return null;
  const [,target,w,d,answer,landW,landD]=edit;
  const named=target.includes('ارض')?'plot':target.includes('مبنى')?'building':null;
  if(named&&answer)return null;
  let plot=wh.plot_source==='derived_from_building'?null:[building.site.w,building.site.d];
  let footprint=wh.building_source==='derived_from_plot'?null:wh.building_rect.slice(2);
  const owner=named||(answer?answer==='للارض'?'plot':'building':landW?'building':
    plot&&footprint?null:plot?'plot':'building');
  const ask=(message,missing,answers)=>{throw Object.assign(new Error(message),
    {code:'LOCAL_WAREHOUSE_UNSUPPORTED',question:true,missing:[missing],answers});};
  if(!hasProgram)ask('هذا المستودع مفتوح بلا وصفه الأصلي. اذكر وصف المستودع كاملًا مع الأقسام والأرصفة والمقاسات الجديدة حتى لا نستبدل تصميمك بمثال.','warehouse_program');
  if(!owner) ask('للمستودع أرض '+plot.join('×')+' م ومبنى '+footprint.join('×')+' م. هل '+w+'×'+d+' م قياس الأرض أم المبنى؟',
    'warehouse_resize_owner',['المقاس للأرض','المقاس للمبنى']);
  if(owner==='plot'&&landW)ask('اذكر مقاسًا واحدًا لأرض المستودع.','plot');
  if(owner==='plot')plot=[+w,+d];else footprint=[+w,+d];
  if(landW)plot=[+landW,+landD];
  return [plot&&'الأرض '+plot.join('×'),footprint&&'المبنى '+footprint.join('×')].filter(Boolean).join('، ');
}
