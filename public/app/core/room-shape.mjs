// Room shapes beyond the rectangle: bays and chamfers on a room's rect.
// Twin of acs_room_shape.py (tests/remediation/test_room_shape_parity.mjs keeps the
// two equal on random rooms): the same outline, areas, clear sizes, overlap and
// Arabic findings. A room without bays or chamfers (absent, null or []) is exactly
// its rectangle and hasShape() is false, so every caller keeps its rectangle path.
// Read the Python module's docstring for the data model and the conventions.
export const EDGES = ['N', 'S', 'E', 'W'];
export const CORNERS = ['NW', 'NE', 'SE', 'SW'];
export const BAY_KINDS = ['semicircle', 'polygon3', 'polygon5'];
export const RESIDUALS = ['outside', 'solid'];
const FEATURE_KEYS = ['bays', 'chamfers'];
const OPENING_KEYS = ['doors', 'windows'];
export const MAX_BAYS = 4, MAX_CHAMFERS = 4, MAX_ARC_PIECES = 64;
export const CHORD_ERROR_M = 0.01, DEFAULT_ANGLE_DEG = 45.0, DEFAULT_WALL_T = 0.15, OPENING_TOL_M = 0.05;
const MAX_ID_CHARS = 160, EPS = 1e-9, SQRT2 = Math.sqrt(2.0);
export const KIND_AR = {semicircle: 'نصف دائري', polygon3: 'ثلاثي الأضلاع', polygon5: 'خماسي الأضلاع'};
export const EDGE_AR = {N: 'الشمالي', S: 'الجنوبي', E: 'الشرقي', W: 'الغربي'};
export const CORNER_AR = {NW: 'الشمالية الغربية', NE: 'الشمالية الشرقية', SE: 'الجنوبية الشرقية', SW: 'الجنوبية الغربية'};
const START = {N: 'NW', S: 'SW', W: 'NW', E: 'NE'};
const END = {N: 'NE', S: 'SE', W: 'SW', E: 'SE'};

const num = v => typeof v === 'number' && Number.isFinite(v);
const isInt = v => typeof v === 'number' && Number.isInteger(v);
const present = v => v !== undefined && v !== null && !(Array.isArray(v) && v.length === 0);
const isObj = v => v !== null && typeof v === 'object' && !Array.isArray(v);
const has = (o, k) => isObj(o) && Object.prototype.hasOwnProperty.call(o, k);
const radians = deg => deg * (Math.PI / 180.0);

/** Metres to two decimals as Python's "%.2f" writes them (a tie goes to the even digit). */
export function fmt(value) {
  const v = Number(value) + 0;
  const a = Math.abs(v);
  if (Number.isInteger(a * 8) && !Number.isInteger(a * 4)) {     // an exact binary tie at the third decimal
    let n = Math.floor(a * 100);
    if (n % 2 === 1) n += 1;
    return (v < 0 ? '-' : '') + (n / 100).toFixed(2);
  }
  return v.toFixed(2);
}

export function hasShape(room) {
  return isObj(room) && FEATURE_KEYS.some(k => present(room[k]));
}

export function featuresPresent(model) {
  const floors = isObj(model) ? model.floors : null;
  if (!isObj(floors)) return false;
  return Object.values(floors).some(f => isObj(f) && Array.isArray(f.rooms) && f.rooms.some(hasShape));
}

function rectOf(room) {
  const rc = isObj(room) ? room.rect : null;
  if (!Array.isArray(rc) || rc.length !== 4 || !rc.every(num) || rc[2] <= 0 || rc[3] <= 0) return null;
  return rc.map(Number);
}
const items = (room, key) => (isObj(room) && Array.isArray(room[key])) ? room[key].filter(isObj) : [];

export function wallTOf(model, room = null) {
  const ok = v => num(v) && v > 0 && v < 2;
  model = isObj(model) ? model : {};
  const meta = isObj(model.meta) ? model.meta : {};
  for (const v of [isObj(room) ? room.wall_t : undefined, meta.exterior_wall_t, model.wall_t]) if (ok(v)) return v;
  return DEFAULT_WALL_T;
}

export function walledEdges(room) {
  const v = isObj(room) ? room.walls : undefined;
  if (Array.isArray(v)) return EDGES.filter(e => v.includes(e));
  if (v === 'none' || v === 'line') return [];
  return EDGES.slice();
}

function frameOf(rect, edge) {
  const [x, z, w, d] = rect;
  if (edge === 'N') return [[x, z], [1.0, 0.0], [0.0, -1.0], w];
  if (edge === 'S') return [[x, z + d], [1.0, 0.0], [0.0, 1.0], w];
  if (edge === 'W') return [[x, z], [0.0, 1.0], [-1.0, 0.0], d];
  return [[x + w, z], [0.0, 1.0], [1.0, 0.0], d];
}
function world(frame, u, v) {
  const [[ox, oz], [ax, az], [nx, nz]] = frame;
  return [ox + u * ax + v * nx, oz + u * az + v * nz];
}

function chamferSizes(room) {
  const out = {};
  for (const ch of items(room, 'chamfers')) {
    const corner = ch.corner, size = ch.size;
    if (CORNERS.includes(corner) && num(size) && size > 0 && !(corner in out)) out[corner] = size;
  }
  return out;
}

export function legs(room, edge, rect = null) {
  rect = rect || rectOf(room);
  const sizes = chamferSizes(room);
  const length = (edge === 'N' || edge === 'S') ? rect[2] : rect[3];
  return [sizes[START[edge]] ?? 0.0, length - (sizes[END[edge]] ?? 0.0), length];
}

function polygon5Alpha(c, h) {
  let lo = 0.0, hi = Math.PI / 2.0;
  for (let i = 0; i < 80; i++) {
    const mid = (lo + hi) / 2.0;
    if (c * (Math.cos(mid / 5.0) - Math.cos(mid)) / Math.sin(mid) < h) lo = mid; else hi = mid;
  }
  return (lo + hi) / 2.0;
}

function arcPieces(radius, angle) {
  if (radius <= CHORD_ERROR_M / 2.0) return 2;
  const step = 2.0 * Math.acos(1.0 - CHORD_ERROR_M / radius);
  return Math.max(2, Math.ceil(angle / step - 1e-9));
}

const angleOf = bay => num(bay.angle_deg) ? bay.angle_deg : DEFAULT_ANGLE_DEG;

