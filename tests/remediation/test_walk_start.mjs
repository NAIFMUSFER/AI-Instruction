// Launch round 5, in Node: where a walk begins (ui/walk-rules.mjs walkReach, walkHeading).
// The eye stays 60 cm back from what stands ahead of it (keepSight, guestKeepSight), so a walk
// that begins facing a wall nearer than that could not step forward, and nothing told the
// walker to turn. Every walk now begins able to walk ahead: it turns the least it must (in
// sixteenths of a turn) to a heading with WALK_ROOM to walk, each stride met as its own walk
// meets it; one with room ahead keeps its heading exactly; one boxed in faces the most open way.
// The browser walks (the designer's model on a computer and a phone, the approved model) are
// in test_walk_start_browser.cjs.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import * as THREE from 'three';
import { WALK_SPEED, WALK_ROOM, WALK_TURNS, WALK_ASIDE, walkReach, walkHeading, stepAside } from '../../public/app/ui/walk-rules.mjs';
import { keepSight, walkStep, boxAhead, WALK_SIGHT } from '../../public/app/ui/approved-viewer.mjs';
import { guestKeepSight, guestWalkStep, GUEST_WALK_SIGHT, GUEST_WALK_BODY } from '../../public/app/render/guest-presentation.mjs';

let checks = 0;
const ok = (value, message) => { assert.ok(value, message); checks++; };
const box = (x0, z0, x1, z1, y1 = 3) => new THREE.Box3(new THREE.Vector3(x0, 0, z0), new THREE.Vector3(x1, y1, z1));
const turnOf = (a, b) => Math.abs(Math.atan2(Math.sin(a - b), Math.cos(a - b)));
const EYE = 1.6;

// A stride as each walk takes it. The approved model's and the designer's (createWalker): the
// eye held back (keepSight over what stands above the eye), then the body (walkStep, r 0.28).
// The visitor's (startWalk, walkMove): guestKeepSight, then guestWalkStep.
const shared = boxes => {
  const tall = boxes.filter(b => b.max.y > EYE), ahead = (feet, dx, dz, far) => boxAhead(feet.x, feet.z, dx, dz, tall, far);
  return (at, to, yaw) => {
    const aim = keepSight(at, to, yaw, ahead); if (aim.blocked) return null;
    const next = walkStep(at, { x: aim.x, z: aim.z }, boxes, .28); return next.blocked ? null : { x: next.x, y: at.y, z: next.z };
  };
};
const guest = boxes => {
  const tall = boxes.filter(b => b.max.y > EYE);
  return (at, to, yaw) => {
    const aim = guestKeepSight(at, to, yaw, tall); if (aim.blocked) return null;
    const next = guestWalkStep(at, aim, boxes); return next.blocked ? null : next;
  };
};

// The rules kept: one pace, the eye 60 cm back, a walker 56 cm wide.
ok(WALK_SPEED === 1.6, 'one pace for the three walks: ' + WALK_SPEED);
ok(WALK_SIGHT === .6 && GUEST_WALK_SIGHT === .6, 'the eye 60 cm back from what stands ahead: ' + WALK_SIGHT + ' / ' + GUEST_WALK_SIGHT);
ok(GUEST_WALK_BODY === .28, 'the visitor\'s walker as wide as the others: ' + GUEST_WALK_BODY);
ok(WALK_ROOM > 0 && WALK_ROOM <= WALK_SIGHT && WALK_TURNS === 16, 'room to walk: ' + WALK_ROOM + ' m, sought in sixteenths of a turn');

