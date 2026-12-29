// The plot inside its wall (owner 2026-12-11, IMG_1070: «ما يجذب المستخدم جاي بدون مواقف
// وأحواش وسور خارجي او مسبح او غيره»): the visitor's viewer draws a design's site features,
// the boundary wall the site states, its gates, the yards, the parking spaces with cars, the
// pool on its deck, the gardens and planters with trees and shrubs.
//
// Presentation only, as the street beside the plot (render/street-band.mjs): every object is
// tagged presentation_context / visual_only and lives in the scene, never in the model or the
// BUILDING group, so it is never selected, counted, exported or compared. Nothing is invented:
// a feature is drawn where the design's site places it, and the wall only when the site states
// one (site.boundary_wall). The cars and the trees are illustrative, and the viewer says so.
//
// Plan coordinates as everywhere: x grows east, z grows south; the north edge is z = 0.
import * as THREE from 'three';
import { groundRooms, siteBandLayout, siteCounts, siteKind, siteLayout, siteNote } from '../core/site-plan.mjs';
export { groundRooms, siteBandLayout, siteKind, siteLayout, siteNote };

export const WALL_H = 2.4, WALL_T = .2, GATE_H = 2.2, RECESS = .025;
// Surface colours: render/realism.mjs PBR_PRESETS where it has the surface (paving, coping,
// wood_deck, water, grass), so the two viewers agree.
export const SITE_SURFACES = {
  plot_edge: '#36766e',
  plot: '#e4d9c4', yard: '#cdbfa5', paving: '#d3c9b5', porch: '#e6ddcc', parking: '#b8b1a5',
  lawn: '#7da35a', soil: '#6b4f35', kerb: '#cfc3ad', coping: '#ece5d6', wood: '#9c6d47',
  water: '#3fa2c2', wall: '#e8dcc6', plinth: '#8f8577', cap: '#d4c3a6', gate: '#3b3530', line: '#f4f3ee', area: '#6f675a',
  clear_glass: '#afe5ef',
  trunk: '#7d6248', leaf: '#4d7a3a', shrub: '#5f8f45', car_white: '#eeeeec', car_dark: '#40474f', glass: '#26323b', tyre: '#1f1f1f',
};
// Shared meshes, not separate draw calls for wheels, glass or fronds. Cars fit
// the site plan's stall envelope; the site data is never written back.
function colouredShape(draw) {
  const xyz = [], rgb = [], tint = new THREE.Color();
  draw((hex, a, b, c, d) => {
    tint.set(hex);
    for (const p of d ? [a, b, c, a, c, d] : [a, b, c]) {
      xyz.push(...p); rgb.push(tint.r, tint.g, tint.b);
    }
  });
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(xyz, 3));
  g.setAttribute('color', new THREE.Float32BufferAttribute(rgb, 3));
  g.computeVertexNormals();
  return g;
}

