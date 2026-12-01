// Room sizes as the owner reads them (owner decision 2026-12-01): clear between the
// finished inside faces of the walls unless he says the size is on the wall
// centrelines («محوري», «من محور الجدار», «من منتصف الجدار», centreline, axis).
// Twin of acs_room_dimensions.py (tests/remediation/test_room_dimensions_parity.mjs
// keeps the two equal): the convention words, the labels, and the clear size of a
// room of a local model (its own walls and its neighbours' on the same line; the
// connected workspace gets every room's clear size from the server instead).
export const CLEAR = 'clear', CENTRELINE = 'centreline';
const EDGES = ['N', 'S', 'E', 'W'];
const DIGITS = {'٠':'0','١':'1','٢':'2','٣':'3','٤':'4','٥':'5','٦':'6','٧':'7','٨':'8','٩':'9',
  '۰':'0','۱':'1','۲':'2','۳':'3','۴':'4','۵':'5','۶':'6','۷':'7','۸':'8','۹':'9','٫':'.'};
const FOLD = {'أ':'ا','إ':'ا','آ':'ا','ٱ':'ا','ى':'ي','ة':'ه'};
const MARKS = /[ً-ٰٟـ]/g;
const CENTRE = new RegExp('محوري|محوريه|محوريا|محاور\\s+(?:ال)?جدر|محور\\s+(?:ال)?جدا?ر|من\\s+(?:ال)?محور|علي\\s+(?:ال)?محاور|'
  + 'منتصف\\s+(?:ال)?جدا?ر|من\\s+(?:ال)?منتصف|وسط\\s+(?:ال)?جدا?ر|'
  + 'cent(?:re|er)[\\s-]?lines?|\\baxis\\b|\\baxes\\b|\\baxial\\b|\\bc/c\\b|cent(?:re|er)\\s+to\\s+cent(?:re|er)', 'g');
const NEGATION = /(?:ليس|ليست|غير|لا|بدل|بدلا\s+من|not|non|instead\s+of)\s*(?:\S+\s+)?$/;
const SIZES_WORD = /مقاس|مقاسات|ابعاد|الابعاد|اطوال|sizes?|dimensions?|measurements?/;
const ALL_WORD = /كل|جميع|كافه|all|every|each/;
const CLAUSE = /[\n؛;،,]|\.(?=\s|$)/g;

/** Text compared as written: no marks or tatweel, Western digits, one alef, ي/ى and ه/ة alike. */
export function fold(text) {
  return String(text ?? '').replace(MARKS, '').replace(/[٠-٩۰-۹٫]/g, c => DIGITS[c])
    .replace(/[أإآٱىة]/g, c => FOLD[c]).toLowerCase();
}
function centreSaid(text) {
  for (const found of text.matchAll(CENTRE))
    if (!NEGATION.test(text.slice(Math.max(0, found.index - 24), found.index))) return true;
  return false;
}
function clauses(text) {
  const out = []; let start = 0;
  for (const found of text.matchAll(CLAUSE)) { out.push([start, found.index]); start = found.index + found[0].length; }
  out.push([start, text.length]);
  return out;
}
/** CENTRELINE when the text says its sizes are on the wall centrelines, else CLEAR. */
export function basisOf(text) { return centreSaid(fold(text)) ? CENTRELINE : CLEAR; }
/** The basis a brief declares for all its sizes («جميع المقاسات محورية»), else CLEAR. */
export function declaredBasis(text) {
  const folded = fold(text);
  for (const [a, b] of clauses(folded)) {
    const clause = folded.slice(a, b);
    if (SIZES_WORD.test(clause) && ALL_WORD.test(clause) && centreSaid(clause)) return CENTRELINE;
  }
  return CLEAR;
}
/** The basis of the size at [start, end) of the text: its clause, else the brief's declaration. */
export function sizeBasis(text, start = null) {
  if (start == null) return basisOf(text);
  const folded = fold(text);
  for (const [a, b] of clauses(folded)) {
    if (a <= start && start <= b) { if (centreSaid(folded.slice(a, b))) return CENTRELINE; break; }
  }
  return declaredBasis(text);
}

