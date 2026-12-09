// Launch audit, in Node: the approved model furnished, and where a tap-walk ends.
//  A. The approved version's rooms furnished as the designer's model's are (approvedStaging in
//     ui/approved-viewer.mjs, from the version's own model, the «model» file): each room on the
//     file's own floor and under its own ceiling, less what the file already draws or the viewer
//     already shows (the design's own light points, a room with its own pieces, the laid floor,
//     the ceiling), only rooms on the model; the pieces kept clear of the doors' way in.
//  B. Audit FM-20 / FV-8: a tap-walk that ends with less than a metre open ahead of the eye turns
//     to the most open way (ui/walk-rules.mjs walkEndHeading, createWalker's endTapWalk); one
//     with room ahead keeps its heading.
// The browser half (the pieces after the first frames, «أثاث (للعرض)», a piece stopping the
// walker, a tap-walk at a wall's foot ending turned away) is test_approved_staging_browser.cjs.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import * as THREE from 'three';
import { WALK_END_CLEAR, WALK_END_VIEW, WALK_END_SPREAD, WALK_TURNS, walkEndHeading } from '../../public/app/ui/walk-rules.mjs';
import { approvedStaging, designerStaging, boxAhead } from '../../public/app/ui/approved-viewer.mjs';
import { createStaging } from '../../public/app/render/staging.mjs';

let checks = 0;
const ok = (value, message) => { assert.ok(value, message); checks++; };
const box = (x0, z0, x1, z1, y1 = 3) => new THREE.Box3(new THREE.Vector3(x0, 0, z0), new THREE.Vector3(x1, y1, z1));
const turnOf = (a, b) => Math.abs(Math.atan2(Math.sin(a - b), Math.cos(a - b)));
// How far the eye sees along a heading among boxes (forward is (-sin, -cos)), as the walk's sight does.
const sightOf = (boxes, at) => heading => boxAhead(at.x, at.z, -Math.sin(heading), -Math.cos(heading), boxes, Infinity);
const far = open => heading => Math.min(WALK_END_VIEW, Math.max(0, open(heading)));
const lens = open => heading => Math.min(far(open)(heading), far(open)(heading - WALK_END_SPREAD), far(open)(heading + WALK_END_SPREAD));
const headings = yaw => Array.from({ length: WALK_TURNS }, (_, k) => Math.atan2(Math.sin(yaw + k * 2 * Math.PI / WALK_TURNS), Math.cos(yaw + k * 2 * Math.PI / WALK_TURNS)));

