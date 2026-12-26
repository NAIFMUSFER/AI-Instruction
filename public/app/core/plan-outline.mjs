/* The shape a plan file draws for one room, as rooms this studio can draw.
   Audit 2026-12-25: an opened DXF drew every outline as the rectangle around it, so an
   L-shaped hall covered the rooms in its elbow, a room with a round end lost it, and all of
   them were still called true size.

   A room here is a rectangle with cut corners and bays (core/room-shape.mjs). An outline is
   read into that where it fits: a 45° cut is a chamfer, an arc or a three-sided window on a
   straight wall is a bay, and a room of several rectangles becomes that many pieces, open to
   one another. What does not fit (a slanted or a free curved wall) is drawn as the largest
   rectangle inside the outline, never over a neighbour, and is reported so the page says it.

   Coordinates are the caller's plan metres: x to the east, z to the south. An outline is a
   list of corners {p: [x, z], mid: [x, z] | null}; `mid` is the middle of the arc from this
   corner to the next. No browser. */
import { DEFAULT_WALL_T, checkRoom } from './room-shape.mjs';

const TOL = 0.03;            // m: two lines closer than this are one line
const JOG = 0.3;             // m: a step in a wall smaller than this is a column's face
const MAX_PIECES = 6;
const r3 = (v) => Math.round(v * 1000) / 1000;
const len = (a, b) => Math.hypot(b[0] - a[0], b[1] - a[1]);

/* The circle through an arc's ends and its middle, as points along the arc (ends left out). */
export function arcPoints(a, mid, b, n = 16) {
  const [ax, ay] = a, [bx, by] = mid, [cx, cy] = b;
  const d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by));
  if (Math.abs(d) < 1e-12) return [];
  const sq = (x, y) => x * x + y * y;
  const ux = (sq(ax, ay) * (by - cy) + sq(bx, by) * (cy - ay) + sq(cx, cy) * (ay - by)) / d;
  const uy = (sq(ax, ay) * (cx - bx) + sq(bx, by) * (ax - cx) + sq(cx, cy) * (bx - ax)) / d;
  const at = ([x, y]) => Math.atan2(y - uy, x - ux), r = Math.hypot(ax - ux, ay - uy);
  const turn = (from, to) => (((to - from) % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI);
  const a0 = at(a), ccw = turn(a0, at(b)), sweep = turn(a0, at(mid)) <= ccw ? ccw : ccw - 2 * Math.PI;
  return Array.from({ length: n - 1 }, (_, i) => {
    const t = a0 + sweep * (i + 1) / n;
    return [ux + r * Math.cos(t), uy + r * Math.sin(t)];
  });
}
/* The outline as a plain polygon. */
export function outlinePoints(corners) {
  return corners.flatMap((c, i) => (c.mid ? [c.p, ...arcPoints(c.p, c.mid, corners[(i + 1) % corners.length].p)] : [c.p]));
}
export function polygonArea(pts) {
  let sum = 0;
  for (let i = 0; i < pts.length; i++) { const [x0, y0] = pts[i], [x1, y1] = pts[(i + 1) % pts.length]; sum += x0 * y1 - x1 * y0; }
  return sum / 2;
}
export function insidePolygon(pts, [x, y]) {
  let within = false;
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
    const [xi, yi] = pts[i], [xj, yj] = pts[j];
    if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) within = !within;
  }
  return within;
}
/* The angle most of the walls are turned by from the axes, in degrees (-45, 45]; 0 when the
   drawing is straight or no angle leads. */
export function turnOf(polygons) {
  const bins = new Map(); let total = 0;
  for (const pts of polygons) pts.forEach((a, i) => {
    const b = pts[(i + 1) % pts.length], l = len(a, b);
    if (l < 1e-9) return;
    let deg = Math.atan2(b[1] - a[1], b[0] - a[0]) * 180 / Math.PI % 90;
    if (deg > 45) deg -= 90; else if (deg <= -45) deg += 90;
    const key = Math.round(deg * 4) / 4, bin = bins.get(key) || { l: 0, sum: 0 };
    bin.l += l; bin.sum += deg * l; bins.set(key, bin); total += l;
  });
  const best = [...bins.values()].sort((p, q) => q.l - p.l)[0];
  if (!best || best.l < 0.6 * total) return 0;
  const deg = best.sum / best.l;
  return Math.abs(deg) < 0.2 ? 0 : deg;
}

