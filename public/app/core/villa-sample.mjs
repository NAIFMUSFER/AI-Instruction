/* The visitor's first sample (owner 2026-12-11, IMG_1070): «ما يجذب المستخدم جاي بدون مواقف
   وأحواش وسور خارجي او مسبح». The bare apartment block gave way to the courtyard villa the
   landing already shows (its near-real picture and its ground plan sheet, #325): the same
   ground floor, with its plot inside a boundary wall: a car gate and two parking spaces, the
   front yard, a pool on a wood deck in the open court, gardens, planters and a raised seat.
   A fixed design, drawn here once: nothing is read from a visitor's words or generated. The
   stair and the lift serve an upper storey this example does not draw, and it says so. */

const r2 = v => Math.round(v * 1000) / 1000;
// One door or opening: [id suffix, to, edge, width, offset, {leaves, height, type, mirror_of}].
const opening = (room, [n, to, edge, width, offset, extra = {}]) => ({
  id: `${room}_d_${n}`, to, edge, width, height: extra.height ?? (extra.type === 'opening' && width > 1.3 ? 2.4 : 2.1),
  leaves: extra.leaves ?? 1, offset, material: 'wood',
  ...(extra.type ? {type: extra.type} : {}), ...(extra.mirror ? {mirror_of: extra.mirror} : {}),
});
const glass = (room, [n, edge, width, offset, sill = 0.1, height = 2.5]) => ({id: `${room}_w_${n}`, edge, sill, width, height, offset});
const O = {type: 'opening'};
// [id, name, role, rect, doors, windows, extra]
// The rooms' rects are wall lines. The villa stands inside the boundary wall: the outer face of its
// east, north and south walls touches the wall's inner face, 0.2 m in from the plot line. It lay on
// the plot line itself, so half its wall was outside the plot (night audit 2026-12-23, A).
// Privacy (final audit 2026-12-11, AE-3): a guest who enters the hall and sits in the men's majlis
// sees no family room. The hall closes on the family side with a double door, the men's majlis
// takes light from the court through a high band of glass, and the women's majlis meets the
// family hall through a double door.
// The guests dine in «غرفة طعام», off the entrance hall. The other dining room lies open to the
// family hall and the kitchen, so it is the family's and is named so: ACS's own review asked for a
// guest route to it (night audit 2026-12-23, A).
const ROOMS = [
  ['wc_nw', 'دورة مياه', 'bathroom', [1.7, 5, 2, 1.95], [[1, 'wash_nw', 'S', 0.8, 1.45]]],
  ['wash_nw', 'مغاسل', 'bathroom', [1.7, 6.95, 2, 4.05], [[1, 'wc_nw', 'N', 0.8, 1.45, {mirror: 'wc_nw_d_1'}], [2, 'entry_nw', 'S', 1.25, 1.325, O]]],
  ['entry_nw', 'مدخل', 'entrance', [1.7, 11, 2, 2.15], [[1, 'wash_nw', 'N', 1.25, 1.325, {...O, mirror: 'wash_nw_d_2'}], [2, 'outside', 'S', 1.7, 1.1, {leaves: 2}], [3, 'majlis_nw', 'E', 1.95, 1.075, {...O, height: 2.4}]]],
  ['majlis_nw', 'مجلس النساء', 'majlis', [3.7, 5, 6, 8.15], [[1, 'entry_nw', 'W', 1.95, 7.075, {...O, height: 2.4, mirror: 'entry_nw_d_3'}], [2, 'family', 'E', 1.6, 4.075, {leaves: 2}]], [[1, 'S', 3.75, 4.025]]],
  ['family', 'صالة عائلية', 'living', [9.7, 5, 6.85, 8.15], [[1, 'majlis_nw', 'W', 1.6, 4.075, {leaves: 2, mirror: 'majlis_nw_d_2'}], [2, 'dining', 'E', 5.65, 5.225, O]], [[1, 'N', 4.6, 2.7, 0.6, 2], [2, 'S', 5.1, 2.65]]],
  ['kitchen', 'مطبخ', 'kitchen', [16.55, 2, 6.1, 5.3], [[1, 'dining', 'S', 1, 0.65]], [[1, 'W', 2.2, 1.8, 1, 1.2]]],
  ['svc_passage', 'ممر خدمة', 'corridor', [16.55, 0.3, 8.15, 1.7], [[1, 'outside', 'W', 1.1, 0.95], [2, 'svc_1', 'S', 0.8, 6.55]]],
  ['svc_1', 'غرفة خدمة 1', 'storage', [22.65, 2, 2.05, 5.3], [[1, 'svc_passage', 'N', 0.8, 0.45, {mirror: 'svc_passage_d_2'}], [2, 'svc_2', 'S', 0.8, 0.45]]],
  ['svc_2', 'غرفة خدمة 2', 'storage', [22.65, 7.3, 2.05, 3.1], [[1, 'svc_1', 'N', 0.8, 0.45, {mirror: 'svc_1_d_2'}], [2, 'svc_3', 'S', 0.8, 0.45, O]]],
  ['svc_3', 'غرفة خدمة 3', 'storage', [22.65, 10.4, 2.05, 1.4], [[1, 'svc_2', 'N', 0.8, 0.45, {...O, mirror: 'svc_2_d_2'}]]],
  ['basin_ne', 'مغسلة', 'bathroom', [22.65, 11.8, 2.05, 1.35], [[1, 'stair_1', 'W', 1.15, 0.675, {...O, mirror: 'stair_1_d_1'}], [2, 'wc_ne', 'S', 0.8, 0.55]]],
  ['wc_ne', 'دورة مياه', 'bathroom', [22.65, 13.15, 2.05, 1.95], [[1, 'basin_ne', 'N', 0.8, 0.55, {mirror: 'basin_ne_d_2'}]]],
  ['dining', 'طعام العائلة', 'dining', [16.55, 7.3, 3, 5.85], [[1, 'family', 'W', 5.65, 2.925, {...O, mirror: 'family_d_2'}], [2, 'kitchen', 'N', 1, 0.65, {mirror: 'kitchen_d_1'}], [3, 'stair_1', 'E', 1.1, 5.2, O], [4, 'lobby', 'S', 2.65, 1.475, O]]],
  ['stair_1', 'درج', 'stairs', [19.55, 7.3, 3.1, 5.85], [[1, 'basin_ne', 'E', 1.15, 5.175, O], [2, 'dining', 'W', 1.1, 5.2, {...O, mirror: 'dining_d_3'}], [3, 'lobby', 'S', 1, 0.6, O]], [], {core_id: 'core_stair_1'}],
  ['lift_1', 'مصعد', 'elevator', [20.7, 13.15, 1.95, 1.95], [[1, 'lobby', 'W', 1, 0.95]], [], {core_id: 'core_lift_1'}],
  ['lobby', 'ردهة', 'lobby', [16.55, 13.15, 4.15, 1.95], [[1, 'dining', 'N', 2.65, 1.475, {...O, mirror: 'dining_d_4'}], [2, 'stair_1', 'N', 1, 3.6, {...O, mirror: 'stair_1_d_3'}], [3, 'lift_1', 'E', 1, 0.95, {mirror: 'lift_1_d_1'}], [4, 'courtyard', 'W', 1.6, 1.02, {leaves: 2}], [5, 'dining_room', 'S', 1.35, 0.775, {...O, height: 2.4}]]],
  ['dining_room', 'غرفة طعام', 'dining', [16.55, 15.1, 8.15, 5.3], [[1, 'lobby', 'N', 1.35, 0.775, {...O, height: 2.4, mirror: 'lobby_d_5'}], [2, 'hall', 'S', 1.35, 0.775, {leaves: 2, height: 2.4}]], [[1, 'W', 3.8, 2.7]]],
  ['hall', 'صالة المدخل', 'entrance', [16.55, 20.4, 2.65, 8.45], [[1, 'dining_room', 'N', 1.35, 0.775, {leaves: 2, height: 2.4, mirror: 'dining_room_d_2'}], [2, 'outside', 'S', 1.8, 1.4, {leaves: 2}], [3, 'majlis_s', 'W', 2.3, 5.25, O], [4, 'sitting', 'E', 2.9, 4.75, O], [5, 'wash_se', 'E', 1.3, 1.35, O]]],
  ['wash_se', 'مغاسل الضيوف', 'bathroom', [19.2, 20.4, 3.45, 2.05], [[1, 'hall', 'W', 1.3, 1.35, {...O, mirror: 'hall_d_5'}], [2, 'wc_se', 'E', 0.8, 1.45]]],
  ['wc_se', 'دورة مياه الضيوف', 'bathroom', [22.65, 20.4, 2.05, 2.05], [[1, 'wash_se', 'W', 0.8, 1.45, {mirror: 'wash_se_d_2'}]]],
  ['sitting', 'صالة جلوس', 'living', [19.2, 22.45, 5.5, 6.4], [[1, 'hall', 'W', 2.9, 2.7, {...O, mirror: 'hall_d_4'}]], [[1, 'S', 2.35, 1.725, 0.6, 2]]],
  ['majlis_s', 'مجلس الرجال', 'majlis', [6.2, 22.45, 10.35, 6.45], [[1, 'hall', 'E', 2.3, 3.2, {...O, mirror: 'hall_d_3'}]], [[1, 'N', 6.85, 4.675, 1.9, 0.6], [2, 'S', 6.85, 4.675, 0.6, 2]]],
  ['wc_sw', 'دورة مياه', 'bathroom', [4.2, 22.45, 2, 3.2], [[1, 'courtyard', 'N', 0.8, 1.5]]],
  // The court is open to the sky. Its own wall is the glass one on the west: the other three
  // sides are the glass fronts and doors of the rooms around it, drawn by those rooms.
  ['courtyard', 'الفناء', 'courtyard', [4.2, 13.15, 12.35, 9.3], [[1, 'lobby', 'E', 1.6, 1.02, {leaves: 2, mirror: 'lobby_d_4'}], [2, 'wc_sw', 'S', 0.8, 1.5, {mirror: 'wc_sw_d_1'}], [3, 'outside', 'W', 0.9, 8.7]], [[1, 'W', 5.7, 4.8]], {open_to_sky: true, walls: ['W']}],
  // The driver's room opens to the street, not into the yard (owner 2026-12-25, IMG_1182).
  ['driver', 'غرفة السائق', 'driver_room', [18.2, 31.9, 3.45, 2.45], [[1, 'driver_way', 'S', 1, 2.9, O]], [[1, 'E', 1.2, 1.225, 0.9, 1.3]]],
  ['driver_bath', 'حمام السائق', 'bathroom', [18.2, 34.35, 2.35, 1.35], [[1, 'driver_way', 'E', 0.8, 0.55]]],
  ['driver_way', 'ممر السائق', 'corridor', [20.55, 34.35, 1.1, 1.35], [[1, 'driver', 'N', 1, 0.55, {...O, mirror: 'driver_d_1'}], [2, 'driver_bath', 'W', 0.8, 0.55, {mirror: 'driver_bath_d_1'}], [3, 'outside', 'S', 0.9, 0.55]]],
];
const id = n => `level_0_${n}`;
// Each room has its own floor finish, as the residential sample does: it reads as a finished
// floor, and a tap on it names the room (the storey's bare slab names none).
const FLOOR = {bathroom: '#cfd5d6', kitchen: '#d8d0c1', storage: '#c9c1b2', driver_room: '#d2c7b5', corridor: '#ddd3c2',
  stairs: '#d6cdbd', elevator: '#cdc5b7', courtyard: '#c8b897'};
