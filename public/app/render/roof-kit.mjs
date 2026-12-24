/* What the top of a building wears in the studio: pavers and a gravel margin on a flat roof, a
   ribbed sheet with its ridge and vents on a store's hall, and the plant such a roof carries, air
   conditioners and a water tank (owner, 2026-12-23: the details of the pictures, for every kind of
   building). The view from above is the first one of a building, and its roof was a bare slab.

   PRESENTATION ONLY, like the furniture and the cars. It lies on the roof the design drew: no roof,
   storey, room or wall is added, and nothing here is in the model, the plan, the counts or the files. */
import * as THREE from 'three';
import { statedStreets } from './street-band.mjs';
import { tonePattern } from './surface-patterns.mjs';
import { SHED, boxBatch } from './warehouse-kit.mjs';

const TINT = { gravel: 0x8b8378, plinth: 0xb5ada0, case: 0xe6e5df, tank: 0xefece2, dark: 0x35383b, seam: 0xaeb6ba, ridge: 0x99a2a7 };
const FAR = { N: [0, 1], S: [0, -1], W: [1, 0], E: [-1, 0] };   // from the street's side to the back
const EDGE = .6;   // plant stands this far from a parapet, a wall and an edge

// Boxes and drums of several colours gathered into one mesh.
function pieces() {
  const pos = [], nrm = [], col = [], idx = [], c = new THREE.Color();
  const add = (geometry, x, y, z, tint) => {
    const p = geometry.getAttribute('position'), n = geometry.getAttribute('normal'), start = pos.length / 3; c.set(TINT[tint]);
    for (let i = 0; i < p.count; i++) { pos.push(p.getX(i) + x, p.getY(i) + y, p.getZ(i) + z); nrm.push(n.getX(i), n.getY(i), n.getZ(i)); col.push(c.r, c.g, c.b); }
    for (const i of geometry.index.array) idx.push(start + i); geometry.dispose();
  };
  return {
    get empty() { return !idx.length; },
    box: (tint, x, y, z, w, h, d) => add(new THREE.BoxGeometry(w, h, d), x, y + h / 2, z, tint),
    drum: (tint, x, y, z, r, h, sides = 20) => add(new THREE.CylinderGeometry(r, r, h, sides), x, y + h / 2, z, tint),
    disc: (tint, x, y, z, r, t, alongX) => { const g = new THREE.CylinderGeometry(r, r, t, 20); alongX ? g.rotateZ(Math.PI / 2) : g.rotateX(Math.PI / 2); add(g, x, y, z, tint); },
    geometry() { const g = new THREE.BufferGeometry(); for (const [name, list] of [['position', pos], ['normal', nrm], ['color', col]]) g.setAttribute(name, new THREE.Float32BufferAttribute(list, 3)); g.setIndex(idx); return g; },
  };
}

/* The decks laid side by side, none over another: a store's zones lie inside its hall, and two finishes
   at one height would show through each other. The largest keeps its place, sheeted when most of what
   lies in it is; the others keep what it leaves of them. */
export function apart(decks) {
  const size = r => r[2] * r[3], shared = ([a, b, c, d], [e, f, g, h]) => Math.max(0, Math.min(a + c, e + g) - Math.max(a, e)) * Math.max(0, Math.min(b + d, f + h) - Math.max(b, f)), done = [];
  for (const deck of [...decks].sort((p, q) => size(q.rect) - size(p.rect))) {
    const within = decks.filter(o => o !== deck && o.metal && size(o.rect) < size(deck.rect)).reduce((n, o) => n + shared(o.rect, deck.rect), 0);
    let left = [deck.rect];
    for (const { rect: [x, z, w, d] } of done) left = left.flatMap(r => {
      if (!shared(r, [x, z, w, d])) return [r];
      const [a, b, c, e] = [r[0], r[1], r[0] + r[2], r[1] + r[3]], low = Math.max(b, z), high = Math.min(e, z + d);
      return [[a, b, c, z], [a, z + d, c, e], [a, low, x, high], [x + w, low, c, high]].map(([l, n, m, s]) => [Math.max(a, l), Math.max(b, n), Math.min(c, m) - Math.max(a, l), Math.min(e, s) - Math.max(b, n)]).filter(q => q[2] > .02 && q[3] > .02);
    });
    done.push(...left.map(rect => ({ ...deck, rect, metal: deck.metal || within > size(deck.rect) / 2 })));
  }
  return done;
}

/* shell: the model's floor and wall parts; objects: what else the design drew, which plant keeps clear
   of. Null when the design draws no flat roof. */
