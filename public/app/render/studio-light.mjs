/* The light of the studio (the visitor's page and the member's workspace on the same engine).

   render/realism.mjs holds the light itself: the room light, the sky, and the refinement that
   draws soft shadows while the view rests. It was used by the approved version's own viewer only;
   the studio drew every building in one even light, so a furnished room had no shadow under its
   sofa (owner, 2026-12-23: the pictures' soft light). This module fits it to the studio:

   - inside a room (the interior view and the walk) the room's own light takes the place of the
     bright studio light, and the lights that filled every shadow go down;
   - the soft light and shadows of the room are kept in it (render/room-volume.mjs), so a view that
     moves has them as well (owner, 2026-12-24);
   - while the view rests, the shadows of the sun, the sky and the room are drawn finer;
   - outside, the same refinement softens the shadows of the building, its canopies and its trees.

   A device with a software renderer, or too small for it, keeps the plain light it had. The
   picture only: nothing in the model, the plan or a file changes. */
import * as THREE from 'three';
import { GOLDEN } from './cinema.mjs';
import { createRefiner, createSky, realismTier } from './realism.mjs';
import { createRoomVolume, SLOTS } from './room-volume.mjs';

const EMPTY = { state: 'off', samples: 0 }, BESIDE = 4;   // metres: a room this near is lit before the eye is in it

/* The rooms of the storey a point is on, the one that holds it first and then the nearest within
   `reach` metres, each a box clear of the ceiling. The first is null when no room holds the point. */
export function roomsAround(building, at, reach = 0) {
  for (const level of building?.levels || []) {
    if (level?.kind === 'roof') continue;
    const index = Number.isInteger(level?.index) ? level.index : 0;
    const base = Number.isFinite(level?.elevation) ? level.elevation : index * (building.floor_height || 3.2);
    const top = base + (Number(level?.height) || Number(building.floor_height) || 3.2);
    if (!(at.y > base && at.y < top)) continue;
    let best = null; const all = [];
    for (const room of building.floors?.[level.template]?.rooms || []) {
      const [x, z, w, d] = Array.isArray(room?.rect) ? room.rect.map(Number) : [];
      if (!(w > 0 && d > 0)) continue;
      const far = Math.hypot(Math.max(x - at.x, 0, at.x - x - w), Math.max(z - at.z, 0, at.z - z - d));
      if (far > reach) continue;
      const one = { far, area: w * d, box: new THREE.Box3(new THREE.Vector3(x, base, z), new THREE.Vector3(x + w, Math.min(top - .22, base + (Number(room.height) || 99)), z + d)) };
      all.push(one); if (!far && (!best || one.area < best.area)) best = one;
    }
    if (best || reach) return [best?.box || null, ...all.filter(one => one !== best).sort((a, b) => a.far - b.far).map(one => one.box)];
  }
  return [null];
}
/* The room of the drawn building that holds a point: its box, clear of the ceiling. */
export const roomAround = (building, at) => roomsAround(building, at)[0];

/* A hall is lit about the eye, not evenly over its whole floor: the part within `reach` metres. */
export function litPart(box, at, reach = 14) {
  const out = box.clone();
  for (const k of ['x', 'z']) {
    if (box.max[k] - box.min[k] <= reach * 2) continue;
    const mid = Math.min(box.max[k] - reach, Math.max(box.min[k] + reach, at[k]));
    out.min[k] = mid - reach; out.max[k] = mid + reach;
  }
  return out;
}

export const STUDIO_LIGHT = {
  // the share of the even light left while the refinement samples the room's own light
  keep: .46, level: 1.45,
  // what a room's surfaces pass about it: warm, its walls lit nearly as its ceiling
  radiance: { ceiling: [.60, .575, .54], wall: [.70, .665, .615], floor: [.46, .43, .39] },
  warm: 0xffeed6,   // the colour of the sun
  room: { exposure: 1.2, fill: .08, sun: 4.2 },
  // outside the sky lights the shade and the sun draws the building: the even lights go down
  outside: { exposure: .74, fill: .24, sun: 6.4 },
  // the cinematic tour's late afternoon: the camera opens up for the low sun, and it is amber
  golden: { warm: 0xffcc94, room: { exposure: 1.16, fill: .08, sun: 5.6 }, outside: { exposure: .8, fill: .16, sun: 8 } },
};