function bayProblem(bay) {
  if (!EDGES.includes(bay.edge)) return 'BAY_EDGE_INVALID';
  if (!BAY_KINDS.includes(bay.kind)) return 'BAY_KIND_INVALID';
  if (!['offset', 'width', 'depth'].every(k => num(bay[k])) || bay.width <= 0 || bay.depth <= 0) return 'BAY_SIZE_INVALID';
  const kind = bay.kind, width = bay.width, depth = bay.depth;
  if (has(bay, 'angle_deg') && bay.angle_deg !== null && bay.angle_deg !== undefined) {
    const angle = bay.angle_deg;
    if (kind !== 'polygon3') return 'BAY_ANGLE_NOT_POLYGON3';
    if (!num(angle) || !(angle > 0 && angle <= 90)) return 'BAY_ANGLE_INVALID';
  }
  if (kind === 'polygon3') {
    if (width - 2.0 * depth / Math.tan(radians(angleOf(bay))) <= EPS) return 'BAY_FRONT_NOT_POSITIVE';
  } else if (kind === 'semicircle') {
    if (depth > width / 2.0 + EPS) return 'BAY_TOO_DEEP';
    const radius = (width * width / 4.0 + depth * depth) / (2.0 * depth);
    if (arcPieces(radius, 4.0 * Math.atan(depth / (width / 2.0))) > MAX_ARC_PIECES) return 'BAY_ARC_TOO_LARGE';
  } else if (depth > Math.cos(Math.PI / 10.0) * width / 2.0 - EPS) return 'BAY_TOO_DEEP';
  return null;
}

function bayLocal(bay) {
  if (!isObj(bay) || bayProblem(bay) !== null) return null;
  const kind = bay.kind, m = bay.offset, width = bay.width, h = bay.depth;
  const c = width / 2.0, a = m - c, b = m + c;
  const out = {a, b, m, h, kind};
  let points;
  if (kind === 'polygon3') {
    const s = h / Math.tan(radians(angleOf(bay)));
    points = [[a, 0.0], [a + s, h], [b - s, h], [b, 0.0]];
  } else if (kind === 'polygon5') {
    const alpha = polygon5Alpha(c, h), radius = c / Math.sin(alpha), vc = -radius * Math.cos(alpha);
    points = [[a, 0.0]];
    for (let k = 1; k < 5; k++) {
      const theta = -alpha + k * (2.0 * alpha / 5.0);
      points.push([m + radius * Math.sin(theta), vc + radius * Math.cos(theta)]);
    }
    points.push([b, 0.0]);
    Object.assign(out, {vc, R: radius, alpha});
  } else {
    const radius = (c * c + h * h) / (2.0 * h), alpha = Math.atan2(c, radius - h);
    Object.assign(out, {vc: h - radius, R: radius, alpha});
    out.points = [[a, 0.0], [b, 0.0]];
    out.facets = [{p0: [a, 0.0], p1: [b, 0.0], length: 2.0 * alpha * radius, arc: true}];
    return out;
  }
  out.points = points;
  out.facets = points.slice(0, -1).map((p, i) => ({p0: p, p1: points[i + 1], arc: false,
    length: Math.hypot(points[i + 1][0] - p[0], points[i + 1][1] - p[1])}));
  return out;
}

function arcLocal(geom) {
  const alpha = geom.alpha, radius = geom.R;
  const n = Math.min(MAX_ARC_PIECES, arcPieces(radius, 2.0 * alpha));
  const pts = [[geom.a, 0.0]];
  for (let k = 1; k < n; k++) {
    const theta = -alpha + k * (2.0 * alpha / n);
    pts.push([geom.m + radius * Math.sin(theta), geom.vc + radius * Math.cos(theta)]);
  }
  pts.push([geom.b, 0.0]);
  return pts;
}

function facetPoint(geom, facet, s) {
  if (facet.arc) {
    const theta = -geom.alpha + s / geom.R;
    return [[geom.m + geom.R * Math.sin(theta), geom.vc + geom.R * Math.cos(theta)], [Math.sin(theta), Math.cos(theta)]];
  }
  const [u0, v0] = facet.p0, [u1, v1] = facet.p1;
  const du = u1 - u0, dv = v1 - v0;
  const k = facet.length > 0 ? s / facet.length : 0.0;
  return [[u0 + du * k, v0 + dv * k], [-dv / facet.length, du / facet.length]];
}

function chamferFacet(rect, corner, size) {
  const [x, z, w, d] = rect, r = 1.0 / SQRT2;
  if (corner === 'NW') return [[x + size, z], [x, z + size], [-r, -r]];
  if (corner === 'NE') return [[x + w - size, z], [x + w, z + size], [r, -r]];
  if (corner === 'SE') return [[x + w - size, z + d], [x + w, z + d - size], [r, r]];
  return [[x + size, z + d], [x, z + d - size], [-r, r]];
}

function goodBays(room, rect) {
  const out = [];
  for (const bay of items(room, 'bays')) {
    const geom = bayLocal(bay);
    if (geom !== null) out.push([bay, frameOf(rect, bay.edge), geom]);
  }
  return out;
}

const byPair = (p, q) => (p[0] - q[0]) || (p[1] - q[1]);

export function featureSpans(room, edge) {
  const rect = rectOf(room);
  if (rect === null || !hasShape(room)) return [];
  const [lo, hi, length] = legs(room, edge, rect);
  let spans = [];
  if (lo > 0) spans.push([0.0, lo]);
  spans = spans.concat(goodBays(room, rect).filter(([bay]) => bay.edge === edge).map(([, , g]) => [g.a, g.b]));
  if (hi < length) spans.push([hi, length]);
  return spans.sort(byPair);
}

export function edgeSpans(room, edge) {
  const rect = rectOf(room);
  if (rect === null) return [];
  const length = (edge === 'N' || edge === 'S') ? rect[2] : rect[3];
  if (!hasShape(room)) return [[0.0, length]];
  const [lo, hi] = legs(room, edge, rect);
  const out = [];
  let cursor = lo;
  for (const [a, b] of goodBays(room, rect).filter(([bay]) => bay.edge === edge).map(([, , g]) => [g.a, g.b]).sort(byPair)) {
    if (a - cursor > EPS) out.push([cursor, Math.min(a, hi)]);
    cursor = Math.max(cursor, b);
  }
  if (hi - cursor > EPS) out.push([cursor, hi]);
  return out;
}