function room([n, name, role, rect, doors = [], windows = [], extra = {}]) {
  const rid = id(n);
  return {
    id: rid, name, role, rect: rect.map(r2), floor_color: FLOOR[role] || '#e2d9c9',
    doors: doors.map(d => {
      const door = opening(rid, d);
      if (door.to !== 'outside') door.to = id(door.to);
      if (door.mirror_of) door.mirror_of = id(door.mirror_of);
      return door;
    }),
    windows: windows.map(w => glass(rid, w)),
    ...extra,
  };
}
// The plot, its wall and what lies inside it (x east, z south, metres from the plot's north-west corner).
// Every gate states its side and its span on the plot line, and every stall its own rectangle: the
// review measures them, a count is not a place (night audit 2026-12-23, A). The side gate stops
// 0.2 m before the corner, where the east wall stands.
const FEATURES = [
  {id: 'front_yard', kind: 'courtyard', name: 'الفناء الأمامي', rect: [6.2, 29, 18.6, 6.8]},
  {id: 'garden_n', kind: 'garden', name: 'حديقة', rect: [0.25, 0.2, 14.75, 3.15]},
  {id: 'paving_n', kind: 'paving', name: 'ممشى مبلط', rect: [0.25, 3.35, 16.2, 1.55]},
  {id: 'planter_w', kind: 'planter', name: 'تشجير', rect: [0.25, 15.8, 0.9, 14.6]},
  {id: 'deck', kind: 'deck', name: 'سطح خشبي', rect: [4.3, 13.25, 12.15, 9.1]},
  {id: 'pool', kind: 'pool', name: 'مسبح', rect: [5.8, 15.1, 9, 5.7], depth: 1.5},
  {id: 'planter_sw', kind: 'planter', name: 'حوض زرع', rect: [4.2, 25.65, 2, 3.35]},
  {id: 'planter_se', kind: 'planter', name: 'حوض زرع', rect: [19.2, 28.85, 5.5, 1.1]},
  {id: 'porch_main', kind: 'porch', name: 'مصطبة المدخل', rect: [16.55, 28.85, 2.65, 1.05]},
  {id: 'porch_nw', kind: 'porch', name: 'مصطبة مدخل', rect: [1.7, 13.15, 2.35, 2.25]},
  {id: 'planter_seat', kind: 'planter', name: 'حوض زرع', rect: [0.25, 30.6, 5.15, 5.25]},
  {id: 'raised_seating', kind: 'deck', name: 'جلسة مرتفعة', rect: [1, 31.2, 3.85, 4], h: 0.45},
  // Two stalls of 2.75 × 5 m, centred on the car gate (final audit 2026-12-11, AE-13: 4 m held two cars of 2 m).
  {id: 'parking', kind: 'parking', name: 'موقفا سيارات', rect: [8.55, 30.7, 5.5, 5], bays: 2, stalls: [[8.55, 30.7, 2.75, 5], [11.3, 30.7, 2.75, 5]]},
  {id: 'side_yard', kind: 'courtyard', name: 'فناء جانبي', rect: [21.65, 31.9, 3.15, 2.45]},
  {id: 'side_path', kind: 'path', name: 'ممر جانبي', rect: [21.65, 34.35, 3.15, 1.45]},
  {id: 'gate_cars', kind: 'gate', name: 'بوابة سيارات', rect: [8.3, 35.8, 6, 0.2], edge: 'S', span: [8.3, 14.3]},
  {id: 'gate_people', kind: 'gate', name: 'بوابة مشاة', rect: [16.15, 35.8, 1.85, 0.2], edge: 'S', span: [16.15, 18]},
  // The wall's opening for the driver's own street door.
  {id: 'door_driver', kind: 'gate', name: 'باب غرفة السائق', rect: [20.6, 35.8, 1, 0.2], edge: 'S', span: [20.6, 21.6]},
  {id: 'gate_service', kind: 'gate', name: 'بوابة جانبية', rect: [22.05, 35.8, 2.75, 0.2], edge: 'S', span: [22.05, 24.8]},
];
// The example's wall height, the same as the ready apartment's: a drawing choice, not a rule.
const WALL_H = 2.4;
export const VILLA_SAMPLE_ID = 'courtyard_villa_25x36_v1';
export const VILLA_SAMPLE_NAME = 'فيلا سكنية بفناء داخلي ومسبح';
// Said where the stair or the lift is picked in the plan (review 2026-12-11: a note nothing showed).
const CORE_NOTE = 'الدرج والمصعد يخدمان الدور العلوي، وفيه غرف النوم، ولم يُرسم في هذا المثال.';