// A shadow is read this far off its surface: by the size of one point of the shadow map, which grows
// with the building. The page's own setting suits a villa; a factory's roof under a low sun shaded
// itself in rings.
export const shadowOffset = shadow => {
  const c = shadow?.camera, n = shadow?.mapSize?.x;
  return c && n ? Math.min(.15, (c.right - c.left) / n * 1.6) || 0 : 0;
};

/* A word for what is drawn and casts a shadow: it changes when a piece comes, goes, moves or is cut. */
export function drawnState(scene) {
  let n = 0, h = 17; const add = v => { h = Math.imul(h, 31) + v | 0; };
  scene.traverseVisible(o => {
    if (!o.isMesh || !o.castShadow) return; const m = o.matrixWorld.elements; n++;
    add(o.id); add(o.geometry.id); add(o.count || 0); add((m[12] + m[13] * 7 + m[14] * 31 + m[0] * 3) * 1e3);
    for (const plane of o.material?.clippingPlanes || []) add(plane.constant * 1e3);
  });
  return n + ':' + h;
}
/* A word for where the sun's shadows fall: its place, its aim and the part of the scene it covers. */
export const sunState = ({ position: p, target: { position: t }, castShadow, shadow }) => {
  const c = shadow?.camera || {};
  return [p.x, p.y, p.z, t.x, t.y, t.z, c.left, c.right, c.top, c.bottom, c.near, c.far, shadow?.mapSize?.x, castShadow].join();
};