export function roofKit(building, shell, { industrial = false, objects = [] } = {}) {
  const levels = building?.levels || [], nameOf = l => 'F' + (Number.isInteger(l?.index) ? l.index : 0), parts = shell.map(m => ({ name: String(m.name).split('|'), at: m.position, size: m.geometry?.parameters || {} }));
  const storeys = Math.max(1, levels.filter(l => l?.kind !== 'roof' && (l?.index ?? 0) >= 0).length), front = statedStreets({ site: building?.site, rules: building?.meta?.acs_plot_rules, apartment: building?.meta?.acs_apartment })[0]?.side;
  const made = new Map(), materials = {}, geometries = []; let triangles = 0;
  for (const level of levels) {
    if (level?.kind !== 'roof') continue;
    const floor = nameOf(level), slabs = parts.filter(p => p.name[0] === 'FLOOR' && p.name[1] === floor && p.name[2] === 'slab' && p.size.height > 0); if (!slabs.length) continue;
    const top = Math.max(...slabs.map(p => p.at.y + p.size.height / 2));
    const shaped = r => ['bays', 'chamfers'].some(k => r[k]?.length), rooms = (building.floors?.[level.template]?.rooms || []).filter(r => r?.role === 'roof_deck' && Array.isArray(r.rect) && r.rect.length === 4 && r.rect.every(v => Number.isFinite(+v)));
    // each deck, as far as the slab under it is drawn: a hole in the slab stays a hole
    const decks = apart(rooms.filter(r => !shaped(r)).map(r => ({ id: String(r.id || ''), rect: r.rect.map(Number), metal: industrial && SHED.test(String(r.id || '').replace(/^roof_/, '')) }))).flatMap(({ id, metal, rect: [x, z, w, d] }) => {
      const own = { id, metal, bare: !parts.some(p => p.name[0] === 'FLOOR' && p.name[1] === floor && p.name[2] === id && /^plate/.test(p.name[3])) };
      return slabs.map(p => { const a = Math.max(x, p.at.x - p.size.width / 2), c = Math.max(z, p.at.z - p.size.depth / 2); return { ...own, x: a, z: c, w: Math.min(x + w, p.at.x + p.size.width / 2) - a, d: Math.min(z + d, p.at.z + p.size.depth / 2) - c }; }).filter(q => q.w > .02 && q.d > .02);
    });
    if (!decks.length) continue;
    // a floor the design itself finished keeps its finish; beside a curved or cut deck the others stay plain too
    const kit = pieces(), paved = boxBatch({ metres: 1.2, world: true }), sheet = boxBatch(), dressed = rooms.some(shaped) ? [] : decks.filter(r => r.bare);
    for (const r of dressed) (r.metal ? sheet : paved).box(r.x + r.w / 2, top + .006, r.z + r.d / 2, r.w, .012, r.d, null, [0, -1, 0]);
    // a rectangle, cut to the decks of one kind
    const lay = (tint, a, c, b, d, y, h, metal) => { for (const r of dressed) { if (r.metal !== metal) continue; const l = Math.max(a, r.x), n = Math.max(c, r.z), m = Math.min(b, r.x + r.w), s = Math.min(d, r.z + r.d); if (m - l > .03 && s - n > .03) kit.box(tint, (l + m) / 2, y, (n + s) / 2, m - l, h, s - n); } };
    // along the foot of every parapet: a gravel margin, or the gutter of a sheeted roof
    for (const p of parts) {
      if (p.name[0] !== 'WALL' || p.name[1] !== floor) continue; const { width: w, depth: d } = p.size, along = w >= d, t = along ? d : w;
      for (const s of [-1, 1]) for (const metal of [false, true]) {
        const wide = metal ? .28 : .34, u = (along ? p.at.z : p.at.x) + s * (t / 2 + wide / 2), [a, b, c, e] = along ? [p.at.x - w / 2, p.at.x + w / 2, u - wide / 2, u + wide / 2] : [u - wide / 2, u + wide / 2, p.at.z - d / 2, p.at.z + d / 2];
        lay(metal ? 'dark' : 'gravel', a, c, b, e, top + .01, metal ? .012 : .014, metal);
      }
    }
    // ---- where plant may stand: whole on the decks, clear of every edge and of what already stands
    const taken = objects.filter(m => String(m.name).split('|')[1] === floor).map(m => { const { min, max } = new THREE.Box3().setFromObject(m); return { x: (min.x + max.x) / 2, z: (min.z + max.z) / 2, w: max.x - min.x, d: max.z - min.z }; }), on = (x, z, list) => list.some(r => x >= r.x - .001 && x <= r.x + r.w + .001 && z >= r.z - .001 && z <= r.z + r.d + .001);
    const box = list => ({ a: Math.min(...list.map(r => r.x)), b: Math.max(...list.map(r => r.x + r.w)), c: Math.min(...list.map(r => r.z)), d: Math.max(...list.map(r => r.z + r.d)) });
    const place = (list, w, d, [tx, tz]) => {
      const B = box(list); let best = null;
      for (let x = B.a + w / 2 + EDGE; x <= B.b - w / 2 - EDGE + .001; x += .5) for (let z = B.c + d / 2 + EDGE; z <= B.d - d / 2 - EDGE + .001; z += .5) {
        const far = Math.hypot(x - tx, z - tz); if (best && far >= best.far || taken.some(o => Math.abs(o.x - x) < (o.w + w) / 2 + .5 && Math.abs(o.z - z) < (o.d + d) / 2 + .5)) continue;
        let free = true; const nx = Math.ceil((w + 2 * EDGE) / .5), nz = Math.ceil((d + 2 * EDGE) / .5);
        for (let i = 0; free && i <= nx; i++) for (let k = 0; free && k <= nz; k++) free = on(x - w / 2 - EDGE + (w + 2 * EDGE) * i / nx, z - d / 2 - EDGE + (d + 2 * EDGE) * k / nz, list);
        if (free) best = { x, z, w, d, far };
      }
      if (best) taken.push(best); return best;
    };
    const area = list => list.reduce((n, r) => n + r.w * r.d, 0), y = top + .012;
    // a split unit's outdoor half, its fan towards the front; a packaged unit with two fans on top
    const split = (x, z, alongX, s) => { const [w, d] = alongX ? [.9, .34] : [.34, .9]; for (const k of [-.32, .32]) kit.box('dark', x + (alongX ? k : 0), y, z + (alongX ? 0 : k), alongX ? .07 : .4, .09, alongX ? .4 : .07); kit.box('case', x, y + .09, z, w, .68, d);
      kit.disc('dark', x + (alongX ? -.12 : s * .175), y + .43, z + (alongX ? s * .175 : -.12), .27, .02, !alongX); kit.disc('case', x + (alongX ? -.12 : s * .188), y + .43, z + (alongX ? s * .188 : -.12), .07, .02, !alongX); };
    const packaged = (x, z, alongX) => { const [w, d] = alongX ? [2.3, 1.25] : [1.25, 2.3]; kit.box('dark', x, y, z, w - .1, .16, d - .1); kit.box('case', x, y + .16, z, w, 1.05, d); for (const s of [-.55, .55]) { const [u, v] = alongX ? [x + s, z] : [x, z + s]; kit.drum('case', u, y + 1.21, v, .46, .1); kit.drum('dark', u, y + 1.3, v, .4, .02); }
      for (const s of [-1, 1]) alongX ? kit.box('dark', x + .2 * s, y + .4, z + s * (d / 2 + .004), w * .6, .55, .012) : kit.box('dark', x + s * (w / 2 + .004), y + .4, z + .2 * s, .012, .55, d * .6); };
    const [fx, fz] = FAR[front] || [0, 0], alongX = !fx, away = fx || fz || 1, face = -away, deep = r => (r.x + r.w / 2) * fx + (r.z + r.d / 2) * fz;
    // the tank stands over the stair or the wet rooms, those farthest from the street
    const plain = decks.filter(r => !r.metal), size = area(plain), service = plain.filter(r => /stair|lift|elev|laundry|bath|wc|toilet/.test(r.id)).sort((a, b) => deep(b) - deep(a))[0];
    if (plain.length && size > 20) {
      const B = box(plain), back = [(B.a + B.b) / 2 + fx * (B.b - B.a) * .24, (B.c + B.d) / 2 + fz * (B.d - B.c) * .24];
      // one tank to a house, more for a taller building; a store has its own tank and pump room
      if (!industrial && !/tank/.test(JSON.stringify(building?.site?.features || []))) {
        const n = Math.min(3, Math.max(1, Math.round(size * storeys / 340))), at = place(plain, alongX ? n * 1.7 : 1.7, alongX ? 1.7 : n * 1.7, service ? [service.x + service.w / 2, service.z + service.d / 2] : back);
        if (at) for (let k = 0; k < n; k++) { const u = (k - (n - 1) / 2) * 1.7, x = at.x + (alongX ? u : 0), z = at.z + (alongX ? 0 : u); kit.box('plinth', x, y, z, 1.56, .16, 1.56); kit.drum('tank', x, y + .16, z, .64, 1.28, 28); for (const h of [.42, .84, 1.26]) kit.drum('tank', x, y + h, z, .665, .05, 28); kit.drum('tank', x, y + 1.44, z, .46, .1, 24); kit.drum('dark', x, y + 1.54, z, .2, .05); }
      }
      if (size > 420) for (let left = Math.min(6, Math.max(2, Math.round(size * storeys / 420))); left > 0; left--) { const at = place(plain, alongX ? 2.3 : 1.25, alongX ? 1.25 : 2.3, back); if (!at) break; packaged(at.x, at.z, alongX); }
      else for (let left = Math.min(8, Math.max(2, Math.round(size * storeys / 62))); left > 0;) {
        let n = Math.min(4, left), at = null; for (; n && !(at = place(plain, alongX ? n * 1.2 : .5, alongX ? .5 : n * 1.2, back)); n--); if (!at) break;
        for (let k = 0; k < n; k++) { const u = (k - (n - 1) / 2) * 1.2; split(at.x + (alongX ? u : 0), at.z + (alongX ? 0 : u), alongX, face); } left -= n;
      }
    }
    // ---- the hall: seams a metre apart down the short way, a ridge along the long one, and its vents
    const metal = decks.filter(r => r.metal);
    if (metal.length) {
      const B = box(metal), long = B.b - B.a >= B.d - B.c, [from, to] = long ? [B.a, B.b] : [B.c, B.d], mid = long ? (B.c + B.d) / 2 : (B.a + B.b) / 2, n = Math.min(160, Math.round(to - from));
      for (let k = 1; k < n; k++) { const u = from + (to - from) * k / n; long ? lay('seam', u - .03, B.c, u + .03, B.d, top + .01, .055, true) : lay('seam', B.a, u - .03, B.b, u + .03, top + .01, .055, true); }
      for (const r of metal.filter(r => /cold|freez|chill/.test(r.id))) for (const s of [-1, 1]) { const wide = r.w >= r.d, at = place([r], wide ? 2.3 : 1.25, wide ? 1.25 : 2.3, [r.x + r.w / 2 + (wide ? s * 1.8 : 0), r.z + r.d / 2 + (wide ? 0 : s * 1.8)]); if (at) packaged(at.x, at.z, wide); }
      if (to - from > 14) {
        long ? lay('ridge', B.a, mid - .3, B.b, mid + .3, top + .02, .07, true) : lay('ridge', mid - .3, B.c, mid + .3, B.d, top + .02, .07, true);
        const vents = Math.max(1, Math.round((to - from) / 9)); for (let k = 0; k < vents; k++) { const u = from + (to - from) * (k + .5) / vents, [x, z] = long ? [u, mid] : [mid, u]; if (![[-1, -1], [1, 1], [-1, 1], [1, -1]].every(([p, q]) => on(x + p, z + q, metal)) || taken.some(o => Math.abs(o.x - x) < o.w / 2 + .6 && Math.abs(o.z - z) < o.d / 2 + .6)) continue;
          kit.box('ridge', x, y, z, .74, .3, .74); kit.drum('seam', x, y + .3, z, .3, .34); kit.drum('ridge', x, y + .64, z, .38, .1); }
      }
    }
    for (const [key, B] of [['paved', paved], ['sheet', sheet], ['plant', kit]]) {
      if (B.empty) continue; const g = B.geometry(), mesh = new THREE.Mesh(g, materials[key] ||= surface(key)); geometries.push(g);
      mesh.name = `PQ_ROOF|${floor}|${key}`; mesh.castShadow = key === 'plant'; mesh.receiveShadow = true; mesh.userData.triangles = g.index.count / 3; triangles += mesh.userData.triangles;
      if (!made.has(floor)) made.set(floor, []); made.get(floor).push(mesh);
    }
  }
  if (!made.size) return null;
  return { levels: made, hide: new Set(), triangles, dispose() { geometries.forEach(g => g.dispose()); Object.values(materials).forEach(m => m.dispose()); } };
}
function surface(key) {
  const pattern = key === 'paved' && tonePattern('pavers');
  const m = new THREE.MeshStandardMaterial(key === 'plant' ? { vertexColors: true, roughness: .62 } : key === 'sheet' ? { color: 0xb4bcc0, roughness: .5, metalness: .2 } : { color: 0xb3aa9c, roughness: .92, ...(pattern ? { map: pattern.map, bumpMap: pattern.bumpMap, bumpScale: .8 } : {}) });
  m.name = 'PQ_ROOF_' + key; return m;
}
