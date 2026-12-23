// The light inside the approved model, in Node without three (owner's walk, 2026-12-08): walking
// into a villa's ground-floor living room, the floor was blue and glossy and the walls a blue
// grey. The open sky's image light lit the rooms as it lights the outside: a polished slab
// mirrored its blue, every matt surface took it, and once refined (which keeps only part of the
// sky's image light and brings the rest through the openings) the room went darker and bluer.
// Inside a storey the view is now drawn in the room's own light (render/realism.mjs roomRadiance,
// createSky indoor), neutral, kept whole when refined; outside, and through the windows, the sky
// as before. ui/walk-rules.mjs viewLight decides, for every frame, from the eye and the ceilings
// the walk or the interior view draws. Measured on the approved pilot villa in Chromium (phone
// tier, walk, refined): the living-room floor 59,78,108 -> 161,160,157, its wall 89,94,102 ->
// 164,160,154; the outside unchanged. The values themselves are pinned in
// test_navigable_realism.mjs (three) and the walk in test_navigable_realism_browser.cjs.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { viewLight, interiorTop, PERSON_HEIGHT } from '../../public/app/ui/walk-rules.mjs';

let checks = 0;
const ok = (value, message) => { assert.ok(value, message); checks++; };
const eq = (actual, expected, message) => { assert.equal(actual, expected, message); checks++; };

// 1. Which light: a two-storey villa, the ground floor's plate 2.1..17.9 x 6..21 with a courtyard
//    left open (no floor over 12..16 x 16..21), the upper floor's plate (the viewer's slab
//    pieces) with the stairwell over the stair rising from the ground floor (8.8..11.4 x 15.78..19.5).
{
  const ground = { shown: true, y0: -0.3, y1: 3.3, rects: [[2.1, 6, 17.9, 16], [2.1, 16, 12, 21], [16, 16, 17.9, 21]] };
  const upper = { shown: true, y0: 2.9, y1: 6.5, rects: [[2.1, 6, 17.9, 15.78], [2.1, 15.78, 8.8, 21], [8.8, 15.78, 11.4, 19.5]] };
  const storeys = [ground, upper];
  const eye = (x, y, z) => ({ x, y, z });
  eq(viewLight(eye(5.5, 1.6, 17.5), storeys), 'room', 'in the ground-floor living room: the room\'s own light');
  eq(viewLight(eye(15.1, 1.6, 14.3), storeys), 'room', 'in its corridor');
  eq(viewLight(eye(4, 4.8, 18), storeys), 'room', 'in an upper bedroom');
  eq(viewLight(eye(10, 3.1, 17.5), storeys), 'room', 'on the stair between two storeys: still inside (the bands overlap)');
  eq(viewLight(eye(10, 4.6, 17.5), storeys), 'room', 'up the stairwell of the upper storey');
  eq(viewLight(eye(14, 1.6, 18.5), storeys), 'sky', 'in the open courtyard: the sky');
  eq(viewLight(eye(5, 1.6, 27.6), storeys), 'sky', 'on the pool deck outside: the sky');
  eq(viewLight(eye(5, 7.6, 10), storeys), 'sky', 'on the roof, above the top ceiling: the sky');
  eq(viewLight(eye(5, 1.6, 2), storeys), 'sky', 'before the entrance door, where the walk starts: the sky');
  // From outside the house no ceiling is drawn (the exterior, aerial and street views, the cut).
  eq(viewLight(eye(5.5, 1.6, 17.5), storeys.map((s) => ({ ...s, shown: false }))), 'sky', 'with no ceiling drawn the view is lit as from outside');
  // One storey chosen for the interior view: only its ceiling is drawn.
  eq(viewLight(eye(4, 4.8, 10), [{ ...ground, shown: false }, upper]), 'room', 'the chosen upper storey');
  eq(viewLight(eye(5.5, 1.6, 17.5), [{ ...ground, shown: false }, upper]), 'sky', 'a storey whose ceiling is not drawn is not inside');
  eq(viewLight(eye(5.5, 1.6, 17.5), []), 'sky', 'a model too large for ceilings keeps the sky');
  eq(viewLight(eye(5.5, 1.6, 17.5), undefined), 'sky', 'and so does a model without storeys');
  // The slab in pieces: where two meet is over the floor (the courtyard villa's hall, on the
  // entrance's centre line, x 12.5 between its slab pieces 10.5..12.5 and 12.5..14.5: read as
  // outside, its floor stayed blue). Just beyond the plate is outside.
  const pieces = { shown: true, y0: -0.3, y1: 3.9, rects: [[10.5, 6, 12.5, 14], [12.5, 6, 14.5, 14]] };
  eq(viewLight(eye(12.5, 1.6, 7.82), [pieces]), 'room', 'on the seam between two slab pieces: inside');
  eq(viewLight(eye(12.5, 1.6, 6), [pieces]), 'room', 'and on the plate\'s edge (a doorway in its wall)');
  eq(viewLight(eye(12.5, 1.6, 5.9), [pieces]), 'sky', 'a step before it: outside');
  eq(viewLight(eye(2.05, 1.6, 17.5), storeys), 'sky', 'just beyond the plate: not over it');
}