export function createStudioLight({ renderer, scene, camera, sun, building, bounds, indoors, walking = () => false, night, canRun, tier: chosen = null }) {
  const tier = realismTier({ software: renderer.acsInitialQuality?.profile === 'SOFTWARE_CONSERVATIVE',
    override: chosen?.name || chosen, maxTextureSize: renderer.capabilities.maxTextureSize, webgl2: renderer.capabilities.isWebGL2 !== false });
  if (chosen?.refine && tier.refine) Object.assign(tier.refine, chosen.refine);   // tests on a software renderer
  if (!tier.refine) return { tier: tier.name, active: false, before() {}, after() {}, pause() {}, holding: () => false, inspect: () => EMPTY, dispose() {} };
  const sky = createSky(renderer, { sun: sun.position.clone().sub(sun.target.position), size: 128, clouds: false });
  const box = new THREE.Box3(), KEEP = { keep: STUDIO_LIGHT.keep, level: STUDIO_LIGHT.level }; let room = null, saved = null, at = null, drawn = '', known = '', cast = '', last = -1;
  const lights = scene.children.filter(o => o.isHemisphereLight);
  const refiner = createRefiner({ renderer, scene, camera, sun, bounds: box, lights, tier,
    canRun: () => !night() && canRun(),
    room: () => room ? { box: litPart(room, camera.position), ...KEEP } : null, sampling: on => volume?.sampling(on) });
  const volume = createRoomVolume({ renderer, scene, sun: () => way });
  // The sun is the page's: moved or dimmed there (the sun and shadow study), it is read again here.
  const way = new THREE.Vector3(), now = new THREE.Vector3(), eye = new THREE.Vector3(1e6); let ours = null;
  const aim = to => to.copy(sun.position).sub(sun.target.position).normalize(); aim(way);
  function follow() {
    const moved = aim(now).distanceToSquared(way) > 1e-4, dimmed = saved && sun.intensity !== ours;
    if (dimmed) saved.sun = sun.intensity;
    if (moved) { way.copy(now); sky.update(way); }
    if (saved && (moved || dimmed)) { const place = at; leave(); enter(place); }
  }
  // The light of a room, or of the open air, for as long as frames are drawn in it; what the page
  // had before comes back after.
  function enter(place) {
    if (at === place) return; leave(); at = place;
    saved = { environment: scene.environment, exposure: renderer.toneMappingExposure, sun: sun.intensity, tone: sun.color.getHex(), off: sun.shadow?.normalBias, lights: lights.map(l => [l, l.intensity]) };
    const golden = GOLDEN.value > 0, light = (golden ? STUDIO_LIGHT.golden : STUDIO_LIGHT)[place], low = golden ? 1 : Math.min(1, Math.max(0, way.y) / .5) * Math.min(1, sun.intensity / 1.4);
    scene.environment = place === 'room' ? sky.indoor(STUDIO_LIGHT.radiance) : sky.environment; renderer.toneMappingExposure = light.exposure;
    sun.intensity = place === 'room' ? light.sun : light.sun * low;   // a low sun is a weak one
    ours = sun.intensity; if (sun.shadow) sun.shadow.normalBias = Math.max(saved.off || 0, shadowOffset(sun.shadow));
    sun.color.setHex(golden ? STUDIO_LIGHT.golden.warm : STUDIO_LIGHT.warm);
    for (const [l, value] of saved.lights) l.intensity = value * light.fill;
  }
  /* The sun's shadows of a building that stands still are drawn once, not again in every frame of a
     walk: every piece of it is drawn a second time for them. */
  function shadows() {
    scene.updateMatrixWorld();   // a piece just added or moved stands in its place only once the scene has been read
    drawn = drawnState(scene); const now = drawn + '|' + sunState(sun), map = renderer.shadowMap;
    // or when another part of the page has drawn with this renderer since our last frame
    if (now !== cast || map.autoUpdate && renderer.info.render.frame !== last) map.needsUpdate = true;
    map.autoUpdate = false; cast = now;
  }
  function leave() {
    volume?.show([]); if (!saved) return;
    scene.environment = saved.environment; renderer.toneMappingExposure = saved.exposure; sun.intensity = saved.sun; sun.color.setHex(saved.tone); if (sun.shadow) sun.shadow.normalBias = saved.off;
    for (const [light, value] of saved.lights) light.intensity = value;
    saved = at = null;
  }
  return {
    tier: tier.name, active: true,
    // Called before every live frame: what the canvas held is of an older view.
    // draws: false where another part of the page lights the frame itself (AR, a composer).
    before(draws = true) {
      refiner.invalidate(); if (!draws) { leave(); renderer.shadowMap.autoUpdate = true; return; }
      const near = !night() && indoors() ? roomsAround(building(), camera.position, BESIDE) : [null]; room = near[0];
      follow();
      if (night()) leave(); else enter(room ? 'room' : 'outside');
      shadows();
      if (night()) return;
      // from the step outside a door the rooms behind it have their light too, the one looked into first
      const lit = near.filter(Boolean);
      if (!room) { camera.getWorldDirection(now).multiplyScalar(BESIDE - .5).add(camera.position); lit.sort((a, b) => a.distanceToPoint(now) - b.distanceToPoint(now)); }
      // a view that jumped there wants it at once, as after a change in the room; a walk gathers it on the way
      const jumped = !walking() || known !== drawn || eye.distanceTo(camera.position) > 1.5; eye.copy(camera.position); known = drawn;
      if (lit.length) volume?.show(lit.slice(0, SLOTS).map(b => ({ box: b, ...KEEP })), drawn, jumped, !!room);
    },
    // Called after it: once the view rests, the refinement starts.
    after(moving) {
      last = renderer.info.render.frame;
      const b = bounds(); if (moving || night() || !(b?.r > 0)) return;
      box.min.copy(b.c).subScalar(b.r); box.max.copy(b.c).addScalar(b.r); refiner.schedule();
    },
    // Another part of the page draws with this renderer, or saves a picture of the view.
    pause() { refiner.invalidate(); leave(); renderer.shadowMap.autoUpdate = true; },
    // The canvas holds this view, drawn finer than one frame could draw it.
    holding: () => refiner.holding,
    inspect: () => ({ ...refiner.inspect(), room: !!room, light: at, kept: volume?.inspect() || null }),
    dispose() { refiner.dispose(); volume?.dispose(); leave(); renderer.shadowMap.autoUpdate = true; sky.dispose(); },
  };
}
