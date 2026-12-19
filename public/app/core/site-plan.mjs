// The plot's site, as a design gives it, read into what is drawn on it: the boundary wall in
// pieces between its gates, the surfaces (yards, paths, parking, lawns, planters, decks), the
// pools, and the illustrative trees, shrubs and cars. Plain data, no THREE: the visitor's 3D
// (render/site-band.mjs) and the floor plan (ui/guest-floor-plan.mjs) draw the same reading.
// Nothing is invented: a feature is drawn where the site places it, the wall only when the site
// states one (site.boundary_wall). Plan coordinates: x grows east, z grows south.

export const PIER_EVERY_M = 4;
const num = v => typeof v === 'number' && Number.isFinite(v);
const rectOf = f => Array.isArray(f?.rect) && f.rect.length === 4 && f.rect.every(num) && f.rect[2] > 0 && f.rect[3] > 0 ? f.rect : null;
// The kinds the band draws, by the words a design uses for them.
const KIND = [
  ['pool', /pool|مسبح/i], ['deck', /deck|terrace|patio|سطح خشبي|جلسة/i], ['parking', /parking|car_?park|موقف/i],
  ['gate', /gate|بوابة/i], ['garden', /garden|lawn|green|حديقة|عشب/i], ['planter', /planter|tree|حوض|تشجير/i],
  ['porch', /porch|مصطبة/i], ['yard', /courtyard|yard|فناء|حوش/i], ['paving', /paving|path|walk|ممر|ممشى|بلاط/i],
];
export function siteKind(feature) {
  for (const value of [feature?.kind, feature?.role, feature?.name]) {
    for (const [kind, re] of KIND) if (re.test(String(value || ''))) return kind;
  }
  return null;
}
const inside = ([x, z], [rx, rz, rw, rd]) => x > rx && x < rx + rw && z > rz && z < rz + rd;

/** The floor template of the storey at grade: the level whose elevation is nearest 0. */
export function gradeTemplate(building) {
  const levels = (Array.isArray(building?.levels) ? building.levels : []).filter(l => l && typeof l.template === 'string' && l.kind !== 'roof');
  return levels.slice().sort((a, b) => Math.abs(Number(a.elevation) || 0) - Math.abs(Number(b.elevation) || 0))[0]?.template || 'level_0';
}

/** The rects of the storey at grade (the level whose elevation is nearest 0): a site feature whose
 *  middle lies in one of its rooms (a pool in a court) sits on that room's floor. */
export function groundRooms(building) {
  const rooms = building?.floors?.[gradeTemplate(building)]?.rooms;
  return (Array.isArray(rooms) ? rooms : []).map(r => Array.isArray(r?.rect) ? r.rect.slice(0, 4).map(Number) : null)
    .filter(r => r && r.every(Number.isFinite) && r[2] > 0 && r[3] > 0);
}

/** What the band draws for a site: plain data, no THREE. rooms: the lowest storey's room
 *  rects (a feature whose middle lies in a room sits on that room's floor, not the ground). */