function outline(room, walled, expand) {
  const rect = rectOf(room);
  if (rect === null) return null;
  walled = new Set(walled === null || walled === undefined ? walledEdges(room) : walled);
  const shaped = hasShape(room);
  const sizes = shaped ? chamferSizes(room) : {};
  const bays = shaped ? goodBays(room, rect) : [];
  const out = [];
  const piece = (frame, edge, u0, u1) => {
    if (Math.abs(u1 - u0) > EPS) out.push({a: world(frame, u0, 0.0), b: world(frame, u1, 0.0), bulge: 0.0,
      wall: walled.has(edge), kind: 'edge', edge, id: null, facet: null});
  };
  const facets = (bay, frame, geom, forward) => {
    const n = geom.facets.length;
    for (let j = 0; j < n; j++) {
      const i = forward ? j : n - 1 - j;
      const f = geom.facets[i];
      let chords;
      if (f.arc && expand) {
        const local = arcLocal(geom);
        chords = local.slice(0, -1).map((p, k) => [p, local[k + 1], 0.0]);
      } else {
        const bulge = f.arc ? geom.h / ((geom.b - geom.a) / 2.0) : 0.0;
        chords = [[f.p0, f.p1, bulge]];
      }
      if (!forward) chords = chords.slice().reverse().map(([p0, p1, bulge]) => [p1, p0, bulge]);
      for (const [p0, p1, bulge] of chords) out.push({a: world(frame, p0[0], p0[1]), b: world(frame, p1[0], p1[1]), bulge,
        wall: true, kind: 'bay', edge: bay.edge, id: bay.id === undefined ? null : bay.id, facet: i});
    }
  };
  const corner = (name, forward) => {
    if (!(name in sizes)) return;
    const [start, end] = chamferFacet(rect, name, sizes[name]);
    const ch = items(room, 'chamfers').find(c => c.corner === name);
    out.push({a: forward ? start : end, b: forward ? end : start, bulge: 0.0, wall: true, kind: 'chamfer',
      edge: null, id: ch.id === undefined ? null : ch.id, facet: 0});
  };
  for (const [edge, forward, after, afterForward] of [['N', true, 'NE', true], ['E', true, 'SE', false],
    ['S', false, 'SW', true], ['W', false, 'NW', false]]) {
    const frame = frameOf(rect, edge);
    const [lo, hi] = legs(room, edge, rect);
    const mine = bays.map(([bay, , g], n) => [g.a, n, bay.edge]).filter(r => r[2] === edge).map(r => [r[0], r[1]]).sort(byPair);
    if (forward) {
      let cursor = lo;
      for (const [, n] of mine) {
        const [bay, , geom] = bays[n];
        piece(frame, edge, cursor, geom.a); facets(bay, frame, geom, true); cursor = geom.b;
      }
      piece(frame, edge, cursor, hi);
    } else {
      let cursor = hi;
      for (const [, n] of mine.slice().reverse()) {
        const [bay, , geom] = bays[n];
        piece(frame, edge, cursor, geom.b); facets(bay, frame, geom, false); cursor = geom.a;
      }
      piece(frame, edge, cursor, lo);
    }
    corner(after, afterForward);
  }
  return out;
}

export function boundary(room, walled = null) { return outline(room, walled, false); }

export function footprint(room) {
  const segs = outline(room, null, true);
  return segs === null ? null : segs.map(s => s.a.slice());
}

function bayWorld(rect, bay, geom) {
  const frame = frameOf(rect, bay.edge);
  return (geom.kind === 'semicircle' ? arcLocal(geom) : geom.points).map(([u, v]) => world(frame, u, v));
}

function signedArea(points) {
  let s = 0.0;
  for (let i = 0; i < points.length; i++) {
    const [x0, z0] = points[i], [x1, z1] = points[(i + 1) % points.length];
    s += x0 * z1 - x1 * z0;
  }
  return s / 2.0;
}
const ccw = points => signedArea(points) >= 0 ? points : points.slice().reverse();

function core(room, rect) {
  const [x, z, w, d] = rect;
  const s = hasShape(room) ? chamferSizes(room) : {};
  const [nw, ne, se, sw] = CORNERS.map(c => s[c] ?? 0.0);
  const pts = [[x + nw, z], [x + w - ne, z], [x + w, z + ne], [x + w, z + d - se],
    [x + w - se, z + d], [x + sw, z + d], [x, z + d - sw], [x, z + nw]];
  const out = [];
  for (const p of pts) {
    const last = out[out.length - 1];
    if (!last || Math.abs(p[0] - last[0]) > EPS || Math.abs(p[1] - last[1]) > EPS) out.push(p);
  }
  if (out.length > 1 && Math.abs(out[0][0] - out[out.length - 1][0]) <= EPS && Math.abs(out[0][1] - out[out.length - 1][1]) <= EPS) out.pop();
  return out;
}

export function bounds(room) {
  const rect = rectOf(room);
  if (rect === null) return null;
  const [x, z, w, d] = rect;
  let box = [x, z, x + w, z + d];
  for (const [, frame, geom] of (hasShape(room) ? goodBays(room, rect) : [])) {
    for (const [u, v] of [[geom.a, 0.0], [geom.b, geom.h]]) {
      const [px, pz] = world(frame, u, v);
      box = [Math.min(box[0], px), Math.min(box[1], pz), Math.max(box[2], px), Math.max(box[3], pz)];
    }
  }
  return box;
}

function lineMeet(n1, c1, n2, c2) {
  const det = n1[0] * n2[1] - n1[1] * n2[0];
  if (Math.abs(det) < 1e-12) return null;
  return [(c1 * n2[1] - c2 * n1[1]) / det, (n1[0] * c2 - n2[0] * c1) / det];
}

function bayClear(geom, t) {
  const h = geom.h;
  if (geom.kind === 'semicircle') {
    const radius = geom.R, inner = geom.R - t / 2.0;
    if (inner <= 0) return [0.0, 0.0, 0.0];
    const delta = radius - h - t / 2.0;
    const half = Math.sqrt(Math.max(0.0, inner * inner - delta * delta));
    const area = inner * inner * Math.acos(Math.max(-1.0, Math.min(1.0, delta / inner))) - delta * half;
    return [2.0 * half, h, Math.max(0.0, area)];
  }
  const lines = geom.facets.map(f => {
    const [u0, v0] = f.p0, [u1, v1] = f.p1;
    const n = [(v1 - v0) / f.length, -(u1 - u0) / f.length];
    return [n, n[0] * u0 + n[1] * v0 + t / 2.0];
  });
  const base = [[0.0, 1.0], -t / 2.0];
  const pts = [lineMeet(base[0], base[1], lines[0][0], lines[0][1])];
  for (let i = 1; i < lines.length; i++) pts.push(lineMeet(lines[i - 1][0], lines[i - 1][1], lines[i][0], lines[i][1]));
  pts.push(lineMeet(lines[lines.length - 1][0], lines[lines.length - 1][1], base[0], base[1]));
  if (pts.some(p => p === null)) return [0.0, 0.0, 0.0];
  for (let i = 0; i < geom.facets.length; i++) {
    const [u0, v0] = geom.facets[i].p0, [u1, v1] = geom.facets[i].p1;
    if ((pts[i + 1][0] - pts[i][0]) * (u1 - u0) + (pts[i + 1][1] - pts[i][1]) * (v1 - v0) <= 0) return [0.0, 0.0, 0.0];
  }
  const width = pts[pts.length - 1][0] - pts[0][0];
  const depth = Math.max(...pts.map(p => p[1])) + t / 2.0;
  if (width <= 0) return [0.0, 0.0, 0.0];
  return [width, depth, Math.max(0.0, Math.abs(signedArea(pts)))];
}

function bayArea(geom) {
  if (geom.kind === 'semicircle') {
    const radius = geom.R, alpha = geom.alpha;
    return radius * radius * (2.0 * alpha - Math.sin(2.0 * alpha)) / 2.0;
  }
  return Math.abs(signedArea(geom.points));
}

export const chamferClear = (size, t) => size - t * (1.0 - 1.0 / SQRT2);
export const chamferForClear = (clear, t) => clear + t * (1.0 - 1.0 / SQRT2);

