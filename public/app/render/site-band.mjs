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
import { groundRooms, siteBandLayout, siteCounts, siteKind, siteNote } from '../core/site-plan.mjs';
export { groundRooms, siteBandLayout, siteKind, siteNote };

export const WALL_H = 2.4, WALL_T = .2, GATE_H = 2.2;
// Surface colours: render/realism.mjs PBR_PRESETS where it has the surface (paving, coping,
// wood_deck, water, grass), so the two viewers agree.
export const SITE_SURFACES = {
  plot: '#e4d9c4', yard: '#cdbfa5', paving: '#d3c9b5', porch: '#e6ddcc', parking: '#b8b1a5',
  lawn: '#7da35a', soil: '#6b4f35', kerb: '#cfc3ad', coping: '#ece5d6', wood: '#9c6d47',
  water: '#3fa2c2', wall: '#e8dcc6', cap: '#d4c3a6', gate: '#3b3530', line: '#f4f3ee',
  trunk: '#7d6248', leaf: '#4d7a3a', shrub: '#5f8f45', car_white: '#eeeeec', car_dark: '#40474f', glass: '#26323b', tyre: '#1f1f1f',
};
/** The band itself: {group, counts, triangles, layout, dispose()}. ground: the ground's top
 *  (the viewer's ground plane), floor: the lowest storey's floor top. */
