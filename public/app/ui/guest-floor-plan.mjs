// The drawing consumes the existing architectural projection for a single physical
// level. Colours, index labels and scale annotations belong only to the drawing.
import { hasUStairs, resolveStairGeometry, stairConnections } from '../core/stairs.mjs';
import { roomCardLines, roomFacts } from '../core/room-dimensions.mjs';
import {roomSurface,surfaceColours} from '../render/staging-plan.mjs';
import { bounds as shapeBounds, featureOpenings, featureSpans, featureWallPaths, outlineLoop, svgPath } from '../core/room-shape.mjs';
import { floorLabel, spaceName } from '../core/plan-labels.mjs';
import { gradeLevel, siteLayout } from '../core/site-plan.mjs';
import { buildingFileName, exportFileName, keepsArabicNames } from './file-names.mjs';

const units = {
  east: { name: 'الشقة الشرقية', fill: '#e5efeb' },
  west: { name: 'الشقة الغربية', fill: '#f4e8d9' },
  shared: { name: 'المساحات المشتركة', fill: '#e8ebee' },
};
const apartmentNames = {N:'الشقة الشمالية',E:'الشقة الشرقية',S:'الشقة الجنوبية',W:'الشقة الغربية'};
const proposal = model => model?.meta?.acs_apartment?.variant === 'west_core' && model.meta.acs_apartment.layout === 4;
function unitName(model,unit) {
  const edge=model.meta?.acs_apartment?.unit_edges?.[unit];
  const name=model.meta?.acs_apartment?.unit_labels?.[unit];
  const authoredName=typeof name==='string' && name.trim() && name.length<=80 ? name.trim() : null;
  if (proposal(model) && authoredName) return authoredName;
  return apartmentNames[edge] || authoredName || units[unit].name;
}
/* The flat a room belongs to, by its name on the plan; null for a shared room or a building without flats. */
export const flatName = (model, room) => (room?.unit_id === 'east' || room?.unit_id === 'west' ? unitName(model, room.unit_id) : null);
const arabic = /[\u0600-\u06ff]/;
const metric = new Intl.NumberFormat('ar-SA-u-nu-latn', { maximumFractionDigits: 2 });
const fmt = value => metric.format(value);
const q = value => Number(value.toFixed(3));
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&apos;' }[c]
));
// A room's size and area are clear, between the wall faces (owner 2026-12-01); the
// rectangle's own size is for the drawing only.
const roomMeasure = r => `${fmt(r.clearW ?? r.w)} × ${fmt(r.clearD ?? r.d)} م`;
const roomArea = r => Number.isFinite(r.shapeArea) ? r.shapeArea : Number.isFinite(r.clearW) ? r.clearW * r.clearD : r.area_m2;
const validRect = rect => Array.isArray(rect) && rect.length===4 && rect.every(Number.isFinite) && rect[2]>0 && rect[3]>0;
export function levelLabel(level) {
  if (level?.name && /^(الأرضي|الأول|الثاني|الثالث|الرابع|الخامس)$/.test(level.name)) return `الدور ${level.name}`;
  return level?.name || (level?.kind === 'roof' ? 'السطح' : floorLabel(level?.index ?? 0));
}
function floorData(packet, model) {
  const level = (model.levels || []).find(item => item.index === packet.level_index);
  const floor = model.floors?.[level?.template];
  const rooms = floor?.rooms || [];
  // The roof deck has no floor record of the opening: draw the building's declared
  // open-to-sky courtyard there too, so the roof plan shows the guarded void.
  const declared = model.meta?.acs_apartment?.courtyard;
  const roofCourt = level?.kind==='roof' && !Array.isArray(floor?.courtyards) && declared?.open_to_sky===true &&
    validRect(declared.footprint_void_m) ? [{id:'central_courtyard', name:'فناء مفتوح', rect:declared.footprint_void_m, clear_rect:declared.rect_m, roof:true}] : [];
  const courtyards = (Array.isArray(floor?.courtyards) ? floor.courtyards : roofCourt).filter(court =>
    Array.isArray(court?.rect) && court.rect.length===4 && court.rect.every(Number.isFinite) && court.rect[2]>0 && court.rect[3]>0);
  const byId = new Map(rooms.map(item => [String(item.id), item]));
  const hasUnits = rooms.some(room => room.unit_id === 'east' || room.unit_id === 'west');
  const spaces = (packet.spaces || [])
    // 'outline': a room with bays or cut corners (core/disciplines.js); its rectangle is x, z, w, d here too.
    .filter(room => (room.boundary_basis === 'rectangle_edges' || room.boundary_basis === 'outline') && [room.x,room.z,room.w,room.d].every(Number.isFinite) && room.w > 0 && room.d > 0)
    .map(room => {
      const source = byId.get(String(room.name)) || {};
      const unit = source.unit_id === 'east' || source.unit_id === 'west' ? source.unit_id : 'shared';
      const {clear = null, outline = null} = roomFacts(source, rooms, model) || {};
      // A bay or a chamfer (core/room-shape.mjs): the room's own outline and its area with them.
      const shaped = outline !== null ? {shape: source, shapeArea: outline} : {};
      return { ...room, displayName: spaceName(source.name, source.id ?? room.name ?? room.space_id, source.role), unit,
        surface:level?.index===0&&level.kind!=='roof'?roomSurface(source):null,
        ...(clear ? {clearW: clear[0], clearD: clear[1]} : {}), ...shaped };
    });
  // A space that holds the others (the warehouse hall around its zones) is the
  // outline of the drawing: numbered last, and not named over the zones inside it.
  for (const room of spaces) room.container = spaces.filter(other => other !== room &&
    other.x >= room.x - 0.001 && other.z >= room.z - 0.001 && other.x + other.w <= room.x + room.w + 0.001 &&
    other.z + other.d <= room.z + room.d + 0.001).length >= 2;
  spaces.sort((a,b) => a.container - b.container || a.z - b.z || a.x - b.x || a.displayName.localeCompare(b.displayName, 'ar'));
  // PDF/SVG sheets enumerate the source template's rooms, not screen positions
  // (acs_plan_projection._project_level and acs_plan_drafting.level_drafting).
  // Keep the spatial order for picking and drawing nested warehouse zones.
  const ordinal = new Map(rooms.map((r,i)=>[String(r.id),i+1]));
  const mapped = ordinal.size===rooms.length && rooms.every(r=>r.id!=null && String(r.id)) &&
    spaces.every(s=>ordinal.has(String(s.name))) && new Set(spaces.map(s=>String(s.name))).size===spaces.length;
  spaces.forEach((s,i)=>{
    // The local warehouse legend is Arabic-only. Keep its numbers free of
    // letters. An unlinked import must never imply it has verified sheet IDs.
    const prefix = mapped && !model.meta?.acs_warehouse ? 'S' : '';
    s.planCode = prefix + (mapped ? ordinal.get(String(s.name)) : i+1);
  });
  const bounds=axisBounds(spaces);
  const emptyCourtyards=courtyards.filter(court=>{
    const [x,z,w,d]=court.rect;
    return x>=bounds.x0-0.001 && z>=bounds.z0-0.001 && x+w<=bounds.x0+bounds.width+0.001 && z+d<=bounds.z0+bounds.depth+0.001 &&
      spaces.every(room=>Math.min(x+w,room.x+room.w)-Math.max(x,room.x)<=0.001 ||
        Math.min(z+d,room.z+room.d)-Math.max(z,room.z)<=0.001);
  }).map(court=>{
    const [x,z,w,d]=court.rect, clear=court.clear_rect;
    const inside=validRect(clear) && clear[0]>=x && clear[1]>=z && clear[0]+clear[2]<=x+w+0.001 && clear[1]+clear[3]<=z+d+0.001;
    return {...court,drawRect:inside?clear:court.rect,clearDimensions:inside};
  });
  return {level,spaces,hasUnits,courtyards:emptyCourtyards};
}
function line(x1, y1, x2, y2, color, width, attrs = '') {
  return `<line x1="${q(x1)}" y1="${q(y1)}" x2="${q(x2)}" y2="${q(y2)}" stroke="${color}" stroke-width="${q(width)}" ${attrs}/>`;
}
function label(x, y, content, size = 15, options = {}) {
  const dir = options.dir || (arabic.test(content) ? 'rtl' : 'ltr');
  return `<text x="${q(x)}" y="${q(y)}" font-size="${size}" direction="${dir}" text-anchor="${options.anchor || 'middle'}" fill="${options.color || '#243d43'}" font-weight="${options.weight || 400}">${esc(content)}</text>`;
}
function axisBounds(spaces) {
  let x0=Infinity, z0=Infinity, x1=-Infinity, z1=-Infinity;
  for (const room of spaces) {
    x0=Math.min(x0,room.x); z0=Math.min(z0,room.z);
    x1=Math.max(x1,room.x+room.w); z1=Math.max(z1,room.z+room.d);
  }
  return {x0,z0,width:x1-x0,depth:z1-z0};
}
const segmentIsFinite = s => [s.x1,s.z1,s.x2,s.z2].every(Number.isFinite);

