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
const NON_SURFACE=/canopy|pergola|awning|screen|barrier|seating|مظلة|حاجز|حاجب|جلسة|fountain|tank|cistern|نافور|نوافير|خزان/i;
const KIND = [
  ['deck', /deck|terrace|patio|(?:^|[^م])سطح|تراس/i], ['parking', /parking|car_?park|موقف|مواقف/i],
  ['gate', /gate|بوابة/i], ['paving', /paving|path|walk|pedestrian|driveway|drop[ _-]?off|playground|ممر|ممشى|بلاط/i],
  ['garden', /garden|lawn|green|landscape|grass|planting|حديق|عشب|زرع/i], ['pool', /pool|مسبح/i],
  ['planter', /planter|tree|حوض|تشجير/i], ['porch', /porch|مصطبة/i], ['yard', /courtyard|yard|truck_court|فناء|حوش/i],
];
function bandKind(feature,fallback) {
  // The model can put a canopy or a seating zone over a separate deck. It
  // cannot be another lawn, deck or basin just because of its caption.
  const tag=[feature?.kind,feature?.type,feature?.role,feature?.name,feature?.id,feature?.use]
    .filter(v=>typeof v==='string').join(' ').replace(/[أإآٱ]/g,'ا').replaceAll('ـ','');
  const vehicle=/park|carport|garage|stall|موقف|مواقف|كراج|جراج/i.test(tag);
  const excluded=/شاحن|truck|lorry|رافع|forklift|charg|شحن|انتظار|aisle|drive|lane/i.test(tag);
  const measured=vehicle&&!excluded&&(Array.isArray(feature?.stalls)&&feature.stalls.length||feature?.bays===1);
  for (const value of [feature?.kind, feature?.role, feature?.type, feature?.name, feature?.id]) {
    if(typeof value!=='string')continue;
    if(/^(?:(?:truck|vehicle|traffic|drive|car|service|fire|loading)[ _-]?lanes?|(?:loading[ _-]?)?docks?|رصيف (?:ال)?تحميل)$/i.test(value.trim()))return 'paving';
    if(NON_SURFACE.test(value)||/ramp|step|stair|منحدر|درج/i.test(value))return null;
    for (const [kind, re] of KIND) if (re.test(value)) {
      if(kind==='parking'&&excluded)return 'paving';
      return kind==='paving'&&measured?'parking':kind;
    }
  }
  return measured?'parking':fallback;
}
export function siteKind(feature) { return bandKind(feature,null); }
const inside = ([x, z], [rx, rz, rw, rd]) => x > rx && x < rx + rw && z > rz && z < rz + rd;

/** The floor template of the storey at grade: the level whose elevation is nearest 0. */
export function gradeLevel(building) {
  const levels = (Array.isArray(building?.levels) ? building.levels : []).filter(l => l && typeof l.template === 'string' && l.kind !== 'roof');
  const distance=l=>Math.abs(num(l.elevation)?l.elevation:(Number(l.index)||0)*(Number(building?.floor_height)||3.2));
  return levels.sort((a,b)=>distance(a)-distance(b))[0];
}
export function gradeTemplate(building) {
  return gradeLevel(building)?.template || 'level_0';
}

/** The rects of the storey at grade (the level whose elevation is nearest 0): a site feature whose
 *  middle lies in one of its rooms (a pool in a court) sits on that room's floor. */
export function groundRooms(building) {
  const rooms = building?.floors?.[gradeTemplate(building)]?.rooms;
  return (Array.isArray(rooms) ? rooms : []).map(r => Array.isArray(r?.rect) ? r.rect.slice(0, 4).map(Number) : null)
    .filter(r => r && r.every(Number.isFinite) && r[2] > 0 && r[3] > 0);
}

/** The doors of the storey at grade that stand on the plot's edge, just behind its wall: the side, and
 *  the span along it. A driver's or a guard's room opens to the street this way (owner 2026-12-25). */