// ------------------------------------------------------------- B. the rule ----
ok(WALK_END_CLEAR === 1 && WALK_END_VIEW === 3 && WALK_TURNS === 16, 'a tap-walk ends with a metre open ahead, looking up to 3 m, in sixteenths of a turn');
// A 4 x 4 m room (walls 20 cm), the eye 60 cm from its north wall (z = 0), facing it (yaw 0: forward is -z).
const room = [box(-.2, -.2, 4.2, 0), box(-.2, 4, 4.2, 4.2), box(-.2, 0, 0, 4), box(4, 0, 4.2, 4)];
{
  const at = { x: 1.2, z: .6 }, open = sightOf(room, at), to = walkEndHeading(0, open);
  ok(turnOf(to, 0) > .01, 'facing a wall 60 cm off, it turns');
  ok(open(to) >= WALK_END_CLEAR, 'to a heading with at least a metre open ahead (' + open(to).toFixed(2) + ' m)');
  const best = Math.max(...headings(0).map(lens(open)));
  ok(Math.abs(lens(open)(to) - best) < 1e-9, 'the most open of the sixteen headings, across the lens');
  const equals = headings(0).filter(h => Math.abs(lens(open)(h) - best) < 1e-9);
  ok(equals.every(h => turnOf(to, 0) <= turnOf(h, 0) + 1e-9), 'the least turn among those as open');
  ok(-Math.cos(to) > 0, 'away from the wall, into the room (' + (to * 180 / Math.PI).toFixed(1) + '°)');
}
{
  // Room ahead (the far wall 3.4 m off): the heading is kept exactly, not snapped to a sixteenth.
  const at = { x: 2, z: 3.4 }, yaw = .1234;
  ok(walkEndHeading(yaw, sightOf(room, at)) === yaw, 'with a metre or more open ahead it keeps its heading exactly');
  ok(walkEndHeading(yaw, () => WALK_END_CLEAR) === yaw, 'a metre is enough');
  ok(walkEndHeading(yaw, () => Infinity) === yaw, 'nothing ahead at all');
}
{
  // A corridor's dead end: 1.2 m wide, the eye 60 cm from its end wall. The way back is the open one.
  const corridor = [box(-.2, -.2, 1.4, 0), box(-.2, 0, 0, 8), box(1.2, 0, 1.4, 8)], at = { x: .6, z: .6 };
  const to = walkEndHeading(0, sightOf(corridor, at));
  ok(turnOf(to, Math.PI) < 1e-9, 'at a corridor\'s dead end it turns back down the corridor (' + (to * 180 / Math.PI).toFixed(1) + '°)');
}
{
  // Boxed in (a closet, 60 cm each way): none sees more, and it keeps its heading.
  const closet = [box(-.2, -.2, 1.4, 0), box(-.2, 1.2, 1.4, 1.4), box(-.2, 0, 0, 1.2), box(1.2, 0, 1.4, 1.2)], yaw = .7;
  ok(walkEndHeading(yaw, sightOf(closet, { x: .6, z: .6 })) === yaw, 'boxed in, where no heading sees more, it keeps its own');
  ok(walkEndHeading(yaw, () => NaN) === yaw, 'an unreadable view turns nothing');
}
{
  // A wardrobe (taller than the eye) 40 cm ahead in an open hall: it turns, the least it must.
  const wardrobe = [box(-1, -1.2, 1, -.6, 2.2)], at = { x: 0, z: -.2 }, open = sightOf(wardrobe, at), to = walkEndHeading(0, open);
  ok(open(0) < WALK_END_CLEAR && open(to) >= WALK_END_CLEAR, 'a wardrobe 40 cm ahead: turned to an open heading');
  // At a quarter turn the lens's inner edge still meets the wardrobe (93 cm off): the view clear
  // across the lens is a sixteenth further, and no less turn sees as much.
  const best = Math.max(...headings(0).map(lens(open))), equals = headings(0).filter(h => Math.abs(lens(open)(h) - best) < 1e-9);
  ok(Math.abs(lens(open)(to) - best) < 1e-9 && equals.every(h => turnOf(to, 0) <= turnOf(h, 0) + 1e-9), 'clear across the lens, the least turn that is (' + (turnOf(to, 0) * 180 / Math.PI).toFixed(1) + '°)');
}
{
  // Smaller pieces in another layout: the result is always one of the sixteen headings or the yaw itself.
  for (const yaw of [0, .3, -2.9, Math.PI]) {
    const at = { x: .5, z: .5 }, to = walkEndHeading(yaw, sightOf(room, at));
    ok(to === yaw || headings(yaw).some(h => Math.abs(h - to) < 1e-12), 'a turn of whole sixteenths from ' + yaw);
  }
}