// Until 2026-12-25 the driver's room opened into the side yard. An example saved on a device then and
// never changed is still the example (ui/guest-workspace.js), so that visitor sees today's.
const BEFORE = {
  rooms: ROOMS.map(row => row[0] !== 'driver_way' ? row : row.map(cell => !Array.isArray(cell?.[0]) ? cell
    : cell.map(door => door[1] === 'outside' ? [3, 'outside', 'E', 0.8, 0.55] : door))),
  features: FEATURES.filter(f => f.id !== 'door_driver').map(f => f.id !== 'gate_service' ? f
    : {...f, rect: [21.65, 35.8, 3.15, 0.2], span: [21.65, 24.8]}),
};

export function villaSample(before = false) {
  const {rooms, features} = before ? BEFORE : {rooms: ROOMS, features: FEATURES};
  return {
    meta: {
      name: VILLA_SAMPLE_NAME, type: 'villa', north: '-Z', units: 'm',
      acs_sample: {
        schema: 'acs.sample/1', id: VILLA_SAMPLE_ID, kind: 'villa', source: 'synthetic_sample',
        plot_m: [25, 36], storeys_drawn: 1,
        notes: ['مثال تجريبي ثابت: الدور الأرضي لفيلا بفناء داخلي ومسبح داخل سورها.',
          CORE_NOTE],
        core_note: CORE_NOTE,
      },
    },
    site: {w: 25, d: 36, streets: ['S'], boundary_wall: true, boundary_wall_h: WALL_H,
      features: features.map(f => structuredClone(f))},
    levels: [{id: 'L0', name: 'الدور الأرضي', index: 0, template: 'level_0', elevation: 0}],
    floors: {level_0: {rooms: rooms.map(room)}},
    wall_h: 3, wall_t: 0.2, floor_height: 3.2,
  };
}

// The sample a model was drawn from, by its own mark: 'villa', 'apartment', or null.
export function sampleKind(model) {
  const meta = model?.meta;
  if (meta?.acs_sample?.source === 'synthetic_sample' && meta.acs_sample.kind === 'villa') return 'villa';
  if (meta?.acs_apartment?.source === 'synthetic_sample') return 'apartment';
  return null;
}