// 2. The approved viewer draws every frame, and every one-frame still, in the light viewLight
//    chooses, from the ceilings it draws; the room light is the sky's own size, made once.
{
  const viewer = readFileSync(new URL('../../public/app/ui/approved-viewer.mjs', import.meta.url), 'utf8');
  const realism = readFileSync(new URL('../../public/app/render/realism.mjs', import.meta.url), 'utf8');
  const body = (source, from, to) => { const a = source.indexOf(from); ok(a >= 0, 'found: ' + from); const b = source.indexOf(to, a + from.length); return source.slice(a, b > a ? b : a + 2000); };
  ok(/import \{[^}]*\bviewLight\b[^}]*\} from '\.\/walk-rules\.mjs';/.test(viewer), 'the viewer takes viewLight from the walks\' shared rules');
  const light = body(viewer, 'function light(){', '\n  }');
  ok(/viewLight\(camera\.position,ceilingLayers\.map\(layer=>\(\{\.\.\.layer\.userData\.indoors,shown:layer\.visible\}\)\)\)/.test(light), 'it asks from the eye and the ceilings drawn (their storeys)');
  ok(/scene\.environment=chosen==='room'\?sky\.indoor\(\):sky\.environment/.test(light), 'the room light inside, the sky\'s outside');
  ok(/telemetry\.presentation\.realism\.light=chosen/.test(light), 'and says which (inspect().presentation.realism.light)');
  const paint = body(viewer, 'function paint(moving){', 'refiner.schedule();');
  ok(paint.indexOf('light();') >= 0 && paint.indexOf('light();') < paint.indexOf('renderer.render(scene,camera)'), 'every frame chooses its light before it is drawn');
  const still = body(viewer, 'container.acsStill=(ratio,read)=>{', '\n  };');
  ok(still.includes('drawAtScale(camera,bounds,') &&
    still.includes('light();renderer.render(scene,camera);return read(canvas);') &&
    still.includes('finally{renderer.setPixelRatio(before);render();}'),
    'the still uses the room light at capture scale, then restores the view');
  ok(/onStart:\(\)=>\{refiner\.pause\(\);stopWalk\(null\);[^\n]*light\(\);/.test(viewer), '«لقطة عالية الجودة» after the walk it ends');
  ok(/if\(skyToo\)\{sky\.update\(direction\);light\(\);\}/.test(viewer), 'a new sun hour keeps the light the view is in');
  ok(/layer\.userData\.indoors=\{y0:floorTop-\.3,y1:top\+\.3,rects:\[\.\.\.boxes\.map\(box=>\[box\.min\.x,box\.min\.z,box\.max\.x,box\.max\.z\]\),\.\.\.arriving\.map\(v=>v\.slice\(0,4\)\)\]\};/.test(viewer),
    'a storey is inside over its floors and its stairwell, a little beyond its floor and ceiling');
  const sky = body(realism, 'export function createSky(', '\n  return sky.update(');
  ok(/indoor\(light=ROOM_LIGHT\)\{/.test(sky) && /new Uint16Array\(width\*height\*4\)/.test(sky.slice(sky.indexOf('indoor(light=ROOM_LIGHT){'))), 'the room light is an image of the sky\'s own size (no new shader when the light changes)');
  ok(/room=pmrem\.fromEquirectangular\(image\);image\.dispose\(\);/.test(sky) && /if\(!room\)/.test(sky), 'made once, the first time a view is inside');
  ok(/room\.texture\.userData\.acsRoomLight=true;room\.texture\.userData\.acsSkyKeep=1;/.test(sky), 'marked as the room\'s light, kept whole when refined');
  ok(/room\?\.dispose\(\)/.test(sky), 'and disposed with the sky');
  ok(/const kept=inside\?inside\.keep:scene\.environment\?\.userData\?\.acsSkyKeep;\s*\n\s*for\(const \[material,value\] of saved\.env\)material\.envMapIntensity=value\*\(kept\?\?material\.userData\.acsSkyKeep\?\?SKY_KEEP\);/.test(realism),
    'a refined frame keeps the room light whole, and the open sky\'s in part as before');
}

// 4. Where the interior view stands (live, 2026-12-08, the owner's warehouse): an open zone with
//    nothing drawn in it is only its floor slab, so the eye stood 0.25 m above it, the lamp on the
//    floor. A room lower than a person takes its storey's top: the eye 1.6 m up, as in a walled room.
{
  eq(PERSON_HEIGHT, 1.8, 'a person\'s height');
  const slab = { min: -0.2, max: 0 };                       // the open zone: its slab alone
  const top = interiorTop(slab.min, slab.max, 10);           // a 10 m warehouse storey
  eq(top, 10, 'an empty open zone is as tall as its storey');
  const eye = (min, max) => min + Math.min(1.6, Math.max(.25, (max - min) * .6));   // the viewer's own rule
  ok(Math.abs(eye(slab.min, top) - 1.4) < 1e-9, 'the eye 1.6 m above the slab\'s underside, 1.4 m over its top (was 0.05)');
  eq(interiorTop(-0.2, 3, 3.2), 3, 'a walled room keeps its own height');
  eq(interiorTop(-0.2, 1.2, 10), 10, 'a zone with only low things in it (1.2 m) takes its storey too');
  eq(interiorTop(-0.2, 0, 1), 0, 'a storey shorter than a person above the floor (a roof slab) changes nothing');
  eq(interiorTop(-0.2, 0, undefined), 0, 'no storey known: as before');
  eq(interiorTop(-0.2, 0, NaN), 0, 'no storey height: as before');
  const viewer = readFileSync(new URL('../../public/app/ui/approved-viewer.mjs', import.meta.url), 'utf8');
  ok(/import \{[^}]*\binteriorTop\b[^}]*\} from '\.\/walk-rules\.mjs';/.test(viewer), 'the viewer takes interiorTop from the walks\' shared rules');
  ok(viewer.includes("const r=room.box.clone();r.max.y=interiorTop(r.min.y,r.max.y,levels.get(room.identity.level)?.max.y);const rs=r.getSize(new THREE.Vector3());"),
    'the interior view frames the room up to that top, on a copy (the room\'s own box is kept for selection and the walk)');
  ok(/const eye=r\.min\.y\+Math\.min\(1\.6,Math\.max\(\.25,rs\.y\*\.6\)\)/.test(viewer), 'the eye rule the check above mirrors');
}

console.log('room light: ' + checks + ' checks passed');
