/* Opening a plan file on the visitor's device: no server and no AI.
   Live upload test on naifmusfer.com, 2026-12-11:
   - every room of an opened DXF got an assumed door on its north wall, so the bedrooms on
     the north side opened straight outside and no room used the doors the file draws;
   - block definitions were read in their own coordinates and the INSERT that places them
     was ignored: ACS's own DXF (a site block and one block a storey) drew the plot as a
     20 × 30 m room named «مسبح», and its upper storeys were dropped without a word;
   - a drawing of walls only ended in «المضلّعات صغيرة جداً بعد التحجيم», and a list of rooms
     given as x, y, w, d in «Cannot read properties of undefined».
   This module reads the rooms a DXF outlines with closed polylines, the doors it draws as
   door swings (arcs), and says in plain Arabic what it left out. The signed-in path reads
   walls, parts and units on the server (acs_plan_dxf.py); a file that needs it is told so. */

// $INSUNITS → metres. Only these declared drawing units keep true size.
export const DXF_UNIT_M = { 1: 0.0254, 2: 0.3048, 4: 0.001, 5: 0.01, 6: 1, 14: 0.1 };

const MAX_ENTITIES = 200000;
const MIN_ROOM = 0.8;          // m: a closed outline narrower than this is a wall, a column or a fixture
const NEAR = 0.4;              // m: how far a door hinge or a neighbour's wall may sit from a room edge
const PART_GAP = 1.5;          // m: drawings laid side by side further apart than this are separate parts
const SITE_LAYER = /(^|[-_ .])(SITE|PLOT|LOT|BOUNDARY|BOUND|PROPERTY|LAND|LANDSCAPE|SETBACK|POOL|PARKING|GARDEN|FENCE)([-_ .]|$)|موقع|حدود|ارتداد|مسبح|موقف|حديقة|سور/i;
const NOT_ROOM_LAYER = /FURN|EQUIP|TITLE|FRAME|BORDER|SHEET|VIEWPORT|DEFPOINTS|أثاث|إطار/i;
const CIRCULATION = /ممر|موزع|صال[ةه]|رده[ةه]|به[وى]|مدخل|معيش[ةه]|ليوان|استقبال|lobby|hall|corridor|foyer|entr|living|passage/i;
const ENTRY = /مدخل|به[وى]|استقبال|رده[ةه]|lobby|entr|foyer/i;

export const SIGNED_IN_PATH = 'افتح حسابًا مجانيًا وارفع الملف نفسه في «عندي مخطط جاهز أرفعه»: نقرأ منه الجدران وأسماء الغرف ومقاساتها.';