export function bayForClear(kind, clearW, clearD, t, angleDeg = null) {
  if (!BAY_KINDS.includes(kind) || ![clearW, clearD].every(v => num(v) && v > 0) || !num(t) || t < 0) return null;
  if (kind === 'polygon3') {
    const angle = num(angleDeg) ? angleDeg : DEFAULT_ANGLE_DEG;
    return {width: clearW + t * Math.tan(radians(angle) / 2.0), depth: clearD};
  }
  if (kind === 'semicircle') return {width: 2.0 * Math.sqrt((clearW / 2.0) ** 2 + clearD * t), depth: clearD};
  let lo = Math.max(clearW, 2.0 * clearD / Math.cos(Math.PI / 10.0) + 1e-6);
  let hi = lo + 10.0 * t + 1.0;
  const clearAt = width => {
    const geom = bayLocal({edge: 'N', kind: 'polygon5', offset: width / 2.0, width, depth: clearD});
    return geom ? bayClear(geom, t)[0] : -1.0;
  };
  if (clearAt(lo) > clearW + 1e-9 || clearAt(hi) < clearW) return null;
  for (let i = 0; i < 80; i++) {
    const mid = (lo + hi) / 2.0;
    if (clearAt(mid) < clearW) lo = mid; else hi = mid;
  }
  return {width: (lo + hi) / 2.0, depth: clearD};
}

export function areaParts(room, t = 0.0, rectArea = null) {
  const rect = rectOf(room);
  if (rect === null) return null;
  const base = num(rectArea) ? rectArea : rect[2] * rect[3];
  const bays = [], chamfers = [];
  if (hasShape(room)) {
    for (const [bay, , geom] of goodBays(room, rect))
      bays.push({id: bay.id === undefined ? null : bay.id, area: t > 0 ? bayClear(geom, t)[2] : bayArea(geom)});
    const sizes = chamferSizes(room);
    for (const ch of items(room, 'chamfers')) {
      const corner = ch.corner;
      if (corner in sizes && sizes[corner] === ch.size) {
        const leg = t > 0 ? Math.max(0.0, chamferClear(sizes[corner], t)) : sizes[corner];
        chamfers.push({id: ch.id === undefined ? null : ch.id, area: leg * leg / 2.0});
      }
    }
  }
  let bayArea_ = 0.0, chamferArea = 0.0;
  for (const b of bays) bayArea_ += b.area;
  for (const c of chamfers) chamferArea += c.area;
  return {rect: base, bays, chamfers, bay_area: bayArea_, chamfer_area: chamferArea, total: base + bayArea_ - chamferArea};
}

export function areaWords(parts) {
  let text = fmt(parts.rect) + ' م²';
  if (parts.bays.length) text += ' + بروز ' + fmt(parts.bay_area) + ' م²';
  if (parts.chamfers.length) text += ' − شطف ' + fmt(parts.chamfer_area) + ' م²';
  return text + ' = ' + fmt(parts.total) + ' م²';
}

export function shapeOf(room, t = 0.0) {
  const rect = rectOf(room);
  if (rect === null || !hasShape(room)) return null;
  const bays = goodBays(room, rect).map(([bay, , geom]) => {
    const [cw, cd] = bayClear(geom, t);
    return {id: bay.id === undefined ? null : bay.id, edge: bay.edge, kind: geom.kind, offset: geom.m,
      width: geom.b - geom.a, depth: geom.h, angle_deg: geom.kind === 'polygon3' ? angleOf(bay) : null,
      clear_width: cw, clear_depth: cd};
  });
  const sizes = chamferSizes(room);
  const chamfers = items(room, 'chamfers').filter(ch => ch.corner in sizes && sizes[ch.corner] === ch.size)
    .filter(ch => CORNERS.includes(ch.corner))
    .map(ch => ({id: ch.id === undefined ? null : ch.id, corner: ch.corner, size: sizes[ch.corner],
      clear_size: chamferClear(sizes[ch.corner], t), residual: RESIDUALS.includes(ch.residual) ? ch.residual : null}));
  return {bays, chamfers};
}

export function shapeWords(room, t = 0.0) {
  const shape = shapeOf(room, t);
  if (!shape) return '';
  const words = shape.bays.map(b => 'بروز ' + KIND_AR[b.kind] + ' ' + fmt(b.clear_width) + ' × ' + fmt(b.clear_depth)
    + ' على الجدار ' + EDGE_AR[b.edge]);
  for (const c of shape.chamfers) words.push('شطف ' + fmt(c.clear_size) + ' في الزاوية ' + CORNER_AR[c.corner]);
  return words.join('، ');
}

export function featureOpenings(room) {
  const rect = rectOf(room);
  if (rect === null || !hasShape(room)) return [];
  const out = [];
  for (const [bay, frame, geom] of goodBays(room, rect)) {
    for (const key of OPENING_KEYS) {
      items(bay, key).forEach((op, i) => {
        const facet = op.facet, offset = op.offset;
        if (!isInt(facet) || !(facet >= 0 && facet < geom.facets.length) || !num(offset)) return;
        const f = geom.facets[facet];
        const [[u, v], [nu, nv]] = facetPoint(geom, f, offset);
        const [, [ax, az], [nx, nz]] = frame;
        out.push({feature: bay.id === undefined ? null : bay.id, feature_kind: 'bay', edge: bay.edge, corner: null,
          kind: key, index: i, facet, offset, width: num(op.width) ? op.width : null, facet_length: f.length,
          point: world(frame, u, v), normal: [nu * ax + nv * nx, nu * az + nv * nz]});
      });
    }
  }
  const sizes = chamferSizes(room);
  for (const ch of items(room, 'chamfers')) {
    const corner = ch.corner;
    if (!(corner in sizes) || sizes[corner] !== ch.size) continue;
    const [start, end, normal] = chamferFacet(rect, corner, sizes[corner]);
    const length = sizes[corner] * SQRT2;
    for (const key of OPENING_KEYS) {
      items(ch, key).forEach((op, i) => {
        const offset = op.offset;
        if ((op.facet === undefined ? 0 : op.facet) !== 0 || !num(offset)) return;
        const k = offset / length;
        out.push({feature: ch.id === undefined ? null : ch.id, feature_kind: 'chamfer', edge: null, corner,
          kind: key, index: i, facet: 0, offset, width: num(op.width) ? op.width : null, facet_length: length,
          point: [start[0] + (end[0] - start[0]) * k, start[1] + (end[1] - start[1]) * k], normal: [normal[0], normal[1]]});
      });
    }
  }
  return out;
}

export function hasFeatureDoor(room) {
  return hasShape(room) && FEATURE_KEYS.some(key => items(room, key).some(f => items(f, 'doors').length > 0));
}

// ── drawing: the outline as a path, the features' walls (acs_room_shape) ──
// A path is a list of [x, z, bulge]: the bulge of the piece from that point to the next.
const CORNER_POINT = {NW: [0, 0], NE: [1, 0], SE: [1, 1], SW: [0, 1]};

/** The room's outline as one closed path [[x, z, bulge]] (arcs as arcs), or null. */
export function outlineLoop(room) {
  const segs = boundary(room);
  return segs === null ? null : segs.map(s => [s.a[0], s.a[1], s.bulge]);
}

/** A number in a path: to the millimetre, half up, shortest form (as acs_room_shape._svg_num). */
const svgNum = v => String(Math.round(v * 1000) / 1000);