const AT_THE_WALL_M = .5;
export function streetDoors(building) {
  const w = Number(building?.site?.w), d = Number(building?.site?.d), rooms = building?.floors?.[gradeTemplate(building)]?.rooms, out = [];
  for (const r of Array.isArray(rooms) ? rooms : []) {
    const rect = rectOf(r);
    if (!rect) continue;
    const [x, z, u, v] = rect, gap = {N: z, S: d - z - v, W: x, E: w - x - u};
    for (const door of Array.isArray(r.doors) ? r.doors : []) {
      const side = String(door?.edge || '').toUpperCase(), width = Number(door?.width) || .9;
      if (!(gap[side] <= AT_THE_WALL_M) || !num(door.offset)) continue;
      const at = (side === 'N' || side === 'S' ? x : z) + door.offset;
      out.push({side, a: at - width / 2, b: at + width / 2});
    }
  }
  return out;
}

/** The band's layout for a whole building: its site, its rooms at grade and their doors on the street. */
export const siteLayout = building => siteBandLayout(building?.site, groundRooms(building), streetDoors(building));

/** What the band draws for a site: plain data, no THREE. rooms: the lowest storey's room
 *  rects (a feature whose middle lies in a room sits on that room's floor, not the ground).
 *  doors: the rooms' own doors on the plot's edge. A gate that is only the wall's opening for
 *  such a door is marked `door`: the room's door is its leaf, and it is not counted as a gate. */
