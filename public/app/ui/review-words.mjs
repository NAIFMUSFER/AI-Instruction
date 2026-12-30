// The review's word tables, shared with the signed-in workspace (connected-workspace.mjs).
// Moved out of that module so it stays under the 300 KB module cap (tools/bundle_report.py):
// each scorecard metric's Arabic name, and the reason shown when a metric is not available.
// A count of notes, as the review and the report's lead say it.
export const notesCount=n=>n===2?'ملاحظتان':n<=10?n+' ملاحظات':n+' ملاحظة';
export const metricNames = {site_area_m2:'مساحة الموقع (م²)',level_count:'الأدوار',space_instance_count:'الفراغات',space_rect_area_m2:'مساحة حدود الفراغات (م²)',space_count_by_role:'عدد الفراغات حسب الاستخدام',space_area_by_role_m2:'المساحة حسب الاستخدام (م²)',zone_area_by_role_m2:'مساحات التشغيل (م²)',zone_area_ratio_by_role:'نسب توزيع مناطق التشغيل',unclassified_zone_area_m2:'مساحة مناطق التشغيل غير المصنفة (م²)',dock_count:'الأرصفة',dock_count_by_edge:'الأرصفة حسب الواجهة',dock_count_by_zone_role:'الأرصفة حسب منطقة التشغيل',dock_site_x_by_slot_m:'مواضع الأرصفة من الحد الغربي للأرض (م)',dock_site_z_by_slot_m:'مواضع الأرصفة من الحد الشمالي للأرض (م)',rack_group_count:'مجموعات الرفوف',rack_declared_level_sum:'مجموع مستويات الرفوف المعلنة',rack_declared_height_max_m:'أقصى ارتفاع رف معلن (م)',rack_geometric_bay_count:'عدد خلايا الرفوف الهندسية',rack_geometric_bay_level_positions:'المواضع الهندسية للرفوف عبر المستويات',rack_declared_footprint_area_m2:'مساحة بصمة الرفوف المعلنة (م²)',rack_overlap_area_m2:'مساحة تداخل الرفوف (م²)',rack_lane_overlap_area_by_lane_kind_m2:'تداخل الرفوف مع الممرات حسب النوع (م²)',station_count:'محطات العمل',lane_area_by_kind_m2:'مساحات الممرات حسب النوع (م²)',lane_centerline_length_by_kind_m:'أطوال محاور الممرات حسب النوع (م)',lane_overlap_area_by_kind_pair_m2:'تداخل أنواع الممرات (م²)',configured_route_length_by_id_m:'أطوال المسارات المعلنة حسب المعرّف (م)',configured_route_length_by_flow_m:'أطوال المسارات المعلنة حسب التدفق (م)',expansion_reserve_area_m2:'مساحة التوسع المحجوزة (م²)',expansion_reserve_zone_overlap_area_m2:'تداخل مناطق التشغيل مع مساحة التوسع (م²)',expansion_reserve_rack_overlap_area_m2:'تداخل الرفوف مع مساحة التوسع (م²)',expansion_reserve_lane_overlap_area_by_kind_m2:'تداخل الممرات مع مساحة التوسع حسب النوع (م²)',storage_capacity_positions:'السعة التخزينية التشغيلية المتحققة (مواضع)',travel_distance_m:'مسافة الحركة المجمعة (م)',throughput_per_hour:'معدل التشغيل في الساعة',pedestrian_vehicle_separation_compliance:'التحقق من فصل المشاة والمركبات',fire_life_safety_compliance:'التحقق من الحريق وسلامة الأرواح',building_target_area_m2:'مساحة المبنى المستهدفة (م²)',efficiency:'كفاءة المساحة',gross_floor_area_m2:'إجمالي مساحة الأرضيات (م²)',net_floor_area_m2:'صافي مساحة الأرضيات (م²)',unclassified_space_area_m2:'مساحة الفراغات غير المصنفة (م²)',unclassified_space_count:'عدد الفراغات غير المصنفة'};
export const unavailableReasons={
  gross_floor_area_m2:'لا توجد طريقة معتمدة لحساب إجمالي مساحة الأرضيات من غلاف المبنى.',
  net_floor_area_m2:'لا يوجد تصنيف معتمد لصافي المساحة.',
  efficiency:'لا تُحسب كفاءة المساحة لأن إجمالي وصافي مساحة الأرضيات غير محسوبين.',
  storage_capacity_positions:'عدد خلايا ومستويات الرفوف الهندسية ليس سعة تخزين قابلة للاستخدام أو محسوبة الأحمال؛ لا توجد بيانات وحدة التحميل والخلوص وتصنيف الأحمال.',
  throughput_per_hour:'لا يوجد في النموذج نموذج مقاس للتدفق والزمن.',
  travel_distance_m:'لا يوجد نموذج حركة واحد محدد؛ أطوال المسارات المعلنة معروضة منفصلة.',
  pedestrian_vehicle_separation_compliance:'قياس تداخل الممرات وحده لا يثبت الامتثال لاشتراطات السلامة.',
  fire_life_safety_compliance:'لا يُجرى هنا تقييم معتمد لاشتراطات الجهة المختصة.',
  rack_declared_height_max_m:'يحتاج أقصى ارتفاع للرفوف إلى ارتفاع صريح لكل مجموعة رفوف معلنة.',
  expansion_reserve_area_m2:'تحتاج مساحة التوسع المعلنة إلى حدود غرف صريحة قابلة للقياس.',
  expansion_reserve_zone_overlap_area_m2:'يحتاج قياس تداخل مناطق التشغيل مع مساحة التوسع إلى حدود غرف صريحة.',
  expansion_reserve_rack_overlap_area_m2:'يحتاج قياس تداخل الرفوف مع مساحة التوسع إلى أبعاد ومواضع صريحة للرفوف.',
  expansion_reserve_lane_overlap_area_by_kind_m2:'يحتاج قياس تداخل الممرات مع مساحة التوسع إلى أبعاد ومواضع صريحة للممرات.',
  configured_route_length_by_id_m:'تعذّر قياس المسارات المعلنة؛ راجع تعريف المسارات في النموذج.',
  configured_route_length_by_flow_m:'تعذّر قياس المسارات المعلنة؛ راجع تعريف المسارات في النموذج.',
  dock_count_by_zone_role:'يحتاج توزيع الأرصفة على المناطق إلى أعداد صريحة ومنطقة مالكة لكل رصيف.',
  dock_site_x_by_slot_m:'تحتاج مواضع الأرصفة إلى حافة وإزاحة وتباعد وعدد صريح لكل مجموعة أرصفة.',
  dock_site_z_by_slot_m:'تحتاج مواضع الأرصفة إلى حافة وإزاحة وتباعد وعدد صريح لكل مجموعة أرصفة.',
  zone_area_ratio_by_role:'تحتاج نسب مناطق التشغيل إلى مساحات غرف مقاسة كاملة.',
  rack_geometric_bay_count:'تحتاج خلايا الرفوف إلى أبعاد واتجاه وعدد صفوف ومستويات صريح لكل مجموعة رفوف.',
  rack_geometric_bay_level_positions:'تحتاج خلايا الرفوف إلى أبعاد واتجاه وعدد صفوف ومستويات صريح لكل مجموعة رفوف.',
  rack_overlap_area_m2:'يحتاج قياس تداخل الرفوف إلى أبعاد ومواضع صريحة لكل مجموعة رفوف.',
  rack_lane_overlap_area_by_lane_kind_m2:'يحتاج قياس تداخل الرفوف والممرات إلى أبعاد صريحة للرفوف والممرات.',
};
// The building type's rules (acs_type_review, scope type_rules): the name of each code it
// shows (acs_type_review.json blocking and advisory). The shadow codes are never shown.
export const TYPE_SCOPE_NAMES={type_rules:'قواعد نوع المبنى'};
export const TYPE_ISSUE_NAMES={
  EGRESS_EXITS_SHORT:'تعذّر التحقق من كفاية مخارج الدور',EXIT_COUNT:'دور بلا درج كافٍ للهروب',ROOM_EXITS:'قاعة مزدحمة تحتاج بابين',
  GUEST_PATH_THROUGH_BEDROOM:'طريق الضيوف يمر بغرفة نوم',
  MAJLIS_DINING_ACCESS:'لا يوجد مسار ضيوف مستقل بين المجلس وصالة الطعام',BEDROOM_IN_GUEST_ZONE:'غرفة نوم في جناح الضيوف',BEDROOM_WALL_MAJLIS:'غرفة نوم تلاصق المجلس',EGRESS_CORRIDOR_NARROW:'ممر أضيق من حاجة شاغلي الدور',
  EGRESS_EXITS_TOO_CLOSE:'مخرجان متقاربان',EGRESS_STAIR_NARROW:'بيت درج أضيق من حاجة الهروب',EGRESS_TRAVEL_TOO_LONG:'مسافة الهروب إلى المخرج طويلة',
  EGRESS_DEAD_END:'ممر مسدود الطرف',EXIT_SEPARATION:'درجا الهروب متقاربان',EXIT_STAIR_STOPS:'درج لا ينزل إلى باب الخروج',GUEST_PATH_THROUGH_FAMILY:'طريق الضيوف يمر بفراغات العائلة',GUEST_WC_FAR:'دورة مياه الضيوف بعيدة عن المجلس',
  HC_ADJACENCY_MISSING:'غرفة طبية لا تجاور الغرفة التي تخدمها',HC_BED_CORRIDOR_NARROW:'ممر نقل الأسرّة ضيق',HC_BED_LIFT_MISSING:'لا مصعد للأسرّة',
  HC_BED_LIFT_SMALL:'مصعد الأسرّة صغير',HC_COMPARTMENT_COUNT:'دور رعاية بمنطقة حريق واحدة',HC_COMPARTMENT_NO_EXIT:'منطقة حريق بلا مخرج',
  HC_COMPARTMENT_TOO_LARGE:'منطقة حريق أكبر من الحد',HC_COMPARTMENT_TRAVEL:'غرفة رعاية بعيدة عن حد منطقة الحريق',HC_COMPARTMENT_UNASSIGNED:'غرفة لم تُنسب إلى منطقة حريق',
  HC_CORRIDOR_TOO_NARROW:'ممر المنشأة الصحية ضيق',HC_DOOR_BELOW_RECOMMENDED:'باب أضيق من العرض الموصى به للسرير',HC_DOOR_NOT_BED_CAPABLE:'باب لا يمر منه السرير',
  HC_DOOR_TOO_NARROW:'باب يستعمله المرضى ضيق',HC_ENSUITE_DOOR:'باب دورة مياه غرفة التنويم',HC_ENTRANCE_NOT_GROUND:'مدخل خارجي في غير الدور الأرضي',
  HC_FLOW_CLEAN_DIRTY:'باب بين النظيف والمتسخ',HC_FLOW_PUBLIC_RESTRICTED:'باب من المنطقة العامة إلى منطقة مقيدة',HC_FLOW_STERILE_DIRTY_WALL:'جدار مشترك بين المعقّم والمتسخ',
  HC_ISOLATION_ENTRY:'مدخل غرفة العزل',HC_LIFT_MISSING:'لا مصعد ركاب في منشأة متعددة الأدوار',HC_OR_SUITE_DOOR:'باب جناح العمليات',
  HC_PATIENT_ROOM_INTERIOR:'غرفة مريض بلا جدار خارجي',HC_RECOVERY_CAPACITY:'أسرّة الإفاقة أقل من حاجة غرف العمليات',HC_REFUGE_SMALL:'ممرات منطقة الحريق لا تسع أسرّتها',
  HC_ROOM_TOO_NARROW:'غرفة طبية أضيق من الحد',HC_ROOM_UNDERSIZED:'غرفة طبية أصغر من الحد',HC_STOREY_SUPPORT_MISSING:'غرف مساندة ناقصة في الدور',
  HC_WINDOW_AREA:'نوافذ غرفة المريض صغيرة',HOTEL_BATHROOM_SHARED:'خصوصية حمّام النزيل تحتاج مراجعة',HOTEL_CORRIDOR_NARROW:'ممر غرف النزلاء ضيق',
  HOTEL_NO_ELEVATOR:'فندق متعدد الأدوار بلا مصعد',HOTEL_NO_LINEN_ROOM:'لا غرفة بياضات',HOTEL_ROOM_COUNT:'عدد غرف النزلاء يخالف المطلوب',
  HOTEL_ROOM_NO_BATHROOM:'غرفة نزيل بلا دورة مياه',HOTEL_ROOM_NO_UNIT:'غرفة نزيل لا تُربط بحمامها',HOTEL_ROOM_SMALL:'غرفة نزيل أصغر من الحد',
  LIVING_SMALLER_THAN_MASTER:'الصالة أصغر من غرفة النوم الرئيسية',LONG_CORRIDOR:'ممر طويل يصفّ الغرف',
  MOSQUE_HALL_DEEP:'المصلى أعمق من طول جدار القبلة',MOSQUE_HALL_LOW:'سقف المصلى منخفض',MOSQUE_HALL_SMALL:'المصلى أصغر من عدد المصلين',
  MOSQUE_MIHRAB_OFF_CENTRE:'المحراب ليس في وسط جدار القبلة',MOSQUE_NO_SHOE_AREA:'لا مكان للأحذية',MOSQUE_PLOT_NORTH_ASSUMED:'شمال الأرض مفترض',
  MOSQUE_QIBLA_UNKNOWN:'اتجاه القبلة لم يُحسب',MOSQUE_QIBLA_WALL_SERVICE:'دورات مياه أو ميضأة خلف جدار القبلة',MOSQUE_QIBLA_WALL_WRONG:'جدار القبلة في غير اتجاهها',
  MOSQUE_ROWS_ANGLED:'الصفوف تنحرف عن جدار القبلة',MOSQUE_WC_SHORT:'دورات المياه أقل من حاجة المصلين',MOSQUE_WOMEN_HALL_SHARE:'مصلى النساء صغير نسبة إلى مصلى الرجال',
  MOSQUE_WOMEN_HALL_SMALL:'مصلى النساء صغير',MOSQUE_WOMEN_ROUTE:'طريق النساء يمر بمصلى الرجال',MOSQUE_WOMEN_SERVICES:'لا خدمات خاصة بالنساء',
  MOSQUE_WUDU_SHORT:'أماكن الوضوء أقل من حاجة المصلين',MUQALLAT_NOT_BY_MAJLIS:'المقلط لا يلاصق المجلس',OFFICE_DENSITY_HIGH:'كثافة الموظفين عالية',OFFICE_DENSITY_TOO_HIGH:'كثافة الموظفين أعلى من الحد',
  OFFICE_NO_ELEVATOR:'مبنى مكاتب بلا مصعد',OFFICE_NO_PRAYER_ROOM:'لا مصلى في مبنى المكاتب',OFFICE_STOREY_WITHOUT_TOILETS:'دور مكاتب بلا دورات مياه',
  OFFICE_TOO_DEEP:'مكان عمل بعيد عن النافذة',RETAIL_ABOVE_RESIDENCE:'محل في دور سكني أو فوقه',RETAIL_APARTMENT_INCOMPLETE:'شقة تنقصها غرف',
  RETAIL_CORE_THROUGH_SHOP:'الوصول إلى الدرج يمر بمحل',RETAIL_NO_FRONTAGE:'محل بلا واجهة على الشارع',RETAIL_NO_SEPARATE_ENTRANCE:'الأدوار العليا بلا مدخل مستقل',
  SCHOOL_CORRIDOR_PRACTICE:'ممر المدرسة أضيق من المعتاد',SCHOOL_EARLY_GRADES_UPSTAIRS:'فصول الصغار في دور علوي',SCHOOL_LAND_SMALL:'أرض المدرسة صغيرة',
  SCHOOL_MIXED_GENDER:'مدرسة لم يُحدد أنها للبنين أو للبنات',SCHOOL_NO_STAFF_TOILET:'لا دورة مياه للمعلمين',SCHOOL_NO_WAITING_ROOM:'لا غرفة انتظار لأولياء الأمور',
  SCHOOL_PRIVACY_WINDOW:'نافذة فصل منخفضة على الشارع',SCHOOL_YARD_SMALL:'فناء المدرسة صغير',SERVING_PATH_THROUGH_MAJLIS:'طريق التقديم إلى المقلط يمر بالمجلس',
  SINGLE_BATHROOM:'حمامات أقل من غرف النوم',
  UNASKED_BASEMENT:'قبو لم يُطلب',UNASKED_STOREY:'دور زائد على ما كتبته',WOMEN_MAJLIS_NO_WC:'مجلس النساء بلا دورة مياه خاصة',
};
// A warehouse's, factory's or cold store's notes (warehouse_planning.py): those that can stop an
// approval first. 26 Dec 2026: each read «ملاحظة تحتاج المراجعة». Held by test_type_review_words.mjs.
export const WAREHOUSE_ISSUE_NAMES={
  WAREHOUSE_NO_PERSONNEL_EXIT:'لا باب للأفراد يخرجون منه إلى الخارج',WAREHOUSE_EXITS_SHORT:'مخارج الأفراد أقل من حاجة المبنى',
  WAREHOUSE_EGRESS_DISTANCE:'المسافة إلى أقرب مخرج طويلة',WAREHOUSE_ROOM_NO_DOOR:'غرفة مغلقة بلا باب',
  WAREHOUSE_NO_LOADING_DOORS:'لا أبواب تحميل للشاحنات',WAREHOUSE_DOCKS_FEWER_THAN_STATED:'أبواب التحميل أقل من المطلوب',
  WAREHOUSE_DOCKS_DO_NOT_FIT:'أبواب أرصفة لا يتسع لها الجدار',WAREHOUSE_TRUCKS_OUTSIDE_PLOT:'الشاحنة عند الرصيف تقف خارج الأرض',
  WAREHOUSE_HALL_NO_EXIT:'الصالة بلا مخرج مباشر إلى الخارج',
  WAREHOUSE_HANDLING_ROUTE_BROKEN:'مسار الرافعات لا يصل بين كل المناطق',WAREHOUSE_HANDLING_ROUTE_NARROW:'مسار الرافعات أضيق من المطلوب',
  WAREHOUSE_DOCK_ZONE_INTERIOR:'منطقة أرصفة بلا واجهة خارجية',WAREHOUSE_DOCK_ON_INTERIOR_WALL:'أرصفة على جدار داخلي',
  WAREHOUSE_DOCK_FRONTAGE_SHORT:'الواجهات لا تتسع لعدد الأرصفة المطلوب',WAREHOUSE_DOCK_SPACING_TIGHT:'أبواب الأرصفة متقاربة',
  WAREHOUSE_STAGING_SHALLOW:'عمق منطقة التفريغ خلف الرصيف قليل',WAREHOUSE_TRUCK_COURT_SHALLOW:'ساحة الشاحنات أقصر من حاجة المناورة',
  WAREHOUSE_SETBACKS_NOT_STATED:'المبنى على حد الأرض ولم تُذكر ارتدادات',WAREHOUSE_CLEAR_HEIGHT_LOW:'ارتفاع الجدار منخفض للتخزين',
  WAREHOUSE_RACK_AISLE_NARROW:'ممر الرفوف ضيق على الرافعة',WAREHOUSE_RACK_SPRINKLER_CLEARANCE:'قمة الرفوف قريبة من السقف',
};
// What stands between the rooms, doors, furniture and outdoor places of a design (acs_spatial_review.py).
export const SPATIAL_ISSUE_NAMES={
  FURNITURE_IN_DOOR_SWING:'أثاث في طريق فتح الباب',SWING_NOT_VERIFIED:'الأبواب والأثاث تحتاج نظرك',
  SPATIAL_RELATION:'علاقة بين الغرف طلبتها في وصفك',
  PEDESTRIAN_FORKLIFT_OVERLAP:'مسار المشاة في طريق الرافعات',LANE_OVERLAP_NOT_VERIFIED:'مسارات المشاة والرافعات تحتاج نظرك',
  SERVICE_PRIVACY:'غرف الخدمات قد تُرى من الجلسات',PRIVATE_TERRACE_SIGHT:'الجلسة الخاصة قد تُرى',
  PRIVATE_TERRACE_UNVERIFIED:'خصوصية الجلسة الخارجية تحتاج نظرك',POOL_VIEW_OBSTRUCTED:'المسبح لا يُرى من الجلسة',
};
const count=n=>n===1?'ملاحظة واحدة':n===2?'ملاحظتان':n<=10?n+' ملاحظات':n+' ملاحظة';
// The workspace's approval line for the findings that block approval (connected-workspace
// approvalBlocker), null when none blocks: a draft held only by the default roof (its
// one-press fix), one finding by its name (``names``), or their count. Readiness FB-10:
// the exit rules block as any other finding; FB-01's interim gate line is gone.
export function findingsLine(findings,roof,names){
  const others=findings.filter(f=>!roof(f));
  if(findings.length&&!others.length)return {text:'يمنع الاعتماد: ملاحظات على السطح الافتراضي فقط. أزل السطح الافتراضي ثم اعتمد النسخة.',fix:'roof'};
  if(others.length===1)return {text:'يمنع الاعتماد: ملاحظة واحدة — '+(names[others[0].code]||'ملاحظة تحتاج المراجعة')+'. راجعها في «ملاحظات المراجعة».'};
  return others.length?{text:'يمنع الاعتماد: '+count(others.length)+' في «ملاحظات المراجعة». عالجها ثم اعتمد المخطط.'}:null;
}