/* ---- the outline without what a wall line does not need ---- */
const flat = (a, b) => (Math.abs(a[1] - b[1]) <= TOL ? 'x' : Math.abs(a[0] - b[0]) <= TOL ? 'z' : null);
function clean(corners) {
  let v = corners.filter((c, i) => len(c.p, corners[(i + 1) % corners.length].p) > 1e-3 || c.mid);
  for (let changed = true; changed && v.length > 3;) {
    changed = false;
    for (let i = 0; i < v.length; i++) {
      const a = v[(i + v.length - 1) % v.length], b = v[i], c = v[(i + 1) % v.length];
      if (a.mid || b.mid) continue;
      const base = len(a.p, c.p);
      const off = base < 1e-9 ? 0 : Math.abs((c.p[0] - a.p[0]) * (a.p[1] - b.p[1]) - (a.p[0] - b.p[0]) * (c.p[1] - a.p[1])) / base;
      const on = (b.p[0] - a.p[0]) * (c.p[0] - b.p[0]) + (b.p[1] - a.p[1]) * (c.p[1] - b.p[1]) > 0;
      if (off <= 0.01 && on) { v.splice(i, 1); changed = true; break; }
    }
  }
  return v;
}
/* Steps smaller than a column are drawn straight, on the longer of the two lines. */
function straighten(points) {
  let jogs = false;
  const axis = (k) => {
    const weight = new Map();
    points.forEach((a, i) => {
      const b = points[(i + 1) % points.length], l = flat(a, b) === (k ? 'x' : 'z') ? len(a, b) : 0;
      for (const p of [a, b]) weight.set(p[k], (weight.get(p[k]) || 0) + l / 2);
    });
    const lines = [...weight].sort((p, q) => p[0] - q[0]), groups = [];
    for (const line of lines) {
      const last = groups.at(-1);
      if (last && line[0] - last[0][0] < JOG) last.push(line); else groups.push([line]);
    }
    const to = new Map();
    for (const g of groups) {
      const lead = g.reduce((p, q) => (q[1] > p[1] ? q : p))[0];
      for (const [at] of g) { if (Math.abs(at - lead) > TOL) jogs = true; to.set(at, lead); }
    }
    return to;
  };
  const X = axis(0), Z = axis(1);
  return { points: points.map(([x, z]) => [X.get(x), Z.get(z)]), jogs };
}

/* The largest rectangle of `free` cells between the grid lines xs and zs. */
function largest(xs, zs, free) {
  let best = null;
  const height = new Array(xs.length - 1).fill(0);
  for (let j = 0; j + 1 < zs.length; j++) {
    for (let i = 0; i + 1 < xs.length; i++) height[i] = free[j][i] ? height[i] + 1 : 0;
    for (let i = 0; i + 1 < xs.length; i++) {
      let h = Infinity;
      for (let k = i; k + 1 < xs.length && height[k]; k++) {
        h = Math.min(h, height[k]);
        const rect = [xs[i], zs[j + 1 - h], xs[k + 1] - xs[i], zs[j + 1] - zs[j + 1 - h]], size = rect[2] * rect[3];
        if (!best || size > best.size + 1e-9) best = { rect, size, i, k, j0: j + 1 - h, j1: j };
      }
    }
  }
  return best;
}
const uniq = (list) => [...new Set(list.map((v) => Math.round(v * 1e4) / 1e4))].sort((a, b) => a - b);
const freeCells = (xs, zs, inside) => zs.slice(1).map((z1, j) => xs.slice(1).map((x1, i) => inside(xs[i], zs[j], x1, z1)));

const EDGE_OF = { N: ([x, z, w]) => ['x', z, x, x + w], S: ([x, z, w, d]) => ['x', z + d, x, x + w],
  W: ([x, z, , d]) => ['z', x, z, z + d], E: ([x, z, w, d]) => ['z', x + w, z, z + d] };

/* The outline as pieces {rect, chamfers?, bays?} and what was lost: rough is null, or
   'slant' (walls at an angle), 'curve' (round walls); `jogs` when a column's step was
   straightened; `round` when a round corner is drawn as a cut one, or a round end a wall's
   thickness narrower. */