/** An SVG path of a path drawn at (ox + x * k, oy + z * k), its arcs as SVG arcs. */
export function svgPath(loop, k = 1, ox = 0, oy = 0, closed = true) {
  if (!Array.isArray(loop) || !loop.length) return '';
  const pts = loop.map(p => [ox + p[0] * k, oy + p[1] * k, num(p[2]) ? p[2] : 0]);
  let out = 'M' + svgNum(pts[0][0]) + ' ' + svgNum(pts[0][1]);
  for (let i = 0; i < pts.length; i++) {
    if (!closed && i === pts.length - 1) return out;
    const [x, y, bulge] = pts[i], [nx, ny] = pts[(i + 1) % pts.length];
    if (bulge) {
      const half = 2 * Math.atan(Math.abs(bulge));
      const r = Math.sin(half) > EPS ? Math.hypot(nx - x, ny - y) / (2 * Math.sin(half)) : 0;
      out += 'A' + svgNum(r) + ' ' + svgNum(r) + ' 0 ' + (Math.abs(bulge) > 1 ? 1 : 0) + ' ' + (bulge > 0 ? 1 : 0)
        + ' ' + svgNum(nx) + ' ' + svgNum(ny);
    } else if (i < pts.length - 1) out += 'L' + svgNum(nx) + ' ' + svgNum(ny);
  }
  return out + 'Z';
}

/** Each bay's and chamfer's wall as an open path on its centreline, from half a wall t
 * inside the host wall at one end to half a wall inside it at the other. */
export function featureWallPaths(room, t) {
  const rect = rectOf(room);
  if (rect === null || !hasShape(room)) return [];
  const half = num(t) && t > 0 ? t / 2 : 0, out = [];
  for (const [, frame, geom] of goodBays(room, rect)) {
    const [, along, outward] = frame, det = along[0] * outward[1] - along[1] * outward[0];
    const arc = geom.kind === 'semicircle' ? -det * geom.h / ((geom.b - geom.a) / 2) : 0;
    const pts = geom.points.map(([u, v]) => world(frame, u, v));
    out.push([[pts[0][0] - along[0] * half, pts[0][1] - along[1] * half, 0],
      ...pts.map((p, i) => [p[0], p[1], i < pts.length - 1 ? arc : 0]),
      [pts[pts.length - 1][0] + along[0] * half, pts[pts.length - 1][1] + along[1] * half, 0]]);
  }
  const sizes = chamferSizes(room);
  for (const ch of items(room, 'chamfers')) {
    const corner = ch.corner;
    if (!(corner in sizes) || sizes[corner] !== ch.size) continue;
    const [start, end] = chamferFacet(rect, corner, sizes[corner]), size = sizes[corner];
    const at = [rect[0] + CORNER_POINT[corner][0] * rect[2], rect[1] + CORNER_POINT[corner][1] * rect[3]];
    out.push([[start[0] + (start[0] - at[0]) / size * half, start[1] + (start[1] - at[1]) / size * half, 0],
      [start[0], start[1], 0], [end[0], end[1], 0],
      [end[0] + (end[0] - at[0]) / size * half, end[1] + (end[1] - at[1]) / size * half, 0]]);
  }
  return out;
}

const issue = (code, feature, message) => ({code, feature: feature === undefined ? null : feature, message});
function nameOf(feature, word, n) {
  const fid = isObj(feature) ? feature.id : null;
  return (typeof fid === 'string' && fid) ? word + ' «' + fid + '»' : word + ' رقم ' + (n + 1);
}
const BAY_WORDS = {
  BAY_EDGE_INVALID: 'جداره غير معروف — اكتب edge: N أو S أو E أو W',
  BAY_KIND_INVALID: 'نوعه غير معروف — kind: semicircle (نصف دائري) أو polygon3 (ثلاثي) أو polygon5 (خماسي)',
  BAY_SIZE_INVALID: 'offset وwidth وdepth أعداد حقيقية، والعرض والعمق موجبان',
  BAY_ANGLE_NOT_POLYGON3: 'الزاوية angle_deg للبروز الثلاثي (polygon3) وحده',
  BAY_ANGLE_INVALID: 'الزاوية angle_deg عدد أكبر من 0 وحتى 90 درجة',
  BAY_FRONT_NOT_POSITIVE: 'ضلعه الأمامي لا يبقى له طول: العرض أقل من ضعف العمق مقسومًا على ظل الزاوية',
  BAY_TOO_DEEP: 'أعمق من أن يمر به قوس عبر طرفي فتحته',
  BAY_ARC_TOO_LARGE: 'قوسه أكبر من أن يُرسم بـ64 وترًا بخطأ لا يتجاوز 1 سم'};