export const fmt = value => (Math.round((Number(value) + 0) * 100) / 100).toFixed(2);
/** «5.75 × 5.50» for a clear size; «محوري 5.75 × 5.50» for a centreline one. */
export function sizeLabel(w, d, basis = CLEAR) {
  const text = fmt(w) + ' × ' + fmt(d);
  return basis === CENTRELINE ? 'محوري ' + text : text;
}
/** The size with its basis in words: «5.75 × 5.50 صافيًا» / «محوري 5.75 × 5.50». */
export function saidLabel(w, d, basis = CLEAR) {
  return basis === CENTRELINE ? sizeLabel(w, d, basis) : sizeLabel(w, d) + ' صافيًا';
}

const num = v => typeof v === 'number' && Number.isFinite(v);
/** (clear w, clear d) of a w × d centreline rectangle; walls: edge -> 'exterior'|'interior'|null. */
export function clearFromRect(w, d, walls, thickness) {
  const t = typeof thickness === 'object' && thickness ? thickness : {exterior:thickness, interior:thickness, finish:0};
  const face = kind => kind ? t[kind] / 2 + (t.finish || 0) : 0;
  return [Math.max(0, w - face(walls.W) - face(walls.E)), Math.max(0, d - face(walls.N) - face(walls.S))];
}
/** The centreline (w, d) for a clear size: the inverse (all four sides walled by default). */
export function centrelineSize(clearW, clearD, walls = {N:'interior', S:'interior', E:'interior', W:'interior'}, thickness = 0.2) {
  const t = typeof thickness === 'object' && thickness ? thickness : {exterior:thickness, interior:thickness, finish:0};
  const face = kind => kind ? t[kind] / 2 + (t.finish || 0) : 0;
  return [clearW + face(walls.W) + face(walls.E), clearD + face(walls.N) + face(walls.S)];
}
function line(edge, [x, z, w, d]) {
  return {N:['x', z, x, x + w], S:['x', z + d, x, x + w], W:['z', x, z, z + d], E:['z', x + w, z, z + d]}[edge];
}
function wallEdges(room, industrial) {
  const value = room.walls;
  if (Array.isArray(value)) return value.filter(e => EDGES.includes(e));
  if (value === 'none' || value === 'line') return [];
  if (!value && industrial && room.role && !['office','admin','it','staff','maintenance','meeting'].includes(room.role)) return [];
  return EDGES;
}
/** (clear w, clear d) of one room of a floor: half a wall off every edge that
 *  its own walls or its neighbours' cover at least half of (the model's wall_t). */
export function clearRoomSize(room, rooms, model = {}) {
  const t = num(model.wall_t) && model.wall_t > 0 ? model.wall_t : 0.15;
  const industrial = ['warehouse','industrial','factory','logistics'].includes(String(model.meta?.type || 'residential').toLowerCase());
  const walls = new Map();
  for (const other of rooms || []) {
    if (!Array.isArray(other?.rect) || other.rect.length !== 4) continue;
    for (const edge of wallEdges(other, industrial)) {
      const [axis, fixed, u0, u1] = line(edge, other.rect), key = axis + ':' + fixed.toFixed(3);
      if (!walls.has(key)) walls.set(key, []);
      walls.get(key).push([u0, u1]);
    }
  }
  const out = {};
  for (const edge of EDGES) {
    const [axis, fixed, u0, u1] = line(edge, room.rect);
    let covered = 0, cursor = u0;
    for (const [a0, b] of [...(walls.get(axis + ':' + fixed.toFixed(3)) || [])].sort((p, q) => p[0] - q[0] || p[1] - q[1])) {
      const a = Math.max(a0, cursor);
      if (Math.min(b, u1) > a) { covered += Math.min(b, u1) - a; cursor = Math.min(b, u1); }
    }
    out[edge] = u1 > u0 && covered / (u1 - u0) >= 0.5 ? 'interior' : null;
  }
  return clearFromRect(room.rect[2], room.rect[3], out, t);
}