export function roomShape(corners) {
  let v = clean(corners.map((c) => ({ p: [...c.p], mid: c.mid ? [...c.mid] : null })));
  const whole = outlinePoints(v), sign = Math.sign(polygonArea(whole)) || 1;
  const outward = (a, b, q) => ((b[0] - a[0]) * (q[1] - a[1]) - (b[1] - a[1]) * (q[0] - a[0])) * sign < 0;
  const next = (i, k = 1) => v[(i + k + v.length * 2) % v.length];
  const bays = [], cuts = [];
  let rough = null, round = false;
  if (v.length < 4 || v.every((c) => c.mid)) rough = 'curve';
  // Arcs: a bay on a straight wall, or a round corner; the wall runs on along its chord.
  for (let i = 0; i < v.length; i++) {
    const { p: a, mid } = v[i], b = next(i).p;
    if (!mid) continue;
    v[i].mid = null;
    const width = len(a, b), depth = len([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], mid), along = flat(a, b);
    if (depth <= 0.05) continue;
    if (!along) { v[i].round = true; continue; }
    if (outward(a, b, mid) && depth <= width / 2 + 0.02 && width >= 0.6)
      bays.push({ line: along, at: along === 'x' ? a[1] : a[0], from: Math.min(a[along === 'x' ? 0 : 1], b[along === 'x' ? 0 : 1]),
        width, depth: Math.min(depth, width / 2), kind: 'semicircle', out: along === 'x' ? Math.sign(mid[1] - a[1]) : Math.sign(mid[0] - a[0]) });
    else rough = 'curve';
  }
  v = clean(v);
  // A three-sided window: out, along, and back to the same wall.
  for (let i = 0; i < v.length && v.length > 6; i++) {
    const [a, b, c, d] = [0, 1, 2, 3].map((k) => next(i, k).p), along = flat(b, c);
    if (!along || flat(a, b) || flat(c, d) || flat(a, d) !== along) continue;
    const u = along === 'x' ? 0 : 1, leg0 = Math.abs(b[u] - a[u]), leg1 = Math.abs(d[u] - c[u]);
    const depth = Math.abs(b[1 - u] - a[1 - u]), width = Math.abs(d[u] - a[u]);
    if (!outward(a, d, b) || Math.abs(leg0 - leg1) > 0.05 || depth < 0.1) continue;
    bays.push({ line: along, at: a[1 - u], from: Math.min(a[u], d[u]), width, depth, kind: 'polygon3',
      angle_deg: r3(Math.atan2(depth, (leg0 + leg1) / 2) * 180 / Math.PI), out: Math.sign(b[1 - u] - a[1 - u]) });
    const gone = [next(i, 1), next(i, 2)]; v = v.filter((k) => !gone.includes(k)); i = -1;
  }
  // A corner cut between two walls: the walls run on to where they would meet.
  for (let i = 0; i < v.length && v.length > 4; i++) {
    const p = next(i, -1), a = v[i], b = next(i), n = next(i, 2);
    if (flat(a.p, b.p)) continue;
    const before = flat(p.p, a.p), after = flat(b.p, n.p);
    if (!before || !after || before === after) continue;
    const q = before === 'x' ? [b.p[0], a.p[1]] : [a.p[0], b.p[1]], one = len(a.p, q), two = len(q, b.p);
    if (!outward(a.p, b.p, q) || Math.abs(one - two) > 0.05) continue;
    cuts.push({ at: q, size: (one + two) / 2 }); round = round || !!a.round;
    v = v.filter((c) => c !== b); a.p = q; a.round = false; i = -1;
  }
  v = clean(v);
  let pts = v.map((c) => c.p), jogs = false, pieces = [];
  const slanted = v.some((c, i) => !flat(c.p, next(i).p));
  if (slanted) rough = v.some((c) => c.round) ? 'curve' : rough || 'slant';
  if (!slanted && !rough) {
    ({ points: pts, jogs } = straighten(pts));
    const xs = uniq(pts.map((p) => p[0])), zs = uniq(pts.map((p) => p[1]));
    const free = freeCells(xs, zs, (x0, z0, x1, z1) => insidePolygon(pts, [(x0 + x1) / 2, (z0 + z1) / 2]));
    for (let hit; pieces.length <= MAX_PIECES && (hit = largest(xs, zs, free));) {
      pieces.push({ rect: hit.rect });
      for (let j = hit.j0; j <= hit.j1; j++) for (let i = hit.i; i <= hit.k; i++) free[j][i] = false;
    }
  }
  if (!pieces.length || pieces.length > MAX_PIECES) {
    rough = rough || 'slant';
    const pick = (k) => { const at = whole.map((p) => p[k]), lo = Math.min(...at), hi = Math.max(...at);
      return uniq([...at, ...Array.from({ length: 25 }, (_, i) => lo + (hi - lo) * i / 24)]); };
    const xs = pick(0), zs = pick(1), e = 1e-3;
    const free = freeCells(xs, zs, (x0, z0, x1, z1) => [[x0 + e, z0 + e], [x1 - e, z0 + e], [x0 + e, z1 - e], [x1 - e, z1 - e], [(x0 + x1) / 2, (z0 + z1) / 2]]
      .every((q) => insidePolygon(whole, q)));
    const hit = largest(xs, zs, free);
    if (!hit) return null;
    return { pieces: [{ rect: hit.rect.map(r3) }], rough, jogs: false, round: false };
  }
  const near = (a, b) => Math.abs(a - b) <= JOG;
  for (const cut of cuts) {
    const home = pieces.map((piece) => {
      const [x, z, w, d] = piece.rect, ns = near(cut.at[1], z) ? 'N' : near(cut.at[1], z + d) ? 'S' : '', we = near(cut.at[0], x) ? 'W' : near(cut.at[0], x + w) ? 'E' : '';
      return ns && we ? { piece, corner: ns + we } : null;
    }).find(Boolean);
    if (home) (home.piece.chamfers = home.piece.chamfers || []).push({ corner: home.corner, size: r3(cut.size), residual: 'outside' });
    else rough = rough || 'slant';
  }
  for (const bay of bays) {
    const home = pieces.flatMap((piece) => Object.entries(EDGE_OF).map(([edge, of]) => ({ piece, edge, line: of(piece.rect) })))
      .find(({ edge, line: [axis, at, from, to] }) => axis === bay.line && near(at, bay.at) && (['S', 'E'].includes(edge) ? 1 : -1) === bay.out
        && bay.from >= from - TOL && bay.from + bay.width <= to + TOL);
    if (!home) { rough = rough || 'curve'; continue; }
    // A mouth leaves a wall's thickness at each end of its side: a room whose whole end is
    // round is drawn that much narrower there.
    const [, , from, to] = home.line, lo = Math.max(bay.from, from + DEFAULT_WALL_T), hi = Math.min(bay.from + bay.width, to - DEFAULT_WALL_T);
    if (hi - lo < bay.width - 1e-6) round = true;
    (home.piece.bays = home.piece.bays || []).push({ edge: home.edge, kind: bay.kind, offset: r3((lo + hi) / 2 - from),
      width: r3(hi - lo), depth: r3(bay.kind === 'semicircle' ? Math.min(bay.depth, (hi - lo) / 2) : bay.depth), ...(bay.angle_deg ? { angle_deg: bay.angle_deg } : {}) });
  }
  pieces.forEach((piece, i) => {
    piece.rect = piece.rect.map(r3);
    for (const [key, name] of [['chamfers', 'c'], ['bays', 'b']]) (piece[key] || []).forEach((f, k) => { f.id = name + (i + 1) + '_' + (k + 1); });
    if ((piece.chamfers || piece.bays) && checkRoom({ id: 'r', ...piece }).length) { delete piece.chamfers; delete piece.bays; rough = rough || 'curve'; }
  });
  return { pieces, rough, jogs, round };
}

/* The pieces of one room are open to one another: a side the next piece covers whole has no
   wall, and a longer one has an opening from floor to ceiling where they meet. */
export function openPieces(rooms, height) {
  const FACING = { N: 'S', S: 'N', W: 'E', E: 'W' };
  for (const a of rooms) for (const b of rooms) {
    if (a === b) continue;
    for (const edge of Object.keys(FACING)) {
      const [, at, from, to] = EDGE_OF[edge](a.rect), [, other, f2, t2] = EDGE_OF[FACING[edge]](b.rect);
      const lo = Math.max(from, f2), hi = Math.min(to, t2);
      if (Math.abs(at - other) > TOL || hi - lo < TOL) continue;
      if (hi - lo >= to - from - TOL) a.walls = (a.walls || Object.keys(FACING)).filter((e) => e !== edge);
      else a.doors.push({ edge, offset: r3((lo + hi) / 2 - from), width: r3(hi - lo), height, type: 'opening' });
    }
  }
  return rooms;
}
