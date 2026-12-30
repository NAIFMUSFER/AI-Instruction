/* Everything a description says, in his own words (outside check of 29 Dec 2026, faults 1, 2 and 12).

   The page used to list only what a rule had turned into a number, so «ملحق», «محلات تحت» or
   «على كرسي متحرك» vanished with no word. Here every word of the text ends in one of three
   places: a part shown under a heading (its words are his, a negation included), a filler word
   that asks for nothing («أبي», «لو سمحت»), or ``unread``: what the page tells him it did not
   understand. The headings below only sort his words; they never change, count or decide
   anything, so a missing heading costs a line in ``unread``, never a silent loss. */
import { buildingPrograms } from '../generated/building-words.mjs';

const DIGITS = { '٠': 0, '١': 1, '٢': 2, '٣': 3, '٤': 4, '٥': 5, '٦': 6, '٧': 7, '٨': 8, '٩': 9 };
/** One spelling of a word: no marks, one alef, one yeh, one teh, Latin digits. */
export const norm = s => String(s).toLowerCase().replace(/[\u200b-\u200f\u061c\u2066-\u2069\ufeff]/gu, '')
  .replace(/[ً-ْٰـ]/gu, '').replace(/[أإآٱ]/gu, 'ا').replace(/ى/gu, 'ي').replace(/ة/gu, 'ه').replace(/[ؤ]/gu, 'و').replace(/ئ/gu, 'ي')
  // «تلات طوابق»، «تمان غرف»: a number as it is said, letter for letter the same length
  .replace(/(?<!\p{L})([وب]{0,2})ت(لات|مان)(?=(?:ه|يه|ي)?(?!\p{L}))/gu, (m, before, rest) => before + 'ث' + (rest === 'لات' ? 'لاث' : rest))
  .replace(/[٠-٩]/gu, d => DIGITS[d]).replace(/[۰-۹]/gu, d => String(d.charCodeAt(0) - 0x6f0));

const N = '(?:[0-9][0-9.,٫]*|واحده?|اثنين|اثنان|ثنتين|ثلاثه?|ثلاث|اربعه?|اربع|خمسه?|خمس|سته?|ست|سبعه?|سبع|ثماني?ه?|ثمان|تسعه?|تسع|عشره?|عشر|عشرين|ثلاثين)';
const FLOOR = '(?:دور|ادوار|طابق|طوابق|دورين|دوران|طابقين|طابقان)';
const FAMILY = '(?:والده|والدتي|الوالده|امي|ابوي|والدي|الوالد|الوالدين|جده|جدتي|جدي|الجده|الجد|زوجتي|زوجي|ولدي|بنتي)';
const CITY = 'الرياض|جده|مكه|المدينه المنوره|الدمام|الخبر|الظهران|الاحساء|الهفوف|الطايف|ابها|خميس مشيط|تبوك|بريده|القصيم|عنيزه|حايل|جازان|جيزان|نجران|الباحه|ينبع|الجبيل|القطيف|الخرج|عرعر|سكاكا|الجوف|الدرعيه|نيوم';
const escape = s => s.replace(/[.*+?^${}()|[\]\\]/gu, '\\$&');
const TYPES = [...new Set(buildingPrograms.flatMap(p => p.strong).map(norm))].sort((a, b) => b.length - a.length).map(escape).join('|');

/* [id, heading, words]: tried in this order at each word, so a longer or more particular name
   stands before the short one. A word may carry و، ف، ب، ل، ك and «ال» before it. The order of
   the list he reads is RANK's: the land first, as it changes the design most. */
const TOPICS = [
  ['access', 'سهولة الحركة', `(?:${FAMILY}\\s+(?:\\S+\\s+){0,2}?)?(?:كرسي\\s+متحرك|كراسي\\s+متحركه|ذوي\\s+(?:ال)?(?:اعاقه|احتياجات\\S*)(?:\\s+(?:ال)?خاصه)?|كبار\\s+(?:ال)?سن|معاق\\S*|مقعد\\S*\\s+(?:حركه|حركي\\S*))`],
  ['people', 'الأسرة', `${FAMILY}|عايله|عايلتي|اسره|اسرتي|(?:${N}\\s+)?(?:اولاد|بنات|اطفال|عيال|ولدين|بنتين|افراد)|(?:عيال|اولاد|بنات|اطفال|عايلت)(?:ي|نا)|ضيوف(?=\\s+كثير)`],
  ['budget', 'الميزانية', 'ميزانيه|ميزانيتي|تكلفه|تكلفته|بحدود\\s+\\S+\\s+(?:الف|مليون)|مليون|ملايين|الف\\s+ريال|ريال'],
  ['corner', 'موقع الأرض', 'زاويه|شارعين|ثلاث\\s+شوارع|ثلاثه\\s+شوارع|ثلاث\\s+واجهات|راس\\s+بلك|بلك'],
  ['setback', 'الارتدادات', 'ارتداد\\S*|نسبه\\s+(?:ال)?بناء'],
  ['street', 'الشارع والواجهة', 'شارع\\S*|واجهه|واجهات|واجهتها|واجهته|جهه\\s+(?:ال)?(?:شمال|جنوب|شرق|غرب)|مدخل\\s+(?:ال)?(?:شمال|جنوب|شرق|غرب)\\S*'],
  ['built', 'مساحة البناء', 'مساحه\\s+(?:ال)?(?:بناء|مبني|مباني)|مسطح\\S*(?!\\s+خضر|\\s+اخضر)(?:\\s+(?:ال)?بناء)?|مبناه|مبناها|بناها?(?=\\s+[0-9])'],
  ['yard', 'الحوش والحديقة', 'حوش|حديقه|حدايق|فناء|احواش|جلسه\\s+خارجيه|جلسات\\s+خارجيه|شواي\\S*|مشب|عشب|اشجار|نخل|نخيل|مزروع\\S*|مسطحات\\s+خضرا\\S*|مسطح\\s+اخضر|نجيل\\S*'],
  ['levels', 'الأدوار', `${FLOOR}(?:\\s+(?:ال)?(?:ارضي(?!(?<=(?:ين|ادوار|طوابق)\\s+ارضي)\\s+[\\d٠-٩]+(?:\\s*(?:متر|م(?![ء-ي]))|\\s*[x×*في]))|اول|ثاني|ثالث|رابع|خامس|اخير|علوي|سفلي|واحد|متكرر|سكني|تجاري))*(?:\\s+و(?:ال)?(?:اول|ثاني|ثالث|رابع|علوي|متكرر)(?![\\p{L}\\p{N}]))*|ارضي(?:\\s+و\\s*(?:ال)?(?:اول|ثاني|ثالث|رابع|علوي|متكرر|ميزانين)(?![\\p{L}\\p{N}]))+|(?<=ال)ارضي|(?:اول|ثاني|ثالث|رابع)(?=\\s*(?:$|و))|ميزانين|بيلوتي`],
  ['land', 'الأرض', '(?!ارض(?:ها|ه)\\s+(?:رخام|بورسلان|باركيه|سيراميك|خشب|حجر|موكيت|بلاط|جرانيت|مبلط\\S*|مفروش\\S*|نجيل))(?:ارض|ارضي|ارض(?:ها|ه))|قطعه\\s+(?:ال)?ارض|قطعه|موقع|مساحه\\s+(?:ال)?ارض'],
  ['annex', 'الملحق', 'ملحق|ملحقين|ملاحق|بيت\\s+(?:ال)?شعر|روف|غرفه\\s+(?:ب|في\\s+|علي\\s+)(?:ال)?سطح'],
  ['basement', 'القبو', 'قبو|قبوين|بدروم|سرداب|تسويه'],
  ['roof', 'السطح', 'سطح|سطوح'],
  ['flats', 'الشقق', 'شقق|شقه|شقتين|شقتان|وحدات|وحده\\s+سكنيه|وحدتين|ا[سص]تي?وديو(?:هات)?|استديو(?:هات)?|كومباوند|بلوكات'],
  ['shops', 'المحلات', 'محلات|محل|محلين|معارض|معرض|معرضين'],
  ['stair', 'الدرج', 'درج(?:\\s+(?:ال)?(?:داخلي|خارجي|صاله|رييسي|خدمه|حلزوني|مستقل|ثاني))?|درجين|سلم|سلالم'],
  ['lift', 'المصعد', 'مصعد(?:\\s+(?:طعام|بضايع|شحن|سيارات|خدمه))?|مصعدين|مصاعد|اسانسير|اصنصير|لفت'],
  ['bedrooms', 'غرف النوم', `غرف\\s+(?:ال)?نوم|غرفه\\s+(?:ال)?نوم|غرفتين\\s+(?:ال)?نوم|غرفتا\\s+(?:ال)?نوم|غرفتي\\s+(?:ال)?نوم|غرف\\s+(?:ال)?ماستر|غرفه\\s+(?:ال)?ماستر|ماستر|جناح(?!\\s+(?:ال)?اداري)\\S*|اجنحه|غرف\\s+(?:لل|ال)?(?:اولاد|بنات|اطفال|عيال)|غرفه\\s+(?:لل|ال)?(?:اولاد|بنات|اطفال|عيال)|نوم`],
  ['staff', 'العاملون', '(?:غرفه|غرف|سكن)\\s+(?:لل|ال)?(?:خادمه|خدامه|شغاله|عامله|عاملات|عمال|سايق|سواق|حارس|امام|موظفين|مربيه|خدم)|خادمه|خدامه|شغاله|عامله|سايق|سواق|حارس|سكن\\s+(?!و|[0-9]|(?:لي|لنا|خاص|عايلي|عايلتي|في|علي|من|مع|كل)(?:\\s|$))\\S+'],
  ['majlis', 'المجالس', 'مجلس|مجلسين|مجالس|ديوانيه|ديوان|استقبال'],
  ['dining', 'الطعام', 'مقلط|سفره|غرفه\\s+(?:ال)?(?:طعام|سفره)|صاله\\s+(?:ال)?طعام|طعام'],
  ['living', 'الصالة', 'صاله|صالات|صالتين|معيشه|غرفه\\s+(?:ال)?(?:معيشه|جلوس)|جلسه\\s+عايليه'],
  ['lobby', 'البهو', 'بهو|لوبي|ردهه'],
  ['kitchen', 'المطبخ', 'مطبخ|مطابخ|مطبخين|بانتري|غرفه\\s+(?:ال)?مون\\S*'],
  ['bath', 'الحمامات', 'حمام|حمامات|حمامين|دوره\\s+(?:ال)?مياه|دور(?:ات|تي)\\s+(?:ال)?مياه|دورتين\\s+(?:ال)?مياه|مغاسل|مغسله|غسيل|غرفه\\s+(?:ال)?غسيل'],
  ['pool', 'المسبح', 'مسبح|مسبحين|مسابح|شلال'],
  ['pitch', 'الملعب والترفيه', 'ملعب|ملاعب|العاب|سينما|نادي|جيم|غرفه\\s+(?:ال)?(?:العاب|سينما|رياضه)|رياضه'],
  ['fence', 'السور والبوابات', 'سور|سياج|اسوار|بوابه|بوابات|بوابتين'],
  ['parking', 'المواقف', 'موقف|مواقف|موقفين|كراج|كراجات|جراج|مظله\\s+سيار\\S*|مظلات|سيارات|سيارتين|سياره'],
  ['entrance', 'المداخل', '(?:مدخل|مداخل|مدخلين|دخول)(?:\\s+(?:ال)?(?:ضيوف|عايله|نساء|رجال|خدمه|خدم|مستقل|خارجي|رييسي))?|باب|ابواب'],
  ['docks', 'التحميل والاستلام', 'رصيف|ارصفه|رصيفين|تحميل|تفريغ|شحن|استلام|شاحنات|شاحنه|تريلا\\S*|كونتينر\\S*|حاويات'],
  ['racks', 'التخزين', 'رفوف|ارفف|راك|راكات|طبالي|طبليات|بالتات|تخزين|تبريد|تجميد|مبرد\\S*|رافعه|رافعات|رافعتين|فورك\\S*'],
  ['offices', 'المكاتب', 'مكتب|مكاتب|مكتبين|اداره|غرفه\\s+(?:ال)?اجتماعات|اجتماعات'],
  ['school', 'الفصول والمعامل', 'فصل|فصول|فصلين|معمل|معامل|مختبر\\S*|مكتبه|مصلي(?!ن)|ساحه\\s+(?:ال)?(?:طابور|العاب)'],
  ['people_n', 'السعة', `(?:يسع|تسع|يتسع|سعه|سعته|سعتها)|(?:${N}\\s+)(?:مصلي\\S*|مصليات|طالب|طلاب|ضيف|شخص|اشخاص|زبون|كرسي|سرير|موظف|موظفين|نزيل)`],
  ['prayer', 'المصلى', 'غرفه\\s+صلاه|مصلي|محراب|منبر|مناره|ماذنه|ميضاه|مواضي'],
  ['store', 'المستودعات والخدمات', 'مخزن|مخازن|مستودع\\s+(?:صغير|منزلي)|غرفه\\s+(?:ال)?(?:كهرباء|خزان\\S*|مضخات)|خزان\\S*|كهرباء|تكييف|مولد\\S*|بياره|صرف|عزل|طاقه\\s+شمسيه|كاميرات'],
  ['size', 'المساحة', 'مساح(?:ه|ته|تها|ات)|مقاس\\S*|ابعاد\\S*|(?:ب|و)?(?:عرض|طول|عمق)\\S*|[0-9][0-9.,٫]*\\s*(?:متر|م)?\\s*(?:×|\\*|x|في)\\s*[0-9]\\S*|[0-9][0-9.,٫]*\\s*(?:م2|م²|متر\\s+مربع|م\\s+مربع)'],
  ['height', 'الارتفاع', 'ارتفاع\\S*|سقف|اسقف'],
  ['privacy', 'الخصوصية', 'خصوصيه|فصل\\s+(?:ال)?(?:رجال|نساء|ضيوف)|عزل\\s+(?:ال)?(?:رجال|نساء)'],
  ['windows', 'الإضاءة والنوافذ', 'اضاءه|تهويه|نوافذ|نافذه|شباك|شبابيك|دريشه|درايش|زجاج|منور|بلكون\\S*|شرفه|شرفات|تراس'],
  ['style', 'الطابع', 'مودرن|حديث|حديثه|عصري|عصريه|كلاسيك\\S*|نجدي\\S*|حجازي\\S*|اندلسي\\S*|تراثي\\S*|نيوكلاسيك|فخم|فخمه|حلو|حلوه|جميل|جميله|مميز|مميزه|بسيط|بسيطه|اقتصادي\\S*|فاخر\\S*|راقي|راقيه|انيق|انيقه|مرتب|مرتبه|كشخه'],
  ['finish', 'المواد والتشطيب', 'حجر|رخام|باركيه|موكيت|بلاط|جرانيت|خشب\\S*|تشطيب\\S*|دهان\\S*|سيراميك|بورسلان|الوان|لون|كلادينج'],
  ['rooms', 'الغرف', `غرف|غرفه|غرفتين|غرفتان|غرفتا`],
  ['rent', 'الاستعمال', 'تاجير|ايجار|للايجار|استثمار\\S*|سكن\\s+خاص|للبيع|للسكن'],
  ['city', 'المكان', CITY + '|حي\\s+\\S+|مخطط\\s+[0-9]+'],
  ['type', 'نوع المبنى', `(?:${TYPES})(?:\\s+(?:ال)?(?:سكني\\S*|تجاري\\S*|شعبي|صناعي\\S*|ابتدايي\\S*|متوسط\\S*|ثانوي\\S*|جامع|صغير|صغيره|كبير|كبيره|جدا))*|بيت|بيوت|منزل|عماره|عمارتين|عمارات|عمارتنا|شاليهات|شاليهين|مزرعه|محطه|مخبز|مستودع|مستودعين|مبني|مباني|بنايه|بنايات|برج|ابراج|استراحه|شاليه|مول|مركز|مسجد|مدرسه|فندق|مصنع|ورشه`],
];
const RANK = ['type', 'city', 'land', 'corner', 'setback', 'street', 'access', 'people', 'levels', 'annex', 'basement', 'roof', 'built', 'size', 'area', 'height',
  'flats', 'shops', 'uses', 'bedrooms', 'rooms', 'majlis', 'dining', 'living', 'lobby', 'kitchen', 'bath', 'staff', 'offices', 'school', 'people_n', 'prayer',
  'docks', 'racks', 'store', 'stair', 'lift', 'entrance', 'privacy', 'windows', 'yard', 'pool', 'pitch', 'fence', 'parking', 'rent', 'budget', 'style', 'finish'];
const CLITIC = '(?:[وفبلك]{1,2}|(?:وب|ول|فب|فل))?(?:ال|لل|ل)?';
const MATCH = TOPICS.map(([id, label, words]) => ({ id, label, re: new RegExp(`^(?:${CLITIC})(?:${words})(?:ا|نا)?(?![\\p{L}\\p{N}])`, 'u') }));

/* How the words between two parts are shared out. */
/* How his lines are read, before any of the words in them (readLines): a line can be a heading over a list, an answer to
 * the name above it, or a line of its own. */
// a refusal that names nothing, so it stands over the list below it. «ما عندي مخطط» and «ما عندي فكرة» name something:
// they are talk, and what stands under them is what he wants.
const OBJECT = '(?:ه|ها|هم|هذا|هذي|هذه)?', WANTED = `(?:[انتي]?(?:بي|بغي|بغا|با|ريد|حتاج|حب|فضل|رغب)|ودي|ودنا|عايز(?:ين)?|عاوز(?:ين)?|محتاج(?:ين)?)${OBJECT}(?: (?:الي|في|عن|ب|ل))?`;
const LATELY = '(?: (?:ابدا?|مطلقا|تماما?|نهاييا?|اطلاقا|بتاتا|هالاشياء|(?:هذي|هذه) الاشياء|فيها|فيه|في الفيلا|بالفيلا|في البيت|بالبيت|في المشروع|بالمشروع|في المبني|بالمبني|هي|هو|التالي|التاليه|الاتي|الاتيه|هذي|هذه|هذا|ما يلي))*';
const LISTED = '^و?(?:(?:ملاحظه|تنبيه|مهم|(?:ال)?رجاء|ارجو|اخيرا|ايضا) )?(?:(?:ال)?(?:اشياء|امور|حاجات|عناصر|اضافات|قايمه)(?: (?:اللي|الي|التي))? |(?:اللي|الي|التي) )?';
const REFUSING_LINE = new RegExp(`${LISTED}(?:(?:ما|لا|مو|مب|مش) ?${WANTED}|(?:ما|لا) (?:يلزم(?:نا|ني)?|يوجد|توجد|حاجه (?:الي|ل)|ن?حط|تحطو(?:ن|ا)?|تحط|تضيفو(?:ن|ا)?|تضعو(?:ن|ا)?|تسوو(?:ن|ا)?)|بدون|بلا|من غير|من دون`
  + '|(?:(?:ال)?غير|مو|مب|مش|ليس) (?:ال)?(?:مطلوب|مرغوب|ضروري|لازم)(?:ه|ات)?|(?:ال)?(?:مرفوض|ممنوع|مستبعد|محذوف)(?:ه|ات)?|(?:ال)?ملغي(?:ه|ات)?|استبعاد|الغاء|(?:الغ|احذف|شيل|استبعد|كنسل|تجنب|انس)(?:و|وا|ي)?|ن(?:لغي|حذف|شيل|ستبعد|تجنب|كنسل)|رافض(?:ين)?|عدم (?:وضع|وجود|اضافه)|خاليه? من|ما (?:يكون )?(?:فيها|فيه)|(?:نستغني|استغنينا|استغنيت|(?:ال)?استغناء) عن'
  + `|(?:ما )?(?:له|لها|فيه|في) داعي|مال(?:ه|ها) داعي)${LATELY}$`, 'u');
