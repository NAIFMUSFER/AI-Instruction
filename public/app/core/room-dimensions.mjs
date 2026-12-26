// Room sizes as the owner reads them (owner decision 2026-12-01): clear between the
// finished inside faces of the walls unless he says the size is on the wall
// centrelines («محوري», «من محور الجدار», «من منتصف الجدار», centreline, axis).
// Twin of acs_room_dimensions.py (tests/remediation/test_room_dimensions_parity.mjs
// keeps the two equal): the convention words, the labels, and the clear size of a
// room of a local model (its own walls and its neighbours' on the same line; the
// connected workspace gets every room's clear size from the server instead).
import { areaParts, hasShape } from './room-shape.mjs';

export const CLEAR = 'clear', CENTRELINE = 'centreline';
const EDGES = ['N', 'S', 'E', 'W'];
const DIGITS = {'٠':'0','١':'1','٢':'2','٣':'3','٤':'4','٥':'5','٦':'6','٧':'7','٨':'8','٩':'9',
  '۰':'0','۱':'1','۲':'2','۳':'3','۴':'4','۵':'5','۶':'6','۷':'7','۸':'8','۹':'9','٫':'.'};
const FOLD = {'أ':'ا','إ':'ا','آ':'ا','ٱ':'ا','ى':'ي','ة':'ه'};
const MARKS = /[ً-ٰٟـ]/g;
const CENTRE = new RegExp('محوري|محوريه|محوريا|محاور\\s+(?:ال)?جدر|محور\\s+(?:ال)?جدا?ر|من\\s+(?:ال)?محور|علي\\s+(?:ال)?محاور|'
  + 'منتصف\\s+(?:ال)?جدا?ر|من\\s+(?:ال)?منتصف|وسط\\s+(?:ال)?جدا?ر|'
  + 'cent(?:re|er)[\\s-]?lines?|\\baxis\\b|\\baxes\\b|\\baxial\\b|\\bc/c\\b|cent(?:re|er)\\s+to\\s+cent(?:re|er)', 'g');
// The word between stays in the clause: «غير صافية. من محور الجدار» says centrelines (acs_room_dimensions).
const NEGATION = /(?<![\p{L}\p{N}_])و?(?:ليس|ليست|غير|لا|بدل|بدلا\s+من|not|non|instead\s+of)[^\S\n]+(?:[^\s.،,؛;:!؟?]+[^\S\n]+)?$/u;
const SIZES_WORD = /مقاس|ابعاد|مساح|sizes?|dimensions?|measurements?/;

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
/** True when the text says its sizes are measured on the wall centrelines. */
export function saysCentreline(text) { return centreSaid(fold(text)); }
/** CENTRELINE when the text says its sizes are on the wall centrelines, else CLEAR. */
export function basisOf(text) { return centreSaid(fold(text)) ? CENTRELINE : CLEAR; }
// A centreline instruction for one room must not change another room on
// the same line. Skip decimal punctuation (5.75, ٥،٧٥) when splitting.
// A conjunction immediately before a new room also ends the preceding size.
const CLAUSE_END = /[\n؛;!?؟]|(?<![0-9])[.،,]|[.،,](?![0-9])|\s+(?=و\s*(?:ال)?(?:مطبخ|مجلس|غرف|صاله|حمام|مقلط|مكتب|ممر|مخزن|دوره)|and\s+(?:the\s+)?(?:kitchen|bedroom|bathroom|office|hall|living|dining))/u;
const CLEAR_WORD = /(?:^|\s)(?:ال)?صاف(?:ي[ها]?|ه)?(?![\p{L}])|\bclear\b/gu;
const BASIS_EXCEPTION = /(?:^|\s)(?:باستثناء|ما\s*عدا|عدا|الا|except(?:\s+for)?)\s+/u;
/** A statement about all dimensions, separate from individual size requests. */
export function declaredBasis(text) {
  for (const clause of fold(text).split(CLAUSE_END).flatMap(c=>c.split(BASIS_EXCEPTION)))
    if (SIZES_WORD.test(clause) && !/[0-9]/.test(clause) && centreSaid(clause)) return CENTRELINE;
  return CLEAR;
}
/** The basis at a marks-free position. Local wording overrides the general convention. */
export function sizeBasis(text, start = null) {
  if (start == null) return basisOf(text);
  const folded = fold(text);
  let left = 0, right = folded.length;
  for(const cut of folded.matchAll(new RegExp(CLAUSE_END.source,'gu'))){
    if(cut.index>=start){right=cut.index;break;}
    left=cut.index+cut[0].length;
  }
  const parts = folded.slice(left,start).split(BASIS_EXCEPTION);
  const clause = parts.at(-1) + folded.slice(start,right).split(BASIS_EXCEPTION,1)[0];
  if (centreSaid(clause)) return CENTRELINE;
  if ([...clause.matchAll(CENTRE)].length) return CLEAR;
  for (const found of clause.matchAll(CLEAR_WORD))
    if (!NEGATION.test(clause.slice(Math.max(0, found.index - 24), found.index).trimEnd() + ' ')) return CLEAR;
  if(parts.length>1) return CLEAR;
  return declaredBasis(folded);
}