// Label extents as wall axes only when both ends of each span coincide with
// actual wall centre lines. Never add a nominal wall thickness to the span.
function followsWallAxes(b, walls) {
  const at = (key, v) => walls.some(w => Math.abs(w[key+'1']-v)<.001 &&
    Math.abs(w[key+'2']-v)<.001 && Math.hypot(w.x2-w.x1,w.z2-w.z1)>.001);
  return at('x',b.x0) && at('x',b.x0+b.width) && at('z',b.z0) && at('z',b.z0+b.depth);
}

// The plan projector returns centre lines. Each supported wall is a rectangular
// strip whose half-thickness extends normal to its axis (not along its length).
function wallFaceBounds(grid, walls) {
  let x0=grid.x0, z0=grid.z0;
  let x1=x0+grid.width, z1=z0+grid.depth;
  for (const wall of walls) {
    const dx=wall.x2-wall.x1, dz=wall.z2-wall.z1;
    const length=Math.hypot(dx,dz);
    if (!length) continue;
    const halfWidth=wall.thickness_m/2;
    const offsetX=Math.abs(dz/length)*halfWidth;
    const offsetZ=Math.abs(dx/length)*halfWidth;
    x0=Math.min(x0,wall.x1-offsetX,wall.x2-offsetX);
    x1=Math.max(x1,wall.x1+offsetX,wall.x2+offsetX);
    z0=Math.min(z0,wall.z1-offsetZ,wall.z2-offsetZ);
    z1=Math.max(z1,wall.z1+offsetZ,wall.z2+offsetZ);
  }
  return {x0,z0,width:x1-x0,depth:z1-z0};
}

function stairDrawing(model, packet, spaces, x, y, scale) {
  if (!hasUStairs(model)) return '';
  const drawing = [];
  for (const connection of stairConnections(model)) {
    const obj = connection.object;
    // Draw the incoming aperture before any ascending treads at this level.
    if (connection.target_level_index === packet.level_index) {
      const [ox,oz,ow,od] = connection.opening;
      drawing.unshift(`<rect data-stair-opening="${esc(obj.id)}" x="${q(x(ox))}" y="${q(y(oz))}" width="${q(ow*scale)}" height="${q(od*scale)}" pointer-events="none" fill="#d1dcda" stroke="#637773" stroke-width="1.4" stroke-dasharray="4 3"/>`);
    }
    if (connection.source_level_index !== packet.level_index) continue;
    const space=spaces.find(s=>s.name===connection.room_id);
    if (!space) continue;
    const treads = resolveStairGeometry(obj).components.map(part => {
      const [dx,,dz]=part.center, [w,,d]=part.size;
      return `<rect data-stair-part="${esc(part.id)}" x="${q((dx-w/2)*scale)}" y="${q((dz-d/2)*scale)}" width="${q(w*scale)}" height="${q(d*scale)}" fill="#e4ded3" stroke="#64706c" stroke-width="1.1"/>`;
    });
    drawing.push(`<g data-stair-object="${esc(obj.id)}" pointer-events="none" transform="translate(${q(x(space.x+obj.x))} ${q(y(space.z+obj.z))}) rotate(${q(obj.rot)})"><title>درجات وبسطة الدرج</title>${treads.join('')}</g>`);
  }
  return drawing.join('');
}

// Loading docks (review 03): the architectural projection carries doors and windows
// only, so a warehouse's dock doors were missing from the visitor's plan while the
// signed-in plan and the 3D view show them. Each dock is placed as the 3D view places
// it (viewer.js dockOpenings: the count held to 1..24, width 3 m, pitch width + 1.8 m,
// offset 3 m by default) and drawn on the plan wall that carries it, as the signed-in
// plan draws it (acs_plan_drafting: a gap with a dashed line on each wall face).
const DOCK_LIMIT = 24, DOCK_TOL = 0.015;
const edgeOf = e => { const c=String(e==null?'N':e).trim().toUpperCase()[0]; return 'NSEW'.includes(c)&&c?c:'N'; };
function dockCount(value) {
  if (value===undefined || value===null || value==='') return 1;
  const raw=Number(value);
  if (!(raw===raw) || raw===-Infinity) return 1;
  if (raw>DOCK_LIMIT) return DOCK_LIMIT;
  const n=Math.floor(raw);
  return n<1 ? 1 : n;
}
function dockOpenings(rooms, walls) {
  const out=[];
  for (const room of rooms) {
    if (!validRect(room?.rect) || !Array.isArray(room.docks)) continue;
    const [rx,rz,rw,rd]=room.rect;
    room.docks.forEach((dock,di) => {
      if (!dock || typeof dock!=='object') return;
      const n=dockCount(dock.count), width=+dock.width||3.0, pitch=+dock.pitch||(width+1.8), edge=edgeOf(dock.edge);
      const axis=edge==='N'||edge==='S'?'x':'z';
      const fixed={N:rz,S:rz+rd,W:rx,E:rx+rw}[edge];
      for (let i=0;i<n;i++) {
        const centre=(axis==='x'?rx:rz)+(+dock.offset||3)+pitch*i, a=centre-width/2, b=centre+width/2;
        const host=walls.find(w => axis==='x'
          ? Math.abs(w.z1-fixed)<=DOCK_TOL && Math.abs(w.z2-fixed)<=DOCK_TOL && Math.min(w.x1,w.x2)<=a+DOCK_TOL && Math.max(w.x1,w.x2)>=b-DOCK_TOL
          : Math.abs(w.x1-fixed)<=DOCK_TOL && Math.abs(w.x2-fixed)<=DOCK_TOL && Math.min(w.z1,w.z2)<=a+DOCK_TOL && Math.max(w.z1,w.z2)>=b-DOCK_TOL);
        if (!host) continue;
        out.push({id:`${dock.id||`${room.id}_dock${di}`}_${i}`, axis, fixed, a, b, width, host});
      }
    });
  }
  return out;
}

// Bays and chamfers (core/room-shape.mjs): the projection walls the room's whole
// rectangle, so its walls are cut across each bay's mouth and chamfer's legs where no
// other room lies beyond, and each feature's own wall is drawn on its centreline.
const SHAPE_TOL = 0.01;
function minus(pieces, a, b) {
  return pieces.flatMap(([p, r]) => b <= p + SHAPE_TOL || a >= r - SHAPE_TOL ? [[p, r]]
    : [[p, a], [b, r]].filter(([u, v]) => v - u > SHAPE_TOL));
}
function featureCuts(spaces) {
  const cuts = [];
  for (const r of spaces.filter(s => s.shape)) {
    const [rx, rz] = r.shape.rect, dx = r.x - rx, dz = r.z - rz;
    for (const e of ['N', 'S', 'W', 'E']) {
      const axis = e === 'N' || e === 'S' ? 'x' : 'z', fixed = {N: r.z, S: r.z + r.d, W: r.x, E: r.x + r.w}[e];
      const u0 = axis === 'x' ? r.x : r.z;
      for (const [a, b] of featureSpans(r.shape, e)) {
        let pieces = [[u0 + a, u0 + b]];
        for (const o of spaces) {
          if (o === r || o.container) continue;
          const [lo, len, at, depth] = axis === 'x' ? [o.x, o.w, o.z, o.d] : [o.z, o.d, o.x, o.w];
          if (Math.abs(at - fixed) <= SHAPE_TOL || Math.abs(at + depth - fixed) <= SHAPE_TOL) pieces = minus(pieces, lo, lo + len);
        }
        cuts.push(...pieces.map(([p, q2]) => ({room: r, axis, fixed, a: p, b: q2, dx, dz})));
      }
    }
  }
  return cuts;
}
function wallPieces(w, cuts) {
  const axis = Math.abs(w.z1 - w.z2) <= SHAPE_TOL ? 'x' : Math.abs(w.x1 - w.x2) <= SHAPE_TOL ? 'z' : null;
  const mine = cuts.filter(c => c.axis === axis && Math.abs(c.fixed - (axis === 'x' ? w.z1 : w.x1)) <= SHAPE_TOL);
  if (!mine.length) return null;
  const [s0, s1] = axis === 'x' ? [w.x1, w.x2] : [w.z1, w.z2], sign = s1 >= s0 ? 1 : -1;
  let pieces = [[Math.min(s0, s1), Math.max(s0, s1)]];
  for (const c of mine) pieces = minus(pieces, c.a, c.b);
  if (sign < 0) pieces = pieces.map(([a, b]) => [b, a]).reverse();
  return pieces.map(([a, b]) => axis === 'x' ? [a, w.z1, b, w.z2] : [w.x1, a, w.x2, b]);
}