function saloon(paint) {
  return colouredShape(face => {
    const trim = '#212932', silver = '#aeb9c1', glass = '#304456';
    // Chamfered section at each height, from undertray to roof.
    const ring = (w, y, back, front, inset) => [
      [-w + inset, y, back], [w - inset, y, back], [w, y, back + inset], [w, y, front - inset],
      [w - inset, y, front], [-w + inset, y, front], [-w, y, front - inset], [-w, y, back + inset],
    ];
    let last = ring(.80,.22,-2.12,2.11,.15);
    const band = (colour, next, pillars = false) => {
      for (let i = 0; i < 8; i++) {
        const j = (i + 1) % 8;
        face(pillars && i % 2 ? paint : colour, last[i], next[i], next[j], last[j]);
      }
      last = next;
    };
    band(trim, ring(.85,.31,-2.20,2.20,.16));
    band(paint, ring(.88,.68,-2.23,2.23,.16));
    band(paint, ring(.86,.80,-2.19,2.15,.17));
    band(paint, ring(.82,.88,-1.52,1.24,.13));
    band(glass, ring(.68,1.34,-.94,.55,.12), true);
    band(paint, ring(.63,1.39,-.87,.48,.11));
    for (let k = 0; k < 8; k++) face(paint,[0,1.42,-.2],last[(k+1)%8],last[k]);
    for (const sign of [-1, 1]) {
      for (const z of [-.80,.12]) face(silver, [sign*.87,.765,z], [sign*.87,.765,z+.18],
        [sign*.873,.735,z+.18], [sign*.873,.735,z]);
      face(trim,[sign*.785,.93,.92],[sign*.923,.93,.9],[sign*.917,1.005,.89],[sign*.78,1,.91]);
      face(trim,[sign*.824,.88,-.25],[sign*.824,.88,-.15],[sign*.684,1.34,-.15],[sign*.684,1.34,-.25]);
      for (const end of [-1,1]) {
        const z = end * 1.44;
        const arc = (i,r,x) => [sign*x,.333+Math.cos(i*Math.PI/7)*r,z+Math.sin(i*Math.PI/7)*r];
        for (let i = 0; i < 14; i++) {
          const strip = (c,r,x,s,y) => face(c,arc(i,r,x),arc(i+1,r,x),arc(i+1,s,y),arc(i,s,y));
          strip('#171a1d',.333,.70,.333,.915);
          strip('#202325',.333,.915,.216,.925);
          strip(silver,.216,.925,.18,.925);
          face(i%2 ? '#495059' : silver,arc(i,.18,.925),arc(i+1,.18,.925),arc(i,.0,.925));
        }
        face(end>0 ? '#edfbff' : '#ba2423',
          [sign*.37,.63,end*2.247],[sign*.72,.61,end*2.247],
          [sign*.70,.745,end*2.234],[sign*.37,.72,end*2.234]);
      }
    }
    face(trim,[-.40,.39,2.237],[.40,.39,2.237],[.33,.72,2.237],[-.33,.72,2.237]);
    for(const end of [-1,1]) face('#d4d9d9',[-.19,.44,2.244*end],[.19,.44,2.244*end],[.19,.53,2.25*end],[-.19,.53,2.25*end]);
  });
}

function palmCrown() {
  return colouredShape(face => {
    for (let i = 0; i < 15; i++) {
      const a = i * 2.4, x = Math.cos(a), z = Math.sin(a), tier = i % 3;
      const p = (t,w) => {
        const r = t*(1-.19*tier);
        return [x*r-z*w, t*(1.55+.42*tier-1.97*t)-Math.abs(w)*.52, z*r+x*w];
      };
      for(let j=0;j<6;j++){
        const t=j/6, u=(j+1)/6;
        for(const side of [-1,1]){
          const s=side*.114;
          face(['#436333','#547e40','#789541'][tier],p(t,0),p(u,0),p(u,s*Math.sin(Math.PI*u)),p(t,s*Math.sin(Math.PI*t)));
        }
      }
    }
  });
}

