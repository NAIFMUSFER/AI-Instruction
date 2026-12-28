// A draft is shown from the server's drawing of its saved plan (audit 2026-12-25).
//
// The studio drew a draft itself, and drew no stair in its stair rooms and walls across doorways
// the approved file has: a design looked poorer before its approval than after it. draft_model now
// brings the file its approval will give (acs_edit_preview.draft_file), read by the reader of the
// approved files under a draft's own marker (core/approved-gltf.mjs draftGLB). The studio draws the
// plan itself only where no file came or it cannot be read. The page half, with the later building
// that wins, is in test_studio_approved_model_browser.cjs and test_member_studio_land_browser.cjs.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {ROOT, python} from './lib_room_shape_page.mjs';
import * as THREE from 'three';
import {ARRIVING_M, arrivingParts, stairPart} from '../../public/app/core/stair-parts.mjs';
import {draftGLB, nodeIdentity} from '../../public/app/core/approved-gltf.mjs';
import {measured} from '../../public/app/render/outdoors.mjs';
import {furnitureDetails} from '../../public/app/ui/presentation-board.mjs';
import {memberStudio} from '../../public/app/ui/member-studio.mjs';

const model = JSON.parse(fs.readFileSync(ROOT + 'tests/remediation/fixtures/viewer/office_basement.json', 'utf8'));
// the design's own furniture, each piece by its middle, as the designer writes it
model.meta.acs_item_anchor = 'centre';
const office = model.floors.ground.rooms.find(r => r.id === 'office');
office.furniture = [{name: 'desk', kind: 'desk', x: 2, z: 3, w: 1.6, d: .8, h: .75, mat: 'wood'},
  {name: 'case', kind: 'cabinet', x: 5.6, z: 5, w: .5, d: 1.4, h: 1.1, mat: 'wood'}];
const saved = python(`
import contextlib, io, json, sys, types
sys.path.insert(0, ${JSON.stringify(ROOT)})
from acs_edit_preview import draft_file
revision = types.SimpleNamespace(id="r1", model_hash="h1", model=json.load(sys.stdin))
with contextlib.redirect_stdout(io.StringIO()):
    file = draft_file(revision)
print(json.dumps(file))`, model);

globalThis.self ??= globalThis;
const text = JSON.stringify(saved), glb = draftGLB(saved, 'r1', 'h1');
assert.equal(JSON.stringify(saved), text, 'the file is read, never written');
const {scene} = await new GLTFLoader().parseAsync(glb, '');
const meshes = [];
scene.updateMatrixWorld(true);
scene.traverse(o => { if (o.isMesh) meshes.push(o); });
const name = m => String(m.userData?.name ?? m.name), of = (kind, level) => meshes.filter(m => { const n = nodeIdentity(name(m)); return n.kind === kind && n.level === level; });
for (const [level, room] of [[-1, 'b_stair'], [0, 'g_stair']])
  assert.ok(of('OBJ', level).filter(m => name(m).includes('|' + room + '|')).length > 10, 'the steps of ' + room + ' are drawn');

// 28 December 2026: a storey shown alone shows the steps that come up to it, which stand in the storey below.
{
  const parts = [-1, 0, 1].flatMap(level => of('OBJ', level)).filter(m => stairPart(name(m), m.userData)).map(m => {
    const {level, room} = nodeIdentity(name(m));
    return {item: m, level, room, top: new THREE.Box3().setFromObject(m).max.y};
  });
  const rises = arrivingParts(parts, model.levels.map(l => [l.index, l.elevation]));
  for (const [from, to, floor] of [[0, 1, 3.5]]) {
    const all = parts.filter(p => p.level === from), shown = all.filter(p => rises.get(p.item) === to);
    assert.ok(shown.length >= 4 && shown.length < all.length, 'the last steps up to storey ' + to + ', not the whole stair: ' + shown.length + ' of ' + all.length);
    assert.ok(shown.every(p => p.top <= floor + .1 && p.top >= floor - ARRIVING_M), 'none far under its floor');
    assert.equal(Math.max(...all.map(p => p.top)), Math.max(...shown.map(p => p.top)), 'the top step among them');
  }
  assert.ok([...rises.values()].every(to => to === 1), 'the top storey starts none, and the site covers what comes up to the street storey');
}

// Its own pieces are detailed as a compiled draft's are: found by place and size, and hidden with the show.
const drawn = of('FURN', 0), own = measured(drawn, {});
assert.equal(own.length, 2);
assert.equal(measured(drawn), drawn, 'a compiled draft\'s meshes are read as they are');
const y = model.levels.find(l => l.index === 0).elevation ?? 0;
const rows = model.floors.ground.rooms.map(r => ({...r, centred: true}));
const detail = furnitureDetails({index: 0}, rows, y, own, false);
assert.deepEqual(detail?.rooms.flatMap(r => r.items.map(i => i.kind)), ['table', 'measured_case']);
assert.equal(furnitureDetails({index: 0}, rows, y, drawn, false), null, 'the file\'s corners alone say no place');
for (const piece of detail.hide) piece.visible = false;
assert.ok(drawn.every(m => !m.visible), 'the file\'s plain boxes step aside');
assert.ok(own.every(m => !m.visible));

// The studio takes the file first; the plan is drawn here only where it cannot.
{
  const calls = [];
  Object.assign(globalThis, {window: {ACS: {
    setDraftGLTF: async o => { calls.push(['file', o.revisionId, o.modelHash, o.gltf === saved]); return answer(); },
    setModel: () => { calls.push(['plan']); throw new Error('drawn here'); }}},
    document: {getElementById: () => null}});
  let answer;
  const open = (how, more = {}) => { calls.length = 0; answer = how; return memberStudio.designer({building: model, file: {gltf: saved, model_hash: 'h1'}, revisionId: 'r1', key: 'k', draft: true, own: true, version: 1, ...more}); };
  const file = ['file', 'r1', 'h1', true];
  assert.equal(await open(() => ({shown: false})), true);
  assert.deepEqual(calls, [file], 'a building opened meanwhile stays: nothing else is drawn');
  assert.equal(await open(() => ({shown: true}), {current: () => false}), true);
  assert.deepEqual(calls, [file], 'and one the member has left is not opened');
  assert.equal(await open(() => { throw new Error('unreadable'); }), false);
  assert.deepEqual(calls, [file, ['plan']], 'a file that cannot be read: the plan is drawn here');
  assert.equal(await open(null, {file: {gltf: null}}), false);
  assert.deepEqual(calls, [['plan']], 'and so with no file');
}
console.log('PASS a draft is shown from the server\'s drawing of its plan: ' + meshes.length + ' parts, its stairs and its own pieces');