// The plot round the storey at grade (owner 2026-12-11, IMG_1070: the first villa came «بدون مواقف
// وأحواش وسور خارجي او مسبح»): the plan draws the same site reading as the 3D (core/site-plan.mjs),
// the wall with its gates, the yards and paths, the parking spaces, the pool with its coping, the
// gardens and planters. Only on the storey at grade, and only where the site places something.
const SITE_FILL = {plot: '#f1ebdd', yard: '#e9e1ce', paving: '#e4dccb', porch: '#ece3d0', parking: '#dbd6cd', lawn: '#d4e5bf', planter: '#c3d8a6', wood: '#e6cba5'};
const SITE_EDGE = {planter: '#8fa572', wood: '#b38a5c', lawn: '#aac48e', porch: '#c9bca2'};
const SITE_WALL_T = .2;
function siteFor(model, level) {
  if (!level || level.kind === 'roof' || level !== gradeLevel(model)) return null;
  let layout;
  try { layout = siteLayout(model); } catch { return null; }
  return layout.plot && (layout.invalidAccess || layout.wall.length || layout.gates.length || layout.pools.length || layout.undrawn.length || layout.surfaces.some(s => s.kind !== 'plot')) ? layout : null;
}
const siteName = (name, fallback) => typeof name === 'string' && arabic.test(name) && name.trim().length <= 24 ? name.trim() : fallback;
// A name in the customer's own words, whatever their script: a long one is cut between two words, never dropped.
function shortName(name, limit = 24) {
  const words = String(name || '').trim().replace(/\s+/g, ' ');
  if (words.length <= limit) return words;
  const cut = words.slice(0, limit), space = cut.lastIndexOf(' ');
  return `${(space > limit / 2 ? cut.slice(0, space) : cut).trim()}…`;
}
function haloLabel(x, y, content, size, color = '#4f4636', weight = 400) {
  return `<text x="${q(x)}" y="${q(y)}" font-size="${size}" direction="rtl" text-anchor="middle" fill="${color}" font-weight="${weight}" paint-order="stroke" stroke="#fffdf8" stroke-width="3" stroke-linejoin="round">${esc(content)}</text>`;
}
const stallWords = n => n === 1 ? 'موقف سيارة' : n === 2 ? 'موقفان' : n <= 10 ? `${fmt(n)} مواقف` : `${fmt(n)} موقفًا`;
function siteDrawing(layout, x, y, scale, spaces) {
  const under = [], plants = [], over = [], marks = [];
  // Place optional captions within their own measured width. On a small
  // plan, a car bay beside a gate used to put two names at the same point.
  // The feature and its SVG title survive when there is no room to label it.
  const occupied=spaces.map(r=>[x(r.x),y(r.z),x(r.x+r.w),y(r.z+r.d)]);
  function caption(kind,cx,cy,maxWidth,name,size,color,weight=400){
    const half=name.length*size*.34+3;
    if(half*2>maxWidth)return false;
    const left=cx-half,right=cx+half,top=cy-size-2,bottom=cy+size*.4+2;
    if(occupied.some(([a,b,c,d])=>right>a&&left<c&&bottom>b&&top<d))return false;
    occupied.push([left,top,right,bottom]);
    return marks.push(`<g data-site-caption="${kind}">${haloLabel(cx,cy,name,size,color,weight)}</g>`)>0;
  }
  const inside = ([px, pz], [rx, rz, rw, rd]) => px >= rx && px <= rx + rw && pz >= rz && pz <= rz + rd;
  const box = ([rx, rz, rw, rd], fill, edge = '', width = 1) =>
    `<rect x="${q(x(rx))}" y="${q(y(rz))}" width="${q(rw * scale)}" height="${q(rd * scale)}" fill="${fill}"${edge ? ` stroke="${edge}" stroke-width="${width}"` : ''}/>`;
  const tag = (kind, item, body) => `<g data-site-kind="${kind}"${item.id ? ` data-site-id="${esc(item.id)}"` : ''}>${item.name ? `<title>${esc(item.name)}</title>` : ''}${body}</g>`;
  // the plot's edge, where no wall stands on it
  if (!layout.wall.length) under.push(`<rect x="${q(x(0))}" y="${q(y(0))}" width="${q(layout.plot[2] * scale)}" height="${q(layout.plot[3] * scale)}" fill="none" stroke="#a89a80" stroke-width="1.2" stroke-dasharray="8 4" data-site-kind="plot_edge"/>`);
  for (const s of layout.surfaces) (s.floor ? over : under).push(tag(s.kind, s, s.site_form
    ? box(s.rect, s.clear_glass?'#8abac6':({leaf:'#a26029',canopy:'#eeeeee'}[s.site_form]||'#625951')) : s.kind === 'area'
    ? box(s.rect, 'none', '#6f6a60', 1.2).replace('/>', ' stroke-dasharray="5 3"/>') : box(s.rect, SITE_FILL[s.kind] || SITE_FILL.yard, SITE_EDGE[s.kind] || '')));
  const parkings = layout.surfaces.filter(s => s.kind === 'parking');
  for (const [lx, lz, lw, ld] of layout.lines) {
    const host = parkings.find(s => inside([lx + lw / 2, lz + ld / 2], s.rect));
    (host?.floor ? over : under).push(box([lx, lz, lw, ld], '#fbfaf6'));
  }
  for (const c of layout.cars) {
    const [cw, cd] = c.along === 'z' ? [c.wide, c.len] : [c.len, c.wide];
    const cabin = c.along === 'z' ? [c.x - cw / 2 + .2, c.z - cd * .2, cw - .4, cd * .42] : [c.x - cw * .2, c.z - cd / 2 + .2, cw * .42, cd - .4];
    const host = parkings.find(s => inside([c.x, c.z], s.rect));
    (host?.floor ? over : under).push(`<g data-site-kind="car">${`<rect x="${q(x(c.x - cw / 2))}" y="${q(y(c.z - cd / 2))}" width="${q(cw * scale)}" height="${q(cd * scale)}" rx="${q(.35 * scale)}" fill="#f7f7f5" stroke="#6d757c" stroke-width="1"/>`}${box(cabin, 'none', '#9aa2a8', .8)}</g>`);
  }
  for (const pool of layout.pools) {
    const [px, pz, pw, pd] = pool.rect, k = pool.coping || 0;
    (pool.floor ? over : under).push(`<g data-site-kind="pool"${pool.id ? ` data-site-id="${esc(pool.id)}"` : ''} data-width-m="${q(pw)}" data-depth-m="${q(pd)}"><title>${esc(siteName(pool.name, 'مسبح'))} · ${esc(fmt(pw))} × ${esc(fmt(pd))} م</title>${box([px - k, pz - k, pw + 2 * k, pd + 2 * k], '#efe9dc', '#b9ad97')}${box(pool.rect, '#bfe3ee', '#3f8fae', 1.6)}</g>`);
    caption('pool',x(px+pw/2),y(pz+pd+k)+14,pw*scale,`${siteName(pool.name, 'مسبح')} ${fmt(pw)} × ${fmt(pd)} م`,12,'#25607a',700);
  }
  for (const t of layout.trees) {
    const r = Math.max(4, Math.min(t.crown, 1.6) * .8 * scale), cx = x(t.x), cy = y(t.z);
    const fronds = t.palm ? [0, 1, 2, 3, 4, 5].map(i => { const a = i * Math.PI / 3 + .3; return line(cx, cy, cx + Math.cos(a) * r * .95, cy + Math.sin(a) * r * .95, '#6d8f50', .9); }).join('') : '';
    plants.push(`<g data-site-kind="${t.palm ? 'palm' : 'tree'}"><circle cx="${q(cx)}" cy="${q(cy)}" r="${q(r)}" fill="#9fc27f" fill-opacity=".78" stroke="#6d8f50" stroke-width="1"/>${fronds}</g>`);
  }
  for (const sh of layout.shrubs) plants.push(`<circle data-site-kind="shrub" cx="${q(x(sh.x))}" cy="${q(y(sh.z))}" r="${q(Math.max(2.5, sh.r * scale))}" fill="#b5d396" stroke="#7f9e62" stroke-width=".8"/>`);
  // the boundary wall on the plot's edges, inside the plot, open at its gates
  const shift = side => side === 'S' || side === 'E' ? -SITE_WALL_T / 2 : SITE_WALL_T / 2;
  const walls = layout.wall.map(w => {
    const f = w.fixed + shift(w.side);
    const ends = w.axis === 'x' ? [x(w.a), y(f), x(w.b), y(f)] : [x(f), y(w.a), x(f), y(w.b)];
    return line(...ends, '#7f705a', Math.max(2.5, SITE_WALL_T * scale), `stroke-linecap="butt" data-site-kind="boundary_wall" data-side="${w.side}"`);
  });
  for (const p of layout.piers) {
    const f = p.fixed + shift(p.side), [cx, cz] = p.axis === 'x' ? [p.at, f] : [f, p.at];
    const [w,d]=p.axis==='x'?[.32,SITE_WALL_T]:[SITE_WALL_T,.32];
    walls.push(box([cx-w/2,cz-d/2,w,d],'#6f614d'));
  }
  for (const g of layout.gates) {
    const name = siteName(g.name, 'بوابة');
    if (!g.side) { walls.push(`<g data-site-kind="gate"><title>${esc(name)}</title>${box(g.rect, 'none', '#93611c', 1.4).replace('/>', ' stroke-dasharray="5 3"/>')}</g>`); continue; }
    // The wall's opening for a room's own street door: the room draws the door, so only the gap shows.
    if (g.door) { walls.push(`<g data-site-kind="street_door" data-side="${g.side}"><title>${esc(name)} · ${esc(fmt(g.b - g.a))} م</title>${box(g.rect, 'none')}</g>`); continue; }
    const f = g.fixed + shift(g.side), ends = g.axis === 'x' ? [x(g.a), y(f), x(g.b), y(f)] : [x(f), y(g.a), x(f), y(g.b)];
    walls.push(`<g data-site-kind="gate" data-side="${g.side}"><title>${esc(name)} · ${esc(fmt(g.b - g.a))} م</title>${line(...ends, '#93611c', 2, 'stroke-dasharray="6 3"')}</g>`);
    const mid = (g.a + g.b) / 2, out = 13;
    const at = g.side === 'S' ? [x(mid), y(g.fixed) + out] : g.side === 'N' ? [x(mid), y(g.fixed) - out + 9] : g.side === 'W' ? [x(g.fixed) - out, y(mid)] : [x(g.fixed) + out, y(mid)];
    if (g.axis === 'x') caption('gate',at[0],at[1],(g.b-g.a)*scale,name,11,'#7a5418');
  }
  for (const s of parkings) {
    const [px, pz, pw, pd] = s.rect;
    const word=!s.stalls?'مواقف سيارات':s.stalls===1&&pw*scale<95?'موقف':stallWords(s.stalls);
    if(pd*scale>=28)caption('parking',x(px+pw/2),y(pz+pd)-9,pw*scale,word,12,'#4f4636',700);
  }
  for (const s of layout.surfaces.filter(s => s.kind === 'lawn' && s.rect[2] * s.rect[3] >= 12)) {
    const [px, pz, pw, pd] = s.rect;
    if(pd*scale>=24)caption('lawn',x(px+pw/2),y(pz+pd/2)+4,pw*scale,siteName(s.name,'حديقة'),12,'#3f5f2c',700);
  }
  for (const s of layout.surfaces.filter(s => s.named && s.name && s.kind !== 'lawn')) {
    const [px, pz, pw, pd] = s.rect;
    // One too small for its name is named under the plan (placesLine).
    if(pd*scale>=16)[12,11,10].some(size=>caption(s.kind,x(px+pw/2),y(pz+pd/2)+4,pw*scale,shortName(s.name),size,'#4f4636',700));
  }
  return {under: under.join('') + plants.join(''), over: over.join(''), walls: walls.join(''), marks: marks.join('')};
}
function siteSummary(layout) {
  const parts = [`الأرض ${fmt(layout.plot[2])} × ${fmt(layout.plot[3])} م`];
  const gates = layout.gates.filter(g => g.side && !g.door).length;
  if(layout.invalidAccess)parts.push('راجع ارتفاع السور وقياسات البوابات قبل رسمه');
  else if(!layout.wall.length&&gates)parts.push('مواضع البوابات على حدود الأرض');
  if (layout.wall.length) parts.push(gates === 0 ? 'سور خارجي' : gates === 1 ? 'سور ببوابة' : gates === 2 ? 'سور ببوابتين' : `سور و${fmt(gates)} بوابات`);
  for (const pool of layout.pools) parts.push(`${siteName(pool.name, 'مسبح')} ${fmt(pool.rect[2])} × ${fmt(pool.rect[3])} م`);
  const parks = layout.surfaces.filter(s => s.kind === 'parking'), stalls = parks.reduce((n, s) => n + s.stalls, 0);
  if (stalls) parts.push(stallWords(stalls));
  if (parks.some(s => !s.stalls)) parts.push('مساحة مواقف غير مقسمة');
  return parts.join(' · ');
}
// What the design puts on the land and neither drawing shows yet, by name: until 25 Dec 2026 an
// electrical room or a sign was left out without a word.
export function undrawnLine(site) {
  const names = site?.undrawn || [];
  return names.length ? `لم يُرسم من الموقع: ${sayNames(names, 3)}.` : '';
}
/** The places the land is known by (a pitch, an entrance, a pond), said under the plan: a small one has no room for its name on it. */
export function placesLine(site) {
  const names = (site?.surfaces || []).filter(s => s.named && s.name).map(s => s.name);
  return names.length ? `على الأرض أيضًا: ${sayNames(names, 5)}.` : '';
}
function sayNames(names, limit) {
  const said = names.slice(0, limit).map(name => name ? `«${shortName(name)}»` : 'عنصر بلا اسم'), rest = names.length - said.length;
  if (rest) said.push(rest === 1 ? 'عنصر آخر' : rest === 2 ? 'عنصران آخران' : rest <= 10 ? `${fmt(rest)} عناصر أخرى` : `${fmt(rest)} عنصرًا آخر`);
  return said.join(' و');
}
// A small room and the containing hall can even have the same centre.
// Keep the tighter room's pin in place and call out the other. Moving a
// marker must never move the room or suppress its number in either view.
export function boardPins(anchors,bounds,minRadius){
  const [left,top,right,bottom]=bounds;
  const placed=[];
  for(const anchor of [...anchors].sort((a,b)=>a.radius-b.radius)){
    const {x,y,number}=anchor;
    const min=Math.min(anchor.radius,minRadius);
    const fits=(cx,cy,r)=>cx-r>=left&&cx+r<=right&&cy-r>=top&&cy+r<=bottom&&
      placed.every(p=>(p.cx-cx)**2+(p.cy-cy)**2>=(p.radius+r+min*.2)**2);
    let pin;
    for(let radius=anchor.radius;radius>=min;radius=Math.max(min,radius-2)){
      if(fits(x,y,radius)){pin={cx:x,cy:y,radius};break;}
      if(radius===min)break;
    }
    for(let ring=1;!pin&&ring<=12;ring++){
      const steps=ring*8;
      for(let i=0;i<steps;i++){
        const a=i*2*Math.PI/steps,r=ring*min*1.2;
        const cx=x+r*Math.cos(a),cy=y+r*Math.sin(a);
        if(fits(cx,cy,min)){pin={cx,cy,radius:min,leader:true};break;}
      }
    }
    if(!pin)throw new Error('تعذّر فصل أرقام الفراغات. راجع حدود الدور قبل التصدير.');
    placed.push({...pin,x,y,number});
  }
  return placed;
}
// Only the furnished proposal supplies this layer. Draw the actual model's
// footprints in room coordinates, including the native repeat count/spacing.
// The illustrated finishes and the camera's decorative objects stay out.
const furnishingKinds = new Set(['bed','wardrobe','cabinet','desk','sofa','armchair','chair','table','dining','shelf','washer','fridge','oven','toilet','sink']);
function planFurnishings(floor, spaces, x, y, scale) {
  const sources = new Map((floor?.rooms || []).map(r => [String(r.id),r]));
  const drawing = [];
  for (const room of spaces) {
    const source = sources.get(String(room.name));
    if (!source) continue;
    if (source.role === 'elevator') {
      const [l,t,r,b] = [x(room.x+.15),y(room.z+.15),x(room.x+room.w-.15),y(room.z+room.d-.15)];
      drawing.push(`<g data-lift="true"><title>المصعد</title>${line(l,t,r,b,'#697e83',1)}${line(r,t,l,b,'#697e83',1)}</g>`);
    }
    for (const o of Array.isArray(source.objects) ? source.objects : []) {
      if (!furnishingKinds.has(o?.kind)) continue;
      const {w,d,rot=0,count=1,pitch=0}=o;
      if (![o.x,o.z,w,d,rot,pitch].every(Number.isFinite) || w<=0 || d<=0 ||
          !Number.isInteger(count) || count<1 || count>32 || rot%90) continue;
      const W=w*scale,D=d*scale, hw=(rot%180 ? d:w)/2, hd=(rot%180 ? w:d)/2;
      const box=(u,v,a,b,fill='#eadcc4')=>`<rect x="${q(u*W)}" y="${q(v*D)}" width="${q(a*W)}" height="${q(b*D)}" rx="1.2" fill="${fill}"/>`;
      let symbol=box(-.5,-.5,1,1);
      if (o.kind==='bed') symbol=box(-.5,-.5,1,1,'#e3d1b7')+box(-.42,-.44,.84,.22,'#fffdf7')+box(-.48,-.12,.96,.6,'#f5efe2');
      else if (['sofa','armchair','chair'].includes(o.kind)) symbol=box(-.5,-.5,1,1,'#c0cfc2')+box(-.39,-.26,.78,.7,'#e8f0e8');
      else if (['toilet','sink','washer'].includes(o.kind)) symbol=box(-.5,-.5,1,1,'#f9faf8')+`<ellipse rx="${q(W*.33)}" ry="${q(D*.33)}" fill="#d4e6e8"/>`;
      else if (['wardrobe','cabinet','shelf'].includes(o.kind)) symbol+=`<path d="M${q(-W/2)} 0h${q(W)}" fill="none"/>`;
      for (let i=0;i<count && drawing.length<512;i++) {
        const cx=o.x+(o.dir==='x'?pitch*i:0), cz=o.z+(o.dir==='z'?pitch*i:0);
        if (cx<hw-.001 || cx>room.w-hw+.001 || cz<hd-.001 || cz>room.d-hd+.001) continue;
        drawing.push(`<g data-furniture="${o.kind}" transform="translate(${q(x(room.x+cx))} ${q(y(room.z+cz))}) rotate(${q(rot)})"><title>${esc(o.name || o.kind)}</title>${symbol}</g>`);
      }
    }
  }
  return drawing.length ? `<g data-layout="furnishings" pointer-events="none" stroke="#7b837b" stroke-width=".85">${drawing.join('')}</g>` : '';
}