// --------------------------------------------- B. the walker that uses it ----
const viewer = readFileSync(new URL('../../public/app/ui/approved-viewer.mjs', import.meta.url), 'utf8');
const walkerAt = viewer.indexOf('function createWalker('), walker = viewer.slice(walkerAt, viewer.indexOf('\n}\n', walkerAt));
ok(/import \{[^}]*\bwalkEndHeading\b[^}]*\} from '\.\/walk-rules\.mjs';/.test(viewer), 'the viewers take the rule from the walks\' shared rules');
ok((viewer.match(/=createWalker\(\{/g) || []).length === 2, 'both the approved model\'s walk and the designer\'s use the one walker');
ok(/if\(dist<\.3\)endTapWalk\(\);/.test(walker), 'a tap-walk that reaches its point ends there');
ok(/if\(target&&next\.blocked&&[^\n]*\{if\(\+\+stuck>10\)endTapWalk\(\);\}/.test(walker), 'one held up on the way ends where it is held');
ok((walker.match(/endTapWalk\(\)/g) || []).length === 3, 'and only those (keys, the pad and a drag never turn the walker by themselves)');
ok(/const look=sight\|\|ahead;if\(!look\)return;/.test(walker), 'it looks as the eye does (sight: what stands above the eye), else as the body');
ok(/const to=walkEndHeading\(yaw,open\)/.test(walker) && /look\(at,-Math\.sin\(heading\),-Math\.cos\(heading\),WALK_END_VIEW\)/.test(walker), 'from where it stands, up to 3 m');
ok(/prefers-reduced-motion: reduce[^\n]*\{yaw=to;turn=0;return;\}\s*\n\s*face=to;/.test(walker), 'smoothly (at once where the device asks for less motion)');
ok(/if\(!target&&face!==null\)\{\s*\n\s*const delta=Math\.atan2\(Math\.sin\(face-yaw\),Math\.cos\(face-yaw\)\);\s*\n\s*if\(Math\.abs\(delta\)<\.01\)\{yaw=face;face=null;turn=0;spin=0;\}else spin=delta\*2\.4;/.test(walker), 'at the pace a tap-walk turns, landing on the heading');
ok(/if\(keys\.size\|\|stick\.on\|\|drag\|\|target\|\|face!==null\|\|/.test(walker), 'the frames run while it turns');
for (const [where, pattern] of [['a key', /target=null;face=null;armHint\(\);wake\(\);\s*\n\s*\};\s*\n\s*const keyUp/], ['a drag', /\{target=null;face=null;armHint\(\);\}wake\(\);/], ['a new tap', /target=aim\(point\);face=null;/]])
  ok(pattern.test(walker), where + ' takes over from the turn');
ok(/WALK_SPEED,walkEscape,walkHeading,walkEndHeading/.test(viewer) && !/speed\s*\*=|speed=WALK_END/.test(walker), 'the pace is not changed');

// ------------------------------------------------- A. the approved staging ----
const door = (edge, offset, width = .9) => ({ edge, offset, width });
const win = (edge, offset, width = 1.6) => ({ edge, offset, width, sill: .9, height: 1.4 });
const plain = (id, name, role, rect, doors = [], windows = [], extra = {}) => ({ id, name, role, rect, doors, windows, ...extra });
const VILLA = {
  meta: { name: 'فيلا الاختبار', type: 'villa' }, floor_height: 3.2, wall_h: 3, wall_t: .2,
  levels: [{ index: 0, template: 'G' }, { index: 1, template: 'U' }, { index: 2, template: 'R', kind: 'roof' }],
  floors: {
    G: { rooms: [
      plain('living', 'الصالة', 'living', [0, 0, 5.4, 4.6], [door('S', 1.2), door('E', 2.3, 1.6)], [win('N', 2.7, 2)]),
      plain('majlis', 'المجلس', 'majlis', [5.4, 0, 5.2, 4.6], [door('S', 1)], [win('N', 2.6, 2)],
        // the design's own light points: the approved file draws a fitting at each
        { points: [{ type: 'light', x: 1.3, z: 1.2 }, { type: 'light', x: 3.9, z: 3.4 }, { type: 'outlet', x: .3, z: 1 }] }),
      plain('kitchen', 'المطبخ', 'kitchen', [10.6, 0, 3.8, 4.6], [door('S', .9)], [win('N', 1.9, 1.4)]),
      plain('hall', 'الممر', 'corridor', [0, 4.6, 14.4, 1.6], [door('N', 1.2), door('N', 6.4), door('N', 11.5), door('S', 2)]),
      // a room with its own pieces: the approved file draws them, nothing is added
      plain('family', 'غرفة العائلة', 'living', [0, 6.2, 4.6, 4.2], [door('N', 2)], [win('S', 2.3, 1.8)],
        { objects: [{ kind: 'sofa', x: 1, z: 1, w: 2, d: .9 }] }),
      // a room beyond the model shown (another version's): never furnished here
      plain('annex', 'ملحق', 'bedroom', [40, 0, 4, 4], [door('S', 1)], [win('N', 2, 1.4)]),
    ] },
    U: { rooms: [
      plain('master', 'غرفة النوم الرئيسية', 'bedroom', [0, 0, 5.2, 4.6], [door('S', 1.2)], [win('N', 2.6, 1.8)]),
      plain('bed2', 'غرفة نوم 2', 'bedroom', [5.2, 0, 4, 4.6], [door('S', 1)], [win('N', 2, 1.5)]),
    ] },
    R: { rooms: [plain('roof', 'السطح', 'roof', [0, 0, 14.4, 10.4])] },
  },
};
// The model's floors 6 cm over the plan's levels (a slab's finish), its ceilings 2.85 m over them.
const calls = { floor: 0, ceiling: 0 };
const floorAt = (x, z, y) => { calls.floor++; return y + .06; };
const ceilingAt = (x, z, y) => { calls.ceiling++; return y + 2.85; };
const built = [-.1, -.1, 14.5, 10.5];
const set = approvedStaging(VILLA, { floorAt, ceilingAt, built });
const designer = designerStaging(VILLA, { floorAt, ceilingAt });
const ids = set.rooms.map(r => r.room.roomId);
ok(calls.floor > 0 && calls.ceiling > 0, 'each room is found on the model\'s floor and under its ceiling');
ok(['living', 'majlis', 'kitchen', 'master', 'bed2'].every(id => ids.includes(id)), 'the rooms on the model are furnished (' + ids.join(', ') + ')');
ok(!ids.includes('family'), 'a room with its own pieces is left as the file draws it');
ok(!ids.includes('annex') && designer.rooms.some(r => r.room.roomId === 'annex'), 'a room that is not on the model is never furnished here');
ok(!ids.includes('roof'), 'the roof is no room');
ok(set.rooms.every(r => Math.abs(r.room.y - (r.room.level * 3.2 + .06)) < 1e-9 && Math.abs(r.room.h - 2.85) < 1e-9), 'every room stands on the model\'s floor, under its ceiling');
const items = set.rooms.flatMap(r => r.items.map(item => ({ ...item, room: r.room })));
ok(items.length > 30, items.length + ' pieces in all');
ok(!items.some(item => item.given), 'none of the design\'s own (its light points are drawn by the file)');
ok(!items.some(item => item.finish || item.kind === 'floor' || item.kind === 'ceiling'), 'no laid floor and no ceiling (the file\'s floors and the viewer\'s ceilings are what is seen)');
const majlis = set.rooms.find(r => r.room.roomId === 'majlis'), majlisDesigner = designer.rooms.find(r => r.room.roomId === 'majlis');
ok(majlisDesigner.items.some(item => item.given) && majlis.items.length === majlisDesigner.items.filter(item => !item.given && !item.finish).length && majlis.items.length > 3,
  'the majlis keeps its furniture, less its two light points');
ok(majlis.items.filter(item => item.ceiling).every(item => Math.abs(item.y - (2.85 - .012)) < .5), 'what hangs, hangs from the model\'s ceiling');
// Every solid piece inside its room and clear of the way in through each door (a step into the room).
const solids = items.filter(item => !item.soft && !item.wall && !item.ceiling && item.w && item.d);
const footprint = item => { const quarter = Math.abs(Math.sin(item.rot || 0)) > .7, hx = (quarter ? item.d : item.w) / 2, hz = (quarter ? item.w : item.d) / 2; return [item.x - hx, item.z - hz, item.x + hx, item.z + hz]; };
const meets = (a, b) => a[0] < b[2] - 1e-6 && a[2] > b[0] + 1e-6 && a[1] < b[3] - 1e-6 && a[3] > b[1] + 1e-6;
const wayIn = (room, d) => {
  const half = (d.width || .9) / 2, way = 2 * half <= 1.3 ? 2 * half : Math.max(1.3, 2 * half * .8) - .1, step = .5;
  if (d.edge === 'N') return [d.offset - way / 2, 0, d.offset + way / 2, step];
  if (d.edge === 'S') return [d.offset - way / 2, room.d - step, d.offset + way / 2, room.d];
  if (d.edge === 'W') return [0, d.offset - way / 2, step, d.offset + way / 2];
  return [room.w - step, d.offset - way / 2, room.w, d.offset + way / 2];
};
ok(solids.length > 15, solids.length + ' solid pieces');
for (const item of solids) {
  const f = footprint(item), r = item.room;
  ok(f[0] >= -1e-6 && f[1] >= -1e-6 && f[2] <= r.w + 1e-6 && f[3] <= r.d + 1e-6, item.kind + ' in ' + r.roomId + ' lies inside its room');
  for (const d of r.doors) ok(!meets(f, wayIn(r, d)), item.kind + ' in ' + r.roomId + ' keeps clear of the way in at ' + d.edge + ' ' + d.offset);
}
ok(JSON.stringify(approvedStaging(VILLA, { floorAt, ceilingAt, built })) === JSON.stringify(set), 'the same model furnishes the same way every time');
ok(approvedStaging({ levels: [], floors: {} }).rooms.length === 0 && approvedStaging(null).rooms.length === 0, 'no model, no furniture (and no fault)');
ok(approvedStaging(VILLA, { floorAt: () => null, ceilingAt: () => null, built }).rooms.every(r => r.room.y === r.room.level * 3.2), 'with no floor found, the plan\'s level');

// Built as the viewer builds it: per storey, cut with the model's plane, colliders on the storeys' floors.
const plane = new THREE.Plane(new THREE.Vector3(0, -1, 0), 1e4);
const staging = createStaging(set, { seed: 7, detail: 1, clippingPlanes: [plane], name: 'PQ_APPROVED_STAGING' });
const floors = staging.group.children.map(storey => storey.userData.floor).sort();
ok(JSON.stringify(floors) === JSON.stringify(['F0', 'F1']), 'one group per storey (' + floors.join(', ') + '), none on the site');
let meshes = 0, clipped = true;
staging.group.traverse(object => { if (!object.isMesh) return; meshes++; for (const m of [].concat(object.material)) if (!m.clippingPlanes?.includes(plane)) clipped = false; ok(object.userData.presentationOnly === true, 'presentation only: ' + object.name); });
ok(meshes > 0 && clipped, meshes + ' meshes, each cut with the model\'s own plane');
const pieces = staging.colliders.filter(c => c.maxY - c.minY > .25);
ok(pieces.length > 10, pieces.length + ' pieces stop a walker');
for (const c of pieces) {
  const level = Number(c.floor.slice(1));
  ok(Math.abs(c.minY - (level * 3.2 + .06)) < 1e-9, c.kind + ' stands on its storey\'s floor');
  ok(c.minX >= built[0] && c.maxX <= built[2] && c.minZ >= built[1] && c.maxZ <= built[3], c.kind + ' lies on the model');
}
staging.dispose();

// ----------------------------------------------------- A. the viewer's wiring ----
const approvedAt = viewer.indexOf('export async function showApprovedGLTF'), approved = viewer.slice(approvedAt, viewer.indexOf('\n}\n', approvedAt) + 2);
ok(/const body=feet=>\(landscapeOn&&landscapeReady\?fixed\.concat\(planting\):fixed\)\.concat\(staging&&stagingOn\?stagingBoxes:\[\]\)\.filter\(/.test(approved), 'a walker is stopped by the pieces while they are shown (read at each step)');
ok(/stagingPieces=staging\.colliders\.filter\(c=>c\.maxY-c\.minY>\.25\);/.test(approved), 'those taller than 25 cm, as on the designer\'s model and the tour');
ok(/const staged=stagedHit\(ray\);\s*\n\s*if\(staged&&\(!hit\|\|staged\.distance<hit\.distance\)\)\{\s*\n\s*const standing=[^\n]*\n\s*if\(staged\.point\.y>standing\+\.1\)return null;/.test(approved), 'a tap on a piece is no floor to walk to (a rug is)');
ok(/function tapAt\(event\)\{[\s\S]{0,300}ray\.intersectObjects\(meshes\.filter\(mesh=>mesh\.visible\),false\)/.test(approved), 'a tap that chooses (a room, a part) never meets a piece');
ok(/for\(const storey of staging\.group\.children\)storey\.visible=floor===null\|\|storey\.userData\.floor==='F'\+floor;/.test(approved), 'the pieces of the storey chosen only');
ok(/mesh\.visible=ceilingLayers\.some\(layer=>layer\.visible&&layer\.userData\.level===level\)\|\|\(floor===null&&\(level<top\|\|telemetry\.presentation\.roofShown===true\)\)/.test(approved), 'what hangs from a ceiling only under a ceiling drawn (the roof off, the top storey\'s go)');
ok(/inside=obstacles\.concat\(stagedObstacles\(\)\)\.filter\(/.test(approved) && /obstacles:obstacles\.concat\(stagedObstacles\(\)\),/.test(approved), 'the interior view and the album keep clear of the pieces too');
{
  const dress = approved.slice(approved.indexOf('  function dress(){'), approved.indexOf('\n  }\n', approved.indexOf('  function dress(){')));
  ok((dress.match(/stageShown\(\);/g) || []).length === 2 && /^\s*if\(!walker\)return;/m.test(dress.slice(dress.indexOf('stageShown();'))), 'the view\'s dressing places them, inside and out (before and after a walk\'s roof)');
  const calls = [...approved.matchAll(/setVisibility\(\);/g)].map(m => approved.slice(m.index, m.index + 6000));
  ok(calls.length >= 6 && calls.every(after => /^setVisibility\(\);[^\n]*dress\(\);|^setVisibility\(\);[\s\S]*?hintText\(\);dress\(\);/.test(after)), 'and every change of view, floor and roof is dressed (' + calls.length + ')');
}
ok(/furnitureButton\.addEventListener\('click',\(\)=>\{stagingOn=!stagingOn;furnitureButton\.setAttribute\('aria-pressed',String\(stagingOn\)\);stageShown\(\);render\(\);\}\);/.test(approved), '«أثاث (للعرض)» shows and hides them');
ok(/const furnitureNote=element\('p','',shell,'av-furniture-note'\);/.test(approved) && /staging\.group\.visible=stagingOn;furnitureNote\.hidden=!stagingOn;/.test(approved), 'with its note under the view while they are shown');
ok(/const count=set\.rooms\.reduce\(\(n,r\)=>n\+r\.items\.length,0\);detail=count<=320\?1:\.5;/.test(approved), 'a large set lighter');
ok(/if\(!before\)furnitureFor\(set,\{detail\}\)\.then\(found=>\{if\(found\.size&&!disposed&&current\(\)\)furnishRooms\(building,found\);\},\(\)=>\{\}\);/.test(approved), 'then the real pieces, in place');

console.log('approved staging and the tap-walk\'s end: ' + checks + ' checks passed');