// A small, deterministic canopy of leaves. Its forks, the shaded leaves within and the sunlit
// ones at its edge share one vertex-coloured instanced mesh for every tree. A leaf is lit as the
// crown is there, not as its own flat face: the crown reads as one soft mass, not as facets.
function broadleaf(shrub=false){
  const xyz=[],rgb=[],nrm=[],tint=new THREE.Color();let seed=shrub?7:3;
  const R=()=>{seed=Math.imul(seed^seed>>>15,2246822519)+0x9E3779B9|0;return((seed^seed>>>13)>>>0)/4294967296;};
  const face=(hex,n,...points)=>{tint.set(hex);for(const p of points){xyz.push(...p);nrm.push(...n);rgb.push(tint.r,tint.g,tint.b);}};
  const colours=shrub?['#3f5c33','#57783f','#719048','#8ba457']:['#3c5a35','#557845','#719252','#92ab66'];
  const lobes=(shrub?[[0,.02,0,.66],[.42,-.12,.18,.46],[-.38,-.1,.26,.48],[.05,-.14,-.44,.46]]:[[0,.3,0,.6],[.46,-.02,.12,.46],[-.42,.02,.24,.48],[.06,-.06,-.48,.46],[-.12,-.2,.46,.42],[.34,.22,-.3,.42]]);
  if(!shrub)for(const [x,y,z] of lobes.slice(1))for(let k=0;k<4;k++){
    const at=(t,j)=>{const a=j*Math.PI/2,r=t?.022:.046;return[t*x*.8+r*Math.cos(a),-.74+t*(y+.62),t*z*.8+r*Math.sin(a)];},a=(k+.5)*Math.PI/2;
    face('#72503b',[Math.cos(a),0,Math.sin(a)],at(0,k),at(1,k),at(1,k+1),at(0,k),at(1,k+1),at(0,k+1));
  }
  const count=shrub?34:40;
  lobes.forEach(([cx,cy,cz,size],i)=>{
    for(let k=0;k<count;k++){
      const v=1-2*(k+.5)/count,a=k*2.39996+i,h=Math.sqrt(1-v*v),n=[h*Math.cos(a),v,h*Math.sin(a)],r=size*(.8+R()*.26);
      const p=[cx+n[0]*r,cy+n[1]*r*.86,cz+n[2]*r],turn=R()*6.28,s=(shrub?.16:.17)*(.75+R()*.5);
      // the leaf spray: a kite, lying mostly along the crown with a little of its own lean
      const u=[-Math.sin(a),0,Math.cos(a)],w=[-n[1]*Math.cos(a),h,-n[1]*Math.sin(a)],lean=(R()-.35)*.9;
      const at=(x,y,o)=>[0,1,2].map(q=>p[q]+s*((x*Math.cos(turn)-y*Math.sin(turn))*u[q]+(x*Math.sin(turn)+y*Math.cos(turn))*w[q]+o*n[q]));
      const lit=Math.max(0,Math.min(3,Math.floor((p[1]+.55)*1.9+R()*1.5))),m=[n[0]*.9,n[1]*.9+.35,n[2]*.9],q=Math.hypot(...m);
      face(colours[lit],m.map(c=>c/q),at(-1.1,0,0),at(0,-.62,lean*.5),at(1.1,0,lean),at(-1.1,0,0),at(1.1,0,lean),at(0,.62,lean*.5));
    }
  });
  const geometry=new THREE.BufferGeometry();
  for(const[name,data]of[['position',xyz],['normal',nrm],['color',rgb]])geometry.setAttribute(name,new THREE.Float32BufferAttribute(data,3));
  return geometry;
}

/* What the band adds beside an approved file. The file draws the plot, its surfaces, pools and gates
   itself (SITE|…): the band adds only what it does not draw (the wall the site states, its piers, the
   cars, the planting and the bay lines), standing on the file's ground. A wall the file does draw
   stays the file's: it wears a draft's finishing and its gates their leaves (dress), for show only. */
export function approvedBand(layout, parts) {
  const dress = (parts || []).filter(p => p.mesh?.userData?.acs_approved?.name?.startsWith('SITE|boundary_wall|')).map(p => new THREE.Box3().setFromObject(p.mesh));
  return {...layout, surfaces: [], pools: [], ...(dress.length ? {wall: [], piers: [], plotEdge: false, dress} : {gates: []})};
}

/** The band itself: {group, counts, triangles, layout, dispose()}. ground: the ground's top
 *  (the viewer's ground plane), floor: the lowest storey's floor top. */