export function renderGuestFloorSVG(packet, model, {schedule = true, landscape = false, selected = '', board = null} = {}) {
  const {level,spaces,hasUnits,courtyards} = floorData(packet,model);
  if (!spaces.length) throw new Error('لا توجد فراغات مستطيلة قابلة للرسم في هذا الدور.');
  const walls = packet.walls.filter(segmentIsFinite);
  const grid = axisBounds(spaces);
  const onWallAxes = model.meta?.acs_apartment?.wall_reference === 'room_wall_centrelines';
  const hasExteriorDimensions = onWallAxes && walls.length > 0 && walls.every(w =>
    Number.isFinite(w.thickness_m) && w.thickness_m > 0 && w.thickness_source !== 'unknown');
  let b = hasExteriorDimensions ? wallFaceBounds(grid, walls) : grid;
  const cuts = featureCuts(spaces);
  // A feature's wall takes its host wall's thickness (the widest wall the room's cut edges carry).
  const featureT = r => Math.max(0, ...walls.filter(w => w.thickness_m > 0 && wallPieces(w, cuts.filter(c => c.room === r)))
    .map(w => w.thickness_m));
  for (const r of spaces.filter(s => s.shape)) {
    const [x0, z0, x1, z1] = shapeBounds(r.shape), dx = r.x - r.shape.rect[0], dz = r.z - r.shape.rect[1];
    const half = hasExteriorDimensions ? featureT(r) / 2 : 0;
    const lo = [Math.min(b.x0, x0 + dx - half), Math.min(b.z0, z0 + dz - half)];
    const hi = [Math.max(b.x0 + b.width, x1 + dx + half), Math.max(b.z0 + b.depth, z1 + dz + half)];
    b = {x0: lo[0], z0: lo[1], width: hi[0] - lo[0], depth: hi[1] - lo[1]};
  }
  // On the storey at grade the drawing takes in the whole plot with its site; the measures
  // stay the building's own (data-width-m), and the plot's are given beside them.
  const site = siteFor(model, level);
  const view = site ? (() => {
    const x0 = Math.min(b.x0, 0), z0 = Math.min(b.z0, 0);
    return {x0, z0, width: Math.max(b.x0 + b.width, site.plot[2]) - x0, depth: Math.max(b.z0 + b.depth, site.plot[3]) - z0};
  })() : b;
  const scale = Math.min(590/view.width, 790/view.depth);
  const dw = view.width*scale, dh = view.depth*scale;
  const left=(720-dw)/2, top=schedule?106:64, bottom=top+dh;
  const x = value => left+(value-view.x0)*scale, y = value => top+(value-view.z0)*scale;
  const siteLayers = site ? siteDrawing(site, x, y, scale, spaces) : null;
  const furnishings = proposal(model) && !board && level?.kind !== 'roof'
    ? planFurnishings(model.floors[level.template],spaces,x,y,scale) : '';
  const groups=[],labels=[],anchors=[];
  const mark=(id,x,z,span)=>{
    const n=board.numbers.get(String(id));
    if(!n)return;
    anchors.push({x,y:z,number:n,radius:Math.max(10,Math.min(16,span*.32))});
    board.drawn.add(n);
  };
  for(const court of courtyards) {
    const [cx,cz,cw,cd]=court.drawRect;
    const title=court.name || 'فناء مفتوح للسماء';
    const center=x(cx+cw/2), middle=y(cz+cd/2);
    groups.push(`<g data-courtyard-id="${esc(court.id)}" data-courtyard-width-m="${q(cw)}" data-courtyard-depth-m="${q(cd)}"><title>${esc(title)}</title><rect x="${q(x(cx))}" y="${q(y(cz))}" width="${q(cw*scale)}" height="${q(cd*scale)}" fill="#eff3e4"/></g>`);
    if(board){mark(court.id,center,middle,Math.min(cw,cd)*scale);continue;}
    labels.push(label(center,middle-3,court.roof?'فناء مفتوح':'فناء',14,{color:'#41624c',weight:700})+
      label(center,middle+12,court.roof?'حاجز على كل حوافه':'مفتوح للسماء',11,{color:'#41624c'}));
  }
  spaces.forEach(room => {
    const rw=room.w*scale, rh=room.d*scale;
    const cx=x(room.x+room.w/2), cy=y(room.z+room.d/2);
    // The name's width as drawn at 12 px: measured up to 6.9 px a letter in Arabic (review 2026-12-11:
    // «مغاسل الضيوف», 78 px, crossed the walls of a room 75.7 px wide); a name that does not fit is numbered.
    const display=room.displayName, showName=!room.container && rw>66 && rh>32 && display.length*6.5+4<rw;
    // The clear size under the name, where it fits (owner 2026-12-01: clear sizes by default).
    const size=Number.isFinite(room.clearW)?`${fmt(room.clearW)} × ${fmt(room.clearD)}`:'', showSize=showName && size && rh>58 && rw>74;
    const font=Math.min(rw>90 && rh>44?14:12,Math.max(7,Math.floor((rw-3)/(.66*room.planCode.length)))), lift=showSize?8:0;
    groups.push(`<g data-room-key="${esc(room.id)}" data-unit="${esc(room.unit)}"${board?'':` data-room-code="${esc(room.planCode)}"`}${room.surface?` data-room-surface="${room.surface}"`:''}${showName?'':' data-name-hidden="true"'}><title>${esc(display)} · ${esc(roomMeasure(room))}</title>${room.shape?`<path d="${svgPath(outlineLoop(room.shape),scale,x(room.x-room.shape.rect[0]),y(room.z-room.shape.rect[1]))}"`:`<rect x="${q(x(room.x))}" y="${q(y(room.z))}" width="${q(rw)}" height="${q(rh)}"`} fill="${room.id===selected?'#d0ae6d':room.surface?surfaceColours[room.surface]:hasUnits?units[room.unit].fill:'#e7eeeb'}"/></g>`);
    if(board){
      const id=String(room.name);
      for(const [a,b,w,d] of board.items.get(id)||[]){
        groups.push(`<rect x="${q(x(a))}" y="${q(y(b))}" width="${q(w*scale)}" height="${q(d*scale)}" fill="#d1bc9e" stroke="#80684b" stroke-width="0.6"/>`);
      }
      mark(id,cx,cy,Math.min(rw,rh));
    }else if(!room.container)labels.push(`<g pointer-events="none">${label(cx,cy+(showName?-2-lift:5),room.planCode,font,{weight:700})}${showName?label(cx,cy+14-lift,display,12):''}${showSize?label(cx,cy+29-lift,size,11,{dir:'ltr',color:'#4d6161'}):''}</g>`);
  });
  if (furnishings) {
    groups.push(furnishings);
    labels.unshift('<g paint-order="stroke fill" stroke="#fffdf8" stroke-width="2.1" stroke-linejoin="round">');
    labels.push('</g>');
  }
  if(board){
    const pins=boardPins(anchors,[left-5,top-5,left+dw+5,bottom+5],10);
    for(const p of pins)if(p.leader)labels.push(line(p.x,p.y,p.cx,p.cy,'#fffdf8',3)+line(p.x,p.y,p.cx,p.cy,'#18473f',1.2));
    for(const {cx,cy,radius,number:n} of pins)labels.push(
      `<circle cx="${q(cx)}" cy="${q(cy)}" r="${q(radius)}" fill="#18473f" stroke="#ffffff" data-board-number="${esc(n)}"/>`+
      label(cx,cy+radius*.34,n,radius*Math.min(1.1,2.35/n.length),{dir:'ltr',weight:700,color:'#ffffff'}));
  }
  const wallsById = new Map(walls.map(w => [w.id,w]));
  const wallWidth = w => Number.isFinite(w.thickness_m)&&w.thickness_m>0?Math.max(1,w.thickness_m*scale):2;
  const wallLines = walls.flatMap(w => (wallPieces(w, cuts) || [[w.x1,w.z1,w.x2,w.z2]]).map(([x1,z1,x2,z2]) =>
    line(x(x1),y(z1),x(x2),y(z2),'#2d3838',wallWidth(w),`data-wall-id="${esc(w.id)}"`)));
  const openingLines = [];
  for (const r of spaces.filter(s => s.shape)) {
    const t = featureT(r), dx = r.x - r.shape.rect[0], dz = r.z - r.shape.rect[1], width = t ? Math.max(1, t*scale) : 2;
    for (const path of featureWallPaths(r.shape, t))
      wallLines.push(`<path d="${svgPath(path,scale,x(dx),y(dz),false)}" fill="none" stroke="#2d3838" stroke-width="${q(width)}" stroke-linejoin="miter" data-feature-wall="${esc(r.id)}"/>`);
    for (const o of featureOpenings(r.shape)) {
      if (!(o.width > 0)) continue;
      const [px,pz]=o.point, [tx,tz]=[-o.normal[1]*o.width/2, o.normal[0]*o.width/2], glazed=o.kind==='windows';
      const ends=[x(px+dx-tx),y(pz+dz-tz),x(px+dx+tx),y(pz+dz+tz)];
      openingLines.push(`<g data-opening-id="${esc(`${r.id}:${o.feature}:${o.kind}:${o.index}`)}" data-opening-type="${glazed?'WINDOW':'DOOR'}"><title>${glazed?'نافذة':'باب'} · ${esc(fmt(o.width))} م</title>${line(...ends,'#fffdf8',width+1)}${line(...ends,glazed?'#357887':'#93611c',glazed?2.4:1.4,glazed?'':'stroke-dasharray="3 3"')}</g>`);
    }
  }
  for (const o of packet.openings || []) {
    const w = wallsById.get(o.host_wall_id);
    if (!w || !segmentIsFinite(o) || !(o.width_m>0)) continue;
    const x1=x(o.x1), y1=y(o.z1), x2=x(o.x2), y2=y(o.z2);
    const glazed=o.type==='WINDOW';
    openingLines.push(`<g data-opening-id="${esc(o.id)}" data-opening-type="${esc(o.type)}"><title>${glazed?'نافذة':'باب'} · ${esc(fmt(o.width_m))} م</title>${line(x1,y1,x2,y2,'#fffdf8',wallWidth(w)+1)}${line(x1,y1,x2,y2,glazed?'#357887':'#93611c',glazed?2.4:1.4,glazed?'':'stroke-dasharray="3 3"')}</g>`);
  }
  const docks = dockOpenings(model.floors?.[level?.template]?.rooms || [], walls);
  for (const dock of docks) {
    const t = Number.isFinite(dock.host.thickness_m) && dock.host.thickness_m > 0 ? dock.host.thickness_m : 0;
    const seg = v => dock.axis==='x' ? [x(dock.a),y(dock.fixed+v),x(dock.b),y(dock.fixed+v)] : [x(dock.fixed+v),y(dock.a),x(dock.fixed+v),y(dock.b)];
    const faces = (t ? [-t/2, t/2] : [0]).map(v => line(...seg(v),'#93611c',1.4,'stroke-dasharray="6 3"')).join('');
    openingLines.push(`<g data-opening-id="${esc(dock.id)}" data-opening-type="DOCK"><title>باب رصيف تحميل · ${esc(fmt(dock.width))} م</title>${line(...seg(0),'#fffdf8',wallWidth(dock.host)+1)}${faces}</g>`);
  }
  const stairs=stairDrawing(model,packet,spaces,x,y,scale);
  const dim='#637373';
  let measures=line(left,top-20,left+dw,top-20,dim,1)+line(left,top-25,left,top-12,dim,1)+line(left+dw,top-25,left+dw,top-12,dim,1);
  measures+=label(left+dw/2,top-27,`${site?'الأرض ':''}${fmt(view.width)} م`,16);
  measures+=line(left-14,top,left-14,bottom,dim,1)+line(left-19,top,left-8,top,dim,1)+line(left-19,bottom,left-8,bottom,dim,1);
  measures+=`<g transform="translate(${q(left-25)} ${q(top+dh/2)}) rotate(-90)">${label(0,0,`${site?'الأرض ':''}${fmt(view.depth)} م`,16)}</g>`;
  // North is drawn only when explicitly declared for this local-coordinate plan.
  if(model.meta?.north==='-Z'){
    measures+=`<path d="M 682 ${top+24} v -32 l -5 8 m 5 -8 l 5 8" stroke="#264447" stroke-width="2" fill="none"/>`+label(682,top+44,'شمال',14);
  }
  const barLimit=Math.min(view.width/3,view.depth/3);
  const barPower=10**Math.floor(Math.log10(barLimit));
  const bar=(barLimit/barPower>=5?5:barLimit/barPower>=2?2:1)*barPower;
  const scaleY=bottom+29;
  measures+=line(left,scaleY,left+bar*scale,scaleY,'#294449',3)+line(left,scaleY-5,left,scaleY+3,'#294449',2)+line(left+bar*scale,scaleY-5,left+bar*scale,scaleY+3,'#294449',2)+label(left+bar*scale/2,scaleY+19,`${fmt(bar)} م`,13);
  // Round 5: the warehouse's note spoke of the spaces' «grid», which said nothing to an owner.
  // The overall size there is the drawn spaces' own extent, edge to edge, and the note says so.
  const axes = !hasExteriorDimensions && !model.meta?.acs_warehouse && followsWallAxes(b,walls);
  const span = axes ? 'امتداد محاور الجدران' : hasExteriorDimensions || model.meta?.acs_warehouse ? 'امتداد البناء' : 'امتداد الفراغات المرسومة';
  const dimensionNote = site ? `القياس العام: حدود الأرض · ${span} ${fmt(b.width)} × ${fmt(b.depth)} م${hasExteriorDimensions?' بين الوجوه الخارجية':''}` :
    hasExteriorDimensions ? 'القياس العام بين الوجوه الخارجية للجدران' : axes ? 'القياس العام بين محاور الجدران' : 'القياس العام: طول المساحات المرسومة وعرضها من حافة إلى حافة';
  const clearRooms = spaces.some(room => Number.isFinite(room.clearW));
  if (clearRooms) {
    measures+=label(660,scaleY+6,dimensionNote,13,{anchor:'start',color:dim});
    measures+=label(660,scaleY+24,'مقاسات الغرف صافية بين أوجه الجدران',13,{anchor:'start',color:dim});
  } else measures+=label(660,scaleY+15,dimensionNote,13,{anchor:'start',color:dim});
  if(site?.invalidAccess)measures+=label(360,scaleY+43,'لم يُرسم السور. راجع ارتفاعه وقياسات البوابات والمسافات بينها.',15,{color:'#95472e',weight:700});
  const drawEnd=bottom+63+(site?.invalidAccess?22:0);
  let end=drawEnd, index='';
  if(schedule){
    const sorted=[...spaces].sort((a,b)=>a.z-b.z||a.x-b.x);
    for(const unit of ['east','west','shared']){
      const list=sorted.filter(r=>r.unit===unit);
      if(!list.length)continue;
      end+=25;index+=label(665,end,hasUnits?unitName(model,unit):'الفراغات',18,{anchor:'start',weight:700});
      end+=8;index+=line(55,end,665,end,'#b4c0bb',1);
      list.forEach((r,n)=>{
        const col=n%2, row=Math.floor(n/2), lx=col===0?665:342, ly=end+25+row*39;
        index+=label(lx-14,ly,r.planCode,Math.min(14,42/r.planCode.length),{weight:700});
        index+=label(lx-35,ly,r.displayName,13,{dir:'rtl',anchor:'start'});
        index+=label(lx-35,ly+15,`${roomMeasure(r)}  ·  ${fmt(roomArea(r))} م²`,12,{dir:'rtl',anchor:'start',color:'#4d6161'});
      });
      end+=Math.ceil(list.length/2)*39+9;
    }
    if (hasExteriorDimensions) {
      end+=23;index+=label(360,end,`مساحة المستطيل المحيط بالجدران ${fmt(b.width*b.depth)} م²`,14);
      end+=19;index+=label(360,end,`امتداد محاور الجدران ${fmt(grid.width)} × ${fmt(grid.depth)} م`,14);
    }
    for(const court of courtyards) {
      const [,,w,d]=court.drawRect;
      end+=22;index+=label(360,end,`${court.name || 'فناء مفتوح للسماء'} · ${fmt(w)} × ${fmt(d)} م ${court.clearDimensions?'بين وجوه الجدران':'على محاور الجدران'}`,14);
    }
    if (site) {
      end+=22;index+=label(360,end,siteSummary(site),14,{weight:700});
      end+=20;index+=label(360,end,'السيارات والأشجار في المخطط للتوضيح فقط.',13,{color:'#4d6161'});
      for(const said of [placesLine(site),undrawnLine(site)].filter(Boolean)){end+=20;index+=label(360,end,said,13,{color:'#4d6161'});}
    }
    end+=22;index+=label(360,end,clearRooms?'أبعاد الغرف ومساحاتها صافية بين أوجه الجدران، بعد خصم سماكاتها.':onWallAxes?'أبعاد الغرف ومساحاتها محسوبة على محاور الجدران، قبل خصم سماكاتها.':'أبعاد الفراغات ومساحاتها محسوبة من حدودها في النموذج.',14);
    // The clear sizes depend on a wall thickness the sheet now states (final audit 2026-12-11, AE-9).
    const wallT=Number(model?.wall_t);
    if(clearRooms&&wallT>0){end+=22;index+=label(360,end,`سماكة الجدران المفترضة ${fmt(wallT)} م، وتتغير المقاسات الصافية إن تغيرت.`,13,{color:'#4d6161'});}
    end+=20;index+=label(360,end,docks.length?'الخط المتقطع باب، والخط الأزرق نافذة، والخطان المتقطعان على وجهي الجدار باب رصيف تحميل.':site?.gates.some(g=>g.side)?'الخط المتقطع باب، والخط الأزرق نافذة، والمتقطع البني في السور بوابة.':'الخط المتقطع باب، والخط الأزرق نافذة.',14);end+=22;
    // Final audit 2026-12-11 (P3-2): a downloaded sheet says what it is, as the member's PDF does.
    end+=24;index+=label(360,end,'مسودة من ACS Cube · تصميم مبدئي للدراسة، ليست للتنفيذ، ويعتمدها مكتب هندسي مرخّص',13,{weight:700,color:'#7a3412'});
    end+=10;
  }
  const spread = landscape && schedule;
  const sheetWidth = spread ? 1410 : 720;
  const offsetY = 86-drawEnd;
  const sheetHeight = spread ? Math.max(drawEnd,end+offsetY) : end;
  const title = `مخطط ${levelLabel(level)}`;
  const indexTransform = spread ? ` transform="translate(680 ${q(offsetY)})"` : '';
  const header = schedule ? label(spread?1345:665,40,title,24,{anchor:'start',weight:700}) : '';
  const caption = schedule ? label(spread?1345:665,64,proposal(model)?'مسودة مقترحة للدراسة · راجع المقاسات والارتدادات ومخارج الهروب':'تصميم مفاهيمي • مخطط الفراغات',14,{anchor:'start',color:'#526a6c'}) : '';
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${sheetWidth} ${q(sheetHeight)}" width="${sheetWidth}" height="${q(sheetHeight)}" data-level-index="${esc(packet.level_index)}" data-width-m="${q(b.width)}" data-depth-m="${q(b.depth)}" data-grid-width-m="${q(grid.width)}" data-grid-depth-m="${q(grid.depth)}" data-dimension-basis="${hasExteriorDimensions?'outer_wall_faces':axes?'wall_centrelines':'room_grid'}"${site?` data-plot-width-m="${q(site.plot[2])}" data-plot-depth-m="${q(site.plot[3])}"`:''} role="img" aria-labelledby="acsPlanTitle" font-family="Arial, 'DejaVu Sans', sans-serif"><title id="acsPlanTitle">${esc(title)} · مخطط الفراغات</title><rect width="${sheetWidth}" height="${q(sheetHeight)}" fill="#fffdf8"/>${header}${caption}<g data-layout="drawing">${siteLayers?`<g data-layout="site">${siteLayers.under}</g>`:''}${groups.join('')}${siteLayers?`<g data-layout="site-floor">${siteLayers.over}</g>`:''}${stairs}${wallLines.join('')}${siteLayers?.walls||''}${openingLines.join('')}${labels.join('')}${siteLayers?.marks||''}${measures}</g><g data-layout="schedule"${indexTransform}>${index}</g></svg>`;

}