/* ---------------------------- text ---------------------------- */
export function cleanText(s) {
  return String(s || '')
    .replace(/\\U\+([0-9A-Fa-f]{4})/g, (_, h) => String.fromCharCode(parseInt(h, 16)))
    .replace(/\\[Pp]/g, ' ')
    .replace(/\\[ACcFfHhQqTtWw][^;\\]*;/g, '')
    .replace(/\\[LlOoKk~]/g, '')
    .replace(/[{}]/g, '')
    .replace(/%%[cC]/g, 'Ø').replace(/%%[dD]/g, '°').replace(/%%[pP]/g, '±').replace(/%%[uUoO]/g, '')
    .replace(/\s+/g, ' ').trim();
}
/* A room name has words in it; «5.50 × 5.00 م», «D1» or «N» do not. */
export function isRoomName(text) {
  const t = String(text || '').trim();
  if (!t || t.length > 40) return false;
  const letters = t.replace(/[0-9٠-٩.,،×xX*+\-=:;()[\]/\\'"%°²³Ø±\s]/g, '').replace(/^(?:m|mm|cm|م|سم|مم|ملم)+$/i, '');
  return /\p{L}{2,}/u.test(letters);
}

/* ---------------------------- reading ---------------------------- */
const KINDS = new Set(['LWPOLYLINE', 'POLYLINE', 'TEXT', 'MTEXT', 'ATTRIB', 'ARC', 'INSERT']);
function num(v) { const n = parseFloat(v); return Number.isFinite(n) ? n : NaN; }

/* The file's header unit, its block definitions and its model-space entities. Paper space
   and block definitions nobody places are not part of the plan. */
export function readDxf(text) {
  const lines = String(text || '').split(/\r?\n/);
  const doc = { insunits: null, blocks: new Map(), entities: [] };
  let section = null, wantSection = false, headerVar = null;
  let block = null, blockHead = false, ent = null, poly = null, vertex = null;
  const sink = () => (block ? block.ents : section === 'ENTITIES' ? doc.entities : null);
  const keep = (e) => { const s = sink(); if (s && !e.paper) s.push(e); };
  const close = () => {
    if (vertex) { if (Number.isFinite(vertex.x) && Number.isFinite(vertex.y)) poly.pts.push([vertex.x, vertex.y]); vertex = null; return; }
    if (!ent) return;
    if (ent.kind === 'POLYLINE') { poly = ent; poly.pts = []; ent = null; return; }
    keep(ent); ent = null;
  };
  for (let k = 0; k + 1 < lines.length; k += 2) {
    const code = lines[k].trim(), raw = lines[k + 1], val = raw.trim();
    if (code === '0') {
      close();
      if (val === 'VERTEX' && poly) { vertex = { x: NaN, y: NaN }; continue; }
      if (poly) { keep(poly); poly = null; }
      if (val === 'SEQEND') continue;
      if (val === 'EOF') break;
      if (val === 'SECTION') { section = null; wantSection = true; continue; }
      if (val === 'ENDSEC') { section = null; continue; }
      if (section === 'BLOCKS' && val === 'BLOCK') { block = { name: '', base: [0, 0], ents: [] }; blockHead = true; continue; }
      if (section === 'BLOCKS' && val === 'ENDBLK') { if (block && block.name) doc.blocks.set(block.name, block); block = null; blockHead = false; continue; }
      blockHead = false;
      if (KINDS.has(val) && sink()) ent = { kind: val, layer: '0', pts: [], flags: 0, text: '', chunks: '' };
      continue;
    }
    if (wantSection && code === '2') { section = val; wantSection = false; continue; }
    if (section === 'HEADER') {
      if (code === '9') headerVar = val;
      else if (code === '70' && headerVar === '$INSUNITS') { doc.insunits = parseInt(val, 10); headerVar = null; }
      continue;
    }
    if (blockHead && block) {
      if (code === '2') block.name = val; else if (code === '10') block.base[0] = num(val) || 0; else if (code === '20') block.base[1] = num(val) || 0;
      continue;
    }
    if (vertex) { if (code === '10') vertex.x = num(val); else if (code === '20') vertex.y = num(val); continue; }
    if (!ent) continue;
    if (code === '8') { ent.layer = val; continue; }
    if (code === '67') { ent.paper = val === '1'; continue; }
    if (code === '230') { ent.mirror = num(val) < 0; continue; }
    switch (ent.kind) {
      case 'LWPOLYLINE':
        if (code === '70') ent.flags = parseInt(val, 10) || 0;
        else if (code === '10') ent.pts.push([num(val), NaN]);
        else if (code === '20' && ent.pts.length) ent.pts[ent.pts.length - 1][1] = num(val);
        break;
      case 'POLYLINE':
        if (code === '70') ent.flags = parseInt(val, 10) || 0;
        break;
      case 'TEXT': case 'MTEXT': case 'ATTRIB':
        if (code === '10') ent.x = num(val); else if (code === '20') ent.y = num(val);
        else if (code === '11') ent.ax = num(val); else if (code === '21') ent.ay = num(val);
        else if (code === '72' || code === '73' || code === '74') ent.just = ent.just || (parseInt(val, 10) || 0) !== 0;
        else if (code === '1') ent.text = raw;
        else if (code === '3') ent.chunks += raw;
        break;
      case 'ARC':
        if (code === '10') ent.x = num(val); else if (code === '20') ent.y = num(val);
        else if (code === '40') ent.r = num(val); else if (code === '50') ent.a0 = num(val); else if (code === '51') ent.a1 = num(val);
        break;
      case 'INSERT':
        if (code === '2') ent.name = val; else if (code === '10') ent.x = num(val); else if (code === '20') ent.y = num(val);
        else if (code === '41') ent.sx = num(val); else if (code === '42') ent.sy = num(val); else if (code === '50') ent.rot = num(val);
        break;
    }
  }
  close();
  if (poly) keep(poly);
  return doc;
}

/* Affine maps [a, b, c, d, e, f]: x' = a x + b y + e, y' = c x + d y + f. */
const ID = [1, 0, 0, 1, 0, 0], MIRROR_X = [-1, 0, 0, 1, 0, 0];
function compose(A, B) {
  return [A[0] * B[0] + A[1] * B[2], A[0] * B[1] + A[1] * B[3], A[2] * B[0] + A[3] * B[2], A[2] * B[1] + A[3] * B[3],
    A[0] * B[4] + A[1] * B[5] + A[4], A[2] * B[4] + A[3] * B[5] + A[5]];
}
function apply(T, [x, y]) { return [T[0] * x + T[1] * y + T[4], T[2] * x + T[3] * y + T[5]]; }
const rad = (deg) => (deg || 0) * Math.PI / 180;

/* Every model-space entity where the drawing puts it: each block reference opened with
   its offset, scale, rotation and mirror; an entity on layer 0 inside a block takes the
   reference's layer, as AutoCAD draws it. */
export function placedEntities(doc) {
  const out = [];
  let budget = MAX_ENTITIES;
  const walk = (ents, T, layer0, depth, stack) => {
    for (const e of ents) {
      if (--budget < 0) throw new Error('الملف كبير على القراءة في المتصفح. ' + SIGNED_IN_PATH);
      const layer = e.layer === '0' && layer0 ? layer0 : e.layer;
      const own = e.mirror ? compose(T, MIRROR_X) : T;
      if (e.kind === 'INSERT') {
        const b = doc.blocks.get(e.name);
        if (!b || depth >= 6 || stack.includes(e.name) || !Number.isFinite(e.x) || !Number.isFinite(e.y)) continue;
        const sx = Number.isFinite(e.sx) ? e.sx : 1, sy = Number.isFinite(e.sy) ? e.sy : 1, r = rad(e.rot);
        const cs = Math.cos(r), sn = Math.sin(r);
        const local = compose([cs * sx, -sn * sy, sn * sx, cs * sy, e.x, e.y], [1, 0, 0, 1, -b.base[0], -b.base[1]]);
        walk(b.ents, compose(own, local), layer, depth + 1, [...stack, e.name]);
        continue;
      }
      if (e.kind === 'LWPOLYLINE' || e.kind === 'POLYLINE') {
        let pts = e.pts.filter(([x, y]) => Number.isFinite(x) && Number.isFinite(y)).map((p) => apply(own, p));
        if (pts.length < 3) continue;
        const [fx, fy] = pts[0], [lx, ly] = pts[pts.length - 1];
        const loops = Math.hypot(fx - lx, fy - ly) < 1e-6;
        if (loops) pts = pts.slice(0, -1);
        if (pts.length >= 3) out.push({ kind: 'poly', layer, pts, closed: !!(e.flags & 1) || loops });
      } else if (e.kind === 'ARC') {
        if (![e.x, e.y, e.r, e.a0, e.a1].every(Number.isFinite) || e.r <= 0) continue;
        const sweep = (((e.a1 - e.a0) % 360) + 360) % 360;
        const at = (deg) => apply(own, [e.x + e.r * Math.cos(rad(deg)), e.y + e.r * Math.sin(rad(deg))]);
        out.push({ kind: 'arc', layer, hinge: apply(own, [e.x, e.y]), ends: [at(e.a0), at(e.a1)], mid: at(e.a0 + sweep / 2), sweep });
      } else {
        const text = cleanText(e.chunks + e.text);
        const useAlign = e.kind === 'TEXT' && e.just && Number.isFinite(e.ax) && Number.isFinite(e.ay);
        const x = useAlign ? e.ax : e.x, y = useAlign ? e.ay : e.y;
        if (text && Number.isFinite(x) && Number.isFinite(y)) out.push({ kind: 'text', layer, at: apply(own, [x, y]), text });
      }
    }
  };
  walk(doc.entities, ID, null, 0, []);
  return out;
}

/* ---------------------------- geometry ---------------------------- */
function box(pts) {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const [x, y] of pts) { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }
  return [x0, y0, x1, y1];
}
const area = (b) => (b[2] - b[0]) * (b[3] - b[1]);
const inBox = (b, [x, y], t = 0) => x >= b[0] - t && x <= b[2] + t && y >= b[1] - t && y <= b[3] + t;
const holds = (a, b, t) => b[0] >= a[0] - t && b[1] >= a[1] - t && b[2] <= a[2] + t && b[3] <= a[3] + t;
const same = (a, b, t) => a.every((v, i) => Math.abs(v - b[i]) <= t);

/* Drawings laid side by side (a site plan, then one storey after another) are parts. */
function partsOf(boxes, gap) {
  const parts = [];
  for (const b of boxes) {
    let merged = [b[0], b[1], b[2], b[3]];
    for (let i = parts.length - 1; i >= 0; i--) {
      const p = parts[i];
      if (p[0] - gap <= merged[2] && merged[0] <= p[2] + gap && p[1] - gap <= merged[3] && merged[1] <= p[3] + gap) {
        merged = [Math.min(p[0], merged[0]), Math.min(p[1], merged[1]), Math.max(p[2], merged[2]), Math.max(p[3], merged[3])];
        parts.splice(i, 1);
      }
    }
    parts.push(merged);
  }
  // A merge can make a part reach one it skipped; settle until nothing changes.
  for (let changed = true; changed;) {
    changed = false;
    outer: for (let i = 0; i < parts.length; i++) for (let j = i + 1; j < parts.length; j++) {
      const p = parts[i], q = parts[j];
      if (p[0] - gap <= q[2] && q[0] <= p[2] + gap && p[1] - gap <= q[3] && q[1] <= p[3] + gap) {
        parts[i] = [Math.min(p[0], q[0]), Math.min(p[1], q[1]), Math.max(p[2], q[2]), Math.max(p[3], q[3])];
        parts.splice(j, 1); changed = true; break outer;
      }
    }
  }
  return parts;
}

/* ---------------------------- doors ---------------------------- */
const EDGES = ['N', 'S', 'W', 'E'];
/* An edge of a plan rectangle [x, z, w, d] (z grows to the south) as a line and a span. */
function edgeLine(rect, edge) {
  const [x, z, w, d] = rect;
  if (edge === 'N') return { axis: 'z', at: z, from: x, to: x + w };
  if (edge === 'S') return { axis: 'z', at: z + d, from: x, to: x + w };
  if (edge === 'W') return { axis: 'x', at: x, from: z, to: z + d };
  return { axis: 'x', at: x + w, from: z, to: z + d };
}
const across = (p, axis) => (axis === 'z' ? p[1] : p[0]);
const along = (p, axis) => (axis === 'z' ? p[0] : p[1]);
function inside(rect, p, t = 0) { return p[0] > rect[0] + t && p[0] < rect[0] + rect[2] - t && p[1] > rect[1] + t && p[1] < rect[1] + rect[3] - t; }

function doorAt(rect, edge, from, to, width) {
  const e = edgeLine(rect, edge), len = e.to - e.from;
  const w = Math.min(width, len - 0.1, Math.max(0.6, to - from));
  if (!(w >= 0.6)) return null;
  const centre = Math.min(Math.max((from + to) / 2 - e.from, w / 2), len - w / 2);
  return { edge, offset: +centre.toFixed(3), width: +w.toFixed(2), height: 2.1 };
}

/* A door swing: the hinge at the arc's centre, the closed leaf along a room's wall to one
   end of the arc, the open leaf to the other end. The door belongs to the room it swings
   into. Arcs that are not door swings (a curved wall, a basin) do not fit. */
export function doorFromArc(arc, rooms) {
  const [e0, e1] = arc.ends, h = arc.hinge;
  const r = Math.hypot(e0[0] - h[0], e0[1] - h[1]);
  if (!(r >= 0.55 && r <= 1.6) || arc.sweep < 60 || arc.sweep > 120) return null;
  let best = null;
  for (const [closed, open] of [[e0, e1], [e1, e0]]) {
    rooms.forEach((room, i) => {
      for (const edge of EDGES) {
        const e = edgeLine(room.rect, edge);
        const off = Math.abs(across(h, e.axis) - e.at) + Math.abs(across(closed, e.axis) - e.at);
        if (Math.abs(across(h, e.axis) - e.at) > NEAR || Math.abs(across(closed, e.axis) - e.at) > NEAR) continue;
        const lo = Math.min(along(h, e.axis), along(closed, e.axis)), hi = Math.max(along(h, e.axis), along(closed, e.axis));
        if (hi - lo < 0.6 * r) continue;
        const overlap = Math.min(hi, e.to) - Math.max(lo, e.from);
        if (overlap < 0.5 * (hi - lo)) continue;
        const into = inside(room.rect, open, 0.05);
        const score = (into ? 10 : 0) - off;
        if (!best || score > best.score) best = { score, i, door: doorAt(room.rect, edge, Math.max(lo, e.from), Math.min(hi, e.to), hi - lo) };
      }
    });
  }
  return best && best.door ? { room: best.i, door: best.door } : null;
}

/* Two leaves of one double door, or one swing found twice, are one opening. */
function addDoor(room, door) {
  const span = (d) => [d.offset - d.width / 2, d.offset + d.width / 2];
  const len = edgeLine(room.rect, door.edge);
  for (const d of room.doors) {
    if (d.edge !== door.edge) continue;
    const [a0, a1] = span(d), [b0, b1] = span(door);
    if (b0 <= a1 + 0.1 && a0 <= b1 + 0.1) {
      const lo = Math.max(Math.min(a0, b0), 0), hi = Math.min(Math.max(a1, b1), len.to - len.from);
      d.width = +(hi - lo).toFixed(2); d.offset = +((lo + hi) / 2).toFixed(3);
      return false;
    }
  }
  room.doors.push(door);
  return true;
}

/* Where two rooms face each other across one wall: the stretch they share, in the first
   room's edge. Rooms drawn by their clear inside faces sit a wall's thickness apart. */
function shared(a, b) {
  const out = [];
  for (const edge of EDGES) {
    const e = edgeLine(a.rect, edge), facing = { N: 'S', S: 'N', W: 'E', E: 'W' }[edge], f = edgeLine(b.rect, facing);
    if (Math.abs(e.at - f.at) > NEAR) continue;
    const from = Math.max(e.from, f.from), to = Math.min(e.to, f.to);
    if (to - from >= 0.9) out.push({ edge, facing, from, to });
  }
  return out;
}
const doorSpan = (room, d) => { const e = edgeLine(room.rect, d.edge); return [e.from + d.offset - d.width / 2, e.from + d.offset + d.width / 2]; };
function joined(rooms, i, j) {
  for (const s of shared(rooms[i], rooms[j])) {
    for (const d of rooms[i].doors || []) if (d.edge === s.edge) { const [lo, hi] = doorSpan(rooms[i], d); if (hi > s.from && lo < s.to) return true; }
    for (const d of rooms[j].doors || []) if (d.edge === s.facing) { const [lo, hi] = doorSpan(rooms[j], d); if (hi > s.from && lo < s.to) return true; }
  }
  return false;
}
/* The longest stretch of an edge no neighbour faces: the outside wall. */
function outsideStretch(rooms, i, edge) {
  const e = edgeLine(rooms[i].rect, edge), covered = [];
  rooms.forEach((b, j) => { if (j !== i) for (const s of shared(rooms[i], b)) if (s.edge === edge) covered.push([s.from, s.to]); });
  covered.sort((p, q) => p[0] - q[0]);
  let at = e.from, best = null;
  for (const [lo, hi] of [...covered, [e.to, e.to]]) {
    if (lo - at > (best ? best[1] - best[0] : 0)) best = [at, lo];
    at = Math.max(at, hi);
  }
  return best && best[1] - best[0] >= 1 ? best : null;
}
function doorIsOutside(rooms, i, d) {
  const [lo, hi] = doorSpan(rooms[i], d);
  return !rooms.some((b, j) => j !== i && shared(rooms[i], b).some((s) => s.edge === d.edge && hi > s.from && lo < s.to));
}

/* A room the file gives no way into gets one door, on the wall it shares with a hall or
   corridor if it has one, else with the neighbour already reached; a building with no
   door to the outside gets one entrance, in its entrance hall, hall or largest room, on
   the side drawn at the bottom of the sheet when that side is outside. Each is an
   assumption the page names. Rooms are plan rectangles [x, z, w, d], z to the south. */
export function assumeDoors(rooms, { entrance = true } = {}) {
  const said = { between: [], alone: [], entrance: null };
  rooms.forEach((r) => { r.doors = Array.isArray(r.doors) ? r.doors : []; });
  const name = (i) => String(rooms[i].name || '');
  // A light well or a shaft (منور، شفت) is entered by nobody: it gets no door and gives none.
  const open = (i) => !VOID.test(name(i));
  const reached = (i) => !open(i) || rooms[i].doors.length > 0 || rooms.some((_, j) => j !== i && open(j) && joined(rooms, i, j));
  const order = rooms.map((_, i) => i).sort((a, b) => (CIRCULATION.test(name(a)) - CIRCULATION.test(name(b))) || area(rectBox(rooms[a].rect)) - area(rectBox(rooms[b].rect)));
  for (const i of order) {
    if (reached(i)) continue;
    let pick = null;
    rooms.forEach((b, j) => {
      if (j === i || !open(j)) return;
      for (const s of shared(rooms[i], b)) {
        const score = (CIRCULATION.test(name(j)) ? 4 : 0) + (reached(j) ? 1 : 0) + Math.min(s.to - s.from, 5) / 10;
        if (!pick || score > pick.score) pick = { score, j, s };
      }
    });
    if (pick) {
      const door = doorAt(rooms[i].rect, pick.s.edge, pick.s.from, pick.s.to, 0.9);
      if (door) { rooms[i].doors.push(door); said.between.push([i, pick.j]); continue; }
    }
    const e = edgeLine(rooms[i].rect, 'S');
    const door = doorAt(rooms[i].rect, 'S', e.from, e.to, 0.9);
    if (door) { rooms[i].doors.push(door); said.alone.push(i); }
  }
  const hasWayIn = rooms.some((r, i) => r.doors.some((d) => doorIsOutside(rooms, i, d)));
  if (entrance && !hasWayIn) {
    const rank = (i) => (ENTRY.test(name(i)) ? 2 : CIRCULATION.test(name(i)) ? 1 : 0);
    const candidates = rooms.map((_, i) => i).filter(open).sort((a, b) => rank(b) - rank(a) || area(rectBox(rooms[b].rect)) - area(rectBox(rooms[a].rect)));
    for (const i of candidates) {
      const edge = ['S', 'E', 'W', 'N'].find((ed) => outsideStretch(rooms, i, ed));
      if (!edge) continue;
      const [from, to] = outsideStretch(rooms, i, edge);
      const door = doorAt(rooms[i].rect, edge, from, to, 1.0);
      if (door) { rooms[i].doors.push(door); said.entrance = { room: i, edge }; break; }
    }
  }
  return said;
}
const rectBox = ([x, z, w, d]) => [x, z, x + w, z + d];

/* ---------------------------- JSON rooms ---------------------------- */
/* A room list from another tool: a plan rectangle as rect [x, z, w, d], or as x, y (or z),
   w (width) and d (depth or h). */
export function roomsFromList(list) {
  return list.map((r, i) => {
    if (!r || typeof r !== 'object') throw new Error('عنصر رقم ' + (i + 1) + ' في قائمة الغرف ليس غرفة.');
    const given = Array.isArray(r.rect) ? r.rect.slice(0, 4) : [r.x, r.z ?? r.y, r.w ?? r.width, r.d ?? r.depth ?? r.h ?? r.height];
    const rect = given.map(Number);
    if (rect.length < 4 || !rect.every(Number.isFinite) || rect[2] <= 0 || rect[3] <= 0)
      throw new Error('الغرفة «' + (r.name || i + 1) + '» في الملف بلا موضع ومقاس نقرؤهما (نحتاج موضع الغرفة وعرضها وعمقها بالمتر).');
    if (Array.isArray(r.rect)) return r;
    const room = { ...r, id: r.id ?? 'r' + (i + 1), rect };
    for (const k of ['x', 'y', 'z', 'w', 'd', 'width', 'depth', 'h', 'height']) delete room[k];
    return room;
  });
}

/* ---------------------------- Arabic ---------------------------- */
export function doorsAr(n) {
  if (n === 1) return 'بابًا واحدًا';
  if (n === 2) return 'بابين';
  if (n >= 3 && n <= 10) return n + ' أبواب';
  return n + ' بابًا';
}
const quoted = (names) => names.map((n) => '«' + n + '»').join('، ');
/* What was assumed, said once: the doors the file does not draw and the entrance. */
export function doorsSaid(rooms, said, read) {
  const roomName = (i) => rooms[i].name || 'غرفة بلا اسم';
  const parts = [];
  const assumed = said.between.length + said.alone.length;
  if (assumed) parts.push('افترضنا ' + doorsAr(assumed) + ' لغرف لا يرسم الملف بابها، على جدار تشاركه مع غرفة مجاورة' + (said.alone.length ? ' أو على جدارها الخارجي إن لم تجاور غرفة' : ''));
  if (said.entrance) parts.push('ومدخلًا في ' + quoted([roomName(said.entrance.room)]) + (said.entrance.edge === 'S' ? ' من جهة أسفل الرسم' : ''));
  const lead = read ? 'قرأنا ' + doorsAr(read) + ' من أقواس الأبواب في الملف' : '';
  if (!lead && !parts.length) return '';
  return (lead ? lead + (parts.length ? '، و' + parts.join(' ') : '') : parts.join(' ')) + '.';
}

/* ---------------------------- the site ---------------------------- */
// The outdoor things a plan draws, known by their names on any layer or by a site layer.
// The kinds are the ones the site band draws (core/site-plan.mjs); a name with no drawable
// kind (a play court) is kind 'other': said, not drawn.
const SITE_WORDS = [
  ['deck', /سطح\s*(?:ال)?مسبح|جلس[ةه]\s*خارجي|deck|patio/i], ['pool', /مسبح|pool/i],
  ['parking', /موقف|مظل[ةه]\s*(?:ال)?سيار|car\s*port|parking/i], ['garden', /حديق[ةه]|عشب|مسطح\s*أخضر|garden|lawn/i],
  ['yard', /حوش|فناء|courtyard|yard/i], ['paving', /ممشى|ممر\s*خارجي|walkway|path/i], ['gate', /بواب[ةه]|gate/i],
  ['other', /ملعب|playground/i],
];
const LAYER_KINDS = [
  ['plot', /PLOT|BOUNDARY|BOUND\b|(^|[-_ .])LOT([-_ .]|$)|PROPERTY|حدود/i], ['fence', /FENCE|سور|SITE[-_ ]?WALL|WALL[-_ ]?SITE/i],
  ['pool', /POOL|مسبح/i], ['parking', /PARK|موقف/i], ['garden', /LAND|GARDEN|LAWN|حديقة/i],
  ['paving', /PAVE|WALK|PATH|HARDSCAPE/i], ['gate', /GATE|بوابة/i], ['deck', /DECK|PATIO/i], ['yard', /YARD|COURT/i],
];
const kindByName = (s) => (SITE_WORDS.find(([, re]) => re.test(s)) || [null])[0];
const kindByLayer = (s) => (LAYER_KINDS.find(([, re]) => re.test(s)) || [null])[0];
const PLOT_NAME = /حدود\s*(?:ال)?(?:أرض|ارض|قطع|موقع)|^plot|boundary/i;
const KIND_AR = { pool: 'مسبح', parking: 'موقف سيارات', garden: 'حديقة', paving: 'ممشى', gate: 'بوابة', deck: 'جلسة خارجية', yard: 'حوش' };
const STAIR = /درج|سلم|stair/i, LIFT = /مصعد|lift|elevator/i;
const VOID = /منور|فراغ|شفت|void|shaft|duct/i;
const TITLE = /الدور|الطابق|طابق|ملحق|floor|level/i;
const STOREY_RANK = [[/أرضي|ارضي|ground/i, 0], [/أول|اول|first/i, 1], [/ثان|second/i, 2], [/ثالث|third/i, 3], [/رابع|fourth/i, 4], [/ملحق|سطح|roof|annex/i, 9]];
const STOREY_AR = ['الأرضي', 'الأول', 'الثاني', 'الثالث', 'الرابع', 'الخامس'];
const rank = (title) => { for (const [re, n] of STOREY_RANK) if (re.test(title || '')) return n; return 5; };
const r3 = (v) => Math.round(v * 1000) / 1000;

/* ---------------------------- the plan ---------------------------- */
/* The storeys a DXF outlines with closed polylines, as plan rectangles, with the doors it
   draws, its site (plot, surfaces, pools, gates, boundary wall) and what was left out.
   W and D are the lot the visitor typed (or null): only a drawing without a declared unit is
   fitted to it (or to 30 × 25 m). Drawings laid side by side are storeys when a stair (or a
   lift) of the same size stands in each: they are laid on the ground storey by it.
   Throws an Error with an Arabic message when nothing can be drawn. */
export function readDxfPlan(text, { W = null, D = null } = {}) {
  const doc = readDxf(text);
  const placed = placedEntities(doc);
  const unit = DXF_UNIT_M[doc.insunits] || null;
  const polys = placed.filter((e) => e.kind === 'poly'), texts = placed.filter((e) => e.kind === 'text');
  const names = texts.filter((t) => isRoomName(t.text));
  const roomNames = names.filter((t) => !SITE_LAYER.test(t.layer) && !kindByName(t.text) && !PLOT_NAME.test(t.text) && !TITLE.test(t.text));
  const noRooms = (why) => {
    const found = [...new Set(roomNames.map((t) => t.text))].slice(0, 4);
    const lead = found.length >= 2
      ? 'وجدنا في الملف أسماء غرف (' + found.join('، ') + ') لكن الغرف نفسها غير مرسومة بخطوط مغلقة، والجدران وحدها لا نحوّلها إلى غرف على هذا الجهاز.'
      : why;
    return new Error(lead + ' ' + SIGNED_IN_PATH);
  };
  if (!polys.length && !roomNames.length) throw noRooms('لم نجد في الملف خطوطًا مغلقة ولا أسماء غرف نرسمها.');
  const closed = polys.filter((p) => p.closed && !NOT_ROOM_LAYER.test(p.layer)).map((p) => ({ layer: p.layer, b: box(p.pts) }));
  // Units: declared, else the drawing is fitted to the lot like before.
  const all = box(placed.flatMap((e) => (e.kind === 'poly' ? e.pts : e.kind === 'text' ? [e.at] : [e.hinge, ...e.ends])));
  const fitW = W || 30, fitD = D || 25;
  const fit = (b) => Math.min((fitW - 2) / Math.max(b[2] - b[0], 1e-3), (fitD - 2) / Math.max(b[3] - b[1], 1e-3));
  const roomish = closed.filter((c) => !SITE_LAYER.test(c.layer));
  const roughScale = unit || (roomish.length ? fit(box(roomish.flatMap((c) => [[c.b[0], c.b[1]], [c.b[2], c.b[3]]]))) : fit(all));
  const thin = (c) => Math.min(c.b[2] - c.b[0], c.b[3] - c.b[1]) * roughScale;
  const long = (c) => Math.max(c.b[2] - c.b[0], c.b[3] - c.b[1]) * roughScale;
  const tol = 0.05 / roughScale;
  // Outlines wide enough to be a room or a site surface; thinner ones are walls, fences, gates.
  const outs = closed.filter((c) => thin(c) > MIN_ROOM);
  outs.sort((a, b) => area(a.b) - area(b.b));
  outs.forEach((c) => { c.names = []; });
  // Each name belongs to the smallest outline around it. A label is written in the middle of
  // its area: when a site word (a yard around a pool) falls inside a smaller outline that has
  // a name nearer its own middle, it names the next outline around that one instead.
  const mid = (b) => [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2];
  const far = (b, p) => Math.hypot(p[0] - mid(b)[0], p[1] - mid(b)[1]);
  const labels = new Map(outs.map((c) => [c, []]));
  for (const t of names) { const c = outs.find((k) => inBox(k.b, t.at, tol)); if (c) labels.get(c).push(t); }
  for (const c of outs) {
    const own = labels.get(c).sort((a, b) => far(c.b, a.at) - far(c.b, b.at));
    for (const t of own.slice(1)) {
      if (!kindByName(t.text) && !PLOT_NAME.test(t.text)) continue;
      const next = outs.find((k) => k !== c && area(k.b) > area(c.b) && inBox(k.b, t.at, tol) && !labels.get(k).length);
      if (next) { labels.get(next).push(t); own.splice(own.indexOf(t), 1); }
    }
  }
  for (const c of outs) c.names = labels.get(c).map((t) => t.text);
  for (const c of outs) {
    const nm = c.names[0] || '', byLayer = SITE_LAYER.test(c.layer) ? kindByLayer(c.layer) : null;
    if (PLOT_NAME.test(nm) || (byLayer === 'plot' && !kindByName(nm))) c.kind = 'plot';
    else if (kindByName(nm)) c.kind = kindByName(nm);
    else if (byLayer && byLayer !== 'fence') c.kind = byLayer;
    else if (SITE_LAYER.test(c.layer)) c.kind = nm ? 'room' : (byLayer === 'fence' ? 'fence' : 'site');
    else c.kind = 'room';
  }
  const cands = outs.filter((c) => c.kind === 'room');
  if (!cands.length) throw noRooms('لم نجد في الملف غرفًا مرسومة بخطوط مغلقة.');
  // The same outline drawn twice is one room; an outline around named rooms (the lot, the
  // building, an apartment) is not a room; an unnamed outline inside a room is a fixture.
  const drop = new Set();
  for (let i = 0; i < cands.length; i++) for (let j = i + 1; j < cands.length; j++) {
    if (drop.has(i) || drop.has(j)) continue;
    if (same(cands[i].b, cands[j].b, tol)) { drop.add(cands[i].names.length >= cands[j].names.length ? j : i); continue; }
  }
  const containers = [];
  for (let j = cands.length - 1; j >= 0; j--) {
    if (drop.has(j)) continue;
    const inner = cands.map((c, i) => i).filter((i) => i !== j && !drop.has(i) && holds(cands[j].b, cands[i].b, tol));
    if (!inner.length) continue;
    const namedInner = inner.filter((i) => cands[i].names.length);
    if (namedInner.length >= 2 || (namedInner.length === 1 && !cands[j].names.length)) { drop.add(j); containers.push(cands[j].b); }
    for (const i of inner) if (!cands[i].names.length && !drop.has(j)) drop.add(i);
  }
  const outlines = [...drop].filter((i) => cands.some((c, k) => k !== i && !drop.has(k) && holds(cands[i].b, c.b, tol))).length;
  const rooms = cands.filter((_, i) => !drop.has(i));
  // Parts: drawings laid side by side (a site plan, one storey after another).
  const gap = unit ? PART_GAP / unit : 0.03 * Math.max(all[2] - all[0], all[3] - all[1]);
  const parts = partsOf(placed.map((e) => (e.kind === 'poly' ? box(e.pts) : e.kind === 'text' ? [e.at[0], e.at[1], e.at[0], e.at[1]] : box([e.hinge, ...e.ends]))), gap);
  const site = outs.filter((c) => !['room', 'plot', 'site', 'fence'].includes(c.kind));
  const counted = parts.map((p) => ({
    p, rooms: rooms.filter((c) => holds(p, c.b, tol)), site: site.filter((c) => holds(p, c.b, tol)),
    plots: outs.filter((c) => c.kind === 'plot' && holds(p, c.b, tol)), names: roomNames.filter((t) => inBox(p, t.at)).length,
  })).filter((x) => x.rooms.length || x.names >= 2);
  // A storey's title: in its part, else the nearest within 4 m of its rooms.
  const titles = texts.filter((t) => TITLE.test(t.text) && !rooms.some((c) => inBox(c.b, t.at, tol)));
  const roomsBox = (x) => box(x.rooms.flatMap((c) => [[c.b[0], c.b[1]], [c.b[2], c.b[3]]]));
  const dist = (b, [x, y]) => Math.hypot(Math.max(b[0] - x, 0, x - b[2]), Math.max(b[1] - y, 0, y - b[3]));
  for (const x of counted) {
    if (!x.rooms.length) continue;
    const own = titles.find((t) => inBox(x.p, t.at));
    const near = titles.map((t) => [t, dist(roomsBox(x), t.at)]).filter(([, d]) => d * roughScale <= 4).sort((a, b) => a[1] - b[1])[0];
    x.title = own ? own.text : near ? near[0].text : null;
  }
  const withRooms = counted.filter((x) => x.rooms.length);
  const ground = withRooms.find((x) => x.title && rank(x.title) === 0)
    || withRooms.slice().sort((a, b) => (b.site.length + 10 * b.plots.length) - (a.site.length + 10 * a.plots.length) || b.rooms.length - a.rooms.length)[0];
  // Another part is a storey when a stair (else a lift) of the same size stands in both.
  const sized = (x, re) => x.rooms.filter((c) => c.names.some((n) => re.test(n)));
  const align = (g, u) => {
    const t = 0.15 / roughScale;
    for (const [re, by] of [[STAIR, 'stair'], [LIFT, 'lift']]) for (const a of sized(g, re)) for (const b of sized(u, re)) {
      if (Math.abs((a.b[2] - a.b[0]) - (b.b[2] - b.b[0])) <= t && Math.abs((a.b[3] - a.b[1]) - (b.b[3] - b.b[1])) <= t)
        return { dx: a.b[0] - b.b[0], dy: a.b[1] - b.b[1], by };
    }
    return null;
  };
  const uppers = withRooms.filter((x) => x !== ground && x.rooms.length >= 2 && rank(x.title) !== 0)
    .map((x) => ({ x, d: align(ground, x) })).filter((u) => u.d)
    .sort((a, b) => rank(a.x.title) - rank(b.x.title) || a.x.p[0] - b.x.p[0] || b.x.p[3] - a.x.p[3]);
  const unread = withRooms.length - 1 - uppers.length;
  // The plot: drawn as one (its layer or its name), else an unnamed outline around the rooms
  // and the site. Plan coordinates start at the plot's north-west corner, else a metre
  // before the drawn rooms and site.
  let plot = ground.plots.sort((a, b) => area(b.b) - area(a.b))[0]?.b || null;
  if (!plot && ground.site.length) plot = containers.filter((b) => ground.rooms.every((r) => holds(b, r.b, tol)) && ground.site.some((s) => holds(b, s.b, tol))).sort((a, b) => area(b) - area(a))[0] || null;
  const ext = plot || box([...ground.rooms, ...ground.site].flatMap((c) => [[c.b[0], c.b[1]], [c.b[2], c.b[3]]]));
  const scale = unit || fit(ext);
  const margin = plot ? 0 : 1;
  const toPlan = ([x, y], d = { dx: 0, dy: 0 }) => [(x + d.dx - ext[0]) * scale + margin, (ext[3] - (y + d.dy)) * scale + margin];
  const rectOf = (b, d = { dx: 0, dy: 0 }) => [r3((b[0] + d.dx - ext[0]) * scale + margin), r3((ext[3] - (b[3] + d.dy)) * scale + margin), r3((b[2] - b[0]) * scale), r3((b[3] - b[1]) * scale)];
  const arcs = placed.filter((e) => e.kind === 'arc');
  let n = 0, doorsRead = 0;
  const storeys = [{ x: ground, d: { dx: 0, dy: 0 } }, ...uppers].map((s, k) => {
    const plan = s.x.rooms.map((c) => {
      const room = { id: '', rect: rectOf(c.b, s.d), doors: [] };
      if (c.names.length) room.name = c.names[0];
      return room;
    });
    // CAD order was smallest first; the plan keeps the drawing's order, north to south, west to east.
    plan.sort((a, b) => a.rect[1] - b.rect[1] || a.rect[0] - b.rect[0]);
    plan.forEach((r) => { r.id = 'poly' + ++n; });
    let read = 0;
    const limit = counted.length > 1 ? s.x.p : null;
    for (const arc of arcs.filter((e) => !limit || inBox(limit, e.hinge, tol))) {
      const planArc = { hinge: toPlan(arc.hinge, s.d), ends: arc.ends.map((p) => toPlan(p, s.d)), sweep: arc.sweep };
      const found = doorFromArc(planArc, plan);
      if (found && addDoor(plan[found.room], found.door)) read++;
    }
    doorsRead += read;
    const said = assumeDoors(plan, { entrance: k === 0 });
    const title = s.x.title ? cleanText(s.x.title).replace(/^(?:ال)?(?:دور|طابق)\s+/, '').trim() : '';
    return { name: title || STOREY_AR[k] || 'الدور ' + (k + 1), rooms: plan, said, doorsRead: read, alignedBy: s.d.by || null };
  });
  // The site on the plot: its surfaces and pools by name or layer, its gates, and its wall
  // only where the file draws one (a fence layer, the word «سور», or thin outlines along
  // most of the plot's edge).
  const features = ground.site.map((c, i) => ({
    id: 'dxf_site_' + (i + 1), name: c.names[0] || KIND_AR[c.kind] || 'عنصر خارجي', kind: c.kind, rect: rectOf(c.b),
  }));
  let boundary = false;
  if (plot) {
    const t = 0.6 / roughScale;
    const onEdge = (b) => holds([plot[0] - t, plot[1] - t, plot[2] + t, plot[3] + t], b, 0)
      && (Math.abs(b[0] - plot[0]) <= t || Math.abs(b[2] - plot[2]) <= t || Math.abs(b[1] - plot[1]) <= t || Math.abs(b[3] - plot[3]) <= t);
    const slim = closed.filter((c) => thin(c) <= 0.5 && long(c) >= 0.8 && onEdge(c.b));
    const fenceSaid = polys.some((p) => SITE_LAYER.test(p.layer) && kindByLayer(p.layer) === 'fence') || texts.some((t2) => /(^|\s)(ال)?سور(\s|$)/.test(t2.text));
    const perimeter = 2 * ((plot[2] - plot[0]) + (plot[3] - plot[1])) * roughScale;
    const fenceLen = slim.filter((c) => !/GATE|بوابة/i.test(c.layer)).reduce((sum, c) => sum + long(c), 0);
    boundary = fenceSaid || fenceLen >= 0.5 * perimeter;
    // A gate: a slim outline on the plot's edge on a gate layer, or with «بوابة» written by it.
    // A gate: a slim outline on the plot's edge on a gate layer, or the one a «بوابة» is written
    // beside (within 1.5 m, and along its length), never a piece of a fence layer.
    const gateTexts = texts.filter((t2) => /بواب[ةه]|gate/i.test(t2.text));
    const along = (b, [x, y]) => (b[2] - b[0] >= b[3] - b[1] ? x >= b[0] && x <= b[2] : y >= b[1] && y <= b[3]);
    const labelOf = new Map();
    for (const t2 of gateTexts) {
      const best = slim.filter((c) => kindByLayer(c.layer) !== 'fence' && along(c.b, t2.at) && dist(c.b, t2.at) * roughScale <= 1.5)
        .sort((a, b) => far(a.b, t2.at) - far(b.b, t2.at))[0];
      if (best && !labelOf.has(best)) labelOf.set(best, t2);
    }
    for (const c of slim) {
      const gateLayer = SITE_LAYER.test(c.layer) && kindByLayer(c.layer) === 'gate' || /GATE|بوابة/i.test(c.layer);
      const label = labelOf.get(c);
      if (!gateLayer && !label) continue;
      const [x, z, w, d] = rectOf(c.b);
      const W2 = (plot[2] - plot[0]) * scale, D2 = (plot[3] - plot[1]) * scale;
      const x0 = Math.max(0, x), z0 = Math.max(0, z), x1 = Math.min(W2, x + w), z1 = Math.min(D2, z + d);
      if (x1 - x0 > 0.3 || z1 - z0 > 0.3) features.push({ id: 'dxf_gate_' + (features.length + 1), name: label ? cleanText(label.text) : 'بوابة', kind: 'gate', rect: [r3(x0), r3(z0), r3(Math.max(x1 - x0, 0.05)), r3(Math.max(z1 - z0, 0.05))] });
    }
  }
  const siteOut = plot || features.length ? {
    w: plot ? r3((plot[2] - plot[0]) * scale) : null, d: plot ? r3((plot[3] - plot[1]) * scale) : null,
    features, boundary_wall: boundary,
  } : null;
  // Names inside the drawn building that no closed outline holds: rooms the file does not outline.
  const gx = box(ground.rooms.flatMap((c) => [[c.b[0], c.b[1]], [c.b[2], c.b[3]]]));
  const span = [gx[0] - tol, gx[1] - tol, gx[2] + tol, gx[3] + tol];
  const unplaced = [...new Set(roomNames.filter((t) => inBox(span, t.at) && ![...rooms, ...site].some((c) => inBox(c.b, t.at, tol))).map((t) => t.text))];
  const said = { between: storeys.flatMap((s) => s.said.between), alone: storeys.flatMap((s) => s.said.alone), entrance: storeys[0].said.entrance };
  return {
    rooms: storeys[0].rooms, storeys, site: siteOut, insunits: doc.insunits, unit, trueScale: !!unit,
    doorsRead, said, unplaced, outlines,
    siteDrawn: features.filter((f) => f.kind !== 'other').map((f) => f.name),
    siteSkipped: features.filter((f) => f.kind === 'other').map((f) => f.name),
    siteUnnamed: outs.filter((c) => c.kind === 'site').length,
    parts: counted.length, unread, alignedBy: uppers[0]?.d.by || null, partRooms: ground.rooms.length,
  };
}

/* Storeys in Arabic: «دور واحد»، «دوران»… and as an object: «دورًا واحدًا»، «دورين»… */
export function storeysAr(n, object = false) {
  if (n === 1) return object ? 'دورًا واحدًا' : 'دور واحد';
  if (n === 2) return object ? 'دورين' : 'دوران';
  return n <= 10 ? n + ' أدوار' : object ? n + ' دورًا' : n + ' دورًا';
}

/* The page's words for what the file gave and what it did not. */
// drawn: false leaves out the sentence that lists what was drawn, so the line beside the
// drawing keeps what was laid out by assumption and what was not drawn.
export function dxfNotes(read, { drawn = true } = {}) {
  const notes = [];
  const storeys = read.storeys ? read.storeys.length : 1;
  if (storeys > 1) notes.push('قرأنا من الملف ' + storeysAr(storeys, true) + ' (' + read.storeys.map((s) => s.name).join('، ') + ')، ووضعنا كل دور فوق الأرضي بمطابقة ' + (read.alignedBy === 'lift' ? 'المصعد' : 'الدرج') + '.');
  if (read.unread > 0) notes.push('في الملف ' + (read.unread === 1 ? 'جزء آخر' : read.unread === 2 ? 'جزآن آخران' : read.unread + ' أجزاء أخرى') + ' فيه غرف لم نعرف أنه دور فوق الأرضي (لا درج ولا مصعد بالمقاس نفسه)، فلم نرسمه. لقراءة كل الأجزاء: ' + SIGNED_IN_PATH);
  if (drawn && read.site && (read.siteDrawn.length || read.site.boundary_wall)) notes.push('رسمنا من الموقع ما يسمّيه الملف: ' + quoted([...new Set(read.siteDrawn)]) + (read.site.boundary_wall ? (read.siteDrawn.length ? ' والسور' : 'السور') : '') + '.');
  if (read.siteSkipped.length) notes.push('لم نرسم ' + quoted([...new Set(read.siteSkipped)]) + ': المسودة على هذا الجهاز لا ترسم هذا النوع بعد.');
  if (read.unplaced.length) notes.push('أسماء في الملف بلا حدود مغلقة فلم نرسمها: ' + quoted(read.unplaced.slice(0, 6)) + (read.unplaced.length > 6 ? ' وغيرها' : '') + '.');
  return notes;
}