// A room 4 x 4 m (inner faces x 0..4, z 0..4), walls 20 cm thick and 3 m tall.
const room = [box(-.2, -.2, 4.2, 0), box(-.2, 4, 4.2, 4.2), box(-.2, 0, 0, 4), box(4, 0, 4.2, 4)];
const wardrobe = box(2.6, 0, 4, .6, 2.2);   // along the north wall's east end, taller than the eye
for (const [name, make] of [['approved and designer (keepSight, walkStep)', shared], ['visitor (guestKeepSight, guestWalkStep)', guest]]) {
  // 1. Facing the north wall 30 cm off: W went nowhere. It turns, a quarter turn at most, the
  //    least it must (no smaller sixteenth has room), and from there walks WALK_ROOM and more.
  {
    const move = make(room), from = { x: 1, y: 0, z: .3 };
    ok(walkReach(from, 0, move) === 0, name + ': facing a wall 30 cm off, not a stride ahead');
    const yaw = walkHeading(from, 0, move), turned = turnOf(yaw, 0);
    ok(turned > 0 && turned <= Math.PI / 2 + 1e-9, name + ': it turns off the wall, a quarter turn at most: ' + yaw);
    ok(walkReach(from, yaw, move) >= WALK_ROOM - 1e-9, name + ': with room to walk the way it turned: ' + walkReach(from, yaw, move));
    for (let k = 1; k * 2 * Math.PI / WALK_TURNS < turned - 1e-9; k++)
      for (const side of [1, -1]) ok(walkReach(from, side * k * 2 * Math.PI / WALK_TURNS, move) < WALK_ROOM, name + ': no smaller turn has room (' + side * k + '/16)');
    // The place is kept: the walk turns its eye, never its feet.
    ok(from.x === 1 && from.z === .3, name + ': the start stays where it was');
    // Walked on that heading until it stops: the eye stands 60 cm back from what is ahead.
    let at = { ...from }, d = 0;
    for (let k = 0; k < 200; k++) {
      const next = move(at, { x: at.x - Math.sin(yaw) * .05, z: at.z - Math.cos(yaw) * .05 }, yaw); if (!next) break;
      d += Math.hypot(next.x - at.x, next.z - at.z); at = { x: next.x, y: 0, z: next.z };
    }
    const left = boxAhead(at.x, at.z, -Math.sin(yaw), -Math.cos(yaw), room, 9);
    ok(d > 2 && left >= WALK_SIGHT - .051, name + ': walked ' + d.toFixed(2) + ' m on and stopped ' + left.toFixed(2) + ' m short of the next wall');
  }
  // 2. A walk with room ahead keeps its heading exactly, whatever it is.
  for (const yaw of [0, .87, -2.2, Math.PI]) {
    const move = make(room), from = { x: 2, y: 0, z: 2 };
    ok(walkHeading(from, yaw, move) === yaw, name + ': the middle of the room, heading ' + yaw + ' kept');
  }
  // 3. Facing a wardrobe 40 cm off (taller than the eye): it turns too.
  {
    const move = make([...room, wardrobe]), from = { x: 3.3, y: 0, z: 1 };
    const yaw = walkHeading(from, 0, move);
    ok(walkReach(from, 0, move) === 0 && turnOf(yaw, 0) > 0 && walkReach(from, yaw, move) >= WALK_ROOM - 1e-9, name + ': facing a wardrobe, it turns to where it can walk: ' + yaw);
  }
  // 4. Boxed in (a closet 1.6 x 0.8 m, no way out a stride long): it faces the most open way.
  {
    const closet = [box(-.2, -.2, 1.8, 0), box(-.2, .8, 1.8, 1), box(-.2, 0, 0, .8), box(1.6, 0, 1.8, .8)];
    const move = make(closet), from = { x: .8, y: 0, z: .4 }, yaw = walkHeading(from, 0, move);
    const most = Math.max(...Array.from({ length: WALK_TURNS }, (_, k) => walkReach(from, k * 2 * Math.PI / WALK_TURNS, move)));
    ok(most < WALK_ROOM && Math.abs(walkReach(from, yaw, move) - most) < 1e-9 && most > walkReach(from, 0, move), name + ': boxed in, it faces the most open way (' + most.toFixed(2) + ' m at ' + yaw.toFixed(3) + ')');
  }
}
// 5. On stairs and floors: a stride's own floor (y) is carried on, and one that leaves the
//    heading (slides along a wall) is not taken for room ahead.
{
  const climb = (at, to) => ({ x: to.x, y: at.y + .02, z: to.z });
  ok(walkReach({ x: 0, y: 0, z: 0 }, 0, climb) >= WALK_ROOM - 1e-9, 'up a ramp, room ahead');
  const slide = (at, to) => ({ x: to.x + .1, y: at.y, z: at.z });   // sideways only
  ok(walkReach({ x: 0, y: 0, z: 0 }, 0, slide) === 0, 'a stride that only slides sideways is not room ahead');
}