// Plain facts for one room, from the same projection the floor plan draws:
// the room card and the plan can never disagree on a room's size.
export function guestRoomFacts(acs, levelIndex, roomId) {
  const model=acs.exportModel?.();
  const level=(model?.levels||[]).find(item=>item.index===levelIndex);
  const room=model?.floors?.[level?.template]?.rooms?.find(item=>String(item.id)===String(roomId));
  if(!level||!room)return null;
  let space=null,info=null;
  try{info=floorData(acs.floorPlan2D(levelIndex,'TECHNICAL'),model);space=info.spaces.find(item=>String(item.name)===String(roomId))||null;}catch{}
  const rect=validRect(room.rect)?room.rect:null;
  const w=space?space.w:rect?.[2],d=space?space.d:rect?.[3];
  if(!Number.isFinite(w)||!Number.isFinite(d))return null;
  // Owner 2026-12-01: the card gives the clear size between the wall faces, as the plan does: both
  // ask core/room-dimensions.mjs roomFacts, as the written description and the 3D viewers' cards do.
  const said=roomFacts(room,model.floors[level.template].rooms,model);
  const roof=level.kind==='roof',lines=said?.lines||roomCardLines(w,d);
  return {
    name:space?.displayName||String(room.name||room.id),
    unit:space&&info?.hasUnits&&space.unit!=='shared'?unitName(model,space.unit):null,
    floor:roof?'السطح':levelLabel(level),levelIndex,roomId:String(room.id),spaceId:space?.id||null,
    ...lines,hasClearSize:!!said?.clear,shaped:Number.isFinite(said?.outline),rectangle:roomCardLines(w,d),
  };
}
function element(tag, text, id) {
  const node=document.createElement(tag);
  if(text)node.textContent=text;
  if(id)node.id=id;
  return node;
}
// Keep the inspector and plan in the order numbered in the drawing. Names
// alone are ambiguous for repeated bedrooms and units on the same level.
export function guestPlanChoices(packet, model) {
  const info=floorData(packet,model);
  info.spaces.forEach(room=>{
    const unit=info.hasUnits?' · '+unitName(model,room.unit):'';
    room.choiceLabel=`${room.planCode}. ${room.displayName}${unit}`;
  });
  return info;
}
// The saved plan of one floor, named as the signed-in sheets are (round 5: every visitor's
// plan was «apartment-floor-N.svg», a warehouse's and a villa's too): the building's name, or
// what it is, and the floor: «ACS-مستودع-مخطط-الدور-الأرضي.svg», «ACS-عمارة-تجريبية-مخطط-السطح.svg»
// where the browser keeps Arabic, else «ACS-warehouse-L0.svg» (ui/file-names.mjs).
export function guestPlanFileName(model,levelIndex,arabic=keepsArabicNames()){
  const roof=(model?.levels||[]).some(level=>level?.index===levelIndex&&level.kind==='roof');
  return exportFileName({format:'svg',level:levelIndex,roof,project:buildingFileName(model?.meta,arabic),arabic});
}