// A leaf seen from behind is lit as from the front: light passes through it.
function leafMaterial(material){
  material.onBeforeCompile=shader=>{shader.fragmentShader=shader.fragmentShader.replace('#include <normal_fragment_begin>','float faceDirection=1.;vec3 normal=normalize(vNormal);vec3 nonPerturbedNormal=normal;');};
  material.customProgramCacheKey=()=>'acs-leaf';return material;
}
// finish: the wall the site states is finished like the house behind it (render/outdoors.mjs): a
// darker foot, two shadow lines and a thin dark coping.
export function createSiteBand(layout, {ground = -.1, floor = 0, finish = false} = {}) {
  const root = new THREE.Group();
  root.name = 'PQ_SITE_BAND';
  const tag = node => Object.assign(node.userData, {presentation_context: true, visual_only: true, presentationOnly: true});
  tag(root);
  const owned = [], mats = new Map(), matrix = new THREE.Matrix4(), q = new THREE.Quaternion();
  const mat = (key, extra = {}) => {
    if (!mats.has(key)) { const m = new THREE.MeshStandardMaterial({color: SITE_SURFACES[key] ?? 0xffffff, roughness: .85, metalness: 0, ...extra}); mats.set(key, m); owned.push(m); }
    return mats.get(key);
  };
  const boxes = new Map();   // material key -> [[cx, cy, cz, sx, sy, sz, rotY]]
  const box = (key, cx, cy, cz, sx, sy, sz, rot = 0) => { if (!boxes.has(key)) boxes.set(key, []); boxes.get(key).push([cx, cy, cz, sx, sy, sz, rot]); };
  const base = f => f ? floor : ground;
  let triangles = 0;
  // The deck datum is the room floor, even on the plot where ground is
  // lower. Position each basin and its rim together against its own deck.
  // Otherwise the opaque slab can completely hide the water in a rear yard.
  const decks = layout.surfaces.filter(s => s.kind === 'wood');
  const waterline = new Map(layout.pools.map(p => {
    const [x,z,w,d] = p.rect;
    let y = base(p.floor) + .075;
    for (const deck of decks) {
      const [a,b,u,v] = deck.rect;
      if (x < a+u-.001 && z < b+v-.001 && x+w > a+.001 && z+d > b+.001) y = Math.max(y,deck.top+.004);
    }
    return [p,y];
  }));
  for (const s of layout.surfaces) {
    const [x, z, w, d] = s.rect, y0 = base(s.floor), key = {plot: 'plot', yard: 'yard', paving: 'paving', porch: 'porch', parking: 'parking', lawn: 'lawn', wood: 'wood', planter: 'kerb'}[s.kind];
    if (s.kind === 'planter') {
      const t = Math.min(.12, w / 4, d / 4);
      box('kerb', x + w / 2, y0 + s.top / 2, z + t / 2, w, s.top, t); box('kerb', x + w / 2, y0 + s.top / 2, z + d - t / 2, w, s.top, t);
      box('kerb', x + t / 2, y0 + s.top / 2, z + d / 2, t, s.top, d - 2 * t); box('kerb', x + w - t / 2, y0 + s.top / 2, z + d / 2, t, s.top, d - 2 * t);
      box('soil', x + w / 2, y0 + s.top - .06, z + d / 2, w - 2 * t, .08, d - 2 * t);
      continue;
    }
    if (s.site_form) {
      const h=s.site_form==='canopy'?Math.min(.15,s.height_m):s.height_m;
      const clear=s.clear_glass===true&&(s.site_form==='fence'||s.site_form==='leaf');
      const material=clear?'clear_glass':({leaf:'gate',canopy:'wood'}[s.site_form]||'wall');
      box(material,x+w/2,y0+s.height_m-h/2,z+d/2,w,h,d);
      continue;
    }
    if (s.kind === 'area') {   // a place whose form ACS does not know: a line round it, no surface
      const t = Math.min(.12, w / 2, d / 2), y = y0 + s.top - .01;
      for (const [a, b, u, v] of [[x, z, w, t], [x, z + d - t, w, t], [x, z + t, t, d - 2 * t], [x + w - t, z + t, t, d - 2 * t]])
        if (v > 1e-6) box('area', a + u / 2, y, b + v / 2, u, .02, v);
      continue;
    }
    // a deck's top is a level of its own (the floor's datum, as staging-plan sets its pieces on it)
    const t = s.kind === 'wood' ? Math.max(.02, s.top - y0) : s.top;
    box(key, x + w / 2, y0 + t / 2, z + d / 2, w, t, d);
  }
  for (const [x, z, w, d] of layout.lines) box('line', x + w / 2, ground + .046, z + d / 2, w, .012, d);
  for (const p of layout.pools) {
    const [x, z, w, d] = p.rect, rim = waterline.get(p) + .01, c = p.coping;
    box('coping', x + w / 2, rim, z - c / 2, w + 2 * c, .05, c); box('coping', x + w / 2, rim, z + d + c / 2, w + 2 * c, .05, c);
    box('coping', x - c / 2, rim, z + d / 2, c, .05, d); box('coping', x + w + c / 2, rim, z + d / 2, c, .05, d);
  }
  // Match the plan's dashed plot edge. No wall or guessed gate, no change to the model.
  if (layout.plot && !layout.wall.length && layout.plotEdge!==false) {
    const [x, z, w, d] = layout.plot;
    const stroke = Math.min(.30, Math.max(.09, Math.max(w, d) / 280), w / 8, d / 8);
    const pitch = Math.max(1, Math.max(w, d) / 32);
    for (const horizontal of [true, false]) {
      const length = horizontal ? w : d, steps = Math.max(2, Math.round(length / pitch));
      for (let i = 0; i < steps; i++) {
        const mid = (i + .5) * length / steps, dash = .62 * length / steps;
        for (const inset of [stroke / 2, (horizontal ? d : w) - stroke / 2]) {
          const cx = x + (horizontal ? mid : inset), cz = z + (horizontal ? inset : mid);
          const sx = horizontal ? dash : stroke, sz = horizontal ? stroke : dash;
          if (layout.gates.some(({rect: [a, b, u, v]}) =>
            cx + sx / 2 > a && cx - sx / 2 < a + u && cz + sz / 2 > b && cz - sz / 2 < b + v)) continue;
          box('plot_edge', cx, ground + .052, cz, sx, .008, sz);
        }
      }
    }
  }
  const wallHeight=layout.wallHeight||WALL_H, gateHeight=Math.min(GATE_H,wallHeight*.92);
  for (const seg of layout.wall) {
    const len = seg.b - seg.a, mid = (seg.a + seg.b) / 2, inward = seg.side === 'S' || seg.side === 'E' ? -WALL_T / 2 : WALL_T / 2;
    const [cx, cz, sx, sz] = seg.axis === 'x' ? [mid, seg.fixed + inward, len, WALL_T] : [seg.fixed + inward, mid, WALL_T, len];
    // The panel stands back from its piers and cap: with one face for both, the piers flickered.
    const [px, pz] = seg.axis === 'x' ? [sx, WALL_T - 2 * RECESS] : [WALL_T - 2 * RECESS, sz];
    box('wall', cx, ground + wallHeight / 2, cz, px, wallHeight, pz);
    box('cap', cx, ground + wallHeight + .03, cz, sx, .06, sz);
    if (finish) {
      const lay = (key, y, h, out) => box(key, cx, ground + y, cz, seg.axis === 'x' ? sx : px + out, h, seg.axis === 'x' ? pz + out : sz);
      lay('plinth', .225, .45, .024); lay('gate', wallHeight + .08, .04, .13);
      for (const k of [1, 2]) lay('gate', .45 + (wallHeight - .45) * k / 3, .016, .008);
    }
  }
  // A wall the approved file draws: the same finishing laid on its own faces.
  for (const b of layout.dress || []) {
    const c = b.getCenter(new THREE.Vector3()), s = b.getSize(new THREE.Vector3());
    const lay = (key, y, h, out) => box(key, c.x, b.min.y + y, c.z, s.x + out, h, s.z + out);
    lay('plinth', .225, .45, .024); lay('gate', s.y + .02, .04, .13);
    for (const k of [1, 2]) lay('gate', .45 + (s.y - .45) * k / 3, .016, .008);
  }
  for (const p of layout.piers) {
    const inward = p.side === 'S' || p.side === 'E' ? -WALL_T / 2 : WALL_T / 2;
    const [cx, cz] = p.axis === 'x' ? [p.at, p.fixed + inward] : [p.fixed + inward, p.at];
    box('cap', cx, ground + (wallHeight + .15) / 2, cz, p.axis==='x'?.32:WALL_T, wallHeight + .15, p.axis==='x'?WALL_T:.32);
    if (finish) { const [w, d] = p.axis === 'x' ? [.38, .26] : [.26, .38]; box('gate', cx, ground + wallHeight + .17, cz, w, .04, d); box('plinth', cx, ground + .225, cz, w - .04, .45, d - .04); }
  }
  for (const g of layout.gates) {
    if (!g.side || g.door) continue;   // a gate inside the plot is drawn on the plan only; a room's own street door is its leaf
    const len = g.b - g.a, mid = (g.a + g.b) / 2, inward = g.side === 'S' || g.side === 'E' ? -WALL_T / 2 : WALL_T / 2;
    if(!(layout.wall.length||layout.dress)||len<=.12){
      const [x,z,w,d]=g.rect;
      box('gate',x+w/2,ground+.06,z+d/2,w,.01,d);
      continue;
    }
    const [cx, cz, sx, sz] = g.axis === 'x' ? [mid, g.fixed + inward, len - .1, .08] : [g.fixed + inward, mid, .08, len - .1];
    box('gate', cx, ground + .05 + gateHeight / 2, cz, sx, gateHeight, sz);
    box('cap', cx, ground + gateHeight + .1, cz, g.axis === 'x' ? sx : .14, .08, g.axis === 'x' ? .14 : sz);
    // Slim vertical joints distinguish a gate from a solid wall. They
    // stay inside the opening and share the existing instanced material.
    const count=Math.min(32,Math.floor((len-.1)/.26));
    for(let i=1;i<count;i++){
      const offset=(len-.1)*(i/count-.5),along=g.axis==='x';
      box('cap',cx+(along?offset:0),ground+.05+gateHeight/2,cz+(along?0:offset),
        along?.013:.086,gateHeight*.96,along?.086:.013);
    }
  }
  for (const [key, list] of boxes) {
    const geometry = new THREE.BoxGeometry(1, 1, 1);
    const material = key === 'clear_glass' ? mat(key, {transparent:true, opacity:.24, depthWrite:false, roughness:.1})
      : key === 'glass' ? mat(key, {roughness: .2, metalness: .3}) : mat(key);
    const mesh = new THREE.InstancedMesh(geometry, material, list.length);
    list.forEach(([cx, cy, cz, sx, sy, sz, rot], i) => mesh.setMatrixAt(i, matrix.compose(new THREE.Vector3(cx, cy, cz),
      q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), rot), new THREE.Vector3(Math.max(1e-3, sx), Math.max(1e-3, sy), Math.max(1e-3, sz)))));
    mesh.instanceMatrix.needsUpdate = true;
    mesh.name = 'PQ_SITE_' + key.toUpperCase(); mesh.castShadow = !['line', 'area', 'plot_edge', 'plot', 'yard', 'paving', 'parking', 'lawn', 'clear_glass'].includes(key); mesh.receiveShadow = true; mesh.frustumCulled = false;
    tag(mesh); mesh.userData.sitePart = key;
    owned.push(geometry); root.add(mesh); triangles += 12 * list.length;
  }
  // The water: a gradient from the coping's edge to the deep middle, so the flat face reads as a basin.
  if (layout.pools.length) {
    const canvas = typeof document !== 'undefined' ? document.createElement('canvas') : null;
    let map = null;
    if (canvas?.getContext) {
      canvas.width = canvas.height = 64; const g = canvas.getContext('2d');
      const grad = g.createRadialGradient(32, 32, 4, 32, 32, 44); grad.addColorStop(0, '#1f7fa6'); grad.addColorStop(1, '#7fd0e4');
      g.fillStyle = grad; g.fillRect(0, 0, 64, 64);
      map = new THREE.CanvasTexture(canvas); map.colorSpace = THREE.SRGBColorSpace; owned.push(map);
    }
    const water = new THREE.MeshStandardMaterial({color: map ? '#ffffff' : SITE_SURFACES.water, map, roughness: .08, metalness: .1});
    owned.push(water);
    for (const p of layout.pools) {
      const [x, z, w, d] = p.rect, geometry = new THREE.PlaneGeometry(w, d);
      const mesh = new THREE.Mesh(geometry, water);
      mesh.rotation.x = -Math.PI / 2; mesh.position.set(x + w / 2, waterline.get(p), z + d / 2);
      mesh.name = 'PQ_SITE_WATER'; mesh.receiveShadow = true; tag(mesh); mesh.userData.sitePart = 'water';
      owned.push(geometry); root.add(mesh); triangles += 2;
    }
  }
  const instances = (key, geometry, material, list) => {
    const mesh = new THREE.InstancedMesh(geometry, material, list.length);
    list.forEach(([x,y,z,sx,sy,sz,angle=0], i) => mesh.setMatrixAt(i,
      matrix.compose(new THREE.Vector3(x,y,z), q.setFromAxisAngle(new THREE.Vector3(0,1,0), angle), new THREE.Vector3(sx,sy,sz))));
    mesh.instanceMatrix.needsUpdate = true;
    mesh.name = 'PQ_SITE_' + key.toUpperCase(); mesh.castShadow = true; mesh.receiveShadow = true; mesh.frustumCulled = false;
    tag(mesh); mesh.userData.sitePart = key;
    owned.push(geometry); root.add(mesh); triangles += (geometry.index ? geometry.index.count : geometry.attributes.position.count) / 3 * list.length;
  };
  for (const tone of ['car_white','car_dark']) {
    const cars = layout.cars.filter(c => c.tone === tone);
    if (cars.length) instances(tone, saloon(SITE_SURFACES[tone]),
      mat('vehicle',{color:0xffffff, vertexColors:true, metalness:.25, roughness:.32, side:THREE.DoubleSide}),
      cars.map(c => [c.x, ground+.04, c.z, c.wide/1.85, Math.min(1,c.len/4.5), c.len/4.5, c.along==='z'?0:Math.PI/2]));
  }
  const palms = layout.trees.filter(t=>t.palm), trees = layout.trees.filter(t=>!t.palm);
  if (palms.length) instances('palm', palmCrown(), mat('palm',{color:0xffffff, vertexColors:true, side:THREE.DoubleSide}),
    palms.map((t,i)=>[t.x, ground+t.h, t.z, t.crown*1.25, t.crown, t.crown*1.25, i*2.4]));
  if (layout.trees.length) instances('trunk', new THREE.CylinderGeometry(.09,.16,1,8), mat('trunk'),
    layout.trees.map(t=>{
      const height=t.palm?t.h:t.h-t.crown*.62;
      return [t.x,ground+height/2,t.z,1,height,1];
    }));
  if (trees.length) instances('leaf', broadleaf(), leafMaterial(mat('leaf',{color:0xffffff,vertexColors:true,side:THREE.DoubleSide})),
    trees.map((t,i)=>[t.x,ground+t.h,t.z,t.crown,t.crown*.9,t.crown,i*2.4]));
  if (layout.shrubs.length) instances('shrub', broadleaf(true), leafMaterial(mat('shrub',{color:0xffffff,vertexColors:true,side:THREE.DoubleSide})),
    layout.shrubs.map((s,i)=>[s.x,ground+.3+s.r*.56,s.z,s.r,s.r*.8,s.r,i*2.4]));
  const counts = siteCounts(layout);
  root.userData.acs_site_band = {...counts, drawn: {...layout.drawn}, skipped: layout.skipped.slice(), triangles: Math.round(triangles)};
  return {group: root, counts, triangles: Math.round(triangles), layout,
    dispose() { root.removeFromParent(); for (const item of owned) item.dispose(); for (const mesh of root.children) mesh.dispose?.(); }};
}
