/* What the studio says about a model's stairs (ui/workspace-ui-wiring.js, localStairsText). Words
   only: core/stairs.mjs decides whether a stair is drawn and gives the reason when it is not. */
// Launch test L3-20: plain words for the visitor («الخلوص الرأسي» is the height above the stair).
// Final audit 524 (X-6): «تحقّق» takes «من»; «لم تُتحقّق قابلية» was not Arabic.
export const STAIR_CAVEAT='لم نتحقّق من سهولة المشي عليه، ولا من ارتفاع السقف فوقه، ولا من الدرابزين أو الإنشاء أو سهولة الوصول أو مطابقة الأنظمة؛ يراجعها المكتب الهندسي.';
// a draft or an approved version is shown from the server's file, which draws the stair of a stair room
export const STAIR_IN_FILE='الدرج مرسوم بين الأدوار كما في ملف المجسّم. ';
export const STAIR_REASONS={
  STAIR_CORE_NOT_DECLARED:'لا توجد نواة درج معلنة ومتطابقة بين المستويات؛ اسم الغرفة وحده لا ينشئ درجات.',
  STAIR_CORE_ID_NOT_SPECIFIED:'أكمل هوية نواة الدرج لربط الغرف بين المستويات.',
  STAIR_CORE_ALIGNMENT_CHANGED:'غرف النواة غير متطابقة بين المستويات؛ لم نغيّر مواضعها.',
  STAIR_AUTHORED_GEOMETRY_PRESERVED:'احتفظنا بهندسة الدرج المؤلفة؛ لم نضف درجاً افتراضياً فوقها.',
  STAIR_CORE_DIMENSION_NOT_SPECIFIED:'أكمل أبعاد النواة وسماكة الجدار قبل إنشاء الدرج.',
  STAIR_CORE_TOO_SMALL:'مساحة النواة لا تتسع للسلم المدعوم؛ لم نوسّع الغرفة أو نصغّر الدرج.',
  STAIR_ENTRY_UNSUPPORTED:'موضع باب النواة لا يطابق بسطة الدخول المدعومة؛ راجع الباب والمساحة.',
  STAIR_INSTANCE_LIMIT_EXCEEDED:'تكرار قوالب الدرج يتجاوز حد الغرف المدعوم؛ لم ننسخ القوالب أو نضف درجات جزئية.',
  STAIR_ENTRY_CHANGED:'تغيّر باب الدخول أو الوصول؛ راجع اتصاله بالبسطة قبل عرض الدرج.',
  STAIR_DEFAULT_RISE_UNSUPPORTED:'فرق المنسوب خارج نطاق السلم الافتراضي المدعوم (2.4 إلى 3.6 م).'
};