export function checkRoom(room, wallT = null) {
  const rect = rectOf(room);
  if (rect === null || !hasShape(room)) return [];
  const t = (num(wallT) && wallT > 0) ? wallT : DEFAULT_WALL_T;
  const out = [], ids = new Set();
  for (const [key, word, cap] of [['bays', 'البروز', MAX_BAYS], ['chamfers', 'الشطف', MAX_CHAMFERS]]) {
    const value = room[key];
    if (!present(value)) continue;
    if (!Array.isArray(value)) { out.push(issue('FEATURES_NOT_LIST', null, word + ' يُكتب قائمة (' + key + ': [...]).')); continue; }
    if (value.length > cap) out.push(issue('TOO_MANY_FEATURES', null, 'أكثر من ' + cap + ' في الغرفة (' + key + ': '
      + value.length + ') — الحد ' + cap + '.'));
    value.forEach((item, n) => {
      if (!isObj(item)) { out.push(issue('FEATURE_NOT_OBJECT', null, word + ' رقم ' + (n + 1) + ' ليس كائنًا.')); return; }
      const fid = item.id;
      if (typeof fid !== 'string' || !fid.trim() || fid.length > MAX_ID_CHARS)
        out.push(issue('FEATURE_ID_INVALID', null, word + ' رقم ' + (n + 1) + ' بلا معرّف id صالح.'));
      else if (ids.has(fid)) out.push(issue('FEATURE_ID_DUPLICATE', fid, 'المعرّف «' + fid + '» مكرّر في الغرفة.'));
      else ids.add(fid);
    });
  }
  const sizes = chamferSizes(room);
  const seen = new Set();
  items(room, 'chamfers').forEach((ch, n) => {
    const label = nameOf(ch, 'الشطف', n), fid = ch.id, corner = ch.corner, size = ch.size;
    if (!CORNERS.includes(corner)) { out.push(issue('CHAMFER_CORNER_INVALID', fid, label + ': زاويته غير معروفة — corner: NW أو NE أو SE أو SW.')); return; }
    if (seen.has(corner)) { out.push(issue('CHAMFER_CORNER_DUPLICATE', fid, label + ': للزاوية ' + CORNER_AR[corner] + ' شطف آخر.')); return; }
    seen.add(corner);
    if (!num(size) || size <= 0) { out.push(issue('CHAMFER_SIZE_INVALID', fid, label + ': size عدد موجب.')); return; }
    if (ch.residual !== undefined && ch.residual !== null && !RESIDUALS.includes(ch.residual))
      out.push(issue('CHAMFER_RESIDUAL_INVALID', fid, label + ': residual إما outside (خارج المبنى) أو solid (ردم).'));
    if (ch.residual === 'solid' && items(ch, 'doors').length)
      out.push(issue('DOOR_ON_SOLID_CHAMFER', fid, label + ': باب على شطف مردوم لا يؤدي إلى أي مكان.'));
    if (chamferClear(size, t) <= 0)
      out.push(issue('CHAMFER_TOO_SMALL', fid, label + ': ' + fmt(size) + ' م أقصر من أن يبقى له وجه داخلي بجدار سماكته '
        + fmt(t) + ' م.'));
  });
  for (const edge of EDGES) {
    const [lo, hi, length] = legs(room, edge, rect);
    if (lo + (length - hi) > length + EPS)
      out.push(issue('CHAMFER_TOO_LARGE', null, 'الشطفان على الجدار ' + EDGE_AR[edge] + ' (' + fmt(lo) + ' م و'
        + fmt(length - hi) + ' م) أطول من الجدار (' + fmt(length) + ' م).'));
  }
  const mouths = {N: [], S: [], E: [], W: []};
  items(room, 'bays').forEach((bay, n) => {
    const label = nameOf(bay, 'البروز', n), fid = bay.id;
    const problem = bayProblem(bay);
    if (problem !== null) { out.push(issue(problem, fid, label + ': ' + BAY_WORDS[problem] + '.')); return; }
    const geom = bayLocal(bay), edge = bay.edge;
    const [lo, hi, length] = legs(room, edge, rect);
    if (geom.a < lo + t - EPS || geom.b > hi - t + EPS)
      out.push(issue('BAY_OUTSIDE_EDGE', fid, label + ': فتحته من ' + fmt(geom.a) + ' إلى ' + fmt(geom.b) + ' م على الجدار '
        + EDGE_AR[edge] + '، وتتسع بين ' + fmt(lo + t) + ' و' + fmt(hi - t) + ' م (طول الجدار ' + fmt(length)
        + ' م، ويبقى سمك جدار ' + fmt(t) + ' م عند كل طرف).'));
    for (const [otherFid, a, b] of mouths[edge])
      if (geom.a < b + t - EPS && a < geom.b + t - EPS)
        out.push(issue('BAYS_OVERLAP', fid, label + ' يتداخل مع البروز «' + otherFid + '» على الجدار ' + EDGE_AR[edge]
          + ' أو يلاصقه دون جدار بينهما.'));
    mouths[edge].push([fid, geom.a, geom.b]);
    for (const key of OPENING_KEYS) out.push(...openingIssues(bay, key, label, geom.facets.map(f => f.length)));
  });
  items(room, 'chamfers').forEach((ch, n) => {
    const corner = ch.corner;
    if (corner in sizes && sizes[corner] === ch.size)
      for (const key of OPENING_KEYS) out.push(...openingIssues(ch, key, nameOf(ch, 'الشطف', n), [sizes[corner] * SQRT2]));
  });
  for (const key of OPENING_KEYS) {
    for (const op of items(room, key)) {
      if (!EDGES.includes(op.edge) || !num(op.offset)) continue;
      const width = has(op, 'width') ? op.width : 0.9;
      if (!num(width) || width <= 0) continue;
      const edge = op.edge, a = op.offset - width / 2.0, b = op.offset + width / 2.0;
      const [word, runs, lies] = key === 'doors' ? ['باب', 'يمتد', 'يقع'] : ['نافذة', 'تمتد', 'تقع'];
      const [lo, hi, length] = legs(room, edge, rect);
      if ((lo > 0 && a < lo - OPENING_TOL_M) || (hi < length && b > hi + OPENING_TOL_M))
        out.push(issue('OPENING_ON_CHAMFER_LEG', op.id, word + ' على الجدار ' + EDGE_AR[edge] + ' ' + runs + ' على ساق الشطف (من '
          + fmt(a) + ' إلى ' + fmt(b) + ' م، والجدار بين ' + fmt(lo) + ' و' + fmt(hi) + ' م).'));
      for (const [fid, ma, mb] of mouths[edge])
        if (Math.min(b, mb) - Math.max(a, ma) > OPENING_TOL_M)
          out.push(issue('OPENING_IN_BAY_MOUTH', op.id, word + ' على الجدار ' + EDGE_AR[edge] + ' ' + lies + ' في فتحة البروز «' + fid
            + '» (من ' + fmt(ma) + ' إلى ' + fmt(mb) + ' م) — الفتحات في البروز تُكتب على أضلاعه.'));
    }
  }
  return out;
}

function openingIssues(feature, key, label, lengths) {
  const value = feature[key];
  if (value === undefined || value === null) return [];
  if (!Array.isArray(value)) return [issue('FEATURE_OPENING_INVALID', feature.id, label + ': ' + key + ' يُكتب قائمة.')];
  const [word, valid] = key === 'doors' ? ['باب', 'صالح'] : ['نافذة', 'صالحة'];
  const out = [];
  value.forEach((op, i) => {
    const facet = isObj(op) ? (has(op, 'facet') ? op.facet : 0) : null;
    if (!isObj(op) || !isInt(facet) || !(facet >= 0 && facet < lengths.length) || !num(op.offset) || !num(op.width)
        || op.width <= 0 || ['height', 'sill'].some(k => has(op, k) && (!num(op[k]) || op[k] < 0 || (k === 'height' && op[k] === 0)))) {
      out.push(issue('FEATURE_OPENING_INVALID', feature.id, label + ': ' + word + ' رقم ' + (i + 1) + ' غير ' + valid + ' — facet رقم ضلع من 0 إلى '
        + (lengths.length - 1) + '، وoffset وwidth أعداد والعرض موجب.'));
      return;
    }
    const a = op.offset - op.width / 2.0, b = op.offset + op.width / 2.0;
    if (a < -OPENING_TOL_M || b > lengths[facet] + OPENING_TOL_M)
      out.push(issue('FEATURE_OPENING_OUTSIDE_FACET', feature.id, label + ': ' + word + ' على الضلع ' + facet + ' خارج حدوده (من '
        + fmt(a) + ' إلى ' + fmt(b) + ' م، وطول الضلع ' + fmt(lengths[facet]) + ' م).'));
  });
  return out;
}

function pieces(room) {
  const rect = rectOf(room);
  if (rect === null) return [null, []];
  const bays = hasShape(room) ? goodBays(room, rect).map(([bay, , geom]) => ccw(bayWorld(rect, bay, geom))) : [];
  return [ccw(core(room, rect)), bays];
}

function clip(subject, poly) {
  let out = subject;
  for (let i = 0; i < poly.length; i++) {
    if (!out.length) break;
    const [ax, az] = poly[i], [bx, bz] = poly[(i + 1) % poly.length];
    const ex = bx - ax, ez = bz - az;
    const src = out;
    out = [];
    for (let j = 0; j < src.length; j++) {
      const p = src[j], q = src[(j + 1) % src.length];
      const sp = ex * (p[1] - az) - ez * (p[0] - ax);
      const sq = ex * (q[1] - az) - ez * (q[0] - ax);
      if (sp >= 0) out.push(p);
      if ((sp >= 0) !== (sq >= 0)) {
        const k = sp / (sp - sq);
        out.push([p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k]);
      }
    }
  }
  return out;
}