// with a colon after it a refusing line may also hold these: «لا نرغب في هالإضافات:»، «عدم وضع:»، «الأشياء غير المرغوبة:»
const LIST_WORD = /^(?:و|ل|ب)?(?:ال|هال)?(?:اشياء|امور|حاجات|حاجه|عناصر|اضافات|اضافه|قايمه|غرف|اللي|الي|التي|ملاحظات|ملاحظه|تنبيه|مهم|ضروري|مرغوب|مطلوب|موجود|لازم|هذول|هذولي|ابد|ابدا|نهاييا?|اطلاقا|بتاتا|تماما?|وضع|عمل|ا?ن?رغب|رغبه|محتاج|محتاجين|داعي|تاليه|اتيه|ل|[ايت]?لزم|[نت]?(?:ضيف|سوي|حط|ضع|بي|ريد|حتاج)\S{0,3})(?:ه|ات)?$/u;
const refusingTitle = (t, a, b) => refused(t, a, b) && b - a <= 7 && t.slice(a, b).every((x, i) => NOT.test(x.w) || isFiller(x.w) || LIST_WORD.test(x.w) || (i && t[a + i - 1].w === 'لا'));
// «ما نبي إلا: …» wants what follows
const ONLY = /^و?(?:ما|لا|مو) .*(?:الا|غير|سوي|عدا)(?: (?:هذا|هذي|هذه|هالاشياء))?$/u;
const NO_PLAN = /^و?(?:ما ?(?:في |فيه )?(?:عندي|عندنا|لدي|لدينا|معي|في|فيه|سوينا|سويت|رسمنا)|ليس (?:لدي|لدينا|عندي|عندنا)|لا (?:يوجد|املك|نملك|عندي)|بدون) (?:اي )?(?:مخطط|مخططات|تصميم|رسم|رسمه|كروكي|فكره|تصور|ملاحظات|شروط)(?: (?:سابق|جاهز|مسبق|محدد|معين|اخري|عن|علي|في|من|التصميم|المخطط|الموضوع|البناء|الان|حاليا|قبل))*$/u;
// a heading that opens a list of its own
const NEW_LIST = /^و?(?:ال)?(?:احتياج|متطلب|طلب|مواصف|مكون|اساسي|تفاصيل|رغب|مهم|ضروري|اولوي|نحتاج|احتاج|مطلوب|غرف|ادوار)(?:ات|يات)?(?:نا|ي|كم)?(?: (?:في الفيلا|بالفيلا|في البيت|بالبيت|عندنا|هي|كالتالي|التاليه|الاساسيه))?$/u;
// a line that only answers the name above it: «المسبح⏎غير مطلوب⏎المصعد⏎نعم»; some of these can stand over a list too
const YES = /^(?:نعم|ok|okay|yes|اوك|ايوه|ايوا|ايه|اي|اكيد|تمام|طبعا|اوكي|موجوده?|مطلوبه?|ضروريه?|لازم|مهمه?|يوجد|يفضل|نبي|ابي|نريد|[نا](?:بي|بغي|بغا|ريد|حتاج)(?:ه|ها))(?= |$)/u;
const ANSWER = /^(?:نعم|ايوه|ايوا|ايه|اكيد|تمام|طبعا|لا|لا شكرا|لا (?:يوجد|توجد|نحتاج|نريد|نبي|يلزم|حاجه)ه?ا?|يوجد|(?:غير |مو |مب |مش )?(?:موجود|مطلوب|ضروري|لازم|مرغوب|مهم)ه?|ما (?:نبي|ابي|نبغي|ابغي|نبغا|ابغا|نحتاج|احتاج|يحتاج|يلزم)ه?ا?|مرفوضه?|ممنوعه?|بدون|[نا](?:بي|ريد|حتاج)(?:ه|ها)|كبيره?|صغيره?|وسطه?|متوسطه?|[0-9]+|[0-9]+ (?:في|×|x|\*) [0-9]+(?: متر| م)?)$/u;
const HANGS = new RegExp(`^(?:(?:ما|لا|مو|مب|مش) ?(?:[انتي]?(?:بي|بغي|بغا|با|ريد|حتاج|حب|فضل|رغب)|ودي|ودنا)|بدون|بلا)$`, 'u');
const TITLE = /^(?:ال)?(?:مطلوب|ضروري|مرغوب|مهم|لازم|موجود|يوجد|نبي|ابي|نريد|اريد)ه?$/u;
// an answer that can be nothing else: «ما نبي» can stand over a list, «ما نبيه» speaks of one thing
// «نعم»، «مطلوب»، «نبيه»: a yes to the thing just named, and not the start of another wish («أبي ٥ غرف»)
const AGREES = /^(?:نعم|ok|okay|yes|اوك|ايوه|ايوا|ايه|اكيد|تمام|طبعا|اوكي|موجوده?|مطلوبه?|ضروريه?|لازم|مهمه?|[نا](?:بي|بغي|بغا|ريد|حتاج)(?:ه|ها))(?= |$)/u;
const SURE_NO = /^(?:لا|لا (?:شكرا|ابدا|حاجه|داعي)|ما (?:يحتاج|له داعي|لها داعي)|كلا|لاا+|no|0|صفر|(?:ما|لا|مو) ?[انتي]?(?:بي|بغي|بغا|ريد|حتاج)(?:ه|ها))$/u, NONE = /^(?:0|صفر|no|(?:العدد|عدد) (?:0|صفر))$/u;
// «لا ما نبي»، «لا مو لازم»، «مافي داعي»، «خلاص ما نبيه»، «شيلوه»: a refusal and nothing else, however he puts it. Every
// word must be one of these: «لا لازم» can be a yes, «ما ابي شي معقد» speaks of the design.
const NO_WORD = '(?:(?:انس(?:و|ا)?|انسي)(?:ه|ها|هم|هما)|لاا*|ما|مو|موب|مب|مش|مهو|مهوب|ماهو|ماهي|ليس|غير|بدون|بلا|ابدا?|كلا|no|ما(?:في|فيه|فيها|له|لها|لهم|يحتاج|يلزم)|(?:ما)?(?:[انتي]?(?:بي|بغي|بغا|با|ريد|حتاج|فضل|رغب)|ودي|ودنا)(?:ه|ها|هم|هما|هن)?|(?:الغ|شيل|احذف|استبعد|كنسل)(?:و|ي)?(?:ه|ها|هم|هما)|مستغني(?:ن)?|ملغ(?:ي|يه|يين|اه)|(?:مستبعد|مرفوض|ممنوع|محذوف)(?:ه|ين|ات)?)';
const NO_MORE = '(?:في|فيه|فيها|فيهم|به|بها|بهم|عنه|عنها|عنهم|عنهما|ا?له|ا?لها|ا?لهم|لهما|داعي|حاجه|لزوم|لزمه|لازم(?:ه|ين)?|يلزم|ضروري(?:ه|ين|ات)?|مطلوب(?:ه|ين|ات)?|مهم(?:ه|ين)?|مرغوب(?:ه|ين)?|موجود(?:ه|ين|ات)?|يوجد|محتاج(?:ين)?(?:ه|ها|هم)?|تم|الغا[ءيؤو]?(?:ه|ها|هم)|والله|شكرا|مشكور(?:ين)?|يعطيك(?:م)?|العافيه|نهاييا?|تماما|مطلقا|حاليا|الحين|هالحين|الان|اكيد|طبعا|خلاص|بصراحه|صراحه|احنا|يا|ياخي|بالمره|كلش|كلهم|كلها|الاثنين|الثنين|هذا|هذي|هذه|هذول|هذولا|الاثنين|الثنين|جميعا)';
const ONLY_NO = new RegExp(`^(?=(?:.* )?(?:(?:لاا*|ما|مو|موب|مب|مش|مهو|مهوب|ماهو|ماهي|ليس|غير|بدون|بلا|ابدا?|كلا|no|ما(?:في|فيه|فيها|له|لها|يحتاج|يلزم|[انتي]?(?:بي|بغي|بغا|با|ريد|حتاج|فضل|رغب)(?:ه|ها|هم|هما|هن)?|ودي|ودنا))|(?:انس(?:و|ا)?|انسي)(?:ه|ها|هم|هما)|(?:الغ|شيل|احذف|استبعد|كنسل)(?:و|ي)?(?:ه|ها|هم|هما)|الغا[ءيؤو]?(?:ه|ها|هم)|مستغني(?:ن)?|ملغ(?:ي|يه|يين|اه)|(?:مستبعد|مرفوض|ممنوع|محذوف)(?:ه|ين|ات)?)(?: |$))(?:${NO_WORD}|${NO_MORE})(?: (?:${NO_WORD}|${NO_MORE}))*$`, 'u');
const MAYBE_YES = /^لا (?:لازم|ضروري|مطلوب|مهم|موجود|اكيد|طلب)|^(?:.* )?لا (?:غني|بد)(?: |$)|(?:^| )(?:ما|مو|غير|مب|مش|موب|ليس|لا) (?:ملغ\S*|مستبعد\S*|مرفوض\S*|ممنوع\S*|محذوف\S*|مستغني\S*)/u;
const onlyNo = said => (ONLY_NO.test(said) && !MAYBE_YES.test(said)) || SURE_NO.test(said);
// «ما نبيه»، «مستغنين عنه»: it speaks of what was named just before, so it opens no list
const OF_IT = /(?:^| )(?:(?:ما)?[انتي]?(?:بي|بغي|بغا|با|ريد|حتاج|فضل|رغب)(?:ه|ها|هم|هما|هن)|(?:انس(?:و|ا)?|انسي)(?:ه|ها|هم|هما)|(?:الغ|شيل|احذف|استبعد|كنسل)(?:و|ي)?(?:ه|ها|هم|هما)|الغا[ءيؤو]?(?:ه|ها|هم)|عنه|عنها|عنهم|عنهما|ما ?ا?(?:له|لها|لهم|لهما)(?: داعي| لزوم| لزمه| حاجه)?|(?:ودي|ودنا) (?:به|بها|بهم|فيه|فيها|فيهم))$/u;
// «ما نبيهم الحين»، «مو ضروريين»، «ما لهم داعي»: it speaks of more than one thing
const OF_THEM = /(?:^| )(?:(?!\S*(?:مهم|درهم|بعضهم|بينهم|معهم|عليهم)(?: |$))\S*(?:هم|هما|هن)|كلها|الاثنين|الثنين|(?:ضروري|مطلوب|لازم|مهم|مرغوب|موجود|ملغي|مستبعد|مرفوض|ممنوع|محذوف)(?:ين|ات))(?= |$)/u;
// a «لا» or «ما» that refuses nothing in the building
const TALK = /(?:^| )(?:تعليق|اعتراض|ملاحظ\S*|هنت\S*|عدم(?:ناك|ناكم|تك|تكم)|خلا|مانع|باس|شك|مشكل\S*|شي|شيء|اشياء|فكره|اعرف|نعرف|ادري|ندري|اعلم|نعلم|متاكد\S*|مستعجل\S*|تنس\S*|ننس\S*|تتاخر\S*|تطول\S*|لا اله|حول|معقد\S*|مبالغ\S*|غير هذا|زياده|اكثر|غني|بد|كلام|كلمه|نقاش|جدال|رحمه)(?: |$)/u;
const PLAIN_YES = '\ue001';
const NUMBER = new RegExp(`^و?[لب]?${N.replace('واحده?|', '')}$`, 'u');
const NOT = new RegExp('^[وف]?(?:بدون|بلا|بلاش|دون|غير|لا|الا|ما|ما(?:في|فيه|فيها|فيهم|ن?بيه?|ن?بيها|ابيه?|ابيها|[نا]?بغ[يا]?|[نا]?بغ[يا]ه|[نا]?بغ[يا]ها|[نا]با|بغيت|[نا]حتاج(?:ه|ها)?|يحتاج(?:ه|ها)?|عندي|عندنا|له|لها|ودي|ودنا)'
  + '|مو|مب|موب|مش|مهو|مهوب|ماهو|ماهي|ماهوب|ليس|لسنا|لست|ولا|عدم|(?:ال)?استغناء|استغن(?:ي|ينا|يت)|نستغني|مستغن(?:ي|يه|ين|يين)'
  // «خالية من المسبح»، «ممنوع القبو»، «الغوا المصعد»، «أكره المطبخ المفتوح»
  + '|خالي|خاليه|(?:ال)?(?:مرفوض|ممنوع|مستبعد)(?:ه|ات)?|يمنع|مستحيل|اكره|نكره|رافض|رافضين|ملغ(?:ي|يه|اه|يين)|كلا|لاا+|no|(?:الغ|احذف|شيل|استبعد|كنسل|تجنب)(?:و|وا|وه|وها|ه|ها|ي|يه|يها|اء)?|انس(?:و|وا|ي)?|ن(?:لغي|حذف|شيل|ستبعد|تجنب|كنسل)(?:ه|ها)?|(?:منيب|مانيب|ماني|مانب)|لا(?:حاجه|داعي))$', 'u');
const LIMIT = /^(?:تقل|يقل|تزيد|يزيد|تتجاوز|يتجاوز|تتعدي|يتعدي|اقل|اكثر)$/u;
// «لا بد من مصعد»، «لا تنسون المسبح»، «ما عندي مانع من ملحق»، «ما بين الدورين»: a «لا» or «ما» that rules nothing out
const STILL = /^(?:بد|مانع|اعتراض|باس|بين|عدا|زال|دام|يهم|يهمني|تنس\S*|ننس\S*|يمنع|غني|ن?ستغني|يستغني|مستغن\S*|(?:تلغ|تشيل|تحذف|تستبعد|تكنسل|تفوت|يفوت|تهمل|تتجاهل|نتنازل|اتنازل)\S*)$/u;
const WANT = /^[وف]?(?:ابي|ابيه|ابيها|ابغي|ابغا|ابا|نبي|نبغي|نبغا|تبي|يبي|يبون|اريد|نريد|تريد|يريد|اطلب|نطلب|ارغب|نرغب|ارجو|نرجو|نامل|امل|نود|اود|احتاج|نحتاج|تحتاج|يحتاج|ودي|ودنا|حاب|حابين|محتاج|محتاجين|اتمني|نتمني|افضل|نفضل|يكون|تكون|يكونون|فيه|فيها|بها|به|عندي|عندنا|لدي|لدينا|لي|لنا|يوجد|لازم|مطلوب|ضروري)$/u;
const AHEAD = /^[وف]?(?:تحتها|تحته|تحتهم|فوقها|فوقه|فوقهم|قدامها|قدامه|كل|لكل|بكل|عدد|اجمالي|مجموع|مساحه|عرض|طول|عمق|ارتفاع|بعرض|بطول|بعمق|بمساحه|بارتفاع|حوالي|تقريبا|نحو|قرابه)$/u;
const JOIN = /^(?:و|مع|علي|في|من|الي|ثم|او|فيها|فيه|بها|به|عليها|عليه|لها|له|عن|ان|كل|لكل|بكل|يكون|تكون|يكونون|عندنا|عندي|ومع|وعلي|وفي|وفيها|وفيه|وفوق|وتحت|بس|لكن|يضم|تضم|يشمل|يتضمن|مكون|مكونه|يتكون|تتكون|يحتوي|تحتوي|وجود)$/u;
// «مطلّة على الحديقة»، «قريب من المطبخ»، «مفصول عن مدخل العائلة»: the second name says where the first one is.
const PLACED = /(?:^|\s)[وف]?(?:(?:م?طل\S*|تطل|يطل|م?فتوح\S*|يفتح|تفتح|فاتح\S*|م?شرف\S*|يودي|تودي|يوصل|توصل|مباشر\S*)\s+(?:علي|الي|ل)|(?:قريب\S*|قرب|بعيد\S*)(?:\s+(?:من|عن))?|جنب|بجنب|بجانب|بجوار|حول|بين|مقابل|خلف|ورا|وراء|امام|قدام|عند|داخل|ضمن|يخدم|تخدم|متصل\S*(?:\s+(?:مع|في|ب))?|تابع\S*|عن(?:\s+\S+)?|يفصل|تحت|فوق|(?:يتسع|تتسع|يسع|تسع|يكفي|تكفي|سعه)(?:\s+\S+)?)$/u;
// «مع …»، «وفيها …»
const WITH = /^و?(?:مع|معها|معه|فيها|فيه|بها|به)$/u;
// «قريب من المطبخ» is a place; «استغنينا عن المسبح» is not, nor «وتحت محلات»
const placed = before => PLACED.test(before) && !/(?:^|\s)(?:\S*ستغن\S*\s+عن|و(?:تحت|فوق))$/u.test(before);
// «المطبخ: غير مفتوح على الصالة»، «المسبح غير مكشوف للشارع»: where a room does not open, not a room he refuses
const RELATION = /(?:^|\s)(?:[ن]?بيه[ا]?\s+|[يت]كون\s+)?(?:مفتوح|مكشوف|مطل|قريب|بعيد|متصل|ملاصق|لاصق|مقابل|مواجه|ظاهر|منفصل|مفصول|واضح|باين|[يتن](?:فتح|طل|نكشف|كشف|شوف|نشاف|ظهر|بين|مر|دخل|وصل|ودي|واجه|قابل|تصل|لاصق))(?:ه|ات|ون|ين)?\s+(?:(?:مباشره|كثير|مره)\s+)?(?:(?:علي|الي|من|عن|في|مع|ل|ب)\s+(?:\S+\s+)?$|لل\S+$|بال\S+$)/u;
// «المجلس: مو جنب الصالة»، «غرفة الخادمة: ما تكون فوق المجلس»، «المطبخ: ريحته ما توصل المجلس»: said of the room before it. Straight after
// the «ما» or «مو» stands how the two rooms lie, not what he wants.
const LIES = /(?:^|\s)(?:ما|مو|موب|مب|مش|لا|غير|ليس|مهوب|مهو|ماهو|ماهي)\s+(?:(?:[ن]?بيه[ا]?|ابيه[ا]?|[يت]كون|كان|كانت)\s+)?(?:(?:ملاصق|لاصق|لازق|ملزق|مجاور|مقابل|مواجه|مشترك|متداخل|مربوط|متصل|مفتوح|مكشوف|مطل|مدخل|باب|شباك|ريحت|صوت|[يتن](?:واجه|قابل|كشف|نكشف|شوف|نشاف|بين|ظهر|طل|فتح|نفتح|مر|دخل|وصل|تصل|ودي|لاصق|لصق|شارك|شترك|زعج|سمع))(?:ه|ها|ات|ون|ين|وا)?|(?:ب?جنب|ب?جانب|ب?جوار|قبال|مقابيل|قدام|امام|خلف|ورا|وراء|فوق|تحت|داخل|عند|بين|قرب|قريب|بعيد|ب?وجه|نفس|مثل|زي|مع|علي)(?:ه|ها)?|(?:[انتي]?(?:بي|بغي|بغا|ريد|حب|فضل)\s+)?(?:جنب|جانب|حول|مقابل|قبال|قدام|بوجه)(?:ه|ها))(?:\s+(?:مع|علي|الي|من|عن|في|ل|ب|علي طول|مباشره|كثير|مره))*(?:\s+\S+)?\s*$/u;
// a joining «و», not the first letter of the word
const joined = w => /^و\S/u.test(w) && !/^و(?:احد|احده|اجه\S*|اسع\S*|الد|الده|الدتي|الدي|الدين|الدتنا|الدنا|حد(?:ه|ات|تين|تان|اتها)|سط|سطه|جود|رش\S*|كال\S*|قف|صف\S*|زن|دي|دنا|ين|ش|صول|قت|اضح\S*|لد|لدي|لدين|ضع\S*|زع\S*|قوف)$/u.test(w);
// «الدور الأول …»، «كل شقة …»، «والشقة …»: where the parts after it are
const NTH = '(?:ارضي|اول|ثاني|ثالث|رابع|خامس|سادس|سابع|ثامن|تاسع|عاشر|اخير|علوي|سفلي|متكرر)', BELOW = '(?:قبو|بدروم|سرداب|ملحق|سطح|روف|ميزانين)';
const SCOPE = new RegExp(`^[وفبل]*(?:كل (?:ال)?(?:دور|طابق|شقه|وحده|شاليه|فيلا|عماره|جناح)(?: (?:ال)?(?:علوي|سكني|متكرر))?`
  + `|(?:(?:ال|لل)(?:دور|طابق|ادوار)|ال${NTH})(?: (?:ال)?${NTH})*(?: و ?ال${NTH}| (?:حتي|الي|لين) ال${NTH})*|(?:ال|لل)(?:شقه|وحده)(?: الواحده)?)(?= |$)`, 'u');
const UNDER = new RegExp(`^[وف]?بال${BELOW}$`, 'u'), IN = new RegExp(`^ال${BELOW}$`, 'u');
// parts that can be on one storey or in one flat
const INSIDE = new Set(['flats', 'shops', 'uses', 'bedrooms', 'rooms', 'majlis', 'dining', 'living', 'lobby', 'kitchen', 'bath', 'staff', 'offices', 'prayer', 'store', 'racks', 'windows', 'school', 'parking', 'entrance', 'privacy', 'size', 'people_n']);
// a size after a part is that part's own, unless the part is the whole building
const SIZED = new Set(['size', 'height', 'people_n']), WHOLE = new Set(['type', 'levels', 'city', 'style']);
// after «لا» or a number, a clause without a name of its own goes on about the part before it
const CORRECTS = /^(?:خل(?:و|وا|ي|ى)?ها?|خل(?:و|ي)ه|اقصد|قصدي|بل)$/u;
const GOES_ON = w => NOT.test(w) || CORRECTS.test(w) || /^[0-9]/u.test(w) || NUMBER.test(w) || /^(?:و?(?:واحد|واحده|وحده|ثنتين|اثنين|اثنتين)|نعم|ايوه|ايوا|ايه|اكيد|تمام|صفر|رجال|نساء|حريم|الغوه|الغوها|اللي)$/u.test(w) || (/(?:ه|ها|هم|هما|ي|يه|يين|وض\S*)$/u.test(w) && onlyNo(w));

/* Words that ask for nothing by themselves. */
const FILLER = new RegExp('^[وفبلك]?(?:ال)?(?:' + ['السلام', 'سلام', 'عليكم', 'ورحمه', 'رحمه', 'الله', 'وبركاته', 'بركاته', 'مرحبا', 'هلا', 'اهلا', 'صباح', 'مساء', 'خير', 'نور',
  'شكرا', 'مشكور', 'مشكورين', 'لو', 'سمحت', 'سمحتوا', 'فضلك', 'فضلكم', 'فضلا', 'يعطيك', 'يعطيكم', 'عافيه', 'ياليت', 'ممكن', 'تصميم', 'تصميمي', 'صمم', 'صممي', 'صمموا', 'صممو', 'تصمم', 'تصممون', 'ارسم', 'ارسموا',
  'مخطط', 'مشروع', 'مشروعي', 'بناء', 'ابني', 'نبني', 'بناها', 'اسوي', 'نسوي', 'سوي', 'سووا', 'سوو', 'اعمل', 'انشاء', 'مع', 'و', 'في', 'علي', 'من', 'الي', 'عن', 'ان', 'او', 'ثم', 'هذا', 'هذه', 'هذي', 'ذي', 'يعني', 'بس', 'فقط',
  'ايضا', 'كمان', 'بعد', 'طيب', 'تمام', 'كذا', 'انا', 'نحن', 'احنا', 'انه', 'انها', 'هي', 'هو', 'عليها', 'عليه', 'منها', 'منه', 'منكم', 'لها', 'له', 'كل', 'شي', 'اي', 'كما', 'حيث', 'حسب', 'لذا', 'وصف', 'وصفي',
  'مدري', 'تقترح', 'تقترحون', 'تقترحوا', 'اقترح', 'اقترحوا', 'اقترحو', 'اقتراح', 'اقتراحك', 'اقتراحكم', 'اقتراحات', 'انصحني', 'انصحوني', 'تنصحني', 'تنصحوني', 'تنصح', 'رايك', 'رايكم', 'افكار', 'فكره', 'محتار', 'محتاره', 'محتارين', 'وش', 'ايش', 'شنو', 'ماذا', 'مطلوب', 'مطلوبه', 'طلبي', 'طلباتي', 'طلبنا', 'كالتالي', 'تالي', 'بخصوص', 'مهم', 'نوع', 'يا', 'اسم', 'يضم', 'تضم', 'يشمل', 'يتضمن', 'مكون', 'مكونه', 'يتكون', 'تتكون', 'يحتوي', 'تحتوي', 'عباره',
  'a', 'an', 'the', 'with', 'and', 'of', 'on', 'in', 'to', 'for', 'i', 'want', 'need', 'please'].map(norm).join('|') + ')$', 'u');