export function siteBandLayout(site, rooms = [], doors = []) {
  const w = Number(site?.w), d = Number(site?.d);
  const plot = num(w) && num(d) && w > 0 && d > 0 ? [0, 0, w, d] : null;
  const list=key=>Array.isArray(site?.[key])?site[key].filter(f=>f&&typeof f==='object'):[];
  // The same saved layouts as acs_site_features._items. Editing an older
  // drawing can add a gate in site.gates beside existing site.features.
  const features=[
    ...list('garden').filter(f=>rectOf(f)).map(f=>({...f,kind:bandKind(f,'garden')})).filter(f=>f.kind),
    ...list('paths').map(f=>({...f,kind:'paving'})),...list('features'),
    ...list('parking').map(f=>({...f,kind:'parking'})),
    ...list('gates').map(f=>({...f,kind:'gate'}))
  ];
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
  // Match acs_site_features._gate_measure. Contradictory measurements
  // must not yield a cut on the wrong edge or close a stated entrance.
  const measured=site.boundary_wall===true&&height!=null;
  const gate = f => {
    let side=String(f.edge||'').toUpperCase();
    side=({NORTH:'N',SOUTH:'S',EAST:'E',WEST:'W'})[side]||side;
    const r=rectOf(f);
    if(r){
      const [x,z,u,v]=r;
      const touch=[['N',z],['S',z+v-d],['W',x],['E',x+u-w]].filter(([,gap])=>Math.abs(gap)<=.35).map(([s])=>s);
      if(!side&&(touch.length===1||!measured))side=touch[0];
      if(!measured&&!side)return {rect:r};
      if(!touch.includes(side))return null;
    }
    if(!/^[NSEW]$/.test(side))return null;
    const horizontal=side==='N'||side==='S',limit=horizontal?w:d;
    const centers=[f.x,f.z,f.offset,f.center,f.centre].filter(num),center=centers[0],width=f.width??f.width_m;
    if(Math.max(...centers)-Math.min(...centers)>.001||width!=null&&(!num(width)||width<=0)||
        num(f.width_m)&&Math.abs(width-f.width_m)>.001)return null;
    const span=r&&(horizontal?[r[0],r[0]+r[2]]:[r[1],r[1]+r[3]]);
    let a,b;
    if(f.span!=null){
      if(!Array.isArray(f.span)||f.span.length!==2||!f.span.every(num))return null;
      a=Math.min(...f.span);b=Math.max(...f.span);
    }else if(span)[a,b]=span;
    else if(num(center)&&num(width)){a=center-width/2;b=center+width/2;}
    else return null;
    if(span&&Math.max(Math.abs(a-span[0]),Math.abs(b-span[1]))>.001||
        num(width)&&Math.abs(b-a-width)>.001||num(center)&&Math.abs((a+b)/2-center)>.001||
        a<-.000001||b>limit+.000001||b-a<.001)return null;
    const fixed=side==='S'?d:side==='E'?w:0;
    const rect=horizontal?[a,side==='N'?0:d-.2,b-a,.2]:[side==='W'?0:w-.2,a,.2,b-a];
    return {rect,side,axis:horizontal?'x':'z',fixed,a,b};
  };
  const items = features.filter(f=>f?.kind!=='boundary_wall').map(f => {
    const kind=bandKind(f,!f.rect&&f.edge?'gate':null);
    if(kind==='gate'){
      const cut=gate(f);
      if(!cut&&measured)out.invalidAccess=true;
      return {f,kind,rect:cut?.rect,cut};
    }
    return {f,kind,rect:rectOf(f)};
  })
    .filter(it => { if (!it.kind || !it.rect) { out.skipped.push(String(it.f?.id || it.f?.name || '?')); return false; } return true; })
    .sort((a, b) => order.indexOf(a.kind) - order.indexOf(b.kind));
  const gates = items.filter(it => it.kind === 'gate').map(it => it.rect);
  let seed = 7;
  const rand = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  // A tree keeps its leaves off the building: beside a wall it stands towards the bed's far edge, and
  // its crown is no wider than the room left (a frond came through a bedroom's wall, 2026-12-24).
  // In a court between rooms the far edge is another wall: there it stays where it has the most room.
  const gapTo = (px, pz) => { let best = null; for (const [a, b, c, e] of roomRects) {
    const dx = px - Math.min(a + c, Math.max(a, px)), dz = pz - Math.min(b + e, Math.max(b, pz)), far = Math.hypot(dx, dz);
    if (far > .01 && (!best || far < best.far)) best = {far, dx: dx / far, dz: dz / far};
  } return best; };
  const plant = (tree, [bx, bz, bw, bd]) => {
    const spread = tree.palm ? 1.25 : 1, near = gapTo(tree.x, tree.z), want = tree.crown * spread + .2;
    if (near && near.far < want) {
      const move = want - near.far, hold = (v, from, size) => { const m = Math.min(.45, size / 2); return Math.min(from + size - m, Math.max(from + m, v)); };
      const x = hold(tree.x + near.dx * move, bx, bw), z = hold(tree.z + near.dz * move, bz, bd), there = gapTo(x, z);
      if (!there || there.far > near.far + .01) { tree.x = x; tree.z = z; }
      const now = gapTo(tree.x, tree.z); if (now) tree.crown = Math.max(.35, Math.min(tree.crown, (now.far - .2) / spread));
    }
    out.trees.push(tree);
  };
  for (const {f, kind, rect, cut} of items) {
    const [x, z, rw, rd] = rect, floor = onFloor(rect);
    count(kind);
    if (kind === 'gate') {
      const own=cut.side&&cut.b-cut.a<=2&&doors.some(o=>o.side===cut.side&&o.a>=cut.a-.05&&o.b<=cut.b+.05);
      out.gates.push({id:f.id||null,name:f.name||null,...cut,rect:rect.slice(),...(own?{door:true}:{})});continue;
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
      const boxes=Array.isArray(f.stalls)&&f.stalls.length<=200?f.stalls.map(s=>s?.rect??s):[];
      const bays = boxes.length && boxes.every(r => rectOf({rect: r}) &&
        r[0] >= x-1e-6 && r[1] >= z-1e-6 && r[0]+r[2] <= x+rw+1e-6 && r[1]+r[3] <= z+rd+1e-6) ? boxes : null;
      if(Array.isArray(f.stalls)&&f.stalls.length&&!bays){
        out.skipped.push(String(f.id||f.name||'parking'));
        continue;
      }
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
      const painted=new Set();
      for (let i = 0; i < stalls; i++) {
        const [bx, bz, bw, bd] = bays?.[i] || (across ? [x+i*span, z, span, rd] : [x, z+i*span, rw, span]);
        const alongZ = bays ? bd >= bw : across;
        // A wheelchair-accessible bay need not have the same width as its
        // neighbour. Trace the surveyed edges instead of dividing the row.
        for(const u of alongZ?[bx,bx+bw]:[bz,bz+bd]){
          const line=alongZ?[u-.05,bz+.2,.1,bd-.4]:[bx+.2,u-.05,bw-.4,.1];
          const key=line.map(v=>v.toFixed(4)).join(',');
          if(!painted.has(key)&&line[2]>0&&line[3]>0)out.lines.push(line);
          painted.add(key);
        }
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
        plant({x: px, z: pz, h: 4.6 + rand() * 1.4, crown: 1.5 + rand() * .4, palm: true}, rect);
        if (i + 1 < n) out.shrubs.push({x: rw >= rd ? x + rw * (i + 1) / n : px, z: rw >= rd ? pz : z + rd * (i + 1) / n, r: .55});
      }
      continue;
    }
    if (kind === 'planter') {
      out.surfaces.push({kind: 'planter', rect: rect.slice(), top: .35, floor});
      const long = Math.max(rw, rd), short = Math.min(rw, rd);
      if (short >= 2.5) {   // a wide bed: a tree in its middle, shrubs round it
        plant({x: x + rw / 2, z: z + rd / 2, h: 3.6, crown: 1.4, palm: false}, rect);
        for (const [a, b] of [[.2, .2], [.8, .2], [.2, .8], [.8, .8]]) out.shrubs.push({x: x + rw * a, z: z + rd * b, r: .4});
      } else {
        const n = Math.max(1, Math.floor(long / 2.2));
        for (let i = 0; i < n; i++) {
          const t = (i + .5) / n, px = rw >= rd ? x + rw * t : x + rw / 2, pz = rw >= rd ? z + rd / 2 : z + rd * t;
          if (long >= 8 && i % 2 === 0) plant({x: px, z: pz, h: 3.2 + rand() * .8, crown: Math.min(1.1, short * .9 + .3), palm: false}, rect);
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
    if(measured&&(!out.wallHeight||!out.gates.length||Math.min(w,d)<=.4))out.invalidAccess=true;
    for (const e of edges) {
      const trim=measured&&e.axis==='z'?.2:0;
      let at = e.from+trim;
      const piece = (a, b) => { if (b-a>1e-6) out.wall.push({side: e.side, axis: e.axis, fixed: e.fixed, a, b}); };
      const openings=out.gates.filter(g=>g.side===e.side).sort((p,q)=>p.a-q.a);
      for(const [i,g] of openings.entries()){
        if(measured&&(g.a<.2-1e-6||g.b>e.to-.2+1e-6||i>0&&g.a<=at))out.invalidAccess=true;
        piece(at,g.a);at=Math.max(at,g.b);
      }
      piece(at,e.to-trim);
    }
    if(out.invalidAccess)out.wall.length=0;
    for (const seg of out.wall) {
      if(seg.b-seg.a<.32)continue;
      const n = Math.min(500,Math.max(1, Math.round((seg.b - seg.a) / PIER_EVERY_M)));
      for (let i = 0; i <= n; i++) out.piers.push({side: seg.side, axis: seg.axis, fixed: seg.fixed, at: seg.a+.16+(seg.b-seg.a-.32)*i/n});
    }
  }
  return out;
}

/** How many of each thing a layout draws (the 3D band's counts and the plan's). */
export function siteCounts(layout) {
  return {wall: layout.wall.length, gates: layout.gates.filter(g => g.side && !g.door).length, pools: layout.pools.length, cars: layout.cars.length,
    trees: layout.trees.length, shrubs: layout.shrubs.length, surfaces: layout.surfaces.length,
    stalls: layout.surfaces.reduce((n,s)=>n+(s.stalls||0),0),...(layout.invalidAccess?{invalidAccess:true}:{})};
}

/** One plain sentence on what the site drawing shows, for the 3D and the plan alike. */
export function siteNote(counts) {
  if(counts?.invalidAccess)return 'لم يُرسم السور. راجع ارتفاعه وقياسات البوابات والمسافات بينها.';
  if (!counts || !(counts.wall || counts.gates || counts.pools || counts.cars || counts.trees || counts.surfaces)) return '';
  return 'الموقع كما يضعه التصميم: ' + [counts.wall ? 'السور وبواباته' : counts.gates?'مواضع البوابات':'', counts.pools ? 'المسبح' : '', counts.cars ? 'المواقف' : '', counts.surfaces ? 'الأحواش والممرات والحدائق' : '']
    .filter(Boolean).join(' و') + '. السيارات والأشجار للتوضيح فقط، ولا تدخل في الحسابات ولا في التصدير.';
}