export const fmt = value => (Math.round((Number(value) + 0) * 100) / 100).toFixed(2);
/** «5.75 × 5.50» for a clear size; «محوري 5.75 × 5.50» for a centreline one. */
export function sizeLabel(w, d, basis = CLEAR) {
  const text = fmt(w) + ' × ' + fmt(d);
  return basis === CENTRELINE ? 'محوري ' + text : text;
}
// A room's card, as the owner reads it (the visitor's #guestRoomCard, and since launch round 4
// the room card of the designer's model and of the approved model): the area and the size
// clear between the wall faces where the clear size is known, with the centreline size as
// its basis; else both measured on the room's rectangle. Western digits, at most two decimals.
const cardNumber = new Intl.NumberFormat('ar-SA-u-nu-latn', {maximumFractionDigits: 2});
/** {area, size, basis} for a w × d centreline room whose clear size is `clear` ([w, d]) or unknown (null).
 *  `outline`: the clear area of a room with bays or cut corners, measured on its own outline. */
export function roomCardLines(w, d, clear = null, outline = null) {
  const say = value => cardNumber.format(value);
  const [cw, cd] = clear || [w, d], shaped = clear && Number.isFinite(outline) && outline > 0;
  return {
    area: `${say(shaped ? outline : cw * cd)} م²`, size: `${say(cw)} × ${say(cd)} م`,
    basis: shaped ? 'المساحة تراعي شكل الجدار. الأبعاد للمستطيل الأساسي بين أوجه الجدران.' : clear ? `صافية بين أوجه الجدران؛ على محاور الجدران ${say(w)} × ${say(d)} م.` : 'مقاسة على مستطيل الفراغ.',
  };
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
const ADMIN = ['office','admin','it','staff','maintenance','meeting'];
const OPEN_WORDS = new Set(['porch','terrace','balcony','veranda','verandah','patio','deck','courtyard','garden','yard',
  'lawn','pool','parking','carport','driveway','ramp','canopy','shade','pergola','roof','void','atrium','mezzanine','apron',
  'outdoor','outside','external','exterior','walkway','path','plaza','setback','playground','court']);
const OPEN_EXACT = new Set(['open_air','truck_court','loading_yard','site','street','sidewalk']);
const INDOOR_COURTS = new Set(['food_court','court_room','courtroom','basketball_court','sports_court']);
const TOL = 0.0025;
export function wallEdges(room, industrial) {
  const value = room.walls;
  if (Array.isArray(value)) return value.filter(e => EDGES.includes(e));
  if (value === 'none' || value === 'line') return [];
  if (!value && industrial && room.role && !ADMIN.includes(room.role)) return [];
  return EDGES;
}
export function openAir(room) {
  const role = String(room.role || '').trim().toLowerCase().replace(/[- ]/g, '_');
  if (INDOOR_COURTS.has(role)) return false;
  return OPEN_EXACT.has(role) || role.split('_').some(w => w && OPEN_WORDS.has(w));
}
function outside(edge, fixed, [ox, oz, ow, od]) {
  const [lo, hi, o0, o1] = edge === 'N' || edge === 'S' ? [oz, oz + od, ox, ox + ow] : [ox, ox + ow, oz, oz + od];
  const covers = edge === 'S' || edge === 'E' ? lo <= fixed + TOL && hi > fixed + TOL : lo < fixed - TOL && hi >= fixed - TOL;
  return covers ? [o0, o1] : null;
}
function subtract(u0, u1, blocks) {
  const out = []; let cursor = u0;
  for (const [b0, b1] of [...blocks].sort((p, q) => p[0] - q[0] || p[1] - q[1])) {
    if (b1 <= cursor + TOL) continue;
    if (b0 > cursor + TOL) out.push([cursor, Math.min(b0, u1)]);
    cursor = Math.max(cursor, b1);
    if (cursor >= u1 - TOL) break;
  }
  if (cursor < u1 - TOL) out.push([cursor, u1]);
  return out.filter(([a, b]) => b - a > TOL);
}
// Rectangular open-plan envelope, as drawn by acs_plan_drafting._envelope_pieces.
// No room or site rectangle is generated. A truck court exposes the recessed dock edge.
export function warehouseEnvelope(rooms) {
  const enclosed = rooms.filter(r => Array.isArray(r?.rect) && r.rect.length === 4 &&
    r.rect.every(num) && r.rect[2] > 0 && r.rect[3] > 0 && !openAir(r));
  const spans = new Map(), claimed = new Map();
  if (enclosed.some(r => r.id === 'envelope')) return spans;
  for (const room of enclosed) {
    for (const edge of wallEdges(room, true)) {
      const [axis, fixed, a, b] = line(edge, room.rect), id = key(axis, fixed);
      if (!claimed.has(id)) claimed.set(id, []);
      claimed.get(id).push([a, b]);
    }
  }
  for (const room of enclosed) {
    if (Array.isArray(room.walls) || wallEdges(room, true).length) continue;
    const runs = [];
    for (const edge of EDGES) {
      const [axis, fixed, a, b] = line(edge, room.rect), id = key(axis, fixed);
      const blocks = enclosed.filter(r => r !== room).map(r => outside(edge, fixed, r.rect))
        .filter(span => span && span[1] > a + TOL && span[0] < b - TOL);
      if (!claimed.has(id)) claimed.set(id, []);
      const drawn = claimed.get(id);
      for (const [start, end] of subtract(a, b, blocks.concat(drawn))) {
        drawn.push([start, end]);
        runs.push({edge, axis, fixed, start, end});
      }
    }
    if (runs.length) spans.set(room, runs);
  }
  return spans;
}

const UPPER_WALL_MIN_M = 0.35, STOREY_GAP_M = 1;
/** The outside wall of an open-plan hall above the lower rooms that stand along it, as runs
 *  with their bottom and top above the level: Map(room -> runs). ``levels``: every level as
 *  {level, at (its elevation), rooms}; ``tops(room, row)``: how high a room's walls stand on it
 *  (storey-geometry.mjs). Twin of acs_plan_drafting.upper_wall_pieces. */
export function upperWalls(level, levels, tops) {
  const spans = new Map(), here = levels.find(row => row.level === level);
  if (!here || level.kind === 'roof') return spans;
  const solid = r => Array.isArray(r?.rect) && r.rect.length === 4 && r.rect.every(num) && r.rect[2] > 0 && r.rect[3] > 0;
  const height = r => tops(r, here), inside = here.rooms.filter(r => solid(r) && !openAir(r));
  const halls = inside.filter(r => !Array.isArray(r.walls) && !wallEdges(r, true).length);
  if (!halls.length) return spans;
  const storeys = [], decks = [];
  for (const row of levels) {
    if (row === here) continue;
    for (const r of row.rooms.filter(solid)) {
      const at = row.at - here.at;
      if (row.level.kind === 'roof') decks.push([r.rect, at]);
      else if (!openAir(r)) storeys.push([r.rect, at, at + tops(r, row)]);
    }
  }
  for (const room of halls) {
    const high = height(room), runs = [];
    for (const edge of EDGES) {
      const [axis, fixed, u0, u1] = line(edge, room.rect);
      const beside = rect => {
        const span = outside(edge, fixed, rect), a = span && Math.max(u0, span[0]), b = span && Math.min(u1, span[1]);
        return span && b - a > TOL ? [a, b] : null;
      };
      const near = inside.filter(r => r !== room).map(r => [beside(r.rect), height(r)]).filter(row => row[0]);
      if (!near.some(([, top]) => top < high - UPPER_WALL_MIN_M)) continue;
      const over = storeys.filter(([, bottom, top]) => bottom < high && top > 0)
        .map(([rect, bottom, top]) => [beside(rect), bottom, top]).filter(row => row[0]).sort((p, q) => p[1] - q[1] || p[2] - q[2]);
      const roofs = decks.filter(([, at]) => at > 0 && at < high).map(([rect, at]) => [beside(rect), at]).filter(row => row[0]);
      const cuts = [...new Set([...near, ...over, ...roofs].flatMap(row => row[0]).map(v => Math.round(v * 1e6) / 1e6))].sort((p, q) => p - q), made = [];
      for (let i = 0; i + 1 < cuts.length; i++) {
        const [a, b] = [cuts[i], cuts[i + 1]], mid = (a + b) / 2, on = row => row[0][0] < mid && mid < row[0][1];
        if (b - a <= TOL) continue;
        const tops = near.filter(on).map(row => row[1]);
        if (!tops.length) continue;                      // the outline already walls the whole height
        const gaps = [];
        let at = Math.max(...tops);
        for (const [, bottom, top] of over.filter(on)) {
          if (bottom - at > STOREY_GAP_M) gaps.push([at, bottom]);
          at = Math.max(at, top);
        }
        at = Math.max(at, ...roofs.filter(on).map(row => row[1]).filter(h => h >= at - TOL && h <= at + STOREY_GAP_M));
        if (high - at > UPPER_WALL_MIN_M) gaps.push([at, high]);
        for (const [bottom, top] of gaps) {
          const last = made.find(p => Math.abs(p.bottom - bottom) < 1e-6 && Math.abs(p.top - top) < 1e-6 && Math.abs(p.end - a) <= TOL);
          if (last) last.end = b; else made.push({edge, axis, fixed, start: a, end: b, bottom, top});
        }
      }
      runs.push(...made);
    }
    if (runs.length) spans.set(room, runs);
  }
  return spans;
}

const key = (axis, fixed) => axis + ':' + (Math.round(fixed * 1000) / 1000);
const thick = (...values) => values.find(v => num(v) && v > 0 && v < 2);
/** The wall thicknesses of a room as the model states them (acs_room_dimensions.thicknesses). */
export function thicknesses(model = {}, room = null) {
  const base = thick(model.wall_t) ?? 0.15, own = room?.wall_t, meta = model.meta || {};
  return {exterior: thick(own, meta.exterior_wall_t) ?? base, interior: thick(own, meta.interior_wall_t) ?? base, finish: 0};
}
/** (clear w, clear d) of one room of a floor, walled as the sheets wall it: its own
 *  and its neighbours' walls and an open plan's outline over at least half an edge. */
export function clearRoomSize(room, rooms, model = {}) {
  const industrial = ['warehouse','industrial','factory','logistics'].includes(String(model.meta?.type || 'residential').toLowerCase());
  const sized = (rooms || []).filter(r => Array.isArray(r?.rect) && r.rect.length === 4 && r.rect.every(num));
  if (!sized.includes(room)) sized.push(room);
  const walls = new Map(), lines = new Map();
  const add = (map, k, v) => { if (!map.has(k)) map.set(k, []); map.get(k).push(v); };
  for (const other of sized) {
    for (const edge of wallEdges(other, industrial)) { const [axis, fixed, u0, u1] = line(edge, other.rect); add(walls, key(axis, fixed), [u0, u1]); }
    for (const edge of EDGES) { const [axis, fixed, u0, u1] = line(edge, other.rect); add(lines, key(axis, fixed), [other, u0, u1]); }
  }
  const inside = sized.filter(r => !openAir(r));
  for (const other of inside) {
    if (Array.isArray(other.walls)) continue;
    for (const edge of EDGES) {
      const [axis, fixed, u0, u1] = line(edge, other.rect);
      const blocks = inside.filter(r => r !== other).map(r => outside(edge, fixed, r.rect))
        .filter(span => span && span[1] > u0 + TOL && span[0] < u1 - TOL);
      for (const piece of subtract(u0, u1, blocks)) add(walls, key(axis, fixed), piece);
    }
  }
  const kinds = {};
  for (const edge of EDGES) {
    const [axis, fixed, u0, u1] = line(edge, room.rect);
    let covered = 0, cursor = u0;
    for (const [a0, b] of [...(walls.get(key(axis, fixed)) || [])].sort((p, q) => p[0] - q[0] || p[1] - q[1])) {
      const a = Math.max(a0, cursor);
      if (Math.min(b, u1) > a) { covered += Math.min(b, u1) - a; cursor = Math.min(b, u1); }
    }
    const shared = (lines.get(key(axis, fixed)) || []).some(([other, a0, a1]) => other !== room && Math.min(a1, u1) - Math.max(a0, u0) > 0.01);
    kinds[edge] = u1 > u0 && covered / (u1 - u0) >= 0.5 ? (shared ? 'interior' : 'exterior') : null;
  }
  return clearFromRect(room.rect[2], room.rect[3], kinds, thicknesses(model, room));
}
/** One room's size, the only answer the page gives: the plan, the written description, the 3D room
 *  cards and the area table ask here. {w, d: on the wall centrelines, clear: [w, d] between the wall
 *  faces or null when it is not known, outline: the clear area of a room with bays or cut corners
 *  or null, area: the area to say, lines: the card's words}; null for a room without a rectangle. */
export function roomFacts(room, rooms, model = {}) {
  const rect = room?.rect;
  if (!(Array.isArray(rect) && rect.length === 4 && rect.every(num) && rect[2] > 0 && rect[3] > 0)) return null;
  const [, , w, d] = rect;
  let clear = null;
  try { clear = clearRoomSize(room, rooms, model); } catch { clear = null; }
  if (!clear?.every(v => num(v) && v > 0)) clear = null;
  const outline = clear && hasShape(room) ? areaParts(room, thicknesses(model, room).exterior, clear[0] * clear[1]).total : null;
  return {w, d, clear, outline, area: outline ?? (clear ? clear[0] * clear[1] : w * d), lines: roomCardLines(w, d, clear, outline)};
}