// 6. The three walks begin by it (and nothing else of theirs changed: the place, the pace).
{
  const viewer = readFileSync(new URL('../../public/app/ui/approved-viewer.mjs', import.meta.url), 'utf8');
  const wiring = readFileSync(new URL('../../public/app/ui/workspace-ui-wiring.js', import.meta.url), 'utf8');
  const walker = viewer.slice(viewer.indexOf('function createWalker('), viewer.indexOf('function place(){', viewer.indexOf('function createWalker(')));
  ok(/yaw=walkHeading\(standing\(\),startYaw,stride\)/.test(walker), 'createWalker begins able to walk ahead (walkHeading)');
  ok(/keepSight\(at,to,heading,sight\)/.test(walker) && /collide\(at,\{x:aim\.x,z:aim\.z\}\)/.test(walker) && /ground\(next\.x,next\.z,at\.y\)/.test(walker), 'its strides met as step() meets them (keepSight, collide, the floors)');
  ok(/walker=createWalker\(\{camera,stage,canvas,start,yaw,speed:WALK_SPEED/.test(viewer), 'the approved model\'s «تجوّل» walks by createWalker at WALK_SPEED');
  ok(/walk=createWalker\(\{camera,stage,canvas,start:new THREE\.Vector3\(start\.x,walkFloor,start\.z\)/.test(viewer), 'the designer\'s «تجوّل بالداخل» walks by createWalker, from where it stood');
  const start = wiring.slice(wiring.indexOf('function startWalk(){'), wiring.indexOf('function stopWalk(){'));
  ok(/walkState\.yaw=walkHeading\(\{x:setup\.start\.x,y:setup\.feet,z:setup\.start\.z\},setup\.start\.yaw,stride\)/.test(start), 'the visitor\'s walk begins able to walk ahead (walkHeading)');
  ok(/guestKeepSight\(at,to,yaw,sight\)/.test(start) && /guestWalkStep\(at,aim,boxes\)/.test(start) && /camera\.position\.set\(setup\.start\.x, setup\.feet\+walkState\.eye, setup\.start\.z\)/.test(start), 'its strides met as walkMove meets them, from where it stood');
}
// 28 December 2026: the owner walked his own block of flats and never saw its stair. A console stood 4 cm
// into the straight way from the street door, and the walker stood against it for good. A walker stopped by
// a corner steps round it, as far as WALK_ASIDE to one side; a wall or a wider piece still stops the walk.
{
  ok(WALK_ASIDE === GUEST_WALK_BODY, 'half a body to one side, no more: ' + WALK_ASIDE);
  const passage = [box(-.7, -.1, -.6, 6), box(.8, -.1, .9, 6)];   // 1.4 m wide, along z
  // W held down for `steps` strides of 5 cm, straight on (dx, dz)
  const press = (walk, boxes, from, [dx, dz], steps = 140) => { let at = { ...from }, slow = 0;
    for (let k = 0; k < steps; k++) { const next = walk(at, { x: at.x + dx * .05, z: at.z + dz * .05 }, boxes);
      ok(!boxes.some(b => next.x + .28 > b.min.x + 1e-9 && next.x - .28 < b.max.x - 1e-9 && next.z + .28 > b.min.z + 1e-9 && next.z - .28 < b.max.z - 1e-9), 'never inside a thing');
      ok(Math.hypot(next.x - at.x, next.z - at.z) <= .05 + 1e-9, 'never faster than it walks'); if (next.blocked) slow++; at = { x: next.x, z: next.z }; }
    return { ...at, slow }; };
  for (const [name, walk] of [['approved and designer (walkStep)', walkStep], ['visitor (guestWalkStep)', guestWalkStep]]) {
    const table = box(.24, 2, .8, 3.1, .82);   // 4 cm into the body's straight way
    let end = press(walk, [...passage, table], { x: 0, z: 0 }, [0, 1]);
    ok(end.z > 6, name + ': past a table\'s corner, straight on: ' + end.z); ok(end.x < 0 && end.x >= -WALK_ASIDE, name + ': a little to the free side: ' + end.x);
    end = press(walk, [...passage, box(-.6, 2, -.24, 3.1)], { x: 0, z: 0 }, [0, 1]); ok(end.z > 6 && end.x > 0, name + ': or to the other');
    end = press(walk, [box(2, .24, 3.1, .8), box(-.1, -.7, 6, -.6)], { x: 0, z: 0 }, [1, 0]); ok(end.x > 6 && end.z < 0, name + ': and across the plan');
    end = press(walk, [box(-3, 2, 3, 2.2)], { x: 0, z: 0 }, [0, 1]); ok(end.z <= 1.72 + 1e-9 && end.x === 0, name + ': a wall stops it where it stands');
    end = press(walk, [box(-.5, 2, .5, 2.8, .8)], { x: 0, z: 0 }, [0, 1]); ok(end.z <= 1.72 + 1e-9 && end.x === 0, name + ': so does a table right ahead, wider than a step aside');
    end = press(walk, [...passage, box(-.06, 2, .8, 3.1)], { x: 0, z: 0 }, [0, 1]); ok(end.z <= 1.72 + 1e-9, name + ': and one that leaves no room for a person beside it');
    // along a wall at an angle it slides, as before: nothing is stepped round
    end = press(walk, [box(-9, 1, 9, 1.2)], { x: 0, z: 0 }, [Math.SQRT1_2, Math.SQRT1_2], 60); ok(end.x > 1.5 && end.z <= .72 + 1e-9, name + ': it slides along a wall it meets at an angle');
    // both sides of a door 80 cm wide, 20 cm off its middle: through, not against the jamb
    end = press(walk, [box(-4, 2, -.2, 2.2), box(.6, 2, 4, 2.2)], { x: 0, z: 0 }, [0, 1]); ok(end.z > 4, name + ': through a door it meets off its middle: ' + end.z);
    // a wall beside a door, before the walker's middle: it stands, it is not drawn through the door
    for (const [to, dx, dz] of [[[box(-4, 2, .06, 2.2), box(.96, 2, 4, 2.2)], 0, 1], [[box(2, -4, 2.2, .06), box(2, .96, 2.2, 4)], 1, 0], [[box(-2.2, -4, -2, .06), box(-2.2, .96, -2, 4)], -1, 0]]) {
      end = press(walk, to, { x: 0, z: 0 }, [dx, dz]); ok(Math.abs(end.x) <= 1.72 + 1e-9 && Math.abs(end.z) <= 1.72 + 1e-9, name + ': a wall beside a door stops it: ' + JSON.stringify(end));
    }
  }
  // At an angle against a door's jamb: what the eye's distance cut from the step is not walked round. It was,
  // and was cut again on the next frame: the picture shook for as long as the key was held.
  {
    const jambs = [box(-3, -.2, -.5, 0), box(.5, -.2, 3, 0), box(-3, -3, 3, -2.8)];
    const ways = [['approved and designer', (at, to, yaw) => walkStep(at, keepSight({ ...at, y: 0 }, to, yaw, (feet, dx, dz, far) => boxAhead(feet.x, feet.z, dx, dz, jambs, far)), jambs)],
      ['visitor', (at, to, yaw) => guestWalkStep(at, guestKeepSight(at, to, yaw, jambs), jambs)]];
    for (const [name, stride] of ways) {
      let shaking = 0, walks = 0;
      for (let deg = -45; deg <= 45; deg += 3) for (let x = -2; x <= 2; x += .1) {
        const yaw = deg * Math.PI / 180, dx = -Math.sin(yaw) * .027, dz = -Math.cos(yaw) * .027; let at = { x, z: 2.5 }, last = null, turns = 0; walks++;
        for (let k = 0; k < 400; k++) {
          const next = stride(at, { x: at.x + dx, z: at.z + dz }, yaw), move = [next.x - at.x, next.z - at.z];
          if (k > 300 && last && move[0] * last[0] + move[1] * last[1] < -1e-9) turns++; last = move; at = { x: next.x, z: next.z };
        }
        if (turns > 3) shaking++;
      }
      ok(shaking === 0, name + ': held against a jamb it stands still: ' + shaking + ' of ' + walks + ' walks shake');
    }
  }
  const next = { x: 0, z: 0, blocked: true }; ok(stepAside({ x: 0, z: 0 }, { x: 0, z: 0 }, next, () => true) === next, 'no step asked for, none taken');
}
console.log('walk start: ' + checks + ' checks passed');