export function openGuestFloorPlan(acs, initialLevel=0, initialRoom='') {
  const existing=document.getElementById('guestPlanDialog');
  if(existing?.open)return existing;
  const model=acs.exportModel();
  const levels=(model?.levels||[]).filter(l=>Number.isInteger(l.index)&&model.floors?.[l.template]?.rooms?.length);
  if(!levels.length)throw new Error('لا توجد طوابق متاحة في هذا النموذج.');
  if(!document.getElementById('guestPlanStyle')){
    const link=element('link',null,'guestPlanStyle');link.rel='stylesheet';link.href=new URL('../styles/guest-floor-plan.css',import.meta.url).href;document.head.append(link);
  }
  const previous=document.activeElement,dialog=element('dialog',null,'guestPlanDialog');dialog.dir='rtl';
  dialog.setAttribute('aria-labelledby','guestPlanTitle');
  // A warehouse is drawn as its zones, not as rooms: the title says so (round 4, H).
  const header=element('header'), heading=element('h2',model?.meta?.type==='warehouse'?'مخطط مناطق مبسّط':'مخطط الدور','guestPlanTitle');
  if (proposal(model)) heading.textContent='مخطط الدور المقترح';
  const close=element('button','إغلاق','guestPlanClose');close.type='button';close.addEventListener('click',()=>dialog.close());
  header.append(heading,close);
  const controls=element('div');controls.className='guest-plan-fields';
  const floorLabelNode=element('label','الدور'),floor=element('select',null,'guestPlanFloor');floorLabelNode.append(floor);
  for(const level of levels){const opt=element('option',levelLabel(level));opt.value=String(level.index);floor.append(opt);}
  floor.value=String(levels.find(l=>l.index===initialLevel)?.index??levels[0].index);
  const roomLabel=element('label','الفراغ'),roomChoice=element('select',null,'guestPlanRoom');roomLabel.append(roomChoice);
  controls.append(floorLabelNode,roomLabel);
  const viewport=element('div',null,'guestPlanViewport'),details=element('p',null,'guestPlanDetails');details.setAttribute('role','status');
  // The rooms too small to carry their name on a phone are named here, by number:
  // one line until opened, so the plan keeps its height on a phone.
  const key=element('details',null,'guestPlanKey'),keySummary=element('summary'),keyText=element('p');key.append(keySummary,keyText);
  const footer=element('footer'),zoom=element('button','تكبير المخطط','guestPlanZoom'),picture=element('button','تنزيل المخطط صورة','guestPlanPicture'),download=element('button','تنزيل ملف SVG','guestPlanDownload');
  for(const btn of [picture,zoom,download])btn.type='button';
  zoom.setAttribute('aria-pressed','false');footer.append(picture,zoom,download);
  dialog.append(header,controls,viewport,key,details,footer);document.body.append(dialog);
  let packet, info;
  const sheet=()=>new Blob([renderGuestFloorSVG(packet,model)],{type:'image/svg+xml;charset=utf-8'});
  function save(blob,name){
    const url=URL.createObjectURL(blob),a=element('a');a.href=url;a.download=name;dialog.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  function showSelection(){
    if(!viewport.classList.contains('guest-plan-enlarged'))return;
    const id=roomChoice.value;
    const room=[...viewport.querySelectorAll('[data-room-key]')].find(node=>node.dataset.roomKey===id);
    // Pan only the drawing: scrolling the dialog can push its controls off screen.
    const frame=viewport.getBoundingClientRect(),box=room?.getBoundingClientRect();
    viewport.scrollLeft=box?viewport.scrollLeft+box.left+box.width/2-frame.left-frame.width/2:(viewport.scrollWidth-viewport.clientWidth)/2;
    viewport.scrollTop=box?viewport.scrollTop+box.top+box.height/2-frame.top-frame.height/2:(viewport.scrollHeight-viewport.clientHeight)/2;
  }
  function setZoom(enlarged){
    viewport.classList.toggle('guest-plan-enlarged',enlarged);
    zoom.setAttribute('aria-pressed',String(enlarged));
    zoom.textContent=enlarged?'ملاءمة المخطط':'تكبير المخطط';
    if(enlarged)showSelection();
    else viewport.scrollLeft=viewport.scrollTop=0;
  }
  function sameModel() {
    if (acs.exportModel()===model) return true;
    viewport.replaceChildren();key.hidden=true;
    details.textContent='تغيّر النموذج. أغلق المخطط وافتحه لعرض النسخة الحالية.';
    picture.disabled=download.disabled=zoom.disabled=roomChoice.disabled=true;
    return false;
  }
  function draw(){
    if (!sameModel()) return;
    const id=roomChoice.value,r=info.spaces.find(item=>item.id===id);
    viewport.innerHTML=renderGuestFloorSVG(packet,model,{schedule:false,selected:id});
    const unnamed=new Set([...viewport.querySelectorAll('[data-name-hidden]')].map(node=>node.getAttribute('data-room-key')));
    keyText.textContent=info.spaces.map(space=>unnamed.has(space.id)?`${space.planCode} ${space.displayName}`:null).filter(Boolean).join(' · ');
    keySummary.textContent=`أسماء الفراغات المرقّمة (${unnamed.size}) · بلا اسم على الرسم ▾`;
    key.hidden=!unnamed.size;
    const gridLabel=Number.isFinite(r?.clearW)?' صافية بين أوجه الجدران':' بحسب حدودها المرسومة';
    // A sample's stair and lift serve a storey it does not draw: picked, they say so.
    const role=(model.floors?.[info.level?.template]?.rooms||[]).find(room=>String(room.id)===String(r?.name))?.role;
    const land=siteFor(model,info.level),left=[placesLine(land),undrawnLine(land)].filter(Boolean).join(' ');
    const coreNote=(role==='stairs'||role==='elevator')&&typeof model.meta?.acs_sample?.core_note==='string'?' · '+model.meta.acs_sample.core_note:'';
    details.textContent=r?`${r.planCode} · ${info.hasUnits?unitName(model,r.unit)+' · ':''}${r.displayName} · ${roomMeasure(r)} · ${fmt(roomArea(r))} م²${gridLabel}${coreNote}`
      :'اختر فراغًا لعرض أبعاده ومساحته. الخط الأزرق نافذة والمتقطع باب'+(viewport.querySelector('[data-opening-type="DOCK"]')?'، والخطان المتقطعان على وجهي الجدار باب رصيف تحميل':'')+
        (viewport.querySelector('[data-site-kind="gate"][data-side]')?'، والمتقطع البني في السور بوابة.':'.')+(left&&' '+left);
  }
  function changeFloor(){
    if (!sameModel()) return;
    setZoom(false);
    try {
      packet=acs.floorPlan2D(Number(floor.value),'TECHNICAL');info=guestPlanChoices(packet,model);
      roomChoice.replaceChildren(element('option','كل الفراغات'));roomChoice.firstChild.value='';
      info.spaces.forEach(r=>{const opt=element('option',r.choiceLabel);opt.value=r.id;roomChoice.append(opt);});
      draw();picture.disabled=download.disabled=zoom.disabled=roomChoice.disabled=false;
    } catch {
      viewport.replaceChildren();key.hidden=true;
      details.textContent='تعذّر عرض مساحات هذا الدور. اختر دورًا آخر.';
      roomChoice.replaceChildren();picture.disabled=download.disabled=zoom.disabled=roomChoice.disabled=true;
    }
  }
  floor.addEventListener('change',changeFloor);
  roomChoice.addEventListener('change',()=>{draw();showSelection();});
  viewport.addEventListener('click',event=>{const id=event.target.closest('[data-room-key]')?.getAttribute('data-room-key');if(id){roomChoice.value=id;draw();}});
  zoom.addEventListener('click',()=>setZoom(!viewport.classList.contains('guest-plan-enlarged')));
  download.addEventListener('click',()=>{
    if (!sameModel()) return;
    save(sheet(),guestPlanFileName(model,packet.level_index));
  });
  // The same sheet as a picture: most phones do not open an SVG file (audit 25 Dec 2026).
  picture.addEventListener('click',async()=>{
    if (!sameModel()) return;
    const name=guestPlanFileName(model,packet.level_index).replace(/svg$/,'png'),url=URL.createObjectURL(sheet());
    picture.disabled=true;
    try {
      const drawn=new Image();drawn.src=url;await drawn.decode();
      const canvas=element('canvas'),scale=2400/drawn.naturalWidth;canvas.width=2400;canvas.height=Math.round(drawn.naturalHeight*scale);
      canvas.getContext('2d').drawImage(drawn,0,0,canvas.width,canvas.height);
      const blob=await new Promise(done=>canvas.toBlob(done,'image/png'));
      if(!blob)throw new Error('no picture');
      save(blob,name);
    } catch { details.textContent='تعذّر تجهيز الصورة على هذا المتصفح. نزّل ملف SVG بدلاً منها.'; }
    finally { URL.revokeObjectURL(url);picture.disabled=false; }
  });
  dialog.addEventListener('close',()=>{dialog.remove();if(previous?.isConnected)previous.focus();},{once:true});
  changeFloor();
  if(initialRoom&&[...roomChoice.options].some(option=>option.value===initialRoom)){roomChoice.value=initialRoom;draw();}
  // A style still loading (a page without it in its head) keeps the dialog hidden until it
  // applies, at most 3 s: it showed unstyled first on desktop (final audit 2026-12-11, UX-1).
  const style=document.getElementById('guestPlanStyle');
  if(style&&!style.sheet){
    dialog.style.visibility='hidden';
    const show=()=>{if(!dialog.style.visibility)return;dialog.style.visibility='';if(dialog.open)close.focus();};
    style.addEventListener('load',show,{once:true});style.addEventListener('error',show,{once:true});setTimeout(show,3000);
  }
  dialog.showModal();close.focus();return dialog;
}
