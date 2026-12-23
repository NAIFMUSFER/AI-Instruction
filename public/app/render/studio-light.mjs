/* The light of the studio (the visitor's page and the member's workspace on the same engine).

   render/realism.mjs holds the light itself: the room light, the sky, and the refinement that
   draws soft shadows while the view rests. It was used by the approved version's own viewer only;
   the studio drew every building in one even light, so a furnished room had no shadow under its
   sofa (owner, 2026-12-23: the pictures' soft light). This module fits it to the studio:

   - inside a room (the interior view and the walk) the room's own light takes the place of the
     bright studio light, and the lights that filled every shadow go down;
   - while the view rests, the shadows of the sun, the sky and the room are drawn soft;
   - outside, the same refinement softens the shadows of the building, its canopies and its trees.

   A device with a software renderer, or too small for it, keeps the plain light it had. The
   picture only: nothing in the model, the plan or a file changes. */
import * as THREE from 'three';
import { createRefiner, createSky, realismTier } from './realism.mjs';

const EMPTY = { state: 'off', samples: 0 };

/* The room of the drawn building that holds a point: its box, clear of the ceiling. */
export function roomAround(building, at) {
  for (const level of building?.levels || []) {
    if (level?.kind === 'roof') continue;
    const index = Number.isInteger(level?.index) ? level.index : 0;
    const base = Number.isFinite(level?.elevation) ? level.elevation : index * (building.floor_height || 3.2);
    const top = base + (Number(level?.height) || Number(building.floor_height) || 3.2);
    if (!(at.y > base && at.y < top)) continue;
    let best = null;
    for (const room of building.floors?.[level.template]?.rooms || []) {
      const [x, z, w, d] = Array.isArray(room?.rect) ? room.rect.map(Number) : [];
      if (!(w > 0 && d > 0) || at.x < x || at.x > x + w || at.z < z || at.z > z + d) continue;
      const height = Math.min(top - .22, base + (Number(room.height) || 99));
      if (!best || w * d < best.w * best.d) best = { x, z, w, d, base, height };
    }
    if (best) return new THREE.Box3(new THREE.Vector3(best.x, best.base, best.z), new THREE.Vector3(best.x + best.w, best.height, best.z + best.d));
  }
  return null;
}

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
  keep: .46, level: 1.05,
  // what a room's surfaces pass about it: warm, its walls lit nearly as its ceiling
  radiance: { ceiling: [.60, .575, .54], wall: [.70, .665, .615], floor: [.46, .43, .39] },
  room: { exposure: 1.08, fill: .08, sun: 3.6 },
  outside: { fill: .55 },
};

export function createStudioLight({ renderer, scene, camera, sun, hemispheres, building, bounds, indoors, night, canRun, tier: chosen = null }) {
  const tier = realismTier({ software: renderer.acsInitialQuality?.profile === 'SOFTWARE_CONSERVATIVE',
    override: chosen?.name || chosen, maxTextureSize: renderer.capabilities.maxTextureSize, webgl2: renderer.capabilities.isWebGL2 !== false });
  if (chosen?.refine && tier.refine) Object.assign(tier.refine, chosen.refine);   // tests on a software renderer
  if (!tier.refine) return { tier: tier.name, active: false, before() {}, after() {}, pause() {}, holding: () => false, inspect: () => EMPTY, dispose() {} };
  const sky = createSky(renderer, { sun: sun.position.clone().sub(sun.target.position), size: 128, clouds: false });
  const box = new THREE.Box3(); let room = null, saved = null;
  const lights = hemispheres();
  const refiner = createRefiner({ renderer, scene, camera, sun, bounds: box, lights, tier,
    canRun: () => !night() && canRun(),
    room: () => room ? { box: litPart(room, camera.position), keep: STUDIO_LIGHT.keep, level: STUDIO_LIGHT.level } : null });
  // The light of a room for as long as frames are drawn in it, and what it was before after.
  function enter() {
    if (saved) return;
    saved = { environment: scene.environment, exposure: renderer.toneMappingExposure, sun: sun.intensity, lights: lights.map(l => [l, l.intensity]) };
    scene.environment = sky.indoor(STUDIO_LIGHT.radiance); renderer.toneMappingExposure = STUDIO_LIGHT.room.exposure; sun.intensity = STUDIO_LIGHT.room.sun;
    for (const [light, value] of saved.lights) light.intensity = value * STUDIO_LIGHT.room.fill;
  }
  function leave() {
    if (!saved) return;
    scene.environment = saved.environment; renderer.toneMappingExposure = saved.exposure; sun.intensity = saved.sun;
    for (const [light, value] of saved.lights) light.intensity = value;
    saved = null;
  }
  return {
    tier: tier.name, active: true,
    // Called before every live frame: what the canvas held is of an older view.
    before() {
      refiner.invalidate();
      room = !night() && indoors() ? roomAround(building(), camera.position) : null;
      if (room) enter(); else leave();
    },
    // Called after it: once the view rests, the refinement starts.
    after(moving) {
      const b = bounds(); if (moving || night() || !b || b.isEmpty()) return;
      box.copy(b); refiner.schedule();
    },
    // Another part of the page draws with this renderer, or saves a picture of the view.
    pause() { refiner.invalidate(); leave(); },
    // The canvas holds this view, drawn finer than one frame could draw it.
    holding: () => refiner.holding,
    inspect: () => ({ ...refiner.inspect(), room: !!room }),
    dispose() { refiner.dispose(); leave(); sky.dispose(); },
  };
}