export function siteBandLayout(site, rooms = []) {
  const w = Number(site?.w), d = Number(site?.d);
  const plot = num(w) && num(d) && w > 0 && d > 0 ? [0, 0, w, d] : null;
  const features = Array.isArray(site?.features) ? site.features : [];
  const out = {plot, wall: [], piers: [], gates: [], surfaces: [], pools: [], trees: [], shrubs: [], cars: [], lines: [], drawn: {}, skipped: []};
  if (!plot) return out;
  const height=site.boundary_wall_h;
  if(num(height)&&height>0&&height<=6&&site.boundary_wall!==false)out.wallHeight=height;
  const roomRects = rooms.filter(r => Array.isArray(r) && r.length === 4 && r.every(num));
  const onFloor = r => roomRects.some(room => inside([r[0] + r[2] / 2, r[1] + r[3] / 2], room));
  const count = kind => { out.drawn[kind] = (out.drawn[kind] || 0) + 1; };
  // The plot's own ground inside the wall, under every other surface.
  if (site.boundary_wall === true || out.wallHeight) out.surfaces.push({kind: 'plot', rect: plot.slice(), top: .015, floor: false});
  const order = ['yard', 'paving', 'parking', 'garden', 'porch', 'planter', 'deck', 'pool', 'gate'];
  // The designer also records perimeter openings by side and absolute span
  // (or centre plus width). Match acs_designer_draw._gate_span without
  // changing any saved feature or treating a path as a gate.
  const gateRect = f => {
    const side=String(f.edge||'').toUpperCase().slice(0,1);
    if(!/^[NSEW]$/.test(side)) return null;
    const horizontal=side==='N'||side==='S', limit=horizontal?w:d;
    const center=[f.x,f.z,f.offset].find(num), width=[f.width,f.width_m].find(num);
    let a,b;
    if(Array.isArray(f.span)&&f.span.length===2&&f.span.every(num)){
      a=Math.min(...f.span); b=Math.max(...f.span);
    }else if(num(center)&&num(width)&&width>0){
      a=center-width/2; b=center+width/2;
    }else return null;
    if(a<0||b>limit+.001||b-a<.1)return null;
    return horizontal?[a,side==='N'?0:d-.2,b-a,.2]:[side==='W'?0:w-.2,a,.2,b-a];
  };
  const items = features.filter(f=>f?.kind!=='boundary_wall').map(f => {
    const kind=siteKind(f);
    return {f,kind,rect:rectOf(f)||(kind==='gate'?gateRect(f):null)};
  })
    .filter(it => { if (!it.kind || !it.rect) { out.skipped.push(String(it.f?.id || it.f?.name || '?')); return false; } return true; })
    .sort((a, b) => order.indexOf(a.kind) - order.indexOf(b.kind));
  const gates = items.filter(it => it.kind === 'gate').map(it => it.rect);
  let seed = 7;
  const rand = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  for (const {f, kind, rect} of items) {
    const [x, z, rw, rd] = rect, floor = onFloor(rect);
    count(kind);
    if (kind === 'gate') {
      out.gates.push({id:f.id||null,name:f.name||null,rect:rect.slice(),
        ...(!rectOf(f)&&(site.boundary_wall===true||out.wallHeight)?{side:String(f.edge).toUpperCase()[0]}:{})});continue;
    }
    if (kind === 'pool') {
      out.pools.push({id: f.id || null, name: f.name || null, rect: rect.slice(), floor, coping: .3});
      continue;
    }
    if (kind === 'deck') { out.surfaces.push({kind: 'wood', id: f.id || null, name: f.name || null, rect: rect.slice(), top: num(f.h) && f.h > 0 && f.h <= 1.2 ? f.h : .06, floor}); continue; }
    if (kind === 'porch') { out.surfaces.push({kind: 'porch', rect: rect.slice(), top: .12, floor}); continue; }
    if (kind === 'yard') { out.surfaces.push({kind: 'yard', rect: rect.slice(), top: .025, floor}); continue; }
    if (kind === 'paving') { out.surfaces.push({kind: 'paving', rect: rect.slice(), top: .035, floor}); continue; }
    if (kind === 'parking') {
      // Saved site surveys may supply the stall rectangles rather than a count.
      const bays = Array.isArray(f.stalls) && f.stalls.length && f.stalls.length <= 12 &&
        f.stalls.every(r => rectOf({rect: r}) && r[0] >= x && r[1] >= z && r[0]+r[2] <= x+rw+.001 && r[1]+r[3] <= z+rd+.001) ? f.stalls : null;
      // A designer may supply a single measured stall as bays:1. Dividing
      // its 5.5 m depth by 2.5 produced two half spaces and no visible car.
      const count = Number.isInteger(f.bays) && f.bays > 0 ? f.bays : 0;
      const stalls = bays?.length || Math.max(1, Math.min(12, Math.round(count || Number(f.stalls) || Math.floor(Math.max(rw, rd) / 2.5) || 1)));
      out.surfaces.push({kind: 'parking', id: f.id || null, name: f.name || null, rect: rect.slice(), top: .04, floor, stalls});
      // Cars face the nearest gate: one in a wall running east-west (wider than deep) means cars
      // parked north-south, side by side along x; with no gate, along the longer side.
      const gate = gates.map(g => ({g, far: Math.hypot(g[0] + g[2] / 2 - x - rw / 2, g[1] + g[3] / 2 - z - rd / 2)})).sort((a, b) => a.far - b.far)[0]?.g;
      const preferred = gate ? gate[2] >= gate[3] : rw >= rd;
      // A distant pedestrian gate may be perpendicular to the vehicle bays.
      const fits = across => (across ? rd : rw) >= 3.4 && (across ? rw : rd) / stalls >= 1.6;
      const across = bays ? bays[0][3] >= bays[0][2] : fits(preferred) || !fits(!preferred) ? preferred : !preferred;
      const span = (across ? rw : rd) / stalls;
      for (let i = 0; i <= stalls; i++) {
        const u = (across ? x : z) + i * span;
        out.lines.push(across ? [u - .05, z + .2, .1, rd - .4] : [x + .2, u - .05, rw - .4, .1]);
      }
      for (let i = 0; i < stalls; i++) {
        const [bx, bz, bw, bd] = bays?.[i] || (across ? [x+i*span, z, span, rd] : [x, z+i*span, rw, span]);
        const alongZ = bays ? bd >= bw : across;
        const len = Math.min(4.5, (alongZ ? bd : bw) - .4), wide = Math.min(1.85, (alongZ ? bw : bd) - .2);
        if (len < 3 || wide < 1.4) continue;
        out.cars.push({x: bx + bw / 2, z: bz + bd / 2, along: alongZ ? 'z' : 'x', len, wide, tone: i % 2 ? 'car_dark' : 'car_white'});
      }
      continue;
    }
    if (kind === 'garden') {
      out.surfaces.push({kind: 'lawn', id: f.id || null, name: f.name || null, rect: rect.slice(), top: .05, floor});
      // a palm every ~4.5 m along the garden's long middle line, a shrub between
      const long = Math.max(rw, rd), n = Math.max(1, Math.floor(long / 4.5));
      for (let i = 0; i < n; i++) {
        const t = (i + .5) / n, px = rw >= rd ? x + rw * t : x + rw / 2, pz = rw >= rd ? z + rd / 2 : z + rd * t;
        out.trees.push({x: px, z: pz, h: 4.6 + rand() * 1.4, crown: 1.5 + rand() * .4, palm: true});
        if (i + 1 < n) out.shrubs.push({x: rw >= rd ? x + rw * (i + 1) / n : px, z: rw >= rd ? pz : z + rd * (i + 1) / n, r: .55});
      }
      continue;
    }
    if (kind === 'planter') {
      out.surfaces.push({kind: 'planter', rect: rect.slice(), top: .35, floor});
      const long = Math.max(rw, rd), short = Math.min(rw, rd);
      if (short >= 2.5) {   // a wide bed: a tree in its middle, shrubs round it
        out.trees.push({x: x + rw / 2, z: z + rd / 2, h: 3.6, crown: 1.4, palm: false});
        for (const [a, b] of [[.2, .2], [.8, .2], [.2, .8], [.8, .8]]) out.shrubs.push({x: x + rw * a, z: z + rd * b, r: .4});
      } else {
        const n = Math.max(1, Math.floor(long / 2.2));
        for (let i = 0; i < n; i++) {
          const t = (i + .5) / n, px = rw >= rd ? x + rw * t : x + rw / 2, pz = rw >= rd ? z + rd / 2 : z + rd * t;
          if (long >= 8 && i % 2 === 0) out.trees.push({x: px, z: pz, h: 3.2 + rand() * .8, crown: Math.min(1.1, short * .9 + .3), palm: false});
          else out.shrubs.push({x: px, z: pz, r: Math.min(.45, short / 2 - .05)});
        }
      }
    }
  }
  // The boundary wall along the four plot edges, open where a gate stands on an edge.
  if (site.boundary_wall === true || out.wallHeight) {
    const edges = [
      {side: 'N', axis: 'x', fixed: 0, from: 0, to: w}, {side: 'S', axis: 'x', fixed: d, from: 0, to: w},
      {side: 'W', axis: 'z', fixed: 0, from: 0, to: d}, {side: 'E', axis: 'z', fixed: w, from: 0, to: d},
    ];
    // A gate stands on the edge its outer face touches (within 0.35 m); one inside the plot is left to the plan.
    for (const g of out.gates) {
      const [gx, gz, gw, gd] = g.rect;
      const e = edges.find(e => e.side===g.side) || edges.find(e => e.axis === 'x' ? Math.abs((e.side === 'N' ? gz : gz + gd) - e.fixed) <= .35 : Math.abs((e.side === 'W' ? gx : gx + gw) - e.fixed) <= .35);
      if (e) Object.assign(g, {side: e.side, axis: e.axis, fixed: e.fixed, a: e.axis === 'x' ? gx : gz, b: e.axis === 'x' ? gx + gw : gz + gd});
    }
    for (const e of edges) {
      let at = e.from;
      const piece = (a, b) => { if (b - a > .05) out.wall.push({side: e.side, axis: e.axis, fixed: e.fixed, a, b}); };
      for (const g of out.gates.filter(g => g.side === e.side).sort((p, q) => p.a - q.a)) { piece(at, Math.max(at, g.a)); at = Math.max(at, g.b); }
      piece(at, e.to);
    }
    for (const seg of out.wall) {
      const n = Math.max(1, Math.round((seg.b - seg.a) / PIER_EVERY_M));
      for (let i = 0; i <= n; i++) out.piers.push({side: seg.side, axis: seg.axis, fixed: seg.fixed, at: seg.a + (seg.b - seg.a) * i / n});
    }
  }
  return out;
}

/** How many of each thing a layout draws (the 3D band's counts and the plan's). */
export function siteCounts(layout) {
  return {wall: layout.wall.length, gates: layout.gates.filter(g => g.side).length, pools: layout.pools.length, cars: layout.cars.length,
    trees: layout.trees.length, shrubs: layout.shrubs.length, surfaces: layout.surfaces.length, stalls: Math.max(0, layout.lines.length - (layout.drawn.parking || 0))};
}

/** One plain sentence on what the site drawing shows, for the 3D and the plan alike. */
export function siteNote(counts) {
  if (!counts || !(counts.wall || counts.pools || counts.cars || counts.trees || counts.surfaces)) return '';
  return 'الموقع كما يضعه التصميم: ' + [counts.wall ? 'السور وبواباته' : '', counts.pools ? 'المسبح' : '', counts.cars ? 'المواقف' : '', counts.surfaces ? 'الأحواش والممرات والحدائق' : '']
    .filter(Boolean).join(' و') + '. السيارات والأشجار للتوضيح فقط، ولا تدخل في الحسابات ولا في التصدير.';
}
