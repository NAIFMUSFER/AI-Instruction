// The review's word tables, shared with the signed-in workspace (connected-workspace.mjs).
// Moved out of that module so it stays under the 300 KB module cap (tools/bundle_report.py):
// each scorecard metric's Arabic name, and the reason shown when a metric is not available.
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