function minWidth(poly) {
  if (poly.length < 3) return 0.0;
  let best = null;
  for (let i = 0; i < poly.length; i++) {
    const [ax, az] = poly[i], [bx, bz] = poly[(i + 1) % poly.length];
    const length = Math.hypot(bx - ax, bz - az);
    if (length < 1e-12) continue;
    const far = Math.max(...poly.map(p => Math.abs((bx - ax) * (p[1] - az) - (bz - az) * (p[0] - ax)) / length));
    best = best === null ? far : Math.min(best, far);
  }
  return best || 0.0;
}

export function overlapArea(roomA, roomB) {
  const [coreA, baysA] = pieces(roomA), [coreB, baysB] = pieces(roomB);
  if (coreA === null || coreB === null) return 0.0;
  let total = 0.0;
  for (const p of [coreA, ...baysA]) for (const q of [coreB, ...baysB]) {
    const shared = clip(p, q);
    if (shared.length >= 3) total += Math.abs(signedArea(shared));
  }
  return total;
}

export function bayOverlap(roomA, roomB, tol = OPENING_TOL_M) {
  const [coreA, baysA] = pieces(roomA), [coreB, baysB] = pieces(roomB);
  if (coreA === null || coreB === null || !(baysA.length || baysB.length)) return 0.0;
  let total = 0.0;
  const pairs = [];
  for (const p of baysA) for (const q of [coreB, ...baysB]) pairs.push([p, q]);
  for (const p of baysB) pairs.push([p, coreA]);
  for (const [p, q] of pairs) {
    const shared = clip(p, q);
    if (shared.length >= 3 && minWidth(shared) > tol) total += Math.abs(signedArea(shared));
  }
  return total;
}

// ── the walls and plates in 3D (viewer.js; acs_room_shape, acs_compiler) ──
const TOUCH_M = 0.0025;
const EDGE_NORMAL = {N: [0.0, -1.0], S: [0.0, 1.0], W: [-1.0, 0.0], E: [1.0, 0.0]};
const asIndex = v => (num(v) && v === Math.trunc(v)) ? v : null;

/** The corners whose chamfer leaves the corner solid (acs_room_shape.solid_corners). */
export function solidCorners(room, others = []) {
  const rect = rectOf(room);
  const out = new Set();
  if (rect === null || !hasShape(room)) return out;
  const [x, z, w, d] = rect, sizes = chamferSizes(room);
  for (const ch of items(room, 'chamfers')) {
    const corner = ch.corner;
    if (!(corner in sizes) || sizes[corner] !== ch.size || out.has(corner)) continue;
    if (ch.residual === 'solid') { out.add(corner); continue; }
    if (RESIDUALS.includes(ch.residual)) continue;
    const size = sizes[corner];
    for (const edge of corner) {
      let fixed, lo, hi;
      if (edge === 'N' || edge === 'S') {
        fixed = edge === 'N' ? z : z + d;
        [lo, hi] = corner[1] === 'W' ? [x, x + size] : [x + w - size, x + w];
      } else {
        fixed = edge === 'W' ? x : x + w;
        [lo, hi] = corner[0] === 'N' ? [z, z + size] : [z + d - size, z + d];
      }
      for (const other of others) {
        const r = isObj(other) ? rectOf(other) : (Array.isArray(other) ? other.map(Number) : null);
        if (other === room || r === null) continue;
        const [ox, oz, ow, od] = r;
        let touch, span;
        if (edge === 'N' || edge === 'S') { touch = Math.abs((edge === 'N' ? oz + od : oz) - fixed) <= TOUCH_M; span = [ox, ox + ow]; }
        else { touch = Math.abs((edge === 'W' ? ox + ow : ox) - fixed) <= TOUCH_M; span = [oz, oz + od]; }
        if (touch && Math.min(hi, span[1]) - Math.max(lo, span[0]) > TOUCH_M) out.add(corner);
      }
    }
  }
  return out;
}

const unit = (p, q) => {
  const length = Math.hypot(q[0] - p[0], q[1] - p[1]);
  return length > EPS ? [(q[0] - p[0]) / length, (q[1] - p[1]) / length] : [0.0, 0.0];
};
function jointExt(t, a, b) {
  const phi = Math.atan2(Math.abs(a[0] * b[1] - a[1] * b[0]), a[0] * b[0] + a[1] * b[1]);
  return t / 2.0 * Math.tan((Math.PI - phi) / 2.0);
}
function cutsOf(feature, facet, length, s0 = 0.0, s1 = null, ext0 = 0.0, ext1 = 0.0, before = false, after = false) {
  s1 = s1 === null ? length : s1;
  const k = s1 - s0 > EPS ? length / (s1 - s0) : 0.0;
  const out = [];
  for (const key of OPENING_KEYS) {
    items(feature, key).forEach((op, i) => {
      if (asIndex(has(op, 'facet') ? op.facet : 0) !== facet || !num(op.offset) || !num(op.width) || op.width <= 0) return;
      const a = op.offset - op.width / 2.0, b = op.offset + op.width / 2.0;
      const lo = Math.max(a, s0), hi = Math.min(b, s1);
      if (hi - lo <= EPS) return;
      out.push({key, index: i, u0: (before && a < s0 - EPS) ? -ext0 : (lo - s0) * k,
        u1: (after && b > s1 + EPS) ? length + ext1 : (hi - s0) * k});
    });
  }
  return out;
}