const isFiller = w => FILLER.test(w) || WANT.test(w) || /^[^\p{L}\p{N}]+$/u.test(w);
const BREAK = /[،,;؛:\n!?؟()«»"]|\.(?!\d)/u;
// «مجلس النساء غير مطلوب / مطبخ», «صالة | المصعد غير مطلوب», «بدون مسبح – المطبخ مغلق»: his mark parts two things as a comma does,
// unless it stands between two figures («٢٠ / ٢٥»، «٥–٦»), two sides («عرض ٢٠ / طول ٢٥») or says «for each» («الغرف/الدور: ١٦»)
const PARTS = /[|•·–—*+&\\/]|\s-|-\s/u;

/** His text with the dress of its lines taken off, letter for letter in the same places: «1.»، «أ-»، «(1)»، «1️⃣»، «o»،
 *  «ثانيًا:» at the head of a line become one kind of bullet, «*ما نبي:*» loses its stars, and an arrow under a heading is
 *  a colon. A number is a bullet only where it counts the lines, 1 then 2: «5 غرف نوم» keeps its five. */
const LETTERS = 'ابجدهوزحطي', gone = s => ' '.repeat(s.length), bulleted = s => '-' + gone(s.slice(1));
function plainLines(text) {
  const last = {};
  let refusing = false;
  return text.replace(/👎(?:\ud83c[\udffb-\udfff])?/gu, m => '❌' + gone(m.slice(1))).replace(/([0-9])\ufe0f?\u20e3/gu, (m, d) => d + '.' + gone(m.slice(2))).replace(/🔟/gu, m => bulleted(m)).replace(/^([^\S\n]*)([\u2460-\u2473\u2776-\u277f\u2780-\u2793])/gmu, (m, a, b) => a + '-')
    .replace(/(?:[⬇➡⬅↓←→⏬]|👇|👈|👉|🔽)\ufe0f?/gu, (m, at, all) => /^[^\S\n]*(?:\n|$)/u.test(all.slice(at + m.length)) ? ':' + gone(m.slice(1)) : gone(m))
    .replace(/(^|\s|(?<=\s)و)\*(?=\S)([^*\n]*[^*\s])\*(?=\s|$|[:،.؟?])/gu, (m, a, b) => a + ' ' + b + ' ')
    .replace(/^([^\S\n]*)([*_=~]{2,})([^\n]*?)([*_=~]*)(?=[^\S\n]*(?:\n|$))/gmu, (m, a, b, c, d) => a + gone(b) + c + gone(d))
    // «الادوار / ٢»، «المجلس | ٥×٦»: his mark between a name and the lone figure that ends the line is a colon
    .replace(/^([^\S\n]{0,8}(?:[-–—•*|][^\S\n]{0,3})?(?!(?:ال)?(?:دور|طابق) )(?:\p{L}+[^\S\n]{1,3}){0,3}\p{L}+[^\S\n]{0,3})[/|\\•·–—*-](?=[^\S\n]{0,3}[0-9٠-٩][0-9٠-٩.,،٫٬]*(?:[^\S\n]{0,3}(?:[×xX*]|في)[^\S\n]{0,3}[0-9٠-٩][0-9٠-٩.,٫]*)?[^\S\n]{0,3}(?:متر(?: مربع)?|م[2٢²]?)?[^\S\n]{0,3}[.،|]?[^\S\n]{0,8}$)/gmu, '$1:')
    .split('\n').map(line => {
      let l = line.replace(/^(\s*)([o§\uf0b7\uf0a7]|\[ ?\])(?=\s)/u, (m, a, b) => a + bulleted(b))
        .replace(/^(\s*)((?:[أا]ول|ثاني|ثالث|رابع|خامس|سادس|سابع|ثامن|تاسع|عاشر)\u064b?ا\u064b?\s*[:\-–.)،]?)(?=\s|$)/u, (m, a, b) => a + bulleted(b));
      const m = /^(\s*)((?:[-–—•*]\s*)?(?:(?:رقم|بند|البند|نقط[ةه])\s*)?[([#]?)(\d{1,2}|[٠-٩]{1,2}|هـ|\p{L})(\s*)([.)\]:/\\_ـ،,*•·|]+-?|[-–—][).]?|(?<=#\S+))(?=\s|\p{L})/u.exec(l);
      if (m && !(m[4] && /^\s*[0-9٠-٩]/u.test(l.slice(m[0].length)))) {
        const key = norm(m[3]), n = /^[0-9]/u.test(key) ? Number(key) : /^[a-z]$/iu.test(key) ? key.toLowerCase().charCodeAt(0) - 96 : LETTERS.indexOf(key[0]) + 1, kind = m[2] + m[5] + (/^[0-9]/u.test(key) ? '1' : 'a');
        const rest = norm(l.slice(m[0].length).replace(/[^\p{L}\p{N}\s]/gu, ' ')).trim(), title = REFUSING_LINE.test(rest) || TITLE.test(rest) || NEW_LIST.test(rest);
        if (n > 0 && (n === 1 || n === last[kind] + 1 || title)) { last[kind] = n; l = m[1] + bulleted(m[0].slice(m[1].length)) + l.slice(m[0].length); }
      }
      // «ما نبي:⏎1 مسبح⏎2 قبو»: under a refusal a bare number counts the lines
      const bare = refusing !== false && /^(\s*(?:[-–—•*]\s*)?)([0-9٠-٩]{1,2})(?=\s+\p{L})/u.exec(l);
      if (bare && Number(norm(bare[2])) === refusing + 1) { refusing++; l = bare[1] + bulleted(bare[2]) + l.slice(bare[0].length); } else if (l.trim()) refusing = false;
      const marks = new RegExp(`[${CROSS}${TICK}]\ufe0f?`, 'gu'), said = norm(l.replace(marks, ' ').replace(/[^\p{L}\p{N}\s]/gu, ' ')).trim();
      if (!said && new RegExp(`^\\s*[${TICK}]\ufe0f?\\s*$`, 'u').test(l)) return l.replace(new RegExp(`[${TICK}]`, 'u'), PLAIN_YES);
      if (REFUSING_LINE.test(said)) refusing = 0;
      // «المسبح .. لا»
      const dots = /^([^.\n:؟?،,]{2,40}?)(\.{2,}|…)(?=\s*([^.…\n،,]{1,24})[.،]?\s*$)/u.exec(l);
      if (dots && dots[1].trim().split(/\s+/u).length <= 4 && [ANSWER, SURE_NO, NONE, REFUSING_LINE, new RegExp(`^[${CROSS}${TICK}]\ufe0f?$`, 'u')].some(re => re.test(norm(dots[3]).trim()))) return dots[1] + ':' + gone(dots[2].slice(1)) + l.slice(dots[0].length);
      // «✖️ غير مطلوب»، «المطلوب ✅»: beside a heading the mark says nothing more
      return MARK.test(l) && (REFUSING_LINE.test(said) || TITLE.test(said) || NEW_LIST.test(said)) ? l.replace(marks, gone) : l;
    }).join('\n').replace(/\ufe0f/gu, ' ');
}

// «مسبح ❌ قبو ❌ مصعد ✅»: the marks of this line stand after the names, not before them («❌ مسبح ❌ قبو»): true,
// false, or null when nothing in the line tells («مجلس ✅ مصعد ❌ مسبح»): that much is asked, never guessed.
const CROSS = '❌✖✗✘🚫⛔', TICK = '✅✔☑', MARK = new RegExp(`[${CROSS}${TICK}]`, 'u'), BUILDING = new Set(['type', 'levels', 'city', 'style', 'land', 'size', 'area', 'corner', 'street']);
function marksAfter(line) {
  const pieces = line.split(MARK), lead = pieces[0], tail = pieces[pieces.length - 1], letters = /[\p{L}\p{N}]/u;
  if (!letters.test(lead)) return false;
  if (!letters.test(tail)) return true;
  // «… وصالة، ✅ مصعد»؛ «مسبح ❌، قبو ❌، …»
  const m = MARK.source, before = new RegExp(`[،,.؛;:]\\s*${m}`, 'u').test(line), after = new RegExp(`${m}\\s*[،,.؛;]`, 'u').test(line);
  if (before !== after) return after;
  const named = piece => saidParts(piece).parts.filter(p => !BUILDING.has(p.ids[0])).sort((x, y) => x.end - y.end);
  const first = named(lead), last = named(tail).length;
  if (!first.length) return false;
  // «مصعد ✅ مسبح ❌ مجلس كبير وصالة»
  if (first.length === 1) return last > 1 && !lead.slice(0, first[0].start).trim() ? true : null;
  // «… ومجلس وصالة ✅ مصعد ❌ مسبح»: the last of his own list belongs to that list
  const own = first[first.length - 1];
  return last < 2 && lead[own.start] === 'و' && !own.name.startsWith('و') ? false : null;
}

// what counts the lines, by its look in his own text: «1.» and «2)» are one kind, «-» another, and any picture a third
function bulletOf(plain, raw) {
  const at = /\n\s*(?=[^\s\p{L}\p{N}(\ue001❌✖✗✘🚫⛔])/u.exec(plain);
  if (!at) return '';
  const mark = raw.slice(at.index + at[0].length), n = /^[-–—•*([#\s]*([0-9٠-٩]{1,2})/u.exec(mark);
  return n ? (Number(norm(n[1])) === 1 ? '1st' : 'nth') : /^[-–—•*]/u.exec(mark)?.[0] ?? (/^\p{L}/u.test(mark) ? 'a' : 'e');
}

function tokens(whole) {
  // where a blank line stands between every two lines, it parts nothing
  const text = plainLines(whole), full = text.split('\n').filter(l => l.trim()).length, spaced = full > 4 && (text.match(/\n\s*\n/gu)?.length ?? 0) >= full - 2, out = [], marked = new RegExp(`[${CROSS}]`, 'u').test(text) ? text.split('\n').map(line => MARK.test(line) && marksAfter(line)) : [];
  let last = 0, row = 0;
  // where the unsure piece of a line begins: at the thing named just before its first mark
  const rows = text.split('\n'), vague = marked.map((is, n) => {
    if (is !== null) return Infinity;
    const lead = rows[n].slice(0, rows[n].search(MARK)), named = saidParts(lead).parts.filter(p => !BUILDING.has(p.ids[0])).sort((x, y) => y.start - x.start)[0];
    return rows.slice(0, n).join('\n').length + (n ? 1 : 0) + (named?.start ?? 0);
  });
  for (const m of text.matchAll(/\ue001|[0-9٠-٩]+(?=\p{L}{3})|[\p{L}\p{M}\p{N}\u200b-\u200f]+(?:(?<=[0-9٠-٩])[.,،٫][0-9٠-٩]+)*(?:²)?|×|(?<=[0-9٠-٩]\s*(?:متر|م)?\s*)\*(?=\s*[0-9٠-٩])|[❌✖✗✘🚫⛔]/gu)) {
    const between = text.slice(last, m.index);
    last = m.index + m[0].length;
    if (marked.length) row += between.split('\n').length - 1;
    // «❌ مسبح»: the mark says «بدون»؛ «مسبح ❌»: it says «لا»
    const crossed = CROSS.includes(m[0]);
    const word = norm(m[0]), prev = out[out.length - 1], figure = x => /^[0-9]/u.test(x);
    const firm = !prev || crossed || (m.index >= (vague[row] ?? Infinity) && !prev.vague) || (marked[row] && prev.mark) || /[✅✔☑]/u.test(between) || BREAK.test(between);
    const cut = !firm && ((PARTS.test(between) && !(between.trim() === '&' && !/\p{Script=Arabic}/u.test(prev.w + word))) || (between === '-' && /\p{Script=Arabic}$/u.test(prev.w) && !figure(prev.w) && (figure(word) ? MANY.test(norm(/^[0-9٠-٩]+(?:[-–][0-9٠-٩]+)?[^\S\n]+(\p{L}+)/u.exec(text.slice(m.index, m.index + 40))?.[1] ?? '')) : /^\p{Script=Arabic}/u.test(word)))) && !(figure(word) && figure(prev.w) && !prev.range && !/[-+]\s/u.test(between)) && !(between === '/' && /^(?:ال)?(?:دور|طابق|شقه|وحده|يوم|شهر)$/u.test(word)) && !(/^[وب]?(?:عرض|طول|عمق)\S*$/u.test(word) && figure(prev.w));
    out.push({ w: crossed ? marked[row] ? 'لا' : 'بدون' : m[0] === PLAIN_YES ? 'نعم' : word, start: m.index, end: last, vague: m.index >= (vague[row] ?? Infinity), breaks: firm || cut, cut: cut ? between.trim() + (/\s/u.test(between) ? ' ' : '') : '', mark: crossed, stop: /[\n.!?؟؛]/u.test(between), asked: /[?؟]/u.test(between), colon: between.includes(':'),
      range: !!prev && !prev.range && /^(?:[-–—]|\s?\/\s?)$/u.test(between) && /^[0-9]{1,2}$/u.test(word) && /^و?[0-9]{1,2}$/u.test(prev.w), line: between.includes('\n'), gap: !spaced && /\n\s*\n/u.test(between), bullet: bulletOf(between, whole.slice(last - m[0].length - between.length, m.index)) });
  }
  // «ما أدري وش أبني»: not knowing is no refusal
  out.forEach((x, i) => { if (/^[وف]?ما$/u.test(x.w) && /^(?:ادري|اعرف|عرفت|اعلم|قررت|حددت)$/u.test(out[i + 1]?.w || '')) x.w = out[i + 1].w = 'ممكن';
    if (x.w === 'ما' && out[i + 1]?.w === 'شاء' && out[i + 2]?.w === 'الله') x.w = out[i + 1].w = 'ممكن';
    // «ماني متأكد من المسبح»: nor is being unsure
    if (/^[وف]?(?:ما|مو|موب|مب|مش|ماني|منيب|مانيب|مانب)$/u.test(x.w) && /^(?:متاكد\S*|عارف\S*|داري\S*|فاهم\S*)$/u.test(out[i + 1]?.w || '')) x.w = out[i + 1].w = 'ممكن';
    // «اما القبو فما نحتاجه»
    if (/^ف(?:ما|لا|مو|موب|مب|مش|غير|بدون|ماله|مالها|مالهم)$/u.test(x.w)) x.w = x.w.slice(1);
    // «ما نقدر بدونه»، «ما نقدر نستغني عنه»: he cannot do without it
    if (/^[وف]?(?:ما|لا|مو|مش)$/u.test(x.w) && /^(?:[ناي]?قدر|[ناي]ستطيع|يمكن(?:نا|ني)?|ينفع|يصير|يصلح|يمشي)$/u.test(out[i + 1]?.w || '') && /^(?:بدون\S*|من|[ناي]ستغني|الاستغناء|[ناي]تخلي|[ناي]عيش)$/u.test(out[i + 2]?.w || '')) for (let k = i; k < i + 4 && out[k]; k++) if (k < i + 3 || /^(?:غيره?ا?|دونه?ا?|بدون\S*)$/u.test(out[k].w)) out[k].w = 'ضروري';
    // «مالوش لازمة» and «مالهمش داعي» say «ما له داعي»; «ماهم مهمين» says «مو مهمين»
    if (/^مال(?:و|ه|ها|هم)ش$/u.test(x.w)) { x.w = x.w.replace(/وش$/u, 'ه').replace(/ش$/u, ''); if (out[i + 1]?.w === 'لازمه') out[i + 1].w = 'داعي'; }
    if (x.w === 'مالهم') x.w = 'ما لهم';
    if (x.w === 'ماهم') x.w = 'مو';
    // «ما عاد أبي مسبح» says what «ما أبي مسبح» says
    if (/^[وف]?ما$/u.test(x.w) && out[i + 1]?.w === 'عاد') out[i + 1].w = 'ما';
    // «فيلا دورين بدون: مسبح وقبو»: the refusal goes with the list after it
    if (x.colon) {
      let j = i;
      for (; j > 0 && !(j < i && out[j].breaks);) { if (NOT.test(out[j - 1].w)) j--; else if (j > 1 && WANT.test(out[j - 1].w) && NOT.test(out[j - 2].w)) j -= 2; else break; }
      if (j < i) out[j].breaks = true;
    } });
  return out;
}

/** Where his own words about a thing end, when its name ends at ``from`` in ``text``: its answer in a form («المصعد:
 *  نعم»), its size («(٤×٨)»، «طوله ٨»), a word that describes it («كبير»، «خلف البيت»), or the one thing «فيه …» puts in
 *  it. Everything else stays: a reason, whatever stands after «و», and above all what belongs to the building («مع قبو
 *  على أرض ٢٥ × ٣٠»), which is never taken out with the thing. */
const OF_ITS_OWN = /^(?:كبير|صغير|واسع|طويل|عريض|عميق|ضيق|مفتوح|مقفل|مغلق|منفصل|مستقل|خاص|داخلي|خارجي|(?:ال)?خلفي|(?:ال)?امامي|(?:ال)?جانبي|علوي|سفلي|كهربايي|هيدروليكي|بيضاوي|دايري|مستطيل|مربع|نظيف|شرح|زجاجي|بانورامي|دافي|مغطي|مكشوف|عادي|فخم|حلو|مرتب|بسيط|حديث|واحد|اساسي|ضروري|مهم|لازم|مطلوب|بس|فقط|جدا|مره|حيل)ه?$/u;
const ITS_PLACE = /^(?:ال|لل)?(?:وسط|نص|منتصف|خلف|امام|زاويه|طرف|جنب|داخل|خارج|برا|مدخل|نهايه|سطح|حوش|صاله|بيت|فيلا|مجلس|مطبخ|حديقه|درج)$/u;
const AMOUNT = `(?:[0-9]\\S*|${N})(?: (?:متر(?:ا|مربع)?|م|م2|مربع|سم))*(?: (?:×|x|\\*|في) [0-9]\\S*(?: (?:متر|م))?)?(?: (?:عرض|طول|عمق|مربع))?`;
const MEASURE = new RegExp(`^(?:(?:لا|ما) [يت](?:قل|زيد|تجاوز)(?: (?:مساحت|عرض|طول|عمق|ارتفاع)ه?ا?)?(?: (?:عن|علي))?|(?:مساحت|عرض|طول|عمق|ارتفاع)ها?|ب(?:مساحه|عرض|طول|عمق|ارتفاع))(?: (?:حوالي|تقريبا))? ${AMOUNT}(?: و ?[0-9]\\S*(?: (?:متر|م))? (?:عرض|طول|عمق))?(?= |$)`, 'u');
export function ownWords(text, from) {
  const t = tokens(String(text)), side = w => /^(?:[0-9]\S*|×|\*|x|في|متر|مترا|م|م2|م²|سم|حوالي|تقريبا)$/u.test(w), DIMS = /^و?(?:طول|عرض|عمق|مقاس|مساحت|ابعاد)(?:ه|ها)$/u;
  let i = t.findIndex(x => x.start >= from), end = from, inner = false;
  const form = /^[^\S\n]*[:=][^\S\n]*(?:(?:نعم|ايوه|ايوا|اي|يس|موجود|مطلوب|ضروري|واحد|نبيه|ابيه)(?:ه)?(?![\p{L}\p{N}])|(?=[0-9٠-٩\n]|$))/u.exec(String(text).slice(from));
  if (form) { end = from + form[0].length; i = t.findIndex(x => x.start >= end); }
  if (i < 0) return end;
  const take = n => { i += n; end = t[i - 1].end; }, sized = k => { let n = 0; while (t[k + n] && side(t[k + n].w) && (!n || !t[k + n].breaks)) n++; while (n && /^(?:في|حوالي|تقريبا)$/u.test(t[k + n - 1].w)) n--; return n; };
  if (form && /^[0-9]/u.test(t[i].w) && !String(text).slice(end, t[i].start).trim()) { const n = sized(i); if (n > 1 || !t[i + 1] || t[i + 1].breaks) take(n); else return end; }
  // «مصعد مساحتها ٤٠٠ متر» speaks of the villa, «حديقة مساحتها ٤٠ متر» of the garden
  const his = /(?:^|\s)\S*[^ه\s]$/u.test(norm(String(text).slice(0, from)).trim()) && !/ات$/u.test(norm(String(text).slice(0, from)).trim());
  while (i < t.length) {
    if (his && /^(?:ب)?(?:مساحت|عرض|طول|عمق|ارتفاع|مقاس|ابعاد)ها$/u.test(t[i].w)) break;
    const { w, breaks } = t[i], between = String(text).slice(end, t[i].start);
    if (/^[\s،,]*$/u.test(between) && !between.includes('\n') && DIMS.test(w) && sized(i + 1)) { take(1 + sized(i + 1)); continue; }
    if (/^\s*\($/u.test(between) && /^[0-9]/u.test(w)) { const n = sized(i), close = String(text).slice(t[i + n - 1].end).match(/^\s*\)/u); if (close) { take(n); end += close[0].length; continue; } }
    if (breaks || joined(w)) break;
    // «لا تقل مساحتها عن ٨٠ مترًا»، «لا يقل عن ٥ عرض و٨ طول»، «مساحته ٤٠ متر»، «بمساحة ٣٠ متر»: how big it is
    const measure = MEASURE.exec(words(t, i, Math.min(t.length, i + 14)));
    if (measure) { take(measure[0].split(' ').length); continue; }
    const next = t[i + 1] && !t[i + 1].breaks ? t[i + 1].w : '', rest = words(t, i, Math.min(t.length, i + 8)), topic = MATCH.find(x => x.re.test(rest));
    if (OF_ITS_OWN.test(w) || /^لل\p{L}{2}/u.test(w) && !(topic && BUILDING.has(topic.id))) { take(1); continue; }
    if (/^[0-9]/u.test(w) && sized(i) > 1 && (/^(?:×|\*|x|في)$/u.test(next) || !inner)) { take(sized(i)); continue; }
    if (topic?.id === 'people_n') { take(topic.re.exec(rest)[0].trim().split(' ').length); continue; }
    // «خلف البيت»، «في الحوش»، «من الداخل»
    if (/^(?:في|علي|من|عند|جنب|بجنب|بجانب|خلف|ورا|قدام|امام|داخل|وسط)$/u.test(w) && ITS_PLACE.test(next)) { take(2); continue; }
    if (/^(?:فوق|تحت)$/u.test(w) && /^(?:ال)?(?:سطح|روف|درج|ارض)$/u.test(next)) { take(2); continue; }
    if (!inner && next && /^(?:فيه|فيها|به|بها)$/u.test(w)) {
      // the one thing it holds, with its number and the word after its name: «فيه ٣ غرف نوم»، «فيه غرفة ضيوف»
      let k = i + 1;
      while (t[k + 1] && !t[k + 1].breaks && NUMBER.test(t[k].w)) k++;
      const held = MATCH.find(x => x.re.test(words(t, k, Math.min(t.length, k + 8))));
      if (joined(t[k].w) || NOT.test(t[k].w) || (held && held.id !== 'type' && BUILDING.has(held.id))) break;
      inner = true;
      k += held ? held.re.exec(words(t, k, Math.min(t.length, k + 8)))[0].trim().split(' ').length : 1;
      if (t[k] && !t[k].breaks && /^(?:ضيوف|زوار|حارس|خادمه|سايق|صغير|كبير|صغيره|كبيره|عايليه|رجال|نساء)$/u.test(t[k].w)) k++;
      take(k - i); continue;
    }
    break;
  }
  return end;
}

/** Whether a piece of text asks for nothing: only filler words, or no words at all. */
/** Whether a word opens with a joining «و» («وصالة»), not with a «و» of its own («واجهتها»، «واسعة»). */
export const opensWithAnd = word => joined(norm(word));
export const blank = text => tokens(text).every(x => isFiller(x.w));

const words = (t, from, to) => t.slice(from, to).map(x => x.w).join(' ');

// A word before a place that no heading knows: «زحليقة بين …».
// «زحليقة للأطفال»: nor before the one it is for.
function unnamed(before, whose = false) {
  const place = whose ? { index: before.length } : placed(before) && PLACED.exec(before);
  return !!place && before.slice(0, place.index).split(' ').some(w => w && !isFiller(w) && ![NOT, AHEAD, NUMBER, JOIN, LIMIT].some(re => re.test(w)));
}

// Whether the words from ``a`` to ``b`` rule out what follows them. «ما أبي إلا دور واحد» asks for one storey.
function refused(t, a, b) {
  for (let i = a; i < b; i++) {
    if (!NOT.test(t[i].w)) continue;
    const next = t[i + 1]?.w || '', after = t[i + 2]?.w || '';
    if (LIMIT.test(next)) continue;
    if (STILL.test(next)) { i++; continue; }
    if (STILL.test(after) && /^(?:عندي|عندنا|لدي|لدينا|في|فيه|هناك|يوجد)$/u.test(next)) { i += 2; continue; }
    if (!/^[وف]?الا$/u.test(t[i].w) && t.slice(i + 1, b).some(x => x.w === 'الا')) return false;
    return true;
  }
  return false;
}
const WISH = /^[وف]?(?:ابي|ابيه|ابيها|ابغي|ابغا|ابا|نبي|نبيه|نبيها|نبغي|نبغا|تبي|يبي|يبون|اريد|نريد|احتاج|نحتاج|ودي|ودنا|حاب|حابين|محتاج|محتاجين|نحتاجه|نحتاجها|احتاجه|احتاجها)$/u;

const MANY = /^(?:غرف|غرفه|حمامات|حمام|دورات|مواقف|موقف|شقق|شقه|ادوار|دور|طوابق|طابق|وحدات|محلات|معارض|مكاتب|مجالس|صالات|مصاعد|مداخل|شبابيك|نوافذ|سيارات|اشخاص|افراد|عيال|اطفال|مغاسل|مخازن|مستودعات|رفوف|بوابات|ابواب)$/u;
const figured = (t, at) => { const i = at + (/^(?:ال)?(?:نوم|مياه)$/u.test(t[at + 1]?.w || '') ? 2 : 1); return !!t[i] && !t[i].breaks && /^[0-9]/u.test(t[i].w) && !t[i + 1]?.range && (!t[i + 1] || t[i + 1].breaks || !MANY.test(t[i + 1].w)); };
// The first word of a part whose own name is at ``at``, going back no further than ``floor``.
function opening(t, at, floor, prev = null) {
  let a = at, counted = false;
  while (a > floor && !joined(t[a].w)) {
    const w = t[a - 1].w;
    // «٥-٦ غرف نوم»; but «ارض ٢٠-٢٥ شارع شمالي»، «المجلس ٥-٦ الصالة ٦-٧» are of the name before
    if (t[a - 1].range) {
      if (a - 2 < floor || !MANY.test(t[at].w) || (prev && prev.to === a - 2 && !t[a - 2].breaks && (['land', 'size', 'area'].includes(prev.id) || (!BUILDING.has(prev.id) && figured(t, at))))) break;
      counted = true; a -= 2; continue;
    }
    // the second side of «20 × 30» is no count of what follows it, nor is «عمقها ٣٠»
    if (NUMBER.test(w) && !counted && !(a - 3 >= floor && /^(?:×|\*|x|في)$/u.test(t[a - 2].w) && /^[0-9]/u.test(t[a - 3].w))
      && !(a - 2 >= floor && /^[وفب]?(?:عرض|طول|عمق|مساح|ارتفاع)\S*$/u.test(t[a - 2].w))) { counted = true; a--; continue; }
    if (NOT.test(w) || AHEAD.test(w) || LIMIT.test(w) || (WANT.test(w) && a - 2 >= floor && NOT.test(t[a - 2].w))) { a--; continue; }
    break;
  }
  // «ما يكون فيه مصعد»، «مابغا فيها قبو»، «ماله داعي المصعد»: a refusal some words before its name still rules it out
  if (!joined(t[a].w)) for (let i = a - 1; i >= Math.max(floor, a - 6); i--) {
    const w = t[i].w, verb = i > floor && /^[وف]?(?:ما|لا|مو|موب|مب|مهوب|مش)$/u.test(t[i - 1].w);
    if (NOT.test(w)) {
      // «المصعد مو ضروري»، «الدرج ما يبان من المجلس»: said of the part before it
      const next = t[i + 1]?.w || '';
      if (prev && !prev.scope && !WHOLE.has(prev.id) && i === prev.to && (/^(?:ضروري|لازم|مهم|مطلوب)$/u.test(next) || (i + 1 < at && /^(?:ما|لا)$/u.test(w) && !isFiller(next) && !NOT.test(next) && !STILL.test(next)))) break;
      a = i;
      while (a > floor && (NOT.test(t[a - 1].w) || (/^غير$/u.test(t[a].w) && /^[وف]?من$/u.test(t[a - 1].w)))) a--;
      break;
    }
    if (joined(w) || (WISH.test(w) && !verb)) break;
    if (!isFiller(w) && !STILL.test(w) && !/^(?:داعي|حاجه|لازم|يوجد|وجود)$/u.test(w) && !(verb && !/(?:ه|ها)$/u.test(w))) break;
  }
  if (a > floor && /^غير$/u.test(t[a].w) && /^[وف]?من$/u.test(t[a - 1].w)) a--;
  // «… ولا مرور بالصالة»: the last joined refusal, wish, place or number opens the next part
  for (let i = a - 1; i >= floor; i--)
    if (joined(t[i].w) && (NOT.test(t[i].w) || WANT.test(t[i].w) || NUMBER.test(t[i].w) || /^و(?:تحت|فوق)$/u.test(t[i].w))) return i;
  return a;
}

// Whether his wish opens what follows: «ونبي …»، «مع …».
// «فيها مصعد»، «ومع ملحق»، «نبي مسبح»: a wish of its own right before the name
const ASKS_FOR = /^[وف]?(?:مع|في(?:ها|ه)|ا?ن?بي|ا?ن?بغ[يا]|ا?ن?ريد|يوجد|عند(?:ي|نا))$/u, wishAt = (t, i) => i > 0 && !t[i].breaks && ASKS_FOR.test(t[i - 1].w) && !NOT.test(t[i - 2]?.w || '');
const wished = (t, a, b) => !refused(t, a, b) && t.slice(a, b).some(x => (WANT.test(x.w) && !/^[وف]?[يت]كون\S*$/u.test(x.w)) || /^و?مع$/u.test(x.w) || /^(?:ال)?مطلوب$/u.test(x.w));
// Whether the words after a name say something of it («والحوش كبير»، «والدرج عند المدخل»), not only which one it is.
const STATES = /^(?:[0-9]\S*|(?:كبير|صغير|واسع|وسيع|طويل|عريض|ضيق|مفتوح|مقفل|مغلق|منفصل|مفصول|مستقل|خاص|حديث|فخم|مرتب|بسيط|عالي|لازم|ضروري|مطلوب|مهم|اساسي|اكيد|داخلي|خارجي|شمالي|جنوبي|شرقي|غربي)ه?|(?:[انتي]?(?:بغ|بي)[يا]?|[انتي](?:ريد|حتاج|كون|صير|فتح|طل|شرف))\S*|م?طله?|عند|جنب|بجنب|بجانب|قريبه?|بعيده?|قدام|امام|خلف|ورا|تحت|فوق|داخل|بين|لل\S+|(?:ب|و)?(?:عرض|طول|عمق|ارتفاع|مساح|مقاس|ابعاد)\S*|ما|مو|بدون)$/u;
// «والحوش في الخلف»، «والدرج من الداخل» say where it is; «… في حي الياسمين»، «… من دورين» are the building's
const SPOT = /^(?:ال|لل)?(?:وسط|نص|منتصف|خلف|خلفيه?|امام|اماميه?|زاويه|طرف|جنب|جهه|يمين|يسار|داخل|خارج|برا|شمال|جنوب|شرق|غرب|مدخل|مدخلها?|نهايه|اخر|سطح|حوش|صاله|شارع)$/u;
// ``loose``: «بدون قبو والمسبح في الحوش» — the first thing refused has no «ال» and the second has one, so the second
// opens a sentence of its own as soon as anything is said of it.
function states(t, a, b, loose = false) {
  const own = t[a - 1]?.w || '';
  // «والدرج رخام»، «والمجلس له مدخل خاص»
  if (t[a] && !t[a].breaks && (MATCH.find(x => x.id === 'finish').re.test(t[a].w) || (/^(?:له|لها)$/u.test(t[a].w) && t[a + 1] && !t[a + 1].breaks))) return true;
  if (loose && t[a] && !t[a].breaks && /^[يت](?:وصل|طل|فتح|شرف|كون|صير|ودي|طلع|نزل|سع|تسع|خدم|كفي)$/u.test(t[a].w)) return true;
  if (loose && t[a] && !t[a].breaks && t[a + 1] && !t[a + 1].breaks) {
    if (/^(?:فيه|فيها)$/u.test(t[a].w)) return /ه$/u.test(own) === (t[a].w === 'فيها');
    if (/^(?:في|علي|عند)$/u.test(t[a].w)) { const at = MATCH.find(x => x.re.test(words(t, a + 1, Math.min(t.length, a + 9)))); if (at && !BUILDING.has(at.id)) return true; }
    if (/^[0-9]/u.test(t[a].w) && /^(?:×|\*|x|في|متر|م|م2|م²)$/u.test(t[a + 1].w)) return true;
  }
  while (a < b && /^ال/u.test(t[a].w)) a++;
  if (a >= b) return false;
  const w = t[a].w, next = a + 1 < b ? t[a + 1].w : '';
  if (/^(?:في|من|علي)$/u.test(w)) return SPOT.test(next);
  if (/^(?:فيه|فيها)$/u.test(w)) return !!next && /ه$/u.test(own) === (w === 'فيها');
  // «والمجلس ٥ × ٦»؛ «والقبو ٤٠٠ متر» is the land's
  if (/^[0-9]/u.test(w)) return /^(?:×|\*|x|في)$/u.test(next) || (/^(?:متر|م)$/u.test(next) && Number(w) < 100);
  return STATES.test(w) || NUMBER.test(w);
}

// The trades and services people put under their flats, by name.
const TRADES = 'بقاله|بقالات|تموينات|(?:ميني\\s+|سوبر\\s*)?ماركت|سوبرماركت|دكان|دكاكين|بوتيك|كشك|كوفي(?:\\s+شوب)?|كوفيه|كافيه|كافيهات|مقهي|مقاهي|بنشر|حلاق|حلاقه|كوافير\\S*|مشغل|صيدليات|عيادات|مستوصف|مجمع\\s+طبي|حضانه|حضانات|روضه|معهد|بنك|صراف\\S*|شركه|شركات|جمعيه\\s+\\S+|صالون\\s+(?:نساي\\S*|نسايي|رجالي|حلاقه|تجميل)|ورش';
const HOUSE = /^[وفبلك]*(?:ال|لل)?(?:مبني|مباني|بنايه|بنايات|عمار\S*|برج|ابراج|مجمع|مشروع|بيت|بيوت|منزل|فيلا|فله|فلل|دو?بلكس|استراحه|شاليه\S*|سكن\S*)/u;
const TRADE = new RegExp(`^(?:${CLITIC})(?:مغسله\\s+(?:سيارات|ملابس)|مطبخ\\s+(?:ذبايح|ولايم)|ا?ستديو\\s+تصوير|صاله\\s+(?:العاب|رياضيه|افراح)|قاعه\\s+(?:افراح|مناسبات)|سكن\\s+(?:عمال|عماله|طالبات|طلاب|موظفين)|مركز\\s+\\S+|مكتب\\s+(?:عقار\\S*|محاماه|هندسي|سفر\\S*|استقدام|محاسب\\S*)|بوفيه|${TRADES})(?![\\p{L}\\p{N}])`, 'u');
const WHERE = /^[وف]?(?:قريب\S*|قرب|جنب|بجنب|بجانب|بجوار|مقابل|امام|قدام|خلف|ورا|وراء|بين|حول|مطل\S*|يطل|تطل|يم|يمه|يمها|يمنا|حولها|حوله|حولنا|حوالينا|المقاول|مقاول\S*)$/u, BESIDE = /^[وف]?(?:عند|شارع|طريق|حي|اسم\S*)$/u, BELOW_IT = /^[وفب]?(?:ال)?(?:تحت|تحته|تحتها|اسفل|ارضي)$/u;
// a laundry, a barber's or a store when it stands alone under the homes
const SHOPLIKE = /^و?(?:ال)?(?:مغسله|مغاسل|صالون|مخزن|مخازن|مستودع|مستودعات|ديوانيه|غسيل)$/u;
const PLAIN = /^[وفبل]?(?:ال)?(?:جديد|عايلي|خاص|مستقل|واحد|سكني|تجاري|كبير|صغير|واسع|عالي|طويل|عريض|نظيف|مرتب|ممتاز|محترم|باقي|كامل\S*|كله|نفس\S*|يكون\S*|تكون\S*|بيكون|مشترك|متكرر|اخير|ثاني?|اول|ثالث|رابع|علوي|سفلي|شامل|ارضي|اكبر|اصغر|اوسع|فاضي|فارغ|مفتوح|عظم|معلق|مرتفع|مؤلف|مولف|متكامل|تمليك|خرساني|مسلح|حديدي|عوايل|عايلات|عزاب|عوازب|للكل|قابل|مثل|زي|[نيتا]?سكن\S*|ساكن\S*|[نيتا]?[او]جر\S*|م[او]?جر\S*|حق)(?:ه|يه|ا)?$/u;
// Words of an ordinary order that put nothing in the building: whose it is, how he wants it, and what every building has.
const ORDINARY = /^[وفبلك]{0,2}(?:ال|لل)?(?:لي|لنا|لاخ\S*|اخ(?:وي|وان|واني|ي)|اهل(?:ي|نا)?|عيال(?:ي|نا)?|ولد(?:ي)?|اولاد(?:ي)?|والد\S*|عايله|عايلات|عايلتي|ورثه|شركاء|شريكي|مستاجر\S*|لكم|لك|جزيلا|اقتصادي|سريع|تنفيذ|شهري|سنوي|يومي|محدود|ميزاني\S*|تكلف\S*|متقابل\S*|متساوي\S*|متشابه\S*|منفصل\S*|متلاصق\S*|مريح|هادي|هدوء|راحه|خزان\S*|عداد\S*|كهرباء|ماء|مويه|غاز|تكييف|مكيفات|دكت|مناور|منور|تهويه|شمس|اضاءه|طبيعي\S*|جلسه|جلسات|شوايه|باب|ابواب|بابها|بابه|وسط|نص|جهه|واجهه|حجر|زجاج|رخام|بورسلان|سيراميك|دهان|عزل|عازل|متساوي|بنفس|شكل|شكله|تقسيم\S*|توزيع\S*|مخطط|ممتازه|عملي|انيق|راقي|مودرن|نيوكلاسيك|كلاسيك|عصري|قريبا|بداي\S*|استثمار\S*|تاجير|ايجار|بيع|سكان|رقم\S*|جوال\S*|هاتف|تواصل\S*|واتس\S*|شمال|جنوب|شرق|غرب|[تن]?رسم\S*|[تن]?سو(?:ي|ون)\S*|[تن]?صمم\S*|[تن]?عطوني|[تن]?عطيني|[تن]?ساعد\S*|[تن]?جهز\S*)(?:ه|يه|ا|ين|ات)?$/u;
/** What he puts on the storeys of a building of flats that is no home: {uses, strange, kind}. ``uses`` are its names in
 *  his words («عيادات», «بقالة»), ``strange`` the words there that no heading knows, and ``kind`` is the word that
 *  says what a building named in general is («مبنى زحليقة») when nobody here knows it. ``doubt`` is true when any word
 *  is left that nobody here knows, or a storey is an exception: a building named in general is then not taken for flats.
 *  What he rules out, and what only says where the land is («قريب من مدرسة وصيدلية»), is left out. */
export function besidesHomes(text) {
  const t = tokens(String(text ?? '')), out = { uses: [], strange: [], kind: false, doubt: false };
  // «كل دور شقتين إلا الأرضي بقالة»: an exception puts something there, it rules nothing out
  const EXCEPT = /^[وف]?(?:الا|عدا|ماعدا|سوي|باستثناء|غير)$/u, no = saidParts(text).parts.filter(p => p.negated && !t.some((x, i) => x.start >= p.start && x.start < p.end && EXCEPT.test(x.w) && t[i + 1] && (SCOPE.test(words(t, i + 1, Math.min(t.length, i + 5))) || BELOW_IT.test(t[i + 1].w))));
  // «فيه ملحمة بالدور الأرضي»، «ملحمة تحت»: the thing stands before its place
  const standing = i => {
    const at = /^(?:في|تحت)$/u.test(t[i - 1]?.w || '') && !t[i].breaks ? i - 1 : i;
    if (at < 1 || t[at].breaks) return;
    const plainWord = w => isFiller(w) || PLAIN.test(w) || STATES.test(w) || NUMBER.test(w) || /[0-9]/u.test(w) || NOT.test(w) || AHEAD.test(w) || JOIN.test(w) || PLACED.test(w) || GOES_ON(w);
    const known = k => MATCH.some(x => x.re.test(words(t, k, Math.min(t.length, k + 4))));
    const opens = k => k < 1 || t[k].breaks || joined(t[k].w) || /^و?(?:فيه|فيها|مع|عندي|ابي|نبي|ابغي|نبغي|اريد|نريد|يكون)$/u.test(t[k - 1].w);
    for (const n of [1, 2]) {
      const a = at - n;
      if (a < 0 || (n === 2 && t[at - 1].breaks) || !opens(a)) continue;
      const w = t[a].w;
      if (SHOPLIKE.test(w) || (!plainWord(w) && !known(a) && (n === 1 || !plainWord(t[at - 1].w)))) out[SHOPLIKE.test(w) ? 'uses' : 'strange'].push(quote(a, at));
      return;
    }
  };
  let near = false, listed = false, storey = false, ground = false, named = false, onIt = false, flat = false;
  const ends = k => k >= t.length || t[k].breaks || joined(t[k].w) || /^(?:فوق\S*|وفوق\S*|الباقي|كل|ثم|مع)$/u.test(t[k].w) || SCOPE.test(words(t, k, Math.min(t.length, k + 4)));
  const quote = (a, b) => String(text).slice(t[a].start, t[b - 1].end).replace(/\s+/gu, ' ').replace(joined(t[a].w) ? /^و(?=\p{L}{3})/u : /^$/u, '');
  for (let i = 0; i < t.length; i++) {
    const w = t[i].w, first = named, fresh = onIt && (!t[i].breaks || t[i].colon);
    named = onIt = false;
    // «تحت: بقالة، مخازن»: a list after a colon is all there; otherwise the place ends with its clause
    if (t[i].breaks) { near = false; if (t[i].colon) listed = storey; if (t[i].stop || !listed) { if (!t[i].colon) storey = ground = listed = false; } }
    if (t[i].stop) flat = false;
    if (no.some(p => t[i].start >= p.start && t[i].start < p.end)) continue;
    if (EXCEPT.test(w) && t[i + 1] && (SCOPE.test(words(t, i + 1, Math.min(t.length, i + 5))) || BELOW_IT.test(t[i + 1].w))) { out.doubt = true; continue; }
    if (WHERE.test(w)) { near = true; continue; }
    if (BESIDE.test(w) && t[i + 1] && !t[i + 1].breaks) { i++; continue; }
    // «٣ أدوار مع الأرضي» counts it, and puts nothing on it
    if (BELOW_IT.test(w) && !/^و?(?:مع|غير|شامل\S*|فيها|فيهم|عدا)$/u.test(t[i - 1]?.w || '')) { if (/^(?:تحت|تحته|تحتها)$/u.test(w) && ends(i + 1)) standing(i); storey = ground = onIt = true; near = false; continue; }
    let end = i + 1;
    while (end < t.length && end < i + 8 && !t[end].breaks) end++;
    const rest = words(t, i, end), scope = SCOPE.exec(rest)?.[0];
    if (scope) { storey = /دور|طابق|ارضي|اول|ثاني|ثالث/u.test(scope); flat = /شقه|وحده/u.test(scope); near = false; ground = /ارضي|سفلي/u.test(scope); onIt = ground && !joined(w); if (ground && !near && (/^[وف]?بال/u.test(w) || /^(?:في|تحت)$/u.test(t[i - 1]?.w || ''))) { standing(i); onIt = false; } i += scope.trim().split(' ').length - 1; continue; }
    const trade = TRADE.exec(rest)?.[0], topic = !trade && MATCH.find(x => x.re.test(rest)), said = trade || topic?.re.exec(rest)[0];
    if (said) {
      const n = said.trim().split(' ').length, id = topic?.id, home = id === 'type' && HOUSE.test(w);
      if (SHOPLIKE.test(w) && !near && !flat && !/^(?:صغير|منزلي|خاص|لكل|لل(?:شقه|شقق|منزل|سكان|تخزين))/u.test(t[i + n]?.w || '')) out.doubt = true;
      const room = /^[وفبل]*(?:ال)?مستودعا?$/u.test(w) && /^(?:صغير|منزلي|خاص|لكل|لل(?:شقه|شقق|منزل|سكان|تخزين))/u.test(t[i + n]?.w || '');
      if (!near && !room && (trade || (id === 'type' && !home) || ['shops', 'uses', 'docks', 'racks'].includes(id) || (fresh && SHOPLIKE.test(w) && ends(i + n)) || (id === 'offices' && !/^[وفبل]?(?:ال)?مكتب$/u.test(w)) || (id === 'school' && !/مصلي/u.test(w)) || (id === 'pitch' && !/غرف/u.test(w))
        || (ground && (['store', 'offices'].includes(id) || /ديواني/u.test(w))))) {
        // its whole name: «صالة رياضة», «معمل أسنان», «نادي رياضي»
        const after = t[i + n], more = after && !after.breaks && !joined(after.w) && !WHERE.test(after.w) && !BELOW_IT.test(after.w) && !PLAIN.test(after.w) && !STATES.test(after.w) && !isFiller(after.w) && !NUMBER.test(after.w) && !/[0-9]/u.test(after.w) && !SCOPE.test(words(t, i + n, Math.min(t.length, i + n + 4)));
        out.uses.push(quote(i - (/^و?(?:صاله|قاعه|غرفه)$/u.test(t[i - 1]?.w || '') && !t[i].breaks ? 1 : 0), i + n + (more ? 1 : 0)));
      }
      named = home && /^[وفبل]*(?:ال)?(?:مبني|بنايه)$/u.test(w) && n === 1;
      if (id === 'flats') flat = /(?:^| )[وفبل]?(?:كل|لكل|بكل) (?:ال)?شقه/u.test(said) || /^(?:فيها|فيه)$/u.test(t[i + n]?.w || '');
      if (['flats', 'bedrooms', 'living', 'majlis'].includes(id)) storey = ground = false;
      if (id === 'levels' && /ادوار (?:ال)?ارضي$/u.test(said)) storey = ground = onIt = true;
      i += n - 1; continue;
    }
    if (ground && !near && /^(?:ال)?تجاري(?:ه)?$/u.test(w)) { out.uses.push(quote(i, i + 1)); continue; }
    if (isFiller(w) || PLAIN.test(w) || STATES.test(w) || NUMBER.test(w) || /[0-9]/u.test(w) || [NOT, AHEAD, JOIN, LIMIT, GOES_ON].some(x => x.test ? x.test(w) : x(w)) || PLACED.test(w) || /^(?:×|\*|x|م|متر|مترا|م2|م²)$/u.test(w)) { named = first && isFiller(w) && w.length < 2; onIt = fresh; continue; }
    // «أبو محمد»، «أم خالد»
    if (/^و?(?:ابو|ام)$/u.test(w) && t[i + 1] && !t[i + 1].breaks) { i++; continue; }
    if (!near && !ORDINARY.test(w)) out.doubt = true;
    if (first) out.kind = true;
    // «تحت زحليقة وفوق كل دور شقتين»: the whole of what stands there, not the first word of a sentence («في الأرضي استخدم …»)
    else if (fresh && !near) {
      const n = ends(i + 1) ? 1 : ends(i + 2) ? 2 : 0;
      if (n) out.strange.push(quote(i, i + n));
    }
  }
  return { uses: [...new Set(out.uses)], strange: [...new Set(out.strange)], kind: out.kind, doubt: out.doubt };
}

/* The names of parts in one clause, in order; a scope («الدور الأول») is a head that names a place. */
function headsOf(t, from, to) {
  const heads = [];
  for (let i = from; i < to; i++) {
    const rest = words(t, i, Math.min(to, i + 8)), before = words(t, Math.max(from, i - 5), i), prev = heads[heads.length - 1];
    const scope = SCOPE.exec(rest)?.[0] || ((UNDER.test(t[i].w) || (/(?:^| )[وف]?في$/u.test(before) && IN.test(t[i].w))) && t[i].w);
    if (scope) {
      const n = scope.trim().split(' ').length;
      // «شقتين في الدور الثاني»: after a part it says where that part is
      if (!prev || prev.scope || (WHOLE.has(prev.id) && !(prev.id === 'levels' && i + n === to)) || joined(t[i].w)) heads.push({ scope: true, at: i, to: i + n });
      i += n - 1; continue;
    }
    // «قصر فخم ٢٠٠٠ متر»: the metres are no part of its style
    if (prev?.id === 'style' && prev.to === i && /^[0-9]/u.test(t[i].w) && /^(?:متر|م|م2|م²)$/u.test(t[i + 1]?.w || '') && i + 1 < to) { heads.push({ id: 'area', label: 'المساحة', at: i, to: i + 2 }); i++; continue; }
    const topic = MATCH.find(x => x.re.test(rest));
    if (!topic) continue;
    const n = topic.re.exec(rest)[0].trim().split(' ').length, own = prev && !prev.scope;
    // «فيلا لا داعي للمصعد»: the lift is refused, not the villa's purpose
    const purpose = own && !refused(t, prev.to, i) && (/^لل/u.test(t[i].w) || (/^ل/u.test(t[i].w) && ['people', 'access'].includes(topic.id)));
    // «معرض على الشارع مساحته …»: the street says where the showroom is
    const onStreet = own && topic.id === 'street' && INSIDE.has(prev.id) && /(?:^| )[وف]?(?:علي|من)$/u.test(before);
    // «مجلس له مدخل خاص»، «الوالدة تبي غرفتها تحت مع حمام»: what belongs to the part before it
    const theirs = own && INSIDE.has(topic.id) && ((INSIDE.has(prev.id) && /(?:^| )(?:لها|له|لهم|لكل منها)$/u.test(before))
      || (['people', 'access'].includes(prev.id) && t.slice(prev.to, i).some(x => /^[وفبل]*غرفت(?:ه|ها|هم)$/u.test(x.w))));
    // «ما أحب الدرج في الصالة»، «بدون درج عند المدخل»: where it must not be; «ما نبي في الفيلا مسبح»: the refusal is of what follows
    const barred = !WHOLE.has(topic.id) && own && /(?:^| )(?:في|داخل|علي|عند|(?<!خاليه? )من|بنص|وسط)$/u.test(before) && (refused(t, opening(t, prev.at, from), prev.at) || (prev.to < i && refused(t, prev.to, prev.to + 1)));
    if (!own && WHOLE.has(topic.id) && (/(?:^| )(?:في)$/u.test(before) || /^بال/u.test(t[i].w)) && refused(t, from, i) && t.slice(i + n, to).some((x, k) => MATCH.some(m => m.re.test(words(t, i + n + k, Math.min(to, i + n + k + 8)))))) { i += n - 1; continue; }
    // «مدرسة بنات»، «قصر فخم ٢٠٠٠ متر»
    if (own && prev.id === 'type' && prev.to === i && topic.id === 'people' && /مدرس|روض|كليه/u.test(words(t, prev.at, prev.to))) { prev.to = i + n; i += n - 1; continue; }
    // «مبنى ٣ ادوار تحت بقالة»: under the building there is a thing of its own
    const under = own && topic.id === 'type' && WHOLE.has(prev.id) && /(?:^| )تحت$/u.test(before) && !/^(?:ال|لل)/u.test(t[i].w) && !DWELLING.test(t[i].w);
    if (own && ((placed(before) && !under) || barred || purpose || onStreet || theirs || (SIZED.has(topic.id) && !(WHOLE.has(prev.id) && !heads.some(h => h.scope)) && !SIZED.has(prev.id)))) { i += n - 1; continue; }
    if (own && prev.id === topic.id && i > prev.to && t.slice(prev.to, i).every(x => NUMBER.test(x.w) && !joined(x.w))) { prev.to = i + n; i += n - 1; continue; }
    // «مساحة صالة التخزين»، «أبواب التحميل»: two names side by side, one thing
    if (own && prev.to === i && !joined(t[i].w)) {
      if (SIZED.has(prev.id) && !SIZED.has(topic.id)) { heads.pop(); heads.push({ id: topic.id, label: topic.label, at: i, to: i + n }); i += n - 1; continue; }
      if (prev.id === topic.id || (/^(?:ال|لل)/u.test(t[i].w) && !WHOLE.has(prev.id) && !/^(?:ال|لل)/u.test(t[prev.at].w)
        // «فيها مصعد الحديقة غير مطلوبة»: he asked for the one and refuses the other
        && !(wishAt(t, prev.at) && onlyNo(words(t, i + n, i + n < to ? to : t[to]?.colon ? clauseEnd(t, to + 1) : to))))) {
        if (prev.id === 'living' || (prev.id === 'entrance' && topic.id === 'docks')) Object.assign(prev, { id: topic.id, label: topic.label });
        prev.to = i + n; i += n - 1; continue;
      }
    }
    heads.push({ id: topic.id, label: topic.label, at: i, to: i + n });
    i += n - 1;
  }
  return heads;
}

const DWELLING = /^[وفبلك]*(?:ال|لل)?(?:فيلا|فيلتين|فلل|فله|بيت|بيوت|منزل|عمار\S*|مبني|مباني|برج|مجمع|مشروع|دو?بلكس|مستودع\S*|هنقر)/u;

/* «قبوو» is most likely «قبو». The names as people write them; a guess is only ever asked, never taken. */
const NAMES = ['فيلا', 'بيت', 'عمارة', 'مستودع', 'مستودعات', 'استراحة', 'شاليه', 'دوبلكس', 'مدرسة', 'مسجد', 'فندق', 'مصنع', 'ورشة', 'أرض', 'قطعة', 'مساحة', 'شارع', 'شمالي', 'جنوبي', 'شرقي', 'غربي',
  'واجهة', 'ارتداد', 'دور', 'دورين', 'أدوار', 'طابق', 'طوابق', 'أرضي', 'ملحق', 'قبو', 'بدروم', 'سرداب', 'سطح', 'شقة', 'شقق', 'شقتين', 'محلات', 'معرض', 'معارض', 'درج', 'مصعد', 'غرفة', 'غرفتين', 'غرف', 'جناح', 'ماستر', 'خادمة',
  'سائق', 'حارس', 'مجلس', 'مجلسين', 'مجالس', 'ديوانية', 'مقلط', 'طعام', 'صالة', 'صالات', 'معيشة', 'مطبخ', 'مطبخين', 'حمام', 'حمامات', 'حمامين', 'مغاسل', 'غسيل', 'مسبح', 'ملعب', 'نادي', 'سور', 'بوابة', 'بوابات', 'موقف',
  'مواقف', 'كراج', 'سيارات', 'سيارتين', 'مدخل', 'مدخلين', 'أبواب', 'رصيف', 'أرصفة', 'تحميل', 'تفريغ', 'شاحنات', 'رفوف', 'تخزين', 'تبريد', 'رافعة', 'رافعات', 'مكتب', 'مكاتب', 'اجتماعات', 'فصول', 'مصلى', 'مخزن', 'مخازن',
  'خزان', 'كهرباء', 'ارتفاع', 'خصوصية', 'إضاءة', 'تهوية', 'نوافذ', 'شبابيك', 'بلكونة', 'حديقة', 'حوش', 'فناء', 'مشب', 'حجر', 'رخام', 'تشطيب', 'ميزانية'].map(w => [norm(w), w]);
// one letter changed, added, dropped, or two swapped
function oneApart(a, b) {
  let i = 0, j = 0;
  while (i < a.length && a[i] === b[i]) i++;
  while (j < a.length - i && j < b.length - i && a[a.length - 1 - j] === b[b.length - 1 - j]) j++;
  const x = a.slice(i, a.length - j), y = b.slice(i, b.length - j);
  return (x.length < 2 && y.length < 2) || (x.length === 2 && x[0] === y[1] && x[1] === y[0] && y.length === 2);
}
/** The name a word was probably meant to be, with its «و» and «ال» kept, or null: one letter apart after the same
 *  first letter, or one held down («قبوو»). A shorter or longer form of a name («شمال») is a word of its own. */
export function nearest(word) {
  const whole = norm(word), [, lead, bare] = /^([وفبل]?(?:ال|لل)?)(.*)$/u.exec(whole);
  if (NAMES.some(([n]) => n === whole || n === bare)) return null;
  for (const [before, w] of lead ? [['', whole], [lead, bare]] : [['', whole]]) {
    const once = w.replace(/(.)\1+/gu, '$1');
    const hit = w.length > 2 && (NAMES.find(([n]) => n === once) || (w.length > 3 && NAMES.find(([n]) => n.length > 3 && n[0] === w[0] && !n.startsWith(w) && !w.startsWith(n) && oneApart(w, n))));
    if (hit) return before + (before.endsWith('ال') || before.endsWith('لل') ? hit[1].replace(/^ال/u, '') : hit[1]);
  }
  return null;
}

// Where the words that only describe a thing end: «مجلس رجال كبير».
const OF_WHOM = /^(?:رجال|نساء|حريم|ضيوف|عايله|عايلي|عايليه|اطفال|رييسي|رييسيه|شباب)$/u, ASKED = /^(?:ضروري|مهم|لازم|مطلوب|بس|فقط|جدا|مره|حيل|واحد)ه?$/u;
const describes = w => { w = w.replace(/^ال/u, ''); return !ASKED.test(w) && (OF_WHOM.test(w) || OF_ITS_OWN.test(w)); };
const described = (t, a, b) => { while (a < b && !t[a].breaks && describes(t[a].w)) a++; return a; };

// How a thing is to be: «ما تكون ضيقة»، «مو مظلم»، «ما ينشاف من برا»، «لا يكون صغير»
const HOW = /^(?:[يت]كون(?:ون)? (?!(?:فيه|فيها|له|لها|عندنا|عندي|موجود|هناك)(?: |$))|كان |(?:مظلم|مغط|لولبي|دايري|مسقوف|زجاج|خشب|حديد|رخام|ضيق|صغير|كبير|عالي|طويل|قصير|مكلف|غالي|عميق|معقد|بسيط|حار|بارد|مزعج|واضح|باين|بارز|مايل|مستطيل|مربع|غامق|فاتح|لامع|خشن|زلق|مزدحم|مكتوم|مشمس|قديم|كلاسيك|مودرن|تقليدي|فخم|مبالغ)\S*(?: |$)|[يتن](?:نشاف|شوف|بان|ظهر|زعج|شيل|طل|فتح|كشف|نكشف|ضيق|كلف|تعدي|وصل|سمع|طلع|نفتح|نسمع|صدر|سرب|حر|دخل)\S*(?: |$)|يبان|ينسمع)/u;
// «الملحق لا نحتاجه غالي»: after a whole refusal, what it costs or whom it bothers is his reason
const WITHOUT = /^[وف]?(?:بدون|بلا|بلاش|دون|من غير|من دون|عدم)(?: اي| اي نوع من)?$/u;
const COSTS = /^(?:(?:مكلف|غالي|مزعج|متعب|معقد|خطر|خطير)(?:ه|ين|ات)?|[يت](?:كلف|زعج|كشف|نكشف|تعب|اخذ|خوف|غرق|ضيق|زحم|خرب|حجب|سد|رفع|زيد)\S*)(?: |$)/u;
const REASON = /^(?:لان\S*|لانه\S*|عشان|علشان|بسبب|بس|لكن|يا|ومن|وشكرا|شكرا|و(?:لا|ما)|ف\S*|لو|اذا|حتي|توفير\S*|تقليل\S*|ابد\S*)$/u;
const OPINION = /(?:يستاهل|يناسب\S*|[نا]?فكر\S*|يفيد\S*|فايده|عاد|[نا]قدر\S*|يعجب\S*|عاجب\S*|[نا]حب\S*|مقتنع\S*|مفيد\S*|عملي\S*|محبذ\S*|[نا]حبذ\S*|مناسب\S*|[نا]فضل\S*|راغب\S*|[نا]رغب|نستفيد\S*|بنستفيد\S*|نستخدم\S*|بنستخدم\S*)(?: |$)/u;
const ITS_OBJECT = /^(?:(?:ما)?[انتي]?(?:بي|بغي|بغا|با|ريد|حتاج|فضل|رغب)|(?:ما)?ود(?:ي|نا)|(?:ما)?(?:يحتاج|يلزم))$/u, ITS_SUBJECT = /^ال(?!حين|ان$|يوم|سن[ةه]|عام|مر[هة]|فتر[هة]|وقت|مرحل[هة]|له$|صراح[هة]|بت[هة])/u;
const NO_VOCAB = new RegExp(`^(?:${NO_WORD}|${NO_MORE})$`, 'u'), HANGING = /^(?:لاا*|ما|مو|موب|مب|مش|مهو|مهوب|ماهو|ماهي|ليس|غير|بدون|بلا|له|لها|لهم|فيه|فيها|في|ما(?:في|فيه|فيها|له|لها)|يوجد|موجوده?)$/u;
// «المجلس: مو مرتبط بالصالة»، «الدرج: ما ياخذ من الصالة»، «ما يضيق الصالة»: the second name is reached through a place word or
// another verb, so the «ما» is not of it. «ما نرغب بالمسبح»، «استغنينا عن القبو» are.
const PLACE = /^[وف]?(?:من|علي|عن|ضمن|بين|عند|ب?(?:نص|وسط|داخل|جنب|طرف)|علاقه)$/u;
function ofPlace(t, a, h) {
  const n = t.findIndex((x, i) => i >= a && i < h.at && NOT.test(x.w));
  if (n < 0 || !/^[وف]?(?:ما|لا|مو|موب|مب|مش|غير|ليس|مهو|مهوب|ماهو|ماهي|ما(?:له|لها))$/u.test(t[n].w)) return false;
  let first = n + 1;
  if (first < h.at && OF_IT.test(t[n].w + ' ' + t[first].w)) while (first < h.at && NO_VOCAB.test(t[first].w)) first++;
  else if (first < h.at - 1 && WANT.test(t[first].w) && /^[يت]/u.test(t[first + 1].w)) first++;
  const mid = t.slice(first, h.at).filter(x => !PLACE.test(x.w)), placed = t.slice(n + 1, h.at).some(x => PLACE.test(x.w)) || /^(?:بال|لل)/u.test(t[h.at].w);
  if (t.slice(n, h.at).some(x => /^علاقه$/u.test(x.w))) return true;
  if (mid.some(x => OPINION.test(x.w)) || (mid.length && mid.every(x => NO_VOCAB.test(x.w) || isFiller(x.w)))) return false;
  return placed || (mid.length > 0 && /^[يت]\S{2,}$/u.test(mid[0].w));
}
/** What the words from ``a`` say of the thing named before them: ``no`` (he does not want it), ``how`` (how it is to be),
 *  ``ask`` (a «ما» or «لا» with words that nobody here knows: shown and asked), or '' when no «ما» or «لا» opens them. */
function verdict(t, a, b) {
  if (a >= b) return '';
  const said = words(t, a, b), how = from => from < b && (HOW.test(words(t, from, b)) || t.slice(from, b).every(x => describes(x.w)) || LIES.test('ما ' + words(t, from, b)));
  if (/^(?:بس )?(?:اذا|لو|ان) (?!سمحت|تكرم|الله|شاء|شا(?: |$)|فضلك)/u.test(said)) return 'how';
  if (!NOT.test(t[a].w) && !NO_VOCAB.test(t[a].w)) return '';
  if (onlyNo(said)) return 'no';
  // «المسبح بلاش يكلف كثير»: let it be, it costs a lot
  if (/^[وف]?بلاش$/u.test(t[a].w) && t[a + 1] && a + 1 < b && /^ي/u.test(t[a + 1].w) && COSTS.test(words(t, a + 1, b))) return 'no';
  let j = a; while (j < b && NO_VOCAB.test(t[j].w)) j++;
  let k = j; while (k > a && HANGING.test(t[k - 1].w)) k--;
  // «القبو ما نبيه لان فيه مشاكل»: of the thing itself, whatever follows; «ما نبيه الا اذا رخيص» leaves the door open
  const costs = j < b && COSTS.test(words(t, j, b)), complete = words(t, a, j);
  // «صالة بدون تكلف»: how it is to be. «ما نبيه مكلف»: he wants it cheap, or does not want it because it is dear
  if (costs && WITHOUT.test(complete)) return 'how';
  if (costs && j > a && onlyNo(complete)) { if (/(?:^| )(?:ما)?[انتي]?(?:بي|بغي|بغا|با|ريد)(?:ه|ها|هم)?$/u.test(complete)) return 'ask'; if (!/^(?:ما|مو|موب|مب|مش|غير|ليس)$/u.test(complete) && (complete !== 'لا' || !/^[يت]/u.test(t[j].w))) return 'no'; }
  if (k > a && onlyNo(words(t, a, k)) && OF_IT.test(words(t, a, k))) return how(j) || /^الا (?:اذا|لو|ان)(?: |$)/u.test(words(t, k, b)) ? 'how' : ONLY.test(said) ? 'ask' : 'no';
  // «مصعد ولا يوجد مخطط»، «المصعد ما فيه شك»، «عيادة، وما أبي تنويم»: talk beside the thing, or another clause
  if (/^و/u.test(t[a].w) || [NO_PLAN, ONLY, TALK].some(re => re.test(said))) return '';
  if (NOT.test(t[a].w) && !refused(t, a, b)) return '';
  if (how(j) || how(a + 1)) return NOT.test(t[a].w) ? 'how' : '';
  if (j > a && onlyNo(words(t, a, j)) && REASON.test(t[j].w)) return 'no';
  // «ما نبي زحمة», «ممنوع الاختلاط»: what is refused is named after the refusal, so it is not the thing before it.
  if (k > a && onlyNo(words(t, a, k)) && !(k < b && (ITS_OBJECT.test(t[k - 1].w) || ITS_SUBJECT.test(t[k].w)))) return 'no';
  if (OPINION.test(said) && t.slice(a, Math.max(j, a + 1)).some(x => NOT.test(x.w))) return 'no';
  // «مجلس بدون عمدان»: what it is to be without
  if (/^(?:بدون|بلا|دون)$/u.test(t[a].w) && b > a + 1) return 'how';
  return NOT.test(t[a].w) ? 'ask' : '';
}

/** What each line of his is to the lines around it, by the place of its first word in ``t``: ``no`` (a refusal over the
 *  list below it), ``yes`` (a list of its own begins) or ``answer`` (to the name on the line above). A line that is none of
 *  these is not in the answer. Where a refusal can belong to the name above it or to the one below, and nothing tells
 *  which, those lines are ``unsure`` from the first of them. */
// «1- مسبح⏎2- قبو⏎- مجلس»، «1- مسبح⏎2- قبو⏎1- مجلس»: another way of counting is another list
const otherList = (over, mark) => !!mark && !!over.bullet && (/^(?:1st|nth)$/u.test(mark) !== /^(?:1st|nth)$/u.test(over.bullet) || (mark === '1st' ? !!over.nth : mark !== 'nth' && mark !== over.bullet));
const lineEnd = (t, a) => { let b = a + 1; while (b < t.length && !t[b].line) b++; return b; };
const DIRECTION = /(?:^| )(?:ال)?(?:شمال|جنوب|شرق|غرب)(?:ي|يه)?(?= |$)/u;
const isFact = (t, a, b) => t.slice(a, b).some(x => /^[0-9]/u.test(x.w)) || NUMBER.test(t[a].w) || headsOf(t, a, b).some(h => !h.scope && FACT.has(h.id) && h.id !== 'levels') || DIRECTION.test(words(t, a, b)) || /^(?:ال)?(?:ميزاني[^ ]*|تكلف[^ ]*|مده|تسليم)(?= )/u.test(words(t, a, b));
const FACT = new Set(['land', 'size', 'area', 'corner', 'street', 'city', 'levels', 'setback']);
function readLines(t, text) {
  const rows = [], role = new Map();
  // «لا، غالي»، «ما نبيه، البيت صغير» under a name: the answer, and then his reason, which answers nothing
  t.forEach((x, i) => {
    const last = rows[rows.length - 1];
    if (!i || x.line) rows.push({ a: i, b: i });
    else if (rows.length > 1 && !last.tail && x.breaks && !x.colon && !CORRECTS.test(x.w) && onlyNo(words(t, last.a, i))) rows.push({ a: i, b: i, tail: true });
    rows[rows.length - 1].b = i + 1;
  });
  for (const row of rows) {
    const { a, b } = row, tail = text.slice(t[b - 1].end, b < t.length ? t[b].start : undefined).split('\n')[0], heads = headsOf(t, a, b).filter(h => !h.scope);
    Object.assign(row, { said: words(t, a, b), heads, colon: tail.includes(':'), ask: /[:?؟]/u.test(tail), gap: t[a].gap, bullet: t[a].bullet, cross: t[a].mark && b === a + 1,
      name: heads.length === 1 && heads[0].at === a && described(t, heads[0].to, b) === b && b - a <= 5 && !t.slice(a + 1, b).some(x => x.breaks) && !BUILDING.has(heads[0].id) });
    row.no = row.cross || refused(t, a, b) || onlyNo(row.said);
    // «الأرضي»، «٤ غرف نوم»، «المجلس: ٥×٦»، «الشارع شمالي»: what a refused list does not hold
    row.scope = headsOf(t, a, b)[0]?.scope && headsOf(t, a, b)[0].at === a; row.numbered = /^[0-9]/u.test(row.said) || NUMBER.test(t[a].w);
    row.fact = isFact(t, a, b) || heads.some(h => h.id === 'levels');
    row.over = !heads.length && !row.name && !ONLY.test(row.said) && !NO_PLAN.test(row.said) && (row.cross || REFUSING_LINE.test(row.said) || (row.colon && refusingTitle(t, a, b)));
  }
  const answer = row => { row.answer = true; role.set(row.a, { kind: 'answer', no: (row.no && (!YES.test(row.said) || onlyNo(row.said))) || NONE.test(row.said), to: row.b }); };
  // «لا»، «غير مطلوب»، «نعم إذا أمكن»، «كبير»: a line that says yes or no, or how big, and nothing else
  const replies = row => ANSWER.test(row.said) || onlyNo(row.said) || (/^(?:نعم|ايوه|ايوا|ايه|اكيد|طبعا)(?= )/u.test(row.said) && row.b - row.a <= 6) || (!row.heads.length && row.b - row.a <= 4 && !NO_PLAN.test(row.said) && (YES.test(row.said) || NONE.test(row.said) || NUMBER.test(row.said) || /^واحده?$|^(?:ال)?عدد [0-9]+$/u.test(row.said) || (row.no && refusingTitle(t, row.a, row.b))));
  // «المصعد؟⏎نعم», «القبو:⏎غير مطلوب»: the name asks for its answer
  rows.forEach((row, r) => {
    const above = rows[r - 1];
    if (!above?.name || !above.ask || row.colon || (row.name && row.ask) || (row.bullet && !above.bullet)) return;
    const own = row.heads.every(h => h.id === above.heads[0].id || SIZED.has(h.id) || (h.id === 'rooms' && /^[0-9]/u.test(row.said)));
    if (YES.test(row.said) || (own && (row.no || replies(row) || /^[0-9]/u.test(row.said) || NUMBER.test(row.said)))) answer(row);
  });
  // «المسبح⏎غير مطلوب⏎المصعد⏎نعم»: names without a mark. What an answer can be:
  const plain = row => !!row && row.name && !row.ask && !row.bullet;
  // «كبير»، «٥×٧»، «٢»: how big or how many, which says nothing about a refusal beside it
  const quality = row => !!row && !row.gap && !row.bullet && !row.colon && !row.no && !NONE.test(row.said) && !YES.test(row.said) && !row.name
    && (/^واحده?$|^(?:ال)?عدد [0-9]+$|^[0-9]+$/u.test(row.said) || NUMBER.test(row.said) || (row.b - row.a <= 5 && t.slice(row.a, row.b).every(x => describes(x.w)))
      || (row.b - row.a <= 5 && /^[0-9]/u.test(row.said) && row.heads.length > 0 && row.heads.every(h => SIZED.has(h.id))));
  const says = row => !!row && !row.gap && !row.bullet && !row.colon && !quality(row) && (row.cross || (replies(row) && (!row.no || YES.test(row.said) || onlyNo(row.said) || [ANSWER, NONE, REFUSING_LINE].some(re => re.test(row.said)))));
  // «لا»، «نعم»: never a heading; «ما نبي»، «مطلوب» can be one
  const strong = row => row.cross || (row.no || NONE.test(row.said) ? SURE_NO.test(row.said) || (onlyNo(row.said) && (OF_IT.test(row.said) || !REFUSING_LINE.test(row.said))) : !TITLE.test(row.said));
  // what can stand in a refused list: a thing with no size, no number and no place of its own; not the land, a floor or a sentence
  // or a condition («قبو اذا امكن»)
  const item = row => !!row && !row.tail && !row.over && !row.ask && !/(?:^| )(?:اذا|لو|ان) (?:امكن|يمدي|ممكن|يمكن|سمح|فيه|كان)|(?:^| )(?:اختياري|يفضل)/u.test(row.said) && !row.scope && !row.numbered && !row.fact && !wished(t, row.a, row.heads[0]?.at ?? row.b)
    && (row.heads.length ? !(/^وال/u.test(t[row.a].w) && states(t, row.heads[0].to, row.b)) : row.b - row.a <= 3 && !t.slice(row.a, row.b).some(x => isFiller(x.w)) && !quality(row));
  const pairs = rows.filter((row, r) => plain(rows[r - 1]) && says(row)), form = pairs.some(strong), definite = row => /^ال/u.test(row.said);
  // «- مسبح⏎⏎- قبو⏎⏎- ملحق»: a blank line between every two of its lines parts nothing
  const apart = r => { let n = 0; while (rows[++r]?.bullet) { if (!rows[r].gap) return false; n++; } return n > 0; };
  // «موضوع القبو⏎ما نبيه»، «مسبح وملحق⏎ما نبيهم»: a refusal of what the line above names, whatever that line looks like; and
  // «الملحق⏎لا نفكر فيه»: words beside a «لا» that nobody here knows. Never a wish with its refusal lost: both are shown and asked.
  const clauseOf = (h, floor) => { let from = h.at; while (from > floor && !t[from].breaks) from--; return opening(t, h.at, from); };
  const doubt = (from, row) => { role.set(from, { kind: 'unsure', from, to: row.b }); row.answer = true; };
  rows.forEach((row, r) => {
    const above = rows[r - 1];
    let past = row.a; while (past < row.b && NO_VOCAB.test(t[past].w)) past++;
    const costs = !!above && past > row.a && past < row.b && COSTS.test(words(t, past, row.b)) && !WITHOUT.test(words(t, row.a, past)) && row.heads.every(h => h.id === 'area' || SIZED.has(h.id) || BUILDING.has(h.id) || h.id === 'yard');
    if (!above || above.answer || row.answer || (row.heads.length && !costs) || row.colon || row.scope) return;
    const things = above.heads.filter(h => !BUILDING.has(h.id)), next = rows[r + 1];
    // «... الملحق⏎ما نبيه يحتاج صيانة»: of the thing above, whatever follows
    let led = past; while (led > row.a && !(onlyNo(words(t, row.a, led)) && OF_IT.test(words(t, row.a, led)))) led--;
    const of = (onlyNo(row.said) && OF_IT.test(row.said)) || (led > row.a && !above.name && !row.heads.length && !/ (?:هو|هي|هم|هما)$/u.test(row.said) && verdict(t, row.a, row.b) !== 'how');
    if ((row.bullet && !above.bullet) || row.tail) return;
    // «قبو⏎مسبح⏎ملحق⏎كلهم ما نبيهم»
    let first = r - 1; if (of && OF_THEM.test(row.said)) while (rows[first].name && !rows[first].gap && rows[first - 1]?.name && !rows[first - 1].answer) first--;
    if (first < r - 1) doubt(rows[first].a, row);
    // «الملحق⏎ما نبيه يكلف كثير»: he wants it cheap, or does not want it
    else if (costs && things.length && !row.gap && !above.over && !above.colon && verdict(t, row.a, row.b) === 'ask') doubt(above.name ? above.a : clauseOf(things[things.length - 1], above.a), row);
    else if (row.heads.length) return;
    else if (above.name && !above.ask && ((of && above.bullet) || (row.gap && !above.bullet && onlyNo(row.said) && strong(row)))) answer(row);
    // «المطبخ⏎ما نبيه مفتوح»، «صالة⏎لا تكون ضيقة»، «مصعد⏎اذا ما كان مكلف»: how he wants it is no refusal of it
    else if (plain(above) && !row.gap && row.b - row.a <= 6 && !says(row) && verdict(t, row.a, row.b) === 'how') { role.set(row.a, { kind: 'answer', to: row.b }); row.answer = true; }
    else if (plain(above) && !row.gap && row.b - row.a <= 6 && !says(row) && ![NO_PLAN, ONLY, TALK].some(re => re.test(row.said)) && verdict(t, row.a, row.b) === 'no') answer(row);
    // «المسبح والقبو⏎ما نبي⏎حديقة»: of the two above it, or over what is below it?
    else if (row.over && !of && !row.gap && things.length > 1 && things.length === above.heads.length && above.b - above.a <= 6 && !above.colon && /^ال/u.test(above.said)) {
      let last = r; if (next && !next.gap && !next.bullet) while (item(rows[last + 1]) && !rows[last + 1].gap) last++;
      doubt(above.a, rows[last]);
    }
    // «مسبح وملحق⏎لا»، «ملحق للسائق والخادمة⏎غير مطلوب»: no pronoun, but nothing else it could be said of
    else if ((of || (onlyNo(row.said) && things.length > 0 && !row.bullet && (strong(row) || !next || next.gap || !item(next)))) && !above.name && !above.over && !above.colon && (things.length || (!above.heads.length && !above.no && above.b - above.a <= 5))) {
      const short = above.b - above.a <= 6 && things.length === above.heads.length, k = things[Math.max(0, things.length - (OF_THEM.test(row.said) ? 2 : 1))];
      doubt(short || !k ? above.a : clauseOf(k, above.a), row);
    } else if (plain(above) && row.no && !row.gap && !says(row) && !quality(row) && row.b - row.a <= 5 && ![NO_PLAN, ONLY, TALK].some(re => re.test(row.said))) doubt(above.a, row);
  });
  let list = false;
  rows.forEach((row, r) => {
    if (row.answer) return;
    if (row.gap) list = false;
    const next = rows[r + 1];
    if (plain(rows[r - 1]) && quality(row)) { answer(row); return; }
    if (plain(rows[r - 1]) && says(row)) {
      // the pairs that follow: a form goes on to its last answer, a list ends with a name
      let e = r + 1; while (plain(rows[e]) && (says(rows[e + 1]) || quality(rows[e + 1]))) e += 2;
      const above = rows[r - 2], listed = !!above && !rows[r - 1].gap && (plain(above) || (quality(above) && plain(rows[r - 3])));
      let last = r; while (item(rows[last + 1]) && !says(rows[last + 1]) && !(last > r && rows[last + 1].gap)) last++;
      const things = rows.slice(r + 1, last + 1).reduce((n, x) => n + Math.max(1, x.heads.length), 0);
      const lone = listed && item(next) && e === r + 1;
      // «… مصعد⏎ملحق علوي⏎لا شكرا»: one «لا» at the end of a list of wishes; «مصعد⏎ما نبي⏎٣ أدوار أو قبو»
      const odd = row.no && pairs.length === 1 && !OF_IT.test(row.said) && (strong(row) ? !!above && !rows[r - 1].gap && !above.answer && (listed || item(above)) && definite(above) === definite(rows[r - 1])
        : !!next && next.numbered && next.heads.some(h => h.id === 'levels') && !definite(rows[r - 1]));
      if (odd) { role.set(rows[r - 1].a, { kind: 'unsure', from: rows[r - 1].a, to: rows[strong(row) ? r : Math.max(last, r + 1)].b }); return; }
      if (strong(row) || (form && !lone) || !next || (row.no && !item(next)) || (!list && !item(rows[e]))) { answer(row); return; }
      if (row.no && !list && (!listed || form) && !next.bullet && (form || things < 2 || next.gap || e > r + 1 || definite(rows[r - 1]))) { role.set(rows[r - 1].a, { kind: 'unsure', from: rows[r - 1].a, to: rows[Math.max(last, Math.min(e, rows.length - 1))].b }); return; }
    }
    if (!next || [...role.values()].some(x => x.kind === 'unsure' && row.a >= x.from && row.b <= x.to)) return;
    if (row.over && (next.bullet || item(next) || next.heads.some(h => h.id === 'levels' && !next.numbered) || (row.colon && next.heads.length > 0) || headsOf(t, row.b, Math.min(t.length, row.b + 8)).some(h => !h.scope && !BUILDING.has(h.id)))) {
      role.set(row.a, { kind: 'no', to: row.b, bullet: next.bullet, gap: !row.bullet && next.bullet && apart(r + 1) }); list = true;
    } else if (!row.heads.length && !row.no && (row.colon || NEW_LIST.test(row.said) || TITLE.test(row.said))) { role.set(row.a, { kind: 'yes' }); list = TITLE.test(row.said) || list; }
  });
  return role;
}

/** {parts:[{ids, label, where, quote, negated, name, start, end, again}], unread:[quote], guesses:[{word, instead,
 *  start, end}]}, the parts in the order the page lists them. ``start`` and ``end`` are places in ``text``; ``again`` is where a refused part is named
 *  once more in the same breath («بدون مطبخ والمطبخ كبير»). */
export function saidParts(text) {
  // A refusal of his never disappears: where one stood over lines that were not read as its list, it is shown whole with them.
  const first = sorted(text, []);
  return first.lost.length ? sorted(text, first.lost).read : first.read;
}

// «بدون …»، «ما نبي …»، «لا يوجد …»: what is refused is still to be named
const hangs = said => WITHOUT.test(said) || (/^[وف]?(?:ما|لا|مافي|مافيه) ?(?:[ناي]?\S+)?$/u.test(said) && said !== 'لا' && (/(?: |^ما)في(?:ه|ها)?$/u.test(said) || !/(?:ه|ها|هم|هما|داعي|(?:ضروري|لازم|مهم|مطلوب)(?:ه|ين|ات)?)$/u.test(said)));
const AFTER = /^[وف]?(?:مع|في|علي|من|الي|عند|جنب|بجانب|بجنب|قرب|قريب|تحت|فوق|بين|عن|خلف|ورا|قدام|امام|حول|داخل|لل?)$/u, TIMES = /^(?:[×*x]|في|ب)$/u;
// «القبو: لا / المسبح: لا / المصعد: نعم»، «القبو: لا المسبح: لا»: on one line, the name before a colon opens a pair of its own. It
// begins after his last mark, or else with the whole name that ends at the colon: «غرف النوم» and «صالة الطعام» are one name, and what
// stands before it is the answer of the field before.
function pairs(t, text) {
  const figure = i => /^[0-9]/u.test(t[i].w) || NUMBER.test(t[i].w), definite = i => /^[وفب]?ال/u.test(t[i].w);
  const spans = (from, c) => { const found = []; for (let i = Math.max(from, c - 4); i < c; i++) { const h = (i === from || !AFTER.test(t[i - 1].w)) && headsOf(t, i, c).find(y => y.at === i && y.to === c); if (h) found.push({ i, h }); } return found; };
  // «بدون ملحق المطبخ: مغلق»، «٤ غرف نوم الواجهة: حجر»، «قريب من المدخل الصالة: كبيرة»: two names, not one
  const apart = (names, two) => { const [one] = names; return (two || definite(one.i) || t[one.i].w === 'ماستر' ? names.slice(1).find(({ i, h }) => { const [first] = headsOf(t, one.i, i);
    return first?.at === one.i && first.to === i && !first.scope && first.id === one.h.id && h.id !== one.h.id && !h.scope && !['people', 'access', 'type'].includes(h.id) && !(h.id === 'staff' && one.i + 1 === i && !definite(one.i)); }) : null) ?? one; };
  let prev = -1, field = [0, 0];
  t.forEach((x, c) => {
    if (x.line) prev = -1;
    if (!x.colon || !c) return;
    let start = c - 1; while (start > Math.max(prev, 0) && !t[start].breaks && !t[start].line) start--;
    const open = prev >= 0 && start === prev, from = Math.max(start, 0);
    let at = -1;
    // «المسبح / القبو: لا»، «الغرف/الدور: ١٦»: two names before one answer. Of a longer row («المسبح / القبو / المصعد: لا»), or of one that
    // stands after another field («المجلس: ٥×٦ / المسبح / القبو: لا»), nobody can be sure whose the answer is
    const slashed = i => i > 0 && !t[i].line && !t[i].colon && /\//u.test(text.slice(t[i - 1].end, t[i].start)), begins = k => { let i = k - 1; while (i > 0 && !t[i].breaks && !t[i].line && !t[i].colon && !slashed(i)) i--; return i; };
    const name = begins(c); let row = name, many = 0;
    for (let k; slashed(row); row = k, many++) { k = begins(row); if ((many && definite(k) !== definite(name)) || !headsOf(t, k, row).some(h => h.at === k && h.to === row && !h.scope && !BUILDING.has(h.id) && !FACT.has(h.id))) break; }
    // «مجلس / صالة / مسبح / قبو: لا» after another of his requests is a list, and the answer the last one's
    const opens = !row || t[row].line || t[row].colon || !/[/|•·]/u.test(text.slice(t[row - 1].end, t[row].start));
    // «مصعد / ملحق: لا يوجد / المدخل من الجنوب»: the marks part his requests
    const next = clauseEnd(t, c + 1), onward = next < t.length && slashed(next), both = definite(name) && definite(row);
    if (many && onward && !both) many = 0;
    if (many === 1 && opens && !onward) t[name].slash = { from: row, sure: true }; else if (many && (opens || both)) t[name].slash = { from: row };
    for (let i = c - 1; i > from && at < 0; i--) if (!(many && i > row) && (t[i].breaks || !text.slice(t[i - 1].end, t[i].start).startsWith('/')) && /[/|•·\\→\t]/u.test(text.slice(t[i - 1].end, t[i].start)) && !(figure(i) && figure(i - 1))) at = i;
    if (at < 0) {
      const names = spans(from, c);
      if (!open) {
        // «المصعد مو ضروري الصالة: واسعة»، «ما نبي مسبح الصالة: واسعة»: a whole refusal ends before the next name
        if (names.length) {
          const [{ i: one }] = names, last = headsOf(t, from, one).filter(h => !h.scope).pop(), said = last ? words(t, last.to, one) : '';
          let bare = false; for (let j = one - 1; j >= from && j >= one - 3 && !bare; j--) bare = hangs(words(t, j, one));
          if (said && onlyNo(said) && !hangs(said)) at = one; else if (bare && apart(names, true).i > one) at = apart(names, true).i;
        }
      } else {
        // a heading («المطلوب:»، «الدور الاول:») is no field of its own: what follows it is a name or a wish
        const heading = !/(?:^| )(?:ال)?(?:ادوار|طوابق)$|^(?:ال)?(?:ارتفاع|عرض|طول|عمق|مساحه|سماكه) /u.test(words(t, ...field)) && !headsOf(t, ...field).some(h => !h.scope && (h.to === field[1] || described(t, h.to, field[1]) === field[1]));
        if (names.length) {
          const one = names[0].i;
          at = apart(names, one === prev ? !heading : figure(one - 1) || hangs(words(t, prev, one))).i;
        } else {
          at = headsOf(t, prev, c).filter(h => described(t, h.to, c) === c).pop()?.at ?? -1;
          // «السونا: لا الشواية: نعم»: a name nobody here knows, after an answer that needs nothing after it
          if (at < 0) for (at = Math.min(c - 1, prev + 10); at > prev && !(said => (onlyNo(said) && (!hangs(said) || definite(at))) || NUMBER.test(said) || (AGREES.test(said) && !said.includes(' ')))(words(t, prev, at)); at--);
        }
        const ahead = () => { while (at > prev && (AHEAD.test(t[at - 1].w) || t[at - 1].w === 'نوع')) at--; };
        ahead();
        // «المطلوب: ٥ غرف نوم: وحدة ماستر»: the figure is of the name after it only where the field before has its answer without it
        if (at > prev && figure(at - 1) && !definite(at)) {
          const rest = words(t, prev, at - 1), counted = /^[0-9]+$/u.test(t[c].w) && (!t[c + 1] || t[c + 1].breaks || t[c + 1].line || headsOf(t, c + 1, Math.min(t.length, c + 5))[0]?.at === c + 1);
          if (rest ? !TIMES.test(t[at - 2].w) && !hangs(rest) && !counted : heading) { at--; ahead(); }
        }
      }
    }
    if (at > from) t[at].breaks = true;
    field = [Math.max(from, at), c]; prev = x.line ? -1 : c;
  });
  return t;
}
// «بدون مسبح/قبو»، «لا نريد غرفة سائق/خادمة»، «المسبح و القبو غير مطلوبين»: names that his mark, or a «و» or «أو» standing alone, joins
// under one refusal. Read as one only where nothing else can be meant: two names, or all with «ال», and the clause ends with them. Where
// it may be of one or of all, the names are shown whole with the refusal. Anything else is left as it stands.
const EVERY_HOME = new Set(['majlis', 'living', 'kitchen', 'bedrooms', 'bath', 'rooms']), 
  // what he can rule out by its name alone: not the budget, the family, the street or how it looks
  REFUSABLE = new Set([...EVERY_HOME, 'yard', 'annex', 'basement', 'roof', 'flats', 'shops', 'stair', 'lift', 'staff', 'dining', 'lobby', 'pool', 'pitch', 'fence', 'parking', 'entrance', 'docks', 'racks', 'offices', 'school', 'prayer', 'store']),
  BECAUSE = /^(?:لان\S*|عشان|علشان|بسبب)$/u;
// «المسبح لا يوجد نبي ملحق»، «المواقف: لا وفيها مصعد»، «الحديقة غير مطلوبة ومصعد»: what stands after a name and its refusal is not refused
// with it: a wish of its own begins there; where it may be either («سور لا نبي ملحق»، «حديقة غير مطلوبة ومصعد») his words are shown whole.
const clauseEnd = (t, i) => { while (i < t.length && !t[i].breaks) i++; return i; };
function afterNo(t) {
  const thing = h => !!h && !h.scope && REFUSABLE.has(h.id), the = h => /^[وفب]?(?:ال|لل)/u.test(t[h.at].w);
  let last = null;
  for (let from = 0, to; from < t.length; from = to) {
    to = clauseEnd(t, from + 1);
    const heads = t[from].vague ? [] : headsOf(t, from, to);
    for (let k = -1; k < heads.length - 1; k++) {
      const colon = k < 0, before = colon ? t[from].colon && last : heads[k], next = heads[k + 1];
      if (!thing(before) || !thing(next)) continue;
      const asks = next.at > from && !/^و/u.test(t[next.at].w) && ASKS_FOR.test(t[next.at - 1].w), at = asks ? next.at - 1 : next.at, start = colon ? from : before.to, no = at > start ? words(t, start, at) : '';
      // «الملحق غير مطلوب المصعد»: with no mark between them it may be the one or the other
      const either = !asks && !joined(t[at].w) && !colon && the(before) && the(next) && next.to === to && !t[to]?.colon && /^(?:غير|مو|مهو|مب|موب|مش) \S+$/u.test(no);
      if (!no || !onlyNo(no) || !(asks || either || joined(t[at].w))) continue;
      // «حوش ما نبي مسبح»، «السطح: لا يوجد ملحق»: a refusal of what follows it; «سور لا نبي ملحق» may be either
      const turned = asks && !/^و|^[وف]?مع$/u.test(t[at].w) && NOT.test(t[at - 1].w) && !(t[at - 1].w === 'لا' && /^في/u.test(t[at].w));
      if (turned && !(t[at - 1].w === 'لا' && /^(?:ابي|نبي|ا?ن?بغ[يا])$/u.test(t[at].w))) continue;
      const rest = words(t, next.to, heads[k + 2]?.at ?? to);
      if (!asks && (onlyNo(rest) || AGREES.test(rest) || (next.to === to && t[to]?.colon) || (!colon && !either && the(before) && the(next)))) continue;
      // «وقبو غير مطلوب والمدخل من الجنوب»: something is said of the second
      const said = !!rest && !/^(?:ايضا|كمان|كذلك|برضو|برضه|بعد|نفس)(?: |$)/u.test(rest);
      if (asks ? !turned : !either && (said || (the(before) && !the(next)))) t[at].breaks = true;
      else { const a = colon ? last.at : before.at; for (let i = a; i < to; i++) t[i].vague = true; t[a].breaks = true; if (t[to]) t[to].breaks = true; }
      break;
    }
    last = heads[heads.length - 1] ?? null;
  }
  return t;
}
function links(t) {
  const thing = h => !!h && !h.scope && REFUSABLE.has(h.id);
  // «بدون قبو أو أي ملحق»، «ما نبي مسبح أو حتى قبو»
  for (let i = 1; i < t.length - 1; i++) if (/^(?:و?اي|و?حتي|ايضا|كمان|كذلك)$/u.test(t[i].w) && !t[i].breaks && !t[i + 1].breaks && (/^و/u.test(t[i].w) || /^(?:و|او)$/u.test(t[i - 1].w))) {
    let a = i; while (a > 0 && i - a < 8 && !t[a].breaks) a--;
    if (!refused(t, a, i) || !headsOf(t, i + 1, Math.min(t.length, i + 4)).some(h => h.at === i + 1)) continue;
    if (/^و/u.test(t[i].w)) Object.assign(t[i + 1], { w: 'و' + t[i + 1].w, start: t[i].start });
    t.splice(i, 1);
  }
  const gone = new Set();
  for (let from = 0, to; from < t.length; from = to) {
    to = from + 1; while (to < t.length && (!t[to].breaks || t[to].cut)) to++;
    // «مطبخ مفتوح/مغلق»، «مكة/الشوقية»: what names nothing goes on with the words before it
    for (let i = from + 1; i < to; i++) if (/^[/-]/u.test(t[i].cut) && !/^[0-9]/u.test(t[i].w) && ![NOT, AHEAD, NUMBER, JOIN, LIMIT, WANT, NO_VOCAB, AGREES].some(re => re.test(t[i].w)) && (/^[/-]$/u.test(t[i].cut) || describes(t[i].w)) && !headsOf(t, i, Math.min(to, i + 8)).some(h => h.at === i)) { t[i].breaks = false; t[i].cut = ''; }
    const items = [{ at: from, kind: '' }];
    for (let i = from + 1; i < to; i++) {
      const lone = /^(?:و|او|و(?:كذلك|كمان|ايضا|برضو|برضه))$/u.test(t[i].w) && !t[i].cut && i + 1 < to && !t[i + 1].cut;
      if (lone || t[i].cut) { items[items.length - 1].end = i; items.push(lone ? { at: i + 1, kind: t[i].w } : { at: i, kind: t[i].cut.includes('&') ? '&' : t[i].cut }); if (lone) i++; }
    }
    items[items.length - 1].end = to;
    if (items.length < 2) continue;
    for (const x of items) {
      x.heads = headsOf(t, x.at, x.end).filter((h, i, all) => !h.scope && !(h.id === 'people' && all[i - 1]?.to === h.at));
      // «مجلس النساء»: which one it is belongs to the name
      const past = h => { let i = h.to; while (i < x.end && OF_WHOM.test(t[i].w.replace(/^ال/u, ''))) i++; return i; }, own = x.heads[0], last = x.heads[x.heads.length - 1];
      if (thing(own) && own.at === x.at && !(past(own) === x.end && t[x.end]?.colon)) x.name = past(own);
      x.bare = x.name === x.end && !t.slice(x.at, x.end).some(y => /[0-9]/u.test(y.w) || /تين$/u.test(y.w)); x.id = own?.id;
      if (thing(last) && past(last) === x.end) { x.last = last; x.from = opening(t, last.at, x.heads.length > 1 ? x.heads[x.heads.length - 2].to : x.at); x.no = refused(t, x.from, last.at); }
      x.the = (a => t.slice(a, x.name ?? x.end).some(y => /^[وفب]?ال/u.test(y.w)))(x.last ? x.last.at : x.at);
    }
    const word = x => /^(?:و|او)/u.test(x.kind), show = (a, b) => { for (let i = a; i < b; i++) t[i].vague = true; t[a].breaks = true; if (t[b]) t[b].breaks = true; };
    const join = x => { const i = x.at; if (word(x)) gone.add(i - 1); t[i].w = 'و' + t[i].w; t[i].tied = true; t[i].breaks = false; t[i].cut = ''; };
    for (let n = 0; n < items.length; n++) {
      const x = items[n], next = items[n + 1];
      if (x.last && x.no && next?.bare && !(n && x.kind === next.kind && !word(x))) {
        // «بدون قبو أو مصعد» is read as it stands
        let m = n + 1; while (items[m + 1]?.bare && (items[m + 1].kind === next.kind || (word(items[m + 1]) && word(next)))) m++;
        const run = items.slice(n + 1, m + 1), after = items[m + 1], common = run.filter(y => EVERY_HOME.has(y.id)).length;
        if (run.every(y => y.kind === 'او')) { n = m; continue; }
        // «بدون قبو/مجلس رجال/صالة/مطبخ»: nobody rules out the rooms of every home beside a basement: a list of his requests
        if (common > 1 && !EVERY_HOME.has(x.last.id)) { n = m; continue; }
        const ends = !after || (word(next) ? !word(after) : after.kind !== next.kind && !word(after));
        if (ends && !common && run.every(y => /^[/و&]$/u.test(y.kind) && y.the === x.the) && (run.length < 2 || x.the)) run.forEach(join); else show(x.from, items[m].end);
        n = m; continue;
      }
      if (!n || !x.name || x.no) continue;
      // the refusal ends the clause, or his reason follows it; «المسبح/القبو ❌»: the cross stands after a break of its own
      let stop = Math.min(x.end, x.name + 6); while (stop > x.name && !(onlyNo(words(t, x.name, stop)) && (stop === x.end || BECAUSE.test(t[stop].w)))) stop--;
      if (x.name === to && t[to]?.mark && t[to].w === 'لا') stop = to + 1;
      if (stop === x.name) continue;
      const same = y => y.kind === x.kind || (word(y) && word(x));
      let m = n; while (m > 0 && same(items[m]) && items[m - 1].bare && items[m - 1].the === x.the) m--;
      const lead = items[m - 1], named = m > 0 && same(items[m]) && (word(x) || /^[/&]$/u.test(x.kind)) && !(m > 1 && items[m - 1].kind === x.kind) && lead.last && lead.from === lead.last.at && !lead.bare && !lead.no && lead.the === x.the;
      const first = named ? lead.last.at : items[m].at; if (named) m--;
      const them = OF_THEM.test(words(t, x.name, stop)), run = items.slice(m + 1, n + 1), common = items.slice(m, n).filter(y => EVERY_HOME.has(y.last?.id)).length;
      // «مجلس، ملحق - قبو غير مطلوب»: in a list of his requests the refusal is the last one's
      if (m === n || (!them && ((common > 1 && !EVERY_HOME.has(x.id)) || (!word(x) && ((m > 0 && !named && items[m].kind === x.kind && !x.the) || next?.kind === x.kind))))) continue;
      if (run.every(y => /^[/و&]$/u.test(y.kind)) ? them || (x.the && !common && !named && x.kind !== 'و') : them && !m && n === 1 && !run.some(y => y.kind === 'او')) run.forEach(join); else show(first, stop);
    }
  }
  return gone.size ? t.filter((x, i) => !gone.has(i)) : t;
}
// «الملحق لا نحتاجه البيت صغير»، «الملحق غير مطلوب ما عندنا ميزانية»، «المسبح: لا تكلفته عالية»: a whole refusal of the name before
// it, and then his reason: read as if he had put a comma between the two
const STATE = /^(?:ال)?(?:كبير|صغير|ضيق|واسع|عالي|غالي|قليل|محدود|كثير|مرتفع|زحمه|يكفي|تكفي|ما|مو)\S*$/u;
function reasons(t) {
  t.forEach((x, i) => {
    if (!i || /^و/u.test(x.w) || !(NOT.test(x.w) || NO_VOCAB.test(x.w))) return;
    // looked for only where a reason follows: the names of a long text are not read again at every word
    const cut = at => {
      let from = i - 1; while (from > 0 && from > i - 40 && !t[from].breaks) from--;
      const name = headsOf(t, from, i).filter(h => !h.scope).pop();
      if (name && !BUILDING.has(name.id) && described(t, name.to, i) === i) t[at].breaks = true;
    };
    let j = i; while (j < t.length && j < i + 10 && (j === i || !t[j].breaks) && NO_VOCAB.test(t[j].w)) j++;
    for (; j > i; j--) {
      const said = words(t, i, j).replace(/(?: (?:ابدا|خلاص|نهاييا|الحين|حاليا|شكرا|اصلا|الان|كلش|بالمره))+$/u, ''), next = t[j]?.w;
      if (next && !t[j].breaks && onlyNo(said) && (/^لان\S*$/u.test(next) || (/^(?:البيت|بيتنا|الارض|ارضنا|ميزانيتنا|الميزانيه|تكلفت\S+|سعره?ا?)$/u.test(next) && STATE.test(t[j + 1]?.w || '')) || (/^(?:ما|مو)$/u.test(next) && /^(?:عندنا|عندي|لدينا|معنا)$/u.test(t[j + 1]?.w || '')))) { cut(j); return; }
      if (!next || t[j].breaks || !onlyNo(said) || !(OF_IT.test(said) || SURE_NO.test(said) || said === 'لا' || /(?:داعي|لزوم|لزمه|حاجه|(?:مطلوب|ضروري|لازم|مهم)(?:ه|ين|ات)?)$/u.test(said))) continue;
      const wants = /^(?:ما|لا) ?[ناي]?(?:بي|بغي|بغا|ريد)\S*$/u.test(said), after = t[j + 1] && !t[j + 1].breaks ? t[j + 1].w : '';
      if ((COSTS.test(next) && !wants && !WITHOUT.test(said) && (said !== 'لا' || !/^[يت]/u.test(next))) || (/^(?:ال\S{2,}|\S{2,}(?:نا|ته|تها))$/u.test(next) && STATE.test(after))
        || /^(?:عندنا|عندي|لدينا|لان\S*)$/u.test(next) || (/^(?:ما|مو)$/u.test(next) && /^(?:عندنا|عندي|لدينا|معنا|فيه|في|[يت]كفي\S*|[يت]ناسب\S*)$/u.test(after))) cut(j);
      return;
    }
  });
  return t;
}
function sorted(text, lost) {
  const t = reasons(pairs(afterNo(links(tokens(String(text ?? '')))), plainLines(String(text ?? '')))), parts = [], unread = [];
  const quoteOf = (a, b) => String(text).slice(t[a].start, t[b - 1].end).replace(/\s+/gu, ' ').trim();
  const alone = s => norm(s).replace(/^[وف]?(?:ال)?/u, '');
  const guesses = [], missed = (a, b, skip = 0) => {
    unread.push(quoteOf(a, b).slice(skip).trim());
    for (const { w, start, end } of t.slice(a, b)) {
      const instead = !isFiller(w) && nearest(w);
      if (instead) guesses.push({ word: String(text).slice(start, end), instead, start, end });
    }
  };
  const listed = quote => quote.replace(/(^|[^\d\s])[*_]+|[*_]+(?=[^\d\s*_]|$)/gu, '$1').replace(/:\s*[-–•*]\s+/u, ': ').replace(/\s+[-–•*]\s+/gu, '، ');
  const grow = (part, b) => { part.b = b; part.quote = quoteOf(part.a, b); if (part.list) part.quote = listed(part.quote); };
  // «المسبح والملحق مو ضروريين»، «المسبح والملحق: لا»: one answer to all the names before it. Where it may be the last one's
  // alone («المسبح والملحق لا»), or a wish stands before the names («نبي مجلس وقبو ومسبح ما نبيهم»), it is asked. Names parted by
  // commas belong to it only where they open the line, each named with «ال» and nothing said of it («المسبح، الملحق، القبو ما نبيهم»).
  const both = (last, to, said, colon) => {
    if (!onlyNo(said)) return;
    const definite = p => t.slice(p.a, p.b).some(x => /^و?ال/u.test(x.w)), of = OF_THEM.test(said), all = of || (colon && last.lead), bare = p => p.b - p.a <= 2 || described(t, p.a + 1, p.b) === p.b;
    const alone = p => { const h = headsOf(t, p.a, p.b)[0]; return !!h && h.to === p.b && !t.slice(p.a, h.at).some(x => !JOIN.test(x.w) && !isFiller(x.w)); }, opens = p => !p.lead && (!p.a || t[p.a].breaks);
    // «المجلس كبير والمسبح والقبو ما نبيهم»، «المجلس والصالة واسعين والمسبح …»: what is said of the first ones ends with them
    const told = p => { const h = headsOf(t, p.a, p.b)[0], w = h && h.to < p.b ? t[h.to].w : ''; return !!w && /^(?:ال|بال|لل)/u.test(t[h.at].w.replace(/^[وف](?=ال)/u, '')) && !isFiller(w) && !/^(?:ال|لل)/u.test(w); };
    const near = i => i > 0 && parts[i - 1].b === parts[i].a && !t[parts[i].a].line && !t[parts[i].a].stop && !parts[i - 1].negated && !AGREES.test(t[parts[i - 1].b - 1].w) && !BUILDING.has(parts[i - 1].ids[0]) && !FACT.has(parts[i - 1].ids[0]);
    const end = parts.indexOf(last); let i = end;
    while (near(i) && parts[i].lead && !told(parts[i - 1]) && (all || bare(parts[i - 1]))) i--;
    // «فيها مسبح والقبو: لا»، «صالة كبيرة ومسبح: لا»: the answer is the last one's; «حديقة ومسبح والقبو: لا» may be of them all
    if (colon && !of && i < end && !t[last.a].slash) { if (wishAt(t, parts[i].a) || (!definite(parts[i]) && !alone(parts[i]))) return; if (definite(last) && !parts.slice(i, end).some(definite)) { const [first] = parts.splice(i); missed(first.a, to); return; } }
    const joint = end - i, refuse = from => parts.slice(from, end + 1).forEach(p => { p.negated = true; }), show = from => { const [first] = parts.splice(from); missed(first.a, to); };
    const row = colon && t[last.a].slash, first = row ? parts.findIndex(p => p.a === row.from) : -1;
    if (first >= 0 && first < end && parts.slice(first, end).every(p => !p.negated)) { if (row.sure) refuse(first); else show(first); return; }
    // «المطبخ مفتوح والمسبح ما نبيهم»: of more than the one that is left
    if (of && !joint && near(i) && parts[i].lead) { show(i - 1); return; }
    const parted = at => t[at].breaks || (at > 0 && /[/|•+]/u.test(text.slice(t[at - 1].end, t[at].start))), bounded = opens(parts[i]) || (i > 0 && near(i) && told(parts[i - 1]));
    if (of && !parts[i].lead && parted(parts[i].a)) {
      let j = i; while (near(j) && (j === i || parted(parts[j].a)) && alone(parts[j - 1])) j--;
      const starts = !parts[j].a || t[parts[j].a].line || t[parts[j].a].stop;
      // «المجلس، الصالة، المسبح والقبو ما نبيهم»: of the last two, or of them all
      if (j < i && !joint && starts && parts.slice(j, end + 1).every(definite)) { refuse(j); return; }
      if (j < i && (!joint || (starts && parts.slice(j, end + 1).every(definite)))) { show(j); return; }
    }
    if (!joint) return;
    if (all && (bounded ? parts.slice(i, end).every(bare) : joint === 1 && bare(parts[i]))) refuse(i);
    else if (all || (bounded && parts.slice(i, end).every(bare))) show(i);
  };
  // «المسبح والقبو مش عايزينهم»: of both, in words nobody here is sure of: both are shown with them
  const reach = (from, said) => {
    if (OF_THEM.test(said)) for (let p, n = 0; (p = parts[parts.length - 1]) && p.b === from && (joined(t[from].w) || (!n && t[from].breaks && !t[from].line && !t[from].stop)) && !p.negated && !BUILDING.has(p.ids[0]) && !figured(p); n++) from = parts.pop().a;
    return from;
  };
  // «ارض ٤٠٠ متر»، «٥ غرف نوم»: what has a figure is not undone by a refusal of something else
  const figured = p => FACT.has(p.ids[0]) || t.slice(p.a, p.b).some(x => /^[0-9]/u.test(x.w) || NUMBER.test(x.w));
  // «بدون: مسبح، قبو، مصعد»: the refusal that stands over a list
  let where = '', across = false, over = null;
  const role = readLines(t, plainLines(String(text ?? ''))), overs = [];
  const whole = (from, to) => { t[from].breaks = true; for (let i = from; i < to; i++) { t[i].vague = true; t[i].breaks ||= t[i].line; } if (t[to]) t[to].breaks = true; };
  for (const [from, r] of role) if (r.kind === 'unsure') whole(from, r.to);
  for (const from of lost) { let to = from + 1; while (to < t.length && !t[to].gap && !(t[to].line && role.has(to))) to++; whole(from, to); for (const at of [...role.keys()]) if (at >= from && at < to) role.delete(at); }
  for (let from = 0, to; from < t.length; from = to) {
    to = from + 1;
    if (t[from].vague) {
      while (to < t.length && t[to].vague && !t[to].line) to++;
      missed(from, to); continue;
    }
    while (to < t.length && !t[to].breaks) to++;
    if (t[from].stop && !(across && t[from].line)) where = '';
    const line = role.get(from);
    if (over && ((line && !(line.kind === 'answer' && line.no === undefined)) || (t[from].stop && !(over.lines && t[from].line && !t[from].bullet === !over.bullet && !/^[0-9]/u.test(t[from].w))))) over = null;
    if ((over?.part || over?.held) && t[from].gap && !over.gap) over = null;
    // «ما نبي:⏎مسبح⏎قبو⏎المجلس: ٥×٦⏎الشارع شمالي»: a fact or a thing with its size is no longer in the refused list
    if (over?.lines && (over.part || over.held) && t[from].line && (isFact(t, from, lineEnd(t, from)) || otherList(over, t[from].bullet))) over = null;
    if (over && t[from].bullet === 'nth') over.nth = true;
    // «ما نبي:⏎مسبح⏎قبو»
    if (line?.kind === 'no') { overs.push(over = { a: from, lines: true, bullet: line.bullet, gap: line.gap, part: null }); to = line.to; continue; }
    // «زحليقة بين الدورين»: the thing itself has no name here, and the place alone is not what he asked for
    let heads = headsOf(t, from, to);
    if (heads.length === 1 && !heads[0].scope && !SIZED.has(heads[0].id) && unnamed(words(t, from, heads[0].at), heads[0].id === 'people' && /^[وف]?لل/u.test(t[heads[0].at].w))) heads = [];
    const last = parts[parts.length - 1], after = last?.b === from;
    // «الملحق غير مطلوب، ياخذ من الحوش»: why he refuses it
    if (after && last.negated && last === parts[parts.length - 1] && !t[from].line && !t[from].stop && COSTS.test(words(t, from, to)) && !heads.some(h => joined(t[h.at].w))) { grow(last, to); continue; }
    // «1. مجلس. 2. صالة» on one line
    if (!heads.length && to === from + 1 && /^(?:[0-9]{1,2}|[ابجدهوزحطي]|هـ)$/u.test(t[from].w) && !t[from].colon) continue;
    // «تحت: صالة ومطبخ»
    if (!heads.length && t[to]?.colon && /^و?(?:تحت|فوق)$/u.test(words(t, from, to))) { where = quoteOf(from, to); across = true; continue; }
    if (line?.kind === 'answer' && after) { to = Math.max(to, line.to); last.negated = line.no ?? last.negated; grow(last, to); if (line.no) both(last, to, words(t, from, to), t[from].colon); continue; }
    // «بدون: مسبح، قبو»، «فيلا دورين. لا نريد:⏎- قبو»: the refusal over a list that begins in the middle of a line
    if (!heads.length && (t[to]?.colon || t[to]?.line)) {
      const said = words(t, from, to), next = t[to];
      if ((next.colon ? (t[from].mark && to === from + 1) || REFUSING_LINE.test(said) || (refusingTitle(t, from, to) && !NO_PLAN.test(said) && !ONLY.test(said)) : HANGS.test(said) && from && !t[from].line && !t[from].colon && !t[from].asked && (!after || t[from].stop || BUILDING.has(last.ids[0]))) && headsOf(t, to, Math.min(t.length, to + 8)).length) {
        overs.push(over = { a: from, lines: next.line, bullet: next.bullet, part: null }); continue;
      }
    }
    // «مانبي: مسبح، قبو، نبي: مجلس»
    if (over && !heads.length && wished(t, from, to)) over = null;
    // «مصعد؟ لا. قبو؟ ما نحتاج»
    if (after && !heads.length && t[from].asked && to - from <= 3 && (t.slice(from, to).every((x, i) => GOES_ON(x.w) || isFiller(x.w) || i) || [NONE, YES, NUMBER].some(re => re.test(words(t, from, to))))) {
      last.negated ||= refused(t, from, to) || NONE.test(words(t, from, to));
      grow(last, to); continue;
    }
    // «المصعد: لا والملحق: نعم»: an answer to the first, and then the second with its own
    if (after && t[from].colon && heads.length && heads[0].at > from && joined(t[heads[0].at].w)) {
      const at = heads[0].at, said = words(t, from, at), rest = words(t, heads[0].to, to);
      if ((onlyNo(said) || (AGREES.test(said) && at === from + 1)) && ((heads[0].to === to && t[to]?.colon) || onlyNo(rest) || AGREES.test(rest))) { last.negated = onlyNo(said); grow(last, at); to = at; continue; }
    }
    // «عدد الغرف: 4»، «مصعد: لا»، «مسبح (لا، ألغوه)»، «مطبخين، واحد داخلي»
    if (after && (t[from].colon ? (heads.length ? !t[from].bullet && heads.every(h => SIZED.has(h.id)) : !t[from].bullet || /^(?:ال)?عدد/u.test(t[from].w)) : !heads.length && !t[from].stop && (GOES_ON(t[from].w) || (/^(?:كلهم|كلها|الاثنين|الثنين)$/u.test(t[from].w) && onlyNo(words(t, from + 1, to)))))) {
      // «٥ غرف نوم، لا، خليها ٤»: put right, not ruled out
      const now = heads.length ? '' : verdict(t, from, to), said = words(t, from, to);
      // «على ارض ٤٠٠ متر، بدون ممرات طويلة»: a refusal of something of its own, after a comma, leaves what stands before it alone
      if (!t[from].colon && (now === 'ask' || (now === 'no' && !onlyNo(said)) || (now === 'how' && /^(?:بدون|بلا|دون) /u.test(said)) || (last.ids[0] === 'land' && NOT.test(t[from].w) && now !== 'how'))
        && (figured(last) ? now !== 'no' || FACT.has(last.ids[0]) : /^(?:بدون|بلا|دون) /u.test(said) || (now === 'ask' && ITS_OBJECT.test(t[from + 1]?.w || '')))) { missed(from, to); continue; }
      // «المسبح: ما قررنا»
      if (now === 'ask' && !last.negated && last === parts[parts.length - 1]) { parts.pop(); missed(reach(last.a, said), to); continue; }
      last.negated = !CORRECTS.test(t[from].w) && (last.negated || now === 'no' || NONE.test(words(t, from, to)));
      grow(last, to); if (last.negated) both(last, to, words(t, from, to), t[from].colon); continue;
    }
    if (!heads.length) {
      let a = from, b = to;
      while (a < b && isFiller(t[a].w)) a++;
      while (b > a && isFiller(t[b - 1].w)) b--;
      // «ما عندي مخطط»: nothing is asked; «ما عندي …» of anything else is shown whole, not its first word
      if (NO_PLAN.test(words(t, from, to))) continue;
      if (b > a && t.slice(a, b).every(x => NOT.test(x.w))) [a, b] = [from, to];
      // «ما نبي:⏎نافورة⏎قبة»: words nobody here knows stay under the refusal that stands over them
      if (b > a && over && !over.part) { if (over.held) unread.pop(); over.held = true; missed(a, b); unread[unread.length - 1] = listed(quoteOf(over.a, b)); } else if (b > a) missed(a, b);
      continue;
    }
    // «المجلس ما يكشف الصالة»، «الدرج ما ياخذ من المجلس»: the second is only where the first is not to reach
    heads = heads.filter((h, k) => !(k && !h.scope && /^(?:بال|ال|لل)/u.test(t[h.at].w) && !heads[k - 1].scope && !BUILDING.has(heads[k - 1].id) && NOT.test(t[heads[k - 1].to].w) && !/^و/u.test(t[heads[k - 1].to].w) && ofPlace(t, heads[k - 1].to, h)));
    const starts = heads.map((h, k) => k ? opening(t, h.at, heads[k - 1].to, heads[k - 1]) : from);
    // «المصعد لا / المسبح نعم»، «القبو لا بس الحديقة نعم»: every name with its own answer after it
    for (let g = Math.max(0, heads.findIndex(h => !WHOLE.has(h.id))), e; g < heads.length; g = e) {
      e = g + 1; while (e < heads.length && !joined(t[heads[e].at].w)) e++;
      const run = heads.slice(g, e), answers = run.map((h, i) => words(t, h.to, i + 1 < run.length ? run[i + 1].at : e < heads.length ? heads[e].at : to).replace(/ (?:بس|لكن|انما)$/u, ''));
      if (run.length > 1 && run.every(h => !h.scope && !WHOLE.has(h.id)) && !t.slice(starts[g], run[0].at).some(x => NOT.test(x.w)) && answers.every(said => onlyNo(said) || (AGREES.test(said) && !/ .* /u.test(said)))) run.forEach((h, i) => { if (i) starts[g + i] = h.at; });
    }
    if (t[from].stop && heads.some(h => !h.scope && !INSIDE.has(h.id))) where = '';
    heads.forEach((h, k) => {
      let a = starts[k], b = k + 1 < heads.length ? starts[k + 1] : to; const full = b;
      // «لا نبي:⏎مسبح⏎مصعد⏎الدور الأول: ٤ غرف»
      if (h.scope && over?.part && !k && t[from].line) over = null;
      if (h.scope) {
        const named = quoteOf(h.at, h.to).replace(/^و?(?:ب(?=ال))?(?=ال|كل|لل|بال)/u, '');
        const over = k + 1 < heads.length || (t[to]?.colon && !(/^[0-9]+$/u.test(t[to].w) && (to + 1 === t.length || t[to + 1].breaks)));
        where = over ? named : ''; across = !!over && b === to;
        // only the name of the place, or words of his beside it that must be seen too
        if (over && [...t.slice(a, h.at), ...t.slice(h.to, b)].every(x => isFiller(x.w))) return;
        Object.assign(h, { id: 'levels', label: '' }, MATCH.find(x => x.re.test(words(t, h.at, h.to).replace(/^[وف]?كل /u, ''))) || {});
        if (!h.label) Object.assign(h, /وحده/u.test(norm(named)) ? { id: 'flats', label: 'الوحدات' } : { label: 'الأدوار' });
      }
      // «بدون: مسبح، قبو، ونبي مجلس»، «بدون: مسبح، قبو، فيلا دورين»: what he asks for is no longer in the refused list
      if (over && (wished(t, a, h.at) || (h.id === 'type' && DWELLING.test(t[h.at].w)) || (over.part && /^و?ال/u.test(t[h.at].w) && states(t, h.to, b)) || (over.part && over.lines && t[a].line && /^[0-9]/u.test(t[a].w)) || (h.id === 'levels' && (/[يا]ن$/u.test(t[h.at].w) || t.slice(a, h.at + 1).some(x => NUMBER.test(x.w)))))) over = null;
      while (a < h.at && isFiller(t[a].w) && !NOT.test(t[a].w) && !AHEAD.test(t[a].w) && !/^[وف]?غير$/u.test(t[a + 1].w)) a++;
      while (b > h.to && !(b - 1 > h.to && /^(?:ما|لا|مو)$/u.test(t[b - 2].w) && WANT.test(t[b - 1].w)) && (JOIN.test(t[b - 1].w) || (isFiller(t[b - 1].w) && !/^(?:لازم|ضروري|مطلوب|مهم)$/u.test(t[b - 1].w)))) b--;
      // «ومصعد ولا يوجد مخطط»: another clause, about something else
      if (k === heads.length - 1) { const j = t.findIndex((x, i) => i >= h.to && i < b && /^و(?:لا|ما)$/u.test(x.w) && NO_PLAN.test(words(t, i, to))); if (j > 0) b = j; }
      if (b <= a) return;
      // «فيلا مع مهبط طائرة»، «دورين وزحليقة بين الدورين»: what comes with the whole building is a thing of its own
      if (WHOLE.has(h.id) && !h.scope) {
        const j = t.findIndex((x, i) => i >= h.to && i < b && (WITH.test(x.w) ? !SCOPE.test(words(t, i + 1, b)) : joined(x.w) && unnamed(words(t, i, b).replace(/ \S+$/u, ''))));
        const c = j < 0 ? b : WITH.test(t[j].w) ? j + 1 : j;
        if (t.slice(c, b).some(x => !isFiller(x.w))) { missed(c, b, c === j && !t[c].tied ? 1 : 0); b = j; }
      }
      // «صيدلية ومطعم بالدور الأرضي»: uses inside the building, not the building
      if (h.id === 'type' && (where || parts.some(p => p.ids[0] === 'type' || (p.ids[0] === 'shops' && joined(t[h.at].w)))) && !DWELLING.test(t[h.at].w)) Object.assign(h, { id: 'uses', label: 'ضمن المبنى' });
      // «مجلس رجال: لا»، «مجلس رجال غير مطلوب»: the answer after what describes it
      const own = described(t, h.to, b), rest = words(t, own, b), said = words(t, own, full), out = own < full && onlyNo(said), denied = out || (own < b && (NONE.test(rest) || (own > h.to && REFUSING_LINE.test(rest))));
      if (out) b = full;
      const beside = RELATION.test(words(t, a, h.at) + ' ' + (/^(?:ال)/u.test(t[h.at].w) ? '' : t[h.at].w));
      // «ما يكون فوق ملحق» on a line of its own refuses an annex; «ما تكون فوق المجلس» speaks of a room that is there
      const there = t.slice(h.at, h.to).some(x => /^(?:[وفب]?ال|لل)/u.test(x.w)), lies = after && !k && !BUILDING.has(last.ids[0]) && (t[from].colon || (there && (t[from].line || !t[from].stop))) && (LIES.test(words(t, from, h.at) + (/^(?:ال|لل)/u.test(t[h.at].w) ? '' : ' ' + t[h.at].w)) || ofPlace(t, from, h));
      if ((beside && after && !k && refused(t, a, h.at)) || lies) { grow(last, b); return; }
      let then = denied ? 'no' : verdict(t, h.to, full), rests = null; const before = !beside && refused(t, a, h.at);
      // «شقتين غير متساويتين»، «أمي ما تقدر تطلع»، «٣ غرف وما تكفينا»: a count, a person or another clause is told as he wrote it
      if (then === 'ask' && !before && !BUILDING.has(h.id) && !FACT.has(h.id) && !/^(?:people|style|finish|type|uses|plot|street)$/u.test(h.id) && !/^[0-9]|[يا]ن$/u.test(words(t, a, h.to).split(' ')[0]) && !t.slice(a, h.at).some(x => NUMBER.test(x.w))) { missed(reach(a, words(t, h.to, full)), full); return; }
      // «ارض ٤٠٠ متر ما نبي ممرات طويلة»
      if (FACT.has(h.id) && !before && (then === 'no' || then === 'ask') && !denied) { const j = t.findIndex((x, i) => i >= h.to && i < full && NOT.test(x.w)); if (j > a && !/^[وف]?غير$/u.test(t[j].w)) { rests = [j, full]; b = Math.min(b, j); then = ''; } }
      const negated = before || then === 'no', open = parts[parts.length - 1];
      // «بدون مسبح وملعب»: one refusal over both, or only the first? His words stay together.
      // «ما يكون فيها مسبح والحوش كبير»: something said of the second is not ruled out with the first
      // «ما نحتاج القبو والمصعد نهائيا»، «بدون الملحق والمسبح الخارجي» say nothing of it
      // «المصعد لا والملحق نعم»، «مسبح لا وقبو مطلوب»: each has its own answer
      const told = (open?.negated && k && joined(t[a].w) && h.to < full && AGREES.test(words(t, h.to, full))) || (/^وال/u.test(t[h.at].w) || (joined(t[h.at].w) && h.to > h.at + 1 && /^ال/u.test(t[h.at + 1].w))) && open && !open.ids.includes(h.id) && states(t, h.to, b, !/^(?:ال|لل)/u.test(norm(open.name)));
      if (over && !h.scope && !negated && a === h.at) {
        if (!over.part) { over.part = { ids: [h.id], label: h.label, where: '', quote: quoteOf(over.a, b), negated: true, list: true, name: quoteOf(h.at, h.to), a: over.a, b, lead: joined(t[over.a].w) }; grow(over.part, b); parts.push(over.part); return; }
        if (parts[parts.length - 1] === over.part) { over.part.ids.push(h.id); if (!over.part.label.split('، ').includes(h.label)) over.part.label += '، ' + h.label; grow(over.part, b); return; }
      }
      if (k && open?.negated && !negated && !told && a === h.at && (open.b === a ? joined(t[a].w) : open.b === a - 1 && t[a - 1].w === 'او')) {
        open.ids.push(h.id); if (alone(quoteOf(h.at, h.to)) === alone(open.name)) { open.again = a; open.againNamed = t[h.to - 1].end; } if (!open.label.split('، ').includes(h.label)) open.label += '، ' + h.label;
        grow(open, b); return;
      }
      if (over && negated) over.done = true;
      parts.push({ ids: [h.id], label: h.label, where: INSIDE.has(h.id) && !(h.id === 'flats' && /شقه|وحده/u.test(norm(where))) ? where : '', quote: quoteOf(a, b), negated, name: quoteOf(h.at, h.to).slice(joined(t[h.at].w) && !t[h.at].tied ? 1 : 0).trim(), named: t[h.to - 1].end, a, b, lead: joined(t[a].w) });
      if (out && !before) both(parts[parts.length - 1], b, said, false);
      if (rests) missed(...rests);
    });
  }
  // «البيت»، «الشقق» said again on their own add nothing to the line that already has them
  const kept = [], alike = new Map();
  for (const p of parts) {
    p.bare = norm(p.quote).split(' ').map(w => w.replace(/^[وفبل]?(?:ال|لل)/u, ''));
    alike.set(p.ids[0], [...(alike.get(p.ids[0]) || []), p]);
  }
  for (const p of parts) if (p.negated || p.where || !alike.get(p.ids[0]).some(o => o !== p && !o.negated && (o.bare.length > p.bare.length || o.a < p.a) && p.bare.every(w => o.bare.includes(w)))) kept.push(p);
  kept.sort((x, y) => RANK.indexOf(x.ids[0]) - RANK.indexOf(y.ids[0]) || x.a - y.a);
  return { lost: lost.length ? [] : overs.filter(o => !o.part && !o.held && !o.done).map(o => o.a), read: { parts: kept.map(({ a, b, lead, quote, again, bare, ...p }) => ({ ...p, quote: lead && !t[a].tied ? quote.slice(quote.indexOf('و') + 1).trim() : quote,
    start: t[a].start, end: t[b - 1].end, ...(again && { again: t[again].start }) })), unread: [...new Set(unread)], guesses } };
}