export function createSiteBand(layout, {ground = -.1, floor = 0} = {}) {
  const root = new THREE.Group();
  root.name = 'PQ_SITE_BAND';
  const tag = node => Object.assign(node.userData, {presentation_context: true, visual_only: true, presentationOnly: true});
  tag(root);
  const owned = [], mats = new Map(), matrix = new THREE.Matrix4(), q = new THREE.Quaternion();
  const mat = (key, extra = {}) => {
    if (!mats.has(key)) { const m = new THREE.MeshStandardMaterial({color: SITE_SURFACES[key], roughness: .85, metalness: 0, ...extra}); mats.set(key, m); owned.push(m); }
    return mats.get(key);
  };
  const boxes = new Map();   // material key -> [[cx, cy, cz, sx, sy, sz, rotY]]
  const box = (key, cx, cy, cz, sx, sy, sz, rot = 0) => { if (!boxes.has(key)) boxes.set(key, []); boxes.get(key).push([cx, cy, cz, sx, sy, sz, rot]); };
  const base = f => f ? floor : ground;
  let triangles = 0;
  for (const s of layout.surfaces) {
    const [x, z, w, d] = s.rect, y0 = base(s.floor), key = {plot: 'plot', yard: 'yard', paving: 'paving', porch: 'porch', parking: 'parking', lawn: 'lawn', wood: 'wood', planter: 'kerb'}[s.kind];
    if (s.kind === 'planter') {
      const t = Math.min(.12, w / 4, d / 4);
      box('kerb', x + w / 2, y0 + s.top / 2, z + t / 2, w, s.top, t); box('kerb', x + w / 2, y0 + s.top / 2, z + d - t / 2, w, s.top, t);
      box('kerb', x + t / 2, y0 + s.top / 2, z + d / 2, t, s.top, d - 2 * t); box('kerb', x + w - t / 2, y0 + s.top / 2, z + d / 2, t, s.top, d - 2 * t);
      box('soil', x + w / 2, y0 + s.top - .06, z + d / 2, w - 2 * t, .08, d - 2 * t);
      continue;
    }
    // a deck's top is a level of its own (the floor's datum, as staging-plan sets its pieces on it)
    const t = s.kind === 'wood' ? Math.max(.02, s.top - y0) : s.top;
    box(key, x + w / 2, y0 + t / 2, z + d / 2, w, t, d);
  }
  for (const [x, z, w, d] of layout.lines) box('line', x + w / 2, ground + .046, z + d / 2, w, .012, d);
  for (const p of layout.pools) {
    const [x, z, w, d] = p.rect, y0 = base(p.floor), c = p.coping;
    box('coping', x + w / 2, y0 + .085, z - c / 2, w + 2 * c, .05, c); box('coping', x + w / 2, y0 + .085, z + d + c / 2, w + 2 * c, .05, c);
    box('coping', x - c / 2, y0 + .085, z + d / 2, c, .05, d); box('coping', x + w + c / 2, y0 + .085, z + d / 2, c, .05, d);
  }
  for (const seg of layout.wall) {
    const len = seg.b - seg.a, mid = (seg.a + seg.b) / 2, inward = seg.side === 'S' || seg.side === 'E' ? -WALL_T / 2 : WALL_T / 2;
    const [cx, cz, sx, sz] = seg.axis === 'x' ? [mid, seg.fixed + inward, len, WALL_T] : [seg.fixed + inward, mid, WALL_T, len];
    box('wall', cx, ground + WALL_H / 2, cz, sx, WALL_H, sz);
    box('cap', cx, ground + WALL_H + .03, cz, seg.axis === 'x' ? sx : sx + .1, .06, seg.axis === 'x' ? sz + .1 : sz);
  }
  for (const p of layout.piers) {
    const inward = p.side === 'S' || p.side === 'E' ? -WALL_T / 2 : WALL_T / 2;
    const [cx, cz] = p.axis === 'x' ? [p.at, p.fixed + inward] : [p.fixed + inward, p.at];
    box('cap', cx, ground + (WALL_H + .15) / 2, cz, .36, WALL_H + .15, .36);
  }
  for (const g of layout.gates) {
    if (!g.side) continue;   // a gate inside the plot is drawn on the plan only
    const len = g.b - g.a, mid = (g.a + g.b) / 2, inward = g.side === 'S' || g.side === 'E' ? -WALL_T / 2 : WALL_T / 2;
    const [cx, cz, sx, sz] = g.axis === 'x' ? [mid, g.fixed + inward, len - .1, .08] : [g.fixed + inward, mid, .08, len - .1];
    box('gate', cx, ground + .05 + GATE_H / 2, cz, sx, GATE_H, sz);
    box('cap', cx, ground + GATE_H + .1, cz, g.axis === 'x' ? sx : .14, .08, g.axis === 'x' ? .14 : sz);
  }
  for (const car of layout.cars) {
    const rot = car.along === 'z' ? 0 : Math.PI / 2, y = ground + .04;
    const along = (u, v) => car.along === 'z' ? [car.x + v, car.z + u] : [car.x + u, car.z + v];
    box(car.tone, car.x, y + .5, car.z, car.wide, .62, car.len, rot);
    // the cabin: a band of glass under a roof in the body's colour
    const [gx, gz] = along(-.1, 0);
    box('glass', gx, y + .96, gz, car.wide - .18, .3, car.len * .5, rot);
    box(car.tone, gx, y + 1.14, gz, car.wide - .26, .07, car.len * .44, rot);
    for (const [u, v] of [[-.32, -.5], [-.32, .5], [.32, -.5], [.32, .5]]) {
      const [wx, wz] = along(u * car.len, v * (car.wide - .1));
      box('tyre', wx, y + .33, wz, .24, .66, .66, rot);
    }
  }
  for (const [key, list] of boxes) {
    const geometry = new THREE.BoxGeometry(1, 1, 1), material = key === 'glass' ? mat(key, {roughness: .2, metalness: .3}) : mat(key);
    const mesh = new THREE.InstancedMesh(geometry, material, list.length);
    list.forEach(([cx, cy, cz, sx, sy, sz, rot], i) => mesh.setMatrixAt(i, matrix.compose(new THREE.Vector3(cx, cy, cz),
      q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), rot), new THREE.Vector3(Math.max(1e-3, sx), Math.max(1e-3, sy), Math.max(1e-3, sz)))));
    mesh.instanceMatrix.needsUpdate = true;
    mesh.name = 'PQ_SITE_' + key.toUpperCase(); mesh.castShadow = !['line', 'plot', 'yard', 'paving', 'parking', 'lawn'].includes(key); mesh.receiveShadow = true; mesh.frustumCulled = false;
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
      mesh.rotation.x = -Math.PI / 2; mesh.position.set(x + w / 2, base(p.floor) + .075, z + d / 2);
      mesh.name = 'PQ_SITE_WATER'; mesh.receiveShadow = true; tag(mesh); mesh.userData.sitePart = 'water';
      owned.push(geometry); root.add(mesh); triangles += 2;
    }
  }
  // Trees and shrubs: a trunk and a crown each, instanced.
  const plants = [
    ['trunk', new THREE.CylinderGeometry(.12, .2, 1, 6), layout.trees.map(t => [t.x, ground + t.h * (t.palm ? .5 : .35), t.z, 1, t.h * (t.palm ? 1 : .7), 1])],
    ['leaf', new THREE.IcosahedronGeometry(1, 0), layout.trees.map(t => [t.x, ground + t.h, t.z, t.crown * (t.palm ? 1.25 : 1), t.crown * (t.palm ? .45 : .9), t.crown * (t.palm ? 1.25 : 1)])],
    ['shrub', new THREE.IcosahedronGeometry(1, 0), layout.shrubs.map(s => [s.x, ground + .3 + s.r * .7, s.z, s.r, s.r * .8, s.r])],
  ];
  for (const [key, geometry, list] of plants) {
    if (!list.length) { geometry.dispose(); continue; }
    const mesh = new THREE.InstancedMesh(geometry, mat(key, {flatShading: key !== 'trunk'}), list.length);
    list.forEach(([cx, cy, cz, sx, sy, sz], i) => mesh.setMatrixAt(i, matrix.compose(new THREE.Vector3(cx, cy, cz), q.identity(), new THREE.Vector3(sx, sy, sz))));
    mesh.instanceMatrix.needsUpdate = true;
    mesh.name = 'PQ_SITE_' + key.toUpperCase(); mesh.castShadow = true; mesh.receiveShadow = true; mesh.frustumCulled = false;
    tag(mesh); mesh.userData.sitePart = key;
    owned.push(geometry); root.add(mesh); triangles += (geometry.index ? geometry.index.count : geometry.attributes.position.count) / 3 * list.length;
  }
  const counts = siteCounts(layout);
  root.userData.acs_site_band = {...counts, drawn: {...layout.drawn}, skipped: layout.skipped.slice(), triangles: Math.round(triangles)};
  return {group: root, counts, triangles: Math.round(triangles), layout,
    dispose() { root.removeFromParent(); for (const item of owned) item.dispose(); for (const mesh of root.children) mesh.dispose?.(); }};
}