/** The room's walls in 3D as straight runs on their centrelines (acs_room_shape.wall_runs). */
export function wallRuns(room, t) {
  const rect = rectOf(room);
  if (rect === null || !hasShape(room) || !num(t) || t <= 0) return [];
  const joints = {N: [], S: [], E: [], W: []}, features = [];
  items(room, 'bays').forEach((bay, n) => {
    const geom = bayLocal(bay);
    if (geom === null) return;
    const frame = frameOf(rect, bay.edge), along = frame[1], arc = geom.kind === 'semicircle';
    const pts = (arc ? arcLocal(geom) : geom.points).map(([u, v]) => world(frame, u, v));
    const m = pts.length - 1;
    const exts = [jointExt(t, [-along[0], -along[1]], unit(pts[0], pts[1]))];
    for (let j = 1; j < m; j++) exts.push(jointExt(t, unit(pts[j], pts[j - 1]), unit(pts[j], pts[j + 1])));
    exts.push(jointExt(t, unit(pts[m], pts[m - 1]), along));
    joints[bay.edge].push([geom.a, exts[0]], [geom.b, exts[m]]);
    const total = arc ? geom.facets[0].length : 0.0;
    for (let j = 0; j < m; j++) {
      const length = Math.hypot(pts[j + 1][0] - pts[j][0], pts[j + 1][1] - pts[j][1]);
      const cuts = arc ? cutsOf(bay, 0, length, total * j / m, total * (j + 1) / m, exts[j], exts[j + 1], j > 0, j < m - 1)
        : cutsOf(bay, j, length);
      features.push({kind: 'bay', edge: bay.edge, corner: null, feature: n, id: bay.id === undefined ? null : bay.id,
        facet: arc ? 0 : j, piece: arc ? j : 0, p0: pts[j], p1: pts[j + 1], length, u0: 0.0, u1: length,
        ext0: exts[j], ext1: exts[j + 1], cuts});
    }
  });
  const sizes = chamferSizes(room);
  items(room, 'chamfers').forEach((ch, n) => {
    const corner = ch.corner;
    if (!(corner in sizes) || sizes[corner] !== ch.size) return;
    const [start, end] = chamferFacet(rect, corner, sizes[corner]), length = sizes[corner] * SQRT2;
    const ext = jointExt(t, [1.0, 0.0], [-1.0 / SQRT2, 1.0 / SQRT2]);
    for (const edge of corner) {
      const [lo, hi] = legs(room, edge, rect);
      joints[edge].push([START[edge] === corner ? lo : hi, ext]);
    }
    features.push({kind: 'chamfer', edge: null, corner, feature: n, id: ch.id === undefined ? null : ch.id,
      facet: 0, piece: 0, p0: start.slice(), p1: end.slice(), length, u0: 0.0, u1: length, ext0: ext, ext1: ext,
      cuts: cutsOf(ch, 0, length)});
  });
  const out = [], walled = walledEdges(room);
  for (const edge of ['N', 'S', 'E', 'W']) {
    if (!walled.includes(edge)) continue;
    const frame = frameOf(rect, edge);
    const extAt = u => { const hit = joints[edge].find(([v]) => Math.abs(v - u) <= 1e-9); return hit ? hit[1] : 0.0; };
    edgeSpans(room, edge).forEach(([a, b], k) => out.push({kind: 'edge', edge, corner: null, feature: null, id: null,
      facet: null, piece: k, p0: world(frame, a, 0.0), p1: world(frame, b, 0.0), length: b - a, u0: a, u1: b,
      ext0: extAt(a), ext1: extAt(b), cuts: []}));
  }
  return out.concat(features);
}

/** The solid filling of each chamfer whose corner is in ``solid`` (acs_room_shape.corner_infills). */
export function cornerInfills(room, t, solid = null) {
  const rect = rectOf(room);
  if (rect === null || !hasShape(room) || !num(t) || t <= 0) return [];
  if (solid === null) solid = new Set(items(room, 'chamfers').filter(ch => ch.residual === 'solid').map(ch => ch.corner));
  const half = t / 2.0, sizes = chamferSizes(room), out = [];
  for (const ch of items(room, 'chamfers')) {
    const corner = ch.corner;
    if (!(corner in sizes) || sizes[corner] !== ch.size || !solid.has(corner)) continue;
    const [start, end] = chamferFacet(rect, corner, sizes[corner]);
    const n1 = EDGE_NORMAL[corner[0]], n2 = EDGE_NORMAL[corner[1]];
    const cx = rect[0] + CORNER_POINT[corner][0] * rect[2], cz = rect[1] + CORNER_POINT[corner][1] * rect[3];
    const pts = [start.slice(), [start[0] + n1[0] * half, start[1] + n1[1] * half],
      [cx + (n1[0] + n2[0]) * half, cz + (n1[1] + n2[1]) * half], [end[0] + n2[0] * half, end[1] + n2[1] * half], end.slice()];
    out.push({corner, id: ch.id === undefined ? null : ch.id, points: ccw(pts)});
  }
  return out;
}

/** A plate's departures from the room's rect, its edge ``g`` outside the centrelines
 * (acs_room_shape.plate_pieces): {holes, bays, corners}. */
export function platePieces(room, g, cut = null) {
  const rect = rectOf(room), out = {holes: [], bays: [], corners: []};
  if (rect === null || !hasShape(room) || !num(g)) return out;
  items(room, 'bays').forEach((bay, n) => {
    const geom = bayLocal(bay);
    if (geom === null) return;
    const frame = frameOf(rect, bay.edge);
    const local = geom.kind === 'semicircle' ? arcLocal(geom) : geom.points;
    const lines = [];
    for (let j = 0; j + 1 < local.length; j++) {
      const [u0, v0] = local[j], [u1, v1] = local[j + 1], length = Math.hypot(u1 - u0, v1 - v0);
      const normal = [-(v1 - v0) / length, (u1 - u0) / length];
      lines.push([normal, normal[0] * u0 + normal[1] * v0 + g]);
    }
    const base = [[0.0, 1.0], g];
    const pts = [lineMeet(base[0], base[1], lines[0][0], lines[0][1])];
    for (let j = 1; j < lines.length; j++) pts.push(lineMeet(lines[j - 1][0], lines[j - 1][1], lines[j][0], lines[j][1]));
    pts.push(lineMeet(lines[lines.length - 1][0], lines[lines.length - 1][1], base[0], base[1]));
    if (pts.some(p => p === null)) return;
    for (let j = 0; j < lines.length; j++)
      if ((pts[j + 1][0] - pts[j][0]) * (local[j + 1][0] - local[j][0])
          + (pts[j + 1][1] - pts[j][1]) * (local[j + 1][1] - local[j][1]) <= EPS) return;
    const across = (bay.edge === 'N' || bay.edge === 'S') ? rect[3] : rect[2];
    out.bays.push({feature: n, id: bay.id === undefined ? null : bay.id, points: ccw(pts.map(([u, v]) => world(frame, u, v))),
      inside: world(frame, geom.m, -Math.min(0.25, across / 2.0)), outside: world(frame, geom.m, geom.h / 2.0)});
  });
  const sizes = chamferSizes(room);
  items(room, 'chamfers').forEach((ch, n) => {
    const corner = ch.corner;
    if (!(corner in sizes) || sizes[corner] !== ch.size || (cut !== null && !cut.has(corner))) return;
    const reach = sizes[corner] - g * SQRT2 + g;
    if (reach <= -g + EPS) return;
    const sx = corner[1] === 'W' ? 1.0 : -1.0, sz = corner[0] === 'N' ? 1.0 : -1.0;
    const cx = rect[0] + CORNER_POINT[corner][0] * rect[2], cz = rect[1] + CORNER_POINT[corner][1] * rect[3];
    const at = (a, b) => [cx + sx * a, cz + sz * b];
    const p = at(-g, -g), q = at(reach, reach);
    out.holes.push([Math.min(p[0], q[0]), Math.min(p[1], q[1]), Math.abs(q[0] - p[0]), Math.abs(q[1] - p[1])]);
    out.corners.push({feature: n, id: ch.id === undefined ? null : ch.id, corner,
      points: ccw([at(reach, -g), at(reach, reach), at(-g, reach)])});
  });
  return out;
}

/** True when the point (x, z) lies inside the room's outline (acs_room_shape.covers). */
export function covers(room, x, z) {
  const poly = footprint(room);
  if (!poly || !poly.length) return false;
  let inside = false;
  for (let i = 0; i < poly.length; i++) {
    const [x0, z0] = poly[i], [x1, z1] = poly[(i - 1 + poly.length) % poly.length];
    if ((z0 > z) !== (z1 > z) && x < x0 + (z - z0) * (x1 - x0) / (z1 - z0)) inside = !inside;
  }
  return inside;
}
